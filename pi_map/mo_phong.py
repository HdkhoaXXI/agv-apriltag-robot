# -*- coding: utf-8 -*-
"""MÔ PHỎNG lộ trình để xem trước (1.6.2). Thuần Python, không I/O, KHÔNG gửi gì tới ESP.

Đi theo đúng thứ tự của ``ctl_lotrinh``: mỗi ``GOTO`` = quay tại chỗ (lệch hướng > 5°) rồi đi thẳng; ``Xoay`` ở mốc
thật; lặp vòng bắt đầu từ mốc b, nghỉ ``NGHI_S``. Thời gian chỉ ƯỚC LƯỢNG: lấy hằng số firmware (hình thang vận tốc),
không tính trượt, sửa hướng, chờ ``POSE``, lệnh ``v`` / ``acc`` đã đổi trên xe.

Hằng số = ``config.h`` / ``board_new.h`` (``tests/test_lotrinh_ve.py`` kiểm khớp).
"""
from __future__ import annotations

import math

import lap_duong

V_MM_S = 140.0          # V_MAX_M_S
GIA_TOC = 300.0         # MOVE_ACC_MM_S2
B_MM = 169.0            # WHEEL_BASE_MM (xe mới)
W_MAX = 1.5             # W_MAX_RAD_S
LECH_HUONG = 0.087      # FOLLOW_AIM_TOL_RAD
LANG_S = 0.5            # MOVE_SETTLE_MS
NGHI_S = 3.0            # ctl_lotrinh.ROUND_REST_S


def duong_thuc(bd, dau, cuoi):
    """Ô lần lượt xe đi từ `dau` tới `cuoi`, lập lại ở mỗi điểm rẽ như bộ điều phối. None = không có đường."""
    ra, c = [dau], dau
    for _ in range(len(bd.o_lap)):
        d = bd.duong(c, cuoi)
        if d is None:
            return None
        if c == cuoi:
            return ra
        n = lap_duong.diem_re(d)[0]
        while c != n:                       # hai điểm rẽ cùng hàng / cột: điền các ô ở giữa
            c = (c[0] + (n[0] > c[0]) - (n[0] < c[0]), c[1] + (n[1] > c[1]) - (n[1] < c[1]))
            ra.append(c)
    return None


def thoi_gian(quang, v, a=GIA_TOC):
    if quang <= 0:
        return 0.0
    return quang / v + v / a if quang >= v * v / a else 2.0 * math.sqrt(quang / a)


def _goc(a):
    return math.atan2(math.sin(a), math.cos(a))


class _Xe:
    def __init__(self, x, y, th):
        self.x, self.y, self.th, self.buoc = x, y, th, []

    def them(self, loai, t, x, y, th, moc):
        self.buoc.append({"loai": loai, "t": round(t, 3), "x0": self.x, "y0": self.y, "h0": self.th,
                          "x1": x, "y1": y, "h1": th, "moc": moc, "het": False})
        self.x, self.y, self.th = x, y, th

    def quay(self, goc, moc, loai="quay"):
        w = min(2.0 * V_MM_S / B_MM, W_MAX)
        cung = abs(goc) * B_MM / 2.0
        self.them(loai, thoi_gian(cung, w * B_MM / 2.0) + LANG_S, self.x, self.y, self.th + goc, moc)

    def goto(self, o, moc):
        x, y = lap_duong.tam(o)
        dx, dy = x - self.x, y - self.y
        d = math.hypot(dx, dy)
        if d <= lap_duong.LECH_TAM_MM:
            return
        goc = _goc(math.atan2(dy, dx) - self.th)
        if abs(goc) > LECH_HUONG:
            self.quay(goc, moc)
        self.them("thang", thoi_gian(d, V_MM_S) + LANG_S, x, y, self.th, moc)


def _doan(xe, bd, co_hinh, mocs, chi_so):
    """Đi qua các mốc `chi_so`; trả "" hoặc lý do không đi được."""
    for k in chi_so:
        cell, xoay = mocs[k]
        dau = lap_duong.o_cua(xe.x, xe.y)
        ten = chr(97 + k)
        if co_hinh:                                     # bộ điều phối: về tâm ô trước nếu lệch
            diem, _, why = lap_duong.ke_hoach(bd, xe.x, xe.y, cell)
            if why:
                return f"tới mốc {ten}: {why}"
            if diem[0] == dau:
                xe.goto(dau, k)
        duong = duong_thuc(bd, dau, cell)
        if duong is None:
            return f"tới mốc {ten}: không có đường"
        for o in (lap_duong.diem_re(duong) or [cell]):
            xe.goto(o, k)
        if xoay:
            xe.quay(math.radians(xoay), k, "xoay")
        if not xe.buoc or xe.buoc[-1]["moc"] != k:       # đã đứng sẵn ở mốc
            xe.them("dung", 0.0, xe.x, xe.y, xe.th, k)
        xe.buoc[-1]["het"] = True
    return ""


def mo_phong(bd, co_hinh, mocs, x, y, th, bo=()):
    """`bo` = chỉ số các mốc lượt chạy sẽ bỏ qua. `mocs` = [(ô, xoay độ)]. → {"vong1": [bước], "lap": [bước] (rỗng nếu lộ trình không khép), "loi"}."""
    xe = _Xe(x, y, th)
    loi = _doan(xe, bd, co_hinh, mocs, [k for k in range(len(mocs)) if k not in bo])
    vong1, lap = xe.buoc, []
    if not loi and len(mocs) >= 3 and mocs[0][0] == mocs[-1][0]:
        xe.buoc = []
        xe.them("dung", NGHI_S, xe.x, xe.y, xe.th, 0)
        loi = _doan(xe, bd, co_hinh, mocs, [k for k in range(1, len(mocs)) if k not in bo])
        lap = xe.buoc
    return {"vong1": vong1, "lap": lap, "loi": loi}
