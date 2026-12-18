"""Doi chuc nang chan GPIO cua BCM2711 bang cach ghi thang thanh ghi qua /dev/gpiomem.

BANG CHAN - BAN 5.20 (2026-11-20, nguoi dung chot). Co MODULE CHUYEN MUC BSS138 4 kenh giua Pi va
ESP (LV = Pi 3V3, HV = ESP 3V3, keo len 10 kom moi phia):

    Pi TX   = GPIO8  (header 24, UART4 TXD4, ALT4)  -> LV1/HV1 -> R50 1 kom -> ESP RX0
    Pi RX   = GPIO9  (header 21, UART4 RXD4, ALT4)  <- LV2/HV2 <- R51 1 kom <- ESP TX0
    PI_EN   = GPIO22 (header 15)                    -> LV3/HV3 -> R52 noi tat 0 om -> ESP EN
    PI_BOOT = GPIO17 (header 11)                    -> LV4/HV4 -> R53 noi tat 0 om -> ESP IO0

BON CHAN CU GPIO14, 15, 23, 24 DA BO HAN: de trong, KHONG lai, va module nay TU CHOI moi lenh toi
chung (xem SAFE_PINS). Ly do: ngo VAO cua GPIO15 (RX) ro ~16 kom va GPIO23 (EN) ro ~31 kom xuong GND
do back-feed 2026-11-18 (so do 2026-11-19, cap H60 da rut). Ban 5.19 chi BU DIEN AP bang phan mem
(lai GPIO23 OUTPUT HIGH); ban 5.20 di day sang 4 chan con lanh va cach ly bang module chuyen muc.
Day cu tren H60 da rut (nguoi dung xac nhan 2026-11-20).

GIOI HAN AN TOAN (co y, dung noi long):
  - Chi duoc cham dung 4 chan trong SAFE_PINS = {8, 9, 17, 22}. Day la HANG RAO CUNG:
    cau hinh (pi_link/config.ini) KHONG noi duoc ra ngoai tap nay.
  - 8/9: chi INPUT hoac ALT4 (TXD4/RXD4 cua UART4). ALT4 lay tu device-tree cua chinh may
    (/proc/device-tree/soc/gpio@7e200000/uart4_pins: brcm,pins = <8 9>, brcm,function = 3
    = FSEL 0b011 = ALT4, brcm,pull = <0 2>), KHONG doan theo datasheet.
  - 17/22: chi INPUT qua set_function (chan EN/GPIO0 cua ESP32 phai tha noi khi khong nap code);
    lai OUTPUT chi qua cac ham esp_* duoi day.
  - Pull: chi NONE, hoac UP cho 17/22 khi NHA chan (tra ve dung trang thai luc Pi khoi dong:
    /boot/firmware/config.txt co `gpio=17,22=ip,pu`).
  - Moi lan ghi: doc - sua dung bit cua chan do - ghi - DOC LAI xac nhan - ghi log.

NGOAI LE DUY NHAT - CHI DUNG KHI NAP CODE / RESET ESP (qua agvlink/esp_boot.py):
  - esp_drive_low(pin) keo GPIO22 (ESP EN) / GPIO17 (ESP GPIO0) xuong LOW:
    ghi GPCLR0 truoc, roi moi chuyen OUTPUT -> chan khong bao gio nho len HIGH.
  - esp_drive_high(pin) lai 2 chan do len HIGH - THAY DOI CO CHU DICH 2026-11-16 (su co 10:23: nap
    xong ESP im lang vi IO0 chua kip len HIGH luc nha EN) va 2026-11-19 (chan EN cu bi ro).
    CHI goi qua ham reset dung chung agvlink/esp_boot.py.
  - Nha = INPUT, pull NONE (mac dinh) hoac UP (17/22).
  - Dung qua esp_boot_session(): khi ra khoi khoi `with` (ke ca loi) ca 2 chan ve INPUT.
  - Nguoi goi: ESP32_AGV/tools/flash_gpio.py (nap code) VA daemon agv-link khi tu reset ESP de
    phuc hoi link (`esp_reset_gpio = yes`) - ca hai qua agvlink/esp_boot.py, khong viet 2 ban.

CO `en_hold_high` (chua chan EN bi ro: lai OUTPUT HIGH suot phien CHAY_XE): van con trong code,
nhung tu ban 5.20 config.ini cua xe moi de `no` - module chuyen muc da keo EN len 10 kom phia LV
va GPIO22 con lanh. NGUYEN NHAN GOC VAN LA PHAN CUNG: KHONG BAO GIO de ESP co dien khi Pi tat -
bat Pi truoc, tat Pi sau. Module chuyen muc giam hau qua back-feed, KHONG xoa nguyen nhan.
"""

import collections
import contextlib
import logging
import mmap
import os
import struct
import time

log = logging.getLogger("agvlink.gpio")

# HANG RAO CUNG: dung 4 chan nay, khong hon. config.ini KHONG noi duoc ra ngoai tap nay.
# Tap cu {14, 15, 23, 24} da bo han o ban 5.20 - moi lenh toi chung bi tu choi (xem dau file).
SAFE_PINS = frozenset((8, 9, 17, 22))

# Chuc nang ALT cua GPIO8/9 cho UART4 tren BCM2711. Nguon: device-tree cua chinh may,
# /proc/device-tree/soc/gpio@7e200000/uart4_pins -> brcm,function = 3 = FSEL 0b011 = ALT4.
UART_ALT = "ALT4"

Pins = collections.namedtuple("Pins", "tx rx en boot")

# Mac dinh = bang chan ban 5.20. config.ini ghi de duoc (trong pham vi SAFE_PINS).
DEFAULT_PINS = Pins(tx=8, rx=9, en=22, boot=17)

_FSEL_CODE = {"INPUT": 0b000, "OUTPUT": 0b001, "ALT0": 0b100, "ALT1": 0b101, "ALT2": 0b110,
              "ALT3": 0b111, "ALT4": 0b011, "ALT5": 0b010}
_FSEL_NAME = {v: k for k, v in _FSEL_CODE.items()}
_PULL_NAME = {0: "NONE", 1: "UP", 2: "DOWN", 3: "?"}

_GPFSEL0 = 0x00
_GPCLR0 = 0x28      # bit = 1 -> xoa chot ra cua chan do (LOW)
_GPSET0 = 0x1C      # bit = 1 -> dat chot ra = HIGH. Chi dung trong esp_drive_high().
_GPLEV0 = 0x34
_PUPPDN0 = 0xE4     # BCM2711: GPIO_PUP_PDN_CNTRL_REG0..3, 2 bit / chan


# Thoi gian cho MUC CHAN (GPLEV) on dinh sau khi doi GPFSEL sang OUTPUT - su co 2026-11-20 19:31.
# GPFSEL / GPSET / GPCLR la thanh ghi: doc lai la thay ngay. GPLEV thi KHONG: no la muc o CHAN THAT,
# doc qua chuoi dong bo cua GPIO, va chan phai phong/nap qua dien tro keo len + dien dung cua day va
# module chuyen muc BSS138. Chan EN (GPIO22) nghi o HIGH (keo len trong Pi theo `gpio=17,22=ip,pu`
# CONG VOI 10 kom phia LV cua module) nen doc NGAY sau khi bat OUTPUT co the con thay muc CU = 1
# -> esp_drive_low bao loi "doc lai OUTPUT/lev=1" du chot ra da = 0 va chan dang xuong.
# Chan cu GPIO23 khong gap vi ngo vao ro ~31 kom xuong GND -> da doc 0 san; GPIO24 noi truc tiep
# (khong qua module) nen nhe tai hon. Giai phap: DOC LAI NHIEU LAN trong han nay, khong doc 1 lan.
LEVEL_SETTLE_S = 0.02      # 20 ms - rat thua so voi RC thuc (~0,1 us), nhung khong lam cham trinh tu
LEVEL_POLL_S = 0.0005      # 0,5 ms moi lan doc lai


class GpioMuxError(RuntimeError):
    pass


def check_pins(pins):
    """Kiem tra bo chan truoc khi dung. Tra ve `Pins`; sai -> GpioMuxError.

    Chan ngoai SAFE_PINS bi tu choi NGAY O DAY, nen du config.ini co ghi 23/24 thi cung khong chay.
    """
    pins = Pins(*pins)
    bad = [p for p in pins if p not in SAFE_PINS]
    if bad:
        raise GpioMuxError("cam: chan %s khong nam trong SAFE_PINS %s (4 chan cu 14/15/23/24 da bo"
                           " o ban 5.20 - xem dau gpiomux.py)"
                           % (", ".join("GPIO%s" % b for b in bad),
                              "{%s}" % ", ".join(str(p) for p in sorted(SAFE_PINS))))
    if len(set(pins)) != len(pins):
        raise GpioMuxError("cam: bo chan co chan trung nhau: %s" % (pins,))
    return pins


def allowed_func_of(pins):
    """Bang "chan -> cac chuc nang duoc phep" cho mot bo chan."""
    pins = check_pins(pins)
    return {pins.tx: ("INPUT", UART_ALT), pins.rx: ("INPUT", UART_ALT),
            pins.en: ("INPUT",), pins.boot: ("INPUT",)}


# Gia tri cho bo chan mac dinh (tien cho test / log; GpioMux dung ban cua TUNG doi tuong).
ALLOWED_FUNC = allowed_func_of(DEFAULT_PINS)
# Chi 17/22 duoc dat pull UP (va chi khi dang INPUT): tra lai dung trang thai config.txt sau khi nap code.
ALLOWED_PULL_UP = (DEFAULT_PINS.en, DEFAULT_PINS.boot)
ESP_BOOT_PINS = (DEFAULT_PINS.en, DEFAULT_PINS.boot)    # 22 = ESP EN, 17 = ESP GPIO0
# Ca hai chan deu duoc lai HIGH, chi qua agvlink/esp_boot.py (xem dau file).
ESP_DRIVE_HIGH_PINS = ESP_BOOT_PINS
UART_PINS = (DEFAULT_PINS.tx, DEFAULT_PINS.rx)


def _is_bcm2711() -> bool:
    try:
        with open("/proc/device-tree/compatible", "rb") as f:
            return b"brcm,bcm2711" in f.read()
    except OSError:
        return False


class GpioMux:
    # Bo chan mac dinh (ban 5.20). Doi tuong co the nhan bo khac qua `pins=` - nhung van phai nam
    # trong SAFE_PINS. La thuoc tinh CUA LOP nen lop con trong test khong bat buoc phai dat lai.
    pins = DEFAULT_PINS

    # Han cho muc chan on dinh (test ghi de duoc; 0 = doc dung 1 lan nhu truoc 2026-11-20).
    level_settle_s = LEVEL_SETTLE_S
    level_poll_s = LEVEL_POLL_S

    def __init__(self, dev="/dev/gpiomem", pins=None):
        if not _is_bcm2711():
            raise GpioMuxError("khong phai BCM2711 (Pi 4): tu choi ghi thanh ghi")
        if pins is not None:
            self.pins = check_pins(pins)
        self._fd = os.open(dev, os.O_RDWR | os.O_SYNC)
        self._m = mmap.mmap(self._fd, 4096, mmap.MAP_SHARED, mmap.PROT_READ | mmap.PROT_WRITE)

    # -- bo chan cua doi tuong nay (dan xuat tu self.pins, khong viet cung o cho khac) --
    @property
    def allowed_func(self):
        return allowed_func_of(self.pins)

    @property
    def uart_pins(self):
        """(TX, RX) - chan UART4 cua Pi."""
        return (self.pins.tx, self.pins.rx)

    @property
    def esp_pins(self):
        """(EN, BOOT) - 2 chan nap code / reset ESP."""
        return (self.pins.en, self.pins.boot)

    def close(self):
        try:
            self._m.close()
        finally:
            os.close(self._fd)

    # -- thanh ghi --
    def _rd(self, off):
        return struct.unpack_from("<I", self._m, off)[0]

    def _wr(self, off, val):
        struct.pack_into("<I", self._m, off, val)

    # -- doc --
    def get_function(self, pin):
        reg = _GPFSEL0 + 4 * (pin // 10)
        return _FSEL_NAME[(self._rd(reg) >> (3 * (pin % 10))) & 7]

    def get_pull(self, pin):
        reg = _PUPPDN0 + 4 * (pin // 16)
        return _PULL_NAME[(self._rd(reg) >> (2 * (pin % 16))) & 3]

    def get_level(self, pin):
        return (self._rd(_GPLEV0) >> pin) & 1

    def describe(self, pin):
        return "%s/pull=%s/lev=%d" % (self.get_function(pin), self.get_pull(pin), self.get_level(pin))

    def wait_level(self, pin, want):
        """Doc lai GPLEV cho den khi muc chan = `want`, toi da `level_settle_s`.

        Tra ve (muc_doc_duoc, so_lan_doc, giay_da_cho). KHONG ghi thanh ghi nao - chi doc.
        Can vi GPLEV la muc o CHAN THAT (khong phai chot ra): sau khi bat OUTPUT, chan con phai
        phong qua dien tro keo len + dien dung day/module. Xem LEVEL_SETTLE_S.
        """
        t0 = time.monotonic()
        n = 0
        while True:
            lev = self.get_level(pin)
            n += 1
            dt = time.monotonic() - t0
            if lev == want or dt >= self.level_settle_s:
                return lev, n, dt
            time.sleep(self.level_poll_s)

    # -- ghi (co kiem tra) --
    def set_function(self, pin, func):
        allowed = self.allowed_func
        if pin not in allowed or func not in allowed[pin]:
            raise GpioMuxError("cam: GPIO%s -> %s (chan duoc phep: %s)"
                               % (pin, func,
                                  ", ".join("GPIO%d %s" % (p, "/".join(f))
                                            for p, f in sorted(allowed.items()))))
        before = self.get_function(pin)
        if before == func:
            return False
        reg = _GPFSEL0 + 4 * (pin // 10)
        shift = 3 * (pin % 10)
        val = self._rd(reg)
        self._wr(reg, (val & ~(7 << shift)) | (_FSEL_CODE[func] << shift))
        after = self.get_function(pin)
        if after != func:
            log.error("GPIO%d: ghi %s nhung doc lai %s", pin, func, after)
            raise GpioMuxError("GPIO%d doc lai %s != %s" % (pin, after, func))
        log.info("GPIO%d: %s -> %s (da doc lai xac nhan)", pin, before, after)
        return True

    def set_pull_none(self, pin):
        if pin not in self.allowed_func:
            raise GpioMuxError("cam: GPIO%s" % pin)
        before = self.get_pull(pin)
        if before == "NONE":
            return False
        reg = _PUPPDN0 + 4 * (pin // 16)
        shift = 2 * (pin % 16)
        val = self._rd(reg)
        self._wr(reg, val & ~(3 << shift))
        after = self.get_pull(pin)
        if after != "NONE":
            log.error("GPIO%d: ghi pull NONE nhung doc lai %s", pin, after)
            raise GpioMuxError("GPIO%d pull doc lai %s" % (pin, after))
        log.info("GPIO%d: pull %s -> NONE (da doc lai xac nhan)", pin, before)
        return True

    def set_pull_up(self, pin):
        """Dat pull UP cho chan EN/BOOT khi dang INPUT (giong `gpio=17,22=ip,pu` trong config.txt)."""
        if pin not in self.esp_pins:
            raise GpioMuxError("cam: pull UP chi cho GPIO%s, khong cho GPIO%s"
                               % ("/".join(str(p) for p in self.esp_pins), pin))
        func = self.get_function(pin)
        if func != "INPUT":
            raise GpioMuxError("GPIO%d: pull UP chi khi INPUT (dang %s)" % (pin, func))
        before = self.get_pull(pin)
        if before == "UP":
            return False
        reg = _PUPPDN0 + 4 * (pin // 16)
        shift = 2 * (pin % 16)
        val = self._rd(reg)
        self._wr(reg, (val & ~(3 << shift)) | (1 << shift))
        after = self.get_pull(pin)
        if after != "UP":
            log.error("GPIO%d: ghi pull UP nhung doc lai %s", pin, after)
            raise GpioMuxError("GPIO%d pull doc lai %s" % (pin, after))
        log.info("GPIO%d: pull %s -> UP (da doc lai xac nhan)", pin, before)
        return True

    # -- thao tac muc cao --
    def float_boot_pins(self):
        """Chan EN (GPIO22) va BOOT (GPIO17) cua ESP: bao dam INPUT, KHONG dong toi pull.

        Tu 2026-11-16: daemon khong duoc doi pull hai chan nay. `/boot/firmware/config.txt` dat
        `gpio=17,22=ip,pu` (ban 5.20; truoc la 23,24) nen pull UP la trang thai DUNG - truoc day ham nay
        keo ve NONE ("pull UP -> NONE" trong link.log), lam mat pull-up giu ESP_EN / ESP_IO0 len 3V3. Chi
        ESP32_AGV/tools/flash_gpio.py (va duong reset cua daemon khi esp_reset_gpio = yes) duoc doi pull,
        va luon tra ve UP khi xong.
        """
        for p in self.esp_pins:
            self.set_function(p, "INPUT")
        log.info("Chan nap ESP tha noi (giu pull nhu config.txt): GPIO%d (EN) %s, GPIO%d (IO0) %s",
                 self.pins.en, self.describe(self.pins.en),
                 self.pins.boot, self.describe(self.pins.boot))

    def uart_usb_mode(self):
        """Dang dung USB: Pi TX (GPIO8) nha ra de khong tranh chap RX0; GPIO9 van nghe (ALT4)."""
        self.set_function(self.pins.tx, "INPUT")
        self.set_function(self.pins.rx, UART_ALT)

    def uart_gpio_mode(self):
        """Dang dung duong GPIO: GPIO8 = TXD4, GPIO9 = RXD4 (ca hai o ALT4 cua UART4)."""
        self.set_function(self.pins.rx, UART_ALT)
        self.set_function(self.pins.tx, UART_ALT)

    # -- Nap code (tools/flash_new.sh), VA (tu 2026-11-14) reset phuc hoi link cua daemon: chi qua
    #    esp_boot_session() + esp_drive_low(PI_EN), khi config esp_reset_gpio = yes. PI_BOOT
    #    phai o muc HIGH luc nha EN de ESP boot binh thuong. --
    def esp_drive_low(self, pin):
        """Keo chan EN (GPIO22) hoac BOOT/IO0 (GPIO17) xuong LOW.

        Thu tu: pull NONE -> ghi GPCLR0 (chot ra = 0) -> chuyen OUTPUT -> doc lai chuc nang va muc.
        Doc lai sai -> tra chan ve INPUT + pull UP roi bao loi.
        """
        if pin not in self.esp_pins:
            raise GpioMuxError("cam: esp_drive_low chi cho GPIO%s, khong cho GPIO%s"
                               % ("/".join(str(p) for p in self.esp_pins), pin))
        try:
            self.set_pull_none(pin)
            self._wr(_GPCLR0, 1 << pin)          # chot ra = LOW truoc khi bat OUTPUT
            reg = _GPFSEL0 + 4 * (pin // 10)
            shift = 3 * (pin % 10)
            before = self.get_function(pin)
            val = self._rd(reg)
            self._wr(reg, (val & ~(7 << shift)) | (_FSEL_CODE["OUTPUT"] << shift))
            func = self.get_function(pin)
            if func != "OUTPUT":
                raise GpioMuxError("GPIO%d keo LOW: doc lai chuc nang %s" % (pin, func))
            lev, n, dt = self.wait_level(pin, 0)        # muc o CHAN THAT - can thoi gian phong
            if lev != 0:
                raise GpioMuxError("GPIO%d keo LOW: doc lai %s/lev=%d sau %.1f ms (%d lan doc),"
                                   " pull=%s - chot ra da = 0 ma chan khong xuong: nghi co nguon khac"
                                   " lai chan nay len HIGH"
                                   % (pin, func, lev, dt * 1000, n, self.get_pull(pin)))
            log.info("GPIO%d: %s -> OUTPUT LOW (nap code, da doc lai xac nhan sau %.2f ms / %d lan doc)",
                     pin, before, dt * 1000, n)
        except Exception:
            log.error("GPIO%d: keo LOW that bai -> tra ve INPUT + pull UP (trang thai config.txt)", pin)
            self._esp_release_quiet(pin, pull="up")
            raise
        return True

    def esp_drive_high(self, pin):
        """Lai chan EN (GPIO22) / BOOT (GPIO17) len HIGH - chi goi qua esp_boot.py.

        Thu tu: pull NONE -> ghi GPSET0 (chot ra = 1) -> chuyen OUTPUT -> doc lai chuc nang va muc
        (chan khong bao gio nho xuong LOW). Doc lai sai -> tra chan ve INPUT + pull UP roi bao loi.

        Vi sao can (tu lich su chan CU 23/24, van giu co che cho chan moi):
          - IO0 (su co 2026-11-16 10:23): nha IO0 ve INPUT + pull-up thi dien tro noi tiep +
            pull-up noi ~50k lam IO0 len cham, ESP doc IO0 = LOW luc het reset -> che do DOWNLOAD.
          - EN (2026-11-19, chan CU GPIO23): ngo VAO bi ro ~31 kom xuong GND -> de INPUT thi ESP_EN
            chi con 2,44 V, duoi nguong HIGH ~2,47 V -> ESP reset that thuong. Lai HIGH chu dong
            thi do duoc 3,30 V. Co `en_hold_high` van con, nhung ban 5.20 da doi sang GPIO22 lanh
            nen config.ini cua xe moi de `no`. Xem dau file.
        """
        if pin not in self.esp_pins:
            raise GpioMuxError("cam: esp_drive_high chi cho GPIO%s, khong cho GPIO%s"
                               % ("/".join(str(p) for p in self.esp_pins), pin))
        try:
            self.set_pull_none(pin)
            self._wr(_GPSET0, 1 << pin)          # chot ra = HIGH truoc khi bat OUTPUT
            reg = _GPFSEL0 + 4 * (pin // 10)
            shift = 3 * (pin % 10)
            before = self.get_function(pin)
            val = self._rd(reg)
            self._wr(reg, (val & ~(7 << shift)) | (_FSEL_CODE["OUTPUT"] << shift))
            func = self.get_function(pin)
            if func != "OUTPUT":
                raise GpioMuxError("GPIO%d lai HIGH: doc lai chuc nang %s" % (pin, func))
            lev, n, dt = self.wait_level(pin, 1)        # muc o CHAN THAT - can thoi gian nap
            if lev != 1:
                raise GpioMuxError("GPIO%d lai HIGH: doc lai %s/lev=%d sau %.1f ms (%d lan doc),"
                                   " pull=%s - chot ra da = 1 ma chan khong len: nghi chan bi keo"
                                   " xuong GND (ro / chap)"
                                   % (pin, func, lev, dt * 1000, n, self.get_pull(pin)))
            log.info("GPIO%d: %s -> OUTPUT HIGH (nhay EN, da doc lai xac nhan sau %.2f ms / %d lan doc)",
                     pin, before, dt * 1000, n)
        except Exception:
            log.error("GPIO%d: lai HIGH that bai -> tra ve INPUT + pull UP (trang thai config.txt)", pin)
            self._esp_release_quiet(pin, pull="up")
            raise
        return True

    def esp_release(self, pin, pull="none"):
        """Nha chan EN/BOOT: INPUT, pull NONE (mac dinh) hoac UP.

        pull = "up": tra ve dung trang thai luc Pi khoi dong (config.txt `gpio=17,22=ip,pu`) -
        dung khi nap code qua GPIO (flash_gpio.py). Mac dinh giu nguyen hanh vi cu (NONE).
        """
        if pin not in self.esp_pins:
            raise GpioMuxError("cam: esp_release chi cho GPIO%s, khong cho GPIO%s"
                               % ("/".join(str(p) for p in self.esp_pins), pin))
        if pull not in ("none", "up"):
            raise GpioMuxError("esp_release: pull phai la 'none' hoac 'up', khong phai %r" % (pull,))
        self.set_function(pin, "INPUT")
        if pull == "up":
            self.set_pull_up(pin)
        else:
            self.set_pull_none(pin)
        log.info("GPIO%d nha: %s", pin, self.describe(pin))

    def _esp_release_quiet(self, pin, pull="none"):
        try:
            self.esp_release(pin, pull=pull)
            return None
        except Exception as e:  # noqa: BLE001 - phai thu nha chan con lai du chan nay loi
            log.error("GPIO%d: nha that bai: %s", pin, e)
            return e

    def esp_release_all(self, pull="none"):
        """Nha ca chan EN va chan BOOT; thu ca hai roi moi bao loi (neu co)."""
        errors = [e for e in (self._esp_release_quiet(p, pull=pull) for p in self.esp_pins) if e]
        if errors:
            raise GpioMuxError("nha chan nap that bai: %s" % "; ".join(map(str, errors)))

    def esp_idle_en_high(self):
        """Ket thuc phien nhung GIU EN: chan BOOT ve INPUT keo len, chan EN LAI OUTPUT HIGH.

        Dung khi `en_hold_high` bat (them 2026-11-19 cho chan CU GPIO23 bi ro ~31 kom xuong GND: de
        INPUT thi ESP_EN tut xuong 2,44 V -> ESP reset that thuong). Ban 5.20 da doi sang GPIO22 lanh
        nen config.ini cua xe moi de `no`, nhung tinh nang giu lai. Xem dau file.
        Lai HIGH that bai -> nha chan EN ve INPUT + pull UP (trang thai cu) roi bao loi.
        """
        errors = [e for e in (self._esp_release_quiet(self.pins.boot, pull="up"),) if e]
        try:
            self.esp_drive_high(self.pins.en)
        except Exception as e:      # noqa: BLE001 - da tu nha chan trong esp_drive_high
            log.error("GPIO%d (EN): khong giu duoc OUTPUT HIGH: %s", self.pins.en, e)
            errors.append(e)
        if errors:
            raise GpioMuxError("ket phien chan nap that bai: %s" % "; ".join(map(str, errors)))

    @contextlib.contextmanager
    def esp_boot_session(self, en_high=False):
        """with mux.esp_boot_session(): ... -> ra khoi khoi (ke ca loi / Ctrl+C) 2 chan ve INPUT + pull UP.

        pull UP = dung trang thai config.txt (`gpio=17,22=ip,pu`, ban 5.20): ESP_EN / ESP_IO0 duoc keo
        len 3V3 nen ESP chay binh thuong sau khi nap code / sau khi daemon reset ESP (2026-11-16, truoc day
        nha ve pull NONE).

        `en_high = True` (co `en_hold_high`): ra khoi khoi thi chan EN ve OUTPUT HIGH chu khong ve
        INPUT - xem esp_idle_en_high().
        """
        try:
            yield self
        finally:
            if en_high:
                self.esp_idle_en_high()
            else:
                self.esp_release_all(pull="up")
