#!/usr/bin/env python3
"""show_pins.py - In trang thai 4 chan lien ket Pi <-> ESP32. CHI DOC, khong ghi thanh ghi nao.

An toan moi luc: mo /dev/gpiomem bang O_RDONLY + PROT_READ nen KHONG THE lai chan, khong can sudo,
khong dung agv-link, khong cham UART. Dung truoc khi `Agvflash` de biet chan dang o trang thai nao.

Cot:
  CHUC NANG  GPFSEL cua chan (INPUT / OUTPUT / ALT4...). Day la THANH GHI -> doc la thay ngay.
  PULL       dien tro keo trong Pi (NONE / UP / DOWN). `/boot/firmware/config.txt` dat 17,22 = UP.
  MUC        GPLEV = muc o CHAN THAT (khong phai chot ra). Chan nghi o HIGH la BINH THUONG voi
             17/22 (keo len trong Pi + 10 kom phia LV cua module BSS138).

Mong doi luc binh thuong (agv-link chay duong gpio, khong nap code):
  GPIO8  ALT4   (TXD4)      GPIO9  ALT4 (RXD4)
  GPIO17 INPUT  pull=UP     GPIO22 INPUT pull=UP
"""

import argparse
import mmap
import os
import struct
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from agvlink.help_fmt import make_parser  # noqa: E402
from agvlink import gpiomux  # noqa: E402

VAI_TRO = {"tx": "Pi TX -> ESP RX0", "rx": "ESP TX0 -> Pi RX",
           "en": "PI_EN -> ESP_EN", "boot": "PI_BOOT -> ESP_IO0"}


def doc(dev="/dev/gpiomem"):
    """Tra ve ham doc thanh ghi (dong lai khi xong). Mo O_RDONLY: khong the ghi."""
    fd = os.open(dev, os.O_RDONLY)
    m = mmap.mmap(fd, 4096, mmap.MAP_SHARED, mmap.PROT_READ)

    def rd(off):
        return struct.unpack_from("<I", m, off)[0]

    def close():
        m.close()
        os.close(fd)

    return rd, close


def trang_thai(rd, pin):
    """(chuc_nang, pull, muc) cua `pin` - dung dung bang giai ma + offset cua gpiomux."""
    fsel = rd(gpiomux._GPFSEL0 + 4 * (pin // 10))
    pupd = rd(gpiomux._PUPPDN0 + 4 * (pin // 16))
    return (gpiomux._FSEL_NAME[(fsel >> (3 * (pin % 10))) & 7],
            gpiomux._PULL_NAME[(pupd >> (2 * (pin % 16))) & 3],
            (rd(gpiomux._GPLEV0) >> pin) & 1)


def in_bang(rd, pins):
    print("%-6s %-18s %-7s %-6s %s" % ("CHAN", "VAI TRO", "CHUC NANG", "PULL", "MUC"))
    for ten in ("tx", "rx", "en", "boot"):
        pin = getattr(pins, ten)
        func, pull, lev = trang_thai(rd, pin)
        print("GPIO%-2d %-18s %-7s %-6s %d" % (pin, VAI_TRO[ten], func, pull, lev))


def main(argv=None):
    ap = make_parser(
        "show_pins.py", "In trang thai 4 chan lien ket Pi <-> ESP32 (chi doc)",
        dung=["python3 pi_link/tools/show_pins.py [--watch S]"],
        vi_du=[("... --watch 1", "in lai moi 1 giay")],
        luu_y=["CHI DOC - khong bao gio ghi thanh ghi GPIO."],
        xem_them=["docs/G3_GPIO_UART.md"])
    ap.add_argument("--watch", type=float, metavar="S", default=None,
                    help="In lai moi S giay (Ctrl+C de thoat)")
    args = ap.parse_args(argv)
    try:
        from agvlink.config import Config
        pins = Config().pins
    except Exception:                                   # pragma: no cover
        pins = gpiomux.DEFAULT_PINS
    try:
        rd, close = doc()
    except OSError as e:
        print("LOI: khong mo duoc /dev/gpiomem de DOC: %s" % e, file=sys.stderr)
        return 1
    try:
        while True:
            if args.watch:
                print("--- %s" % time.strftime("%H:%M:%S"))
            in_bang(rd, pins)
            if not args.watch:
                return 0
            time.sleep(args.watch)
    except KeyboardInterrupt:
        return 0
    finally:
        close()


if __name__ == "__main__":
    sys.exit(main())
