#!/usr/bin/env python3
"""flash_gpio.py - nap firmware cho ESP32 XE MOI qua duong GPIO cua Pi (UART4 + EN/IO0).

Goi tu `tools/flash_new.sh` (dung truc tiep cung duoc).

BANG CHAN - BAN 5.20 (2026-11-20). Co MODULE CHUYEN MUC BSS138 4 kenh giua Pi va ESP
(LV = Pi 3V3, HV = ESP 3V3, keo len 10 kom moi phia); xe moi, header H60 <-> H50:
    Pi-GPIO8  (header 24, UART4 TXD4) -> LV1/HV1 -> R50 1 kom       -> ESP_RX0
    Pi-GPIO9  (header 21, UART4 RXD4) <- LV2/HV2 <- R51 1 kom       <- ESP_TX0
    Pi-GPIO22 (header 15, PI_EN)      -> LV3/HV3 -> R52 noi tat 0 om -> ESP_EN
    Pi-GPIO17 (header 11, PI_BOOT)    -> LV4/HV4 -> R53 noi tat 0 om -> ESP_IO0
Bon chan cu GPIO14/15/23/24 DA BO HAN (GPIO15 ro ~16 kom, GPIO23 ro ~31 kom do back-feed 18/11);
`gpiomux.SAFE_PINS` tu choi chung. So chan va ten cong lay tu `pi_link/config.ini`, KHONG viet cung.

Script nay va daemon agv-link (khi `esp_reset_gpio = yes`) la HAI nguoi goi duy nhat cua 2 chan
EN/IO0, qua CUNG MOT ham reset dung chung `pi_link/agvlink/esp_boot.py` (thay doi quy tac co chu dich
2026-11-16 - truoc day chi script nay duoc cham 2 chan). Quy tac trong quy tac du an va docs/G3_GPIO_UART.md.
IO0 duoc keo LOW (luc nap) hoac LAI HIGH (luc nhay EN, tu 2026-11-16); nha = INPUT keo len
(nhu /boot/firmware/config.txt: `gpio=17,22=ip,pu`).
Co `en_hold_high` trong pi_link/config.ini (chua chan EN bi ro: sau khi lai LOW thi EN ve OUTPUT HIGH
chu khong ve INPUT) VAN CON, nhung mac dinh = `no` va ban 5.20 config.ini cua xe moi cung `no` - chan
EN nay la GPIO22 lanh, module da keo len 10 kom phia LV. NGUYEN NHAN GOC LA PHAN CUNG: khong bao gio
de ESP co dien khi Pi tat (bat Pi truoc, tat Pi sau).

BAUD NAP mac dinh 115200 (ban 5.20, truoc la 460800 roi lui 115200): suon len cua tin hieu qua
pull-up 10 kom cua module co hang so thoi gian ~0,5 us, so voi bit time 2,17 us o 460800 la qua cham;
o 115200 bit time 8,68 us - thua bien. Co `--baud-fast` (thu 460800 roi lui) DA BO 2026-12-09:
chua lan nao duoc dung tu khi ban 5.20 chot 115200 - muon doi baud thi sua BAUDS o duoi.

Trinh tu duong GPIO (KHONG DOI o ban 5.20, chi doi so chan; moi nhanh loi / Ctrl+C deu nha chan +
chay lai agv-link - xem run_gpio()):
    KIEM UART (hang muc E1, 28/11): TRUOC moi thao tac chan, quet /proc xem ai dang giu cong.
       agv-link giu -> binh thuong (script tu stop). Tien trinh KHAC giu -> DUNG NGAY (rc = 6),
       in PID + ten, KHONG tu kill. Kiem LAI ngay truoc `read_mac` va ngay truoc `write_flash`.
    stop agv-link -> GPIO8/9 = ALT4 -> IO0 LOW -> EN LOW theo THANG 2000/3000/5000 ms roi tha
       -> cho 50 ms -> `read_mac` XAC NHAN da vao DOWNLOAD (chua vao thi len bac dai hon)
       (do 22:00 ngay 28/11: bac 2000 va 3000 ms deu ra "Invalid head of packet (0x24)" = ESP VAN
        CHAY APP; bac 5000 ms chi DAT NHO NGUOI DUNG NHAN NUT EN TAY -> xem --en-manual)
    -> esptool (cong UART4, --before no_reset --after no_reset, 115200)
    -> RESET CUOI (esp_boot.reset_and_verify): mo cong + xa bo dem -> IO0 nha (INPUT pull-up)
       -> EN LOW >= 100 ms -> tha EN
       -> giu IO0 HIGH them 300 ms -> nha IO0; roi doc log khoi dong tren cong UART4 1,5 s
       (dong "rst:.../boot:0x.." cua ROM + dong $BOOT cua firmware). DOWNLOAD (boot:0x3), im lang,
       hoac khung cua phien DANG CHAY (t_ms lon, khong co $BOOT) -> nhay EN lai voi XUNG DAI HON
       (500 -> 1000 -> 2000 ms; `--en-pulse <ms>` de ep mot do dai cho CA HAI buoc). So do 28/11:
       xung 100 ms KHONG reset duoc ESP VE APP, trong khi `--hold-en` (giu lau) thi duoc va VOM tai
       ESP_EN = 0,21 V. Vay hai buoc can hai do dai nguoc nhau - khong gop lam mot.
    -> `--reset-only` (tu ban 1.1.0): DAT chi khi co BANG CHUNG VUA BOOT. agv-link len PROTO khong
       phai bang chung - mot phien cu dang chay cung len PROTO (loi 1 ngay 2026-11-28).
    -> EN/IO0 ve INPUT keo len -> start agv-link -> cho PROTO.

KHONG sudo cho phan GPIO (/dev/gpiomem, nhom dialout) va cong serial; chi `systemctl` moi qua sudo
nhu tools/flash_usb.sh. Neu phan GPIO doi root -> dung, bao nguoi dung (khong tu nang quyen).
"""

import argparse
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import time

# Ban 5.20: nap o 115200 (xem dau file). Nhieu baud trong tuple = thang lui (thu lan luot);
# tu 2026-12-09 chi con MOT baud, va co `--baud-fast` da bo.
BAUDS = (115200,)
USB_GLOB = "/dev/serial/by-id/*CP210*"
SERVICE = "agv-link"
# 60 s (2026-12-16): agv-link thuc te len PROTO sau ~28-30 s (flash-lock + mo cong + on dinh); 25 s bao KHONG DAT gia.
PROTO_TIMEOUT_S = 60.0
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # ~/codes_AGV
PI_LINK = os.path.join(REPO, "pi_link")
AGVLINK_BIN = os.path.join(PI_LINK, "bin", "agvlink")

if PI_LINK not in sys.path:
    sys.path.insert(0, PI_LINK)
from agvlink.help_fmt import an_co, an_help, dat_help, make_parser   # noqa: E402
from agvlink import esp_boot        # noqa: E402 - can PI_LINK trong sys.path truoc khi import
from agvlink import gpiomux         # noqa: E402
from agvlink import uartdev         # noqa: E402
from agvlink import uartbusy        # noqa: E402 - E1: ai dang giu cong UART
from agvlink import flashlock       # noqa: E402 - G: KHOA NAP (lop NGAN)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fwstore                      # noqa: E402 - KHO FIRMWARE (ESP32_AGV/firmware/fm<x.y.z>)


def _pi_link_cfg():
    """Doi tuong Config cua pi_link, hoac None neu khong doc duoc (khong duoc lam do viec nap)."""
    try:
        from agvlink.config import Config   # noqa: PLC0415 - chi can khi that su chay
        return Config()
    except Exception as e:      # noqa: BLE001
        err("khong doc duoc pi_link/config.ini (%r) - dung chan + cong mac dinh" % (e,))
        return None


_CFG = None         # dat trong _load_cfg(), goi o cuoi file (sau khi err() da duoc dinh nghia)


def _load_cfg():
    """Lay chan + cong tu pi_link/config.ini. Khong doc duoc -> mac dinh cua gpiomux / uartdev."""
    global _CFG, PINS, PIN_EN, PIN_BOOT, GPIO_PORT, GPIO_PORT_WHY, GPIO_PORT_TEXT
    _CFG = _pi_link_cfg()
    if _CFG is not None:
        PINS = _CFG.pins
        GPIO_PORT, GPIO_PORT_WHY = _CFG.gpio_dev, _CFG.gpio_dev_why
    else:
        PINS = gpiomux.DEFAULT_PINS
        GPIO_PORT, GPIO_PORT_WHY = uartdev.resolve("auto")
    PIN_EN, PIN_BOOT = PINS.en, PINS.boot
    GPIO_PORT_TEXT = GPIO_PORT or "<cong UART4: CHUA TIM DUOC>"


# Gia tri khoi dau (de import module khong phu thuoc thu tu dinh nghia); _load_cfg() ghi de o cuoi file.
PINS = gpiomux.DEFAULT_PINS
PIN_EN = PINS.en                   # Pi-GPIO22 -> R52 (0 om) -> ESP_EN   (LOW = giu reset)
PIN_BOOT = PINS.boot               # Pi-GPIO17 -> R53 (0 om) -> ESP_IO0  (LOW luc nha EN = download mode)
GPIO_PORT = None                   # cong UART4; None = chua tim duoc (thieu dtoverlay=uart4?)
GPIO_PORT_WHY = ""
GPIO_PORT_TEXT = "<cong UART4: CHUA TIM DUOC>"

EN_PULSE_S = esp_boot.EN_PULSE_S   # xung EN cua RESET ve app (reset cuoi / --reset-only)
EN_PULSE_DL_S = esp_boot.EN_PULSE_DL_S  # xung EN de VAO che do DOWNLOAD (ngan hon - do 2026-11-28)
BOOT_HOLD_S = esp_boot.BOOT_HOLD_S # giu IO0 HIGH them sau khi tha EN
BOOT_READ_S = esp_boot.BOOT_READ_S # doc log khoi dong sau khi nhay EN
BOOT_RETRY_MAX = esp_boot.BOOT_RETRY_MAX
SETTLE_S = 0.05                    # cho ROM bootloader san sang truoc khi esptool noi
PROBE_BAUD = 115200               # baud cua lenh DOC NHE kiem tra da vao DOWNLOAD (khong nap)
EspPins = esp_boot.EspPins         # boc gpiomux: 4 chan cua bo (ban 5.20: 8/9/17/22)


def en_hold_high_cfg():
    """Doc co `en_hold_high` trong pi_link/config.ini. Khong doc duoc -> False.

    Ban 5.20: mac dinh TAT. Chan EN nay la GPIO22 (lanh) va module chuyen muc da keo len 10 kom
    phia LV, nen khong con can bu dien ap bang phan mem. Truoc 5.20 mac dinh o day la True vi chan
    CU GPIO23 bi ro ~31 kom (xem dau file).
    """
    if _CFG is not None:
        return bool(_CFG.en_hold_high)
    cfg = _pi_link_cfg()
    return bool(cfg.en_hold_high) if cfg is not None else False


def en_up(pins, en_idle_high):
    """Het xung EN: `en_idle_high` -> GPIO23 OUTPUT HIGH (chan bi ro); nguoc lai nha ve INPUT."""
    if en_idle_high:
        pins.en_high()
    else:
        pins.en_release()


def release_pins(pins, en_idle_high):
    """Don chan cuoi phien: `en_idle_high` -> GPIO23 GIU OUTPUT HIGH, nguoc lai nha ca hai chan."""
    if en_idle_high:
        pins.idle_en_high()
    else:
        pins.release_all()


def require_port():
    """True neu da tim duoc cong UART4. Chua co -> in ly do + cach sua, tra ve False.

    Goi TRUOC moi thao tac that tren duong GPIO (--dry-run thi khong goi).
    """
    if GPIO_PORT:
        return True
    err("khong tim duoc cong UART4 cua Pi: %s" % GPIO_PORT_WHY)
    err("Sua /boot/firmware/config.txt: them `dtoverlay=uart4`, BO `dtparam=spi=on`, roi reboot."
        " Xem docs/G3_GPIO_UART.md muc 13.")
    return False


def log(msg):
    print("flash_gpio: %s" % msg, flush=True)


# ---------------------------------------------------------------- E1: UART co bi giu khong?
def uart_scan(port=None, scanner=None):
    """Quet xem ai dang giu cong UART cua duong GPIO. Bo qua CHINH tien trinh nay."""
    p = port or GPIO_PORT or GPIO_PORT_TEXT
    return (scanner or uartbusy.quet)(p, bo_qua_pid=os.getpid())


def uart_gate(giai_doan, port=None, scanner=None, logf=None, errf=None):
    """E1: kiem cong UART o mot giai doan, in ro PID + ten tien trinh dang giu.

    Tra ve KetQua; `kq.nap_duoc` False = PHAI DUNG (co tien trinh KHAC agv-link giu cong).
    agv-link giu cong la binh thuong (script tu `systemctl stop`). KHONG BAO GIO tu kill.
    """
    kq = uart_scan(port, scanner)
    out = (errf or err) if not kq.nap_duoc else (logf or log)
    for ln in uartbusy.dong_bao_cao(kq, giai_doan):
        out(ln)
    return kq


# ----------------------------------------------------- G1-G3: KHOA NAP (~/agv_link/flash.lock)
RC_TEST = 8                        # --test: nap xong nhung KHONG thay "AGV_TEST alive" tren UART0 sau reset
TEST_ENV = "new_blank_test"        # env PlatformIO cua firmware toi thieu (blank_test/src, khong dung src/)
TEST_TIMEOUT_S = 5.0               # --test: cho toi da bay nhieu giay sau reset de thay dong "alive"
TEST_RE = re.compile(rb"AGV_TEST alive (\d+)")
RC_KHOA = 7                        # da co lan nap khac dang chay -> khong lam gi


def _tin_hieu_mod():
    import signal as _s
    return _s


def with_flash_lock(body, env=None, duong="gpio", path=None, logf=None, errf=None,
                    signal_mod=None, kill=None, tao=None, xoa=None):
    """G1-G3: tao KHOA NAP truoc khi lam bat cu viec gi, xoa o MOI nhanh ket thuc.

    Thu tu (G1): khoa duoc tao TRUOC khi dung agv-link va TRUOC khi cham chan nao - neu tao khong
    duoc (da co lan nap khac dang chay) thi khong co gi bi dung, khong chan nao bi cham.
    G2: xoa bang `try/finally` (thanh cong, loi, rc != 0, ngoai le) VA bang bo bat tin hieu
    (SIGTERM / SIGINT / SIGHUP) - sau khi xoa thi tra lai bo bat cu va gui lai chinh tin hieu do
    cho minh, nen tien trinh van chet dung cach (khong gia vo song sot).
    """
    say = logf or log
    sai = errf or err
    tao = tao or flashlock.tao
    xoa = xoa or flashlock.xoa
    p = path or flashlock.lock_path()

    ok, cu = tao(env=env, duong=duong, path=p, logf=say)
    if not ok:
        if cu.get("loi"):
            sai("KHOA NAP: %s" % cu["loi"])
            return RC_KHOA
        sai("DA CO LAN NAP KHAC DANG CHAY - khong nap gi ca:")
        sai("  khoa : %s" % p)
        sai("  %s" % flashlock.mo_ta(cu))
        sai("Doi lan nap do xong. Neu chac chan no da chet: xoa tay file khoa tren.")
        return RC_KHOA

    sig = signal_mod if signal_mod is not None else _tin_hieu_mod()
    kill = kill or os.kill
    cu_bo_bat = {}

    def tra_bo_bat():
        for num, h in cu_bo_bat.items():
            try:
                sig.signal(num, h)
            except (OSError, ValueError, TypeError):
                pass
        cu_bo_bat.clear()

    def on_sig(num, _frame):
        xoa(path=p, logf=say, ly_do="tin hieu %d" % num)
        tra_bo_bat()
        try:
            kill(os.getpid(), num)      # chet dung cach bang bo bat MAC DINH
        except OSError:
            pass

    for ten in ("SIGTERM", "SIGINT", "SIGHUP"):
        num = getattr(sig, ten, None)
        if num is None:
            continue
        try:
            cu_bo_bat[num] = sig.signal(num, on_sig)
        except (OSError, ValueError):    # khong phai luong chinh -> bo qua, try/finally van du
            pass
    try:
        return body()
    finally:
        tra_bo_bat()
        xoa(path=p, logf=say)


def err(msg):
    print("flash_gpio: %s" % msg, file=sys.stderr, flush=True)


# ---------------------------------------------------------------- chon duong (USB / GPIO)

def usb_ports(pattern=USB_GLOB):
    return sorted(glob.glob(pattern))


def choose_path(ports, force=None):
    """Tra ve ('usb', <cong>) | ('gpio', <cong UART4>) | ('loi', <ly do>).

    - force = 'usb' | 'gpio' -> buoc duong do (van bao loi neu usb ma khong co / nhieu cong).
    - Mac dinh: co dung 1 cong CP210x -> usb (giu nguyen duong cu); khong co -> gpio.
    - Nhieu cong CP210x -> loi (README pi_link #4: serial "0001" chung, khong phan biet duoc).
    """
    if force == "gpio":
        return "gpio", GPIO_PORT
    if len(ports) > 1:
        return "loi", "tim thay %d thiet bi CP210x (can dung 1): %s" % (len(ports), ", ".join(ports))
    if ports:
        return "usb", ports[0]
    if force == "usb":
        return "loi", "khong thay thiet bi CP210x nao (--usb)"
    return "gpio", GPIO_PORT


# ---------------------------------------------------------------- chan EN / IO0 (EspPins: esp_boot.py)

def open_pins():
    """Mo /dev/gpiomem qua agvlink.gpiomux. Doi root -> bao loi ro, KHONG tu nang quyen."""
    for dev in (PI_LINK,):
        if dev not in sys.path:
            sys.path.insert(0, dev)
    if not os.access("/dev/gpiomem", os.R_OK | os.W_OK):
        raise SystemExit("flash_gpio: khong ghi duoc /dev/gpiomem bang quyen nguoi dung hien tai "
                         "(can nhom dialout). KHONG tu chay sudo - bao lai nguoi dung.")
    from agvlink.gpiomux import GpioMux   # noqa: PLC0415 - chi can khi that su lai chan
    return EspPins(GpioMux())


# ---------------------------------------------------------------- esptool / systemd

def build_dir_of(target):
    """Ten -> thu muc chua 4 file nap.

    'fm1.5.2'    -> ESP32_AGV/firmware/fm1.5.2 (KHO FIRMWARE, da khoa, nap lai duoc)
    'new_t01_x'  -> ESP32_AGV/.pio/build/new_t01_x (ban vua build)
    co dau '/'   -> coi la duong dan san
    """
    if os.sep in target:
        return os.path.abspath(target)
    if fwstore.la_ten_ban(target):
        return fwstore.thu_muc(target)
    return os.path.join(REPO, "ESP32_AGV", ".pio", "build", target)


def flash_files(build_dir, pio_dir):
    """4 doan nap. Ban trong KHO tu mang boot_app0.bin -> dung ban trong kho, khong lay cua goi
    PlatformIO dang cai (ban trong kho phai nap lai duoc dung bit da chay)."""
    boot_app0 = os.path.join(build_dir, fwstore.TEN_BOOT_APP0)
    if not os.path.isfile(boot_app0):
        boot_app0 = os.path.join(pio_dir, "packages", "framework-arduinoespressif32",
                                 "tools", "partitions", "boot_app0.bin")
    return ["0x1000", os.path.join(build_dir, "bootloader.bin"),
            "0x8000", os.path.join(build_dir, "partitions.bin"),
            "0xe000", boot_app0,
            "0x10000", os.path.join(build_dir, "firmware.bin")]


def esptool_probe_cmd(py, esptool, port, baud=PROBE_BAUD):
    """Lenh esptool DOC NHE de XAC NHAN ESP da vao che do DOWNLOAD (yeu cau 2, 2026-11-28).

    `read_mac` chi doc 6 byte eFuse: khong ghi gi, khong xoa gi, chay ~1 s. `--before no_reset` vi Pi
    da tu lai EN/IO0 - esptool KHONG duoc reset (no khong co duong DTR/RTS toi ESP tren bo nay).
    `--after no_reset` de ESP O NGUYEN trong DOWNLOAD cho buoc `write_flash` ngay sau do.

    VI SAO phai co buoc nay: 28/11 luc 15:13 xung 100 ms khong dua ESP vao DOWNLOAD, nhung
    `write_flash` van duoc chay -> esptool chay vao app dang chay va bao "Invalid head of packet
    (0x24)" (0x24 = ky tu '$' - dau khung $ODO cua firmware!). Nghia la ta DA GHI FLASH mu, tren mot
    con chip khong o che do nap. Thu bang mot lenh DOC truoc thi hoac vao duoc (ghi tiep), hoac
    biet ngay la chua vao (nhay EN bac dai hon) - khong bao gio ghi mu.
    """
    return [py, esptool, "--chip", "esp32", "--port", port, "--baud", str(baud),
            "--before", "no_reset", "--after", "no_reset", "read_mac"]


def esptool_cmd(py, esptool, port, baud, files):
    """esptool v4.x: --before/--after no_reset (Pi da tu lai EN/IO0, esptool khong duoc reset)."""
    return [py, esptool, "--chip", "esp32", "--port", port, "--baud", str(baud),
            "--before", "no_reset", "--after", "no_reset",
            "write_flash", "-z", "--flash_mode", "dio", "--flash_freq", "40m",
            "--flash_size", "detect"] + files


def run_cmd(cmd):
    return subprocess.call(cmd)


def run_cmd_cap(cmd):
    """Chay lenh VA giu lai dau ra -> (rc, text). Van in ra man hinh de nguoi dung thay nguyen van.

    Dung cho lenh `read_mac` (E2): rc mot minh khong noi duoc VI SAO that bai; byte dau tien ma
    esptool doc duoc moi noi.
    """
    r = subprocess.run(cmd, capture_output=True, text=True)
    txt = (r.stdout or "") + (r.stderr or "")
    if txt.strip():
        print(txt.strip(), flush=True)
    return r.returncode, txt


# ---------------------------------------------------------------- E2: byte dau noi gi?
PROBE_DAT = "DAT"                  # rc = 0: ESP DA o che do DOWNLOAD
PROBE_APP = "APP_DANG_CHAY"        # doc duoc 0x24 = '$' -> ESP van chay firmware (EN khong reset duoc)
PROBE_IM_LANG = "IM_LANG"          # khong co byte nao tu ESP
PROBE_NHIEU = "NHIEU"              # co byte nhung khong phai giao thuc nap va khong phai '$'
PROBE_KHONG_RO = "KHONG_RO"        # esptool loi kieu khac (thieu file, cong khong mo duoc...)

# "Invalid head of packet (0x24)" - 0x24 la ma ASCII cua '$', dau khung $ODO/$STA/$LOG cua firmware.
_RE_HEAD = re.compile(r"Invalid head of packet \(?(0x[0-9a-fA-F]{2})", re.I)
_IM_LANG_MARKS = ("no serial data received", "failed to connect to esp32", "timed out waiting for packet header",
                  "wrong boot mode detected")


def classify_probe(rc, out):
    """E2: ket luan tu (rc, dau ra) cua lenh `read_mac`. Thuan Python -> test duoc.

    PHAI phan biet ba thu rat khac nhau mà rc deu != 0:
      - doc duoc '$' (0x24)  -> ESP DANG CHAY APP: xung EN khong reset duoc chip (du IO0 dang LOW);
      - khong doc duoc byte  -> IM LANG: nghi cong UART / day / nguon, KHONG phai chuyen EN;
      - doc duoc byte khac   -> NHIEU tren duong RX (vd cam ca USB -> hai nguon tranh chan RX0).
    """
    if rc == 0:
        return PROBE_DAT
    t = out or ""
    low = t.lower()
    m = _RE_HEAD.search(t)
    if m:
        return PROBE_APP if int(m.group(1), 16) == 0x24 else PROBE_NHIEU
    if any(k in low for k in _IM_LANG_MARKS):
        return PROBE_IM_LANG
    return PROBE_KHONG_RO


def probe_lines(kind, rc, pulse_ms=None):
    """Dong log cho mot lan `read_mac` khong dat (E2). Dong dau la KET LUAN, khong phai so rc."""
    bac = "" if pulse_ms is None else " (bac %.0f ms)" % pulse_ms
    if kind == PROBE_APP:
        return ["ESP DANG CHAY APP - xung EN khong reset duoc (IO0 LOW)%s: esptool doc duoc byte dau"
                " 0x24 = ky tu '$', tuc dau khung $ODO/$STA cua firmware." % bac,
                "  => KHONG phai loi UART va KHONG phai im lang: chip co noi, nhung no dang chay app."]
    if kind == PROBE_IM_LANG:
        return ["ESP IM LANG%s: khong doc duoc byte nao (rc=%d). Khac han truong hop 0x24." % (bac, rc),
                "  => nghi duong UART / nguon ESP / day, KHONG phai chuyen do dai xung EN."]
    if kind == PROBE_NHIEU:
        return ["CO BYTE NHUNG KHONG PHAI GIAO THUC NAP%s (rc=%d) - nghi NHIEU tren duong RX." % (bac, rc),
                "  => kiem: co dang cam USB cung luc khong (hai nguon tranh chan RX0)?"]
    return ["read_mac KHONG DAT%s (rc=%d) - esptool bao loi kieu khac, xem nguyen van dong tren."
            % (bac, rc)]


def _probe_result(v):
    """Chuan hoa gia tri `probe()` tra ve: rc, hoac (rc, dau_ra). Giu nguoi goi cu khong vo."""
    if isinstance(v, tuple):
        return int(v[0]), (v[1] if len(v) > 1 else "")
    return int(v), ""


def systemctl(runner, action):
    return runner(["sudo", "systemctl", action, SERVICE])


def service_active():
    r = subprocess.run(["systemctl", "is-active", SERVICE], capture_output=True, text=True)
    return r.stdout.strip() == "active"


def link_status():
    """agvlink status --json -> dict | None (khong mo cong serial, chi doc status.json)."""
    try:
        r = subprocess.run([AGVLINK_BIN, "status", "--json"], capture_output=True, text=True, timeout=10)
        st = json.loads(r.stdout or "{}")
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    return st if isinstance(st, dict) and "error" not in st else None


def wait_proto(status_fn=link_status, timeout=PROTO_TIMEOUT_S, sleep=time.sleep, now=time.monotonic):
    """Cho agv-link bao state UP + mode PROTO. Tra ve (True, st) | (False, st_cuoi)."""
    t0 = now()
    st = None
    while now() - t0 < timeout:
        st = status_fn()
        if st and st.get("state") == "UP" and st.get("mode") == "PROTO":
            return True, st
        sleep(1.0)
    return False, st


# ---------------------------------------------------------------- trinh tu

def final_reset(pins, sleeper=time.sleep, reader=None, en_idle_high=False, strict=False,
                pulse_s=None, steps_s=None, remember=None, info=None):
    """Reset cuoi: nhay EN (IO0 nha len pull-up), doc log khoi dong, DOWNLOAD/im lang -> nhay lai.

    `strict = True` (`--reset-only`, tu ban 1.1.0): chi DAT khi co bang chung VUA BOOT ($BOOT, hoac
    khung mang t_ms con nho). Truoc ban 1.1.0 mot khung `$ODO` cua phien DANG CHAY cung bi coi la "da boot"
    -> `--reset-only` bao DAT du ESP khong he reset (loi 1 cua ban 1.1.0).

    Dung CHUNG esp_boot.reset_and_verify() voi daemon agv-link. Tra ve True neu ESP da boot.
    Tu 2026-11-18 (viec mo N8): cong duoc MO TRUOC khi nhay EN va giua cua so doc co gui 1 $PING
    -> khong bo mat log ROM / $BOOT, va firmware im lang (hwtest) van tra loi duoc.
    `reader` (ham tra ve chuoi) chi dung trong test / khi goi tu ngoai.
    """
    rdr = None
    if reader is None:
        rdr = esp_boot.BootLogReader(GPIO_PORT, seconds=BOOT_READ_S, log=err)
        read_fn, before = rdr.read, rdr.before_reset
    else:
        read_fn, before = reader, None
    try:
        ok, tries = esp_boot.reset_and_verify(
                pins, read_fn, log=log, sleeper=sleeper, retries=BOOT_RETRY_MAX,
                before_reset=before, en_idle_high=en_idle_high, strict=strict, pulse_s=pulse_s,
                steps_s=(steps_s if steps_s is not None else esp_boot.EN_PULSE_RESET_STEPS_S))
    finally:
        if rdr is not None:
            rdr.close()         # PHAI dong truoc khi start lai agv-link (1 tien trinh / cong)
    if info is not None:
        info["reset_dat"] = bool(ok)
        info["reset_lan"] = len(tries)
    if ok:
        pw = tries[-1][3] if tries else None
        if pw:
            log("reset ve app: DAT o bac %.0f ms (lan %d/%d)" % (pw * 1000, len(tries), len(tries)))
            if info is not None:
                info["reset_bac_ms"] = pw * 1000
            if remember:
                remember(esp_boot.RESET, pw * 1000)
    if not ok:
        daThu = ", ".join("%.0f ms" % (pw * 1000) for _, _, _, pw in tries)
        if esp_boot.APP_CHAY in [k for _, k, _, _ in tries]:
            err("ESP KHONG RESET: doc duoc khung cua phien DANG CHAY (t_ms lon, khong co $BOOT) sau "
                "%d lan nhay EN - da thu giu EN LOW: %s. Duong EN phia phan cung DA DAT (do 28/11: "
                "`--hold-en` cho 0,21 V va ESP reset), nen hay thu xung dai hon: `Agvflash "
                "--reset-only --en-pulse 3000`" % (len(tries), daThu))
        else:
            err("khong doc duoc log khoi dong sau %d lan nhay EN (%s; da thu %s) - se ket luan theo "
                "agv-link" % (len(tries), "; ".join("lan %d %s" % (n, k) for n, k, _, _ in tries),
                              daThu))
    return ok


def enter_download(pins, probe, sleeper=time.sleep, en_idle_high=False, steps_s=None, logf=None,
                   gate=None):
    """Dua ESP vao che do DOWNLOAD, THANG BAC, va XAC NHAN bang `probe()` truoc khi cho nap.

    Moi bac: [kiem UART] -> IO0 LOW -> EN LOW <bac> -> nha EN -> cho SETTLE_S -> IO0 VAN LOW -> `probe()`.
    `probe()` tra ve rc, hoac (rc, dau_ra) cua mot lenh esptool DOC NHE (read_mac): 0 = DA vao DOWNLOAD.
    CHI khi probe dat thi nguoi goi moi chay `write_flash` - khong bao gio ghi flash mu
    (xem esptool_probe_cmd: 28/11 15:13 da ghi mu va duoc "Invalid head of packet (0x24)").

    `gate()` (E1) duoc goi NGAY TRUOC moi lan `read_mac`: tra ve False -> dung ngay, khong do tiep.
    Dau ra cua read_mac duoc phan loai (E2) de noi RO vi sao chua vao duoc.

    Tra ve (ok, da_thu, bac_an_s) voi da_thu = [(so_lan, xung_s, rc_probe, ket_luan_E2), ...].
    """
    lg = logf or log
    plan = list(steps_s if steps_s is not None else esp_boot.EN_PULSE_NAP_STEPS_S)
    tried = []
    pins.uart_gpio()
    for i, pw in enumerate(plan):
        pins.boot_low()             # IO0 = LOW (giu LOW suot ca buoc probe)
        pins.en_low()               # giu reset
        sleeper(pw)
        en_up(pins, en_idle_high)   # het reset, IO0 van LOW -> vao download mode
        sleeper(SETTLE_S)
        if gate is not None and not gate("truoc read_mac"):
            tried.append((i + 1, pw, -1, "UART_BI_GIU"))
            return False, tried, None
        rc, out = _probe_result(probe())
        kind = classify_probe(rc, out)
        tried.append((i + 1, pw, rc, kind))
        if kind == PROBE_DAT:
            lg("vao DOWNLOAD: DAT o bac %.0f ms (lan %d/%d)" % (pw * 1000, i + 1, len(plan)))
            return True, tried, pw
        for ln in probe_lines(kind, rc, pw * 1000):
            lg(ln)
        if i + 1 < len(plan):
            lg("-> nhay EN lai, giu LOW %.0f ms" % (plan[i + 1] * 1000))
    return False, tried, None


# ---------------------------------------------------------------- E3: EN TAY (nguoi dung nhan nut)
MANUAL_PROMPT = "NHAN va NHA nut EN tren board, roi bam Enter"


def manual_download(pins, probe, sleeper=time.sleep, logf=None, prompt=None, gate=None):
    """E3: vao DOWNLOAD bang cach NGUOI DUNG NHAN NUT EN tren board (Pi chi giu IO0 LOW).

    Can thiet vi so do 22:00 ngay 28/11: bac EN 2000 va 3000 ms deu KHONG reset duoc chip
    (read_mac doc ra 0x24 = app dang chay), bac 5000 ms chi DAT NHO NGUOI DUNG NHAN EN TAY.

    AN TOAN: chan EN cua Pi duoc dua ve INPUT (keo len) TRUOC khi nhac nguoi dung bam nut. Neu de
    Pi lai OUTPUT HIGH (co `en_hold_high`) ma nguoi dung bam nut EN (noi EN xuong GND) thi chan Pi
    bi chap xuong dat - dong vuot 16 mA. IO0 phai GIU LOW suot luc do: ESP doc IO0 luc het reset.

    Tra ve (ok, rc, ket_luan_E2).
    """
    lg = logf or log
    ask = prompt or input
    pins.uart_gpio()
    pins.boot_low()                 # IO0 LOW va GIU NGUYEN
    pins.en_release()               # EN ve INPUT keo len -> nut EN tren board bam duoc an toan
    lg("EN TAY: Pi dang giu IO0 = LOW, chan EN cua Pi da ve INPUT (keo len) - bam nut EN an toan.")
    lg(MANUAL_PROMPT)
    try:
        ask("")
    except (EOFError, KeyboardInterrupt):
        lg("EN TAY: nguoi dung huy (khong co Enter) - khong nap gi.")
        return False, -1, "HUY"
    sleeper(SETTLE_S)
    if gate is not None and not gate("truoc read_mac (EN tay)"):
        return False, -1, "UART_BI_GIU"
    rc, out = _probe_result(probe())
    kind = classify_probe(rc, out)
    if kind == PROBE_DAT:
        lg("vao DOWNLOAD: DAT bang EN TAY (nguoi dung nhan nut)")
        return True, rc, kind
    for ln in probe_lines(kind, rc):
        lg(ln)
    lg("EN TAY: van chua vao DOWNLOAD - thu nhan nut EN LAU hon (giu ~1 s roi nha) va chay lai.")
    return False, rc, kind


def manual_moi(isatty=None, logf=None):
    """Sau khi het thang tu dong: co nen MOI nguoi dung chuyen sang EN tay khong?

    Chi moi khi dang co ban dieu khien that (stdin la tty) - chay trong script / CI thi chi in
    goi y, khong bao gio treo cho `input()`.
    """
    lg = logf or log
    tty = isatty if isatty is not None else sys.stdin.isatty()
    if tty:
        lg("Het thang tu dong -> chuyen sang CHE DO EN TAY (nhu lan nap 22:00 ngay 28/11).")
        return True
    lg("Het thang tu dong. Khong co ban dieu khien (stdin khong phai tty) nen KHONG the cho nhan nut"
       " EN - chay lai voi `Agvflash --en-manual <env>` khi co nguoi ngoi truoc xe.")
    return False


def gpio_sequence(pins, flash, sleeper=time.sleep, reader=None, en_idle_high=False, pulse_s=None,
                  probe=None, nap_steps_s=None, reset_steps_s=None, remember=None, gate=None,
                  en_manual=False, prompt=None, isatty=None, info=None):
    """Nhay chan + nap. `flash()` phai tra ve rc (0 = dat). Chi lo phan CHAN, khong dung dich vu.

    Thu tu co y: IO0 LOW TRUOC khi nha EN (ESP doc IO0 luc het reset) -> download mode.
    Nap xong thi `final_reset()` nhay EN voi IO0 nha len pull-up va kiem log khoi dong.

    HAI THANG XUNG RIENG (nguoi dung chot 2026-11-28): `nap_steps_s` cho buoc vao DOWNLOAD,
    `reset_steps_s` cho reset cuoi. Mac dinh ca hai = (2, 3, 5) s - xem khoi EN_PULSE_* cua esp_boot.
    `probe` = ham tra ve rc cua lenh esptool DOC NHE; None -> BO QUA viec xac nhan (chi dung trong
    test cu / khi khong co esptool) va luc do chi nhay MOT bac dau tien nhu truoc.
    `remember(kind, ms)` (tuy chon) duoc goi khi mot bac AN, de ghi vao file trang thai.
    `pulse_s` khac None: but danh cu cho `--en-pulse` - ep CA HAI thang ve dung do dai do.
    """
    nfo = info if info is not None else {}
    if pulse_s is not None:
        nap_steps_s = reset_steps_s = (pulse_s,)
    if probe is None:
        # Khong co probe -> khong the xac nhan; giu hanh vi cu (mot bac) de test cu khong vo.
        pins.uart_gpio()
        pins.boot_low()
        pins.en_low()
        sleeper((nap_steps_s or esp_boot.EN_PULSE_NAP_STEPS_S)[0])
        en_up(pins, en_idle_high)
        sleeper(SETTLE_S)
    else:
        ok, tried, pw = (False, [], None)
        if not en_manual:
            ok, tried, pw = enter_download(pins, probe, sleeper=sleeper, en_idle_high=en_idle_high,
                                           steps_s=nap_steps_s, gate=gate)
            nfo["nap_lan"] = len(tried)
            nfo["nap_da_thu"] = [(x * 1000, rc, k) for _, x, rc, k in tried]
            if any(k == "UART_BI_GIU" for _, _, _, k in tried):
                nfo["nap_dat"] = False
                return 6        # E1: cong bi tien trinh KHAC giu -> dung, khong do tiep
        if ok:
            nfo["nap_dat"] = True
            nfo["nap_bac_ms"] = pw * 1000
            nfo["nap_tay"] = False
            if remember:
                remember(esp_boot.NAP, pw * 1000)
        else:
            # E3: het thang tu dong -> EN TAY (co --en-manual, hoac tu moi khi dang co nguoi ngoi may).
            daThu = ", ".join("%.0f ms (rc=%d, %s)" % (x * 1000, rc, k) for _, x, rc, k in tried)
            if tried:
                err("KHONG VAO DUOC che do DOWNLOAD sau %d bac xung EN - da thu: %s."
                    % (len(tried), daThu))
            if not (en_manual or manual_moi(isatty=isatty)):
                err("KHONG ghi flash (ghi mu se duoc 'Invalid head of packet'). Thu: "
                    "`Agvflash --en-manual <env>` (nhan nut EN tay), `Agvflash --en-pulse-nap 8000 "
                    "<env>`, hoac kiem duong EN bang `Agvflash --hold-en 3`")
                nfo["nap_dat"] = False
                return 5
            mok, mrc, mkind = manual_download(pins, probe, sleeper=sleeper, prompt=prompt, gate=gate)
            nfo["nap_tay"] = True
            nfo["nap_dat"] = bool(mok)
            if not mok:
                if mkind == "UART_BI_GIU":
                    return 6
                err("EN TAY cung khong vao duoc DOWNLOAD (rc=%d, %s) - KHONG ghi flash. "
                    "Flash tren ESP KHONG BI DOI." % (mrc, mkind))
                return 5
            # Bac an bang TAY KHONG duoc ghi nhu mot bac tu dong (lan sau se bat dau sai cho):
            # ghi nhan la "manual" de lan sau van leo thang tu dau.
            if remember:
                remember(esp_boot.NAP, esp_boot.MANUAL)
    if gate is not None and not gate("truoc write_flash"):
        nfo["ghi_flash"] = False
        return 6
    nfo["ghi_flash"] = True
    rc = flash()
    nfo["nap_rc"] = rc
    if not final_reset(pins, sleeper=sleeper, reader=reader, en_idle_high=en_idle_high,
                       steps_s=reset_steps_s, remember=remember, info=nfo) and rc == 0:
        rc = 3                      # nap dat nhung CHUA xac nhan boot -> run_gpio cho PROTO quyet dinh
    return rc


def _xung_text(steps_s, forced, co):
    """Mo ta thang xung cho --dry-run: bi ep thi noi ro boi co nao, khong thi in ca thang."""
    if forced is not None:
        return "%.0f ms (bi ep boi %s)" % (forced, co)
    xs = "/".join("%.0f" % (x * 1000) for x in steps_s)
    return ("%s ms (leo thang qua tung lan)" % xs if len(steps_s) > 1
            else "%s ms (bac da nho trong %s)" % (xs, esp_boot.PULSE_STATE_NAME))


def reset_dry_lines(en_idle_high=None, pulse_s=None, args=None):
    """Cac dong --dry-run cua reset cuoi (dung chung cho nap va --reset-only).

    `args` co thi lay thang THAT SU se dung (ke ca bac da nho trong file trang thai);
    `pulse_s` la but danh cu cho `--en-pulse`.
    """
    if en_idle_high is None:
        en_idle_high = en_hold_high_cfg()
    if args is not None:
        steps = steps_of(args, esp_boot.RESET)
        xung = _xung_text(steps, forced_ms(args, esp_boot.RESET), "--en-pulse-reset / --en-pulse")
    elif pulse_s is not None:
        xung = "%.0f ms (bi ep boi --en-pulse)" % (pulse_s * 1000)
    else:
        xung = _xung_text(esp_boot.EN_PULSE_RESET_STEPS_S, None, "")
    en_up_text = ("ve OUTPUT HIGH (en_hold_high bat: KHONG de INPUT)" if en_idle_high
                  else "tha (INPUT keo len)")
    return ["[--dry-run] -- reset cuoi (esp_boot.reset_and_verify, THANG RIENG cua duong RESET) --",
            "[--dry-run] GPIO%d (IO0) -> nha INPUT + pull-up (R53 = 0 om; KHONG lai HIGH tu 2026-11-18)"
            % PIN_BOOT,
            "[--dry-run] mo %s 115200 + xa bo dem TRUOC khi nhay EN (doc xuyen qua reset)" % GPIO_PORT_TEXT,
            "[--dry-run] GPIO%d (EN)  -> OUTPUT LOW, giu %s, roi %s" % (PIN_EN, xung, en_up_text),
            "[--dry-run] giu GPIO%d (IO0) HIGH them %.0f ms -> nha (INPUT keo len)"
            % (PIN_BOOT, BOOT_HOLD_S * 1000),
            "[--dry-run] doc %s %.1f s: dong rst:/boot:0x.. cua ROM + dong $BOOT cua firmware"
            % (GPIO_PORT_TEXT, BOOT_READ_S),
            "[--dry-run] boot:0x3 (DOWNLOAD), im lang, hoac khung cua phien DANG CHAY (t_ms lon, "
            "khong co $BOOT) -> nhay EN lai o bac DAI HON",
            "[--dry-run] --reset-only: chi DAT khi co bang chung VUA BOOT (ban 1.1.0)",
            "[--dry-run] bac nao AN se duoc ghi vao %s (lan sau bat dau tu do)"
            % esp_boot.pulse_state_path()]


def dry_run_lines(target, build_dir, path, port, cmds, en_idle_high=None, pulse_s=None, args=None,
                  probe_cmd=None):
    if en_idle_high is None:
        en_idle_high = en_hold_high_cfg()
    out = ["[--dry-run] khong dung dich vu, khong cham chan, khong nap gi",
           "[--dry-run] env/build : %s  (%s)" % (target, build_dir),
           "[--dry-run] duong     : %s qua %s" % (path, port),
           "[--dry-run] KHOA NAP: tao %s (pid, gio, env, duong) TRUOC khi dung agv-link va truoc khi"
           " cham chan; da co lan nap khac -> DUNG (rc=%d), khong cham gi" % (flashlock.lock_path(),
                                                                             RC_KHOA)]
    if path == "usb":
        out.append("[--dry-run] -> giao cho tools/flash_usb.sh -N (duong USB giu nguyen, VAN trong khoa)")
        out.append("[--dry-run] KHOA NAP: xoa khi xong (ke ca loi / Ctrl+C / SIGTERM)")
        return out
    if args is not None:
        napSteps = steps_of(args, esp_boot.NAP)
        xungNap = _xung_text(napSteps, forced_ms(args, esp_boot.NAP), "--en-pulse-nap / --en-pulse")
    elif pulse_s is not None:
        napSteps = (pulse_s,)
        xungNap = "%.0f ms (bi ep boi --en-pulse)" % (pulse_s * 1000)
    else:
        napSteps = esp_boot.EN_PULSE_NAP_STEPS_S
        xungNap = _xung_text(napSteps, None, "")
    manual = bool(getattr(args, "en_manual", False))
    out += ["[--dry-run] KIEM UART (E1): quet /proc xem ai dang giu %s - chi agv-link thi di tiep,"
            " tien trinh KHAC -> DUNG (rc=6), in PID + ten, KHONG tu kill" % GPIO_PORT_TEXT,
            "[--dry-run] sudo systemctl stop %s" % SERVICE,
            "[--dry-run] GPIO%d/%d -> %s (TXD4/RXD4 cua UART4)" % (PINS.tx, PINS.rx, gpiomux.UART_ALT)]
    if manual:
        out += ["[--dry-run] -- vao DOWNLOAD bang EN TAY (--en-manual: BO thang tu dong) --",
                "[--dry-run] GPIO%d (IO0) -> OUTPUT LOW (giu LOW suot ca buoc kiem tra)" % PIN_BOOT,
                "[--dry-run] GPIO%d (EN)  -> INPUT keo len (de bam nut EN tren board an toan)" % PIN_EN,
                "[--dry-run] in \"%s\" roi cho Enter" % MANUAL_PROMPT,
                "[--dry-run] cho %.0f ms" % (SETTLE_S * 1000)]
    else:
        out += ["[--dry-run] -- vao DOWNLOAD (THANG RIENG cua duong NAP, %d bac) --" % len(napSteps),
                "[--dry-run] GPIO%d (IO0) -> OUTPUT LOW (giu LOW suot ca buoc kiem tra)" % PIN_BOOT,
                "[--dry-run] GPIO%d (EN)  -> OUTPUT LOW, giu %s, roi %s"
                % (PIN_EN, xungNap,
                   "ve OUTPUT HIGH (en_hold_high)" if en_idle_high else "nha (INPUT keo len)"),
                "[--dry-run] cho %.0f ms" % (SETTLE_S * 1000)]
    if probe_cmd:
        out += ["[--dry-run] KIEM UART LAI (E1) ngay truoc read_mac",
                "[--dry-run] KIEM TRA da vao DOWNLOAD (doc nhe, khong ghi gi):",
                "[--dry-run]   %s" % " ".join(probe_cmd),
                "[--dry-run] doc ra 0x24 ('$') -> ESP DANG CHAY APP (xung EN khong reset duoc);"
                " im lang / byte khac -> ket luan khac (E2)",
                "[--dry-run] rc != 0 -> CHUA vao: nhay EN o bac dai hon; het thang -> MOI NHAN EN TAY"
                " (--en-manual), khong duoc thi rc=5 va KHONG ghi flash",
                "[--dry-run] rc = 0 -> KIEM UART LAI (E1) ngay truoc write_flash, roi moi ghi:"]
    out += ["[--dry-run] %s" % " ".join(c) for c in cmds]
    out += reset_dry_lines(en_idle_high, pulse_s=pulse_s, args=args)
    out += ["[--dry-run] GPIO%d (EN) %s khi xong" % (
                PIN_EN, "GIU OUTPUT HIGH - agv-link tiep quan (en_hold_high)" if en_idle_high
                else "ve INPUT keo len"),
            "[--dry-run] sudo systemctl start %s" % SERVICE,
            "[--dry-run] KHOA NAP: xoa (loi / Ctrl+C / SIGTERM cung xoa) - agv-link moi mo cong",
            "[--dry-run] cho state UP + mode PROTO (toi da %.0f s)" % PROTO_TIMEOUT_S,
            "[--dry-run] in TONG KET (E4): khoa, UART, bac nao / tay hay tu dong, thoi gian, ket luan"]
    return out


# ---------------------------------------------------------------- E4: tong ket cuoi mot lan nap
def summary_lines(info):
    """E4: cac dong TONG KET in o cuoi moi lan nap qua duong GPIO. Thuan Python -> test duoc.

    Tra loi dung bon cau hoi cua nguoi dung: bac nao, TAY hay TU DONG, bao lau, UART co sach khong.
    """
    i = info or {}
    out = ["===== TONG KET NAP (duong GPIO) ====="]
    # G5: khoa la lop NGAN, E1 la lop PHAT HIEN - tong ket noi ca hai.
    out.append("Khoa nap: %s" % (i.get("khoa") or "khong dung (goi truc tiep run_gpio)"))
    out.append("UART: %s" % (i.get("uart") or "khong kiem duoc"))
    if i.get("nap_dat") is None:
        out.append("Vao DOWNLOAD: khong chay buoc nay")
    elif not i.get("nap_dat"):
        thu = i.get("nap_da_thu") or []
        out.append("Vao DOWNLOAD: KHONG DAT%s%s"
                   % (" sau %d bac" % len(thu) if thu else "",
                      " + EN TAY" if i.get("nap_tay") else ""))
        for ms, rc, kind in thu:
            out.append("  bac %.0f ms -> rc=%d (%s)" % (ms, rc, kind))
    elif i.get("nap_tay"):
        out.append("Vao DOWNLOAD: DAT bang EN TAY (nguoi dung nhan nut EN) - KHONG ghi bac nao vao %s"
                   % esp_boot.PULSE_STATE_NAME)
    else:
        out.append("Vao DOWNLOAD: DAT TU DONG o bac %.0f ms (lan %d)"
                   % (i.get("nap_bac_ms") or 0, i.get("nap_lan") or 1))
    if i.get("ghi_flash"):
        out.append("Ghi flash: esptool rc=%s" % i.get("nap_rc"))
    elif i.get("ghi_flash") is False:
        out.append("Ghi flash: KHONG CHAY (dung truoc do)")
    if i.get("reset_dat") is not None:
        if i.get("reset_dat"):
            out.append("Reset ve app: DAT%s (lan %d)"
                       % (" o bac %.0f ms" % i["reset_bac_ms"] if i.get("reset_bac_ms") else "",
                          i.get("reset_lan") or 1))
        else:
            out.append("Reset ve app: KHONG xac nhan duoc sau %d lan nhay EN" % (i.get("reset_lan") or 0))
    if i.get("test_ket_qua") is not None:
        out.append("Kiem tra UART0 (--test): %s" % i["test_ket_qua"])
    if i.get("giay") is not None:
        out.append("Thoi gian: %.1f s" % i["giay"])
    out.append("Ket luan: rc=%s (%s)" % (i.get("rc"), "DAT" if i.get("rc") == 0 else "KHONG DAT"))
    return out


def with_service_stopped(runner, body, is_active=service_active, sleeper=time.sleep):
    """stop agv-link -> body() -> LUON start lai (ke ca loi / Ctrl+C) - giong tools/flash_usb.sh."""
    log("sudo systemctl stop %s" % SERVICE)
    stopped = True      # dat truoc: stop loi giua chung van phai co gang start lai
    try:
        if systemctl(runner, "stop") != 0:
            err("stop %s loi - khong nap." % SERVICE)
            return 1
        for _ in range(10):
            if not is_active():
                break
            sleeper(0.5)
        if is_active():
            err("%s van dang chay - khong nap." % SERVICE)
            return 1
        return body()
    finally:
        if stopped:
            log("sudo systemctl start %s" % SERVICE)
            if systemctl(runner, "start") != 0:
                err("KHONG chay lai duoc %s - tu chay: sudo systemctl start %s" % (SERVICE, SERVICE))


def run_gpio(flash_bauds, runner=run_cmd, pins_factory=open_pins, sleeper=time.sleep,
             wait=wait_proto, reset_only=False, is_active=service_active, reader=None,
             en_idle_high=None, pulse_s=None, probe=None, nap_steps_s=None, reset_steps_s=None,
             remember=None, scanner=None, en_manual=False, prompt=None, isatty=None,
             now=time.monotonic, khoa=None, verify=None):
    """Duong GPIO. `flash_bauds` = danh sach ham nap theo thu tu (mac dinh 1 muc: 115200).

    `en_idle_high = None` -> doc co `en_hold_high` trong pi_link/config.ini (mac dinh `no` tu ban 5.20).
    `remember = None` (mac dinh) -> KHONG ghi file nho bac. main() truyen `remember_pulse` that su;
    de mac dinh la None cho nen test khong bao gio ghi vao ~/agv_link cua nguoi dung.
    `verify(pins, info)` (chi `--test`): chay trong luc agv-link con DUNG, sau khi nap xong; tra ve
    rc (0 = PASS). Co `verify` thi KHONG cho agv-link len PROTO (firmware thu khong noi giao thuc).
    """
    if en_idle_high is None:
        en_idle_high = en_hold_high_cfg()

    # E1: UART DUOC UU TIEN - kiem TRUOC khi cham bat cu chan nao va truoc khi dung dich vu.
    # (Khoa nap - lop NGAN - da duoc main() tao TRUOC khi goi vao day; `khoa` chi de in tong ket.)
    info = {"khoa": khoa}
    t0 = now()
    kq0 = uart_gate("truoc khi cham chan", scanner=scanner)
    if not kq0.nap_duoc:
        info["uart"] = "BI TIEN TRINH KHAC GIU (%s)" % ", ".join(h.mo_ta() for h in kq0.khac)
        info["rc"] = 6
        info["giay"] = now() - t0
        for ln in summary_lines(info):
            log(ln)
        return 6
    info["uart"] = ("sach" if kq0.sach else "chi agv-link giu (script tu dung)") + (
        "; %d tien trinh khong soi duoc /proc" % kq0.khong_doc_duoc if kq0.khong_doc_duoc else "")

    def gate(giai_doan):
        kq = uart_gate(giai_doan, scanner=scanner)
        if not kq.nap_duoc:
            info["uart"] = "BI TIEN TRINH KHAC GIU o buoc '%s' (%s)" % (
                    giai_doan, ", ".join(h.mo_ta() for h in kq.khac))
        return kq.nap_duoc

    def body():
        pins = pins_factory()
        rc = 1
        try:
            if reset_only:
                # strict: `--reset-only` chi DAT khi co bang chung VUA BOOT (ban 1.1.0, loi 1).
                rc = 0 if final_reset(pins, sleeper=sleeper, reader=reader,
                                      en_idle_high=en_idle_high, strict=True, pulse_s=pulse_s,
                                      steps_s=reset_steps_s, remember=remember, info=info) else 4
            else:
                def flash():
                    for i, f in enumerate(flash_bauds):
                        r = f()
                        if r == 0:
                            return 0
                        if i + 1 < len(flash_bauds):
                            err("nap loi (rc=%d) - thu lai baud thap hon" % r)
                    return r
                rc = gpio_sequence(pins, flash, sleeper=sleeper, reader=reader,
                                   en_idle_high=en_idle_high, pulse_s=pulse_s, probe=probe,
                                   nap_steps_s=nap_steps_s, reset_steps_s=reset_steps_s,
                                   remember=remember, gate=gate, en_manual=en_manual,
                                   prompt=prompt, isatty=isatty, info=info)
                if verify is not None and rc in (0, 3):
                    # rc 3 = nap dat nhung log boot chua xac nhan: firmware thu khong co $BOOT,
                    # nen ket luan do `verify` (doc "AGV_TEST alive") quyet dinh.
                    rc = verify(pins, info)
        finally:
            try:
                # moi nhanh loi: IO0 ve INPUT keo len; EN ve INPUT, hoac GIU OUTPUT HIGH neu
                # en_hold_high (chan 23 bi ro - agv-link se tiep quan khi start lai).
                release_pins(pins, en_idle_high)
                log("chan sau khi nha: %s" % pins.describe())
            except Exception as e:      # noqa: BLE001 - phai bao nhung khong che mat loi goc
                err("nha chan that bai: %r" % (e,))
            close = getattr(getattr(pins, "mux", None), "close", None)
            if close:
                close()
        if rc == 6:
            err("UART BI GIU boi tien trinh khac -> khong nap gi ca. Flash tren ESP KHONG BI DOI.")
        elif rc == 5:
            err("KHONG VAO DUOC DOWNLOAD -> khong nap gi ca. Flash tren ESP KHONG BI DOI.")
        elif rc == 4:
            err("--reset-only: ESP KHONG khoi dong lai (xem dong tren). agv-link len PROTO CHI chung to "
                "ESP dang chay - KHONG phai bang chung da reset, nen day la KHONG DAT.")
        elif rc == 3:
            err("nap DAT nhung chua xac nhan duoc log khoi dong - cho agv-link len PROTO de ket luan")
        elif rc == RC_TEST:
            err("--test: nap DAT nhung KHONG thay 'AGV_TEST alive' sau %.0f s -> KHONG DAT" % TEST_TIMEOUT_S)
        elif rc != 0:
            err("NAP LOI (esptool rc=%d)" % rc)
        return rc

    rc = with_service_stopped(runner, body, is_active=is_active, sleeper=sleeper)
    if verify is not None:
        # --test: ESP dang chay firmware thu -> agv-link khong len PROTO duoc, khong cho.
        info["rc"] = rc
        info["giay"] = now() - t0
        for ln in summary_lines(info):
            log(ln)
        return rc
    # Daemon KHONG mo cong khi con khoa nap -> phai xoa khoa TRUOC khi cho PROTO, neu khong luon het gio
    # (do 2026-12-17: khoa mat sau 61 s, 2 s sau thi PROTO). Cong da dong, chan da nha.
    if khoa:
        flashlock.xoa(path=khoa, logf=log)
    t_wait = now()
    ok, st = wait()
    cho_s = now() - t_wait
    if ok:
        # rc = 4 (--reset-only khong thay bang chung vua boot) KHONG duoc PROTO cuu: xem dong tren.
        if rc == 3:
            # Viec mo N8 (2026-11-18): firmware hwtest im lang co the khong de lai log khoi dong nao,
            # nhung agv-link len PROTO = ESP DANG CHAY firmware moi -> DAT kem canh bao, khong rc=3.
            log("CANH BAO: khong doc duoc log khoi dong (ESP im lang) nhung agv-link da len PROTO "
                "-> coi la DAT. Kiem lai bang: agvlink status / Agvlog -e")
            rc = 0
        if rc == 0:
            log("agv-link: UP %s qua PROTO - DAT (da cho %.1f s, toi da %.0f s)"
                % (st.get("active"), cho_s, PROTO_TIMEOUT_S))
        else:
            log("agv-link: UP %s qua PROTO (ESP dang chay) nhung KET LUAN la KHONG DAT - xem dong tren"
                % st.get("active"))
    else:
        err("agv-link CHUA len PROTO sau %.1f s cho (toi da %.0f s; status: %s). Xem: agvlink status / Agvlog -e"
            % (cho_s, PROTO_TIMEOUT_S, (st or {}).get("mode") or "khong co status"))
        rc = rc or 1
    info["rc"] = rc
    info["giay"] = now() - t0
    for ln in summary_lines(info):      # E4: tong ket cuoi - luon in, ke ca khi loi
        log(ln)
    return rc


# ---------------------------------------------------------------- --test: firmware toi thieu

def pio_cmd():
    """Lenh `pio`: trong PATH, hoac penv cua PlatformIO. Khong co -> None."""
    p = shutil.which("pio")
    if p:
        return p
    pio_dir = os.environ.get("PLATFORMIO_CORE_DIR") or os.path.expanduser("~/.platformio")
    p = os.path.join(pio_dir, "penv", "bin", "pio")
    return p if os.path.isfile(p) else None


def build_test(runner=run_cmd, pio=None):
    """Build RIENG env `new_blank_test` (khong build env nao khac). Tra ve rc."""
    pio = pio or pio_cmd()
    if not pio:
        err("khong thay lenh `pio` (PlatformIO) - khong build duoc %s" % TEST_ENV)
        return 2
    cmd = [pio, "run", "-d", os.path.join(REPO, "ESP32_AGV"), "-e", TEST_ENV]
    log("build: %s" % " ".join(cmd))
    return runner(cmd)


def verify_test(pins, info=None, port=None, timeout=TEST_TIMEOUT_S, en_idle_high=False,
                sleeper=time.sleep, clock=time.monotonic, opener=None):
    """Sau khi nap: mo cong UART, nhay EN bang CHINH ham reset cua esp_boot (reset_pins), cho toi da
    `timeout` s thay dong `AGV_TEST alive <ms>`. Tra ve 0 (PASS) | RC_TEST (FAIL).

    Cong duoc mo + xa bo dem TRUOC khi nhay EN. Xung EN lay bac reset vua AN o `final_reset` (neu co):
    xung ngan co the khong reset duoc ESP (do 28/11). Chi goi khi agv-link da dung.
    """
    nfo = info if info is not None else {}
    port = port or GPIO_PORT
    pw = (nfo.get("reset_bac_ms") or 0) / 1000.0 or esp_boot.EN_PULSE_S
    rdr = esp_boot.BootLogReader(port, ping_at=None, log=err, opener=opener, clock=clock,
                                 sleeper=sleeper)
    buf = b""
    found = None
    try:
        if not rdr.before_reset():
            nfo["test_ket_qua"] = "FAIL - khong mo duoc %s" % port
            err("--test: FAIL - khong mo duoc %s" % port)
            return RC_TEST
        log("--test: da mo %s 115200; nhay EN (giu LOW %.0f ms) roi cho toi da %.0f s"
            % (port, pw * 1000, timeout))
        esp_boot.reset_pins(pins, pulse_s=pw, sleeper=sleeper, en_idle_high=en_idle_high)
        t0 = clock()
        while clock() - t0 < timeout:
            try:
                buf += rdr.s.read(max(1, getattr(rdr.s, "in_waiting", 0) or 1))
            except Exception as e:      # noqa: BLE001
                err("--test: loi doc %s: %s" % (port, e))
                break
            m = TEST_RE.search(buf)
            if m:
                found = m.group(0).decode("ascii", "replace")
                break
    finally:
        rdr.close()         # PHAI dong truoc khi start lai agv-link
    if found:
        nfo["test_ket_qua"] = "PASS - '%s' sau %.1f s" % (found, clock() - t0)
        log("--test: PASS - nhan duoc '%s'" % found)
        return 0
    thay = buf.decode("ascii", "replace").strip()
    nfo["test_ket_qua"] = "FAIL - khong co 'AGV_TEST alive' sau %.0f s (%d byte)" % (timeout, len(buf))
    err("--test: FAIL - khong thay 'AGV_TEST alive <ms>' tren %s sau %.0f s (nhan %d byte%s)"
        % (port, timeout, len(buf), ": %r" % thay[:80] if thay else ", im lang"))
    return RC_TEST


def test_dry_lines(args=None):
    """Cac dong --dry-run cua --test."""
    ln = ["[--dry-run] --test: KHONG build, KHONG nap, khong cham chan nao",
          "[--dry-run] build: pio run -e %s  (ma nguon ESP32_AGV/blank_test/src, khong dung src/)" % TEST_ENV,
          "[--dry-run] firmware in `AGV_TEST alive <millis>` moi 1 s o 115200 tren UART0"]
    pio = pio_cmd() or "pio"
    ln[1] = "[--dry-run] build: %s run -d %s -e %s  (ma nguon blank_test/src, khong dung src/)" % (
        pio, os.path.join(REPO, "ESP32_AGV"), TEST_ENV)
    return ln


# --hold-io0 / --hold-en: keo MOT chan LOW, giu N giay, in readback, nha. Dung de do VOM va de
# kiem rieng duong keo LOW (su co 2026-11-20 19:31: `--reset-only` bao "GPIO22 keo LOW: doc lai
# OUTPUT/lev=1"). Van di qua esp_boot.EspPins - KHONG them nguoi goi moi cua cac ham esp_*.
_HOLD = {"io0": ("IO0", lambda p: p.boot_low(), lambda p: p.boot_release(), lambda: PIN_BOOT),
         "en": ("EN", lambda p: p.en_low(), lambda p: p.en_release(), lambda: PIN_EN)}


def hold_pin_low(which, seconds, runner=run_cmd, pins_factory=open_pins, sleeper=time.sleep,
                 is_active=service_active, en_idle_high=None):
    """Keo chan `which` ("io0" | "en") xuong LOW, giu `seconds`, in readback, nha.

    Dung de do dien ap bang VOM: phai < 0,3 V khi chan o OUTPUT LOW.
    """
    name, drive_low, release, pin_of = _HOLD[which]
    pin = pin_of()
    if en_idle_high is None:
        en_idle_high = en_hold_high_cfg()

    def body():
        pins = pins_factory()
        try:
            log("1) GPIO%d (%s) -> OUTPUT LOW" % (pin, name))
            drive_low(pins)
            log("   chan: %s" % pins.describe())

            log("2) giu LOW %.1f s - do VOM tren ESP_%s: phai < 0,3 V" % (seconds, name))
            sleeper(seconds)
            log("   chan: %s" % pins.describe())

            log("3) nha GPIO%d (%s) -> INPUT pull UP" % (pin, name))
            release(pins)
            log("   chan: %s" % pins.describe())
            return 0
        finally:
            try:
                release_pins(pins, en_idle_high)
                log("chan cuoi: %s" % pins.describe())
            except Exception as e:
                err("nha chan that bai: %r" % (e,))
            close = getattr(getattr(pins, "mux", None), "close", None)
            if close:
                close()

    rc = with_service_stopped(runner, body, is_active=is_active, sleeper=sleeper)
    log("sudo systemctl start agv-link (da xong)")
    return rc


def hold_io0(seconds, **kw):
    """--hold-io0 (giu ten cu): keo chan IO0 LOW. Xem hold_pin_low()."""
    return hold_pin_low("io0", seconds, **kw)


def hold_en(seconds, **kw):
    """--hold-en: keo chan EN LOW (giu ESP o reset) de do VOM / kiem rieng duong keo LOW."""
    return hold_pin_low("en", seconds, **kw)


def en_pulse_s(args):
    """`--en-pulse <ms>` -> giay; khong co co nay thi None (dung thang cua esp_boot).

    But danh CU, giu de khong vo nguoi goi cu. `--en-pulse` ep CA HAI duong - tu 2026-11-28 nen dung
    `--en-pulse-nap` / `--en-pulse-reset` de ep rieng tung duong.
    """
    ms = getattr(args, "en_pulse", None)
    return None if ms is None else max(0.01, float(ms) / 1000.0)


def forced_ms(args, which):
    """ms bi ep cho duong `which` ("nap" | "reset"): co rieng truoc, roi `--en-pulse` (ep ca hai)."""
    ms = getattr(args, "en_pulse_" + which, None)
    if ms is None:
        ms = getattr(args, "en_pulse", None)
    return None if ms is None else max(10.0, float(ms))


def steps_of(args, kind, state_path=None):
    """Thang xung (giay) cua duong `kind`, da tinh ca co CLI va BAC DA AN trong file trang thai."""
    fms = forced_ms(args, kind) if args is not None else None
    start = None if fms is not None else esp_boot.load_last_pulse_ms(kind, state_path)
    return esp_boot.pulse_steps_s(kind, forced_ms=fms, start_ms=start)


def remember_pulse(kind, ms, state_path=None):
    """Ghi bac da an vao ~/agv_link/en_pulse_last.json. That bai chi canh bao, khong lam do viec nap.

    `ms` = esp_boot.MANUAL (E3): ghi nhan "an duoc nho NHAN NUT EN TAY" - lan sau VAN leo thang tu
    dau, vi mot bac tu dong chua bao gio an.
    """
    if esp_boot.save_last_pulse_ms(kind, ms, state_path):
        if ms == esp_boot.MANUAL:
            log("da ghi '%s' cho duong %s (%s): bac an duoc nho NHAN EN TAY -> lan sau van leo thang"
                " tu dau" % (esp_boot.MANUAL, kind,
                             esp_boot.pulse_state_path() if state_path is None else state_path))
        else:
            log("da nho bac %.0f ms cho duong %s (%s) - lan sau bat dau tu day"
                % (ms, kind, esp_boot.pulse_state_path() if state_path is None else state_path))
    else:
        err("khong ghi duoc bac xung vao %s (chi mat toi uu hoa, khong anh huong lan nay)"
            % (esp_boot.pulse_state_path() if state_path is None else state_path))


# ------------------------------------------------------- KHO FIRMWARE: liet ke + xac nhan truoc khi ghi
def in_kho(ds=None, rec=None, out=print):
    """`--firmware`: liet ke kho. Moi ban 1 dong ten + 2-4 dong mo ta. KHONG cham phan cung.

    Ban dang chay duoc danh dau '>>' khi DOC DUOC (can cu file `fw_nap_cuoi.json` do chinh
    Agvflash ghi sau khi nap xong). Khong doc duoc thi noi ro la khong biet - khong doan.
    """
    ds = fwstore.danh_sach() if ds is None else ds
    out("Kho firmware: %s" % fwstore.KHO)
    if not ds:
        out("  (chua co ban nao) - them: python3 ESP32_AGV/tools/fwstore.py them fm<x.y.z> <env>")
        return 0
    r = fwstore.doc_nap_cuoi() if rec is None else rec
    chay = fwstore.dang_chay(ds, r)
    for mt in ds:
        for ln in fwstore.dong_mo_ta(mt, chay):
            out(ln)
    if chay:
        out("'>>' = ban Agvflash nap lan cuoi (%s). ESP co the da duoc nap bang duong khac."
            % (r or {}).get("luc_text", time.strftime("%Y-%m-%d %H:%M",
                                                      time.localtime((r or {}).get("luc", 0)))))
    elif r and r.get("env"):
        out("Lan nap cuoi la env '%s' (khong qua kho) -> khong biet ESP dang chay ban nao."
            % r["env"])
    else:
        out("Chua doc duoc ESP dang chay ban nao (chua co lan nap nao qua Agvflash).")
    out("Nap lai mot ban: Agvflash <ten ban>  (in sha256 + hoi xac nhan truoc khi ghi)")
    return 0


ROOM_HEADER = os.path.join(REPO, "ESP32_AGV", "include", "config_room.h")
VANG, HET_MAU = "\033[1;33m", "\033[0m"


def canh_bao_ma_khung(mt, header=None):
    """Dong canh bao khi ROOM_HASH cua config_room.h hien tai khac ma khung cua ban; "" neu khong.

    CHI DOC file. Khong co config_room.h -> khong co gi de so. Canh bao KHONG chan viec nap
    (co the co y lui ban).
    """
    try:
        with open(header or ROOM_HEADER, "r", encoding="utf-8", errors="replace") as f:
            m = re.search(r'#define[ \t]+ROOM_HASH[ \t]+"([^"]*)"', f.read())
    except OSError:
        return ""
    if not m or m.group(1) == mt.get("ma_khung"):
        return ""
    return ("CANH BAO: config_room.h hien tai co ma khung %s, ban %s la %s."
            % (m.group(1), mt.get("ten"), fwstore.nhan_ma_khung(mt)))


def in_ma_khung(mt, out, header=None):
    out("  %s" % fwstore.nhan_ma_khung(mt))
    cb = canh_bao_ma_khung(mt, header)
    if cb:
        out(VANG + cb + HET_MAU)


def xac_nhan_ban(mt, hoi=None, out=log, errf=None, header=None):
    """In sha256 cua ban trong kho roi HOI XAC NHAN. True = nguoi dung dong y nap.

    Luon chay TRUOC khi cham chan / ghi flash. sha256 duoc tinh LAI tu file that va so voi
    bang trong fm.json: lech mot bit la DUNG, khong hoi gi.
    """
    e = errf or err
    out("ban %s trong kho: %s" % (mt.get("ten"), mt["_dir"]))
    out("  build %s | commit %s | env %s | fw %s"
        % (mt.get("ngay_build", "?"), mt.get("commit", "?") or "?", mt.get("env", "?"),
           mt.get("fw_version", "?") or "?"))
    if mt.get("tom_tat"):
        out("  %s" % mt["tom_tat"])
    for n in fwstore.FILES:
        fp = os.path.join(mt["_dir"], n)
        if os.path.isfile(fp):
            out("  sha256 %-15s %s" % (n, fwstore.sha256_file(fp)))
    loi = fwstore.kiem(mt)
    if loi:
        for ln in loi:
            e("ban %s KHONG toan ven: %s" % (mt.get("ten"), ln))
        e("khong nap ban hong.")
        return False
    out("sha256 khop bang trong fm.json.")
    in_ma_khung(mt, out, header)
    tl = (hoi or input)("Nap ban %s len ESP xe moi? (go 'y' de nap, Enter de bo): " % mt.get("ten"))
    if str(tl).strip().lower() not in ("y", "yes"):
        out("nguoi dung khong xac nhan -> KHONG nap gi.")
        return False
    return True


class _Duong(argparse.Action):
    """`--usb` / `--gpio`: hai co, MOT dong tro giup. Luu 'usb' / 'gpio' vao args.duong."""

    def __init__(self, option_strings, dest, help=None, **kw):     # noqa: A002
        super().__init__(option_strings, dest=dest, nargs=0, default=None, help=help, **kw)

    def __call__(self, parser, namespace, values, option_string=None):
        setattr(namespace, self.dest, (option_string or "--usb").lstrip("-"))


def ghi_lan_nap(rc, ban, env, dry_run=False, ghi=None):
    """Nap XONG (rc = 0) -> ghi lai da nap ban nao, de `--firmware` danh dau ban dang chay.

    Nap bang ten env (khong qua kho) cung duoc ghi, nhung KHONG co ten ban -> `--firmware`
    noi thang la khong biet ESP dang chay ban nao (khong doan).
    """
    if rc != 0 or dry_run:
        return rc
    sha = (ban.get("sha256") or {}).get("firmware.bin") if ban else None
    ok = (ghi or fwstore.ghi_nap_cuoi)(ban["ten"] if ban else None, env=env, sha=sha)
    if ok:
        log("da ghi lan nap (%s) vao %s" % (ban["ten"] if ban else env, fwstore.nap_cuoi_path()))
    else:
        err("khong ghi duoc %s (chi mat dau danh cua --firmware)" % fwstore.nap_cuoi_path())
    return rc


# Co DA BO 2026-12-09 (nguoi dung duyet): bao bang mot cau ro rang thay vi loi argparse kho hieu.
CO_DA_BO = {
    "--baud-fast": "ban 5.20 da chot nap o 115200; muon doi baud thi sua BAUDS trong flash_gpio.py",
    "--boot-test": "viec no lam nay nam trong buoc 'doc nhe xac nhan DOWNLOAD' cua chinh duong nap;"
                   " do chan thi dung --hold-io0 / --hold-en",
}


def main_test(args):
    """`--test`: build env blank_test -> nap qua GPIO (cung luong voi nap thuong) -> reset -> doc UART0."""
    if args.usb or args.reset_only or args.target:
        err("--test chi chay duong GPIO va khong nhan ten ban / --usb / --reset-only")
        return 2
    build_dir = build_dir_of(TEST_ENV)
    pio_dir = os.environ.get("PLATFORMIO_CORE_DIR") or os.path.expanduser("~/.platformio")
    py = os.path.join(pio_dir, "penv", "bin", "python")
    esptool = os.path.join(pio_dir, "packages", "tool-esptoolpy", "esptool.py")
    files = flash_files(build_dir, pio_dir)
    cmds = [esptool_cmd(py, esptool, GPIO_PORT or GPIO_PORT_TEXT, b, files) for b in BAUDS]
    probe_cmd = esptool_probe_cmd(py, esptool, GPIO_PORT or GPIO_PORT_TEXT)

    if args.dry_run:
        for ln in test_dry_lines(args):
            print(ln)
        for ln in dry_run_lines(TEST_ENV, build_dir, "gpio", GPIO_PORT_TEXT, cmds, args=args,
                                probe_cmd=probe_cmd):
            # --test khong cho PROTO va khong ghi lan nap cuoi
            if "cho state UP" in ln:
                continue
            print(ln)
        for ln in ["[--dry-run] --test: SAU reset cuoi, VAN con dung agv-link: mo %s 115200, xa bo dem, "
                   "nhay EN lai bang esp_boot.reset_pins, cho toi da %.0f s dong `AGV_TEST alive <ms>`"
                   % (GPIO_PORT_TEXT, TEST_TIMEOUT_S),
                   "[--dry-run] --test: thay -> PASS (rc=0); khong thay -> FAIL (rc=%d)" % RC_TEST,
                   "[--dry-run] --test: KHONG ghi %s; ESP con chay firmware thu -> nap lai ban that "
                   "bang `Agvflash fm...` (agv-link se KHONG len PROTO)" % fwstore.NAP_CUOI_NAME]:
            print(ln)
        return 0

    if not require_port():
        return 2
    rc = build_test()
    if rc != 0:
        err("build %s LOI (rc=%d) - khong nap gi, khong dung agv-link" % (TEST_ENV, rc))
        return rc
    for f in [py, esptool] + files[1::2]:
        if not os.path.exists(f):
            err("thieu file %s (build %s chua ra file?)" % (f, TEST_ENV))
            return 2
    if not os.access(GPIO_PORT, os.R_OK | os.W_OK):
        err("khong mo duoc %s bang quyen nguoi dung hien tai (can nhom dialout)." % GPIO_PORT)
        return 2
    log("env %s, firmware %s (%d byte)" % (TEST_ENV, files[7], os.path.getsize(files[7])))
    rc = with_flash_lock(
        lambda: run_gpio([(lambda c=c: run_cmd(c)) for c in cmds],
                         probe=(lambda: run_cmd_cap(probe_cmd)),
                         nap_steps_s=steps_of(args, esp_boot.NAP),
                         reset_steps_s=steps_of(args, esp_boot.RESET),
                         remember=remember_pulse, en_manual=args.en_manual,
                         khoa=flashlock.lock_path(),
                         verify=lambda pins, info: verify_test(
                             pins, info, en_idle_high=en_hold_high_cfg())),
        env=TEST_ENV, duong="gpio")
    print("--test: %s" % ("PASS" if rc == 0 else "FAIL (rc=%d)" % rc), flush=True)
    if rc != 7:
        log("ESP dang chay firmware THU (khong phai ban that); agv-link se khong len PROTO. "
            "Nap lai ban that: Agvflash fm<x.y.z>")
    return rc


def main(argv=None):
    for a in (argv if argv is not None else sys.argv[1:]):
        ten = str(a).split("=", 1)[0]
        if ten in CO_DA_BO:
            err("co %s DA BO (2026-12-09): %s" % (ten, CO_DA_BO[ten]))
            return 2
    ap = make_parser(
        "Agvflash", "Nap firmware ESP32 xe moi: mot ban trong kho (fm*) hoac mot env PlatformIO",
        dung=["Agvflash [-n] <fm1.5.2 | fm1.6.0-<tenphong> | env> | --firmware | --reset-only | --help-all"],
        vi_du=[("Agvflash --firmware", "xem kho co ban nao, ban nao dang chay"),
               ("Agvflash fm1.5.2", "nap ban fm1.5.2 (in sha256 + hoi xac nhan)"),
               ("Agvflash -n new_release", "chi in trinh tu cua env new_release, khong cham gi")],
        luu_y=["KE BANH, GIU NGUYEN pin 3S (pin 3S nuoi ca ESP32 xe moi).",
               "KHONG cam USB khi chay duong GPIO (hai nguon tranh chan RX0)."],
        help_all=True,
        vi_du_them=[("Agvflash --test", "build + nap firmware toi thieu, doc UART0 -> PASS/FAIL"),
                    ("Agvflash --en-pulse-nap 8000 fm1.5.2", "xung EN 8 s de vao DOWNLOAD"),
                    ("Agvflash --en-manual fm1.5.2", "bo thang tu dong: NHAN NUT EN tay roi bam Enter"),
                    ("Agvflash --reset-only --en-pulse-reset 5000", "reset voi xung EN 5 s")],
        luu_y_them=[
            "--test: build env %s (ma nguon blank_test/src), nap qua GPIO, reset," % TEST_ENV,
            "  doc UART0 toi da %.0f s tim 'AGV_TEST alive <ms>' -> PASS, khong thay -> FAIL (rc=%d)."
            % (TEST_TIMEOUT_S, RC_TEST),
            "  Xong ESP con chay firmware thu (agv-link khong len PROTO): nap lai ban that.",
            "Chi nap cho XE MOI: env GPIO phai la new_*, ban trong kho phai co env new_*.",
            "Nap theo TEN BAN (fm*): in sha256 ca 4 file, so voi fm.json, roi HOI XAC NHAN.",
            "Ban hong sha256 / nguoi dung khong go 'y' -> KHONG cham chan nao.",
            "Nap xong ghi ~/agv_link/%s - can cu de --firmware danh dau ban dang chay."
            % fwstore.NAP_CUOI_NAME,
            "Tu dung agv-link truoc esptool va chay lai sau, ke ca khi loi.",
            "Kiem ai dang giu cong UART truoc khi cham chan; tien trinh khac -> DUNG (rc = 6).",
            "Duong NAP va duong RESET co THANG XUNG EN RIENG (muc 13.16).",
            "Truoc khi ghi flash: mot lenh esptool DOC NHE xac nhan ESP DA vao DOWNLOAD.",
            "Het thang xung -> moi NHAN EN TAY (--en-manual); khong nhan duoc thi KHONG ghi (rc = 5).",
            "Bac xung an duoc nho o ~/agv_link/%s; bac nhan tay ghi '%s', khong nho."
            % (esp_boot.PULSE_STATE_NAME, esp_boot.MANUAL),
            "KHOA NAP ~/agv_link/%s: Agvflash thu hai chay song song -> TU CHOI (rc = %d)."
            % (os.path.basename(flashlock.lock_path()), RC_KHOA),
            "Giai thich day du tung co + so do chan: docs/G3_GPIO_UART.md muc 13 (13.17 = bang co)."],
        xem_them_them=["Agvlink status --help", "docs/G3_GPIO_UART.md muc 13"],
    )
    ap.add_argument("target", nargs="?", help=argparse.SUPPRESS)
    an_help(ap, "-h", "--help")      # -h van chay; chi an khoi bang tro giup ngan
    dat_help(ap, "--help-all",
             "In tro giup day du: cac co ky thuat con lai (xem docs/G3_GPIO_UART.md muc 13)")
    ap.add_argument("--firmware", action="store_true",
                    help="Liet ke kho firmware (ban dang chay: dau '>>'), khong nap gi")
    ap.add_argument("-n", "--dry-run", action="store_true", help="Chi in trinh tu, khong cham gi")
    an_co(ap, "--test", action="store_true",
          help="Nap firmware thu toi thieu qua GPIO, doc UART0 -> PASS/FAIL")
    ap.add_argument("--reset-only", action="store_true",
                    help="Chi nhay EN roi cho PROTO (khong nap)")
    # MOT dong tro giup cho hai co: "--usb, --gpio". Hai co van hoat dong rieng y nhu cu
    # (args.usb / args.gpio), chi gop lai khi IN tro giup cho ngan.
    ap.add_argument("--usb", "--gpio", action=_Duong, dest="duong",
                    help="Buoc duong nap (mac dinh: co cap USB -> USB, khong -> GPIO)")
    thangNap = "/".join("%.0f" % x for x in esp_boot.EN_PULSE_NAP_STEPS_MS)
    thangReset = "/".join("%.0f" % x for x in esp_boot.EN_PULSE_RESET_STEPS_MS)
    an_co(ap, "--en-pulse-nap", type=float, metavar="MS",
          help="Ep xung EN (ms) cua duong NAP (vao DOWNLOAD); mac dinh leo thang %s ms" % thangNap)
    an_co(ap, "--en-pulse-reset", type=float, metavar="MS",
          help="Ep xung EN (ms) cua duong RESET ve app; mac dinh leo thang %s ms" % thangReset)
    an_co(ap, "--en-pulse", type=float, metavar="MS",
          help="Ep xung EN (ms) cho CA HAI duong; hai co rieng o tren uu tien hon")
    an_co(ap, "--en-manual", action="store_true",
          help="Bo thang xung tu dong: nguoi dung NHAN NUT EN tren board roi bam Enter")
    an_co(ap, "--hold-io0", type=float, metavar="SECONDS",
          help="Keo IO0 LOW N giay (khong nhay EN) de do VOM tren ESP_IO0")
    an_co(ap, "--hold-en", type=float, metavar="SECONDS",
          help="Keo EN (GPIO%d) LOW N giay roi nha - do VOM tren ESP_EN, khong nap" % PIN_EN)
    args = ap.parse_args(argv)
    args.usb = args.duong == "usb"
    args.gpio = args.duong == "gpio"

    force = args.duong

    if args.firmware:
        # Chi doc kho + file nap cuoi: khong dung dich vu, khong cham chan, khong mo cong serial.
        return in_kho()

    if args.hold_en is not None:
        if args.hold_en <= 0:
            err("--hold-en: thoi gian phai > 0")
            return 2
        if args.dry_run:
            for ln in ["[--dry-run] --hold-en %.1f: stop agv-link -> GPIO%d (EN) LOW %.1f s -> nha"
                       " -> start agv-link" % (args.hold_en, PIN_EN, args.hold_en),
                       "[--dry-run] do VOM tren ESP_EN: phai < 0,3 V"]:
                print(ln)
            return 0
        # KHONG can cong UART: bai nay chi lai chan, khong doc serial (dung duoc ca khi UART sai cau hinh)
        return with_flash_lock(lambda: hold_en(args.hold_en), env="--hold-en", duong="gpio")

    if args.hold_io0 is not None:
        if args.hold_io0 <= 0:
            err("--hold-io0: thoi gian phai > 0")
            return 2
        if args.dry_run:
            for ln in ["[--dry-run] --hold-io0 %.1f: stop agv-link -> GPIO%d (IO0) LOW %.1f s -> nha"
                       " -> start agv-link" % (args.hold_io0, PIN_BOOT, args.hold_io0),
                       "[--dry-run] do VOM tren ESP_IO0: phai < 0,3 V"]:
                print(ln)
            return 0
        if not require_port():
            return 2
        return with_flash_lock(lambda: hold_io0(args.hold_io0), env="--hold-io0", duong="gpio")

    if args.test:
        return main_test(args)

    path, port = choose_path(usb_ports(), force)
    if path == "loi":
        err(port)
        return 2

    if args.reset_only:
        if path == "usb":
            err("--reset-only chi cho duong GPIO (qua EN). Dang co cap USB -> dung --gpio neu muon.")
            return 2
        if args.dry_run:
            for ln in (["[--dry-run] KHOA NAP: tao %s TRUOC khi dung agv-link / cham chan; da co"
                        " lan nap khac -> DUNG (rc=%d)" % (flashlock.lock_path(), RC_KHOA),
                        "[--dry-run] KIEM UART (E1): ai dang giu %s (chi agv-link thi di tiep)"
                        % GPIO_PORT_TEXT,
                        "[--dry-run] sudo systemctl stop %s" % SERVICE,
                        "[--dry-run] GPIO%d/%d -> %s" % (PINS.tx, PINS.rx, gpiomux.UART_ALT)]
                       + reset_dry_lines(args=args)
                       + ["[--dry-run] sudo systemctl start %s" % SERVICE,
                          "[--dry-run] KHOA NAP: xoa (loi / Ctrl+C / SIGTERM cung xoa) - agv-link moi mo cong",
                          "[--dry-run] cho state UP + mode PROTO (toi da %.0f s, in thoi gian da cho)" % PROTO_TIMEOUT_S]):
                print(ln)
            return 0
        if not require_port():
            return 2
        return with_flash_lock(
            lambda: run_gpio([], reset_only=True, reset_steps_s=steps_of(args, esp_boot.RESET),
                             remember=remember_pulse, khoa=flashlock.lock_path()),
            env="--reset-only", duong="gpio")

    if not args.target:
        err("thieu ten ban (fm1.5.2) / env / BUILD_DIR. Xem `Agvflash --firmware`.")
        return 2

    # --- target la TEN BAN trong kho: doc mo ta, kiem sha256, hoi xac nhan ---
    ban = None
    if fwstore.la_ten_ban(args.target):
        try:
            ban = fwstore.doc(args.target)
        except fwstore.LoiKho as e:
            err("%s" % e)
            err("xem kho co ban nao: Agvflash --firmware")
            return 2
    build_dir = build_dir_of(args.target)
    env = ban["env"] if ban else os.path.basename(build_dir)

    if ban is not None and not args.dry_run and not xac_nhan_ban(ban):
        return 2

    if path == "usb":
        cmd = [os.path.join(REPO, "ESP32_AGV", "tools", "flash_usb.sh")]
        if args.dry_run:
            cmd.append("-n")
        cmd += ["-N", build_dir]
        log("co cap USB (%s) -> giao cho flash_usb.sh (duong USB giu nguyen)" % port)
        # G1: duong USB cung nam TRONG khoa - flash_usb.sh cung dung agv-link va mo dung cong do.
        rc = with_flash_lock(lambda: subprocess.call(cmd), env=env, duong="usb")
        return ghi_lan_nap(rc, ban, env, args.dry_run)

    # --- duong GPIO: chi xe moi ---
    if not env.startswith("new_"):
        err("duong GPIO chi danh cho XE MOI: env '%s' khong bat dau bang 'new_'%s."
            % (env, " (env goc cua ban %s)" % ban["ten"] if ban else ""))
        return 2

    pio_dir = os.environ.get("PLATFORMIO_CORE_DIR") or os.path.expanduser("~/.platformio")
    py = os.path.join(pio_dir, "penv", "bin", "python")
    esptool = os.path.join(pio_dir, "packages", "tool-esptoolpy", "esptool.py")
    files = flash_files(build_dir, pio_dir)
    cmds = [esptool_cmd(py, esptool, GPIO_PORT or GPIO_PORT_TEXT, b, files) for b in BAUDS]
    probe_cmd = esptool_probe_cmd(py, esptool, GPIO_PORT or GPIO_PORT_TEXT)

    if args.dry_run:
        nhan = ("%s (ban trong kho, env goc %s)" % (ban["ten"], env)) if ban else env
        if ban is not None:
            for ln in ["[--dry-run] ban %s: in sha256 ca 4 file, so voi fm.json" % ban["ten"],
                       "[--dry-run] sha256 firmware.bin = %s"
                       % (ban.get("sha256") or {}).get("firmware.bin", "?"),
                       "[--dry-run] roi HOI XAC NHAN - khong go 'y' thi khong cham chan nao"]:
                print(ln)
            in_ma_khung(ban, print)
        for ln in dry_run_lines(nhan, build_dir, path, GPIO_PORT_TEXT, cmds, args=args,
                                probe_cmd=probe_cmd):
            print(ln)
        return 0

    if not require_port():
        return 2

    for f in [py, esptool] + files[1::2]:
        if not os.path.exists(f):
            err("thieu file %s (da build env %s chua?)" % (f, env))
            return 2
    if not os.access(GPIO_PORT, os.R_OK | os.W_OK):
        err("khong mo duoc %s bang quyen nguoi dung hien tai (can nhom dialout)." % GPIO_PORT)
        return 2

    log("env %s, firmware %s (%d byte)"
        % (env, files[7], os.path.getsize(files[7])))
    log("duong GPIO: %s (%s), TX = Pi-GPIO%d, RX = Pi-GPIO%d, EN = Pi-GPIO%d, IO0 = Pi-GPIO%d"
        % (GPIO_PORT, GPIO_PORT_WHY, PINS.tx, PINS.rx, PIN_EN, PIN_BOOT))
    rc = with_flash_lock(
        lambda: run_gpio([(lambda c=c: run_cmd(c)) for c in cmds],
                         probe=(lambda: run_cmd_cap(probe_cmd)),
                         nap_steps_s=steps_of(args, esp_boot.NAP),
                         reset_steps_s=steps_of(args, esp_boot.RESET),
                         remember=remember_pulse, en_manual=args.en_manual,
                         khoa=flashlock.lock_path()),
        env=env, duong="gpio")
    return ghi_lan_nap(rc, ban, env, args.dry_run)


# Doc chan + cong tu pi_link/config.ini NGAY KHI IMPORT (sau khi err() da co). Test co the goi lai
# _load_cfg() sau khi doi AGVLINK_CONFIG, hoac dat truc tiep PINS / GPIO_PORT.
_load_cfg()


if __name__ == "__main__":
    sys.exit(main())
