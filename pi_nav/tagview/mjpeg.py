# -*- coding: utf-8 -*-
"""Đọc luồng MJPEG của camlive (http://127.0.0.1:8081/stream.mjpg) – chỉ là MỘT client HTTP.
Không mở /dev/video, không gọi API bật / tắt / đổi cấu hình của camlive."""
import threading
import time
import urllib.error
import urllib.request

import prof

MAX_BUF = 4 * 1024 * 1024        # khung hỏng / luồng rác: bỏ bộ đệm khi vượt mức này
SOI, EOI = b"\xff\xd8", b"\xff\xd9"


class MjpegParser:
    """Tách khung JPEG từ luồng multipart/x-mixed-replace. Ưu tiên Content-Length của từng phần (camlive có gửi);
    thiếu thì tìm SOI..EOI. feed(bytes) -> danh sách khung JPEG (bytes) hoàn chỉnh."""

    def __init__(self):
        self.buf = b""
        self.dropped = 0

    def feed(self, data):
        self.buf += data
        out = []
        while True:
            fr = self._one()
            if fr is None:
                break
            out.append(fr)
        if len(self.buf) > MAX_BUF:
            self.buf = b""
            self.dropped += 1
        return out

    def _one(self):
        b = self.buf
        hdr_end = b.find(b"\r\n\r\n")
        soi = b.find(SOI)
        if hdr_end >= 0 and (soi < 0 or hdr_end < soi):
            length = None
            for ln in b[:hdr_end].split(b"\r\n"):
                k, _, v = ln.partition(b":")
                if k.strip().lower() == b"content-length":
                    try:
                        length = int(v.strip())
                    except ValueError:
                        length = None
            start = hdr_end + 4
            if length is not None:
                if len(b) < start + length:
                    return None
                fr = b[start:start + length]
                self.buf = b[start + length:]
                if fr.startswith(SOI):
                    return fr
                self.dropped += 1
                return self._one()
            self.buf = b[start:]            # phần không có Content-Length -> tìm SOI..EOI
            return self._one()
        if soi < 0:
            return None                     # chờ thêm dữ liệu (header chưa đủ / SOI chưa tới); MAX_BUF chặn rác
        eoi = b.find(EOI, soi + 2)
        if eoi < 0:
            if soi > 0:
                self.buf = b[soi:]
            return None
        fr = b[soi:eoi + 2]
        self.buf = b[eoi + 2:]
        return fr


class MjpegReader:
    """Luồng nền: nối stream.mjpg, giữ khung MỚI NHẤT. Chỉ nối khi `active()` trả True (có người xem trang) –
    không có ai xem thì ngắt kết nối để camlive bớt 1 client.

    `lock` là một `threading.Condition`: mỗi khung mới đều `notify_all`, nên người tiêu thụ chờ bằng
    `wait_new()` (ngủ thật, KHÔNG vòng bận) thay vì ngủ theo chu kỳ cố định."""

    def __init__(self, url, active=lambda: True, timeout=5.0):
        self.url = url
        self.active = active
        self.timeout = timeout
        self.lock = threading.Condition()
        self.jpeg = None
        self.seq = 0
        self.t_frame = 0.0
        self.error = ""
        self.connected = False
        self.stop = threading.Event()
        self.th = threading.Thread(target=self._run, daemon=True)

    def start(self):
        self.th.start()
        return self

    def latest(self):
        with self.lock:
            return self.jpeg, self.seq, self.t_frame

    def wait_new(self, last_seq, timeout=0.5):
        """Chờ tới khi có khung mới hơn `last_seq` (hoặc hết `timeout`) -> (jpeg, seq, t_frame).
        Dùng Condition nên luồng ngủ thật; không có khung mới thì trả về khung cũ, người gọi tự xử lý."""
        with self.lock:
            if self.seq == last_seq:
                self.lock.wait(timeout)
            return self.jpeg, self.seq, self.t_frame

    def _run(self):
        while not self.stop.is_set():
            if not self.active():
                time.sleep(0.3)
                continue
            try:
                req = urllib.request.Request(self.url, headers={"User-Agent": "agv-tagview"})
                with urllib.request.urlopen(req, timeout=self.timeout) as r:
                    self.connected, self.error = True, ""
                    p = MjpegParser()
                    while not self.stop.is_set() and self.active():
                        data = r.read1(65536) if hasattr(r, "read1") else r.read(16384)
                        if not data:
                            raise OSError("camlive dong luong (camera dang tat? camlive ban moi tu bat "
                                          "khi co client goi luong, cho vai giay roi thu lai)")
                        _t = prof.bat()
                        frames = p.feed(data)
                        prof.ghi("R.tach_khung", _t)
                        if frames:
                            prof.dem("R.khung_nhan", len(frames))
                            with self.lock:
                                self.jpeg = frames[-1]
                                self.seq += 1
                                self.t_frame = time.monotonic()
                                self.lock.notify_all()
            except urllib.error.HTTPError as e:   # camlive từ chối mở luồng: lấy luôn lý do trong thân trả lời
                try:
                    why = e.read().decode("utf-8", "replace").strip()[:200]
                except Exception:                 # noqa: BLE001 – đọc thân lỗi là việc phụ
                    why = ""
                self.error = f"camlive HTTP {e.code}" + (f": {why}" if why else "")
            except Exception as e:          # noqa: BLE001 – mọi lỗi mạng: báo lên trang, thử lại sau 2 s
                self.error = f"{type(e).__name__}: {e}"
            self.connected = False
            if not self.stop.is_set():
                time.sleep(2.0 if self.error else 0.3)
