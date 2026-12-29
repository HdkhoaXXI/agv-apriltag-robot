"""Chuyển đổi toạ độ: pose tag giả -> pose xe, cho cả 4 tường. Chạy: cd pi_nav && python3 -m unittest discover -s tests"""
import math
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import geometry as geo                          # noqa: E402
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from navconfig import ConfigError, load_config, tag_R_from_yaw  # noqa: E402
from cauhinh import CO_DINH                               # noqa: E402

EXT = geo.Extrinsic(0.150, 0.0, 0.250)
# (id, x, y, yaw pháp tuyến độ) – bố trí GIẢ chỉ để thử hình học (bảng tag thật: REAL_TAGS bên dưới)
TAGS = [(0, 1.5, 0.75, 180), (1, 1.5, -0.75, 180), (2, 0.75, 1.5, -90), (3, -0.75, 1.5, -90),
        (4, -1.5, 0.75, 0), (5, -1.5, -0.75, 0), (6, 0.75, -1.5, 90), (7, -0.75, -1.5, 90)]
# Bảng tag thật: (id, x, y, z (m), yaw pháp tuyến vào phòng (độ), zt).
# Gốc mới 2026-11-14; ID0 -> ID6 (2026-11-17, đã gỡ 02/12).
# BẢNG TAG THEO SỐ THƯỚC 20/12/2026 (người dùng đo, ±10 mm, x/y/z = TÂM tag), phòng «Phòng thử thực tế»:
# giữ ID1–5 (lệch so với bảng cũ 2…20 mm), THAY ID7 (lệch 349 mm: x −210 -> −370, z 760 -> 450),
# THÊM ID8–11. ID10 / ID11 / ID9 / ID8 nằm THẤP (z 140…292 mm), thấp hơn camera (z 310).
# ID3 (−120; −1575) và ID9 (−525; −1575) nằm trên tường TRONG của phòng chữ L, KHÔNG phải tường bao −y
# (−2312): ghi đúng toạ độ thước, không chiếu lên mặt tường bao (người dùng chốt 20/12).
# ĐO THƯỚC 28/12/2026: sửa ID3, 7, 8, 9, 10, thêm ID12. ID8 dán trên cửa, lõm 30 mm so với tường (y 1830).
REAL_TAGS = [(7, -0.390, 1.800, 0.450, -90, [0, 1, 0]), (8, -1.000, 1.830, 0.230, -90, [0, 1, 0]),
             (1, -1.515, 1.000, 0.465, 0, [-1, 0, 0]), (2, -1.515, 0.000, 0.430, 0, [-1, 0, 0]),
             (11, -1.515, 0.500, 0.150, 0, [-1, 0, 0]), (3, -0.120, -1.575, 0.465, 90, [0, -1, 0]),
             (9, -0.525, -1.575, 0.290, 90, [0, -1, 0]), (4, 1.353, -0.553, 0.485, 180, [1, 0, 0]),
             (5, 1.353, 0.537, 0.482, 180, [1, 0, 0]), (10, 1.353, 0.011, 0.148, 180, [1, 0, 0]),
             (12, -1.515, -0.391, 0.360, 0, [-1, 0, 0])]


class TestHandComputed(unittest.TestCase):
    """Số tính tay, không qua mô hình thuận."""

    def check(self, t_c, n_c, tag, want):
        x, y, th, _ = geo.robot_pose_from_tag(t_c, n_c, EXT, tag[1], tag[2], math.radians(tag[3]))
        self.assertAlmostEqual(x, want[0], places=9)
        self.assertAlmostEqual(y, want[1], places=9)
        self.assertAlmostEqual(geo.wrap_pi(th - math.radians(want[2])), 0.0, places=9)

    def test_front_wall(self):      # xe (0; 0,75; 0°) nhìn thẳng ID6: tag cách camera 1,35 m trên trục quang
        self.check([0, 0, 1.35], [0, 0, -1], TAGS[0], (0, 0.75, 0))

    def test_left_wall(self):       # xe (0,75; 0; 90°) nhìn thẳng ID2
        self.check([0, 0, 1.35], [0, 0, -1], TAGS[2], (0.75, 0, 90))

    def test_back_wall(self):       # xe (0; 0,75; 180°) nhìn thẳng ID4
        self.check([0, 0, 1.35], [0, 0, -1], TAGS[4], (0, 0.75, 180))

    def test_right_wall(self):      # xe (0,75; 0; -90°) nhìn thẳng ID6
        self.check([0, 0, 1.35], [0, 0, -1], TAGS[6], (0.75, 0, -90))

    def test_tag_left_of_image(self):
        # xe (0; 0,5; 0°): ID6 ở y = 0,75 -> lệch TRÁI xe 0,25 m -> x camera = -0,25 (x camera sang phải)
        self.check([-0.25, 0, 1.35], [0, 0, -1], TAGS[0], (0, 0.5, 0))

    def test_robot_rotated(self):
        # xe (0; 0,75; +10°) (quay trái): tag ở hướng -10° so với trục quang; pháp tuyến quay tương ứng
        a = math.radians(10)
        # tâm tag trong hệ xe: Rz(-a)·(1,5; 0) = (1,5cos a; -1,5 sin a); trừ camera (0,15; 0)
        pb = np.array([1.5 * math.cos(a) - 0.15, -1.5 * math.sin(a)])
        t_c = [-pb[1], 0, pb[0]]
        n_b = np.array([-math.cos(a), math.sin(a)])       # Rz(-a)·(-1, 0)
        n_c = [-n_b[1], 0, n_b[0]]
        self.check(t_c, n_c, TAGS[0], (0, 0.75, 10))

    def test_normal_sign_irrelevant(self):
        self.check([0, 0, 1.35], [0, 0, 1], TAGS[0], (0, 0.75, 0))


class TestRoundTrip(unittest.TestCase):
    def test_all_walls_many_poses(self):
        rng = np.random.default_rng(1)
        for ext in (EXT, geo.Extrinsic(0.12, -0.03, 0.22, 1.5, -4.0, 3.0)):
            for tid, tx, ty, tyaw in TAGS:
                for _ in range(50):
                    robot = (rng.uniform(-1.2, 1.2), rng.uniform(-1.2, 1.2), rng.uniform(-math.pi, math.pi))
                    t_c, n_c = geo.observe_tag(robot, ext, (tx, ty, 0.25), math.radians(tyaw))
                    x, y, th, info = geo.robot_pose_from_tag(t_c, -n_c, ext, tx, ty, math.radians(tyaw))
                    self.assertAlmostEqual(x, robot[0], places=9, msg=f"tag {tid}")
                    self.assertAlmostEqual(y, robot[1], places=9, msg=f"tag {tid}")
                    self.assertAlmostEqual(geo.wrap_pi(th - robot[2]), 0.0, places=9, msg=f"tag {tid}")
                    self.assertAlmostEqual(info["p_b"][2], 0.25, places=9)

    def test_user_check_points(self):
        """4 điểm kiểm chứng của người dùng: tag nào trong tầm nhìn thì phải trả đúng pose."""
        for robot in [(0, 0, 0), (0.5, 0, 0), (0, 0, math.pi / 2), (-0.5, 0.5, math.pi)]:
            for tid, tx, ty, tyaw in TAGS:
                t_c, n_c = geo.observe_tag(robot, EXT, (tx, ty, 0.25), math.radians(tyaw))
                if t_c[2] <= 0:
                    continue
                x, y, th, _ = geo.robot_pose_from_tag(t_c, n_c, EXT, tx, ty, math.radians(tyaw))
                self.assertAlmostEqual(math.hypot(x - robot[0], y - robot[1]), 0.0, places=9)
                self.assertAlmostEqual(geo.wrap_pi(th - robot[2]), 0.0, places=9)


class TestFuseAndMisc(unittest.TestCase):
    def test_fuse_angle_wrap(self):
        x, y, th, spread = geo.fuse_poses([(0, 0, math.radians(179)), (0.2, 0, math.radians(-179))], [1, 1])
        self.assertAlmostEqual(x, 0.1)
        self.assertAlmostEqual(abs(math.degrees(th)), 180.0, places=6)
        self.assertAlmostEqual(spread, 0.1)

    def test_fuse_weights(self):
        x, _, _, _ = geo.fuse_poses([(0, 0, 0), (1, 0, 0)], [3, 1])
        self.assertAlmostEqual(x, 0.25)

    def test_view_angle(self):
        self.assertAlmostEqual(geo.view_angle_deg([0, 0, 2], [0, 0, -1]), 0.0, places=6)
        self.assertAlmostEqual(geo.view_angle_deg([0, 0, 2], [1, 0, -1]), 45.0, places=6)

    def test_default_config_valid(self):
        """CẤU HÌNH THẬT: bảng tag theo SỐ THƯỚC 20/12 và 28/12/2026, phòng «Phòng thử thực tế» (mã khung e9f8a8bc).

        20/12, 10 tag: giữ ID1–5 (lệch thước ≤ 20 mm), thay ID7 (lệch 349 mm), thêm ID8–11. Ghi theo TOẠ ĐỘ THƯỚC,
        không chiếu lên mặt tường bao ngoài: ID3 / ID9 nằm trên tường TRONG của phòng chữ L (y = −1575), cách
        tường bao −y (−2312) 737 mm – đó là hình học thật, không phải sai số."""
        cfg = load_config()                      # CẤU HÌNH THẬT
        self.assertEqual(sorted(cfg.tags), [1, 2, 3, 4, 5, 7, 8, 9, 10, 11, 12])
        self.assertEqual(cfg.image_size, (640, 480))
        self.assertEqual((cfg.map["x"], cfg.map["y"]), ((-1.51, 1.355), (-1.0, 1.2)))     # = config.h MAP_X/Y_*
        # Khung bao TƯỜNG của bản đồ đang dùng: 2877 × 4117 mm (phần chữ L nằm ở 5 hình cấm, không ở đây).
        self.assertEqual(cfg.map["room"], {"x": (-1.522, 1.355), "y": (-2.312, 1.805)})
        self.assertEqual(cfg.map["obstacles"], [])
        # extrinsic KHUNG V11 (đo thước + app 20/12/2026): x 143 mm, z 310 mm, pitch 0 (camera song song sàn).
        # Trước đó: 03/12 pitch −14,8 / z 0,285; 18/12 z 0,250. roll / yaw: 8 vị trí đo thước 28/12/2026.
        self.assertEqual(cfg.extrinsic.rpy_deg, (-0.45, 0.0, -1.1))
        # Ghi cứng CÓ CHỦ Ý: cả test này là bản sao các số ĐÃ DUYỆT trong apriltag.yaml để bắt thay đổi
        # vô tình (bảng tag, biên bản đồ cũng ghi cứng); đọc lại từ chính file đó sẽ thành so sánh rỗng.
        self.assertEqual(tuple(cfg.extrinsic.t), (0.143, 0.0, 0.310))
        self.assertFalse(cfg.in_walls(1.40, 0.0))                          # tường +x 1,355 m
        self.assertFalse(cfg.in_walls(0.0, -1.10))                         # biên tạm −y −1,0 m
        for tid, x, y, z, yaw_deg, zt in REAL_TAGS:
            t = cfg.tags[tid]
            self.assertAlmostEqual(t.size_m, 0.1685)
            self.assertEqual((t.x, t.y, t.z), (x, y, z))
            self.assertAlmostEqual(geo.wrap_pi(t.yaw - math.radians(yaw_deg)), 0.0)
            # R_map_tag: trực chuẩn, det = +1, yt chỉ xuống, zt đi vào tường, xt = yt × zt
            self.assertAlmostEqual(float(np.linalg.det(t.R)), 1.0)
            np.testing.assert_allclose(t.R.T @ t.R, np.eye(3), atol=1e-12)
            np.testing.assert_allclose(t.R[:, 1], [0, 0, -1], atol=1e-12)
            np.testing.assert_allclose(t.R[:, 2], zt, atol=1e-12)       # dòng yaw_deg: cos(90°) = 6e-17
            np.testing.assert_allclose(np.cross(t.R[:, 1], t.R[:, 2]), t.R[:, 0], atol=1e-12)
            # điểm trước mặt tag 0,3 m nằm trong phòng thật (ID3: (−0,11; −1,277) ngoài vùng chạy tạm)
            rx, ry = cfg.map["room"]["x"], cfg.map["room"]["y"]
            px, py = x + 0.3 * math.cos(t.yaw), y + 0.3 * math.sin(t.yaw)
            self.assertTrue(rx[0] <= px <= rx[1] and ry[0] <= py <= ry[1])
        self.assertFalse(cfg.in_obstacle(-1.0, -1.0))                      # không còn vật cản
        self.assertFalse(cfg.in_obstacle(0.0, 0.0))
        self.assertFalse(cfg.in_walls(0.0, 1.4))                       # vùng CHẠY vẫn dừng ở y 1,2

    def test_tag_axes_match_corner_model(self):
        """tag_corners_map (TL, TR, BR, BL) phải trùng ±xt / ±yt của R_map_tag."""
        for t in load_config(CO_DINH).tags.values():
            C = geo.tag_corners_map(t.x, t.y, t.z, t.yaw, t.size_m)
            np.testing.assert_allclose((C[1] - C[0]) / t.size_m, t.R[:, 0], atol=1e-12)     # TL -> TR = xt
            np.testing.assert_allclose((C[3] - C[0]) / t.size_m, t.R[:, 1], atol=1e-12)     # TL -> BL = yt

    def _load_modified(self, old, new):
        import tempfile
        with open(load_config(CO_DINH).path, encoding="utf-8") as fh:
            src = fh.read()
        self.assertIn(old, src)
        with tempfile.NamedTemporaryFile("w", suffix=".yaml", delete=False, encoding="utf-8") as fh:
            fh.write(src.replace(old, new))
        try:
            return load_config(fh.name)
        finally:
            os.unlink(fh.name)

    def test_config_rejects_outward_normal(self):       # ID6: đảo cả xt và zt (det vẫn +1) -> pháp tuyến ra ngoài
        with self.assertRaises(ConfigError) as cm:
            self._load_modified("xt: [ 1,  0, 0], yt: [0, 0, -1], zt: [ 0,  1, 0]",
                                "xt: [-1,  0, 0], yt: [0, 0, -1], zt: [ 0, -1, 0]")
        self.assertIn("RA NGOAI", str(cm.exception))

    def test_config_rejects_left_handed_axes(self):     # ID6: chỉ đảo xt -> det = -1
        with self.assertRaises(ConfigError) as cm:
            self._load_modified("xt: [ 1,  0, 0], yt: [0, 0, -1], zt: [ 0,  1, 0]",
                                "xt: [-1,  0, 0], yt: [0, 0, -1], zt: [ 0,  1, 0]")
        self.assertIn("det", str(cm.exception))

    def test_config_rejects_tag_outside_walls(self):    # ID6 ra ngoài phòng thật (room_y_max 1,208)
        with self.assertRaises(ConfigError) as cm:
            self._load_modified("y_mm:  1208", "y_mm:  1500")
        self.assertIn("ngoai tuong", str(cm.exception))

    def test_config_rejects_tag_outside_room_without_room(self):   # bỏ room_y_min -> ID3 (y −1,577) ngoài biên tạm −1,0
        with self.assertRaises(ConfigError) as cm:
            self._load_modified("  room_y_min_m: -1.577        # TƯỜNG THẬT (đo lại 2026-11-19, khớp số 2026-11-13)\n", "")
        self.assertIn("tag 3", str(cm.exception))

    def test_config_rejects_room_smaller_than_map(self):
        with self.assertRaises(ConfigError) as cm:
            self._load_modified("room_y_min_m: -1.577", "room_y_min_m: -0.900")
        self.assertIn("room_", str(cm.exception))

    # --- khai hướng tag bằng MỘT góc yaw (yaw_deg) thay cho 3 vector xt/yt/zt ---
    TAG4 = "x_mm:  1355, y_mm:  -575, z_mm: 465, xt: [ 0, -1, 0], yt: [0, 0, -1], zt: [ 1,  0, 0]"
    TAG6 = "y_mm:  1208, z_mm: 470,   xt: [ 1,  0, 0], yt: [0, 0, -1], zt: [ 0,  1, 0]"

    def test_yaw_deg_matches_axis_vectors_for_all_tags(self):
        """yaw_deg 0 / 90 / 180 / −90 phải sinh R TRÙNG HỆT vector xt/yt/zt của 6 tag thật (khoá chiều dấu)."""
        huong = {1: 0.0, 2: 0.0, 3: 90.0, 4: 180.0, 5: 180.0, 6: -90.0}     # pháp tuyến vào phòng
        tags = load_config(CO_DINH).tags
        self.assertEqual(sorted(tags), sorted(huong))
        for tid, yaw_deg in huong.items():
            with self.subTest(tag=tid):
                np.testing.assert_allclose(tags[tid].R, tag_R_from_yaw(yaw_deg), atol=1e-12)
                self.assertAlmostEqual(geo.wrap_pi(tags[tid].yaw - math.radians(yaw_deg)), 0.0, places=9)

    def test_yaw_deg_arbitrary_angle_equals_vector_form(self):
        """ID4 (tường +x) khai yaw_deg = 179,5 -> nạp đạt, yaw đúng và R trùng cách khai bằng vector."""
        cfg = self._load_modified(self.TAG4, "x_mm:  1355, y_mm:  -575, z_mm: 465, yaw_deg: 179.5")
        self.assertAlmostEqual(math.degrees(cfg.tags[4].yaw), 179.5, places=9)
        yaw = math.radians(179.5)
        zt = [-math.cos(yaw), -math.sin(yaw), 0.0]
        xt = list(np.cross([0.0, 0.0, -1.0], zt))
        cfg2 = self._load_modified(
            self.TAG4, "x_mm:  1355, y_mm:  -575, z_mm: 465, xt: [%.12f, %.12f, 0], yt: [0, 0, -1], "
                       "zt: [%.12f, %.12f, 0]" % (xt[0], xt[1], zt[0], zt[1]))
        np.testing.assert_allclose(cfg.tags[4].R, cfg2.tags[4].R, atol=1e-11)

    def test_yaw_deg_negative_arbitrary_angle(self):
        """ID6 (tường +y, pháp tuyến về −y) khai yaw_deg = −90,4 -> nạp đạt, pháp tuyến vẫn chỉ vào phòng."""
        cfg = self._load_modified(self.TAG6, "y_mm:  1208, z_mm: 470,   yaw_deg: -90.4")
        t = cfg.tags[6]
        self.assertAlmostEqual(math.degrees(t.yaw), -90.4, places=9)
        self.assertLess(t.y + 0.3 * math.sin(t.yaw), t.y)           # điểm trước mặt tag nằm phía trong phòng
        self.assertAlmostEqual(abs(t.R[2, 2]), 0.0, places=12)      # zt vẫn nằm ngang (tag dán đứng)

    def test_config_rejects_yaw_deg_with_vectors(self):
        """Khai cả yaw_deg lẫn xt/yt/zt -> lỗi 'khai trung' (không đoán bên nào thắng)."""
        with self.assertRaises(ConfigError) as cm:
            self._load_modified(self.TAG4, "x_mm:  1355, y_mm:  -575, z_mm: 465, yaw_deg: 180, "
                                           "xt: [ 0, -1, 0], yt: [0, 0, -1], zt: [ 1,  0, 0]")
        self.assertIn("khai trung", str(cm.exception))

    def test_config_rejects_yaw_deg_outward_normal(self):
        """ID4 trên tường +x khai yaw_deg = 0 -> pháp tuyến chỉ RA NGOÀI phòng, cổng cũ vẫn bắt được."""
        with self.assertRaises(ConfigError) as cm:
            self._load_modified(self.TAG4, "x_mm:  1355, y_mm:  -575, z_mm: 465, yaw_deg: 0")
        self.assertIn("RA NGOAI", str(cm.exception))


if __name__ == "__main__":
    unittest.main()
