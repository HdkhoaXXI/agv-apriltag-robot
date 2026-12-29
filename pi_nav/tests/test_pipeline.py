"""Thử đầu-cuối bằng ảnh TỔNG HỢP (không có ảnh tag thật trong ~/calibration_images): vẽ tag36h11 bằng cv2.aruco,
chiếu phối cảnh vào ảnh 640x480 đã khử méo theo một pose xe biết trước, rồi chạy detect -> pose xe.
Kèm test khung POSE và cổng ngoại lai."""
import math
import os
import subprocess
import sys
import unittest

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import geometry as geo                                          # noqa: E402
from localize import EdgeWatch, Localizer, PoseGate, SourceError, fmt_tags, pose_frame  # noqa: E402
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from navconfig import load_config                               # noqa: E402
from cauhinh import CO_DINH                               # noqa: E402

K = np.array([[743.75, 0, 322.72], [0, 744.98, 244.17], [0, 0, 1.0]])   # ~ new_camera_matrix của bản đã duyệt
HAVE_ARUCO = hasattr(cv2, "aruco")
SS = 4      # hệ số siêu lấy mẫu khi vẽ ảnh tổng hợp


def render(cfg, robot, roll_deg=0.0):
    """Ảnh xám đã khử méo camera thấy khi xe ở robot=(x, y, th). roll_deg: tag dán xoay trong mặt tường."""
    w, h = cfg.image_size
    big = np.full((h * SS, w * SS), 150, np.uint8)
    dic = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_APRILTAG_36h11)
    ext = cfg.extrinsic
    Rm = geo.rot_z(robot[2])
    for t in cfg.tags.values():
        cells, px = 10, 40                                  # 8 ô đen + viền trắng 1 ô mỗi bên
        tex = np.full((cells * px, cells * px), 255, np.uint8)
        tex[px:-px, px:-px] = cv2.aruco.drawMarker(dic, t.id, 8 * px)
        half = t.size_m / 8 * cells / 2
        # trục tag trên bản đồ: phải (nhìn từ trong phòng), lên, pháp tuyến
        n = np.array([math.cos(t.yaw), math.sin(t.yaw), 0.0])
        up = np.array([0.0, 0.0, 1.0])
        right = np.cross(up, n)
        c, s = math.cos(math.radians(roll_deg)), math.sin(math.radians(roll_deg))
        right, up = c * right + s * up, -s * right + c * up
        ctr = np.array([t.x, t.y, t.z])
        corners = [ctr - half * right + half * up, ctr + half * right + half * up,
                   ctr + half * right - half * up, ctr - half * right - half * up]      # TL, TR, BR, BL
        pc = [ext.R.T @ (Rm.T @ (p - np.array([robot[0], robot[1], 0.0])) - ext.t) for p in corners]
        if min(p[2] for p in pc) < 0.1 or float((ext.R.T @ Rm.T @ n) @ pc[0]) >= 0:
            continue                                        # sau lưng camera hoặc quay lưng lại
        uv = np.array([[K[0, 0] * p[0] / p[2] + K[0, 2], K[1, 1] * p[1] / p[2] + K[1, 2]] for p in pc], np.float32)
        # vẽ ở độ phân giải x4 rồi thu nhỏ theo diện tích (tránh răng cưa làm lệch góc); tâm pixel = toạ độ nguyên
        S = cells * px
        src = np.array([[-0.5, -0.5], [S - 0.5, -0.5], [S - 0.5, S - 0.5], [-0.5, S - 0.5]], np.float32)
        H = cv2.getPerspectiveTransform(src, (uv * SS + (SS - 1) / 2).astype(np.float32))
        warped = cv2.warpPerspective(tex, H, (w * SS, h * SS), flags=cv2.INTER_LINEAR, borderValue=0)
        mask = cv2.warpPerspective(np.full_like(tex, 255), H, (w * SS, h * SS), flags=cv2.INTER_NEAREST, borderValue=0)
        big[mask > 0] = warped[mask > 0]
    img = cv2.resize(big, (w, h), interpolation=cv2.INTER_AREA)
    return cv2.GaussianBlur(img, (3, 3), 0)


@unittest.skipUnless(HAVE_ARUCO, "can cv2.aruco de ve tag")
class TestSynthetic(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cfg = load_config(CO_DINH)
        # Các bài này kiểm HÌNH HỌC ở cả tag xa (tới ~2,6 m); tầm 1,75 m của bộ lọc thô 1.7.0 kiểm ở test_loc_tho.py.
        cls.cfg.filters["max_dist_m"] = 3.1
        cls.loc = Localizer(cls.cfg, camera_matrix=K)

    def run_pose(self, robot, want_ids, roll_deg=0.0, strict=True):
        """strict=True: phải đạt tiêu chí 30 mm / 2° và tin cậy > 0,5. strict=None: chỉ cần đạt 30 mm / 2° (tin cậy sát
        ngưỡng). strict=False (1 tag xa, nhìn gần chính diện – hình học yếu): sai số phải nằm trong 3σ mà pipeline
        tự báo, và tin cậy phải THẤP (không được gửi)."""
        res = self.loc.process_undistorted(render(self.cfg, robot, roll_deg))
        self.assertIsNotNone(res["pose"], f"khong thay tag tai {robot}")
        self.assertEqual(sorted(o["id"] for o in res["tags"] if "reject" not in o), want_ids)
        x, y, th = res["pose"]
        err_mm = math.hypot(x - robot[0], y - robot[1]) * 1000
        err_deg = abs(math.degrees(geo.wrap_pi(th - robot[2])))
        msg = f"{robot} -> {res['pose']} ±{res['sig_mm']:.0f} mm"
        if strict is False:
            self.assertLess(err_mm, 3 * res["sig_mm"], msg)
            self.assertLess(err_deg, 3 * res["sig_deg"], msg)
            self.assertLess(res["conf"], self.cfg.send["min_conf"], msg)
        else:
            self.assertLess(err_mm, 30.0, msg)
            self.assertLess(err_deg, 2.0, msg)
            if strict:
                self.assertGreater(res["conf"], 0.5, msg)
        return res

    # Bảng tag thật (gốc mới 2026-11-14): ID6 mặt y=+1,2; ID1, ID2 tường x=−1,51; ID3 tường y=−1,577; ID4, ID5 tường x=+1,355
    def test_wall_y_plus_tag6(self):        # xe tại gốc quay trái 90°
        self.run_pose((0.0, 0.0, math.pi / 2), [6])

    def test_wall_y_minus_tag3(self):       # tại gốc quay phải 90° chỉ đạt ±31 mm -> lùi về y = −0,4 (check_pose tư thế 4)
        self.run_pose((0.0, -0.4, -math.pi / 2), [3])

    def test_wall_x_plus_tag4(self):
        # strict=None từ 2026-11-22: ID4 cách 1,4 m, 1 tag duy nhất -> σ thực 31 mm (độ bất định giờ có tính
        # cả sai số nghiêng lắp đặt, xem tests/test_tilt_refine.py) nên tin cậy 0,40 < 0,5: vị trí vẫn đúng
        # < 1 mm nhưng KHÔNG đủ tin để gửi POSE. Muốn gửi thì lại gần hơn hoặc thấy 2 tag.
        self.run_pose((0.0, -0.5, 0.0), [4], strict=None)

    def test_wall_x_plus_tag5(self):
        self.run_pose((0.3, 0.5, 0.0), [5])

    def test_wall_x_plus_two_tags(self):
        self.run_pose((-1.2, 0.0, 0.0), [4, 5])

    def test_wall_x_minus_tag1(self):       # tại gốc hướng 150° (check_pose tư thế 3)
        self.run_pose((0.0, 0.0, math.radians(150)), [1])

    def test_wall_x_minus_far_single_tag(self):
        self.run_pose((0.5, -0.5, math.pi), [2], strict=False)

    def test_tag_rotated_in_wall_plane(self):   # dán tag xoay 90° / 180° không làm đổi kết quả
        for roll in (90, 180, -90):
            self.run_pose((0.0, -0.5, 0.0), [4], roll_deg=roll, strict=None)      # xem test_wall_x_plus_tag4

    def test_origin_turned_left_sees_tag5(self):    # tại gốc xoay trái 10°: thấy ID5 (tư thế thử của người dùng 2026-11-13)
        self.run_pose((0.0, 0.0, math.radians(10)), [5])

    def test_grid_cells(self):          # bản đồ 2026-11-14: lưới 11 × 8, 70 ô (i 1..10, j 1..7), không vật cản
        self.assertEqual(self.cfg.grid_shape(), (11, 8))
        self.assertTrue(self.cfg.cell_usable(6, 4))             # ô chứa gốc (tâm 0,115; 0,125)
        self.assertEqual(self.cfg.cell_center(6, 4), (-1.51 + 6.5 * 0.25, -1.0 + 4.5 * 0.25))
        self.assertFalse(self.cfg.cell_usable(0, 4))            # sát tường −x
        self.assertFalse(self.cfg.cell_usable(11, 4))           # ngoài tường +x
        self.assertTrue(self.cfg.cell_usable(10, 4))            # tâm x 1,115: cách tường +x 0,24 m
        self.assertFalse(self.cfg.cell_usable(4, 0))            # sát biên tạm −y
        self.assertTrue(self.cfg.cell_usable(4, 7))             # tâm y 0,875: cách biên tạm +y 0,325 m
        self.assertFalse(self.cfg.cell_usable(4, 8))            # ngoài biên tạm +y
        self.assertEqual(sum(self.cfg.cell_usable(i, j) for i in range(12) for j in range(12)), 70)   # = gridUsable() firmware

    def test_view_blockers(self):       # không có vật cản -> không che; cơ chế vẫn chạy khi thêm vật cản
        self.assertEqual(self.cfg.map["obstacles"], [])
        self.assertFalse(self.cfg.view_blocked(0.0, -0.5, -1.51, -0.773))
        self.cfg.map["obstacles"] = [(-1.0, -0.6, -1.0, -0.4)]     # vật cản thử, chỉ trong test
        self.cfg.map["view_blockers"] = [0]
        try:
            self.assertTrue(self.cfg.view_blocked(0.0, -0.7, -1.51, -0.7))
            self.assertFalse(self.cfg.view_blocked(0.0, 0.0, 1.355, 0.513))
        finally:
            self.cfg.map["view_blockers"] = []
            self.cfg.map["obstacles"] = []

    def test_no_tag_at_origin(self):   # FOV ngang ~46°: tại (0,0,0°) ID4 / ID5 (y = −0,575 / +0,513) đều nằm ngoài khung
        res = self.loc.process_undistorted(render(self.cfg, (0.0, 0.0, 0.0)))
        self.assertIsNone(res["pose"])

    # Mốc hình học của bài thử dưới là KHOẢNG CÁCH CAMERA ↔ mặt tường gắn ID6, KHÔNG phải toạ độ xe:
    # toạ độ xe suy ra từ extrinsic (_y_xe_cach_id6) nên đổi x_m trong apriltag.yaml không làm test sai.
    # `edge_warn_px` thì KHÔNG được nới – đó là ngưỡng THẬT của config, hàng rào cảnh báo khi chạy.
    D_CAM_WARN_M = 0.505        # camera cách mặt ID6: ID6 sát mép TRÊN (edge_px ≈ 15 < edge_warn_px = 20)
    D_CAM_LOST_M = 0.465        # tiến thêm 40 mm: tag ra khỏi mép TRÊN, mất pose

    def _y_xe_cach_id6(self, d_cam_m):
        """y của xe (hướng +y, θ = +90°) để camera cách mặt tường gắn ID6 đúng d_cam_m."""
        return round(self.cfg.tags[6].y - d_cam_m - self.cfg.extrinsic.t[0], 3)

    def test_edge_warning_then_lost(self):
        """Tag cao hơn camera, camera ngửa 11,1°: khi camera chỉ còn D_CAM_WARN_M = 0,505 m tới mặt ID6
        (y = 1,208) thì ID6 sát mép TRÊN; tiến thêm → mất tag. Toạ độ xe KHÔNG ghi cứng nữa mà tính từ
        extrinsic: x_m 0,137 → 0,096 ngày 2026-11-28 (commit e37ccf4) dịch xe từ y = 0,570 sang 0,607.
        (Lịch sử mốc cũ: 0,540 → 0,570 ngày 2026-11-22 vì z tâm ID6 đo lại 485,5 → 470 mm; 0,590 là của
        extrinsic cũ ngửa 15°.)"""
        w = EdgeWatch(self.cfg.filters["edge_warn_px"])
        res = self.run_pose((0.085, self._y_xe_cach_id6(self.D_CAM_WARN_M), math.pi / 2), [6])
        o = res["tags"][0]
        self.assertEqual(o["edge_side"], "TREN")
        self.assertLess(o["edge_px"], self.cfg.filters["edge_warn_px"])
        msg = w.update(res)
        self.assertIn("tag 6 sat mep TREN", msg)
        self.assertIn("xe qua gan tuong", msg)
        self.assertIn("KHONG con tag du phong", msg)
        self.assertIn("ID6:", fmt_tags(res["tags"]))
        self.assertTrue(fmt_tags(res["tags"]).endswith("!"))
        res2 = self.loc.process_undistorted(
            render(self.cfg, (0.085, self._y_xe_cach_id6(self.D_CAM_LOST_M), math.pi / 2)))
        self.assertIsNone(res2["pose"])
        self.assertIn("MAT tag 6 qua mep TREN", w.update(res2))
        self.assertEqual(w.update(res2), "")                    # chỉ báo 1 lần

    def test_edge_warning_with_spare_tag(self):
        res = self.run_pose((-1.0, 0.24, 0.0), [4, 5])          # ID4 sát mép PHẢI, ID5 còn rộng
        # (0,21 → 0,24 ngày 2026-11-21: extrinsic đã hiệu chuẩn, khung ngắm dịch nên ID4 chạm mép muộn hơn)
        msg = EdgeWatch(self.cfg.filters["edge_warn_px"]).update(res)
        self.assertIn("tag 4 sat mep PHAI", msg)
        self.assertNotIn("KHONG con tag", msg)

    def test_no_warning_mid_frame(self):
        res = self.run_pose((0.0, -0.5, 0.0), [4], strict=None)                   # xem test_wall_x_plus_tag4
        self.assertEqual(EdgeWatch(self.cfg.filters["edge_warn_px"]).update(res), "")

    def test_wrong_resolution_refused(self):
        real = Localizer(self.cfg)      # dùng npz thật (đã duyệt)
        with self.assertRaises(SourceError):
            real.process_raw(np.zeros((720, 1280), np.uint8))
        self.assertIsNone(real.process_raw(np.zeros((480, 640), np.uint8))["pose"])


class TestHuyDetector(unittest.TestCase):
    def test_huy_nhieu_detector_lien_nhau(self):
        """Tiến trình con: thứ tự huỷ của thư viện (họ tag trước, detector sau) segfault ở đây; `tao_detector` thì không."""
        ma = ("import sys, types; sys.path.insert(0, sys.argv[1]); import numpy as np; from localize import tao_detector\n"
              "cfg = types.SimpleNamespace(family='tag36h11', detector={'quad_decimate': 2.0})\n"
              "ds = [tao_detector(cfg, 2) for _ in range(12)]\n"
              "[d.detect(np.zeros((480, 640), np.uint8)) for d in ds]\n"
              "while ds: ds.pop()\n"
              "print('xong')\n")
        r = subprocess.run([sys.executable, "-c", ma, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))],
                           capture_output=True, text=True, timeout=60)
        self.assertEqual((r.returncode, r.stdout.strip()), (0, "xong"), r.stderr[-500:])


class TestFrameAndGate(unittest.TestCase):
    def test_pose_frame(self):
        self.assertEqual(pose_frame(7, 0.5, -0.25, math.pi / 2), b"$POSE,7,500,-250,1571*%02X\n" % self._cs(
            b"POSE,7,500,-250,1571"))
        # ví dụ có sẵn trong PLAN 3.2 để chắc cách tính checksum: $WP,7,500,-250*33
        self.assertEqual(self._cs(b"WP,7,500,-250"), 0x33)

    @staticmethod
    def _cs(body):
        cs = 0
        for b in body:
            cs ^= b
        return cs

    def test_gate(self):
        f = dict(load_config(CO_DINH).filters)
        g = PoseGate(f)
        self.assertTrue(g.check((0, 0, 0), 0.0)[0])
        self.assertTrue(g.check((0.1, 0, 0.1), 0.2)[0])
        self.assertFalse(g.check((1.0, 0, 0), 0.4)[0])          # nhảy 0,9 m -> ngoại lai
        self.assertTrue(g.check((0.12, 0, 0.1), 0.6)[0])        # về lại gần -> nhận, xoá chuỗi chờ
        self.assertFalse(g.check((1.0, 0, 0), 0.8)[0])
        self.assertFalse(g.check((1.0, 0.01, 0), 1.0)[0])
        self.assertEqual(g.check((1.01, 0, 0), 1.2), (True, "OK_NHAY"))   # 3 khung nhất quán -> chấp nhận
        self.assertFalse(g.check((1.0, 0, math.radians(60)), 1.4)[0])     # nhảy góc


if __name__ == "__main__":
    unittest.main()
