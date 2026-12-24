# -*- coding: utf-8 -*-
"""Điểm tin cậy tag (`tin_tag.py`) + ước lượng WLS cộng dồn (`tag_wls.py`), và việc nối vào khảo sát.

Chạy: cd pi_nav && python3 -m unittest tests.test_tin_tag
Không mở socket / camera / cổng serial (hàng rào tests/nohw.py); không ghi apriltag.yaml.
"""
import math
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PI_NAV = os.path.dirname(HERE)
if PI_NAV not in sys.path:
    sys.path.insert(0, PI_NAV)

import geometry as geo                                                  # noqa: E402
import khao_sat                                                         # noqa: E402
import navconfig                                                        # noqa: E402
import tag_wls                                                          # noqa: E402
import tin_tag                                                          # noqa: E402

NG = tin_tag.nguong()


def qs(tid, x, y, th_deg=0.0, d=1.0, view=10.0, rms=0.2):
    return {"id": tid, "x": x, "y": y, "th": math.radians(th_deg), "d": d, "view": view, "rms": rms}


class TestNguong(unittest.TestCase):
    def test_mac_dinh_va_ghi_de(self):
        self.assertEqual(NG["xy_mm"], 50.0)
        self.assertEqual(NG["n_toi_thieu"], 5)
        self.assertFalse(NG["dung_odo"])
        ng = tin_tag.nguong({"xy_mm": 80, "n_toi_thieu": 3, "dung_odo": True, "khoa_la": 1})
        self.assertEqual((ng["xy_mm"], ng["n_toi_thieu"], ng["dung_odo"]), (80.0, 3, True))
        self.assertNotIn("khoa_la", ng)

    def test_nguong_wls_nam_chung_mot_muc(self):
        self.assertIn("wls_sigma_dat_mm", NG)          # tin_tag: của apriltag.yaml giữ cả ngưỡng WLS
        self.assertEqual(NG["wls_n_toi_thieu"], 5)

    def test_config_that_nap_duoc(self):
        cfg = navconfig.load_config()
        self.assertEqual(cfg.tin_tag["xy_mm"], 50.0)
        self.assertIn("x", cfg.room_mm())


class TestXepLoai(unittest.TestCase):
    def test_hai_tag_khop_thi_dat(self):
        t = tin_tag.TheoDoiTag(NG)
        for k in range(6):                              # 6 chỗ đứng khác nhau
            t.nap_khung([qs(1, 0.1 * k, 0.0), qs(2, 0.1 * k + 0.01, 0.0)])
        xl = t.xep_loai()
        self.assertEqual(xl[1]["loai"], "dat")
        self.assertEqual(xl[2]["nguon"], "tag")
        self.assertEqual(t.nghi_doi(), set())

    def test_mot_tag_trong_khung_khong_ket_luan_duoc(self):
        t = tin_tag.TheoDoiTag(NG)
        for k in range(20):
            t.nap_khung([qs(1, 0.1 * k, 0.0)])
        xl = t.xep_loai()
        self.assertEqual(xl[1]["loai"], "chua_ro")
        self.assertIn("2 tag", xl[1]["ly_do"])

    def test_dung_mot_cho_dung_khong_du_vi_tri(self):
        t = tin_tag.TheoDoiTag(NG)
        for _ in range(30):                             # 30 khung CÙNG một chỗ -> 1 vị trí
            t.nap_khung([qs(1, 0.0, 0.0), qs(2, 0.0, 0.0)])
        self.assertEqual(t.xep_loai()[1]["loai"], "chua_ro")

    def test_lech_nhat_quan_la_nghi_doi(self):
        t = tin_tag.TheoDoiTag(NG)
        for k in range(6):                              # 3 tag: tag 3 lệch ĐỀU 0,3 m theo +x
            t.nap_khung([qs(1, 0.1 * k, 0.0), qs(2, 0.1 * k, 0.0), qs(3, 0.1 * k + 0.3, 0.0)])
        xl = t.xep_loai()
        self.assertEqual(xl[3]["loai"], "nghi_doi")
        self.assertEqual(xl[1]["loai"], "dat")
        self.assertEqual(t.nghi_doi(), {3})

    def test_lech_tan_loan_khong_ket_luan(self):
        """Lệch to nhưng hướng lung tung = odo trôi / xe trượt, KHÔNG phải tag dời."""
        t = tin_tag.TheoDoiTag(NG)
        lech = [(0.4, 0.0), (-0.35, 0.2), (0.1, -0.45), (-0.2, 0.38), (0.45, 0.3), (-0.4, -0.25)]
        for k, (dx, dy) in enumerate(lech):
            t.nap_khung([qs(1, 0.1 * k, 0.0), qs(2, 0.1 * k, 0.0), qs(3, 0.1 * k + dx, dy)])
        xl = t.xep_loai()
        self.assertEqual(xl[3]["loai"], "chua_ro")
        self.assertIn("TÁN LOẠN", xl[3]["ly_do"])

    def test_hai_tag_cai_nhau_khong_quy_loi_cho_ai(self):
        t = tin_tag.TheoDoiTag(NG)
        for k in range(8):
            t.nap_khung([qs(1, 0.1 * k, 0.0), qs(2, 0.1 * k + 0.3, 0.0)])
        xl = t.xep_loai()
        self.assertEqual({xl[1]["loai"], xl[2]["loai"]}, {"chua_ro"})
        self.assertGreater(xl[1]["lech_mo_ho"], 0)

    def test_neo_la_loi_khai_khong_phai_do(self):
        t = tin_tag.TheoDoiTag(NG, neo=[5])
        t.nap_khung([qs(5, 0.0, 0.0)])
        xl = t.xep_loai()
        self.assertEqual((xl[5]["loai"], xl[5]["nguon"]), ("dat", "neo"))

    def test_do_khong_dong_y_thi_thang_neo(self):
        """Neo là lời khai; phép ĐO nói tag dời thì phép đo thắng."""
        t = tin_tag.TheoDoiTag(NG, neo=[3])
        for k in range(6):
            t.nap_khung([qs(1, 0.1 * k, 0.0), qs(2, 0.1 * k, 0.0), qs(3, 0.1 * k + 0.3, 0.0)])
        self.assertEqual(t.xep_loai()[3]["loai"], "nghi_doi")

    def test_odo_mac_dinh_chi_tinh_khong_ket_luan(self):
        ng_tat, ng_bat = tin_tag.nguong(), tin_tag.nguong({"dung_odo": True})
        for ng, mong in ((ng_tat, "chua_ro"), (ng_bat, "dat")):
            t = tin_tag.TheoDoiTag(ng)
            for k in range(6):
                t.nap_khung([qs(1, 0.1 * k, 0.0)], odo=(0.1 * k, 0.0, 0.0))
            xl = t.xep_loai()
            self.assertEqual(xl[1]["loai"], mong)
            self.assertEqual(xl[1]["n_xet_odo"], 6)     # luôn TÍNH, kể cả khi không dùng


class TestChonTag(unittest.TestCase):
    def test_uu_tien_tag_dat_va_bo_nghi_doi(self):
        xl = {1: {"loai": "dat", "dat": 10}, 2: {"loai": "chua_ro", "dat": 0}, 3: {"loai": "nghi_doi", "dat": 0}}
        c = tin_tag.chon_tag([qs(1, 1.0, 0.0), qs(2, 2.0, 0.0), qs(3, 9.0, 0.0)], xl, NG)
        self.assertEqual(c["ids"], [1])
        self.assertEqual(c["loai_dung"], "dat")
        self.assertAlmostEqual(c["pose"][0], 1.0)

    def test_nhieu_tag_dat_lay_trung_vi(self):
        xl = {i: {"loai": "dat", "dat": 10} for i in (1, 2, 3)}
        c = tin_tag.chon_tag([qs(1, 1.0, 0.0), qs(2, 1.1, 0.0), qs(3, 5.0, 0.0)], xl, NG)
        self.assertEqual(sorted(c["ids"]), [1, 2, 3])
        self.assertAlmostEqual(c["pose"][0], 1.1)       # trung vị, không phải trung bình
        self.assertIn("trung vị", c["ly_do"])

    def test_moi_tag_deu_nghi_doi_thi_khong_dat_pose(self):
        xl = {1: {"loai": "nghi_doi", "dat": 0}}
        c = tin_tag.chon_tag([qs(1, 1.0, 0.0)], xl, NG)
        self.assertEqual(c["ids"], [])
        self.assertIsNone(c["pose"])
        self.assertIn("NGHI DỜI", c["ly_do"])

    def test_diem_chon_theo_cu_ly_va_goc_nhin(self):
        tot = tin_tag.diem_chon({"d": 1.0, "view": 5.0, "rms": 0.2}, NG)
        xa = tin_tag.diem_chon({"d": 3.0, "view": 5.0, "rms": 0.2}, NG)
        xien = tin_tag.diem_chon({"d": 1.0, "view": 50.0, "rms": 0.2}, NG)
        self.assertGreater(tot, xa)
        self.assertGreater(tot, xien)


class TestDeXuat(unittest.TestCase):
    ROOM = {"x": (-1522.0, 1355.0), "y": (-1577.0, 1805.0)}

    def test_du_mau_va_mad_nho_thi_de_xuat(self):
        g = tin_tag.GopTam(NG)
        for k in range(6):
            g.nap(10, 1.353, 0.001 * k, 0.140, math.pi, size_mm=168.5, xac_nhan=[5], d_m=1.0, view_deg=10.0, o=k)
        d = g.de_xuat(self.ROOM)[0]
        self.assertEqual(d["quyet_dinh"], "đề xuất thêm")
        self.assertTrue(d["ap_dung_duoc"])
        self.assertEqual(d["tuong"], "+x")
        self.assertTrue(d["moi"])

    def test_thieu_mau_thi_khong_ap_dung_duoc(self):
        g = tin_tag.GopTam(NG)
        g.nap(10, 1.353, 0.0, 0.140, math.pi, xac_nhan=[5], o=0)
        d = g.de_xuat(self.ROOM)[0]
        self.assertFalse(d["ap_dung_duoc"])
        self.assertIn("quan sát", d["quyet_dinh"])

    def test_khong_co_tag_dat_xac_nhan_thi_khong_de_xuat(self):
        g = tin_tag.GopTam(NG)
        for k in range(6):
            g.nap(10, 1.353, 0.0, 0.140, math.pi, xac_nhan=(), o=k)
        d = g.de_xuat(self.ROOM)[0]
        self.assertFalse(d["ap_dung_duoc"])
        self.assertIn("ĐẠT", d["quyet_dinh"])

    def test_tuong_gan_nhat(self):
        self.assertEqual(tin_tag.tuong_gan_nhat(1350, 0, self.ROOM)[0], "+x")
        self.assertEqual(tin_tag.tuong_gan_nhat(-1520, 0, self.ROOM)[0], "-x")
        self.assertEqual(tin_tag.tuong_gan_nhat(0, 1800, self.ROOM)[0], "+y")
        self.assertEqual(tin_tag.tuong_gan_nhat(0, -1570, self.ROOM)[0], "-y")
        self.assertEqual(tin_tag.tuong_gan_nhat(1350, 0, self.ROOM)[1], 0)      # dọc tường = y

    def test_op_tag_dung_dang_cho_tag_table(self):
        g = tin_tag.GopTam(NG)
        for k in range(6):
            g.nap(10, 1.353, 0.0, 0.140, math.pi, size_mm=168.5, xac_nhan=[5], o=k)
        op = tin_tag.op_tag(g.de_xuat(self.ROOM)[0])
        self.assertEqual(op["thao_tac"], "them")
        self.assertEqual(op["tuong"], "+x")
        self.assertEqual(op["z_mm"], 140)
        self.assertIsNone(op["id_cu"])


class TestWls(unittest.TestCase):
    def test_sigma_tang_theo_binh_phuong_cu_ly(self):
        s1 = tag_wls.sigma_mm(1.0, 0.0, 0.1685, 745.0, NG)
        s2 = tag_wls.sigma_mm(2.0, 0.0, 0.1685, 745.0, NG)
        nen = NG["wls_sigma_nen_mm"]
        self.assertGreater(s2, s1)
        # phần phụ thuộc cự ly tăng gấp 4 khi cự ly gấp đôi
        p1 = math.sqrt(max(0.0, s1 ** 2 - nen ** 2))
        p2 = math.sqrt(max(0.0, s2 ** 2 - nen ** 2))
        self.assertAlmostEqual(p2 / p1, 4.0, places=5)

    def test_sigma_tang_khi_nhin_xien(self):
        self.assertGreater(tag_wls.sigma_mm(1.0, 50.0, 0.1685, 745.0, NG),
                           tag_wls.sigma_mm(1.0, 0.0, 0.1685, 745.0, NG))

    def test_sigma_khong_bao_gio_duoi_san(self):
        self.assertGreaterEqual(tag_wls.sigma_mm(0.1, 0.0, 0.1685, 745.0, NG), NG["wls_sigma_nen_mm"])

    def test_gop_nhieu_khung_cung_cho_chi_giam_phan_nhieu_pixel(self):
        nen, sau = tag_wls.sigma_phan(2.0, 0.0, 0.1685, 745.0, NG)
        mot = tag_wls.sigma_mm(2.0, 0.0, 0.1685, 745.0, NG, m=1)
        chin = tag_wls.sigma_mm(2.0, 0.0, 0.1685, 745.0, NG, m=9)
        self.assertAlmostEqual(chin, math.hypot(nen, sau / 3.0))
        self.assertLess(chin, mot)
        self.assertGreaterEqual(chin, nen)

    def test_wls_trung_binh_co_trong_so(self):
        q = [{"x_mm": 0.0, "y_mm": 0.0, "z_mm": 0.0, "yaw_rad": 0.0, "sigma_mm": 10.0},
             {"x_mm": 30.0, "y_mm": 0.0, "z_mm": 0.0, "yaw_rad": 0.0, "sigma_mm": 30.0}]
        p = tag_wls.irls_huber(q, NG)
        self.assertAlmostEqual(p["swx"] / p["sw"], 3.0, places=6)      # 1/100 vs 1/900 -> nghiêng hẳn về mẫu tốt
        self.assertAlmostEqual(1.0 / math.sqrt(p["sw"]), 9.4868, places=3)

    def test_huber_ha_trong_so_mau_lech(self):
        base = [{"x_mm": 0.0, "y_mm": 0.0, "z_mm": 0.0, "yaw_rad": 0.0, "sigma_mm": 10.0} for _ in range(5)]
        xau = dict(base[0], x_mm=500.0)
        p = tag_wls.irls_huber(base + [xau], NG)
        self.assertEqual(p["bo_bot"], 1)
        self.assertLess(abs(p["swx"] / p["sw"]), 5.0)                 # mẫu 500 mm gần như không kéo được

    def test_cong_don_va_uoc_luong(self):
        kho = tag_wls.kho_rong()
        q = [{"x_mm": 100.0, "y_mm": 0.0, "z_mm": 50.0, "yaw_rad": 0.0, "sigma_mm": 10.0} for _ in range(3)]
        for lan in ("a.csv", "b.csv"):
            tag_wls.cong(kho, 10, tag_wls.irls_huber(q, NG))
            tag_wls.ghi_lan(kho, lan, "thử", 1, 3)
        u = tag_wls.uoc_luong(kho, NG)[10]
        self.assertEqual(u["n"], 6)
        self.assertAlmostEqual(u["x_mm"], 100.0, places=6)
        self.assertAlmostEqual(u["sigma_mm"], 10.0 / math.sqrt(6), places=6)
        self.assertTrue(u["dat"])
        self.assertTrue(tag_wls.da_cong(kho, "a.csv"))
        self.assertFalse(tag_wls.da_cong(kho, "c.csv"))

    def test_cong_them_khong_lam_lai_tu_dau(self):
        """Hai lần cộng từng phần = một lần cộng cả gói."""
        q1 = [{"x_mm": 0.0, "y_mm": 0.0, "z_mm": 0.0, "yaw_rad": 0.0, "sigma_mm": 10.0}]
        q2 = [{"x_mm": 60.0, "y_mm": 0.0, "z_mm": 0.0, "yaw_rad": 0.0, "sigma_mm": 20.0}]
        a = tag_wls.kho_rong()
        tag_wls.cong(a, 1, tag_wls.irls_huber(q1, NG))
        tag_wls.cong(a, 1, tag_wls.irls_huber(q2, NG))
        b = tag_wls.kho_rong()
        w1, w2 = 1 / 100.0, 1 / 400.0
        tag_wls.cong(b, 1, {"n": 2, "sw": w1 + w2, "swx": w2 * 60.0, "swy": 0.0, "swz": 0.0,
                            "swc": w1 + w2, "sws": 0.0})
        self.assertAlmostEqual(tag_wls.uoc_luong(a, NG)[1]["x_mm"], tag_wls.uoc_luong(b, NG)[1]["x_mm"], places=9)

    def test_nguong_de_xuat(self):
        kho = tag_wls.kho_rong()
        q = [{"x_mm": 0.0, "y_mm": 0.0, "z_mm": 0.0, "yaw_rad": 0.0, "sigma_mm": 10.0} for _ in range(4)]
        tag_wls.cong(kho, 1, tag_wls.irls_huber(q, NG))
        self.assertFalse(tag_wls.uoc_luong(kho, NG)[1]["dat"])          # n = 4 < 5
        tag_wls.cong(kho, 1, tag_wls.irls_huber(q[:1], NG))
        self.assertTrue(tag_wls.uoc_luong(kho, NG)[1]["dat"])

    def test_do_tay_vao_kho_sigma_10mm(self):
        kho = tag_wls.them_do_tay(tag_wls.kho_rong(), {9: (-525.0, -1575.0, 292.0, 90.0)}, NG, "do_tay.csv")
        u = tag_wls.uoc_luong(kho, NG)[9]
        self.assertAlmostEqual(u["x_mm"], -525.0)
        self.assertAlmostEqual(u["yaw_deg"], 90.0, places=6)
        self.assertAlmostEqual(u["sigma_mm"], 10.0)
        self.assertFalse(u["dat"])                                      # một mình số đo tay: n = 1 < 5
        self.assertTrue(tag_wls.da_cong(kho, "do_tay:do_tay.csv"))

    def test_tai_luu_di_ve(self):
        kho = tag_wls.kho_rong()
        tag_wls.cong(kho, 7, tag_wls.irls_huber(
            [{"x_mm": 1.0, "y_mm": 2.0, "z_mm": 3.0, "yaw_rad": 0.5, "sigma_mm": 10.0}], NG))
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, "tag_wls.json")
            tag_wls.luu(p, kho)
            lai = tag_wls.tai(p)
            self.assertEqual(tag_wls.uoc_luong(lai, NG)[7]["x_mm"], 1.0)
            with open(p, "w", encoding="utf-8") as fh:
                fh.write("{hong")
            self.assertEqual(tag_wls.tai(p)["tag"], {})                 # kho hỏng -> rỗng, không nổ

    def test_hop_de_xuat_wls_thay_so_khi_qua_cong(self):
        room = {"x": (-1522.0, 1355.0), "y": (-1577.0, 1805.0)}
        de_xuat = [{"id": 10, "moi": True, "x_mm": 1377.0, "y_mm": 21.0, "z_mm": 175.0, "yaw_deg": 180.0,
                    "tuong": "+x", "doc_mm": 21.0, "ap_dung_duoc": False, "thieu": ["mới 2 quan sát (cần 5)"],
                    "quyet_dinh": "chưa đủ"}]
        kho = tag_wls.kho_rong()
        q = [{"x_mm": 1353.0, "y_mm": 0.0, "z_mm": 140.0, "yaw_rad": math.pi, "sigma_mm": 10.0} for _ in range(6)]
        tag_wls.cong(kho, 10, tag_wls.irls_huber(q, NG))
        ra = tag_wls.hop_de_xuat(de_xuat, tag_wls.uoc_luong(kho, NG), NG, room, tin_tag.tuong_gan_nhat, {})
        self.assertAlmostEqual(ra[0]["x_mm"], 1353.0)
        self.assertTrue(ra[0]["ap_dung_duoc"])
        self.assertEqual(ra[0]["nguon_so"], "wls")
        self.assertIn("WLS", ra[0]["quyet_dinh"])

    def test_hop_de_xuat_giu_nguyen_khi_chua_qua_cong(self):
        room = {"x": (-1522.0, 1355.0), "y": (-1577.0, 1805.0)}
        de_xuat = [{"id": 10, "moi": True, "x_mm": 1377.0, "y_mm": 21.0, "z_mm": 175.0, "yaw_deg": 180.0,
                    "tuong": "+x", "doc_mm": 21.0, "ap_dung_duoc": True, "thieu": [], "quyet_dinh": "đề xuất thêm"}]
        ra = tag_wls.hop_de_xuat(de_xuat, {}, NG, room, tin_tag.tuong_gan_nhat, {})
        self.assertAlmostEqual(ra[0]["x_mm"], 1377.0)
        self.assertEqual(ra[0]["nguon_so"], "lan_quet")
        self.assertIsNone(ra[0]["wls"])


class TestNoiVaoKhaoSat(unittest.TestCase):
    """Phần nối với CSV khảo sát thật: gom khung, một quan sát = một chỗ đứng."""

    def test_nhom_khung_cat_khi_id_lap_lai(self):
        ctx = {"gio": "21:15:56", "vong": 1, "diem": 0, "huong_deg": 0,
               "x_odo_mm": 1.0, "y_odo_mm": 2.0, "th_odo_deg": 0.5}
        rows = [dict(ctx, tag_id=5), dict(ctx, tag_id=10), dict(ctx, tag_id=5), dict(ctx, tag_id=10)]
        self.assertEqual([[int(r["tag_id"]) for r in k] for k in khao_sat.nhom_khung(rows)],
                         [[5, 10], [5, 10]])

    def test_nhom_khung_cat_khi_doi_diem(self):
        ctx = {"gio": "21:15:56", "vong": 1, "diem": 0, "huong_deg": 0,
               "x_odo_mm": 1.0, "y_odo_mm": 2.0, "th_odo_deg": 0.5}
        rows = [dict(ctx, tag_id=5), dict(ctx, tag_id=10), dict(ctx, diem=1, tag_id=5)]
        self.assertEqual(len(khao_sat.nhom_khung(rows)), 2)

    def test_mot_cho_dung_la_mot_quan_sat(self):
        g = tin_tag.GopTam(NG)
        for k in range(12):                             # 12 khung, chỉ 2 chỗ đứng
            g.nap(10, 1.353, 0.0, 0.14, math.pi, size_mm=168.5, xac_nhan=[5], d_m=1.0, view_deg=10.0,
                  o=(0 if k < 6 else 1,))
        q = g.quan_sat_wls(745.0)[10]
        self.assertEqual(len(q), 2)
        self.assertEqual([o["m"] for o in q], [6, 6])
        phan = tag_wls.irls_huber(q, NG)
        self.assertEqual((phan["n"], phan["so_khung"]), (2, 12))

    def test_csv_that_hom_nay_chua_tag_nao_dat_chuan(self):
        """Dữ liệu 20/12/2026 với BẢNG TAG SỐ THƯỚC: phép so chéo chạy được (11 / 72 khung có >= 2 tag đã
        biết), nhưng CHƯA tag nào đạt chuẩn tin cậy – các cặp tag cùng khung lệch nhau 70…160 mm với MAD lớn.
        Đây là kết quả THẬT (nghi extrinsic khung V11 chưa đo lại roll), không phải lỗi; khoá lại để sau này
        đổi là biết."""
        cfg = navconfig.load_config()
        for ten, khung_doi in (("khaosat_211548_obs.csv", 11), ("khaosat_140144_obs.csv", 72)):
            csv = os.path.join(os.path.dirname(PI_NAV), "data", "2026-12-20", ten)
            if not os.path.exists(csv):
                self.skipTest("khong co du lieu khao sat 20/12")
            tin = khao_sat.tin_cay(khao_sat.doc_csv(csv), cfg.tags, cfg.extrinsic, cfg.tin_tag,
                                   tuple(cfg.image_size), cfg.room_mm())
            self.assertEqual(tin["n_khung_doi"], khung_doi)
            self.assertFalse(any(t["loai"] == "dat" for t in tin["tom_tat"]["tag"].values()))
            self.assertEqual(tin["n_khung_moc"], 0)
            self.assertEqual(tin["de_xuat"], [])        # không mốc -> không đề xuất số nào
            self.assertTrue(any("Chưa tag nào đạt chuẩn" in c for c in tin["canh_bao"]))

    def test_csv_that_voi_neo_do_duoc_tag_cung_khung(self):
        """Khai ID5 làm NEO thì các khung thấy ID5 có mốc; ID10 (cùng tường +x) được đo và vào WLS.
        Sau khi bảng tag đã có ID8–11, không còn tag LẠ nào -> bảng đề xuất rỗng, đúng như mong đợi."""
        csv = os.path.join(os.path.dirname(PI_NAV), "data", "2026-12-20", "khaosat_140144_obs.csv")
        if not os.path.exists(csv):
            self.skipTest("khong co du lieu khao sat 20/12")
        cfg = navconfig.load_config()
        tin = khao_sat.tin_cay(khao_sat.doc_csv(csv), cfg.tags, cfg.extrinsic, cfg.tin_tag,
                               tuple(cfg.image_size), cfg.room_mm(), neo=[5], fx_px=743.7, do_het=True)
        self.assertEqual(tin["tom_tat"]["tag"][5]["nguon"], "neo")
        self.assertGreater(tin["n_khung_moc"], 0)
        self.assertEqual(tin["de_xuat"], [])            # ID8–11 đã vào bảng -> không còn tag lạ
        self.assertIn(10, tin["wls_lan"])               # vẫn nuôi WLS (do_het)
        self.assertLess(tin["wls_lan"][10]["n"], tin["wls_lan"][10]["so_khung"])
        self.assertTrue(any("NEO" in c for c in tin["canh_bao"]))


class TestPoseKhongDungOdometry(unittest.TestCase):
    def test_pose_moc_chi_tu_tag_dat(self):
        """Mốc để đo tag mới là pose do tag ĐẠT dựng nên; đổi odometry không được làm đổi kết quả."""
        cfg = navconfig.load_config()
        t5 = cfg.tags[5]
        ext = cfg.extrinsic
        pose = (0.2, 0.1, 0.0)
        t_c, n_c = geo.observe_tag(pose, ext, (t5.x, t5.y, t5.z), t5.yaw)
        x, y, th, _ = geo.robot_pose_from_tag(t_c, n_c, ext, t5.x, t5.y, t5.yaw)
        self.assertAlmostEqual(x, pose[0], places=6)
        self.assertAlmostEqual(y, pose[1], places=6)
        self.assertAlmostEqual(th, pose[2], places=6)


if __name__ == "__main__":
    unittest.main()
