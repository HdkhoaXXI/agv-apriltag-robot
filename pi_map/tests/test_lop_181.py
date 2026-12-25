# -*- coding: utf-8 -*-
"""1.8.1: lớp "Biên giới hạn", "Lớp lộ trình" (thứ tự, thuộc tính, Vị trí), Xoá quỹ đạo ở máy chủ, T_max."""
import json
import unittest

import test_js_dom as dom
import app as webapp
import quyen_thu
import cho_pose
import ctl_lotrinh
import map_layers

KHOANG = "(function () { return %s; })()"


class TestMayChu(unittest.TestCase):
    def test_t_max_1500(self):
        self.assertEqual(json.loads(cho_pose.CAU_HINH.read_text(encoding="utf-8"))["t_max_ms"], 1500)

    def test_lop_bien_mac_dinh_tat_va_giu_mau_rieng(self):
        m = map_layers.ensure_layers({"layers": [{"id": "hinh_ve"}, {"id": "dien_tich_chay"}]})
        ids = [x["id"] for x in m["layers"]]
        self.assertLess(ids.index("bien_gioi_han"), ids.index("dien_tich_chay"))
        b = map_layers.get_layer(m, map_layers.LAYER_BIEN)
        self.assertFalse(b["hien"])
        b["hien"] = True
        b["kieu"].update(mau_ngoai="#112233", mau_cam="#445566", net="cham", day=4, alpha=0.3)
        b2 = map_layers.get_layer(map_layers.ensure_layers(json.loads(json.dumps(m))), map_layers.LAYER_BIEN)
        self.assertEqual(b2, b)
        chay = map_layers.get_layer(m, map_layers.LAYER_CHAY)
        self.assertNotIn("mau_ngoai", chay["kieu"])
        chay["kieu"].update(chan="#010203", chan_alpha=0.6)          # màu ô bị chặn lưu theo bản đồ
        self.assertEqual(map_layers.get_layer(map_layers.ensure_layers(json.loads(json.dumps(m))),
                                              map_layers.LAYER_CHAY), chay)

    def test_xoa_quy_dao_o_may_chu(self):
        r = ctl_lotrinh.LoTrinh(None, webapp.STATE, lambda i, j: (0, 0))
        r._vet, r._vet_lan = [[0, 0, 0], [100, 0, 0]], 7
        r.vet_xoa()
        j = r.vet(7, 2)
        self.assertEqual((j["diem"], j["tu"]), ([], 0))
        self.assertNotEqual(j["lan"], 7)                 # trang đang mở bỏ phần đã tải

    def test_api_xoa_goi_may_chu(self):
        goi = []
        cu = (webapp.CTL, webapp._route)
        self.addCleanup(lambda: (setattr(webapp, "CTL", cu[0]), setattr(webapp, "_route", cu[1])))
        webapp.CTL = object()
        webapp._route = lambda: type("R", (), {"vet_xoa": lambda s: goi.append(1)})()
        self.assertTrue(quyen_thu.may().delete("/api/track").get_json()["ok"])
        self.assertEqual(goi, [1])


@unittest.skipIf(dom.MiniRacer is None, "khong co py_mini_racer (pip install mini-racer) – JS CHUA KIEM")
class Base(unittest.TestCase):
    def setUp(self):
        self.c = dom.TestTrangTrongV8.ctx(dom.TestTrangTrongV8())
        for f in ("ctl.js", "lotrinh_ve.js"):
            self.c.eval(dom._doc("static", f))
        self.c.eval('__boot(); document.fire("DOMContentLoaded", {});')

    def j(self, expr):
        return json.loads(self.c.eval("JSON.stringify(%s)" % expr))


class TestBienGioiHan(Base):
    def setUp(self):
        super().setUp()
        self.c.eval("mapData = JSON.parse(JSON.stringify(__MAP)); mapData.readonly = true;"
                    " mapData.grid.classification[0][0] = 'blocked'; mapData.grid.classification[1][0] = 'no_turn';"
                    " mapData.layers.splice(1, 0, { id: 'bien_gioi_han', ten: 'Biên giới hạn', hien: false,"
                    " bounds: null, luoi: false, kieu: { nen: null, khung: null, net: 'dut', day: 2, alpha: 1,"
                    " mau_ngoai: '#aa0000', mau_cam: '#bb8800' } }); showTags = false;")

    def mau_to(self):
        return self.j("(function () { __ctx.__ops = []; draw(); return __ctx.__ops.filter(function (o) {"
                      " return o[0] === 'fillRect'; }).map(function (o) { return o[1]; }); })()")

    def test_tat_thi_o_cung_mau_dien_tich_chay(self):
        mau = self.mau_to()
        self.assertEqual(len(mau), 2, mau)                       # chỉ nền hai lớp diện tích, ô không tô riêng
        self.c.eval("uiLayerDat(1, 'hien', true); uiLayerDat(2, 'chan', '#123456'); uiLayerDat(2, 'chan_alpha', '40')")
        mau = self.mau_to()                                      # ngoài biên + cấm quay: CÙNG một màu
        self.assertEqual((mau.count("#123456"), mau.count("#aa0000"), mau.count("#bb8800")), (2, 0, 0), mau)
        self.assertEqual(self.j("kieuOChan()"), {"mau": "#123456", "alpha": 0.4})

    def test_net_va_alpha_ap_dung_va_duoc_nho(self):
        self.c.eval("var __d = []; ctx.setLineDash = function (a) { __d.push(a.slice()); };"
                    " uiLayerDat(1, 'hien', true); uiLayerDat(1, 'net', 'cham'); uiLayerDat(1, 'day', '5');"
                    " __d = []; drawLayerBound(mapData.layers[1]);")
        self.assertIn([5, 10], self.j("__d"))
        self.c.eval("uiLayerDat(2, 'net', 'cham'); showGrid = false; __d = []; drawLayerArea(mapData.layers[2]);")
        self.assertEqual(self.j("__d"), [[2, 4], []])            # cả 4 cạnh theo nét của lớp, không ép đứt
        self.c.eval("uiLayerDat(2, 'alpha', '40')")
        self.assertTrue(self.j("mapData.layers[2].kieu.nen"))    # α có tác dụng cả khi đang theo màu giao diện
        self.c.eval("uiLayerDoi(3, 0)")
        thu = self.j("mapData.layers.map(function (l) { return l.id; })")
        self.c.eval("var __f = JSON.parse(JSON.stringify(__MAP)).layers; __f.splice(1, 0, { id: 'bien_gioi_han',"
                    " ten: 'b', hien: false, kieu: { net: 'dut', day: 2, alpha: 1 } }); mapData.layers = __f;"
                    " uiLayerNap();")                             # tải lại trang: bản đồ chỉ đọc
        self.assertEqual(self.j("mapData.layers.map(function (l) { return l.id; })"), thu)
        b = self.j("layerFind(mapData, 'bien_gioi_han')")
        self.assertEqual((b["hien"], b["kieu"]["net"], b["kieu"]["day"]), (True, "cham", 5))

    def test_banh_rang_va_keo_tha_dung_chung(self):
        html = self.j('(uiLayerList(), $("layer-list").innerHTML)')
        self.assertEqual(html.count('href="#i-gear"'), 3)
        self.assertIn('data-f="chan"', html)
        self.assertIn('data-f="chan_alpha"', html)
        self.assertNotIn('data-f="mau_cam"', html)
        for ten in ("vt", "moc", "dk", "xc", "chon", "vat", "vien"):
            self.assertIn(f'<li draggable="true" class="gon" id="lt-lop-{ten}">', dom.HTML)
            self.assertIn(f'id="lt-gear-{ten}"', dom.HTML)
        self.assertNotIn('class="gon mo"', dom.HTML)              # menu mặc định đóng


class TestLopLoTrinh(Base):
    def dat(self, i, v, su_kien="change"):
        key = "checked" if isinstance(v, bool) else "value"
        self.c.eval('var e = $("%s"); e.%s = %s; e.fire("%s", {});' % (i, key, json.dumps(v), su_kien))

    def test_thu_tu_ve_va_nho_khi_tai_lai(self):
        ve = ("(function () { var o = []; drawDuKien = function () { o.push('dk'); }; drawXeChay = function () {"
              " o.push('xc'); }; drawViTri = function () { o.push('vt'); }; drawCtlDich = function () { o.push('moc'); }; drawXeAo = function () {};"
              " drawLoTrinhVe(); return o; })()")
        self.assertEqual(self.j(ve), ["xc", "dk", "moc", "vt"])          # trên cùng vẽ sau cùng
        self.c.eval("ltDoiThuTu(0, 2)")
        self.assertEqual(self.j(ve), ["xc", "vt", "dk", "moc"])
        self.dat("vt-dich-hinh", "co")
        self.dat("vt-dau-mau", "#123456", "input")
        self.dat("vt-dich-co", "140", "input")
        self.dat("lt-dk-net", "cham")
        self.c.eval("LT.thu_tu = LT_LOP.slice(); LT.dich.hinh = 'ghim'; LT.dau.mau = ''; LT.dich.co = 10;"
                    " LT.dk.net = 'dut'; ltNap()")
        self.assertEqual(self.j("[LT.thu_tu, LT.dich.hinh, LT.dau.mau, LT.dich.co, LT.dk.net]"),
                         [["moc", "dk", "vt", "xc", "chon", "vat", "vien"], "co", "#123456", 140, "cham"])

    def test_lop_moc_rieng_va_chuyen_ban_nho_cu(self):
        self.assertEqual(self.j("[LT.moc.hien, LT.moc.hinh, LT.moc.co, LT.moc.alpha, LT.moc.chu, LT.thu_tu]"),
                         [True, "tron", 120, 1, True, ["vt", "moc", "dk", "xc", "chon", "vat", "vien"]])
        self.assertIn('id="lt-lop-moc"', dom.HTML)
        self.assertNotIn('id="vt-moc-co"', dom.HTML)
        # bản nhớ cũ (3 lớp, Vị trí đang tắt, mốc 200 mm): giữ nguyên cái người dùng thấy
        self.c.eval("__LS['agvmap.ui.lop-lo-trinh'] = JSON.stringify({ don_vi: 'mm', vt: { hien: false, sai: true },"
                    " moc: { co: 200 }, thu_tu: ['dk', 'vt', 'xc'] }); LT.moc.co = 120; ltNap();")
        self.assertEqual(self.j("[LT.moc.hien, LT.moc.co, LT.thu_tu]"), [False, 200, ["dk", "vt", "moc", "xc", "chon", "vat", "vien"]])
        self.dat("moc-hinh", "ghim")
        self.dat("moc-hien", True)
        self.dat("moc-chu", False)
        self.c.eval("LT.moc.hinh = 'tron'; LT.moc.chu = true; LT.moc.hien = false; ltNap();")
        self.assertEqual(self.j("[LT.moc.hien, LT.moc.hinh, LT.moc.chu]"), [True, "ghim", False])

    def test_hinh_xe_200(self):
        c, j = self.c, self.j
        c.eval("var __g = []; ['arc','arcTo','moveTo','lineTo','rotate'].forEach(function (n) { ctx[n] = function () {"
               " __g.push([n].concat([].slice.call(arguments))); }; });"
               " scale = view.scale = 0.5; showCone = false; function __ve() { __g = []; drawLiveVehicle();"
               " return __g.map(function (g) { return g[0]; }); }"
               " function __dat(i, v) { var e = $(i); e.value = v; e.fire(i === 'xe-alpha' ? 'input' : 'change', {}); }")
        self.assertEqual(j("[XE.hinh, __ve()]"), ["tron", ["rotate", "arc"]])            # bỏ vạch hướng và tam giác
        self.assertEqual(j("__g[1][3]"), 40)
        c.eval("__dat('xe-hinh', 'chu_nhat')")
        self.assertEqual(j("__ve()"), ["rotate", "moveTo"] + ["arcTo"] * 4)
        self.assertEqual(j("__g[2].slice(1, 5)"), [71.5, -50, 71.5, 50])                  # trước 143, rộng 200
        # đa giác: vẽ trên bản đồ (xem tests/test_xe_hinh.py); ở đây chỉ kiểm phần VẼ ra canvas
        c.eval("__dat('xe-hinh', 'da_giac'); XE.diem = [[100, 0], [-50, 60], [-50, -60]];")
        self.assertEqual(j("__ve()"), ["rotate", "moveTo", "lineTo", "lineTo"])
        self.assertEqual(j("__g[2].slice(1)"), [-25, -30])                                # +y = trái = lên trên
        c.eval("xeLuu(); __dat('xe-alpha', '50'); XE.hinh = 'tron'; XE.alpha = 1; XE.diem = []; xeGan();")
        self.assertEqual(j("[XE.hinh, XE.alpha, XE.diem.length]"), ["da_giac", 0.5, 3])   # tải lại: nhớ
        self.assertEqual(j("__errors"), [])

    def vi_tri(self):
        """(số nét, chữ) của hai biểu tượng vị trí."""
        return self.j("(function () { var o = []; var m = drawMoc; drawMoc = function (h, x, y, co, mau) {"
                      " var q = canvasToMm(x, y); o.push([h, Math.round(q[0]), Math.round(q[1])]); };"
                      " drawCtlDich = function () {}; __ctx.__ops = []; drawViTri(); drawMoc = m;"
                      " return [o, __ctx.__ops.filter(function (x) { return x[0] === 'text'; })"
                      ".map(function (x) { return x[1]; })]; })()")

    def test_dau_dich_va_nhan_sai(self):
        self.c.eval("ctlInfo = { o: { x0_mm: -1510, y0_mm: -1000, cell_mm: 250, i: [1,9], j: [1,6] } };"
                    " ctlRoute = { chay: true, diem: [{i:6,j:4},{i:8,j:4}], da_toi: 1, vong: 1, xuat_phat: [0,0] };"
                    " live.done = { x_mm: 620, y_mm: 130, err_mm: 12 };")
        moc, chu = self.vi_tri()
        self.assertEqual(moc, [["tron", 115, 125], ["ghim", 615, 125]])
        self.assertEqual(chu, ["sai 12 mm"])                       # done cách mốc 5 mm -> có nhãn
        self.c.eval("ctlRoute.da_toi = 0; live.done = { x_mm: 120, y_mm: 120, err_mm: 7 };")
        moc, chu = self.vi_tri()
        self.assertEqual(moc, [["tron", 0, 0], ["ghim", 115, 125]])
        self.assertEqual(chu, ["sai 7 mm"])
        self.dat("vt-dich-sai", False)
        self.assertEqual(self.vi_tri()[1], [])
        self.dat("vt-dich-hien", False)
        self.assertEqual([m[0] for m in self.vi_tri()[0]], ["tron"])
        self.dat("vt-hien", False)
        self.assertEqual(self.vi_tri()[0], [])

    def test_bo_bieu_tuong_dich_cu(self):
        self.assertIsNotNone(self.j("live.goal"))
        self.dat("vt-hien", False)
        chu = self.j("(function () { __ctx.__ops = []; draw(); return __ctx.__ops.filter(function (o) {"
                     " return o[0] === 'text'; }).map(function (o) { return o[1]; }); })()")
        self.assertNotIn("đích", chu)
        icon = self.j("__ctx.__ops.filter(function (o) { return o[0] === 'icon'; }).map(function (o) { return o[4]; })")
        for d in dom.SYMS["i-flag"]:
            self.assertNotIn(d, icon)

    def test_sau_hinh_deu_ve_duoc(self):
        for hinh in self.j("LT_HINH"):
            n = self.j("(function () { __ctx.__ops = []; drawMoc('%s', 50, 50, 10, '#010203');"
                       " return __ctx.__ops.length; })()" % hinh)
            self.assertGreater(n, 0, hinh)
        self.assertEqual(self.j("__errors"), [])

    def test_o_bat_tat_quy_dao(self):
        self.dat("qd-che-do", "giay")
        self.dat("lt-xc-hien", False)
        self.assertEqual(self.j("LT.xc.che"), "tat")
        self.dat("lt-xc-hien", True)
        self.assertEqual(self.j("LT.xc.che"), "giay")


if __name__ == "__main__":
    unittest.main()
