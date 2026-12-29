# -*- coding: utf-8 -*-
"""Đo thực tế (2.3.0): tab Tự do ghi vi_tri_thuc.csv, thống kê sai số đọc cả ba tệp. Chỉ tệp tạm."""
import csv
import json
import os
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PI_NAV = os.path.dirname(HERE)
TV = os.path.join(PI_NAV, "tagview")
sys.path.insert(0, TV)
sys.path.insert(0, PI_NAV)
import place_log as pl                  # noqa: E402
import thuc_te as T                     # noqa: E402
import app as tv                        # noqa: E402
from test_tagview_place import _maps    # noqa: E402

try:
    from py_mini_racer import MiniRacer
except ImportError:
    MiniRacer = None


def dong_pose(thu_muc, tuoi=0.0):
    with open(os.path.join(thu_muc, "pose_last.json"), "w") as fh:
        json.dump({"pose": [{"seq": 1, "t": time.time() - tuoi, "conf": .5, "x_mm": -132, "y_mm": -380,
                             "yaw_deg": 2.0, "tags": [[4, 1.29]]}]}, fh)


class TestTuDo(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cu = (tv.S.data_root, tv.S.maps_dir, tv.S.live_url, tv.S.pose_file, tv.S.tk, tv.S.cfg)
        tv.S.data_root = os.path.join(self.tmp.name, "data")
        tv.S.maps_dir = _maps(os.path.join(self.tmp.name, "maps"))
        tv.S.live_url = os.path.join(self.tmp.name, "live.json")
        tv.S.pose_file = os.path.join(self.tmp.name, "pose_last.json")
        tv.S.tk = tv.S.cfg = None
        with open(tv.S.live_url, "w") as fh:                       # odometry lệch 30 mm
            json.dump({"pose": {"x_mm": -135, "y_mm": -345, "th_mrad": 0, "age_s": 0.1}}, fh)
        dong_pose(self.tmp.name)
        self.c = tv.app.test_client()
        self.wx, self.wy = pl.goc_tuong(pl.tuong_phong.tuong_dang_dung(tv.S.maps_dir))

    def tearDown(self):
        tv.S.data_root, tv.S.maps_dir, tv.S.live_url, tv.S.pose_file, tv.S.tk, tv.S.cfg = self.cu
        self.tmp.cleanup()

    def body(self, **kw):
        # tâm thật (-135, -375), mũi 0°: bánh trái y + 96, bánh phải y - 96
        return dict({"diem": "TUDO", "rong": 192, "huong": 0, "Lx": -135 - self.wx, "Rx": -135 - self.wx,
                     "Ly": -279 - self.wy, "Ry": -471 - self.wy, "luot": "1", "ghi_chu": "a,b"}, **kw)

    def test_ghi_dung_cot_vi_tri_thuc_va_thong_ke(self):
        j = self.c.post("/api/place/save", json=self.body()).get_json()
        self.assertEqual((j["ok"], j["kq"]["x_that"], j["kq"]["y_that"], j["kq"]["th_that"], j["canh"]),
                         (True, -135, -375, 0.0, []))
        tep = os.path.join(tv.S.data_root, time.strftime("%Y-%m-%d"), "vi_tri_thuc.csv")
        with open(tep, encoding="utf-8", newline="") as fh:
            r = csv.DictReader(fh)
            self.assertEqual(r.fieldnames, T.COT)
            row = next(r)
        self.assertEqual((row["x_web"], row["y_web"], row["cam_xe_x"], row["tag_dung"], row["dist_m"], row["ghi_chu"]),
                         ("-135", "-345", "-132", "4", "1.29", "a,b"))
        tk = {(r["nhom"], r["gia_tri"], r["nguon"]): r for r in self.c.get("/api/do_thuc/thong_ke").get_json()["dong"]}
        self.assertEqual((tk["tất cả", "", "odometry"]["vt_tb"], tk["tất cả", "", "camera"]["vt_max"]), (30.0, 5.8))
        self.assertEqual(tk["tag", "4", "camera"]["huong_tb"], 2.0)
        self.assertEqual(tk["khoảng cách", "1,2–1,6 m", "odometry"]["vt_n"], 1)
        res = self.c.get("/api/do_thuc/thong_ke.csv")
        self.assertIn("attachment", res.headers["Content-Disposition"])
        self.assertIn("nhom,gia_tri,nguon,vt_n", res.get_data(as_text=True))
        rows = self.c.get("/api/place/log?diem=TUDO").get_json()["rows"]
        self.assertEqual(len(rows), 1)
        self.assertIn("vi_tri_thuc.csv", self.c.get("/api/place/csv?loai=tudo").headers["Content-Disposition"])
        self.assertTrue(self.c.post("/api/place/delete", json={"diem": "TUDO", "confirm": True}).get_json()["ok"])
        self.assertEqual(self.c.get("/api/place/log?diem=TUDO").get_json()["rows"], [])

    def test_khong_can_live_va_canh_bao_huong_banh(self):
        dong_pose(self.tmp.name, tuoi=60)
        tv.S.t_diag = 0.0                                           # Live tắt: Tự do vẫn ghi được
        j = self.c.post("/api/place/save", json=self.body(huong=180)).get_json()
        self.assertTrue(j["ok"])
        self.assertIn("xem lại bánh", j["canh"][0])
        row = pl.lich_su(tv.S.data_root, "TUDO")[0]
        self.assertEqual((row["cam_xe_x"], row["nguon_pose"]), ("", "NOFIX"))

    def test_so_sai_khong_ghi(self):
        for kw in ({"Lx": "a"}, {"Lx": -1}, {"huong": 270}):
            self.assertFalse(self.c.post("/api/place/save", json=self.body(**kw)).get_json()["ok"], kw)
        self.assertFalse(os.path.exists(tv.S.data_root))


class TestThongKe(unittest.TestCase):
    def test_gop_ba_tep_va_goc_quan(self):
        with tempfile.TemporaryDirectory() as tmp:
            goc = os.path.join(tmp, "2026-12-04")
            os.makedirs(goc)
            with open(os.path.join(goc, "do_lo_trinh.csv"), "w", encoding="utf-8") as fh:
                fh.write("gio,x_thuoc_mm,y_thuoc_mm,huong_thuoc_deg,x_web,y_web,th_web,cam_x,cam_y,cam_yaw,tag_dung\n"
                         "1,0,0,179,30,40,-179,,,,\n")
            with open(os.path.join(goc, "kiem_tag_6diem.csv"), "w", encoding="utf-8") as fh:
                fh.write("gio,tag,x_that,y_that,th_that,x_web,y_web,th_web,cam_tinh_x,cam_tinh_y,yaw_tinh_deg,dist_m\n"
                         "1,ID3,0,0,0,,,,143,0,2,1.0\n")
            t = T.ThongKe(tmp)
            tk = {(r["nhom"], r["gia_tri"], r["nguon"]): r for r in t.lay()["dong"]}
            self.assertEqual(tk["tất cả", "", "odometry"]["huong_tb"], 2.0)       # góc quấn đúng
            self.assertEqual(tk["tag", "3", "camera"]["huong_tb"], 2.0)           # kiem_tag_6diem.csv có mặt
            self.assertFalse(hasattr(t, "start"))                                 # không luồng nền

    def test_camera_lui_ve_tam_xe(self):
        row = {"x_thuoc_mm": "-87", "y_thuoc_mm": "-348", "huong_thuoc_deg": "-84.5", "cam_x": "-76", "cam_y": "-490",
               "cam_yaw": "-84.28", "tag_dung": "3"}                # dòng thật 04/12 16:11
        (m,) = T.mau(row, "do_lo_trinh.csv", (143.0, 0.0))
        self.assertEqual(m[0], "camera")
        self.assertLess(m[1], 5.0)
        (m,) = T.mau(row, "do_lo_trinh.csv", None)
        self.assertEqual((m[1], round(m[2], 2)), (None, 0.22))


@unittest.skipIf(MiniRacer is None, "khong co py_mini_racer – JS CHUA KIEM")
class TestJs(unittest.TestCase):
    def test_tu_do_hien_hang_huong_va_gui_huong(self):
        gia = r"""
          var window = globalThis, __els = {}, __post = [];
          function El() { var e = { children: [], value: "", innerHTML: "", textContent: "", hidden: false, style: {},
            classList: { toggle: function () {}, add: function () {}, remove: function () {} }, parentNode: {},
            appendChild: function (c) { e.children.push(c); }, setAttribute: function () {},
            addEventListener: function (t, f) { e["on_" + t] = f; }, insertAdjacentHTML: function () {},
            removeChild: function () {}, firstChild: null }; return e; }
          var document = { getElementById: function (i) { return __els[i] || (__els[i] = El()); }, createElement: El };
          var fetch = function (u, o) { var j = { rows: [], ok: true, kq: { x_that: 1, y_that: 2, th_that: 0 }, canh: [] };
            if (o && o.method === "POST") __post.push([u, JSON.parse(o.body)]);
            return Promise.resolve({ json: function () { return Promise.resolve(j); } }); };
        """
        c = MiniRacer()
        c.eval(gia)
        with open(os.path.join(TV, "static", "place.js"), encoding="utf-8") as fh:
            c.eval(fh.read())
        j = lambda e: json.loads(c.eval("JSON.stringify(%s)" % e))
        c.eval("window.PlaceBox.chon({ tu_do: true, yaw_deg: 0 }); __els['pl-huong'].value = '90';")
        self.assertEqual(j("[__els['pl-huong-hang'].hidden, __els['pl-hc'].checked]"), [False, True])
        self.assertEqual(j("__els['pl-csv'].href"), "/api/place/csv?loai=tudo")
        c.eval("['Lx','Ly','Rx','Ry'].forEach(function (n, k) { __els['pl-' + n].value = String(100 + k); });"
               " __els['pl-luu'].on_click();")
        self.assertEqual(j("__post[0]"), ["/api/do/luu", {"diem": "TUDO", "rong": 192, "luot": "", "ghi_chu": "", "hieu_chuan": True,
                         "Lx": 100, "Ly": 101, "Rx": 102, "Ry": 103, "huong": 90}])

    def test_bang_thong_ke(self):
        c = MiniRacer()
        c.eval("var window = globalThis, __e = {}; function E(){return {value:'',innerHTML:'',hidden:false,"
               "addEventListener:function(){},classList:{toggle:function(){}}};}"
               "var document={getElementById:function(i){return __e[i]||(__e[i]=E());}};")
        with open(os.path.join(TV, "static", "place.js"), encoding="utf-8") as fh:
            c.eval(fh.read())
        c.eval("window.PlaceBox.veBang({ dong: [{ nhom: 'tag', gia_tri: '4', nguon: 'camera', vt_n: 2, vt_tb: 5,"
               " vt_rms: 6, vt_max: 7, huong_n: 2, huong_tb: -1, huong_rms: 1, huong_max: 2 }] });")
        self.assertIn("<td>tag 4 · cam</td><td>2</td><td>5/6/7</td>", c.eval("__e['tk-bang'].innerHTML"))


if __name__ == "__main__":
    unittest.main()
