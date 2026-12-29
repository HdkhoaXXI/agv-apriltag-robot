# -*- coding: utf-8 -*-
"""Mẫu hiệu chuẩn extrinsic của 3 cách: tính từ góc tag, lưu / đọc / xoá trong data/<ngày>/hieu_chuan_ext.csv.

Một dòng CSV = một tag của một mẫu; các dòng cùng `id` là một mẫu. Phép tính dùng lại cam_center (tâm tag, ép độ cao),
tagdiag (PnP một tag), place_log (đo thước rìa bánh); lõi giải ở pi_nav/giai_ext.py. Module này KHÔNG ghi apriltag.yaml.
"""
import csv
import hashlib
import io
import json
import math
import os
import threading
import time

import numpy as np

import cam_center
import place_log                                                # đặt PI_NAV vào sys.path
import tagdiag
import giai_ext
from check_pose import CORNERS
from navconfig import Tag, tag_R_from_yaw

TEP = "hieu_chuan_ext.csv"
TEP_KHUNG = "hieu_chuan_khung.txt"
GOC = [f"{c}_{a}" for c in CORNERS for a in ("u", "v")]
COT = (["id", "cach", "gio", "dau_camera", "dau_yaml", "khung", "tag_id", "tag_roi", "size_mm", "z_tag_mm", "so_khung", "std_px"]
       + GOC + ["dx_px", "dy_px", "dist_m", "roll_deg", "pitch_deg", "kinh_mm", "truc_mm", "cam_mm", "lech_pt", "goc_deg", "x_m"]
       + list(place_log.DO) + ["rong_banh_mm", "tuong_x", "tuong_y", "kc_banh_mm", "x_that", "y_that", "th_that", "luot_do", "phia_x", "phia_y"])
CHU_CUOI = {"luot_do", "phia_x", "phia_y"}     # cột chữ thêm sau, tệp cũ không có
CHU = {"id", "gio", "dau_camera", "dau_yaml", "khung"}
CHU_MOI = "luot_do"               # lượt đo thước đi kèm (do_xe.khoa_luot); tệp cũ không có cột này
CAN = {1: giai_ext.N_MAU_1, 2: giai_ext.N_MAU_2, 3: giai_ext.N_VI_TRI}
LECH_THANG_PT = 1.0              # cách 2: camera lệch thước quá ngần này % -> xem lại cạnh tag / intrinsic
LECH_GOC_DEG = 5.0               # cách 2: trục camera lệch pháp tuyến tag quá ngần này -> xe chưa vuông góc
STD_MAX_PX = 1.5                 # góc tag rung quá ngần này giữa các khung -> xe / tag chưa đứng yên
KHUNG_MIN = 15                   # tag phải thấy ở ít nhất ngần này trong 30 khung
_LK = threading.Lock()


class Loi(ValueError):
    """Lý do không ghi mẫu, hiện nguyên văn trên trang."""


# ------------------------------------------------------------------------------------------ dấu cấu hình
def _bam(x):
    return hashlib.sha256(json.dumps(x, sort_keys=True).encode()).hexdigest()[:8]


def dau(cfg, K):
    """Dấu của camera (intrinsic + cỡ ảnh) và của yaml (bảng tag + extrinsic). Đổi một trong hai thì mẫu cũ không dùng chung."""
    return {"dau_camera": _bam([np.round(np.asarray(K, float), 3).tolist(), list(cfg.image_size)]),
            "dau_yaml": _bam([[round(float(v), 5) for v in (*cfg.extrinsic.t, *cfg.extrinsic.rpy_deg)],
                              sorted([t.id] + [round(float(v), 5) for v in (t.size_m, t.x, t.y, t.z, t.yaw)]
                                     for t in cfg.tags.values())])}


def khung(root):
    """Tên khung xe người dùng đặt ("" nếu chưa đặt)."""
    try:
        with open(os.path.join(root, TEP_KHUNG), encoding="utf-8") as fh:
            return fh.read().strip()
    except (OSError, UnicodeError):
        return ""


def dat_khung(root, ten):
    os.makedirs(root, exist_ok=True)
    with open(os.path.join(root, TEP_KHUNG), "w", encoding="utf-8") as fh:
        fh.write(" ".join(str(ten).split())[:30] + "\n")


def khac(m, nay):
    """Mẫu khác cấu hình hiện tại ở chỗ nào -> [tên]."""
    ten = {"dau_camera": "camera", "dau_yaml": "bảng tag hoặc extrinsic", "khung": "khung xe"}
    return [t for k, t in ten.items() if m[k] != nay[k]]


# ------------------------------------------------------------------------------------------ tag của cách 1, 2
def tag_dung(cfg, tag_id, roi, size_mm=None, z_mm=None):
    """Tag để đo (trong bảng hoặc tag rời). Đặt ở gốc, quay về +x: cách 1, 2 không cần vị trí tag trên bản đồ."""
    tag_id = int(tag_id)
    if roi:
        if tag_id in cfg.tags:
            raise Loi(f"ID{tag_id} đã có trong bảng tag: chọn ID khác cho tag rời")
        size, z = float(size_mm) / 1000, float(z_mm if z_mm is not None else 0) / 1000
    else:
        t = cfg.tags.get(tag_id)
        if t is None:
            raise Loi(f"ID{tag_id} không có trong bảng tag: dùng tag rời")
        size, z = t.size_m, t.z
    return Tag(tag_id, size, 0.0, 0.0, z, 0.0, tag_R_from_yaw(0.0))


def tinh_1(quan_sat, tag, K, z_cam_m):
    """Cách 1: tâm tag ở điểm chính -> roll, pitch. Độ cao camera và độ cao tag lấy theo thước (cam_center.pose_from_row)."""
    cfg = type("C", (), {"tags": {tag.id: tag}})
    row = cam_center.observe(cfg, K, {tag.id: quan_sat}).get(tag.id)
    kq = row and cam_center.pose_from_row(row, tag, K, z_fixed_m=z_cam_m)
    if not kq:
        raise Loi("không tính được hướng camera: kiểm lại độ cao tâm tag")
    return {"dx_px": row["dx_px"], "dy_px": row["dy_px"], "giua": bool(row["giua_anh"]), "dist_m": row["dist_m"],
            "roll_deg": round(kq["roll"], 3), "pitch_deg": round(kq["pitch"], 3),
            "xoay_deg": round(math.degrees(math.atan2(row["dx_px"], K[0][0])), 1),        # + = tag bên phải
            "nang_mm": round(1000 * row["dist_m"] * row["dy_px"] / K[1][1])}                # + = tag thấp hơn tâm


def tinh_2(uv, tag, K, kinh_mm, truc_mm):
    """Cách 2: x = (trục bánh -> tag) − (mặt kính -> tag), chỉ từ thước. Khoảng cách camera tính chỉ để kiểm thang đo."""
    cam = tagdiag.camera_pose_from_tag(uv, tag, K)
    if cam is None:
        raise Loi("không tính được khoảng cách tới tag")
    d, goc = 1000 * cam["x"], place_log.wrap_deg(cam["yaw"] - 180.0)
    kq = {"cam_mm": round(d, 1), "goc_deg": round(goc, 2), "dist_m": round(d / 1000, 4), "canh": []}
    if kinh_mm:
        kq["lech_pt"] = round(100 * (d - kinh_mm) / kinh_mm, 2)
        if abs(kq["lech_pt"]) > LECH_THANG_PT:
            kq["canh"].append("camera lệch thước %+.1f %%: xem lại cạnh tag hoặc intrinsic, không bù vào x" % kq["lech_pt"])
    if kinh_mm and truc_mm:
        kq["x_m"] = round((truc_mm - kinh_mm) / 1000, 4)
        if kq["x_m"] <= 0:
            kq["canh"].append("trục bánh phải xa tag hơn mặt kính: kiểm lại hai số đo")
    if abs(goc) > LECH_GOC_DEG:
        kq["canh"].append("trục camera lệch %.1f° so với mặt tag: xoay xe cho vuông góc" % goc)
    return kq


# ------------------------------------------------------------------------------------------ dựng mẫu
def gop_goc(corners):
    """{tag_id: [quan sát của check_pose.measure]} -> {tag_id: (trung vị 4 góc, rung px, số khung)}; bỏ tag thấy ít khung."""
    ra = {}
    for tid, ds in corners.items():
        a = np.array([np.asarray(o["uv"], float).reshape(4, 2) for o in ds])
        if len(a) >= KHUNG_MIN:
            ra[tid] = np.median(a, axis=0), float(a.std(axis=0).max()), len(a)
    return ra


def dung_mau(cach, ts, corners, cfg, K, nay, now=None):
    """Kết quả đo N khung -> (các dòng CSV của một mẫu, [cảnh báo]). Không đạt -> Loi, không ghi gì.
    ts: cách 1, 2 {"tag", "roi", "kinh", "truc"}; cách 3 {"do", "rong", "wall"}."""
    gop = gop_goc(corners)
    if not gop:
        raise Loi("không thấy tag đủ số khung: kiểm lại tag có lọt trọn khung hình không")
    rung = max(v[1] for v in gop.values())
    if rung > STD_MAX_PX:
        raise Loi(f"góc tag rung {rung:.1f} px giữa các khung: để xe và tag đứng yên rồi ghi lại")
    now = now or time.localtime()
    nen = {"id": time.strftime("%y%m%d_%H%M%S", now) + f"_{cach}", "cach": cach, "gio": time.strftime("%d/%m %H:%M", now), **nay}
    canh = []
    if cach == 3:
        kq = place_log.tinh(ts["do"], ts["wall"], (0.0, 0.0, 0.0), ts["rong"])
        if kq["lech_banh"]:
            raise Loi(f"hai điểm đo cách {kq['kc_banh_mm']} mm, bề rộng {ts['rong']:g} mm: đo lại Lx Ly Rx Ry")
        nen.update(zip(place_log.DO, ts["do"]))
        nen.update(rong_banh_mm=ts["rong"], tuong_x=ts["wall"][0], tuong_y=ts["wall"][1], **place_log.cot_phia(ts["wall"]),
                   **{k: kq[k] for k in ("kc_banh_mm", "x_that", "y_that", "th_that")})
        tags = {t: cfg.tags[t] for t in gop if t in cfg.tags}
        that = (kq["x_that"] / 1000, kq["y_that"] / 1000, math.radians(kq["th_that"]))
        sai = giai_ext.sai_so_pose({"that": that, "goc": {t: gop[t][0] for t in tags}}, tags, K,
                                   (*cfg.extrinsic.t, *cfg.extrinsic.rpy_deg))
        if sai and (sai[0] > 300 or abs(sai[1]) > 20):
            canh.append("thước và camera lệch %.0f mm, %.0f°: kiểm lại bánh trái / phải và tường đã chọn" % sai)
    else:
        t = ts["tag"]
        if t.id not in gop:
            raise Loi(f"không thấy ID{t.id} đủ số khung")
        tags = {t.id: t}
        nen["tag_roi"] = int(ts["roi"])
        if cach == 1:
            kq = tinh_1(corners[t.id], t, K, float(cfg.extrinsic.t[2]))
            if not kq["giua"]:
                raise Loi("tâm tag còn lệch %.0f, %.0f px: cần trong ±%g px" % (kq["dx_px"], kq["dy_px"], cam_center.CENTER_TOL_PX))
        else:
            kq = tinh_2(gop[t.id][0], t, K, ts["kinh"], ts["truc"])
            if kq.get("x_m", 0) <= 0:
                raise Loi("trục bánh phải xa tag hơn mặt kính: kiểm lại hai số đo")
            canh += kq["canh"]
            nen.update(kinh_mm=ts["kinh"], truc_mm=ts["truc"])
        nen.update({k: v for k, v in kq.items() if k in COT})
    rows = []
    for tid, t in sorted(tags.items()):
        uv, std, n = gop[tid]
        rows.append({**nen, "tag_id": tid, "size_mm": round(1000 * t.size_m, 2), "z_tag_mm": round(1000 * t.z, 1),
                     "so_khung": n, "std_px": round(std, 3), **dict(zip(GOC, np.round(uv, 3).ravel().tolist()))})
    if not rows:
        raise Loi("chỉ thấy tag lạ: cách 3 cần tag trong bảng tag")
    return rows, canh


# ------------------------------------------------------------------------------------------ sổ CSV
def _cac_tep(root):
    try:
        return [p for p in (os.path.join(root, n, TEP) for n in sorted(os.listdir(root))) if os.path.isfile(p)]
    except OSError:
        return []


def luu(root, rows, ngay=None):
    path = os.path.join(root, ngay or time.strftime("%Y-%m-%d"), TEP)
    with _LK:
        cu = place_log._doc(path)[1]
        ids, goc, n = {r["id"] for r in cu}, rows[0]["id"], 1
        while rows[0]["id"] in ids:                              # hai mẫu trong một giây
            n += 1
            rows = [dict(r, id=f"{goc}_{n}") for r in rows]
        place_log._ghi(path, COT, cu + rows)
    return path


def doc(root):
    """-> [{id, cach, gio, dấu…, tags: {tag_id: 4×2}, các cột số}] cũ trước. Dòng hỏng thì bỏ."""
    ra = {}
    for path in _cac_tep(root):
        for r in place_log._doc(path)[1]:
            try:
                so = {k: float(v) for k, v in r.items() if k in COT and k not in CHU | CHU_CUOI and v not in ("", None)}
                m = ra.setdefault(r["id"], {"tags": {}, "std_px": 0.0, **{k: r[k] or "" for k in CHU}, CHU_MOI: r.get(CHU_MOI) or "",
                                            **{k: v for k, v in so.items() if k not in GOC and k != "std_px"}})
                m["cach"] = int(so["cach"])
                m["std_px"] = max(m["std_px"], so.get("std_px", 0.0))
                m["tags"][int(so["tag_id"])] = np.array([so[k] for k in GOC]).reshape(4, 2)
            except (KeyError, TypeError, ValueError):
                ra.pop(r.get("id"), None)
    return list(ra.values())


def xoa(root, id_mau):
    """Xoá mọi dòng của một mẫu. -> True nếu có."""
    with _LK:
        for path in _cac_tep(root):
            cot, rows = place_log._doc(path)
            con = [r for r in rows if r["id"] != id_mau]
            if len(con) != len(rows):
                place_log._ghi(path, cot, con)
                return True
    return False


def ra_csv(root):
    """Mọi mẫu của mọi ngày trong một tệp."""
    fh = io.StringIO()
    w = csv.DictWriter(fh, COT, restval="", extrasaction="ignore", lineterminator="\n")
    w.writeheader()
    for path in _cac_tep(root):
        w.writerows(place_log._doc(path)[1])
    return fh.getvalue()


# ------------------------------------------------------------------------------------------ nối với lõi giải
def cho_giai(ds):
    """Mẫu dùng được -> (cach1, cach2, mau) đúng dạng của giai_ext.ket_qua."""
    return ([(m["roll_deg"], m["pitch_deg"]) for m in ds if m["cach"] == 1], [m["x_m"] for m in ds if m["cach"] == 2],
            [{"id": m["id"], "that": (m["x_that"] / 1000, m["y_that"] / 1000, math.radians(m["th_that"])), "goc": m["tags"]}
             for m in ds if m["cach"] == 3])


def tien_do(ds):
    """{cách: {n, can, tt, thieu}}; tt = "chưa có mẫu" / "đang làm" / "đủ"."""
    ra, mau = {}, cho_giai(ds)[2]
    for c, can in CAN.items():
        n = sum(m["cach"] == c for m in ds)
        thieu = giai_ext.dieu_kien(mau)["thieu"] if c == 3 else [f"còn thiếu {can - n} mẫu"] if n < can else []
        ra[c] = {"n": n, "can": can, "tt": "chưa có mẫu" if not n else "đang làm" if thieu else "đủ", "thieu": thieu}
    return ra


def dong_mau(m, nay):
    """Một mẫu -> dòng hiện trong danh sách."""
    if m["cach"] == 1:
        chu = "roll %+.2f° · pitch %+.2f°" % (m["roll_deg"], m["pitch_deg"])
    elif m["cach"] == 2:
        chu = "x %.0f mm · camera %.0f, thước %.0f mm (%+.1f %%)" % (1000 * m["x_m"], m["cam_mm"], m["kinh_mm"], m["lech_pt"])
    else:
        chu = "(%.0f, %.0f) mm · %.1f°" % (m["x_that"], m["y_that"], m["th_that"])
    return {"id": m["id"], "cach": m["cach"], "gio": m["gio"], "chu": chu.replace("-", "−").replace(".", ","),
            "tags": sorted(m["tags"]), "luot_do": m[CHU_MOI], "khac": khac(m, nay)}
