#!/usr/bin/env python3
"""seg_check.py - so goc ENCODER voi goc GYRO theo tung doan cua lenh `sq` (file CSV loai ODOM do Agvterm ghi).

Moi doan (chan = canh, le = goc quay 90 do) in: thoi gian, goc encoder, goc gyro, hieu (enc - gyro), quang duong
theo odometry. Danh dau:
  TRUOT  : doan quay co |enc - gyro| > --slip do (banh quay ma than xe khong quay theo)
  LECH   : doan thang co |enc - gyro| > --drift do
  NHAY   : 2 dong lien tiep goc encoder doi > --jump do (mat / thua buoc tran bo dem PCNT: 30 000 count = 1274,6 do)

Vi du:  python3 analysis/seg_check.py data/2026-11-13/odom_094034.csv
        python3 analysis/seg_check.py data/2026-11-13/odom_*.csv --tom-tat
"""
import os
import sys
_PI_LINK = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "pi_link")
if _PI_LINK not in sys.path:
    sys.path.insert(0, _PI_LINK)
from agvlink.help_fmt import make_parser  # noqa: E402

import argparse
import math
import sys

COLS = ["t_ms", "x_mm", "y_mm", "th_deg", "th_enc_deg", "th_gyro_deg", "doan"]


def load(path):
    meta, rows = {}, []
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.strip()
            if line.startswith("#"):
                if "=" in line:
                    k, v = line[1:].split("=", 1)
                    meta[k.strip()] = v.strip()
                continue
            p = line.split(",")
            if len(p) < len(COLS):
                continue
            try:
                rows.append([float(x) for x in p[:len(COLS)]])
            except ValueError:
                continue   # dong ten cot
    return meta, rows


def segments(rows):
    """-> [(doan, dong dau, dong cuoi)]; dong dau = dong cuoi cua doan truoc (de tinh hieu lien tuc)."""
    out, i0 = [], 0
    for i in range(1, len(rows) + 1):
        if i == len(rows) or int(rows[i][6]) != int(rows[i0][6]):
            first = rows[i0 - 1] if i0 > 0 else rows[i0]
            out.append((int(rows[i0][6]), first, rows[i - 1]))
            i0 = i
    return out


def check(path, slip, drift, jump, brief):
    meta, rows = load(path)
    if len(rows) < 2:
        print(f"{path}: khong du du lieu ({len(rows)} dong)")
        return
    jumps = [(a, b) for a, b in zip(rows, rows[1:]) if abs(b[4] - a[4]) > jump]
    segs = segments(rows)
    n_slip = 0
    lines = []
    for seg, a, b in segs:
        turn = seg % 2 == 1
        d_enc, d_gyro = b[4] - a[4], b[5] - a[5]
        diff = d_enc - d_gyro
        dist = math.hypot(b[1] - a[1], b[2] - a[2])
        flag = ""
        if abs(d_enc) > jump:
            flag = "NHAY"
        elif turn and abs(diff) > slip:
            flag = "TRUOT"
            n_slip += 1
        elif not turn and abs(diff) > drift:
            flag = "LECH"
        lines.append(f"  {seg:>2} {'quay' if turn else 'thang':<5} {a[0] / 1000:6.1f} {b[0] / 1000:6.1f} "
                     f"{d_enc:8.1f} {d_gyro:8.1f} {diff:7.1f} {dist:6.0f}  {flag}")
    tot_enc, tot_gyro = rows[-1][4] - rows[0][4], rows[-1][5] - rows[0][5]
    print(f"{path}: muc tieu {meta.get('muc_tieu', '?')} | tong enc {tot_enc:.1f} gyro {tot_gyro:.1f} "
          f"(enc - gyro {tot_enc - tot_gyro:.1f}) | doan truot {n_slip} | buoc nhay {len(jumps)}")
    if not brief:
        print("  doan loai    t0_s   t1_s    d_enc   d_gyro    hieu  d_mm")
        print("\n".join(lines))
    for a, b in jumps:
        d = b[4] - a[4]
        print(f"  NHAY tai t {a[0] / 1000:.1f} -> {b[0] / 1000:.1f} s, doan {int(b[6])}: goc enc {d:+.1f} do "
              f"(= {d / 1274.6:+.2f} x 30 000 count), x {a[1]:.0f} -> {b[1]:.0f}, y {a[2]:.0f} -> {b[2]:.0f} mm")


def main():
    ap = make_parser(
        "seg_check.py", "Kiem doan quay / doan thang trong CSV MOVE (truot, lech, buoc nhay)",
        dung=["python3 analysis/seg_check.py <csv> [csv...] [tuy chon]"],
        vi_du=[("... data/2026-11-19/move_0919.csv", "kiem 1 file voi nguong mac dinh")],
        xem_them=["plot_move.py --help"])
    ap.add_argument("files", nargs="+")
    ap.add_argument("--slip", type=float, default=8.0, help="nguong truot doan quay [do] (mac dinh 8)")
    ap.add_argument("--drift", type=float, default=3.0, help="nguong lech doan thang [do] (mac dinh 3)")
    ap.add_argument("--jump", type=float, default=30.0, help="nguong buoc nhay giua 2 dong [do] (mac dinh 30)")
    ap.add_argument("--tom-tat", action="store_true", help="chi in 1 dong / file")
    a = ap.parse_args()
    for p in a.files:
        check(p, a.slip, a.drift, a.jump, a.tom_tat)


if __name__ == "__main__":
    sys.exit(main())
