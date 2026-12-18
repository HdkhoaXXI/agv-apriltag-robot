#!/usr/bin/env python3
"""plot_pwr.py - ve PNG + bang tom tat .md tu CSV loai PWR cua Agvterm (env new_t09_power).

  python3 analysis/plot_pwr.py data/2026-11-24/pwr_135030.csv            # 1 luot 1 hinh
  python3 analysis/plot_pwr.py data/2026-11-24/pwr_*.csv --gop           # gop 4 luot vao 1 hinh

Cot CSV (ban 5.22): t_ms, bat3s_mV, cur_mA, pow_mW, bat1s_mV, v_dat_mm_s, x_mm, y_mm, th_deg,
pwmL_pct, pwmR_pct. BA cot bat3s_mV / cur_mA / pow_mW RONG = mat INA219 (KHONG phai pin 0 V).

Dinh nghia:
  dung yen  = |pwmL| < 1 va |pwmR| < 1          ap ho tai = trung vi bat3s_mV khi dung yen
  pha tang toc = ACCEL_MS dau moi lan chuyen dung yen -> chay (vung to mau tren hinh)
  sut       = (ap dung yen ngay truoc do) - bat3s_mV, lay lon nhat trong ca luot

LUU Y: INA_SHUNT_OHM / INA_MAX_A CHUA HIEU CHUAN -> cot dong / cong suat chi dung de SO SANH
TUONG DOI giua cac luot, khong phai so do tuyet doi. Ap bus (bat3s_mV) co doi chieu dong ho.
"""
import os
import sys
_PI_LINK = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "pi_link")
if _PI_LINK not in sys.path:
    sys.path.insert(0, _PI_LINK)
from agvlink.help_fmt import make_parser  # noqa: E402

import statistics  # noqa: E402

import matplotlib  # noqa: E402
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

plt.rcParams["font.family"] = "DejaVu Sans"
plt.rcParams["axes.unicode_minus"] = False

PWM_IDLE_PCT = 1.0        # |pwm| nho hon = coi nhu dung yen
ACCEL_MS = 1000           # do dai pha tang toc danh dau tren hinh
NGUONG_LOW_MV = 10500     # de xuat PHA B (chua code)
NGUONG_CRIT_MV = 9900


def read_csv(path):
    """-> (meta, list[dict]) ; gia tri so de nguyen chuoi, '' = khong co so do."""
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
            rows.append(dict(zip(header, line.split(","))))
    return meta, rows


def dung_yen(r):
    try:
        return abs(float(r["pwmL_pct"])) < PWM_IDLE_PCT and abs(float(r["pwmR_pct"])) < PWM_IDLE_PCT
    except (KeyError, ValueError):
        return False


def pha_tang_toc(rows):
    """Cac khoang (t_bat_dau, t_ket_thuc) ms: ACCEL_MS dau moi lan roi trang thai dung yen."""
    ra = []
    truoc_dung = True
    for r in rows:
        t = int(r["t_ms"])
        nay_dung = dung_yen(r)
        if truoc_dung and not nay_dung:
            ra.append((t, t + ACCEL_MS))
        truoc_dung = nay_dung
    return ra


def do_luot(path):
    """Tinh moi so cua 1 luot. Tra dict; 'loi' khac None = khong dung duoc."""
    meta, rows = read_csv(path)
    d = {"ten": os.path.basename(path), "meta": meta, "rows": rows, "loi": None}
    co = [r for r in rows if r.get("bat3s_mV")]
    if not co:
        d["loi"] = "khong co so do bat3s_mV nao (mat INA219 ca luot?)"
        return d
    t_cuoi = int(rows[-1]["t_ms"])
    mv = [int(r["bat3s_mV"]) for r in co]
    ma = [int(r["cur_mA"]) for r in co if r.get("cur_mA")]
    nghi = [(int(r["t_ms"]), int(r["bat3s_mV"])) for r in co if dung_yen(r)]
    chay = [(int(r["t_ms"]), int(r["bat3s_mV"]), int(r["cur_mA"]))
            for r in co if not dung_yen(r) and r.get("cur_mA")]
    dau = [v for t, v in nghi if t < 3000]
    cuoi = [v for t, v in nghi if t_cuoi - t < 3000]

    # sut lon nhat so voi ap dung yen NGAY TRUOC do
    sut, sut_t, sut_mv, sut_goc = 0, None, None, None
    moc = None
    for r in co:
        v, t = int(r["bat3s_mV"]), int(r["t_ms"])
        if dung_yen(r):
            moc = v
        elif moc is not None and moc - v > sut:
            sut, sut_t, sut_mv, sut_goc = moc - v, t, v, moc

    d.update(
        n_dong=len(rows), n_thieu=len(rows) - len(co), t_cuoi_ms=t_cuoi,
        ho_tai_mv=statistics.median([v for _, v in nghi]) if nghi else None,
        dau_mv=statistics.median(dau) if dau else None,
        cuoi_mv=statistics.median(cuoi) if cuoi else None,
        min_mv=min(mv), min_chay_mv=min([v for _, v, _ in chay]) if chay else None,
        sut_mv=sut, sut_t_ms=sut_t, sut_tai_mv=sut_mv, sut_goc_mv=sut_goc,
        i_max_ma=max(ma) if ma else None,
        i_tb_chay_ma=statistics.mean([c for _, _, c in chay]) if chay else None,
        n_duoi_low=sum(1 for v in mv if v < NGUONG_LOW_MV),
        n_duoi_crit=sum(1 for v in mv if v < NGUONG_CRIT_MV),
        accel=pha_tang_toc(rows),
    )
    return d


def ve(ds, png, tieu_de):
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(11, 7), sharex=True)
    mau = ["tab:blue", "tab:orange", "tab:green", "tab:red", "tab:purple"]
    for k, d in enumerate(ds):
        co = [r for r in d["rows"] if r.get("bat3s_mV")]
        t = [int(r["t_ms"]) / 1000.0 for r in co]
        ti = [int(r["t_ms"]) / 1000.0 for r in co if r.get("cur_mA")]
        nhan = "%s (%s)" % (d["meta"].get("muc_tieu", "?"), d["meta"].get("rpm", "?") + " rpm")
        c = mau[k % len(mau)]
        ax1.plot(t, [int(r["bat3s_mV"]) for r in co], lw=0.8, color=c, label=nhan)
        ax2.plot(ti, [int(r["cur_mA"]) for r in co if r.get("cur_mA")], lw=0.8, color=c, label=nhan)
        if len(ds) == 1:
            for a, b in d["accel"]:
                for ax in (ax1, ax2):
                    ax.axvspan(a / 1000.0, b / 1000.0, color="0.80", zorder=0)
            if d["ho_tai_mv"]:
                ax1.axhline(d["ho_tai_mv"], color="0.4", ls=":", lw=0.9,
                            label="ap ho tai %d mV" % d["ho_tai_mv"])
    ax1.axhline(NGUONG_LOW_MV, color="tab:orange", ls="--", lw=1.0,
                label="de xuat LOW %d mV" % NGUONG_LOW_MV)
    ax1.axhline(NGUONG_CRIT_MV, color="tab:red", ls="--", lw=1.0,
                label="de xuat CRIT %d mV" % NGUONG_CRIT_MV)
    ax1.set_ylabel("áp pin 3S (mV)")
    ax2.set_ylabel("dòng (mA) – CHƯA hiệu chuẩn")
    ax2.set_xlabel("thời gian (s)")
    for ax in (ax1, ax2):
        ax.grid(alpha=0.3)
    ax1.legend(fontsize=7, ncol=2, loc="lower left")
    if len(ds) == 1:
        ax1.set_title(tieu_de + "   (vùng xám = %.1f s đầu mỗi pha tăng tốc)" % (ACCEL_MS / 1000.0))
    else:
        ax1.set_title(tieu_de)
    fig.tight_layout()
    fig.savefig(png, dpi=200)
    plt.close(fig)


def bang_md(ds):
    r = ["| Lượt | Mục tiêu | v đặt | Áp đứng yên đầu / cuối | Áp hở tải (trung vị) | Áp nhỏ nhất | "
         "Sụt lớn nhất | I đỉnh* | I TB khi chạy* | mẫu < 10 500 / 9 900 mV | Thiếu số đo |",
         "|---|---|---|---|---|---|---|---|---|---|---|"]
    for d in ds:
        if d["loi"]:
            r.append("| %s | – | – | – | – | – | – | – | – | – | %s |" % (d["ten"], d["loi"]))
            continue
        m = d["meta"]
        r.append("| `%s` | %s | %s rpm | %s / %s mV | %s mV | %d mV | **%d mV** (t=%.1f s) | %s mA | %.0f mA | %d / %d | %d |" % (
            d["ten"], m.get("muc_tieu", "?"), m.get("rpm", "?"),
            "%d" % d["dau_mv"] if d["dau_mv"] else "–",
            "%d" % d["cuoi_mv"] if d["cuoi_mv"] else "–",
            "%d" % d["ho_tai_mv"] if d["ho_tai_mv"] else "–",
            d["min_mv"], d["sut_mv"], (d["sut_t_ms"] or 0) / 1000.0,
            d["i_max_ma"] if d["i_max_ma"] is not None else "–",
            d["i_tb_chay_ma"] or 0, d["n_duoi_low"], d["n_duoi_crit"], d["n_thieu"]))
    r.append("")
    r.append("\\* Dòng / công suất từ INA219 **CHƯA hiệu chuẩn** (`INA_SHUNT_OHM`, `INA_MAX_A`) – "
             "chỉ dùng so sánh tương đối giữa các lượt.")
    return "\n".join(r) + "\n"


def ghi_md(duong_dan, noi_dung):
    with open(duong_dan, "w", encoding="utf-8") as f:
        f.write(noi_dung)


def main():
    ap = make_parser(
        "plot_pwr.py", "Ve PNG + bang .md tu CSV PWR (do tai pin 3S, env new_t09_power)",
        dung=["python3 analysis/plot_pwr.py <csv> [csv...] [--gop] [--out THU_MUC]"],
        vi_du=[("... data/2026-11-24/pwr_135030.csv", "ve 1 luot"),
               ("... --gop data/2026-11-24/pwr_*.csv", "gop nhieu luot vao 1 hinh")],
        luu_y=["CO TAC DONG: ghi <ten>.png + <ten>.md canh file CSV (hoac --out).",
               "Dong / cong suat INA219 CHUA hieu chuan - chi so sanh tuong doi."],
        xem_them=["plot_odom.py --help", "docs/DO_PIN_3S_PHA_A.md"])
    ap.add_argument("csv", nargs="+")
    ap.add_argument("--gop", action="store_true", help="gop moi file vao 1 hinh (so sanh cac luot)")
    ap.add_argument("--out", help="thu muc xuat (mac dinh: canh file CSV)")
    args = ap.parse_args()

    ds = [do_luot(p) for p in args.csv]
    for d in ds:
        if d["loi"]:
            print("%s: %s" % (d["ten"], d["loi"]), file=sys.stderr)

    def outp(p, ten, ext):
        thu_muc = args.out or os.path.dirname(os.path.abspath(p))
        os.makedirs(thu_muc, exist_ok=True)
        return os.path.join(thu_muc, ten + ext)

    tot = [(p, d) for p, d in zip(args.csv, ds) if not d["loi"]]
    if not tot:
        return 1
    if args.gop:
        png = outp(args.csv[0], "pwr_gop", ".png")
        md = outp(args.csv[0], "pwr_gop", ".md")
        ve([d for _, d in tot], png, "Pin 3S khi chay hinh so 8 - %d luot" % len(tot))
        ghi_md(md, bang_md(ds))
        print("  -> %s\n  -> %s" % (png, md))
    else:
        for p, d in tot:
            ten = os.path.splitext(d["ten"])[0]
            png, md = outp(p, ten, ".png"), outp(p, ten, ".md")
            ve([d], png, "Pin 3S - %s (%s)" % (d["ten"], d["meta"].get("muc_tieu", "?")))
            ghi_md(md, bang_md([d]))
            print("  -> %s\n  -> %s" % (png, md))
    for _, d in tot:
        print("%s %-5s: ho tai %s mV | nho nhat %d mV | sut %d mV | I dinh %s mA | <10500: %d mau" % (
            d["ten"], d["meta"].get("muc_tieu", "?"), d["ho_tai_mv"], d["min_mv"],
            d["sut_mv"], d["i_max_ma"], d["n_duoi_low"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
