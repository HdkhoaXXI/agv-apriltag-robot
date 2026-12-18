# -*- coding: utf-8 -*-
"""Lỗi 2026-11-22: cùng 1 khung ảnh, localize lệch 311 mm / 14,8° trong khi PnP 6 bậc của tagview chỉ lệch
39 mm / 0,4°.

Nguyên nhân: `refine_planar` coi pitch / roll của `camera_extrinsic` là CHÍNH XÁC, nên toạ độ DỌC của góc tag
trong ảnh bị hiểu thành KHOẢNG CÁCH (tag dán cao hơn camera 180 mm). Sai 1° lắp đặt -> hàng trăm mm.
Sửa: `refine_planar(..., tilt_prior_deg=...)` thêm 2 ẩn phụ Δpitch / Δroll có ràng buộc mềm.

Ba nhóm test:
  1. TestAnhThat*   – ảnh THẬT, pose xe đo bằng thước:
       · `loc_id3_m100_m500.jpg` – (−100; −500) mm, −90°, thấy ID3 dist 0,98 m (TestAnhThatID3).
       · `loc_id6_0_400.jpg`     – (0; +400) mm, +90°, thấy ID6 dist 0,70 m (TestAnhThatID6, thêm 2026-11-22).
  2. TestNghiengLap – chiếu CHÍNH XÁC 4 góc tag với extrinsic lệch 1° rồi giải: khoá nghiêng lệch > 150 mm,
                      nới nghiêng lệch < 5 mm. Khẳng định đúng cơ chế gây lỗi.
  3. TestNghiemDoiXung – IPPE cho 2 nghiệm đối xứng; giả lập solvePnPGeneric trả ĐẢO THỨ TỰ thì vẫn phải
                      chọn nghiệm có sai số chiếu nhỏ, và `mirror_hypothesis` phải hội tụ về đúng nghiệm thật.

Không chạm phần cứng: chỉ đọc ảnh tĩnh trong repo + file hiệu chuẩn đã duyệt.
"""
import math
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import nohw                                                     # noqa: E402
import geometry as geo                                          # noqa: E402
from localize import Localizer                                  # noqa: E402
from navconfig import load_config                               # noqa: E402
from cauhinh import CO_DINH                               # noqa: E402

nohw.install()      # test chỉ đọc ảnh tĩnh + file hiệu chuẩn, không nối esp.sock / cổng serial

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def anh(ten):
    return os.path.join(REPO, "data", "2026-11-22", ten)


# Ảnh THẬT + pose xe đo thước (tâm trục 2 bánh), ghi 2026-11-22: thấy 1 tag ID3, dist 0,98 m, view 10°, margin 51
ANH = anh("loc_id3_m100_m500.jpg")
XE_THAT = (-0.100, -0.500, math.radians(-90.0))
TOL_MM, TOL_DEG, CONF_MIN = 50.0, 2.0, 0.5         # yêu cầu của người dùng cho ảnh này

K_TEST = np.array([[743.75, 0, 322.72], [0, 744.98, 244.17], [0, 0, 1.0]])   # ~ new_camera_matrix đã duyệt


def tilt_kwargs(cfg):
    f = cfg.filters
    return {"tilt_prior_deg": f["tilt_prior_deg"], "sigma_px": f["corner_sigma_px"]}


class AnhThatMixin:
    """Khung chung cho hồi quy trên ảnh THẬT (lớp con đặt ANH / XE_THAT / dung sai / số kỳ vọng).

    Lớp này KHÔNG kế thừa TestCase để unittest không chạy khung rỗng.
    """

    ANH = None                  # đường ảnh gốc 640x480
    XE_THAT = None              # pose đo thước (x m, y m, th rad)
    TOL_MM = 50.0               # dung sai vị trí (người dùng chốt)
    TOL_DEG = 2.0               # dung sai góc
    CONF_MIN = 0.5
    IDS = ()                    # danh sách ID tag phải nhận được
    RMS_MAX = 1.0
    SIG_MM_MAX = 30.0
    SIG_DEG_MAX = 2.0
    D_PITCH = None              # (giá trị kỳ vọng, dung sai) của ẩn phụ Δpitch
    D_ROLL = None
    CU_MM_MIN = 250.0           # khoá nghiêng (hành vi CŨ) phải lệch hơn mức này
    CU_RMS_MIN = 3.0

    @classmethod
    def setUpClass(cls):
        if not os.path.exists(cls.ANH):
            raise unittest.SkipTest("khong co anh " + cls.ANH)
        import cv2
        cls.cfg = load_config(CO_DINH)
        try:
            cls.loc = Localizer(cls.cfg)            # dùng npz THẬT (đã duyệt) – như khi chạy trên xe
        except Exception as e:                      # thiếu ~/calibration_logs / cam_calib_loader
            raise unittest.SkipTest(f"khong nap duoc hieu chuan: {e}")
        img = cv2.imread(cls.ANH)
        if img is None:
            raise unittest.SkipTest("khong doc duoc " + cls.ANH)
        cls.res = cls.loc.process_raw(img)

    def test_pose_dung_trong_dung_sai(self):
        res = self.res
        self.assertIsNotNone(res["pose"], "khong thay tag trong anh")
        self.assertEqual([o["id"] for o in res["tags"] if "reject" not in o], list(self.IDS))
        x, y, th = res["pose"]
        d_mm = math.hypot(x - self.XE_THAT[0], y - self.XE_THAT[1]) * 1000
        d_deg = abs(math.degrees(geo.wrap_pi(th - self.XE_THAT[2])))
        msg = f"pose={res['pose']} conf={res['conf']:.3f} rms={res['rms']:.3f}"
        self.assertLess(d_mm, self.TOL_MM, msg)
        self.assertLess(d_deg, self.TOL_DEG, msg)

    def test_conf_va_rms_phan_anh_dung(self):
        """Nghiệm tốt (rms nhỏ) thì tin cậy phải CAO – trước khi sửa rms 5,08 px nhưng vẫn báo conf 0,046."""
        res = self.res
        self.assertLess(res["rms"], self.RMS_MAX, f"rms={res['rms']:.3f} px")
        self.assertGreater(res["conf"], self.CONF_MIN, f"conf={res['conf']:.3f}")
        self.assertLess(res["sig_mm"], self.SIG_MM_MAX)
        self.assertLess(res["sig_deg"], self.SIG_DEG_MAX)

    def test_nghieng_lap_dat_do_duoc(self):
        """Δpitch / Δroll tìm được phải nhỏ (sai số lắp đặt, không phải nghiệm chạy mất) và cùng dấu với số
        đo PnP 6 bậc của tagview (pitch −9,28° / roll −1,81° so với cấu hình −11,1° / −1,1°)."""
        self.assertAlmostEqual(self.res["d_pitch_deg"], self.D_PITCH[0], delta=self.D_PITCH[1])
        self.assertAlmostEqual(self.res["d_roll_deg"], self.D_ROLL[0], delta=self.D_ROLL[1])

    def test_khoa_nghieng_la_lech_han(self):
        """Chạy lại chính 4 góc pixel của ảnh này với tilt_prior_deg = 0 (hành vi CŨ) -> phải lệch nhiều.
        Giữ test này để không ai 'tối ưu' bằng cách bỏ 2 ẩn phụ."""
        o = [t for t in self.res["tags"] if "reject" not in t][0]
        pose, rms, _ = geo.refine_planar((o["x"], o["y"], o["th"]), self.cfg.extrinsic, self.loc.K,
                                         o["P_map"], o["uv"], tilt_prior_deg=0.0)
        d_mm = math.hypot(pose[0] - self.XE_THAT[0], pose[1] - self.XE_THAT[1]) * 1000
        self.assertGreater(d_mm, self.CU_MM_MIN, f"pose cu = {pose}")
        self.assertGreater(rms, self.CU_RMS_MIN, f"rms cu = {rms:.3f}")


class TestAnhThatID3(AnhThatMixin, unittest.TestCase):
    """Ảnh ID3 dist 0,98 m – trước khi sửa: (+0,194; −0,603; −104,8°), conf 0,046, rms 5,08 px.
    Sau khi sửa (đo 2026-11-22): lệch 36,5 mm / 0,44°, conf 0,664, rms 0,086 px, ±16,9 mm ±0,87°,
    Δnghiêng +1,17° / −0,71°."""

    ANH = ANH
    XE_THAT = XE_THAT
    TOL_MM, TOL_DEG, CONF_MIN = TOL_MM, TOL_DEG, CONF_MIN
    IDS = (3,)
    D_PITCH = (1.17, 0.5)
    D_ROLL = (-0.71, 0.5)


class TestAnhThatID6(AnhThatMixin, unittest.TestCase):
    """Ảnh hồi quy THỨ HAI (thêm 2026-11-22): `loc_id6_0_400.jpg`, pose thước (0; +400) mm yaw +90°,
    thấy 1 tag ID6 dist 0,70 m, view 17°, margin 60.

    Số THẬT đo bằng `localize.py --dry --images ...` sau bản sửa 80dad3f:
        pose (−0,0013; +0,4005; +92,03°) -> lệch **1,4 mm / 2,03°**, conf 0,717, rms 0,672 px,
        ±13,2 mm ±0,90°, Δnghiêng **+1,79° / −0,12°**.
    Dung sai đặt theo số thật + yêu cầu của người dùng: ≤ 50 mm, ≤ 2,5°, conf ≥ 0,5.
    Khoá nghiêng (hành vi CŨ) trên CHÍNH 4 góc pixel này: lệch 143,6 mm, rms 7,84 px.
    Góc còn lệch 2,03° là do Δpitch chưa được hiệu chuẩn lại vào `apriltag.yaml` (việc mở – xem
    sổ bàn giao bước 9)."""

    ANH = anh("loc_id6_0_400.jpg")
    XE_THAT = (0.000, 0.400, math.radians(90.0))
    TOL_MM, TOL_DEG, CONF_MIN = 50.0, 2.5, 0.5
    IDS = (6,)
    SIG_MM_MAX = 25.0
    D_PITCH = (1.79, 0.5)
    D_ROLL = (-0.12, 0.5)
    CU_MM_MIN = 100.0           # đo được 143,6 mm
    CU_RMS_MIN = 5.0            # đo được 7,84 px


class TestNghiengLap(unittest.TestCase):
    """Chiếu chính xác 4 góc tag bằng extrinsic LỆCH 1° so với cấu hình (mô phỏng sai số lắp đặt thật)."""

    @classmethod
    def setUpClass(cls):
        cls.cfg = load_config(CO_DINH)
        cls.ext = cls.cfg.extrinsic

    def goc_anh(self, robot, tid, d_pitch, d_roll):
        t = self.cfg.tags[tid]
        P = geo.tag_corners_map(t.x, t.y, t.z, t.yaw, t.size_m)
        uv, _ = geo.project_points(robot, geo.tilt_extrinsic(self.ext, d_pitch, d_roll), K_TEST, P)
        return P, uv

    def giai(self, robot, P, uv, **kw):
        pose, rms, JTJ = geo.refine_planar(robot, self.ext, K_TEST, P, uv, **kw)
        return (math.hypot(pose[0] - robot[0], pose[1] - robot[1]) * 1000,
                abs(math.degrees(geo.wrap_pi(pose[2] - robot[2]))), rms, JTJ)

    def test_noi_nghieng_chiu_duoc_sai_so_lap_dat(self):
        for tid, robot in ((3, (-0.1, -0.5, math.radians(-90))), (3, (0.3, -0.5, math.radians(-110))),
                           (6, (0.085, 0.57, math.pi / 2)), (4, (0.0, -0.5, 0.0))):
            for d_pitch, d_roll in ((1.2, -0.7), (-1.0, 1.0)):
                with self.subTest(tag=tid, robot=robot, dtilt=(d_pitch, d_roll)):
                    P, uv = self.goc_anh(robot, tid, d_pitch, d_roll)
                    d_mm, d_deg, rms, _ = self.giai(robot, P, uv, **tilt_kwargs(self.cfg))
                    self.assertLess(d_mm, 5.0, f"lech {d_mm:.1f} mm, rms {rms:.3f} px")
                    self.assertLess(d_deg, 0.2)
                    self.assertLess(rms, 0.1)
                    # khoá nghiêng (hành vi cũ) thì CHÍNH tư thế này lệch hàng chục–hàng trăm mm
                    d0_mm, _, rms0, _ = self.giai(robot, P, uv, tilt_prior_deg=0.0)
                    self.assertGreater(d0_mm, 25.0, f"khoa nghieng chi lech {d0_mm:.1f} mm")
                    self.assertGreater(d0_mm, 5.0 * d_mm, f"khoa {d0_mm:.1f} mm vs noi {d_mm:.1f} mm")
                    self.assertGreater(rms0, 1.0, f"rms khoa nghieng {rms0:.3f} px")

    def test_khong_co_sai_so_thi_khong_doi_ket_qua(self):
        """Extrinsic đúng y cấu hình: nới nghiêng vẫn phải ra ĐÚNG pose (chỉ độ bất định tăng cho thật)."""
        robot = (-0.1, -0.5, math.radians(-90))
        P, uv = self.goc_anh(robot, 3, 0.0, 0.0)
        d_mm, d_deg, rms, A1 = self.giai(robot, P, uv, **tilt_kwargs(self.cfg))
        self.assertLess(d_mm, 0.5)
        self.assertLess(d_deg, 0.05)
        _, _, _, A0 = self.giai(robot, P, uv, tilt_prior_deg=0.0)
        s = self.cfg.filters["corner_sigma_px"]
        sig1 = 1000 * math.sqrt(np.linalg.inv(A1)[0, 0] + np.linalg.inv(A1)[1, 1]) * s
        sig0 = 1000 * math.sqrt(np.linalg.inv(A0)[0, 0] + np.linalg.inv(A0)[1, 1]) * s
        self.assertGreater(sig1, sig0)          # khử Δpitch/Δroll -> độ bất định LỚN hơn, không nhỏ hơn
        self.assertLess(sig1, 2.0 * sig0)

    def test_do_bat_dinh_bao_dung_khi_co_sai_so_nghieng(self):
        """Monte-Carlo (nhiễu góc 0,3 px + sai số lắp đặt 1°, tag ID4 cách 1,4 m).

        Nới nghiêng: sai số thực ≈ σ đã báo và CẢ HAI đều nhỏ (dùng được).
        Khoá nghiêng (hành vi cũ): sai số thực > 100 mm – pose KHÔNG dùng được; σ báo ra có lớn theo
        (vì nhân với rms) nhưng đó chỉ là cách nói 'không tin được', không cứu được pose sai."""
        s = self.cfg.filters["corner_sigma_px"]
        t = self.cfg.tags[4]
        P = geo.tag_corners_map(t.x, t.y, t.z, t.yaw, t.size_m)
        robot = (0.0, -0.5, 0.0)

        def mc(**tilt):
            rng = np.random.default_rng(7)
            errs, sigs = [], []
            for _ in range(60):
                e = geo.tilt_extrinsic(self.ext, rng.normal(0, 1.0), rng.normal(0, 1.0))
                uv, _ = geo.project_points(robot, e, K_TEST, P)
                uv = uv + rng.normal(0, s, uv.shape)
                pose, rms, A = geo.refine_planar(robot, self.ext, K_TEST, P, uv, **tilt)
                cov = max(s, rms) ** 2 * np.linalg.inv(A)
                errs.append(math.hypot(pose[0] - robot[0], pose[1] - robot[1]) * 1000)
                sigs.append(1000 * math.sqrt(cov[0, 0] + cov[1, 1]))
            return math.sqrt(float(np.mean(np.square(errs)))), float(np.mean(sigs))

        err_noi, sig_noi = mc(**tilt_kwargs(self.cfg))
        self.assertLess(err_noi, 40.0, f"sai so thuc {err_noi:.1f} mm")
        self.assertLess(err_noi, 1.5 * sig_noi, f"{err_noi:.1f} mm vs sigma {sig_noi:.1f} mm")
        self.assertGreater(err_noi, 0.5 * sig_noi, f"sigma {sig_noi:.1f} mm bi bao qua lon")
        err_khoa, _ = mc(tilt_prior_deg=0.0)
        self.assertGreater(err_khoa, 100.0, f"hanh vi cu phai lech nhieu: {err_khoa:.1f} mm")
        self.assertGreater(err_khoa, 3.0 * err_noi)


class TestNghiemDoiXung(unittest.TestCase):
    """2 nghiệm đối xứng của IPPE_SQUARE: chọn sai là lệch cả trăm mm."""

    @classmethod
    def setUpClass(cls):
        cls.cfg = load_config(CO_DINH)
        cls.loc = Localizer(cls.cfg, camera_matrix=K_TEST)      # không mở camera, không dùng npz

    def _det(self, corners, tid):
        class Det:                                              # giả lập đối tượng của pupil_apriltags
            tag_id = tid
            decision_margin = 60.0
            hamming = 0
        d = Det()
        d.corners = np.asarray(corners, float)
        return d

    def goc_pixel(self, robot, tid):
        t = self.cfg.tags[tid]
        P = geo.tag_corners_map(t.x, t.y, t.z, t.yaw, t.size_m)
        uv, _ = geo.project_points(robot, self.cfg.extrinsic, K_TEST, P)
        return uv

    def test_chon_nghiem_sai_so_nho_du_opencv_dao_thu_tu(self):
        """Giả lập solvePnPGeneric trả 2 nghiệm ĐẢO THỨ TỰ: _solve_tag phải ra cùng kết quả (tự xếp lại)."""
        import cv2
        import localize as L
        robot = (-0.1, -0.5, math.radians(-90))
        tid = 3
        det = self._det(self.goc_pixel(robot, tid), tid)
        tag = self.cfg.tags[tid]
        thuan = self.loc._solve_tag(det, tag, None)
        goc = cv2.solvePnPGeneric

        def dao(*a, **kw):
            n, rvecs, tvecs, errs = goc(*a, **kw)
            if n > 1:
                return n, tuple(reversed(rvecs)), tuple(reversed(tvecs)), np.asarray(errs, float).ravel()[::-1]
            return n, rvecs, tvecs, errs

        L.cv2.solvePnPGeneric = dao
        try:
            dao_lai = self.loc._solve_tag(det, tag, None)
        finally:
            L.cv2.solvePnPGeneric = goc
        self.assertNotIn("reject", thuan)
        self.assertNotIn("reject", dao_lai)
        for k in ("x", "y", "th", "reproj"):
            self.assertAlmostEqual(dao_lai[k], thuan[k], places=12, msg=f"khac nhau o {k}")
        self.assertEqual(list(dao_lai["order"]), list(thuan["order"]))
        # nghiệm kia (đối xứng) phải KHÁC hẳn -> chọn sai là lệch thật
        objp_half = tag.size_m / 2
        objp = np.array([[-objp_half, objp_half, 0], [objp_half, objp_half, 0],
                         [objp_half, -objp_half, 0], [-objp_half, -objp_half, 0]], float)
        n, rvecs, tvecs, errs = goc(objp, det.corners.reshape(4, 1, 2), self.loc.K, None,
                                    flags=cv2.SOLVEPNP_IPPE_SQUARE)
        self.assertEqual(n, 2, "IPPE_SQUARE phai cho 2 nghiem doi xung")
        poses = []
        for rv, tv in zip(rvecs, tvecs):
            t_c = np.asarray(tv, float).ravel()
            x, y, th, _ = geo.robot_pose_from_tag(t_c, cv2.Rodrigues(rv)[0][:, 2], self.cfg.extrinsic,
                                                 tag.x, tag.y, tag.yaw)
            poses.append((x, y, th))
        self.assertGreater(math.hypot(poses[0][0] - poses[1][0], poses[0][1] - poses[1][1]) * 1000, 20.0,
                           "2 nghiem IPPE phai khac nhau du de viec xep thu tu co y nghia")

    def test_mirror_hypothesis_hoi_tu_ve_nghiem_that(self):
        """Khởi tạo bằng nghiệm GƯƠNG rồi tối ưu -> phải quay về đúng pose thật (mô hình tag đứng + cỡ tag
        đã khoá nên không còn nghiệm gương riêng); rms của nó không được nhỏ hơn nghiệm thật."""
        for tid, robot in ((3, (-0.1, -0.5, math.radians(-90))), (3, (0.3, -0.5, math.radians(-110))),
                           (2, (0.5, 0.263, math.pi)), (1, (0.0, 0.9, math.pi))):   # ID2 dời y -0,773 -> -0,010: dời xe theo (cũ y -0,5)
            with self.subTest(tag=tid, robot=robot):
                t = self.cfg.tags[tid]
                P = geo.tag_corners_map(t.x, t.y, t.z, t.yaw, t.size_m)
                uv, _ = geo.project_points(robot, self.cfg.extrinsic, K_TEST, P)
                kw = tilt_kwargs(self.cfg)
                p1, r1, _ = geo.refine_planar(robot, self.cfg.extrinsic, K_TEST, P, uv, **kw)
                guong = geo.mirror_hypothesis(p1, self.cfg.extrinsic, t.x, t.y, t.yaw)
                self.assertGreater(math.hypot(guong[0] - p1[0], guong[1] - p1[1]) +
                                   abs(geo.wrap_pi(guong[2] - p1[2])), 1e-3, "nghiem guong phai KHAC diem dau")
                p2, r2, _ = geo.refine_planar(guong, self.cfg.extrinsic, K_TEST, P, uv, **kw)
                self.assertLess(math.hypot(p2[0] - robot[0], p2[1] - robot[1]) * 1000, 5.0,
                                f"tu guong hoi tu ve {p2}")
                self.assertLess(abs(math.degrees(geo.wrap_pi(p2[2] - robot[2]))), 0.2)
                self.assertGreaterEqual(r2, r1 - 1e-9)


if __name__ == "__main__":
    unittest.main()
