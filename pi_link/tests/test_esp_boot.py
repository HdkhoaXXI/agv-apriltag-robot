"""Test ham reset ESP DUNG CHUNG (agvlink/esp_boot.py) + noi vao daemon agv-link.

Boi canh: su co 2026-11-16 ~10:23 - nap flash DAT (Hash verified) nhung ESP im hoan toan; nghi IO0
chua kip len HIGH luc nha EN -> ESP ket che do DOWNLOAD. Cach sua: lai IO0 HIGH chu dong trong luc
nhay EN, roi doc log khoi dong de kiem; DOWNLOAD / im lang -> nhay EN lai.

Khong mo /dev/gpiomem, khong mo cong serial, khong cham systemd: chan + cong deu la ban gia.
Chay: cd pi_link && python3 -m unittest discover -s tests
"""

import json
import logging
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agvlink import esp_boot                   # noqa: E402
from agvlink import phien                      # noqa: E402
from agvlink import recover                    # noqa: E402
from agvlink.config import Config              # noqa: E402
from agvlink import config as agvconfig        # noqa: E402
from agvlink.daemon import Daemon              # noqa: E402

from test_gpiomux import GPSET0, BOOT, CHAN_CU, EN, RX, TX, FakeMux  # noqa: E402  - bo dem gia
from agvlink import gpiomux                    # noqa: E402

INI = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "config.ini")

BOOT_OK = ("ets Jun  8 2016 00:22:57\r\n"
           "rst:0x1 (POWERON_RESET),boot:0x13 (SPI_FAST_FLASH_BOOT)\r\n"
           "$BOOT,120,v0.9,new,7,1,MAP*3A\r\n")
BOOT_DOWNLOAD = "rst:0x10 (RTCWDT_RTC_RESET),boot:0x3 (DOWNLOAD_BOOT(UART0/UART1/SDIO))\r\n"
# Loi 1 cua ban 1.1.0 (2026-11-28): `--reset-only` bao DAT nhung ESP KHONG reset. Day la log THAT
# doc duoc luc do: khung cua phien DANG CHAY, t_ms tang tiep, KHONG co $BOOT.
APP_DANG_CHAY = ("$ODO,297675,115,125,0,0,0*00\r\n"
                 "$ODO,297855,115,125,0,0,0*00\r\n"
                 "$LOG,311455,nf: T_cho 2000 ms*00\r\n")


class FakePins:
    def __init__(self):
        self.ops = []

    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)
        return lambda: self.ops.append(name)


# ---------------------------------------------------------------- trinh tu chan

class TestTrinhTuChan(unittest.TestCase):
    def test_io0_nha_len_truoc_khi_en_low(self):
        ops = [op for op, _ in esp_boot.reset_steps()]
        self.assertLess(ops.index("boot_release"), ops.index("en_low"))

    def test_khong_con_lai_io0_high(self):
        """2026-11-18 (nguoi dung duyet): R53 = 0 om + pull-up 963 om tren bo -> CHI nha IO0,
        khong lai OUTPUT HIGH (de nut BOOT luc Pi lai HIGH = chap chan Pi xuong GND)."""
        self.assertNotIn("boot_high", [op for op, _ in esp_boot.reset_steps()])
        self.assertNotIn("boot_high", [op for op, _ in esp_boot.reset_steps(set_uart=False)])

    def test_nha_io0_sau_khi_tha_en(self):
        ops = [op for op, _ in esp_boot.reset_steps()]
        self.assertLess(ops.index("en_release"), len(ops) - 1)
        self.assertEqual(ops[-1], "boot_release")

    def test_giu_en_low_du_100ms_va_io0_them_300ms(self):
        steps = esp_boot.reset_steps()
        names = [op for op, _ in steps]
        i_en_low, i_en_rel = names.index("en_low"), names.index("en_release")
        ngu_en = sum(a for op, a in steps[i_en_low:i_en_rel] if op == "sleep")
        ngu_io0 = sum(a for op, a in steps[i_en_rel:] if op == "sleep")
        self.assertGreaterEqual(ngu_en, 0.1)
        self.assertGreaterEqual(ngu_io0, 0.3)

    def test_khong_bao_gio_keo_io0_low_khi_reset(self):
        self.assertNotIn("boot_low", [op for op, _ in esp_boot.reset_steps()])

    def test_khong_dong_uart_khi_duong_usb_dang_chay(self):
        ops = [op for op, _ in esp_boot.reset_steps(set_uart=False)]
        self.assertNotIn("uart_gpio", ops)
        self.assertEqual(ops[0], "boot_release")

    def test_reset_pins_chay_dung_thu_tu(self):
        pins, ngu = FakePins(), []
        esp_boot.reset_pins(pins, sleeper=ngu.append)
        self.assertEqual(pins.ops, ["uart_gpio", "boot_release", "en_low", "en_release",
                                    "boot_release"])
        self.assertEqual(ngu, [esp_boot.EN_PULSE_S, esp_boot.BOOT_HOLD_S])


# ---------------------------------------------------------------- doc log khoi dong

class TestDocLogKhoiDong(unittest.TestCase):
    def test_firmware(self):
        self.assertEqual(esp_boot.classify_boot(BOOT_OK), esp_boot.FIRMWARE)

    def test_download_boot_0x3(self):
        self.assertEqual(esp_boot.classify_boot(BOOT_DOWNLOAD), esp_boot.DOWNLOAD)

    def test_boot_0x13_la_boot_thuong(self):
        self.assertEqual(esp_boot.classify_boot("rst:0x1,boot:0x13 (SPI_FAST_FLASH_BOOT)"),
                         esp_boot.ROM_OK)

    def test_im_lang(self):
        for t in ("", "   \r\n", None):
            self.assertEqual(esp_boot.classify_boot(t), esp_boot.IM_LANG)

    def test_rac_thi_khong_ro_va_khong_nhay_lai(self):
        self.assertEqual(esp_boot.classify_boot("\xff\xfe rac"), esp_boot.KHONG_RO)
        self.assertNotIn(esp_boot.KHONG_RO, esp_boot.RETRY_KINDS)

    def test_nhay_lai_khi_download_im_lang_hoac_app_cu_van_chay(self):
        self.assertEqual(set(esp_boot.RETRY_KINDS),
                         {esp_boot.DOWNLOAD, esp_boot.IM_LANG, esp_boot.APP_CHAY})

    # ---------- loi 1 ban 1.1.0: khung cua phien DANG CHAY khong duoc coi la "da boot" ----------
    def test_phien_dang_chay_khong_phai_da_boot(self):
        self.assertEqual(esp_boot.classify_boot(APP_DANG_CHAY), esp_boot.APP_CHAY)
        self.assertIn(esp_boot.APP_CHAY, esp_boot.RETRY_KINDS)
        self.assertEqual(esp_boot.boot_time_of(APP_DANG_CHAY), 297675)
        self.assertFalse(esp_boot.boot_fresh(APP_DANG_CHAY))

    def test_phien_dang_chay_roi_co_BOOT_thi_dat(self):
        """Nhay EN lai an -> trong cung cua so doc co ca khung cu va $BOOT moi."""
        self.assertEqual(esp_boot.classify_boot(APP_DANG_CHAY + BOOT_OK), esp_boot.FIRMWARE)

    def test_moi_khung_co_t_ms_deu_bi_kiem_do_moi(self):
        for ten in ("ODO", "STA", "PWR", "EVT", "CSV", "LOG"):
            tre = "$%s,120,x*00" % ten
            gia = "$%s,297675,x*00" % ten
            self.assertEqual(esp_boot.classify_boot(tre), esp_boot.FIRMWARE, tre)
            self.assertEqual(esp_boot.classify_boot(gia), esp_boot.APP_CHAY, gia)

    def test_nguong_do_moi(self):
        self.assertEqual(esp_boot.BOOT_FRESH_MS, 5000)
        self.assertGreater(esp_boot.BOOT_FRESH_MS, esp_boot.BOOT_READ_S * 1000)
        self.assertEqual(esp_boot.classify_boot("$ODO,%d,x*00" % (esp_boot.BOOT_FRESH_MS - 1)),
                         esp_boot.FIRMWARE)
        self.assertEqual(esp_boot.classify_boot("$ODO,%d,x*00" % esp_boot.BOOT_FRESH_MS),
                         esp_boot.APP_CHAY)

    def test_tom_tat_giu_dong_rst_boot_va_cat_ngan(self):
        s = esp_boot.boot_summary(BOOT_OK)
        self.assertIn("rst:0x1", s)
        self.assertIn("$BOOT", s)
        self.assertNotIn("\n", s)
        self.assertEqual(esp_boot.boot_summary(""), "(khong co byte nao)")
        self.assertLessEqual(len(esp_boot.boot_summary("x" * 999)), 110)


# ---------------------------------------------------------------- xung EN (ban 1.1.0, hang muc C)

class TestXungEN(unittest.TestCase):
    """CHAN EN O TRANG THAI BIEN - so do THAT 2026-11-28 tren xe moi (nguoi dung chot):

       10:51  vao DOWNLOAD xung 100 ms -> DAT
       15:13  vao DOWNLOAD xung 100 ms -> KHONG DAT ("Invalid head of packet (0x24)")
       15:13  reset 500 ms -> khong; 1000 ms -> khong; 2000 ms -> CO (VUA_BOOT)
       15:13  `--hold-en 10` -> CO reset, VOM tai ESP_EN = 0,21 V
       15:16  `--en-pulse 2000` -> ca hai duong DAT ngay lan 1

    CUNG mot do dai xung (100 ms) cho HAI ket qua trai nguoc trong cung ngay => khong co "do dai dung
    cho duong nap" nhu ban 1.1.0/1.2.0 doan.

    CAP NHAT 2026-12-20 (nguoi dung yeu cau): thang BAT DAU LAI TU 100 ms. Bang chung moi la
    `ESP32_AGV/tools/gpio_soak.py` ngay 20/12 - 168/168 luot nhay EN an, rieng bac 100 ms 10/10 va
    200 ms 10/10, moi luot deu IM trong luc giu EN roi ra `rst:0x1` + `$BOOT` khi nha
    (data/2026-12-20/gpio_soak/README.md). Thang VAN LEO khi bac ngan truot, nen ket luan cu
    "xung ngan la BIEN" khong bi vut di - no chi khong con la ly do de BO HAN bac ngan.
    """

    def test_hai_thang_rieng_tang_dan_tu_100_ms(self):
        """Hai thang RIENG BIET, moi duong mot thang, ca hai bat dau tu 100 ms va tang dan."""
        self.assertEqual(esp_boot.EN_PULSE_NAP_STEPS_MS, (100, 500, 2000, 5000))
        self.assertEqual(esp_boot.EN_PULSE_RESET_STEPS_MS, (100, 500, 2000, 5000))
        for b in (esp_boot.EN_PULSE_NAP_STEPS_S, esp_boot.EN_PULSE_RESET_STEPS_S):
            self.assertAlmostEqual(b[0], 0.1)
            self.assertTrue(all(b[i] < b[i + 1] for i in range(len(b) - 1)))   # tang dan

    def test_ten_cu_tro_dung_thang_moi(self):
        """But danh cu (daemon.py, test cu) phai tro vao thang moi."""
        self.assertEqual(esp_boot.EN_PULSE_STEPS_S, esp_boot.EN_PULSE_RESET_STEPS_S)
        self.assertAlmostEqual(esp_boot.EN_PULSE_S, 0.1)
        self.assertAlmostEqual(esp_boot.EN_PULSE_DL_S, 0.1)
        self.assertEqual(esp_boot.BOOT_RETRY_MAX, len(esp_boot.EN_PULSE_RESET_STEPS_S) - 1)

    def test_bac_dai_van_con_trong_thang(self):
        """Bac dai KHONG duoc bo: 100 ms truot thi phai con duong leo len 2 s / 5 s nhu cu."""
        for dai in (2000, 5000):
            self.assertIn(dai, esp_boot.EN_PULSE_NAP_STEPS_MS)
            self.assertIn(dai, esp_boot.EN_PULSE_RESET_STEPS_MS)
        self.assertIn(5.0, esp_boot.pulse_plan())

    def test_ke_hoach_xung_theo_so_lan(self):
        self.assertEqual(esp_boot.pulse_plan(), [0.1, 0.5, 2.0, 5.0])
        self.assertEqual(esp_boot.pulse_plan(retries=0), [0.1])
        # retries nhieu hon so buoc -> giu buoc dai nhat, khong tu giam
        self.assertEqual(esp_boot.pulse_plan(retries=5), [0.1, 0.5, 2.0, 5.0, 5.0, 5.0])

    def test_ep_mot_do_dai(self):
        """`pulse_s` (but danh cu) -> moi lan deu bang nhau, khong leo thang."""
        self.assertEqual(esp_boot.pulse_plan(pulse_s=3.0), [3.0] * len(esp_boot.pulse_plan()))

    def test_giu_en_low_that_su_dai_dan(self):
        """Kiem tren doi tuong chan gia: thoi gian `sleep` giua en_low va nha EN phai dai dan."""
        pins, ngu = FakePins(), []
        ghi = []
        esp_boot.reset_and_verify(pins, lambda: APP_DANG_CHAY, log=ghi.append,
                                  sleeper=ngu.append)
        # moi lan: [pulse, BOOT_HOLD_S] -> lay cac phan tu chan
        xung = ngu[0::2]
        self.assertEqual(xung, list(esp_boot.EN_PULSE_RESET_STEPS_S))
        self.assertTrue(any("giu LOW 100 ms" in x for x in ghi))
        self.assertTrue(any("giu LOW 5000 ms" in x for x in ghi))


class TestThangRieng(unittest.TestCase):
    """Yeu cau 1 + 4: thang rieng cho tung duong, va NHO BAC DA AN qua file trang thai."""

    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.f = os.path.join(self.d, esp_boot.PULSE_STATE_NAME)

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def test_thang_day_du_khi_chua_biet_gi(self):
        self.assertEqual(esp_boot.pulse_steps_ms(esp_boot.NAP), (100, 500, 2000, 5000))
        self.assertEqual(esp_boot.pulse_steps_ms(esp_boot.RESET), (100, 500, 2000, 5000))

    def test_ep_mot_bac_duy_nhat(self):
        """`--en-pulse-nap 8000` -> DUNG mot bac, khong leo thang (nguoi dung da noi ro)."""
        self.assertEqual(esp_boot.pulse_steps_ms(esp_boot.NAP, forced_ms=8000), (8000,))
        self.assertEqual(esp_boot.pulse_steps_s(esp_boot.RESET, forced_ms=2500), (2.5,))

    def test_bac_da_nho_KHONG_con_cat_thang(self):
        """2026-12-20 (nguoi dung yeu cau): bac da nho khong duoc keo bac DAU len nua.

        Truoc do mot lan phai dung 5000 ms la tu do ve sau MOI lan nap deu bat dau tu 5000 ms
        (`en_pulse_last.json` ngay 20/12 dang nho 5000 cho ca hai duong) - mat ~9,8 s moi lan nap
        du bac 100 ms van an. Nay thang luon chay tu bac ngan nhat.
        """
        day_du = (100, 500, 2000, 5000)
        for nho in (3000, 5000, 8000):
            self.assertEqual(esp_boot.pulse_steps_ms(esp_boot.NAP, start_ms=nho), day_du)
            self.assertEqual(esp_boot.pulse_steps_ms(esp_boot.RESET, start_ms=nho), day_du)

    def test_co_CLI_uu_tien_hon_bac_da_nho(self):
        """`--en-pulse-nap` VAN la tieng noi cuoi cung: dung mot bac do, khong leo thang."""
        self.assertEqual(esp_boot.pulse_steps_ms(esp_boot.NAP, forced_ms=2000, start_ms=5000), (2000,))

    def test_ghi_roi_doc_lai(self):
        self.assertTrue(esp_boot.save_last_pulse_ms(esp_boot.NAP, 3000, self.f))
        self.assertEqual(esp_boot.load_last_pulse_ms(esp_boot.NAP, self.f), 3000)
        self.assertIsNone(esp_boot.load_last_pulse_ms(esp_boot.RESET, self.f))   # duong kia doc lap
        self.assertTrue(esp_boot.save_last_pulse_ms(esp_boot.RESET, 5000, self.f))
        self.assertEqual(esp_boot.load_last_pulse_ms(esp_boot.NAP, self.f), 3000)
        self.assertEqual(esp_boot.load_last_pulse_ms(esp_boot.RESET, self.f), 5000)

    def test_thieu_file_hoac_file_hong_thi_coi_nhu_chua_biet(self):
        """File trang thai la TOI UU HOA: thieu / hong KHONG duoc lam do viec nap."""
        self.assertEqual(esp_boot.load_pulse_state(self.f), {})
        self.assertIsNone(esp_boot.load_last_pulse_ms(esp_boot.NAP, self.f))
        with open(self.f, "w") as fh:
            fh.write("{khong phai json")
        self.assertEqual(esp_boot.load_pulse_state(self.f), {})
        self.assertIsNone(esp_boot.load_last_pulse_ms(esp_boot.NAP, self.f))
        self.assertEqual(esp_boot.pulse_steps_ms(esp_boot.NAP,
                                                 start_ms=esp_boot.load_last_pulse_ms(esp_boot.NAP, self.f)),
                         (100, 500, 2000, 5000))

    def test_so_vo_ly_trong_file_bi_bo_qua(self):
        for xau in ("abc", -5, 0, 999999, None):
            with open(self.f, "w") as fh:
                json.dump({esp_boot.NAP: xau}, fh)
            self.assertIsNone(esp_boot.load_last_pulse_ms(esp_boot.NAP, self.f))

    def test_ghi_that_bai_khong_nem_ngoai_le(self):
        self.assertFalse(esp_boot.save_last_pulse_ms(esp_boot.NAP, 2000,
                                                     os.path.join(self.d, "khong", "co", "\0x")))
        self.assertFalse(esp_boot.save_last_pulse_ms("khong_phai_duong", 2000, self.f))

    def test_duong_file_mac_dinh_nam_trong_run_dir(self):
        p = esp_boot.pulse_state_path()
        self.assertTrue(p.endswith(esp_boot.PULSE_STATE_NAME))
        self.assertIn("agv" + "_link", p)       # ten duong THAT viet GHEP (quy tac du an)

    def test_reset_and_verify_dung_dung_thang_da_cho(self):
        """Thang da loc theo file trang thai KHONG duoc dem lai cho du retries + 1 phan tu."""
        pins, ngu = FakePins(), []
        esp_boot.reset_and_verify(pins, lambda: APP_DANG_CHAY, sleeper=ngu.append,
                                  steps_s=esp_boot.pulse_steps_s(esp_boot.RESET, forced_ms=5000))
        self.assertEqual(ngu[0::2], [5.0])      # dung MOT lan, khong phai 4 lan


class TestNhayLai(unittest.TestCase):
    def _chay(self, texts, strict=False):
        pins, ghi = FakePins(), []
        ok, tries = esp_boot.reset_and_verify(pins, lambda: texts.pop(0), log=ghi.append,
                                              sleeper=lambda s: None, strict=strict)
        return ok, tries, pins.ops.count("en_low"), ghi

    def test_dat_ngay_lan_dau(self):
        ok, tries, n, _ = self._chay([BOOT_OK])
        self.assertEqual((ok, n, len(tries)), (True, 1, 1))

    def test_im_lang_roi_dat(self):
        ok, tries, n, ghi = self._chay(["", BOOT_OK])
        self.assertEqual((ok, n), (True, 2))
        self.assertEqual([k for _, k, _, _ in tries], [esp_boot.IM_LANG, esp_boot.FIRMWARE])
        self.assertTrue(any("im lang" in x for x in ghi))

    def test_download_mai_thi_dung_sau_tran(self):
        ok, tries, n, ghi = self._chay([BOOT_DOWNLOAD] * (esp_boot.BOOT_RETRY_MAX + 1))
        self.assertFalse(ok)
        self.assertEqual(n, esp_boot.BOOT_RETRY_MAX + 1)
        self.assertEqual(len(tries), esp_boot.BOOT_RETRY_MAX + 1)
        nhay = [x for x in ghi if x.startswith("nhay EN lan")]
        self.assertTrue(all("lan %d" % (i + 1) in nhay[i] for i in range(len(tries))))

    def test_app_cu_van_chay_thi_nhay_lai_roi_KHONG_DAT(self):
        """Loi 1: truoc ban 1.1.0 ca 3 lan nay deu bi coi la DAT ngay tu lan 1."""
        ok, tries, n, ghi = self._chay([APP_DANG_CHAY] * (esp_boot.BOOT_RETRY_MAX + 1))
        self.assertFalse(ok)
        self.assertEqual(n, esp_boot.BOOT_RETRY_MAX + 1)
        self.assertEqual([k for _, k, _, _ in tries], [esp_boot.APP_CHAY] * (esp_boot.BOOT_RETRY_MAX + 1))
        self.assertTrue(any("EN chua reset duoc" in x for x in ghi))
        # Nhay lai phai KEO DAI THEM, khong nhay y nguyen (hang muc C ban 1.1.0)
        xung = [pw for _, _, _, pw in tries]
        self.assertEqual(xung, list(esp_boot.EN_PULSE_STEPS_S[:len(xung)]))
        self.assertTrue(all(xung[k] < xung[k + 1] for k in range(len(xung) - 1)))

    def test_app_cu_roi_reset_an_thi_dat(self):
        ok, tries, n, _ = self._chay([APP_DANG_CHAY, BOOT_OK])
        self.assertEqual((ok, n), (True, 2))
        self.assertEqual([k for _, k, _, _ in tries], [esp_boot.APP_CHAY, esp_boot.FIRMWARE])

    def test_strict_doi_bang_chung_vua_boot(self):
        """Duong NAP chap nhan $ACK (viec mo N8); --reset-only thi khong."""
        chi_ack = ["$ACK,60000,PING*7A"] * (esp_boot.BOOT_RETRY_MAX + 1)
        ok, tries, _, _ = self._chay(list(chi_ack))
        self.assertTrue(ok)
        self.assertEqual(tries[0][1], esp_boot.APP_KHONG_RO)
        ok, _, n, _ = self._chay(list(chi_ack), strict=True)
        self.assertFalse(ok)
        self.assertEqual(n, esp_boot.BOOT_RETRY_MAX + 1)
        # strict van DAT khi co bang chung vua boot
        self.assertTrue(self._chay([BOOT_OK], strict=True)[0])

    def test_in_ro_tung_lan(self):
        _, _, _, ghi = self._chay(["", BOOT_DOWNLOAD, BOOT_OK])
        self.assertEqual(len([x for x in ghi if x.startswith("nhay EN lan")]), 3)


# ---------------------------------------------------------------- chan that (bo dem gia)

class TestEspPinsTrenMuxGia(unittest.TestCase):
    def test_nha_io0_pull_up_truoc_gpclr_en(self):
        """2026-11-18: KHONG ghi GPSET0 nua (bo lai IO0 HIGH); IO0 phai duoc nha + pull UP TRUOC
        khi keo EN xuong LOW (ESP lay mau IO0 luc het reset)."""
        mux = FakeMux()
        esp_boot.reset_pins(esp_boot.EspPins(mux), sleeper=lambda s: None)
        self.assertNotIn((GPSET0, 1 << BOOT), mux.writes)
        pull_boot = gpiomux._PUPPDN0 + 4 * (BOOT // 16)
        i_pull = next(i for i, (o, v) in enumerate(mux.writes)
                      if o == pull_boot and (v >> (2 * (BOOT % 16))) & 3 == 1)
        i_clr = next(i for i, (o, v) in enumerate(mux.writes)
                     if o == gpiomux._GPCLR0 and v == 1 << EN)
        self.assertLess(i_pull, i_clr)
        self.assertEqual((mux.get_function(BOOT), mux.get_pull(BOOT)), ("INPUT", "UP"))

    def test_khong_bao_gio_lai_en_len_high(self):
        mux = FakeMux()
        esp_boot.reset_pins(esp_boot.EspPins(mux), sleeper=lambda s: None)
        self.assertNotIn((GPSET0, 1 << EN), mux.writes)

    def test_xong_thi_ca_hai_chan_ve_input_keo_len(self):
        mux = FakeMux()
        with mux.esp_boot_session():
            esp_boot.reset_pins(esp_boot.EspPins(mux), sleeper=lambda s: None)
        for pin in (EN, BOOT):
            self.assertEqual((mux.get_function(pin), mux.get_pull(pin)), ("INPUT", "UP"))

    def test_esp_pins_dung_chan_cua_mux_khong_phai_hang_so_module(self):
        """EspPins phai lay so chan tu `mux.pins` (de cau hinh config.ini co hieu luc)."""
        mux = FakeMux()
        pins = esp_boot.EspPins(mux)
        self.assertEqual(tuple(pins.pins), (TX, RX, EN, BOOT))
        pins.en_low()
        self.assertEqual(mux.get_function(EN), "OUTPUT")
        self.assertEqual(mux.get_level(EN), 0)

    def test_uart_gpio_dat_alt4_cho_gpio8_9(self):
        """Buoc `uart_gpio` cua trinh tu reset phai dat ALT4 (UART4) cho GPIO8/9."""
        mux = FakeMux()
        esp_boot.reset_pins(esp_boot.EspPins(mux), sleeper=lambda s: None)
        self.assertEqual(mux.get_function(TX), gpiomux.UART_ALT)
        self.assertEqual(mux.get_function(RX), gpiomux.UART_ALT)

    def test_trinh_tu_chan_khong_doi_o_ban_5_20(self):
        """Doi SO CHAN thi duoc, doi TRINH TU thi khong (yeu cau 3 cua nguoi dung 2026-11-20)."""
        self.assertEqual([op for op, _ in esp_boot.reset_steps()],
                         ["uart_gpio", "boot_release", "en_low", "sleep", "en_release", "sleep",
                          "boot_release"])
        self.assertEqual([op for op, _ in esp_boot.reset_steps(en_idle_high=True)],
                         ["uart_gpio", "boot_release", "en_low", "sleep", "en_high", "sleep",
                          "boot_release"])


# ---------------------------------------------------------------- daemon agv-link

class FakePort:
    def __init__(self, data=b""):
        self.data, self.closed, self.fd = data, False, -1
        self.dtr = self.rts = True

    @property
    def in_waiting(self):
        return len(self.data)

    def read(self, n=1):
        out, self.data = self.data[:n], self.data[n:]
        return out

    def reset_input_buffer(self):
        pass

    def close(self):
        self.closed = True


class TestDaemonReset(unittest.TestCase):
    def setUp(self):
        self.d = Daemon(Config(INI))
        self.d.phien = {"state": phien.CHAY_XE, "since": 0.0, "by": phien.TAY, "ly_do": "test"}
        self.d.mux = FakeMux()
        # config.ini da ve `en_hold_high = no` o ban 5.20 (chan EN la GPIO22 lanh + module keo len).
        # Cac bai duoi van phai kiem TINH NANG nay -> bat tay o day; rieng cac bai ve mac dinh thi
        # doc truc tiep config.ini / DEFAULTS.
        self.d.cfg.en_hold_high = True
        self.p = self.d.gpio
        self.p.dev = "/dev/cong-gia-trong-test"      # chuoi gia, KHONG bao gio mo cong that
        self.p.port = FakePort()
        # E-13 (2026-11-22): bac 3 phai hoi `GET,STA` esp_sta_asks lan truoc khi duoc reset. Cac bai
        # duoi thu GIOI HAN TAN SUAT nen coi nhu da hoi du (co bai rieng cho buoc hoi trong
        # tests/test_daemon_recover.py: TestKhongResetEspDangSong / TestGuiCauHoiSta).
        self.d.sta_asks = self.d.cfg.esp_sta_asks

    def test_cau_hinh_bat_nac_reset_gpio(self):
        self.assertTrue(self.d.cfg.esp_reset_gpio)

    def test_en_hold_high_tat_trong_config_ini(self):
        """BAN 5.20: config.ini cua xe moi ve `no` - chan EN la GPIO22 (lanh) + module keo len 10 kom.

        Truoc 5.20 dong nay la `yes` de bu dien ap cho chan CU GPIO23 bi ro ~31 kom.
        """
        self.assertFalse(Config(INI).en_hold_high)

    def test_chan_tu_config_ini_la_bo_moi(self):
        """pi_link/config.ini phai khai 4 chan cua ban 5.20; chan cu bi check_pins tu choi."""
        self.assertEqual(tuple(Config(INI).pins), (8, 9, 22, 17))
        self.assertEqual((TX, RX, EN, BOOT), (8, 9, 22, 17))

    def test_en_hold_high_no_thi_reset_keo_low_roi_nha_input_pull_up(self):
        """Yeu cau 3f: co TAT -> reset chi KEO LOW chan EN roi nha ve INPUT + pull-up."""
        d = self.d
        d.cfg.en_hold_high = False
        d.mux.writes.clear()
        self.assertTrue(d.reset_esp(self.p))
        self.assertIn((gpiomux._GPCLR0, 1 << EN), d.mux.writes)        # da keo LOW
        self.assertNotIn((GPSET0, 1 << EN), d.mux.writes)              # KHONG lai HIGH
        self.assertEqual((d.mux.get_function(EN), d.mux.get_pull(EN)), ("INPUT", "UP"))
        self.assertEqual((d.mux.get_function(BOOT), d.mux.get_pull(BOOT)), ("INPUT", "UP"))
        self.assertFalse(d.en_held)

    def test_daemon_khong_cham_duoc_chan_cu(self):
        """Yeu cau 3f: moi lenh toi GPIO14/15/23/24 bi tu choi, khong ghi thanh ghi nao."""
        d = self.d
        d.mux.writes.clear()
        for pin in CHAN_CU:
            for fn in (d.mux.esp_drive_low, d.mux.esp_drive_high, d.mux.esp_release):
                with self.assertRaises(gpiomux.GpioMuxError):
                    fn(pin)
        self.assertEqual(d.mux.writes, [])

    def test_nha_txd_dung_gpio8(self):
        """Yeu cau 3d: "nha TXD khi dang dung duong usb" phai la GPIO8 (truoc la GPIO14)."""
        d = self.d
        d.gpio_enabled = True
        d.mux.uart_gpio_mode()
        d.apply_mux(d.usb)                       # dang dung usb -> nha chan TX
        self.assertEqual(d.mux.get_function(TX), "INPUT")
        self.assertEqual(d.mux.get_function(RX), gpiomux.UART_ALT)
        self.assertIn("GPIO%d" % TX, d.uart_pins_text())
        self.assertIn("alt4", d.uart_pins_text())

    def test_mac_dinh_trong_code_la_no(self):
        """Mac dinh TRONG CODE phai la `no` = hanh vi cu; chi config.ini moi bat len."""
        self.assertEqual(agvconfig.DEFAULTS["link"]["en_hold_high"], "no")
        cfg = Config(os.path.join(os.path.dirname(__file__), "khong-co-file-nay.ini"))
        self.assertFalse(cfg.en_hold_high)

    def test_phien_nghi_thi_tra_chan_en_ve_input(self):
        """NGHI = nguoi dung tat nguon ESP -> KHONG day 3,3 V vao EN cua ESP dang tat."""
        d = self.d
        self.assertTrue(d.sync_en_pin())                  # dang CHAY_XE
        self.assertEqual(d.mux.get_function(EN), "OUTPUT")
        d.apply_phien({"state": phien.NGHI, "since": 0.0, "by": phien.TAY, "ly_do": "Agvrun 0"})
        self.assertEqual(d.mux.get_function(EN), "INPUT")
        self.assertEqual(d.mux.get_pull(EN), "UP")
        self.assertFalse(d.en_held)

    def test_quay_lai_chay_xe_thi_lai_high_lai(self):
        d = self.d
        d.apply_phien({"state": phien.NGHI, "since": 0.0, "by": phien.TAY, "ly_do": "Agvrun 0"})
        self.assertEqual(d.mux.get_function(EN), "INPUT")
        d.apply_phien({"state": phien.CHAY_XE, "since": 0.0, "by": phien.TAY, "ly_do": "Agvrun 1"})
        self.assertEqual(d.mux.get_function(EN), "OUTPUT")
        self.assertEqual(d.mux.get_level(EN), 1)
        self.assertTrue(d.en_held)

    def test_khoi_dong_trong_phien_nghi_thi_khong_lai_high(self):
        d = self.d
        d.phien = {"state": phien.NGHI, "since": 0.0, "by": phien.TAY, "ly_do": "test"}
        self.assertFalse(d.sync_en_pin())
        self.assertEqual(d.mux.get_function(EN), "INPUT")
        self.assertFalse(d.en_held)

    def test_nghi_thi_reset_khong_giu_en_high(self):
        """Phien NGHI (neu co duong nao goi reset_esp) -> chan ve INPUT nhu cu."""
        d = self.d
        d.phien = {"state": phien.NGHI, "since": 0.0, "by": phien.TAY, "ly_do": "test"}
        self.assertTrue(d.reset_esp(self.p))
        self.assertEqual(d.mux.get_function(EN), "INPUT")

    def test_hold_en_high_lai_output_high_va_nha_khi_dung(self):
        """en_hold_high: chan EN OUTPUT HIGH luc chay, tra ve INPUT khi dung (tinh nang giu o 5.20)."""
        self.assertTrue(self.d.hold_en_high())
        self.assertEqual(self.d.mux.get_function(EN), "OUTPUT")
        self.assertEqual(self.d.mux.get_level(EN), 1)
        self.assertTrue(self.d.en_held)
        self.assertTrue(self.d.release_en_pin())
        self.assertEqual(self.d.mux.get_function(EN), "INPUT")
        self.assertEqual(self.d.mux.get_pull(EN), "UP")
        self.assertFalse(self.d.release_en_pin())       # goi lai: khong lam gi, khong loi

    def test_co_tat_thi_khong_cham_chan_en(self):
        self.d.cfg.en_hold_high = False
        self.assertFalse(self.d.hold_en_high())
        self.assertEqual(self.d.mux.writes, [])
        self.assertEqual(self.d.mux.get_function(EN), "INPUT")

    def test_reset_xong_thi_chan_en_ve_output_high(self):
        """Trinh tu reset: LOW du lau roi ve OUTPUT HIGH, KHONG ve INPUT."""
        esp_boot.reset_pins(esp_boot.EspPins(self.d.mux), sleeper=lambda s: None,
                            en_idle_high=True, set_uart=False)
        self.assertEqual(self.d.mux.get_function(EN), "OUTPUT")
        self.assertEqual(self.d.mux.get_level(EN), 1)
        self.assertIn((gpiomux._GPCLR0, 1 << EN), self.d.mux.writes)   # da keo LOW truoc do

    def test_daemon_reset_giu_chan_en_high(self):
        self.assertTrue(self.d.reset_esp(self.p))
        self.assertEqual(self.d.mux.get_function(EN), "OUTPUT")
        self.assertEqual(self.d.mux.get_level(EN), 1)
        self.assertEqual(self.d.mux.get_function(BOOT), "INPUT")
        self.assertTrue(self.d.en_held)

    def test_sigterm_tra_chan_en_ve_input(self):
        """SIGTERM -> running = False -> vong lap ket thuc -> finally tra chan ve INPUT."""
        class FakeHub:
            pty_name = "fake"

            def rfds(self):
                return []

            def wfds(self):
                return []

            def n_clients(self):
                return 0

            dropped_tx = 0

            def poll_pty(self):
                pass

            def close(self):
                self.closed = True

        d = self.d
        d.hub = FakeHub()
        d.paths = []
        d.cfg.status_file = os.path.join(os.path.dirname(__file__), "khong-ton-tai.json")
        d.setup = lambda: (d.hold_en_high(), None)[1]
        d._stop()                       # giong signal handler cua SIGTERM
        d.run()
        self.assertEqual(d.mux.get_function(EN), "INPUT")
        self.assertEqual(d.mux.get_pull(EN), "UP")
        self.assertFalse(d.en_held)

    def test_setup_loi_van_tra_chan_en_ve_input(self):
        """Thoat do ngoai le trong setup() -> van phai nha chan (lop bao ve thu hai)."""
        d = self.d

        def no_setup():
            d.hold_en_high()
            raise RuntimeError("setup loi")

        d.setup = no_setup
        with self.assertRaises(RuntimeError):
            d.run()
        self.assertEqual(d.mux.get_function(EN), "INPUT")
        self.assertFalse(d.en_held)

    def test_reset_gpio_dung_ham_chung(self):
        self.d.cfg.en_hold_high = False     # co tat -> hanh vi nhu truoc 2026-11-19
        goi = {}
        goc = esp_boot.reset_pins

        def do(pins, **kw):
            goi["pins"] = pins
            return goc(pins, sleeper=lambda s: None, **{k: v for k, v in kw.items() if k != "sleeper"})

        esp_boot.reset_pins = do
        try:
            self.assertTrue(self.d.reset_esp(self.p))
        finally:
            esp_boot.reset_pins = goc
        self.assertIsInstance(goi["pins"], esp_boot.EspPins)
        self.assertNotIn((GPSET0, 1 << BOOT), self.d.mux.writes)     # 2026-11-18: khong lai IO0 HIGH
        self.assertIn((gpiomux._GPCLR0, 1 << EN), self.d.mux.writes)
        for pin in (EN, BOOT):                                      # nha lai sau khi xong
            self.assertEqual(self.d.mux.get_function(pin), "INPUT")

    def test_tat_bang_cau_hinh_thi_khong_cham_chan(self):
        self.d.cfg.esp_reset_gpio = False
        self.assertFalse(self.d.reset_esp(self.p))
        self.assertEqual(self.d.mux.writes, [])

    def test_phien_nghi_thi_khong_reset(self):
        self.d.phien = {"state": phien.NGHI, "since": 0.0, "by": phien.TAY, "ly_do": "test"}
        self.p.fail_streak = 3
        self.d.reset_esp = lambda p: self.fail("phien NGHI khong duoc reset ESP")
        self.d.recover_link(self.p, "test")
        self.assertEqual(self.d.link_resets, 0)

    def test_gioi_han_3_lan_moi_10_phut(self):
        cfg = self.d.cfg
        self.assertEqual((cfg.esp_reset_win_max, cfg.esp_reset_win_s), (3, 600.0))
        for lan in range(1, 6):
            self.p.fail_streak = 3
            self.d.last_reset = -1e9          # bo qua gioi han 60 s de chi thu cua so 10 phut
            self.d.reset_esp = lambda p: True
            self.d.recover_link(self.p, "test")
            self.assertEqual(self.d.link_resets, min(lan, 3),
                             "lan %d: phai dung o 3 lan / 10 phut" % lan)

    def test_het_cua_so_thi_duoc_reset_lai(self):
        self.d.reset_times.extend([-700.0, -650.0, -620.0])    # da qua 600 s
        act, _ = recover.plan_recovery(3, False, None, 0, 1e9, 5, 60, True,
                                       resets_in_window=0, max_in_window=3)
        self.d._trim_resets(0.0)
        self.assertEqual(len(self.d.reset_times), 0)
        self.assertEqual(act, recover.RESET)

    def test_khoang_cach_60_s_van_con(self):
        self.p.fail_streak = 3
        self.d.reset_esp = lambda p: True
        self.d.recover_link(self.p, "test")
        self.p.fail_streak = 3
        self.d.recover_link(self.p, "test")                    # ngay sau do -> phai bi chan
        self.assertEqual(self.d.link_resets, 1)


class TestReadBootLogFlush(unittest.TestCase):
    """read_boot_log phai dat lai baud va flush buffer truoc khi doc (sau esptool o baud khac)."""

    def test_flush_va_dat_baud(self):
        class MockSerial:
            def __init__(self, port, baud, timeout=None):
                self.baud_init = baud
                self.baudrate = baud
                self.flushed = False
                self._data = b"$BOOT,100,v0.2,new*FF\r\n"
                self.in_waiting = len(self._data)
            def reset_input_buffer(self):
                self.flushed = True
            def read(self, n=1):
                out, self._data = self._data[:n], self._data[n:]
                self.in_waiting = len(self._data)
                return out
            def __enter__(self):
                return self
            def __exit__(self, *a):
                pass

        import agvlink.esp_boot as eb
        import importlib
        import types

        fake_serial_mod = types.ModuleType("serial")
        fake_serial_mod.Serial = MockSerial
        import sys
        old = sys.modules.get("serial")
        sys.modules["serial"] = fake_serial_mod
        try:
            importlib.invalidate_caches()
            text = eb.read_boot_log("/dev/null", seconds=0.01)
        finally:
            if old is not None:
                sys.modules["serial"] = old
            else:
                sys.modules.pop("serial", None)
        self.assertIn("$BOOT", text)


class TestGhiLogKhoiDong(unittest.TestCase):
    """Sau khi daemon tu reset ESP: khong bo trang 2 s dau ma ghi tom tat vao log."""

    def setUp(self):
        self.d = Daemon(Config(INI))
        self.d.phien = {"state": phien.CHAY_XE, "since": 0.0, "by": phien.TAY, "ly_do": "test"}
        self.p = self.d.gpio
        self.p.dev = "/dev/cong-gia-trong-test"

    def test_giu_byte_trong_giai_doan_on_dinh(self):
        self.p.port = FakePort(BOOT_OK.encode())
        self.p.settle_until = 100.0
        self.p.boot_cap_until = 100.0
        self.d.read_port(self.p, 1.0)
        self.assertIn(b"$BOOT", self.p.boot_cap)
        self.assertEqual(self.p.settle_bytes, len(BOOT_OK))

    def test_khong_giu_khi_khong_vua_reset(self):
        self.p.port = FakePort(BOOT_OK.encode())
        self.p.settle_until = 100.0
        self.d.read_port(self.p, 1.0)
        self.assertEqual(self.p.boot_cap, b"")

    def test_ghi_tom_tat_khi_het_giai_doan_on_dinh(self):
        self.p.port = FakePort()
        self.p.boot_cap_until = 100.0
        self.p.boot_cap = BOOT_OK.encode()
        with self.assertLogs("agvlink", level="INFO") as cm:
            self.d.end_settle(self.p, 1.0)
        dong = " | ".join(cm.output)
        self.assertIn(esp_boot.VUA_BOOT, dong)
        self.assertIn("rst:0x1", dong)
        self.assertEqual(self.p.boot_cap_until, 0.0)

    def test_download_thi_ghi_muc_loi(self):
        self.p.port = FakePort()
        self.p.boot_cap_until = 100.0
        self.p.boot_cap = BOOT_DOWNLOAD.encode()
        with self.assertLogs("agvlink", level="ERROR") as cm:
            self.d.log_boot_capture(self.p)
        self.assertIn("DOWNLOAD", " | ".join(cm.output))

    def test_im_lang_cung_duoc_ghi(self):
        self.p.port = FakePort()
        self.p.boot_cap_until = 100.0
        self.p.boot_cap = b""
        with self.assertLogs("agvlink", level="ERROR") as cm:
            self.d.log_boot_capture(self.p)
        self.assertIn("IM_LANG", " | ".join(cm.output))

    def test_khong_vua_reset_thi_khong_ghi_gi(self):
        with self.assertRaises(AssertionError):
            with self.assertLogs("agvlink", level="INFO"):
                self.d.log_boot_capture(self.p)


class TestDoubleFlush(unittest.TestCase):
    """read_boot_log phai flush 2 lan (lan 2 sau delay 50 ms) de bo het byte rac cua esptool 460800."""

    def test_flush_va_delay(self):
        ops = []

        class MockSerial:
            def __init__(self, port, baud, timeout=None):
                self.baudrate = baud
                self._data = b"$BOOT,100,v0.2,new*FF\r\n"
                self.in_waiting = len(self._data)
            def reset_input_buffer(self):
                ops.append("flush")
            def read(self, n=1):
                out, self._data = self._data[:n], self._data[n:]
                self.in_waiting = len(self._data)
                return out
            def __enter__(self):
                return self
            def __exit__(self, *a):
                pass

        import types
        import importlib
        fake_serial_mod = types.ModuleType("serial")
        fake_serial_mod.Serial = MockSerial
        old = sys.modules.get("serial")
        sys.modules["serial"] = fake_serial_mod

        goc_sleep = esp_boot.time.sleep
        esp_boot.time.sleep = lambda s: ops.append(("sleep", s))
        try:
            importlib.invalidate_caches()
            text = esp_boot.read_boot_log("/dev/null", seconds=0.01)
        finally:
            esp_boot.time.sleep = goc_sleep
            if old is not None:
                sys.modules["serial"] = old
            else:
                sys.modules.pop("serial", None)
        self.assertIn("$BOOT", text)
        self.assertEqual(ops[0], ("sleep", 0.05))
        self.assertEqual(ops[1], "flush")


if __name__ == "__main__":
    logging.disable(logging.CRITICAL)
    unittest.main()

# ---------------------------------------------------------------- B4: doc log khoi dong (BootLogReader)
# Viec mo N8 (2026-11-18): truoc day cong duoc mo SAU reset (>= 400 ms) + reset_input_buffer() ->
# log ROM (~50 ms) va $BOOT (~0,2-0,4 s) troi qua -> IM_LANG du ESP chay dung. Cac bai duoi mo phong
# cong bang doi tuong gia - KHONG mo cong UART that.

ACK_PING = b"$ACK,60000,PING*7A\r\n"


class FakeSerial:
    """Cong gia: tra byte theo tung lan read(), ghi lai baud da dat va byte da gui."""

    def __init__(self, chunks=None, baudrate=460800, answer_ping=None, nhat_ky=None):
        self.chunks = list(chunks or [])
        self.bauds = [baudrate]
        self._baudrate = baudrate
        self.written = b""
        self.answer_ping = answer_ping
        self.flushed = 0
        self.closed = False
        self.in_waiting = 0
        self.nhat_ky = nhat_ky if nhat_ky is not None else []

    @property
    def baudrate(self):
        return self._baudrate

    @baudrate.setter
    def baudrate(self, v):
        self._baudrate = v
        self.bauds.append(v)

    def read(self, _n=1):
        return self.chunks.pop(0) if self.chunks else b""

    def write(self, data):
        self.written += data
        if self.answer_ping is not None and b"PING" in data:
            self.chunks.append(self.answer_ping)
        return len(data)

    def flush(self):
        self.flushed += 1

    def reset_input_buffer(self):
        self.nhat_ky.append("xa_vao")
        self.chunks = [c for c in self.chunks if c is not None]

    def reset_output_buffer(self):
        self.nhat_ky.append("xa_ra")

    def close(self):
        self.closed = True


def dong_ho(buoc=0.1):
    """Dong ho gia: moi lan goi tang `buoc` giay (khong ngu that)."""
    t = [0.0]

    def now():
        t[0] += buoc
        return t[0]
    return now


def doc_gia(chunks=None, seconds=1.0, ping_at=0.3, answer_ping=None, nhat_ky=None, loi_mo=None,
            baudrate=460800, buoc=0.1):
    cong = FakeSerial(chunks, baudrate=baudrate, answer_ping=answer_ping, nhat_ky=nhat_ky)

    def opener(_port, _baud):
        if loi_mo:
            raise loi_mo
        return cong

    ghi = nhat_ky if nhat_ky is not None else []
    r = esp_boot.BootLogReader("/dev/khong-co", seconds=seconds, ping_at=ping_at, log=ghi.append,
                               opener=opener, clock=dong_ho(buoc), sleeper=lambda s: None)
    return r, cong


class TestBootLogReader(unittest.TestCase):
    def test_mo_cong_va_xa_TRUOC_khi_nhay_en(self):
        """Thu tu bat buoc: mo cong + xa bo dem -> roi moi nhay EN (khong bo mat log)."""
        nhat_ky = []
        r, cong = doc_gia([BOOT_OK.encode()], nhat_ky=nhat_ky)
        pins = FakePins()
        ok, tries = esp_boot.reset_and_verify(pins, r.read, sleeper=lambda s: None,
                                              before_reset=r.before_reset)
        self.assertTrue(ok)
        self.assertEqual(tries[0][1], esp_boot.FIRMWARE)
        self.assertEqual(nhat_ky[:2], ["xa_vao", "xa_ra"])      # xa xong moi tới chan
        self.assertEqual(pins.ops[0], "uart_gpio")
        self.assertFalse(cong.closed)
        r.close()
        self.assertTrue(cong.closed)

    def test_dat_lai_115200_sau_esptool_460800(self):
        r, cong = doc_gia([BOOT_OK.encode()], baudrate=460800)
        r.before_reset()
        self.assertEqual(cong.bauds[0], 460800)
        self.assertEqual(cong.baudrate, 115200)
        self.assertEqual(esp_boot.classify_boot(r.read()), esp_boot.FIRMWARE)

    def test_boot_tre_van_bat_duoc(self):
        """$BOOT toi muon (sau 2 lan read rong) - cong mo san nen khong bo mat."""
        r, _ = doc_gia([b"", b"", b"ets Jun  8 2016\r\n", b"$BOOT,120,v0.9,new,7,1,MAP*3A\r\n"],
                       seconds=1.0, ping_at=None)
        self.assertEqual(esp_boot.classify_boot(r.read()), esp_boot.FIRMWARE)

    def test_firmware_im_lang_tra_loi_ping(self):
        """new_t02_io khong phat dinh ky -> phai GUI $PING moi biet app dang chay.

        Tu ban 1.1.0: `$ACK` chi chung to APP DANG CHAY (khong mang t_ms nen khong biet vua boot hay
        khong) -> APP_KHONG_RO. Duong NAP van chap nhan (viec mo N8), `--reset-only` thi khong.
        """
        r, cong = doc_gia([], ping_at=0.0, answer_ping=ACK_PING)
        text = r.read()
        self.assertEqual(r.pings, 1)
        self.assertIn(b"$PING,60000*", cong.written)
        self.assertEqual(esp_boot.classify_boot(text), esp_boot.APP_KHONG_RO)
        self.assertNotIn(esp_boot.APP_KHONG_RO, esp_boot.RETRY_KINDS)

    def test_khong_byte_nao_van_la_im_lang(self):
        r, cong = doc_gia([], ping_at=0.0)        # gui PING nhung ESP khong tra loi
        self.assertEqual(esp_boot.classify_boot(r.read()), esp_boot.IM_LANG)
        self.assertIn(b"PING", cong.written)

    def test_read_som_thoat_ngay_khi_co_ket_luan(self):
        """2026-12-20: `read_som` giu TRAN cu nhung thoat ngay khi da thay $BOOT / dau ROM.

        Dong ho gia buoc 0,02 s nen MOI LAT 0,05 s hut dung 2 chunk; $BOOT nam o chunk thu 2 ->
        lat dau tien da du ket luan. 20 chunk con lai phai KHONG bi hut (neu doc het tran 1,0 s thi
        hang doi se can).
        """
        r, cong = doc_gia([b"", BOOT_OK.encode()] + [b"x"] * 20, seconds=1.0, ping_at=None,
                          buoc=0.02)
        text = r.read_som()
        self.assertEqual(esp_boot.classify_boot(text), esp_boot.VUA_BOOT)
        self.assertEqual(len(cong.chunks), 20)      # dung ngay sau $BOOT, khong hut tiep

    def test_read_som_DOWNLOAD_cung_la_ket_luan(self):
        r, _ = doc_gia([b"rst:0x10 (RTCWDT_RTC_RESET),boot:0x3 (DOWNLOAD_BOOT)\r\n"],
                       seconds=1.0, ping_at=None, buoc=0.001)
        self.assertEqual(esp_boot.classify_boot(r.read_som()), esp_boot.DOWNLOAD)

    def test_read_som_im_lang_van_doc_het_tran(self):
        """Ket luan MO HO khong duoc thoat som: im lang chi dung khi da het tran."""
        r, cong = doc_gia([b""] * 50, seconds=1.0, ping_at=None, buoc=0.001)
        self.assertEqual(esp_boot.classify_boot(r.read_som()), esp_boot.IM_LANG)
        self.assertLess(len(cong.chunks), 50)       # da that su doc nhieu lat

    def test_read_som_van_gui_ping(self):
        """Lat cua read_som ngan hon `ping_at` nen phai TU gui $PING (firmware hwtest im lang)."""
        r, cong = doc_gia([], seconds=1.0, ping_at=0.2, answer_ping=ACK_PING, buoc=0.001)
        text = r.read_som()
        self.assertEqual(r.pings, 1)
        self.assertIn(b"$PING,60000*", cong.written)
        self.assertEqual(esp_boot.classify_boot(text), esp_boot.APP_KHONG_RO)

    def test_cong_bi_tien_trinh_khac_giu(self):
        """2 tien trinh tranh cong: mo loi -> tra ve chuoi rong, KHONG nem loi ra ngoai."""
        nhat_ky = []
        r, _ = doc_gia([], loi_mo=OSError("Device or resource busy"), nhat_ky=nhat_ky)
        self.assertFalse(r.before_reset())
        self.assertEqual(r.read(), "")
        r.close()
        self.assertTrue(any("khong mo duoc" in str(x) for x in nhat_ky))

    def test_ping_dung_dai_seq_cua_agv_link(self):
        self.assertTrue(60000 <= esp_boot.PING_SEQ <= 65535)
        self.assertTrue(esp_boot.ping_frame().startswith(b"$PING,"))
        self.assertTrue(esp_boot.ping_frame().endswith(b"\n"))

    def test_khung_co_t_ms_nho_la_vua_boot(self):
        """Khung mang t_ms con nho = bang chung vua khoi dong (firmware hwtest khong in $BOOT lai)."""
        for khung in ("$LOG,120,t02 st*00", "$PWR,1000,3720,,*00", "$STA,30,IDLE*00"):
            self.assertEqual(esp_boot.classify_boot(khung), esp_boot.FIRMWARE, khung)
        # DOWNLOAD van thang moi thu
        self.assertEqual(esp_boot.classify_boot(BOOT_DOWNLOAD + "$LOG,1,x*00"), esp_boot.DOWNLOAD)

    def test_khung_khong_mang_t_ms_thi_khong_ket_luan_duoc(self):
        """$ACK / $NAK: truong dau la `seq` (60000+), KHONG duoc doc thanh t_ms."""
        for khung in ("$ACK,60000,PING*7A", "$NAK,60000,PING,CS*11"):
            self.assertEqual(esp_boot.classify_boot(khung), esp_boot.APP_KHONG_RO, khung)
        self.assertIsNone(esp_boot.boot_time_of("$ACK,60000,PING*7A"))
        # Viec mo N8: duong NAP van chap nhan ket luan mo ho nay (firmware im lang chi tra $ACK)...
        self.assertNotIn(esp_boot.APP_KHONG_RO, esp_boot.RETRY_KINDS)
        # ... nhung --reset-only (strict) thi khong.
        self.assertIn(esp_boot.APP_KHONG_RO, esp_boot.STRICT_RETRY_KINDS)

