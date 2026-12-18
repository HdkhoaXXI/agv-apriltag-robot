# -*- coding: utf-8 -*-
"""Vật cản tự phát hiện, mức A (2.0.0). Thuần Python: chỉ tính ô, không đọc / ghi tệp, không gửi gì.

Nguồn (firmware): ``$EVT,PAUSE,TOF`` và ``$EVT,PAUSE,BUMP``; bên cản lấy từ ``$EVT,LIMIT,L|R`` gửi ngay trước đó.
"""
import math

import lap_duong
from lap_duong import tuong_phong            # pi_nav, lap_duong đã đặt sys.path

TRUOC_MM = 250                                    # điểm tính "ô trước mặt": cách tâm trục theo hướng θ
NET_MM = 1                                        # nét của hình ô tự động (check_shapes đòi > 0)
_HUONG = ((1, 0), (0, 1), (-1, 0), (0, -1))       # +x, +y, −x, −y (ngược chiều kim đồng hồ)


def o_va_nhan(why, ben, x_mm, y_mm, th_rad):
    """-> (ô, nhãn). TOF: ô trước mặt. BUMP một bên: ô bên trái / phải của ô trước mặt; không rõ bên: ô trước mặt."""
    o = lap_duong.o_cua(x_mm + TRUOC_MM * math.cos(th_rad), y_mm + TRUOC_MM * math.sin(th_rad))
    if why == "TOF":
        return o, "ToF"
    if ben not in ({"L"}, {"R"}):
        return o, "cản"
    k = int(round(th_rad / (math.pi / 2))) % 4
    dx, dy = _HUONG[(k + (1 if ben == {"L"} else -1)) % 4]
    return (o[0] + dx, o[1] + dy), "cản T" if ben == {"L"} else "cản P"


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
