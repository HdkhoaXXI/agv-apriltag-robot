#!/bin/bash
# ============================================================================================
# LOI THOI TU BAN 5.20 (2026-11-20) - CHI DUNG DE DOC / CHAN DOAN DUONG CU.
# Duong Pi <-> ESP32 da DOI sang UART4 tren GPIO8/9 (`dtoverlay=uart4`), KHONG con dung
# PL011 so 0 (ttyAMA0) tren GPIO14/15: ngo VAO cua GPIO15 bi ro ~16 kom xuong GND do back-feed
# 2026-11-18. Script nay van kiem duoc cac dieu kien CHUNG (enable_uart, console noi tiep,
# serial-getty, nhom dialout) nhung `--apply` cua no se dat lai cau hinh CU -> DA BI CHAN.
# Quy trinh dung cho ban 5.20: docs/G3_GPIO_UART.md muc 13 (nguoi dung tu sua config.txt:
# them `dtoverlay=uart4`, BO `dtparam=spi=on`, doi `gpio=23,24=ip,pu` -> `gpio=17,22=ip,pu`).
# ============================================================================================
#
# setup_gpio_uart.sh - bat UART cua Pi 4 tren GPIO14/15 (PL011 -> /dev/ttyAMA0) cho duong
# Pi <-> ESP32 qua header H60/H50 (xe moi). Viet 2026-11-15, xem docs/G3_GPIO_UART.md.
#
#   ./tools/setup_gpio_uart.sh             # = --dry-run: chi KIEM TRA + in thay doi can lam
#   sudo ./tools/setup_gpio_uart.sh --apply   # sao luu roi sua config.txt / cmdline.txt
#   sudo ./tools/setup_gpio_uart.sh --revert  # khoi phuc ban sao luu moi nhat
#
# Dieu kien can co (kiem tra het, in bang):
#   1. config.txt : enable_uart=1
#   2. config.txt : dtoverlay=disable-bt   -> serial0 = PL011 = ttyAMA0 tren GPIO14/15
#   3. cmdline.txt: KHONG co console=serial0/ttyAMA0 (console se chiem cong)
#   4. serial-getty@ttyAMA0 phai masked/disabled
#   5. hciuart phai disabled (neu con, Bluetooth giu UART)
#   6. nguoi dung trong nhom dialout
# Script KHONG BAO GIO tu reboot, khong restart agv-link, khong cham /dev/*.

set -u
BOOT=${BOOT_DIR:-/boot/firmware}
CFG="$BOOT/config.txt"
CMD="$BOOT/cmdline.txt"
STAMP=$(date +%Y%m%d_%H%M%S)
MODE=dry-run
PL011_NODE=/soc/serial@7e201000

R=$'\033[1;31m'; G=$'\033[1;32m'; Y=$'\033[1;33m'; D=$'\033[0;90m'; N=$'\033[0m'
[ -t 1 ] || { R=; G=; Y=; D=; N=; }

usage() { sed -n '2,20p' "$0" | sed 's/^# \?//'; exit "${1:-0}"; }

while [ $# -gt 0 ]; do
  case "$1" in
    --dry-run) MODE=dry-run ;;
    --apply)
      echo "${R}--apply DA BI CHAN tu ban 5.20 (2026-11-20).${N}" >&2
      echo "Script nay cau hinh duong CU (ttyAMA0 tren GPIO14/15), khong con dung nua:" >&2
      echo "  - ngo VAO cua Pi-GPIO15 bi ro ~16 kom xuong GND (back-feed 2026-11-18)," >&2
      echo "  - duong moi la UART4 tren GPIO8/9 (dtoverlay=uart4) qua module chuyen muc." >&2
      echo "Quy trinh dung: docs/G3_GPIO_UART.md muc 13 (nguoi dung tu sua config.txt)." >&2
      echo "Van dung duoc: $0 --dry-run  (chi kiem tra, khong sua gi)." >&2
      exit 2
      ;;
    --revert)  MODE=revert ;;
    -h|--help) usage 0 ;;
    *) echo "${R}Khong hieu doi so: $1${N}"; usage 2 ;;
  esac
  shift
done

die() { echo "${R}LOI: $*${N}" >&2; exit 1; }

[ -f "$CFG" ] || die "khong thay $CFG (dat BOOT_DIR= neu duong dan khac)"
[ -f "$CMD" ] || die "khong thay $CMD"
# Chi bat buoc root khi sua that trong /boot/firmware. BOOT_DIR= (thu nghiem tren thu muc gia)
# khong can root -> co the kiem tra --apply/--revert ma khong cham vao the SD.
if [ "$MODE" != "dry-run" ] && [ "$BOOT" = "/boot/firmware" ] && [ "$(id -u)" -ne 0 ]; then
  die "--$MODE can quyen root: sudo $0 --$MODE"
fi

# ------------------------------------------------------------------ kiem tra
have_cfg() { grep -qE "^[[:space:]]*$1[[:space:]]*$" "$CFG"; }
cmd_has_console() { grep -qE 'console=(serial0|ttyAMA0|ttyS0)' "$CMD"; }

need_enable_uart=0; need_disable_bt=0; need_cmdline=0
have_cfg 'enable_uart=1' || need_enable_uart=1
have_cfg 'dtoverlay=disable-bt' || need_disable_bt=1
cmd_has_console && need_cmdline=1

serial0=$(tr -d '\0' < /proc/device-tree/aliases/serial0 2>/dev/null)
[ -n "$serial0" ] || serial0="?"
in_dialout=no
id -nG "${SUDO_USER:-$USER}" 2>/dev/null | tr ' ' '\n' | grep -qx dialout && in_dialout=yes
# is-enabled tra ve ma loi 1 cho masked/disabled -> khong dung "|| echo", chi lay dong dau
getty=$(systemctl is-enabled serial-getty@ttyAMA0.service 2>/dev/null | head -1)
[ -n "$getty" ] || getty="?"
hciuart=$(systemctl is-enabled hciuart 2>/dev/null | head -1)
[ -n "$hciuart" ] || hciuart="khong co"
ok_getty=1; case "$getty" in masked|disabled) ok_getty=0 ;; esac
ok_hci=1;   case "$hciuart" in masked|disabled|"khong co"|static) ok_hci=0 ;; esac
ok_serial0=1; [ "$serial0" = "$PL011_NODE" ] && ok_serial0=0
ok_dialout=1; [ "$in_dialout" = yes ] && ok_dialout=0
row() { # ten | gia tri | ok(0/1) | cach sua
  local ok=$3
  printf "  %-30s %-34s %s\n" "$1" "$2" \
    "$([ "$ok" = 0 ] && echo "${G}DAT${N}" || echo "${Y}CAN SUA${N}  $4")"
}

echo "${D}=== Hien trang UART cua Pi (che do: $MODE) ===${N}"
row "config.txt enable_uart=1"      "$(have_cfg 'enable_uart=1' && echo co || echo khong)" "$need_enable_uart" "them dong enable_uart=1"
row "config.txt disable-bt"         "$(have_cfg 'dtoverlay=disable-bt' && echo co || echo khong)" "$need_disable_bt" "them dong dtoverlay=disable-bt"
row "cmdline.txt console noi tiep"  "$(cmd_has_console && echo CO || echo khong)" "$need_cmdline" "bo console=serial0/ttyAMA0"
row "alias serial0"                 "$serial0" "$ok_serial0" "can reboot sau khi sua config.txt"
row "serial-getty@ttyAMA0"          "$getty"   "$ok_getty"   "sudo systemctl mask serial-getty@ttyAMA0"
row "hciuart"                       "$hciuart" "$ok_hci"     "sudo systemctl disable --now hciuart"
row "nhom dialout"                  "${SUDO_USER:-$USER}: $in_dialout" "$ok_dialout" "sudo adduser ${SUDO_USER:-$USER} dialout"
echo "  ${D}cmdline.txt: $(wc -l < "$CMD") dong (phai la 1), $(wc -c < "$CMD") byte${N}"
echo

todo=$((need_enable_uart + need_disable_bt + need_cmdline))

# ------------------------------------------------------------------ revert
if [ "$MODE" = revert ]; then
  last_cfg=$(ls -1t "$CFG".bak_* 2>/dev/null | head -1)
  last_cmd=$(ls -1t "$CMD".bak_* 2>/dev/null | head -1)
  [ -n "$last_cfg$last_cmd" ] || die "khong co ban sao luu nao trong $BOOT (config.txt.bak_* / cmdline.txt.bak_*)"
  for pair in "$last_cfg:$CFG" "$last_cmd:$CMD"; do
    src=${pair%%:*}; dst=${pair##*:}
    [ -n "$src" ] || continue
    cp -a "$dst" "$dst.before_revert_$STAMP" || die "khong sao luu duoc $dst"
    cp -a "$src" "$dst" || die "khong khoi phuc duoc $dst"
    echo "${G}Da khoi phuc${N} $dst  <- $src  ${D}(ban truoc khi revert: $dst.before_revert_$STAMP)${N}"
  done
  n=$(wc -l < "$CMD"); [ "$n" -le 1 ] || die "cmdline.txt sau khi khoi phuc co $n dong - PHAI la 1 dong, sua tay ngay"
  echo
  echo "${Y}Can reboot de co hieu luc:${N}  sudo reboot"
  exit 0
fi

# ------------------------------------------------------------------ dry-run
if [ "$MODE" = dry-run ]; then
  if [ "$todo" -eq 0 ]; then
    echo "${G}Khong can sua gi trong $BOOT.${N}"
    [ "$ok_serial0" = 0 ] \
      && echo "serial0 da la PL011 -> /dev/ttyAMA0 dang nam tren GPIO14/15. Khong can reboot." \
      || echo "${Y}config.txt da dung nhung serial0 chua phai PL011 -> can reboot.${N}"
  else
    echo "${Y}Se sua $todo cho khi chay voi --apply:${N}"
    [ "$need_enable_uart" = 1 ] && echo "  + them vao cuoi $CFG : enable_uart=1"
    [ "$need_disable_bt" = 1 ]  && echo "  + them vao cuoi $CFG : dtoverlay=disable-bt"
    [ "$need_cmdline" = 1 ]     && echo "  + bo console=serial0,115200 / console=ttyAMA0,* khoi $CMD"
    echo "  + sao luu truoc khi sua: $CFG.bak_$STAMP , $CMD.bak_$STAMP"
    echo
    echo "Chay that:  ${D}sudo $0 --apply${N}"
  fi
  exit 0
fi

# ------------------------------------------------------------------ apply
if [ "$todo" -eq 0 ]; then
  echo "${G}Khong co gi de sua - khong cham vao $BOOT.${N}"
  [ "$ok_serial0" = 0 ] || echo "${Y}Nhung serial0 chua phai PL011 -> sudo reboot${N}"
  exit 0
fi

cp -a "$CFG" "$CFG.bak_$STAMP" || die "khong sao luu duoc $CFG"
cp -a "$CMD" "$CMD.bak_$STAMP" || die "khong sao luu duoc $CMD"
echo "Da sao luu: $CFG.bak_$STAMP"
echo "Da sao luu: $CMD.bak_$STAMP"

if [ "$need_enable_uart" = 1 ] || [ "$need_disable_bt" = 1 ]; then
  {
    echo ""
    echo "# UART Pi <-> ESP32 qua GPIO14/15 (tools/setup_gpio_uart.sh, $STAMP)"
    [ "$need_enable_uart" = 1 ] && echo "enable_uart=1"
    [ "$need_disable_bt" = 1 ] && echo "dtoverlay=disable-bt"
  } >> "$CFG" || die "khong ghi duoc $CFG"
  echo "${G}Da sua${N} $CFG"
fi

if [ "$need_cmdline" = 1 ]; then
  # cmdline.txt PHAI la dung 1 dong -> xu ly tren 1 dong, khong dung sed theo dong
  new=$(tr '\n' ' ' < "$CMD" \
        | sed -E 's/console=(serial0|ttyAMA0|ttyS0)[^ ]*//g' \
        | tr -s ' ' | sed -E 's/^ +| +$//g')
  [ -n "$new" ] || die "cmdline.txt moi se rong - DUNG LAI, khong sua"
  printf '%s\n' "$new" > "$CMD.new_$STAMP" || die "khong ghi duoc file tam"
  n=$(wc -l < "$CMD.new_$STAMP")
  [ "$n" -eq 1 ] || die "file moi co $n dong (phai 1) - khong thay the, xem $CMD.new_$STAMP"
  grep -q 'root=' "$CMD.new_$STAMP" || die "file moi khong con root= - khong thay the, xem $CMD.new_$STAMP"
  mv "$CMD.new_$STAMP" "$CMD" || die "khong thay the duoc $CMD"
  echo "${G}Da sua${N} $CMD  ->  $(cat "$CMD")"
fi

n=$(wc -l < "$CMD")
[ "$n" -eq 1 ] || die "SAU KHI SUA cmdline.txt co $n dong - PHAI 1 dong. Khoi phuc: sudo $0 --revert"
grep -q 'root=' "$CMD" || die "cmdline.txt khong con root= - khoi phuc ngay: sudo $0 --revert"
echo "${G}Kiem tra lai: cmdline.txt dung 1 dong, con root=.${N}"
echo
echo "${Y}Buoc tiep theo (TOI tu chay, script khong tu reboot):${N}"
echo "    sudo reboot"
echo "Sau khi len lai:  ./tools/setup_gpio_uart.sh   ${D}(phai bao DAT het + serial0 = PL011)${N}"
echo "Quay lai nhu cu:  sudo $0 --revert && sudo reboot"
