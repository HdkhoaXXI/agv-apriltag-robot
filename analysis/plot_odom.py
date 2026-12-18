#!/usr/bin/env python3
"""plot_odom.py - ve PNG + bang .md tu CSV ODOM (buoc 7) va NAV (buoc 8) do Agvterm ghi.

  python3 analysis/plot_odom.py data/2026-11-21/odom_173550.csv
  python3 analysis/plot_odom.py data/2026-11-21/nav_193802.csv

Loai hinh tu dong theo `# loai=` trong CSV:
  ODOM (hinh vuong `sq`): quy dao x-y + hinh vuong ly thuyet, goc encoder / gyro / hop nhat theo thoi gian,
                          bang sai so dong vong (pose cuoi - pose dau, va so voi goc ban do).
  NAV  (`goto` bam duong): quy dao x-y tren luoi o 250 mm + bien ban do, danh dau node va dich;
                          khoang cach toi node dang bam + goc theo thoi gian, to mau theo pha.
Xuat canh file CSV (hoac --out): <ten>.png (dpi 200) va <ten>.md (bang de chep vao bao cao).
Hang so ban do doc tu ESP32_AGV/include/config.h (doi bang --config / --bien / --o-mm / --le-mm).
"""
import os
import sys
_PI_LINK = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "pi_link")
if _PI_LINK not in sys.path:
    sys.path.insert(0, _PI_LINK)
from agvlink.help_fmt import make_parser  # noqa: E402

import math  # noqa: E402
import re  # noqa: E402

import matplotlib  # noqa: E402
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Rectangle  # noqa: E402
import numpy as np  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from plot_speed import meta_title, read_csv  # noqa: E402

plt.rcParams["font.family"] = "DejaVu Sans"
plt.rcParams["axes.unicode_minus"] = False

CONFIG_H = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        "ESP32_AGV", "include", "config.h")
# mac dinh = ban do chinh thuc 2026-11-14 (dung khi khong doc duoc config.h)
MAP_DEFAULT = {"x_min": -1510, "x_max": 1355, "y_min": -1000, "y_max": 1200,
               "cell": 250, "margin": 200, "turn": 350, "y_wall": False}
PHASE_COLOR = {"ROTATE": "tab:orange", "DRIVE": "tab:blue", "SETTLE": "tab:green",
               "ARC": "tab:purple", "BACK": "tab:red"}


# ---------------------------------------------------------------- doc du lieu
def load(path):
    """-> (meta, cot) voi cot[ten] = np.array (so) hoac list (chu, vi du 'pha')."""
    meta, header, rows = read_csv(path)
    col = {}
    for i, h in enumerate(header):
        vals = [r[i] if i < len(r) else "" for r in rows]
        try:
            col[h] = np.array([float(v) for v in vals])
        except ValueError:
            col[h] = vals
    return meta, col


def kind_of(meta, col):
    k = (meta.get("loai") or "").upper()
    if k in ("ODOM", "NAV"):
        return k
    return "NAV" if "pha" in col else "ODOM"


def read_map(config_h):
    """Doc hang so ban do tu config.h; thieu file -> MAP_DEFAULT."""
    m = dict(MAP_DEFAULT)
    try:
        with open(config_h, encoding="utf-8") as f:
            src = f.read()
    except OSError:
        return m

    def num(name):
        g = re.search(r"\b%s\s*=\s*(-?\d+)" % name, src)
        return int(g.group(1)) if g else None

    for key, name in (("x_min", "MAP_X_MIN_MM"), ("x_max", "MAP_X_MAX_MM"),
                      ("y_min", "MAP_Y_LIMIT_MIN_MM"), ("y_max", "MAP_Y_LIMIT_MAX_MM"),
                      ("cell", "GRID_CELL_MM"), ("margin", "MAP_MARGIN_MM"), ("turn", "MAP_TURN_CLEAR_MM")):
        v = num(name)
        if v is not None:
            m[key] = v
    g = re.search(r"MAP_Y_BOUND_IS_WALL\s*=\s*(true|false)", src)
    if g:
        m["y_wall"] = g.group(1) == "true"
    return m


def goal_of(meta):
    """`muc_tieu` cua NAV = '<x>/<y>' mm -> (x, y); khong co -> None."""
    s = (meta.get("muc_tieu") or "").strip()
    g = re.match(r"^(-?\d+(?:\.\d+)?)\s*/\s*(-?\d+(?:\.\d+)?)$", s)
    return (float(g.group(1)), float(g.group(2))) if g else None


def wrap180(a):
    return (a + 180.0) % 360.0 - 180.0


# ---------------------------------------------------------------- ODOM
def square_ideal(side, ccw):
    """4 dinh hinh vuong `sq <side>` tu pose 0 0 0 (+x truoc): ccw sang +y, cw sang -y."""
    s = abs(side)
    sy = s if ccw else -s
    return np.array([[0, 0], [s, 0], [s, sy], [0, sy], [0, 0]], dtype=float)


def odom_summary(meta, c):
    x, y, th = c["x_mm"], c["y_mm"], c["th_deg"]
    tgt = float(meta.get("muc_tieu", "nan") or "nan")
    side = abs(tgt)
    # `sq <mm> cw` -> firmware ghi muc_tieu am (t07_odom.cpp); thieu meta thi doc ghi_chu
    ghi = (meta.get("ghi_chu", "") or "").split()
    ccw = tgt >= 0 if tgt == tgt else not ("cw" in ghi and "ccw" not in ghi)
    seg = c.get("doan")
    enc, gyr = c.get("th_enc_deg"), c.get("th_gyro_deg")
    # goc hop nhat khong cuon: tich luy tu buoc nhay <= 180 do
    thu = np.concatenate(([th[0]], th[0] + np.cumsum(wrap180(np.diff(th)))))
    s = {
        "canh": side, "chieu": "ccw" if ccw else "cw", "t_s": c["t_ms"][-1] / 1000.0,
        "x0": x[0], "y0": y[0], "x1": x[-1], "y1": y[-1],
        "dx": x[-1] - x[0], "dy": y[-1] - y[0],
        "dth": thu[-1] - thu[0],
        "th_hn": thu[-1], "th_enc": enc[-1] if enc is not None else float("nan"),
        "th_gyro": gyr[-1] if gyr is not None else float("nan"),
        "n_doan": int(seg[-1]) + 1 if seg is not None else 0,
    }
    s["sai_so"] = math.hypot(s["dx"], s["dy"])
    s["chu_vi"] = 4.0 * side if side == side else float("nan")
    s["ty_le_pct"] = 100.0 * s["sai_so"] / s["chu_vi"] if s["chu_vi"] else float("nan")
    s["th_unwrap"] = thu
    return s


def plot_odom(path, meta, c, out_png):
    s = odom_summary(meta, c)
    t = c["t_ms"] / 1000.0
    x, y = c["x_mm"], c["y_mm"]
    seg = c.get("doan")
    fig = plt.figure(figsize=(12, 5.6))
    gs = fig.add_gridspec(1, 2, width_ratios=[1, 1.25], wspace=0.28)
    a1 = fig.add_subplot(gs[0, 0])
    if s["canh"] == s["canh"]:
        sq = square_ideal(s["canh"], s["chieu"] == "ccw")
        a1.plot(sq[:, 0], sq[:, 1], color="0.6", ls="--", lw=1.2, label="Hình vuông lý thuyết")
    if seg is not None:
        straight = (seg % 2) == 0
        a1.plot(x[straight], y[straight], ".", ms=3, color="tab:blue", label="Đoạn thẳng")
        a1.plot(x[~straight], y[~straight], ".", ms=3, color="tab:orange", label="Quay tại chỗ")
    a1.plot(x, y, "-", lw=0.8, color="0.3", alpha=0.6)
    a1.plot(x[0], y[0], "o", color="tab:green", ms=8, label="Xuất phát")
    a1.plot(x[-1], y[-1], "X", color="tab:red", ms=9, label="Kết thúc")
    # mui huong cuoi
    a1.annotate("", xy=(x[-1] + 120 * math.cos(math.radians(s["th_hn"])),
                        y[-1] + 120 * math.sin(math.radians(s["th_hn"]))),
                xytext=(x[-1], y[-1]), arrowprops=dict(arrowstyle="->", color="tab:red", lw=1.4))
    a1.set_xlabel("x (mm)")
    a1.set_ylabel("y (mm)")
    a1.set_title("Quỹ đạo theo odometry · sai số đóng vòng %.0f mm" % s["sai_so"], fontsize=10)
    a1.set_aspect("equal", adjustable="datalim")
    a1.grid(True, alpha=0.3)
    a1.legend(fontsize=8, loc="best")

    a2 = fig.add_subplot(gs[0, 1])
    if seg is not None:   # to nen cac doan quay
        edges = np.flatnonzero(np.diff(seg)) + 1
        for i0, i1 in zip(np.concatenate(([0], edges)), np.concatenate((edges, [len(seg)]))):
            if int(seg[i0]) % 2:
                a2.axvspan(t[i0], t[i1 - 1], color="tab:orange", alpha=0.10)
    a2.plot(t, s["th_unwrap"], color="k", lw=1.6, label="Góc hợp nhất (°)")
    if "th_enc_deg" in c:
        a2.plot(t, c["th_enc_deg"], color="tab:blue", lw=1.2, label="Góc encoder (°)")
    if "th_gyro_deg" in c:
        a2.plot(t, c["th_gyro_deg"], color="tab:red", lw=1.2, ls="--", label="Góc gyro tự do (°)")
    a2.set_xlabel("Thời gian (s)")
    a2.set_ylabel("Góc tích luỹ (°)")
    a2.grid(True, alpha=0.3)
    a2.legend(fontsize=8, loc="upper left")
    a2b = a2.twinx()
    if "th_enc_deg" in c and "th_gyro_deg" in c:
        a2b.plot(t, c["th_gyro_deg"] - c["th_enc_deg"], color="tab:green", lw=1, ls=":",
                 label="gyro − encoder (°)")
        a2b.set_ylabel("Lệch gyro − encoder (°)")
        a2b.legend(fontsize=8, loc="lower right")
    a2.set_title("Góc theo thời gian (nền cam = quay tại chỗ) · cuối: hợp nhất %.1f°, enc %.1f°, gyro %.1f°"
                 % (s["th_hn"], s["th_enc"], s["th_gyro"]), fontsize=9)

    fig.suptitle("ODOM sq %g %s · cuối (%.0f, %.0f) mm, lệch (%+.0f, %+.0f) mm · %s\n%s" % (
        s["canh"], s["chieu"], s["x1"], s["y1"], s["dx"], s["dy"],
        os.path.basename(path), meta_title(meta)), fontsize=10)
    fig.subplots_adjust(left=0.07, right=0.94, top=0.84, bottom=0.10)
    fig.savefig(out_png, dpi=200)
    plt.close(fig)
    return s


def odom_table_header():
    return ("| File | Lệnh | Pose đầu (mm) | Pose cuối (mm) | Lệch x / y (mm) | Sai số đóng vòng (mm) | "
            "% chu vi | θ hợp nhất (°) | θ encoder (°) | θ gyro (°) | Thời gian (s) |\n"
            "|---|---|---|---|---|---|---|---|---|---|---|")


def odom_row(path, s):
    return ("| `%s` | sq %g %s | (%.0f, %.0f) | (%.0f, %.0f) | %+.0f / %+.0f | %.0f | %.2f %% | %.1f | %.1f | "
            "%.1f | %.1f |" % (os.path.basename(path), s["canh"], s["chieu"], s["x0"], s["y0"], s["x1"], s["y1"],
                               s["dx"], s["dy"], s["sai_so"], s["ty_le_pct"], s["th_hn"], s["th_enc"],
                               s["th_gyro"], s["t_s"]))


# ---------------------------------------------------------------- NAV
def nav_nodes(c):
    """Danh sach node da bam theo thu tu: [(idx, dich_x, dich_y), ...]."""
    out = []
    for i in range(len(c["t_ms"])):
        key = (int(c["node"][i]), c["dich_x_mm"][i], c["dich_y_mm"][i])
        if not out or out[-1] != key:
            out.append(key)
    return out


def nav_summary(meta, c, goal):
    x, y = c["x_mm"], c["y_mm"]
    nodes = nav_nodes(c)
    s = {"t_s": c["t_ms"][-1] / 1000.0, "x1": x[-1], "y1": y[-1], "th1": c["th_deg"][-1],
         "x0": x[0], "y0": y[0], "nodes": nodes, "n_node": len(nodes),
         "goal": goal or (nodes[-1][1], nodes[-1][2])}
    s["ex"] = s["x1"] - s["goal"][0]
    s["ey"] = s["y1"] - s["goal"][1]
    s["err"] = math.hypot(s["ex"], s["ey"])
    s["dai"] = float(np.sum(np.hypot(np.diff(x), np.diff(y))))
    pha = c.get("pha")
    s["pha"] = sorted(set(p for p in pha if p)) if isinstance(pha, list) else []
    return s


def draw_map(ax, M, cell_label=True):
    x0, x1, y0, y1 = M["x_min"], M["x_max"], M["y_min"], M["y_max"]
    cell, mg, tc = M["cell"], M["margin"], M["turn"]
    nx, ny = (x1 - x0) // cell, (y1 - y0) // cell
    for i in range(nx + 1):
        ax.axvline(x0 + i * cell, color="0.85", lw=0.6, zorder=0)
    for j in range(ny + 1):
        ax.axhline(y0 + j * cell, color="0.85", lw=0.6, zorder=0)
    # o lap duong duoc (tam cach moi bien >= MAP_TURN_CLEAR_MM)
    for i in range(nx):
        for j in range(ny):
            cx, cy = x0 + (i + 0.5) * cell, y0 + (j + 0.5) * cell
            d = min(cx - x0, x1 - cx, cy - y0, y1 - cy)
            if d >= tc:
                ax.add_patch(Rectangle((x0 + i * cell, y0 + j * cell), cell, cell,
                                       facecolor="tab:green", alpha=0.06, edgecolor="none", zorder=0))
    ax.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, fill=False, edgecolor="k", lw=1.8, zorder=1))
    ax.add_patch(Rectangle((x0 + mg, y0 + mg), x1 - x0 - 2 * mg, y1 - y0 - 2 * mg, fill=False,
                           edgecolor="tab:red", ls="--", lw=1.0, zorder=1))
    if not M["y_wall"]:   # bien y chi la gioi han tam -> ve net dut de khong nham voi tuong
        for yy in (y0, y1):
            ax.plot([x0, x1], [yy, yy], color="0.4", ls=(0, (6, 4)), lw=1.8, zorder=2)
    if cell_label:
        ax.set_title("Lưới ô %d mm (%d × %d) · viền đen = tường thật, nét đứt ngang = giới hạn y, "
                     "đỏ = lề %d mm, nền xanh = ô lập đường" % (cell, nx, ny, mg), fontsize=8.5)


def plot_nav(path, meta, c, out_png, M, zoom=False):
    goal = goal_of(meta)
    s = nav_summary(meta, c, goal)
    t = c["t_ms"] / 1000.0
    x, y = c["x_mm"], c["y_mm"]
    pha = c.get("pha") if isinstance(c.get("pha"), list) else [""] * len(t)
    fig = plt.figure(figsize=(12, 7.2))
    gs = fig.add_gridspec(2, 1, height_ratios=[2.1, 1], hspace=0.30)
    a1 = fig.add_subplot(gs[0, 0])
    draw_map(a1, M)
    a1.plot(x, y, "-", color="0.35", lw=1.0, alpha=0.7, zorder=3)
    for name in sorted(set(p for p in pha if p)):
        m = np.array([p == name for p in pha])
        a1.plot(x[m], y[m], ".", ms=5, color=PHASE_COLOR.get(name, "tab:gray"), label="pha %s" % name, zorder=4)
    for k, (idx, nx_, ny_) in enumerate(s["nodes"]):
        a1.plot(nx_, ny_, "s", mfc="none", mec="tab:purple", ms=10, mew=1.4, zorder=5,
                label="Node đang bám" if k == 0 else None)
        a1.annotate("#%d" % idx, (nx_, ny_), textcoords="offset points", xytext=(8, 6),
                    fontsize=8, color="tab:purple")
    a1.plot(s["goal"][0], s["goal"][1], "*", color="tab:red", ms=16, zorder=6,
            label="Đích %.0f, %.0f" % s["goal"])
    a1.plot(x[0], y[0], "o", color="tab:green", ms=8, zorder=6, label="Xuất phát")
    a1.plot(x[-1], y[-1], "X", color="k", ms=9, zorder=6, label="Kết thúc")
    a1.annotate("", xy=(x[-1] + 150 * math.cos(math.radians(s["th1"])),
                        y[-1] + 150 * math.sin(math.radians(s["th1"]))),
                xytext=(x[-1], y[-1]), arrowprops=dict(arrowstyle="->", color="k", lw=1.4), zorder=6)
    a1.set_xlabel("x (mm)")
    a1.set_ylabel("y (mm)")
    a1.set_aspect("equal")
    if zoom:   # phong to quanh quy dao (van ve luoi + bien o nen)
        pad = M["cell"]
        xs = np.concatenate((x, [s["goal"][0]]))
        ys = np.concatenate((y, [s["goal"][1]]))
        a1.set_xlim(max(M["x_min"], xs.min() - pad), min(M["x_max"], xs.max() + pad))
        a1.set_ylim(max(M["y_min"], ys.min() - pad), min(M["y_max"], ys.max() + pad))
    a1.legend(fontsize=8, loc="center left", bbox_to_anchor=(1.01, 0.5), borderaxespad=0)

    a2 = fig.add_subplot(gs[1, 0])
    dist = np.hypot(c["dich_x_mm"] - x, c["dich_y_mm"] - y)
    a2.plot(t, dist, color="tab:blue", lw=1.4, label="Khoảng cách tới node đang bám (mm)")
    a2.plot(t, np.hypot(s["goal"][0] - x, s["goal"][1] - y), color="tab:red", lw=1.0, ls="--",
            label="Khoảng cách tới đích (mm)")
    a2.set_ylabel("Khoảng cách (mm)")
    a2.set_xlabel("Thời gian (s)")
    a2.grid(True, alpha=0.3)
    a2b = a2.twinx()
    a2b.plot(t, c["th_deg"], color="tab:green", lw=1.0, ls=":", label="Góc xe (°)")
    a2b.set_ylabel("Góc xe (°)")
    # nen theo pha
    chg = [0] + [i for i in range(1, len(pha)) if pha[i] != pha[i - 1]] + [len(pha)]
    for i0, i1 in zip(chg[:-1], chg[1:]):
        name = pha[i0]
        if name:
            a2.axvspan(t[i0], t[min(i1, len(t)) - 1], color=PHASE_COLOR.get(name, "tab:gray"), alpha=0.08)
    h1, l1 = a2.get_legend_handles_labels()
    h2, l2 = a2b.get_legend_handles_labels()
    a2.legend(h1 + h2, l1 + l2, fontsize=8, loc="upper right")

    fig.suptitle("NAV goto %.0f %.0f · cuối (%.0f, %.0f) mm, lệch %.0f mm (x %+.0f / y %+.0f) · %s\n%s" % (
        s["goal"][0], s["goal"][1], s["x1"], s["y1"], s["err"], s["ex"], s["ey"],
        os.path.basename(path), meta_title(meta)), fontsize=10)
    fig.subplots_adjust(left=0.07, right=0.80, top=0.87, bottom=0.08)
    fig.savefig(out_png, dpi=200)
    plt.close(fig)
    return s


def nav_table_header():
    return ("| File | Đích (mm) | Pose cuối (mm) | Lệch x / y (mm) | Sai số tới đích (mm) | Góc cuối (°) | "
            "Số node | Đường đi (mm) | Thời gian (s) |\n|---|---|---|---|---|---|---|---|---|")


def nav_row(path, s):
    return "| `%s` | (%.0f, %.0f) | (%.0f, %.0f) | %+.0f / %+.0f | %.0f | %.1f | %d | %.0f | %.2f |" % (
        os.path.basename(path), s["goal"][0], s["goal"][1], s["x1"], s["y1"], s["ex"], s["ey"], s["err"],
        s["th1"], s["n_node"], s["dai"], s["t_s"])


# ---------------------------------------------------------------- xuat
def write_md(path, out_md, out_png, meta, kind, s):
    if kind == "ODOM":
        head, row = odom_table_header(), odom_row(path, s)
        tieu_de = "Odometry hình vuông (ODOM, bước 7)"
        ghi = ("Sai số đóng vòng = pose cuối − pose đầu theo odometry; so với **thực đo bằng thước** trên sàn "
               "để tách lỗi thang gyro (`gk`) và trôi khi motor chạy (`gb`).")
    else:
        head, row = nav_table_header(), nav_row(path, s)
        tieu_de = "Bám đường tới đích (NAV, bước 8)"
        ghi = ("Vị trí trong hình là pose theo odometry của ESP32; sai số thật phải đo bằng thước từ gốc bản đồ. "
               "Node = tâm ô 250 mm mà follower đang bám.")
    md = ["# %s" % tieu_de, "",
          "Nguồn: `%s` · bắt đầu %s · kết thúc %s" % (os.path.basename(path), meta.get("bat_dau", "?"),
                                                      meta.get("ket_thuc", "?")),
          "", "Thông số: " + meta_title(meta).replace("\n", " "), "",
          head, row, "", ghi, "", "![%s](%s)" % (kind.lower(), os.path.basename(out_png)), ""]
    with open(out_md, "w", encoding="utf-8") as f:
        f.write("\n".join(md))


def main():
    ap = make_parser(
        "plot_odom.py", "Ve PNG + bang .md tu CSV ODOM (buoc 7) va NAV (buoc 8)",
        dung=["python3 analysis/plot_odom.py <csv> [csv...] [--out THU_MUC] [--tong FILE.md]",
              "python3 analysis/plot_odom.py --help"],
        vi_du=[("... data/2026-11-21/odom_173550.csv", "quy dao hinh vuong + goc + sai so dong vong"),
               ("... data/2026-11-21/nav_193802.csv", "quy dao tren luoi o + node + dich"),
               ("... --zoom data/2026-11-21/nav_210225.csv", "NAV phong to quanh quy dao"),
               ("... --tong /tmp/tong.md data/2026-11-21/nav_*.csv", "gop bang nhieu file vao 1 .md")],
        luu_y=["Chi doc file CSV va config.h, khong mo cong serial, khong sua firmware.",
               "Ghi de <ten>.png / <ten>.md canh file CSV (hoac trong --out)."],
        xem_them=["plot_move.py --help", "plot_speed.py --help", "analysis/README.md"])
    ap.add_argument("csv", nargs="+", help="file CSV cua Agvterm (loai ODOM hoac NAV)")
    ap.add_argument("--out", help="thu muc xuat (mac dinh: canh file CSV)")
    ap.add_argument("--tong", help="file .md tong hop bang cua moi file")
    ap.add_argument("--config", default=CONFIG_H,
                    help="config.h de doc hang so ban do (mac dinh: ESP32_AGV/include/config.h)")
    ap.add_argument("--bien", metavar="X0,X1,Y0,Y1",
                    help="ep bien ban do mm, vi du -1510,1355,-1000,1200 (mac dinh: tu config.h)")
    ap.add_argument("--o-mm", type=int, dest="o_mm", help="canh o luoi mm (mac dinh: GRID_CELL_MM)")
    ap.add_argument("--zoom", action="store_true",
                    help="NAV: phong to khung hinh quanh quy dao (mac dinh: ve ca ban do)")
    ap.add_argument("--le-mm", type=int, dest="le_mm", help="le an toan mm (mac dinh: MAP_MARGIN_MM)")
    a = ap.parse_args()

    M = read_map(a.config)
    if a.bien:
        try:
            v = [int(float(s)) for s in a.bien.split(",")]
            if len(v) != 4:
                raise ValueError
        except ValueError:
            print("plot_odom.py: --bien phai la 4 so X0,X1,Y0,Y1 (mm)", file=sys.stderr)
            return 2
        M["x_min"], M["x_max"], M["y_min"], M["y_max"] = v
    if a.o_mm:
        M["cell"] = a.o_mm
    if a.le_mm is not None:
        M["margin"] = a.le_mm

    rows = {"ODOM": [], "NAV": []}
    rc = 0
    for p in a.csv:
        try:
            meta, c = load(p)
        except OSError as e:
            print("plot_odom.py: khong doc duoc %s: %s" % (p, e), file=sys.stderr)
            rc = 1
            continue
        if not c or len(c.get("t_ms", [])) < 2:
            print("plot_odom.py: %s khong co du lieu (< 2 dong)" % p, file=sys.stderr)
            rc = 1
            continue
        kind = kind_of(meta, c)
        d = a.out or os.path.dirname(os.path.abspath(p))
        os.makedirs(d, exist_ok=True)
        base = os.path.join(d, os.path.splitext(os.path.basename(p))[0])
        if kind == "ODOM":
            s = plot_odom(p, meta, c, base + ".png")
            rows["ODOM"].append(odom_row(p, s))
            print("%s ODOM sq %g %s: cuoi (%.0f, %.0f) mm, sai so dong vong %.0f mm, th %.1f do -> %s.png" % (
                os.path.basename(p), s["canh"], s["chieu"], s["x1"], s["y1"], s["sai_so"], s["th_hn"], base))
        else:
            s = plot_nav(p, meta, c, base + ".png", M, a.zoom)
            rows["NAV"].append(nav_row(p, s))
            print("%s NAV dich (%.0f, %.0f): cuoi (%.0f, %.0f) mm, lech %.0f mm, %d node -> %s.png" % (
                os.path.basename(p), s["goal"][0], s["goal"][1], s["x1"], s["y1"], s["err"], s["n_node"], base))
        write_md(p, base + ".md", base + ".png", meta, kind, s)
    if a.tong:
        out = ["# Tổng hợp ODOM / NAV", ""]
        if rows["ODOM"]:
            out += ["## ODOM (bước 7)", "", odom_table_header()] + rows["ODOM"] + [""]
        if rows["NAV"]:
            out += ["## NAV (bước 8)", "", nav_table_header()] + rows["NAV"] + [""]
        with open(a.tong, "w", encoding="utf-8") as f:
            f.write("\n".join(out))
    return rc


if __name__ == "__main__":
    sys.exit(main())
