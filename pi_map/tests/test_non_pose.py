# -*- coding: utf-8 -*-
"""2.8.0: nón camera của pose đang nhập (vitri.js, live.js), menu "Nón xe", "Pose này thấy N tag" (/api/live/thay)."""
import json
import math
import unittest

import app as webapp
import quyen_thu
import tag_predict
import test_ctl_js as cj
import test_js_dom as dom
from test_theme import Mirror, khoi_sang, khoi_toi_chon, khoi_toi_media
import re


class TestApi(unittest.TestCase):
    def setUp(self):
        self.addCleanup(setattr, webapp, "PREDICTOR", webapp.PREDICTOR)
        self.cli = quyen_thu.may()

    def get(self, q):
        return self.cli.get("/api/live/thay?" + q)

    def test_dem_tag_thay_theo_pose(self):
        class Cfg:
            filters = {"conf_ref_mm": 30, "conf_ref_deg": 2}
        p = webapp.PREDICTOR = tag_predict.TagPredictor()
        p._loaded, p._cfg = True, Cfg()
        goi = []
        p._predict = lambda cfg, K, r: goi.append(r) or (([4, 5], .012, .5) if r[2] > 1 else ([], float("inf"), float("inf")))
        j = self.get("x_mm=100&y_mm=-250&th_deg=90").get_json()
        self.assertEqual((j["ok"], j["ids"], j["du_tin_cay"]), (True, [4, 5], True))
        self.assertEqual([round(v, 4) for v in goi[0]], [.1, -.25, round(math.pi / 2, 4)])
        j = self.get("x_mm=100&y_mm=-250&th_deg=0").get_json()            # đổi hướng: tính lại ngay, không lấy số cũ
        self.assertEqual((j["ok"], j["ids"], j["sig_mm"]), (True, [], None))
        self.assertIsNone(p._last)                                       # không đụng nhớ đệm của xe thật

    def test_khong_tinh_duoc_va_tham_so_sai(self):
        p = webapp.PREDICTOR = tag_predict.TagPredictor()
        p._loaded = True
        self.assertEqual(self.get("x_mm=0&y_mm=0&th_deg=0").get_json(), {"ok": False})
        for q in ("", "x_mm=0&y_mm=0", "x_mm=a&y_mm=0&th_deg=0", "x_mm=nan&y_mm=0&th_deg=0", "x_mm=inf&y_mm=0&th_deg=0"):
            self.assertEqual(self.get(q).status_code, 400, q)


@unittest.skipIf(dom.MiniRacer is None, "khong co py_mini_racer")
class TestNonPose(cj.CtlBase):
    def setUp(self):
        super().setUp()
        for f in ("quet_sua.js", "vitri.js", "lotrinh_ve.js"):
            self.c.eval(dom._doc("static", f))
        self.c.eval(r"""
          CTL_ON.khung = { x_min_mm: -1510, x_max_mm: 1355, y_min_mm: -1000, y_max_mm: 1200 };
          liveCam = { x_m: 0.2, y_m: 0, yaw_deg: 0, fov_x_deg: 60 };
          __unlock(); ctlOnLive({ ctl: CTL_ON, sta: { mode: "DONE", age_s: 0 } }); setPanel("ctl", false);
          var __hen = [], __huy = []; setTimeout = function (f) { __hen.push(f); return __hen.length; };
          clearTimeout = function (n) { __hen[n - 1] = null; };
          var __thay = { ok: true, ids: [4, 5] }, __url = [];
          var __f0 = fetch; fetch = function (u, o) { if (u.indexOf("/api/live/thay") !== 0) return __f0(u, o);
            __url.push(u); var tl = __thay; return Promise.resolve({ json: function () { return Promise.resolve(tl); } }); };
          function __chay() { var h = __hen; __hen = []; h.forEach(function (f) { if (f) f(); }); }
          function __go(id, v) { var e = $(id); e.value = v; e.fire("input", {}); }
          function __mo() { if (!vttMo) __click("ctl-pose"); if (vttCach !== "map") __click("ctl-pose-chon"); }
          function __nhap(x, y, t) { __mo(); vttDien("", "", "", "tay"); __go("ctl-px", x); __go("ctl-py", y); __go("ctl-pth", t); }
          // các nón vừa vẽ: [kiểu, x, y, θ°]; khung xe: số lần gọi xeDuong ngoài xe thật
          function __non() { var o = [], g = drawCamCone; drawCamCone = function (p, k) {
              o.push([k, Math.round(p.x_mm), Math.round(p.y_mm), Math.round(p.th_mrad * .18 / Math.PI)]); };
            draw(); drawCamCone = g; return o.filter(function (x) { return x[0] === "pose"; }); }
        """)

    def non(self):
        return self.j("__non()")

    def chu(self):
        self.c.eval("__chay()")
        for _ in range(5):
            self.c.eval("1")
        return self.j('$("ctl-pose-thay").textContent')

    # ------------------------------------------------------------------ hiện / cập nhật
    def test_hien_va_di_theo_x_y_theta(self):
        self.assertEqual(self.non(), [])
        self.c.eval('__mo(); __go("ctl-px", "100"); __go("ctl-py", "-200");')
        self.assertEqual(self.non(), [])                                   # chưa có θ
        self.c.eval('__go("ctl-pth", "90");')
        self.assertEqual(self.non(), [["pose", 100, -200, 90]])
        for o, v, muon in (("ctl-px", "300", [300, -200, 90]), ("ctl-py", "50", [300, 50, 90]), ("ctl-pth", "-45", [300, 50, -45])):
            self.c.eval('__go("%s", "%s");' % (o, v))
            self.assertEqual(self.non(), [["pose"] + muon])
        self.assertEqual(self.j("__cmds()"), [])

    def test_moi_nguon_dien_deu_hien(self):
        self.c.eval('__mo(); var p = mmToCanvas(115, 125); chuotXuong({ offsetX: p[0], offsetY: p[1], button: 0, detail: 1 });')
        self.assertEqual(self.non(), [["pose", 115, 125, 0]])
        self.c.eval('$("ctl-pose-goc").value = "180"; $("ctl-pose-goc").fire("change", {});')
        self.assertEqual(self.non(), [["pose", 115, 125, 180]])
        self.c.eval('__click("ctl-pose-cam"); vttCamDen({ camera: { x_mm: 1, y_mm: 2, yaw_deg: 3 } });')
        self.assertEqual(self.non(), [["pose", 1, 2, 3]])
        self.c.eval('vttDo = { x_mm: 4, y_mm: 5, th_deg: 6, gio: "", tep: "" }; __click("ctl-pose-do");')
        self.assertEqual(self.non(), [["pose", 4, 5, 6]])
        self.assertEqual(self.j("__cmds()"), [])

    def test_cung_hinh_hoc_voi_non_that(self):
        ve = ("(function () { var o = [], d = []; ctx.beginPath = function () { o = []; }; ctx.moveTo = ctx.lineTo = function (a, b) {"
              " var q = canvasToMm(a, b); o.push([Math.round(q[0]), Math.round(q[1])]); };"
              " drawCamCone({ x_mm: 100, y_mm: 50, th_mrad: 500 }, '%s'); return o; })()")
        self.assertEqual(self.j(ve % "that"), self.j(ve % "pose"))
        self.assertEqual(len(self.j(ve % "pose")) > 2, True)

    def test_khung_xe_xoay_dung_huong(self):
        r = self.j("(function () { var r = [], n = 0, g = xeDuong; xeDuong = function () { n++; g(); }; ctx.rotate = function (a) { r.push(a); };"
                   " drawNonPose({ x_mm: 0, y_mm: 0, th_deg: 90 }); xeDuong = g; return [r, n]; })()")
        self.assertEqual((round(r[0][0], 4), r[1]), (round(-math.pi / 2, 4), 1))

    # ------------------------------------------------------------------ tắt
    def test_xoa_hoac_go_sai_thi_tat_go_lai_thi_hien(self):
        for o, sai in (("ctl-px", ""), ("ctl-py", "-"), ("ctl-pth", ""), ("ctl-pth", "181")):
            self.c.eval('__nhap("0", "0", "0"); __go("%s", "%s");' % (o, sai))
            self.assertEqual(self.non(), [], (o, sai))
            self.c.eval('__go("%s", "10");' % o)
            self.assertEqual(len(self.non()), 1)

    def test_gui_huy_doi_the_doi_ban_do_thi_tat(self):
        nap = ('fetchJson = function () { return Promise.resolve(JSON.parse(JSON.stringify(__MAP))); };'
               ' loadMap("%s").catch(function () {});')
        for js, con in (('__click("ctl-pose");', 0), ('vttT0 = 0; __click("ctl-pose-chon");', 0),
                        ('setPanel("show", false);', 0), (nap % "khac.json", 0), (nap % "khac.json", 1),
                        ('setPanel("", false);', 1)):
            self.c.eval('setPanel("ctl", false); __nhap("0", "0", "0");')
            self.assertEqual(len(self.non()), 1, js)
            self.assertEqual(self.chu(), "Pose này thấy 2 tag: 4, 5")
            self.c.eval(js)
            for _ in range(10):
                self.c.eval("1")
            self.assertEqual(len(self.non()), con, js)
            if not con:
                self.assertEqual(self.chu(), "Pose này thấy: –", js)
        self.assertEqual(self.j("__cmds()"), ["pose"])                     # chỉ lần bấm lại nút cam

    # ------------------------------------------------------------------ tag thấy được
    def test_dem_tag_va_to_vong(self):
        self.c.eval('__nhap("100", "-200", "90");')
        self.assertEqual(self.j('$("ctl-pose-thay").textContent'), "Pose này thấy: –")
        self.assertEqual(self.chu(), "Pose này thấy 2 tag: 4, 5")
        self.assertEqual(self.j("__url"), ["/api/live/thay?x_mm=100&y_mm=-200&th_deg=90"])    # gõ ba ô: hỏi một lần
        vong = ("(function () { var o = null, g = veVongTag; veVongTag = function (ids, l, mau, nen) { if (nen) o = [ids, mau]; }; draw(); veVongTag = g; return o; })()")
        self.assertEqual(self.j(vong), [[4, 5], self.j("TH.conePoseEdge")])
        self.assertNotIn(self.j("TH.conePoseEdge"), self.j("[TH.predOk, TH.pred]"))
        self.c.eval('__go("ctl-pth", "0"); __thay = { ok: true, ids: [] };')
        self.assertIsNone(self.j(vong))                                    # số của pose cũ bỏ ngay
        self.assertEqual(self.chu(), "Pose này thấy 0 tag")
        self.c.eval('__go("ctl-pth", "5"); __thay = { ok: false };')
        self.assertIn("Chưa tính được", self.chu())

    def test_tra_loi_tre_cua_pose_cu_bi_bo(self):
        self.c.eval('__nhap("0", "0", "0"); __chay(); __thay = { ok: true, ids: [9] }; __go("ctl-pth", "10");')
        for _ in range(5):
            self.c.eval("1")
        self.assertIsNone(self.j("vttTag"))
        self.assertEqual(self.chu(), "Pose này thấy 1 tag: 9")

    def test_tat_tag_du_doan(self):
        self.c.eval('showPredict = false; __nhap("0", "0", "0");')
        self.assertEqual((self.chu(), self.j("__url")), ("Pose này thấy: –", []))
        self.assertEqual(len(self.non()), 1)                               # nón vẫn vẽ
        self.c.eval('showPredict = true; vttTagHoi();')
        self.assertEqual(self.chu(), "Pose này thấy 2 tag: 4, 5")

    # ------------------------------------------------------------------ menu "Nón xe"
    def dat(self, i, v):
        bat = isinstance(v, bool)
        self.c.eval('var e = $("%s"); e.%s = %s; e.fire("%s", {});' % (i, "checked" if bat else "value", json.dumps(v),
                    "change" if bat or i.endswith("net") else "input"))

    def kieu(self, k):
        """[nền, α nền, viền, dày, nét] thật sự đưa vào canvas"""
        return self.j("(function () { var r = [], d = []; ctx.setLineDash = function (x) { d = x; }; ctx.fill = function () { r.push(ctx.fillStyle, ctx.globalAlpha); };"
                      " ctx.stroke = function () { r.push(ctx.strokeStyle, ctx.lineWidth, d); }; drawCamCone({ x_mm: 0, y_mm: 0, th_mrad: 0 }, '%s'); return r; })()" % k)

    def test_mac_dinh_non_that_nhu_cu_non_pose_khac_mau_net_dut(self):
        t = self.kieu("that")
        goc = self.j("themeParseColor(TH.cone)")
        self.assertEqual((t[0], t[1], t[2:]), (self.j("themeHex(TH.cone)"), goc[3], [self.j("TH.coneEdge"), 1, []]))
        p = self.kieu("pose")
        self.assertEqual(p[2], self.j("TH.conePoseEdge"))
        self.assertTrue(p[4])
        self.assertNotEqual(p[0], t[0])

    def test_luu_khoi_phuc_va_doc_lap(self):
        truoc = self.kieu("that")
        for i, v in (("mau", "#112233"), ("alpha", "50"), ("net", "cham")):
            self.dat("non-pose-" + i, v)
        self.assertEqual(self.kieu("that"), truoc)
        self.assertEqual(self.kieu("pose")[:3], ["#112233", .5, "#112233"])
        self.dat("non-that-hien", False)
        muon = self.j("NON")
        self.c.eval("NON.that = { hien: true, mau: '', alpha: null, net: 'lien' }; NON.pose = { hien: true, mau: '', alpha: null, net: 'dut' }; nonGan();")
        self.assertEqual(self.j("NON"), muon)
        self.assertEqual(self.j('[$("non-that-hien").checked, $("non-pose-alpha").value, $("non-pose-net").value]'), [False, "50", "cham"])

    def test_bat_tat(self):
        self.c.eval('__nhap("0", "0", "0"); NON.pose.hien = false;')
        self.assertEqual(self.non(), [])
        self.c.eval('NON.pose.hien = true; showCone = false;')
        self.assertEqual(self.non(), [])

    def test_mau_xem_truoc(self):
        self.c.eval('setPanel("show", false);')
        self.assertEqual(self.non(), [])
        self.c.eval('$("non-kieu").hidden = true; __click("non-gear");')
        self.assertEqual(self.non(), [["pose", -135, 125, 0]])               # giữa bản đồ, ô (5, 4)
        self.dat("non-that-alpha", "40")
        self.assertEqual(self.non(), [])                                     # nón thật đang hiện sẵn
        self.dat("non-pose-alpha", "40")
        self.assertEqual(len(self.non()), 1)
        self.c.eval('setPanel("ctl", false);')
        self.assertEqual(self.non(), [])
        self.c.eval('__nhap("100", "-200", "90"); setPanel("show", false);')
        self.assertEqual(self.non(), [])
        self.dat("non-pose-alpha", "30")
        self.assertEqual(self.non(), [["pose", 100, -200, 90]])              # pose nhập gần nhất


class TestMau(unittest.TestCase):
    def test_tuong_phan(self):
        m = Mirror()
        for khoi in (khoi_sang(), khoi_toi_media(), khoi_toi_chon()):
            t = dict(re.findall(r"(--[\w-]+):\s*([^;]+);", khoi))
            nen = m.parse(t["--bg"])
            vien = m.blend(t["--live-cone-pose-edge"], t["--bg"])
            self.assertGreaterEqual(m.contrast(vien, nen), 4.5)
            for k in ("--live-cone-edge", "--map-pick", "--map-o-sang", "--warn"):
                b = m.parse(t[k])
                self.assertGreater(sum((x - y) ** 2 for x, y in zip(vien[:3], b[:3])) ** .5, 60, k)


if __name__ == "__main__":
    unittest.main()
