# -*- coding: utf-8 -*-
"""Gom khung ESP32 thành trạng thái LIVE cho trang bản đồ (thuần Python, không socket).

Dùng cùng với `esp_frames.parse_line` (lớp phân tích) và `esp_listen.EspListener` (lớp đọc socket
CHỈ NGHE). Không ghi gì ra ngoài, không mở file.

Khoá `threading.Lock`: luồng đọc gọi `apply()`, luồng Flask gọi `snapshot()`.
"""
from __future__ import annotations

import logging
import math
import re
import threading
import time
from collections import deque

import esp_frames
import vat_tu_dong                           # chỉ dùng bảng suy góc cản (thuần tính, không ghi gì)
from lap_duong import tuong_phong        # CHỈ dùng hằng số gốc lưới (không ghi gì)

TRAIL_MAX_S = 300.0        # vệt giữ tối đa (trang chọn N giây trong khoảng này)
MAU_MAX = 64               # mẫu $ODO giữ cho hình vẽ mượt (~3 s ở 20 Hz); MAU_DAU mẫu cho tab vừa nối
MAU_DAU = 8
TRAIL_JUMP_MM = 300.0      # hai $ODO liên tiếp cách quá mức này -> ngắt vệt
EVENTS_MAX = 10            # danh sách sự kiện gần nhất (yêu cầu 2026-12-03: 10)
_LOG_POSE = re.compile(r"pose x (-?\d+) y (-?\d+) mm th (-?[\d.]+) do(?!.*loc 0)")
# mọi dòng firmware nói ra trần tốc độ đang dùng (t08_path.cpp cmdVmax / info / lệnh `v`, vmax.cpp); dấu phẩy đã thành ";"
_LOG_VMAX = re.compile(r"(?:vmax|V_XE_MAX|vmax: nap tu NVS|vmax def: .*ve) (\d+) mm/s|\w+ \d+ > toi da (\d+) mm/s|dung: v .*tren (\d+) thi")
_LOG_V = re.compile(r"v (\d+) mm/s")        # lệnh `v` gõ ở terminal: "v 140 mm/s (chi trong RAM)"
# mọi dòng firmware nói ra acc / dec đang dùng (t08_path.cpp cmdAccDec / info, accel.cpp accInit)
_LOG_GT = re.compile(r"(acc|dec)(?:: nap tu NVS| def: .*ve)? (\d+) mm/s2|(acc|dec): .*KHONG doi \(hien (\d+)\)")
_LOG_GT2 = re.compile(r"acc (\d+) / dec (\d+) mm/s2")
FIXES_MAX = 20             # chấm POSE_FIX / POSE_JUMP vẽ trên bản đồ
NODES_MAX = 64             # node đã qua trong lượt chạy hiện tại
LIMIT_GAP_S = 2.0          # $EVT,LIMIT cách $EVT,PAUSE,BUMP trong ngần này giây: cùng một lần chạm
CAN_POSE_VI = ("BUMP", "LIMIT", "NOFIX", "STALL_L", "STALL_R", "GYRO_SAT", "GYRO_BAD")   # PAUSE vì các lý do này: vị trí không còn chắc -> đòi POSE mới
SCAN_CFG_TUOI_S = 20.0     # SCAN_CFG nhắc 5 s một lần: quá mức này không nghe -> xe không còn chạy firmware quét
ODO_GAP_S = 0.3            # hai $ODO cách quá mức này ($ODO 20 Hz) -> đếm đứng yên lại


class LiveState:
    """Trạng thái xe suy ra từ các khung ESP tự phát."""

    def __init__(self, clock=time.monotonic):
        self._clock = clock
        self._lk = threading.Lock()
        self._co_mau = threading.Condition(self._lk)            # báo cho các luồng SSE: vừa có mẫu $ODO khác vị trí
        # bộ đếm chỉ tăng (ctl_lotrinh so sánh) – reset_all không xoá
        self._n_done = self._n_nak = self._n_boot = 0
        self._vmax = None                    # trần tốc độ `vmax` nghe được từ $LOG; None = chưa nghe
        self._v_dat, self._n_meta = None, 0  # tốc độ đặt của xe (CSV META mỗi lần RUN, hoặc $LOG của lệnh `v`)
        self._gt = {}                        # {"acc" | "dec": mm/s²} nghe từ $LOG; thiếu = chưa nghe
        self._tay_w = None                   # $EVT,TAY_W {dat, that, tran} °/s; None = chưa nghe (firmware cũ)
        self._n_han, self._han_ev = 0, None  # $EVT,TURN_HAN: (lúc nhận, ms)
        self._n_wall = 0                    # NAK TURN WALL (đếm riêng: quét tag được phép bỏ qua)
        self._n_mau, self._mau = 0, deque(maxlen=MAU_MAX)      # mẫu $ODO [t_ms, x, y, θ mrad, dut?] cho hình vẽ; đánh số từ 1, chỉ tăng
        self._n_doi = 0                     # số thứ tự của mẫu gần nhất có vị trí KHÁC mẫu trước nó (hoặc có cờ)
        self._phien = f"{time.time_ns():x}"  # đổi khi pi_map khởi động lại: trang biết số thứ tự đếm lại từ đầu
        self._mau_dut = 0                   # mẫu kế: 1 = vừa đặt lại pose, 2 = ESP vừa khởi động (trang nhảy thẳng, không nối)
        self._done_ev = None                # (lúc nhận, (x, y) | None) của PATH_DONE gần nhất
        self._n_turn = 0
        self._turn_ev = None                # (lúc nhận, (yêu cầu, thực, sai) mrad) của TURN_DONE gần nhất
        self._nak_last = ""
        self.on_stop = None                 # hàm(dict) khi $EVT,PAUSE,TOF|BUMP; chỉ app chạy thật gắn
        self.tap = None                     # hàm(khung) cho MỌI khung hợp lệ, gọi NGOÀI khoá (bộ ghi khảo sát tag gắn)
        self._still_thr = (10.0, 30.0)      # |v| mm/s, |w| mrad/s – đặt lại bằng set_still_thr
        self._t_pose = None                 # lúc của lần pose được xác nhận gần nhất
        self.n_pose = 0                     # số lần pose được xác nhận (camera áp / lệnh pose); chỉ tăng
        self.reset_all()

    # ---------- khởi tạo / xoá ----------
    def reset_all(self):
        with self._lk:
            self._still_since = None        # $ODO đầu tiên của chuỗi đứng yên đang kéo dài
            self._ack_fix = None            # seq của $ACK,POSE,SET|BLEND chờ $EVT,POSE_FIX
            self._fix_last = None           # (lúc nhận, "SET"|"BLEND", seq | None)
            self._pose = None               # {x_mm, y_mm, th_mrad, v_mm_s, w_mrad_s, t}
            self._trail = deque()           # (t, x_mm, y_mm, mới) – mới = bắt đầu đoạn mới
            self._mau.clear()
            self._trail_break = False       # vừa POSE_FIX SET
            self._events = deque(maxlen=EVENTS_MAX)
            self._fixes = deque(maxlen=FIXES_MAX)
            self._nodes = deque(maxlen=NODES_MAX)
            self._sta = {}
            self._n_run_end = 0             # số lần $STA rời RUN (ctl_watch dùng)
            self._pause_why = ""
            self._n_pose_pause = None       # n_pose lúc PAUSE vì cản / NOFIX / kẹt bánh; None = không đòi POSE
            self._pose_vi = ""              # lý do của lần PAUSE đòi POSE đó
            self._limit = {}                # bên cản -> (lúc nhận $EVT,LIMIT, hướng lúc chạm)
            self._jog = None                # $EVT,JOG gần nhất {ket, huong, mm, t}
            self._jog_doi = False           # đã lái tay trong lúc còn nợ POSE (cản / kẹt bánh)
            self._exit = None               # $EVT,EXIT gần nhất {ket, mm, t}
            self._dung = None               # lần dừng chờ báo cho on_stop (ngoài khoá)
            self._batt = {}
            self._target = None             # đích node hiện tại (mm) từ $CSV,NAV
            self._goal = None               # đích CUỐI (mm) từ $CSV,META
            self._phase = ""
            self._done = None               # $EVT,PATH_DONE
            self._boot = None
            self._cap = {}                  # $EVT,CAP: {tên: giá trị} firmware 1.8.4-xoay trở lên
            self._room = None               # $EVT,ROOM của firmware 1.6.0 (phòng đang nạp trong ESP)
            self._scan_cfg = None           # $EVT,SCAN_CFG của firmware QUÉT TAG (1.9.0)
            self._scan_ev = None            # {state, vong, diem, huong, why, t}: sự kiện SCAN_* gần nhất
            self._n_room = 0                # số lần MÃ phòng đổi (phiên xác nhận của pi_map)
            self._ma_cuoi = None            # mã nghe gần nhất, giữ qua lúc mất liên kết / $BOOT
            self._tof_fail_t = None
            self._t_frame = None            # lúc nhận khung hợp lệ gần nhất
            self._n_frames = 0
            self._n_bad_cs = 0

    def clear_trail(self):
        with self._lk:
            self._trail.clear()

    def _reset_run(self):
        """Lượt chạy mới (nhận $CSV,META) – xoá node đã qua / đích / kết quả cũ."""
        self._nodes.clear()
        self._target = None
        self._done = None

    # ---------- nạp khung ----------
    def apply(self, fr):
        """Nạp 1 dict của `esp_frames.parse_line` (None thì bỏ qua)."""
        if not fr:
            return
        now = self._clock()
        kind = fr.get("kind")
        with self._lk:
            if kind == "BAD_CS":
                self._n_bad_cs += 1
                return
            self._t_frame = now
            self._n_frames += 1
            getattr(self, "_on_" + kind.lower(), self._on_khac)(fr, now)
            dung, self._dung = self._dung, None
        if self.tap:
            try:
                self.tap(fr)
            except Exception:                       # bộ ghi lỗi không được làm chết luồng đọc
                logging.getLogger(__name__).exception("tap loi")
        if dung and self.on_stop:
            try:
                self.on_stop(dung)
            except Exception:                       # lỗi ở đây không được làm chết luồng đọc
                logging.getLogger(__name__).exception("xu ly su kien dung loi")

    def _on_khac(self, fr, now):
        pass

    def _on_odo(self, fr, now):
        if fr.get("x_mm") is None or fr.get("y_mm") is None:
            return
        old = self._pose
        v, w = fr.get("v_mm_s"), fr.get("w_mrad_s")
        if v is None or w is None or abs(v) > self._still_thr[0] or abs(w) > self._still_thr[1]:
            self._still_since = None
        elif self._still_since is None or old is None or now - old["t"] > ODO_GAP_S:
            self._still_since = now
        moi = self._trail_break or bool(old and math.hypot(fr["x_mm"] - old["x_mm"],
                                                            fr["y_mm"] - old["y_mm"]) > TRAIL_JUMP_MM)
        self._trail_break = False
        self._pose = {"x_mm": fr["x_mm"], "y_mm": fr["y_mm"], "th_mrad": fr.get("th_mrad") or 0.0,
                      "v_mm_s": fr.get("v_mm_s") or 0.0, "w_mrad_s": fr.get("w_mrad_s") or 0.0,
                      "t_ms": fr.get("t_ms"), "t": now}
        self._trail.append((now, fr["x_mm"], fr["y_mm"], moi))
        if fr.get("t_ms") is not None:
            self._n_mau += 1
            m = [int(fr["t_ms"]), round(fr["x_mm"], 1), round(fr["y_mm"], 1), round(self._pose["th_mrad"], 1)]
            if self._mau_dut or not self._mau or self._mau[-1][1:4] != m[1:]:
                self._n_doi = self._n_mau
                self._co_mau.notify_all()
            self._mau.append(m + [self._mau_dut] if self._mau_dut else m)
            self._mau_dut = 0
        cut = now - TRAIL_MAX_S
        while self._trail and self._trail[0][0] < cut:
            self._trail.popleft()

    def _on_sta(self, fr, now):
        mode = fr.get("mode")
        old = self._sta.get("mode")
        if mode == "RUN":
            self._n_pose_pause = None
        if old == "RUN" and mode != "RUN":
            self._n_run_end += 1
        self._sta = {k: fr.get(k) for k in ("mode", "path_idx", "path_len", "err_hex", "uart_err", "loc")}
        self._sta["t"] = now
        if mode != old:
            if mode in ("IDLE", "READY", "DONE"):
                self._pause_why = ""
            if old is not None:
                self._push_event(now, f"{old} → {mode}", mode in ("PAUSE", "FAULT"))

    def _on_pwr(self, fr, now):
        # mv = pin 1S của Pi (trường 2, nghĩa KHÔNG đổi); mv3s = pin 3S của motor (trường 5, firmware
        # bản 5.22 ngày 2026-11-24). Trường rỗng -> None: "không có số đo", KHÔNG phải pin kiệt.
        if fr.get("batt_mv") is not None or fr.get("batt3s_mv") is not None:
            b = {"t": now}                          # pin nào khung này không có số thì bỏ số cũ của nó
            if fr.get("batt_mv") is not None:
                b["mv"] = fr["batt_mv"]
            if fr.get("batt3s_mv") is not None:
                b["mv3s"] = fr["batt3s_mv"]
            if fr.get("cur_ma") is not None:
                b["cur_ma"] = fr["cur_ma"]
            self._batt = b

    def _on_evt(self, fr, now):
        code = fr.get("code")
        if code == "LIMIT":
            # hướng ("F"/"B"/"CCW"/"CW"/"0"/None) do firmware suy từ chuyển động 200 ms trước lúc chạm
            self._limit[fr.get("side")] = (now, fr.get("dir"))
        if code == "PAUSE":
            self._pause_why = fr.get("why") or ""
            if self._pause_why in CAN_POSE_VI:         # PAUSE khác đến sau không xoá yêu cầu
                self._n_pose_pause, self._pose_vi = self.n_pose, self._pause_why
            if self._pause_why in ("TOF", "BUMP"):
                p = self._pose
                self._dung = {"why": self._pause_why, "loc": self._sta.get("loc"), "tof_mm": fr.get("tof_mm"),
                              "ben": {s: d for s, (t, d) in self._limit.items() if now - t <= LIMIT_GAP_S},
                              "pose": (p["x_mm"], p["y_mm"], p["th_mrad"] / 1000.0)
                              if p and now - p["t"] <= 1.0 else None}
                self._limit = {}
        elif code == "NODE":
            di, dj = self._lech_o()            # chỉ số ô của XE -> chỉ số ô của pi_map (phòng nạp kèm)
            i, j = fr.get("i"), fr.get("j")
            self._nodes.append({"idx": fr.get("idx"),
                                "i": None if i is None else i + di,
                                "j": None if j is None else j + dj,
                                "err_mm": fr.get("err_mm")})
        elif code == "PATH_DONE":
            self._n_done += 1
            x, y = fr.get("x_mm"), fr.get("y_mm")
            self._done_ev = (now, None if x is None or y is None else (x, y))
            self._done = {"x_mm": fr.get("x_mm"), "y_mm": fr.get("y_mm"),
                          "th_mrad": fr.get("th_mrad"), "err_mm": fr.get("err_mm"), "t": now}
        elif code == "TURN_DONE":
            self._n_turn += 1
            self._turn_ev = (now, (fr.get("req_mrad"), fr.get("act_mrad"), fr.get("err_mrad")))
        elif code == "TAY_W":
            if None not in (fr.get("dat"), fr.get("that10"), fr.get("tran")):
                self._tay_w = {"dat": fr["dat"], "that": fr["that10"] / 10.0, "tran": fr["tran"]}
            return
        elif code == "TURN_HAN":
            if fr.get("ms"):
                self._n_han += 1
                self._han_ev = (now, fr["ms"])
            return
        elif code == "JOG":
            self._jog = {"ket": fr.get("ket"), "huong": fr.get("huong"), "mm": fr.get("mm"), "t": now}
            self._jog_doi = self._n_pose_pause is not None and self.n_pose <= self._n_pose_pause
            fr["bad"] = fr.get("ket") not in ("OK", "TIME", "DIST", "USER", "STOP")
        elif code == "EXIT":
            self._exit = {"ket": fr.get("ket"), "mm": fr.get("mm"), "t": now}
            fr["bad"] = fr.get("ket") != "OK"
        elif code in ("POSE_FIX", "POSE_JUMP"):
            if code == "POSE_FIX" and fr.get("fix_kind") == "SET":
                self._trail_break = True    # $ODO sau khung này là tư thế đã đặt lại
                self._mau_dut = self._mau_dut or 1
            p = self._pose
            if code == "POSE_FIX" and fr.get("fix_kind") in ("SET", "BLEND"):     # HOLD: KHÔNG được áp
                self._fix_last = (now, fr["fix_kind"], self._ack_fix)
                self.n_pose += 1
                self._t_pose = self._clock()
                self._ack_fix = None
            self._fixes.append({"t": now, "kind": fr.get("fix_kind") if code == "POSE_FIX" else "JUMP",
                                "x_mm": p["x_mm"] if p else None, "y_mm": p["y_mm"] if p else None,
                                "dx_mm": fr.get("dx_mm"), "dy_mm": fr.get("dy_mm"),
                                "dth_mrad": fr.get("dth_mrad")})
        elif code == "TOF_FAIL":
            self._tof_fail_t = now
        elif code == "SCAN_CFG":                   # firmware QUÉT TAG: nhắc lại 5 s -> không vào danh sách sự kiện
            self._scan_cfg = {"ma_quet": fr.get("ma_quet"), "so_diem": fr.get("so_diem"),
                              "so_vong": fr.get("so_vong"), "t": now}
            return
        elif isinstance(code, str) and code.startswith("SCAN_"):
            st = {"SCAN_START": "CHAY", "SCAN_GO": "CHAY", "SCAN_DUNG": "DUNG", "SCAN_DI": "CHAY",
                  "SCAN_PAUSE": "PAUSE", "SCAN_STOP": "HUY", "SCAN_ABORT": "HUY", "SCAN_DONE": "XONG"}.get(code)
            ev = dict(self._scan_ev or {})
            if st:
                ev["state"] = st
            for k in ("vong", "diem", "huong_deg", "why"):
                if fr.get(k) is not None:
                    ev[k] = fr[k]
            if code == "SCAN_START":
                ev = {"state": "CHAY"}
            ev["code"], ev["t"] = code, now
            self._scan_ev = ev
        elif code == "CAP":
            if fr.get("ten") and fr.get("gia_tri") is not None:
                self._cap[fr["ten"]] = fr["gia_tri"]
            return                                 # đi kèm mỗi lần hỏi ROOM: không ghi vào danh sách sự kiện
        elif code == "ROOM":                       # firmware 1.6.0: phòng đang nạp trong ESP
            moi = (fr.get("ten"), fr.get("ma"))
            cu = (self._room or {}).get("ten"), (self._room or {}).get("ma")
            self._room = {"ten": fr.get("ten"), "ma": fr.get("ma"), "x_min_mm": fr.get("x_min_mm"),
                          "x_max_mm": fr.get("x_max_mm"), "y_min_mm": fr.get("y_min_mm"),
                          "y_max_mm": fr.get("y_max_mm"), "obst_n": fr.get("obst_n"), "t": now}
            if self._ma_cuoi != moi[1]:
                self._n_room += 1
                self._ma_cuoi = moi[1]
            if cu != moi and cu != (None, None):   # đổi phòng giữa chừng = đã nạp lại firmware khác
                self._push_event(now, f"ESP đổi phòng: {moi[0]} (mã {moi[1]})", True)
            return                                 # khung nhắc lại 5 s: KHÔNG ghi vào danh sách sự kiện
        self._push_event(now, _evt_text(fr), bool(fr.get("bad")))

    def _on_csv_nav(self, fr, now):
        self._phase = fr.get("phase") or ""
        if fr.get("target_x_mm") is not None:
            self._target = {"x_mm": fr["target_x_mm"], "y_mm": fr["target_y_mm"],
                            "node": fr.get("node"), "t": now}

    def _on_csv_meta(self, fr, now):
        self._reset_run()
        self._n_meta += 1
        if fr.get("v_mm_s"):
            self._v_dat = fr["v_mm_s"]
        if fr.get("goal_x_mm") is not None:
            self._goal = {"x_mm": fr["goal_x_mm"], "y_mm": fr["goal_y_mm"], "t": now}
        self._push_event(now, f"CHẠY: đích {_mm(fr.get('goal_x_mm'))};{_mm(fr.get('goal_y_mm'))} mm "
                              f"v {_mm(fr.get('v_mm_s'))} mm/s", False)

    def _on_csv_end(self, fr, now):
        self._push_event(now, f"KẾT THÚC {fr.get('what')}: {fr.get('result')}",
                         fr.get("result") != "OK")

    def _on_boot(self, fr, now):
        self._n_boot += 1
        self._mau.clear()
        self._mau_dut = 2
        self._v_dat = None      # tốc độ `v` chỉ nằm trong RAM của ESP
        self._vmax = None       # có số trong NVS thì ESP in lại ngay sau $BOOT; không in = số mặc định
        self._gt = {}
        self._tay_w = None
        self._cap = {}
        self._room = None       # ESP vừa khởi động (có thể vừa nạp lại): chờ khung $EVT,ROOM mới
        self._boot = {"fw": fr.get("fw"), "board": fr.get("board"), "run_mode": fr.get("run_mode"), "t": now}
        self._scan_cfg = self._scan_ev = None      # firmware vừa khởi động: chờ SCAN_CFG mới
        self._reset_run()
        self._goal = None
        self._pause_why = ""
        self._push_event(now, f"ESP khởi động: {fr.get('fw')} {fr.get('board')} {fr.get('run_mode')}", True)

    def clear_room(self):
        """Mất esp.sock (vd agv-link dừng để nạp): phòng đã nghe không còn tin được."""
        with self._lk:
            self._room = None
            self._cap = {}
            self._gt = {}
            self._tay_w = None

    def cap(self, ten):
        """Giá trị firmware báo trong `$EVT,CAP,<tên>,<số>`; None = chưa nghe (firmware cũ, hoặc chưa nối được)."""
        with self._lk:
            return self._cap.get(ten)

    def _on_nak(self, fr, now):
        if fr.get("cmd") in ("GOTO", "GO", "STOP", "TURN"):     # POSE (định vị) và PAUSE (xe đã dừng) không tính
            if fr.get("cmd") == "TURN" and fr.get("info") == "WALL":
                self._n_wall += 1
            else:
                self._n_nak += 1
            self._nak_last = f"{fr.get('cmd')} {fr.get('info')}"
        self._push_event(now, f"NAK {fr.get('cmd')} {fr.get('info')} (seq {fr.get('seq')})", True)

    def _on_ack(self, fr, now):
        if fr.get("cmd") == "POSE" and fr.get("info") in ("SET", "BLEND"):
            self._ack_fix = fr.get("seq")       # firmware gửi $ACK ngay trước $EVT,POSE_FIX
        if fr.get("cmd") == "POSE" and fr.get("info"):      # ACK,POSE,SET|BLEND|HOLD|OFF
            self._push_event(now, f"ACK POSE {fr['info']}", False)

    def _on_log(self, fr, now):
        txt = (fr.get("text") or "").strip()
        m = _LOG_POSE.match(txt)
        mv = _LOG_V.match(txt)
        if mv:
            self._v_dat = float(mv[1])
        mx = _LOG_VMAX.match(txt)
        if mx:
            self._vmax = int(next(g for g in mx.groups() if g))
        mg = _LOG_GT.match(txt)
        if mg:
            self._gt[mg[1] or mg[3]] = int(mg[2] or mg[4])
        mg = _LOG_GT2.match(txt)
        if mg:
            self._gt.update(acc=int(mg[1]), dec=int(mg[2]))
        if m and self._pose_doi(now, int(m[1]), int(m[2]), float(m[3])):
            self._mau_dut = self._mau_dut or 1
            self.n_pose += 1
            self._t_pose = self._clock()
        if txt:
            self._push_event(now, "LOG: " + txt[:90], False)

    def _pose_doi(self, now, x, y, th_deg):
        """`pose` (xem) và `pose x y th` (đặt) trả CÙNG một dòng: chỉ là đặt khi khác $ODO vừa nhận."""
        p = self._pose
        if not p or now - p["t"] > 2.0:
            return False
        dth = (th_deg - math.degrees(p["th_mrad"] / 1000.0) + 180) % 360 - 180
        return abs(x - p["x_mm"]) > 5 or abs(y - p["y_mm"]) > 5 or abs(dth) > 0.5

    def pose_xac_nhan(self):
        """Web đã đặt pose và ESP xác nhận."""
        with self._lk:
            self.n_pose += 1
            self._t_pose = self._clock()

    def tuoi_pose(self):
        """Số giây từ POSE được áp dụng gần nhất (camera hoặc đặt tay); None = chưa có lần nào."""
        with self._lk:
            return None if self._t_pose is None else self._clock() - self._t_pose

    def exit_now(self):
        """Kết quả $EXIT gần nhất {ket, mm, age_s} hoặc None."""
        with self._lk:
            return _age(self._exit, self._clock()) if self._exit else None

    def jog_now(self):
        """Lần giữ lái tay vừa kết thúc {ket, huong, mm, age_s} hoặc None."""
        with self._lk:
            return _age(self._jog, self._clock()) if self._jog else None

    def jog_doi_pose(self):
        """Lái tay chạm cản / kẹt bánh, hoặc lái tay ra khỏi chỗ đó: chưa có POSE mới thì không cho chạy lộ trình."""
        with self._lk:
            return self._jog_doi and self._n_pose_pause is not None and self.n_pose <= self._n_pose_pause

    def can_pose(self):
        """True = PAUSE vì cản / NOFIX / kẹt bánh mà chưa có POSE xác nhận mới."""
        return bool(self.can_pose_vi())

    def can_pose_vi(self):
        """Lý do PAUSE đang đòi POSE (một mã trong CAN_POSE_VI); "" = không đòi."""
        with self._lk:
            doi = self._n_pose_pause is not None and self.n_pose <= self._n_pose_pause
            return self._pose_vi if doi else ""

    def note_event(self, text, bad=False):
        """Sự kiện do chính trang tạo (vd sửa bảng tag) – vào cùng danh sách thẻ Sự kiện."""
        with self._lk:
            self._push_event(self._clock(), text, bad)

    def _push_event(self, now, text, bad):
        self._events.append({"t": now, "text": text, "bad": bool(bad)})

    # ---------- đọc ----------
    def _lech_o(self):
        """(di, dj) cộng vào chỉ số ô DO XE GỬI để ra chỉ số ô của pi_map. Gọi khi đang giữ khoá.

        Firmware đếm ô từ mép khung của chính phòng đang nạp (`grid.h` gridFromMm dùng MAP_X_MIN_MM =
        ROOM_X_MIN_MM), pi_map đếm từ gốc lưới cố định. Chưa nghe `$EVT,ROOM` (firmware cũ hơn 1.6.0)
        thì mép phòng CHÍNH LÀ mép mặc định -> lệch 0. Mép lệch không tròn ô (file phòng sửa tay) ->
        cũng trả 0: thà vẽ như cũ còn hơn dịch sai một quãng lẻ."""
        r = self._room
        if not r or r.get("x_min_mm") is None or r.get("y_min_mm") is None:
            return 0, 0
        dx, dy = r["x_min_mm"] - tuong_phong.LUOI_X0, r["y_min_mm"] - tuong_phong.LUOI_Y0
        if dx % tuong_phong.O_MM or dy % tuong_phong.O_MM:
            return 0, 0
        return dx // tuong_phong.O_MM, dy // tuong_phong.O_MM

    def scan_now(self):
        """Firmware QUÉT TAG: {cfg: {ma_quet, so_diem, so_vong, age_s} | None, ev: {...} | None, loc, mode, fw}.
        `cfg` chỉ có khi xe đang chạy firmware quét (khung nhắc lại 5 s); cũ hơn SCAN_CFG_TUOI_S thì coi là mất."""
        with self._lk:
            now = self._clock()
            cfg = None
            if self._scan_cfg and now - self._scan_cfg["t"] <= SCAN_CFG_TUOI_S:
                cfg = {k: v for k, v in self._scan_cfg.items() if k != "t"}
                cfg["age_s"] = round(now - self._scan_cfg["t"], 1)
            ev = None
            if self._scan_ev:
                ev = {k: v for k, v in self._scan_ev.items() if k != "t"}
                ev["age_s"] = round(now - self._scan_ev["t"], 1)
            return {"cfg": cfg, "ev": ev, "loc": self._sta.get("loc"), "mode": self._sta.get("mode"),
                    "fw": (self._boot or {}).get("fw")}

    def room_ma(self):
        """(mã phòng nghe được gần nhất | None, số lần mã đổi) – giữ qua lúc mất liên kết."""
        with self._lk:
            return self._ma_cuoi, self._n_room

    def room_now(self):
        """Phòng ESP đang nạp (firmware 1.6.0) kèm tuổi, hoặc None nếu chưa nghe khung $EVT,ROOM nào."""
        with self._lk:
            if not self._room:
                return None
            d = dict(self._room)
        d["age_s"] = round(self._clock() - d.pop("t"), 2)
        return d

    def sta_now(self):
        """Chế độ gần nhất + tuổi (s) + số lần đã rời RUN – nhẹ, cho vòng canh nhịp sống."""
        now = self._clock()
        with self._lk:
            t = self._sta.get("t")
            return {"mode": self._sta.get("mode"), "age_s": None if t is None else now - t,
                    "n_run_end": self._n_run_end}

    def set_still_thr(self, v_mm_s, w_mrad_s):
        with self._lk:
            self._still_thr = (float(v_mm_s), float(w_mrad_s))
            self._still_since = None

    def route_now(self):
        """Thứ bộ điều phối lộ trình cần: chế độ + lúc nhận, bộ đếm PATH_DONE / NAK / BOOT."""
        with self._lk:
            return {"mode": self._sta.get("mode"), "sta_t": self._sta.get("t"), "done_n": self._n_done,
                    "done_t": self._done_ev[0] if self._done_ev else None,
                    "done_xy": self._done_ev[1] if self._done_ev else None,
                    "nak_n": self._n_nak, "wall_n": self._n_wall, "nak": self._nak_last, "boot_n": self._n_boot,
                    "turn_n": self._n_turn,
                    "turn_t": self._turn_ev[0] if self._turn_ev else None,
                    "turn": self._turn_ev[1] if self._turn_ev else None,
                    "why": self._pause_why, "err": _hex(self._sta.get("err_hex")), "loc": self._sta.get("loc"),
                    "pose": (self._pose["x_mm"], self._pose["y_mm"], self._pose["t"]) if self._pose else None,
                    "th_mrad": self._pose["th_mrad"] if self._pose else None,
                    "still_since": self._still_since, "v_dat": self._v_dat, "vmax": self._vmax, "gt": dict(self._gt), "tay_w": self._tay_w,
                    "han_n": self._n_han, "han": self._han_ev, "meta_n": self._n_meta,
                    "fix_t": self._fix_last[0] if self._fix_last else None,
                    "fix_kind": self._fix_last[1] if self._fix_last else None,
                    "fix_seq": self._fix_last[2] if self._fix_last else None}

    def _mau_tu(self, n):
        """{n: số thứ tự mẫu cuối, m: các mẫu sau số `n`} – mỗi tab tự nhớ số của mình nên không tab nào mất mẫu của tab khác."""
        thieu = MAU_DAU if n is None or n > self._n_mau else self._n_mau - n
        return {"n": self._n_mau, "p": self._phien, "m": list(self._mau)[-thieu:] if thieu else []}

    def cho_mau(self, n, han_s):
        """NGỦ tới khi có mẫu $ODO sau mẫu thứ `n` mà vị trí đã đổi, trả ngay {n, p, m, tuoi (ms) của mẫu cuối}; quá `han_s` -> None.
        Xe đứng yên thì không trả: mẫu lúc đó đi theo gói đầy đủ, và đi kèm mẫu đầu tiên khi xe bắt đầu chạy."""
        with self._co_mau:
            if not self._co_mau.wait_for(lambda: self._n_doi > n, max(0.0, han_s)):
                return None
            return dict(self._mau_tu(n), tuoi=round((self._clock() - self._pose["t"]) * 1000, 1) if self._pose else 0)

    def snapshot(self, trail_s=20.0, link=None, mau=None):
        """Ảnh chụp JSON-hoá được. `mau` = số thứ tự mẫu $ODO tab này đã có (None = tab mới). `trail_s` = số giây vệt muốn lấy; `link` = dict của lớp đọc."""
        now = self._clock()
        trail_s = max(0.0, min(float(trail_s), TRAIL_MAX_S))
        with self._lk:
            cut = now - trail_s
            trail = [[round(x, 1), round(y, 1)] + ([1] if moi else []) for (t, x, y, moi) in self._trail if t >= cut]
            pose = dict(self._pose) if self._pose else None
            if pose:
                pose["age_s"] = round(now - pose.pop("t"), 3)
            sta = dict(self._sta)
            if "t" in sta:
                sta["age_s"] = round(now - sta.pop("t"), 3)
            batt = dict(self._batt)
            if "t" in batt:
                batt["age_s"] = round(now - batt.pop("t"), 3)
            return {
                "t_wall": time.time(),
                "pose": pose,
                "mau": self._mau_tu(mau),
                "trail": trail,
                "trail_s": trail_s,
                "sta": sta,
                "pause_why": self._pause_why,
                "phase": self._phase,
                "batt": batt,
                "target": _age(self._target, now),
                "goal": _age(self._goal, now),
                "done": _age(self._done, now),
                "boot": _age(self._boot, now),
                "room": _age(dict(self._room), now) if self._room else None,
                "nodes": list(self._nodes),
                "fixes": [_age(f, now) for f in self._fixes],
                "events": [{"text": e["text"], "bad": e["bad"], "age_s": round(now - e["t"], 2)}
                           for e in reversed(self._events)],
                "tof": {"fail_age_s": round(now - self._tof_fail_t, 1) if self._tof_fail_t else None,
                        "mm": None, "ghi_chu": "ToF không có trong khung tự phát ($SNS chưa hiện thực)"},
                "frame_age_s": round(now - self._t_frame, 3) if self._t_frame else None,
                "n_frames": self._n_frames,
                "n_bad_cs": self._n_bad_cs,
                "link": link or {},
            }


def _age(d, now):
    if not d:
        return None
    out = dict(d)
    if "t" in out:
        out["age_s"] = round(now - out.pop("t"), 2)
    return out


def _hex(v):
    try:
        return int(v, 16)
    except (TypeError, ValueError):
        return 0


def _mm(v):
    return "—" if v is None else f"{v:.0f}"


def _deg(mrad):
    return "?" if mrad is None else f"{math.degrees(mrad / 1000.0):+.1f}"


PIN_CHU = {"LOWBAT": "1S yếu", "BATT_CRIT": "PIN 1S CẠN", "BAT3S_LOW": "3S yếu", "BAT3S_CRIT": "PIN 3S CẠN"}


def _evt_text(fr):
    """Chữ ngắn tiếng Việt cho 1 sự kiện $EVT."""
    c = fr.get("code")
    if c == "NODE":
        return f"NODE {fr.get('idx')} ô ({fr.get('i')};{fr.get('j')}) sai {_mm(fr.get('err_mm'))} mm"
    if c == "PATH_DONE":
        return (f"VỀ ĐÍCH x {_mm(fr.get('x_mm'))} y {_mm(fr.get('y_mm'))} mm, "
                f"sai {_mm(fr.get('err_mm'))} mm")
    if c == "TURN_DONE":
        return (f"QUAY XONG yêu cầu {_deg(fr.get('req_mrad'))}° thực {_deg(fr.get('act_mrad'))}° "
                f"sai {_deg(fr.get('err_mrad'))}°")
    if c == "JOG":
        ten = {"F": "tới", "B": "lùi", "L": "xoay trái", "R": "xoay phải"}.get(fr.get("huong"), fr.get("huong"))
        return f"LÁI TAY {ten}: {'thả nút' if fr.get('ket') == 'OK' else 'dừng vì ' + str(fr.get('ket'))}, {_mm(fr.get('mm'))} mm, {_deg(fr.get('mrad'))}°"
    if c == "EXIT":
        ket = "ĐÃ RA" if fr.get("ket") == "OK" else f"DỪNG vì {fr.get('ket')}"
        return f"RA KHỎI BIÊN: {ket}, đã đi {_mm(fr.get('mm'))} mm, lệch hướng {_deg(fr.get('lech_mrad'))}°"
    if c == "POSE_FIX":
        return (f"POSE_FIX {fr.get('fix_kind')} dx {_mm(fr.get('dx_mm'))} dy {_mm(fr.get('dy_mm'))} mm "
                f"dθ {_mm(fr.get('dth_mrad'))} mrad")
    if c == "POSE_JUMP":
        return (f"POSE_JUMP lần {fr.get('n')}: dx {_mm(fr.get('dx_mm'))} dy {_mm(fr.get('dy_mm'))} mm")
    if c == "PAUSE":
        return f"PAUSE vì {fr.get('why')} (node {fr.get('path_idx')})"
    if c == "LIMIT":
        goc = vat_tu_dong.goc_can(fr.get("side"), fr.get("dir"))
        return f"CẢN VA CHẠM {fr.get('side')}" + (f" – {goc}" if goc else "")
    if c == "TOF_FAIL":
        return "ToF mất cảm biến"
    if c in PIN_CHU:
        return PIN_CHU[c] + (f" ({fr['mv']} mV)" if fr.get("mv") is not None else "")
    if c == "PI_LOST":
        return "ESP báo MẤT Pi"
    if c == "PI_BACK":
        return f"Pi trở lại (mất {fr.get('lost_s')} s)"
    if c == "SCAN_START":
        return "SCAN: bắt đầu"
    if c == "SCAN_DUNG":
        return f"SCAN DỪNG vòng {fr.get('vong')} điểm {fr.get('diem')} hướng {fr.get('huong_deg')}°"
    if c == "SCAN_DI":
        return "SCAN: đi tiếp"
    if c == "SCAN_SKIP":
        return f"SCAN BỎ vòng {fr.get('vong')} điểm {fr.get('diem')} hướng {fr.get('huong_deg')}° ({fr.get('why')})"
    if c in ("SCAN_PAUSE", "SCAN_STOP", "SCAN_ABORT"):
        return f"{c.replace('_', ' ')}: {fr.get('why')}"
    if c in ("SCAN_GO", "SCAN_DONE"):
        return c.replace("_", " ")
    return f"EVT {c} {' '.join(str(v) for v in fr.get('args', []))}".strip()
