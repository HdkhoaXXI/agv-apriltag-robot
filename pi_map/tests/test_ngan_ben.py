# -*- coding: utf-8 -*-
"""Ngăn kéo đổi bên (nút < / >): chỉ đổi chỗ, không mất việc đang làm dở; nhớ bên; đủ cách đóng; bố cục hai bên."""
import json
import unittest

import test_js_dom as dom
import ui_trang
from test_bo_cuc_map import DO_JS, bocuc

CO = "KHONG CO WebKit2GTK / broadwayd – BO CUC CHUA DUOC KIEM"


@unittest.skipIf(dom.MiniRacer is None, "khong co py_mini_racer – JS CHUA KIEM")
class TestNho(unittest.TestCase):
    ctx = dom.TestTrangTrongV8.ctx

    def trang(self, c):
        return json.loads(c.eval('(function () { var b = document.getElementById("btn-drawer"); return JSON.stringify('
                                 '[document.body.classList.contains("ngan-trai"), b.title, b.attrs["aria-label"], uiPanel]); })()'))

    def test_mac_dinh_phai_doi_ben_va_nho_sau_tai_lai(self):
        c = self.ctx(ls={"agvmap.ui.panel": "show", "agvmap.ui.open": "1"})
        c.eval("__boot(); var __sp = 0, __g = setPanel; setPanel = function (a, b) { __sp++; return __g(a, b); };")
        TRAI, PHAI = ["Chuyển menu sang trái"] * 2, ["Chuyển menu sang phải"] * 2
        self.assertEqual(self.trang(c), [False] + TRAI + ["show"])
        c.eval('document.getElementById("btn-drawer").fire("click")')
        self.assertEqual(self.trang(c), [True] + PHAI + ["show"])
        self.assertEqual(c.eval("__sp"), 0)
        nho = json.loads(c.eval("JSON.stringify(__LS)"))
        self.assertEqual((nho["agvmap.ui.ben"], nho["agvmap.ui.panel"], nho["agvmap.ui.open"]), ("trai", "show", "1"))
        c2 = self.ctx(ls=nho)                                    # tải lại trang
        self.assertEqual(self.trang(c2), [True] + PHAI + ["show"])
        c2.eval('document.getElementById("btn-drawer").fire("click")')
        self.assertEqual(self.trang(self.ctx(ls=json.loads(c2.eval("JSON.stringify(__LS)")))), [False] + TRAI + ["show"])

    def test_dang_dong_doi_ben_van_dong_va_localStorage_loi(self):
        for kw in ({"ls": {"agvmap.ui.open": "0"}}, {"ls_throw": True}):
            c = self.ctx(**kw)
            c.eval("__boot(); setPanel(''); document.getElementById('btn-drawer').fire('click')")
            self.assertEqual(self.trang(c)[::3], [True, ""])

    def test_phim_d(self):
        c = self.ctx()
        c.eval('__boot(); setPanel("ctl"); document.getElementById("btn-drawer").fire("click");')
        self.assertEqual([c.eval('document.fire("keydown", { key: "d" }); uiPanel') for _ in range(2)], ["", "map"])



# Trang thật: đổi bên ở từng trạng thái đang làm dở, rồi bốn cách đóng
DO_DANG = """(function () {
  if (liveSrc) { liveSrc.close(); liveSrc = null; }
  stopPoll(); hoiHuy('thu'); ctlConfirmClose(); ctlPoseWhy = () => ''; shapes = [];
  const goi = []; window.fetch = (u, o) => { if (o && o.method && o.method !== 'GET') goi.push(u); return new Promise(() => {}); };
  const nut = document.getElementById('btn-drawer'), ra = { doi: {}, dong: {} };
  let sp = 0; const goc = setPanel; setPanel = (a, b) => { sp++; return goc(a, b); };
  const xem = () => JSON.stringify([uiPanel, drawer.classList.contains('open'), tkNhap, typeof undoStack !== 'undefined' && undoStack.length, currentTool,
    drawing, vttMo, vttCach, vttBuoc, ['ctl-px', 'ctl-py', 'ctl-pth'].map(i => document.getElementById(i).value), ctlPicking, shapes, selectedIdx,
    ctlList, ctlLocked, quyenGiu, view.scale, view.panX, view.panY, view.w, view.h, canvasToMm(view.w / 2, view.h / 2), goi.length]);
  const doi = ten => { const a = xem(); sp = 0; const kq = [];
    for (let n = 0; n < 2; n++) { nut.click(); kq.push(xem() === a, sp === 0, wrap.clientWidth === view.w,
      Math.abs(canvas.getBoundingClientRect().left - wrap.getBoundingClientRect().left) < 1); }
    ra.doi[ten] = kq.every(Boolean); };
  setPanel('', false); view = Object.assign({}, view, { panX: 321, panY: -123, scale: .2 }); draw(); doi('dong');
  for (const p of ['map', 'draw', 'tag', 'show', 'evt', 'ctl', 'sim']) { setPanel(p, false); doi('mo ' + p); }
  setPanel('map', false); mapData.readonly = false; mapFile = 'thu.json'; tkNap(); tkSua(); tkbApDung('tuong', 'dai', 0, 0);
  ra.co_nhap = !!tkNhap; doi('nhap tuong'); ra.con_nhap = !!tkNhap; tkBoNhap();
  setPanel('draw', false); setTool('poly'); drawing = { type: 'poly', points: [[0, 0], [100, 100]] }; doi('dang ve'); setTool('');
  setPanel('ctl', false); vttDong(); vttPoseBam(); vttBam('map'); vttDien(100, -200, 90, 'ô'); setPanel('ctl', false);
  ra.co_pose = vttMo; doi('dat pose'); ra.con_pose = vttMo; vttDong();
  // các cách đóng, ở cả hai bên
  const vao = () => { const r = canvas.getBoundingClientRect();
    for (let y = r.top + 5; y < r.bottom; y += 9) for (let x = r.left + 3; x < r.right; x += 9) if (document.elementFromPoint(x, y) === canvas) return [x, y]; };
  const chuot = (l, x, y) => canvas.dispatchEvent(new MouseEvent(l, { bubbles: true, cancelable: true, button: 0, clientX: x, clientY: y }));
  const phim = k => document.dispatchEvent(new KeyboardEvent('keydown', { key: k, bubbles: true }));
  for (const ben of ['phai', 'trai']) {
    if (document.body.classList.contains('ngan-trai') !== (ben === 'trai')) nut.click();
    const kq = {};
    setPanel('evt', false); const q = vao(); if (q) { chuot('mousedown', ...q); chuot('mouseup', ...q); } kq.ban_do = uiPanel;
    setPanel('evt', false); const b = document.querySelector('.rail-btn[data-panel=evt]'), r = b.getBoundingClientRect();
    const t = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2); (t && t.closest('button') || nut).click(); kq.the = uiPanel;
    setPanel('evt', false); phim('Escape'); kq.esc = uiPanel;
    setPanel('evt', false); phim('d'); kq.d = uiPanel; phim('d'); kq.d_mo = uiPanel !== '';
    ra.dong[ben] = kq;
  }
  ra.goi = goi; setPanel = goc;
  return JSON.stringify(ra);
})()"""

# Một trạng thái: bên + thẻ đang mở ('' = đóng). Trả về danh sách lỗi.
KIEM = """(function (trai, p, chan_doan) {
  if (document.body.classList.contains('ngan-trai') !== trai) document.getElementById('btn-drawer').click();
  setPanel(p, false);
  const loi = [], R = e => e.getBoundingClientRect(), hep = innerWidth <= 900;
  const thay = (e, ten) => { const r = R(e), t = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
    if (!r.width || r.left < -.5 || r.right > innerWidth + .5 || !(t === e || e.contains(t))) loi.push(ten + ' bi che'); };
  for (const i of ['noi-pause', 'noi-stop', 'btn-drawer']) thay(document.getElementById(i), i);
  const d = R(drawer), w = R(wrap), rail = [...document.querySelectorAll('.rail-btn')];
  if (rail.length !== 7) loi.push('thieu the');
  for (const b of rail) { thay(b, 'the ' + b.dataset.panel); const r = R(b), cs = getComputedStyle(b);
    if (Math.abs(trai ? r.left - d.right : r.right - d.left) > 1.5) loi.push('the khong sat mep ' + b.dataset.panel);
    const tron = trai ? [cs.borderTopRightRadius, cs.borderTopLeftRadius] : [cs.borderTopLeftRadius, cs.borderTopRightRadius];
    if (parseFloat(tron[0]) < 4 || parseFloat(tron[1]) !== 0) loi.push('bo goc sai'); 
    if (parseFloat(trai ? cs.borderLeftWidth : cs.borderRightWidth) !== 0) loi.push('vien sai'); }
  if (Math.abs(trai ? d.left : innerWidth - d.right) > 1) loi.push('ngan sai ben');
  if (p) { const h = document.querySelector('.panel[data-panel="' + p + '"] h2'), k = R(h).top - d.top;
    document.querySelector('.drawer-inner').scrollTop = 0; if (k < 0 || k > 12) loi.push('tieu de cach dinh ' + k); }
  if (!p || innerWidth >= 900) for (const b of document.querySelectorAll('#map-ctl button')) thay(b, b.id);
  if (!p || !hep) {                                     // thanh cạnh hình: hình ở sát hai mép và ở giữa
    for (const px of [10, view.w / 2, view.w - 10]) {
      const m = canvasToMm(px, view.h / 2); shapes = [shapeNorm({ type: 'rect', points: [[m[0] - 50, m[1] - 50], [m[0], m[1]]] })];
      shapeBarShow(0); const bar = document.getElementById('shape-bar'), q = R(bar);
      thay(document.getElementById('sb-lock'), 'sb-lock tai ' + Math.round(px));
      // ngăn bên trái: phần thanh nằm trong màn hình không bị ngăn / dãy thẻ che (tràn mép phải khi hình sát mép là việc có từ trước)
      if (trai) for (let x = q.left + 3; x < Math.min(q.right, innerWidth) - 3; x += 12) {
        const t = document.elementFromPoint(x, q.top + q.height / 2); if (!bar.contains(t)) { loi.push('thanh canh hinh bi che'); break; } } }
    shapes = []; shapeBarHide(); }
  draw();
  return JSON.stringify(loi.concat(UiDo.kiem('#topbar'), p ? UiDo.kiem('#drawer') : [], UiDo.kiem()));
})(%s, %s)"""


@unittest.skipUnless(bocuc.CO_WEBKIT, CO)
class TestDoiBen(unittest.TestCase):
    KHUNG = [[360, 740], [900, 800], [1440, 900]]

    def test_khong_mat_viec_dang_lam_va_du_cach_dong(self):
        with ui_trang.ung_dung() as app:
            kq = bocuc.chay(app, [{"ten": "nap", "js": DO_JS}, {"ten": "do", "js": DO_DANG}], khung=self.KHUNG)
        for rong, _ in self.KHUNG:
            d = kq[rong, "do"]
            self.assertIsInstance(d, dict, (rong, d))
            self.assertEqual({k: v for k, v in d["doi"].items() if not v}, {}, rong)
            self.assertEqual(len(d["doi"]), 11)
            self.assertEqual([d[k] for k in ("co_nhap", "con_nhap", "co_pose", "con_pose")], [True] * 4, rong)
            self.assertEqual(d["dong"], {b: {"ban_do": "", "the": "", "esc": "", "d": "", "d_mo": True} for b in ("phai", "trai")}, rong)
            self.assertEqual(d["goi"], [], rong)


def _bo_cuc(gd):
    @unittest.skipUnless(bocuc.CO_WEBKIT, CO)
    class T(unittest.TestCase):
        def test_hai_ben_moi_the(self):
            b = [{"ten": "nap", "js": DO_JS},
                 {"ten": "gd", "js": f"document.documentElement.setAttribute('data-theme', '{gd}'); apTheme('{gd}'); 'ok'"}]
            for trai in (False, True):
                for p in [""] + list(dom.PANELS):
                    ten = f"{'trai' if trai else 'phai'}_{p or 'dong'}"
                    b.append({"ten": ten, "js": KIEM % (json.dumps(trai), json.dumps(p)), "cho_ms": 150, "anh": bocuc.anh(f"ngan_{gd}_{ten}")})
            with ui_trang.ung_dung() as app:
                kq = bocuc.chay(app, b, khung=TestDoiBen.KHUNG)
            loi = {f"{k[0]} {k[1]}": v for k, v in kq.items() if k[1] not in ("nap", "gd") and v != []}
            self.assertEqual(loi, {}, "\n" + "\n".join(f"{k}: {v}" for k, v in loi.items()))
            self.assertEqual(len(kq), 3 * (2 + 2 * (1 + len(dom.PANELS))))
    return T


TestBoCucSang, TestBoCucToi = _bo_cuc("light"), _bo_cuc("dark")

if __name__ == "__main__":
    unittest.main()
