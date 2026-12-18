# -*- coding: utf-8 -*-
"""Nguồn khung GIẢ LẬP cho `Agvmap sim` (không cần xe, không nối socket nào).

Sinh ĐÚNG các khung ESP tự phát của env `new_t08_path_map` (xem `esp_frames`) bằng
`agvlink.protocol.build` (checksum thật), nên đi qua y hệt đường của khung thật:

    dòng giả → esp_frames.parse_line → LiveState.apply → /api/live → trang

Kịch bản 1 lượt: BOOT → IDLE → nhận POSE (ACK SET) → CSV,META (đích) → RUN đi qua vài node
(ODO 20 Hz, CSV,NAV 10 Hz, EVT NODE) → 1 POSE_FIX BLEND → PAUSE TOF rồi chạy tiếp → PATH_DONE
→ DONE. Kèm $PWR 1 Hz, $STA 5 Hz (kể cả lúc đứng yên – xem `_giu`). Hết lượt thì lặp lại từ đầu.
"""
from __future__ import annotations

import math
import os
import sys

_PI_LINK = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "pi_link")
if _PI_LINK not in sys.path:
    sys.path.insert(0, _PI_LINK)

from agvlink import protocol  # noqa: E402

DT = 0.05                 # bước giả lập 50 ms (ODO 20 Hz)
GOAL = (865.0, 125.0)     # đích mẫu (tâm ô) – giống bài thử 8.4
V_MM_S = 120.0


STA_DT = 0.2              # $STA 5 Hz – firmware thật không bao giờ im lặng quá 0,2 s


def _f(cmd, *fields):
    return protocol.build(cmd, *fields)


def _giu(giay, t, *fields):
    """Giữ một trạng thái `giay` giây nhưng VẪN phát `$STA` 5 Hz như firmware thật.

    (Trước 2026-11-22 sim im lặng 1,5–2 s ở chỗ PAUSE / DONE / IDLE; trang tính liên kết theo
    TUỔI KHUNG > 1 s nên hiện băng "MẤT KHUNG" oan.)"""
    for _ in range(max(1, int(round(giay / STA_DT)))):
        yield _f("STA", t, *fields), STA_DT


def sim_lines(loops=None):
    """Sinh (dòng_bytes, số_giây_chờ_sau_dòng). `loops=None` = chạy mãi."""
    n = 0
    while loops is None or n < loops:
        n += 1
        yield from _one_run(n)


def _one_run(run_idx):
    t = 0                                           # ms "trên ESP"
    if run_idx == 1:
        yield _f("BOOT", t, "sim-1.0", "NEW_SIM", 0x1F, 1, "MAP"), 0.3
    yield _f("PWR", t, 3900, "", ""), 0.0
    yield _f("STA", t, "IDLE", -1, 0, 0, 0, 0), 0.5
    # Pi gửi POSE -> ESP đặt pose (chỉ có ACK trên đường về)
    yield _f("ACK", 1234, "POSE", "SET"), 0.0
    yield _f("EVT", t, "POSE_FIX", 0, 0, 0, "SET"), 0.2
    yield _f("STA", t, "READY", 0, 5, 0, 0, 2), 0.3
    # Bắt đầu chạy: $CSV,META,NAV,B,cprL,cprR,kp,ki,kd,rpm,dur_ms,ma_win,che_do,dich,B_mm
    yield _f("CSV", "META", "NAV", "B", 2036.0, 2044.0, 0.9, 0.4, 0.02, V_MM_S, 60000, 5,
             "MAP", f"{GOAL[0]:.0f}/{GOAL[1]:.0f}", 165.0), 0.0

    x, y, th = 0.0, 0.0, 0.0
    nodes = [(0.0, 0.0), (240.0, 0.0), (490.0, 0.0), (740.0, 125.0), GOAL]
    t_pwr = t_sta = t_csv = 0
    fixed = paused = False
    for k in range(1, len(nodes)):
        tx, ty = nodes[k]
        while math.hypot(tx - x, ty - y) > 15.0:
            t += int(DT * 1000)
            th_goal = math.atan2(ty - y, tx - x)
            th += max(-0.08, min(0.08, (th_goal - th)))
            step = V_MM_S * DT if abs(th_goal - th) < 0.1 else 0.0
            x += step * math.cos(th)
            y += step * math.sin(th)
            yield _f("ODO", t, int(x), int(y), int(th * 1000), int(step / DT), 0), 0.0
            if t - t_csv >= 100:
                t_csv = t
                yield _f("CSV", "NAV", t, f"{x:.0f}", f"{y:.0f}", f"{math.degrees(th):.1f}",
                         "AIM" if step == 0 else "DRIVE", k, int(tx), int(ty), 30, 30), 0.0
            if t - t_sta >= 200:
                t_sta = t
                yield _f("STA", t, "PAUSE" if paused else "RUN", k, len(nodes), 0, 0, 3), 0.0
            if t - t_pwr >= 1000:
                t_pwr = t
                yield _f("PWR", t, 3900 - t // 4000, "", ""), 0.0
            if not fixed and x > 300:               # AprilTag sửa pose giữa đường
                fixed = True
                yield _f("EVT", t, "POSE_FIX", 11, -4, 9, "BLEND"), 0.0
            if not paused and x > 600:              # vật cản ToF -> PAUSE rồi chạy tiếp
                paused = True
                yield _f("EVT", t, "PAUSE", "TOF", k), 0.0
                yield _f("CSV", "END", "NAV", "ABORT"), 0.0
                yield from _giu(1.5, t, "PAUSE", k, len(nodes), 0, 0, 3)
                yield _f("LOG", t, "het vat can; chay tiep"), 0.0
                paused = False
                yield _f("STA", t, "RUN", k, len(nodes), 0, 0, 3), 0.0
            yield b"", DT                            # nhịp thời gian thật của trang
        yield _f("EVT", t, "NODE", k, 6 + k, 4, 12 + k), 0.0

    yield _f("EVT", t, "PATH_DONE", int(x), int(y), int(th * 1000), 24), 0.0
    yield _f("CSV", "END", "NAV", "OK"), 0.0
    yield from _giu(2.0, t, "DONE", len(nodes) - 1, len(nodes), 0, 0, 3)
    yield _f("EVT", t, "LOWBAT", 3480), 0.0
    yield from _giu(1.5, t, "IDLE", -1, 0, 0, 0, 3)
