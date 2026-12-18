"""Thu thap du lieu goc tho (check_pose.py) khi extrinsic hien tai CHUA dung, va fit lai extrinsic tu do lieu do.

Tai sao can test nay: truoc ban sua, measure() chi giu goc tag khi "reject" not in o; khi extrinsic sai nhieu,
rms chieu lai > joint_max_rms_px -> toan bo tag bi gan reject="khong_khop" -> khong con du lieu de --fit (vong
lap chet, xem pasted-content). Sau ban sua, measure() giu goc tag theo tieu chi "uv" in o (dat truoc cac buoc
loc PHU THUOC extrinsic), nen van thu duoc du lieu ngay khi rms vuot nguong.
"""
import csv as csv_mod
import glob
import io
import math
import os
import shutil
import sys
import tempfile
import unittest

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import geometry as geo                                   # noqa: E402
from check_pose import OBS_FIELDS, measure, run_fit, run_check, parse_actual_input  # noqa: E402
from localize import Localizer                            # noqa: E402
from navconfig import load_config                          # noqa: E402
from cauhinh import CO_DINH                               # noqa: E402
from test_pipeline import HAVE_ARUCO, K, render             # noqa: E402


class FakeSource:
    """Nguon anh gia: tra lan luot cac anh da ve san, nhu ImageSource nhung khong doc file."""

    def __init__(self, imgs):
        self.imgs = list(imgs)

    def read(self):
        if not self.imgs:
            raise StopIteration
        return self.imgs.pop(0), "fake"


def no_remap(loc):
    """render() da tra anh GRAY DA khu meo; process_raw() binh thuong lai remap tiep (can map1/map2 tu npz
    thuc, khong co trong test synthetic nhu test_pipeline). Bo qua buoc remap, giu nguyen phan con lai."""
    loc.process_raw = lambda img, prior=None, lenient=False: loc.process_undistorted(img, prior, lenient)
    return loc


def wrong_cfg():
    """Cau hinh voi extrinsic SAI nhieu (lech pitch/yaw/z) de mo phong truong hop PLAN: do tay chua hieu chinh."""
    cfg = load_config(CO_DINH)
    e = cfg.extrinsic
    cfg.extrinsic = geo.Extrinsic(e.t[0], e.t[1], e.t[2] + 0.05, e.rpy_deg[0], e.rpy_deg[1] - 15.0, e.rpy_deg[2] + 10.0)
    return cfg


@unittest.skipUnless(HAVE_ARUCO, "can cv2.aruco de ve tag")
class TestCollectRawDespiteHighRms(unittest.TestCase):
    def test_raw_corners_kept_when_pose_rejected(self):
        true_cfg = load_config(CO_DINH)
        robot = (0.0, -0.5, 0.0)        # xe thay tuong +x (ID4/ID5), nhu test_pipeline
        img = render(true_cfg, robot)
        cfg2 = wrong_cfg()
        loc = no_remap(Localizer(cfg2, camera_matrix=K))
        res = loc.process_raw(img, lenient=True)
        self.assertIsNone(res["pose"])                      # extrinsic sai -> rms vuot nguong -> pose bi loai
        self.assertTrue(any("uv" in o for o in res["tags"]), "goc tag tho phai con ngay ca khi pose bi loai")
        results, corners = measure(loc, FakeSource([img]), n_frames=1, fps=5.0)
        self.assertEqual(results, [])                       # khong co pose nao duoc chap nhan
        self.assertTrue(corners, "measure() phai thu duoc goc tag tho de ghi *_obs.csv")
        for lst in corners.values():
            for o in lst:
                self.assertIn("uv", o)
                self.assertEqual(o["uv"].shape, (4, 2))


@unittest.skipUnless(HAVE_ARUCO, "can cv2.aruco de ve tag")
class TestFitRecoversExtrinsic(unittest.TestCase):
    def test_fit_all_recovers_true_extrinsic(self):
        true_cfg = load_config(CO_DINH)
        true_ext = true_cfg.extrinsic
        robots = [(0.0, 0.0, math.radians(90)), (0.0, 0.0, math.radians(150)),
                  (0.0, -0.4, math.radians(-90)), (0.0, -0.5, 0.0)]
        cfg2 = wrong_cfg()
        loc = no_remap(Localizer(cfg2, camera_matrix=K))
        obs_path = os.path.join(HERE, "_tmp_fit_obs.csv")
        import csv as csv_mod
        rows = []
        for i, robot in enumerate(robots, start=1):
            img = render(true_cfg, robot)
            _, corners = measure(loc, FakeSource([img]), n_frames=1, fps=5.0)
            for tag_id, lst in sorted(corners.items()):
                uv_med = np.median(np.array([o["uv"] for o in lst]), axis=0)
                rows.append({"diem": i, "x_that_m": robot[0], "y_that_m": robot[1],
                             "yaw_that_deg": round(math.degrees(robot[2]), 3), "tag_id": tag_id,
                             "so_khung": len(lst), "margin": 0, "hamming": 0, "view_deg": 0, "dist_m": 0,
                             "rms_px": 0,
                             **{f"{c}_{ax}": round(float(uv_med[k, j]), 3)
                                for k, c in enumerate(("tl", "tr", "br", "bl")) for j, ax in enumerate(("u", "v"))}})
        self.assertGreaterEqual(len(rows), 4, "can >= 4 quan sat de fit 6 tham so")
        with open(obs_path, "w", newline="", encoding="utf-8") as fh:
            wr = csv_mod.DictWriter(fh, fieldnames=OBS_FIELDS)
            wr.writeheader()
            wr.writerows(rows)
        try:
            class A:
                fit = [obs_path]
                fit_all = True
            rc = run_fit(A(), cfg2)
            self.assertEqual(rc, 0)
            self.assertAlmostEqual(cfg2.extrinsic.t[2], true_ext.t[2], delta=0.03)
            for i in range(3):
                self.assertAlmostEqual(cfg2.extrinsic.rpy_deg[i], true_ext.rpy_deg[i], delta=2.0)
        finally:
            os.remove(obs_path)


class TestParseActualInput(unittest.TestCase):
    """parse_actual_input: tach chuoi nhap toa do thuc tu ban phim."""

    def test_empty_uses_plan(self):
        x, y, yaw, skip = parse_actual_input("", -355, 970, math.radians(180))
        self.assertAlmostEqual(x, -0.355)
        self.assertAlmostEqual(y, 0.970)
        self.assertAlmostEqual(math.degrees(yaw), 180.0)
        self.assertFalse(skip)

    def test_two_values_mm(self):
        x, y, yaw, skip = parse_actual_input("-350_975", -355, 970, math.radians(180))
        self.assertAlmostEqual(x, -0.350)
        self.assertAlmostEqual(y, 0.975)
        self.assertAlmostEqual(math.degrees(yaw), 180.0)
        self.assertFalse(skip)

    def test_three_values_mm_deg(self):
        x, y, yaw, skip = parse_actual_input("-350 975 179", -355, 970, math.radians(180))
        self.assertAlmostEqual(x, -0.350)
        self.assertAlmostEqual(y, 0.975)
        self.assertAlmostEqual(math.degrees(yaw), 179.0)
        self.assertFalse(skip)

    def test_negative_values(self):
        x, y, yaw, skip = parse_actual_input("-120_-422", 0, 0, 0)
        self.assertAlmostEqual(x, -0.120)
        self.assertAlmostEqual(y, -0.422)
        self.assertFalse(skip)

    def test_comma_separator(self):
        x, y, yaw, skip = parse_actual_input("200,-575", 0, 0, 0)
        self.assertAlmostEqual(x, 0.200)
        self.assertAlmostEqual(y, -0.575)

    def test_space_separator(self):
        x, y, yaw, skip = parse_actual_input("200 -575 0", 0, 0, 0)
        self.assertAlmostEqual(x, 0.200)
        self.assertAlmostEqual(y, -0.575)
        self.assertAlmostEqual(math.degrees(yaw), 0.0)

    def test_skip_s(self):
        _, _, _, skip = parse_actual_input("s", 0, 0, 0)
        self.assertTrue(skip)

    def test_skip_bo(self):
        _, _, _, skip = parse_actual_input("bo", 0, 0, 0)
        self.assertTrue(skip)

    def test_skip_case_insensitive(self):
        _, _, _, skip = parse_actual_input("S", 0, 0, 0)
        self.assertTrue(skip)

    def test_garbage_raises(self):
        with self.assertRaises(ValueError):
            parse_actual_input("abc", 0, 0, 0)

    def test_one_value_raises(self):
        with self.assertRaises(ValueError):
            parse_actual_input("123", 0, 0, 0)

    def test_four_values_raises(self):
        with self.assertRaises(ValueError):
            parse_actual_input("1_2_3_4", 0, 0, 0)

    def test_eof_whitespace(self):
        x, y, yaw, skip = parse_actual_input("  ", -355, 970, math.radians(180))
        self.assertAlmostEqual(x, -0.355)
        self.assertFalse(skip)


OLD_OBS_FIELDS = ["diem", "x_that_m", "y_that_m", "yaw_that_deg", "tag_id", "so_khung",
                  "margin", "hamming", "view_deg", "dist_m", "rms_px"] + \
                 [f"{c}_{a}" for c in ("tl", "tr", "br", "bl") for a in ("u", "v")]


@unittest.skipUnless(HAVE_ARUCO, "can cv2.aruco de ve tag")
class TestFitBackwardCompat(unittest.TestCase):
    """--fit phai doc duoc file obs CU khong co cot x_kh_m/y_kh_m/yaw_kh_deg."""

    def test_old_format_obs(self):
        true_cfg = load_config(CO_DINH)
        true_ext = true_cfg.extrinsic
        robots = [(0.0, 0.0, math.radians(90)), (0.0, 0.0, math.radians(150)),
                  (0.0, -0.4, math.radians(-90)), (0.0, -0.5, 0.0)]
        cfg2 = wrong_cfg()
        loc = no_remap(Localizer(cfg2, camera_matrix=K))
        obs_path = os.path.join(HERE, "_tmp_old_obs.csv")
        import csv as csv_mod
        rows = []
        for i, robot in enumerate(robots, start=1):
            img = render(true_cfg, robot)
            _, corners = measure(loc, FakeSource([img]), n_frames=1, fps=5.0)
            for tag_id, lst in sorted(corners.items()):
                uv_med = np.median(np.array([o["uv"] for o in lst]), axis=0)
                rows.append({"diem": i, "x_that_m": robot[0], "y_that_m": robot[1],
                             "yaw_that_deg": round(math.degrees(robot[2]), 3), "tag_id": tag_id,
                             "so_khung": len(lst), "margin": 0, "hamming": 0, "view_deg": 0, "dist_m": 0,
                             "rms_px": 0,
                             **{f"{c}_{ax}": round(float(uv_med[k, j]), 3)
                                for k, c in enumerate(("tl", "tr", "br", "bl")) for j, ax in enumerate(("u", "v"))}})
        with open(obs_path, "w", newline="", encoding="utf-8") as fh:
            wr = csv_mod.DictWriter(fh, fieldnames=OLD_OBS_FIELDS)
            wr.writeheader()
            wr.writerows(rows)
        try:
            class A:
                fit = [obs_path]
                fit_all = True
            rc = run_fit(A(), cfg2)
            self.assertEqual(rc, 0)
        finally:
            os.remove(obs_path)


@unittest.skipUnless(HAVE_ARUCO, "can cv2.aruco de ve tag")
class TestObsCsvWritesActualCoords(unittest.TestCase):
    """obs_rows phai ghi toa do THUC (x_that_m) va toa do KE HOACH (x_kh_m)."""

    def test_obs_has_plan_columns(self):
        self.assertIn("x_kh_m", OBS_FIELDS)
        self.assertIn("y_kh_m", OBS_FIELDS)
        self.assertIn("yaw_kh_deg", OBS_FIELDS)
        idx_that = OBS_FIELDS.index("x_that_m")
        idx_kh = OBS_FIELDS.index("x_kh_m")
        self.assertLess(idx_that, idx_kh)


def _save_synth_image(cfg, robot, path):
    """Luu 1 anh tong hop co tag vao path (PNG grayscale)."""
    import cv2
    img = render(cfg, robot)
    cv2.imwrite(path, img)


@unittest.skipUnless(HAVE_ARUCO, "can cv2.aruco de ve tag")
class TestRunCheckIntegration(unittest.TestCase):
    """Chay run_check end-to-end, kiem tra file obs.csv."""

    def setUp(self):
        self.cfg = load_config(CO_DINH)
        self.tmpdir = tempfile.mkdtemp(prefix="test_runcheck_")
        self.img_dir = os.path.join(self.tmpdir, "imgs")
        os.makedirs(self.img_dir)
        self.robot = (0.0, -0.5, 0.0)
        _save_synth_image(self.cfg, self.robot, os.path.join(self.img_dir, "frame_001.png"))
        import check_pose as cp_mod
        self._orig_data_root = cp_mod.DATA_ROOT
        cp_mod.DATA_ROOT = os.path.join(self.tmpdir, "data")
        self._orig_camlive = cp_mod.CamliveSource
        synth_img = render(self.cfg, self.robot)
        class FakeCamlive:
            def __init__(self, url, size):
                self._img = synth_img
                self._used = False
            def check(self):
                pass
            def read(self):
                if self._used:
                    raise StopIteration
                self._used = True
                return self._img.copy(), "fake"
        cp_mod.CamliveSource = FakeCamlive

    def tearDown(self):
        import check_pose as cp_mod
        cp_mod.DATA_ROOT = self._orig_data_root
        cp_mod.CamliveSource = self._orig_camlive
        sys.stdin = sys.__stdin__
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def _make_args(self, points_str, stdin_text=None, fake_tty=False, use_images=False):
        class A:
            config = None
            points = points_str
            frames = 1
            fps = 5.0
            images = self.img_dir if use_images else None
            fit = None
            fit_all = False
        if stdin_text is not None:
            sio = io.StringIO(stdin_text)
            if fake_tty:
                sio.isatty = lambda: True
            sys.stdin = sio
        return A()

    def _find_obs(self):
        return glob.glob(os.path.join(self.tmpdir, "data", "*", "*_obs.csv"))

    def _read_obs(self, path):
        with open(path, encoding="utf-8") as fh:
            return list(csv_mod.DictReader(fh))

    def test_images_enter_uses_plan(self):
        """--images + --points: khong hoi stdin, dung toa do ke hoach."""
        a = self._make_args("0,-0.5,0", use_images=True)
        rc = run_check(a, self.cfg)
        obs = self._find_obs()
        self.assertEqual(len(obs), 1)
        rows = self._read_obs(obs[0])
        self.assertGreater(len(rows), 0)
        self.assertAlmostEqual(float(rows[0]["x_that_m"]), 0.0, places=3)
        self.assertAlmostEqual(float(rows[0]["y_that_m"]), -0.5, places=3)
        self.assertAlmostEqual(float(rows[0]["x_kh_m"]), 0.0, places=3)
        self.assertAlmostEqual(float(rows[0]["y_kh_m"]), -0.5, places=3)

    def test_tty_enter_empty_uses_plan(self):
        """stdin = Enter rong -> dung toa do ke hoach."""
        a = self._make_args("0,-0.5,0", stdin_text="\n", fake_tty=True)
        rc = run_check(a, self.cfg)
        sys.stdin = sys.__stdin__
        obs = self._find_obs()
        self.assertEqual(len(obs), 1)
        rows = self._read_obs(obs[0])
        self.assertGreater(len(rows), 0)
        self.assertAlmostEqual(float(rows[0]["x_that_m"]), 0.0, places=3)
        self.assertAlmostEqual(float(rows[0]["y_that_m"]), -0.5, places=3)

    def test_tty_xy_actual(self):
        """stdin = "5_-505" -> x_that_m = 0.005, y_that_m = -0.505."""
        a = self._make_args("0,-0.5,0", stdin_text="5_-505\n", fake_tty=True)
        rc = run_check(a, self.cfg)
        sys.stdin = sys.__stdin__
        obs = self._find_obs()
        self.assertEqual(len(obs), 1)
        rows = self._read_obs(obs[0])
        self.assertGreater(len(rows), 0)
        self.assertAlmostEqual(float(rows[0]["x_that_m"]), 0.005, places=3)
        self.assertAlmostEqual(float(rows[0]["y_that_m"]), -0.505, places=3)
        self.assertAlmostEqual(float(rows[0]["x_kh_m"]), 0.0, places=3)
        self.assertAlmostEqual(float(rows[0]["y_kh_m"]), -0.5, places=3)

    def test_tty_xy_comma(self):
        """stdin dung dau phay: "5,-505" """
        a = self._make_args("0,-0.5,0", stdin_text="5,-505\n", fake_tty=True)
        rc = run_check(a, self.cfg)
        sys.stdin = sys.__stdin__
        obs = self._find_obs()
        rows = self._read_obs(obs[0])
        self.assertAlmostEqual(float(rows[0]["x_that_m"]), 0.005, places=3)
        self.assertAlmostEqual(float(rows[0]["y_that_m"]), -0.505, places=3)

    def test_tty_xy_space(self):
        """stdin dung dau cach: "5 -505" """
        a = self._make_args("0,-0.5,0", stdin_text="5 -505\n", fake_tty=True)
        rc = run_check(a, self.cfg)
        sys.stdin = sys.__stdin__
        obs = self._find_obs()
        rows = self._read_obs(obs[0])
        self.assertAlmostEqual(float(rows[0]["x_that_m"]), 0.005, places=3)

    def test_tty_xyz_actual(self):
        """stdin = "5_-505_1" -> ghi de ca yaw."""
        a = self._make_args("0,-0.5,0", stdin_text="5_-505_1\n", fake_tty=True)
        rc = run_check(a, self.cfg)
        sys.stdin = sys.__stdin__
        obs = self._find_obs()
        rows = self._read_obs(obs[0])
        self.assertAlmostEqual(float(rows[0]["x_that_m"]), 0.005, places=3)
        self.assertAlmostEqual(float(rows[0]["yaw_that_deg"]), 1.0, places=1)
        self.assertAlmostEqual(float(rows[0]["yaw_kh_deg"]), 0.0, places=1)

    def test_tty_skip(self):
        """stdin = "s" -> bo qua, khong ghi obs."""
        a = self._make_args("0,-0.5,0", stdin_text="s\n", fake_tty=True)
        rc = run_check(a, self.cfg)
        sys.stdin = sys.__stdin__
        obs = self._find_obs()
        self.assertEqual(len(obs), 0)

    def test_eof_uses_plan(self):
        """stdin = EOF (pipe het) -> dung ke hoach."""
        a = self._make_args("0,-0.5,0", stdin_text="")
        rc = run_check(a, self.cfg)
        sys.stdin = sys.__stdin__
        obs = self._find_obs()
        self.assertEqual(len(obs), 1)
        rows = self._read_obs(obs[0])
        self.assertAlmostEqual(float(rows[0]["x_that_m"]), 0.0, places=3)

    def test_no_points_manual(self):
        """Khong co --points, nhap tung diem: plan_row rong, khong co cot kh."""
        a = self._make_args(None, stdin_text="0 -0.5 0\n\n")
        rc = run_check(a, self.cfg)
        sys.stdin = sys.__stdin__
        obs = self._find_obs()
        self.assertEqual(len(obs), 1)
        rows = self._read_obs(obs[0])
        self.assertGreater(len(rows), 0)
        self.assertEqual(rows[0].get("x_kh_m", ""), "")


if __name__ == "__main__":
    unittest.main()
