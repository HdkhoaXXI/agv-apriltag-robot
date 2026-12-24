# -*- coding: utf-8 -*-
"""Khảo sát tag (pi_nav/khao_sat.py, lo_trinh_quet.py, phu_tuong.py): hình học, ghi theo SCAN_DUNG/SCAN_DI, CSV, phân tích,
độ phủ tường của lộ trình dò (2.4.0).
Chạy: cd pi_nav && python3 -m unittest tests.test_khao_sat"""
import math
import os
import sys
import tempfile
import unittest
from types import SimpleNamespace

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import geometry as geo                           # noqa: E402
import khao_sat as ks                            # noqa: E402
import lo_trinh_quet as lq                       # noqa: E402
import phu_tuong as pt                           # noqa: E402
import tuong_phong                               # noqa: E402

EXT = geo.Extrinsic(0.15, 0.0, 0.25, 0.0, 0.0, 0.0)          # camera NGANG (pitch 0)
K = np.array([[500.0, 0, 320.0], [0, 500.0, 240.0], [0, 0, 1.0]])
SIZE = 0.1685


def tag(i, x, y, z, yaw_deg):
    return SimpleNamespace(id=i, x=x, y=y, z=z, yaw=math.radians(yaw_deg), size_m=SIZE)


def quan_sat_gia(robot, t, ext=EXT):
    """Mô hình thuận: xe ở `robot`, tag `t` -> quan sát như BoDoTag trả (qua chiếu 4 góc + PnP thật)."""
    P = geo.tag_corners_map(t.x, t.y, t.z, t.yaw, t.size_m)
    uv, _ = geo.project_points(robot, ext, K, P)
    o = ks.quan_sat(uv[[3, 2, 1, 0]], t.id, 60.0, 0, K, t.size_m, ext)      # thứ tự góc của pupil_apriltags
    o["tag_id"], o["known"] = t.id, 1
    return o


class TestHinhHoc(unittest.TestCase):
    def test_tam_tag_ngich_robot_pose(self):
        t = tag(5, 1.355, 0.537, 0.481, 180)
        robot = (0.2, 0.4, 0.1)
        t_c, n_c = geo.observe_tag(robot, EXT, (t.x, t.y, t.z), t.yaw)
        x, y, z, yaw, _ = geo.tam_tag_ban_do(robot, EXT, t_c, n_c)
        self.assertLess(math.hypot(x - t.x, y - t.y) * 1000, 1.0)
        self.assertLess(abs(z - t.z) * 1000, 1.0)
        self.assertLess(abs(math.degrees(geo.wrap_pi(yaw - t.yaw))), 0.2)

    def test_qua_pnp_that_pitch_0(self):
        """Tag giả, camera ngang (pitch 0): sau chiếu góc + PnP, tâm ≤ 1 mm, yaw ≤ 0,2° (với lề 0,25 px)."""
        for robot, t in (((0.2, 0.4, 0.1), tag(5, 1.355, 0.537, 0.481, 180)),
                         ((-0.3, -0.2, math.radians(-85)), tag(3, -0.110, -1.577, 0.464, 90)),
                         ((0.0, 0.0, math.radians(95)), tag(7, -0.210, 1.805, 0.760, -90))):
            o = quan_sat_gia(robot, t)
            self.assertIsNotNone(o)
            x, y, z, yaw, _ = geo.tam_tag_ban_do(robot, EXT, (o["tc_x"], o["tc_y"], o["tc_z"]),
                                                 (o["nc_x"], o["nc_y"], o["nc_z"]))
            self.assertLess(math.hypot(x - t.x, y - t.y) * 1000, 1.0, t.id)
            self.assertLess(abs(z - t.z) * 1000, 1.0, t.id)
            self.assertLess(abs(math.degrees(geo.wrap_pi(yaw - t.yaw))), 0.2, t.id)

    def test_goc_xep_tl_tr_br_bl(self):
        o = quan_sat_gia((0.2, 0.4, 0.1), tag(5, 1.355, 0.537, 0.481, 180))
        self.assertLess(o["tl_u"], o["tr_u"])
        self.assertLess(o["tl_v"], o["bl_v"])

    def test_cot_goc_dung_chung_voi_check_pose(self):
        import check_pose
        self.assertEqual(ks.COT_GOC, check_pose.OBS_FIELDS[-8:])
        self.assertEqual(ks.COT_GOC[:2], ["tl_u", "tl_v"])


class DongHo:
    def __init__(self):
        self.t = 100.0

    def __call__(self):
        return self.t


class TestGhi(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.csv = os.path.join(self.tmp.name, "ngay", "khaosat_101500_obs.csv")
        self.dh = DongHo()
        self.g = ks.GhiKhaoSat(self.csv, clock=self.dh, dong_ho=lambda: 0)
        self.o = quan_sat_gia((0.2, 0.4, 0.1), tag(5, 1.355, 0.537, 0.481, 180))
        self.o2 = dict(quan_sat_gia((0.2, 0.4, 0.1), tag(9, 1.355, -0.2, 0.5, 180)), known=0, tag_id=9)

    def tearDown(self):
        self.g.dong()
        self.tmp.cleanup()

    def dung(self, vong=1, diem=2, huong=90, odo=(200.0, 400.0, 100.0, 0.0, 0.0)):
        self.g.on_odo(*odo)
        self.g.on_evt("SCAN_DUNG", vong, diem, huong)
        self.dh.t += 1.0                       # đã đứng yên > 0,5 s
        self.g.on_odo(*odo)

    def test_ghi_trong_dung_va_dung_sau_di(self):
        self.assertEqual(self.g.ghi_khung([self.o]), 0)                  # chưa SCAN_DUNG
        self.assertEqual(self.g.bo["chua_dung"], 1)
        self.dung()
        self.assertEqual(self.g.ghi_khung([self.o, self.o2]), 2)         # có cả tag LẠ
        self.g.on_evt("SCAN_DI")
        self.assertEqual(self.g.ghi_khung([self.o]), 0)
        self.assertEqual(self.g.n_dong, 2)
        self.assertEqual(self.g.theo_tag, {5: 1, 9: 1})

    def test_bo_odo_cu_va_xe_chay(self):
        self.dung()
        self.dh.t += 0.6                                                # $ODO > 0,5 s trước
        self.assertEqual(self.g.ghi_khung([self.o]), 0)
        self.assertEqual(self.g.bo["odo_cu"], 1)
        self.g.on_odo(200.0, 400.0, 100.0, 25.0, 0.0)                    # v > ngưỡng
        self.assertEqual(self.g.ghi_khung([self.o]), 0)
        self.assertEqual(self.g.bo["xe_chay"], 1)
        self.g.on_odo(200.0, 400.0, 100.0, 0.0, 80.0)                    # w > ngưỡng
        self.assertEqual(self.g.ghi_khung([self.o]), 0)
        self.assertEqual(self.g.n_dong, 0)

    def test_chua_on_dinh_sau_dung(self):
        self.g.on_odo(0, 0, 0, 0, 0)
        self.g.on_evt("SCAN_DUNG", 1, 0, 0)
        self.assertEqual(self.g.ghi_khung([self.o]), 0)                  # chưa đủ on_dinh_s
        self.assertEqual(self.g.bo["xe_chay"], 1)

    def test_csv_doc_lai_va_phan_tich(self):
        self.dung(1, 1, 90)
        for _ in range(6):
            self.g.ghi_khung([self.o])
        self.g.dong()
        rows = ks.doc_csv(self.csv)
        self.assertEqual(len(rows), 6)
        self.assertEqual(list(rows[0].keys())[:8], ks.KS_FIELDS[:8])
        r = rows[0]
        self.assertEqual((r["vong"], r["diem"], r["huong_deg"], r["tag_id"]), (1, 1, 90, 5))
        self.assertAlmostEqual(r["th_odo_deg"], math.degrees(0.1), places=2)
        tags = {5: tag(5, 1.355, 0.537, 0.481, 180)}
        kq = ks.phan_tich(rows, tags, EXT)
        t = kq["theo_tag"][5]
        self.assertEqual(t["n"], 6)
        self.assertLess(t["d_mm"], 1.0)
        self.assertLess(abs(t["dz_mm"]), 1.0)
        self.assertLess(abs(t["dyaw_deg"]), 0.2)
        self.assertEqual(kq["nghi"], [])


class TestPhanTich(unittest.TestCase):
    def rows(self, robot_tag, n=6, lech_odo=(0.0, 0.0), vong=1, diem=0):
        """n dòng cho mỗi (robot, tag) trong robot_tag; odo = robot thật + lech_odo (m)."""
        ra = []
        for robot, t in robot_tag:
            o = quan_sat_gia(robot, t)
            for _ in range(n):
                ra.append(dict(o, gio="0", vong=vong, diem=diem, huong_deg=0,
                               x_odo_mm=(robot[0] + lech_odo[0]) * 1000, y_odo_mm=(robot[1] + lech_odo[1]) * 1000,
                               th_odo_deg=math.degrees(robot[2])))
        return ra

    def test_tag_da_doi_duoc_de_xuat_va_yaml(self):
        that = tag(3, -0.110, -1.600, 0.40, 90)               # tag thật đã HẠ: z 0,40, lệch 23 mm
        cfg = {3: tag(3, -0.110, -1.577, 0.464, 90), 4: tag(4, 1.355, -0.550, 0.465, 180)}
        rows = self.rows([((0.0, -0.3, math.radians(-85)), that), ((0.5, -0.5, 0.0), cfg[4])])
        kq = ks.phan_tich(rows, cfg, EXT, da_doi=[3])
        self.assertEqual(kq["nghi"], [])
        self.assertEqual([t["id"] for t in kq["de_xuat"]], [3])
        t = kq["de_xuat"][0]
        self.assertAlmostEqual(t["z_mm"], 400.0, delta=1.0)
        self.assertAlmostEqual(t["y_mm"], -1600.0, delta=1.0)
        self.assertAlmostEqual(t["d_vuong_goc_mm"], -23.0, delta=1.0)      # tag 3: pháp tuyến +y -> lệch -y = −23
        txt = "\n".join(ks.bao_cao(kq))
        self.assertIn("id: 3", txt)
        self.assertIn("yaw_deg: 90", txt)

    def test_tag_khong_doi_lech_thi_khong_de_xuat(self):
        cfg = {3: tag(3, -0.110, -1.577, 0.464, 90), 4: tag(4, 1.355, -0.550, 0.465, 180)}
        that4 = tag(4, 1.355 + 0.0, -0.550 + 0.060, 0.465, 180)             # "không dời" nhưng đo lệch 60 mm
        rows = self.rows([((0.0, -0.3, math.radians(-85)), tag(3, -0.110, -1.600, 0.40, 90)),
                          ((0.5, -0.5, 0.0), that4)])
        kq = ks.phan_tich(rows, cfg, EXT, da_doi=[3])
        self.assertEqual(kq["nghi"], [4])
        self.assertEqual(kq["de_xuat"], [])
        self.assertTrue(any("nghi extrinsic" in c for c in kq["canh_bao"]))
        self.assertNotIn("id: 3", "\n".join(ks.bao_cao(kq)).split("ĐỀ XUẤT")[-1])

    def test_loc_hang(self):
        cfg = {4: tag(4, 1.355, -0.550, 0.465, 180)}
        rows = self.rows([((0.5, -0.5, 0.0), cfg[4])], n=1)
        r = dict(rows[0])
        self.assertIsNone(ks.loc_hang(r))
        self.assertEqual(ks.loc_hang(dict(r, hamming=1)), "hamming")
        self.assertEqual(ks.loc_hang(dict(r, view_deg=50.0)), "nghieng")
        self.assertEqual(ks.loc_hang(dict(r, dist_m=3.0)), "khoang_cach")
        self.assertEqual(ks.loc_hang(dict(r, dist_m=0.3)), "khoang_cach")
        self.assertEqual(ks.loc_hang(dict(r, tl_u=3.0)), "sat_mep")

    def test_it_mau_khong_de_xuat(self):
        rows = self.rows([((0.5, -0.5, 0.0), tag(12, 1.355, -0.55, 0.4, 180))], n=2)
        kq = ks.phan_tich(rows, {}, EXT)
        self.assertEqual(kq["de_xuat"], [])
        self.assertTrue(any("chỉ 2 mẫu" in c for c in kq["canh_bao"]))

    def test_troi_odo_vong_dau_vs_cuoi(self):
        cfg = {4: tag(4, 1.355, -0.550, 0.465, 180)}
        a = self.rows([((0.5, -0.5, 0.0), cfg[4])], vong=1)
        b = self.rows([((0.5, -0.5, 0.0), cfg[4])], vong=2, lech_odo=(0.05, 0.0))
        kq = ks.phan_tich(a + b, cfg, EXT)
        self.assertAlmostEqual(kq["troi_odo"]["tong_mm"], 50.0, delta=1.0)
        self.assertTrue(any("Odo trôi" in c for c in kq["canh_bao"]))


class TestLoTrinh(unittest.TestCase):
    """Lộ trình DÒ tag (2.4.1): mẫu 4 GÓC HÌNH VUÔNG quanh ô gốc, mỗi góc một cung 90° ra ngoài, tổng 360°.
    Không dùng bảng tag; độ phủ tường vẫn được tính để chấm."""

    def setUp(self):
        self.khung = dict(tuong_phong.KHUNG_FW)
        self.tuong = tuong_phong.TUONG_MAC_DINH
        self.cam = {"x_mm": 126.0, "y_mm": 0.0, "yaw_deg": 0.0, "fov_x_deg": 46.6,
                    "d_min_mm": 500.0, "d_max_mm": 2500.0}

    def sinh(self, **kw):
        return lq.sinh(self.khung, self.tuong, self.cam, **kw)

    def test_sinh_dung_luat(self):
        kh = self.sinh()
        self.assertEqual(lq.kiem(kh, self.khung), [])
        ds = kh["diem"]
        self.assertTrue(lq.DIEM_TOI_THIEU <= len(ds) - 1 <= lq.DIEM_TOI_DA)
        self.assertEqual((ds[0]["i"], ds[0]["j"]), (ds[-1]["i"], ds[-1]["j"]))
        self.assertTrue(all(len(p["huong"]) <= lq.HUONG_TOI_DA for p in ds))
        o = tuong_phong.o_lap(self.khung)
        self.assertTrue(all((p["i"], p["j"]) in o for p in ds))

    def test_mau_bon_goc_quanh_o_goc(self):
        kh = self.sinh()
        ds = kh["diem"]
        self.assertEqual(len(ds), 6)                                     # gốc + 4 góc + về gốc
        g = (ds[0]["i"], ds[0]["j"])
        self.assertEqual(g, lq.o_tu_mm(0, 0))                            # chưa có pose xe -> ô chứa gốc bản đồ
        self.assertEqual(ds[0]["huong"], [])
        self.assertEqual(ds[-1]["huong"], [])
        self.assertEqual([(p["i"] - g[0], p["j"] - g[1]) for p in ds[1:-1]], list(lq.GOC_LECH))
        self.assertEqual(kh["o_canh"], 1)

    def test_moi_goc_mot_cung_90_do_ra_ngoai(self):
        ds = self.sinh()["diem"]
        self.assertEqual([p["huong"] for p in ds[1:-1]],
                         [[0, 45, 90], [90, 135, 180], [180, -135, -90], [-90, -45, 0]])

    def test_tong_goc_quet_360(self):
        g = lq.goc_quet(self.sinh()["diem"], self.cam["fov_x_deg"])
        self.assertEqual(g["tong_deg"], 360.0)
        self.assertEqual(g["ho"], [])

    def test_bo_mot_goc_thi_bao_cung_thieu(self):
        ds = [p for p in self.sinh()["diem"]]
        ds[3] = dict(ds[3], huong=[])                                    # bỏ cung 180…270
        g = lq.goc_quet(ds, self.cam["fov_x_deg"])
        self.assertLess(g["tong_deg"], 360.0)
        self.assertEqual(len(g["ho"]), 1)
        a, b = g["ho"][0]
        self.assertTrue(-180 < a <= 180 and -180 < b <= 180, g)
        self.assertTrue(-160 <= a <= -150 and -120 <= b <= -110, g)      # cung thiếu nằm trong 180…270

    def test_canh_nua_vuong_doi_duoc(self):
        kh = self.sinh(o_canh=2)
        ds = kh["diem"]
        g = (ds[0]["i"], ds[0]["j"])
        self.assertEqual(kh["o_canh"], 2)
        self.assertEqual([(p["i"] - g[0], p["j"] - g[1]) for p in ds[1:-1]],
                         [(2, 2), (-2, 2), (-2, -2), (2, -2)])
        self.assertEqual([p["huong"] for p in ds[1:-1]], [p["huong"] for p in self.sinh()["diem"][1:-1]])
        self.assertEqual(lq.sinh(self.khung, self.tuong, self.cam, o_canh=99)["o_canh"], lq.O_CANH_MAX)
        self.assertEqual(lq.sinh(self.khung, self.tuong, self.cam, o_canh=0)["o_canh"], lq.O_CANH_MIN)

    def test_goc_pham_luat_thi_bao_khong_tu_doi(self):
        kh = self.sinh(o_canh=3)
        self.assertTrue(any("phạm luật firmware" in c for c in kh["canh_bao"]), kh["canh_bao"])
        g = (kh["diem"][0]["i"], kh["diem"][0]["j"])
        self.assertEqual([(p["i"] - g[0], p["j"] - g[1]) for p in kh["diem"][1:-1]],
                         [(3, 3), (-3, 3), (-3, -3), (3, -3)])           # KHÔNG tự dời
        self.assertTrue(any("không lập đường" in e for e in lq.kiem(kh, self.khung)))

    def test_o_goc_theo_vi_tri_xe(self):
        kh = lq.sinh(self.khung, self.tuong, self.cam, xe=(600.0, 300.0))
        self.assertEqual((kh["diem"][0]["i"], kh["diem"][0]["j"]), lq.o_tu_mm(600.0, 300.0))
        kh = lq.sinh(self.khung, self.tuong, self.cam, goc=(5, 3), xe=(600.0, 300.0))
        self.assertEqual((kh["diem"][0]["i"], kh["diem"][0]["j"]), (5, 3))

    def test_so_huong_theo_fov(self):
        self.assertEqual(lq.so_huong_cung({"fov_x_deg": 46.6}), 3)
        self.assertEqual(lq.so_huong_cung({"fov_x_deg": 95.0}), 2)       # một cung 2 hướng là đủ
        self.assertEqual(lq.so_huong_cung({"fov_x_deg": 20.0}), lq.HUONG_TOI_DA)
        self.assertEqual(lq.huong_cung(270, 360, 3), [-90, -45, 0])

    def test_van_tinh_do_phu_tuong(self):
        kh = self.sinh()
        doans = pt.doan_tuong(self.tuong)
        dem = pt.dem_phu(self.cam, kh["diem"], doans, self.tuong, tuong_phong.hinh_cam(self.khung))
        tt = pt.tom_tat(doans, dem)
        self.assertGreater(tt["phan_tram_1"], 50.0, tt)                  # mẫu 4 góc quét gần hết chu vi 1 lượt
        self.assertTrue(any("Phủ tường" in c for c in kh["canh_bao"]), kh["canh_bao"])

    def test_kiem_bat_loi(self):
        kh = self.sinh()
        xau = {**kh, "diem": [dict(p) for p in kh["diem"]]}
        xau["diem"][1] = dict(xau["diem"][1], i=0, j=0, x_mm=-1385, y_mm=-875)       # ô ngoài ô lập đường
        self.assertTrue(any("không lập đường" in e for e in lq.kiem(xau, self.khung)))
        xau = {**kh, "diem": kh["diem"][:-1]}
        self.assertTrue(any("trùng điểm đầu" in e for e in lq.kiem(xau, self.khung)))
        self.assertTrue(any("số vòng" in e for e in lq.kiem({**kh, "so_vong": 0}, self.khung)))

    def test_on_dinh(self):
        a, b = self.sinh(), self.sinh()
        self.assertEqual(a["diem"], b["diem"])
        self.assertGreater(lq.uoc_luong_s(a), 0)


class TestPhuTuong(unittest.TestCase):
    """Hình học độ phủ tường (pi_nav/phu_tuong.py) – thuần hình học, không tag, không phần cứng."""

    VUONG = [[-1000, -1000], [1000, -1000], [1000, 1000], [-1000, 1000]]

    def cam(self, **kw):
        d = {"x_mm": 0.0, "y_mm": 0.0, "yaw_deg": 0.0, "fov_x_deg": 90.0, "d_min_mm": 500.0, "d_max_mm": 2500.0}
        d.update(kw)
        return d

    def test_chia_doan_du_chu_vi_va_phap_tuyen_vao_phong(self):
        d = pt.doan_tuong(self.VUONG, 250)
        self.assertEqual(len(d), 32)                                  # 4 cạnh 2000 mm / 250
        self.assertAlmostEqual(sum(s["dai_mm"] for s in d), 8000.0)
        for s in d:                                                   # pháp tuyến trỏ vào trong (về tâm)
            self.assertGreater(-s["xm"] * s["nx"] - s["ym"] * s["ny"], 0)
        # xếp theo chiều kim đồng hồ cũng phải ra pháp tuyến vào trong
        for s in pt.doan_tuong(list(reversed(self.VUONG)), 250):
            self.assertGreater(-s["xm"] * s["nx"] - s["ym"] * s["ny"], 0)

    def test_quat_chi_thay_tuong_truoc_mat(self):
        d = pt.doan_tuong(self.VUONG, 250)
        thay = pt.doan_thay(self.cam(), 0, 0, 0, d, self.VUONG)
        self.assertTrue(thay)
        self.assertTrue(all(d[k]["xm"] > 0 for k in thay))             # chỉ tường +x
        self.assertFalse(pt.doan_thay(self.cam(fov_x_deg=2.0, d_max_mm=600.0), 0, 0, 0, d, self.VUONG))

    def test_qua_xa_va_qua_gan_bi_loai(self):
        d = pt.doan_tuong(self.VUONG, 250)
        self.assertFalse(pt.doan_thay(self.cam(d_max_mm=500.0), 0, 0, 0, d, self.VUONG))
        self.assertFalse(pt.doan_thay(self.cam(d_min_mm=2000.0), 0, 0, 0, d, self.VUONG))

    def test_hinh_cam_che_tia_nhin(self):
        d = pt.doan_tuong(self.VUONG, 250)
        tron = pt.doan_thay(self.cam(), 0, 0, 0, d, self.VUONG)
        hc = [{"x_min_mm": 400, "x_max_mm": 600, "y_min_mm": -1000, "y_max_mm": 1000}]
        self.assertFalse(pt.doan_thay(self.cam(), 0, 0, 0, d, self.VUONG, hc))
        self.assertTrue(tron)

    def test_dem_phu_va_tom_tat(self):
        d = pt.doan_tuong(self.VUONG, 250)
        diem = [{"x_mm": 0, "y_mm": 0, "huong": [0]}, {"x_mm": 0, "y_mm": -200, "huong": [0]},
                {"x_mm": 0, "y_mm": 0, "huong": []}]
        dem = pt.dem_phu(self.cam(), diem, d, self.VUONG)
        self.assertEqual(max(dem), 2)
        tt = pt.tom_tat(d, dem)
        self.assertEqual(tt["n_xanh"] + tt["n_vang"] + tt["n_do"], len(d))
        self.assertGreater(tt["n_do"], 0)                              # ba tường kia chưa ai quét
        self.assertAlmostEqual(tt["dai_mm"], 8000.0)
        self.assertEqual(pt.mau(0), "do")
        self.assertEqual((pt.mau(1), pt.mau(2)), ("vang", "xanh"))

    def test_goi_y_chi_tra_o_chua_dung_va_chua_duoc_doan_thieu(self):
        khung = dict(tuong_phong.KHUNG_FW)
        tuong = tuong_phong.TUONG_MAC_DINH
        cam = self.cam(x_mm=126.0, fov_x_deg=46.6)
        d = pt.doan_tuong(tuong)
        uv = pt.ung_vien(khung, tuong, cam, d)
        diem = [{"i": 5, "j": 2, "x_mm": tuong_phong.tam_o(5, 2)[0], "y_mm": tuong_phong.tam_o(5, 2)[1], "huong": [0]}]
        dem = pt.dem_phu(cam, diem, d, tuong, tuong_phong.hinh_cam(khung))
        g = pt.goi_y(uv, dem, {(5, 2)})
        self.assertTrue(g)
        self.assertTrue(all((x["i"], x["j"]) != (5, 2) for x in g))
        self.assertTrue(all(x["n_moi"] > 0 for x in g))
        self.assertEqual(g, sorted(g, key=lambda x: (-x["n_moi"], x["i"], x["j"], x["huong"])))
        self.assertEqual(pt.goi_y(uv, [pt.PHU_MOI_DOAN] * len(d), set()), [])


if __name__ == "__main__":
    unittest.main()
