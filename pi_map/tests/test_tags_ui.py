# -*- coding: utf-8 -*-
"""Thẻ "Tag" 1.8.2 trong V8 (DOM giả): đặt tag trên bản đồ, khoá / mở, bản nháp, xác nhận hai lần."""
import json
import unittest

import test_js_dom as dom

ROOM = {"x": [-1522, 1355], "y": [-1577, 1805]}


def _tag(i, tuong, doc, z=465, ghi_chu=""):
    x_wall = tuong[1] == "x"
    mm = ROOM["x" if x_wall else "y"][1 if tuong[0] == "+" else 0]
    return {"id": i, "tuong": tuong, "doc_mm": doc, "x_mm": mm if x_wall else doc, "y_mm": doc if x_wall else mm,
            "z_mm": z, "size_mm": 168.5, "zt": [1, 0, 0], "yaw_deg": 0,
            "ghi_chu": ghi_chu or f"tường {tuong}; sửa trên web 2026-12-09 0{i}:00"}


BANG = {"ok": True, "ver": "v1", "hoan_tac": "thêm ID9", "room": ROOM,
        "tags": [_tag(0, "+y", 0), _tag(1, "-x", 970), _tag(5, "+x", 513)]}

SETUP = """
var __req = [], __reply = null;
fetch = function (u, o) {
  __req.push([u, (o && o.method) || "GET", o && o.body ? JSON.parse(o.body) : null]);
  var j = u === "/api/tags" ? __BANG : u.indexOf("/api/tags/") === 0 ? __reply : { ok: true };
  if (j === null) return new Promise(function () {});          // treo: giữ lớp phủ
  return Promise.resolve({ status: 200, json: function () { return Promise.resolve(j); } });
};
var ctlPlan = null, ctlInfo = null, ctlList = [], ctlLoop = false;
function ctlRunning() { return false; } function ctlDraw() { draw(); }
function __el(id) { return document.getElementById(id); }
function __click(id) { __el(id).fire("click", {}); }
function __set(id, v, ev) { __el(id).value = String(v); __el(id).fire(ev || "change", { inputType: "insertText" }); }
function __id(v) { __set("tag-id", v, "input"); }
function __posts() { return __req.filter(function (r) { return r[1] === "POST"; }); }
function __rows() { return __el("tag-list").children.map(function (li) {
  var b = li.children[0]; return [b.textContent, b.className.trim(), !!b.disabled]; }); }
function __them(id, doc) { __click("tag-new"); __id(id); __set("tag-tuong", "+x"); __set("tag-doc", doc);
  __set("tag-z", 465); __click("tag-save"); }
"""


@unittest.skipIf(dom.MiniRacer is None, "khong co py_mini_racer (pip install mini-racer) – JS CHUA KIEM")
class Base(unittest.TestCase):
    def setUp(self):
        self.c = dom.TestTrangTrongV8.ctx(dom.TestTrangTrongV8())
        self.c.eval("var __BANG = %s;" % json.dumps(BANG))
        self.c.eval(SETUP)
        for f in ("lotrinh_ve.js", "tags.js"):
            self.c.eval(dom._doc("static", f))
        self.c.eval("__boot(); tagNhan(__BANG); tagOnLive({ sta: { mode: 'IDLE' } }); __req.length = 0;")

    def j(self, expr):
        return json.loads(self.c.eval("JSON.stringify(%s)" % expr))

    def chu(self, i):
        return self.j('__el("%s").textContent' % i)


class TestDatTrenBanDo(Base):
    def bam(self, x, y):
        """Rê rồi bấm chuột trái lên canvas THẬT tại điểm (x, y) mm -> (tường, dọc tường)."""
        self.c.eval('tagPickSet(true); var p = mmToCanvas(%f, %f);'
                    ' canvas.fire("mousemove", { offsetX: p[0], offsetY: p[1] });'
                    ' canvas.fire("mousedown", { button: 0, offsetX: p[0], offsetY: p[1] });' % (x, y))
        self.assertFalse(self.j("tagPickOn()"))
        return [self.j('__el("tag-tuong").value'), int(self.j('__el("tag-doc").value'))]

    def test_bon_tuong_nhieu_muc_zoom_va_pan(self):
        self.c.eval('__click("tag-edit")')
        diem = [((-1450, 970), ["-x", 970]), ((1300, -575), ["+x", -575]),
                ((-192, 1750), ["+y", -192]), ((916, -1500), ["-y", 916]),
                ((-1700, 970), ["-x", 970])]                       # ngoài phòng vẫn bám
        for zoom in ("fitView()", "setView(viewZoomAt(view, 100, 80, 6), true)",
                     "setView(viewZoomAt(view, 900, 600, 0.4), true)",
                     "setView(viewPanBy(view, -300, 170), true)"):
            self.c.eval(zoom)
            for (x, y), want in diem:
                got = self.bam(x, y)
                self.assertEqual(got[0], want[0], (zoom, x, y))
                self.assertAlmostEqual(got[1], want[1], delta=1, msg=(zoom, x, y))

    def test_goc_phong_va_kep_trong_tuong(self):
        for (x, y), tuong, doc in (((-1522, 1805), "-x", 1720), ((1355, -1577), "+x", -1492),
                                   ((1400, 1700), "+x", 1700), ((1250, 1900), "+y", 1250),
                                   ((-1600, -1700), "-x", -1492)):
            g = self.j("tagBam(__BANG.room, %d, %d, 168.5)" % (x, y))
            self.assertEqual((g["tuong"], g["doc_mm"]), (tuong, doc), (x, y))

    def test_thanh_dang_dat_cung_hinh_tag_va_co_nhan(self):
        self.c.eval('__click("tag-edit"); tagPickSet(true); var __r = [], __t = [];'
                    ' tagDuongVien = function (h) { __r.push(h); };'
                    ' ctx.fillText = function (s) { __t.push(String(s)); };'
                    ' var p = mmToCanvas(-1450, 970); canvas.fire("mousemove", { offsetX: p[0], offsetY: p[1] });')
        cx, cy = self.j("mmToCanvas(-1522, 970)")
        o = 250 * self.j("scale")
        h = self.j("__r[__r.length - 1]")
        for got, want in zip([h["x"], h["y"], h["dai"], h["day"], h["n"][0]], [cx, cy, o, o / 4, 1]):
            self.assertAlmostEqual(got, want, places=3)
        self.assertIn("tường -x, dọc tường 970 mm", self.j("__t"))

    def test_chu_tren_nut_va_esc(self):
        self.c.eval('__click("tag-edit"); setPanel("tag"); __click("tag-pick")')
        self.assertEqual(self.chu("tag-pick"), "Đang chọn… (Esc để huỷ)")
        self.c.eval('document.fire("keydown", { key: "Escape" })')
        self.assertEqual((self.chu("tag-pick"), self.j("tagPickOn()"), self.j("uiPanel")),
                         ("Chọn trên bản đồ", False, "tag"))      # Esc đầu chỉ huỷ chọn, không đóng khung


class TestKhoaVaBanNhap(Base):
    def trang_thai(self):
        return self.j('["tag-edit","tag-update","tag-new","tag-del"].map(function (i) { return !!__el(i).disabled; })'
                      '.concat([__el("tag-form").hidden])')

    def test_mac_dinh_khoa_roi_mo(self):
        self.assertEqual(self.trang_thai(), [False, False, True, True, True])
        self.assertTrue(all(r[2] for r in self.j("__rows()")))
        self.assertTrue(self.j('__el("tag-list").classList.contains("khoa")'))
        self.c.eval('__click("tag-edit")')
        self.assertEqual(self.trang_thai(), [False, False, False, True, False])
        self.assertFalse(any(r[2] for r in self.j("__rows()")))
        self.assertTrue(self.j('__el("tag-edit").classList.contains("active")'))
        self.c.eval('__el("tag-list").children[1].children[0].fire("click", {})')
        self.assertEqual((self.chu("tag-form-ten"), self.trang_thai()[3]), ("Sửa tag ID 1", False))

    def test_id_mac_dinh_va_trung(self):
        self.c.eval('__click("tag-edit")')
        self.assertEqual(self.j('__el("tag-id").value'), "2")     # trống nhỏ nhất (0, 1 đã có)
        self.c.eval("__id(5)")
        self.assertEqual((self.chu("tag-id-loi"), self.j('__el("tag-save").disabled')), ("ID 5 đã có", True))
        self.c.eval("__id(20)")
        self.assertEqual((self.chu("tag-id-loi"), self.j('__el("tag-save").disabled')), ("", False))
        # mũi tên của ô số (không có inputType) nhảy qua ID đã có
        self.c.eval('__id(4); __el("tag-id").value = "5"; __el("tag-id").fire("input", {})')
        self.assertEqual(self.j('__el("tag-id").value'), "6")

    def test_o_so_tu_kep(self):
        self.c.eval('__click("tag-edit"); __set("tag-z", -3); __set("tag-size", 0); __set("tag-size", "168.5");')
        self.assertEqual(self.j('__el("tag-z").value'), "0")
        self.c.eval('__set("tag-size", 0)')
        self.assertEqual(self.j('__el("tag-size").value'), "1")
        self.c.eval('__set("tag-size", 168.5); __set("tag-tuong", "+x"); __set("tag-doc", 5000)')
        self.assertEqual(self.j('__el("tag-doc").value'), "1720")
        self.c.eval('__set("tag-doc", -5000)')
        self.assertEqual(self.j('__el("tag-doc").value'), "-1492")

    def test_ban_nhap_khong_gui_gi_va_danh_dau(self):
        self.c.eval('__click("tag-edit"); __them(20, 0);'
                    ' __el("tag-list").children[1].children[0].fire("click", {}); __set("tag-z", 470); __click("tag-save");'
                    ' __el("tag-list").children[2].children[0].fire("click", {}); __click("tag-del");')
        self.assertEqual([r[1] for r in self.j("__rows()")], ["", "sua", "xoa", "them"])
        self.assertIn("thêm mới", self.j("__rows()")[3][0])
        self.assertEqual(self.j("__posts()"), [])
        self.assertEqual(self.j("tagOps().map(function (o) { return o.thao_tac; })"), ["sua", "xoa", "them"])
        # sửa về đúng như cũ, bỏ tag mới -> hết dấu của hai dòng đó
        self.c.eval('__el("tag-list").children[1].children[0].fire("click", {}); __set("tag-z", 465); __click("tag-save");'
                    ' __el("tag-list").children[3].children[0].fire("click", {}); __click("tag-del");')
        self.assertEqual([r[1] for r in self.j("__rows()")], ["", "", "xoa"])

    def test_khong_co_thay_doi(self):
        self.c.eval('__click("tag-edit"); __click("tag-update")')
        self.assertEqual(self.chu("tag-msg"), "Không có thay đổi.")
        self.assertEqual((self.chu("tag-update"), self.j("__posts()")), ("Cập nhật tag", []))

    def nhap(self):
        self.c.eval('__click("tag-edit"); __them(20, 0); __click("tag-update")')

    def test_xac_nhan_hai_lan_huy_khi_bam_cho_khac_hoac_qua_5s(self):
        self.nhap()
        self.assertEqual(self.chu("tag-update"), "Cập nhật tag?")
        self.assertEqual(self.trang_thai()[2:], [True, True, True])          # đã khoá lại
        self.assertFalse(self.j('__el("tag-edit").classList.contains("active")'))
        self.c.eval('document.fire("mousedown", { target: __el("tag-update") })')
        self.assertEqual(self.chu("tag-update"), "Cập nhật tag?")
        self.c.eval('document.fire("mousedown", { target: canvas })')
        self.assertEqual(self.chu("tag-update"), "Cập nhật tag")
        self.c.eval('__timers.length = 0; __click("tag-update"); __timers[__timers.length - 1]();')   # hết 5 s
        self.assertEqual(self.chu("tag-update"), "Cập nhật tag")
        self.assertEqual((self.j("__posts()"), self.j("tagDoi().length")), ([], 1))

    def test_dang_ghi_thi_phu_trang_va_bo_qua_phim(self):
        self.nhap()
        self.c.eval('setPanel("tag"); __click("tag-edit"); __click("tag-update"); __click("tag-update");')
        # __reply = null: máy chủ chưa trả lời
        self.assertEqual(self.j('[__el("tag-busy").hidden, __el("main-row").inert, tagBan()]'), [False, True, True])
        self.c.eval('document.fire("keydown", { key: "Escape" })')
        self.assertEqual(self.j("uiPanel"), "tag")
        p = self.j("__posts()")
        self.assertEqual([x[0] for x in p], ["/api/tags/batch"])
        self.assertEqual((p[0][2]["ver"], p[0][2]["ops"][0]["id"]), ("v1", 20))

    def gui(self, reply):
        self.c.eval("__reply = %s;" % json.dumps(reply))
        self.nhap()
        self.c.eval('__click("tag-update")')
        for _ in range(3):
            self.c.eval("0")                                    # cho các Promise chạy xong

    def test_thanh_cong_bo_phu_va_ve_lai(self):
        moi = dict(BANG, ver="v2", tags=BANG["tags"] + [_tag(20, "+x", 0)], so_thay_doi=1, mo_ta="thêm ID20")
        self.gui(moi)
        self.assertEqual(self.chu("tag-msg"), "Đã cập nhật 1 thay đổi.")
        self.assertEqual(self.j('[__el("tag-busy").hidden, tagNhap, mapData.tags.length]'), [True, None, 4])

    def test_loi_giu_nguyen_ban_nhap(self):
        self.gui({"ok": False, "ma_loi": "CHO", "info": "agv-loc không báo đã nạp lại sau 15 s – đã giữ bảng tag cũ"})
        self.assertIn("Không cập nhật: agv-loc", self.chu("tag-msg"))
        self.assertIn("Bản nháp còn nguyên", self.chu("tag-msg"))
        self.assertEqual(self.j('[__el("tag-busy").hidden, tagDoi().length, mapData.tags.length]'), [True, 1, 3])

    def test_hoan_tac_cung_hai_lan(self):
        self.c.eval('__click("tag-undo")')
        self.assertEqual((self.chu("tag-undo"), self.j("__posts()")), ("Hoàn tác?", []))
        self.c.eval('__click("tag-undo")')
        self.assertEqual([x[0] for x in self.j("__posts()")], ["/api/tags/batch/undo"])
        self.assertFalse(self.j('__el("tag-busy").hidden'))

    def test_xe_dang_chay_thi_khoa_va_ghi_ly_do(self):
        self.c.eval('__click("tag-edit"); __them(20, 0); tagOnLive({ ctl: { lo_trinh: { chay: true } } });')
        self.assertEqual(self.trang_thai(), [True, True, True, True, True])
        self.assertIn("lộ trình", self.chu("tag-lock"))
        self.c.eval('__click("tag-update"); __click("tag-update")')
        self.assertEqual(self.j("__posts()"), [])
        self.c.eval('tagOnLive({ ctl: { lo_trinh: { chay: false } }, sta: { mode: "IDLE" } })')
        self.assertEqual((self.trang_thai()[:2], self.j("tagDoi().length")), ([False, False], 1))


class TestNhapTuCat(Base):
    def test_cat_sau_moi_thay_doi_va_bo_khi_ghi_xong(self):
        cat = lambda: self.j('localStorage.getItem("agvmap.nhap_tag")')
        self.c.eval('__click("tag-edit"); __them(9, 100);')
        self.assertEqual(len([r for r in json.loads(cat())["nhap"]["rows"] if r["st"]]), 1)
        self.c.eval('__reply = { ok: true, ver: "v2", tags: [], so_thay_doi: 1, room: __BANG.room };'
                    ' __click("tag-update"); __click("tag-update");')
        self.assertIsNone(cat())


class TestThongTinTag(Base):
    """Mục 1 + 2: khối "Thông tin tag" và nhấp đúp tag trên bản đồ."""

    def info(self):
        return self.j('__el("tag-info").innerHTML')

    def nhap_doi(self, x, y):
        self.c.eval('var p = mmToCanvas(%f, %f); canvas.fire("dblclick", { offsetX: p[0], offsetY: p[1] });'
                    % (x, y))

    def test_chua_chon_thi_ghi_chon_mot_tag(self):
        self.assertIn("Chọn một tag", self.info())
        self.assertNotIn("sang", " ".join(r[1] for r in self.j("__rows()")))

    def test_chon_dong_trong_bang_hien_du_bay_o(self):
        self.c.eval('__click("tag-edit"); __el("tag-list").children[2].children[0].fire("click", {});')
        h = self.info()
        for o in ("ID", "x", "y", "z (cao)", "góc", "kích thước", "ghi chú"):
            self.assertIn(">%s</th>" % o, h)
        for v in ("5", "1355 mm", "513 mm", "465 mm", "0°", "168.5 mm", "sửa trên web 2026-12-09 05:00"):
            self.assertIn(v, h)
        self.assertIn("sang", self.j("__rows()")[2][1])
        # "Thêm" (tag mới) thì bỏ chi tiết
        self.c.eval('__click("tag-new")')
        self.assertIn("Chọn một tag", self.info())

    def test_nhap_doi_tren_ban_do_mo_the_cuon_va_to_sang(self):
        self.c.eval('setPanel("map"); __scrolls.length = 0;')
        self.nhap_doi(-1522, 970)                                    # ID1 trên tường -x
        self.assertEqual(self.j("uiPanel"), "tag")
        self.assertIn(">1</td>", self.info())
        self.assertIn("sửa trên web 2026-12-09 01:00", self.info())
        self.assertEqual([r[1] for r in self.j("__rows()")], ["", "sang", ""])
        self.assertEqual(len(self.j("__scrolls")), 1)                # đã cuộn tới đúng dòng ID1
        self.assertIn("ID 1 ·", self.j("__scrolls")[0])

    def test_nhap_doi_cho_trong_khong_doi_gi(self):
        self.c.eval('setPanel("map")')
        self.nhap_doi(0, 0)
        self.assertEqual(self.j("uiPanel"), "map")
        self.assertIn("Chọn một tag", self.info())

    def test_dang_ve_hinh_thi_nhuong_cong_cu_ve(self):
        self.c.eval('setPanel("map"); setTool("poly");')
        self.nhap_doi(-1522, 970)
        self.assertEqual((self.j("uiPanel"), self.j("tagHienKeys")), ("map", []))


STACK = {"ok": True, "ver": "v1", "hoan_tac": None, "room": ROOM,
         "tags": [_tag(1, "-x", 970, 463), _tag(2, "-x", 970, 1200), _tag(3, "-x", 970, 1700),
                  _tag(5, "+x", 513)]}


class TestNhieuTagCungCho(Base):
    """Mục 3: nhiều tag trùng x, y chỉ khác z -> một nhãn "N Tag", nhấp đúp liệt kê đủ N tag."""

    def setUp(self):
        super().setUp()
        self.c.eval("__BANG = %s; tagNhan(__BANG); draw();" % json.dumps(STACK))

    def chu_tren_ban_do(self):
        return [o[1] for o in self.j("ctx.__ops") if o[0] == "text"]

    def test_chum_theo_1_mm(self):
        self.assertEqual(self.j("tagChum(__BANG.tags).map(function (c) { return c.tags.length; })"), [3, 1])
        # lệch đúng 1 mm vẫn là một chùm, lệch 2 mm thì tách
        for d, want in ((1, [2]), (2, [1, 1])):
            self.assertEqual(self.j("tagChum([{x_mm: 0, y_mm: 0, size_mm: 10},"
                                    " {x_mm: %d, y_mm: 0, size_mm: 10}]).map(function (c)"
                                    " { return c.tags.length; })" % d), want, d)

    def test_ban_do_ve_mot_nhan_N_tag(self):
        chu = self.chu_tren_ban_do()
        self.assertIn("3 Tag", chu)
        self.assertIn("5", chu)
        for id_chong in ("1", "2", "3"):
            self.assertNotIn(id_chong, chu)

    def test_nhap_doi_nhan_liet_ke_du_ba_tag(self):
        self.c.eval('setPanel("map"); var p = mmToCanvas(-1522, 970);'
                    ' canvas.fire("dblclick", { offsetX: p[0], offsetY: p[1] });')
        h = self.j('__el("tag-info").innerHTML')
        self.assertEqual(self.j("tagHienKeys"), ["g1", "g2", "g3"])
        self.assertIn("3 tag cùng chỗ", h)
        for z in ("463 mm", "1200 mm", "1700 mm"):
            self.assertIn(z, h)
        self.assertEqual([r[1] for r in self.j("__rows()")], ["sang", "sang", "sang", ""])


if __name__ == "__main__":
    unittest.main()
