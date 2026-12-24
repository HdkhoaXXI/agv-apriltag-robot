# -*- coding: utf-8 -*-
"""LỘ TRÌNH DÒ TAG: điểm dừng (tâm ô) trong vùng chạy + hướng dừng mỗi điểm sao cho camera quét hết vòng
quanh xe. Điểm cuối = điểm đầu (xe về chỗ xuất phát).

Từ AGV Map 2.4.0 (người dùng yêu cầu 2026-12-19) ở đây KHÔNG dùng bảng tag / ID / toạ độ tag: chế độ dò là
lúc chưa tin được bảng tag. Độ phủ tường (`phu_tuong`) vẫn được tính để CHẤM và vẽ.

Bản 2.4.1 (người dùng yêu cầu 2026-12-19) đổi ĐỀ XUẤT mặc định thành **mẫu 4 góc hình vuông quanh gốc**:
điểm 0 = ô gốc (ô xe), rồi 4 ô chéo kề gốc theo chiều ngược kim đồng hồ ((+k;+k) → (−k;+k) → (−k;−k) →
(+k;−k)), rồi về gốc. Mỗi góc quét đúng một cung 90° HƯỚNG RA NGOÀI (0…90, 90…180, 180…270, 270…360), các
hướng dừng chia đều trong cung theo FOV ngang nên có chồng lấn nhỏ; bốn cung ghép lại đủ 360°.
Mẫu này KHÔNG tự dời điểm: góc nào phạm luật firmware thì báo để người dùng tự sửa (hoặc giảm cạnh `o_canh`).

Luật đi lại là đúng của firmware qua `tuong_phong.o_lap` (phép HỘP của `gridPlanOk`).
"""
from __future__ import annotations

import math

import phu_tuong
import tuong_phong

DIEM_TOI_THIEU, DIEM_TOI_DA = 4, 8
HUONG_TOI_DA = 4
PHU_MOI_DOAN = phu_tuong.PHU_MOI_DOAN  # mỗi đoạn tường cần >= 2 điểm
V_QUET_MM_S = 120.0                   # = SCAN_VMAX_MM_S của firmware
V_QUAY_DEG_S = 30.0                   # ước lượng thô
O_MM = tuong_phong.O_MM

O_CANH_MIN, O_CANH_MAX, O_CANH_MD = 1, 3, 1      # cạnh NỬA hình vuông, tính bằng ô
CUNG_DEG = 90                                    # mỗi góc quét một cung 90° ra ngoài
GOC_LECH = ((1, 1), (-1, 1), (-1, -1), (1, -1))  # thứ tự đi vòng (ngược kim đồng hồ)
GOC_CUNG = ((0, 90), (90, 180), (180, 270), (270, 360))


def tam_mm(i, j):
    return tuong_phong.tam_o(i, j)


def o_tu_mm(x_mm, y_mm):
    """Ô chứa một điểm (cùng lưới firmware)."""
    return (int(math.floor((x_mm - tuong_phong.LUOI_X0) / O_MM)),
            int(math.floor((y_mm - tuong_phong.LUOI_Y0) / O_MM)))


def _chuan_huong(h):
    """Đưa về số nguyên độ trong (-180, 180]."""
    h = int(round(h)) % 360
    return h - 360 if h > 180 else h


def so_huong_cung(cam):
    """Số hướng dừng trong một cung 90°: chia đều theo FOV ngang, có chồng lấn nhỏ (47° -> 3 hướng 0/45/90)."""
    fov = float((cam or {}).get("fov_x_deg") or 0) or CUNG_DEG
    return max(2, min(HUONG_TOI_DA, int(math.ceil(CUNG_DEG / fov)) + 1))


def huong_cung(a, b, n):
    """n hướng chia đều trong cung [a; b] (kể cả hai đầu)."""
    return [_chuan_huong(a + (b - a) * k / (n - 1)) for k in range(n)]


def o_goc(khung, xe=None):
    """Ô gốc của mẫu 4 góc: ô chứa XE nếu biết, không thì ô chứa gốc bản đồ (0, 0)."""
    if xe:
        return o_tu_mm(xe[0], xe[1])
    return o_tu_mm(0, 0)


def goc_quet(diem, fov_deg):
    """Vòng quét quanh xe: hợp các cung [h − fov/2; h + fov/2] của MỌI hướng ở MỌI điểm.
    -> {"tong_deg": tổng độ đã quét (<= 360), "ho": [[đầu, cuối], …] các cung còn HỞ (độ trong (-180; 180])}"""
    nua = float(fov_deg or 0) / 2.0
    cung = []
    for p in diem or []:
        for h in (p.get("huong") or []) if isinstance(p, dict) else []:
            a = (float(h) - nua) % 360.0
            cung.append((a, a + 2 * nua))
    if not cung:
        return {"tong_deg": 0.0, "ho": [[-180, 180]]}
    if 2 * nua >= 360:
        return {"tong_deg": 360.0, "ho": []}
    manh = []                                                  # cắt về [0; 360) rồi hợp lại
    for a, b in cung:
        manh.append((a, min(b, 360.0)))
        if b > 360.0:
            manh.append((0.0, b - 360.0))
    lien = []
    for x, y in sorted(manh):
        if y - x <= 1e-9:
            continue
        if lien and x <= lien[-1][1] + 1e-9:
            lien[-1][1] = max(lien[-1][1], y)
        else:
            lien.append([x, y])
    tong = sum(y - x for x, y in lien)
    if len(lien) > 1 and lien[0][0] <= 1e-9 and lien[-1][1] >= 360 - 1e-9:
        lien = [[lien[-1][0] - 360.0, lien[0][1]]] + lien[1:-1]   # cung vắt qua 0° -> một cung
    ho = []
    for k, (x, y) in enumerate(lien):
        ke = lien[(k + 1) % len(lien)][0] + (360.0 if k + 1 == len(lien) else 0.0)
        if ke - y > 1e-6:
            ho.append([_chuan_huong(y), _chuan_huong(ke)])
    return {"tong_deg": round(min(360.0, tong), 1), "ho": ho}


def sinh(khung, tuong, cam, so_vong=2, dung_ms=3000, doans=None, goc=None, o_canh=O_CANH_MD, xe=None):
    """Kế hoạch dò tag theo mẫu 4 góc hình vuông quanh gốc (2.4.1).

    `goc` = ô gốc (i, j); để trống thì lấy ô của `xe` (x_mm, y_mm) hoặc ô chứa gốc bản đồ.
    `o_canh` = cạnh NỬA hình vuông (1..3 ô). Không tự dời điểm phạm luật firmware: chỉ `canh_bao`.
    `doans` tính sẵn (`phu_tuong.doan_tuong`) thì dùng lại. Trả dict như `kiem` chờ."""
    canh_bao = []
    hc = tuong_phong.hinh_cam(khung)
    if doans is None:
        doans = phu_tuong.doan_tuong(tuong)
    try:
        k = int(o_canh)
    except (TypeError, ValueError):
        k = O_CANH_MD
    k = max(O_CANH_MIN, min(O_CANH_MAX, k))
    gi, gj = goc if goc else o_goc(khung, xe)
    n = so_huong_cung(cam)
    diem, o = [], tuong_phong.o_lap(khung)

    def them(i, j, hs):
        x, y = tam_mm(i, j)
        diem.append({"i": i, "j": j, "x_mm": x, "y_mm": y, "huong": list(hs)})

    them(gi, gj, [])                                           # điểm 0 = gốc (chỉ đi qua, không quay)
    for (di, dj), (a, b) in zip(GOC_LECH, GOC_CUNG):
        them(gi + di * k, gj + dj * k, huong_cung(a, b, n))
    them(gi, gj, [])                                           # về chỗ xuất phát
    if (gi, gj) not in o:
        canh_bao.append("Ô gốc (%d;%d) không lập đường được theo luật firmware: chọn lại ô gốc." % (gi, gj))
    xau = [(p["i"], p["j"]) for p in diem[1:-1] if (p["i"], p["j"]) not in o]
    if xau:
        canh_bao.append("Góc phạm luật firmware (lề tường / khoảng quay / ô chặn): %s – sửa tay hoặc giảm cạnh "
                        "hình vuông (đang %d ô)." % (", ".join("ô %d;%d" % c for c in xau), k))
    kq = {"diem": diem, "so_vong": so_vong, "dung_ms": dung_ms, "canh_bao": canh_bao, "o_canh": k}
    if cam:
        tt = phu_tuong.tom_tat(doans, phu_tuong.dem_phu(cam, diem, doans, tuong, hc))
        if tt["n_do"] or tt["n_vang"]:
            canh_bao.append("Phủ tường %.0f %% chu vi từ >= %d điểm; còn %d đoạn chưa quét, %d đoạn chỉ 1 điểm."
                            % (tt["phan_tram"], PHU_MOI_DOAN, tt["n_do"], tt["n_vang"]))
    return kq


def kiem(ke_hoach, khung):
    """Luật firmware cho kế hoạch (cả bản người dùng sửa tay) -> list lỗi (rỗng = hợp lệ).
    Mỗi điểm là TÂM một ô lập đường được (`o_lap` = gridPlanOk); 0..4 hướng; điểm cuối = điểm đầu; số vòng / thời gian dừng."""
    loi = []
    o = tuong_phong.o_lap(khung)
    ds = ke_hoach.get("diem") or []
    if not DIEM_TOI_THIEU <= len(ds) - 1 <= DIEM_TOI_DA:
        loi.append("số điểm quét phải từ %d đến %d (chưa tính điểm về)" % (DIEM_TOI_THIEU, DIEM_TOI_DA))
    for k, p in enumerate(ds):
        try:
            i, j = int(p["i"]), int(p["j"])
        except (KeyError, TypeError, ValueError):
            loi.append("điểm %d: thiếu ô (i, j)" % k)
            continue
        if (i, j) not in o:
            loi.append("điểm %d: ô (%d;%d) không lập đường được theo luật firmware (lề tường / khoảng quay / ô chặn)"
                       % (k, i, j))
        if (p.get("x_mm"), p.get("y_mm")) != tam_mm(i, j):
            loi.append("điểm %d: toạ độ không phải TÂM ô (%d;%d) = %s" % (k, i, j, tam_mm(i, j)))
        hs = p.get("huong") or []
        if len(hs) > HUONG_TOI_DA or any(type(h) is not int or not -180 < h <= 180 for h in hs) \
                or len(set(hs)) != len(hs):
            loi.append("điểm %d: hướng phải là <= %d số nguyên khác nhau trong (-180; 180] độ" % (k, HUONG_TOI_DA))
        if k == len(ds) - 1 and hs:
            loi.append("điểm cuối (về chỗ xuất phát) không có hướng dừng")
    if len(ds) >= 2 and (ds[0].get("i"), ds[0].get("j")) != (ds[-1].get("i"), ds[-1].get("j")):
        loi.append("điểm cuối phải trùng điểm đầu")
    if not (type(ke_hoach.get("so_vong")) is int and 1 <= ke_hoach["so_vong"] <= 20):
        loi.append("số vòng phải là số nguyên 1..20")
    if not (type(ke_hoach.get("dung_ms")) is int and 500 <= ke_hoach["dung_ms"] <= 30000):
        loi.append("thời gian dừng phải là số nguyên 500..30000 ms")
    return loi


def uoc_luong_s(ke_hoach):
    """Ước lượng thô tổng thời gian quét (giây): đường thẳng giữa các điểm ở 120 mm/s + quay + dừng."""
    t = 0.0
    ds = ke_hoach["diem"]
    for k, p in enumerate(ds):
        if k:
            q = ds[k - 1]
            t += math.hypot(p["x_mm"] - q["x_mm"], p["y_mm"] - q["y_mm"]) / V_QUET_MM_S + 2.0   # +2 s tăng/giảm tốc
        n = len(p["huong"])
        t += n * (ke_hoach["dung_ms"] / 1000.0 + 1.0 + 90.0 / V_QUAY_DEG_S)
    return t * ke_hoach["so_vong"]
