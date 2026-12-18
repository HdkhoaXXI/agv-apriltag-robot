# -*- coding: utf-8 -*-
"""Bản 1.7.0: KHÔNG còn ngưỡng tin cậy khi gửi POSE; bộ lọc thô (mép khung, cạnh tag, tầm) chặn đúng.

KHÔNG chạm phần cứng: PoseSender dựng với reader=False, socket giả, esp.sock trong thư mục tạm."""
import json
import math
import os
import shutil
import sys
import tempfile
import unittest

import cv2

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

import localize                                                   # noqa: E402
import nohw                                                       # noqa: E402
from cauhinh import CO_DINH                                       # noqa: E402
from localize import Localizer, PoseSender, predict               # noqa: E402
from navconfig import load_config                                 # noqa: E402
from test_pipeline import HAVE_ARUCO, K, render                   # noqa: E402

nohw.install()


class FakeSock:
    def __init__(self, sender):
        self.sender, self.sent = sender, []

    def sendall(self, b):
        self.sent.append(b)
        self.sender.replies[self.sender.seq] = "ACK"

    def close(self):
        pass


class TestKhongNguongTinCay(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        cfg = nohw.safe_send_cfg(load_config(CO_DINH).send, self.tmp)
        self.s = PoseSender(cfg, still_check=False, reader=False)
        self.s.sock = FakeSock(self.s)

    def tearDown(self):
        self.s.close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_tin_cay_thap_van_gui_va_ghi_thong_tin(self):
        out = self.s.send(0.1, 0.2, 0.0, 0.02, [(2, 0.8912), (5, 1.2)])
        self.assertIn("-> ACK", out)
        self.assertEqual(len(self.s.sock.sent), 1)
        with open(os.path.join(self.tmp, localize.POSE_INFO_NAME)) as fh:
            d = json.load(fh)["pose"]
        self.assertEqual((d[-1]["seq"], d[-1]["conf"], d[-1]["tags"]), (self.s.seq, 0.02, [[2, 0.891], [5, 1.2]]))
        self.assertEqual((d[-1]["x_mm"], d[-1]["y_mm"], d[-1]["yaw_deg"]), (100, 200, 0.0))

    def test_xe_dang_chay_van_khong_gui(self):
        self.s.still_check = True
        self.s.odo = (localize.time.monotonic(), 120, 0)
        self.assertIn("dang chay", self.s.send(0, 0, 0, 0.9))
        self.assertEqual(self.s.sock.sent, [])

    def test_chi_giu_vai_pose_gan_nhat(self):
        for _ in range(localize.POSE_INFO_KEEP + 3):
            self.s.last_send = 0.0
            self.s.send(0, 0, 0, 0.5)
        self.assertEqual(len(self.s.recent), localize.POSE_INFO_KEEP)


@unittest.skipUnless(HAVE_ARUCO, "can cv2.aruco de ve tag")
class TestLocTho(unittest.TestCase):
    ROBOT = (0.0, 0.0, math.pi / 2)                # ID6 trên tường +y, cách ~1,1 m

    def run_with(self, lenient=False, **filters):
        cfg = load_config(CO_DINH)
        cfg.filters.update(filters)
        res = Localizer(cfg, camera_matrix=K).process_undistorted(render(cfg, self.ROBOT), lenient=lenient)
        self.assertEqual(len(res["tags"]), 1)
        return res, res["tags"][0]

    def test_mac_dinh(self):
        f = load_config(CO_DINH).filters
        self.assertEqual((f["min_dist_m"], f["max_dist_m"], f["min_edge_px"], f["min_border_px"]),
                         (0.40, 1.75, 40, 2))
        res, o = self.run_with()
        self.assertNotIn("reject", o)
        self.assertIsNotNone(res["pose"])
        self.assertGreater(o["side_px"], 40)

    def test_tung_bo_loc_chan_dung(self):
        _, o = self.run_with()
        for kw, ly_do in (({"max_dist_m": o["d"] - 0.05}, "xa"), ({"min_dist_m": o["d"] + 0.05}, "gan"),
                          ({"min_edge_px": o["side_px"] + 2}, "nho"), ({"min_border_px": o["edge_px"] + 2}, "cat_mep")):
            with self.subTest(ly_do=ly_do):
                res, bad = self.run_with(**kw)
                self.assertEqual(bad["reject"], ly_do)
                self.assertIsNone(res["pose"])

    def test_lenient_giu_nhu_cu(self):
        _, o = self.run_with(lenient=True, max_dist_m=0.5, min_edge_px=500, min_border_px=500)
        self.assertNotIn("reject", o)

    def test_pnp_hong(self):
        goc = cv2.solvePnPGeneric
        cv2.solvePnPGeneric = lambda *a, **kw: (1, [[float("nan")] * 3], [[0.0, 0.0, float("nan")]], [0.0])
        try:
            _, o = self.run_with()
        finally:
            cv2.solvePnPGeneric = goc
        self.assertEqual(o["reject"], "pnp")

    def test_du_doan_cung_tam(self):
        cfg = load_config(CO_DINH)
        self.assertEqual(predict(cfg, K, self.ROBOT)[0], [6])
        cfg.filters["max_dist_m"] = 0.8
        self.assertEqual(predict(cfg, K, self.ROBOT)[0], [])


class TestPhongXe(unittest.TestCase):
    """Phòng nạp kèm (1.7.0): pose trong phòng xe báo được nhận dù ngoài map.x/y."""

    def test_nghe_evt_room(self):
        cfg = load_config(CO_DINH)
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        gui = nohw.safe_send_cfg(cfg.send, tmp)
        s = PoseSender(gui, reader=False, on_room=cfg.dat_phong_xe)
        x = cfg.map["x"][1] + 2.0

        def khung(ma):
            than = "EVT,1,ROOM,lon,%s,-1510,8490,-1000,5000,0" % ma
            cs = 0
            for c in than.encode():
                cs ^= c
            s._khung(("$%s*%02X" % (than, cs)).encode())

        self.assertFalse(cfg.in_walls(x, 0.0))
        khung("deadbeef")
        self.assertTrue(cfg.in_walls(x, 0.0) and cfg.in_walls(cfg.map["x"][0], cfg.map["y"][0]))
        self.assertFalse(cfg.in_walls(9.0, 0.0))
        khung("00000000")                                    # firmware không có phòng nạp kèm
        self.assertFalse(cfg.in_walls(x, 0.0))


if __name__ == "__main__":
    unittest.main()
