#!/usr/bin/env bash
# diag_watch.sh - xem nhanh tinh trang link KHI agv-link DANG CHAY (D2, 2026-11-14).
# KHONG dung dich vu, KHONG mo cong, KHONG gui gi -> chay luc nao cung an toan, ke ca khi xe dang chay.
# Dung:  pi_link/tools/diag_watch.sh [so_lan]      (mac dinh 1; >1 thi lap moi 2 s)
set -u
N="${1:-1}"
S="$HOME/agv_link/status.json"

for i in $(seq 1 "$N"); do
    echo "=== $(date '+%H:%M:%S')  (boot +$(cut -d' ' -f1 /proc/uptime) s) ==="
    if [ -r "$S" ]; then
        python3 -I -c '
import json, sys
d = json.load(open(sys.argv[1]))
u = d["paths"]["usb"]
print("link : state=%s mode=%s active=%s up_s=%s rtt=%s ms" % (
    d["state"], d["mode"], d["active"], d["up_s"], d["rtt_ms"]))
print("phuc hoi: ever_up=%s last_sta=%s reopens=%s link_resets=%s esp_resets(thay)=%s switches=%s" % (
    d.get("ever_up"), d.get("last_sta_mode"), d.get("reopens"), d.get("link_resets"),
    d.get("esp_resets"), d.get("switches")))
print("usb  : open=%s rx_alive=%s fail_streak=%s bad_for=%ss settle=%ss" % (
    u["open"], u["rx_alive"], u.get("fail_streak"), u["bad_for_s"], u["settle_s"]))
c = u["counters"]
rx, fe, cs = c.get("rx_lines", 0), c.get("frame_err", 0), c.get("cs_err", 0)
print("dem  : rx_lines=%d frame_err=%d cs_err=%d tx_lines=%d tx_err=%d overrate=%d" % (
    rx, fe, cs, c.get("tx_lines", 0), c.get("tx_err", 0), c.get("overrate", 0)))
if rx:
    print("ti le dong rac: %d%% %s" % (round(100.0 * (fe + cs) / rx),
          "<-- 100%% rac: sai baud / cong ket" if fe + cs >= rx else ""))
' "$S"
    else
        echo "khong doc duoc $S (agv-link khong chay?)"
    fi
    for d in /dev/ttyUSB*; do
        [ -e "$d" ] && echo "stty : $d -> $(stty -F "$d" -a 2>&1 | head -1 | cut -c1-80)"
    done
    echo "log  : $(tail -3 "$HOME/agv_logs/link.log" 2>/dev/null | sed 's/^/       /' | tail -3)"
    if [ "$i" -lt "$N" ]; then sleep 2; fi
done
exit 0
