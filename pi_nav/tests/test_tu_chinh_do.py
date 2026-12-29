# -*- coding: utf-8 -*-
"""Hàm đo của tự chỉnh camera (`app._tc_do`) trên ảnh tổng hợp có tag thật: đúng pipeline localize, bỏ khung cũ hơn mốc ổn định."""
import math
import os
import sys
import time
import unittest

import numpy as np

from tests.cauhinh import CO_DINH
from tests.test_pipeline import HAVE_ARUCO, render
from tests.test_tu_chinh import nap_app

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import calib_session                    # noqa: E402
import tu_chinh                         # noqa: E402
from localize import Localizer, SourceError   # noqa: E402
from navconfig import load_config       # noqa: E402

K = np.array([[743.75, 0, 322.72], [0, 744.98, 244.17], [0, 0, 1.0]])


class DocGia:
    """MjpegReader giả: 0,3 s đầu còn khung CŨ (đen), sau đó mới là ảnh sau khi đổi control."""
    error = ""

    def __init__(self, cu, moi):
        self.t0, self.cu, self.moi, self.seq = time.monotonic(), cu, moi, 0

    def wait_new(self, last_seq, timeout):
        time.sleep(0.02)
        self.seq += 1
        t = time.monotonic()
        return (self.cu if t - self.t0 < 0.3 else self.moi), self.seq, t


@unittest.skipUnless(HAVE_ARUCO, "khong co cv2.aruco")
class TestDoKhung(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import cv2
        cls.tv = nap_app()
        cls.cfg = load_config(CO_DINH)
        cls.loc = calib_session.identity_remap(Localizer(cls.cfg, camera_matrix=K))
        nen = lambda a: cv2.imencode(".png", a)[1].tobytes()             # noqa: E731 – không mất chất lượng như JPEG
        cls.co, cls.khong = nen(render(cls.cfg, (0.0, 0.0, math.radians(-15)))), nen(np.zeros((480, 640), np.uint8))

    def setUp(self):
        S = self.tv.S
        cu = {n: getattr(S, n) for n in ("reader", "sim", "cfg", "calib_loc")}
        self.addCleanup(lambda: vars(S).update(cu))
        S.sim, S.cfg, S.calib_loc = None, self.cfg, self.loc

    def test_do_khung_moi(self):
        self.tv.S.reader = DocGia(self.khong, self.co)
        dem = []
        m = self.tv._tc_do(10, lambda: dem.append(1))
        self.assertEqual(m["so_khung"], 10)
        self.assertGreaterEqual(m["so_tag"], 1.0)                        # không lẫn khung đen cũ
        self.assertGreater(m["margin"], 30)
        self.assertLess(m["rung_mm"], 1.0)                               # cùng một ảnh: không rung
        self.assertGreater(m["fps"], 5)
        self.assertGreaterEqual(len(dem), 10)                            # kiểm điều kiện xe giữa các khung

    def test_do_sang_vung_tag_gom_ca_vien_trang(self):
        a = np.full((200, 200), 100, np.uint8)
        a[50:150, 50:150] = 250                                          # ô trắng quanh tag
        a[60:140, 60:140] = 0                                            # viền đen trở vào: 80 px
        goc = [(60, 60), (140, 60), (140, 140), (60, 140)]
        self.assertAlmostEqual(self.tv.tagdiag.sang_vung_tag(a, [goc]), 250 * 0.36, delta=4)
        self.assertIsNone(self.tv.tagdiag.sang_vung_tag(a, []))
        self.tv.S.reader = DocGia(self.khong, self.co)
        self.assertGreater(self.tv._tc_do(3, lambda: None)["sang_tag"], 60)

    def test_dung_som_va_tach_thoi_gian_tung_khau(self):
        self.tv.S.reader = DocGia(self.khong, self.co)
        goc = self.loc.detector
        m = self.tv._tc_do(10, lambda: None, lambda ks: len(ks) == 4)
        self.assertEqual(m["so_khung"], 4)
        self.assertIs(self.loc.detector, goc)                            # bộ dò được trả lại nguyên vẹn
        g = m["gio_ms"]
        self.assertGreaterEqual(g["cho"], 1000 * tu_chinh.ON_DINH_S - 1)
        self.assertGreater(min(g["giai"], g["pose"]), 0)
        self.assertGreaterEqual(min(g["lay"], g["khac"]), 0)

    def test_khong_thay_tag_thi_bo_som(self):
        self.tv.S.reader = DocGia(self.khong, self.khong)
        m = self.tv._tc_do(10, lambda: None)
        self.assertEqual((m["so_khung"], m["so_tag"], round(m["toi_pt"])), (3, 0, 100))

    def test_mat_luong_anh(self):
        self.tv.S.reader = type("R", (), {"error": "camlive HTTP 503", "wait_new": lambda s, q, t: (None, 0, 0.0)})()
        cu, tu_chinh.CHO_KHUNG_S = tu_chinh.CHO_KHUNG_S, 0.2
        self.addCleanup(setattr, tu_chinh, "CHO_KHUNG_S", cu)
        with self.assertRaisesRegex(SourceError, "503"):
            self.tv._tc_do(10, lambda: None)

    def test_giu_anh_khong_chong_voi_chup_mau(self):
        S = self.tv.S
        self.addCleanup(setattr, S, "capturing", S.capturing)
        S.capturing = True
        self.assertIn("đang chụp mẫu", self.tv._tc_giu(True))
        self.tv._tc_giu(False)
        self.assertEqual((self.tv._tc_giu(True), S.capturing), ("", True))


if __name__ == "__main__":
    unittest.main()
