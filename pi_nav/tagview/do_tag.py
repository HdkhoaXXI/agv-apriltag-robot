# -*- coding: utf-8 -*-
"""ĐO TAG TẠI CHỖ (AGV Live 2.3.0): tag camera đang thấy -> toạ độ tâm tag trên bản đồ, so với bảng tag và với thước.

Lõi THUẦN (không camera, không socket, không ghi apriltag.yaml). KHÔNG chạy lại detector: dùng 4 góc đã dò của luồng
Live (`tagdiag.describe`, `row["corners"]`). Phép PnP + xếp góc là `khao_sat.quan_sat`, phép tag -> bản đồ là
`geometry.tam_tag_ban_do`, Δ so bảng là `khao_sat.lech_bang`, tên cột góc là `check_pose.OBS_FIELDS` – không viết bản thứ hai.

Nguồn tư thế xe: "thuoc" (lượt thước vừa lưu ở tab đang chọn, ≤ 10 phút), "web" (pose AGV Map), "localize" (CHỈ XEM,
cấm khi Lưu). Ghi data/<ngày>/do_tag_tai_cho.csv.
"""
from __future__ import annotations

import math
import statistics
import time

import geometry as geo
import khao_sat
import place_log
from khao_sat import COT_GOC, lech_bang, quan_sat

COT = place_log.COT_CU["dotag"]
THUOC_MOI_S = 600.0               # lượt thước cũ hơn ngần này thì không còn là tư thế xe hiện tại
N_MAC_DINH, N_MIN, N_MAX = 10, 3, 30
DOC_LECH_MM = 30.0                # Δ vuông góc tường lớn hơn: nghi extrinsic / tư thế xe, KHÔNG đề xuất số
NGUON = ("thuoc", "web", "localize")


# ------------------------------------------------------------------------------------------- hình học
def do_mot_tag(row, K, cfg, pose, size_m=None):
    """`row` = một tag của `tagdiag.describe` (có `corners`, `margin`, `hamming`); `pose` = (x_m, y_m, theta_rad) của xe.
    -> quan sát PnP + tâm tag trên bản đồ (mm / độ), hoặc None khi không xếp được góc."""
    tag = cfg.tags.get(int(row["id"]))
    size = size_m or (tag.size_m if tag else khao_sat.SIZE_MAC_DINH_MM / 1000.0)
    o = quan_sat(row["corners"], int(row["id"]), row.get("margin") or 0.0, row.get("hamming") or 0, K, size,
                 cfg.extrinsic, pose[2], tag.yaw if tag else None)
    if o is None:
        return None
    x, y, z, yaw, _ = geo.tam_tag_ban_do(pose, cfg.extrinsic, (o["tc_x"], o["tc_y"], o["tc_z"]),
                                         (o["nc_x"], o["nc_y"], o["nc_z"]))
    o.update(id=int(row["id"]), x_cam_mm=1000 * x, y_cam_mm=1000 * y, z_cam_mm=1000 * z, yaw_cam_deg=math.degrees(yaw),
             known=int(tag is not None))
    if tag is not None:
        o.update(x_bang_mm=1000 * tag.x, y_bang_mm=1000 * tag.y, z_bang_mm=1000 * tag.z,
                 yaw_bang_deg=math.degrees(tag.yaw))
        d = lech_bang(tag, x, y, z, yaw)
        o.update(d_doc_tuong_mm=d["d_doc_tuong_mm"], d_vuong_goc_mm=d["d_vuong_goc_mm"], dz_cam_mm=d["dz_mm"],
                 dyaw_deg=d["dyaw_deg"])
    return o


def hang_xem(row, K, cfg, pose):
    """Một hàng của bảng "Tag đang thấy": số đo của luồng Live + (nếu có tư thế xe) toạ độ theo camera và Δ."""
    ra = {"id": int(row["id"]), "known": bool(row.get("known")), "dist_m": row.get("dist_m"),
          "view_deg": row.get("view_deg"), "margin": row.get("margin"), "hamming": row.get("hamming"),
          "sat_mep": bool(row.get("edge_warn")), "edge_px": row.get("edge_px")}
    if pose is None:
        return ra
    o = do_mot_tag(row, K, cfg, pose)
    if o is None:
        ra["loi"] = "không xếp được 4 góc"
        return ra
    for k in ("x_cam_mm", "y_cam_mm", "z_cam_mm", "yaw_cam_deg", "d_doc_tuong_mm", "d_vuong_goc_mm", "dz_cam_mm",
              "dyaw_deg"):
        if k in o:
            ra[k] = round(o[k], 1)
    ra["nghi"] = bool(abs(o.get("d_vuong_goc_mm", 0.0)) > DOC_LECH_MM)
    return ra


# ------------------------------------------------------------------------------------------- nguồn tư thế xe
def _gio_s(ngay, gio):
    for fmt in ("%H:%M:%S", "%H:%M"):
        try:
            t = time.strptime(ngay + " " + gio, "%Y-%m-%d " + fmt)
            return time.mktime(t)
        except ValueError:
            continue
    return None


def pose_thuoc(rows, now=None):
    """Dòng thước MỚI NHẤT của tab (`place_log.lich_su`) còn trong 10 phút -> dict tư thế xe, hoặc {"loi": ...}."""
    if not rows:
        return {"loi": "chưa có lượt thước nào ở tab này"}
    r = rows[-1]
    t = _gio_s(r.get("ngay", ""), r.get("gio", ""))
    now = time.time() if now is None else now
    if t is None or now - t > THUOC_MOI_S:
        return {"loi": "lượt thước cuối ở tab này đã quá 10 phút: đo lại hoặc chọn nguồn web"}
    if r.get("moc"):
        x, y, th = r.get("x_thuoc_mm"), r.get("y_thuoc_mm"), r.get("huong_thuoc_deg")
    else:
        x, y, th = r.get("x_that"), r.get("y_that"), r.get("th_that")
    try:
        x, y, th = float(x), float(y), float(th)
    except (TypeError, ValueError):
        return {"loi": "lượt thước cuối thiếu toạ độ thật"}
    return {"nguon": "thuoc", "x_mm": x, "y_mm": y, "th_deg": th, "nguon_pose": "", "tag_dung": "",
            "do": {k: r.get(k, "") for k in place_log.DO}}


def pose_web(odo, web):
    """odo = (x_mm, y_mm, th_deg) của AGV Map còn mới (hoặc None); web = `place_log.pose_web` (POSE / NOFIX)."""
    if odo is None:
        return {"loi": "AGV Map không có pose mới (≤ 5 s)"}
    return {"nguon": "web", "x_mm": odo[0], "y_mm": odo[1], "th_deg": odo[2], "nguon_pose": web.get("nguon_pose", ""),
            "tag_dung": web.get("tag_dung", ""), "do": dict.fromkeys(place_log.DO, "")}


def pose_localize(diag):
    p = (diag or {}).get("pose")
    if not p:
        return {"loi": "localize chưa có pose (không tag nào qua bộ lọc)"}
    return {"nguon": "localize", "x_mm": 1000 * p["x"], "y_mm": 1000 * p["y"], "th_deg": p["yaw"], "nguon_pose": "",
            "tag_dung": "", "do": dict.fromkeys(place_log.DO, "")}


def pose_m(xe):
    return xe["x_mm"] / 1000.0, xe["y_mm"] / 1000.0, math.radians(xe["th_deg"])


# ------------------------------------------------------------------------------------------- thu N khung dò mới
def thu_khung(lay, n, tag_id, timeout_s, ngu=time.sleep, dong_ho=time.monotonic, giu=lambda: None):
    """Chờ N kết quả dò MỚI (mỗi lần `t_diag` đổi). `lay()` -> (t_diag, diag, tuoi_ok). Trả (danh sách `row` của tag, lỗi).
    Tag vắng ở một khung, hoặc Live tắt / dò cũ giữa chừng -> lỗi, KHÔNG có dữ liệu nửa vời."""
    ra, cuoi, han = [], None, dong_ho() + timeout_s
    while len(ra) < n:
        if dong_ho() > han:
            return [], f"hết giờ chờ khung dò mới (được {len(ra)}/{n})"
        giu()
        t, diag, ok = lay()
        if not ok:
            return [], "Live đã tắt hoặc kết quả dò cũ giữa lúc đo"
        if t != cuoi and diag is not None:
            cuoi = t
            row = next((r for r in diag.get("tags") or [] if r.get("id") == tag_id), None)
            if row is None:
                return [], f"tag {tag_id} mất giữa chừng sau {len(ra)}/{n} khung: không ghi"
            ra.append(row)
            continue
        ngu(0.1)
    return ra, ""


def _med(v):
    return statistics.median(v)


def trung_vi(obs):
    """Danh sách quan sát `do_mot_tag` (N khung) -> MỘT quan sát: trung vị mọi số (góc ảnh, dist, view, x/y/z/yaw)."""
    ra = {"so_khung": len(obs), "known": obs[0]["known"], "id": obs[0]["id"]}
    for k in ("margin", "hamming", "view_deg", "dist_m", "rms_px", "x_cam_mm", "y_cam_mm", "z_cam_mm", *COT_GOC):
        ra[k] = _med([o[k] for o in obs])
    ya = [math.radians(o["yaw_cam_deg"]) for o in obs]
    m = math.atan2(_med([math.sin(a) for a in ya]), _med([math.cos(a) for a in ya]))
    ra["yaw_cam_deg"] = _med([math.degrees(geo.wrap_pi(a - m)) for a in ya]) + math.degrees(m)
    ra["mad_x_mm"] = _med([abs(o["x_cam_mm"] - ra["x_cam_mm"]) for o in obs])
    return ra


def dong_ghi(diem, xe, tag, tv, cfg, z_thuoc="", doc_thuoc="", ghi_chu="", gio=""):
    """Dựng một dòng CSV (khoá = COT). `tv` = `trung_vi`; `tag` = dòng bảng hiện hành hoặc None."""
    r = dict.fromkeys(COT, "")
    r.update(gio=gio, diem=diem, nguon_xe=xe["nguon"], x_xe_mm=round(xe["x_mm"]), y_xe_mm=round(xe["y_mm"]),
             th_xe_deg=round(xe["th_deg"], 1), tag_id=tv["id"], known=tv["known"], so_khung=tv["so_khung"],
             margin=round(tv["margin"], 1), hamming=round(tv["hamming"]), view_deg=round(tv["view_deg"], 1),
             dist_m=round(tv["dist_m"], 3), rms_px=round(tv["rms_px"], 3),
             x_cam_mm=round(tv["x_cam_mm"], 1), y_cam_mm=round(tv["y_cam_mm"], 1), z_cam_mm=round(tv["z_cam_mm"], 1),
             yaw_cam_deg=round(tv["yaw_cam_deg"], 2),
             extrinsic_x=round(float(cfg.extrinsic.t[0]), 4), extrinsic_z=round(float(cfg.extrinsic.t[2]), 4),
             extrinsic_pitch=round(cfg.extrinsic.rpy_deg[1], 2))
    r.update({k: xe["do"].get(k, "") for k in place_log.DO})
    for c in COT_GOC:
        r[c] = round(tv[c], 2)
    if tag is not None:
        r.update(x_bang_mm=round(1000 * tag.x), y_bang_mm=round(1000 * tag.y), z_bang_mm=round(1000 * tag.z),
                 yaw_bang_deg=round(math.degrees(tag.yaw), 1))
        d = lech_bang(tag, tv["x_cam_mm"] / 1000, tv["y_cam_mm"] / 1000, tv["z_cam_mm"] / 1000,
                      math.radians(tv["yaw_cam_deg"]))
        r.update(d_doc_tuong_mm=round(d["d_doc_tuong_mm"], 1), d_vuong_goc_mm=round(d["d_vuong_goc_mm"], 1),
                 dz_cam_mm=round(d["dz_mm"], 1), dyaw_deg=round(d["dyaw_deg"], 2))
    if z_thuoc != "":
        r.update(z_thuoc_mm=z_thuoc, dz_thuoc_cam_mm=round(tv["z_cam_mm"] - z_thuoc, 1))
    if doc_thuoc != "":
        r.update(doc_tuong_thuoc_mm=doc_thuoc)
    chu = [ghi_chu] if ghi_chu else []
    if xe["nguon"] != "thuoc":
        chu.append("khong_thuoc")                                 # tư thế xe không từ thước
    r["ghi_chu"] = "; ".join(chu)
    return r


# ------------------------------------------------------------------------------------------- gợi ý (CHỈ HIỂN THỊ)
def _so(v):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def goi_y(rows, tags):
    """Các dòng đo (của một ngày) -> gợi ý theo ID: n, trung vị z_thuoc, z_cam, MAD, dòng yaml kiểu add_tag.py.
    Δ vuông góc tường (trung vị) > 30 mm -> cảnh báo, KHÔNG đề xuất số. `tags` = {id: navconfig.Tag}. Không ghi gì."""
    theo = {}
    for r in rows:
        theo.setdefault(int(r["tag_id"]), []).append(r)
    ra = []
    for tid, ds in sorted(theo.items()):
        col = lambda k: [v for v in (_so(r.get(k)) for r in ds) if v is not None]
        zc, zt, dv = col("z_cam_mm"), col("z_thuoc_mm"), col("d_vuong_goc_mm")
        g = {"id": tid, "n": len(ds), "known": tid in tags,
             "z_cam": round(_med(zc), 1) if zc else None, "mad_z_cam": round(_med([abs(v - _med(zc)) for v in zc]), 1) if zc else None,
             "n_thuoc": len(zt), "z_thuoc": round(_med(zt), 1) if zt else None,
             "d_vuong_goc": round(_med(dv), 1) if dv else None, "canh_bao": "", "yaml": ""}
        if dv and abs(_med(dv)) > DOC_LECH_MM:
            g["canh_bao"] = (f"ID{tid}: lệch vuông góc tường {_med(dv):+.0f} mm (> {DOC_LECH_MM:.0f}): "
                             "nghi extrinsic / tư thế xe, KHÔNG đề xuất số")
        else:
            xc, yc, yawc = col("x_cam_mm"), col("y_cam_mm"), col("yaw_cam_deg")
            x, y = (_med(xc) if xc else None), (_med(yc) if yc else None)
            t = tags.get(tid)
            doc = col("doc_tuong_thuoc_mm")
            if t is not None and doc:                              # thước thắng camera ở toạ độ dọc tường
                ngang = abs(math.cos(t.yaw)) > abs(math.sin(t.yaw))
                if ngang:
                    y = _med(doc)
                else:
                    x = _med(doc)
            z = _med(zt) if zt else (_med(zc) if zc else None)
            if x is not None and y is not None and z is not None and t is not None:
                from tag_table import yaml_line
                ghi = "đo tại chỗ %s, n=%d, z %s" % (time.strftime("%d/%m/%Y"), len(ds), "thước" if zt else "camera")
                g["yaml"] = yaml_line({"id": tid, "size_mm": round(t.size_m * 1000, 1), "x_mm": round(x), "y_mm": round(y),
                                       "z_mm": round(z), "yaw_deg": round(math.degrees(t.yaw), 1)}, None, ghi)
        ra.append(g)
    return ra
