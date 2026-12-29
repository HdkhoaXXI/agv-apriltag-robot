# -*- coding: utf-8 -*-
"""Quyền điều khiển phía trang (`quyen_id.js`, `quyen.js`) trong V8 với DOM giả, cùng ctl.js / quet.js / phong.js thật."""
import json
import unittest

import test_js_dom as dom
import test_phong_js as goc

NGUOI = {"ma": "abcd1234", "ten": "Laptop", "ip": "100.64.0.1", "tu_luc": 1}
XEM = {"nguoi_lai": NGUOI, "la_toi": False, "duoc_phep": True, "toi": "", "tu_choi_boi": "", "so_cho": 0}
LAI = dict(XEM, la_toi=True, lan="L1", yeu_cau=[])


def yc(i, ip, so, ten="Máy B"):
    return {"id": i, "ten": ten, "ip": ip, "so": so, "cho_s": 1}


@unittest.skipIf(dom.MiniRacer is None, "khong co py_mini_racer (pip install mini-racer) – JS CHUA KIEM")
class Base(goc.Base):
    ctl = None                                       # ctl.js THẬT

    def setUp(self):
        super().setUp()
        # bộ chọn các thẻ thật của trang
        self.c.eval('var __qsa0 = document.querySelectorAll; document.querySelectorAll = function (s) {'
                    ' return s === ".drawer .panel" ? __panels : __qsa0.call(document, s); };')
        self.c.eval(dom._doc("static", "quyen.js"))
        self.c.eval("ctlOnLive({ ctl: { bat: true, duoc_phep: true, khoa: false, o: { x0_mm: -1510, y0_mm: -1000,"
                    " cell_mm: 250, i: [1, 9], j: [1, 6], o_lap: [[6, 4], [8, 4]] } }, sta: { mode: 'IDLE', age_s: 0 } });"
                    " __req.length = 0;")

    def nhan(self, q):
        self.c.eval("quyenNhan(%s); 0" % json.dumps(q))

    def lai(self, **kw):
        """Đang lái, đã qua lần tự tải lại trang."""
        self.c.eval("__SS['agvmap.lan'] = 'L1';")
        self.nhan(dict(LAI, **kw))

    def el(self, i, tt):
        return self.j('__el("%s").%s' % (i, tt))

    def hien(self):
        return [i for i in ("quyen-xin", "quyen-thoi", "quyen-nha") if not self.el(i, "hidden")]

    def gui(self):
        return [(u, t) for u, t in self.j("__req") if t is not None and "heartbeat" not in u]


class TestThanh(Base):
    def test_chu_va_nut_theo_trang_thai(self):
        for q, chu, nut in (
                (XEM, "Đang xem · Laptop đang điều khiển", ["quyen-xin"]),
                (dict(XEM, nguoi_lai=None), "Đang xem · chưa ai điều khiển", ["quyen-xin"]),
                (dict(XEM, toi="cho"), "Đang chờ Laptop trả lời", ["quyen-thoi"]),
                (dict(XEM, toi="tu_choi", tu_choi_boi="Laptop"), "Laptop đã từ chối yêu cầu", ["quyen-xin"]),
                (dict(XEM, duoc_phep=False), "Đang xem · máy này chỉ được xem", [])):
            self.nhan(q)
            self.assertEqual((self.el("quyen-chu", "textContent"), self.hien()), (chu, nut))
        self.lai()
        self.assertEqual((self.el("quyen-chu", "textContent"), self.hien()), ("Bạn đang điều khiển", ["quyen-nha"]))

    def test_xin_kem_ten_may(self):
        self.nhan(XEM)
        self.c.eval('__LS["agvmap.ten_may"] = "Điện thoại"; __el("quyen-xin").fire("click", {}); 0')
        u, than = self.gui()[0]
        self.assertEqual((u, than["ten"], than["cid"]), ("/api/quyen/xin", "Điện thoại", self.j("ctlCid")))
        self.assertTrue(than["trang"])

    def test_day_yeu_cau_cho_va_bam_cap_tu_choi(self):
        self.lai(yeu_cau=[yc(5, "100.64.0.2", 1), yc(6, "100.64.0.2", 2), yc(7, "100.64.0.3", 1, "100.64.0.3")])
        self.assertEqual(self.j('__el("quyen-ds").children.map(function (l) { return l.children[0].textContent; })'),
                         ["Máy B (100.64.0.2) #1", "Máy B (100.64.0.2) #2", "100.64.0.3 #1"])
        cu = 'var __li = __el("quyen-ds").children[1]; '
        self.c.eval(cu)
        self.lai(yeu_cau=[dict(yc(5, "100.64.0.2", 1), cho_s=9), yc(6, "100.64.0.2", 2),
                          yc(7, "100.64.0.3", 1, "100.64.0.3")])
        self.assertTrue(self.j('__li === __el("quyen-ds").children[1]'))      # chỉ thời gian chờ đổi: không dựng lại
        self.c.eval('__li.children[1].fire("click", {}); __li.children[2].fire("click", {}); 0')
        self.assertEqual([(u, t["id"], t["cap"]) for u, t in self.gui()],
                         [("/api/quyen/tra_loi", 6, True), ("/api/quyen/tra_loi", 6, False)])
        self.lai()
        self.assertTrue(self.el("quyen-ds", "hidden"))

    def test_nha_quyen_hoi_lai_khi_dang_chay(self):
        self.lai()
        self.c.eval('__el("quyen-nha").fire("click", {}); 0')
        self.assertEqual([u for u, _ in self.gui()], ["/api/quyen/nha"])
        self.lai()
        self.c.eval('__req.length = 0; ctlInfo.theo_doi = true; __el("quyen-nha").fire("click", {}); 0')
        self.assertEqual((self.gui(), self.j("__nut()")), ([], ["Nhả quyền", "Huỷ"]))
        self.c.eval("__bam(1); 0")
        self.assertEqual(self.gui(), [])
        self.c.eval('__el("quyen-nha").fire("click", {}); __bam(0); 0')
        self.assertEqual([u for u, _ in self.gui()], ["/api/quyen/nha"])


class TestKhoaUi(Base):
    def inert(self):
        return self.j("__panels.filter(function (p) { return p.inert; }).map(function (p) { return p.dataset.panel; })")

    def test_may_xem_khoa_the_dieu_khien_tru_pause_stop(self):
        self.nhan(XEM)
        self.assertEqual(self.inert(), ["map", "draw", "tag", "ctl"])
        self.c.eval("ctlRender();")
        self.assertEqual([self.el(i, "disabled") for i in ("noi-pause", "noi-stop")], [False, False])
        self.assertEqual([self.el(i, "textContent") for i in ("ctl-run-ly", "ctl-tiep-ly")],
                         ["Khoá: chưa có quyền điều khiển"] * 2)
        self.c.eval('__el("noi-pause").fire("click", {}); __el("noi-stop").fire("click", {}); 0')
        self.assertEqual([u for u, _ in self.gui()], ["/api/ctl/pause", "/api/ctl/stop"])
        self.lai()
        self.assertEqual(self.inert(), [])

    def test_mat_quyen_thi_thoi_moi_thao_tac_dang_do(self):
        self.lai()
        self.c.eval('ctlPickSet(true); hoiMo("x", [["a", 1]], "xn");')
        self.nhan(XEM)
        self.assertEqual(self.j('[ctlPicking, __el("hoi-hop").hidden]'), [False, True])

    def test_may_xem_khong_sua_duoc_hinh_tren_ban_do(self):
        self.c.eval(dom.CHUOT_GIA + " shapes = [shapeNorm({ type: 'rect', points: [[0, 0], [400, 400]] })]; obSig = JSON.stringify(shapes);")
        keo = "__keo([200, 200], [600, 200]); 0"
        self.nhan(XEM)
        self.c.eval(keo + '; selectedIdx = 0; document.fire("keydown", { key: "Delete" }); 0')
        self.assertEqual((self.j("shapes[0] && shapes[0].points[0]"), self.gui()), ([0, 0], []))
        self.lai()
        self.c.eval(keo)
        self.assertEqual(self.j("shapes[0].points[0]"), [400, 0])

    def test_che_do_quet_khong_mo_khoa_cho_may_xem(self):
        """qKhoaUi chạy mỗi 2 s: không được gỡ khoá của máy đang xem."""
        self.nhan(XEM)
        self.c.eval(dom._doc("static", "quet.js"))
        self.c.eval("qKhoaUi(false);")
        self.assertEqual(self.inert(), ["map", "draw", "tag", "ctl"])
        self.lai()
        self.c.eval("qKhoaUi(false);")
        self.assertEqual(self.inert(), [])


class TestTaiLai(Base):
    def test_moi_lan_cap_tai_lai_dung_mot_lan(self):
        self.nhan(XEM)
        self.assertEqual(self.j("location.__n"), 0)
        self.nhan(LAI)
        self.assertEqual(self.j("location.__n"), 1)
        for _ in range(3):                                       # trang mới (sessionStorage còn): thôi
            self.nhan(LAI)
        self.assertEqual(self.j("location.__n"), 1)
        self.nhan(XEM)
        self.nhan(dict(LAI, lan="L2"))                           # lần cấp khác: tải lại một lần nữa
        self.assertEqual(self.j("location.__n"), 2)

    def test_khong_co_sessionStorage_thi_khong_tai_lai_vo_han(self):
        self.c.eval("sessionStorage.setItem = function () { throw new Error('SecurityError'); };")
        self.nhan(LAI)
        self.assertEqual((self.j("location.__n"), self.el("quyen-chu", "textContent")), (0, "Bạn đang điều khiển"))

    def test_nhip_song_chi_khi_dang_giu(self):
        nhip = "quyenNhipCuoi = 0; __req.length = 0; quyenNhip(); __url()"
        self.nhan(XEM)
        self.assertEqual(self.j("(function () { %s; return __url(); })()" % nhip.rsplit(";", 1)[0]), [])
        self.lai()
        self.assertEqual(self.j("(function () { %s; return __url(); })()" % nhip.rsplit(";", 1)[0]), ["/api/ctl/heartbeat"])

    def test_tab_an_nhip_song_theo_khung_live(self):
        """Tab ẩn (đang xem AGV Live): hẹn giờ của trình duyệt coi như ngừng hẳn, chỉ còn khung live 5 Hz đẩy nhịp."""
        self.lai()
        cach = self.j("""(function () { var t = 1e12, goc = Date.now, g = [], cu = null; Date.now = function () { return t; };
          quyenNhipCuoi = 0;
          for (var i = 0; i < 1500; i++, t += 200) { __req.length = 0; quyenNhan(%s);
            if (__url().indexOf("/api/ctl/heartbeat") >= 0) { if (cu !== null) g.push(t - cu); cu = t; } }
          Date.now = goc; return g; })()""" % json.dumps(LAI))
        self.assertGreater(len(cach), 250)                       # 5 phút
        self.assertLessEqual(max(cach), 1000)                    # hạn mất nhịp là 3000 ms

    def test_cid_giu_qua_f5(self):
        self.assertEqual(self.j("__SS['agvmap.cid']"), self.j("ctlCid"))
        self.assertRegex(self.j("ctlCid"), r"^w[0-9a-f]{24}$")
        self.assertIn("/static/quyen_id.js", dom.HTML.split("</head>")[0])

    def test_dong_trang_bao_may_chu(self):
        self.c.eval("var __gui = []; Blob = function (a) { this.t = a[0]; };"
                    " navigator = { sendBeacon: function (u, b) { __gui.push([u, JSON.parse(b.t)]); } };")
        self.c.eval('window.fire("pagehide", {}); 0')
        self.assertEqual(self.j("__gui"), [["/api/quyen/roi", {"cid": self.j("ctlCid"), "trang": self.j("quyenTrang")}]])


@unittest.skipIf(dom.MiniRacer is None, "khong co py_mini_racer (pip install mini-racer) – JS CHUA KIEM")
class TestNhanDoiTab(unittest.TestCase):
    """"Nhân đôi tab" chép cả sessionStorage: hai tab không được chung một cid."""
    MOI = """
    var __n = 0, __gui = [], __kenh, __SS = { "agvmap.cid": "wcu", "agvmap.giu": "1", "agvmap.lan": "L1" };
    var sessionStorage = { getItem: function (k) { return k in __SS ? __SS[k] : null; },
      setItem: function (k, v) { __SS[k] = v; }, removeItem: function (k) { delete __SS[k]; } };
    var localStorage = { getItem: function () { return null; } }, location = { reload: function () { __n++; } };
    var window = { addEventListener: function () {} };
    function fetch() { return Promise.resolve({}); } function setInterval() {}
    function BroadcastChannel(t) { __kenh = this; this.postMessage = function (d) { __gui.push(d); }; }
    """

    def setUp(self):
        self.c = dom.MiniRacer()
        self.c.eval(self.MOI + dom._doc("static", "quyen_id.js"))

    def j(self, e):
        return json.loads(self.c.eval("JSON.stringify(%s)" % e))

    def test_tab_moi_nhan_tra_loi_thi_lay_ma_khac(self):
        trang = self.j("quyenTrang")
        self.assertEqual(self.j("__gui"), [{"hoi": True, "cid": "wcu", "trang": trang}])
        self.c.eval('__kenh.onmessage({ data: { cid: "wcu", trang: "khac", toi: quyenTrang } }); 0')
        self.assertEqual(self.j("[__n, __SS['agvmap.cid'] !== 'wcu', '' + __SS['agvmap.giu']]"), [1, True, "undefined"])

    def test_tab_cu_tra_loi_va_giu_ma(self):
        self.c.eval('__gui = []; __kenh.onmessage({ data: { hoi: true, cid: "wcu", trang: "moi" } });'
                    ' __kenh.onmessage({ data: { hoi: true, cid: "wkhac", trang: "x" } }); 0')
        self.assertEqual(self.j("__gui.map(function (d) { return d.toi; })"), ["moi"])
        self.assertEqual(self.j("[__n, __SS['agvmap.cid']]"), [0, "wcu"])


if __name__ == "__main__":
    unittest.main()
