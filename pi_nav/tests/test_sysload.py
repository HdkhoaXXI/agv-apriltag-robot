# -*- coding: utf-8 -*-
"""CPU của agv-tag và của cả Pi (tagview/sysload.py, Pi 2.2.4): /proc giả bằng chuỗi, đồng hồ giả."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tagview"))
import sysload                                                # noqa: E402


def stat_tt(ut, st, ten="python3"):
    # trường 1..: pid (comm) state ppid pgrp session tty tpgid flags minflt cminflt majflt cmajflt utime stime ...
    return f"123 ({ten}) S 1 123 123 0 -1 4194560 100 0 0 0 {ut} {st} 0 0 20 0 11 0 5 1000 2000"


def stat_he(user, idle, system=0, iowait=0, guest=0):
    return f"cpu  {user} 0 {system} {idle} {iowait} 0 0 0 {guest} 0\ncpu0 1 2 3 4 5 6 7 8 9 10\nintr 1\n"


class Gia:
    def __init__(self):
        self.t = 100.0
        self.tt = stat_tt(0, 0)
        self.he = stat_he(0, 0)

    def doc(self, p):
        return {"/proc/self/stat": self.tt, "/proc/stat": self.he}[p]

    def dh(self):
        return self.t


class TestSysload(unittest.TestCase):
    def test_tick_tien_trinh_ten_co_khoang_trang_va_ngoac(self):
        self.assertEqual(sysload.tick_tien_trinh(stat_tt(120, 30)), 150)
        self.assertEqual(sysload.tick_tien_trinh(stat_tt(7, 3, "a b) c")), 10)

    def test_tick_he_thong_khong_cong_guest(self):
        self.assertEqual(sysload.tick_he_thong(stat_he(100, 800, system=50, iowait=50, guest=100)), (1000, 850))

    def test_lan_dau_none_roi_tinh_theo_mot_nhan(self):
        g = Gia()
        m = sysload.CpuMeter(doc=g.doc, dong_ho=g.dh, clk_tck=100)
        self.assertEqual(m.doc(), (None, None))
        g.t += 2.0
        g.tt = stat_tt(150, 50)                    # 200 tick / 100 = 2 s CPU trong 2 s thật = 100 %
        g.he = stat_he(100, 300)                   # 400 tick, rảnh 300 -> bận 25 %
        pct, sys_ = m.doc()
        self.assertAlmostEqual(pct, 100.0)
        self.assertAlmostEqual(sys_, 25.0)
        g.t += 1.0
        g.tt = stat_tt(150 + 200, 50 + 100)        # 3 s CPU trong 1 s = 300 % (nhiều nhân)
        g.he = stat_he(100 + 400, 300)
        pct, sys_ = m.doc()
        self.assertAlmostEqual(pct, 300.0)
        self.assertAlmostEqual(sys_, 100.0)

    def test_hoi_don_dap_thi_tra_lai_so_cu(self):
        g = Gia()
        m = sysload.CpuMeter(doc=g.doc, dong_ho=g.dh, clk_tck=100)
        m.doc()
        g.t += 1.0
        g.tt = stat_tt(50, 0)
        g.he = stat_he(50, 50)
        a = m.doc()
        g.t += 0.1
        g.tt = stat_tt(999, 0)
        self.assertEqual(m.doc(), a)

    def test_loi_doc_hoac_dong_cpu_hong_tra_none(self):
        def hong(p):
            raise OSError("khong co /proc")
        self.assertEqual(sysload.CpuMeter(doc=hong).doc(), (None, None))
        self.assertEqual(sysload.CpuMeter(doc=lambda p: "rac").doc(), (None, None))

    def test_doc_that_chay_duoc(self):
        m = sysload.CpuMeter(toi_thieu=0.0)
        self.assertEqual(m.doc(), (None, None))
        sum(i * i for i in range(300000))
        pct, sys_ = m.doc()
        self.assertTrue(pct is None or pct >= 0)
        self.assertTrue(sys_ is None or 0 <= sys_ <= 100)


if __name__ == "__main__":
    unittest.main()
