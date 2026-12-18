#!/usr/bin/env python3
"""Kiem tra mo cong USB (CP2102) co lam ESP32 reset khong. CHI DOC, khong gui gi.

  --method clr : cach agv-link dung (open roi xoa DTR+RTS trong 1 ioctl TIOCMBIC)  [mac dinh]
  --method std : cach "chuan" dtr=False, rts=False truoc open (do duoc: VAN RESET)
Phai dung agv-link truoc (sudo systemctl stop agv-link) vi cong mo exclusive.
"""
import fcntl
import glob
import os
import struct
import sys
import termios
import time

import serial

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from agvlink.help_fmt import make_parser  # noqa: E402

ap = make_parser(
    "check_usb_reset.py", "Do xem mo cong USB CP2102 co lam ESP32 reset khong",
    dung=["python3 pi_link/tools/check_usb_reset.py [tuy chon]"],
    vi_du=[("... -n 10", "mo/dong cong 10 lan")],
    luu_y=["Dung agv-link truoc khi chay (hai ben khong the cung mo 1 cong)."],
    xem_them=["pi_link/README.md"])
ap.add_argument("--dev", default=None, help="Cong CP2102 (mac dinh: tu do /dev/serial/by-id)")
ap.add_argument("--method", choices=("clr", "std"), default="clr",
                help="Cach mo cong: clr = xoa DTR/RTS bang ioctl, std = pyserial (mac dinh: clr)")
ap.add_argument("-n", type=int, default=5, help="So lan mo/dong (mac dinh: 5)")
ap.add_argument("-t", type=float, default=2.5, help="Giay doc moi lan (mac dinh: 2,5)")
a = ap.parse_args()
dev = a.dev or (sorted(glob.glob("/dev/serial/by-id/*CP210*")) or [None])[0]
if not dev:
    sys.exit("Khong thay CP2102")
print("Cong: %s | cach mo: %s" % (dev, a.method))
resets = 0
for i in range(a.n):
    s = serial.Serial()
    s.port, s.baudrate, s.timeout = dev, 115200, 0.05
    if a.method == "std":
        s.dtr = False
        s.rts = False
    s.open()
    if a.method == "clr":
        fcntl.ioctl(s.fd, termios.TIOCMBIC, struct.pack("I", termios.TIOCM_DTR | termios.TIOCM_RTS))
    t0 = time.time()
    buf = b""
    n = 0
    while time.time() - t0 < a.t:
        d = s.read(65536)
        n += len(d)
        if len(buf) < 8000:
            buf += d
    s.close()
    txt = buf.decode("ascii", "replace")
    hit = "rst:0x" in txt or "ets Jul" in txt
    resets += hit
    print("Lan %d: %7d byte  %s" % (i + 1, n, "CO RESET" if hit else "khong reset"))
    if hit:
        print("    ", [l for l in txt.splitlines() if "rst:0x" in l][:2])
    time.sleep(0.5)
print("KET QUA: %d/%d lan mo cong co reset" % (resets, a.n))
sys.exit(1 if resets else 0)
