#!/usr/bin/env python3
"""plot_move.py - ve PNG + bang .md tu CSV MOVE (buoc 6, old_t06_move_map) do Agvterm ghi.

  python3 analysis/plot_move.py data/2026-11-12/move_160000.csv [move_...csv ...]
Moi file: <ten>.png (dpi 200) - quang duong / goc theo thoi gian + rpm 2 banh, va <ten>.md (bang tom tat).
Bang tong hop nhieu file: them --tong <file.md>.
"""
import os
import sys
_PI_LINK = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "pi_link")
if _PI_LINK not in sys.path:
    sys.path.insert(0, _PI_LINK)
from agvlink.help_fmt import make_parser  # noqa: E402

import argparse
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from plot_speed import meta_title, read_csv  # noqa: E402

plt.rcParams["font.family"] = "DejaVu Sans"
plt.rcParams["axes.unicode_minus"] = False


def load(path):
    meta, header, rows = read_csv(path)
    col = {h: np.array([float(r[i]) for r in rows]) for i, h in enumerate(header)}
    return meta, col


def summary(meta, c):
    tgt = float(meta.get("muc_tieu", "nan") or "nan")
    B = float(meta.get("B_mm", "nan") or "nan")
    is_turn = abs(c["goc_deg"][-1]) > 30          # fwd: goc nho; turn: goc ~ muc tieu
    return {
        "loai": "turn" if is_turn else "fwd", "muc_tieu": tgt, "B": B,
        "t_s": c["t_ms"][-1] / 1000.0, "dist": c["dist_mm"][-1], "goc": c["goc_deg"][-1],
        "lech_LR": c["pL_mm"][-1] - c["pR_mm"][-1], "v_max": float(np.max(c["v_dat_mm_s"])),
    }


def plot(path, out_png, out_md):
    meta, c = load(path)
    s = summary(meta, c)
    t = c["t_ms"] / 1000.0
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(9, 6.5), sharex=True)
    a1.plot(t, c["dist_mm"], color="k", lw=1.6, label="Quãng đường TB (mm)")
    a1.plot(t, c["pL_mm"], color="tab:blue", lw=1, alpha=0.7, label="Bánh L (mm)")
    a1.plot(t, c["pR_mm"], color="tab:red", lw=1, alpha=0.7, label="Bánh R (mm)")
    a1.set_ylabel("Quãng đường theo lệnh (mm)")
    a1b = a1.twinx()
    a1b.plot(t, c["goc_deg"], color="tab:green", ls="--", lw=1.2, label="Góc encoder (°)")
    a1b.set_ylabel("Góc theo encoder (°)")
    h1, l1 = a1.get_legend_handles_labels(); h2, l2 = a1b.get_legend_handles_labels()
    a1.legend(h1 + h2, l1 + l2, loc="center right", fontsize=8)
    a1.grid(True, alpha=0.3)
    a2.plot(t, c["rpmL"], color="tab:blue", label="rpm L")
    a2.plot(t, c["rpmR"], color="tab:red", label="rpm R")
    a2b = a2.twinx()
    a2b.plot(t, c["v_dat_mm_s"], color="0.4", ls=":", label="v đặt (mm/s)")
    a2b.set_ylabel("v đặt (mm/s)")
    a2.set_ylabel("Tốc độ bánh (vòng/phút)")
    a2.set_xlabel("Thời gian (s)")
    h1, l1 = a2.get_legend_handles_labels(); h2, l2 = a2b.get_legend_handles_labels()
    a2.legend(h1 + h2, l1 + l2, loc="lower center", fontsize=8)
    a2.grid(True, alpha=0.3)
    unit = "°" if s["loai"] == "turn" else "mm"
    fig.suptitle("%s %g %s · cuối: %.1f mm, góc %.2f° · lệch L–R %.1f mm\n%s" % (
        s["loai"], s["muc_tieu"], unit, s["dist"], s["goc"], s["lech_LR"], meta_title(meta)), fontsize=10)
    fig.tight_layout()
    fig.savefig(out_png, dpi=200)
    plt.close(fig)
    md = ["# Di chuyển trên sàn (MOVE)", "", "Nguồn: `%s` · bắt đầu %s" % (os.path.basename(path), meta.get("bat_dau", "?")),
          "", "Thông số: " + meta_title(meta).replace("\n", " "), "", table_header(), row(path, s), "",
          "Quãng đường / góc theo encoder (trước khi hiệu chuẩn `real` / `realdeg`).", "",
          "![move](%s)" % os.path.basename(out_png), ""]
    with open(out_md, "w", encoding="utf-8") as f:
        f.write("\n".join(md))
    return s


def table_header():
    return ("| File | Lệnh | Mục tiêu | Quãng đường TB (mm) | Góc encoder (°) | Lệch L–R (mm) | v tối đa (mm/s) | Thời gian (s) |\n"
            "|---|---|---|---|---|---|---|---|")


def row(path, s):
    return "| `%s` | %s | %g | %.1f | %.2f | %.1f | %.0f | %.2f |" % (
        os.path.basename(path), s["loai"], s["muc_tieu"], s["dist"], s["goc"], s["lech_LR"], s["v_max"], s["t_s"])


def main():
    ap = make_parser(
        "plot_move.py", "Ve PNG + bang .md tu CSV MOVE",
        dung=["python3 analysis/plot_move.py <csv> [csv...] [--out THU_MUC]"],
        vi_du=[("... data/2026-11-19/move_0919.csv", "ve 1 file"),
               ("... --tong data/2026-11-19/README.md data/*/move_*.csv", "gop bang vao 1 file .md")],
        xem_them=["plot_speed.py --help", "analysis/README.md"])
    ap.add_argument("csv", nargs="+")
    ap.add_argument("--out", help="thu muc xuat (mac dinh: canh file CSV)")
    ap.add_argument("--tong", help="file .md tong hop moi file")
    a = ap.parse_args()
    rows = []
    for p in a.csv:
        d = a.out or os.path.dirname(os.path.abspath(p))
        os.makedirs(d, exist_ok=True)
        base = os.path.join(d, os.path.splitext(os.path.basename(p))[0])
        s = plot(p, base + ".png", base + ".md")
        rows.append(row(p, s))
        print("%s %s: TB %.1f mm, goc %.2f do, lech L-R %.1f mm -> %s.png" % (
            os.path.basename(p), s["loai"], s["dist"], s["goc"], s["lech_LR"], base))
    if a.tong:
        with open(a.tong, "w", encoding="utf-8") as f:
            f.write("# Tổng hợp MOVE\n\n" + table_header() + "\n" + "\n".join(rows) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
