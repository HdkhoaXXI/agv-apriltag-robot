# -*- coding: utf-8 -*-
"""LẬP ĐƯỜNG TRÁNH CHƯỚNG NGẠI phía Pi (bản 1.6.0, người dùng duyệt 2026-12-03). Thuần Python, không I/O.

Firmware KHÔNG biết chướng ngại: Pi tìm đường trên lưới 11 × 8 rồi gửi ``GOTO`` lần lượt qua các điểm rẽ,
hai điểm liền nhau luôn cùng hàng hoặc cùng cột (trong vùng lập đường trống của firmware, ``GOTO`` như vậy
đi thẳng: đường ngắn nhất là duy nhất).

KÍCH THƯỚC XE (người dùng đo tay 2026-12-03): tâm trục bánh → góc xa nhất = 150 mm; tâm trục → mặt ToF =
130 mm. Bán kính chặn r = ``XE_BAN_KINH_MM`` + ``LE_MM`` + nửa độ dày nét.

CHẶN: ô bị chặn khi TÂM ô cách hình < r; CẠNH (đoạn nối hai tâm kề nhau) bị chặn khi đoạn đó cách hình < r.
Hình vuông / đa giác kín chặn cả phần trong. Hình đang "Ẩn" vẫn chặn.
Ô vật cản TỰ ĐỘNG (ToF và cản; người dùng duyệt 24/12/2026, biết rủi ro quẹt hông) chỉ chặn ĐÚNG ô của nó, không nở:
đường được đi qua 8 ô quanh, trang báo CAUTION khi xe ở đó.

``wavefront()`` giống hệt ``planWavefront`` (pathfinder.h) khi không có cạnh chặn –
``tests/test_lap_duong.py`` biên dịch chính pathfinder.h để so.
"""
from __future__ import annotations

import json
import math
from collections import deque
from pathlib import Path
import sys

_PI_NAV = str(Path(__file__).resolve().parent.parent / "pi_nav")
if _PI_NAV not in sys.path:
    sys.path.append(_PI_NAV)
import tuong_phong                                                    # noqa: E402  (thuần Python, chỉ đọc)

# Bản đồ chính thức (như esp_ctl.py – tests/test_lap_duong.py kiểm khớp). Module này KHÔNG nhập lớp ghi.
X0_MM, Y0_MM, CELL_MM = -1510, -1000, 250
I_MIN, I_MAX, J_MIN, J_MAX = 1, 9, 1, 6

CAU_HINH = Path(__file__).resolve().parent / "tranh_vat.json"     # r và lề, kèm nguồn số đo
XE_BAN_KINH_MM = 150       # mặc định khi gọi hàm trực tiếp; trang web đọc CAU_HINH
LE_MM = 50

LECH_TAM_MM = 30           # = REACH_TOL_M của firmware: lệch tâm ô hơn mức này thì GOTO về tâm trước
LECH_DOAN_MM = 60          # GO khi xe lệch đoạn đang đi hơn mức này -> từ chối, huỷ (người dùng duyệt)

GRID = tuong_phong.O_TOI_DA                 # MAX_GRID, đọc từ config.h
_HUONG = ((1, 0), (-1, 0), (0, 1), (0, -1))  # đúng thứ tự dx/dy của planWavefront
O_LAP = frozenset((i, j) for i in range(I_MIN, I_MAX + 1)
                  for j in range(J_MIN, J_MAX + 1))


def doc_cau_hinh(path=None):
    """(bán kính xe, lề) từ tranh_vat.json. Thiếu / sai → ValueError / OSError: không được âm thầm dùng số khác."""
    d = json.loads(Path(path or CAU_HINH).read_text(encoding="utf-8"))
    ra = []
    for k in ("ban_kinh_xe_mm", "le_mm"):
        v = d.get(k) if isinstance(d, dict) else None
        if type(v) not in (int, float) or not 0 <= v <= 500:
            raise ValueError(f"tranh_vat.json: '{k}' phải là số 0..500")
        ra.append(v)
    return tuple(ra)


def doc_mat_tof(path=None):
    """Tâm trục → mặt ToF (mm) từ tranh_vat.json; thiếu / sai → None (ô vật cản đặt theo cách cũ)."""
    try:
        v = json.loads(Path(path or CAU_HINH).read_text(encoding="utf-8")).get("tof_truoc_truc_mm")
    except (OSError, ValueError, AttributeError):
        return None
    return v if type(v) in (int, float) and 0 <= v <= 500 else None


def tam(c):
    return (X0_MM + CELL_MM * c[0] + CELL_MM // 2,
            Y0_MM + CELL_MM * c[1] + CELL_MM // 2)


def o_cua(x_mm, y_mm):
    """Ô chứa điểm (như gridFromMm, floor)."""
    return (math.floor((x_mm - X0_MM) / CELL_MM), math.floor((y_mm - Y0_MM) / CELL_MM))


def hinh_ngoai(hinh, khung):
    """Số hình nằm HOÀN TOÀN ngoài diện tích chạy (khung bao của hình không giao khung BAO của diện tích)."""
    khung = tuong_phong.bao(khung)
    n = 0
    for h in hinh:
        xs, ys = [p[0] for p in h["points"]], [p[1] for p in h["points"]]
        n += (max(xs) < khung["x_min_mm"] or min(xs) > khung["x_max_mm"]
              or max(ys) < khung["y_min_mm"] or min(ys) > khung["y_max_mm"])
    return n


# ---------------------------------------------------------------- hình học
def cach_doan(p, a, b):
    ax, ay = a
    dx, dy = b[0] - ax, b[1] - ay
    dai = dx * dx + dy * dy
    t = 0.0 if not dai else max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - ay) * dy) / dai))
    return math.hypot(p[0] - ax - t * dx, p[1] - ay - t * dy)


def _cat(a, b, c, d):
    def huong(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    return huong(a, b, c) * huong(a, b, d) < 0 and huong(c, d, a) * huong(c, d, b) < 0


def cach_hai_doan(a, b, c, d):
    if _cat(a, b, c, d):
        return 0.0
    return min(cach_doan(a, c, d), cach_doan(b, c, d), cach_doan(c, a, b), cach_doan(d, a, b))


def _trong_da_giac(p, goc):
    trong = False
    for k in range(len(goc)):
        a, b = goc[k - 1], goc[k]
        if (a[1] > p[1]) != (b[1] > p[1]) and p[0] < a[0] + (p[1] - a[1]) * (b[0] - a[0]) / (b[1] - a[1]):
            trong = not trong
    return trong


def _hinh(h):
    """-> (các đoạn biên, đa giác đặc | None, nửa nét). Cùng cách hiểu điểm như static/map.js."""
    pts = [(p[0], p[1]) for p in h["points"]]
    nua = h.get("width_mm", 0) / 2.0
    if h["type"] == "line":
        pts = pts[:2]
        kin = False
    elif h["type"] == "rect":
        (ax, ay), (bx, by) = pts[0], pts[1]
        pts = [(ax, ay), (bx, ay), (bx, by), (ax, by)]
        kin = True
    else:
        kin = bool(h.get("closed")) and len(pts) >= 3
    doan = list(zip(pts, pts[1:]))
    if kin:
        doan.append((pts[-1], pts[0]))
    return doan, (pts if kin else None), nua


def o_tof(h):
    """Ô của một hình ô ToF tự động (vat_tu_dong.hinh_moi); None nếu là hình khác."""
    if h.get("tu_dong") != "ToF" or h.get("type") != "rect" or len(h["points"]) < 2:
        return None
    (ax, ay), (bx, by) = h["points"][0], h["points"][1]
    return o_cua((ax + bx) / 2, (ay + by) / 2)


def o_tu_dong(h):
    """Các ô một ô vật cản TỰ ĐỘNG (ToF / cản) chiếm: đúng một ô, trừ khi người dùng đã kéo / co hình; hình khác: rỗng."""
    if not h.get("tu_dong") or h.get("type") != "rect" or len(h["points"]) < 2:
        return set()
    x0, y0, x1, y1 = _hop(h)
    (i0, j0), (i1, j1) = o_cua(min(x0 + 1, x1), min(y0 + 1, y1)), o_cua(max(x1 - 1, x0), max(y1 - 1, y0))
    return {(i, j) for i in range(i0, i1 + 1) for j in range(j0, j1 + 1)}


def _hop(h):
    (ax, ay), (bx, by) = h["points"][0], h["points"][1]
    return min(ax, bx), min(ay, by), max(ax, bx), max(ay, by)


def quanh(o):
    """Các ô của `o` và 8 ô quanh mỗi ô."""
    return {(i + a, j + b) for i, j in o for a in (-1, 0, 1) for b in (-1, 0, 1)}


def o_sat(hinh, x_mm, y_mm, r_mm):
    """CAUTION: ô tự động (i, j) gần nhất mà tâm xe nằm trong 8 ô quanh nó hoặc cách mép nó < `r_mm`; None = không sát ô nào."""
    xe, ra = o_cua(x_mm, y_mm), None
    for h in hinh:
        o = o_tu_dong(h)
        if not o:
            continue
        x0, y0, x1, y1 = _hop(h)
        d = math.hypot(max(x0 - x_mm, 0, x_mm - x1), max(y0 - y_mm, 0, y_mm - y1))
        if (xe in quanh(o) or d < r_mm) and (ra is None or d < ra[0]):
            ra = d, min(o, key=lambda c: math.dist(tam(c), (x_mm, y_mm)))
    return ra and ra[1]


class BanDoChan:
    """Ô và cạnh bị chặn bởi các hình. ``o`` = set ô, ``canh`` = set frozenset hai ô kề (cả hai ô còn trống)."""

    def __init__(self, hinh=(), ban_kinh=XE_BAN_KINH_MM, le=LE_MM, khung=None):
        """`khung` = diện tích chạy (đa giác vuông, hoặc chữ nhật dict); None = khung firmware (ô i 1..9, j 1..6)."""
        self.ban_kinh, self.le = ban_kinh, le
        self.o_lap, self.goc = O_LAP, (0, 0)           # goc = ô đầu của khung, để wavefront chạy trong 0..11
        if khung is not None:
            b = tuong_phong.bao(khung)
            self.o_lap = tuong_phong.o_lap(khung)
            self.goc = ((b["x_min_mm"] - X0_MM) // CELL_MM, (b["y_min_mm"] - Y0_MM) // CELL_MM)
        tu = set().union(*map(o_tu_dong, hinh))        # ô tự động: chỉ chặn đúng ô của nó
        self.sat = quanh(tu)
        hh = self._hh = [_hinh(h) for h in hinh if not o_tu_dong(h)]
        self.o = {c for c in self.o_lap if c in tu or self._cham(hh, tam(c), tam(c))}
        self.canh = set()
        for c in self.o_lap - self.o:
            for dx, dy in ((1, 0), (0, 1)):
                n = (c[0] + dx, c[1] + dy)
                if n in self.o_lap and n not in self.o and self._cham(hh, tam(c), tam(n)):
                    self.canh.add(frozenset((c, n)))

    def r(self, nua_net=0.0):
        return self.ban_kinh + self.le + nua_net

    def _cham(self, hh, a, b):
        for doan, dac, nua in hh:
            r = self.r(nua)
            if dac and (_trong_da_giac(a, dac) or _trong_da_giac(b, dac)):
                return True
            if any(cach_hai_doan(a, b, p, q) < r for p, q in doan):
                return True
        return False

    def _xuyen(self, a, b):
        """Đoạn a→b đi xuyên qua một hình mà điểm a chưa nằm trên / trong hình đó."""
        for doan, dac, nua in self._hh:
            if (dac and _trong_da_giac(a, dac)) or any(cach_doan(a, p, q) <= nua for p, q in doan):
                continue
            if any(cach_hai_doan(a, b, p, q) <= nua for p, q in doan):
                return True
        return False

    def duong(self, dau, cuoi, tranh=()):
        """Danh sách ô từ `dau` tới `cuoi` (tính cả hai đầu), None nếu không có đường.

        Ô XUẤT PHÁT bị chặn (xe đang đứng sát vật cản) vẫn được đi RA: chỉ miễn cho ô đó, và bước đầu không
        được đi xuyên qua hình. `tranh` = các ô kề không được bước vào đầu tiên (phía có vật)."""
        if dau not in self.o_lap or cuoi not in self.o_lap or cuoi in self.o:
            return None
        cam = {frozenset((dau, c)) for c in tranh}
        if dau in self.o:
            for dx, dy in _HUONG:
                n = (dau[0] + dx, dau[1] + dy)
                if self._xuyen(tam(dau), tam(n)):
                    cam.add(frozenset((dau, n)))
        gi, gj = self.goc

        def that(c):
            return (c[0] + gi, c[1] + gj)

        def canh(a, b):
            c = frozenset((a, b))
            return c in cam or c in self.canh
        ra = wavefront((dau[0] - gi, dau[1] - gj), (cuoi[0] - gi, cuoi[1] - gj),
                       lambda c: that(c) not in self.o_lap or (that(c) in self.o and that(c) != dau),
                       lambda a, b: canh(that(a), that(b)))
        return None if ra is None else [that(c) for c in ra]


def wavefront(dau, cuoi, o_chan, canh_chan=lambda a, b: False, rong=GRID, cao=GRID):
    """planWavefront (pathfinder.h) viết lại: sóng từ ĐÍCH, đi xuống từ điểm đầu."""
    song = {cuoi: 0}
    hang = deque([cuoi])
    while hang:
        c = hang.popleft()
        if c == dau:
            break
        for dx, dy in _HUONG:
            n = (c[0] + dx, c[1] + dy)
            if 0 <= n[0] < rong and 0 <= n[1] < cao and n not in song and not o_chan(n) and not canh_chan(c, n):
                song[n] = song[c] + 1
                hang.append(n)
    if dau not in song:
        return None
    ra, c = [], dau
    while c != cuoi:
        ra.append(c)
        nho, ke = song[c], c
        for dx, dy in _HUONG:
            n = (c[0] + dx, c[1] + dy)
            if n in song and song[n] < nho and not canh_chan(c, n):
                nho, ke = song[n], n
        c = ke
    ra.append(cuoi)
    return ra


def diem_re(duong):
    """Bỏ ô đầu; giữ ô đổi hướng và ô cuối. Hai điểm liền nhau (kể cả ô đầu) cùng hàng hoặc cùng cột."""
    ra = []
    for k in range(1, len(duong)):
        if k == len(duong) - 1 or (duong[k][0] - duong[k - 1][0], duong[k][1] - duong[k - 1][1]) != \
                (duong[k + 1][0] - duong[k][0], duong[k + 1][1] - duong[k][1]):
            ra.append(duong[k])
    return ra


def ke_hoach(bd, x_mm, y_mm, dich, vua_toi=None, th=None):
    """Từ vị trí THẬT của xe tới ô `dich` → (các ô GOTO lần lượt, đường từng ô, "") hoặc (None, None, lý do).

    Xe lệch tâm ô quá ``LECH_TAM_MM`` thì điểm GOTO đầu tiên là tâm ô đang đứng (không đi chéo qua ô khác).
    `vua_toi` = ô của ``GOTO`` vừa xong: không về tâm lần nữa (POSE đẩy lệch thì sẽ lặp mãi).
    `th` (rad) = hướng mũi xe lúc ToF dừng xe (tự né): vật ở phía trước nên bước đầu không được là ô trước mặt.
    Xe lệch tâm mà đang sát ô tự động, hoặc tâm ô ở phía mũi xe lúc né: đi thẳng sang ô kế, không về tâm (có thể tiến sát vật)."""
    dau = o_cua(x_mm, y_mm)
    if dau not in bd.o_lap:
        return None, None, f"xe ở ô {_ten(dau)}, ngoài vùng lập đường"
    if dich not in bd.o_lap:
        return None, None, f"ô đích {_ten(dich)} ngoài diện tích chạy"
    if dich in bd.o:
        return None, None, f"ô đích {_ten(dich)} bị chướng ngại chặn"
    tranh = () if th is None else [(dau[0] + dx, dau[1] + dy) for dx, dy in _HUONG
                                   if dx * math.cos(th) + dy * math.sin(th) > 0.7]
    duong = bd.duong(dau, dich, tranh)
    if duong is None:
        if dau in bd.o:
            return None, None, f"không có đường ra khỏi ô {_ten(dau)} bị chặn tới ô {_ten(dich)}"
        return None, None, f"không có đường từ ô {_ten(dau)} tới ô {_ten(dich)} (chướng ngại chắn)"
    cx, cy = tam(dau)
    diem = diem_re(duong)
    lech = math.hypot(x_mm - cx, y_mm - cy)
    ve_tam = lech > LECH_TAM_MM and dau != vua_toi
    tam_truoc = th is not None and (cx - x_mm) * math.cos(th) + (cy - y_mm) * math.sin(th) > 0.7 * lech
    if dau in bd.o or (ve_tam and len(duong) > 1 and (dau in bd.sat or tam_truoc)):
        # trong ô bị chặn / sát vật: KHÔNG về tâm ô đó, bước đầu chỉ MỘT ô ra ngoài
        if diem[0] != duong[1]:
            diem = [duong[1]] + diem
        return diem, duong, ""
    if ve_tam:
        diem = [dau] + diem
    elif not diem:                       # đã ở đích: vẫn gửi một GOTO như trước
        diem = [dau]
    return diem, duong, ""


def kiem_tuyen(bd, mocs, vi_tri=None, khep=False, ten=None):
    """Lập thử MỌI chặng giữa các mốc (list ô) → (đường dự kiến [ô…], "") hoặc (đường dở dang, lý do).

    `vi_tri` = (x, y) của xe cho chặng tới mốc đầu; None thì bắt đầu từ mốc đầu. `ten` = tên từng mốc (mặc định a, b, c…)."""
    ten = ten or [chr(97 + k) for k in range(len(mocs))]
    ra = []
    for k, m in enumerate(mocs):
        if m not in bd.o_lap:
            return ra, f"mốc {ten[k]} ô {_ten(m)} ngoài diện tích chạy"
        if m in bd.o:
            return ra, f"mốc {ten[k]} ô {_ten(m)} nằm trong ô bị chặn"
    if vi_tri is not None and mocs:
        diem, duong, why = ke_hoach(bd, vi_tri[0], vi_tri[1], mocs[0])
        if why:
            return ra, f"chặng tới mốc {ten[0]}: {why}"
        ra = list(duong)
    elif mocs:
        ra = [mocs[0]]
    cap = [(k - 1, k) for k in range(1, len(mocs))]
    if khep and len(mocs) > 1 and mocs[0] != mocs[-1]:
        cap.append((len(mocs) - 1, 0))
    for a, b in cap:
        duong = bd.duong(mocs[a], mocs[b])
        if duong is None:
            return ra, f"chặng {ten[a]}→{ten[b]}: không có đường (chướng ngại chắn)"
        ra += duong[1:]
    return ra, ""


def _ten(c):
    return f"({c[0]}, {c[1]})"
