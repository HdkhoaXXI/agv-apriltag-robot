# -*- coding: utf-8 -*-
"""ĐƯỜNG GHI DUY NHẤT của pi_map tới ``~/agv_link/esp.sock`` (Pha 2, người dùng duyệt 2026-12-03).

- Chỉ 7 lệnh: ``GOTO``, ``GO``, ``PAUSE``, ``STOP``, ``TURN`` (bản 1.5.0, lộ trình và nút "Xoay" dùng) và ``SCAN`` (bản 2.3.0, người dùng
  yêu cầu 2026-12-18: CHỈ ``SCAN START`` / ``SCAN STOP``, chỉ do nút SCAN / TAGOK gửi; chỉ firmware QUÉT TAG hiểu, firmware thường
  trả NAK UNK). Tên khác (hoặc tham số sai) bị từ chối NGAY trong module: không nối socket, không ghi byte nào.
- ``EXIT`` (thử nghiệm, người dùng duyệt 2026-12-26): không tham số, chỉ do nút "Ra khỏi biên" gửi sau hộp xác nhận; chỉ firmware
  1.8.3-bien trở lên hiểu, bản cũ trả NAK UNK.
- ``GOTO`` chỉ nhận đúng TÂM của 54 ô lập đường được (= ``gridPlanOk`` của firmware).
- ``TURN`` chỉ nhận một số nguyên mrad trong ±``TURN_MAX_MRAD`` (= ±180°, + = ngược chiều kim đồng hồ).
- Mỗi lệnh một kết nối riêng (kết nối thứ hai, tách khỏi lớp đọc ``esp_listen``), gửi ĐÚNG MỘT khung,
  chờ ACK / NAK đúng ``seq`` + tên lệnh rồi đóng. Không bao giờ tự gửi lại.
- ``seq`` 0..59999 (60000..65535 là của agv-link), bắt đầu NGẪU NHIÊN: ESP bỏ qua lệnh trùng
  (seq, lệnh) trong 8 lệnh gần nhất, nên pi_map khởi động lại mà đếm lại từ 0 thì lệnh có thể
  được ACK mà không chạy.

- Ngoại lệ NGOÀI khung giao thức (người dùng yêu cầu 2026-12-04, khối "Vị trí thực tế"): ``set_pose`` gửi đúng
  một dòng chữ ``pose <x_mm> <y_mm> <do>`` – y như gõ trong Agvterm – với ba số đã kiểm. KHÔNG phải ``$POSE``,
  không có đường gửi chữ tự do. Không có ACK: xác nhận bằng dòng ``$LOG pose x …`` cùng số.
- Ngoại lệ thứ hai (người dùng duyệt 2026-12-24, ô "Tốc độ"): ``set_v`` gửi đúng một dòng chữ ``v <mm/s>``, xác nhận bằng
  ``$LOG v <số> mm/s``. ESP tự kẹp về ``vmax`` của nó; ``info`` mang số xe đang dùng thật.

Danh sách trắng này chỉ chặn đường đi qua web: agv-link không lọc lệnh.
"""
from __future__ import annotations

import math
import os
import random
import re
import socket
import threading
import time

import esp_frames  # noqa: F401  (thêm pi_link vào sys.path)
from agvlink import protocol
from esp_listen import LineSplitter

COMMANDS = ("GOTO", "GO", "PAUSE", "STOP", "TURN", "SCAN", "EXIT")
SCAN_ARGS = ("START", "STOP")
TURN_MAX_MRAD = 3142           # = config.h
SEQ_MOD = 60000
ACK_TIMEOUT_S = 1.0
POSE_XY_MAX_MM = 2000          # sàn của giới hạn pose (gõ nhầm); phòng lớn hơn thì theo khung phòng
POSE_X_MAX, POSE_Y_MAX = POSE_XY_MAX_MM, POSE_XY_MAX_MM      # đổi bằng set_room(), không bao giờ hẹp đi
V_MIN_MM_S = 40                # = MOVE_V_MIN_MM_S của config.h (tests/test_toc_do.py kiểm)
V_MAX_MM_S = 400               # = VMAX_MAX_MM_S: hàng rào cứng; trần đang dùng (vmax) do `ctl_lotrinh.dat_v` kiểm
V_BUOC = 10
_LOG_V = re.compile(r"v (\d+) mm/s")
_LOG_POSE = re.compile(r"pose x (-?\d+) y (-?\d+) mm th (-?[\d.]+) do;")

# Bản đồ chính thức (khớp config.h / maps/default.json – tests/test_esp_ctl.py kiểm)
X0_MM, Y0_MM, CELL_MM = -1510, -1000, 250
QUAY_MM = 350                  # MAP_TURN_CLEAR_MM: tâm ô phải cách mép khung bao ít nhất bấy nhiêu
BAO_FW = {"x_min_mm": -1510, "x_max_mm": 1355, "y_min_mm": -1000, "y_max_mm": 1200}

# PHÒNG NẠP KÈM (bản 1.6.0): khung bao có thể khác bản đồ chính thức, nhưng GỐC LƯỚI vẫn là
# (X0_MM, Y0_MM) – `tuong_phong.check_khung` đòi mép nhỏ nhất đúng bội 250 của gốc này, nên chỉ số ô và
# tâm ô của pi_map trùng khít với firmware. Danh sách trắng `CENTERS` nằm TRONG module ghi này và chỉ
# được đổi bằng `set_room()` (máy chủ pi_map gọi theo "bản đồ đang dùng") – không có đường nào khác.
I_MIN, I_MAX, J_MIN, J_MAX = 1, 9, 1, 6
CENTERS = frozenset()


def _o_cua_bao(bao):
    """Phạm vi chỉ số ô có tâm cách cả 4 mép khung bao >= QUAY_MM (= gridPlanOk của firmware, phần tường)."""
    ra = []
    for truc, g in (("x", X0_MM), ("y", Y0_MM)):
        lo, hi = bao[truc + "_min_mm"], bao[truc + "_max_mm"]
        n = (hi - lo) // CELL_MM
        i0 = (lo - g) // CELL_MM
        ds = [i for i in range(i0, i0 + n) if lo + QUAY_MM <= g + CELL_MM * i + CELL_MM // 2 <= hi - QUAY_MM]
        ra += [min(ds), max(ds)] if ds else [1, 0]
    return tuple(ra)


def set_room(bao=None):
    """Đặt khung bao của phòng đang dùng -> dựng lại danh sách trắng ô cho `GOTO`. None = bản đồ chính thức."""
    global I_MIN, I_MAX, J_MIN, J_MAX, CENTERS, POSE_X_MAX, POSE_Y_MAX
    b = bao or BAO_FW
    POSE_X_MAX = max(POSE_XY_MAX_MM, abs(b["x_min_mm"]), abs(b["x_max_mm"]))
    POSE_Y_MAX = max(POSE_XY_MAX_MM, abs(b["y_min_mm"]), abs(b["y_max_mm"]))
    I_MIN, I_MAX, J_MIN, J_MAX = _o_cua_bao(b)
    CENTERS = frozenset(cell_center(i, j) for i in range(I_MIN, I_MAX + 1)
                        for j in range(J_MIN, J_MAX + 1))
    return CENTERS


def cell_center(i, j):
    """Tâm ô (i, j) theo mm, hoặc None nếu ô không nằm trong phạm vi lập đường của phòng đang dùng."""
    if type(i) is not int or type(j) is not int or not (I_MIN <= i <= I_MAX and J_MIN <= j <= J_MAX):
        return None
    return (X0_MM + CELL_MM * i + CELL_MM // 2, Y0_MM + CELL_MM * j + CELL_MM // 2)


set_room()


def _args_ok(name, args):
    if name not in COMMANDS:
        return False
    if name == "GOTO":
        return len(args) == 2 and all(type(a) is int for a in args) and tuple(args) in CENTERS
    if name == "TURN":
        return len(args) == 1 and type(args[0]) is int and -TURN_MAX_MRAD <= args[0] <= TURN_MAX_MRAD
    if name == "SCAN":
        return len(args) == 1 and args[0] in SCAN_ARGS
    return not args


def pose_line(x_mm, y_mm, th_deg):
    """b"pose x y th\n" (như Agvterm gửi), hoặc None nếu số không hợp lệ."""
    if type(x_mm) is not int or type(y_mm) is not int or type(th_deg) not in (int, float):
        return None
    if not (abs(x_mm) <= POSE_X_MAX and abs(y_mm) <= POSE_Y_MAX and math.isfinite(th_deg)
            and abs(th_deg) <= 180):
        return None
    return b"pose %d %d %.1f\n" % (x_mm, y_mm, th_deg)


def v_line(mm_s):
    """b"v 140\n" (như Agvterm gửi), hoặc None nếu không phải số nguyên bội 10 trong 40…400."""
    if type(mm_s) is not int or not V_MIN_MM_S <= mm_s <= V_MAX_MM_S or mm_s % V_BUOC:
        return None
    return b"v %d\n" % mm_s


def _result(ok, ma_loi, info="", seq=None, da_gui=False):
    """`da_gui` = byte có thể đã tới ESP (hết giờ chờ KHÔNG có nghĩa là lệnh không chạy)."""
    return {"ok": ok, "ma_loi": ma_loi, "info": info, "seq": seq, "da_gui": da_gui}


class EspCtl:
    """`path` bắt buộc truyền vào (test dùng socket giả trong thư mục tạm)."""

    def __init__(self, path, timeout_s=ACK_TIMEOUT_S, seq0=None):
        self.path = os.fspath(path)
        self.timeout_s = timeout_s
        self._seq = random.randrange(SEQ_MOD) if seq0 is None else seq0 % SEQ_MOD
        self._lk = threading.Lock()

    def _next_seq(self):
        with self._lk:
            s = self._seq
            self._seq = (s + 1) % SEQ_MOD
            return s

    def command(self, name, *args):
        """Gửi 1 lệnh → {ok, ma_loi, info, seq, da_gui}. Không ném lỗi mạng."""
        if not _args_ok(name, args):
            return _result(False, "CAM", "lenh ngoai danh sach cho phep")
        seq = self._next_seq()
        return self._gui(protocol.build(name, seq, *args), seq, lambda s: self._wait(s, name, seq))

    def set_pose(self, x_mm, y_mm, th_deg):
        """Đặt pose tay (lệnh chữ `pose`, người gọi đã kiểm trạng thái xe). Cùng dạng kết quả với `command`."""
        line = pose_line(x_mm, y_mm, th_deg)
        if line is None:
            return _result(False, "CAM", "so pose khong hop le")
        return self._gui(line, None, lambda s: self._cho_pose(s, x_mm, y_mm, th_deg))

    def set_v(self, mm_s):
        """Đặt tốc độ chạy (lệnh chữ `v`, chỉ trong RAM của ESP). `mm_s` của kết quả = số xe báo đang dùng (có thể đã bị kẹp)."""
        line = v_line(mm_s)
        if line is None:
            return _result(False, "CAM", "toc do khong hop le")
        return self._gui(line, None, self._cho_v)

    def _gui(self, data, seq, cho):
        """Một kết nối, đúng MỘT lần ghi, rồi chờ trả lời bằng `cho(socket)`."""
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sent = False
        try:
            s.settimeout(self.timeout_s)
            try:
                s.connect(self.path)
            except OSError as e:
                return _result(False, "KHONG_NOI", f"{type(e).__name__}: {e}", seq)
            try:
                sent = True
                s.sendall(data)
                return cho(s)
            except OSError as e:
                return _result(False, "LOI_SOCKET", f"{type(e).__name__}: {e}", seq, sent)
        finally:
            s.close()

    def _cho_log(self, s, xet, ten):
        """Chờ dòng $LOG mà `xet(chữ)` trả về một kết quả."""
        end = time.monotonic() + self.timeout_s
        sp = LineSplitter()
        while True:
            left = end - time.monotonic()
            if left <= 0:
                break
            s.settimeout(left)
            try:
                data = s.recv(4096)
            except socket.timeout:
                break
            if not data:
                return _result(False, "LOI_SOCKET", "esp.sock da dong", None, True)
            for line in sp.feed(data):
                res, f = protocol.parse(line)
                if res != protocol.OK or len(f) < 3 or f[0] != "LOG":
                    continue
                kq = xet(",".join(f[2:]))
                if kq is not None:
                    return kq
        return _result(False, "TIMEOUT", f"khong thay $LOG {ten} xac nhan", None, True)

    def _cho_pose(self, s, x_mm, y_mm, th_deg):
        def xet(text):
            if text.startswith("dang RUN"):
                return _result(False, "STATE", text, None, True)
            m = _LOG_POSE.match(text)
            if m and abs(int(m[1]) - x_mm) <= 1 and abs(int(m[2]) - y_mm) <= 1 \
                    and abs((float(m[3]) - th_deg + 180) % 360 - 180) <= 0.2:
                return _result(True, "", text, None, True)
            return None
        return self._cho_log(s, xet, "pose")

    def _cho_v(self, s):
        def xet(text):
            m = _LOG_V.match(text)                       # dòng "v 250 > toi da …" (bị kẹp) không khớp; dòng sau mới là số dùng
            return dict(_result(True, "", text, None, True), mm_s=int(m[1])) if m else None
        return self._cho_log(s, xet, "v")

    def _wait(self, s, name, seq):
        end = time.monotonic() + self.timeout_s
        sp = LineSplitter()
        while True:
            left = end - time.monotonic()
            if left <= 0:
                break
            s.settimeout(left)
            try:
                data = s.recv(4096)
            except socket.timeout:
                break
            if not data:
                return _result(False, "LOI_SOCKET", "esp.sock da dong", seq, True)
            for line in sp.feed(data):
                res, f = protocol.parse(line)
                if res == protocol.OK and len(f) >= 3 and f[0] in ("ACK", "NAK") and f[1] == str(seq) \
                        and f[2] == name:
                    rest = ",".join(f[3:])
                    if f[0] == "ACK":
                        return _result(True, "", rest, seq, True)
                    return _result(False, rest or "NAK", "", seq, True)
        return _result(False, "TIMEOUT", "khong thay ACK / NAK", seq, True)
