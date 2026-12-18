# -*- coding: utf-8 -*-
"""KIỂM CHỨNG định vị AprilTag: so pose localize với VỊ TRÍ XE THẬT (đo thước) – thêm 2026-11-22.

Dùng để nghiệm thu bước 9 (extrinsic đã chốt 2026-11-21): đặt xe ở chỗ đo được, nhập "Vị trí xe THẬT"
trên trang 8083, rồi đọc Δx, Δy, |Δ|, Δyaw ngay cạnh dòng "Pose XE localize".

ĐẠT khi CẢ BA: |Δ| <= TOL_MM (50 mm) **và** |Δyaw| <= TOL_DEG (3°) **và** conf >= CONF_MIN (0,5).
Nút "Ghi kiểm chứng" ghi 1 dòng vào data/<ngày>/verify_<HHMMSS>.csv – KHÔNG BAO GIỜ ghi đè (thêm _2, _3…).

Module chỉ tính + ghi file: không chạm camera, không ghi apriltag.yaml, không mở esp.sock.
"""
import csv
import math
import os
import time

TOL_MM = 50.0               # |Δ| vị trí (nghiệm thu bước 9); đổi 03/12/2026, gốc 30 mm
TOL_DEG = 3.0               # |Δyaw|; đổi 03/12/2026, gốc 2°
CONF_MIN = 0.5              # tin cậy tối thiểu của pose localize
FILE_PREFIX = "verify_"

FIELDS = ["thoi_diem", "that_x_mm", "that_y_mm", "that_yaw_deg",
          "loc_x_mm", "loc_y_mm", "loc_yaw_deg",
          "dx_mm", "dy_mm", "d_mm", "dyaw_deg",
          "conf", "rms_px", "sig_mm", "sig_deg", "tag_dung", "dat", "ly_do"]


def wrap_deg(a):
    """Góc (độ) về khoảng (−180, 180]."""
    return math.degrees(math.atan2(math.sin(math.radians(a)), math.cos(math.radians(a))))


def _fmt(v, n):
    s = f"{v:.{n}f}".replace(".", ",")
    return s


def compare(real, pose, conf=None):
    """real = (x_m, y_m, yaw_deg) xe THẬT; pose = {"x": m, "y": m, "yaw": độ} của localize; conf = tin cậy.

    -> dict {dx_mm, dy_mm, d_mm, dyaw_deg, conf, ok, fail: [lý do]} ; thiếu dữ liệu -> None."""
    if real is None or not pose:
        return None
    try:
        rx, ry, ryaw = float(real[0]), float(real[1]), float(real[2])
        px, py, pyaw = float(pose["x"]), float(pose["y"]), float(pose["yaw"])
    except (KeyError, IndexError, TypeError, ValueError):
        return None
    dx = (px - rx) * 1000.0
    dy = (py - ry) * 1000.0
    d = math.hypot(dx, dy)
    dyaw = wrap_deg(pyaw - ryaw)
    fail = []
    if d > TOL_MM + 1e-9:           # 1e-9: đúng biên vẫn ĐẠT, không trượt vì làm tròn số thực
        fail.append(f"|Δ| {_fmt(d, 1)} mm > {_fmt(TOL_MM, 0)} mm")
    if abs(dyaw) > TOL_DEG + 1e-9:
        fail.append(f"|Δyaw| {_fmt(abs(dyaw), 2)}° > {_fmt(TOL_DEG, 0)}°")
    if conf is None:
        fail.append("khong co tin cay (conf)")
    elif float(conf) < CONF_MIN:
        fail.append(f"conf {_fmt(float(conf), 2)} < {_fmt(CONF_MIN, 2)}")
    return {"dx_mm": round(dx, 1), "dy_mm": round(dy, 1), "d_mm": round(d, 1), "dyaw_deg": round(dyaw, 2),
            "conf": None if conf is None else round(float(conf), 3),
            "tol_mm": TOL_MM, "tol_deg": TOL_DEG, "conf_min": CONF_MIN,
            "ok": not fail, "fail": fail}


def row_from(real, diag, cmp_res, now=None):
    """1 dòng CSV từ vị trí thật + diag của tagview + kết quả `compare`."""
    diag = diag or {}
    pose = diag.get("pose") or {}
    tags = [str(t.get("id")) for t in diag.get("tags") or [] if t.get("accepted")]
    return {"thoi_diem": time.strftime("%Y-%m-%d %H:%M:%S", now or time.localtime()),
            "that_x_mm": round(float(real[0]) * 1000, 1), "that_y_mm": round(float(real[1]) * 1000, 1),
            "that_yaw_deg": round(float(real[2]), 2),
            "loc_x_mm": round(float(pose.get("x", 0.0)) * 1000, 1),
            "loc_y_mm": round(float(pose.get("y", 0.0)) * 1000, 1),
            "loc_yaw_deg": round(float(pose.get("yaw", 0.0)), 2),
            "dx_mm": cmp_res["dx_mm"], "dy_mm": cmp_res["dy_mm"], "d_mm": cmp_res["d_mm"],
            "dyaw_deg": cmp_res["dyaw_deg"], "conf": cmp_res["conf"], "rms_px": diag.get("rms"),
            "sig_mm": diag.get("sig_mm"), "sig_deg": diag.get("sig_deg"),
            "tag_dung": " ".join(tags), "dat": int(bool(cmp_res["ok"])),
            "ly_do": "; ".join(cmp_res["fail"])}


def verify_path(day_dir, stamp):
    return os.path.join(day_dir, f"{FILE_PREFIX}{stamp}.csv")


def write_row(day_dir, row, now=None):
    """Ghi 1 dòng vào data/<ngày>/verify_<HHMMSS>.csv. Trùng tên -> _2, _3… KHÔNG ghi đè. -> đường dẫn."""
    os.makedirs(day_dir, exist_ok=True)
    stamp = time.strftime("%H%M%S", now or time.localtime())
    path = verify_path(day_dir, stamp)
    k = 1
    while os.path.exists(path):
        k += 1
        path = verify_path(day_dir, f"{stamp}_{k}")
    with open(path, "w", newline="", encoding="utf-8") as fh:
        wr = csv.DictWriter(fh, fieldnames=FIELDS)
        wr.writeheader()
        wr.writerow({k2: row.get(k2) for k2 in FIELDS})
    return path
