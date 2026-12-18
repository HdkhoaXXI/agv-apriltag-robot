# -*- coding: utf-8 -*-
"""CPU của tiến trình tagview và của cả Pi, đọc /proc (không psutil, không sleep, không luồng).

`CpuMeter.doc()` trả (cpu_pct, cpu_sys); lần đầu trả (None, None) vì chưa có mốc trước. Mỗi lần gọi so với mốc lần trước:
  cpu_pct = (utime + stime của tiến trình) / thời gian thật, theo MỘT nhân như `top` (có thể > 100 %).
  cpu_sys = % thời gian không rảnh của dòng "cpu" trong /proc/stat, 0–100 %.
Nhiều trang cùng hỏi dồn dập: khoảng giữa hai lần < `toi_thieu` giây thì trả lại số vừa tính (tránh nhiễu)."""
import os
import threading
import time


def doc_file(path):
    with open(path, encoding="ascii", errors="replace") as fh:
        return fh.read()


def tick_tien_trinh(stat):
    """utime + stime (tick) từ nội dung /proc/<pid>/stat; tên tiến trình trong ngoặc có thể chứa khoảng trắng."""
    f = stat[stat.rindex(")") + 2:].split()          # f[0] = trạng thái (trường 3)
    return int(f[11]) + int(f[12])                   # trường 14 (utime) và 15 (stime)


def tick_he_thong(stat):
    """(tổng, rảnh) tick từ dòng "cpu" của /proc/stat; guest đã nằm trong user nên không cộng lại."""
    v = [int(x) for x in stat.splitlines()[0].split()[1:9]]
    v += [0] * (8 - len(v))
    return sum(v), v[3] + v[4]                       # idle + iowait


class CpuMeter:
    def __init__(self, doc=doc_file, dong_ho=time.monotonic, clk_tck=None, toi_thieu=0.5):
        self.doc_fn, self.dong_ho = doc, dong_ho
        self.tck = clk_tck or os.sysconf("SC_CLK_TCK")
        self.toi_thieu = toi_thieu
        self.mocc = None                             # (thời gian, tick tiến trình, tổng, rảnh)
        self.cuoi = (None, None)
        self.lock = threading.Lock()

    def doc(self):
        try:
            now = self.dong_ho()
            tt = tick_tien_trinh(self.doc_fn("/proc/self/stat"))
            tong, ranh = tick_he_thong(self.doc_fn("/proc/stat"))
        except (OSError, ValueError, IndexError):
            return None, None
        with self.lock:
            if self.mocc is None:
                self.mocc = (now, tt, tong, ranh)
                return None, None
            t0, tt0, tong0, ranh0 = self.mocc
            dt = now - t0
            if dt < self.toi_thieu:
                return self.cuoi
            pct = 100.0 * (tt - tt0) / self.tck / dt
            dtong = tong - tong0
            sys_ = 100.0 * (dtong - (ranh - ranh0)) / dtong if dtong > 0 else None
            self.mocc = (now, tt, tong, ranh)
            self.cuoi = (max(0.0, pct), None if sys_ is None else min(100.0, max(0.0, sys_)))
            return self.cuoi
