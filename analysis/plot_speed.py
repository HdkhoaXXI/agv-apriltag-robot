#!/usr/bin/env python3
"""plot_speed.py - ve PNG + bang tom tat .md tu CSV cua Agvterm (buoc 5, PID toc do).

  python3 analysis/plot_speed.py data/2026-11-12/sweep_101500.csv [sweep_...csv]   # cac SWEEP gop 1 hinh
  python3 analysis/plot_speed.py data/2026-11-12/step_102000.csv                   # moi STEP 1 hinh
Xuat canh file CSV (hoac --out): <ten>.png (dpi 200) va <ten>.md (bang de chep vao bao cao Word).

Dinh nghia (STEP, tung banh; r = rpm dat, y = rpm do):
  y_xl  = trung binh y trong 0,5 s cuoi            sai so xac lap = (y_xl - r) / r
  vot lo = (max y - y_xl) / y_xl (0 neu khong vuot) thoi gian len = 10 % -> 90 % cua y_xl
  thoi gian xac lap = tu luc dat lenh toi khi y o han trong +-5 % y_xl
Tieu chi (PLAN 4.6, buoc 5): |sai so xac lap| < 3 %, vot lo < 15 %, t xac lap < 0,5 s; 2 banh cung lenh lech < 3 %.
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
import textwrap

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

plt.rcParams["font.family"] = "DejaVu Sans"   # co du dau tieng Viet
plt.rcParams["axes.unicode_minus"] = False

CRIT_ESS = 3.0
CRIT_OS = 15.0
CRIT_TS = 0.5
CRIT_LR = 3.0
SS_WIN_MS = 500
TS_BAND = 0.05
COLORS = {"L": "tab:blue", "R": "tab:red"}
WHEEL_VN = {"L": "trái", "R": "phải"}


def read_csv(path):
    meta, header, rows = {}, None, []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            if line.startswith("#"):
                if "=" in line:
                    k, v = line[1:].strip().split("=", 1)
                    meta[k.strip()] = v.strip()
                continue
            if header is None:
                header = line.split(",")
                continue
            rows.append(line.split(","))
    return meta, header or [], rows


def column(rows, header, name, conv=float):
    i = header.index(name)
    return [conv(r[i]) for r in rows]


def meta_title(meta):
    parts = []
    if meta.get("che_do"):
        parts.append("chế độ %s" % {"BENCH": "KÊ BÁNH", "MAP": "TRÊN SÀN"}.get(meta["che_do"], meta["che_do"]))
    for k, lab in (("cpr_L", "CPR L"), ("cpr_R", "CPR R"), ("kp", "Kp"), ("ki", "Ki"), ("kd", "Kd"),
                   ("ma_win", "MA"), ("pin_V", "pin [V]")):
        if meta.get(k):
            parts.append("%s %s" % (lab, meta[k]))
    if meta.get("ghi_chu"):
        parts.append(meta["ghi_chu"])
    return "\n".join(textwrap.wrap(" · ".join(parts), 95))   # dai -> xuong dong, khong bi cat


# ---------------------------------------------------------------- SWEEP
def sweep(paths, out_png, out_md, thr):
    data = {}       # banh -> (pwm[], rpm[])
    metas = []
    for p in paths:
        meta, header, rows = read_csv(p)
        metas.append((p, meta))
        banh = column(rows, header, "banh", str)
        pwm = column(rows, header, "pwm_pct")
        rpm = column(rows, header, "rpm")
        for b, x, y in zip(banh, pwm, rpm):
            data.setdefault(b, ([], []))
            data[b][0].append(x)
            data[b][1].append(y)

    fig, ax = plt.subplots(figsize=(8, 5))
    summary = []
    for b in sorted(data):
        x = np.array(data[b][0]); y = np.array(data[b][1])
        order = np.argsort(x); x, y = x[order], y[order]
        ax.plot(x, y, "o-", color=COLORS.get(b), label="Bánh %s (%s)" % (b, WHEEL_VN.get(b, b)))
        moving = np.where(np.abs(y) >= thr)[0]
        db = float(x[moving[0]]) if len(moving) else None
        if db is not None:
            ax.axvline(db, color=COLORS.get(b), ls="--", lw=1)
            ax.text(db, 0.97 - 0.07 * len(summary), " deadband %s ≈ %.0f %%" % (b, db),
                    transform=ax.get_xaxis_transform(), color=COLORS.get(b), fontsize=9, va="top",
                    bbox=dict(boxstyle="round,pad=0.2", fc="white", ec="none", alpha=0.85))
        summary.append((b, db, float(x[-1]), float(y[-1])))
    ax.set_xlabel("PWM (duty thô, %)")
    ax.set_ylabel("Tốc độ bánh (vòng/phút)")
    ax.set_title("Quét PWM hở vòng → tốc độ\n" + meta_title(metas[0][1]), fontsize=10)
    ax.grid(True, alpha=0.3)
    ax.legend(loc="center right")
    fig.tight_layout()
    fig.savefig(out_png, dpi=200)
    plt.close(fig)

    md = ["# Quét PWM → tốc độ (SWEEP)", "",
          "Nguồn: " + ", ".join("`%s`" % os.path.basename(p) for p, _ in metas), "",
          "Thông số: " + meta_title(metas[0][1]).replace("\n", " "), "",
          "| Bánh | Deadband (%% duty, rpm ≥ %.1f) | Deadband (0–255) | PWM tối đa (%%) | rpm ở PWM tối đa |" % thr,
          "|---|---|---|---|---|"]
    for b, db, xm, ym in summary:
        md.append("| %s | %s | %s | %.0f | %.1f |" % (
            b, "%.0f" % db if db is not None else "không quay",
            "%d" % round(db * 255 / 100) if db is not None else "–", xm, ym))
    md += ["", "Deadband = nấc duty thô nhỏ nhất bánh quay ≥ %.1f vòng/phút (đo khi tăng dần, mỗi nấc ổn định 1 s, đo 1 s)." % thr,
           "", "![sweep](%s)" % os.path.basename(out_png), ""]
    with open(out_md, "w", encoding="utf-8") as f:
        f.write("\n".join(md))
    return summary


# ---------------------------------------------------------------- STEP
def step_metrics(t_ms, r, y):
    t = np.array(t_ms, dtype=float); y = np.array(y, dtype=float)
    t_end = t[-1]
    ss = y[t >= t_end - SS_WIN_MS]
    y_xl = float(np.mean(ss)) if len(ss) else float("nan")
    res = {"r": r, "y_xl": y_xl}
    res["ess"] = (y_xl - r) / r * 100 if r else float("nan")
    ymax = float(np.max(y)) if r > 0 else float(np.min(y))
    res["peak"] = ymax
    res["os"] = max(0.0, (ymax - y_xl) / y_xl * 100) if y_xl else float("nan")
    t0 = t[0] - (t[1] - t[0] if len(t) > 1 else 20)      # lenh dat ~ 1 tick truoc mau dau
    def first_cross(level):
        idx = np.where(y >= level)[0] if y_xl > 0 else np.where(y <= level)[0]
        return t[idx[0]] if len(idx) else None
    t10, t90 = first_cross(0.1 * y_xl), first_cross(0.9 * y_xl)
    res["tr"] = (t90 - t10) / 1000 if t10 is not None and t90 is not None else float("nan")
    out = np.where(np.abs(y - y_xl) > TS_BAND * abs(y_xl))[0]   # mau nam ngoai dai +-5 %
    if len(out) == 0:
        res["ts"] = 0.0
    elif out[-1] + 1 >= len(t):
        res["ts"] = float("nan")                                  # toi cuoi van ngoai dai: chua xac lap
    else:
        res["ts"] = (t[out[-1] + 1] - t0) / 1000
    dts = np.diff(t)
    res["tick_ok"] = float(np.mean(np.abs(dts - 20) <= 2) * 100) if len(dts) else float("nan")
    res["pass"] = (abs(res["ess"]) < CRIT_ESS and res["os"] < CRIT_OS and not np.isnan(res["ts"])
                   and res["ts"] < CRIT_TS)
    return res


def step(path, out_png, out_md):
    meta, header, rows = read_csv(path)
    t = column(rows, header, "t_ms")
    banh = column(rows, header, "banh", str)
    rset = column(rows, header, "rpm_dat")
    rmeas = column(rows, header, "rpm_do")
    pwm = column(rows, header, "pwm_pct")
    wheels = sorted(set(banh))

    fig, ax = plt.subplots(figsize=(9, 5.2))
    ax2 = ax.twinx()
    results = {}
    for b in wheels:
        idx = [i for i, x in enumerate(banh) if x == b]
        tb = np.array([t[i] for i in idx]) / 1000.0
        yb = [rmeas[i] for i in idx]
        r = rset[idx[0]]
        m = step_metrics([t[i] for i in idx], r, yb)
        results[b] = m
        c = COLORS.get(b)
        ax.plot(tb, yb, "-", color=c, lw=1.5, label="rpm đo %s (%s)" % (b, WHEEL_VN.get(b, b)))
        ax2.plot(tb, [pwm[i] for i in idx], "--", color=c, lw=1, alpha=0.6, label="PWM %s" % b)
    r0 = rset[0]
    tmax = max(t) / 1000.0
    ax.step([0, 0, tmax], [0, r0, r0], where="post", color="k", lw=1.2, label="rpm đặt")
    ax.axhspan(r0 * (1 - TS_BAND), r0 * (1 + TS_BAND), color="0.85", alpha=0.5, lw=0)
    ax.set_xlabel("Thời gian (s)")
    ax.set_ylabel("Tốc độ bánh (vòng/phút)")
    ax2.set_ylabel("PWM lệnh (%)")
    ax.set_title("Đáp ứng bậc thang 0 → %.1f vòng/phút\n%s" % (r0, meta_title(meta)), fontsize=10)
    ax.grid(True, alpha=0.3)
    h1, l1 = ax.get_legend_handles_labels(); h2, l2 = ax2.get_legend_handles_labels()
    ax.legend(h1 + h2, l1 + l2, loc="lower right", fontsize=8)
    txt = []
    for b, m in results.items():
        txt.append("%s: e_xl %+.1f %% | vọt lố %.1f %% | t_lên %.2f s | t_xl %s | %s" % (
            b, m["ess"], m["os"], m["tr"], "%.2f s" % m["ts"] if not np.isnan(m["ts"]) else "chưa",
            "ĐẠT" if m["pass"] else "CHƯA ĐẠT"))
    lr = None
    if "L" in results and "R" in results and r0:
        lr = abs(results["L"]["y_xl"] - results["R"]["y_xl"]) / abs(r0) * 100
        txt.append("Lệch L–R: %.1f %% (%s)" % (lr, "ĐẠT" if lr < CRIT_LR else "CHƯA ĐẠT"))
    ax.text(0.01, 0.99, "\n".join(txt), transform=ax.transAxes, va="top", fontsize=8,
            bbox=dict(boxstyle="round", fc="white", alpha=0.85))
    fig.tight_layout()
    fig.savefig(out_png, dpi=200)
    plt.close(fig)

    md = ["# Đáp ứng bậc thang PID tốc độ (STEP)", "",
          "Nguồn: `%s` · bắt đầu %s" % (os.path.basename(path), meta.get("bat_dau", "?")), "",
          "Thông số: " + meta_title(meta).replace("\n", " "), "",
          "| Bánh | rpm đặt | rpm xác lập | Sai số xác lập (%) | Vọt lố (%) | Thời gian lên (s) | Thời gian xác lập (s) | Tick 20±2 ms (%) | Kết quả |",
          "|---|---|---|---|---|---|---|---|---|"]
    for b, m in results.items():
        md.append("| %s | %.1f | %.2f | %+.2f | %.1f | %.3f | %s | %.1f | %s |" % (
            b, m["r"], m["y_xl"], m["ess"], m["os"], m["tr"],
            "%.3f" % m["ts"] if not np.isnan(m["ts"]) else "chưa xác lập", m["tick_ok"],
            "Đạt" if m["pass"] else "Chưa đạt"))
    if lr is not None:
        md += ["", "Lệch rpm xác lập giữa 2 bánh: **%.2f %%** (tiêu chí < %.0f %%: %s)" % (
            lr, CRIT_LR, "đạt" if lr < CRIT_LR else "chưa đạt")]
    md += ["", "Tiêu chí: |sai số xác lập| < %.0f %%, vọt lố < %.0f %%, thời gian xác lập (±%.0f %%) < %.1f s." % (
        CRIT_ESS, CRIT_OS, TS_BAND * 100, CRIT_TS),
           "Sai số xác lập tính trên %d ms cuối; thời gian lên 10→90 %%." % SS_WIN_MS, "",
           "![step](%s)" % os.path.basename(out_png), ""]
    with open(out_md, "w", encoding="utf-8") as f:
        f.write("\n".join(md))
    return results


def kind_of(path):
    meta, header, _ = read_csv(path)
    k = meta.get("loai", "").upper()
    if k in ("SWEEP", "STEP"):
        return k
    if "rpm_dat" in header:
        return "STEP"
    if "pwm_pct" in header and "rpm" in header:
        return "SWEEP"
    return None


def main():
    ap = make_parser(
        "plot_speed.py", "Ve PNG + bang .md tu CSV SWEEP / STEP",
        dung=["python3 analysis/plot_speed.py <csv> [csv...] [--out THU_MUC]"],
        vi_du=[("... data/2026-11-16/step_153408.csv", "ve 1 file"),
               ("... --out ~/hinh data/*/step_*.csv", "nhieu file, xuat vao ~/hinh")],
        xem_them=["plot_move.py --help", "analysis/README.md"])
    ap.add_argument("csv", nargs="+")
    ap.add_argument("--out", help="thu muc xuat (mac dinh: canh file CSV)")
    ap.add_argument("--thr", type=float, default=1.0, help="nguong rpm coi la bat dau quay (deadband)")
    args = ap.parse_args()

    sweeps, steps = [], []
    for p in args.csv:
        k = kind_of(p)
        if k == "SWEEP":
            sweeps.append(p)
        elif k == "STEP":
            steps.append(p)
        else:
            print("bo qua %s: khong nhan ra loai" % p, file=sys.stderr)

    def outp(p, ext):
        d = args.out or os.path.dirname(os.path.abspath(p))
        os.makedirs(d, exist_ok=True)
        return os.path.join(d, os.path.splitext(os.path.basename(p))[0] + ext)

    if sweeps:
        png, md = outp(sweeps[0], ".png"), outp(sweeps[0], ".md")
        for b, db, xm, ym in sweep(sweeps, png, md, args.thr):
            print("SWEEP %s: deadband %s %%, %.1f rpm o %.0f %%" % (b, db, ym, xm))
        print("  -> %s\n  -> %s" % (png, md))
    for p in steps:
        png, md = outp(p, ".png"), outp(p, ".md")
        for b, m in step(p, png, md).items():
            print("STEP %s: r %.1f y_xl %.2f e_xl %+.2f%% OS %.1f%% tr %.3fs ts %s tick_ok %.1f%% -> %s" % (
                b, m["r"], m["y_xl"], m["ess"], m["os"], m["tr"],
                "%.3fs" % m["ts"] if not np.isnan(m["ts"]) else "chua", m["tick_ok"],
                "DAT" if m["pass"] else "CHUA DAT"))
        print("  -> %s\n  -> %s" % (png, md))
    return 0


if __name__ == "__main__":
    sys.exit(main())
