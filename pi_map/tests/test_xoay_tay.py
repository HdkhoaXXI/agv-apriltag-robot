# -*- coding: utf-8 -*-
"""Nút "Xoay tại chỗ" (thử nghiệm, 29/12/2026): ngưỡng 200 / 350 mm, vật cản, API, trang. Không chạm ESP thật."""
import json
import re
from pathlib import Path
import tempfile
import time
import unittest

import app as webapp
import ctl_lotrinh
import esp_ctl
import map_store
import test_ctl_js as cj
import test_js_dom as dom
import test_quyen_lai as ql
import test_vitri as vt
import xoay_tay as X
from agvlink import protocol
from test_thoat_bien import THAT

XMAX = 1240                                                       # biên +x của phòng thử thực tế


def tu_dong(x0, y0):
    """Ô vật cản, mép trái x0 (nét 1 mm: phần chặn lấn ra 0,5 mm)."""
    return {"type": "rect", "points": [[x0, y0], [x0 + 250, y0 + 250]], "width_mm": 1, "tu_dong": "ToF"}


class TestLoi(unittest.TestCase):
    def xem(self, cach, cap=200, hinh=(), y=0):
        return X.Xem().xem(THAT, XMAX - cach, y, hinh, cap)

    def test_hang_so_lay_tu_firmware(self):
        self.assertEqual((X.TAY_MM, X.QUAY_MM), (200, 350))

    def test_nguong_199_200_349_350(self):
        for cach, moi, cu in ((199, False, False), (200, True, False), (252, True, False), (349, True, False), (350, True, True)):
            a, b = self.xem(cach), self.xem(cach, None)
            self.assertEqual((not a["ly"], not b["ly"]), (moi, cu), cach)
            self.assertEqual((a["cach_mm"], a["min_mm"], a["tay"], b["min_mm"], b["tay"]), (cach, 200, True, 350, False))
            for d in (a, b):
                self.assertIn(f"{cach} mm" if d["ly"] else "", d["ly"])
        self.assertEqual(self.xem(252, None)["ly"], "cách biên 252 mm, cần ≥ 350 mm (firmware cũ, cần bản 1.8.4-xoay)")
        self.assertEqual(self.xem(199.6)["cach_mm"], 199)          # không làm tròn lên thành "200 mm, cần ≥ 200 mm"
        self.assertIn("ngoài khung phòng", self.xem(-5)["ly"])

    def test_hinh_cam_cung_nguong(self):
        x = X.Xem()                                                # hình cấm (-10..1240, 1250..1750)
        self.assertEqual([bool(x.xem(THAT, 600, 1250 - c, (), 200)["ly"]) for c in (199, 200)], [True, False])

    def test_vat_can_trong_200_mm_thi_khoa(self):
        for cap in (200, None):
            for cach, khoa in ((199, True), (200, False)):
                d = X.Xem().xem(THAT, 0, 0, [dict(tu_dong(cach, -100), width_mm=0)], cap)
                self.assertEqual((bool(d["ly"]), d["vat_mm"]), (khoa, cach), cap)
        self.assertEqual(X.Xem().xem(THAT, 0, 0, [tu_dong(-100, -100)], 200)["vat_mm"], 0)       # xe đang ở trong ô
        self.assertIn("không đọc được", X.Xem().xem(THAT, 0, 0, None, 200)["ly"])

    def test_doi_vat_can_tinh_lai_ngay(self):
        x = X.Xem()
        self.assertEqual([bool(x.xem(THAT, 0, 0, h, 200)["ly"]) for h in ([], [tu_dong(100, 0)], [])], [False, True, False])


class TestApi(ql.Base):
    def setUp(self):
        super().setUp()
        for ten, moi in (("khung_dung", lambda: THAT), ("XOAY_TAY", X.Xem())):
            self.addCleanup(setattr, webapp, ten, getattr(webapp, ten))
            setattr(webapp, ten, moi)
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.addCleanup(setattr, map_store, "USER_DIR", map_store.USER_DIR)
        map_store.USER_DIR = Path(d.name)
        self.route.chi_mo_phong = lambda khung=None: ""
        self.a.quyen("xin")
        self.cap()
        self.xe()

    def cap(self):
        self.frame("EVT", 1, "CAP", "TURN_TAY", 200)

    def xe(self, cach=252, mode="IDLE", loc=2):
        self.t += .5
        self.state.apply({"kind": "STA", "mode": mode, "loc": loc})
        self.state.apply({"kind": "ODO", "x_mm": XMAX - cach, "y_mm": 0, "th_mrad": 0, "v_mm_s": 0, "w_mrad_s": 0})

    def bam(self, tab=None, goc=90):
        r = (tab or self.a).goi("/api/ctl/xoay_tay", goc=goc)
        return r.status_code, r.get_json()

    def khung(self):
        return [[f[0]] + f[2:] for f in self.link.frames()]

    def test_gui_dung_mot_turn_co_tay(self):
        ma, j = self.bam()
        self.assertEqual((ma, j["ok"], j["lo_trinh"]["quay"], j["lo_trinh"]["diem"]), (200, True, 90, []))
        self.assertEqual(self.khung(), [["TURN", "1571", "TAY"]])
        self.assertTrue(self.watch.snapshot()["theo_doi"])           # mất nhịp sống thì PAUSE như mọi lệnh chạy
        self.assertFalse(self.bam()[1]["ok"])                       # bấm lần nữa khi đang quay: không gửi
        self.assertEqual(len(self.khung()), 1)

    def test_nguong_va_firmware_cu(self):
        for cach, ok in ((199, False), (200, True), (349, True), (350, True)):
            self.xe(cach)
            self.assertEqual(webapp.xoay_tay_info(THAT)["ly"] == "", ok, cach)
        self.xe(199)
        ma, j = self.bam()
        self.assertEqual((ma, j["ma_loi"], j["info"]), (409, "CHAN", "cách biên 199 mm, cần ≥ 200 mm"))
        self.frame("BOOT", 1, "1.8.3-bien", "NEW", "MAP")             # nạp lại bản cũ: không còn CAP
        self.xe(349)
        ma, j = self.bam()
        self.assertEqual(ma, 409)
        self.assertIn("cách biên 349 mm, cần ≥ 350 mm (firmware cũ", j["info"])
        self.assertEqual(self.khung(), [])
        self.xe(350)
        self.assertTrue(self.bam()[1]["ok"])
        self.assertEqual(self.khung(), [["TURN", "1571"]])            # y hệt lệnh cũ, bản cũ hiểu được

    def test_mat_esp_sock_thi_coi_nhu_chua_biet(self):
        self.state.clear_room()
        self.assertFalse(webapp.xoay_tay_info(THAT)["tay"])
        self.cap()
        self.assertTrue(webapp.xoay_tay_info(THAT)["tay"])
        self.assertFalse(any("CAP" in e["text"] for e in self.state.snapshot(0)["events"]))

    def test_nut_xoay_o_moc_va_lo_trinh_khong_kem_tay(self):
        self.assertTrue(self.a.goi("/api/ctl/xoay", goc=90).get_json()["ok"])
        self.assertEqual(self.khung(), [["TURN", "1571"]])

    def test_cac_ly_do_khong_gui(self):
        for goc in (0, None, 181, -181, "90", 1.5, True):
            self.assertEqual(self.bam(goc=goc)[0], 400, goc)
        self.assertEqual(self.bam(self.b)[0], 423)                    # không giữ quyền
        map_store.save_obstacles("default", [tu_dong(XMAX - 252 - 350, -100)], 1)      # mép ô cách tâm xe 100 mm, trừ nửa nét
        self.xe()
        self.assertEqual(self.bam()[1]["info"], "vật cản trên bản đồ cách 99 mm, cần ≥ 200 mm")
        map_store.save_obstacles("default", [], 2)
        for kw in ({"mode": "RUN"}, {"mode": "PAUSE"}, {"loc": 0}):
            self.xe(**kw)
            self.assertFalse(self.bam()[1]["ok"], kw)
        self.xe()
        self.watch.khoa = True
        self.assertEqual(self.bam()[1]["ma_loi"], "KHOA")
        self.watch.khoa = False
        self.route.chi_mo_phong = lambda khung=None: "phòng khác"
        self.assertEqual(self.bam()[1]["info"], "phòng khác")
        self.assertEqual(self.link.names(), [])
        p = map_store._obstacle_file("default")
        p.write_text("{hong", encoding="utf-8")
        self.assertIn("không đọc được", webapp.xoay_tay_info(THAT)["ly"])

    def test_nam_trong_du_lieu_live(self):
        d = json.loads(json.dumps(webapp.ctl_info(True)["xoay_tay"]))
        self.assertEqual(d, {"cach_mm": 252, "vat_mm": None, "min_mm": 200, "tay": True, "ly": "", "max_do": 180, "rad_s": 1.5, "quay": None})


class EspQuay(vt.EspGia):
    """Trả lời `wtay` như cmdWtay của t08_path.cpp: tâm xe 169 mm, vmax 200."""
    kieu = ""

    def _run(self):
        while not self._stop.is_set():
            try:
                c, _ = self.srv.accept()
            except OSError:
                continue
            c.settimeout(1.0)
            line = c.recv(200)
            self.rx.append(line)
            so = line.split()[1].decode()
            w = 86 if so == "def" else int(so)
            if self.kieu != "im":
                c.sendall(protocol.build("LOG", 1, {"tu_choi": f"wtay: `{so}` khong hop le hoac ngoai 30..200 do/s - KHONG doi (hien 86)",
                          "run": "wtay: dang RUN - khong doi toc do quay giua chang"}.get(self.kieu)
                          or f"wtay {w} do/s (chi trong RAM); chay that {min(w, 135.6):.1f} do/s (vmax 200; tam xe 169.0 mm)"))
            time.sleep(0.4 if self.kieu == "im" else 0.05)
            c.close()


class TestNhieuVong(TestApi):
    """Quay nhiều vòng (firmware 1.8.5-quay). Kế thừa cả bài của bản ±180: có CAP mới thì các luật cũ vẫn đúng."""
    HAN_MS = 637907                                                   # turnTayHanMs(100 vòng) ở 86 °/s

    def cap(self):
        super().cap()
        self.frame("EVT", 1, "CAP", "TURN_MAX", 628319)

    def test_nam_trong_du_lieu_live(self):
        self.assertEqual(webapp.ctl_info(True)["xoay_tay"]["max_do"], 36000)

    def test_cac_ly_do_khong_gui(self):
        for goc in (0, None, 36001, -36001, "90", 1.5, True):
            self.assertEqual(self.bam(goc=goc)[0], 400, goc)
        self.assertEqual(self.khung(), [])

    def test_hang_so_khop_firmware(self):
        cfg = X.tuong_phong._CONFIG_H.read_text(encoding="utf-8")
        self.assertEqual(int(re.search(r"TURN_TAY_MAX_MRAD = (\d+)", cfg)[1]), esp_ctl.TURN_TAY_MAX_MRAD)
        self.assertEqual(int(re.search(r"TURN_MAX_MRAD = (\d+)", cfg)[1]), esp_ctl.TURN_MAX_MRAD)
        self.assertEqual((ctl_lotrinh.mrad(X.MAX_DO), X.max_do(200, 628319)), (esp_ctl.TURN_TAY_MAX_MRAD, 36000))
        self.assertEqual([X.max_do(*c) for c in ((None, 628319), (200, None), (200, 12566))], [180, 180, 720])
        self.assertEqual(float(re.search(r"W_MAX_RAD_S = ([\d.]+)f", cfg)[1]), X.W_MAX_RAD_S)
        self.assertEqual(float(re.search(r" V_MAX_M_S = ([\d.]+)f", cfg)[1]) * 1000, X.V_MD_MM_S)
        self.assertGreater(ctl_lotrinh.TAY_HAN_MAX_S * 1000, X.tuong_phong.hang_so_fw("TURN_TAY_HAN_MAX_MS"))
        self.assertGreater(ctl_lotrinh.TAY_THEM_S, 0)

    def test_180_181_720_36000_hai_chieu(self):
        for goc, mrad in ((180, 3142), (181, 3159), (720, 12566), (36000, 628319)):
            for dau in (1, -1):
                self.xe(1052)
                ma, j = self.bam(goc=dau * goc)
                self.assertEqual((ma, j["ok"]), (200, True), goc)
                self.assertEqual(self.khung()[-1], ["TURN", str(dau * mrad), "TAY"])
                self.quay(1)
                self.frame("EVT", 1, "TURN_DONE", dau * mrad, dau * mrad + 3, 3)
                self.buoc("DONE")
                self.assertEqual([self.route.snapshot()[k] for k in ("chay", "xong")], [False, True])
        self.assertEqual(len(self.khung()), 8)

    def test_duong_khac_van_180(self):
        for goc in (181, -181, 720):
            self.assertEqual(self.a.goi("/api/ctl/xoay", goc=goc).status_code, 400)
            self.assertEqual(self.route.xoay_ngay("ca", goc)["ma_loi"], "RANGE")
            self.assertIsNone(ctl_lotrinh.moc({"i": 7, "j": 4, "xoay": goc}, esp_ctl.cell_center))
        for args in ((3143,), (-3143,), (628320, "TAY"), (-628320, "TAY"), (3159, "XYZ")):
            self.assertEqual(self.ctl.command("TURN", *args)["ma_loi"], "CAM", args)
        self.assertEqual(self.khung(), [])

    def test_firmware_cu_giu_180(self):
        self.frame("BOOT", 1, "1.8.4-xoay", "NEW", "MAP")
        self.frame("EVT", 1, "CAP", "TURN_TAY", 200)                  # 1.8.4: có TAY nhưng chưa có TURN_MAX
        self.xe()
        for goc in (181, -720):
            ma, j = self.bam(goc=goc)
            self.assertEqual(ma, 400)
            self.assertIn("firmware cũ", j["info"])
        self.assertEqual(self.khung(), [])
        self.assertTrue(self.bam(goc=180)[1]["ok"])

    # ---------- tốc độ quay ----------
    def w(self, dat=86, that=860, tran=200):
        self.frame("EVT", 1, "TAY_W", dat, that, tran)

    def dat_w(self, tab=None, **kw):
        r = (tab or self.a).goi("/api/ctl/toc_do_quay", **kw)
        return r.status_code, r.get_json()

    def test_toc_do_quay_bien_va_ngoai_bien(self):
        esp = EspQuay(self.tmp.name)
        self.addCleanup(esp.close)
        lenh, self.watch.client = self.watch.client, esp_ctl.EspCtl(esp.path, timeout_s=0.3)
        self.assertEqual((esp_ctl.QUAY_MIN, esp_ctl.QUAY_MD, esp_ctl.QUAY_MAX), (30, 86, 200))
        self.assertEqual(self.dat_w(do_s=86)[0], 409)                  # chưa nghe TAY_W = firmware cũ
        self.w()
        for so, that in ((30, 30.0), (86, 86.0), (200, 135.6)):
            ma, j = self.dat_w(do_s=so)
            self.assertEqual((ma, j["ok"], j["so"], j["that"]), (200, True, so, that))
        self.assertEqual(self.dat_w(mac_dinh=True)[1]["so"], 86)
        self.assertEqual(esp.rx, [b"wtay 30\n", b"wtay 86\n", b"wtay 200\n", b"wtay def\n"])
        for so in (29, 201, 0, -86, 86.0, "86", None, True):
            self.assertEqual(self.dat_w(do_s=so)[0], 400, so)
        self.w(tran=150)                                               # trần theo xe, không theo mã web
        self.assertEqual(self.dat_w(do_s=151)[0], 400)
        for mode in ("RUN", "PAUSE"):
            self.xe(mode=mode)
            self.assertEqual(self.dat_w(do_s=86)[0], 409)
        self.xe()
        self.assertEqual(self.dat_w(self.b, do_s=86)[0], 423)
        self.t += 2
        self.a.nhip()
        self.assertEqual(self.dat_w(do_s=86)[1]["info"], "mất liên kết với xe")
        self.assertEqual(len(esp.rx), 4)
        self.xe()
        for kieu, ma_loi in (("tu_choi", "TU_CHOI"), ("run", "STATE"), ("im", "TIMEOUT")):
            esp.kieu = kieu
            self.assertEqual(self.dat_w(do_s=90)[1]["ma_loi"], ma_loi)
        self.watch.client = lenh

    def test_toc_do_quay_trong_live_va_khoi_dong_lai(self):
        self.assertIsNone(webapp.xoay_tay_info(THAT)["quay"])
        self.w(200, 1356)
        d = webapp.xoay_tay_info(THAT)
        self.assertEqual(d["quay"], {"dat": 200, "that": 135.6, "tran": 200, "min": 30, "md": 86})
        self.assertAlmostEqual(d["rad_s"], 2.367, 3)
        self.assertFalse(any("TAY_W" in e["text"] for e in self.state.snapshot(0)["events"]))
        self.frame("BOOT", 1, "1.8.5-quay", "NEW", "MAP")
        self.assertIsNone(webapp.xoay_tay_info(THAT)["quay"])
        self.w()
        self.assertEqual(webapp.xoay_tay_info(THAT)["quay"]["dat"], 86)

    def test_gyro_hong_giua_luc_quay_thi_doi_pose(self):
        for why in ("GYRO_SAT", "GYRO_BAD"):
            self.bat()
            self.quay(20)
            self.frame("EVT", 1, "PAUSE", why, 0)
            self.buoc("PAUSE")
            self.assertTrue(self.route.snapshot()["tam_dung"])
            self.assertEqual(self.state.can_pose_vi(), why)
            self.route.command("STOP", "ca")
            self.watch.khoa = False
            self.buoc("IDLE")

    # ---------- đang quay ----------
    def buoc(self, mode, dt=.5, hb=True):
        self.t += dt
        if hb:
            self.a.nhip()
        self.state.apply({"kind": "STA", "mode": mode, "loc": 2})
        self.route.tick()
        self.watch.tick()

    def quay(self, giay):
        for _ in range(int(giay * 2)):
            self.buoc("RUN")

    def bat(self, goc=36000, han=HAN_MS):
        self.xe(1052)
        self.assertTrue(self.bam(goc=goc)[1]["ok"])
        if han:
            self.frame("EVT", 1, "TURN_HAN", han)

    def test_cho_lau_hon_han_cua_firmware(self):
        for han, cho_s in ((self.HAN_MS, 637.9), (None, 1900)):       # mất khung TURN_HAN: chờ theo trần cứng
            self.bat(han=han)
            self.quay(cho_s + 5)
            self.assertTrue(self.route.active(), han)
            self.quay(10)
            self.assertFalse(self.route.active(), han)
            self.assertIn("TURN hết giờ", self.route.snapshot()["ly_do"])
            self.buoc("IDLE")

    def test_firmware_het_han_thi_huy(self):
        self.bat()
        self.quay(3)
        self.frame("EVT", 1, "PAUSE", "TIMEOUT", 0)
        self.buoc("PAUSE")
        self.assertFalse(self.route.active())
        self.assertIn("TIMEOUT", self.route.snapshot()["ly_do"])

    def test_pause_go_nhan_han_moi(self):
        self.bat(goc=7200, han=135000)
        self.quay(60)
        self.assertTrue(self.a.goi("/api/ctl/pause").get_json()["ok"])
        self.frame("EVT", 1, "PAUSE", "USER", 0)
        for _ in range(2000):                                         # dừng 1000 s không tính vào hạn
            self.buoc("PAUSE")
        self.assertTrue(self.route.snapshot()["tam_dung"])
        self.assertTrue(self.route.command("GO", "ca")["ok"])
        self.frame("EVT", 1, "TURN_HAN", 300000)                      # firmware tính lại (vd tốc độ bị đặt chậm hơn)
        self.quay(305)
        self.assertTrue(self.route.active())
        self.quay(10)
        self.assertFalse(self.route.active())
        self.assertEqual([k[0] for k in self.khung()], ["TURN", "PAUSE", "GO"])

    def test_stop_stall_mat_lien_ket_mat_nhip(self):
        self.bat()
        self.quay(20)
        self.assertTrue(self.b.goi("/api/ctl/stop").get_json()["ok"])         # tab không giữ quyền cũng STOP được
        self.assertFalse(self.route.active())
        for why in ("STALL_L", "LINK", "BOUNDS", "BUMP", "BATT", "BAT3S"):
            self.watch.khoa = False
            self.buoc("IDLE")
            self.bat()
            self.quay(20)
            n = len(self.khung())
            self.frame("EVT", 1, "PAUSE", why, 0)
            self.buoc("PAUSE")
            for _ in range(20):
                self.buoc("PAUSE")
            self.assertTrue(self.route.snapshot()["tam_dung"], why)
            self.assertEqual(len(self.khung()), n, why)                       # không tự chạy lại
            self.route.command("STOP", "ca")
        self.watch.khoa = False
        self.buoc("IDLE")
        self.bat()
        self.quay(20)
        for _ in range(8):
            self.buoc("RUN", hb=False)
        self.assertEqual(self.khung()[-1][0], "PAUSE")                        # mất nhịp sống > 3 s
        self.assertFalse(self.route.active())


@unittest.skipIf(dom.MiniRacer is None, "khong co py_mini_racer – JS CHUA KIEM")
class TestTrang(cj.CtlBase):
    def setUp(self):
        super().setUp()
        self.c.eval(dom._doc("static", "xoay_tay.js"))
        self.c.eval('ctlConfirmClose(); document.getElementById("ctl-xt-o").value = "90"')
        self.live()

    def live(self, cach=252, tay="true", ly="", mode="IDLE", khoa="false", max_do=180, rad_s=1.5, quay="null"):
        self.c.eval("ctlOnLive({ sta: { mode: '%s', age_s: 0.1 }, ctl: Object.assign({}, CTL_ON, { khoa: %s, toc_do: { mm_s: 140, tran: 200, tran_md: 200, ly: '',"
                    " min: 40, max: 300, buoc: 10, khoa: false }, xoay_tay: { cach_mm: %d, vat_mm: null, min_mm: %s ? 200 : 350, tay: %s, ly: '%s', max_do: %d,"
                    " rad_s: %s, quay: %s } }) })" % (mode, khoa, cach, tay, tay, ly, max_do, rad_s, quay))

    def nut(self):
        return self.j('[!!document.getElementById("ctl-xt-nut").disabled, document.getElementById("ctl-xt-ly").textContent]')

    def hop(self):
        return self.j('[!!document.getElementById("ctl-confirm").hidden, document.getElementById("ctl-ask").textContent]')

    def go(self, v):
        self.c.eval('document.getElementById("ctl-xt-o").value = "%s"; document.getElementById("ctl-xt-o").fire("input", {})' % v)

    def lenh(self):
        return self.j("__posts.filter(function (p) { return p[0] !== 'heartbeat'; }).map(function (p) { return [p[0], p[1].goc]; })")

    def test_hoi_roi_moi_gui_dung_mot_lan(self):
        self.assertEqual(self.nut(), [False, "Cách biên 252 mm, cần ≥ 200 mm, tối đa 180° (firmware cũ)"])
        self.c.eval('__click("ctl-xt-nut")')
        self.assertEqual(self.hop(), [False, "Xe quay tại chỗ +90° (ngược chiều kim đồng hồ) từ hướng đang đứng?\nCách biên gần nhất 252 mm."
                                             "\nSát biên: nhìn quanh xe, ToF không dừng xe khi quay"])
        self.assertEqual(self.lenh(), [])
        self.c.eval('__click("ctl-yes"); __click("ctl-yes")')
        self.assertEqual(self.lenh(), [["xoay_tay", 90]])
        self.assertEqual(self.j("[ctlList.length, __edits()]"), [0, []])          # không đụng lộ trình

    def test_huy_khong_gui(self):
        self.c.eval('__click("ctl-xt-nut"); __click("ctl-no"); __click("ctl-yes")')
        self.assertEqual((self.hop()[0], self.lenh()), (True, []))

    def test_dong_sat_bien_chi_khi_duoi_350(self):
        self.go("-45")
        for cach, co in ((349, True), (350, False)):
            self.live(cach)
            self.c.eval('__click("ctl-xt-nut")')
            chu = self.hop()[1]
            self.assertIn("-45° (cùng chiều kim đồng hồ)", chu)
            self.assertEqual("Sát biên" in chu, co, cach)
            self.c.eval('__click("ctl-no")')

    def test_nut_mo_kem_ly_do(self):
        self.live(199, ly="cách biên 199 mm, cần ≥ 200 mm")
        self.assertEqual(self.nut(), [True, "Khoá: cách biên 199 mm, cần ≥ 200 mm"])
        self.c.eval('__click("ctl-xt-nut")')
        self.assertTrue(self.hop()[0])
        self.live(400, "false")
        self.assertEqual(self.nut(), [False, "Cách biên 400 mm, cần ≥ 350 mm, tối đa 180° (firmware cũ)"])
        for v, ly in (("0", "góc 0"), ("", "chưa nhập góc"), ("181", "góc phải nguyên, ±180 (firmware cũ)")):
            self.go(v)
            self.assertEqual(self.nut(), [True, "Khoá: " + ly])
        self.go("90")
        self.live(mode="RUN")
        self.assertEqual(self.nut(), [True, "Khoá: xe đang RUN"])
        self.live(khoa="true")
        self.assertEqual(self.nut(), [True, "Khoá: bấm Mở khoá"])

    def test_nhieu_vong(self):
        self.live(1052, max_do=36000)
        self.assertEqual(self.nut(), [False, "Cách biên 1052 mm, cần ≥ 200 mm"])
        for goc, chu in (("360", None), ("361", "1 vòng, ước tính khoảng 5 giây"), ("-720", "2 vòng, ước tính khoảng 9 giây"),
                         ("36000", "100 vòng, ước tính khoảng 7 phút 0 giây")):
            self.go(goc)
            self.c.eval('__click("ctl-xt-nut")')
            hoi = self.hop()[1]
            self.assertEqual("ToF KHÔNG dừng xe khi đang quay" in hoi, bool(chu), goc)
            self.assertIn(chu or "", hoi)
            self.c.eval('__click("ctl-no")')
        for v in ("36001", "-36001", "720.5"):
            self.go(v)
            self.assertEqual(self.nut(), [True, "Khoá: góc phải nguyên, ±36000"])
            self.c.eval('__click("ctl-xt-nut")')
            self.assertTrue(self.hop()[0])
        self.go("-36000")
        self.c.eval('__click("ctl-xt-nut")')
        self.live(1052, max_do=180)                               # firmware vừa đổi về bản cũ trong lúc hỏi
        self.c.eval('__click("ctl-yes")')
        self.assertEqual(self.lenh(), [])
        self.live(1052, max_do=36000)
        self.c.eval('__click("ctl-xt-nut"); __click("ctl-yes")')
        self.assertEqual(self.lenh(), [["xoay_tay", -36000]])

    def test_toc_do_quay(self):
        q = "{ dat: %d, that: %s, tran: 200, min: 30, md: 86 }"
        el = lambda i, k="textContent": self.j('document.getElementById("ctl-xw%s").%s' % (i, k))
        gui = lambda: self.j("__posts.filter(p => p[0] === 'toc_do_quay').map(p => [p[1].do_s || 0, !!p[1].mac_dinh])")
        self.live()                                               # firmware cũ
        self.assertEqual((el("-o", "disabled"), el("-note")), (True, "Khoá: firmware cũ, cần bản 1.8.5-quay"))
        self.live(max_do=36000, quay=q % (86, 86))
        self.assertEqual((el("-o", "disabled"), el(""), el("-note")), (False, "86", "30…200, mặc định 86; tắt xe thì về mặc định"))
        for sai in ("29", "201", "86.5", "NaN"):
            self.c.eval("xwGui(%s)" % sai)
            self.assertIn("Lỗi", el("-note"), sai)
        self.assertEqual(gui(), [])
        self.c.eval("__reply = { ok: true, so: 200, that: 135.6 }; xwGui(200)")
        self.assertEqual(el("-note"), "Đã đặt 200°/s. Chạy thật 136°/s: trần xe 200 mm/s")
        self.go("36000")                                          # thời gian theo tốc độ THẬT, không theo số đặt
        self.c.eval('__click("ctl-xt-nut")')
        self.assertIn("Tốc độ quay 136°/s (đặt 200, trần xe 200 mm/s)\n100 vòng, ước tính khoảng 4 phút 26 giây.", self.hop()[1])
        self.c.eval('__click("ctl-no"); __reply = { ok: true, so: 86, that: 86 }; __click("ctl-xw-md")')
        self.assertEqual((gui(), el("-note")), ([[200, False], [0, True]], "Đã đặt 86°/s"))
        self.live(max_do=36000, quay=q % (30, 45.8))
        self.assertIn("Chạy thật 46°/s: bánh chậm nhất 40 mm/s", el("-note"))
        for mode in ("RUN", "PAUSE"):
            self.live(mode=mode, max_do=36000, quay=q % (86, 86))
            self.assertEqual((el("-o", "disabled"), el("-dat", "disabled"), el("-md", "disabled"), el("-note")), (True, True, True, "Khoá: xe đang " + mode))
            self.c.eval("xwGui(100)")
        self.assertEqual(len(gui()), 2)

    def test_o_goc_khoa_khi_chay(self):
        for mode, khoa in (("IDLE", False), ("RUN", True), ("PAUSE", True)):
            self.live(mode=mode)
            self.assertEqual(self.j('!!document.getElementById("ctl-xt-o").disabled'), khoa, mode)

    def test_trang_thai_doi_luc_dang_hoi_thi_khong_gui(self):
        for kw in ({"cach": 199, "ly": "cách biên 199 mm, cần ≥ 200 mm"}, {"mode": "RUN"}, {"khoa": "true"}):
            self.live()
            self.c.eval('__click("ctl-xt-nut")')
            self.assertFalse(self.hop()[0], kw)
            self.live(**kw)
            self.c.eval('__click("ctl-yes")')
            self.assertEqual(self.lenh(), [], kw)


if __name__ == "__main__":
    unittest.main()
