"""Test phần không cần camera của tagview: tách khung MJPEG, chiếu trục, pose camera, lý do loại tag, phơi sáng."""
import math
import os
import random
import sys
import unittest

import cv2
import numpy as np

PI_NAV = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PI_NAV)
sys.path.insert(0, os.path.join(PI_NAV, "tagview"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import geometry as geo                                    # noqa: E402
import tagdiag                                            # noqa: E402
from mjpeg import MjpegParser                             # noqa: E402
from navconfig import load_config                         # noqa: E402
from cauhinh import CO_DINH                               # noqa: E402

K = np.array([[743.75, 0, 322.72], [0, 744.98, 244.17], [0, 0, 1.0]])


def fake_jpeg(n, fill=b"\x11"):
    return b"\xff\xd8" + fill * n + b"\xff\xd9"


def part(jpg, with_len=True):
    h = b"--frame\r\nContent-Type: image/jpeg\r\n"
    if with_len:
        h += b"Content-Length: %d\r\n" % len(jpg)
    return h + b"\r\n" + jpg + b"\r\n"


class TestMjpeg(unittest.TestCase):
    def test_content_length_random_chunks(self):
        frames = [fake_jpeg(100 + 37 * k) for k in range(5)]
        # khung chứa chuỗi giống EOI và "\r\n\r\n" bên trong -> phải dựa Content-Length, không cắt sai
        frames.append(b"\xff\xd8" + b"ab\xff\xd9cd\r\n\r\nxx" + b"\xff\xd9")
        stream = b"".join(part(f) for f in frames)
        rnd = random.Random(1)
        p, got, i = MjpegParser(), [], 0
        while i < len(stream):
            n = rnd.randint(1, 50)
            got += p.feed(stream[i:i + n])
            i += n
        self.assertEqual(got, frames)

    def test_no_content_length_uses_soi_eoi(self):
        frames = [fake_jpeg(50), fake_jpeg(80, b"\x22")]
        p = MjpegParser()
        got = p.feed(b"".join(part(f, with_len=False) for f in frames))
        self.assertEqual(got, frames)

    def test_partial_then_complete(self):
        f = fake_jpeg(300)
        s = part(f)
        p = MjpegParser()
        self.assertEqual(p.feed(s[:120]), [])
        self.assertEqual(p.feed(s[120:]), [f])

    def test_bad_part_skipped(self):
        good = fake_jpeg(40)
        bad = b"not a jpeg at all"
        p = MjpegParser()
        self.assertEqual(p.feed(part(bad) + part(good)), [good])
        self.assertEqual(p.dropped, 1)


class TestAxes(unittest.TestCase):
    def test_axes_projection(self):
        uv = tagdiag.axes_uv(K, np.zeros(3), np.array([0.0, 0.0, 1.0]), 0.1)
        np.testing.assert_allclose(uv[0], [K[0, 2], K[1, 2]], atol=1e-6)
        np.testing.assert_allclose(uv[1], [K[0, 2] + K[0, 0] * 0.1, K[1, 2]], atol=1e-6)     # x -> phải
        np.testing.assert_allclose(uv[2], [K[0, 2], K[1, 2] + K[1, 1] * 0.1], atol=1e-6)     # y -> xuống
        np.testing.assert_allclose(uv[3], [K[0, 2], K[1, 2]], atol=1e-6)                     # z dọc trục quang
        uv = tagdiag.axes_uv(K, np.zeros(3), np.array([0.05, 0.0, 1.0]), 0.1)
        self.assertAlmostEqual(uv[3][0], K[0, 2] + K[0, 0] * 0.05 / 1.1, places=6)


class TestCameraPose(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cfg = load_config(CO_DINH)

    def test_rpy_roundtrip(self):
        for rpy in [(0, 0, 0), (1.5, -15, 3), (-2, 10, -40)]:
            got = tagdiag.rpy_from_R(geo.base_cam_rotation(*rpy))
            np.testing.assert_allclose(got, rpy, atol=1e-9)

    def test_camera_from_tag_matches_truth(self):
        ext = geo.Extrinsic(0.155, 0.01, 0.28, 0.5, -15.0, 2.0)
        for tid, robot in [(4, (0.0, -0.2, math.radians(-20))), (6, (0.2, 0.0, math.radians(95)))]:
            t = self.cfg.tags[tid]
            C = geo.tag_corners_map(t.x, t.y, t.z, t.yaw, t.size_m)                # TL, TR, BR, BL
            uv, z = geo.project_points(robot, ext, K, C)
            self.assertTrue(np.all(z > 0))
            cam = tagdiag.camera_pose_from_tag(uv, t, K)
            want = tagdiag.camera_pose_from_robot(robot, ext)
            for k in "xyz":
                self.assertAlmostEqual(cam[k], want[k], delta=1e-4, msg=(tid, k))
            for k in ("roll", "pitch", "yaw"):
                self.assertAlmostEqual(cam[k], want[k], delta=0.01, msg=(tid, k))
            ex = tagdiag.implied_extrinsic(cam, robot)                               # -> đúng extrinsic đã dùng
            np.testing.assert_allclose([ex["x"], ex["y"], ex["z"]], ext.t, atol=1e-4)
            np.testing.assert_allclose([ex["roll"], ex["pitch"], ex["yaw"]], ext.rpy_deg, atol=0.01)


class TestReasons(unittest.TestCase):
    F = {"max_hamming": 0, "min_margin": 30, "max_view_deg": 60, "max_dist_per_size": 18.0, "max_reproj_px": 2.0,
         "min_dist_m": 0.4, "max_dist_m": 5.0, "min_edge_px": 40, "min_border_px": 2,
         "max_dz_m": 0.2, "joint_max_rms_px": 8.0, "tag_disagree_mm": 200}

    class T:
        size_m = 0.1685

    def base(self, **kw):
        o = {"id": 4, "margin": 50.0, "hamming": 0, "reproj": 0.3, "d": 1.0, "view": 10.0, "dz": 0.01,
             "order": [0, 1, 2, 3]}
        o.update(kw)
        return o

    def test_each_code_has_numbers(self):
        cases = {"margin": ({"margin": 22.4}, "22.4"), "hamming": ({"hamming": 1}, "1 > 0"),
                 "nghieng": ({"view": 71.0}, "71.0° > 60"), "xa": ({"d": 3.5}, "3.50 m > 3.03"),
                 "do_cao": ({"dz": -0.31}, "-310 mm"), "reproj": ({"reproj": 2.7}, "2.70 > 2.0"),
                 "khong_khop": ({"reject_rms": 9.1, "reject_rms_max": 8.0}, "9.10 > 8.0")}
        for code, (kw, frag) in cases.items():
            short, full = tagdiag.reason_text(self.base(reject=code, **kw), self.F, self.T)
            self.assertEqual(short, tagdiag.REASON_LABEL[code])
            self.assertIn(frag, full, code)
        for code in ("ngoai_tuong", "lech_nhom", "xoay_45", "pnp", "id_la"):
            short, full = tagdiag.reason_text(self.base(reject=code), self.F, self.T)
            self.assertTrue(short and full, code)
        self.assertEqual(tagdiag.reason_text(self.base(), self.F, self.T), ("", ""))

    def test_labels_requested(self):
        """Nhãn người dùng yêu cầu: margin thấp / hamming / view_deg vượt / dist vượt / ngoài tường / lệch cao / rms lớn."""
        lab = tagdiag.REASON_LABEL
        self.assertEqual([lab[k] for k in ("margin", "hamming", "nghieng", "xa", "ngoai_tuong", "do_cao", "khong_khop")],
                         ["margin thap", "hamming", "view_deg vuot", "dist vuot", "ngoai tuong", "lech cao", "rms lon"])

    def test_all_violations(self):
        o = self.base(margin=20.0, view=65.0, dz=0.5, order=None)
        self.assertEqual(tagdiag.all_violations(o, self.F, self.T), ["margin", "nghieng", "do_cao", "xoay_45"])
        self.assertEqual(tagdiag.all_violations(self.base(), self.F, self.T), [])


class TestExposure(unittest.TestCase):
    def test_stats_and_region(self):
        g = np.full((100, 100), 128, np.uint8)
        g[:10, :] = 255
        g[-5:, :] = 0
        s = tagdiag.exposure_stats(g)
        self.assertAlmostEqual(s["sat"], 0.10)
        self.assertAlmostEqual(s["dark"], 0.05)
        uv = np.array([[40, 40], [60, 40], [60, 60], [40, 60]], float)
        r = tagdiag.region_stats(g, uv)
        self.assertEqual(r["sat"], 0.0)
        self.assertIn("TƯƠNG PHẢN THẤP", r["warn"])                 # vùng phẳng 128
        g[30:50, 30:70] = 255
        g[50:70, 30:70] = 20
        r = tagdiag.region_stats(g, uv)
        self.assertIn("CHÁY", r["warn"])
        self.assertNotIn("TƯƠNG PHẢN", r["warn"])
        self.assertIsNone(tagdiag.region_box(np.array([[-50, -50], [-40, -50], [-40, -40], [-50, -40]], float), g.shape))


try:
    from test_pipeline import HAVE_ARUCO, render
except Exception:                                          # noqa: BLE001
    HAVE_ARUCO = False


@unittest.skipUnless(HAVE_ARUCO, "can cv2.aruco de ve tag")
class TestAnalyzeSynthetic(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from localize import Localizer
        cls.cfg = load_config(CO_DINH)
        cls.loc = Localizer(cls.cfg, camera_matrix=K)

    def test_accepted_and_margin_reject(self):
        robot = (0.0, 0.0, math.radians(-15))
        img = render(self.cfg, robot)
        und, d = tagdiag.analyze(self.loc, self.cfg, img, undistorted=True, robot=robot)
        self.assertEqual([(t["id"], t["accepted"]) for t in d["tags"]], [(4, True)])
        t = d["tags"][0]
        self.assertEqual(len(t["axes"]), 4)
        self.assertAlmostEqual(t["camera"]["pitch"], self.cfg.extrinsic.rpy_deg[1], delta=0.5)
        self.assertAlmostEqual(t["extr"]["x"], self.cfg.extrinsic.t[0], delta=0.02)
        self.assertEqual([p["id"] for p in d["predicted"]], [4])
        out = tagdiag.draw_overlay(und, d)
        self.assertEqual(out.shape, (*und.shape, 3))
        dark = (0.15 * img + 20).astype(np.uint8)                # tương phản thấp -> margin thấp
        _, d2 = tagdiag.analyze(self.loc, self.cfg, dark, undistorted=True)
        self.assertEqual(len(d2["tags"]), 1)
        self.assertEqual(d2["tags"][0]["reject"], "margin")
        self.assertIn("< 30", d2["tags"][0]["reason"])
        self.assertIsNone(d2["pose"])

    def test_same_result_as_localize(self):
        """tagview không có bộ lọc riêng: kết quả nhận / loại trùng localize.process_undistorted."""
        for robot in [(0.0, -0.3, math.radians(-90)), (-0.4, 0.3, math.radians(15))]:
            img = render(self.cfg, robot)
            res = self.loc.process_undistorted(img, lenient=True)
            _, d = tagdiag.analyze(self.loc, self.cfg, img, undistorted=True)
            self.assertEqual([(o["id"], o.get("reject")) for o in res["tags"]],
                             [(t["id"], t["reject"]) for t in d["tags"]])


class TestApp(unittest.TestCase):
    def test_parse_robot_and_api(self):
        try:
            import app as tv
        except ImportError as e:                           # thiếu flask
            self.skipTest(str(e))
        self.assertIsNone(tv.parse_robot(" "))
        x, y, th = tv.parse_robot("0.25, -0.3 90")
        self.assertEqual((x, y), (0.25, -0.3))
        self.assertAlmostEqual(th, math.pi / 2)
        with self.assertRaises(ValueError):
            tv.parse_robot("1 2")
        c = tv.app.test_client()
        self.assertEqual(c.get("/api/diag").status_code, 200)
        self.assertEqual(c.post("/api/opts", json={"robot": "1 2"}).status_code, 400)
        self.assertEqual(c.post("/api/opts", json={"robot": "0 0 0", "show_sat": False}).status_code, 200)
        self.assertFalse(tv.S.show_sat)
        self.assertEqual(c.post("/api/opts", json={"robot": ""}).status_code, 200)
        self.assertIsNone(tv.S.robot)


if __name__ == "__main__":
    unittest.main()
