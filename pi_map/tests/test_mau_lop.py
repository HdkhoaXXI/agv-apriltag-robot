# -*- coding: utf-8 -*-
"""2.8.0: ba lớp "Ô đang chọn", "Ô vật cản tự động", "Viền CAUTION" của khung "Lớp lộ trình" (thẻ Hiển thị):
mặc định, lưu / khôi phục, thứ tự, mẫu xem trước."""
import json
import unittest

import test_ctl_js as cj
import test_js_dom as dom
from test_o_sang import XEM

O = '{ type: "rect", points: [[-260, 0], [-10, 250]], width_mm: 50, tu_dong: "ToF", gio: "14:11" }'


@unittest.skipIf(dom.MiniRacer is None, "khong co py_mini_racer")
class TestMauLop(cj.CtlBase):
    def setUp(self):
        super().setUp()
        for f in ("quet_sua.js", "vitri.js", "lotrinh_ve.js"):
            self.c.eval(dom._doc("static", f))
        self.c.eval(XEM + "__unlock(); ctlOnLive({ ctl: CTL_ON, sta: { mode: 'DONE', age_s: 0 } }); setPanel('show', false);"
                    # sổ ghi các hàm vẽ: [tên, màu nền, α] của mỗi lần gọi
                    "var __so = []; (function () { var f0 = ctx.fillRect; ctx.fillRect = function (x, y, w, h) {"
                    " __so.push([String(ctx.fillStyle), ctx.globalAlpha, Math.round(w / scale), Math.round(h / scale)]); f0(x, y, w, h); }; })();"
                    "function __ve(ds) { shapes = ds || []; __so = []; draw(); return __so; }")

    def dat(self, i, v):
        bat = isinstance(v, bool)
        self.c.eval('var e = $("%s"); e.%s = %s; e.fire("%s", {});'
                    % (i, "checked" if bat else "value", json.dumps(v), "change" if bat else "input"))

    def vien(self, ds=O):
        """các nền vuông 375 mm: [màu, α]"""
        return [x[:2] for x in self.j("__ve([%s])" % ds) if x[2:] == [375, 375]]

    def hinh(self, bieu="shapes[0]"):
        return self.j("[shapeFill(%s), shapeStroke(%s), shapeAlpha(%s)]" % ((bieu,) * 3))

    # -------------------------------------------------------------- mặc định
    def test_mac_dinh_dung_nhu_truoc(self):
        self.assertEqual(self.j("[LT.chon, LT.vat, LT.vien]"),
                         [{"hien": True, "nen": "", "khung": "", "day": 4, "alpha": .35, "nhan": True},
                          {"hien": True, "mau": "", "alpha": .3}, {"hien": True, "mau": "", "alpha": .15}])
        self.assertEqual(self.j("LT.thu_tu"), ["vt", "moc", "dk", "xc", "chon", "vat", "vien"])
        self.assertEqual(self.vien(), [[self.j("TH.warn"), .15]])
        self.assertEqual(self.hinh(), [self.j("TH.warn")] * 2 + [.3])
        self.assertEqual(self.j('["lt-chon-nen", "lt-chon-khung", "lt-vat-mau", "lt-vien-mau"].map(function (i) { return $(i).value; })'),
                         self.j("[TH.oSang, TH.oSang, TH.warn, TH.warn].map(themeHex)"))
        self.assertEqual(self.j('["lt-chon-alpha", "lt-vat-alpha", "lt-vien-alpha"].map(function (i) { return $(i).value; })'),
                         ["35", "30", "15"])
        self.assertEqual(self.j("ltThu"), "")                         # chưa chỉnh gì thì không có mẫu

    # -------------------------------------------------------------- lưu / khôi phục
    def test_luu_va_khoi_phuc(self):
        for i, v in (("lt-chon-nen", "#112233"), ("lt-chon-khung", "#445566"), ("lt-chon-day", "7"), ("lt-chon-alpha", "50"),
                     ("lt-chon-nhan", False), ("lt-vat-mau", "#00aa00"), ("lt-vat-alpha", "80"), ("lt-vien-mau", "#0000ff"),
                     ("lt-vien-alpha", "40"), ("lt-vien-hien", False)):
            self.dat(i, v)
        self.c.eval("ltDoiThuTu(4, 0);")
        muon = self.j("[LT.chon, LT.vat, LT.vien, LT.thu_tu]")
        self.assertEqual(muon, [{"hien": True, "nen": "#112233", "khung": "#445566", "day": 7, "alpha": .5, "nhan": False},
                                {"hien": True, "mau": "#00aa00", "alpha": .8}, {"hien": False, "mau": "#0000ff", "alpha": .4},
                                ["chon", "vt", "moc", "dk", "xc", "vat", "vien"]])
        self.c.eval("LT.chon = { hien: true, nen: '', khung: '', day: 4, alpha: .35, nhan: true }; LT.vat = { hien: true, mau: '', alpha: .3 };"
                    " LT.vien = { hien: true, mau: '', alpha: .15 }; LT.thu_tu = LT_LOP.slice(); ltNap();")      # tải lại trang
        self.assertEqual(self.j("[LT.chon, LT.vat, LT.vien, LT.thu_tu]"), muon)
        self.assertEqual(self.j('[$("lt-chon-khung").value, $("lt-vien-hien").checked, $("lt-vat-alpha").value]'), ["#445566", False, "80"])
        self.assertEqual(self.j("__cmds()"), [])

    def test_ban_nho_cu_giu_thu_tu_va_them_lop_moi_duoi_cung(self):
        self.c.eval("__LS['agvmap.ui.lop-lo-trinh'] = JSON.stringify({ don_vi: 'mm', dk: { day: 9 }, thu_tu: ['xc', 'dk', 'vt', 'moc'] }); ltNap();")
        self.assertEqual(self.j("[LT.dk.day, LT.thu_tu, LT.chon.day]"), [9, ["xc", "dk", "vt", "moc", "chon", "vat", "vien"], 4])

    # -------------------------------------------------------------- tác dụng lên hình
    def test_o_dang_chon_theo_mau_moi(self):
        self.c.eval("setPanel('ctl', false); __click('ctl-pose'); __click('ctl-pose-chon'); __bam(6, 4);")
        chon = "[%s].concat(__ve([]).filter(function (x) { return x[0] === '#112233' || x[0] === '#445566'; }))"
        self.c.eval("LT.chon.nen = '#112233'; LT.chon.khung = '#445566'; LT.chon.alpha = .6;")
        ra = self.j(chon % "")
        self.assertEqual([x[:2] for x in ra], [["#112233", .6], ["#445566", 1]])       # nền ô, rồi nền nhãn
        self.c.eval("LT.chon.nhan = false;")
        self.assertEqual(len(self.j(chon % "")), 1)
        self.c.eval("LT.chon.hien = false;")
        self.assertEqual(self.j(chon % ""), [])
        self.assertEqual(self.j("oSang.kieu"), "pose")                 # ẩn hình thôi, lựa chọn còn nguyên

    def test_vat_va_vien_doc_lap_hinh_co_mau_rieng_thi_giu(self):
        self.c.eval("LT.vat.mau = '#00aa00'; LT.vat.alpha = .8;")
        self.assertEqual(self.vien(), [[self.j("TH.warn"), .15]])
        self.assertEqual(self.hinh(), ["#00aa00", "#00aa00", .8])
        self.c.eval("LT.vien.mau = '#0000ff'; LT.vien.alpha = .4;")
        self.assertEqual(self.vien(), [["#0000ff", .4]])
        self.c.eval('shapes = [Object.assign(%s, { fill: "#ff00ff", stroke: "#111111", alpha: .5 })]' % O)
        self.assertEqual(self.hinh(), ["#ff00ff", "#111111", .5])
        self.c.eval('shapes = [shapeNorm({ type: "rect", points: [[0, 0], [100, 100]] })]')      # hình vẽ tay không theo lớp này
        self.assertEqual(self.hinh(), [self.j("TH.shapeFill"), self.j("TH.shape"), .3])

    def test_tat_lop(self):
        self.c.eval("LT.vien.hien = false;")
        self.assertEqual(self.vien(), [])
        self.c.eval("LT.vat.hien = false; var __an = 0, __a0 = drawShapeAn; drawShapeAn = function (s) { __an++; __a0(s); }; shapes = [shapeNorm(%s)]; draw();" % O)
        self.assertEqual(self.j("__an"), 1)                             # còn viền mờ vì ô vẫn chặn đường
        self.assertEqual(self.j("shapes[0].an || false"), False)        # không đổi dữ liệu vật cản

    def test_thu_tu_ve(self):
        self.c.eval("function __tt() { var o = []; ['drawVienTuDong', 'drawHinh', 'drawOSang', 'drawXeChay', 'drawTags'].forEach(function (n) {"
                    " var g = globalThis[n]; globalThis[n] = function () { o.push(n); }; o['_' + n] = g; }); shapes = [%s]; draw();"
                    " for (var k in o) if (k[0] === '_') globalThis[k.slice(1)] = o[k]; return o.slice(); }" % O)
        self.assertEqual(self.j("__tt()"), ["drawVienTuDong", "drawHinh", "drawTags", "drawOSang", "drawXeChay"])
        self.c.eval("LT.thu_tu = ['vt', 'moc', 'dk', 'xc', 'chon', 'vien', 'vat'];")
        self.assertEqual(self.j("__tt()"), ["drawHinh", "drawVienTuDong", "drawTags", "drawOSang", "drawXeChay"])
        self.c.eval("LT.thu_tu = ['vat', 'vt', 'moc', 'dk', 'xc', 'chon', 'vien'];")
        self.assertEqual(self.j("__tt()"), ["drawVienTuDong", "drawTags", "drawOSang", "drawXeChay", "drawHinh"])
        self.c.eval("layerFind(mapData, LAYER_HINH).hien = false;")      # tắt lớp "Hình vẽ": không hiện ở đâu cả
        self.assertEqual(self.j("__tt()"), ["drawTags", "drawOSang", "drawXeChay"])

    # -------------------------------------------------------------- mẫu xem trước
    def mau(self):
        return self.j("(function () { ltThuDaVe = null; var h = drawHinh, v = drawVienTuDong, o = oSangVe;"
                      " drawHinh = function (s) { ltThuDaVe = ['vat', s.points[0]]; }; drawVienTuDong = function (d) { if (d) ltThuDaVe = ['vien', d[0].points[0]]; };"
                      " oSangVe = function (k) { if (k) ltThuDaVe = ['chon', k.o]; }; shapes = []; draw();"
                      " drawHinh = h; drawVienTuDong = v; oSangVe = o; return ltThuDaVe; })()")

    def test_mau_o_giua_ban_do_roi_tat_khi_roi_the(self):
        self.assertIsNone(self.mau())
        self.dat("lt-chon-alpha", "50")
        self.assertEqual(self.mau(), ["chon", [5, 4]])                   # giữa khung chạy (-77, 100) mm
        self.dat("lt-vat-mau", "#00aa00")
        self.assertEqual(self.mau(), ["vat", [-260, 0]])
        self.dat("lt-vien-alpha", "60")
        self.assertEqual(self.mau(), ["vien", [-260, 0]])
        self.dat("lt-vien-hien", False)                                  # bỏ tích: mẫu cũng ẩn
        self.assertIsNone(self.mau())
        self.dat("lt-vien-hien", True)
        for the in ("ctl", ""):
            self.dat("lt-vat-alpha", "60")
            self.assertIsNotNone(self.mau())
            self.c.eval("setPanel('%s', false);" % the)
            self.assertIsNone(self.mau(), the)
            self.c.eval("setPanel('show', false);")                      # quay lại không tự hiện
            self.assertIsNone(self.mau(), the)
        self.dat("lt-dk-day", "5")                                       # chỉnh lớp khác: không có mẫu
        self.assertIsNone(self.mau())
        self.assertEqual(self.j("[shapes.length, __cmds()]"), [0, []])   # mẫu không vào danh sách vật cản

    def test_mau_o_o_chon_gan_nhat_va_khong_doi_luat_tat(self):
        self.c.eval("setPanel('ctl', false); __click('ctl-pose'); __click('ctl-pose-chon'); __bam(2, 1); draw(); setPanel('show', false);")
        self.assertIsNone(self.j("oSang"))                               # rời thẻ Điều khiển vẫn tắt ô sáng như cũ
        self.assertIsNone(self.mau())
        self.dat("lt-chon-day", "6")
        self.assertEqual(self.mau(), ["chon", [2, 1]])
        self.c.eval("setPanel('ctl', false);")
        self.assertIsNone(self.j("__sang()"))

    def test_mo_banh_rang_la_thay_mau(self):
        self.c.eval('$("lt-gear-vat").closest = function () { return $("lt-lop-vat"); };')
        for muon in ("vat", ""):                                         # mở: thấy mẫu; đóng: thôi
            self.c.eval('__click("lt-gear-vat");')
            self.assertEqual(self.j("ltThu"), muon)


if __name__ == "__main__":
    unittest.main()
