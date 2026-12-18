# -*- coding: utf-8 -*-
"""Dự đoán tag thấy được tại pose hiện tại + thông số nón tầm nhìn camera.

**TÁI DÙNG** logic của `pi_nav/localize.py --predict` (`localize.predict`) và cấu hình
`pi_nav/config/apriltag.yaml` + file hiệu chuẩn đã duyệt – KHÔNG viết lại hình học, KHÔNG
chép bảng tag, KHÔNG ghi gì vào pi_nav. Chỉ đọc.

Dùng được khi không có camera: `localize.predict` là hình học thuần (numpy), không mở camlive,
không mở socket. Một lần gọi ~6 ms trên Pi 4 → trang chỉ gọi lại khi pose đổi đủ nhiều
(`MIN_D_MM` / `MIN_D_DEG`) và tối đa `MAX_HZ` lần/giây, kết quả có nhớ đệm.

Thiếu thư viện / thiếu file hiệu chuẩn (máy khác, test): `available()` = False, trang vẫn chạy,
nón camera vẫn vẽ bằng FOV 46,6° mặc định.
"""
from __future__ import annotations

import math
import os
import sys
import threading
import time

import cho_pose

FOV_X_DEG_MAC_DINH = 46.6     # FOV ngang đo được của camera đang dùng (dự phòng khi thiếu hiệu chuẩn)
MIN_D_MM = 20.0               # pose đổi ít hơn thì dùng lại kết quả cũ
MIN_D_DEG = 2.0
MAX_HZ = 2.0

_PI_NAV = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "pi_nav")


def yaw_nhin_thang(x, y, tag_x, tag_y, cam_x, cam_y, cam_yaw):
    """Hướng xe (rad) để trục camera trỏ thẳng tâm tag khi xe quay TẠI CHỖ ở (x, y). Camera lệch tâm xe
    (cam_x, cam_y) nên vị trí camera đổi theo hướng xe: lặp vài lần là hội tụ."""
    th = math.atan2(tag_y - y, tag_x - x) - cam_yaw
    for _ in range(5):
        c, s = math.cos(th), math.sin(th)
        th = math.atan2(tag_y - (y + s * cam_x + c * cam_y), tag_x - (x + c * cam_x - s * cam_y)) - cam_yaw
    return math.atan2(math.sin(th), math.cos(th))


class TagPredictor:
    """Nạp chậm (lazy) cfg + K, rồi dự đoán ID tag thấy được tại (x_m, y_m, yaw_rad)."""

    def __init__(self, clock=time.monotonic):
        self._clock = clock
        self._lk = threading.Lock()
        self._loaded = False
        self._err = ""
        self._cfg = self._K = self._predict = None
        self._watch = None         # navconfig.TagWatch: nạp lại bảng tag khi apriltag.yaml đổi
        self._fov = (FOV_X_DEG_MAC_DINH, None)
        self._last = None          # (x_mm, y_mm, th_deg, ket_qua)
        self._t_last = 0.0

    # ---------- nạp ----------
    def _load(self):
        if self._loaded:
            return
        self._loaded = True
        try:
            if _PI_NAV not in sys.path:
                sys.path.insert(0, _PI_NAV)
            sys.path.append(os.path.expanduser("~/calibration_codes"))   # cam_calib_loader (chỉ đọc)
            import navconfig
            import localize
            from cam_calib_loader import load_calibration
            cfg = navconfig.load_config()
            cal = load_calibration(cfg.calibration_npz, size=tuple(cfg.image_size),
                                   undistorted=True, require_verified=True)
            self._cfg, self._K, self._predict = cfg, cal.new_camera_matrix, localize.predict
            self._watch = navconfig.TagWatch(cfg)
            self._fov = (float(cal.fov_deg[0]), float(cal.fov_deg[1]))
        except Exception as e:      # thiếu numpy / cv2 / npz / cấu hình -> trang vẫn chạy
            self._err = f"{type(e).__name__}: {e}"

    def available(self):
        with self._lk:
            self._load()
            return self._predict is not None

    # ---------- nón camera ----------
    def camera(self):
        """{x_m, y_m, yaw_deg, fov_x_deg, fov_y_deg, nguon} – extrinsic trong hệ XE."""
        with self._lk:
            self._load()
            ext = getattr(self._cfg, "extrinsic", None)
            return {"x_m": float(ext.t[0]) if ext is not None else 0.0,
                    "y_m": float(ext.t[1]) if ext is not None else 0.0,
                    "z_m": float(ext.t[2]) if ext is not None else 0.0,
                    "yaw_deg": float(ext.rpy_deg[2]) if ext is not None else 0.0,
                    "pitch_deg": float(ext.rpy_deg[1]) if ext is not None else 0.0,
                    "fov_x_deg": self._fov[0], "fov_y_deg": self._fov[1],
                    "nguon": "apriltag.yaml + hieu chuan" if self._predict else "mac dinh",
                    "loi": self._err}

    # ---------- dự đoán ----------
    def predict(self, x_mm, y_mm, th_mrad):
        """{ids, sig_mm, sig_deg, du_tin_cay} hoặc None nếu không dự đoán được."""
        with self._lk:
            self._load()
            if self._predict is None:
                return None
            th_deg = math.degrees(th_mrad / 1000.0)
            if self._watch is not None and self._watch.poll():
                self._last = None
            last = self._last
            if last is not None:
                dx, dy = x_mm - last[0], y_mm - last[1]
                dth = (th_deg - last[2] + 180.0) % 360.0 - 180.0
                if math.hypot(dx, dy) < MIN_D_MM and abs(dth) < MIN_D_DEG:
                    return last[3]
            now = self._clock()
            if now - self._t_last < 1.0 / MAX_HZ and last is not None:
                return last[3]
            self._t_last = now
            try:
                ids, sm, sd = self._predict(self._cfg, self._K,
                                            (x_mm / 1000.0, y_mm / 1000.0, th_mrad / 1000.0))
            except Exception as e:
                self._err = f"{type(e).__name__}: {e}"
                return None
            f = self._cfg.filters
            out = {"ids": [int(i) for i in ids],
                   "sig_mm": None if sm == float("inf") else round(float(sm), 1),
                   "sig_deg": None if sd == float("inf") else round(float(sd), 2),
                   "du_tin_cay": bool(ids) and sm <= f["conf_ref_mm"] and sd <= f["conf_ref_deg"]}
            self._last = (x_mm, y_mm, th_deg, out)
            return out

    # ---------- quét tag khi xe dừng (2.1.0) ----------
    def _san_sang(self):
        """Gọi khi đang giữ khoá."""
        self._load()
        if self._predict is None:
            return False
        if self._watch is not None and self._watch.poll():
            self._last = None
        return True

    def tag_gan(self, x_mm, y_mm, tam_m=cho_pose.QUET_R_MAC_DINH):
        """[(id, khoảng cách m)] các tag cách tâm xe <= `tam_m`, GẦN trước. Không dự đoán được → []."""
        with self._lk:
            try:
                if not self._san_sang():
                    return []
                ds = [(math.hypot(t.x - x_mm / 1000.0, t.y - y_mm / 1000.0), int(t.id))
                      for t in self._cfg.tags.values()]
            except Exception as e:
                self._err = f"{type(e).__name__}: {e}"
                return []
        return [(i, d) for d, i in sorted(ds) if d <= tam_m]

    def quay_toi(self, tag_id, x_mm, y_mm, th_mrad):
        """Góc phải quay (mrad, + = ngược chiều kim đồng hồ) để camera nhìn thẳng tag; 0 = tag đã trong khung ở
        hướng hiện tại; None = quay tới đó tag vẫn không lọt khung (hoặc không dự đoán được)."""
        with self._lk:
            try:
                if not self._san_sang():
                    return None
                x, y, th = x_mm / 1000.0, y_mm / 1000.0, th_mrad / 1000.0
                if tag_id in self._predict(self._cfg, self._K, (x, y, th))[0]:
                    return 0
                t = next((t for t in self._cfg.tags.values() if int(t.id) == tag_id), None)
                if t is None:
                    return None
                ext = self._cfg.extrinsic
                dich = yaw_nhin_thang(x, y, t.x, t.y, float(ext.t[0]), float(ext.t[1]),
                                      math.radians(ext.rpy_deg[2]))
                if tag_id not in self._predict(self._cfg, self._K, (x, y, dich))[0]:
                    return None
                return int(round(math.atan2(math.sin(dich - th), math.cos(dich - th)) * 1000)) or None
            except Exception as e:
                self._err = f"{type(e).__name__}: {e}"
                return None
