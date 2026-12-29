# -*- coding: utf-8 -*-
"""tagview 1.8.0: hai khu Hiệu chỉnh / Cấu hình, ảnh chỉ giữ hình, trang gọi đúng API cũ."""
import json
import os
import re
import sys
import unittest

from html.parser import HTMLParser

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
PI_NAV = os.path.dirname(HERE)
TV = os.path.join(PI_NAV, "tagview")
sys.path.insert(0, TV)
sys.path.insert(0, PI_NAV)
import tagdiag                          # noqa: E402

try:
    from py_mini_racer import MiniRacer
except ImportError:
    MiniRacer = None

# các địa chỉ API mà trang gọi ở bản 1.7.0 – 1.8.0 chỉ đổi bố cục nên phải y nguyên
API_CU = {"/api/diag", "/api/opts", "/api/verify/write", "/api/v4l2/list", "/api/v4l2/file/", "/api/v4l2/save",
          "/api/v4l2/plan", "/api/v4l2/apply", "/api/v4l2/dismiss",
          "/api/calib/plan", "/api/loc/status", "/api/loc/start",
          "/api/v4l2/controls", "/api/v4l2/set",           # thêm ở 1.8.3
          "/api/v4l2/che_do", "/api/v4l2/tu_chinh/bat", "/api/v4l2/tu_chinh/dung",      # chế độ + tự chỉnh camera
          "/api/v4l2/tu_chinh/ap_dung", "/api/v4l2/tu_chinh/quay_lai",
          "/api/place/marks", "/api/place/csv",   # 2.0.0; place/log, save, delete: máy chủ còn giữ, trang dùng /api/do/*
          "/api/do/luu", "/api/do/log", "/api/do/xoa", "/api/do/thay", "/api/do/so",      # mục "Đo xe bằng thước", "Kiểm tra sai số"
          "/api/dotag/xem", "/api/dotag/save", "/api/dotag/log", "/api/dotag/delete",   # 2.3.0 Đo tag tại chỗ
          "/api/do_thuc/thong_ke",   # 2.3.0: bảng sai số đo thước
          "/api/ext/trang_thai", "/api/ext/lech", "/api/ext/mau", "/api/ext/xoa", "/api/ext/khung", "/api/ext/ket_qua",
          "/api/ext/ap_dung", "/api/ext/quay_lai",                # Hiệu chuẩn extrinsic 3 cách
          "/api/pin",     # cảnh báo pin (chỉ đọc AGV Map)
          "/api/live",    # 2.2.1: nút Bật/Tắt Live
          "/api/status"}  # 2.2.6: live.js hỏi camlive (8081, không phải tagview) lấy fps camera cho nấc MAX của ô FPS


def _doc(*p):
    with open(os.path.join(TV, *p), encoding="utf-8") as fh:
        return fh.read()


class Khu(HTMLParser):
    """id -> khu [data-khu] chứa nó ("" = luôn hiện)."""
    VOID = {"meta", "link", "img", "input", "br"}

    def __init__(self, html):
        super().__init__()
        self.stack, self.ids = [], {}
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        khu = a.get("data-khu") or (self.stack[-1] if self.stack else "")
        if "id" in a:
            self.ids[a["id"]] = khu
        if tag not in self.VOID:
            self.stack.append(khu)

    def handle_endtag(self, tag):
        if tag not in self.VOID:
            self.stack.pop()


class TestTrang(unittest.TestCase):
    def test_goi_dung_api_cu(self):
        js = "".join(_doc("static", n) for n in os.listdir(os.path.join(TV, "static"))
                     if n.endswith(".js") and n != "xem.js")     # xem.js gọi API của camlive: test_agv_live
        self.assertEqual(set(re.findall(r'["\'](/api/[a-z0-9_/]+)', js)), API_CU)

    def test_hai_khu(self):
        html = _doc("templates", "index.html")
        for i in ("khu-hc", "khu-ch", "khung", "img-line"):
            self.assertIn(f'id="{i}"', html)
        self.assertIn("khu.js", html)
        self.assertIn("localStorage", _doc("static", "khu.js"))
        ids = Khu(html).ids
        for i in ("std", "std-total", "v4l2-save", "v4l2-load", "expo", "thr", "loc-start"):
            self.assertEqual(ids[i], "ch", i)
        for i in ("cal-tags", "do-thay", "cal-map", "so-kq", "dt-bang", "cams", "tags", "robot", "hc-mau1"):
            self.assertEqual(ids[i], "hc", i)
        self.assertEqual((ids["frame"], ids["img-line"]), ("", ""))       # ảnh hiện ở cả hai khu
        self.assertNotIn('<p class="dim small">', html)                   # ghi chú đã chuyển vào tooltip
        self.assertNotIn('class="legend"', html)


class TestMotManHinh(unittest.TestCase):
    """1.8.2: đầu trang gọn, mục gập, một dòng số liệu."""

    def test_dau_trang_ten_hai_nut_khu_va_nut_sang_toi(self):
        html = _doc("templates", "index.html")
        head = html[html.index("<header>"):html.index("</header>")]
        self.assertEqual(re.findall(r'id="([^"]+)"', head), ["chuyen-trang", "khu-tabs", "khu-xm", "khu-hc", "khu-ch", "top-pin", "v4l2-canh", "btn-theme"])
        self.assertNotIn('id="st-run"', html)

    def test_muc_gap_mac_dinh_dong_va_duoc_nho(self):
        html, khu = _doc("templates", "index.html"), _doc("static", "khu.js")
        ids = Khu(html).ids
        self.assertIn('<details id="hc-ext" open>', html)                       # mục lớn mở, 4 mục nhỏ đóng
        for i in ("hc-c1", "hc-c2", "hc-c3", "hc-c4"):
            self.assertIn(f'<details id="{i}" class="hc-nho">', html)
        self.assertIn('<details id="gap-map" class="hc-phan">', html)
        self.assertIn('"gap-map"', khu)
        for i in ("tags", "cams", "pose"):                                      # luôn hiện, ngoài mục gập
            self.assertLess(html.index(f'id="{i}"'), html.index("<details id="))
        self.assertEqual((ids["do-thay"], ids["cal-map"], ids["so-kq"], ids["dt-bang"]), ("hc",) * 4)
        a = html.index('<details id="gap-map"')
        self.assertIn('id="cal-map"', html[a:html.index("</details>", a)])

    def test_mot_muc_lon_du_bon_muc_khong_con_muc_cu(self):
        html = _doc("templates", "index.html")
        vt = [html.index(f'id="{i}"') for i in ("hc-ext", "hc-c1", "hc-c2", "hc-c3", "do-thay", "pl-Lx", "pl-hc", "pl-luu", "cal-map",
                                                "hc-c4", "tk-box", "so-kq", "tk-bang", "dt-box", "dt-bang", "cal-tags", "hc-kq", "nhat-ky")]
        self.assertEqual(vt, sorted(vt))
        for i in ("Lx", "Ly", "Rx", "Ry"):                                       # chỉ MỘT bộ ô thước
            self.assertEqual(html.count(f'id="pl-{i}"'), 1)
        for cu in ("Extrinsic suy ra", 'id="extr"', 'id="verify"', 'id="gap-', "Đo thực tế", "Đo tag tại chỗ", "Camera thấy tag nào", "hc-tuong"):
            self.assertNotIn(cu, html.replace('id="gap-map"', ""), cu)

    def test_cau_hinh_gon(self):
        html, css, js = _doc("templates", "index.html"), _doc("static", "tagview.css"), _doc("static", "tagview.js")
        a = html.index('<div class="hang">')
        self.assertTrue(a < html.index('id="loc-st"') < html.index('id="expo"') < html.index('id="std-box"'))
        self.assertRegex(_doc("static", "v4l2panel.css"), r"\.hist \{ max-height: calc\(3 \*")

    def test_nut_sang_toi(self):
        html, css, js = _doc("templates", "index.html"), _doc("static", "tagview.css"), _doc("static", "theme.js")
        a, z = html.index("<header>"), html.index("</header>")
        self.assertTrue(a < html.index('id="btn-theme"') < z < html.index("theme.js"))
        self.assertIn(':root[data-theme="light"]', css)
        self.assertNotRegex(css, r"data-theme=\"light\"\][^{]*(#frame|#imgwrap)")          # ảnh camera giữ nguyên
        if MiniRacer is None:
            self.skipTest("khong co py_mini_racer – JS CHUA KIEM")
        gia = ("var __a = {}, __nho = {}, __bam, __nem = false; var document = { documentElement: {"
               " setAttribute: function (k, v) { __a[k] = v; }, removeAttribute: function (k) { delete __a[k]; } },"
               " getElementById: function () { return { setAttribute: function () {},"
               " addEventListener: function (t, f) { __bam = f; } }; } };"
               " var localStorage = { getItem: function (k) { if (__nem) throw 1; return k in __nho ? __nho[k] : null; },"
               " setItem: function (k, v) { if (__nem) throw 1; __nho[k] = v; } };")
        c = MiniRacer()
        c.eval(gia)
        c.eval(js)
        t = lambda: c.eval("__a['data-theme'] || 'toi'")
        self.assertEqual(t(), "toi")                                           # mặc định tối
        c.eval("__bam()")
        self.assertEqual((t(), c.eval("__nho['agvtag.ui.theme']")), ("light", "light"))
        c.eval(js.replace('"use strict";', ""))                               # tải lại trang: nhớ
        self.assertEqual(t(), "light")
        c = MiniRacer()
        c.eval(gia + "__nem = true;")
        c.eval(js)                                                             # localStorage ném lỗi: vẫn chạy
        c.eval("__bam()")
        self.assertEqual(c.eval("__a['data-theme']"), "light")

    @unittest.skipIf(MiniRacer is None, "khong co py_mini_racer – JS CHUA KIEM")
    def test_mot_dong_so_lieu_dung_nhan_dung_so(self):
        c = MiniRacer()
        c.eval(_doc("static", "statline.js"))
        j = {"fps_disp": 12.2, "fps_pose": 3.7, "pose_age_ms": 558, "proc_ms": 152, "ram_mb": 192, "avail_mb": 900,
             "stale": False, "diag": {"exposure": {"sat": 0.0, "dark": 0.233, "mean": 68.2},
                                      "principal": [322.71, 244.18], "predicted": [],
                                      "tags": [{"id": 5, "dx_px": 26.2, "dy_px": 85.0, "centered": False,
                                                "accepted": True, "region": None}]}}
        info = {"calib": "run_231026_221520"}

        def dong():
            o = json.loads(c.eval("JSON.stringify(statLine(%s, %s))" % (json.dumps(j), json.dumps(info))))
            return " · ".join(m["t"] for m in o["may"]) + " | " + " · ".join(m["t"] for m in o["anh"] + o["tag"])
        self.assertEqual(dong(), "hiển thị 12.2 fps · giải 3.7 fps · tuổi tư thế 558 ms · trễ 152 ms · RAM 192 MB · "
                                 "CPU – % · Pi – % · calib 231026 | cháy 0.0 % · tối 23.3 % · sáng TB 68 · tâm ảnh (322.7, 244.2) · "
                                 "ID5 lệch (26, 85) px")
        j["cpu_pct"], j["cpu_sys"] = 47.46, 30.5
        self.assertIn("RAM 192 MB · CPU 47 % · Pi 31 % · calib", dong())     # làm tròn 0 chữ số
        j["cpu_pct"] = 187.2                                               # theo 1 nhân như top: có thể > 100
        self.assertIn("CPU 187 % · Pi 31 %", dong())
        j["cpu_pct"] = None
        self.assertIn("CPU – % · Pi 31 %", dong())
        j["stale"] = True
        self.assertIn("tuổi tư thế 558 ms (cũ)", dong())
        j["diag"] = None
        self.assertTrue(dong().endswith("| cháy – · tối – · sáng TB – · tâm ảnh – · chưa có kết quả tư thế"))


class TestBoCucKhongNhay(unittest.TestCase):
    """2.0.0: cột phải không xô lệch khi số tag / độ dài chữ đổi."""

    def test_cho_giu_co_dinh_va_cot_co_dinh(self):
        html, css = _doc("templates", "index.html"), _doc("static", "tagview.css")
        for sel in (r"#giu-tags \{ max-height: calc\(3 ", r"#giu-cams \{ max-height: calc\(4 ", r"#pose \{ height: 1\.35em",
                    r"\.giu \{ overflow: auto", r"#tags, #cams \{ table-layout: fixed",
                    r"\.o \{ height: 1\.35em[^}]*text-overflow: ellipsis", r"scrollbar-gutter: stable",
                    r"font-variant-numeric: tabular-nums"):
            self.assertRegex(css, sel)
        for ten, n in (("tags", 10), ("cams", 7)):
            cot = re.search(rf'<table id="{ten}"><colgroup>(.*?)</colgroup>', html).group(1)
            rong = [int(v) for v in re.findall(r"width:(\d+)%", cot)]
            self.assertEqual((len(rong), sum(rong)), (n, 100), ten)

    @unittest.skipIf(MiniRacer is None, "khong co py_mini_racer – JS CHUA KIEM")
    def test_0_1_2_3_tag_moi_o_mot_hang(self):
        c = MiniRacer()
        c.eval("var window = globalThis, __e = {}; window.TV_INFO = { filters: {} }; function El() { return { innerHTML: '', textContent: '', value: '',"
               " title: '', style: {}, classList: { toggle: function () {}, add: function () {}, remove: function () {} },"
               " tBodies: [{ innerHTML: '' }], addEventListener: function () {}, setAttribute: function () {},"
               " appendChild: function () {}, querySelectorAll: function () { return []; } }; }"
               " var document = { getElementById: function (i) { return __e[i] || (__e[i] = El()); },"
               " querySelector: function () { return El(); }, querySelectorAll: function () { return []; },"
               " addEventListener: function () {}, createElement: El };"
               " var setInterval = function () {}, setTimeout = function () {}, addEventListener = function () {};"
               " var fetch = function () { return new Promise(function () {}); };"
               " var V4L2Panel = function () { return { refresh: function () {} }; }; var V4L2Agent = function () {};"
               " var statLine = function () { return { may: [], anh: [] }; };")
        c.eval(_doc("static", "tagview.js"))
        tag = {"id": 4, "known": True, "accepted": False, "hamming": 0, "margin": 12, "reason_short": "xa",
               "reason": 'dist "vuot" ' * 20, "also_text": ["a", "b"], "dx_px": 3, "dy_px": 4, "centered": True,
               "region": None, "camera": {"x": 1, "y": 2, "z": 3, "yaw": 0, "pitch": 0, "roll": 0}}
        for n in (0, 1, 2, 3):
            d = {"tags": [tag] * n, "n_det": n, "n_used": 0, "predicted": [], "pose": None, "camera": None,
                 "exposure": {"sat": 0, "dark": 0, "mean": 90, "p99": 100}}
            c.eval("render(%s)" % json.dumps({"diag": d, "info": {}, "robot": None}))
            bang = c.eval("__e['tags'].tBodies[0].innerHTML")
            self.assertEqual(bang.count("<tr"), max(n, 2), n)              # luôn ít nhất 2 hàng, thiếu thì "–"
            o = 10 * max(n, 2) if n else 11
            self.assertEqual((bang.count("<td"), bang.count('class="o"')), (o, o), n)
            self.assertNotIn("<br>", re.sub(r'title="[^"]*"', "", bang))               # mỗi dòng đúng 1 hàng chữ
            if n:
                self.assertEqual(c.eval("__e['cams'].tBodies[0].innerHTML").count('class="o"'), 7 * max(n, 3))
            self.assertEqual(re.sub(r'title="[^"]*"', "", bang).count("KHÔNG phát hiện"), 0 if n else 1)


class TestTieuChuanKhongNhay(unittest.TestCase):
    def test_du_dong_san_trong_html(self):
        html, js = _doc("templates", "index.html"), _doc("static", "tagview.js")
        khoi = html[html.index('<div id="std-box">'):html.index("Camera V4L2 <span")]
        self.assertEqual(khoi.count("<tr><td>"), 8)
        self.assertEqual(html[html.index('id="std-suggest"'):].count("<li></li>"), 4)       # gợi ý: cuối cột, dưới mọi nút
        self.assertNotIn('$("std").tBodies[0].innerHTML', js)                 # cập nhật tại chỗ

    @unittest.skipIf(MiniRacer is None, "khong co py_mini_racer – JS CHUA KIEM")
    def test_trang_thai_doi_sau_hai_lan_doc(self):
        js = _doc("static", "tagview.js")
        c = MiniRacer()
        c.eval(js[js.index("const STD_MS"):js.index("function stdChu")])
        ra = [c.eval("stdOn('k', '%s')" % v) for v in ("ok", "bad", "ok", "bad", "bad", "ok", "na", "na")]
        self.assertEqual(ra, ["ok", "ok", "ok", "ok", "bad", "bad", "bad", "na"])


class TestAnhChiGiuHinh(unittest.TestCase):
    def test_chi_ve_chu_ID(self):
        quad = [[100, 100], [160, 100], [160, 160], [100, 160]]
        tag = {"id": 4, "known": True, "accepted": False, "corners": quad, "axes": None, "reject": "margin",
               "reason_short": "margin thap", "margin": 12, "also": [], "center_uv": [130, 130], "dx_px": -190,
               "dy_px": -110, "centered": False, "region": {"warn": "x", "sat": 0.5}}
        diag = {"principal": [320, 240], "center_tol_px": 10, "tags": [tag], "exposure": {"sat": 0.2, "dark": 0,
                "mean": 90}, "predicted": [{"id": 5, "corners": quad}]}
        chu = []
        goc = tagdiag.cv2.putText
        tagdiag.cv2.putText = lambda img, s, *a, **k: chu.append(s)
        try:
            for stale in (False, True):
                out = tagdiag.draw_overlay(np.zeros((480, 640), np.uint8), diag, stale=stale)
            tagdiag.draw_overlay(np.zeros((480, 640), np.uint8), None)
        finally:
            tagdiag.cv2.putText = goc
        self.assertEqual(chu, ["ID4", "ID4"])
        self.assertTrue(out.any())


if __name__ == "__main__":
    unittest.main()
