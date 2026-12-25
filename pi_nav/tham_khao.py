# -*- coding: utf-8 -*-
"""Pose THAM KHẢO cho nút "Lấy từ camera" của AGV Map (người dùng yêu cầu 2026-12-25).

Khi agv-loc thấy tag nhưng bỏ vì xa / lệch nhóm / nhìn nghiêng thì không có POSE nào, người dùng không biết đặt pose ở
đâu. Module này tính một pose thô từ đúng các tag đó và ghi ra TỆP `pose_tk.json` cạnh esp.sock.

Pose này KHÔNG BAO GIỜ tới ESP: module không có socket, không gọi PoseSender, không đụng `res["pose"]` hay cổng lọc nào của
localize. AGV Map chỉ dùng để điền ô x, y, θ; người dùng tự bấm POSE.
"""
import json
import math
import os
import time

import numpy as np

import geometry as geo

TEP = "pose_tk.json"
LOAI_DUNG = ("xa", "lech_nhom", "nghieng")      # chỉ ba lý do loại này được dùng lại; hamming, cắt mép… thì không
MOI_S = 5.0                                     # cũ hơn = coi như không có (bằng hạn của POSE camera)
GIU_S = 2.0                                     # trong ngần này giây, pose dựng từ nhiều tag hơn được giữ lại
CHU_BO = {"cat_mep": "bị cắt ở mép ảnh", "hamming": "đọc sai mã", "margin": "quá mờ", "nho": "quá nhỏ", "gan": "quá gần",
          "reproj": "méo", "pnp": "méo", "do_cao": "sai độ cao", "xoay_45": "dán xoay", "nghi_doi": "nghi đã bị dời",
          "khong_khop": "không khớp bảng tag", "ngoai_tuong": "cho vị trí ngoài phòng", "la": "chưa có trong bảng",
          "xa": "quá xa", "nghieng": "nhìn quá nghiêng", "lech_nhom": "lệch nhóm", "ngoai_chon": "chưa xác nhận"}


def tinh(cfg, K, res, nghi_doi=(), prior=None):
    """Kết quả một khung của Localizer (không có pose đạt chuẩn) -> {x_mm, y_mm, yaw_deg, tags} hoặc None."""
    if res["pose"] is not None:
        return None
    f, dung = cfg.filters, []
    for o in res["tags"]:
        if o.get("reject") not in LOAI_DUNG or o.get("order") is None or o["id"] in nghi_doi:
            continue
        # độ cao tính từ tag xa lệch theo góc lắp camera: nới theo khoảng cách, vẫn bắt được nhầm ID / nhầm cỡ tag
        if abs(o["dz"]) <= f["max_dz_m"] * max(1.0, o["d"] / f["max_dist_m"]):
            dung.append(o)
    if not dung:
        return None
    w = [math.cos(math.radians(o["view"])) / max(o["d"], 0.3) ** 2 * (0.5 if o["amb"] else 1.0) for o in dung]
    x0, y0, th0, _ = geo.fuse_poses([(o["x"], o["y"], o["th"]) for o in dung], w)
    tag = [cfg.tags[o["id"]] for o in dung]
    P = np.concatenate([geo.tag_corners_map(t.x, t.y, t.z, t.yaw, t.size_m) for t in tag])
    uv = np.concatenate([o["goc_px"][o["order"]] for o in dung])
    kw = {"tilt_prior_deg": f["tilt_prior_deg"], "sigma_px": f["corner_sigma_px"]}
    pose, rms, _ = geo.refine_planar((x0, y0, th0), cfg.extrinsic, K, P, uv, **kw)
    if len(dung) == 1:                          # một tag: nghiệm gương có thể khớp ảnh ngang ngửa
        t = tag[0]
        pose2, rms2, _ = geo.refine_planar(geo.mirror_hypothesis(pose, cfg.extrinsic, t.x, t.y, t.yaw), cfg.extrinsic,
                                           K, P, uv, **kw)
        gan_nhau = max(rms, rms2) < max(1.5 * min(rms, rms2), f["corner_sigma_px"])
        if gan_nhau and prior is not None:
            if math.hypot(pose2[0] - prior[0], pose2[1] - prior[1]) < math.hypot(pose[0] - prior[0], pose[1] - prior[1]):
                pose, rms = pose2, rms2
        elif rms2 < rms:
            pose, rms = pose2, rms2
    if rms > f["joint_max_rms_px"] or not all(map(math.isfinite, pose)) or not cfg.in_walls(pose[0], pose[1], tol=0.10):
        return None
    return {"x_mm": int(round(pose[0] * 1000)), "y_mm": int(round(pose[1] * 1000)),
            "yaw_deg": round(math.degrees(geo.wrap_pi(pose[2])), 1),
            "tags": [[int(o["id"]), round(float(o["d"]), 2)] for o in sorted(dung, key=lambda o: o["id"])]}


class Ghi:
    """agv-loc gọi mỗi vòng. Lỗi đĩa / lỗi tính KHÔNG được chặn định vị."""

    def __init__(self, thu_muc, gio=time.time):
        self.thu_muc, self.gio = thu_muc, gio
        self.pose, self.thay, self.t_ngung = None, {}, -1e9

    def khung(self, loc, res, prior=None):
        now = self.gio()
        for o in res["tags"]:
            self.thay[o["id"]] = (now, o.get("reject", ""))
        for i in (res.get("chon") or {}).get("la") or ():
            self.thay[i] = (now, "la")
        self.thay = {i: v for i, v in self.thay.items() if now - v[0] <= MOI_S}
        try:
            p = tinh(loc.cfg, loc.K, res, loc.theo.nghi_doi(), prior)
        except (ArithmeticError, ValueError, KeyError, np.linalg.LinAlgError) as e:
            print(f"pose tham khao: {type(e).__name__}: {e}", flush=True)
            p = None
        cu = self.pose
        if p and not (cu and now - cu["t"] <= GIU_S and len(cu["tags"]) > len(p["tags"])):
            self.pose = dict(p, t=round(now, 3))
        self._luu(now)

    def ngung(self, ly_do):
        """Không dò được khung nào (xe chạy, mất ảnh…): ghi lý do, nhiều nhất 1 lần / giây."""
        now = self.gio()
        if now - self.t_ngung >= 1.0:
            self.t_ngung, self.pose, self.thay = now, None, {}
            self._luu(now, ly_do)

    def _luu(self, now, ly_do=""):
        tep = os.path.join(self.thu_muc, TEP)
        try:
            with open(tep + ".tmp", "w", encoding="utf-8") as fh:
                json.dump({"t": round(now, 3), "ngung": ly_do, "pose": self.pose,
                           "thay": [[int(i), v[1]] for i, v in sorted(self.thay.items())]}, fh)
            os.replace(tep + ".tmp", tep)
        except OSError:
            pass


# ------------------------------------------------------------------------------------------- phía AGV Map (chỉ đọc)
def _ly_do(d):
    ngung = d.get("ngung") or ""
    if ngung:
        for ma, chu in (("dang chay", "xe đang chạy, camera tạm ngưng"), ("$ODO", "chưa có ODO của xe, camera tạm ngưng"),
                        ("esp.sock", "mất nối agv-link, camera tạm ngưng")):
            if ma in ngung:
                return chu
        return "agv-loc không nhận được ảnh"
    nhom = {}
    for i, ma in d.get("thay") or []:
        nhom.setdefault(ma, []).append(f"ID{i}")
    if not nhom:
        return "không thấy tag nào"
    return "; ".join(f"{', '.join(ids)} {CHU_BO.get(ma, 'chưa ra pose đạt chuẩn')}" for ma, ids in nhom.items())


def doc(thu_muc, now=None):
    """-> (pose tham khảo | None, lý do không có pose nào bằng chữ)."""
    now = time.time() if now is None else now
    try:
        with open(os.path.join(thu_muc, TEP), encoding="utf-8") as fh:
            d = json.load(fh)
        if now - d["t"] > MOI_S:
            return None, "agv-loc không chạy"
        p = d.get("pose")
        if p and now - p["t"] <= MOI_S:
            chu = ", ".join(f"ID{i} {m:.2f} m".replace(".", ",") for i, m in p["tags"])
            return {k: p[k] for k in ("x_mm", "y_mm", "yaw_deg")} | {"chu": chu, "tuoi_s": round(now - p["t"], 1)}, ""
        return None, _ly_do(d)
    except OSError:                              # bản agv-loc cũ không ghi tệp này
        return None, "agv-loc không chạy hoặc chưa khởi động lại"
    except (ValueError, KeyError, TypeError, AttributeError):
        return None, "không đọc được tệp của agv-loc"
