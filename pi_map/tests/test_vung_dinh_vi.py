# -*- coding: utf-8 -*-
"""Pi 2.6.0 – lớp hiển thị "Vùng định vị được" của AGV Map (mặc định TẮT).

Tô nhạt ô mà TÂM Ô cách ít nhất một tag trong tầm của DỊCH VỤ định vị (`min_dist_m` … `max_dist_m` của
`apriltag.yaml`). CHỈ hiển thị, CHỈ xét khoảng cách phẳng – chưa xét hướng camera / tầm nhìn / vật che.

Không chạm phần cứng: chỉ đọc cấu hình, `app.test_client()`, và JS chạy trong V8 với DOM giả.
"""
import json
import math
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PI_MAP = os.path.dirname(HERE)
sys.path.insert(0, PI_MAP)

import tests  # noqa: F401, E402  (cô lập trạng thái máy thật)
import app as webapp                                        # noqa: E402
import tag_predict                                          # noqa: E402
import test_js_dom as dom                                   # noqa: E402

HTML = dom.HTML
MAP_JS = dom._doc("static", "map.js")
NGUONG = {"min_m": 0.4, "max_m": 1.75, "tags": {"6": 1.75}, "loi": ""}


class TestNguongTuNavconfig(unittest.TestCase):
    """Ngưỡng phải LẤY TỪ apriltag.yaml qua navconfig, không viết cứng trong pi_map."""

    def test_khop_navconfig(self):
        ng = tag_predict.nguong_khoang_cach()
        if ng["loi"]:
            self.skipTest("khong doc duoc apriltag.yaml: " + ng["loi"])
        sys.path.insert(0, os.path.join(os.path.dirname(PI_MAP), "pi_nav"))
        import localize
        import navconfig
        cfg = navconfig.load_config()
        f = cfg.filters
        self.assertEqual((ng["min_m"], ng["max_m"]), (f["min_dist_m"], f["max_dist_m"]))
        self.assertEqual(ng["tags"], {int(t.id): round(float(localize.max_dist(f, t.size_m)), 3)
                                      for t in cfg.tags.values()})
        self.assertTrue(ng["tags"])

    def test_khong_viet_cung_so_trong_js(self):
        khoi = MAP_JS[MAP_JS.index("function drawVungDinhVi"):]
        khoi = khoi[:khoi.index("\nfunction ")]
        self.assertNotIn("1.75", khoi)
        self.assertNotIn("0.4", khoi)

    def test_api(self):
        j = webapp.app.test_client().get("/api/loc-nguong").get_json()
        self.assertEqual(sorted(j), ["loi", "max_m", "min_m", "tags"])
        ng = tag_predict.nguong_khoang_cach()
        ng["tags"] = {str(k): v for k, v in ng["tags"].items()}      # JSON: khoá là chuỗi
        self.assertEqual(j, ng)


class TestOTich(unittest.TestCase):
    def test_o_tich_mac_dinh_tat(self):
        o = re.search(r'<label class="row"[^>]*><input type="checkbox" id="show-loc-zone"([^>]*)>', HTML)
        self.assertIsNotNone(o, "thieu o tich show-loc-zone trong the Hien thi")
        self.assertNotIn("checked", o.group(1))                     # mặc định TẮT
        nhan = HTML[o.end():HTML.index("</label>", o.end())]
        self.assertIn("Vùng định vị được", nhan)

    def test_ghi_chu_noi_ro_chua_xet_huong(self):
        i = HTML.index('id="show-loc-zone"')
        tip = re.search(r'title="([^"]*)"', HTML[HTML.rindex("<label", 0, i):i]).group(1)
        self.assertIn("CHƯA xét hướng camera", tip)
        self.assertIn("khoảng cách phẳng", tip)


@unittest.skipIf(dom.MiniRacer is None, "khong co py_mini_racer (pip install mini-racer) – JS CHUA KIEM")
class TestVeTrongV8(unittest.TestCase):
    """Một tag ID6 ở (85, 1208); lưới 11 × 8 ô 250 mm từ (−1510, −1000)."""

    MAU = "rgba(20,160,180,0.30)"          # token --map-loc-zone (DOM giả không có token -> màu dự phòng)

    def cho_mong(self):
        n = 0
        for i in range(11):
            for j in range(8):
                d = math.hypot(85 - (-1510 + 250 * i + 125), 1208 - (-1000 + 250 * j + 125))
                if 400 <= d <= 1750:
                    n += 1
        return n

    def ops(self, c):
        return [o for o in json.loads(c.eval("JSON.stringify(__ctx.__ops)")) if o[1] == self.MAU]

    def test_mac_dinh_khong_ve_gi(self):
        c = dom.TestTrangTrongV8.ctx(self)
        c.eval("__boot();")
        self.assertFalse(c.eval("showLocZone"))
        self.assertEqual(self.ops(c), [])
        self.assertIn("/api/loc-nguong", json.loads(c.eval("JSON.stringify(__fetched)")))

    def test_bat_thi_to_dung_so_o(self):
        c = dom.TestTrangTrongV8.ctx(self)
        c.eval("__boot(); locNguong = %s;" % json.dumps(NGUONG))
        c.eval('document.getElementById("show-loc-zone").fire("change", { target: { checked: true } });')
        self.assertTrue(c.eval("showLocZone"))
        ve = self.ops(c)
        self.assertEqual(len(ve), self.cho_mong())
        self.assertGreater(len(ve), 0)
        self.assertLess(len(ve), 88)                     # không phải tô cả lưới

    def test_khong_doc_duoc_nguong_thi_khong_ve(self):
        c = dom.TestTrangTrongV8.ctx(self)
        c.eval("__boot(); locNguong = { min_m: null, max_m: null, tags: {}, loi: 'OSError: x' };")
        c.eval('document.getElementById("show-loc-zone").fire("change", { target: { checked: true } });')
        self.assertEqual(self.ops(c), [])

    def test_tag_qua_gan_hoac_qua_xa_thi_o_khong_duoc_to(self):
        c = dom.TestTrangTrongV8.ctx(self)
        # dời tag ra ngoài phòng: mọi ô đều cách > max -> không ô nào được tô
        c.eval("__boot(); locNguong = %s;" % json.dumps(NGUONG))
        c.eval("mapData.tags = [{ id: 6, x_mm: 9000, y_mm: 9000, size_mm: 169 }];")
        c.eval('document.getElementById("show-loc-zone").fire("change", { target: { checked: true } });')
        self.assertEqual(self.ops(c), [])
        # tag ngay tâm ô: ô đó cách 0 mm < min_dist_m nên KHÔNG được tô, các ô quanh thì có
        c.eval("mapData.tags = [{ id: 6, x_mm: -1385, y_mm: -875, size_mm: 169 }]; draw();")
        self.assertGreater(len(self.ops(c)), 0)
        c.eval("locNguong = { min_m: 0.4, max_m: 0.3, tags: {}, loi: '' }; draw();")
        self.assertEqual(self.ops(c), [])                # min > max: không ô nào lọt


if __name__ == "__main__":
    unittest.main()
