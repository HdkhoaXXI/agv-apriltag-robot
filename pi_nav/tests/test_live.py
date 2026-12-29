# -*- coding: utf-8 -*-
"""Nút Bật/Tắt Live (Pi 2.2.1): xử lý ảnh mặc định TẮT, mở trang / hỏi số liệu không đánh thức nó,
fps kẹp 1–15, mất nhịp tim thì nghỉ, ghi số đo khi Live tắt bị từ chối, trang có nút + tự tắt."""
import os
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
TV = os.path.join(os.path.dirname(HERE), "tagview")
sys.path.insert(0, TV)
import app as tv                                            # noqa: E402


class TestLive(unittest.TestCase):
    def setUp(self):
        self.S = tv.State()
        self.o_S = tv.S
        tv.S = self.S
        self.c = tv.app.test_client()

    def tearDown(self):
        tv.S = self.o_S

    def post(self, **b):
        return self.c.post("/api/live", json=b).get_json()

    def test_mac_dinh_tat_va_khong_bi_danh_thuc(self):
        self.assertFalse(self.S.active())
        self.assertFalse(self.S.reader_active())
        self.c.get("/")
        self.c.get("/api/diag")
        self.c.get("/api/ext/trang_thai")
        self.assertFalse(self.S.active(), "mở trang / hỏi số liệu không được bật xử lý ảnh")
        self.assertFalse(self.c.get("/api/diag").get_json()["live"])

    def test_bat_tat_va_kep_fps(self):
        r = self.post(on=True, fps=99)
        self.assertTrue(r["on"]); self.assertEqual(r["fps"], 99.0)          # 2.2.6: hết trần 15
        self.assertEqual(self.post(on=True, fps=9999)["fps"], tv.LIVE_FPS_CAP)   # chỉ chặn số rác
        self.assertEqual(self.post(on=True, fps=-3)["fps"], 1.0)
        self.assertEqual(self.post(on=True, fps=7)["fps"], 7.0)
        self.assertTrue(self.c.get("/api/diag").get_json()["live"])
        self.assertFalse(self.post(on=False)["on"])
        self.assertFalse(self.S.active())
        self.assertEqual(self.c.post("/api/live", json={"on": True, "fps": "abc"}).status_code, 400)

    def test_fps_0_hoac_max_la_MAX(self):
        """MAX = theo nhịp khung camlive: live_fps 0 (stage_grab không ngủ). Nhận 0, "0", "max", "MAX"."""
        for v in (0, "0", "max", "MAX", " Max "):
            r = self.post(on=True, fps=7)
            self.assertFalse(r["max"])
            r = self.post(on=True, fps=v)
            self.assertEqual((r["fps"], r["max"]), (0.0, True), v)
            self.assertEqual(self.S.live_fps, 0.0)
            self.assertEqual(self.c.get("/api/diag").get_json()["live_fps"], 0.0)
        self.assertEqual(self.post(on=True, fps=5)["fps"], 5.0)            # từ MAX về số
        # nhịp dò tag không đổi theo ô FPS
        self.assertEqual(tv.DETECT_HZ, 2.0)

    def test_trang_o_fps_la_select_co_MAX(self):
        html = self.c.get("/").get_data(as_text=True)
        self.assertRegex(html, r'<select id="live-fps"')
        self.assertIn("MAX = theo nhịp camera (tốn CPU nhất; dò tag vẫn 2 Hz)", html)
        self.assertIn('data-def="5"', html)
        self.S.live_fps = 0.0
        self.assertIn('data-def="max"', self.c.get("/").get_data(as_text=True))
        js = open(os.path.join(TV, "static", "live.js"), encoding="utf-8").read()
        for kw in ('"max"', "/api/status", "agvtag_live_fps", "localStorage"):
            self.assertIn(kw, js)

    def test_mat_nhip_tim_thi_nghi(self):
        self.post(on=True)
        self.assertTrue(self.S.active())
        self.S.live_ping = time.monotonic() - tv.LIVE_IDLE_S - 1
        self.assertFalse(self.S.active())

    def test_giu_luong_khi_chup_khong_bat_xu_ly(self):
        self.S.hold_cam()
        self.assertTrue(self.S.reader_active())
        self.assertFalse(self.S.active())

    def test_luong_overlay_dong_khi_tat(self):
        r = self.c.get("/overlay.mjpg")
        self.assertEqual(b"".join(r.response), b"")

    def test_ghi_so_do_khi_live_tat_bi_tu_choi(self):
        self.S.diag = {"camera": {"x": 0, "y": 0, "yaw": 0}}
        self.S.t_diag = time.monotonic() - 60
        self.S.robot = (0.0, 0.0, 0.0)
        r = self.c.post("/api/verify/write", json={})
        self.assertEqual(r.status_code, 400)
        self.assertIn("Live", r.get_json()["error"])

    def test_trang_chu_get_head_200(self):
        for m in ("get", "head"):
            r = getattr(self.c, m)("/")
            self.assertEqual(r.status_code, 200, m)
        self.assertIn("GET", [x for r in tv.app.url_map.iter_rules() if r.rule == "/" for x in r.methods])

    def test_trang_co_nut_va_tu_tat(self):
        html = self.c.get("/").get_data(as_text=True)
        self.assertIn('id="live-nut"', html)
        self.assertIn('id="live-fps"', html)
        self.assertNotIn('src="/overlay.mjpg"', html, "mở trang không được tự nối luồng")
        js = open(os.path.join(TV, "static", "live.js"), encoding="utf-8").read()
        for kw in ("visibilitychange", "5 * 60 * 1000", "pagehide", "/api/live"):
            self.assertIn(kw, js)

    def test_the_xem_theo_nut_live(self):
        """Thẻ Xem: ảnh gốc chỉ nối khi Live bật, kèm ?fps=; không gọi /api/live của tagview (2.2.2)."""
        with open(os.path.join(TV, "static", "xem.js"), encoding="utf-8") as f:
            xem = f.read()
        with open(os.path.join(TV, "static", "live.js"), encoding="utf-8") as f:
            live = f.read()
        self.assertIn("stream.mjpg?${fpsNoi > 0 ? `fps=${fpsNoi}&` : \"\"}t=", xem)      # MAX (0): không kèm ?fps
        self.assertIn("hienAnh(xem && liveBat() && s === \"streaming\")", xem)
        self.assertIn('addEventListener("live"', xem)
        self.assertNotIn("/api/live", xem)
        self.assertIn('new CustomEvent("live"', live)
        self.assertIn("if (!trongXem()) moTagview();", live)       # ở thẻ Xem: không bật phía tagview
        self.assertEqual(self.S.live_fps, 5.0)

    def test_overlay_jpeg_hang_co_ten(self):
        self.assertEqual(tv.OVERLAY_JPEG_Q, 70)
        with open(os.path.join(TV, "app.py"), encoding="utf-8") as f:
            self.assertIn("IMWRITE_JPEG_QUALITY, OVERLAY_JPEG_Q", f.read())


if __name__ == "__main__":
    unittest.main()
