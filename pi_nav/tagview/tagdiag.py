# -*- coding: utf-8 -*-
"""Lõi chẩn đoán tag cho trang tagview – KHÔNG có logic lọc riêng.

Phát hiện + lọc tag: gọi nguyên `localize.Localizer.process_raw` (cùng detector, cùng bộ lọc, cùng apriltag.yaml).
Module này chỉ:
  - ghi lại danh sách detection thô của chính detector trong Localizer (RecordingDetector) để có 4 góc của
    MỌI tag, kể cả tag bị loại (localize chỉ giữ góc của tag được nhận);
  - dịch mã loại của localize ('margin', 'nghieng', ...) thành câu có số đo + ngưỡng (`reason_text`) và liệt kê
    thêm các ngưỡng KHÁC cũng bị vượt (`all_violations`, chỉ để hiển thị – không đổi kết quả của localize);
  - chỉ ra tag mà trang NHẬN nhưng dịch vụ gửi POSE sẽ LOẠI (`dich_vu_bo` – trang chạy `lenient=True` nên
    nới tầm / cạnh tag / mép khung so với `localize.py --send`);
  - chiếu 3 trục tag (`axes_uv`), suy vị trí CAMERA trong phòng từ 1 tag (`camera_pose_from_tag`);
  - thống kê phơi sáng (`exposure_stats`, `region_stats`) và vẽ overlay (`draw_overlay`).
"""
import math
import os
import sys

import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
PI_NAV = os.path.dirname(HERE)
if PI_NAV not in sys.path:
    sys.path.insert(0, PI_NAV)

import prof                                  # noqa: E402
import geometry as geo                       # noqa: E402
from localize import SourceError, max_dist   # noqa: E402

# Ngưỡng HIỂN THỊ của riêng trang chẩn đoán (không ảnh hưởng định vị)
SAT_LEVEL = 250          # điểm ảnh >= mức này coi là cháy trắng
DARK_LEVEL = 5           # điểm ảnh <= mức này coi là tối đen
REGION_GROW = 0.35       # vùng quanh tag = khung bao 4 góc nới mỗi phía 35 % (gồm viền trắng)
REGION_SAT_WARN = 0.02   # > 2 % điểm ảnh vùng quanh tag cháy -> cảnh báo
REGION_MIN_CONTRAST = 50 # p95 − p5 vùng tag dưới mức này -> cảnh báo tương phản thấp (ô đen bị loá / ảnh quá tối)
FRAME_SAT_WARN = 0.05    # > 5 % cả khung cháy -> cảnh báo

# Mã loại của localize.py -> mô tả ngắn (không dấu) và nhóm theo yêu cầu người dùng
REASON_LABEL = {
    "pnp": "PnP khong giai duoc",
    "hamming": "hamming",
    "margin": "margin thap",
    "gan": "qua gan",
    "nho": "tag nho",
    "cat_mep": "cat mep",
    "reproj": "chieu lai lon",
    "xa": "dist vuot",
    "nghieng": "view_deg vuot",
    "do_cao": "lech cao",
    "xoay_45": "tag xoay ~45 do",
    "lech_nhom": "lech nhom",
    "khong_khop": "rms lon",
    "ngoai_tuong": "ngoai tuong",
    "id_la": "ID khong co trong cau hinh",
}

# objp giống hệt localize._solve_tag (quy ước AprilTag: x phải, y xuống, z vào tag)
def _objp(size_m):
    h = size_m / 2
    return np.array([[-h, h, 0], [h, h, 0], [h, -h, 0], [-h, -h, 0]], dtype=np.float64)


class RecordingDetector:
    """Bọc detector của Localizer: trả nguyên kết quả, chỉ nhớ lại danh sách detection của lần gọi cuối."""

    def __init__(self, inner):
        self.inner = inner
        self.last = []

    def detect(self, gray, *args, **kw):
        self.last = list(self.inner.detect(gray, *args, **kw))
        return self.last


def attach_recorder(loc):
    if not isinstance(loc.detector, RecordingDetector):
        loc.detector = RecordingDetector(loc.detector)
    return loc.detector


# ------------------------------------------------------------------------------------- lý do loại
def _f(v, nd=2):
    return None if v is None or not np.isfinite(v) else round(float(v), nd)


def reason_text(o, filters, tag=None, res=None):
    """Mã loại của localize (o['reject']) -> (nhãn ngắn không dấu, câu đầy đủ có số đo + ngưỡng)."""
    r = o.get("reject")
    if r is None:
        return "", ""
    f = filters
    lab = REASON_LABEL.get(r, r)
    if r == "hamming":
        return lab, f"hamming {o['hamming']} > {f['max_hamming']} (sai bit mã – ảnh mờ / loá / tag bẩn)"
    if r == "margin":
        return lab, f"margin {o['margin']:.1f} < {f['min_margin']} (tương phản đen/trắng yếu – loá, tối, mờ)"
    if r == "reproj":
        return lab, f"chiếu lại {o['reproj']:.2f} > {f['max_reproj_px']} px (góc tag méo – nhoè / tag cong)"
    if r == "xa":
        lim = max_dist(f, tag.size_m if tag else float("nan"))
        return lab, f"dist {o['d']:.2f} m > {lim:.2f} m"
    if r == "gan":
        return lab, f"dist {o['d']:.2f} m < {f['min_dist_m']:.2f} m"
    if r == "nho":
        return lab, f"cạnh tag {o['side_px']:.0f} px < {f['min_edge_px']} px (tag quá nhỏ trong ảnh)"
    if r == "cat_mep":
        return lab, f"góc tag cách mép khung {o['edge_px']:.1f} px < {f['min_border_px']} px (tag bị cắt mép)"
    if r == "nghieng":
        return lab, f"view_deg {o['view']:.1f}° > {f['max_view_deg']}° (nhìn quá xiên)"
    if r == "do_cao":
        return lab, (f"lệch cao {o['dz'] * 1000:+.0f} mm, vượt ±{f['max_dz_m'] * 1000:.0f} mm (độ cao tag tính theo "
                     f"extrinsic hiện tại ≠ z_mm trong yaml – extrinsic sai / nhầm cỡ tag; check_pose vẫn ghi góc)")
    if r == "xoay_45":
        return lab, "tag xoay lưng chừng ~45° trong mặt tường – không xếp được 4 góc TL/TR/BR/BL"
    if r == "lech_nhom":
        return lab, f"pose từ tag này lệch > {f['tag_disagree_mm']} mm so với trung vị các tag khác"
    if r == "khong_khop":
        return lab, (f"rms chung {o.get('reject_rms', float('nan')):.2f} > {o.get('reject_rms_max', f['joint_max_rms_px'])} px "
                     "(các tag không khớp bản đồ: nhầm ID / toạ độ tag sai / extrinsic sai)")
    if r == "ngoai_tuong":
        return lab, "pose xe tính ra nằm ngoài tường ±0,10 m (nhầm ID / toạ độ tag sai / extrinsic sai)"
    if r == "pnp":
        return lab, "solvePnP không giải được từ 4 góc"
    if r == "id_la":
        return lab, "ID không có trong bảng tag của apriltag.yaml – localize bỏ qua"
    return lab, r


def all_violations(o, filters, tag):
    """Mọi ngưỡng bị vượt theo số đo của o (cùng ngưỡng trong apriltag.yaml). localize chỉ ghi lý do ĐẦU TIÊN;
    danh sách này để người dùng thấy tag còn hỏng ở đâu nữa. Chỉ hiển thị, không đổi kết quả."""
    f = filters
    out = []
    if o.get("hamming", 0) > f["max_hamming"]:
        out.append("hamming")
    if o.get("margin", 1e9) < f["min_margin"]:
        out.append("margin")
    if "reproj" in o and o["reproj"] > f["max_reproj_px"]:
        out.append("reproj")
    if "edge_px" in o and o["edge_px"] < f["min_border_px"]:
        out.append("cat_mep")
    if "side_px" in o and o["side_px"] < f["min_edge_px"]:
        out.append("nho")
    if "d" in o and o["d"] < f["min_dist_m"]:
        out.append("gan")
    if "d" in o and tag is not None and o["d"] > max_dist(f, tag.size_m):
        out.append("xa")
    if "view" in o and o["view"] > f["max_view_deg"]:
        out.append("nghieng")
    if "dz" in o and abs(o["dz"]) > f["max_dz_m"]:
        out.append("do_cao")
    if "order" in o and o["order"] is None:
        out.append("xoay_45")
    return out


# Ngưỡng mà DỊCH VỤ định vị (`localize.py --send`) áp, nhưng trang chẩn đoán KHÔNG áp vì gọi pipeline với
# `lenient=True` (xem `localize._solve_tag`). Vì thế một tag "ĐẠT" trên trang vẫn có thể bị dịch vụ loại –
# đúng tình huống 22/12/2026: ID2 ở 1,89 m hiện pose trên trang nhưng agv-loc ghi `bo:xa`, không gửi POSE nào.
LENIENT_BO = ("cat_mep", "nho", "gan", "xa")


def dich_vu_bo(o, filters, tag):
    """Mã lọc khiến DỊCH VỤ gửi POSE loại tag này trong khi trang (lenient) vẫn nhận.
    [] = dịch vụ cũng nhận, hoặc tag đã bị chính trang loại (đã có lý do riêng). Chỉ hiển thị."""
    if tag is None or "reject" in o:
        return []
    return [v for v in all_violations(o, filters, tag) if v in LENIENT_BO]


# ------------------------------------------------------------------------- tâm tag ↔ điểm chính (cx, cy)
CENTER_TOL_PX = 10.0     # |dx|, |dy| <= mức này -> cờ "GIỮA ẢNH" (tâm tag coi như trùng điểm chính)


def principal_point(K):
    """(cx, cy) của ma trận đang dùng – với pipeline khử méo là new_camera_matrix, KHÔNG phải (w/2, h/2)."""
    K = np.asarray(K, dtype=float)
    return float(K[0, 2]), float(K[1, 2])


def tag_center_uv(corners):
    """Tâm tag trên ảnh = GIAO 2 ĐƯỜNG CHÉO của tứ giác 4 góc (chiếu phối cảnh giữ giao điểm đường chéo,
    nên đây là ảnh của tâm hình vuông – trung bình 4 góc thì KHÔNG đúng khi nhìn xiên).
    corners: 4 góc theo thứ tự vòng quanh (thứ tự nào cũng được, miễn là vòng quanh). -> (u, v) hoặc None."""
    p = np.asarray(corners, dtype=float).reshape(4, 2)
    a, b = p[0], p[2]                       # chéo 1: góc 0 -> góc 2
    c, d = p[1], p[3]                       # chéo 2: góc 1 -> góc 3
    r, s = b - a, d - c
    den = r[0] * s[1] - r[1] * s[0]
    if abs(den) < 1e-9:                     # 2 chéo song song: tag suy biến trên ảnh
        return None
    t = ((c[0] - a[0]) * s[1] - (c[1] - a[1]) * s[0]) / den
    return float(a[0] + t * r[0]), float(a[1] + t * r[1])


def center_offset(corners, K):
    """-> (dx, dy) px từ tâm tag tới điểm chính (cx, cy); dương = tâm tag nằm bên PHẢI / DƯỚI điểm chính."""
    c = tag_center_uv(corners)
    if c is None:
        return None
    cx, cy = principal_point(K)
    return c[0] - cx, c[1] - cy


def is_centered(dx, dy, tol=CENTER_TOL_PX):
    """Cờ "GIỮA ẢNH": CẢ |dx| và |dy| <= tol."""
    return dx is not None and dy is not None and abs(dx) <= tol and abs(dy) <= tol



# ------------------------------------------------------------------------------------- hình học hiển thị
def tag_pose_in_camera(corners, size_m, K, n_c=None):
    """4 góc detector (thứ tự pupil_apriltags) -> (rvec, tvec) hệ tag quy ước AprilTag, cùng objp + IPPE_SQUARE
    như localize. Có n_c (nghiệm localize đã chọn) -> lấy nghiệm IPPE có pháp tuyến gần nhất, không thì sai số nhỏ nhất."""
    imgp = np.asarray(corners, dtype=np.float64).reshape(4, 1, 2)
    try:
        n, rvecs, tvecs, errs = cv2.solvePnPGeneric(_objp(size_m), imgp, K, None, flags=cv2.SOLVEPNP_IPPE_SQUARE)
    except cv2.error:
        return None
    if not n:
        return None
    k = 0
    if n_c is not None and n > 1:
        nc = np.asarray(n_c, float)
        k = int(np.argmax([abs(float(cv2.Rodrigues(rv)[0][:, 2] @ nc)) for rv in rvecs]))
    return np.asarray(rvecs[k], float).ravel(), np.asarray(tvecs[k], float).ravel()


def axes_uv(K, rvec, tvec, length_m):
    """Chiếu gốc + đầu 3 trục tag (x, y, z, dài length_m) -> mảng 4x2 px: [gốc, x, y, z]."""
    P = np.array([[0, 0, 0], [length_m, 0, 0], [0, length_m, 0], [0, 0, length_m]], dtype=np.float64)
    uv, _ = cv2.projectPoints(P, np.asarray(rvec, float), np.asarray(tvec, float), np.asarray(K, float), None)
    return uv.reshape(4, 2)


def rpy_from_R(R_ref_cam):
    """Tách R (vector camera -> vector hệ tham chiếu) theo đúng quy ước extrinsic của geometry.base_cam_rotation:
    R = Rz(yaw)·Ry(pitch)·Rx(roll)·R_BASE_CAM0 -> (roll, pitch, yaw) độ. pitch dương = chúi xuống."""
    M = np.asarray(R_ref_cam, float) @ geo.R_BASE_CAM0.T
    yaw = math.atan2(M[1, 0], M[0, 0])
    pitch = math.asin(max(-1.0, min(1.0, -M[2, 0])))
    roll = math.atan2(M[2, 1], M[2, 2])
    return math.degrees(roll), math.degrees(pitch), math.degrees(yaw)


def camera_pose_from_tag(uv_tl_tr_br_bl, tag, K, n_c=None):
    """Vị trí CAMERA (tâm quang học) trong hệ bản đồ từ 1 tag – KHÔNG dùng extrinsic, KHÔNG phải tâm xe.
    uv: 4 góc đã xếp TL, TR, BR, BL (như localize, nhìn từ trong phòng). Hệ cục bộ của tag: X phải, Y lên,
    Z = pháp tuyến vào phòng -> objp đúng thứ tự IPPE_SQUARE. -> dict {x, y, z (m), roll, pitch, yaw (độ),
    R_map_cam} hoặc None."""
    h = tag.size_m / 2
    objp = np.array([[-h, h, 0], [h, h, 0], [h, -h, 0], [-h, -h, 0]], dtype=np.float64)
    imgp = np.asarray(uv_tl_tr_br_bl, dtype=np.float64).reshape(4, 1, 2)
    try:
        n, rvecs, tvecs, errs = cv2.solvePnPGeneric(objp, imgp, np.asarray(K, float), None,
                                                    flags=cv2.SOLVEPNP_IPPE_SQUARE)
    except cv2.error:
        return None
    if not n:
        return None
    cands = []
    for rv, tv, er in zip(rvecs, tvecs, np.asarray(errs, float).ravel()):
        R = cv2.Rodrigues(rv)[0]
        score = -float(er)
        if n_c is not None:                  # trục Z cục bộ (vào phòng = về phía camera) phải trùng n_c của localize
            score = float(R[:, 2] @ np.asarray(n_c, float))
        cands.append((score, R, np.asarray(tv, float).ravel(), float(er)))
    _, R_cl, t, er = max(cands, key=lambda c: c[0])
    nrm = np.array([math.cos(tag.yaw), math.sin(tag.yaw), 0.0])
    up = np.array([0.0, 0.0, 1.0])
    right = np.cross(up, nrm)
    R_map_local = np.column_stack([right, up, nrm])
    R_map_cam = R_map_local @ R_cl.T
    c = np.array([tag.x, tag.y, tag.z]) - R_map_cam @ t
    roll, pitch, yaw = rpy_from_R(R_map_cam)
    return {"x": float(c[0]), "y": float(c[1]), "z": float(c[2]), "roll": roll, "pitch": pitch, "yaw": yaw,
            "reproj": er, "R_map_cam": R_map_cam}


def camera_pose_from_robot(pose, ext):
    """Camera trong phòng suy từ pose XE (x, y, th) + extrinsic yaml (phụ thuộc extrinsic đang hiệu chuẩn)."""
    x, y, th = pose
    Rz = geo.rot_z(th)
    c = np.array([x, y, 0.0]) + Rz @ ext.t
    roll, pitch, yaw = rpy_from_R(Rz @ ext.R)
    return {"x": float(c[0]), "y": float(c[1]), "z": float(c[2]), "roll": roll, "pitch": pitch, "yaw": yaw}


def implied_extrinsic(cam, robot):
    """Có vị trí xe THẬT (nhập tay) + camera đo từ tag -> extrinsic tương ứng (x, y, z m; roll, pitch, yaw độ)
    theo cùng quy ước camera_extrinsic của apriltag.yaml. Chỉ để so sánh nhanh; --fit của check_pose mới là chuẩn."""
    x, y, th = robot
    Rz = geo.rot_z(th)
    t = Rz.T @ (np.array([cam["x"], cam["y"], cam["z"]]) - np.array([x, y, 0.0]))
    roll, pitch, yaw = rpy_from_R(Rz.T @ cam["R_map_cam"])
    return {"x": float(t[0]), "y": float(t[1]), "z": float(t[2]), "roll": roll, "pitch": pitch, "yaw": yaw}


# ------------------------------------------------------------------------------------- phơi sáng
def _hist256(g):
    """Histogram 256 mức của ảnh uint8 (cv2.calcHist, đếm nguyên nên chính xác) hoặc None nếu không phải uint8."""
    if g.dtype != np.uint8:
        return None
    return cv2.calcHist([np.ascontiguousarray(g)], [0], None, [256], [0, 256]).ravel().astype(np.int64)


def _pct_hist(cum, n, q):
    """Phân vị q (0..100) từ histogram tích luỹ, nội suy tuyến tính GIỐNG HỆT np.percentile mặc định
    (hạng (n-1)·q/100 giữa hai thống kê thứ tự kề nhau)."""
    r = (n - 1) * q / 100.0
    k = int(math.floor(r))
    lo = int(np.searchsorted(cum, k, side="right"))        # giá trị nhỏ nhất có tích luỹ > k
    hi = int(np.searchsorted(cum, min(k + 1, n - 1), side="right"))
    return lo + (r - k) * (hi - lo)


def exposure_stats(gray, _h=None):
    """-> {sat, dark (tỉ lệ 0..1), mean, p50, p99}.
    Ảnh uint8: tính từ MỘT histogram (thay np.percentile sắp xếp cả ảnh – 2026-12-18); kết quả bằng cách cũ."""
    g = np.asarray(gray)
    n = float(g.size) or 1.0
    h = _h if _h is not None else _hist256(g)
    if h is None or g.size == 0:
        return {"sat": float(np.count_nonzero(g >= SAT_LEVEL)) / n, "dark": float(np.count_nonzero(g <= DARK_LEVEL)) / n,
                "mean": float(g.mean()), "p50": float(np.percentile(g, 50)), "p99": float(np.percentile(g, 99))}
    cum = np.cumsum(h)
    lv = np.arange(256)
    return {"sat": float(h[lv >= SAT_LEVEL].sum()) / n, "dark": float(h[lv <= DARK_LEVEL].sum()) / n,
            "mean": float((h * lv).sum()) / n, "p50": float(_pct_hist(cum, g.size, 50)),
            "p99": float(_pct_hist(cum, g.size, 99))}


def sang_vung_tag(gray, ds_goc):
    """Độ sáng TB của các tag, tính cả viền trắng quanh tag (tứ giác nới 10/8 quanh tâm: một ô trắng mỗi phía). Chỉ lấy viền đen
    trở vào thì ~70 % là mực đen, không thể đạt mức 150 mà không cháy trắng. Không có tag -> None."""
    if not len(ds_goc):
        return None
    mask = np.zeros(np.asarray(gray).shape[:2], np.uint8)
    for uv in ds_goc:
        p = np.asarray(uv, float).reshape(4, 2)
        tam = p.mean(axis=0)
        cv2.fillConvexPoly(mask, np.round(tam + (p - tam) * 1.25).astype(np.int32), 1)
    n = int(np.count_nonzero(mask))
    return float(cv2.mean(gray, mask)[0]) if n else None


def region_box(uv, shape, grow=REGION_GROW):
    """Khung bao 4 góc nới `grow` mỗi phía, kẹp trong ảnh -> (x0, y0, x1, y1) hoặc None (ngoài ảnh)."""
    uv = np.asarray(uv, float).reshape(-1, 2)
    h, w = shape[:2]
    x0, y0 = uv.min(axis=0)
    x1, y1 = uv.max(axis=0)
    gx, gy = (x1 - x0) * grow, (y1 - y0) * grow
    x0, x1 = int(max(0, math.floor(x0 - gx))), int(min(w, math.ceil(x1 + gx)))
    y0, y1 = int(max(0, math.floor(y0 - gy))), int(min(h, math.ceil(y1 + gy)))
    if x1 - x0 < 2 or y1 - y0 < 2:
        return None
    return x0, y0, x1, y1


def region_stats(gray, uv):
    """Phơi sáng vùng quanh tag (gồm viền trắng) -> {sat, dark, lo, hi, contrast, warn, box} hoặc None.
    Ô đen của tag tối đen là bình thường -> chỉ cảnh báo khi CHÁY (> REGION_SAT_WARN) hoặc tương phản thấp."""
    b = region_box(uv, gray.shape)
    if b is None:
        return None
    roi = gray[b[1]:b[3], b[0]:b[2]]
    h = _hist256(roi)
    s = exposure_stats(roi, h)
    if h is None:
        lo, hi = float(np.percentile(roi, 5)), float(np.percentile(roi, 95))
    else:
        cum = np.cumsum(h)
        lo, hi = float(_pct_hist(cum, roi.size, 5)), float(_pct_hist(cum, roi.size, 95))
    s.update(box=b, lo=lo, hi=hi, contrast=hi - lo)
    warn = []
    if s["sat"] > REGION_SAT_WARN:
        warn.append(f"vùng tag CHÁY {100 * s['sat']:.0f} %")
    if s["contrast"] < REGION_MIN_CONTRAST:
        warn.append(f"TƯƠNG PHẢN THẤP {s['contrast']:.0f} (< {REGION_MIN_CONTRAST})")
    s["warn"] = "; ".join(warn)
    return s


def undistort_like_localize(loc, img):
    """Khử méo ĐÚNG như `Localizer.process_raw` (cùng kiểm tra độ phân giải, cùng map1/map2, INTER_LINEAR).
    Có hàm riêng để `analyze` chỉ remap MỘT lần rồi đưa chính ảnh đó cho `process_undistorted`
    (trước đây remap 2 lần: 1 lần trong process_raw rồi 1 lần nữa để vẽ – mất thêm ~2–5 ms/khung)."""
    h, w = img.shape[:2]
    if (w, h) != loc.size:
        raise SourceError(f"khung hinh {w}x{h}, hieu chuan chi dung cho {loc.size[0]}x{loc.size[1]} "
                          "-> tu choi chay")
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if img.ndim == 3 else img
    return cv2.remap(gray, loc.map1, loc.map2, cv2.INTER_LINEAR)


# ------------------------------------------------------------------------------------- phân tích 1 khung
def detect_pose(loc, cfg, gray_raw, undistorted=False):
    """CHẶNG NẶNG: khử méo + detect + giải tư thế (đúng pipeline localize) -> (und, res, dets).
    Tách riêng để tagview chạy nó trên luồng khác với chặng chẩn đoán / vẽ (ống nhiều chặng)."""
    rec = attach_recorder(loc)
    und = gray_raw if undistorted else undistort_like_localize(loc, gray_raw)
    _t = prof.bat()
    res = loc.process_undistorted(und, lenient=True)           # cùng detector / bộ lọc / yaml như localize
    prof.ghi("B.process_undistorted", _t)
    return und, res, list(rec.last)


def analyze(loc, cfg, gray_raw, undistorted=False, robot=None):
    """Chạy đúng pipeline localize trên 1 khung xám -> (ảnh xám đã khử méo, dict chẩn đoán).
    undistorted=True: ảnh đã khử méo (chế độ giả lập / Localizer test) -> process_undistorted.
    robot: (x, y, th) xe THẬT do người dùng nhập (tuỳ chọn) -> thêm tag dự kiến + extrinsic suy ra."""
    und, res, dets = detect_pose(loc, cfg, gray_raw, undistorted)
    return und, describe(loc, cfg, und, res, dets, robot)


def describe(loc, cfg, und, res, dets, robot=None):
    """CHẶNG NHẸ: từ kết quả của `detect_pose` dựng dict chẩn đoán cho trang (không chạy lại detector)."""
    f = cfg.filters
    cx0, cy0 = principal_point(loc.K)                     # ĐIỂM CHÍNH của new_camera_matrix (không phải w/2, h/2)
    tags_out = []
    it = iter(res["tags"])
    for det in dets:
        tag = cfg.tags.get(det.tag_id)
        corners = np.asarray(det.corners, float).reshape(4, 2)
        if tag is None:
            o = {"id": int(det.tag_id), "margin": float(det.decision_margin), "hamming": int(det.hamming),
                 "reject": "id_la"}
        else:
            o = next(it)
        row = {"id": int(o["id"]), "corners": corners.tolist(), "margin": _f(o.get("margin"), 1),
               "hamming": int(o.get("hamming", 0)), "view_deg": _f(o.get("view"), 1), "dist_m": _f(o.get("d"), 3),
               "reproj_px": _f(o.get("reproj"), 2), "dz_mm": _f(o["dz"] * 1000, 0) if "dz" in o else None,
               "edge_px": _f(o.get("edge_px"), 0), "edge_side": o.get("edge_side"), "amb": bool(o.get("amb")),
               "known": tag is not None, "accepted": "reject" not in o, "reject": o.get("reject"),
               "check_pose_ok": "uv" in o}
        row["reason_short"], row["reason"] = reason_text(o, f, tag, res)
        row["also"] = [] if tag is None else [v for v in all_violations(o, f, tag) if v != o.get("reject")]
        row["also_text"] = [reason_text({**o, "reject": v}, f, tag)[1] for v in row["also"]]
        # Tag trang NHẬN nhưng dịch vụ gửi POSE sẽ loại (trang chạy lenient=True) – chỉ hiển thị.
        row["dich_vu_bo"] = dich_vu_bo(o, f, tag)
        row["dich_vu_bo_text"] = [reason_text({**o, "reject": v}, f, tag)[1] for v in row["dich_vu_bo"]]
        row["edge_warn"] = (row["edge_px"] is not None and row["edge_px"] < f["edge_warn_px"])
        ctr = tag_center_uv(corners)                      # tâm tag (giao 2 đường chéo) + lệch so với (cx, cy)
        off = None if ctr is None else (ctr[0] - cx0, ctr[1] - cy0)
        row["center_uv"] = None if ctr is None else [round(v, 2) for v in ctr]
        row["dx_px"] = None if off is None else round(off[0], 1)
        row["dy_px"] = None if off is None else round(off[1], 1)
        row["centered"] = bool(off is not None and is_centered(off[0], off[1]))
        _t = prof.bat()
        reg = region_stats(und, corners)
        prof.ghi("B2.region_stats", _t)
        row["region"] = None if reg is None else {k: (round(v, 4) if isinstance(v, float) else v)
                                                  for k, v in reg.items()}
        row["axes"] = None
        row["camera"] = None
        row["extr"] = None
        if tag is not None:
            _t = prof.bat()
            pr = tag_pose_in_camera(corners, tag.size_m, loc.K, o.get("n_c"))
            prof.ghi("B2.solvePnP.tag_pose", _t)
            if pr is not None:
                row["axes"] = axes_uv(loc.K, pr[0], pr[1], tag.size_m / 2).tolist()
            if o.get("order") is not None:
                _t = prof.bat()
                cam = camera_pose_from_tag(corners[o["order"]], tag, loc.K, o.get("n_c"))
                prof.ghi("B2.solvePnP.cam_pose", _t)
                if cam is not None:
                    if robot is not None:
                        row["extr"] = {k: round(v, 4 if k in "xyz" else 2)
                                       for k, v in implied_extrinsic(cam, robot).items()}
                    row["camera"] = {k: round(v, 4 if k in "xyz" else 2) for k, v in cam.items() if k != "R_map_cam"}
        tags_out.append(row)
    _t = prof.bat()
    _exp = exposure_stats(und)
    prof.ghi("B2.exposure_stats", _t)
    out = {"tags": tags_out, "n_det": len(dets), "n_used": res["n_used"], "pose": None, "camera": None,
           "conf": _f(res["conf"], 3), "rms": _f(res["rms"], 2), "sig_mm": _f(res["sig_mm"], 0),
           "sig_deg": _f(res["sig_deg"], 1), "amb": bool(res["amb"]), "exposure": _exp,
           "principal": [round(cx0, 2), round(cy0, 2)], "center_tol_px": CENTER_TOL_PX,
           # số tag mà DỊCH VỤ gửi POSE cũng nhận; 0 = pose dưới đây chỉ để chẩn đoán, dịch vụ không gửi gì
           "n_dich_vu": sum(1 for t in tags_out if t["accepted"] and not t.get("dich_vu_bo"))}
    if res["pose"] is not None:
        x, y, th = res["pose"]
        out["pose"] = {"x": round(x, 4), "y": round(y, 4), "yaw": round(math.degrees(th), 2)}
        out["camera"] = {k: round(v, 4 if k in "xyz" else 2)
                         for k, v in camera_pose_from_robot(res["pose"], cfg.extrinsic).items()}
    out["predicted"] = predicted_tags(loc, cfg, robot, und) if robot is not None else []
    return out


def predicted_tags(loc, cfg, robot, und):
    """Xe ở robot (nhập tay) -> các tag mà hình học + extrinsic hiện tại bảo là nằm trong khung (khung chiếu,
    thống kê phơi sáng vùng đó). Dùng khi detector KHÔNG thấy tag: vùng đó có bị cháy không?"""
    out = []
    w, h = cfg.image_size
    for t in cfg.tags.values():
        C = geo.tag_corners_map(t.x, t.y, t.z, t.yaw, t.size_m)
        uv, z = geo.project_points(robot, cfg.extrinsic, loc.K, C)
        t_c, n_c = geo.observe_tag(robot, cfg.extrinsic, (t.x, t.y, t.z), t.yaw)
        if np.any(z <= 0.05) or float(n_c @ t_c) >= 0:
            continue
        if uv[:, 0].max() < 0 or uv[:, 0].min() >= w or uv[:, 1].max() < 0 or uv[:, 1].min() >= h:
            continue
        inside = bool(np.all((uv[:, 0] >= 0) & (uv[:, 0] < w) & (uv[:, 1] >= 0) & (uv[:, 1] < h)))
        reg = region_stats(und, uv)
        out.append({"id": t.id, "corners": uv.tolist(), "inside": inside,
                    "view_deg": round(geo.view_angle_deg(t_c, n_c), 1), "dist_m": round(float(np.linalg.norm(t_c)), 3),
                    "region": None if reg is None else {k: (round(v, 4) if isinstance(v, float) else v)
                                                        for k, v in reg.items()}})
    return out


# ------------------------------------------------------------------------------------- vẽ
C_OK = (255, 255, 0)        # BGR cyan: tag ĐƯỢC NHẬN
C_BAD = (255, 0, 255)       # magenta: tag BỊ LOẠI
C_UNK = (150, 150, 150)     # xám: ID lạ
C_PRED = (255, 255, 255)    # trắng nét đứt: tag dự kiến
C_CTR_OK = (0, 165, 255)    # cam: dấu thập ĐIỂM CHÍNH (cx, cy) + tâm tag
C_SAT = (0, 255, 255)       # vàng: điểm ảnh cháy
AX_COL = ((0, 0, 255), (0, 200, 0), (255, 0, 0))   # x đỏ, y lục, z lam
C_STALE = (130, 130, 130)   # xám: overlay vẽ từ kết quả tư thế ĐÃ CŨ (xem STALE_MS của app.py)
STALE_AX = (C_STALE, C_STALE, C_STALE)


def _dashed(img, a, b, col, th=1, dash=6):
    a, b = np.asarray(a, float), np.asarray(b, float)
    L = float(np.linalg.norm(b - a))
    n = max(1, int(L / dash))
    for k in range(0, n, 2):
        p = a + (b - a) * k / n
        q = a + (b - a) * min(k + 1, n) / n
        cv2.line(img, tuple(int(round(v)) for v in p), tuple(int(round(v)) for v in q), col, th, cv2.LINE_AA)


def _text(img, s, org, col, scale=0.45):
    x, y = int(org[0]), int(org[1])
    h, w = img.shape[:2]
    (tw, tht), _ = cv2.getTextSize(s, cv2.FONT_HERSHEY_SIMPLEX, scale, 1)
    x = max(1, min(w - tw - 2, x))
    y = max(tht + 2, min(h - 3, y))
    cv2.rectangle(img, (x - 2, y - tht - 3), (x + tw + 2, y + 3), (0, 0, 0), -1)
    cv2.putText(img, s, (x, y), cv2.FONT_HERSHEY_SIMPLEX, scale, col, 1, cv2.LINE_AA)


def draw_principal(img, diag, stale=False):
    """Vạch nối từ ĐIỂM CHÍNH (cx, cy) tới tâm mỗi tag. Dấu tâm + ô dung sai do trang vẽ (static/luoi.js).
    `stale`: tâm tag lấy từ kết quả tư thế đã cũ -> vẽ xám như phần còn lại của overlay.
    Số đo (cx, cy, dx, dy) KHÔNG vẽ lên ảnh: trang hiện ở dòng chữ ngay dưới ảnh (1.8.0)."""
    pp = diag.get("principal")
    if not pp:
        return
    cx, cy = int(round(pp[0])), int(round(pp[1]))
    C_CTR = C_STALE if stale else C_CTR_OK
    for t in diag["tags"]:
        c = t.get("center_uv")
        if not c:
            continue
        p = (int(round(c[0])), int(round(c[1])))
        cv2.drawMarker(img, p, C_CTR, cv2.MARKER_CROSS, 10, 1, cv2.LINE_AA)
        cv2.line(img, (cx, cy), p, C_CTR, 1, cv2.LINE_AA)


def draw_overlay(und_gray, diag, show_sat=True, stale=False):
    """Ảnh xám đã khử méo + kết quả analyze -> ảnh BGR có overlay.

    Từ 1.8.0 ảnh chỉ giữ HÌNH: khung tag, chữ ID nhỏ, vạch lệch, khung đứt nét dự kiến. Mọi số đo
    trang hiện ở dòng dưới ảnh. `diag` = None: chỉ đổi màu. `stale` (đường hiển thị chạy nhanh hơn đường giải
    tư thế, 2026-11-26): vẽ toàn bộ overlay bằng XÁM để không ai đọc nó như thể thuộc đúng khung này."""
    img = cv2.cvtColor(und_gray, cv2.COLOR_GRAY2BGR)
    if show_sat:
        m = und_gray >= SAT_LEVEL
        img[m] = (0.4 * img[m] + 0.6 * np.array(C_SAT)).astype(np.uint8)
    if diag is None:
        return img
    for p in diag.get("predicted", []):
        uv = np.asarray(p["corners"])
        for k in range(4):
            _dashed(img, uv[k], uv[(k + 1) % 4], C_PRED, 1)
    for t in diag["tags"]:
        col = C_UNK if not t["known"] else (C_OK if t["accepted"] else C_BAD)
        if stale:
            col = C_STALE
        uv = np.asarray(t["corners"])
        pts = uv.round().astype(np.int32).reshape(-1, 1, 2)
        cv2.polylines(img, [pts], True, col, 2, cv2.LINE_AA)
        if t["axes"] is not None:
            ax = np.asarray(t["axes"])
            o = tuple(int(round(v)) for v in ax[0])
            axc = STALE_AX if stale else AX_COL
            for k in range(3):
                cv2.arrowedLine(img, o, tuple(int(round(v)) for v in ax[k + 1]), axc[k], 2, cv2.LINE_AA,
                                tipLength=0.2)
        _text(img, f"ID{t['id']}", (uv[:, 0].min(), uv[:, 1].min() - 6), col)
    draw_principal(img, diag, stale)
    return img
