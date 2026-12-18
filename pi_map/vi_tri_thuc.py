# -*- coding: utf-8 -*-
"""Khối "Vị trí thực tế" của thẻ Điều khiển: số đo thước, sổ CSV, thống kê sai số, cảnh báo ngoài vùng ESP.

Phép tính bốn số đo bánh dùng CHUNG ``pi_nav/tagview/place_log.py`` (mục "Đặt xe theo bảng tag" của Agvtag).
Chỉ TÍNH và HIỂN THỊ: không đổi tham số nào, không mở esp.sock (đặt pose đi qua ``esp_ctl.py``).
Ghi duy nhất ``data/<ngày>/vi_tri_thuc.csv``; đọc thêm ``do_lo_trinh.csv``.

HAI NGHĨA KHÁC NHAU: ``cam_xe_*`` (vi_tri_thuc.csv, từ POSE) là TÂM XE theo camera; ``cam_x/y`` của do_lo_trinh.csv
(Agvtag) là VỊ TRÍ CAMERA, phải lùi lại theo extrinsic mới so được với thước (đo ở tâm trục).
"""
from __future__ import annotations

import csv
import io
import json
import math
import os
import sys
import threading
import time
from pathlib import Path

import yaml

_TAGVIEW = str(Path(__file__).resolve().parent.parent / "pi_nav" / "tagview")
if _TAGVIEW not in sys.path:
    sys.path.append(_TAGVIEW)                  # cuối danh sách: không che app.py của pi_map
import place_log                                                      # noqa: E402

TEN = "vi_tri_thuc.csv"
NGUON_TEP = (TEN, place_log.TEP["moc"])
COT = ("gio,luot,huong_kh_deg,Lx,Ly,Rx,Ry,tuong_x,tuong_y,rong_banh_mm,kc_banh_mm,x_that,y_that,th_that,"
       "x_web,y_web,th_web,cam_xe_x,cam_xe_y,cam_xe_yaw,tag_dung,dist_m,nguon_pose,ghi_chu").split(",")
HUONG_LECH_DEG = 30.0                          # hướng tính được lệch hướng khai quá ngần này -> nhắc xem lại bánh
CAM_MOI_S = place_log.POSE_MOI_S               # POSE cũ hơn ngần này -> coi như không có camera
CHU_KY_S = 2.0
DAI = ("<1,2 m", "1,2–1,6 m", ">1,6 m")


# ------------------------------------------------------------------------------------------- camera
def camera_moi(thu_muc, now=None):
    """POSE mới nhất localize đã gửi (pose_last.json cạnh esp.sock) -> dict, hoặc None nếu cũ / không có toạ độ."""
    try:
        p = json.loads((Path(thu_muc) / "pose_last.json").read_text(encoding="utf-8"))["pose"][-1]
        tuoi = (now or time.time()) - p["t"]
        if tuoi > CAM_MOI_S or "x_mm" not in p:
            return None
        tags = p.get("tags") or []
        return {"x_mm": p["x_mm"], "y_mm": p["y_mm"], "yaw_deg": p["yaw_deg"], "tuoi_s": round(tuoi, 1),
                "tags": " ".join(str(t[0]) for t in tags), "dist_m": min((t[1] for t in tags), default="")}
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        return None


# ------------------------------------------------------------------------------------------- đo, ghi
def do_thuc_te(do, huong_deg, wall, rong=place_log.RONG_MM):
    """-> (kết quả, [cảnh báo]). `do` = (Lx, Ly, Rx, Ry); `huong_deg` = hướng mũi người đo khai."""
    kq = place_log.tinh(do, wall, (0.0, 0.0, float(huong_deg)), rong)
    canh = []
    if kq["lech_banh"]:
        canh.append(f"hai điểm đo cách {kq['kc_banh_mm']} mm, bề rộng {rong:g} mm")
    if abs(kq["sai_huong_deg"]) > HUONG_LECH_DEG:
        canh.append(f"hướng tính {kq['th_that']}° khác hướng mũi {float(huong_deg):g}°: xem lại bánh trái / phải")
    return {"x_that": kq["x_that"], "y_that": kq["y_that"], "th_that": kq["th_that"],
            "kc_banh_mm": kq["kc_banh_mm"]}, canh


def ghi(root, do, huong_deg, wall, web=None, cam=None, luot="", ghi_chu="", rong=place_log.RONG_MM):
    """Ghi một dòng. web = (x_mm, y_mm, th_deg) odometry hoặc None; cam = kết quả `camera_moi`."""
    kq, canh = do_thuc_te(do, huong_deg, wall, rong)
    row = dict.fromkeys(COT, "")
    row.update(kq, gio=time.strftime("%H:%M:%S"), luot=str(luot)[:20], ghi_chu=str(ghi_chu)[:200],
               huong_kh_deg=round(float(huong_deg), 1), tuong_x=round(wall[0]), tuong_y=round(wall[1]),
               rong_banh_mm=round(rong), nguon_pose="NOFIX")
    row.update(zip(place_log.DO, (round(float(v)) for v in do)))
    if web:
        row.update(x_web=round(web[0]), y_web=round(web[1]), th_web=round(web[2], 1))
    if cam:
        row.update(cam_xe_x=cam["x_mm"], cam_xe_y=cam["y_mm"], cam_xe_yaw=cam["yaw_deg"], tag_dung=cam["tags"],
                   dist_m=cam["dist_m"], nguon_pose="POSE")
    path = Path(root) / time.strftime("%Y-%m-%d") / TEN
    path.parent.mkdir(parents=True, exist_ok=True)
    moi = not path.exists()
    with open(path, "a", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, COT, lineterminator="\n")
        if moi:
            w.writeheader()
        w.writerow(row)
    return row, canh


# ------------------------------------------------------------------------------------------- thống kê
def _so(v):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def _dai(d):
    d = _so(d)
    return "không rõ" if d is None else DAI[0] if d < 1.2 else DAI[1] if d <= 1.6 else DAI[2]


def doc_extrinsic(cfg_path):
    """(x_mm, y_mm) của camera so tâm trục, theo apriltag.yaml; None nếu không đọc được."""
    try:
        with open(cfg_path, encoding="utf-8") as fh:
            e = yaml.safe_load(fh)["camera_extrinsic"]
        return float(e["x_m"]) * 1000.0, float(e["y_m"]) * 1000.0
    except (OSError, KeyError, TypeError, ValueError, yaml.YAMLError):
        return None


def tam_xe(cam_x, cam_y, yaw_deg, ext):
    """Vị trí camera + hướng xe -> tâm trục."""
    c, s = math.cos(math.radians(yaw_deg)), math.sin(math.radians(yaw_deg))
    return cam_x - (c * ext[0] - s * ext[1]), cam_y - (s * ext[0] + c * ext[1])


def mau(row, ten_tep, ext=None):
    """Một dòng CSV -> [(nguồn, sai vị trí mm | None, sai hướng độ | None, tag, dải)]."""
    if ten_tep == TEN:
        that = [_so(row.get(k)) for k in ("x_that", "y_that", "th_that")]
    else:
        that = [_so(row.get(k)) for k in ("x_thuoc_mm", "y_thuoc_mm", "huong_thuoc_deg")]
    tag = "+".join(str(row.get("tag_dung") or "").split()) or "không rõ tag"
    ra = []
    cam = ("cam_xe_x", "cam_xe_y", "cam_xe_yaw") if ten_tep == TEN else ("cam_x", "cam_y", "cam_yaw")
    for nguon, cot in (("odometry", ("x_web", "y_web", "th_web")), ("camera", cam)):
        x, y, th = (_so(row.get(k)) for k in cot)
        if nguon == "camera" and ten_tep != TEN:             # do_lo_trinh ghi vị trí CAMERA
            x, y = tam_xe(x, y, th, ext) if ext and None not in (x, y, th) else (None, None)
        vt = math.hypot(x - that[0], y - that[1]) if None not in (x, y, that[0], that[1]) else None
        h = place_log.wrap_deg(th - that[2]) if None not in (th, that[2]) else None
        if vt is not None or h is not None:
            ra.append((nguon, vt, h, tag, _dai(row.get("dist_m"))))
    return ra


def _tom(ds):
    if not ds:
        return {"n": 0, "tb": "", "rms": "", "max": ""}
    n = len(ds)
    return {"n": n, "tb": round(sum(ds) / n, 1), "rms": round(math.sqrt(sum(v * v for v in ds) / n), 1),
            "max": round(max(abs(v) for v in ds), 1)}


def thong_ke(ds):
    """[(nguồn, vt, hướng, tag, dải)] -> các dòng: toàn bộ, theo tag, theo dải khoảng cách."""
    ra = []
    for nhom, khoa in (("tất cả", lambda m: ""), ("tag", lambda m: m[3]), ("khoảng cách", lambda m: m[4])):
        for gia_tri in sorted({khoa(m) for m in ds}):
            for nguon in ("odometry", "camera"):
                chon = [m for m in ds if m[0] == nguon and khoa(m) == gia_tri]
                if not chon:
                    continue
                vt = _tom([m[1] for m in chon if m[1] is not None])
                h = _tom([m[2] for m in chon if m[2] is not None])
                ra.append(dict({"nhom": nhom, "gia_tri": gia_tri, "nguon": nguon},
                               **{"vt_" + k: v for k, v in vt.items()}, **{"huong_" + k: v for k, v in h.items()}))
    return ra


COT_TK = ["nhom", "gia_tri", "nguon"] + [p + k for p in ("vt_", "huong_") for k in ("n", "tb", "rms", "max")]


def tk_csv(dong):
    fh = io.StringIO()
    w = csv.DictWriter(fh, COT_TK, lineterminator="\n")
    w.writeheader()
    w.writerows(dong)
    return fh.getvalue()


class ThongKe:
    """Tính lại khi một tệp số đo đổi. `lay()` gọi được trực tiếp; `start()` thêm luồng nền trong agv-map."""

    def __init__(self, root, cfg_path=None):
        self.root = Path(root)
        self.cfg_path = cfg_path
        self._lk = threading.Lock()
        self._khoa = None
        self._kq = {"dong": [], "n_dong": 0, "luc": ""}
        self._dung = threading.Event()

    def _tep(self):
        return sorted(p for ten in NGUON_TEP for p in self.root.glob("*/" + ten))

    def lay(self):
        with self._lk:
            try:
                tep = self._tep()
                ext = doc_extrinsic(self.cfg_path) if self.cfg_path else None
                khoa = [ext] + [(str(p), s.st_mtime_ns, s.st_size) for p, s in ((p, os.stat(p)) for p in tep)]
                if khoa != self._khoa:
                    ds, n = [], 0
                    for p in tep:
                        with open(p, encoding="utf-8", newline="") as fh:
                            for row in csv.DictReader(fh):
                                m = mau(row, p.name, ext)
                                n += bool(m)
                                ds += m
                    self._kq = {"dong": thong_ke(ds), "n_dong": n, "luc": time.strftime("%H:%M:%S")}
                    self._khoa = khoa
            except (OSError, ValueError, csv.Error) as e:
                return dict(self._kq, loi=str(e))
            return self._kq

    def start(self):
        def vong():
            while not self._dung.wait(CHU_KY_S):
                self.lay()
        threading.Thread(target=vong, name="thong-ke-vi-tri", daemon=True).start()
        return self

    def stop(self):
        self._dung.set()


# ------------------------------------------------------------------------------------------- vùng ESP cho chạy
def canh_ngoai_vung(x, y, bounds, le):
    """"" nếu tâm xe cách cả 4 biên firmware >= `le` mm, ngược lại một dòng cảnh báo."""
    if (bounds["x_min_mm"] + le <= x <= bounds["x_max_mm"] - le
            and bounds["y_min_mm"] + le <= y <= bounds["y_max_mm"] - le):
        return ""
    return f"Pose ({round(x)}, {round(y)}) ngoài vùng ESP cho chạy"
