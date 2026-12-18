"""Dinh dang khoi tom tat luc dang nhap: log gia 0, 1, 8 dong."""
import io
import os
import sys
import tempfile
import time
import types
import unittest
from contextlib import redirect_stdout
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from agvlink import cli, logutil  # noqa: E402

T0 = time.mktime(time.strptime("2026-11-13 08:00:00", "%Y-%m-%d %H:%M:%S"))
STATUS = "agv-link OK (usb, PROTO)"


def fake_log(n):
    """n dong su co, cach nhau 1 phut; xen ke SWITCH / LINK_DOWN, dong cuoi la LINK_DOWN."""
    out = []
    for i in range(n):
        ts = time.strftime(logutil.TS_FMT, time.localtime(T0 + 60 * i))
        tag = "LINK_DOWN" if (n - 1 - i) % 2 == 0 else "SWITCH"
        out.append("%s.000 WARNING [%s] su co %d" % (ts, tag, i))
    return out


def entries(n):
    return cli.new_entries(logutil.apply_sync_corrections(
        [logutil.parse_line(l) for l in fake_log(n)]), T0 - 1)


class TestSummaryLines(unittest.TestCase):
    def test_one(self):
        out = cli.summary_lines(entries(1), False, STATUS)
        self.assertEqual(out, [
            "== agv-link: 1 su co, 0 lan chuyen duong tu lan dang nhap truoc ==",
            "  11-13 08:00:00 [LINK_DOWN] su co 0",
            "  " + STATUS])

    def test_eight(self):
        out = cli.summary_lines(entries(8), False, STATUS)
        self.assertEqual(out, [
            "== agv-link: 4 su co, 4 lan chuyen duong tu lan dang nhap truoc ==",
            "  11-13 08:07:00 [LINK_DOWN] su co 7",
            "  ... 7 log cu hon (3 su co) tu 13:11:26 08:00:00, xem Agvlog",
            "  " + STATUS])

    def test_colors(self):
        out = cli.summary_lines(entries(8), False, STATUS, color=True)
        self.assertEqual(out[1], "  " + cli.RED + "11-13 08:07:00 [LINK_DOWN] su co 7" + cli.RST)
        self.assertEqual(out[2], "\033[2m  ... 7 log cu hon (3 su co) tu 13:11:26 08:00:00, xem Agvlog\033[0m")
        sw = cli.summary_lines(entries(8)[:-1], False, STATUS, color=True)
        self.assertTrue(sw[1].startswith("  " + cli.YEL))
        self.assertIn("[SWITCH]", sw[1])

    def test_first_login_and_ascii(self):
        out = cli.summary_lines(entries(8), True, STATUS)
        self.assertIn("trong 24 h qua", out[0])
        for ln in out:
            ln.encode("ascii")


class TestCommand(unittest.TestCase):
    """Chay cmd_login_summary tren file log gia."""

    def run_cmd(self, n):
        with tempfile.TemporaryDirectory() as d:
            log = os.path.join(d, "agv-link.log")
            with open(log, "w") as f:
                f.write("".join(l + "\n" for l in fake_log(n)))
            before = open(log).read()
            cfg = types.SimpleNamespace(log_file=log, log_backups=0, seen_file=os.path.join(d, "seen"),
                                        status_file=os.path.join(d, "none.json"),
                                        phien_file=os.path.join(d, "phien.json"))
            buf = io.StringIO()
            with mock.patch.object(cli, "_read_seen", lambda cfg: T0 - 1), redirect_stdout(buf):
                cli.cmd_login_summary(cfg, types.SimpleNamespace(peek=True, max=1))
            self.assertEqual(open(log).read(), before)       # khong dung vao log goc
            return buf.getvalue().splitlines()

    # Tu 2026-11-15 dong dau luon la dong chao phien ("Xe: NGHI ... | agv-link ..."), xem phien.py
    def test_dong_dau_la_dong_chao_phien(self):
        out = self.run_cmd(0)
        self.assertTrue(out[0].startswith("Xe: "), out)
        self.assertIn("agv-link", out[0])

    def test_zero(self):
        out = self.run_cmd(0)[1:]
        self.assertEqual(len(out), 1)
        self.assertTrue(out[0].startswith("agv-link "))

    def test_one(self):
        out = self.run_cmd(1)[1:]
        self.assertEqual(len(out), 3)
        self.assertNotIn("log cu hon", "".join(out))

    def test_eight(self):
        out = self.run_cmd(8)[1:]
        self.assertEqual(len(out), 4)
        self.assertEqual(out[1], "  11-13 08:07:00 [LINK_DOWN] su co 7")
        self.assertEqual(out[2], "  ... 7 log cu hon (3 su co) tu 13:11:26 08:00:00, xem Agvlog")
        self.assertTrue(out[3].startswith("  agv-link "))


if __name__ == "__main__":
    unittest.main()
