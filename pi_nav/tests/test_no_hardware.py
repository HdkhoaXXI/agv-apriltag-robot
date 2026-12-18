# -*- coding: utf-8 -*-
"""HÀNG RÀO "test không chạm phần cứng" (sổ bàn giao mục 2) – thêm 2026-11-22.

Hai lớp bảo vệ:
  1. Lúc CHẠY: `nohw.install()` (gói `tests/__init__.py` tự gọi) làm mọi lần nối socket tới
     `~/agv_link/esp.sock`, PTY `esp` hay `/dev/tty*` FAIL ngay.
  2. Lúc ĐỌC MÃ: quét toàn bộ `pi_nav/tests` và `pi_map/tests` – test nào dựng `PoseSender(` phải có
     `reader=False`, và không file test nào được viết cứng đường `~/agv_link` / `/dev/tty`.
"""
import io
import os
import re
import socket
import subprocess
import sys
import threading
import tokenize
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PI_NAV = os.path.dirname(HERE)
REPO = os.path.dirname(PI_NAV)
sys.path.insert(0, HERE)
sys.path.insert(0, PI_NAV)

import nohw                                                  # noqa: E402

TEST_DIRS = (os.path.join(PI_NAV, "tests"), os.path.join(REPO, "pi_map", "tests"))
EXEMPT = {"nohw.py", "test_no_hardware.py"}                  # 2 file NÓI VỀ hàng rào, được nhắc tên đường thật


def test_files():
    for d in TEST_DIRS:
        for n in sorted(os.listdir(d)):
            if n.endswith(".py") and n not in EXEMPT:
                with open(os.path.join(d, n), encoding="utf-8") as fh:
                    yield os.path.relpath(os.path.join(d, n), REPO), fh.read()


class TestFenceWorks(unittest.TestCase):
    """Hàng rào lúc chạy: nối vào đường thật là AssertionError, đường trong thư mục tạm thì không chặn."""

    def setUp(self):
        nohw.install()
        self._n0 = len(nohw.violations)       # các vi phạm CỐ Ý của chính test này

    def tearDown(self):
        del nohw.violations[self._n0:]        # dọn, để lần chạy thật vẫn ĐẠT (atexit chỉ đỏ khi còn vi phạm)

    def test_install_blocks_real_paths(self):
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            for bad in ("~/agv_link/esp.sock", os.path.expanduser("~/agv_link/esp"),
                        os.path.expanduser("~/agv_link"), "/dev/ttyAMA1", "/dev/ttyUSB0"):
                with self.subTest(path=bad), self.assertRaises(AssertionError):
                    s.connect(bad)
                with self.subTest(path=bad, how="connect_ex"), self.assertRaises(AssertionError):
                    s.connect_ex(bad)
        finally:
            s.close()

    def test_tmp_path_not_blocked(self):
        """Đường trong thư mục tạm vẫn đi tới socket thường (không có ai nghe -> OSError, KHÔNG phải AssertionError)."""
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            with self.assertRaises(OSError) as cm:
                s.connect("/tmp/khong_ton_tai_agvtest.sock")
            self.assertNotIsInstance(cm.exception, AssertionError)
        finally:
            s.close()

    def test_path_classifier(self):
        self.assertTrue(nohw.is_real_hardware_path("~/agv_link/esp.sock"))
        self.assertTrue(nohw.is_real_hardware_path(b"~/agv_link/esp.sock"))
        self.assertFalse(nohw.is_real_hardware_path("/tmp/x/esp_gia.sock"))
        self.assertFalse(nohw.is_real_hardware_path(("127.0.0.1", 8081)))     # AF_INET: không xét
        self.assertFalse(nohw.is_real_hardware_path(None))
        with self.assertRaises(AssertionError):
            nohw.assert_safe_send_cfg({"sock": "~/agv_link/esp.sock"})
        cfg = nohw.safe_send_cfg({"sock": "~/agv_link/esp.sock", "max_hz": 2}, "/tmp")
        self.assertEqual(cfg["sock"], "/tmp/esp_gia.sock")
        self.assertEqual(cfg["max_hz"], 2)

    def test_violation_in_background_thread_fails_the_run(self):
        """Vi phạm trong LUỒNG NỀN (như lỗi cũ của PoseSender) bị ghi lại và làm cả lần chạy đỏ (mã 99).

        Không nối socket nào: chỉ gọi `check_path` với đường thật, rồi thử cơ chế atexit trong tiến trình con."""
        n0 = len(nohw.violations)
        err = []

        def worker():
            try:
                nohw.check_path(os.path.join("~", "agv" + "_link", "esp.sock"))
            except AssertionError as e:                   # luồng nền "ăn mất" lỗi -> test không tự đỏ
                err.append(str(e))
        t = threading.Thread(target=worker)
        t.start()
        t.join()
        self.assertTrue(err and "KHONG DUOC CHAM PHAN CUNG" in err[0])
        self.assertEqual(len(nohw.violations), n0 + 1)     # đã ghi lại (tearDown dọn)
        code = ('import sys; sys.path.insert(0, %r); import nohw; nohw.install(); '
                'nohw.violations.append("thu"); print("xong")' % HERE)
        r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 99)                 # atexit: lần chạy có vi phạm KHÔNG ĐẠT
        self.assertIn("KHONG DAT", r.stderr)

    def test_package_installs_fence(self):
        """Nạp gói tests (discover) là hàng rào đã cài."""
        with open(os.path.join(HERE, "__init__.py"), encoding="utf-8") as fh:
            src = fh.read()
        self.assertIn("nohw.install()", src)


class TestNoTestTouchesRealLink(unittest.TestCase):
    PS = re.compile(r"PoseSender\(([^)]*)\)", re.S)
    REAL = re.compile(r"agv_link|/dev/tty|/dev/serial|pio device monitor")

    def test_posesender_always_reader_false(self):
        found = []
        for rel, src in test_files():
            for m in self.PS.finditer(src):
                ln = src[:m.start()].count("\n") + 1
                found.append(f"{rel}:{ln}")
                self.assertIn("reader=False", m.group(1), f"{rel}:{ln} dung PoseSender ma thieu reader=False")
                self.assertIn("nohw", src, f"{rel} dung PoseSender nhung khong import nohw")
        self.assertEqual(found, ["pi_nav/tests/test_loc_tho.py:45", "pi_nav/tests/test_loc_tho.py:131",
                                 "pi_nav/tests/test_unknown_ids.py:92"], found)   # chỉ 2 chỗ, đã rào

    def test_no_real_link_path_in_tests(self):
        """Chỉ xét CHUỖI trong mã (bỏ chú thích và docstring – tài liệu được phép nhắc tên đường thật)."""
        tri = ('"' * 3, "'" * 3)
        bad = []
        for rel, src in test_files():
            for tok in tokenize.generate_tokens(io.StringIO(src).readline):
                if tok.type != tokenize.STRING or tok.string.lstrip("rbfuRBFU").startswith(tri):
                    continue
                if self.REAL.search(tok.string):
                    bad.append(f"{rel}:{tok.start[0]}: {tok.string}")
        self.assertEqual(bad, [], "test viet cung duong that trong ma:\n" + "\n".join(bad))


if __name__ == "__main__":
    nohw.install()
    unittest.main()
