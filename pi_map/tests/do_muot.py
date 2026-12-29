# -*- coding: utf-8 -*-
"""ĐO (không phải test): số khung/giây hình xe và CPU của máy chủ, nguồn mô phỏng ($ODO 20 Hz, xe quay tại chỗ).

    python3 tests/do_muot.py fps          khung/giây trong WebKitGTK ở 1440 px và 430 px, 86 và 200 °/s
    python3 tests/do_muot.py cpu [thư_mục_pi_map]   CPU tiến trình máy chủ với 1 tab (thư mục khác = đo bản khác)

Không nối socket, không gửi gì tới xe. Kết quả tuỳ máy chạy: luôn ghi kèm tên máy.
"""
import json
import math
import os
import pathlib
import subprocess
import sys
import threading
import time

HERE = pathlib.Path(__file__).resolve().parent
GOC = pathlib.Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else HERE.parent
sys.path[:0] = [str(GOC), str(GOC / "tests"), str(GOC.parent / "pi_nav"), str(GOC.parent / "tools" / "uitest")]


def quay(state, dung, w_do):
    """Khung $ODO 20 Hz + $STA 5 Hz + $CSV,NAV 10 Hz như firmware, xe quay `w_do` °/s."""
    t0, k = time.monotonic(), 0
    while not dung.is_set():
        k += 1
        th = math.remainder(math.radians(w_do[0]) * k * .05, 2 * math.pi)
        state.apply({"kind": "ODO", "t_ms": 1000 + 50 * k, "x_mm": 100, "y_mm": 100, "th_mrad": round(th * 1000),
                     "v_mm_s": 0, "w_mrad_s": round(math.radians(w_do[0]) * 1000)})
        if k % 4 == 0:
            state.apply({"kind": "STA", "mode": "RUN", "loc": 2})
        if k % 2 == 0:
            state.apply({"kind": "CSV_NAV", "phase": "TURN", "target_x_mm": 865, "target_y_mm": 625, "node": 1})
        time.sleep(max(0, t0 + k * .05 - time.monotonic()))


DEM = """(() => { clearInterval(window.__h); const c = $('map-canvas').getContext('2d'); if (!window.__goc) {
  window.__goc = c.clearRect; c.clearRect = function () { window.__n++; window.__t.push(performance.now()); return window.__goc.apply(c, arguments); }; }
  window.__n = 0; window.__t = []; window.__r = 0; const t0 = performance.now(); window.__t0 = t0;
  const f = () => { window.__r++; window.__id = requestAnimationFrame(f); }; cancelAnimationFrame(window.__id); f();
  return 'ok'; })()"""
DOC = """(() => { const s = (performance.now() - window.__t0) / 1000, d = window.__t.slice(1).map((v, i) => v - window.__t[i]).sort((a, b) => a - b);
  return JSON.stringify({ khung_s: +(window.__n / s).toFixed(1), raf_s: +(window.__r / s).toFixed(1), p95_ms: Math.round(d[Math.floor(d.length * .95)] || 0),
    canvas: $('map-canvas').width + 'x' + $('map-canvas').height }); })()"""


def fps():
    import bocuc
    import ui_trang
    import app as webapp
    w, dung = [86], threading.Event()
    # máy tính: thẻ Điều khiển mở (lúc bấm xoay); điện thoại: ngăn kéo đóng, thấy cả bản đồ
    b = [{"ten": "nap", "js": "setPanel(innerWidth > 900 ? 'ctl' : '', false); 'ok'", "cho_ms": 2500}]
    for che in ("", "theo xe"):
        for v in (86, 200):
            b += [{"ten": "x", "js": f"setFollow({'true' if che else 'false'}); fetch('/__w?v={v}'); 'ok'", "cho_ms": 800},
                  {"ten": "dem", "js": DEM, "cho_ms": 6000}, {"ten": f"{v} do/s {che}".strip(), "js": DOC}]
    webapp.app.add_url_rule("/__w", "w", lambda: (w.__setitem__(0, float(webapp.request.args["v"])), "ok")[1])
    with ui_trang.ung_dung(nhip_xe=False) as app:
        threading.Thread(target=quay, args=(webapp.STATE, dung, w), daemon=True).start()
        kq = bocuc.chay(app, b, khung=[[1440, 900], [430, 932]])
        dung.set()
    for (rong, ten), v in kq.items():
        if "do/s" in ten:
            print(f"{rong} px, {ten}: {json.dumps(v)}")


def cpu():
    if os.environ.get("DO_MUOT_CON"):
        import app as webapp
        import live_state
        import logging
        logging.getLogger("werkzeug").disabled = True
        webapp.STATE = live_state.LiveState()
        threading.Thread(target=quay, args=(webapp.STATE, threading.Event(), [200]), daemon=True).start()
        webapp.app.run("127.0.0.1", int(os.environ["DO_MUOT_CON"]), threaded=True)
        return
    import urllib.request
    p = subprocess.Popen([sys.executable, __file__, "cpu", str(GOC)], env=dict(os.environ, DO_MUOT_CON="18099"),
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        time.sleep(5)
        r = urllib.request.urlopen("http://127.0.0.1:18099/api/live/stream?trail_s=20")

        def giay():
            f = pathlib.Path(f"/proc/{p.pid}/stat").read_text().rsplit(")", 1)[1].split()
            return (int(f[11]) + int(f[12])) / os.sysconf("SC_CLK_TCK")
        for _ in range(10):
            r.readline()
        c0, t0, n, byte = giay(), time.monotonic(), 0, 0
        while time.monotonic() - t0 < 25:
            d = r.readline()
            n, byte = n + d.startswith(b"data"), byte + len(d)
        s = time.monotonic() - t0
        print(f"{GOC}: CPU {100 * (giay() - c0) / s:.1f} % một nhân, {n / s:.2f} gói/s, {byte / max(1, n) / 1024:.1f} KB/gói")
    finally:
        p.kill()


if __name__ == "__main__":
    {"fps": fps, "cpu": cpu}[sys.argv[1]]()
