#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Lập điểm đo hiệu chuẩn extrinsic camera: mỗi tag 1 vị trí, xe chính diện tag.

Xe đứng sao cho trục +x (mũi xe) hướng thẳng vào tâm tag, tâm camera cách tâm tag --dist (mặc định 1,0 m)
trên mặt sàn theo phương pháp tuyến mặt tag. Giá trị in ra là toạ độ TÂM XE (trung điểm 2 trục bánh) –
số dùng camera_extrinsic.x_m hiện tại CHỈ để gợi ý chỗ đặt, không ảnh hưởng dữ liệu chuẩn.

  python3 plan_calib_poses.py                     # mọi tag trong apriltag.yaml, khoảng cách 1,0 m
  python3 plan_calib_poses.py --dist 0.8          # gần hơn (tag lớn hơn trong khung)
  python3 plan_calib_poses.py --tags 4,5,6        # chỉ 3 tag
  python3 plan_calib_poses.py --html              # sinh trang HTML tương tác (mặc định data/<ngày>/calib_poses.html)
"""
import os
import sys
_PI_LINK = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "pi_link")
if _PI_LINK not in sys.path:
    sys.path.insert(0, _PI_LINK)
from agvlink.help_fmt import make_parser  # noqa: E402

import argparse
import json
import math
import os
import sys
import time

import numpy as np
import yaml

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tag_table                                            # noqa: E402
import tuong_phong                                          # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_CONFIG = os.path.join(HERE, "config", "apriltag.yaml")
DATA_ROOT = os.path.join(os.path.dirname(HERE), "data")

MARGIN_MM = 200

# VÙNG CHẠY ("NGOAI BIEN") và TƯỜNG ("SAT TUONG", khung phòng trên sơ đồ) đều lấy theo bản đồ đang dùng trên pi_map
# (tuong_phong.khung_dang_dung / tuong_dang_dung) – không giữ số riêng ở đây.


def load_yaml(config_path):
    with open(config_path, encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def load_tags_and_extrinsic(config_path):
    cfg = load_yaml(config_path)
    tags = []
    for t in cfg["tags"]:
        try:
            if "yaw_deg" not in t and math.hypot(t["zt"][0], t["zt"][1]) < 1e-6:
                continue                                    # tag nằm ngang: không có hướng trên mặt sàn
            yaw = math.radians(tag_table.row_yaw_deg(t))    # nhận cả yaw_deg lẫn xt / yt / zt
            normal_into_room = np.round([math.cos(yaw), math.sin(yaw)], 9) + 0.0
            tags.append({
                "id": t["id"],
                "x_mm": t["x_mm"],
                "y_mm": t["y_mm"],
                "z_mm": t["z_mm"],
                "size_mm": t.get("size_mm", 168.5),
                "normal": normal_into_room,
            })
        except KeyError as e:
            raise ValueError(f"tag {t.get('id', '?')} thiếu trường {e.args[0]} trong bảng tag") from e
    cam_x_m = cfg["camera_extrinsic"]["x_m"]
    return tags, cam_x_m


def load_camera_intrinsics(config_path):
    """Đọc ma trận nội tại thật từ file hiệu chuẩn đã duyệt."""
    cfg = load_yaml(config_path)
    npz_path = os.path.expanduser(cfg["calibration_npz"])
    sys.path.append(os.path.expanduser("~/calibration_codes"))
    from cam_calib_loader import load_calibration
    cal = load_calibration(npz_path, size=tuple(cfg["image_size"]),
                           undistorted=True, require_verified=True)
    K = cal.new_camera_matrix
    return {
        "fx": float(K[0, 0]), "fy": float(K[1, 1]),
        "cx": float(K[0, 2]), "cy": float(K[1, 2]),
        "w": cfg["image_size"][0], "h": cfg["image_size"][1],
        "npz": cfg["calibration_npz"],
    }


def plan_pose(tag, dist_m, cam_x_m):
    """Tính toạ độ tâm xe khi đứng chính diện tag.

    - camera_floor = tag_xy + dist * normal_into_room
    - car_forward = -normal_into_room (hướng từ xe về tag)
    - car_center = camera_floor + cam_x_m * normal_into_room
      (camera ở trước tâm xe cam_x_m theo hướng +x xe = -normal)
    - yaw = atan2(car_forward.y, car_forward.x)
    """
    dist_mm = dist_m * 1000
    cam_x_mm = cam_x_m * 1000
    n = tag["normal"]
    cam_floor = np.array([tag["x_mm"], tag["y_mm"]], dtype=float) + dist_mm * n
    car_center = cam_floor + cam_x_mm * n
    car_fwd = 0.0 - n                       # không để -0.0: atan2 sẽ ra −180° thay vì 180°
    yaw_rad = math.atan2(car_fwd[1], car_fwd[0])
    return float(car_center[0]), float(car_center[1]), yaw_rad


def check_bounds(x_mm, y_mm, tuong=None, khung=None):
    """"NGOAI BIEN x / y" = ngoài khung bao vùng chạy, "NGOAI VUNG CHAY" = trong khung bao nhưng ở phần khoét;
    "SAT TUONG" theo ĐA GIÁC tường. tuong / khung = None: đọc từ bản đồ đang dùng. Số âm = điểm nằm ngoài tường."""
    t = tuong or tuong_phong.tuong_dang_dung()
    k = khung or tuong_phong.khung_dang_dung()
    b = tuong_phong.bao(k)
    warnings = [f"NGOAI BIEN {ten}" for ten, v in (("x", x_mm), ("y", y_mm))
                if not b[ten + "_min_mm"] <= v <= b[ten + "_max_mm"]]
    if not warnings and not tuong_phong.trong_khung(k, x_mm, y_mm):
        warnings.append("NGOAI VUNG CHAY")
    for ten, le in sorted(tuong_phong.cach_tuong(t, x_mm, y_mm).items()):
        if le < MARGIN_MM:
            warnings.append(f"SAT TUONG{' ' + ten if ten else ''} (le {le:.0f} mm < {MARGIN_MM})")
    return warnings


def compute_tag_visibility(car_x_mm, car_y_mm, yaw_rad, tag, cam_ext_dict, K_dict, pitch_deg):
    """Tính tag có nằm trong khung hình không, dùng geometry.py cho phép chiếu chính xác."""
    sys.path.insert(0, HERE)
    import geometry as geo

    w, h = K_dict["w"], K_dict["h"]
    K_mat = np.array([[K_dict["fx"], 0, K_dict["cx"]],
                       [0, K_dict["fy"], K_dict["cy"]],
                       [0, 0, 1]], dtype=np.float64)

    ext = geo.Extrinsic(cam_ext_dict["x_m"], cam_ext_dict["y_m"], cam_ext_dict["z_m"],
                         cam_ext_dict.get("roll_deg", 0), pitch_deg, cam_ext_dict.get("yaw_deg", 0))

    tag_normal_yaw = math.atan2(tag["normal"][1], tag["normal"][0])
    corners = geo.tag_corners_map(tag["x_mm"] / 1000, tag["y_mm"] / 1000,
                                   tag["z_mm"] / 1000, tag_normal_yaw, tag["size_mm"] / 1000)

    pose = (car_x_mm / 1000, car_y_mm / 1000, yaw_rad)
    uv, z_cam = geo.project_points(pose, ext, K_mat, corners)

    behind = np.any(z_cam <= 0.01)
    if behind:
        return {"visible": False, "reason": "phía sau camera", "margin_px": -999,
                "dist_floor_mm": 0, "dz_mm": 0}

    margins = np.concatenate([uv[:, 0:1], w - uv[:, 0:1], uv[:, 1:2], h - uv[:, 1:2]], axis=1)
    margin_px = float(margins.min())
    all_in = margin_px >= 0

    car_fwd = np.array([math.cos(yaw_rad), math.sin(yaw_rad)])
    cam_floor = np.array([car_x_mm, car_y_mm]) + cam_ext_dict["x_m"] * 1000 * car_fwd
    d_floor = math.hypot(cam_floor[0] - tag["x_mm"], cam_floor[1] - tag["y_mm"])
    d_vert = tag["z_mm"] - cam_ext_dict["z_m"] * 1000

    return {
        "visible": all_in,
        "reason": "Thấy" if all_in else f"Ngoài khung (lề {margin_px:.0f} px)",
        "margin_px": margin_px,
        "dist_floor_mm": d_floor,
        "dz_mm": d_vert,
    }


def compute_all_visibility(points, all_tags, cam_ext, K):
    """Tính bảng tag thấy được cho từng điểm đo, ở cả 2 pitch."""
    results = []
    for pt in points:
        tag_id, car_x, car_y, yaw_deg = pt["id"], pt["x_mm"], pt["y_mm"], pt["yaw_rad"]
        pt_vis = []
        for tag in all_tags:
            row = {"tag_id": tag["id"], "is_target": tag["id"] == tag_id}
            for pitch_label, pitch_val in [("do_tay", cam_ext["pitch_deg"]),
                                           ("fit_cu", -4.24)]:
                v = compute_tag_visibility(car_x, car_y, yaw_deg, tag,
                                           cam_ext, K, pitch_val)
                row[pitch_label] = v
            pt_vis.append(row)
        results.append(pt_vis)
    return results


def wall_tag_ids(tags, axis, sign):
    """ID các tag dán trên tường theo hướng (axis = 0 cho x, 1 cho y; sign = +1 / −1).

    Lấy từ bảng tag (apriltag.yaml): tag trên tường +x có pháp tuyến vào phòng = −x, v.v.
    KHÔNG viết cứng danh sách ID – bảng tag đổi thì câu hướng dẫn đổi theo."""
    out = []
    for t in sorted(tags, key=lambda t: t["id"]):
        n = t["normal"]
        if abs(n[axis]) > 0.9 and n[axis] * sign < 0:
            out.append(int(t["id"]))
    return out


def direction_text(yaw_deg, tags=()):
    """Hướng dẫn căn xe bằng lời cho các góc 0/±90/180 (tên tag lấy từ bảng tag, không viết cứng)."""
    y = round(yaw_deg)
    huong = {0: ("y", "+x", 0, +1), 90: ("x", "+y", 1, +1),
             -90: ("x", "−y", 1, -1), 180: ("y", "−x", 0, -1)}
    key = 180 if abs(y) == 180 else y
    if key not in huong:
        return f"Xoay {yaw_deg:.1f}°"
    song_song, mui, axis, sign = huong[key]
    txt = f"Thân xe song song trục {song_song}, mũi xe hướng {mui}"
    ids = wall_tag_ids(tags, axis, sign)
    if ids:
        txt += " (về phía tag " + "/".join(str(i) for i in ids) + ")"
    return txt


def make_points(tags, dist_m, cam_x_m, tuong=None, khung=None):
    """Điểm đo (1 điểm / tag, xếp theo ID) cho trang HTML và trang tagview."""
    tuong = tuong or tuong_phong.tuong_dang_dung()
    khung = khung or tuong_phong.khung_dang_dung()
    points = []
    for t in sorted(tags, key=lambda t: t["id"]):
        x_mm, y_mm, yaw_rad = plan_pose(t, dist_m, cam_x_m)
        yaw_deg = math.degrees(yaw_rad)
        warns = check_bounds(x_mm, y_mm, tuong, khung)
        is_valid = not any("NGOAI" in w for w in warns)
        cam_floor = np.array([t["x_mm"], t["y_mm"]], dtype=float) + dist_m * 1000 * t["normal"]
        points.append({
            "id": t["id"], "x_mm": x_mm, "y_mm": y_mm, "yaw_rad": yaw_rad,
            "cam_x_mm": float(cam_floor[0]), "cam_y_mm": float(cam_floor[1]),
            "direction": direction_text(yaw_deg, tags),
            "valid": is_valid, "warns": warns,
        })
    return points


def target_warnings(points, vis_data, cam_ext):
    """Cảnh báo tag mục tiêu bị cắt mép ở 1 trong 2 giả thiết pitch."""
    global_warnings = []
    for pt, pt_vis in zip(points, vis_data):
        for tv in pt_vis:
            if tv["is_target"]:
                for pitch_label, pitch_name in [("do_tay", f"pitch {cam_ext['pitch_deg']}°"),
                                                 ("fit_cu", "pitch −4.24°")]:
                    if not tv[pitch_label]["visible"]:
                        global_warnings.append(
                            f"Tag {pt['id']}: tag mục tiêu bị cắt tại {pitch_name}! "
                            f"Thử --dist nhỏ hơn (vd 0.8).")
    return global_warnings


def room_of(tuong):
    """Khung bao đa giác (x_min…) cho sơ đồ phòng."""
    return {k[:-3]: v for k, v in tuong_phong.bbox(tuong).items()}


def plan_data(points, all_tags, cam_ext, K, dist_m, vis_data, warnings, tuong=None, khung=None):
    """Dữ liệu JSON của trang điểm đo (dùng chung: file calib_poses.html và panel hiệu chuẩn của tagview)."""
    t_ = tuong or tuong_phong.tuong_dang_dung()
    k_ = khung or tuong_phong.khung_dang_dung()
    data = {
        "dist_m": dist_m,
        "cam_ext": cam_ext,
        "K": K,
        "room": room_of(t_),
        "walls": [list(p) for p in t_],
        "run_area": room_of(k_),                    # khung bao vùng chạy
        "run_poly": [list(p) for p in k_],          # vùng chạy đúng hình (đa giác vuông)
        "margin_mm": MARGIN_MM,
        "tags": [{
            "id": t["id"], "x_mm": t["x_mm"], "y_mm": t["y_mm"], "z_mm": t["z_mm"],
            "size_mm": t["size_mm"],
            "normal_x": float(t["normal"][0]), "normal_y": float(t["normal"][1]),
        } for t in all_tags],
        "points": [{
            "tag_id": p["id"], "x_mm": p["x_mm"], "y_mm": p["y_mm"],
            "yaw_deg": math.degrees(p["yaw_rad"]),
            "cam_x_mm": p["cam_x_mm"], "cam_y_mm": p["cam_y_mm"],
            "direction": p["direction"],
            "valid": p["valid"],
            "warns": p["warns"],
        } for p in points],
        "visibility": [],
        "warnings": warnings,
        "half_fov_h_left": math.degrees(math.atan(K["cx"] / K["fx"])),
        "half_fov_h_right": math.degrees(math.atan((K["w"] - K["cx"]) / K["fx"])),
        "half_fov_v_top": math.degrees(math.atan(K["cy"] / K["fy"])),
        "half_fov_v_bottom": math.degrees(math.atan((K["h"] - K["cy"]) / K["fy"])),
    }
    for pi, pt_vis in enumerate(vis_data):
        rows = []
        for tv in pt_vis:
            r = {"tag_id": tv["tag_id"], "is_target": tv["is_target"]}
            for key in ("do_tay", "fit_cu"):
                v = tv[key]
                r[key] = {
                    "visible": v["visible"],
                    "reason": v["reason"],
                    "dist_floor_mm": v.get("dist_floor_mm", 0),
                    "dz_mm": v.get("dz_mm", 0),
                    "margin_px": v.get("margin_px", 0),
                }
            rows.append(r)
        data["visibility"].append(rows)
    return data


def generate_html(points, all_tags, cam_ext, K, dist_m, vis_data, warnings):
    """Sinh nội dung HTML tự chứa."""
    data = plan_data(points, all_tags, cam_ext, K, dist_m, vis_data, warnings)
    data_json = json.dumps(data, ensure_ascii=False, indent=None)

    return _HTML_TEMPLATE.replace("/*DATA_PLACEHOLDER*/null", data_json)


_HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Điểm đo hiệu chuẩn camera</title>
<style>
:root {
  --bg: #ffffff; --fg: #1a1a1a; --bg2: #f5f5f5; --border: #d0d0d0;
  --accent: #2563eb; --accent2: #dc2626; --tag-fill: #22c55e; --tag-stroke: #166534;
  --grid: #e5e7eb; --wall: #374151; --car: #2563eb; --cam-cone: rgba(37,99,235,0.15);
  --warn-bg: #fef3c7; --warn-border: #f59e0b; --ok-bg: #d1fae5; --ok-border: #10b981;
  --muted: #6b7280;
}
@media (prefers-color-scheme: dark) {
  :root:not([data-theme="light"]) {
    --bg: #111827; --fg: #e5e7eb; --bg2: #1f2937; --border: #374151;
    --accent: #60a5fa; --accent2: #f87171; --tag-fill: #22c55e; --tag-stroke: #86efac;
    --grid: #1f2937; --wall: #9ca3af; --car: #60a5fa; --cam-cone: rgba(96,165,250,0.18);
    --warn-bg: #422006; --warn-border: #d97706; --ok-bg: #064e3b; --ok-border: #34d399;
    --muted: #9ca3af;
  }
}
:root[data-theme="dark"] {
  --bg: #111827; --fg: #e5e7eb; --bg2: #1f2937; --border: #374151;
  --accent: #60a5fa; --accent2: #f87171; --tag-fill: #22c55e; --tag-stroke: #86efac;
  --grid: #1f2937; --wall: #9ca3af; --car: #60a5fa; --cam-cone: rgba(96,165,250,0.18);
  --warn-bg: #422006; --warn-border: #d97706; --ok-bg: #064e3b; --ok-border: #34d399;
  --muted: #9ca3af;
}
* { box-sizing: border-box; margin: 0; padding: 0; }
body { background: var(--bg); color: var(--fg); font-family: system-ui, sans-serif; padding: 16px; line-height: 1.5; }
h1 { font-size: 1.3rem; margin-bottom: 8px; }
h2 { font-size: 1.1rem; margin: 16px 0 8px; }
.meta { color: var(--muted); font-size: 0.85rem; margin-bottom: 12px; }
.buttons { display: flex; flex-wrap: wrap; gap: 8px; margin: 12px 0; }
.buttons button { padding: 8px 16px; border: 2px solid var(--border); border-radius: 6px;
  background: var(--bg2); color: var(--fg); cursor: pointer; font-size: 0.95rem; }
.buttons button.active { border-color: var(--accent); background: var(--accent); color: #fff; }
.buttons button:hover:not(.active) { border-color: var(--accent); }
.info-panel { background: var(--bg2); border: 1px solid var(--border); border-radius: 8px; padding: 12px; margin: 12px 0; }
.warn { background: var(--warn-bg); border: 1px solid var(--warn-border); border-radius: 6px; padding: 8px 12px; margin: 8px 0; }
table { border-collapse: collapse; width: 100%; font-size: 0.9rem; }
th, td { border: 1px solid var(--border); padding: 4px 8px; text-align: center; }
th { background: var(--bg2); }
td.ok { background: var(--ok-bg); }
td.ng { background: var(--warn-bg); }
.svg-wrap { overflow-x: auto; margin: 8px 0; }
svg text { font-family: system-ui, sans-serif; }
.legend { font-size: 0.85rem; color: var(--muted); margin: 4px 0; }
</style>
</head>
<body>
<h1>Điểm đo hiệu chuẩn extrinsic camera</h1>
<div class="meta" id="meta"></div>
<div id="global-warnings"></div>
<div class="buttons" id="buttons"></div>
<div class="svg-wrap"><svg id="map" xmlns="http://www.w3.org/2000/svg"></svg></div>
<div class="legend">Quy ước: +x hướng LÊN, +y sang TRÁI. Gốc (0,0) = chữ thập trên sàn.</div>
<div id="info" class="info-panel" style="display:none"></div>
<h2>Camera thấy tag nào</h2>
<div id="vis-table"></div>
<div class="meta" style="margin-top:16px" id="source-info"></div>
<script>
"use strict";
const D = /*DATA_PLACEHOLDER*/null;

const PAD = 40, SCALE = 0.18;
const room = D.room, run = D.run_area;
const svgW = (room.x_max - room.x_min) * SCALE + PAD * 2;
const svgH = (room.y_max - room.y_min) * SCALE + PAD * 2;

function tx(x_mm) { return PAD + (x_mm - room.x_min) * SCALE; }
function ty(y_mm) { return PAD + (room.y_max - y_mm) * SCALE; }

const svg = document.getElementById("map");
svg.setAttribute("width", svgW);
svg.setAttribute("height", svgH);
svg.setAttribute("viewBox", `0 0 ${svgW} ${svgH}`);

function el(tag, attrs, parent) {
  const e = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [k, v] of Object.entries(attrs || {})) e.setAttribute(k, v);
  (parent || svg).appendChild(e);
  return e;
}

// grid 0.25m
for (let x = Math.ceil(room.x_min / 250) * 250; x <= room.x_max; x += 250)
  el("line", {x1: tx(x), y1: ty(room.y_min), x2: tx(x), y2: ty(room.y_max),
    stroke: "var(--grid)", "stroke-width": 0.5});
for (let y = Math.ceil(room.y_min / 250) * 250; y <= room.y_max; y += 250)
  el("line", {x1: tx(room.x_min), y1: ty(y), x2: tx(room.x_max), y2: ty(y),
    stroke: "var(--grid)", "stroke-width": 0.5});

// room walls
el("rect", {x: tx(room.x_min), y: ty(room.y_max), width: (room.x_max - room.x_min) * SCALE,
  height: (room.y_max - room.y_min) * SCALE, fill: "none", stroke: "var(--wall)", "stroke-width": 2});

// run area: cạnh dọc ở mép ngoài nét liền, còn lại nét đứt
const rx1 = tx(run.x_min), ry1 = ty(run.y_max), rw = (run.x_max - run.x_min) * SCALE, rh = (run.y_max - run.y_min) * SCALE;
D.run_poly.forEach((p, i) => {
  const q = D.run_poly[(i + 1) % D.run_poly.length];
  const lien = p[0] === q[0] && (p[0] === run.x_min || p[0] === run.x_max);
  el("line", {x1: tx(p[0]), y1: ty(p[1]), x2: tx(q[0]), y2: ty(q[1]), stroke: "var(--wall)", "stroke-width": 1.5,
    ...(lien ? {} : {"stroke-dasharray": "6,3"})});
});

// y limit labels
el("text", {x: rx1 + rw / 2, y: ry1 + rh + 12, "text-anchor": "middle", "font-size": "9",
  fill: "var(--muted)"}).textContent = `y=${run.y_min} (tạm)`;
el("text", {x: rx1 + rw / 2, y: ry1 - 3, "text-anchor": "middle", "font-size": "9",
  fill: "var(--muted)"}).textContent = `y=${run.y_max}`;

// origin cross
const ox = tx(0), oy = ty(0);
el("line", {x1: ox - 10, y1: oy, x2: ox + 10, y2: oy, stroke: "var(--fg)", "stroke-width": 1.5});
el("line", {x1: ox, y1: oy - 10, x2: ox, y2: oy + 10, stroke: "var(--fg)", "stroke-width": 1.5});
el("text", {x: ox + 12, y: oy - 4, "font-size": "10", fill: "var(--fg)"}).textContent = "(0,0)";

// axis labels
el("text", {x: tx(room.x_max) - 5, y: ty(0) - 8, "font-size": "10", fill: "var(--muted)",
  "text-anchor": "end"}).textContent = "+x ↑";
el("text", {x: tx(0) + 14, y: ty(room.y_max) + 12, "font-size": "10", fill: "var(--muted)"}).textContent = "+y ←";

// tags
D.tags.forEach(t => {
  const cx = tx(t.x_mm), cy = ty(t.y_mm);
  const len = 20, nlen = 12;
  const nx = -t.normal_x * nlen * SCALE, ny = t.normal_y * nlen * SCALE;
  // tag face line (perpendicular to normal)
  const px = t.normal_y * len * SCALE * 0.5, py = t.normal_x * len * SCALE * 0.5;
  el("line", {x1: cx - px, y1: cy - py, x2: cx + px, y2: cy + py,
    stroke: "var(--tag-stroke)", "stroke-width": 3});
  // normal arrow into room
  el("line", {x1: cx, y1: cy, x2: cx + t.normal_x * nlen * SCALE, y2: cy - t.normal_y * nlen * SCALE,
    stroke: "var(--tag-fill)", "stroke-width": 1.5, "marker-end": "url(#arrow-tag)"});
  el("text", {x: cx, y: cy - 10, "text-anchor": "middle", "font-size": "11", "font-weight": "bold",
    fill: "var(--tag-stroke)"}).textContent = `ID${t.id}`;
});

// arrow markers
const defs = el("defs", {});
function addMarker(id, color) {
  const m = el("marker", {id, viewBox: "0 0 10 10", refX: "10", refY: "5",
    markerWidth: "6", markerHeight: "6", orient: "auto-start-reverse"}, defs);
  el("path", {d: "M0,0 L10,5 L0,10 z", fill: color}, m);
}
addMarker("arrow-tag", "var(--tag-fill)");
addMarker("arrow-car", "var(--car)");
addMarker("arrow-cam", "var(--accent2)");

// dynamic layer
const dynGroup = el("g", {id: "dyn"});
let selected = -1;

function clearDyn() { while (dynGroup.firstChild) dynGroup.removeChild(dynGroup.firstChild); }

function drawPoint(idx) {
  clearDyn();
  const pt = D.points[idx];
  const tag = D.tags.find(t => t.id === pt.tag_id);
  const cx = tx(pt.x_mm), cy = ty(pt.y_mm);
  const yaw = pt.yaw_deg * Math.PI / 180;

  // car body (rectangle ~200x140 mm)
  const carL = 200 * SCALE, carW = 140 * SCALE;
  const cosY = Math.cos(yaw), sinY = Math.sin(yaw);
  function rot(dx, dy) { return [cx + (dx * cosY + dy * sinY) * SCALE / SCALE,
                                  cy - (dx * sinY - dy * cosY) * SCALE / SCALE]; }
  // Actually let me compute corners in mm then transform
  const hw = 70 * SCALE, hl = 100 * SCALE;  // half width, half length in SVG
  const pts = [[-hl, -hw], [hl, -hw], [hl, hw], [-hl, hw]].map(([dx, dy]) =>
    [cx + dx * cosY + dy * sinY, cy + dx * sinY - dy * cosY]);
  // Note: in SVG, x→right maps to map x (via tx), y↓ maps to map -y (via ty)
  // For rotation in SVG space: forward (+x map) = up (-y SVG) iff yaw=0
  // Let's use proper transform: map dx along car-forward, dy along car-left
  // In SVG: forward = (SCALE * cos(yaw), -SCALE * sin(yaw)); left = (-SCALE * sin(yaw), -SCALE * cos(yaw))
  // But it's easier to just rotate the whole group
  const fwd_svg_x = SCALE * cosY, fwd_svg_y = -SCALE * sinY;
  const left_svg_x = -SCALE * sinY, left_svg_y = -SCALE * cosY;

  function carPt(fwd_mm, left_mm) {
    return [cx + fwd_mm * fwd_svg_x + left_mm * left_svg_x,
            cy + fwd_mm * fwd_svg_y + left_mm * left_svg_y];
  }
  const body = [carPt(-100, -70), carPt(120, -70), carPt(120, 70), carPt(-100, 70)];
  el("polygon", {points: body.map(p => p.join(",")).join(" "),
    fill: "var(--cam-cone)", stroke: "var(--car)", "stroke-width": 1.5}, dynGroup);

  // car center dot
  el("circle", {cx, cy, r: 3, fill: "var(--car)"}, dynGroup);

  // forward arrow
  const nose = carPt(140, 0);
  el("line", {x1: cx, y1: cy, x2: nose[0], y2: nose[1],
    stroke: "var(--car)", "stroke-width": 2, "marker-end": "url(#arrow-car)"}, dynGroup);

  // camera position
  const camPt = carPt(D.cam_ext.x_m * 1000, D.cam_ext.y_m * 1000);
  el("circle", {cx: camPt[0], cy: camPt[1], r: 3, fill: "var(--accent2)"}, dynGroup);

  // camera FOV cone
  const fovHalfH = Math.max(D.half_fov_h_left, D.half_fov_h_right) * Math.PI / 180;
  const coneLen = D.dist_m * 1000 * 1.3;
  const coneL = carPt(D.cam_ext.x_m * 1000 + coneLen * Math.cos(fovHalfH),
                       D.cam_ext.y_m * 1000 + coneLen * Math.sin(fovHalfH));
  const coneR = carPt(D.cam_ext.x_m * 1000 + coneLen * Math.cos(fovHalfH),
                       D.cam_ext.y_m * 1000 - coneLen * Math.sin(fovHalfH));
  el("polygon", {points: [camPt, coneL, coneR].map(p => p.map(v => v.toFixed(1)).join(",")).join(" "),
    fill: "var(--cam-cone)", stroke: "var(--accent2)", "stroke-width": 0.5, "stroke-dasharray": "3,2"}, dynGroup);

  // line from camera to target tag
  if (tag) {
    const tagSvg = [tx(tag.x_mm), ty(tag.y_mm)];
    el("line", {x1: camPt[0], y1: camPt[1], x2: tagSvg[0], y2: tagSvg[1],
      stroke: "var(--accent2)", "stroke-width": 1, "stroke-dasharray": "4,3",
      "marker-end": "url(#arrow-cam)"}, dynGroup);
  }

  // wheel positions
  const wL = carPt(0, 85), wR = carPt(0, -85);
  [wL, wR].forEach(w => el("rect", {
    x: w[0] - 4, y: w[1] - 8, width: 8, height: 16,
    fill: "var(--wall)", transform: `rotate(${-pt.yaw_deg} ${w[0]} ${w[1]})`
  }, dynGroup));
}

// buttons
const btnContainer = document.getElementById("buttons");
D.points.forEach((pt, i) => {
  const btn = document.createElement("button");
  btn.textContent = `Tag ${pt.tag_id}`;
  btn.onclick = () => selectPoint(i);
  btnContainer.appendChild(btn);
});

function selectPoint(idx) {
  selected = idx;
  document.querySelectorAll(".buttons button").forEach((b, i) =>
    b.classList.toggle("active", i === idx));
  drawPoint(idx);
  updateInfo(idx);
  updateVisTable(idx);
}

function updateInfo(idx) {
  const pt = D.points[idx];
  const info = document.getElementById("info");
  info.style.display = "block";
  const yawAbs = Math.abs(pt.yaw_deg);
  const xSign = pt.x_mm >= 0 ? "+" : "−";
  const ySign = pt.y_mm >= 0 ? "+" : "−";
  const xAbs = Math.abs(pt.x_mm).toFixed(0);
  const yAbs = Math.abs(pt.y_mm).toFixed(0);
  const xDir = pt.x_mm >= 0 ? "phía +x (trước gốc)" : "phía −x (sau gốc)";
  const yDir = pt.y_mm >= 0 ? "phía +y (sang trái)" : "phía −y (sang phải)";

  let targetTag = D.tags.find(t => t.id === pt.tag_id);
  let mustSee = `Tag ${pt.tag_id} PHẢI xuất hiện trong khung hình.`;

  info.innerHTML = `
    <h2>Điểm ${idx + 1}: Tag ${pt.tag_id}</h2>
    <p><b>Toạ độ tâm xe:</b> x = ${pt.x_mm.toFixed(0)} mm, y = ${pt.y_mm.toFixed(0)} mm, yaw = ${pt.yaw_deg.toFixed(1)}°</p>
    <p><b>Cách đo từ gốc (0,0) bằng thước:</b></p>
    <ul>
      <li>Theo trục x: ${xAbs} mm ${xDir}</li>
      <li>Theo trục y: ${yAbs} mm ${yDir}</li>
      <li>${pt.direction}</li>
    </ul>
    <p><b>Tag phải thấy:</b> ${mustSee}</p>
    ${pt.warns.length ? '<div class="warn">⚠ ' + pt.warns.join("; ") + '</div>' : ''}
  `;
}

function updateVisTable(idx) {
  const vis = D.visibility[idx];
  const pt = D.points[idx];
  let html = `<table><tr><th>Tag</th><th>Khoảng cách sàn</th><th>Chênh cao</th>
    <th>pitch ${D.cam_ext.pitch_deg}° (đo tay)</th><th>pitch −4.24° (fit cũ)</th></tr>`;
  vis.forEach(v => {
    const dt = v.do_tay, fc = v.fit_cu;
    const cls1 = dt.visible ? "ok" : "ng", cls2 = fc.visible ? "ok" : "ng";
    const mark = v.is_target ? " ★" : "";
    html += `<tr><td><b>ID${v.tag_id}</b>${mark}</td>
      <td>${dt.dist_floor_mm.toFixed(0)} mm</td>
      <td>${dt.dz_mm >= 0 ? "+" : ""}${dt.dz_mm.toFixed(0)} mm</td>
      <td class="${cls1}">${dt.reason}${dt.visible ? ` (lề ${dt.margin_px.toFixed(0)} px)` : ""}</td>
      <td class="${cls2}">${fc.reason}${fc.visible ? ` (lề ${fc.margin_px.toFixed(0)} px)` : ""}</td></tr>`;
  });
  html += "</table>";
  if (vis.some(v => v.is_target && (!v.do_tay.visible || !v.fit_cu.visible)))
    html += '<div class="warn">⚠ Tag mục tiêu bị cắt mép ở ít nhất 1 giả thiết pitch!</div>';
  document.getElementById("vis-table").innerHTML = html;
}

// meta
document.getElementById("meta").innerHTML =
  `Khoảng cách camera–tag: ${D.dist_m} m &middot; Camera trước tâm xe: ${D.cam_ext.x_m} m &middot;
   Pitch đo tay: ${D.cam_ext.pitch_deg}° &middot;
   FOV (sau khử méo): ${(D.half_fov_h_left + D.half_fov_h_right).toFixed(1)}° ngang × ${(D.half_fov_v_top + D.half_fov_v_bottom).toFixed(1)}° dọc &middot;
   fx=${D.K.fx.toFixed(1)} fy=${D.K.fy.toFixed(1)} cx=${D.K.cx.toFixed(1)} cy=${D.K.cy.toFixed(1)}`;

document.getElementById("source-info").textContent =
  `Nguồn fx, fy: ${D.K.npz} (new_camera_matrix sau khử méo alpha=0, ảnh ${D.K.w}×${D.K.h})`;

// global warnings
if (D.warnings.length) {
  document.getElementById("global-warnings").innerHTML =
    D.warnings.map(w => `<div class="warn">⚠ ${w}</div>`).join("");
}

// auto-select first
if (D.points.length) selectPoint(0);
</script>
</body>
</html>"""


def print_table(tags, dist_m, cam_x_m):
    """In bảng text ra stdout (hành vi cũ)."""
    print(f"Khoang cach camera-tag: {dist_m:.2f} m (tren san). Camera truoc tam xe: {cam_x_m:.3f} m (chi de goi y).")
    tuong = tuong_phong.tuong_dang_dung()
    tuong, khung = tuong_phong.tuong_dang_dung(), tuong_phong.khung_dang_dung()
    b = tuong_phong.bao(khung)
    print(f"Vung chay ({tuong_phong.ten_dang_dung()}): x [{b['x_min_mm']}, {b['x_max_mm']}] mm, "
          f"y [{b['y_min_mm']}, {b['y_max_mm']}] mm.")
    print(f"Tuong (ban do dang dung), cac goc (x, y) mm: {' '.join(f'({x},{y})' for x, y in tuong)}; "
          f"le an toan {MARGIN_MM} mm.")
    print(f"Phap tuyen vao phong = -zt (doc tu apriltag.yaml, xac nhan: localize.py dong 83-84).\n")

    header = f"{'ID':>3s}  {'x_mm':>7s} {'y_mm':>7s} {'yaw°':>6s}  {'dx_goc':>8s} {'dy_goc':>8s}  {'Ghi chu'}"
    print(header)
    print("-" * len(header))

    valid_points = []
    for t in sorted(tags, key=lambda t: t["id"]):
        x_mm, y_mm, yaw_rad = plan_pose(t, dist_m, cam_x_m)
        yaw_deg = math.degrees(yaw_rad)
        warns = check_bounds(x_mm, y_mm, tuong, khung)
        dx_str = f"{'+' if x_mm >= 0 else ''}{x_mm:.0f}"
        dy_str = f"{'+' if y_mm >= 0 else ''}{y_mm:.0f}"
        note = "; ".join(warns) if warns else "OK"
        is_valid = not any("NGOAI" in w for w in warns)
        mark = " " if is_valid else "!"
        print(f"{mark}{t['id']:>2d}  {x_mm:>7.0f} {y_mm:>7.0f} {yaw_deg:>6.1f}  {dx_str:>8s} {dy_str:>8s}  {note}")
        if is_valid:
            valid_points.append((t["id"], x_mm / 1000, y_mm / 1000, yaw_deg))

    print(f"\nHop le: {len(valid_points)}/{len(tags)} tag.")
    if valid_points:
        pts = "; ".join(f"{x:.3f},{y:.3f},{yaw:.1f}" for _, x, y, yaw in valid_points)
        print(f'\nChuoi --points de dan vao check_pose.py:')
        print(f'  --points "{pts}"')
        print(f"\nCach do: dat tam truc banh (giua 2 banh) len toa do (x_mm, y_mm) do bang thuoc tu chu thap goc (0,0).")
        print(f"  dx_goc: khoang cach theo truc x tu goc (+ = phia truoc goc, - = phia sau).")
        print(f"  dy_goc: khoang cach theo truc y tu goc (+ = sang trai, - = sang phai).")
    return valid_points


def main():
    ap = make_parser(
        "plan_calib_poses.py", "Lap diem do hieu chuan extrinsic camera",
        dung=["python3 pi_nav/plan_calib_poses.py [tuy chon]"],
        vi_du=[("... --dist 1.2 --tags 4,5,6", "khoang cach 1,2 m, chi 3 tag"),
               ("... --html", "xuat trang HTML de xem tren dien thoai")],
        xem_them=["check_pose.py --help", "pi_nav/README.md"])
    ap.add_argument("--config", default=DEFAULT_CONFIG)
    ap.add_argument("--dist", type=float, default=1.0, help="khoang cach camera-tag tren san (m)")
    ap.add_argument("--tags", help="loc tag ID (vd 4,5,6)")
    ap.add_argument("--html", nargs="?", const="", metavar="PATH",
                    help="sinh file HTML tuong tac (mac dinh data/<ngay>/calib_poses.html)")
    a = ap.parse_args()

    tags, cam_x_m = load_tags_and_extrinsic(a.config)
    if a.tags:
        wanted = set(int(v) for v in a.tags.replace(",", " ").split())
        tags = [t for t in tags if t["id"] in wanted]

    print_table(tags, a.dist, cam_x_m)

    if a.html is None:
        return

    # Load full config for HTML
    cfg_raw = load_yaml(a.config)
    cam_ext = cfg_raw["camera_extrinsic"]
    K = load_camera_intrinsics(a.config)

    points = make_points(tags, a.dist, cam_x_m)
    vis_data = compute_all_visibility(points, tags, cam_ext, K)
    global_warnings = target_warnings(points, vis_data, cam_ext)

    html = generate_html(points, tags, cam_ext, K, a.dist, vis_data, global_warnings)

    if a.html == "":
        day_dir = os.path.join(DATA_ROOT, time.strftime("%Y-%m-%d"))
        os.makedirs(day_dir, exist_ok=True)
        out_path = os.path.join(day_dir, "calib_poses.html")
    else:
        out_path = os.path.expanduser(a.html)
        os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)

    with open(out_path, "w", encoding="utf-8") as fh:
        fh.write(html)
    print(f"\nHTML: {out_path}")
    if global_warnings:
        for w in global_warnings:
            print(f"CANH BAO: {w}")


if __name__ == "__main__":
    main()
