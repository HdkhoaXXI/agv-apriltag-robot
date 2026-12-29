# -*- coding: utf-8 -*-
"""Chạy một ứng dụng Flask (đã gắn dữ liệu giả) trên cổng tạm 127.0.0.1 rồi đo bố cục bằng WebKit thật.

Dùng bởi ``pi_map/tests/test_ui_bo_cuc.py`` và ``pi_nav/tests/test_ui_bo_cuc.py``. Chuẩn: ``docs/UI_GUIDE.md``.
Đặt biến môi trường ``UI_ANH=<thư mục>`` để lưu ảnh chụp từng trạng thái.
"""
import json
import os
import shutil
import subprocess
import sys
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
KHUNG = [[360, 740], [1440, 900]]
GIAO_DIEN = ("light", "dark")


def _co_webkit():
    if not shutil.which("broadwayd"):
        return False
    env = {k: v for k, v in os.environ.items() if k not in ("DISPLAY", "WAYLAND_DISPLAY")}      # màn hình treo thì import Gdk đứng mãi
    return subprocess.run([sys.executable, "-c", "import gi; gi.require_version('WebKit2', '4.0');"
                           " from gi.repository import WebKit2"], capture_output=True, env=env).returncode == 0


CO_WEBKIT = _co_webkit()


def doc_js(ten="do.js"):
    with open(os.path.join(HERE, ten), encoding="utf-8") as fh:
        return fh.read()


def anh(ten):
    d = os.environ.get("UI_ANH")
    if not d:
        return None
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, ten)


def chay(app, buoc, khung=None, timeout=170):
    """-> {(rộng, tên bước): giá trị JS}. `app` = Flask app; `buoc` = [{"ten", "js", "cho_ms", "anh"}]."""
    from werkzeug.serving import WSGIRequestHandler, make_server

    class Im(WSGIRequestHandler):
        def log(self, *a, **kw):
            pass

    srv = make_server("127.0.0.1", 0, app, threaded=True, request_handler=Im)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        spec = {"url": f"http://127.0.0.1:{srv.server_port}/", "khung": khung or KHUNG, "buoc": buoc}
        p = subprocess.run([sys.executable, os.path.join(HERE, "webkit.py")], input=json.dumps(spec),
                           capture_output=True, text=True, timeout=timeout)
    finally:
        srv.shutdown()
        srv.server_close()
    dong = next((d for d in p.stdout.splitlines() if d.startswith("KQ ")), None)
    if dong is None:
        raise RuntimeError(f"webkit.py loi (ma {p.returncode}): {p.stderr[-2000:]}")
    ra = {}
    for r in json.loads(dong[3:]):
        try:
            kq = json.loads(r["kq"])
        except ValueError:
            kq = r["kq"]
        ra[r["khung"], r["ten"]] = kq
    return ra
