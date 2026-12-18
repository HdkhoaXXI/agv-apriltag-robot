# -*- coding: utf-8 -*-
"""Pha 2 – điều khiển xe từ web: `esp_ctl`, `ctl_watch`, `/api/ctl/*`.

CHỈ dùng máy chủ AF_UNIX GIẢ trong thư mục tạm (đứng chỗ agv-link) – không bao giờ chạm đường thật.
"""
import json
import os
import socket
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), "pi_nav", "tests"))

import tests  # noqa: F401, E402  (cô lập trạng thái máy thật)
import app as webapp
import ctl_watch
import esp_ctl
import live_state
import nohw
from agvlink import protocol

nohw.install()


class FakeLink:
    """Ghi lại MỌI byte nhận; trả ACK (hoặc NAK / im lặng) cho từng khung, chen khung nhiễu trước."""

    def __init__(self, folder):
        self.path = os.path.join(folder, "gia.sock")
        self.rx = bytearray()
        self.n_conn = 0
        self.nak = {}              # tên lệnh -> mã NAK
        self.mute = False
        self._stop = threading.Event()
        self.srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.srv.bind(self.path)
        self.srv.listen(8)
        self.srv.settimeout(0.05)
        self.th = threading.Thread(target=self._run, daemon=True)
        self.th.start()

    def _run(self):
        while not self._stop.is_set():
            try:
                c, _ = self.srv.accept()
            except (socket.timeout, OSError):
                continue
            self.n_conn += 1
            threading.Thread(target=self._serve, args=(c,), daemon=True).start()

    def _serve(self, c):
        c.settimeout(2.0)
        buf = b""
        try:
            while True:
                d = c.recv(4096)
                if not d:
                    return
                self.rx += d
                buf += d
                while b"\n" in buf:
                    line, buf = buf.split(b"\n", 1)
                    res, f = protocol.parse(line)
                    if res != protocol.OK or self.mute:
                        continue
                    name, seq = f[0], f[1]
                    # nhiễu: khung ODO, ACK của người khác (sai seq / sai tên)
                    c.sendall(protocol.build("ODO", 1, 0, 0, 0, 0, 0)
                              + protocol.build("ACK", int(seq) + 1, name)
                              + protocol.build("ACK", seq, "PING"))
                    if name in self.nak:
                        c.sendall(protocol.build("NAK", seq, name, self.nak[name]))
                    elif name == "GOTO":
                        c.sendall(protocol.build("ACK", seq, name, 7, 4, 3))
                    else:
                        c.sendall(protocol.build("ACK", seq, name))
        except OSError:
            pass
        finally:
            c.close()

    def frames(self):
        out = []
        for line in bytes(self.rx).split(b"\n")[:-1]:
            res, f = protocol.parse(line)
            assert res == protocol.OK, line
            out.append(f)
        return out

    def names(self):
        return [f[0] for f in self.frames()]

    def close(self):
        self._stop.set()
        self.th.join(1.0)
        self.srv.close()


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.link = FakeLink(self.tmp.name)
        self.addCleanup(self.link.close)
        self.ctl = esp_ctl.EspCtl(self.link.path, timeout_s=0.3, seq0=59998)
        # bước "người xác nhận phòng" có test riêng (test_phong_xac_nhan.py, tự tắt bản vá này)
        self.va_xn = mock.patch.object(webapp, "_chua_xac_nhan", return_value=None)
        self.va_xn.start()
        self.addCleanup(self.va_xn.stop)

    def zero_bytes(self):
        time.sleep(0.15)
        self.assertEqual((bytes(self.link.rx), self.link.n_conn), (b"", 0))


class TestModuleGhi(Base):
    def test_dung_4_lenh_khung_hop_le_seq_quay_vong(self):
        for args in (("GOTO", -1135, -625), ("GO",), ("PAUSE",), ("STOP",)):
            r = self.ctl.command(*args)
            self.assertTrue(r["ok"], r)
        raw = bytes(self.link.rx).split(b"\n")[:-1]
        self.assertEqual(self.link.names(), ["GOTO", "GO", "PAUSE", "STOP"])
        self.assertEqual([int(f[1]) for f in self.link.frames()], [59998, 59999, 0, 1])
        self.assertEqual(self.link.frames()[0][2:], ["-1135", "-625"])
        for line in raw:
            body, cs = line[1:].split(b"*")
            x = 0
            for b in body:
                x ^= b
            self.assertEqual(cs, b"%02X" % x)             # XOR, 2 hex HOA
            self.assertTrue(line.startswith(b"$"))

    def test_seq_mac_dinh_ngau_nhien_trong_khoang(self):
        for _ in range(50):
            self.assertIn(esp_ctl.EspCtl("x")._next_seq(), range(60000))

    def test_lenh_ngoai_danh_sach_0_byte(self):
        for args in (("VEL", 100, 0), ("WHL", 1, 1), ("PWM", 10, 10), ("POSE", 0, 0, 0), ("PING",),
                     ("GET", "STA"), ("CLR",), ("goto", 115, 125), ("STOP", 1), ("GO", 2),
                     ("GOTO",), ("GOTO", 0, 0), ("GOTO", "115", "125"), ("GOTO", -1385, 125),
                     ("STOP\n$VEL",)):
            r = self.ctl.command(*args)
            self.assertEqual((r["ok"], r["ma_loi"], r["da_gui"]), (False, "CAM", False), args)
        self.zero_bytes()

    def test_ack_nak_timeout_khong_noi(self):
        self.assertEqual(self.ctl.command("GOTO", 115, 125)["info"], "7,4,3")
        self.link.nak["GO"] = "STATE"
        r = self.ctl.command("GO")
        self.assertEqual((r["ok"], r["ma_loi"]), (False, "STATE"))
        self.link.mute = True
        n = len(self.link.frames())
        r = self.ctl.command("STOP")
        self.assertEqual((r["ok"], r["ma_loi"], r["da_gui"]), (False, "TIMEOUT", True))
        self.assertEqual(len(self.link.frames()), n + 1)        # KHÔNG tự gửi lại
        r = esp_ctl.EspCtl(os.path.join(self.tmp.name, "khong_co")).command("STOP")
        self.assertEqual((r["ma_loi"], r["da_gui"]), ("KHONG_NOI", False))

    def test_54_o_khop_ban_do_chinh_thuc(self):
        with open(os.path.join(HERE, "..", "maps", "default.json"), encoding="utf-8") as fh:
            d = json.load(fh)
        g, b = d["grid"], d["bounds"]
        self.assertEqual((b["x_min_mm"], b["y_min_mm"], g["cell_mm"]),
                         (esp_ctl.X0_MM, esp_ctl.Y0_MM, esp_ctl.CELL_MM))
        ok = {(i, j) for i in range(g["cells_x"]) for j in range(g["cells_y"])
              if g["classification"][i][j] == "plan_ok"}
        mine = {(i, j) for i in range(-2, 13) for j in range(-2, 11) if esp_ctl.cell_center(i, j)}
        self.assertEqual(mine, ok)
        self.assertEqual(len(esp_ctl.CENTERS), 54)
        self.assertEqual(esp_ctl.cell_center(6, 4), (115, 125))


class TestApi(Base):
    def setUp(self):
        super().setUp()
        self.state = live_state.LiveState()
        old = webapp.CTL
        webapp.CTL = ctl_watch.Deadman(self.ctl, self.state)    # KHÔNG start(): không luồng nền
        webapp.CTL.khoa = False
        self.addCleanup(setattr, webapp, "CTL", old)
        self.c = webapp.app.test_client()

    def post(self, path, body=None, ip="127.0.0.1", **kw):
        if "data" not in kw:
            kw["json"] = {} if body is None else body
        return self.c.post("/api/ctl/" + path, environ_base={"REMOTE_ADDR": ip}, **kw)

    def test_ip_ngoai_pham_vi_403_0_byte(self):
        for ip in ("192.168.1.20", "10.0.0.2", "100.63.255.255", "100.128.0.1", "127.0.0.2", "8.8.8.8", "::1"):
            for path in ("goto", "tiep", "pause", "stop", "heartbeat"):
                r = self.post(path, {"i": 6, "j": 4}, ip=ip)
                self.assertEqual(r.status_code, 403, (ip, path))
        r = self.c.post("/api/ctl/tiep", json={}, environ_base={"REMOTE_ADDR": "192.168.1.2"},
                        headers={"X-Forwarded-For": "127.0.0.1"})
        self.assertEqual(r.status_code, 403)
        self.zero_bytes()

    def test_ip_tailscale_va_localhost_duoc(self):
        for ip in ("127.0.0.1", "100.64.0.1", "100.100.7.7", "100.127.255.254"):
            self.assertTrue(self.post("stop", ip=ip).get_json()["ok"], ip)
        self.assertEqual(self.link.names(), ["STOP"] * 4)

    def test_khong_phai_json_415_0_byte(self):
        self.assertEqual(self.post("tiep", data="a=1", content_type="application/x-www-form-urlencoded").status_code, 415)
        self.assertEqual(self.post("stop", data="{}", content_type="text/plain").status_code, 415)
        self.zero_bytes()

    def test_goto_ngoai_54_o_400_0_byte(self):
        for body in ({"i": 0, "j": 4}, {"i": 10, "j": 4}, {"i": 6, "j": 0}, {"i": 6, "j": 7}, {"i": -1, "j": 1},
                     {"i": "6", "j": 4}, {"i": 6.0, "j": 4}, {"i": True, "j": 4}, {"i": 6}, {}):
            self.assertEqual(self.post("goto", body).status_code, 400, body)
        self.zero_bytes()

    def test_goto_doi_o_sang_tam(self):
        j = self.post("goto", {"i": 1, "j": 1, "cid": "a"}).get_json()
        self.assertEqual((j["ok"], j["ma_loi"], j["info"]), (True, "", "7,4,3"))
        self.post("goto", {"i": 9, "j": 6})
        self.assertEqual([f[2:] for f in self.link.frames()], [["-1135", "-625"], ["865", "625"]])

    def test_dieu_khien_tat_503_va_sim_khong_co_duong_ghi(self):
        webapp.CTL = None
        self.assertEqual(self.post("stop").status_code, 503)
        self.assertIsNone(webapp.start_ctl(sim=True, path=self.link.path))
        self.zero_bytes()

    def test_route_xem_van_mo_va_bao_quyen(self):
        for ip, ok in (("192.168.1.20", False), ("100.101.1.1", True)):
            r = self.c.get("/api/live", environ_base={"REMOTE_ADDR": ip})
            self.assertEqual(r.status_code, 200)
            self.assertEqual(r.get_json()["ctl"]["duoc_phep"], ok)
        self.zero_bytes()


class TestNhipSong(Base):
    def setUp(self):
        super().setUp()
        self.now = 100.0
        self.state = live_state.LiveState(clock=lambda: self.now)
        self.dm = ctl_watch.Deadman(self.ctl, self.state, clock=lambda: self.now)
        self.dm.khoa = False

    def sta(self, mode):
        self.state.apply({"kind": "STA", "mode": mode})

    def run_for(self, s, mode="RUN", hb=None):
        for _ in range(int(round(s / 0.2))):
            self.now += 0.2
            if mode:
                self.sta(mode)
            if hb:
                self.dm.heartbeat(hb)
            self.dm.tick()

    def pauses(self):
        return self.link.names().count("PAUSE")

    def go(self, owner="a"):
        self.sta("IDLE")
        self.assertTrue(self.dm.execute("GOTO", owner, 115, 125)["ok"])

    def test_con_nhip_thi_khong_pause(self):
        self.go()
        self.run_for(20, hb="a")
        self.assertEqual(self.pauses(), 0)

    def test_mat_nhip_khi_run_dung_MOT_pause(self):
        self.go()
        self.run_for(2.8)
        self.assertEqual(self.pauses(), 0)
        with self.assertLogs("agvmap.ctl", "ERROR"):
            self.run_for(0.6)
        self.run_for(20)                       # xe vẫn báo RUN: không gửi thêm
        self.assertEqual(self.pauses(), 1)
        w = self.dm.snapshot()["canh_bao"]
        self.assertTrue(w["ok"])
        self.assertIn("PAUSE", w["text"])

    def test_pause_that_bai_van_chi_mot_lan(self):
        self.go()
        self.link.mute = True
        self.run_for(10)
        self.assertEqual(self.pauses(), 1)
        self.assertFalse(self.dm.snapshot()["canh_bao"]["ok"])

    def test_nhip_cua_trinh_duyet_khac_khong_tinh(self):
        self.go("a")
        self.run_for(5, hb="b")
        self.assertEqual(self.pauses(), 1)
        self.assertFalse(self.dm.heartbeat(""))

    def test_web_stop_thi_thoi_canh(self):
        self.go()
        self.dm.execute("STOP", "a")
        self.run_for(10)                       # RUN này là của người khác
        self.assertEqual(self.pauses(), 0)

    def test_luot_chay_ket_thuc_thi_thoi_canh(self):
        self.go()
        self.run_for(1.0, hb="a")
        self.sta("DONE")
        self.sta("RUN")                        # terminal chạy lượt khác ngay (giữa hai lần canh)
        self.run_for(10)
        self.assertEqual(self.pauses(), 0)

    def test_khong_bao_gio_run_thi_bo_canh(self):
        self.go()
        self.run_for(3, mode="READY")
        self.run_for(10)
        self.assertEqual(self.pauses(), 0)

    def test_sta_cu_khong_gui_den_khi_co_lai(self):
        self.go()
        self.run_for(1.0)
        self.run_for(8, mode=None)             # mất khung: không biết xe đang làm gì
        self.assertEqual(self.pauses(), 0)
        self.run_for(0.2)
        self.assertEqual(self.pauses(), 1)

    def test_nak_khong_bat_canh_timeout_co(self):
        self.sta("IDLE")
        self.link.nak["GO"] = "STATE"
        self.dm.execute("GO", "a")
        self.assertFalse(self.dm.snapshot()["theo_doi"])
        self.link.mute = True
        self.dm.execute("GO", "a")             # không rõ ESP nhận chưa -> vẫn canh
        self.assertTrue(self.dm.snapshot()["theo_doi"])

    def test_khong_lenh_chay_thi_khong_bao_gio_gui(self):
        self.run_for(10)
        self.assertEqual((bytes(self.link.rx), self.link.n_conn), (b"", 0))


if __name__ == "__main__":
    unittest.main()
