# -*- coding: utf-8 -*-
"""2.0.0: đo thước rìa bánh ở "Đặt xe theo bảng tag" – phép tính, mốc lộ trình, sổ CSV, API. Chỉ tệp tạm."""
import csv
import json
import os
import time
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PI_NAV = os.path.dirname(HERE)
TV = os.path.join(PI_NAV, "tagview")
sys.path.insert(0, TV)
sys.path.insert(0, PI_NAV)
import place_log as pl                  # noqa: E402
import app as tv                        # noqa: E402

try:
    from py_mini_racer import MiniRacer
except ImportError:
    MiniRacer = None

WALL = (-1522, -1577)


def _maps(tmp):
    os.makedirs(os.path.join(tmp, "lo_trinh"))
    with open(os.path.join(tmp, "lo_trinh", "diem_dich.json"), "w", encoding="utf-8") as fh:
        json.dump({"diem": [{"i": 7, "j": 5}, {"i": 5, "j": 2}, {"i": 3, "j": 4}, {"i": 4, "j": 6}]}, fh)
    return tmp


class TestTinh(unittest.TestCase):
    def test_tam_va_huong_tu_so_do_that(self):
        for do, tam, th in (((1985, 1900, 1790, 1915), (366, 331), -94.4),
                            ((1990, 2000, 1798, 2000), (372, 423), -90.0),
                            ((798, 1700, 980, 1700), (-633, 123), 90.0)):
            k = pl.tinh(do, WALL, (365, 375, -90))
            self.assertEqual(((k["x_that"], k["y_that"]), k["th_that"], k["lech_banh"]), (tam, th, False))
        k = pl.tinh((1985, 1900, 1790, 1915), WALL, (365, 375, -90))
        self.assertEqual((k["sai_vi_tri_mm"], k["sai_huong_deg"], k["kc_banh_mm"]), (45, -4.4, 196))
        self.assertTrue(pl.tinh((1990, 2000, 1775, 2000), WALL, (0, 0, 0))["lech_banh"])      # 215 mm

    def test_banh_trung_nhau_bi_tu_choi(self):
        self.assertRaises(ValueError, pl.tinh, (1, 1, 1, 1), WALL, (0, 0, 0))

    @unittest.skipIf(MiniRacer is None, "khong co py_mini_racer – JS CHUA KIEM")
    def test_ky_vong_js_khop_phep_tinh_py(self):
        c = MiniRacer()
        c.eval("var window = {}, __e = { addEventListener: function () {} };"
               " var document = { getElementById: function () { return __e; } };")
        with open(os.path.join(TV, "static", "place.js"), encoding="utf-8") as fh:
            c.eval(fh.read())
        for th, phia in ((0, "+y"), (90, "−x"), (180, "−y"), (-90, "+x")):
            self.assertEqual(c.eval("window.PlaceBox.phiaTrai(%d)" % th), phia)
            k = json.loads(c.eval("JSON.stringify(window.PlaceBox.kyVong(365, 375, %d, 192, -1522, -1577))" % th))
            kq = pl.tinh([k[n] for n in pl.DO], WALL, (365, 375, th))
            self.assertEqual((kq["x_that"], kq["y_that"], kq["sai_huong_deg"], kq["kc_banh_mm"]), (365, 375, 0.0, 192))
        k = json.loads(c.eval("JSON.stringify(window.PlaceBox.kyVong(365, 375, -90, 192, -1522, -1577))"))
        self.assertEqual(k, {"Lx": 1983, "Ly": 1952, "Rx": 1791, "Ry": 1952})


@unittest.skipIf(MiniRacer is None, "khong co py_mini_racer – JS CHUA KIEM")
class TestTrangJs(unittest.TestCase):
    """calib.js + place.js chạy cùng nhau trên DOM giả: nút mốc, chọn mốc, sửa hướng, lưu."""

    def test_chon_moc_va_luu(self):
        gia = r"""
          var window = globalThis, __els = {}, __post = [];
          function El() { var e = { children: [], value: "", innerHTML: "", textContent: "", hidden: false, style: {},
            classList: { toggle: function () {}, add: function () {}, remove: function () {} }, parentNode: {},
            appendChild: function (c) { e.children.push(c); }, setAttribute: function () {},
            addEventListener: function (t, f) { e["on_" + t] = f; }, insertAdjacentHTML: function () {},
            removeChild: function () {}, firstChild: null }; return e; }
          var document = { getElementById: function (i) { return __els[i] || (__els[i] = El()); },
            createElement: El, createElementNS: El };
          var setTimeout = function () {}, addEventListener = function () {};
          window.requestAnimationFrame = function () {};
          var MapView = { SCALE: 1, frame: function () { return { base: {} }; }, home: function () { return {}; },
            P: function (f, x, y) { return [x, y]; }, GRID: [] };
          var __plan = { room: {}, run_area: {}, tags: [], visibility: [[]], warnings: [], cam_ext: { x_m: .1, y_m: 0 },
            half_fov_h_left: 20, half_fov_h_right: 20, dist_m: 1, points: [{ tag_id: 5, x_mm: 212, y_mm: 537,
            yaw_deg: 0, warns: [], direction: "" }] };
          var fetch = function (u, o) { var j;
            if (u === "/api/calib/plan") j = __plan;
            else if (u === "/api/place/marks") j = { wall_x: -1522, wall_y: -1577, rong: 192, marks: [{ moc: "a",
              i: 7, j: 5, x_mm: 365, y_mm: 375, yaw_deg: -90, warns: [] }] };
            else if (o && o.method === "POST") { __post.push([u, JSON.parse(o.body)]); j = { ok: true, kq: {} }; }
            else j = { rows: [] };
            return Promise.resolve({ status: 200, json: function () { return Promise.resolve(j); } }); };
        """
        c = MiniRacer()
        c.eval(gia)
        for f in ("place.js", "calib.js"):
            with open(os.path.join(TV, "static", f), encoding="utf-8") as fh:
                c.eval(fh.read())
        j = lambda e: json.loads(c.eval("JSON.stringify(%s)" % e))
        self.assertEqual(j("__els['cal-tags'].children.map(function (b) { return [b.textContent, b.className || '']; })"),
                         [["Tag 5", ""], ["a", "moc"], ["Tự do", "moc"]])
        c.eval("__els['cal-tags'].children[1].onclick()")
        self.assertIn("<td>1983</td><td>1952</td><td>1791</td><td>1952</td>", j("__els['pl-kv'].innerHTML"))
        self.assertIn("bánh trái phía +x", j("__els['pl-kv'].innerHTML"))
        c.eval("__els['pl-huong'].value = '90'; __els['pl-huong'].on_change();")
        self.assertIn("bánh trái phía −x", j("__els['pl-kv'].innerHTML"))
        c.eval("['Lx','Ly','Rx','Ry'].forEach(function (n, k) { __els['pl-' + n].value = String(100 + k); });"
               " __els['pl-luu'].on_click();")
        self.assertEqual(j("__post[0]"), ["/api/place/save", {"diem": "a", "rong": 192, "luot": "", "ghi_chu": "",
                         "Lx": 100, "Ly": 101, "Rx": 102, "Ry": 103, "yaw": 90, "o_i": 7, "o_j": 5}])


class TestMoc(unittest.TestCase):
    def test_tam_o_va_huong_doan_cuoi(self):
        with tempfile.TemporaryDirectory() as tmp:
            ds = pl.moc_lo_trinh(_maps(tmp))
        self.assertEqual([(m["moc"], m["x_mm"], m["y_mm"], m["yaw_deg"]) for m in ds],
                         [("a", 365, 375, -90), ("b", -135, -375, -90), ("c", -635, 125, 90), ("d", -385, 625, 90)])
        self.assertEqual([pl.lam_tron_huong(a) for a in (3, 91, 178, -179, -92)], [0, 90, 180, 180, -90])
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(pl.moc_lo_trinh(tmp), [])

    def test_pose_web_va_nofix(self):
        live = {"pose": {"x_mm": -120.4, "y_mm": -406.0, "th_mrad": -1543.0}}
        info = {"pose": [{"t": 100.0, "tags": [[3, 1.1]]}]}
        r = pl.pose_web(live, info, now=102.0)
        self.assertEqual((r["x_web"], r["th_web"], r["nguon_pose"], r["tag_dung"]), (-120, -88.4, "POSE", "3"))
        self.assertEqual(pl.pose_web(live, info, now=200.0)["nguon_pose"], "NOFIX")
        self.assertEqual(pl.pose_web(None, None)["nguon_pose"], "")


class TestSo(unittest.TestCase):
    def test_giu_header_va_dong_cu_chi_xoa_dong_do_cua_diem(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = pl.duong_dan(tmp, "tag", "2026-12-04")
            os.makedirs(os.path.dirname(path))
            cu = ",".join(pl.COT_CU["tag"]) + '\n00:02,ID2,-x,10,-722,-10,-723,12,-177.8,0.81,"bang +10; a, b"\n'
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(cu)
            self.assertIsNone(pl.xoa_cuoi(tmp, "ID2"))                       # dòng cũ không có Lx: không đụng
            row, _ = pl.dong_moi("ID2", (500, 800, 308, 800), (-1118, -777, 180), WALL, gio="15:00")
            pl.them_dong(tmp, "tag", "2026-12-04", row)
            with open(path, encoding="utf-8", newline="") as fh:
                doc = list(csv.reader(fh))
            self.assertEqual(doc[0][:11], pl.COT_CU["tag"])
            self.assertEqual(doc[1][:11], next(csv.reader([cu.splitlines()[1]])))
            self.assertEqual(doc[0][11:], pl.COT_MOI["tag"])
            self.assertEqual([r["Lx"] for r in pl.lich_su(tmp, "ID2")], ["500"])
            self.assertEqual(pl.lich_su(tmp, "ID3"), [])
            self.assertEqual(pl.xoa_cuoi(tmp, "ID2"), path)
            with open(path, encoding="utf-8") as fh:
                self.assertEqual(fh.read().splitlines()[1], cu.splitlines()[1] + "," * len(pl.COT_MOI["tag"]))


class TestApi(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cu = (tv.S.data_root, tv.S.maps_dir, tv.S.live_url, tv.S.pose_file, tv.S.plan, tv.S.diag)
        tv.S.data_root = os.path.join(self.tmp.name, "data")
        tv.S.maps_dir = _maps(os.path.join(self.tmp.name, "maps"))
        tv.S.live_url = tv.S.pose_file = None
        tv.S.plan = {"points": [{"tag_id": 5, "x_mm": 212.0, "y_mm": 537.0, "yaw_deg": 0.0}],
                     "tags": [{"id": 5, "x_mm": 1355.0, "y_mm": 537.0, "normal_x": -1.0, "normal_y": 0.0}],
                     "cam_ext": {"x_m": 0.143}}
        tv.S.diag = {"camera": {"x": 0.355, "y": 0.537, "yaw": 1.5}, "tags": [{"id": 5, "dist_m": 0.85}]}
        tv.S.t_diag = time.monotonic()
        self.c = tv.app.test_client()

    def tearDown(self):
        tv.S.data_root, tv.S.maps_dir, tv.S.live_url, tv.S.pose_file, tv.S.plan, tv.S.diag = self.cu
        self.tmp.cleanup()

    def test_luu_xem_tai_xoa(self):
        j = self.c.get("/api/place/marks").get_json()
        self.assertEqual((j["wall_x"], j["wall_y"], [m["moc"] for m in j["marks"]]), (-1522, -1577, list("abcd")))
        body = {"diem": "a", "Lx": 1985, "Ly": 1900, "Rx": 1790, "Ry": 1915, "rong": 192, "luot": "1", "yaw": -90}
        j = self.c.post("/api/place/save", json=body).get_json()
        self.assertEqual((j["ok"], j["kq"]["x_that"], j["kq"]["y_that"], j["kq"]["sai_huong_deg"]),
                         (True, 366, 331, -4.4))
        r = self.c.get("/api/place/log?diem=a").get_json()["rows"][0]
        self.assertEqual((r["o_i"], r["x_dich_mm"], r["x_thuoc_mm"], r["cam_x"], r["luot"]),
                         ("7", "365", "366", "355", "1"))
        body = {"diem": "ID5", "Lx": 1734, "Ly": 2210, "Rx": 1734, "Ry": 2018, "rong": 192}
        self.assertTrue(self.c.post("/api/place/save", json=body).get_json()["ok"])
        r = self.c.get("/api/place/log?diem=ID5").get_json()["rows"][0]
        self.assertEqual((r["tuong"], r["bang_doc_tuong_mm"], r["cam_dat_x"], r["cam_dat_y"], r["dist_m"],
                          r["cam_tinh_x"]), ("+x", "537", "355", "537", "0.85", "355"))
        res = self.c.get("/api/place/csv?loai=moc")
        self.assertIn("do_lo_trinh.csv", res.headers["Content-Disposition"])
        self.assertTrue(res.data.startswith(b"gio,luot,moc,"))
        self.assertEqual(self.c.post("/api/place/delete", json={"diem": "a"}).status_code, 409)
        self.assertTrue(self.c.post("/api/place/delete", json={"diem": "a", "confirm": True}).get_json()["ok"])
        self.assertEqual(self.c.get("/api/place/log?diem=a").get_json()["rows"], [])

    def test_so_thieu_hoac_diem_la_khong_ghi_gi(self):
        for body in ({"diem": "a", "Lx": 1}, {"diem": "z", "Lx": 1, "Ly": 2, "Rx": 3, "Ry": 4, "rong": 192},
                     {"diem": "a", "Lx": "nan", "Ly": 2, "Rx": 3, "Ry": 4, "rong": 192}):
            self.assertFalse(self.c.post("/api/place/save", json=body).get_json()["ok"], body)
        body = {"diem": "a", "Lx": 1, "Ly": 2, "Rx": 3, "Ry": 4, "rong": 192, "o_i": 1, "o_j": 1}
        self.assertEqual(self.c.post("/api/place/save", json=body).status_code, 409)      # mốc đã đổi
        self.assertFalse(os.path.exists(tv.S.data_root))

class TestCssHidden(unittest.TestCase):
    def test_pl_hang_hidden_khong_bi_flex_de(self):
        css = open(os.path.join(TV, "static", "tagview.css"), encoding="utf-8").read()
        self.assertRegex(css, r"\.pl-hang\[hidden\][^{]*\{\s*display:\s*none")


if __name__ == "__main__":
    unittest.main()
