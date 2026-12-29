# -*- coding: utf-8 -*-
"""Đo tag tại chỗ (AGV Live 2.3.0): khôi phục toạ độ tag từ 4 góc giả, tag lạ, CSV, hàng rào Lưu. Chỉ tệp tạm."""
import csv
import math
import os
import sys
import tempfile
import time
import types
import unittest

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
PI_NAV = os.path.dirname(HERE)
TV = os.path.join(PI_NAV, "tagview")
sys.path.insert(0, TV)
sys.path.insert(0, PI_NAV)
import geometry as geo                  # noqa: E402
import khao_sat                         # noqa: E402
import place_log as pl                  # noqa: E402
import do_tag as DT                     # noqa: E402
import app as tv                        # noqa: E402
from test_tagview_place import _maps    # noqa: E402

K = np.array([[500.0, 0, 320], [0, 500.0, 240], [0, 0, 1]])
EXT = geo.Extrinsic(0.143, 0.0, 0.25, 0.0, 0.0, 0.0)             # camera nằm ngang (pitch 0)


def tag_moi(i, x, y, z, yaw_deg, size=0.1685):
    return types.SimpleNamespace(id=i, size_m=size, x=x, y=y, z=z, yaw=math.radians(yaw_deg))


def goc_gia(tag, pose, ext=EXT):
    """Mô hình thuận: xe ở `pose` thấy tag -> 4 góc ảnh theo thứ tự của `khao_sat.pnp_tag` (y tag hướng xuống như `Tag.R`)."""
    import cv2
    n = np.array([math.cos(tag.yaw), math.sin(tag.yaw), 0.0])    # pháp tuyến hướng ra phòng (về phía camera)
    zt, yt = -n, np.array([0.0, 0.0, -1.0])                      # quy ước AprilTag: x phải, y XUỐNG, z vào tường
    xt = np.cross(yt, zt)
    R_map_tag = np.column_stack([xt, yt, zt])
    x, y, th = pose
    R_map_base = geo.rot_z(th)
    R_cam_tag = ext.R.T @ R_map_base.T @ R_map_tag
    t_c, _ = geo.observe_tag(pose, ext, (tag.x, tag.y, tag.z), tag.yaw)
    h = tag.size_m / 2
    objp = np.array([[-h, h, 0], [h, h, 0], [h, -h, 0], [-h, -h, 0]], dtype=np.float64)
    rv = cv2.Rodrigues(R_cam_tag)[0]
    uv, _ = cv2.projectPoints(objp, rv, t_c.reshape(3, 1), K, None)
    return uv.reshape(4, 2).tolist()


def hang(tid, corners, margin=60.0):
    return {"id": tid, "corners": corners, "margin": margin, "hamming": 0, "known": True, "edge_warn": False}


class TestHinhHoc(unittest.TestCase):
    def setUp(self):
        self.tag = tag_moi(5, 1.355, 0.537, 0.455, 180.0)         # tường +x, nhìn vào −x
        self.cfg = types.SimpleNamespace(tags={5: self.tag}, extrinsic=EXT)
        self.pose = (0.5, 0.45, math.radians(8.0))

    def test_khoi_phuc_x_y_z_yaw(self):
        o = DT.do_mot_tag(hang(5, goc_gia(self.tag, self.pose)), K, self.cfg, self.pose)
        self.assertIsNotNone(o)
        self.assertAlmostEqual(o["x_cam_mm"], 1355.0, delta=1.0)
        self.assertAlmostEqual(o["y_cam_mm"], 537.0, delta=1.0)
        self.assertAlmostEqual(o["z_cam_mm"], 455.0, delta=1.0)
        self.assertAlmostEqual(math.degrees(geo.wrap_pi(math.radians(o["yaw_cam_deg"] - 180.0))), 0.0, delta=0.2)
        self.assertLess(abs(o["d_vuong_goc_mm"]), 1.0)

    def test_tag_la_van_co_hang_va_khong_co_delta(self):
        la = tag_moi(9, 1.355, 0.2, 0.40, 180.0)
        cfg = types.SimpleNamespace(tags={}, extrinsic=EXT)         # bảng không có ID9
        r = DT.hang_xem(hang(9, goc_gia(la, self.pose)), K, cfg, self.pose)
        self.assertEqual(r["id"], 9)
        self.assertAlmostEqual(r["x_cam_mm"], 1355.0, delta=1.0)
        self.assertNotIn("d_vuong_goc_mm", r)

    def test_lech_bang_nghi_extrinsic(self):
        sai = tag_moi(5, 1.30, 0.537, 0.455, 180.0)                 # bảng lệch 55 mm vuông góc tường
        cfg = types.SimpleNamespace(tags={5: sai}, extrinsic=EXT)
        r = DT.hang_xem(hang(5, goc_gia(self.tag, self.pose)), K, cfg, self.pose)
        self.assertTrue(r["nghi"])
        self.assertAlmostEqual(abs(r["d_vuong_goc_mm"]), 55.0, delta=1.5)

    def test_trung_vi_va_dong_ghi_du_cot_goc(self):
        obs = [DT.do_mot_tag(hang(5, goc_gia(self.tag, self.pose)), K, self.cfg, self.pose) for _ in range(5)]
        tv_ = DT.trung_vi(obs)
        xe = {"nguon": "thuoc", "x_mm": 500.0, "y_mm": 450.0, "th_deg": 8.0, "do": {"Lx": "1", "Ly": "2", "Rx": "3", "Ry": "4"}}
        r = DT.dong_ghi("ID5", xe, self.tag, tv_, self.cfg, 455.0, 537.0, "x", "10:00:00")
        self.assertEqual(list(r), pl.COT_CU["dotag"])
        from check_pose import OBS_FIELDS
        self.assertEqual(DT.COT_GOC, OBS_FIELDS[-8:])               # tên cột góc dùng chung, không bản thứ hai
        self.assertEqual((r["Lx"], r["so_khung"], r["z_thuoc_mm"], r["extrinsic_pitch"]), ("1", 5, 455.0, 0.0))
        self.assertAlmostEqual(r["dz_thuoc_cam_mm"], 0.0, delta=1.0)
        self.assertNotIn("khong_thuoc", r["ghi_chu"])
        xe2 = dict(xe, nguon="web", do=dict.fromkeys(pl.DO, ""))
        self.assertIn("khong_thuoc", DT.dong_ghi("ID5", xe2, self.tag, tv_, self.cfg, "", "", "", "")["ghi_chu"])


class TestThuKhung(unittest.TestCase):
    def test_tag_mat_giua_chung_khong_du_lieu(self):
        khung = [{"tags": [{"id": 5}]}, {"tags": [{"id": 5}]}, {"tags": []}]
        st = {"t": 0}

        def lay():
            return st["t"], khung[min(st["t"], 2)] if st["t"] else None, True

        def ngu(_):
            st["t"] += 1
        ra, loi = DT.thu_khung(lay, 5, 5, 9.0, ngu=ngu)
        self.assertEqual(ra, [])
        self.assertIn("mất giữa chừng", loi)

    def test_live_tat_giua_chung(self):
        ra, loi = DT.thu_khung(lambda: (1, {"tags": [{"id": 5}]}, False), 3, 5, 1.0, ngu=lambda s: None)
        self.assertEqual((ra, "Live" in loi), ([], True))

    def test_nguon_thuoc_cu_hoac_trong(self):
        self.assertIn("chưa có", DT.pose_thuoc([])["loi"])
        cu = {"ngay": "2026-12-19", "gio": "10:00", "x_that": "1", "y_that": "2", "th_that": "3"}
        t = time.mktime(time.strptime("2026-12-19 10:05:00", "%Y-%m-%d %H:%M:%S"))
        self.assertEqual(DT.pose_thuoc([cu], now=t)["x_mm"], 1.0)
        self.assertIn("10 phút", DT.pose_thuoc([cu], now=t + 600)["loi"])


class TestCsvVaGoiY(unittest.TestCase):
    def test_doc_lai_va_giu_header_cu(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = pl.duong_dan(tmp, "dotag", "2026-12-19")
            os.makedirs(os.path.dirname(path))
            with open(path, "w", encoding="utf-8") as fh:             # header cũ: bớt vài cột cuối
                fh.write(",".join(pl.COT_CU["dotag"][:-3]) + "\n" + ",".join(["a"] * (len(pl.COT_CU["dotag"]) - 3)) + "\n")
            row = dict.fromkeys(pl.COT_CU["dotag"], "")
            row.update(gio="1", tag_id=5)
            pl.them_dong(tmp, "dotag", "2026-12-19", row)
            cot, rows = pl._doc(path)
            self.assertEqual(cot[:-3], pl.COT_CU["dotag"][:-3])
            self.assertEqual(cot, pl.COT_CU["dotag"])
            self.assertEqual((len(rows), rows[0][cot[0]], rows[1]["tag_id"]), (2, "a", "5"))

    def test_goi_y_va_canh_bao(self):
        tags = {5: tag_moi(5, 1.355, 0.537, 0.455, 180.0), 3: tag_moi(3, 0.1, -1.0, 0.45, 90.0)}
        rows = [{"tag_id": "5", "z_cam_mm": z, "z_thuoc_mm": t, "d_vuong_goc_mm": "2", "x_cam_mm": "1353",
                 "y_cam_mm": "540", "doc_tuong_thuoc_mm": "538"} for z, t in (("450", "452"), ("454", "452"), ("452", "452"))]
        rows += [{"tag_id": "3", "z_cam_mm": "300", "z_thuoc_mm": "", "d_vuong_goc_mm": "-45", "x_cam_mm": "0", "y_cam_mm": "0"}]
        g = {x["id"]: x for x in DT.goi_y(rows, tags)}
        self.assertEqual((g[5]["n"], g[5]["z_thuoc"], g[5]["z_cam"], g[5]["mad_z_cam"]), (3, 452.0, 452.0, 2.0))
        self.assertIn("y_mm:    538", g[5]["yaml"])                  # tường +x: thước thắng ở toạ độ dọc tường (y)
        self.assertIn("z_mm: 452", g[5]["yaml"])
        self.assertEqual(g[3]["yaml"], "")                           # lệch vuông góc > 30 mm: không đề xuất số
        self.assertIn("nghi extrinsic", g[3]["canh_bao"])


class TestApi(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        S = tv.S
        self.cu = (S.data_root, S.maps_dir, S.live_url, S.pose_file, S.plan_K, S.cfg, S.diag, S.t_diag)
        S.data_root = os.path.join(self.tmp.name, "data")
        S.maps_dir = _maps(os.path.join(self.tmp.name, "maps"))
        S.live_url = os.path.join(self.tmp.name, "live.json")
        S.pose_file = os.path.join(self.tmp.name, "pose_last.json")
        with open(S.live_url, "w") as fh:
            fh.write('{"pose": {"x_mm": 500, "y_mm": 450, "th_mrad": 139.6, "age_s": 0.1}}')
        self.tag = tag_moi(5, 1.355, 0.537, 0.455, 180.0)
        self.pose = (0.5, 0.45, 0.1396)
        S.cfg, S.plan_K = types.SimpleNamespace(tags={5: self.tag}, extrinsic=EXT, path=None), K
        S.diag = {"tags": [hang(5, goc_gia(self.tag, self.pose))], "pose": {"x": .5, "y": .45, "yaw": 8.0}}
        S.t_diag = time.monotonic()
        self.orig = DT.thu_khung

        def nhanh(lay, n, tid, to, ngu=None, **kw):                  # mỗi lần chờ = một khung dò mới
            def moi(_):
                S.t_diag = time.monotonic()
                S.diag = dict(S.diag)
            return self.orig(lay, n, tid, to, ngu=moi, **kw)
        DT.thu_khung = nhanh
        self.c = tv.app.test_client()

    def tearDown(self):
        DT.thu_khung = self.orig
        S = tv.S
        S.data_root, S.maps_dir, S.live_url, S.pose_file, S.plan_K, S.cfg, S.diag, S.t_diag = self.cu
        self.tmp.cleanup()

    def luu(self, **kw):
        return self.c.post("/api/dotag/save", json=dict({"diem": "TUDO", "nguon": "web", "tag_id": 5, "n": 4}, **kw)).get_json()

    def test_xem_co_hang_va_delta(self):
        j = self.c.get("/api/dotag/xem?nguon=web").get_json()
        self.assertTrue(j["live"])
        r = j["tags"][0]
        self.assertAlmostEqual(r["x_cam_mm"], 1355.0, delta=1.5)
        self.assertEqual(j["xe"]["nguon_pose"], "NOFIX")          # không có pose_last.json

    def test_luu_web_ghi_dong_va_khong_ghi_yaml(self):
        j = self.luu(z_thuoc=455, ghi_chu="a")
        self.assertTrue(j["ok"], j)
        self.assertEqual((j["row"]["so_khung"], j["row"]["nguon_xe"], j["row"]["z_thuoc_mm"]), (4, "web", 455.0))
        self.assertIn("khong_thuoc", j["row"]["ghi_chu"])
        tep = os.path.join(tv.S.data_root, time.strftime("%Y-%m-%d"), "do_tag_tai_cho.csv")
        with open(tep, encoding="utf-8", newline="") as fh:
            self.assertEqual(csv.DictReader(fh).fieldnames, pl.COT_CU["dotag"])
        lg = self.c.get("/api/dotag/log").get_json()
        self.assertEqual(len(lg["rows"]), 1)
        self.assertEqual(lg["goi_y"][0]["id"], 5)
        self.assertEqual(self.c.post("/api/dotag/delete", json={}).status_code, 409)
        self.assertTrue(self.c.post("/api/dotag/delete", json={"confirm": True}).get_json()["ok"])
        self.assertEqual(self.c.get("/api/dotag/log").get_json()["rows"], [])

    def test_luu_bi_tu_choi(self):
        S = tv.S
        self.assertIn("chi de xem", self.luu(nguon="localize")["error"])
        S.t_diag = time.monotonic() - 60                              # dò cũ / Live tắt
        self.assertIn("Live", self.luu()["error"])
        S.t_diag = time.monotonic()
        self.assertIn("thước", self.luu(nguon="thuoc", diem="a")["error"])        # chưa có lượt thước ở tab
        self.assertFalse(self.luu(tag_id=77)["ok"])                   # tag không có trong khung
        self.assertFalse(self.luu(n=1)["ok"])
        self.assertFalse(os.path.exists(os.path.join(S.data_root, time.strftime("%Y-%m-%d"), "do_tag_tai_cho.csv")))

    def test_nguon_thuoc_dung_luot_vua_luu(self):
        wx, wy = pl.goc_tuong(pl.tuong_phong.tuong_dang_dung(tv.S.maps_dir))
        body = {"diem": "TUDO", "rong": 192, "huong": 8, "Lx": 400 - wx, "Rx": 600 - wx, "Ly": 546 - wy, "Ry": 354 - wy, "xac_nhan": True}
        self.assertTrue(self.c.post("/api/place/save", json=body).get_json()["ok"])
        j = self.luu(nguon="thuoc")
        self.assertTrue(j["ok"], j)
        self.assertEqual(j["row"]["nguon_xe"], "thuoc")
        self.assertEqual(j["row"]["Lx"], str(round(400 - wx)))
        self.assertNotIn("khong_thuoc", j["row"]["ghi_chu"])


try:
    from py_mini_racer import MiniRacer
except ImportError:
    MiniRacer = None


@unittest.skipIf(MiniRacer is None, "khong co py_mini_racer – JS CHUA KIEM")
class TestJs(unittest.TestCase):
    def test_ve_bang_va_luu_gui_dung(self):
        c = MiniRacer()
        c.eval(r"""
          var window = globalThis, __e = {}, __post = [];
          function E() { return { value: "", innerHTML: "", textContent: "", open: false, disabled: false, dataset: {},
            addEventListener: function () {}, className: "" }; }
          var document = { getElementById: function (i) { return __e[i] || (__e[i] = E()); } };
          window.confirm = function () { return true; };
          var setInterval = function () { return 1; }, clearInterval = function () {};
          var fetch = function (u, o) { if (o && o.method === "POST") __post.push([u, JSON.parse(o.body)]);
            return Promise.resolve({ json: function () { return Promise.resolve({ ok: true, rows: [],
              row: { x_cam_mm: 1, y_cam_mm: 2, z_cam_mm: 3, yaw_cam_deg: 4, so_khung: 10 } }); } }); };
        """)
        with open(os.path.join(TV, "static", "dotag.js"), encoding="utf-8") as fh:
            c.eval(fh.read())
        c.eval("window.DoTag.veBang({ live: true, xe: { x_mm: 1, y_mm: 2, th_deg: 3, nguon_pose: 'POSE' }, tags: ["
               "{ id: 9, known: false, dist_m: 1.1, view_deg: 5, margin: 70, hamming: 0, sat_mep: true, x_cam_mm: 10,"
               " d_vuong_goc_mm: 40, nghi: true }] });")
        h = c.eval("__e['dt-bang'].innerHTML")
        self.assertIn("9 (lạ)", h)
        self.assertIn('class="xau"', h)
        c.eval("document.getElementById('dt-nguon').value = 'web'; document.getElementById('dt-n').value = '6'; window.DoTag.luu(9);")
        import json as _j
        self.assertEqual(_j.loads(c.eval("JSON.stringify(__post[0])")),
                         ["/api/dotag/save", {"diem": "", "nguon": "web", "tag_id": 9, "n": 6, "z_thuoc": "",
                                              "doc_tuong_thuoc": "", "ghi_chu": ""}])


if __name__ == "__main__":
    unittest.main()
