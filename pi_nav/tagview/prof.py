# -*- coding: utf-8 -*-
"""Bộ đếm thời gian theo chặng cho agv-tag (chỉ ĐO, không đổi hành vi).

Mỗi chặng cộng dồn: số lần, thời gian thật (perf_counter), thời gian CPU của luồng (thread_time).
Dùng:  with prof.P("A.imdecode"): ...     hoặc    t = prof.bat(); ...; prof.ghi("ten", t)
Tắt: biến môi trường AGV_PROF=0. Xoá: prof.xoa(). Không dùng thư viện ngoài, một khoá ngắn mỗi lần ghi."""
import os
import threading
import time

BAT = os.environ.get("AGV_PROF", "1") != "0"
_lock = threading.Lock()
_d = {}                       # tên -> [n, wall_s, cpu_s]
_t_xoa = time.monotonic()
_pc, _tt = time.perf_counter, time.thread_time


def bat():
    return (_pc(), _tt()) if BAT else None


def ghi(ten, t, n=1):
    """Cộng một lần đo (từ mốc `bat()`); `n` = số phần tử xử lý nếu muốn đếm theo đơn vị khác 1."""
    if t is None:
        return
    w, c = _pc() - t[0], _tt() - t[1]
    with _lock:
        r = _d.get(ten)
        if r is None:
            r = _d[ten] = [0, 0.0, 0.0]
        r[0] += n
        r[1] += w
        r[2] += c


def dem(ten, n=1):
    """Chỉ đếm sự kiện (không đo thời gian), vd số khung nhận, số tag phát hiện."""
    if not BAT:
        return
    with _lock:
        r = _d.get(ten)
        if r is None:
            r = _d[ten] = [0, 0.0, 0.0]
        r[0] += n


class P:
    __slots__ = ("ten", "t")

    def __init__(self, ten):
        self.ten = ten

    def __enter__(self):
        self.t = bat()

    def __exit__(self, *a):
        ghi(self.ten, self.t)
        return False


def xoa():
    global _t_xoa
    with _lock:
        _d.clear()
        _t_xoa = time.monotonic()


def baocao():
    """-> {"bat", "giay" (từ lần xoá), "cang": {tên: {n, ms_lan, lan_s, wall_ms_s, cpu_ms_lan, cpu_ms_s}}}"""
    with _lock:
        snap = {k: list(v) for k, v in _d.items()}
        dt = max(1e-9, time.monotonic() - _t_xoa)
    out = {}
    for k, (n, w, c) in sorted(snap.items()):
        out[k] = {"n": n, "lan_s": round(n / dt, 2),
                  "ms_lan": round(1000 * w / n, 3) if n and w else None,
                  "cpu_ms_lan": round(1000 * c / n, 3) if n and c else None,
                  "wall_ms_s": round(1000 * w / dt, 1),
                  "cpu_ms_s": round(1000 * c / dt, 1)}      # ms CPU / giây thật = %CPU của 1 nhân × 10
    return {"bat": BAT, "giay": round(dt, 1), "cang": out}
