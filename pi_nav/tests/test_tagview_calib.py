"""Test tagview 2026-11-18 (2): luật tiêu chuẩn theo vùng tag + chặn gợi ý tăng exposure; phiên hiệu chuẩn 6 điểm
(thứ tự điểm, cột diem, bỏ qua, file giống CLI); fit trên web ra cùng số với CLI."""
import contextlib
import csv
import glob
import io
import math
import os
import re
import shutil
import sys
import tempfile
import unittest

PI_NAV = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PI_NAV)
sys.path.insert(0, os.path.join(PI_NAV, "tagview"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import calib_session as cs                                 # noqa: E402
import check_pose                                          # noqa: E402
import imgstd                                              # noqa: E402
from navconfig import load_config                          # noqa: E402
from cauhinh import CO_DINH                               # noqa: E402

try:
    from test_pipeline import HAVE_ARUCO, K, render
except Exception:                                          # noqa: BLE001
    HAVE_ARUCO = False


# ------------------------------------------------------------------------------------- A. tiêu chuẩn
class TestStandardsByTagRegion(unittest.TestCase):
    """Luật 2026-11-18 lần 3: có tag -> ĐẠT khi margin >= 50, tương phản >= 100, cháy vùng tag < 5 %
    (+ độ phân giải, focus/zoom); tối đen / độ sáng TB / p99 chỉ tham khảo. Không tag -> toàn khung."""
    DARK_ROOM = {"sat": 0.0, "dark": 0.48, "mean": 21.0, "p99": 142.0}       # phòng tối, tag rõ
    GOOD_TAG = {"sat": 0.0, "margin": 71.9, "n": 1}

    def st(self, stats, tag_ex, contrast=203.0):
        rows, passed = imgstd.evaluate(stats, contrast, (640, 480), (imgstd.OK, ""), tag_ex)
        return {r["key"]: r for r in rows}, passed

    def test_clear_tag_in_dark_room_passes(self):
        """Ca người dùng báo: margin 71.9, tương phản 203, cháy 0 % trong phòng tối -> ĐẠT, gợi ý DAT CHUAN."""
        rows, passed = self.st(self.DARK_ROOM, self.GOOD_TAG)
        self.assertTrue(passed)
        self.assertFalse(rows["dark"]["counts"])
        self.assertIn("toàn khung", rows["dark"]["name"])
        self.assertFalse(rows["mean"]["counts"])
        self.assertFalse(rows["p99"]["counts"])
        self.assertTrue(all(rows[k]["counts"] for k in ("margin", "contrast", "sat", "res", "focus_zoom")))
        self.assertEqual(imgstd.suggest(self.DARK_ROOM, 203.0, list(rows.values()), self.GOOD_TAG), [imgstd.TXT_OK])
        self.assertEqual(imgstd.suggest(self.DARK_ROOM, 203.0, None, self.GOOD_TAG), [imgstd.TXT_OK])

    def test_tag_criteria(self):
        for tex, c, key in ((dict(self.GOOD_TAG, margin=49.9), 203.0, "margin"),
                            (self.GOOD_TAG, 99.0, "contrast"),
                            (dict(self.GOOD_TAG, sat=0.05), 203.0, "sat")):
            rows, passed = self.st(self.DARK_ROOM, tex, c)
            self.assertFalse(passed, key)
            self.assertEqual(rows[key]["status"], "bad", key)
        rows, passed = self.st(self.DARK_ROOM, dict(self.GOOD_TAG, margin=50.0), 100.0)
        self.assertTrue(passed)
        rows, passed = self.st({**self.DARK_ROOM, "p99": 255.0, "mean": 250.0}, self.GOOD_TAG)
        self.assertTrue(passed)                                  # p99 / TB chỉ tham khảo khi có tag
        rows, _ = imgstd.evaluate(self.DARK_ROOM, 203.0, (640, 360), (imgstd.OK, ""), self.GOOD_TAG)
        self.assertFalse(all(r["status"] == "ok" for r in rows if r["counts"]))   # độ phân giải vẫn tính

    def test_without_tag_judged_on_frame(self):
        rows, passed = self.st(self.DARK_ROOM, None, None)
        self.assertEqual(rows["dark"]["status"], "bad")
        self.assertTrue(rows["dark"]["counts"])
        self.assertFalse(passed)
        self.assertIn("chưa có tag - chấm theo toàn khung", rows["dark"]["current"])
        self.assertFalse(rows["margin"]["counts"])
        self.assertFalse(rows["mean"]["counts"])
        rows, passed = self.st({"sat": 0.01, "dark": 0.01, "mean": 60.0, "p99": 200.0}, None, None)
        self.assertTrue(passed)
        rows, passed = self.st({"sat": 0.01, "dark": 0.01, "mean": 60.0, "p99": 250.0}, None, None)
        self.assertFalse(passed)

    def test_tag_exposure_worst(self):
        d = {"tags": [{"known": True, "margin": 80.0, "region": {"sat": 0.01, "dark": 0.2}},
                      {"known": True, "margin": 55.0, "region": {"sat": 0.07, "dark": 0.0}},
                      {"known": False, "margin": 5.0, "region": {"sat": 0.9, "dark": 0.0}},   # ID lạ: bỏ
                      {"known": True, "margin": 60.0, "region": None}]}
        self.assertEqual(imgstd.tag_exposure(d), {"sat": 0.07, "margin": 55.0, "n": 3})
        self.assertIsNone(imgstd.tag_exposure({"tags": []}))
        self.assertIsNone(imgstd.tag_exposure({"tags": [{"known": False, "margin": 5.0, "region": None}]}))

    def test_dark_rule_removed_when_tag_passes(self):
        out = imgstd.suggest({"sat": 0.0, "dark": 0.6, "mean": 15.0, "p99": 120.0}, 150.0, None, self.GOOD_TAG)
        self.assertEqual(out, [imgstd.TXT_OK])
        # tag CHƯA đạt (margin thấp) + nền tối, ảnh không bão hoà -> vẫn được gợi ý tăng exposure
        out = imgstd.suggest({"sat": 0.0, "dark": 0.6, "mean": 15.0, "p99": 120.0}, 150.0, None,
                             dict(self.GOOD_TAG, margin=35.0))
        self.assertIn("toi den > 5% va chay < 2% -> tang exposure", out)

    def test_guard_never_increase_exposure_when_saturating(self):
        weak_tag = {"sat": 0.0, "margin": 35.0, "n": 1}
        base = {"sat": 0.01, "dark": 0.10, "mean": 140.0}
        self.assertIn("toi den > 5% va chay < 2% -> tang exposure", imgstd.suggest({**base, "p99": 244}, 150.0))
        for stats, tex in [({**base, "p99": 245}, None), ({**base, "p99": 252}, weak_tag),
                           ({**base, "sat": 0.05, "p99": 200}, weak_tag), ({**base, "sat": 0.01, "p99": 245}, weak_tag)]:
            out = imgstd.suggest(stats, 150.0, None, tex)
            self.assertIn(imgstd.TXT_DARK_BG, out, (stats, tex))
            self.assertFalse([s for s in out if "tang exposure" in s and s != imgstd.TXT_DARK_BG], out)


# ------------------------------------------------------------------------------------- tiện ích phiên
class TestSessionHelpers(unittest.TestCase):
    def test_truth_text(self):
        self.assertEqual(cs.truth_text("", "", ""), "")
        self.assertEqual(cs.truth_text(" -355", "970 ", ""), "-355 970")
        self.assertEqual(cs.truth_text("10", "20", "-90"), "10 20 -90")
        for bad in (("10", "", ""), ("", "", "90"), ("", "5", "")):
            with self.assertRaises(ValueError):
                cs.truth_text(*bad)

    def test_clamp_frames(self):
        self.assertEqual([cs.clamp_frames(v) for v in (None, "abc", 0, 1, 30, 60, 61, "45")], [30, 30, 1, 1, 30, 60, 60, 45])

    def test_fit_warnings(self):
        def pp(d, x, y, yaw, rms=1.0):
            return {"diem": str(d), "n_tag": 1, "frames": 30, "rms_before": 9.0, "rms_after": rms, "pose": [x, y, yaw]}
        r = {"n_obs": 6, "n_poses": 6, "cond": 50.0,
             "per_point": [pp(1, -0.355, 0.97, 180), pp(2, -0.355, -0.01, 180), pp(3, -0.12, -0.422, -90),
                           pp(4, 0.2, -0.575, 0), pp(5, 0.2, 0.513, 0), pp(6, 0.085, 0.045, 90)]}
        self.assertEqual(cs.fit_warnings(r, 8.0), [])
        r2 = {**r, "n_poses": 3, "per_point": r["per_point"][:2] + [pp(3, -0.33, 0.96, 175, rms=9.5)]}
        w = " | ".join(cs.fit_warnings(r2, 8.0))
        self.assertIn("< 4", w)
        self.assertIn("3 (9.5)", w)
        self.assertIn("1&3", w)                             # cách 25 mm, lệch 5° -> trùng
        self.assertIn("ill-conditioned", w)
        self.assertIn("ill-conditioned", " ".join(cs.fit_warnings({**r, "cond": float("inf")}, 8.0)))


# ------------------------------------------------------------------------------------- phiên + fit (ảnh tổng hợp)
@unittest.skipUnless(HAVE_ARUCO, "can cv2.aruco de ve tag")
class TestCalibSession(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from localize import Localizer
        cls.cfg = load_config(CO_DINH)
        cls.loc = cs.identity_remap(Localizer(cls.cfg, camera_matrix=K))
        cls.plan = cs.build_plan(cls.cfg, K)

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="test_calibsess_")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_session(self, order, skip=(), frames=2):
        s = cs.CalibSession(self.plan["points"], self.tmp, frames)
        for idx in order:
            truth, _ = s.resolve_truth(idx, "", "", "")
            s.capture(idx, truth, self.loc, cs.SimSource(self.cfg, render, truth))
        for idx in skip:
            s.skip(idx)
        return s

    @staticmethod
    def read(path):
        with open(path, encoding="utf-8", newline="") as fh:
            raw = fh.read()
        return raw.split("\r\n")[0], list(csv.reader(io.StringIO(raw)))

    def test_plan_is_tag_1_to_6(self):
        self.assertEqual([p["tag_id"] for p in self.plan["points"]], [1, 2, 3, 4, 5, 6])

    def test_order_diem_skip(self):
        s = self.run_session(order=[5, 0, 3, 1, 4], skip=[4])     # đo lộn xộn, đo xong điểm 5 rồi bỏ qua
        pose, obs = s.files
        self.assertTrue(pose.endswith(f"pose_{s.stamp}.csv") and obs.endswith(f"pose_{s.stamp}_obs.csv"))
        self.assertEqual(sorted(glob.glob(os.path.join(self.tmp, "*", "*.csv"))), sorted([pose, obs]))  # 1 cặp file
        _, rows = self.read(pose)
        self.assertEqual([r[0] for r in rows[1:]], ["1", "2", "4", "6"])            # diem = số thứ tự Tag, xếp tăng
        with open(obs, encoding="utf-8") as fh:
            ob = list(csv.DictReader(fh))
        self.assertEqual([(r["diem"], r["tag_id"]) for r in ob], [("1", "1"), ("2", "2"), ("4", "4"), ("6", "6")])
        st = s.state()
        self.assertEqual([p["status"] for p in st["points"]], ["da do", "da do", "chua do", "da do", "bo qua", "da do"])
        self.assertEqual(st["points"][0]["tags"], [1])
        # đo lại điểm 1 -> thay dòng cũ, không nhân đôi
        truth, _ = s.resolve_truth(0, "-350", "975", "")
        s.capture(0, truth, self.loc, cs.SimSource(self.cfg, render, truth))
        _, rows = self.read(pose)
        self.assertEqual([r[0] for r in rows[1:]], ["1", "2", "4", "6"])
        self.assertEqual(rows[1][2], "-0.35")
        # bỏ qua hết -> như CLI: không có file
        for i in (0, 1, 3, 5):
            s.skip(i)
        self.assertEqual(s.files, (None, None))
        self.assertEqual(glob.glob(os.path.join(self.tmp, "*", "*.csv")), [])

    def test_files_identical_format_to_cli(self):
        """Cùng điểm, cùng ảnh: file web và file CLI (run_check --points) có header giống từng byte, cùng số cột,
        cùng giá trị (trừ thoi_diem)."""
        s = self.run_session(order=[3, 5], frames=1)
        cli_root = os.path.join(self.tmp, "cli")
        pts = [self.plan["points"][3], self.plan["points"][5]]
        imgs = [render(self.cfg, (p["x_mm"] / 1000, p["y_mm"] / 1000, math.radians(p["yaw_deg"]))) for p in pts]

        class Src:
            def __init__(self, url, size):
                pass

            def check(self):
                pass

            def read(self):
                return imgs.pop(0).copy(), "fake"

        class A:
            config = None
            points = "; ".join(f"{p['x_mm'] / 1000},{p['y_mm'] / 1000},{p['yaw_deg']}" for p in pts)
            frames = 1
            fps = 5.0
            images = None
            fit = None
            fit_all = False
        old = (check_pose.DATA_ROOT, check_pose.CamliveSource, check_pose.Localizer, sys.stdin)
        check_pose.DATA_ROOT, check_pose.CamliveSource = cli_root, Src
        check_pose.Localizer = lambda cfg: self.loc
        sys.stdin = io.StringIO("")                          # không TTY -> dùng toạ độ kế hoạch như web
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                check_pose.run_check(A(), self.cfg)
        finally:
            check_pose.DATA_ROOT, check_pose.CamliveSource, check_pose.Localizer, sys.stdin = old
        cli = sorted(glob.glob(os.path.join(cli_root, "*", "*.csv")))
        self.assertEqual(len(cli), 2)
        cli_pose = [f for f in cli if not f.endswith("_obs.csv")][0]
        cli_obs = [f for f in cli if f.endswith("_obs.csv")][0]
        for web_f, cli_f in ((s.files[0], cli_pose), (s.files[1], cli_obs)):
            hw, rw = self.read(web_f)
            hc, rc = self.read(cli_f)
            self.assertEqual(hw.encode(), hc.encode())
            self.assertEqual([len(r) for r in rw], [len(r) for r in rc])
            tcol = rw[0].index("thoi_diem") if "thoi_diem" in rw[0] else None
            for a, b in zip(rw[1:], rc[1:]):
                if tcol is not None:
                    a, b = a[:tcol] + a[tcol + 1:], b[:tcol] + b[tcol + 1:]
                self.assertEqual(a[1:], b[1:])               # cột 0 = diem: web 4, 6; CLI 1, 2 (CLI chỉ 2 điểm)
        with open(s.files[0], encoding="utf-8") as fh:
            self.assertEqual(next(csv.reader(fh)), check_pose.POSE_FIELDS)
        with open(s.files[1], encoding="utf-8") as fh:
            self.assertEqual(next(csv.reader(fh)), check_pose.OBS_FIELDS)

    def test_fit_web_equals_cli(self):
        """Nút Tính extrinsic (calib_session.fit) và `check_pose.py --fit <obs> --fit-all` ra cùng số."""
        s = self.run_session(order=[0, 1, 2, 3, 4, 5], frames=1)
        obs = s.files[1]
        web = cs.fit(self.cfg, obs)                          # K=None: npz đã duyệt, như CLI

        class A:
            fit = [obs]
            fit_all = True
        cfg2 = load_config(CO_DINH)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            self.assertEqual(check_pose.run_fit(A(), cfg2), 0)
        out = buf.getvalue()
        for nm, v in zip(web["names"], web["p"]):
            m = re.search(rf"^  {nm}: (-?\d+\.\d+)", out, re.M)
            self.assertIsNotNone(m, nm)
            self.assertEqual(m.group(1), f"{v:.4f}", nm)
        m = re.search(r"rms chieu lai: (\d+\.\d+) px -> (\d+\.\d+) px", out)
        self.assertEqual((m.group(1), m.group(2)), (f"{web['rms_before']:.2f}", f"{web['rms_after']:.2f}"))
        self.assertIn(f"tu {web['n_poses']} tu the", out)
        self.assertEqual(web["n_poses"], 6)
        self.assertEqual(web["warnings"], [])
        self.assertIn("camera_extrinsic:", web["yaml"])
        self.assertIn(f"--fit {obs} --fit-all", web["cli"])
        # web KHÔNG ghi apriltag.yaml / không sửa cfg
        self.assertEqual(list(self.cfg.extrinsic.t), list(load_config(CO_DINH).extrinsic.t))


    def test_cancel_renames_not_deletes(self):
        """Huỷ phiên: 2 file -> bo_pose_X.csv / bo_pose_X_obs.csv, nội dung giữ nguyên, không file nào mất."""
        s = self.run_session(order=[0, 2], frames=1)
        pose, obs = s.files
        before = {}
        for f in (pose, obs):
            with open(f, "rb") as fh:
                before[os.path.basename(f)] = fh.read()
        others = os.path.join(s.day_dir, "pose_000001.csv")            # file của phiên khác: không được đụng
        with open(others, "w") as fh:
            fh.write("x\n")
        renamed = s.cancel()
        self.assertEqual(renamed, [os.path.join(s.day_dir, "bo_" + os.path.basename(f)) for f in (pose, obs)])
        self.assertEqual(sorted(os.listdir(s.day_dir)),
                         sorted(["pose_000001.csv"] + ["bo_" + b for b in before]))
        for b, data in before.items():
            with open(os.path.join(s.day_dir, "bo_" + b), "rb") as fh:
                self.assertEqual(fh.read(), data)
        self.assertEqual(s.files, (None, None))
        self.assertTrue(s.closed)
        with self.assertRaises(RuntimeError):                         # phiên huỷ không chụp / bỏ qua tiếp
            s.skip(0)
        # fit KHÔNG dùng file bo_
        self.assertTrue(cs.is_cancelled(renamed[1]))
        self.assertFalse(cs.is_cancelled(obs))
        with self.assertRaises(ValueError):
            cs.fit(self.cfg, renamed[1])

    def test_cancel_never_overwrites(self):
        s = self.run_session(order=[1], frames=1)
        pose, obs = s.files
        clash = cs.cancelled_path(obs)
        with open(clash, "w") as fh:
            fh.write("cu\n")
        with self.assertRaises(FileExistsError):
            s.cancel()
        self.assertTrue(os.path.exists(pose) and os.path.exists(obs))   # chưa đổi file nào
        with open(clash) as fh:
            self.assertEqual(fh.read(), "cu\n")
        self.assertFalse(s.closed)

    def test_cancel_empty_session(self):
        s = cs.CalibSession(self.plan["points"], self.tmp, 1)
        self.assertEqual(s.cancel(), [])
        self.assertTrue(s.closed)


class TestNoSessionApi(unittest.TestCase):
    """Phiên 6 điểm trên WEB đã bỏ 2026-11-22: các endpoint đó không còn (404). Lõi CalibSession + fit
    (dùng chung với `check_pose.py --fit` trên terminal) vẫn còn và vẫn được test ở các lớp trên."""

    GONE = ("/api/calib/start", "/api/calib/capture", "/api/calib/skip", "/api/calib/end",
            "/api/calib/cancel", "/api/calib/fit", "/api/v4l2/diff")

    def test_removed_endpoints_404(self):
        try:
            import app as tv
        except ImportError as e:
            self.skipTest(str(e))
        c = tv.app.test_client()
        for url in self.GONE:
            self.assertEqual(c.post(url, json={}).status_code, 404, url)
            self.assertEqual(c.get(url).status_code, 404, url)
        self.assertEqual(c.get("/api/calib/state").status_code, 404)
        self.assertEqual(c.get("/api/calib/plan").status_code, 200)       # hướng dẫn đặt xe vẫn còn
        self.assertEqual(c.get("/api/center/state").status_code, 200)     # mẫu tâm tag vẫn còn

    def test_app_has_no_session_state(self):
        try:
            import app as tv
        except ImportError as e:
            self.skipTest(str(e))
        for attr in ("session", "fit"):
            self.assertFalse(hasattr(tv.S, attr), attr)
        src = open(os.path.join(PI_NAV, "tagview", "app.py"), encoding="utf-8").read()
        for name in ("api_calib_fit", "api_calib_capture", "_capture_job", "api_v4l2_diff"):
            self.assertNotIn(name, src, name)

    def test_html_has_no_session_block(self):
        html = open(os.path.join(PI_NAV, "tagview", "templates", "index.html"), encoding="utf-8").read()
        for gone in ("cal-x", "cal-y", "cal-yaw", "cal-start", "cal-cap", "cal-skip", "cal-end", "cal-cancel",
                     "cal-prog", "cal-fit", "cal-sess", "cal-msg", "cal-form", "v4l2-refresh", "v4l2-cmp",
                     "Toạ độ THỰC tâm xe", "Tiến độ phiên", "Tính extrinsic"):
            self.assertNotIn(gone, html, gone)
        for keep in ("cal-tags", "cal-info", "cal-vis", "cal-map", "ctr-sample", "ctr-frames", "ctr-out",
                     "verify", "v4l2-save", "v4l2-load", "v4l2-note", "robot-form",
                     "Hiệu chuẩn extrinsic – mẫu tâm tag ở điểm chính"):
            self.assertIn(keep, html, keep)
        js = open(os.path.join(PI_NAV, "tagview", "static", "calib.js"), encoding="utf-8").read()
        for gone in ("/api/calib/start", "/api/calib/fit", "/api/calib/cancel", "cal-x", "cal-prog"):
            self.assertNotIn(gone, js, gone)


if __name__ == "__main__":
    unittest.main()
