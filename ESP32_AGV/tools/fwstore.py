#!/usr/bin/env python3
"""fwstore.py - KHO FIRMWARE cua xe moi: moi ban mot thu muc `fm<x.y.z>` hoac `fm<x.y.z>-<tenphong>`.

Vi sao co kho: `.pio/build/<env>` bi build sau ghi de, va `.pio/` khong commit -> khong con
cach nao nap LAI dung bit da chay tren xe. Kho giu ban nap (4 file .bin) + file mo ta
(`fm.json` cho may doc, `MOTA.md` cho nguoi doc).

Cay thu muc:
    ESP32_AGV/firmware/
        README.md
        fm1.5.2/
            bootloader.bin  partitions.bin  boot_app0.bin  firmware.bin
            fm.json         MOTA.md

`fm.json` co `"khoa": true` -> KHONG ghi de duoc (`them()` tu choi, rc rieng). Cac file .bin
cung duoc chmod 0444. Muon thay ban da khoa thi dat TEN KHAC (vd fm1.5.3) - khong sua ban cu.

`boot_app0.bin` duoc COPY vao kho (goc o goi framework-arduinoespressif32 cua PlatformIO) de ban
nap tu du bo, khong phu thuoc phien ban goi PlatformIO dang cai.

Module nay KHONG cham phan cung, KHONG goi esptool, KHONG mo cong serial: chi copy / doc file
va bang sha256. Nguoi goi: ESP32_AGV/tools/flash_gpio.py (Agvflash).
"""

import hashlib
import json
import os
import re
import shutil
import subprocess
import time

# fm1.5.2 hoac fm1.6.0-<tenphong> (ban 1.6.0: PHONG NAP KEM - moi phong mot ban nap rieng).
# KHONG nhan fm1.5 hay 1.5.2. Phan sau dau '-': ten phong (a-z 0-9 _ - , toi da 24 ky tu nhu
# pi_map/xuat_phong.py) + '_<ma4>' (4 hex dau cua ma khung; trung ma4 thi du 8 hex) -> toi da 33.
TEN_RE = re.compile(r"^fm\d+\.\d+\.\d+(-[a-z0-9][a-z0-9_-]{0,32})?$")
META = "fm.json"
MOTA = "MOTA.md"
TEN_BOOT_APP0 = "boot_app0.bin"
# Thu tu y nhu flash_files() cua flash_gpio.py / flash_usb.sh
FILES = ("bootloader.bin", "partitions.bin", TEN_BOOT_APP0, "firmware.bin")
DIA_CHI = ("0x1000", "0x8000", "0xe000", "0x10000")
# File do chinh Agvflash ghi sau khi nap XONG - can cu duy nhat de biet ESP dang chay ban nao
# (firmware co bao $BOOT,<t_ms>,<fw>,... nhung agv-link khong luu lai dong do, va doc duoc no thi
#  phai GUI lenh / reset ESP - viec nay cong cu liet ke kho khong duoc lam).
NAP_CUOI_NAME = "fw_nap_cuoi.json"

_HERE = os.path.dirname(os.path.abspath(__file__))
KHO = os.path.normpath(os.path.join(_HERE, "..", "firmware"))     # ESP32_AGV/firmware
REPO = os.path.normpath(os.path.join(_HERE, "..", ".."))          # ~/codes_AGV

RC_KHOA = 8        # ban da khoa -> khong ghi de


class LoiKho(Exception):
    """Loi dung kho firmware (ten sai, ban khong co, ban da khoa, thieu file...)."""


# ------------------------------------------------------------------ ten + duong dan
def la_ten_ban(ten):
    """True neu `ten` co DANG mot ban firmware (fm1.5.2). Khong kiem ban co that hay khong."""
    return bool(TEN_RE.match(str(ten or "")))


def thu_muc(ten, kho=None):
    """Duong dan thu muc cua mot ban. Ten sai dang -> LoiKho."""
    if not la_ten_ban(ten):
        raise LoiKho("ten ban firmware phai co dang fm<x.y.z> hoac fm<x.y.z>-<tenphong> "
                     "(vd fm1.5.2, fm1.6.0-macdinh), khong phai %r" % (ten,))
    return os.path.join(kho or KHO, ten)


def co_ban(ten, kho=None):
    """True neu thu muc ban co va co fm.json."""
    try:
        d = thu_muc(ten, kho)
    except LoiKho:
        return False
    return os.path.isfile(os.path.join(d, META))


# ------------------------------------------------------------------ bang sha256
def sha256_file(path, chunk=1 << 16):
    """sha256 cua mot file (hex, chu thuong)."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(chunk), b""):
            h.update(b)
    return h.hexdigest()


def sha256_cua_thu_muc(d, files=FILES):
    """{ten file: sha256} cho cac file nap co trong thu muc."""
    return {n: sha256_file(os.path.join(d, n)) for n in files if os.path.isfile(os.path.join(d, n))}


# ------------------------------------------------------------------ doc kho
def doc(ten, kho=None):
    """Mo ta mot ban: noi dung fm.json + khoa `_dir`. Khong co ban -> LoiKho."""
    d = thu_muc(ten, kho)
    p = os.path.join(d, META)
    if not os.path.isfile(p):
        raise LoiKho("kho khong co ban %s (thieu %s)" % (ten, p))
    with open(p, "r", encoding="utf-8") as f:
        mt = json.load(f)
    mt["_dir"] = d
    mt.setdefault("ten", ten)
    return mt


def danh_sach(kho=None):
    """Moi ban trong kho, sap theo so phien ban tang dan. Ban doc loi bi BO QUA (khong lam do)."""
    k = kho or KHO
    ra = []
    for ten in sorted(os.listdir(k)) if os.path.isdir(k) else []:
        if not la_ten_ban(ten):
            continue
        try:
            ra.append(doc(ten, k))
        except Exception:       # noqa: BLE001 - fm.json hong thi coi nhu khong co ban do
            continue
    return sorted(ra, key=lambda m: _khoa_sap(m.get("ten", "")))


def _khoa_sap(ten):
    """Sap theo SO PHIEN BAN truoc, roi den ten phong (fm1.6.0 < fm1.6.0-lab < fm1.6.0-macdinh)."""
    pb, _, phong = str(ten or "").partition("-")
    so = re.findall(r"\d+", pb)
    return (tuple(int(x) for x in so) if so else (0,)), phong


def thieu_file(mt):
    """Danh sach file nap bi thieu trong thu muc ban."""
    return [n for n in FILES if not os.path.isfile(os.path.join(mt["_dir"], n))]


def kiem(mt):
    """So sha256 THAT voi bang trong fm.json. Tra ve list dong loi (rong = dat)."""
    loi = ["thieu file %s" % n for n in thieu_file(mt)]
    bang = mt.get("sha256") or {}
    for n in FILES:
        p = os.path.join(mt["_dir"], n)
        if not os.path.isfile(p) or n not in bang:
            continue
        that = sha256_file(p)
        if that != bang[n]:
            loi.append("%s: sha256 KHAC fm.json (that %s..., ghi %s...)"
                       % (n, that[:12], str(bang[n])[:12]))
    return loi


# ------------------------------------------------------------------ ESP dang chay ban nao
def nap_cuoi_path(thu_muc_link=None):
    return os.path.join(thu_muc_link or os.path.expanduser("~/agv_link"), NAP_CUOI_NAME)


def doc_nap_cuoi(thu_muc_link=None):
    """Ban nap gan nhat do Agvflash ghi, hoac None neu chua co / doc khong duoc."""
    try:
        with open(nap_cuoi_path(thu_muc_link), "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:       # noqa: BLE001 - khong doc duoc thi coi nhu khong biet
        return None


def ghi_nap_cuoi(ten, env=None, sha=None, thu_muc_link=None, now=None):
    """Ghi lai lan nap vua xong. Loi ghi KHONG duoc lam do viec nap -> tra ve False."""
    p = nap_cuoi_path(thu_muc_link)
    d = {"ten": ten, "env": env, "sha256_firmware": sha,
         "luc": float(now if now is not None else time.time())}
    try:
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=True, indent=1)
        return True
    except Exception:       # noqa: BLE001
        return False


def dang_chay(ds, rec=None):
    """Ten ban dang chay tren ESP, hoac None neu KHONG doc duoc.

    Can cu: file nap cuoi. Khop TRUOC bang sha256 cua firmware.bin (dung ngay ca khi ban duoc
    doi ten), sau do moi den ten. Nap bang env (khong qua kho) -> tra ve None.
    """
    r = rec if rec is not None else doc_nap_cuoi()
    if not r:
        return None
    sha = r.get("sha256_firmware")
    if sha:
        for m in ds:
            if (m.get("sha256") or {}).get("firmware.bin") == sha:
                return m.get("ten")
    ten = r.get("ten")
    return ten if any(m.get("ten") == ten for m in ds) else None


# ------------------------------------------------------------------ them ban moi
def _git(args, cwd=None):
    try:
        return subprocess.check_output(["git"] + args, cwd=cwd or REPO,
                                       stderr=subprocess.DEVNULL).decode().strip()
    except Exception:       # noqa: BLE001 - khong co git / khong phai repo
        return ""


def thong_tin_git():
    """(commit ngan, ngay commit, co ban nao chua commit khong)."""
    return (_git(["rev-parse", "--short", "HEAD"]),
            _git(["log", "-1", "--date=iso", "--format=%ad"]),
            bool(_git(["status", "--porcelain"])))


def _ngay(ts):
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(ts))


def doc_fw_version(repo=None, quet=False):
    """FW_VERSION dang co trong include/config.h (chi de ghi vao mo ta).

    `quet=True` (firmware quet tag, env new_scan): config.h co THEM mot `#define FW_VERSION` trong `#if SCAN_FW`
    (vd "1.9.0-quet") - lay dinh nghia CUOI; mac dinh lay dinh nghia DAU (ban phat hanh)."""
    p = os.path.join(repo or REPO, "ESP32_AGV", "include", "config.h")
    try:
        with open(p, "r", encoding="utf-8") as f:
            ds = re.findall(r'#define\s+FW_VERSION\s+"([^"]+)"', f.read())
        return (ds[-1] if quet else ds[0]) if ds else ""
    except Exception:       # noqa: BLE001
        return ""


def nguon_boot_app0(pio_dir=None):
    """Duong dan boot_app0.bin trong goi PlatformIO."""
    pd = pio_dir or os.environ.get("PLATFORMIO_CORE_DIR") or os.path.expanduser("~/.platformio")
    return os.path.join(pd, "packages", "framework-arduinoespressif32",
                        "tools", "partitions", "boot_app0.bin")


def them(ten, build_dir, env=None, tom_tat="", phong="", khung="", ma_khung="", khoa=False,
         kho=None, pio_dir=None, ghi_de=False, now=None, commit=None, commit_ngay=None, ma_quet=""):
    """Them mot ban vao kho tu `build_dir` (.pio/build/<env>). Tra ve mo ta ban vua them.

    `khoa=True` -> ban khong cho ghi de ve sau. Ban DA KHOA trong kho thi tu choi ngay
    (LoiKho) du co `ghi_de`.
    """
    d = thu_muc(ten, kho)
    if co_ban(ten, kho):
        cu = doc(ten, kho)
        if cu.get("khoa"):
            raise LoiKho("ban %s DA KHOA - khong ghi de. Dat ten khac (vd fm%s)."
                         % (ten, "<x.y.z>"))
        if not ghi_de:
            raise LoiKho("ban %s da co trong kho - them `ghi_de` neu that su muon thay." % ten)

    nguon = {n: os.path.join(build_dir, n) for n in FILES}
    nguon[TEN_BOOT_APP0] = (os.path.join(build_dir, TEN_BOOT_APP0)
                            if os.path.isfile(os.path.join(build_dir, TEN_BOOT_APP0))
                            else nguon_boot_app0(pio_dir))
    thieu = [p for p in nguon.values() if not os.path.isfile(p)]
    if thieu:
        raise LoiKho("thieu file nguon: %s (da build env chua?)" % ", ".join(thieu))

    os.makedirs(d, exist_ok=True)
    for n, p in nguon.items():
        dich = os.path.join(d, n)
        if os.path.exists(dich):
            os.chmod(dich, 0o644)
        shutil.copyfile(p, dich)
    g_commit, g_ngay, ban_nhap = thong_tin_git()
    if commit:
        # Commit do nguoi them chi ra -> co "con thay doi chua commit" cua HEAD HIEN TAI khong noi
        # len dieu gi ve ban nay nua, bo di cho khoi gay hieu nham.
        ban_nhap = False
        # Ban nap duoc build o MOT commit cu hon HEAD -> nguoi them phai noi ro commit nao,
        # neu khong bang mo ta se chi dung ten mot commit khong lien quan.
        g_commit = commit
        g_ngay = commit_ngay or _git(["log", "-1", "--date=iso", "--format=%ad", commit]) or ""
    mt = {
        "ten": ten,
        "env": env or os.path.basename(os.path.normpath(build_dir)),
        "fw_version": doc_fw_version(quet=bool(ma_quet)),
        "ngay_build": _ngay(os.path.getmtime(nguon["firmware.bin"])),
        "ngay_them": _ngay(now if now is not None else time.time()),
        "commit": g_commit,
        "commit_ngay": g_ngay,
        "co_thay_doi_chua_commit": ban_nhap,
        "tom_tat": tom_tat,
        "phong": phong,
        "khung": khung,
        # Ban 1.6.0: ma khung cua phong nap kem (8 hex, pi_map/xuat_phong.ma_khung). "" = ban cu / phong
        # mac dinh khong co config_room.h. pi_map so so nay voi $EVT,ROOM cua xe de quyet chay that.
        "ma_khung": ma_khung,
        # Ban 1.9.0 (firmware QUET TAG, env new_scan): ma quet 8 hex (pi_map/xuat_quet.ma_quet) = diem + huong + ma khung.
        # "" = ban thuong. pi_map so so nay voi $EVT,SCAN_CFG cua xe truoc khi cho bat dau SCAN.
        "ma_quet": ma_quet,
        "khoa": bool(khoa),
        "sha256": sha256_cua_thu_muc(d),
        "co": {n: os.path.getsize(os.path.join(d, n)) for n in FILES},
        "dia_chi": dict(zip(FILES, DIA_CHI)),
    }
    with open(os.path.join(d, META), "w", encoding="utf-8") as f:
        json.dump(mt, f, ensure_ascii=False, indent=1, sort_keys=True)
    with open(os.path.join(d, MOTA), "w", encoding="utf-8") as f:
        f.write(mota_md(mt))
    for n in list(FILES) + [META, MOTA]:
        p = os.path.join(d, n)
        if os.path.isfile(p):
            os.chmod(p, 0o444 if mt["khoa"] else 0o644)
    mt["_dir"] = d
    return mt


def mota_md(mt):
    """File MOTA.md cho nguoi doc."""
    ln = ["# %s%s" % (mt["ten"], " (KHOA)" if mt.get("khoa") else ""), ""]
    if mt.get("tom_tat"):
        ln += [mt["tom_tat"], ""]
    ln += ["| Muc | Gia tri |", "|---|---|",
           "| Ngay build | %s |" % mt.get("ngay_build", ""),
           "| Ngay them vao kho | %s |" % mt.get("ngay_them", ""),
           "| Commit | `%s` (%s) |" % (mt.get("commit", ""), mt.get("commit_ngay", "")),
           "| Env PlatformIO goc | `%s` |" % mt.get("env", ""),
           "| FW_VERSION | %s |" % mt.get("fw_version", "")]
    if mt.get("phong"):
        ln.append("| Phong | %s |" % mt["phong"])
    if mt.get("khung"):
        ln.append("| Khung chay | %s |" % mt["khung"])
    if mt.get("ma_khung"):
        ln.append("| Ma khung | %s |" % mt["ma_khung"])
    if mt.get("ma_quet"):
        ln.append("| Ma quet | %s (FIRMWARE QUET TAG - khong dung de chay lo trinh thuong) |" % mt["ma_quet"])
    if mt.get("co_thay_doi_chua_commit"):
        ln.append("| Canh bao | luc them, repo CON thay doi chua commit |")
    ln += ["", "## sha256 + dia chi nap", "", "| File | Dia chi | Co (byte) | sha256 |",
           "|---|---|---|---|"]
    for n in FILES:
        ln.append("| `%s` | %s | %d | `%s` |"
                  % (n, mt.get("dia_chi", {}).get(n, ""), (mt.get("co") or {}).get(n, 0),
                     (mt.get("sha256") or {}).get(n, "")))
    ln += ["", "Nap lai ban nay: `Agvflash %s` (in sha256 + hoi xac nhan truoc khi ghi)." % mt["ten"],
           ""]
    return "\n".join(ln)


# ------------------------------------------------------------------ in danh sach
RONG = 98          # dong in ra khong dai hon the (nhu docs/HELP_TEMPLATE.md)


THUT = " " * 7     # cot mo ta cua danh sach kho


def _gon(txt, rong=RONG, thut=THUT):
    """Mot dong mo ta: thut dau dong + cat bot cho vua `rong` (KHONG xuong dong - moi ban 2-4 dong)."""
    t = " ".join(str(txt).split())
    con = rong - len(thut)
    return thut + (t if len(t) <= con else t[:con - 1] + "\u2026")


def nhan_ma_khung(mt):
    """'ma khung <8 hex>' cua ban, hoac 'khung mac dinh' neu ban khong co ma (vd fm1.5.2)."""
    ma = mt.get("ma_khung")
    nhan = "ma khung %s" % ma if ma else "khung mac dinh"
    return nhan + (", QUET TAG ma quet %s" % mt["ma_quet"] if mt.get("ma_quet") else "")


def dong_mo_ta(mt, dang_chay_ten=None):
    """Mot ban -> 1 dong ten + 2..4 dong mo ta (dung cho `Agvflash --firmware`).

    Phong / bang sha256 day du cua ca 4 file nam trong MOTA.md + fm.json cua ban.
    """
    chay = mt.get("ten") == dang_chay_ten
    ln = ["%s %s  (%s)%s%s" % (">>" if chay else "  ", mt.get("ten", "?"), nhan_ma_khung(mt),
                         "   <- ESP dang chay ban nay" if chay else "",
                         "   [KHOA]" if mt.get("khoa") else "")]
    ln.append(_gon("build %s | commit %s | env %s | fw %s | %d B"
                   % (mt.get("ngay_build", "?"), mt.get("commit", "?") or "?",
                      mt.get("env", "?"), mt.get("fw_version", "?") or "?",
                      (mt.get("co") or {}).get("firmware.bin", 0))))
    fw = (mt.get("sha256") or {}).get("firmware.bin", "")
    # sha256 cua firmware.bin in DU 64 ky tu (day la cai de so sanh); 3 file con lai: MOTA.md
    ln.append(_gon("sha256 %s" % (fw or "(chua co)")))
    cuoi = mt.get("tom_tat") or (("khung: " + mt["khung"]) if mt.get("khung") else "")
    if cuoi:
        ln.append(_gon(cuoi))
    loi = kiem(mt)
    if loi:
        ln.append(_gon("LOI: %s" % "; ".join(loi)))
    return ln

# ------------------------------------------------------------------ CLI: them / liet ke / kiem
def _parser():
    import sys as _sys
    _pl = os.path.join(REPO, "pi_link")
    if _pl not in _sys.path:
        _sys.path.insert(0, _pl)
    from agvlink.help_fmt import add_parser, add_subparsers, make_parser     # noqa: PLC0415

    ap = make_parser(
        "fwstore.py", "Kho firmware xe moi: them / liet ke / kiem mot ban fm<x.y.z>[-<tenphong>]",
        dung=["python3 ESP32_AGV/tools/fwstore.py liet-ke",
              "python3 ESP32_AGV/tools/fwstore.py them <fm1.5.3> <env|BUILD_DIR> [tuy chon]",
              "python3 ESP32_AGV/tools/fwstore.py kiem [<fm1.5.3>]",
              "python3 ESP32_AGV/tools/fwstore.py --help"],
        luu_y=["Chi copy file + bang sha256. KHONG nap, KHONG cham chan, KHONG mo cong serial.",
               "Nap mot ban trong kho: `Agvflash fm<x.y.z>` hoac `Agvflash fm<x.y.z>-<tenphong>`.",
               "Ban co `khoa` = true thi KHONG ghi de duoc - dat ten khac."],
        xem_them=["Agvflash --help", "ESP32_AGV/firmware/README.md"],
    )
    sub = add_subparsers(ap, dest="lenh")
    add_parser(sub, "liet-ke", "fwstore.py liet-ke", "In cac ban co trong kho")
    p = add_parser(sub, "them", "fwstore.py them", "Them mot ban vao kho tu .pio/build/<env>",
                   luu_y=["Ghi vao kho trong repo; khong cham phan cung."])
    p.add_argument("ten", help="Ten ban, dang fm<x.y.z> hoac fm<x.y.z>-<tenphong> (vd fm1.6.0-macdinh)")
    p.add_argument("build", help="Env (vd new_release) hoac duong dan .pio/build/<env>")
    p.add_argument("--tom-tat", default="", metavar="CHU", help="Mot cau tom tat thay doi")
    p.add_argument("--phong", default="", metavar="CHU", help="Phong / noi do (neu co)")
    p.add_argument("--khung", default="", metavar="CHU", help="Khung chay cua ban nay (neu co)")
    p.add_argument("--ma-khung", default="", metavar="HEX", help="Ma khung 8 hex cua phong nap kem (1.6.0)")
    p.add_argument("--ma-quet", default="", metavar="HEX",
                   help="Ma quet 8 hex cua firmware QUET TAG (1.9.0, env new_scan); bo trong = ban thuong")
    p.add_argument("--commit", default=None, metavar="HASH",
                   help="Commit da build ban nay (mac dinh: HEAD)")
    p.add_argument("--khoa", action="store_true", help="Danh dau KHOA: khong cho ghi de ve sau")
    p.add_argument("--ghi-de", action="store_true", help="Thay ban cung ten (ban DA KHOA van tu choi)")
    p = add_parser(sub, "kiem", "fwstore.py kiem", "So sha256 that voi bang trong fm.json")
    p.add_argument("ten", nargs="?", help="Ten ban; bo trong = kiem moi ban")
    return ap


def main(argv=None):
    import sys as _sys
    ap = _parser()
    args = ap.parse_args(argv)
    if args.lenh == "them":
        build = args.build
        if os.sep not in build:
            build = os.path.join(REPO, "ESP32_AGV", ".pio", "build", build)
        try:
            mt = them(args.ten, build, tom_tat=args.tom_tat, phong=args.phong, khung=args.khung,
                      ma_khung=args.ma_khung, ma_quet=args.ma_quet,
                      khoa=args.khoa, ghi_de=args.ghi_de, commit=args.commit)
        except LoiKho as e:
            print("fwstore: %s" % e, file=_sys.stderr)
            return RC_KHOA if "DA KHOA" in str(e) else 2
        print("fwstore: da them %s vao %s" % (mt["ten"], mt["_dir"]))
        for ln in dong_mo_ta(mt):
            print(ln)
        return 0
    if args.lenh == "kiem":
        ds = [doc(args.ten)] if args.ten else danh_sach()
        rc = 0
        for mt in ds:
            loi = kiem(mt)
            print("%s: %s" % (mt["ten"], "DAT" if not loi else "LOI - " + "; ".join(loi)))
            rc = rc or (0 if not loi else 1)
        return rc
    ds = danh_sach()
    if not ds:
        print("fwstore: kho %s chua co ban nao" % KHO)
        return 0
    chay = dang_chay(ds)
    for mt in ds:
        for ln in dong_mo_ta(mt, chay):
            print(ln)
    return 0


if __name__ == "__main__":
    import sys as _s
    _s.exit(main())
