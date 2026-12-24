# -*- coding: utf-8 -*-
"""Kịch bản video (2026-12-20): mốc / chặng lấy TỪ BẢN ĐỒ ĐANG DÙNG, không viết cứng toạ độ.

Không socket, không ghi file: chỉ kiểm phần chọn ô. (Hàng rào phần cứng: gói `tests`.)
"""
import unittest

import tests  # noqa: F401  (đặt đường dẫn + hàng rào phần cứng + thư mục tạm)
import kich_ban_video as K
import lap_duong as L
import map_store
import xuat_phong
from lap_duong import tuong_phong as T

FW = T.chu_nhat(T.KHUNG_FW)
HEP = T.chu_nhat(dict(T.KHUNG_FW, x_max_mm=-510))          # chỉ còn 4 cột
TI_HON = T.chu_nhat({"x_min_mm": -1510, "x_max_mm": -760, "y_min_mm": -1000, "y_max_mm": -250})


def bd(khung=FW, hinh=()):
    return K.BanDo("thu", khung, hinh, xuat_phong.ma_khung(khung))


class TestChonMoc(unittest.TestCase):
    def test_du_4_moc_trong_khung_va_cach_nhau(self):
        b = bd()
        moc, loi = K.chon_moc(b)
        self.assertEqual(loi, "")
        self.assertEqual(len(moc), K.N_MOC)
        self.assertEqual(len(set(moc)), K.N_MOC)
        o_lap = T.o_lap(FW)
        for m in moc:
            self.assertIn(m, o_lap)                        # đúng tập ô `gridPlanOk` của firmware

    def test_moi_chang_ke_ca_chang_khep_deu_co_duong(self):
        b = bd()
        moc, _ = K.chon_moc(b)
        _, loi = L.kiem_tuyen(b.bd, moc, khep=True)
        self.assertEqual(loi, "")

    def test_tranh_o_bi_hinh_chan(self):
        net = {"type": "line", "points": [[-172, 545], [-161, -408]], "width_mm": 50}
        b = bd(hinh=[net])
        self.assertTrue(b.bd.o)                            # hình này có chặn ô
        moc, loi = K.chon_moc(b)
        self.assertEqual(loi, "")
        for m in moc:
            self.assertNotIn(m, b.bd.o)

    def test_khung_qua_nho_thi_bao_loi_khong_doan(self):
        moc, loi = K.chon_moc(bd(TI_HON))
        self.assertEqual(moc, [])
        self.assertNotEqual(loi, "")

    def test_lap_lai_y_het(self):
        self.assertEqual(K.chon_moc(bd())[0], K.chon_moc(bd())[0])


class TestChangThang(unittest.TestCase):
    def test_cung_hang_hoac_cung_cot_va_du_dai(self):
        ct, loi = K.chang_thang(bd())
        self.assertEqual(loi, "")
        a, b = ct
        self.assertTrue(a[0] == b[0] or a[1] == b[1], ct)
        self.assertGreaterEqual(abs(a[0] - b[0]) + abs(a[1] - b[1]) + 1, K.DAI_CHANG_MIN)

    def test_khung_hep_van_tim_duoc_hoac_bao_loi(self):
        ct, loi = K.chang_thang(bd(HEP))
        self.assertTrue(ct is not None or loi)

    def test_khung_ti_hon_thi_bao_loi(self):
        ct, loi = K.chang_thang(bd(TI_HON))
        self.assertIsNone(ct)
        self.assertIn("chang thang", loi)


class TestKeHoach(unittest.TestCase):
    def setUp(self):
        self.kh = K.ke_hoach(bd())

    def test_du_moc_chang_va_ma_khung(self):
        self.assertEqual(self.kh["loi"], "")
        self.assertEqual([m["ten"] for m in self.kh["moc"]], ["a", "b", "c", "d"])
        self.assertEqual(self.kh["ma"], xuat_phong.ma_khung(FW))
        self.assertEqual([(c["tu"], c["den"]) for c in self.kh["chang"]],
                         [("a", "b"), ("b", "c"), ("c", "d"), ("d", "a")])

    def test_moi_diem_co_tam_o_dung_va_nam_trong_khung(self):
        diem = [d for c in self.kh["chang"] for d in c["diem"]] + list(self.kh["moc"]) + \
               [self.kh["chang_thang"]["tu"], self.kh["chang_thang"]["den"]]
        for d in diem:
            self.assertEqual(d["mm"], tuple(int(round(v)) for v in L.tam(d["o"])))
            self.assertTrue(T.trong_khung(FW, *d["mm"]), d)

    def test_diem_chang_lien_nhau_cung_hang_hoac_cot(self):
        for c in self.kh["chang"]:
            truoc = c["o_tu"]
            for d in c["diem"]:
                self.assertTrue(truoc[0] == d["o"][0] or truoc[1] == d["o"][1], (c, d))
                truoc = d["o"]
            self.assertEqual(truoc, c["o_den"])

    def test_ban_do_hong_thi_bao_loi_chu_khong_no(self):
        b = K.BanDo()
        self.assertNotEqual(b.loi, "")
        kh = K.ke_hoach(b)
        self.assertNotEqual(kh["loi"], "")
        self.assertEqual(kh["moc"], [])

    def test_doc_ban_do_dang_dung_cua_may_chu(self):
        """Thư mục bản đồ của test rỗng -> bản đang dùng = khung firmware; đọc được, không lỗi."""
        b = K.doc_ban_do()
        self.assertEqual(b.loi, "")
        self.assertEqual(T.chuan(T._dg(b.khung)), T.chu_nhat(T.KHUNG_FW))
        self.assertEqual(b.ma, xuat_phong.ma_khung(T.chu_nhat(T.KHUNG_FW)))
        self.assertEqual(b.ten, map_store.dang_dung()["name"])


if __name__ == "__main__":
    unittest.main()
