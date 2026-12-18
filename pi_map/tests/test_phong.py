# -*- coding: utf-8 -*-
"""Thiết kế phòng 2.0.0: hình học tường / diện tích chạy, hồi quy khung mặc định, khung tuỳ chỉnh chỉ mô phỏng,
mốc / chướng ngại ngoài khung."""
import json
import unittest

import test_lap_duong as ld            # đặt đường dẫn + hàng rào phần cứng
import hoi_quy_khung
import tests  # noqa: F401, E402  (cô lập trạng thái máy thật)
import app as webapp
import lap_duong as L
import mo_phong
import esp_ctl
from lap_duong import tuong_phong as T

# Từ 2026-12-04 ô XUẤT PHÁT bị chặn được đi ra, nên 72/400 tình huống đó đổi kết quả. 328 tình huống còn lại phải
# giống từng byte mã trước thay đổi (hash sinh bằng lap_duong.py ở commit a24500b).
VAN_TAY_KHONG_BI_CHAN = (328, "0ec8ad4be071f4503625354aa3262a3c818a6bf13c89c5cddb2e8a7c79bc63b7")
FW_CN = T.KHUNG_FW                                                # chữ nhật firmware, dạng dict (bản 2.0.0)
FW = T.chu_nhat(FW_CN)
HEP = T.chu_nhat(dict(FW_CN, x_max_mm=855))                       # bớt 2 cột
DOI = T.chu_nhat({"x_min_mm": -2510, "x_max_mm": 355, "y_min_mm": -2000, "y_max_mm": 200})  # ô chỉ số âm
TO = T.chu_nhat({"x_min_mm": -1510, "x_max_mm": 1605, "y_min_mm": -1000, "y_max_mm": 2200})  # to hơn firmware
# đa giác vuông: chữ L (cắt góc trên–phải) và chữ U (khuyết giữa mép trên)
CHU_L = [[-1510, -1000], [1355, -1000], [1355, 200], [105, 200], [105, 1200], [-1510, 1200]]
CHU_U = [[-1510, -1000], [1355, -1000], [1355, 1200], [240, 1200], [240, -250], [-395, -250],
         [-395, 1200], [-1510, 1200]]
SAI_DG = (
    [[-1510, -1000], [1355, -900], [1355, 1200], [-1510, 1200]],              # cạnh chéo
    [[-1510, -1000], [1300, -1000], [1300, 1200], [-1510, 1200]],             # mép lệch bước 250
    [[-1510, -1000], [1355, -1000], [1355, 1200]],                            # lẻ số đỉnh
    [[-1510, -1000], [1355, -1000], [1355, 1200], [-1510, 1200], [-1510, -1000], [1355, -1000]],  # tự chạm
    # khuyết ĐẾN SÁT mép dưới: cắt đôi diện tích, ô lập đường không còn liền khối
    [[-1510, -1000], [-395, -1000], [-395, 1200], [240, 1200], [240, -1000], [1355, -1000],
     [1355, 1200], [-1510, 1200]],
)


class TestHinhHoc(unittest.TestCase):
    def test_khung_mac_dinh_la_khung_firmware(self):
        self.assertEqual([FW_CN["x_min_mm"], FW_CN["x_max_mm"], FW_CN["y_min_mm"], FW_CN["y_max_mm"]],
                         [esp_ctl.X0_MM, 1355, esp_ctl.Y0_MM, 1200])
        i0, i1, j0, j1 = esp_ctl._o_cua_bao(esp_ctl.BAO_FW)       # danh sách trắng ô của lớp GHI
        self.assertEqual((i0, i1, j0, j1), (1, 9, 1, 6))
        self.assertEqual(T.o_lap(FW), frozenset((i, j) for i in range(i0, i1 + 1)
                                                for j in range(j0, j1 + 1)))
        self.assertEqual((L.tam((1, 1)), L.tam((0, -1))), ((-1135, -625), (-1385, -1125)))
        self.assertTrue(T.la_khung_fw(FW_CN) and T.la_khung_fw(FW))

    def test_check_khung(self):
        self.assertEqual(T.check_khung(FW_CN), FW)                 # dạng chữ nhật cũ -> 4 đỉnh
        for k in (FW, HEP, DOI, TO, CHU_L, CHU_U):
            self.assertEqual(T.check_khung(k), k, k)
        for sai in (dict(FW_CN, x_max_mm=1300), dict(FW_CN, x_max_mm=-1510 + 250 * (T.O_TOI_DA + 1)), dict(FW_CN, x_max_mm=-1010),
                    {}, None) + SAI_DG:
            self.assertIsNone(T.check_khung(sai), sai)
        self.assertIsNone(T.check_khung(TO, T.TUONG_MAC_DINH))
        self.assertEqual(T.check_khung(FW, T.TUONG_MAC_DINH), FW)
        self.assertEqual(T.check_khung(CHU_L, T.TUONG_MAC_DINH), CHU_L)

    def test_dang_chuan_khong_phu_thuoc_dinh_dau(self):
        for k in (FW, CHU_L, CHU_U):
            for n in range(len(k)):
                self.assertEqual(T.check_khung(k[n:] + k[:n]), k, (k, n))
            self.assertEqual(T.check_khung(k[::-1]), k, k)         # vẽ theo chiều kim đồng hồ

    def test_o_lap_da_giac(self):
        o_fw, o_l, o_u = (T.o_lap(k) for k in (FW, CHU_L, CHU_U))
        self.assertEqual((len(o_fw), len(o_l), len(o_u)), (54, 34, 29))
        self.assertTrue(o_l < o_fw and o_u < o_fw)                 # cắt bớt phòng thì chỉ bớt ô
        self.assertNotIn((8, 5), o_l)                              # góc trên–phải đã cắt
        self.assertIn((8, 2), o_l)
        self.assertNotIn((5, 4), o_u)                              # khuyết giữa chữ U
        self.assertIn((5, 1), o_u)                                 # đáy chữ U vẫn đi được
        self.assertTrue(T.lien_thong(o_l) and T.lien_thong(o_u))

    def test_hinh_cam_la_phan_bu_cua_khung_bao(self):
        self.assertEqual(T.hinh_cam(FW), [])
        self.assertEqual(T.hinh_cam(CHU_L), [{"x_min_mm": 105, "x_max_mm": 1355,
                                              "y_min_mm": 200, "y_max_mm": 1200}])
        self.assertEqual(T.hinh_cam(CHU_U), [{"x_min_mm": -395, "x_max_mm": 240,
                                              "y_min_mm": -250, "y_max_mm": 1200}])
        for k in (FW, HEP, DOI, TO, CHU_L, CHU_U):                 # hình cấm + đa giác = khung bao
            b = T.bao(k)
            dt = sum((r["x_max_mm"] - r["x_min_mm"]) * (r["y_max_mm"] - r["y_min_mm"]) for r in T.hinh_cam(k))
            giay = abs(sum(a[0] * q[1] - a[1] * q[0] for a, q in T.canh(k))) // 2
            self.assertEqual(dt + giay, (b["x_max_mm"] - b["x_min_mm"]) * (b["y_max_mm"] - b["y_min_mm"]), k)

    def test_rect_chia_ghep_lai_dung_dien_tich(self):
        for k in (FW, CHU_L, CHU_U):
            rr = T.rect_chia(k)
            dt = sum((r["x_max_mm"] - r["x_min_mm"]) * (r["y_max_mm"] - r["y_min_mm"]) for r in rr)
            giay = abs(sum(a[0] * b[1] - a[1] * b[0] for a, b in T.canh(k))) // 2
            self.assertEqual(dt, giay, k)

    def test_trong_khung(self):
        self.assertTrue(T.trong_khung(CHU_L, 0, 0) and T.trong_khung(CHU_L, -1510, 0))   # mép vẫn tính là trong
        self.assertFalse(T.trong_khung(CHU_L, 900, 900))           # phần đã cắt
        self.assertTrue(T.trong_khung(FW, 900, 900))

    def test_da_giac(self):
        chu_l = [[0, 0], [3000, 0], [3000, 1000], [1000, 1000], [1000, 3000], [0, 3000]]
        self.assertEqual(T.check_walls(chu_l), chu_l)
        self.assertEqual(T.check_walls(chu_l[:3]), chu_l[:3])
        for sai in ([[0, 0], [1000, 1000], [1000, 0], [0, 1000]], [[0, 0], [1, 0]], [[0, 0], [0, 0], [5, 5]],
                    [[0, 0], [10, 0], [20, 0]], [[0, 0], [10, 0], [10, True]]):
            self.assertIsNone(T.check_walls(sai), sai)
        k = {"x_min_mm": 0, "x_max_mm": 1000, "y_min_mm": 0, "y_max_mm": 3000}
        self.assertTrue(T.nam_trong(k, chu_l))
        self.assertFalse(T.nam_trong(dict(k, x_max_mm=1250), chu_l))             # lấn vào góc lõm
        self.assertEqual(T.cach_tuong(chu_l, 500, 2000), {"x": 500.0, "y": 1000.0})
        self.assertLess(T.cach_tuong(chu_l, 2000, 2000)["x"], 0)                  # ngoài tường


class TestHoiQuy(unittest.TestCase):
    def test_khung_mac_dinh_giong_het_ban_truoc(self):
        for kw in ({}, {"khung": FW}, {"khung": FW_CN}):
            self.assertEqual(hoi_quy_khung.chay(L, mo_phong, bo_xe_bi_chan=True, **kw), VAN_TAY_KHONG_BI_CHAN)


class TestKhungTuyChinh(unittest.TestCase):
    def test_lap_duong_va_mo_phong_moi_dien_tich(self):
        for k in (HEP, DOI, TO, CHU_L, CHU_U):
            o = T.o_lap(k)
            bd = L.BanDoChan([], 150, 50, khung=k)
            self.assertEqual(bd.o_lap, o, k)
            dau, cuoi = min(o), max(o)
            duong = bd.duong(dau, cuoi)
            self.assertEqual((duong[0], duong[-1]), (dau, cuoi), k)
            self.assertTrue(all(c in bd.o_lap for c in duong))
            ngoai = (max(c[0] for c in o) + 1, cuoi[1])
            self.assertIsNone(bd.duong(dau, ngoai), k)
            x, y = L.tam(dau)
            mp = mo_phong.mo_phong(bd, False, [(cuoi, 0)], x, y, 0.0)
            self.assertEqual(mp["loi"], "", k)
            self.assertEqual((mp["vong1"][-1]["x1"], mp["vong1"][-1]["y1"]), L.tam(cuoi))

    def test_duong_di_vong_qua_khuyet_cua_chu_u(self):
        bd = L.BanDoChan([], 150, 50, khung=CHU_U)
        duong = bd.duong((2, 4), (8, 4))                    # hai nhánh trên của chữ U
        self.assertIsNotNone(duong)
        self.assertTrue(all(c in bd.o_lap for c in duong))
        self.assertTrue(all(c[1] == 1 for c in duong if 3 <= c[0] <= 7))   # qua đáy mới sang được

    def test_vat_can_chan_o_ngoai_khung_firmware(self):
        x, y = L.tam((0, -3))
        bd = L.BanDoChan([ld.net(x - 20, y, x + 20, y)], 150, 50, khung=DOI)
        self.assertIn((0, -3), bd.o)
        self.assertEqual(L.hinh_ngoai([ld.net(x - 20, y, x + 20, y)], DOI), 0)
        self.assertEqual(L.hinh_ngoai([ld.net(x - 20, y, x + 20, y)], FW), 1)


class TestChayThat(ld.NeBase):
    HINH = []

    def khung(self, k):
        self.route.attach_area(lambda: k)

    def test_khung_tuy_chinh_khong_gui_gi(self):
        self.khung(HEP)
        for r in (self.di([(6, 3)]), self.route.di_ngay("w1", 6, 3)):
            self.assertEqual((r["ok"], r["ma_loi"]), (False, "CHAN"))
            self.assertIn("chỉ mô phỏng", r["info"])
        self.assertEqual(self.link.names(), [])

    def test_khung_tuy_chinh_van_mo_phong(self):
        self.khung(DOI)
        self.xe((-2, -3))
        self.assertTrue(self.route.add_point(0, -3)["ok"])
        d = self.route.xem_truoc("default")
        self.assertEqual(d["loi"], "")
        self.assertTrue(d["mp"]["vong1"])

    def test_moc_trong_khuyet_chu_u_bi_tu_choi(self):
        self.khung(CHU_U)
        self.assertEqual(self.route.add_point(5, 4)["ma_loi"], "RANGE")      # ô nằm trong phần khuyết
        self.assertTrue(self.route.add_point(2, 4)["ok"])

    def test_moc_ngoai_khung_giu_nguyen_va_khong_chay(self):
        self.assertTrue(self.route.add_point(9, 3)["ok"])
        self.khung(HEP)
        self.assertEqual(self.route.points()["diem"], [{"i": 9, "j": 3}])            # không tự xoá
        self.assertIn("ngoài diện tích chạy", self.route.xem_truoc("default")["loi"])
        self.assertEqual(self.route.add_point(8, 3)["ma_loi"], "RANGE")
        self.khung(list(FW))
        self.assertTrue(self.route.add_point(3, 3)["ok"])
        r = self.di([(0, 3)])                                                       # ngoài khung firmware
        self.assertFalse(r["ok"])
        self.assertEqual(self.link.names(), [])

    def test_chuong_ngai_ngoai_khung_khong_cho_chay(self):
        self.hinh = [ld.net(2000, 0, 2100, 0)]
        for r in (self.di([(6, 3)]), self.route.di_ngay("w1", 6, 3)):
            self.assertFalse(r["ok"])
            self.assertIn("ngoài diện tích chạy", r["info"])
        self.assertEqual(self.link.names(), [])

    def test_khung_doc_luc_bat_dau_khong_doi_giua_chung(self):
        k = [list(p) for p in FW]
        self.route.attach_area(lambda: k)
        self.hinh = [ld.O1_HO]
        self.assertTrue(self.di([(6, 3)])["ok"])
        k[:] = [list(p) for p in HEP]                            # đổi bản đồ đang dùng giữa chừng
        while self.snap()["chay"]:
            self.toi_goto()
        self.assertEqual(self.o_goto()[-1], (6, 3))


class TestApp(ld.TestApp):
    def _dung(self, khung):
        import map_store
        f = map_store.new_empty_map("Phong", {"x_min_mm": -1000, "x_max_mm": 1000, "y_min_mm": -1000,
                                              "y_max_mm": 1000}).rsplit("/", 1)[-1]
        self.assertEqual(map_store.save_room(f, T.TUONG_MAC_DINH, khung), "")
        map_store.dat_dang_dung(f)

    def test_ctl_info_theo_ban_do_dang_dung(self):
        self.assertEqual(webapp.ctl_info(True)["o"]["chay_that"], True)
        self._dung(HEP)
        o = webapp.ctl_info(True)["o"]
        self.assertEqual((o["i"], o["j"], o["chay_that"]), ([1, 7], [1, 6], False))


if __name__ == "__main__":
    unittest.main()
