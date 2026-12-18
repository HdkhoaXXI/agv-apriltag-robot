# -*- coding: utf-8 -*-
"""Lưới của AGV Live: chọn N, dấu tâm, máy chủ không còn vẽ chữ thập."""
import os
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
STATIC = os.path.join(REPO, "pi_nav", "tagview", "static")

try:
    from py_mini_racer import MiniRacer
except ImportError:
    MiniRacer = None


def doc(*p):
    with open(os.path.join(REPO, *p), encoding="utf-8") as f:
        return f.read()


@unittest.skipIf(MiniRacer is None, "khong co py_mini_racer")
class TestJs(unittest.TestCase):
    def setUp(self):
        self.c = MiniRacer()
        self.c.eval(doc("pi_nav", "tagview", "static", "luoi.js"))

    def test_gia_tri_da_nho(self):
        for s, n in (("0", 0), ("3", 3), ("3x3", 3), ("12x12", 12), ("20", 20),
                     ("6x4", 0), ("21", 0), ("1", 0), ("abc", 0), (None, 0)):
            self.assertEqual(self.c.call("Luoi.doc", s), n, s)

    def test_o_so_5_den_20_buoc_1(self):
        for s, n in (("5", 5), ("20", 20), ("4", None), ("21", None), ("7.5", None), ("", None)):
            self.assertEqual(self.c.call("Luoi.nhap", s), n, s)
        for s, n in (("1", 5), ("99", 20), ("7.4", 7), ("", None)):
            self.assertEqual(self.c.call("Luoi.kep", s), n, s)

    def test_n_o_co_n_tru_1_duong_moi_chieu(self):
        h = self.c.call("Luoi.duong", 5)
        self.assertEqual((h.count('class="v"'), h.count('class="h"')), (4, 4))
        self.assertEqual(self.c.call("Luoi.duong", 0), "")

    def _vi_tri(self, h, loai):
        import re
        return [float(x) for x in re.findall(r'class="%s" style="%s:([0-9.]+)%%"' % (loai, "left" if loai == "v" else "top"), h)]

    def test_luoi_di_qua_goc_dung_buoc(self):
        for n in (20, 5, 7, 6):
            h = self.c.call("Luoi.duong", n, 50.42, 50.88)
            v, ng = self._vi_tri(h, "v"), self._vi_tri(h, "h")
            self.assertTrue(any(abs(x - 50.42) < 1e-4 for x in v), (n, v))
            self.assertTrue(any(abs(y - 50.88) < 1e-4 for y in ng), (n, ng))
            for ds in (v, ng):
                self.assertTrue(all(0 < x < 100 for x in ds))
                self.assertTrue(all(abs((b - a) - 100.0 / n) < 1e-4 for a, b in zip(ds, ds[1:])))
            # đủ mọi đường trong ảnh: số đường = n - 1 hoặc n (ô mép cụt)
            self.assertIn(len(v), (n - 1, n))
            self.assertIn(len(ng), (n - 1, n))

    def test_khong_co_goc_nhu_cu(self):
        h = self.c.call("Luoi.duong", 5)
        self.assertEqual(self._vi_tri(h, "v"), [20.0, 40.0, 60.0, 80.0])
        self.assertEqual(self.c.call("Luoi.duong", 5, None, None), h)
        self.assertEqual(self.c.call("Luoi.vach", 4, None), [25.0, 50.0, 75.0])
        self.assertEqual(self.c.call("Luoi.duong", 0, 50.42, 50.88), "")


class TestTrang(unittest.TestCase):
    def test_trang_nap_ban_dung_chung(self):
        s = doc("pi_nav", "tagview", "templates", "index.html")
        for f in ("luoi.js", "luoi.css"):
            self.assertIn(f, s)
            self.assertTrue(os.path.isfile(os.path.join(STATIC, f)))
        self.assertFalse(os.path.exists(os.path.join(REPO, "pi_cam", "Cam_Live.html")))

    def test_dau_tam_mau_trang(self):
        s = doc("pi_nav", "tagview", "static", "luoi.css")
        tam = s[s.index(".luoi-phu .tam"):s.index(".luoi-thanh {")]
        self.assertNotIn("orange", tam)
        self.assertIn("border: 1px solid white", tam)
        self.assertIn("box-shadow: 0 0 0 1px black", tam)

    def test_server_khong_con_ve_chu_thap(self):
        s = doc("pi_nav", "tagview", "tagdiag.py")
        than = s[s.index("def draw_principal"):s.index("def draw_overlay")]
        self.assertNotIn("cv2.rectangle", than)
        self.assertNotIn("cx - 16", than)


if __name__ == "__main__":
    unittest.main()
