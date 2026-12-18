"""Kiem tra ham phan tich dong cua tools/uart_ab_test.py (khong mo cong serial)."""

import importlib.util
import os
import unittest

_HERE = os.path.dirname(os.path.abspath(__file__))
_SCRIPT = os.path.normpath(os.path.join(_HERE, "..", "..", "tools", "uart_ab_test.py"))


def _load():
    spec = importlib.util.spec_from_file_location("uart_ab_test", _SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _frame(body):
    cs = 0
    for b in body.encode("ascii"):
        cs ^= b
    return "$%s*%02X" % (body, cs)


class TestClassify(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = _load()

    # --- firmware new_t00_uart_ab (ban test) ---
    def test_ban_test_az(self):
        self.assertEqual(self.m.classify_line("[  3.0] ESP: abcdefghijklmnopqrstuvwxyz"), self.m.K_AZ)

    def test_ban_test_ok(self):
        self.assertEqual(self.m.classify_line("NHAN A-Z OK (26 ky tu)"), self.m.K_OK)

    def test_ban_test_sai(self):
        self.assertEqual(self.m.classify_line("NHAN SAI: ABCDEFG?IJK"), self.m.K_BAD)

    # --- firmware chinh ---
    def test_firmware_chinh(self):
        line = _frame("LOG,12345,lenh la: ABCDEFGHIJKLMNOPQRSTUVWXYZ (go 'help')")
        self.assertTrue(self.m.frame_ok(line))
        self.assertEqual(self.m.classify_line(line), self.m.K_ECHO_MAIN)

    def test_firmware_chinh_co_xuong_dong(self):
        line = _frame("LOG,1,lenh la: ABCDEFGHIJKLMNOPQRSTUVWXYZ (go 'help')") + "\r\n"
        self.assertEqual(self.m.classify_line(line), self.m.K_ECHO_MAIN)

    def test_firmware_chinh_cau_moi_152(self):
        line = _frame("LOG,1,lenh khong hop le: ABCDEFGHIJKLMNOPQRSTUVWXYZ (xem lai bang 'help')")
        self.assertEqual(self.m.classify_line(line), self.m.K_ECHO_MAIN)

    # --- rac / sai checksum ---
    def test_sai_checksum_khong_tinh(self):
        line = _frame("LOG,1,lenh la: ABCDEFGHIJKLMNOPQRSTUVWXYZ (go 'help')")
        bad = line[:-2] + ("00" if line[-2:] != "00" else "01")
        self.assertFalse(self.m.frame_ok(bad))
        self.assertEqual(self.m.classify_line(bad), self.m.K_OTHER)

    def test_thieu_khung(self):
        self.assertEqual(self.m.classify_line("lenh la: ABCDEFGHIJKLMNOPQRSTUVWXYZ (go 'help')"),
                         self.m.K_OTHER)

    def test_rac_va_boot(self):
        for line in ("rst:0x1 (POWERON_RESET),boot:0x13", "$BOOT,1*xx", "\x00\xff rac", ""):
            self.assertEqual(self.m.classify_line(line), self.m.K_OTHER)

    def test_khung_hop_le_khac_khong_phai_echo(self):
        self.assertEqual(self.m.classify_line(_frame("STA,1,IDLE")), self.m.K_OTHER)


if __name__ == "__main__":
    unittest.main()
