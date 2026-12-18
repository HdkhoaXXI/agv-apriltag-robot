#!/usr/bin/env bash
# diag_coldboot.sh - chan doan "khoi dong nguoi khong len PROTO" (xe cu, CP2102).
#
# Dung NGAY SAU KHI bat nguon nguoi (Pi + ESP cung len), trong vong vai phut:
#     sudo -v && pi_link/tools/diag_coldboot.sh
#
# Script CHI DOC + reset ESP bang RTS (nhu esptool hard_reset). KHONG nap gi, KHONG gui lenh dieu khien.
# Trinh tu: chup trang thai -> dung agv-link -> doc tho 74880 (baud ROM) -> doc tho 115200 (baud app)
#           -> PING thu -> reset bang RTS -> doc lai 115200 -> chay lai agv-link -> ket luan 1 dong.
# Ket qua luu: ~/agv_logs/diag_coldboot_<ngay-gio>/
set -u

TS="$(date +%Y%m%d_%H%M%S)"
OUT="$HOME/agv_logs/diag_coldboot_$TS"
mkdir -p "$OUT"
log() { echo "$*" | tee -a "$OUT/report.txt"; }

log "=== diag_coldboot $TS (boot +$(cut -d. -f1 /proc/uptime) s) ==="

# ---------------------------------------------------------------- 1. truoc khi dung dich vu
{
    echo "--- uptime/boot"; uptime; cat /proc/uptime
    echo "--- systemd agv-link"; systemctl show agv-link -p ActiveState -p SubState -p ExecMainStartTimestampMonotonic -p NRestarts
    echo "--- status.json"; cat "$HOME/agv_link/status.json" 2>/dev/null; echo
    echo "--- thiet bi"; ls -l /dev/serial/by-id/ 2>&1; ls -l /dev/ttyUSB* 2>&1
    echo "--- dmesg usb/cp210x/tty"; dmesg -T 2>/dev/null | grep -iE "usb|cp210|ttyUSB|xhci|vl805|under-voltage|voltage" | tail -40
    echo "--- stty cua cong khi agv-link DANG mo (baud that ma driver dung)"
    for d in /dev/ttyUSB*; do [ -e "$d" ] && { echo "# $d"; stty -F "$d" -a 2>&1 | head -3; }; done
    echo "--- tien trinh dang mo cong"; fuser -v /dev/ttyUSB* 2>&1
    echo "--- log agv-link (40 dong cuoi)"; tail -40 "$HOME/agv_logs/link.log" 2>/dev/null
} > "$OUT/before.txt" 2>&1
log "[1] Trang thai truoc khi dung dich vu -> before.txt"

# ---------------------------------------------------------------- 2. dung agv-link
log "[2] sudo systemctl stop agv-link"
sudo systemctl stop agv-link
for _ in 1 2 3 4 5 6 7 8 9 10; do systemctl is-active --quiet agv-link || break; sleep 0.5; done
systemctl is-active --quiet agv-link && { log "    KHONG dung duoc agv-link -> thoat"; exit 1; }
restart_link() { log "[9] sudo systemctl start agv-link"; sudo systemctl start agv-link || log "    LOI start - tu chay: sudo systemctl start agv-link"; }
trap restart_link EXIT

# ------------------------------------------------- 3. 4 chan lien ket (TX/RX + ESP EN/IO0)
{
    echo "--- gpiomux.py read (CHI DOC 4 chan cua pi_link/config.ini; ban 5.20: 8/9/17/22)"
    PI_LINK="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)" python3 - <<'PY' 2>&1
import os
import sys
sys.path.insert(0, os.environ["PI_LINK"])
try:
    from agvlink.config import Config
    from agvlink.gpiomux import GpioMux
    cfg = Config()
    m = GpioMux(pins=cfg.pins)
    ten = {cfg.pins.tx: "TX", cfg.pins.rx: "RX", cfg.pins.en: "ESP_EN", cfg.pins.boot: "ESP_IO0"}
    print("cong UART4: %s (%s)" % (cfg.gpio_dev, cfg.gpio_dev_why))
    for p in cfg.pins:
        try:
            print("GPIO%d (%s): %s" % (p, ten[p], m.describe(p)))
        except Exception as e:
            print("GPIO%d (%s): khong doc duoc (%s)" % (p, ten[p], e))
except Exception as e:
    print("khong mo duoc gpiomux: %r" % (e,))
PY
} > "$OUT/gpio.txt" 2>&1
log "[3] 4 chan lien ket (8/9/17/22) -> gpio.txt"

# ---------------------------------------------------------------- 4..8 phan serial
python3 -I - "$OUT" <<'PY' 2>&1 | tee -a "$OUT/report.txt"
import fcntl, glob, os, struct, sys, termios, time
import serial

out = sys.argv[1]
devs = sorted(glob.glob("/dev/serial/by-id/*CP210*"))
if not devs:
    print("[4] KHONG thay thiet bi *CP210* -> khong the chan doan tiep (cap USB / nguon?)")
    sys.exit(0)
dev = devs[0]
print("[4] Cong: %s -> %s" % (dev, os.path.realpath(dev)))

ROM_SIGS = ("rst:0x", "boot:", "ets ", "waiting for download", "Brownout", "brownout",
            "flash read err", "invalid header", "DOWNLOAD_BOOT")


def mlines(fd):
    v = struct.unpack("I", fcntl.ioctl(fd, termios.TIOCMGET, struct.pack("I", 0)))[0]
    names = [("DTR", termios.TIOCM_DTR), ("RTS", termios.TIOCM_RTS), ("CTS", termios.TIOCM_CTS),
             ("DSR", termios.TIOCM_DSR), ("CD", termios.TIOCM_CD), ("RI", termios.TIOCM_RI)]
    return " ".join("%s=%d" % (n, bool(v & b)) for n, b in names)


def open_quiet(baud):
    """Mo cong KHONG reset ESP: open roi xoa DTR+RTS trong 1 ioctl (cach agv-link dung)."""
    s = serial.Serial()
    s.port, s.baudrate, s.timeout = dev, baud, 0.05
    s.exclusive = True
    s.open()
    before = mlines(s.fd)
    fcntl.ioctl(s.fd, termios.TIOCMBIC, struct.pack("I", termios.TIOCM_DTR | termios.TIOCM_RTS))
    s._dtr_state = s._rts_state = False
    print("    chan dieu khien: luc open [%s] -> sau khi xoa [%s]" % (before, mlines(s.fd)))
    return s


def sta_uart_err(txt):
    """uart_err = truong thu 6 cua $STA (dem loi khung phia ESP). None neu khong thay $STA."""
    for l in reversed(txt.splitlines()):
        if l.startswith("$STA,"):
            f = l.split("*")[0].split(",")
            if len(f) >= 7:
                return f[6]
    return None


def grab(s, secs, tag, pings=0):
    """Doc `secs` giay; neu pings > 0 thi gui $PING,60001 lap lai 5 Hz (khong thu lai 1 phat nhu truoc)."""
    buf, n, t0 = b"", 0, time.monotonic()
    sent, next_tx = 0, 0.5
    while time.monotonic() - t0 < secs:
        if sent < pings and time.monotonic() - t0 >= next_tx:
            try:
                s.write(b"$PING,60001*0B\n")
                sent += 1
            except Exception as e:
                print("    loi ghi: %s" % e)
                sent = pings
            next_tx += 0.2
        d = s.read(65536)
        n += len(d)
        if len(buf) < 60000:
            buf += d
        if not d:
            time.sleep(0.01)
    path = os.path.join(out, "raw_%s.bin" % tag)
    open(path, "wb").write(buf)
    txt = buf.decode("ascii", "replace")
    sig = [k for k in ROM_SIGS if k in txt]
    frames = [l for l in txt.splitlines() if l.startswith("$")]
    rate = n / secs
    ue = sta_uart_err(txt)
    print("    %s: %d byte (%.0f B/s; tran vat ly %d B/s), dong $...: %d, chuoi ROM: %s, uart_err(ESP): %s"
          % (tag, n, rate, s.baudrate // 10, len(frames), ", ".join(sig) or "khong",
             ue if ue is not None else "?"))
    if pings:
        print("    da gui %d PING; co ACK: %s" % (sent, "CO" if "ACK,60001" in txt else "khong"))
    for l in txt.splitlines()[:6]:
        print("      | %s" % l[:100])
    return dict(n=n, rate=rate, baud=s.baudrate, frames=len(frames), sig=sig, txt=txt,
                ack="ACK,60001" in txt, uart_err=ue)


res = {}
print("[5] Doc tho 3 s o baud ROM 74880")
try:
    s = open_quiet(74880)
    res["rom"] = grab(s, 3.0, "74880")
    s.close()
except Exception as e:
    print("    LOI: %r" % (e,))

print("[6] Doc tho 3 s o baud app 115200")
try:
    s = open_quiet(115200)
    res["app"] = grab(s, 3.0, "115200")
    s.close()
except Exception as e:
    print("    LOI: %r" % (e,))

print("[7] Mo lai 115200 + gui 10 x $PING,60001 o 5 Hz (xem ESP co tra ACK)")
try:
    s = open_quiet(115200)
    res["ping"] = grab(s, 3.0, "115200_ping", pings=10)
    s.close()
except Exception as e:
    print("    LOI: %r" % (e,))

print("[8] Reset ESP bang RTS (EN low 100 ms) roi doc lai 3 s")
try:
    s = serial.Serial()
    s.port, s.baudrate, s.timeout = dev, 115200, 0.05
    s.exclusive = True
    s.open()
    fcntl.ioctl(s.fd, termios.TIOCMBIC, struct.pack("I", termios.TIOCM_DTR | termios.TIOCM_RTS))
    s.dtr = False          # IO0 = HIGH -> boot binh thuong
    s.rts = True           # EN = LOW
    time.sleep(0.1)
    s.rts = False          # nha EN
    res["reset"] = grab(s, 3.0, "after_reset")
    s.close()
except Exception as e:
    print("    LOI: %r" % (e,))

# ---------------------------------------------------------------- ket luan
def ok(k):
    return k in res and res[k]["frames"] > 0


def storm(k):
    # CHI xet o baud app: o baud ROM 74880 thi du lieu 115200 cua ESP doc ra luon la "rac" va
    # byte/s luon vuot tran -> truoc 2026-11-14 script ket luan sai o day.
    return k in res and res[k]["rate"] > 1.5 * res[k]["baud"] / 10


rx_ok = ok("app") or ok("ping")
ack = res.get("ping", {}).get("ack", False)
any_sig = any(res[k]["sig"] for k in ("rom", "app", "ping") if k in res)

if rx_ok and ack:
    kl = ("ESP SONG va tra ACK PING qua cong nay -> duong va ESP tot; loi (neu co) chi o phia agv-link "
          "(fd mo luc boot bi ket). Xem reopens/link_resets trong status.json.")
elif rx_ok and not ack:
    kl = ("ESP SONG (phat $STA/$ODO sach) nhung KHONG ACK PING -> chieu Pi->ESP khong toi dich; "
          "uart_err cua ESP %s -> %s" % (res.get("app", {}).get("uart_err"),
                                         "khung co toi nhung sai (rac dinh dau dong)"
                                         if (res.get("ping", {}).get("uart_err") or "0") != "0"
                                         else "khung khong toi (TX/day/driver)"))
elif storm("app"):
    kl = "Con du lieu don dap vuot tran baud o BAUD APP (loi driver cp210x/USB) -> cong nghen tu lan mo dau"
elif any_sig and not rx_ok:
    kl = "Thay chuoi ROM nhung khong co khung $ -> ESP dung o ROM/download mode hoac reset lien tuc (EN/IO0, brownout)"
elif ok("reset"):
    kl = "ESP chi chay sau khi reset bang RTS -> luc khoi dong nguoi ESP bi giu reset / treo"
else:
    kl = "KHONG nhan byte hop le nao, ke ca sau reset -> nghi nguon (brownout) / day TX / phan cung"
print("KET LUAN: " + kl)
PY

log "    Ket qua day du: $OUT"
exit 0
