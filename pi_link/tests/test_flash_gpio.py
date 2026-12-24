"""Test ESP32_AGV/tools/flash_gpio.py: chon duong USB/GPIO + trinh tu chan EN/IO0.

Tu 2026-11-16 reset cuoi dung ham chung agvlink/esp_boot.py: IO0 LAI HIGH trong luc nhay EN,
roi doc log khoi dong (ban gia `reader`) - DOWNLOAD / im lang thi nhay EN lai.

Khong mo /dev/gpiomem, khong goi esptool, khong cham systemd: chan va esptool deu la ban gia.
Chay: cd pi_link && python3 -m unittest discover -s tests
"""

import importlib.util
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from agvlink import esp_boot   # noqa: E402

_HERE = os.path.dirname(os.path.abspath(__file__))
_SCRIPT = os.path.normpath(os.path.join(_HERE, "..", "..", "ESP32_AGV", "tools", "flash_gpio.py"))


def _load():
    spec = importlib.util.spec_from_file_location("flash_gpio", _SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class DichVuGia:
    """systemd gia: nho unit nao dang chay; `stop`/`start` qua runner doi trang thai.

    Dung cho hang rao 20/12/2026: flash_gpio phai dung CA BON (agv-loc, agv-map, agv-tag, agv-link) truoc khi nap.
    """

    def __init__(self, dang_chay=("agv-loc", "agv-map", "agv-tag", "agv-link"), stop_rc=0):
        self.chay = set(dang_chay)
        self.calls = []
        self.stop_rc = stop_rc

    def runner(self, cmd):
        self.calls.append(list(cmd))
        if list(cmd[:2]) == ["sudo", "systemctl"]:
            act, ten = cmd[2], cmd[3]
            if act == "stop":
                if self.stop_rc:
                    return self.stop_rc
                self.chay.discard(ten)
            elif act == "start":
                self.chay.add(ten)
        return 0

    def is_active(self, ten="agv-link"):
        return ten in self.chay

    def thao_tac(self, act):
        return [c[3] for c in self.calls if list(c[:3]) == ["sudo", "systemctl", act]]


class FakePins:
    """Ghi lai moi thao tac chan theo thu tu (ten thao tac, khong cham phan cung)."""

    def __init__(self):
        self.ops = []

    def uart_gpio(self):
        self.ops.append("uart_alt0")

    def boot_low(self):
        self.ops.append("io0_low")

    def boot_high(self):
        self.ops.append("io0_high")

    def boot_release(self):
        self.ops.append("io0_release")

    def en_low(self):
        self.ops.append("en_low")

    def en_release(self):
        self.ops.append("en_release")

    def en_high(self):
        self.ops.append("en_high")

    def idle_en_high(self):
        self.ops.append("idle_en_high")

    def release_all(self):
        self.ops.append("release_all")

    def describe(self):
        return "FakePins"


class TestChonDuong(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = _load()

    def test_co_usb_thi_di_usb(self):
        self.assertEqual(self.m.choose_path(["/dev/serial/by-id/usb-CP2102-x"]),
                         ("usb", "/dev/serial/by-id/usb-CP2102-x"))

    def test_khong_usb_thi_di_gpio(self):
        self.assertEqual(self.m.choose_path([]), ("gpio", self.m.GPIO_PORT))

    def test_nhieu_usb_la_loi(self):
        path, why = self.m.choose_path(["/dev/a-CP210x", "/dev/b-CP210x"])
        self.assertEqual(path, "loi")
        self.assertIn("2", why)

    def test_buoc_gpio_du_co_usb(self):
        self.assertEqual(self.m.choose_path(["/dev/x-CP210x"], force="gpio"),
                         ("gpio", self.m.GPIO_PORT))

    def test_buoc_usb_ma_khong_co_cong_la_loi(self):
        self.assertEqual(self.m.choose_path([], force="usb")[0], "loi")

    def test_build_dir_tu_ten_env(self):
        self.assertTrue(self.m.build_dir_of("new_t01_i2c").endswith("/.pio/build/new_t01_i2c"))

    def test_build_dir_tu_duong_dan(self):
        self.assertEqual(self.m.build_dir_of("/tmp/x/new_t01_i2c"), "/tmp/x/new_t01_i2c")


BOOT_OK = "ets Jun  8 2016 00:22:57\nrst:0x1 (POWERON_RESET),boot:0x13 (SPI_FAST_FLASH_BOOT)\n$BOOT,120,v1,new,7,1,MAP*3A\n"
BOOT_DOWNLOAD = "rst:0x10 (RTCWDT_RTC_RESET),boot:0x3 (DOWNLOAD_BOOT(UART0/UART1/SDIO_FEI_REO_V2))\n"


def reader_ok():
    return BOOT_OK


# Loi 1 cua ban 1.1.0 (2026-11-28): `--reset-only` bao DAT nhung ESP KHONG reset. Log THAT luc do:
# khung cua phien DANG CHAY (t_ms 297675 -> 311455, tang tiep), KHONG co $BOOT.
APP_DANG_CHAY = ("$ODO,297675,115,125,0,0,0*00\n"
                 "$LOG,311455,nf: T_cho 2000 ms*00\n")


def reader_app_cu():
    return APP_DANG_CHAY


class TestTrinhTuChan(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = _load()

    def _seq(self, pins, rc=0, reader=reader_ok, en_idle_high=False):
        # en_idle_high = False: co `en_hold_high` TAT -> trinh tu nhu truoc 2026-11-19
        return self.m.gpio_sequence(pins, lambda: rc, sleeper=lambda s: None, reader=reader,
                                    en_idle_high=en_idle_high)

    def test_trinh_tu_day_du(self):
        pins = FakePins()
        rc = self._seq(pins)
        self.assertEqual(rc, 0)
        self.assertEqual(pins.ops, ["uart_alt0", "io0_low", "en_low", "en_release",
                                    # reset cuoi: IO0 lai HIGH roi moi nhay EN (su co 2026-11-16)
                                    # reset cuoi 2026-11-18: IO0 chi NHA len pull-up (R53 = 0 om)
                                    # 2026-12-20: them io0_cao_gate() - nha IO0 + DOC LAI muc THAT
                                    # ngay truoc moi lan nhay EN (su co nap 20/12: ket o bootloader)
                                    "io0_release",
                                    "uart_alt0", "io0_release", "en_low", "en_release",
                                    "io0_release"])

    def test_io0_xuong_truoc_khi_nha_en(self):
        pins = FakePins()
        self._seq(pins)
        self.assertLess(pins.ops.index("io0_low"), pins.ops.index("en_release"))

    def test_reset_cuoi_nha_io0_truoc_khi_en_low(self):
        """IO0 phai o muc HIGH (nha + pull-up) TRUOC khi EN xuong LOW, va nha lai SAU khi tha EN."""
        pins = FakePins()
        self._seq(pins)
        self.assertNotIn("io0_high", pins.ops)          # khong con lai OUTPUT HIGH (2026-11-18)
        i_rel = pins.ops.index("io0_release")            # lan nha dau = cua reset cuoi
        i_en_low = pins.ops.index("en_low", i_rel)
        i_en_rel = pins.ops.index("en_release", i_en_low)
        self.assertLess(i_rel, i_en_low)
        self.assertLess(i_en_rel, len(pins.ops) - 1)
        self.assertEqual(pins.ops[-1], "io0_release")

    def test_reset_cuoi_nhay_lai_khi_download(self):
        pins = FakePins()
        rc = self._seq(pins, reader=lambda: BOOT_DOWNLOAD)
        self.assertEqual(rc, 3, "nap dat nhung ESP ket DOWNLOAD -> phai bao that bai")
        # 1 lan nhay EN de vao download + (1 + BOOT_RETRY_MAX) lan nhay cua reset cuoi
        self.assertEqual(pins.ops.count("en_release"), 1 + 1 + self.m.BOOT_RETRY_MAX)

    def test_reset_cuoi_nhay_lai_khi_im_lang_roi_dat(self):
        pins = FakePins()
        texts = ["", BOOT_OK]
        rc = self._seq(pins, reader=lambda: texts.pop(0))
        self.assertEqual(rc, 0)
        self.assertEqual(pins.ops.count("en_release"), 1 + 2)

    def test_nap_xong_moi_nha_io0(self):
        """esptool phai chay khi IO0 con LOW (dang o download mode)."""
        pins = FakePins()
        seen = {}

        def flash():
            seen["ops"] = list(pins.ops)
            return 0

        self.m.gpio_sequence(pins, flash, sleeper=lambda s: None, reader=reader_ok,
                             en_idle_high=False)
        self.assertNotIn("io0_release", seen["ops"])
        self.assertIn("en_release", seen["ops"])

    def test_xung_vao_download_mac_dinh_100_ms(self):
        """2026-12-20 (nguoi dung yeu cau): duong NAP bat dau tu 100 ms, va VAN leo neu truot.

        Bang chung: `ESP32_AGV/tools/gpio_soak.py` 20/12 - 168/168 luot nhay EN an, rieng 100 ms
        10/10 (data/2026-12-20/gpio_soak/README.md). Truoc do bat dau tu 2000 ms vi so do 28/11
        cho cung xung 100 ms hai ket qua trai nguoc.
        """
        pins, ngu = FakePins(), []
        self.m.gpio_sequence(pins, lambda: 0, sleeper=ngu.append, reader=reader_ok,
                             en_idle_high=False, probe=lambda: 0)
        self.assertAlmostEqual(ngu[0], 0.1)
        self.assertIn(5.0, esp_boot.EN_PULSE_NAP_STEPS_S)       # bac dai van con de leo len

    def test_duong_nap_hai_thang_RIENG(self):
        """Yeu cau 1: moi duong mot thang rieng; truyen thang nao thi dung dung thang do."""
        pins, ngu = FakePins(), []
        self.m.gpio_sequence(pins, lambda: 0, sleeper=ngu.append, reader=reader_ok,
                             en_idle_high=False, probe=lambda: 0,
                             nap_steps_s=(2.0,), reset_steps_s=(3.0,))
        self.assertEqual([round(x, 3) for x in ngu],
                         [2.0, round(self.m.SETTLE_S, 3), 3.0, round(self.m.BOOT_HOLD_S, 3)])

    def test_en_pulse_ep_ca_buoc_vao_download(self):
        """`--en-pulse` (but danh cu) ep CA HAI duong, khong chi reset cuoi."""
        pins, ngu = FakePins(), []
        self.m.gpio_sequence(pins, lambda: 0, sleeper=ngu.append, reader=reader_ok,
                             en_idle_high=False, pulse_s=1.5, probe=lambda: 0)
        self.assertAlmostEqual(ngu[0], 1.5)
        self.assertAlmostEqual(ngu[2], 1.5)

    # ---------------------------------------------------------------- yeu cau 2: XAC NHAN DOWNLOAD
    def test_chi_ghi_flash_SAU_khi_xac_nhan_vao_download(self):
        """write_flash chi duoc chay khi lenh doc nhe da tra rc = 0. Day la bai quan trong nhat."""
        thutu = []
        pins = FakePins()
        rc = self.m.gpio_sequence(pins, lambda: (thutu.append("write_flash"), 0)[1],
                                  sleeper=lambda s: None, reader=reader_ok, en_idle_high=False,
                                  probe=lambda: (thutu.append("probe"), 0)[1])
        self.assertEqual(rc, 0)
        self.assertEqual(thutu, ["probe", "write_flash"])     # probe TRUOC, va chi 1 lan

    def test_chua_vao_download_thi_KHONG_ghi_flash(self):
        """Het thang ma probe van loi -> rc = 5 va `flash()` KHONG duoc goi lan nao."""
        goi = []
        pins = FakePins()
        rc = self.m.gpio_sequence(pins, lambda: (goi.append(1), 0)[1], sleeper=lambda s: None,
                                  reader=reader_ok, en_idle_high=False, probe=lambda: 1)
        self.assertEqual(rc, 5)
        self.assertEqual(goi, [])                             # KHONG ghi flash mu

    def test_probe_loi_thi_nhay_EN_bac_dai_hon(self):
        """Yeu cau 2: chua vao duoc thi len bac tiep, dung thang cua duong NAP."""
        ngu, pins = [], FakePins()
        rc = self.m.gpio_sequence(pins, lambda: 0, sleeper=ngu.append, reader=reader_ok,
                                  en_idle_high=False, probe=lambda: 1)
        self.assertEqual(rc, 5)
        # moi bac: [xung, SETTLE_S] -> cac phan tu chan la xung. Phan tu cuoi (SETTLE_S) la cua buoc
        # EN TAY: het thang tu dong thi luon chuyen sang cho nguoi dung bam nut (20/12/2026).
        n = len(esp_boot.EN_PULSE_NAP_STEPS_S)
        self.assertEqual(ngu[0:2 * n:2], list(esp_boot.EN_PULSE_NAP_STEPS_S))
        self.assertEqual(ngu[2 * n:], [self.m.SETTLE_S])

    def test_probe_dat_o_bac_hai_thi_dung_lai_ngay(self):
        """Bac 2 an -> khong thu bac 3 nua, va `flash()` duoc goi dung 1 lan."""
        lan = {"n": 0}

        def probe():
            lan["n"] += 1
            return 0 if lan["n"] >= 2 else 1

        ngu, goi, pins = [], [], FakePins()
        rc = self.m.gpio_sequence(pins, lambda: (goi.append(1), 0)[1], sleeper=ngu.append,
                                  reader=reader_ok, en_idle_high=False, probe=probe)
        self.assertEqual(rc, 0)
        self.assertEqual(lan["n"], 2)
        self.assertEqual(goi, [1])
        self.assertEqual(ngu[0::2][:2], [esp_boot.EN_PULSE_NAP_STEPS_S[0],
                                         esp_boot.EN_PULSE_NAP_STEPS_S[1]])

    def test_IO0_giu_LOW_suot_buoc_probe(self):
        """IO0 phai LOW o MOI bac: nha len HIGH thi ESP boot app, probe se khong bao gio dat."""
        pins = FakePins()
        self.m.gpio_sequence(pins, lambda: 0, sleeper=lambda s: None, reader=reader_ok,
                             en_idle_high=False, probe=lambda: 1)
        # 3 bac -> 3 lan boot_low, cong 1 lan nua cua buoc EN TAY (cung phai giu IO0 LOW)
        self.assertEqual(pins.ops.count("io0_low"), len(esp_boot.EN_PULSE_NAP_STEPS_S) + 1)
        # va KHONG nha IO0 len giua cac bac (nha = ESP boot app -> probe khong bao gio dat)
        self.assertNotIn("io0_release", pins.ops)

    # ---------------------------------------------------------------- yeu cau 4: nho bac da an
    def test_bac_an_duoc_ghi_lai(self):
        """Bac nao an (ca hai duong) phai duoc goi `remember` dung mot lan voi dung so ms."""
        nho = []
        pins = FakePins()
        rc = self.m.gpio_sequence(pins, lambda: 0, sleeper=lambda s: None, reader=reader_ok,
                                  en_idle_high=False, probe=lambda: 0,
                                  nap_steps_s=(3.0,), reset_steps_s=(5.0,),
                                  remember=lambda kind, ms: nho.append((kind, ms)))
        self.assertEqual(rc, 0)
        self.assertEqual(nho, [(esp_boot.NAP, 3000.0), (esp_boot.RESET, 5000.0)])

    def test_bac_KHONG_an_thi_khong_ghi_gi(self):
        """Khong vao duoc DOWNLOAD -> khong duoc nho bac nao (lan sau khong duoc bat dau tu bac sai)."""
        nho = []
        pins = FakePins()
        rc = self.m.gpio_sequence(pins, lambda: 0, sleeper=lambda s: None, reader=reader_ok,
                                  en_idle_high=False, probe=lambda: 1,
                                  remember=lambda kind, ms: nho.append((kind, ms)))
        self.assertEqual(rc, 5)
        self.assertEqual(nho, [])

    def test_mac_dinh_KHONG_ghi_file_that(self):
        """An toan cho test: `remember` mac dinh la None -> khong bao gio ghi vao ~/agv_link."""
        import inspect
        for ten in ("run_gpio", "gpio_sequence", "final_reset"):
            sig = inspect.signature(getattr(self.m, ten))
            self.assertIsNone(sig.parameters["remember"].default, ten)

    def test_steps_of_khong_con_bi_file_trang_thai_cat_thang(self):
        """2026-12-20: file trang thai khong con cat thang - `steps_of` luon tra thang day du.

        Co CLI (`--en-pulse-nap`) VAN uu tien tuyet doi.
        """
        import json
        import tempfile

        class A:
            en_pulse_nap = None
            en_pulse_reset = None
            en_pulse = None

        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, esp_boot.PULSE_STATE_NAME)
            self.assertEqual(self.m.steps_of(A(), esp_boot.NAP, f),
                             esp_boot.EN_PULSE_NAP_STEPS_S)          # thieu file -> thang day du
            with open(f, "w") as fh:
                json.dump({esp_boot.NAP: 3000}, fh)
            self.assertEqual(self.m.steps_of(A(), esp_boot.NAP, f),
                             esp_boot.EN_PULSE_NAP_STEPS_S)          # nho 3000 KHONG cat bac 100 ms
            self.assertEqual(self.m.steps_of(A(), esp_boot.RESET, f),
                             esp_boot.EN_PULSE_RESET_STEPS_S)

            class B(A):
                en_pulse_nap = 2000.0
            self.assertEqual(self.m.steps_of(B(), esp_boot.NAP, f), (2.0,))   # co CLI uu tien

    def test_forced_ms_uu_tien_co_rieng_hon_en_pulse(self):
        class A:
            en_pulse_nap = 8000.0
            en_pulse_reset = None
            en_pulse = 2000.0
        self.assertEqual(self.m.forced_ms(A(), esp_boot.NAP), 8000.0)
        self.assertEqual(self.m.forced_ms(A(), esp_boot.RESET), 2000.0)   # lui ve --en-pulse

    def test_lenh_probe_la_lenh_DOC_khong_ghi(self):
        """Lenh xac nhan phai la doc nhe (read_mac), --before no_reset, va KHONG co write_flash."""
        cmd = self.m.esptool_probe_cmd("/py", "/esptool.py", "/dev/ttyAMA1")
        self.assertIn("read_mac", cmd)
        self.assertNotIn("write_flash", cmd)
        self.assertNotIn("erase_flash", cmd)
        self.assertEqual(cmd[cmd.index("--before") + 1], "no_reset")
        self.assertEqual(cmd[cmd.index("--after") + 1], "no_reset")

    def test_esptool_loi_van_tra_rc(self):
        pins = FakePins()
        self.assertEqual(self._seq(pins, rc=2), 2)

    def test_en_hold_high_thi_en_ve_output_high_khong_ve_input(self):
        """Co BAT (2026-11-19, chan GPIO23 ro): thu tu Y NGUYEN, chi en_release -> en_high."""
        pins = FakePins()
        self.assertEqual(self._seq(pins, en_idle_high=True), 0)
        self.assertEqual(pins.ops, ["uart_alt0", "io0_low", "en_low", "en_high",
                                    "io0_release",      # io0_cao_gate (2026-12-20)
                                    "uart_alt0", "io0_release", "en_low", "en_high",
                                    "io0_release"])
        self.assertNotIn("en_release", pins.ops)
        # van phai keo LOW du lau truoc khi len HIGH, va IO0 xuong truoc khi EN len
        self.assertLess(pins.ops.index("en_low"), pins.ops.index("en_high"))
        self.assertLess(pins.ops.index("io0_low"), pins.ops.index("en_high"))

    def test_co_tat_thi_thu_tu_y_nhu_cu(self):
        bat, tat = FakePins(), FakePins()
        self._seq(bat, en_idle_high=True)
        self._seq(tat, en_idle_high=False)
        self.assertEqual([o.replace("en_high", "en_release") for o in bat.ops], tat.ops)


class PinsCoMuc(FakePins):
    """FakePins + doc duoc muc chan IO0 (nhu EspPins.boot_level) - de thu io0_cao_gate()."""

    def __init__(self, muc=1):
        FakePins.__init__(self)
        self.muc = muc

    def boot_level(self, want=1):
        self.ops.append("io0_doc_muc")
        return self.muc, 1, 0.001


class TestIo0CaoTruocKhiNhaEN(unittest.TestCase):
    """Su co nap 20/12: ghi flash rc=0 nhung ESP ket o bootloader, phai bam EN tay.

    Trinh tu chan VAN la IO0 len CAO truoc khi nha EN (esp_boot.reset_steps), nay co THEM phep
    DOC LAI muc that o chan IO0 ngay truoc moi lan nhay EN.
    """

    @classmethod
    def setUpClass(cls):
        cls.m = _load()

    def test_tha_io0_roi_doc_lai_muc(self):
        pins = PinsCoMuc(muc=1)
        ok, mo_ta = self.m.io0_cao_gate(pins, logf=lambda s: None, errf=lambda s: None)
        self.assertTrue(ok)
        self.assertEqual(pins.ops, ["io0_release", "io0_doc_muc"])   # nha TRUOC roi moi doc
        self.assertIn("IO0 = 1", mo_ta)

    def test_io0_van_LOW_thi_bao_canh_bao(self):
        pins = PinsCoMuc(muc=0)
        canh = []
        ok, _ = self.m.io0_cao_gate(pins, logf=lambda s: None, errf=canh.append)
        self.assertFalse(ok)
        self.assertTrue(any("DOWNLOAD" in x for x in canh), canh)

    def test_ban_gia_khong_doc_duoc_muc_thi_van_chay(self):
        pins = FakePins()
        ok, _ = self.m.io0_cao_gate(pins, logf=lambda s: None, errf=lambda s: None)
        self.assertTrue(ok)
        self.assertEqual(pins.ops, ["io0_release"])

    def test_doc_muc_truoc_MOI_lan_nhay_EN(self):
        """Nhay EN nhieu lan -> moi lan deu phai nha + doc lai IO0 truoc do."""
        pins = PinsCoMuc(muc=1)
        self.m.final_reset(pins, sleeper=lambda s: None, reader=reader_app_cu, strict=True)
        so_en = pins.ops.count("en_low")
        self.assertEqual(so_en, self.m.BOOT_RETRY_MAX + 1)
        self.assertEqual(pins.ops.count("io0_doc_muc"), so_en)
        for i, op in enumerate(pins.ops):
            if op == "en_low":      # phep doc gan nhat truoc moi lan keo EN LOW phai la io0_doc_muc
                self.assertIn("io0_doc_muc", pins.ops[:i])

    def test_io0_thap_duoc_ghi_vao_tong_ket(self):
        pins = PinsCoMuc(muc=0)
        nfo = {}
        self.m.final_reset(pins, sleeper=lambda s: None, reader=lambda: "", strict=True, info=nfo)
        self.assertIn("IO0 = 0", nfo.get("io0_truoc_en", ""))
        self.assertTrue(any("IO0 truoc khi nha EN" in x for x in self.m.summary_lines(nfo)))

    def test_goi_y_xung_DAI_HON_bac_da_thu(self):
        """Truoc 20/12 cau goi y viet cung 3000 ms du vua that bai o 5000 ms."""
        tries = [(1, esp_boot.IM_LANG, "", 5.0)]
        self.assertEqual(self.m.goi_y_xung_dai_hon(tries),
                         "Agvflash --reset-only --en-pulse-reset 7000")
        self.assertEqual(self.m.goi_y_xung_dai_hon([(1, esp_boot.IM_LANG, "", 11.0)]),
                         "Agvflash --reset-only --en-pulse-reset 12000")   # tran 12 s


class TestLuiBaud(unittest.TestCase):
    """run_gpio: 460800 loi -> tu lui 115200; moi nhanh deu nha chan + start lai dich vu."""

    @classmethod
    def setUpClass(cls):
        cls.m = _load()

    def _run(self, rcs, reset_only=False, en_idle_high=False, dv=None):
        m = self.m
        pins = FakePins()
        dv = dv if dv is not None else DichVuGia()
        tried = []

        bauds = [(lambda r=r: (tried.append(r), r)[1]) for r in rcs]
        rc = m.run_gpio(bauds, runner=dv.runner, pins_factory=lambda: pins, sleeper=lambda s: None,
                        wait=lambda: (True, {"active": "gpio", "mode": "PROTO"}),
                        reset_only=reset_only, is_active=dv.is_active, reader=reader_ok,
                        en_idle_high=en_idle_high)
        return rc, pins, dv.calls, tried

    def test_en_hold_high_thi_giu_gpio23_high_khi_xong(self):
        """Het phien nap: GIU GPIO23 OUTPUT HIGH (agv-link tiep quan), khong tra ve INPUT."""
        rc, pins, _, _ = self._run([0], en_idle_high=True)
        self.assertEqual(rc, 0)
        self.assertIn("idle_en_high", pins.ops)
        self.assertNotIn("release_all", pins.ops)
        self.assertEqual(pins.ops[-1], "idle_en_high")

    def test_ctrl_c_voi_en_hold_high_van_giu_23_high(self):
        m = self.m
        pins = FakePins()

        def boom():
            raise KeyboardInterrupt

        with self.assertRaises(KeyboardInterrupt):
            dv = DichVuGia()
            m.run_gpio([boom], runner=dv.runner, pins_factory=lambda: pins,
                       sleeper=lambda s: None, wait=lambda: (True, {}),
                       is_active=dv.is_active, reader=reader_ok, en_idle_high=True)
        self.assertIn("idle_en_high", pins.ops)

    def test_lan_dau_dat_thi_khong_lui(self):
        rc, pins, calls, tried = self._run([0, 0])
        self.assertEqual((rc, tried), (0, [0]))
        self.assertIn("release_all", pins.ops)

    def test_loi_thi_lui_baud_thap(self):
        rc, pins, calls, tried = self._run([1, 0])
        self.assertEqual((rc, tried), (0, [1, 0]))

    def test_ca_hai_loi(self):
        rc, _, _, tried = self._run([1, 2])
        self.assertEqual((rc, tried), (2, [1, 2]))

    def test_luon_stop_roi_start_du_bon_dich_vu(self):
        """Hang rao 20/12/2026: dung web TRUOC, agv-link SAU; bat lai nguoc thu tu."""
        dv = DichVuGia()
        self._run([0], dv=dv)
        self.assertEqual(dv.thao_tac("stop"), ["agv-loc", "agv-map", "agv-tag", "agv-link"])
        self.assertEqual(dv.thao_tac("start"), ["agv-link", "agv-tag", "agv-map", "agv-loc"])

    def test_dich_vu_von_da_tat_thi_KHONG_tu_bat_len(self):
        """`agv-loc` = localize.py --send: tu bat len la xe bat dau nhan POSE -> chi bat lai cai minh da dung."""
        dv = DichVuGia(dang_chay=("agv-map", "agv-link"))
        self._run([0], dv=dv)
        self.assertEqual(dv.thao_tac("stop"), ["agv-map", "agv-link"])
        self.assertEqual(dv.thao_tac("start"), ["agv-link", "agv-map"])

    def test_con_mot_dich_vu_chay_thi_TU_CHOI_nap(self):
        """stop khong an (Restart=always keo day) -> rc=1 va KHONG goi esptool."""
        dv = DichVuGia(stop_rc=1)
        rc, pins, _, tried = self._run([0], dv=dv)
        self.assertEqual((rc, tried), (1, []))
        self.assertEqual(pins.ops, [])
        self.assertEqual(dv.thao_tac("start"), ["agv-loc"])        # da goi stop thi van co gang bat lai

    def test_ctrl_c_van_nha_chan_va_start_lai(self):
        m = self.m
        pins = FakePins()
        dv = DichVuGia()

        def boom():
            raise KeyboardInterrupt

        with self.assertRaises(KeyboardInterrupt):
            m.run_gpio([boom], runner=dv.runner,
                       pins_factory=lambda: pins, sleeper=lambda s: None,
                       wait=lambda: (True, {}), is_active=dv.is_active, reader=reader_ok,
                       en_idle_high=False)
        self.assertIn("release_all", pins.ops)
        self.assertIn(["sudo", "systemctl", "start", "agv-link"], dv.calls)

    def test_reset_only_chi_nhay_en(self):
        rc, pins, _, tried = self._run([], reset_only=True)
        self.assertEqual((rc, tried), (0, []))
        self.assertEqual(pins.ops, ["io0_release",      # io0_cao_gate (2026-12-20)
                                    "uart_alt0", "io0_release", "en_low", "en_release",
                                    "io0_release", "release_all"])

    # ---------- loi 1 ban 1.1.0 ----------
    def test_reset_only_app_cu_van_chay_la_KHONG_DAT(self):
        """Truoc ban 1.1.0: mot khung `$ODO` cua phien dang chay -> bao DAT. Nay phai rc = 4."""
        m = self.m
        pins = FakePins()
        rc = m.run_gpio([], runner=lambda c: 0, pins_factory=lambda: pins, sleeper=lambda s: None,
                        wait=lambda: (True, {"active": "gpio", "mode": "PROTO"}),
                        reset_only=True, is_active=lambda ten="": False, reader=reader_app_cu,
                        en_idle_high=False)
        self.assertEqual(rc, 4)
        # da nhay EN du so lan cho phep roi moi ket luan
        self.assertEqual(pins.ops.count("en_low"), self.m.BOOT_RETRY_MAX + 1)

    def test_reset_only_PROTO_khong_cuu_duoc_ket_luan(self):
        """agv-link len PROTO chi chung to ESP dang chay - khong phai bang chung da reset."""
        m = self.m
        ghi = []
        goc = m.log
        m.log = ghi.append
        try:
            rc = m.run_gpio([], runner=lambda c: 0, pins_factory=lambda: FakePins(),
                            sleeper=lambda s: None,
                            wait=lambda: (True, {"active": "gpio", "mode": "PROTO"}),
                            reset_only=True, is_active=lambda ten="": False, reader=reader_app_cu,
                            en_idle_high=False)
        finally:
            m.log = goc
        self.assertEqual(rc, 4)
        self.assertFalse(any(x.endswith("- DAT") for x in ghi), ghi)
        self.assertTrue(any("KHONG DAT" in x for x in ghi), ghi)

    def test_reset_only_chi_ACK_la_KHONG_DAT(self):
        """strict: `$ACK` (khong mang t_ms) khong du de ket luan da reset."""
        m = self.m
        rc = m.run_gpio([], runner=lambda c: 0, pins_factory=lambda: FakePins(),
                        sleeper=lambda s: None,
                        wait=lambda: (True, {"active": "gpio", "mode": "PROTO"}),
                        reset_only=True, is_active=lambda ten="": False,
                        reader=lambda: "$ACK,60000,PING*7A\n", en_idle_high=False)
        self.assertEqual(rc, 4)

    def test_en_pulse_ep_do_dai(self):
        """`pulse_s` (but danh cu) -> moi lan nhay deu bang nhau, khong leo thang."""
        m = self.m
        ngu = []
        pins = FakePins()
        rc = m.run_gpio([], runner=lambda c: 0, pins_factory=lambda: pins, sleeper=ngu.append,
                        wait=lambda: (True, {"active": "gpio", "mode": "PROTO"}),
                        reset_only=True, is_active=lambda ten="": False, reader=reader_app_cu,
                        en_idle_high=False, pulse_s=3.0)
        self.assertEqual(rc, 4)
        self.assertEqual([x for x in ngu if x == 3.0], [3.0] * (self.m.BOOT_RETRY_MAX + 1))

    def test_reset_only_mac_dinh_leo_thang_xung(self):
        """Khong ep gi -> thang RESET 2000 / 3000 / 5000 ms (chan EN o trang thai bien, 28/11)."""
        m = self.m
        ngu = []
        m.run_gpio([], runner=lambda c: 0, pins_factory=lambda: FakePins(), sleeper=ngu.append,
                   wait=lambda: (True, {"active": "gpio", "mode": "PROTO"}),
                   reset_only=True, is_active=lambda ten="": False, reader=reader_app_cu,
                   en_idle_high=False)
        self.assertEqual(ngu[0::2], list(esp_boot.EN_PULSE_RESET_STEPS_S))

    def test_reset_only_dung_thang_da_cho(self):
        """`--en-pulse-reset 2500` -> MOT bac 2,5 s (steps_s di qua run_gpio)."""
        ngu = []
        self.m.run_gpio([], runner=lambda c: 0, pins_factory=lambda: FakePins(), sleeper=ngu.append,
                        wait=lambda: (True, {"active": "gpio", "mode": "PROTO"}),
                        reset_only=True, is_active=lambda ten="": False, reader=reader_app_cu,
                        en_idle_high=False, reset_steps_s=(2.5,))
        self.assertEqual(ngu[0::2], [2.5])

    def test_en_pulse_doi_ms_sang_giay(self):
        ap = self.m.main.__globals__["en_pulse_s"]

        class A:
            en_pulse = 2500.0
        self.assertAlmostEqual(ap(A()), 2.5)

        class B:
            en_pulse = None
        self.assertIsNone(ap(B()))

    def test_duong_NAP_van_chap_nhan_ACK(self):
        """Viec mo N8 KHONG bi ban 1.1.0 lam hong: duong nap khong strict."""
        m = self.m
        rc = m.run_gpio([lambda: 0], runner=lambda c: 0, pins_factory=lambda: FakePins(),
                        sleeper=lambda s: None,
                        wait=lambda: (True, {"active": "gpio", "mode": "PROTO"}),
                        is_active=lambda ten="": False, reader=lambda: "$ACK,60000,PING*7A\n",
                        en_idle_high=False)
        self.assertEqual(rc, 0)

    def test_dich_vu_khong_dung_duoc_thi_khong_nap(self):
        m = self.m
        pins = FakePins()
        tried = []
        rc = m.run_gpio([lambda: tried.append(1) or 0], runner=lambda c: 0,
                        pins_factory=lambda: pins, sleeper=lambda s: None,
                        wait=lambda: (True, {}), is_active=lambda ten="": True, reader=reader_ok,
                        en_idle_high=False)
        self.assertEqual((rc, tried, pins.ops), (1, [], []))

    def test_im_lang_nhung_len_proto_thi_van_DAT(self):
        """Viec mo N8 (2026-11-18): firmware hwtest im lang -> khong co log khoi dong, nhung
        agv-link len PROTO = ESP dang chay firmware moi -> DAT (rc = 0) kem canh bao, KHONG rc=3."""
        m = self.m
        pins = FakePins()
        ghi = []
        goc = m.log
        m.log = ghi.append
        try:
            rc = m.run_gpio([lambda: 0], runner=lambda c: 0, pins_factory=lambda: pins,
                            sleeper=lambda s: None, wait=lambda: (True, {"active": "gpio"}),
                            is_active=lambda ten="": False, reader=lambda: "")
        finally:
            m.log = goc
        self.assertEqual(rc, 0)
        self.assertTrue(any("CANH BAO" in x for x in ghi), ghi)

    def test_im_lang_va_khong_len_proto_thi_that_bai(self):
        m = self.m
        rc = m.run_gpio([lambda: 0], runner=lambda c: 0, pins_factory=lambda: FakePins(),
                        sleeper=lambda s: None, wait=lambda: (False, {"mode": "RAW"}),
                        is_active=lambda ten="": False, reader=lambda: "")
        self.assertNotEqual(rc, 0)

    def test_khong_len_proto_thi_bao_loi(self):
        m = self.m
        pins = FakePins()
        rc = m.run_gpio([lambda: 0], runner=lambda c: 0, pins_factory=lambda: pins,
                        sleeper=lambda s: None, wait=lambda: (False, {"mode": "RAW"}),
                        is_active=lambda ten="": False, reader=reader_ok)
        self.assertNotEqual(rc, 0)


class TestLenhEsptool(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = _load()

    def test_khong_reset_truoc_va_sau(self):
        cmd = self.m.esptool_cmd("/py", "/esptool.py", "/dev/ttyAMA9", 115200, ["0x10000", "/fw.bin"])
        self.assertEqual(cmd[cmd.index("--before") + 1], "no_reset")
        self.assertEqual(cmd[cmd.index("--after") + 1], "no_reset")
        self.assertIn("write_flash", cmd)
        self.assertEqual(cmd[cmd.index("--port") + 1], "/dev/ttyAMA9")

    def test_baud_mac_dinh_do_bang_so_do(self):
        """2026-12-20 (nguoi dung yeu cau): baud mac dinh LA SO DO, khong phai phep tinh.

        Ban 5.20 ha 460800 -> 115200 bang uoc luong suon len qua pull-up 10 kom (tau ~0,5 us so voi
        bit time 2,17 us). `tools/baud_soak.py` ngay 20/12 do that ca hai chieu; ket qua + ly do
        chot: data/2026-12-20/baud_soak/README.md. 115200 PHAI con lai lam buoc lui.
        """
        self.assertEqual(self.m.BAUD_LUI, 115200)
        self.assertEqual(self.m.BAUD_NAP_MAC_DINH, 921600)
        self.assertEqual(list(self.m.BAUDS), [self.m.BAUD_NAP_MAC_DINH, 115200])

    def test_bauds_nap_la_cho_duy_nhat_quyet_dinh_baud(self):
        """Thu tu uu tien: `--baud` > `flash_baud` trong config.ini > mac dinh cua code."""
        self.assertFalse(hasattr(self.m, "BAUDS_FAST"))
        self.assertEqual(list(self.m.bauds_nap()), [self.m.BAUD_NAP_MAC_DINH, 115200])
        self.assertEqual(list(self.m.bauds_nap(921600)), [921600, 115200])
        # chon dung 115200 -> khong lap lai hai lan
        self.assertEqual(list(self.m.bauds_nap(115200)), [115200])

    def test_bauds_nap_doc_flash_baud_cua_config(self):
        class CfgGia:
            flash_baud = 230400
        goc = self.m._CFG
        self.m._CFG = CfgGia()
        try:
            self.assertEqual(list(self.m.bauds_nap()), [230400, 115200])
            self.assertEqual(list(self.m.bauds_nap(921600)), [921600, 115200])   # CLI uu tien hon
        finally:
            self.m._CFG = goc

    def test_dia_chi_nap(self):
        files = self.m.flash_files("/b", "/pio")
        self.assertEqual(files[0::2], ["0x1000", "0x8000", "0xe000", "0x10000"])
        self.assertEqual(files[7], "/b/firmware.bin")


class TestChoProto(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = _load()

    def test_dat_khi_up_proto(self):
        ok, st = self.m.wait_proto(lambda: {"state": "UP", "mode": "PROTO"},
                                   timeout=5, sleep=lambda s: None, now=lambda: 0)
        self.assertTrue(ok)
        self.assertEqual(st["mode"], "PROTO")

    def test_raw_khong_tinh_la_dat(self):
        t = [0.0]

        def now():
            t[0] += 1.0
            return t[0]

        ok, _ = self.m.wait_proto(lambda: {"state": "UP", "mode": "RAW_ALIVE"},
                                  timeout=3, sleep=lambda s: None, now=now)
        self.assertFalse(ok)


    def test_han_cho_proto_la_60_giay(self):
        self.assertEqual(self.m.PROTO_TIMEOUT_S, 60.0)

    def test_len_proto_sau_29_giay_van_dat(self):
        """Thuc te agv-link len PROTO sau ~28-30 s: han cu 25 s bao KHONG DAT gia."""
        t = [0.0]

        def now():
            return t[0]

        def sleep(s):
            t[0] += s

        def st():
            return {"state": "UP", "mode": "PROTO"} if t[0] >= 29 else {"state": "DOWN", "mode": "RAW"}

        ok, _ = self.m.wait_proto(st, sleep=sleep, now=now)
        self.assertTrue(ok)
        self.assertGreaterEqual(t[0], 29)

    def test_run_gpio_in_thoi_gian_da_cho(self):
        m = self.m
        t = [0.0]

        def now():
            return t[0]

        def wait():
            t[0] += 28.5
            return True, {"active": "gpio", "mode": "PROTO"}

        ghi = []
        old = m.log
        m.log = ghi.append
        try:
            rc = m.run_gpio([lambda: 0], runner=lambda c: 0, pins_factory=lambda: FakePins(),
                            sleeper=lambda s: None, wait=wait, is_active=lambda ten="": False,
                            reader=reader_ok, now=now)
        finally:
            m.log = old
        self.assertEqual(rc, 0)
        self.assertTrue(any("da cho 28.5 s" in x and "toi da 60 s" in x for x in ghi), ghi)

    def test_xoa_khoa_nap_truoc_khi_cho_proto(self):
        """agv-link khong mo cong khi con khoa: cho PROTO ma con khoa thi luon bao KHONG DAT gia."""
        import tempfile

        from agvlink import flashlock
        p = os.path.join(tempfile.mkdtemp(prefix="gkhoa_"), "flash.lock")
        self.assertTrue(flashlock.tao(env="new_release", duong="gpio", path=p)[0])
        thay = {}

        def wait():
            thay["con_khoa"] = os.path.exists(p)
            return True, {"active": "gpio", "mode": "PROTO"}

        rc = self.m.run_gpio([lambda: 0], runner=lambda c: 0, pins_factory=lambda: FakePins(),
                             sleeper=lambda s: None, wait=wait, is_active=lambda ten="": False,
                             reader=reader_ok, khoa=p)
        self.assertEqual((rc, thay["con_khoa"]), (0, False))

    def test_run_gpio_loi_in_thoi_gian_da_cho(self):
        m = self.m
        t = [0.0]

        def now():
            return t[0]

        def wait():
            t[0] += 60.0
            return False, {"mode": "RAW"}

        loi = []
        old = m.err
        m.err = loi.append
        try:
            rc = m.run_gpio([lambda: 0], runner=lambda c: 0, pins_factory=lambda: FakePins(),
                            sleeper=lambda s: None, wait=wait, is_active=lambda ten="": False,
                            reader=reader_ok, now=now)
        finally:
            m.err = old
        self.assertNotEqual(rc, 0)
        self.assertTrue(any("60.0 s cho" in x for x in loi), loi)


class TestDryRun(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = _load()

    def test_dry_run_gpio_in_du_cac_buoc(self):
        txt = "\n".join(self.m.dry_run_lines("new_t01_i2c", "/b/new_t01_i2c", "gpio",
                                             self.m.GPIO_PORT_TEXT, [["esptool", "x"]]))
        for mark in ("stop agv-loc agv-map agv-tag agv-link", "doc lai `is-active` ca 4",
                     "GPIO17", "GPIO22", "GPIO8/9", "ALT4",
                     "start <nhung dich vu script nay da dung>", "PROTO", "esptool"):
            self.assertIn(mark, txt)

    def test_dry_run_gpio_khong_nhac_chan_cu(self):
        """BAN 5.20: khong duoc con dong nao noi GPIO14/15/23/24 trong trinh tu."""
        txt = "\n".join(self.m.dry_run_lines("new_t01_i2c", "/b/new_t01_i2c", "gpio",
                                             self.m.GPIO_PORT_TEXT, [["esptool", "x"]]))
        for cu in ("GPIO14", "GPIO15", "GPIO23", "GPIO24", "ALT0"):
            self.assertNotIn(cu, txt)

    def test_dry_run_in_dung_hai_thang(self):
        """--dry-run phai khop viec lam that: ca hai thang 100/500/2000/5000 ms (doi 2026-12-20)."""
        txt = "\n".join(self.m.dry_run_lines("new_t01_i2c", "/b/new_t01_i2c", "gpio",
                                             self.m.GPIO_PORT_TEXT, [["esptool", "x"]]))
        self.assertIn("100/500/2000/5000 ms", txt)
        self.assertIn("THANG RIENG cua duong NAP", txt)
        self.assertIn("THANG RIENG cua duong RESET", txt)

    def test_dry_run_in_buoc_xac_nhan_download(self):
        """--dry-run phai noi RO co buoc kiem tra, va write_flash chi chay sau do."""
        probe = self.m.esptool_probe_cmd("/py", "/esptool.py", "/dev/ttyAMA1")
        txt = "\n".join(self.m.dry_run_lines("new_t01_i2c", "/b/new_t01_i2c", "gpio",
                                             self.m.GPIO_PORT_TEXT, [["esptool", "write_flash"]],
                                             probe_cmd=probe))
        self.assertIn("KIEM TRA da vao DOWNLOAD", txt)
        self.assertIn("read_mac", txt)
        self.assertIn("KHONG ghi flash", txt)
        self.assertLess(txt.index("read_mac"), txt.index("write_flash"))   # dung thu tu

    def test_dry_run_khong_con_cat_thang_theo_bac_da_nho(self):
        """2026-12-20: file trang thai KHONG con cat thang -> --dry-run in DU thang o ca hai duong.

        Truoc do nho 5000 ms la bac dau thanh 5000 ms mai mai (xem esp_boot.pulse_steps_ms).
        """
        import json
        import tempfile

        class A:
            en_pulse_nap = None
            en_pulse_reset = None
            en_pulse = None

        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, esp_boot.PULSE_STATE_NAME)
            with open(f, "w") as fh:
                json.dump({esp_boot.NAP: 5000, esp_boot.RESET: 3000}, fh)
            goc = self.m.steps_of
            self.m.main.__globals__["steps_of"] = (
                    lambda args, kind, sp=None: goc(args, kind, f))
            try:
                txt = "\n".join(self.m.dry_run_lines("new_t01_i2c", "/b", "gpio",
                                                     self.m.GPIO_PORT_TEXT, [["esptool", "x"]],
                                                     args=A()))
            finally:
                self.m.main.__globals__["steps_of"] = goc
        self.assertEqual(txt.count("giu 100/500/2000/5000 ms"), 2)   # ca duong NAP va duong RESET
        self.assertNotIn("bac da nho trong", txt)

    def test_dry_run_theo_co_rieng_tung_duong(self):
        """Hai co moi phai hien dung trong --dry-run (khong duoc in thang mac dinh)."""
        class A:
            en_pulse_nap = 8000.0
            en_pulse_reset = 2500.0
            en_pulse = None
        txt = "\n".join(self.m.dry_run_lines("new_t01_i2c", "/b/new_t01_i2c", "gpio",
                                             self.m.GPIO_PORT_TEXT, [["esptool", "x"]], args=A()))
        self.assertIn("giu 8000 ms (bi ep boi --en-pulse-nap / --en-pulse)", txt)
        self.assertIn("giu 2500 ms (bi ep boi --en-pulse-reset / --en-pulse)", txt)
        self.assertNotIn("2000/3000/5000", txt)

    def test_dry_run_usb_giao_cho_flash_usb(self):
        txt = "\n".join(self.m.dry_run_lines("new_t01_i2c", "/b", "usb", "/dev/x", []))
        self.assertIn("flash_usb.sh", txt)
        self.assertNotIn("GPIO22", txt)


class TestChonDuongQuaMain(unittest.TestCase):
    """main() voi --dry-run: khong duoc goi subprocess nao."""

    @classmethod
    def setUpClass(cls):
        cls.m = _load()

    def test_main_dry_run_gpio(self):
        self.m.usb_ports = lambda *a, **k: []
        self.assertEqual(self.m.main(["-n", "--gpio", "new_t01_i2c"]), 0)

    def test_main_tu_choi_env_xe_cu_tren_gpio(self):
        self.m.usb_ports = lambda *a, **k: []
        self.assertEqual(self.m.main(["-n", "--gpio", "old_t05_speed_bench"]), 2)

    def test_main_thieu_env(self):
        self.m.usb_ports = lambda *a, **k: []
        self.assertEqual(self.m.main(["-n"]), 2)


class TestHoldIo0(unittest.TestCase):
    """--hold-io0: keo GPIO24 LOW N giay de do VOM."""

    @classmethod
    def setUpClass(cls):
        cls.m = _load()

    def _run(self, seconds=5.0, en_idle_high=False):
        m = self.m
        pins = FakePins()
        sleeps = []

        rc = m.hold_io0(seconds, runner=lambda c: 0, pins_factory=lambda: pins,
                        sleeper=sleeps.append, is_active=lambda ten="": False,
                        en_idle_high=en_idle_high)
        return rc, pins, sleeps

    def test_io0_low_roi_release(self):
        _, pins, _ = self._run()
        self.assertIn("io0_low", pins.ops)
        self.assertIn("io0_release", pins.ops)
        self.assertLess(pins.ops.index("io0_low"), pins.ops.index("io0_release"))

    def test_giu_dung_so_giay(self):
        _, _, sleeps = self._run(10.0)
        self.assertIn(10.0, sleeps)

    def test_khong_dong_toi_en(self):
        _, pins, _ = self._run()
        self.assertNotIn("en_low", pins.ops)
        self.assertNotIn("en_release", pins.ops)

    def test_luon_nha_chan(self):
        _, pins, _ = self._run()
        self.assertIn("release_all", pins.ops)

    def test_en_hold_high_thi_giu_23_high_khi_xong(self):
        _, pins, _ = self._run(en_idle_high=True)
        self.assertNotIn("en_low", pins.ops)        # --hold-io0 khong nhay EN
        self.assertEqual(pins.ops[-1], "idle_en_high")

    def test_dry_run_hold_io0(self):
        m = self.m
        self.assertEqual(m.main(["-n", "--hold-io0", "5"]), 0)

    def test_hold_io0_so_am_la_loi(self):
        m = self.m
        self.assertEqual(m.main(["--hold-io0", "-1"]), 2)


# ================================================================ HANG MUC E (2026-11-28)
# So do 22:00 ngay 28/11: bac EN 2000 va 3000 ms deu ra "Invalid head of packet (0x24)" (0x24 = '$'
# = dau khung firmware -> ESP VAN CHAY APP), bac 5000 ms chi DAT NHO NGUOI DUNG NHAN NUT EN TAY;
# duong reset cuoi DAT tu dong o 3000 ms.

OUT_0x24 = ("esptool.py v4.5.1\nSerial port /dev/ttyAMA1\nConnecting...\n"
            "A fatal error occurred: Invalid head of packet (0x24): Possible serial noise or corruption.\n")
OUT_IM_LANG = ("Connecting....\nA fatal error occurred: Failed to connect to ESP32: "
               "No serial data received.\n")
OUT_0xff = "A fatal error occurred: Invalid head of packet (0xff)\n"


class TestE2PhanLoaiByteDau(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = _load()

    def test_rc0_la_dat(self):
        self.assertEqual(self.m.classify_probe(0, ""), self.m.PROBE_DAT)

    def test_0x24_la_APP_DANG_CHAY(self):
        m = self.m
        self.assertEqual(m.classify_probe(2, OUT_0x24), m.PROBE_APP)
        dong = m.probe_lines(m.PROBE_APP, 2, 2000)
        self.assertIn("ESP DANG CHAY APP", dong[0])
        self.assertIn("IO0 LOW", dong[0])
        self.assertIn("0x24", dong[0])

    def test_im_lang_KHAC_0x24(self):
        m = self.m
        self.assertEqual(m.classify_probe(2, OUT_IM_LANG), m.PROBE_IM_LANG)
        self.assertIn("IM LANG", m.probe_lines(m.PROBE_IM_LANG, 2)[0])
        # Hai ket luan phai noi hai viec khac nhau, khong duoc dung chung mot cau
        self.assertNotEqual(m.probe_lines(m.PROBE_IM_LANG, 2)[0], m.probe_lines(m.PROBE_APP, 2)[0])

    def test_byte_khac_la_NHIEU(self):
        m = self.m
        self.assertEqual(m.classify_probe(2, OUT_0xff), m.PROBE_NHIEU)
        self.assertIn("NHIEU", m.probe_lines(m.PROBE_NHIEU, 2)[0])

    def test_loi_la_thi_khong_ro(self):
        self.assertEqual(self.m.classify_probe(2, "khong tim thay file"), self.m.PROBE_KHONG_RO)

    def test_probe_tra_ve_so_tran_hoac_tuple_deu_duoc(self):
        m = self.m
        self.assertEqual(m._probe_result(0), (0, ""))
        self.assertEqual(m._probe_result((2, OUT_0x24)), (2, OUT_0x24))

    def test_enter_download_ghi_lai_ket_luan_tung_bac(self):
        """Dung so do THAT 22:00/28-11: 2000 va 3000 ms deu ra 0x24 -> het thang, khong bac nao an."""
        pins = FakePins()
        ok, tried, pw = self.m.enter_download(pins, lambda: (2, OUT_0x24), sleeper=lambda s: None,
                                              steps_s=(2.0, 3.0), logf=lambda s: None)
        self.assertFalse(ok)
        self.assertIsNone(pw)
        self.assertEqual([k for _, _, _, k in tried], [self.m.PROBE_APP, self.m.PROBE_APP])


class TestE1CongUartBiGiu(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = _load()

    def _scanner_khac(self, port, bo_qua_pid=None):
        from agvlink import uartbusy
        return uartbusy.KetQua(port, [uartbusy.Holder(999, "cat", "cat /dev/ttyAMA1", False)])

    def _scanner_sach(self, port, bo_qua_pid=None):
        from agvlink import uartbusy
        return uartbusy.KetQua(port, [])

    def test_tien_trinh_khac_giu_thi_KHONG_cham_chan_va_rc6(self):
        m = self.m
        pins = FakePins()
        rc = m.run_gpio([lambda: 0], runner=lambda c: 0, pins_factory=lambda: pins,
                        sleeper=lambda s: None, wait=lambda: (True, {"active": "x"}),
                        is_active=lambda ten="": False, reader=reader_ok, en_idle_high=False,
                        probe=lambda: (0, ""), scanner=self._scanner_khac)
        self.assertEqual(rc, 6)
        self.assertEqual(pins.ops, [])              # chua he cham chan nao
        self.assertEqual(m.uart_scan.__name__, "uart_scan")

    def test_bi_giu_GIUA_duong_thi_KHONG_ghi_flash(self):
        """Cong sach luc dau nhung bi chiem truoc read_mac -> dung, khong write_flash."""
        m = self.m
        pins = FakePins()
        lan = []

        def scanner(port, bo_qua_pid=None):
            lan.append(1)
            return self._scanner_sach(port) if len(lan) == 1 else self._scanner_khac(port)

        goi = []
        rc = m.run_gpio([lambda: (goi.append("write_flash"), 0)[1]], runner=lambda c: 0,
                        pins_factory=lambda: pins, sleeper=lambda s: None,
                        wait=lambda: (True, {"active": "x"}), is_active=lambda ten="": False,
                        reader=reader_ok, en_idle_high=False, probe=lambda: (0, ""), scanner=scanner)
        self.assertEqual(rc, 6)
        self.assertEqual(goi, [])                   # KHONG ghi flash
        self.assertIn("release_all", pins.ops)      # van nha chan

    def test_cong_sach_thi_nap_binh_thuong(self):
        m = self.m
        pins = FakePins()
        rc = m.run_gpio([lambda: 0], runner=lambda c: 0, pins_factory=lambda: pins,
                        sleeper=lambda s: None, wait=lambda: (True, {"active": "x"}),
                        is_active=lambda ten="": False, reader=reader_ok, en_idle_high=False,
                        probe=lambda: (0, ""), scanner=self._scanner_sach)
        self.assertEqual(rc, 0)


class TestE3EnTay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = _load()

    def test_en_tay_giu_io0_low_va_KHONG_lai_EN(self):
        m = self.m
        pins = FakePins()
        ok, rc, kind = m.manual_download(pins, lambda: (0, ""), sleeper=lambda s: None,
                                         logf=lambda s: None)
        self.assertTrue(ok)
        self.assertEqual(kind, m.PROBE_DAT)
        self.assertIn("io0_low", pins.ops)
        self.assertNotIn("en_low", pins.ops)        # nguoi dung bam nut, Pi KHONG lai EN
        self.assertIn("en_release", pins.ops)       # EN ve INPUT -> bam nut an toan
        self.assertLess(pins.ops.index("io0_low"), pins.ops.index("en_release"))

    def test_en_tay_that_bai_thi_khong_ghi_flash(self):
        m = self.m
        pins = FakePins()
        goi = []
        rc = m.gpio_sequence(pins, lambda: (goi.append(1), 0)[1], sleeper=lambda s: None,
                             reader=reader_ok, probe=lambda: (2, OUT_0x24), en_manual=True)
        self.assertEqual(rc, 5)
        self.assertEqual(goi, [])

    def test_en_tay_bo_han_thang_tu_dong(self):
        m = self.m
        pins = FakePins()
        ngu = []
        # reset cuoi dung mot bac RIENG (0,111 s) de phan biet voi thang cua buoc vao DOWNLOAD
        m.gpio_sequence(pins, lambda: 0, sleeper=ngu.append, reader=reader_ok,
                        probe=lambda: (0, ""), nap_steps_s=(2.0, 3.0, 5.0),
                        reset_steps_s=(0.111,), en_manual=True)
        self.assertIn(0.111, ngu)                   # chi con xung cua RESET CUOI
        for bac in (2.0, 3.0, 5.0):                 # khong nhay EN bac nao cho buoc vao DOWNLOAD
            self.assertNotIn(bac, ngu)

    def test_bac_an_bang_TAY_ghi_manual_chu_khong_ghi_so_ms(self):
        m = self.m
        pins = FakePins()
        ghi = []
        rc = m.gpio_sequence(pins, lambda: 0, sleeper=lambda s: None, reader=reader_ok,
                             probe=lambda: (0, ""), en_manual=True,
                             remember=lambda k, v: ghi.append((k, v)))
        self.assertEqual(rc, 0)
        self.assertIn((esp_boot.NAP, esp_boot.MANUAL), ghi)
        self.assertNotIn(esp_boot.NAP, [k for k, v in ghi if isinstance(v, (int, float))])

    def test_manual_trong_file_trang_thai_thi_LEO_THANG_TU_DAU(self):
        """Day chinh la cho sua file hom nay: bac 5000 an bang tay khong duoc coi la bac tu dong."""
        import json
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            fp = os.path.join(d, "en_pulse_last.json")
            with open(fp, "w") as f:
                json.dump({"nap": esp_boot.MANUAL, "reset": 3000}, f)
            self.assertIsNone(esp_boot.load_last_pulse_ms(esp_boot.NAP, fp))
            self.assertEqual(esp_boot.load_last_pulse_ms(esp_boot.RESET, fp), 3000)
            self.assertEqual(esp_boot.pulse_steps_ms(esp_boot.NAP, start_ms=None),
                             esp_boot.EN_PULSE_NAP_STEPS_MS)

    def test_ghi_manual_vao_file_doc_lai_duoc(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            fp = os.path.join(d, "x.json")
            self.assertTrue(esp_boot.save_last_pulse_ms(esp_boot.NAP, esp_boot.MANUAL, fp))
            self.assertEqual(esp_boot.load_pulse_state(fp)["nap"], esp_boot.MANUAL)
            self.assertIn("nap_luc", esp_boot.load_pulse_state(fp))

    def test_het_thang_la_TU_CHUYEN_sang_EN_tay_khong_can_tty(self):
        """Khong con hoi `isatty`: het thang tu dong thi LUON chuyen sang cho bam nut EN."""
        m = self.m
        pins = FakePins()
        lan = []

        def probe():
            lan.append(1)
            return (2, OUT_0x24) if len(lan) == 1 else (0, "")

        rc = m.gpio_sequence(pins, lambda: 0, sleeper=lambda s: None, reader=reader_ok,
                             probe=probe, nap_steps_s=(2.0,))
        self.assertEqual(rc, 0)                     # thang tu dong hong -> EN tay cuu duoc
        self.assertEqual(len(lan), 2)

    def test_khong_con_cho_go_phim_trong_trinh_tu_nap(self):
        """Yeu cau 20/12/2026: sau khi go 'y' thi KHONG duoc cho go phim / hoi tty nua.

        `input()` CHI duoc con o `xac_nhan_ban()` - cau hoi 'y' truoc khi cham bat cu chan nao.
        """
        with open(_SCRIPT) as f:
            src = f.read()
        for xau in ("prompt", "isatty", "manual_moi"):
            self.assertNotIn(xau, src, "van con cho go phim / hoi tty: %s" % xau)
        import ast                                   # cay cu phap: bo qua chu thich / docstring
        cay = ast.parse(src)
        ham = sorted({n.name for n in ast.walk(cay) if isinstance(n, ast.FunctionDef)
                      for d in ast.walk(n)
                      if isinstance(d, ast.Name) and d.id == "input"})
        self.assertEqual(ham, ["xac_nhan_ban"], "input() chi duoc o cau hoi 'y': %s" % ham)

    def test_cli_co_en_manual(self):
        m = self.m
        self.assertEqual(m.main(["-n", "--en-manual", "new_release"]), 0)


class _Dong:
    """Dong ho gia: moi lan doc tang `buoc` giay - de cho_bam_en() khong phai ngu that."""

    def __init__(self, buoc=0.2):
        self.t = 0.0
        self.buoc = buoc

    def __call__(self):
        self.t += self.buoc
        return self.t


class TestChoBamEnTay(unittest.TestCase):
    """20/12/2026: het thang xung -> THEO DOI UART cho nguoi dung bam nut EN, KHONG hoi Enter."""

    @classmethod
    def setUpClass(cls):
        cls.m = _load()

    def test_thay_banner_bootloader_thi_dung_ngay(self):
        m = self.m
        lat = ["", "", "rst:0x1 (POWERON_RESET)\nwaiting for download\n"]
        kind, _txt, giay = m.cho_bam_en(lambda: lat.pop(0) if lat else "", logf=lambda s: None,
                                       clock=_Dong(), timeout_s=60.0)
        self.assertEqual(kind, esp_boot.DOWNLOAD)
        self.assertEqual(lat, [])                   # dung ngay khi thay, khong doc tiep
        self.assertLess(giay, 60.0)

    def test_khung_app_cu_KHONG_lam_dung_som_duong_nap(self):
        """Truoc khi bam EN thi tren cong la khung app cu - khong duoc coi la da vao DOWNLOAD."""
        m = self.m
        kind, _txt, giay = m.cho_bam_en(lambda: "$ODO,301455,1,2*0A\n", logf=lambda s: None,
                                        clock=_Dong(1.0), timeout_s=5.0, nhac_s=0)
        self.assertEqual(kind, esp_boot.APP_CHAY)   # het gio, bao ket luan cuoi
        self.assertGreaterEqual(giay, 5.0)

    def test_het_gio_thi_tra_ve_chu_KHONG_treo(self):
        m = self.m
        kind, _txt, giay = m.cho_bam_en(lambda: "", logf=lambda s: None, clock=_Dong(1.0),
                                        timeout_s=3.0, nhac_s=0)
        self.assertEqual(kind, esp_boot.IM_LANG)
        self.assertGreaterEqual(giay, 3.0)

    def test_duong_reset_nhan_BOOT_moi(self):
        """Duong reset cuoi: cho `$BOOT` (vua khoi dong), khung app t_ms LON chua du."""
        m = self.m
        lat = ["$ODO,301455,1,2*0A\n", "$BOOT,69,1.7.0*00\n"]
        kind, _txt, _s = m.cho_bam_en(lambda: lat.pop(0) if lat else "",
                                      nhan=(esp_boot.VUA_BOOT,), logf=lambda s: None,
                                      clock=_Dong(), timeout_s=60.0)
        self.assertEqual(kind, esp_boot.VUA_BOOT)

    def test_loi_doc_cong_thi_thoat_chu_khong_nem(self):
        m = self.m

        def doc():
            raise OSError("cong bi rut")

        kind, _txt, _s = m.cho_bam_en(doc, logf=lambda s: None, clock=_Dong(), timeout_s=60.0)
        self.assertEqual(kind, esp_boot.IM_LANG)

    # ------------------------------------------------------- duong NAP (vao DOWNLOAD bang tay)
    def test_nap_tay_cho_UART_roi_moi_probe(self):
        m = self.m
        pins = FakePins()
        thutu = []
        ok, _rc, kind = m.manual_download(
                pins, lambda: (thutu.append("probe"), (0, ""))[1], sleeper=lambda s: None,
                logf=lambda s: thutu.append("log"), cho_tay_s=60.0, clock=_Dong(),
                doc_tay=lambda: (thutu.append("doc"), "waiting for download\n")[1])
        self.assertTrue(ok)
        self.assertEqual(kind, m.PROBE_DAT)
        self.assertLess(thutu.index("doc"), thutu.index("probe"))    # doc UART TRUOC khi esptool noi
        self.assertNotIn("en_low", pins.ops)        # nguoi dung bam nut, Pi KHONG lai EN
        self.assertIn("en_release", pins.ops)
        self.assertLess(pins.ops.index("io0_low"), pins.ops.index("en_release"))

    def test_nap_tay_het_gio_van_thu_read_mac_DUNG_MOT_lan(self):
        """ROM bootloader im lang: het gio van thu doc nhe 1 lan, roi KHONG DAT - khong treo."""
        m = self.m
        lan = []
        ok, _rc, kind = m.manual_download(
                FakePins(), lambda: (lan.append(1), (2, OUT_0x24))[1], sleeper=lambda s: None,
                logf=lambda s: None, cho_tay_s=3.0, clock=_Dong(1.0), doc_tay=lambda: "")
        self.assertFalse(ok)
        self.assertEqual(len(lan), 1)
        self.assertEqual(kind, m.PROBE_APP)

    # ------------------------------------------------------- duong RESET ve app
    def test_reset_cuoi_het_thang_thi_cho_bam_EN(self):
        m = self.m
        pins = FakePins()
        ok = m.final_reset(pins, sleeper=lambda s: None, reader=lambda: "", strict=True,
                           steps_s=(0.1,), cho_tay_s=60.0, clock=_Dong(),
                           doc_tay=lambda: "rst:0x1\n$BOOT,70,1.7.0*00\n")
        self.assertTrue(ok)
        self.assertIn("en_release", pins.ops)       # EN ve INPUT -> bam nut an toan
        self.assertEqual(pins.ops.count("en_low"), 1)   # chi mot bac xung tu dong, khong nhay them

    def test_reset_cuoi_cho_bam_EN_het_gio_la_KHONG_DAT(self):
        m = self.m
        nfo = {}
        ok = m.final_reset(FakePins(), sleeper=lambda s: None, reader=lambda: "", strict=True,
                           steps_s=(0.1,), cho_tay_s=3.0, clock=_Dong(1.0), doc_tay=lambda: "",
                           info=nfo)
        self.assertFalse(ok)
        self.assertFalse(nfo["reset_dat"])
        self.assertFalse(nfo["reset_tay"])

    def test_reset_bang_TAY_khong_ghi_bac_xung_vao_file_nho(self):
        """Bac xung do KHONG he an (nguoi dung bam nut) -> ghi 'manual', y nhu duong NAP."""
        m = self.m
        ghi = []
        ok = m.final_reset(FakePins(), sleeper=lambda s: None, reader=lambda: "", strict=True,
                           steps_s=(0.1,), cho_tay_s=60.0, clock=_Dong(),
                           doc_tay=lambda: "$BOOT,70,1.7.0*00\n",
                           remember=lambda k, v: ghi.append((k, v)))
        self.assertTrue(ok)
        self.assertEqual(ghi, [(esp_boot.RESET, esp_boot.MANUAL)])

    def test_lop_trong_mac_dinh_KHONG_cho_tay(self):
        """Mac dinh cua final_reset / gpio_sequence la 0: test khong bao gio mo cong that."""
        self.assertEqual(self.m.CHO_TAY_MAC_DINH_S, 0.0)
        self.assertEqual(self.m.EN_TAY_TIMEOUT_S, 60.0)

    def test_run_gpio_mac_dinh_CO_cho_tay_60_s(self):
        import inspect
        ts = inspect.signature(self.m.run_gpio).parameters["cho_tay_s"].default
        self.assertEqual(ts, self.m.EN_TAY_TIMEOUT_S)


class TestE4TongKet(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = _load()

    def test_du_bon_thong_tin(self):
        dong = "\n".join(self.m.summary_lines(
            {"uart": "sach", "nap_dat": True, "nap_tay": False, "nap_bac_ms": 3000, "nap_lan": 2,
             "ghi_flash": True, "nap_rc": 0, "reset_dat": True, "reset_bac_ms": 3000, "reset_lan": 1,
             "giay": 61.2, "rc": 0}))
        self.assertIn("UART: sach", dong)
        self.assertIn("3000 ms", dong)
        self.assertIn("TU DONG", dong)
        self.assertIn("61.2 s", dong)
        self.assertIn("DAT", dong)

    def test_noi_ro_TAY(self):
        dong = "\n".join(self.m.summary_lines(
            {"uart": "sach", "nap_dat": True, "nap_tay": True, "rc": 0}))
        self.assertIn("EN TAY", dong)
        self.assertIn("KHONG ghi bac nao", dong)

    def test_liet_ke_tung_bac_khi_that_bai(self):
        dong = "\n".join(self.m.summary_lines(
            {"uart": "sach", "nap_dat": False,
             "nap_da_thu": [(2000.0, 2, "APP_DANG_CHAY"), (3000.0, 2, "APP_DANG_CHAY")], "rc": 5}))
        self.assertIn("KHONG DAT", dong)
        self.assertIn("2000 ms", dong)
        self.assertIn("3000 ms", dong)
        self.assertIn("APP_DANG_CHAY", dong)

    def test_uart_ban_hien_trong_tong_ket(self):
        dong = "\n".join(self.m.summary_lines({"uart": "BI TIEN TRINH KHAC GIU (PID 999 (cat))",
                                                "rc": 6}))
        self.assertIn("PID 999", dong)
        self.assertIn("rc=6", dong)

    def test_tong_ket_duoc_in_trong_run_gpio(self):
        m = self.m
        ra = []
        goc = m.log
        try:
            m.log = ra.append
            m.run_gpio([lambda: 0], runner=lambda c: 0, pins_factory=FakePins,
                       sleeper=lambda s: None, wait=lambda: (True, {"active": "x"}),
                       is_active=lambda ten="": False, reader=reader_ok, en_idle_high=False,
                       probe=lambda: (0, ""),
                       scanner=lambda port, bo_qua_pid=None: __import__(
                           "agvlink.uartbusy", fromlist=["x"]).KetQua(port, []))
        finally:
            m.log = goc
        self.assertTrue(any("TONG KET NAP" in x for x in ra))


# ================================================================ HANG MUC G: KHOA NAP (2026-11-28)
# Khoa la lop NGAN (khong ai mo cong khi dang nap); E1 la lop PHAT HIEN (ai DANG giu cong).


class TestGKhoaNap(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = _load()

    def setUp(self):
        import tempfile
        from agvlink import flashlock
        self.fl = flashlock
        self.d = tempfile.mkdtemp(prefix="gkhoa_")
        self.p = os.path.join(self.d, "flash.lock")
        self.ra = []

    def goi(self, body, **kw):
        kw.setdefault("path", self.p)
        kw.setdefault("logf", self.ra.append)
        kw.setdefault("errf", self.ra.append)
        kw.setdefault("signal_mod", None)
        return self.m.with_flash_lock(body, env="new_release", duong="gpio", **kw)

    # ---------- G1 + G2: tao roi xoa o MOI nhanh ket thuc ----------
    def test_thanh_cong_thi_tao_roi_xoa(self):
        thay = {}
        rc = self.goi(lambda: (thay.update(co=os.path.exists(self.p)), 0)[1])
        self.assertEqual(rc, 0)
        self.assertTrue(thay["co"])                 # trong luc lam viec thi khoa CO
        self.assertFalse(os.path.exists(self.p))    # xong thi khoa het
        van = " ".join(self.ra)
        self.assertIn("KHOA NAP: tao", van)
        self.assertIn("KHOA NAP: xoa", van)

    def test_rc_khac_0_van_xoa_khoa(self):
        self.assertEqual(self.goi(lambda: 5), 5)
        self.assertFalse(os.path.exists(self.p))

    def test_ngoai_le_van_xoa_khoa(self):
        def no():
            raise RuntimeError("esptool chet giua duong")

        with self.assertRaises(RuntimeError):
            self.goi(no)
        self.assertFalse(os.path.exists(self.p))

    def test_ctrl_c_van_xoa_khoa(self):
        def ngat():
            raise KeyboardInterrupt

        with self.assertRaises(KeyboardInterrupt):
            self.goi(ngat)
        self.assertFalse(os.path.exists(self.p))

    def test_sigterm_xoa_khoa_roi_chet_dung_cach(self):
        """Bo bat tin hieu: xoa khoa -> tra lai bo bat CU -> gui lai chinh tin hieu do cho minh."""
        import signal as _sig

        class SigGia:
            SIGTERM, SIGINT, SIGHUP = 15, 2, 1

            def __init__(self):
                self.dat = {}

            def signal(self, num, handler):
                cu = self.dat.get(num, _sig.SIG_DFL)
                self.dat[num] = handler
                return cu

        sg = SigGia()
        da_kill = []
        trong = {}

        def body():
            trong["handler"] = sg.dat[sg.SIGTERM]
            trong["co_khoa_truoc"] = os.path.exists(self.p)
            trong["handler"](sg.SIGTERM, None)      # gia lap systemd gui SIGTERM
            trong["co_khoa_sau"] = os.path.exists(self.p)
            return 0

        self.goi(body, signal_mod=sg, kill=lambda pid, num: da_kill.append((pid, num)))
        self.assertTrue(trong["co_khoa_truoc"])
        self.assertFalse(trong["co_khoa_sau"])      # SIGTERM -> khoa da bi xoa
        self.assertEqual(da_kill, [(os.getpid(), sg.SIGTERM)])   # chet dung cach, khong gia vo song
        self.assertEqual(sg.dat[sg.SIGTERM], _sig.SIG_DFL)       # da tra lai bo bat cu
        self.assertIn("tin hieu 15", " ".join(self.ra))

    def test_bat_ca_ba_tin_hieu(self):
        class SigGia:
            SIGTERM, SIGINT, SIGHUP = 15, 2, 1

            def __init__(self):
                self.dat = {}

            def signal(self, num, h):
                cu = self.dat.get(num)
                self.dat[num] = h
                return cu

        sg = SigGia()
        thay = {}
        self.goi(lambda: (thay.update(bat=sorted(sg.dat)), 0)[1], signal_mod=sg,
                 kill=lambda *a: None)
        self.assertEqual(thay["bat"], [1, 2, 15])

    # ---------- G3: nap song song bi tu choi ----------
    def test_nap_thu_hai_bi_TU_CHOI_rc_rieng(self):
        ok, d = self.fl.tao(env="dang_chay", duong="gpio", path=self.p, pid=os.getpid())
        self.assertTrue(ok)
        goi = []
        rc = self.goi(lambda: (goi.append(1), 0)[1])
        self.assertEqual(rc, self.m.RC_KHOA)
        self.assertNotEqual(self.m.RC_KHOA, 0)
        self.assertEqual(goi, [])                       # KHONG lam gi ca
        van = " ".join(self.ra)
        self.assertIn("DA CO LAN NAP KHAC DANG CHAY", van)
        self.assertIn(str(os.getpid()), van)            # in PID cua lan dang chay
        self.assertIn("dang_chay", van)
        self.assertTrue(os.path.exists(self.p))         # KHONG xoa khoa cua lan kia

    def test_khoa_mo_coi_duoc_don_roi_nap_tiep(self):
        with open(self.p, "w") as f:
            f.write('{"pid": 999999, "t": 1000.0, "luc": "xua", "env": "cu", "duong": "gpio"}')
        rc = self.goi(lambda: 0)
        self.assertEqual(rc, 0)
        self.assertIn("MO COI", " ".join(self.ra))
        self.assertFalse(os.path.exists(self.p))

    # ---------- G1: thu tu - khoa TRUOC khi dung dich vu / cham chan ----------
    def test_khoa_duoc_tao_TRUOC_khi_dung_agv_link_va_cham_chan(self):
        m = self.m
        thu_tu = []
        dv = DichVuGia(dang_chay=("agv-link",))

        def runner(cmd):
            thu_tu.append("systemctl " + cmd[-2])
            return dv.runner(cmd)

        class PinsGhi(FakePins):
            def uart_gpio(self):
                thu_tu.append("cham chan")
                FakePins.uart_gpio(self)

        def body():
            return m.run_gpio([lambda: 0], runner=runner, pins_factory=PinsGhi,
                              sleeper=lambda s: None, wait=lambda: (True, {"active": "x"}),
                              is_active=dv.is_active, reader=reader_ok, en_idle_high=False,
                              probe=lambda: (0, ""), khoa=self.p,
                              scanner=lambda port, bo_qua_pid=None: __import__(
                                  "agvlink.uartbusy", fromlist=["x"]).KetQua(port, []))

        def tao_ghi(**kw):
            thu_tu.append("tao khoa")
            return self.fl.tao(**kw)

        self.goi(body, tao=tao_ghi)
        self.assertEqual(thu_tu[0], "tao khoa")
        self.assertLess(thu_tu.index("tao khoa"), thu_tu.index("systemctl stop"))
        self.assertLess(thu_tu.index("tao khoa"), thu_tu.index("cham chan"))

    # ---------- G5: tong ket E4 noi ca trang thai khoa ----------
    def test_tong_ket_co_dong_khoa(self):
        dong = "\n".join(self.m.summary_lines({"uart": "sach", "khoa": "/x/flash.lock", "rc": 0}))
        self.assertIn("Khoa nap: /x/flash.lock", dong)

    # ---------- G6: KHONG giu EN LOW suot qua trinh nap ----------
    def test_EN_duoc_NHA_truoc_khi_ghi_flash(self):
        """Giu EN LOW suot lan nap = chip bi kep reset, bootloader khong chay -> tuyet doi khong lam."""
        m = self.m
        pins = FakePins()
        luc_ghi = {}

        def flash():
            luc_ghi["ops"] = list(pins.ops)
            return 0

        rc = m.gpio_sequence(pins, flash, sleeper=lambda s: None, reader=reader_ok,
                             probe=lambda: (0, ""), nap_steps_s=(2.0,))
        self.assertEqual(rc, 0)
        ops = luc_ghi["ops"]
        self.assertIn("en_low", ops)
        self.assertIn("en_release", ops)
        # Thao tac EN CUOI CUNG truoc khi ghi flash phai la NHA, khong phai keo LOW
        en_ops = [o for o in ops if o.startswith("en_")]
        self.assertEqual(en_ops[-1], "en_release")
        # ... va IO0 van LOW (dieu kien de ROM o lai DOWNLOAD)
        io0 = [o for o in ops if o.startswith("io0_")]
        self.assertEqual(io0[-1], "io0_low")

    # ---------- dry-run van noi ro chuyen khoa ----------
    def test_dry_run_noi_ro_tao_va_xoa_khoa(self):
        m = self.m
        dong = "\n".join(m.dry_run_lines("new_release", "/b", "gpio", "/dev/ttyAMA1",
                                          [["esptool", "write_flash"]], probe_cmd=["read_mac"]))
        self.assertIn("KHOA NAP: tao", dong)
        self.assertIn("KHOA NAP: xoa", dong)
        self.assertIn("rc=%d" % m.RC_KHOA, dong)

    def test_help_noi_ro_khoa(self):
        self.assertEqual(self.m.main(["-n", "new_release"]), 0)


class TestTroGiup(unittest.TestCase):
    """`Agvflash --help` phai NGAN; moi co con lai chuyen sang `--help-all` nhung VAN CHAY."""

    @classmethod
    def setUpClass(cls):
        cls.m = _load()
        cls.ngan = cls._help(cls, [])
        cls.day_du = cls._help(cls, ["--help-all"])

    def _help(self, argv):
        import contextlib
        import io
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), self.assertRaises(SystemExit) if False else _nop():
            try:
                self.m.main(argv or ["--help"])
            except SystemExit:
                pass
        return buf.getvalue()

    CO_AN = ("--en-pulse", "--en-pulse-nap", "--en-pulse-reset", "--en-manual",
             "--hold-io0", "--hold-en")
    CO_DA_BO = ("--baud-fast", "--boot-test")

    def test_help_ngan_toi_da_15_dong_noi_dung(self):
        dong = [d for d in self.ngan.splitlines() if d.strip()]
        self.assertLessEqual(len(dong), 15, "\n".join(dong))

    def test_help_ngan_co_du_cac_muc_bat_buoc(self):
        for mark in ("Dung:", "--firmware", "-n, --dry-run", "--reset-only", "--usb, --gpio",
                     "--help-all", "Vi du:", "Luu y:", "KE BANH", "KHONG cam USB"):
            self.assertIn(mark, self.ngan, mark)

    def test_help_ngan_co_dung_3_vi_du(self):
        vd = self.ngan.split("Vi du:")[1].split("Luu y:")[0]
        self.assertEqual(len([d for d in vd.splitlines() if d.strip()]), 3, vd)

    def test_help_ngan_KHONG_con_co_ky_thuat(self):
        for co in self.CO_AN:
            self.assertNotIn(co, self.ngan, co)

    def test_help_all_co_du_moi_co_moi_co_mot_dong(self):
        for co in self.CO_AN + ("--firmware", "--reset-only", "--usb, --gpio", "-h, --help"):
            self.assertIn(co, self.day_du, co)

    def test_moi_dong_khong_dai_qua_98(self):
        for txt in (self.ngan, self.day_du):
            for d in txt.splitlines():
                self.assertLessEqual(len(d), 98, d)

    def test_khong_con_chuoi_tieng_anh_cua_argparse(self):
        for txt in (self.ngan, self.day_du):
            for en in ("usage:", "options:", "positional arguments:", "show this help message"):
                self.assertNotIn(en, txt, en)

    def test_co_da_an_VAN_PHAN_TICH_duoc(self):
        """An khoi tro giup KHONG duoc lam co ngung hoat dong."""
        import contextlib
        import io
        with contextlib.redirect_stderr(io.StringIO()):
            ap_argv = ["--en-pulse", "2500", "--en-manual", "-n", "new_release"]
            self.assertEqual(self.m.main(ap_argv), 0)

    def test_co_da_bo_khong_con_o_dau_ca(self):
        """--baud-fast / --boot-test da BO: khong hien o ca hai bang tro giup."""
        for co in self.CO_DA_BO:
            for txt in (self.ngan, self.day_du):
                self.assertNotIn(co, txt, co)

    def test_co_da_bo_bao_bang_mot_cau_ro_rang(self):
        """Go co da bo -> rc = 2 va noi RO la da bo, khong phai loi argparse kho hieu."""
        import contextlib
        import io
        for co in self.CO_DA_BO:
            buf = io.StringIO()
            with contextlib.redirect_stderr(buf):
                self.assertEqual(self.m.main([co, "new_release"]), 2, co)
            self.assertIn("DA BO", buf.getvalue(), co)

    def test_usb_va_gpio_van_la_hai_co_rieng(self):
        """Gop MOT dong tro giup, nhung hai co van buoc dung duong (args.usb / args.gpio)."""
        m = self.m
        g = m.main.__globals__
        ghi = []
        cu = {k: g[k] for k in ("usb_ports", "with_flash_lock", "ghi_lan_nap")}
        g["usb_ports"] = lambda: ["/dev/serial/by-id/CP210x_gia"]      # co "cap USB" gia
        g["with_flash_lock"] = lambda fn, env=None, duong=None: ghi.append(duong) or 0
        # KHONG duoc ghi ~/agv_link/fw_nap_cuoi.json that (TEST KHONG CHAM PHAN CUNG / file that)
        g["ghi_lan_nap"] = lambda rc, ban, env, dry_run=False, ghi=None: rc
        try:
            m.main(["--usb", "new_release"])
            self.assertEqual(ghi, ["usb"])
            txt = self._help(["--gpio", "-n", "new_release"])
            self.assertIn("duong     : gpio", txt, txt)
            self.assertEqual(ghi, ["usb"])                             # nhanh gpio -n: khong nap
        finally:
            g.update(cu)


class _SerGia:
    """Cong serial gia: tra ve `data` mot lan, roi im lang. Khong mo cong that."""

    def __init__(self, data=b"", clock=None):
        self.data, self.baudrate, self.closed, self.clock = data, 0, False, clock
        self.in_waiting = 0

    def read(self, n=1):
        if self.clock is not None:
            self.clock.t += 0.05
        d, self.data = self.data, b""
        return d

    def reset_input_buffer(self):
        pass

    def reset_output_buffer(self):
        pass

    def close(self):
        self.closed = True


class _DongHo:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


class TestCheDoTest(unittest.TestCase):
    """`--test`: firmware toi thieu + doc UART0. Khong build, khong mo cong that, khong cham systemd."""

    @classmethod
    def setUpClass(cls):
        cls.m = _load()

    def _verify(self, data, opener_loi=False):
        ck = _DongHo()
        ser = _SerGia(data, ck)

        def opener(port, baud):
            if opener_loi:
                raise OSError("busy")
            self.port_mo = port
            return ser

        pins = FakePins()
        info = {}
        rc = self.m.verify_test(pins, info, port="/dev/ttyGIA", sleeper=lambda s: ck.__setattr__("t", ck.t + s),
                                clock=ck, opener=opener)
        return rc, pins, info, ser

    def test_pass_khi_thay_dong_alive(self):
        rc, pins, info, ser = self._verify(b"ets rst\r\nAGV_TEST alive 1002\r\n")
        self.assertEqual(rc, 0)
        self.assertIn("PASS", info["test_ket_qua"])
        self.assertTrue(ser.closed)
        self.assertEqual(self.port_mo, "/dev/ttyGIA")
        self.assertIn("en_low", pins.ops)           # dung ham reset cua esp_boot

    def test_fail_khi_im_lang_va_cho_toi_da_5s(self):
        rc, pins, info, ser = self._verify(b"")
        self.assertEqual(rc, self.m.RC_TEST)
        self.assertIn("FAIL", info["test_ket_qua"])
        self.assertTrue(ser.closed)

    def test_fail_khi_byte_khac(self):
        rc, _, _, _ = self._verify(b"$BOOT,12,x*00\r\n")
        self.assertEqual(rc, self.m.RC_TEST)

    def test_fail_khi_khong_mo_duoc_cong_va_khong_nhay_en(self):
        rc, pins, info, _ = self._verify(b"", opener_loi=True)
        self.assertEqual(rc, self.m.RC_TEST)
        self.assertNotIn("en_low", pins.ops)

    def test_run_gpio_voi_verify_khong_cho_proto(self):
        m = self.m
        pins = FakePins()
        goi = []

        def wait():
            goi.append("wait")
            return True, {"active": "x"}

        rc = m.run_gpio([lambda: 0], runner=lambda c: 0, pins_factory=lambda: pins,
                        sleeper=lambda s: None, wait=wait, is_active=lambda ten="": False,
                        reader=reader_ok, en_idle_high=False, probe=lambda: (0, ""),
                        scanner=lambda port, bo_qua_pid=None: __import__("agvlink.uartbusy", fromlist=["x"]).KetQua(port, []),
                        verify=lambda p, i: 0)
        self.assertEqual(rc, 0)
        self.assertEqual(goi, [])

    def test_run_gpio_verify_fail_tra_rc_test(self):
        m = self.m
        rc = m.run_gpio([lambda: 0], runner=lambda c: 0, pins_factory=FakePins,
                        sleeper=lambda s: None, wait=lambda: (True, {}), is_active=lambda ten="": False,
                        reader=reader_ok, en_idle_high=False, probe=lambda: (0, ""),
                        scanner=lambda port, bo_qua_pid=None: __import__("agvlink.uartbusy", fromlist=["x"]).KetQua(port, []),
                        verify=lambda p, i: m.RC_TEST)
        self.assertEqual(rc, m.RC_TEST)

    def test_build_loi_thi_khong_nap(self):
        m = self.m
        self.assertEqual(m.build_test(runner=lambda c: 3, pio="/x/pio"), 3)

    def test_build_chi_env_blank_test(self):
        cmds = []
        self.m.build_test(runner=lambda c: cmds.append(c) or 0, pio="/x/pio")
        self.assertEqual(cmds[0][-2:], ["-e", "new_blank_test"])

    def test_main_dry_run_test_khong_goi_gi(self):
        m = self.m
        m.run_cmd = m.run_cmd_cap = m.build_test = lambda *a, **k: self.fail("khong duoc chay")
        self.assertEqual(m.main(["-n", "--test"]), 0)

    def test_test_tu_choi_di_kem_usb(self):
        self.assertEqual(self.m.main(["-n", "--test", "--usb"]), 2)

    def test_ma_nguon_firmware_thu(self):
        src = os.path.join(_HERE, "..", "..", "ESP32_AGV", "blank_test", "src", "main.cpp")
        txt = open(src).read()
        self.assertIn("AGV_TEST alive ", txt)
        self.assertIn("Serial.begin(115200)", txt)


class _nop:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


if __name__ == "__main__":
    unittest.main()
