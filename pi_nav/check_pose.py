#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Kiểm chứng định vị AprilTag + đo extrinsic camera.

Đặt xe tại các điểm đã đo bằng thước (tâm trục 2 bánh trên điểm, mũi xe theo hướng yaw), nhập toạ độ thật;
công cụ lấy N khung, in sai số x / y / yaw. Tiêu chí: <= 50 mm và <= 3° (đổi 03/12/2026; gốc 30 mm / 2°).

  python3 check_pose.py                               # hỏi từng điểm: "x_m y_m yaw_deg", Enter trống = xong
  python3 check_pose.py --points "0,0,90; 0,0,-90; 0,-0.5,0; -1,0,0"   # chọn điểm bằng localize.py --predict
  python3 check_pose.py --images <thư mục> --points "0,0,0"      # ảnh tĩnh (1 điểm)
  python3 check_pose.py --fit ~/codes_AGV/data/<ngày>/pose_<giờ>_obs.csv   # tính extrinsic từ >= 4 tư thế

Kết quả: ~/codes_AGV/data/<ngày>/pose_<giờ>.csv (mỗi điểm 1 dòng) và pose_<giờ>_obs.csv (góc tag thô, cho --fit).
"""
import os
import sys
_PI_LINK = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "pi_link")
if _PI_LINK not in sys.path:
    sys.path.insert(0, _PI_LINK)
from agvlink.help_fmt import make_parser  # noqa: E402

import argparse
import csv
import math
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import geometry as geo                                                           # noqa: E402
from localize import CamliveSource, ImageSource, Localizer, SourceError, fmt_tags  # noqa: E402
from navconfig import ConfigError, load_config                                   # noqa: E402

DATA_ROOT = os.path.join(os.path.dirname(HERE), "data")
TOL_MM, TOL_DEG = 50.0, 3.0          # đổi 03/12/2026 (gốc 30 mm / 2°) – sổ bàn giao
CORNERS = ("tl", "tr", "br", "bl")
OBS_FIELDS = ["diem", "x_that_m", "y_that_m", "yaw_that_deg",
              "x_kh_m", "y_kh_m", "yaw_kh_deg",
              "tag_id", "so_khung",
              "margin", "hamming", "view_deg", "dist_m", "rms_px"] + \
             [f"{c}_{a}" for c in CORNERS for a in ("u", "v")]


def parse_point(txt):
    v = [float(s) for s in txt.replace(",", " ").split()]
    if len(v) != 3:
        raise ValueError("can dung 3 so: x_m y_m yaw_deg")
    return v[0], v[1], math.radians(v[2])


def parse_actual_input(txt, plan_x_mm, plan_y_mm, plan_yaw_rad):
    """Tách chuỗi nhập toạ độ thực tại mỗi điểm đo.

    Trả (x_m, y_m, yaw_rad, skipped) hoặc raise ValueError nếu sai định dạng.
    - Rỗng: dùng toạ độ kế hoạch
    - "s" / "bo": bỏ qua điểm
    - "x_y": milimet, yaw giữ kế hoạch
    - "x_y_yaw": milimet + góc (độ)
    """
    s = txt.strip()
    if not s:
        return plan_x_mm / 1000, plan_y_mm / 1000, plan_yaw_rad, False
    if s.lower() in ("s", "bo"):
        return 0, 0, 0, True
    parts = [p for p in s.replace(",", " ").replace("_", " ").split() if p]
    try:
        vals = [float(p) for p in parts]
    except ValueError:
        raise ValueError(f"khong hieu '{s}' — nhap x_y (mm) hoac x_y_yaw (mm, do) hoac Enter/s/bo")
    if len(vals) == 2:
        return vals[0] / 1000, vals[1] / 1000, plan_yaw_rad, False
    if len(vals) == 3:
        return vals[0] / 1000, vals[1] / 1000, math.radians(vals[2]), False
    raise ValueError(f"can 2 hoac 3 so (mm, do), nhan {len(vals)}")


def measure(loc, src, n_frames, fps, timeout_s=30.0):
    """Lay n_frames khung THO (du pose co khop extrinsic hien tai hay khong).
    -> (ket qua co pose, {tag_id: [quan sat goc tho, ...]}).
    Quan sat goc duoc giu lai bat ke 'khong_khop' (rms chieu lai so voi extrinsic) hay 'ngoai_tuong'
    (pose ngoai ban do) vi hai loai nay PHU THUOC extrinsic dang can hieu chinh - khong duoc dung de
    loai du lieu dua vao --fit. Cac loai bi loai thuc su (hamming, margin, khong giai ma duoc, ...) khong
    co 'uv' tu dau (dat trong localize.py._solve_tag) nen van bi bo o day."""
    results, corners = [], {}
    n_read = 0
    t_end = time.monotonic() + timeout_s
    while n_read < n_frames and time.monotonic() < t_end:
        t0 = time.monotonic()
        try:
            img, _ = src.read()
        except StopIteration:
            break
        if img is not None:
            n_read += 1
            res = loc.process_raw(img, lenient=True)
            if res["pose"] is not None:
                results.append(res)
            for o in res["tags"]:
                if "uv" in o:
                    corners.setdefault(o["id"], []).append({**o, "frame_rms": res["rms"]})
        dt = 1.0 / fps - (time.monotonic() - t0)
        if dt > 0 and isinstance(src, CamliveSource):
            time.sleep(dt)
    return results, corners


def summarize(results):
    P = np.array([r["pose"] for r in results])
    x, y = float(np.median(P[:, 0])), float(np.median(P[:, 1]))
    th = math.atan2(float(np.median(np.sin(P[:, 2]))), float(np.median(np.cos(P[:, 2]))))
    std_mm = 1000 * float(np.sqrt(P[:, 0].var() + P[:, 1].var()))
    std_deg = math.degrees(float(np.std([geo.wrap_pi(a - th) for a in P[:, 2]])))
    return x, y, th, std_mm, std_deg


POSE_FIELDS = ["diem", "thoi_diem", "x_that_m", "y_that_m", "yaw_that_deg",
               "x_kh_m", "y_kh_m", "yaw_kh_deg", "so_khung", "tags", "x_do_m", "y_do_m",
               "yaw_do_deg", "dx_mm", "dy_mm", "sai_vi_tri_mm", "dyaw_deg", "std_mm", "std_deg", "sigma_du_doan_mm",
               "tin_cay", "rms_px", "dat"]


def record_point(i, truth, plan_row, results, corners):
    """Kết quả measure() tại điểm thứ i -> (dòng pose.csv, các dòng obs.csv, các dòng chữ để in).
    Dùng chung cho CLI (run_check) và trang tagview – không đổi định dạng file."""
    base = {"diem": i, "thoi_diem": time.strftime("%Y-%m-%d %H:%M:%S"), "x_that_m": truth[0],
            "y_that_m": truth[1], "yaw_that_deg": round(math.degrees(truth[2]), 3),
            **plan_row}
    obs_rows, msgs = [], []
    for tid, lst in sorted(corners.items()):
        uv_med = np.median(np.array([o["uv"] for o in lst]), axis=0)
        obs_rows.append({"diem": i, "x_that_m": truth[0], "y_that_m": truth[1],
                         "yaw_that_deg": round(math.degrees(truth[2]), 3),
                         **plan_row, "tag_id": tid, "so_khung": len(lst),
                         "margin": round(float(np.median([o["margin"] for o in lst])), 3),
                         "hamming": round(float(np.median([o.get("hamming", 0) for o in lst])), 2),
                         "view_deg": round(float(np.median([o["view"] for o in lst])), 2),
                         "dist_m": round(float(np.median([o["d"] for o in lst])), 3),
                         "rms_px": round(float(np.median([o["frame_rms"] for o in lst])), 3),
                         **{f"{c}_{ax}": round(float(uv_med[k, j]), 3)
                            for k, c in enumerate(CORNERS) for j, ax in enumerate(("u", "v"))}})
    if not results:
        n_corner_frames = sum(len(lst) for lst in corners.values())
        if n_corner_frames:
            msgs.append(f"   Pose chua khop extrinsic hien tai ({n_corner_frames} khung co goc tag tho, "
                        "da ghi vao *_obs.csv de --fit).")
            return {**base, "so_khung": 0, "dat": "RAW_ONLY"}, obs_rows, msgs
        msgs.append("   KHONG co khung nao thay tag hop le. Xem `localize.py --coverage`.")
        return {**base, "so_khung": 0, "dat": "KHONG_TAG"}, obs_rows, msgs
    x, y, th, std_mm, std_deg = summarize(results)
    ex, ey = 1000 * (x - truth[0]), 1000 * (y - truth[1])
    eyaw = math.degrees(geo.wrap_pi(th - truth[2]))
    epos = math.hypot(ex, ey)
    ok = epos <= TOL_MM and abs(eyaw) <= TOL_DEG
    last = results[-1]
    msgs.append(f"   {len(results)} khung, tag [{fmt_tags(last['tags'])}]")
    msgs.append(f"   do : x={x:+.3f} y={y:+.3f} m yaw={math.degrees(th):+.2f}°  (lap lai ±{std_mm:.1f} mm ±{std_deg:.2f}°, "
                f"du doan ±{last['sig_mm']:.0f} mm ±{last['sig_deg']:.1f}°)")
    msgs.append(f"   sai: dx={ex:+.1f} mm dy={ey:+.1f} mm (|.|={epos:.1f} mm) dyaw={eyaw:+.2f}°  ->  "
                f"{'DAT' if ok else 'KHONG DAT'}")
    row = {**base, "so_khung": len(results), "tags": " ".join(str(k) for k in sorted(corners)),
           "x_do_m": round(x, 4), "y_do_m": round(y, 4), "yaw_do_deg": round(math.degrees(th), 3),
           "dx_mm": round(ex, 1), "dy_mm": round(ey, 1), "sai_vi_tri_mm": round(epos, 1),
           "dyaw_deg": round(eyaw, 3), "std_mm": round(std_mm, 2), "std_deg": round(std_deg, 3),
           "sigma_du_doan_mm": round(last["sig_mm"], 1), "tin_cay": round(last["conf"], 3),
           "rms_px": round(last["rms"], 3), "dat": "DAT" if ok else "KHONG_DAT"}
    return row, obs_rows, msgs


def write_session(day_dir, stamp, rows, obs_rows):
    """Ghi pose_<stamp>.csv (+ pose_<stamp>_obs.csv nếu có góc tag) -> (đường dẫn pose, đường dẫn obs | None)."""
    os.makedirs(day_dir, exist_ok=True)
    out = os.path.join(day_dir, f"pose_{stamp}.csv")
    with open(out, "w", newline="", encoding="utf-8") as fh:
        wr = csv.DictWriter(fh, fieldnames=POSE_FIELDS)
        wr.writeheader()
        wr.writerows(rows)
    out_obs = None
    if obs_rows:
        out_obs = os.path.join(day_dir, f"pose_{stamp}_obs.csv")
        with open(out_obs, "w", newline="", encoding="utf-8") as fh:
            wr = csv.DictWriter(fh, fieldnames=OBS_FIELDS)
            wr.writeheader()
            wr.writerows(obs_rows)
    return out, out_obs


def run_check(a, cfg):
    try:
        loc = Localizer(cfg)
        src = ImageSource(a.images) if a.images else CamliveSource(cfg.camlive_url, cfg.image_size)
        src.check()
    except SourceError as e:
        print(f"LOI nguon anh: {e}")
        return 2
    except Exception as e:
        print(f"LOI hieu chuan: {e}")
        return 2
    points = [parse_point(p) for p in a.points.split(";") if p.strip()] if a.points else None
    day_dir = os.path.join(DATA_ROOT, time.strftime("%Y-%m-%d"))
    stamp = time.strftime("%H%M%S")
    rows, obs_rows = [], []
    is_tty = hasattr(sys.stdin, "isatty") and sys.stdin.isatty()
    print(f"Tieu chi: <= {TOL_MM:.0f} mm, <= {TOL_DEG:.0f}°. {a.frames} khung / diem. {cfg.extrinsic}")
    i = 0
    try:
        while True:
            plan = None
            if points is not None:
                if i >= len(points):
                    break
                plan = points[i]
                plan_x_mm = plan[0] * 1000
                plan_y_mm = plan[1] * 1000
                plan_yaw_deg = math.degrees(plan[2])
                if a.images:
                    truth = plan
                elif is_tty:
                    while True:
                        txt = input(
                            f"\n>> Diem {i + 1}/{len(points)}: ke hoach x={plan_x_mm:+.0f} y={plan_y_mm:+.0f} mm "
                            f"yaw={plan_yaw_deg:+.1f}°\n"
                            f"   Nhap toa do THUC (mm): x_y | x_y_yaw | Enter=dung ke hoach | s=bo qua: "
                        ).strip()
                        try:
                            x_m, y_m, yaw_rad, skipped = parse_actual_input(txt, plan_x_mm, plan_y_mm, plan[2])
                        except ValueError as e:
                            print(f"   {e}")
                            continue
                        if skipped:
                            break
                        dx = x_m * 1000 - plan_x_mm
                        dy = y_m * 1000 - plan_y_mm
                        dyaw = math.degrees(yaw_rad) - plan_yaw_deg
                        d_mm = math.hypot(dx, dy)
                        if txt.strip():
                            print(f"   -> Thuc: x={x_m * 1000:+.0f} y={y_m * 1000:+.0f} mm "
                                  f"yaw={math.degrees(yaw_rad):+.1f}° (lech {d_mm:.0f} mm, {dyaw:+.1f}° so voi KH)")
                        else:
                            print(f"   -> Dung toa do ke hoach.")
                        if d_mm > 200 and txt.strip():
                            confirm = input(f"   Lech {d_mm:.0f} mm > 200 mm — chac khong? (y/Enter=co, n=nhap lai): ").strip()
                            if confirm.lower() == "n":
                                continue
                        truth = (x_m, y_m, yaw_rad)
                        break
                    if skipped:
                        print(f"   Bo qua diem {i + 1}.")
                        i += 1
                        continue
                else:
                    truth = plan
                    print(f"\n>> Diem {i + 1}/{len(points)}: dung toa do ke hoach (khong co TTY).")
            else:
                txt = input(f"\n>> Diem {i + 1}: nhap 'x_m y_m yaw_deg' vi tri THAT cua xe (Enter trong = xong): ").strip()
                if not txt:
                    break
                try:
                    truth = parse_point(txt)
                except ValueError as e:
                    print(f"   {e}")
                    continue
            i += 1
            plan_row = {}
            if plan is not None:
                plan_row = {"x_kh_m": plan[0], "y_kh_m": plan[1],
                            "yaw_kh_deg": round(math.degrees(plan[2]), 3)}
            results, corners = measure(loc, src, a.frames, a.fps)
            row, obs, msgs = record_point(i, truth, plan_row, results, corners)
            obs_rows.extend(obs)
            rows.append(row)
            for m in msgs:
                print(m)
    except KeyboardInterrupt:
        print("\nDung theo yeu cau.")
    except EOFError:
        print("\nEOF — ket thuc nhap.")
    if not rows:
        return 1
    out, out_obs = write_session(day_dir, stamp, rows, obs_rows)
    print(f"\nDa ghi {len(rows)} diem -> {out}")
    if out_obs:
        print(f"Goc tag tho -> {out_obs}   (tinh extrinsic: python3 check_pose.py --fit {out_obs})")
    n_ok = sum(r["dat"] == "DAT" for r in rows)
    print(f"Tong ket: {n_ok}/{len(rows)} diem DAT")
    return 0 if n_ok == len(rows) else 1


def _expand_fit_paths(raw):
    """--fit nhận lặp lại hoặc phân cách bằng dấu phẩy -> danh sách đường dẫn."""
    paths = []
    for item in raw:
        paths.extend(p.strip() for p in item.split(",") if p.strip())
    return paths


def fit_extrinsic(cfg, fit_paths, fit_all=False, K=None):
    """Lõi --fit (dùng chung CLI và trang tagview): tìm extrinsic làm sai số chiếu lại nhỏ nhất, coi toạ độ xe nhập
    tay và toạ độ tag trong yaml là đúng. KHÔNG sửa cfg, KHÔNG ghi yaml. -> dict (n_obs = 0: không có quan sát)."""
    from scipy.optimize import least_squares
    if K is None:
        from cam_calib_loader import load_calibration
        K = load_calibration(cfg.calibration_npz, size=cfg.image_size, undistorted=True,
                             require_verified=True).new_camera_matrix
    poses, P, UV, pts, diem_of, frames_by_diem = [], [], [], set(), [], {}
    pose_of = {}
    diem_offset = 0
    for fp in fit_paths:
        local_max_diem = 0
        with open(os.path.expanduser(fp), encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                t = cfg.tags.get(int(r["tag_id"]))
                if t is None:
                    continue
                poses.append((float(r["x_that_m"]), float(r["y_that_m"]), math.radians(float(r["yaw_that_deg"]))))
                P.append(geo.tag_corners_map(t.x, t.y, t.z, t.yaw, t.size_m))
                UV.append(np.array([[float(r[f"{c}_u"]), float(r[f"{c}_v"])] for c in CORNERS]))
                orig_diem = int(r["diem"])
                local_max_diem = max(local_max_diem, orig_diem)
                d = str(orig_diem + diem_offset)
                pts.add(d)
                diem_of.append(d)
                pose_of[d] = poses[-1]
                frames_by_diem[d] = max(frames_by_diem.get(d, 0), int(float(r.get("so_khung", 0) or 0)))
        diem_offset += local_max_diem
    out = {"files": list(fit_paths), "n_obs": len(poses), "n_poses": len(pts), "fit_all": bool(fit_all),
           "names": ["x_m", "y_m", "z_m", "roll_deg", "pitch_deg", "yaw_deg"]}
    e0 = cfg.extrinsic
    p0 = np.array([e0.t[0], e0.t[1], e0.t[2], *e0.rpy_deg])
    out["p0"] = [float(v) for v in p0]
    if not poses:
        return out
    free = list(range(6)) if fit_all else [0, 1, 5]         # mặc định: x, y, yaw (3 tham số phẳng)

    def resid(v):
        p = p0.copy()
        p[free] = v
        ext = geo.Extrinsic(*p)
        return np.concatenate([(geo.project_points(pose, ext, K, Pm)[0] - uv).ravel()
                               for pose, Pm, uv in zip(poses, P, UV)])

    r0 = resid(p0[free])
    x_scale = [0.05 if i < 3 else 1.0 for i in free]
    sol = least_squares(resid, p0[free], x_scale=x_scale)
    p = p0.copy()
    p[free] = sol.x
    rms_before_row = np.sqrt(np.mean(r0.reshape(-1, 8) ** 2, axis=1))
    rms_after_row = np.sqrt(np.mean(sol.fun.reshape(-1, 8) ** 2, axis=1))
    per = []
    for d in sorted(set(diem_of), key=lambda v: int(v)):
        idx = [k for k, dd in enumerate(diem_of) if dd == d]
        per.append({"diem": d, "n_tag": len(idx), "frames": frames_by_diem[d],
                    "rms_before": math.sqrt(np.mean(rms_before_row[idx] ** 2)),
                    "rms_after": math.sqrt(np.mean(rms_after_row[idx] ** 2)),
                    "pose": [pose_of[d][0], pose_of[d][1], math.degrees(pose_of[d][2])]})
    try:                                    # số điều kiện của Jacobian (đã chuẩn hoá theo x_scale)
        sv = np.linalg.svd(sol.jac * np.asarray(x_scale), compute_uv=False)
        cond = float(sv[0] / sv[-1]) if sv[-1] > 0 else float("inf")
    except (np.linalg.LinAlgError, ValueError):
        cond = float("inf")
    out.update(free=free, p=[float(v) for v in p], per_point=per, cond=cond,
               rms_before=math.sqrt(np.mean(r0 ** 2)), rms_after=math.sqrt(np.mean(sol.fun ** 2)))
    return out


def run_fit(a, cfg):
    """Tìm extrinsic làm sai số chiếu lại nhỏ nhất, coi toạ độ xe nhập tay và toạ độ tag trong yaml là đúng."""
    fit_paths = _expand_fit_paths(a.fit)
    r = fit_extrinsic(cfg, fit_paths, a.fit_all)
    print(f"Doc {len(fit_paths)} file: {', '.join(os.path.basename(p) for p in fit_paths)}")
    if not r["n_obs"]:
        print("LOI: file khong co quan sat nao dung duoc")
        return 2
    p, p0, free = np.array(r["p"]), np.array(r["p0"]), r["free"]
    cfg.extrinsic = geo.Extrinsic(*p)          # chi trong bo nho tien trinh nay; file yaml van phai sua tay
    print("Theo tung tu the (diem):")
    for q in r["per_point"]:
        print(f"  diem {q['diem']}: {q['n_tag']} tag, {q['frames']} khung/tag  rms {q['rms_before']:.2f} -> "
              f"{q['rms_after']:.2f} px")
    print(f"TONG: {r['n_obs']} quan sat tag tu {r['n_poses']} tu the. rms chieu lai: "
          f"{r['rms_before']:.2f} px -> {r['rms_after']:.2f} px")
    if r["n_poses"] < 4:
        print(f"CANH BAO: chi co {r['n_poses']} tu the (< 4) – ket qua chua dang tin, do them.")
    print("De xuat camera_extrinsic (tu sua vao config/apriltag.yaml, ghi ngay + buoc do):")
    for i, nm in enumerate(r["names"]):
        mark = "" if i in free else "   (giu nguyen)"
        print(f"  {nm}: {p[i]:.4f}" + (f"   # truoc: {p0[i]:.4f}" if i in free else mark))
    print("Luu y: sai so toa do tag / vi tri dat xe cung bi don vao ket qua; sau khi sua, chay lai check_pose.py "
          "de kiem chung.")
    return 0


def main():
    ap = make_parser(
        "check_pose.py", "Kiem chung pose AprilTag / do extrinsic camera (chi doc)",
        dung=["python3 pi_nav/check_pose.py [tuy chon]"],
        vi_du=[("... --points \"0,0,0; 0.5,0,0\"", "do 2 diem da biet"),
               ("... --fit data/2026-11-19/pose_091951_obs.csv", "fit extrinsic tu file da do")],
        luu_y=["Khong ghi apriltag.yaml; chi in gia tri de nguoi dung tu sua."],
        xem_them=["plan_calib_poses.py --help", "pi_nav/README.md"])
    ap.add_argument("--config")
    ap.add_argument("--points", help='"x,y,yaw_deg; x,y,yaw_deg; ..." (m, do); bo trong = nhap tung diem')
    ap.add_argument("--frames", type=int, default=15, help="so khung moi diem")
    ap.add_argument("--fps", type=float, default=5.0)
    ap.add_argument("--images", help="thu muc / file anh GOC 640x480 thay cho camlive")
    ap.add_argument("--fit", metavar="OBS_CSV", action="append",
                    help="tinh extrinsic tu file pose_*_obs.csv (lap lai hoac phan cach bang dau phay)")
    ap.add_argument("--fit-all", action="store_true", help="--fit ca 6 tham so (mac dinh chi x, y, yaw)")
    a = ap.parse_args()
    try:
        cfg = load_config(a.config)
    except ConfigError as e:
        print("LOI cau hinh:\n  - " + "\n  - ".join(e.problems))
        return 2
    a.fps = max(1.0, min(10.0, a.fps))
    return run_fit(a, cfg) if a.fit is not None else run_check(a, cfg)


if __name__ == "__main__":
    rc = main()
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(rc)        # như Camtag: tránh segfault của pupil_apriltags lúc thoát
