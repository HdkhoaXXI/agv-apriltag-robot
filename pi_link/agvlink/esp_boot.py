"""Reset ESP32 xe moi qua chan PI_EN / PI_BOOT cua Pi - HAM DUNG CHUNG.

BAN 5.20 (2026-11-20): chan doi tu GPIO23/24 sang **GPIO22 (PI_EN) / GPIO17 (PI_BOOT)**, di qua
module chuyen muc BSS138 (R52 va R53 noi tat 0 om). **TRINH TU CHAN KHONG DOI** - chi doi SO CHAN,
va so chan nay lay tu `gpiomux` (mac dinh) hoac tu `pi_link/config.ini` qua doi tuong GpioMux,
khong viet cung o day. Bang chan day du: xem dau `agvlink/gpiomux.py`.

Vi sao co module nay (su co 2026-11-16 ~10:23, docs/G3_GPIO_UART.md muc 10):
    `Agvflash new_t06_move_map` nap flash DAT (Hash verified) nhung sau do ESP IM HOAN TOAN
    (agv-link: "het giai doan on dinh, da bo 0 byte", 24 lan LINK_DOWN). `Agvflash --reset-only`
    thi ESP chay ngay -> firmware khong loi. Nguyen nhan nghi ngo: luc NHA EN thi IO0 chua kip len
    HIGH (truoc day chi NHA IO0 ve INPUT + pull-up, dien tro 1k + pull-up noi ~50k len cham),
    nen ESP doc IO0 = LOW va vao lai che do DOWNLOAD -> im lang.

Cach sua: trong luc nhay EN thi LAI GPIO24 (IO0) OUTPUT HIGH chu dong, chi nha IO0 ve INPUT
keo len SAU khi da tha EN them `BOOT_HOLD_S`.

THAY DOI QUY TAC CO CHU DICH (nguoi dung yeu cau 2026-11-16):
  - Truoc day: gpiomux KHONG BAO GIO lai GPIO23/24 len HIGH (chi keo LOW, nha = INPUT keo len).
    2026-11-16: GPIO24 (ESP_IO0) DUOC lai OUTPUT HIGH trong ham reset dung chung o day.
  - **2026-11-18 (nguoi dung duyet) - BO lai HIGH, tro ve chi NHA (INPUT + pull-up):** R53 da duoc
    NOI TAT 0 om tren bo va chan IO0 co pull-up ~963 om len 3V3 (do IO0-3V3) -> suon len cua IO0
    nhanh, khong can lai chu dong nua. Lai HIGH qua day 0 om con NGUY HIEM: neu nguoi thu de nut
    BOOT (IO0 -> GND) trong luc Pi lai HIGH thi chan Pi bi chap xuong GND (> 60 mA, vuot 16 mA).
    gpiomux.esp_drive_high() van con (chi cho GPIO24) nhung trinh tu reset KHONG goi nua.
  - Truoc day: "CHI ESP32_AGV/tools/flash_gpio.py duoc cham GPIO23/24". Nay daemon agv-link cung
    goi CHINH HAM NAY khi tu reset ESP de phuc hoi link (`esp_reset_gpio = yes`) - khong viet 2 ban.
  - **2026-11-20 (ban 5.20) - DOI CHAN, KHONG DOI TRINH TU.** PI_EN: GPIO23 -> **GPIO22**;
    PI_BOOT: GPIO24 -> **GPIO17**; UART: GPIO14/15 (ALT0) -> **GPIO8/9 (ALT4, UART4)**. Ly do: ngo
    VAO cua GPIO15 ro ~16 kom va GPIO23 ro ~31 kom xuong GND do back-feed 2026-11-18 -> thay vi bu
    dien ap bang phan mem nhu ban 5.19, di day sang 4 chan lanh va cach ly bang module chuyen muc.
    `en_hold_high` van con trong code nhung config.ini cua xe moi da ve `no` (GPIO22 lanh +
    module keo len 10 kom phia LV). 4 chan cu bi `gpiomux.SAFE_PINS` tu choi.
  - **2026-11-19 (nguoi dung yeu cau) - chan EN (luc do GPIO23) DUOC lai OUTPUT HIGH luc nghi.** Do 2026-11-19
    (cap H60 rut): ngo VAO cua GPIO23 bi ro ~31 kom xuong GND do back-feed 2026-11-18; tang RA van
    tot (HIGH 3,30 V / LOW 0,04 V). De INPUT + pull-up thi dong ro keo ESP_EN xuong 2,44 V, duoi
    nguong HIGH ~2,47 V -> ESP reset that thuong, nap luc duoc luc khong. Chua bang phan mem: khi
    agv-link chay (phien CHAY_XE) thi GPIO23 = OUTPUT HIGH; khi dung - VA khi phien NGHI (nguoi dung
    tat nguon ESP: khong day 3,3 V vao EN cua ESP dang tat) - thi tra ve INPUT + pull-up.
    Co `en_hold_high`: MAC DINH TRONG CODE = `no` (hanh vi cu), chi config.ini cua XE MOI dang bi ro
    dat `yes`. Trinh tu reset giu nguyen, chi doi buoc cuoi: sau xung LOW
    thi EN ve OUTPUT HIGH (`en_high`) chu khong ve INPUT (`en_release`).
    NGUYEN NHAN GOC VAN LA PHAN CUNG - KHONG BAO GIO de ESP co dien khi Pi tat (bat Pi truoc, tat
    Pi sau); phan mem khong chua duoc.

Phan quyet dinh (reset_steps / classify_boot / boot_summary) la thuan Python -> test duoc
(tests/test_esp_boot.py). Phan I/O (EspPins, read_boot_log) chi boc gpiomux / pyserial.
"""

import time

from . import gpiomux

# Chan MAC DINH - chi la ban sao cho tien cua gpiomux.DEFAULT_PINS (mot nguon duy nhat).
# EspPins duoi day luon dung bo chan CUA DOI TUONG GpioMux (`mux.pins`), nen cau hinh
# trong pi_link/config.ini se theo dung; hai hang so nay chi de in log / dry-run.
PIN_EN = gpiomux.DEFAULT_PINS.en      # GPIO22 -> R52 (0 om) -> ESP_EN  (LOW = giu reset)
PIN_BOOT = gpiomux.DEFAULT_PINS.boot  # GPIO17 -> R53 (0 om) -> ESP_IO0 (HIGH luc nha EN = boot firmware)

# ================================================================ DO DAI XUNG EN
# CHAN EN DANG O TRANG THAI BIEN (nguoi dung chot 2026-11-28 sau khi do them buoi chieu). Bang chung
# chinh la mot cap ket qua TRAI NGUOC voi CUNG mot do dai xung, cung mot ngay, cung mot bo:
#
#   10:51  vao DOWNLOAD, xung 100 ms  -> DAT (nap xong)
#   15:13  vao DOWNLOAD, xung 100 ms  -> KHONG DAT: esptool "Invalid head of packet (0x24)"
#   15:13  reset ve app, 500 ms -> khong; 1000 ms -> khong; 2000 ms -> CO (VUA_BOOT)
#   15:13  `--hold-en 10`            -> CO reset; VOM tai ESP_EN = 0,21 V
#   15:16  `--en-pulse 2000`         -> vao DOWNLOAD DAT, reset cuoi DAT ngay lan 1 ($BOOT 1.2.0)
#
# Doc so do nay: duong EN phia phan cung DAT (0,21 V << VIL), khong phai dut hay ro.
#
# CHU Y - LOI GIAI THICH CU O DAY LA SAI, da sua 2026-11-28: ban 1.1.0 viet "tu tren EN xa chua kip
# (RC)". Tinh lai thi tu 0,1 uF xa qua kenh MOSFET (~3-30 om) co 3 x RC = 0,9-9 US, con xung 100 ms
# dai gap ~10 000 lan the; ESP32 chi can EN thap co micro giay. Nguoc lai, de mat 2 s moi xuong duoi
# VIL 0,825 V thi duong xa phai la ~14 MOhm - nhung luc do muc MOT CHIEU se la 0,002 V, khong phai
# 0,21 V da do. Mo hinh "mot tu + mot dien tro xa" KHONG giai thich duoc bo so do nay.
# CO CHE THAT SU CHUA BIET (can soi oscilloscope): 3 gia thuyet con lai + phep do phan biet + de
# xuat sua bo nam o docs/G3_GPIO_UART.md muc 13.16. Dieu CHAC CHAN la: xung ngan la BIEN, xung >= 2 s
# LUON an. Phan mem khong doan do dai nua ma KIEM CHUNG ket qua (xem flash_gpio.enter_download).
# Vi vay:
#   - khong con "xung ngan cho duong nap, xung dai cho duong reset" (ban 1.1.0/1.2.0 doan sai: so
#     100 ms DAT luc 10:51 chi la may man, khong phai quy luat);
#   - MOI DUONG MOT THANG RIENG.
# Phan tich phan cung day du (phep tinh RC, cai gi bi loai tru, de xuat sua bo): muc 13.16 noi tren.
#
# CAP NHAT 2026-12-20 (nguoi dung yeu cau) - THANG BAT DAU LAI TU 100 ms. Bang chung MOI, do bang
# `ESP32_AGV/tools/gpio_soak.py` chieu 19:02-19:18 ngay 20/12 (data/2026-12-20/gpio_soak/README.md):
# 168/168 luot nhay EN deu an, trong do 10/10 luot o 100 ms va 10/10 o 200 ms; moi luot deu IM HOAN
# TOAN trong luc giu EN (gui $PING khong co $ACK) roi ra `rst:0x1` + `$BOOT` khi nha. Tuc o trang
# thai day hien nay, 100 ms DU de reset chip - khac han so do 28/11 o tren. Thang van LEO khi bac
# ngan truot, nen truong hop xau nhat chi mat them mot vong nhay EN; con truong hop THUONG (xung
# ngan an ngay) tiet kiem ~1,9 s moi duong so voi bac dau 2000 ms.
EN_PULSE_NAP_STEPS_MS = (100, 500, 2000, 5000)     # duong NAP: vao che do DOWNLOAD (IO0 dang LOW)
EN_PULSE_RESET_STEPS_MS = (100, 500, 2000, 5000)   # duong RESET ve app (reset cuoi / `--reset-only`)
EN_PULSE_NAP_STEPS_S = tuple(ms / 1000.0 for ms in EN_PULSE_NAP_STEPS_MS)
EN_PULSE_RESET_STEPS_S = tuple(ms / 1000.0 for ms in EN_PULSE_RESET_STEPS_MS)

# Ten CU, giu lam but danh de nguoi goi cu khong vo (daemon.py, flash_gpio.py, test):
EN_PULSE_STEPS_S = EN_PULSE_RESET_STEPS_S      # "thang" khong noi ro = thang RESET
EN_PULSE_S = EN_PULSE_RESET_STEPS_S[0]         # bac dau cua thang RESET
EN_PULSE_DL_S = EN_PULSE_NAP_STEPS_S[0]        # bac dau cua thang NAP

BOOT_HOLD_S = 0.30     # giu IO0 HIGH THEM sau khi da tha EN, truoc khi nha ve INPUT keo len
BOOT_READ_S = 1.5      # thoi gian doc log khoi dong tren cong UART sau khi reset
BOOT_RETRY_MAX = len(EN_PULSE_RESET_STEPS_S) - 1   # so lan NHAY LAI EN (moi lan mot bac dai hon)

# ---------------------------------------------------------------- nho bac da an (yeu cau 4)
# Bac nao da an mot lan thi lan sau BAT DAU TU DO, khong do lai tu bac ngan nhat: mot chan o trang
# thai bien thi bac ngan se that bai lai, va moi lan that bai la mot vong nhay EN + 1,5 s doc log.
PULSE_STATE_NAME = "en_pulse_last.json"
NAP = "nap"                # khoa cua duong NAP trong file trang thai
RESET = "reset"            # khoa cua duong RESET
# Hang muc E3 (2026-11-28): mot bac chi an duoc NHO NGUOI DUNG NHAN NUT EN thi KHONG duoc ghi nhu
# bac tu dong - lan sau se bat dau tu bac do va lai that bai, mat them moi lan mot vong nhay EN.
# Ghi gia tri nay thay cho so ms; load_last_pulse_ms() doc khong ra so -> tu lui ve thang day du.
MANUAL = "manual"
_PULSE_KINDS = (NAP, RESET)
_PULSE_LADDERS = {NAP: EN_PULSE_NAP_STEPS_MS, RESET: EN_PULSE_RESET_STEPS_MS}
BOOT_CAPTURE_S = 3.0   # daemon: cua so ghi lai byte khoi dong sau khi tu reset ESP

# Ket luan doc tu log khoi dong.
#
# Loi 1 cua ban 1.1.0 (phat hien 2026-11-28 tren ban 1.0.0 f873200): `Agvflash --reset-only` bao DAT
# nhung ESP KHONG he reset - $ODO van t = 297675..297855 (tang tiep), khong co $BOOT. Nguyen nhan:
# truoc ban 1.1.0 moi khung cua firmware ($ODO / $STA / $PWR / $CSV / $LOG / $EVT / $ACK / $NAK) deu
# duoc coi la "da boot", trong khi chung chi chung to "APP DANG CHAY" - dung het nhu nhau cho mot phien
# da chay 5 phut. Tu ban 1.1.0 tach hai nghia do:
VUA_BOOT = "VUA_BOOT"      # BANG CHUNG vua khoi dong: $BOOT, rst:0x, ets, hoac khung co t_ms con nho
APP_CHAY = "APP_DANG_CHAY"   # khung app + t_ms LON -> bang chung ESP KHONG reset (phai nhay EN lai)
APP_KHONG_RO = "APP_KHONG_RO"  # khung app nhung khong co t_ms (vd chi $ACK) -> khong ket luan duoc
DOWNLOAD = "DOWNLOAD"      # boot:0x3 / "DOWNLOAD" -> ESP ket che do nap -> phai nhay EN lai
IM_LANG = "IM_LANG"        # khong doc duoc byte nao -> phai nhay EN lai
KHONG_RO = "KHONG_RO"      # co byte nhung khong nhan ra -> coi nhu dang chay, khong nhay lai
# Hai ten cu, GIU LAM BUT DANH de nguoi goi cu (daemon.py) khong vo:
# ca hai truoc day deu co nghia "da boot", nay la cung mot ket luan VUA_BOOT.
FIRMWARE = VUA_BOOT
ROM_OK = VUA_BOOT

# Nhay EN lai khi: ket DOWNLOAD, im lang, hoac co bang chung app cu van dang chay (khong reset duoc).
RETRY_KINDS = (DOWNLOAD, IM_LANG, APP_CHAY)
# `strict = True` (vd `--reset-only`): doi hoi BANG CHUNG vua boot -> cac ket luan mo ho cung phai nhay lai.
STRICT_RETRY_KINDS = RETRY_KINDS + (APP_KHONG_RO, KHONG_RO)
BOOT_FRESH_MS = 5000       # t_ms nho hon nguong nay = vua khoi dong (BOOT_READ_S 1,5 s + le)
PING_SEQ = 60000           # dai seq danh cho $PING cua agv-link (60000-65535; quy tac du an)
BOOT_PING_AT_S = 0.6       # trong cua so doc, gui 1 $PING sau bay nhieu giay (xem BootLogReader)
# Gia tri "boot:0x..." cua ROM = che do nap qua UART. 0x13 / 0x12 ... la SPI_FAST_FLASH_BOOT (boot thuong).
DOWNLOAD_MODES = (0x03, 0x04)
_MARKS = ("rst:0x", "boot:0x", "ets ", "$BOOT")
_ROM_MARKS = ("rst:0x", "ets ")
# Khung cua firmware = app DANG CHAY (firmware hwtest nhu new_t02_io KHONG phat dinh ky -> chi tra loi
# khi duoc hoi; xem BootLogReader gui $PING). MOT MINH chung KHONG chung to vua boot - xem APP_CHAY.
_APP_MARKS = ("$ACK", "$NAK", "$LOG", "$STA", "$PWR", "$EVT", "$ODO", "$CSV")
# Khung co truong thu nhat la t_ms (millis cua ESP). $ACK / $NAK KHONG thuoc nhom nay: truong thu nhat
# cua chung la `seq` (60000-65535 cho $PING cua agv-link) - doc nham thanh t_ms se ket luan sai.
_TIME_MARKS = ("$BOOT", "$LOG", "$STA", "$PWR", "$EVT", "$ODO", "$CSV")


def pulse_state_path(run_dir=None):
    """Duong dan file nho bac xung. Mac dinh ~/agv_link/en_pulse_last.json (run_dir cua agv-link)."""
    import os       # noqa: PLC0415 - module nay duoc import ca khi chi can trinh tu chan
    d = run_dir or os.path.expanduser("~/agv_link")
    return os.path.join(d, PULSE_STATE_NAME)


def load_pulse_state(path=None):
    """Doc file nho bac -> dict (rong neu thieu file / file hong). KHONG BAO GIO nem ngoai le:
    thieu file chi co nghia "chua biet gi", phai lui ve thang day du, khong duoc lam do viec nap."""
    import json     # noqa: PLC0415
    try:
        with open(path or pulse_state_path(), "r") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:       # noqa: BLE001 - file trang thai la toi uu hoa, khong phai dieu kien chay
        return {}


def load_last_pulse_ms(kind, path=None):
    """Bac (ms) da an gan nhat cua duong `kind` (NAP / RESET). None = chua biet / so vo ly."""
    v = load_pulse_state(path).get(kind)
    try:
        ms = int(v)
    except (TypeError, ValueError):
        return None
    return ms if 1 <= ms <= 60000 else None


def save_last_pulse_ms(kind, ms, path=None):
    """Ghi bac da an cua duong `kind`. Tra ve True/False; that bai KHONG lam do viec nap.

    `ms` co the la MANUAL ("manual") - bac an duoc nho NGUOI DUNG nhan nut EN (E3): ghi lai de biet
    chuyen gi da xay ra, nhung lan sau van leo thang tu dau (load_last_pulse_ms tra None).
    """
    import json     # noqa: PLC0415
    import os       # noqa: PLC0415
    if kind not in _PULSE_KINDS:
        return False
    p = path or pulse_state_path()
    d = load_pulse_state(p)
    d[kind] = MANUAL if ms == MANUAL else int(round(ms))
    d[kind + "_luc"] = time.strftime("%Y-%m-%d %H:%M:%S")
    try:
        os.makedirs(os.path.dirname(p) or ".", exist_ok=True)
        tmp = p + ".tmp"
        with open(tmp, "w") as f:
            json.dump(d, f, indent=1, sort_keys=True)
            f.write("\n")
        os.replace(tmp, p)         # thay the nguyen khoi: khong de lai file nua voi
        return True
    except Exception:       # noqa: BLE001
        return False


def pulse_steps_ms(kind, forced_ms=None, start_ms=None, ladder=None):
    """Thang xung (ms) cua duong `kind`.

    - `forced_ms` (co `--en-pulse-nap` / `--en-pulse-reset` / `--en-pulse`): DUNG DUNG mot bac do,
      khong leo thang - nguoi dung da noi ro muon bao nhieu.
    - `start_ms` (bac da an gan nhat, doc tu file trang thai): **KHONG CON CAT BOT THANG** tu
      2026-12-20 (nguoi dung yeu cau). Truoc do no BO cac bac NGAN HON no, nen mot lan phai dung
      5000 ms la tu do ve sau MOI lan nap deu bat dau tu 5000 ms - `~/agv_link/en_pulse_last.json`
      ngay 20/12 dang nho `{"nap": 5000, "reset": 5000}`, tuc moi lan nap mat them ~9,8 s giu EN du
      bac 100 ms van an (gpio_soak: 168/168). Nay thang LUON chay tu bac ngan nhat va van leo neu
      truot: mat nhieu nhat mot vong nhay EN, duoc lai gan 10 s moi lan nap.
      Tham so duoc GIU trong chu ky ham de khong vo nguoi goi cu; gia tri chi con dung de GHI LOG.
    """
    lad = tuple(ladder if ladder is not None else _PULSE_LADDERS.get(kind, EN_PULSE_RESET_STEPS_MS))
    if forced_ms is not None:
        return (int(round(forced_ms)),)
    return lad


def pulse_steps_s(kind, forced_ms=None, start_ms=None, ladder=None):
    """Nhu pulse_steps_ms() nhung tra ve GIAY (don vi cua reset_pins / sleeper)."""
    return tuple(ms / 1000.0 for ms in pulse_steps_ms(kind, forced_ms, start_ms, ladder))


def ping_frame(seq=PING_SEQ):
    """Khung `$PING,<seq>*CS` de hoi firmware im lang (dung chung protocol.build - khong tu tinh CS)."""
    from . import protocol      # noqa: PLC0415 - tranh vong import khi chi dung trinh tu chan
    return protocol.build("PING", seq)


# ---------------------------------------------------------------- quyet dinh (thuan Python)

def reset_steps(pulse_s=EN_PULSE_S, hold_s=BOOT_HOLD_S, set_uart=True, en_idle_high=False):
    """Trinh tu chan cua mot lan reset. Tra ve tuple (ten_thao_tac, tham_so).

    Thu tu co y (su co 2026-11-16): IO0 phai o muc HIGH TRUOC khi nha EN va giu them `hold_s`
    -> ESP chac chan doc IO0 = HIGH luc het reset -> boot firmware, khong vao DOWNLOAD.
    Tu 2026-11-18 IO0 len HIGH bang cach NHA ve INPUT + pull-up (R53 = 0 om, pull-up 963 om tren bo),
    khong lai OUTPUT HIGH nua. Buoc `boot_release` cuoi giu nguyen (khi do chan da nha -> khong doi gi).

    `set_uart = False`: KHONG dong toi chan UART (daemon dung khi duong dang chay la USB -
    chan TX cua Pi phai giu INPUT de khong tranh chap RX0 voi CP2102).

    `en_idle_high = True` (co `en_hold_high`): THU TU KHONG DOI, chi thay buoc nha EN bang
    `en_high` (chan EN o OUTPUT HIGH). Tu ban 5.20 co nay mac dinh `no` (chan EN la GPIO22 lanh).
    """
    return ((("uart_gpio", None),) if set_uart else ()) + (
            # 2026-11-18: NHA IO0 (INPUT + pull-up 963 om tren bo) thay vi lai OUTPUT HIGH - xem dau file.
            # Van phai lam TRUOC khi nha EN: ESP lay mau IO0 luc het reset.
            ("boot_release", None),
            ("en_low", None),           # chan EN (GPIO22) OUTPUT LOW = giu reset
            ("sleep", pulse_s),
            # het xung: EN len HIGH - IO0 VAN dang HIGH. en_idle_high -> lai OUTPUT HIGH,
            # nguoc lai nha ve INPUT keo len (mac dinh tu ban 5.20).
            ("en_high" if en_idle_high else "en_release", None),
            ("sleep", hold_s),
            ("boot_release", None))     # nha IO0 ve INPUT keo len


def boot_mode_of(text):
    """Lay gia tri 'boot:0xNN' dau tien trong log ROM. None neu khong co."""
    i = text.find("boot:0x")
    if i < 0:
        return None
    hexs = ""
    for ch in text[i + 7:]:
        if ch in "0123456789abcdefABCDEF":
            hexs += ch
        else:
            break
    try:
        return int(hexs, 16)
    except ValueError:
        return None


def boot_time_of(text):
    """t_ms NHO NHAT doc duoc trong cac khung co dau thoi gian (`$ODO,<t>,...`). None neu khong co.

    Day la phep kiem DO MOI: ESP dem millis() tu luc khoi dong, nen t_ms lon = phien da chay lau roi.
    Chi xet `_TIME_MARKS` (KHONG co $ACK / $NAK - truong dau cua chung la seq).
    """
    t = text or ""
    best = None
    for ln in t.replace("\r", "\n").split("\n"):
        i = ln.find("$")
        if i < 0:
            continue
        parts = ln[i + 1:].split(",")
        if len(parts) < 2 or ("$" + parts[0]) not in _TIME_MARKS:
            continue
        try:
            v = int(parts[1])
        except ValueError:
            continue
        if v >= 0 and (best is None or v < best):
            best = v
    return best


def boot_fresh(text, fresh_ms=BOOT_FRESH_MS):
    """True = vua khoi dong, False = phien da chay lau, None = khong co khung nao mang t_ms."""
    t = boot_time_of(text)
    if t is None:
        return None
    return t < fresh_ms


def classify_boot(text, fresh_ms=BOOT_FRESH_MS):
    """Log khoi dong -> VUA_BOOT | DOWNLOAD | IM_LANG | APP_CHAY | APP_KHONG_RO | KHONG_RO.

    DOWNLOAD: ROM in "DOWNLOAD_BOOT", hoac boot mode la 0x03/0x04 (UART download). Luu y
    boot:0x13 LA SPI_FAST_FLASH_BOOT (boot binh thuong) - khong duoc coi la download.

    VUA_BOOT chi duoc tra khi co BANG CHUNG VUA BOOT: dong `$BOOT`, dau ROM (`rst:0x` / `ets `), hoac
    mot khung mang t_ms con nho (< `fresh_ms`). Khung app voi t_ms LON -> APP_CHAY (ESP khong reset).
    Khung app khong mang t_ms (vd chi `$ACK` cua firmware hwtest im lang) -> APP_KHONG_RO: nguoi goi
    quyet dinh (xem `strict`).
    """
    t = text or ""
    if not t.strip():
        return IM_LANG
    if "DOWNLOAD" in t.upper():
        return DOWNLOAD
    mode = boot_mode_of(t)
    if mode in DOWNLOAD_MODES:
        return DOWNLOAD
    fresh = boot_fresh(t, fresh_ms)
    if "$BOOT" in t or fresh is True or any(m in t for m in _ROM_MARKS):
        return VUA_BOOT
    if any(m in t for m in _APP_MARKS):
        return APP_CHAY if fresh is False else APP_KHONG_RO
    return KHONG_RO


def boot_summary(text, max_lines=4, width=100):
    """Tom tat NGAN cac dong dang ke cua log khoi dong (de ghi log, khong bo trang)."""
    t = text or ""
    if not t.strip():
        return "(khong co byte nao)"
    keep = [ln.strip() for ln in t.replace("\r", "\n").split("\n")
            if ln.strip() and any(m in ln for m in _MARKS)]
    if not keep:
        keep = [ln.strip() for ln in t.replace("\r", "\n").split("\n") if ln.strip()][:max_lines]
    out = [ln[:width] for ln in keep[:max_lines]]
    extra = len(keep) - len(out)
    return " | ".join(out) + (" | (+%d dong)" % extra if extra > 0 else "")


# ---------------------------------------------------------------- chan (boc gpiomux)

class EspPins:
    """Boc gpiomux.GpioMux: chi 4 chan cua bo (`mux.pins`) - ban 5.20: GPIO8/9/17/22.

    SO CHAN luon lay tu `mux.pins`, khong tu PIN_EN / PIN_BOOT, de cau hinh trong
    pi_link/config.ini co hieu luc that su (va de 4 chan cu 14/15/23/24 khong the quay lai -
    gpiomux.SAFE_PINS tu choi).

    Chan EN duoc keo LOW (giu reset) hoac LAI HIGH (giu ESP chay, khi `en_hold_high`). Chan BOOT
    (IO0) duoc keo LOW (luc nap) hoac LAI HIGH (luc nhay EN, tu 2026-11-16).
    Nha ca hai = INPUT keo len (dung trang thai config.txt `gpio=17,22=ip,pu`).
    """

    def __init__(self, mux):
        self.mux = mux

    @property
    def pins(self):
        return self.mux.pins

    def uart_gpio(self):
        """Chan TX/RX cua Pi -> ALT4 (UART4). agv-link co the da nha TX khi dang dung USB."""
        self.mux.uart_gpio_mode()

    def boot_low(self):
        self.mux.esp_drive_low(self.pins.boot)

    def boot_high(self):
        self.mux.esp_drive_high(self.pins.boot)

    def boot_release(self):
        self.mux.esp_release(self.pins.boot, pull="up")

    def en_low(self):
        self.mux.esp_drive_low(self.pins.en)

    def en_high(self):
        """Chan EN o OUTPUT HIGH - giu ESP_EN o muc cao (co `en_hold_high`)."""
        self.mux.esp_drive_high(self.pins.en)

    def en_release(self):
        self.mux.esp_release(self.pins.en, pull="up")

    def boot_level(self, want=1):
        """DOC LAI muc THAT o chan IO0 (GPLEV), cho toi khi = `want`. Tra ve (muc, so_lan, giay).

        Chi DOC, khong ghi thanh ghi nao - dung de xac nhan IO0 da len CAO truoc khi nha EN
        (ESP lay mau IO0 luc het reset). Them 2026-12-20, KHONG doi trinh tu chan.
        """
        return self.mux.wait_level(self.pins.boot, want)

    def release_all(self):
        self.mux.esp_release_all(pull="up")

    def idle_en_high(self):
        """Ket thuc phien ma VAN giu EN: IO0 ve INPUT keo len, chan EN o OUTPUT HIGH."""
        self.mux.esp_idle_en_high()

    def describe(self):
        return ", ".join("GPIO%d=%s" % (p, self.mux.describe(p)) for p in self.pins)


# ---------------------------------------------------------------- thuc hien

def reset_pins(pins, pulse_s=EN_PULSE_S, hold_s=BOOT_HOLD_S, sleeper=time.sleep, set_uart=True,
               en_idle_high=False):
    """Chay reset_steps() tren doi tuong `pins` (EspPins hoac ban gia trong test)."""
    for op, arg in reset_steps(pulse_s, hold_s, set_uart=set_uart, en_idle_high=en_idle_high):
        if op == "sleep":
            sleeper(arg)
        else:
            getattr(pins, op)()
    return True


def read_boot_log(port, seconds=BOOT_READ_S, baud=115200, log=None):
    """Mo `port` ~`seconds` giay, doc log khoi dong cua ROM + firmware. Tra ve chuoi (co the rong).

    Chi dung khi KHONG co tien trinh nao dang giu cong (flash_gpio.py: agv-link da stop).
    Daemon KHONG goi ham nay (cong dang mo) - no ghi lai byte cua chinh minh, xem BOOT_CAPTURE_S.
    Sau esptool (460800 baud), kernel co the con buffer byte o baud cu -> dat lai 115200 va flush.
    """
    try:
        import serial       # noqa: PLC0415 - chi can khi that su doc cong
    except ImportError as e:
        if log:
            log("khong co pyserial de doc log khoi dong: %s" % e)
        return ""
    buf = b""
    try:
        with serial.Serial(port, baud, timeout=0.2) as s:
            s.baudrate = baud          # dat lai ro rang (sau esptool o baud khac)
            time.sleep(0.05)           # cho kernel chuyen baud xong truoc khi flush
            s.reset_input_buffer()     # bo byte rac con trong kernel buffer
            t0 = time.monotonic()
            while time.monotonic() - t0 < seconds:
                buf += s.read(max(1, s.in_waiting))
    except Exception as e:      # noqa: BLE001 - doc log la phu tro, khong duoc lam do trinh tu nap
        if log:
            log("khong doc duoc log khoi dong tren %s: %s" % (port, e))
    return buf.decode("ascii", "replace")


class BootLogReader:
    """Doc log khoi dong qua cong MO SAN TRUOC khi nhay EN (sua 2026-11-18, viec mo N8).

    Vi sao phai sua: `read_boot_log()` mo cong SAU khi `reset_pins()` chay xong (>= EN_PULSE_S +
    BOOT_HOLD_S = 400 ms) roi con `reset_input_buffer()` -> log ROM (~50 ms) va `$BOOT` (~0,2-0,4 s)
    da troi qua tu lau -> ket luan IM_LANG du ESP boot dung. Gap 3/3 lan ngay 2026-11-18 (21:58,
    22:36, 23:26: nap Hash verified, agv-link len PROTO ngay, nhung `Agvflash` tra rc = 3).

    Cach lam moi:
      1. `before_reset()`: mo cong 115200 va XA byte cu NGAY TRUOC khi nhay EN (sau esptool 460800
         trong kernel con rac) - tu day tro di khong flush nua.
      2. Cong GIU MO xuyen qua reset -> bat duoc ca log ROM va `$BOOT`.
      3. Giua cua so doc, gui 1 `$PING`: firmware hwtest (vd new_t02_io) KHONG phat dinh ky va luc
         nay agv-link dang stop nen khong ai hoi -> khong gui PING thi im lang la binh thuong.
         Co `$ACK`/`$NAK` tra ve la bang chung app DANG CHAY - tu ban 1.1.0 day la APP_KHONG_RO
         (khong mang t_ms nen khong biet vua boot hay khong), KHONG con la FIRMWARE.

    Khong dung `with`: nguoi goi (flash_gpio.final_reset) phai goi `close()` TRUOC khi start lai
    agv-link - chi mot tien trinh duoc mo cong.
    """

    def __init__(self, port, baud=115200, seconds=BOOT_READ_S, ping_at=BOOT_PING_AT_S,
                 log=None, opener=None, clock=time.monotonic, sleeper=time.sleep):
        self.port = port
        self.baud = baud
        self.seconds = seconds
        self.ping_at = ping_at
        self.log = log
        self.clock = clock
        self.sleeper = sleeper
        self._opener = opener
        self.s = None
        self.pings = 0

    def _open_serial(self):
        if self._opener is not None:
            return self._opener(self.port, self.baud)
        import serial       # noqa: PLC0415 - chi can khi that su doc cong
        return serial.Serial(self.port, self.baud, timeout=0.05)

    def open(self):
        """Mo cong neu chua mo. Tra ve True/False (loi doc log KHONG duoc lam do trinh tu nap)."""
        if self.s is not None:
            return True
        try:
            self.s = self._open_serial()
            self.s.baudrate = self.baud     # dat lai ro rang (sau esptool o baud khac)
            return True
        except Exception as e:      # noqa: BLE001 - cong co the dang bi tien trinh khac giu
            if self.log:
                self.log("khong mo duoc %s de doc log khoi dong: %s" % (self.port, e))
            self.s = None
            return False

    def before_reset(self):
        """Goi NGAY TRUOC khi nhay EN: mo cong + xa byte cu (rac cua esptool o baud khac)."""
        if not self.open():
            return False
        try:
            self.sleeper(0.05)          # cho kernel chuyen baud xong truoc khi xa
            self.s.reset_input_buffer()
            if hasattr(self.s, "reset_output_buffer"):
                self.s.reset_output_buffer()
        except Exception as e:      # noqa: BLE001
            if self.log:
                self.log("khong xa duoc bo dem %s: %s" % (self.port, e))
        return True

    def read(self, seconds=None):
        """Doc `seconds` giay (cong da mo san). Gui 1 `$PING` o moc `ping_at`. Tra ve chuoi.

        `seconds` khac None -> doc dung bay nhieu giay thay cho `self.seconds` (khong doi thuoc tinh):
        dung de doc THANH TUNG LAT NGAN khi theo doi UART lau (flash_gpio.cho_bam_en cho nguoi dung
        nhan nut EN). Lat ngan hon `ping_at` thi khong gui `$PING` nao - dung nhu mong doi.
        """
        if not self.open():
            return ""
        buf = b""
        pinged = self.ping_at is None
        han = self.seconds if seconds is None else seconds
        t0 = self.clock()
        while self.clock() - t0 < han:
            try:
                buf += self.s.read(max(1, getattr(self.s, "in_waiting", 0) or 1))
                if not pinged and self.clock() - t0 >= self.ping_at:
                    pinged = True
                    self.s.write(ping_frame())
                    flush = getattr(self.s, "flush", None)
                    if flush:
                        flush()
                    self.pings += 1
            except Exception as e:      # noqa: BLE001 - doc log la phu tro
                if self.log:
                    self.log("loi khi doc log khoi dong tren %s: %s" % (self.port, e))
                break
        return buf.decode("ascii", "replace")

    def read_som(self, seconds=None, lat_s=0.05, fresh_ms=BOOT_FRESH_MS):
        """Nhu read() nhung DUNG NGAY khi log da du de KET LUAN - `seconds` chi con la TRAN.

        Them 2026-12-20 (nguoi dung yeu cau "rut cac cho co dinh"): `read()` luon doc het
        `BOOT_READ_S` = 1,5 s du `$BOOT` thuong den sau ~0,2-0,4 s, nen moi lan nhay EN phi ~1,1 s.
        O day doc thanh lat `lat_s` va thoat ngay khi `classify_boot` ra ket luan CHAC CHAN
        (`VUA_BOOT` = da thay `$BOOT` / dau ROM, hoac `DOWNLOAD`). Cac ket luan MO HO (im lang,
        app dang chay, khong ro) KHONG duoc thoat som: chung chi dung khi da doc het tran.

        Tran, trinh tu chan va thang xung EN khong doi - chi bo phan cho thua sau khi da co bang chung.
        """
        if not self.open():
            return ""
        han = self.seconds if seconds is None else seconds
        buf = ""
        pinged = self.ping_at is None
        t0 = self.clock()
        while self.clock() - t0 < han:
            buf += self.read(min(lat_s, han - (self.clock() - t0)))
            if classify_boot(buf, fresh_ms) in (VUA_BOOT, DOWNLOAD):
                break
            if not pinged and self.clock() - t0 >= self.ping_at:
                # `read()` chi gui $PING khi lat dai hon `ping_at`; lat o day ngan hon nhieu nen
                # phai tu gui, neu khong firmware im lang (hwtest) se khong bao gio tra loi.
                pinged = True
                try:
                    self.s.write(ping_frame())
                    flush = getattr(self.s, "flush", None)
                    if flush:
                        flush()
                    self.pings += 1
                except Exception as e:      # noqa: BLE001 - doc log la phu tro
                    if self.log:
                        self.log("khong gui duoc $PING tren %s: %s" % (self.port, e))
        return buf

    def close(self):
        s, self.s = self.s, None
        if s is None:
            return
        try:
            s.close()
        except Exception as e:      # noqa: BLE001
            if self.log:
                self.log("khong dong duoc %s: %s" % (self.port, e))


def pulse_plan(pulse_s=None, retries=BOOT_RETRY_MAX, steps_s=EN_PULSE_RESET_STEPS_S):
    """Danh sach do dai xung EN cho tung lan thu, DAI DUNG `retries + 1` phan tu.

    Nhay lai thi keo DAI THEM (2 -> 3 -> 5 s) chu khong nhay y nguyen: chan EN o trang thai bien nen
    "khong an" nghia la "chua du lau" (xem khoi EN_PULSE_* o dau file).
    `pulse_s` khac None -> nguoi goi ep mot do dai cho moi lan (dung trong test).
    Muon mot thang DUNG NHU DA CHO (khong dem, khong cat) thi truyen `steps_s` cho reset_and_verify().
    """
    n = retries + 1
    if pulse_s is not None:
        return [float(pulse_s)] * n
    out = [float(x) for x in steps_s[:n]]
    while len(out) < n:                       # retries nhieu hon so buoc -> giu buoc dai nhat
        out.append(out[-1] if out else EN_PULSE_S)
    return out


def reset_and_verify(pins, read_boot, log=None, pulse_s=None, hold_s=BOOT_HOLD_S,
                     retries=BOOT_RETRY_MAX, sleeper=time.sleep, before_reset=None,
                     en_idle_high=False, strict=False, steps_s=EN_PULSE_RESET_STEPS_S):
    """Nhay EN roi doc log khoi dong; DOWNLOAD / im lang / app cu van chay -> nhay lai, XUNG DAI HON.

    `before_reset()` (tuy chon) duoc goi NGAY TRUOC moi lan nhay EN - BootLogReader dung de mo cong
    va xa byte cu truoc khi reset, nho vay khong bo mat log ROM / `$BOOT` (viec mo N8, 2026-11-18).
    `read_boot()` tra ve chuoi log. Toi da 1 + `retries` lan, in ro tung lan va do dai xung da dung.
    Tra ve (ok, lan_thu) voi lan_thu = [(so_lan, ket_luan, tom_tat, xung_s), ...].

    `pulse_s = None` (mac dinh) -> dung thang `steps_s` (mac dinh `EN_PULSE_RESET_STEPS_S` = 2/3/5 s).
    `strict = True` (`--reset-only`): chi DAT khi co bang chung VUA BOOT - ket luan mo ho
    (APP_KHONG_RO / KHONG_RO) cung bi nhay EN lai roi tra False. `strict = False` (duong nap):
    giu nguyen cach cu cho cac ket luan mo ho (viec mo N8 - firmware hwtest im lang chi tra $ACK).
    """
    kinds = STRICT_RETRY_KINDS if strict else RETRY_KINDS
    # `steps_s` da cho + khong ep `pulse_s` -> dung DUNG thang do (khong dem them, khong cat bot):
    # nho vay `--en-pulse-reset 2500` chi nhay MOT lan, va thang da loc theo file trang thai
    # (pulse_steps_s) khong bi dem lai cho du `retries + 1` phan tu.
    plan = (list(steps_s) if steps_s is not None and pulse_s is None
            else pulse_plan(pulse_s, retries, steps_s or EN_PULSE_RESET_STEPS_S))
    tries = []
    for i, pw in enumerate(plan):
        if before_reset is not None:
            before_reset()
        reset_pins(pins, pulse_s=pw, hold_s=hold_s, sleeper=sleeper, en_idle_high=en_idle_high)
        text = read_boot() or ""
        kind = classify_boot(text)
        tries.append((i + 1, kind, boot_summary(text), pw))
        if log:
            log("nhay EN lan %d/%d (giu LOW %.0f ms) -> %s: %s"
                % (i + 1, len(plan), pw * 1000, kind, boot_summary(text)))
        if kind not in kinds:
            return True, tries
        if log and i + 1 < len(plan):
            why = {DOWNLOAD: "ket che do DOWNLOAD", IM_LANG: "im lang",
                   APP_CHAY: "VAN DANG CHAY phien cu (t_ms lon, khong co $BOOT) - EN chua reset duoc"}
            log("ESP %s -> nhay EN lai, giu LOW %.0f ms"
                % (why.get(kind, "cho ket luan mo ho (%s)" % kind), plan[i + 1] * 1000))
    return False, tries
