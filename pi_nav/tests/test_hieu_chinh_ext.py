# -*- coding: utf-8 -*-
"""Hiệu chỉnh extrinsic có hướng dẫn (`hieu_chinh_ext.py`): chọn điểm, gom quan sát, giải.

Không camera, không socket: quan sát được DỰNG bằng mô hình thuận `geometry.observe_tag` với một
extrinsic "thật" rồi kiểm xem bộ giải có tìm lại được không.
Chạy: cd pi_nav && python3 -m unittest discover -s tests
"""
import math
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import geometry as geo                                  # noqa: E402
import hieu_chinh_ext as H                              # noqa: E402
from cauhinh import CO_DINH                             # noqa: E402
from navconfig import load_config                       # noqa: E402

import navconfig                                        # noqa: E402

K = np.array([[745.0, 0, 320.0], [0, 745.0, 244.0], [0, 0, 1.0]])

# Bảng tag CỐ ĐỊNH cho test (dạng bảng 10 tag 20/12/2026: mỗi tường có thêm một tag THẤP nên có tư thế
# thấy >= 2 tag). KHÔNG đọc pi_nav/config/apriltag.yaml: test không được hỏng khi sa bàn thật đổi.
BANG_TAG = [(7, -370, 1800, 450, -90), (8, -955, 1800, 230, -90), (1, -1515, 1000, 465, 0),
            (2, -1515, 0, 430, 0), (11, -1515, 500, 150, 0), (3, -120, -1575, 468, 90),
            (9, -525, -1575, 292, 90), (4, 1353, -553, 485, 180), (5, 1353, 537, 482, 180),
            (10, 1353, 0, 140, 180)]
EXT = geo.Extrinsic(0.143, 0.0, 0.310, 0.7, 0.0, 0.0)     # camera nằm ngang, khung V11 (20/12/2026)


def cfg_test():
    """Cấu hình cố định + bảng tag 10 tag + extrinsic khung V11 (thay trong BỘ NHỚ, không ghi file)."""
    cfg = load_config(CO_DINH)
    cfg.tags = {t[0]: navconfig.Tag(t[0], 0.1685, t[1] / 1000, t[2] / 1000, t[3] / 1000,
                                   math.radians(t[4]), navconfig.tag_R_from_yaw(t[4]))
                for t in BANG_TAG}
    cfg.extrinsic = EXT
    return cfg


def obs_gia(cfg, diem, ext_that, ids=None, nhieu=None):
    """Quan sát của MỘT điểm như camera với `ext_that` sẽ thấy (chỉ các tag trong `ids`)."""
    ra = []
    for t in cfg.tags.values():
        if ids is not None and t.id not in ids:
            continue
        t_c, n_c = geo.observe_tag(diem.pose, ext_that, (t.x, t.y, t.z), t.yaw)
        if nhieu is not None and t.id in nhieu:
            t_c = t_c + np.asarray(nhieu[t.id], dtype=float)
        ra.append({"diem": diem.ma, "that": diem.pose, "tag_id": t.id, "tag": (t.x, t.y, t.yaw),
                   "t_c": np.asarray(t_c, dtype=float), "n_c": geo.normal_towards_camera(n_c, t_c),
                   "d_m": float(np.linalg.norm(t_c)),
                   "view_deg": geo.view_angle_deg(t_c, n_c), "so_khung": 30})
    return ra


class TestChonDiem(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cfg = cfg_test()

    def test_du_4_huong_va_moi_diem_it_nhat_2_tag(self):
        ds, thieu = H.chon_diem(self.cfg, K)
        self.assertEqual(thieu, "")
        self.assertTrue(H.N_MIN <= len(ds) <= H.N_MAX, len(ds))
        self.assertEqual(sorted({d.yaw_deg for d in ds}), sorted(float(v) for v in H.HUONG_DEG))
        for d in ds:
            self.assertGreaterEqual(len(d.tags), H.TAG_MIN, d.mo_ta())
            for v in d.tags.values():
                self.assertTrue(H.D_MIN_M <= v <= H.D_MAX_M, (d.mo_ta(), v))

    def test_diem_nam_trong_o_dung_duoc_va_so_thu_tu_lien_tuc(self):
        ds, _ = H.chon_diem(self.cfg, K)
        self.assertEqual([d.ma for d in ds], list(range(1, len(ds) + 1)))
        for d in ds:
            self.assertTrue(self.cfg.cell_usable(d.i, d.j))
            x, y = self.cfg.cell_center(d.i, d.j)
            self.assertAlmostEqual(x, d.x_m, places=9)
            self.assertAlmostEqual(y, d.y_m, places=9)

    def test_canh_bao_viet_hoa_co_dau_canh_bao(self):
        d = H.Diem(1, 6, 4, 0.115, 0.125, 0, {1: 1.0, 2: 1.2})
        self.assertTrue(d.canh_bao().startswith("\u26a0 "))
        self.assertIn("DAT TAM TRUC BANH DUNG TAM O (6, 4)", d.canh_bao())
        self.assertIn("MUI XE HUONG +X", d.canh_bao())

    def test_khong_tu_the_nao_dat_thi_bao_ly_do(self):
        ds, thieu = H.chon_diem(self.cfg, K, d_min=0.01, d_max=0.02)
        self.assertEqual(ds, [])
        self.assertIn("khong tu the nao", thieu)

    def test_ket_qua_lap_lai_y_het(self):
        a, _ = H.chon_diem(self.cfg, K)
        b, _ = H.chon_diem(self.cfg, K)
        self.assertEqual([(d.i, d.j, d.yaw_deg) for d in a], [(d.i, d.j, d.yaw_deg) for d in b])


class TestGomQuanSat(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cfg = cfg_test()
        cls.diem = H.Diem(3, 6, 4, 0.115, 0.125, 0, {})

    def _o(self, tid, dz=0.0, reject=None):
        o = {"id": tid, "t_c": np.array([0.0, 0.0, 1.0 + dz]), "n_c": np.array([0.0, 0.0, -1.0])}
        if reject:
            o["reject"] = reject
        return o

    def test_trung_vi_nhieu_khung_va_dem_so_khung(self):
        khung = [[self._o(1, 0.0)], [self._o(1, 0.2)], [self._o(1, -0.2)]]
        q = H.gom_quan_sat(self.diem, khung, self.cfg)
        self.assertEqual(len(q), 1)
        self.assertEqual(q[0]["so_khung"], 3)
        self.assertAlmostEqual(q[0]["d_m"], 1.0, places=6)
        self.assertEqual(q[0]["diem"], 3)
        self.assertEqual(q[0]["that"], self.diem.pose)

    def test_giu_do_cao_bo_cac_ly_do_loai_khac_va_tag_la(self):
        khung = [[self._o(1, reject="do_cao"), self._o(2, reject="nghieng"),
                  self._o(3, reject="hamming"), self._o(99)]]
        q = H.gom_quan_sat(self.diem, khung, self.cfg)
        self.assertEqual([o["tag_id"] for o in q], [1])


class TestGiai(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cfg = cfg_test()
        cls.ds, _ = H.chon_diem(cls.cfg, K)

    def _obs(self, ext_that, **kw):
        ra = []
        for d in self.ds:
            ra += obs_gia(self.cfg, d, ext_that, ids=set(d.tags), **kw)
        return ra

    def test_tim_lai_duoc_extrinsic_that(self):
        ext0 = self.cfg.extrinsic
        that = geo.Extrinsic(ext0.t[0] + 0.01, ext0.t[1], ext0.t[2] - 0.02,
                             ext0.rpy_deg[0] + 1.5, ext0.rpy_deg[1] - 4.0, ext0.rpy_deg[2] + 2.0)
        kq = H.giai(self._obs(that), ext0)
        for k, ten in enumerate(kq["ten"]):
            cho = [that.t[0], that.t[1], that.t[2], *that.rpy_deg][k]
            sai = abs(kq["p"][k] - cho)
            # z là tham số YẾU nhất (chỉ thấy qua góc nhìn đứng của tag): cho phép 8 mm, x/y 4 mm.
            self.assertLess(sai, (0.008 if ten == "z_m" else 0.004) if k < 3 else 0.4,
                            (ten, kq["p"][k], cho))
        self.assertLess(kq["sau"]["rms_mm"], 2.0)
        self.assertTrue(kq["dat"])
        self.assertGreater(kq["truoc"]["rms_mm"], kq["sau"]["rms_mm"])

    def test_bang_in_du_tham_so_va_tung_diem(self):
        kq = H.giai(self._obs(self.cfg.extrinsic), self.cfg.extrinsic)
        chu = "\n".join(H.bang(kq))
        for ten in kq["ten"]:
            self.assertIn(ten, chu)
        self.assertEqual(chu.count("\n") >= len(kq["lech_sau"]), True)
        self.assertIn("DAT tieu chi", chu)

    def test_mot_tag_lech_khong_keo_duoc_ket_qua(self):
        """Huber + trọng số: một tag dán lệch 15 cm không được kéo extrinsic đi."""
        ext0 = self.cfg.extrinsic
        tid = sorted(self.ds[0].tags)[0]
        obs = self._obs(ext0, nhieu={tid: (0.15, 0.0, 0.0)})
        kq = H.giai(obs, ext0)
        for k in range(3):
            self.assertLess(abs(kq["p"][k] - kq["p0"][k]), 0.02, kq["p"])

    def test_it_quan_sat_thi_bao_loi_khong_giai(self):
        kq = H.giai([], self.cfg.extrinsic)
        self.assertNotIn("p", kq)
        self.assertIn("LOI", H.bang(kq)[0])

    def test_chua_dat_thi_khong_de_xuat_ghi(self):
        """Toạ độ xe nhập sai 20 cm ở mọi điểm -> không bộ tham số nào cứu được -> KHÔNG đề xuất ghi."""
        ext0 = self.cfg.extrinsic
        obs = self._obs(ext0)
        for o in obs:
            o["that"] = (o["that"][0] + 0.20, o["that"][1], o["that"][2])
        kq = H.giai(obs, ext0)
        self.assertFalse(kq["dat"])
        self.assertIn("CHUA DAT", "\n".join(H.bang(kq)))

    def test_trong_so_giam_theo_khoang_cach_va_do_xien(self):
        self.assertGreater(H.trong_so(0.6, 0), H.trong_so(1.6, 0))
        self.assertGreater(H.trong_so(1.0, 0), H.trong_so(1.0, 50))


class TestThuMau(unittest.TestCase):
    """`thu_mau` KHÔNG mở camera thật: nguồn ảnh và bộ dò đều là giả."""

    class SrcGia:
        def __init__(self, n):
            self.n = n

        def read(self):
            if self.n <= 0:
                raise StopIteration
            self.n -= 1
            return "anh", None

    class LocGia:
        def __init__(self, tags):
            self.tags = tags
            self.so = 0

        def process_raw(self, img, lenient=False):
            self.so += 1
            assert lenient, "phai goi lenient=True khi hieu chinh"
            return {"tags": self.tags}

    def test_doc_het_gio_roi_gom(self):
        cfg = cfg_test()
        diem = H.Diem(1, 6, 4, 0.115, 0.125, 0, {})
        tags = [{"id": 1, "t_c": np.array([0.0, 0.0, 1.0]), "n_c": np.array([0.0, 0.0, -1.0])}]
        t = [0.0]

        def dong_ho():
            t[0] += 0.5
            return t[0]
        q, n = H.thu_mau(self.LocGia(tags), self.SrcGia(99), diem, cfg, giay=2.0, dong_ho=dong_ho)
        self.assertGreater(n, 0)
        self.assertEqual([o["tag_id"] for o in q], [1])

    def test_het_anh_thi_dung_som(self):
        cfg = cfg_test()
        diem = H.Diem(1, 6, 4, 0.115, 0.125, 0, {})
        q, n = H.thu_mau(self.LocGia([]), self.SrcGia(2), diem, cfg, giay=60.0)
        self.assertEqual((q, n), ([], 2))


if __name__ == "__main__":
    unittest.main()
