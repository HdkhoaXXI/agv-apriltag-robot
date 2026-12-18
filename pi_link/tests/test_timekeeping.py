"""Thoi gian: dong ho don dieu, dong ho nhay (Pi khong RTC), danh dau log chua dong bo,
giai doan on dinh sau khi mo cong."""
import logging
import os
import sys
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from agvlink import cli, logutil, timeutil  # noqa: E402
from agvlink.config import Config  # noqa: E402
from agvlink.daemon import Daemon  # noqa: E402
from agvlink.timeutil import mono  # noqa: E402

TS = logutil.TS_FMT


def wall(s):
    return time.mktime(time.strptime(s, TS))


def line(ts, level, tag, msg, mono_s=None):
    suffix = " (chua dong bo gio, t+%.3fs)" % mono_s if mono_s is not None else ""
    return "%s.000 %s [%s] %s%s" % (ts, level, tag, msg, suffix)


# Log tai hien sang 12/11: tat may 22:26, boot lay gio cu 22:27, NTP nhay len 07:49
MORNING = [
    line("2026-11-11 21:00:00", "WARNING", "LINK_DOWN", "usb: su co CU (da xem toi qua)"),
    line("2026-11-11 22:26:56", "INFO", "STOP", "agv-link dung"),
    line("2026-11-11 22:27:03", "INFO", "START", "agv-link khoi dong", 9.1),
    line("2026-11-11 22:27:15", "WARNING", "SWITCH", "Chuyen duong: (khong) -> usb", 21.0),
    line("2026-11-12 07:49:14", "INFO", "TIME_SYNC",
         "Da dong bo gio: 2026-11-11 22:27:40 -> 2026-11-12 07:49:14 (lech +33694.0 s)"),
    line("2026-11-12 07:50:00", "WARNING", "LINK_DOWN", "usb: su co MOI sau dong bo"),
]


class TestLogParse(unittest.TestCase):
    def test_filter_marks_unsynced(self):
        rec = logging.LogRecord("agvlink", logging.INFO, "", 0, "x", None, None)
        with mock.patch.object(timeutil, "synced", False):
            logutil._TagFilter().filter(rec)
            self.assertRegex(rec.syncmark, r"^ \(chua dong bo gio, t\+[\d.]+s\)$")
        with mock.patch.object(timeutil, "synced", True):
            logutil._TagFilter().filter(rec)
            self.assertEqual(rec.syncmark, "")

    def test_parse_suffix(self):
        e = logutil.parse_line(MORNING[3])
        self.assertEqual(e.tag, "SWITCH")
        self.assertEqual(e.mono, 21.0)
        self.assertEqual(e.msg, "Chuyen duong: (khong) -> usb")
        self.assertIsNone(logutil.parse_line(MORNING[0]).mono)

    def test_sync_correction(self):
        ents = logutil.apply_sync_corrections([logutil.parse_line(l) for l in MORNING])
        # dong ghi luc chua dong bo (22:27:15 gio cu) -> 07:48:49 gio that
        self.assertAlmostEqual(ents[3].t, wall("2026-11-11 22:27:15") + 33694.0, places=3)
        # dong truoc START (lan boot truoc) va dong sau TIME_SYNC: giu nguyen
        self.assertEqual(ents[0].t, wall("2026-11-11 21:00:00"))
        self.assertEqual(ents[5].t, wall("2026-11-12 07:50:00"))


    def test_sync_correction_jump_before_sync_line(self):
        # Sang 13/11: dong ho nhay luc t+22 s, dong TIME_SYNC 5 s sau; cac dong o giua da mang gio moi
        log = [
            line("2026-11-12 22:25:58", "INFO", "START", "agv-link khoi dong", 16.0),
            line("2026-11-12 22:26:01", "WARNING", "SWITCH", "truoc cu nhay", 19.0),
            line("2026-11-13 08:15:07", "INFO", "CLOCK", "Dong ho he thong nhay +35342.5 s", 22.5),
            line("2026-11-13 08:15:09", "WARNING", "LINK_DOWN", "sau cu nhay", 24.5),
            line("2026-11-13 08:15:12", "INFO", "TIME_SYNC",
                 "Da dong bo gio: 2026-11-12 22:26:10 -> 2026-11-13 08:15:12 (lech +35342.5 s)"),
        ]
        ents = logutil.apply_sync_corrections([logutil.parse_line(l) for l in log])
        self.assertAlmostEqual(ents[1].t, wall("2026-11-12 22:26:01") + 35342.5, places=3)
        self.assertEqual(ents[2].t, wall("2026-11-13 08:15:07"))
        self.assertEqual(ents[3].t, wall("2026-11-13 08:15:09"))


class TestLoginSummary(unittest.TestCase):
    def test_morning_after_reboot(self):
        # Lan dang nhap truoc: 22:20 toi qua (lan boot truoc)
        seen = cli.seen_effective("%f 100.0 OLDBOOT" % wall("2026-11-11 22:20:00"),
                                  time.time(), mono(), "NEWBOOT")
        ents = cli.new_entries(logutil.apply_sync_corrections(
            [logutil.parse_line(l) for l in MORNING]), seen)
        msgs = [e.msg for e in ents]
        self.assertNotIn("usb: su co CU (da xem toi qua)", msgs)
        self.assertIn("Chuyen duong: (khong) -> usb", msgs)
        self.assertIn("usb: su co MOI sau dong bo", msgs)

    def test_login_before_sync_same_boot(self):
        # Dang nhap luc 22:27:30 (gio cu, mono 36 s), sau do NTP +33694 s; bay gio mono 3700 s
        now_mono = 3700.0
        now_wall = wall("2026-11-11 22:27:30") + 33694.0 + (now_mono - 36.0)
        seen = cli.seen_effective("%f 36.0 B1" % wall("2026-11-11 22:27:30"), now_wall, now_mono, "B1")
        self.assertAlmostEqual(seen, wall("2026-11-11 22:27:30") + 33694.0, places=3)
        ents = cli.new_entries(logutil.apply_sync_corrections(
            [logutil.parse_line(l) for l in MORNING]), seen)
        msgs = [e.msg for e in ents]
        self.assertNotIn("Chuyen duong: (khong) -> usb", msgs)     # da xem truoc khi dong bo
        self.assertIn("usb: su co MOI sau dong bo", msgs)

    def test_old_seen_format(self):
        self.assertEqual(cli.seen_effective("1234.5\n", 0, 0, "B"), 1234.5)
        self.assertIsNone(cli.seen_effective("", 0, 0, "B"))


class TestClockWatch(unittest.TestCase):
    def test_jump_detected(self):
        cw = timeutil.ClockWatch(initial_synced=True)
        self.assertEqual(cw.poll(), [])
        real = time.time
        with mock.patch("time.time", lambda: real() + 33728.5):
            ev = cw.poll()
        self.assertEqual(ev[0][0], "CLOCK")
        self.assertIn("+33728.5 s", ev[0][2])
        with mock.patch("time.time", lambda: real() + 30):   # nhay < 60 s: khong bao
            cw.offset = real() - mono()
            self.assertEqual(cw.poll(), [])

    def test_sync_event(self):
        cw = timeutil.ClockWatch(initial_synced=False)
        with mock.patch.object(timeutil, "ntp_synced", lambda timeout=1.0: True):
            ev = cw.poll()
            cw._thread.join(2)
            ev += cw.poll()
        tags = [e[0] for e in ev]
        self.assertIn("TIME_SYNC", tags)
        self.assertTrue(cw.synced)
        self.assertRegex([e for e in ev if e[0] == "TIME_SYNC"][0][2], r"\(lech [+-][\d.]+ s\)$")


class FakePort:
    def __init__(self, data):
        self.data = data
        self.resets = 0

    @property
    def in_waiting(self):
        return len(self.data)

    def read(self, n):
        d, self.data = self.data[:n], self.data[n:]
        return d

    def reset_input_buffer(self):
        self.resets += 1

    def close(self):
        pass


class _Hub:
    def broadcast(self, line):
        pass


class TestDaemonTiming(unittest.TestCase):
    def setUp(self):
        self.d = Daemon(Config())
        self.d.hub = _Hub()
        self.p = self.d.usb
        self.p.dev = "/dev/null"

    def test_duration_uses_monotonic(self):
        self.d.active = self.p
        self.d.link_up("RAW")
        real = time.time
        with mock.patch("time.time", lambda: real() + 33728.5), self.assertLogs("agvlink", "WARNING") as cm:
            self.d.link_down("thu")
        self.assertRegex(cm.output[0], r"MAT KET NOI sau 0\.\d s")

    def test_settle_ignores_garbage(self):
        garbage = b"\xff\xfe\x00garbage\n" * 3000          # > 115200 baud va loi khung
        self.p.port = FakePort(garbage)
        now = mono()
        self.p.settle_until = now + 5
        with self.assertNoLogs("agvlink", "WARNING"):
            self.d.read_port(self.p, now)
            self.d.select_path(now)              # dang on dinh -> khong chon duong nay
        self.assertEqual(self.p.c["frame_err"], 0)
        self.assertEqual(self.p.c["overrate"], 0)
        self.assertEqual(len(self.p.err_times), 0)
        self.assertIsNone(self.d.active)
        self.assertGreater(self.p.port.resets, 0)
        # het on dinh -> du lieu rac duoc tinh loi binh thuong
        self.d.end_settle(self.p, now + 6)
        self.p.port = FakePort(b"\xff\xfe bad\n" * 5)
        self.d.read_port(self.p, now + 6)
        self.assertEqual(self.p.c["frame_err"], 5)


if __name__ == "__main__":
    unittest.main()
