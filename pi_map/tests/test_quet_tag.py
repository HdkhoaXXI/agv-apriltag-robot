# -*- coding: utf-8 -*-
"""Bản 2.1.0: quét tag khi dừng – chọn tag + góc quay (`tag_predict`), bước quét trong `ctl_lotrinh`, công tắc.

CHỈ máy chủ AF_UNIX giả, đồng hồ giả, không luồng nền."""
import json
import math
import pathlib
import tempfile
import types
import unittest

import test_cho_pose as goc          # ChoBase (+ hàng rào nohw)

import tests  # noqa: F401, E402  (cô lập trạng thái máy thật)
import app as webapp
import quyen_thu
import cho_pose
import esp_ctl
import tag_predict

A, B = goc.A, goc.B
CAM = 0.14                           # camera trước tâm xe (m)


def tag(i, x, y):
    return types.SimpleNamespace(id=i, x=x, y=y)


def predictor(*tags, cam_y=0.0, fov=23.0, tam=(0.4, 1.75), che=()):
    """TagPredictor thật với cấu hình / hình chiếu giả: thấy tag khi nó trong nón ±fov° và tầm `tam` của camera."""
    tp = tag_predict.TagPredictor()
    ext = types.SimpleNamespace(t=(CAM, cam_y, 0.25), rpy_deg=(0.0, 0.0, 0.0))

    def thay(cfg, K, robot):
        x, y, th = robot
        cx = x + math.cos(th) * CAM - math.sin(th) * cam_y
        cy = y + math.sin(th) * CAM + math.cos(th) * cam_y
        ids = []
        for t in cfg.tags.values():
            goc_ = math.atan2(t.y - cy, t.x - cx) - th
            lech = abs(math.degrees(math.atan2(math.sin(goc_), math.cos(goc_))))
            if t.id not in che and lech <= fov and tam[0] <= math.hypot(t.x - cx, t.y - cy) <= tam[1]:
                ids.append(t.id)
        return ids, 1.0, 1.0

    tp._loaded, tp._predict = True, thay
    tp._cfg = types.SimpleNamespace(tags={t.id: t for t in tags}, extrinsic=ext)
    return tp


class TestChonTag(unittest.TestCase):
    def test_khong_co_tag_trong_1_m(self):
        tp = predictor(tag(1, 1.01, 0.0), tag(2, 0.0, -2.0))
        self.assertEqual(tp.tag_gan(0, 0), [])

    def test_xep_gan_truoc(self):
        tp = predictor(tag(1, 0.9, 0.0), tag(2, 0.0, 0.6), tag(3, 1.2, 0.0))
        self.assertEqual([(i, round(d, 2)) for i, d in tp.tag_gan(0, 0)], [(2, 0.6), (1, 0.9)])

    def test_goc_quay(self):
        tp = predictor(tag(1, 0.9, 0.0), tag(2, 0.0, 0.8), tag(3, -0.7, 0.0), cam_y=0.03)
        self.assertEqual(tp.quay_toi(1, 0, 0, 0), 0)                      # đã trong khung
        for i, mong in ((2, 90), (3, 180)):
            g = tp.quay_toi(i, 0, 0, 0)
            self.assertAlmostEqual(abs(math.degrees(g / 1000.0)), mong, delta=4)
            self.assertLessEqual(abs(g), esp_ctl.TURN_MAX_MRAD)
            self.assertEqual(tp.quay_toi(i, 0, 0, g), 0)                  # quay xong thì thấy

    def test_trong_khung_khong_duoc_thi_bo(self):
        tp = predictor(tag(1, 0.3, 0.0), tag(2, 0.0, 0.8), che=(2,))      # 1 gần quá tầm, 2 bị che
        self.assertIsNone(tp.quay_toi(1, 0, 0, 1000))
        self.assertIsNone(tp.quay_toi(2, 0, 0, 0))
        self.assertIsNone(tp.quay_toi(9, 0, 0, 0))

    def test_khong_du_doan_duoc(self):
        tp = tag_predict.TagPredictor()
        tp._loaded = True
        self.assertEqual((tp.tag_gan(0, 0), tp.quay_toi(1, 0, 0, 0)), ([], None))

    def test_hinh_hoc_that_cua_localize(self):
        tp = tag_predict.TagPredictor()
        if not tp.available():
            self.skipTest("khong co numpy / cv2 / file hieu chuan")
        t = min(tp._cfg.tags.values(), key=lambda t: t.id)
        # Đứng trước tag theo pháp tuyến, quay lưng lại: phải tìm được góc quay gần 180°.
        # Cự ly KHÔNG viết cứng: tag chỉ lọt TRỌN khung trong một dải (quá gần thì tràn khung – với extrinsic
        # 20/12 (z 0,310, pitch 0) thì 0,8 m đã là "một phần"), nên quét dải rồi lấy cự ly đầu tiên hợp lệ.
        goc, cu_ly = None, None
        for cm in range(80, 201, 10):
            d = cm / 100.0
            x, y = (t.x + d * math.cos(t.yaw)) * 1000, (t.y + d * math.sin(t.yaw)) * 1000
            g = tp.quay_toi(int(t.id), x, y, t.yaw * 1000)
            if g is not None:
                goc, cu_ly = g, (x, y, d)
                break
        self.assertIsNotNone(goc, "khong cu ly nao trong 0,8..2,0 m thay tron tag ID%d" % t.id)
        x, y, _ = cu_ly
        self.assertGreater(abs(goc), 2800)
        self.assertEqual(tp.quay_toi(int(t.id), x, y, t.yaw * 1000 + goc), 0)


class QuetBase(goc.ChoBase):
    """Xe tới mốc A = ô (6, 4) rồi đứng ở `self.xy`, hướng 0; tag đặt tương đối so với chỗ đó."""

    def setUp(self):
        super().setUp()
        self.bat = True
        self.xy = tuple(v + d for v, d in zip(goc.goc.XY[A], (20, 0)))

    def tags(self, *ds, **kw):
        """`ds` = (id, khoảng cách m, hướng độ) tính từ chỗ xe đứng."""
        x, y = self.xy[0] / 1000.0, self.xy[1] / 1000.0
        tp = predictor(*[tag(i, x + d * math.cos(math.radians(a)), y + d * math.sin(math.radians(a)))
                         for i, d, a in ds], **kw)
        self.route.attach_scan(lambda: self.bat, tp)

    def odo(self, v=0, w=0, th=0):
        self.th = th or getattr(self, "th", 0)
        self.frame("ODO", 1000, self.xy[0], self.xy[1], self.th, v, w)

    def turns(self):
        return [int(f[2]) for f in self.link.frames() if f[0] == "TURN"]

    def quay_xong(self):
        g = self.turns()[-1]
        self.t += 0.5
        self.th = self.th + g
        self.odo()
        self.frame("EVT", 2000, "TURN_DONE", g, g, 0)
        self.sta("DONE")
        self.step()

    def toi_va_het_gio(self, *pts):
        self.th = 0
        self.bat_dau(*pts)
        self.toi(A)
        self.chay(4.0)


class TestQuet(QuetBase):
    def test_khong_co_tag_thi_nhu_1_7(self):
        self.tags((1, 1.3, 90))
        self.toi_va_het_gio()
        self.assertEqual(self.link.names(), ["GOTO", "GOTO"])
        self.assertEqual(len(self.dong("NOFIX")), 1)

    def test_pose_o_tag_dau_thi_dung_quet(self):
        self.tags((2, 0.9, -90), (5, 0.6, 90))
        self.toi_va_het_gio()
        self.assertEqual(self.link.names(), ["GOTO", "TURN"])
        self.assertAlmostEqual(self.turns()[0], 1571, delta=80)          # tag GẦN (ID5) trước
        s = self.snap()
        self.assertEqual((s["quet"], s["xoay"], s["da_toi"]), (5, None, 0))
        self.assertEqual(self.dong("NOFIX"), [])                         # chưa ghi: còn đang quét
        self.quay_xong()
        self.chay(0.7)
        self.fix("SET")
        self.chay(0.1)
        self.assertEqual(self.link.names(), ["GOTO", "TURN", "GOTO"])     # không quay về hướng cũ
        self.assertEqual((len(self.dong("CO_POSE")), self.dong("NOFIX")), (1, []))
        self.assertEqual([len(self.dong(k)) for k in ("GUI_QUET", "QUET_XONG")], [1, 1])
        self.assertIsNone(self.snap().get("quet"))

    def test_het_tag_ghi_nofix_roi_di(self):
        self.tags((2, 0.9, -90), (5, 0.6, 90))
        self.toi_va_het_gio()
        for _ in range(2):
            self.quay_xong()
            self.chay(4.0)
        self.assertEqual(self.link.names(), ["GOTO", "TURN", "TURN", "GOTO"])
        self.assertGreater(abs(self.turns()[1]), 2900)                    # từ +90° sang -90°
        self.assertEqual(len(self.dong("NOFIX")), 1)

    def test_tag_ngoai_khung_bi_bo_va_tag_dang_thay_khong_quay(self):
        self.tags((1, 0.7, 0), (2, 0.3, 90), (3, 0.9, 180))              # 1 đang thấy, 2 gần quá tầm
        self.toi_va_het_gio()
        self.assertEqual(self.link.names(), ["GOTO", "TURN"])
        self.assertGreater(abs(self.turns()[0]), 2900)                   # chỉ còn ID3

    def test_nak_wall_bo_tag_va_di_tiep(self):
        self.tags((2, 0.9, -90), (5, 0.6, 90))
        self.link.nak = {"TURN": "WALL"}
        self.toi_va_het_gio()
        self.assertEqual(self.link.names(), ["GOTO", "TURN", "TURN", "GOTO"])
        self.assertEqual((len(self.dong("QUET_BO")), len(self.dong("NOFIX"))), (2, 1))
        self.frame("NAK", 9, "TURN", "WALL")                             # cùng NAK nghe được muộn ở lớp đọc
        self.chay(0.5, mode="RUN")
        self.assertTrue(self.snap()["chay"])

    def test_nak_khac_thi_huy(self):
        self.tags((5, 0.6, 90))
        self.link.nak = {"TURN": "STATE"}
        self.toi_va_het_gio()
        s = self.snap()
        self.assertEqual((s["chay"], s["ly_do"]), (False, "TURN quét tag ID 5 bị NAK STATE"))

    def test_pause_luc_quay_tam_dung_pause_luc_cho_thi_huy(self):
        self.tags((5, 0.6, 90))
        self.toi_va_het_gio()
        self.route.command("PAUSE", "w1")
        self.chay(0.5, mode="PAUSE")
        s = self.snap()
        self.assertEqual((s["chay"], s["tam_dung"]), (True, True))
        self.route.command("GO", "w1")
        self.chay(0.5, mode="RUN")
        self.quay_xong()
        self.route.command("PAUSE", "w1")
        self.assertIn("đứng chờ", self.snap()["ly_do"])

    def test_diem_dung_tien_do_khi_huy_luc_quet_o_moc(self):
        self.tags((5, 0.6, 90))
        self.toi_va_het_gio()
        self.route.cancel("x")
        self.assertEqual(self.route.tien_do_info()["k"], 1)              # mốc a đã tới

    def test_moc_co_xoay_quet_sau_khi_xoay(self):
        self.tags((5, 0.6, -90))
        self.th = 0
        self.assertTrue(self.route.start_route("w1", [{"i": A[0], "j": A[1], "xoay": 90},
                                                      {"i": B[0], "j": B[1]}])["ok"])
        self.run_leg()
        self.toi(A)
        self.chay(4.0)
        self.assertEqual(self.turns(), [1571])                           # ô Xoay, chưa quét
        self.quay_xong()
        self.chay(4.0)
        self.assertEqual(len(self.turns()), 2)                           # giờ mới quét
        self.assertEqual(self.snap()["quet"], 5)

    def test_t_max_0_khong_quet(self):
        self.tags((5, 0.6, 90))
        self.route.attach_wait(lambda: dict(goc.CHO, t_max_ms=0), self.info.get)
        self.toi_va_het_gio()
        self.assertEqual(self.turns(), [])

    def test_cong_tac_tat_y_het_1_7(self):
        self.bat = False
        self.tags((5, 0.6, 90))
        self.toi_va_het_gio()
        self.assertEqual(self.link.names(), ["GOTO", "GOTO"])
        self.assertEqual(len(self.dong("NOFIX")), 1)
        self.run_leg()
        self.frame("NAK", 9, "TURN", "WALL")                             # như 1.7.0: NAK nghe được là huỷ
        self.chay(0.5, mode="RUN")
        self.assertIn("NAK TURN WALL", self.snap()["ly_do"])

    def test_doi_cong_tac_co_hieu_luc_lan_dung_ke(self):
        self.tags((5, 0.6, 90))
        self.bat = False
        self.th = 0
        self.bat_dau()
        self.toi(A)
        self.bat = True
        self.chay(4.0)
        self.assertEqual(len(self.turns()), 1)


class TestPhamVi(QuetBase):
    def quet(self, r_m, *ds):
        self.tags(*ds)
        self.route.attach_scan(lambda: True, self.route._quet_tag, lambda: r_m)
        self.toi_va_het_gio()
        return len(self.turns())

    def test_mac_dinh_1_0_y_het(self):
        tp = predictor(tag(1, 0.99, 0.0), tag(2, 1.01, 0.0))
        self.assertEqual([i for i, _ in tp.tag_gan(0, 0)], [1])
        self.assertEqual(tp.tag_gan(0, 0), tp.tag_gan(0, 0, 1.0))

    def test_0_5_bo_tag_0_8_m(self):
        self.assertEqual(self.quet(0.5, (5, 0.8, 90)), 0)
        self.assertEqual(len(self.dong("NOFIX")), 1)

    def test_2_0_nhan_tag_1_5_m(self):
        self.assertEqual(self.quet(2.0, (5, 1.5, 90)), 1)
        self.assertEqual(self.dong("GUI_QUET")[0]["ly_do_huy"], "pham vi 2.0 m")
        self.assertIn("phạm vi 2.0 m", json.dumps(self.route._notes, ensure_ascii=False))


class TestPhamViCauHinh(unittest.TestCase):
    def test_kep_va_file_cu(self):
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / "c.json"
            cu = dict(goc.CHO, t_max_ms=1500)
            cu.pop("quet_tag_r_m", None)
            p.write_text(json.dumps(cu))                                  # file cũ không có khoá
            self.assertEqual(cho_pose.doc_cau_hinh(p)["quet_tag_r_m"], 1.0)
            for vao, ra in ((0.1, 0.3), (5.0, 3.0), (1.24, 1.2), (2, 2.0)):
                p.write_text(json.dumps(dict(cu, quet_tag_r_m=vao)))
                self.assertEqual(cho_pose.doc_cau_hinh(p)["quet_tag_r_m"], ra, vao)
            with self.assertLogs("cho_pose", "WARNING"):
                cho_pose.dat_quet_r(9.0, p)
            c = cho_pose.doc_cau_hinh(p)                                  # file .local chỉ có khoá phạm vi
            self.assertEqual((c["quet_tag_r_m"], c["t_max_ms"], c["quet_tag"]), (3.0, 1500, True))
            cho_pose.dat_quet(False, p)
            cho_pose.dat_quet_r(None, p)
            c = cho_pose.doc_cau_hinh(p)
            self.assertEqual((c["quet_tag_r_m"], c["quet_tag"]), (2.0, False))   # về số của file chính
            for sai in ("1", True, float("nan")):
                self.assertRaises(ValueError, cho_pose.dat_quet_r, sai, p)

    def test_file_mac_dinh_1_0(self):
        d = json.loads((pathlib.Path(cho_pose.__file__).parent / "cho_on_dinh.json").read_text(encoding="utf-8"))
        self.assertEqual(d["quet_tag_r_m"], 1.0)


class TestCongTac(unittest.TestCase):
    def test_file_local(self):
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / "c.json"
            p.write_text(json.dumps(dict(goc.CHO, t_max_ms=1500)))
            self.assertTrue(cho_pose.doc_cau_hinh(p)["quet_tag"])         # không khai = bật
            cho_pose.dat_quet(False, p)
            self.assertEqual(cho_pose.doc_cau_hinh(p)["t_max_ms"], 1500)
            self.assertFalse(cho_pose.da_chinh(p))
            cho_pose.dat_t_max(700, p)
            c = cho_pose.doc_cau_hinh(p)
            self.assertEqual((c["quet_tag"], c["t_max_ms"]), (False, 700))
            cho_pose.ve_mac_dinh(p)                                       # "Mặc định" không đụng công tắc
            self.assertFalse(cho_pose.doc_cau_hinh(p)["quet_tag"])
            self.assertRaises(ValueError, cho_pose.dat_quet, 1, p)

    def test_file_mac_dinh_bat(self):
        d = json.loads((pathlib.Path(cho_pose.__file__).parent / "cho_on_dinh.json").read_text(encoding="utf-8"))
        self.assertIs(d["quet_tag"], True)


class TestApiQuet(QuetBase):
    def setUp(self):
        super().setUp()
        tam = tempfile.TemporaryDirectory()
        self.addCleanup(tam.cleanup)
        p = pathlib.Path(tam.name) / "c.json"
        p.write_text(json.dumps(dict(goc.CHO, t_max_ms=1500)))
        cu = webapp.CTL, webapp.CHO_FILE
        self.addCleanup(lambda: (setattr(webapp, "CTL", cu[0]), setattr(webapp, "CHO_FILE", cu[1])))
        webapp.CTL, webapp.CHO_FILE = self.watch, p
        self.c = quyen_thu.may()

    def post(self, bat, ip="127.0.0.1"):
        return self.c.post("/api/ctl/quet_tag", json={"cid": "w1", "bat": bat}, environ_base={"REMOTE_ADDR": ip})

    def test_ip_la_403(self):
        self.assertEqual(self.post(False, "192.168.1.5").status_code, 403)
        self.assertTrue(webapp.quet_tag_bat())
        self.zero_bytes()

    def test_tat_bat_khong_gui_gi(self):
        self.assertEqual(self.post(False).get_json(), {"ok": True, "quet_tag": False, "r_m": 1.0})
        self.assertFalse(webapp.quet_tag_bat())
        self.assertEqual(self.post("x").status_code, 400)
        self.assertTrue(self.post(True).get_json()["quet_tag"])
        self.zero_bytes()

    def test_pham_vi(self):
        def gui(ip="127.0.0.1", **body):
            return self.c.post("/api/ctl/quet_tag", json=dict(body, cid="w1"), environ_base={"REMOTE_ADDR": ip})
        self.assertEqual(gui("192.168.1.5", r_m=2.0).status_code, 403)
        self.assertEqual(webapp.quet_r(), 1.0)
        self.assertEqual(gui(r_m=5.0).get_json(), {"ok": True, "quet_tag": True, "r_m": 3.0})
        self.assertEqual(gui(r_m=None).status_code, 400)
        self.assertEqual(gui(mac_dinh=True).get_json()["r_m"], 1.0)
        self.go()
        self.assertEqual(gui(r_m=2.0).get_json()["ma_loi"], "LO_TRINH")
        self.assertEqual(webapp.quet_r(), 1.0)

    def test_khoa_khi_lo_trinh_chay(self):
        self.go()
        r = self.post(False)
        self.assertEqual((r.status_code, r.get_json()["ma_loi"]), (409, "LO_TRINH"))
        self.assertTrue(webapp.quet_tag_bat())


if __name__ == "__main__":
    unittest.main()
