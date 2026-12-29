# -*- coding: utf-8 -*-
"""Đo thước "kỳ vọng rìa bánh" cho mục "Đặt xe theo bảng tag": mốc lộ trình, phép tính, sổ CSV (2.0.0).

Bốn số đo Lx, Ly, Rx, Ry = khoảng cách (mm) từ mép NGOÀI lốp trái / phải (tại điểm chạm sàn) tới hai tường đã chọn của
bản đồ đang dùng (−x hoặc +x, −y hoặc +y). Bánh trái = tâm + W/2·(−sinθ, cosθ); bánh phải = tâm − W/2·(−sinθ, cosθ).

Chỉ đọc tệp của pi_map / pi_nav; chỉ ghi data/<ngày>/kiem_tag_6diem.csv, do_lo_trinh.csv, vi_tri_thuc.csv và do_tag_tai_cho.csv.
Không chạm camera, không mở esp.sock.
"""
import csv
import json
import math
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
PI_NAV = os.path.dirname(HERE)
PI_MAP = os.path.join(os.path.dirname(PI_NAV), "pi_map")
for _p in (PI_NAV,):
    if _p not in sys.path:
        sys.path.insert(0, _p)
if PI_MAP not in sys.path:
    sys.path.append(PI_MAP)                  # cuối danh sách: không che mô-đun cùng tên của tagview

import tuong_phong                                                    # noqa: E402
from moc_dat_xe import lam_tron_huong, moc_lo_trinh                   # noqa: E402,F401  (pi_map đọc tệp của nó)

RONG_MM = 192.0                 # bề rộng mép ngoài hai lốp
LECH_BANH_MM = 10.0             # khoảng cách hai điểm đo lệch quá ngần này so với bề rộng -> cảnh báo
LECH_CAM_MM = 80.0              # tâm xe theo thước lệch camera quá ngần này, hoặc
LECH_CAM_DEG = 10.0             # hướng lệch quá ngần này -> thử tường khác, lưu phải xác nhận
POSE_MOI_S = 5.0                # POSE gửi trong ngần này giây -> "POSE", cũ hơn -> "NOFIX"
DO = ("Lx", "Ly", "Rx", "Ry")
TU_DO = "TUDO"                  # tên "điểm" của tab Tự do (không có kế hoạch)

TEP = {"tag": "kiem_tag_6diem.csv", "moc": "do_lo_trinh.csv", "tudo": "vi_tri_thuc.csv",
       "dotag": "do_tag_tai_cho.csv"}
# header CŨ giữ nguyên thứ tự; cột mới chỉ thêm vào sau
COT_CU = {
    "tag": "gio,tag,tuong,bang_doc_tuong_mm,cam_dat_x,cam_dat_y,cam_tinh_x,cam_tinh_y,yaw_tinh_deg,dist_m,"
           "ghi_chu".split(","),
    "moc": "gio,luot,moc,o_i,o_j,x_dich_mm,y_dich_mm,xoay_deg,x_thuoc_mm,y_thuoc_mm,huong_thuoc_deg,"
           "sai_vi_tri_mm,sai_huong_deg,pose_luc_toi,ghi_chu".split(","),
    # "Tự do": không có điểm kế hoạch
    # "Đo tag tại chỗ" (do_tag.py): một dòng = một tag, trung vị N khung. Tên cột góc = check_pose.OBS_FIELDS.
    "dotag": ("gio,diem,nguon_xe,x_xe_mm,y_xe_mm,th_xe_deg,Lx,Ly,Rx,Ry,tag_id,known,so_khung,margin,hamming,view_deg,"
              "dist_m,rms_px,tl_u,tl_v,tr_u,tr_v,br_u,br_v,bl_u,bl_v,x_cam_mm,y_cam_mm,z_cam_mm,yaw_cam_deg,"
              "x_bang_mm,y_bang_mm,z_bang_mm,yaw_bang_deg,d_doc_tuong_mm,d_vuong_goc_mm,dz_cam_mm,dyaw_deg,"
              "z_thuoc_mm,doc_tuong_thuoc_mm,dz_thuoc_cam_mm,extrinsic_x,extrinsic_z,extrinsic_pitch,"
              "ghi_chu").split(","),
    "tudo": "gio,luot,huong_kh_deg,Lx,Ly,Rx,Ry,tuong_x,tuong_y,rong_banh_mm,kc_banh_mm,x_that,y_that,th_that,"
            "x_web,y_web,th_web,cam_xe_x,cam_xe_y,cam_xe_yaw,tag_dung,dist_m,nguon_pose,ghi_chu".split(","),
}
_PHIA = ["phia_x", "phia_y"]      # phía của tường đã đo: "am" / "duong"; dòng cũ không có = "am"
_WEB = ["x_web", "y_web", "th_web", "nguon_pose", "tag_dung"]
COT_MOI = {
    "tag": ["luot"] + list(DO) + ["x_kh", "y_kh", "th_kh", "x_that", "y_that", "th_that", "sai_vi_tri_mm",
                                  "sai_huong_deg", "kc_banh_mm", "rong_banh_mm", "tuong_x", "tuong_y"] + _WEB + _PHIA,
    "moc": list(DO) + ["huong_kh_deg", "kc_banh_mm", "rong_banh_mm", "tuong_x", "tuong_y"] + _WEB
           + ["cam_x", "cam_y", "cam_yaw"] + _PHIA,
    "tudo": _PHIA,
    "dotag": [],
}


def loai_diem(diem):
    """"ID3" -> "tag"; "a" -> "moc"; "TUDO" -> "tudo"."""
    if diem == TU_DO:
        return "tudo"
    return "tag" if str(diem).startswith("ID") else "moc"


def wrap_deg(a):
    return math.degrees(math.atan2(math.sin(math.radians(a)), math.cos(math.radians(a))))


def tron(v):
    """Làm tròn nửa LÊN (round() của Python làm tròn về số chẵn: 330,5 -> 330)."""
    return int(math.floor(v + 0.5))


def goc_tuong(walls=None):
    """(x của tường −x, y của tường −y) của bản đồ đang dùng."""
    b = tuong_phong.bbox(walls or tuong_phong.tuong_dang_dung())
    return b["x_min_mm"], b["y_min_mm"]


GOP_TUONG_MM = 40               # mặt tag và cạnh tường cách nhau dưới mức này = cùng một tường


def _canh_huong(walls, k, phia):
    """Cạnh tường vuông góc với trục k (0 = x, 1 = y) có mặt trong phòng quay về phía `phia` (1 = về chiều dương) -> [(v, a, b)]."""
    ra = []
    for p, q in zip(walls, walls[1:] + walls[:1]):
        giua = [(p[0] + q[0]) / 2.0, (p[1] + q[1]) / 2.0]
        giua[k] += 5 * phia                                            # điểm sát mặt tường, phía trong phòng
        if p[k] == q[k] and p[1 - k] != q[1 - k] and tuong_phong.trong(walls, *giua):
            ra.append((p[k], *sorted((p[1 - k], q[1 - k]))))
    return ra


def cac_tuong(truc, walls=None, tags=None):
    """MỌI tường mà thước Lx / Rx (truc = "x") hoặc Ly / Ry (truc = "y") có thể chạm tới, cả phía âm lẫn phía dương: mọi cạnh của bản
    đồ đang dùng (cùng toạ độ = một lựa chọn) và mặt tường có tag trong bảng tag. -> [{v, phia, ids, ten, ngan}];
    phia = 1: tường phía âm (toạ độ = v + số đo), −1: phía dương (toạ độ = v − số đo). Phía âm đứng trước, xa nhất đứng đầu."""
    walls = walls or tuong_phong.tuong_dang_dung()
    k = 0 if truc == "x" else 1
    ra = []
    for phia in (1, -1):
        vs = {v: [] for v, _, _ in _canh_huong(walls, k, phia)}
        quay = {("x", 1): 0, ("x", -1): 180, ("y", 1): 90, ("y", -1): -90}[truc, phia]
        for t in sorted((tags or {}).values(), key=lambda t: t.id):
            if abs(wrap_deg(math.degrees(t.yaw) - quay)) < 10:
                v = round(1000 * (t.x if truc == "x" else t.y))
                gan = min(vs, key=lambda u: abs(u - v))
                vs.setdefault(gan if abs(gan - v) <= GOP_TUONG_MM else v, []).append(t.id)
        for v, ids in sorted(vs.items(), reverse=phia < 0):
            o = f" ({truc} = {v:g})".replace("-", "−")
            ngan = "tường ID" + ", ID".join(map(str, ids)) if ids else f"tường {'−' if phia > 0 else '+'}{truc}{o}"
            ra.append({"v": v, "phia": phia, "ids": ids, "ngan": ngan, "ten": "T" + ngan[1:] + (o if ids else "")})
    return ra


def tuong_cham(cam, walls=None, rong=RONG_MM):
    """Tường mà thước kéo vuông góc với tường từ hai bánh chạm tới ĐẦU TIÊN khi xe ở `cam` = (x, y, độ), theo cạnh của bản đồ.
    -> {"x": [{phia, trai, phai}, …], "y": …}, mỗi trục hai phía; trai / phai = toạ độ tường, None khi bánh nằm ngoài phòng."""
    walls = walls or tuong_phong.tuong_dang_dung()
    s, c = rong / 2.0 * math.sin(math.radians(cam[2])), rong / 2.0 * math.cos(math.radians(cam[2]))
    banh = {"trai": (cam[0] - s, cam[1] + c), "phai": (cam[0] + s, cam[1] - c)}

    def dau(p, k, phia):
        if not tuong_phong.trong(walls, *p):
            return None
        ds = [v for v, a, b in _canh_huong(walls, k, phia) if a <= p[1 - k] <= b and phia * (p[k] - v) >= 0]
        return phia * max(phia * v for v in ds) if ds else None
    return {t: [{"phia": phia, **{n: dau(p, k, phia) for n, p in banh.items()}} for phia in (1, -1)] for k, t in enumerate("xy")}


TUONG_KHOA = ("tuong_x", "phia_x", "tuong_y", "phia_y")               # tên trường trang gửi lên


def chon_tuong(walls, tags, y=None, phia_y=None, x=None, phia_x=None):
    """-> (x, y, phía x, phía y) của hai tường đã chọn. Bỏ trống = tường phía âm xa nhất; bỏ trống phía = phía âm (trang cũ).
    Tường không có trong bản đồ và bảng tag -> ValueError."""
    ra = []
    for truc, v, phia in (("x", x, phia_x), ("y", y, phia_y)):
        ds = cac_tuong(truc, walls, tags)
        if v in (None, ""):
            ra.append(ds[0])
            continue
        phia = 1 if phia in (None, "") else float(phia)
        t = next((t for t in ds if abs(t["v"] - float(v)) < 1 and t["phia"] == phia), None)
        if t is None:
            raise ValueError(f"tường đo L{truc} / R{truc} không có trong bản đồ hoặc bảng tag: tải lại trang")
        ra.append(t)
    return ra[0]["v"], ra[1]["v"], ra[0]["phia"], ra[1]["phia"]


def chon_tuong_tu(walls, tags, d):
    """`chon_tuong` với các trường của trang."""
    return chon_tuong(walls, tags, d.get("tuong_y"), d.get("phia_y"), d.get("tuong_x"), d.get("phia_x"))


def cot_phia(wall):
    """Hai cột cuối của các tệp CSV; dòng cũ không có = "am"."""
    _, _, px, py = du_tuong(wall)
    return {"phia_x": "am" if px > 0 else "duong", "phia_y": "am" if py > 0 else "duong"}


def du_tuong(wall):
    """(x, y) kiểu cũ = hai tường phía âm."""
    return tuple(wall) if len(wall) == 4 else (*wall, 1, 1)


def toa_do_banh(do, wall):
    """Toạ độ (xL, yL, xR, yR) của hai bánh. Tường phía âm: tường + số đo; phía dương: tường − số đo."""
    lx, ly, rx, ry = (float(v) for v in do)
    wx, wy, px, py = du_tuong(wall)
    return wx + px * lx, wy + py * ly, wx + px * rx, wy + py * ry


def tinh(do, wall, kh, rong=RONG_MM):
    """do = (Lx, Ly, Rx, Ry); wall = kết quả `chon_tuong` hoặc (x tường −x, y tường −y); kh = (x, y, θ độ) kế hoạch.

    Tâm thật = trung bình hai bánh. Hướng thật: L − R = W·(−sinθ, cosθ) -> θ = atan2(−(xL−xR), yL−yR)."""
    xl, yl, xr, yr = toa_do_banh(do, wall)
    x, y = (xl + xr) / 2.0, (yl + yr) / 2.0
    kc = math.hypot(xl - xr, yl - yr)
    if kc < 1e-6:
        raise ValueError("hai banh trung nhau: kiem tra lai Lx Ly Rx Ry")
    th = math.degrees(math.atan2(-(xl - xr), yl - yr))
    return {"x_that": tron(x), "y_that": tron(y), "th_that": round(th, 1),
            "sai_vi_tri_mm": round(math.hypot(x - kh[0], y - kh[1])),
            "sai_huong_deg": round(wrap_deg(th - kh[2]), 1), "kc_banh_mm": round(kc),
            "lech_banh": abs(kc - rong) > LECH_BANH_MM}


def doi_chieu(do, wall, cam, walls=None, tags=None):
    """So số thước với tâm xe theo camera `cam` = (x_mm, y_mm, độ) -> {lech_mm, lech_deg, qua, khac_huong, doi}.
    qua = lệch quá LECH_CAM_MM / LECH_CAM_DEG. Khi đó thử mọi tổ hợp tường của hai trục: `doi` = tổ hợp khớp camera lệch nhỏ nhất
    {tuong_x, phia_x, tuong_y, phia_y, ngan}, `ngan` chỉ gồm tường phải đổi; None nếu không tổ hợp nào khớp."""
    def lech(w):
        k = tinh(do, w, cam)
        return k["sai_vi_tri_mm"], abs(k["sai_huong_deg"])
    dat = lambda s: s[0] <= LECH_CAM_MM and s[1] <= LECH_CAM_DEG       # noqa: E731
    w0 = du_tuong(wall)
    s0 = lech(w0)
    ra = {"lech_mm": s0[0], "lech_deg": s0[1], "qua": not dat(s0), "khac_huong": s0[1] > LECH_CAM_DEG, "doi": None}
    if not ra["qua"]:
        return ra
    tot = None
    for tx in cac_tuong("x", walls, tags):
        for ty in cac_tuong("y", walls, tags):
            w = (tx["v"], ty["v"], tx["phia"], ty["phia"])
            khac = [t["ngan"] for t, i in ((tx, 0), (ty, 1)) if (w[i], w[i + 2]) != (w0[i], w0[i + 2])]
            s = lech(w)
            if khac and dat(s) and (tot is None or (s, len(khac)) < tot[0]):
                tot = (s, len(khac)), dict(zip(("tuong_x", "tuong_y", "phia_x", "phia_y"), w), ngan=" và ".join(khac))
    ra["doi"] = tot and tot[1]
    return ra


# ------------------------------------------------------------------------------------------- pose web
def pose_web(live, pose_info, now=None):
    """live = JSON /api/live của pi_map (hoặc None); pose_info = nội dung pose_last.json (hoặc None)."""
    ra = dict.fromkeys(_WEB, "")
    p = (live or {}).get("pose")
    if p:
        ra.update(x_web=round(p["x_mm"]), y_web=round(p["y_mm"]),
                  th_web=round(math.degrees(p["th_mrad"] / 1000.0), 1))
    if pose_info is None:
        return ra
    ds = pose_info.get("pose") or []
    cuoi = ds[-1] if ds else None
    if cuoi and (now or time.time()) - cuoi.get("t", 0) <= POSE_MOI_S:
        ra["nguon_pose"] = "POSE"
        ra["tag_dung"] = " ".join(str(t[0]) for t in cuoi.get("tags") or [])
    else:
        ra["nguon_pose"] = "NOFIX"
    return ra


# ------------------------------------------------------------------------------------------- sổ CSV
def duong_dan(root, loai, ngay):
    return os.path.join(root, ngay, TEP[loai])


def _doc(path):
    try:
        with open(path, encoding="utf-8", newline="") as fh:
            r = csv.DictReader(fh)
            return list(r.fieldnames or []), list(r)
    except FileNotFoundError:
        return [], []


def _ghi(path, cot, rows):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tam = path + ".tmp"
    with open(tam, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, cot, restval="", lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    os.replace(tam, path)


def _cot(loai, cu):
    cot = list(cu or COT_CU[loai])
    return cot + [c for c in COT_CU[loai] + COT_MOI[loai] if c not in cot]


def them_dong(root, loai, ngay, row):
    path = duong_dan(root, loai, ngay)
    cu, rows = _doc(path)
    _ghi(path, _cot(loai, cu), rows + [row])
    return path


def _cac_tep(root, loai):
    """[(ngày, đường dẫn)] có tệp loại này, cũ trước."""
    try:
        ngay = sorted(os.listdir(root))
    except OSError:
        return []
    return [(n, duong_dan(root, loai, n)) for n in ngay if os.path.isfile(duong_dan(root, loai, n))]


def _cua_diem(row, diem):
    """Dòng do trang này ghi (có số đo bánh) của điểm `diem`."""
    loai = loai_diem(diem)
    if loai == "tudo":
        return bool(row.get("Lx"))
    ten = row.get("tag") if loai == "tag" else row.get("moc")
    return ten == diem and bool(row.get("Lx"))


def lich_su(root, diem):
    ra = []
    for ngay, path in _cac_tep(root, loai_diem(diem)):
        ra += [dict(r, ngay=ngay) for r in _doc(path)[1] if _cua_diem(r, diem)]
    return ra


def xoa_cuoi(root, diem):
    """Xoá dòng đo cuối cùng của điểm (không đụng dòng không có Lx). -> đường dẫn, hoặc None nếu không có."""
    for _, path in reversed(_cac_tep(root, loai_diem(diem))):
        cot, rows = _doc(path)
        for k in range(len(rows) - 1, -1, -1):
            if _cua_diem(rows[k], diem):
                _ghi(path, cot, rows[:k] + rows[k + 1:])
                return path
    return None


def tep_moi_nhat(root, loai):
    ds = _cac_tep(root, loai)
    return ds[-1][1] if ds else None


def dong_moi(diem, do, kh, wall, rong=RONG_MM, luot="", ghi_chu="", gio="", web=None, cam=None, extra=None):
    """Dựng một dòng CSV. kh = (x, y, θ độ) kế hoạch; cam = (x_mm, y_mm, yaw) từ tag hoặc None;
    extra = cột riêng (mốc: o_i, o_j, xoay_deg; tag: tuong, bang_doc_tuong_mm, cam_dat_x/y, dist_m)."""
    kq = tinh(do, wall, kh, rong)
    web = dict.fromkeys(_WEB, "") | (web or {})
    row = {"gio": gio, "luot": luot, "ghi_chu": ghi_chu, "kc_banh_mm": kq["kc_banh_mm"],
           "rong_banh_mm": round(rong), "tuong_x": round(wall[0]), "tuong_y": round(wall[1]),
           "sai_vi_tri_mm": kq["sai_vi_tri_mm"], "sai_huong_deg": kq["sai_huong_deg"], **cot_phia(wall)}
    row.update(zip(DO, (round(float(v)) for v in do)))
    row.update(web)
    if loai_diem(diem) == "tag":
        row.update(tag=diem, x_kh=round(kh[0]), y_kh=round(kh[1]), th_kh=round(kh[2], 1), x_that=kq["x_that"],
                   y_that=kq["y_that"], th_that=kq["th_that"])
        if cam:
            row.update(cam_tinh_x=cam[0], cam_tinh_y=cam[1], yaw_tinh_deg=cam[2])
    else:
        row.update(moc=diem, x_dich_mm=round(kh[0]), y_dich_mm=round(kh[1]), huong_kh_deg=round(kh[2]),
                   x_thuoc_mm=kq["x_that"], y_thuoc_mm=kq["y_that"], huong_thuoc_deg=kq["th_that"])
        row["pose_luc_toi"] = (web["nguon_pose"] + (" ID" + web["tag_dung"] if web["tag_dung"] else "")).strip()
        if cam:
            row.update(cam_x=cam[0], cam_y=cam[1], cam_yaw=cam[2])
    row.update(extra or {})
    return row, kq
