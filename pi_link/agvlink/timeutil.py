"""Thoi gian cho agv-link.

Pi KHONG co RTC: luc boot dong ho he thong lay gio lan tat truoc, roi NTP nhay toi gio that
(co the hang gio). Vi vay:
  - MOI phep do khoang thoi gian (timeout, heartbeat, toc do byte, cua so loi) dung mono().
  - Gio he thong (time.time) CHI dung de ghi log / hien thi.
  - ClockWatch: phat hien dong ho he thong nhay > 60 s, theo doi trang thai dong bo NTP
    (timedatectl show -p NTPSynchronized) trong thread rieng (khong chan vong lap chinh).
"""

import subprocess
import threading
import time

JUMP_S = 60.0
NTP_POLL_S = 5.0

mono = time.monotonic          # CLOCK_MONOTONIC: tinh tu luc boot, khong bi NTP lam nhay

# Trang thai dong bo dung chung voi bo loc log (logutil). None = chua kiem tra.
synced = None


def boot_id():
    try:
        with open("/proc/sys/kernel/random/boot_id") as f:
            return f.read().strip()
    except OSError:
        return ""


def ntp_synced(timeout=1.0):
    """True/False theo timedatectl; None neu khong hoi duoc."""
    try:
        r = subprocess.run(["timedatectl", "show", "-p", "NTPSynchronized", "--value"],
                           capture_output=True, text=True, timeout=timeout)
        v = r.stdout.strip()
        return True if v == "yes" else False if v == "no" else None
    except Exception:
        return None


def fmt_wall(t):
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(t))


class ClockWatch:
    """Goi poll() tu vong lap chinh (~1 Hz). Tra ve danh sach su kien (tag, level, msg) de log."""

    def __init__(self, initial_synced=None):
        global synced
        self.offset0 = time.time() - mono()     # lech wall-mono luc khoi dong (gio "cu")
        self.offset = self.offset0
        self.synced = ntp_synced() if initial_synced is None else initial_synced
        synced = self.synced
        self._result = None
        self._thread = None
        self._next_ntp = 0.0

    def _ntp_worker(self):
        self._result = ntp_synced()

    def poll(self):
        global synced
        events = []
        m = mono()
        off = time.time() - m
        jump = off - self.offset
        if abs(jump) > JUMP_S:
            events.append(("CLOCK", "INFO", "Dong ho he thong nhay %+.1f s: %s -> %s" % (
                jump, fmt_wall(m + self.offset), fmt_wall(m + off))))
        self.offset = off
        # Kiem tra dong bo NTP (chi khi chua dong bo); timedatectl chay trong thread
        if not self.synced:
            if self._thread is not None and not self._thread.is_alive():
                self._thread = None
                if self._result:
                    self.synced = synced = True
                    d = off - self.offset0
                    events.append(("TIME_SYNC", "INFO", "Da dong bo gio: %s -> %s (lech %+.1f s)" % (
                        fmt_wall(m + self.offset0), fmt_wall(m + off), d)))
            if self._thread is None and m >= self._next_ntp and not self.synced:
                self._next_ntp = m + NTP_POLL_S
                self._thread = threading.Thread(target=self._ntp_worker, daemon=True)
                self._thread.start()
        return events
