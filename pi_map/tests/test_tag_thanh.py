# -*- coding: utf-8 -*-
"""Hình tag trên AGV Map: thanh 1 ô x 1/4 ô, cạnh trước ở mặt tag, chữ phía trước, vùng bấm theo thanh đã xoay."""
import json
import math
import unittest

import test_js_dom as dom
import test_tags_ui as tu

GOC = (0, 90, 180, -90, 30)
MOC = (300.0, 100.0)


class Base(tu.Base):
    def dat(self, tags, **grid):
        self.c.eval("mapData.tags = %s; Object.assign(mapData.grid, %s); fitView();" % (json.dumps(tags), json.dumps(grid)))

    def tag(self, yaw, x=MOC[0], y=MOC[1], i=5, **k):
        return dict({"id": i, "x_mm": x, "y_mm": y, "size_mm": 168.5, "yaw_deg": yaw}, **k)

    def goc_mm(self, bt):
        return self.j("tagGoc(%s).map(function (p) { return canvasToMm(p[0], p[1]); })" % bt)

    def rieng(self, pts, yaw, moc=MOC):
        """mm -> (theo pháp tuyến, dọc mặt tag) so với mặt tag."""
        n = (math.cos(math.radians(yaw)), math.sin(math.radians(yaw)))
        return [((x - moc[0]) * n[0] + (y - moc[1]) * n[1], -(x - moc[0]) * n[1] + (y - moc[1]) * n[0]) for x, y in pts]

    def kiem_thanh(self, pts, yaw, o=250, moc=MOC):
        r = self.rieng(pts, yaw, moc)
        for got, want in ((max(p[0] for p in r), 0), (min(p[0] for p in r), -o / 4),
                          (max(p[1] for p in r), o / 2), (min(p[1] for p in r), -o / 2)):
            self.assertAlmostEqual(got, want, places=3, msg=(yaw, r))


class TestHinhThanh(Base):
    def test_nam_huong_canh_truoc_o_mat_tag(self):
        for yaw in GOC:
            self.dat([self.tag(yaw)])
            self.kiem_thanh(self.goc_mm("tagHinh(mapData.tags[0])"), yaw)

    def test_theo_o_luoi_dang_dung_khong_theo_size(self):
        self.dat([self.tag(30, size_mm=500)], cell_mm=400)
        self.kiem_thanh(self.goc_mm("tagHinh(mapData.tags[0])"), 30, o=400)

    def test_thieu_yaw_thi_suy_tu_zt_roi_ten_tuong(self):
        for t, yaw in (({"zt": [0, 1, 0]}, -90), ({"tuong": "+x"}, 180), ({"tuong": "-x"}, 0),
                       ({"tuong": "+y"}, -90), ({"tuong": "-y", "yaw_deg": None}, 90)):
            self.assertAlmostEqual(self.j("tagYaw(%s)" % json.dumps(t)), yaw, msg=t)

    def ve(self, lenh, loai, mau):
        """Đường vẽ (mm) của lần `loai` (stroke / fill) đầu tiên có màu TH.<mau>."""
        self.c.eval("ctx.__ops = []; %s" % lenh)
        d = self.j("(ctx.__ops.find(function (o) { return o[0] === '%s' && o[1] === String(TH.%s) && o[4].length >= 4; })"
                   " || [])[4]" % (loai, mau))
        self.assertTrue(d, (lenh, loai, mau))
        diem = [p[-2:] for p in d if len(p) >= 2 and all(isinstance(v, (int, float)) for v in p[-2:])]
        return [self.j("canvasToMm(%r, %r)" % tuple(p)) for p in diem[:4]]

    def test_moi_cho_ve_cung_mot_hinh(self):
        for yaw in GOC:
            self.dat([self.tag(yaw)])
            self.kiem_thanh(self.ve("drawTags();", "fill", "tag"), yaw)
            self.c.eval("tinTagMoi = function () { return [{ id: 9, moi: true, x_mm: 300, y_mm: 100, yaw_tuong_deg: %d }]; };" % yaw)
            self.kiem_thanh(self.ve("drawTagMoi();", "stroke", "tagMoi"), yaw)
            self.c.eval("tinTagMoi = undefined;")
        for tuong, yaw in (("+x", 180), ("-x", 0), ("+y", -90), ("-y", 90)):
            self.c.eval("tagPicking = true; tagGhost = { tuong: '%s', doc_mm: 0, x_mm: 300, y_mm: 100 };" % tuong)
            self.kiem_thanh(self.ve("drawTagPick();", "fill", "tag"), yaw)

    def test_khung_bao_quanh_thanh_long_nhau(self):
        for yaw in GOC:
            self.dat([self.tag(yaw)])
            self.c.eval("TAGS.tags = mapData.tags; tagSel = 'g5'; $('tag-form').hidden = false;")
            truoc = 0
            for lenh, mau in (("drawTagSel();", "acc"), ("live.tags_du_doan = { ids: [5] }; drawPredictedTags();", "pred"),
                              ("veVongTag([5], TAG_VONG_POSE, TH.predOk, 0);", "predOk")):
                r = self.rieng(self.ve(lenh, "stroke", mau), yaw)
                le = max(p[0] for p in r)
                self.assertGreater(le, truoc, (yaw, lenh))
                self.assertAlmostEqual(min(p[0] for p in r), -62.5 - le, places=3)
                self.assertAlmostEqual(max(p[1] for p in r), 125 + le, places=3)
                truoc = le

    def test_mau_tin_cay_va_vien_dam_giu_nguyen(self):
        self.dat([self.tag(0), self.tag(0, y=900, i=6)])
        self.c.eval("tinTagMau = function (i) { return i === 5 ? TH.tagDat : null; };"
                    " quetTrong = function (x, y) { return y === 900; }; ctx.__ops = []; drawTags();")
        self.assertEqual(self.j("ctx.__ops.filter(function (o) { return o[0] === 'fill'; }).map(function (o) { return o[1]; })"),
                         self.j("[TH.tagDat, TH.tag]"))
        self.assertEqual(self.j("ctx.__ops.filter(function (o) { return o[0] === 'stroke' && o[1] === String(TH.tagEdge); })"
                                ".map(function (o) { return o[3]; })"), [1, 2.5])


class TestChu(Base):
    def test_chu_truoc_thanh_khong_de_mui_ten(self):
        for yaw in GOC + (135, -160):
            for zoom in (0.02, 0.119, 0.5, 4.0):
                self.dat([self.tag(yaw)])
                self.c.eval("setView({ scale: %r, panX: 300, panY: 100, w: view.w, h: view.h });" % zoom)
                for chu in ("5", "586", "3 Tag", "21?"):
                    k, h = self.j("[tagNhanHop(tagHinh(mapData.tags[0]), '%s'), tagHinh(mapData.tags[0])]" % chu)
                    self.assertGreaterEqual(k["co"], 10)
                    # mọi góc hộp chữ nằm quá đầu mũi tên theo pháp tuyến -> không chạm mũi tên, không chạm thanh
                    gan = min((k["x"] + a * k["rong"] / 2 - h["x"]) * h["n"][0] + (k["y"] + b * k["cao"] / 2 - h["y"]) * h["n"][1]
                              for a in (-1, 1) for b in (-1, 1))
                    self.assertGreaterEqual(gan, h["mui"] + 2, (yaw, zoom, chu))

    def test_chu_khong_xoay_va_ve_sau_thanh(self):
        self.dat([self.tag(30), self.tag(180, x=600, i=6)])
        self.c.eval("var __xoay = 0; ctx.rotate = function () { __xoay++; }; ctx.__ops = []; drawTags();")
        self.assertEqual(self.j("__xoay"), 0)
        loai = [o[0] for o in self.j("ctx.__ops") if o[0] in ("fill", "text")]
        self.assertEqual(loai, ["fill", "fill", "text", "text"])

    def test_tuong_phan_hai_giao_dien(self):
        for area, bg in (("rgba(58,160,255,0.10)", "#f3f5f9"), ("rgba(58,160,255,0.14)", "#101418")):
            self.c.eval("TH.area = '%s'; TH.bg = '%s';" % (area, bg))
            self.assertGreaterEqual(self.j("themeContrast(themeParseColor(themeTextOn(nenVungChay())), themeParseColor(nenVungChay()))"), 7)


class TestVungBam(Base):
    def bam(self, yaw, doc, lui, zoom):
        """Bấm cách tâm thanh `doc` px dọc mặt tag, `lui` px theo pháp tuyến."""
        self.dat([self.tag(yaw)])
        self.c.eval("setView({ scale: %r, panX: 300, panY: 100, w: view.w, h: view.h });" % zoom)
        return self.j("(function () { var h = tagHinh(mapData.tags[0]); var m = canvasToMm("
                      "h.tam[0] + %r * h.d[0] + %r * h.n[0], h.tam[1] + %r * h.d[1] + %r * h.n[1]);"
                      " return !!tagChumTai(m[0], m[1]); })()" % (doc, lui, doc, lui))

    def test_theo_thanh_da_xoay(self):
        for yaw in GOC:
            # zoom 1: thanh 250 x 62,5 px
            for doc, lui, want in ((0, 0, True), (124, 30, True), (-124, -30, True), (127, 0, False), (0, 33, False), (0, -33, False)):
                self.assertEqual(self.bam(yaw, doc, lui, 1.0), want, (yaw, doc, lui))

    def test_toi_thieu_24_px(self):
        for yaw in GOC:
            for doc, lui, want in ((11.5, 11.5, True), (-11.5, -11.5, True), (13, 0, False), (0, 13, False)):
                self.assertEqual(self.bam(yaw, doc, lui, 0.05), want, (yaw, doc, lui))

    def test_hai_tag_gan_nhau_lay_tam_gan_nhat(self):
        self.dat([self.tag(0, y=0, i=1), self.tag(0, y=100, i=2)])
        for y, want in ((-20, 1), (40, 1), (60, 2), (120, 2)):
            self.assertEqual(self.j("tagChumTai(300, %d).tags[0].id" % y), want, y)

    def test_chum_nhieu_tag(self):
        self.dat([self.tag(30, i=i, z_mm=z) for i, z in ((1, 400), (2, 900), (3, 1400))])
        self.assertEqual(self.j("tagChumTai(300, 100).tags.length"), 3)
        self.c.eval("ctx.__ops = []; drawTags();")
        ops = self.j("ctx.__ops")
        self.assertEqual([o[1] for o in ops if o[0] == "text"], ["3 Tag"])
        self.assertEqual(len([o for o in ops if o[0] == "fill"]), 1)


class TestSatMep(Base):
    def tran(self):
        return self.j("tagTran()")

    def test_tag_sat_moi_mep_khong_bi_cat(self):
        for w, h in ((390, 550), (1280, 650), (300, 300)):
            self.c.eval("view.w = %d; view.h = %d;" % (w, h))
            r = self.j("fitBox()")
            x0, x1, y0, y1 = r["x_min_mm"], r["x_max_mm"], r["y_min_mm"], r["y_max_mm"]
            for yaw in GOC + (135, -45):
                self.dat([self.tag(yaw, x, y, i) for i, (x, y) in enumerate(
                    [(x0, 0), (x1, 0), (0, y0), (0, y1), (x0, y0), (x1, y1), (x0, y1), (x1, y0)], 580)])
                self.assertLessEqual(max(self.tran()), 0.5, (w, h, yaw))

    def test_tag_trong_phong_khong_doi_muc_xem(self):
        self.dat([])
        truoc = self.j("view")
        self.dat([self.tag(0, -1522, 500, 1), self.tag(180, 1355, 500, 2)])
        self.assertEqual(self.j("view"), truoc)


if __name__ == "__main__":
    unittest.main()
