# -*- coding: utf-8 -*-
"""Ghi khối `camera_extrinsic:` (`ext_table.py`): chỉ đổi SỐ, giữ chú thích, có sao lưu, kiểm giới hạn.

Mọi phép thử chạy trên BẢN SAO trong thư mục tạm – KHÔNG đụng pi_nav/config/apriltag.yaml.
Chạy: cd pi_nav && python3 -m unittest discover -s tests
"""
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import ext_table                                        # noqa: E402
from cauhinh import CO_DINH                             # noqa: E402
from navconfig import load_config                       # noqa: E402

MOI = {"x_m": 0.143, "y_m": 0.0, "z_m": 0.31, "roll_deg": 0.7, "pitch_deg": -2.5, "yaw_deg": 1.25}


class TestGhi(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)
        self.p = os.path.join(self.d, "apriltag.yaml")
        shutil.copy2(CO_DINH, self.p)

    def goc(self):
        with open(self.p, encoding="utf-8") as fh:
            return fh.read()

    def test_ghi_doi_so_giu_chu_thich_va_co_sao_luu(self):
        truoc = self.goc()
        ban_sao = ext_table.ghi(self.p, MOI, "Agvtest thu")
        self.assertTrue(os.path.exists(ban_sao))
        with open(ban_sao, encoding="utf-8") as fh:
            self.assertEqual(fh.read(), truoc)          # bản sao = y nguyên bản cũ
        sau = self.goc()
        self.assertIn("ĐO THƯỚC 2026-11-21", sau)       # chú thích cũ còn nguyên
        self.assertIn("Agvtest thu", sau)
        self.assertEqual(ext_table.doc(self.p), {k: float(v) for k, v in MOI.items()})
        ext = load_config(self.p).extrinsic
        self.assertAlmostEqual(ext.t[2], 0.31, places=6)
        self.assertAlmostEqual(ext.rpy_deg[1], -2.5, places=6)
        # chỉ 6 dòng extrinsic đổi, mọi dòng khác y hệt
        a, b = truoc.splitlines(), sau.splitlines()
        self.assertEqual(len(a), len(b))
        khac = [k for k in range(len(a)) if a[k] != b[k]]
        self.assertEqual(len(khac), 6, [b[k] for k in khac])

    def test_khong_doi_thi_khong_ghi_khong_sao_luu(self):
        cu = ext_table.doc(self.p)
        truoc = sorted(os.listdir(self.d))
        self.assertEqual(ext_table.ghi(self.p, cu, "khong doi"), "")
        self.assertEqual(sorted(os.listdir(self.d)), truoc)
        self.assertEqual(self.goc().count("khong doi"), 0)

    def test_ngoai_gioi_han_thi_tu_choi_va_khong_dung_file(self):
        truoc = self.goc()
        for sai in ({**MOI, "z_m": 3.0}, {**MOI, "pitch_deg": 90.0}, {**MOI, "x_m": float("nan")}):
            with self.assertRaises(ext_table.ExtError):
                ext_table.ghi(self.p, sai)
        self.assertEqual(self.goc(), truoc)
        self.assertEqual(sorted(os.listdir(self.d)), ["apriltag.yaml"])

    def test_thieu_tham_so_thi_tu_choi(self):
        with self.assertRaises(ext_table.ExtError) as e:
            ext_table.ghi(self.p, {"x_m": 0.1})
        self.assertIn("thieu tham so", str(e.exception))

    def test_thieu_dong_trong_file_thi_tu_choi_va_khong_dung_file(self):
        with open(self.p, encoding="utf-8") as fh:
            text = fh.read()
        text = text.replace("  yaw_deg: 0.0", "  # yaw_deg da bi xoa", 1)
        with open(self.p, "w", encoding="utf-8") as fh:
            fh.write(text)
        with self.assertRaises(ext_table.ExtError) as e:
            ext_table.ghi(self.p, MOI)
        self.assertIn("yaw_deg", str(e.exception))
        self.assertEqual(self.goc(), text)

    def test_ghi_nhat_ky(self):
        log = os.path.join(self.d, "nhat_ky", "ext.log")
        ext_table.ghi(self.p, MOI, log_path=log)
        with open(log, encoding="utf-8") as fh:
            dong = fh.read()
        self.assertIn("camera_extrinsic", dong)
        self.assertIn("pitch_deg=-2.5", dong)

    def test_dong_ghi_chu_co_ngay_va_nguon(self):
        s = ext_table.dong_ghi_chu("8 diem / 16 tag")
        self.assertIn("Agvtest hieu chinh", s)
        self.assertIn("8 diem / 16 tag", s)


if __name__ == "__main__":
    unittest.main()
