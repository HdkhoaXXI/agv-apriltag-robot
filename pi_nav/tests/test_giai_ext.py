# -*- coding: utf-8 -*-
"""Lõi giải extrinsic 3 cách (`giai_ext.py`) trên góc tag GIẢ LẬP: 5 ca nghiệm thu (a)–(d), ca (e) ở test_hieu_chuan.py.

Vị trí đặt xe lấy từ chính gợi ý của trang (`ke_hoach`). Không camera, không đọc apriltag.yaml thật.
"""
import dataclasses
import math
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import geometry as geo                                          # noqa: E402
import giai_ext as g                                            # noqa: E402
from localize import predict                                    # noqa: E402
from test_hieu_chinh_ext import EXT, cfg_test                    # noqa: E402

K = np.array([[743.75, 0, 322.72], [0, 744.98, 244.17], [0, 0, 1.0]])
P0 = np.array([*EXT.t, *EXT.rpy_deg])
CFG = cfg_test()
VI_TRI = [(d.x_m, d.y_m, d.yaw_deg) for d in g.ke_hoach(CFG, K)]


def mau_gia(seed, p_that, vi_tri=None, tags_that=None, dat_mm=3.0, dat_deg=0.3, px=0.2):
    """Mẫu cách 3: thước ghi `that`, xe thật lệch đều trong ±dat_mm, ±dat_deg; góc tag nhiễu `px`."""
    rng, ra, tags = np.random.default_rng(seed), [], tags_that or CFG.tags
    for k, (x, y, d) in enumerate(vi_tri or VI_TRI[:6]):
        e = rng.uniform(-1, 1, 3) * (dat_mm / 1000, dat_mm / 1000, math.radians(dat_deg))
        xe = (x + e[0], y + e[1], math.radians(d) + e[2])
        goc = {}
        for i in predict(CFG, K, xe)[0]:
            t = tags[i]
            P = geo.tag_corners_map(t.x, t.y, t.z, t.yaw, t.size_m)
            goc[i] = geo.project_points(xe, geo.Extrinsic(*p_that), K, P)[0] + rng.normal(0, px, (4, 2))
        ra.append({"id": str(k), "that": (x, y, math.radians(d)), "goc": goc})
    return ra


def giai(mau, c1=(), c2=(), **kw):
    return g.ket_qua(P0, list(c1), list(c2), mau, CFG.tags, K, **kw)


def doi(kq):
    return [h["ten"] for h in kq["hang"] if h["de_xuat"]]


class TestNamCa(unittest.TestCase):
    def test_a_yaw_lech_nua_do_tim_lai_trong_0_2_do(self):
        that = P0 + [0, 0, 0, 0, 0, -0.5]
        sai = []
        for s in range(8):
            kq = giai(mau_gia(s, that))
            sai.append(kq["hang"][5]["moi"] + 0.5)
            self.assertEqual((doi(kq), kq["mo"]), (["yaw_deg"], True), (s, kq["ly_do"]))
            c = kq["cheo"]
            self.assertLess(c["sau"]["rms_deg"], c["truoc"]["rms_deg"] + 0.02)
        print("\n  (a) sai số yaw: lớn nhất %.3f°, RMS %.3f° (8 lần)" % (max(map(abs, sai)), np.sqrt(np.mean(np.square(sai)))))
        self.assertLessEqual(max(map(abs, sai)), 0.2)

    def test_b_camera_dung_chi_dat_xe_sai_thi_khong_de_xuat(self):
        for s in range(8):
            kq = giai(mau_gia(100 + s, P0))
            self.assertEqual((doi(kq), kq["mo"], kq["tag_nghi"]), ([], False, []), s)
            self.assertIn("không có tham số nào cần đổi", kq["ly_do"])

    def sai_tag(self, tid, truc):
        t = CFG.tags[tid]
        d = {"doc": (-math.sin(t.yaw), math.cos(t.yaw), 0), "vuong": (math.cos(t.yaw), math.sin(t.yaw), 0), "cao": (0, 0, 1)}[truc]
        return {**CFG.tags, tid: dataclasses.replace(t, x=t.x + 0.02 * d[0], y=t.y + 0.02 * d[1], z=t.z + 0.02 * d[2])}

    def test_c_mot_tag_sai_20mm_thi_bao_tag_khong_doi_camera(self):
        """9 vị trí gợi ý: báo đúng tag, đúng độ lệch. 6 vị trí: có thể chưa đủ để báo nhưng không bao giờ đổi camera."""
        sai = []
        for k, (tid, truc) in enumerate(((7, "doc"), (8, "vuong"), (2, "cao"), (11, "doc"), (11, "vuong"), (10, "cao"))):
            that = self.sai_tag(tid, truc)
            kq = giai(mau_gia(200 + k, P0, VI_TRI, that))
            self.assertEqual([q["id"] for q in kq["tag_nghi"]], [tid], (tid, truc))
            sai.append(kq["tag_nghi"][0][truc + "_mm"] - 20)
            self.assertEqual((doi(kq), kq["mo"]), ([], False), (tid, truc))
            kq = giai(mau_gia(300 + k, P0, None, that))
            self.assertLessEqual({q["id"] for q in kq["tag_nghi"]}, {tid})
            self.assertEqual((doi(kq), kq["mo"]), ([], False), (tid, truc))
        print("\n  (c) sai số độ lệch tag tìm được: lớn nhất %.1f mm" % max(map(abs, sai)))
        self.assertLess(max(map(abs, sai)), 6)

    def test_d_thieu_cap_nguoc_dau_hoac_thieu_vi_tri_thi_khoa(self):
        that = P0 + [0, 0, 0, 0, 0, -0.5]
        for vi_tri, chu in ((VI_TRI[:5], "còn thiếu 1 vị trí"), (VI_TRI[1:], "ngược đầu"),
                            ([VI_TRI[k] for k in (0, 1, 4, 6, 8)] + [VI_TRI[0]], "2/3 hướng")):
            kq = giai(mau_gia(1, that, vi_tri))
            self.assertFalse(kq["mo"], chu)
            self.assertIn(chu, " ".join(kq["ly_do"]))
            self.assertEqual(kq["hang"][5]["ghi_chu"], "chưa đủ dữ liệu")


class TestKetQua(unittest.TestCase):
    def test_cach_1_va_2_ra_dung_tham_so_nhung_van_khoa_khi_chua_kiem_cheo(self):
        kq = giai([], [(2.7, 1.5)] * 3, [0.153] * 3)
        h = {r["ten"]: r for r in kq["hang"]}
        self.assertEqual(doi(kq), ["x_m", "roll_deg", "pitch_deg"])
        self.assertEqual((h["x_m"]["nguon"], h["roll_deg"]["nguon"]), ("Cách 2", "Cách 1"))
        self.assertAlmostEqual(h["pitch_deg"]["moi"], 1.5)
        self.assertFalse(kq["mo"])
        self.assertEqual(doi(giai([], [(2.7, 1.5)] * 2, [0.153] * 2)), [])          # chưa đủ mẫu

    def test_ket_hop_ba_cach_va_chi_doi_tham_so_duoc_chon(self):
        that = P0 + [0, 0, 0, 1.5, 0, -0.8]
        m = mau_gia(3, that)
        kq = giai(m, [(that[3], 0.0)] * 3)
        self.assertEqual((doi(kq), kq["mo"]), (["roll_deg", "yaw_deg"], True), kq["ly_do"])
        self.assertEqual([h["nguon"] for h in kq["hang"] if h["de_xuat"]], ["Cách 1 + 3", "Cách 3"])
        self.assertAlmostEqual(kq["hang"][3]["moi"], that[3], delta=0.2)
        kq = giai(m, chon=["yaw_deg"])
        self.assertEqual((doi(kq), kq["hang"][3]["ghi_chu"]), (["yaw_deg"], "không chọn"))

    def test_kiem_cheo_vuot_30mm_thi_khoa(self):
        kq = giai(mau_gia(5, P0 + [0, 0, 0, 0, 0, -3.0], dat_mm=80, dat_deg=4))
        self.assertGreater(max(kq["cheo"]["sau"]["rms_mm"] / 30, kq["cheo"]["sau"]["rms_deg"] / 2), 1)
        self.assertFalse(kq["mo"])
        self.assertIn("kiểm chéo còn sai", " ".join(kq["ly_do"]))

    def test_tham_so_khong_xac_dinh_duoc_thi_giu_so_cu(self):
        """Mọi vị trí chỉ thấy một tag ở cùng cự ly: dịch ngang lẫn với yaw -> một trong hai phải giữ số cũ."""
        kq = giai(mau_gia(2, P0))
        self.assertIsNotNone(kq["cond"])
        self.assertTrue(any(h["ghi_chu"] == "chưa đủ dữ liệu" and h["moi"] == h["cu"] for h in kq["hang"]), kq["hang"])

    def test_goi_y(self):
        ds = g.ke_hoach(CFG, K)
        self.assertGreaterEqual(len(ds), 7)
        gia = [{"id": str(i), "that": d.pose, "goc": {}} for i, d in enumerate(ds)]
        self.assertEqual(g.dieu_kien(gia[:6])["thieu"], [])                    # dừng ở 6 là đủ điều kiện
        a = g.goi_y(ds, [], CFG, K)
        self.assertEqual((a["x_mm"], a["yaw_deg"]), (round(1000 * ds[0].x_m), ds[0].yaw_deg))
        b = g.goi_y(ds, gia[:1], CFG, K)
        self.assertEqual((b["x_mm"], abs(b["yaw_deg"] - a["yaw_deg"]), b["ly_do"]), (a["x_mm"], 180, "quay ngược đầu tại chỗ"))
        self.assertIsNone(g.goi_y(ds, gia, CFG, K))


if __name__ == "__main__":
    unittest.main()
