"""Dong "Chan UART" trong `agvlink status` (G3 GPIO UART, 2026-11-15).

Doc duoc -> in nguyen van chuoi; khong doc duoc -> "khong doc duoc (can root)", khong crash.
"""

import io
import json
import os
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stdout

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agvlink import cli  # noqa: E402


class _Args:
    json = False


def _st(**kw):
    st = {
        "pid": 1, "updated_mono": time.monotonic(), "updated_wall": 0.0, "run_s": 10.0, "time_synced": True,
        "active": "gpio", "state": "UP", "mode": "PROTO", "up_s": 5.0, "rtt_ms": 4.2,
        "switches": 1, "esp_resets": 0, "ever_up": True, "last_sta_mode": "IDLE",
        "reopens": 0, "link_resets": 0, "gpio_enabled": True, "rx0_busy": False,
        "uart_pins": "GPIO14 alt0 hi | GPIO15 alt0 hi",
        "clients": 0, "dropped_tx": 0, "sock": "/tmp/esp.sock", "pty": "/tmp/esp",
        "paths": {n: {"dev": "/dev/x", "open": True, "rx_alive": True, "bad_for_s": 0.0,
                      "fail_streak": 0, "settle_s": 0.0, "counters": {}} for n in ("usb", "gpio")},
    }
    st.update(kw)
    return st


def _run(st):
    with tempfile.TemporaryDirectory() as d:
        f = os.path.join(d, "status.json")
        with open(f, "w") as fh:
            json.dump(st, fh)
        cfg = type("C", (), {"status_file": f,
                             "phien_file": os.path.join(d, "phien.json")})()
        out = io.StringIO()
        with redirect_stdout(out):
            rc = cli.cmd_status(cfg, _Args())
        return rc, out.getvalue()


class TestChanUart(unittest.TestCase):
    def test_in_duoc_che_do_chan(self):
        rc, out = _run(_st())
        self.assertEqual(rc, 0)
        self.assertIn("Chan UART  : GPIO14 alt0 hi | GPIO15 alt0 hi", out)

    def test_khong_doc_duoc_thi_khong_crash(self):
        rc, out = _run(_st(uart_pins=None))
        self.assertEqual(rc, 0)
        self.assertIn("Chan UART  : khong doc duoc (can root)", out)

    def test_thieu_khoa_uart_pins_van_chay(self):
        st = _st()
        del st["uart_pins"]
        rc, out = _run(st)
        self.assertEqual(rc, 0)
        self.assertIn("khong doc duoc (can root)", out)

    def test_gpio_tat_va_khong_doc_duoc_thi_bo_dong(self):
        rc, out = _run(_st(gpio_enabled=False, uart_pins=None))
        self.assertEqual(rc, 0)
        self.assertNotIn("Chan UART", out)


if __name__ == "__main__":
    unittest.main()
