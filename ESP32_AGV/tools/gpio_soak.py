#!/usr/bin/env python3
"""gpio_soak.py - bai thu LAP LAI duong GPIO Pi -> ESP32 (EN = GPIO22, IO0 = GPIO17, UART4).

MUC DICH: tra loi cau hoi "vi sao EN luc an luc khong" bang SO LIEU, khong bang dong ho VOM.
Do tay 20/12 17:42-17:46 cho thay chan header Pi (15) xuong 0,24 V va HV3 cua module BSS138 cung
xuong, nhung chan EN cua ESP KHONG xuong -> nghi doan HV3 -> R52 -> ESP_EN tiep xuc chap chon.
Script nay LAP LAI phep thu nhieu lan va ghi tung luot ra CSV de thay ti le an / truot va xem loi
co thanh CHUOI (chap chon) hay HONG HAN (khong bao gio an).

KHONG DOI gi ve phan cung: trinh tu chan + thang xung EN van la cua `pi_link/agvlink/esp_boot.py`,
script chi GOI lai. KHONG nap firmware (khong `write_flash`), KHONG gui lenh chuyen dong, KHONG sudo
ngoai `systemctl` (dung chung hang rao 4 dich vu cua flash_gpio.with_service_stopped).

BO BAI:
  A  EN co THAT SU xuong khong - do bang PHAN MEM: giu EN LOW `hold` giay, trong luc do van gui
     `$PING` qua UART4. ESP IM (khong khung nao hop le checksum) = EN dang giu reset; con tra
     `$ACK` = EN KHONG an (chip van chay). Nha EN roi doc log khoi dong -> `classify_boot`:
     `VUA_BOOT` ($BOOT / rst:0x..) = tron ven mot lan reset.
  B  Reset ve app bang CHINH `esp_boot.reset_and_verify` (nhu `Agvflash --reset-only`), ghi lai
     BAC XUNG da an (2000 / 3000 / 5000 ms).
  C  Vao DOWNLOAD (`enter_download`) roi chi `read_mac` - MOT LENH DOC, khong ghi flash - roi reset
     ve app ngay.
  D  IO0: keo LOW, DOC LAI muc that o chan (GPLEV), nha, doc lai. Tach loi IO0 khoi loi EN.
  E  Chat luong UART luc app chay: dem khung hop le / sai checksum trong `--giay-e` giay.

Cac bai duoc XEN KE theo vong (A,B,A,C,A,D,...) de thay loi co theo thoi gian / nhiet do khong.
Moi luot = MOT dong CSV trong `data/<ngay>/gpio_soak/`.

AN TOAN:
  - dung 4 dich vu (agv-loc, agv-map, agv-tag, agv-link) truoc, bat lai sau - ke ca khi loi / Ctrl+C;
  - KHONG `write_flash`, KHONG lenh chuyen dong, KHONG doi `flash_gpio.py` / `esp_boot.py`;
  - ESP ket ngoai app (DOWNLOAD / im lang) `--toi-da-ket` lan LIEN TIEP -> DUNG ca bo bai, de nguyen;
  - ket thuc luon co mot lan reset ve app + cho agv-link len PROTO.
"""

import csv
import datetime
import os
import sys
import time

_HERE = os.path.dirname(os.path.abspath(__file__))
_REPO = os.path.dirname(os.path.dirname(_HERE))
_PI_LINK = os.path.join(_REPO, "pi_link")
for _p in (_PI_LINK, _HERE):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from agvlink.help_fmt import make_parser        # noqa: E402
from agvlink import esp_boot                    # noqa: E402
from agvlink import termrec                     # noqa: E402
import flash_gpio as fg                         # noqa: E402

BAI_TAT_CA = "ABCDE"
HOLD_LADDER_S = (0.5, 2.0, 5.0)     # bai A: xen ke ba do dai giu EN
SAU_HOLD_S = esp_boot.BOOT_READ_S   # doc log khoi dong sau khi nha EN
NGHI_S = 0.6                        # nghi giua hai luot (cho firmware vao vong lap on dinh)
PING_AT_S = 0.3                     # gui $PING sau bay nhieu giay trong moi lat doc
CSV_COT = ("stt", "bai", "gio", "t_s", "tham_so", "an", "ket_qua", "bac_ms", "chi_tiet")


def log(msg):
    print("gpio_soak: %s" % msg, flush=True)


def err(msg):
    print("gpio_soak: %s" % msg, file=sys.stderr, flush=True)


# ---------------------------------------------------------------- dem khung tren UART

def dem_khung(text):
    """(so khung checksum DUNG, so khung checksum SAI) trong mot doan van ban UART."""
    ok = bad = 0
    for ln in (text or "").replace("\r", "\n").split("\n"):
        ln = ln.strip()
        if not ln.startswith("$") or "*" not in ln:
            continue
        dung, _ = termrec.checksum_ok(ln)
        if dung:
            ok += 1
        else:
            bad += 1
    return ok, bad


# ---------------------------------------------------------------- ghi CSV

class So:
    """Ghi tung luot ra CSV + dem ket qua theo bai."""

    def __init__(self, path, t0):
        self.path = path
        self.t0 = t0
        self.stt = 0
        self.tong = {}          # bai -> [so luot, so lan an]
        os.makedirs(os.path.dirname(path), exist_ok=True)
        self.f = open(path, "w", newline="", encoding="utf-8")
        self.w = csv.writer(self.f)
        self.w.writerow(CSV_COT)
        self.f.flush()

    def ghi(self, bai, tham_so, an, ket_qua, bac_ms="", chi_tiet=""):
        self.stt += 1
        d = self.tong.setdefault(bai, [0, 0])
        d[0] += 1
        d[1] += 1 if an else 0
        self.w.writerow([self.stt, bai, datetime.datetime.now().strftime("%H:%M:%S"),
                         "%.1f" % (time.monotonic() - self.t0), tham_so, 1 if an else 0,
                         ket_qua, bac_ms, chi_tiet])
        self.f.flush()
        log("[%s #%d] %s -> %s%s %s" % (bai, d[0], tham_so, "AN" if an else "TRUOT",
                                        (" bac %s ms" % bac_ms) if bac_ms else "", ket_qua))

    def dong(self):
        self.f.close()

    def bang(self):
        out = ["bai | luot | an | truot | % an"]
        for bai in sorted(self.tong):
            n, a = self.tong[bai]
            out.append("%3s | %4d | %2d | %5d | %5.1f" % (bai, n, a, n - a, 100.0 * a / n if n else 0.0))
        return out


# ---------------------------------------------------------------- tung bai

def bai_a(pins, rdr, hold_s, so):
    """A: giu EN LOW `hold_s` giay (co PING trong luc giu), nha, doc log khoi dong."""
    rdr.before_reset()
    pins.uart_gpio()
    pins.boot_release()                 # IO0 HIGH -> het reset thi boot app, khong vao DOWNLOAD
    muc, _, _ = pins.boot_level(1)
    pins.en_low()
    giu = rdr.read(hold_s)
    pins.en_release()
    sau = rdr.read(SAU_HOLD_S)
    ok_giu, bad_giu = dem_khung(giu)
    kind = esp_boot.classify_boot(sau)
    if ok_giu:
        ket, an = "EN_KHONG_AN", False
    elif kind == esp_boot.VUA_BOOT:
        ket, an = "VUA_BOOT", True
    else:
        ket, an = kind, False
    so.ghi("A", "giu=%.1fs" % hold_s, an, ket,
           chi_tiet="io0=%d khung_giu=%d/%d | %s" % (muc, ok_giu, bad_giu, esp_boot.boot_summary(sau)))
    return kind


def bai_b(pins, rdr, so, en_idle_high, steps_s):
    """B: reset ve app bang esp_boot.reset_and_verify (nhu --reset-only), ghi bac xung da an."""
    ok, tries = esp_boot.reset_and_verify(
        pins, read_boot=lambda: rdr.read(SAU_HOLD_S), log=None,
        before_reset=rdr.before_reset, en_idle_high=en_idle_high, strict=True, steps_s=steps_s)
    lan, kind, tom, pw = tries[-1]
    so.ghi("B", "thang=%s" % "/".join("%.0f" % (x * 1000) for x in steps_s), ok, kind,
           bac_ms="%.0f" % (pw * 1000), chi_tiet="lan=%d | %s" % (lan, tom))
    return kind


def bai_c(pins, rdr, so, en_idle_high, probe, nap_steps_s):
    """C: vao DOWNLOAD + read_mac (KHONG write_flash), roi reset ve app."""
    rdr.close()                         # mot tien trinh moi duoc giu cong
    ok, tried, bac = fg.enter_download(pins, probe, en_idle_high=en_idle_high,
                                       steps_s=nap_steps_s, logf=log)
    lan, pw, rc, kind = tried[-1]
    so.ghi("C", "read_mac", ok, kind, bac_ms="%.0f" % ((bac or pw) * 1000),
           chi_tiet="lan=%d rc=%d" % (lan, rc))
    kq = bai_b(pins, rdr, so, en_idle_high, esp_boot.EN_PULSE_RESET_STEPS_S)
    return kq


def bai_d(pins, so, giu_s=0.3):
    """D: keo IO0 LOW, doc lai muc that o chan; nha, doc lai. Chi DOC thanh ghi GPLEV."""
    pins.boot_low()
    time.sleep(giu_s)
    thap = pins.mux.get_level(pins.pins.boot)
    pins.boot_release()
    cao, lan, giay = pins.boot_level(1)
    an = (thap == 0 and cao == 1)
    so.ghi("D", "giu=%.1fs" % giu_s, an, "IO0_OK" if an else "IO0_SAI",
           chi_tiet="muc_low=%d muc_nha=%d (%d lan doc, %.3f s)" % (thap, cao, lan, giay))
    return an


def bai_e(rdr, so, giay):
    """E: chat luong UART luc app chay - dem khung dung / sai checksum."""
    rdr.before_reset()
    t0 = time.monotonic()
    buf = ""
    while time.monotonic() - t0 < giay:
        buf += rdr.read(min(2.0, giay - (time.monotonic() - t0)))
    ok, bad = dem_khung(buf)
    an = (ok > 0 and bad == 0)
    so.ghi("E", "%.0fs" % giay, an, "KHUNG_SACH" if an else ("CO_KHUNG_LOI" if bad else "KHONG_CO_KHUNG"),
           chi_tiet="khung_dung=%d khung_sai=%d (%.1f khung/s)" % (ok, bad, ok / giay if giay else 0))
    return ok, bad


# ---------------------------------------------------------------- bo bai

def lich(bai, lan_a, lan_b, lan_c, lan_d, giu_s=HOLD_LADDER_S):
    """Danh sach luot da XEN KE: A chen giua cac bai khac de thay loi theo thoi gian."""
    giu_s = tuple(giu_s) or HOLD_LADDER_S
    nhom = []
    if "A" in bai:
        nhom += [("A", giu_s[i % len(giu_s)]) for i in range(lan_a)]
    khac = ([("B", None)] * (lan_b if "B" in bai else 0)
            + [("C", None)] * (lan_c if "C" in bai else 0)
            + [("D", None)] * (lan_d if "D" in bai else 0))
    if not nhom:
        return khac
    if not khac:
        return nhom
    buoc = max(1, len(nhom) // (len(khac) + 1))
    out, j = [], 0
    for i, x in enumerate(nhom):
        out.append(x)
        if (i + 1) % buoc == 0 and j < len(khac):
            out.append(khac[j])
            j += 1
    out += khac[j:]
    return out


def chay(args, so, pins, port, en_idle_high, probe):
    rdr = esp_boot.BootLogReader(port, seconds=SAU_HOLD_S, ping_at=PING_AT_S, log=err)
    han = time.monotonic() + args.max_phut * 60.0
    ket_lien_tiep = 0
    dung_vi = None
    try:
        for bai, tham in lich(args.bai, args.lan_a, args.lan_b, args.lan_c, args.lan_d, args.giu):
            if time.monotonic() > han:
                dung_vi = "het thoi gian %.0f phut" % args.max_phut
                break
            if bai == "A":
                kind = bai_a(pins, rdr, tham, so)
            elif bai == "B":
                kind = bai_b(pins, rdr, so, en_idle_high, esp_boot.EN_PULSE_RESET_STEPS_S)
            elif bai == "C":
                kind = bai_c(pins, rdr, so, en_idle_high, probe, esp_boot.EN_PULSE_NAP_STEPS_S)
            else:
                bai_d(pins, so)
                kind = esp_boot.VUA_BOOT
            if kind in (esp_boot.DOWNLOAD, esp_boot.IM_LANG):
                ket_lien_tiep += 1
                if ket_lien_tiep >= args.toi_da_ket:
                    dung_vi = ("ESP ket ngoai app %d lan LIEN TIEP (%s) - dung bo bai, de nguyen"
                               % (ket_lien_tiep, kind))
                    break
            else:
                ket_lien_tiep = 0
            time.sleep(NGHI_S)
        if dung_vi is None and "E" in args.bai:
            bai_e(rdr, so, args.giay_e)
    finally:
        rdr.close()
    return dung_vi


def body(args, so, port, en_idle_high, probe):
    if not fg.uart_gate("truoc bo bai", logf=log, errf=err).nap_duoc:
        return 6
    pins = fg.open_pins()
    try:
        dung_vi = chay(args, so, pins, port, en_idle_high, probe)
        log("reset ve app lan cuoi")
        rdr = esp_boot.BootLogReader(port, seconds=SAU_HOLD_S, ping_at=PING_AT_S, log=err)
        try:
            ok, tries = esp_boot.reset_and_verify(
                pins, read_boot=lambda: rdr.read(SAU_HOLD_S), log=log,
                before_reset=rdr.before_reset, en_idle_high=en_idle_high, strict=True)
        finally:
            rdr.close()
        so.ghi("Z", "reset cuoi", ok, tries[-1][1], bac_ms="%.0f" % (tries[-1][3] * 1000),
               chi_tiet=tries[-1][2])
        if dung_vi:
            err("DUNG SOM: %s" % dung_vi)
        return 0 if (ok and not dung_vi) else 3
    finally:
        try:
            fg.release_pins(pins, en_idle_high)
            log("chan cuoi: %s" % pins.describe())
        except Exception as e:      # noqa: BLE001
            err("nha chan that bai: %r" % (e,))
        close = getattr(getattr(pins, "mux", None), "close", None)
        if close:
            close()


def dong_dry(args, port, csv_path):
    n = lich(args.bai, args.lan_a, args.lan_b, args.lan_c, args.lan_d, args.giu)
    dem = {}
    for b, _ in n:
        dem[b] = dem.get(b, 0) + 1
    return ["[--dry-run] cong UART  : %s" % port,
            "[--dry-run] chan       : EN = GPIO%d, IO0 = GPIO%d" % (fg.PIN_EN, fg.PIN_BOOT),
            "[--dry-run] dich vu    : stop %s roi bat lai" % ", ".join(fg.SERVICES_ALL),
            "[--dry-run] bo bai     : %s (%d luot)"
            % (", ".join("%s x%d" % (k, dem[k]) for k in sorted(dem)), len(n)),
            "[--dry-run] bai E      : %.0f s doc UART" % args.giay_e if "E" in args.bai else
            "[--dry-run] bai E      : bo qua",
            "[--dry-run] giu EN (A) : %s s" % ", ".join("%g" % x for x in args.giu),
            "[--dry-run] thang EN   : nap %s ms | reset %s ms"
            % ("/".join(str(x) for x in esp_boot.EN_PULSE_NAP_STEPS_MS),
               "/".join(str(x) for x in esp_boot.EN_PULSE_RESET_STEPS_MS)),
            "[--dry-run] CSV        : %s" % csv_path,
            "[--dry-run] KHONG write_flash, KHONG lenh chuyen dong, KHONG doi trinh tu chan"]


def main(argv=None):
    ap = make_parser(
        "gpio_soak.py", "Bai thu lap lai duong GPIO Pi -> ESP32 (EN / IO0 / UART4), ghi CSV tung luot",
        dung=["python3 ESP32_AGV/tools/gpio_soak.py [tuy chon]",
              "python3 ESP32_AGV/tools/gpio_soak.py --help"],
        vi_du=[("... -n", "chi in ke hoach, khong cham chan nao"),
               ("... --bai AE --lan-a 20", "chi chay bai A (20 luot) va bai E"),
               ("... --max-phut 20", "dong goi thoi gian 20 phut")],
        luu_y=["CO TAC DONG: dung 4 dich vu agv-* roi bat lai, va NHAY CHAN EN / IO0 cua ESP32.",
               "KHONG nap firmware, KHONG gui lenh chuyen dong - bai C chi chay `read_mac` (lenh DOC).",
               "Xe nen duoc KE BANH (firmware khoi dong lai nhieu lan trong bo bai).",
               "`--help` khong chay gi."],
        xem_them=["Agvflash --help", "docs/G3_GPIO_UART.md muc 13", "pi_link/tools/show_pins.py --help"],
    )
    ap.add_argument("-n", "--dry-run", action="store_true", help="Chi in ke hoach, khong cham gi")
    ap.add_argument("--bai", default=BAI_TAT_CA,
                    help="Cac bai can chay, vd AE (mac dinh: %s)" % BAI_TAT_CA)
    ap.add_argument("--lan-a", type=int, default=40, help="So luot bai A (mac dinh: 40)")
    ap.add_argument("--giu", default=",".join(str(x) for x in HOLD_LADDER_S),
                    help="Cac do dai giu EN cua bai A, giay, cach nhau bang dau phay (mac dinh: %s)"
                         % ",".join(str(x) for x in HOLD_LADDER_S))
    ap.add_argument("--lan-b", type=int, default=15, help="So luot bai B (mac dinh: 15)")
    ap.add_argument("--lan-c", type=int, default=10, help="So luot bai C (mac dinh: 10)")
    ap.add_argument("--lan-d", type=int, default=10, help="So luot bai D (mac dinh: 10)")
    ap.add_argument("--giay-e", type=float, default=120.0, help="So giay doc UART bai E (mac dinh: 120)")
    ap.add_argument("--max-phut", type=float, default=30.0,
                    help="Tran thoi gian ca bo bai, phut (mac dinh: 30)")
    ap.add_argument("--toi-da-ket", type=int, default=3,
                    help="So lan LIEN TIEP ESP ket ngoai app thi dung bo bai (mac dinh: 3)")
    ap.add_argument("--out", default=None, help="Thu muc ghi CSV (mac dinh: data/<ngay>/gpio_soak)")
    args = ap.parse_args(argv)

    try:
        args.giu = tuple(float(x) for x in str(args.giu).split(",") if x.strip())
    except ValueError:
        err("--giu phai la cac so giay cach nhau bang dau phay, vd 0.1,0.5,2")
        return 2
    if not args.giu or min(args.giu) <= 0:
        err("--giu phai co it nhat mot so > 0")
        return 2
    args.bai = "".join(ch for ch in args.bai.upper() if ch in BAI_TAT_CA)
    if not args.bai:
        err("--bai khong co bai nao hop le (chon trong %s)" % BAI_TAT_CA)
        return 2

    ngay = datetime.date.today().isoformat()
    out_dir = args.out or os.path.join(_REPO, "data", ngay, "gpio_soak")
    csv_path = os.path.join(out_dir, "soak_%s.csv" % datetime.datetime.now().strftime("%H%M%S"))
    port = fg.GPIO_PORT or fg.GPIO_PORT_TEXT

    if args.dry_run:
        for ln in dong_dry(args, port, csv_path):
            print(ln)
        return 0

    if not fg.require_port():
        return 2
    if not os.access(fg.GPIO_PORT, os.R_OK | os.W_OK):
        err("khong mo duoc %s bang quyen nguoi dung hien tai (can nhom dialout)." % fg.GPIO_PORT)
        return 2

    pio_dir = os.environ.get("PLATFORMIO_CORE_DIR") or os.path.expanduser("~/.platformio")
    py = os.path.join(pio_dir, "penv", "bin", "python")
    esptool = os.path.join(pio_dir, "packages", "tool-esptoolpy", "esptool.py")
    probe_cmd = fg.esptool_probe_cmd(py, esptool, fg.GPIO_PORT)
    if "C" in args.bai and not (os.path.exists(py) and os.path.exists(esptool)):
        err("thieu esptool (%s) - bo bai C" % esptool)
        args.bai = args.bai.replace("C", "")

    en_idle_high = fg.en_hold_high_cfg()
    t0 = time.monotonic()
    so = So(csv_path, t0)
    log("CSV: %s" % csv_path)
    try:
        rc = fg.with_service_stopped(fg.run_cmd, lambda: body(
            args, so, fg.GPIO_PORT, en_idle_high, lambda: fg.run_cmd_cap(probe_cmd)))
    finally:
        for ln in so.bang():
            log(ln)
        so.dong()
        log("CSV da ghi: %s (%d dong)" % (csv_path, so.stt))
    log("cho agv-link len PROTO...")
    proto_ok, st = fg.wait_proto()
    log("agv-link: %s (state=%s mode=%s)"
        % ("PROTO" if proto_ok else "CHUA LEN PROTO",
           (st or {}).get("state"), (st or {}).get("mode")))
    return rc if rc or proto_ok else 4


if __name__ == "__main__":
    sys.exit(main())
