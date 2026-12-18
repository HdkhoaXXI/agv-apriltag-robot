"""Doc dong lenh agvlink (agvlink/cli.py) - sua loi 'agvlink' khong doi so, 2026-11-15.

Loi cu: khong doi so -> cmd_status(args) voi args khong co .json -> AttributeError.
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agvlink import cli  # noqa: E402


class TestKhongDoiSo(unittest.TestCase):
    def test_khong_doi_so_la_status(self):
        a = cli.parse_args([])
        self.assertEqual(a.cmd, "status")
        self.assertFalse(a.json)          # mac dinh cua `status`, truoc day bi thieu

    def test_khong_doi_so_van_giu_config(self):
        a = cli.parse_args(["-c", "/tmp/x.ini"])
        self.assertEqual(a.cmd, "status")
        self.assertEqual(a.config, "/tmp/x.ini")
        self.assertFalse(a.json)

    def test_main_tim_duoc_ham_cho_moi_lenh(self):
        """Bang dispatch trong main() phai co du khoa cho moi lenh con."""
        fns = {"run", "restart", "stop", "status", "log", "login-summary", "phien"}
        sub = [a for a in cli.build_parser()._subparsers._group_actions][0]
        self.assertEqual(set(sub.choices), fns)


class TestCacLenhCon(unittest.TestCase):
    def test_status_json(self):
        self.assertTrue(cli.parse_args(["status", "--json"]).json)

    def test_log_mac_dinh(self):
        a = cli.parse_args(["log"])
        self.assertEqual((a.cmd, a.n, a.follow, a.errors), ("log", 40, False, False))

    def test_login_summary_mac_dinh(self):
        a = cli.parse_args(["login-summary"])
        self.assertEqual((a.max, a.peek), (1, False))

    def test_run_verbose(self):
        self.assertTrue(cli.parse_args(["run", "-v"]).verbose)

    def test_moi_lenh_con_parse_duoc(self):
        for c in ("run", "restart", "stop", "status", "log", "login-summary"):
            self.assertEqual(cli.parse_args([c]).cmd, c)


if __name__ == "__main__":
    unittest.main()
