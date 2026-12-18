"""Mau tro giup dung chung (agvlink/help_fmt.py, docs/HELP_TEMPLATE.md)."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agvlink import help_fmt  # noqa: E402

# chuoi tieng Anh mac dinh cua argparse - khong duoc xuat hien nua
ANH = ("usage:", "options:", "positional arguments:",
       "show this help message and exit", "optional arguments:")


def _parser():
    ap = help_fmt.make_parser(
        "Agvtest", "Lenh thu nghiem",
        dung=["Agvtest [tuy chon] <ten>", "Agvtest --help"],
        vi_du=[("Agvtest abc", "chay voi ten abc")],
        luu_y=["Chi doc, khong cham GPIO"],
        xem_them=["Agvlink --help", "docs/HELP_TEMPLATE.md"],
    )
    ap.add_argument("ten", help="Ten can xu ly")
    ap.add_argument("-n", type=int, default=7, help="So lan (mac dinh: 7)")
    return ap


class TestMau(unittest.TestCase):
    def test_dong_dau_la_ten_va_mo_ta(self):
        self.assertEqual(_parser().format_help().splitlines()[0],
                         "Agvtest - Lenh thu nghiem")

    def test_prog_la_ten_lenh_tat(self):
        self.assertEqual(_parser().prog, "Agvtest")

    def test_nhan_tieng_viet(self):
        h = _parser().format_help()
        for nhan in ("Dung:", "Tham so:", "Tuy chon:", "Vi du:", "Luu y:", "Xem them:"):
            self.assertIn(nhan, h, nhan)

    def test_khong_con_chuoi_tieng_anh(self):
        h = _parser().format_help()
        for s in ANH:
            self.assertNotIn(s, h, s)

    def test_help_mo_ta_tieng_viet(self):
        self.assertIn("-h, --help", _parser().format_help())
        self.assertIn(help_fmt.HELP_HELP, _parser().format_help())

    def test_moi_dang_goi_mot_dong(self):
        h = _parser().format_help()
        self.assertIn("Dung:  Agvtest [tuy chon] <ten>\n       Agvtest --help", h)

    def test_dong_khong_qua_100_ky_tu(self):
        for d in _parser().format_help().splitlines():
            self.assertLessEqual(len(d), 100, d)

    def test_thu_tu_muc_co_dinh(self):
        h = _parser().format_help()
        vt = [h.index(x) for x in ("Dung:", "Tham so:", "Tuy chon:", "Vi du:", "Luu y:", "Xem them:")]
        self.assertEqual(vt, sorted(vt), h)

    def test_thieu_muc_thi_bo_tieu_de(self):
        ap = help_fmt.make_parser("Agvtest", "Lenh thu nghiem")
        h = ap.format_help()
        for nhan in ("Tham so:", "Vi du:", "Luu y:", "Xem them:"):
            self.assertNotIn(nhan, h, nhan)
        self.assertIn("Tuy chon:", h)   # luon co -h

    def test_lenh_con_dung_nhan_tieng_viet_va_dung_truoc_tham_so(self):
        ap = help_fmt.make_parser("Agvtest", "Lenh thu nghiem")
        sub = help_fmt.add_subparsers(ap)
        help_fmt.add_parser(sub, "log", "Agvtest log", "Xem log")
        h = ap.format_help()
        self.assertIn("Lenh con:", h)
        self.assertLess(h.index("Lenh con:"), h.index("Tuy chon:"))

    def test_lenh_con_cung_theo_mau(self):
        ap = help_fmt.make_parser("Agvtest", "Lenh thu nghiem")
        sub = help_fmt.add_subparsers(ap)
        p = help_fmt.add_parser(sub, "log", "Agvtest log", "Xem log",
                                xem_them=["Agvlog --help"])
        h = p.format_help()
        self.assertEqual(h.splitlines()[0], "Agvtest log - Xem log")
        for s in ANH:
            self.assertNotIn(s, h, s)

    def test_loi_tham_so_bang_tieng_viet(self):
        ap = _parser()
        with self.assertRaises(SystemExit):
            ap.parse_args(["--khong-co"])


class TestHelpAll(unittest.TestCase):
    """`--help-all`: co ky thuat chi hien o day, nhung VAN hoat dong (xem Agvflash)."""

    def _ap(self):
        ap = help_fmt.make_parser(
            "Thu", "Lenh thu", dung=["Thu [tuy chon]"],
            vi_du=[("Thu -a", "ngan")], luu_y=["luu y ngan"],
            help_all=True, vi_du_them=[("Thu --sau", "chi o help-all")],
            luu_y_them=["luu y dai"], xem_them_them=["tai lieu.md"])
        ap.add_argument("-a", action="store_true", help="co hien")
        help_fmt.an_co(ap, "--sau", action="store_true", help="co AN")
        return ap

    def test_co_an_khong_hien_o_help_ngan(self):
        txt = self._ap().format_help()
        self.assertIn("co hien", txt)
        self.assertNotIn("--sau", txt)
        self.assertNotIn("co AN", txt)

    def test_co_an_hien_o_help_all(self):
        txt = self._ap().format_help_all()
        self.assertIn("--sau", txt)
        self.assertIn("co AN", txt)
        self.assertIn("co hien", txt)

    def test_co_an_van_phan_tich_duoc(self):
        self.assertTrue(self._ap().parse_args(["--sau"]).sau)

    def test_vi_du_luu_y_them_chi_o_help_all(self):
        ap = self._ap()
        ngan, day_du = ap.format_help(), ap.format_help_all()
        for x in ("luu y dai", "chi o help-all", "tai lieu.md"):
            self.assertNotIn(x, ngan, x)
            self.assertIn(x, day_du, x)
        self.assertIn("luu y ngan", ngan)

    def test_help_all_khong_lam_thay_doi_help_ngan(self):
        ap = self._ap()
        a = ap.format_help()
        ap.format_help_all()
        self.assertEqual(ap.format_help(), a)

    def test_an_help_thi_bo_dong_h_help(self):
        ap = self._ap()
        help_fmt.an_help(ap, "-h", "--help")
        self.assertNotIn(help_fmt.HELP_HELP, ap.format_help())
        self.assertIn(help_fmt.HELP_HELP, ap.format_help_all())

    def test_dat_help_doi_mo_ta(self):
        ap = self._ap()
        help_fmt.dat_help(ap, "--help-all", "mo ta moi")
        self.assertIn("mo ta moi", ap.format_help())

    def test_khong_co_help_all_thi_khong_them_co(self):
        ap = help_fmt.make_parser("Thu", "x")
        self.assertNotIn("--help-all", ap.format_help())


if __name__ == "__main__":
    unittest.main()