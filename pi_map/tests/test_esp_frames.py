# -*- coding: utf-8 -*-
"""Test lớp phân tích khung ESP (`esp_frames`) – dòng giả cho MỌI loại khung tự phát.

Khung giả dựng bằng `agvlink.protocol.build` (checksum thật) nên nếu giao thức đổi, test đỏ.
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "pi_link"))

import esp_frames
import live_state
from agvlink import protocol


def line(cmd, *f):
    return protocol.build(cmd, *f)


class TestOdoSta(unittest.TestCase):
    def test_odo(self):
        d = esp_frames.parse_line(line("ODO", 12345, -120, 45, 1570, 118, -3))
        self.assertEqual(d["kind"], "ODO")
        self.assertEqual((d["t_ms"], d["x_mm"], d["y_mm"]), (12345, -120.0, 45.0))
        self.assertEqual((d["th_mrad"], d["v_mm_s"], d["w_mrad_s"]), (1570.0, 118.0, -3.0))

    def test_sta(self):
        d = esp_frames.parse_line(line("STA", 900, "RUN", 2, 5, 0, 0, 3))
        self.assertEqual((d["kind"], d["mode"], d["path_idx"], d["path_len"]), ("STA", "RUN", 2, 5))
        self.assertEqual((d["err_hex"], d["uart_err"], d["loc"]), ("0", 0, 3))

    def test_pwr_thieu_truong(self):
        d = esp_frames.parse_line(line("PWR", 1000, 3870, "", ""))
        self.assertEqual((d["kind"], d["batt_mv"], d["cur_ma"]), ("PWR", 3870, None))
        d = esp_frames.parse_line(line("PWR", 1000, "", "", ""))   # xe cũ: không đo pin
        self.assertIsNone(d["batt_mv"])

    def test_pwr_4_truong_firmware_cu(self):
        """Khung 4 trường (firmware trước bản 5.22) vẫn đọc được: pin 3S = None, không lỗi."""
        d = esp_frames.parse_line(line("PWR", 1000, 3870, 120, 1450))
        self.assertEqual((d["batt_mv"], d["cur_ma"], d["pow_mw"]), (3870, 120, 1450))
        self.assertIsNone(d["batt3s_mv"])

    def test_pwr_5_truong(self):
        """Bản 5.22: trường 5 = áp pin 3S của motor; 4 trường đầu giữ nguyên nghĩa."""
        d = esp_frames.parse_line(line("PWR", 2000, 3720, -850, -10200, 11950))
        self.assertEqual((d["batt_mv"], d["cur_ma"], d["pow_mw"], d["batt3s_mv"]),
                         (3720, -850, -10200, 11950))

    def test_pwr_mat_ina_3_truong_rong(self):
        """Mất INA219: 3 trường sau RỖNG -> None, TUYỆT ĐỐI không thành 0 (0 = pin kiệt)."""
        d = esp_frames.parse_line(line("PWR", 3000, 3500, "", "", ""))
        self.assertEqual(d["batt_mv"], 3500)
        for k in ("cur_ma", "pow_mw", "batt3s_mv"):
            self.assertIsNone(d[k], k)

    def test_evt_i2c_lost_back(self):
        d = esp_frames.parse_line(line("EVT", 10, "I2C_LOST", "INA219"))
        self.assertEqual((d["code"], d["dev"], d["bad"]), ("I2C_LOST", "INA219", True))
        d = esp_frames.parse_line(line("EVT", 20, "I2C_BACK", "MPU6050"))
        self.assertEqual((d["code"], d["dev"], d["bad"]), ("I2C_BACK", "MPU6050", False))

    def test_evt_bat3s(self):
        """Pin 3S (bản 5.23): BAT3S_CRIT là sự kiện XẤU, BAT3S_LOW chỉ là cảnh báo.

        Hai mã này KHÁC HẲN LOWBAT / BATT_CRIT (pin 1S cấp cho Pi) – không được lẫn.
        """
        d = esp_frames.parse_line(line("EVT", 100, "BAT3S_LOW", 10450))
        self.assertEqual((d["code"], d["mv"], d["bad"]), ("BAT3S_LOW", 10450, False))
        d = esp_frames.parse_line(line("EVT", 200, "BAT3S_CRIT", 9850))
        self.assertEqual((d["code"], d["mv"], d["bad"]), ("BAT3S_CRIT", 9850, True))
        # Pin 1S giữ nguyên nghĩa cũ
        d = esp_frames.parse_line(line("EVT", 300, "LOWBAT", 3480))
        self.assertEqual((d["code"], d["mv"], d["bad"]), ("LOWBAT", 3480, False))
        d = esp_frames.parse_line(line("EVT", 400, "BATT_CRIT", 3290))
        self.assertEqual((d["code"], d["mv"], d["bad"]), ("BATT_CRIT", 3290, True))

    def test_boot(self):
        d = esp_frames.parse_line(line("BOOT", 5, "0.9.0", "NEW", 31, 1, "MAP"))
        self.assertEqual((d["kind"], d["fw"], d["board"], d["run_mode"]), ("BOOT", "0.9.0", "NEW", "MAP"))


class TestEvt(unittest.TestCase):
    def test_node(self):
        d = esp_frames.parse_line(line("EVT", 100, "NODE", 2, 7, 4, 13))
        self.assertEqual((d["code"], d["idx"], d["i"], d["j"], d["err_mm"]), ("NODE", 2, 7, 4, 13))
        self.assertFalse(d["bad"])

    def test_path_done(self):
        d = esp_frames.parse_line(line("EVT", 100, "PATH_DONE", 860, 130, 20, 29))
        self.assertEqual((d["code"], d["x_mm"], d["y_mm"], d["th_mrad"], d["err_mm"]),
                         ("PATH_DONE", 860, 130, 20, 29))

    def test_pose_fix_moi_kieu(self):
        for kind in ("SET", "BLEND", "HOLD"):
            d = esp_frames.parse_line(line("EVT", 1, "POSE_FIX", 11, -4, 9, kind))
            self.assertEqual((d["kind"], d["code"], d["fix_kind"]), ("EVT", "POSE_FIX", kind))
            self.assertEqual((d["dx_mm"], d["dy_mm"], d["dth_mrad"]), (11, -4, 9))
            self.assertFalse(d["bad"])

    def test_pose_jump_va_pause_la_do(self):
        d = esp_frames.parse_line(line("EVT", 1, "POSE_JUMP", 200, 10, 300, 2))
        self.assertEqual((d["code"], d["n"]), ("POSE_JUMP", 2))
        self.assertTrue(d["bad"])
        d = esp_frames.parse_line(line("EVT", 1, "PAUSE", "TOF", 3))
        self.assertEqual((d["code"], d["why"], d["path_idx"]), ("PAUSE", "TOF", 3))
        self.assertTrue(d["bad"])

    def test_an_toan(self):
        cases = {
            "LIMIT": (("L",), {"side": "L"}, True),
            "TOF_FAIL": ((), {}, True),
            "LOWBAT": ((3480,), {"mv": 3480}, False),
            "BATT_CRIT": ((3290,), {"mv": 3290}, True),
            "PI_LOST": ((), {}, True),
            "PI_BACK": ((312,), {"lost_s": 312}, False),
        }
        for code, (args, want, bad) in cases.items():
            d = esp_frames.parse_line(line("EVT", 7, code, *args))
            self.assertEqual(d["code"], code)
            self.assertEqual(d["bad"], bad, code)
            for k, v in want.items():
                self.assertEqual(d[k], v, code)

    def test_ma_la_giu_truong_tho(self):
        d = esp_frames.parse_line(line("EVT", 7, "MA_MOI", "a", "b"))
        self.assertEqual((d["code"], d["args"]), ("MA_MOI", ["a", "b"]))


class TestCsv(unittest.TestCase):
    def test_nav(self):
        d = esp_frames.parse_line(line("CSV", "NAV", 2500, 410, 2, 1.5, "DRIVE", 2, 615, 125, 31, 29))
        self.assertEqual(d["kind"], "CSV_NAV")
        self.assertEqual((d["x_mm"], d["y_mm"], d["th_deg"], d["phase"], d["node"]),
                         (410.0, 2.0, 1.5, "DRIVE", 2))
        self.assertEqual((d["target_x_mm"], d["target_y_mm"]), (615.0, 125.0))

    def test_meta_lay_dich_cuoi(self):
        d = esp_frames.parse_line(line("CSV", "META", "NAV", "B", 2036.0, 2044.0, 0.9, 0.4, 0.02,
                                       120.0, 60000, 5, "MAP", "865/125", 165.0))
        self.assertEqual((d["kind"], d["goal_x_mm"], d["goal_y_mm"]), ("CSV_META", 865.0, 125.0))
        self.assertEqual((d["run_mode"], d["v_mm_s"]), ("MAP", 120.0))

    def test_end(self):
        for res in ("OK", "ABORT"):
            d = esp_frames.parse_line(line("CSV", "END", "NAV", res))
            self.assertEqual((d["kind"], d["what"], d["result"]), ("CSV_END", "NAV", res))

    def test_csv_khac_bo_qua(self):
        self.assertIsNone(esp_frames.parse_line(line("CSV", "STEP", 1, 2)))


class TestAckNakLogPath(unittest.TestCase):
    def test_ack_nak(self):
        d = esp_frames.parse_line(line("ACK", 1234, "POSE", "SET"))
        self.assertEqual((d["kind"], d["seq"], d["cmd"], d["info"]), ("ACK", 1234, "POSE", "SET"))
        d = esp_frames.parse_line(line("NAK", 1235, "POSE", "RANGE"))
        self.assertEqual((d["kind"], d["cmd"], d["info"]), ("NAK", "POSE", "RANGE"))

    def test_log(self):
        d = esp_frames.parse_line(line("LOG", 50, "pose x 0 y 0 mm"))
        self.assertEqual((d["kind"], d["text"]), ("LOG", "pose x 0 y 0 mm"))

    def test_path(self):
        d = esp_frames.parse_line(line("PATH", 50, 1, 7, 4))
        self.assertEqual((d["kind"], d["idx"], d["i"], d["j"]), ("PATH", 1, 7, 4))


class TestDongRac(unittest.TestCase):
    def test_sai_checksum(self):
        ok = protocol.build("ODO", 1, 2, 3, 4, 5, 6)         # "$ODO,...*CS\n"
        raw = ok[:-3] + (b"00" if ok[-3:-1] != b"00" else b"11") + b"\n"
        self.assertEqual(esp_frames.parse_line(raw)["kind"], "BAD_CS")

    def test_khong_phai_khung(self):
        for raw in (b"", b"\n", b"rst:0x1 (POWERON_RESET)\n", b"t08: pose ...\n", b"$\n"):
            self.assertIsNone(esp_frames.parse_line(raw), raw)

    def test_thieu_truong_khong_nem_loi(self):
        self.assertEqual(esp_frames.parse_line(line("ODO"))["x_mm"], None)
        self.assertEqual(esp_frames.parse_line(line("STA", 1))["mode"], None)
        self.assertIsNone(esp_frames.parse_line(line("EVT", 1)))

    def test_truong_sai_kieu(self):
        d = esp_frames.parse_line(line("ODO", "abc", "x", 0, 0, 0, 0))
        self.assertIsNone(d["t_ms"])
        self.assertIsNone(d["x_mm"])

    def test_nhan_ca_str(self):
        self.assertEqual(esp_frames.parse_line(line("STA", 1, "IDLE", -1, 0, 0, 0, 0).decode())["mode"],
                         "IDLE")


class TestTurnDone(unittest.TestCase):
    """Bản 1.5.0."""

    def test_tach_truong_va_chu_su_kien(self):
        fr = esp_frames.parse_line(protocol.build("EVT", 9, "TURN_DONE", 1571, 1553, -18).strip())
        self.assertEqual((fr["req_mrad"], fr["act_mrad"], fr["err_mrad"], fr["bad"]), (1571, 1553, -18, False))
        st = live_state.LiveState()
        st.apply(fr)
        self.assertEqual((st.route_now()["turn_n"], st.route_now()["turn"]), (1, (1571, 1553, -18)))
        self.assertEqual(live_state._evt_text(fr), "QUAY XONG yêu cầu +90.0° thực +89.0° sai -1.0°")

if __name__ == "__main__":
    unittest.main()
