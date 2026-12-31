# -*- coding: utf-8 -*-
"""Thẻ "Điều khiển" (`static/ctl.js`) chạy trong V8 với DOM giả của `test_js_dom`."""
import json
import math
import unittest

import test_js_dom as dom

EXTRA = r"""
var __posts = [], __reply = { ok: true, ma_loi: "", info: "" };
fetch = function (url, opt) {
  if (url.indexOf("/api/ctl/") === 0) __posts.push([url.slice(9), JSON.parse(opt.body), opt.headers["Content-Type"], opt.method]);
  return Promise.resolve({ status: 200, json: function () { return Promise.resolve(__reply); } });
};
var CTL_ON = { bat: true, duoc_phep: true, theo_doi: false, canh_bao: null,
               o: { x0_mm: -1510, y0_mm: -1000, cell_mm: 250, i: [1, 9], j: [1, 6], o_lap: __oLap(1, 9, 1, 6) } };
function __oLap(i0, i1, j0, j1) {
  var ra = [];
  for (var i = i0; i <= i1; i++) for (var j = j0; j <= j1; j++) ra.push([i, j]);
  return ra;
}
// "points" chỉ sửa danh sách ở máy chủ, không phải lệnh tới xe
function __cmds() { return __posts.map(function (p) { return p[0]; })
  .filter(function (n) { return n !== "heartbeat" && n !== "points"; }); }
function __edits() { return __posts.filter(function (p) { return p[0] === "points"; })
  .map(function (p) { var b = Object.assign({}, p[1]); delete b.cid; delete b.ban_do; return [p[3], b]; }); }
function __click(id) { document.getElementById(id).fire("click", {}); }
function __unlock() { ctlSetLock(false); ctlRender(); }    // như máy chủ báo đã mở khoá
function __tap(x, y) { var p = mmToCanvas(x, y); return ctlPickDown({ offsetX: p[0], offsetY: p[1] }); }
"""


@unittest.skipIf(dom.MiniRacer is None, "khong co py_mini_racer (pip install mini-racer) – JS CHUA KIEM")
class CtlBase(unittest.TestCase):
    def setUp(self):
        self.c = dom.TestTrangTrongV8.ctx(dom.TestTrangTrongV8())
        self.c.eval(EXTRA)
        self.c.eval(dom._doc("static", "ctl.js"))
        self.c.eval(dom._doc("static", "dung_bao.js"))
        self.c.eval("__boot(); ctlOnLive({ ctl: CTL_ON });")

    def j(self, expr):
        return json.loads(self.c.eval("JSON.stringify(%s)" % expr))

    def disabled(self):
        return self.j('["ctl-stop","ctl-tiep","ctl-pick","noi-pause"].map(function (i) {'
                      ' return !!document.getElementById(i).disabled; })')



@unittest.skipIf(dom.MiniRacer is None, "khong co py_mini_racer (pip install mini-racer) – JS CHUA KIEM")
class TestCtlJs(CtlBase):
    def test_mo_trang_la_khoa_do_va_khong_gui_gi(self):
        self.assertEqual(self.j('document.getElementById("ctl-stop").className'), "khoa")
        self.assertEqual(self.disabled(), [False, True, True, False])
        self.assertEqual(self.j("__posts"), [])

    def nut(self):
        return self.j('[document.getElementById("ctl-stop-text").textContent,'
                      ' document.getElementById("ctl-stop").className,'
                      ' document.getElementById("ctl-lock").textContent]')

    def khoa(self, v):
        self.c.eval("ctlOnLive({ ctl: Object.assign({}, CTL_ON, { khoa: %s }) })" % ("true" if v else "false"))

    STOP_NOTE = "Web khoá; terminal vẫn gửi được"
    RUN_NOTE = "Web mở; bấm để khoá"

    def test_nut_hien_theo_may_chu(self):
        self.khoa(True)
        self.assertEqual(self.nut(), ["Mở khoá", "khoa", self.STOP_NOTE])
        self.khoa(False)                                         # máy khác mở khoá
        self.assertEqual(self.nut(), ["Khoá lại", "mo", self.RUN_NOTE])
        self.c.eval('__click("ctl-pick")')
        self.khoa(True)                                          # máy khác khoá: đóng chế độ thêm mốc
        self.assertEqual((self.nut()[0], self.j("ctlPicking")), ("Mở khoá", False))
        self.assertEqual(self.disabled(), [False, True, True, False])
        self.assertEqual(self.j("__posts"), [])
        self.assertNotIn("ĐỎ = đang khoá", dom.HTML + dom._doc("static", "ctl.js").split("const CTL_LY_DO")[1])

    def test_bam_mo_khoa_khong_gui_gi_bam_khoa_lai_gui_stop(self):
        self.khoa(True)
        self.c.eval('__click("ctl-stop")')
        self.assertEqual(self.j("__cmds()"), ["unlock"])         # không có lệnh nào tới xe
        self.assertEqual(self.nut()[0], "Khoá lại")
        self.c.eval('__click("ctl-stop")')
        self.assertEqual(self.j("__cmds()"), ["unlock", "stop"])
        self.assertEqual(self.nut()[0], "Mở khoá")
        self.assertEqual(self.j("__posts[0][2]"), "application/json")
        self.assertIn("STOP: ACK", self.j("ctlReplies[0].text"))
        self.assertIn("Mở khoá web", self.j("ctlReplies[1].text"))

    def test_stop_bi_tu_choi_thi_van_mo_de_bam_lai(self):
        self.c.eval('__unlock(); __reply = { ok: false, ma_loi: "TIMEOUT" }; __click("ctl-stop")')
        self.assertEqual(self.nut()[0], "Khoá lại")
        self.assertIn("công tắc pin", self.j('document.getElementById("ctl-msg").textContent'))

    def test_mo_khoa_that_bai_thi_van_khoa(self):
        self.c.eval('__reply = { ok: false, ma_loi: "MANG" }; __click("ctl-stop")')
        self.assertEqual(self.nut()[0], "Mở khoá")

    def test_chon_o_chi_them_diem_di_ngay_phai_xac_nhan(self):
        self.c.eval('__unlock(); __click("ctl-pick")')
        self.assertTrue(self.j("__tap(-1385, 125)"))             # ô (0,4): không chọn được
        self.assertEqual(self.j('[ctlList.length, __cmds().length]'), [0, 0])
        self.c.eval("__tap(115, 125)")
        self.assertEqual(self.j('[ctlList, __cmds().length, ctlPicking]'), [[{"i": 6, "j": 4}], 0, True])
        self.c.eval("ctlGoNow(0)")
        self.assertEqual(self.j('document.getElementById("ctl-ask").textContent'), "Đi tới điểm a, ô (6, 4)?")
        self.c.eval('__click("ctl-no"); __click("ctl-yes")')
        self.assertEqual(self.j("__cmds()"), [])
        self.c.eval('ctlGoNow(0); __click("ctl-yes")')
        goto = "__posts.filter(function (p) { return p[0] === 'goto'; })[0]"
        self.assertEqual(self.j("[%s[1].i, %s[1].j]" % (goto, goto)), [6, 4])
        self.assertTrue(self.j("%s[1].cid === ctlCid" % goto))

    def test_khong_che_do_chon_thi_khong_nhan_chuot(self):
        self.assertFalse(self.j("__tap(115, 125)"))

    def test_may_chi_xem_va_gia_lap_bi_khoa_het(self):
        for kw in ("duoc_phep", "bat"):
            self.c.eval("ctlOnLive({ ctl: Object.assign({}, CTL_ON, { %s: false }) })" % kw)
            self.assertEqual(self.disabled(), [True, True, True, True], kw)
            self.c.eval('__click("ctl-tiep"); __click("noi-pause"); __click("ctl-stop")')
        self.assertEqual(self.j("__posts"), [])

    def test_hien_canh_bao_va_ma_nak(self):
        self.c.eval('ctlOnLive({ ctl: Object.assign({}, CTL_ON, { canh_bao: { text: "tu PAUSE", age_s: 4 } }) })')
        self.assertIn("tu PAUSE", self.j('document.getElementById("ctl-warn").textContent'))
        self.c.eval('__reply = { ok: false, ma_loi: "STATE" }; __click("noi-pause")')
        self.assertIn("STATE", self.j("ctlReplies[0].text"))


# ghi lại mọi strokeRect kèm độ dày, màu, kiểu nét đang đặt
SPY = r"""
var __rects = [], __dash = [];
window.matchMedia = function (q) { return { matches: q.indexOf("max-width") >= 0 ? __NARROW : false,
                                            addEventListener: function () {} }; };
var __NARROW = false;
ctx.setLineDash = function (d) { __dash = d.slice(); };
ctx.strokeRect = function (x, y, w, h) {
  __rects.push({ x: x, y: y, w: w, h: h, lw: ctx.lineWidth, c: String(ctx.strokeStyle), dash: __dash.slice() }); };
function __marks() { __rects = []; draw(); return __rects.filter(function (r) { return r.c === TH.pick; }); }
function __normal() { __rects = []; draw(); return __rects.filter(function (r) { return r.c === TH.grid; }); }
"""


@unittest.skipIf(dom.MiniRacer is None, "khong co py_mini_racer (pip install mini-racer) – JS CHUA KIEM")
class TestBamBanDoDongNgan(CtlBase):
    """Bấm vào vùng bản đồ thì đóng ngăn bên phải (2.7.0). Thao tác thật ở 3 độ rộng: test_bo_cuc_map."""

    def setUp(self):
        super().setUp()
        self.c.eval(dom._doc("static", "tags.js"))
        self.c.eval("""ctlOnLive({ ctl: Object.assign({}, CTL_ON, { khoa: false }), sta: { mode: 'IDLE', age_s: 0 } });
          mapData = JSON.parse(JSON.stringify(__MAP)); fitView();
          var __luu = 0; saveCurrentMap = function () { __luu++; };
          shapes = [shapeNorm({ type: 'rect', points: [[-400, 0], [400, 600]] })]; draw(); setPanel('ctl');
          function __c(loai, p, o) { canvas.fire(loai, Object.assign({ offsetX: p[0], offsetY: p[1], button: 0, detail: 1,
            preventDefault: function () {} }, o || {})); }
          function __bam(p, o) { __c('mousedown', p, o); __c('mouseup', p, o); }
          var __h = mmToCanvas(0, 300);""")

    def tt(self):
        return self.j("[uiPanel, selectedIdx, shapes[0].points[0][0], __luu, ctlList.length]")

    def test_bam_trung_hinh_chi_dong_ngan_bam_lan_nua_moi_chon(self):
        self.c.eval("__bam(__h);")
        self.assertEqual(self.tt(), ["", -1, -400, 0, 0])
        self.c.eval("__bam(__h);")
        self.assertEqual(self.tt()[:2], ["", 0])

    def test_keo_hinh_van_duoc_va_khong_dong(self):
        self.c.eval("__c('mousedown', __h); __c('mousemove', [__h[0] + 40, __h[1]]); __c('mouseup', [__h[0] + 40, __h[1]]);")
        p, chon, x, luu, _ = self.tt()
        self.assertEqual((p, chon, luu), ("ctl", 0, 1))
        self.assertAlmostEqual(x, -400 + 40 / self.j("scale"), places=3)         # đủ 40 px, không hụt 6 px đầu

    def test_moc_bam_o_van_them_moc_va_khong_dong(self):
        self.c.eval("ctlPickSet(true); __bam(mmToCanvas(-1100, -600));")
        self.assertEqual(self.tt(), ["ctl", -1, -400, 0, 1])

    def test_nhap_dup(self):
        """Lên tag: vẫn mở thẻ Tag, dù bản đồ dời chỗ khi ngăn đóng. Lên hình: cú thứ hai không chọn / kéo."""
        self.c.eval("var t = mapData.tags[0], p = mmToCanvas(t.x_mm, t.y_mm); __bam(p);"
                    " var q = [p[0] + 150, p[1]]; __bam(q, { detail: 2 }); __c('dblclick', q);")
        self.assertEqual(self.tt()[0], "tag")
        self.c.eval("setPanel('ctl'); __bam(__h); __bam(__h, { detail: 2 }); __c('dblclick', __h);")
        self.assertEqual(self.tt()[:2], ["", -1])


class TestDanhDauDich(CtlBase):
    def setUp(self):
        super().setUp()
        self.c.eval(SPY)
        self.c.eval('__unlock(); __click("ctl-pick")')

    def mark(self):
        return self.j("__marks().map(function (r) { return [r.lw, r.dash.length > 0]; })")

    def cell_of_mark(self):
        return self.j("(function () { var r = __marks()[0], o = ctlInfo.o;"
                      " var p = canvasToMm(r.x + r.w / 2, r.y + r.h / 2);"
                      " return [Math.floor((p[0] - o.x0_mm) / o.cell_mm), Math.floor((p[1] - o.y0_mm) / o.cell_mm)]; })()")

    def pick(self, x=115, y=125):
        """Thêm điểm rồi bấm "Đi ngay" -> hộp xác nhận đang mở."""
        self.c.eval('if (!ctlPicking) __click("ctl-pick"); ctlList = []; __tap(%d, %d); ctlGoNow(0)' % (x, y))

    def send(self, reply="{ ok: true, info: '' }"):
        self.pick()
        self.c.eval('__reply = %s; __click("ctl-yes")' % reply)

    def live(self, done="null"):
        self.c.eval("ctlOnLive({ ctl: CTL_ON, done: %s })" % done)

    def test_o_chon_vien_gap_doi_mau_nhan_va_dung_mot_o(self):
        self.assertEqual(self.mark(), [])
        self.assertEqual(self.j("__normal().map(function (r) { return r.lw; })"), [1] * 54)
        self.pick()
        self.assertEqual(self.mark(), [[2, False]])
        self.assertEqual(self.cell_of_mark(), [6, 4])
        self.pick(615, 625)                                      # chọn ô khác: chỉ còn một
        self.assertEqual(len(self.mark()), 1)
        self.assertEqual(self.cell_of_mark(), [8, 6])
        self.assertFalse(self.j('document.getElementById("ctl-confirm").hidden'))

    def test_huy_bo_danh_dau(self):
        self.pick()
        self.c.eval('__click("ctl-no")')
        self.assertEqual(self.mark(), [])
        self.pick()
        self.c.eval('__click("ctl-pick")')                       # bật chọn đích khi chưa xác nhận
        self.assertEqual(self.mark(), [])

    def test_ack_net_dut_giu_den_path_done(self):
        self.send()
        self.assertEqual(self.mark(), [[2, True]])               # ngoài chế độ chọn vẫn thấy
        self.assertEqual(self.j("__normal().length"), 0)
        self.live("{ age_s: 9999 }")                             # PATH_DONE của lượt TRƯỚC
        self.assertEqual(len(self.mark()), 1)
        self.live()
        self.assertEqual(len(self.mark()), 1)
        self.live("{ age_s: 0 }")
        self.assertEqual(self.mark(), [])

    def test_nak_bo_danh_dau(self):
        self.send("{ ok: false, ma_loi: 'NOPATH' }")
        self.assertEqual(self.mark(), [])

    def test_stop_ack_bo_danh_dau_stop_that_bai_giu(self):
        self.send()
        self.c.eval("__reply = { ok: false, ma_loi: 'TIMEOUT' }; __click('ctl-stop')")
        self.assertEqual(len(self.mark()), 1)
        self.c.eval("__reply = { ok: true }; __click('ctl-stop')")
        self.assertEqual(self.mark(), [])

    def test_chon_dich_moi_thay_dich_dang_chay(self):
        self.send()
        self.c.eval('__click("ctl-pick")')                       # chỉ bật chế độ chọn: dấu cũ còn
        self.assertEqual(self.mark(), [[2, True]])
        self.c.eval("__tap(615, 625)")                           # thêm điểm vào danh sách: dấu cũ còn
        self.assertEqual(self.mark(), [[2, True]])
        self.pick(615, 625)
        self.assertEqual(self.mark(), [[2, False]])
        self.assertEqual(self.cell_of_mark(), [8, 6])

    def test_moi_muc_zoom_hai_giao_dien_va_man_360(self):
        self.send()
        for theme in ("light", "dark"):
            self.c.eval("__root.setAttribute('data-theme', '%s'); readTheme()" % theme)
            for scale in (0.05, 0.2, 1.0, 4.0):
                self.c.eval("view = viewZoomAt(view, view.w / 2, view.h / 2, %f / view.scale); scale = view.scale" % scale)
                r = self.j("__marks()")
                self.assertEqual(len(r), 1, (theme, scale))
                self.assertEqual(r[0]["lw"], 2)
                self.assertTrue(r[0]["w"] > 0 and r[0]["h"] > 0, (theme, scale, r))
        self.c.eval("view.w = 360; view.h = 560")
        self.assertEqual(len(self.j("__marks()")), 1)

    def test_man_hep_dong_ngan_keo_de_cham_va_mo_lai_sau_khi_gui(self):
        self.c.eval('__click("ctl-pick"); __NARROW = true; setPanel("ctl"); __click("ctl-pick")')
        self.assertEqual(self.j("uiPanel"), "")
        self.c.eval("__tap(115, 125)")
        self.assertEqual(self.j("uiPanel"), "")
        self.c.eval('setPanel("ctl", false); ctlGoNow(0)')
        self.assertEqual(self.j("uiPanel"), "")                  # ngăn kéo không che ô đã đánh dấu
        self.c.eval('__click("ctl-yes")')
        self.assertEqual(self.j("uiPanel"), "ctl")

    def test_hop_xac_nhan_nam_tren_ban_do_o_nua_khong_co_o_chon(self):
        html = dom.HTML
        self.assertLess(html.index('id="canvas-wrap"'), html.index('id="ctl-confirm"'))
        self.assertLess(html.index('id="ctl-confirm"'), html.index('id="drawer"'))
        for cls in ("tren", "duoi"):
            y = 600 if cls == "tren" else 100                     # ô ở nửa dưới / nửa trên
            self.c.eval("view.h = 720; mmToCanvas = function () { return [5, %d]; }; ctlList = [{ i: 6, j: 4 }]; ctlGoNow(0)" % y)
            self.assertEqual(self.j('document.getElementById("ctl-confirm").className'), cls)

    def odo(self, x, y, age=0.05):
        self.c.eval("ctlOnLive({ ctl: CTL_ON, pose: { x_mm: %d, y_mm: %d, age_s: %f } })" % (x, y, age))

    def log_text(self):
        return self.j("ctlReplies[0].text")

    def test_nak_state_noi_ro_o_xuat_phat_ngoai_vung(self):
        for (x, y), cell in (((-1400, 125), "(0, 4)"), ((115, 900), "(6, 7)"), ((1100, -900), "(10, 0)")):
            self.odo(x, y)
            self.send("{ ok: false, ma_loi: 'STATE' }")
            t = self.log_text()
            self.assertIn("đang chạy, chưa định vị, chưa có đường", t)       # giữ nguyên câu cũ
            self.assertIn("Vị trí xe hiện tại ở ô %s, ngoài diện tích chạy (khung bao i 1–9, j 1–6). "
                          "Dời xe vào trong vùng rồi thử lại." % cell, t)

    def test_khong_them_dong_khi_khong_phai_ly_do_nay(self):
        cases = (("trong vung", (115, 125), 0.05, "STATE"), ("tu the cu", (-1400, 125), 9.0, "STATE"),
                 ("ma khac", (-1400, 125), 0.05, "NOPATH"))
        for ten, (x, y), age, ma in cases:
            self.odo(x, y, age)
            self.send("{ ok: false, ma_loi: '%s' }" % ma)
            self.assertNotIn("Vị trí xe", self.log_text(), ten)
        self.odo(-1400, 125)
        self.c.eval("ctlOnLive({ ctl: CTL_ON, pose: { x_mm: -1400, y_mm: 125, age_s: 0 },"
                    " sta: { mode: 'PAUSE', age_s: 0 } }); __reply = { ok: false, ma_loi: 'STATE' };"
                    " __click('noi-pause')")                       # lệnh khác GOTO: không thêm
        self.assertNotIn("Vị trí xe", self.log_text())


D3 = "[{i:6,j:4},{i:8,j:4},{i:8,j:6}]"
R = ("{ id: %d, chay: %s, tam_dung: %s, diem: " + D3 + ", da_toi: %d, ly_do: '%s', xong: false, vong: 1,"
     " so_vong: 1, nghi: false, su_kien: [], log: [] }")


@unittest.skipIf(dom.MiniRacer is None, "khong co py_mini_racer (pip install mini-racer) – JS CHUA KIEM")
class TestDanhSachDiem(CtlBase):
    def setUp(self):
        super().setUp()
        self.c.eval('__unlock(); __click("ctl-pick")')

    def add(self, *cells):
        for i, j in cells:
            self.c.eval("__tap(%d, %d)" % (-1385 + 250 * i, -875 + 250 * j))

    def rows(self):
        return self.j('document.getElementById("ctl-list").children.map(function (li) {'
                      ' return li.children[0].textContent; })')

    def buttons(self, k):
        return self.j('document.getElementById("ctl-list").children[%d].children.filter('
                      'function (c) { return c.tagName === "BUTTON"; }).map(function (b) { return b.textContent; })' % k)

    def live(self, route):
        self.c.eval("ctlOnLive({ ctl: Object.assign({}, CTL_ON, { lo_trinh: %s }) })" % route)

    def msg(self):
        return self.j('document.getElementById("ctl-msg").textContent')

    def test_them_xoa_danh_nhan_lai_xoa_het(self):
        self.add((6, 4), (8, 4), (8, 6))
        self.assertEqual(self.rows(), ["a  ô (6, 4)", "b  ô (8, 4)", "c  ô (8, 6)"])
        self.assertEqual(self.buttons(0), ["Đi ngay", "Xoá"])
        self.c.eval('document.getElementById("ctl-list").children[1].children.filter('
                    'function (c) { return c.textContent === "Xoá"; })[0].fire("click", {})')
        self.assertEqual(self.rows(), ["a  ô (6, 4)", "b  ô (8, 6)"])
        self.c.eval('__click("ctl-clear")')
        self.assertEqual((self.rows(), self.j("__cmds()")), ([], []))
        self.assertEqual(self.j("__edits()"), [
            ["POST", {"i": 6, "j": 4}], ["POST", {"i": 8, "j": 4}], ["POST", {"i": 8, "j": 6}],
            ["DELETE", {"k": 1, "o": {"i": 8, "j": 4}}], ["DELETE", {"tat_ca": True}]])

    def test_khung_tuy_chinh_chi_mo_phong_va_moc_ngoai_do(self):
        self.add((6, 4), (8, 4))
        run = lambda: self.j('[!!document.getElementById("ctl-run").disabled, document.getElementById("ctl-khung").hidden,'
                             ' ctlLoopWhy()]')
        self.c.eval("ctlInfo.o.chay_that = true; ctlRender();")
        self.assertEqual(run()[:2], [False, True])
        self.c.eval("ctlInfo.o.chay_that = false; ctlInfo.o.i = [1, 7];"
                    " ctlInfo.o.o_lap = __oLap(1, 7, 1, 6); ctlRender();")
        self.assertEqual(run(), [True, False, "Khung tuỳ chỉnh: chỉ mô phỏng"])
        self.assertEqual(self.j("ctlList.map(ctlNgoai)"), [False, True])
        self.assertIn("ngoài diện tích chạy", self.j("ctlCanhMoc(ctlList[1])"))
        self.c.eval("ctlInfo.o.chay_that = true; ctlRender();")                  # mốc ngoài khung vẫn không cho chạy
        self.assertEqual(run()[:2], [True, True])
        self.assertEqual(self.j("ctlList.length"), 2)                             # không tự xoá

    def ly(self):
        """[chữ dưới nút] của hai nút chạy; chữ = title của nút lúc khoá, và không khoá thì "Sẵn sàng"."""
        ra = self.j('["ctl-run", "ctl-tiep"].map(function (i) { var b = document.getElementById(i),'
                    ' p = document.getElementById(i + "-ly"); return [!!b.disabled, b.title, p.textContent, p.title]; })')
        for khoa, title, chu, ptitle in ra:
            self.assertEqual((khoa, chu), (chu != "Sẵn sàng", ptitle))
            if khoa:
                self.assertTrue(chu.startswith("Khoá: "), chu)
                self.assertEqual(chu, title)
        return [r[2] for r in ra]

    def test_dong_ly_do_khoa_ngay_duoi_hai_nut_chay(self):
        self.assertEqual(self.ly(), ["Khoá: chưa có mốc nào", "Khoá: chưa có chặng dừng"])
        self.add((6, 4), (8, 4))
        self.assertEqual(self.ly()[0], "Sẵn sàng")                            # bấm được
        self.c.eval("ctlSetLock(true); ctlRender();")
        self.assertEqual(self.ly()[0], "Khoá: bấm Mở khoá")
        self.c.eval("__unlock(); ctlInfo.o.chay_that = false; ctlRender();")
        self.assertEqual(self.ly()[0], "Khoá: Khung tuỳ chỉnh: chỉ mô phỏng")
        self.c.eval("ctlInfo.o.chay_that = true; ctlInfo.o.i = [1, 7];"
                    " ctlInfo.o.o_lap = __oLap(1, 7, 1, 6); ctlRender();")
        self.assertEqual(self.ly()[0], "Khoá: mốc b ngoài diện tích chạy")
        for kw, chu in (("bat", "điều khiển đang tắt"), ("duoc_phep", "máy này chỉ được xem")):
            self.c.eval("ctlOnLive({ ctl: Object.assign({}, CTL_ON, { %s: false }) })" % kw)
            self.assertEqual(self.ly()[0], "Khoá: " + chu)
        self.c.eval("ctlInfo = null; ctlRender();")
        self.assertEqual(self.ly()[0], "Khoá: chờ máy chủ")

    def test_trung_diem_lien_truoc_bi_tu_choi(self):
        self.add((6, 4), (6, 4))
        self.assertEqual(len(self.rows()), 1)
        self.assertIn("trùng điểm liền trước", self.msg())
        self.add((8, 4), (6, 4))                                 # quay lại ô cũ thì được
        self.assertEqual(len(self.rows()), 3)
        self.c.eval('ctlRemove(1); __click("ctl-run")')          # xoá điểm giữa -> 2 điểm trùng liền nhau
        self.assertIn("trùng điểm liền trước", self.msg())
        self.assertEqual(self.j("[ctlAskYes === null, __cmds()]"), [True, []])

    def test_gioi_han_26(self):
        self.add(*[(1 + k % 9, 1 + k // 9) for k in range(27)])
        self.assertEqual(len(self.rows()), 26)
        self.assertTrue(self.rows()[-1].startswith("z  "))
        self.assertIn("đủ 26 điểm", self.msg())

    def test_chay_lo_trinh_gui_ngay_khong_hop_xac_nhan_va_khoa(self):
        """Chống hộp xác nhận quay lại: một lần bấm = một lệnh route, không có gì phải bấm thêm."""
        self.add((6, 4), (8, 4), (8, 6))
        self.c.eval('__reply = { ok: true, lo_trinh: %s }; __click("ctl-run"); __click("ctl-run")'
                    % (R % (1, "true", "false", 0, "")))
        self.assertEqual(self.j('[ctlAskYes === null, document.getElementById("ctl-ask").textContent || ""]'),
                         [True, ""])
        self.assertEqual(self.j("__posts.filter(function (p) { return p[0] === 'route'; }).length"), 1)
        than = dom._doc("static", "ctl.js")
        than = than[than.index("function ctlRunRoute"):than.index("function drawCtlDich")]
        self.assertNotIn("ctlAsk", than)
        self.assertNotIn("confirm(", than)
        self.assertEqual(self.j("__posts.filter(function (p) { return p[0] === 'route'; })[0][1].diem"),
                         [{"i": 6, "j": 4}, {"i": 8, "j": 4}, {"i": 8, "j": 6}])
        self.live(R % (1, "true", "false", 1, ""))
        self.assertEqual(self.buttons(0), ["Xoá"])               # không còn "Đi ngay"
        self.assertEqual(self.j('document.getElementById("ctl-list").children.map(function (li) { return '
                                'li.children.filter(function (c) { return c.tagName === "BUTTON"; })[0].disabled; })'),
                         [True] * 3)
        self.assertEqual(self.j('["ctl-run","ctl-clear","ctl-pick"].map(function (i) {'
                                ' return document.getElementById(i).disabled; })'), [True] * 3)
        self.c.eval("ctlRemove(0)")
        self.assertEqual(len(self.rows()), 3)
        st = self.j('document.getElementById("ctl-route-st").textContent')
        self.assertIn("Chặng đang chạy: tới b ô (8, 4). Đã tới: a. Còn lại: c.", st)
        self.live(R % (1, "true", "true", 1, ""))
        self.assertIn("TẠM DỪNG", self.j('document.getElementById("ctl-route-st").textContent'))

    def test_tai_lai_trang_nhan_lo_trinh_cua_may_chu_va_nut_huy(self):
        self.live(R % (3, "true", "false", 0, ""))
        self.assertEqual((len(self.rows()), self.j('document.getElementById("ctl-cancel").hidden')), (3, False))
        self.c.eval('__reply = { ok: true, huy: true, lo_trinh: %s }; __click("ctl-cancel")'
                    % (R % (3, "false", "false", 1, "người dùng bấm Huỷ lộ trình")))
        self.assertEqual(self.j("__cmds()"), ["route_cancel"])
        self.assertIn("không gửi gì", self.msg())
        self.assertIn("ĐÃ HUỶ", self.j('document.getElementById("ctl-route-st").textContent'))
        self.assertTrue(self.j('document.getElementById("ctl-cancel").hidden'))

    def test_thong_bao_sau_khi_huy_theo_tra_loi_pause(self):
        for pause, chu in (("{ ok: true }", "Đã gửi PAUSE và huỷ"),
                           ("{ ok: false, ma_loi: 'TIMEOUT' }", "công tắc pin")):
            self.live(R % (3, "true", "false", 0, ""))
            self.c.eval('__reply = { ok: true, huy: true, pause: %s, lo_trinh: %s }; __click("ctl-cancel")'
                        % (pause, R % (3, "false", "false", 0, "x")))
            self.assertIn(chu, self.msg(), pause)
            self.assertIn("PAUSE (huỷ lộ trình)", self.j("ctlReplies[0].text"))

    def test_tra_loi_chang_ghi_mot_lan_va_nak_state_chi_ro_o(self):
        self.live(R % (1, "true", "false", 0, ""))
        r = (R % (1, "false", "false", 1, "x")).replace(
            "log: []", "log: [{ n: 1, ten: 'GOTO B (8, 4)', ok: false, ma_loi: 'STATE' }]")
        for _ in range(3):
            self.c.eval("ctlOnLive({ ctl: Object.assign({}, CTL_ON, { lo_trinh: %s }),"
                        " pose: { x_mm: -1400, y_mm: 125, age_s: 0 } })" % r)
        self.assertEqual(self.j("ctlReplies.length"), 1)
        self.assertIn("ô (0, 4)", self.j("ctlReplies[0].text"))

    def ds(self, diem, ver):
        self.c.eval("ctlOnLive({ ctl: Object.assign({}, CTL_ON, { ds: { diem: %s, ver: %d } }) })" % (diem, ver))

    def test_tai_lai_trang_hien_lai_danh_sach_may_chu(self):
        self.assertEqual(self.rows(), [])
        self.ds("[{i:6,j:4},{i:8,j:6}]", 10)
        self.assertEqual(self.rows(), ["a  ô (6, 4)", "b  ô (8, 6)"])
        self.assertEqual(self.j("__posts"), [])                  # nhận, không gửi lại
        self.ds("[{i:1,j:1}]", 9)                                    # khung cũ hơn: bỏ
        self.assertEqual(len(self.rows()), 2)
        self.ds("[{i:1,j:1}]", 11)                                   # máy khác sửa
        self.assertEqual(self.rows(), ["a  ô (1, 1)"])

    def test_tai_lai_trang_hien_dung_trang_thai_lo_trinh(self):
        r = R % (4, "false", "false", 2, "pi_map khởi động lại")
        self.c.eval("ctlOnLive({ ctl: Object.assign({}, CTL_ON, { ds: { diem: %s, ver: 5 },"
                    " lo_trinh: %s }) })" % (D3, r))
        self.assertEqual(self.j('document.getElementById("ctl-list").children.map(function (li) {'
                                ' return li.children[5].textContent; })'), ["đã tới", "đã tới", ""])
        st = self.j('document.getElementById("ctl-route-st").textContent')
        self.assertIn("ĐÃ HUỶ: pi_map khởi động lại. Đã tới: a, b. Chưa tới: c.", st)

    def test_khung_cu_khong_de_len_diem_vua_them(self):
        self.ds("[]", 10)
        self.c.eval("__reply = { ok: true, diem: [{i:6,j:4}], ver: 11 }")
        self.add((6, 4))
        self.ds("[]", 10)                                        # khung dựng trước khi máy chủ nhận
        self.assertEqual(len(self.rows()), 1)
        self.assertEqual(self.j("[ctlPending, ctlListVer]"), [0, 11])

    def test_may_chu_tu_choi_thi_quay_ve_danh_sach_may_chu(self):
        self.ds("[{i:8,j:6}]", 10)
        self.c.eval("__reply = { ok: false, ma_loi: 'CU', diem: [{i:1,j:1}], ver: 12 }")
        self.add((6, 4))
        self.assertEqual(self.rows(), ["a  ô (1, 1)"])
        self.assertIn("vừa đổi ở nơi khác", self.msg())

    def cone(self, x, y, th_deg, cam="{ x_m: 0.2, y_m: 0, yaw_deg: 0, fov_x_deg: 60 }"):
        """Đỉnh đa giác drawCamCone vẽ, đổi ngược về mm bản đồ + số lần gọi arc."""
        return self.j("(function () { var o = [], n = 0; ctx.beginPath = function () { o = []; };"
                      " ctx.moveTo = ctx.lineTo = function (a, b) { var q = canvasToMm(a, b);"
                      " o.push([Math.round(q[0]), Math.round(q[1])]); }; ctx.arc = function () { n++; };"
                      " liveCam = %s; drawCamCone({ x_mm: %f, y_mm: %f, th_mrad: %f }); return [o, n]; })()"
                      % (cam, x, y, th_deg * 3.14159265358979 / 0.18))

    def test_non_camera_tu_tam_camera_toi_tuong_phong_khong_cung_cong(self):
        # tường mặc định của bản đồ (`tuong`) x -1522..1355; camera cách tâm xe 200 mm về trước; tan 30° = 0,57735
        o, n = self.cone(0, 0, 0)
        self.assertEqual((o, n), ([[200, 0], [1355, 667], [1355, -667]], 0))
        o, _ = self.cone(0, 0, 90)                               # quay trái: camera lệch theo +y
        self.assertEqual(o[0], [0, 200])
        self.assertEqual([o[1][1], o[2][1]], [1805, 1805])       # chạm tường +y mặc định
        self.assertLess(o[1][0], 0)
        self.assertGreater(o[2][0], 0)

    def test_non_khong_ve_khi_chua_co_cau_hinh_hoac_ngoai_phong(self):
        for cam in ("null", "{ x_m: 0.1 }"):
            self.assertEqual(self.cone(0, 0, 0, cam)[0], [], cam)
        self.assertEqual(self.cone(5000, 0, 0)[0], [])
        self.assertIn("kéo tới tường phòng", dom.HTML)

    def test_mui_ten_pose_fix_phong_6_lan_khi_lech_nho_con_lai_ti_le_that(self):
        def dau(dx, dy):
            """Điểm cuối (mm bản đồ) của mũi tên cho lần sửa (dx, dy) tại (100, 200)."""
            return self.j("(function () { var e = null; ctx.moveTo = function () {};"
                          " ctx.lineTo = function (a, b) { if (!e) { var q = canvasToMm(a, b);"
                          " e = [Math.round(q[0]), Math.round(q[1])]; } };"
                          " live = { fixes: [{ kind: 'SET', x_mm: 100, y_mm: 200, dx_mm: %d, dy_mm: %d, age_s: 0 }] };"
                          " drawLiveFixes(); return e; })()" % (dx, dy))

        self.assertEqual(dau(11, -4), [166, 176])               # ×6
        self.assertEqual(dau(99, 0), [694, 200])
        self.assertEqual(dau(100, 0), [200, 200])               # từ 100 mm: đúng tỉ lệ
        self.assertEqual(dau(80, 80), [180, 280])               # xét độ dài (113 mm), không xét từng trục
        self.assertEqual(dau(483, -778), [583, -578])           # lượt SET 12:45 ngày 03/12
        self.assertIn("dưới 100 mm", dom.HTML)

    def test_vet_ngat_doan_khong_noi(self):
        self.c.eval(dom._doc("static", "lotrinh_ve.js"))
        ops = self.j("(function () { var o = []; ctx.moveTo = function () { o.push('M'); };"
                     " ctx.lineTo = function () { o.push('L'); }; ctx.stroke = function () { o.push('S'); };"
                     " live.trail = [[0,0],[100,0],[900,0,1],[950,0]]; showCone = false; showPath = false;"
                     " LT.xc.che = 'giay'; drawXeChay(); return o.slice(0, o.indexOf('S')); })()")
        self.assertEqual(ops, ["M", "L", "M", "L"])

    def test_lop_vi_tri_dich(self):
        self.c.eval("""
          var __arcs = [], __lines = 0, __texts = [];
          ctx.arc = function (x, y, r) { if (r === sanPx(CTL_MOC_MM) / 2) __arcs.push({ x: x, y: y, r: r }); };
          ctx.stroke = function () { if (__arcs.length && __arcs[__arcs.length - 1].lw === undefined) {
              var a = __arcs[__arcs.length - 1]; a.lw = ctx.lineWidth; a.al = ctx.globalAlpha; } };
          ctx.fillText = function (t) { __texts.push(String(t)); };
          function __layer() { __arcs = []; __texts = []; drawCtlDich();
              return __arcs.map(function (a, k) { return [__texts[k], Math.round(a.lw / Math.max(1, a.r / 6)), a.al]; }); }""")
        self.add((6, 4), (8, 4), (8, 6))
        self.assertEqual(self.j("__layer()"), [["a", 1, 1], ["b", 1, 1], ["c", 1, 1]])
        self.live(R % (1, "true", "false", 1, ""))
        self.assertEqual(self.j("__layer()"), [["a", 1, 1], ["b", 2, 1], ["c", 1, 1]])     # mờ: mặc định tắt
        self.c.eval(dom._doc("static", "lotrinh_ve.js"))
        mo = 'document.getElementById("moc-mo")'
        self.c.eval('%s.checked = true; %s.fire("change", { target: %s })' % (mo, mo, mo))
        self.assertEqual(self.j("__layer()"), [["a", 1, 0.35], ["b", 2, 1], ["c", 1, 1]])
        box = 'document.getElementById("moc-hien")'
        self.c.eval('%s.checked = false; %s.fire("change", { target: %s })' % (box, box, box))
        self.assertEqual(self.j("[__layer(), ctlList.length]"), [[], 3])
        self.assertIn('id="moc-hien" checked', dom.HTML)

    def test_tra_loi_cua_esp_gop_vao_danh_sach_su_kien_chung(self):
        self.assertNotIn('id="ctl-log"', dom.HTML)
        self.assertNotIn("Trả lời của ESP", dom.HTML)
        rows = ('document.getElementById("live-events").children.map('
                'function (li) { return [li.textContent, li.className]; })')
        self.c.eval("__reply = { ok: false, ma_loi: 'STATE' }; __click('noi-pause')")
        got = self.j(rows)                                       # chưa cần khung live mới
        self.assertIn("PAUSE: NAK/LỖI STATE", got[0][0])
        self.assertEqual(got[0][1], "bad")
        self.assertEqual(len(got), 1 + len(dom.LIVE["events"]))
        self.c.eval("ctlReplies[0].t -= 800; onLive(__LIVE)")    # 0,8 s: xen giữa 0,4 s và 1,2 s
        got = [r[0] for r in self.j(rows)]
        self.assertEqual(len(got), 3)
        self.assertIn("PAUSE TOF", got[0])
        self.assertIn("PAUSE: NAK", got[1])
        self.assertIn("NODE 0", got[2])

    def test_chi_giu_8_tra_loi(self):
        self.c.eval("for (var k = 0; k < 12; k++) ctlLog('L' + k, { ok: true });")
        self.assertEqual(self.j("[ctlReplies.length, ctlReplies[0].text]"), [8, "L11: ACK"])


JS_SKIP = "khong co py_mini_racer (pip install mini-racer) – JS CHUA KIEM"


@unittest.skipIf(dom.MiniRacer is None, JS_SKIP)
class TestChayTiep(CtlBase):
    def live(self, mode, why="", route="null", td="null"):
        self.c.eval("ctlOnLive({ ctl: Object.assign({}, CTL_ON, { lo_trinh: %s, tien_do: %s }),"
                    " sta: { mode: '%s', age_s: 0.1, loc: 2 }, pause_why: '%s' })" % (route, td, mode, why))

    def nut(self):
        return self.j('[!!document.getElementById("ctl-tiep").disabled, document.getElementById("ctl-tiep").title]')

    def dong(self):
        return self.j('document.getElementById("ctl-td").textContent')

    def test_khong_con_nut_GO(self):
        self.assertNotIn('id="ctl-go"', dom.HTML)
        self.assertIn("Chạy từ mốc đầu", dom.HTML)

    def test_mo_theo_tien_do_va_pose(self):
        self.c.eval("__unlock()")
        self.live("IDLE")
        self.assertEqual((self.nut(), self.dong()), ([True, "Khoá: chưa có chặng dừng"], "Còn lại: –"))
        self.live("PAUSE", "USER")                              # đường terminal: không resume từ web
        self.assertEqual(self.nut(), [True, "Khoá: chưa có chặng dừng"])
        self.live("IDLE", td="{ k: 1, con: 2, tong: 3, pose_ok: false }")
        self.assertEqual(self.nut(), [True, "Khoá: cần POSE trước"])
        self.assertEqual(self.dong(), "Còn 2/3 mốc – tiếp theo: b")
        self.live("IDLE", td="{ k: 1, con: 2, tong: 3, pose_ok: true }")
        self.assertFalse(self.nut()[0])
        self.c.eval('__click("ctl-tiep")')
        self.assertEqual(self.j("__cmds()"), ["tiep"])

    def test_di_ngay_dang_PAUSE_bam_la_chay_tiep(self):
        self.c.eval('__unlock(); __click("ctl-pick"); __tap(115, 125)')            # mốc ô (6, 4)
        r = ("{ id: 3, chay: true, tam_dung: true, ngay: true, diem: [{i:6,j:4}], da_toi: 0, ly_do: '', xong: false,"
             " vong: 1, so_vong: 1, nghi: false, su_kien: [], log: [] }")
        self.live("PAUSE", "TOF", r)
        self.c.eval('document.getElementById("ctl-list").children[0].children.filter('
                    'function (c) { return c.textContent === "Đi ngay"; })[0].fire("click", {})')
        self.assertEqual(self.j("__cmds()"), ["tiep"])

    def test_lo_trinh_PAUSE_vi_can_thi_mo_nut(self):
        self.c.eval("__unlock()")
        self.c.eval("CTL_ON.can_pose = true")
        self.live("PAUSE", "BUMP", R % (1, "true", "true", 2, ""))
        self.assertEqual(self.nut(), [True, "Khoá: cần POSE trước"])

    def test_lo_trinh_PAUSE_bam_duoc_khong_can_pose(self):
        self.c.eval("__unlock()")
        self.live("PAUSE", "TOF", R % (1, "true", "true", 2, ""))
        off, title = self.nut()
        self.assertFalse(off)
        self.assertIn("lý do: TOF", title)
        self.assertIn("Tiếp tục chặng b → c của lộ trình.", title)


@unittest.skipIf(dom.MiniRacer is None, JS_SKIP)
class TestLoopTour(CtlBase):
    def setUp(self):
        super().setUp()
        self.c.eval('__unlock(); __click("ctl-pick")')

    def add(self, *cells):
        for i, j in cells:
            self.c.eval("__tap(%d, %d)" % (-1385 + 250 * i, -875 + 250 * j))

    def loop(self):
        return self.j('(function () { var b = document.getElementById("ctl-loop");'
                      ' return [!!b.disabled, b.classList.contains("bat"),'
                      ' !document.getElementById("ctl-vong-row").hidden]; })()')

    def note(self):
        return self.j('document.getElementById("ctl-loop-note").textContent')

    def sent(self):
        return self.j("__posts.filter(function (p) { return p[0] === 'route'; })"
                      ".map(function (p) { return p[1].so_vong; })")

    def run_route(self, vong="3"):
        self.c.eval('document.getElementById("ctl-vong").value = "%s"; __click("ctl-run")' % vong)

    def test_thu_tu_nut_mot_cot(self):
        cot = dom.HTML.split('class="ctl-cot">')[1].split('id="quet-nhom"')[0]
        ghim = dom.HTML.split('id="ctl-ghim"')[1].split('id="ctl-nhom-bao"')[0]        # cụm ghim: trạng thái, khoá + SCAN, POSE
        vt = [ghim.index('id="%s"' % i) for i in ("ctl-st", "ctl-stop", "ctl-scan", "ctl-pose", "ctl-pose-note", "ctl-pose-o")]
        self.assertEqual(vt, sorted(vt))
        self.assertRegex(dom.HTML, r'<h3>Lệnh điều khiển</h3>\s*<div class="ctl-cot">\s*<div class="tt">\s*<div class="tt-trai">\s*<div class="hd-dau"><label class="tt-ten" for="ctl-cho"')
        vt = [cot.index('id="%s"' % i) for i in ("ctl-cho", "ctl-quet", "ctl-ne", "ctl-v-o", "ctl-xt-nut")]
        self.assertEqual(vt, sorted(vt))
        lt = dom.HTML.split("<h3>Lộ trình ")[1].split("<h3>Lộ trình dò tag")[0]          # MỐC, LOOP TOUR: dưới hai nút chạy
        vt = [lt.index('id="%s"' % i) for i in ("ctl-list", "ctl-run", "ctl-tiep", "ctl-run-ly", "ctl-tiep-ly", "ctl-pick", "ctl-loop",
                                                "ctl-loop-note", "ctl-vong-row", "ctl-cancel", "ctl-clear")]
        self.assertEqual(vt, sorted(vt))
        for i in ("ctl-pick", "ctl-loop", "ctl-loop-note", "ctl-vong-row", "ctl-vong", "ctl-lientuc"):
            self.assertEqual(dom.HTML.count('id="%s"' % i), 1, i)
        # một kiểu thẻ cho mọi thông số: chú thích trước ô số; Mặc định trên, Đặt dưới
        self.assertEqual((cot.count('class="tt-chu"'), cot.count('class="tt-phai"')), (8, 8))
        for o, note, md, dat in (("ctl-cho", "ctl-cho-note", "ctl-cho-md", "ctl-cho-dat"), ("ctl-quet-r", "ctl-quet-note", "ctl-quet-r-md", "ctl-quet-r-dat"),
                                 ("ctl-ne-cho", "ctl-ne-note", "ctl-ne-md", "ctl-ne-dat"), ("ctl-v-o", "ctl-v-note", "ctl-v-200", "ctl-v-dat"),
                                 ("ctl-acc-o", "ctl-acc-note", "ctl-acc-md", "ctl-acc-dat"), ("ctl-dec-o", "ctl-dec-note", "ctl-dec-md", "ctl-dec-dat"),
                                 ("ctl-xw-o", "ctl-xw-note", "ctl-xw-md", "ctl-xw-dat")):
            vt = [cot.index('id="%s"' % i) for i in (note, o, md, dat)]
            self.assertEqual(vt, sorted(vt), o)
        self.assertIn(">MỐC</button>", lt)
        self.assertNotIn('id="ctl-pause"', dom.HTML)                      # PAUSE chỉ có MỘT nút: #noi-pause
        self.assertEqual(dom.HTML.count(">PAUSE</button>"), 1)
        self.assertIn("<h3>Lệnh điều khiển</h3>", dom.HTML)
        self.assertIn("<h3>Lộ trình ", dom.HTML)
        self.assertNotIn("Chọn đích", dom.HTML)

    def test_moc_dau_khac_moc_cuoi_thi_khoa_va_neu_ly_do(self):
        self.add((6, 4), (8, 4))
        self.assertEqual(self.loop(), [True, False, False])
        self.assertIn("ít nhất 3 mốc", self.note())
        self.add((8, 6))
        self.assertTrue(self.loop()[0])
        self.assertIn("mốc đầu a ô (6, 4) khác mốc cuối c ô (8, 6)", self.j('$("ctl-loop-note").title'))
        self.add((6, 4))
        self.assertEqual(self.loop(), [False, False, False])
        self.assertIn("chạy 1 lần", self.j('$("ctl-loop").title'))

    def test_khong_mau_chay_mot_lan(self):
        self.add((6, 4), (8, 4), (6, 4))
        self.run_route()
        self.assertEqual(self.sent(), [1])

    def test_xanh_chay_lap_va_gui_so_vong(self):
        self.add((6, 4), (8, 4), (6, 4))
        self.c.eval('__click("ctl-loop")')
        self.assertEqual(self.loop(), [False, True, True])
        self.assertEqual(self.j("__cmds()"), [])                 # bật LOOP không gửi gì
        self.run_route("3")
        self.assertEqual(self.sent(), [3])

    def test_so_vong_duoi_2_khong_gui(self):
        self.add((6, 4), (8, 4), (6, 4))
        self.c.eval('__click("ctl-loop")')
        for v in ("1", "0", "-3", "2.5", "", "inf"):
            self.run_route(v)
            self.assertEqual(self.sent(), [], v)
        self.assertIn("từ 2 trở lên", self.j('document.getElementById("ctl-msg").textContent'))

    def test_sua_danh_sach_het_khep_thi_tat_va_khong_tu_bat_lai(self):
        self.add((6, 4), (8, 4), (6, 4))
        self.c.eval('__click("ctl-loop")')
        self.add((8, 6))
        self.assertEqual(self.loop(), [True, False, False])
        self.c.eval("ctlRemove(3)")
        self.assertEqual(self.loop(), [False, False, False])

    def test_hien_vong_x_tren_N(self):
        r = (R % (1, "true", "false", 1, "")).replace("vong: 1, so_vong: 1", "vong: 2, so_vong: 5")
        self.c.eval("ctlOnLive({ ctl: Object.assign({}, CTL_ON, { lo_trinh: %s }) })" % r)
        self.assertIn("Vòng 2/5.", self.j('document.getElementById("ctl-route-st").textContent'))
        self.assertIn("vòng 2/5", self.note())
        self.assertEqual(self.loop(), [True, True, False])
        r = r.replace("nghi: false", "nghi: true").replace("da_toi: 1", "da_toi: 3")
        self.c.eval("ctlOnLive({ ctl: Object.assign({}, CTL_ON, { lo_trinh: %s }) })" % r)
        self.assertIn("Xong vòng, nghỉ", self.j('document.getElementById("ctl-route-st").textContent'))

    def test_esp_tu_choi_pause_thi_bao_loi_ro(self):
        self.c.eval("ctlOnLive({ ctl: Object.assign({}, CTL_ON, { lo_trinh: %s }) })" % (R % (3, "true", "false", 0, "")))
        self.c.eval("__reply = { ok: true, huy: false, tu_choi: true, pause: { ok: false, ma_loi: 'STATE' },"
                    " lo_trinh: %s }; __click('ctl-cancel')" % (R % (3, "true", "false", 0, "")))
        t = self.j('document.getElementById("ctl-msg").textContent')
        self.assertIn("KHÔNG huỷ được lộ trình", t)
        self.assertIn("NAK STATE", t)
        self.assertFalse(self.j('document.getElementById("ctl-cancel").hidden'))

    def test_ly_do_huy_hien_o_the_su_kien(self):
        evt = dom.HTML.split('data-panel="evt" hidden>')[1].split("<!-- Điều khiển -->")[0]
        self.assertIn('id="ctl-notes"', evt)
        r = (R % (1, "false", "false", 0, "x")).replace(
            "su_kien: []", "su_kien: [{ n: 1, gio: '10:00:00', text: 'cu', bad: true },"
                           " { n: 2, gio: '10:00:05', text: 'moi', bad: false }]")
        self.c.eval("ctlOnLive({ ctl: Object.assign({}, CTL_ON, { lo_trinh: %s }) })" % r)
        self.assertEqual(self.j('document.getElementById("ctl-notes").children.map('
                                'function (li) { return li.textContent; })'), ["10:00:05  moi", "10:00:00  cu"])

    def tick(self, on=True):
        v = "true" if on else "false"
        self.c.eval('var b = document.getElementById("ctl-lientuc"); b.checked = %s; b.fire("change", {})' % v)

    def state(self):
        return self.j('[!!document.getElementById("ctl-lientuc").checked,'
                      ' !!document.getElementById("ctl-vong").disabled]')

    def test_lien_tuc_khoa_o_so_vong_va_gui_0(self):
        self.add((6, 4), (8, 4), (6, 4))
        self.c.eval('__click("ctl-loop")')
        self.assertEqual(self.state(), [False, False])
        self.tick()
        self.assertEqual(self.state(), [True, True])
        self.c.eval('document.getElementById("ctl-vong").value = "1"; __click("ctl-run")')   # số trong ô bị bỏ qua
        self.assertEqual(self.sent(), [0])

    def test_bo_tich_thi_mo_lai_o_so_vong(self):
        self.add((6, 4), (8, 4), (6, 4))
        self.c.eval('__click("ctl-loop")')
        self.tick()
        self.tick(False)
        self.assertEqual(self.state(), [False, False])
        self.run_route("25")                                     # không còn giới hạn 10
        self.assertEqual(self.sent(), [25])

    def test_tat_loop_thi_bo_tich(self):
        self.add((6, 4), (8, 4), (6, 4))
        self.c.eval('__click("ctl-loop")')
        self.tick()
        self.c.eval('__click("ctl-loop"); __click("ctl-loop")')
        self.assertEqual(self.state(), [False, False])
        self.tick()
        self.add((8, 6))                                         # hết khép kín
        self.assertEqual(self.state()[0], False)

    def test_o_tich_khong_duoc_nho_khi_tai_trang(self):
        self.assertIn('id="ctl-lientuc" autocomplete="off">', dom.HTML)      # không có "checked"
        self.assertEqual(self.state()[0], False)
        self.assertNotIn("ctl-lientuc", dom._doc("static", "ui.js"))
        self.assertNotIn("localStorage", dom._doc("static", "ctl.js"))

    def test_hien_vong_x_tren_vo_cung(self):
        r = (R % (1, "true", "false", 1, "")).replace("vong: 1, so_vong: 1", "vong: 14, so_vong: 0")
        self.c.eval("ctlOnLive({ ctl: Object.assign({}, CTL_ON, { lo_trinh: %s }) })" % r)
        self.assertIn("Vòng 14/∞.", self.j('document.getElementById("ctl-route-st").textContent'))
        self.assertIn("liên tục: vòng 14/∞", self.note())
        self.assertEqual(self.loop(), [True, True, False])


@unittest.skipIf(dom.MiniRacer is None, "khong co py_mini_racer (pip install mini-racer) – JS CHUA KIEM")
class TestOXoay(CtlBase):
    """Bản 1.5.0: ô "Xoay" từng mốc."""

    def setUp(self):
        super().setUp()
        self.c.eval('__unlock(); __click("ctl-pick"); __tap(115, 125); __tap(865, 625)')   # (6,4) và (9,6) – rìa

    def row(self, k):
        return 'document.getElementById("ctl-list").children[%d]' % k

    def inp(self, k):
        return self.row(k) + ".children[1].children[1]"

    def set(self, k, v):
        self.c.eval('var __e = %s; __e.value = "%s"; __e.fire("change", {})' % (self.inp(k), v))

    def warn(self, k):
        return self.j(self.row(k) + '.children.filter(function (c) { return c.tagName === "SMALL"; })[0].textContent')

    def test_o_xoay_mac_dinh_0_va_gioi_han(self):
        self.assertEqual(self.j("(function () { var e = %s; return [e.type, e.min, e.max, e.step, e.value]; })()"
                                % self.inp(0)), ["number", "-180", "180", "1", "0"])
        for sai in ("181", "-181", "1.5", "x"):
            self.set(0, sai)
            self.assertEqual(self.j("[ctlList[0], %s.value]" % self.inp(0)), [{"i": 6, "j": 4}, "0"], sai)
        self.assertEqual([e for e in self.j("__edits()") if e[0] == "PUT"], [])

    def test_dat_goc_gui_len_may_chu_va_bo_khi_ve_0(self):
        self.set(0, "-90")
        self.set(0, "0")
        self.assertEqual([e for e in self.j("__edits()") if e[0] == "PUT"],
                         [["PUT", {"k": 0, "o": {"i": 6, "j": 4}, "xoay": -90}],
                          ["PUT", {"k": 0, "o": {"i": 6, "j": 4, "xoay": -90}, "xoay": 0}]])
        self.assertEqual(self.j("[ctlList[0], __cmds()]"), [{"i": 6, "j": 4}, []])   # không lệnh nào tới xe

    def test_canh_bao_o_ria(self):
        self.set(0, "90")
        self.assertEqual(self.warn(0), "")
        self.set(1, "90")
        self.assertIn("NAK WALL", self.warn(1))
        self.set(1, "0")
        self.assertEqual(self.warn(1), "Nút Xoay khoá: góc 0")

    # ----- nút "Xoay" (28/12/2026) -----
    def song(self, mode="IDLE", ctl="", age=0.1):
        self.c.eval("ctlOnLive({ sta: { mode: '%s', age_s: %s }, ctl: Object.assign({}, CTL_ON, { khoa: false }, %s) })"
                    % (mode, age, ctl or "{}"))

    def nut(self, k):
        return self.row(k) + ".children[1].children[0]"

    def tt(self, k=0):
        return self.j("[!!%s.disabled, %s.title]" % (self.nut(k), self.nut(k)))

    def ly(self):
        return self.j('document.getElementById("ctl-xoay-ly").textContent')

    def xoays(self):
        return self.j("__posts.filter(function (p) { return p[0] === 'xoay'; }).map(function (p) { return p[1].goc; })")

    def test_nut_xoay_hoi_lai_roi_gui_goc_dang_go(self):
        self.song()
        self.assertEqual(self.j("[%s.tagName, %s.textContent]" % (self.nut(0), self.nut(0))), ["BUTTON", "Xoay"])
        self.assertEqual((self.tt(), self.warn(0)), ([True, "Khoá: góc 0"], "Nút Xoay khoá: góc 0"))
        self.c.eval('%s.fire("click", {})' % self.nut(0))
        self.assertEqual(self.xoays(), [])
        # điện thoại: gõ xong bấm nút ngay, ô chưa phát "change"
        self.c.eval('var __e = %s; __e.value = "-90"; __e.fire("input", {})' % self.inp(0))
        self.assertEqual(self.tt()[0], False)
        self.assertEqual((self.warn(0), self.ly()), ("", "Nút Xoay: quay tại chỗ ngay theo góc"))
        self.c.eval('%s.fire("click", {})' % self.nut(0))
        self.assertEqual(self.hop(), [False, "Xe quay tại chỗ -90° (cùng chiều kim đồng hồ) từ hướng đang đứng?", "Quay"])
        self.assertEqual((self.xoays(), self.j("__cmds()")), ([], []))                    # mới hỏi, chưa gửi
        self.c.eval('%s.fire("change", {})' % self.inp(0))                                # ô góc mất focus: hộp vẫn mở
        self.assertFalse(self.hop()[0])
        self.c.eval('__click("ctl-yes"); __click("ctl-yes")')
        self.assertEqual(self.xoays(), [-90])                                             # đúng một lệnh
        self.assertEqual([p[0] for p in self.j("__posts")][-2:], ["points", "xoay"])      # lưu góc trước, quay sau
        self.assertEqual(self.j("ctlList[0].xoay"), -90)
        self.assertEqual((self.hop()[0], self.j("ctlAskYes")), (True, None))

    def hop(self):
        return self.j('["ctl-confirm", "ctl-ask", "ctl-yes"].map(function (x, i) {'
                      ' var e = document.getElementById(x); return i ? e.textContent : !!e.hidden; })')

    def test_nut_xoay_huy_thi_khong_gui(self):
        self.set(0, "90")
        self.song()
        n = self.j("__posts.length")
        self.c.eval('%s.fire("click", {})' % self.nut(0))
        self.assertEqual(self.hop()[1], "Xe quay tại chỗ +90° (ngược chiều kim đồng hồ) từ hướng đang đứng?")
        self.c.eval('__click("ctl-no"); __click("ctl-yes")')
        self.assertEqual((self.hop()[0], self.j("__posts.length")), (True, n))

    def test_nut_xoay_kiem_lai_luc_bam_quay(self):
        self.set(0, "90")
        for kw in ({"mode": "RUN"}, {"mode": "PAUSE"}, {"age": 5}, {"ctl": "{ khoa: true }"}, {"ctl": "{ theo_doi: true }"}):
            self.song()
            self.c.eval('%s.fire("click", {})' % self.nut(0))
            self.assertFalse(self.hop()[0], kw)
            self.song(**kw)
            self.c.eval('__click("ctl-yes")')
            self.assertEqual(self.xoays(), [], kw)

    def test_o_trong_va_goc_sai_khoa_nut(self):
        self.song()
        for v, ly in (("", "chưa nhập góc"), ("0", "góc 0"), ("181", "góc phải nguyên, ±180"), ("1.5", "góc phải nguyên, ±180")):
            self.c.eval('var __e = %s; __e.value = "%s"; __e.fire("input", {})' % (self.inp(0), v))
            self.assertEqual((self.tt(), self.warn(0)), ([True, "Khoá: " + ly], "Nút Xoay khoá: " + ly), v)

    def test_dieu_kien_khoa_giong_di_ngay(self):
        self.set(0, "90")
        chay = "{ lo_trinh: { chay: true, id: 9, diem: [{ i: 6, j: 4, xoay: 90 }, { i: 9, j: 6 }], da_toi: 0, log: [] } }"
        for kw, ly in (({"mode": "RUN"}, "xe đang RUN"), ({"mode": "PAUSE"}, "xe đang PAUSE"),
                       ({"age": 5}, "mất liên kết ESP"), ({"ctl": "{ khoa: true }"}, "bấm Mở khoá"),
                       ({"ctl": "{ duoc_phep: false }"}, "máy này chỉ được xem"), ({"ctl": "{ theo_doi: true }"}, "chờ xong lệnh trước"),
                       ({"ctl": chay}, "lộ trình đang chạy")):
            self.song(**kw)
            self.assertEqual((self.tt()[0], self.tt()[1].lower(), self.ly().lower()),
                             (True, "khoá: " + ly.lower(), "nút xoay: khoá, " + ly.lower()), kw)
            self.c.eval('%s.fire("click", {})' % self.nut(0))
        self.assertEqual(self.xoays(), [])
        self.song("DONE", "{ lo_trinh: { chay: false, id: 9, diem: [], da_toi: 0, log: [], ly_do: '' } }")
        self.assertFalse(self.tt()[0])

    def test_khong_giu_quyen_thi_khoa(self):
        self.set(0, "90")
        self.c.eval("quyenLai = function () { return false; }")
        self.song()
        self.assertEqual(self.tt(), [True, "Khoá: chưa có quyền điều khiển"])

    def test_dang_xoay_tam_dung_xong_huy(self):
        self.set(0, "90")
        q = ("{ lo_trinh: { chay: %s, tam_dung: %s, xong: %s, quay: 90, xoay: 90, ngay: true, id: 9, diem: [], da_toi: 0,"
             " vong: 1, so_vong: 1, ly_do: '%s', log: [] } }")
        st = lambda: self.j('document.getElementById("ctl-route-st").textContent')
        self.song("RUN", q % ("true", "false", "false", ""))
        self.assertEqual((st(), self.tt()[1]), ("Đang xoay tại chỗ +90°.", "Khoá: xe đang xoay tại chỗ"))
        self.assertEqual(self.j("ctlList.length"), 2)                       # danh sách mốc còn nguyên
        self.assertFalse(self.j('document.getElementById("noi-stop").disabled'))
        self.song("PAUSE", q % ("true", "true", "false", ""))
        self.assertIn("để quay nốt. Đang xoay tại chỗ +90°.", st())
        self.assertEqual(self.j("ctlTiepWhy()"), "")
        self.song("DONE", q % ("false", "false", "true", ""))
        self.assertEqual(st(), "Xoay tại chỗ +90°: đã xong.")
        self.song("IDLE", q % ("false", "false", "false", "TURN bị NAK WALL"))
        self.assertEqual(st(), "Xoay tại chỗ ĐÃ HUỶ: TURN bị NAK WALL.")

    def test_tra_loi_vao_su_kien(self):
        self.set(0, "90")
        self.song("IDLE", "{ lo_trinh: { chay: false, id: 0, diem: [], da_toi: 0, log: [], ly_do: '' } }")
        self.c.eval("__reply = { ok: false, ma_loi: 'WALL', lo_trinh: { chay: false, quay: 90, id: 1, diem: [], da_toi: 0, ly_do: 'x',"
                    " log: [{ n: 1, ten: 'TURN +90°', ok: false, ma_loi: 'WALL', info: '' }] } };"
                    ' %s.fire("click", {}); __click("ctl-yes")' % self.nut(0))
        self.assertIn("TURN +90°: NAK/LỖI WALL – quá sát biên", self.j("ctlReplies[0].text"))
        self.c.eval("__reply = { ok: false, ma_loi: 'STATE' }; %s.fire('click', {}); __click('ctl-yes')" % self.nut(0))
        self.assertIn("Xoay +90°: NAK/LỖI STATE", self.j("ctlReplies[0].text"))

    def test_gui_lo_trinh_kem_goc(self):
        self.set(0, "45")
        self.c.eval('__click("ctl-run")')
        self.assertEqual(self.j("__posts.filter(function (p) { return p[0] === 'route'; })[0][1].diem"),
                         [{"i": 6, "j": 4, "xoay": 45}, {"i": 9, "j": 6}])

@unittest.skipIf(dom.MiniRacer is None, "khong co py_mini_racer (pip install mini-racer) – JS CHUA KIEM")
class TestChuongNgaiJs(CtlBase):
    def setUp(self):
        super().setUp()
        self.c.eval('__unlock(); ctlPlanSet({ o: [[8, 4]], canh: [[[6, 4], [7, 4]]], duong: [[6, 4], [6, 5]], loi: "" })')

    def test_khong_them_moc_vao_o_chan_va_gui_ten_ban_do(self):
        self.assertIn("chướng ngại", self.j("ctlAdd(8, 4)"))
        self.assertEqual(self.j("[ctlList.length, __posts.length]"), [0, 0])
        self.assertEqual(self.j("ctlAdd(6, 4)"), "")
        self.assertEqual(self.j("__posts[0][1].ban_do"), "default.json")
        self.c.eval("drawCtlChan()")                            # vẽ không lỗi

    def test_chay_bi_chan_thi_bao_ly_do(self):
        self.c.eval('ctlAdd(6, 4)')
        self.c.eval('__reply = { ok: false, ma_loi: "CHAN", info: "chặng a→b: không có đường",'
                    ' lo_trinh: { chay: false, id: 0, diem: [], log: [] } }; __click("ctl-run")')
        self.assertIn("không có đường", self.j('document.getElementById("ctl-msg").textContent'))

    def test_di_ngay_ne_khong_doi_danh_sach(self):
        self.c.eval('ctlAdd(6, 4); ctlAdd(6, 6)')
        self.c.eval('ctlRouteUpdate({ chay: true, ngay: true, id: 3, diem: [{ i: 6, j: 6 }], da_toi: 0, log: [] })')
        self.assertEqual(self.j("ctlList.length"), 2)
        self.assertIn("Đi ngay", self.j("ctlRouteText()"))


def _mp(diem, lap=False):
    def b(loai, t, moc, het, x1=0):
        return {"loai": loai, "t": t, "x0": 0, "y0": 0, "h0": 0, "x1": x1, "y1": 0, "h1": 0, "moc": moc, "het": het}
    return {"vong1": [b("thang", 2, 0, True, 280), b("quay", 1, 1, False), b("thang", 4, 1, True, 560)],
            "lap": [b("dung", 3, 0, False), b("thang", 4, 1, True, 560)] if lap else [], "loi": "",
            "xuat_phat": "vị trí xe thật", "diem": diem}


@unittest.skipIf(dom.MiniRacer is None, "khong co py_mini_racer (pip install mini-racer) – JS CHUA KIEM")
class TestMoPhongJs(CtlBase):
    def setUp(self):
        super().setUp()
        self.c.eval("var __iv = 0, __cl = 0; setInterval = function () { return ++__iv; };"
                    " clearInterval = function () { __cl++; };")
        self.c.eval(dom._doc("static", "lotrinh_ve.js"))
        self.c.eval("__unlock(); ctlAdd(6, 4); ctlAdd(8, 4)")
        self.plan()
        self.c.eval("__posts.length = 0")

    def plan(self, o=(), **them):
        mp = dict(_mp([{"i": 6, "j": 4}, {"i": 8, "j": 4}]), **them)
        chang = [{"tu": "a", "toi": "b", "dau": [6, 4], "cuoi": [8, 4], "o": [[6, 4], [7, 4], [8, 4]]}]
        self.c.eval("ctlPlanSet(%s)" % json.dumps({"o": list(o), "canh": [], "chang": chang, "loi": "", "mp": mp}))

    def nut(self):
        return self.j('["sim-chay","sim-buoc","sim-dung"].map(function (i) { return !!$(i).disabled; })')

    def sim(self):
        return self.j("[SIM.che, SIM.k, SIM.t, SIM.het]")

    def test_chay_dung_va_khong_gui_lenh(self):
        self.assertEqual(self.nut(), [False, False, True])
        self.c.eval('__click("sim-chay"); simTick(2); simTick(2)')        # bước 0 (2 s), bước 1 (1 s), vào bước 2
        self.assertEqual(self.sim(), ["chay", 2, 1, False])
        self.assertIn("a → b", self.j('$("sim-chang").textContent'))
        self.c.eval('__click("sim-dung")')
        self.assertEqual(self.sim(), ["", 2, 1, False])
        self.assertAlmostEqual(self.j("simViTri().x"), 140)
        self.c.eval('simTick(5)')                                         # đang dừng: không tiến
        self.assertEqual(self.sim(), ["", 2, 1, False])
        self.c.eval('__click("sim-chay"); simTick(100)')
        self.assertEqual(self.sim(), ["", 2, 4, True])
        self.assertIn("ước lượng", self.j('$("sim-tong").textContent'))
        self.assertIn("Đã hết", self.j('$("sim-chang").textContent'))
        self.c.eval('__click("sim-buoc"); drawLoTrinhVe()')
        self.assertEqual(self.j("__posts"), [])                           # không một lời gọi điều khiển
        src = dom._doc("static", "lotrinh_ve.js")
        for cam in ("ctlPost", "ctlSend", "/api/ctl", "method:"):
            self.assertNotIn(cam, src)

    def test_khoa_khi_xe_that_chay_va_ve_dau_khi_doi(self):
        self.c.eval('__click("sim-chay"); simTick(1)')
        self.plan(o=[[2, 2]])                                             # chướng ngại đổi
        self.assertEqual(self.j("[SIM.mp, SIM.che]"), [None, ""])
        self.c.eval('__click("sim-chay"); simTick(1); ctlList[1] = { i: 8, j: 4, xoay: 90 }; simRender()')
        self.assertEqual(self.j("SIM.mp"), None)
        self.assertIn("đang chờ", self.j('$("sim-khoa").textContent'))     # dữ liệu cũ không khớp danh sách
        self.c.eval('ctlRoute = { chay: true, diem: [], da_toi: 0 }; simRender()')
        self.assertEqual(self.nut(), [True, True, True])
        self.assertIn("xe thật đang chạy", self.j('$("sim-khoa").textContent'))
        self.c.eval('__click("sim-chay")')
        self.assertEqual(self.sim()[0], "")

    def test_khong_co_duong_thi_khoa_va_ghi_do(self):
        self.plan(loi="tới mốc b: không có đường")
        self.assertEqual(self.nut(), [True, True, True])
        self.assertIn("không có đường", self.j('$("sim-khoa").textContent'))
        self.c.eval('var __t = []; ctx.fillText = function (t) { __t.push(t); };'
                    ' ctlPlan.chang[0].o = null; drawDuKien()')
        self.assertEqual(self.j("__t"), ["không có đường"])

    def dong(self):
        return self.j('$("sim-ds").children.map(function (li) { return li.textContent; })')

    def sang(self):
        return self.j('$("sim-ds").children.map(function (li, n) { return li.className === "dang" ? n : -1; })'
                      '.filter(function (n) { return n >= 0; })')

    def that(self):
        """Lộ trình a (6,4) → b (8,4) có quay, đi thẳng, Xoay ở b."""
        def b(loai, t, a, c, h0, h1, moc, het):
            return {"loai": loai, "t": t, "x0": a[0], "y0": a[1], "h0": h0, "x1": c[0], "y1": c[1], "h1": h1,
                    "moc": moc, "het": het}
        a, c, pi = (115, 125), (615, 125), math.pi
        self.c.eval("ctlList = [{ i: 6, j: 4 }, { i: 8, j: 4, xoay: 90 }]")
        self.plan(diem=[{"i": 6, "j": 4}, {"i": 8, "j": 4, "xoay": 90}], vong1=[
            b("dung", 0, a, a, pi, pi, 0, True), b("quay", 2, a, a, pi, 0, 1, False),
            b("thang", 4, a, c, 0, 0, 1, False), b("xoay", 2, c, c, 0, pi / 2, 1, True)])

    def test_danh_sach_hanh_dong(self):
        self.that()
        self.assertEqual(self.dong(), [
            "1. Tới mốc a (6,4)",
            "2. Quay tới hướng 0° tại (6,4) (quay \u2212180°) · 2.0 s",
            "3. Đi thẳng 500 mm: (6,4) → (8,4) · 4.0 s",
            "4. Tới mốc b (8,4)",
            "5. Xoay +90° tại b · 2.0 s"])
        self.assertEqual(self.sang(), [])
        thu = []
        self.c.eval('__click("sim-chay")')
        for _ in range(40):
            s = self.sang()
            if s and s[0] not in thu:
                thu.append(s[0])
            self.c.eval("simTick(0.25)")
        self.assertEqual(thu, [0, 1, 2, 4])                # đúng thứ tự ("Tới mốc b" không tốn thời gian)
        self.assertEqual(self.sang(), [4])
        self.c.eval("ctlList = [{ i: 6, j: 4 }, { i: 8, j: 4 }]")
        self.plan()                                        # lộ trình đổi (bỏ Xoay): lập lại, về đầu
        self.assertEqual((self.j("SIM.mp"), self.sang()), (None, []))

    def tu_the(self):
        return self.j("(function (p) { return [p.x, p.y, Math.round(p.h * 1000) / 1000]; })(simViTri())")

    def lop(self):
        return self.j('$("sim-ds").children.map(function (li) { return li.className; })')

    def test_buoc_nhay_ngay_toi_cuoi_tung_dong(self):
        self.that()
        pi = round(math.pi, 3)
        # tư thế cuối của dòng 1..5
        mong = [[115, 125, pi], [115, 125, 0], [615, 125, 0], [615, 125, 0], [615, 125, round(math.pi / 2, 3)]]
        for n, tt in enumerate(mong):
            self.c.eval('__click("sim-buoc")')                            # không gọi simTick: không chờ thời gian
            self.assertEqual((self.sang(), self.tu_the()), ([n], tt), n)
            self.assertEqual(self.lop(), ["xong"] * n + ["dang"] + [""] * (4 - n))
            self.assertEqual(self.j("[SIM.che, SIM.hen]"), ["", None])
        self.assertTrue(self.j("SIM.het"))
        self.c.eval('__click("sim-buoc")')                                # hết lộ trình: về đầu
        self.assertEqual((self.sang(), self.tu_the()), ([0], mong[0]))

    def test_buoc_khi_dang_chay_va_chay_tiep(self):
        self.that()
        self.c.eval('__click("sim-chay"); simTick(0.5)')                  # giữa dòng 2 (quay 2 s)
        self.assertEqual(self.sang(), [1])
        self.c.eval('__click("sim-buoc")')                                # dừng, tới cuối dòng đang chạy
        self.assertEqual((self.sang(), self.tu_the(), self.j("SIM.che")), ([1], [115, 125, 0], ""))
        self.c.eval('__click("sim-chay"); simTick(1)')                    # chạy mượt tiếp từ đó
        self.assertEqual((self.sang(), self.tu_the()), ([2], [240, 125, 0]))
        self.c.eval('__click("sim-dung"); __click("sim-buoc")')           # dừng giữa dòng rồi bấm: cuối dòng đó
        self.assertEqual((self.sang(), self.tu_the()), ([2], [615, 125, 0]))
        self.c.eval('__click("sim-buoc"); __click("sim-chay"); simTick(1)')     # sau "Tới mốc b": chạy Xoay
        self.assertEqual(self.sang(), [4])

    def test_chay_lien_tuc_theo_nhip_khong_nhay(self):
        self.c.eval("var __now = 0, __cb = null; Date.now = function () { return __now; };"
                    " setInterval = function (f) { __cb = f; return 1; };"
                    " clearInterval = function () { __cb = null; };")
        self.that()
        self.c.eval('setPanel("sim"); __click("sim-chay")')
        xs = []
        for _ in range(200):
            self.c.eval("__now += 50; if (__cb) __cb();")
            xs.append(self.j("simViTri().x"))
        self.assertLess(max(abs(u - v) for u, v in zip(xs, xs[1:])), 10)
        self.assertEqual((xs[-1], self.j("SIM.het")), (615, True))
        self.c.eval('__click("sim-chay"); __now += 30000; __cb()')        # hẹn giờ trễ: một nhịp tối đa 0,2 s
        self.assertAlmostEqual(self.j("SIM.k * 100 + SIM.t"), 100.2)

    def _dem_ve(self):
        """[số cung của xe ảo, số đỉnh đường dự kiến]."""
        return self.j("(function () { var a = 0, l = 0; ctx.arc = function () { a++; };"
                      " ctx.moveTo = ctx.lineTo = function () { l++; }; drawXeAo(); var x = a; l = 0; drawDuKien();"
                      " return [x, l]; })()")

    def test_xe_ao_va_doan_tu_xe_chi_hien_dung_cho_185(self):
        self.c.eval("ctlPlan.chang.unshift({ tu: 'xe', toi: 'a', dau: [3, 4], cuoi: [6, 4],"
                    " o: [[3, 4], [4, 4], [5, 4], [6, 4]] })")
        self.c.eval('setPanel("sim")')
        self.assertEqual(self._dem_ve(), [1, 7])                      # xe ảo + xe→a (4 đỉnh) + a→b (3 đỉnh)
        self.c.eval('__click("sim-chay"); simTick(1); setPanel("ctl")')
        truoc = self.sim()
        self.assertEqual(self._dem_ve(), [0, 3])                      # ngoài thẻ: ẩn xe ảo, bỏ đoạn xe→a
        self.assertEqual(self.sim(), truoc)
        self.c.eval('setPanel("sim")')
        self.assertEqual((self._dem_ve()[0], self.sim()), (1, truoc))  # quay lại: đúng trạng thái cũ
        self.c.eval('setPanel("ctl"); ctlRoute = { chay: true, diem: [], da_toi: 0, log: [] }')
        self.assertEqual(self._dem_ve(), [0, 7])                      # đang chạy: vẽ đoạn xe→mốc
        self.c.eval('ctlRoute = { chay: false, diem: [], da_toi: 1, log: [] }')
        self.assertEqual(self._dem_ve(), [0, 3])                      # xong thì xoá

    def test_roi_the_thi_mo_phong_dung_yen_185(self):
        self.c.eval("var __now = 0, __cb = null; Date.now = function () { return __now; };"
                    " setInterval = function (f) { __cb = f; return 1; }; clearInterval = function () { __cb = null; };")
        self.that()
        self.c.eval('setPanel("sim"); __click("sim-chay"); __now += 100; __cb(); setPanel("map")')
        truoc = self.sim()
        self.c.eval("for (var i = 0; i < 50; i++) { __now += 100; __cb(); }")
        self.assertEqual(self.sim(), truoc)
        self.c.eval('setPanel("sim"); __now += 100; __cb()')
        self.assertAlmostEqual(self.j("SIM.k * 100 + SIM.t"), truoc[1] * 100 + truoc[2] + 0.1)

    def test_lap_nhieu_vong(self):
        self.c.eval('ctlList.push({ i: 6, j: 4 }); ctlLoop = true; $("ctl-vong").value = "3"')
        d = [{"i": 6, "j": 4}, {"i": 8, "j": 4}, {"i": 6, "j": 4}]
        self.c.eval("ctlPlan.mp = %s; simRender()" % json.dumps(_mp(d, lap=True)))
        self.assertIn("3 vòng", self.j('$("sim-tong").textContent'))
        self.c.eval('__click("sim-chay"); simTick(7); simTick(3)')
        self.assertEqual(self.j("[SIM.vong, SIM.che]"), [2, "chay"])
        self.assertEqual(self.j('$("sim-vong").textContent'), "Vòng 2/3")
        self.assertIn("Nghỉ giữa", self.dong()[0])
        self.c.eval('simTick(100)')
        self.assertEqual(self.j("[SIM.vong, SIM.het]"), [3, True])

    def test_buoc_qua_nhieu_vong(self):
        self.c.eval('ctlList.push({ i: 6, j: 4 }); ctlLoop = true; $("ctl-vong").value = "3"')
        d = [{"i": 6, "j": 4}, {"i": 8, "j": 4}, {"i": 6, "j": 4}]
        self.c.eval("ctlPlan.mp = %s; simRender()" % json.dumps(_mp(d, lap=True)))
        thu = []
        for _ in range(40):
            self.c.eval('__click("sim-buoc")')
            thu.append((self.j("SIM.vong"), self.sang()[0]))
            if self.j("SIM.het"):
                break
        v1 = [t for t in thu if t[0] == 1]
        v2 = [t for t in thu if t[0] == 2]
        self.assertEqual(thu, v1 + [(2, n) for _, n in v2] + [(3, n) for _, n in v2])
        self.assertEqual([n for _, n in v1], list(range(len(v1))))        # đúng từng dòng, không bỏ dòng nào
        self.assertEqual([n for _, n in v2], list(range(len(v2))))
        self.assertEqual(self.j('$("sim-vong").textContent'), "Vòng 3/3")
        self.assertIn("Nghỉ giữa", self.dong()[0])

    def test_lop_nho_va_doi_thuoc_tinh(self):
        self.c.eval('var e = $("lt-xc-day"); e.value = "7"; e.fire("input", {});'
                    ' var h = $("lt-dk-hien"); h.checked = false; h.fire("change", {})')
        self.assertEqual(self.j("[LT.xc.day, LT.dk.hien]"), [7, False])
        self.assertEqual(self.j('JSON.parse(uiRecall("lop-lo-trinh", "{}")).xc.day'), 7)
        self.c.eval('LT.xc.day = 3; LT.dk.hien = true; ltNap()')          # tải lại trang
        self.assertEqual(self.j("[LT.xc.day, LT.dk.hien]"), [7, False])

    def test_duong_xe_chay_gop_va_xoa_khi_luot_moi(self):
        self.c.eval('vetNhan({ lan: 5, tu: 0, diem: [[0,0,0],[10,0,0]] }); vetNhan({ lan: 5, tu: 2, diem: [[20,0,0]] })')
        self.assertEqual(self.j("[vetDiem.length, vetTu]"), [3, 3])
        self.c.eval('vetNhan({ lan: 6, tu: 0, diem: [[1,1,0]] })')
        self.assertEqual(self.j("[vetDiem.length, vetTu, vetLan]"), [1, 1, 6])


@unittest.skipIf(dom.MiniRacer is None, JS_SKIP)
class TestKhoaChinhLoTrinh(CtlBase):
    """Xe đang chạy (kể cả do lệnh gõ terminal): khoá mọi thao tác CHỈNH lộ trình.

    Lỗi 21/12/2026: đang chạy lộ trình mà bấm "Xoá hết" vẫn xoá mất danh sách mốc.
    """

    def setUp(self):
        super().setUp()
        self.c.eval('__unlock(); __click("ctl-pick"); __tap(115, 125); __tap(615, 125); __click("ctl-pick")')

    def live(self, mode, route="null"):
        self.c.eval("ctlOnLive({ ctl: Object.assign({}, CTL_ON, { lo_trinh: %s }),"
                    " sta: { mode: '%s', age_s: 0.1, loc: 2 } })" % (route, mode))

    def nut(self):
        return self.j('["ctl-run","ctl-clear","ctl-pick"].map(function (i) {'
                      ' return !!document.getElementById(i).disabled; })'
                      '.concat(document.getElementById("ctl-list").children[0].children'
                      '.filter(function (c) { return c.tagName === "BUTTON" || c.className === "ctl-xoay"; })'
                      '.map(function (c) { return !!(c.disabled || (c.children[1] && c.children[1].disabled)); }))')

    def dong(self):
        return self.j('[document.getElementById("ctl-ban").hidden,'
                      ' document.getElementById("ctl-ban").textContent]')

    def test_xe_chay_bang_lenh_terminal_cung_khoa(self):
        self.live("IDLE")
        self.assertEqual(self.nut(), [False, False, False, False, False, False])   # run, clear, pick, Xoay, Đi ngay, Xoá
        self.assertEqual(self.dong()[0], True)
        self.live("RUN")                                   # không có lộ trình của pi_map: vẫn là xe đang chạy
        self.assertEqual(self.nut(), [True] * 6)
        self.assertEqual(self.dong(), [False, "Đang chạy – khoá chỉnh lộ trình (PAUSE/STOP/Huỷ vẫn dùng được)"])
        self.assertEqual(self.j("ctlBanWhy()"), "Xe đang RUN")

    def test_bam_xoa_het_khi_dang_chay_thi_khong_mat_moc(self):
        self.live("RUN")
        self.c.eval('__click("ctl-clear"); ctlRemove(0); ctlSetTurn(0, "90")')
        self.assertEqual(self.j("[ctlList.length, __edits().length, __cmds()]"), [2, 2, []])
        self.assertIn("danh sách bị khoá", self.j('ctlAdd(8, 4)'))      # thêm mốc cũng bị chặn

    def test_lo_trinh_dang_chay_va_PAUSE_deu_khoa_chinh(self):
        for tam in ("false", "true"):
            self.live("RUN" if tam == "false" else "PAUSE", R % (1, "true", tam, 1, ""))
            self.assertEqual(self.nut()[:3], [True, True, True], tam)
            self.assertEqual(self.dong()[0], False, tam)

    def test_mo_lai_khi_DONE_va_sau_khi_huy_lo_trinh(self):
        self.live("DONE", R % (1, "true", "false", 1, ""))
        self.assertEqual(self.nut()[:3], [True, True, True])            # lộ trình vẫn chạy: còn khoá
        self.live("DONE")
        self.assertEqual((self.nut()[:3], self.dong()[0]), ([False, False, False], True))
        self.live("PAUSE", R % (1, "true", "true", 1, ""))              # PAUSE giữa lộ trình: khoá
        self.assertEqual(self.nut()[:3], [True, True, True])
        self.live("PAUSE", R % (1, "false", "false", 1, "người dùng bấm Huỷ lộ trình"))
        self.assertEqual((self.nut()[:3], self.dong()[0]), ([False, False, False], True))

    def ly(self):
        return self.j('["ctl-run-ly", "ctl-tiep-ly"].map(function (i) {'
                      ' return document.getElementById(i).textContent; })')

    def test_ly_do_duoi_nut_gop_ca_khoa_chinh_lo_trinh(self):
        """ctlBanWhy() phải hiện dưới nút chạy, kể cả khi xe chạy bằng lệnh terminal."""
        self.c.eval("CTL_ON.tien_do = { k: 1, con: 1, tong: 2, pose_ok: true };")
        self.live("IDLE")
        self.assertEqual(self.ly(), ["Sẵn sàng"] * 2)
        self.live("RUN")
        self.assertEqual(self.ly(), ["Khoá: xe đang RUN"] * 2)
        self.c.eval('__click("ctl-run"); __click("ctl-tiep")')
        self.assertEqual(self.j("__cmds()"), [])
        self.live("RUN", R % (1, "true", "false", 1, ""))
        self.assertEqual(self.ly(), ["Khoá: lộ trình đang chạy"] * 2)
        self.live("PAUSE", R % (1, "true", "true", 1, ""))              # dừng dở: chỉ "Chạy mốc hiện tại" bấm được
        self.assertEqual(self.ly(), ["Khoá: lộ trình đang dừng dở", "Sẵn sàng"])
        self.live("PAUSE")                                              # không còn lộ trình: luật 2.5.1, cho chạy
        self.assertEqual(self.ly(), ["Sẵn sàng"] * 2)

    def test_pause_stop_huy_van_bam_duoc(self):
        self.live("RUN", R % (1, "true", "false", 1, ""))
        self.assertEqual(self.j('["ctl-stop","noi-pause","noi-stop","ctl-cancel"].map(function (i) {'
                                ' return !!document.getElementById(i).disabled; })'), [False] * 4)
        self.assertFalse(self.j('document.getElementById("ctl-cancel").hidden'))


if __name__ == "__main__":
    unittest.main()
