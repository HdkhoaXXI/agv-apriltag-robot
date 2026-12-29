# -*- coding: utf-8 -*-
"""1.8.3: biểu tượng trên bản đồ có cỡ THẬT (mm) – đo ở zoom nhỏ nhất, mặc định và lớn nhất."""
import json
import unittest

import test_js_dom as dom

CELL = {"x0_mm": -1510, "y0_mm": -1000, "cell_mm": 250, "i": [1, 9], "j": [1, 6]}
ZOOM = (0.01, 0.2, 4.0)          # VIEW_SCALE_MIN, thường dùng, VIEW_SCALE_MAX


@unittest.skipIf(dom.MiniRacer is None, "khong co py_mini_racer (pip install mini-racer) – JS CHUA KIEM")
class TestCoThat(unittest.TestCase):
    def setUp(self):
        self.c = dom.TestTrangTrongV8.ctx(dom.TestTrangTrongV8())
        for f in ("ctl.js", "lotrinh_ve.js", "tags.js"):
            self.c.eval(dom._doc("static", f))
        self.c.eval('__boot(); document.fire("DOMContentLoaded", {});')
        self.c.eval("ctlInfo = { o: %s }; ctlList = [{ i: 6, j: 4 }]; live.done = { x_mm: 120, y_mm: 120, err_mm: 7 };"
                    % json.dumps(CELL))
        self.c.eval("var __arc = [], __font = [], __icon = [], __sq = [];"
                    " ctx.arc = function (x, y, r) { __arc.push(r); };"
                    " ctx.fillText = function (s) { __font.push([String(s), parseFloat(/([\\d.]+)px/.exec(ctx.font)[1])]); };"
                    " ctx.fillRect = function (x, y, w) { __sq.push(w); };"
                    " drawIcon = function (c, id, x, y, px) { __icon.push([id, px]); return true; };")

    def j(self, expr):
        return json.loads(self.c.eval("JSON.stringify(%s)" % expr))

    def ve(self, scale, lenh):
        self.c.eval("setView({ scale: %r, panX: 0, panY: 0, w: view.w, h: view.h });"
                    " __arc = []; __font = []; __icon = []; __sq = []; %s" % (scale, lenh))
        self.assertAlmostEqual(self.j("scale"), scale)

    def kiem(self, got, mm, scale, he_so=1.0):
        self.assertAlmostEqual(got, max(6, mm * scale) * he_so, places=3, msg=(mm, scale))

    def test_moc_dau_dich(self):
        for s in ZOOM:
            self.ve(s, "drawCtlDich();")
            self.kiem(self.j("__arc")[0], 120, s, 0.5)
            chu, px = self.j("__font")[0]
            self.assertEqual(chu, "a")
            self.assertAlmostEqual(px, max(9, round(max(6, 120 * s) * 0.55)))
            self.ve(s, "var __h = []; var m = drawMoc; drawMoc = function (h, x, y, co) { __h.push(co); };"
                       " vtDau = function () { return [0, 0]; }; vtDich = function () { return [115, 125]; };"
                       " var d = drawCtlDich; drawCtlDich = function () {}; drawViTri(); drawMoc = m; drawCtlDich = d;")
            for nua in self.j("__h"):
                self.kiem(nua, 150, s, 0.5)
            self.assertEqual(len(self.j("__h")), 2)
            self.assertGreaterEqual(self.j("__font")[-1][1], 10)              # "sai … mm" vẫn đọc được

    def test_khong_to_hon_o_luoi_khi_thu_nho(self):
        o = 250 * 0.05                                  # cạnh ô ở zoom 0,05 px/mm
        self.ve(0.05, "drawCtlDich();")
        self.assertLess(2 * self.j("__arc")[0], o)

    def test_doi_co_va_bo_so_px_da_nho(self):
        self.c.eval('var e = $("moc-co"); e.value = "200"; e.fire("input", {});')
        self.ve(0.2, "drawCtlDich();")
        self.assertAlmostEqual(self.j("__arc")[0], 20)
        self.c.eval("__LS['agvmap.ui.lop-lo-trinh'] = JSON.stringify({ dau: { co: 9 }, dich: { co: 10, hinh: 'co' } });"
                    " LT.dau.co = 150; LT.dich.co = 150; ltNap();")
        self.assertEqual(self.j("[LT.dau.co, LT.dich.co, LT.dich.hinh]"), [150, 150, "co"])
        self.c.eval("LT.dich.co = 300; ltLuu(); LT.dich.co = 150; ltNap();")       # số mm mới thì nhớ
        self.assertEqual(self.j("LT.dich.co"), 300)

    def test_bieu_tuong_khac(self):
        for s in ZOOM:
            self.ve(s, "drawOrigin();")                            # chữ trục bằng cỡ nhãn ô lưới
            self.assertAlmostEqual(self.j("__font")[0][1], max(8, 45 * s))
            self.ve(s, "live.fixes = [{ kind: 'SET', x_mm: 0, y_mm: 0, dx_mm: 5, dy_mm: 5, age_s: 1 }]; drawLiveFixes();")
            self.kiem(self.j("__arc")[0], 32, s, 0.5)
            self.kiem(self.j("__icon")[0][1], 60, s)
            self.ve(s, "live.tags_du_doan = { ids: [6] }; drawPredictedTags();")
            self.assertEqual(self.j("__arc"), [])                  # khung theo thanh tag, không còn vòng tròn
            h = self.j("tagHinh(mapData.tags[0])")
            self.kiem(h["dai"], 250, s)
            self.kiem(h["day"], 250, s, 0.25)
        self.assertEqual(self.j("__errors"), [])


if __name__ == "__main__":
    unittest.main()
