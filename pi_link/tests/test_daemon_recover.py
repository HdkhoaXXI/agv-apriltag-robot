"""Noi day thang bac phuc hoi vao daemon: link_down -> recover_link -> dong/mo lai cong / reset ESP.

Khong mo cong that: dung cong gia (FakePort) va chan reset_esp.
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agvlink import daemon                    # noqa: E402
from agvlink import phien                     # noqa: E402
from agvlink import recover                   # noqa: E402
from agvlink.config import Config             # noqa: E402
from agvlink import protocol
from agvlink.daemon import Daemon             # noqa: E402

INI = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "config.ini")


class FakePort:
    def __init__(self):
        self.closed = False
        self.dtr = True
        self.rts = True
        self.fd = -1

    def close(self):
        self.closed = True


class Base(unittest.TestCase):
    def setUp(self):
        self.d = Daemon(Config(INI))
        # Thang bac phuc hoi day du chi chay khi phien = CHAY_XE (2026-11-15, xem phien.py).
        # Khi NGHI thi daemon chi mo lai cong - co test rieng trong test_phien.py.
        self.d.phien = {"state": phien.CHAY_XE, "since": 0.0, "by": phien.TAY, "ly_do": "test"}
        p = self.d.usb
        p.dev = "/dev/fake"
        p.port = FakePort()
        self.d.active = p
        self.d.state = "PROBING"
        self.resets = []
        self.d.reset_esp = lambda path: (self.resets.append(path.name), True)[1]
        self.p = p


class TestThangBac(Base):
    def test_lan_1_dong_mo_lai_cong(self):
        port = self.p.port
        self.d.link_down("khong co ACK")
        self.assertEqual(self.p.fail_streak, 1)
        self.assertTrue(port.closed)          # fd cu da dong
        self.assertIsNone(self.p.port)        # open_port() se mo fd moi
        self.assertFalse(self.p.nudge_baud)
        self.assertEqual(self.resets, [])
        self.assertEqual(self.d.reopens, 1)

    def test_lan_2_nhap_baud(self):
        for _ in range(2):
            self.p.port = FakePort()
            self.d.active, self.d.state = self.p, "PROBING"
            self.d.link_down("khong co ACK")
        self.assertEqual(self.p.fail_streak, 2)
        self.assertTrue(self.p.nudge_baud)
        self.assertEqual(self.resets, [])

    def down(self, n=1):
        """n lan do that bai (link_down) voi cong gia moi."""
        for _ in range(n):
            self.p.port = FakePort()
            self.d.active, self.d.state = self.p, "PROBING"
            self.d.link_down("khong co ACK")

    def test_bac_3_hoi_GET_STA_truoc_roi_moi_reset(self):
        """E-13: ESP im lang that -> van reset, nhung chi sau esp_sta_asks lan hoi GET,STA."""
        n = self.d.cfg.esp_sta_asks
        self.assertGreaterEqual(n, 1)
        for k in range(n):               # bac 3, 6, 9... = ASK_STA
            self.down(3)
            self.assertEqual(self.resets, [], "lan hoi %d" % (k + 1))
            self.assertEqual(self.d.sta_asks, k + 1)
            self.assertTrue(self.d.ask_sta_pending)
        self.down(3)                     # da hoi du -> duoc reset
        self.assertEqual(self.resets, ["usb"])
        self.assertEqual(self.d.link_resets, 1)
        self.assertGreater(self.d.last_reset, -1e8)

    def test_khong_reset_khi_xe_dang_RUN(self):
        self.d.ever_up = True
        self.d.last_sta_mode = "RUN"
        for _ in range(3):
            self.p.port = FakePort()
            self.d.active, self.d.state = self.p, "PROBING"
            self.d.link_down("khong co ACK")
        self.assertEqual(self.resets, [])
        self.assertEqual(self.d.link_resets, 0)

    def test_up_xoa_streak_va_dat_ever_up(self):
        self.d.link_down("khong co ACK")
        self.p.port = FakePort()
        self.d.active = self.p
        self.d.link_up("PROTO")
        self.assertEqual(self.p.fail_streak, 0)
        self.assertTrue(self.d.ever_up)

    def test_rut_cap_khong_phuc_hoi(self):
        self.p.dev = None                      # mat thiet bi
        self.d.link_down("dong cong / mat thiet bi")
        self.assertEqual(self.d.reopens, 0)
        self.assertEqual(self.resets, [])


class TestBackoffNguoi(Base):
    def test_chua_up_thi_backoff_khong_leo_qua_retry_cold_max(self):
        for _ in range(8):
            self.p.port = FakePort()
            self.d.active, self.d.state = self.p, "PROBING"
            self.d.link_down("khong co ACK")
        self.assertLessEqual(self.p.backoff, self.d.cfg.retry_cold_max_s)

    def test_da_up_thi_backoff_leo_toi_retry_max(self):
        self.d.ever_up = True
        self.d.last_sta_mode = "IDLE"
        for _ in range(8):
            self.p.port = FakePort()
            self.d.active, self.d.state = self.p, "PROBING"
            self.d.link_down("khong co ACK")
        self.assertGreater(self.p.backoff, self.d.cfg.retry_cold_max_s)


class TestTheoDoiSta(Base):
    def test_sta_cap_nhat_last_sta_mode(self):
        self.d.hub = type("H", (), {"broadcast": lambda *_: None})()
        self.d.on_line(self.p, b"$STA,1000,RUN,2,5,0,0,1*14\n", 1.0)
        self.assertEqual(self.d.last_sta_mode, "RUN")

    def test_turn_done_va_nak_turn_chuyen_nguyen_ven_xuong_client(self):
        """Bản 1.5.0: agv-link không cần hiểu TURN – chỉ phải chuyển tiếp, không nuốt, không đếm lỗi."""
        got = []
        self.d.hub = type("H", (), {"broadcast": lambda _s, ln: got.append(ln)})()
        self.d.active = self.p
        dong = [daemon.protocol.build(*f) for f in (
            ("EVT", 9, "TURN_DONE", -3142, -3125, 17), ("ACK", 7, "TURN"),
            ("NAK", 8, "TURN", "NOLOC"), ("NAK", 9, "TURN", "WALL"), ("NAK", 10, "TURN", "TOF"))]
        for ln in dong:
            self.d.on_line(self.p, ln, 1.0)
        self.assertEqual(got, dong)
        self.assertEqual((self.p.probe_good, self.p.probe_bad), (5, 0))

    def test_dong_rac_dem_vao_probe_bad(self):
        self.d.hub = type("H", (), {"broadcast": lambda *_: None})()
        self.d.on_line(self.p, b"\xff\xfe rac\n", 1.0)
        self.assertEqual(self.p.probe_bad, 1)
        self.assertEqual(self.p.probe_good, 0)


class TestKhongResetEspDangSong(Base):
    """E-13 (nguoi dung duyet 2026-11-22): daemon MOI (ever_up = False, nhu sau khi Pi reboot)
    KHONG duoc reset ESP dang song - du dang PAUSE giua duong hay dang gui khung binh thuong."""

    def setUp(self):
        super().setUp()
        self.d.hub = type("H", (), {"broadcast": lambda *_: None})()

    def down(self, n=1):
        for _ in range(n):
            self.p.port = FakePort()
            self.d.active, self.d.state = self.p, "PROBING"
            self.d.link_down("khong co ACK")

    def test_daemon_moi_va_ESP_dang_PAUSE_thi_khong_reset(self):
        # Doc duoc 1 khung $STA bao PAUSE (ESP giu path + pose), roi link hong.
        self.d.on_line(self.p, b"$STA,1000,PAUSE,2,5,0,0,1*0F\n", 1.0)
        self.assertEqual(self.d.last_sta_mode, "PAUSE")
        self.assertFalse(self.d.ask_sta_pending)
        self.down(12)                     # qua nhieu vong bac 3
        self.assertEqual(self.resets, [])
        self.assertEqual(self.d.link_resets, 0)

    def test_khung_hop_le_dat_ever_up_va_chan_reset(self):
        self.d.on_line(self.p, b"$ACK,60001,PING*6E\n", 1.0)
        self.assertTrue(self.d.ever_up)                 # khung hop le = ESP dang song
        self.assertIsNotNone(self.d.last_frame_mono)

    def test_khung_qua_cu_thi_khong_con_tinh_la_dang_song(self):
        self.d.on_line(self.p, b"$ACK,60001,PING*6E\n", 1.0)
        self.d.last_frame_mono = daemon.mono() - self.d.cfg.esp_alive_s - 10.0
        self.d.last_sta_mode = None
        self.d.ever_up = False
        self.down(3)
        self.assertEqual(self.resets, [])               # chuyen sang buoc hoi GET,STA
        self.assertEqual(self.d.sta_asks, 1)

    def test_up_lai_thi_dem_hoi_ve_0(self):
        self.down(3)
        self.assertEqual(self.d.sta_asks, 1)
        self.p.port = FakePort()
        self.d.active = self.p
        self.d.link_up("PROTO")
        self.assertEqual(self.d.sta_asks, 0)
        self.assertFalse(self.d.ask_sta_pending)


class TestGuiCauHoiSta(Base):
    def test_heartbeat_gui_GET_STA_khi_co_hen(self):
        sent = []
        self.d.send = lambda data: (sent.append(data), True)[1]
        self.d.ask_sta_pending = True
        self.d.heartbeat(daemon.mono())
        self.assertTrue(any(b",STA*" in x for x in sent), sent)
        body = [x for x in sent if b",STA*" in x][0]
        self.assertTrue(body.startswith(b"$GET,"))
        seq = int(body.split(b",")[1])
        self.assertTrue(self.d.cfg.seq_min <= seq <= self.d.cfg.seq_max)   # dai seq rieng cua agv-link
        self.assertFalse(self.d.ask_sta_pending)       # chi gui 1 lan cho moi lan hen


class TestHanhDongHopLe(unittest.TestCase):
    def test_ten_hanh_dong_khong_doi(self):
        self.assertEqual((recover.REOPEN, recover.BAUD, recover.RESET, recover.ASK_STA),
                         ("reopen", "baud", "reset", "ask_sta"))



class TestRx0Contention(unittest.TestCase):
    """Dau hieu "RX0 bi lan": CP2102 con cam -> Pi->ESP qua GPIO khong thang (2026-11-15)."""

    def rx0(self, name="gpio", mode="RAW", good=5, to=3, mx=3, usb=True):
        return daemon.rx0_contention(name, mode, good, to, mx, usb)

    def test_dung_dau_hieu(self):
        self.assertTrue(self.rx0())

    def test_da_vao_proto_thi_khong_phai(self):
        self.assertFalse(self.rx0(mode="PROTO"))

    def test_chua_nhan_khung_hop_le_thi_khong_ket_luan(self):
        self.assertFalse(self.rx0(good=0))      # firmware cu / sai baud: ly do khac

    def test_chua_mat_du_ack_thi_chua_bao(self):
        self.assertFalse(self.rx0(to=2))
        self.assertTrue(self.rx0(to=2, mx=2))

    def test_rut_usb_roi_thi_khong_phai(self):
        self.assertFalse(self.rx0(usb=False))

    def test_duong_usb_khong_bao_gio_bao(self):
        self.assertFalse(self.rx0(name="usb"))

if __name__ == "__main__":
    unittest.main()


# ---------------------------------------------------------- G4: KHOA NAP -> khong mo lai cong
class TestHoiPhong(Base):
    """Firmware chi phat $EVT,ROOM sau $BOOT va khi duoc hoi."""

    def setUp(self):
        super().setUp()
        self.gui, self.ra = [], []
        self.p = self.d.paths[0]
        self.p.port = object()
        self.d.active = self.p
        self.d.send = lambda data: self.gui.append(data) or True
        self.d.hub = type("H", (), {"broadcast": lambda _s, ln: self.ra.append(ln)})()
        self.d.mode = "PROTO"

    def hoi(self):
        return [x for x in self.gui if b"ROOM" in x]

    def test_hoi_toi_da_3_lan(self):
        self.d.ask_room()
        for t in range(0, 20):
            self.d.heartbeat(float(t))
        self.assertEqual(len(self.hoi()), 3)

    def test_co_tra_loi_thi_thoi_va_nuot_ack(self):
        self.d.ask_room()
        self.d.heartbeat(0.0)
        seq = str(self.d.seq if b"ROOM" in self.gui[-1] else self.d.seq - 1)
        self.d.on_line(self.p, protocol.build("ACK", int(seq), "GET").strip(), 0.1)
        self.d.on_line(self.p, protocol.build("EVT", 5, "ROOM", "a", "b", 0, 1, 0, 1, 0).strip(), 0.1)
        self.d.heartbeat(10.0)
        self.assertEqual(len(self.hoi()), 1)
        self.assertEqual(len(self.ra), 1)           # chi EVT ROOM toi client, ACK bi nuot


class TestKhoaNap(Base):
    """Dang nap firmware (co ~/agv_link/flash.lock) thi daemon KHONG mo lai cong, chi cho."""

    def setUp(self):
        Base.setUp(self)
        import tempfile
        self.tmp = tempfile.mkdtemp(prefix="daemon_khoa_")
        self.d.flash_lock = os.path.join(self.tmp, "flash.lock")   # KHONG dung duong that
        self.p.port = None
        self.p.dev = "/dev/fake"
        self.p.detected_at = -1e9       # qua open_delay_s roi
        self.khoa = __import__("agvlink.flashlock", fromlist=["x"])

    def tao_khoa(self, **kw):
        self.khoa.tao(env="new_release", duong="gpio", path=self.d.flash_lock,
                      pid=os.getpid(), **kw)

    def test_co_khoa_thi_flash_dang_nap_True(self):
        self.tao_khoa()
        self.assertTrue(self.d.flash_dang_nap())

    def test_khong_co_khoa_thi_False(self):
        self.assertFalse(self.d.flash_dang_nap())

    def test_open_port_KHONG_mo_cong_khi_dang_nap(self):
        self.tao_khoa()
        goi = []
        import serial
        cu = serial.Serial
        serial.Serial = lambda *a, **k: goi.append(1) or cu(*a, **k)
        try:
            self.d.open_port(self.p)
        finally:
            serial.Serial = cu
        self.assertEqual(goi, [])            # khong he tao doi tuong Serial
        self.assertIsNone(self.p.port)

    def test_khoa_bien_mat_thi_mo_lai_binh_thuong(self):
        self.tao_khoa()
        self.assertTrue(self.d.flash_dang_nap(now=100.0))
        self.khoa.xoa(self.d.flash_lock)
        self.assertFalse(self.d.flash_dang_nap(now=200.0))

    def test_khoa_mo_coi_KHONG_treo_daemon(self):
        with open(self.d.flash_lock, "w") as f:
            f.write('{"pid": 999999, "t": 1000.0, "luc": "xua", "env": "cu", "duong": "gpio"}')
        self.assertFalse(self.d.flash_dang_nap())        # tien trinh chet -> coi nhu khong nap
        self.assertFalse(os.path.exists(self.d.flash_lock))

    def test_cho_lau_chi_in_dinh_ky_chu_khong_moi_vong(self):
        self.tao_khoa()
        ra = []
        goc = daemon.event
        daemon.event = lambda lg, tag, fmt, *a, **k: ra.append(fmt % a if a else fmt)
        try:
            for t in range(0, 25):       # 25 vong, moi vong 1 s
                self.d.flash_dang_nap(now=float(t))
        finally:
            daemon.event = goc
        cho = [x for x in ra if "DANG NAP" in x]
        self.assertGreaterEqual(len(cho), 2)
        self.assertLessEqual(len(cho), 4)            # khong spam moi vong loop
