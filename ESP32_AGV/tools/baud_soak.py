#!/usr/bin/env python3
"""baud_soak.py - do BAUD TOI DA cua duong GPIO (UART4 + module BSS138) bang cach THU DEN KHI LOI.

Vi sao can: muc 13.7 cua docs/G3_GPIO_UART.md ha baud nap 460800 -> 115200 bang mot phep TINH
(pull-up 10 kom + ~50 pF => tau ~0,5 us, suon len chiem ~50 % bit time o 460800), KHONG phai so do.
Hai lan 460800 that bai ngay 18/11 (muc 11) deu that bai LUON O 115200 ("No serial data received")
nen khong phai bang chung ve baud. Tu do den nay R50 da noi tat 0 om va day da di lai -> phai DO.

Diem then chot ve esptool v4.11 (doc trong esptool/__init__.py dong 781-887): voi `--before no_reset`
thi `initial_baud = min(115200, --baud)`, tuc esptool LUON BAT TAY O 115200, nap stub, roi moi
`change_baud(--baud)` cho phan truyen khoi. Vay baud cao CHI anh huong khoi du lieu, khong anh huong
buoc dong bo - va `NotImplementedInROMError` se bao ro neu ROM khong doi duoc baud.

HAI CHIEU:
  doc  ESP -> Pi: `read_flash 0x10000 <dai>` roi so sha256 voi firmware.bin cua ban k2. KHONG GHI GI.
  ghi  Pi -> ESP: `write_flash` DUNG anh k2 dang chay tren xe, kem `--verify`. Ghi lai dung bit cu.

AN TOAN:
  - dung 4 dich vu roi bat lai (hang rao chung `flash_gpio.with_service_stopped`);
  - vao DOWNLOAD qua CHINH `flash_gpio.enter_download` - KHONG viet lai trinh tu chan;
  - mot luot LOI -> nap lai k2 o `--baud-an-toan` roi moi thu tiep (khong de ESP ket);
  - ket thuc: nap lai k2 o baud an toan + reset ve app + cho PROTO.
"""

import csv
import datetime
import hashlib
import os
import re
import subprocess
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
import flash_gpio as fg                         # noqa: E402
import fwstore                                  # noqa: E402

BAN_MAC_DINH = "fm1.7.0-phong_thu_mac_dinh_sao_k2_5b81"
BAUDS_MAC_DINH = (115200, 230400, 460800, 921600, 1152000, 1500000, 2000000)
# Thang xung EN de vao DOWNLOAD trong luc do: bat dau 100 ms (bang chung gpio_soak 20/12: 168/168 an,
# 100 ms la du), van leo neu truot. KHONG doi thang trong esp_boot.
EN_STEPS_S = (0.1, 0.5, 2.0)
APP_ADDR = 0x10000
CSV_COT = ("stt", "baud", "chieu", "luot", "giay", "kbit_s", "ket_qua", "loi", "bac_en_ms")
_RE_LOI = re.compile(r"^.*(error|failed|invalid|timed out|timeout|does not match|mismatch).*$",
                     re.I | re.M)


def log(msg):
    print("baud_soak: %s" % msg, flush=True)


def err(msg):
    print("baud_soak: %s" % msg, file=sys.stderr, flush=True)


def dong_loi(out):
    """Dong loi DANG KE dau tien trong dau ra cua esptool (de ghi vao CSV)."""
    m = _RE_LOI.search(out or "")
    return (m.group(0).strip()[:160] if m else "").replace(",", ";")


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for khoi in iter(lambda: f.read(1 << 16), b""):
            h.update(khoi)
    return h.hexdigest()


# ---------------------------------------------------------------- lenh esptool

def cmd_doc(py, esptool, port, baud, dai, ra):
    """ESP -> Pi: doc vung app ra file. Lenh DOC, khong ghi gi len chip."""
    return [py, esptool, "--chip", "esp32", "--port", port, "--baud", str(baud),
            "--before", "no_reset", "--after", "no_reset",
            "read_flash", hex(APP_ADDR), str(dai), ra]


def cmd_ghi(py, esptool, port, baud, files):
    """Pi -> ESP: ghi DUNG anh k2 dang chay, kem --verify (so hash tung doan sau khi ghi)."""
    return [py, esptool, "--chip", "esp32", "--port", port, "--baud", str(baud),
            "--before", "no_reset", "--after", "no_reset",
            "write_flash", "--verify", "-z", "--flash_mode", "dio", "--flash_freq", "40m",
            "--flash_size", "detect"] + files


# ---------------------------------------------------------------- mot luot

def mot_luot(pins, cmd, en_idle_high, kiem=None):
    """Vao DOWNLOAD (thang xung EN) roi chay `cmd`, do THOI GIAN cua chinh lenh do.

    Dung `flash_gpio.enter_download`: lenh can do DONG VAI TRO `probe()`, nen moi bac cua thang xung
    chay lenh dung mot lan va `classify_probe` noi ro vi sao truot (0x24 = ESP van chay app -> LO EN,
    khong phai loi baud).

    `kiem()` (tuy chon) chay sau khi lenh rc = 0: tra ve (True, "") | (False, "ly do") - dung de so
    sha256 cua file vua doc. Tra ve (dat, giay, ly_do, bac_en_ms).
    """
    bam = {"giay": 0.0, "out": "", "rc": -1}

    def probe():
        t0 = time.monotonic()
        rc, out = fg.run_cmd_cap(cmd)
        bam["giay"] = time.monotonic() - t0
        bam["out"], bam["rc"] = out, rc
        return rc, out

    ok, tried, bac = fg.enter_download(pins, probe, en_idle_high=en_idle_high,
                                       steps_s=EN_STEPS_S, logf=log)
    bac_ms = "%.0f" % ((bac if bac is not None else tried[-1][1]) * 1000)
    if not ok:
        return False, bam["giay"], (dong_loi(bam["out"]) or tried[-1][3]), bac_ms
    if kiem is not None:
        dat, vi_sao = kiem()
        if not dat:
            return False, bam["giay"], vi_sao, bac_ms
    return True, bam["giay"], "", bac_ms


# ---------------------------------------------------------------- bo bai

class So:
    def __init__(self, path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        self.path = path
        self.stt = 0
        self.hang = []
        self.f = open(path, "w", newline="", encoding="utf-8")
        self.w = csv.writer(self.f)
        self.w.writerow(CSV_COT)
        self.f.flush()

    def ghi(self, baud, chieu, luot, giay, byte_n, dat, loi, bac_ms):
        self.stt += 1
        kbit = (byte_n * 8.0 / 1000.0 / giay) if giay > 0 else 0.0
        self.w.writerow([self.stt, baud, chieu, luot, "%.1f" % giay, "%.0f" % kbit,
                         "DAT" if dat else "LOI", loi, bac_ms])
        self.f.flush()
        self.hang.append((baud, chieu, dat, giay, kbit))
        log("[%s %d #%d] %.1f s, %.0f kbit/s -> %s%s"
            % (chieu, baud, luot, giay, kbit, "DAT" if dat else "LOI",
               (" | " + loi) if loi else ""))

    def dong(self):
        self.f.close()

    def bang(self):
        gom = {}
        for baud, chieu, dat, giay, kbit in self.hang:
            d = gom.setdefault((baud, chieu), [0, 0, 0.0, 0.0])
            d[0] += 1
            d[1] += 1 if dat else 0
            if dat:
                d[2] += giay
                d[3] += kbit
        out = ["baud     | chieu | luot | dat | giay TB | kbit/s TB"]
        for (baud, chieu) in sorted(gom):
            n, a, tg, kb = gom[(baud, chieu)]
            out.append("%8d | %-5s | %4d | %3d | %7s | %s"
                       % (baud, chieu, n, a, "%.1f" % (tg / a) if a else "-",
                          "%.0f" % (kb / a) if a else "-"))
        return out


def nap_an_toan(pins, py, esptool, port, baud, files, en_idle_high, vi_sao):
    """Nap lai k2 o baud DA BIET TOT sau mot luot loi - khong de ESP ket voi flash dang do."""
    log("nap lai k2 o baud an toan %d (%s)" % (baud, vi_sao))
    dat, giay, loi, _ = mot_luot(pins, cmd_ghi(py, esptool, port, baud, files), en_idle_high)
    if dat:
        log("nap lai k2 DAT (%.1f s)" % giay)
    else:
        err("NAP LAI K2 KHONG DAT: %s - DUNG bo bai, de nguyen de nguoi dung xem" % loi)
    return dat


def chay(args, so, pins, port, en_idle_high, py, esptool, files, fw_bin, tmp_doc):
    dai = os.path.getsize(fw_bin)
    sha_mong = sha256_file(fw_bin)
    log("vung app 0x%05x, dai %d B, sha256 %s" % (APP_ADDR, dai, sha_mong[:16]))
    han = time.monotonic() + args.max_phut * 60.0
    cao_nhat = {"doc": None, "ghi": None}
    loi_dau = {"doc": None, "ghi": None}
    dung_vi = None

    for baud in args.bauds:
        for chieu in args.chieu:
            if loi_dau[chieu] is not None:
                continue                        # chieu nay da gap nac loi -> khong tang nua
            if time.monotonic() > han:
                dung_vi = "het thoi gian %.0f phut" % args.max_phut
                break
            if chieu == "doc":
                cmd = cmd_doc(py, esptool, port, baud, dai, tmp_doc)
                byte_n = dai

                def kiem():
                    try:
                        got = sha256_file(tmp_doc)
                    except OSError as e:
                        return False, "khong doc duoc file vua tai: %r" % (e,)
                    return (got == sha_mong, "" if got == sha_mong
                            else "sha256 SAI: %s != %s" % (got[:16], sha_mong[:16]))
            else:
                cmd = cmd_ghi(py, esptool, port, baud, files)
                byte_n = sum(os.path.getsize(f) for f in files[1::2])
                kiem = None

            so_loi = 0
            for luot in range(1, args.luot + 1):
                dat, giay, loi, bac = mot_luot(pins, cmd, en_idle_high, kiem)
                so.ghi(baud, chieu, luot, giay, byte_n, dat, loi, bac)
                if not dat:
                    so_loi += 1
                    if not nap_an_toan(pins, py, esptool, port, args.baud_an_toan, files,
                                       en_idle_high, "sau luot loi %d/%d" % (baud, luot)):
                        return "nap lai k2 that bai", cao_nhat, loi_dau
            if so_loi:
                log("nac %d chieu %s co %d/%d luot loi -> thu lai %d luot de loai tru nhieu ngau nhien"
                    % (baud, chieu, so_loi, args.luot, args.luot))
                for luot in range(args.luot + 1, 2 * args.luot + 1):
                    dat, giay, loi, bac = mot_luot(pins, cmd, en_idle_high, kiem)
                    so.ghi(baud, chieu, luot, giay, byte_n, dat, loi, bac)
                    if not dat:
                        so_loi += 1
                        if not nap_an_toan(pins, py, esptool, port, args.baud_an_toan, files,
                                           en_idle_high, "sau luot loi lap lai"):
                            return "nap lai k2 that bai", cao_nhat, loi_dau
                loi_dau[chieu] = baud
                log("=> nac LOI DAU TIEN cua chieu %s = %d baud (%d luot loi)" % (chieu, baud, so_loi))
            else:
                cao_nhat[chieu] = baud
        if dung_vi:
            break
    return dung_vi, cao_nhat, loi_dau


def body(args, so, port, en_idle_high, py, esptool, files, fw_bin, tmp_doc):
    if not fg.uart_gate("truoc bo bai", logf=log, errf=err).nap_duoc:
        return 6
    pins = fg.open_pins()
    try:
        dung_vi, cao_nhat, loi_dau = chay(args, so, pins, port, en_idle_high, py, esptool,
                                          files, fw_bin, tmp_doc)
        log("nap lai k2 lan cuoi o baud an toan %d" % args.baud_an_toan)
        cuoi = nap_an_toan(pins, py, esptool, port, args.baud_an_toan, files, en_idle_high, "ket thuc")
        rdr = esp_boot.BootLogReader(port, seconds=esp_boot.BOOT_READ_S, log=err)
        try:
            ok, tries = esp_boot.reset_and_verify(
                pins, read_boot=lambda: rdr.read(esp_boot.BOOT_READ_S), log=log,
                before_reset=rdr.before_reset, en_idle_high=en_idle_high, strict=True)
        finally:
            rdr.close()
        log("reset ve app: %s (%s)" % ("DAT" if ok else "KHONG DAT", tries[-1][2]))
        for chieu in args.chieu:
            log("chieu %-3s: nac cao nhat DAT = %s | nac LOI dau tien = %s"
                % (chieu, cao_nhat.get(chieu) or "-", loi_dau.get(chieu) or "(chua gap)"))
        if dung_vi:
            err("DUNG SOM: %s" % dung_vi)
        return 0 if (cuoi and ok and not dung_vi) else 3
    finally:
        try:
            fg.release_pins(pins, en_idle_high)
            log("chan cuoi: %s" % pins.describe())
        except Exception as e:      # noqa: BLE001
            err("nha chan that bai: %r" % (e,))
        close = getattr(getattr(pins, "mux", None), "close", None)
        if close:
            close()


def main(argv=None):
    ap = make_parser(
        "baud_soak.py", "Do baud toi da cua duong GPIO (UART4 + BSS138) bang cach thu den khi loi",
        dung=["python3 ESP32_AGV/tools/baud_soak.py [tuy chon]",
              "python3 ESP32_AGV/tools/baud_soak.py --help"],
        vi_du=[("... -n", "chi in ke hoach, khong cham chan nao"),
               ("... --chieu doc", "chi thu chieu ESP -> Pi (khong ghi flash)"),
               ("... --bauds 460800,921600 --luot 3", "chi hai nac, moi nac 3 luot")],
        luu_y=["CO TAC DONG: dung 4 dich vu agv-* roi bat lai, nhay chan EN / IO0,",
               "  va chieu `ghi` GHI FLASH (dung anh k2 dang chay tren xe, kem --verify).",
               "Xe phai duoc KE BANH. Luot loi -> tu nap lai k2 o `--baud-an-toan`.",
               "`--help` khong chay gi."],
        xem_them=["Agvflash --help", "gpio_soak.py --help", "docs/G3_GPIO_UART.md muc 13.7"],
    )
    ap.add_argument("-n", "--dry-run", action="store_true", help="Chi in ke hoach, khong cham gi")
    ap.add_argument("--ban", default=BAN_MAC_DINH, help="Ten ban trong kho firmware (mac dinh: k2)")
    ap.add_argument("--bauds", default=",".join(str(b) for b in BAUDS_MAC_DINH),
                    help="Cac nac baud, cach nhau bang dau phay (mac dinh: %s)"
                         % ",".join(str(b) for b in BAUDS_MAC_DINH))
    ap.add_argument("--chieu", default="doc,ghi",
                    help="Chieu can thu: doc (ESP->Pi), ghi (Pi->ESP) (mac dinh: doc,ghi)")
    ap.add_argument("--luot", type=int, default=3, help="So luot moi nac (mac dinh: 3)")
    ap.add_argument("--baud-an-toan", type=int, default=115200,
                    help="Baud da biet tot, dung de nap lai sau khi loi (mac dinh: 115200)")
    ap.add_argument("--max-phut", type=float, default=45.0,
                    help="Tran thoi gian ca bo bai, phut (mac dinh: 45)")
    ap.add_argument("--out", default=None, help="Thu muc ghi CSV (mac dinh: data/<ngay>/baud_soak)")
    args = ap.parse_args(argv)

    try:
        args.bauds = tuple(int(x) for x in str(args.bauds).split(",") if x.strip())
    except ValueError:
        err("--bauds phai la cac so nguyen cach nhau bang dau phay")
        return 2
    args.chieu = tuple(c for c in str(args.chieu).split(",") if c.strip() in ("doc", "ghi"))
    if not args.bauds or not args.chieu:
        err("--bauds / --chieu rong")
        return 2

    ban = fwstore.doc(args.ban) if fwstore.co_ban(args.ban) else None
    thu_muc = fwstore.thu_muc(args.ban)
    fw_bin = os.path.join(thu_muc, "firmware.bin")
    if not os.path.isfile(fw_bin):
        err("khong thay %s - ban '%s' co trong kho khong?" % (fw_bin, args.ban))
        return 2
    pio_dir = os.environ.get("PLATFORMIO_CORE_DIR") or os.path.expanduser("~/.platformio")
    py = os.path.join(pio_dir, "penv", "bin", "python")
    esptool = os.path.join(pio_dir, "packages", "tool-esptoolpy", "esptool.py")
    files = fg.flash_files(thu_muc, pio_dir)
    port = fg.GPIO_PORT or fg.GPIO_PORT_TEXT
    ngay = datetime.date.today().isoformat()
    out_dir = args.out or os.path.join(_REPO, "data", ngay, "baud_soak")
    csv_path = os.path.join(out_dir, "baud_%s.csv" % datetime.datetime.now().strftime("%H%M%S"))

    if args.dry_run:
        for ln in ["[--dry-run] ban        : %s (%s)" % (args.ban, thu_muc),
                   "[--dry-run] cong UART  : %s" % port,
                   "[--dry-run] chieu      : %s" % ", ".join(args.chieu),
                   "[--dry-run] bauds      : %s" % ", ".join(str(b) for b in args.bauds),
                   "[--dry-run] luot/nac   : %d (loi thi lap lai them %d)" % (args.luot, args.luot),
                   "[--dry-run] thang EN   : %s ms"
                   % "/".join("%.0f" % (x * 1000) for x in EN_STEPS_S),
                   "[--dry-run] baud an toan: %d" % args.baud_an_toan,
                   "[--dry-run] doc        : read_flash 0x%05x %d" % (APP_ADDR, os.path.getsize(fw_bin)),
                   "[--dry-run] ghi        : write_flash --verify -z (%d B, 4 doan)"
                   % sum(os.path.getsize(f) for f in files[1::2]),
                   "[--dry-run] CSV        : %s" % csv_path]:
            print(ln)
        return 0

    if not fg.require_port():
        return 2
    for f in [py, esptool] + files[1::2]:
        if not os.path.exists(f):
            err("thieu file %s" % f)
            return 2
    if ban is not None and ban.get("sha256", {}).get("firmware.bin") not in (None, sha256_file(fw_bin)):
        err("sha256 firmware.bin KHONG khop fm.json - dung lai, khong ghi flash")
        return 2

    en_idle_high = fg.en_hold_high_cfg()
    tmp_doc = os.path.join(out_dir, ".read_flash.tmp")
    os.makedirs(out_dir, exist_ok=True)
    so = So(csv_path)
    log("CSV: %s" % csv_path)
    try:
        rc = fg.with_service_stopped(fg.run_cmd, lambda: body(
            args, so, fg.GPIO_PORT, en_idle_high, py, esptool, files, fw_bin, tmp_doc))
    finally:
        for ln in so.bang():
            log(ln)
        so.dong()
        if os.path.exists(tmp_doc):
            os.remove(tmp_doc)
        log("CSV da ghi: %s (%d dong)" % (csv_path, so.stt))
    log("cho agv-link len PROTO...")
    proto_ok, st = fg.wait_proto()
    log("agv-link: %s (state=%s mode=%s)"
        % ("PROTO" if proto_ok else "CHUA LEN PROTO", (st or {}).get("state"), (st or {}).get("mode")))
    return rc if rc or proto_ok else 4


if __name__ == "__main__":
    sys.exit(main())
