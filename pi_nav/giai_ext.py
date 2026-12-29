# -*- coding: utf-8 -*-
"""Lõi giải extrinsic camera từ mẫu của 3 cách hiệu chuẩn (AGV Live › Hiệu chỉnh). Thuần numpy, KHÔNG I/O.

  cách 1  tâm camera trùng tâm tag     -> roll, pitch
  cách 2  camera cách tag 1 m, đo thước -> x (kiểm thang đo, không bù)
  cách 3  nhiều vị trí đo thước          -> yaw, y và tinh chỉnh các tham số còn lại

Cách 3 cực tiểu SAI SỐ CHIẾU LẠI 4 góc của mọi tag (pixel, Huber), không dùng pose từ một tag riêng lẻ. Ẩn: 6 tham số
camera + (dx, dy, dθ) của TỪNG vị trí đặt xe + 3 toạ độ của TỪNG tag (cả hai đều đo thước, không tuyệt đối đúng), có
ràng buộc mềm: x, y, z quanh số đo thước đang dùng, sai số đặt xe và sai số bảng tag quanh 0. Kết quả cách 1 / cách 2 (khi đủ mẫu) vào làm ràng buộc.

Mẫu cách 3 = {"id", "that": (x_m, y_m, th_rad) theo thước, "goc": {tag_id: 4×2 px TL, TR, BR, BL}}.
"""
from __future__ import annotations

import math

import numpy as np

import geometry as geo
import hieu_chinh_ext as hc
from hieu_chinh_ext import K_DEG_MM, TEN_THAM_SO, TOL_DEG, TOL_MM

SIGMA_DO_MM = 5.0                    # số đo thước x, y, z của camera
SIGMA_DAT_MM, SIGMA_DAT_DEG = 3.0, 0.3   # sai số đặt xe / đo thước mỗi vị trí
SIGMA_TAG_MM = 5.0                   # toạ độ tag trong bảng cũng đo thước: biến phụ cho mỗi tag, ràng buộc quanh 0
SIGMA_PX = 1.0                       # nhiễu góc tag (px), gồm cả sai số khử méo
HUBER = 2.0                          # × sigma: lệch lớn hơn bị giảm ảnh hưởng
N_VI_TRI, N_HUONG = 6, 3             # tối thiểu của cách 3 (kèm ≥ 1 cặp cùng chỗ ngược đầu)
CAP_MM, CAP_DEG = 150.0, 20.0        # "cùng chỗ" và "ngược đầu 180°" cho phép lệch chừng này
HUONG_KHAC_DEG = 45.0                # hai hướng khác nhau khi cách nhau ít nhất chừng này
# ± (chỉ tính từ dữ liệu, chưa kể thước) lớn hơn mức này -> không xác định được, giữ số cũ
XAC_DINH = np.array([0.006, 0.006, 0.010, 0.5, 0.5, 0.5])
NHO_NHAT = np.array([0.002, 0.002, 0.002, 0.15, 0.15, 0.15])   # đổi ít hơn mức này -> không đáng đổi
K_SIGMA = 2.0                        # và phải lớn hơn chừng này lần sai số
DON_VI = np.array([0.05, 0.05, 0.05, 1.0, 1.0, 1.0])            # chuẩn hoá số điều kiện (như check_pose --fit)
TAG_LECH_MM = 10.0                   # tag lệch nhất quán từ mức này -> nghi toạ độ tag
TAG_SIGMA = 3.0                      # và lớn hơn chừng này lần sai số


# ------------------------------------------------------------------------------------------ điều kiện dữ liệu
def _lech_goc(a, b):
    return abs(math.degrees(geo.wrap_pi(a - b)))


def dieu_kien(mau):
    """-> {"n", "huong", "cap", "thieu": [câu]} của các vị trí cách 3."""
    huong, cap = [], []
    for m in mau:
        if all(_lech_goc(m["that"][2], h) >= HUONG_KHAC_DEG for h in huong):
            huong.append(m["that"][2])
    for i, a in enumerate(mau):
        for b in mau[i + 1:]:
            d = 1000 * math.hypot(a["that"][0] - b["that"][0], a["that"][1] - b["that"][1])
            if d <= CAP_MM and 180.0 - _lech_goc(a["that"][2], b["that"][2]) <= CAP_DEG:
                cap.append((a["id"], b["id"]))
    thieu = []
    if len(mau) < N_VI_TRI:
        thieu.append(f"còn thiếu {N_VI_TRI - len(mau)} vị trí")
    if len(huong) < N_HUONG:
        thieu.append(f"mới có {len(huong)}/{N_HUONG} hướng")
    if not cap:
        thieu.append("chưa có cặp cùng chỗ ngược đầu 180°")
    return {"n": len(mau), "huong": len(huong), "cap": cap, "thieu": thieu}


# ------------------------------------------------------------------------------------------ gợi ý vị trí đặt xe
def ke_hoach(cfg, K):
    """Các vị trí nên đặt xe, theo thứ tự: `hieu_chinh_ext.chon_diem`, thêm vị trí ngược đầu cho một điểm rồi xếp xen kẽ
    hướng để dừng ở vị trí thứ 6 vẫn đủ hướng. -> [Diem]"""
    ds, _ = hc.chon_diem(cfg, K)
    co = {(d.i, d.j, int(d.yaw_deg)) for d in ds}
    uv = {(d.i, d.j, int(d.yaw_deg)): d for d in hc.ung_vien(cfg, K, tag_min=1)}

    def nguoc(d):
        return uv.get((d.i, d.j, {0: 180, 180: 0, 90: -90, -90: 90}[int(d.yaw_deg)]))
    cap = sorted((d for d in ds if nguoc(d)), key=lambda d: (-min(len(d.tags), len(nguoc(d).tags)), d.ma))
    ra = [cap[0], nguoc(cap[0])] if cap else []
    con = [d for d in ds if d not in ra and (not ra or (d.i, d.j, int(d.yaw_deg)) != (ra[1].i, ra[1].j, int(ra[1].yaw_deg)))]
    while con:
        dem = {h: sum(int(r.yaw_deg) == h for r in ra) for h in hc.HUONG_DEG}
        d = min(con, key=lambda q: (dem.get(int(q.yaw_deg), 0), -len(q.tags), q.ma))
        ra.append(d)
        con.remove(d)
    return ra


def goi_y(ds, mau, cfg, K):
    """Vị trí kế tiếp trong kế hoạch `ds` chưa đo -> dict {x_mm, y_mm, yaw_deg, tags, ly_do} hoặc None.
    Chưa có cặp ngược đầu mà quay tại chỗ là thấy tag -> gợi ý quay ngay, khỏi đẩy xe đi."""
    if mau and not dieu_kien(mau)["cap"]:
        x, y, th = mau[-1]["that"]
        th = geo.wrap_pi(th + math.pi)
        tags = hc.tag_thay_duoc(cfg, K, (x, y, th))
        if tags:
            return {"x_mm": round(1000 * x), "y_mm": round(1000 * y), "yaw_deg": round(math.degrees(th)),
                    "tags": sorted(tags), "ly_do": "quay ngược đầu tại chỗ"}
    for d in ds:
        if not any(math.hypot(m["that"][0] - d.x_m, m["that"][1] - d.y_m) < 0.2
                   and _lech_goc(m["that"][2], math.radians(d.yaw_deg)) < 30 for m in mau):
            return {"x_mm": round(1000 * d.x_m), "y_mm": round(1000 * d.y_m), "yaw_deg": round(d.yaw_deg),
                    "tags": sorted(d.tags), "ly_do": f"ô ({d.i}, {d.j})"}
    return None


# ------------------------------------------------------------------------------------------ bình phương tối thiểu
class _Bai:
    """Dữ liệu cách 3 xếp thành mảng: mỗi góc tag một dòng."""

    def __init__(self, mau, tags, K, bo=()):
        P, uv, vt, tg = [], [], [], []
        self.ids = sorted({t for m in mau for t in m["goc"] if t in tags and t not in bo})
        for i, m in enumerate(mau):
            for tid, goc in sorted(m["goc"].items()):
                if tid not in self.ids:
                    continue
                t = tags[tid]
                P.append(geo.tag_corners_map(t.x, t.y, t.z, t.yaw, t.size_m))
                uv.append(np.asarray(goc, float).reshape(4, 2))
                vt += [i] * 4
                tg += [self.ids.index(tid)] * 4
        self.K, self.n, self.nt = np.asarray(K, float), len(mau), len(self.ids)
        self.P = np.concatenate(P) if P else np.zeros((0, 3))
        self.uv = np.concatenate(uv) if uv else np.zeros((0, 2))
        self.vt, self.tg = np.array(vt, dtype=int), np.array(tg, dtype=int)
        self.that = np.array([m["that"] for m in mau], float).reshape(-1, 3)
        # trục của từng tag: (dọc tường, vuông góc tường, cao)
        self.truc = np.array([[[-math.sin(tags[t].yaw), math.cos(tags[t].yaw), 0],
                               [math.cos(tags[t].yaw), math.sin(tags[t].yaw), 0], [0, 0, 1.0]]
                              for t in self.ids]).reshape(-1, 3, 3)

    def chieu(self, p, d, e):
        """Chiếu mọi góc lên ảnh. d (n×3): sai số đặt xe (mm, mm, độ); e (số tag × 3): sai số toạ độ tag (mm)."""
        x = (self.that + d * np.array([1e-3, 1e-3, math.pi / 180]))[self.vt]
        P = self.P + 1e-3 * np.einsum("ij,ijk->ik", e, self.truc)[self.tg]
        dx, dy, c, s = P[:, 0] - x[:, 0], P[:, 1] - x[:, 1], np.cos(x[:, 2]), np.sin(x[:, 2])
        b = np.stack([c * dx + s * dy, -s * dx + c * dy, P[:, 2]], axis=1)
        q = (b - p[:3]) @ geo.base_cam_rotation(*p[3:])
        z = np.maximum(q[:, 2], 1e-3)
        return np.stack([self.K[0, 0] * q[:, 0] / z + self.K[0, 2], self.K[1, 1] * q[:, 1] / z + self.K[1, 2]], axis=1)


def _giai(bai, p0, tu_do, rang, tha=None, vong=25):
    """Gauss–Newton có Huber. `tu_do` = chỉ số tham số camera được đổi; `rang` = {chỉ số: (giá trị, sigma)};
    `tha` = id tag được thả tự do (không ràng buộc quanh bảng tag).
    -> dict p, d (n×3), e (tag×3), H (ma trận thông tin của [tham số tự do, d, e]), r (px), phi (hàm mục tiêu)."""
    p, d, e = np.array(p0, float), np.zeros((bai.n, 3)), np.zeros((bai.nt, 3))
    f, k, m = list(tu_do), len(tu_do), len(bai.P)
    ct = k + 3 * bai.n
    w_phu = np.concatenate([np.tile(1.0 / np.array([SIGMA_DAT_MM, SIGMA_DAT_MM, SIGMA_DAT_DEG]) ** 2, bai.n),
                            np.repeat([1.0 / (1000.0 if t == tha else SIGMA_TAG_MM) ** 2 for t in bai.ids], 3)])
    hang, cho = np.arange(m), np.arange(k, ct + 3 * bai.nt)

    def tinh(p, d, e):
        r = bai.chieu(p, d, e) - bai.uv
        a = np.linalg.norm(r, axis=1) / SIGMA_PX
        phi = float(np.sum(np.where(a <= HUBER, a * a, 2 * HUBER * a - HUBER ** 2)))
        phi += float(np.sum(w_phu * np.concatenate([d.ravel(), e.ravel()]) ** 2))
        phi += sum(((p[i] - rang[i][0]) / rang[i][1]) ** 2 for i in rang)
        return r, phi
    r, phi = tinh(p, d, e)
    for _ in range(vong):
        J = np.zeros((m, 2, ct + 3 * bai.nt))
        for a, i in enumerate(f):
            q, b = p.copy(), 1e-5 if i < 3 else 1e-4
            q[i] += b
            J[:, :, a] = (bai.chieu(q, d, e) - bai.uv - r) / b
        for a in range(3):                          # các vị trí / các tag độc lập nhau: lệch cùng lúc trong một lần tính
            b = np.zeros(3)
            b[a] = 1e-2 if a < 2 else 1e-4
            J[hang, :, k + 3 * bai.vt + a] = (bai.chieu(p, d + b, e) - bai.uv - r) / b[a]
            b = 1e-2 * np.eye(3)[a]
            J[hang, :, ct + 3 * bai.tg + a] = (bai.chieu(p, d, e + b) - bai.uv - r) / 1e-2
        w = np.repeat(np.minimum(1.0, HUBER * SIGMA_PX / np.maximum(np.linalg.norm(r, axis=1), 1e-9)) / SIGMA_PX ** 2, 2)
        J = J.reshape(2 * m, -1)
        H, g = J.T @ (J * w[:, None]), J.T @ (w * r.ravel())
        for a, i in enumerate(f):
            if i in rang:
                H[a, a] += 1.0 / rang[i][1] ** 2
                g[a] += (p[i] - rang[i][0]) / rang[i][1] ** 2
        H[cho, cho] += w_phu
        g[k:] += w_phu * np.concatenate([d.ravel(), e.ravel()])
        dq = -np.linalg.lstsq(H, g, rcond=None)[0]
        p[f] += dq[:k]
        d = d + dq[k:ct].reshape(-1, 3)
        e = e + dq[ct:].reshape(-1, 3)
        cu = phi
        r, phi = tinh(p, d, e)
        if abs(cu - phi) < 1e-7 * (1.0 + phi):
            break
    return {"p": p, "d": d, "e": e, "H": H, "r": r, "phi": phi, "tu_do": f}


def _thong_tin(kq, rang):
    """Thông tin về các tham số tự do CHỈ từ dữ liệu: khử sai số đặt xe và sai số bảng tag (phần bù Schur), bỏ ràng buộc thước."""
    k, H = len(kq["tu_do"]), kq["H"]
    A = H[:k, :k] - H[:k, k:] @ np.linalg.solve(H[k:, k:], H[k:, :k])
    return A - np.diag([1.0 / rang[i][1] ** 2 if i in rang else 0.0 for i in kq["tu_do"]])


def _sai_so(A):
    """Căn đường chéo của nghịch đảo; suy biến -> vô cùng ở mọi tham số dính vào hướng suy biến."""
    v, U = np.linalg.eigh(A)
    nguong = max(float(v[-1]), 1e-12) * 1e-12
    v = np.where(v > nguong, v, np.nan)
    return np.sqrt(np.nansum(U ** 2 / v, axis=1) + np.where((U ** 2)[:, np.isnan(v)].sum(axis=1) > 1e-6, np.inf, 0.0))


def _so_dieu_kien(A, tu_do):
    s = DON_VI[tu_do]
    v = np.linalg.eigvalsh(A * s[:, None] * s[None, :])
    return float(math.sqrt(v[-1] / v[0])) if v[0] > 1e-12 * v[-1] else None


def _phong(kq):
    """Hệ số nới ±: sai số đặt xe tìm được lớn hơn mức giả định thì ± phải lớn theo."""
    sd = np.array([SIGMA_DAT_MM, SIGMA_DAT_MM, SIGMA_DAT_DEG])
    return max(1.0, math.sqrt(float(np.max(np.mean((kq["d"] / sd) ** 2, axis=0)))))


# ------------------------------------------------------------------------------------------ tag nghi sai toạ độ
def tag_nghi(mau, tags, K, p0, tu_do, rang):
    """Thả tự do từng tag (các tag khác giữ quanh bảng tag): tag nào nằm lệch bảng rõ rệt, cùng một độ lệch ở mọi vị trí
    thấy nó thì báo, bỏ ra rồi tìm tiếp. n = số vị trí thấy tag (1 = chưa chắc, trang nhắc đo thêm). -> [{id, doc_mm, vuong_mm, cao_mm, mm, n}]."""
    thay = {t: sum(t in m["goc"] for m in mau) for m in mau for t in m["goc"] if t in tags}
    ra, bo = [], []
    while len(thay) - len(bo) > 2 and len(bo) < max(1, len(thay) // 3):
        bai, nhat = _Bai(mau, tags, K, bo), None
        for a, tid in enumerate(bai.ids):
            kq = _giai(bai, p0, tu_do, rang, tha=tid)
            c = len(tu_do) + 3 * bai.n + 3 * a
            e, ss = kq["e"][a], np.sqrt(np.diag(np.linalg.inv(kq["H"]))[c:c + 3])
            muc = float(np.max(np.where(np.abs(e) >= TAG_LECH_MM, np.abs(e) / ss, 0.0)))
            if muc >= TAG_SIGMA and (nhat is None or muc > nhat[0]):
                nhat = (muc, {"id": int(tid), "doc_mm": round(float(e[0]), 1), "vuong_mm": round(float(e[1]), 1),
                              "cao_mm": round(float(e[2]), 1), "mm": round(float(np.linalg.norm(e)), 1), "n": thay[tid]})
        if nhat is None:
            break
        ra.append(nhat[1])
        bo.append(nhat[1]["id"])
    return ra


# ------------------------------------------------------------------------------------------ kiểm chéo
def sai_so_pose(m, tags, K, p, bo=(), tilt=1.0, sigma_px=0.3):
    """Pose xe từ MỌI tag của mẫu (đúng phép giải của localize) so với thước -> (mm, độ), None nếu không còn tag."""
    ids = [t for t in sorted(m["goc"]) if t in tags and t not in bo]
    if not ids:
        return None
    P = np.concatenate([geo.tag_corners_map(tags[t].x, tags[t].y, tags[t].z, tags[t].yaw, tags[t].size_m) for t in ids])
    uv = np.concatenate([np.asarray(m["goc"][t], float).reshape(4, 2) for t in ids])
    q, _, _ = geo.refine_planar(m["that"], geo.Extrinsic(*p), K, P, uv, tilt_prior_deg=tilt, sigma_px=sigma_px)
    return (1000 * math.hypot(q[0] - m["that"][0], q[1] - m["that"][1]),
            math.degrees(geo.wrap_pi(q[2] - m["that"][2])))


def _gop(ds):
    mm, dg = np.array([v[0] for v in ds]), np.abs([v[1] for v in ds])
    return {"rms_mm": float(np.sqrt(np.mean(mm ** 2))), "rms_deg": float(np.sqrt(np.mean(dg ** 2))),
            "max_mm": float(mm.max()), "max_deg": float(dg.max()), "n": len(ds)}


def _diem(s):
    return s["rms_mm"] + K_DEG_MM * s["rms_deg"]


# ------------------------------------------------------------------------------------------ kết quả chung
def _mot_vai(gia_tri, san):
    """Trung bình ± sai số của trung bình (không nhỏ hơn sai số đo một lần / căn n)."""
    v = np.asarray(gia_tri, float)
    return float(v.mean()), max(float(v.std(ddof=1)) if len(v) > 1 else san, san) / math.sqrt(len(v))


N_MAU_1, N_MAU_2 = 3, 3              # số mẫu coi là đủ của cách 1, cách 2
SAN_GOC_DEG = 0.5                    # một mẫu cách 1: độ cao tag / camera ±5 mm ở 1 m ≈ 0,4°
SAN_X_M = 0.005                      # một mẫu cách 2: hai số đo thước


def ket_qua(p0, cach1, cach2, mau, tags, K, chon=None, tilt=1.0, sigma_px=0.3):
    """Gộp 3 cách. p0 = 6 số đang dùng; cach1 = [(roll, pitch)]; cach2 = [x_m]; mau = các vị trí cách 3.
    `chon` = tên tham số người dùng cho đổi (None = tất cả). KHÔNG ghi gì.

    -> dict: hang (bảng từng tham số), tag_nghi, cheo (kiểm chéo bỏ-một-vị-trí), cond, mo (được Áp dụng), ly_do."""
    p0 = np.array(p0, float)
    chon = set(TEN_THAM_SO if chon is None else chon)
    dk = dieu_kien(mau)
    rang = {i: (p0[i], SIGMA_DO_MM / 1000) for i in range(3)}
    nguon = {}
    if len(cach1) >= N_MAU_1:
        for i, k in ((3, 0), (4, 1)):
            rang[i] = _mot_vai([c[k] for c in cach1], SAN_GOC_DEG)
            nguon[i] = "Cách 1"
    if len(cach2) >= N_MAU_2:
        rang[0] = _mot_vai(cach2, SAN_X_M)
        nguon[0] = "Cách 2"
    ra = {"dieu_kien": dk, "tag_nghi": [], "cheo": None, "cond": None, "rms_px": None, "d": [], "ly_do": []}
    p, ss = p0.copy(), np.full(6, np.nan)
    ghi_chu = ["chưa đủ dữ liệu"] * 6
    du3 = not dk["thieu"]
    duoc = [i for i in range(6) if TEN_THAM_SO[i] in chon]

    def dang_doi(i, moi, sai):
        return abs(moi - p0[i]) >= max(NHO_NHAT[i], K_SIGMA * sai)

    if not du3:
        for i, ten in nguon.items():
            ss[i] = rang[i][1]
            if i in duoc and dang_doi(i, rang[i][0], ss[i]):
                p[i], ghi_chu[i] = rang[i][0], ""
            else:
                ghi_chu[i] = "khác biệt nhỏ hơn sai số" if i in duoc else "không chọn"
        ra["ly_do"].append("Cách 3 " + ", ".join(dk["thieu"]))
    else:
        # 1) tham số nào dữ liệu xác định được: bỏ dần tham số kém nhất (giữ số cũ) tới khi còn lại đều đạt
        tu_do, bai = list(range(6)), _Bai(mau, tags, K)
        while tu_do:
            kq = _giai(bai, p0, tu_do, rang)
            A = _thong_tin(kq, rang)
            if ra["cond"] is None:
                ra["cond"] = _so_dieu_kien(A, tu_do)
                ra["cond_vo_han"] = ra["cond"] is None
            for a, i in enumerate(tu_do):                      # cách 1 / 2 đủ mẫu cũng là dữ liệu
                if i in nguon:
                    A[a, a] += 1.0 / rang[i][1] ** 2
            ti = _sai_so(A) * _phong(kq) / XAC_DINH[tu_do]
            xau = int(np.argmax(ti))
            if ti[xau] <= 1.0:
                break
            tu_do.pop(xau)
        xac_dinh = list(tu_do)
        # 2) tag lệch nhất quán: bỏ khỏi phép giải, chỉ báo
        ra["tag_nghi"] = tag_nghi(mau, tags, K, p0, xac_dinh, rang)
        bo = [t["id"] for t in ra["tag_nghi"]]
        bai = _Bai(mau, tags, K, bo)
        # 3) thêm dần tham số làm hàm mục tiêu giảm nhiều nhất, chỉ nhận khi độ đổi lớn hơn sai số của nó
        for i in range(6):
            ghi_chu[i] = "chưa đủ dữ liệu" if i not in xac_dinh else "khác biệt nhỏ hơn sai số" if i in duoc else "không chọn"

        def giai(tu_do):
            kq = _giai(bai, p0, tu_do, rang)
            sai = np.sqrt(np.diag(np.linalg.inv(kq["H"]))[:len(tu_do)]) * _phong(kq)
            return kq, sai, all(dang_doi(i, kq["p"][i], x) for i, x in zip(tu_do, sai))
        tu_do = []
        kq, sai, _ = giai(tu_do)
        while True:
            thu = [(i, *giai(sorted(tu_do + [i]))) for i in xac_dinh if i not in tu_do]
            for i, q, x, _ in thu:
                ss[i] = x[sorted(tu_do + [i]).index(i)]
            thu = [t for t in thu if t[3] and t[0] in duoc]
            if not thu:
                break
            i, kq, sai, _ = min(thu, key=lambda t: t[1]["phi"])
            tu_do = sorted(tu_do + [i])
        for i, x in zip(tu_do, sai):
            p[i], ss[i], ghi_chu[i] = kq["p"][i], x, ""
            nguon[i] = nguon[i] + " + 3" if i in nguon else "Cách 3"
        ra["d"] = [{"id": m["id"], "dx_mm": round(float(d[0]), 1), "dy_mm": round(float(d[1]), 1),
                    "dth_deg": round(float(d[2]), 2)} for m, d in zip(mau, kq["d"])]
        r0 = _giai(bai, p0, [], rang)["r"]
        ra["rms_px"] = [float(np.sqrt(np.mean(r0 ** 2))), float(np.sqrt(np.mean(kq["r"] ** 2)))]
        # 4) kiểm chéo: bỏ một vị trí, giải lại, đo sai số pose ở đúng vị trí bị bỏ
        truoc, sau = [], []
        for j, m in enumerate(mau):
            a = sai_so_pose(m, tags, K, p0, bo, tilt, sigma_px)
            if a is None:
                continue
            q = _giai(_Bai(mau[:j] + mau[j + 1:], tags, K, bo), p0, tu_do, rang)["p"] if tu_do else p0
            truoc.append(a)
            sau.append(sai_so_pose(m, tags, K, q, bo, tilt, sigma_px))
        if truoc:
            c = ra["cheo"] = {"truoc": _gop(truoc), "sau": _gop(sau)}
            if c["sau"]["rms_mm"] > TOL_MM or c["sau"]["rms_deg"] > TOL_DEG:
                ra["ly_do"].append("kiểm chéo còn sai %.1f mm / %.2f° (cần ≤ %.0f mm và ≤ %.0f°)" % (
                    c["sau"]["rms_mm"], c["sau"]["rms_deg"], TOL_MM, TOL_DEG))
            if tu_do and _diem(c["sau"]) >= _diem(c["truoc"]):
                ra["ly_do"].append("bộ đề xuất không tốt hơn bộ đang dùng khi kiểm chéo")
        else:
            ra["ly_do"].append("không còn vị trí nào để kiểm chéo")
    if not np.any(p != p0):
        ra["ly_do"].append("không có tham số nào cần đổi")
    ra["hang"] = [{"ten": TEN_THAM_SO[i], "cu": float(p0[i]), "moi": float(p[i]), "doi": float(p[i] - p0[i]),
                   "sai": None if not np.isfinite(ss[i]) else float(ss[i]), "nguon": nguon.get(i, "") if not ghi_chu[i] else "",
                   "ghi_chu": ghi_chu[i], "de_xuat": bool(p[i] != p0[i])} for i in range(6)]
    ra["mo"] = not ra["ly_do"]
    return ra
