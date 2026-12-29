# -*- coding: utf-8 -*-
"""RA KHỎI BIÊN (thử nghiệm, người dùng duyệt 2026-12-26): hướng nào đi thẳng là thoát được vùng sát biên / hình cấm.

Thuần Python, không I/O, không gửi gì. CÙNG luật và cùng kết luận với ``ESP32_AGV/include/exit_core.h``
(``tests/test_thoat_bien.py`` biên dịch chính file đó để so). Kết quả ở đây CHỈ để vẽ và báo trước: lúc nhận ``$EXIT`` ESP32
tự kiểm lại bằng pose của nó. Sửa luật một bên thì sửa cả hai.

Riêng lớp ``VatCan`` CHỈ CÓ Ở WEB, ESP32 không biết: ô vật cản trên bản đồ (ToF / cản tự thêm, hình vẽ tay). Nó chỉ LOẠI BỚT hướng
mà ``Phong`` cho đi, không bao giờ mở thêm; ``Phong`` không biết tới nó nên vẫn so được với exit_core.h.
"""
from __future__ import annotations

import math
from pathlib import Path
import sys
import threading
import time

_PI_NAV = str(Path(__file__).resolve().parent.parent / "pi_nav")
if _PI_NAV not in sys.path:
    sys.path.append(_PI_NAV)
import lap_duong                                                      # noqa: E402
import tuong_phong                                                    # noqa: E402

LE_MM, QUAY_MM, O_MM = tuong_phong.LE_MM, tuong_phong.QUAY_MM, tuong_phong.O_MM     # đọc từ config.h
MAX_MM = tuong_phong.hang_so_fw("EXIT_MAX_MM")
BUOC_MM = tuong_phong.hang_so_fw("EXIT_STEP_MM")
MAT_MM = tuong_phong.hang_so_fw("EXIT_LOSS_MM")
THEM_MM = tuong_phong.hang_so_fw("EXIT_EXTRA_MM")
MEP_DO = 6                     # hướng tốt nhất chừa mỗi mép quạt bấy nhiêu độ
OK, ROOM, CLEAR, NARROW, WALL = "OK", "ROOM", "CLEAR", "NARROW", "WALL"
VAT = "VAT"                    # chỉ ở web: có vật cản trên quãng sẽ đi (không có trong exit_core.h)


class Phong:
    """Khung chạy -> biên + hình cấm + ô lập đường, như firmware nhận trong config_room.h."""

    def __init__(self, khung):
        b = tuong_phong.bao(khung)
        self.x0, self.x1, self.y0, self.y1 = b["x_min_mm"], b["x_max_mm"], b["y_min_mm"], b["y_max_mm"]
        self.hinh = [(r["x_min_mm"], r["y_min_mm"], r["x_max_mm"], r["y_max_mm"]) for r in tuong_phong.hinh_cam(khung)]
        self.o_lap = tuong_phong.o_lap(khung)

    def cach(self, x, y, hinh=None):
        """Khoảng cách tới 4 biên (+x, −x, +y, −y) rồi từng hình; hình: số lớn nhất trong 4 phía (phép HỘP)."""
        return [self.x1 - x, x - self.x0, self.y1 - y, y - self.y0] + \
            [max(a - x, x - c, b - y, y - d) for a, b, c, d in (self.hinh if hinh is None else hinh)]

    def phia(self, x, y):
        """Khoảng cách nhỏ nhất về mỗi phía +x, −x, +y, −y."""
        q = [self.x1 - x, x - self.x0, self.y1 - y, y - self.y0]
        for a, b, c, d in self.hinh:
            g = (a - x, x - c, b - y, y - d)
            k = g.index(max(g))
            q[k] = min(q[k], g[k])
        return q

    def da_ra(self, x, y, d):
        return min(d) >= QUAY_MM and (math.floor((x - tuong_phong.LUOI_X0) / O_MM),
                                      math.floor((y - tuong_phong.LUOI_Y0) / O_MM)) in self.o_lap

    def cho(self, x, y):
        """Vị trí này có xét thoát được không (chưa xét hướng)."""
        d = self.cach(x, y)
        if min(d) < 0:
            return ROOM
        if self.da_ra(x, y, d):
            return CLEAR
        q = self.phia(x, y)
        return NARROW if max(q[0], q[1]) < QUAY_MM or max(q[2], q[3]) < QUAY_MM else OK

    def di(self, x, y, th):
        """Đi thẳng theo `th` (rad) -> (quãng tới lúc ĐÃ RA | 0, quãng dự kiến dừng, quãng không phạm luật)."""
        # hình ở xa hơn mức này thì suốt 300 mm vẫn còn cách >= QUAY_MM: bỏ cho nhanh, kết luận không đổi
        xa = QUAY_MM + MAX_MM + 1
        gan = [r for r in self.hinh if max(r[0] - x, x - r[2], r[1] - y, y - r[3]) < xa]
        d0 = self.cach(x, y, gan)
        san = [LE_MM if v >= LE_MM else v - MAT_MM for v in d0]
        c, s = math.cos(th), math.sin(th)
        ra = dung = tu_do = 0
        for k in range(BUOC_MM, MAX_MM + 1, BUOC_MM):
            px, py = x + k * c, y + k * s
            d = self.cach(px, py, gan)
            if any(v < m for v, m in zip(d, san)):
                break
            out = self.da_ra(px, py, d)
            if ra:
                if not out or k > ra + THEM_MM:
                    break
                dung = k
                continue
            tu_do = k
            if out:
                ra = dung = k
        return ra, dung, tu_do

    def xet(self, x, y, th):
        """= exitPlan: (kết luận, quãng ra, quãng dừng)."""
        w = self.cho(x, y)
        if w != OK:
            return w, 0, 0
        ra, dung, _ = self.di(x, y, th)
        return (OK if ra else WALL), ra, dung

    def quat(self, x, y):
        """Mọi hướng nguyên độ −180…179 -> {"nhat": [[a, b]…], "dam": [[a, b]…], "mm": {độ: quãng ra}, "dai": {độ: quãng sẽ đi}}.

        Nhạt = đi được (tới lúc ra hoặc hết 300 mm) mà không phạm luật; đậm = thoát được. Quạt [a, b], b có thể > 180."""
        nhat, mm, dai = set(), {}, {}
        if self.cho(x, y) == OK:
            for a in range(-180, 180):
                ra, dung, tu_do = self.di(x, y, math.radians(a))
                if ra:
                    mm[a] = ra
                if ra or tu_do >= MAX_MM:
                    nhat.add(a)
                    dai[a] = dung if ra else MAX_MM
        return {"nhat": cung(nhat), "dam": cung(mm), "mm": mm, "dai": dai}


class VatCan:
    """LỚP CHỈ CÓ Ở WEB. `hinh` = mọi hình vật cản của bản đồ (tự động và vẽ tay, kể cả đang ẩn), `r` = bán kính thân xe (mm,
    tranh_vat.json `ban_kinh_xe_mm`: tâm trục tới góc xa nhất). Dải thân xe = mọi điểm cách đoạn tâm xe đi qua < `r`."""

    def __init__(self, hinh, r):
        self.r, self.hinh = r, [lap_duong._hinh(h) for h in hinh]

    @staticmethod
    def cach(p, h):
        """Khoảng cách từ `p` tới mép hình; âm = đang ở trong hình."""
        doan, dac, nua = h
        d = min(lap_duong.cach_doan(p, a, b) for a, b in doan)
        return (-d if dac and lap_duong._trong_da_giac(p, dac) else d) - nua

    def quanh(self, x, y):
        """Những hình mà quãng 300 mm có thể chạm, kèm khoảng cách lúc đầu."""
        ds = [(self.cach((x, y), h), h) for h in self.hinh]
        return [(d, h) for d, h in ds if d < self.r + MAX_MM]

    def chan(self, x, y, th, dai, gan=None):
        """Đi thẳng `dai` mm theo `th` (rad) thì thân xe có đi qua vật cản nào không.

        Hình đang cách tâm xe < `r` (xe đứng sát, thường là ngay sau khi chạm): chỉ được đi RA XA, tức là khoảng cách phải tăng
        ở mọi bước cho tới khi đủ `r`, sau đó không được lại gần dưới `r`."""
        c, s = math.cos(th), math.sin(th)
        cuoi = (x + dai * c, y + dai * s)
        for d0, h in self.quanh(x, y) if gan is None else gan:
            if d0 >= self.r:
                if min(lap_duong.cach_hai_doan((x, y), cuoi, a, b) for a, b in h[0]) - h[2] < self.r:
                    return True
                continue
            truoc, du = d0, False
            for k in range(BUOC_MM, dai + 1, BUOC_MM):
                d = self.cach((x + k * c, y + k * s), h)
                if d < self.r and (du or d <= truoc + 1e-6):
                    return True
                truoc, du = d, du or d >= self.r
        return False

    def loc(self, quat, x, y):
        """Bỏ khỏi quạt của ``Phong.quat`` những hướng có vật cản."""
        gan = self.quanh(x, y)
        con = {a for a, n in quat["dai"].items() if not self.chan(x, y, math.radians(a), n, gan)} if gan else set(quat["dai"])
        mm = {a: v for a, v in quat["mm"].items() if a in con}
        return {"nhat": cung(con), "dam": cung(mm), "mm": mm, "dai": {a: quat["dai"][a] for a in con}}


def _goc(a):
    return (a + 180) % 360 - 180


def cung(do):
    """Tập độ nguyên -> các cung liền [a, b] (a trong −180…179, b >= a); đủ vòng = [[-180, 180]]."""
    do = set(do)
    if len(do) == 360:
        return [[-180, 180]]
    ra = []
    for a in sorted(do):
        if _goc(a - 1) not in do:
            b = a
            while _goc(b + 1) in do:
                b += 1
            ra.append([a, b])
    return ra


def tot_nhat(quat, mui_do):
    """Hướng tốt nhất (độ, mm) hoặc None: quãng ngắn nhất, chừa mỗi mép MEP_DO; quạt hẹp hơn thì giữa quạt. Bằng nhau: gần mũi xe."""
    ung = []
    for a, b in quat["dam"]:
        ung += range(a, b) if b - a >= 360 else range(a + MEP_DO, b - MEP_DO + 1) if b - a >= 2 * MEP_DO else [(a + b) // 2]
    if not ung:
        return None
    a = min(ung, key=lambda g: (quat["mm"][_goc(g)], abs(_goc(g - mui_do)), _goc(g)))
    return _goc(a), quat["mm"][_goc(a)]


class Xem:
    """Tính cho trang và cho API, có nhớ: quạt chỉ tính lại khi phòng, vật cản hoặc vị trí (mm) đổi, xe đang bị đẩy thì tối đa
    1 lần / giây. Kết luận cho hướng mũi xe (`di`) luôn tính mới, cùng ``Phong`` + ``VatCan`` với quạt."""

    def __init__(self, clock=time.monotonic):
        self._clock, self._lk = clock, threading.Lock()              # nhiều trình duyệt cùng hỏi
        self._khung = self._phong = self._vat = self._vat_k = self._vt = self._quat = None
        self._t = 0.0

    def xem(self, khung, x, y, th_deg, dung_yen=True, hinh=(), r=lap_duong.XE_BAN_KINH_MM):
        with self._lk:
            return self._xem(khung, x, y, th_deg, dung_yen, hinh, r)

    def _xem(self, khung, x, y, th_deg, dung_yen, hinh, r):
        """-> {"cho", "di", "ra_mm", "dung_mm", "nhat", "dam", "tot"}; `cho` = CLEAR thì không có gì để vẽ."""
        k = repr(khung)
        if k != self._khung:
            self._khung, self._phong, self._vt = k, Phong(khung), None
        k = repr((r, hinh))
        if k != self._vat_k:
            self._vat_k, self._vat, self._vt = k, VatCan(hinh, r), None
        p, th = self._phong, math.radians(th_deg)
        w, ra, dung = p.xet(x, y, th)
        # hướng mũi vướng biên thì vẫn xét đoạn trước đó: gặp vật cản trước thì báo vật cản
        if w in (OK, WALL) and self._vat.chan(x, y, th, dung if w == OK else p.di(x, y, th)[2]):
            w, ra, dung = VAT, 0, 0
        kq = {"cho": p.cho(x, y), "di": w, "ra_mm": ra, "dung_mm": dung, "nhat": [], "dam": [], "tot": None}
        if kq["cho"] != OK:
            return kq
        vt = (round(x), round(y))
        if vt != self._vt and (self._vt is None or dung_yen or self._clock() - self._t >= 1.0):
            self._quat, self._vt, self._t = self._vat.loc(p.quat(*vt), *vt), vt, self._clock()
        kq.update(nhat=self._quat["nhat"], dam=self._quat["dam"], tot=tot_nhat(self._quat, th_deg))
        return kq
