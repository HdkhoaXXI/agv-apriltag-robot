# -*- coding: utf-8 -*-
"""Nhấn giữ để lái tay (thử nghiệm, 30/12/2026): lớp máy chủ, API, trang, bố cục. ESP luôn là giả.

ESP giả ở đây theo đúng luật của ``jog_core.h``: mã đã chết trả NAK END, 300 ms không có nhịp thì tự ngắt."""
import json
import os
import sys
import threading
import time
import unittest

import app as webapp
import esp_ctl
import giu_lai
import test_ctl_js as cj
import test_js_dom as dom
import test_quyen_lai as ql
import ui_trang
from test_thoat_bien import THAT

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "tools", "uitest"))
import bocuc  # noqa: E402


class EspGia:
    """client giả: nhớ (lúc, lệnh, hướng, mã), xử lý như jog_core.h."""

    def __init__(self, clock):
        self.clock, self.ds, self.chet, self.dang, self.t, self.nak, self.im, self.tre = clock, [], set(), None, 0, "", False, 0
        self.lk = threading.Lock()

    def command(self, ten, huong, ma, han_s=None):
        assert ten == "JOG" and esp_ctl._args_ok(ten, (huong, ma)), (ten, huong, ma)
        if self.tre:
            time.sleep(self.tre)
        with self.lk:
            now = self.clock()
            self.ds.append((now, huong, ma))
            kq = {"ok": True, "ma_loi": "", "info": "", "seq": 1, "da_gui": True}
            if self.im:
                return dict(kq, ok=False, ma_loi="TIMEOUT")
            if huong == "0":
                self.chet.add(ma)
                if self.dang == ma:
                    self.dang = None
                return kq
            if self.dang is not None and now - self.t > .3:
                self.chet.add(self.dang)
                self.dang = None
            if self.nak or ma in self.chet:
                self.chet.add(ma)
                self.dang = None
                return dict(kq, ok=False, ma_loi=self.nak or "END")
            if self.dang not in (None, ma):
                self.chet.add(self.dang)
            self.dang, self.t = ma, now
            return kq


class TestLop(unittest.TestCase):
    def setUp(self):
        self.t = 100.0
        self.e = EspGia(lambda: self.t)
        self.cam, self.quyen, self.nk = ("", ""), True, []
        self.g = giu_lai.GiuLai(self.e, lambda cid, noi: self.cam, con_quyen=lambda cid: self.quyen, ket_xe=lambda: {"ket": "BOUNDS"},
                                ghi=lambda c, x: self.nk.append(c), clock=lambda: self.t)
        self.g._canh = lambda: None                                   # test tự gọi xet()

    def lenh(self):
        return [h for _, h, _ in self.e.ds]

    def test_moi_nhip_dung_mot_khung_cung_ma(self):
        for n in range(1, 6):
            self.assertTrue(self.g.nhip("a", 10, n, "F")["ok"])
            self.t += .1
        self.assertEqual(self.lenh(), ["F"] * 5)
        self.assertEqual(len({m for _, _, m in self.e.ds}), 1)
        self.g.tha("a", 10)
        self.assertEqual(self.lenh()[-1], "0")
        self.assertIsNone(self.e.dang)

    def test_nhip_muon_dao_thu_tu_trung(self):
        for n in (1, 3):
            self.g.nhip("a", 10, n, "F")
        for n in (2, 3, 1):
            self.assertTrue(self.g.nhip("a", 10, n, "F").get("bo"))
        self.assertEqual(self.lenh(), ["F", "F"])
        self.g.tha("a", 10)
        for lan in (10, 9, 3):                                        # sau khi thả: mọi nhịp cũ đều bị bỏ, không khung nào đi
            self.assertEqual(self.g.nhip("a", lan, 50, "F")["ma_loi"], "HET")
        self.assertEqual(self.lenh(), ["F", "F", "0"])
        self.g.tha("a", 12)                                           # tin thả tới TRƯỚC nhịp đầu
        self.assertEqual(self.g.nhip("a", 12, 1, "F")["ma_loi"], "HET")
        self.assertTrue(self.g.nhip("a", 13, 1, "B")["ok"])
        self.g.tha("a", 12)                                           # tin thả cũ không dừng lần giữ mới
        self.assertEqual(self.g.dang(), "B")

    def test_mat_nhip_o_moi_thoi_diem(self):
        for k in range(1, 12):
            lan = 100 + k
            for n in range(1, k + 1):
                self.g.nhip("a", lan, n, "L")
                self.t += .1
                self.g.xet()
                self.assertEqual(self.g.dang(), "L")
            self.t += .19
            self.g.xet()
            self.assertEqual(self.g.dang(), "L")                      # 290 ms: còn sống
            self.t += .02
            self.g.xet()
            self.assertIsNone(self.g.dang())
            self.assertEqual(self.lenh()[-1], "0")
            self.assertEqual(self.g.nhip("a", lan, 99, "L")["ma_loi"], "HET")

    def test_hai_noi_hai_nut_doi_huong(self):
        self.g.nhip("a", 10, 1, "F")
        self.assertEqual(self.g.nhip("b", 10, 1, "B")["ma_loi"], "BAN")
        self.assertEqual(self.g.nhip("a", 10, 2, "B")["ma_loi"], "RANGE")       # cùng lần giữ, khác hướng
        self.assertTrue(self.g.nhip("a", 11, 1, "B")["ok"])                     # nút mới tới trước tin thả nút cũ
        self.assertEqual(self.lenh(), ["F", "0", "B"])
        self.assertEqual(self.g.nhip("a", 10, 9, "F")["ma_loi"], "HET")
        self.assertEqual(self.g.dang(), "B")

    def test_xe_tu_choi_thi_het_lan_giu(self):
        self.g.nhip("a", 10, 1, "F")
        self.e.nak = "TOF"
        r = self.g.nhip("a", 10, 2, "F")
        self.assertEqual((r["ok"], r["info"]), (False, "ToF thấy vật phía trước"))
        self.e.nak = ""
        self.assertEqual(self.g.nhip("a", 10, 3, "F")["ma_loi"], "HET")          # hết vật cũng phải thả ra nhấn lại
        self.assertEqual(len(self.e.ds), 2)
        self.e.chet.add(self.g._id + 1)                                         # xe đã tự kết thúc: nói lý do của xe
        self.assertEqual(self.g.nhip("a", 11, 1, "F")["info"], "tới biên")

    def test_mat_ack_van_giu_va_mat_quyen_giua_chung(self):
        self.e.im = True
        self.assertTrue(self.g.nhip("a", 10, 1, "F")["ok"])
        self.assertEqual(self.g.dang(), "F")
        self.quyen = False
        self.assertEqual(self.g.nhip("a", 10, 2, "F")["ma_loi"], "HET")
        self.assertIsNone(self.g.dang())
        self.assertEqual(self.lenh().count("F"), 1)

    def test_dieu_kien_va_ma_khac_nhau(self):
        self.cam = ("STATE", "xe đang RUN")
        self.assertEqual(self.g.nhip("a", 10, 1, "F")["info"], "xe đang RUN")
        self.cam = ("", "")
        self.assertEqual(self.g.nhip("a", 10, 2, "F")["ma_loi"], "HET")
        self.assertEqual(self.e.ds, [])
        self.g._id = 65534
        for lan in (11, 12, 13):
            self.g.nhip("a", lan, 1, "F")
            self.g.tha("a", lan)
        self.assertEqual([m for _, h, m in self.e.ds if h == "F"], [65535, 1, 2])


class TestApi(ql.Base):
    def setUp(self):
        super().setUp()
        self.addCleanup(setattr, webapp, "khung_dung", webapp.khung_dung)
        webapp.khung_dung = lambda: THAT
        self.route.chi_mo_phong = lambda khung=None: ""
        self.watch.giu = None
        self.a.quyen("xin")
        self.frame("EVT", 1, "CAP", "JOG", 300)
        self.sta()
        self.lan = 0

    def tearDown(self):
        self.assertLessEqual(set(self.link.names()), {"JOG", "STOP", "PAUSE"})

    def sta(self, mode="IDLE", loc=2):
        self.state.apply({"kind": "STA", "mode": mode, "loc": loc})

    def nhip(self, tab=None, lan=None, n=1, huong="F"):
        if lan is None:
            self.lan += 1
            lan = self.lan
        return (tab or self.a).goi("/api/ctl/giu", lan=lan, n=n, huong=huong)

    def khung(self):
        return [f[0] + ("" if len(f) < 3 else " " + f[2]) for f in self.link.frames()]

    def hoi(self, tab=None):
        return (tab or self.a).goi("/api/ctl/giu_hoi", xac_nhan=True).get_json()

    def test_hoi_mot_lan_sau_khi_mo_khoa(self):
        self.assertEqual(self.nhip().get_json()["ma_loi"], "CHUA_HOI")
        self.assertTrue(webapp.giu_info()["hoi"])
        self.assertTrue(self.hoi()["ok"])
        self.assertTrue(self.nhip().get_json()["ok"])
        self.assertTrue(self.nhip().get_json()["ok"])
        self.assertEqual(self.khung(), ["JOG F", "JOG 0", "JOG F"])
        self.a.goi("/api/ctl/stop")
        self.assertEqual(self.nhip().get_json()["ma_loi"], "KHOA")
        self.assertFalse(self.hoi()["ok"])
        self.a.goi("/api/ctl/unlock")
        self.assertEqual(self.nhip().get_json()["ma_loi"], "CHUA_HOI")

    def test_dieu_kien(self):
        self.hoi()
        for mode in ("RUN", "PAUSE", "READY", "FAULT"):
            self.sta(mode)
            self.assertEqual(self.nhip().get_json()["ma_loi"], "STATE", mode)
        self.sta("DONE")
        self.route.active = lambda: True
        self.assertEqual(self.nhip().get_json()["ma_loi"], "LO_TRINH")
        del self.route.active
        self.t += 5                                                   # $STA cũ
        self.assertEqual(self.nhip().get_json()["ma_loi"], "STATE")
        self.sta()
        for kw in ({"huong": "0"}, {"huong": "X"}, {"n": 0}, {"lan": "1"}, {"n": True}):
            self.assertEqual(self.nhip(**kw).status_code, 400, kw)
        self.assertEqual(self.khung(), [])
        self.frame("BOOT", 1, "1.8.5-quay", "NEW", "MAP")
        self.sta()
        self.assertEqual(self.nhip().get_json()["info"], "cần firmware 1.8.6-giu")
        self.assertEqual(self.khung(), [])

    def test_hai_tab_va_chuyen_quyen(self):
        self.hoi()
        self.assertEqual(self.nhip(self.b).status_code, 423)
        self.nhip(lan=50)
        self.b.goi("/api/ctl/giu_tha", lan=99)                        # tab khác không dừng / phá được lần giữ của a
        self.assertEqual(webapp._giu().dang(), "F")
        self.b.quyen("xin")
        self.a.quyen("tra_loi", id=self.q.xem("ca")["yeu_cau"][0]["id"], cap=True)
        self.assertIsNone(webapp._giu().dang())
        for _ in range(50):
            if self.khung()[-1] == "JOG 0":
                break
            time.sleep(.02)
        self.assertEqual(self.khung(), ["JOG F", "JOG 0"])
        self.assertEqual(self.nhip(lan=50, n=2).status_code, 423)
        self.assertEqual(self.nhip(self.b, lan=100).get_json()["ma_loi"], "CHUA_HOI")       # người mới phải tự xác nhận
        self.assertEqual(self.a.goi("/api/ctl/giu_tha", lan=50).status_code, 200)          # mất quyền vẫn gửi thả được

    def test_stop_pause_khi_dang_giu(self):
        for lenh in ("stop", "pause"):
            self.watch.khoa = False
            self.hoi()
            self.sta()
            lan = self.lan = self.lan + 1
            self.nhip(lan=lan)
            self.assertTrue(self.b.goi("/api/ctl/" + lenh).get_json()["ok"])               # nơi khác bấm cũng dừng
            n = len(self.khung())
            self.assertIn(self.nhip(lan=lan, n=2).get_json()["ma_loi"], ("HET", "KHOA"))
            self.assertEqual((len(self.khung()), self.khung()[-1]), (n, lenh.upper()))

    def test_lenh_khac_bi_chan_khi_dang_giu(self):
        self.hoi()
        self.nhip()
        for duong, than in (("goto", {"i": 5, "j": 4}), ("route", {"diem": [{"i": 5, "j": 4}]}), ("xoay_tay", {"goc": 90}), ("thoat", {"xac_nhan": True})):
            r = self.a.goi("/api/ctl/" + duong, **than)
            self.assertEqual((r.status_code, r.get_json()["ma_loi"]), (409, "DANG_GIU"), duong)

    def test_cham_can_thi_doi_pose_moi_va_khong_dung_lo_trinh(self):
        self.hoi()
        self.a.goi("/api/ctl/points", i=5, j=4)
        truoc = self.route.points()
        for why in ("BUMP", "STALL_L"):
            self.nhip()
            self.frame("EVT", 5, "PAUSE", why, 0)
            self.frame("EVT", 5, "JOG", why, "F", 120, 0)
            self.assertTrue(self.state.jog_doi_pose(), why)
            r = self.a.goi("/api/ctl/route", diem=[{"i": 5, "j": 4}])
            self.assertEqual((r.status_code, r.get_json()["ma_loi"]), (409, "DANG_GIU"))
            self.a.goi("/api/ctl/giu_tha", lan=self.lan)
            for duong, than in (("goto", {"i": 5, "j": 4}), ("route", {"diem": [{"i": 5, "j": 4}]}), ("tiep", {})):
                self.assertEqual(self.a.goi("/api/ctl/" + duong, **than).get_json()["ma_loi"], "CAN_POSE", duong)
            self.sta()
            self.assertTrue(self.nhip(huong="B").get_json()["ok"])    # lái tay ra thì được
            self.a.goi("/api/ctl/giu_tha", lan=self.lan)
            self.frame("EVT", 6, "JOG", "DIST", "B", 100, 0)
            self.assertTrue(self.state.jog_doi_pose())
            self.state.pose_xac_nhan()
            self.assertFalse(self.state.jog_doi_pose())
        self.nhip()
        self.a.goi("/api/ctl/giu_tha", lan=self.lan)
        self.frame("EVT", 7, "JOG", "OK", "F", 300, 0)
        self.assertFalse(self.state.jog_doi_pose())                   # thả nút bình thường: không đòi gì
        self.assertEqual(self.route.points(), truoc)


@unittest.skipIf(dom.MiniRacer is None, "khong co py_mini_racer – JS CHUA KIEM")
class TestTrang(cj.CtlBase):
    def setUp(self):
        super().setUp()
        self.c.eval("""var __t = 1e6, __iv = []; Date.now = function () { return __t; };
            setInterval = function (f) { __iv.push(f); return __iv.length; }; clearInterval = function (k) { __iv[k - 1] = null; };
            function __qua(ms) { for (var q = 0; q < ms; q += 100) { __t += 100; ctlLiveT = __t; __iv.slice().forEach(function (f) { if (f) f(); }); } }
            function __p(h, loai, ngon) { document.getElementById("giu-" + h).fire(loai, { button: 0, pointerId: ngon || 1, preventDefault: function () {} }); }""")
        self.c.eval(dom._doc("static", "giu.js"))
        self.c.eval('for (var h of "FBLR") Object.defineProperty(document.getElementById("giu-" + h), "offsetHeight", { value: 60, configurable: true, writable: true });')
        self.live()

    def live(self, mode="IDLE", khoa="false", **g):
        g = dict({"fw": True, "hoi": False, "dang": None, "pose": True, "ket": None, "can": False, "doi_pose": False}, **g)
        self.c.eval("ctlOnLive({ sta: { mode: '%s', age_s: 0.1 }, ctl: Object.assign({}, CTL_ON, { khoa: %s, giu: %s }) })" % (mode, khoa, json.dumps(g)))
        self.c.eval("giuRender()")

    def gui(self):
        return self.j("__posts.filter(p => /^giu/.test(p[0])).map(p => [p[0], p[1].huong || '', p[1].n || 0])")

    def chu(self):
        return self.j('document.getElementById("giu-chu").textContent')

    def mo(self):
        return self.j('["F","B","L","R"].map(h => !!document.getElementById("giu-" + h).disabled)')

    def test_giu_gui_nhip_tha_thi_dung(self):
        self.c.eval('__p("F", "pointerdown")')
        self.live("RUN")
        for _ in range(3):
            self.c.eval("__qua(100)")
        self.assertEqual(self.gui(), [["giu", "F", 1], ["giu", "F", 2], ["giu", "F", 3], ["giu", "F", 4]])
        self.assertIn("thả là dừng", self.chu())
        self.c.eval('__p("F", "pointerup")')
        self.c.eval("__qua(1000)")
        self.assertEqual(self.gui()[4:], [["giu_tha", "", 0]])
        lan = self.j("__posts.filter(p => /^giu/.test(p[0])).map(p => p[1].lan)")
        self.assertEqual(len(set(lan)), 1)
        self.c.eval('__p("B", "pointerdown")')                        # xe còn RUN vì đang giảm tốc: đổi hướng được ngay
        self.assertEqual(self.gui()[-1], ["giu", "B", 1])
        self.assertGreater(self.j("giuLan"), lan[0])

    def test_hai_ngon_tay(self):
        self.c.eval('__p("F", "pointerdown", 1); __p("L", "pointerdown", 2); __p("L", "pointerup", 2)')
        self.assertEqual(self.gui(), [["giu", "F", 1]])               # ngón hai bị bỏ, và nhấc ngón hai không dừng nút đang giữ
        self.c.eval('__p("F", "pointerup", 1)')
        self.assertEqual(self.gui()[-1][0], "giu_tha")

    def test_moi_cach_mat_nut_deu_gui_dung(self):
        for ten, js in (("cancel", '__p("F", "pointercancel")'), ("mất capture", '__p("F", "lostpointercapture")'), ("blur", 'window.fire("blur", {})'),
                        ("pagehide", 'window.fire("pagehide", {})'), ("ẩn tab", 'document.hidden = true; document.fire("visibilitychange", {}); document.hidden = false'),
                        ("đổi thẻ", 'setPanel("map", false); setPanel("ctl", false)'), ("STOP", 'ctlPost("stop")'), ("PAUSE", 'ctlPost("pause")')):
            self.live()
            self.c.eval('__posts = []; giuT = 0; __p("F", "pointerdown")')
            self.assertEqual(self.gui(), [["giu", "F", 1]], ten)
            self.c.eval(js)
            self.assertEqual(self.gui()[1:], [["giu_tha", "", 0]], ten)
            self.c.eval("__qua(500)")
            self.assertEqual(len(self.gui()), 2, ten)
        for ten, kw in (("khoá web", {"khoa": "true"}),):
            self.live()
            self.c.eval('__posts = []; giuT = 0; __p("F", "pointerdown")')
            self.live("RUN", **kw)
            self.assertEqual(self.gui()[-1][0], "giu_tha", ten)
        self.live()
        self.c.eval('__posts = []; giuT = 0; __p("F", "pointerdown"); var _w = ctlMayWhy; ctlMayWhy = () => "chưa có quyền điều khiển"; giuRender(); ctlMayWhy = _w')
        self.assertEqual(self.gui()[-1][0], "giu_tha")

    def test_15_giay_va_xe_tu_choi(self):
        self.c.eval('__p("L", "pointerdown")')
        for _ in range(16):
            self.c.eval("__qua(1000)")
        self.assertEqual(self.gui()[-1][0], "giu_tha")
        self.assertIn("15 giây", self.chu())
        n = len(self.gui())
        self.c.eval("__qua(1000)")
        self.assertEqual(len(self.gui()), n)
        self.c.eval('__reply = { ok: false, ma_loi: "TOF", info: "ToF thấy vật phía trước" }; __p("L", "pointerup"); __p("F", "pointerdown")')
        self.live()
        self.assertEqual(self.chu(), "Dừng: ToF thấy vật phía trước")
        self.assertEqual(self.gui()[-1][0], "giu_tha")

    def test_mang_nghen_khong_don_nhip(self):
        self.c.eval('fetch = function (u, o) { __posts.push([u.slice(9), JSON.parse(o.body)]); return new Promise(function () {}); }; __p("F", "pointerdown")')
        self.c.eval("__qua(1000)")
        self.assertEqual(len(self.gui()), 3)
        self.c.eval('__p("F", "pointerup")')                          # tin thả không bị chặn bởi nhịp đang kẹt
        self.assertEqual(self.gui()[-1][0], "giu_tha")

    def test_khoa_va_chu(self):
        self.live(fw=False)
        self.assertEqual((self.mo(), self.chu()), ([True] * 4, "Khoá: cần firmware 1.8.6-giu"))
        self.live(khoa="true")
        self.assertEqual((self.mo()[0], self.chu()), (True, "Khoá: bấm Mở khoá"))
        for mode in ("RUN", "PAUSE"):
            self.live(mode)
            self.assertTrue(self.mo()[0], mode)
        self.live()
        self.assertEqual(self.mo(), [False] * 4)
        self.live(pose=False)
        self.assertIn("60 mm/s, xoay 30°/s", self.chu())
        self.assertFalse(self.mo()[0])
        self.live(can=True)
        self.assertIn("không biết cản kia cùng bên", self.chu())
        self.assertIn("Phía sau không có cảm biến, chỉ có cản", dom.HTML)
        self.live(doi_pose=True)
        self.c.eval("ctlList = [{ i: 5, j: 4 }]")
        self.assertEqual(self.j("ctlRunWhy()"), "Khoá: cần POSE trước")

    def test_lan_dau_hoi_lai(self):
        self.live(hoi=True)
        self.c.eval('__p("F", "pointerdown"); __p("F", "pointerup")')
        self.assertEqual(self.gui(), [])                              # chỉ hỏi, xe không chạy
        self.assertIn("cùng bên dùng chung một dây", self.j('document.getElementById("ctl-ask").textContent'))
        self.c.eval('__click("ctl-yes")')
        self.assertEqual(self.gui(), [["giu_hoi", "", 0]])
        self.c.eval('__p("F", "pointerdown")')
        self.assertEqual(self.gui()[-1], ["giu", "F", 1])


CUM = """(() => { const R = i => $('giu-' + i).getBoundingClientRect(), F = R('F'), B = R('B'), L = R('L'), P = R('R'), c = getComputedStyle($('giu-o')), ra = [];
  const chu = $('giu-chu').parentElement;
  for (const g of [{ fw: false }, { fw: true, hoi: false, pose: false }, { fw: true, pose: true, can: true }, { fw: true, pose: true }]) {
    xtD.ctl.giu = g; xtD.sta.mode = 'IDLE'; giuTin = ''; onLive(JSON.parse(JSON.stringify(xtD)));
    ra.push([Math.round(R('F').top - $('giu').getBoundingClientRect().top), chu.scrollHeight <= chu.clientHeight + 1, $('giu-F').disabled, $('giu-chu').textContent.length > 20]); }
  $('giu').scrollIntoView({ block: 'end' });
  return JSON.stringify({ cao: [F, B, L, P].map(r => Math.round(r.height)), cot: F.left >= L.right && P.left >= F.right && Math.abs(F.left - B.left) < 1 && B.top >= F.bottom,
    doi: Math.abs(L.width - P.width) < 1 && Math.abs(L.top - F.top) < 1 && Math.abs(L.bottom - B.bottom) < 1, tay: [c.touchAction, c.userSelect || c.webkitUserSelect],
    duoi: $('giu').getBoundingClientRect().top >= $('ctl-xt-nut').closest('.tt').getBoundingClientRect().bottom, nhan: ['F', 'B', 'L', 'R'].map(h => $('giu-' + h).getAttribute('aria-label')),
    ra, loi: UiDo.kiem('#drawer') }); })()"""


@unittest.skipUnless(bocuc.CO_WEBKIT, "khong co WebKit2GTK - GIAO DIEN CHUA KIEM")
class TestBoCuc(unittest.TestCase):
    def test_ba_cot(self):
        import test_bo_cuc_map as bm
        b = [{"ten": "nap", "js": bm.DO_JS}, {"ten": "xt", "js": bm.XT_DO, "cho_ms": 300}]
        for gd in bocuc.GIAO_DIEN:
            b += [{"ten": "gd", "js": f"document.documentElement.setAttribute('data-theme', '{gd}'); setPanel('ctl', false); 'ok'", "cho_ms": 300},
                  {"ten": gd, "js": CUM, "cho_ms": 200, "anh": bocuc.anh("giu_" + gd)}]
        khung = [[360, 740], [430, 932], [1440, 900]]
        with ui_trang.ung_dung() as app:
            kq = bocuc.chay(app, b, khung=khung)
        for rong, _ in khung:
            for gd in bocuc.GIAO_DIEN:
                d = kq[rong, gd]
                self.assertIsInstance(d, dict, (rong, d))
                self.assertGreaterEqual(min(d["cao"]), 56)
                self.assertEqual((d["cot"], d["doi"], d["duoi"], d["loi"]), (True, True, True, []), rong)
                self.assertEqual(d["tay"], ["none", "none"])
                self.assertEqual(d["nhan"], ["Nhấn giữ để chạy tới", "Nhấn giữ để chạy lùi", "Nhấn giữ để xoay trái", "Nhấn giữ để xoay phải"])
                self.assertEqual({r[0] for r in d["ra"]}, {d["ra"][0][0]}, "nút không xê dịch khi câu trạng thái dài ngắn khác nhau")
                self.assertEqual([r[1:] for r in d["ra"]], [[True, True, True]] + [[True, False, True]] * 3, rong)


if __name__ == "__main__":
    unittest.main()
