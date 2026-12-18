"""link.log luon la ASCII in duoc (byte khac -> \\xNN) va doc lai duoc khi co khoi NUL do mat dien."""
import logging
import os
import sys
import tempfile
import unittest
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from agvlink import logutil  # noqa: E402


class EscapeTest(unittest.TestCase):
    def test_ascii_unchanged(self):
        s = "usb: KET NOI OK, che do PROTO ($PING*7F) \\ ~"
        self.assertEqual(logutil.escape_nonprintable(s), s)

    def test_control_and_nonascii(self):
        self.assertEqual(logutil.escape_nonprintable("a\x00b\x1bc\x7fd"), "a\\x00b\\x1bc\\x7fd")
        self.assertEqual(logutil.escape_nonprintable("x\ny\tz\r"), "x\\x0ay\\x09z\\x0d")
        self.assertEqual(logutil.escape_nonprintable("�"), "\\xef\\xbf\\xbd")   # decode('replace')
        self.assertEqual(logutil.escape_nonprintable("\xff"), "\\xc3\\xbf")
        self.assertEqual(logutil.escape_nonprintable("\udcff"), "\\x5c\\x75\\x64\\x63\\x66\\x66")  # surrogate


class LogFileTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.cfg = SimpleNamespace(log_file=os.path.join(self.dir.name, "link.log"),
                                   log_max_bytes=1000000, log_backups=2)

    def tearDown(self):
        root = logging.getLogger("agvlink")
        for h in list(root.handlers):
            root.removeHandler(h)
            h.close()
        self.dir.cleanup()

    def test_written_file_is_printable_ascii(self):
        log = logutil.setup(self.cfg)
        logutil.event(log, "ESP_RESET", "usb: ESP32 vua reset: %s", "ets\x00\x01 �\x1b[0m")
        log.info("mau: %s", "dong 1\ndong 2")
        try:
            raise ValueError("loi\x00")
        except ValueError:
            log.exception("co traceback")
        data = open(self.cfg.log_file, "rb").read()
        for b in data:
            self.assertTrue(b == 0x0A or 0x20 <= b <= 0x7E, "byte 0x%02x" % b)
        lines = data.decode("ascii").splitlines()
        self.assertEqual(len(lines), 3)          # moi ban ghi dung 1 dong (ke ca traceback)
        self.assertIn("ets\\x00\\x01 \\xef\\xbf\\xbd\\x1b[0m", lines[0])
        self.assertIn("dong 1\\x0adong 2", lines[1])
        ents = logutil.read_entries(self.cfg)
        self.assertEqual([e.tag for e in ents], ["ESP_RESET", "INFO", "INFO"])

    def test_read_entries_skips_nul_block(self):
        # Tai hien link.log 13/11: mat dien -> khoi NUL dinh lien truoc dong START cua lan boot sau
        with open(self.cfg.log_file, "wb") as f:
            f.write(b"2026-11-13 16:30:04.117 INFO [INFO] socket: client roi (con 0)\n")
            f.write(b"\x00" * 2205)
            f.write(b"2026-11-13 17:55:06.881 INFO [START] agv-link khoi dong (pid 818)\n")
        ents = logutil.read_entries(self.cfg)
        self.assertEqual([e.tag for e in ents], ["INFO", "START"])
        self.assertEqual(ents[1].msg, "agv-link khoi dong (pid 818)")


if __name__ == "__main__":
    unittest.main()
