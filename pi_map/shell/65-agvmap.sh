# ~/.bashrc.d/65-agvmap.sh - lenh tat Agvmap (ban do web AGV, cong 8082)
# Ban goc: ~/codes_AGV/pi_map/shell/65-agvmap.sh

AGVMAP_DIR="$HOME/codes_AGV/pi_map"
AGVMAP_PORT=8082

unalias Agvmap 2>/dev/null
# ham tro giup dung chung (docs/HELP_TEMPLATE.md)
type _sc_help >/dev/null 2>&1 || . "$HOME/codes_AGV/tools/bashrc.d/05-helpfmt.sh"


# Goi tu 99-startup.sh: neu co ban do da luu (~/agv_maps/*.json) thi in 1 dong "AGV Map: N map (...)"
# Chi builtin + glob (khong goi python, khong mo file) de mo shell khong bi cham; ten = ten tep.
_agvmap_login() {
    local f ten csv="" n=0
    for f in "$HOME"/agv_maps/*.json; do
        [ -f "$f" ] || continue
        n=$((n + 1))
        [ "$n" -le 5 ] || continue
        ten="${f##*/}"
        csv="$csv${csv:+, }${ten%.json}"
    done
    [ "$n" -gt 0 ] || return 0
    [ "$n" -le 5 ] || csv="$csv, ..."
    printf '  \e[0;36mAGV Map:\e[0m %s map (%s) - go \e[1;32mAgvflash --firmware\e[0m de load firmware map\n' "$n" "$csv"
}

Agvmap() {
    case "${1-}" in
        -h|--help)
            _sc_help Agvmap "Ban do web AGV tren cong 8082 (pi_map)" \
                --dung "Agvmap [start|stop|sim]" --dung "Agvmap --help" \
                --lenhcon "start, on, 1|Bat trang ban do (cong 8082)" \
                --lenhcon "stop, off, 0|Tat trang ban do" \
                --lenhcon "sim|Bat lai voi --sim: gia lap vi tri xe" \
                --tuychon "-h, --help|In tro giup nay" \
                --vidu "Agvmap|xem dang chay hay khong + dia chi http" \
                --vidu "Agvmap start|bat trang roi in dia chi" \
                --luuy "Chi doc status.json / phien.json cua agv-link; log o /tmp/agvmap.log." \
                --xemthem "Agvtag --help, pi_map/README.md"
            return 0
            ;;
        start|on|1)
            if pgrep -f "python3.*app.py.*--port.*$AGVMAP_PORT" >/dev/null 2>&1; then
                echo -e "\e[0;33mAgvmap da chay\e[0m"
            else
                echo -e "\e[1;32mBat Agvmap (cong $AGVMAP_PORT)...\e[0m"
                cd "$AGVMAP_DIR" && nohup python3 app.py --port "$AGVMAP_PORT" >>/tmp/agvmap.log 2>&1 &
                disown
                sleep 1
            fi
            _agvmap_addr
            ;;
        stop|off|0)
            pkill -f "python3.*app.py.*--port.*$AGVMAP_PORT" 2>/dev/null && \
                echo -e "\e[1;33mDa tat Agvmap\e[0m" || \
                echo -e "\e[0;90mAgvmap khong chay\e[0m"
            ;;
        sim)
            echo -e "\e[1;32mBat Agvmap --sim (cong $AGVMAP_PORT)...\e[0m"
            pkill -f "python3.*app.py.*--port.*$AGVMAP_PORT" 2>/dev/null
            sleep 0.5
            cd "$AGVMAP_DIR" && nohup python3 app.py --port "$AGVMAP_PORT" --sim >>/tmp/agvmap.log 2>&1 &
            disown
            sleep 1
            _agvmap_addr
            ;;
        "")
            if pgrep -f "python3.*app.py.*--port.*$AGVMAP_PORT" >/dev/null 2>&1; then
                echo -e "\e[1;32mAgvmap dang chay\e[0m"
                _agvmap_addr
            else
                echo -e "\e[0;90mAgvmap khong chay\e[0m"
            fi
            echo -e "  \e[0;90mAgvmap start | stop | sim\e[0m"
            ;;
        *) echo "Agvmap: tham so la: $1. Go 'Agvmap --help' de xem tro giup." >&2; return 2 ;;
    esac
}

_agvmap_addr() {
    local ip
    ip=$(hostname -I 2>/dev/null | awk '{print $1}')
    [ -n "$ip" ] && echo -e "  \e[0;36mhttp://${ip}:${AGVMAP_PORT}\e[0m"
    echo -e "  \e[0;90mhttp://127.0.0.1:${AGVMAP_PORT}\e[0m"
}
