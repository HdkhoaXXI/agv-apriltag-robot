# -*- coding: utf-8 -*-
"""Lớp đọc ``~/agv_link/esp.sock`` – **CHỈ NGHE, TUYỆT ĐỐI KHÔNG GHI** (người dùng duyệt 2026-11-22).

Hàng rào ba lớp (test: `pi_map/tests/test_esp_listen.py`, `tests/test_no_write.py`):

1. `_ReadOnlySock` **không giữ đối tượng socket nào**: ngay khi nối xong nó `detach()` lấy
   fd thô và chỉ mở ra `recv` (bọc `select` + `os.read`) / `close` / `fileno`. Không có hàm
   ghi, và cũng không còn socket nào để lấy `send` ra dùng (kể cả qua biến riêng).
2. KHÔNG `shutdown(SHUT_WR)` (sửa 2026-11-23, lần đầu chạy với ESP thật): agv-link coi
   `recv() == b""` là "client đã rời" và ĐÓNG ngay kết nối (`pi_link/agvlink/endpoints.py`,
   `handle_readable` → `_drop`), nên nửa đường ghi đóng = cứ 2 s bị đá ra một lần, web chỉ
   nhận được 1–2 dòng. Nay giữ kết nối mở hoàn toàn và không bao giờ ghi.
3. Test quét mã: trong `esp_listen.py` không được có `send` / `sendall` / `write` / `PING`;
   test chạy: máy chủ giả (bắt chước agv-link, đóng khi đọc được EOF) đếm byte nhận = 0 và
   client phải ở lại nhận khung liên tục.

Mất socket (agv-link dừng, ESP mất link): tự nối lại mỗi `RECONNECT_S` = 2 s, trang hiện
"MẤT LIÊN KẾT" nhờ `link()["connected"] = False` – không treo.

Chế độ giả lập (`Agvmap sim`): nguồn dòng là `sim_source.sim_lines()`, đi qua **đúng** lớp phân tích
và lớp trạng thái như khung thật, không nối socket nào.
"""
from __future__ import annotations

import os
import select
import socket
import threading
import time

import esp_frames

SOCK_PATH = os.path.join(os.path.expanduser("~"), "agv_link", "esp.sock")
RECONNECT_S = 2.0          # yêu cầu: tự nối lại mỗi 2 s
RECV_N = 4096
MAX_LINE = 512             # dòng dài hơn (rác) thì cắt, như Hub của agv-link


class _ReadOnlySock:
    """Bọc fd thô: CHỈ cho đọc. Không giữ socket, không có hàm ghi – hàng rào lớp 1.

    Hết `timeout` mà chưa có byte nào → `socket.timeout` (giống `socket.recv` có timeout),
    để vòng `_pump` vẫn kiểm tra cờ dừng được. `recv` trả `b""` khi đầu kia ĐÓNG THẬT.
    """

    __slots__ = ("_fd", "_to")

    def __init__(self, fd, timeout=0.5):
        self._fd = fd
        self._to = timeout

    def settimeout(self, t):
        self._to = t

    def recv(self, n):
        r, _, _ = select.select([self._fd], [], [], self._to)
        if not r:
            raise socket.timeout("het thoi gian cho")
        return os.read(self._fd, n)

    def fileno(self):
        return self._fd

    def close(self):
        if self._fd is None:
            return
        try:
            os.close(self._fd)
        except OSError:
            pass
        self._fd = None


def open_read_only(path, timeout=1.0):
    """Nối tới socket AF_UNIX rồi `detach()` – chỉ còn fd thô để ĐỌC (hàng rào lớp 2).

    KHÔNG `shutdown(SHUT_WR)`: agv-link hiểu EOF là "client rời" và đóng kết nối ngay.
    Giữ kết nối mở; không ghi byte nào vì lớp bọc không có đường ghi.
    """
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        s.settimeout(timeout)
        s.connect(path)
        fd = s.detach()                      # từ nay KHÔNG còn đối tượng socket nào
    except BaseException:
        s.close()
        raise
    try:
        os.set_blocking(fd, True)            # detach có thể giữ cờ non-blocking của timeout
        return _ReadOnlySock(fd)
    except BaseException:
        os.close(fd)
        raise


class LineSplitter:
    """Gom byte thành dòng (giống `_LineBuf` của agv-link)."""

    def __init__(self):
        self.buf = b""

    def feed(self, data):
        self.buf += data
        out = []
        while True:
            i = self.buf.find(b"\n")
            if i < 0:
                break
            out.append(self.buf[:i])
            self.buf = self.buf[i + 1:]
        if len(self.buf) > MAX_LINE:
            out.append(self.buf)
            self.buf = b""
        return out


class EspListener:
    """Luồng nền: đọc esp.sock → `esp_frames.parse_line` → `LiveState.apply`.

    `path` = đường socket (test dùng thư mục tạm). `sim` = hàm sinh dòng giả lập; khi có `sim`
    thì KHÔNG nối socket nào.
    """

    def __init__(self, state, path=SOCK_PATH, sim=None, reconnect_s=RECONNECT_S, clock=time.monotonic):
        self.state = state
        self.path = path
        self.sim = sim
        self.reconnect_s = reconnect_s
        self._clock = clock
        self._stop = threading.Event()
        self._th = None
        self._lk = threading.Lock()
        self._link = {"mode": "sim" if sim else "socket", "path": None if sim else path,
                      "connected": False, "since_s": None, "reconnects": 0, "loi": "",
                      "n_lines": 0}

    # ---------- vòng đời ----------
    def start(self):
        if self._th is not None:
            return self
        self._th = threading.Thread(target=self._run, name="esp-listen", daemon=True)
        self._th.start()
        return self

    def stop(self, join_s=2.0):
        self._stop.set()
        if self._th is not None:
            self._th.join(join_s)
            self._th = None

    def link(self):
        with self._lk:
            d = dict(self._link)
        if d["since_s"] is not None:
            d["since_s"] = round(self._clock() - d["since_s"], 1)
        return d

    def _set(self, **kw):
        with self._lk:
            self._link.update(kw)

    # ---------- vòng đọc ----------
    def _run(self):
        if self.sim is not None:
            self._run_sim()
            return
        while not self._stop.is_set():
            sock = None
            try:
                sock = open_read_only(self.path)
            except OSError as e:
                self._set(connected=False, since_s=None, loi=f"{type(e).__name__}: {e}")
                self._stop.wait(self.reconnect_s)
                continue
            with self._lk:
                self._link.update(connected=True, since_s=self._clock(), loi="")
                self._link["reconnects"] += 1
            self._pump(sock)
            sock.close()
            self.state.clear_room()
            self._set(connected=False, since_s=None)
            if not self._stop.is_set():
                self._stop.wait(self.reconnect_s)

    def _pump(self, sock):
        """Đọc tới khi socket đóng / lỗi. Mỗi dòng: phân tích rồi nạp vào trạng thái."""
        sp = LineSplitter()
        sock.settimeout(0.5)
        while not self._stop.is_set():
            try:
                data = sock.recv(RECV_N)
            except socket.timeout:
                continue
            except OSError as e:
                self._set(loi=f"{type(e).__name__}: {e}")
                return
            if not data:                      # agv-link đóng (dịch vụ dừng)
                self._set(loi="esp.sock da dong")
                return
            for line in sp.feed(data):
                self._feed_line(line)

    def _feed_line(self, line):
        self.state.apply(esp_frames.parse_line(line))
        with self._lk:
            self._link["n_lines"] += 1

    # ---------- giả lập ----------
    def _run_sim(self):
        self._set(connected=True, since_s=self._clock())
        for line, wait_s in self.sim():
            if self._stop.is_set():
                return
            if line:
                self._feed_line(line)
            if wait_s:
                self._stop.wait(wait_s)
        self._set(connected=False, since_s=None, loi="nguon gia lap da het")
