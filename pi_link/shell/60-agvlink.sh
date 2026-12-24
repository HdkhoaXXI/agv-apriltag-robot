# ~/.bashrc.d/60-agvlink.sh - lenh tat cho agv-link (ket noi UART Pi <-> ESP32)
# Ban goc: ~/codes_AGV/pi_link/shell/60-agvlink.sh

AGVLINK_BIN="$HOME/codes_AGV/pi_link/bin/agvlink"

# ham tro giup dung chung (docs/HELP_TEMPLATE.md)
type _sc_help >/dev/null 2>&1 || . "$HOME/codes_AGV/tools/bashrc.d/05-helpfmt.sh"

unalias Agvlink Agvlog Agvrun Agvflash Agvterm Agvtest 2>/dev/null

# Agvlink - LENH GOC cua ket noi ESP32: chuyen tiep sang chuong trinh 'agvlink'
#   Agvlink                 -> khong chay gi, chi nhac "go Agvlink --help de xem them"
#   Agvlink --help | -h     -> tom tat + danh sach lenh con lay tu 'agvlink --help'
#   Agvlink <lenh con> ...  -> agvlink <lenh con> ... (status, restart, stop, log, phien, ...)
#   Agvlink restart         -> sudo systemctl restart agv-link, cho len PROTO roi in trang thai
#   Agvlink stop            -> sudo systemctl stop agv-link (hoi y/N neu ESP dang RUN / PAUSE)
# Rieng 'Agvlink phien 1|0|chay|nghi' -> agvlink phien --set <...> (cho giong Agvrun)
_agvlink_help() { "$AGVLINK_BIN" --help; }

Agvlink() {
    case "${1-}" in
        "")
            echo -e "  \e[0;90mgo Agvlink --help de xem them\e[0m"
            return 0
            ;;
        -h|--help) _agvlink_help ;;
        phien)
            shift
            case "${1-}" in
                1|chay) set -- --set chay ;;
                0|nghi) set -- --set nghi ;;
            esac
            "$AGVLINK_BIN" phien "$@"
            ;;
        *) "$AGVLINK_BIN" "$@" ;;
    esac
}

# Agvlog - xem log (Agvlog [-n 100] | Agvlog -f theo doi | Agvlog -e chi loi)
Agvlog() {
    case "${1-}" in
        -h|--help)
            _sc_help Agvlog "Xem log ket noi ESP32 cua dich vu agv-link" \
                --dung "Agvlog [-n N] [-f] [-e]" --dung "Agvlog --help" \
                --tuychon "-h, --help|In tro giup nay" \
                --tuychon "-n N|So dong cuoi can in (mac dinh: 40)" \
                --tuychon "-f, --follow|Theo doi lien tuc (Ctrl+C de thoat)" \
                --tuychon "-e, --errors|Chi dong loi / chuyen duong" \
                --vidu "Agvlog -n 200|200 dong cuoi" --vidu "Agvlog -e|chi dong loi" \
                --luuy "Chi doc log, khong mo cong serial." \
                --xemthem "Agvlink log --help (Agvlog la viet tat cua Agvlink log), pi_link/README.md"
            ;;
        *) "$AGVLINK_BIN" log "$@" ;;
    esac
}

# Agvrun - co phien chay xe (xem pi_link/README muc "Phien chay xe"):
#   CHAY XE: mat ESP = LOI -> bao ro trong log, tu phuc hoi day du
#   NGHI   : tat nguon ESP la binh thuong -> chi tham do nhe, khong reset ESP, log khong lap
# Agvrun          -> hien trang thai + menu nho
# Agvrun 1 | 0    -> dat CHAY XE | NGHI ngay
# Agvrun --help   -> cu phap + tro giup cua 'agvlink phien' (khong doi co phien)
Agvrun() {
    local a
    case "${1-}" in
        -h|--help)
            _sc_help Agvrun "Dat / xem co phien chay xe cua agv-link" \
                --dung "Agvrun" --dung "Agvrun 1 | 0 | chay | nghi" --dung "Agvrun --help" \
                --thamso "1, chay|Dat phien CHAY XE (mat ESP = loi, tu phuc hoi day du)" \
                --thamso "0, nghi|Dat phien NGHI (tat nguon ESP la binh thuong)" \
                --tuychon "-h, --help|In tro giup nay" \
                --vidu "Agvrun|xem trang thai + menu [1] chay xe / [0] nghi" \
                --vidu "Agvrun 0|chuyen sang NGHI truoc khi tat nguon ESP" \
                --luuy "Go kem 1 hoac 0 la CO GHI file phien.json; go khong tham so chi doc." \
                --xemthem "Agvlink phien --help (Agvrun la viet tat cua Agvlink phien), docs/ARCHITECTURE.md"
            ;;
        1|chay) "$AGVLINK_BIN" phien --set chay ;;
        0|nghi) "$AGVLINK_BIN" phien --set nghi ;;
        "")
            "$AGVLINK_BIN" phien
            echo -e "  \e[1;32m[1]\e[0m Bat dau chay xe   \e[1;33m[0]\e[0m Nghi (tat nguon ESP)   \e[0;90m[Enter] giu nguyen\e[0m"
            read -r -p "  Chon: " a
            case "$a" in
                1) "$AGVLINK_BIN" phien --set chay ;;
                0) "$AGVLINK_BIN" phien --set nghi ;;
                *) echo -e "  \e[0;90mGiu nguyen\e[0m" ;;
            esac
            ;;
        *) echo "Dung: Agvrun [1|0]   (1 = bat dau chay xe, 0 = nghi / tat nguon ESP)"; return 2 ;;
    esac
}

# Agvflash - nap firmware cho ESP32 XE MOI (ESP32_AGV/tools/flash_new.sh):
#   co cap USB (CP2102) -> nap qua USB nhu cu; khong co -> nap qua cong UART4, Pi tu lai EN/IO0
#   (ban 5.20: Pi-GPIO22 = ESP_EN, Pi-GPIO17 = ESP_IO0, qua module chuyen muc BSS138).
# Agvflash --firmware       -> liet ke KHO FIRMWARE (ESP32_AGV/firmware/fm<x.y.z>[-<tenphong>]), khong nap gi
# Agvflash fm1.5.2          -> nap mot ban trong kho: in sha256 + HOI XAC NHAN truoc khi ghi
# Agvflash <env>            -> nap thuc (vd: Agvflash new_t01_i2c)
# Agvflash -n <env>         -> chi in trinh tu, khong cham gi (thu truoc cho an toan)
# Agvflash --reset-only     -> chi nhay EN roi cho PROTO
# Agvflash --help-all       -> cac co ky thuat con lai (--en-pulse*, --en-manual, --hold-en...)
Agvflash() {
    local sc="$HOME/codes_AGV/ESP32_AGV/tools/flash_new.sh"
    if [ ! -x "$sc" ]; then echo "Agvflash: khong thay $sc" >&2; return 2; fi
    if [ $# -eq 0 ]; then
        echo "Agvflash: thieu ten ban / <env>. Go 'Agvflash --firmware' hoac 'Agvflash --help'." >&2
        return 2
    fi
    ( cd "$HOME/codes_AGV/ESP32_AGV" && "$sc" "$@" )
}

# Agvterm - cong cu DUY NHAT de go lenh tay toi ESP32 qua esp.sock (ban 1.9.0): ghi data/<ngay>/term/.
# Moi tham so (ke ca --help) chuyen thang cho agvterm.py.
Agvterm() { python3 "$HOME/codes_AGV/pi_link/agvlink/agvterm.py" "$@"; }

# Agvtest - menu chay phep thu chuong 5 qua esp.sock (dung chung code cua Agvterm, khong mo cong serial).
# Moi muc phai bam Enter moi chay; thoat giua chung / Ctrl+C / het gio -> tu gui `stop`.
Agvtest() { python3 "$HOME/codes_AGV/pi_link/agvlink/agvtest.py" "$@"; }

# Goi tu 99-startup.sh sau Helpsc: dong "Xe: ... | agv-link ..." + tom tat loi tu lan dang nhap truoc
_agvlink_login() {
    [ -x "$AGVLINK_BIN" ] && timeout 3 "$AGVLINK_BIN" login-summary 2>/dev/null
}
