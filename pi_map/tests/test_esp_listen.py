# -*- coding: utf-8 -*-
"""Test lớp đọc socket (`esp_listen.EspListener`) bằng SOCKET GIẢ trong thư mục tạm.

KHÔNG BAO GIỜ nối `~/agv_link/esp.sock` thật (hàng rào `nohw` của gói test chặn sẵn).
Ba việc được khẳng định:
  1. đọc được khung → trạng thái cập nhật;
  2. **KHÔNG GHI BYTE NÀO** vào socket (máy chủ giả đếm byte nhận = 0; lớp bọc không giữ socket);
  3. mất socket (máy chủ dừng) → tự nối lại, trang biết "MẤT LIÊN KẾT" rồi UP lại;
  4. HỒI QUY 2026-11-23: máy chủ giả bắt chước agv-link – đọc được EOF là ĐÓNG client ngay
     (`endpoints.py: recv() == b"" -> _drop`). Vì pi_map không còn `shutdown(SHUT_WR)`,
     client phải Ở LẠI và nhận khung liên tục ≥ 5 s, chỉ 1 lần nối.
"""
import os
import socket
import sys
import tempfile
import threading
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), "pi_link"))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), "pi_nav", "tests"))

import esp_listen
import live_state
import nohw
from agvlink import protocol

nohw.install()


class FakeEsp:
    """Máy chủ AF_UNIX giả (đứng chỗ agv-link): phát dòng cho client, ĐẾM byte client gửi lên.

    Bắt chước ĐÚNG agv-link: `recv()` trả `b""` (client đóng nửa đường ghi) → coi là
    "client roi" và ĐÓNG kết nối ngay – đây là bẫy đã làm web rớt mỗi 2 s ngày 23/11.
    """

    def __init__(self, path):
        self.path = path
        self.rx = bytearray()               # byte nhận từ client – PHẢI luôn rỗng
        self.n_conn = 0
        self.n_drop_eof = 0                 # số client bị đá vì đọc được EOF
        self._conns = []
        self._stop = threading.Event()
        self.srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.srv.bind(path)
        self.srv.listen(4)
        self.srv.settimeout(0.2)
        self._th = threading.Thread(target=self._run, daemon=True)
        self._th.start()

    def _run(self):
        while not self._stop.is_set():
            try:
                c, _ = self.srv.accept()
            except (socket.timeout, OSError):
                continue
            c.settimeout(0.1)
            self.n_conn += 1
            self._conns.append(c)
            threading.Thread(target=self._drain, args=(c,), daemon=True).start()

    def _drain(self, c):
        while not self._stop.is_set():
            try:
                d = c.recv(4096)
            except socket.timeout:
                continue
            except OSError:
                return
            if not d:                       # EOF: agv-link coi client da roi -> dong luon
                self.n_drop_eof += 1
                try:
                    if c in self._conns:
                        self._conns.remove(c)
                    c.close()
                except OSError:
                    pass
                return
            self.rx += d

    def send_frame(self, cmd, *f):
        self.send_raw(protocol.build(cmd, *f))

    def send_raw(self, data):
        for c in list(self._conns):
            try:
                c.sendall(data)
            except OSError:
                pass

    def close(self):
        self._stop.set()
        for c in self._conns:
            try:
                c.close()
            except OSError:
                pass
        self._conns = []
        try:
            self.srv.close()
        except OSError:
            pass
        try:
            os.unlink(self.path)
        except OSError:
            pass


def wait_until(fn, timeout=5.0, step=0.02):
    t0 = time.monotonic()
    while time.monotonic() - t0 < timeout:
        if fn():
            return True
        time.sleep(step)
    return False


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="agvmap_test_")
        self.path = os.path.join(self.tmp, "esp_gia.sock")     # thư mục TẠM, không phải ~/agv_link
        nohw.check_path(self.path)                             # khẳng định: không phải đường thật
        self.st = live_state.LiveState()
        self.esp = None
        self.lis = None

    def tearDown(self):
        if self.lis:
            self.lis.stop()
        if self.esp:
            self.esp.close()
        for n in os.listdir(self.tmp):
            try:
                os.unlink(os.path.join(self.tmp, n))
            except OSError:
                pass
        os.rmdir(self.tmp)

    def start(self, server=True):
        if server:
            self.esp = FakeEsp(self.path)
        self.lis = esp_listen.EspListener(self.st, path=self.path, reconnect_s=0.1).start()
        if server:
            self.assertTrue(wait_until(lambda: self.lis.link()["connected"]))
            self.cho_may_chu_nhan()

    def cho_may_chu_nhan(self):
        """Client báo `connected` ngay khi `connect()` xong, máy chủ giả có thể CHƯA `accept()`:
        khung phát lúc đó rơi vào danh sách rỗng và mất (nguyên nhân test chập chờn, sửa 02/12/2026)."""
        self.assertTrue(wait_until(lambda: self.esp.n_conn >= 1 and len(self.esp._conns) >= 1),
                        "may chu gia chua nhan ket noi")


class TestDoc(Base):
    def test_doc_duoc_khung(self):
        self.start()
        self.esp.send_frame("ODO", 100, 250, -30, 1570, 120, 0)
        self.esp.send_frame("STA", 100, "RUN", 1, 4, 0, 0, 3)
        self.assertTrue(wait_until(lambda: self.st.snapshot()["pose"] is not None))
        s = self.st.snapshot()
        self.assertEqual((s["pose"]["x_mm"], s["pose"]["y_mm"]), (250.0, -30.0))
        self.assertTrue(wait_until(lambda: self.st.snapshot()["sta"].get("mode") == "RUN"))

    def test_khung_cat_lam_nhieu_goi(self):
        self.start()
        raw = protocol.build("ODO", 1, 10, 20, 0, 0, 0)
        self.esp.send_raw(raw[:5])
        time.sleep(0.05)
        self.esp.send_raw(raw[5:])
        self.assertTrue(wait_until(lambda: self.st.snapshot()["pose"] is not None))
        self.assertEqual(self.st.snapshot()["pose"]["x_mm"], 10.0)

    def test_dong_rac_khong_lam_dung_luong_doc(self):
        self.start()
        self.esp.send_raw(b"rst:0x1 (POWERON_RESET)\n" + b"x" * 700 + b"\n")
        self.esp.send_frame("ODO", 1, 7, 7, 0, 0, 0)
        self.assertTrue(wait_until(lambda: self.st.snapshot()["pose"] is not None))


class TestKhongGhi(Base):
    """Hàng rào CHỈ NGHE lúc chạy."""

    def test_khong_gui_byte_nao(self):
        self.start()
        for k in range(50):
            self.esp.send_frame("ODO", k, k, 0, 0, 0, 0)
        self.assertTrue(wait_until(lambda: self.st.snapshot()["n_frames"] >= 50))
        time.sleep(0.3)
        self.assertEqual(bytes(self.esp.rx), b"", "pi_map DA GHI vao esp.sock")

    def test_lop_boc_khong_giu_socket_nao(self):
        """Hàng rào lớp 2 (thay `SHUT_WR` bỏ ngày 23/11): chỉ còn fd thô, không có socket."""
        self.esp = FakeEsp(self.path)
        ro = esp_listen.open_read_only(self.path)
        try:
            self.assertEqual(set(esp_listen._ReadOnlySock.__slots__), {"_fd", "_to"})
            self.assertIsInstance(ro.fileno(), int)
            for v in vars(ro.__class__).values():
                self.assertNotIsInstance(v, socket.socket)
            self.assertFalse(any(isinstance(getattr(ro, n, None), socket.socket)
                                 for n in esp_listen._ReadOnlySock.__slots__))
        finally:
            ro.close()
        time.sleep(0.2)
        self.assertEqual(bytes(self.esp.rx), b"")
        # (EOF ở đây là do `ro.close()` ngay trên – đóng THẬT, không phải SHUT_WR.
        #  Kiểm tra "không đóng nửa đường ghi" nằm ở test dưới, khi kết nối còn mở.)

    def test_khong_dong_nua_duong_ghi(self):
        """Không `shutdown(SHUT_WR)`: agv-link không bao giờ thấy EOF nên không đá client."""
        self.start()
        for k in range(10):
            self.esp.send_frame("ODO", k, k, 0, 0, 0, 0)
        self.assertTrue(wait_until(lambda: self.st.snapshot()["n_frames"] >= 10))
        time.sleep(0.4)
        self.assertEqual(self.esp.n_drop_eof, 0)
        self.assertTrue(self.lis.link()["connected"])

    def test_lop_boc_khong_co_ham_ghi(self):
        for ten in ("send", "sendall", "write", "sendto", "makefile", "dup"):
            self.assertFalse(hasattr(esp_listen._ReadOnlySock, ten), ten)
        for ten in ("send", "sendall", "write", "gui"):
            self.assertFalse(hasattr(esp_listen.EspListener, ten), ten)


class TestOLai5Giay(Base):
    """HỒI QUY 23/11: với máy chủ giả bắt chước agv-link, client phải ở lại ≥ 5 s."""

    def test_nhan_khung_lien_tuc_5s_chi_1_lan_noi(self):
        self.start()
        n_conn0 = self.esp.n_conn
        n_rec0 = self.lis.link()["reconnects"]
        t0 = time.monotonic()
        k = 0
        moc = []                                   # số khung đọc được tại từng giây
        while time.monotonic() - t0 < 5.2:
            k += 1
            self.esp.send_frame("ODO", k % 1000, k, 0, 0, 0, 0)
            time.sleep(0.05)                       # ~20 Hz, như ESP thật
            if len(moc) < int(time.monotonic() - t0):
                moc.append(self.st.snapshot()["n_frames"])
        n = self.st.snapshot()["n_frames"]
        self.assertGreaterEqual(len(moc), 5, moc)
        for i in range(1, len(moc)):               # mỗi giây đều có khung MỚI, không đứt
            self.assertGreater(moc[i], moc[i - 1], moc)
        self.assertGreater(n, 80, f"chi doc duoc {n} khung trong 5 s")
        self.assertEqual(self.esp.n_conn, n_conn0, "bi noi lai -> client da bi da ra")
        self.assertEqual(self.lis.link()["reconnects"], n_rec0)
        self.assertEqual(self.esp.n_drop_eof, 0)
        self.assertEqual(bytes(self.esp.rx), b"", "pi_map DA GHI vao esp.sock")
        self.assertTrue(self.lis.link()["connected"])


class TestNoiLai(Base):
    def test_mat_socket_thi_noi_lai(self):
        self.start()
        self.esp.send_frame("ODO", 1, 1, 1, 0, 0, 0)
        self.assertTrue(wait_until(lambda: self.st.snapshot()["pose"] is not None))
        n0 = self.lis.link()["reconnects"]

        self.esp.close()                                   # agv-link "dừng"
        self.assertTrue(wait_until(lambda: not self.lis.link()["connected"]),
                        "khong bao mat lien ket")

        self.esp = FakeEsp(self.path)                      # agv-link "chạy lại"
        self.assertTrue(wait_until(lambda: self.lis.link()["connected"]), "khong tu noi lai")
        self.assertGreater(self.lis.link()["reconnects"], n0)
        self.cho_may_chu_nhan()
        self.esp.send_frame("ODO", 2, 99, 0, 0, 0, 0)
        self.assertTrue(wait_until(lambda: self.st.snapshot()["pose"]["x_mm"] == 99.0))

    def test_chua_co_socket_van_khong_treo(self):
        self.start(server=False)                           # chưa có agv-link
        time.sleep(0.4)
        link = self.lis.link()
        self.assertFalse(link["connected"])
        self.assertTrue(link["loi"])
        self.esp = FakeEsp(self.path)
        self.assertTrue(wait_until(lambda: self.lis.link()["connected"]))

    def test_nhip_noi_lai_mac_dinh_2s(self):
        self.assertEqual(esp_listen.RECONNECT_S, 2.0)


class TestGiaLap(Base):
    def test_nguon_gia_lap_khong_noi_socket(self):
        import sim_source
        self.lis = esp_listen.EspListener(self.st, sim=lambda: sim_source.sim_lines(loops=1)).start()
        self.assertTrue(wait_until(lambda: self.st.snapshot()["pose"] is not None, 10))
        self.assertEqual(self.lis.link()["mode"], "sim")
        self.assertIsNone(self.lis.link()["path"])


if __name__ == "__main__":
    unittest.main()
