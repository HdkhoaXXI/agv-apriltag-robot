"""Test ô KIỂM CHỨNG của tagview (2026-11-22): Δx, Δy, |Δ|, Δyaw + 3 tiêu chí ĐẠT, và ghi
data/<ngày>/verify_<HHMMSS>.csv (không ghi đè). Không chạm camera, không ghi apriltag.yaml."""
import csv
import math
import os
import shutil
import sys
import tempfile
import time
import unittest

PI_NAV = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(PI_NAV, "tagview"))
import verify                                                  # noqa: E402

POSE = {"x": 0.250, "y": -0.300, "yaw": 90.0}                  # pose localize (m, độ)
DIAG = {"pose": POSE, "conf": 0.80, "rms": 1.23, "sig_mm": 12, "sig_deg": 0.8,
        "tags": [{"id": 6, "accepted": True}, {"id": 3, "accepted": True}, {"id": 1, "accepted": False}]}


class TestCompare(unittest.TestCase):
    def test_delta_and_pass(self):
        r = verify.compare((0.240, -0.310, 89.0), POSE, 0.80)
        self.assertEqual((r["dx_mm"], r["dy_mm"]), (10.0, 10.0))
        self.assertAlmostEqual(r["d_mm"], round(math.hypot(10, 10), 1), places=1)
        self.assertEqual(r["dyaw_deg"], 1.0)
        self.assertTrue(r["ok"])
        self.assertEqual(r["fail"], [])
        self.assertEqual((r["tol_mm"], r["tol_deg"], r["conf_min"]), (50.0, 3.0, 0.5))

    def test_edges_pass(self):
        """Biên: |Δ| = 50 mm, |Δyaw| = 3°, conf = 0,5 vẫn ĐẠT."""
        r = verify.compare((0.200, -0.300, 87.0), POSE, 0.5)
        self.assertEqual((r["d_mm"], r["dyaw_deg"]), (50.0, 3.0))
        self.assertTrue(r["ok"], r["fail"])

    def test_fail_reasons_name_the_criterion(self):
        r = verify.compare((0.180, -0.300, 90.0), POSE, 0.8)        # lệch 70 mm
        self.assertFalse(r["ok"])
        self.assertEqual(len(r["fail"]), 1)
        self.assertIn("|Δ|", r["fail"][0])
        self.assertIn("70,0 mm > 50 mm", r["fail"][0])
        r = verify.compare((0.250, -0.300, 80.0), POSE, 0.8)        # lệch 10°
        self.assertEqual(len(r["fail"]), 1)
        self.assertIn("|Δyaw| 10,00° > 3°", r["fail"][0])
        r = verify.compare((0.250, -0.300, 90.0), POSE, 0.30)       # conf thấp
        self.assertEqual(r["fail"], ["conf 0,30 < 0,50"])
        r = verify.compare((0.100, -0.100, 60.0), POSE, 0.1)        # trượt cả 3
        self.assertEqual(len(r["fail"]), 3)
        self.assertIsNone(verify.compare((0.25, -0.3, 90.0), POSE, None)["conf"])
        self.assertFalse(verify.compare((0.25, -0.3, 90.0), POSE, None)["ok"])

    def test_yaw_wraps(self):
        r = verify.compare((0.250, -0.300, 179.0), {"x": 0.250, "y": -0.300, "yaw": -179.0}, 0.9)
        self.assertEqual(r["dyaw_deg"], 2.0)
        self.assertTrue(r["ok"])

    def test_missing_data(self):
        self.assertIsNone(verify.compare(None, POSE, 0.8))
        self.assertIsNone(verify.compare((0, 0, 0), None, 0.8))
        self.assertIsNone(verify.compare((0, 0, 0), {}, 0.8))
        self.assertIsNone(verify.compare((0, 0), POSE, 0.8))


class TestWrite(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def row(self, real=(0.240, -0.310, 89.0)):
        r = verify.compare(real, POSE, DIAG["conf"])
        return verify.row_from(real, DIAG, r)

    def test_row_fields(self):
        row = self.row()
        self.assertEqual(sorted(row), sorted(verify.FIELDS))
        self.assertEqual((row["that_x_mm"], row["that_y_mm"], row["that_yaw_deg"]), (240.0, -310.0, 89.0))
        self.assertEqual((row["loc_x_mm"], row["loc_y_mm"], row["loc_yaw_deg"]), (250.0, -300.0, 90.0))
        self.assertEqual(row["tag_dung"], "6 3")                   # chỉ tag ĐƯỢC NHẬN
        self.assertEqual((row["conf"], row["rms_px"], row["sig_mm"], row["sig_deg"]), (0.8, 1.23, 12, 0.8))
        self.assertEqual(row["dat"], 1)
        self.assertEqual(row["ly_do"], "")

    def test_write_never_overwrites(self):
        now = time.localtime(time.mktime((2026, 11, 22, 14, 30, 5, 0, 0, -1)))
        p1 = verify.write_row(self.dir, self.row(), now=now)
        self.assertEqual(os.path.basename(p1), "verify_143005.csv")
        p2 = verify.write_row(self.dir, self.row((0.100, -0.100, 60.0)), now=now)
        self.assertEqual(os.path.basename(p2), "verify_143005_2.csv")
        p3 = verify.write_row(self.dir, self.row(), now=now)
        self.assertEqual(os.path.basename(p3), "verify_143005_3.csv")
        with open(p1, encoding="utf-8") as fh:
            rows = list(csv.DictReader(fh))
        self.assertEqual(len(rows), 1)
        self.assertEqual(list(rows[0]), verify.FIELDS)
        self.assertEqual(rows[0]["dat"], "1")
        with open(p2, encoding="utf-8") as fh:
            r2 = list(csv.DictReader(fh))[0]
        self.assertEqual(r2["dat"], "0")
        self.assertIn("|Δ|", r2["ly_do"])


class TestApi(unittest.TestCase):
    def test_api_write_and_diag(self):
        try:
            import app as tv
        except ImportError as e:
            self.skipTest(str(e))
        tmp = tempfile.mkdtemp()
        old = (tv.S.diag, tv.S.robot, tv.S.data_root)
        tv.S.diag, tv.S.robot, tv.S.data_root = DIAG, (0.240, -0.310, math.radians(89.0)), tmp
        tv.S.t_diag = time.monotonic()                          # khung mới (Live bật) – ghi mới được nhận
        try:
            c = tv.app.test_client()
            r, real, _ = tv._verify_now()
            self.assertTrue(r["ok"], r)
            self.assertAlmostEqual(real[2], 89.0, places=6)
            j = c.post("/api/verify/write", json={}).get_json()
            self.assertTrue(j["ok"], j)
            self.assertTrue(os.path.basename(j["file"]).startswith("verify_"))
            self.assertTrue(os.path.exists(j["file"]))
            tv.S.robot = None                                  # chưa nhập vị trí thật -> từ chối
            self.assertEqual(c.post("/api/verify/write", json={}).status_code, 400)
            self.assertIsNone(tv._verify_now()[0])
            tv.S.robot, tv.S.diag = (0.0, 0.0, 0.0), {"pose": None, "conf": None, "tags": []}
            self.assertEqual(c.post("/api/verify/write", json={}).status_code, 400)
        finally:
            tv.S.diag, tv.S.robot, tv.S.data_root = old
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
