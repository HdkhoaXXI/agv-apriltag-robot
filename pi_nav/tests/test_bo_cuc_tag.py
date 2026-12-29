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
from concurrent.futures import ThreadPoolExecutor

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
    import che_do
    import tu_chinh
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
    tep_cd, che_do.TEP = che_do.TEP, os.path.join(tmp, "che_do.json")
    stream, loc_status = tv.app.view_functions["overlay_stream"], tv.loc_service.status
    try:
        cam = v4l2mon.SimCamera()
        tv.S.mon = v4l2mon.V4l2Monitor("sim", folder=os.path.join(tmp, "v4l2"), stats_fn=lambda: {},
                                       read_fn=cam.read, set_fn=cam.set)
        tv.S.tc = tu_chinh.TuChinh(tv.S.mon, None)           # trạng thái dựng sẵn ở GIA_TC, không dò thật
        tv.S.odo_fn = None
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
        che_do.TEP = tep_cd
        shutil.rmtree(tmp, ignore_errors=True)


MO_KHU = """(function (k) {
  document.getElementById('khu-' + k).click();
  document.querySelectorAll('details').forEach(d => { d.open = true; });
  ['pl-huong-hang', 'loc-confirm'].forEach(i => { document.getElementById(i).hidden = false; });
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


# thẻ Cấu hình ở chế độ Agent tự chỉnh: đang dò (chữ dài nhất) rồi xong (bảng trước / sau đủ 7 control đổi)
GIA_TC = """(function (xong) {
  if (!window.__fetch0) window.__fetch0 = window.fetch;
  const so = { diem: 2095.4, so_tag: 2, margin: 88.5, chieu_lai_px: 0.31, rung_mm: 12.5, chay_pt: 12.3, toi_pt: 10.1, sang_tb: 128, fps: 30.6 };
  const ten = ["Chế độ phơi", "Phơi sáng", "Gain", "Độ sáng", "Tương phản", "Gamma", "Độ nét"];
  const kq = { truoc: so, mac_dinh: so, sau: so, ghi_chu: "driver không có mặc định, giữ nguyên: Gamma",
    bang: ten.slice(1).map((t, i) => ({ name: "c" + i, ten: t, cu: 4999, mac_dinh: i ? 313 : null, moi: -128, cham: { cu: "cuối thang", mac_dinh: "", moi: "đầu thang" } })),
    tot_hon: true, da_ap_dung: xong === 2, file: "v4l2_241226_213015_tu_chinh.json", so_thu: 42, giay: 118,
    doi: ten.map((t, i) => ({ name: i ? "c" + i : "auto_exposure", ten: t, cu: i ? 4999 : 3, moi: i ? -128 : 1 })) };
  const tc = xong ? { trang_thai: "xong", tien_do: 100, buoc: "", loi: "", kq: kq }
    : { trang_thai: "dang_do", tien_do: 47, buoc: "mặc định không thấy tag, dò từ bộ đang nạp · vòng 1/2: Tương phản = 45", loi: "", kq: null };
  window.fetch = (u, o) => String(u).indexOf('/api/v4l2/che_do') < 0 ? window.__fetch0(u, o)
    : Promise.resolve(new Response(JSON.stringify({ ok: true, che_do: 'agent', su_kien: [], tu_chinh: tc })));
  v4l2Agent.nap();
})(%d); 'ok'"""
DO_TC = """(function () {
  const g = i => document.getElementById(i), v = i => !!(g(i) && g(i).getClientRects().length);
  return JSON.stringify({ nhan: g('v4-cd-nhan').textContent, tay: v('v4-tay'), td: v('tc-td'),
    dung: v('tc-dung') && !g('tc-dung').disabled, bat: !g('tc-bat').disabled, ap: v('tc-ap') && !g('tc-ap').disabled,
    mo: document.querySelectorAll('#v4l2-ctrls input:not(:disabled), #v4l2-ctrls select:not(:disabled)').length,
    n: document.querySelectorAll('#v4l2-ctrls input').length, chu: g('tc-chu').textContent, hang: g('tc-kq').querySelectorAll('tr').length });
})()"""
TRA_TC = "if (window.__fetch0) window.fetch = window.__fetch0; v4l2Agent.nap(); 'ok'"


def buoc_tc():
    """Chế độ + tự chỉnh camera: chạy ở một trang WebKit riêng, song song với `buoc()`."""
    b = [{"ten": "nap", "js": bocuc.doc_js(), "cho_ms": 2500}]
    for gd in bocuc.GIAO_DIEN:
        dat = "removeAttribute('data-theme')" if gd == "dark" else "setAttribute('data-theme', 'light')"
        b += [{"ten": "gd", "js": f"document.documentElement.{dat}; 'ok'"}, {"ten": "tra_tc", "js": TRA_TC, "cho_ms": 300},
              {"ten": "mo", "js": MO_KHU % "ch", "cho_ms": 1200}]
        b.append({"ten": f"tay {gd}", "js": DO_TC})                         # đang ở thẻ Cấu hình, chế độ Thủ công
        for xong, t in ((0, "do"), (1, "xong"), (2, "ap")):
            b.append({"ten": "gia_tc", "js": GIA_TC % xong, "cho_ms": 500})
            b.append({"ten": f"{gd} ch agent {t}", "js": "document.getElementById('v4-cd-chon').scrollIntoView(); JSON.stringify(UiDo.kiem())",
                      "anh": bocuc.anh(f"tag_{gd}_ch_agent_{t}")})
            b.append({"ten": f"tc {gd} {t}", "js": DO_TC})
    return b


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
            with ThreadPoolExecutor(2) as ex:
                a, b = ex.submit(bocuc.chay, app, buoc()), ex.submit(bocuc.chay, app, buoc_tc())
                cls.kq = {**b.result(), **a.result()}

    def test_khong_vi_pham(self):
        loi = {}
        for (rong, ten), kq in self.kq.items():
            if ten.startswith(("light", "dark")):
                self.assertIsInstance(kq, list, (rong, ten, kq))
                for v in kq:
                    loi.setdefault(v, []).append(f"{rong} {ten}")
        self.assertEqual([f"{v}  [{ds[0]}, +{len(ds) - 1}]" for v, ds in loi.items()], [])

    def test_che_do_agent_tu_chinh(self):
        for rong, _ in bocuc.KHUNG:
            for gd in bocuc.GIAO_DIEN:
                t, d, x, a = (self.kq[rong, k] for k in (f"tay {gd}", f"tc {gd} do", f"tc {gd} xong", f"tc {gd} ap"))
                self.assertEqual((t["nhan"], t["tay"], t["bat"], t["dung"], t["ap"]), ("Thủ công", True, False, False, False), t)
                self.assertGreater(t["mo"], 0)
                for k in (d, x, a):                       # thanh trượt vẫn hiện nhưng chỉ để xem
                    self.assertEqual((k["nhan"], k["tay"], k["mo"]), ("Agent tự chỉnh", False, 0), k)
                    self.assertGreater(k["n"], 0)
                self.assertEqual((d["td"], d["dung"], d["bat"], d["ap"]), (True, True, False, False), d)
                self.assertIn("47 %", d["chu"])
                self.assertEqual((x["td"], x["bat"], x["ap"], x["hang"]), (False, True, True, 17), x)
                self.assertEqual((a["ap"], "tu_chinh.json" in a["chu"]), (False, True), a)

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


# Đo và hiệu chuẩn: 4 mục nhỏ (mỗi lúc một mục mở) + gập hết; đo ở 360 / 620 / 900 / 1440
KHUNG_HC = [q for q in ([360, 740], [620, 800], [900, 800], [1440, 900])
            if os.environ.get("UI_RONG", str(q[0])) == str(q[0])]          # UI_RONG=360: chỉ chạy một khổ (chia việc)
HC_GAP = """(function () {
  document.getElementById('khu-hc').click();
  document.querySelectorAll('details').forEach(d => { d.open = false; });
  document.getElementById('hc-ext').open = document.getElementById('tk-box').open = true; return 'ok'; })()"""
HC_MO = """(function (c) { document.getElementById('hc-c' + c).open = true; return 'ok'; })(%d)"""
# mục 3 (Tự do): số thước dài nhất; mục 4: thêm chọn Tag 5 ở nền tối, khối ô nhập dời sang đó
HC_DO = """(function (muc) {
  const sang = document.documentElement.getAttribute('data-theme') === 'light', hang = document.getElementById('cal-tags');
  if (hang.children.length < 15) ['Tag 7', 'Tag 8', 'Tag 9', 'Tag 10', 'Tag 11', 'a', 'b', 'c', 'd'].forEach(t => {     // phòng thật: 11 tag, 4 mốc
    const b = document.createElement('button'); b.textContent = t; b.className = t.length > 1 ? '' : 'moc';
    if (t === 'Tag 7') b.innerHTML += '<span class="nk-dau">⚠</span>'; hang.insertBefore(b, hang.lastChild); });
  if (muc === 4 && !sang) [...document.querySelectorAll('#cal-tags button')].find(b => b.textContent.startsWith('Tag 5')).click();
  ['Lx', 'Ly', 'Rx', 'Ry'].forEach((n, k) => { document.getElementById('pl-' + n).value = [1547, 1670, 1497, 1484][k]; });
  document.getElementById('gap-map').open = document.getElementById('hc-ds3-box').open = false; return 'ok'; })(%d)"""
HC_CUON = "document.getElementById('%s').scrollIntoView(); 'ok'"
HC_DOC = """JSON.stringify({ mo: [1, 2, 3, 4].filter(c => document.getElementById('hc-c' + c).open),
  dau: [1, 2, 3, 4].map(c => document.getElementById('hc-c' + c).querySelector('summary').innerText.replace(/\\s+/g, ' ').trim()),
  dang: document.getElementById('hc-dang').textContent, ly: document.getElementById('hc-ly').textContent,
  hang: document.querySelectorAll('#hc-bang tr').length, cho: localStorage.getItem('agvtag.hc.mo'),
  anh: (r => r.top >= -1 && r.bottom <= innerHeight + 1)(document.getElementById('imgwrap').getBoundingClientRect()) })"""
# thông báo dài nhất hiện ra: ô nhập và nút không được dịch
HC_VT = "JSON.stringify(UiDo.vi_tri('#hc-ext'))"
HC_BAO = """[1, 2, 3].forEach(c => { const tb = document.getElementById(c === 3 ? 'pl-msg' : 'hc-tb' + c);
  tb.textContent = 'Không ghi: góc tag rung 9,9 px giữa các khung. '.repeat(6);
  document.getElementById('hc-lech' + c).textContent = 'Camera lệch thước 123 mm. '.repeat(20); });
  SaiSo.ve({ luot: { diem: 'TUDO', gio: '10:00:01', tuoi_s: 9999, moi: true }, ly_do: 'Xe đã đi chỗ khác sau khi đo. '.repeat(8) });
  document.getElementById('so-tb').textContent = 'Không ghi: lượt đo đã quá 10 phút. '.repeat(5);
  document.getElementById('do-thay').textContent = 'Thấy: không tag nào · đang thấy: ID10';
  document.getElementById('hc-ap-tb').textContent = 'Đã ghi (sao lưu apriltag.yaml.bak). '.repeat(5); 'ok'"""

HC_XOA_BAO = """['pl-msg', 'hc-tb1', 'hc-tb2', 'so-tb', 'hc-ap-tb'].forEach(i => {
  document.getElementById(i).textContent = ''; }); 'ok'"""


# kết quả đủ đề xuất, chữ dài nhất (bấm một ô "Ghi" để trang hỏi lại)
HC_DU = """(function () {
  const goc = window.fetch, s = { rms_mm: 28.4, rms_deg: 1.93, max_mm: 129, max_deg: 12.4, n: 9 };
  const ten = ['x_m', 'y_m', 'z_m', 'roll_deg', 'pitch_deg', 'yaw_deg'];
  window.fetch = (u, o) => String(u).indexOf('/api/ext/ket_qua') < 0 ? goc(u, o) : Promise.resolve(new Response(JSON.stringify({ ok: true,
    mo: true, ly_do: [], cheo: { truoc: s, sau: s }, rms_px: [12.34, 0.45], cond: 128, tag_nghi: [{ id: 10, doc_mm: -20, vuong_mm: 3, cao_mm: -12, mm: 24, n: 3 },
      { id: 11, doc_mm: 14, vuong_mm: 0, cao_mm: 2, mm: 14, n: 1 }], canh_thang: 'Có mẫu cách 2 lệch thang đo hơn 1 %: xem lại cạnh tag hoặc intrinsic.',
    hang: ten.map((t, i) => ({ ten: t, cu: i < 3 ? 0.143 : -14.8, moi: i < 3 ? 0.151 : -13.25, doi: i < 3 ? 0.008 : 1.55, sai: i < 3 ? 0.0024 : 0.14,
      nguon: 'Cách 1 + 3', ghi_chu: '', de_xuat: true })) })));
  document.querySelector('#hc-bang input').click(); return 'ok'; })()"""


def buoc_hc(gd):
    """Một giao diện = một trang WebKit riêng (chạy song song)."""
    b = [{"ten": "nap", "js": bocuc.doc_js(), "cho_ms": 2500}]
    for gd in (gd,):
        dat = "removeAttribute('data-theme')" if gd == "dark" else "setAttribute('data-theme', 'light')"
        b += [{"ten": "gd", "js": f"document.documentElement.{dat}; 'ok'"}, {"ten": "gap", "js": HC_GAP, "cho_ms": 2500}]
        b += [{"ten": "cuon", "js": HC_CUON % "hc-ext", "cho_ms": 300},
              {"ten": f"{gd} gap", "js": "JSON.stringify(UiDo.kiem())", "anh": bocuc.anh(f"hc_{gd}_gap")}, {"ten": f"doc {gd} gap", "js": HC_DOC}]
        for c in (1, 2, 3, 4):
            b += [{"ten": "mo", "js": HC_MO % c, "cho_ms": 900}, *([{"ten": "do", "js": HC_DO % c, "cho_ms": 900}] if c > 2 else []), {"ten": "cuon", "js": HC_CUON % f"hc-c{c}", "cho_ms": 300},
                  {"ten": f"{gd} c{c}", "js": "JSON.stringify(UiDo.kiem())", "anh": bocuc.anh(f"hc_{gd}_c{c}")},
                  {"ten": f"doc {gd} c{c}", "js": HC_DOC}, {"ten": f"{gd} c{c} tip", "js": "JSON.stringify(UiDo.tip('#hc-ext'))"}]
            if c > 2:                                             # phần dưới của mục dài
                b += [{"ten": "cuon", "js": HC_CUON % ("pl-hc" if c == 3 else "so-kq"), "cho_ms": 300},
                      {"ten": f"{gd} c{c}b", "js": "JSON.stringify(UiDo.kiem('#hc-ext'))", "anh": bocuc.anh(f"hc_{gd}_c{c}b")},
                      {"ten": "phan", "js": "document.getElementById('%s').open = true; 'ok'" % ("gap-map" if c == 3 else "dt-box"), "cho_ms": 1500},
                      {"ten": "cuon", "js": HC_CUON % ("gap-map" if c == 3 else "dt-box"), "cho_ms": 300},
                      {"ten": f"{gd} c{c}d", "js": "JSON.stringify(UiDo.kiem())", "anh": bocuc.anh(f"hc_{gd}_c{c}d")}]
        b += [{"ten": "cuon", "js": HC_CUON % "hc-kq", "cho_ms": 300},
              {"ten": f"{gd} kq", "js": "JSON.stringify(UiDo.kiem())", "anh": bocuc.anh(f"hc_{gd}_kq")}]
    for gd in (gd,):
        b += [{"ten": "du", "js": HC_DU, "cho_ms": 700},
              {"ten": "cuon", "js": HC_CUON % "hc-kq", "cho_ms": 200},
              {"ten": f"{gd} du", "js": "JSON.stringify(UiDo.kiem())", "anh": bocuc.anh(f"hc_{gd}_du")}]
    # thông báo dài nhất ở cả bốn mục: đo từng mục đang mở
    for c in (1, 2, 3, 4):
        b += [{"ten": "tra", "js": HC_XOA_BAO}, {"ten": "mo", "js": HC_MO % c, "cho_ms": 500}, {"ten": f"vt1 {gd} {c}", "js": HC_VT},
              {"ten": "bao", "js": HC_BAO}, {"ten": f"vt2 {gd} {c}", "js": HC_VT}]
    return b


@unittest.skipUnless(bocuc.CO_WEBKIT and HAVE_ARUCO, "khong co WebKit2GTK / broadwayd – BO CUC CHUA DUOC KIEM")
class TestHieuChuan(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import time
        import hieu_chuan as hc
        import app as tv
        with ung_dung() as app:
            from tests.test_giai_ext import P0, VI_TRI, mau_gia
            S, K = tv.S, tv.S.plan_K
            nay, t = {**hc.dau(S.cfg, K), "khung": ""}, S.cfg.tags[5]
            for k, m in enumerate(mau_gia(0, P0, VI_TRI[:4])):          # mẫu giả đủ 3 cách, có một mẫu cũ khác khung xe
                x, y, th = m["that"]
                nen = {"gio": "26/12 21:0%d" % k, **nay, "khung": "" if k else "V10", "size_mm": 168.5, "z_tag_mm": 482, "so_khung": 30, "std_px": 0.2}
                hc.luu(S.data_root, [{**nen, "id": f"a{k}", "cach": 3, "tag_id": i, "x_that": round(1000 * x), "y_that": round(1000 * y),
                                      "th_that": round(math.degrees(th), 1), "kc_banh_mm": 192, **dict(zip(hc.GOC, g.ravel()))} for i, g in m["goc"].items()])
                uv = dict(zip(hc.GOC, [280, 200, 365, 200, 365, 285, 280, 285]))
                if k < 3:
                    hc.luu(S.data_root, [{**nen, **uv, "id": f"b{k}", "cach": 1, "tag_id": 99, "tag_roi": 1, "dx_px": 1, "dy_px": 2, "dist_m": 1.0,
                                          "roll_deg": 0.65, "pitch_deg": -0.21}])
                    hc.luu(S.data_root, [{**nen, **uv, "id": f"c{k}", "cach": 2, "tag_id": 5, "tag_roi": 0, "kinh_mm": 1000, "truc_mm": 1143,
                                          "cam_mm": 1004.0, "lech_pt": 0.4, "goc_deg": 0.5, "x_m": 0.143, "dist_m": 1.004}])
            do = {"rong": 192, "Lx": 1547, "Ly": 1670, "Rx": 1497, "Ry": 1484, "huong": 0}      # lượt đo thật qua API, thư mục tạm
            S.t_diag = time.monotonic() + 1e6
            for diem in ("ID5", "TUDO"):
                r = app.test_client().post("/api/do/luu", json={"diem": diem, "ghi_chu": "ghi chú khá dài để thử bề rộng bảng", **do}).get_json()
                assert r["ok"], r
            for u in ("trang_thai", "ket_qua"):                           # phép giải 1–3 s: tính sẵn, trang chỉ đọc lại
                assert app.test_client().get("/api/ext/" + u).get_json()["ok"]
            S.t_diag = time.monotonic() + 1e6                            # Live "còn mới" suốt lúc đo
            with ThreadPoolExecutor(3) as ex:                     # mỗi khổ × giao diện một trang WebKit riêng
                cls.kq = {k: v for r in ex.map(
                    lambda q: bocuc.chay(app, buoc_hc(q[1]), khung=[q[0]]), [(k, g) for k in KHUNG_HC for g in bocuc.GIAO_DIEN]) for k, v in r.items()}

    def test_khong_vi_pham(self):
        loi = {}
        for (rong, ten), kq in self.kq.items():
            if ten.startswith(("light", "dark")):
                self.assertIsInstance(kq, list, (rong, ten, kq))
                for v in kq:
                    loi.setdefault(v, []).append(f"{rong} {ten}")
        self.assertEqual([f"{v}  [{ds[0]}, +{len(ds) - 1}]" for v, ds in loi.items()], [])

    def test_mot_muc_mo_dau_muc_du_thong_tin_va_anh_luon_thay(self):
        for rong, _ in KHUNG_HC:
            for gd in bocuc.GIAO_DIEN:
                d = self.kq[rong, f"doc {gd} gap"]
                self.assertEqual((d["mo"], d["hang"]), ([], 7), d)
                self.assertEqual(len(d["dau"]), 4)
                for c, ten in enumerate(("Tâm camera trùng tâm tag ra roll, pitch 2/3 mẫu · đang làm",
                                         "Camera cách tag 1 m ra x, kiểm thang đo 2/3 mẫu · đang làm",
                                         "Đo xe bằng thước ra yaw, y, tinh chỉnh số còn lại 3/6 vị trí · đang làm",
                                         "Kiểm tra sai số chỉ xem và ghi CSV, không đổi tham số")):
                    self.assertEqual(d["dau"][c], f"{c + 1}. {ten}")
                self.assertIn("Chưa áp dụng được: Cách 3 còn thiếu 3 vị trí", d["ly"])
                self.assertRegex(d["dang"], r"^x \d+ · y .* yaw")
                for c in (1, 2, 3, 4):
                    d = self.kq[rong, f"doc {gd} c{c}"]
                    self.assertEqual((d["mo"], d["cho"]), ([c], str(c)), rong)
                    if rong == 1440:
                        self.assertTrue(d["anh"], "màn rộng: ảnh camera phải luôn nhìn thấy")

    def test_thong_bao_khong_day_o_nhap_va_nut(self):
        for rong, _ in KHUNG_HC:
            for gd in bocuc.GIAO_DIEN:
                for c in (1, 2, 3, 4):
                    a, b = self.kq[rong, f"vt1 {gd} {c}"], self.kq[rong, f"vt2 {gd} {c}"]
                    self.assertEqual([f"{k}: {a[k]} -> {b.get(k)}" for k in a if a[k] != b.get(k)], [], (rong, gd, c))


@unittest.skipUnless(bocuc.CO_WEBKIT and HAVE_ARUCO, "khong co WebKit2GTK / broadwayd / aruco – BO CUC CHUA DUOC KIEM")
class TestNutChuyenTrang(unittest.TestCase):
    def test_nut_sang_agv_map_360_1440(self):
        from tests.test_chuyen_trang import DO_NUT, muon
        b = [{"ten": "nap", "js": bocuc.doc_js(), "cho_ms": 1500}]
        for gd in bocuc.GIAO_DIEN:
            dat = "removeAttribute('data-theme')" if gd == "dark" else "setAttribute('data-theme', 'light')"
            b += [{"ten": "gd", "js": f"document.documentElement.{dat}; 'ok'"},
                  {"ten": gd, "js": DO_NUT, "cho_ms": 200, "anh": bocuc.anh("chuyen_live_" + gd)}]
        with ung_dung() as app:
            kq = bocuc.chay(app, b)
        for rong in (360, 1440):
            for gd in bocuc.GIAO_DIEN:
                self.assertEqual(kq[rong, gd], muon(rong, "agv-live", "agv-map", "AGV Map"), (rong, gd))


# Không vùng trống + không nhảy ở 390 / 1280: cùng trang, bốn bộ dữ liệu (rỗng, thường, nhiều tag, mất kết nối) rồi thông báo nổi
GIA_DL = """(function (kieu) {
  if (!window.__f0) window.__f0 = window.fetch;
  const J = x => new Response(JSON.stringify(x), { headers: { 'Content-Type': 'application/json' } });
  const doi = { tuong_x: 1355, phia_x: -1, tuong_y: -1575, phia_y: 1, ngan: 'tường ID4, ID5, ID10 và tường ID3, ID9' };
  const LECH = { rong: { ok: true, live: false, tags: [], cam: null, cham: null },
    thuong: { ok: true, live: true, tags: [5], cam: { x: 0, y: 0, th: 0 }, cham: null, x: 0, y: 0, th: 0, kc: 192, lech_banh: false, lech_mm: 3, lech_deg: .1, qua: false, khac_huong: false, doi: null },
    nhieu: { ok: true, live: true, tags: [1, 2, 3, 4, 5], cam: { x: 0, y: 0, th: 0 }, cham: null, x: -1234, y: -1234, th: -178.8, kc: 999, lech_banh: true, lech_mm: 1430, lech_deg: 178.8, qua: true, khac_huong: true, doi: doi } };
  window.fetch = (u, o) => {
    u = String(u);
    if (u.indexOf('/api/ext/lech') >= 0) return kieu === 'mat' ? Promise.reject(new Error('mất mạng')) : u.indexOf('cach=3') < 0 ? Promise.resolve(J({ ok: false, error: 'camera chưa thấy tag này, đưa tag lọt trọn khung ảnh rồi thử lại' })) : Promise.resolve(J(LECH[kieu]));
    if (u.indexOf('/api/do/so') >= 0) return kieu === 'mat' ? Promise.reject(new Error('x')) : Promise.resolve(J(kieu === 'thuong'
      ? { luot: { diem: 'TUDO', gio: '10:00:01', tuoi_s: 59, moi: true }, khong_ro: true, so: { ok: true, d_mm: 12, dyaw_deg: 1.2, dx_mm: -1000, dy_mm: 1000, conf: .91, tol_mm: 30, tol_deg: 3, conf_min: .6 } }
      : { luot: kieu === 'nhieu' ? { diem: 'ID11', gio: '10:00:01', tuoi_s: 9999, moi: false } : null, ly_do: kieu === 'nhieu' ? 'Xe đã đi chỗ khác sau khi đo (camera đổi 345 mm, 12,3°). Đo lại rồi xem.' : 'Chưa có lượt đo.' }));
    if (u.indexOf('/api/diag') < 0) return window.__f0(u, o);
    if (kieu === 'mat') return Promise.reject(new Error('mất mạng'));
    return window.__f0(u, o).then(r => r.json()).then(d => {
      const t = d.diag.tags[0], g = d.diag;
      if (kieu === 'rong') Object.assign(g, { tags: [], pose: null, camera: null, principal: null, n_det: 0, n_used: 0 });
      if (kieu === 'nhieu') { g.tags = [1, 2, 3, 4, 5, 6, 7].map(id => Object.assign({}, t, { id: id, accepted: false, reason_short: 'sai số chiếu lại quá lớn' })); d.err = 'lỗi luồng ảnh camera rất dài '.repeat(6); }
      return J(d); });
  };
  return 'ok';
})('%s')"""
DO_DL = "JSON.stringify({ vt: UiDo.vi_tri('main'), trong: UiDo.trong(), loi: UiDo.kiem() })"
NOI_HIEN = """(function () {
  const ds = [...document.querySelectorAll('#noi-bao .nb-o > div')];
  ds.forEach((e, k) => { e.className = k ? '' : 'err'; e.textContent = k < 2 ? 'Không ghi: góc tag rung 9,9 px giữa các khung. '.repeat(3) : ''; }); return 'ok'; })()"""
NOI_DO = """(function () {
  const o = [...document.querySelectorAll('#noi-bao .nb-o')].filter(e => e.getClientRects().length), r = document.getElementById('noi-bao').getBoundingClientRect();
  const kq = { n: o.length, trong: r.left >= 0 && r.right <= innerWidth && r.top >= 0 && r.bottom <= innerHeight, vt: UiDo.vi_tri('main') };
  o[0].querySelector('.nb-dong').click();
  kq.dong = o[0].hidden; return JSON.stringify(kq);
})()"""
KHUNG_TRONG = [q for q in ([390, 800], [1280, 800]) if os.environ.get("UI_RONG", str(q[0])) == str(q[0])]


@unittest.skipUnless(bocuc.CO_WEBKIT and HAVE_ARUCO, "khong co WebKit2GTK / broadwayd – BO CUC CHUA DUOC KIEM")
class TestKhongVungTrong(unittest.TestCase):
    def test_du_lieu_doi_khong_nhay_khong_vung_trong(self):
        canh = [("hc", "document.getElementById('khu-hc').click();" + HC_GAP)] + \
               [(f"c{c}", HC_MO % c + ";" + HC_DO % 3) for c in (1, 2, 3, 4)] + [("ch", "document.getElementById('khu-ch').click(); 'ok'")]
        b = [{"ten": "nap", "js": bocuc.doc_js(), "cho_ms": 2500}]
        for ten, js in canh:
            b.append({"ten": "mo", "js": js, "cho_ms": 900})
            for kieu in ("thuong", "rong", "nhieu", "mat"):
                b += [{"ten": "dl", "js": GIA_DL % kieu, "cho_ms": 1900 if ten == "c4" else 1500},
                      {"ten": f"{ten} {kieu}", "js": DO_DL, "anh": bocuc.anh(f"trong_{ten}_{kieu}")}]
        b += [{"ten": "noi", "js": NOI_HIEN, "cho_ms": 200}, {"ten": "noi_do", "js": NOI_DO, "anh": bocuc.anh("trong_noi_bao")}]
        with ung_dung() as app:
            with ThreadPoolExecutor(2) as ex:                          # mỗi khổ một trang WebKit, chạy cùng lúc
                kq = {}
                for r in ex.map(lambda q: bocuc.chay(app, b, khung=[q]), KHUNG_TRONG):
                    kq.update(r)
        loi = []
        for rong, _ in KHUNG_TRONG:
            for ten, _js in canh:
                goc = kq[rong, f"{ten} thuong"]
                for kieu in ("thuong", "rong", "nhieu", "mat"):
                    d = kq[rong, f"{ten} {kieu}"]
                    self.assertIsInstance(d, dict, (rong, ten, kieu, d))
                    loi += [f"{rong} {ten} {kieu}: {v}" for v in d["trong"] + d["loi"]]
                    loi += [f"{rong} {ten} {kieu} nhảy {k}: {v} -> {d['vt'][k]}" for k, v in goc["vt"].items()
                            if k in d["vt"] and any(abs(x - y) > 1 for x, y in zip(v, d["vt"][k]))]
            n = kq[rong, "noi_do"]
            self.assertEqual((n["n"], n["trong"], n["dong"]), (2, True, True), rong)
            self.assertEqual(n["vt"], kq[rong, "ch mat"]["vt"], rong)              # thông báo nổi không đẩy gì
        self.assertEqual(loi, [], "\n".join(loi))


if __name__ == "__main__":
    unittest.main()
