#!/bin/bash
# Cai dat agv-link + toi uu UART/watchdog cua Pi. Chay: sudo bash install_system.sh
#
# Co BO QUA buoc cai watchdog (muc 4) - them 2026-11-22, nguoi dung duyet:
#   sudo AGV_SKIP_WATCHDOG=1 bash install_system.sh     (hoac: sudo bash install_system.sh --no-watchdog)
# MAC DINH (khong co co) GIU HANH VI CU: van cai /etc/systemd/system.conf.d/90-agv-watchdog.conf
# (RuntimeWatchdogSec=10s). Dung co nay khi dang TAT watchdog de chan doan Pi sap - xem
# tools/pi_setup/WATCHDOG.md. Co KHONG xoa file dang co: muon tat thi lam theo muc 3 cua WATCHDOG.md.
# Moi file he thong bi sua deu duoc sao luu thanh <file>.bak_<ngay gio> TRUOC khi sua.
# Sinh san script khoi phuc: pi_link/restore/restore_<ngay gio>.sh
# KHONG tu reboot.
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "Can chay bang sudo"; exit 1; }

SKIP_WATCHDOG=${AGV_SKIP_WATCHDOG:-0}
for a in "$@"; do
  case "$a" in
    --no-watchdog) SKIP_WATCHDOG=1 ;;
    *) echo "Tham so khong hieu: $a (chi co --no-watchdog)"; exit 2 ;;
  esac
done

TS=$(date +%Y%m%d_%H%M%S)
U=pi
H=/home/$U
PL=$H/codes_AGV/pi_link
BOOT=/boot/firmware
RESTORE=$PL/restore/restore_$TS.sh
mkdir -p "$PL/restore"

# Script khoi phuc chi xoa file watchdog neu LAN CAI NAY co cai no (xem muc 4).
if [ "$SKIP_WATCHDOG" = 1 ]; then
  RESTORE_WD="# (lan cai nay bo qua watchdog - khong xoa 90-agv-watchdog.conf)"
else
  RESTORE_WD="rm -f /etc/systemd/system.conf.d/90-agv-watchdog.conf"
fi

backup() { cp -a "$1" "$1.bak_$TS"; echo "  sao luu: $1.bak_$TS"; }

cat > "$RESTORE" <<EOF
#!/bin/bash
# Khoi phuc trang thai truoc lan cai agv-link $TS. Chay: sudo bash $RESTORE  (roi reboot)
set -x
cp -a $BOOT/config.txt.bak_$TS $BOOT/config.txt
cp -a $BOOT/cmdline.txt.bak_$TS $BOOT/cmdline.txt
systemctl unmask serial-getty@ttyS0.service serial-getty@ttyAMA0.service
systemctl enable hciuart
$RESTORE_WD
systemctl disable --now agv-link || true
rm -f /etc/systemd/system/agv-link.service
systemctl daemon-reload
cp -a $H/.bashrc.d/90-helpsc.sh.bak_$TS $H/.bashrc.d/90-helpsc.sh
cp -a $H/.bashrc.d/99-startup.sh.bak_$TS $H/.bashrc.d/99-startup.sh
rm -f $H/.bashrc.d/60-agvlink.sh $H/.local/bin/agvlink
EOF
chown -R $U:$U "$PL/restore"

echo "== 1. config.txt: dtoverlay=disable-bt"
backup $BOOT/config.txt
if ! grep -q '^dtoverlay=disable-bt' $BOOT/config.txt; then
    # muc cuoi file la [all] (da kiem tra) -> them vao cuoi
    # LOI THOI TU BAN 5.20 (2026-11-20): duong Pi <-> ESP da doi sang UART4 tren GPIO8/9
    # (`dtoverlay=uart4`), khong con dung ttyAMA0 tren GPIO14/15 (GPIO15 bi ro ~16 kom).
    # Dong duoi KHONG gay hai (chi tat Bluetooth) nhung cung khong con can cho duong moi.
    # Quy trinh ban 5.20: docs/G3_GPIO_UART.md muc 13 - nguoi dung tu sua config.txt.
    printf '\n# agv-link: PL011 (ttyAMA0) ve GPIO14/15, tat Bluetooth\ndtoverlay=disable-bt\n' >> $BOOT/config.txt
fi

echo "== 2. cmdline.txt: go console=serial0,115200 (giu dung 1 dong)"
backup $BOOT/cmdline.txt
python3 - "$BOOT/cmdline.txt" <<'EOF'
import sys
fn = sys.argv[1]
toks = open(fn).read().split()
new = [t for t in toks if t != "console=serial0,115200"]
open(fn, "w").write(" ".join(new) + "\n")
EOF
if [ "$(wc -l < $BOOT/cmdline.txt)" != 1 ] || grep -q 'console=serial0' $BOOT/cmdline.txt \
   || ! grep -q 'root=LABEL=writable' $BOOT/cmdline.txt; then
    echo "!! cmdline.txt sai -> khoi phuc ban sao luu"; cp -a $BOOT/cmdline.txt.bak_$TS $BOOT/cmdline.txt; exit 1
fi

echo "== 3. Tat serial-getty tren cong UART, tat hciuart (Bluetooth UART)"
systemctl mask serial-getty@ttyS0.service serial-getty@ttyAMA0.service
systemctl disable hciuart || true

if [ "$SKIP_WATCHDOG" = 1 ]; then
  echo "== 4. Watchdog phan cung: BO QUA (co --no-watchdog / AGV_SKIP_WATCHDOG=1)"
  echo "  khong cai 90-agv-watchdog.conf; file dang co (neu con) KHONG bi doi"
  echo "  dang bat / dang tat? xem tools/pi_setup/WATCHDOG.md muc 5"
else
  echo "== 4. Watchdog phan cung qua systemd (co hieu luc sau reboot)"
  install -d /etc/systemd/system.conf.d
  install -m 644 $PL/systemd/90-agv-watchdog.conf /etc/systemd/system.conf.d/90-agv-watchdog.conf
fi

echo "== 5. Service agv-link"
install -m 644 $PL/systemd/agv-link.service /etc/systemd/system/agv-link.service
systemctl daemon-reload
systemctl enable --now agv-link

echo "== 6. Lenh tat trong ~/.bashrc.d (khong sua ~/.bashrc)"
backup $H/.bashrc.d/90-helpsc.sh
backup $H/.bashrc.d/99-startup.sh
install -o $U -g $U -m 644 $PL/shell/60-agvlink.sh $H/.bashrc.d/60-agvlink.sh
python3 - "$H/.bashrc.d/90-helpsc.sh" "$H/.bashrc.d/99-startup.sh" <<'EOF'
import sys
hs, st = sys.argv[1], sys.argv[2]
s = open(hs).read()
if "Agvlink" not in s:
    block = ('\n    _sc_group "AGV link (UART Pi <-> ESP32)"\n'
             '    _sc Agvlink     "agv link"        "Trang thai ket noi ESP32: duong dang dung, thoi gian, so loi"\n'
             '    _sc Agvlog      "agv log"         "Xem log ket noi (Agvlog -f theo doi, -e chi loi, -n N dong)"\n'
             '    _sc Agvrun      "agv run"         "Co phien chay xe: Agvrun 1 = CHAY XE, Agvrun 0 = NGHI (tat nguon ESP)"\n'
             '    _sc_hint "NGHI: mat ESP la binh thuong; CHAY XE: mat ESP -> bao loi UART/nguon"\n')
    i = s.rindex('    echo ""\n}')
    s = s[:i] + block.lstrip("\n") + s[i:]
    open(hs, "w").write(s)
s = open(st).read()
if "_agvlink_login" not in s:
    s = s.replace("    Helpsc\nfi", "    Helpsc\n    type _agvlink_login >/dev/null 2>&1 && _agvlink_login\nfi", 1)
    open(st, "w").write(s)
EOF
install -d -o $U -g $U $H/.local/bin
ln -sfn $PL/bin/agvlink $H/.local/bin/agvlink
chown -h $U:$U $H/.local/bin/agvlink

echo
echo "################ DIFF ################"
for f in $BOOT/config.txt $BOOT/cmdline.txt $H/.bashrc.d/90-helpsc.sh $H/.bashrc.d/99-startup.sh; do
    diff -u "$f.bak_$TS" "$f" || true
done
echo "cmdline.txt so dong: $(wc -l < $BOOT/cmdline.txt)"
echo
systemctl --no-pager --lines=0 status agv-link | head -5 || true
echo
echo "Khoi phuc: sudo bash $RESTORE"
