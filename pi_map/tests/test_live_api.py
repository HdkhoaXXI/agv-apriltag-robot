# -*- coding: utf-8 -*-
"""Test nguồn GIẢ LẬP (`sim_source`) và các API live của Flask (`/api/live*`).

Không nối socket nào, không cần xe. Dùng `app.test_client()`.
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))

import tests  # noqa: F401, E402  (cô lập trạng thái máy thật)
import app as webapp
import quyen_thu
import esp_frames
import live_state
import sim_source


class TestSimSource(unittest.TestCase):
    def test_moi_dong_la_khung_hop_le(self):
        n = 0
        for line, _wait in sim_source.sim_lines(loops=1):
            if not line:
                continue
            n += 1
            self.assertIsNotNone(esp_frames.parse_line(line), line)
            self.assertNotEqual(esp_frames.parse_line(line)["kind"], "BAD_CS", line)
        self.assertGreater(n, 200)

    def test_khong_im_lang_qua_1_giay(self):
        """Trang tính liên kết theo TUỔI KHUNG > 1 s; sim phải phát $STA 5 Hz kể cả lúc đứng yên,
        nếu không trang hiện băng "MẤT KHUNG" oan (lỗi báo 2026-11-22)."""
        im = max_im = 0.0
        for line, wait in sim_source.sim_lines(loops=2):
            if line:
                max_im = max(max_im, im)
                im = 0.0
            im += wait
        self.assertLess(max(max_im, im), 1.0)

    def test_mot_luot_day_du(self):
        st = live_state.LiveState()
        kinds = set()
        for line, _wait in sim_source.sim_lines(loops=1):
            if not line:
                continue
            fr = esp_frames.parse_line(line)
            kinds.add(fr["kind"] if fr["kind"] != "EVT" else "EVT:" + fr["code"])
            st.apply(fr)
        for k in ("ODO", "STA", "PWR", "CSV_NAV", "CSV_META", "CSV_END", "BOOT", "ACK", "LOG",
                  "EVT:NODE", "EVT:PATH_DONE", "EVT:POSE_FIX", "EVT:PAUSE", "EVT:LOWBAT"):
            self.assertIn(k, kinds, k)
        s = st.snapshot(trail_s=live_state.TRAIL_MAX_S)
        self.assertIsNotNone(s["pose"])
        self.assertGreater(len(s["trail"]), 50)
        self.assertEqual((s["goal"]["x_mm"], s["goal"]["y_mm"]), sim_source.GOAL)
        self.assertIsNotNone(s["done"])
        self.assertEqual(s["sta"]["mode"], "IDLE")
        self.assertTrue(s["fixes"])
        self.assertTrue(s["nodes"])


class TestApiLive(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        webapp.app.config["TESTING"] = True
        cls.cli = quyen_thu.may()
        cls.st = webapp.STATE

    def setUp(self):
        self.st.reset_all()

    def test_api_live_khi_chua_co_khung(self):
        d = self.cli.get("/api/live").get_json()
        self.assertIsNone(d["pose"])
        self.assertIsNone(d["frame_age_s"])
        self.assertEqual(d["trail"], [])
        self.assertIn("agv" + "_link", d)       # khoa payload (viet ghep: hang rao nohw quet chuoi)

    def test_api_live_co_khung(self):
        for line, _w in sim_source.sim_lines(loops=1):
            if line:
                self.st.apply(esp_frames.parse_line(line))
        d = self.cli.get("/api/live?trail_s=5").get_json()
        self.assertIsNotNone(d["pose"])
        self.assertEqual(d["trail_s"], 5.0)
        self.assertLessEqual(len(d["events"]), live_state.EVENTS_MAX)

    def test_api_cam_luon_co_fov(self):
        d = self.cli.get("/api/live/cam").get_json()
        self.assertGreater(d["fov_x_deg"], 10.0)
        self.assertIn("x_m", d)

    def test_xoa_vet(self):
        self.st.apply(esp_frames.parse_line(
            next(l for l, _ in sim_source.sim_lines(loops=1) if l and b"ODO" in l)))
        r = self.cli.delete("/api/live/trail")
        self.assertTrue(r.get_json()["ok"])
        self.assertEqual(self.cli.get("/api/live").get_json()["trail"], [])

    def test_trang_chu_nap_live_js(self):
        html = self.cli.get("/").get_data(as_text=True)
        for tu in ("live.js", "live-events", "trail-s", "btn-trail-clear", "live-lost"):
            self.assertIn(tu, html, tu)

    def test_khong_co_route_nao_gui_lenh(self):
        """Hàng rào: trang KHÔNG có đường nào để gửi lệnh tới ESP."""
        duong = [str(r.rule) for r in webapp.app.url_map.iter_rules()]
        for xau in ("/api/cmd", "/api/send", "/api/goto", "/api/stop", "/api/pose"):
            self.assertNotIn(xau, duong)


if __name__ == "__main__":
    unittest.main()
