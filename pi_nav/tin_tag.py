# -*- coding: utf-8 -*-
"""ĐIỂM TIN CẬY TỪNG TAG + chọn tag để đặt pose + đề xuất vị trí tag (người dùng yêu cầu 2026-12-20).

Vì sao có file này: bảng tag trong `apriltag.yaml` có thể SAI (tag bị dời khi dựng phòng, tag mới chưa khai).
Trước đây mọi tag trong bảng đều được tin như nhau, nên một tag đã dời kéo pose đi hàng trăm mm mà không ai hay.

Lõi THUẦN: không mở socket / camera, không đọc / ghi file nào, không phụ thuộc cv2. Dùng chung cho
  - định vị trực tiếp (`localize.py` – agv-loc): xếp loại trong lúc chạy, LOẠI tag "nghi dời" khỏi pose và
    khỏi lệnh POSE gửi xe;
  - phân tích ngoại tuyến (`khao_sat.phan_tich` – nút TAGOK của AGV Map): xếp loại từ CSV khảo sát đã ghi.

Ba việc:

1. **Xếp loại** (`TheoDoiTag`). Mỗi khung thấy >= 2 tag ĐÃ BIẾT thì tính pose xe từ TỪNG tag riêng; một tag
   "khớp" khi pose của nó lệch TRUNG VỊ các tag còn lại <= `xy_mm` / `yaw_deg`. Gom theo ô vị trí xe (để
   "lặp >= N lần ở >= 2 vị trí" không bị một chỗ đứng lâu làm giả). Kết luận:
     - `dat`      : >= `n_toi_thieu` lần khớp, ở >= `vi_tri_toi_thieu` vị trí, và tỉ lệ khớp >= `ty_le_dat`;
     - `nghi_doi` : lệch vượt ngưỡng một cách NHẤT QUÁN – đủ số lần / vị trí như trên, VÀ hướng lệch ổn định
       (MAD của véc-tơ lệch <= `nhat_quan_mm`). Lệch tán loạn = odo trôi / xe trượt, KHÔNG phải tag dời;
     - `chua_ro` : chưa đủ dữ liệu.
   Khung chỉ có ĐÚNG 2 tag mà hai tag cãi nhau thì KHÔNG biết tag nào sai: ghi riêng (`lech_mo_ho`), không
   dùng để kết luận `nghi_doi` (cần >= `n_tag_lech` tag trong khung). Sự đồng ý của 2 tag thì vẫn tính.

   `dung_odo` (mặc định TẮT): thêm kênh chứng cứ phụ – so pose từng tag với ODOMETRY. Mặc định tắt vì odometry
   của xe này không tin được khi chạy lâu (bánh tự lựa kẹt, trượt); số đo odo vẫn luôn được TÍNH và hiện ra
   bảng để người đọc tự đối chiếu, chỉ không được dùng để kết luận.

2. **Chọn tag đặt pose** (`diem_chon`, `chon_tag`): trong các tag "đạt" đang thấy, chấm điểm theo cự ly
   (`d_tot_min_m`..`d_tot_max_m`), góc nhìn gần vuông, sai số chiếu lại nhỏ, số lần đã đạt.

3. **Đề xuất vị trí** (`GopTam`): tâm tag đo được, CHỈ nhận khi pose xe lúc đó được >= 1 tag "đạt" trong cùng
   khung xác nhận. Đủ `de_xuat_n` quan sát và MAD x/y <= `de_xuat_mad_mm` -> "đề xuất thêm" (tag mới) hoặc
   "đề xuất dời" (tag nghi dời), kèm z và yaw bám theo tường gần nhất.
"""
from __future__ import annotations

import math
import statistics

import tag_wls

# Mặc định; apriltag.yaml mục `tin_tag:` ghi đè (navconfig._TINTAG_DEFAULTS giữ bản dùng chung).
NGUONG_MAC_DINH = {
    # --- mục 1: xếp loại
    "xy_mm": 50.0,              # pose từ 1 tag lệch trung vị các tag còn lại tối đa chừng này thì "khớp"
    "yaw_deg": 3.0,
    "n_toi_thieu": 5,           # số lần khớp (hoặc lệch) tối thiểu để kết luận
    "vi_tri_toi_thieu": 2,      # và phải ở ít nhất chừng này vị trí xe khác nhau
    "o_vi_tri_mm": 250.0,       # hai vị trí xe coi là KHÁC nhau khi lệch quá ô này
    "o_huong_deg": 30.0,
    "ty_le_dat": 0.6,           # khớp / tổng số lần xét, tối thiểu, để kết luận "đạt"
    "ty_le_lech": 0.6,          # lệch / tổng, tối thiểu, để kết luận "nghi dời"
    "nhat_quan_mm": 60.0,       # MAD của véc-tơ lệch; lớn hơn = tán loạn -> odo/trượt, không kết luận dời
    "n_tag_lech": 3,            # cần >= chừng này tag trong khung mới dám quy lỗi cho MỘT tag
    # --- kênh chứng cứ phụ: so với odometry (mặc định chỉ TÍNH, không dùng để kết luận)
    "dung_odo": False,
    "xy_odo_mm": 120.0,
    "yaw_odo_deg": 6.0,
    # --- mục 2: chọn tag tốt nhất để đặt pose
    "d_tot_min_m": 0.5,
    "d_tot_max_m": 1.5,
    "view_tot_deg": 35.0,       # góc nhìn lệch pháp tuyến coi là "gần vuông"
    "rms_tot_px": 0.5,
    # --- mục 3 / 4: đề xuất vị trí tag
    "de_xuat_n": 5,
    "de_xuat_mad_mm": 30.0,
}
# Ngưỡng của bộ ước lượng WLS cộng dồn (`tag_wls.py`) nằm CHUNG một mục `tin_tag:` của apriltag.yaml.
NGUONG_MAC_DINH.update(tag_wls.NGUONG_WLS)

TEP_TIN = "tag_tin.json"    # localize (agv-loc) ghi cạnh esp.sock; AGV Map CHỈ ĐỌC. Một bản tên tệp duy nhất.
LOAI = ("dat", "chua_ro", "nghi_doi")
TEN_LOAI = {"dat": "đạt", "chua_ro": "chưa rõ", "nghi_doi": "nghi dời", "moi": "mới"}


def nguong(d=None):
    """Hợp nhất ngưỡng người dùng với mặc định (khoá lạ bị bỏ qua, giữ nguyên kiểu số)."""
    out = dict(NGUONG_MAC_DINH)
    for k, v in (d or {}).items():
        if k in out:
            out[k] = bool(v) if isinstance(out[k], bool) else type(out[k])(v)
    return out


def _wrap(a):
    return math.atan2(math.sin(a), math.cos(a))


def _med(v):
    return statistics.median(v) if v else float("nan")


def _mad(v):
    if not v:
        return float("nan")
    m = statistics.median(v)
    return statistics.median(abs(x - m) for x in v)


def _med_goc(a):
    """Trung vị CHU KỲ của các góc (rad)."""
    if not a:
        return float("nan")
    ref = a[0]
    return _wrap(ref + statistics.median(_wrap(x - ref) for x in a))


def o_vi_tri(pose, ng):
    """Ô (vị trí, hướng) của xe – để đếm "ở >= 2 vị trí khác nhau"."""
    return (round(pose[0] * 1000.0 / ng["o_vi_tri_mm"]), round(pose[1] * 1000.0 / ng["o_vi_tri_mm"]),
            round(math.degrees(pose[2]) / ng["o_huong_deg"]))


# ------------------------------------------------------------------------------------- 1. xếp loại
class TheoDoiTag:
    """Gom chứng cứ của từng tag qua nhiều khung. Gọi `nap_khung` mỗi khung, `xep_loai()` lúc cần."""

    def __init__(self, ng=None, neo=()):
        self.ng = ng if isinstance(ng, dict) else nguong(ng)
        # `neo`: ID người dùng KHAI là chắc chắn chưa dời (lối thoát khi chưa có khung nào thấy >= 2 tag đã biết,
        # vd sa bàn 20/12/2026: mỗi khung chỉ thấy 1 tag trong bảng). Được coi là "đạt", nguồn "neo" – đây là
        # lời khai của người dùng, KHÔNG phải kết quả đo, nên luôn hiện rõ nguồn trong bảng.
        self.neo = {int(i) for i in (neo or ())}
        self.tag = {}
        self.n_khung = 0
        self.n_khung_doi = 0            # số khung dùng được cho phép so chéo (>= 2 tag đã biết)

    def _rec(self, tid):
        return self.tag.setdefault(int(tid), {
            "id": int(tid), "n_xet": 0, "dat": 0, "lech": 0, "lech_mo_ho": 0,
            "o_dat": set(), "o_lech": set(), "dx_mm": [], "dy_mm": [], "dyaw_deg": [], "d_mm": [],
            "n_xet_odo": 0, "dat_odo": 0, "lech_odo": 0, "o_dat_odo": set(), "o_lech_odo": set(),
            "dx_odo_mm": [], "dy_odo_mm": [], "dyaw_odo_deg": [], "d_odo_mm": [],
            "diem": 0.0, "n_thay": 0, "d_m": [], "view_deg": [], "rms_px": [],
        })

    # ---- một khung
    def nap_khung(self, qs, odo=None):
        """`qs` = quan sát các tag ĐÃ BIẾT của MỘT khung, mỗi phần tử dict:
             id, x, y, th (pose xe m/rad tính RIÊNG từ tag đó), và tuỳ chọn d (m), view (độ), rms (px).
           `odo` = (x, y, th) m/rad của xe theo odometry lúc chụp, hoặc None.
        Trả số tag được xét bằng phép so chéo."""
        self.n_khung += 1
        for o in qs:
            r = self._rec(o["id"])
            r["n_thay"] += 1
            for khoa, ten in (("d_m", "d"), ("view_deg", "view"), ("rms_px", "rms")):
                if o.get(ten) is not None:
                    r[khoa].append(float(o[ten]))
            r["diem"] = max(r["diem"], diem_chon(o, self.ng))
        if odo is not None:
            self._nap_odo(qs, odo)
        if len(qs) < 2:
            return 0
        self.n_khung_doi += 1
        o_khung = o_vi_tri(self._pose_khung(qs), self.ng)
        for o in qs:
            # Mốc so sánh: trung vị TẤT CẢ tag trong khung khi có ≥ 3 tag – trung vị của 3 số chịu được một
            # số sai bất kỳ. Lấy "trung vị các tag CÒN LẠI" thì với đúng 3 tag mốc thành TRUNG ĐIỂM của 2 tag
            # kia, nên một tag dời 300 mm kéo cả hai tag tốt ra 150 mm và cả ba cùng bị quy là lệch.
            # Đúng 2 tag: mốc là tag kia (không còn lựa chọn), và `n_tag_lech` giữ cho không ai bị quy lỗi.
            khac = qs if len(qs) >= 3 else [u for u in qs if u is not o]
            mx, my = _med([u["x"] for u in khac]), _med([u["y"] for u in khac])
            mth = _med_goc([u["th"] for u in khac])
            self._cham(self._rec(o["id"]), o, (mx, my, mth), o_khung, len(qs), odo=False)
        return len(qs)

    def _nap_odo(self, qs, odo):
        o_khung = o_vi_tri(odo, self.ng)
        for o in qs:
            self._cham(self._rec(o["id"]), o, odo, o_khung, 99, odo=True)

    def _cham(self, r, o, moc, o_khung, n_tag, odo):
        """Chấm MỘT tag so với mốc (trung vị các tag khác, hoặc pose odometry)."""
        hau = "_odo" if odo else ""
        dx, dy = 1000.0 * (o["x"] - moc[0]), 1000.0 * (o["y"] - moc[1])
        dyaw = math.degrees(_wrap(o["th"] - moc[2]))
        d = math.hypot(dx, dy)
        r["dx" + hau + "_mm"].append(dx)
        r["dy" + hau + "_mm"].append(dy)
        r["dyaw" + hau + "_deg"].append(dyaw)
        r["d" + hau + "_mm"].append(d)
        r["n_xet" + hau] += 1
        lim_xy = self.ng["xy_odo_mm" if odo else "xy_mm"]
        lim_yaw = self.ng["yaw_odo_deg" if odo else "yaw_deg"]
        if d <= lim_xy and abs(dyaw) <= lim_yaw:
            r["dat" + hau] += 1
            r["o_dat" + hau].add(o_khung)
        elif n_tag >= self.ng["n_tag_lech"]:
            r["lech" + hau] += 1
            r["o_lech" + hau].add(o_khung)
        else:
            # đúng 2 tag cãi nhau: không biết tag nào sai -> ghi lại, KHÔNG dùng để kết luận
            r["lech_mo_ho"] += 1

    def _pose_khung(self, qs):
        return (_med([o["x"] for o in qs]), _med([o["y"] for o in qs]), _med_goc([o["th"] for o in qs]))

    # ---- kết luận
    def _xet(self, r, odo):
        """-> ("dat" | "nghi_doi" | None, lý do ngắn)."""
        hau = "_odo" if odo else ""
        ng = self.ng
        dat, lech = r["dat" + hau], r["lech" + hau]
        tong = max(1, r["n_xet" + hau])
        if (dat >= ng["n_toi_thieu"] and len(r["o_dat" + hau]) >= ng["vi_tri_toi_thieu"]
                and dat / tong >= ng["ty_le_dat"]):
            return "dat", "%d/%d lần khớp ở %d vị trí" % (dat, tong, len(r["o_dat" + hau]))
        if (lech >= ng["n_toi_thieu"] and len(r["o_lech" + hau]) >= ng["vi_tri_toi_thieu"]
                and lech / tong >= ng["ty_le_lech"]):
            tan = max(_mad(r["dx" + hau + "_mm"]), _mad(r["dy" + hau + "_mm"]))
            if tan <= ng["nhat_quan_mm"]:
                return "nghi_doi", "%d/%d lần lệch (trung vị %.0f mm) ở %d vị trí, hướng lệch ổn định (MAD %.0f mm)" % (
                    lech, tong, _med(r["d" + hau + "_mm"]), len(r["o_lech" + hau]), tan)
            return None, "lệch %d/%d lần nhưng TÁN LOẠN (MAD %.0f mm > %.0f) – nghi odo trôi / xe trượt, không kết luận" % (
                lech, tong, tan, ng["nhat_quan_mm"])
        return None, ""

    def xep_loai(self):
        """-> {id: dict}. `loai` = dat | chua_ro | nghi_doi; `nguon` = tag | odo | ""."""
        out = {}
        for tid in sorted(set(self.tag) | self.neo):
            r = self._rec(tid)
            loai, nguon, ly = "chua_ro", "", ""
            kq, ly = self._xet(r, odo=False)
            if tid in self.neo and kq != "nghi_doi":
                loai, nguon, ly = "dat", "neo", "người dùng khai tag này chưa dời (không phải kết quả đo)"
            elif kq:
                loai, nguon = kq, "tag"
            elif self.ng["dung_odo"]:
                kq2, ly2 = self._xet(r, odo=True)
                if kq2:
                    loai, nguon, ly = kq2, "odo", ly2
                elif not ly:
                    ly = ly2
            if not ly and loai == "chua_ro":
                ly = ("chưa có khung nào thấy >= 2 tag đã biết" if r["n_xet"] == 0 else
                      "mới %d lần xét ở %d vị trí (cần %d lần / %d vị trí)"
                      % (r["n_xet"], len(r["o_dat"] | r["o_lech"]), self.ng["n_toi_thieu"],
                         self.ng["vi_tri_toi_thieu"]))
            out[tid] = {
                "id": tid, "loai": loai, "nguon": nguon, "ly_do": ly, "diem": round(r["diem"], 3),
                "n_thay": r["n_thay"], "n_xet": r["n_xet"], "dat": r["dat"], "lech": r["lech"],
                "lech_mo_ho": r["lech_mo_ho"], "n_vi_tri": len(r["o_dat"] | r["o_lech"]),
                "lech_mm": _med(r["d_mm"]), "lech_yaw_deg": _med(r["dyaw_deg"]),
                "mad_lech_mm": max(_mad(r["dx_mm"]), _mad(r["dy_mm"])) if r["dx_mm"] else float("nan"),
                "n_xet_odo": r["n_xet_odo"], "dat_odo": r["dat_odo"], "lech_odo": r["lech_odo"],
                "lech_odo_mm": _med(r["d_odo_mm"]), "lech_odo_yaw_deg": _med(r["dyaw_odo_deg"]),
                "mad_lech_odo_mm": max(_mad(r["dx_odo_mm"]), _mad(r["dy_odo_mm"])) if r["dx_odo_mm"] else float("nan"),
                "d_m": _med(r["d_m"]), "view_deg": _med(r["view_deg"]), "rms_px": _med(r["rms_px"]),
            }
        return out

    def nghi_doi(self):
        """Tập ID bị LOẠI khỏi định vị (và khỏi POSE gửi xe)."""
        return {i for i, t in self.xep_loai().items() if t["loai"] == "nghi_doi"}

    def tom_tat(self):
        xl = self.xep_loai()
        return {"n_khung": self.n_khung, "n_khung_doi": self.n_khung_doi, "nguong": dict(self.ng),
                "tag": xl, "nghi_doi": sorted(i for i, t in xl.items() if t["loai"] == "nghi_doi"),
                "dat": sorted(i for i, t in xl.items() if t["loai"] == "dat")}


# ------------------------------------------------------------------------------------- 2. chọn tag đặt pose
def diem_chon(o, ng):
    """Điểm chất lượng MỘT quan sát (0..1, lớn hơn = tốt hơn): cự ly trong dải tốt, góc nhìn gần vuông,
    sai số chiếu lại nhỏ. Thiếu số nào thì coi như trung tính cho số đó."""
    d = o.get("d")
    if d is None:
        p_d = 0.5
    elif ng["d_tot_min_m"] <= d <= ng["d_tot_max_m"]:
        p_d = 1.0
    else:
        xa = ng["d_tot_min_m"] - d if d < ng["d_tot_min_m"] else d - ng["d_tot_max_m"]
        p_d = 1.0 / (1.0 + (xa / max(1e-6, ng["d_tot_max_m"] - ng["d_tot_min_m"])) ** 2)
    v = o.get("view")
    p_v = 0.5 if v is None else 1.0 / (1.0 + (abs(v) / max(1e-6, ng["view_tot_deg"])) ** 2)
    r = o.get("rms")
    p_r = 0.5 if r is None else 1.0 / (1.0 + (abs(r) / max(1e-6, ng["rms_tot_px"])) ** 2)
    return p_d * p_v * p_r


def chon_tag(qs, xl, ng):
    """Chọn tag để ĐẶT POSE khi xe đứng yên. `qs` = quan sát của khung hiện tại, `xl` = `xep_loai()`.

    -> dict {ids, loai_dung, pose, ly_do}: `ids` là tag được chọn (nhiều tag "đạt" -> lấy TRUNG VỊ pose của
    chúng), `pose` = (x, y, th) hoặc None, `loai_dung` = "dat" | "chua_ro" (không có tag đạt nào -> dùng tạm các
    tag chưa rõ, báo rõ trong `ly_do`). Tag "nghi dời" KHÔNG BAO GIỜ được chọn."""
    sach = [o for o in qs if xl.get(int(o["id"]), {}).get("loai") != "nghi_doi"]
    dat = [o for o in sach if xl.get(int(o["id"]), {}).get("loai") == "dat"]
    dung = dat or sach
    if not dung:
        bo = sorted({int(o["id"]) for o in qs} - {int(o["id"]) for o in sach})
        return {"ids": [], "loai_dung": "", "pose": None,
                "ly_do": ("mọi tag đang thấy đều NGHI DỜI (ID %s) – không đặt pose"
                          % ", ".join(map(str, bo)) if bo else "không thấy tag nào")}
    diem = {int(o["id"]): (diem_chon(o, ng) * (0.5 + 0.5 * min(1.0, xl.get(int(o["id"]), {}).get("dat", 0)
                                                               / max(1, 2 * ng["n_toi_thieu"]))))
            for o in dung}
    thu_tu = sorted(dung, key=lambda o: -diem[int(o["id"])])
    pose = (_med([o["x"] for o in thu_tu]), _med([o["y"] for o in thu_tu]), _med_goc([o["th"] for o in thu_tu]))
    ids = [int(o["id"]) for o in thu_tu]
    if dat:
        ly = ("dùng %d tag ĐẠT: %s (trung vị)" % (len(ids), ", ".join("ID%d" % i for i in ids)) if len(ids) > 1
              else "dùng tag ĐẠT tốt nhất: ID%d (điểm %.2f)" % (ids[0], diem[ids[0]]))
    else:
        ly = ("CHƯA có tag nào được xác nhận ĐẠT – tạm dùng %s"
              % ", ".join("ID%d (%s)" % (i, TEN_LOAI.get(xl.get(i, {}).get("loai", "chua_ro"), "?")) for i in ids))
    return {"ids": ids, "loai_dung": "dat" if dat else "chua_ro", "pose": pose, "ly_do": ly}


# ------------------------------------------------------------------------------------- 3/4. đề xuất vị trí
def tuong_gan_nhat(x_mm, y_mm, room):
    """Tường gần tâm tag nhất -> (tên tường, toạ độ dọc tường mm, khoảng cách tới tường mm).
    `room` = {"x": (min, max), "y": (min, max)} mm (biên PHÒNG THẬT)."""
    ung = (("-x", abs(x_mm - room["x"][0]), y_mm), ("+x", abs(x_mm - room["x"][1]), y_mm),
           ("-y", abs(y_mm - room["y"][0]), x_mm), ("+y", abs(y_mm - room["y"][1]), x_mm))
    ten, d, doc = min(ung, key=lambda u: u[1])
    return ten, doc, d


YAW_TUONG = {"+x": 180.0, "-x": 0.0, "+y": -90.0, "-y": 90.0}     # hướng pháp tuyến mặt tag (vào phòng)


class GopTam:
    """Tích luỹ TÂM tag đo được (mục 3, 4). `nap` CHỈ được gọi khi pose xe lúc đó đã được >= 1 tag "đạt"
    trong cùng khung xác nhận – phía gọi chịu trách nhiệm kiểm điều đó."""

    def __init__(self, ng=None):
        self.ng = ng if isinstance(ng, dict) else nguong(ng)
        self.tag = {}

    def nap(self, tag_id, x_m, y_m, z_m, yaw_rad, size_mm=None, xac_nhan=(), d_m=None, view_deg=None, o=None):
        """`o` = ô vị trí xe lúc chụp (`o_vi_tri`): nhiều khung ở CÙNG một chỗ đứng KHÔNG phải nhiều quan sát
        độc lập, `quan_sat_wls` gộp chúng lại theo ô này."""
        r = self.tag.setdefault(int(tag_id), {"x": [], "y": [], "z": [], "yaw": [], "size": [], "boi": set(),
                                              "d": [], "view": [], "o": []})
        r["x"].append(1000.0 * x_m)
        r["y"].append(1000.0 * y_m)
        r["z"].append(1000.0 * z_m)
        r["yaw"].append(float(yaw_rad))
        r["d"].append(None if d_m is None else float(d_m))
        r["view"].append(None if view_deg is None else float(view_deg))
        r["o"].append(o if o is not None else len(r["x"]))      # thiếu ô -> coi mỗi khung một chỗ đứng
        if size_mm:
            r["size"].append(float(size_mm))
        r["boi"].update(int(i) for i in xac_nhan)

    def quan_sat_wls(self, fx_px, size_mac_dinh_mm=168.5):
        """-> {id: [{x_mm, y_mm, z_mm, yaw_rad, sigma_mm, m}]} cho `tag_wls.irls_huber`.

        MỘT quan sát = MỘT chỗ đứng của xe (gộp `m` khung chụp tại đó bằng trung vị), vì các khung chụp liên
        tiếp ở cùng chỗ sai y hệt nhau theo cùng một hướng (cùng extrinsic, cùng pose mốc) – đếm chúng thành
        `m` quan sát độc lập làm σ̂ nhỏ đi √m một cách giả tạo. σ của nhóm: phần nhiễu pixel chia √m, phần
        sai số hệ thống giữ nguyên (`tag_wls.sigma_phan`)."""
        ra = {}
        for tid, r in sorted(self.tag.items()):
            size_m = (statistics.median(r["size"]) if r["size"] else size_mac_dinh_mm) / 1000.0
            nhom = {}
            for k in range(len(r["x"])):
                nhom.setdefault(r["o"][k], []).append(k)
            qs = []
            for _, ks in sorted(nhom.items(), key=lambda kv: str(kv[0])):
                phan = [tag_wls.sigma_phan(r["d"][k], r["view"][k], size_m, fx_px, self.ng) for k in ks]
                nen = statistics.median(p[0] for p in phan)
                sau = statistics.median(p[1] for p in phan)
                qs.append({"x_mm": _med([r["x"][k] for k in ks]), "y_mm": _med([r["y"][k] for k in ks]),
                           "z_mm": _med([r["z"][k] for k in ks]),
                           "yaw_rad": _med_goc([r["yaw"][k] for k in ks]),
                           "sigma_mm": math.hypot(nen, sau / math.sqrt(len(ks))), "m": len(ks)})
            ra[tid] = qs
        return ra

    def de_xuat(self, room, tags=None, moi_can_xac_nhan=True):
        """-> [dict] mỗi ID đã tích luỹ: trung vị x/y/z/yaw, MAD, tường gần nhất, so với bảng tag hiện hành.
        `tags` = {id: navconfig.Tag} để tính cột "cũ" và "lệch"."""
        tags = tags or {}
        ra = []
        for tid, r in sorted(self.tag.items()):
            n = len(r["x"])
            mx, my, mz = _med(r["x"]), _med(r["y"]), _med(r["z"])
            myaw = math.degrees(_med_goc(r["yaw"]))
            mad_x, mad_y = _mad(r["x"]), _mad(r["y"])
            tuong, doc, d_tuong = tuong_gan_nhat(mx, my, room)
            cu = tags.get(tid)
            d = {"id": tid, "n": n, "x_mm": mx, "y_mm": my, "z_mm": mz, "yaw_deg": myaw,
                 "mad_x_mm": mad_x, "mad_y_mm": mad_y, "size_mm": _med(r["size"]) if r["size"] else None,
                 "tuong": tuong, "doc_mm": doc, "d_tuong_mm": d_tuong, "yaw_tuong_deg": YAW_TUONG[tuong],
                 "boi": sorted(r["boi"]), "moi": cu is None,
                 "cu_x_mm": None if cu is None else 1000.0 * cu.x, "cu_y_mm": None if cu is None else 1000.0 * cu.y,
                 "cu_z_mm": None if cu is None else 1000.0 * cu.z,
                 "lech_mm": None if cu is None else math.hypot(mx - 1000.0 * cu.x, my - 1000.0 * cu.y)}
            thieu = []
            if n < self.ng["de_xuat_n"]:
                thieu.append("mới %d quan sát (cần %d)" % (n, self.ng["de_xuat_n"]))
            if max(mad_x, mad_y) > self.ng["de_xuat_mad_mm"]:
                thieu.append("MAD %.0f mm > %.0f" % (max(mad_x, mad_y), self.ng["de_xuat_mad_mm"]))
            if moi_can_xac_nhan and not r["boi"]:
                thieu.append("chưa có tag ĐẠT nào xác nhận pose xe")
            d["thieu"] = thieu
            d["quyet_dinh"] = ("chưa đủ: " + "; ".join(thieu) if thieu else
                               ("đề xuất thêm" if cu is None else "đề xuất dời"))
            d["ap_dung_duoc"] = not thieu
            ra.append(d)
        return ra


def op_tag(d, size_mac_dinh_mm=168.5):
    """Một dòng đề xuất -> thao tác cho `tag_table.apply_batch` (thẻ Tag của AGV Map ghi apriltag.yaml).
    KHÔNG ghi gì ở đây."""
    return {"thao_tac": "them" if d["moi"] else "sua", "id": int(d["id"]),
            "id_cu": None if d["moi"] else int(d["id"]), "tuong": d["tuong"],
            "doc_mm": round(float(d["doc_mm"])), "z_mm": round(float(d["z_mm"])),
            "size_mm": round(float(d["size_mm"] or size_mac_dinh_mm), 1)}
