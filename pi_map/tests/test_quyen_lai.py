# -*- coding: utf-8 -*-
"""QUYỀN ĐIỀU KHIỂN (2.7.0): một thời điểm chỉ một tab được lái. 2–3 trình duyệt giả, đồng hồ giả, ESP giả."""
import json
import threading
import unittest

import test_ctl_lotrinh as goc       # RouteBase: máy chủ ESP giả + lộ trình

import tests  # noqa: F401, E402  (cô lập trạng thái máy thật)
import app as webapp
import quyen_lai

A, B, C, M, RouteBase = goc.A, goc.B, goc.C, goc.M, goc.RouteBase


class Tab:
    """Một tab trình duyệt: cid cố định, mỗi lần tải trang là một `trang` mới."""

    def __init__(self, cid, ip):
        self.cid, self.ip, self.n, self.sse = cid, ip, 0, None
        self.c = webapp.app.test_client()

    @property
    def trang(self):
        return f"{self.cid}-{self.n}"

    def goi(self, url, method="POST", **body):
        return self.c.open(url, method=method, json=dict(body, cid=self.cid, trang=self.trang),
                           environ_base={"REMOTE_ADDR": self.ip})

    def quyen(self, viec, **body):
        return self.goi("/api/quyen/" + viec, **body)

    def mo(self):
        """Tải trang: mở luồng SSE, trả khối `quyen` của khung đầu."""
        self.n += 1
        self.sse = self.c.get(f"/api/live/stream?cid={self.cid}&trang={self.trang}",
                              environ_base={"REMOTE_ADDR": self.ip}, buffered=False)
        self.it = iter(self.sse.response)
        return self.khung()

    def khung(self):
        d = next(self.it)
        return json.loads((d.decode() if isinstance(d, bytes) else d)[6:])["quyen"]

    def dut(self):
        """SSE ngắt (mạng đứt / tắt máy): không có tin báo đóng trang."""
        self.sse.close()

    def dong(self):
        """Đóng trang: pagehide gửi sendBeacon rồi SSE mới ngắt."""
        self.quyen("roi")
        self.sse.close()

    def nhip(self):
        return self.goi("/api/ctl/heartbeat").get_json()


class Base(RouteBase):
    def setUp(self):
        super().setUp()
        q = quyen_lai.QuyenLai(clock=lambda: self.t, ghi=webapp._ghi_quyen, chuyen=webapp._chuyen_quyen,
                                noi_xong=webapp._noi_xong_quyen, bo=webapp._bo_quyen)
        self.watch.truoc_tick = q.xet                                     # như app.start_ctl
        for ten, moi in (("CTL", self.watch), ("QUYEN", q), ("STATE", self.state), ("LIVE_HZ", 1000.0), ("QUET", None)):
            self.addCleanup(setattr, webapp, ten, getattr(webapp, ten))
            setattr(webapp, ten, moi)
        self.q = q
        self.a, self.b, self.d = Tab("ca", "100.64.0.1"), Tab("cb", "100.64.0.2"), Tab("cd", "100.64.0.2")

    def lai(self):
        return [t.cid for t in (self.a, self.b, self.d) if self.q.giu(t.cid)]


class TestXinCap(Base):
    def test_chua_ai_giu_thi_xin_la_duoc_ngay(self):
        self.assertIsNone(self.a.mo()["nguoi_lai"])                       # khởi động: quyền rỗng
        r = self.a.quyen("xin", ten="Laptop").get_json()
        self.assertEqual((r["ket_qua"], r["quyen"]["la_toi"]), ("duoc", True))
        k = self.b.mo()                                                   # máy khác thấy ai đang lái
        self.assertEqual((k["la_toi"], k["nguoi_lai"]["ten"], k["nguoi_lai"]["ip"]), (False, "Laptop", "100.64.0.1"))
        self.assertGreater(k["nguoi_lai"]["tu_luc"], 0)
        self.assertNotIn("yeu_cau", k)

    def test_khong_phat_cid_cho_may_khac(self):
        """cid chứng minh quyền: lộ ra là máy khác giả được."""
        self.a.quyen("xin")
        self.b.quyen("xin")
        for t in (self.a, self.b):
            chu = json.dumps(t.mo())
            self.assertNotIn('"ca"', chu)
            self.assertNotIn('"cb"', chu)
        self.assertEqual(self.b.khung()["nguoi_lai"]["ma"], quyen_lai.ma_cong_khai("ca"))

    def test_da_co_nguoi_giu_thi_cho_cap_va_danh_so_theo_ip(self):
        e = Tab("ce", "100.64.0.3")
        for t in (self.a, self.b, e, self.d):
            t.mo()
        self.a.quyen("xin")
        for t in (self.b, e, self.d):
            self.assertEqual(t.quyen("xin").get_json()["ket_qua"], "cho")
        self.assertEqual(self.lai(), ["ca"])                              # KHÔNG tự cấp
        yc = self.a.khung()["yeu_cau"]
        self.assertEqual([(y["ip"], y["so"]) for y in yc],
                         [("100.64.0.2", 1), ("100.64.0.2", 2), ("100.64.0.3", 1)])
        self.assertEqual(self.b.khung()["toi"], "cho")
        self.b.quyen("xin")                                               # bấm lần nữa: không thêm yêu cầu
        self.assertEqual(len(self.a.khung()["yeu_cau"]), 3)
        # từ chối tab #1: người xin thấy, số #2 của tab kia không đổi
        self.assertTrue(self.a.quyen("tra_loi", id=yc[0]["id"], cap=False).get_json()["ok"])
        k = self.b.khung()
        self.assertEqual((k["toi"], k["tu_choi_boi"], k["la_toi"]), ("tu_choi", "100.64.0.1", False))
        self.assertEqual([y["so"] for y in self.a.khung()["yeu_cau"]], [2, 1])
        # cấp cho #2
        self.assertTrue(self.a.quyen("tra_loi", id=yc[1]["id"], cap=True).get_json()["ok"])
        self.assertEqual(self.lai(), ["cd"])
        self.assertFalse(self.a.khung()["la_toi"])
        k = self.d.khung()
        self.assertEqual((k["la_toi"], [y["ip"] for y in k["yeu_cau"]]), (True, ["100.64.0.3"]))
        self.assertTrue(k["lan"])

    def test_chi_nguoi_giu_moi_cap_nha_duoc(self):
        self.a.quyen("xin")
        self.b.quyen("xin")
        yid = self.q.xem("ca")["yeu_cau"][0]["id"]
        self.assertEqual(self.b.quyen("tra_loi", id=yid, cap=True).status_code, 423)
        self.assertEqual(self.b.quyen("nha").status_code, 423)
        self.assertEqual(self.a.quyen("tra_loi", id=999, cap=True).status_code, 409)
        self.assertEqual(self.lai(), ["ca"])

    def test_nha_khi_nguoi_xin_khong_co_luong_live_thi_phai_bam_lai(self):
        self.a.quyen("xin")
        self.b.quyen("xin")
        self.assertTrue(self.a.quyen("nha").get_json()["ok"])
        self.assertEqual(self.lai(), [])                                  # không chắc tab còn sống: không tự cấp
        self.assertEqual(self.b.quyen("xin").get_json()["ket_qua"], "duoc")

    def test_ten_may(self):
        self.a.quyen("xin", ten="  Máy\n\tbàn " + "x" * 60)
        self.assertEqual(self.q.xem()["nguoi_lai"]["ten"], ("Máy bàn " + "x" * 60)[:24])
        self.a.quyen("ten", ten="")
        self.assertEqual(self.q.xem()["nguoi_lai"]["ten"], "100.64.0.1")
        self.assertEqual(quyen_lai.sach_ten({"x": 1}, "ip"), "ip")

    def test_ip_la_khong_xin_duoc(self):
        la = Tab("cx", "192.168.1.9")
        for viec in ("xin", "nha", "roi", "ten"):
            self.assertEqual(la.quyen(viec).status_code, 403, viec)
        self.assertFalse(la.mo()["duoc_phep"])
        self.assertEqual(la.goi("/api/map", name="x").status_code, 403)

    def test_ep_nha_chi_tu_127_0_0_1(self):
        self.a.quyen("xin")
        self.assertEqual(self.b.quyen("ep").status_code, 403)
        self.assertEqual(self.lai(), ["ca"])
        pi = Tab("", "127.0.0.1")
        self.assertTrue(pi.quyen("ep").get_json()["da_nha"])
        self.assertEqual(self.lai(), [])
        self.assertFalse(pi.quyen("ep").get_json()["da_nha"])
        self.zero_bytes()

    def test_qua_nhieu_yeu_cau(self):
        self.a.quyen("xin")
        for k in range(quyen_lai.CHO_TOI_DA):
            self.assertEqual(self.q.xin(f"x{k}", "", "100.64.0.9"), "cho")
        self.assertEqual(self.b.quyen("xin").status_code, 429)


class TestNhaTuDong(Base):
    def setUp(self):
        super().setUp()
        self.a.mo()
        self.a.quyen("xin")
        self.a.dong()                                                     # tự tải lại sau khi được cấp: về luật thường
        self.a.mo()
        self.assertEqual(self.lai(), ["ca"])

    def test_f5_giu_quyen(self):
        self.a.dong()
        self.t += 2.9
        k = self.a.mo()
        self.assertTrue(k["la_toi"])
        lan = k["lan"]
        self.t += 5
        self.a.nhip()
        self.assertEqual((self.lai(), self.a.khung()["lan"]), (["ca"], lan))      # cùng lần cấp: không tải lại lần nữa

    def test_f5_trang_moi_noi_truoc_khi_tin_dong_cua_trang_cu_toi(self):
        cu, sse = self.a.trang, self.a.sse
        self.a.mo()
        self.a.c.post("/api/quyen/roi", json={"cid": "ca", "trang": cu}, environ_base={"REMOTE_ADDR": self.a.ip})
        sse.close()
        self.t += 3.5
        self.assertEqual(self.lai(), ["ca"])

    def test_f5_cham_nhip_som_cua_trang_moi_tinh_la_noi_lai(self):
        self.a.dong()
        self.t += 2.5
        self.a.n += 1                                                     # trang mới mới chạy tới <head>
        self.assertTrue(self.a.nhip()["giu_quyen"])
        self.t += 2.5
        self.a.nhip()                                                     # nhịp sau không gia hạn thêm
        self.assertEqual(self.lai(), ["ca"])
        self.t += 0.6
        self.assertEqual(self.lai(), [])

    def test_dong_tab_nha_sau_3_s(self):
        self.a.dong()
        self.t += 2.9
        self.assertEqual(self.lai(), ["ca"])
        self.assertEqual(self.b.quyen("xin").get_json()["ket_qua"], "cho")       # còn trong ân hạn
        self.t += 0.2
        self.assertEqual(self.lai(), [])
        self.assertEqual(self.b.quyen("xin").get_json()["ket_qua"], "duoc")

    def test_sse_ngat_nha_sau_3_s_du_con_nhip(self):
        self.a.dut()
        for _ in range(2):
            self.t += 1.4
            self.assertTrue(self.a.nhip()["giu_quyen"])
        self.t += 0.3
        self.assertFalse(self.a.nhip()["giu_quyen"])
        self.assertEqual(self.lai(), [])

    def test_sse_noi_lai_kip_thi_giu(self):
        self.a.dut()
        self.t += 2.0
        self.a.n -= 1                                                     # vẫn trang cũ, chỉ mở lại luồng
        self.assertTrue(self.a.mo()["la_toi"])
        self.t += 5
        self.assertEqual(self.lai(), ["ca"])

    def test_hai_luong_cung_trang_dong_mot_van_giu(self):
        sse = self.a.sse
        self.a.n -= 1
        self.a.mo()                                                       # đổi trail_s: mở luồng mới rồi đóng luồng cũ
        sse.close()
        self.t += 4
        self.assertEqual(self.lai(), ["ca"])

    def test_mat_nhip_qua_han_du_sse_con_mo(self):
        self.t += quyen_lai.NHIP_QUA_HAN_S - 0.1
        self.assertEqual(self.lai(), ["ca"])
        self.t += 0.2
        self.assertEqual(self.lai(), [])

    def test_nguoi_xin_dong_tab_thi_yeu_cau_mat(self):
        self.b.mo()
        self.b.quyen("xin")
        self.b.dong()
        self.assertEqual(len(self.a.khung()["yeu_cau"]), 1)
        self.t += 3.1
        self.assertEqual(self.a.khung()["yeu_cau"], [])

    def test_ket_qua_nghi_vao_su_kien(self):
        self.a.dong()
        self.t += 3.1
        self.lai()
        chu = " | ".join(e["text"] for e in self.state.snapshot()["events"])
        self.assertIn("nhận quyền", chu)
        self.assertIn("nhả – đóng trang", chu)


class TestTuCap(Base):
    """Quyền thành rỗng mà có người chờ: tự cấp cho người xin ĐẦU TIÊN còn kết nối."""

    def setUp(self):
        super().setUp()
        self.e = Tab("ce", "100.64.0.3")
        for t in (self.a, self.b, self.e):
            t.mo()
        self.a.quyen("xin")
        self.a.dong()
        self.a.mo()
        self.b.quyen("xin")
        self.t += 0.5
        self.e.quyen("xin")

    def test_dong_tab_thi_nguoi_cho_1_tu_nhan(self):
        self.a.dong()
        self.t += 2.9
        self.assertFalse(self.b.khung()["la_toi"])
        self.t += 0.2
        k = self.b.khung()
        self.assertTrue(k["la_toi"] and k["lan"])                         # `lan` mới -> trang tự tải lại một lần
        self.assertEqual([y["ip"] for y in k["yeu_cau"]], ["100.64.0.3"])         # người sau vẫn chờ

    def test_mat_ket_noi_va_nha_tay_cung_vay(self):
        self.assertTrue(self.a.quyen("nha").get_json()["ok"])
        self.assertTrue(self.b.khung()["la_toi"])
        self.b.dong()
        self.b.mo()
        self.b.dut()
        self.t += 3.1
        self.assertTrue(self.e.khung()["la_toi"])

    def test_nguoi_cho_1_da_mat_thi_cap_cho_2(self):
        self.b.dut()
        self.t += 0.5
        self.a.quyen("nha")
        self.assertTrue(self.e.khung()["la_toi"])

    def test_nguoi_cho_dang_f5_thi_nhan_khi_noi_lai(self):
        self.e.quyen("thoi")
        self.b.dong()
        self.a.quyen("nha")
        self.assertIsNone(self.a.khung()["nguoi_lai"])
        self.t += 1
        self.assertTrue(self.b.mo()["la_toi"])

    def test_nguoi_moi_khong_chen_duoc_len_truoc(self):
        self.a.dong()
        self.t += 3.1
        self.assertEqual(self.d.quyen("xin").get_json()["ket_qua"], "cho")
        self.assertTrue(self.q.giu("cb"))

    def test_nguoi_vua_nhan_khong_noi_lai_thi_toi_nguoi_ke(self):
        self.a.quyen("nha")
        self.b.dong()
        self.t += 9.9
        self.assertFalse(self.e.khung()["la_toi"])
        self.t += 0.2
        self.assertTrue(self.e.khung()["la_toi"])

    def test_dang_co_lenh_chay_do_thi_doi_xong_moi_cap(self):
        ra = []
        with self.q.lenh("ca"):
            th = threading.Thread(target=lambda: ra.append(self.q.nha("ca")))
            th.start()
            th.join(2.0)
            self.assertEqual((ra, self.q._nguoi), ([True], None))         # không kẹt, chưa cấp
        self.assertTrue(self.b.khung()["la_toi"])


class TestKiemQuyen(Base):
    """Kiểm ở MÁY CHỦ: gọi thẳng API cũng không qua được."""

    def test_moi_duong_ghi_tra_423_khi_khong_giu_quyen(self):
        """Quét bảng đường dẫn của Flask: API ghi thêm sau này mặc định cũng cần quyền."""
        mien = set(webapp.KHONG_CAN_QUYEN)
        self.a.quyen("xin")
        n = 0
        for r in webapp.app.url_map.iter_rules():
            for m in r.methods - {"GET", "HEAD", "OPTIONS"}:
                if r.rule in mien or r.rule.startswith("/api/quyen/"):
                    continue
                url = r.rule.replace("<name>", "a.json")
                self.assertNotIn("<", url)
                res = self.b.goi(url, method=m)
                self.assertEqual((res.status_code, res.get_json()["ma_loi"]), (423, "KHONG_CO_QUYEN"), (m, url))
                n += 1
        self.assertGreater(n, 25)
        self.zero_bytes()

    def test_cac_lenh_nguoi_dung_neu_deu_nam_trong_bang(self):
        co = {(m, r.rule) for r in webapp.app.url_map.iter_rules() for m in r.methods}
        for m, u in (("POST", "/api/ctl/goto"), ("POST", "/api/ctl/xoay"), ("POST", "/api/ctl/xoay_tay"), ("POST", "/api/ctl/tiep"), ("POST", "/api/ctl/unlock"),
                     ("POST", "/api/ctl/route"), ("POST", "/api/ctl/route_cancel"), ("PUT", "/api/ctl/points"),
                     ("DELETE", "/api/ctl/points"), ("POST", "/api/ctl/pose"), ("POST", "/api/ctl/xac_nhan"),
                     ("POST", "/api/map"), ("POST", "/api/obstacles/<name>"), ("POST", "/api/tags/batch"),
                     ("POST", "/api/quet/che_do"), ("POST", "/api/ctl/cho_moc"), ("POST", "/api/ctl/quet_tag")):
            self.assertIn((m, u), co)
            self.assertNotIn(u, webapp.KHONG_CAN_QUYEN)

    def test_chua_ai_giu_cung_423(self):
        r = self.a.goi("/api/ctl/goto", i=6, j=4)
        self.assertEqual((r.status_code, r.get_json()["nguoi_lai"]), (423, None))
        self.zero_bytes()

    def test_pause_stop_may_nao_cung_bam_duoc(self):
        self.a.quyen("xin")
        for t in (self.b, Tab("moi", "100.64.0.7")):
            self.assertTrue(t.goi("/api/ctl/pause").get_json()["ok"])
            self.assertTrue(t.goi("/api/ctl/stop").get_json()["ok"])
        self.assertEqual(self.link.names(), ["PAUSE", "STOP"] * 2)
        self.assertEqual(self.b.goi("/api/ctl/unlock").status_code, 423)          # STOP khoá web; mở lại phải có quyền
        self.assertTrue(self.watch.khoa)

    def test_doc_thi_khong_can_quyen(self):
        for url in ("/api/maps", "/api/live", "/api/ctl/points", "/api/tags"):
            self.assertEqual(self.b.c.get(url, environ_base={"REMOTE_ADDR": self.b.ip}).status_code, 200, url)

    def test_dau_de_dung_cho_yeu_cau_khong_co_cid_trong_than(self):
        self.a.quyen("xin")
        goi = lambda cid: self.a.c.delete("/api/track", headers={"X-Agv-Cid": cid},
                                          environ_base={"REMOTE_ADDR": self.a.ip}).status_code
        self.assertEqual((goi("ca"), goi("cb"), goi("")), (200, 423, 423))


class TestChuyenKhiRun(Base):
    def setUp(self):
        super().setUp()
        self.a.mo()
        self.b.mo()
        self.a.quyen("xin")
        r = self.a.goi("/api/ctl/route", diem=[list(A), list(B)])
        if r.status_code == 409:                                          # hộp xác nhận phòng
            self.a.goi("/api/ctl/xac_nhan", phien=r.get_json()["xn"]["phien"])
            r = self.a.goi("/api/ctl/route", diem=[list(A), list(B)])
        self.assertTrue(r.get_json()["ok"], r.get_json())

    def buoc(self, *tabs, dt=0.5, n=1, mode="RUN"):
        for _ in range(n):
            self.t += dt
            self.sta(mode)
            for t in tabs:
                t.nhip()
            self.route.tick()
            self.watch.tick()

    def cap(self):
        self.b.quyen("xin")
        yid = self.a.khung()["yeu_cau"][0]["id"]
        self.assertTrue(self.a.quyen("tra_loi", id=yid, cap=True).get_json()["ok"])

    def test_nguoi_moi_tiep_noi_lo_trinh_va_nhip_song(self):
        self.buoc(self.a, n=4)
        self.cap()
        self.buoc(self.b, n=12)                                           # 6 s, người cũ im: xe không bị PAUSE
        self.assertTrue(self.route.active())
        self.t += 0.5
        self.evt_done(A)
        self.buoc(self.b, mode="DONE")
        self.assertEqual(self.gotos(), [goc.XY[A], goc.XY[B]])            # chặng kế vẫn gửi
        self.buoc(self.b, n=10)
        self.assertEqual(self.link.names(), ["GOTO", "GOTO"])

    def test_nhip_cua_nguoi_cu_khong_con_giu_xe_chay(self):
        self.buoc(self.a, n=2)
        self.cap()
        self.tai_lai(self.b, 1)
        self.buoc(self.a, n=8)                                            # chỉ người cũ gửi nhịp
        self.assertFalse(self.route.active())
        self.assertEqual(self.link.names(), ["GOTO", "PAUSE"])

    def tai_lai(self, tab, giay):
        """Trang vừa được cấp tự tải lại, mất `giay` giây không có liên lạc nào."""
        tab.dong()
        self.buoc(n=int(giay * 2))
        tab.mo()

    def test_cap_khi_run_tai_lai_8_s_khong_pause(self):
        self.buoc(self.a, n=2)
        self.cap()
        self.tai_lai(self.b, 8)
        self.buoc(self.b, n=6)
        self.assertEqual((self.link.names(), self.lai(), self.route.active()), (["GOTO"], ["cb"], True))

    def test_cap_khi_run_tai_lai_11_s_thi_pause_va_mat_quyen(self):
        self.buoc(self.a, n=2)
        self.cap()
        self.b.dong()
        self.buoc(n=20)                                                   # đúng 10 s: còn trong hạn
        self.assertEqual((self.link.names(), self.lai()), (["GOTO"], ["cb"]))
        self.buoc(n=2)
        self.assertEqual((self.link.names(), self.lai(), self.route.active()), (["GOTO", "PAUSE"], [], False))

    def test_noi_lai_xong_thi_ve_luat_3_s(self):
        self.buoc(self.a, n=2)
        self.cap()
        self.tai_lai(self.b, 2)                                           # nối lại ở giây thứ 2
        self.buoc(n=6)
        self.assertEqual(self.link.names(), ["GOTO"])
        self.buoc(n=1)                                                    # 3,5 s im lặng, mới 5,5 s kể từ lúc cấp
        self.assertEqual(self.link.names(), ["GOTO", "PAUSE"])

    def test_chang_ke_gui_trong_luc_tai_lai_van_huong_han_10_s(self):
        self.buoc(self.a, n=2)
        self.cap()
        self.b.dong()
        self.buoc(n=8)
        self.evt_done(A)
        self.buoc(mode="DONE")
        self.buoc(n=5)                                                    # đã 7 s, chặng 2 vừa gửi
        self.b.mo()
        self.buoc(self.b, n=6)
        self.assertEqual((self.link.names(), self.route.active()), (["GOTO", "GOTO"], True))

    def test_nha_giua_han_10_s_thi_ve_luat_3_s(self):
        self.buoc(self.a, n=2)
        self.cap()
        self.b.quyen("nha")
        self.buoc(n=7)
        self.assertEqual(self.link.names(), ["GOTO", "PAUSE"])

    def test_dong_tab_khi_run_nguoi_cho_tiep_noi_khong_pause(self):
        self.a.dong()
        self.a.mo()
        self.b.quyen("xin")
        self.buoc(self.a, self.b, n=2)
        self.a.dong()
        self.buoc(dt=0.2, n=16)
        self.assertEqual(self.lai(), ["cb"])
        self.tai_lai(self.b, 5)
        self.buoc(self.b, n=6)
        self.assertEqual((self.link.names(), self.route.active()), (["GOTO"], True))

    def test_nguoi_vua_nhan_khong_noi_lai_thi_xe_pause_du_con_nguoi_cho(self):
        """Hạn 10 s không được cộng dồn qua từng người chờ khi không ai canh xe."""
        self.d.mo()
        self.buoc(self.a, n=2)
        self.d.quyen("xin")
        self.cap()                                                        # người giữ cấp cho yêu cầu đầu trong dãy
        self.b.quyen("xin")
        nguoi = self.lai()[0]
        (self.d if nguoi == "cd" else self.b).dong()
        self.buoc(n=22)
        self.assertEqual(self.link.names(), ["GOTO", "PAUSE"])
        self.assertEqual(len(self.lai()), 1)
        self.assertNotEqual(self.lai(), [nguoi])

    def test_nguoi_cu_het_lai_nguoi_moi_lai_duoc(self):
        self.buoc(self.a, n=2)
        self.cap()
        self.assertEqual(self.a.goi("/api/ctl/route_cancel").status_code, 423)
        self.assertTrue(self.route.active())
        r = self.b.goi("/api/ctl/route_cancel").get_json()
        self.assertTrue(r["huy"])

    def test_f5_khi_run_khong_dung_xe(self):
        self.buoc(self.a, n=2)
        self.a.dong()
        self.buoc(dt=0.5, n=5)                                            # tải trang mất 2,5 s
        self.a.n += 1
        self.a.nhip()
        self.a.n -= 1
        self.a.mo()
        self.buoc(self.a, n=10)
        self.assertTrue(self.route.active())
        self.assertEqual((self.link.names(), self.lai()), (["GOTO"], ["ca"]))

    def test_nha_quyen_khi_run_khong_ai_nhan_thi_pause(self):
        self.buoc(self.a, n=2)
        self.a.quyen("nha")
        self.buoc(self.a, n=7)                                            # trang cũ có gửi nhịp cũng không tính
        self.assertEqual(self.link.names(), ["GOTO", "PAUSE"])

    def test_nha_roi_nguoi_khac_nhan_kip_thi_chay_tiep(self):
        self.buoc(self.a, n=2)
        self.a.quyen("nha")
        self.buoc(n=3)
        self.b.quyen("xin")
        self.buoc(self.b, n=10)
        self.assertTrue(self.route.active())
        self.assertEqual(self.link.names(), ["GOTO"])

    def test_nguoi_xem_pause_nguoi_lai_chay_tiep(self):
        self.buoc(self.a, n=2)
        self.assertTrue(self.b.goi("/api/ctl/pause").get_json()["ok"])
        self.assertTrue(self.route.active())
        self.assertEqual(self.lai(), ["ca"])

    def test_chuyen_quyen_cho_lenh_dang_gui_xong(self):
        """Nguyên tử: lệnh đặt chủ của người cũ đang chạy dở thì việc cấp quyền phải đợi nó xong."""
        self.b.quyen("xin")
        yid = self.q.xem("ca")["yeu_cau"][0]["id"]
        xong = threading.Event()
        with self.q.lenh("ca") as con:
            self.assertTrue(con)
            th = threading.Thread(target=lambda: (self.q.tra_loi("ca", yid, True), xong.set()))
            th.start()
            self.assertFalse(xong.wait(0.2))
            self.assertEqual(self.route._r["owner"], "ca")
        self.assertTrue(xong.wait(2.0))
        th.join(2.0)
        self.assertEqual((self.lai(), self.route._r["owner"], self.watch._armed["owner"]), (["cb"], "cb", "cb"))
        with self.q.lenh("ca") as con:
            self.assertFalse(con)


class TestGiaLap(unittest.TestCase):
    def test_nhip_van_giu_quyen_khi_dieu_khien_tat(self):
        """--sim: không có đường ghi nhưng sửa bản đồ vẫn cần quyền, nên nhịp sống không được trả 503."""
        for ten, moi in (("CTL", None), ("QUYEN", quyen_lai.QuyenLai())):
            self.addCleanup(setattr, webapp, ten, getattr(webapp, ten))
            setattr(webapp, ten, moi)
        t = Tab("ca", "127.0.0.1")
        t.quyen("xin")
        self.assertEqual(t.nhip(), {"ok": True, "theo_doi": False, "giu_quyen": True})


if __name__ == "__main__":
    unittest.main()
