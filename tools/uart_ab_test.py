#!/usr/bin/env python3
"""uart_ab_test.py - Bai thu UART THO Pi <-> ESP32 qua header H60/H50 (xe moi).

Cap voi firmware env `new_t00_uart_ab`: ESP gui 'a-z' moi 1 s, Pi gui 'A-Z' moi 1 s.
Muc dich: tach loi DUONG DAY (GPIO8/9 + module chuyen muc, R50/R51, cap) khoi loi giao thuc agv-link.

Chay duoc CA KHI ESP dang nap FIRMWARE CHINH: firmware chinh coi "ABCDEFGHIJKLMNOPQRSTUVWXYZ" la
lenh la va tra khung `$LOG,<ms>,lenh khong hop le: ABCDEFGHIJKLMNOPQRSTUVWXYZ (...)*CS` (firmware <= 1.5.0:
`lenh la: ...`; nhan ca hai). Moi dong nhu vay
(checksum XOR hop le) = 1 lan THONG CA HAI CHIEU Pi -> ESP -> Pi.

    tools/uart_ab_test.py                          # cong UART4 (tu do), 20 s
    tools/uart_ab_test.py --seconds 30
    tools/uart_ab_test.py --port /dev/ttyUSB0      # so sanh qua CP2102

Script KHONG sudo, KHONG restart agv-link, KHONG nap code, KHONG lai chan EN / IO0 (de tha noi).
Tu choi chay neu agv-link dang active (chi dich vu do duoc mo cong serial).
"""

import os
import sys
_PI_LINK = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "pi_link")
if _PI_LINK not in sys.path:
    sys.path.insert(0, _PI_LINK)
from agvlink.help_fmt import make_parser  # noqa: E402

import argparse
import subprocess
import sys
import time

AZ_UP = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
AZ_LOW = "abcdefghijklmnopqrstuvwxyz"
# Bon chan cua lien ket lay tu pi_link/config.ini trong gpio_prepare() (ban 5.20: 8/9/17/22).

# Firmware chinh tra lai nguyen van lenh la -> dau hieu echo di tron mot vong Pi -> ESP -> Pi.
ECHO_MAIN_MARKS = ("lenh khong hop le: " + AZ_UP, "lenh la: " + AZ_UP)   # 1.5.2 / ban cu

# Loai dong doc duoc tu ESP
K_AZ = "az"               # firmware new_t00_uart_ab: dong chua 'a-z'
K_OK = "ok"               # firmware new_t00_uart_ab: 'NHAN A-Z OK'
K_BAD = "bad"             # firmware new_t00_uart_ab: 'NHAN SAI' (nhan meo)
K_ECHO_MAIN = "echo_main"  # firmware CHINH: khung $LOG hop le, chua mot ECHO_MAIN_MARKS
K_OTHER = "other"         # BOOT / log / rac / khung sai checksum


def frame_ok(line):
    """True neu `line` la khung `$<body>*CS` voi checksum XOR hop le (giong protocol.py)."""
    line = line.strip()
    if not line.startswith("$"):
        return False
    star = line.rfind("*")
    if star < 0 or len(line) - star != 3:
        return False
    body = line[1:star]
    try:
        cs = int(line[star + 1:], 16)
        raw = body.encode("ascii")
    except (ValueError, UnicodeEncodeError):
        return False
    x = 0
    for b in raw:
        x ^= b
    return x == cs


def classify_line(line):
    """Phan loai 1 dong ESP -> Pi. Giu nguyen cach dem cua ban test (a-z / OK / SAI) truoc."""
    if AZ_LOW in line:
        return K_AZ
    if "NHAN A-Z OK" in line:
        return K_OK
    if "NHAN SAI" in line:
        return K_BAD
    if any(m in line for m in ECHO_MAIN_MARKS) and frame_ok(line):
        return K_ECHO_MAIN
    return K_OTHER


def die(msg):
    print("LOI: %s" % msg, file=sys.stderr)
    sys.exit(1)


def link_active():
    r = subprocess.run(["systemctl", "is-active", "agv-link"], capture_output=True, text=True)
    return r.stdout.strip() == "active"


def gpio_prepare(want_alt):
    """In che do 4 chan; dat chan TX = ALT4 neu can; chan EN/IO0 = INPUT khong pull."""
    sys.path.insert(0, _PI_LINK)
    try:
        from agvlink.config import Config
        from agvlink.gpiomux import GpioMux, UART_ALT
    except Exception as e:
        print("  khong mo duoc gpiomux (%r) -> bo qua phan GPIO" % (e,))
        return
    try:
        cfg = Config()
        mux = GpioMux(pins=cfg.pins)
    except Exception as e:
        print("  khong mo duoc /dev/gpiomem (%r) -> bo qua phan GPIO" % (e,))
        return
    pins = cfg.pins
    try:
        print("  truoc: " + ", ".join("GPIO%d=%s" % (p, mux.describe(p)) for p in pins))
        if want_alt:
            ftx = mux.get_function(pins.tx)
            if ftx != UART_ALT:
                print("  GPIO%d dang %s (KHONG phai %s) -> dat %s (TXD4)"
                      % (pins.tx, ftx, UART_ALT, UART_ALT))
                mux.uart_gpio_mode()
            else:
                print("  GPIO%d da la %s" % (pins.tx, UART_ALT))
        mux.float_boot_pins()      # chan EN/IO0: INPUT, khong doi pull
        print("  sau:   " + ", ".join("GPIO%d=%s" % (p, mux.describe(p)) for p in pins))
    finally:
        mux.close()


def main():
    ap = make_parser(
        "uart_ab_test.py", "Thu UART tho a-z / A-Z giua Pi va ESP32",
        dung=["python3 tools/uart_ab_test.py [tuy chon]"],
        vi_du=[("... --seconds 10", "chay 10 giay")],
        luu_y=["Phai dung agv-link truoc (hai ben khong cung mo 1 cong)."],
        xem_them=["docs/G3_GPIO_UART.md"])
    ap.add_argument("--port", default=None,
                    help="mac dinh: cong UART4 tu do theo of_node serial@7e201800"),
    ap.add_argument("--baud", type=int, default=115200)
    ap.add_argument("--seconds", type=float, default=20.0)
    ap.add_argument("--period", type=float, default=1.0, help="chu ky gui A-Z (s)")
    args = ap.parse_args()

    if link_active():
        die("agv-link dang chay (chi dich vu do duoc mo cong).\n"
            "     Dung truoc:  sudo systemctl stop agv-link\n"
            "     Xong roi:    sudo systemctl start agv-link")

    try:
        import serial
    except ImportError:
        die("thieu pyserial: python3 -m pip install --user pyserial")

    print("== Chan GPIO ==")
    if not args.port:
        sys.path.insert(0, _PI_LINK)
        try:
            from agvlink.config import Config
            args.port = Config().gpio_dev
        except Exception as e:
            die("khong doc duoc pi_link/config.ini de tim cong UART4: %r" % (e,))
        if not args.port:
            die("khong tim duoc cong UART4 (thieu dtoverlay=uart4 / chua reboot?)."
                " Dua cong bang tay:  --port /dev/ttyAMAn")
    gpio_prepare(want_alt=True)

    print("== Mo cong %s @ %d 8N1, chay %.0f s ==" % (args.port, args.baud, args.seconds))
    try:
        ser = serial.Serial(args.port, args.baud, bytesize=8, parity="N", stopbits=1, timeout=0.1)
    except Exception as e:
        die("khong mo duoc %s: %r" % (args.port, e))

    n = {K_AZ: 0, K_OK: 0, K_BAD: 0, K_ECHO_MAIN: 0, K_OTHER: 0}
    n_tx = 0
    main_fw_said = False
    buf = bytearray()
    t0 = time.monotonic()
    next_tx = t0
    try:
        while time.monotonic() - t0 < args.seconds:
            now = time.monotonic()
            if now >= next_tx:
                next_tx += args.period
                ser.write((AZ_UP + "\n").encode())
                ser.flush()
                n_tx += 1
                print("[%6.2f] Pi -> ESP: %s (lan %d)" % (now - t0, AZ_UP, n_tx))
            data = ser.read(256)
            if data:
                buf += data
                while b"\n" in buf or b"\r" in buf:
                    i = min((buf.index(c) for c in (b"\n", b"\r") if c in buf))
                    line = bytes(buf[:i]).decode("utf-8", "replace").strip()
                    del buf[:i + 1]
                    if not line:
                        continue
                    print("[%6.2f] ESP -> Pi: %s" % (time.monotonic() - t0, line))
                    kind = classify_line(line)
                    n[kind] += 1
                    if kind == K_ECHO_MAIN and not main_fw_said:
                        main_fw_said = True
                        print("           ^ ESP dang chay firmware chinh (khong phai new_t00_uart_ab):"
                              " dong nay = THONG CA HAI CHIEU")
    except KeyboardInterrupt:
        print("\n(Ctrl+C)")
    finally:
        ser.close()

    exp = int(args.seconds / args.period)
    n_echo = n[K_ECHO_MAIN]
    up = bool(n[K_OK] or n_echo)          # chieu Pi -> ESP
    down = bool(n[K_AZ] or n_echo)        # chieu ESP -> Pi
    print("\n==== TONG KET (%s, %.0f s) ====" % (args.port, args.seconds))
    print("  ESP -> Pi : %d dong a-z   (ky vong ~%d)   -> huong ESP_TX0 -> R51 -> HV2/LV2 -> PI_RX (GPIO9)"
          % (n[K_AZ], exp))
    print("  Pi  -> ESP: %d dong OK    (da gui %d)     -> huong PI_TX (GPIO8) -> LV1/HV1 -> R50 -> ESP_RX0"
          % (n[K_OK], n_tx))
    print("  Dong 'NHAN SAI' (ESP nhan meo): %d" % n[K_BAD])
    print("  Dong khac (BOOT/START/log):     %d" % n[K_OTHER])
    if n_echo:
        print("  ESP dang chay firmware chinh: %d dong $LOG tra lai A-Z (da gui %d)"
              " -> moi dong = 1 lan thong Pi -> ESP -> Pi" % (n_echo, n_tx))
    if up and down:
        if n_echo and not (n[K_AZ] or n[K_OK]):
            print("  => CA HAI HUONG THONG (qua echo cua firmware chinh)."
                  " Duong day OK, loi nam o giao thuc / dich vu.")
        else:
            print("  => CA HAI HUONG THONG. Duong day OK, loi nam o giao thuc / dich vu.")
    elif down and not up:
        print("  => Chi chieu ESP->Pi thong. Nghi: GPIO8 khong ALT4, kenh 1 cua module,"
              " R50 ho, hoac CP2102 (cap USB) lan RX0.")
    elif up and not down:
        print("  => Chi chieu Pi->ESP thong. Nghi: R51 ho, kenh 2 cua module, GPIO9 khong ALT4,"
              " hoac dut day PI_RX.")
    else:
        print("  => KHONG THONG CHIEU NAO. Nghi: ESP mat nguon / GND ho / sai cap"
              " (firmware nao cung phai tra loi: new_t00_uart_ab tra 'a-z', firmware chinh tra $LOG).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
