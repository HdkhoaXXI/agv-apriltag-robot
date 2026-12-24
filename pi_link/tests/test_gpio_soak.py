"""Test ESP32_AGV/tools/gpio_soak.py: dem khung UART, xen ke bo bai, bai A / D tren chan GIA.

Khong mo /dev/gpiomem, khong mo cong serial, khong goi systemd / esptool: chan, cong doc va CSV
deu la ban gia hoac thu muc tam.
Chay: cd pi_link && python3 -m unittest discover -s tests
"""

import importlib.util
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from agvlink import esp_boot   # noqa: E402

_HERE = os.path.dirname(os.path.abspath(__file__))
_SCRIPT = os.path.normpath(os.path.join(_HERE, "..", "..", "ESP32_AGV", "tools", "gpio_soak.py"))


def _load():
    spec = importlib.util.spec_from_file_location("gpio_soak", _SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class MuxGia:
    def __init__(self, muc=1):
        self.muc = muc

    def get_level(self, pin):
        return self.muc

    def wait_level(self, pin, want):
        return self.muc, 1, 0.0

    def uart_gpio_mode(self):
        pass

    def esp_drive_low(self, pin):
        self.muc = 0

    def esp_drive_high(self, pin):
        self.muc = 1

    def esp_release(self, pin, pull="none"):
        self.muc = 1

    def esp_release_all(self, pull="none"):
        self.muc = 1

    def esp_idle_en_high(self):
        pass

    def describe(self, pin):
        return "GIA/lev=%d" % self.muc


class Chan(esp_boot.EspPins):
    """EspPins that tren mux gia + ghi lai thu tu thao tac."""

    def __init__(self, muc=1):
        super().__init__(MuxGia(muc))
        self.buoc = []

    @property
    def pins(self):
        return esp_boot.gpiomux.DEFAULT_PINS

    def uart_gpio(self):
        self.buoc.append("uart_gpio")

    def boot_release(self):
        self.buoc.append("boot_release")
        self.mux.esp_release(self.pins.boot)

    def boot_low(self):
        self.buoc.append("boot_low")
        self.mux.esp_drive_low(self.pins.boot)

    def en_low(self):
        self.buoc.append("en_low")

    def en_release(self):
        self.buoc.append("en_release")

    def boot_level(self, want=1):
        return self.mux.wait_level(self.pins.boot, want)


class DocGia:
    """Thay BootLogReader: tra lan luot cac doan van ban da cho."""

    def __init__(self, doan):
        self.doan = list(doan)
        self.mo = 0

    def before_reset(self):
        self.mo += 1
        return True

    def read(self, seconds=None):
        return self.doan.pop(0) if self.doan else ""

    def close(self):
        pass


class TestDemKhung(unittest.TestCase):
    def setUp(self):
        self.m = _load()

    def test_khung_dung_va_sai(self):
        dung = "$BOOT,82,1.7.0,NEW,15,1,MAP*1F"
        self.assertEqual(self.m.dem_khung(dung), (1, 0))
        self.assertEqual(self.m.dem_khung(dung + "\n$BOOT,82,1.7.0,NEW,15,1,MAP*00"), (1, 1))

    def test_bo_qua_dong_khong_phai_khung(self):
        rom = "ets Jul 29 2019 12:21:46\r\nrst:0x1 (POWERON_RESET),boot:0x13 (SPI_FAST_FLASH_BOOT)"
        self.assertEqual(self.m.dem_khung(rom), (0, 0))
        self.assertEqual(self.m.dem_khung(""), (0, 0))


class TestLich(unittest.TestCase):
    def setUp(self):
        self.m = _load()

    def test_xen_ke_co_du_so_luot(self):
        ds = self.m.lich("ABCD", 4, 2, 1, 1)
        self.assertEqual(len(ds), 8)
        for bai, n in (("A", 4), ("B", 2), ("C", 1), ("D", 1)):
            self.assertEqual(sum(1 for b, _ in ds if b == bai), n)

    def test_bai_a_quet_ba_do_dai_giu(self):
        giu = [t for b, t in self.m.lich("A", 3, 0, 0, 0)]
        self.assertEqual(giu, list(self.m.HOLD_LADDER_S))

    def test_chi_mot_bai(self):
        self.assertEqual(self.m.lich("B", 0, 2, 0, 0), [("B", None), ("B", None)])
        self.assertEqual(self.m.lich("A", 2, 0, 0, 0), [("A", 0.5), ("A", 2.0)])

    def test_giu_tu_chon_duoc_quet_vong(self):
        giu = [t for b, t in self.m.lich("A", 5, 0, 0, 0, giu_s=(0.1, 0.2))]
        self.assertEqual(giu, [0.1, 0.2, 0.1, 0.2, 0.1])


class TestBaiA(unittest.TestCase):
    def setUp(self):
        self.m = _load()
        self.tmp = tempfile.TemporaryDirectory()
        self.so = self.m.So(os.path.join(self.tmp.name, "x.csv"), 0.0)

    def tearDown(self):
        self.so.dong()
        self.tmp.cleanup()

    def _chay(self, giu_text, sau_text, muc=1):
        chan = Chan(muc)
        kind = self.m.bai_a(chan, DocGia([giu_text, sau_text]), 0.5, self.so)
        return chan, kind

    def test_en_an_khi_im_luc_giu_va_co_boot(self):
        chan, kind = self._chay("", "rst:0x1 (POWERON_RESET)\n$BOOT,82,1.7.0,NEW,15,1,MAP*1F")
        self.assertEqual(kind, esp_boot.VUA_BOOT)
        self.assertEqual(self.so.tong["A"], [1, 1])
        # IO0 phai duoc nha (len HIGH) TRUOC khi keo EN xuong - thu tu chan khong doi
        self.assertLess(chan.buoc.index("boot_release"), chan.buoc.index("en_low"))

    def test_co_ack_luc_giu_en_la_EN_KHONG_AN(self):
        # $ACK hop le tra ve trong luc EN dang LOW => chip van chay => EN khong giu duoc reset
        _, kind = self._chay("$ACK,60000,PING*6F", "$BOOT,82,1.7.0,NEW,15,1,MAP*1F")
        self.assertEqual(self.so.tong["A"], [1, 0])
        self.assertEqual(kind, esp_boot.VUA_BOOT)

    def test_im_lang_sau_khi_nha_en_la_truot(self):
        _, kind = self._chay("", "")
        self.assertEqual(kind, esp_boot.IM_LANG)
        self.assertEqual(self.so.tong["A"], [1, 0])


class TestBaiD(unittest.TestCase):
    def setUp(self):
        self.m = _load()
        self.tmp = tempfile.TemporaryDirectory()
        self.so = self.m.So(os.path.join(self.tmp.name, "x.csv"), 0.0)

    def tearDown(self):
        self.so.dong()
        self.tmp.cleanup()

    def test_io0_xuong_roi_len_lai_la_dat(self):
        self.assertTrue(self.m.bai_d(Chan(), self.so, giu_s=0.0))

    def test_io0_khong_xuong_duoc_la_truot(self):
        chan = Chan()
        chan.mux.esp_drive_low = lambda pin: None       # keo LOW khong an
        self.assertFalse(self.m.bai_d(chan, self.so, giu_s=0.0))


class TestHelp(unittest.TestCase):
    def test_help_khong_chay_gi(self):
        m = _load()
        with self.assertRaises(SystemExit) as e:
            m.main(["--help"])
        self.assertEqual(e.exception.code, 0)

    def test_bai_sai_tra_ve_2(self):
        self.assertEqual(_load().main(["--bai", "XYZ"]), 2)

    def test_giu_sai_tra_ve_2(self):
        m = _load()
        self.assertEqual(m.main(["--giu", "a,b"]), 2)
        self.assertEqual(m.main(["--giu", "0"]), 2)

    def test_dry_run_khong_cham_gi(self):
        m = _load()
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(m.main(["-n", "--out", d]), 0)
            self.assertEqual(os.listdir(d), [])      # --dry-run khong ghi CSV


if __name__ == "__main__":
    unittest.main()
