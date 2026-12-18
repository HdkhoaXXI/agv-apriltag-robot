# -*- coding: utf-8 -*-
"""Mẫu "TÂM TAG Ở ĐIỂM CHÍNH" – phương pháp hiệu chuẩn extrinsic từ 2026-11-19.

Vì sao: `check_pose.py --fit` trên bộ 6 điểm chính diện ~1 m gần SUY BIẾN (số điều kiện Jacobian 50–128):
dịch camera dọc trục quang đổi lẫn với pitch/z, dịch ngang đổi lẫn với yaw – lệch 86 mm và 5,8° chỉ "tốn"
2 px (phân tích phiên `data/2026-11-19/pose_091951_obs.csv`). Thay bằng phép đo TRỰC TIẾP:

  - Đặt xe sao cho **tâm tag trùng ĐIỂM CHÍNH (cx, cy)** của `new_camera_matrix` (KHÔNG phải 320, 240) và
    cách tag ~1 m. Khi đó tia ngắm tới tâm tag trùng trục quang, nên `roll`, `pitch`, `z` của camera đọc
    THẲNG từ PnP 1 tag (`tagdiag.camera_pose_from_tag`, không dùng extrinsic) chính là roll/pitch/z của
    extrinsic, không bị trộn với x/y.
  - `x` = 0,155 m, `y` = 0 (đo thước; PnP 4 điểm tốt cho 0,149 / −0,021 – khớp).
  - `yaw` = yaw camera (PnP) − yaw xe thật (người dùng căn d_L = d_R tới tường).

Module này CHỈ: tính tâm tag trên ảnh + lệch so với (cx, cy), gom trung vị nhiều khung và ghi
`data/<ngày>/cam_center_<HHMMSS>.csv`. Việc lấy khung / phát hiện tag vẫn là `check_pose.measure`
(cùng detector, cùng bộ lọc, cùng apriltag.yaml) – không có pipeline riêng. KHÔNG ghi apriltag.yaml.
"""
import csv
import math
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
PI_NAV = os.path.dirname(HERE)
if PI_NAV not in sys.path:
    sys.path.insert(0, PI_NAV)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import check_pose                                     # noqa: E402
import tagdiag                                        # noqa: E402
from tagdiag import CENTER_TOL_PX, center_offset, is_centered, principal_point, tag_center_uv   # noqa: E402,F401

# CENTER_TOL_PX / tag_center_uv / center_offset / is_centered / principal_point: ở tagdiag.py (dùng chung
# với overlay + bảng trên trang), nhập lại ở trên cho gọn.
FRAMES_MIN = 30             # mỗi mẫu phải trung bình >= ngần này khung (người dùng chốt 2026-11-19)
FILE_PREFIX = "cam_center_"

SAMPLE_FIELDS = ["tag_id", "dx_px", "dy_px", "giua_anh", "dist_m",
                 "cam_x_m", "cam_y_m", "cam_z_m", "roll_deg", "pitch_deg", "yaw_deg",
                 "reproj_px", "so_khung", "thoi_diem",
                 "std_dxy_px", "std_z_mm", "std_roll_deg", "std_pitch_deg"]



# ------------------------------------------------------------------------------------- gom nhiều khung
def _med(v):
    return float(np.median(np.asarray(v, dtype=float)))


def _med_ang(v):
    """Trung vị góc (độ) qua sin/cos – như check_pose.summarize, đúng cả khi yaw quanh ±180°."""
    a = np.radians(np.asarray(v, dtype=float))
    return math.degrees(math.atan2(float(np.median(np.sin(a))), float(np.median(np.cos(a)))))


def _std_ang(v, med_deg):
    a = [math.degrees(check_pose.geo.wrap_pi(math.radians(x - med_deg))) for x in v]
    return float(np.std(a))


def aggregate(obs):
    """Danh sách quan sát 1 tag (mỗi khung 1 dict: dx, dy, dist, x, y, z, roll, pitch, yaw, reproj)
    -> 1 dòng mẫu (trung vị; góc qua sin/cos). Rỗng -> None."""
    if not obs:
        return None
    g = lambda k: [o[k] for o in obs]                                        # noqa: E731
    roll, pitch, yaw = (_med_ang(g(k)) for k in ("roll", "pitch", "yaw"))
    dx, dy = _med(g("dx")), _med(g("dy"))
    dxy = [math.hypot(o["dx"] - dx, o["dy"] - dy) for o in obs]
    return {"dx_px": round(dx, 2), "dy_px": round(dy, 2), "giua_anh": int(is_centered(dx, dy)),
            "dist_m": round(_med(g("dist")), 4),
            "cam_x_m": round(_med(g("x")), 4), "cam_y_m": round(_med(g("y")), 4), "cam_z_m": round(_med(g("z")), 4),
            "roll_deg": round(roll, 3), "pitch_deg": round(pitch, 3), "yaw_deg": round(yaw, 3),
            "reproj_px": round(_med(g("reproj")), 3), "so_khung": len(obs),
            "std_dxy_px": round(float(np.std(dxy)), 2), "std_z_mm": round(1000 * float(np.std(g("z"))), 1),
            "std_roll_deg": round(_std_ang(g("roll"), roll), 3),
            "std_pitch_deg": round(_std_ang(g("pitch"), pitch), 3)}


def observe(cfg, K, corners_by_tag):
    """{tag_id: [quan sát của check_pose.measure]} -> {tag_id: dòng mẫu}. Dùng `o['uv']` (4 góc đã xếp
    TL/TR/BR/BL) + `tagdiag.camera_pose_from_tag` (PnP 1 tag, KHÔNG dùng extrinsic)."""
    out = {}
    for tid, lst in sorted(corners_by_tag.items()):
        tag = cfg.tags.get(tid)
        if tag is None:
            continue
        obs = []
        for o in lst:
            uv = np.asarray(o["uv"], dtype=float).reshape(4, 2)
            off = center_offset(uv, K)
            cam = tagdiag.camera_pose_from_tag(uv, tag, K, o.get("n_c"))
            if off is None or cam is None:
                continue
            obs.append({"dx": off[0], "dy": off[1], "dist": float(o["d"]), "reproj": float(o.get("reproj", 0.0)),
                        **{k: cam[k] for k in ("x", "y", "z", "roll", "pitch", "yaw")}})
        row = aggregate(obs)
        if row is not None:
            out[tid] = {"tag_id": tid, **row}
    return out


def measure_sample(loc, cfg, src, frames=FRAMES_MIN, fps=5.0, now=None):
    """Lấy `frames` khung bằng ĐÚNG check_pose.measure (lenient như CLI) -> danh sách dòng mẫu (mỗi tag 1 dòng)."""
    frames = clamp_frames(frames)
    _results, corners = check_pose.measure(loc, src, frames, fps)
    stamp = time.strftime("%Y-%m-%d %H:%M:%S", now or time.localtime())
    rows = [{**r, "thoi_diem": stamp} for r in observe(cfg, loc.K, corners).values()]
    return rows


def clamp_frames(n):
    try:
        n = int(n)
    except (TypeError, ValueError):
        n = FRAMES_MIN
    return max(FRAMES_MIN, min(120, n))


# --------------------------------------------------------- ÉP ĐỘ CAO CAMERA (bước 9, 2026-11-21)
# Vì sao: z của PnP 1 tag ở ~1 m rất nhạy với cỡ tag / vị trí góc (±10 mm cỡ tag -> ±20 mm z), còn độ cao tâm
# ống kính đo bằng thước thì chắc (±2 mm). Số đo tay là nguồn tin cậy cao nhất -> ÉP z camera = số đo thước,
# rồi suy NGƯỢC góc nâng của tia ngắm từ hình học: sin(góc nâng) = (z tâm tag − z camera) / khoảng cách.
# Giữ nguyên: khoảng cách `dist` và phương vị NGANG của tia ngắm (PnP đo hai thứ này tốt), roll / yaw của PnP.
# Đổi: góc nâng của tia -> pitch (và roll đổi chút vì phép quay bù không quanh đúng trục y của camera).


def cam_ray(dx_px, dy_px, K):
    """Tia ngắm camera -> TÂM TAG trong hệ CAMERA (đơn vị), suy từ lệch tâm tag so với điểm chính (cx, cy).
    Không phụ thuộc bảng tag -> dùng được cả khi z tag trong yaml đã sửa sau lúc ghi mẫu."""
    K = np.asarray(K, dtype=float)
    v = np.array([float(dx_px) / float(K[0, 0]), float(dy_px) / float(K[1, 1]), 1.0])
    return v / float(np.linalg.norm(v))


def rot_between(a, b):
    """Phép quay NHỎ NHẤT đưa vector đơn vị a về b (Rodrigues). a ~ b -> ma trận đơn vị."""
    a = np.asarray(a, float)
    b = np.asarray(b, float)
    v = np.cross(a, b)
    s = float(np.linalg.norm(v))
    c = float(np.clip(a @ b, -1.0, 1.0))
    if s < 1e-12:
        return np.eye(3) if c > 0 else -np.eye(3)
    kx, ky, kz = v / s
    Kx = np.array([[0, -kz, ky], [kz, 0, -kx], [-ky, kx, 0]], dtype=float)
    ang = math.atan2(s, c)
    return np.eye(3) + math.sin(ang) * Kx + (1 - math.cos(ang)) * (Kx @ Kx)


def pose_from_row(row, tag, K, z_fixed_m=None):
    """1 dòng mẫu cam_center_*.csv + 1 tag (bảng tag HIỆN TẠI) -> pose CAMERA trong hệ bản đồ.

    z_fixed_m = None : PnP nguyên văn, chỉ tính lại vị trí theo z tag hiện tại (dòng CSV cũ có thể ghi với z tag SAI).
    z_fixed_m = Z    : ép độ cao camera = Z (m) rồi suy lại góc nâng tia ngắm -> pitch / roll mới.
    -> dict {x, y, z, roll, pitch, yaw, R_map_cam, d_pitch_deg, d_roll_deg} (None nếu hình học vô nghiệm).
    """
    dist = float(row["dist_m"])
    if dist <= 0:
        return None
    R = tagdiag.geo.base_cam_rotation(row["roll_deg"], row["pitch_deg"], row["yaw_deg"])   # R_map_cam của PnP
    t_c = dist * cam_ray(row["dx_px"], row["dy_px"], K)
    P = np.array([tag.x, tag.y, tag.z], dtype=float)
    if z_fixed_m is not None:
        u = (R @ t_c) / dist                                   # tia ngắm trong hệ bản đồ (đơn vị)
        s = (tag.z - float(z_fixed_m)) / dist                   # thành phần thẳng đứng PHẢI có
        nh = float(np.linalg.norm(u[:2]))
        if abs(s) >= 1.0 or nh < 1e-9:
            return None
        u2 = np.array([*(u[:2] / nh * math.sqrt(1.0 - s * s)), s])
        R = rot_between(u, u2) @ R
    C = P - R @ t_c
    roll, pitch, yaw = tagdiag.rpy_from_R(R)
    return {"x": float(C[0]), "y": float(C[1]), "z": float(C[2]), "roll": roll, "pitch": pitch, "yaw": yaw,
            "R_map_cam": R, "d_pitch_deg": pitch - float(row["pitch_deg"]),
            "d_roll_deg": roll - float(row["roll_deg"])}

def pose_from_row_at(row, tag, K, cam_xyz):
    """BIẾT TRƯỚC vị trí tâm quang camera trên bản đồ (cam_xyz, suy từ pose xe thật + extrinsic x/y/z đo thước)
    -> chỉ còn HƯỚNG camera phải suy: quay nhỏ nhất để tia ngắm của PnP trùng hướng tới TÂM TAG thật.
    Phần dư cho biết số đo / pose có nhất quán không:
      d_pos_mm      : vector vị trí camera (PnP) − vị trí cố định (mm, hệ bản đồ) và độ lớn d_pos_norm_mm
      d_dist_mm     : khoảng cách hình học (tag − vị trí cố định) − dist của PnP (mm)
    -> dict như pose_from_row, thêm các khoá dư. None nếu hình học vô nghiệm."""
    dist = float(row["dist_m"])
    if dist <= 0:
        return None
    R = tagdiag.geo.base_cam_rotation(row["roll_deg"], row["pitch_deg"], row["yaw_deg"])
    u_c = cam_ray(row["dx_px"], row["dy_px"], K)
    P = np.array([tag.x, tag.y, tag.z], dtype=float)
    C = np.asarray(cam_xyz, dtype=float)
    v = P - C
    nv = float(np.linalg.norm(v))
    if nv < 1e-6:
        return None
    R1 = rot_between(R @ u_c, v / nv) @ R
    roll, pitch, yaw = tagdiag.rpy_from_R(R1)
    d_pos = ((P - R @ (dist * u_c)) - C) * 1000.0            # PnP − cố định (mm)
    return {"x": float(C[0]), "y": float(C[1]), "z": float(C[2]), "roll": roll, "pitch": pitch, "yaw": yaw,
            "R_map_cam": R1, "d_pitch_deg": pitch - float(row["pitch_deg"]),
            "d_roll_deg": roll - float(row["roll_deg"]),
            "d_pos_mm": d_pos, "d_pos_norm_mm": float(np.linalg.norm(d_pos)),
            "d_dist_mm": (nv - dist) * 1000.0}

# ------------------------------------------------------------------------------------- ghi file
def sample_path(day_dir, stamp):
    return os.path.join(day_dir, f"{FILE_PREFIX}{stamp}.csv")


def write_sample(day_dir, rows, now=None):
    """Ghi 1 mẫu = 1 file data/<ngày>/cam_center_<HHMMSS>.csv (mỗi tag thấy được 1 dòng).
    Trùng tên (bấm 2 lần trong 1 giây) -> thêm hậu tố _2, _3 … KHÔNG BAO GIỜ ghi đè. -> đường dẫn."""
    if not rows:
        raise ValueError("khong co tag nao de ghi mau")
    os.makedirs(day_dir, exist_ok=True)
    stamp = time.strftime("%H%M%S", now or time.localtime())
    path = sample_path(day_dir, stamp)
    k = 1
    while os.path.exists(path):
        k += 1
        path = sample_path(day_dir, f"{stamp}_{k}")
    with open(path, "w", newline="", encoding="utf-8") as fh:
        wr = csv.DictWriter(fh, fieldnames=SAMPLE_FIELDS)
        wr.writeheader()
        for r in rows:
            wr.writerow({k2: r.get(k2) for k2 in SAMPLE_FIELDS})
    return path


def read_samples(paths):
    """Đọc các file cam_center_*.csv -> danh sách dòng (số đã ép kiểu, thêm 'file'). Bỏ dòng hỏng."""
    out = []
    for p in paths:
        try:
            fh = open(p, encoding="utf-8")
        except OSError:
            continue
        with fh:
            for r in csv.DictReader(fh):
                try:
                    row = {"file": os.path.basename(p), "tag_id": int(r["tag_id"]),
                           "so_khung": int(float(r.get("so_khung") or 0)),
                           "giua_anh": int(float(r.get("giua_anh") or 0)),
                           "thoi_diem": r.get("thoi_diem", "")}
                    for k in ("dx_px", "dy_px", "dist_m", "cam_x_m", "cam_y_m", "cam_z_m",
                              "roll_deg", "pitch_deg", "yaw_deg", "reproj_px"):
                        row[k] = float(r[k])
                except (KeyError, TypeError, ValueError):
                    continue
                out.append(row)
    return out
