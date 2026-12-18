"""Test gpiomux tren bo dem gia (khong mo /dev/gpiomem, khong cham phan cung).

Chay: cd pi_link && python3 -m unittest discover -s tests

BAN 5.20 (2026-11-20): chan doi sang GPIO8 (TX) / GPIO9 (RX) / GPIO22 (ESP_EN) / GPIO17 (ESP_IO0);
UART o ALT4 (UART4) thay vi ALT0. Bon chan cu 14/15/23/24 PHAI bi tu choi - xem
TestTuChoiChanCu. Moi bai cu duoc giu lai, chi doi so chan sang hang so.
"""

import os
import struct
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from agvlink import gpiomux  # noqa: E402
from agvlink.gpiomux import GpioMux, GpioMuxError  # noqa: E402

GPSET0 = 0x1C

TX = gpiomux.DEFAULT_PINS.tx        # 8
RX = gpiomux.DEFAULT_PINS.rx        # 9
EN = gpiomux.DEFAULT_PINS.en        # 22 - ESP_EN
BOOT = gpiomux.DEFAULT_PINS.boot    # 17 - ESP_IO0

# Bon chan cua LIEN KET CU (ban <= 5.19). Phai bi tu choi o moi duong vao.
CHAN_CU = (14, 15, 23, 24)


class FakeMux(GpioMux):
    """GpioMux tren bytearray; ghi lai moi lan ghi thanh ghi theo thu tu."""

    def __init__(self, pins=None):  # khong goi __init__ goc (khong mo /dev/gpiomem)
        if pins is not None:
            self.pins = gpiomux.check_pins(pins)
        self._m = bytearray(4096)
        self.writes = []
        self.stuck = set()      # chan "ket" muc: GPSET/GPCLR khong doi duoc (de thu nhanh loi doc lai)

    def _wr(self, off, val):
        self.writes.append((off, val))
        if off in (gpiomux._GPCLR0, GPSET0):
            # Thanh ghi chi ghi: khong luu, nhung doi muc chan de doc lai duoc (nhu phan cung)
            keep = sum(1 << p for p in self.stuck)
            v = self._rd(gpiomux._GPLEV0)
            new = (v | val) if off == GPSET0 else (v & ~val)
            struct.pack_into("<I", self._m, gpiomux._GPLEV0, (new & ~keep) | (v & keep))
            return
        struct.pack_into("<I", self._m, off, val)

    def close(self):
        pass

    def set_level_input(self, pin, level):
        """Dat muc doc duoc cua chan va "ket" o do (mo phong chan khong doi duoc muc)."""
        self.stuck.add(pin)
        v = self._rd(gpiomux._GPLEV0)
        v = (v | (1 << pin)) if level else (v & ~(1 << pin))
        struct.pack_into("<I", self._m, gpiomux._GPLEV0, v)


class TestEspBootPins(unittest.TestCase):
    def setUp(self):
        self.m = FakeMux()

    def test_drive_low_clr_before_output(self):
        for pin in (EN, BOOT):
            self.m.writes.clear()
            self.m.esp_drive_low(pin)
            self.assertEqual(self.m.get_function(pin), "OUTPUT")
            offs = [o for o, _ in self.m.writes]
            self.assertIn(gpiomux._GPCLR0, offs)
            fsel = gpiomux._GPFSEL0 + 4 * (pin // 10)
            self.assertLess(offs.index(gpiomux._GPCLR0), offs.index(fsel), "GPCLR phai ghi truoc FSEL")
            self.assertIn((gpiomux._GPCLR0, 1 << pin), self.m.writes)

    def test_never_writes_gpset(self):
        """Keo LOW / nha chan: khong bao gio ghi GPSET (chi esp_drive_high moi duoc)."""
        with self.m.esp_boot_session():
            self.m.esp_drive_low(EN)
            self.m.esp_drive_low(BOOT)
        self.assertNotIn(GPSET0, [o for o, _ in self.m.writes])

    # --- esp_drive_high: chi 2 chan EN/BOOT, chi dung trong ham reset chung (2026-11-16) ---
    def test_drive_high_set_before_output(self):
        self.m.esp_drive_high(BOOT)
        self.assertEqual(self.m.get_function(BOOT), "OUTPUT")
        self.assertEqual(self.m.get_level(BOOT), 1)
        offs = [o for o, _ in self.m.writes]
        fsel = gpiomux._GPFSEL0 + 4 * (BOOT // 10)
        self.assertLess(offs.index(GPSET0), offs.index(fsel), "GPSET phai ghi truoc FSEL")
        self.assertIn((GPSET0, 1 << BOOT), self.m.writes)

    def test_drive_high_cho_phep_chan_en(self):
        """2026-11-19: chan ESP_EN DUOC lai OUTPUT HIGH (co `en_hold_high`, van giu o ban 5.20)."""
        self.m.esp_drive_high(EN)
        self.assertEqual(self.m.get_function(EN), "OUTPUT")
        self.assertEqual(self.m.get_level(EN), 1)
        offs = [o for o, _ in self.m.writes]
        fsel = gpiomux._GPFSEL0 + 4 * (EN // 10)
        self.assertLess(offs.index(GPSET0), offs.index(fsel), "GPSET phai ghi truoc FSEL")
        self.assertIn((GPSET0, 1 << EN), self.m.writes)

    def test_idle_en_high_giu_en_va_nha_boot(self):
        self.m.esp_drive_low(BOOT)
        self.m.esp_idle_en_high()
        self.assertEqual(self.m.get_function(BOOT), "INPUT")
        self.assertEqual(self.m.get_pull(BOOT), "UP")
        self.assertEqual(self.m.get_function(EN), "OUTPUT")
        self.assertEqual(self.m.get_level(EN), 1)

    def test_session_en_high_khong_tra_en_ve_input(self):
        with self.m.esp_boot_session(en_high=True):
            self.m.esp_drive_low(EN)
        self.assertEqual(self.m.get_function(EN), "OUTPUT")
        self.assertEqual(self.m.get_level(EN), 1)
        self.assertEqual(self.m.get_function(BOOT), "INPUT")

    def test_session_mac_dinh_van_tra_en_ve_input(self):
        """Co tat (en_high = False) -> hanh vi nhu truoc 2026-11-19, va la MAC DINH tu ban 5.20."""
        with self.m.esp_boot_session():
            self.m.esp_drive_low(EN)
        self.assertEqual(self.m.get_function(EN), "INPUT")
        self.assertEqual(self.m.get_pull(EN), "UP")

    def test_drive_high_cam_chan_khac(self):
        for pin in CHAN_CU + (TX, RX, 18, 25):
            with self.assertRaises(GpioMuxError):
                self.m.esp_drive_high(pin)

    def test_drive_high_roi_nha_ve_input_pull_up(self):
        with self.m.esp_boot_session():
            self.m.esp_drive_high(BOOT)
        self.assertEqual(self.m.get_function(BOOT), "INPUT")
        self.assertEqual(self.m.get_pull(BOOT), "UP")

    def test_chi_2_chan_en_boot(self):
        """esp_drive_low / esp_release chi nhan EN va BOOT - ke ca chan UART cua chinh bo."""
        for pin in (0, TX, RX, 25) + CHAN_CU:
            with self.assertRaises(GpioMuxError):
                self.m.esp_drive_low(pin)
            with self.assertRaises(GpioMuxError):
                self.m.esp_release(pin)
        self.assertEqual(self.m.writes, [])

    def test_session_releases_on_error(self):
        """Ra khoi esp_boot_session (ke ca khi loi): INPUT + pull UP = trang thai config.txt."""
        with self.assertRaises(RuntimeError):
            with self.m.esp_boot_session():
                self.m.esp_drive_low(EN)
                self.m.esp_drive_low(BOOT)
                raise RuntimeError("esptool loi")
        for pin in (EN, BOOT):
            self.assertEqual(self.m.get_function(pin), "INPUT")
            self.assertEqual(self.m.get_pull(pin), "UP")

    def test_drive_low_loi_thi_nha_pull_up(self):
        self.m.set_level_input(EN, 1)       # doc lai van HIGH -> esp_drive_low phai bao loi va nha chan
        with self.assertRaises(GpioMuxError):
            self.m.esp_drive_low(EN)
        self.assertEqual(self.m.get_function(EN), "INPUT")
        self.assertEqual(self.m.get_pull(EN), "UP")

    def test_release_clears_pull(self):
        for pin, val in ((EN, 2), (BOOT, 1)):
            reg = gpiomux._PUPPDN0 + 4 * (pin // 16)
            v = self.m._rd(reg)
            struct.pack_into("<I", self.m._m, reg,
                             (v & ~(3 << (2 * (pin % 16)))) | (val << (2 * (pin % 16))))
        self.m.esp_release_all()
        self.assertEqual(self.m.get_pull(EN), "NONE")
        self.assertEqual(self.m.get_pull(BOOT), "NONE")

    def test_readback_high_reverts_to_input(self):
        self.m.set_level_input(EN, 1)   # chan van HIGH sau khi keo -> phai bao loi va nha
        with self.assertRaises(GpioMuxError):
            self.m.esp_drive_low(EN)
        self.assertEqual(self.m.get_function(EN), "INPUT")

    def test_daemon_limits_unchanged(self):
        """set_function cua daemon KHONG duoc dat OUTPUT cho 2 chan EN/BOOT."""
        for pin in (EN, BOOT):
            with self.assertRaises(GpioMuxError):
                self.m.set_function(pin, "OUTPUT")
        self.assertEqual(gpiomux.ALLOWED_FUNC[EN], ("INPUT",))
        self.assertEqual(gpiomux.ALLOWED_FUNC[BOOT], ("INPUT",))


class TestTuChoiChanCu(unittest.TestCase):
    """BAN 5.20: 4 chan cu GPIO14/15/23/24 phai bi TU CHOI o MOI duong vao (yeu cau 3b/3f).

    Ly do: ngo VAO cua GPIO15 ro ~16 kom va GPIO23 ro ~31 kom xuong GND do back-feed 2026-11-18;
    day cu tren H60 da rut. Hang rao la `gpiomux.SAFE_PINS` - cau hinh KHONG noi duoc.
    """

    def setUp(self):
        self.m = FakeMux()

    def test_safe_pins_dung_4_chan_moi(self):
        self.assertEqual(gpiomux.SAFE_PINS, frozenset((8, 9, 17, 22)))
        self.assertEqual(tuple(gpiomux.DEFAULT_PINS), (8, 9, 22, 17))

    def test_khong_con_chan_cu_nao_trong_safe_pins(self):
        for pin in CHAN_CU:
            self.assertNotIn(pin, gpiomux.SAFE_PINS)
            self.assertNotIn(pin, self.m.allowed_func)

    def test_check_pins_tu_choi_chan_cu(self):
        """Dat chan cu trong config.ini -> bi chan NGAY khi doc cau hinh, khong cho chay."""
        for bo in ((14, 15, 23, 24),       # nguyen bo cu
                   (14, 9, 22, 17),        # chi TX cu
                   (8, 15, 22, 17),        # chi RX cu
                   (8, 9, 23, 17),         # chi EN cu
                   (8, 9, 22, 24)):        # chi BOOT cu
            with self.assertRaises(GpioMuxError):
                gpiomux.check_pins(bo)

    def test_check_pins_tu_choi_chan_trung_nhau(self):
        with self.assertRaises(GpioMuxError):
            gpiomux.check_pins((8, 8, 22, 17))

    def test_check_pins_nhan_bo_moi(self):
        self.assertEqual(gpiomux.check_pins((8, 9, 22, 17)), gpiomux.DEFAULT_PINS)

    def test_fake_mux_khong_tao_duoc_voi_chan_cu(self):
        with self.assertRaises(GpioMuxError):
            FakeMux(pins=(14, 15, 23, 24))

    def test_set_function_tu_choi_chan_cu(self):
        for pin in CHAN_CU:
            for func in ("INPUT", "ALT0", "ALT4", "OUTPUT"):
                with self.assertRaises(GpioMuxError):
                    self.m.set_function(pin, func)
        self.assertEqual(self.m.writes, [], "khong duoc ghi thanh ghi nao cho chan cu")

    def test_set_pull_tu_choi_chan_cu(self):
        for pin in CHAN_CU:
            with self.assertRaises(GpioMuxError):
                self.m.set_pull_none(pin)
            with self.assertRaises(GpioMuxError):
                self.m.set_pull_up(pin)
        self.assertEqual(self.m.writes, [])

    def test_esp_ham_tu_choi_chan_cu(self):
        for pin in CHAN_CU:
            for fn in (self.m.esp_drive_low, self.m.esp_drive_high, self.m.esp_release):
                with self.assertRaises(GpioMuxError):
                    fn(pin)
        self.assertEqual(self.m.writes, [])


class TestUart4Alt4(unittest.TestCase):
    """Chan UART: GPIO8 = TXD4, GPIO9 = RXD4, ca hai o ALT4 (ban 5.20; truoc la 14/15 ALT0)."""

    def setUp(self):
        self.m = FakeMux()

    def test_alt4_dung_ma_fsel_3(self):
        """ALT4 = FSEL 0b011 = 3 - trung `brcm,function = 3` cua nut uart4_pins trong device-tree."""
        self.assertEqual(gpiomux.UART_ALT, "ALT4")
        self.assertEqual(gpiomux._FSEL_CODE["ALT4"], 3)

    def test_uart_gpio_mode_dat_alt4_ca_hai_chan(self):
        self.m.uart_gpio_mode()
        self.assertEqual(self.m.get_function(TX), "ALT4")
        self.assertEqual(self.m.get_function(RX), "ALT4")

    def test_uart_usb_mode_nha_tx_giu_rx_nghe(self):
        """Dang dung USB: GPIO8 (TX) ve INPUT de khong lan ESP_RX0; GPIO9 (RX) van nghe (ALT4)."""
        self.m.uart_gpio_mode()
        self.m.uart_usb_mode()
        self.assertEqual(self.m.get_function(TX), "INPUT")
        self.assertEqual(self.m.get_function(RX), "ALT4")

    def test_uart_khong_nhan_alt0(self):
        """ALT0 cua GPIO8/9 la SPI0 (CE0 / MISO) - KHONG duoc dat."""
        for pin in (TX, RX):
            with self.assertRaises(GpioMuxError):
                self.m.set_function(pin, "ALT0")

    def test_chan_uart_khong_duoc_lai_output(self):
        for pin in (TX, RX):
            with self.assertRaises(GpioMuxError):
                self.m.set_function(pin, "OUTPUT")

    def test_uart_mode_khong_ghi_gpset(self):
        self.m.uart_gpio_mode()
        self.m.uart_usb_mode()
        self.assertNotIn(GPSET0, [o for o, _ in self.m.writes])

    def test_uart_mode_khong_dong_toi_chan_en_boot(self):
        self.m.uart_gpio_mode()
        for pin in (EN, BOOT):
            self.assertEqual(self.m.get_function(pin), "INPUT")


class TestFloatBootPins(unittest.TestCase):
    """float_boot_pins() cua daemon KHONG duoc doi pull 2 chan EN/BOOT (chot 2026-11-16).

    config.txt dat `gpio=17,22=ip,pu` (ban 5.20; truoc la 23,24); truoc day daemon keo ve NONE
    ("pull UP -> NONE" trong link.log) lam mat pull-up giu ESP_EN / ESP_IO0 len 3V3.
    """

    def setUp(self):
        self.m = FakeMux()

    def _dat_pull_up(self, pin):
        reg = gpiomux._PUPPDN0 + 4 * (pin // 16)
        v = self.m._rd(reg)
        v = (v & ~(3 << (2 * (pin % 16)))) | (1 << (2 * (pin % 16)))
        struct.pack_into("<I", self.m._m, reg, v)

    def test_khong_ghi_thanh_ghi_pull(self):
        for pin in self.m.esp_pins:
            self._dat_pull_up(pin)
        self.m.writes.clear()
        self.m.float_boot_pins()
        pull_regs = [gpiomux._PUPPDN0 + 4 * i for i in range(4)]
        self.assertFalse([o for o, _ in self.m.writes if o in pull_regs], "khong duoc ghi thanh ghi pull")
        for pin in self.m.esp_pins:
            self.assertEqual(self.m.get_pull(pin), "UP")
            self.assertEqual(self.m.get_function(pin), "INPUT")

    def test_khong_ghi_gpset(self):
        self.m.float_boot_pins()
        self.assertNotIn(GPSET0, [o for o, _ in self.m.writes])

    def test_khong_dong_toi_chan_uart(self):
        self.m.uart_gpio_mode()
        self.m.float_boot_pins()
        self.assertEqual(self.m.get_function(TX), "ALT4")
        self.assertEqual(self.m.get_function(RX), "ALT4")


class TestPullUpNhaChan(unittest.TestCase):
    """Nha chan nap voi pull = "up": tra ve dung trang thai config.txt (gpio=17,22=ip,pu).

    Chi ESP32_AGV/tools/flash_gpio.py va duong reset cua daemon dung duong nay.
    """

    def setUp(self):
        self.m = FakeMux()

    def test_nha_pull_up_sau_khi_keo_low(self):
        for pin in self.m.esp_pins:
            self.m.esp_drive_low(pin)
            self.m.esp_release(pin, pull="up")
            self.assertEqual(self.m.get_function(pin), "INPUT")
            self.assertEqual(self.m.get_pull(pin), "UP")

    def test_mac_dinh_van_la_pull_none(self):
        self.m.esp_drive_low(EN)
        self.m.esp_release(EN)
        self.assertEqual(self.m.get_pull(EN), "NONE")

    def test_release_all_pull_up(self):
        self.m.esp_release_all(pull="up")
        for pin in self.m.esp_pins:
            self.assertEqual(self.m.get_pull(pin), "UP")

    def test_pull_up_khong_ghi_gpset(self):
        self.m.esp_drive_low(BOOT)
        self.m.esp_release_all(pull="up")
        self.assertNotIn(GPSET0, [o for o, _ in self.m.writes])

    def test_cam_pull_up_chan_khac(self):
        for pin in (TX, RX, 2) + CHAN_CU:
            with self.assertRaises(GpioMuxError):
                self.m.set_pull_up(pin)

    def test_cam_pull_up_khi_dang_output(self):
        self.m.esp_drive_low(EN)
        with self.assertRaises(GpioMuxError):
            self.m.set_pull_up(EN)

    def test_pull_khac_thi_tu_choi(self):
        with self.assertRaises(GpioMuxError):
            self.m.esp_release(EN, pull="down")


# ---------------------------------------------------------------------------------------------
# Su co 2026-11-20 19:31: `Agvflash --reset-only` dung ngay buoc dau voi
#   GpioMuxError "GPIO22 keo LOW: doc lai OUTPUT/lev=1"
# du phan cung tot (`gpioset gpiochip0 22=0` -> chan 15 cua Pi 0 V, ESP_EN 0,05 V).
# Nguyen nhan: GPLEV la MUC O CHAN THAT, khong phai chot ra. Chan EN nghi o HIGH (keo len trong Pi
# theo `gpio=17,22=ip,pu` + 10 kom phia LV cua module BSS138) nen doc NGAY sau khi bat OUTPUT con
# thay muc cu = 1. Sua: doc lai nhieu lan trong LEVEL_SETTLE_S (gpiomux.wait_level), khong doc 1 lan.
# ---------------------------------------------------------------------------------------------

class PadTreMux(FakeMux):
    """FakeMux nhung MUC CHAN (GPLEV) tre `tre` lan doc so voi chot ra - mo phong chan phong/nap."""

    def __init__(self, tre=3, pins=None):
        super().__init__(pins=pins)
        self.tre = tre
        self.cho = {}            # pin -> so lan doc con lai truoc khi GPLEV theo chot ra
        self.latch = {}          # pin -> chot ra (do GPSET/GPCLR dat)
        self.so_lan_doc = 0

    def _wr(self, off, val):
        if off in (gpiomux._GPCLR0, GPSET0):
            for pin in list(self.pins):
                if val & (1 << pin):
                    self.latch[pin] = 1 if off == GPSET0 else 0
                    self.cho[pin] = self.tre      # chan chua kip doi muc
            self.writes.append((off, val))
            return
        super()._wr(off, val)

    def get_level(self, pin):
        self.so_lan_doc += 1
        if pin in self.latch:
            if self.cho.get(pin, 0) > 0:
                self.cho[pin] -= 1
                return 1 - self.latch[pin]        # con thay MUC CU
            return self.latch[pin]
        return super().get_level(pin)


class TestMucChanTre(unittest.TestCase):
    """Tai hien su co 19:31 20/11 va kiem ban da sua, cho CA HAI chan 17 va 22."""

    def test_tai_hien_loi_khi_doc_dung_1_lan(self):
        """level_settle_s = 0 (hanh vi cu, doc GPLEV dung 1 lan) -> keo LOW bao loi gia."""
        for pin in (EN, BOOT):
            m = PadTreMux(tre=3)
            m.level_settle_s = 0.0
            with self.assertRaises(GpioMuxError) as cm:
                m.esp_drive_low(pin)
            self.assertIn("lev=1", str(cm.exception))
            self.assertIn("GPIO%d" % pin, str(cm.exception))
            # sau khi loi: chan phai duoc tra ve INPUT + pull UP (trang thai config.txt)
            self.assertEqual(m.get_function(pin), "INPUT")
            self.assertEqual(m.get_pull(pin), "UP")

    def test_da_sua_keo_low_doi_muc_on_dinh(self):
        for pin in (EN, BOOT):
            m = PadTreMux(tre=3)
            self.assertTrue(m.esp_drive_low(pin))
            self.assertEqual(m.get_function(pin), "OUTPUT")
            self.assertEqual(m.get_level(pin), 0)

    def test_da_sua_lai_high_doi_muc_on_dinh(self):
        for pin in (EN, BOOT):
            m = PadTreMux(tre=3)
            m.level_settle_s = 0.0
            with self.assertRaises(GpioMuxError):
                m.esp_drive_high(pin)
            m2 = PadTreMux(tre=3)
            self.assertTrue(m2.esp_drive_high(pin))
            self.assertEqual(m2.get_level(pin), 1)

    def test_chan_ket_HIGH_that_thi_van_bao_loi(self):
        """Chan bi nguon khac lai HIGH that -> het han van phai bao loi (khong che loi that)."""
        for pin in (EN, BOOT):
            m = FakeMux()
            m.level_settle_s = 0.002
            m.set_level_input(pin, 1)                  # "ket" o HIGH, GPCLR khong doi duoc
            with self.assertRaises(GpioMuxError) as cm:
                m.esp_drive_low(pin)
            self.assertIn("lev=1", str(cm.exception))
            self.assertIn("nguon khac", str(cm.exception))

    def test_wait_level_khong_ghi_thanh_ghi(self):
        m = PadTreMux(tre=2)
        m.writes.clear()
        lev, n, _dt = m.wait_level(EN, 0)
        self.assertEqual(m.writes, [])                 # chi doc
        self.assertEqual((lev, n), (0, 1))             # chua lai chan -> doc 1 lan la xong

    def test_trinh_tu_ghi_khong_doi(self):
        """Ban sua KHONG duoc doi thu tu: pull -> GPCLR -> GPFSEL (xem esp_boot.py)."""
        for pin in (EN, BOOT):
            m = PadTreMux(tre=3)
            m.esp_drive_low(pin)
            offs = [o for o, _ in m.writes]
            fsel = gpiomux._GPFSEL0 + 4 * (pin // 10)
            self.assertIn((gpiomux._GPCLR0, 1 << pin), m.writes)
            self.assertLess(offs.index(gpiomux._GPCLR0), offs.index(fsel))
            self.assertNotIn(GPSET0, offs)


class TestClrDoiMucGplev(unittest.TestCase):
    """Mo hinh thanh ghi: ghi CLR bit <pin> phai lam GPLEV bit <pin> = 0 (va SET -> 1), ca 17 va 22."""

    def test_clr_va_set_doi_dung_bit(self):
        for pin in (EN, BOOT):
            m = FakeMux()
            m._wr(GPSET0, 1 << pin)
            self.assertEqual(m.get_level(pin), 1, "GPSET bit %d phai lam GPLEV bit %d = 1" % (pin, pin))
            m._wr(gpiomux._GPCLR0, 1 << pin)
            self.assertEqual(m.get_level(pin), 0, "GPCLR bit %d phai lam GPLEV bit %d = 0" % (pin, pin))

    def test_khong_dung_bit_chan_khac(self):
        """Keo LOW chan nay khong duoc lam doi muc chan kia."""
        m = FakeMux()
        m._wr(GPSET0, (1 << EN) | (1 << BOOT))
        m.esp_drive_low(EN)
        self.assertEqual(m.get_level(EN), 0)
        self.assertEqual(m.get_level(BOOT), 1, "esp_drive_low(%d) khong duoc cham GPIO%d" % (EN, BOOT))

    def test_chi_so_thanh_ghi_dung_cho_tung_chan(self):
        """GPFSEL / PUPPDN dung chi so nao: 22 -> GPFSEL2 shift 6, 17 -> GPFSEL1 shift 21."""
        self.assertEqual((gpiomux._GPFSEL0 + 4 * (EN // 10), 3 * (EN % 10)), (0x08, 6))
        self.assertEqual((gpiomux._GPFSEL0 + 4 * (BOOT // 10), 3 * (BOOT % 10)), (0x04, 21))
        self.assertEqual((gpiomux._PUPPDN0 + 4 * (EN // 16), 2 * (EN % 16)), (0xE8, 12))
        self.assertEqual((gpiomux._PUPPDN0 + 4 * (BOOT // 16), 2 * (BOOT % 16)), (0xE8, 2))
        m = FakeMux()
        for pin in (EN, BOOT):
            m.esp_drive_low(pin)
            self.assertEqual(m.get_function(pin), "OUTPUT")
        # doi 1 chan sang OUTPUT khong duoc lam doi chuc nang chan kia
        self.assertEqual(m.get_function(TX), "INPUT")
        self.assertEqual(m.get_function(RX), "INPUT")


if __name__ == "__main__":
    unittest.main()
