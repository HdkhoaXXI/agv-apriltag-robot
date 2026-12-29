#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Định vị xe bằng AprilTag (tag36h11) trên Pi -> lệnh POSE cho ESP32 (PLAN 3.5).

Pipeline (như Camtag): ảnh gốc 640x480 -> remap khử méo (alpha=0) -> detect -> pose từng tag bằng
new_camera_matrix (solvePnP IPPE_SQUARE, cỡ riêng từng ID) -> pose xe (x, y, yaw) -> gộp -> cổng ngoại lai.

  python3 localize.py                      # camlive, CHỈ IN (--dry mặc định)
  python3 localize.py --send               # gửi $POSE thật qua ~/agv_link/esp.sock
  python3 localize.py --images <file|thư mục>   # ảnh tĩnh để thử
  python3 localize.py --coverage           # bảng số tag nhìn thấy theo vị trí / hướng xe (không cần camera)
  python3 localize.py --predict "0,0,0; 0.6,0,0"   # dự đoán tag thấy được tại từng tư thế "x_m,y_m,yaw_deg"
  python3 localize.py --grid               # mỗi ô lưới 0,25 m × 4 hướng: số tag thấy + hướng nên đặt xe để định vị
  python3 localize.py --grid --blockers 0  # như trên, giả định vật cản 1 che tầm nhìn (xấu nhất)
"""
import os
import sys
_PI_LINK = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "pi_link")
if _PI_LINK not in sys.path:
    sys.path.insert(0, _PI_LINK)
from agvlink.help_fmt import make_parser  # noqa: E402

import argparse
import glob
import json
import math
import os
import socket
import sys
import threading
import time
import urllib.error
import urllib.request

import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "pi_link"))      # agvlink.protocol (chỉ đọc)
sys.path.append(os.path.expanduser("~/calibration_codes"))              # cam_calib_loader (chỉ đọc)

import geometry as geo                                                    # noqa: E402
import tham_khao                                                          # noqa: E402
import tin_tag                                                            # noqa: E402
from navconfig import TagWatch, ConfigError, ack_path, load_config                 # noqa: E402
from agvlink import flashlock                                             # noqa: E402 - G4
from agvlink import protocol                                              # noqa: E402

SEQ_MAX = 59999         # 60000..65535 dành cho $PING của agv-link
POSE_INFO_NAME = "pose_last.json"      # cạnh esp.sock; pi_map đọc (ctl_lotrinh)
POSE_INFO_KEEP = 8
TIN_TAG_NAME = tin_tag.TEP_TIN         # cạnh esp.sock: xếp loại tin cậy tag + đề xuất; AGV Map CHỈ ĐỌC
TIN_TAG_CHU_KY_S = 5.0                 # ghi lại nhiều nhất mỗi chừng này giây
SIZE_LA_MM = 168.5                     # cỡ giả định cho tag LẠ (chưa có trong bảng) – như khảo sát
IMG_EXT = (".png", ".jpg", ".jpeg", ".bmp")


class SourceError(Exception):
    pass


def sach(v):
    """NaN / inf -> None, set / numpy -> kiểu thường: JSON đọc được bằng mọi bộ phân tích."""
    if isinstance(v, dict):
        return {k: sach(x) for k, x in v.items()}
    if isinstance(v, (list, tuple, set, frozenset)):
        return [sach(x) for x in v]
    if isinstance(v, float):
        return v if math.isfinite(v) else None
    if isinstance(v, (np.integer, np.floating)):
        return sach(v.item())
    return v


def ghi_tin_tag(thu_muc, payload):
    """Ghi `tag_tin.json` cạnh esp.sock (nguyên tử). Lỗi đĩa KHÔNG được chặn định vị."""
    path = os.path.join(thu_muc, TIN_TAG_NAME)
    try:
        with open(path + ".tmp", "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False)
        os.replace(path + ".tmp", path)
    except OSError:
        pass


# --------------------------------------------------------------------------------------------- định vị
def tao_detector(cfg, nthreads):
    """Detector huỷ ĐÚNG thứ tự. `__del__` của pupil_apriltags giải phóng họ tag rồi mới huỷ detector, mà bước sau còn đọc họ tag:
    huỷ nhiều detector liền nhau thì segfault."""
    from pupil_apriltags import Detector

    class _Detector(Detector):
        def __del__(self):
            ptr, self.tag_detector_ptr = getattr(self, "tag_detector_ptr", None), None
            if ptr is None:
                return
            for ham, p in [("apriltag_detector", ptr)] + list(self.tag_families.items()):
                huy = getattr(self.libc, ham + "_destroy")
                huy.restype = None
                huy(p)

    return _Detector(families=cfg.family, nthreads=int(nthreads), quad_decimate=float(cfg.detector["quad_decimate"]))


class Localizer:
    """Khung hình -> pose xe. camera_matrix != None: bỏ qua npz (test ảnh tổng hợp đã khử méo)."""

    def __init__(self, cfg, camera_matrix=None):
        self.cfg = cfg
        self.size = tuple(cfg.image_size)
        self.map1 = self.map2 = None
        if camera_matrix is None:
            from cam_calib_loader import load_calibration
            # Nem CalibrationError neu sai do phan giai / chua DAT / chua duoc duyet
            cal = load_calibration(cfg.calibration_npz, size=self.size, undistorted=True, require_verified=True)
            self.K = cal.new_camera_matrix
            self.fov_deg = cal.fov_deg
            self.calib_id = cal.run_id
            # Cung phep remap voi Camtag (cam_apriltag_measure.py:148)
            self.map1, self.map2 = cv2.initUndistortRectifyMap(cal.K, cal.D, None, self.K, self.size, cv2.CV_16SC2)
        else:
            self.K = np.asarray(camera_matrix, dtype=np.float64)
            w, h = self.size
            self.fov_deg = (2 * math.degrees(math.atan(w / 2 / self.K[0, 0])),
                            2 * math.degrees(math.atan(h / 2 / self.K[1, 1])))
            self.calib_id = "test"
        self.detector = tao_detector(cfg, cfg.detector["nthreads"])
        self.unknown_ids = set()
        # Điểm tin cậy tag (2026-12-20): xếp loại trong lúc chạy; tag "nghi dời" bị LOẠI khỏi pose và khỏi POSE.
        self.theo = tin_tag.TheoDoiTag(cfg.tin_tag)
        self.la = tin_tag.GopTam(cfg.tin_tag)       # tâm tag LẠ / tag nghi dời, đo bằng pose đã được tag ĐẠT xác nhận

    def process_raw(self, img, prior=None, lenient=False):
        """Ảnh GỐC từ camera (xám hoặc BGR). Sai độ phân giải -> SourceError.
        lenient=True (chỉ check_pose.py dùng để thu thập trước khi hiệu chỉnh extrinsic): không để 'do_cao'
        (ước lượng độ cao tag trong hệ xe, phụ thuộc extrinsic đang sai) chặn việc ghi lại 4 góc pixel thô -
        xem process_undistorted / _solve_tag. Mặc định False: hành vi giống hệt trước đây."""
        h, w = img.shape[:2]
        if (w, h) != self.size:
            raise SourceError(f"khung hinh {w}x{h}, hieu chuan chi dung cho {self.size[0]}x{self.size[1]} "
                              "-> tu choi chay")
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if img.ndim == 3 else img
        return self.process_undistorted(cv2.remap(gray, self.map1, self.map2, cv2.INTER_LINEAR), prior, lenient)

    def _solve_tag(self, det, tag, prior, lenient=False):
        """-> dict quan sát 1 tag (đã có pose xe) hoặc dict có 'reject'."""
        f = self.cfg.filters
        o = {"id": tag.id, "margin": float(det.decision_margin), "hamming": int(det.hamming)}
        h = tag.size_m / 2
        objp = np.array([[-h, h, 0], [h, h, 0], [h, -h, 0], [-h, -h, 0]], dtype=np.float64)
        imgp = np.asarray(det.corners, dtype=np.float64).reshape(4, 1, 2)
        o["edge_px"], o["edge_side"] = edge_margin(imgp.reshape(4, 2), self.size)
        o["side_px"] = min_side_px(imgp.reshape(4, 2))
        o["goc_px"] = imgp.reshape(4, 2)            # chỉ pose tham khảo dùng (tham_khao.py)
        try:
            n, rvecs, tvecs, errs = cv2.solvePnPGeneric(objp, imgp, self.K, None, flags=cv2.SOLVEPNP_IPPE_SQUARE)
        except cv2.error:
            n = 0
        if not n or not all(np.all(np.isfinite(v)) for v in (*rvecs, *tvecs)):
            o["reject"] = "pnp"
            return o
        errs = np.asarray(errs, dtype=float).ravel()
        cands = []
        for rv, tv, er in zip(rvecs, tvecs, errs):
            t_c = np.asarray(tv, dtype=float).ravel()
            n_c = cv2.Rodrigues(rv)[0][:, 2]
            x, y, th, info = geo.robot_pose_from_tag(t_c, n_c, self.cfg.extrinsic, tag.x, tag.y, tag.yaw)
            # 4 góc trong hệ xe -> xếp lại theo TL, TR, BR, BL (không phụ thuộc thứ tự góc / chiều dán tag)
            P_b = (cv2.Rodrigues(rv)[0] @ objp.T).T @ self.cfg.extrinsic.R.T + info["p_b"]
            cands.append({"t_c": t_c, "n_c": geo.normal_towards_camera(n_c, t_c), "x": x, "y": y, "th": th,
                          "reproj": float(er), "dz": float(info["p_b"][2] - tag.z),
                          "order": geo.classify_corners(P_b, info["p_b"], info["n_b"])})
        # IPPE cho 2 nghiệm ĐỐI XỨNG (mặt tag nghiêng ±). Tự XẾP theo sai số chiếu lại: không dựa vào thứ tự
        # của solvePnPGeneric (OpenCV không cam kết đã xếp) – xếp sai thì chọn nghiệm gương, lệch cả trăm mm.
        cands.sort(key=lambda c: c["reproj"])
        best = cands[0]
        # khi sai số chiếu gần bằng nhau thì nghiệm chọn không chắc
        amb = len(cands) > 1 and cands[1]["reproj"] < max(2.0 * cands[0]["reproj"], 0.3)
        if amb and prior is not None:
            best = min(cands, key=lambda c: abs(geo.wrap_pi(c["th"] - prior[2])))
        o.update(best)
        o["amb"] = bool(amb)
        o["d"] = float(np.linalg.norm(best["t_c"]))
        o["view"] = geo.view_angle_deg(best["t_c"], best["n_c"])
        if det.hamming > f["max_hamming"]:
            o["reject"] = "hamming"
        elif o["margin"] < f["min_margin"]:
            o["reject"] = "margin"
        # Bộ lọc thô 1.7.0 (thay ngưỡng tin cậy). lenient (check_pose thu góc để hiệu chuẩn) giữ như cũ.
        elif not lenient and o["edge_px"] < f["min_border_px"]:
            o["reject"] = "cat_mep"
        elif not lenient and o["side_px"] < f["min_edge_px"]:
            o["reject"] = "nho"
        elif not lenient and o["d"] < f["min_dist_m"]:
            o["reject"] = "gan"
        elif o["reproj"] > f["max_reproj_px"]:
            o["reject"] = "reproj"
        elif o["d"] > (f["max_dist_per_size"] * tag.size_m if lenient else max_dist(f, tag.size_m)):
            o["reject"] = "xa"
        elif o["view"] > f["max_view_deg"]:
            o["reject"] = "nghieng"
        elif abs(o["dz"]) > f["max_dz_m"]:
            o["reject"] = "do_cao"
        elif o["order"] is None:
            o["reject"] = "xoay_45"         # cạnh tag phải nằm ngang / thẳng đứng
        else:
            o["uv"] = imgp.reshape(4, 2)[o["order"]]
            o["P_map"] = geo.tag_corners_map(tag.x, tag.y, tag.z, tag.yaw, tag.size_m)
        # lenient: 'do_cao' dung uoc luong p_b theo extrinsic hien tai - dang can hieu chinh nen co the sai;
        # van ghi lai goc pixel (khong doi 'reject' de con thay ly do trong log) khi da co thu tu goc hop le.
        if lenient and "uv" not in o and o.get("reject") == "do_cao" and o.get("order") is not None:
            o["uv"] = imgp.reshape(4, 2)[o["order"]]
            o["P_map"] = geo.tag_corners_map(tag.x, tag.y, tag.z, tag.yaw, tag.size_m)
        return o

    def process_undistorted(self, gray, prior=None, lenient=False):
        """Ảnh xám ĐÃ khử méo -> dict {tags, pose (x, y, th) | None, conf, spread}. prior = pose lần trước.
        lenient: xem process_raw."""
        dets = self.detector.detect(gray)
        obs = []
        la = []                                     # tag LẠ (không có trong bảng), hamming 0
        for det in dets:
            tag = self.cfg.tags.get(det.tag_id)
            if tag is None:
                if det.hamming == 0:
                    la.append(det)
                    if det.tag_id not in self.unknown_ids:
                        self.unknown_ids.add(det.tag_id)
                        print(f"  (tag id {det.tag_id} khong co trong cau hinh: chi do vi tri de de xuat)", flush=True)
                continue
            obs.append(self._solve_tag(det, tag, prior, lenient))
        used = [o for o in obs if "reject" not in o]
        f = self.cfg.filters
        if len(used) >= 3:       # bỏ tag lệch xa trung vị
            mx, my = np.median([o["x"] for o in used]), np.median([o["y"] for o in used])
            for o in used:
                if math.hypot(o["x"] - mx, o["y"] - my) * 1000 > f["tag_disagree_mm"]:
                    o["reject"] = "lech_nhom"
            used = [o for o in used if "reject" not in o]
        # --- ĐIỂM TIN CẬY TAG (2026-12-20): nạp chứng cứ của khung này, rồi LOẠI tag "nghi dời" khỏi pose
        # (và do đó khỏi POSE gửi xe); nếu có tag "đạt" thì CHỈ dùng tag đạt. Chưa tag nào được xếp loại ->
        # `used` y nguyên như trước, hành vi không đổi.
        if not lenient:
            self.theo.nap_khung([{"id": o["id"], "x": o["x"], "y": o["y"], "th": o["th"],
                                  "d": o["d"], "view": o["view"], "rms": o["reproj"]} for o in used])
        xl = self.theo.xep_loai()
        for o in used:
            if xl.get(o["id"], {}).get("loai") == "nghi_doi":
                o["reject"] = "nghi_doi"
        used = [o for o in used if "reject" not in o]
        dat = [o for o in used if xl.get(o["id"], {}).get("loai") == "dat"]
        if dat and len(dat) != len(used):
            for o in used:
                if o not in dat:
                    o["reject"] = "ngoai_chon"      # có tag ĐẠT rồi thì không trộn tag chưa rõ vào
            used = dat
        res = {"tags": obs, "pose": None, "conf": 0.0, "n_used": len(used), "rms": 0.0,
               "sig_mm": float("inf"), "sig_deg": float("inf"), "amb": False,
               "d_pitch_deg": 0.0, "d_roll_deg": 0.0,
               "chon": {"ids": [o["id"] for o in used], "loai_dung": "dat" if dat else "chua_ro",
                        "dat": sorted(i for i, t in xl.items() if t["loai"] == "dat"),
                        "nghi_doi": sorted(i for i, t in xl.items() if t["loai"] == "nghi_doi"),
                        "la": sorted({int(d.tag_id) for d in la})}}
        if not used:
            return res
        # Khởi tạo: trung bình trọng số pose từng tag (∝ cos(góc nhìn)/d², PLAN 3.5 bước 6)
        w = [math.cos(math.radians(o["view"])) / max(o["d"], 0.3) ** 2 * (0.5 if o["amb"] else 1.0) for o in used]
        x0, y0, th0, _ = geo.fuse_poses([(o["x"], o["y"], o["th"]) for o in used], w)
        # Tối ưu chung (x, y, yaw) trên mọi góc của mọi tag: xe phẳng + tag đứng -> chính xác hơn hẳn gộp từng tag
        P = np.concatenate([o["P_map"] for o in used])
        uv = np.concatenate([o["uv"] for o in used])
        ext = self.cfg.extrinsic
        # Δpitch / Δroll của extrinsic là ẩn phụ có ràng buộc mềm: pitch / roll lắp đặt còn sai số, coi chúng
        # chính xác thì toạ độ DỌC của góc tag bị hiểu thành KHOẢNG CÁCH (lỗi ID3 2026-11-22: 311 mm / 14,8°).
        tilt = {"tilt_prior_deg": f["tilt_prior_deg"], "sigma_px": f["corner_sigma_px"]}
        dtilt = {}
        pose, rms, JTJ = geo.refine_planar((x0, y0, th0), ext, self.K, P, uv, out=dtilt, **tilt)
        amb = False
        if len(used) == 1:              # 1 tag: thử thêm nghiệm gương (tag nghiêng +/-)
            t = self.cfg.tags[used[0]["id"]]
            dtilt2 = {}
            pose2, rms2, JTJ2 = geo.refine_planar(geo.mirror_hypothesis(pose, ext, t.x, t.y, t.yaw),
                                                  ext, self.K, P, uv, out=dtilt2, **tilt)
            differ = math.hypot(pose2[0] - pose[0], pose2[1] - pose[1]) > 0.02
            if differ and rms2 < max(1.5 * rms, f["corner_sigma_px"]) and rms < max(1.5 * rms2, f["corner_sigma_px"]):
                amb = True
                if prior is not None and (math.hypot(pose2[0] - prior[0], pose2[1] - prior[1]) <
                                          math.hypot(pose[0] - prior[0], pose[1] - prior[1])):
                    pose, rms, JTJ, dtilt = pose2, rms2, JTJ2, dtilt2
            elif rms2 < rms:
                pose, rms, JTJ, dtilt = pose2, rms2, JTJ2, dtilt2
        res["rms"] = rms
        if rms > f["joint_max_rms_px"]:             # các tag không khớp bản đồ (nhầm ID / toạ độ tag sai)
            for o in used:
                o["reject"] = "khong_khop"
                o["reject_rms"] = rms
                o["reject_rms_max"] = f["joint_max_rms_px"]
            res["n_used"] = 0
            return res
        # Độ bất định 1σ từ hình học: cov = σ_px² · (JᵀJ)⁻¹, σ_px = max(nhiễu góc giả định, rms thực)
        try:
            cov = max(f["corner_sigma_px"], rms) ** 2 * np.linalg.inv(JTJ)
            sig_mm = 1000 * math.sqrt(max(cov[0, 0] + cov[1, 1], 0.0))
            sig_deg = math.degrees(math.sqrt(max(cov[2, 2], 0.0)))
        except np.linalg.LinAlgError:
            sig_mm = sig_deg = float("inf")
        conf = 1.0 / (1.0 + (sig_mm / f["conf_ref_mm"]) ** 2 + (sig_deg / f["conf_ref_deg"]) ** 2)
        if amb:
            conf *= 0.5
        if not self.cfg.in_walls(pose[0], pose[1], tol=0.10):      # pose ngoài tường: nhầm ID / toạ độ tag sai
            for o in used:
                o["reject"] = "ngoai_tuong"
            res["n_used"] = 0
            return res
        res.update(pose=pose, conf=conf, sig_mm=sig_mm, sig_deg=sig_deg, amb=amb,
                   d_pitch_deg=dtilt.get("d_pitch_deg", 0.0), d_roll_deg=dtilt.get("d_roll_deg", 0.0))
        if dat and not lenient:
            # Pose này do >= 1 tag ĐẠT dựng nên -> dùng làm mốc đo tâm tag LẠ / tag NGHI DỜI (mục 3, 4).
            self._do_tag_khac(pose, la, obs, xl, [o["id"] for o in dat])
        return res

    def _pnp_la(self, det, size_m):
        """PnP một tag LẠ (cỡ giả định) -> (t_c, n_c) hoặc None. Cùng mô hình / thứ tự điểm với `_solve_tag`."""
        h = size_m / 2
        objp = np.array([[-h, h, 0], [h, h, 0], [h, -h, 0], [-h, -h, 0]], dtype=np.float64)
        imgp = np.asarray(det.corners, dtype=np.float64).reshape(4, 1, 2)
        try:
            n, rvecs, tvecs, errs = cv2.solvePnPGeneric(objp, imgp, self.K, None, flags=cv2.SOLVEPNP_IPPE_SQUARE)
        except cv2.error:
            return None
        if not n:
            return None
        k = int(np.argmin(np.asarray(errs, dtype=float).ravel()))
        t_c = np.asarray(tvecs[k], dtype=float).ravel()
        n_c = cv2.Rodrigues(rvecs[k])[0][:, 2]
        if not (np.all(np.isfinite(t_c)) and np.all(np.isfinite(n_c))):
            return None
        return t_c, geo.normal_towards_camera(n_c, t_c)

    def _do_tag_khac(self, pose, la, obs, xl, moc_ids):
        """Tâm tag LẠ và tag NGHI DỜI trên bản đồ, đo từ `pose` (đã được tag đạt xác nhận)."""
        ds = [(int(d.tag_id), self._pnp_la(d, SIZE_LA_MM / 1000.0), SIZE_LA_MM) for d in la]
        for o in obs:
            if xl.get(o["id"], {}).get("loai") == "nghi_doi" and "t_c" in o:
                t = self.cfg.tags.get(o["id"])
                ds.append((o["id"], (o["t_c"], o["n_c"]), 1000.0 * t.size_m if t else SIZE_LA_MM))
        for tid, pnp, size_mm in ds:
            if pnp is None:
                continue
            x, y, z, yaw, _ = geo.tam_tag_ban_do(pose, self.cfg.extrinsic, pnp[0], pnp[1])
            self.la.nap(tid, x, y, z, yaw, size_mm=size_mm, xac_nhan=moc_ids)

    def tin_tag_payload(self):
        """Trạng thái tin cậy + đề xuất, dạng JSON cho AGV Map (CHỈ ĐỌC phía web)."""
        return sach({"t": round(time.time(), 1), "tom_tat": self.theo.tom_tat(),
                     "de_xuat": self.la.de_xuat(self.cfg.room_mm(), self.cfg.tags)})


class PoseGate:
    """Cổng ngoại lai so với lần chấp nhận trước; nới theo thời gian trôi qua. Nhảy xa nhưng >= N khung liên
    tiếp cùng nhất quán -> chấp nhận (xe bị nhấc / trượt)."""

    def __init__(self, f):
        self.f = f
        self.last = None        # (t, x, y, th)
        self.pending = []

    def _near(self, a, b, dt):
        lim_mm = self.f["gate_mm"] + self.f["gate_speed_mm_s"] * dt
        lim_deg = self.f["gate_deg"] + self.f["gate_rate_deg_s"] * dt
        return (math.hypot(a[0] - b[0], a[1] - b[1]) * 1000 <= lim_mm and
                abs(math.degrees(geo.wrap_pi(a[2] - b[2]))) <= lim_deg)

    def check(self, pose, t):
        """-> (chấp_nhận, lý_do)."""
        if self.last is None or self._near(pose, self.last[1:], t - self.last[0]):
            self.last, self.pending = (t, *pose), []
            return True, "OK"
        if self.pending and not self._near(pose, self.pending[-1][1:], t - self.pending[-1][0]):
            self.pending = []
        self.pending.append((t, *pose))
        if len(self.pending) >= int(self.f["gate_accept_after"]):
            self.last, self.pending = (t, *pose), []
            return True, "OK_NHAY"
        return False, f"NGOAI_LAI({len(self.pending)}/{self.f['gate_accept_after']})"

    def reset(self):
        """Quên lần chấp nhận trước: sau một quãng KHÔNG dò (tạm ngưng vì không gửi được POSE) xe có thể đã đi xa hơn
        mức cổng nới theo thời gian cho phép -> khung đầu sau đó không được bị NGOAI_LAI oan."""
        self.last, self.pending = None, []


class TamNgung:
    """Máy trạng thái "tạm ngưng dò" của main() khi --send mà send() chắc chắn từ chối (không $ODO mới / xe đang
    chạy / chưa nối được esp.sock). Mỗi vòng: buoc(lý_do, now) -> (việc, thông_báo, dò_lại).
    việc: "do" (dò bình thường) | "bo" (bỏ vòng, không tải ảnh) | "giu_am" (chỉ đọc 1 khung cho camlive khỏi tắt
    camera vì không có client, KHÔNG dò). thông_báo chỉ khác rỗng lúc ĐỔI trạng thái."""

    def __init__(self, chu_ky_s):
        self.chu_ky = float(chu_ky_s)
        self.dang = False
        self.t_am = 0.0

    def buoc(self, ly_do, now):
        if not ly_do:
            if self.dang:
                self.dang = False
                return "do", "DO LAI (xe dung yen, co $ODO, noi duoc esp.sock)", True
            return "do", "", False
        tb = ""
        if not self.dang:
            self.dang, self.t_am = True, now
            tb = f"TAM NGUNG DO: {ly_do} (giu am 1 khung / {self.chu_ky:g} s)"
        if now - self.t_am >= self.chu_ky:
            self.t_am = now
            return "giu_am", tb, False
        return "bo", tb, False


# --------------------------------------------------------------------------------------------- nguồn ảnh
class CamliveSource:
    """Đọc /snapshot.jpg của dịch vụ camlive. Không mở /dev/video, không bật / tắt / đổi cấu hình camlive."""

    def __init__(self, base_url, size):
        self.base = base_url.rstrip("/")
        self.size = tuple(size)
        self.last_hash = None

    def _get(self, path, timeout=3.0):
        with urllib.request.urlopen(self.base + path, timeout=timeout) as r:
            return r.read()

    def _status(self):
        try:
            return json.loads(self._get("/api/status"))
        except (OSError, ValueError) as e:
            raise SourceError(f"khong goi duoc camlive tai {self.base} ({e}). Dich vu camlive co dang chay khong?")

    def _warmup(self, timeout=12.0):
        """camlive ban moi tu bat camera khi co client goi /snapshot.jpg -> goi thu roi cho 'streaming'.

        Ban camlive cu chi tra 503 va giu trang thai 'idle': khi do ham nay chi mat vai giay roi tra ve
        trang thai cu, nguoi dung van nhan dung thong bao 'bam BAT camera'."""
        t0 = time.monotonic()
        while time.monotonic() - t0 < timeout:
            try:
                self._get("/snapshot.jpg", timeout=min(6.0, timeout))
            except OSError:
                pass
            st = self._status()
            if st.get("stream") == "streaming":
                return st
            if st.get("stream") == "idle" and not st.get("client_autostart", False):
                return st                       # camlive cu / da tat tu bat: khong cho them
            time.sleep(0.5)
        return self._status()

    def check(self):
        st = self._status()
        w, h = st.get("width"), st.get("height")
        if (w, h) != self.size:
            raise SourceError(f"camlive dang o {w}x{h}, hieu chuan chi dung cho {self.size[0]}x{self.size[1]}. "
                              f"Mo {self.base}/ chon do phan giai {self.size[0]}x{self.size[1]} roi chay lai.")
        if st.get("stream") != "streaming":
            st = self._warmup()                 # camlive moi: tu bat camera theo yeu cau client
        if st.get("stream") != "streaming":
            raise SourceError(f"camlive chua phat camera (trang thai '{st.get('stream')}'). "
                              f"Mo {self.base}/ bam BAT camera roi chay lai.")

    def read(self):
        """-> (ảnh xám gốc, nhãn) hoặc (None, lý do)."""
        try:
            raw = self._get("/snapshot.jpg")
        except urllib.error.HTTPError as e:
            return None, f"camlive HTTP {e.code}"
        except OSError as e:
            return None, f"camlive loi: {e}"
        hsh = hash(raw)
        if hsh == self.last_hash:
            return None, "khung trung"
        self.last_hash = hsh
        img = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_GRAYSCALE)
        if img is None:
            return None, "JPEG hong"
        return img, "camlive"


class ImageSource:
    """Ảnh tĩnh: 1 file hoặc 1 thư mục (xếp theo tên). Ảnh phải là ảnh GỐC 640x480 (chưa khử méo)."""

    def __init__(self, path, loop=False):
        path = os.path.expanduser(path)
        if os.path.isdir(path):
            self.files = sorted(f for f in glob.glob(os.path.join(path, "*")) if f.lower().endswith(IMG_EXT))
        else:
            self.files = [path]
        if not self.files or not os.path.isfile(self.files[0]):
            raise SourceError(f"khong co anh nao o {path}")
        self.loop, self.i = loop, 0

    def check(self):
        pass

    def read(self):
        if self.i >= len(self.files):
            if not self.loop:
                raise StopIteration
            self.i = 0
        fn = self.files[self.i]
        self.i += 1
        img = cv2.imread(fn, cv2.IMREAD_GRAYSCALE)
        if img is None:
            return None, f"khong doc duoc {os.path.basename(fn)}"
        return img, os.path.basename(fn)


# --------------------------------------------------------------------------------------------- gửi POSE
def pose_frame(seq, x_m, y_m, th_rad):
    """Khung $POSE,seq,x_mm,y_mm,theta_mrad*CS (PLAN 3.2 / 3.3) – tạo bằng agvlink.protocol.build."""
    return protocol.build("POSE", int(seq), int(round(x_m * 1000)), int(round(y_m * 1000)),
                          int(round(geo.wrap_pi(th_rad) * 1000)))


class PoseSender:
    """Gửi POSE qua ~/agv_link/esp.sock (không mở cổng serial). Nghe $ODO (đứng yên?) và $ACK/$NAK.

    `reader=False`: KHÔNG chạy luồng đọc, nên KHÔNG nối socket nào – dành cho TEST (test không bao giờ được
    nối `~/agv_link/esp.sock` thật; hàng rào ở `tests/nohw.py`). Chương trình thật luôn để `reader=True`."""

    def __init__(self, cfg_send, still_check=True, reader=True, on_room=None):
        self.on_room = on_room                          # hàm(mã, x_min, x_max, y_min, y_max) mm: phòng xe báo
        self.c = cfg_send
        self.path = os.path.expanduser(cfg_send["sock"])
        self.still_check = still_check
        self.sock = None
        self.seq = int(time.time()) % (SEQ_MAX + 1)     # tránh trùng 8 cặp (seq, lệnh) ESP đang nhớ
        self.last_send = 0.0
        self.recent = []                                # thông tin vài POSE gần nhất (pose_last.json)
        self.odo = None                                 # (t_pi, v_mm_s, w_mrad_s)
        self.replies = {}                               # seq -> "ACK" | "NAK,<mã>"
        self.lock = threading.Lock()
        self.stop = threading.Event()
        self.thread = None
        if reader:
            self.thread = threading.Thread(target=self._reader, daemon=True)
            self.thread.start()

    def _connect(self):
        # G4 (2026-11-28): đang nạp firmware thì CHỜ - không mở socket, không gửi POSE nào.
        flashlock.cho_het_nap(logf=lambda m: print("[pose] %s" % m, file=sys.stderr))
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.settimeout(0.5)
        s.connect(self.path)
        return s

    def _reader(self):
        buf = b""
        while not self.stop.is_set():
            if self.sock is None:
                try:
                    self.sock = self._connect()
                    buf = b""
                except OSError:
                    time.sleep(1.0)
                    continue
            try:
                data = self.sock.recv(4096)
            except socket.timeout:
                continue
            except OSError:
                data = b""
            if not data:                                # agv-link dừng (vd đang nạp code) -> nối lại
                self._drop()
                time.sleep(1.0)
                continue
            buf += data
            *lines, buf = buf.split(b"\n")
            buf = buf[-protocol.MAX_FRAME * 4:]
            for ln in lines:
                self._khung(ln)

    def _khung(self, ln):
        st, fl = protocol.parse(ln)
        if st != protocol.OK:
            return
        try:
            if fl[0] == "ODO" and len(fl) >= 7:
                self.odo = (time.monotonic(), int(fl[5]), int(fl[6]))
            elif fl[0] in ("ACK", "NAK") and len(fl) >= 3 and fl[2] == "POSE":
                with self.lock:
                    self.replies[int(fl[1])] = fl[0] + ("," + fl[3] if fl[0] == "NAK" and len(fl) > 3 else "")
            elif self.on_room and fl[0] == "EVT" and len(fl) >= 10 and fl[2] == "ROOM":
                self.on_room(fl[4], int(fl[5]), int(fl[6]), int(fl[7]), int(fl[8]))
        except ValueError:
            pass

    def _drop(self):
        s, self.sock = self.sock, None
        if s is not None:
            try:
                s.close()
            except OSError:
                pass

    def _ghi_thong_tin(self, seq, conf, tags, pose, chon=None):
        """Id tag / tin cậy / khoảng cách của POSE sắp gửi -> pose_last.json CẠNH esp.sock, cho pi_map ghép với
        $ACK theo seq (CSV lộ trình). Ghi nguyên tử, TRƯỚC khi gửi. Lỗi đĩa không được chặn việc gửi."""
        self.recent = (self.recent + [{"seq": seq, "t": round(time.time(), 3), "conf": round(float(conf), 3),
                                       "x_mm": int(round(pose[0] * 1000)), "y_mm": int(round(pose[1] * 1000)),
                                       "yaw_deg": round(math.degrees(geo.wrap_pi(pose[2])), 1),
                                       "tags": [[int(i), round(float(d), 3)] for i, d in tags],
                                       # tag nào dựng nên pose này + xếp loại tin cậy (2026-12-20): nút
                                       # "Lấy từ camera" của AGV Map ghi rõ đã dùng tag nào.
                                       "chon": chon or {}}])[-POSE_INFO_KEEP:]
        path = os.path.join(os.path.dirname(self.path), POSE_INFO_NAME)
        try:
            with open(path + ".tmp", "w", encoding="utf-8") as fh:
                json.dump({"pose": self.recent}, fh)
            os.replace(path + ".tmp", path)
        except OSError:
            pass

    def ly_do_khong_gui(self, now=None):
        """-> "" nếu LÚC NÀY send() không bị từ chối vì xe / liên kết, ngược lại là lý do. Chỉ xét $ODO mới (< 1 s),
        xe đứng yên (khi still_check) và có socket; KHÔNG xét max_hz. main() dùng để khỏi dò tag phí công (18/12/2026)."""
        now = time.monotonic() if now is None else now
        if self.still_check:
            o = self.odo
            if o is None or now - o[0] > 1.0:
                return "chua co $ODO de biet xe dung yen; --no-still-check de bo qua"
            if abs(o[1]) >= self.c["still_v_mm_s"] or abs(o[2]) >= self.c["still_w_mrad_s"]:
                return "xe dang chay"
        if self.sock is None:
            return "chua noi duoc esp.sock – agv-link co chay khong?"
        return ""

    def send(self, x, y, th, conf, tags=(), chon=None):
        """-> chuỗi kết quả để in. Giới hạn tần số, chỉ gửi khi (giai đoạn 1) xe gần đứng yên. Từ 1.7.0 KHÔNG còn
        ngưỡng tin cậy: `conf` và `tags` [(id, khoảng cách m)] chỉ để ghi lại."""
        now = time.monotonic()
        if now - self.last_send < 1.0 / float(self.c["max_hz"]):
            return ""
        ly_do = self.ly_do_khong_gui(now)
        if ly_do:
            return f"KHONG GUI ({ly_do})"
        self.seq = (self.seq + 1) % (SEQ_MAX + 1)
        frame = pose_frame(self.seq, x, y, th)
        self._ghi_thong_tin(self.seq, conf, tags, (x, y, th), chon)
        self.last_send = now
        reply = None
        for _ in range(2):                              # PLAN 3.2: gửi lại sau 100 ms nếu không có trả lời
            try:
                self.sock.sendall(frame)
            except (OSError, AttributeError):
                self._drop()
                return "GUI LOI (mat ket noi esp.sock)"
            t_end = time.monotonic() + 0.1
            while time.monotonic() < t_end and reply is None:
                with self.lock:
                    reply = self.replies.pop(self.seq, None)
                if reply is None:
                    time.sleep(0.005)
            if reply is not None:
                break
        with self.lock:
            self.replies.clear()
        return f"GUI {frame.decode().strip()} -> {reply or 'KHONG TRA LOI'}"

    def close(self):
        self.stop.set()
        self._drop()


# --------------------------------------------------------------------------------------------- RAM
def mem_mb():
    """(RSS tiến trình, RAM còn dùng được của hệ thống) theo MB."""
    rss = avail = 0.0
    try:
        with open("/proc/self/status") as fh:
            for ln in fh:
                if ln.startswith("VmRSS:"):
                    rss = int(ln.split()[1]) / 1024
        with open("/proc/meminfo") as fh:
            for ln in fh:
                if ln.startswith("MemAvailable:"):
                    avail = int(ln.split()[1]) / 1024
    except OSError:
        pass
    return rss, avail


# --------------------------------------------------------------------------------------------- bộ lọc thô
def min_side_px(uv):
    """Cạnh NGẮN nhất (px) của tứ giác tag."""
    return float(min(np.linalg.norm(uv[k] - uv[k - 1]) for k in range(4)))


def max_dist(f, size_m):
    """Khoảng cách xa nhất còn dùng: max_dist_m, và không quá hệ số cũ × cạnh tag."""
    return min(f["max_dist_m"], f["max_dist_per_size"] * size_m)


# --------------------------------------------------------------------------------------------- mép khung
SIDES = ("TRAI", "PHAI", "TREN", "DUOI")
EDGE_MARK_PX = 20      # fmt_tags đánh dấu '!' (ngưỡng cảnh báo thật lấy từ filters.edge_warn_px)


def edge_margin(uv, size):
    """4 góc tag (px) -> (khoảng cách nhỏ nhất tới mép khung, tên mép gần nhất)."""
    w, h = size
    d = [float(uv[:, 0].min()), float(w - 1 - uv[:, 0].max()), float(uv[:, 1].min()), float(h - 1 - uv[:, 1].max())]
    k = int(np.argmin(d))
    return d[k], SIDES[k]


class EdgeWatch:
    """Cảnh báo tag sắp / vừa ra khỏi khung. Tag dán cao hơn camera 213–260 mm nên khi xe tới gần tường
    (camera ngửa 15°: cách tường dưới ~0,58 m) tag trượt lên mép TRÊN rồi mất – giới hạn hình học, không phải lỗi."""

    def __init__(self, warn_px):
        self.warn_px = float(warn_px)
        self.prev = {}          # id -> mép, các tag sát mép ở khung trước

    def update(self, res):
        """-> chuỗi cảnh báo ('' nếu không có)."""
        seen = {o["id"] for o in res["tags"]}
        near = {o["id"]: (o["edge_px"], o["edge_side"]) for o in res["tags"]
                if "reject" not in o and o["edge_px"] < self.warn_px}
        msgs = [f"tag {i} sat mep {sd} ({px:.0f} px)" for i, (px, sd) in sorted(near.items())]
        lost = [f"MAT tag {i} qua mep {sd}" for i, sd in sorted(self.prev.items()) if i not in seen]
        self.prev = {i: sd for i, (_, sd) in near.items()}
        if not msgs and not lost:
            return ""
        hint = " – xe qua gan tuong?" if any("TREN" in m for m in msgs + lost) else ""
        if res["n_used"] - len(near) <= 0:
            hint += " KHONG con tag du phong"
        return "CANH BAO: " + "; ".join(lost + msgs) + hint


# --------------------------------------------------------------------------------------------- in
def fmt_tags(tags):
    """Mỗi tag: ID:khoảng cách camera–tag/góc nhìn lệch pháp tuyến; '!' = sát mép khung, '(?)' = nghiệm mơ hồ."""
    out = []
    for o in sorted(tags, key=lambda o: o["id"]):
        if "d" in o:
            s = f"ID{o['id']}:{o['d']:.2f}m/{o['view']:.0f}°"
        else:
            s = f"ID{o['id']}"
        if "reject" in o:
            if "reject_rms" in o:
                s += f"(bo:{o['reject']} rms={o['reject_rms']:.2f}>{o['reject_rms_max']:.1f}px)"
            else:
                s += f"(bo:{o['reject']})"
        elif o.get("amb"):
            s += "(?)"
        if "reject" not in o and o.get("edge_px", 1e9) < EDGE_MARK_PX:
            s += "!"
        out.append(s)
    return " ".join(out) or "-"


def fmt_chon(c):
    """Xếp loại tin cậy tag, dạng ngắn cho một dòng log."""
    if not c:
        return ""
    p = []
    if c.get("dat"):
        p.append("dat " + ",".join(str(i) for i in c["dat"]))
    if c.get("nghi_doi"):
        p.append("LOAI(nghi doi) " + ",".join(str(i) for i in c["nghi_doi"]))
    if c.get("la"):
        p.append("la " + ",".join(str(i) for i in c["la"]))
    return (" {" + "; ".join(p) + "}") if p else ""


def fmt_result(res):
    s = f"tag {res['n_used']}/{len(res['tags'])} [{fmt_tags(res['tags'])}]{fmt_chon(res.get('chon'))}"
    if res["pose"] is None:
        return s + "  pose --"
    x, y, th = res["pose"]
    # Δnghieng = Δpitch / Δroll extrinsic mà tối ưu chung tự bù trong khung này (sai số lắp đặt). Lớn liên tục
    # (> ~1,5°) là dấu hiệu nên hiệu chuẩn lại extrinsic bằng check_pose.py --fit, KHÔNG phải lỗi khung ảnh.
    dt = ""
    if abs(res.get("d_pitch_deg", 0.0)) + abs(res.get("d_roll_deg", 0.0)) >= 0.05:
        dt = f" Δnghieng {res['d_pitch_deg']:+.1f}/{res['d_roll_deg']:+.1f}°"
    return s + (f"  x={x:+.3f} y={y:+.3f} m yaw={math.degrees(th):+.1f}°  tin_cay={res['conf']:.2f} "
                f"(±{res['sig_mm']:.0f} mm ±{res['sig_deg']:.1f}° rms {res['rms']:.2f} px{dt}"
                f"{' MO_HO' if res['amb'] else ''})")


# Quét tag khi xe dừng (yêu cầu GVHD, bản 2.1.0): pi_map/tag_predict.py gọi hàm này để thử từng hướng xe.
def danh_gia_tag(cfg, K, robot, t):
    """Một tag ở tư thế xe `robot` -> (trạng thái, 4 góc 3D hoặc None). MỘT chỗ duy nhất định nghĩa "thấy trọn"
    (predict dùng đúng hàm này; hộp SCAN của AGV Map dùng để tô màu tag, không có thuật toán thứ hai).
    Trạng thái: "tron" (lọt khung + qua mọi bộ lọc) · "khuat" · "sau" (sau lưng camera / quay lưng) · "xa" (ngoài dải
    khoảng cách) · "goc" (nhìn quá xiên) · "mot_phan" (một phần ngoài khung, sát mép, hoặc quá nhỏ)."""
    f, ext = cfg.filters, cfg.extrinsic
    w, h = cfg.image_size
    c, s = math.cos(robot[2]), math.sin(robot[2])
    cam = (robot[0] + c * ext.t[0] - s * ext.t[1], robot[1] + s * ext.t[0] + c * ext.t[1])
    if cfg.view_blocked(cam[0], cam[1], t.x, t.y):
        return "khuat", None
    t_c, n_c = geo.observe_tag(robot, ext, (t.x, t.y, t.z), t.yaw)
    if t_c[2] <= 0.05 or float(n_c @ t_c) >= 0:
        return "sau", None
    if not f["min_dist_m"] <= np.linalg.norm(t_c) <= max_dist(f, t.size_m):
        return "xa", None
    if geo.view_angle_deg(t_c, n_c) > f["max_view_deg"]:
        return "goc", None
    C = geo.tag_corners_map(t.x, t.y, t.z, t.yaw, t.size_m)
    uv, z = geo.project_points(robot, ext, K, C)
    m = 8                                           # lề: detector cần viền trắng quanh tag
    if (np.all(z > 0.05) and np.all((uv[:, 0] > m) & (uv[:, 0] < w - m) & (uv[:, 1] > m) & (uv[:, 1] < h - m))
            and min_side_px(uv) >= f["min_edge_px"]):
        return "tron", C
    return "mot_phan", None


def predict(cfg, K, robot):
    """Dự đoán hình học: xe ở robot -> (ID các tag lọt trọn khung + qua bộ lọc, σ_mm, σ_độ).
    Che khuất: chỉ xét các vật cản trong map.view_blockers (tia camera -> tâm tag trên mặt sàn)."""
    f, ext = cfg.filters, cfg.extrinsic
    P, ids = [], []
    for t in cfg.tags.values():
        tt, C = danh_gia_tag(cfg, K, robot, t)
        if tt == "tron":
            P.append(C)
            ids.append(t.id)
    if not P:
        return ids, float("inf"), float("inf")
    P = np.concatenate(P)
    _, _, JTJ = geo.refine_planar(robot, ext, K, P, geo.project_points(robot, ext, K, P)[0], iters=0,
                                  tilt_prior_deg=f["tilt_prior_deg"], sigma_px=f["corner_sigma_px"])
    try:
        cov = f["corner_sigma_px"] ** 2 * np.linalg.inv(JTJ)
    except np.linalg.LinAlgError:
        return ids, float("inf"), float("inf")
    return ids, 1000 * math.sqrt(cov[0, 0] + cov[1, 1]), math.degrees(math.sqrt(cov[2, 2]))


def predict_points(cfg, K, text):
    """--predict: in tag dự đoán thấy được tại từng tư thế 'x_m,y_m,yaw_deg; ...'."""
    f = cfg.filters
    for part in (p for p in text.split(";") if p.strip()):
        x, y, yaw = (float(v) for v in part.replace(",", " ").split())
        ids, sm, sd = predict(cfg, K, (x, y, math.radians(yaw)))
        where = "" if cfg.in_walls(x, y) and not cfg.in_obstacle(x, y) else "  (NGOAI tuong / trong vat can)"
        if not ids:
            print(f"  ({x:+.2f}, {y:+.2f}, {yaw:+.0f}°): KHONG thay tag nao{where}")
        else:
            ok = sm <= f["conf_ref_mm"] and sd <= f["conf_ref_deg"]
            print(f"  ({x:+.2f}, {y:+.2f}, {yaw:+.0f}°): tag {ids}  du doan ±{sm:.0f} mm ±{sd:.1f}°  "
                  f"{'DU tin cay' if ok else 'YEU (1 tag xa / nhin chinh dien)'}{where}")


def coverage(cfg, K):
    """Bảng độ phủ theo vị trí (lưới 0,5 m) cho 8 hướng xe: số tag thấy; '*' = dự đoán 1σ đạt 30 mm / 2°;
    '--' = ô nằm trong vật cản / ngoài tường."""
    f = cfg.filters
    print("Moi o: so tag nhin thay; '*' = du doan 1σ <= %.0f mm va <= %.0f° (nhieu goc %.1f px). "
          "Hang: x = +1,0 (tren) .. -1,0; cot: y = +1,0 (trai) .. -1,0." % (f["conf_ref_mm"], f["conf_ref_deg"],
                                                                         f["corner_sigma_px"]))
    grid = [1.0, 0.5, 0.0, -0.5, -1.0]
    total = seen = good = 0
    for yaw_deg in (0, 45, 90, 135, 180, -135, -90, -45):
        print(f"  yaw = {yaw_deg:+4d}°")
        for x in grid:
            row = []
            for y in grid:
                if not cfg.in_walls(x, y) or cfg.in_obstacle(x, y):
                    row.append("--")
                    continue
                ids, sm, sd = predict(cfg, K, (x, y, math.radians(yaw_deg)))
                n = len(ids)
                ok = sm <= f["conf_ref_mm"] and sd <= f["conf_ref_deg"]
                row.append(f"{n}{'*' if ok else ' '}")
                total += 1
                seen += n > 0
                good += ok
            print("     " + " ".join(row))
    print(f"Tu the thay >= 1 tag: {seen}/{total} ({100 * seen / total:.0f} %); "
          f"du doan dat tieu chi: {good}/{total} ({100 * good / total:.0f} %)")


def grid_table(cfg, K):
    """--grid: mỗi ô lưới (tâm ô) × 4 hướng 0/90/180/270° -> số tag thấy ('*' = dự đoán 1σ đạt tiêu chí);
    liệt kê ô/hướng 0 tag; đề xuất hướng đặt xe (quét 15°) cho từng ô."""
    f = cfg.filters
    nx, ny = cfg.grid_shape()
    cells = [(i, j) for i in range(nx) for j in range(ny) if cfg.cell_usable(i, j)]

    def ok(sm, sd):
        return sm <= f["conf_ref_mm"] and sd <= f["conf_ref_deg"]

    def show(title, cell_txt):
        print(title)
        print("    i\\j " + " ".join(f"{j:<4d}" for j in range(ny - 1, -1, -1)))
        for i in range(nx - 1, -1, -1):
            print(f"    {i:>3d} " + " ".join(f"{cell_txt(i, j) if (i, j) in cells else '.':<4s}"
                                             for j in range(ny - 1, -1, -1)))

    print(f"Luoi {nx} x {ny} o {cfg.map['cell']:.2f} m, {len(cells)} o xe dung duoc ('.' = ngoai tuong / le / vat can). "
          f"Hang i: x tang len tren; cot j: y tang sang trai. Tam o: x = {cfg.map['x'][0]:+.3f} + (i+0,5)*{cfg.map['cell']}, "
          f"y tuong tu. So = so tag thay; '*' = du doan 1σ <= {f['conf_ref_mm']:.0f} mm, {f['conf_ref_deg']:.0f}°. "
          f"Vat can che tam nhin: {cfg.map['view_blockers'] or 'khong xet'}.")
    zero = {}
    for yaw in (0, 90, 180, 270):
        tab = {}
        for i, j in cells:
            ids, sm, sd = predict(cfg, K, (*cfg.cell_center(i, j), math.radians(yaw)))
            tab[(i, j)] = f"{len(ids)}{'*' if ok(sm, sd) else ' '}"
            if not ids:
                zero.setdefault((i, j), []).append(yaw)
        n0 = sum(v[0] == "0" for v in tab.values())
        show(f"  yaw = {yaw}°  (0 tag: {n0}/{len(cells)} o)", lambda i, j: tab[(i, j)])
    # đề xuất: quét 15°, ưu tiên hướng đạt tiêu chí có σ_mm nhỏ nhất; không có thì hướng thấy nhiều tag nhất
    best = {}
    for i, j in cells:
        cand = []
        for yaw in range(0, 360, 15):
            ids, sm, sd = predict(cfg, K, (*cfg.cell_center(i, j), math.radians(yaw)))
            if ids:
                cand.append((not ok(sm, sd), sm if math.isfinite(sm) else 1e9, yaw, len(ids)))
        best[(i, j)] = min(cand) if cand else None
    show("  Huong de xuat khi can dinh vi (do, quet 15°; '!' = thay tag nhung KHONG dat tieu chi; 'x' = khong huong nao thay tag)",
         lambda i, j: "x" if best[(i, j)] is None else f"{best[(i, j)][2]}{'!' if best[(i, j)][0] else ''}")
    blind = sorted(c for c, v in zero.items() if len(v) == 4)
    print(f"  O 0 tag o CA 4 huong chinh: {len(blind)}/{len(cells)}: " + (" ".join(f"({i},{j})" for i, j in blind) or "-"))
    print(f"  O khong huong nao (quet 15°) thay tag: " +
          (" ".join(f"({i},{j})" for (i, j), b in sorted(best.items()) if b is None) or "-") +
          f"; o co huong DAT tieu chi: {sum(b is not None and not b[0] for b in best.values())}/{len(cells)}")


# --------------------------------------------------------------------------------------------- main
def main():
    ap = make_parser(
        "localize.py", "Dinh vi AprilTag -> lenh POSE (mac dinh chi in, khong gui)",
        dung=["python3 pi_nav/localize.py [tuy chon]"],
        vi_du=[("... --fps 5", "5 khung moi giay"),
               ("... --images data/anh", "chay tren anh tinh 640x480 thay cho camlive")],
        luu_y=["Mac dinh --dry: chi in. Chi gui POSE qua esp.sock khi co --send."],
        xem_them=["check_pose.py --help", "pi_nav/README.md"])
    ap.add_argument("--config", help="mac dinh pi_nav/config/apriltag.yaml")
    ap.add_argument("--images", help="anh tinh: 1 file hoac 1 thu muc anh GOC 640x480 (thay cho camlive)")
    ap.add_argument("--loop", action="store_true", help="lap lai thu muc anh")
    ap.add_argument("--fps", type=float, help="1..10 (mac dinh theo cau hinh)")
    ap.add_argument("--frames", type=int, default=0, help="dung sau N khung (0 = chay mai)")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--dry", action="store_true", help="chi in khung POSE, khong gui (MAC DINH)")
    g.add_argument("--send", action="store_true", help="gui POSE that qua esp.sock")
    ap.add_argument("--no-still-check", action="store_true",
                    help="voi --send: gui ca khi khong co $ODO / xe dang chay")
    ap.add_argument("--coverage", action="store_true", help="in bang do phu tag roi thoat")
    ap.add_argument("--grid", action="store_true", help="bang so tag thay duoc theo o luoi x 4 huong roi thoat")
    ap.add_argument("--blockers", metavar="IDX", help='voi --grid/--coverage/--predict: chi so vat can che tam nhin, '
                    'vd "0" (ghi de map.view_blockers)')
    ap.add_argument("--predict", metavar="POINTS", help='du doan tag thay duoc tai "x,y,yaw_deg; ..." roi thoat')
    a = ap.parse_args()

    try:
        cfg = load_config(a.config)
    except ConfigError as e:
        print("LOI cau hinh:\n  - " + "\n  - ".join(e.problems))
        return 2
    try:
        loc = Localizer(cfg)
    except Exception as e:                      # CalibrationError: không chạy với thông số rác
        print(f"LOI hieu chuan: {e}")
        return 2
    if a.blockers is not None:
        try:
            cfg.map["view_blockers"] = [int(v) for v in a.blockers.replace(",", " ").split()]
            if any(not 0 <= k < len(cfg.map["obstacles"]) for k in cfg.map["view_blockers"]):
                raise ValueError
        except ValueError:
            print("LOI: --blockers phai la chi so vat can hop le (0 = vat can 1)")
            return 2
    if a.grid:
        grid_table(cfg, loc.K)
        return 0
    if a.coverage:
        coverage(cfg, loc.K)
        return 0
    if a.predict:
        predict_points(cfg, loc.K, a.predict)
        return 0

    fps = max(1.0, min(10.0, a.fps or float(cfg.limits["fps"])))
    try:
        src = ImageSource(a.images, a.loop) if a.images else CamliveSource(cfg.camlive_url, cfg.image_size)
        src.check()
    except SourceError as e:
        print(f"LOI nguon anh: {e}")
        return 2

    sender = PoseSender(cfg.send, still_check=not a.no_still_check, on_room=cfg.dat_phong_xe) if a.send else None
    gate = PoseGate(cfg.filters)
    edge = EdgeWatch(cfg.filters["edge_warn_px"])
    print(f"pi_nav localize: hieu chuan {loc.calib_id}, {len(cfg.tags)} tag, {fps:.0f} fps, "
          f"{'GUI POSE THAT' if sender else 'DRY (chi in; --send de gui)'}", flush=True)
    print(f"  {cfg.extrinsic}", flush=True)

    # apriltag.yaml đổi -> nạp lại bảng tag, không cần khởi động lại. Chỉ tiến trình GỬI POSE mới ghi cờ "đã nạp".
    watch = TagWatch(cfg, ack=ack_path(cfg.send["sock"], "agv-loc") if sender else None)
    # Chỉ khi --send + still_check + camera thật: send() chắc chắn từ chối thì khỏi tải ảnh / dò (kết quả dò chỉ ra
    # ngoài qua POSE). Giữ ấm: camlive tự tắt camera sau --client-idle-stop 30 s không client -> đọc 1 khung / idle_period_s.
    tam_ngung = None
    if sender and sender.still_check and not a.images:
        tam_ngung = TamNgung(max(1.0, min(25.0, float(cfg.limits.get("idle_period_s", 10)))))
    # Nơi ghi `tag_tin.json` (xếp loại tin cậy tag + đề xuất vị trí): cạnh esp.sock, như pose_last.json.
    thu_muc_tin = os.path.dirname(os.path.expanduser(cfg.send["sock"]))
    t_tin = 0.0
    # Pose tham khảo + lý do không có POSE cho nút "Lấy từ camera": chỉ ghi tệp, không đi qua `sender`.
    tk = None
    if sender and hasattr(loc, "theo") and os.path.isdir(thu_muc_tin):
        tk = tham_khao.Ghi(thu_muc_tin)
    t0 = time.monotonic()
    n = seq_dry = 0
    code = 0
    try:
        while not a.frames or n < a.frames:
            t_loop = time.monotonic()
            msg = watch.poll()
            if msg:
                loc.unknown_ids.clear()
                print(f"[{t_loop - t0:7.1f}s] {msg}", flush=True)
            viec = "do"
            if tam_ngung is not None:
                viec, tb, do_lai = tam_ngung.buoc(sender.ly_do_khong_gui(), t_loop)
                if tb:
                    print(f"[{t_loop - t0:7.1f}s] {tb}", flush=True)
                if do_lai:
                    gate.reset()
            if viec != "do" and tk:
                tk.ngung(sender.ly_do_khong_gui() or "tam ngung")
            if viec == "bo":
                img, label = None, "khung trung"
            else:
                try:
                    img, label = src.read()
                except StopIteration:
                    break
                if viec == "giu_am":
                    img, label = None, "khung trung"
            if img is None:
                if label != "khung trung":
                    print(f"[{t_loop - t0:7.1f}s] {label}", flush=True)
                    if tk:
                        tk.ngung(label)
            else:
                n += 1
                res = loc.process_raw(img, prior=gate.last[1:] if gate.last else None)
                if tk:
                    tk.khung(loc, res, prior=gate.last[1:] if gate.last else None)
                line = f"[{t_loop - t0:7.1f}s] {fmt_result(res)}"
                if res["pose"] is not None:
                    # ảnh tĩnh không có trục thời gian thật -> không áp cổng ngoại lai
                    ok, why = (True, "OK") if a.images else gate.check(res["pose"], t_loop)
                    line += f"  {why}"
                    if ok:
                        if sender:
                            msg = sender.send(*res["pose"], res["conf"],
                                              [(o["id"], o["d"]) for o in res["tags"] if "reject" not in o],
                                              chon=res.get("chon"))
                            line += f"  | {msg}" if msg else ""
                        else:
                            seq_dry = (seq_dry + 1) % (SEQ_MAX + 1)
                            line += f"  | DRY {pose_frame(seq_dry, *res['pose']).decode().strip()}"
                warn = edge.update(res)
                if warn:
                    line += f"\n           {warn}"
                payload_tin = getattr(loc, "tin_tag_payload", None)
                if payload_tin and t_loop - t_tin >= TIN_TAG_CHU_KY_S and os.path.isdir(thu_muc_tin):
                    t_tin = t_loop
                    ghi_tin_tag(thu_muc_tin, payload_tin())
                rss, avail = mem_mb()
                if n % 10 == 1:
                    line += f"  | RAM {rss:.0f} MB, trong {avail:.0f} MB"
                print(line, flush=True)
                if rss > cfg.limits["rss_limit_mb"]:
                    print(f"DUNG: RAM tien trinh {rss:.0f} MB vuot {cfg.limits['rss_limit_mb']} MB")
                    code = 3
                    break
                if avail and avail < cfg.limits["min_avail_mb"]:
                    print(f"CANH BAO: RAM he thong con {avail:.0f} MB -> giam con 1 fps", flush=True)
                    fps = 1.0
            dt = 1.0 / fps - (time.monotonic() - t_loop)
            if dt > 0 and not (a.images and not a.loop):
                time.sleep(dt)
    except SourceError as e:
        print(f"LOI nguon anh: {e}")
        code = 2
    except KeyboardInterrupt:
        print("\nDung theo yeu cau.")
    finally:
        if sender:
            sender.close()
    return code


if __name__ == "__main__":
    rc = main()
    # Như Camtag: destructor của pupil_apriltags đôi khi segfault lúc thoát -> xả bộ đệm rồi thoát thẳng.
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(rc)
