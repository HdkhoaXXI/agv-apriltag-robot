# -*- coding: utf-8 -*-
"""AGV Live (Pi 2.2.0): camlive chỉ còn luồng / API, chuyển hướng sang 8083, khoá khi xe chạy; khu Xem.

Máy chủ camlive được dựng trên cổng tạm, mọi hàm động tới camera / chương trình đều là giả."""
import http.client
import json
import os
import re
import sys
import threading
import time
import unittest
from http.server import ThreadingHTTPServer
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "pi_cam"))
import camlive                                               # noqa: E402

STATUS_THAT = camlive.status_dict       # setUp thay status_dict bằng bản giả; test fps cần bản thật

LENH = ("/api/stop", "/api/resolution", "/api/script/calibration")


class TestCamlive(unittest.TestCase):
    def setUp(self):
        self.goi = []
        def gia(ten, kq=(True, "ok")):
            return mock.patch.object(camlive, ten, lambda *a, **k: (self.goi.append(ten), kq)[1])
        self.khoa = ""
        for p in (gia("start_stream"), gia("stop_stream"), gia("set_resolution"), gia("run_script"), gia("stop_script"),
                  mock.patch.object(camlive, "status_dict", lambda srv: {"stream": "idle"}),
                  mock.patch.object(camlive, "lock_fn", lambda: self.khoa),
                  mock.patch.object(camlive, "log", lambda *a: None)):
            p.start()
            self.addCleanup(p.stop)
        srv = ThreadingHTTPServer(("127.0.0.1", 0), camlive.Handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        self.cong = srv.server_port

    def hoi(self, method, path, body=None, host=None):
        c = http.client.HTTPConnection("127.0.0.1", self.cong, timeout=5)
        self.addCleanup(c.close)
        c.request(method, path, body=body, headers={"Host": host} if host else {})
        r = c.getresponse()
        return r.status, r.getheader("Location"), r.read()

    def test_trang_cu_chuyen_huong_cung_may(self):
        for path in ("/", "/index.html", "/Cam_Live.html"):
            st, loc, _ = self.hoi("GET", path, host="100.1.2.3:8081")
            self.assertEqual((st, loc), (302, "http://100.1.2.3:8083/#xem"), path)
        self.assertEqual(self.hoi("GET", "/", host="agv.local")[1], "http://agv.local:8083/#xem")
        self.assertNotIn("<", self.hoi("GET", "/", host="a<b:1")[1])

    def test_status_co_fps_camera(self):
        """Pi 2.2.6: /api/status trả thêm "fps" = nhịp camera đang cấu hình (state["cfg"].fps)."""
        from types import SimpleNamespace
        cfg = SimpleNamespace(client_autostart=True, client_idle_stop=60, width=640, height=480, fps=30)
        with mock.patch.dict(camlive.state, {"cfg": cfg, "script_name": ""}), \
                mock.patch.object(camlive, "supported_sizes", lambda c: [(640, 480)]), \
                mock.patch.object(camlive, "cached_ips", lambda: (None, [])), \
                mock.patch.object(camlive, "script_running", lambda: False):
            srv = SimpleNamespace(rtp_host="", tcp_port=0)
            d = STATUS_THAT(srv)
            self.assertEqual(d["fps"], 30)
            cfg.fps = 15
            self.assertEqual(STATUS_THAT(srv)["fps"], 15)
            self.assertEqual((d["width"], d["height"], d["sizes"]), (640, 480, ["640x480"]))

    def test_luong_va_api_con_nguyen(self):
        with open(camlive.__file__, encoding="utf-8") as f:
            s = f.read()
        for p in ("/stream.mjpg", "/snapshot.jpg", "/live.m3u", "/cam.sdp", "/api/status", "/health", "/api/lan",
                  "/api/start", "/api/stop", "/api/save_snapshot", "/api/resolution", "/api/script/"):
            self.assertIn(f'"{p}"', s, p)
        with mock.patch.object(camlive, "get_lan_ips", lambda: [("eth0", "192.168.137.2")]):
            self.assertEqual(json.loads(self.hoi("GET", "/api/lan")[2]), [{"iface": "eth0", "ip": "192.168.137.2"}])

    def dem_khung(self, path, giay=2.0):
        """Mở /stream.mjpg với khung giả 30 fps, đếm số khung nhận trong `giay` giây."""
        stop = threading.Event()
        def bom():
            while not stop.is_set():
                camlive.hub.publish(b"\xff\xd8x\xff\xd9")
                time.sleep(1 / 30)
        with mock.patch.object(camlive, "ensure_stream_for_client", lambda *a: (True, "")), \
                mock.patch.object(camlive, "touch_demand", lambda: None):
            camlive.want_stream.set()
            t = threading.Thread(target=bom, daemon=True)
            t.start()
            c = http.client.HTTPConnection("127.0.0.1", self.cong, timeout=5)
            c.request("GET", path)
            r = c.getresponse()
            n, t0, buf = 0, time.monotonic(), b""
            while time.monotonic() - t0 < giay:
                buf += r.read1(65536)
            n = buf.count(b"Content-Length:")
            c.close()
            stop.set()
            t.join()
            camlive.want_stream.clear()
        return n

    def test_stream_fps_chi_bo_bot_khung(self):
        chuan = self.dem_khung("/stream.mjpg")
        self.assertGreater(chuan, 40, "không có ?fps: như cũ, mọi khung (~30 fps)")
        for q, ky in (("fps=5", 10), ("fps=1", 2), ("fps=999", 60), ("fps=0", 2), ("fps=abc", 60)):
            n = self.dem_khung("/stream.mjpg?" + q)
            if q == "fps=abc":
                self.assertGreater(n, 40, q)                      # sai kiểu -> như cũ
            else:
                self.assertLessEqual(n, ky + 3, q)
                self.assertGreaterEqual(n, max(1, ky - 4) if ky < 40 else 40, q)

    def test_xe_chay_thi_khoa_ba_lenh(self):
        self.khoa = "xe đang chạy (RUN)"
        for path in LENH:
            st, _, body = self.hoi("POST", path, body=b'{"width":640,"height":480}')
            self.assertEqual(st, 409, path)
            self.assertIn("khoa", json.loads(body)["message"])
        self.assertEqual(self.goi, [])
        for path in ("/api/start", "/api/script/stop"):        # bật camera / dừng hiệu chuẩn không khoá
            self.assertEqual(self.hoi("POST", path)[0], 200, path)
        self.assertEqual(json.loads(self.hoi("GET", "/api/lock")[2]), {"khoa": True, "ly_do": self.khoa})

    def test_xe_dung_thi_chay_duoc(self):
        for path in LENH:
            self.assertEqual(self.hoi("POST", path, body=b'{"width":640,"height":480}')[0], 200, path)
        self.assertEqual(self.goi, ["stop_stream", "set_resolution", "run_script"])

    def test_luat_khoa_dung_chung_agvtag(self):
        import v4l2mon
        with open(camlive.__file__, encoding="utf-8") as f:
            self.assertIn("from v4l2mon import lock_from_map", f.read())
        self.assertTrue(callable(v4l2mon.lock_from_map))


class TestTrangXem(unittest.TestCase):
    def test_moi_id_trong_xem_js_co_trong_trang(self):
        st = os.path.join(REPO, "pi_nav", "tagview")
        with open(os.path.join(st, "static", "xem.js"), encoding="utf-8") as f:
            js = f.read()
        with open(os.path.join(st, "templates", "index.html"), encoding="utf-8") as f:
            html = f.read()
        for i in set(re.findall(r'g\("([a-z-]+)"\)', js)):
            self.assertIn(f'id="{i}"', html, i)
        self.assertIn("<title>AGV Live</title>", html)
        # xem.js chỉ gọi API camlive, không gọi API của tagview
        self.assertEqual(sorted(set(re.findall(r'["`](/api/[a-z_/]+)', js))),
                         ["/api/lock", "/api/resolution", "/api/save_snapshot", "/api/script/calibration",
                          "/api/script/stop", "/api/start", "/api/status", "/api/stop"])


if __name__ == "__main__":
    unittest.main()
