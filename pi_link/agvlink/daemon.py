"""agv-link: quan ly ket noi UART Pi <-> ESP32 qua 2 duong (USB CP2102 / UART4 tren GPIO8-9).

BAN 5.20 (2026-11-20): duong GPIO doi tu PL011 so 0 (`ttyAMA0`, GPIO14/15, ALT0) sang **UART4**
(GPIO8 TX / GPIO9 RX, ALT4) qua module chuyen muc BSS138; PI_EN GPIO23 -> **GPIO22**, PI_BOOT
GPIO24 -> **GPIO17**. So chan lay tu `cfg.pins` (pi_link/config.ini), ten cong tu `cfg.gpio_dev`
(`auto` -> `agvlink/uartdev.py` do theo of_node `serial@7e201800`). Bang chan: dau `agvlink/gpiomux.py`.

Phan cung: USB va TX0/RX0 la CUNG UART0 cua ESP32.
  - ESP -> Pi: ca 2 duong cung nhan (dung de nghe thu duong du phong).
  - Pi -> ESP: chi 1 duong tai mot thoi diem (chi duong ACTIVE duoc ghi).
"""

import atexit
import collections
import fcntl
import glob
import json
import logging
import os
import select
import signal
import socket
import struct
import termios
import time

import serial

from . import phien
from . import protocol
from . import recover
from .endpoints import Hub, _LineBuf
from . import esp_boot
from . import flashlock      # G4: KHOA NAP - khong mo cong khi dang nap
from .gpiomux import GpioMux, GpioMuxError, UART_ALT
from . import logutil
from .logutil import event
from .timeutil import ClockWatch, mono

# MOI khoang thoi gian trong file nay do bang mono() (time.monotonic). time.time() chi dung
# de ghi gio vao status cho nguoi xem. Ly do: Pi khong co RTC, NTP co the lam gio nhay hang gio.

log = logging.getLogger("agvlink")


# Phien CHAY_XE (phien.py): an han sau khi mat PROTO truoc khi ghi dong ERROR dau tien (de khong
# bao loi trong luc tham do binh thuong luc khoi dong), va khoang cach giua 2 dong tom tat.
CHAY_GRACE_S = 10.0
CHAY_SUM_S = 300.0


def _sd_notify(msg):
    addr = os.environ.get("NOTIFY_SOCKET")
    if not addr:
        return
    if addr.startswith("@"):
        addr = "\0" + addr[1:]
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as s:
            s.sendto(msg.encode(), addr)
    except OSError:
        pass


# Ban 5.20 da BO ham `gpio_uart_on_14_15()`: UART4 KHONG phai `serial0` nen khong con dua vao
# alias do duoc. Dieu kien "co duong GPIO hay khong" nay la "tim duoc cong UART4" - do bang
# `agvlink/uartdev.py` khi doc cau hinh (cfg.gpio_dev / cfg.gpio_dev_why).


def rx0_contention(active_name, mode, good_frames, consec_timeouts, max_timeouts, usb_present):
    """True = dau hieu "RX0 bi lan" tren xe moi (header H50).

    Khi cap USB con cam va CP2102 con duoc cap nguon, chan TXD cua CP2102 lai TRUC TIEP RX0 cua
    ESP32, con Pi->ESP qua chan TX (GPIO8) di qua module chuyen muc + R50 1k -> khong thang duoc.
    Hau qua: chieu ESP->Pi
    van tot (nhan duoc $STA ... hop le) nhung $PING cua Pi khong bao gio toi ESP -> khong co ACK.

    Dau hieu (README muc "Da biet" 5):
      - duong dang dung la gpio,
      - chua vao che do PROTO (dang PROBING / RAW),
      - DA nhan duoc khung hop le tu ESP (good_frames > 0 -> firmware moi, dang noi giao thuc),
      - mat >= max_timeouts ACK lien tiep,
      - CP2102 van dang cam (usb_present).
    Cach xu ly: rut cap USB (hoac tat nguon bo CP2102) roi thu lai.
    """
    return bool(active_name == "gpio" and mode != "PROTO" and good_frames > 0
                and consec_timeouts >= max_timeouts and usb_present)


ROOM_ASKS = 3           # so lan hoi $GET,ROOM toi da khi chua thay $EVT,ROOM
ROOM_RETRY_S = 2.0


class Path:
    def __init__(self, name):
        self.name = name
        self.dev = None          # duong dan thiet bi (None = khong co)
        self.port = None
        self.lb = _LineBuf()
        self.last_rx = -1e9      # lan cuoi nhan dong hop le (mono)
        self.settle_until = 0.0  # giai doan on dinh sau khi mo cong / phat hien USB (mono)
        self.detected_at = -1e9  # luc phat hien thiet bi (mono)
        self.settle_bytes = 0
        self.bad_until = 0.0
        self.backoff = 0.0
        self.c = collections.Counter()   # timeouts cs_err frame_err ups downs rx_lines tx_lines open_err
        self.err_times = collections.deque()
        self.rate_t0 = 0.0
        self.rate_n = 0
        self.reopen_at = 0.0
        self.quiet_open = False
        # --- tu phuc hoi (2026-11-14) ---
        self.opened_at = -1e9     # luc mo cong lan gan nhat (mono) - dung cho an han loi
        self.nudge_baud = False   # lan mo tiep theo: nhap baud 9600 -> baud that
        self.fail_streak = 0      # so lan do that bai lien tiep (0 sau khi UP)
        self.probe_bad = 0        # dong KHONG hop le ke tu dau lan do nay
        self.probe_good = 0       # dong hop le ke tu dau lan do nay
        self.sample = None        # 48 byte dau nhan duoc sau giai doan on dinh (de log dang rac)
        # --- ghi lai log khoi dong sau khi daemon TU reset ESP (2026-11-16): giai doan on dinh
        #     van xa bo dem, nhung khong bo trang - giu lai de ghi tom tat vao log ---
        self.boot_cap_until = 0.0
        self.boot_cap = b""

    def present(self):
        return self.dev is not None

    def settling(self, now):
        return now < self.settle_until


def make_raw(fd):
    """Cong o che do raw, tat echo (tuong duong stty raw -echo), giu nguyen baud. Tra ve True neu doc lai dung."""
    a = termios.tcgetattr(fd)
    a[0] &= ~(termios.IGNBRK | termios.BRKINT | termios.PARMRK | termios.ISTRIP | termios.INLCR
              | termios.IGNCR | termios.ICRNL | termios.IXON | termios.IXOFF | termios.IXANY)
    a[1] &= ~termios.OPOST
    a[2] = (a[2] & ~(termios.CSIZE | termios.PARENB | termios.CSTOPB)) | termios.CS8 | termios.CREAD | termios.CLOCAL
    a[3] &= ~(termios.ECHO | termios.ECHOE | termios.ECHOK | termios.ECHONL | termios.ICANON
              | termios.ISIG | termios.IEXTEN)
    termios.tcsetattr(fd, termios.TCSANOW, a)
    b = termios.tcgetattr(fd)
    return not (b[3] & (termios.ECHO | termios.ICANON)) and not (b[1] & termios.OPOST)


class Daemon:
    def __init__(self, cfg):
        self.cfg = cfg
        self.running = True
        self.usb = Path("usb")
        self.gpio = Path("gpio")
        self.paths = [self.usb, self.gpio] if cfg.prefer != "gpio" else [self.gpio, self.usb]
        for p in self.paths:
            p.backoff = cfg.retry_min_s
        self.active = None
        self.state = "DOWN"          # DOWN | PROBING | UP
        self.mode = None             # PROTO | RAW
        self.up_since = None
        self.probe_start = 0.0
        self.seq = cfg.seq_min
        self.outstanding = None      # (seq, t_gui)
        self.consec_to = 0
        self.next_ping = 0.0
        self.last_rtt_ms = None
        self.switches = 0
        self.nolink_logged = False
        self.started = mono()
        self.started_wall = time.time()
        self.clock = ClockWatch()       # kiem tra dong bo NTP ngay (truoc dong log dau tien)
        self.mux = None
        self.en_held = False             # chan ESP_EN dang duoc LAI OUTPUT HIGH (en_hold_high)
        self.en_atexit = False           # da dang ky atexit tra chan 23 ve INPUT chua
        self.gpio_enabled = False
        self.esp_resets = 0         # so lan THAY ESP reset (doc duoc "rst:0x" tren duong)
        # --- tu phuc hoi (2026-11-14) ---
        self.ever_up = False        # tien trinh nay da tung co link UP chua
        self.last_sta_mode = None   # mode cua $STA hop le cuoi cung (IDLE/READY/RUN/PAUSE/DONE/FAULT)
        # --- hang rao "ESP con song" truoc moi lan reset (E-13, nguoi dung duyet 2026-11-22) ---
        self.last_frame_mono = None    # luc nhan KHUNG HOP LE gan nhat tu ESP (mono); None = chua co lan nao
        self.sta_asks = 0              # so lan da hoi `$GET,<seq>,STA` ma van chua co khung hop le nao
        self.ask_sta_pending = False   # hen gui `$GET,<seq>,STA` ngay khi cong mo lai
        self.room_left = 0             # so lan con duoc hoi `$GET,<seq>,ROOM` (0 = da co tra loi / thoi)
        self.room_next = 0.0
        self.room_seqs = set()         # seq cua cac lan hoi ROOM -> nuot ACK/NAK
        self.reopens = 0            # so lan daemon tu dong/mo lai cong
        # G4: KHOA NAP - trong luc Agvflash chay thi khong mo cong (xem flash_dang_nap()).
        self.flash_lock = flashlock.lock_path(cfg.run_dir)
        self.flash_cho_tu = 0.0     # moc bat dau cho (0 = khong cho)
        self.flash_cho_log = 0.0    # moc in dong "dang cho" gan nhat
        self.link_resets = 0        # so lan daemon tu reset ESP
        self.last_reset = -1e9      # luc reset ESP gan nhat (mono)
        self.reset_times = collections.deque()   # moc cac lan reset ESP (mono) - gioi han 3 lan / 10 phut
        self.rx0_warned = False     # da canh bao "RX0 bi lan" cho lan chuyen duong nay chua
        # --- phien chay xe (2026-11-15, xem phien.py) ---
        self.phien = phien.read_file(cfg.phien_file)
        self.phien_mtime = None          # mtime cua phien.json lan doc gan nhat
        self.proto_lost_since = self.started   # luc bat dau KHONG o che do PROTO (None = dang PROTO)
        self.nghi_down_logged = False    # NGHI: da ghi dong "mat ESP" chua (chong lap)
        self.nghi_up_logged = False      # NGHI: da ghi dong "co lai ESP" chua
        self.chay_down_at = None         # CHAY_XE: luc mat PROTO (mono); None = dang co PROTO
        self.chay_down_logged = False    # CHAY_XE: da ghi dong ERROR dau tien chua
        self.chay_next_sum = 0.0         # CHAY_XE: luc ghi dong tom tat tiep theo (mono)

    # ------------------------------------------------------------------ khoi tao
    def setup(self):
        cfg = self.cfg
        event(log, "START", "agv-link khoi dong (pid %d, cfg %s, boot +%.1f s, gio %s)", os.getpid(), cfg.path,
              mono(), "da dong bo" if self.clock.synced else "CHUA dong bo")
        try:
            self.mux = GpioMux(pins=cfg.pins)      # chan tu config.ini, trong gpiomux.SAFE_PINS
        except (GpioMuxError, OSError) as e:
            event(log, "ERROR", "Khong mo duoc /dev/gpiomem: %s", e, level=logging.ERROR)
        if self.mux and cfg.float_boot_pins:
            try:
                self.mux.float_boot_pins()
            except GpioMuxError as e:
                event(log, "ERROR", "Khong tha noi duoc GPIO%d/%d (EN/IO0): %s",
                      cfg.pins.en, cfg.pins.boot, e, level=logging.ERROR)
        self.sync_en_pin()         # phien NGHI -> giu INPUT; CHAY_XE -> lai OUTPUT HIGH
        if cfg.gpio_path == "on":
            self.gpio_enabled = True
        elif cfg.gpio_path == "auto":
            self.gpio_enabled = bool(cfg.gpio_dev)      # tim duoc cong UART4 (uartdev.resolve)
        if self.gpio_enabled and not self.mux:
            self.gpio_enabled = False
        if self.gpio_enabled and cfg.gpio_dev and os.path.exists(cfg.gpio_dev):
            self.gpio.dev = cfg.gpio_dev
            self.gpio.detected_at = mono()
        if self.gpio.present():
            why = "co %s (%s)" % (cfg.gpio_dev, cfg.gpio_dev_why)
        elif cfg.gpio_path == "off":
            why = "gpio_path=off - khong bao gio cham GPIO%d/%d" % (cfg.pins.tx, cfg.pins.rx)
        elif not cfg.gpio_dev:
            why = cfg.gpio_dev_why
        elif not self.mux:
            why = "khong mo duoc /dev/gpiomem"
        else:
            why = "khong co %s" % cfg.gpio_dev
        log.info("Duong GPIO: %s - %s (gpio_path=%s, uu tien=%s, chan UART4 = GPIO%d TX / GPIO%d RX,"
                 " EN = GPIO%d, IO0 = GPIO%d)",
                 "BAT" if self.gpio.present() else "TAT", why, cfg.gpio_path, cfg.prefer,
                 cfg.pins.tx, cfg.pins.rx, cfg.pins.en, cfg.pins.boot)
        self.hub = Hub(cfg)
        log.info("Diem ket noi: socket %s, PTY %s -> %s", cfg.sock_path, cfg.pty_link, self.hub.pty_name)
        logutil.set_nghi_gate(self.in_nghi)
        self._stat_phien()
        event(log, "PHIEN", "Phien: %s%s - %s", phien.mo_ta(self.phien),
              "" if self.cfg.phien_auto else " [tu dong TAT]",
              "mat ESP = LOI, bao ro + phuc hoi day du" if not self.in_nghi() else
              "tat nguon ESP la binh thuong, chi tham do moi %.0f s" % cfg.nghi_ping_s)
        self.refresh_usb(initial=True)
        self.apply_mux(self.usb if self.usb.present() else self.gpio)
        signal.signal(signal.SIGTERM, self._stop)
        signal.signal(signal.SIGINT, self._stop)

    def _stop(self, *_):
        self.running = False

    # ------------------------------------------------------------------ chan ESP_EN: `en_hold_high`
    # Chua phan mem 2026-11-19 cho chan CU Pi-GPIO23: ngo VAO bi ro ~31 kom xuong GND (back-feed
    # 2026-11-18) nen de chan o INPUT thi ESP_EN chi con 2,44 V < nguong HIGH ~2,47 V -> ESP reset
    # that thuong. Tang RA con tot -> LAI OUTPUT HIGH suot luc agv-link chay, tra ve INPUT khi dung.
    # BAN 5.20 (2026-11-20): chan EN doi sang **GPIO22 (lanh)** + module chuyen muc keo len 10 kom
    # phia LV -> `en_hold_high` ve `no` trong config.ini cua xe moi; TINH NANG GIU LAI o day de dung
    # cho bo khac bi ro. NGUYEN NHAN GOC LA PHAN CUNG: khong bao gio de ESP co dien khi Pi tat -
    # bat Pi truoc, tat Pi sau. Xem agvlink/esp_boot.py, so ban giao.
    def sync_en_pin(self):
        """Dong bo chan EN voi phien chay xe (goi khi khoi dong va moi lan co phien doi).

        CHAY_XE -> OUTPUT HIGH (chua chan ro). NGHI -> INPUT + pull UP: nguoi dung chu dong TAT
        NGUON ESP, khong duoc day 3,3 V vao chan EN cua con ESP dang tat (yeu cau 2026-11-19).
        """
        if not (self.mux and self.cfg.en_hold_high):
            return False
        if self.in_nghi():
            if self.en_held:
                log.info("gpio: phien NGHI - tra GPIO%d (ESP_EN) ve INPUT, khong day 3V3 vao ESP dang tat",
                         self.cfg.pins.en)
            return self.release_en_pin()
        return self.hold_en_high()

    def hold_en_high(self):
        """Chan EN = OUTPUT HIGH (neu `en_hold_high`). Dang ky atexit de chac chan tra ve INPUT."""
        if not (self.mux and self.cfg.en_hold_high):
            return False
        try:
            self.mux.esp_drive_high(self.cfg.pins.en)
        except (GpioMuxError, OSError) as e:
            event(log, "ERROR", "gpio: khong lai duoc GPIO%d (ESP_EN) len HIGH: %s",
                  self.cfg.pins.en, e, level=logging.ERROR)
            self.en_held = False
            return False
        self.en_held = True
        if not self.en_atexit:
            atexit.register(self.release_en_pin)    # thoat bat thuong (ngoai le, os._exit thi khong)
            self.en_atexit = True
        log.info("gpio: GPIO%d (ESP_EN) LAI OUTPUT HIGH (en_hold_high=yes): %s",
                 self.cfg.pins.en, self.mux.describe(self.cfg.pins.en))
        return True

    def release_en_pin(self):
        """Tra chan EN ve INPUT + pull UP. Goi duoc nhieu lan (finally cua run + atexit)."""
        if not (self.mux and self.en_held):
            return False
        self.en_held = False
        try:
            self.mux.esp_release(self.cfg.pins.en, pull="up")
        except (GpioMuxError, OSError) as e:
            log.error("gpio: khong tra duoc GPIO%d (ESP_EN) ve INPUT: %s", self.cfg.pins.en, e)
            return False
        log.info("gpio: GPIO%d (ESP_EN) tra ve INPUT + pull UP khi dung agv-link", self.cfg.pins.en)
        return True

    # ------------------------------------------------------------------ phien chay xe
    def in_nghi(self):
        """True = dang NGHI (nguoi dung chu dong tat nguon ESP). Dung lam cong giam log (logutil)."""
        return self.phien["state"] == phien.NGHI

    def ping_period(self):
        """NGHI: tham do nhe (PING moi nghi_ping_s). CHAY_XE: nhip binh thuong."""
        return self.cfg.nghi_ping_s if self.in_nghi() else self.cfg.heartbeat_s

    def _stat_phien(self):
        try:
            self.phien_mtime = os.stat(self.cfg.phien_file).st_mtime
        except OSError:
            self.phien_mtime = None

    def apply_phien(self, ph):
        """Ap dung co phien moi doc/ghi duoc. Ghi DUNG 1 dong khi trang thai doi."""
        old = self.phien["state"]
        self.phien = ph
        if ph["state"] == old:
            return
        event(log, "PHIEN", "Phien: %s -> %s (%s)%s", phien.NHAN[old], phien.NHAN[ph["state"]],
              ph["by"].replace("_", " "), " - " + ph["ly_do"] if ph["ly_do"] else "",
              level=logging.WARNING if ph["state"] == phien.CHAY_XE or ph["by"] == phien.TU_DONG
              else logging.INFO)
        # Co chong lap log cua trang thai cu khong con nghia; tham do lai ngay (nguoi dung vua
        # bat nguon ESP roi go Agvrun 1 -> khong phai cho het backoff).
        self.nghi_down_logged = self.nghi_up_logged = False
        self.chay_down_at = None
        self.chay_down_logged = False
        self.chay_next_sum = 0.0
        self.next_ping = 0.0
        for p in self.paths:
            p.bad_until = 0.0
            p.backoff = self.cfg.retry_min_s
            p.fail_streak = 0
        # NGHI = nguoi dung tat nguon ESP -> nha chan EN; CHAY_XE -> lai OUTPUT HIGH lai (2026-11-19)
        self.sync_en_pin()

    def tick_phien(self, now):
        """Moi ~1 s: doc lai co tu file, chuyen trang thai tu dong, ghi log mat/co lai ESP."""
        try:
            mt = os.stat(self.cfg.phien_file).st_mtime
        except OSError:
            mt = None
        if mt != self.phien_mtime:
            self.phien_mtime = mt
            self.apply_phien(phien.read_file(self.cfg.phien_file))

        proto = self.state == "UP" and self.mode == "PROTO"
        if proto:
            self.proto_lost_since = None
        elif self.proto_lost_since is None:
            self.proto_lost_since = now
        lost_s = 0.0 if proto else now - self.proto_lost_since

        st, why = phien.plan_auto(self.phien["state"], proto, lost_s, self.cfg.phien_auto,
                                  self.cfg.auto_nghi_s)
        if st:
            try:
                ph = phien.write_file(self.cfg.phien_file, st, phien.TU_DONG, why)
                self._stat_phien()
                self.apply_phien(ph)
            except OSError as e:
                event(log, "PHIEN", "khong ghi duoc %s: %s", self.cfg.phien_file, e,
                      level=logging.ERROR)
            return
        self._chay_xe_report(now, proto)

    def _chay_xe_report(self, now, proto):
        """CHAY_XE: 1 dong ERROR luc mat ESP, 1 dong luc co lai, 1 dong tom tat moi 5 phut."""
        if self.phien["state"] != phien.CHAY_XE:
            self.chay_down_at = None
            self.chay_down_logged = False
            return
        if proto:
            if self.chay_down_logged:
                event(log, "PHIEN", "CO LAI KET NOI ESP sau %.0f s (phien CHAY XE, %s qua %s)",
                      now - self.chay_down_at, self.active.name, self.mode, level=logging.WARNING)
            self.chay_down_at = None
            self.chay_down_logged = False
            return
        if self.chay_down_at is None:
            self.chay_down_at = now
        if not self.chay_down_logged and now - self.chay_down_at >= CHAY_GRACE_S:
            self.chay_down_logged = True
            self.chay_next_sum = now + CHAY_SUM_S
            event(log, "PHIEN", "MAT KET NOI khi dang CHAY XE - kiem tra UART/nguon "
                  "(USB: %s, GPIO: %s). Neu da chu dong tat nguon ESP thi go Agvrun 0.",
                  "co" if self.usb.present() else "khong",
                  "bat" if self.gpio.present() else "tat", level=logging.ERROR)
        elif self.chay_down_logged and now >= self.chay_next_sum:
            self.chay_next_sum = now + CHAY_SUM_S
            event(log, "PHIEN", "VAN MAT KET NOI khi dang CHAY XE: %.0f phut, %d lan mo lai cong, "
                  "%d lan reset ESP - kiem tra UART/nguon (Agvrun 0 neu da tat nguon ESP)",
                  (now - self.chay_down_at) / 60.0, self.reopens, self.link_resets,
                  level=logging.ERROR)

    # ------------------------------------------------------------------ phan cung
    def apply_mux(self, target):
        if not (self.gpio_enabled and self.mux):
            return
        try:
            if target is self.usb:
                self.mux.uart_usb_mode()
            else:
                self.mux.uart_gpio_mode()
        except GpioMuxError as e:
            event(log, "ERROR", "Loi doi chan UART: %s", e, level=logging.ERROR)
        if target is self.gpio:
            self.check_uart_alt0()

    def uart_pins_text(self):
        """"GPIO8 alt4 hi | GPIO9 alt4 hi" - None neu khong doc duoc thanh ghi (can root)."""
        if not self.mux:
            return None
        try:
            return " | ".join("GPIO%d %s %s" % (n, self.mux.get_function(n).lower(),
                                                "hi" if self.mux.get_level(n) else "lo")
                              for n in self.cfg.pins[:2])
        except (GpioMuxError, OSError) as e:
            log.debug("khong doc duoc che do chan UART: %s", e)
            return None

    def check_uart_alt0(self):
        """Duong gpio dang dung: chan TX/RX phai o ALT4 (TXD4/RXD4 cua UART4, ban 5.20).

        Chan TX = gpio_in -> mo duoc cong nhung Pi KHONG PHAT duoc byte nao.
        Sua duoc ngay qua /dev/gpiomem (khong can them quyen root); doc lai van sai -> canh bao ro.
        """
        if not self.mux:
            log.info("gpio: khong doc duoc che do chan UART (khong mo duoc /dev/gpiomem)")
            return True
        tx, rx = self.cfg.pins.tx, self.cfg.pins.rx
        try:
            bad = [n for n in (tx, rx) if self.mux.get_function(n) != UART_ALT]
        except (GpioMuxError, OSError) as e:
            log.info("gpio: khong doc duoc che do chan UART: %s", e)
            return True
        if not bad:
            return True
        for n in bad:
            event(log, "UART_PIN", "gpio: GPIO%d khong o %s - Pi %s duoc qua %s",
                  n, UART_ALT, "khong phat" if n == tx else "khong nghe",
                  self.cfg.gpio_dev or "cong UART4", level=logging.ERROR)
        try:
            self.mux.uart_gpio_mode()          # thu sua ngay: /dev/gpiomem da mo, khong can root
        except (GpioMuxError, OSError) as e:
            event(log, "UART_PIN", "gpio: khong dat duoc %s cho GPIO%d/%d: %s",
                  UART_ALT, tx, rx, e, level=logging.ERROR)
            return False
        still = [n for n in (tx, rx) if self.mux.get_function(n) != UART_ALT]
        if still:
            event(log, "UART_PIN", "gpio: GPIO%s VAN khong o %s sau khi dat - duong gpio khong dung duoc",
                  ",".join(str(n) for n in still), UART_ALT, level=logging.ERROR)
            return False
        log.info("gpio: da dat lai %s cho GPIO%s (%s)", UART_ALT,
                 ",".join(str(n) for n in bad), self.uart_pins_text())
        return True

    def refresh_usb(self, initial=False):
        devs = sorted(glob.glob(self.cfg.usb_glob))
        dev = devs[0] if devs else None
        if dev == self.usb.dev:
            return
        if dev:
            event(log, "USB_IN", "Phat hien CP2102: %s -> %s", dev, os.path.realpath(dev),
                  level=logging.INFO if initial else logging.WARNING)
            self.usb.bad_until = 0.0
            self.usb.backoff = self.cfg.retry_min_s
            self.usb.detected_at = mono()
        else:
            event(log, "USB_OUT", "Mat CP2102 (cap USB bi rut?)", level=logging.WARNING)
            self.close_port(self.usb)
        self.usb.dev = dev

    def flash_dang_nap(self, now=None):
        """G4 (2026-11-28): co KHOA NAP thi KHONG mo lai cong - de esptool doc/ghi mot minh.

        Agvflash tu `systemctl stop agv-link` truoc khi nap, nhung cong khong chi mat theo cach do:
        `Agvlink restart`, mot lan `systemctl start` cua nguoi khac, hay chinh daemon mo lai cong
        sau khi mat thiet bi deu co the chen vao giua lan nap. Khoa la hang rao cho CA nhung duong do.
        Khoa mo coi (tien trinh nap chet, hoac qua 15 phut) duoc flashlock tu don -> khong treo mai.
        """
        dang, d = flashlock.dang_nap(self.flash_lock, logf=lambda s: event(log, "NAP", "%s", s))
        t = mono() if now is None else now
        if not dang:
            if self.flash_cho_tu:
                event(log, "NAP", "KHOA NAP da bien mat sau %.0f s - mo lai cong",
                      t - self.flash_cho_tu)
                self.flash_cho_tu = 0.0
            return False
        if not self.flash_cho_tu:
            self.flash_cho_tu = t
            self.flash_cho_log = 0.0
        if t - self.flash_cho_log >= 10.0:
            self.flash_cho_log = t
            event(log, "NAP", "DANG NAP - cho (%s): KHONG mo cong, khong gui gi toi ESP",
                  flashlock.mo_ta(d))
        return True

    def open_port(self, p):
        if p.port or not p.present() or mono() < p.bad_until and p.c["open_err"]:
            return
        if self.flash_dang_nap():       # G4: dang nap firmware -> cho, khong mo cong
            return
        if mono() < p.reopen_at:
            return
        # P1 (2026-11-14): hoan lan mo dau tien `open_delay_s` sau khi phat hien thiet bi. Mo ngay ~1 s sau
        # khi cp210x enumerate (luc Pi + ESP cung len nguon) de roi vao trang thai loi cua driver.
        if mono() - p.detected_at < self.cfg.open_delay_s:
            return
        try:
            s = serial.Serial()
            s.port = p.dev
            s.baudrate = self.cfg.baud
            s.timeout = 0
            s.write_timeout = 0.05
            s.exclusive = True
            # KHONG RESET ESP32 (mach auto-reset EN/IO0 cua DevKit):
            # Do thuc te: dat dtr=False, rts=False truoc open van RESET 5/5 lan, vi kernel bat
            # DTR+RTS luc open roi pyserial xoa DTR TRUOC, RTS SAU (2 ioctl) -> co luc DTR=0,RTS=1
            # -> EN bi keo xuong. Cach dung: de ca hai bat (khong reset), roi xoa CA HAI trong
            # MOT ioctl TIOCMBIC (do: 0/8 lan reset). Xem README muc "Da biet".
            s.open()
            if p is self.usb:
                fcntl.ioctl(s.fd, termios.TIOCMBIC, struct.pack("I", termios.TIOCM_DTR | termios.TIOCM_RTS))
                s._dtr_state = False
                s._rts_state = False
            raw_ok = make_raw(s.fd)
            if p.nudge_baud:
                # P2 bac 2: nhap baud 9600 -> baud that, buoc cp210x nap lai cau hinh cong
                try:
                    s.baudrate = 9600
                    s.baudrate = self.cfg.baud
                    log.info("%s: da nhap baud 9600 -> %d", p.name, self.cfg.baud)
                except (serial.SerialException, OSError) as e:
                    log.info("%s: khong nhap duoc baud: %s", p.name, e)
                p.nudge_baud = False
            s.reset_input_buffer()
            p.port = s
            p.opened_at = mono()
            p.sample = None
            p.lb = _LineBuf()
            p.c["open_err"] = 0
            # Giai doan on dinh: ESP co the dang khoi dong cung Pi -> du lieu rac. Trong settle_s:
            # xa bo dem, khong tinh loi, khong ghi LINK_DOWN/ERROR, chua chon duong nay.
            p.settle_until = mono() + self.cfg.settle_s
            p.settle_bytes = 0
            if not p.quiet_open:
                log.info("%s: da mo %s (raw, -echo: %s), xa bo dem %.0f s", p.name, p.dev,
                         "ok" if raw_ok else "KHONG XAC NHAN DUOC", self.cfg.settle_s)
                if p is self.gpio:
                    pins = self.uart_pins_text()
                    log.info("gpio: chan UART luc mo: %s%s", pins or "khong doc duoc (can root)",
                             "" if p is self.active or not self.usb.present() else
                             " (dang dung usb -> GPIO%d de INPUT la dung)" % self.cfg.pins.tx)
            p.quiet_open = False
        except (serial.SerialException, OSError) as e:
            p.c["open_err"] += 1
            if p.c["open_err"] == 1:
                fresh = mono() - p.detected_at < self.cfg.settle_s
                event(log, "INFO" if fresh else "ERROR", "%s: khong mo duoc %s: %s", p.name, p.dev, e,
                      level=logging.INFO if fresh else logging.ERROR)
            self._set_bad(p, "khong mo duoc cong", log_it=False)

    def end_settle(self, p, now):
        """Het giai doan on dinh: xa bo dem lan cuoi, bat dau nhan that."""
        p.settle_until = 0.0
        try:
            p.port.reset_input_buffer()
        except (serial.SerialException, OSError):
            pass
        p.lb = _LineBuf()
        p.rate_t0, p.rate_n = now, 0
        p.err_times.clear()
        log.info("%s: het giai doan on dinh, da bo %d byte", p.name, p.settle_bytes)
        self.log_boot_capture(p)

    def log_boot_capture(self, p):
        """Sau khi daemon tu reset ESP: ghi tom tat log khoi dong doc duoc (khong bo trang)."""
        if not p.boot_cap_until:
            return
        p.boot_cap_until = 0.0
        txt = p.boot_cap.decode("ascii", "replace")
        p.boot_cap = b""
        kind = esp_boot.classify_boot(txt)
        event(log, "ESP_RESET", "%s: sau khi tu reset ESP -> %s: %s", p.name, kind,
              esp_boot.boot_summary(txt),
              level=logging.ERROR if kind in esp_boot.RETRY_KINDS else logging.WARNING)

    def reopen_port(self, p):
        """Dong/mo lai cong (du lieu rac SAU giai doan on dinh). Mo lai se co giai doan on dinh moi."""
        if p is self.active:
            self.link_down("du lieu rac > baud, mo lai cong")   # -> recover_link() tu dong/mo lai
        else:
            self._cycle_port(p, quiet=True)

    def _cycle_port(self, p, quiet=False, nudge_baud=False):
        """Dong cong roi de open_port() mo lai sau 0.5 s (fd moi -> nap lai termios + baud)."""
        try:
            if p.port:
                p.port.close()
        except Exception:
            pass
        p.port = None
        p.rate_n = 0
        p.detected_at = -1e9           # khong hoan lai lan mo nay (P1 chi cho lan dau)
        p.reopen_at = mono() + 0.5
        p.quiet_open = quiet
        p.nudge_baud = nudge_baud
        self.reopens += 1

    def reset_esp(self, p):
        """Reset ESP co kiem soat: usb -> nhap RTS (nhu esptool hard_reset); gpio -> PI_EN (GPIO22).

        Giu IO0/PI_BOOT o HIGH -> ESP boot binh thuong, KHONG vao download mode. Duong gpio dung
        CHUNG ham agvlink/esp_boot.py voi ESP32_AGV/tools/flash_gpio.py (khong viet 2 ban).
        """
        if p is self.usb:
            if not p.port:
                return False
            try:
                p.port.dtr = False        # IO0 HIGH -> boot binh thuong
                p.port.rts = True         # EN LOW
                time.sleep(self.cfg.esp_reset_pulse_s)
                p.port.rts = False        # nha EN
                fcntl.ioctl(p.port.fd, termios.TIOCMBIC,
                            struct.pack("I", termios.TIOCM_DTR | termios.TIOCM_RTS))
                p.port._dtr_state = p.port._rts_state = False
                return True
            except (serial.SerialException, OSError) as e:
                event(log, "ERROR", "usb: khong reset duoc ESP qua RTS: %s", e, level=logging.ERROR)
                return False
        # Duong gpio (xe moi, header H50): ban 5.20 PI_EN = GPIO22, PI_BOOT = GPIO17, qua module
        # chuyen muc BSS138 (R52/R53 noi tat 0 om). So chan lay tu cfg.pins.
        # THAY DOI QUY TAC CO CHU DICH (nguoi dung yeu cau 2026-11-16): truoc day CHI
        # ESP32_AGV/tools/flash_gpio.py duoc cham 2 chan nay; nay daemon cung duoc, nhung CHI qua ham
        # reset dung chung agvlink/esp_boot.py (IO0 lai HIGH trong luc nhay EN - su co 10:23 ngay
        # 2026-11-16: nap xong ESP ket che do DOWNLOAD -> im lang).
        if not (self.mux and self.cfg.esp_reset_gpio):
            log.info("gpio: reset ESP qua PI_EN dang tat (esp_reset_gpio=no) - bo qua")
            return False
        # Duong usb dang chay thi chan TX (GPIO8) phai giu INPUT (khong tranh chap RX0 voi CP2102)
        # -> khong dong toi GPIO8/9; xong thi dat lai mux cho dung duong dang chay.
        set_uart = p is self.active or not self.usb.present()
        # en_hold_high: ra khoi `with` thi chan EN ve OUTPUT HIGH (khong ve INPUT).
        en_high = bool(self.cfg.en_hold_high) and not self.in_nghi()
        try:
            with self.mux.esp_boot_session(en_high=en_high) as sess:
                esp_boot.reset_pins(esp_boot.EspPins(sess), pulse_s=self.cfg.esp_reset_pulse_s,
                                    set_uart=set_uart, en_idle_high=en_high)
            self.en_held = self.en_held or en_high
            if set_uart:
                self.apply_mux(self.active)
            return True
        except (GpioMuxError, OSError, AttributeError) as e:
            event(log, "ERROR", "gpio: khong reset duoc ESP qua PI_EN/IO0: %s", e, level=logging.ERROR)
            return False

    def _trim_resets(self, now):
        """Bo cac moc reset ESP cu hon cua so dem (gioi han 3 lan / 10 phut)."""
        win = self.cfg.esp_reset_win_s
        while self.reset_times and now - self.reset_times[0] > win:
            self.reset_times.popleft()

    def recover_link(self, p, reason):
        """Thang bac tu phuc hoi sau khi do PROTO that bai (recover.py)."""
        cfg = self.cfg
        if not p.present():       # rut cap USB / tat duong gpio: khong co gi de phuc hoi
            return
        if self.in_nghi():
            # NGHI: ESP tat la binh thuong -> CHI mo lai cong. Khong nhap baud, khong reset ESP.
            self._cycle_port(p, quiet=True)
            return
        now = mono()
        self._trim_resets(now)
        saw_frame = (self.last_frame_mono is not None
                     and now - self.last_frame_mono <= cfg.esp_alive_s)
        act, why = recover.plan_recovery(
            p.fail_streak, self.ever_up, self.last_sta_mode, self.link_resets,
            now - self.last_reset, cfg.esp_reset_max, cfg.esp_reset_gap_s,
            cfg.esp_reset_enabled, resets_in_window=len(self.reset_times),
            max_in_window=cfg.esp_reset_win_max, window_s=cfg.esp_reset_win_s,
            saw_frame=saw_frame, sta_asks=self.sta_asks, min_sta_asks=cfg.esp_sta_asks)
        if p.sample is not None:
            log.info("%s: mau byte nhan duoc: %s", p.name, self._sample_text(p))
        if act == recover.ASK_STA:
            # Mo lai cong (fd moi) roi HOI trang thai: heartbeat() gui `$GET,<seq>,STA` ngay khi cong mo.
            # Tra loi hop le o BAT KY mode nao -> on_line() dat ever_up + last_frame_mono -> het duoc reset.
            self.sta_asks += 1
            self.ask_sta_pending = True
            log.info("%s: %s (%s)", p.name, why, reason)
            self._cycle_port(p)
            return
        if act == recover.RESET:
            event(log, "ESP_RESET", "%s: %s (%s)", p.name, why, reason, level=logging.WARNING)
            if self.reset_esp(p):
                self.link_resets += 1
                self.last_reset = mono()
                self.reset_times.append(self.last_reset)
                # Khong bo trang 2 s dau: ghi lai byte khoi dong de ghi tom tat vao log (2026-11-16)
                p.boot_cap_until = self.last_reset + esp_boot.BOOT_CAPTURE_S
                p.boot_cap = b""
                event(log, "ESP_RESET", "%s: da reset ESP lan %d (%d lan trong %.0f phut gan day)"
                      " - loc ve 0, can pose/POSE lai", p.name, self.link_resets,
                      len(self.reset_times), cfg.esp_reset_win_s / 60.0, level=logging.WARNING)
            self._cycle_port(p)
        else:
            log.info("%s: %s (%s)", p.name, why, reason)
            self._cycle_port(p, nudge_baud=(act == recover.BAUD))

    @staticmethod
    def _sample_text(p):
        """48 byte dau + ti le byte in duoc: 'sai baud' (rac deu) vs 'wedge' (im lang) nhan ra ngay."""
        b = p.sample or b""
        printable = sum(1 for x in b if 32 <= x < 127 or x in (9, 10, 13))
        return "%s (%d byte, %d%% in duoc)" % (b[:48].hex(" "), len(b),
                                               round(100.0 * printable / len(b)) if b else 0)

    def close_port(self, p):
        if p.port:
            try:
                p.port.close()
            except Exception:
                pass
            p.port = None
            log.info("%s: da dong cong", p.name)
        if p is self.active:
            self.link_down("dong cong / mat thiet bi")

    # ------------------------------------------------------------------ trang thai link
    def _set_bad(self, p, reason, log_it=True):
        now = mono()
        p.bad_until = now + p.backoff
        if log_it:
            log.info("%s: danh dau hong (%s), tham do lai sau %.0f s", p.name, reason, p.backoff)
        # P4 (2026-11-14): khi CHUA tung UP (vd khoi dong nguoi) khong de backoff leo len 30 s - phai
        # dat PROTO trong ~15 s. Chi noi tran sau khi da UP it nhat 1 lan.
        if self.in_nghi():
            cap = max(self.cfg.nghi_ping_s, self.cfg.retry_min_s)   # tham do nhe, deu nhip
        else:
            cap = self.cfg.retry_max_s if self.ever_up else self.cfg.retry_cold_max_s
        p.backoff = min(p.backoff * 2, cap)

    def link_down(self, reason):
        p = self.active
        if p is None:
            return
        if self.in_nghi() and self.state == "UP" and not self.nghi_down_logged:
            # NGHI: dung 1 dong (dong LINK_DOWN duoi bi cong giam log bo) - khong lap
            self.nghi_down_logged = True
            self.nghi_up_logged = False
            event(log, "PHIEN", "NGHI: mat ESP sau %.0f s - tat nguon ESP la binh thuong",
                  mono() - self.up_since, nghi=True)
        if self.state == "UP":
            dur = mono() - self.up_since
            event(log, "LINK_DOWN", "%s: MAT KET NOI sau %.1f s (%s)", p.name, dur, reason, level=logging.WARNING)
        else:
            event(log, "LINK_DOWN", "%s: tham do THAT BAI (%s)", p.name, reason, level=logging.WARNING)
        p.c["downs"] += 1
        p.fail_streak += 1
        self._set_bad(p, reason)
        self.active = None
        self.state = "DOWN"
        self.mode = None
        self.up_since = None
        self.outstanding = None
        self.recover_link(p, reason)    # P2: dong/mo lai cong -> nhap baud -> reset ESP

    def link_up(self, mode):
        p = self.active
        self.state = "UP"
        self.mode = mode
        self.up_since = mono()
        p.c["ups"] += 1
        p.backoff = self.cfg.retry_min_s
        p.fail_streak = 0
        self.ever_up = True
        self.sta_asks = 0           # UP lai -> dem "hoi GET,STA" ve 0 (E-13)
        self.ask_sta_pending = False
        self.nolink_logged = False
        if mode == "PROTO":
            self.ask_room()
        if self.in_nghi() and not self.nghi_up_logged:
            self.nghi_up_logged = True
            self.nghi_down_logged = False
            event(log, "PHIEN", "NGHI: co lai ESP (%s, %s)", p.name, mode, nghi=True)
        event(log, "LINK_UP", "%s: KET NOI OK, che do %s (%s)", p.name, mode, p.dev)

    def ask_room(self):
        """Firmware chi phat $EVT,ROOM sau $BOOT va khi duoc hoi: hoi ho cac chuong trinh noi vao."""
        self.room_left = ROOM_ASKS
        self.room_next = 0.0

    def switch_to(self, p):
        old = self.active
        if old is not None:
            # dang UP o duong kem uu tien -> chuyen sang duong uu tien hon
            if self.state == "UP":
                dur = mono() - self.up_since
                log.info("%s: roi duong sau %.1f s", old.name, dur)
            self.state = "DOWN"
        self.apply_mux(p)
        if p.port:
            try:
                p.port.reset_input_buffer()
            except Exception:
                pass
        p.lb = _LineBuf()
        self.switches += 1
        event(log, "SWITCH", "Chuyen duong: %s -> %s", old.name if old else "(khong)", p.name,
              level=logging.WARNING if self.switches > 1 else logging.INFO)
        self.active = p
        self.state = "PROBING"
        self.mode = None
        self.probe_start = mono()
        self.outstanding = None
        self.consec_to = 0
        self.next_ping = 0.0
        p.err_times.clear()
        p.probe_bad = p.probe_good = 0
        self.rx0_warned = False

    def select_path(self, now):
        def usable(p):
            return p.present() and p.port is not None

        def eligible(p):
            return usable(p) and now >= p.bad_until and not p.settling(now)

        def standby_alive(p):
            return now - p.last_rx < self.cfg.raw_alive_s

        # 1) co duong uu tien hon dang hoat dong? (vd cam lai USB)
        for p in self.paths:
            if p is self.active:
                break
            if eligible(p) and (self.active is None or p.bad_until == 0.0 or standby_alive(p)
                                or self.state != "UP"):
                self.switch_to(p)
                return
        if self.active is not None:
            return
        # 2) chua co duong nao: thu lai bat ky duong nao het han cho
        for p in self.paths:
            if eligible(p):
                self.switch_to(p)
                return
        if not self.nolink_logged and not any(usable(p) for p in self.paths):
            event(log, "NOLINK", "Khong co duong nao (USB: %s, GPIO: %s)",
                  "co" if self.usb.present() else "khong", "bat" if self.gpio.present() else "tat",
                  level=logging.WARNING)
            self.nolink_logged = True

    # ------------------------------------------------------------------ du lieu
    def _count_err(self, p, kind, now):
        p.c[kind] += 1
        p.err_times.append(now)
        w = self.cfg.error_window_s
        while p.err_times and now - p.err_times[0] > w:
            p.err_times.popleft()

    def on_line(self, p, line, now):
        res, f = protocol.parse(line)
        is_active = p is self.active
        forward = True
        if res == protocol.OK:
            p.last_rx = now
            p.probe_good += 1
            # Khung hop le = ESP DANG SONG (E-13): chan moi lan reset o bac 3 va dat ever_up.
            self.last_frame_mono = now
            if not self.ever_up:
                self.ever_up = True
                event(log, "ESP_ALIVE", "%s: nhan duoc khung hop le tu ESP (%s) -> ESP dang song, "
                      "KHONG reset no nua trong lan chay nay", p.name, line[:40].decode("ascii", "replace"))
            # Trang thai nav cuoi cung (de biet co duoc reset ESP hay khong - recover.py)
            if f[0] == "STA" and len(f) >= 3:
                self.last_sta_mode = f[2]
            if f[0] in ("ACK", "NAK") and len(f) >= 3 and f[2] == "PING":
                try:
                    s = int(f[1])
                except ValueError:
                    s = -1
                if self.cfg.seq_min <= s <= self.cfg.seq_max:
                    forward = False
                    if is_active and self.outstanding and self.outstanding[0] == s:
                        self.last_rtt_ms = (now - self.outstanding[1]) * 1000
                        self.outstanding = None
                        self.consec_to = 0
                        if self.state == "PROBING" or self.mode == "RAW":
                            if self.mode == "RAW":
                                event(log, "LINK_UP", "%s: phat hien giao thuc -> che do PROTO", p.name)
                                self.mode = "PROTO"
                                self.ask_room()
                            else:
                                self.link_up("PROTO")
            if f[0] in ("ACK", "NAK") and len(f) >= 3 and f[2] == "GET" and f[1] in self.room_seqs:
                self.room_seqs.discard(f[1])
                forward = False
                if f[0] == "NAK":
                    self.room_left = 0      # firmware cu khong biet GET,ROOM (van tu nhac 5 s)
            if f[0] == "EVT" and len(f) >= 3 and f[2] == "ROOM":
                self.room_left = 0
        elif res in (protocol.BAD_CS, protocol.BAD_FMT):
            p.probe_bad += 1
            self._count_err(p, "cs_err" if res == protocol.BAD_CS else "frame_err", now)
            if is_active and p.c["cs_err"] + p.c["frame_err"] <= 5:
                log.info("%s: %s: %r", p.name, res, line[:60])
        else:  # NOT_FRAME: firmware cu, ROM bootloader...
            if protocol.is_valid_raw(line):
                if self.mode != "PROTO":
                    p.last_rx = now
                txt = line.decode("ascii", "replace")
                if is_active and ("rst:0x" in txt or txt.startswith("ets ")):
                    self.esp_resets += 1
                    event(log, "ESP_RESET", "%s: ESP32 vua reset: %s", p.name, txt.strip()[:80],
                          level=logging.WARNING)
            else:
                p.probe_bad += 1
                self._count_err(p, "frame_err", now)
        p.c["rx_lines"] += 1
        if is_active and forward:
            self.hub.broadcast(line)

    def read_port(self, p, now):
        try:
            data = p.port.read(p.port.in_waiting or 1)
        except (serial.SerialException, OSError) as e:
            if p.settling(now):
                log.info("%s: loi doc cong trong giai doan on dinh: %s", p.name, e)
            else:
                event(log, "ERROR", "%s: loi doc cong: %s", p.name, e, level=logging.ERROR)
            self.close_port(p)
            if p is self.usb:
                self.refresh_usb()
            return
        if p.settling(now):
            # Giai doan on dinh: bo du lieu, xa bo dem, khong tinh loi.
            # Nhung neu daemon vua TU reset ESP thi GIU LAI de ghi tom tat log khoi dong (2026-11-16).
            if data and now < p.boot_cap_until and len(p.boot_cap) < 1024:
                p.boot_cap += data[:1024 - len(p.boot_cap)]
            p.settle_bytes += len(data)
            try:
                p.port.reset_input_buffer()
            except (serial.SerialException, OSError):
                pass
            return
        # P5 (2026-11-14): giu 48 byte dau sau giai doan on dinh -> khi do that bai thi log dang rac
        if p.sample is None and data:
            p.sample = data[:48]
        # Chan "con du lieu don dap" (README: Da biet): nhan nhanh hon kha nang vat ly cua baud
        if now - p.rate_t0 >= 1.0:
            p.rate_t0, p.rate_n = now, 0
        p.rate_n += len(data)
        if p.rate_n > 1.5 * self.cfg.baud / 10:
            p.c["overrate"] += 1
            if p.c["overrate"] <= 3 or p.c["overrate"] % 100 == 0:
                event(log, "ERROR", "%s: nhan %d byte/s > gioi han vat ly %d baud -> bo dem (lan %d)",
                      p.name, p.rate_n, self.cfg.baud, p.c["overrate"], level=logging.ERROR)
            # reset_input_buffer KHONG dung duoc con nay; dong/mo lai cong thi het (do thuc te)
            self._count_err(p, "frame_err", now)
            self.reopen_port(p)
            return
        for line in p.lb.feed(data):
            self.on_line(p, line, now)

    def send(self, data):
        p = self.active
        try:
            p.port.write(data)
            p.c["tx_lines"] += 1
            return True
        except serial.SerialTimeoutException:
            self._count_err(p, "tx_err", mono())
        except (serial.SerialException, OSError) as e:
            event(log, "ERROR", "%s: loi ghi cong: %s", p.name, e, level=logging.ERROR)
            self.close_port(p)
        return False

    def heartbeat(self, now):
        p = self.active
        if p is None or p.port is None:
            return
        cfg = self.cfg
        if self.outstanding and now - self.outstanding[1] > cfg.ack_timeout_s:
            self.outstanding = None
            self.consec_to += 1
            if self.mode == "PROTO":
                p.c["timeouts"] += 1
        # Hoi trang thai truoc khi duoc phep reset ESP (E-13): KHONG doi nhip PING, khong doi watchdog
        # lenh 500 ms cua ESP. `GET,STA` dung chinh dai seq cua agv-link (60000..65535).
        if self.ask_sta_pending and cfg.mode != "raw":
            self.ask_sta_pending = False
            self.seq = self.seq + 1 if self.seq < cfg.seq_max else cfg.seq_min
            if self.send(protocol.build("GET", self.seq, "STA")):
                log.info("%s: da hoi $GET;%d;STA (lan %d/%d) - cho khung tra loi truoc khi reset ESP",
                         p.name, self.seq, self.sta_asks, cfg.esp_sta_asks)
        if self.room_left and self.mode == "PROTO" and now >= self.room_next:
            self.room_left -= 1
            self.room_next = now + ROOM_RETRY_S
            self.seq = self.seq + 1 if self.seq < cfg.seq_max else cfg.seq_min
            if len(self.room_seqs) >= 16:
                self.room_seqs.clear()
            self.room_seqs.add(str(self.seq))
            self.send(protocol.build("GET", self.seq, "ROOM"))
        if now >= self.next_ping and cfg.mode != "raw":
            self.seq = self.seq + 1 if self.seq < cfg.seq_max else cfg.seq_min
            if self.send(protocol.build("PING", self.seq)):
                self.outstanding = (self.seq, now)
            self.next_ping = now + self.ping_period()

    def evaluate(self, now):
        p = self.active
        if p is None:
            return
        cfg = self.cfg
        if not self.rx0_warned and rx0_contention(p.name, self.mode, p.probe_good, self.consec_to,
                                                  cfg.max_timeouts, self.usb.present()):
            self.rx0_warned = True
            event(log, "RX0_BUSY", "gpio: nhan duoc %d khung hop le tu ESP nhung %d $PING lien tiep "
                  "khong co ACK, trong khi CP2102 (%s) VAN CAM -> TXD cua CP2102 dang lan RX0. "
                  "Rut cap USB (hoac tat nguon bo CP2102) roi thu lai.",
                  p.probe_good, self.consec_to, self.usb.dev, level=logging.WARNING)
        # P6: an han `err_grace_s` sau khi mo cong - khong tu danh hong vi rac con lai cua lan truoc
        if len(p.err_times) >= cfg.max_errors and now - p.opened_at > cfg.err_grace_s:
            self.link_down("%d loi checksum/khung trong %.0f s" % (len(p.err_times), cfg.error_window_s))
            return
        if self.state == "PROBING":
            # P3: 100 % dong rac (sai baud / cong kẹt) -> vao thang bac phuc hoi ngay, khong cho het 2,5 s
            if p.probe_good == 0 and p.probe_bad >= cfg.garbage_min_lines:
                self.link_down("%d/%d dong khong hop le (100%% rac)" % (p.probe_bad, p.probe_bad))
                return
            if cfg.mode != "proto" and p.last_rx >= self.probe_start:
                self.link_up("RAW")
            elif now - self.probe_start > max(cfg.raw_alive_s, cfg.max_timeouts * self.ping_period()):
                self.link_down("khong co ACK / du lieu hop le trong %.1f s" % (now - self.probe_start))
        elif self.state == "UP":
            if self.mode == "PROTO" and self.consec_to >= cfg.max_timeouts:
                self.link_down("%d PING lien tiep khong co ACK" % self.consec_to)
            elif self.mode == "RAW" and now - p.last_rx > cfg.raw_alive_s:
                self.link_down("khong nhan byte hop le trong %.1f s" % cfg.raw_alive_s)

    # ------------------------------------------------------------------ trang thai ra file
    def status_dict(self, now):
        def pd(p):
            return {
                "dev": p.dev, "open": p.port is not None,
                "rx_alive": p.port is not None and now - p.last_rx < self.cfg.raw_alive_s,
                "bad_for_s": round(max(0.0, p.bad_until - now), 1),
                "fail_streak": p.fail_streak,
                "settle_s": round(max(0.0, p.settle_until - now), 1) if p.port else 0.0,
                "counters": dict(p.c),
            }
        return {
            # updated_mono: CLI so voi time.monotonic() cua no (cung dong ho he thong, khong nhay)
            "pid": os.getpid(), "updated_mono": now, "updated_wall": time.time(),
            "run_s": round(now - self.started, 1),
            "time_synced": bool(self.clock.synced),
            "active": self.active.name if self.active else None,
            "state": self.state, "mode": self.mode,
            "up_s": round(now - self.up_since, 1) if self.up_since is not None else None,
            "rtt_ms": round(self.last_rtt_ms, 1) if self.last_rtt_ms is not None else None,
            "switches": self.switches, "esp_resets": self.esp_resets,
            "ever_up": self.ever_up, "last_sta_mode": self.last_sta_mode,
            "sta_asks": self.sta_asks,
            "esp_alive": (self.last_frame_mono is not None
                          and mono() - self.last_frame_mono <= self.cfg.esp_alive_s),
            "reopens": self.reopens, "link_resets": self.link_resets,
            "gpio_enabled": self.gpio_enabled, "rx0_busy": self.rx0_warned,
            "phien": dict(self.phien, auto=bool(self.cfg.phien_auto),
                          auto_nghi_phut=self.cfg.auto_nghi_phut,
                          mat_esp_s=round(0.0 if self.proto_lost_since is None
                                          else now - self.proto_lost_since, 1)),
            "uart_pins": self.uart_pins_text(),
            "clients": self.hub.n_clients(), "dropped_tx": self.hub.dropped_tx,
            "sock": self.cfg.sock_path, "pty": self.cfg.pty_link,
            "paths": {"usb": pd(self.usb), "gpio": pd(self.gpio)},
        }

    def write_status(self, now):
        tmp = self.cfg.status_file + ".tmp"
        with open(tmp, "w") as f:
            json.dump(self.status_dict(now), f)
        os.replace(tmp, self.cfg.status_file)

    # ------------------------------------------------------------------ vong lap chinh
    def run(self):
        try:
            self.setup()
        except BaseException:
            # setup() loi sau khi da lai chan EN HIGH -> phai tra chan ve INPUT (atexit cung lam,
            # day la lop bao ve thu hai cho truong hop finally cua vong lap khong chay).
            self.release_en_pin()
            raise
        _sd_notify("READY=1")
        t_usb = t_status = t_wd = t_pty = t_clock = t_phien = -1e9
        try:
            while self.running:
                now = mono()
                if now - t_usb >= self.cfg.usb_poll_s:
                    t_usb = now
                    self.refresh_usb()
                if now - t_pty >= 0.2:
                    t_pty = now
                    self.hub.poll_pty()
                for p in self.paths:
                    self.open_port(p)
                    if p.port and p.settle_until and not p.settling(now):
                        self.end_settle(p, now)
                if now - t_phien >= 1.0:
                    t_phien = now
                    self.tick_phien(now)
                if now - t_clock >= 1.0:
                    t_clock = now
                    for tag, lvl, msg in self.clock.poll():
                        event(log, tag, "%s", msg, level=getattr(logging, lvl))
                self.select_path(now)
                self.heartbeat(now)

                ports = [p for p in self.paths if p.port]
                rl = [p.port for p in ports] + self.hub.rfds()
                try:
                    r, w, _ = select.select(rl, self.hub.wfds(), [], 0.02)
                except (OSError, ValueError):
                    r, w = [], []
                now = mono()
                for p in ports:
                    if p.port is not None and p.port in r:
                        self.read_port(p, now)
                port_ids = {id(p.port) for p in ports}
                for fd in r:
                    if id(fd) in port_ids:
                        continue
                    for line in self.hub.handle_readable(fd):
                        if self.state == "UP" and self.active and self.active.port:
                            self.send(line if line.endswith(b"\n") else line + b"\n")
                        else:
                            self.hub.dropped_tx += 1
                if self.hub.new_client:
                    self.hub.new_client = False
                    self.ask_room()
                for c in w:
                    self.hub.handle_writable(c)
                self.evaluate(now)

                if now - t_status >= 0.5:
                    t_status = now
                    try:
                        self.write_status(now)
                    except OSError as e:
                        log.error("khong ghi duoc status: %s", e)
                if now - t_wd >= 2.0:
                    t_wd = now
                    _sd_notify("WATCHDOG=1\nSTATUS=%s %s %s" % (
                        self.active.name if self.active else "-", self.state, self.mode or ""))
        finally:
            # Co y KHONG tra chan TX ve ALT4: khi dang dung usb, Pi TXD (ALT4, idle HIGH) tranh chap
            # voi TXD cua CP2102 tren ESP_RX0. Ghi ro che do chan de lan sau khong phai doan:
            # "GPIO8 = gpio_in sau khi dung agv-link" la BINH THUONG (xem docs/G3_GPIO_UART.md).
            self.release_en_pin()       # chan EN ve INPUT (khi en_hold_high dang bat)
            event(log, "STOP", "agv-link dung (chan UART de lai: %s)",
                  self.uart_pins_text() or "khong doc duoc")
            self.active = None
            for p in self.paths:
                self.close_port(p)
            self.hub.close()
            try:
                os.unlink(self.cfg.status_file)
            except OSError:
                pass
