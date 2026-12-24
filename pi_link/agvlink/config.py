"""Doc cau hinh tu pi_link/config.ini (co gia tri mac dinh)."""

import configparser
import os

from . import gpiomux
from . import uartdev

PKG_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_INI = os.path.join(os.path.dirname(PKG_DIR), "config.ini")

DEFAULTS = {
    "link": {
        "baud": "115200",
        "usb_glob": "/dev/serial/by-id/*CP210*",
        # --- cong UART cua duong GPIO (ban 5.20: UART4 tren GPIO8/9, khong con ttyAMA0/GPIO14-15) ---
        # "auto" = tu do /dev/ttyAMA* theo nut device-tree `gpio_uart_node` (xem agvlink/uartdev.py).
        # KHONG viet cung ten /dev: so N cua ttyAMAN do thu tu probe cua kernel quyet dinh.
        "gpio_dev": "auto",
        "gpio_uart_node": uartdev.UART4_NODE,   # serial@7e201800 = UART4 cua BCM2711
        # --- chan Pi cua duong GPIO (ban 5.20). Chi duoc dung chan trong gpiomux.SAFE_PINS ---
        "pin_uart_tx": str(gpiomux.DEFAULT_PINS.tx),     # GPIO8,  header 24, UART4 TXD4 (ALT4)
        "pin_uart_rx": str(gpiomux.DEFAULT_PINS.rx),     # GPIO9,  header 21, UART4 RXD4 (ALT4)
        "pin_esp_en": str(gpiomux.DEFAULT_PINS.en),      # GPIO22, header 15, PI_EN   -> ESP EN
        "pin_esp_boot": str(gpiomux.DEFAULT_PINS.boot),  # GPIO17, header 11, PI_BOOT -> ESP IO0
        "gpio_path": "auto",          # auto | on | off  (xe cu chi co USB -> off)
        "prefer": "usb",              # usb | gpio
        "mode": "auto",               # auto | proto | raw
        "heartbeat_ms": "200",
        "ack_timeout_ms": "200",
        "raw_alive_s": "1.0",
        "max_timeouts": "3",
        "max_errors": "20",
        "error_window_s": "10",
        "retry_min_s": "2",
        "retry_max_s": "30",
        "usb_poll_s": "0.5",
        "settle_s": "2",              # sau khi mo cong / phat hien USB: xa bo dem, khong tinh loi
        # --- tu phuc hoi khoi dong nguoi (2026-11-14, xem recover.py) ---
        "open_delay_s": "2.0",        # P1: hoan lan mo dau tien sau khi phat hien thiet bi
        "retry_cold_max_s": "3",      # P4: tran backoff khi CHUA tung UP (sau khi UP: retry_max_s)
        "garbage_min_lines": "10",    # P3: so dong rac lien tiep (0 dong hop le) -> phuc hoi ngay
        "err_grace_s": "2.0",         # P6: an han loi sau khi mo cong
        "esp_reset_enabled": "yes",   # cho phep daemon tu reset ESP (bac 3)
        "esp_reset_gpio": "no",       # reset qua PI_EN/GPIO23 + IO0/GPIO24 (xe moi, H50) - xem esp_boot.py
        "esp_reset_pulse_s": "0.1",   # do rong xung EN LOW
        "esp_reset_gap_s": "60",      # khoang cach toi thieu giua 2 lan reset
        "esp_reset_max": "5",         # so lan reset toi da moi lan chay daemon
        "esp_reset_win_max": "3",     # toi da bay nhieu lan reset trong esp_reset_win_s (0 = khong gioi han)
        "esp_reset_win_s": "600",     # do dai cua so dem (2026-11-16: 3 lan / 10 phut)
        # --- Hang rao "ESP con song" truoc moi lan reset (E-13, nguoi dung duyet 2026-11-22) ---
        "esp_alive_s": "5.0",         # nhan duoc khung hop le trong bay nhieu giay = ESP SONG -> khong reset
        "esp_sta_asks": "3",          # so lan hoi `$GET,<seq>,STA` phai im lang truoc khi duoc reset
        # --- phien chay xe (2026-11-15, xem phien.py) ---
        "phien_auto": "yes",          # cho phep daemon tu chuyen CHAY_XE <-> NGHI
        "auto_nghi_phut": "30",       # CHAY_XE ma mat ESP lien tuc qua bay nhieu phut -> NGHI
        "nghi_ping_s": "10",          # NGHI: tham do nhe - mo cong + PING moi bay nhieu giay
        "seq_min": "60000",           # dai seq rieng cua agv-link; chuong trinh khac dung 0..59999
        "seq_max": "65535",
        "float_boot_pins": "yes",
        # 2026-11-19: GPIO23 (ESP_EN) bi ro ~31 kom xuong GND -> lai OUTPUT HIGH suot luc chay,
        # tra ve INPUT khi dung. Xem agvlink/esp_boot.py.
        # MAC DINH TRONG CODE = "no" (hanh vi cu, an toan cho moi bo): chi `config.ini` cua XE MOI
        # dang bi ro moi dat "yes" (nguoi dung yeu cau 2026-11-19).
        "en_hold_high": "no",
        # Baud cua esptool khi NAP qua duong GPIO (ESP32_AGV/tools/flash_gpio.py). 0 = dung mac dinh
        # cua chinh cong cu nap (`flash_gpio.BAUD_NAP_MAC_DINH`), do bang `tools/baud_soak.py`.
        # Dat so khac 0 o day de ghi de ma khong phai sua code; `--baud <n>` ghi de tiep tren dong lenh.
        # KHONG lien quan `baud` o tren (baud cua agv-link luc CHAY, luon 115200).
        "flash_baud": "0",
    },
    "paths": {
        "run_dir": "~/agv_link",
        "log_file": "~/agv_logs/link.log",
        "log_max_bytes": "1000000",
        "log_backups": "5",
        "seen_file": "~/.local/state/agvlink/seen",
    },
}


class Config:
    def __init__(self, path=None):
        cp = configparser.ConfigParser()
        cp.read_dict(DEFAULTS)
        self.path = path or os.environ.get("AGVLINK_CONFIG", DEFAULT_INI)
        cp.read(self.path)
        L, P = cp["link"], cp["paths"]
        self.baud = L.getint("baud")
        # 0 = "khong ghi de" -> flash_gpio dung mac dinh cua chinh no (xem DEFAULTS["link"]["flash_baud"]).
        self.flash_baud = L.getint("flash_baud") or 0
        self.usb_glob = L.get("usb_glob")
        # Chan Pi cua duong GPIO: check_pins() TU CHOI moi chan ngoai gpiomux.SAFE_PINS
        # ({8, 9, 17, 22}) - nen config.ini khong the keo lai 4 chan cu 14/15/23/24 da bo.
        self.pins = gpiomux.check_pins((L.getint("pin_uart_tx"), L.getint("pin_uart_rx"),
                                        L.getint("pin_esp_en"), L.getint("pin_esp_boot")))
        # Cong UART cua duong GPIO. "auto" -> do theo of_node; `gpio_dev` giu nguyen gia tri tho
        # (de log / chan doan), `gpio_dev_path` la duong dan da giai (None = khong thay cong).
        self.gpio_dev_raw = L.get("gpio_dev")
        self.gpio_uart_node = L.get("gpio_uart_node")
        self.gpio_dev, self.gpio_dev_why = uartdev.resolve(self.gpio_dev_raw, self.gpio_uart_node)
        self.gpio_path = L.get("gpio_path").lower()
        self.prefer = L.get("prefer").lower()
        self.mode = L.get("mode").lower()
        self.heartbeat_s = L.getint("heartbeat_ms") / 1000.0
        self.ack_timeout_s = L.getint("ack_timeout_ms") / 1000.0
        self.raw_alive_s = L.getfloat("raw_alive_s")
        self.max_timeouts = L.getint("max_timeouts")
        self.max_errors = L.getint("max_errors")
        self.error_window_s = L.getfloat("error_window_s")
        self.retry_min_s = L.getfloat("retry_min_s")
        self.retry_max_s = L.getfloat("retry_max_s")
        self.usb_poll_s = L.getfloat("usb_poll_s")
        self.settle_s = L.getfloat("settle_s")
        self.open_delay_s = L.getfloat("open_delay_s")
        self.retry_cold_max_s = L.getfloat("retry_cold_max_s")
        self.garbage_min_lines = L.getint("garbage_min_lines")
        self.err_grace_s = L.getfloat("err_grace_s")
        self.esp_reset_enabled = L.getboolean("esp_reset_enabled")
        self.esp_reset_gpio = L.getboolean("esp_reset_gpio")
        self.esp_reset_pulse_s = L.getfloat("esp_reset_pulse_s")
        self.esp_reset_gap_s = L.getfloat("esp_reset_gap_s")
        self.esp_reset_max = L.getint("esp_reset_max")
        self.esp_reset_win_max = L.getint("esp_reset_win_max")
        self.esp_reset_win_s = L.getfloat("esp_reset_win_s")
        self.esp_alive_s = L.getfloat("esp_alive_s")
        self.esp_sta_asks = L.getint("esp_sta_asks")
        self.phien_auto = L.getboolean("phien_auto")
        self.auto_nghi_phut = L.getfloat("auto_nghi_phut")
        self.auto_nghi_s = self.auto_nghi_phut * 60.0
        self.nghi_ping_s = L.getfloat("nghi_ping_s")
        self.seq_min = L.getint("seq_min")
        self.seq_max = L.getint("seq_max")
        self.float_boot_pins = L.getboolean("float_boot_pins")
        self.en_hold_high = L.getboolean("en_hold_high")
        ex = os.path.expanduser
        self.run_dir = ex(P.get("run_dir"))
        self.log_file = ex(P.get("log_file"))
        self.log_max_bytes = P.getint("log_max_bytes")
        self.log_backups = P.getint("log_backups")
        self.seen_file = ex(P.get("seen_file"))
        self.status_file = os.path.join(self.run_dir, "status.json")
        self.sock_path = os.path.join(self.run_dir, "esp.sock")
        self.pty_link = os.path.join(self.run_dir, "esp")
        self.phien_file = os.path.join(self.run_dir, "phien.json")
