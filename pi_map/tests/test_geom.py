# -*- coding: utf-8 -*-
"""Hình học thẻ VẼ (`static/geom.js`): giao 2 đoạn thẳng, đa giác tự khép, Shift = vuông đúng.

Chạy JS THẬT nếu có `py_mini_racer`; không có thì chạy bản chép Python 1-1.
"""
import json
import math
import os
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PI_MAP = os.path.dirname(HERE)

try:
    from py_mini_racer import MiniRacer
except ImportError:
    MiniRacer = None

with open(os.path.join(PI_MAP, "static", "geom.js"), encoding="utf-8") as _fh:
    GEOM_JS = _fh.read()

EPS = 1e-9


class Mirror:
    def seg_int(self, a, b, c, d):
        r = (b[0] - a[0], b[1] - a[1])
        s = (d[0] - c[0], d[1] - c[1])
        den = r[0] * s[1] - r[1] * s[0]
        if abs(den) < EPS:
            return None
        t = ((c[0] - a[0]) * s[1] - (c[1] - a[1]) * s[0]) / den
        u = ((c[0] - a[0]) * r[1] - (c[1] - a[1]) * r[0]) / den
        if t < -EPS or t > 1 + EPS or u < -EPS or u > 1 + EPS:
            return None
        return [a[0] + t * r[0], a[1] + t * r[1]]

    def poly_add(self, points, p, scale, close_px=10):
        pts = [list(q) for q in points]
        lim = close_px / (scale if scale > 0 else 1)
        if len(pts) >= 3 and math.dist(pts[0], p) <= lim:
            return {"points": pts, "closed": True, "vi_sao": "diem_dau"}
        n = len(pts) - 1
        best = None
        for i in range(0, n - 1):
            x = self.seg_int(pts[n], p, pts[i], pts[i + 1])
            if x is None:
                continue
            t = math.dist(pts[n], x)
            if best is None or t < best[0]:
                best = (t, i, x)
        if best is not None:
            return {"points": [best[2]] + pts[best[1] + 1:], "closed": True, "vi_sao": "tu_cat"}
        return {"points": pts + [list(p)], "closed": False, "vi_sao": ""}

    def square(self, a, b):
        dx, dy = b[0] - a[0], b[1] - a[1]
        m = max(abs(dx), abs(dy))
        return [a[0] + (-m if dx < 0 else m), a[1] + (-m if dy < 0 else m)]


class MirrorHalo(Mirror):
    PCT, MINPX = 0.10, 6

    def centroid(self, pts):
        return [sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)]

    def dist_seg(self, p, a, b):
        dx, dy = b[0] - a[0], b[1] - a[1]
        l2 = dx * dx + dy * dy
        if l2 < EPS:
            return math.dist(p, a)
        t = max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / l2))
        return math.dist(p, (a[0] + t * dx, a[1] + t * dy))

    def inradius(self, pts, closed):
        c = self.centroid(pts)
        ds = [self.dist_seg(c, pts[i], pts[i + 1]) for i in range(len(pts) - 1)]
        if closed and len(pts) >= 3:
            ds.append(self.dist_seg(c, pts[-1], pts[0]))
        return min(ds) if ds else 0.0

    def halo_factor(self, pts, closed, scale, minpx=None, pct=None):
        p = self.PCT if pct is None else pct
        mp = self.MINPX if minpx is None else minpx
        r = self.inradius(pts, closed)
        f = 1 + p
        if r > EPS:
            f = max(f, 1 + (mp / (scale if scale > 0 else 1)) / r)
        return f

    def halo_points(self, pts, closed, scale, minpx=None, pct=None):
        f = self.halo_factor(pts, closed, scale, minpx, pct)
        c = self.centroid(pts)
        return [[c[0] + (q[0] - c[0]) * f, c[1] + (q[1] - c[1]) * f] for q in pts]

    def halo_width(self, w, scale, minpx=None, pct=None):
        p = self.PCT if pct is None else pct
        mp = self.MINPX if minpx is None else minpx
        w = max(0.0, w or 0)
        return max(w * (1 + p), w + 2 * mp / (scale if scale > 0 else 1))


class JsEngine:
    def __init__(self):
        self.ctx = MiniRacer()
        self.ctx.eval(GEOM_JS)

    def _c(self, fn, *a):
        return json.loads(self.ctx.eval("JSON.stringify(%s(%s))" % (fn, ",".join(json.dumps(x) for x in a))))

    seg_int = lambda self, a, b, c, d: self._c("geomSegInt", a, b, c, d)                  # noqa: E731
    poly_add = lambda self, pts, p, sc, cp=10: self._c("geomPolyAdd", pts, p, sc, cp)     # noqa: E731
    square = lambda self, a, b: self._c("geomSquare", a, b)                               # noqa: E731
    centroid = lambda self, pts: self._c("geomCentroid", pts)                             # noqa: E731
    inradius = lambda self, pts, cl: self._c("geomInradius", pts, cl)                     # noqa: E731
    halo_factor = lambda self, pts, cl, sc, mp=6, pc=0.10: self._c("geomHaloFactor", pts, cl, sc, mp, pc)    # noqa: E731
    halo_points = lambda self, pts, cl, sc, mp=6, pc=0.10: self._c("geomHaloPoints", pts, cl, sc, mp, pc)    # noqa: E731
    halo_width = lambda self, w, sc, mp=6, pc=0.10: self._c("geomHaloWidth", w, sc, mp, pc)                  # noqa: E731


ENGINES = [("mirror", Mirror())] + ([("js", JsEngine())] if MiniRacer else [])
ENGINES_H = [("mirror", MirrorHalo())] + ([("js", JsEngine())] if MiniRacer else [])


class TestGiaoDoanThang(unittest.TestCase):
    def mays(self):
        for ten, m in ENGINES:
            with self.subTest(may=ten):
                yield m

    def test_cat_cheo(self):
        for m in self.mays():
            self.assertEqual(m.seg_int([0, 0], [10, 10], [0, 10], [10, 0]), [5, 5])
            self.assertEqual(m.seg_int([-5, 0], [5, 0], [0, -5], [0, 5]), [0, 0])

    def test_khong_cat_vi_ngoai_doan(self):
        for m in self.mays():
            self.assertIsNone(m.seg_int([0, 0], [1, 1], [5, 6], [6, 5]))      # giao của ĐƯỜNG, ngoài ĐOẠN
            self.assertIsNone(m.seg_int([0, 0], [10, 0], [5, 1], [5, 9]))

    def test_song_song_va_trung_nhau(self):
        for m in self.mays():
            self.assertIsNone(m.seg_int([0, 0], [10, 0], [0, 5], [10, 5]))    # song song
            self.assertIsNone(m.seg_int([0, 0], [10, 0], [2, 0], [8, 0]))     # trùng / chồng nhau
            self.assertIsNone(m.seg_int([0, 0], [10, 0], [10, 0], [20, 0]))   # nối đuôi, cùng phương

    def test_cham_dau_mut(self):
        for m in self.mays():
            self.assertEqual(m.seg_int([0, 0], [10, 0], [10, 0], [10, 10]), [10, 0])   # chạm ở đầu mút
            self.assertEqual(m.seg_int([0, 0], [10, 0], [3, 0], [3, 7]), [3, 0])       # chữ T
            self.assertEqual(m.seg_int([0, 0], [10, 10], [0, 0], [10, -10]), [0, 0])   # chung gốc


class TestDaGiacTuKhep(unittest.TestCase):
    def mays(self):
        for ten, m in ENGINES:
            with self.subTest(may=ten):
                yield m

    def test_them_diem_binh_thuong(self):
        for m in self.mays():
            r = m.poly_add([[0, 0]], [100, 0], 0.25)
            self.assertFalse(r["closed"])
            self.assertEqual(r["points"], [[0, 0], [100, 0]])
            self.assertEqual(r["vi_sao"], "")

    def test_khong_khep_o_doan_ke(self):
        """Đoạn mới luôn chung đầu mút với đoạn kề – không được tính là tự cắt."""
        for m in self.mays():
            r = m.poly_add([[0, 0], [100, 0]], [100, 100], 0.25)
            self.assertFalse(r["closed"])
            self.assertEqual(len(r["points"]), 3)

    def test_tu_cat_khep_tai_giao_diem_va_bo_duoi(self):
        """Đoạn mới cắt đoạn ĐẦU: khép tại giao điểm, bỏ các điểm trước đó."""
        for m in self.mays():
            pts = [[0, 0], [200, 0], [200, 200], [100, 200]]
            r = m.poly_add(pts, [100, -100], 0.25)       # từ (100,200) xuống dưới -> cắt đoạn (0,0)-(200,0)
            self.assertTrue(r["closed"])
            self.assertEqual(r["vi_sao"], "tu_cat")
            self.assertEqual(r["points"][0], [100, 0])   # giao điểm
            self.assertEqual(r["points"][1:], [[200, 0], [200, 200], [100, 200]])

    def test_tu_cat_chon_giao_diem_gan_diem_cuoi_nhat(self):
        """Hình ziczac: đoạn mới cắt 3 đoạn cũ (y = 0, 100, 200) – phải khép ở y = 200 (gần nhất)."""
        for m in self.mays():
            pts = [[0, 0], [500, 0], [500, 100], [0, 100], [0, 200], [500, 200], [250, 300]]
            r = m.poly_add(pts, [250, -100], 0.25)
            self.assertTrue(r["closed"])
            self.assertEqual(r["vi_sao"], "tu_cat")
            self.assertEqual(r["points"][0], [250, 200])
            self.assertEqual(r["points"][1:], [[500, 200], [250, 300]])

    def test_bam_gan_diem_dau_thi_khep(self):
        for m in self.mays():
            pts = [[0, 0], [400, 0], [400, 400]]
            r = m.poly_add(pts, [20, 20], 0.25)          # 28 mm ≈ 7 px khi scale 0,25 -> trong 10 px
            self.assertTrue(r["closed"])
            self.assertEqual(r["vi_sao"], "diem_dau")
            self.assertEqual(r["points"], pts)
            # zoom to hơn: cùng khoảng cách mm nhưng > 10 px -> KHÔNG khép bằng điểm đầu
            r2 = m.poly_add(pts, [20, 20], 2.0)
            self.assertNotEqual(r2["vi_sao"], "diem_dau")

    def test_hai_diem_dau_chua_khep_duoc(self):
        for m in self.mays():
            r = m.poly_add([[0, 0], [10, 0]], [0, 0], 0.25)
            self.assertFalse(r["closed"])


class TestVuongDung(unittest.TestCase):
    def test_shift_ep_vuong(self):
        for ten, m in ENGINES:
            with self.subTest(may=ten):
                self.assertEqual(m.square([0, 0], [100, 40]), [100, 100])
                self.assertEqual(m.square([0, 0], [-30, 90]), [-90, 90])
                self.assertEqual(m.square([10, 10], [-50, -20]), [-50, -50])


class TestQuangChon(unittest.TestCase):
    """QUẦNG CHỌN: phóng 110 % quanh trọng tâm, nhưng luôn lệch ra ngoài >= 6 px màn hình."""

    def mays(self):
        for ten, m in ENGINES_H:
            with self.subTest(may=ten):
                yield m

    O_VUONG = [[-500, -500], [500, -500], [500, 500], [-500, 500]]     # ô 1 m

    def test_trong_tam(self):
        for m in self.mays():
            self.assertEqual(m.centroid(self.O_VUONG), [0, 0])
            self.assertEqual(m.centroid([[0, 0], [100, 0], [200, 300]]), [100, 100])

    def test_khoang_cach_trong_tam_toi_vien(self):
        for m in self.mays():
            self.assertAlmostEqual(m.inradius(self.O_VUONG, True), 500, places=6)
            # chữ nhật dẹt: chỗ mỏng nhất là nửa cạnh ngắn
            self.assertAlmostEqual(m.inradius([[-500, -50], [500, -50], [500, 50], [-500, 50]], True),
                                   50, places=6)

    def test_zoom_to_thi_dung_dung_110_phan_tram(self):
        """Hình lớn trên màn: 10 % đã hơn 6 px nên lấy đúng 1,10."""
        for m in self.mays():
            f = m.halo_factor(self.O_VUONG, True, 0.25)      # 10 % của 500 mm = 50 mm = 12,5 px
            self.assertAlmostEqual(f, 1.10, places=9)
            p = m.halo_points(self.O_VUONG, True, 0.25)
            self.assertAlmostEqual(p[0][0], -550, places=6)
            self.assertAlmostEqual(p[2][1], 550, places=6)

    def test_thu_nho_thi_lay_toi_thieu_6_px(self):
        """Hình nhỏ / thu nhỏ: 10 % không đủ 6 px -> phóng thêm cho đủ 6 px."""
        for m in self.mays():
            sc = 0.02                                        # 1 mm = 0,02 px
            f = m.halo_factor(self.O_VUONG, True, sc)
            self.assertGreater(f, 1.10)
            lech_mm = (f - 1) * 500                          # chỗ mỏng nhất
            self.assertAlmostEqual(lech_mm * sc, 6.0, places=6)
            p = m.halo_points(self.O_VUONG, True, sc)
            for i in range(4):
                for j in (0, 1):
                    self.assertGreaterEqual(abs(p[i][j]), abs(self.O_VUONG[i][j]))

    def test_moi_canh_deu_lech_it_nhat_6_px(self):
        """Cả hình dẹt: cạnh dài cũng phải lệch >= 6 px (lấy theo chỗ mỏng nhất)."""
        for m in self.mays():
            det = [[-800, -40], [800, -40], [800, 40], [-800, 40]]
            for sc in (0.02, 0.1, 0.25, 1.0):
                f = m.halo_factor(det, True, sc)
                self.assertGreaterEqual(round((f - 1) * 40 * sc, 6), 6.0 - 1e-6, (sc, f))
                self.assertGreaterEqual(f, 1.10)

    def test_tam_khong_o_goc_toa_do(self):
        for m in self.mays():
            o = [[1000, 2000], [1200, 2000], [1200, 2200], [1000, 2200]]
            p = m.halo_points(o, True, 1.0)
            c = m.centroid(o)
            self.assertAlmostEqual(c[0], 1100, places=6)
            self.assertAlmostEqual(c[1], 2100, places=6)
            self.assertAlmostEqual(p[0][0], 1100 - 100 * 1.1, places=6)
            self.assertAlmostEqual(p[2][1], 2100 + 100 * 1.1, places=6)

    def test_do_day_quang_cua_doan_thang(self):
        for m in self.mays():
            # zoom to: 110 % độ dày
            self.assertAlmostEqual(m.halo_width(500, 1.0), 550, places=6)
            # thu nhỏ: mỗi bên phải phình >= 6 px -> dày thêm 2*6/scale mm
            w = m.halo_width(50, 0.02)
            self.assertAlmostEqual(w, 50 + 2 * 6 / 0.02, places=6)
            self.assertAlmostEqual((w - 50) / 2 * 0.02, 6.0, places=6)
            # nét mảnh 0 mm vẫn ra quầng thấy được
            self.assertAlmostEqual(m.halo_width(0, 0.25), 2 * 6 / 0.25, places=6)

    def test_duong_gap_khuc_ho_khong_phong_hinh(self):
        """Gấp khúc hở chỉ dày hơn – vẫn tính được inradius để không chia cho 0."""
        for m in self.mays():
            self.assertGreater(m.inradius([[0, 0], [100, 0], [100, 100]], False), 0)


@unittest.skipIf(MiniRacer is None, "khong co py_mini_racer (pip install mini-racer) – JS CHUA KIEM")
class TestNonCamera(unittest.TestCase):
    """`geomCone`: phòng vuông ±1000, camera ở giữa, góc nhìn 60° (tan 30° = 0,57735)."""

    BOX = {"x_min_mm": -1000, "x_max_mm": 1000, "y_min_mm": -1000, "y_max_mm": 1000}

    def setUp(self):
        self.c = MiniRacer()
        self.c.eval(GEOM_JS)

    def cone(self, apex, deg, fov=60.0):
        r = json.loads(self.c.eval("JSON.stringify(geomCone(%s, %r, %r, %s))" % (
            json.dumps(apex), math.radians(deg), math.radians(fov / 2), json.dumps(self.BOX))))
        return r if r is None else [[round(x, 1), round(y, 1)] for x, y in r]

    def test_huong_0_do(self):
        self.assertEqual(self.cone([0, 0], 0), [[0, 0], [1000, 577.4], [1000, -577.4]])

    def test_huong_90_do(self):
        self.assertEqual(self.cone([0, 0], 90), [[0, 0], [-577.4, 1000], [577.4, 1000]])

    def test_huong_45_do_phu_qua_goc_phong(self):
        self.assertEqual(self.cone([0, 0], 45), [[0, 0], [267.9, 1000], [1000, 1000], [1000, 267.9]])

    def test_goc_nam_giua_o_huong_180_va_goc_am(self):
        self.assertEqual(self.cone([0, 0], 225), [[0, 0], [-267.9, -1000], [-1000, -1000], [-1000, -267.9]])
        self.assertEqual(self.cone([0, 0], -135), self.cone([0, 0], 225))
        self.assertEqual(self.cone([0, 0], 180), [[0, 0], [-1000, -577.4], [-1000, 577.4]])  # qua mốc ±pi

    def test_hai_goc_nam_giua_xep_trai_sang_phai(self):
        r = self.cone([-900, 0], 0, 120)
        self.assertEqual([p for p in r[2:-1]], [[1000, 1000], [1000, -1000]])

    def test_moi_huong_dinh_deu_nam_tren_tuong(self):
        for deg in range(0, 360, 7):
            r = self.cone([300, -450], deg)
            for x, y in r[1:]:
                self.assertTrue(abs(abs(x) - 1000) < 0.2 or abs(abs(y) - 1000) < 0.2, (deg, x, y))
                self.assertTrue(abs(x) <= 1000.1 and abs(y) <= 1000.1, (deg, x, y))

    def test_camera_ngoai_phong_hoac_goc_sai(self):
        self.assertIsNone(self.cone([1200, 0], 0))
        self.assertIsNone(self.cone([0, 0], 0, 0))
        self.assertIsNone(self.cone([0, 0], 0, 200))


if __name__ == "__main__":
    unittest.main()
