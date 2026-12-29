# -*- coding: utf-8 -*-
""""Ra khỏi biên" (thử nghiệm): lõi Python so với chính exit_core.h, API, trang. ESP giả, không gửi gì tới xe thật."""
import ast
import math
import os
import random
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import test_ctl_js as cj
import test_js_dom as dom
import test_quyen_lai as ql           # đặt đường dẫn + hàng rào phần cứng

import app as webapp
import ctl_lotrinh
import map_store
import thoat_bien as T
import lap_duong
import tuong_phong
import vat_tu_dong
import xuat_phong

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
THAT = [[240, -2250], [1240, -2250], [1240, 1250], [-10, 1250], [-10, 1750], [-1510, 1750], [-1510, -1000], [-510, -1000],
        [-510, -1550], [240, -1550]]                                              # phòng thử thực tế, mã e9f8a8bc
CHU_NHAT = [[-1510, -1000], [1240, -1000], [1240, 1250], [-1510, 1250]]
KHE = [[-1510, -1000], [1240, -1000], [1240, 1000], [240, 1000], [240, 2000], [-260, 2000], [-260, 1000], [-1510, 1000]]
XE = (1061, 728, -147.8)

CPP = r"""
#include <cstdio>
#include <vector>
#include "exit_core.h"
int main() {
    int np;
    if (scanf("%d", &np) != 1) return 1;
    while (np--) {
        MapDef m; int n, q;
        if (scanf("%d %d %d %d %d", &m.x0, &m.x1, &m.y0, &m.y1, &n) != 5) return 1;
        std::vector<MapRect> r(n);
        for (auto& h : r) if (scanf("%d %d %d %d", &h.x0, &h.y0, &h.x1, &h.y1) != 4) return 1;
        m.obst = r.data(); m.n = n;
        if (scanf("%d", &q) != 1) return 1;
        while (q--) {
            double x, y, th; ExitRay e;
            if (scanf("%lf %lf %lf", &x, &y, &th) != 3) return 1;
            const ExitWhy w = exitPlan(m, x, y, th, e);
            const ExitRay f = exitRay(m, x, y, th);
            printf("%s %d %d %d %d %d\n", exitWhyName(w), e.out, e.stop, f.out, f.stop, f.free);
        }
    }
}
"""


class TestLoi(unittest.TestCase):
    def setUp(self):
        self.p = T.Phong(THAT)

    def xet(self, x, y, do):
        return self.p.xet(x, y, math.radians(do))

    def test_ca_that(self):
        self.assertEqual(xuat_phong.ma_khung(THAT), "e9f8a8bc")
        self.assertEqual(self.xet(*XE), (T.OK, 210, 230))
        for do in (0, 45, -45, 90, -90):                                          # vào tường / dọc tường
            self.assertEqual(self.xet(1061, 728, do)[0], T.WALL, do)
        q = self.p.quat(1061, 728)
        self.assertEqual(q["dam"], [[136, 235]])
        self.assertEqual(q["nhat"], [[89, 271]])
        do, mm = T.tot_nhat(q, XE[2])
        self.assertEqual((do, mm), (-162, 180))                                   # ngắn nhất, gần mũi xe nhất

    def test_goc_khe_ngo_cut_ngoai_phong(self):
        c = T.Phong(CHU_NHAT)
        self.assertEqual(c.xet(-1310, -800, math.radians(45))[0], T.OK)           # góc lõm: phải ra xa cả hai cạnh
        self.assertEqual(c.xet(-1310, -800, 0)[0], T.WALL)
        self.assertEqual(c.xet(-1410, -900, math.radians(45))[0], T.WALL)         # sâu trong góc: quá 300 mm
        self.assertEqual(self.xet(300, -1400, 45)[0], T.OK)                       # cạnh góc lồi (240, −1550)
        self.assertEqual(self.xet(300, -1400, -135)[0], T.WALL)
        k = T.Phong(KHE)
        self.assertEqual(k.cho(-10, 1400), T.NARROW)                              # khe 500 mm
        self.assertEqual(k.cho(-10, 1900), T.NARROW)                              # đáy ngõ cụt
        self.assertEqual(self.p.cho(1300, 0), T.ROOM)
        self.assertEqual(self.p.cho(700, 1400), T.ROOM)                           # trong hình cấm
        self.assertEqual(self.p.cho(0, 0), T.CLEAR)

    def test_huong_tot_nhat_chua_mep(self):
        mm = {a: 200 for a in range(0, 41)}
        mm[0] = mm[1] = 100                                                       # ngắn nhất nhưng ngay mép quạt
        self.assertEqual(T.tot_nhat({"dam": [[0, 40]], "mm": mm}, 20), (20, 200))
        self.assertEqual(T.tot_nhat({"dam": [[0, 40]], "mm": mm}, -90), (6, 200))
        self.assertEqual(T.tot_nhat({"dam": [[175, 183]], "mm": {T._goc(a): 50 for a in range(175, 184)}}, 0), (179, 50))
        self.assertIsNone(T.tot_nhat({"dam": [], "mm": {}}, 0))
        self.assertEqual(T.cung({179, -180, -179, 5}), [[5, 5], [179, 181]])
        self.assertEqual(T.cung(range(-180, 180)), [[-180, 180]])

    @unittest.skipIf(shutil.which("g++") is None, "khong co g++ - CHUA SO voi exit_core.h")
    def test_giong_het_firmware(self):
        rnd = random.Random(1826)
        phong = [THAT, CHU_NHAT, KHE, tuong_phong.KHUNG_FW]
        vao, ca = [str(len(phong))], []
        for k in phong:
            p = T.Phong(k)
            vao.append(f"{p.x0} {p.x1} {p.y0} {p.y1} {len(p.hinh)}")
            vao += ["%d %d %d %d" % h for h in p.hinh]
            n = 0
            ds = []
            while n < 1000:                                                       # 1000 vị trí CẦN thoát mỗi phòng
                x, y = rnd.uniform(p.x0 - 30, p.x1 + 30), rnd.uniform(p.y0 - 30, p.y1 + 30)
                if rnd.random() < .5:
                    x, y = round(x), round(y)                                     # trúng đúng ngưỡng nguyên
                w = p.cho(x, y)
                if w in (T.OK, T.NARROW):
                    n += 1
                elif rnd.random() > .1:
                    continue
                th = math.radians(rnd.randrange(-180, 180, 5)) if rnd.random() < .5 else rnd.uniform(-math.pi, math.pi)
                ds.append((x, y, th))
            ds += [(XE[0], XE[1], math.radians(XE[2]))]
            vao.append(str(len(ds)))
            vao += ["%.17g %.17g %.17g" % d for d in ds]
            ca += [(p, d) for d in ds]
        with tempfile.TemporaryDirectory() as d:
            src, exe = os.path.join(d, "a.cpp"), os.path.join(d, "a")
            with open(src, "w") as fh:
                fh.write(CPP)
            subprocess.run(["g++", "-O1", "-std=c++17", "-DROOM_FORCE_DEFAULT", "-I", os.path.join(REPO, "ESP32_AGV", "include"),
                            src, "-o", exe], check=True)
            ra = subprocess.run([exe], input="\n".join(vao), capture_output=True, text=True, check=True).stdout.splitlines()
        self.assertEqual(len(ra), len(ca))
        dem = {}
        for (p, d), dong in zip(ca, ra):
            w, o, s = p.xet(*d)
            self.assertEqual("%s %d %d %d %d %d" % ((w, o, s) + p.di(*d)), dong, d)
            dem[w] = dem.get(w, 0) + 1
        self.assertGreater(min(dem[k] for k in (T.OK, T.WALL, T.NARROW, T.ROOM, T.CLEAR)), 20, dem)


def o(i, j, nhan="ToF"):
    return vat_tu_dong.hinh_moi([], (i, j), nhan, "13:20", 1.0)


CA_THAT = (((1032, 577, -149.6), (9, 6)), ((1049, 585, -148.9), (9, 5)))           # hai lần dừng thật ngày 26/12/2026


class TestVatCan(unittest.TestCase):
    """Lớp chỉ có ở web: ô vật cản trên bản đồ."""

    def xem(self, xe, hinh=(), khung=THAT):
        return T.Xem().xem(khung, *xe, hinh=list(hinh))

    def test_kich_thuoc_lay_tu_repo(self):
        self.assertEqual(lap_duong.doc_cau_hinh()[0], 150)

    def test_hai_ca_that_bi_khoa_xoa_o_thi_mo(self):
        for xe, c in CA_THAT:
            self.assertEqual(self.xem(xe)["di"], T.OK, xe)                        # lỗi cũ: không xét ô
            for nhan in ("ToF", "cản", "cản TT"):
                d = self.xem(xe, [o(*c, nhan)])
                self.assertEqual((d["di"], d["dung_mm"]), (T.VAT, 0), (xe, nhan))
            self.assertEqual(self.xem(xe, [])["di"], T.OK)

    def test_xe_sat_o_van_con_huong_ra_xa(self):
        xe, c = CA_THAT[1]
        d, h = self.xem(xe, [o(*c)]), lap_duong._hinh(o(*c))
        self.assertIsNotNone(d["tot"])
        self.assertLess(T.VatCan.cach(xe[:2], h), 150)                             # đang sát thật
        a = math.radians(d["tot"][0])
        cach = [T.VatCan.cach((xe[0] + k * math.cos(a), xe[1] + k * math.sin(a)), h) for k in range(0, d["tot"][1] + 1, 10)]
        self.assertTrue(all(s > t or s >= 150 for t, s in zip(cach, cach[1:])), cach)
        self.assertEqual(self.xem((xe[0], xe[1], d["tot"][0]), [o(*c)])["di"], T.OK)

    def test_o_sau_xe_khong_anh_huong(self):
        xe = (1061, 728, 180)
        self.assertEqual(self.xem(xe)["di"], T.OK)
        sau = {"type": "rect", "points": [[1100, 600], [1230, 850]], "width_mm": 1}     # sát lưng xe: 39 mm
        self.assertEqual(self.xem(xe, [sau])["di"], T.OK)
        self.assertEqual(self.xem(xe, [sau])["ra_mm"], self.xem(xe)["ra_mm"])

    def test_dai_than_xe_150_mm(self):
        """Cạnh hình song song với đường đi: cách 149 mm thì vướng, 151 mm thì không. Nét vẽ tính nửa độ dày."""
        def vach(y, net=0):
            return [{"type": "line", "points": [[800, y], [900, y]], "width_mm": net}]
        xe = (1061, 728, 180)
        for y, net, w in ((728 - 149, 0, T.VAT), (728 - 151, 0, T.OK), (728 - 151, 4, T.VAT), (728 + 149, 0, T.VAT)):
            self.assertEqual(self.xem(xe, vach(y, net))["di"], w, (y, net))
        xa = [{"type": "line", "points": [[500, 600], [500, 900]], "width_mm": 0}]       # ngoài quãng dự kiến + 150
        self.assertEqual(self.xem(xe, xa)["di"], T.OK)

    def test_moi_huong_bi_chan(self):
        d = self.xem(CA_THAT[0][0], [o(8, j) for j in range(4, 9)] + [o(9, j) for j in range(4, 9)])
        self.assertEqual((d["di"], d["dam"], d["tot"]), (T.VAT, [], None))

    def test_quat_va_nut_cung_ket_luan(self):
        """Mỗi hướng nguyên độ: trong quạt đậm <=> bấm được. Quạt có vật cản luôn nằm trong quạt không vật cản."""
        for xe, c in CA_THAT + (((1061, 728, 0), (8, 7)),):
            x, hinh = T.Xem(), [o(*c)]
            trong = lambda q, a: any(lo <= a <= hi or lo <= a + 360 <= hi for lo, hi in q)
            dam, dam0 = x.xem(THAT, *xe, hinh=hinh)["dam"], self.xem(xe)["dam"]
            for a in range(-180, 180):
                self.assertEqual(trong(dam, a), x.xem(THAT, xe[0], xe[1], a, hinh=hinh)["di"] == T.OK, (xe, a))
                self.assertFalse(trong(dam, a) and not trong(dam0, a))

    def test_them_xoa_o_thi_quat_tinh_lai_ngay(self):
        x, (xe, c) = T.Xem(clock=lambda: 0.0), CA_THAT[1]
        q = [x.xem(THAT, *xe, dung_yen=False, hinh=h)["dam"] for h in ([], [o(*c)], [])]
        self.assertNotEqual(q[0], q[1])
        self.assertEqual(q[0], q[2])


class Api(ql.Base):
    def setUp(self):
        super().setUp()
        for ten, moi in (("khung_dung", lambda: THAT), ("THOAT", T.Xem(clock=lambda: self.t))):
            self.addCleanup(setattr, webapp, ten, getattr(webapp, ten))
            setattr(webapp, ten, moi)
        d = tempfile.TemporaryDirectory()                                         # vật cản: không đọc bản đồ thật
        self.addCleanup(d.cleanup)
        self.addCleanup(setattr, map_store, "USER_DIR", map_store.USER_DIR)
        map_store.USER_DIR = Path(d.name)
        self.route.attach_area(lambda: THAT)
        self.route.chi_mo_phong = lambda khung=None: self.cmp_
        self.cmp_ = ""
        self.a.quyen("xin")
        self.xe()

    def tearDown(self):
        self.assertLessEqual(set(self.link.names()), {"GOTO", "PAUSE", "STOP", "EXIT"})

    def xe(self, mode="PAUSE", x=XE[0], y=XE[1], do=XE[2], loc=2):
        self.state.apply({"kind": "STA", "mode": mode, "loc": loc})
        self.state.apply({"kind": "ODO", "x_mm": x, "y_mm": y, "th_mrad": math.radians(do) * 1000, "v_mm_s": 0, "w_mrad_s": 0})

    def bam(self, tab=None, **kw):
        r = (tab or self.a).goi("/api/ctl/thoat", **dict({"xac_nhan": True}, **kw))
        return r.status_code, r.get_json()


class TestApi(Api):
    def test_bam_thi_gui_dung_mot_lan(self):
        ma, j = self.bam()
        self.assertEqual((ma, j["ok"]), (200, True))
        self.assertEqual([f[0::2] for f in self.link.frames()], [["EXIT"]])        # EXIT,<seq>: không tham số
        self.assertTrue(self.watch.snapshot()["theo_doi"])                         # mất nhịp sống thì PAUSE như GOTO

    def test_mat_nhip_song_thi_pause(self):
        self.watch.het_han_cap()                                                   # vừa cấp quyền: hạn 10 s
        self.bam()
        self.xe("RUN")
        self.t += 4
        self.xe("RUN")
        self.watch.tick()
        self.assertEqual(self.link.names(), ["EXIT", "PAUSE"])

    def test_cac_ly_do_khong_gui(self):
        self.assertEqual(self.bam(xac_nhan=False)[0], 400)                         # chưa qua hộp hỏi
        self.assertEqual(self.bam(self.b)[0], 423)                                 # không giữ quyền
        self.watch.khoa = True
        self.assertEqual(self.bam()[1]["ma_loi"], "KHOA")
        self.watch.khoa = False
        self.xe(do=0)
        self.assertEqual(self.bam()[1]["ma_loi"], "CHAN")                          # mũi vào tường
        self.xe(x=1300)
        self.assertIn("ngoài khung", self.bam()[1]["info"])
        for kw in ({"x": 0, "y": 0}, {"mode": "RUN"}, {"mode": "READY"}, {"loc": 0}):
            self.xe(**kw)
            self.assertEqual(self.bam()[1]["ma_loi"], "CLEAR", kw)
        self.xe()
        self.cmp_ = "Phòng trong xe khác bản đồ"
        self.assertEqual(self.bam()[1]["info"], self.cmp_)
        self.cmp_ = ""
        self.t += 5                                                                # $STA / $ODO cũ
        self.a.quyen("xin")
        self.assertEqual(self.bam()[0], 409)
        self.assertEqual(self.link.names(), [])

    def test_vat_can_api_tu_kiem_lai_luc_nhan_lenh(self):
        for xe, c in CA_THAT:
            for h in (o(*c), o(*c, "cản"), dict(o(*c), an=True), {"type": "rect", "points": o(*c)["points"], "width_mm": 5}):
                map_store.save_obstacles("default", [h], 1)
                self.xe(x=xe[0], y=xe[1], do=xe[2])
                ma, j = self.bam()
                self.assertEqual((ma, j["ma_loi"], j["info"]), (409, "CHAN", "có vật cản phía trước"), h)
                self.assertEqual(webapp.thoat_info(THAT)["di"], "VAT")
        self.assertEqual(self.link.names(), [])                                    # không gửi gì tới ESP
        map_store.save_obstacles("default", [], 2)                                 # xoá ô: mở lại
        self.assertEqual(webapp.thoat_info(THAT)["di"], "OK")
        self.assertTrue(self.bam()[1]["ok"])
        self.assertEqual(self.link.names(), ["EXIT"])

    def test_khong_doc_duoc_vat_can_thi_khoa(self):
        p = map_store._obstacle_file("default")
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("{hong", encoding="utf-8")
        d = webapp.thoat_info(THAT)
        self.assertEqual((d["di"], d["dam"], d["tot"]), ("VAT", [], None))
        self.assertEqual(self.bam()[1]["info"], "không đọc được vật cản của bản đồ")
        self.assertEqual(self.link.names(), [])

    def test_firmware_cu_bao_nap_va_khong_gui_lai(self):
        self.link.nak["EXIT"] = "UNK"
        _, j = self.bam()
        self.assertEqual((j["ok"], j["ma_loi"], j["info"]), (False, "UNK", ctl_lotrinh.EXIT_CU))
        self.assertEqual(webapp.thoat_info(THAT)["khoa"], ctl_lotrinh.EXIT_CU)
        self.assertEqual(self.bam()[0], 409)
        self.assertEqual(self.route.thoat("ca")["ma_loi"], "UNK")
        self.assertEqual(self.link.names(), ["EXIT"])
        self.frame("BOOT", 1, "1.8.3-bien", "NEW", "MAP")                          # đã nạp lại
        del self.link.nak["EXIT"]
        self.xe()
        self.assertTrue(self.bam()[1]["ok"])

    def test_lo_trinh_dang_pause_bi_huy_truoc_dang_chay_thi_tu_choi(self):
        self.xe("IDLE", 115, 125, 0)
        self.route._khung = None
        self.assertTrue(self.route.start_route("ca", ql.M(ql.A, ql.B))["ok"])
        self.xe("RUN")
        self.assertEqual(self.route.thoat("ca")["ma_loi"], "STATE")
        self.xe("IDLE")
        self.assertEqual(self.route.thoat("ca")["ma_loi"], "LO_TRINH")
        self.xe()
        self.assertTrue(self.bam()[1]["ok"])
        self.assertFalse(self.route.active())
        self.assertIsNotNone(self.route.tien_do_info())                            # giữ tiến độ
        n = len(self.link.names())
        for mode in ("RUN", "DONE"):                                               # chạy xong: lộ trình KHÔNG tự đi tiếp
            self.xe(mode)
            self.step()
        self.assertEqual(self.link.names()[n:], [])

    def test_chi_nut_cua_nguoi_dung_goi_exit(self):
        """Quét mã: "EXIT" chỉ được gửi trong LoTrinh.thoat, và chỉ api_ctl_thoat gọi hàm đó."""
        goc = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        gui, goi = [], []
        for n in sorted(os.listdir(goc)):
            if not n.endswith(".py"):
                continue
            with open(os.path.join(goc, n), encoding="utf-8") as fh:
                cay = ast.parse(fh.read())
            for ham in (h for h in ast.walk(cay) if isinstance(h, ast.FunctionDef)):
                for c in (c for c in ast.walk(ham) if isinstance(c, ast.Call) and isinstance(c.func, ast.Attribute)):
                    if any(isinstance(a, ast.Constant) and a.value == "EXIT" for a in c.args):
                        gui.append((n, ham.name))
                    if c.func.attr == "thoat":
                        goi.append((n, ham.name))
        self.assertEqual(gui, [("ctl_lotrinh.py", "thoat")])
        self.assertEqual(goi, [("app.py", "api_ctl_thoat")])

    def test_thong_tin_cho_trang(self):
        d = webapp.ctl_info(True)["thoat"]
        self.assertEqual((d["cho"], d["di"], d["dung_mm"], d["tot"], d["pose_s"]), ("OK", "OK", 230, (-162, 180), None))
        self.state.pose_xac_nhan()
        self.t += 1
        self.xe()
        self.assertEqual(webapp.thoat_info(THAT)["pose_s"], 1)
        self.xe(x=0, y=0)
        self.assertIsNone(webapp.thoat_info(THAT))
        self.frame("EVT", 5, "EXIT", "TOF", 87, -12)
        self.assertEqual(self.state.exit_now()["mm"], 87)
        ev = self.state.snapshot(0)["events"]
        self.assertTrue(any("RA KHỎI BIÊN: DỪNG vì TOF, đã đi 87 mm" in e["text"] and e["bad"] for e in ev), ev)


@unittest.skipIf(dom.MiniRacer is None, "khong co py_mini_racer – JS CHUA KIEM")
class TestTrang(cj.CtlBase):
    TT = ('{ cho: "OK", di: "OK", ra_mm: 210, dung_mm: 230, nhat: [[89, 271]], dam: [[136, 235]], tot: [-162, 180],'
          ' x_mm: 1061, y_mm: 728, pose_s: 12, khoa: "" }')

    def setUp(self):
        super().setUp()
        self.c.eval(dom._doc("static", "thoat_bien.js"))
        self.dat("{}")

    def dat(self, doi, khoa="false"):
        self.c.eval('ctlOnLive({ sta: { mode: "PAUSE", age_s: 0.1 }, ctl: Object.assign({}, CTL_ON, { khoa: %s, thoat: %s }) })'
                    % (khoa, "null" if doi is None else "Object.assign(%s, %s)" % (self.TT, doi)))

    def nut(self):
        return self.j('[document.getElementById("ctl-thoat").hidden, document.getElementById("ctl-thoat-nut").disabled,'
                      ' document.getElementById("ctl-thoat-ly").textContent]')

    def test_chu_va_khoa(self):
        self.assertEqual(self.nut(), [False, False, "Đi thẳng khoảng 230 mm · POSE cuối 12 giây trước"])
        for doi, chu in (('{ di: "WALL" }', "Xoay tay mũi xe về -162°"), ('{ cho: "NARROW" }', "Đẩy tay: không có hướng tự ra"),
                         ('{ cho: "ROOM" }', "Đẩy tay: xe ngoài khung phòng"), ('{ di: "WALL", tot: null }', "Đẩy tay: không có hướng tự ra"),
                         ('{ di: "VAT" }', "Khoá: có vật cản phía trước · xoay tay mũi xe về -162°"),
                         ('{ di: "VAT", tot: null }', "Khoá: có vật cản phía trước"),
                         ('{ di: "VAT", tot: null, loi: "không đọc được vật cản" }', "Khoá: không đọc được vật cản"),
                         ('{ khoa: "cần nạp bản mới" }', "Khoá: cần nạp bản mới")):
            self.dat(doi)
            self.assertEqual(self.nut(), [False, True, chu])
        self.dat("{}", "true")
        self.assertEqual(self.nut()[1:], [True, "Khoá: bấm Mở khoá"])
        self.dat(None)
        self.assertTrue(self.nut()[0])                                             # ngoài vùng chặn: ẩn
        self.c.eval("quyenLai = function () { return false; };")
        self.dat("{}")
        self.assertTrue(self.nut()[0])                                             # không giữ quyền: ẩn

    def test_hoi_roi_moi_gui(self):
        self.c.eval('__posts = []; __click("ctl-thoat-nut")')
        hoi = self.j('document.getElementById("ctl-ask").textContent')
        self.assertIn("Nhìn xe thật: vị trí và hướng trên bản đồ có đúng không?", hoi)
        self.assertIn("230 mm", hoi)
        self.assertIn("12 giây trước", hoi)
        self.assertEqual(self.j("__cmds()"), [])
        self.c.eval('__click("ctl-no")')
        self.assertEqual(self.j("__cmds()"), [])
        self.c.eval('__click("ctl-thoat-nut"); __click("ctl-yes")')
        self.assertEqual(self.j("__cmds()"), ["thoat"])
        self.assertTrue(self.j('__posts.filter(function (p) { return p[0] === "thoat"; })[0][1].xac_nhan'))

    # ------------------------------------------------------------------ hình: menu "Nón xe"
    def hinh(self, nap=True):
        """Mỗi lần fill / stroke của drawThoat: [loại, màu, α, độ dày, nét, số đỉnh, điểm đầu mm, điểm hai mm]."""
        return self.j("""(function () { var r = [], q = [], d = [], mm = function (a, b) { return canvasToMm(a, b).map(Math.round); };
          ctx.beginPath = function () { q = []; }; ctx.moveTo = ctx.lineTo = function (a, b) { q.push(mm(a, b)); };
          ctx.setLineDash = function (x) { d = x; };
          ctx.fill = function () { r.push(["fill", ctx.fillStyle, ctx.globalAlpha, 0, [], q.length, q[0], q[1]]); };
          ctx.stroke = function () { r.push(["stroke", ctx.strokeStyle, ctx.globalAlpha, ctx.lineWidth, d, q.length, q[0], q[1]]); };
          drawThoat(); return r; })()""")

    def menu(self, nho=None):
        """Nạp menu bánh răng, như mở trang với cấu hình đã lưu `nho`."""
        if nho is not None:
            self.c.eval("uiRemember('non-cam', %s);" % dom.json.dumps(nho))
        for f in ("quet_sua.js", "vitri.js", "lotrinh_ve.js"):
            self.c.eval(dom._doc("static", f))
        self.c.eval("nonGan(); ctlPose = { x_mm: 1061, y_mm: 728, th_mrad: %r };" % (math.radians(XE[2]) * 1000))

    def dat_o(self, i, v):
        bat = isinstance(v, bool)
        self.c.eval('var e = $("non-%s"); e.%s = %s; e.fire("%s", {});' % (i, "checked" if bat else "value", dom.json.dumps(v),
                    "change" if bat or i.endswith("net") else "input"))

    @staticmethod
    def quat(h):
        return [x[1:3] for x in h if x[0] == "fill"]

    @staticmethod
    def day(h):
        return [x[3] for x in h if x[0] == "stroke"]

    def test_mac_dinh_nhu_truoc_va_vach_duong_se_di(self):
        self.menu()
        ok, h = self.j("TH.ok"), self.hinh()
        self.assertEqual(self.quat(h), [[ok, .15], [ok, .35]])                     # nhạt rồi đậm, không viền
        self.assertEqual(self.day(h), [3, 3, 1.5])                                 # thân + đầu mũi tên, rồi vạch đường sẽ đi
        mui, di = h[2], h[-1]
        self.assertAlmostEqual(math.degrees(math.atan2(mui[7][1] - 728, mui[7][0] - 1061)), -162, delta=1)
        # vạch theo MŨI XE (−147,8°), dài đúng 230 mm, khác màu và mảnh hơn mũi tên
        self.assertAlmostEqual(math.degrees(math.atan2(di[7][1] - 728, di[7][0] - 1061)), XE[2], delta=1)
        self.assertAlmostEqual(math.hypot(di[7][0] - 1061, di[7][1] - 728), 230, delta=2)
        self.assertEqual(di[1], self.j("TH.fg"))
        self.assertNotEqual(di[1], mui[1])
        self.dat('{ di: "WALL" }')                                                 # chưa có quãng dự kiến: không vẽ vạch
        self.c.eval("ctlPose = { x_mm: 1061, y_mm: 728, th_mrad: 0 };")
        self.assertEqual(self.day(self.hinh()), [3, 3])

    def test_luu_cu_khong_mat_va_thieu_khoa_moi_thi_mac_dinh(self):
        md = {k: self.j("NON." + k) for k in ("dam", "nhat", "mui")}
        self.menu('{"that":{"hien":false,"mau":"#112233","alpha":0.4,"net":"cham"},"pose":{"hien":true,"mau":"","alpha":null,"net":"lien"}}')
        self.assertEqual(self.j("NON.that"), {"hien": False, "mau": "#112233", "alpha": .4, "net": "cham"})
        self.assertEqual(self.j("NON.pose.net"), "lien")
        self.assertEqual({k: self.j("NON." + k) for k in md}, md)
        self.dat_o("dam-mau", "#445566")                                           # lưu lại: phần cũ còn nguyên, cùng khoá cũ
        nho = dom.json.loads(self.c.eval("uiRecall('non-cam', '')"))
        self.assertEqual((nho["that"]["mau"], nho["that"]["hien"], nho["dam"]["mau"]), ("#112233", False, "#445566"))

    def test_luu_hong_bi_kep(self):
        self.menu('{"dam":{"alpha":9,"net":"la"},"nhat":{"alpha":-1,"net":"khong"},"mui":{"net":"khong","alpha":0.1},"that":{"net":"khong"}}')
        self.assertEqual(self.j("[NON.dam.alpha, NON.dam.net, NON.nhat.alpha, NON.nhat.net, NON.mui.net, NON.that.net]"),
                         [1, "lien", 0, "khong", "lien", "lien"])
        self.assertNotIn("alpha", self.j("NON.mui"))

    def test_tung_dong_mau_alpha_net(self):
        self.menu()
        ok = self.j("TH.ok")
        self.dat_o("dam-mau", "#112233")
        self.dat_o("dam-alpha", "50")
        self.dat_o("dam-net", "dut")
        h = self.hinh()
        self.assertEqual(self.quat(h), [[ok, .15], ["#112233", .5]])
        vien = [x for x in h if x[0] == "stroke"][0]
        self.assertEqual((vien[1], vien[3], vien[4]), ("#112233", 1.5, self.j('layerDash("dut", 1.5)')))
        self.dat_o("nhat-mau", "#223344")
        self.dat_o("nhat-alpha", "5")
        self.dat_o("nhat-net", "cham")
        self.assertEqual(self.quat(self.hinh())[0], ["#223344", .05])
        self.dat_o("mui-mau", "#334455")
        self.dat_o("mui-net", "cham")
        mui = [x for x in self.hinh() if x[3] == 3]
        self.assertEqual([(x[1], x[4]) for x in mui], [("#334455", self.j('layerDash("cham", 3)')), ("#334455", [])])
        muon = self.j("NON")
        self.c.eval("NON.dam = { hien: true, mau: '', alpha: null, net: 'khong' }; NON.mui = { hien: true, mau: '', net: 'lien' }; nonGan();")
        self.assertEqual(self.j("NON"), muon)                                      # tải lại trang: còn nguyên
        self.assertEqual(self.j('[$("non-dam-alpha").value, $("non-dam-net").value, $("non-mui-net").value]'), ["50", "dut", "cham"])

    def test_giao_dien_sang_toi(self):
        self.menu()
        self.c.eval("TH.ok = '#010203'; TH.fg = '#040506';")
        h = self.hinh()
        self.assertEqual({x[1] for x in h[:-1]}, {"#010203"})
        self.assertEqual(h[-1][1], "#040506")

    def test_an_hinh_khong_doi_nut(self):
        self.menu()
        self.dat("{}")
        nut, tt = self.nut(), self.j("ctlInfo.thoat")
        self.c.eval("ctlPose = { x_mm: 1061, y_mm: 728, th_mrad: %r };" % (math.radians(XE[2]) * 1000))
        for k, quat, day in (("dam", 1, [3, 3, 1.5]), ("nhat", 1, [3, 3, 1.5]), ("mui", 2, [1.5])):
            self.dat_o(k + "-hien", False)
            h = self.hinh()
            self.assertEqual((len(self.quat(h)), self.day(h)), (quat, day), k)
            self.c.eval("tbRender();")
            self.assertEqual(self.nut(), nut)
            self.dat_o(k + "-hien", True)
        self.c.eval("showCone = false; tbRender();")
        self.assertEqual(self.hinh(), [])
        self.assertEqual((self.nut(), self.j("ctlInfo.thoat")), (nut, tt))
        self.dat('{ di: "WALL" }')                                                 # lý do khoá cũng không đổi
        self.assertEqual(self.nut()[1:], [True, "Xoay tay mũi xe về -162°"])

    def test_hop_xac_nhan_hien_quat_khi_dang_an(self):
        self.menu()
        self.dat("{}")
        self.c.eval("ctlPose = { x_mm: 1061, y_mm: 728, th_mrad: %r }; __posts = []; showCone = false; NON.dam.hien = NON.mui.hien = false; NON.dam.alpha = 0;"
                    % (math.radians(XE[2]) * 1000))
        self.assertEqual(self.hinh(), [])
        self.c.eval('__click("ctl-thoat-nut")')
        h = self.hinh()
        self.assertEqual((self.quat(h), self.day(h)), ([[self.j("TH.ok"), .35]], [3, 3, 1.5]))   # α 0 cũng phải thấy; quạt nhạt vẫn ẩn
        self.assertEqual(self.j("[showCone, NON.dam.hien, NON.mui.hien, NON.dam.alpha]"), [False, False, False, 0])
        self.c.eval('__click("ctl-no")')
        self.assertEqual(self.hinh(), [])
        self.assertEqual(self.j("__cmds()"), [])
        self.c.eval('__click("ctl-thoat-nut"); __click("ctl-yes")')
        self.assertEqual((self.hinh(), self.j("__cmds()")), ([], ["thoat"]))
        self.c.eval('ctlAsk("Việc khác?", "Có", "duoi", function () {});')         # hộp hỏi khác: không hiện
        self.assertEqual(self.hinh(), [])

    def test_mau_xem_truoc_khi_chinh(self):
        self.menu()
        self.c.eval('ctlInfo.thoat = null; setPanel("show", false); var __k = []; tbVe = function (t, ds) { __k.push(ds); };')
        self.dat_o("nhat-alpha", "20")
        self.c.eval("__k = []; draw();")
        self.assertEqual(self.j("__k"), [["nhat"]])
        self.c.eval('setPanel("ctl", false); __k = []; draw();')
        self.assertEqual(self.j("__k"), [])

    def test_ve_khong_loi(self):
        self.c.eval("drawThoat();")
        self.dat('{ tot: null, dam: [], nhat: [] }')
        self.c.eval("drawThoat();")


if __name__ == "__main__":
    unittest.main()
