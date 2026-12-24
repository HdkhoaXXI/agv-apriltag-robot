# -*- coding: utf-8 -*-
"""Xuất cấu hình QUÉT TAG (config_scan.h): mã quét ổn định / đổi theo điểm, header khớp, luật điểm, fwstore --ma-quet."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import test_lap_duong as ld            # đặt đường dẫn + hàng rào phần cứng  # noqa: F401
import xuat_phong
import xuat_quet
from lap_duong import tuong_phong as T

KHUNG = T.chu_nhat(T.KHUNG_FW)
REPO = Path(__file__).resolve().parent.parent.parent
FWSTORE = REPO / "ESP32_AGV" / "tools" / "fwstore.py"


def cell(i, j, huong):
    x, y = T.tam_o(i, j)
    return {"i": i, "j": j, "x_mm": x, "y_mm": y, "huong": huong}


def ke_hoach():
    return {"diem": [cell(2, 2, [0, 90]), cell(8, 2, [90]), cell(8, 5, [180]), cell(5, 5, [-90]), cell(2, 2, [])],
            "so_vong": 2, "dung_ms": 3000}


class TestXuatQuet(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.addCleanup(self.d.cleanup)
        self.scan_h = Path(self.d.name) / "config_scan.h"
        k, _, _ = xuat_phong.kiem_khung(KHUNG)
        self.ma_k = xuat_phong.ma_khung(k)

    def test_ma_quet_on_dinh_va_doi_khi_doi_diem(self):
        a = xuat_quet.ma_quet("5b819dc3", ke_hoach()["diem"])
        self.assertEqual(a, xuat_quet.ma_quet("5b819dc3", ke_hoach()["diem"]))
        self.assertRegex(a, r"^[0-9a-f]{8}$")
        kh = ke_hoach()
        kh["diem"][1]["huong"] = [91]
        self.assertNotEqual(a, xuat_quet.ma_quet("5b819dc3", kh["diem"]))
        kh = ke_hoach()
        kh["diem"][1] = cell(7, 2, [90])
        self.assertNotEqual(a, xuat_quet.ma_quet("5b819dc3", kh["diem"]))
        self.assertNotEqual(a, xuat_quet.ma_quet("00000000", ke_hoach()["diem"]))

    def test_header_ghi_ma_dung(self):
        r = xuat_quet.viet(ke_hoach(), KHUNG, self.scan_h, "p.json", "t")
        self.assertEqual(xuat_quet.doc_header(self.scan_h), (self.ma_k, r["ma_quet"]))
        s = self.scan_h.read_text()
        self.assertIn("#define SCAN_POINTS_N 5", s)
        self.assertIn("{%d, %d, 2, {0, 90, 0, 0}}" % tuple(T.tam_o(2, 2)), s)
        self.assertTrue(s.isascii())

    def test_diem_sai_bi_tu_choi(self):
        kh = ke_hoach()
        kh["diem"][1] = cell(10, 7, [0])               # ô cấm quay tại chỗ
        with self.assertRaises(xuat_quet.LoiQuet):
            xuat_quet.noi_dung(kh, KHUNG)
        self.assertFalse(self.scan_h.exists())

    def test_ten_ban_hop_le_ca_khi_ten_phong_dai(self):
        from importlib import import_module
        fwstore = import_module("fwstore")
        t = xuat_quet.ten_ban("1.9.0-quet", "p" * 24, "abcd1234")
        self.assertTrue(fwstore.la_ten_ban(t), t)
        self.assertTrue(t.startswith("fm1.9.0-quet-"))

    def test_fwstore_nhan_ma_quet(self):
        out = subprocess.run([sys.executable, str(FWSTORE), "them", "--help"], capture_output=True, text=True,
                             check=True).stdout
        self.assertIn("--ma-quet", out)
        import fwstore
        self.assertIn("ma_quet", fwstore.them.__code__.co_varnames)


if __name__ == "__main__":
    unittest.main()
