# -*- coding: utf-8 -*-
"""Bước 9 (2026-11-21): ÉP ĐỘ CAO CAMERA bằng số đo thước (`--z-fixed`) + suy extrinsic từ pose xe thật
(`--xe-pose`) + lọc tag (`--tags`). Dữ liệu GIẢ (tự dựng từ một extrinsic / pose xe đã biết) nên test
không cần ảnh, không cần camera, không cần file hiệu chuẩn.

Chạy: cd pi_nav && python3 -m unittest discover -s tests
"""
import math
import os
import sys
import unittest

import numpy as np

PI_NAV = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for p in (PI_NAV, os.path.join(PI_NAV, "tagview"), os.path.join(PI_NAV, "tools"),
          os.path.join(os.path.dirname(PI_NAV), "pi_link")):
    if p not in sys.path:
        sys.path.insert(0, p)
import cam_center as cc                                    # noqa: E402
import cam_center_summary as ccs                           # noqa: E402
import geometry as geo                                     # noqa: E402
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from navconfig import load_config                          # noqa: E402
from cauhinh import CO_DINH                               # noqa: E402

K = np.array([[743.75, 0, 322.72], [0, 744.98, 244.17], [0, 0, 1.0]])    # ~ new_camera_matrix bản đã duyệt


def fake_row(tag, cam_xyz, rpy_deg, tag_id=None, file="cam_center_091023.csv"):
    """Dựng 1 dòng mẫu cam_center_*.csv ĐÚNG như PnP sẽ ghi, từ pose camera cho trước (hệ bản đồ).
    dx/dy = chiếu tâm tag qua K; dist = |tâm tag − camera|; roll/pitch/yaw = của chính pose đó."""
    R = geo.base_cam_rotation(*rpy_deg)                     # R_map_cam
    t_c = R.T @ (np.array([tag.x, tag.y, tag.z]) - np.asarray(cam_xyz, float))
    return {"file": file, "tag_id": tag_id if tag_id is not None else tag.id,
            "dx_px": float(K[0, 0] * t_c[0] / t_c[2]), "dy_px": float(K[1, 1] * t_c[1] / t_c[2]),
            "dist_m": float(np.linalg.norm(t_c)), "giua_anh": 1, "so_khung": 30,
            "cam_x_m": float(cam_xyz[0]), "cam_y_m": float(cam_xyz[1]), "cam_z_m": float(cam_xyz[2]),
            "roll_deg": rpy_deg[0], "pitch_deg": rpy_deg[1], "yaw_deg": rpy_deg[2],
            "reproj_px": 0.1, "thoi_diem": "2026-11-21 09:10:23"}


class TestFixedZGeometry(unittest.TestCase):
    """cam_center.pose_from_row: không ép z thì ra lại pose cũ; ép z ĐÚNG thì không đổi gì."""

    @classmethod
    def setUpClass(cls):
        cls.cfg = load_config(CO_DINH)
        cls.tag = cls.cfg.tags[6]

    def check_close(self, got, want_xyz, want_rpy, places=6):
        for k, v in zip(("x", "y", "z"), want_xyz):
            self.assertAlmostEqual(got[k], v, places=places, msg=k)
        for k, v in zip(("roll", "pitch", "yaw"), want_rpy):
            self.assertAlmostEqual(math.degrees(geo.wrap_pi(math.radians(got[k] - v))), 0.0, places=places, msg=k)

    def test_round_trip_without_fix(self):
        cam, rpy = (0.1, 0.2, 0.285), (-2.0, -11.0, 92.0)
        row = fake_row(self.tag, cam, rpy)
        self.check_close(cc.pose_from_row(row, self.tag, K), cam, rpy)

    def test_fix_at_true_height_changes_nothing(self):
        cam, rpy = (0.1, 0.2, 0.285), (-2.0, -11.0, 92.0)
        row = fake_row(self.tag, cam, rpy)
        got = cc.pose_from_row(row, self.tag, K, 0.285)
        self.check_close(got, cam, rpy, places=6)
        self.assertAlmostEqual(got["d_pitch_deg"], 0.0, places=6)
        self.assertAlmostEqual(got["d_roll_deg"], 0.0, places=6)

    def test_fix_recovers_pitch_when_pnp_z_wrong(self):
        """PnP báo camera cao 0,325 m (sai) trong khi thước đo 0,285: ép z phải kéo pitch về gần số thật."""
        cam_t, rpy_t = (0.09, 0.14, 0.285), (-2.19, -11.00, 91.92)
        row = fake_row(self.tag, cam_t, rpy_t)
        row["pitch_deg"] = rpy_t[1] + 1.8                   # PnP chúi lên 1,8° -> z tính ra cao hơn thật
        bad = cc.pose_from_row(row, self.tag, K)
        self.assertGreater(bad["z"], 0.30)                  # đúng: z sai hẳn
        fix = cc.pose_from_row(row, self.tag, K, 0.285)
        self.assertAlmostEqual(fix["z"], 0.285, places=9)   # z = số thước, chính xác theo cấu tạo
        self.assertLess(abs(fix["pitch"] - rpy_t[1]), 0.15)
        self.assertLess(abs(bad["pitch"] - rpy_t[1]), 2.0)
        self.assertLess(abs(fix["pitch"] - rpy_t[1]), abs(bad["pitch"] - rpy_t[1]))

    def test_fix_keeps_horizontal_bearing_and_distance(self):
        cam, rpy = (0.1, 0.2, 0.32), (-2.0, -9.0, 92.0)
        row = fake_row(self.tag, cam, rpy)
        fix = cc.pose_from_row(row, self.tag, K, 0.285)
        P = np.array([self.tag.x, self.tag.y, self.tag.z])
        C0 = np.array([cam[0], cam[1], cam[2]])
        C1 = np.array([fix["x"], fix["y"], fix["z"]])
        self.assertAlmostEqual(float(np.linalg.norm(P - C1)), row["dist_m"], places=9)   # giữ khoảng cách
        a0, a1 = (P - C0)[:2], (P - C1)[:2]                                              # giữ phương vị ngang
        self.assertAlmostEqual(math.atan2(*a0[::-1]), math.atan2(*a1[::-1]), places=9)

    def test_no_solution_when_height_impossible(self):
        row = fake_row(self.tag, (0.1, 0.2, 0.285), (-2.0, -11.0, 92.0))
        self.assertIsNone(cc.pose_from_row(row, self.tag, K, -5.0))   # |Δz| > khoảng cách -> vô nghiệm
        self.assertIsNone(cc.pose_from_row(dict(row, dist_m=0.0), self.tag, K))

    def test_rot_between(self):
        a = np.array([0.0, 0.0, 1.0])
        b = np.array([0.3, -0.4, 1.0])
        b = b / np.linalg.norm(b)
        R = cc.rot_between(a, b)
        np.testing.assert_allclose(R @ a, b, atol=1e-12)
        np.testing.assert_allclose(R.T @ R, np.eye(3), atol=1e-12)
        np.testing.assert_allclose(cc.rot_between(a, a), np.eye(3), atol=1e-12)


class TestImpliedExtrinsic(unittest.TestCase):
    """--xe-pose: pose xe THẬT + mẫu -> extrinsic (phải ra lại đúng extrinsic đã dùng để dựng dữ liệu giả)."""

    @classmethod
    def setUpClass(cls):
        cls.cfg = load_config(CO_DINH)

    def test_recovers_extrinsic_used_to_build_data(self):
        ext = geo.Extrinsic(0.155, -0.020, 0.285, roll_deg=-2.0, pitch_deg=-11.0, yaw_deg=2.5)
        robot = (0.090, -0.013, 89.32)
        Rz = geo.rot_z(math.radians(robot[2]))
        cam_xyz = np.array([robot[0], robot[1], 0.0]) + Rz @ ext.t
        import tagdiag
        rpy = tagdiag.rpy_from_R(Rz @ ext.R)
        rows = [fake_row(self.cfg.tags[6], cam_xyz, rpy)]
        rows, bo = ccs.apply_geometry(rows, self.cfg, K, 0.285)
        self.assertEqual((len(rows), bo), (1, 0))
        pairs = ccs.implied_ext_rows(rows, ccs.parse_xe_pose("091023:0.090,-0.013,89.32"))
        self.assertEqual(len(pairs), 1)
        e = pairs[0][1]
        for k, v in (("x", 0.155), ("y", -0.020), ("z", 0.285)):
            self.assertAlmostEqual(e[k], v, places=6, msg=k)
        for k, v in (("roll", -2.0), ("pitch", -11.0), ("yaw", 2.5)):
            self.assertAlmostEqual(e[k], v, places=5, msg=k)

    def test_apply_geometry_drops_unknown_tag(self):
        row = fake_row(self.cfg.tags[6], (0.1, 0.2, 0.285), (-2.0, -11.0, 92.0), tag_id=99)
        rows, bo = ccs.apply_geometry([row], self.cfg, K, 0.285)
        self.assertEqual((rows, bo), ([], 1))


class TestFixedXYZ(unittest.TestCase):
    """--x-fixed / --y-fixed: biết trước vị trí camera -> chỉ suy HƯỚNG; phần dư so với PnP."""

    @classmethod
    def setUpClass(cls):
        cls.cfg = load_config(CO_DINH)
        cls.tag = cls.cfg.tags[6]

    def test_exact_position_gives_zero_residual(self):
        cam, rpy = (0.1, 0.2, 0.285), (-2.0, -11.0, 92.0)
        row = fake_row(self.tag, cam, rpy)
        got = cc.pose_from_row_at(row, self.tag, K, cam)
        self.assertLess(got["d_pos_norm_mm"], 1e-6)
        self.assertLess(abs(got["d_dist_mm"]), 1e-6)
        for k, v in zip(("roll", "pitch", "yaw"), rpy):
            self.assertAlmostEqual(got[k], v, places=6, msg=k)

    def test_residual_equals_position_shift(self):
        """Ép camera lệch đi δ: phần dư (PnP − cố định) phải đúng bằng −δ."""
        cam, rpy = (0.1, 0.2, 0.285), (-2.0, -11.0, 92.0)
        row = fake_row(self.tag, cam, rpy)
        delta = np.array([0.019, -0.004, 0.002])
        got = cc.pose_from_row_at(row, self.tag, K, np.array(cam) + delta)
        np.testing.assert_allclose(got["d_pos_mm"], -1000.0 * delta, atol=1e-6)
        self.assertEqual((got["x"], got["y"], got["z"]),
                         (cam[0] + delta[0], cam[1] + delta[1], cam[2] + delta[2]))

    def test_fixed_cam_xyz(self):
        np.testing.assert_allclose(ccs.fixed_cam_xyz((0.0, 0.0, 0.0), 0.137, 0.0, 0.285), [0.137, 0.0, 0.285])
        np.testing.assert_allclose(ccs.fixed_cam_xyz((1.0, 2.0, 90.0), 0.137, 0.0, 0.285),
                                   [1.0, 2.137, 0.285], atol=1e-12)

    def test_apply_geometry_xyz_mode_keeps_measured_extrinsic(self):
        """x/y/z ép = số thước -> extrinsic suy ra phải TRÙNG số thước, chỉ yaw/pitch/roll là suy."""
        ext = geo.Extrinsic(0.155, -0.020, 0.285, roll_deg=-2.0, pitch_deg=-11.0, yaw_deg=2.5)
        robot = (0.090, -0.013, 89.32)
        Rz = geo.rot_z(math.radians(robot[2]))
        cam_xyz = np.array([robot[0], robot[1], 0.0]) + Rz @ ext.t
        import tagdiag
        rows = [fake_row(self.cfg.tags[6], cam_xyz, tagdiag.rpy_from_R(Rz @ ext.R))]
        xe = ccs.parse_xe_pose("091023:0.090,-0.013,89.32")
        out, bo = ccs.apply_geometry(rows, self.cfg, K, 0.285, xe, 0.137, 0.0)
        self.assertEqual((len(out), bo), (1, 0))
        self.assertEqual(out[0]["_mode"], "xyz")
        e = ccs.implied_ext_rows(out, xe)[0][1]
        for k, v in (("x", 0.137), ("y", 0.0), ("z", 0.285)):
            self.assertAlmostEqual(e[k], v, places=6, msg=k)
        # x thật 0,155 ép 0,137 (18 mm) + y thật -0,020 ép 0 (20 mm) -> dư |d| = hypot(18, 20) = 26,9 mm
        self.assertLess(abs(out[0]["_fix"]["d_pos_norm_mm"] - math.hypot(18.0, 20.0)), 0.5)
        self.assertNotAlmostEqual(e["yaw"], 2.5, places=1)

    def test_xyz_mode_needs_robot_pose(self):
        """Mẫu không có pose xe thật -> giữ chế độ ép z, không nhảy sang 'xyz'."""
        row = fake_row(self.cfg.tags[6], (0.1, 0.2, 0.32), (-2.0, -9.0, 92.0), file="cam_center_205546.csv")
        out, _ = ccs.apply_geometry([row], self.cfg, K, 0.285,
                                   ccs.parse_xe_pose("091023:0,0,0"), 0.137, 0.0)
        self.assertEqual(out[0]["_mode"], "z")
        self.assertAlmostEqual(out[0]["cam_z_m"], 0.285, places=9)

    def test_missing_x_falls_back_to_implied(self):
        """Chỉ ép y: x lấy từ giá trị suy ra của chế độ ép z cho chính mẫu đó."""
        row = fake_row(self.cfg.tags[6], (0.1, 0.2, 0.30), (-2.0, -10.0, 92.0))
        xe = ccs.parse_xe_pose("091023:0.0,0.0,90.0")
        out, _ = ccs.apply_geometry([row], self.cfg, K, 0.285, xe, None, 0.0)
        self.assertEqual(out[0]["_mode"], "xyz")
        e = ccs.implied_ext_rows(out, xe)[0][1]
        self.assertAlmostEqual(e["y"], 0.0, places=6)
        self.assertGreater(abs(e["x"]), 0.0)


class TestParsers(unittest.TestCase):
    def test_parse_tags(self):
        self.assertEqual(ccs.parse_tags("6,5,3"), {6, 5, 3})
        self.assertEqual(ccs.parse_tags("6;5"), {6, 5})
        self.assertIsNone(ccs.parse_tags(None))
        self.assertIsNone(ccs.parse_tags(""))

    def test_parse_xe_pose(self):
        d = ccs.parse_xe_pose("091023:0.090,-0.013,89.32;cam_center_204755.csv:0,0,180")
        self.assertEqual(d["091023"], (0.090, -0.013, 89.32))
        self.assertEqual(d["cam_center_204755.csv"], (0.0, 0.0, 180.0))
        self.assertIsNone(ccs.parse_xe_pose(None))
        with self.assertRaises(ValueError):
            ccs.parse_xe_pose("091023:0.1,0.2")

    def test_match_xe_pose_by_stamp_or_filename(self):
        row = {"file": "cam_center_091023.csv"}
        self.assertEqual(ccs.match_xe_pose(row, {"091023": (1, 2, 3)}), (1, 2, 3))
        self.assertEqual(ccs.match_xe_pose(row, {"cam_center_091023.csv": (1, 2, 3)}), (1, 2, 3))
        self.assertIsNone(ccs.match_xe_pose(row, {"205546": (1, 2, 3)}))
        self.assertIsNone(ccs.match_xe_pose(row, None))


if __name__ == "__main__":
    unittest.main()
