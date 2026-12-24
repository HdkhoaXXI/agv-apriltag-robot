# -*- coding: utf-8 -*-
"""KHẢO SÁT TAG: đo lại vị trí tag (x, y, z, yaw) bằng camera khi xe tự đi dạo theo lộ trình quét.

Lõi THUẦN, không mở socket / cổng serial, không ghi apriltag.yaml:

  1. GHI   – `GhiKhaoSat`: nhận $ODO + $EVT (SCAN_DUNG / SCAN_DI) do phía gọi đọc từ esp.sock (CHỈ NGHE), và khung
             hình do `BoDoTag` (camlive 8081) đã dò; mỗi tag thấy trong một khung = một dòng CSV
             `data/<ngày>/khaosat_<giờ>_obs.csv` (cả tag lạ). Xe còn chạy / $ODO cũ > 0,5 s -> bỏ khung.
  2. PHÂN TÍCH – `phan_tich()`: PnP đã ghi -> extrinsic -> odo -> TÂM tag trên bản đồ; lọc, trung vị + MAD theo ID,
             Δ dọc tường / vuông góc tường / Δz / Δyaw so với bảng tag hiện hành; tag KHÔNG dời mà lệch > 30 mm thì
             báo nghi extrinsic / odo và KHÔNG đề xuất số. Khối yaml kiểu `add_tag.py` – CHỈ IN.

Tên cột góc dùng chung `check_pose.OBS_FIELDS` (một bản); phép "PnP tag -> toạ độ bản đồ" là
`geometry.tam_tag_ban_do` (một bản).
"""
from __future__ import annotations

import csv
import math
import os
import statistics
import threading
import time

import numpy as np

import geometry as geo
import tag_wls
import tin_tag
from check_pose import CORNERS, OBS_FIELDS

COT_GOC = list(OBS_FIELDS[-2 * len(CORNERS):])       # tl_u, tl_v, tr_u, ... (cùng tên với pose_*_obs.csv)
KS_FIELDS = ["gio", "vong", "diem", "huong_deg", "x_odo_mm", "y_odo_mm", "th_odo_deg",
             "tag_id", "known", "size_mm", "margin", "hamming", "dist_m", "view_deg", "rms_px",
             "tc_x", "tc_y", "tc_z", "nc_x", "nc_y", "nc_z"] + COT_GOC

# --- ngưỡng (bản 2.3.0)
VIEW_MAX_DEG = 45.0
DIST_MIN_M, DIST_MAX_M = 0.5, 2.5
LE_MEP_PX = 10.0                  # tâm góc tag sát mép ảnh hơn mức này -> bỏ
TUOI_ODO_MAX_S = 0.5
DOI_TAG_MM = 30.0                 # tag không dời mà lệch hơn mức này -> nghi extrinsic / odo
N_TOI_THIEU = 5                   # ít mẫu hơn: chỉ báo, không đề xuất
SIZE_MAC_DINH_MM = 168.5
ANH = (640, 480)


# ------------------------------------------------------------------------------------------- hình học
def pnp_tag(uv4, K, size_m):
    """4 góc (thứ tự `det.corners` của pupil_apriltags) -> các nghiệm IPPE [{t_c, n_c, reproj}], tốt nhất trước.
    Cùng mô hình / thứ tự điểm với `localize.Localizer._solve_tag`."""
    import cv2
    h = size_m / 2
    objp = np.array([[-h, h, 0], [h, h, 0], [h, -h, 0], [-h, -h, 0]], dtype=np.float64)
    imgp = np.asarray(uv4, dtype=np.float64).reshape(4, 1, 2)
    try:
        n, rvecs, tvecs, errs = cv2.solvePnPGeneric(objp, imgp, np.asarray(K, dtype=np.float64), None,
                                                    flags=cv2.SOLVEPNP_IPPE_SQUARE)
    except cv2.error:
        return []
    ra = []
    for rv, tv, er in zip(rvecs, tvecs, np.asarray(errs, dtype=float).ravel()):
        t_c = np.asarray(tv, dtype=float).ravel()
        R = cv2.Rodrigues(rv)[0]
        if not np.all(np.isfinite(t_c)) or not np.all(np.isfinite(R)):
            continue
        ra.append({"t_c": t_c, "n_c": geo.normal_towards_camera(R[:, 2], t_c), "R": R, "reproj": float(er),
                   "objp": objp})
    ra.sort(key=lambda c: c["reproj"])
    return ra


def quan_sat(det_corners, tag_id, margin, hamming, K, size_m, ext, prior_th=None, yaw_biet=None):
    """Một tag dò được -> dict quan sát (khoá của KS_FIELDS, trừ phần ngữ cảnh), hoặc None.
    Chọn nghiệm IPPE theo: yaw đã biết của tag (+ hướng xe prior) nếu có, không thì sai số chiếu lại nhỏ nhất."""
    ds = pnp_tag(det_corners, K, size_m)
    if not ds:
        return None
    best = ds[0]
    if len(ds) > 1 and prior_th is not None and yaw_biet is not None:
        def lech(c):
            n_b = ext.R @ c["n_c"]
            return abs(geo.wrap_pi(prior_th + math.atan2(n_b[1], n_b[0]) - yaw_biet))
        if ds[1]["reproj"] < max(2.0 * ds[0]["reproj"], 0.3):          # nhập nhằng: dùng yaw đã biết
            best = min(ds, key=lech)
    p_b = ext.R @ best["t_c"] + ext.t
    n_b = ext.R @ best["n_c"]
    P_b = (best["R"] @ best["objp"].T).T @ ext.R.T + p_b
    order = geo.classify_corners(P_b, p_b, n_b)
    if order is None:
        return None                                    # tag xoay 45° quanh pháp tuyến: không xếp được góc
    uv = np.asarray(det_corners, dtype=float).reshape(4, 2)[order]
    o = {"margin": float(margin), "hamming": int(hamming), "size_mm": size_m * 1000.0,
         "dist_m": float(np.linalg.norm(best["t_c"])), "view_deg": geo.view_angle_deg(best["t_c"], best["n_c"]),
         "rms_px": best["reproj"],
         "tc_x": best["t_c"][0], "tc_y": best["t_c"][1], "tc_z": best["t_c"][2],
         "nc_x": best["n_c"][0], "nc_y": best["n_c"][1], "nc_z": best["n_c"][2]}
    for k, c in enumerate(CORNERS):
        o[c + "_u"], o[c + "_v"] = float(uv[k, 0]), float(uv[k, 1])
    return o


class BoDoTag:
    """Ảnh GỐC 640×480 (camlive) -> danh sách quan sát (có cả tag LẠ). Dùng chung khâu khử méo + detector với
    `localize.Localizer`. Nạp chậm: import cv2 / pupil_apriltags khi dựng."""

    def __init__(self, cfg, loc=None):
        import cv2
        from localize import Localizer
        self.cv2 = cv2
        self.cfg = cfg
        self.loc = loc or Localizer(cfg)
        self.size_mac_dinh = SIZE_MAC_DINH_MM / 1000.0

    def __call__(self, img, prior_th=None):
        loc, cfg = self.loc, self.cfg
        gray = self.cv2.cvtColor(img, self.cv2.COLOR_BGR2GRAY) if img.ndim == 3 else img
        und = self.cv2.remap(gray, loc.map1, loc.map2, self.cv2.INTER_LINEAR)
        ra = []
        for det in loc.detector.detect(und):
            tag = cfg.tags.get(det.tag_id)
            size = tag.size_m if tag else self.size_mac_dinh
            o = quan_sat(det.corners, det.tag_id, det.decision_margin, det.hamming, loc.K, size, cfg.extrinsic,
                         prior_th, tag.yaw if tag else None)
            if o is None:
                continue
            o["tag_id"], o["known"] = int(det.tag_id), int(tag is not None)
            ra.append(o)
        return ra


# ------------------------------------------------------------------------------------------- GHI
class GhiKhaoSat:
    """Ghi CSV theo $EVT SCAN_DUNG … SCAN_DI. Thuần: không socket. `clock` tiêm được (test)."""

    def __init__(self, duong_csv, v_max_mm_s=10.0, w_max_mrad_s=30.0, on_dinh_s=0.5, clock=time.monotonic,
                 dong_ho=time.time):
        self.duong = os.fspath(duong_csv)
        self.v_max, self.w_max, self.on_dinh_s = float(v_max_mm_s), float(w_max_mrad_s), float(on_dinh_s)
        self._clock, self._dong_ho = clock, dong_ho
        self._lk = threading.Lock()
        self._odo = None            # (t, x_mm, y_mm, th_mrad, v, w)
        self._dung = None           # {vong, diem, huong, t}
        self._f = self._wr = None
        self.n_dong = 0
        self.n_khung = 0
        self.bo = {"xe_chay": 0, "odo_cu": 0, "chua_dung": 0, "khong_tag": 0}
        self.theo_tag = {}          # id -> số dòng
        self.vi_tri = {"vong": None, "diem": None, "huong": None, "xong": False}

    # ---- đầu vào từ esp.sock (CHỈ NGHE)
    def on_odo(self, x_mm, y_mm, th_mrad, v_mm_s, w_mrad_s):
        with self._lk:
            self._odo = (self._clock(), float(x_mm), float(y_mm), float(th_mrad), float(v_mm_s), float(w_mrad_s))

    def on_evt(self, code, vong=None, diem=None, huong=None):
        with self._lk:
            if code == "SCAN_DUNG":
                self._dung = {"vong": int(vong), "diem": int(diem), "huong": int(huong), "t": self._clock()}
                self.vi_tri.update(vong=int(vong), diem=int(diem), huong=int(huong))
            elif code in ("SCAN_DI", "SCAN_DONE"):
                self._dung = None
                if code == "SCAN_DONE":
                    self.vi_tri["xong"] = True

    # ---- chụp
    def co_the_chup(self):
        """-> (bool, lý do). Lý do ghép vào bộ đếm `bo`."""
        with self._lk:
            return self._co_the()

    def _co_the(self):
        now = self._clock()
        if self._dung is None:
            return False, "chua_dung"
        if self._odo is None or now - self._odo[0] > TUOI_ODO_MAX_S:
            return False, "odo_cu"
        if abs(self._odo[4]) > self.v_max or abs(self._odo[5]) > self.w_max or now - self._dung["t"] < self.on_dinh_s:
            return False, "xe_chay"
        return True, ""

    def ghi_khung(self, quan_sats):
        """Các quan sát của MỘT khung -> số dòng ghi (0 nếu xe đang chạy / $ODO cũ …). `quan_sats` = list dict từ
        `BoDoTag` (khoá tag_id, known + các khoá của KS_FIELDS)."""
        with self._lk:
            ok, ly = self._co_the()
            self.n_khung += 1
            if not ok:
                self.bo[ly] += 1
                return 0
            if not quan_sats:
                self.bo["khong_tag"] += 1
                return 0
            if self._f is None:
                os.makedirs(os.path.dirname(self.duong) or ".", exist_ok=True)
                self._f = open(self.duong, "w", newline="", encoding="utf-8")
                self._wr = csv.DictWriter(self._f, fieldnames=KS_FIELDS, extrasaction="ignore")
                self._wr.writeheader()
            d, odo = self._dung, self._odo
            gio = time.strftime("%H:%M:%S", time.localtime(self._dong_ho()))
            for o in quan_sats:
                row = {k: (round(v, 4) if isinstance(v, float) else v) for k, v in o.items()}
                row.update(gio=gio, vong=d["vong"], diem=d["diem"], huong_deg=d["huong"],
                           x_odo_mm=round(odo[1], 1), y_odo_mm=round(odo[2], 1),
                           th_odo_deg=round(math.degrees(odo[3] / 1000.0), 3))
                self._wr.writerow(row)
                self.theo_tag[int(o["tag_id"])] = self.theo_tag.get(int(o["tag_id"]), 0) + 1
                self.n_dong += 1
            self._f.flush()
            return len(quan_sats)

    def dong(self):
        with self._lk:
            if self._f is not None:
                self._f.close()
                self._f = self._wr = None

    def tien_do(self):
        with self._lk:
            return {**self.vi_tri, "n_dong": self.n_dong, "n_khung": self.n_khung, "bo": dict(self.bo),
                    "theo_tag": dict(sorted(self.theo_tag.items())), "csv": self.duong,
                    "dang_dung": self._dung is not None}


class VongChup(threading.Thread):
    """Luồng nền: khi `GhiKhaoSat.co_the_chup()` thì đọc một khung (camlive), dò, ghi. `nguon.read()` -> (ảnh|None, nhãn)."""

    def __init__(self, ghi, nguon, bo_do, nghi_s=0.15):
        super().__init__(name="khao-sat-chup", daemon=True)
        self.ghi, self.nguon, self.bo_do, self.nghi_s = ghi, nguon, bo_do, nghi_s
        self._dung_ev = threading.Event()
        self.loi = ""

    def run(self):
        while not self._dung_ev.wait(self.nghi_s):
            try:
                if not self.ghi.co_the_chup()[0]:
                    continue
                img, _ = self.nguon.read()
                if img is None:
                    continue
                self.ghi.ghi_khung(self.bo_do(img))
            except Exception as e:                          # noqa: BLE001 - luồng nền không được chết im lặng
                self.loi = f"{type(e).__name__}: {e}"

    def dung(self):
        self._dung_ev.set()
        self.join(2.0)
        self.ghi.dong()


# ------------------------------------------------------------------------------------------- PHÂN TÍCH
def doc_csv(duong):
    """CSV khảo sát -> list dict kiểu số."""
    ra = []
    with open(duong, newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            d = dict(r)
            for k in KS_FIELDS:
                if k in ("gio",):
                    continue
                try:
                    d[k] = float(d[k])
                except (KeyError, TypeError, ValueError):
                    d[k] = float("nan")
            for k in ("vong", "diem", "huong_deg", "tag_id", "known", "hamming"):
                if d[k] == d[k]:
                    d[k] = int(d[k])
            ra.append(d)
    return ra


def _mad(v, med):
    return statistics.median(abs(x - med) for x in v) if v else float("nan")


def _tb_vong(a):
    """Trung vị CHU KỲ của các góc (rad) quanh góc đầu tiên."""
    if not a:
        return float("nan")
    ref = a[0]
    return geo.wrap_pi(ref + statistics.median(geo.wrap_pi(x - ref) for x in a))


def loc_hang(r, anh=ANH):
    """Lý do loại một dòng khảo sát, hoặc None nếu dùng được."""
    if r["hamming"] != 0:
        return "hamming"
    if not r["view_deg"] <= VIEW_MAX_DEG:
        return "nghieng"
    if not DIST_MIN_M <= r["dist_m"] <= DIST_MAX_M:
        return "khoang_cach"
    for c in CORNERS:
        u, v = r[c + "_u"], r[c + "_v"]
        if not (LE_MEP_PX <= u <= anh[0] - LE_MEP_PX and LE_MEP_PX <= v <= anh[1] - LE_MEP_PX):
            return "sat_mep"
    return None


def tam_tu_dong(r, ext):
    """Một dòng CSV -> (x, y, z, yaw) của tâm tag trên bản đồ, theo odo + extrinsic hiện hành."""
    th = math.radians(r["th_odo_deg"])
    x, y, z, yaw, _ = geo.tam_tag_ban_do((r["x_odo_mm"] / 1000.0, r["y_odo_mm"] / 1000.0, th), ext,
                                         (r["tc_x"], r["tc_y"], r["tc_z"]), (r["nc_x"], r["nc_y"], r["nc_z"]))
    return x, y, z, yaw


def lech_bang(g, mx, my, mz, myaw):
    """Tâm tag đo được (m, m, m, rad) so với dòng bảng tag `g` -> Δ (mm / độ) theo tường của tag: vuông góc, dọc tường,
    z, yaw, và khoảng cách phẳng. MỘT bản, dùng cho khảo sát và cho "Đo tag tại chỗ" của AGV Live."""
    dx, dy = mx - g.x, my - g.y
    n = (math.cos(g.yaw), math.sin(g.yaw))
    return {"d_vuong_goc_mm": 1000 * (dx * n[0] + dy * n[1]), "d_doc_tuong_mm": 1000 * (-dx * n[1] + dy * n[0]),
            "dz_mm": 1000 * (mz - g.z), "dyaw_deg": math.degrees(geo.wrap_pi(myaw - g.yaw)),
            "d_mm": 1000 * math.hypot(dx, dy)}


# --------------------------------------------------------------------------- điểm tin cậy (2026-12-20)
def nhom_khung(rows):
    """Các dòng CSV -> danh sách KHUNG (mỗi khung = các tag thấy trong CÙNG một ảnh).

    CSV không có số thứ tự khung: các dòng của một khung được ghi liền nhau (`GhiKhaoSat.ghi_khung`) và chung
    bối cảnh (giờ, vòng, điểm, $ODO). Nên cắt khung khi bối cảnh đổi, HOẶC khi một ID lặp lại (một ảnh không
    bao giờ có hai lần cùng ID)."""
    khung, cur, da_thay, ctx = [], [], set(), None
    for r in rows:
        k = (r["gio"], r["vong"], r["diem"], r["huong_deg"], r["x_odo_mm"], r["y_odo_mm"], r["th_odo_deg"])
        if ctx != k or int(r["tag_id"]) in da_thay:
            if cur:
                khung.append(cur)
            cur, da_thay, ctx = [], set(), k
        cur.append(r)
        da_thay.add(int(r["tag_id"]))
    if cur:
        khung.append(cur)
    return khung


def _pose_tu_dong(r, tags, ext):
    """Pose xe (x, y, th) tính RIÊNG từ tag của dòng `r`, hoặc None nếu ID không có trong bảng."""
    t = tags.get(int(r["tag_id"]))
    if t is None:
        return None
    x, y, th, _ = geo.robot_pose_from_tag((r["tc_x"], r["tc_y"], r["tc_z"]), (r["nc_x"], r["nc_y"], r["nc_z"]),
                                          ext, t.x, t.y, t.yaw)
    return x, y, th


def _odo_pose(r):
    return r["x_odo_mm"] / 1000.0, r["y_odo_mm"] / 1000.0, math.radians(r["th_odo_deg"])


def _quan_sat_khung(fr, tags, ext):
    """Khung -> quan sát các tag ĐÃ BIẾT, dạng `tin_tag.TheoDoiTag.nap_khung` nhận."""
    qs = []
    for r in fr:
        p = _pose_tu_dong(r, tags, ext)
        if p is None:
            continue
        qs.append({"id": int(r["tag_id"]), "x": p[0], "y": p[1], "th": p[2],
                   "d": r["dist_m"], "view": r["view_deg"], "rms": r["rms_px"]})
    return qs


def tin_cay(rows, tags, ext, ng=None, anh=ANH, room=None, neo=(), fx_px=None, do_het=False):
    """Xếp loại tin cậy từng tag + đề xuất vị trí cho tag mới / nghi dời, từ CSV khảo sát.

    Hai lượt: (1) xếp loại bằng phép so chéo giữa các tag trong cùng khung; (2) với mỗi khung có >= 1 tag
    "đạt", lấy pose do các tag đạt dựng nên làm mốc để đo TÂM của tag lạ / tag nghi dời trong chính khung đó.
    `do_het` = đo TÂM của mọi tag thấy trong khung mốc, kể cả tag đã có trong bảng và không nghi dời (cho
    WLS cộng dồn tinh chỉnh dần cả tag cũ); phần ĐỀ XUẤT vẫn chỉ lấy tag lạ / tag nghi dời.
    -> dict {tom_tat, de_xuat, n_khung, n_khung_doi, canh_bao, wls_lan}."""
    ng = ng if isinstance(ng, dict) else tin_tag.nguong(ng)
    dung = [r for r in rows if loc_hang(r, anh) is None]
    khung = nhom_khung(dung)
    theo = tin_tag.TheoDoiTag(ng, neo=neo)
    for fr in khung:
        theo.nap_khung(_quan_sat_khung(fr, tags, ext), odo=_odo_pose(fr[0]))
    xl = theo.xep_loai()
    gop = tin_tag.GopTam(ng)
    gop_cu = tin_tag.GopTam(ng)                        # tag cũ: chỉ nuôi WLS, không vào bảng đề xuất
    n_moc = 0
    for fr in khung:
        qs = _quan_sat_khung(fr, tags, ext)
        chon = tin_tag.chon_tag(qs, xl, ng)
        if chon["loai_dung"] != "dat" or chon["pose"] is None:
            continue                                   # không có tag ĐẠT xác nhận -> không đo tag nào
        n_moc += 1
        for r in fr:
            tid = int(r["tag_id"])
            if tid in chon["ids"]:
                continue                               # tag đang làm mốc thì không tự đo chính nó
            cu = tid in tags and xl.get(tid, {}).get("loai") != "nghi_doi"
            if cu and not do_het:
                continue                               # tag trong bảng, không nghi dời -> không cần đề xuất
            x, y, z, yaw, _ = geo.tam_tag_ban_do(chon["pose"], ext, (r["tc_x"], r["tc_y"], r["tc_z"]),
                                                 (r["nc_x"], r["nc_y"], r["nc_z"]))
            (gop_cu if cu else gop).nap(tid, x, y, z, yaw, size_mm=r["size_mm"], xac_nhan=chon["ids"],
                                        d_m=r["dist_m"], view_deg=r["view_deg"],
                                        o=tin_tag.o_vi_tri(chon["pose"], ng))
    canh_bao = []
    if theo.neo:
        canh_bao.append("Tag NEO (%s) được coi là đạt theo LỜI KHAI của người dùng, không phải kết quả đo: "
                        "mọi số đề xuất dưới đây đúng tới mức tag neo thật sự chưa dời."
                        % ", ".join("ID%d" % i for i in sorted(theo.neo)))
    if theo.n_khung_doi == 0 and not theo.neo:
        canh_bao.append("KHÔNG khung nào thấy >= 2 tag ĐÃ BIẾT: phép so chéo không chạy được, mọi tag "
                        "\"chưa rõ\". Cách gỡ: (a) chạy lại lộ trình quét với điểm dừng thấy >= 2 tag "
                        "(`localize.py --grid`), hoặc (b) khai tag chắc chắn chưa dời làm NEO "
                        "(`--neo 5`) để lấy nó làm mốc đo các tag còn lại.")
    elif not any(t["loai"] == "dat" for t in xl.values()):
        canh_bao.append("Chưa tag nào đạt chuẩn tin cậy (%d khung có >= 2 tag): chưa có mốc để đo tag mới."
                        % theo.n_khung_doi)
    # Phần WLS của LẦN QUÉT này (IRLS Huber trong lần quét), để phía gọi cộng dồn vào data/tag_wls.json.
    wls_lan = {}
    if fx_px:
        for g in (gop, gop_cu):
            for tid, qs in g.quan_sat_wls(fx_px).items():
                phan = tag_wls.irls_huber(qs, ng)
                if phan:
                    wls_lan[tid] = phan
    return {"tom_tat": theo.tom_tat(), "de_xuat": gop.de_xuat(room or _room_mm(tags, ext), tags), "n_khung": len(khung),
            "n_khung_doi": theo.n_khung_doi, "n_khung_moc": n_moc, "canh_bao": canh_bao, "wls_lan": wls_lan}


def _room_mm(tags, ext):
    """Biên phòng mm suy từ chính bảng tag khi phía gọi không đưa (dự phòng; `phan_tich` luôn đưa room thật)."""
    xs = [1000.0 * t.x for t in tags.values()] or [0.0]
    ys = [1000.0 * t.y for t in tags.values()] or [0.0]
    return {"x": (min(xs), max(xs)), "y": (min(ys), max(ys))}


def phan_tich(rows, tags, ext, da_doi=(), anh=ANH, ng=None, room=None, neo=(), fx_px=None):
    """Báo cáo khảo sát. `tags` = {id: navconfig.Tag} hiện hành; `da_doi` = ID người dùng đã dời / hạ (không coi là
    tag đối chứng). Trả dict {theo_tag, loai, troi_odo, nghi, de_xuat, canh_bao}.

    KHÔNG đề xuất số khi: tag đối chứng (không dời) lệch > 30 mm (nghi extrinsic / odo) – khi đó chẩn đoán trước,
    đo vị trí sau; tag ít hơn N_TOI_THIEU mẫu; tag lạ không có yaw tham chiếu vẫn được đề xuất (không có Δ)."""
    da_doi = {int(i) for i in da_doi}
    loai = {}
    gop = {}
    for r in rows:
        ly = loc_hang(r, anh)
        if ly:
            loai[ly] = loai.get(ly, 0) + 1
            continue
        gop.setdefault(int(r["tag_id"]), []).append((r, tam_tu_dong(r, ext)))
    theo = {}
    for tid, lst in sorted(gop.items()):
        xs, ys, zs = ([p[1][k] for p in lst] for k in (0, 1, 2))
        yaws = [p[1][3] for p in lst]
        mx, my, mz, myaw = statistics.median(xs), statistics.median(ys), statistics.median(zs), _tb_vong(yaws)
        t = {"id": tid, "n": len(lst), "known": tid in tags, "doi": tid in da_doi,
             "x_mm": 1000 * mx, "y_mm": 1000 * my, "z_mm": 1000 * mz, "yaw_deg": math.degrees(myaw),
             "mad_x_mm": 1000 * _mad(xs, mx), "mad_y_mm": 1000 * _mad(ys, my), "mad_z_mm": 1000 * _mad(zs, mz),
             "mad_yaw_deg": math.degrees(_mad([geo.wrap_pi(a - myaw) for a in yaws], 0.0)),
             "so_diem": len({(p[0]["vong"], p[0]["diem"]) for p in lst}),
             "dist_min_m": min(p[0]["dist_m"] for p in lst), "dist_max_m": max(p[0]["dist_m"] for p in lst),
             "size_mm": statistics.median(p[0]["size_mm"] for p in lst)}
        if tid in tags:
            g = tags[tid]
            t.update(lech_bang(g, mx, my, mz, myaw))
        theo[tid] = t
    troi = _troi_odo(gop, ext)
    nghi, canh_bao = [], []
    for tid, t in theo.items():
        if t["known"] and not t["doi"] and t["n"] >= N_TOI_THIEU and t["d_mm"] > DOI_TAG_MM:
            nghi.append(tid)
    if nghi:
        canh_bao.append("Tag KHÔNG dời mà lệch > %.0f mm (ID %s): nghi extrinsic hoặc odo – KHÔNG đề xuất số nào."
                        % (DOI_TAG_MM, ", ".join(map(str, nghi))))
    if not any(t["known"] and not t["doi"] and t["n"] >= N_TOI_THIEU for t in theo.values()):
        canh_bao.append("Không có tag đối chứng (đã biết, không dời, đủ mẫu): số đề xuất chưa kiểm chứng được "
                        "extrinsic / odo.")
    de_xuat = []
    if not nghi:
        for tid, t in theo.items():
            if t["n"] < N_TOI_THIEU:
                canh_bao.append("ID%d chỉ %d mẫu (< %d): không đề xuất." % (tid, t["n"], N_TOI_THIEU))
            elif not t["known"] or t["doi"]:
                de_xuat.append(t)
    if troi and troi["tong_mm"] > DOI_TAG_MM:
        canh_bao.append("Odo trôi %.0f mm giữa vòng đầu và vòng cuối: số đo sau có thể kém tin cậy." % troi["tong_mm"])
    tin = tin_cay(rows, tags, ext, ng, anh, room, neo, fx_px)
    canh_bao += tin["canh_bao"]
    return {"theo_tag": theo, "loai": loai, "troi_odo": troi, "nghi": nghi, "de_xuat": de_xuat,
            "canh_bao": canh_bao, "n_dong": len(rows), "n_dung": sum(t["n"] for t in theo.values()),
            "tin_cay": tin}


def _troi_odo(gop, ext):
    """So VÒNG ĐẦU với VÒNG CUỐI: (1) tâm tag đo được, trung vị chênh theo từng tag; (2) $ODO tại cùng (điểm, hướng)."""
    vongs = sorted({p[0]["vong"] for lst in gop.values() for p in lst})
    if len(vongs) < 2:
        return None
    v0, v1 = vongs[0], vongs[-1]
    d_tag = {}
    for tid, lst in gop.items():
        a = [p[1] for p in lst if p[0]["vong"] == v0]
        b = [p[1] for p in lst if p[0]["vong"] == v1]
        if a and b:
            d_tag[tid] = 1000 * math.hypot(statistics.median(p[0] for p in b) - statistics.median(p[0] for p in a),
                                          statistics.median(p[1] for p in b) - statistics.median(p[1] for p in a))
    odo0, odo1 = {}, {}
    for lst in gop.values():
        for r, _ in lst:
            k = (r["diem"], r["huong_deg"])
            if r["vong"] == v0:
                odo0.setdefault(k, []).append((r["x_odo_mm"], r["y_odo_mm"], r["th_odo_deg"]))
            elif r["vong"] == v1:
                odo1.setdefault(k, []).append((r["x_odo_mm"], r["y_odo_mm"], r["th_odo_deg"]))
    d_odo = {}
    for k in odo0.keys() & odo1.keys():
        a, b = odo0[k][0], odo1[k][0]
        d_odo[k] = (b[0] - a[0], b[1] - a[1], (b[2] - a[2] + 180) % 360 - 180)
    tong = max([math.hypot(d[0], d[1]) for d in d_odo.values()] + list(d_tag.values()) + [0.0])
    return {"vong_dau": v0, "vong_cuoi": v1, "d_tag_mm": d_tag, "d_odo": {f"{k[0]}/{k[1]}": v for k, v in d_odo.items()},
            "tong_mm": tong}


def _f(v, w=7, d=1):
    return ("%*.*f" % (w, d, v)) if v == v else " " * (w - 1) + "-"


def bao_cao(kq):
    """Bảng chữ (list dòng) + khối yaml. CHỈ IN."""
    ln = ["KHẢO SÁT TAG – %d dòng (dùng %d; loại: %s)"
          % (kq["n_dong"], kq["n_dung"], ", ".join("%s %d" % kv for kv in sorted(kq["loai"].items())) or "không"),
          "",
          " ID  lạ/đã biết   n  điểm   x_mm    y_mm   z_mm  yaw°  | MAD x/y/z mm  yaw° | Δdọc  Δvuông  Δz   Δyaw°"]
    for tid, t in kq["theo_tag"].items():
        loai = ("dời" if t["doi"] else "đối chứng") if t["known"] else "LẠ"
        s = "%3d  %-10s %3d  %3d  %s %s %s %s | %4.1f %4.1f %4.1f %5.2f" % (
            tid, loai, t["n"], t["so_diem"], _f(t["x_mm"], 7, 0), _f(t["y_mm"], 7, 0), _f(t["z_mm"], 6, 0),
            _f(t["yaw_deg"], 6, 1), t["mad_x_mm"], t["mad_y_mm"], t["mad_z_mm"], t["mad_yaw_deg"])
        if t["known"]:
            s += " | %s %s %s %s" % (_f(t["d_doc_tuong_mm"], 6, 1), _f(t["d_vuong_goc_mm"], 6, 1), _f(t["dz_mm"], 5, 1),
                                     _f(t["dyaw_deg"], 5, 2))
        ln.append(s)
    tr = kq["troi_odo"]
    ln.append("")
    if tr:
        ln.append("Trôi giữa vòng %d và %d: lớn nhất %.1f mm (tag: %s; odo: %s)" % (
            tr["vong_dau"], tr["vong_cuoi"], tr["tong_mm"],
            ", ".join("ID%d %.0f" % kv for kv in sorted(tr["d_tag_mm"].items())) or "-",
            ", ".join("%s %.0f/%.0f mm %+.1f°" % (k, v[0], v[1], v[2]) for k, v in sorted(tr["d_odo"].items())) or "-"))
    else:
        ln.append("Chưa đủ 2 vòng để đo độ trôi odo.")
    if kq.get("tin_cay"):
        ln.append("")
        ln += bao_cao_tin_cay(kq["tin_cay"])
    for c in kq["canh_bao"]:
        ln.append("CẢNH BÁO: " + c)
    ln.append("")
    if kq["de_xuat"]:
        ln.append("Khối yaml ĐỀ XUẤT (tự chép vào pi_nav/config/apriltag.yaml mục tags:, hoặc nhập ở thẻ Tag của web):")
        ln += khoi_yaml(kq["de_xuat"])
    else:
        ln.append("Không có số đề xuất.")
    return ln


def bao_cao_tin_cay(tin):
    """Bảng xếp loại tin cậy + bảng đề xuất (list dòng chữ). CHỈ IN."""
    tt = tin["tom_tat"]
    ng = tt["nguong"]
    ln = ["ĐIỂM TIN CẬY TAG – %d khung dùng được, %d khung thấy >= 2 tag đã biết, %d khung có tag ĐẠT làm mốc."
          % (tin["n_khung"], tin["n_khung_doi"], tin["n_khung_moc"]),
          "  Ngưỡng: khớp <= %.0f mm / %.1f°, cần >= %d lần ở >= %d vị trí; lệch nhất quán (MAD <= %.0f mm) = nghi dời."
          % (ng["xy_mm"], ng["yaw_deg"], ng["n_toi_thieu"], ng["vi_tri_toi_thieu"], ng["nhat_quan_mm"]),
          "  Cột 'so với odo' CHỈ để tham khảo%s." % ("" if ng["dung_odo"] else " (dung_odo = false: không dùng để kết luận)"),
          "",
          " ID  xếp loại   nguồn  thấy  xét  khớp  lệch  mơ hồ  vị trí | lệch chéo mm   °   MAD | so với odo mm   °",
          ]
    for tid, t in sorted(tt["tag"].items()):
        ln.append("%3d  %-10s %-6s %4d %4d %5d %5d %6d %7d | %s %s %s | %s %s"
                  % (tid, TEN_XEP[t["loai"]], t["nguon"] or "-", t["n_thay"], t["n_xet"], t["dat"], t["lech"],
                     t["lech_mo_ho"], t["n_vi_tri"], _f(t["lech_mm"], 8, 0), _f(t["lech_yaw_deg"], 6, 1),
                     _f(t["mad_lech_mm"], 5, 0), _f(t["lech_odo_mm"], 10, 0), _f(t["lech_odo_yaw_deg"], 6, 1)))
    for tid, t in sorted(tt["tag"].items()):
        if t["ly_do"]:
            ln.append("    ID%d: %s" % (tid, t["ly_do"]))
    ln.append("  LOẠI khỏi định vị / khỏi POSE: %s" % (", ".join("ID%d" % i for i in tt["nghi_doi"]) or "không tag nào"))
    ln.append("")
    ln.append("ĐỀ XUẤT VỊ TRÍ (tag mới / tag nghi dời; chỉ đo khi pose xe được >= 1 tag ĐẠT xác nhận)")
    if not tin["de_xuat"]:
        ln.append("  (chưa có dòng nào)")
        return ln
    ln.append("  ID  loại    n   x_mm    y_mm   z_mm   yaw°  tường  dọc_mm | cũ x/y mm      lệch mm  MAD x/y  quyết định")
    for d in tin["de_xuat"]:
        cu = "     -        -" if d["cu_x_mm"] is None else "%7.0f %8.0f" % (d["cu_x_mm"], d["cu_y_mm"])
        ln.append("  %3d %-6s %3d %s %s %s %s  %-5s %s | %s %s  %4.0f/%-4.0f %s"
                  % (d["id"], "mới" if d["moi"] else "dời", d["n"], _f(d["x_mm"], 7, 0), _f(d["y_mm"], 7, 0),
                     _f(d["z_mm"], 6, 0), _f(d["yaw_deg"], 6, 1), d["tuong"], _f(d["doc_mm"], 7, 0), cu,
                     _f(d["lech_mm"], 8, 0) if d["lech_mm"] is not None else "       -",
                     d["mad_x_mm"], d["mad_y_mm"], d["quyet_dinh"]))
    return ln


TEN_XEP = {"dat": "ĐẠT", "chua_ro": "chưa rõ", "nghi_doi": "NGHI DỜI"}


def khoi_yaml(ds):
    """Dòng yaml kiểu `add_tag.py` (tag_table.yaml_line, dạng yaw_deg). KHÔNG ghi file nào."""
    from tag_table import yaml_line
    return [yaml_line({"id": t["id"], "size_mm": round(t["size_mm"], 1), "x_mm": round(t["x_mm"]),
                       "y_mm": round(t["y_mm"]), "z_mm": round(t["z_mm"]), "yaw_deg": round(t["yaw_deg"], 1)},
                      None, "khảo sát %s, n=%d, MAD %.1f/%.1f mm" % (time.strftime("%d/%m/%Y"), t["n"],
                                                                      t["mad_x_mm"], t["mad_y_mm"]))
            for t in ds]
