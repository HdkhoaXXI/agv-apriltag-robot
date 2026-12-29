# -*- coding: utf-8 -*-
"""Chú thích nổi (static/tip.js, dùng chung hai trang): chỉ hiện sau khi trỏ liên tục 5 s. V8 + DOM giả + đồng hồ giả."""
import json
import os
import unittest

try:
    from py_mini_racer import MiniRacer
except ImportError:
    MiniRacer = None

TIP = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tagview", "static", "tip.js")

DOM = r"""
var __gio = 0, __hen = {}, __so = 0, window = { innerHeight: 700, L: {}, addEventListener: function (t, f) { this.L[t] = f; } };
function setTimeout(f, ms) { __hen[++__so] = [__gio + ms, f]; return __so; }
function clearTimeout(n) { delete __hen[n]; }
function qua(ms) { __gio += ms; for (var n in __hen) if (__hen[n] && __hen[n][0] <= __gio) { var f = __hen[n][1]; delete __hen[n]; f(); } }
function getComputedStyle(e) { return { visibility: e.vis || "visible" }; }
function El(cha, title) { this.a = {}; this.con = []; this.style = {}; this.hidden = false; this.textContent = ""; this.nodeType = 1; this.tagName = "DIV";
  this.isConnected = true; this.thay = 1; this.cha = cha || null; if (cha) cha.con.push(this); if (title) this.a.title = title; }
El.prototype = {
  getAttribute: function (k) { return k in this.a ? this.a[k] : null; }, setAttribute: function (k, v) { this.a[k] = String(v); },
  hasAttribute: function (k) { return k in this.a; }, removeAttribute: function (k) { delete this.a[k]; },
  contains: function (e) { for (; e; e = e.cha) if (e === this) return true; return false; },
  closest: function (s) { if (s === "svg") return null; for (var e = this; e; e = e.cha) if ("title" in e.a || "data-tip" in e.a) return e; return null; },
  querySelectorAll: function () { var r = [], di = function (e) { e.con.forEach(function (c) { if ("title" in c.a) r.push(c); di(c); }); }; di(this); return r; },
  appendChild: function (e) { e.cha = this; this.con.push(e); return e; }, getClientRects: function () { return this.thay ? [1] : []; },
  getBoundingClientRect: function () { return { left: 10, top: 10, bottom: 30 }; }, offsetWidth: 50, offsetHeight: 20 };
var body = new El(), A = new El(body, "chú thích A"), A1 = new El(A), A2 = new El(A), B = new El(body, "chú thích B"), K = new El(body);
var LS = {}, document = { body: body, documentElement: body, readyState: "complete", nodeType: 9, createElement: function () { return new El(); },
  addEventListener: function (t, f) { (LS[t] = LS[t] || []).push(f); }, contains: function (e) { return body.contains(e); },
  querySelectorAll: function (s) { return body.querySelectorAll(s); } };
var __mo; function MutationObserver(f) { __mo = f; this.observe = function () {}; }
function ev(t, e, o) { (LS[t] || []).forEach(function (f) { f(Object.assign({ target: e, relatedTarget: null }, o)); }); }
var tro = K;
function den(e) { ev("pointerout", tro, { relatedTarget: e }); tro = e; ev("pointerover", e); }
function doi(e, chu) { e.a.title = chu; __mo([{ type: "attributes", target: e }]); }
function hop() { var h = body.con.filter(function (c) { return c.className === "tip-noi"; })[0]; return h && !h.hidden ? h.textContent : null; }
"""


@unittest.skipIf(MiniRacer is None, "khong co py_mini_racer – JS CHUA KIEM")
class TestTip(unittest.TestCase):
    def setUp(self):
        self.c = MiniRacer()
        self.c.eval(DOM)
        with open(TIP, encoding="utf-8") as f:
            self.c.eval(f.read())
        self.c.eval("var UiTip = window.UiTip;")

    def hop(self, js=""):
        return json.loads(self.c.eval(js + "; JSON.stringify(hop())"))

    def test_hang_so_va_go_title_ngay_khi_nap(self):
        self.assertEqual(self.c.eval("TIP_CHO_MS"), 5000)
        self.assertEqual(json.loads(self.c.eval("JSON.stringify([A.a, B.a.title === undefined])")),
                         [{"data-tip": "chú thích A", "aria-label": "chú thích A"}, True])

    def test_4_9_s_chua_hien_5_1_s_hien(self):
        self.assertIsNone(self.hop("den(A); qua(4900)"))
        self.assertEqual(self.hop("qua(200)"), "chú thích A")
        self.assertIsNone(self.hop("den(K)"))

    def test_di_chuyen_trong_cung_phan_tu_khong_dem_lai(self):
        self.assertIsNone(self.hop("den(A); qua(2000); den(A1); qua(2000); den(A2); qua(900)"))
        self.assertEqual(self.hop("den(A); qua(200)"), "chú thích A")
        self.assertEqual(self.hop("den(A1)"), "chú thích A")

    def test_roi_giua_chung(self):
        self.assertIsNone(self.hop("den(A); qua(4900); den(K); qua(60000)"))
        self.assertIsNone(self.hop("den(A); qua(4900)"))                     # vào lại: đếm từ đầu
        self.assertEqual(self.hop("qua(200)"), "chú thích A")

    def test_doi_phan_tu_dem_lai(self):
        self.assertIsNone(self.hop("den(A); qua(4900); den(B); qua(4900)"))
        self.assertEqual(self.hop("qua(200)"), "chú thích B")
        self.assertIsNone(self.hop("den(A); qua(4900)"))                     # đang hiện B: tắt ngay, A cũng phải chờ

    def test_cuon(self):
        self.assertIsNone(self.hop("den(A); qua(4900); ev('scroll', document); qua(60000)"))
        self.assertEqual(self.hop("den(K); den(A); qua(100); ev('scroll', B); qua(5000)"), "chú thích A")    # khung khác cuộn: không liên quan
        self.assertIsNone(self.hop("ev('scroll', body)"))

    def test_bam_chuot(self):
        """Bấm: huỷ; nút nhận focus vì cú bấm hay chuột nhích trong nút đều không đếm lại, rời ra rồi vào lại mới đếm."""
        self.assertIsNone(self.hop("den(A); qua(4900); ev('pointerdown', A1, { pointerType: 'mouse' }); ev('focusin', A); den(A1); qua(60000)"))
        self.assertEqual(self.hop("den(K); den(A); qua(5100)"), "chú thích A")
        self.assertIsNone(self.hop("ev('pointerdown', A, { pointerType: 'mouse' })"))

    def test_ban_phim_cung_cho_va_mat_focus(self):
        self.assertIsNone(self.hop("ev('focusin', A); qua(4900)"))
        self.assertEqual(self.hop("qua(200)"), "chú thích A")
        self.assertIsNone(self.hop("ev('focusout', A)"))
        self.assertIsNone(self.hop("ev('focusin', A); qua(4900); ev('focusout', A); qua(60000)"))
        self.assertIsNone(self.hop("ev('focusin', A); qua(4900); window.L.blur(); qua(60000)"))

    def test_cham_thi_dem_tu_luc_focus(self):
        self.assertIsNone(self.hop("den(A); ev('pointerdown', A, { pointerType: 'touch' }); ev('pointerout', A); ev('focusin', A); qua(4900)"))
        self.assertEqual(self.hop("qua(200)"), "chú thích A")

    def test_bi_xoa_hoac_an_trong_luc_cho(self):
        for js in ("A.isConnected = false", "A.thay = 0", "A.vis = 'hidden'", "doi(A, '')"):
            self.setUp()
            self.assertIsNone(self.hop("den(A); qua(3000); %s; qua(60000)" % js), js)

    def test_chu_doi_trong_luc_cho(self):
        self.assertIsNone(self.hop("den(A); qua(3000); doi(A, 'chữ mới'); qua(1900)"))
        self.assertEqual(self.hop("qua(200)"), "chữ mới")

    def test_goi_tu_ma_hien_ngay(self):
        self.assertEqual(self.hop("UiTip.show(B)"), "chú thích B")
        self.assertIsNone(self.hop("UiTip.hide()"))
        self.assertEqual(self.hop("den(A); qua(3000); UiTip.show(B); qua(60000)"), "chú thích B")     # huỷ hẹn giờ đang chờ
        self.assertEqual(self.c.eval("Object.keys(__hen).length"), 0)


if __name__ == "__main__":
    unittest.main()
