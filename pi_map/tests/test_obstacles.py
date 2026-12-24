# -*- coding: utf-8 -*-
"""Chướng ngại (hình vẽ) lưu trên Pi theo bản đồ – thư mục tạm, không chạm phần cứng."""
import json
import pathlib
import tempfile
import unittest

import test_js_dom as dom

import app as webapp
import quyen_thu
import map_store

HINH = [{"type": "line", "points": [[0, 0], [500, 0]], "width_mm": 80, "so": 1},
        {"type": "rect", "points": [[100, 100], [400, 300]], "width_mm": 50, "so": 2, "an": True, "locked": True}]


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        old, map_store.USER_DIR = map_store.USER_DIR, pathlib.Path(tmp.name)
        self.addCleanup(setattr, map_store, "USER_DIR", old)
        self.c = quyen_thu.may()

    def new(self, name):
        map_store.new_empty_map(name, {"x_min_mm": -1000, "x_max_mm": 1000, "y_min_mm": -1000, "y_max_mm": 1000})
        return name + ".json"

    def get(self, f):
        return self.c.get("/api/obstacles/" + f).get_json()

    def post(self, f, hinh, ver):
        return self.c.post("/api/obstacles/" + f, json={"hinh": hinh, "ver": ver})


class TestLuu(Base):
    def test_luu_tai_lai_con_du_ke_ca_ban_do_chi_doc(self):
        for f in ("default.json", self.new("phong_a")):
            self.assertEqual((self.get(f)["co_file"], self.get(f)["ver"]), (False, 0))
            self.assertEqual(self.post(f, HINH, 0).get_json(), {"ok": True, "ver": 1})
            d = self.get(f)
            self.assertEqual((d["co_file"], d["ver"], d["hinh"]), (True, 1, HINH), f)
        tep = map_store.USER_DIR / "chuong_ngai" / "default.json"
        self.assertEqual(json.loads(tep.read_text())["don_vi"], "mm")
        # tệp chướng ngại không lẫn vào danh sách bản đồ
        self.assertEqual([m["file"] for m in map_store.list_maps()], ["default.json", "phong_a.json"])

    def test_xoa_va_nhieu_phong(self):
        a, b = self.new("phong_a"), self.new("phong_b")
        self.post(a, HINH, 0)
        self.post(b, HINH[:1], 0)
        self.assertEqual((len(self.get(a)["hinh"]), len(self.get(b)["hinh"])), (2, 1))
        self.assertEqual(self.post(a, [], 1).get_json()["ok"], True)       # xoá hết: vẫn là "đã lưu"
        self.assertEqual((self.get(a)["co_file"], self.get(a)["hinh"], len(self.get(b)["hinh"])), (True, [], 1))
        map_store.delete_map(b)
        self.new("phong_b")
        self.assertFalse(self.get(b)["co_file"])                            # không thừa hình của bản đồ đã xoá

    def test_nhan_ban_chep_chuong_ngai(self):
        a = self.new("phong_a")
        self.post(a, HINH, 0)
        map_store.clone_map(a, "ban sao")
        self.assertEqual(self.get("ban_sao.json")["hinh"], HINH)

    def test_phien_ban_cu_khong_de_len(self):
        self.post("default.json", HINH, 0)
        r = self.post("default.json", [], 0)
        self.assertEqual((r.status_code, r.get_json()["ma_loi"], len(r.get_json()["hinh"])), (409, "CU", 2))
        self.assertEqual(len(self.get("default.json")["hinh"]), 2)

    def test_du_lieu_sai_bi_tu_choi(self):
        for bad in (None, {}, [{"type": "x", "points": [[0, 0], [1, 1]], "width_mm": 5}],
                    [{"type": "line", "points": [[0, 0]], "width_mm": 5}],
                    [{"type": "line", "points": [[0, 0], [1, "a"]], "width_mm": 5}],
                    [{"type": "line", "points": [[0, 0], [1, 1]]}]):
            self.assertEqual(self.post("default.json", bad, 0).status_code, 400, bad)
        self.assertEqual(self.c.post("/api/obstacles/default.json", data="x").status_code, 400)
        self.assertEqual(self.c.get("/api/obstacles/khong_co.json").status_code, 404)

    def test_khong_noi_vao_lop_ghi(self):
        """1.6.0: chỉ bộ lập đường (qua ctl_lotrinh) dùng hình; lớp ghi và vòng canh nhịp sống thì không."""
        for f in ("esp_ctl.py", "ctl_watch.py", "map_grid.py", "static/ctl.js"):
            s = dom._doc(*f.split("/"))
            for tu in ("obstacles(", "chuong_ngai", "shapes"):
                self.assertNotIn(tu, s, f)


EXTRA = r"""
var __ob = [], __f0 = fetch;
fetch = function (url, opt) {
  if (url.indexOf("/api/obstacles/") !== 0) return __f0(url, opt);
  __ob.push([url.slice(15), opt ? JSON.parse(opt.body) : null]);
  var j = { ok: true, ver: __ob.length };
  return Promise.resolve({ json: function () { return Promise.resolve(j); } });
};
function __rows() { return document.getElementById("ob-list").children.map(function (li) {
  return li.children.map(function (c) { return c.textContent; }); }); }
function __btn(k, n) { document.getElementById("ob-list").children[k].children[n].fire("click", {}); }
var __H = %s;
"""


@unittest.skipIf(dom.MiniRacer is None, "khong co py_mini_racer (pip install mini-racer) – JS CHUA KIEM")
class TestDanhSachJs(unittest.TestCase):
    def setUp(self):
        self.c = dom.TestTrangTrongV8.ctx(dom.TestTrangTrongV8())
        self.c.eval(EXTRA % json.dumps(HINH))
        self.c.eval('__boot(); mapFile = "default.json"; obAdopt({ co_file: true, ver: 3, hinh: __H }); draw();')

    def j(self, expr):
        return json.loads(self.c.eval("JSON.stringify(%s)" % expr))

    def test_danh_sach_ten_loai_nut(self):
        self.assertEqual(self.j("__rows()"), [["o1  đoạn thẳng", "Ẩn", "Xoá"], ["o2  hình vuông – khoá", "Hiện", "Xoá"]])

    def test_bam_dong_thi_chon_hinh_va_hinh_an_khong_chon(self):
        self.c.eval('document.getElementById("ob-list").children[1].fire("click", {})')
        self.assertEqual(self.j("selectedIdx"), -1)
        self.c.eval('document.getElementById("ob-list").children[0].fire("click", {})')
        self.assertEqual(self.j("selectedIdx"), 0)
        self.assertFalse(self.j("hitTestShape(shapes[1], 200, 200)"))

    def test_an_va_xoa_gui_len_may_chu(self):
        self.c.eval("__btn(0, 1)")
        self.assertEqual(self.j("[__ob.length, __ob[0][0], __ob[0][1].ver, __ob[0][1].hinh[0].an]"),
                         [1, "default.json", 3, True])
        self.c.eval("__btn(0, 2)")
        self.assertEqual(self.j("shapes.map(obName)"), ["o2"])           # tên không đánh lại

    def test_xoa_het_giu_hinh_khoa(self):
        self.c.eval('document.getElementById("ob-clear").fire("click", {})')
        self.assertEqual(self.j("shapes.map(obName)"), ["o2"])
        self.assertTrue(self.j('document.getElementById("ob-clear").disabled'))

    def test_hinh_moi_lay_so_tiep_theo(self):
        self.c.eval('shapes.push(shapeNorm({ type: "poly", points: [[0,0],[1,1]] })); saveCurrentMap();')
        self.assertEqual(self.j("shapes.map(obName)"), ["o1", "o2", "o3"])


if __name__ == "__main__":
    unittest.main()
