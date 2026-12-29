# -*- coding: utf-8 -*-
"""ĐO (không phải test): số khung/giây hình xe và CPU của máy chủ, nguồn mô phỏng ($ODO 20 Hz, xe quay tại chỗ).

    python3 tests/do_muot.py fps          khung/giây trong WebKitGTK ở 1440 px và 430 px, 86 và 200 °/s
    python3 tests/do_muot.py tre          độ trễ hình (máy chủ nhận mẫu -> vẽ), khung/giây, số lần cạn mẫu; mạng thường và mạng giật 50–150 ms
                                          (DO_RONG=1440 hoặc 430: chỉ đo một khổ)
    python3 tests/do_muot.py cpu          CPU tiến trình máy chủ với 1 tab và 3 tab

Thêm [thư_mục_pi_map] ở cuối để đo bản khác bằng cùng cách đo.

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
GOC = pathlib.Path(sys.argv[2]).resolve() if __name__ == "__main__" and len(sys.argv) > 2 else HERE.parent
sys.path[:0] = [str(GOC), str(GOC / "tests"), str(GOC.parent / "pi_nav"), str(GOC.parent / "tools" / "uitest")]


def quay(state, dung, w_do):
    """Khung $ODO 20 Hz + $STA 5 Hz + $CSV,NAV 10 Hz như firmware, xe quay `w_do` °/s."""
    t0, k = time.monotonic(), 0
    quay.goc = time.time() - 1.05            # giờ máy ứng với t_ms = 0 (mẫu đầu, t_ms 1050, phát ngay)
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


# Đọc góc ĐANG VẼ rồi đổi ra giờ của mẫu: không dùng số nội bộ của muot.js nên bản nào cũng đo được như nhau.
# Mạng giật: giữ mỗi sự kiện SSE 50–150 ms, đúng thứ tự.
TRE_NAP = """(() => { const G = window.EventSource;
  window.EventSource = function (u) { const s = new G(u), o = this; let han = 0;
    const tre = f => ev => { if (!window.__giat) { f(ev); return; }
      han = Math.max(han, performance.now() + 50 + Math.random() * 100); setTimeout(() => { if (!o.dong) f(ev); }, han - performance.now()); };
    o.close = () => { o.dong = true; s.close(); }; o.addEventListener = (t, f) => s.addEventListener(t, tre(f));
    s.onmessage = tre(ev => o.onmessage(ev)); s.onerror = ev => o.onerror(ev); };
  const cn = muotCapNhat; muotCapNhat = now => { const c = cn(now), m = window.__m; if (m) { if (!c && m.con) m.can++; m.con = c; } return c; };
  const gh = muotGhep; muotGhep = () => { gh(); const m = window.__m, p = xeVeTai(); if (!m || !p) return;
    const T = 360000 / m.w, luc = Date.now() - m.goc, t = p.th_mrad / 1000 * 180 / Math.PI / m.w * 1000 + 1000;
    m.tre.push(((luc - t) % T + T) % T); m.luc.push(performance.now()); };
  openSse(); return 'ok'; })()"""
TRE_DAU = "fetch('/__goc').then(r => r.text()).then(g => { window.__m = { goc: +g, w: %d, tre: [], luc: [], can: 0, con: true, t0: performance.now() }; }); 'ok'"
TRE_DOC = """(() => { const m = window.__m, s = (performance.now() - m.t0) / 1000, x = m.tre.slice().sort((a, b) => a - b), q = f => Math.round(x[Math.floor(x.length * f)]);
  const d = m.luc.slice(1).map((v, i) => v - m.luc[i]);
  window.__m = null; return JSON.stringify({ tre_tv: q(.5), tre_p95: q(.95), khung_s: +(x.length / s).toFixed(1), can: m.can, ho_100: d.filter(v => v > 100).length,
    giay: +s.toFixed(1), dem: Math.round(muotBo.tre) }); })()"""


def tre(rong=None):
    import bocuc
    import ui_trang
    import app as webapp
    from werkzeug.serving import WSGIRequestHandler
    if hasattr(webapp, "KetNoi"):
        WSGIRequestHandler.disable_nagle_algorithm = webapp.KetNoi.disable_nagle_algorithm        # như lúc chạy thật
    w, dung = [86], threading.Event()
    b = [{"ten": "nap", "js": "setPanel(innerWidth > 900 ? 'ctl' : '', false); 'ok'", "cho_ms": 2500}, {"ten": "x", "js": TRE_NAP, "cho_ms": 1000}]
    for giat in (0, 1):
        for v in (86, 200):
            b += [{"ten": "x", "js": f"window.__giat = {giat}; fetch('/__w?v={v}'); 'ok'", "cho_ms": 6000},      # chờ độ trễ phát ổn định
                  {"ten": "x", "js": TRE_DAU % v, "cho_ms": 15000}, {"ten": f"{v} do/s{' mang giat' if giat else ''}", "js": TRE_DOC}]
    webapp.app.add_url_rule("/__w", "w", lambda: (w.__setitem__(0, float(webapp.request.args["v"])), "ok")[1])
    webapp.app.add_url_rule("/__goc", "goc", lambda: str(quay.goc * 1000))
    for khung in [k for k in ([1440, 900], [430, 932]) if not rong or k[0] == int(rong)]:
        with ui_trang.ung_dung(nhip_xe=False) as app:
            dung.clear()
            threading.Thread(target=quay, args=(webapp.STATE, dung, w), daemon=True).start()
            kq = bocuc.chay(app, b, khung=[khung])
            dung.set()
        for (rong, ten), v in kq.items():
            if "do/s" in ten:
                print(f"{rong} px, {ten}: {json.dumps(v)}", flush=True)


def cpu():
    if os.environ.get("DO_MUOT_CON"):
        import app as webapp
        import live_state
        import logging
        logging.getLogger("werkzeug").disabled = True
        webapp.STATE = live_state.LiveState()
        threading.Thread(target=quay, args=(webapp.STATE, threading.Event(), [200]), daemon=True).start()
        webapp.app.run("127.0.0.1", int(os.environ["DO_MUOT_CON"]), threaded=True,
                       **({"request_handler": webapp.KetNoi} if hasattr(webapp, "KetNoi") else {}))
        return
    import urllib.request
    p = subprocess.Popen([sys.executable, __file__, "cpu", str(GOC)], env=dict(os.environ, DO_MUOT_CON="18099"),
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        time.sleep(5)

        def giay():
            f = pathlib.Path(f"/proc/{p.pid}/stat").read_text().rsplit(")", 1)[1].split()
            return (int(f[11]) + int(f[12])) / os.sysconf("SC_CLK_TCK")
        dem, tab = {"goi": 0, "mau": 0, "byte": 0}, 0

        def doc():
            ten = b""
            for d in urllib.request.urlopen("http://127.0.0.1:18099/api/live/stream?trail_s=20"):
                dem["byte"] += len(d)
                if d.startswith(b"event"):
                    ten = d
                elif d.startswith(b"data"):
                    dem["mau" if ten else "goi"] += 1
                    ten = b""
        for so in (1, 3):
            while tab < so:
                threading.Thread(target=doc, daemon=True).start()
                tab += 1
            time.sleep(3)
            c0, t0, d0 = giay(), time.monotonic(), dict(dem)
            time.sleep(25)
            s = time.monotonic() - t0
            print(f"{so} tab: CPU {100 * (giay() - c0) / s:.1f} % một nhân; mỗi tab {(dem['goi'] - d0['goi']) / s / so:.2f} gói/s, "
                  f"{(dem['mau'] - d0['mau']) / s / so:.2f} sự kiện mau/s, {(dem['byte'] - d0['byte']) / s / so / 1024:.1f} KB/s", flush=True)
    finally:
        p.kill()


if __name__ == "__main__":
    {"fps": fps, "tre": lambda: tre(os.environ.get("DO_RONG")), "cpu": cpu}[sys.argv[1]]()
