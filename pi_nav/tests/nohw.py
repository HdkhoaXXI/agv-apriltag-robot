# -*- coding: utf-8 -*-
"""HÀNG RÀO "test không chạm phần cứng" cho pi_nav (sổ bàn giao mục 2, thêm 2026-11-22).

Lý do: 2026-11-22 phát hiện `test_unknown_ids.py` dựng `PoseSender` thật → luồng đọc của nó **đã nối được
`~/agv_link/esp.sock` của dịch vụ agv-link đang chạy** (giống lỗi `boot_test` của pi_link ngày 19/11).
Test KHÔNG BAO GIỜ được nối esp.sock / PTY thật hay mở cổng serial.

Cách dùng trong test:

    import nohw
    nohw.install()                                   # hàng rào tiến trình: nối vào đường thật -> FAIL ngay
    cfg_send = nohw.safe_send_cfg(cfg.send, tmpdir)  # đổi 'sock' sang thư mục tạm
    sender = PoseSender(cfg_send, still_check=False, reader=False)   # reader=False: không nối gì cả

`install()` thay `socket.socket.connect` / `connect_ex` bằng bản có kiểm tra: mọi lần nối tới đường
AF_UNIX nằm trong `~/agv_link/` (hoặc tên `esp.sock` / PTY `esp`) hay `/dev/tty*` đều **ném AssertionError**
→ test đỏ ngay tại chỗ, không im lặng chạm vào dịch vụ thật. Gọi nhiều lần cũng chỉ cài một lần.
"""
import atexit
import os
import socket
import sys

# Đường bị cấm tuyệt đối trong test (đường thật của dịch vụ agv-link / cổng serial).
REAL_LINK_DIR = os.path.realpath(os.path.expanduser("~/agv_link"))
FORBIDDEN_NAMES = ("esp.sock", "esp")
MSG = ("TEST KHONG DUOC CHAM PHAN CUNG: cam noi tai {!r} (duong thuc cua agv-link / cong serial). "
       "Dung thu muc tam (nohw.safe_send_cfg) hoac doi tuong gia; PoseSender(..., reader=False).")

_installed = False


def _is_real(full):
    if full == REAL_LINK_DIR or full.startswith(REAL_LINK_DIR + os.sep):
        return True
    # cổng serial thật và PTY (`~/agv_link/esp` là LIÊN KẾT MỀM tới /dev/pts/N – phải chặn cả đích)
    if full.startswith(("/dev/tty", "/dev/serial", "/dev/pts/")):
        return True
    # phòng trường hợp thư mục agv_link ở chỗ khác: tên file đặc trưng của agv-link
    return os.path.basename(full) in FORBIDDEN_NAMES and "agv_link" in full


def is_real_hardware_path(addr):
    """Đường socket có trỏ tới dịch vụ / phần cứng THẬT? (chỉ xét AF_UNIX dạng chuỗi).

    Xét CẢ đường như viết (chưa theo liên kết mềm) và đích thật của nó – `~/agv_link/esp` là liên kết
    mềm ra `/dev/pts/N`, nếu chỉ xét `realpath` thì lọt."""
    if not isinstance(addr, (str, bytes)):
        return False
    p = addr.decode() if isinstance(addr, bytes) else addr
    if not p:
        return False
    p = os.path.expanduser(p)
    return any(_is_real(f) for f in (os.path.abspath(p), os.path.realpath(p)))


violations = []          # mọi lần vi phạm (kể cả trong luồng nền, nơi AssertionError bị luồng ăn mất)


def check_path(addr):
    """Ném AssertionError nếu `addr` là đường thật – dùng được cả ngoài socket (vd kiểm cấu hình)."""
    if is_real_hardware_path(addr):
        msg = MSG.format(addr)
        violations.append(msg)
        print("HANG RAO nohw: " + msg, file=sys.stderr, flush=True)
        raise AssertionError(msg)
    return addr


def assert_safe_send_cfg(cfg_send):
    """Kiểm cấu hình gửi POSE của test: 'sock' không được trỏ vào ~/agv_link/."""
    check_path(os.path.expanduser(cfg_send["sock"]))
    return cfg_send


def safe_send_cfg(cfg_send, folder, name="esp_gia.sock"):
    """Bản sao cfg.send với 'sock' nằm trong `folder` (thư mục tạm) – không chạm dịch vụ thật."""
    out = dict(cfg_send)
    out["sock"] = os.path.join(folder, name)
    return assert_safe_send_cfg(out)


def _report_at_exit():
    """Vi phạm trong LUỒNG NỀN không làm test đỏ (luồng ăn mất AssertionError) -> kết thúc tiến trình
    bằng mã lỗi 99 kèm băng-rôn, để lần chạy đó không bao giờ được coi là ĐẠT."""
    if not violations:
        return
    print("\n" + "=" * 100, file=sys.stderr)
    print("HANG RAO nohw: TEST DA CHAM PHAN CUNG THAT (%d lan) - LAN CHAY NAY KHONG DAT:" % len(violations),
          file=sys.stderr)
    for v in dict.fromkeys(violations):
        print("  - " + v, file=sys.stderr)
    print("=" * 100, file=sys.stderr, flush=True)
    os._exit(99)


def install():
    """Cài hàng rào cho CẢ tiến trình test (gọi lại nhiều lần vô hại)."""
    global _installed
    if _installed:
        return
    atexit.register(_report_at_exit)
    orig_connect, orig_connect_ex = socket.socket.connect, socket.socket.connect_ex

    def connect(self, addr, *a, **kw):
        check_path(addr)
        return orig_connect(self, addr, *a, **kw)

    def connect_ex(self, addr, *a, **kw):
        check_path(addr)
        return orig_connect_ex(self, addr, *a, **kw)

    socket.socket.connect, socket.socket.connect_ex = connect, connect_ex
    _installed = True
