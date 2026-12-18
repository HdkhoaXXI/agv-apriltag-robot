"""Test mẫu "tâm tag ở ĐIỂM CHÍNH" (tagview, 2026-11-19): tâm tag trên ảnh, lệch dx/dy so với (cx, cy),
cờ GIỮA ẢNH, gom trung vị nhiều khung, ghi / đọc cam_center_*.csv, và tích hợp vào tagdiag.analyze."""
import csv
import math
import os
import shutil
import sys
import tempfile
import unittest

import numpy as np

PI_NAV = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PI_NAV)
sys.path.insert(0, os.path.join(PI_NAV, "tagview"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cam_center as cc                                    # noqa: E402
import geometry as geo                                     # noqa: E402
import tagdiag                                             # noqa: E402
from navconfig import load_config                          # noqa: E402
from cauhinh import CO_DINH                               # noqa: E402

K = np.array([[743.75, 0, 322.72], [0, 744.98, 244.17], [0, 0, 1.0]])    # ~ new_camera_matrix bản đã duyệt
CX, CY = 322.72, 244.17


class TestCenterGeometry(unittest.TestCase):
    def test_principal_point_is_not_image_centre(self):
        self.assertEqual(cc.principal_point(K), (CX, CY))
        self.assertNotEqual(cc.principal_point(K), (320.0, 240.0))

    def test_square_centre(self):
        sq = [[300.0, 200.0], [400.0, 200.0], [400.0, 300.0], [300.0, 300.0]]
        self.assertEqual(cc.tag_center_uv(sq), (350.0, 250.0))

    def test_perspective_centre_is_diagonal_crossing_not_corner_mean(self):
        """Nhìn xiên: tâm hình vuông = GIAO 2 ĐƯỜNG CHÉO, KHÁC trung bình 4 góc (sai số vài px)."""
        H = np.array([[1.0, 0.12, 20.0], [0.05, 1.0, 10.0], [0.0004, 0.0002, 1.0]])
        sq = np.array([[-80, -80], [80, -80], [80, 80], [-80, 80]], float) + [350, 250]
        p = np.array([(H @ [u, v, 1.0]) for u, v in sq])
        quad = p[:, :2] / p[:, 2:]
        want = H @ [350, 250, 1.0]
        want = want[:2] / want[2]
        got = cc.tag_center_uv(quad)
        self.assertAlmostEqual(got[0], want[0], places=6)
        self.assertAlmostEqual(got[1], want[1], places=6)
        self.assertGreater(np.linalg.norm(quad.mean(axis=0) - want), 1.0)   # trung bình 4 góc lệch > 1 px

    def test_degenerate_quad(self):
        self.assertIsNone(cc.tag_center_uv([[0, 0], [10, 0], [0, 0], [10, 0]]))

    def test_offset_sign_and_flag(self):
        """dx > 0 = tâm tag bên PHẢI điểm chính; dy > 0 = bên DƯỚI."""
        sq = np.array([[-5, -5], [5, -5], [5, 5], [-5, 5]], float) + [CX + 7, CY - 3]
        dx, dy = cc.center_offset(sq, K)
        self.assertAlmostEqual(dx, 7.0, places=6)
        self.assertAlmostEqual(dy, -3.0, places=6)
        self.assertTrue(cc.is_centered(dx, dy))
        self.assertTrue(cc.is_centered(10.0, -10.0))        # đúng ngưỡng -> vẫn GIỮA ẢNH
        self.assertFalse(cc.is_centered(10.4, 0.0))
        self.assertFalse(cc.is_centered(0.0, -11.0))
        self.assertFalse(cc.is_centered(None, None))


class TestAggregate(unittest.TestCase):
    def frame(self, **kw):
        base = {"dx": 1.0, "dy": -2.0, "dist": 1.0, "reproj": 0.2,
                "x": 0.1, "y": 0.0, "z": 0.30, "roll": -1.0, "pitch": -11.0, "yaw": 179.0}
        return {**base, **kw}

    def test_median_over_frames_and_outlier(self):
        obs = [self.frame() for _ in range(30)] + [self.frame(z=9.0, pitch=80.0, dx=500.0)]
        r = cc.aggregate(obs)
        self.assertEqual(r["so_khung"], 31)
        self.assertAlmostEqual(r["cam_z_m"], 0.30, places=4)      # trung vị -> mẫu hỏng không kéo lệch
        self.assertAlmostEqual(r["pitch_deg"], -11.0, places=3)
        self.assertAlmostEqual(r["dx_px"], 1.0, places=2)
        self.assertEqual(r["giua_anh"], 1)

    def test_angle_wrap_around_180(self):
        """yaw quanh ±180° phải gộp qua sin/cos, không ra ~0°."""
        obs = [self.frame(yaw=179.5), self.frame(yaw=-179.5), self.frame(yaw=180.0)]
        self.assertAlmostEqual(abs(cc.aggregate(obs)["yaw_deg"]), 180.0, delta=0.6)

    def test_flag_off_when_not_centered(self):
        r = cc.aggregate([self.frame(dx=25.0) for _ in range(30)])
        self.assertEqual(r["giua_anh"], 0)
        self.assertAlmostEqual(r["dx_px"], 25.0, places=2)

    def test_std_columns(self):
        obs = [self.frame(z=0.30), self.frame(z=0.32), self.frame(z=0.28)]
        r = cc.aggregate(obs)
        self.assertAlmostEqual(r["std_z_mm"], 1000 * float(np.std([0.30, 0.32, 0.28])), places=1)
        self.assertEqual(r["std_pitch_deg"], 0.0)

    def test_empty(self):
        self.assertIsNone(cc.aggregate([]))


class TestObserveRoundTrip(unittest.TestCase):
    """Dựng 4 góc bằng mô hình thuận (geo.project_points) từ extrinsic biết trước -> observe() phải trả lại
    đúng z / roll / pitch của CAMERA (PnP 1 tag, không dùng extrinsic)."""

    @classmethod
    def setUpClass(cls):
        cls.cfg = load_config(CO_DINH)

    def test_recovers_camera_pose(self):
        ext = geo.Extrinsic(0.155, 0.0, 0.293, -1.2, -11.4, 3.5)
        robot = (0.2, 0.5, 0.0)
        tag = self.cfg.tags[5]
        P = geo.tag_corners_map(tag.x, tag.y, tag.z, tag.yaw, tag.size_m)
        uv, _ = geo.project_points(robot, ext, K, P)
        corners = {5: [{"uv": uv, "d": 1.0, "reproj": 0.1, "n_c": None} for _ in range(30)]}
        rows = cc.observe(self.cfg, K, corners)
        r = rows[5]
        cam = geo.rot_z(robot[2]) @ ext.t + np.array([robot[0], robot[1], 0.0])
        self.assertAlmostEqual(r["cam_x_m"], cam[0], places=3)
        self.assertAlmostEqual(r["cam_y_m"], cam[1], places=3)
        self.assertAlmostEqual(r["cam_z_m"], ext.t[2], places=3)
        self.assertAlmostEqual(r["roll_deg"], -1.2, delta=0.05)     # xe yaw = 0 -> rpy camera = rpy extrinsic
        self.assertAlmostEqual(r["pitch_deg"], -11.4, delta=0.05)
        self.assertAlmostEqual(r["yaw_deg"], 3.5, delta=0.05)
        self.assertEqual(r["so_khung"], 30)
        self.assertEqual(r["tag_id"], 5)

    def test_unknown_tag_ignored(self):
        self.assertEqual(cc.observe(self.cfg, K, {99: [{"uv": np.zeros((4, 2)), "d": 1.0}]}), {})


class TestWriteRead(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="camctr_")
        self.addCleanup(shutil.rmtree, self.d, True)
        self.row = {"tag_id": 3, "dx_px": 2.0, "dy_px": -1.0, "giua_anh": 1, "dist_m": 1.01,
                    "cam_x_m": 0.2, "cam_y_m": 0.3, "cam_z_m": 0.295, "roll_deg": -1.1, "pitch_deg": -11.3,
                    "yaw_deg": -90.2, "reproj_px": 0.2, "so_khung": 30, "thoi_diem": "2026-11-19 10:00:00",
                    "std_dxy_px": 0.3, "std_z_mm": 1.2, "std_roll_deg": 0.1, "std_pitch_deg": 0.2}

    def test_write_then_read(self):
        p = cc.write_sample(self.d, [self.row])
        self.assertTrue(os.path.basename(p).startswith(cc.FILE_PREFIX))
        with open(p, encoding="utf-8") as fh:
            got = list(csv.DictReader(fh))
        self.assertEqual(len(got), 1)
        self.assertEqual(list(got[0]), cc.SAMPLE_FIELDS)
        back = cc.read_samples([p])
        self.assertEqual(back[0]["tag_id"], 3)
        self.assertEqual(back[0]["giua_anh"], 1)
        self.assertAlmostEqual(back[0]["cam_z_m"], 0.295)

    def test_never_overwrites(self):
        now = __import__("time").localtime()
        a = cc.write_sample(self.d, [self.row], now=now)
        b = cc.write_sample(self.d, [{**self.row, "tag_id": 4}], now=now)
        self.assertNotEqual(a, b)
        self.assertEqual(len(cc.read_samples([a, b])), 2)

    def test_no_rows_raises(self):
        with self.assertRaises(ValueError):
            cc.write_sample(self.d, [])

    def test_read_skips_broken_rows(self):
        p = os.path.join(self.d, "cam_center_000000.csv")
        with open(p, "w", encoding="utf-8") as fh:
            fh.write(",".join(cc.SAMPLE_FIELDS) + "\n" + "x" * 3 + "\n")
        self.assertEqual(cc.read_samples([p, os.path.join(self.d, "khong_co.csv")]), [])

    def test_clamp_frames(self):
        self.assertEqual(cc.clamp_frames(5), cc.FRAMES_MIN)      # không cho đo dưới 30 khung
        self.assertEqual(cc.clamp_frames(None), cc.FRAMES_MIN)
        self.assertEqual(cc.clamp_frames(45), 45)
        self.assertEqual(cc.clamp_frames(1000), 120)


try:
    from test_pipeline import HAVE_ARUCO, render
except Exception:                                            # noqa: BLE001
    HAVE_ARUCO = False


@unittest.skipUnless(HAVE_ARUCO, "can cv2.aruco de ve tag")
class TestAnalyzeIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from localize import Localizer
        cls.cfg = load_config(CO_DINH)
        cls.loc = Localizer(cls.cfg, camera_matrix=K)

    def test_diag_has_principal_and_offsets(self):
        robot = (0.0, 0.0, math.radians(-15))
        img = render(self.cfg, robot)
        und, d = tagdiag.analyze(self.loc, self.cfg, img, undistorted=True)
        self.assertEqual(d["principal"], [round(CX, 2), round(CY, 2)])
        self.assertEqual(d["center_tol_px"], tagdiag.CENTER_TOL_PX)
        t = d["tags"][0]
        want = cc.center_offset(np.array(t["corners"]), K)
        self.assertAlmostEqual(t["dx_px"], round(want[0], 1), places=6)
        self.assertAlmostEqual(t["dy_px"], round(want[1], 1), places=6)
        self.assertEqual(t["centered"], cc.is_centered(*want))
        self.assertEqual(tagdiag.draw_overlay(und, d).shape, (*und.shape, 3))

    def test_measure_sample_end_to_end(self):
        """Lấy 30 khung giả lập bằng ĐÚNG check_pose.measure -> 1 dòng mẫu đọc lại đúng extrinsic trong
        apriltag.yaml (nay x 0,096 · z 0,285 · pitch −11,1; xe quay −15° -> yaw camera −15).
        Mọi giá trị kỳ vọng đọc từ self.cfg.extrinsic, chỉ dung sai là số của riêng test."""
        import calib_session
        from localize import Localizer
        loc = calib_session.identity_remap(Localizer(self.cfg, camera_matrix=K))
        robot = (0.0, 0.0, math.radians(-15))
        rows = cc.measure_sample(loc, self.cfg, calib_session.SimSource(self.cfg, render, robot), frames=30)
        self.assertEqual([r["tag_id"] for r in rows], [4])
        r = rows[0]
        self.assertEqual(r["so_khung"], 30)
        # Dung sai = PHẦN DƯ SỐ HỌC của PnP 1 tag trên ảnh dựng (không phải hàng rào an toàn nào).
        # x_m 0,137 → 0,096 ngày 2026-11-28 (commit e37ccf4) đưa camera lùi 41 mm, nên camera cách ID4
        # 1,377 m thay vì 1,336 m: tag nhỏ hơn trong ảnh ⇒ phần dư lớn hơn. Đo lại 2026-11-29 với
        # extrinsic hiện tại: z lệch 4,0 mm (trước ~2,7 mm), pitch lệch 0,21°, yaw lệch 0,05°.
        self.assertAlmostEqual(r["cam_z_m"], self.cfg.extrinsic.t[2], delta=0.005)
        self.assertAlmostEqual(r["pitch_deg"], self.cfg.extrinsic.rpy_deg[1], delta=0.3)
        self.assertAlmostEqual(r["yaw_deg"], -15.0, delta=0.2)
        self.assertTrue(r["thoi_diem"])
        d = tempfile.mkdtemp(prefix="camctr_")
        self.addCleanup(shutil.rmtree, d, True)
        self.assertEqual(len(cc.read_samples([cc.write_sample(d, rows)])), 1)


class TestSummaryTool(unittest.TestCase):
    """tools/cam_center_summary.py – CHỈ ĐỌC, không ghi yaml."""

    def setUp(self):
        sys.path.insert(0, os.path.join(PI_NAV, "tools"))
        import cam_center_summary as ccs
        self.ccs = ccs

    def test_parse_yaw_xe(self):
        self.assertIsNone(self.ccs.parse_yaw_xe(None))
        self.assertEqual(self.ccs.parse_yaw_xe("180"), {None: 180.0})
        self.assertEqual(self.ccs.parse_yaw_xe("1:180, 3:-90"), {1: 180.0, 3: -90.0})

    def test_mean_std_ang_wraps(self):
        m, sd = self.ccs.mean_std_ang([179.0, -179.0])
        self.assertAlmostEqual(abs(m), 180.0, places=6)
        self.assertAlmostEqual(sd, 1.0, places=6)

    def test_summarize_groups_by_tag(self):
        rows = [{"tag_id": 1, "cam_z_m": 0.29, "roll_deg": -1.0, "pitch_deg": -11.0, "dist_m": 1.0,
                 "dx_px": 3.0, "dy_px": 4.0, "yaw_deg": 180.0},
                {"tag_id": 4, "cam_z_m": 0.31, "roll_deg": -1.0, "pitch_deg": -11.4, "dist_m": 1.0,
                 "dx_px": 0.0, "dy_px": 0.0, "yaw_deg": 0.0}]
        s = self.ccs.summarize(rows)
        self.assertEqual(sorted(k for k in s if k != "TAT CA"), [1, 4])
        self.assertEqual(s["TAT CA"]["n"], 2)
        self.assertAlmostEqual(s["TAT CA"]["z"][0], 0.30, places=6)
        self.assertAlmostEqual(s[1]["dxy"][0], 5.0, places=6)      # |d| = hypot(3, 4)

    def test_prints_yaml_block_without_writing(self):
        import contextlib
        import io as _io
        rows = [{"tag_id": t, "cam_z_m": 0.293, "roll_deg": -1.2, "pitch_deg": -11.4, "dist_m": 1.0,
                 "dx_px": 1.0, "dy_px": 1.0, "yaw_deg": y} for t, y in ((1, 178.0), (3, -90.0), (4, 2.0))]
        buf = _io.StringIO()
        with contextlib.redirect_stdout(buf):
            self.ccs.print_summary(rows, self.ccs.parse_yaw_xe("1:180,3:-90,4:0"))
        out = buf.getvalue()
        self.assertIn("camera_extrinsic:", out)
        self.assertIn("x_m: 0.137", out)         # số thước 2026-11-21 (0,155 cũ đã bỏ)
        self.assertIn("z_m: 0.293", out)
        self.assertIn("pitch_deg: -11.40", out)
        self.assertIn("yaw_deg: 0.00", out)                        # TB(-2, 0, +2)
        cfg_txt = open(CO_DINH, encoding="utf-8").read()
        self.assertIn("pitch_deg: -11.1", cfg_txt)                 # script KHÔNG sửa yaml (số đã chốt 2026-11-21)


class TestApi(unittest.TestCase):
    """2 route mới của app.py – không cần camera."""

    def setUp(self):
        try:
            import app as tv
        except ImportError as e:                             # thiếu flask
            self.skipTest(str(e))
        self.tv = tv
        self.c = tv.app.test_client()

    def test_state_and_refuse_without_source(self):
        j = self.c.get("/api/center/state").get_json()
        self.assertEqual(j["frames_min"], cc.FRAMES_MIN)
        self.assertEqual(j["tol_px"], cc.CENTER_TOL_PX)
        self.assertEqual(j["fields"], cc.SAMPLE_FIELDS)
        self.assertIsNone(j["busy"])
        r = self.c.post("/api/center/sample", json={"frames": 30})    # chưa có S.cfg / nguồn ảnh
        self.assertEqual(r.status_code, 400)
        self.assertIn("nguon anh", r.get_json()["error"])

    def test_refuse_while_capturing(self):
        self.tv.S.capturing = True
        self.addCleanup(setattr, self.tv.S, "capturing", False)
        r = self.c.post("/api/center/sample", json={})
        self.assertEqual(r.status_code, 400)
        self.assertIn("dang chup", r.get_json()["error"])


if __name__ == "__main__":
    unittest.main()
