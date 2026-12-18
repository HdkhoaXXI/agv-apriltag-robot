# ~/.bashrc.d/66-agvtag.sh - lenh tat Agvtag (trang chan doan AprilTag, cong 8083)
# Ban goc: ~/codes_AGV/pi_nav/tagview/shell/66-agvtag.sh

AGVTAG_DIR="$HOME/codes_AGV/pi_nav/tagview"
AGVTAG_PORT=8083

unalias Agvtag 2>/dev/null
# ham tro giup dung chung (docs/HELP_TEMPLATE.md)
type _sc_help >/dev/null 2>&1 || . "$HOME/codes_AGV/tools/bashrc.d/05-helpfmt.sh"


# Mau khop CA dong lenh (neo ^...$-ish) de khong bat nham shell khac / cong 18083 / Agvmap (8082)
AGVTAG_PAT="^(/usr/bin/)?python3 ([^ ]*/tagview/)?app\.py --port $AGVTAG_PORT( |\$)"

_agvtag_running() { pgrep -f "$AGVTAG_PAT" >/dev/null 2>&1; }

Agvtag() {
    case "${1-}" in
        -h|--help)
            _sc_help Agvtag "AGV Live: xem camera + chan doan AprilTag, cong 8083 (pi_nav/tagview)" \
                --dung "Agvtag [start|stop|sim]" --dung "Agvtag --help" \
                --lenhcon "start, on, 1|Bat trang (cong 8083, doc MJPEG cua camlive)" \
                --lenhcon "stop, off, 0|Tat trang" \
                --lenhcon "sim|Bat lai voi --sim: anh tong hop, khong can camera" \
                --tuychon "-h, --help|In tro giup nay" \
                --vidu "Agvtag|xem dang chay hay khong + dia chi http" \
                --vidu "Agvtag sim|thu khong can camera" \
                --luuy "Khong ghi control v4l2, khong ghi apriltag.yaml, khong mo esp.sock." \
                --luuy "Nhip xu ly KHONG gioi han (mac dinh --fps 0), chay theo nhip khung cua camlive; tien trinh tu dat nice +10." \
                --luuy "Muon gioi han lai: chay tay 'python3 app.py --port 8083 --fps 3' trong pi_nav/tagview." \
                --luuy "Log o /tmp/agvtag.log." \
                --xemthem "Agvmap --help, pi_nav/tagview/README.md"
            return 0
            ;;
        start|on|1)
            if _agvtag_running; then
                echo -e "\e[0;33mAgvtag da chay\e[0m"
            else
                echo -e "\e[1;32mBat Agvtag (cong $AGVTAG_PORT, doc MJPEG camlive)...\e[0m"
                (cd "$AGVTAG_DIR" && nohup python3 app.py --port "$AGVTAG_PORT" >>/tmp/agvtag.log 2>&1 &)
                sleep 2
                _agvtag_running || { echo -e "\e[1;31mKhong chay duoc - xem /tmp/agvtag.log\e[0m"; tail -5 /tmp/agvtag.log; }
            fi
            _agvtag_addr
            ;;
        stop|off|0)
            pkill -f "$AGVTAG_PAT" 2>/dev/null && \
                echo -e "\e[1;33mDa tat Agvtag\e[0m" || \
                echo -e "\e[0;90mAgvtag khong chay\e[0m"
            ;;
        sim)
            echo -e "\e[1;32mBat Agvtag --sim (anh tong hop, cong $AGVTAG_PORT)...\e[0m"
            pkill -f "$AGVTAG_PAT" 2>/dev/null
            sleep 0.5
            (cd "$AGVTAG_DIR" && nohup python3 app.py --port "$AGVTAG_PORT" --sim >>/tmp/agvtag.log 2>&1 &)
            sleep 2
            _agvtag_addr
            ;;
        "")
            if _agvtag_running; then
                echo -e "\e[1;32mAgvtag dang chay\e[0m"
                _agvtag_addr
            else
                echo -e "\e[0;90mAgvtag khong chay\e[0m"
            fi
            echo -e "  \e[0;90mAgvtag start | stop | sim   (log: /tmp/agvtag.log)\e[0m"
            ;;
        *) echo "Agvtag: tham so la: $1. Go 'Agvtag --help' de xem tro giup." >&2; return 2 ;;
    esac
}

_agvtag_addr() {
    local ip ts
    ip=$(hostname -I 2>/dev/null | awk '{print $1}')
    ts=$(tailscale ip -4 2>/dev/null | head -1)
    [ -n "$ts" ] && echo -e "  \e[0;36mhttp://${ts}:${AGVTAG_PORT}\e[0m  (Tailscale)"
    [ -n "$ip" ] && echo -e "  \e[0;36mhttp://${ip}:${AGVTAG_PORT}\e[0m"
    echo -e "  \e[0;90mhttp://127.0.0.1:${AGVTAG_PORT}\e[0m"
}
