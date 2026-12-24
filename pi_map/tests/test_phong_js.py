# -*- coding: utf-8 -*-
"""phong.js trong V8 (DOM giả): tự mở bản đồ. `fetch` giả, không máy chủ."""
import json
import unittest

import test_js_dom as dom

SETUP = """
var __req = [], __tra = {};
fetch = function (u, o) {
  __req.push([u, o && o.body ? JSON.parse(o.body) : null]);
  var j = __tra[u] !== undefined ? __tra[u]
        : u.indexOf('/api/obstacles/') === 0 ? { co_file: false, ver: 0, hinh: [] }
        : u.indexOf('/api/map/') === 0 ? (u.indexOf('/dung') > 0 ? { ok: true } : JSON.parse(JSON.stringify(__MAP)))
        : u === '/api/maps' ? [{ file: 'a.json', name: 'A' }, { file: 'b.json', name: 'B' }]
        : { ok: true };
  return Promise.resolve({ status: 200, json: function () { return Promise.resolve(j); } });
};
function __el(id) { return document.getElementById(id); }
function __nut() { return __el("hoi-nut").children.map(function (b) { return b.textContent; }); }
function __bam(k) { __el("hoi-nut").children[k].fire("click", {}); }
function __url() { return __req.map(function (r) { return r[0]; }); }
"""


# thay cho ctl.js ở các test không nạp nó
CTL_GIA = ("var ctlPlan = null, ctlInfo = null, ctlList = [], ctlLoop = false;"
           " function ctlRunning() { return false; } function ctlDraw() { draw(); }")


@unittest.skipIf(dom.MiniRacer is None, "khong co py_mini_racer (pip install mini-racer) – JS CHUA KIEM")
class Base(unittest.TestCase):
    ctl = CTL_GIA

    def setUp(self):
        self.c = dom.TestTrangTrongV8.ctx(dom.TestTrangTrongV8())
        self.c.eval(SETUP)
        self.c.eval(self.ctl if self.ctl else dom._doc("static", "ctl.js"))
        for f in ("lotrinh_ve.js", "tags.js"):
            self.c.eval(dom._doc("static", f))
        self.c.eval(dom._doc("static", "phong.js").replace("\nphKhoiDong();\n", "\n"))
        self.c.eval("__boot(); __req.length = 0;")

    def j(self, expr):
        return json.loads(self.c.eval("JSON.stringify(%s)" % expr))

    def tra(self, url, than):
        self.c.eval("__tra[%s] = %s;" % (json.dumps(url), json.dumps(than)))


def _tu_mo(ly_do, **kw):
    return dict({"ok": True, "ly_do": ly_do, "ma": "abcd1234", "ten_room": "lab", "trung": []}, **kw)


class TestTuMo(Base):
    def chay(self, than):
        self.tra("/api/phong/tu-mo", than)
        self.c.eval("phTuMo(); 0")

    def test_mot_ban_trung_tu_mo_va_bao(self):
        self.chay(_tu_mo("DOI", file="b.json", name="B"))
        self.assertIn("/api/map/b.json", self.j("__url()"))
        self.assertEqual(self.j('__el("phong-bao").textContent'), "Đã tự mở map B theo firmware")
        self.assertIn(["/api/phong/tu-mo", {"nhap": False}], self.j("__req"))

    def test_nhieu_ban_trung_hoi_roi_huy_hoac_chon(self):
        trung = [{"file": "a.json", "name": "A", "so_tag": 6, "modified": "2026-12-14T10:26:37"},
                 {"file": "b.json", "name": "B", "so_tag": 0, "modified": ""}]
        self.chay(_tu_mo("NHIEU", trung=trung))
        self.assertEqual(self.j("__nut()"), ["A · 6 tag · 2026-12-14 10:26", "B · 0 tag · —", "Huỷ"])
        self.c.eval("__bam(2);")
        self.assertEqual(self.j('[__el("hoi-hop").hidden, __url()]'), [True, ["/api/maps", "/api/phong/tu-mo"]])
        self.c.eval("__req.length = 0;")
        self.chay(_tu_mo("NHIEU", trung=trung))
        self.c.eval("__bam(1);")
        self.assertIn("/api/map/b.json/dung", self.j("__url()"))

    def test_khong_ban_nao(self):
        self.chay(_tu_mo("KHONG_CO"))
        self.assertIn("Chưa có map nào trùng mã abcd1234", self.j('__el("phong-bao").textContent'))


class TestNhap(Base):
    KHUNG = [[-1510, -1000], [855, -1000], [855, 1200], [-1510, 1200]]

    def cat(self, key, than):
        self.c.eval("localStorage.setItem(%s, %s);" % (json.dumps(key), json.dumps(json.dumps(than))))

    def con(self, key):
        return self.j("localStorage.getItem(%s) !== null" % json.dumps(key))

    def test_mo_lai_trang_hoi_khoi_phuc_hoac_bo(self):
        self.cat("agvmap.nhap.a.json", {"tuong": self.KHUNG, "khung": self.KHUNG, "luc": 1000})
        self.cat("agvmap.nhap_vc.b.json", {"hinh": [], "luc": 2000})
        self.c.eval("var __xong = false; phHoiNhap().then(function () { __xong = true; });")
        self.assertIn("bản nháp B (vật cản)", self.j('__el("hoi-chu").textContent'))
        self.assertEqual(self.j("__nut()"), ["Khôi phục", "Bỏ"])
        self.c.eval("__bam(1);")
        self.assertFalse(self.con("agvmap.nhap_vc.b.json"))
        self.assertIn("bản nháp A (tường / vùng chạy)", self.j('__el("hoi-chu").textContent'))
        self.c.eval("mapData = null; __bam(0);")
        self.assertIn("/api/map/a.json", self.j("__url()"))
        self.assertTrue(self.j("__xong"))
        self.assertTrue(self.con("agvmap.nhap.a.json"))              # khôi phục: nháp còn tới khi lưu
        self.assertEqual([u for u, t in self.j("__req") if t is not None], [])     # không ghi gì lên Pi

    def test_con_nhap_thi_bao_may_chu_khong_tu_doi(self):
        self.cat("agvmap.nhap.a.json", {"tuong": self.KHUNG, "khung": self.KHUNG, "luc": 1000})
        self.tra("/api/phong/tu-mo", _tu_mo("NHAP"))
        self.c.eval("phTuMo(); 0")
        self.assertEqual([t for u, t in self.j("__req") if u == "/api/phong/tu-mo"], [{"nhap": True}])

    def test_vat_can_chua_luu_duoc_thi_cat_va_canh_bao_khi_dong(self):
        self.tra("/api/obstacles/default.json", {"ok": False})
        self.c.eval("shapes = [shapeNorm({type: 'line', points: [[0, 0], [100, 0]], width_mm: 50})]; obSave(); 0")
        self.assertTrue(self.con("agvmap.nhap_vc.default.json"))
        self.assertTrue(self.j("obChuaLuu()"))
        self.tra("/api/obstacles/default.json", {"ok": True, "ver": 1})
        self.c.eval("obSave(); 0")
        self.assertFalse(self.con("agvmap.nhap_vc.default.json"))
        self.assertFalse(self.j("obChuaLuu()"))


class TestXacNhan(Base):
    XN = {"phien": "p1", "ten_room": "lab", "ma": "abcd1234", "n_tag": 6, "n_tag_yaml": None, "ten_map": "A"}

    ctl = None                           # ctl.js THẬT

    def setUp(self):
        super().setUp()
        self.tra("/api/ctl/goto", {"ok": False, "ma_loi": "CHUA_XN", "xn": self.XN})
        self.tra("/api/ctl/xac_nhan", {"ok": True})
        self.c.eval("__req.length = 0; var __kq = null;"
                    " ctlPost('goto', {i: 1, j: 1}).then(function (j) { __kq = j; }); 0")

    def lenh(self):
        return [u for u in self.j("__url()") if u.startswith("/api/ctl/")]

    def test_hoi_dung_noi_dung_va_xac_nhan_thi_gui_lai(self):
        self.assertEqual(self.dong(), [["Map: A · 6 tag", "dam"], ["Xe: phòng lab", ""],
                                       ["Xe đang ở đúng phòng này?", ""]])
        self.assertEqual(self.j("__nut()"), ["Đúng, chạy", "Huỷ"])
        self.tra("/api/ctl/goto", {"ok": True})
        self.c.eval("__bam(0);")
        self.assertEqual(self.lenh(), ["/api/ctl/goto", "/api/ctl/xac_nhan", "/api/ctl/goto"])
        self.assertTrue(self.j("__kq.ok"))

    def dong(self):
        return self.j('__el("hoi-chu").children.map(function (d) { return [d.textContent, d.className]; })')

    def test_chua_co_room_va_yaml_khac_map(self):
        self.tra("/api/ctl/goto", {"ok": False, "ma_loi": "CHUA_XN",
                                   "xn": dict(self.XN, ma=None, ten_room=None, n_tag_yaml=5)})
        self.c.eval("ctlPost('goto', {i: 1, j: 1}); 0")
        self.assertEqual(self.dong(), [["Map: A · 6 tag", "dam"], ["Xe: chưa báo phòng", ""],
                                       ["Xe đang ở đúng phòng này?", ""],
                                       ["apriltag.yaml: 5 tag, khác map", "canh"]])

    def test_popup_treo_thi_ghi_dung_ly_do_khoa(self):
        self.c.eval("__bam(1);")
        self.tra("/api/ctl/route", {"ok": False, "ma_loi": "CHUA_XN", "xn": self.XN})
        self.c.eval("ctlOnLive({ ctl: { bat: true, duoc_phep: true, khoa: false,"
                    " o: { o_lap: [], i: [1, 9], j: [1, 6] } } }); ctlSendRoute([{i: 1, j: 1}], 1); 0")
        note = lambda: self.j('__el("ctl-loop-note").textContent')
        self.assertEqual(note(), "Khoá: chờ xác nhận phòng")
        self.assertEqual(self.j('[ctlTiepWhy(), ctlAdd(2, 2)]'),
                         ["Khoá: chờ xác nhận phòng", "chờ xác nhận phòng: danh sách bị khoá"])
        self.c.eval("__bam(1); ctlRender();")
        self.assertNotIn("chờ xác nhận", note())
        self.assertNotIn("đang chạy", note())

    def test_dang_xem_map_khac_thi_canh_bao_va_khoa_lenh_chay(self):
        self.c.eval("__bam(1); __req.length = 0; mapFile = 'b.json'; mapData = { name: 'B' };"
                    " ctlList = [{i: 1, j: 1}, {i: 2, j: 1}];"
                    " ctlOnLive({ sta: { mode: 'PAUSE', age_s: 0 }, ctl: { bat: true, duoc_phep: true, khoa: false,"
                    " map_dung: { file: 'a.json', name: 'A' }, ds: { diem: ctlList, ver: 9 },"
                    " o: { o_lap: [[1, 1], [2, 1]], i: [1, 2], j: [1, 1] } } });")
        self.assertEqual(self.j('[__el("map-khac").hidden, __el("map-khac-chu").textContent]'),
                         [False, "Đang xem B, xe đang dùng A"])
        self.assertTrue(self.j('__el("ctl-run").disabled'))
        self.assertEqual(self.j("ctlTiepWhy()"), "Khoá: đang xem map khác")
        self.c.eval("ctlRunRoute(); ctlGoNow(0); ctlTiep(); 0")
        self.assertEqual(self.lenh(), [])
        self.assertEqual(self.j("ctlAskYes"), None)
        # PAUSE / STOP cố định vẫn đi
        self.c.eval('__el("noi-pause").fire("click", {}); __el("noi-stop").fire("click", {}); 0')
        self.assertEqual(self.lenh(), ["/api/ctl/pause", "/api/ctl/stop"])
        self.c.eval('__el("map-khac-ve").fire("click", {}); 0')
        self.assertIn("/api/map/a.json", self.j("__url()"))

    def test_stop_noi_luon_gui_stop_ke_ca_khi_web_khoa(self):
        self.c.eval("__bam(1); __req.length = 0;"
                    " ctlOnLive({ ctl: { bat: true, duoc_phep: true, khoa: true, o: { o_lap: [] } } });"
                    ' __el("noi-stop").fire("click", {}); 0')
        self.assertEqual(self.lenh(), ["/api/ctl/stop"])

    def test_huy_thi_khong_gui(self):
        self.c.eval("__bam(1);")
        self.assertEqual(self.lenh(), ["/api/ctl/goto"])
        self.assertEqual(self.j("__kq.ma_loi"), "HUY")

    def test_huy_thi_trang_bao_dung_cau(self):
        """Bấm thật "Huỷ" sau "Chạy từ mốc đầu": dòng báo + thẻ Sự kiện ĐÚNG câu, không kèm tên lệnh / mã lỗi."""
        self.c.eval("__bam(1);")
        self.tra("/api/ctl/route", {"ok": False, "ma_loi": "CHUA_XN", "xn": self.XN})
        self.c.eval("ctlOnLive({ ctl: { bat: true, duoc_phep: true, khoa: false,"
                    " o: { o_lap: [], i: [1, 9], j: [1, 6] } } }); ctlSendRoute([{i: 1, j: 1}], 1); 0")
        self.c.eval("__bam(1); 0")
        self.assertEqual(self.j('[__el("ctl-msg").textContent, ctlReplies[0].text]'),
                         ["Đã huỷ: chưa xác nhận phòng"] * 2)

    def test_pause_di_thang_va_dong_cau_hoi(self):
        self.c.eval("ctlPost('pause'); 0")
        self.assertEqual(self.lenh(), ["/api/ctl/goto", "/api/ctl/pause"])
        self.assertTrue(self.j('__el("hoi-hop").hidden'))
        self.assertEqual(self.j("__kq.ma_loi"), "HUY")


if __name__ == "__main__":
    unittest.main()
