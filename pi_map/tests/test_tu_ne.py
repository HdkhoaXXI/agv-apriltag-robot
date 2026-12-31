# -*- coding: utf-8 -*-
"""TỰ NÉ (2.8.0) + ô vật cản theo số đo ToF + viền + tốc độ của lượt. Máy chủ ESP giả, đồng hồ giả, thư mục tạm."""
import json
import math
import pathlib
import unittest

import test_lap_duong as ld             # NeBase: ESP giả + lập đường
import test_ctl_js as cj
import test_js_dom as dom
import test_quyen_lai as ql

import app as webapp
import esp_ctl
import esp_frames
import lap_duong as L
import map_store
import quyen_thu
import tu_ne
import vat_tu_dong as V
from agvlink import protocol


class Base(ld.NeBase):
    HINH = []

    def setUp(self):
        super().setUp()
        self.cfg = {"bat": True, "cho_s": 3.0}
        self.route.attach_ne(lambda ban_do: self.cfg)
        self.assertTrue(self.di([(7, 4)])["ok"])          # xe ở (3, 4), đi thẳng +x

    def bao(self, mode, o=(4, 4), dx=0, dy=0, th=0.0, err="0", loc=1, tick=True):
        x, y = L.tam(o)
        self.t += 0.4
        self.state.apply({"kind": "ODO", "t_ms": 1, "x_mm": x + dx, "y_mm": y + dy, "th_mrad": th})
        self.state.apply({"kind": "STA", "mode": mode, "loc": loc, "err_hex": err})
        if tick:
            self.step(0.0)

    def tof(self, o=(4, 4), vat=(5, 4), ly_do="", **kw):
        """Xe đang chạy thì ToF dừng xe; máy chủ thêm ô `vat` (như app.vat_can_tu_dong)."""
        self.bao("RUN", o, **kw)
        if vat and not ly_do and vat not in [L.o_tof(h) for h in self.hinh]:
            self.hinh = self.hinh + [V.hinh_moi(self.hinh, vat, "ToF", "10:00", webapp.time.time())]
        self.frame("EVT", 1, "PAUSE", "TOF", 1)
        self.route.bao_vat("TOF", vat, ly_do)
        self.bao("PAUSE", o, err="4", **kw)

    def cho(self, giay, o=(4, 4), err="4", **kw):
        for _ in range(round(giay / 0.4)):
            self.bao("PAUSE", o, err=err, **kw)

    def su(self):
        return [r["su_kien"] for r in self.rows()]

    def dung(self, chu):
        s = self.snap()
        self.assertEqual((self.link.names(), s["chay"], s["tam_dung"], s["ne"]), (["GOTO"], True, True, None))
        self.assertIn(chu, s["ne_ly"])
        self.cho(9)                                          # không tự thử lại
        self.assertEqual(self.link.names(), ["GOTO"])
        self.assertEqual(self.su()[-1], "NE_HET_DUONG")


class TestTuNe(Base):
    def test_tat_tick_thi_nhu_cu(self):
        self.cfg["bat"] = False
        self.tof()
        self.cho(12)
        s = self.snap()
        self.assertEqual((self.link.names(), s["chay"], s["tam_dung"], s["ne"], s["ne_n"]), (["GOTO"], True, True, None, 0))
        self.route.command("STOP", "w1")
        self.assertFalse([n for n in self.notes() if "Tự né" in n])
        self.assertNotIn("TONG_NE", self.su())

    def test_mac_dinh_tat(self):
        self.route.attach_ne(None)
        self.tof()
        self.cho(12)
        self.assertEqual(self.link.names(), ["GOTO"])

    def test_dem_nguoc_roi_con_vat_thi_di_vong(self):
        self.tof()
        self.assertAlmostEqual(self.snap()["ne"]["con_s"], 3.0)
        self.cho(2.4)
        self.assertEqual((self.link.names(), self.snap()["ne"]["con_s"]), (["GOTO"], 0.6))
        self.cho(0.8)
        self.assertEqual(self.link.names(), ["GOTO", "GOTO"])
        self.assertEqual(self.o_goto()[-1], (4, 5))              # sang ngang, không phải ô trước mặt; ô kề ô vật đi được
        s = self.snap()
        self.assertEqual((s["chay"], s["ne"], s["ne_n"]), (True, None, 1))
        for _ in range(8):
            if self.snap()["chay"]:
                self.toi_goto()
        self.assertTrue(self.snap()["xong"])
        self.assertEqual(self.o_goto()[-1], (7, 4))
        chan = L.BanDoChan(self.hinh).o
        self.assertFalse(set(self.o_goto()[1:]) & chan)
        su = self.su()
        self.assertEqual((su.count("NE_DUOC"), su[-1]), (1, "TONG_NE"))
        dong = next(r for r in self.rows() if r["su_kien"] == "NE_DUOC")["ly_do_huy"]
        for chu in ("lần 1", "xe (-385, 125)", "vật ô (5, 4)", "né được"):
            self.assertIn(chu, dong)
        self.assertIn("1 lần (chạy tiếp 0, né được 1, bỏ mốc 0, hết đường 0)", self.notes()[-1])

    def test_tof_da_nha_thi_go_duong_cu(self):
        self.tof()
        self.cho(3.6, err="0")
        self.assertEqual(self.link.names(), ["GOTO", "GO"])
        self.assertIn("NE_CHAY_TIEP", self.su())
        self.bao("RUN")
        self.assertFalse(self.snap()["tam_dung"])
        self.assertEqual(self.link.names(), ["GOTO", "GO"])

    def test_go_xong_bi_dung_lai_ngay_thi_dem_lai(self):
        """RUN ngắn quá không thấy trong $STA: lần dừng mới vẫn được đếm, không giới hạn số lần."""
        self.tof()
        for k in range(1, 6):
            self.cho(3.6, err="0")
            self.assertEqual(self.link.names().count("GO"), k)
            self.route.bao_vat("TOF", (5, 4), "")
        self.assertEqual(self.snap()["ne_n"], 5)

    def test_nguoi_dung_pause_stop_go_huy_dem(self):
        for lenh in ("PAUSE", "STOP", "GO"):
            with self.subTest(lenh):
                self.setUp()
                self.tof()
                self.route.command(lenh, "w1")
                self.assertIsNone(self.snap()["ne"])
                self.cho(6)
                self.assertEqual(self.link.names(), ["GOTO", lenh])

    def test_pause_tay_dung_luc_tof_vua_dung_xe(self):
        """PAUSE bấm sau khi ToF dừng xe nhưng trước nhịp canh kế: không được đếm. GO tay rồi thì đếm lại."""
        self.bao("RUN")
        self.route.bao_vat("TOF", (5, 4), "")
        self.route.command("PAUSE", "w1")
        self.cho(6, err="0")
        self.assertEqual(self.link.names(), ["GOTO", "PAUSE"])
        self.route.command("GO", "w1")
        self.tof()
        self.assertIsNotNone(self.snap()["ne"])

    def test_huy_lo_trinh(self):
        self.tof()
        self.route.user_cancel("w1")
        self.cho(6)
        self.assertNotIn("GO", self.link.names())
        self.assertEqual(len(self.gotos()), 1)

    def test_doi_nguoi_dieu_khien_huy_dem_nhung_f5_thi_khong(self):
        self.tof()
        self.route.chuyen_chu("w1")
        self.assertIsNotNone(self.snap()["ne"])
        self.route.chuyen_chu("w2")
        self.assertIsNone(self.snap()["ne"])
        self.assertIn("đổi người điều khiển", self.snap()["ne_ly"])

    def test_het_duong_thi_giu_pause_va_bao(self):
        self.hinh = [ld.net(L.tam((5, 4))[0], -1000, L.tam((5, 4))[0], 1200, w=20)]     # tường kín có sẵn
        self.tof()
        self.cho(3.6)
        self.dung("không có đường")

    def test_moc_ke_o_vat_van_toi_duoc(self):
        self.tof(o=(5, 4), vat=(6, 4))                      # mốc (7, 4) kề ô vật: không bị chặn, không bỏ
        self.cho(3.6, o=(5, 4))
        for _ in range(8):
            if self.snap()["chay"]:
                self.toi_goto()
        self.assertEqual((self.snap()["xong"], self.o_goto()[-1]), (True, (7, 4)))
        self.assertNotIn((6, 4), self.o_goto())
        self.assertNotIn("NE_BO_MOC", self.su())

    def test_xe_lech_tam_khong_tien_ve_tam_o(self):
        """Tâm ô ở phía mũi xe (phía có vật): đi thẳng sang ô bên, không GOTO về tâm; vật cách một hoặc hai ô."""
        for vat in ((5, 4), (6, 4)):
            for dx in (-100, 100):
                with self.subTest(vat=vat, dx=dx):
                    self.setUp()
                    self.tof(vat=vat, dx=dx)
                    self.cho(3.6, dx=dx)
                    self.assertEqual(self.link.names(), ["GOTO", "GOTO"], self.snap()["ne_ly"])
                    # vật cách hai ô và tâm ô ở SAU xe: lùi về tâm là đi xa vật ra
                    self.assertEqual(self.o_goto()[-1], (4, 4) if (vat, dx) == ((6, 4), 100) else (4, 5))

    def test_khong_danh_dau_duoc_o(self):
        for ly_do in ("chưa có vị trí xe", "tệp chướng ngại hỏng"):
            with self.subTest(ly_do):
                self.setUp()
                self.tof(vat=(5, 4), ly_do=ly_do)
                self.cho(3.6)
                self.dung(ly_do)

    def test_mat_pose_va_mat_cam_bien(self):
        self.tof()
        self.cho(3.6, loc=0)
        self.dung("chưa định vị")
        self.setUp()
        self.tof()
        self.cho(3.6, err="104")
        self.dung("cảm biến ToF")

    def test_sat_bien_khong_quay_duoc(self):
        kw = dict(o=(4, 1), dy=-40)                         # cách biên y 335 mm < 350
        self.tof(vat=(5, 1), **kw)
        self.cho(3.6, **kw)
        self.dung("cách biên 335 mm")

    def test_khong_con_loi_nao_ngoai_phia_mui_xe(self):
        self.hinh = [ld.net(*L.tam((1, 6)), *L.tam((9, 6)), w=1), ld.net(*L.tam((1, 2)), *L.tam((9, 2)), w=1)]
        kw = dict(o=(4, 4), th=0.0)
        self.hinh += [V.hinh_moi([], c, "cản", "", 1.0) for c in ((4, 5), (4, 3), (3, 4))]
        self.tof(vat=(6, 4), **kw)                          # chỉ còn ô (5, 4) ngay trước mũi xe
        self.cho(3.6, **kw)
        self.dung("không có đường")

    def test_esp_nak_thi_huy_lo_trinh(self):
        self.tof()
        self.link.nak["GOTO"] = "STATE"
        self.cho(3.6)
        self.assertFalse(self.snap()["chay"])
        self.assertIn("bị NAK STATE", self.snap()["ly_do"])

    def test_pause_vi_ly_do_khac_khong_dem(self):
        self.bao("RUN")
        self.frame("EVT", 1, "PAUSE", "BUMP", 1)
        self.route.bao_vat("BUMP", (5, 4), "")
        self.cho(9)
        self.assertEqual(self.link.names(), ["GOTO"])

    def test_o_tu_dong_khong_no_vat_ve_tay_giu_do_no(self):
        for nhan in ("ToF", "cản TT", "cản ?"):
            bd = L.BanDoChan([V.hinh_moi([], (5, 4), nhan, "", 1.0)], *L.doc_cau_hinh())
            self.assertEqual((bd.o, bd.canh), ({(5, 4)}, set()), nhan)
        self.assertEqual(bd.r(V.NET_MM / 2), 200.5)
        tay = {k: v for k, v in V.hinh_moi([], (5, 4), "", "", 1.0).items() if k != "tu_dong"}
        self.assertEqual(L.BanDoChan([tay], *L.doc_cau_hinh()).o, {(i, j) for i in (4, 5, 6) for j in (3, 4, 5)})


class BoMocBase(Base):
    def dung_lai(self, xe=(3, 4)):
        """Bỏ lượt của setUp, đặt xe ở ô `xe`; `goto()` chỉ tính từ đây."""
        self.route.command("STOP", "w1")
        self.route.unlock()
        self.xe(xe)
        self.dau = len(self.gotos())

    def lai(self, cells, xe=(3, 4), **kw):
        self.dung_lai(xe)
        self.assertTrue(self.di(cells, **kw)["ok"])

    def goto(self):
        return self.o_goto()[self.dau:]

    def trung(self, o, vat, **kw):
        self.tof(o=o, vat=vat, **kw)

    def di_het(self, toi_da=40):
        for _ in range(toi_da):
            if not self.snap()["chay"]:
                return
            self.toi_goto()

    def ly(self, su, cot="ly_do_huy"):
        return [r[cot] for r in self.rows() if r["su_kien"] == su]


class TestBoMoc(BoMocBase):
    """Ô vật trùng ô mốc: ghi vào bản đồ; chính lượt đã thấy ô đó thì tới lượt mốc ấy vẫn thử lại."""

    def test_trung_moc_dang_toi_thi_bo_moc_di_moc_ke(self):
        self.lai([(7, 4, 90), (7, 1)])
        self.trung((5, 4), (7, 4))
        self.cho(2.4, o=(5, 4))
        self.assertEqual((len(self.goto()), self.snap()["da_toi"]), (1, 0))      # chưa hết giờ chờ
        self.cho(1.2, o=(5, 4))
        s = self.snap()
        self.assertEqual((s["chay"], s["da_toi"], s["ne"], s["ne_n"], s["ne_ly"]), (True, 1, None, 1, ""))
        self.assertEqual([L.o_tof(h) for h in self.hinh], [(7, 4)])
        dong = [r for r in self.rows() if r["su_kien"] == "NE_BO_MOC"]
        self.assertEqual([r["moc"] for r in dong], ["a"])
        for chu in ("lần 1;", "vật ô (7, 4)", "bỏ qua mốc: a ô (7, 4), lần bỏ thứ 1", "đi tới mốc b"):
            self.assertIn(chu, dong[0]["ly_do_huy"])
        self.di_het()
        self.assertTrue(self.snap()["xong"])
        self.assertEqual(self.goto()[-1], (7, 1))
        self.assertNotIn((7, 4), self.goto()[1:])
        self.assertNotIn("TURN", self.link.names())                              # bỏ mốc = bỏ luôn "Xoay" của nó
        self.assertIn("bỏ mốc 1", self.ly("TONG_NE")[-1])

    def test_tof_nha_truoc_khi_het_gio_thi_van_toi_moc_do(self):
        self.lai([(7, 4), (7, 1)])
        self.trung((5, 4), (7, 4))
        self.cho(2.0, o=(5, 4))
        self.assertNotIn("GO", self.link.names())
        self.cho(1.6, o=(5, 4), err="0")
        self.assertEqual((self.link.names()[-1], self.snap()["da_toi"], len(self.goto())), ("GO", 0, 1))
        self.assertEqual((self.su().count("NE_CHAY_TIEP"), self.su().count("NE_BO_MOC")), (1, 0))
        self.di_het()
        self.assertEqual((self.snap()["xong"], self.goto()[-1]), (True, (7, 1)))
        self.assertEqual(self.su().count("TOI"), 2)

    def test_moc_cuoi_thi_giu_pause(self):
        self.trung((5, 4), (7, 4))
        self.cho(3.6, o=(5, 4))
        self.dung("mốc a ô (7, 4) bị chướng ngại chặn, không còn mốc sau")
        self.assertEqual(self.snap()["da_toi"], 0)

    def test_moc_ke_het_duong_thi_giu_pause_va_con_nguyen_moc(self):
        self.lai([(7, 4), (7, 1)])
        self.hinh = [ld.net(-1510, L.tam((1, 2))[1], 1355, L.tam((1, 2))[1], w=20)]         # tường vẽ tay chắn đường tới b
        n = len(self.link.names())
        self.trung((5, 4), (7, 4))
        self.cho(9, o=(5, 4))
        s = self.snap()
        self.assertEqual((len(self.link.names()), s["chay"], s["tam_dung"], s["da_toi"]), (n, True, True, 0))
        self.assertIn("bỏ mốc a, tới mốc b: không có đường", s["ne_ly"])
        self.assertEqual((self.su()[-1], self.su().count("NE_BO_MOC")), ("NE_HET_DUONG", 0))

    def test_trung_moc_khac_thi_vong_qua_roi_van_thu_moc_do(self):
        self.lai([(9, 4), (6, 4), (3, 1)])
        self.trung((4, 4), (6, 4))
        self.cho(3.6, o=(4, 4))
        s = self.snap()
        self.assertEqual((s["chay"], s["da_toi"], s["ne_n"], len(self.hinh)), (True, 0, 1, 1))
        self.assertEqual((self.su().count("NE_DUOC"), self.su().count("NE_BO_MOC")), (1, 0))
        while self.snap()["da_toi"] == 0:
            self.toi_goto()
        self.assertNotIn((6, 4), self.goto()[1:-1])
        self.assertEqual(self.goto()[-1], (6, 4))                                # tới lượt b thì thử vào b
        self.di_het()
        self.assertTrue(self.snap()["xong"])

    def test_loop_vong_sau_thu_lai_moc_da_bo(self):
        """Mốc cuối (= đầu) kề ô vật tạm: vẫn về được, vòng hai thử lại b, còn vật thì bỏ lần 2."""
        self.lai([(5, 5), (5, 6), (9, 6), (5, 5)], xe=(5, 4), so_vong=2)
        self.toi_goto()
        for lan in (1, 2):
            with self.subTest(lan):
                self.assertEqual((self.snap()["da_toi"], self.goto()[-1]), (1, (5, 6)))
                self.trung((5, 5), (5, 6), th=math.pi / 2 * 1000)
                self.cho(3.6, o=(5, 5), th=math.pi / 2 * 1000)
                self.assertEqual((self.snap()["da_toi"], self.goto()[-1]), (2, (9, 5)))
                self.assertIn(f"lần bỏ thứ {lan} ", self.ly("NE_BO_MOC")[-1])
                while self.snap()["chay"] and not self.snap()["nghi"]:
                    self.toi_goto()
                self.assertEqual(self.goto()[-1], (5, 5))
                if lan == 1:
                    for _ in range(12):
                        self.bao("DONE", (5, 5))
        self.assertTrue(self.snap()["xong"])
        self.assertEqual([L.o_tof(h) for h in self.hinh], [(5, 6)])              # không nhân đôi

    def test_vao_duoc_moc_thi_luot_nay_thoi_tinh_o_do(self):
        self.lai([(9, 4), (6, 4), (3, 4)])
        self.trung((4, 4), (6, 4))
        self.cho(3.6, o=(4, 4))
        while self.snap()["da_toi"] < 2:
            self.assertEqual(self.route._r["tam"], {(6, 4)})
            self.toi_goto()
        self.assertEqual(self.route._r["tam_qua"], {(6, 4)})

    def test_luot_that_1411_moc_ke_van_toi_chi_bo_moc_trung_o_vat(self):
        """24/12 14:11: a (5, 6), b (5, 7); xe tới a, vật ở ô của b → a chỉ KỀ ô vật nên vẫn tới, b trùng ô vật thì bỏ, tới c."""
        k = {"x_min_mm": -1510, "x_max_mm": 1240, "y_min_mm": -1000, "y_max_mm": 1750}
        esp_ctl.set_room(k)
        self.addCleanup(esp_ctl.set_room)
        self.route.attach_area(lambda: L.tuong_phong.chu_nhat(k))
        self.route.chi_mo_phong = lambda khung=None: ""
        self.lai([(5, 6), (5, 7), (9, 7)], xe=(7, 7))
        n = len(self.link.names())
        self.trung((7, 7), (5, 7), th=math.pi * 1000)
        self.cho(3.6, o=(7, 7), th=math.pi * 1000)
        s = self.snap()
        self.assertEqual((len(self.link.names()), s["chay"], s["da_toi"], s["ne_n"]), (n + 1, True, 0, 1))
        while self.snap()["da_toi"] == 0:
            self.toi_goto()
        self.assertEqual(self.goto()[-1], (5, 7))                                # tới lượt b thì thử vào, còn vật: bỏ
        self.trung((5, 6), (5, 7), th=math.pi / 2 * 1000)
        self.cho(3.6, o=(5, 6), th=math.pi / 2 * 1000)
        self.assertEqual(self.snap()["da_toi"], 2)
        self.assertEqual([r["moc"] for r in self.rows() if r["su_kien"] == "NE_BO_MOC"], ["b"])
        self.assertEqual([L.o_tof(h) for h in self.hinh], [(5, 7)])              # có trong tệp vật cản
        kq = lambda: {tuple(m["o"]): (m["tt"], m["tof"][0]["o"]) for m in self.route.xem_truoc("x")["moc_chan"]}
        self.assertEqual(kq(), {(5, 7): ("thu", [5, 7])})                        # chỉ b có tam giác
        self.route.command("STOP", "w1")
        self.assertEqual({k: v[0] for k, v in kq().items()}, {(5, 7): "bo"})
        self.dung_lai((9, 7))                                                    # lượt sau: bỏ b ngay từ đầu
        self.assertTrue(self.di([(5, 7), (5, 6), (9, 4)])["ok"])
        self.assertEqual(self.snap()["da_toi"], 1)

    def test_o_vat_dung_o_xe_dang_dung_van_ra_duoc(self):
        self.lai([(7, 4), (7, 1)])
        self.tof(o=(4, 4), vat=(4, 4))
        self.cho(3.6)
        self.assertEqual((self.snap()["chay"], self.snap()["ne_n"]), (True, 1), self.snap()["ne_ly"])
        self.assertIn(self.goto()[-1], [(4, 5), (4, 3)])                         # không phải ô trước mặt (5, 4)
        self.di_het()
        self.assertTrue(self.snap()["xong"])

    def test_tat_tick_thi_khong_bo_moc(self):
        self.cfg["bat"] = False
        self.lai([(7, 4), (7, 1)])
        self.trung((5, 4), (7, 4))
        self.cho(9, o=(5, 4))
        self.assertEqual((len(self.goto()), self.snap()["da_toi"], self.snap()["tam_dung"]), (1, 0, True))


class TestMocBiOToF(BoMocBase):
    """Mốc TRÙNG ô ToF đã có trên bản đồ: bật Tự né thì lượt chạy bỏ qua. Mốc chỉ kề ô ToF thì tới như thường."""

    def o_tof(self, o, luc=1.0, **kw):
        self.hinh = self.hinh + [dict(V.hinh_moi(self.hinh, o, "ToF", "14:11", luc), **kw)]

    def test_bam_chay_bo_moc_dau_giua_cuoi(self):
        self.dung_lai()
        for o in ((7, 4), (6, 5), (1, 2)):
            self.o_tof(o)
        self.assertTrue(self.di([(7, 4), (4, 4), (6, 5), (4, 2), (1, 2)])["ok"])
        self.assertEqual((self.snap()["da_toi"], self.goto()), (1, [(4, 4)]))
        self.di_het()
        self.assertEqual((self.snap()["xong"], self.goto()[-1]), (True, (4, 2)))
        self.assertEqual([r["moc"] for r in self.rows() if r["su_kien"] == "NE_BO_MOC"], ["a", "c", "e"])
        self.assertIn("không còn mốc sau", self.ly("NE_BO_MOC")[-1])

    def test_moc_ke_o_tof_khong_bo_khong_canh_bao(self):
        self.dung_lai()
        self.o_tof((7, 5))
        d = self.di([(7, 4), (6, 6), (8, 5)])
        self.assertEqual((d["ok"], self.snap()["da_toi"], self.goto()), (True, 0, [(7, 4)]))
        self.assertEqual(self.route.xem_truoc("x")["moc_chan"], [])
        self.assertEqual([o for o in self.route.xem_truoc("x")["o"] if abs(o[0] - 7) < 2 and abs(o[1] - 5) < 2], [[7, 5]])
        self.di_het()
        self.assertEqual((self.snap()["xong"], "NE_BO_MOC" in self.su()), (True, False))

    def test_tat_tu_ne_thi_tu_choi_chay_nhu_cu(self):
        self.cfg["bat"] = False
        self.dung_lai()
        self.o_tof((7, 4))
        r = self.di([(4, 4), (7, 4)])
        self.assertEqual((r["ok"], r["ma_loi"]), (False, "CHAN"))
        self.assertIn("mốc b ô (7, 4) nằm trong ô bị chặn", r["info"])

    def test_vat_ve_tay_o_can_va_moi_moc_bi_chan_thi_khong_bo(self):
        self.dung_lai()
        tay = {k: v for k, v in V.hinh_moi([], (7, 4), "ToF", "", 1.0).items() if k not in ("tu_dong", "gio", "luc")}
        for hinh, chu in (([tay], "mốc b ô (7, 4)"), ([V.hinh_moi([], (7, 4), "cản TT", "", 1.0)], "mốc b ô (7, 4)"),
                          ([tay, V.hinh_moi([], (7, 4), "ToF", "", 1.0)], "mốc b ô (7, 4)"),
                          ([V.hinh_moi([], (7, 4), "ToF", "", 1.0), V.hinh_moi([], (4, 4), "ToF", "", 1.0)], "mọi mốc")):
            with self.subTest(chu):
                self.hinh = hinh
                r = self.di([(4, 4), (7, 4)])
                self.assertFalse(r["ok"])
                self.assertIn(chu, r["info"])

    def test_loop_moc_cuoi_bi_chan_van_nghi_va_chay_vong_hai(self):
        self.dung_lai((4, 2))
        self.o_tof((7, 4))
        self.assertTrue(self.di([(7, 4), (4, 2), (2, 2), (7, 4)], so_vong=2)["ok"])
        for vong in (1, 2):
            while self.snap()["chay"] and not self.snap()["nghi"]:
                self.toi_goto()
            self.assertEqual(self.snap()["vong"], vong)
            n = len(self.goto())
            if vong == 1:
                self.assertTrue(self.snap()["nghi"])
                for _ in range(12):
                    self.bao("DONE", (2, 2))
                self.assertEqual(len(self.goto()), n + 1)            # nghỉ xong mới gửi vòng hai
        self.assertTrue(self.snap()["xong"])
        self.assertNotIn((7, 4), self.goto())

    def test_xem_truoc_bao_moc_bi_chan(self):
        self.dung_lai()
        self.assertTrue(self.di([(4, 4), (7, 4), (4, 2)])["ok"])
        self.assertEqual(self.route.xem_truoc("x")["moc_chan"], [])
        self.o_tof((7, 4), luc=webapp.time.time() + 5)
        kq = lambda: [(m["o"], m["tt"], m["tof"]) for m in self.route.xem_truoc("x")["moc_chan"]]
        tof = [{"o": [7, 4], "gio": "14:11"}]
        self.assertEqual(kq(), [([7, 4], "moi", tof)])               # lượt đang chạy chưa thấy ô mới
        self.route.command("STOP", "w1")
        self.xe((3, 4))
        d = self.route.xem_truoc("x")
        self.assertEqual((kq()[0][1], d["loi"], [c["toi"] for c in d["chang"]], d["mp"]["loi"]), ("bo", "", ["a", "c"], ""))
        self.assertEqual({b["moc"] for b in d["mp"]["vong1"]}, {0, 2})
        self.cfg["bat"] = False
        self.assertEqual(kq()[0][1], "tat")
        self.assertTrue(self.route.xem_truoc("x")["loi"])


class TestCaution(Base):
    """Nhãn CAUTION: tâm xe trong 8 ô quanh ô tự động, hoặc cách mép < 200,5 mm. Chỉ báo và ghi, không gửi gì."""

    def setUp(self):
        super().setUp()
        self.route.attach_sat(lambda x, y: L.o_sat(self.hinh, x, y, 200.5))
        self.hinh = [V.hinh_moi([], (6, 4), "cản TT", "10:00", 1.0)]

    def sk(self):
        return [e["text"] for e in reversed(self.state.snapshot()["events"]) if "CAUTION" in e["text"]]

    def test_vao_ra_chi_ghi_khi_doi(self):
        for o, sat in (((4, 4), None), ((5, 4), [6, 4]), ((5, 5), [6, 4]), ((7, 3), [6, 4]), ((8, 3), None)):
            for _ in range(3):
                self.bao("RUN", o)
                self.assertEqual(self.route.sat(), sat, o)
        self.assertEqual([t.split(" vùng")[0] for t in self.sk()],
                         ["CAUTION (sát vật cản): VÀO", "CAUTION (sát vật cản): RA khỏi"])
        self.assertEqual([s for s in self.su() if s.startswith("CAUTION")], ["CAUTION_VAO", "CAUTION_RA"])
        self.assertIn("ô vật cản (6, 4)", self.sk()[0])
        self.assertEqual(self.link.names(), ["GOTO"])                    # không gửi gì tới xe

    def test_go_hinh_thi_het_va_vat_ve_tay_khong_tinh(self):
        self.bao("RUN", (5, 4))
        self.assertTrue(self.route.sat())
        self.hinh = [{k: v for k, v in self.hinh[0].items() if k != "tu_dong"}]
        self.bao("RUN", (5, 4))
        self.assertIsNone(self.route.sat())

    def test_mat_vi_tri_thi_an_nhan_khong_ghi_ra(self):
        self.bao("RUN", (5, 4))
        self.bao("RUN", (5, 4), loc=0)
        self.assertIsNone(self.route.sat())
        self.t += 5
        self.step(0.0)
        self.assertIsNone(self.route.sat())
        self.bao("RUN", (5, 4))
        self.assertEqual((self.route.sat(), len(self.sk())), ([6, 4], 1))

    def test_xe_dung_khong_co_luot_van_bao_luot_moi_ghi_dong_vao(self):
        self.route.command("STOP", "w1")
        self.bao("IDLE", (5, 4))
        self.assertEqual((self.route.sat(), len(self.sk())), ([6, 4], 1))
        self.assertNotIn("CAUTION_VAO", self.su())
        self.route.unlock()
        self.di([(3, 4)])
        self.bao("RUN", (5, 4))
        self.bao("RUN", (5, 4))
        self.assertEqual(([s for s in self.su() if s.startswith("CAUTION")], len(self.sk())), (["CAUTION_VAO"], 1))

    def test_loi_doc_hinh_khong_huy_luot(self):
        def hong(x, y):
            raise ValueError("hong")
        self.route.attach_sat(hong)
        self.bao("RUN", (5, 4))
        self.assertEqual((self.snap()["chay"], self.route.sat()), (True, None))

    def test_hinh_hoc(self):
        o = [V.hinh_moi([], (6, 4), "ToF", "", 1.0)]
        x, y = L.tam((6, 4))
        for dx, dy, sat in ((0, 0, True), (374, 0, True), (376, 0, False), (374, 374, True), (0, -376, False)):
            self.assertEqual(L.o_sat(o, x + dx, y + dy, 200.5) is not None, sat, (dx, dy))
        lech = [dict(o[0], points=[[x - 25, y - 125], [x + 225, y + 125]])]      # người dùng đã kéo hình lệch 100 mm
        self.assertEqual(L.o_tu_dong(lech[0]), {(6, 4), (7, 4)})
        self.assertIsNotNone(L.o_sat(lech, x + 225 + 200, y, 200.5))


class TestTocDo(Base):
    def meta(self, v):
        self.state.apply({"kind": "CSV_META", "v_mm_s": v, "goal_x_mm": 0, "goal_y_mm": 0})

    def test_ghi_dau_luot_va_bao_khi_terminal_doi(self):
        self.meta(140.0)
        self.bao("RUN")
        self.bao("RUN")
        self.assertEqual([r["ly_do_huy"] for r in self.rows() if r["su_kien"] == "TOC_DO"], ["tốc độ của lượt: 140 mm/s"])
        self.frame("LOG", 1, "v 100 mm/s (chi trong RAM)")
        self.bao("RUN")
        self.assertIn("140 → 100", self.notes()[-1])

    def test_khoa_khi_run_va_pause_mo_lai_khi_het_luot(self):
        for ten, moi in (("CTL", self.watch), ("STATE", self.state)):
            self.addCleanup(setattr, webapp, ten, getattr(webapp, ten))
            setattr(webapp, ten, moi)
        khoa = lambda: webapp.ctl_info(True)["toc_do"]["khoa"]
        self.bao("RUN")
        self.assertTrue(khoa())
        self.route.command("PAUSE", "w1")
        self.bao("PAUSE")
        self.assertTrue(khoa())
        self.route.command("STOP", "w1")
        self.bao("IDLE")
        self.assertFalse(khoa())

    def test_khong_co_lenh_khung_v(self):
        """Tốc độ chỉ đi bằng dòng chữ `v` (test_toc_do.py), không thêm tên vào danh sách trắng."""
        n = len(self.link.names())
        self.assertEqual(self.ctl.command("V", 100)["ma_loi"], "CAM")
        self.assertEqual(len(self.link.names()), n)


class TestOTheoTof(unittest.TestCase):
    def test_khoang_cach(self):
        self.assertEqual(V.tam_vat_mm(200, 130), 330)
        for tof, mat in ((None, 130), (200, None), (-1, 130), (2000, 130), (True, 130)):
            self.assertEqual(V.tam_vat_mm(tof, mat), 250, (tof, mat))
        self.assertEqual(L.doc_mat_tof(), 130)
        self.assertIsNone(L.doc_mat_tof("/khong/co"))

    def test_o_theo_so_do_va_thieu_so_do(self):
        f = lambda deg, tof=None: V.o_va_nhan("TOF", {}, -300, 125, math.radians(deg), tof, 130)[0]
        self.assertEqual((f(0, 200), f(0)), ((6, 4), (5, 4)))
        self.assertEqual(V.o_va_nhan("BUMP", {}, -300, 125, 0.0, 200, 130)[0], (5, 4))       # cản: không dùng ToF

    def test_khung_pause_cu_va_co_so_do(self):
        doc = lambda *f: esp_frames.parse_line(protocol.build("EVT", 1, "PAUSE", *f).strip())
        self.assertIsNone(doc("TOF", 3)["tof_mm"])
        self.assertEqual(doc("TOF", 3, 187)["tof_mm"], 187)


class TestLuuVaApi(ql.Base):
    def setUp(self):
        super().setUp()
        old = map_store.USER_DIR
        map_store.USER_DIR = pathlib.Path(self.tmp.name) / "maps"
        self.addCleanup(setattr, map_store, "USER_DIR", old)
        self.route.attach_ne(map_store.load_ne)
        self.a.mo()
        self.a.quyen("xin", ten="A")

    def test_mac_dinh_tat_luu_theo_ban_do(self):
        self.assertEqual(map_store.load_ne("default.json"), {"bat": False, "cho_s": 3.0})
        r = self.a.goi("/api/ctl/tu_ne", bat=True, cho_s=1.5)
        self.assertEqual(r.get_json(), {"ok": True, "bat": True, "cho_s": 1.5})
        self.assertEqual(webapp.ctl_info(True)["tu_ne"], {"bat": True, "cho_s": 1.5, "min": 0.5, "max": 30.0, "md": 3.0})
        self.assertFalse(map_store.load_ne("khac.json")["bat"])
        map_store._ne_file("default.json").write_text("{hong")
        self.assertFalse(map_store.load_ne("default.json")["bat"])

    def test_nhan_ban_xoa_ban_do(self):
        map_store.save_ne("default.json", {"bat": True, "cho_s": 5})
        ten = pathlib.Path(map_store.clone_map("default.json", "B")).name
        self.assertEqual(map_store.load_ne(ten), {"bat": True, "cho_s": 5.0})
        map_store.delete_map(ten)
        self.assertFalse(map_store._ne_file(ten).exists())

    def test_ngoai_khoang_va_sai_kieu(self):
        for d in ({"cho_s": 0.4}, {"cho_s": 30.1}, {"cho_s": "3"}, {"cho_s": None}, {"bat": 1}):
            self.assertEqual(self.a.goi("/api/ctl/tu_ne", **d).status_code, 400, d)
        for v in (0.5, 30):
            self.assertEqual(self.a.goi("/api/ctl/tu_ne", cho_s=v).status_code, 200)

    def test_chi_nguoi_giu_quyen(self):
        self.assertEqual(self.b.goi("/api/ctl/tu_ne", bat=True).status_code, 423)
        self.assertFalse(map_store.load_ne("default.json")["bat"])

    def dem(self):
        self.a.goi("/api/ctl/tu_ne", bat=True)
        self.route.start_route("ca", [ql.A])
        self.t += 0.5
        self.state.apply({"kind": "STA", "mode": "PAUSE", "err_hex": "4", "loc": 1})
        self.route.bao_vat("TOF", (5, 4), "")
        self.route.tick()
        self.assertIsNotNone(self.snap()["ne"])

    def test_bo_tick_huy_dem_ngay(self):
        self.dem()
        self.a.goi("/api/ctl/tu_ne", bat=False)
        self.assertIsNone(self.snap()["ne"])

    def test_nha_quyen_va_chuyen_quyen_huy_dem(self):
        self.dem()
        self.a.quyen("nha")
        self.assertIsNone(self.snap()["ne"])
        self.a.quyen("xin", ten="A")
        self.b.mo()
        self.dem_lai()
        self.b.quyen("xin", ten="B")
        yid = self.q.xem("ca")["yeu_cau"][0]["id"]
        self.a.quyen("tra_loi", id=yid, cap=True)
        self.assertIsNone(self.snap()["ne"])
        self.assertTrue(self.snap()["chay"])

    def dem_lai(self):
        self.route.bao_vat("TOF", (5, 4), "")
        self.route.tick()
        self.assertIsNotNone(self.snap()["ne"])

    def go_chan_dat(self):
        """Mốc a (5, 4): trùng ô ToF; thêm ô ToF KỀ mốc, ô "cản", hình vẽ tay cạnh đó."""
        self.addCleanup(webapp.VAT.update, dict(webapp.VAT))
        self.route.command("STOP", "ca")
        self.route.attach_store(lambda: {"diem": [{"i": 5, "j": 4}, {"i": 8, "j": 1}]}, lambda d: None)
        tay = {"type": "rect", "points": [[-260, 260], [-10, 500]], "width_mm": 10, "so": 9}
        hinh = [V.hinh_moi([], (5, 4), "ToF", "14:11", 1.0), V.hinh_moi([{"so": 1}], (5, 5), "ToF", "14:12", 2.0),
                V.hinh_moi([{"so": 2}], (4, 4), "cản TT", "14:13", 3.0), tay]
        map_store.save_obstacles("default.json", hinh, 1)
        return [h["so"] for h in map_store.load_obstacles("default.json")["hinh"]]

    def so(self):
        return [h["so"] for h in map_store.load_obstacles("default.json")["hinh"]]

    def test_go_chan_chi_xoa_o_tof_lien_quan(self):
        self.assertEqual(self.go_chan_dat(), [1, 2, 3, 9])
        n = webapp.VAT["n"]
        r = self.a.goi("/api/ctl/go_chan", k=0, o={"i": 5, "j": 4})
        self.assertEqual((r.status_code, r.get_json()), (200, {"ok": True, "xoa": 1, "con_khoa": 0}))
        self.assertEqual((self.so(), webapp.VAT["n"]), ([2, 3, 9], n + 1))
        r = self.a.goi("/api/ctl/go_chan", k=0, o={"i": 5, "j": 4})             # hết ô ToF: không xoá gì thêm
        self.assertEqual((r.status_code, r.get_json()["ma_loi"], self.so()), (409, "KHONG_CO", [2, 3, 9]))

    def test_o_tof_tren_moc_ghi_tep_co_tam_giac_va_go_duoc(self):
        self.go_chan_dat()
        map_store.save_obstacles("default.json", [], 2)
        self.route.attach_obstacles(webapp.hinh_chan)
        self.route.attach_area(webapp.khung_dung)
        x, y = L.tam((3, 4))
        webapp.vat_can_tu_dong({"why": "TOF", "ben": {}, "pose": (x, y, 0.0), "loc": 2, "tof_mm": 370})
        self.assertEqual([L.o_tof(h) for h in map_store.load_obstacles("default.json")["hinh"]], [(5, 4)])
        chan = self.route.xem_truoc("default.json")["moc_chan"]
        self.assertEqual([(m["o"], m["tof"][0]["o"]) for m in chan], [([5, 4], [5, 4])])
        self.assertEqual(self.a.goi("/api/ctl/go_chan", k=0, o={"i": 5, "j": 4}).status_code, 200)
        self.assertEqual((self.so(), self.route.xem_truoc("default.json")["moc_chan"]), ([], []))

    def test_caution_doc_tep_ban_do_dang_dung(self):
        x, y = L.tam((5, 4))
        self.assertIsNone(webapp.o_sat(x, y))
        map_store.save_obstacles("default.json", [V.hinh_moi([], (6, 4), "ToF", "14:11", 1.0)], 1)
        self.assertEqual(webapp.o_sat(x, y), (6, 4))
        self.assertIsNone(webapp.o_sat(x - 250, y))
        self.route.attach_sat(webapp.o_sat)
        self.state.apply({"kind": "ODO", "t_ms": 1, "x_mm": x, "y_mm": y, "th_mrad": 0})
        self.state.apply({"kind": "STA", "mode": "IDLE", "loc": 1})
        self.route.tick()
        self.assertEqual(webapp.live_payload()["caution"], [6, 4])
        map_store.save_obstacles("default.json", [], 2)
        self.route.tick()
        self.assertIsNone(webapp.live_payload()["caution"])

    def test_go_chan_sai_quyen_dang_chay_danh_sach_cu_o_khoa(self):
        self.go_chan_dat()
        d = {"k": 0, "o": {"i": 5, "j": 4}}
        self.assertEqual(self.b.goi("/api/ctl/go_chan", **d).status_code, 423)
        for sai in ({"k": 1, "o": d["o"]}, {"k": "0", "o": d["o"]}, {"k": 0}):
            self.assertEqual(self.a.goi("/api/ctl/go_chan", **sai).status_code, 409)
        self.route.active = lambda: True
        self.assertEqual(self.a.goi("/api/ctl/go_chan", **d).get_json()["ma_loi"], "LO_TRINH")
        del self.route.active
        self.assertEqual(self.so(), [1, 2, 3, 9])
        hinh = map_store.load_obstacles("default.json")["hinh"]
        hinh[0]["locked"] = True
        map_store.save_obstacles("default.json", hinh, 5)
        r = self.a.goi("/api/ctl/go_chan", **d)
        self.assertEqual((r.status_code, self.so()), (409, [1, 2, 3, 9]))
        self.assertIn("khoá", r.get_json()["info"])

    def test_app_bao_o_cho_bo_tu_ne(self):
        got = []
        self.route.bao_vat = lambda *a: got.append(a)
        x, y = L.tam((5, 3))
        d = {"why": "TOF", "ben": {}, "pose": (x, y, 0.0), "loc": 2, "tof_mm": 400}
        webapp.vat_can_tu_dong(d)
        webapp.vat_can_tu_dong(d)                             # đã có ô: vẫn né được theo ô đó
        webapp.vat_can_tu_dong(dict(d, pose=None))
        self.assertEqual(got, [("TOF", (7, 3), ""), ("TOF", (7, 3), ""), ("TOF", None, "chưa có vị trí xe")])


@unittest.skipIf(dom.MiniRacer is None, "khong co py_mini_racer – JS CHUA KIEM")
class TestGiaoDien(cj.CtlBase):
    def live(self, bat="true", r="null", khoa="false"):
        self.c.eval('ctlOnLive({ ctl: Object.assign({}, CTL_ON, { tu_ne: { bat: %s, cho_s: 3, min: 0.5, max: 30, md: 3 },'
                    ' toc_do: { mm_s: 140, max: 200, min: 40, buoc: 10, khoa: %s }, lo_trinh: %s }) });' % (bat, khoa, r))

    def chu(self, i):
        return self.j('document.getElementById("%s").textContent' % i)

    def test_dem_nguoc_ly_do_va_toc_do(self):
        r = ('{ chay: true, tam_dung: true, id: 1, diem: [{ i: 6, j: 4 }], da_toi: 0, log: [], vong: 1, so_vong: 1,'
             ' ne: %s, ne_n: 0, ne_ly: "%s" }')
        self.live(r=r % ('{ con_s: 2.4, cho_s: 3, o: [5, 4] }', ""), khoa="true")
        self.assertEqual((self.chu("ctl-ne-note"), self.chu("ctl-v")), ("Tự né sau 2.4 s", "140"))
        self.live(r=r % ("null", "không có đường"))
        self.assertIn("không có đường", self.chu("ctl-ne-note"))

    def test_tam_giac_va_nut_go_chan(self):
        self.c.eval('__tof = function (tt) { ctlPlanSet({ o: [[5, 4]], canh: [], chang: [], loi: "", mp: null, moc_chan: tt ?'
                    ' [{ o: [5, 4], tt: tt, tof: [{ o: [5, 5], gio: "14:11" }] }] : [] }); };'
                    'ctlList = [{ i: 5, j: 4 }, { i: 8, j: 1 }]; ctlRoute = null;')
        self.live()
        self.c.eval('ctlList = [{ i: 5, j: 4 }, { i: 8, j: 1 }];')
        dong = ('(function () { return [].map.call(document.getElementById("ctl-list").children, function (li) {'
                ' var g = [].filter.call(li.children, function (e) { return e.className === "ctl-go"; })[0],'
                ' w = [].filter.call(li.children[0].children, function (e) { return e.className === "ctl-tof"; })[0];'
                ' return [w ? w.title : null, g ? g.disabled : null]; }); })()')
        for tt, chu in (("bo", "lượt chạy sẽ bỏ qua"), ("tat", "Tự né đang tắt, lộ trình KHÔNG chạy")):
            self.c.eval('__tof("%s")' % tt)
            self.assertEqual(self.j(dong), [[f"Bị ô ToF (5,5) chặn lúc 14:11 – {chu}", False], [None, None]])
        self.c.eval('ctlRouteSent = true; __tof("moi")')                         # đang có lượt chạy: nút khoá
        self.assertTrue(self.j(dong)[0][1])
        self.c.eval('ctlRouteSent = false; __tof("")')
        self.assertEqual(self.j(dong), [[None, None], [None, None]])

    def test_gui_va_chan_ngoai_khoang(self):
        self.live("false")
        self.c.eval('__reply = { ok: true, bat: true, cho_s: 3 }; ctlNeGui({ bat: true });')
        self.assertEqual(self.j("__cmds()"), ["tu_ne"])
        self.c.eval("ctlNeGui({ cho_s: 0.2 })")
        self.assertEqual(self.j("__cmds()"), ["tu_ne"])
        self.assertIn("Lỗi", self.chu("ctl-ne-note"))

    def test_dat_va_mac_dinh(self):
        self.live("true")
        self.c.eval('if (typeof vttSo !== "function") var vttSo = i => Number(document.getElementById(i).value);')       # vitri.js không nạp ở đây
        gui = lambda: self.j("__posts.filter(p => p[0] === 'tu_ne').map(p => p[1].cho_s)")
        o = 'var o = document.getElementById("ctl-ne-cho"); '
        self.c.eval('__reply = { ok: true, bat: true, cho_s: 5 };' + o + 'o.value = "5"; o.fire("input", {}); o.fire("change", {}); __click("ctl-ne-dat")')
        self.assertEqual(gui(), [5])                              # rời ô đã gửi, "Đặt" ngay sau đó không gửi lần hai
        self.c.eval(o + 'o.value = "7"; o.fire("input", {}); __click("ctl-ne-dat")')
        self.assertEqual(gui(), [5, 7])
        self.c.eval('__reply = { ok: true, bat: true, cho_s: 3 }; __click("ctl-ne-md")')
        self.assertEqual((gui(), self.chu("ctl-ne-dang")), ([5, 7, 3], "3.0"))

    def test_nhan_caution_bat_tat(self):
        nhan = 'var e = document.getElementById("top-caution"); JSON.stringify([!!e.hidden, document.getElementById("topbar").className])'
        self.c.eval('__L = function (c, t) { live = { sta: { mode: "RUN" }, link: { mode: "esp" }, frame_age_s: t, caution: c }; updateLiveUi(); }')
        for c, t, cho in (("[6, 4]", 0.1, [False, "co-caution"]), ("null", 0.1, [True, ""]), ("[6, 4]", 9, [True, ""])):
            self.c.eval(f"__L({c}, {t})")
            self.assertEqual(json.loads(self.c.eval(nhan)), cho, (c, t))

    def test_vien_375_cung_tam_nam_duoi_o(self):
        o = '{ type: "rect", points: [[-260, 0], [-10, 250]], width_mm: 1, tu_dong: "ToF" }'
        self.assertEqual(self.j("vienTuDong(%s)" % o), [-322.5, -62.5, 52.5, 312.5])
        self.assertIsNone(self.j('vienTuDong({ type: "rect", points: [[0, 0], [250, 250]], width_mm: 1 })'))
        self.assertEqual(self.j("(function () { var v = drawVienTuDong, h = drawHinh, cu = shapes, o = []; shapes = [%s];"
                                " drawVienTuDong = function () { o.push('vien'); }; drawHinh = function () { o.push('o'); };"
                                " drawShapes(); drawVienTuDong = v; drawHinh = h; shapes = cu; return o; })()" % o), ["vien", "o"])


if __name__ == "__main__":
    unittest.main()
