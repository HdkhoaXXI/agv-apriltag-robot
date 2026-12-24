# -*- coding: utf-8 -*-
"""ƯỚC LƯỢNG VỊ TRÍ TAG BẰNG BÌNH PHƯƠNG TỐI THIỂU CÓ TRỌNG SỐ, CỘNG DỒN QUA CÁC LẦN QUÉT
(người dùng yêu cầu 2026-12-20).

Mô hình. Mỗi quan sát i của một tag cho một điểm trên bản đồ

    p_i = T_phòng←xe(i) · T_xe←cam · T_cam←tag(i)

trong đó **pose xe CHỈ lấy từ tag "đạt" trong cùng khung** (`tin_tag.chon_tag`) – KHÔNG dùng odometry, vì
odometry của xe này trôi hàng trăm mm khi chạy lâu (sự cố 20/12/2026: lệch 751 mm do bánh quay mà xe không đi).
Phép đổi `T_cam←tag` là PnP của chính tag đó; `T_xe←cam` là extrinsic trong `apriltag.yaml`.

Trọng số. w_i = 1/σ_i², với σ_i suy từ HÌNH HỌC của phép đo (không phải số đoán):

    σ_i = sqrt( σ_nền²  +  ( d² · σ_px / (f · S · cos(view) ) )² )

  - số hạng thứ hai là sai số ĐỊNH VỊ THEO TRỤC QUANG của PnP một hình vuông cạnh S nhìn từ cự ly d bằng
    camera tiêu cự f (px) khi mỗi góc tag lệch σ_px pixel: lệch ngang ≈ d·σ_px/f, còn lệch THEO CHIỀU SÂU
    ≈ d²·σ_px/(f·S) – chính nó áp đảo, nên σ ∝ d² như yêu cầu;
  - chia cho cos(view) vì nhìn xiên thì cạnh tag chiếu lên ảnh ngắn lại đúng theo hệ số đó -> "σ lớn khi xiên";
  - σ_nền gộp mọi phần KHÔNG giảm theo cự ly: sai số extrinsic, sai số pose của chính tag mốc, tag dán hơi
    nghiêng. Đây là sàn của σ.
  σ_px lấy `filters.corner_sigma_px` (0,3 px – cùng số dùng cho độ bất định pose), f lấy `new_camera_matrix`
  của bản hiệu chuẩn đã duyệt, σ_nền = `tin_tag.wls_sigma_nen_mm`.

Ước lượng. p̂ = Σwᵢpᵢ / Σwᵢ ; σ̂ = 1/√Σwᵢ. IRLS với hàm mất mát **Huber**: sau mỗi vòng, quan sát lệch p̂ quá
`k·σ` bị hạ trọng số theo hệ số k·σ/|r| (quan sát sai vì trượt bánh / pose mốc sai không kéo được kết quả đi).

Cộng dồn. Kho `data/tag_wls.json` giữ **tổng** theo từng tag: n, Σw, Σw·p (x, y, z) và Σw·(cos yaw, sin yaw).
Mỗi lần quét chỉ CỘNG THÊM, không tính lại từ đầu. IRLS chạy TRONG từng lần quét (lúc đó còn đủ từng quan sát),
rồi phần đã lọc nhiễu của lần đó mới nhập kho – đây là chỗ duy nhất phải xấp xỉ, và được ghi rõ ở đây.

Số đo tay vào kho như một quan sát bình thường với σ = `wls_sigma_thuoc_mm` (10 mm).

Đề xuất ghi yaml khi σ̂ <= `wls_sigma_dat_mm` (10 mm) và n >= `wls_n_toi_thieu` (5). Việc GHI vẫn đi qua nút
duyệt của thẻ Tag (`tag_table.apply_batch`: sao lưu + hoàn tác + chờ dịch vụ nạp lại) – file này không ghi yaml.

Lõi THUẦN: chỉ đọc / ghi đúng một tệp JSON kho khi phía gọi yêu cầu; không socket, không camera, không yaml.
"""
from __future__ import annotations

import json
import math
import os
import time

TEP_KHO = "tag_wls.json"         # trong data/ của repo
VER = 1

# Ngưỡng riêng của WLS, hợp nhất vào `tin_tag.NGUONG_MAC_DINH` (xem navconfig / apriltag.yaml mục tin_tag:).
NGUONG_WLS = {
    "wls_sigma_nen_mm": 15.0,    # sàn của σ: extrinsic + pose tag mốc + tag dán hơi nghiêng
    "wls_sigma_thuoc_mm": 10.0,  # số đo tay (thước), theo chính lời khai của người dùng
    "wls_sigma_dat_mm": 10.0,    # σ̂ phải <= mức này mới đề xuất ghi yaml
    "wls_n_toi_thieu": 5,
    "wls_sigma_px": 0.3,         # nhiễu vị trí góc tag (px) – PHẢI khớp filters.corner_sigma_px
    "wls_huber_k": 2.0,          # |phần dư| > k·σ -> hạ trọng số
    "wls_irls_vong": 5,
    "wls_cos_min": 0.2,          # chặn dưới cos(view) để không chia cho số gần 0
}


def sigma_phan(d_m, view_deg, size_m, fx_px, ng):
    """Hai THÀNH PHẦN của σ (mm): (σ_nền, σ_sâu).

    Phải tách vì chúng hành xử khác hẳn khi gộp nhiều khung chụp ở CÙNG một chỗ đứng: σ_sâu là nhiễu pixel,
    trung bình m khung thì giảm √m; σ_nền là sai số HỆ THỐNG (extrinsic, pose tag mốc, tag dán nghiêng),
    chụp bao nhiêu khung cũng không giảm. Gộp chung rồi chia √m là tự lừa mình – đúng cái bẫy làm σ̂ của
    24 khung ở 3 chỗ đứng ra 3 mm trong khi sai số thật hàng chục mm."""
    d = float(d_m if d_m else 2.5)
    s = float(size_m or 0.1685)
    f = float(fx_px or 745.0)
    cos_v = max(float(ng["wls_cos_min"]), math.cos(math.radians(abs(float(view_deg if view_deg is not None else 45.0)))))
    sau_mm = 1000.0 * (d * d * float(ng["wls_sigma_px"])) / max(1e-9, f * s * cos_v)
    return float(ng["wls_sigma_nen_mm"]), sau_mm


def sigma_mm(d_m, view_deg, size_m, fx_px, ng, m=1):
    """σ của một quan sát (mm); `m` = số khung đã gộp ở CÙNG một chỗ đứng (chỉ σ_sâu giảm theo √m)."""
    nen, sau = sigma_phan(d_m, view_deg, size_m, fx_px, ng)
    return math.hypot(nen, sau / math.sqrt(max(1, int(m))))


# ------------------------------------------------------------------------------------- IRLS trong một lần quét
def _tv(v, w):
    sw = sum(w)
    return (sum(a * b for a, b in zip(v, w)) / sw) if sw > 0 else float("nan")


def irls_huber(qs, ng):
    """`qs` = [{x_mm, y_mm, z_mm, yaw_rad, sigma_mm}] của MỘT tag trong MỘT lần quét.
    -> dict {n, sw, swx, swy, swz, swc, sws, bo_bot}: tổng ĐÃ hạ trọng số theo Huber, sẵn sàng nhập kho.

    `bo_bot` = số quan sát bị hạ trọng số (< 0,99) – để báo cáo."""
    if not qs:
        return None
    w = [1.0 / (o["sigma_mm"] ** 2) for o in qs]
    k = float(ng["wls_huber_k"])
    for _ in range(int(ng["wls_irls_vong"])):
        mx, my = _tv([o["x_mm"] for o in qs], w), _tv([o["y_mm"] for o in qs], w)
        w_moi = []
        for o, w0 in zip(qs, w):
            r = math.hypot(o["x_mm"] - mx, o["y_mm"] - my)
            gh = k * o["sigma_mm"]
            w_moi.append((1.0 / o["sigma_mm"] ** 2) * (1.0 if r <= gh else gh / r))
        if all(abs(a - b) <= 1e-12 * max(1.0, abs(a)) for a, b in zip(w, w_moi)):
            w = w_moi
            break
        w = w_moi
    bo = sum(1 for o, wi in zip(qs, w) if wi < 0.99 / o["sigma_mm"] ** 2)
    return {"n": len(qs), "so_khung": sum(int(o.get("m", 1)) for o in qs), "sw": sum(w),
            "swx": sum(wi * o["x_mm"] for wi, o in zip(w, qs)),
            "swy": sum(wi * o["y_mm"] for wi, o in zip(w, qs)),
            "swz": sum(wi * o["z_mm"] for wi, o in zip(w, qs)),
            "swc": sum(wi * math.cos(o["yaw_rad"]) for wi, o in zip(w, qs)),
            "sws": sum(wi * math.sin(o["yaw_rad"]) for wi, o in zip(w, qs)),
            "bo_bot": bo}


# ------------------------------------------------------------------------------------- kho cộng dồn
def kho_rong():
    return {"ver": VER, "cap_nhat": "", "tag": {}, "lan": []}


def tai(path):
    """Đọc kho; không có / hỏng -> kho rỗng (KHÔNG xoá tệp cũ)."""
    try:
        with open(path, encoding="utf-8") as fh:
            d = json.load(fh)
    except (OSError, ValueError):
        return kho_rong()
    if not isinstance(d, dict) or d.get("ver") != VER or not isinstance(d.get("tag"), dict):
        return kho_rong()
    d.setdefault("lan", [])
    return d


def luu(path, kho):
    """Ghi nguyên tử."""
    kho["cap_nhat"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
    with open(path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(kho, fh, ensure_ascii=False, indent=1, sort_keys=True)
    os.replace(path + ".tmp", path)


_TONG = ("n", "so_khung", "sw", "swx", "swy", "swz", "swc", "sws")


def cong(kho, tid, phan, nguon="camera"):
    """Cộng phần của MỘT lần quét (kết quả `irls_huber`) vào kho. Trùng lần quét là việc của phía gọi
    (`da_cong`)."""
    r = kho["tag"].setdefault(str(int(tid)), {k: 0.0 for k in _TONG})
    for k in _TONG:
        r[k] = float(r.get(k, 0.0)) + float(phan.get(k, 0.0))
    r["n"], r["so_khung"] = int(r["n"]), int(r["so_khung"])
    ng = r.setdefault("nguon", {})
    ng[nguon] = int(ng.get(nguon, 0)) + int(phan.get("n", 0))
    return r


def da_cong(kho, khoa):
    """Lần quét `khoa` (vd tên CSV) đã nhập kho chưa – chống cộng hai lần cùng một dữ liệu."""
    return any(l.get("khoa") == khoa for l in kho.get("lan", []))


def ghi_lan(kho, khoa, mo_ta, so_tag, so_quan_sat):
    kho.setdefault("lan", []).append({"khoa": khoa, "mo_ta": mo_ta, "t": time.strftime("%Y-%m-%dT%H:%M:%S"),
                                      "so_tag": int(so_tag), "so_quan_sat": int(so_quan_sat)})


def them_do_tay(kho, bang, ng, ghi_chu="số đo tay"):
    """`bang` = {id: (x_mm, y_mm, z_mm, yaw_deg)} -> nhập kho như quan sát σ = wls_sigma_thuoc_mm.
    Gọi NHIỀU lần sẽ cộng nhiều lần: phía gọi dùng `da_cong` để chặn."""
    s = float(ng["wls_sigma_thuoc_mm"])
    w = 1.0 / (s * s)
    for tid, v in bang.items():
        x, y, z, yaw = v
        cong(kho, tid, {"n": 1, "so_khung": 1, "sw": w, "swx": w * x, "swy": w * y, "swz": w * z,
                        "swc": w * math.cos(math.radians(yaw)), "sws": w * math.sin(math.radians(yaw))},
             nguon="thuoc")
    ghi_lan(kho, "do_tay:" + ghi_chu, ghi_chu, len(bang), len(bang))
    return kho


def uoc_luong(kho, ng):
    """-> {id: {x_mm, y_mm, z_mm, yaw_deg, sigma_mm, n, nguon, dat}} ; `dat` = qua cổng σ̂ / n."""
    ra = {}
    for k, r in kho.get("tag", {}).items():
        sw = float(r.get("sw", 0.0))
        if sw <= 0:
            continue
        sig = 1.0 / math.sqrt(sw)
        n = int(r.get("n", 0))
        ra[int(k)] = {"id": int(k), "x_mm": r["swx"] / sw, "y_mm": r["swy"] / sw, "z_mm": r["swz"] / sw,
                      "yaw_deg": math.degrees(math.atan2(r.get("sws", 0.0), r.get("swc", 0.0))),
                      "sigma_mm": sig, "n": n, "so_khung": int(r.get("so_khung", n)),
                      "nguon": dict(r.get("nguon", {})),
                      "dat": sig <= float(ng["wls_sigma_dat_mm"]) and n >= int(ng["wls_n_toi_thieu"])}
    return ra


# ------------------------------------------------------------------------------------- nối vào bảng đề xuất
def hop_de_xuat(de_xuat, uoc, ng, room, tuong_gan_nhat, tags=None):
    """Nối ước lượng WLS vào các dòng đề xuất của `tin_tag.GopTam.de_xuat` (một bản duy nhất của bảng đề xuất).

    WLS qua cổng (σ̂ / n) thì nó THAY số đề xuất của lần quét đó (kho gồm cả số đo tay và mọi lần quét trước,
    nên chặt hơn), và `tuong` / `doc_mm` được tính lại theo toạ độ WLS. Không qua cổng thì chỉ hiện thêm cột.
    Trả về danh sách MỚI, không sửa tại chỗ."""
    ra = []
    for d in de_xuat:
        d = dict(d)
        u = uoc.get(int(d["id"]))
        d["wls"] = None if u is None else {k: u[k] for k in ("x_mm", "y_mm", "z_mm", "yaw_deg", "sigma_mm", "n", "dat")}
        if u and u["dat"]:
            tuong, doc, d_tuong = tuong_gan_nhat(u["x_mm"], u["y_mm"], room)
            d.update(x_mm=u["x_mm"], y_mm=u["y_mm"], z_mm=u["z_mm"], yaw_deg=u["yaw_deg"],
                     tuong=tuong, doc_mm=doc, d_tuong_mm=d_tuong, nguon_so="wls", thieu=[],
                     ap_dung_duoc=True,
                     quyet_dinh=("đề xuất thêm" if d.get("moi") else "đề xuất dời")
                                + " (WLS σ̂ %.1f mm, n=%d)" % (u["sigma_mm"], u["n"]))
        else:
            d["nguon_so"] = "lan_quet"
        ra.append(d)
    # Tag chỉ có trong kho (vd mới nhập số đo tay, lần quét này không thấy) vẫn phải hiện ra để duyệt được.
    co = {int(d["id"]) for d in ra}
    for tid, u in sorted(uoc.items()):
        if tid in co or not u["dat"]:
            continue
        tuong, doc, d_tuong = tuong_gan_nhat(u["x_mm"], u["y_mm"], room)
        ra.append({"id": tid, "n": u["n"], "x_mm": u["x_mm"], "y_mm": u["y_mm"], "z_mm": u["z_mm"],
                   "yaw_deg": u["yaw_deg"], "mad_x_mm": None, "mad_y_mm": None, "size_mm": None,
                   "tuong": tuong, "doc_mm": doc, "d_tuong_mm": d_tuong, "yaw_tuong_deg": None,
                   "boi": [], "moi": int(tid) not in (tags or {}), "cu_x_mm": None, "cu_y_mm": None, "cu_z_mm": None, "lech_mm": None,
                   "thieu": [], "ap_dung_duoc": True, "nguon_so": "wls", "chi_kho": True,
                   "wls": {k: u[k] for k in ("x_mm", "y_mm", "z_mm", "yaw_deg", "sigma_mm", "n", "dat")},
                   "quyet_dinh": "đề xuất từ kho WLS (σ̂ %.1f mm, n=%d)" % (u["sigma_mm"], u["n"])})
    return ra
