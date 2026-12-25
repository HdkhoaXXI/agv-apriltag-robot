# -*- coding: utf-8 -*-
"""Pi 2.6.0 – AGV Live nói rõ tag nào DỊCH VỤ định vị sẽ loại dù trang chẩn đoán vẫn nhận.

Vì sao: trang gọi pipeline với `lenient=True` (tầm tối đa = `max_dist_per_size × cạnh tag` ≈ 3,03 m) còn
`localize.py --send` dùng `max_dist_m` (1,75 m). Ngày 22/12/2026 ID2 ở 1,89 m vẫn ra pose trên trang trong khi
agv-loc ghi `bo:xa` và KHÔNG gửi POSE nào – trang phải nói ra chuyện đó.

Không chạm phần cứng: chỉ hàm thuần + ảnh tổng hợp + JS chạy trong V8 với DOM giả.
"""
import json
import math
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PI_NAV = os.path.dirname(HERE)
TV = os.path.join(PI_NAV, "tagview")
sys.path.insert(0, TV)
sys.path.insert(0, PI_NAV)
sys.path.insert(0, HERE)
import tagdiag                                             # noqa: E402
from navconfig import load_config                          # noqa: E402
from cauhinh import CO_DINH                                # noqa: E402

try:
    from py_mini_racer import MiniRacer
except ImportError:
    MiniRacer = None


def _doc(*p):
    with open(os.path.join(TV, *p), encoding="utf-8") as fh:
        return fh.read()


class TestDichVuBo(unittest.TestCase):
    """Danh sách mã lọc mà dịch vụ áp còn trang thì không."""

    F = {"max_hamming": 0, "min_margin": 30, "max_view_deg": 60, "max_dist_per_size": 18.0, "max_reproj_px": 2.0,
         "min_dist_m": 0.4, "max_dist_m": 1.75, "min_edge_px": 40, "min_border_px": 2,
         "max_dz_m": 0.2, "joint_max_rms_px": 8.0, "tag_disagree_mm": 200}

    class T:
        size_m = 0.1685

    def o(self, **kw):
        o = {"id": 2, "margin": 50.0, "hamming": 0, "reproj": 0.3, "d": 1.0, "view": 10.0, "dz": 0.01,
             "side_px": 60.0, "edge_px": 10.0, "order": [0, 1, 2, 3]}
        o.update(kw)
        return o

    def test_trong_tam_thi_rong(self):
        self.assertEqual(tagdiag.dich_vu_bo(self.o(), self.F, self.T), [])

    def test_qua_xa_va_qua_gan(self):
        self.assertEqual(tagdiag.dich_vu_bo(self.o(d=1.89), self.F, self.T), ["xa"])
        self.assertEqual(tagdiag.dich_vu_bo(self.o(d=0.3), self.F, self.T), ["gan"])

    def test_cat_mep_va_tag_nho(self):
        self.assertEqual(tagdiag.dich_vu_bo(self.o(side_px=20.0, edge_px=1.0), self.F, self.T),
                         ["cat_mep", "nho"])

    def test_tag_la_hoac_da_bi_trang_loai(self):
        self.assertEqual(tagdiag.dich_vu_bo(self.o(d=1.89), self.F, None), [])
        self.assertEqual(tagdiag.dich_vu_bo(self.o(d=1.89, reject="margin"), self.F, self.T), [])

    def test_cau_chu_co_so_do_va_nguong(self):
        o = self.o(d=1.89, reject="xa")
        self.assertIn("1.89 m > 1.75 m", tagdiag.reason_text(o, self.F, self.T)[1])


try:
    from test_pipeline import HAVE_ARUCO, K, render
except Exception:                                          # noqa: BLE001
    HAVE_ARUCO = False


@unittest.skipUnless(HAVE_ARUCO, "can cv2.aruco de ve tag")
class TestDescribeTongHop(unittest.TestCase):
    """Ảnh tổng hợp: tag ở trong tầm -> n_dich_vu = 1; hạ `max_dist_m` xuống dưới cự ly thật -> 0."""

    def setUp(self):
        from localize import Localizer
        self.cfg = load_config(CO_DINH)
        self.loc = Localizer(self.cfg, camera_matrix=K)
        self.robot = (0.0, 0.0, math.radians(-15))
        self.img = render(self.cfg, self.robot)

    def test_trong_tam(self):
        _, d = tagdiag.analyze(self.loc, self.cfg, self.img, undistorted=True)
        self.assertEqual([(t["id"], t["accepted"], t["dich_vu_bo"]) for t in d["tags"]], [(4, True, [])])
        self.assertEqual(d["n_dich_vu"], 1)
        self.assertIsNotNone(d["pose"])

    def test_qua_xa_van_co_pose_nhung_dich_vu_khong_gui(self):
        _, d0 = tagdiag.analyze(self.loc, self.cfg, self.img, undistorted=True)
        self.cfg.filters["max_dist_m"] = d0["tags"][0]["dist_m"] - 0.05
        _, d = tagdiag.analyze(self.loc, self.cfg, self.img, undistorted=True)
        t = d["tags"][0]
        self.assertTrue(t["accepted"])                     # trang (lenient) vẫn nhận
        self.assertEqual(t["dich_vu_bo"], ["xa"])
        self.assertTrue(t["dich_vu_bo_text"][0].startswith("dist "))
        self.assertIsNotNone(d["pose"])                    # vẫn có pose để chẩn đoán
        self.assertEqual(d["n_dich_vu"], 0)                # nhưng dịch vụ sẽ không gửi POSE nào


@unittest.skipIf(MiniRacer is None, "khong co py_mini_racer – JS CHUA KIEM")
class TestNhanTrenTrang(unittest.TestCase):
    TAG = {"id": 2, "known": True, "accepted": True, "hamming": 0, "margin": 50, "dist_m": 1.89,
           "view_deg": 7, "reproj_px": 0.4, "dz_mm": 5, "edge_px": 30, "edge_side": "TRAI",
           "reason_short": "", "reason": "", "also_text": [], "dx_px": 3, "dy_px": 4, "centered": False,
           "region": None, "camera": None, "amb": False, "dich_vu_bo": ["xa"],
           "dich_vu_bo_text": ["dist 1.89 m > 1.75 m"]}
    POSE = {"x": 0.52, "y": 0.05, "yaw": -179.8}

    def may(self):
        c = MiniRacer()
        c.eval("var window = globalThis, __e = {}; window.TV_INFO = { filters: {} };"
               " function El() { return { innerHTML: '', textContent: '', value: '', title: '', style: {},"
               " classList: { toggle: function () {}, add: function () {}, remove: function () {} },"
               " tBodies: [{ innerHTML: '' }], addEventListener: function () {}, setAttribute: function () {},"
               " appendChild: function () {}, querySelectorAll: function () { return []; } }; }"
               " var document = { getElementById: function (i) { return __e[i] || (__e[i] = El()); },"
               " querySelector: function () { return El(); }, querySelectorAll: function () { return []; },"
               " addEventListener: function () {}, createElement: El };"
               " var setInterval = function () {}, setTimeout = function () {}, addEventListener = function () {};"
               " var fetch = function () { return new Promise(function () {}); };"
               " var V4L2Panel = function () { return { refresh: function () {} }; }; var V4L2Agent = function () {};"
               " var statLine = function () { return { may: [], anh: [] }; };")
        c.eval(_doc("static", "tagview.js"))
        return c

    def ve(self, c, tags, n_dich_vu, pose=None):
        d = {"tags": tags, "n_det": len(tags), "n_used": len(tags), "predicted": [], "pose": pose,
             "camera": None, "conf": 0.04, "rms": 0.5, "sig_mm": 140, "sig_deg": 3.9, "amb": False,
             "n_dich_vu": n_dich_vu, "exposure": {"sat": 0, "dark": 0, "mean": 90, "p99": 100}}
        c.eval("render(%s)" % json.dumps({"diag": d, "info": {}, "robot": None}))
        return c.eval("__e['tags'].tBodies[0].innerHTML"), c.eval("__e['pose'].innerHTML")

    def test_tag_qua_xa_co_nhan_rieng(self):
        bang, _ = self.ve(self.may(), [self.TAG], 0, self.POSE)
        self.assertIn("QUÁ XA – không gửi POSE", bang)
        self.assertIn("1.89 m &gt; 1.75 m", bang)
        self.assertIn("ĐẠT", bang)                          # vẫn nói rõ trang nhận tag này

    def test_tag_trong_tam_khong_co_nhan(self):
        tag = dict(self.TAG, dist_m=0.71, dich_vu_bo=[], dich_vu_bo_text=[])
        bang, _ = self.ve(self.may(), [tag], 1, self.POSE)
        self.assertNotIn("không gửi POSE", bang)

    def test_dong_pose_noi_ro_chi_chan_doan(self):
        c = self.may()
        _, pose = self.ve(c, [self.TAG], 0, self.POSE)
        self.assertIn("(chỉ chẩn đoán, dịch vụ KHÔNG gửi)", pose)
        _, pose2 = self.ve(c, [dict(self.TAG, dich_vu_bo=[], dich_vu_bo_text=[])], 1, self.POSE)
        self.assertNotIn("chỉ chẩn đoán", pose2)

    def test_mot_hang_chu_moi_o(self):
        """Bảng cao cố định: nhãn mới vẫn phải nằm trong MỘT hàng chữ của ô (oCo đổi <br> thành ·)."""
        import re
        bang, _ = self.ve(self.may(), [self.TAG], 0, self.POSE)
        self.assertNotIn("<br>", re.sub(r'title="[^"]*"', "", bang))


if __name__ == "__main__":
    unittest.main()
