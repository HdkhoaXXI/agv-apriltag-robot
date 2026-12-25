# -*- coding: utf-8 -*-
"""Vật cản tự phát hiện, mức A (2.0.0). Thuần Python: chỉ tính ô, không đọc / ghi tệp, không gửi gì.

Nguồn (firmware): ``$EVT,PAUSE,TOF`` và ``$EVT,PAUSE,BUMP``; bên cản lấy từ ``$EVT,LIMIT,L|R[,<hướng>]``
gửi ngay trước đó.

**Khung xe 4 cản (2026-12-20).** Bốn công tắc ở 4 góc nhưng chỉ hai chân đọc (mắc song song từng bên:
GPIO35 = trước trái // sau trái, GPIO21 = trước phải // sau phải), nên chân chỉ nói BÊN. Firmware suy
TRƯỚC / SAU từ hướng chuyển động 200 ms trước lúc chạm và gửi kèm trường thứ hai ``F|B|CCW|CW|0``
(``ESP32_AGV/include/bump_dir_core.h`` – bảng suy luận gốc). Ở đây chỉ *dùng lại* bảng đó để chọn ô vẽ:
cản sau thì ô nằm SAU xe (θ + 180°), lệch trái / phải theo bên. Không rõ hướng → vẽ như bản cũ (ô trước
mặt lệch bên), nhãn "cản ?".
"""
import math

import lap_duong
from lap_duong import tuong_phong            # pi_nav, lap_duong đã đặt sys.path

TRUOC_MM = 250                                    # điểm tính "ô trước mặt" khi không có số đo ToF: cách tâm trục
TOF_XA_MM = 2000                                  # >= mức này firmware coi là "ngoài tầm" (TOF_MAX_VALID_MM)
DA_CO = "đã có chướng ngại"
NET_MM = 1                                        # nét của hình ô tự động (check_shapes đòi > 0)
_HUONG = ((1, 0), (0, 1), (-1, 0), (0, -1))       # +x, +y, −x, −y (ngược chiều kim đồng hồ)
# (bên, hướng lúc chạm) -> góc xe. GIỐNG HỆT bumpSpotOf() của firmware; sửa một bên phải sửa cả hai.
_GOC = {("L", "F"): "TT", ("R", "F"): "TP",
        ("L", "B"): "ST", ("R", "B"): "SP",
        ("L", "CCW"): "ST", ("R", "CCW"): "TP",   # quay trái: sau trái quét về sau, trước phải quét tới trước
        ("L", "CW"): "TT", ("R", "CW"): "SP"}
NHAN_GOC = {"TT": "cản TT", "TP": "cản TP", "ST": "cản ST", "SP": "cản SP"}


def goc_can(ben, huong):
    """("L"|"R", "F"|"B"|"CCW"|"CW"|"0"|None) -> "TT"|"TP"|"ST"|"SP"|None (None = không suy được)."""
    return _GOC.get((ben, huong))


def _ben_huong(ben):
    """Chuẩn hoá tham số `ben`: dict {bên: hướng} (mới) hoặc set {bên} (bản cũ) -> (bên, hướng) | (None, None)."""
    if isinstance(ben, dict):
        d = ben
    else:
        d = {s: None for s in (ben or ())}
    if len(d) != 1:
        return None, None                      # không bên nào, hoặc chạm cả hai bên
    s, h = next(iter(d.items()))
    return (s, h) if s in ("L", "R") else (None, None)


def tam_vat_mm(tof_mm, mat_tof_mm):
    """Khoảng cách tâm trục → tâm vật theo hướng xe: mặt ToF cách tâm trục `mat_tof_mm` + số đo. Thiếu số nào → 250."""
    if type(tof_mm) not in (int, float) or type(mat_tof_mm) not in (int, float) or not 0 <= tof_mm < TOF_XA_MM:
        return TRUOC_MM
    return mat_tof_mm + tof_mm


def o_va_nhan(why, ben, x_mm, y_mm, th_rad, tof_mm=None, mat_tof_mm=None):
    """-> (ô, nhãn). TOF: ô chứa tâm vật (`tam_vat_mm`). BUMP: ô ở góc xe bị chạm (suy từ bên + hướng lúc chạm);
    không rõ bên / chạm cả hai bên: ô trước mặt."""
    d = tam_vat_mm(tof_mm, mat_tof_mm) if why == "TOF" else TRUOC_MM
    o = lap_duong.o_cua(x_mm + d * math.cos(th_rad), y_mm + d * math.sin(th_rad))
    if why == "TOF":
        return o, "ToF"
    s, huong = _ben_huong(ben)
    if s is None:
        return o, "cản"
    k = int(round(th_rad / (math.pi / 2))) % 4
    goc = goc_can(s, huong)
    if goc in ("ST", "SP"):                    # cản SAU: điểm gốc nằm sau xe (θ + 180°)
        o = lap_duong.o_cua(x_mm - TRUOC_MM * math.cos(th_rad), y_mm - TRUOC_MM * math.sin(th_rad))
    dx, dy = _HUONG[(k + (1 if s == "L" else -1)) % 4]       # lệch sang bên của chính công tắc đó
    return (o[0] + dx, o[1] + dy), NHAN_GOC.get(goc, "cản ?")


def da_co(hinh, o):
    """Tâm ô đã nằm trong / trên một hình (kể cả hình đang ẩn)."""
    p = lap_duong.tam(o)
    for h in hinh:
        doan, dac, nua = lap_duong._hinh(h)
        if (dac and lap_duong._trong_da_giac(p, dac)) or any(
                lap_duong.cach_doan(p, a, b) <= nua for a, b in doan):
            return True
    return False


def kep(o, khung):
    """Đưa ô về ô gần nhất trong lưới bản đồ (khung bao của diện tích chạy)."""
    b, c = tuong_phong.bao(khung), lap_duong.CELL_MM
    i0, j0 = lap_duong.o_cua(b["x_min_mm"], b["y_min_mm"])
    i1, j1 = (b["x_max_mm"] - lap_duong.X0_MM) // c - 1, (b["y_max_mm"] - lap_duong.Y0_MM) // c - 1
    return (int(max(i0, min(i1, o[0]))), int(max(j0, min(j1, o[1]))))


def ly_do_khong_them(o, hinh, o_xe, o_moc, khung, tof=False):
    """"" = thêm ô. `tof`: ô do ToF luôn được ghi (trên mốc, dưới xe, ngoài diện tích chạy), chỉ không nhân đôi hình."""
    if tof:
        return DA_CO if da_co(hinh, o) else ""
    x, y = lap_duong.tam(o)
    if o == o_xe:
        return "là ô xe đang đứng"
    if o in o_moc:
        return "là ô có mốc"
    if not tuong_phong.trong_khung(khung, x, y):
        return "ngoài diện tích chạy"
    if da_co(hinh, o):
        return DA_CO
    return ""


def tof_chan(hinh, moc, khung=None):
    """{ô mốc: [hình ô ToF tự động trùng mốc đó]}. Không tính 8 ô quanh, ô "cản" và hình vẽ tay."""
    ra = {}
    for h in hinh:
        if h.get("tu_dong") == "ToF":
            o = lap_duong.BanDoChan([h], *lap_duong.doc_cau_hinh(), khung=khung).o
            for m in set(moc) & o:
                ra.setdefault(m, []).append(h)
    return ra


def hinh_moi(hinh, o, nhan, gio, luc):
    """Hình vuông đúng một ô, thao tác như hình vẽ tay."""
    x, y = lap_duong.tam(o)
    nua = lap_duong.CELL_MM // 2
    return {"type": "rect", "points": [[x - nua, y - nua], [x + nua, y + nua]], "width_mm": NET_MM,
            "so": max((h.get("so", 0) for h in hinh), default=0) + 1, "tu_dong": nhan, "gio": gio, "luc": luc}
