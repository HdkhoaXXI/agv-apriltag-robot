# -*- coding: utf-8 -*-
"""Phiên hiệu chuẩn extrinsic trên trang tagview: MỖI TAG trong bảng tag 1 điểm (hiện 6 tag -> 6 điểm).

KHÔNG có logic đo / ghi file riêng: mọi thứ gọi lại check_pose.py –
  parse_actual_input (đọc toạ độ thực), measure (lấy N khung, lenient như CLI), record_point (dòng pose.csv +
  obs.csv), write_session (ghi file), fit_extrinsic (lõi --fit).
Một phiên web = MỘT cặp file data/<ngày>/pose_<HHMMSS>.csv + pose_<HHMMSS>_obs.csv, giống hệt 1 lệnh
`check_pose.py --points "<các điểm>"`: cột diem = số thứ tự điểm (1..N theo bảng tag), điểm bỏ qua không có dòng.
File được ghi lại sau MỖI lần chụp / bỏ qua (mất điện giữa phiên vẫn còn dữ liệu đã chụp).
"""
import math
import os
import sys
import threading
import time

import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
PI_NAV = os.path.dirname(HERE)
if PI_NAV not in sys.path:
    sys.path.insert(0, PI_NAV)

import check_pose                                    # noqa: E402
import plan_calib_poses as pcp                       # noqa: E402

FRAMES_DEFAULT, FRAMES_MIN, FRAMES_MAX = 30, 1, 60
CONFIRM_MM = 200            # như CLI: lệch kế hoạch > 200 mm phải xác nhận
DUP_MM, DUP_DEG = 50.0, 10.0  # 2 tư thế cách nhau < 50 mm và < 10° -> coi là trùng
COND_MAX = 1e4              # số điều kiện Jacobian (đã chuẩn hoá) vượt mức này -> bài toán suy biến
ST_TODO, ST_DONE, ST_SKIP, ST_RUN = "chua do", "da do", "bo qua", "dang chup"
CANCEL_PREFIX = "bo_"       # phiên bị HUỶ: 2 file đổi tên bo_pose_<HHMMSS>[_obs].csv (giữ lại, fit trên web bỏ qua)


def cancelled_path(path):
    """data/<ngày>/pose_X.csv -> data/<ngày>/bo_pose_X.csv"""
    d, b = os.path.split(path)
    return os.path.join(d, CANCEL_PREFIX + b)


def is_cancelled(path):
    return os.path.basename(str(path or "")).startswith(CANCEL_PREFIX)


# ------------------------------------------------------------------------------------- kế hoạch điểm đo
def build_plan(cfg, K, dist_m=1.0):
    """Dữ liệu trang điểm đo (cùng định dạng file calib_poses.html) từ plan_calib_poses.
    K: new_camera_matrix của Localizer đang dùng (cùng npz với plan_calib_poses.load_camera_intrinsics)."""
    tags, cam_x_m = pcp.load_tags_and_extrinsic(cfg.path)
    cam_ext = pcp.load_yaml(cfg.path)["camera_extrinsic"]
    w, h = cfg.image_size
    Kd = {"fx": float(K[0, 0]), "fy": float(K[1, 1]), "cx": float(K[0, 2]), "cy": float(K[1, 2]),
          "w": w, "h": h, "npz": cfg.calibration_npz}
    tuong = pcp.tuong_phong.tuong_dang_dung()
    khung = pcp.tuong_phong.khung_dang_dung()
    points = pcp.make_points(tags, dist_m, cam_x_m, tuong, khung)
    vis = pcp.compute_all_visibility(points, tags, cam_ext, Kd)
    return pcp.plan_data(points, tags, cam_ext, Kd, dist_m, vis, pcp.target_warnings(points, vis, cam_ext),
                         tuong, khung)


def ly_do(e):
    """Lý do ngắn (một dòng) khi lập kế hoạch lỗi, để hiện trên trang."""
    if isinstance(e, KeyError):
        return f"cấu hình thiếu trường {e.args[0] if e.args else '?'}"
    if isinstance(e, OSError):
        return f"không đọc được {os.path.basename(str(e.filename or 'tệp'))}"
    chu = " ".join(str(e).split()) or type(e).__name__
    return chu if len(chu) <= 160 else chu[:159] + "…"


def plan_cu(plan):
    """True: tường hoặc vùng chạy của bản đồ đang dùng đã đổi so với kế hoạch đang giữ."""
    return bool(plan) and (plan.get("walls") != pcp.tuong_phong.tuong_dang_dung()
                           or plan.get("run_poly") != pcp.tuong_phong.khung_dang_dung())


def truth_text(x_mm, y_mm, yaw_deg):
    """3 ô web -> chuỗi cho check_pose.parse_actual_input ('' = dùng kế hoạch). Thiếu 1 trong x / y -> ValueError."""
    x, y, yaw = (str(v).strip() if v is not None else "" for v in (x_mm, y_mm, yaw_deg))
    if bool(x) != bool(y):
        raise ValueError("can nhap CA x_mm va y_mm (hoac de trong ca hai = dung toa do ke hoach)")
    if not x:
        if yaw:
            raise ValueError("nhap yaw thi phai nhap ca x_mm, y_mm")
        return ""
    return " ".join(v for v in (x, y, yaw) if v)


# ------------------------------------------------------------------------------------- nguồn ảnh cho measure()
class StreamSource:
    """Khung GỐC mới từ MjpegReader (luồng camlive). read() chờ khung mới tối đa `wait_s`; các khung cách nhau
    >= 1/fps (mặc định 5 fps như `check_pose.py --fps 5`) để không lấy liền các khung gần như trùng nhau."""

    def __init__(self, reader, wait_s=2.0, on_frame=None, fps=5.0):
        self.reader, self.wait_s, self.on_frame = reader, wait_s, on_frame
        self.min_dt = 1.0 / max(0.5, float(fps))
        self.t_last = 0.0
        self.last_seq = reader.latest()[1]

    def read(self):
        dt = self.t_last + self.min_dt - time.monotonic()
        if dt > 0:
            time.sleep(dt)
        t_end = time.monotonic() + self.wait_s
        while time.monotonic() < t_end:
            jpg, seq, _ = self.reader.latest()
            if jpg is not None and seq != self.last_seq:
                self.last_seq = seq
                self.t_last = time.monotonic()
                img = cv2.imdecode(np.frombuffer(jpg, np.uint8), cv2.IMREAD_GRAYSCALE)   # như CamliveSource
                if img is None:
                    return None, "JPEG hong"
                if self.on_frame:
                    self.on_frame()
                return img, "camlive"
            time.sleep(0.01)
        return None, "cho khung qua lau"


class SimSource:
    """Giả lập: ảnh tổng hợp (đã khử méo) đúng tư thế xe nhập tay. Dùng với identity_remap()."""

    def __init__(self, cfg, render, robot, on_frame=None):
        self.img = render(cfg, robot)
        self.on_frame = on_frame

    def read(self):
        if self.on_frame:
            self.on_frame()
        time.sleep(0.02)
        return self.img.copy(), "sim"


def identity_remap(loc):
    """Giả lập: ảnh đã khử méo sẵn -> map remap đồng nhất để process_raw (như CLI) chạy được."""
    w, h = loc.size
    xs, ys = np.meshgrid(np.arange(w, dtype=np.float32), np.arange(h, dtype=np.float32))
    loc.map1, loc.map2 = np.dstack([xs, ys]), None
    return loc


# ------------------------------------------------------------------------------------- phiên
class CalibSession:
    def __init__(self, plan_points, data_root, frames=FRAMES_DEFAULT, now=None):
        """plan_points: danh sách điểm kế hoạch {tag_id, x_mm, y_mm, yaw_deg}, 1 điểm / tag, xếp theo ID tăng dần."""
        now = now or time.localtime()
        self.points = plan_points
        self.day_dir = os.path.join(data_root, time.strftime("%Y-%m-%d", now))
        self.stamp = time.strftime("%H%M%S", now)
        self.frames = clamp_frames(frames)
        self.status = [ST_TODO] * len(plan_points)
        self.rows, self.obs, self.info = {}, {}, {}
        self.files = (None, None)
        self.closed = False
        self.lock = threading.Lock()
        self.busy = None                                  # {idx, n, total} khi đang chụp
        self.last_msg = []
        self.cancelled = None                             # danh sách file bo_ sau khi huỷ

    def plan(self, idx):
        p = self.points[idx]
        return p["x_mm"] / 1000, p["y_mm"] / 1000, math.radians(p["yaw_deg"])

    def resolve_truth(self, idx, x_mm, y_mm, yaw_deg):
        """-> (truth (x_m, y_m, yaw_rad), lệch so với kế hoạch mm). Dùng check_pose.parse_actual_input như CLI."""
        px, py, pyaw = self.plan(idx)
        x, y, yaw, skipped = check_pose.parse_actual_input(truth_text(x_mm, y_mm, yaw_deg), px * 1000, py * 1000, pyaw)
        if skipped:
            raise ValueError("khong hieu toa do")
        return (x, y, yaw), math.hypot(x - px, y - py) * 1000

    def capture(self, idx, truth, loc, src, fps=5.0):
        """Đo điểm idx (0..5) tại toạ độ thực `truth` bằng check_pose.measure + record_point, ghi lại file."""
        if self.closed:
            raise RuntimeError("phien da ket thuc")
        px, py, pyaw = self.plan(idx)
        plan_row = {"x_kh_m": px, "y_kh_m": py, "yaw_kh_deg": round(math.degrees(pyaw), 3)}   # như CLI --points
        with self.lock:
            self.status[idx] = ST_RUN
        try:
            results, corners = check_pose.measure(loc, src, self.frames, fps)
            row, obs, msgs = check_pose.record_point(idx + 1, truth, plan_row, results, corners)
        except Exception:
            with self.lock:
                self.status[idx] = ST_DONE if (idx + 1) in self.rows else ST_TODO
            raise
        rms = row.get("rms_px")
        if rms is None and obs:
            rms = float(np.median([o["rms_px"] for o in obs]))
        with self.lock:
            self.rows[idx + 1], self.obs[idx + 1] = row, obs
            self.status[idx] = ST_DONE
            self.info[idx + 1] = {"tags": sorted(corners), "so_khung": max((len(v) for v in corners.values()), default=0),
                                  "so_khung_pose": len(results), "rms": rms, "dat": row["dat"],
                                  "truth": [truth[0] * 1000, truth[1] * 1000, math.degrees(truth[2])]}
            self.last_msg = [m.strip() for m in msgs]
            self._write()
        return row

    def skip(self, idx):
        if self.closed:
            raise RuntimeError("phien da ket thuc")
        with self.lock:
            self.status[idx] = ST_SKIP
            self.rows.pop(idx + 1, None)          # như CLI: điểm bỏ qua không có dòng nào
            self.obs.pop(idx + 1, None)
            self.info.pop(idx + 1, None)
            self._write()

    def _write(self):
        rows = [self.rows[k] for k in sorted(self.rows)]
        obs = [o for k in sorted(self.obs) for o in self.obs[k]]
        if rows:
            self.files = check_pose.write_session(self.day_dir, self.stamp, rows, obs)
        else:                                     # như CLI: không có điểm nào -> không có file
            for f in self.files:
                if f and os.path.exists(f):
                    os.remove(f)
            self.files = (None, None)
        if self.files[0] and not self.files[1]:   # trước có obs, giờ hết (bỏ qua hết) -> xoá obs cũ của phiên
            old = os.path.join(self.day_dir, f"pose_{self.stamp}_obs.csv")
            if os.path.exists(old):
                os.remove(old)

    def end(self):
        with self.lock:
            self.closed = True
        return self.files

    def cancel(self):
        """Huỷ phiên. KHÔNG xoá file: đổi tên pose_X.csv / pose_X_obs.csv -> bo_pose_X.csv / bo_pose_X_obs.csv.
        Kiểm tra hết đích trước khi đổi (không bao giờ ghi đè file có sẵn). -> danh sách đường dẫn mới."""
        with self.lock:
            if self.busy:
                raise RuntimeError("dang chup, cho xong")
            src = [f for f in self.files if f and os.path.exists(f)]
            for f in src:
                if os.path.exists(cancelled_path(f)):
                    raise FileExistsError(f"{cancelled_path(f)} da ton tai - khong ghi de, chua doi ten file nao")
            out = []
            for f in src:
                os.rename(f, cancelled_path(f))
                out.append(cancelled_path(f))
            self.closed = True
            self.files = (None, None)
            self.cancelled = out
            return out

    def state(self):
        with self.lock:
            return {"stamp": self.stamp, "day_dir": self.day_dir, "frames": self.frames, "closed": self.closed,
                    "files": list(self.files), "busy": self.busy, "last_msg": self.last_msg,
                    "points": [{"diem": i + 1, "tag_id": p["tag_id"], "status": self.status[i],
                                **(self.info.get(i + 1) or {})} for i, p in enumerate(self.points)]}


def clamp_frames(n):
    try:
        n = int(n)
    except (TypeError, ValueError):
        n = FRAMES_DEFAULT
    return max(FRAMES_MIN, min(FRAMES_MAX, n))


# ------------------------------------------------------------------------------------- fit
def fit(cfg, obs_path, K=None, rms_max=None):
    """Gọi đúng check_pose.fit_extrinsic với --fit-all trên obs.csv của phiên -> dict + cảnh báo + khối yaml.
    File bo_ (phiên đã huỷ) -> ValueError, không bao giờ fit."""
    if is_cancelled(obs_path):
        raise ValueError(f"{os.path.basename(obs_path)}: file phien da HUY (tien to {CANCEL_PREFIX}) - khong dung de fit")
    r = check_pose.fit_extrinsic(cfg, [obs_path], fit_all=True, K=K)
    rms_max = float(cfg.filters["joint_max_rms_px"] if rms_max is None else rms_max)
    r["warnings"] = fit_warnings(r, rms_max)
    if r.get("cond") is not None and not math.isfinite(r["cond"]):
        r["cond"] = None                         # JSON không có Infinity (cảnh báo đã ghi ở trên)
    r["cli"] = f"cd ~/codes_AGV/pi_nav && python3 check_pose.py --fit {obs_path} --fit-all"
    if r.get("p"):
        r["yaml"] = yaml_block(r)
    return r


def fit_warnings(r, rms_max):
    w = []
    if not r.get("n_obs"):
        return ["file khong co quan sat nao dung duoc"]
    if r["n_poses"] < 4:
        w.append(f"chi co {r['n_poses']} tu the (< 4) - ket qua chua dang tin, do them")
    bad = [q for q in r["per_point"] if q["rms_after"] > rms_max]
    if bad:
        w.append("rms sau fit > %.0f px tai diem %s - toa do nhap / tag / anh co van de"
                 % (rms_max, ", ".join(f"{q['diem']} ({q['rms_after']:.1f})" for q in bad)))
    per = r["per_point"]
    dups = [(a["diem"], b["diem"]) for i, a in enumerate(per) for b in per[i + 1:]
            if math.hypot(a["pose"][0] - b["pose"][0], a["pose"][1] - b["pose"][1]) * 1000 < DUP_MM
            and abs((a["pose"][2] - b["pose"][2] + 180) % 360 - 180) < DUP_DEG]
    if dups:
        w.append("tu the trung nhau (cach < %.0f mm, < %.0f°): %s - bai toan thieu dieu kien (ill-conditioned)"
                 % (DUP_MM, DUP_DEG, ", ".join(f"{a}&{b}" for a, b in dups)))
    if r.get("cond") is not None and not (r["cond"] < COND_MAX):
        w.append(f"so dieu kien Jacobian {r['cond']:.3g} >= {COND_MAX:.0e} - tham so khong xac dinh duoc "
                 "(ill-conditioned): them tu the khac huong / khac vi tri")
    return w


def yaml_block(r):
    p, p0 = r["p"], r["p0"]
    lines = [f"# fit {time.strftime('%Y-%m-%d')} tren trang tagview: {os.path.basename(r['files'][0])}, "
             f"{r['n_poses']} tu the, rms {r['rms_after']:.2f} px (--fit --fit-all)",
             "camera_extrinsic:"]
    for nm, v, v0 in zip(r["names"], p, p0):
        lines.append(f"  {nm}: {v:.4f}    # truoc: {v0:.4f}")
    return "\n".join(lines)
