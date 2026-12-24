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

TRUOC_MM = 250                                    # điểm tính "ô trước mặt": cách tâm trục theo hướng θ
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


def o_va_nhan(why, ben, x_mm, y_mm, th_rad):
    """-> (ô, nhãn). TOF: ô trước mặt. BUMP: ô ở góc xe bị chạm (suy từ bên + hướng lúc chạm);
    không rõ bên / chạm cả hai bên: ô trước mặt."""
    o = lap_duong.o_cua(x_mm + TRUOC_MM * math.cos(th_rad), y_mm + TRUOC_MM * math.sin(th_rad))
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


def ly_do_khong_them(o, hinh, o_xe, o_moc, khung):
    x, y = lap_duong.tam(o)
    if o == o_xe:
        return "là ô xe đang đứng"
    if o in o_moc:
        return "là ô có mốc"
    if not tuong_phong.trong_khung(khung, x, y):
        return "ngoài diện tích chạy"
    if da_co(hinh, o):
        return "đã có chướng ngại"
    return ""


def hinh_moi(hinh, o, nhan, gio, luc):
    """Hình vuông đúng một ô, thao tác như hình vẽ tay."""
    x, y = lap_duong.tam(o)
    nua = lap_duong.CELL_MM // 2
    return {"type": "rect", "points": [[x - nua, y - nua], [x + nua, y + nua]], "width_mm": NET_MM,
            "so": max((h.get("so", 0) for h in hinh), default=0) + 1, "tu_dong": nhan, "gio": gio, "luc": luc}
