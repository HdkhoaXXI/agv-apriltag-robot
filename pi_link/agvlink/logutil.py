"""Log xoay vong ~/agv_logs/link.log.

Dinh dang moi dong (de agvlink doc lai):
    2026-11-11 20:01:02.345 WARNING [LINK_DOWN] usb: ...
Khi CHUA dong bo gio (Pi khong co RTC), cuoi dong co them:
    ... (chua dong bo gio, t+12.345s)        <- t = giay monotonic tu luc boot
Khi dong bo xong co dong:
    ... INFO [TIME_SYNC] Da dong bo gio: <gio cu> -> <gio moi> (lech +33728.5 s)
-> read_entries() cong do lech nay vao cac dong "chua dong bo" truoc do (cung lan boot).

Tag su kien: START STOP LINK_UP LINK_DOWN SWITCH USB_IN USB_OUT ERROR ESP_RESET ESP_ALIVE GPIO NOLINK
             CLOCK TIME_SYNC PHIEN

Che do NGHI (phien.py): khi gate do set_nghi_gate() tra True, CHI cac dong co tag trong NGHI_TAGS
hoac duoc danh dau `nghi=True` moi duoc ghi -> tat nguon ESP ca dem khong lam tran link.log.
"""

import collections
import logging
import logging.handlers
import os
import re
import time

from . import timeutil

TS_FMT = "%Y-%m-%d %H:%M:%S"
LINE_RE = re.compile(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)\.(\d{3}) (\w+) \[(\w+)\] (.*)$")
UNSYNC_RE = re.compile(r" \(chua dong bo gio, t\+([\d.]+)s\)$")
SYNC_RE = re.compile(r"\(lech ([+-][\d.]+) s\)")

# --- Giam log khi phien = NGHI (xem phien.py) ---
# Tag luon duoc ghi du dang NGHI (so lan it, khong lap): moc chay/dung dich vu, dong bo gio,
# va chinh cac dong doi trang thai phien.
NGHI_TAGS = frozenset(("START", "STOP", "TIME_SYNC", "PHIEN"))
_nghi_gate = None


def set_nghi_gate(fn):
    """fn() -> True khi dang NGHI. daemon goi 1 lan luc khoi dong; None = tat cong (ghi het)."""
    global _nghi_gate
    _nghi_gate = fn


def nghi_drop(tag, nghi_ok):
    """True = bo dong log nay vi dang NGHI."""
    if _nghi_gate is None or not _nghi_gate():
        return False
    return not (nghi_ok or tag in NGHI_TAGS)


# t: gio (da hieu chinh neu co TIME_SYNC), mono: giay tu luc boot neu dong ghi khi chua dong bo
Entry = collections.namedtuple("Entry", "t level tag msg raw mono")


def escape_nonprintable(s):
    """Moi ky tu ngoai ASCII in duoc (0x20..0x7E) -> \\xNN theo tung byte UTF-8 (ke ca \\n, \\t, NUL).
    Log luon la ASCII thuan, 1 dong / ban ghi -> grep khong bao 'binary file'. Dau '\\' giu nguyen."""
    if all(" " <= c <= "~" for c in s):
        return s
    out = []
    for c in s:
        if " " <= c <= "~":
            out.append(c)
        else:
            out.extend("\\x%02x" % b for b in c.encode("utf-8", "backslashreplace"))
    return "".join(out)


class _SafeFormatter(logging.Formatter):
    def format(self, record):
        return escape_nonprintable(super().format(record))


class _TagFilter(logging.Filter):
    def filter(self, record):
        if not hasattr(record, "tag"):
            record.tag = "GPIO" if record.name.endswith(".gpio") else "INFO"
        if nghi_drop(record.tag, getattr(record, "nghi", False)):
            return False
        if timeutil.synced:
            record.syncmark = ""
        else:
            record.syncmark = " (chua dong bo gio, t+%.3fs)" % timeutil.mono()
        return True


def setup(cfg, to_stderr=False):
    os.makedirs(os.path.dirname(cfg.log_file), exist_ok=True)
    fmt = _SafeFormatter("%(asctime)s.%(msecs)03d %(levelname)s [%(tag)s] %(message)s%(syncmark)s", TS_FMT)
    root = logging.getLogger("agvlink")
    root.setLevel(logging.INFO)
    h = logging.handlers.RotatingFileHandler(cfg.log_file, maxBytes=cfg.log_max_bytes,
                                             backupCount=cfg.log_backups, encoding="utf-8")
    h.setFormatter(fmt)
    h.addFilter(_TagFilter())
    root.addHandler(h)
    if to_stderr:
        s = logging.StreamHandler()
        s.setFormatter(fmt)
        s.addFilter(_TagFilter())
        root.addHandler(s)
    return root


def event(logger, tag, msg, *args, level=logging.INFO, nghi=False):
    """nghi=True: dong nay van duoc ghi khi phien = NGHI (chi dung cho dong KHONG LAP)."""
    logger.log(level, msg, *args, extra={"tag": tag, "nghi": nghi})


def parse_line(raw):
    m = LINE_RE.match(raw.rstrip("\n"))
    if not m:
        return None
    t = time.mktime(time.strptime(m.group(1), TS_FMT)) + int(m.group(2)) / 1000.0
    msg = m.group(5)
    mono = None
    u = UNSYNC_RE.search(msg)
    if u:
        mono = float(u.group(1))
        msg = msg[:u.start()]
    return Entry(t, m.group(3), m.group(4), msg, raw.rstrip("\n"), mono)


def apply_sync_corrections(entries):
    """Cong do lech cua dong TIME_SYNC vao cac dong 'chua dong bo' truoc no trong cung lan chay
    (chi cac dong ghi truoc khi dong ho nhay)."""
    out = list(entries)
    pending = []
    for i, e in enumerate(out):
        if e.tag == "START":
            pending = []
        if e.mono is not None:
            pending.append(i)
        if e.tag == "TIME_SYNC":
            m = SYNC_RE.search(e.msg)
            if m:
                d = float(m.group(1))
                prev = None
                for j in pending:
                    # Dong ho co the nhay TRUOC dong TIME_SYNC (NTP nhay gio, vai giay sau moi bao
                    # "da dong bo"): cac dong ghi sau cu nhay da mang gio moi -> khong cong lan nua.
                    # Nhan biet cu nhay: gio tuong tang lech so voi dong ho don dieu dung bang d.
                    cur = (out[j].t, out[j].mono)          # gio GOC (chua cong) cua dong nay
                    if prev is not None and abs((cur[0] - prev[0])
                                                - (cur[1] - prev[1]) - d) < max(5.0, 0.1 * abs(d)):
                        break
                    prev = cur
                    out[j] = out[j]._replace(t=out[j].t + d)
            pending = []
    return out


def read_entries(cfg, since=None):
    """Doc link.log (ca ban xoay vong) theo thu tu ghi; thoi gian da hieu chinh theo TIME_SYNC."""
    files = [cfg.log_file + ".%d" % i for i in range(cfg.log_backups, 0, -1)] + [cfg.log_file]
    out = []
    for fn in files:
        try:
            with open(fn, encoding="utf-8", errors="replace") as f:
                for raw in f:
                    # Mat dien khi dang ghi: ext4 de lai khoi byte NUL truoc dong dau lan boot sau
                    # (link.log 13/11 16:30 -> 17:55: 2205 NUL dinh truoc dong START) -> bo NUL.
                    e = parse_line(raw.replace("\0", ""))
                    if e:
                        out.append(e)
        except OSError:
            pass
    out = apply_sync_corrections(out)
    if since is not None:
        out = [e for e in out if e.t > since]
    return out
