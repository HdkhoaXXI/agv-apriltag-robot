"""Agvterm - cong cu DUY NHAT de go lenh tay toi ESP32 qua esp.sock (do an ban 2.0.0, chi phia Pi).

Thay `Agvlink term` va `Agvrec` (analysis/agv_rec.py). Ghi $CSV + nhat ky phien vao data/<ngay>/term/
(agvlink/termrec.py), to mau, cot gio, an $ODO/$STA/$PWR (`:raw on` de xem tho), `turn <do>` / `raw ...`
(tu them seq + checksum), `:help` theo nhom, `:info`, lich su lenh; tu choi lenh la truoc khi gui.

Chi noi ~/agv_link/esp.sock (KHONG mo cong serial). Chi gui khi nguoi dung go; khong tu gui lai, khong tu
gui lenh nao.
"""
import codecs
import math
import os
import random
import select
import shutil
import socket
import sys
import termios
import signal
import time
import tty as ttymod
from contextlib import redirect_stderr
from io import StringIO

_PI_LINK = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
if _PI_LINK not in sys.path:
    sys.path.append(_PI_LINK)

from agvlink import flashlock, lineedit, protocol, termrec      # noqa: E402
from agvlink.help_fmt import NHAN_LENH_CON, make_parser         # noqa: E402

SEQ_MOD = 60000             # 0..59999; 60000..65535 la cua agv-link
TURN_MAX_MRAD = 3142        # khop TURN_MAX_MRAD cua firmware (+-180 do)
INFO_QUIET_S = 0.7          # :info - im lang chung nay sau dong $LOG cuoi thi in
INFO_MAX_S = 3.0            # :info - cho toi da
LENH_CHO_S = 3.0            # `Agvterm lenh` - cho ESP tra loi 'help'
NHAT_KY_LOAI = ("$ACK", "$NAK", "$EVT", "$LOG")     # dong tu ESP duoc chep vao term_*.log
PROMPT = "> "

# Tu dau cua lenh go tay ma firmware new_release (t08_path.cpp `onRaw`) hieu. test_agvterm doi chieu voi ma
# firmware: them lenh o firmware ma quen them o day -> test FAIL.
LENH_FW = frozenset("stop pause go goto path pose fake fix v dwell tof bt mbt pl vmax acc dec wb gkcw vbat nf "
                    "info help pwr i2c vtest planbench".split())
# Tu dau cua lenh go tay chi co o ENV THU (t03/t05/t06/t07/t09 + scan.cpp) va o env quet. Cung gui NGUYEN VAN nhu
# LENH_FW - truoc ban 1.10.0 phai go `raw <lenh>` moi gui duoc. Env khong co lenh do thi firmware tu bao khong hieu.
# test_agvterm doi chieu voi ma firmware: them lenh o env thu ma quen them o day -> test FAIL.
LENH_THU = frozenset("zero enc cal cpr lech report done ms n y pwm db pid spd step sweep calib fwd jog real realdeg "
                     "gb gk gw sq stat lap pin scan".split())
# Ten khung giao thuc (protocol.cpp CMDS): `raw <TEN,...>` cua cac ten nay duoc them seq + CS.
KHUNG = frozenset("PING STOP CLR MAPCLR OBS PATHCLR WP PLAN GO PAUSE SPD VEL WHL PWM PID POSE GOTO TURN CAL TLM "
                  "GET BEEP PIOFF SCAN EXIT".split())

MAU = {"$ACK": "32", "$NAK": "31", "$EVT": "33"}     # xanh / do / vang; loai khac de nguyen


# ------------------------------------------------------------------ khung
PHIEN_BAN = "2.1.0"          # ban cua do an phia Pi (pi_map: PHIEN_BAN_WEB); firmware: FW_VERSION


def deg_to_mrad(deg):
    """Do -> mrad (lam tron). ValueError neu khong huu han hoac ngoai +-TURN_MAX_MRAD."""
    if not math.isfinite(deg):
        raise ValueError("goc khong hop le")
    mrad = int(round(math.radians(deg) * 1000.0))
    if abs(mrad) > TURN_MAX_MRAD:
        raise ValueError("goc ngoai -180..180 do")
    return mrad


class Seq:
    """seq tang dan 0..59999. Bat dau NGAU NHIEN: ESP bo qua lenh trung (seq, lenh) trong 8 lenh gan nhat,
    nen dem lai tu 0 sau moi lan mo thi lenh co the chi duoc ACK ma khong chay."""

    def __init__(self, start=None):
        self.v = random.randrange(SEQ_MOD) if start is None else start % SEQ_MOD

    def next(self):
        s = self.v
        self.v = (s + 1) % SEQ_MOD
        return s


def frame(name, seq, *args):
    """'$NAME,seq,args*CS\\n' (bytes). ValueError neu ky tu khong duoc phep hoac khung qua dai."""
    for tok in (name,) + args:
        if not tok.isascii() or not tok.isprintable() or any(c in tok for c in "$*,"):
            raise ValueError("ky tu khong duoc phep trong truong %r" % tok)
    out = protocol.build(name, seq, *args)
    if len(out) - 1 > protocol.MAX_FRAME:
        raise ValueError("khung dai qua %d byte" % protocol.MAX_FRAME)
    return out


def turn_frame(arg, seq):
    """`turn <do>` -> khung $TURN. seq = doi tuong Seq (chi tang khi khung hop le)."""
    try:
        deg = float(arg.replace(",", "."))
    except ValueError:
        raise ValueError("turn <do>: %r khong phai so" % arg) from None
    mrad = deg_to_mrad(deg)
    return frame("TURN", seq.next(), str(mrad))


def raw_frame(arg, seq):
    """`raw LENH,tham,so` (ten khung giao thuc) -> khung co seq + CS, nguoi dung KHONG go seq.
    Moi thu khac (`raw $...*CS`, `raw sq 100`) -> gui NGUYEN VAN 1 dong, khong kiem bang lenh."""
    parts = [p.strip() for p in arg.split(",")]
    name = parts[0].upper()
    if not arg or arg.startswith("$") or name not in KHUNG:
        if not arg:
            raise ValueError("raw <LENH[,tham,so]> hoac raw <dong gui nguyen van>")
        return arg.encode("ascii") + b"\n"
    if any(p == "" for p in parts[1:]):
        raise ValueError("raw %s: co truong rong" % name)
    frame(name, 0, *parts[1:])                   # kiem truoc, khong ton seq
    return frame(name, seq.next(), *parts[1:])


def tu_choi(tu):
    return "lenh khong hop le: %s (xem lai bang ':help')" % tu


def translate(line, seq):
    """Dong nguoi dung go -> (bytes_gui hoac None, thong_bao_loi hoac None). Khong xu ly lenh ':'.
    Tu dau phai co trong LENH_FW / LENH_THU (hoac `turn` / `raw`), neu khong thi KHONG gui."""
    line = line.strip()
    if not line:
        return None, None
    word, _, rest = line.replace("\t", " ").partition(" ")
    rest = rest.strip()
    if word not in LENH_FW and word not in LENH_THU and word not in ("turn", "raw"):
        return None, tu_choi(word)
    if not line.isascii() or not line.isprintable():
        return None, "KHONG gui: chi nhan ASCII in duoc (go khong dau)"
    try:
        if word == "turn":
            if not rest:
                return None, "KHONG gui: turn <do>  (-180..180, + = nguoc chieu kim dong ho)"
            return turn_frame(rest, seq), None
        if word == "raw":
            return raw_frame(rest, seq), None
    except ValueError as e:
        return None, "KHONG gui: %s" % e
    return line.encode("ascii") + b"\n", None    # nguyen van


# ------------------------------------------------------------------ hien thi
def colorize(line, color=True):
    code = MAU.get(line[:4]) if line[4:5] in (",", "*", "") else None
    return "\033[%sm%s\033[0m" % (code, line) if color and code else line


def stamp(line, hhmmss, color=True):
    return "%s  %s" % (hhmmss, colorize(line, color))


def log_text(line):
    """Phan chu cua '$LOG,<ms>,<chu>*CS' (None neu khong phai $LOG dung checksum)."""
    ok, body = termrec.checksum_ok(line)
    if not ok or not body.startswith("LOG,"):
        return None
    p = body.split(",", 2)
    return p[2] if len(p) == 3 else None


# Nhom cua :help va :info. Thu tu = thu tu in.
NHOM = ("Chay", "Dinh vi", "An toan", "Cau hinh", "Chan doan", "Khac")

# Dau dong chu cua `info` (t08_path.cpp) -> nhom. Xet theo thu tu: 'ToF bu' truoc 'ToF '.
INFO_DAU = (
    ("t08 [", "Chay"), ("PAUSE vi:", "Chay"),
    ("pose ", "Dinh vi"), ("gyro ", "Dinh vi"), ("bien ", "Dinh vi"), ("cong POSE", "Dinh vi"),
    ("nf:", "Dinh vi"), ("nf diem", "Dinh vi"),
    ("ToF bu", "Cau hinh"), ("ToF ", "An toan"), ("can ", "An toan"),
    ("V_XE_MAX", "Cau hinh"), ("acc ", "Cau hinh"), ("tam xe", "Cau hinh"),
    ("goc ngoc", "Chan doan"), ("log:", "Chan doan"), ("pwr", "Chan doan"), ("i2c", "Chan doan"),
)


def info_group(text):
    for dau, nhom in INFO_DAU:
        if text.startswith(dau):
            return nhom
    return "Khac"


def group_info(texts):
    """[chu $LOG] -> [(nhom, [chu...])] theo thu tu NHOM, bo nhom rong; chu giu NGUYEN, giu thu tu goc."""
    d = {n: [] for n in NHOM}
    for t in texts:
        d[info_group(t)].append(t)
    return [(n, d[n]) for n in NHOM if d[n]]


class InfoCollector:
    """Gom cac dong $LOG tra ve sau lenh `info`. Dong khac ($ACK / $NAK / $EVT...) khong bi giu lai."""

    def __init__(self, now):
        self.t0 = now
        self.last = None
        self.texts = []

    def feed(self, line, now):
        """True = da giu dong nay (chua in)."""
        t = log_text(line)
        if t is None:
            return False
        self.texts.append(t)
        self.last = now
        return True

    def done(self, now):
        if now - self.t0 >= INFO_MAX_S:
            return True
        return self.last is not None and now - self.last >= INFO_QUIET_S

    def render(self):
        if not self.texts:
            return ["[term] khong nhan dong info nao (firmware co lenh `info`? `agvlink status` co UP?)"]
        out = []
        for nhom, ds in group_info(self.texts):
            out.append("== %s ==" % nhom)
            out.extend("  " + t for t in ds)
        return out


HELP_NHOM = (
    ("Chay", (("goto <x_mm> <y_mm>", "lap duong toi tam o (chua chay)"), ("go", "chay / chay tiep"),
              ("pause", "tam dung, giu duong"), ("stop", "dung han (KHONG phai dung khan cap)"),
              ("turn <do>", "quay tai cho -180..180, + = nguoc kim dong ho (Agvterm tao $TURN)"),
              ("path", "in duong"), ("v <mm/s> | dwell <ms>", "toc do bam duong / dung o node re"))),
    ("Dinh vi", (("pose [x y do]", "xem / DAT pose tay"), ("fake <x> <y> <do>", "gia lap 1 khung POSE"),
                 ("fix on|off", "ap dung POSE cua Pi"), ("nf [t|n|add|del|pts]", "bo dem diem ky vong"))),
    ("An toan", (("tof on|off|info", "duong dung xe theo ToF"), ("tof buzz [s|off]", "thu coi ToF luc dung"),
                 ("bt <none|low|crit>", "ep muc pin 1S"),
                 ("mbt [none|low|crit]", "xem / ep muc pin 3S"), ("pl [test|none]", "mat Pi"))),
    ("Cau hinh", (("vmax [<mm/s>|def]", "toc do toi da"), ("acc / dec [<mm/s2>|def]", "doc tang / giam toc"),
                  ("wb [<mm>|def]", "tam xe"), ("gkcw [<k>|def]", "he so gyro chieu kim dong ho"),
                  ("tof bu [<mm>|def]", "bu ToF"), ("vbat [cal|show|clr|thr]", "do / hieu chuan pin 1S"))),
    ("Chan doan", (("info | help", "so lieu / tro giup cua firmware"), ("pwr", "pin 3S (INA219)"),
                   ("i2c", "bo dem loi I2C"),
                   ("planbench", "do thoi gian lap duong xau nhat (khong chay xe)"),
                   ("vtest air|floor|acc|brake|stop|abort", "bai thu van toc"))),
    ("Env thu (chi env do moi hieu)", (("zero | enc | cal | cpr | lech | report | ms | n | y | done | pwm",
                                        "t03 encoder (kê bánh)"),
                                       ("db | pid | spd | step | sweep", "t05 vong toc do"),
                                       ("calib | fwd | jog | real | realdeg", "t06 move"),
                                       ("gb | gk | gw | sq | stat", "t07 odometry"),
                                       ("lap | pin", "t09 power"), ("scan [start|pause|go|stop]", "env quet new_scan"))),
    ("Cuc bo", ((":q", "thoat (Ctrl+C cung thoat; KHONG dung xe)"), (":note <text>", "ghi chu vao file CSV sau"),
                (":pin <V>", "ap pin ghi vao file CSV sau"), (":odo on|off", "hien $ODO/$STA (mac dinh off)"),
                (":pwr on|off", "hien $PWR 1 Hz (mac dinh off)"),
                (":pose on|off|tom", "dong cua lenh POSE (mac dinh tom)"), (":show", "bat / tat in dong $CSV"),
                (":raw on|off", "xem THO: moi khung nguyen van, ke ca $ODO/$STA/$PWR/$CSV, khong mau"),
                (":info", "gui `info`, xep cac dong tra ve theo nhom"), (":help", "bang nay"),
                ("raw <LENH,tham,so>", "gui khung giao thuc, tu them seq + CS"),
                ("raw <dong bat ky>", "gui nguyen van (lenh ngoai bang, $...*CS)"),
                ("<- -> Home End", "di chuyen; Backspace, Del, Ctrl+U xoa dong; mui ten len/xuong = lich su"))),
)


def help_lines():
    w = max(len(c) for _, ds in HELP_NHOM for c, _ in ds)
    out = []
    for nhom, ds in HELP_NHOM:
        out.append("== %s ==" % nhom)
        out.extend("  %-*s  %s" % (w, c, m) for c, m in ds)
    return out


# ------------------------------------------------------------------ phien lam viec
class Term:
    """Trang thai 1 phien. Khong tu mo socket: `send(bytes)` va `out(str)` truyen vao (test dung gia lap)."""

    def __init__(self, send, out, rec, seq=None, color=True, clock=None, nhat_ky=None):
        self.send = send
        self.out = out
        self.rec = rec
        self.seq = seq or Seq()
        self.color = color
        self.clock = clock or (lambda: time.strftime("%H:%M:%S"))
        self.filt = termrec.DisplayFilter()
        self.filt.set_on(False)                  # mac dinh an $ODO/$STA
        self.filt.set_pose("tom")
        self.show_csv = False
        self.show_pwr = False                    # $PWR 1 Hz: mac dinh an
        self.info = None
        self.raw = False                         # :raw on = xem tho
        self.an_room = False                     # --an-room: khong in $EVT ROOM (file .log van ghi)
        self.nhat_ky = nhat_ky                   # termrec.PhienGhi (None = khong ghi .log)

    def _nk(self, text):
        if self.nhat_ky:
            self.nhat_ky.log(text)

    def _bao(self, text):
        """Thong bao cua Agvterm ve lenh vua go: ra man hinh VA vao .log."""
        self.out(text)
        self._nk(text)

    def _show(self, lines):
        for ln in lines:
            self.out(stamp(ln, self.clock(), self.color))

    def on_line(self, line, now):
        """1 dong tu ESP. File CSV ghi TRUOC khi loc man hinh (termrec.handle_line)."""
        if not line:
            return
        if termrec.line_kind(line, NHAT_KY_LOAI):
            self._nk(line)
        if self.an_room and ",ROOM," in line and line.startswith("$EVT,"):
            return
        if self.raw:                             # khong loc, khong mau, khong cot gio; $CSV van ghi file
            ok, body = termrec.checksum_ok(line)
            if ok:
                self.rec.feed(body)
            self.out(line)
            return
        shown = termrec.handle_line(line, self.rec, self.filt, self.show_csv, now)
        for ln in shown:
            if not self.show_pwr and termrec.line_kind(ln, ("$PWR",)):
                continue
            if not (self.info and self.info.feed(ln, now)):
                self._show([ln])

    def tick(self, now):
        if self.raw:
            return
        self._show(self.filt.tick(now))
        if self.info and self.info.done(now):
            col, self.info = self.info, None
            for ln in col.render():
                self.out(ln)

    def on_input(self, line, now):
        """1 dong nguoi dung go. -> False neu phai thoat."""
        line = line.strip()
        if line:
            self._nk("> " + line)
        if line.startswith(":"):
            return self._local(line, now)
        data, err = translate(line, self.seq)
        if err:
            self._bao(err if err.startswith("lenh khong hop le") else "[term] " + err)
        elif data:
            self.send(data)
            gui = "[gui] %s" % data.decode("ascii").strip()
            self._nk(gui)
            if data.startswith(b"$") and "$" not in line:
                self.out("%s  %s" % (self.clock(), gui))
        return True

    def _local(self, line, now):
        w = line[1:].split(None, 1)
        k = w[0] if w else ""
        a = w[1].strip() if len(w) > 1 else ""
        if k == "q":
            return False
        if k == "help":
            for ln in help_lines():
                self.out(ln)
        elif k == "info":
            self.info = None if self.raw else InfoCollector(now)
            self.send(b"info\n")
            self._nk("[gui] info")
        elif k == "note":
            self.rec.note = a
            self.out("[term] ghi chu = %r (file CSV mo sau)" % a)
        elif k == "pin":
            try:
                self.rec.pin = float(a)
                self.out("[term] pin = %s V (file CSV mo sau)" % self.rec.pin)
            except ValueError:
                self.out("[term] :pin <V> - khong doc duoc %r" % a)
        elif k == "odo" and a in ("on", "off"):
            self.filt.set_on(a == "on")
            self.out("[term] hien $ODO/$STA = %s" % ("on (toi da 1 dong/s)" if a == "on" else "off"))
        elif k == "pwr" and a in ("on", "off"):
            self.show_pwr = a == "on"
            self.out("[term] hien $PWR = %s" % a)
        elif k == "pose" and a in ("on", "off", "tom"):
            self.filt.set_pose(a)
            self.out("[term] dong POSE = %s" % a)
        elif k == "raw" and a in ("on", "off"):
            self.raw = a == "on"
            self.info = None
            self.filt.set_on(self.filt.on)       # bo dong dinh ky / bo dem POSE dang cho
            self.filt.set_pose(self.filt.pose)
            self._bao("[term] xem tho = %s" % a)
        elif k == "show":
            self.show_csv = not self.show_csv
            self.out("[term] in dong $CSV = %s" % self.show_csv)
        elif k in ("odo", "pwr", "pose", "raw"):
            self._bao("[term] :%s thieu / sai tham so - xem :help (KHONG gui gi)" % k)
        else:
            self._bao(tu_choi(":" + k))
        return True


# ------------------------------------------------------------------ chay that
def build_parser():
    ap = make_parser(
        "Agvterm", "(ban %s) Go lenh ESP32 qua esp.sock, ghi $CSV + nhat ky vao data/<ngay>/term/" % PHIEN_BAN,
        dung=["Agvterm [--pin V] [--note GHI_CHU] [--no-color]", "Agvterm lenh", "Agvterm --help"],
        vi_du=[("Agvterm --note \"do lan 1\"", "ghi chu vao dau file CSV"),
               ("Agvterm lenh", "xem lenh go duoc (chi gui 'help')"),
               ("(trong Agvterm) turn 90", "gui $TURN,seq,1571*CS"),
               ("(trong Agvterm) raw GET,STA", "gui $GET,seq,STA*CS"),
               ("(trong Agvterm) :raw on", "xem moi khung nguyen van"),
               ("(trong Agvterm) :info", "in `info` cua firmware theo nhom")],
        luu_y=["Chi noi esp.sock, khong mo cong serial. Lenh go o day KHONG bi nut khoa web chan.",
               "Ctrl+C / :q chi thoat chuong trinh, KHONG dung xe. Dung khan cap = cong tac pin.",
               "Tu dau khong co trong bang :help thi KHONG gui; gui nguyen van thi dung `raw ...`.",
               "Lenh env thu (zero, enc, cal, sweep, lap, jog, sq...) go thang duoc: nhom \"Env thu\"",
               "  cua :help. Lenh ngoai bang van phai di qua `raw <lenh>`.",
               "Sua dong: <- -> Home End, Backspace, Del, Ctrl+U; mui ten len / xuong = lich su.",
               "LOG NGUOI DUNG (Agvterm ghi): data/<ngay>/term/term_<HHMMSS>.log = lenh go + ACK/NAK/",
               "  EVT/LOG co gio; term_<HHMMSS>.csv = $CSV (khoi thu 2, 3... them _2, _3).",
               "LOG NEN (dich vu ghi, Agvterm KHONG ghi vao): agv-link ~/agv_logs/link.log (Agvlog);",
               "  telemetry ~/agv_logs/telemetry.log; agv-loc / agv-map / agv-tag: journalctl -u <ten>."],
        xem_them=["Agvlog --help", "pi_link/README.md", "docs/releases/v2.1.0.md"])
    g = ap.add_argument_group(NHAN_LENH_CON)
    g.add_argument("lenh_con", nargs="?", metavar="lenh",
                   help="in lenh cuc bo + gui 'help' toi firmware (chi doc) roi thoat")
    ap.add_argument("--sock", default="~/agv_link/esp.sock", help="socket agv-link (mac dinh: ~/agv_link/esp.sock)")
    ap.add_argument("--data", default="~/codes_AGV/data", help="thu muc goc du lieu (mac dinh: ~/codes_AGV/data)")
    ap.add_argument("--pin", type=float, help="dien ap pin 3S doc tren dong ho [V], ghi vao dau file CSV")
    ap.add_argument("--note", default="", help="ghi chu ghi vao dau file CSV")
    ap.add_argument("--no-color", action="store_true", help="khong to mau")
    ap.add_argument("--an-room", action="store_true", help="khong in $EVT ROOM ra man hinh (nhat ky .log van ghi)")
    return ap


def noi(path):
    """-> socket da noi esp.sock, None neu khong noi duoc. Dang nap firmware thi CHO truoc, khong mo socket."""
    flashlock.cho_het_nap(logf=lambda m: print("[term] %s" % m, file=sys.stderr))
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        sock.connect(os.path.expanduser(path))
    except OSError as e:
        sock.close()
        print("[term] khong noi duoc %s: %s (agv-link co chay? `Agvlink status`)" % (path, e), file=sys.stderr)
        return None
    return sock


def lenh_cuc_bo():
    """Cac dong cua nhom 'Cuc bo' trong bang :help (nguon duy nhat HELP_NHOM)."""
    ds = dict(HELP_NHOM)["Cuc bo"]
    w = max(len(c) for c, _ in ds)
    return ["  %-*s  %s" % (w, c, m) for c, m in ds]


def hoi_help(sock, cho_s=LENH_CHO_S):
    """Gui DUNG chu 'help' (firmware chi doc, khong chuyen dong) -> danh sach chu cua cac dong $LOG tra ve."""
    sock.sendall(b"help\n")
    han = time.monotonic() + cho_s
    buf, out = b"", []
    while True:
        con = han - time.monotonic()
        if con <= 0 or not select.select([sock], [], [], con)[0]:
            return out
        d = sock.recv(4096)
        if not d:
            return out
        buf += d
        while b"\n" in buf:
            raw, buf = buf.split(b"\n", 1)
            t = log_text(raw.decode("ascii", "replace").strip())
            if t is not None:                    # bo $ODO / $STA / $ACK cua phien khac
                out.append(t)


def cmd_lenh(path):
    print("-- (1) Lenh cuc bo cua Agvterm (go trong Agvterm) --")
    for ln in lenh_cuc_bo():
        print(ln)
    print("\n-- (2) Lenh cua firmware dang chay tren ESP32 ('help' qua esp.sock) --", flush=True)
    sock = noi(path)
    if sock is None:
        return 1
    try:
        dong = hoi_help(sock)
    except OSError as e:
        print("  loi socket: %s" % e)
        return 1
    finally:
        sock.close()
    for t in dong:
        print("  " + t)
    if not dong:
        print("  khong co dong $LOG nao trong %g s (firmware nay co the khong co lenh help)" % LENH_CHO_S)
        return 1
    return 0


def run(sock, term, pend, in_fd, out, is_tty, prompt=PROMPT):
    """Vong lap 1 LUONG (log va phim khong bao gio ghi chen nhau). `pend` = list ma term.out ghi vao.
    -> khi :q / Ctrl+D / socket dong. Che do tty: nguoi goi da dat cbreak."""
    ed = lineedit.LineEditor(prompt)
    pipe = termrec.StdinLines(False)
    dec = codecs.getincrementaldecoder("utf-8")("replace")
    inputs = [sock, in_fd]
    buf = b""

    def put(text):
        out.write(text)
        out.flush()

    def flush(err=""):
        text = "".join(x + "\n" for x in pend) + err
        pend.clear()
        if text:
            ed.width = shutil.get_terminal_size().columns or 80   # pty co the bao 0
            put(ed.above(text) if is_tty else text)

    if is_tty:
        put(ed.render())
    while True:
        r, _, _ = select.select(inputs, [], [], 0.2)
        err = StringIO()                         # dong "[rec] ..." cua Recorder (stderr) in cung dot
        with redirect_stderr(err):
            if sock in r:
                try:
                    d = sock.recv(4096)
                except OSError:
                    d = b""
                if not d:
                    pend.append("[term] esp.sock dong (agv-link dung?)")
                    flush(err.getvalue())
                    return
                buf += d
                while b"\n" in buf:
                    raw, buf = buf.split(b"\n", 1)
                    term.on_line(raw.decode("ascii", "replace").strip(), time.monotonic())
            term.tick(time.monotonic())
        flush(err.getvalue())
        if in_fd not in r:
            continue
        data = os.read(in_fd, 4096)
        if is_tty:
            events = ed.feed(dec.decode(data))
            if not data:
                events.append((lineedit.EOF, None))
        else:                                    # ong / file: het du lieu thi VAN NGHE tiep
            lines, eof = pipe.feed(data)
            events = [(lineedit.ENTER, x) for x in lines]
            if eof:
                inputs.remove(in_fd)
        for kind, line in events:
            if kind == lineedit.EOF:
                return
            if is_tty:
                put("\r\033[K" + prompt + line + "\n")      # giu lenh vua go trong cuon man hinh
            try:
                tiep = term.on_input(line, time.monotonic())
            except OSError as e:
                pend.append("[term] KHONG gui duoc: %s" % e)
                flush()
                return
            flush()
            if not tiep:
                return
        if is_tty:
            ed.width = shutil.get_terminal_size().columns or 80   # pty co the bao 0
            put(ed.render())


def main(argv=None):
    ap = build_parser()
    args = ap.parse_args(argv)
    if args.lenh_con is not None:
        if args.lenh_con != "lenh":
            ap.error("lenh con khong hop le: %s (ghi chu thi dung --note)" % args.lenh_con)
        return cmd_lenh(args.sock)
    is_tty = sys.stdin.isatty() and sys.stdout.isatty()
    color = sys.stdout.isatty() and not args.no_color and "NO_COLOR" not in os.environ
    sock = noi(args.sock)
    if sock is None:
        return 1
    try:
        phien = termrec.PhienGhi(args.data)
    except OSError as e:
        print("[term] khong tao duoc file nhat ky trong %s: %s" % (args.data, e), file=sys.stderr)
        sock.close()
        return 1
    if args.note:
        phien.log("# ghi_chu=%s" % args.note)
    pend = []                                    # dong cho in cua 1 dot
    rec = termrec.Recorder(phien, args.pin, args.note)
    term = Term(sock.sendall, pend.append, rec, color=color, nhat_ky=phien)
    term.an_room = args.an_room
    print("[term] Agvterm %s: noi %s - :help xem lenh, :q thoat (khong dung xe). Nhat ky -> %s"
          % (PHIEN_BAN, args.sock, phien.log_path),
          file=sys.stderr)
    fd = sys.stdin.fileno()
    cu = termios.tcgetattr(fd) if is_tty else None

    def ngat(signum, frame_):                    # dong cua so / kill: van tra lai che do terminal
        raise KeyboardInterrupt

    try:
        if is_tty:
            signal.signal(signal.SIGTERM, ngat)
            signal.signal(signal.SIGHUP, ngat)
            ttymod.setcbreak(fd)                 # giu ISIG: Ctrl+C van thoat
        run(sock, term, pend, fd, sys.stdout, is_tty)
    except KeyboardInterrupt:
        pass
    finally:
        if cu is not None:
            try:
                termios.tcsetattr(fd, termios.TCSADRAIN, cu)
                sys.stdout.write("\n")
            except (OSError, termios.error):
                pass
        rec.close("CLIENT_THOAT")
        phien.close()
        sock.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
