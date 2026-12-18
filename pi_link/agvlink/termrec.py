"""Phan thu vien cua Agvterm: giai ma $CSV, ghi file cua 1 phien, loc hien thi (truoc 1.9.0 nam o
analysis/agv_rec.py). KHONG mo socket / cong serial, khong co lenh chay.

File cua 1 phien (log NGUOI DUNG): <data>/<YYYY-MM-DD>/term/
    term_<HHMMSS>.log     lenh da go + $ACK $NAK $EVT $LOG tra ve, co gio
    term_<HHMMSS>.csv     khoi $CSV dau tien; khoi thu 2, 3... -> term_<HHMMSS>_2.csv, _3.csv
Moi file .csv giu dinh dang cu: cac dong '# khoa=gia tri', 1 dong ten cot, du lieu (plot_*.py doc duoc).
Log NEN cua cac dich vu (~/agv_logs/, journal) KHONG bi module nay ghi vao.
"""
import datetime as dt
import os
import sys
import time

COLUMNS = {
    "SWEEP": ["banh", "pwm_pct", "rpm"],
    "STEP": ["t_ms", "banh", "rpm_dat", "rpm_do", "pwm_pct"],
    "ODOM": ["t_ms", "x_mm", "y_mm", "th_deg", "th_enc_deg", "th_gyro_deg", "doan", "cntL", "cntR", "pwmL_pct",
             "pwmR_pct"],
    "NAV": ["t_ms", "x_mm", "y_mm", "th_deg", "pha", "node", "dich_x_mm", "dich_y_mm", "pwmL_pct", "pwmR_pct"],
    "MOVE": ["t_ms", "v_dat_mm_s", "pL_mm", "pR_mm", "dist_mm", "goc_deg", "rpmL", "rpmR", "pwmL_pct", "pwmR_pct"],
    # new_t09_power (do tai pin 3S, them 2026-11-24): 3 cot dau RONG khi mat INA219 (khong phai 0).
    "PWR": ["t_ms", "bat3s_mV", "cur_mA", "pow_mW", "bat1s_mV", "v_dat_mm_s", "x_mm", "y_mm", "th_deg",
            "pwmL_pct", "pwmR_pct"],
}
META_KEYS = ["loai", "banh", "cpr_L", "cpr_R", "kp", "ki", "kd", "rpm", "dur_ms", "ma_win", "che_do",
             "muc_tieu", "B_mm",   # 2 truong nay: chi MOVE / NAV / PWR (mm hoac do; khoang cach banh)
             # 3 truong cuoi: CHI loai PWR cua new_t09_power (them 2026-11-24). Chuong trinh khac gui
             # it truong hon -> zip() tu bo qua, hanh vi KHONG doi.
             "pin_dong_ho_V", "ina_mV", "lech_mV"]

# Loai VT (`vtest`) co bo tham so RIENG, khong giong MOVE / NAV / PWR. Cho den ban firmware 1.2.0 no dung
# chung META_KEYS o tren nen nhan bi dan SAI theo vi tri: `cpr_R=200` that ra la `vmax`, `kp=159.0` la tam
# xe B, `ki`/`kd` la mm/count, `rpm=1.0` la gkcw (xem data/2026-11-28/README.md muc 8.9 - cac file
# vt_*.csv ngay 28/11 bi loi nay, so lieu trong than file thi DUNG). Tu firmware 1.3.0 thu tu la danh
# sach duoi day; sua o day thi phai sua ca `sendCsv("META,VT,...")` trong ESP32_AGV/src/vtest.cpp.
META_KEYS_VT = ["loai", "che_do_vt", "che_do", "vmax_mm_s", "acc_mm_s2", "dec_mm_s2", "B_mm",
                "mm_count_L", "mm_count_R", "gkcw", "ngoc_nhac_do", "ngoc_cung_do"]


def checksum_ok(line: str):
    """'$BODY*CS' -> (True, BODY) neu dung checksum; (False, None) neu khong."""
    if not line.startswith("$") or "*" not in line:
        return False, None
    body, cs = line[1:].rsplit("*", 1)
    x = 0
    for ch in body.encode("ascii", "replace"):
        x ^= ch
    try:
        return int(cs[:2], 16) == x, body
    except ValueError:
        return False, None


class PhienGhi:
    """Ten file cua 1 phien. Tao ngay term_<HHMMSS>.log (che do 'x' = giu cho: 2 phien cung giay -> them -2)."""

    def __init__(self, data_dir, now=None):
        now = now or dt.datetime.now()
        d = os.path.join(os.path.expanduser(data_dir), now.strftime("%Y-%m-%d"), "term")
        os.makedirs(d, exist_ok=True)
        base = os.path.join(d, "term_%s" % now.strftime("%H%M%S"))
        self.stem, n = base, 2
        while True:
            if not os.path.exists(self.stem + ".csv"):
                try:
                    self.f = open(self.stem + ".log", "x", encoding="utf-8")
                    break
                except FileExistsError:
                    pass
            self.stem, n = "%s-%d" % (base, n), n + 1
        self.log_path = self.stem + ".log"
        self.loi = False
        self._ghi("# Agvterm bat_dau=%s" % now.isoformat(timespec="seconds"))

    def _ghi(self, text):
        if self.f is None or self.loi:
            return
        try:
            self.f.write(text + "\n")
            self.f.flush()
        except OSError as e:                    # day the... : bao 1 lan, KHONG lam chet terminal
            self.loi = True
            print("[rec] KHONG ghi duoc %s: %s" % (self.log_path, e), file=sys.stderr)

    def log(self, text):
        self._ghi("%s  %s" % (time.strftime("%H:%M:%S"), text))

    def csv_moi(self):
        """-> duong dan .csv chua ton tai cua phien nay."""
        path, n = self.stem + ".csv", 2
        while os.path.exists(path):
            path, n = "%s_%d.csv" % (self.stem, n), n + 1
        return path

    def close(self):
        if self.f:
            self.log("# ket_thuc")
            self.f.close()
            self.f = None


class Recorder:
    def __init__(self, phien, pin, note):
        self.phien = phien                      # PhienGhi
        self.pin = pin
        self.note = note
        self.f = None
        self.path = None
        self.kind = None
        self.rows = 0
        self.last_report = 0.0

    def _open(self, kind, meta):
        self.close("MO_FILE_MOI")
        now = dt.datetime.now()
        self.path = self.phien.csv_moi()
        self.f = open(self.path, "w", encoding="utf-8")
        self.kind = kind
        self.rows = 0
        self.f.write("# nguon=Agvterm\n# bat_dau=%s\n" % now.isoformat(timespec="seconds"))
        for k, v in meta.items():
            self.f.write("# %s=%s\n" % (k, v))
        self.f.write("# pin_V=%s\n# ghi_chu=%s\n" % (self.pin if self.pin is not None else "", self.note or ""))
        self.f.write(",".join(COLUMNS.get(kind, ["f%d" % i for i in range(8)])) + "\n")
        self.f.flush()
        self.phien.log("[rec] ghi %s (%s)" % (self.path, kind))
        print("[rec] ghi %s" % self.path, file=sys.stderr)

    def close(self, status):
        if self.f:
            self.f.write("# ket_thuc=%s\n# so_dong=%d\n" % (status, self.rows))
            self.f.close()
            print("[rec] dong %s (%d dong, %s)" % (self.path, self.rows, status), file=sys.stderr)
        self.f = None
        self.kind = None

    def feed(self, body: str) -> bool:
        """Xu ly body 'CSV,...'. True neu la dong CSV (da xu ly)."""
        parts = body.split(",")
        if len(parts) < 2 or parts[0] != "CSV":
            return False
        typ = parts[1]
        if typ == "META":
            # Loai VT dung danh sach khoa RIENG (xem META_KEYS_VT); cac loai khac giu nguyen hanh vi cu.
            keys = META_KEYS_VT if (len(parts) > 2 and parts[2] == "VT") else META_KEYS
            meta = dict(zip(keys, parts[2:]))
            self._open(meta.get("loai", "UNK"), meta)
        elif typ == "END":
            self.close(parts[3] if len(parts) > 3 else "?")
        else:
            if self.f is None or self.kind != typ:      # khong co META -> van ghi
                self._open(typ, {"loai": typ, "canh_bao": "khong_co_META"})
            self.f.write(",".join(parts[2:]) + "\n")
            self.rows += 1
            now = time.monotonic()
            if now - self.last_report > 1.0:
                self.f.flush()
                self.last_report = now
                print("[rec] %s: %d dong" % (self.kind, self.rows), file=sys.stderr)
        return True


PERIODIC = ("$ODO", "$STA")      # dong dinh ky: chi LOC HIEN THI (khong anh huong ghi file)
QUIET_SHOW = ("$LOG", "$EVT", "$ACK", "$NAK")   # quiet: CHI cac loai nay hien tren man hinh


def line_kind(line, kinds):
    """-> loai trong `kinds` ma dong bat dau bang (sau ten phai la ',' / '*' / het dong), hoac None."""
    for k in kinds:
        if line.startswith(k) and line[len(k):len(k) + 1] in (",", "*", ""):
            return k
    return None


POSE_SUM_S = 10.0                # :pose tom -> 1 dong tom tat moi 10 s
POSE_LUON_IN = ("SET", "HOLD")   # :pose tom -> LUON in cac loai nay (BLEND moi bi an)


def pose_line(line):
    """Nhan dang dong cua lenh POSE (localize.py --send chay song song: ~2 dong/s).
    -> ("ack", loai) cho '$ACK,<seq>,POSE[,<loai>]' | ("fix", loai, dx, dy, dth) cho
    '$EVT,<ms>,POSE_FIX,<dx mm>,<dy mm>,<dth mrad>,<loai>' | None neu khong phai.
    Dong $NAK KHONG BAO GIO nhan o day -> khong bao gio bi an."""
    if not (line.startswith("$ACK,") or line.startswith("$EVT,")):
        return None
    f = line.split("*", 1)[0].split(",")            # bo checksum
    if f[0] == "$ACK" and len(f) >= 3 and f[2] == "POSE":
        return ("ack", f[3] if len(f) > 3 else "")
    if f[0] == "$EVT" and len(f) >= 7 and f[2] == "POSE_FIX":
        try:
            return ("fix", f[6], int(f[3]), int(f[4]), int(f[5]))
        except ValueError:
            return None
    return None


class DisplayFilter:
    """Loc hien thi dong dinh ky ($ODO, $STA): moi loai toi da 1 dong / PERIOD_S, in dong MOI NHAT kem so dong
    da an. Dong khac ($LOG, $ACK, $NAK, $EVT, $BOOT, ...) tra ve ngay, khong tre. on=False: an han dong dinh ky.
    quiet=True: an han dong dinh ky VA moi dong khong thuoc QUIET_SHOW (thang ca on / :odo).
    Rieng dong cua lenh POSE (xem pose_line): :pose on = in het; tom = an BLEND + $ACK POSE thuong,
    LUON in SET / HOLD (va moi $NAK), cu POSE_SUM_S giay 1 dong tom tat; off = an het."""
    PERIOD_S = 1.0

    def __init__(self, quiet=False):
        self.quiet = quiet
        self.on = True
        self.pose = "tom" if quiet else "on"    # on | tom | off (mac dinh tom khi quiet)
        self.pose_n = 0                         # so dong BLEND da an tu lan tom tat truoc
        self.pose_dx = 0                        # |dx| lon nhat [mm]
        self.pose_dth = 0                       # |dth| lon nhat [mrad]
        self.pose_last = None                   # thoi diem in tom tat gan nhat
        self.last = {}       # loai -> thoi diem in gan nhat
        self.pending = {}    # loai -> dong moi nhat chua in
        self.hidden = {}     # loai -> so dong da an tu lan in truoc

    @staticmethod
    def kind(line):
        return line_kind(line, PERIODIC)

    def _emit(self, k, line, now):
        n = self.hidden.get(k, 0)
        self.last[k] = now
        self.hidden[k] = 0
        self.pending.pop(k, None)
        return line + (" (an %d)" % n if n else "")

    def process(self, line, now):
        """-> danh sach dong can in (0 hoac 1 dong)."""
        if self.pose != "on":
            pl = pose_line(line)
            if pl is not None:
                if self.pose == "off":
                    return []
                if pl[0] == "ack":                              # $ACK POSE: chi giu SET / HOLD / loai la
                    if pl[1] not in POSE_LUON_IN:
                        return []
                elif pl[1] not in POSE_LUON_IN:                 # $EVT POSE_FIX: BLEND... -> dem, khong in
                    _, _, dx, dy, dth = pl
                    if self.pose_n == 0:
                        self.pose_last = now            # dem 10 s tu dong BLEND dau tien sau moi tom tat
                    self.pose_n += 1
                    self.pose_dx = max(self.pose_dx, abs(dx), abs(dy))
                    self.pose_dth = max(self.pose_dth, abs(dth))
                    return []
        k = self.kind(line)
        if self.quiet:
            return [line] if k is None and line_kind(line, QUIET_SHOW) else []
        if k is None:
            return [line]
        if not self.on:
            return []
        if now - self.last.get(k, -1e9) >= self.PERIOD_S:
            return [self._emit(k, line, now)]
        if k in self.pending:
            self.hidden[k] = self.hidden.get(k, 0) + 1     # dong pending cu bi thay -> an
        self.pending[k] = line
        return []

    def tick(self, now):
        """Goi dinh ky: dong tom tat POSE (moi POSE_SUM_S giay) + dong pending da du PERIOD_S
        (khi dong dinh ky ngung, dong cuoi van hien)."""
        out = self.pose_tick(now)
        if self.quiet or not self.on:
            return out
        return out + [self._emit(k, ln, now) for k, ln in list(self.pending.items())
                      if now - self.last.get(k, -1e9) >= self.PERIOD_S]

    def pose_tick(self, now):
        """-> [1 dong tom tat] khi da an >= 1 dong BLEND va du POSE_SUM_S giay, nguoc lai []."""
        if not self.pose_n or self.pose_last is None or now - self.pose_last < POSE_SUM_S:
            return []
        ln = "[rec] POSE: %d BLEND, |dx|max %d mm, |dth|max %d mrad" % (self.pose_n, self.pose_dx, self.pose_dth)
        self.pose_n = self.pose_dx = self.pose_dth = 0
        self.pose_last = None
        return [ln]

    def set_pose(self, che_do):
        self.pose = che_do
        self.pose_n = self.pose_dx = self.pose_dth = 0
        self.pose_last = None

    def set_on(self, on):
        self.on = on
        self.pending.clear()
        self.hidden.clear()
        self.last.clear()


def handle_line(line, rec, filt, show_csv, now):
    """1 dong tu socket -> danh sach dong in stdout. rec.feed() chay TRUOC bo loc nen ghi file khong doi."""
    ok, body = checksum_ok(line)
    if ok and rec.feed(body):
        return [line] if show_csv else []
    if line.startswith("$CSV") and not ok:
        print("[rec] BO dong sai checksum: %s" % line, file=sys.stderr)
        return []
    return filt.process(line, now)


class StdinLines:
    """Tach stdin thanh tung dong tu os.read() (KHONG dung sys.stdin.readline(): no doi '\\n' nen dong go do bi
    ghep voi dong sau - 'pose' + 'pose 0 0 0' -> 'posepose 0 0 0', va trong luc doi thi khong doc socket).
    Tren tty (che do canonical) moi lan read ket thuc bang '\\n'; phan khong co '\\n' = dong bi day ra bang Ctrl+D
    -> BO, khong ghep. Pipe / file: phan du duoc giu toi khi co '\\n'; het du lieu thi gui not dong cuoi."""

    def __init__(self, is_tty):
        self.is_tty = is_tty
        self.buf = b""
        self.dropped = ""

    def feed(self, data: bytes):
        """-> (danh sach dong da strip, eof). self.dropped = phan bi bo cua lan nay ('' neu khong)."""
        self.dropped = ""
        eof = not data
        self.buf += data
        parts = self.buf.split(b"\n")
        self.buf = parts.pop()
        if self.buf and self.is_tty:
            self.dropped = self.buf.decode("ascii", "replace")
            self.buf = b""
        if eof and self.buf:
            parts.append(self.buf)
            self.buf = b""
        return [p.decode("ascii", "replace").strip() for p in parts], eof
