"""Thang bac tu phuc hoi (agvlink/recover.py) - sua khoi dong nguoi 2026-11-14."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agvlink import recover  # noqa: E402


def plan(streak, ever_up=False, mode=None, resets=0, since=1e9, max_resets=5, gap=60, enabled=True,
         saw_frame=False, sta_asks=0, min_sta_asks=0):
    return recover.plan_recovery(streak, ever_up, mode, resets, since, max_resets, gap, enabled,
                                 saw_frame=saw_frame, sta_asks=sta_asks, min_sta_asks=min_sta_asks)


class TestLadder(unittest.TestCase):
    def test_bac_1_2_3_roi_quay_lai(self):
        self.assertEqual(plan(1)[0], recover.REOPEN)
        self.assertEqual(plan(2)[0], recover.BAUD)
        self.assertEqual(plan(3)[0], recover.RESET)
        self.assertEqual(plan(4)[0], recover.REOPEN)
        self.assertEqual(plan(5)[0], recover.BAUD)
        self.assertEqual(plan(6)[0], recover.RESET)

    def test_streak_0_hoac_am_khong_vo(self):
        self.assertEqual(plan(0)[0], recover.REOPEN)
        self.assertEqual(plan(-3)[0], recover.REOPEN)

    def test_ly_do_luon_co_chu(self):
        for s in range(1, 7):
            self.assertTrue(plan(s)[1].strip())


class TestDieuKienReset(unittest.TestCase):
    def test_chua_tung_up_va_khong_biet_gi_thi_duoc_reset(self):
        """Khong co mode, khong co khung hop le, khong bat che do hoi GET,STA -> nhu truoc."""
        act, why = plan(3, ever_up=False, mode=None)
        self.assertEqual(act, recover.RESET)
        self.assertIn("chua tung UP", why)

    # ---- E-13 (nguoi dung duyet 2026-11-22): daemon MOI khong duoc reset ESP dang song ----
    def test_chua_tung_up_nhung_xe_dang_PAUSE_thi_KHONG_reset(self):
        """Loi cu: hang rao la `ever_up and ...` nen daemon moi (sau khi Pi reboot) reset ca xe dang PAUSE."""
        for m in ("RUN", "PAUSE", "READY"):
            act, why = plan(3, ever_up=False, mode=m)
            self.assertEqual(act, recover.REOPEN, m)
            self.assertIn("CAN RESET NHUNG XE DANG %s" % m, why)

    def test_con_nhan_duoc_khung_hop_le_thi_KHONG_reset_o_moi_mode(self):
        for m in (None, "IDLE", "DONE", "FAULT"):
            act, why = plan(3, ever_up=False, mode=m, saw_frame=True)
            self.assertEqual(act, recover.REOPEN, m)
            self.assertIn("dang song", why)
        # Mode RUN cung khong reset, nhung ly do la hang rao (a2) - bao ro "XE DANG RUN"
        self.assertEqual(plan(3, ever_up=False, mode="RUN", saw_frame=True)[0], recover.REOPEN)

    def test_chua_tung_up_thi_phai_hoi_GET_STA_du_so_lan_truoc_khi_reset(self):
        for k in range(3):
            act, why = plan(3, ever_up=False, sta_asks=k, min_sta_asks=3)
            self.assertEqual(act, recover.ASK_STA, k)
            self.assertIn("lan %d/3" % (k + 1), why)
        act, why = plan(3, ever_up=False, sta_asks=3, min_sta_asks=3)
        self.assertEqual(act, recover.RESET)
        self.assertIn("im lang sau 3 lan hoi", why)

    def test_da_up_thi_khong_hoi_lai_nua(self):
        """Da tung UP + $STA cuoi la IDLE -> van reset ngay nhu truoc, khong qua buoc hoi."""
        self.assertEqual(plan(3, ever_up=True, mode="IDLE", sta_asks=0, min_sta_asks=3)[0], recover.RESET)

    def test_da_up_va_idle_done_fault_thi_duoc_reset(self):
        for m in ("IDLE", "DONE", "FAULT"):
            self.assertEqual(plan(3, ever_up=True, mode=m)[0], recover.RESET)

    def test_da_up_va_dang_run_pause_thi_khong_reset(self):
        for m in ("RUN", "PAUSE"):
            act, why = plan(3, ever_up=True, mode=m)
            self.assertEqual(act, recover.REOPEN)
            self.assertIn("CAN RESET NHUNG XE DANG %s" % m, why)

    def test_da_up_nhung_khong_ro_trang_thai_thi_khong_reset(self):
        act, why = plan(3, ever_up=True, mode=None)
        self.assertEqual(act, recover.REOPEN)
        self.assertIn("KHONG RO", why)

    def test_da_up_va_READY_thi_khong_reset(self):
        self.assertEqual(plan(3, ever_up=True, mode="READY")[0], recover.REOPEN)


class TestGioiHanTanSo(unittest.TestCase):
    def test_tran_so_lan_reset(self):
        act, why = plan(3, resets=5, max_resets=5)
        self.assertEqual(act, recover.REOPEN)
        self.assertIn("tran 5", why)
        self.assertEqual(plan(3, resets=4, max_resets=5)[0], recover.RESET)

    def test_khoang_cach_toi_thieu(self):
        act, why = plan(3, resets=1, since=10, gap=60)
        self.assertEqual(act, recover.REOPEN)
        self.assertIn("toi thieu 60", why)
        self.assertEqual(plan(3, resets=1, since=61, gap=60)[0], recover.RESET)

    def test_tat_bang_cau_hinh(self):
        act, why = plan(3, enabled=False)
        self.assertEqual(act, recover.REOPEN)
        self.assertIn("bi tat", why)


class TestCauHinh(unittest.TestCase):
    def test_config_co_du_tham_so_moi(self):
        from agvlink.config import Config
        c = Config(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "config.ini"))
        self.assertGreater(c.open_delay_s, 0)
        self.assertLessEqual(c.settle_s, 3)
        self.assertLessEqual(c.retry_cold_max_s, c.retry_max_s)
        self.assertGreaterEqual(c.garbage_min_lines, 1)
        self.assertTrue(c.esp_reset_enabled)
        # 2026-11-16: BAT nac reset ESP tren duong gpio cho XE MOI (dung chung esp_boot.py).
        # Duong usb (xe cu) khong dung 2 chan nay - no reset qua RTS cua CP2102.
        self.assertTrue(c.esp_reset_gpio)
        self.assertGreaterEqual(c.esp_reset_gap_s, 60)
        self.assertEqual((c.esp_reset_win_max, c.esp_reset_win_s), (3, 600.0))
        # E-13 (2026-11-22): hang rao "ESP con song" truoc moi lan reset
        self.assertGreater(c.esp_alive_s, 0)
        self.assertGreaterEqual(c.esp_sta_asks, 1)

    def test_ngan_sach_15_s(self):
        """Nghiem thu: PROTO <= 15 s. Tinh ca 2 bac dau (mo lai cong + nhap baud) van phai < 15 s.

        Bac 3 (reset ESP) di kem mot lan boot ESP nen co the toi ~25 s - ghi ro trong README.
        """
        from agvlink.config import Config
        c = Config(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "config.ini"))
        per_step = 0.5 + c.settle_s + max(c.raw_alive_s, c.max_timeouts * c.heartbeat_s)
        self.assertLess(c.open_delay_s + 2 * per_step + c.retry_min_s, 15.0)
        # truong hop thuong (mo cong mot lan la xong) phai that nhanh
        self.assertLess(c.open_delay_s + c.settle_s + c.heartbeat_s, 6.0)


if __name__ == "__main__":
    unittest.main()
