# -*- coding: utf-8 -*-
"""HIỆU CHỈNH EXTRINSIC CÓ HƯỚNG DẪN (người dùng yêu cầu 2026-12-20) – lõi tính, KHÔNG I/O.

Khác `check_pose.py --fit` (tối thiểu hoá sai số CHIẾU LẠI 4 góc pixel): ở đây hàm mục tiêu là
SAI SỐ POSE – pose xe tính từ từng tag phải khớp pose người dùng đặt tay – vì tiêu chí nghiệm thu
của dự án là mm / độ của pose, không phải pixel. Có trọng số theo khoảng cách / góc nhìn và mất mát
Huber nên một tag lệch (dán xê dịch, nhầm toạ độ) không kéo cả bộ tham số.

Dùng cho mục "Hiệu chỉnh camera" của Agvtest: module này chỉ nhận quan sát đã thu được và trả số;
việc đọc camera, hỏi người dùng, ghi apriltag.yaml nằm ở nơi khác (`agvtest.py`, `ext_table.py`).
"""
from __future__ import annotations

import math
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import geometry as geo                                                  # noqa: E402

# ---- chọn điểm đặt xe ---------------------------------------------------------------------------
HUONG_DEG = (0, 90, 180, -90)        # đủ 4 hướng (yêu cầu của người dùng)
D_MIN_M, D_MAX_M = 0.6, 1.6          # tag phải nằm trong dải này mới tính là "dùng được" cho điểm đó
TAG_MIN = 2                          # mỗi điểm phải thấy >= 2 tag
N_MIN, N_MAX = 6, 8
GIAY_MOI_DIEM = 5.0                  # thời gian đứng yên ghi quan sát ở mỗi điểm

# ---- giải bình phương tối thiểu ----------------------------------------------------------------
# Quy đổi độ -> mm để gộp hai loại sai số vào một hàm mục tiêu: dùng ĐÚNG tỉ lệ tiêu chí nghiệm thu
# (filters.conf_ref_mm 30 mm / conf_ref_deg 2° => 15 mm cho mỗi độ).
K_DEG_MM = 15.0
HUBER_MM = 30.0                      # ngưỡng mất mát bền (mm): lệch lớn hơn bị giảm ảnh hưởng mạnh
LOAI_MM = 90.0                       # sau vòng 1: quan sát lệch hơn mức này bị LOẠI rồi giải lại vòng 2
BIEN_T_M = 0.06                      # x/y/z chỉ được rời số đo thước chừng này (thước ±5 mm + lề)
BIEN_GOC_DEG = 25.0                  # roll/pitch/yaw được rời số đang dùng chừng này
TOL_MM, TOL_DEG = 30.0, 2.0          # chỉ ĐỀ XUẤT ghi yaml khi RMS sau <= ngưỡng này
TEN_THAM_SO = ("x_m", "y_m", "z_m", "roll_deg", "pitch_deg", "yaw_deg")

_TEN_HUONG = {0: "+X (TOI TRUOC, 0 do)", 90: "+Y (SANG TRAI, 90 do)",
              180: "-X (QUAY LAI, 180 do)", -90: "-Y (SANG PHAI, -90 do)"}


def ten_huong(yaw_deg):
    return _TEN_HUONG.get(int(round(yaw_deg)), "%+.0f do" % yaw_deg)


class Diem:
    """Một điểm đặt xe bằng tay: tâm ô (i, j) + hướng mũi xe."""

    def __init__(self, ma, i, j, x_m, y_m, yaw_deg, tags):
        self.ma, self.i, self.j = ma, i, j
        self.x_m, self.y_m, self.yaw_deg = float(x_m), float(y_m), float(yaw_deg)
        self.tags = dict(tags)                  # {id tag: khoảng cách camera -> tag (m)}

    @property
    def pose(self):
        return (self.x_m, self.y_m, math.radians(self.yaw_deg))

    def canh_bao(self):
        """Dòng cảnh báo VIẾT HOA, đặt ở ĐẦU bước (người dùng yêu cầu)."""
        return ("\u26a0 DAT TAM TRUC BANH DUNG TAM O (%d, %d) TREN MAP = (%+.0f; %+.0f) mm, "
                "MUI XE HUONG %s" % (self.i, self.j, self.x_m * 1000, self.y_m * 1000,
                                     ten_huong(self.yaw_deg)))

    def mo_ta(self):
        ds = ", ".join("ID%d %.2f m" % (k, v) for k, v in sorted(self.tags.items()))
        return "o (%d, %d) %s; du doan thay %d tag: %s" % (self.i, self.j, ten_huong(self.yaw_deg),
                                                           len(self.tags), ds)


def tag_thay_duoc(cfg, K, robot, d_min=D_MIN_M, d_max=D_MAX_M):
    """{id tag: khoảng cách (m)} các tag lọt TRỌN khung ở tư thế `robot` và nằm trong dải khoảng cách.

    "Lọt trọn khung" dùng đúng `localize.danh_gia_tag` – không có bản sao thứ hai của phép kiểm đó."""
    from localize import danh_gia_tag                     # nhập muộn: kéo theo OpenCV / pupil_apriltags
    ra = {}
    for t in cfg.tags.values():
        if danh_gia_tag(cfg, K, robot, t)[0] != "tron":
            continue
        t_c, _ = geo.observe_tag(robot, cfg.extrinsic, (t.x, t.y, t.z), t.yaw)
        d = float(np.linalg.norm(t_c))
        if d_min <= d <= d_max:
            ra[t.id] = d
    return ra


def ung_vien(cfg, K, d_min=D_MIN_M, d_max=D_MAX_M, tag_min=TAG_MIN):
    """Mọi (tâm ô, hướng) thấy >= `tag_min` tag trong dải khoảng cách. Thứ tự CỐ ĐỊNH (i, j, hướng)."""
    nx, ny = cfg.grid_shape()
    ra = []
    for i in range(nx):
        for j in range(ny):
            if not cfg.cell_usable(i, j):
                continue
            x, y = cfg.cell_center(i, j)
            for yaw in HUONG_DEG:
                tags = tag_thay_duoc(cfg, K, (x, y, math.radians(yaw)), d_min, d_max)
                if len(tags) >= tag_min:
                    ra.append(Diem(0, i, j, x, y, yaw, tags))
    return ra


def _diem_tot(ds):
    """Trong một nhóm: nhiều tag trước, rồi tag gần giữa dải khoảng cách, rồi thứ tự ô (ổn định)."""
    giua = (D_MIN_M + D_MAX_M) / 2

    def khoa(d):
        return (-len(d.tags), sum(abs(v - giua) for v in d.tags.values()) / len(d.tags), d.i, d.j)
    return sorted(ds, key=khoa)


def chon_diem(cfg, K, n_min=N_MIN, n_max=N_MAX, **kw):
    """6–8 điểm: mỗi hướng ít nhất một điểm, rồi thêm điểm phủ thêm tag / trải rộng trên sàn.

    -> (danh sách Diem đã đánh số 1..n, lý do thiếu điểm hoặc "")."""
    uv = ung_vien(cfg, K, **kw)
    if not uv:
        return [], "khong tu the nao thay >= %d tag o %.1f..%.1f m" % (TAG_MIN, D_MIN_M, D_MAX_M)
    chon = []
    for yaw in HUONG_DEG:                                   # 1) mỗi hướng một điểm tốt nhất
        nhom = _diem_tot([d for d in uv if d.yaw_deg == yaw])
        if nhom:
            chon.append(nhom[0])
    while len(chon) < n_max:                                # 2) thêm điểm: ưu tiên tag mới + xa các điểm đã chọn
        da_co = set().union(*[set(d.tags) for d in chon]) if chon else set()

        def diem_so(d):
            moi = len(set(d.tags) - da_co)
            xa = min(math.hypot(d.x_m - c.x_m, d.y_m - c.y_m) for c in chon) if chon else 9.9
            return (-moi, -round(xa, 3), -len(d.tags), d.i, d.j, d.yaw_deg)
        con = [d for d in uv if all((d.i, d.j, d.yaw_deg) != (c.i, c.j, c.yaw_deg) for c in chon)]
        if not con:
            break
        chon.append(min(con, key=diem_so))
    chon.sort(key=lambda d: (HUONG_DEG.index(int(d.yaw_deg)) if int(d.yaw_deg) in HUONG_DEG else 9,
                             d.i, d.j))
    for k, d in enumerate(chon, 1):
        d.ma = k
    thieu = "" if len(chon) >= n_min else ("chi lap duoc %d diem (can >= %d)" % (len(chon), n_min))
    return chon, thieu


# ---- gom quan sát --------------------------------------------------------------------------------
# Quan sát được GIỮ dù `reject` = "do_cao": phép kiểm độ cao tag dùng chính extrinsic đang cần hiệu
# chỉnh (như `check_pose.measure` lenient=True). Các lý do loại khác là thật (nhầm ID, mờ, quá xiên).
LOAI_GIU = (None, "", "do_cao")


def gom_quan_sat(diem, khung, cfg):
    """Các khung đã dò ở MỘT điểm -> một quan sát / tag (trung vị t_c, n_c của các khung).

    `khung` = danh sách res["tags"] (dict của `localize.Localizer`). -> [dict quan sát]."""
    theo_tag = {}
    for tags in khung:
        for o in tags:
            if o.get("reject") not in LOAI_GIU or "t_c" not in o or o["id"] not in cfg.tags:
                continue
            theo_tag.setdefault(o["id"], []).append(o)
    ra = []
    for tid, ds in sorted(theo_tag.items()):
        t = cfg.tags[tid]
        t_c = np.median(np.array([o["t_c"] for o in ds], dtype=float), axis=0)
        n_c = np.median(np.array([o["n_c"] for o in ds], dtype=float), axis=0)
        n_c = geo.normal_towards_camera(n_c, t_c)
        ra.append({"diem": diem.ma, "that": diem.pose, "tag_id": tid,
                   "tag": (t.x, t.y, t.yaw), "t_c": t_c, "n_c": n_c,
                   "d_m": float(np.linalg.norm(t_c)), "view_deg": geo.view_angle_deg(t_c, n_c),
                   "so_khung": len(ds)})
    return ra


def thu_mau(loc, src, diem, cfg, giay=GIAY_MOI_DIEM, fps=2.0, dong_ho=time.monotonic, nghi=None):
    """Đứng yên ghi quan sát ở MỘT điểm trong `giay` giây. KHÔNG gửi lệnh nào cho xe.

    `nghi(giây)` (tuỳ chọn) để người gọi vừa chờ vừa đọc khung trạng thái xe.
    -> (quan sát của điểm, số khung đọc được)."""
    khung, n = [], 0
    het = dong_ho() + giay
    while dong_ho() < het:
        try:
            img, _ = src.read()
        except StopIteration:
            break
        if img is not None:
            n += 1
            khung.append(loc.process_raw(img, lenient=True)["tags"])
        if nghi:
            nghi(max(0.0, min(1.0 / max(fps, 0.1), het - dong_ho())))
    return gom_quan_sat(diem, khung, cfg), n


def trong_so(d_m, view_deg):
    """Sai số pose từ 1 tag lớn dần theo khoảng cách và theo độ xiên -> trọng số = cos(goc) / d."""
    return math.cos(math.radians(min(abs(view_deg), 85.0))) / max(float(d_m), 0.1)


def _pose_tu_obs(ds, ext):
    """Pose xe gộp từ các quan sát của MỘT điểm (trung vị, như check_pose.summarize)."""
    P = np.array([geo.robot_pose_from_tag(o["t_c"], o["n_c"], ext, *o["tag"])[:3] for o in ds])
    th = math.atan2(float(np.median(np.sin(P[:, 2]))), float(np.median(np.cos(P[:, 2]))))
    return float(np.median(P[:, 0])), float(np.median(P[:, 1])), th


def lech_theo_diem(obs, ext):
    """[{diem, n_tag, mm, deg}] – sai số pose của từng điểm với extrinsic `ext`."""
    theo = {}
    for o in obs:
        theo.setdefault(o["diem"], []).append(o)
    ra = []
    for ma in sorted(theo):
        ds = theo[ma]
        x, y, th = _pose_tu_obs(ds, ext)
        that = ds[0]["that"]
        ra.append({"diem": ma, "n_tag": len(ds), "mm": 1000 * math.hypot(x - that[0], y - that[1]),
                   "deg": math.degrees(geo.wrap_pi(th - that[2]))})
    return ra


def _tong(lech):
    mm = [q["mm"] for q in lech]
    dg = [abs(q["deg"]) for q in lech]
    return {"tb_mm": float(np.mean(mm)), "rms_mm": float(np.sqrt(np.mean(np.square(mm)))),
            "tb_deg": float(np.mean(dg)), "rms_deg": float(np.sqrt(np.mean(np.square(dg))))}


def _lech_obs(o, ext):
    """Lệch pose (mm) của RIÊNG một quan sát tag so với pose đặt tay."""
    x, y, _, _ = geo.robot_pose_from_tag(o["t_c"], o["n_c"], ext, *o["tag"])
    return 1000 * math.hypot(x - o["that"][0], y - o["that"][1])


def giai(obs, ext0, huber_mm=HUBER_MM, bien_t_m=BIEN_T_M, bien_goc_deg=BIEN_GOC_DEG,
         loai_mm=LOAI_MM):
    """Tìm (x, y, z, roll, pitch, yaw) làm sai số POSE nhỏ nhất. KHÔNG sửa cfg, KHÔNG ghi file.

    Hai vòng: vòng 1 giải với mất mát bền (Cauchy, ngưỡng `huber_mm`); quan sát nào còn lệch hơn
    `loai_mm` thì coi là tag dán xê dịch / toạ độ tag sai -> LOẠI và giải lại vòng 2. Điểm mất hết
    quan sát thì cũng mất khỏi bảng (báo trong `bo`).

    -> dict: p0, p, lech_truoc / lech_sau (từng điểm), truoc / sau (tổng), bo, dat (đủ tiêu chí ghi yaml)."""
    from scipy.optimize import least_squares
    p0 = np.array([float(ext0.t[0]), float(ext0.t[1]), float(ext0.t[2]), *ext0.rpy_deg])
    ra = {"ten": list(TEN_THAM_SO), "p0": [float(v) for v in p0], "n_obs": len(obs),
          "n_diem": len({o["diem"] for o in obs}), "huber_mm": huber_mm, "bo": []}
    if len(obs) < 3:
        ra["loi"] = "chi co %d quan sat tag (can >= 3)" % len(obs)
        return ra

    lo = np.array([p0[k] - (bien_t_m if k < 3 else bien_goc_deg) for k in range(6)])
    hi = np.array([p0[k] + (bien_t_m if k < 3 else bien_goc_deg) for k in range(6)])

    def mot_vong(ds):
        w = np.array([trong_so(o["d_m"], o["view_deg"]) for o in ds], dtype=float)
        w = w / float(np.median(w))

        def resid(p):
            ext = geo.Extrinsic(*p)
            r = []
            for o, wk in zip(ds, w):
                x, y, th, _ = geo.robot_pose_from_tag(o["t_c"], o["n_c"], ext, *o["tag"])
                r += [wk * 1000 * (x - o["that"][0]), wk * 1000 * (y - o["that"][1]),
                      wk * K_DEG_MM * math.degrees(geo.wrap_pi(th - o["that"][2]))]
            return np.array(r)
        sol = least_squares(resid, p0, bounds=(lo, hi), loss="cauchy", f_scale=huber_mm,
                            x_scale=[0.02, 0.02, 0.02, 1.0, 1.0, 1.0])
        return np.clip(sol.x, lo, hi)

    p = mot_vong(obs)
    lech1 = [_lech_obs(o, geo.Extrinsic(*p)) for o in obs]          # dict có numpy -> so bằng chỉ số
    giu = [k for k, v in enumerate(lech1) if v <= loai_mm]
    if len(giu) < len(obs) and len(giu) >= 3:
        ra["bo"] = [{"diem": obs[k]["diem"], "tag_id": obs[k]["tag_id"], "mm": lech1[k]}
                    for k in range(len(obs)) if k not in set(giu)]
        obs = [obs[k] for k in giu]
        p = mot_vong(obs)
    ext1 = geo.Extrinsic(*p)
    ra["p"] = [float(v) for v in p]
    ra["n_dung"] = len(obs)
    ra["lech_truoc"] = lech_theo_diem(obs, ext0)
    ra["lech_sau"] = lech_theo_diem(obs, ext1)
    ra["truoc"], ra["sau"] = _tong(ra["lech_truoc"]), _tong(ra["lech_sau"])
    ra["cham_bien"] = [TEN_THAM_SO[k] for k in range(6)
                       if min(abs(p[k] - lo[k]), abs(p[k] - hi[k])) < 1e-6]
    ra["dat"] = bool(ra["sau"]["rms_mm"] <= TOL_MM and ra["sau"]["rms_deg"] <= TOL_DEG)
    return ra


def bang(kq):
    """Các dòng chữ để in: tham số cũ | mới, sai số pose trước / sau từng điểm và tổng."""
    if "p" not in kq:
        return ["LOI: " + kq.get("loi", "khong giai duoc")]
    d = ["%d quan sat tag tu %d diem%s; mat mat ben %.0f mm; trong so = cos(goc nhin) / khoang cach"
         % (kq["n_obs"], kq["n_diem"],
            "" if not kq["bo"] else " (dung %d, LOAI %d)" % (kq["n_dung"], len(kq["bo"])),
            kq["huber_mm"]),
         "",
         "  tham so        cu        moi     doi",
         "  " + "-" * 40]
    for k, ten in enumerate(kq["ten"]):
        cu, moi = kq["p0"][k], kq["p"][k]
        d.append("  %-11s %8.4f %10.4f %+8.4f%s" % (ten, cu, moi, moi - cu,
                                                    "  (cham bien)" if ten in kq["cham_bien"] else ""))
    d += ["", "  diem  tag   lech TRUOC        lech SAU", "  " + "-" * 44]
    for a, b in zip(kq["lech_truoc"], kq["lech_sau"]):
        d.append("  %4s  %3d   %6.1f mm %+5.2f   %6.1f mm %+5.2f"
                 % (a["diem"], a["n_tag"], a["mm"], a["deg"], b["mm"], b["deg"]))
    t, s = kq["truoc"], kq["sau"]
    d += ["  " + "-" * 44,
          "  TONG       TB %5.1f mm %4.2f   TB %5.1f mm %4.2f" % (t["tb_mm"], t["tb_deg"],
                                                                  s["tb_mm"], s["tb_deg"]),
          "             RMS %4.1f mm %4.2f   RMS %4.1f mm %4.2f" % (t["rms_mm"], t["rms_deg"],
                                                                    s["rms_mm"], s["rms_deg"]),
          ""]
    d.append("DAT tieu chi ghi yaml (RMS <= %.0f mm, <= %.0f do)" % (TOL_MM, TOL_DEG) if kq["dat"]
             else "CHUA DAT tieu chi (%.0f mm / %.0f do): KHONG de xuat ghi yaml - do lai"
                  % (TOL_MM, TOL_DEG))
    if kq["bo"]:
        d.append("LOAI khoi phep giai (lech > %.0f mm - nghi tag doi cho / toa do tag sai): %s"
                 % (LOAI_MM, ", ".join("diem %s ID%d %.0f mm" % (b["diem"], b["tag_id"], b["mm"])
                                       for b in kq["bo"])))
    if kq["cham_bien"]:
        d.append("Luu y: %s cham bien cho phep (+-%.0f mm / +-%.0f do) - so do thuoc hoac bang tag "
                 "co the sai" % (", ".join(kq["cham_bien"]), BIEN_T_M * 1000, BIEN_GOC_DEG))
    return d
