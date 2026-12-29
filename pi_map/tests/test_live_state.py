# -*- coding: utf-8 -*-
"""Test lớp trạng thái LIVE (`live_state.LiveState`): gom khung → ảnh chụp cho trang."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "pi_link"))

import esp_frames
import live_state
from agvlink import protocol


class Clock:
    """Đồng hồ giả: test điều khiển thời gian (vệt, tuổi khung)."""

    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


class Base(unittest.TestCase):
    def setUp(self):
        self.clk = Clock()
        self.st = live_state.LiveState(clock=self.clk)

    def feed(self, cmd, *f):
        self.st.apply(esp_frames.parse_line(protocol.build(cmd, *f)))


class TestPoseTrail(Base):
    def test_odo_cho_pose_va_vet(self):
        self.feed("ODO", 100, 0, 0, 0, 0, 0)
        self.clk.t += 0.05
        self.feed("ODO", 150, 50, 10, 100, 120, 0)
        s = self.st.snapshot(trail_s=10)
        self.assertEqual((s["pose"]["x_mm"], s["pose"]["y_mm"]), (50.0, 10.0))
        self.assertEqual(s["pose"]["v_mm_s"], 120.0)
        self.assertEqual(s["trail"], [[0.0, 0.0], [50.0, 10.0]])
        self.assertAlmostEqual(s["pose"]["age_s"], 0.0, places=3)

    def test_vet_cat_theo_n_giay(self):
        for k in range(10):
            self.feed("ODO", k * 100, k * 10, 0, 0, 0, 0)
            self.clk.t += 1.0
        s = self.st.snapshot(trail_s=3)
        self.assertEqual([p[0] for p in s["trail"]], [70.0, 80.0, 90.0])
        self.assertEqual(len(self.st.snapshot(trail_s=100)["trail"]), 10)

    def test_vet_khong_vuot_tran(self):
        self.st.apply({"kind": "ODO", "x_mm": 0.0, "y_mm": 0.0})
        self.clk.t += live_state.TRAIL_MAX_S + 10
        self.feed("ODO", 1, 5, 5, 0, 0, 0)
        self.assertEqual(self.st.snapshot(trail_s=live_state.TRAIL_MAX_S)["trail"], [[5.0, 5.0]])

    def test_xoa_vet(self):
        self.feed("ODO", 1, 1, 1, 0, 0, 0)
        self.st.clear_trail()
        s = self.st.snapshot()
        self.assertEqual(s["trail"], [])
        self.assertIsNotNone(s["pose"])          # xoá vệt KHÔNG xoá pose

    def test_tuoi_khung(self):
        self.assertIsNone(self.st.snapshot()["frame_age_s"])
        self.feed("ODO", 1, 0, 0, 0, 0, 0)
        self.clk.t += 1.5
        self.assertAlmostEqual(self.st.snapshot()["frame_age_s"], 1.5, places=2)


class TestTrangThai(Base):
    def test_sta_va_pause(self):
        self.feed("STA", 1, "RUN", 1, 5, 0, 0, 3)
        self.feed("EVT", 2, "PAUSE", "TOF", 1)
        self.feed("STA", 3, "PAUSE", 1, 5, 0, 0, 3)
        s = self.st.snapshot()
        self.assertEqual(s["sta"]["mode"], "PAUSE")
        self.assertEqual(s["pause_why"], "TOF")
        self.assertEqual(s["sta"]["path_len"], 5)
        self.feed("STA", 4, "IDLE", -1, 0, 0, 0, 3)
        self.assertEqual(self.st.snapshot()["pause_why"], "")    # IDLE xoá lý do cũ

    def test_doi_che_do_sinh_su_kien(self):
        self.feed("STA", 1, "READY", 0, 5, 0, 0, 2)
        self.feed("STA", 2, "RUN", 0, 5, 0, 0, 2)
        texts = [e["text"] for e in self.st.snapshot()["events"]]
        self.assertIn("READY → RUN", texts)

    def test_pin(self):
        self.feed("PWR", 1, 3870, "", "")
        self.assertEqual(self.st.snapshot()["batt"]["mv"], 3870)
        self.feed("PWR", 2, "", "", "")          # khung rỗng không xoá giá trị cũ
        self.assertEqual(self.st.snapshot()["batt"]["mv"], 3870)

    def test_pin_3s_truong_thu_5(self):
        self.feed("PWR", 1, 3870, 900, 10800, 11900)
        b = self.st.snapshot()["batt"]
        self.assertEqual((b["mv"], b["mv3s"], b["cur_ma"]), (3870, 11900, 900))
        # mất INA219: 3 trường sau rỗng -> giữ pin 1S, KHÔNG ghi 0 cho pin 3S
        self.feed("PWR", 2, 3860, "", "", "")
        b = self.st.snapshot()["batt"]
        self.assertEqual(b["mv"], 3860)
        self.assertNotIn("mv3s", b)

    def test_tof_khong_co_so_do(self):
        s = self.st.snapshot()
        self.assertIsNone(s["tof"]["mm"])
        self.feed("EVT", 1, "TOF_FAIL")
        self.assertIsNotNone(self.st.snapshot()["tof"]["fail_age_s"])

    def test_client_va_link_do_app_gan(self):
        s = self.st.snapshot(link={"connected": False, "loi": "x"})
        self.assertFalse(s["link"]["connected"])


class TestDuongDi(Base):
    def test_node_dich_va_dich_cuoi(self):
        self.feed("CSV", "META", "NAV", "B", 2036.0, 2044.0, .9, .4, .02, 120.0, 60000, 5, "MAP",
                  "865/125", 165.0)
        self.feed("EVT", 10, "NODE", 1, 7, 4, 12)
        self.feed("EVT", 20, "NODE", 2, 8, 4, 15)
        self.feed("CSV", "NAV", 100, 410, 2, 1.5, "DRIVE", 2, 615, 125, 31, 29)
        s = self.st.snapshot()
        self.assertEqual([(n["idx"], n["i"], n["j"]) for n in s["nodes"]], [(1, 7, 4), (2, 8, 4)])
        self.assertEqual((s["goal"]["x_mm"], s["goal"]["y_mm"]), (865.0, 125.0))
        self.assertEqual((s["target"]["x_mm"], s["target"]["y_mm"]), (615.0, 125.0))
        self.assertEqual(s["phase"], "DRIVE")

    def test_luot_chay_moi_xoa_node_cu(self):
        self.feed("EVT", 10, "NODE", 1, 7, 4, 12)
        self.feed("CSV", "META", "NAV", "B", 0, 0, 0, 0, 0, 120.0, 1, 5, "MAP", "100/0", 165.0)
        self.assertEqual(self.st.snapshot()["nodes"], [])

    def test_path_done(self):
        self.feed("EVT", 30, "PATH_DONE", 860, 130, 20, 29)
        d = self.st.snapshot()["done"]
        self.assertEqual((d["x_mm"], d["y_mm"], d["err_mm"]), (860, 130, 29))

    def test_boot_xoa_luot_cu(self):
        self.feed("EVT", 10, "NODE", 1, 7, 4, 12)
        self.feed("CSV", "META", "NAV", "B", 0, 0, 0, 0, 0, 120.0, 1, 5, "MAP", "100/0", 165.0)
        self.feed("BOOT", 1, "0.9", "NEW", 31, 1, "MAP")
        s = self.st.snapshot()
        self.assertEqual(s["nodes"], [])
        self.assertIsNone(s["goal"])
        self.assertEqual(s["boot"]["board"], "NEW")


class TestPoseFix(Base):
    def test_fix_lay_vi_tri_tu_pose_hien_tai(self):
        self.feed("ODO", 1, 300, 10, 0, 0, 0)
        self.feed("EVT", 2, "POSE_FIX", 11, -4, 9, "BLEND")
        f = self.st.snapshot()["fixes"][0]
        self.assertEqual((f["kind"], f["x_mm"], f["y_mm"]), ("BLEND", 300.0, 10.0))
        self.assertEqual((f["dx_mm"], f["dy_mm"], f["dth_mrad"]), (11, -4, 9))

    def test_cac_kieu_va_jump(self):
        self.feed("ODO", 1, 0, 0, 0, 0, 0)
        for k in ("SET", "HOLD"):
            self.feed("EVT", 2, "POSE_FIX", 1, 1, 1, k)
        self.feed("EVT", 3, "POSE_JUMP", 200, 5, 300, 2)
        kinds = [f["kind"] for f in self.st.snapshot()["fixes"]]
        self.assertEqual(kinds, ["SET", "HOLD", "JUMP"])

    def test_gioi_han_so_fix(self):
        self.feed("ODO", 1, 0, 0, 0, 0, 0)
        for k in range(live_state.FIXES_MAX + 5):
            self.feed("EVT", 2, "POSE_FIX", k, 0, 0, "SET")
        self.assertEqual(len(self.st.snapshot()["fixes"]), live_state.FIXES_MAX)


class TestSuKien(Base):
    def test_nak_la_su_kien_do(self):
        self.feed("NAK", 1234, "POSE", "RANGE")
        e = self.st.snapshot()["events"][0]
        self.assertTrue(e["bad"])
        self.assertIn("NAK POSE RANGE", e["text"])

    def test_giu_20_su_kien_moi_nhat_truoc(self):
        for k in range(live_state.EVENTS_MAX + 7):
            self.feed("LOG", k, f"dong {k}")
        ev = self.st.snapshot()["events"]
        self.assertEqual(len(ev), live_state.EVENTS_MAX)
        self.assertIn(f"dong {live_state.EVENTS_MAX + 6}", ev[0]["text"])      # mới nhất ở đầu

    def test_su_kien_an_toan_do(self):
        for cmd in (("EVT", 1, "LIMIT", "L"), ("EVT", 2, "BATT_CRIT", 3290), ("EVT", 3, "PI_LOST")):
            self.feed(*cmd)
        self.assertTrue(all(e["bad"] for e in self.st.snapshot()["events"]))

    def test_cau_bao_pin(self):
        for ma, mv, chu in (("LOWBAT", 3390, "1S yếu"), ("BATT_CRIT", 3201, "PIN 1S CẠN"),
                            ("BAT3S_LOW", 10403, "3S yếu"), ("BAT3S_CRIT", 9103, "PIN 3S CẠN")):
            for so, mong in (((mv,), f"{chu} ({mv} mV)"), ((), chu), (("",), chu)):
                with self.subTest(ma=ma, so=so):
                    self.feed("EVT", 1, ma, *so)
                    self.assertEqual(self.st.snapshot()["events"][0]["text"], mong)

    def test_csv_end_abort_la_do(self):
        self.feed("CSV", "END", "NAV", "ABORT")
        self.assertTrue(self.st.snapshot()["events"][0]["bad"])
        self.feed("CSV", "END", "NAV", "OK")
        self.assertFalse(self.st.snapshot()["events"][0]["bad"])

    def test_dong_rac_khong_lam_do_trang(self):
        for raw in (b"rst:0x1\n", b"", b"$ODO,xx*00\n", b"$\n"):
            self.st.apply(esp_frames.parse_line(raw))
        s = self.st.snapshot()
        self.assertIsNone(s["pose"])
        self.assertGreaterEqual(s["n_bad_cs"], 1)


class TestNgatVet(unittest.TestCase):
    def setUp(self):
        self.st = live_state.LiveState()

    def odo(self, x, y=0.0):
        self.st.apply({"kind": "ODO", "x_mm": x, "y_mm": y})

    def fix(self, kind):
        self.st.apply({"kind": "EVT", "code": "POSE_FIX", "fix_kind": kind, "dx_mm": 10, "dy_mm": 0, "dth_mrad": 0})

    def breaks(self):
        return [len(p) == 3 for p in self.st.snapshot(trail_s=100)["trail"]]

    def test_pose_fix_set_ngat_dung_mot_lan(self):
        self.odo(0); self.odo(10); self.fix("SET"); self.odo(20); self.odo(30)
        self.assertEqual(self.breaks(), [False, False, True, False])

    def test_blend_hold_jump_khong_ngat(self):
        self.odo(0)
        for kind in ("BLEND", "HOLD"):
            self.fix(kind)
            self.odo(10)
        self.st.apply({"kind": "EVT", "code": "POSE_JUMP", "dx_mm": 400, "dy_mm": 0, "n": 1})
        self.odo(20)
        self.assertEqual(self.breaks(), [False] * 4)

    def test_hai_odo_cach_qua_300_mm(self):
        self.odo(0); self.odo(300); self.odo(601); self.odo(601, 299); self.odo(814, 512)
        self.assertEqual(self.breaks(), [False, False, True, False, True])

    def test_xoa_vet_roi_van_xet_voi_odo_truoc(self):
        self.odo(0); self.st.clear_trail(); self.odo(1000); self.odo(1010)
        self.assertEqual(self.breaks(), [True, False])


if __name__ == "__main__":
    unittest.main()
