# -*- coding: utf-8 -*-
"""Trạng thái + nút BẬT dịch vụ định vị `agv-loc.service` (duyệt 2026-12-02).

Chỉ làm được MỘT việc có tác động: `sudo -n /usr/bin/systemctl start agv-loc.service` (đúng lệnh được phép
trong `pi_nav/systemd/agv-loc.sudoers`). Không stop / restart / enable. Không nhận tham số nào từ client.
`RUN` / `POPEN` / `PROC_ROOT` để test thay thế: test KHÔNG BAO GIỜ gọi systemctl / sudo thật.
"""
import ipaddress
import os
import subprocess
import threading

UNIT = "agv-loc.service"
START_CMD = ("/usr/bin/sudo", "-n", "/usr/bin/systemctl", "start", UNIT)
STATE_CMD = ("/usr/bin/systemctl", "is-active", UNIT)
TAILSCALE_NET = ipaddress.ip_network("100.64.0.0/10")        # dải Tailscale cấp (100.64 … 100.127)
BUSY_STATES = ("active", "activating", "reloading", "deactivating")
WAIT_S = 3.0                 # chờ systemctl start; quá hạn (ExecStartPre đang đợi camlive) thì trả "đang khởi động"

RUN = subprocess.run
POPEN = subprocess.Popen
PROC_ROOT = "/proc"
_LOCK = threading.Lock()


def allowed_ip(addr):
    """True chỉ khi `addr` là 127.0.0.1 hoặc thuộc dải Tailscale. Không tin X-Forwarded-For."""
    try:
        ip = ipaddress.ip_address(addr or "")
    except ValueError:
        return False
    return str(ip) == "127.0.0.1" or ip in TAILSCALE_NET


def service_state():
    """Chuỗi của `systemctl is-active` (active / inactive / activating / failed…); lỗi -> "unknown"."""
    try:
        r = RUN(list(STATE_CMD), capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return "unknown"
    return (r.stdout or "").strip() or "unknown"


def sender_pids():
    """PID của mọi `localize.py --send` đang chạy (kể cả chạy tay trong terminal) – chỉ đọc /proc."""
    out = []
    try:
        names = os.listdir(PROC_ROOT)
    except OSError:
        return out
    for n in names:
        if not n.isdigit():
            continue
        try:
            with open(os.path.join(PROC_ROOT, n, "cmdline"), "rb") as f:
                argv = f.read().split(b"\0")
        except OSError:
            continue
        if (argv and os.path.basename(argv[0]).startswith(b"python") and b"--send" in argv
                and any(os.path.basename(a) == b"localize.py" for a in argv[1:])):
            out.append(int(n))
    return sorted(out)


def status():
    """-> dict cho trang: state, manual_pids (chỉ khi dịch vụ KHÔNG chạy), locked."""
    state = service_state()
    manual = [] if state in BUSY_STATES else sender_pids()
    # "unknown" = không đọc được trạng thái -> khoá, vì không biết đang chạy hay chưa
    return {"state": state, "manual_pids": manual,
            "locked": state in BUSY_STATES or state == "unknown" or bool(manual)}


def start():
    """Bật dịch vụ nếu chưa có bên nào đang gửi POSE. -> (mã HTTP, dict)."""
    with _LOCK:
        st = status()
        if st["manual_pids"]:
            pids = ", ".join(str(p) for p in st["manual_pids"])
            return 409, dict(st, ok=False, error=f"localize.py --send đang chạy tay (PID {pids}) – không bật thêm")
        if st["state"] in BUSY_STATES:
            return 409, dict(st, ok=False, error=f"{UNIT} đang {st['state']} – không gọi lại")
        if st["state"] == "unknown":
            return 500, dict(st, ok=False, error="không đọc được trạng thái dịch vụ")
        try:
            p = POPEN(list(START_CMD), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                      stderr=subprocess.STDOUT, text=True)
        except OSError as e:
            return 500, dict(st, ok=False, error=f"không chạy được sudo: {e}")
        try:
            out, _ = p.communicate(timeout=WAIT_S)
        except subprocess.TimeoutExpired:
            threading.Thread(target=p.communicate, daemon=True).start()      # thu hồi tiến trình con sau
            return 202, dict(status(), ok=True, pending=True)
        if p.returncode != 0:
            return 500, dict(status(), ok=False,
                             error=f"systemctl start lỗi (mã {p.returncode}): {(out or '').strip()[:300]}")
        return 200, dict(status(), ok=True, pending=False)
