#!/usr/bin/env bash
# check_rules.sh - kiem tra quy tac cung cua quy tac du an / PLAN_AGV_NEW.md muc 1.3 bang grep.
# Chay: tools/check_rules.sh   (tu thu muc ESP32_AGV). Thoat 0 = dat, 1 = vi pham.
set -u
cd "$(dirname "$0")/.." || exit 2
fail=0
bad() { echo "VI PHAM: $*"; fail=1; }

SRC="src include"

# 1. Cam analogRead, WiFi, Bluetooth
hits=$(grep -rnE 'analogRead|WiFi\.h|BluetoothSerial|esp_wifi|esp_bt|BLEDevice' $SRC 2>/dev/null)
[ -n "$hits" ] && bad "analogRead / WiFi / BT:" && echo "$hits"

# 2. BOARD_OLD / BOARD_NEW chi trong board.h
hits=$(grep -rn 'BOARD_OLD\|BOARD_NEW' $SRC | grep -v '^include/board.h:')
[ -n "$hits" ] && bad "BOARD_OLD/BOARD_NEW ngoai board.h:" && echo "$hits"

# 3. #if HAS_* chi trong driver cua thiet bi (power.cpp, tof.cpp, io.cpp)
#    HAS_VBAT_ADC (do ap pin bang ADC1, 2026-11-18) thuoc driver nguon -> power.cpp
hits=$(grep -rnE '^\s*#\s*(if|elif|ifdef|ifndef).*HAS_(INA219|VBAT_ADC|VL53|BUMPER|BUZZER|PI_PWR_CUT)' $SRC \
       | grep -vE '^src/(power|tof|io)\.cpp:')
[ -n "$hits" ] && bad "#if HAS_* ngoai power.cpp/tof.cpp/io.cpp:" && echo "$hits"

# 3b. Co che do chay RUN_MODE_BENCH / RUN_MODE_MAP chi trong config.h (thuat toan dung RUN_MODE_ID / runMaxWheelRpm())
hits=$(grep -rnE 'RUN_MODE_(BENCH|MAP)' $SRC | grep -v '^include/config.h:')
[ -n "$hits" ] && bad "RUN_MODE_BENCH/MAP ngoai config.h:" && echo "$hits"

# 4. Serial chi trong uart_link.cpp
# Ngoai le: src/hwtest/t00_uart_ab.cpp = bai thu UART THO (a-z/A-Z) qua header, co y khong qua protocol.
hits=$(grep -rnE '^[^/]*\bSerial[0-9]?\s*\.' $SRC | grep -vE '^src/(uart_link\.cpp|hwtest/t00_uart_ab\.cpp):')   # bo qua comment //
[ -n "$hits" ] && bad "Serial ngoai uart_link.cpp:" && echo "$hits"

# 5. Ten file chu thuong (ngoai le: test/stubs/Arduino.h - header cu include dung ten nay)
hits=$(find src include test tools -type f | grep -E '/[^/]*[A-Z][^/]*$' | grep -v '^test/stubs/Arduino.h$')
[ -n "$hits" ] && bad "ten file co chu hoa:" && echo "$hits"

# 6. Dong dau setup() phai la ioSafePinsInit()
for f in src/main.cpp src/hwtest/*.cpp; do
    first=$(awk '/^void setup\(\)/{f=1; next} f && NF {print; exit}' "$f" | sed 's/^\s*//')
    case "$first" in
        ioSafePinsInit\(\)\;*) ;;
        *) bad "$f: dong dau setup() khong phai ioSafePinsInit(): '$first'" ;;
    esac
done

# 7. Khong sua ESP32_AGV_old/
if git -C .. rev-parse >/dev/null 2>&1; then
    ch=$(git -C .. status --porcelain -- ESP32_AGV_old)
    [ -n "$ch" ] && bad "ESP32_AGV_old/ bi thay doi:" && echo "$ch"
fi

# 8. Hang rao lenh tat shell (tools/bashrc.d): ten duy nhat, dong Helpsc, bash -n, --help an toan.
#    CHI DOC repo + thu muc tam; khong cham ~/.bashrc.d/, khong chay cong cu that.
if [ -x ../tools/tests/test_bashrc_d.sh ]; then
    out=$(bash ../tools/tests/test_bashrc_d.sh 2>&1) || { bad "test_bashrc_d.sh:"; echo "$out" | grep -E '^ *LOI|^test_bashrc_d'; }
fi

# 9. Dong $LOG phai VUA ngan sach khung (ban 1.1.0, hang muc A). Chi bao LOI khi dong LUON bi cat
#    du doi so ngan nhat - luc do bat buoc phai tach dong. Danh sach "LUU Y" khong lam fail.
if [ -x tools/check_log_len.py ]; then
    out=$(python3 tools/check_log_len.py --quiet 2>&1) || { bad "check_log_len.py:"; echo "$out"; }
fi

[ $fail -eq 0 ] && echo "check_rules: DAT"
exit $fail
