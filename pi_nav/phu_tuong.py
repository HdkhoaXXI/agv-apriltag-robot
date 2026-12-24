# -*- coding: utf-8 -*-
"""ĐỘ PHỦ TƯỜNG của lộ trình dò tag (AGV Map 2.4.0, người dùng yêu cầu 2026-12-19).

Chế độ DÒ tag là lúc **chưa biết tag ở đâu** (bảng tag có thể sai, có thể thiếu): vì vậy ở đây
KHÔNG dùng bảng tag, ID hay toạ độ tag nào. Thước đo duy nhất là **chu vi tường được camera quét
qua**: tag dán trên tường, nên đoạn tường nào lọt vào quạt tầm nhìn ở đủ hai điểm dừng khác nhau
thì tag dán ở đó (nếu có) sẽ được thấy từ hai chỗ.

Thuần hình học, không phần cứng, không đọc file. Camera mô tả bằng dict `cam`:
`{x_mm, y_mm, yaw_deg, fov_x_deg, d_min_mm, d_max_mm}` (x, y, yaw = extrinsic trong hệ XE; dải
khoảng cách lấy từ `khao_sat.DIST_MIN_M / DIST_MAX_M`).

Quy ước: một đoạn tường được coi là QUÉT ĐƯỢC từ (x, y, hướng) khi cả bốn điều kiện cùng đúng:
  1. tâm đoạn cách camera trong dải `d_min_mm … d_max_mm`;
  2. tâm đoạn nằm trong quạt ngang `fov_x_deg` quanh trục camera;
  3. góc tới (giữa tia nhìn và pháp tuyến đoạn) ≤ `GOC_TOI_DA_DEG` – nhìn quá chếch thì tag trên
     đoạn đó không đọc được;
  4. tia camera → tâm đoạn không bị cạnh tường khác hay hình cấm che.
"""
from __future__ import annotations

import math

import tuong_phong

DOAN_MM = 250                 # chiều dài danh định một đoạn tường (chia đều mỗi cạnh)
GOC_TOI_DA_DEG = 65           # góc tới tối đa coi là quét được
PHU_MOI_DOAN = 2              # mỗi đoạn tường cần được quét từ >= bấy nhiêu ĐIỂM dừng khác nhau
NAC_DO = 45                   # ứng viên hướng cách nhau 45 độ


def _chuan_huong(h):
    """Đưa về số nguyên độ trong (-180, 180]."""
    h = int(round(h)) % 360
    return h - 360 if h > 180 else h


def _nguoc_kim(pts):
    """Đa giác xếp ngược chiều kim đồng hồ? (diện tích có dấu > 0)"""
    s = 0.0
    for a, b in tuong_phong.canh(pts):
        s += a[0] * b[1] - a[1] * b[0]
    return s > 0


def doan_tuong(tuong, buoc_mm=DOAN_MM):
    """Chia chu vi đa giác tường thành các đoạn dài ~`buoc_mm`.

    -> [{x1, y1, x2, y2, xm, ym, dai_mm, nx, ny, canh}] với (nx, ny) = pháp tuyến hướng VÀO phòng,
    `canh` = chỉ số cạnh gốc (để bỏ qua khi xét che khuất)."""
    pts = [[float(p[0]), float(p[1])] for p in tuong]
    trai = _nguoc_kim(pts)                     # ngược kim đồng hồ -> trong phòng nằm BÊN TRÁI cạnh
    ra = []
    for k, (a, b) in enumerate(tuong_phong.canh(pts)):
        dx, dy = b[0] - a[0], b[1] - a[1]
        dai = math.hypot(dx, dy)
        if dai <= 0:
            continue
        n = max(1, int(round(dai / float(buoc_mm))))
        ux, uy = dx / dai, dy / dai
        nx, ny = (-uy, ux) if trai else (uy, -ux)
        for m in range(n):
            t0, t1 = m / float(n), (m + 1) / float(n)
            x1, y1 = a[0] + dx * t0, a[1] + dy * t0
            x2, y2 = a[0] + dx * t1, a[1] + dy * t1
            ra.append({"x1": x1, "y1": y1, "x2": x2, "y2": y2,
                       "xm": (x1 + x2) / 2.0, "ym": (y1 + y2) / 2.0,
                       "dai_mm": dai / n, "nx": nx, "ny": ny, "canh": k})
    return ra


def tam_camera(cam, x_mm, y_mm, h_deg):
    """(cx, cy, trục camera rad) khi tâm xe ở (x_mm, y_mm) và xe quay `h_deg` độ."""
    h = math.radians(h_deg)
    c, s = math.cos(h), math.sin(h)
    cx = x_mm + c * cam["x_mm"] - s * cam["y_mm"]
    cy = y_mm + s * cam["x_mm"] + c * cam["y_mm"]
    return cx, cy, h + math.radians(cam["yaw_deg"])


def _canh_chan(tuong, hinh_cam):
    """[(a, b, chỉ số cạnh tường hoặc None)] – mọi đoạn có thể che tia nhìn."""
    ra = [(tuple(a), tuple(b), k)
          for k, (a, b) in enumerate(tuong_phong.canh([(float(p[0]), float(p[1])) for p in tuong]))]
    for h in hinh_cam or ():
        x0, x1 = float(h["x_min_mm"]), float(h["x_max_mm"])
        y0, y1 = float(h["y_min_mm"]), float(h["y_max_mm"])
        goc = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
        ra += [(goc[m], goc[(m + 1) % 4], None) for m in range(4)]
    return ra


def _che(a, b, chan, bo_canh):
    """Đoạn (a, b) bị một cạnh tường khác hoặc hình cấm cắt?"""
    for c, d, k in chan:
        if k is not None and k == bo_canh:
            continue
        if tuong_phong._cham(a, b, c, d):
            return True
    return False


def doan_thay(cam, x_mm, y_mm, h_deg, doans, tuong, hinh_cam=(), chan=None):
    """Chỉ số các đoạn tường quét được từ tư thế (x, y, h_deg). -> set[int]
    `chan` = `_canh_chan(...)` tính sẵn (gọi nhiều lần thì nên truyền vào)."""
    if chan is None:
        chan = _canh_chan(tuong, hinh_cam)
    cx, cy, truc = tam_camera(cam, x_mm, y_mm, h_deg)
    nua = math.radians(cam["fov_x_deg"]) / 2.0
    goc_max = math.cos(math.radians(GOC_TOI_DA_DEG))
    ra = set()
    for k, s in enumerate(doans):
        dx, dy = s["xm"] - cx, s["ym"] - cy
        d = math.hypot(dx, dy)
        if d <= 0 or not cam["d_min_mm"] <= d <= cam["d_max_mm"]:
            continue
        a = math.atan2(dy, dx) - truc
        if abs(math.atan2(math.sin(a), math.cos(a))) > nua:
            continue
        if (-dx / d) * s["nx"] + (-dy / d) * s["ny"] < goc_max:        # nhìn quá chếch mặt tường
            continue
        # lùi 1 ‰ để tia không "chạm" chính đoạn đích
        if _che((cx, cy), (cx + dx * 0.999, cy + dy * 0.999), chan, s["canh"]):
            continue
        ra.add(k)
    return ra


def ung_vien(khung, tuong, cam, doans, hinh_cam=None, nac_do=NAC_DO):
    """{(i, j): {hướng độ: frozenset(chỉ số đoạn)}} cho mọi ô lập đường được của khung.
    Chỉ giữ hướng quét được >= 1 đoạn. Tính MỘT lần rồi dùng lại (người gọi nhớ đệm)."""
    hc = tuong_phong.hinh_cam(khung) if hinh_cam is None else hinh_cam
    chan = _canh_chan(tuong, hc)
    ra = {}
    for (i, j) in sorted(tuong_phong.o_lap(khung)):
        x, y = tuong_phong.tam_o(i, j)
        for h in range(-180 + nac_do, 181, nac_do):
            s = doan_thay(cam, x, y, h, doans, tuong, hc, chan)
            if s:
                ra.setdefault((i, j), {})[_chuan_huong(h)] = frozenset(s)
    return ra


def dem_phu(cam, diem, doans, tuong, hinh_cam=()):
    """Số ĐIỂM dừng khác nhau quét được mỗi đoạn. `diem` = [{x_mm, y_mm, huong: [độ]}] (điểm về
    không hướng thì không tính). -> [int] cùng thứ tự `doans`."""
    dem = [0] * len(doans)
    chan = _canh_chan(tuong, hinh_cam)
    for p in diem:
        thay = set()
        for h in (p.get("huong") or []):
            thay |= doan_thay(cam, p["x_mm"], p["y_mm"], h, doans, tuong, hinh_cam, chan)
        for k in thay:
            dem[k] += 1
    return dem


def mau(n):
    """Màu của một đoạn theo số điểm quét được: xanh >= 2, vàng 1, đỏ 0."""
    return "xanh" if n >= PHU_MOI_DOAN else ("vang" if n else "do")


def tom_tat(doans, dem):
    """{dai_mm, phan_tram, phan_tram_1, n_do, n_vang, n_xanh, dai_do_mm} – `phan_tram` = % chu vi
    tường được quét từ >= PHU_MOI_DOAN điểm."""
    tong = sum(s["dai_mm"] for s in doans) or 1.0
    dai = {"do": 0.0, "vang": 0.0, "xanh": 0.0}
    for s, n in zip(doans, dem):
        dai[mau(n)] += s["dai_mm"]
    return {"dai_mm": round(tong, 1), "phan_tram": round(100.0 * dai["xanh"] / tong, 1),
            "phan_tram_1": round(100.0 * (dai["xanh"] + dai["vang"]) / tong, 1),
            "n_do": sum(1 for n in dem if n == 0), "n_vang": sum(1 for n in dem if n == 1),
            "n_xanh": sum(1 for n in dem if n >= PHU_MOI_DOAN),
            "dai_do_mm": round(dai["do"], 1)}


def goi_y(uv, dem, diem_co, so=3):
    """Gợi ý thêm điểm cho các đoạn đỏ / vàng: [{i, j, huong, n_moi}] xếp theo số đoạn chữa được.
    `uv` = `ung_vien(...)`, `diem_co` = {(i, j)} đã có trong kế hoạch."""
    thieu = {k for k, n in enumerate(dem) if n < PHU_MOI_DOAN}
    if not thieu:
        return []
    ds = []
    for (i, j), hs in uv.items():
        if (i, j) in diem_co:
            continue
        for h, s in hs.items():
            n = len(s & thieu)
            if n:
                ds.append({"i": i, "j": j, "huong": h, "n_moi": n})
    ds.sort(key=lambda d: (-d["n_moi"], d["i"], d["j"], d["huong"]))
    return ds[:so]
