"""Test hình học plan_calib_poses.py, FOV, sinh HTML, và gộp nhiều file --fit."""
import csv
import json
import math
import os
import re
import sys
import tempfile
import shutil
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import plan_calib_poses as pcp  # noqa: E402
import tuong_phong  # noqa: E402
from plan_calib_poses import (load_tags_and_extrinsic, load_yaml, load_camera_intrinsics,  # noqa: E402
                               plan_pose, check_bounds, compute_tag_visibility,
                               compute_all_visibility, generate_html, MARGIN_MM, DEFAULT_CONFIG)
from check_pose import _expand_fit_paths, OBS_FIELDS  # noqa: E402

sys.path.insert(0, HERE)
from cauhinh import CO_DINH as CONFIG  # noqa: E402  (bản cố định, xem cauhinh.py)


def _maps_tam(tc):
    """Thư mục bản đồ tạm (= tường + vùng chạy mặc định): test không phụ thuộc bản đồ đang dùng trên máy."""
    d = tempfile.mkdtemp()
    tc.addCleanup(shutil.rmtree, d)
    tc.addCleanup(setattr, tuong_phong, "THU_MUC", tuong_phong.THU_MUC)
    tuong_phong.THU_MUC = d
    return d


class TestPlanGeometry(unittest.TestCase):
    """Xe chính diện tag phải nằm TRONG phòng, không rơi vào tường."""

    def setUp(self):
        _maps_tam(self)
        self.tags, self.cam_x = load_tags_and_extrinsic(CONFIG)
        self.by_id = {t["id"]: t for t in self.tags}

    def _pose(self, tag_id, dist=1.0):
        return plan_pose(self.by_id[tag_id], dist, self.cam_x)

    def test_tag6_inside_room(self):
        x, y, yaw = self._pose(6)
        self.assertGreater(y, -1000)
        self.assertLess(y, 1200)
        self.assertAlmostEqual(math.degrees(yaw), 90.0, places=1)

    def test_tag4_inside_room(self):
        x, y, yaw = self._pose(4)
        self.assertGreater(x, -1510)
        self.assertLess(x, 1355)
        self.assertAlmostEqual(math.degrees(yaw), 0.0, places=1)

    def test_tag1_faces_wall(self):
        x, y, yaw = self._pose(1)
        self.assertGreater(x, -1510)
        self.assertAlmostEqual(math.degrees(yaw), 180.0, places=1)

    def test_tag3_faces_neg_y_wall(self):
        x, y, yaw = self._pose(3)
        self.assertGreater(y, -1000)
        self.assertAlmostEqual(math.degrees(yaw), -90.0, places=1)

    def test_all_6_inside_room(self):
        for t in self.tags:
            x, y, _ = plan_pose(t, 1.0, self.cam_x)
            warns = check_bounds(x, y)
            self.assertFalse(any("NGOAI" in w for w in warns),
                             f"Tag {t['id']} tai ({x:.0f}, {y:.0f}) ngoai bien: {warns}")

    def test_all_6_clear_of_margin(self):
        for t in self.tags:
            x, y, _ = plan_pose(t, 1.0, self.cam_x)
            warns = check_bounds(x, y, tuong_phong.TUONG_MAC_DINH)
            self.assertFalse(any("SAT" in w for w in warns), f"Tag {t['id']} tai ({x:.0f}, {y:.0f}): {warns}")


class TestTuong(unittest.TestCase):
    """B7 (pi_map 1.8.5): "SAT TUONG" theo tường của bản đồ đang dùng, không theo vùng chạy."""

    def setUp(self):
        self.dir = _maps_tam(self)

    def test_tag1_khong_bao_sat_tuong(self):
        self.assertEqual(check_bounds(-379, 1010), [])              # trước đây: SAT TUONG y (le 190 mm)

    def test_sat_tuong_that_van_bao(self):
        self.assertEqual(check_bounds(0, 1700), ["NGOAI BIEN y", "SAT TUONG y (le 105 mm < 200)"])
        self.assertEqual(check_bounds(1200, 0), ["SAT TUONG x (le 155 mm < 200)"])

    def test_doc_dung_tuong_cua_ban_do_dang_dung(self):
        t = {"x_min_mm": -1600, "x_max_mm": 1400, "y_min_mm": -1700, "y_max_mm": 1100}
        with open(os.path.join(self.dir, "phong.json"), "w", encoding="utf-8") as fh:
            json.dump({"tuong": t}, fh)
        self.assertEqual(check_bounds(-379, 1010), [])              # chưa đặt làm bản đang dùng
        tuong_phong.dat_dang_dung("phong.json", self.dir)
        self.assertEqual(check_bounds(-379, 1010), ["SAT TUONG y (le 90 mm < 200)"])

    def test_tagview_lap_lai_ke_hoach_khi_tuong_doi(self):
        sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tagview"))
        import calib_session
        import plan_calib_poses as pcp
        K = {"fx": 600.0, "fy": 600.0, "cx": 320.0, "cy": 240.0, "w": 640, "h": 480}
        plan = pcp.plan_data([], [], {}, K, 1.0, [], [])
        self.assertEqual(plan["room"], {"x_min": -1522, "x_max": 1355, "y_min": -1577, "y_max": 1805})
        self.assertFalse(calib_session.plan_cu(plan))
        t = {"x_min_mm": -1600, "x_max_mm": 1400, "y_min_mm": -1700, "y_max_mm": 1900}
        with open(os.path.join(self.dir, "phong.json"), "w", encoding="utf-8") as fh:
            json.dump({"tuong": t}, fh)
        tuong_phong.dat_dang_dung("phong.json", self.dir)
        self.assertTrue(calib_session.plan_cu(plan))
        self.assertEqual(pcp.plan_data([], [], {}, K, 1.0, [], [])["room"]["y_max"], 1900)


CHU_L = [[240, -2250], [1240, -2250], [1240, 1250], [-10, 1250], [-10, 1750], [-1510, 1750], [-1510, -1000],
         [-510, -1000], [-510, -1550], [240, -1550]]


class TestBangTagThat(unittest.TestCase):
    """apriltag.yaml THẬT đang dùng (dòng khai bằng yaw_deg) + vùng chạy không phải hình chữ nhật."""
    K = {"fx": 745.0, "fy": 745.0, "cx": 320.0, "cy": 244.0, "w": 640, "h": 480}

    def setUp(self):
        self.dir = _maps_tam(self)
        self.tags, self.cam_x = load_tags_and_extrinsic(DEFAULT_CONFIG)

    def _dat_chu_l(self):
        with open(os.path.join(self.dir, "l.json"), "w", encoding="utf-8") as fh:
            json.dump({"khung_chay": CHU_L,
                       "tuong": [[-1522, -2312], [1355, -2312], [1355, 1805], [-1522, 1805]]}, fh)
        tuong_phong.dat_dang_dung("l.json", self.dir)

    def test_du_11_diem(self):
        self._dat_chu_l()
        points = pcp.make_points(self.tags, 1.0, self.cam_x)
        self.assertEqual([p["id"] for p in points], [1, 2, 3, 4, 5, 7, 8, 9, 10, 11, 12])
        ext = load_yaml(DEFAULT_CONFIG)["camera_extrinsic"]
        vis = compute_all_visibility(points, self.tags, ext, self.K)
        d = pcp.plan_data(points, self.tags, ext, self.K, 1.0, vis, [])
        self.assertEqual((len(d["points"]), len(d["visibility"]), len(d["tags"])), (11, 11, 11))
        json.dumps(d)

    def test_huong_giong_navconfig(self):
        import navconfig
        for path in (DEFAULT_CONFIG, CONFIG):                       # yaw_deg và xt / yt / zt
            that = navconfig.load_config(path).tags
            tags, _ = load_tags_and_extrinsic(path)
            self.assertEqual({t["id"] for t in tags}, set(that))
            for t in tags:
                yaw = that[t["id"]].yaw
                self.assertAlmostEqual(float(t["normal"][0]), math.cos(yaw), places=6)
                self.assertAlmostEqual(float(t["normal"][1]), math.sin(yaw), places=6)

    def test_vung_chay_theo_ban_do_dang_dung(self):
        self.assertEqual(check_bounds(500, -2000)[0], "NGOAI BIEN y")   # vùng chạy mặc định: y từ −1000
        plan = pcp.plan_data([], [], {}, self.K, 1.0, [], [])
        self.assertEqual(plan["run_area"], {"x_min": -1510, "x_max": 1355, "y_min": -1000, "y_max": 1200})
        self._dat_chu_l()
        self.assertEqual(check_bounds(500, -2000), [])
        self.assertEqual(check_bounds(-1000, -1500), ["NGOAI VUNG CHAY"])   # trong khung bao, ở phần khoét
        self.assertIn("NGOAI BIEN x", check_bounds(1300, 0))
        sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tagview"))
        import calib_session
        self.assertTrue(calib_session.plan_cu(plan))
        moi = pcp.plan_data([], [], {}, self.K, 1.0, [], [])
        self.assertEqual(moi["run_area"], {"x_min": -1510, "x_max": 1240, "y_min": -2250, "y_max": 1750})
        self.assertFalse(calib_session.plan_cu(moi))

    def test_thieu_truong_bao_ro_tag(self):
        p = os.path.join(self.dir, "hong.yaml")
        with open(p, "w", encoding="utf-8") as fh:
            fh.write("tags:\n  - {id: 4, x_mm: 1, y_mm: 2, z_mm: 3}\ncamera_extrinsic: {x_m: 0.1}\n")
        with self.assertRaisesRegex(ValueError, "tag 4 thiếu trường zt"):
            load_tags_and_extrinsic(p)


class TestApiPlan(unittest.TestCase):
    def setUp(self):
        _maps_tam(self)
        sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tagview"))
        import app as tv
        self.tv, S = tv, tv.S
        cu = {k: getattr(S, k) for k in ("cfg", "plan_K", "plan", "plan_loi", "watch")}
        self.addCleanup(lambda: [setattr(S, k, v) for k, v in cu.items()])
        self.addCleanup(setattr, tv.calib_session, "build_plan", tv.calib_session.build_plan)
        S.cfg, S.plan_K, S.plan, S.plan_loi, S.watch = object(), object(), None, None, None
        self.c = tv.app.test_client()

    def _lap(self, kq):
        def gia(cfg, K):
            if isinstance(kq, Exception):
                raise kq
            return kq
        self.tv.calib_session.build_plan = gia

    def test_loi_co_ly_do_roi_tu_lap_lai(self):
        self._lap(ValueError("tag 4 thiếu trường zt trong bảng tag"))
        r = self.c.get("/api/calib/plan")
        self.assertEqual((r.get_json()["ok"], r.get_json()["error"]), (False, "tag 4 thiếu trường zt trong bảng tag"))
        self._lap(KeyError("camera_extrinsic"))
        self.assertEqual(self.c.get("/api/calib/plan").get_json()["error"], "cấu hình thiếu trường camera_extrinsic")
        self._lap({"points": []})
        r = self.c.get("/api/calib/plan")
        self.assertEqual((r.status_code, r.get_json()), (200, {"points": []}))

    def test_co_ke_hoach_cu_thi_giu_va_bao(self):
        self.tv.S.plan = {"points": [], "walls": []}
        self._lap(ValueError("hỏng"))
        r = self.c.get("/api/calib/plan")
        self.assertEqual((r.status_code, r.get_json()["points"], r.get_json()["loi_lap_lai"]), (200, [], "hỏng"))


class TestExpandFitPaths(unittest.TestCase):
    def test_single(self):
        self.assertEqual(_expand_fit_paths(["a.csv"]), ["a.csv"])

    def test_comma(self):
        self.assertEqual(_expand_fit_paths(["a.csv,b.csv"]), ["a.csv", "b.csv"])

    def test_repeated(self):
        self.assertEqual(_expand_fit_paths(["a.csv", "b.csv"]), ["a.csv", "b.csv"])

    def test_mixed(self):
        self.assertEqual(_expand_fit_paths(["a.csv,b.csv", "c.csv"]), ["a.csv", "b.csv", "c.csv"])


class TestMultiFileFit(unittest.TestCase):
    """Gộp 2 file obs: số tư thế = tổng, diem không bị đè."""

    def test_merge_diem_no_overlap(self):
        rows_a = [{"diem": 1, "x_that_m": 0, "y_that_m": 0, "yaw_that_deg": 0, "tag_id": 4,
                    "so_khung": 10, "margin": 0, "hamming": 0, "view_deg": 0, "dist_m": 1,
                    "rms_px": 1, "tl_u": 100, "tl_v": 100, "tr_u": 200, "tr_v": 100,
                    "br_u": 200, "br_v": 200, "bl_u": 100, "bl_v": 200}]
        rows_b = [{"diem": 1, "x_that_m": 0.5, "y_that_m": 0.5, "yaw_that_deg": 90, "tag_id": 6,
                    "so_khung": 10, "margin": 0, "hamming": 0, "view_deg": 0, "dist_m": 1,
                    "rms_px": 1, "tl_u": 110, "tl_v": 110, "tr_u": 210, "tr_v": 110,
                    "br_u": 210, "br_v": 210, "bl_u": 110, "bl_v": 210}]
        fa = tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False, newline="")
        fb = tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False, newline="")
        try:
            for f, rows in [(fa, rows_a), (fb, rows_b)]:
                w = csv.DictWriter(f, fieldnames=OBS_FIELDS)
                w.writeheader()
                w.writerows(rows)
                f.close()
            paths = _expand_fit_paths([fa.name, fb.name])
            self.assertEqual(len(paths), 2)
            all_diem = set()
            diem_offset = 0
            for fp in paths:
                local_max = 0
                with open(fp, encoding="utf-8") as fh:
                    for r in csv.DictReader(fh):
                        d = int(r["diem"]) + diem_offset
                        all_diem.add(d)
                        local_max = max(local_max, int(r["diem"]))
                diem_offset += local_max
            self.assertEqual(len(all_diem), 2, "2 file voi diem=1 moi file phai thanh 2 diem rieng biet")
        finally:
            os.unlink(fa.name)
            os.unlink(fb.name)


class TestVisibility(unittest.TestCase):
    """Tag mục tiêu phải nằm trong khung hình ở cả 2 pitch."""

    def setUp(self):
        self.tags, self.cam_x = load_tags_and_extrinsic(CONFIG)
        self.by_id = {t["id"]: t for t in self.tags}
        self.K = load_camera_intrinsics(CONFIG)
        cfg_raw = load_yaml(CONFIG)
        self.cam_ext = cfg_raw["camera_extrinsic"]

    def test_all_targets_visible_pitch_hand(self):
        for t in self.tags:
            x, y, yaw = plan_pose(t, 1.0, self.cam_x)
            v = compute_tag_visibility(x, y, yaw, t, self.cam_ext, self.K, self.cam_ext["pitch_deg"])
            self.assertTrue(v["visible"], f"Tag {t['id']} khong thay o pitch do tay: {v['reason']}")
            self.assertGreater(v["margin_px"], 0)

    def test_all_targets_visible_pitch_fit(self):
        for t in self.tags:
            x, y, yaw = plan_pose(t, 1.0, self.cam_x)
            v = compute_tag_visibility(x, y, yaw, t, self.cam_ext, self.K, -4.24)
            self.assertTrue(v["visible"], f"Tag {t['id']} khong thay o pitch fit cu: {v['reason']}")

    def test_fov_uses_real_intrinsics(self):
        self.assertGreater(self.K["fx"], 700, "fx qua nho, co the khong phai ma tran that")
        self.assertGreater(self.K["fy"], 700)
        self.assertEqual(self.K["w"], 640)
        self.assertEqual(self.K["h"], 480)


class TestGenerateHtml(unittest.TestCase):
    """HTML sinh ra phải chứa đủ 6 điểm, dữ liệu khớp bảng text."""

    def setUp(self):
        self.tags, self.cam_x = load_tags_and_extrinsic(CONFIG)
        self.K = load_camera_intrinsics(CONFIG)
        cfg_raw = load_yaml(CONFIG)
        self.cam_ext = cfg_raw["camera_extrinsic"]

    def test_html_contains_all_points(self):
        points = []
        for t in sorted(self.tags, key=lambda t: t["id"]):
            x, y, yaw = plan_pose(t, 1.0, self.cam_x)
            import numpy as np
            cam_floor = np.array([t["x_mm"], t["y_mm"]], dtype=float) + 1000 * t["normal"]
            points.append({
                "id": t["id"], "x_mm": x, "y_mm": y, "yaw_rad": yaw,
                "cam_x_mm": float(cam_floor[0]), "cam_y_mm": float(cam_floor[1]),
                "direction": "test", "valid": True, "warns": [],
            })
        vis = compute_all_visibility(points, self.tags, self.cam_ext, self.K)
        html = generate_html(points, self.tags, self.cam_ext, self.K, 1.0, vis, [])
        self.assertIn("<!DOCTYPE html>", html)
        m = re.search(r'const D = (.+?);', html, re.DOTALL)
        self.assertIsNotNone(m, "JSON data phai co trong HTML")
        d = json.loads(m.group(1))
        self.assertEqual(len(d["points"]), 6)
        self.assertEqual(len(d["visibility"]), 6)
        tag_ids = {p["tag_id"] for p in d["points"]}
        self.assertEqual(tag_ids, {1, 2, 3, 4, 5, 6})
        self.assertIn("fx", d["K"])
        self.assertGreater(d["K"]["fx"], 700)

    def test_html_data_matches_text_table(self):
        points = []
        for t in sorted(self.tags, key=lambda t: t["id"]):
            x, y, yaw = plan_pose(t, 1.0, self.cam_x)
            import numpy as np
            cam_floor = np.array([t["x_mm"], t["y_mm"]], dtype=float) + 1000 * t["normal"]
            points.append({
                "id": t["id"], "x_mm": x, "y_mm": y, "yaw_rad": yaw,
                "cam_x_mm": float(cam_floor[0]), "cam_y_mm": float(cam_floor[1]),
                "direction": "test", "valid": True, "warns": [],
            })
        vis = compute_all_visibility(points, self.tags, self.cam_ext, self.K)
        html = generate_html(points, self.tags, self.cam_ext, self.K, 1.0, vis, [])
        m = re.search(r'const D = (.+?);', html, re.DOTALL)
        d = json.loads(m.group(1))
        for i, pt in enumerate(d["points"]):
            tag = next(t for t in self.tags if t["id"] == pt["tag_id"])
            x, y, yaw = plan_pose(tag, 1.0, self.cam_x)
            self.assertAlmostEqual(pt["x_mm"], x, places=0)
            self.assertAlmostEqual(pt["y_mm"], y, places=0)
            self.assertAlmostEqual(pt["yaw_deg"], math.degrees(yaw), places=1)


if __name__ == "__main__":
    unittest.main()
