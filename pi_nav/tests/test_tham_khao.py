# -*- coding: utf-8 -*-
"""Pose tham khảo (nút "Lấy từ camera"): tính từ tag bị loại vì xa, chỉ ghi tệp, KHÔNG BAO GIỜ gửi. Ảnh tổng hợp, sender giả."""
import io
import json
import math
import os
import re
import sys
import tempfile
import types
import unittest
from contextlib import redirect_stdout
from unittest import mock

import cv2

from tests.cauhinh import CO_DINH
from tests.test_pipeline import HAVE_ARUCO, K, render

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import localize                         # noqa: E402
import tham_khao                        # noqa: E402
from navconfig import load_config       # noqa: E402

REPO = os.path.dirname(os.path.dirname(HERE))
XA = (-1.2, 0.0, 0.0)                   # ID4, ID5 trên tường x = +1,355: cách ~2,4 m


@unittest.skipUnless(HAVE_ARUCO, "khong co cv2.aruco")
class TestTinh(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cfg = load_config(CO_DINH)
        cls.loc = localize.Localizer(cls.cfg, camera_matrix=K)
        cls.anh = render(cls.cfg, XA)

    def setUp(self):
        self.res = self.loc.process_undistorted(self.anh)

    def tinh(self, **kw):
        return tham_khao.tinh(self.cfg, self.loc.K, self.res, **kw)

    def test_tag_xa_van_bi_loai_nhung_co_tham_khao(self):
        self.assertEqual({o["id"]: o.get("reject") for o in self.res["tags"]}, {4: "xa", 5: "xa"})
        self.assertIsNone(self.res["pose"])                              # cổng lọc của agv-loc không đổi
        p = self.tinh()
        self.assertLess(math.hypot(p["x_mm"] / 1000 - XA[0], p["y_mm"] / 1000 - XA[1]), 0.10)
        self.assertLess(abs(p["yaw_deg"]), 4)
        self.assertEqual([t[0] for t in p["tags"]], [4, 5])
        self.assertIsNone(self.res["pose"])

    def test_loai_khac_khong_duoc_dung(self):
        for ma in ("hamming", "cat_mep", "margin", "nho", "gan", "reproj", "do_cao", "nghi_doi", "ngoai_chon"):
            for o in self.res["tags"]:
                o["reject"] = ma
            self.assertIsNone(self.tinh(), ma)
        for ma in tham_khao.LOAI_DUNG:
            for o in self.res["tags"]:
                o["reject"] = ma
            self.assertIsNotNone(self.tinh(), ma)

    def test_tag_nghi_doi_va_do_cao_sai_bi_bo(self):
        self.assertEqual([t[0] for t in self.tinh(nghi_doi={4})["tags"]], [5])
        for o in self.res["tags"]:
            o["dz"] = 0.6
        self.assertIsNone(self.tinh())

    def test_da_co_pose_thi_khong_tinh(self):
        self.res["pose"] = (0.0, 0.0, 0.0)
        self.assertIsNone(self.tinh())


@unittest.skipUnless(HAVE_ARUCO, "khong co cv2.aruco")
class TestKhongTuGui(unittest.TestCase):
    """Chạy vòng main() thật của localize với --send, chỉ thay nguồn ảnh và bộ gửi."""

    def chay(self, robot):
        with tempfile.TemporaryDirectory() as d:
            cfg = load_config(CO_DINH)
            cfg.send["sock"] = os.path.join(d, "e.sock")
            goc = localize.Localizer
            anh, gui = cv2.cvtColor(render(cfg, robot), cv2.COLOR_GRAY2BGR), []
            sender = types.SimpleNamespace(still_check=True, ly_do_khong_gui=lambda now=None: "", close=lambda: None,
                                           send=lambda *a, **k: gui.append(a) or "GUI gia")
            nguon = types.SimpleNamespace(check=lambda: None, read=lambda: (anh, "ok"))

            def loc_gia(c):
                lc = goc(c, camera_matrix=K)
                lc.map1, lc.map2 = cv2.initUndistortRectifyMap(K, None, None, K, lc.size, cv2.CV_16SC2)
                return lc
            with mock.patch.object(localize, "load_config", return_value=cfg), \
                 mock.patch.object(localize, "Localizer", side_effect=loc_gia), \
                 mock.patch.object(localize, "CamliveSource", side_effect=lambda *a: nguon), \
                 mock.patch.object(localize, "PoseSender", side_effect=lambda *a, **k: sender), \
                 mock.patch.object(localize, "mem_mb", return_value=(100.0, 1000.0)), \
                 mock.patch.object(sys, "argv", ["localize.py", "--send", "--frames", "4", "--fps", "10"]), \
                 redirect_stdout(io.StringIO()):
                self.assertEqual(localize.main(), 0)
            with open(os.path.join(d, tham_khao.TEP), encoding="utf-8") as fh:
                return gui, json.load(fh), tham_khao.doc(d)

    def test_pose_tham_khao_khong_bao_gio_duoc_gui_tu_dong(self):
        gui, d, (p, _ly) = self.chay(XA)
        self.assertEqual(gui, [])
        self.assertEqual([t[0] for t in d["pose"]["tags"]], [4, 5])
        self.assertRegex(p["chu"], r"^ID4 2,\d\d m, ID5 2,\d\d m$")

    def test_pose_dat_chuan_van_gui_nhu_cu(self):
        gui, d, _ = self.chay((0.3, 0.5, 0.0))
        self.assertEqual((len(gui), d["pose"]), (4, None))

    def test_ma_nguon_khong_co_duong_gui(self):
        with open(os.path.join(REPO, "pi_nav", "tham_khao.py"), encoding="utf-8") as fh:
            ma = fh.read()
        self.assertFalse(re.findall(r"^\s*(?:import|from)\s+(?:socket|agvlink|localize)|\.send\w*\(", ma, re.M))
        for ten in ("esp_ctl.py", "ctl_lotrinh.py", "ctl_watch.py", "cho_pose.py", "tu_ne.py", "quet_tag.py"):
            with open(os.path.join(REPO, "pi_map", ten), encoding="utf-8") as fh:
                self.assertNotRegex(fh.read(), r"tham_khao|pose_tk", ten)


class TestGhi(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.d, self.t = t.name, 1000.0
        self.g = tham_khao.Ghi(self.d, gio=lambda: self.t)

    def khung(self, tags, pose=None):
        loc = types.SimpleNamespace(cfg=None, K=None, theo=types.SimpleNamespace(nghi_doi=lambda: set()))
        with mock.patch.object(tham_khao, "tinh", return_value=pose):
            self.g.khung(loc, {"tags": tags, "pose": None})
        return tham_khao.doc(self.d, self.t)

    def test_khung_chap_chon_khong_lam_mat_pose_va_giu_ban_nhieu_tag(self):
        p = lambda *ids: {"x_mm": len(ids), "y_mm": 0, "yaw_deg": 0.0, "tags": [[i, 2.4] for i in ids]}  # noqa: E731
        self.assertEqual(self.khung([], p(2, 11))[0]["x_mm"], 2)
        self.t += 1
        self.assertEqual(self.khung([], p(11))[0]["x_mm"], 2)            # 1 s sau chỉ còn một tag: giữ bản hai tag
        self.t += 1.5
        self.assertEqual(self.khung([], p(11))[0]["x_mm"], 1)
        self.t += 3
        self.assertIsNotNone(self.khung([])[0])
        self.t += 3
        self.assertEqual(self.khung([]), (None, "không thấy tag nào"))   # quá 5 s

    def test_ngung_va_tep_cu(self):
        self.g.ngung("xe dang chay")
        self.assertIn("xe đang chạy", tham_khao.doc(self.d, self.t)[1])
        self.assertEqual(tham_khao.doc(self.d, self.t + 6), (None, "agv-loc không chạy"))
        self.assertIn("agv-loc không chạy", tham_khao.doc(self.d + "/khong", 0)[1])


if __name__ == "__main__":
    unittest.main()
