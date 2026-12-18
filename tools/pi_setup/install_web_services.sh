#!/usr/bin/env bash
# Cai / go ba dich vu agv-map, agv-tag, agv-loc (duyet 03/12/2026). NGUOI DUNG tu chay.
# Mac dinh CHI IN cac lenh se chay; chi thuc hien khi co --apply.
set -u

HERE="$(dirname "$(realpath "$0")")"
REPO="$(realpath "$HERE/../..")"
# cac bien duoi chi de test thay the (tools/pi_setup khong tu goi sudo / systemctl khi test)
UNIT_DIR="${UNIT_DIR:-/etc/systemd/system}"
PROC_ROOT="${PROC_ROOT:-/proc}"
SS="${SS:-ss}"
SUDO="${SUDO:-sudo}"
SYSTEMCTL="${SYSTEMCTL:-systemctl}"

UNITS=(agv-map agv-tag agv-loc)
STATUS_UNITS=(agv-link camlive agv-map agv-tag agv-loc)
declare -A SRC=([agv-map]="$REPO/pi_map/systemd/agv-map.service"
                [agv-tag]="$REPO/pi_nav/tagview/systemd/agv-tag.service"
                [agv-loc]="$REPO/pi_nav/systemd/agv-loc.service")

. "$REPO/tools/bashrc.d/05-helpfmt.sh"

help() {
    _sc_help install_web_services.sh "Cai agv-map, agv-tag, agv-loc thanh dich vu tu chay khi Pi khoi dong" \
        --dung "tools/pi_setup/install_web_services.sh [--apply] [--uninstall]" \
        --tuychon "--apply|Thuc hien that (can sudo). Khong co: chi in lenh" \
        --tuychon "--uninstall|disable --now va xoa 3 unit (cung can --apply)" \
        --tuychon "-h, --help|In tro giup nay" \
        --vidu "tools/pi_setup/install_web_services.sh|xem truoc, khong doi gi" \
        --vidu "tools/pi_setup/install_web_services.sh --apply|cai va bat" \
        --luuy "agv-loc gui POSE that xuong xe; agv-map co duong dieu khien xe. Ca hai bat ngay khi Pi khoi dong." \
        --luuy "Khong cai sudoers cua nut 'Bat dinh vi' (xem tools/pi_setup/README.md)." \
        --xemthem "tools/pi_setup/README.md"
}

APPLY=0
UNINSTALL=0
for a in "$@"; do
    case "$a" in
        --apply) APPLY=1 ;;
        --uninstall) UNINSTALL=1 ;;
        -h|--help) help; exit 0 ;;
        *) echo "Tham so la: $a. Go --help de xem tro giup." >&2; exit 2 ;;
    esac
done

# in lenh; chi chay khi --apply, loi thi dung
run() {
    if [ "$APPLY" = 1 ]; then
        echo "+ $*"
        "$@" || { echo "LOI (ma $?): $*" >&2; exit 1; }
    else
        echo "[dry-run] $*"
    fi
}

# PID thuoc chinh dich vu $2? (chay lai script khi da cai thi khong tu bao dong)
cua_dich_vu() { grep -q "/$2\.service\$" "$PROC_ROOT/$1/cgroup" 2>/dev/null; }

lenh_cua() { tr '\0' ' ' <"$PROC_ROOT/$1/cmdline" 2>/dev/null; }

CHAN=0
kiem_cong() {   # $1 = cong, $2 = dich vu duoc phep giu
    local out pids p
    out="$("$SS" -ltnpH "sport = :$1")" || { echo "KHONG kiem duoc cong $1 (ss loi)"; CHAN=1; return; }
    if [ -z "$out" ]; then echo "cong $1: trong"; return; fi
    pids="$(grep -o 'pid=[0-9]*' <<<"$out" | cut -d= -f2 | sort -u)"
    if [ -z "$pids" ]; then
        echo "cong $1: DANG BI CHIEM boi tien trinh cua nguoi khac (khong doc duoc PID: sudo ss -ltnp)"
        CHAN=1; return
    fi
    for p in $pids; do
        if cua_dich_vu "$p" "$2"; then
            echo "cong $1: $2.service dang giu (PID $p) - binh thuong"
        else
            echo "cong $1: BI CHIEM boi tien trinh chay tay, PID $p: $(lenh_cua "$p")"
            CHAN=1
        fi
    done
}

kiem_localize() {
    local d p co=0
    for d in "$PROC_ROOT"/[0-9]*; do
        p="${d##*/}"
        local argv=()
        mapfile -d '' argv 2>/dev/null <"$d/cmdline" || continue
        [ "${#argv[@]}" -gt 1 ] || continue
        case "${argv[0]##*/}" in python*) ;; *) continue ;; esac
        local x thay=0
        for x in "${argv[@]:1}"; do [ "${x##*/}" = localize.py ] && thay=1; done
        [ "$thay" = 1 ] || continue
        cua_dich_vu "$p" agv-loc && continue
        echo "localize.py dang chay tay, PID $p: ${argv[*]}"
        co=1
    done
    if [ "$co" = 1 ]; then CHAN=1; else echo "localize.py chay tay: khong co"; fi
}

trang_thai() {
    local u s
    if [ "$APPLY" != 1 ]; then
        for u in "${STATUS_UNITS[@]}"; do echo "[dry-run] $SYSTEMCTL is-active $u"; done
        return
    fi
    echo "--- trang thai (agv-loc co the con 'activating' trong luc cho camlive) ---"
    for u in "${STATUS_UNITS[@]}"; do
        s="$("$SYSTEMCTL" is-active "$u" 2>/dev/null)"
        echo "$u: ${s:-khong ro}"
    done
}

[ "$APPLY" = 1 ] || echo "CHE DO XEM TRUOC - khong thay doi gi. Them --apply de thuc hien."

if [ "$UNINSTALL" = 1 ]; then
    co=()
    for u in "${UNITS[@]}"; do [ -e "$UNIT_DIR/$u.service" ] && co+=("$u"); done
    if [ "${#co[@]}" = 0 ]; then
        echo "Khong co unit nao trong $UNIT_DIR - khong co gi de go."
        exit 0
    fi
    run "$SUDO" "$SYSTEMCTL" disable --now "${co[@]}"
    for u in "${co[@]}"; do run "$SUDO" rm -f "$UNIT_DIR/$u.service"; done
    run "$SUDO" "$SYSTEMCTL" daemon-reload
    trang_thai
    exit 0
fi

for u in "${UNITS[@]}"; do
    [ -f "${SRC[$u]}" ] || { echo "Thieu file unit: ${SRC[$u]}" >&2; exit 1; }
done

echo "--- kiem truoc khi cai ---"
kiem_cong 8082 agv-map
kiem_cong 8083 agv-tag
kiem_localize
if [ "$CHAN" = 1 ]; then
    echo "=> Tat cac tien trinh chay tay truoc (Agvmap stop; Agvtag stop; Ctrl+C cua localize.py)."
    if [ "$APPLY" = 1 ]; then echo "DUNG, chua cai gi." >&2; exit 3; fi
    echo "=> (--apply se DUNG o day; duoi la cac lenh se chay sau khi da tat)"
fi

echo "--- cac buoc ---"
doi=()          # unit da cai tu truoc va nay khac noi dung -> phai khoi dong lai moi nhan
for u in "${UNITS[@]}"; do
    if [ -e "$UNIT_DIR/$u.service" ] && ! cmp -s "${SRC[$u]}" "$UNIT_DIR/$u.service"; then doi+=("$u"); fi
    run "$SUDO" install -m 0644 "${SRC[$u]}" "$UNIT_DIR/$u.service"
done
run "$SUDO" "$SYSTEMCTL" daemon-reload
run "$SUDO" "$SYSTEMCTL" enable --now "${UNITS[@]}"
[ "${#doi[@]}" = 0 ] || run "$SUDO" "$SYSTEMCTL" try-restart "${doi[@]}"
trang_thai
