# -*- coding: utf-8 -*-
"""Hình xe mượt: máy chủ kèm mẫu $ODO trong gói live (live_state.py, app.py), trang phát trễ + nội suy (static/muot.js)."""
import json
import math
import threading
import time
import unittest

import tests  # noqa: F401  (cô lập trạng thái máy thật)
import app as webapp
import do_muot
import live_state
import quyen_thu
import test_js_dom as dom
import ui_trang
import bocuc


def odo(t, x=0, y=0, th=0):
    return {"kind": "ODO", "t_ms": t, "x_mm": x, "y_mm": y, "th_mrad": th, "v_mm_s": 0, "w_mrad_s": 0}


class TestMayChu(unittest.TestCase):
    def setUp(self):
        self.s = live_state.LiveState()

    def ts(self, d):
        return [m[0] for m in d["m"]]

    def test_moi_mau_dung_mot_lan_cho_tung_tab(self):
        a = b = None
        nhan_a, nhan_b = [], []
        for k in range(1, 61):
            self.s.apply(odo(50 * k, k, -k, 10 * k))
            if k % 4 == 0:
                d = self.s.snapshot(mau=a)["mau"]
                a, nhan_a = d["n"], nhan_a + self.ts(d)
            if k % 7 == 0:                                   # tab thứ hai lấy nhịp khác, không ăn mất mẫu của tab đầu
                d = self.s.snapshot(mau=b)["mau"]
                b, nhan_b = d["n"], nhan_b + self.ts(d)
        self.assertEqual(nhan_a, [50 * k for k in range(1, 61)])
        self.assertEqual(nhan_b, [50 * k for k in range(1, 57)])
        self.assertEqual(self.s.snapshot(mau=60)["mau"], {"n": 60, "p": self.s._phien, "m": []})

    def test_cho_mau_bao_ngay_va_im_khi_dung_yen(self):
        self.assertIsNone(self.s.cho_mau(0, 0))
        self.s.apply(odo(50))
        n = self.s.cho_mau(0, 0)["n"]
        for k in range(2, 12):
            self.s.apply(odo(50 * k))
        t0 = time.monotonic()
        self.assertIsNone(self.s.cho_mau(n, .1))                  # đứng yên: không có sự kiện nào
        self.assertGreater(time.monotonic() - t0, .09)
        gio = {}
        threading.Timer(.15, lambda: (gio.__setitem__("t", time.monotonic()), self.s.apply(odo(600, 0, 0, 3)))).start()
        d = self.s.cho_mau(n, 3)
        self.assertLess(time.monotonic() - gio["t"], .05)           # mẫu đầu tiên lúc bắt đầu chạy: gửi ngay
        self.assertEqual(self.ts(d), [50 * k for k in range(2, 13)])        # kèm các mẫu đứng yên chưa gửi: không hổng số
        self.assertLess(d["tuoi"], 50)
        self.s.apply({"kind": "EVT", "code": "POSE_FIX", "fix_kind": "SET"})
        self.s.apply(odo(650, 0, 0, 3))
        self.assertEqual(self.s.cho_mau(d["n"], 0)["m"], [[650, 0, 0, 3, 1]])          # đặt lại pose đúng chỗ cũ: vẫn báo

    def test_tab_moi_va_so_la(self):
        for k in range(200):
            self.s.apply(odo(50 * k))
        for n, dem in ((None, live_state.MAU_DAU), (10, live_state.MAU_MAX), (9999, live_state.MAU_DAU), (197, 3)):
            self.assertEqual(len(self.s.snapshot(mau=n)["mau"]["m"]), dem, n)

    def test_co_dat_pose_va_khoi_dong_lai(self):
        def mau(*fr):
            n = self.s.snapshot()["mau"]["n"]
            for f in fr:
                self.s.apply(f)
            return self.s.snapshot(mau=n)["mau"]["m"]
        self.assertEqual(mau(odo(1000, 5, 6, 7)), [[1000, 5, 6, 7]])
        fix = {"kind": "EVT", "code": "POSE_FIX", "fix_kind": "SET"}
        self.assertEqual(mau(fix, odo(1050), odo(1100)), [[1050, 0, 0, 0, 1], [1100, 0, 0, 0]])
        self.assertEqual(mau(dict(fix, fix_kind="BLEND"), odo(1150)), [[1150, 0, 0, 0]])     # sửa nhỏ: vẫn nội suy
        self.assertEqual(mau({"kind": "LOG", "text": "pose x 300 y 0 mm th 0.0 do; o (7;4); IDLE loc 1"}, odo(1200, 300)), [[1200, 300, 0, 0, 1]])
        self.assertEqual(mau({"kind": "BOOT", "fw": "1.8.5-quay"}, odo(50)), [[50, 0, 0, 0, 2]])
        self.assertEqual(mau(dict(odo(100), t_ms=None)), [])


class TestApi(unittest.TestCase):
    def test_hai_tab_sse_va_poll(self):
        webapp.app.config["TESTING"] = True
        webapp.STATE.reset_all()
        may = [quyen_thu.may("tab-a").get, quyen_thu.may("tab-b").get]
        for k in range(1, 5):
            webapp.STATE.apply(odo(50 * k))
        luong = [g("/api/live/stream?trail_s=0", buffered=False) for g in may]
        it = [iter(r.response) for r in luong]
        nhan = [[], []]
        for vong in range(4):
            for i, x in enumerate(it):
                d = next(x)
                d = json.loads((d.decode() if isinstance(d, bytes) else d)[6:])
                nhan[i] += [m[0] for m in d["mau"]["m"]]
            for k in range(4):
                webapp.STATE.apply(odo(50 * (5 + 4 * vong + k)))
        for r in luong:
            r.close()
        self.assertEqual(nhan[0], [50 * k for k in range(1, 17)])
        self.assertEqual(nhan[1], nhan[0])
        n = webapp.STATE.snapshot()["mau"]["n"]
        self.assertEqual(may[0](f"/api/live?mau={n - 2}").get_json()["mau"]["m"], [[950, 0, 0, 0], [1000, 0, 0, 0]])
        self.assertEqual(webapp.LIVE_HZ, 5.0)

    def doc(self, tab, giay, mau=None):
        """-> [(tên sự kiện, dữ liệu)] nhận trong `giay` giây, đúng đường SSE thật."""
        r = quyen_thu.may(tab).get("/api/live/stream?trail_s=0" + ("" if mau is None else f"&mau={mau}"), buffered=False)
        ra, het = [], time.monotonic() + giay
        for x in r.response:
            dong = (x.decode() if isinstance(x, bytes) else x).strip().split("\n")
            ra.append((dong[0][7:] if dong[0].startswith("event: ") else "", json.loads(dong[-1][6:])))
            if time.monotonic() > het:
                break
        r.close()
        return ra

    def test_su_kien_mau_hai_tab_va_noi_lai(self):
        webapp.STATE.reset_all()
        webapp.STATE.apply(odo(50))
        n0, dung, goi = webapp.STATE.snapshot()["mau"]["n"], threading.Event(), []

        def xe():
            k = 1
            while not dung.wait(.05):
                k += 1
                webapp.STATE.apply(odo(50 * k, 0, 0, k))
        that = webapp.live_payload
        webapp.live_payload = lambda *a, **kw: (goi.append(1), that(*a, **kw))[1]
        kq = {}

        def tab_a():                                              # đứt giữa chừng rồi nối lại từ số đang có
            a = self.doc("tab-a", .7, n0)
            kq["a"] = a + self.doc("tab-a", .7, a[-1][1].get("mau", a[-1][1])["n"])
        luong = [threading.Thread(target=xe), threading.Thread(target=tab_a),
                 threading.Thread(target=lambda: kq.__setitem__("b", self.doc("tab-b", 1.4, n0)))]
        try:
            for x in luong:
                x.start()
            for x in luong[1:]:
                x.join(20)
        finally:
            dung.set()
            webapp.live_payload = that
        so_goi = 0
        for ten, ds in kq.items():
            so = []
            for loai, d in ds:
                m = d if loai == "mau" else d["mau"]
                so += [q[0] // 50 for q in m["m"]]
                self.assertEqual((m["n"] - n0 + 1) * 50, 50 * so[-1] if so else 50)
                if loai == "mau":
                    self.assertEqual(set(d), {"n", "p", "m", "tuoi"})              # chỉ có mẫu
            self.assertEqual(so, list(range(2, 2 + len(so))), ten)                 # không mất, không trùng
            self.assertGreater(len(so), 15, ten)
            self.assertGreater(sum(loai == "mau" for loai, _ in ds), 9, ten)
            so_goi += sum(loai == "" for loai, _ in ds)
        self.assertEqual(len(goi), so_goi)                        # live_payload chỉ tính cho gói đầy đủ

    def test_dung_yen_khong_gui_mau(self):
        webapp.STATE.reset_all()
        dung = threading.Event()

        def xe():
            k = 0
            while not dung.wait(.05):
                k += 1
                webapp.STATE.apply(odo(50 * k, 7, 7, 7))
        time.sleep(.1)
        threading.Thread(target=xe, daemon=True).start()
        time.sleep(.2)
        ds = self.doc("tab-a", 1.5)
        dung.set()
        self.assertLessEqual(sum(loai == "mau" for loai, _ in ds), 1)
        self.assertGreater(sum(loai == "" for loai, _ in ds), 5)


@unittest.skipIf(dom.MiniRacer is None, "khong co py_mini_racer - JS CHUA KIEM")
class TestBoDem(unittest.TestCase):
    """Giờ trang = giờ ESP + 5000 ms, gói đến sớm nhất có độ trễ 0."""

    def setUp(self):
        self.c = dom.MiniRacer()
        self.c.eval("var document = { addEventListener: function () {} };" + dom._doc("static", "muot.js")
                    + "\nvar b = muotTao(), __n = 0; function goi(ds, now, tuoi) { __n += ds.length; return muotThem(b, { n: __n, m: ds }, now, tuoi || 0); }"
                    " function o(t) { return muotTai(b, 5000 + t); }")

    def j(self, js):
        return json.loads(self.c.eval("JSON.stringify(%s)" % js))

    def goi(self, ds, now=None, tuoi=0):
        return self.j("goi(%s, %f, %f)" % (json.dumps(ds), 5000 + (ds[-1][0] if now is None else now), tuoi))

    def do(self, t):
        return math.degrees(self.j(f"o({t})")["th"])

    def test_noi_suy_tre_250_va_dung_o_mau_cuoi(self):
        self.goi([[1000 + 50 * k, 10 * k, -20 * k, 0] for k in range(5)])          # t 1000…1200
        for t, x in ((1250, 0), (1275, 5), (1310, 12), (1450, 40), (1500, 40), (9000, 40)):      # hết mẫu: đứng, không đoán tiếp
            p = self.j(f"o({t})")
            self.assertAlmostEqual(p["x"], x, 5, t)
            self.assertAlmostEqual(p["y"], -2 * x, 5, t)

    def test_qua_180_theo_duong_ngan(self):
        for dau in (1, -1):
            self.setUp()
            self.goi([[1000, 0, 0, dau * 3054], [1050, 0, 0, dau * 3141], [1100, 0, 0, dau * -3054]])     # 175° → 180° → −175° = 185°
            self.assertAlmostEqual(self.do(1275), dau * 177.5, 0)
            self.assertAlmostEqual(self.do(1325), dau * 182.5, 0)
            self.assertAlmostEqual(self.do(1400), dau * 185, 0)

    def test_quay_nhieu_vong_deu_tay(self):
        for w in (86, 200, -200):
            self.setUp()
            t, truoc = 1000, None
            for goi in range(100):                               # 20 s, gói 200 ms
                ds = []
                for _ in range(4):
                    t += 50
                    ds.append([t, 0, 0, round(math.remainder(math.radians(w) * (t - 1000) / 1000, 2 * math.pi) * 1000)])
                self.goi(ds, tuoi=0)
                for k in range(0, 200, 20):
                    g = self.do(t + k)
                    if truoc is not None and goi > 3:
                        self.assertLess(abs(g - truoc - w * .02), .2, (w, goi, k))         # mỗi khung 20 ms quay đúng w·20 ms
                    truoc = g
            self.assertAlmostEqual(truoc, w * 20, delta=abs(w) * .3)

    def test_dat_pose_nhay_thang(self):
        self.goi([[1000, 0, 0, 0], [1050, 5, 0, 0], [1100, 45, 0, 500, 1], [1150, 50, 0, 500]])
        self.assertEqual(self.j("o(1349)")["x"], 5)                # trước mốc: đứng ở chỗ cũ, không trượt
        self.assertEqual(self.j("o(1350)"), {"x": 45, "y": 0, "th": .5})
        self.assertAlmostEqual(self.j("o(1375)")["x"], 47.5)

    def test_nhay_lon_khong_co_co(self):
        self.goi([[1000, 0, 0, 0], [1050, 400, 0, 0], [1100, 400, 0, 1571]])
        self.assertEqual([self.j(f"o({t})")["x"] for t in (1299, 1300)], [0, 400])
        self.assertEqual([round(self.do(t)) for t in (1349, 1350)], [0, 90])

    def test_esp_khoi_dong_lai(self):
        self.goi([[900000 + 50 * k, 700, 0, 0] for k in range(5)])
        self.j("o(900450)")
        for co in ([], [2]):
            self.goi([[50, 0, 0, 0] + co, [100, 5, 0, 0]], now=900600)
            p = self.j("o(900600)")
            self.assertEqual((p["x"], self.j("b.m.length")), (0, 2))              # về ngay chỗ mới, mẫu cũ bỏ hết
            self.assertAlmostEqual(self.j("o(900825)")["x"], 2.5)
            self.goi([[900650, 700, 0, 0]], now=900650)

    def test_mat_goi(self):
        self.goi([[1000 + 50 * k, 5 * k, 0, 0] for k in range(5)])
        self.assertEqual(self.j("o(1700)")["x"], 20)               # mất 2 gói: đứng ở mẫu cuối
        self.goi([[1600 + 50 * k, 60 + 5 * k, 0, 0] for k in range(5)])
        x = [self.j(f"o({t})")["x"] for t in range(1800, 2101, 10)]
        self.assertEqual(x, sorted(x))                             # không giật lùi
        self.assertEqual(x[-1], 80)
        self.setUp()
        self.goi([[1000, 0, 0, 0], [2100, 40, 0, 0]])              # hổng quá 1 s: không vẽ đường nối
        self.assertEqual([self.j(f"o({t})")["x"] for t in (2000, 2349, 2350)], [0, 0, 40])

    def test_goi_tre_thi_noi_do_tre_va_co_tran(self):
        t = 1000
        for k in range(60):
            t += 50 * 6
            self.goi([[t - 50 * i, 0, 0, 0] for i in range(5, -1, -1)], now=t + (k % 2) * 40)     # gói 300 ms, chập chờn 40 ms
        self.assertTrue(330 <= self.j("b.tre") <= 360, self.j("b.tre"))
        for k in range(200):
            t += 200
            self.goi([[t - 50 * i, 0, 0, 0] for i in range(3, -1, -1)])
        self.assertAlmostEqual(self.j("b.tre"), 250, delta=1)      # mạng tốt lại: thu về 250
        for k in range(60):
            t += 900
            self.goi([[t, 0, 0, 0]])
        self.assertLessEqual(self.j("b.tre"), 450)

    def test_noi_lai_sse_va_may_chu_khoi_dong_lai(self):
        self.goi([[1000, 0, 0, 0], [1050, 1, 0, 0], [1100, 2, 0, 0]])
        self.assertEqual(self.j("muotThem(b, { n: 4, m: [[1000,0,0,0],[1050,1,0,0],[1100,2,0,0],[1150,3,0,0]] }, 6150, 0)"), 1)
        self.assertEqual(self.j("b.m.map(p => p.t)"), [1000, 1050, 1100, 1150])
        self.assertEqual(self.j("muotThem(b, { n: 4, m: [] }, 6200, 0)"), 0)
        self.assertEqual(self.j("muotThem(b, { n: 2, m: [[1200,4,0,0],[1250,5,0,0]] }, 6250, 0)"), 2)       # số nhỏ hơn: máy chủ mới
        self.assertEqual(self.j("b.m.map(p => p.t)"), [1200, 1250])

    def mau(self, ds, tre=0, p=None):
        """Sự kiện `mau` tới trang chậm `tre` ms."""
        self.j("(__n += %d, muotThem(b, { n: __n, m: %s }, %f, 0, true))" % (len(ds), json.dumps(ds), 5000 + ds[-1][0] + tre))

    def chay_mau(self, t, n, tre=lambda k: 0):
        """n mẫu 50 ms, mỗi mẫu một sự kiện tới chậm tre(k) ms (đúng thứ tự), xe tiến 5 mm mỗi mẫu, vẽ mỗi 10 ms.
        -> (t cuối, số khung hình đứng tại chỗ, x cuối). Bỏ qua 300 ms đầu."""
        toi, xs = [], []
        for k in range(n):
            toi.append((max(t + 50 * (k + 1) + tre(k), toi[-1][0] if toi else 0), t + 50 * (k + 1)))
        for gio in range(t + 50, toi[-1][0] + 41, 10):
            while toi and toi[0][0] <= gio:
                luc, tm = toi.pop(0)
                self.mau([[tm, tm / 10, 0, 0]], luc - tm)
            if gio >= t + 300:
                xs.append(self.j(f"o({gio})")["x"])
        self.assertEqual(xs, sorted(xs))
        return t + 50 * n, sum(p == q for p, q in zip(xs, xs[1:])), xs[-1]

    def test_mau_rieng_tre_100(self):
        self.goi([[1000, 100, 0, 0]])
        t, dung, x = self.chay_mau(1000, 60)
        self.assertEqual((self.j("b.tre"), dung), (100, 0))
        self.assertAlmostEqual(x, (t + 40 - 100) / 10, delta=.2)

    def test_mau_mang_giat_thi_noi_roi_thu_ve(self):
        self.goi([[1000, 100, 0, 0]])
        t, _, _ = self.chay_mau(1000, 20)
        t, _, _ = self.chay_mau(t, 60, lambda k: 90 * (k % 3 == 0))
        self.assertTrue(130 <= self.j("b.tre") <= 170, self.j("b.tre"))
        t, dung, _ = self.chay_mau(t, 60, lambda k: 90 * (k % 3 == 0))
        self.assertLessEqual(dung, 2)
        t, _, _ = self.chay_mau(t, 200)
        self.assertAlmostEqual(self.j("b.tre"), 100, delta=1)
        self.chay_mau(t, 60, lambda k: 900 * (k % 2))
        self.assertLessEqual(self.j("b.tre"), 450)

    def test_trang_khung_khong_phai_mang_giat(self):
        self.goi([[1000, 100, 0, 0]])
        t, _, _ = self.chay_mau(1000, 20)
        for _ in range(20):                                       # trang đứng 110 ms: không vẽ, sự kiện dồn lại
            gio = t + 110
            for tm in (t + 50, t + 100):
                self.mau([[tm, tm / 10, 0, 0]], gio - tm)
            t += 100
            for g in range(gio, t + 50, 10):
                self.j(f"o({g})")
            t, _, _ = self.chay_mau(t, 6)
        self.assertLessEqual(self.j("b.tre"), 110)

    def test_dung_yen_lau_roi_chay_van_tre_100(self):
        self.goi([[1000, 100, 0, 0]])
        t, _, _ = self.chay_mau(1000, 20)
        x = t / 10
        for _ in range(20):                                       # đứng yên 4 s: chỉ có gói 5 Hz
            self.goi([[t + 50 * i, x, 0, 0] for i in range(1, 5)])
            t += 200
        self.assertEqual((self.j("b.tre"), self.j("b.mau")), (100, True))
        self.mau([[t + 50, x, 0, 0], [t + 100, x, 0, 0], [t + 150, x + 5, 0, 0]])
        self.assertLessEqual(self.j("b.tre"), 100)

    def test_mat_su_kien_mau_thi_ve_250(self):
        self.goi([[1000, 100, 0, 0]])
        t, _, _ = self.chay_mau(1000, 20)
        self.goi([[t + 50 * i, (t + 50 * i) / 10, 0, 0] for i in range(1, 5)])          # gói 5 Hz phải chở mẫu lúc xe chạy
        self.assertEqual((self.j("b.tre") >= 250, self.j("b.mau")), (True, False))
        self.mau([[t + 250, (t + 250) / 10, 0, 0]])                # có lại: thu dần, không nhảy
        self.assertTrue(self.j("b.mau") and self.j("b.tre") > 240)
        t, _, _ = self.chay_mau(t + 250, 70)
        self.assertEqual(self.j("b.tre"), 100)                    # ~3 s
        self.j("(muotMatMau(b), 1)")                                 # SSE đứt (live.js gọi)
        self.assertEqual((self.j("b.tre") >= 250, self.j("b.mau")), (True, False))

    def test_goi_poll_ve_muon_khong_xoa_bo_dem(self):
        self.assertEqual(self.j("muotThem(b, { n: 3, p: 'a', m: [[1000,0,0,0],[1050,1,0,0],[1100,2,0,0]] }, 6100, 0)"), 3)
        self.assertEqual(self.j("muotThem(b, { n: 2, p: 'a', m: [[1050,1,0,0]] }, 6110, 0)"), 0)
        self.assertEqual(self.j("[b.n, b.m.length]"), [3, 3])
        self.assertEqual(self.j("muotThem(b, { n: 9, p: 'b', m: [[1150,3,0,0],[1200,4,0,0]] }, 6200, 0)"), 2)      # máy chủ mới, số lớn hơn
        self.assertEqual(self.j("[b.n, b.m.length]"), [9, 2])

    def test_dung_yen_thi_thoi_ve(self):
        self.goi([[1000, 0, 0, 0], [1050, 1, 0, 1], [1100, 0, 1, 0]])           # rung 1 mm: coi như đứng yên
        self.assertFalse(self.j("muotCon(b, o(1260))"))
        self.goi([[1150, 6, 0, 0]])
        self.assertTrue(self.j("muotCon(b, o(1300))"))
        self.assertFalse(self.j("muotCon(b, o(1400))"))


# So từng điểm ảnh: khung ghép từ lớp lưu sẵn (muotGhep, chỉ vẽ lại vùng xe) phải giống hệt vẽ thẳng (veHet)
SO_ANH = """(() => {
  if (liveSrc) liveSrc.close(); liveSrc = null; openSse = startPoll = () => {}; stopPoll(); muotDung(); requestAnimationFrame = () => 0;
  const d = JSON.parse(JSON.stringify(live)); showScanR = VONG_; XE.hinh = 'da_giac';
  d.target = { x_mm: 865, y_mm: 625 }; d.fixes = [{ kind: 'BLEND', x_mm: 300, y_mm: 20, dx_mm: 11, dy_mm: -4, age_s: 2 }];
  live = d; live.mau = { n: 1, m: [] };
  const anh = () => ctx.getImageData(0, 0, canvas.width, canvas.height).data;
  const lech = () => { const a = anh(); veHet(); const b = anh(); let n = 0;
    for (let i = 0; i < a.length; i += 4) { const p = a[i+3] / 255, q = b[i+3] / 255;      // màu đã nhân α: nền trong suốt làm tròn khác nhau không tính
      if ([0, 1, 2].some(k => Math.abs(a[i+k] * p - b[i+k] * q) > 8) || Math.abs(a[i+3] - b[i+3]) > 8) n++; } return n; };
  const dat = (x, y, g) => { muotHien = { x_mm: x, y_mm: y, th_mrad: g * Math.PI / .18 }; };
  const ra = {}, chay = (ten, n) => { for (let k = 0; k < n; k++) { dat(-600 + 40 * k, 100 + 15 * k, 170 + 17 * k); muotGhep(); } ra[ten] = lech(); };
  muotBan.nen = muotBan.tren = true;
  chay('quay', 9);
  muotGhep(); setView(viewPanBy(view, 60, -35)); muotBan.nen = muotBan.tren = true; chay('keo', 5);
  setView(viewZoomAt(view, 150, 200, 1.7)); muotBan.nen = muotBan.tren = true; chay('phong', 5);
  live.nodes = [{ idx: 0, i: 6, j: 4 }]; muotBan.tren = true; chay('goi_moi', 4);
  setTool('poly'); drawing = { type: 'poly', points: [[0, 0], [300, 300], [500, 0]], closed: false }; muotBan.nen = muotBan.tren = true; chay('dang_ve', 3); drawing = null; setTool('');
  muotBan.tren = true; let ve = 0; const g = drawLoTrinhVe; drawLoTrinhVe = () => { ve++; g(); };
  muotGhep(); const l = muotLop[0].cx.clearRect; let nen = 0; muotLop[0].cx.clearRect = function () { nen++; return l.apply(this, arguments); };
  const truoc = ve; for (let k = 0; k < 20; k++) { dat(0, 0, 9 * k); muotGhep(); }
  ra.ve_lai = [ve - truoc, nen];
  setFollow(true); for (let k = 0; k < 6; k++) { dat(12 * k, 5 * k, 0); followTick(); muotGhep(); }
  ra.theo = [Math.round(view.panX), Math.round(view.panY), nen]; ra.tam = mmToCanvas(60, 25).map((v, i) => Math.round(v - [view.w, view.h][i] / 2));
  setFollow(false);
  return JSON.stringify(ra);
})()"""

# Trang chạy thật với nguồn xe quay 200 °/s
CHAY = """(() => { const t = [], c = canvas.getContext('2d'), g = c.clearRect; let n = 0; c.clearRect = function () { n++; return g.apply(c, arguments); };
  let ui = 0, mau = 0; const u0 = updateLiveUi, m0 = muotOnMau, c0 = ctlOnLive;
  updateLiveUi = () => { ui++; u0(); }; ctlOnLive = d => { ui += 1000; c0(d); }; muotOnMau = g => { mau++; m0(g); };
  window.__do = () => { const r = { ui: ui, mau: mau, dem: muotBo.tre, cuoi: muotBo.m[muotBo.m.length - 1].th * 180 / Math.PI, khung: n, raf: !!muotRaf, chu: $('live-pose').textContent, that: live.pose.th_mrad, hien: xeVeTai().th_mrad / 1000 * 180 / Math.PI, tuoi: live.frame_age_s, x: xeVeTai().x_mm }; n = 0; return JSON.stringify(r); };
  return 'ok'; })()"""


@unittest.skipUnless(bocuc.CO_WEBKIT, "khong co WebKit2GTK - GIAO DIEN CHUA KIEM")
class TestTrang(unittest.TestCase):
    def test_lop_luu_san_giong_ve_thang(self):
        with ui_trang.ung_dung(xe=(0, 0, 0)) as app:
            kq = bocuc.chay(app, [{"ten": "nap", "js": "typeof mapData", "cho_ms": 600}]
                            + [{"ten": v, "js": SO_ANH.replace("VONG_", v)} for v in ("false", "true")], khung=[[430, 932], [1440, 900]])
        for rong in (430, 1440):
            for v in ("false", "true"):
                d = kq[rong, v]
                self.assertIsInstance(d, dict, d)
                for ten in ("quay", "keo", "phong", "goi_moi", "dang_ve"):
                    self.assertLessEqual(d[ten], 3, (rong, v, ten, d))
                if v == "false":
                    self.assertEqual(d["ve_lai"], [0, 0], rong)           # 20 khung quay: không dựng lại lớp nào
                self.assertEqual((d["theo"][:2], d["tam"]), ([60, 25], [0, 0]), rong)

    def test_chay_dung_yen_mat_khung(self):
        w, dung, ngung = [200], threading.Event(), threading.Event()
        an = "Object.defineProperty(document, 'hidden', { configurable: true, get: () => %s }); document.dispatchEvent(new Event('visibilitychange')); 'ok'"
        doc = "window.__do()"
        with ui_trang.ung_dung(nhip_xe=False) as app:
            app.view_functions.setdefault("w_muot", lambda: (w.__setitem__(0, float(webapp.request.args["v"])), "ok")[1])
            app.view_functions.setdefault("ngung_muot", lambda: (ngung.set(), "ok")[1])
            if not any(r.rule == "/__w2" for r in app.url_map.iter_rules()):
                app._got_first_request = False
                app.add_url_rule("/__w2", "w_muot")
                app.add_url_rule("/__ngung", "ngung_muot")
            threading.Thread(target=do_muot.quay, args=(webapp.STATE, ngung, w), daemon=True).start()
            b = [{"ten": "nap", "js": "setPanel('', false); 'ok'", "cho_ms": 2000}, {"ten": "x", "js": CHAY, "cho_ms": 2000}, {"ten": "quay", "js": doc},
                 {"ten": "x", "js": an % "true", "cho_ms": 200}, {"ten": "x", "js": doc, "cho_ms": 1200}, {"ten": "an", "js": doc},
                 {"ten": "x", "js": an % "false", "cho_ms": 800}, {"ten": "hien_lai", "js": doc},
                 {"ten": "x", "js": "fetch('/__w2?v=0'); 'ok'", "cho_ms": 1200}, {"ten": "x", "js": doc, "cho_ms": 1000}, {"ten": "yen", "js": doc},
                 {"ten": "x", "js": "fetch('/__ngung'); 'ok'", "cho_ms": 1800}, {"ten": "mat", "js": doc}]
            kq = bocuc.chay(app, b, khung=[[430, 932]])
            ngung.set()
            dung.set()
        d = {ten: v for (_, ten), v in kq.items()}
        self.assertGreater(d["quay"]["khung"], 30, d)                      # 2 s; máy nào chậm cũng hơn hẳn 5 lần/giây
        ui, mau = d["quay"]["ui"], d["quay"]["mau"]
        self.assertGreater(mau, 20, d)                                     # 2 s
        self.assertTrue(5 <= ui // 1000 == ui % 1000 <= 12, d)             # chữ, nút: chỉ theo gói 5 Hz
        self.assertLessEqual(d["yen"]["mau"] - d["hien_lai"]["mau"], 30, d)         # quay thêm ~1 s rồi đứng: hết sự kiện
        self.assertEqual(d["mat"]["mau"], d["yen"]["mau"], d)
        for ten in ("quay", "hien_lai"):
            self.assertTrue(d[ten]["raf"], d)
            tre = d[ten]["cuoi"] - d[ten]["hien"]
            self.assertTrue(5 < tre < 200 * .45, (ten, tre, d))            # hình đi sau mẫu mới nhất, không vượt; chữ vẫn là số thật
            self.assertIn("θ %.1f°" % (d[ten]["that"] / 1000 * 180 / math.pi), d[ten]["chu"])
        self.assertEqual((d["an"]["khung"], d["an"]["raf"]), (0, False), d)          # tab ẩn: không vẽ gì
        self.assertFalse(d["yen"]["raf"], d)
        self.assertLessEqual(d["yen"]["khung"], 8, d)                      # đứng yên: chỉ còn vẽ theo gói
        self.assertGreater(d["mat"]["tuoi"], 1.0, d)
        self.assertFalse(d["mat"]["raf"], d)


if __name__ == "__main__":
    unittest.main()
