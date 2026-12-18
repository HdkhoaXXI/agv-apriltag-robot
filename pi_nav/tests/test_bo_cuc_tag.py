# -*- coding: utf-8 -*-
"""Chuẩn UI (docs/UI_GUIDE.md) đo trên trang Agvtag THẬT dựng bằng WebKit: 360 / 1440 px, sáng / tối.

Dữ liệu từ ảnh tổng hợp; camera giả lập; thư mục tạm. Bỏ qua nếu máy không có WebKit2GTK + broadwayd."""
import contextlib
import math
import os
import shutil
import sys
import tempfile
import unittest

import numpy as np

from tests.cauhinh import CO_DINH

HERE = os.path.dirname(os.path.abspath(__file__))
PI_NAV = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(PI_NAV, "tagview"))
sys.path.insert(0, PI_NAV)
sys.path.append(os.path.join(os.path.dirname(PI_NAV), "tools", "uitest"))
import bocuc                                                 # noqa: E402

try:
    from test_pipeline import HAVE_ARUCO, render
except ImportError:
    from tests.test_pipeline import HAVE_ARUCO, render


@contextlib.contextmanager
def ung_dung():
    import cv2
    from flask import Response
    import app as tv
    import calib_session
    import tagdiag
    import v4l2mon
    from localize import Localizer
    from navconfig import load_config
    cfg = load_config(CO_DINH)
    K = np.array([[743.75, 0, 322.72], [0, 744.98, 244.17], [0, 0, 1.0]])
    loc = Localizer(cfg, camera_matrix=K)
    img = render(cfg, (0.0, 0.0, math.radians(-15)))
    _, diag = tagdiag.analyze(loc, cfg, img, robot=(0.0, 0.0, math.radians(-15)), undistorted=True)
    diag["size"] = [640, 480]
    jpg = cv2.imencode(".jpg", img)[1].tobytes()
    tmp = tempfile.mkdtemp(prefix="uitag_")
    giu = dict(vars(tv.S))
    stream, loc_status = tv.app.view_functions["overlay_stream"], tv.loc_service.status
    try:
        cam = v4l2mon.SimCamera()
        tv.S.mon = v4l2mon.V4l2Monitor("sim", folder=os.path.join(tmp, "v4l2"), stats_fn=lambda: {},
                                       read_fn=cam.read, set_fn=cam.set)
        f = cfg.filters
        tv.S.info = {"mode": "GIA LAP (anh tong hop)", "calib": loc.calib_id, "fps_set": 10.0, "config": cfg.path,
                     "extrinsic": repr(cfg.extrinsic), "filters": dict(f), "sat_level": tagdiag.SAT_LEVEL,
                     "dark_level": tagdiag.DARK_LEVEL, "region_warn": tagdiag.REGION_SAT_WARN,
                     "region_min_contrast": tagdiag.REGION_MIN_CONTRAST, "stale_ms": 500,
                     "v4l2": {"device": "sim", "folder": tv.S.mon.folder}}
        tv.S.cfg, tv.S.plan_K, tv.S.diag, tv.S.jpeg, tv.S.v4l2_lock_fn = cfg, K, diag, jpg, None
        tv.S.plan = calib_session.build_plan(cfg, K)
        tv.S.data_root, tv.S.maps_dir = os.path.join(tmp, "data"), os.path.join(tmp, "maps")
        tv.S.live_url = tv.S.pose_file = tv.S.watch = None
        tv.S.info["cam_base"] = "http://127.0.0.1:9"       # cổng đóng: WebKit KHÔNG được chạm camlive thật
        # luồng ảnh vô tận làm trang không bao giờ "tải xong": đo bằng một khung đứng yên
        tv.app.view_functions["overlay_stream"] = lambda: Response(jpg, mimetype="image/jpeg")
        tv.loc_service.status = lambda: {"state": "active", "manual_pids": [], "locked": True}
        yield tv.app
    finally:
        tv.app.view_functions["overlay_stream"], tv.loc_service.status = stream, loc_status
        vars(tv.S).update(giu)
        shutil.rmtree(tmp, ignore_errors=True)


MO_KHU = """(function (k) {
  document.getElementById('khu-' + k).click();
  document.querySelectorAll('details').forEach(d => { d.open = true; });
  ['pl-box', 'pl-huong-hang', 'loc-confirm'].forEach(i => { document.getElementById(i).hidden = false; });
  const b = document.querySelector('#cal-tags button'); if (b) b.click();
  window.NhatKy.them('canh', 'Tag 7: thẻ bị cắt mép khung ảnh ở điểm đặt xe (pitch −4,24°). Chọn điểm gần thẻ hơn (khoảng 0,8 m).');
})('%s'); 'ok'"""


# camlive giả cho thẻ Xem: đang phát, đang khoá vì xe chạy, đủ độ phân giải (dài nhất có thể)
GIA_CAM = """(function () {
  const goc = window.fetch;
  window.fetch = (u, o) => {
    const s = String(u);
    if (s.indexOf('127.0.0.1:9') < 0) return goc(u, o);
    const tra = x => Promise.resolve(new Response(JSON.stringify(x)));
    if (s.indexOf('/api/lock') >= 0) return tra({ khoa: true, ly_do: 'đang chạy lộ trình' });
    return tra({ stream: 'streaming', viewers: 12, width: 1280, height: 720, sizes: ['640x480', '1280x720'], calib_port: 5000 });
  };
  document.getElementById('khu-xm').click();
})(); 'ok'"""


# nhiều tag + tên dài ở lần hỏi sau: nút / tiêu đề không được dịch chỗ
NHIEU = """(function () {
  const goc = window.fetch;
  window.fetch = (u, o) => String(u).indexOf('/api/diag') < 0 ? goc(u, o)
    : goc(u, o).then(r => r.json()).then(d => {
        const t = d.diag.tags[0];
        d.diag.tags = [1, 2, 3, 4, 5, 6, 7].map(id => Object.assign({}, t, { id: id, accepted: false,
          reason_short: 'LOAI: sai so chieu lai qua lon', margin: 188.8, dist_m: 12.34 }));
        d.diag.n_det = 7;
        return new Response(JSON.stringify(d), { headers: { 'Content-Type': 'application/json' } });
      });
})(); 'ok'"""


# chữ chờ + nút Live ở từng thẻ (2.2.3): cùng cỡ chữ / màu / nền; thẻ Xem có nút Live, không có phần chẩn đoán trong #bar
DO_CHO = """(function () {
  const g = id => document.getElementById(id), v = id => !!(g(id) && g(id).getClientRects().length);
  const k = g('khung').dataset.khuMo, cho = g(k === 'xm' ? 'goc-cho' : 'live-cho'), cs = getComputedStyle(cho);
  return JSON.stringify({ k: k, cho: v(cho.id), font: cs.fontSize, mau: cs.color, nen: cs.backgroundColor,
    nut: v('live-nut'), fps: v('live-fps'), msg: getComputedStyle(g('live-msg')).display !== 'none',
    chuthich: v('legend-q'), dong: v('img-line'), chay: v('opt-sat'), robot: v('robot-form') });
})()"""


# thẻ Xem theo nút Live (2.2.3): ghi lại mọi lần gán src của <img>; cam_base là cổng đóng nên không có luồng thật
XEM_GHI = """(function () {
  window.__srcs = [];
  const d = Object.getOwnPropertyDescriptor(HTMLImageElement.prototype, 'src');
  Object.defineProperty(HTMLImageElement.prototype, 'src', { configurable: true, get: d.get,
    set: function (v) { window.__srcs.push(String(v)); d.set.call(this, v); } });
  document.getElementById('khu-xm').click(); window.__srcs = []; return 'ok';
})()"""
XEM_DOC = """JSON.stringify({ luong: window.__srcs.filter(u => u.indexOf('/stream.mjpg') >= 0),
  tagview: window.__srcs.filter(u => u.indexOf('/overlay.mjpg') >= 0).length,
  coAnh: document.getElementById('goc').hasAttribute('src'),
  nut: document.getElementById('live-nut').textContent })"""
XEM_BAT = "document.getElementById('live-nut').click(); 'ok'"
XEM_FPS = "(function () { const f = document.getElementById('live-fps'); f.value = 8; f.dispatchEvent(new Event('change')); return 'ok'; })()"
XEM_MAX = "(function () { const f = document.getElementById('live-fps'); f.value = 'max'; f.dispatchEvent(new Event('change')); return 'ok'; })()"
XEM_OPT = "JSON.stringify({ o: [...document.getElementById('live-fps').options].map(x => x.textContent), v: document.getElementById('live-fps').value, ls: localStorage.getItem('agvtag_live_fps') })"
XEM_AN = """(function () {
  Object.defineProperty(document, 'hidden', { configurable: true, get: () => true });
  document.dispatchEvent(new Event('visibilitychange')); return 'ok';
})()"""


def buoc():
    b = [{"ten": "nap", "js": bocuc.doc_js(), "cho_ms": 2500},
         {"ten": "gia", "js": GIA_CAM, "cho_ms": 2600}]
    for gd in bocuc.GIAO_DIEN:
        dat = "removeAttribute('data-theme')" if gd == "dark" else "setAttribute('data-theme', 'light')"
        b.append({"ten": "gd", "js": f"document.documentElement.{dat}; 'ok'"})
        for k in ("xm", "hc", "ch"):
            b.append({"ten": "mo", "js": MO_KHU % k, "cho_ms": 1200})
            b.append({"ten": f"{gd} {k}", "js": "JSON.stringify(UiDo.kiem())", "anh": bocuc.anh(f"tag_{gd}_{k}")})
            b.append({"ten": f"cho {gd} {k}", "js": DO_CHO})
            b.append({"ten": f"{gd} {k} tip", "js": "JSON.stringify(UiDo.tip().concat((function () {"
                      " const q = document.getElementById('legend-q'); if (!q || !q.getClientRects().length) return [];"
                      " q.focus(); const r = document.getElementById('legend-pop').getBoundingClientRect(); q.blur();"
                      " return r.width && (r.left < 0 || r.right > innerWidth || r.top < 0 || r.bottom > innerHeight)"
                      " ? ['hộp chú giải tràn'] : []; })()))"})
    b.append({"ten": "mo", "js": MO_KHU % "hc", "cho_ms": 1200})
    # bảng mở rộng trong <details> dài theo số tag là bình thường: đo khi chúng đóng
    b.append({"ten": "dong", "js": "document.querySelectorAll('details').forEach(d => { d.open = false; }); 'ok'",
              "cho_ms": 600})
    b.append({"ten": "vt1", "js": "JSON.stringify(UiDo.vi_tri())"})
    b.append({"ten": "nhieu", "js": NHIEU, "cho_ms": 1500})
    b.append({"ten": "vt2", "js": "JSON.stringify(UiDo.vi_tri())"})
    b += [{"ten": "xem_ghi", "js": XEM_GHI, "cho_ms": 800}, {"ten": "xem_tat", "js": XEM_DOC},
          {"ten": "xem_bat", "js": XEM_BAT, "cho_ms": 800}, {"ten": "xem_5", "js": XEM_DOC},
          {"ten": "xem_dfps", "js": XEM_FPS, "cho_ms": 800}, {"ten": "xem_8", "js": XEM_DOC},
          {"ten": "xem_dmax", "js": XEM_MAX, "cho_ms": 800}, {"ten": "xem_max", "js": XEM_DOC}, {"ten": "xem_opt", "js": XEM_OPT},
          {"ten": "xem_an", "js": XEM_AN, "cho_ms": 600}, {"ten": "xem_het", "js": XEM_DOC}]
    return b


@unittest.skipUnless(bocuc.CO_WEBKIT and HAVE_ARUCO, "khong co WebKit2GTK / broadwayd – BO CUC CHUA DUOC KIEM")
class TestBoCucAgvtag(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with ung_dung() as app:
            cls.kq = bocuc.chay(app, buoc())

    def test_khong_vi_pham(self):
        loi = {}
        for (rong, ten), kq in self.kq.items():
            if ten.startswith(("light", "dark")):
                self.assertIsInstance(kq, list, (rong, ten, kq))
                for v in kq:
                    loi.setdefault(v, []).append(f"{rong} {ten}")
        self.assertEqual([f"{v}  [{ds[0]}, +{len(ds) - 1}]" for v, ds in loi.items()], [])

    def test_chu_cho_dong_nhat_va_nut_live_o_moi_the(self):
        for rong, _ in bocuc.KHUNG:
            for gd in bocuc.GIAO_DIEN:
                d = {k: self.kq[rong, f"cho {gd} {k}"] for k in ("xm", "hc", "ch")}
                print(f"  {rong}px {gd}: " + " | ".join(f"{k}: {x['font']}" for k, x in d.items()))
                self.assertEqual(len({(x["font"], x["mau"], x["nen"]) for x in d.values()}), 1, (rong, gd, d))
                for k, x in d.items():
                    self.assertTrue(x["cho"] and x["nut"] and x["fps"], (rong, gd, k, x))
                    self.assertEqual(x["k"], k)
                xm, hc = d["xm"], d["hc"]
                self.assertFalse(any(xm[i] for i in ("chuthich", "dong", "chay", "robot")), (rong, gd, xm))
                self.assertTrue(hc["chuthich"] and hc["dong"] and hc["chay"] and hc["robot"], (rong, gd, hc))

    def test_the_xem_chi_keo_luong_khi_live_bat(self):
        for rong, _ in bocuc.KHUNG:
            k = lambda t: self.kq[rong, t]                       # noqa: E731
            self.assertEqual((k("xem_tat")["luong"], k("xem_tat")["coAnh"]), ([], False), "Live tắt: không mở /stream.mjpg")
            self.assertEqual(len(k("xem_5")["luong"]), 1, rong)
            self.assertIn("/stream.mjpg?fps=5&", k("xem_5")["luong"][0])
            self.assertEqual(k("xem_5")["nut"], "Tắt Live")
            l8 = k("xem_8")["luong"]                  # cổng giả đóng nên luồng báo lỗi và nối lại ở nhịp sau: không đếm đúng số
            self.assertGreater(len(l8), 1, "đổi FPS phải nối lại")
            self.assertIn("/stream.mjpg?fps=8&", l8[-1])
            self.assertTrue(all("fps=5&" in u for u in l8[:1]))
            lm = k("xem_max")["luong"][-1]            # MAX: nối lại KHÔNG kèm ?fps
            self.assertIn("/stream.mjpg?t=", lm)
            self.assertNotIn("fps=", lm)
            opt = k("xem_opt")
            self.assertEqual((opt["o"][0], opt["o"][-1], opt["v"], opt["ls"]), ("1", "MAX", "max", "max"))
            self.assertIn("8", opt["o"])
            self.assertEqual((k("xem_het")["coAnh"], k("xem_het")["nut"]), (False, "Bật Live"), "ẩn tab phải ngắt")
            self.assertEqual(k("xem_het")["tagview"], 0, "thẻ Xem không nối /overlay.mjpg")

    def test_khong_xo_lech(self):
        for rong, _ in bocuc.KHUNG:
            a, b = self.kq[rong, "vt1"], self.kq[rong, "vt2"]
            self.assertTrue(a)
            self.assertEqual([f"{k}: {a[k]} -> {b[k]}" for k in a
                              if k in b and any(abs(x - y) > 1 for x, y in zip(a[k], b[k]))], [], rong)


if __name__ == "__main__":
    unittest.main()
