# -*- coding: utf-8 -*-
"""Khối "Nhật ký": cảnh báo điểm đo vào log (không còn khung đỏ giữa trang), gộp dòng trùng, tối đa 100."""
import json
import os
import unittest

TV = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tagview")

try:
    from py_mini_racer import MiniRacer
except ImportError:
    MiniRacer = None

GIA = r"""
  var window = globalThis, __els = {};
  function El() { var e = { children: [], value: "", innerHTML: "", textContent: "", hidden: false, style: {},
    open: false, classList: { toggle: function () {}, add: function () {}, remove: function () {} }, parentNode: {},
    appendChild: function (c) { e.children.push(c); }, setAttribute: function () {},
    addEventListener: function (t, f) { e["on_" + t] = f; }, insertAdjacentHTML: function () {},
    removeChild: function () {}, firstChild: null }; return e; }
  var document = { getElementById: function (i) { return __els[i] || (__els[i] = El()); },
    createElement: El, createElementNS: El };
  var setTimeout = function () {}, addEventListener = function () {};
  window.requestAnimationFrame = function () {};
  var MapView = { SCALE: 1, frame: function () { return { base: {} }; }, home: function () { return {}; },
    P: function (f, x, y) { return [x, y]; }, GRID: [] };
  var __an = { visible: false, reason: "Ngoài khung (lề -12 px)" }, __thay = { visible: true, reason: "Thấy" };
  var __plan = { room: {}, run_area: {}, tags: [], warnings: ["Tag 7: ... --dist"], dist_m: 1,
    cam_ext: { x_m: .1, y_m: 0, pitch_deg: -14.8 }, half_fov_h_left: 20, half_fov_h_right: 20,
    visibility: [[{ tag_id: 7, is_target: true, do_tay: __thay, fit_cu: __an }]],
    points: [{ tag_id: 7, x_mm: 212, y_mm: 537, yaw_deg: 0, direction: "",
               warns: ["SAT TUONG +x (le 150 mm < 200)"] }] };
  var fetch = function (u) { var j = u === "/api/calib/plan" ? __plan : { marks: [], rows: [] };
    return Promise.resolve({ status: 200, json: function () { return Promise.resolve(j); } }); };
"""


def doc(*p):
    with open(os.path.join(TV, *p), encoding="utf-8") as fh:
        return fh.read()


class TestTrang(unittest.TestCase):
    def test_khong_con_khung_do_va_nhat_ky_o_cuoi(self):
        html = doc("templates", "index.html")
        for f in ("templates/index.html", "static/calib.js", "static/tagview.css"):
            self.assertNotIn("redbox", doc(f), f)
        self.assertNotIn("cal-warn", html)
        self.assertGreater(html.index('id="nhat-ky"'), html.index('id="hc-kq"'))
        self.assertLess(html.index("nhatky.js"), html.index("tagview.js"))


@unittest.skipIf(MiniRacer is None, "khong co py_mini_racer – JS CHUA KIEM")
class TestNhatKy(unittest.TestCase):
    def setUp(self):
        self.c = MiniRacer()
        self.c.eval(GIA)
        self.c.eval(doc("static", "nhatky.js"))
        self.j = lambda e: json.loads(self.c.eval("JSON.stringify(%s)" % e))

    def test_canh_bao_diem_do_vao_log(self):
        self.c.eval(doc("static", "calib.js"))
        ds = self.j("__els['nk-ds'].innerHTML")
        self.assertIn("Tag 7: thẻ bị cắt mép khung ảnh ở điểm đặt xe (pitch −4,24°). "
                      "Chọn điểm gần thẻ hơn (khoảng 0,8 m).", ds)
        self.assertIn("Tag 7: điểm đặt xe quá sát tường +x (cách 150 mm, cần ít nhất 200 mm).", ds)
        self.assertNotIn("--dist", ds)
        self.assertNotIn("redbox", self.j("__els['cal-info'].innerHTML"))
        self.assertTrue(self.j("__els['nhat-ky'].open"))
        dau = "__els['cal-tags'].children[0].children[0]"
        self.assertEqual(self.j(dau + ".textContent"), "⚠")
        self.assertIn("pitch −4,24°", self.j(dau + ".title"))
        self.c.eval("__els['nk-xoa'].on_click(); __els['nhat-ky'].open = false;")
        self.c.eval(dau + ".onclick({ stopPropagation: function () {} });")
        self.assertTrue(self.j("__els['nhat-ky'].open"))
        self.assertIn("pitch −4,24°", self.j("__els['nk-ds'].innerHTML"))

    def test_ke_hoach_loi_hien_ly_do(self):
        self.c.eval("var __html = ''; document.getElementById('cal-info').insertAdjacentHTML = function (v, h) { __html += h; };"
                    "__plan = { ok: false, error: 'tag 4 thiếu trường <zt>' };")
        self.c.eval(doc("static", "calib.js"))
        self.assertIn("Không lập được kế hoạch điểm đo: tag 4 thiếu trường &lt;zt&gt;.", self.j("__html"))
        self.assertIn("tag 4 thiếu trường", self.j("__els['nk-ds'].innerHTML"))

    def test_ke_hoach_cu_bao_loi_lap_lai(self):
        self.c.eval("__plan.loi_lap_lai = 'hỏng';")
        self.c.eval(doc("static", "calib.js"))
        self.assertIn("lập lại bị lỗi: hỏng.", self.j("__els['nk-ds'].innerHTML"))

    def test_gop_trung_toi_da_100_va_xoa(self):
        self.c.eval("NhatKy.them('tin', 'a'); NhatKy.them('tin', 'b'); NhatKy.them('tin', 'a');")
        ds = self.j("__els['nk-ds'].innerHTML")
        self.assertEqual(ds.count("<li"), 2)
        self.assertLess(ds.index("a (x 2)"), ds.index(">b<"))
        self.assertFalse(self.j("__els['nhat-ky'].open"))                    # chỉ thông tin: không tự mở
        self.c.eval("for (var i = 0; i < 3; i++) NhatKy.doi('s', 'canh', 'x');")
        self.assertNotIn("x (x", self.j("__els['nk-ds'].innerHTML"))
        self.c.eval("for (var i = 0; i < 120; i++) NhatKy.them('tin', 'd' + i);")
        self.assertEqual(self.j("__els['nk-ds'].innerHTML").count("<li"), 100)
        self.c.eval("__els['nk-xoa'].on_click()")
        self.assertIn("chưa có gì", self.j("__els['nk-ds'].innerHTML"))


if __name__ == "__main__":
    unittest.main()
