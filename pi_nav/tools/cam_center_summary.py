#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tổng hợp các mẫu "tâm tag ở ĐIỂM CHÍNH" -> đề xuất camera_extrinsic. CHỈ ĐỌC – KHÔNG ghi apriltag.yaml.

  python3 tools/cam_center_summary.py                       # moi data/<ngay>/cam_center_*.csv
  python3 tools/cam_center_summary.py --day 2026-11-19      # 1 ngay
  python3 tools/cam_center_summary.py --all                 # ke ca mau CHUA "giua anh" (|dx|,|dy| > 10 px)
  python3 tools/cam_center_summary.py --yaw-xe 1:180,3:-90,4:0    # yaw XE that khi do tung tag -> ra yaw extrinsic
  python3 tools/cam_center_summary.py --yaw-xe 180          # ca cac mau deu do o cung mot yaw xe
  python3 tools/cam_center_summary.py --obs data/2026-11-19/pose_091951_obs.csv   # soi lai phien --fit cu
  python3 tools/cam_center_summary.py --day 2026-11-21 --z-fixed 0.285 --x-fixed 0.137 --y-fixed 0 \\
          --xe-pose '091023:0.090,-0.013,89.32'   # ep x/y/z do thuoc, chi suy huong (buoc 9, 2026-11-21)

Phuong phap (nguoi dung chot 2026-11-19, thay `check_pose.py --fit` gan suy bien – cond 50..128):
  - roll, pitch, z: doc THANG tu PnP 1 tag khi tam tag trung DIEM CHINH (cx, cy) va cach tag ~1 m.
  - x = 0,137 m, y = 0 (DO THUOC 2026-11-21 - so 0,155 ngay 16/11 da BO; dung --x-fixed / --y-fixed).
  - yaw = yaw camera (PnP) - yaw xe that (nguoi dung can d_L = d_R toi tuong).
"""
import os
import sys
_PI_LINK = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))), "pi_link")
if _PI_LINK not in sys.path:
    sys.path.insert(0, _PI_LINK)
from agvlink.help_fmt import make_parser  # noqa: E402

import argparse
import csv
import glob
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
PI_NAV = os.path.dirname(HERE)
sys.path.insert(0, PI_NAV)
sys.path.insert(0, os.path.join(PI_NAV, "tagview"))

import cam_center                                       # noqa: E402
import check_pose                                       # noqa: E402
import tagdiag                                          # noqa: E402
from navconfig import ConfigError, load_config          # noqa: E402

EXT_X_M, EXT_Y_M = 0.137, 0.000       # DO THUOC 2026-11-21 (trung diem truc 2 banh -> tam mat kinh);
#                                      so 0,155 ngay 2026-11-16 da BO. y: lech ngang < 2 mm -> 0.
LEVEL_PITCH_DEG = -11.0               # thuoc thuy: camera ngua len 11 do (do tay 2026-11-21) – moc de so sanh
LEVEL_TOL_DEG = 1.5                   # lech hon muc nay -> nghi tag dan nghieng / z tag sai


def load_K(cfg):
    from cam_calib_loader import load_calibration       # ~/calibration_codes (chi doc) – localize da them sys.path
    return load_calibration(cfg.calibration_npz, size=cfg.image_size, undistorted=True,
                            require_verified=True).new_camera_matrix


def mean_std(v):
    a = np.asarray(v, dtype=float)
    return (float(a.mean()), float(a.std())) if a.size else (float("nan"), 0.0)


def mean_std_ang(v):
    """Trung binh goc (do) qua sin/cos + do lech chuan quanh trung binh do."""
    a = np.radians(np.asarray(v, dtype=float))
    m = math.degrees(math.atan2(float(np.sin(a).mean()), float(np.cos(a).mean())))
    d = [math.degrees(check_pose.geo.wrap_pi(math.radians(x - m))) for x in v]
    return m, float(np.std(d))


def summarize(rows):
    """-> {tag_id | 'TAT CA': {n, z, roll, pitch, dist, dxy}} voi moi muc = (trung binh, std)."""
    out = {}
    groups = {}
    for r in rows:
        groups.setdefault(r["tag_id"], []).append(r)
    groups["TAT CA"] = list(rows)
    for k, g in groups.items():
        out[k] = {"n": len(g), "z": mean_std([r["cam_z_m"] for r in g]),
                  "roll": mean_std_ang([r["roll_deg"] for r in g]),
                  "pitch": mean_std_ang([r["pitch_deg"] for r in g]),
                  "dist": mean_std([r["dist_m"] for r in g]),
                  "dxy": mean_std([math.hypot(r["dx_px"], r["dy_px"]) for r in g]),
                  "yaw": mean_std_ang([r["yaw_deg"] for r in g])}
    return out


def parse_yaw_xe(txt):
    """'180' -> {None: 180} (ap cho moi mau); '1:180,3:-90' -> {1: 180, 3: -90} (yaw XE that khi do tag do).
    Moi mau do o MOT huong xe khac nhau nen yaw chung chi dung khi that su do cung huong."""
    if txt is None:
        return None
    out = {}
    for part in str(txt).replace(";", ",").split(","):
        part = part.strip()
        if not part:
            continue
        if ":" in part:
            a, b = part.split(":", 1)
            out[int(a)] = float(b)
        else:
            out[None] = float(part)
    return out or None


def print_yaw(rows, yaw_xe):
    """yaw cua extrinsic = yaw CAMERA (PnP) - yaw XE that, tinh RIENG tung mau roi moi gop."""
    d = []
    for r in rows:
        y = yaw_xe.get(r["tag_id"], yaw_xe.get(None))
        if y is None:
            continue
        d.append((r, math.degrees(check_pose.geo.wrap_pi(math.radians(r["yaw_deg"] - y)))))
    if not d:
        print("  yaw_deg: ___        # --yaw-xe khong khop tag nao trong cac mau")
        return
    m, sd = mean_std_ang([v for _, v in d])
    print(f"  yaw_deg: {m:.2f}        # TB {len(d)} mau (±{sd:.2f}°): " +
          ", ".join(f"tag {r['tag_id']} {r['yaw_deg']:.2f}-{yaw_xe.get(r['tag_id'], yaw_xe.get(None)):.1f}"
                    f"={v:+.2f}" for r, v in d))
    if sd > 1.0:
        print(f"  # CANH BAO: cac mau khong thong nhat (±{sd:.2f}° > 1°) – kiem lai yaw XE da nhap cho tung tag")


# ------------------------------------------------------------------- ep do cao camera (--z-fixed) / --xe-pose
def fixed_cam_xyz(robot, x_m, y_m, z_m):
    """Pose xe THAT (x, y m; yaw do) + extrinsic x/y/z DO THUOC -> vi tri tam quang camera tren ban do."""
    Rz = check_pose.geo.rot_z(math.radians(robot[2]))
    return np.array([robot[0], robot[1], 0.0]) + Rz @ np.array([x_m, y_m, z_m], dtype=float)


def apply_geometry(rows, cfg, K, z_fixed=None, xe_pose=None, x_fixed=None, y_fixed=None):
    """Tinh lai pose camera tung mau theo bang tag HIEN TAI.

    z_fixed            -> ep do cao camera = z_fixed (m), suy lai goc nang tia ngam (pitch / roll).
    x_fixed / y_fixed  -> voi mau CO pose xe that (--xe-pose): co dinh CA x, y, z cua extrinsic theo so do
                          thuoc; vi tri camera khi do suy thang tu pose xe nen chi con HUONG phai suy
                          (yaw + pitch, roll), va in duoc phan du so voi PnP. Thieu x hoac y -> lay tu
                          gia tri suy ra cua che do z_fixed cho chinh mau do.
    Them vao moi dong: '_pnp' (PnP voi z tag hien tai), '_fix' (ket qua dung cho tong hop), '_mode'
    ('pnp' / 'z' / 'xyz'); cac cot roll/pitch/yaw/cam_* duoc thay bang gia tri '_fix'.
    -> (rows moi, so dong bo)"""
    want_xyz = x_fixed is not None or y_fixed is not None
    out, bo = [], 0
    for r in rows:
        tag = cfg.tags.get(r["tag_id"])
        pnp = cam_center.pose_from_row(r, tag, K) if tag is not None else None
        if pnp is None:
            bo += 1
            continue
        fix = pnp if z_fixed is None else cam_center.pose_from_row(r, tag, K, z_fixed)
        mode = "pnp" if z_fixed is None else "z"
        robot = match_xe_pose(r, xe_pose)
        if fix is not None and want_xyz and robot is not None:
            e = tagdiag.implied_extrinsic(dict(fix), (robot[0], robot[1], math.radians(robot[2])))
            X = e["x"] if x_fixed is None else float(x_fixed)
            Y = e["y"] if y_fixed is None else float(y_fixed)
            Z = e["z"] if z_fixed is None else float(z_fixed)
            at = cam_center.pose_from_row_at(r, tag, K, fixed_cam_xyz(robot, X, Y, Z))
            if at is not None:
                fix, mode = at, "xyz"
        if fix is None:
            bo += 1
            continue
        r2 = dict(r, _pnp=pnp, _fix=fix, _mode=mode)
        r2.update(cam_x_m=fix["x"], cam_y_m=fix["y"], cam_z_m=fix["z"],
                  roll_deg=fix["roll"], pitch_deg=fix["pitch"], yaw_deg=fix["yaw"])
        out.append(r2)
    return out, bo


def print_residuals(rows):
    """Phan du cua cac mau co vi tri camera CO DINH ('xyz'): PnP − co dinh (mm) + lech khoang cach."""
    pr = [r for r in rows if r.get("_mode") == "xyz"]
    if not pr:
        return
    print("Phan du vi tri camera – PnP TRU vi tri suy tu (pose xe that + extrinsic x/y/z do thuoc):")
    print(f"{'tag':>3} {'mau':>12} | {'dx':>7} {'dy':>7} {'dz':>7} {'|d|':>7} mm | {'d dist':>7} mm | "
          f"{'d pitch':>8} {'d roll':>7} do")
    for r in pr:
        f = r["_fix"]
        d = f["d_pos_mm"]
        stamp = r["file"].replace(cam_center.FILE_PREFIX, "").replace(".csv", "")
        print(f"{r['tag_id']:>3} {stamp:>12} | {d[0]:>+7.1f} {d[1]:>+7.1f} {d[2]:>+7.1f} "
              f"{f['d_pos_norm_mm']:>7.1f}    | {f['d_dist_mm']:>+7.1f}    | "
              f"{f['d_pitch_deg']:>+8.2f} {f['d_roll_deg']:>+7.2f}")
    mx = max(pr, key=lambda r: r["_fix"]["d_pos_norm_mm"])
    print(f"  Du lon nhat: tag {mx['tag_id']} {mx['_fix']['d_pos_norm_mm']:.1f} mm. Nguyen nhan kha di: "
          "sai so pose xe do thuoc, z / x / y tam tag trong yaml, co tag (168,5 mm) hoac chinh so do x_m."
          "\n  Du gan nhu KHONG doi huong suy ra (d pitch / d roll nho) -> du chi la mau thuan GIUA cac so do,"
          " khong phai loi cua phep suy huong.\n")


def parse_tags(txt):
    """'6,5,3' -> {6, 5, 3}; None -> None (dung moi tag)."""
    if txt is None:
        return None
    ids = {int(v) for v in str(txt).replace(";", ",").split(",") if v.strip()}
    return ids or None


def parse_xe_pose(txt):
    """'091023:0.090,-0.013,89.32;cam_center_204755.csv:0,0,0' -> {khoa: (x_m, y_m, yaw_deg)}.
    Khoa = ten file hoac HHMMSS (khop khi nam trong ten file)."""
    if txt is None:
        return None
    out = {}
    for part in str(txt).split(";"):
        part = part.strip()
        if not part:
            continue
        key, _, nums = part.partition(":")
        v = [float(x) for x in nums.replace(";", ",").split(",")]
        if len(v) != 3:
            raise ValueError(f"--xe-pose '{part}': can dung 3 so x,y,yaw")
        out[key.strip()] = (v[0], v[1], v[2])
    return out or None


def match_xe_pose(row, xe_pose):
    """-> (x, y, yaw_deg) neu dong nay co pose xe THAT, nguoc lai None."""
    if not xe_pose:
        return None
    f = row.get("file", "")
    for k, v in xe_pose.items():
        if k == f or k in f:
            return v
    return None


def implied_ext_rows(rows, xe_pose):
    """-> [(dong, extrinsic suy ra)] cho cac dong co pose xe that (dung pose camera da hieu chinh)."""
    out = []
    for r in rows:
        robot = match_xe_pose(r, xe_pose)
        if robot is None:
            continue
        cam = dict(r["_fix"])
        out.append((r, tagdiag.implied_extrinsic(cam, (robot[0], robot[1], math.radians(robot[2])))))
    return out


def print_fixed_table(rows, z_fixed, xe_pose=None, yaw_xe=None):
    """Bang tung mau: pitch PnP | pitch da hieu chinh | roll | yaw | x/y suy ra (neu co pose xe)."""
    zlab = "z do thuoc" if z_fixed is None else f"z ep {z_fixed:.3f} m"
    print(f"Tung mau ({zlab}; pitch moc thuoc thuy {LEVEL_PITCH_DEG:+.1f}°):")
    print(f"{'tag':>3} {'mau':>12} {'dist':>5} {'|d|px':>6} | {'z PnP':>6} | {'pitch PnP':>9} "
          f"{'pitch hc':>8} {'so moc':>7} | {'roll PnP':>8} {'roll hc':>7} | {'yaw cam':>8} "
          f"{'yaw ext':>7} | {'x suy':>6} {'y suy':>6}")
    lech = []
    for r in rows:
        pnp, fix = r["_pnp"], r["_fix"]
        stamp = r["file"].replace(cam_center.FILE_PREFIX, "").replace(".csv", "")
        d = fix["pitch"] - LEVEL_PITCH_DEG
        y_ext = ""
        if yaw_xe:
            yv = yaw_xe.get(r["tag_id"], yaw_xe.get(None))
            if yv is not None:
                y_ext = f"{math.degrees(check_pose.geo.wrap_pi(math.radians(fix['yaw'] - yv))):+.2f}"
        xs = ys = ""
        robot = match_xe_pose(r, xe_pose)
        if robot is not None:
            e = tagdiag.implied_extrinsic(dict(fix), (robot[0], robot[1], math.radians(robot[2])))
            xs, ys = f"{e['x']:.3f}", f"{e['y']:.3f}"
            y_ext = f"{e['yaw']:+.2f}"
        print(f"{r['tag_id']:>3} {stamp:>12} {r['dist_m']:>5.3f} {math.hypot(r['dx_px'], r['dy_px']):>6.1f} | "
              f"{pnp['z']:>6.3f} | {pnp['pitch']:>9.2f} {fix['pitch']:>8.2f} {d:>+7.2f} | "
              f"{pnp['roll']:>8.2f} {fix['roll']:>7.2f} | {fix['yaw']:>8.2f} {y_ext:>7} | {xs:>6} {ys:>6}")
        if abs(d) > LEVEL_TOL_DEG:
            lech.append((r["tag_id"], d))
    if lech:
        print(f"\nNGHI LECH (|pitch hc - {LEVEL_PITCH_DEG:+.1f}°| > {LEVEL_TOL_DEG}°): " +
              ", ".join(f"tag {t} ({d:+.2f}°)" for t, d in lech) +
              "\n  -> tag dan nghieng quanh truc ngang hoac z tam tag sai; do lai hoac LOAI khoi bo hieu chuan.")
    else:
        print(f"\nMoi tag deu nam trong ±{LEVEL_TOL_DEG}° so voi thuoc thuy – khong tag nao nghi dan nghieng.")
    pr = implied_ext_rows(rows, xe_pose)
    if pr:
        print("\nExtrinsic suy ra tu pose xe THAT (chi cac mau co --xe-pose):")
        for r, e in pr:
            print(f"  {r['file']} tag {r['tag_id']}: x {e['x']:+.4f}  y {e['y']:+.4f}  z {e['z']:.4f} m  "
                  f"roll {e['roll']:+.2f}  pitch {e['pitch']:+.2f}  yaw {e['yaw']:+.2f}°")
        dx = [e["x"] for _, e in pr]
        if abs(sum(dx) / len(dx) - EXT_X_M) > 0.010:
            print(f"  # LUU Y: x suy ra TB {sum(dx) / len(dx):.3f} m lech > 10 mm so voi so thuoc {EXT_X_M:.3f} m")
    print()


def print_summary(rows, yaw_xe=None, z_fixed=None, xe_pose=None, x_fixed=None, y_fixed=None):
    s = summarize(rows)
    print(f"{'nhom':>8} {'n':>3} | {'z (m)':>16} | {'roll (do)':>16} | {'pitch (do)':>16} | "
          f"{'dist (m)':>12} | {'|d| px':>10}")
    for k in sorted(s, key=lambda v: (v == "TAT CA", str(v))):
        q = s[k]
        lab = k if isinstance(k, str) else f"tag {k}"
        print(f"{lab:>8} {q['n']:>3} | {q['z'][0]:>8.4f} ±{q['z'][1]:>6.4f} | {q['roll'][0]:>8.2f} ±{q['roll'][1]:>6.2f} | "
              f"{q['pitch'][0]:>8.2f} ±{q['pitch'][1]:>6.2f} | {q['dist'][0]:>6.3f} ±{q['dist'][1]:>4.3f} | "
              f"{q['dxy'][0]:>5.1f} ±{q['dxy'][1]:>3.1f}")
    a = s["TAT CA"]
    if a["n"] < 3:
        print(f"\nCANH BAO: moi co {a['n']} mau (< 3 tag) – do them truoc khi sua yaml.")
    for nm, key, lim in (("z", "z", 0.015), ("roll", "roll", 1.0), ("pitch", "pitch", 1.0)):
        if a[key][1] > lim:
            print(f"CANH BAO: {nm} tan mac ±{a[key][1]:.3f} (> {lim}) – xem lai mau nao lech, do lai tag do.")
    print("\nDe xuat camera_extrinsic (TU CHEP vao pi_nav/config/apriltag.yaml – script KHONG ghi file):")
    print("camera_extrinsic:")
    pr = implied_ext_rows(rows, xe_pose)
    if x_fixed is not None or y_fixed is not None:
        if x_fixed is not None:
            print(f"  x_m: {x_fixed:.3f}        # DO THUOC (--x-fixed): trung diem truc 2 banh -> tam mat kinh")
        if y_fixed is not None:
            print(f"  y_m: {y_fixed:.3f}        # DO THUOC (--y-fixed): lech ngang tam kinh so voi giua than xe")
    elif pr:
        xs = mean_std([e["x"] for _, e in pr])
        ys = mean_std([e["y"] for _, e in pr])
        print(f"  x_m: {EXT_X_M:.3f}        # do thuoc; suy tu pose xe that: {xs[0]:.3f} (±{1000 * xs[1]:.0f} mm,"
              f" {len(pr)} mau) -> lech {1000 * (xs[0] - EXT_X_M):+.0f} mm")
        print(f"  y_m: {ys[0]:.3f}        # suy tu pose xe that ({len(pr)} mau, ±{1000 * ys[1]:.0f} mm);"
              f" so thuoc chua do -> CAN DO LAI")
    else:
        print(f"  x_m: {EXT_X_M:.3f}        # DO THUOC 2026-11-21 (so 0,155 cu da bo)")
        print(f"  y_m: {EXT_Y_M:.3f}        # giua than xe, lech ngang < 2 mm (do thuoc 2026-11-21)")
    if z_fixed is None:
        print(f"  z_m: {a['z'][0]:.3f}        # TB {a['n']} mau tam tag o diem chinh (±{1000 * a['z'][1]:.0f} mm)")
    else:
        print(f"  z_m: {z_fixed:.3f}        # DO THUOC (--z-fixed), khong lay tu PnP")
    print(f"  roll_deg: {a['roll'][0]:.2f}     # TB (±{a['roll'][1]:.2f}°)")
    print(f"  pitch_deg: {a['pitch'][0]:.2f}    # duong = chui xuong; TB (±{a['pitch'][1]:.2f}°)"
          f"{'; da hieu chinh theo z do thuoc' if z_fixed is not None else ''}")
    if pr:
        yw = mean_std_ang([e["yaw"] for _, e in pr])
        print(f"  yaw_deg: {yw[0]:.2f}        # suy tu pose xe that ({len(pr)} mau, ±{yw[1]:.2f}°)")
    elif yaw_xe is None:
        print("  yaw_deg: ___        # = yaw CAMERA (PnP) - yaw XE that, tinh rieng tung mau; chay lai voi"
              " --yaw-xe <tag>:<do>,... hoac --xe-pose")
        print("  # yaw camera do duoc: " + ", ".join(f"tag {r['tag_id']} {r['yaw_deg']:+.2f}°" for r in rows))
    else:
        print_yaw(rows, yaw_xe)


# ------------------------------------------------------------------------------------- soi lai phien --fit cu
def print_obs(path, cfg, K):
    """pose_*_obs.csv -> pitch / roll / z cua PnP tung diem + khoang cach tam tag toi (cx, cy). CHI DOC."""
    cx, cy = cam_center.principal_point(K)
    print(f"File : {path}\nDiem chinh (cx, cy) = {cx:.2f}, {cy:.2f} px (dung sai {cam_center.CENTER_TOL_PX:.0f} px)\n")
    print(f"{'diem':>4} {'tag':>3} | {'dx':>7} {'dy':>7} {'|d|':>7} px | {'giua anh':>8} | "
          f"{'z (m)':>7} {'roll':>7} {'pitch':>7} {'yaw':>8} | {'dist':>5} {'reproj':>6}")
    rows = []
    with open(os.path.expanduser(path), encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            tag = cfg.tags.get(int(r["tag_id"]))
            if tag is None:
                continue
            uv = np.array([[float(r[f"{c}_u"]), float(r[f"{c}_v"])] for c in check_pose.CORNERS])
            off = cam_center.center_offset(uv, K)
            cam = tagdiag.camera_pose_from_tag(uv, tag, K)
            if off is None or cam is None:
                continue
            giua = "GIUA ANH" if cam_center.is_centered(*off) else "-"
            print(f"{r['diem']:>4} {tag.id:>3} | {off[0]:>7.1f} {off[1]:>7.1f} {math.hypot(*off):>7.1f}    | "
                  f"{giua:>8} | {cam['z']:>7.4f} {cam['roll']:>7.2f} {cam['pitch']:>7.2f} {cam['yaw']:>8.2f} | "
                  f"{float(r['dist_m']):>5.2f} {cam['reproj']:>6.2f}")
            rows.append(cam)
    if not rows:
        print("(khong dong nao dung duoc)")
        return
    z = mean_std([c["z"] for c in rows])
    ro = mean_std_ang([c["roll"] for c in rows])
    pi_ = mean_std_ang([c["pitch"] for c in rows])
    print(f"\nTB {len(rows)} diem: z {z[0]:.4f} ±{z[1]:.4f} m · roll {ro[0]:.2f} ±{ro[1]:.2f}° · "
          f"pitch {pi_[0]:.2f} ±{pi_[1]:.2f}°")
    print("LUU Y: cac diem nay deu KHONG 'giua anh' (do theo cach cu) nen roll/pitch/z con tron voi x/y – "
          "chi de SO SANH, khong dung de sua yaml.")


def main():
    ap = make_parser(
        "cam_center_summary.py", "Tong hop mau cam_center_*.csv -> de xuat camera_extrinsic",
        dung=["python3 pi_nav/tools/cam_center_summary.py [tuy chon]"],
        vi_du=[("... --day 2026-11-19", "chi gop mau cua 1 ngay")],
        luu_y=["Chi doc; khong ghi apriltag.yaml."],
        xem_them=["check_pose.py --help"])
    ap.add_argument("--config", help="mac dinh pi_nav/config/apriltag.yaml")
    ap.add_argument("--data", default=check_pose.DATA_ROOT, help="thu muc data/ (mac dinh codes_AGV/data)")
    ap.add_argument("--day", help="chi 1 ngay, vd 2026-11-19")
    ap.add_argument("--all", action="store_true", help="ke ca mau chua 'giua anh'")
    ap.add_argument("--z-fixed", type=float, metavar="Z",
                    help="ep do cao tam ong kinh = Z (m, do thuoc) -> tinh lai pitch / roll tung mau"
                         " bang hinh hoc (z tam tag trong apriltag.yaml + khoang cach PnP)")
    ap.add_argument("--x-fixed", type=float, metavar="X",
                    help="ep x_m cua extrinsic = X (m, do thuoc); can --xe-pose – khi do vi tri camera"
                         " suy thang tu pose xe nen chi con huong (yaw / pitch / roll) phai suy")
    ap.add_argument("--y-fixed", type=float, metavar="Y", help="ep y_m cua extrinsic = Y (m, do thuoc); nhu --x-fixed")
    ap.add_argument("--tags", help="chi dung cac tag nay, vd '6,5,3'")
    ap.add_argument("--xe-pose", metavar="SPEC",
                    help="pose XE THAT cua mau: '<file|HHMMSS>:x,y,yaw[;...]' (m, m, do)"
                         " -> suy ra x_m / y_m / yaw_deg cua extrinsic")
    ap.add_argument("--yaw-xe", help="yaw XE that luc do: '<tag>:<do>,...' (hoac 1 so cho moi mau)"
                                    " -> tinh luon yaw cua extrinsic")
    ap.add_argument("--obs", help="soi lai 1 file pose_*_obs.csv (phien do theo cach cu)")
    a = ap.parse_args()
    try:
        cfg = load_config(a.config)
    except ConfigError as e:
        print("LOI cau hinh:\n  - " + "\n  - ".join(e.problems))
        return 2
    try:
        K = load_K(cfg)
    except Exception as e:                                  # noqa: BLE001
        print(f"LOI hieu chuan camera: {e}")
        return 2
    if a.obs:
        print_obs(a.obs, cfg, K)
        return 0
    pat = os.path.join(a.data, a.day or "*", cam_center.FILE_PREFIX + "*.csv")
    files = sorted(glob.glob(pat))
    rows = cam_center.read_samples(files)
    kept = rows if a.all else [r for r in rows if r["giua_anh"]]
    only = parse_tags(a.tags)
    if only is not None:
        n0 = len(kept)
        kept = [r for r in kept if r["tag_id"] in only]
        print(f"--tags {sorted(only)}: giu {len(kept)}/{n0} dong")
    print(f"Doc {len(files)} file ({pat}): {len(rows)} dong, dung {len(kept)} dong"
          f"{'' if a.all else f' (bo {len(rows) - len(kept)} dong chua giua anh)'}\n")
    if not kept:
        print("Chua co mau nao dung duoc. Tren trang :8083: can tam tag vao dau thap cam roi bam 'Ghi mau'.")
        return 1
    try:
        xe_pose = parse_xe_pose(a.xe_pose)
    except ValueError as e:
        print(f"LOI --xe-pose: {e}")
        return 2
    yaw_xe = parse_yaw_xe(a.yaw_xe)
    if (a.x_fixed is not None or a.y_fixed is not None) and not xe_pose:
        print("LOI: --x-fixed / --y-fixed can --xe-pose (phai biet pose XE THAT de suy vi tri camera).")
        return 2
    kept, bo = apply_geometry(kept, cfg, K, a.z_fixed, xe_pose, a.x_fixed, a.y_fixed)
    if bo:
        print(f"(bo {bo} dong: tag khong co trong bang tag hoac hinh hoc vo nghiem)\n")
    if not kept:
        print("Khong con dong nao dung duoc sau khi tinh lai hinh hoc.")
        return 1
    print_fixed_table(kept, a.z_fixed, xe_pose, yaw_xe)
    print_residuals(kept)
    print_summary(kept, yaw_xe, z_fixed=a.z_fixed, xe_pose=xe_pose, x_fixed=a.x_fixed, y_fixed=a.y_fixed)
    return 0


if __name__ == "__main__":
    sys.exit(main())
