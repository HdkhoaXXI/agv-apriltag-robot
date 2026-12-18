"""Co phien chay xe (agvlink/phien.py): 4 chuyen trang thai + mo phong 1 gio NGHI voi ESP tat.

Khong mo cong that: thay serial.Serial bang cong gia va chay dong ho ao (mono).
"""

import json
import logging
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agvlink import daemon, logutil, phien          # noqa: E402
from agvlink.config import Config                   # noqa: E402
from agvlink.daemon import Daemon                   # noqa: E402

INI = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "config.ini")


# --------------------------------------------------------------------- may trang thai (thuan)
class TestPlanAuto(unittest.TestCase):
    def test_nghi_len_proto_thanh_chay_xe(self):
        st, why = phien.plan_auto(phien.NGHI, True, 0.0, True, 1800.0)
        self.assertEqual(st, phien.CHAY_XE)
        self.assertIn("PROTO", why)

    def test_chay_xe_mat_esp_qua_han_thanh_nghi(self):
        self.assertEqual(phien.plan_auto(phien.CHAY_XE, False, 1801.0, True, 1800.0)[0], phien.NGHI)
        why = phien.plan_auto(phien.CHAY_XE, False, 1801.0, True, 1800.0)[1]
        self.assertIn("30 phut", why)
        self.assertIn("LOI", why)

    def test_chua_qua_han_thi_giu_nguyen(self):
        self.assertEqual(phien.plan_auto(phien.CHAY_XE, False, 1799.0, True, 1800.0), (None, None))

    def test_dang_proto_thi_khong_bao_gio_ve_nghi(self):
        self.assertEqual(phien.plan_auto(phien.CHAY_XE, True, 0.0, True, 1800.0), (None, None))

    def test_tat_tu_dong_thi_khong_chuyen(self):
        self.assertEqual(phien.plan_auto(phien.NGHI, True, 0.0, False, 1800.0), (None, None))
        self.assertEqual(phien.plan_auto(phien.CHAY_XE, False, 9999.0, False, 1800.0), (None, None))

    def test_auto_nghi_phut_lay_tu_cau_hinh(self):
        # auto_nghi_phut = 5 -> chuyen sau 5 phut, chua chuyen o 4 phut
        self.assertEqual(phien.plan_auto(phien.CHAY_XE, False, 241.0, True, 300.0), (None, None))
        self.assertEqual(phien.plan_auto(phien.CHAY_XE, False, 301.0, True, 300.0)[0], phien.NGHI)


class TestFile(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.fn = os.path.join(self.d, "phien.json")

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def test_thieu_file_la_nghi(self):
        self.assertEqual(phien.read_file(self.fn)["state"], phien.NGHI)

    def test_file_hong_la_nghi(self):
        with open(self.fn, "w") as f:
            f.write("{khong phai json")
        self.assertEqual(phien.read_file(self.fn)["state"], phien.NGHI)

    def test_trang_thai_la_cua_nguoi_khac_la_nghi(self):
        with open(self.fn, "w") as f:
            json.dump({"state": "CHAY", "by": "tay"}, f)
        self.assertEqual(phien.read_file(self.fn)["state"], phien.NGHI)

    def test_ghi_roi_doc_lai(self):
        phien.write_file(self.fn, phien.CHAY_XE, phien.TAY, "nguoi dung bat dau chay xe")
        ph = phien.read_file(self.fn)
        self.assertEqual((ph["state"], ph["by"]), (phien.CHAY_XE, phien.TAY))
        self.assertIn("CHAY XE", phien.mo_ta(ph))
        self.assertIn("tay", phien.mo_ta(ph))

    def test_khong_de_lai_file_tam(self):
        phien.write_file(self.fn, phien.NGHI, phien.TU_DONG)
        self.assertEqual(sorted(os.listdir(self.d)), ["phien.json"])


# --------------------------------------------------------------------- cong gia + dong ho ao
class FakeSerial:
    """Cong serial gia: mo duoc, khong bao gio co du lieu (ESP tat nguon)."""

    def __init__(self):
        self.port = None
        self.baudrate = 0
        self.timeout = 0
        self.write_timeout = 0
        self.exclusive = False
        self.fd = -1
        self.in_waiting = 0
        self.closed = False
        self.dtr = self.rts = True
        self.n_write = 0

    def open(self):
        pass

    def close(self):
        self.closed = True

    def reset_input_buffer(self):
        pass

    def read(self, _n):
        return b""

    def write(self, data):
        self.n_write += 1
        return len(data)


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def make_daemon(tmp, state=None, **over):
    """Daemon chi co duong gpio (khong ioctl RTS/DTR nhu duong usb), log + co phien trong tmp."""
    cfg = Config(INI)
    cfg.run_dir = tmp
    cfg.log_file = os.path.join(tmp, "link.log")
    cfg.status_file = os.path.join(tmp, "status.json")
    cfg.phien_file = os.path.join(tmp, "phien.json")
    cfg.usb_glob = os.path.join(tmp, "khong-co-*")
    for k, v in over.items():
        setattr(cfg, k, v)
    if state:
        phien.write_file(cfg.phien_file, state, phien.TAY, "test")
    d = Daemon(cfg)
    d.gpio.dev = os.path.join(tmp, "ttyFAKE")
    d.gpio.detected_at = -1e9
    d._stat_phien()
    return d


class DaemonBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.clock = Clock()
        self.patches = [mock.patch.object(daemon, "mono", self.clock),
                        mock.patch.object(daemon.serial, "Serial", FakeSerial),
                        mock.patch.object(daemon, "make_raw", lambda fd: True)]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        logutil.set_nghi_gate(None)
        log = logging.getLogger("agvlink")
        for h in list(log.handlers):
            log.removeHandler(h)
            h.close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def start_log(self, d):
        logutil.setup(d.cfg)
        logutil.set_nghi_gate(d.in_nghi)

    def log_lines(self, d):
        try:
            with open(d.cfg.log_file) as f:
                return [l.rstrip("\n") for l in f if l.strip()]
        except OSError:
            return []

    def step(self, d, dt=1.0):
        """Mot vong lap chinh (bo phan select/doc cong: ESP tat nen khong co byte nao)."""
        self.clock.t += dt
        now = self.clock.t
        for p in d.paths:
            d.open_port(p)
            if p.port and p.settle_until and not p.settling(now):
                d.end_settle(p, now)
        d.tick_phien(now)
        d.select_path(now)
        d.heartbeat(now)
        d.evaluate(now)

    def run_for(self, d, seconds, dt=1.0):
        for _ in range(int(seconds / dt)):
            self.step(d, dt)


# --------------------------------------------------------------------- daemon doc co tu file
class TestDaemonDoiPhien(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        logutil.set_nghi_gate(None)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_tay_bat_dau_chay_xe(self):
        d = make_daemon(self.tmp)                       # thieu file -> NGHI
        self.assertTrue(d.in_nghi())
        phien.write_file(d.cfg.phien_file, phien.CHAY_XE, phien.TAY, "Agvrun 1")
        d.tick_phien(1.0)
        self.assertFalse(d.in_nghi())
        self.assertEqual(d.phien["by"], phien.TAY)

    def test_tay_chuyen_ve_nghi(self):
        d = make_daemon(self.tmp, phien.CHAY_XE)
        self.assertFalse(d.in_nghi())
        phien.write_file(d.cfg.phien_file, phien.NGHI, phien.TAY, "Agvrun 0")
        d.tick_phien(1.0)
        self.assertTrue(d.in_nghi())

    def test_tu_dong_nghi_sang_chay_xe_khi_co_proto(self):
        d = make_daemon(self.tmp, phien.NGHI)
        d.active, d.state, d.mode = d.gpio, "UP", "PROTO"
        d.tick_phien(1.0)
        self.assertFalse(d.in_nghi())
        self.assertEqual(d.phien["by"], phien.TU_DONG)
        self.assertEqual(phien.read_file(d.cfg.phien_file)["state"], phien.CHAY_XE)

    def test_tu_dong_chay_xe_sang_nghi_sau_han(self):
        d = make_daemon(self.tmp, phien.CHAY_XE, auto_nghi_s=60.0)
        d.proto_lost_since = 0.0
        d.tick_phien(30.0)
        self.assertFalse(d.in_nghi())
        d.tick_phien(61.0)
        self.assertTrue(d.in_nghi())
        ph = phien.read_file(d.cfg.phien_file)
        self.assertEqual((ph["state"], ph["by"]), (phien.NGHI, phien.TU_DONG))
        self.assertIn("LOI", ph["ly_do"])

    def test_tat_tu_dong_trong_cau_hinh(self):
        d = make_daemon(self.tmp, phien.CHAY_XE, auto_nghi_s=60.0, phien_auto=False)
        d.proto_lost_since = 0.0
        d.tick_phien(600.0)
        self.assertFalse(d.in_nghi())


# --------------------------------------------------------------------- hanh vi khi NGHI
class TestNghiHanhVi(DaemonBase):
    def test_nghi_chi_mo_lai_cong_khong_baud_khong_reset(self):
        d = make_daemon(self.tmp, phien.NGHI)
        resets = []
        d.reset_esp = lambda p: (resets.append(p.name), True)[1]
        d.gpio.port = FakeSerial()
        d.active, d.state = d.gpio, "PROBING"
        for _ in range(9):                   # 9 lan do that bai: bac 3 se roi vao lan 3, 6, 9
            d.link_down("test")
            d.gpio.port = FakeSerial()
            d.active, d.state = d.gpio, "PROBING"
        self.assertEqual(resets, [])
        self.assertFalse(d.gpio.nudge_baud)

    def test_chay_xe_van_giu_thang_bac_phuc_hoi(self):
        d = make_daemon(self.tmp, phien.CHAY_XE)
        resets = []
        d.reset_esp = lambda p: (resets.append(p.name), True)[1]
        # E-13 (2026-11-22): bac 3 hoi `GET,STA` esp_sta_asks lan truoc khi duoc reset; bai nay thu
        # THANG BAC cua phien CHAY_XE nen coi nhu da hoi du.
        d.sta_asks = d.cfg.esp_sta_asks
        d.gpio.port = FakeSerial()
        d.active, d.state = d.gpio, "PROBING"
        d.link_down("test")                  # bac 1: mo lai cong
        d.gpio.port = FakeSerial()
        d.active, d.state = d.gpio, "PROBING"
        d.link_down("test")                  # bac 2: nhap baud
        self.assertTrue(d.gpio.nudge_baud)
        d.gpio.port = FakeSerial()
        d.active, d.state = d.gpio, "PROBING"
        d.link_down("test")                  # bac 3: reset ESP
        self.assertEqual(resets, ["gpio"])

    def test_nhip_ping_cham_khi_nghi(self):
        d = make_daemon(self.tmp, phien.NGHI)
        self.assertEqual(d.ping_period(), d.cfg.nghi_ping_s)
        phien.write_file(d.cfg.phien_file, phien.CHAY_XE, phien.TAY, "t")
        d.tick_phien(1.0)
        self.assertEqual(d.ping_period(), d.cfg.heartbeat_s)

    def test_mot_gio_nghi_esp_tat_log_khong_qua_5_dong(self):
        d = make_daemon(self.tmp, phien.NGHI)
        self.start_log(d)
        self.run_for(d, 3600.0)
        lines = self.log_lines(d)
        self.assertLessEqual(len(lines), 5, "1 gio NGHI ghi %d dong:\n%s"
                             % (len(lines), "\n".join(lines)))
        self.assertTrue(d.in_nghi())
        # Van dem binh thuong: co tham do (mo cong / PING) chu khong phai dung han
        self.assertGreater(d.gpio.c["downs"], 0)
        self.assertGreater(d.gpio.c["tx_lines"], 0)

    def test_mot_gio_chay_xe_esp_tat_phai_bao_loi(self):
        """Doi chieu: cung 1 gio nhung dang CHAY XE -> phai co dong ERROR va dong tom tat."""
        d = make_daemon(self.tmp, phien.CHAY_XE, phien_auto=False)
        self.start_log(d)
        self.run_for(d, 3600.0)
        lines = self.log_lines(d)
        errs = [l for l in lines if "[PHIEN] MAT KET NOI khi dang CHAY XE" in l]
        sums = [l for l in lines if "[PHIEN] VAN MAT KET NOI khi dang CHAY XE" in l]
        self.assertEqual(len(errs), 1, "\n".join(lines))
        self.assertGreaterEqual(len(sums), 10)     # ~1 dong / 5 phut trong 60 phut
        self.assertLessEqual(len(sums), 12)

    def test_nghi_mat_roi_co_lai_esp_moi_thu_1_dong(self):
        """1 lan bat nguon ESP = 1 dong, 1 lan tat = 1 dong; cac lan do that bai sau do KHONG lap."""
        d = make_daemon(self.tmp, phien.NGHI, phien_auto=False)
        self.start_log(d)
        d.gpio.port = FakeSerial()
        d.active, d.state = d.gpio, "PROBING"
        d.link_up("PROTO")                   # bat nguon ESP
        d.link_down("test")                  # tat nguon ESP
        for _ in range(10):                  # 10 lan do that bai tiep theo: khong duoc ghi gi nua
            d.gpio.port = FakeSerial()
            d.active, d.state = d.gpio, "PROBING"
            d.link_down("test")
        lines = [l for l in self.log_lines(d) if "[PHIEN]" in l]
        self.assertEqual(sum(1 for l in lines if "co lai ESP" in l), 1, lines)
        self.assertEqual(sum(1 for l in lines if "mat ESP" in l), 1, lines)
        self.assertEqual(len(lines), 2, lines)


if __name__ == "__main__":
    unittest.main()
