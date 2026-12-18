"""Lenh `Agvlink restart` / `Agvlink stop` (agvlink/cli.py) - them 2026-11-22.

Khong cham systemctl / cong serial that: thay the cli.service_action va cli.load_status.
"""

import io
import os
import sys
import unittest
from contextlib import redirect_stdout
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agvlink import cli  # noqa: E402


class Cfg:
    """Config gia - cac lenh nay chi can status_file / phien_file."""
    status_file = "/khong/co/status.json"
    phien_file = "/khong/co/phien.json"


def _args(**kw):
    from types import SimpleNamespace
    kw.setdefault("config", None)
    return SimpleNamespace(**kw)


class Goi:
    """Ghi lai cac lan goi service_action."""

    def __init__(self, rc=0):
        self.calls = []
        self.rc = rc

    def __call__(self, action):
        self.calls.append(action)
        return self.rc


def _status(mode="PROTO", state="UP", sta=None):
    return {"state": state, "mode": mode, "active": "gpio", "last_sta_mode": sta}


class TestStop(unittest.TestCase):
    def _chay(self, sta, yes=False, tra_loi=None, rc=0):
        goi = Goi(rc)
        with mock.patch.object(cli, "service_action", goi), \
             mock.patch.object(cli, "load_status", lambda cfg: (_status(sta=sta), "")), \
             mock.patch("builtins.input", lambda *a: tra_loi if tra_loi is not None else ""):
            out = io.StringIO()
            with redirect_stdout(out):
                ma = cli.cmd_stop(Cfg(), _args(yes=yes))
        return ma, goi.calls, out.getvalue()

    def test_idle_khong_hoi_va_dung_ngay(self):
        with mock.patch("builtins.input", side_effect=AssertionError("khong duoc hoi")):
            goi = Goi()
            with mock.patch.object(cli, "service_action", goi), \
                 mock.patch.object(cli, "load_status", lambda cfg: (_status(sta="IDLE"), "")):
                with redirect_stdout(io.StringIO()):
                    ma = cli.cmd_stop(Cfg(), _args(yes=False))
        self.assertEqual((ma, goi.calls), (0, ["stop"]))

    def test_khong_doc_duoc_status_thi_khong_hoi(self):
        with mock.patch("builtins.input", side_effect=AssertionError("khong duoc hoi")):
            goi = Goi()
            with mock.patch.object(cli, "service_action", goi), \
                 mock.patch.object(cli, "load_status", lambda cfg: (None, "khong chay")):
                with redirect_stdout(io.StringIO()):
                    ma = cli.cmd_stop(Cfg(), _args(yes=False))
        self.assertEqual((ma, goi.calls), (0, ["stop"]))

    def test_run_hoi_tra_loi_N_thi_khong_goi_systemctl(self):
        for sta in ("RUN", "PAUSE"):
            for tl in ("", "n", "N", "khong"):
                ma, calls, out = self._chay(sta, tra_loi=tl)
                self.assertEqual(calls, [], (sta, tl))
                self.assertNotEqual(ma, 0, (sta, tl))
                self.assertIn("watchdog 500 ms", out)

    def test_run_tra_loi_y_thi_goi(self):
        ma, calls, out = self._chay("RUN", tra_loi="y")
        self.assertEqual((ma, calls), (0, ["stop"]))

    def test_run_voi_yes_thi_khong_hoi_va_goi(self):
        with mock.patch("builtins.input", side_effect=AssertionError("khong duoc hoi")):
            goi = Goi()
            with mock.patch.object(cli, "service_action", goi), \
                 mock.patch.object(cli, "load_status", lambda cfg: (_status(sta="RUN"), "")):
                out = io.StringIO()
                with redirect_stdout(out):
                    ma = cli.cmd_stop(Cfg(), _args(yes=True))
        self.assertEqual((ma, goi.calls), (0, ["stop"]))
        self.assertIn("watchdog 500 ms", out.getvalue())

    def test_systemctl_loi_thi_ma_khac_0(self):
        ma, calls, out = self._chay("IDLE", yes=True, rc=1)
        self.assertEqual(calls, ["stop"])
        self.assertNotEqual(ma, 0)

    def test_nhac_bat_lai_bang_restart(self):
        ma, calls, out = self._chay("IDLE", yes=True)
        self.assertIn("Agvlink restart", out)


class TestRestart(unittest.TestCase):
    def test_len_proto_thi_in_trang_thai_va_ma_0(self):
        goi = Goi()
        xem = []
        with mock.patch.object(cli, "service_action", goi), \
             mock.patch.object(cli, "load_status", lambda cfg: (_status(), "")), \
             mock.patch.object(cli, "cmd_status", lambda cfg, a: xem.append(a.json) or 0), \
             mock.patch.object(cli.time, "sleep", side_effect=AssertionError("khong duoc cho")):
            with redirect_stdout(io.StringIO()):
                ma = cli.cmd_restart(Cfg(), _args(timeout=20.0))
        self.assertEqual((ma, goi.calls, xem), (0, ["restart"], [False]))

    def test_qua_timeout_thi_ma_khac_0_va_van_in_trang_thai(self):
        goi = Goi()
        xem = []
        with mock.patch.object(cli, "service_action", goi), \
             mock.patch.object(cli, "load_status", lambda cfg: (_status(mode="RAW"), "")), \
             mock.patch.object(cli, "cmd_status", lambda cfg, a: xem.append(a.json) or 1):
            out = io.StringIO()
            with redirect_stdout(out):
                ma = cli.cmd_restart(Cfg(), _args(timeout=0.0))
        self.assertNotEqual(ma, 0)
        self.assertEqual((goi.calls, xem), (["restart"], [False]))
        self.assertIn("CHUA len PROTO", out.getvalue())

    def test_systemctl_loi_thi_khong_cho_proto(self):
        goi = Goi(rc=1)
        with mock.patch.object(cli, "service_action", goi), \
             mock.patch.object(cli, "load_status", side_effect=AssertionError("khong duoc doc")), \
             mock.patch.object(cli.time, "sleep", side_effect=AssertionError("khong duoc cho")):
            out = io.StringIO()
            with redirect_stdout(out):
                ma = cli.cmd_restart(Cfg(), _args(timeout=20.0))
        self.assertNotEqual(ma, 0)
        self.assertEqual(goi.calls, ["restart"])


class TestHelpKhongChayGi(unittest.TestCase):
    """--help cua moi lenh con KHONG duoc goi subprocess (docs/HELP_TEMPLATE.md)."""

    def test_help_khong_goi_subprocess(self):
        ap = cli.build_parser()
        for argv in ([], ["restart"], ["stop"], ["status"], ["log"], ["phien"], ["run"]):
            with mock.patch.object(cli.subprocess, "run",
                                   side_effect=AssertionError("--help khong duoc chay gi")), \
                 mock.patch.object(cli, "service_action",
                                   side_effect=AssertionError("--help khong duoc chay gi")):
                with redirect_stdout(io.StringIO()):
                    with self.assertRaises(SystemExit) as e:
                        ap.parse_args(argv + ["--help"])
            self.assertEqual(e.exception.code, 0, argv)

    def test_main_khong_chay_gi_khi_help(self):
        with mock.patch.object(cli.subprocess, "run",
                               side_effect=AssertionError("--help khong duoc chay gi")):
            with redirect_stdout(io.StringIO()):
                with self.assertRaises(SystemExit):
                    cli.main(["stop", "--help"])


class TestDocDongLenh(unittest.TestCase):
    def test_mac_dinh(self):
        a = cli.parse_args(["restart"])
        self.assertEqual((a.cmd, a.timeout), ("restart", 20.0))
        self.assertEqual(cli.parse_args(["restart", "-t", "40"]).timeout, 40.0)
        self.assertFalse(cli.parse_args(["stop"]).yes)
        self.assertTrue(cli.parse_args(["stop", "-y"]).yes)
        self.assertTrue(cli.parse_args(["stop", "--yes"]).yes)


if __name__ == "__main__":
    unittest.main()
