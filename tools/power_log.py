#!/usr/bin/env python3
"""Ghi sut ap moi 1 s: vcgencmd get_throttled + pin ($PWR cua ESP) -> logs/power_<gio>.csv.

CHI DOC: noi esp.sock de nghe, khong gui byte nao, khong mo cong serial.
"""
import argparse
import csv
import datetime
import os
import re
import socket
import subprocess
import sys
import time

GOC = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PWR = re.compile(rb"^\$PWR,\d+,(\d*),(-?\d*),(\d*),(\d*)\*")
# Bit cua get_throttled: 0-3 = dang xay ra, 16-19 = da tung xay ra tu luc bat may.
CO_UV_NAY, CO_UV_TUNG = 0x1, 0x10000


def throttled():
    r = subprocess.run(["vcgencmd", "get_throttled"], capture_output=True, text=True, timeout=5)
    return int(r.stdout.strip().split("=")[1], 16)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--giay", type=int, default=600, help="thoi gian ghi (mac dinh 600 s)")
    ap.add_argument("--sock", default="~/agv_link/esp.sock")
    ap.add_argument("--ra", default=os.path.join(GOC, "logs"), help="thu muc ghi")
    a = ap.parse_args()
    os.makedirs(a.ra, exist_ok=True)
    f = os.path.join(a.ra, "power_%s.csv" % datetime.datetime.now().strftime("%Y%m%d_%H%M%S"))
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.connect(os.path.expanduser(a.sock))
    s.settimeout(0.1)
    dem, pwr, t_pwr, buf, co = 0, ("", "", "", ""), 0.0, b"", 0
    with open(f, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["gio", "throttled", "pin1s_mV", "ina_mA", "ina_mW", "pin3s_mV", "tuoi_pwr_s"])
        ke = time.monotonic()
        het = ke + a.giay
        while ke < het:
            while time.monotonic() < ke:
                try:
                    data = s.recv(4096)
                except socket.timeout:
                    continue
                if not data:
                    print("esp.sock da dong", file=sys.stderr)
                    het = 0
                    break
                *dong, buf = (buf + data).split(b"\n")
                for ln in dong:
                    m = PWR.match(ln.strip())
                    if m:
                        pwr, t_pwr = tuple(x.decode() for x in m.groups()), time.monotonic()
            v = throttled()
            co |= v
            tuoi = "%.1f" % (time.monotonic() - t_pwr) if t_pwr else ""
            w.writerow([datetime.datetime.now().isoformat(timespec="seconds"), hex(v), *pwr, tuoi])
            fh.flush()
            dem += 1
            ke += 1.0
    print("%s: %d dong; undervoltage dang xay ra: %s; da tung tu luc bat may: %s; OR = %s"
          % (f, dem, "CO" if co & CO_UV_NAY else "khong", "CO" if co & CO_UV_TUNG else "khong", hex(co)))


if __name__ == "__main__":
    main()
