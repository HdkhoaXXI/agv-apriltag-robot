# -*- coding: utf-8 -*-
"""Hình xe "đa giác" (2.0.0): vẽ tự do trên bản đồ bằng ĐÚNG công cụ Đa giác của thẻ Vật cản.

Hệ toạ độ lưu: gốc = tâm xe, +x = hướng mũi. Chỉ đổi hiển thị: không thành vật cản, không gửi gì.
"""
import json
import unittest

import test_js_dom as dom

SETUP = """
function __el(i) { return document.getElementById(i); }
function __click(i) { __el(i).fire("click", {}); }
function __dat(i, v) { var e = __el(i); e.value = v; e.fire(i === "xe-alpha" ? "input" : "change", {}); }
function __ev(x_mm, y_mm, btn) {
  var p = mmToCanvas(x_mm, y_mm);
  return { button: btn || 0, offsetX: p[0], offsetY: p[1], preventDefault: function () {} };
}
function __xuong(x, y, btn) { canvas.fire("mousedown", __ev(x, y, btn)); }
function __di(x, y) { canvas.fire("mousemove", __ev(x, y)); }
function __len(x, y) { canvas.fire("mouseup", __ev(x, y)); }
function __doi(x, y) { canvas.fire("dblclick", __ev(x, y)); }
function __enter() { document.fire("keydown", { key: "Enter" }); }
function __neo(x, y, th) { live.pose = { x_mm: x, y_mm: y, th_mrad: th, age_s: 0 }; }
function __ve(ds) { __click("xe-ve"); ds.forEach(function (p) { __xuong(p[0], p[1]); }); __enter(); }
"""


@unittest.skipIf(dom.MiniRacer is None, "khong co py_mini_racer (pip install mini-racer) – JS CHUA KIEM")
class Base(unittest.TestCase):
    def setUp(self):
        self.c = dom.TestTrangTrongV8.ctx(dom.TestTrangTrongV8())
        for f in ("ctl.js", "lotrinh_ve.js"):
            self.c.eval(dom._doc("static", f))
        self.c.eval('__boot(); document.fire("DOMContentLoaded", {});')
        self.c.eval(SETUP)
        self.c.eval('__neo(0, 0, 0); __dat("xe-hinh", "da_giac"); __fetched.length = 0;')

    def j(self, expr):
        return json.loads(self.c.eval("JSON.stringify(%s)" % expr))


class TestGiaoDien(Base):
    def test_khong_con_o_nhap_toa_do(self):
        self.assertNotIn('id="xe-diem"', dom.HTML)
        for i in ("xe-ve", "xe-md", "xe-dg-msg"):
            self.assertIn('id="%s"' % i, dom.HTML)

    def test_nut_doi_chu_va_dong_mo_che_do(self):
        self.assertEqual(self.j('__el("xe-ve").textContent'), "Vẽ trên bản đồ")
        self.c.eval('__click("xe-ve")')
        self.assertEqual((self.j("currentTool"), self.j('__el("xe-ve").textContent'),
                          self.j('__el("xe-ve").attrs["aria-pressed"]')), ("poly", "Xong", "true"))
        self.c.eval('__click("xe-ve")')
        self.assertEqual((self.j("currentTool"), self.j("xeVe")), ("", None))

    def test_so_dinh_hien_tren_the(self):
        self.assertIn("4 đỉnh", self.j('__el("xe-dg-msg").textContent'))

    def test_doi_sang_hinh_khac_thi_tat_che_do(self):
        self.c.eval('__click("xe-ve"); __dat("xe-hinh", "tron")')
        self.assertEqual((self.j("xeVe"), self.j("currentTool")), (None, ""))


class TestVeTuDo(Base):
    def test_dung_cong_cu_da_giac_va_khong_thanh_vat_can(self):
        n = self.j("shapes.length")
        self.c.eval('__ve([[200, 100], [200, -100], [-100, -100], [-100, 100]])')
        self.assertEqual(self.j("XE.diem"), [[200, 100], [200, -100], [-100, -100], [-100, 100]])
        self.assertEqual(self.j("shapes.length"), n)                       # KHÔNG thành vật cản
        self.assertEqual([u for u in self.j("__fetched") if "/api/map" in u], [])
        self.assertEqual((self.j("currentTool"), self.j("drawing")), ("", None))
        self.assertIsNotNone(self.j("xeVe"))                               # vẫn ở chế độ sửa đỉnh

    def test_bam_lai_dinh_dau_thi_khep(self):
        self.c.eval('__click("xe-ve"); [[200, 100], [200, -100], [-100, 0]].forEach(function (p)'
                    ' { __xuong(p[0], p[1]); }); __xuong(200, 100);')      # bám điểm đầu -> tự khép
        self.assertEqual(self.j("XE.diem"), [[200, 100], [200, -100], [-100, 0]])
        self.assertIsNone(self.j("drawing"))

    def test_he_toa_do_goc_tam_xe_truc_x_huong_mui(self):
        self.c.eval('__neo(1000, 500, 1571);')                             # xe ở (1000, 500), mũi quay +y
        self.c.eval('__ve([[1000, 700], [900, 500], [1000, 400]])')        # trước mũi 200, bên trái 100, sau 100
        got = self.j("XE.diem")
        for g, w in zip(got, [[200, 0], [0, 100], [-100, 0]]):
            self.assertAlmostEqual(g[0], w[0], delta=1, msg=got)
            self.assertAlmostEqual(g[1], w[1], delta=1, msg=got)

    def test_neo_dong_bang_khi_xe_chay_tiep(self):
        self.c.eval('__click("xe-ve"); __xuong(200, 100); __neo(800, 800, 1571);'
                    ' __xuong(200, -100); __xuong(-100, 0); __enter();')
        self.assertEqual(self.j("XE.diem"), [[200, 100], [200, -100], [-100, 0]])

    def test_duoi_ba_dinh_hoac_qua_xa_thi_bao_va_giu_hinh_cu(self):
        cu = self.j("XE.diem")
        self.c.eval('__ve([[200, 100], [200, -100]])')
        self.assertIn("3 đỉnh", self.j('__el("xe-dg-msg").textContent'))
        self.assertEqual(self.j("XE.diem"), cu)
        self.c.eval('__click("xe-ve"); __ve([[200, 100], [200, -100], [-1200, 0]])')
        self.assertIn("±1000", self.j('__el("xe-dg-msg").textContent'))
        self.assertEqual((self.j("XE.diem"), self.j("shapes.length")), (cu, 0))

    def test_ve_xong_thi_nho_bang_localStorage(self):
        self.c.eval('__ve([[200, 100], [200, -100], [-100, 0]]);'
                    ' XE.diem = []; XE.hinh = "tron"; xeGan();')           # tải lại trang
        self.assertEqual((self.j("XE.hinh"), self.j("XE.diem")),
                         ("da_giac", [[200, 100], [200, -100], [-100, 0]]))


class TestSuaDinh(Base):
    def setUp(self):
        super().setUp()
        self.c.eval('__ve([[200, 100], [200, -100], [-100, -100], [-100, 100]])')

    def test_keo_dinh(self):
        self.c.eval('__xuong(200, 100); __di(300, 150); __len(300, 150);')
        self.assertEqual(self.j("XE.diem")[0], [300, 150])
        self.c.eval('XE.diem = []; xeGan();')                              # đã lưu
        self.assertEqual(self.j("XE.diem")[0], [300, 150])

    def test_chuot_phai_xoa_dinh_toi_thieu_ba(self):
        self.c.eval('__xuong(200, 100, 2)')
        self.assertEqual(self.j("XE.diem"), [[200, -100], [-100, -100], [-100, 100]])
        self.c.eval('__xuong(200, -100, 2)')                               # còn 3: từ chối
        self.assertEqual(len(self.j("XE.diem")), 3)
        self.assertIn("3 đỉnh", self.j('__el("xe-dg-msg").textContent'))

    def test_nhap_doi_canh_them_dinh(self):
        self.c.eval('__doi(200, 0)')                                       # giữa cạnh đầu
        self.assertEqual(self.j("XE.diem"), [[200, 100], [200, 0], [200, -100], [-100, -100], [-100, 100]])

    def test_khong_cham_vao_hinh_vat_can(self):
        self.c.eval('shapes = [{ type: "rect", points: [[-500, -500], [500, 500]], width_mm: 50 }];'
                    ' selectedIdx = -1; __xuong(0, 0); __di(100, 100); __len(100, 100);')
        self.assertEqual(self.j("selectedIdx"), -1)
        self.assertEqual(self.j("shapes[0].points"), [[-500, -500], [500, 500]])

    def test_esc_va_roi_the_thi_thoi(self):
        self.c.eval('document.fire("keydown", { key: "Escape" })')
        self.assertIsNone(self.j("xeVe"))
        self.c.eval('setPanel("show"); __click("xe-ve")')
        self.assertIsNotNone(self.j("xeVe"))
        self.c.eval('setPanel("map")')
        self.assertIsNone(self.j("xeVe"))


class TestDuLieuCu(Base):
    def test_da_giac_bon_diem_da_luu_van_hien_va_sua_duoc(self):
        cu = {"hinh": "da_giac", "mau": "", "alpha": 1, "truoc": 143, "sau": 80, "rong": 200, "bo": 20,
              "diem": [[143, 100], [143, -100], [-80, -100], [-80, 100]]}
        self.c.eval('__LS["agvmap.ui.hinh-xe"] = %s; XE.hinh = "tron"; XE.diem = []; xeGan();'
                    % json.dumps(json.dumps(cu)))
        self.assertEqual((self.j("XE.hinh"), self.j("XE.diem")), ("da_giac", cu["diem"]))
        self.assertIn("4 đỉnh", self.j('__el("xe-dg-msg").textContent'))
        # sửa được ngay: bật chế độ rồi kéo đỉnh có sẵn (xeGan() ở trên đã gắn lại nút -> gọi thẳng hàm)
        self.c.eval('__neo(0, 0, 0); xeVeBat(true); setTool("");'
                    ' __xuong(143, 100); __di(200, 120); __len(200, 120);')
        self.assertEqual(self.j("XE.diem")[0], [200, 120])

    def test_ve_mac_dinh(self):
        self.c.eval('__ve([[200, 100], [200, -100], [-100, 0]]); __click("xe-md");')
        self.assertEqual(self.j("XE.diem"), self.j("XE_DIEM_MD"))
        self.assertEqual(self.j("XE.diem"), [[143, 100], [143, -100], [-80, -100], [-80, 100]])
        self.c.eval('XE.diem = []; xeGan();')
        self.assertEqual(self.j("XE.diem"), self.j("XE_DIEM_MD"))


class TestChiHienThi(Base):
    def test_khong_gui_gi_va_khong_doi_lap_duong(self):
        self.c.eval('__ve([[200, 100], [200, -100], [-100, 0]]); __xuong(200, 100); __di(250, 150);'
                    ' __len(250, 150); __click("xe-md");')
        self.assertEqual([u for u in self.j("__fetched") if "/api/" in u], [])

    def test_hinh_xe_ve_bang_duong_bao_moi(self):
        self.c.eval('scale = view.scale = 0.5; showCone = false;'
                    ' var __g = []; ["arc","moveTo","lineTo"].forEach(function (n) {'
                    ' ctx[n] = function () { __g.push([n].concat([].slice.call(arguments))); }; });'
                    ' __ve([[200, 0], [-100, 100], [-100, -100]]); __g = []; drawLiveVehicle();')
        self.assertEqual(self.j("__g.map(function (g) { return g[0]; })"), ["moveTo", "lineTo", "lineTo"])
        self.assertEqual(self.j("__g[0].slice(1)"), [100, 0])              # 200 mm * 0.5, +y lên trên
        self.assertEqual(self.j("__g[1].slice(1)"), [-50, -50])


if __name__ == "__main__":
    unittest.main()
