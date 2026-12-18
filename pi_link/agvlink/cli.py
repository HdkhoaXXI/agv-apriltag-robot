"""Lenh agvlink: run | restart | stop | status | log | login-summary | phien"""

import json
import os
import subprocess
import sys
import time
from types import SimpleNamespace

from .config import Config
from .help_fmt import add_parser, add_subparsers, make_parser
from . import logutil, phien, timeutil

RED, YEL, GRN, GRY, CYA, RST = "\033[1;31m", "\033[1;33m", "\033[1;32m", "\033[0;90m", "\033[0;36m", "\033[0m"
DIM = "\033[2m"
STALE_S = 3.0
SERVICE = "agv-link"
PROTO_WAIT_S = 20.0        # restart: cho toi da bay nhieu giay de len PROTO
PROTO_POLL_S = 0.5
# Tag duoc bao khi dang nhap (ngoai cac dong WARNING/ERROR)
LOGIN_TAGS = {"SWITCH", "LINK_DOWN", "ERROR", "ESP_RESET", "USB_OUT", "NOLINK", "RX0_BUSY"}


def _c(color, s):
    return color + s + RST if sys.stdout.isatty() else s


def _dur(s):
    s = int(s)
    if s < 60:
        return "%ds" % s
    if s < 3600:
        return "%dm%02ds" % (s // 60, s % 60)
    return "%dh%02dm" % (s // 3600, s % 3600 // 60)


def load_status(cfg):
    """Tra ve (status | None, ly_do)."""
    try:
        with open(cfg.status_file) as f:
            st = json.load(f)
    except (OSError, ValueError):
        return None, "khong chay (khong co %s)" % cfg.status_file
    # so bang dong ho don dieu (cung CLOCK_MONOTONIC voi daemon) -> khong sai khi NTP nhay gio
    age = time.monotonic() - st.get("updated_mono", -1e9)
    if age > STALE_S:
        return None, "khong phan hoi (status cu %.0f s)" % age
    return st, ""


def load_phien(cfg):
    """Co phien doc TRUC TIEP tu file -> van dung khi daemon dang dung (thieu file = NGHI)."""
    return phien.read_file(cfg.phien_file)


def phien_color(ph, st):
    """Mau: NGHI = vang; CHAY_XE = xanh khi dang PROTO, do khi mat ESP (giong dong PROTO)."""
    if ph["state"] == phien.NGHI:
        return YEL
    return GRN if st and st.get("state") == "UP" and st.get("mode") == "PROTO" else RED


def phien_text(ph, st):
    """'CHAY XE tu 21:40 (tay)' (+ ghi chu khi NGHI)."""
    t = phien.mo_ta(ph)
    if ph["state"] == phien.NGHI:
        t += " (ESP tat la binh thuong)"
    return t


def phien_status_line(ph, st, color=True):
    return "  Phien      : " + (phien_color(ph, st) + phien_text(ph, st) + RST if color
                                else phien_text(ph, st))


def phien_login_line(ph, st, why, color=True):
    """Dong chao khi mo terminal: 'Xe: CHAY XE | agv-link gpio PROTO'."""
    if st is None:
        link = "agv-link KHONG HOAT DONG"
    elif st["state"] == "UP":
        link = "agv-link %s %s" % (st["active"], st["mode"])
    elif st["state"] == "PROBING":
        link = "agv-link tham do %s" % st["active"]
    else:
        link = "agv-link MAT KET NOI"
    txt = "Xe: %s | %s" % (phien_text(ph, st), link)
    return phien_color(ph, st) + txt + RST if color else txt


def _service_state():
    try:
        r = subprocess.run(["systemctl", "is-active", "agv-link"], capture_output=True, text=True, timeout=2)
        return r.stdout.strip()
    except Exception:
        return "?"


def service_action(action):
    """`sudo systemctl <action> agv-link` -> ma thoat. Test thay the ham nay (khong goi systemctl that)."""
    try:
        return subprocess.run(["sudo", "systemctl", action, SERVICE]).returncode
    except Exception as e:
        print(_c(RED, "Khong goi duoc systemctl %s %s: %s" % (action, SERVICE, e)))
        return 1


def esp_sta_mode(cfg):
    """Che do $STA cuoi cung ESP bao (IDLE/READY/RUN/PAUSE/DONE/FAULT), None neu khong doc duoc.

    CHI doc status.json cua agv-link - khong mo cong serial.
    """
    st, _ = load_status(cfg)
    return (st or {}).get("last_sta_mode")


def one_line(st, why):
    if st is None:
        return _c(RED, "agv-link KHONG HOAT DONG: %s" % why)
    if st["state"] == "UP":
        return _c(GRN, "agv-link OK (%s, %s)" % (st["active"], st["mode"]))
    if st["state"] == "PROBING":
        return _c(YEL, "agv-link dang tham do %s" % st["active"])
    return _c(RED, "agv-link MAT KET NOI (USB: %s, GPIO: %s)" % (
        "co" if st["paths"]["usb"]["dev"] else "khong", "bat" if st["gpio_enabled"] else "tat"))


def cmd_status(cfg, args):
    st, why = load_status(cfg)
    if args.json:
        print(json.dumps(st, indent=2) if st else json.dumps({"error": why}))
        return 0 if st else 1
    print(one_line(st, why) + _c(GRY, "   [systemd: %s]" % _service_state()))
    if st is None:
        print(phien_status_line(load_phien(cfg), None, sys.stdout.isatty()))
        return 1
    if st["state"] == "UP":
        rtt = " | RTT %.1f ms" % st["rtt_ms"] if st.get("rtt_ms") is not None and st["mode"] == "PROTO" else ""
        print("  Ket noi    : %s qua %s, da %s%s" % (st["active"], st["mode"], _dur(st["up_s"] or 0), rtt))
    print(phien_status_line(load_phien(cfg), st, sys.stdout.isatty()))
    print("  Dich vu    : chay %s, %d lan chuyen duong, ESP reset %d lan" % (
        _dur(st["run_s"]), st["switches"], st["esp_resets"]))
    if not st.get("time_synced", True):
        print(_c(YEL, "  Gio he thong: CHUA dong bo NTP (Pi khong co RTC) - gio trong log chua chinh xac"))
    print("  Diem noi   : %s  |  %s  (%d client)" % (st["sock"], st["pty"], st["clients"]))
    if st.get("gpio_enabled") or st.get("uart_pins"):
        # Chan TX (GPIO8) phai o alt4 de Pi phat duoc qua cong UART4 (ban 5.20);
        # dang dung usb thi GPIO8 = input la dung (khong tranh chap RX0 voi CP2102).
        print("  Chan UART  : %s" % (st.get("uart_pins") or "khong doc duoc (can root)"))
    print("  %-6s %-10s %-6s %-8s %6s %6s %6s %6s %6s %8s" % (
        "Duong", "Trang thai", "Mo", "RX song", "Up", "Down", "TO", "CS", "Khung", "RX dong"))
    for name in ("usb", "gpio"):
        p = st["paths"][name]
        c = p["counters"]
        if name == "gpio" and not st["gpio_enabled"]:
            stt = "tat"
        elif not p["dev"]:
            stt = "khong co"
        elif st["active"] == name:
            stt = st["state"]
        elif p.get("settle_s", 0) > 0:
            stt = "on dinh %.0fs" % p["settle_s"]
        elif p["bad_for_s"] > 0:
            stt = "hong %.0fs" % p["bad_for_s"]
        else:
            stt = "du phong"
        print("  %-6s %-10s %-6s %-8s %6d %6d %6d %6d %6d %8d" % (
            name, stt, "co" if p["open"] else "-", "co" if p["rx_alive"] else "-",
            c.get("ups", 0), c.get("downs", 0), c.get("timeouts", 0), c.get("cs_err", 0),
            c.get("frame_err", 0), c.get("rx_lines", 0)))
    if st.get("rx0_busy"):
        print(_c(YEL, "  CANH BAO   : nhan duoc khung tu ESP qua gpio nhung khong co ACK trong khi USB"
                      " van cam -> TXD cua CP2102 dang lan RX0. Rut cap USB."))
    if st.get("dropped_tx"):
        print(_c(YEL, "  %d dong tu client bi bo vi luc do khong co ket noi" % st["dropped_tx"]))
    return 0


def cmd_log(cfg, args):
    if args.follow:
        os.execvp("tail", ["tail", "-n", str(args.n), "-F", cfg.log_file])
    ents = logutil.read_entries(cfg)
    if args.errors:
        ents = [e for e in ents if e[1] in ("WARNING", "ERROR") or e[2] in LOGIN_TAGS]
    for e in ents[-args.n:]:
        col = RED if e[1] == "ERROR" else YEL if e[1] == "WARNING" else ""
        print(_c(col, e[4]) if col else e[4])
    return 0


def seen_effective(text, now_wall, now_mono, cur_boot):
    """Mốc 'da xem' theo gio hien tai.

    File seen: "<wall> <mono> <boot_id>" (ban cu: chi "<wall>").
    Cung lan boot -> tinh lai bang dong ho don dieu: now_wall - (now_mono - mono). Nho vay
    neu luc dang nhap truoc gio chua dong bo (Pi khong RTC) roi NTP nhay, moc van dung.
    Khac lan boot -> dung <wall> nhu da ghi.
    """
    parts = text.split()
    if not parts:
        return None
    try:
        wall = float(parts[0])
        if len(parts) >= 3 and parts[2] == cur_boot:
            return now_wall - (now_mono - float(parts[1]))
        return wall
    except ValueError:
        return None


def _read_seen(cfg):
    try:
        with open(cfg.seen_file) as f:
            text = f.read()
    except OSError:
        return None
    return seen_effective(text, time.time(), time.monotonic(), timeutil.boot_id())


def _write_seen(cfg):
    os.makedirs(os.path.dirname(cfg.seen_file), exist_ok=True)
    tmp = cfg.seen_file + ".tmp"
    with open(tmp, "w") as f:
        f.write("%.3f %.3f %s\n" % (time.time(), time.monotonic(), timeutil.boot_id()))
    os.replace(tmp, cfg.seen_file)


def new_entries(entries, seen):
    """Cac dong can bao khi dang nhap (entries da hieu chinh gio theo TIME_SYNC)."""
    return [e for e in entries if (seen is None or e.t > seen)
            and (e.level in ("WARNING", "ERROR") or e.tag in LOGIN_TAGS)]


def cmd_login_summary(cfg, args):
    now = time.time()
    seen = _read_seen(cfg)
    since = seen if seen is not None else now - 86400
    ents = new_entries(logutil.read_entries(cfg), since)
    st, why = load_status(cfg)
    # Dong chao "Xe: CHAY XE | agv-link gpio PROTO" (chi doc file, khong goi them tien trinh python)
    print(phien_login_line(load_phien(cfg), st, why, sys.stdout.isatty()))
    if not args.peek:
        _write_seen(cfg)
    if not ents:
        print(one_line(st, why))
        return 0
    for ln in summary_lines(ents, seen is None, one_line(st, why), args.max, sys.stdout.isatty()):
        print(ln)
    return 0


def summary_lines(ents, first_time, status_line, n_show=1, color=False):
    """Khoi tom tat luc dang nhap: tieu de, n_show dong MOI NHAT, 1 dong mo dem so dong bi an
    (kem so su co trong do va thoi diem dong cu nhat bi an), dong trang thai. ents: da loc, cu -> moi, khong rong."""
    def c(col, s):
        return col + s + RST if color else s

    def is_err(e):
        return e[1] == "ERROR" or e[2] in ("LINK_DOWN", "ESP_RESET", "NOLINK")

    n_err = sum(1 for e in ents if is_err(e))
    n_sw = sum(1 for e in ents if e[2] == "SWITCH")
    since = "trong 24 h qua" if first_time else "tu lan dang nhap truoc"
    out = [c(CYA, "== agv-link: %d su co, %d lan chuyen duong %s ==" % (n_err, n_sw, since))]
    shown = ents[-max(1, n_show):]
    for e in shown:
        col = RED if e[1] == "ERROR" or e[2] == "LINK_DOWN" else YEL
        out.append("  " + c(col, "%s [%s] %s" % (
            time.strftime("%m-%d %H:%M:%S", time.localtime(e[0])), e[2], e[3])))
    hidden = ents[:len(ents) - len(shown)]
    if hidden:
        out.append(c(DIM, "  ... %d log cu hon (%d su co) tu %s, xem Agvlog" % (
            len(hidden), sum(1 for e in hidden if is_err(e)), time.strftime("%d:%m:%y %H:%M:%S", time.localtime(hidden[0][0])))))
    out.append("  " + status_line)
    return out


SET_MAP = {"chay": phien.CHAY_XE, "1": phien.CHAY_XE, "nghi": phien.NGHI, "0": phien.NGHI}


def cmd_phien(cfg, args):
    """Xem / doi co phien (Agvrun). Ghi file -> daemon doc lai trong ~1 s, khong can root."""
    st, why = load_status(cfg)
    if args.set:
        state = SET_MAP[args.set]
        ly_do = args.ly_do or ("nguoi dung bat dau chay xe" if state == phien.CHAY_XE
                               else "nguoi dung nghi - se tat nguon ESP")
        try:
            phien.write_file(cfg.phien_file, state, phien.TAY, ly_do)
        except OSError as e:
            print(_c(RED, "Khong ghi duoc %s: %s" % (cfg.phien_file, e)))
            return 1
    ph = load_phien(cfg)
    if args.json:
        print(json.dumps(ph, indent=2))
        return 0
    if args.line:
        print(phien_login_line(ph, st, why, sys.stdout.isatty()))
        return 0
    print(phien_login_line(ph, st, why, sys.stdout.isatty()))
    if ph["state"] == phien.CHAY_XE:
        print(_c(GRY, "  Mat ESP = LOI -> bao ro trong log + tu phuc hoi day du."))
    else:
        print(_c(GRY, "  Tat nguon ESP la binh thuong -> chi tham do nhe, khong reset ESP, log khong lap."))
    if ph["ly_do"]:
        print(_c(GRY, "  Ly do: %s" % ph["ly_do"]))
    return 0


def _status_block(cfg, args):
    """In dung khoi cua `Agvlink status`."""
    return cmd_status(cfg, SimpleNamespace(json=False, config=getattr(args, "config", None)))


def cmd_stop(cfg, args):
    """Dung DICH VU agv-link tren Pi (khac lenh `stop` go trong Agvterm: lenh do dung XE)."""
    sta = esp_sta_mode(cfg)
    if sta in ("RUN", "PAUSE"):
        print(_c(YEL, "CANH BAO: xe dang chay/tam dung - dung dich vu = xe dung do watchdog"
                      " 500 ms, mat ket noi"))
        print(_c(GRY, "  Che do ESP cuoi: %s. Bat lai bang: Agvlink restart" % sta))
        if not args.yes:
            try:
                tra_loi = input("  Dung dich vu agv-link? y/N ")
            except EOFError:
                tra_loi = ""
            if tra_loi.strip().lower() not in ("y", "yes"):
                print("  Huy - dich vu van chay.")
                return 1
    rc = service_action("stop")
    if rc != 0:
        print(_c(RED, "Khong dung duoc %s (ma thoat %s)" % (SERVICE, rc)))
        return 1
    print(_c(YEL, "Da dung dich vu %s. Bat lai: Agvlink restart" % SERVICE))
    return 0


def cmd_restart(cfg, args):
    """Khoi dong lai dich vu agv-link roi cho toi khi status.json bao PROTO."""
    rc = service_action("restart")
    if rc != 0:
        print(_c(RED, "Khong khoi dong lai duoc %s (ma thoat %s)" % (SERVICE, rc)))
        return 1
    han = time.monotonic() + max(0.0, args.timeout)
    while True:
        st, _why = load_status(cfg)
        if st and st.get("state") == "UP" and st.get("mode") == "PROTO":
            _status_block(cfg, args)
            return 0
        if time.monotonic() >= han:
            break
        time.sleep(PROTO_POLL_S)
    print(_c(YEL, "CHUA len PROTO sau %.0f s - xem Agvlog -n 40" % args.timeout))
    _status_block(cfg, args)
    return 1


def cmd_run(cfg, args):
    from .daemon import Daemon
    logutil.setup(cfg, to_stderr=args.verbose)
    Daemon(cfg).run()
    return 0


def build_parser():
    ap = make_parser(
        "Agvlink", "Lenh goc ket noi UART Pi <-> ESP32 (dich vu agv-link)",
        dung=["Agvlink <lenh con> [tham so...]", "Agvlink --help"],
        vi_du=[("Agvlink status", "trang thai duong dang dung, PROTO hay RAW, so loi"),
               ("Agvterm", "go lenh tay toi ESP32: chuong trinh rieng, xem Agvterm --help"),
               ("Agvlink restart", "khoi dong lai dich vu roi cho len PROTO"),
               ("Agvlink log -n 20", "20 dong log cuoi")],
        luu_y=["Chi dich vu agv-link duoc mo cong serial; chuong trinh khac dung esp.sock."],
        xem_them=["Agvlink <lenh con> --help", "pi_link/README.md"],
    )
    ap.add_argument("-c", "--config", help="File config.ini khac mac dinh")
    sub = add_subparsers(ap, dest="cmd")

    p = add_parser(sub, "run", "Agvlink run", "Chay dich vu (systemd goi lenh nay)",
                   dung=["Agvlink run [-v]"],
                   luu_y=["Dich vu agv-link da chay san; chi go tay khi chan doan."],
                   xem_them=["pi_link/README.md"])
    p.add_argument("-v", "--verbose", action="store_true", help="In log ra man hinh")

    p = add_parser(sub, "restart", "Agvlink restart",
                   "Khoi dong lai dich vu agv-link roi cho len PROTO",
                   dung=["Agvlink restart [-t N]"],
                   vi_du=[("Agvlink restart", "restart roi cho toi 20 s, in trang thai nhu Agvlink status"),
                          ("Agvlink restart -t 40", "cho lau hon khi ESP khoi dong cham")],
                   luu_y=["CO TAC DONG: goi `sudo systemctl restart agv-link` (cong serial dong roi mo lai).",
                          "Ban va E-13: restart KHONG reset ESP neu ESP con tra loi.",
                          "Qua thoi gian cho ma chua len PROTO -> in trang thai, ma thoat khac 0."],
                   xem_them=["Agvlink stop --help", "Agvlink status --help", "pi_link/README.md"])
    p.add_argument("-t", "--timeout", type=float, default=PROTO_WAIT_S, metavar="N",
                   help="So giay cho len PROTO (mac dinh: %d)" % PROTO_WAIT_S)

    p = add_parser(sub, "stop", "Agvlink stop", "Dung dich vu agv-link tren Pi",
                   dung=["Agvlink stop [-y]"],
                   vi_du=[("Agvlink stop", "hoi y/N neu ESP dang RUN / PAUSE roi moi dung"),
                          ("Agvlink stop -y", "dung ngay, khong hoi")],
                   luu_y=["Day la dung DICH VU tren Pi, KHAC lenh `stop` go trong Agvterm (lenh do dung XE).",
                          "Dung dich vu khi xe dang chay = xe dung do watchdog 500 ms, mat ket noi.",
                          "Muon bat lai thi dung: Agvlink restart"],
                   xem_them=["Agvlink restart --help", "pi_link/README.md"])
    p.add_argument("-y", "--yes", action="store_true", help="Khong hoi xac nhan")

    p = add_parser(sub, "status", "Agvlink status", "Trang thai ket noi ESP32 hien tai",
                   dung=["Agvlink status [--json]"],
                   vi_du=[("Agvlink status --json", "dang JSON cho script")],
                   xem_them=["Agvlink log --help"])
    p.add_argument("--json", action="store_true", help="In dang JSON")

    p = add_parser(sub, "log", "Agvlink log", "Xem log ket noi ESP32",
                   dung=["Agvlink log [-n N] [-f] [-e]"],
                   vi_du=[("Agvlink log -n 200", "200 dong cuoi"),
                          ("Agvlink log -e", "chi dong loi / chuyen duong")],
                   xem_them=["Agvlog --help (viet tat cua Agvlink log)"])
    p.add_argument("-n", type=int, default=40, help="So dong cuoi can in (mac dinh: 40)")
    p.add_argument("-f", "--follow", action="store_true", help="Theo doi lien tuc")
    p.add_argument("-e", "--errors", action="store_true", help="Chi loi / chuyen duong")

    p = add_parser(sub, "login-summary", "Agvlink login-summary",
                   "Tom tat loi tu lan dang nhap truoc (dung cho ~/.bashrc.d)",
                   dung=["Agvlink login-summary [--max N] [--peek]"],
                   xem_them=["pi_link/README.md"])
    p.add_argument("--max", type=int, default=1, help="So dong moi nhat duoc in (mac dinh: 1)")
    p.add_argument("--peek", action="store_true", help="Khong cap nhat moc da xem")

    p = add_parser(sub, "phien", "Agvlink phien", "Xem / doi co phien chay xe",
                   dung=["Agvlink phien [--set 1|0|chay|nghi] [--ly-do GHI_CHU]"],
                   vi_du=[("Agvlink phien", "chi xem trang thai phien"),
                          ("Agvlink phien --set chay", "bat dau phien CHAY XE")],
                   luu_y=["--set co ghi file phien.json; khong --set thi chi doc."],
                   xem_them=["Agvrun --help (viet tat cua Agvlink phien)"])
    p.add_argument("--set", choices=sorted(SET_MAP), help="chay|1 = CHAY XE, nghi|0 = NGHI")
    p.add_argument("--ly-do", dest="ly_do", help="Ghi chu vao phien.json")
    p.add_argument("--line", action="store_true", help="In 1 dong chao (dung cho ~/.bashrc.d)")
    p.add_argument("--json", action="store_true", help="In dang JSON")
    return ap


def parse_args(argv=None):
    """Khong co lenh con -> coi nhu `status` (phai parse LAI de co cac mac dinh cua `status`,
    vd args.json; truoc 2026-11-15 goi thang cmd_status -> AttributeError 'json')."""
    ap = build_parser()
    argv = list(sys.argv[1:] if argv is None else argv)
    args = ap.parse_args(argv)
    if args.cmd is None:
        args = ap.parse_args(argv + ["status"])
    return args


DA_THAY_TERM = "Đã thay bằng Agvterm — gõ Agvterm --help"


def goi_term_cu(argv):
    """True neu lenh con la `term` (bo o 1.9.0): chi in 1 dong, khong doc config, khong noi gi."""
    i = 0
    while i < len(argv) and argv[i].startswith("-"):
        i += 2 if argv[i] in ("-c", "--config") else 1
    return argv[i:i + 1] == ["term"]


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if goi_term_cu(argv):
        print(DA_THAY_TERM)
        return 2
    args = parse_args(argv)
    cfg = Config(args.config)
    fn = {"run": cmd_run, "restart": cmd_restart, "stop": cmd_stop,
          "status": cmd_status, "log": cmd_log,
          "login-summary": cmd_login_summary, "phien": cmd_phien}[args.cmd]
    return fn(cfg, args)
