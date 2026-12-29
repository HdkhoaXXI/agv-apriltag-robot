# -*- coding: utf-8 -*-
"""Mục "Đo xe bằng thước" và "Kiểm tra sai số" (AGV Live › Hiệu chỉnh): /api/do/*.

Một lần bấm "Lưu lượt đo": LUÔN ghi lượt đo thước vào tệp CSV của vị trí đang chọn (app._luu_luot, đúng tệp và cột cũ), rồi mới
thử ghi mẫu hiệu chuẩn cách 3 (ext_web). Mẫu không ghi được thì lượt đo vẫn còn. Mẫu nhớ lượt đo đi kèm bằng cột `luot_do`
của hieu_chuan_ext.csv; khoá này dựng lại được từ chính dòng CSV nên các tệp đo thước không cần cột riêng cho nó.
Không ghi apriltag.yaml, không mở esp.sock.
"""
import math
import threading
import time

from flask import jsonify, request

import do_tag
import geometry as geo
import hieu_chinh_ext
import hieu_chuan as hc
import place_log
import thuc_te
import verify

TRUNG_S = 30.0                   # cùng vị trí, cùng số đo trong ngần này giây = bấm hai lần, không ghi thêm dòng
DI_MM, DI_DEG = 30.0, 3.0        # camera / odometry đổi quá ngần này so với lúc đo = xe đã đi chỗ khác
LIVE_TAT = "Live đang tắt"


def khoa_luot(diem, row):
    """Khoá nối lượt đo thước với mẫu hiệu chuẩn, chỉ từ các cột có sẵn."""
    loai = place_log.loai_diem(diem)
    ten = {"tag": row.get("tag"), "moc": row.get("moc")}.get(loai) or place_log.TU_DO
    return " ".join([str(ten), str(row.get("gio", ""))] + [str(row.get(k, "")) for k in place_log.DO])


def _that(diem, r):
    k = ("x_thuoc_mm", "y_thuoc_mm", "huong_thuoc_deg") if place_log.loai_diem(diem) == "moc" else ("x_that", "y_that", "th_that")
    v = tuple(thuc_te._so(r.get(c)) for c in k)
    return None if None in v else v


def luot_moi(root, now=None):
    """Lượt đo thước mới nhất trong cả ba tệp -> {diem, row, that (mm, mm, độ), tuoi_s} hoặc None."""
    now = time.time() if now is None else now
    tot = None
    for loai in ("tag", "moc", "tudo"):
        for ngay, path in place_log._cac_tep(root, loai)[-1:]:
            for k, r in enumerate(place_log._doc(path)[1]):
                diem = {"tag": r.get("tag"), "moc": r.get("moc")}.get(loai) or place_log.TU_DO
                t, that = do_tag._gio_s(ngay, r.get("gio") or ""), _that(diem, r)
                if t is None or that is None or not r.get("Lx") or t > now + 60:
                    continue
                if tot is None or (t, k) >= tot[0]:
                    tot = (t, k), {"diem": diem, "row": r, "that": that, "tuoi_s": max(0.0, now - t)}
    return tot[1] if tot else None


def _xa(a, b):
    """(mm, độ) giữa hai tư thế; None nếu thiếu số."""
    if a is None or b is None or None in a or None in b:
        return None
    return math.hypot(a[0] - b[0], a[1] - b[1]), abs(place_log.wrap_deg(a[2] - b[2]))


def da_di(luot, cam, pose_xe, odo, luc_do=None):
    """Xe đã rời chỗ đo chưa -> (True / False / None = không biết, (mm, độ) hoặc None).
    Camera tin trước (thấy cả khi nhấc xe); không có thì odometry. `cam`: vị trí CAMERA, `pose_xe`: tâm xe, đều theo camera;
    `luc_do`: tâm xe theo camera lúc lưu, dùng khi dòng CSV không có số camera (Gợi ý / Tự do mà localize chưa gửi POSE)."""
    r, loai = luot["row"], place_log.loai_diem(luot["diem"])
    cot = {"tag": ("cam_tinh_x", "cam_tinh_y", "yaw_tinh_deg"), "moc": ("cam_x", "cam_y", "cam_yaw"),
           "tudo": ("cam_xe_x", "cam_xe_y", "cam_xe_yaw")}[loai]
    d = _xa(tuple(thuc_te._so(r.get(c)) for c in cot), pose_xe if loai == "tudo" else cam)
    if d is None:
        d = _xa(luc_do, pose_xe)
    if d is None:
        d = _xa(tuple(thuc_te._so(r.get(c)) for c in ("x_web", "y_web", "th_web")), odo)
        gan = _xa(luot["that"], odo)                              # vừa đặt pose theo lượt đo: odometry nhảy về số thước
        if d and gan and gan[0] <= DI_MM and gan[1] <= DI_DEG:
            d = gan
    return (None, None) if d is None else (d[0] > DI_MM or d[1] > DI_DEG, d)


def gan(app, S, ham, ext, loi):
    """Gắn /api/do/*. `ham`: luu_luot(d, can_live) -> (dict, mã), odo_web() (trong app.py); `ext` = ext_web.gan(...).
    -> so_sanh(), dùng cho /api/verify/write."""
    lk = threading.Lock()
    nho = {"noi": None, "t": 0.0, "khoa": "", "kq": None, "xe": None}

    def pose_cam():
        """-> (chẩn đoán còn mới hoặc None, vị trí camera, tâm xe) theo mm, mm, độ."""
        with S.lock:
            diag = S.diag if S.diag_fresh() else None
        c, p = (diag or {}).get("camera"), (diag or {}).get("pose")
        return diag, *(q and (1000 * q["x"], 1000 * q["y"], q["yaw"]) for q in (c, p))

    def than():
        S.touch()
        d = request.get_json(silent=True)
        return d if isinstance(d, dict) else None

    def co_mau(khoa):
        return any(m["luot_do"] == khoa for m in hc.doc(S.data_root))

    def ghi_mau(d, khoa):
        """-> lý do chưa ghi được mẫu ("" = đang lấy khung)."""
        if co_mau(khoa):
            return "lượt này đã có mẫu"
        if not S.diag_fresh():
            return LIVE_TAT
        try:
            ext.bat_dau({**{k: d.get(k) for k in (*place_log.DO, "rong", *place_log.TUONG_KHOA)}, "cach": 3}, khoa)
        except hc.Loi as e:
            return str(e)
        return ""

    @app.route("/api/do/luu", methods=["POST"])
    def do_luu():
        """Lưu lượt đo; `hieu_chuan` = true thì ghi thêm mẫu cách 3. Bấm hai lần liên tiếp chỉ có một lượt.
        Số lệch camera quá ngưỡng mà chưa có `xac_nhan` = true: 409 kèm `can_xac_nhan`, không ghi gì."""
        d = than()
        if d is None:
            return loi("cần thân JSON", 415)
        muon, noi = d.get("hieu_chuan") is True, repr([str(S.data_root)] + [d.get(k) for k in ("diem", *place_log.DO, "rong", *place_log.TUONG_KHOA, "yaw", "huong")])
        with lk:
            tuoi = time.monotonic() - nho["t"]
            trung = noi == nho["noi"] and (tuoi < TRUNG_S or muon and tuoi < do_tag.THUOC_MOI_S and not co_mau(nho["khoa"]))
            if not trung:
                j, ma = ham["luu_luot"](d, False)
                if ma != 200:
                    return jsonify(j), ma
                nho.update(noi=noi, t=time.monotonic(), khoa=khoa_luot(str(d.get("diem")), j.pop("row")), kq=j, xe=pose_cam()[2])
            ra = {**nho["kq"], "trung": trung, "mau": ""}
            if muon:
                b = S.ext.get("busy")                             # bấm đúp: lần đầu đang lấy khung cho chính lượt này
                ly = "" if b and b.get("kem") == nho["khoa"] else ghi_mau(d, nho["khoa"])
                ra.update({"mau": "dang_lay"} if not ly else {"ly_do": ly})
        return jsonify(ra)

    @app.route("/api/do/log")
    def do_log():
        S.touch()
        diem = request.args.get("diem", "")
        co = {m["luot_do"] for m in hc.doc(S.data_root) if m["luot_do"]}
        return jsonify({"rows": [dict(r, co_mau=khoa_luot(diem, r) in co) for r in place_log.lich_su(S.data_root, diem)[-30:]]})

    @app.route("/api/do/xoa", methods=["POST"])
    def do_xoa():
        """Xoá lượt đo cuối của một vị trí cùng mẫu hiệu chuẩn đi kèm; đòi confirm."""
        d = than()
        if d is None or d.get("confirm") is not True:
            return loi("thiếu xác nhận của người dùng", 409)
        diem = str(d.get("diem", ""))
        with lk:
            rows = place_log.lich_su(S.data_root, diem)
            if not rows:
                return loi("không có lượt nào để xoá", 404)
            khoa = khoa_luot(diem, rows[-1])
            if d.get("gio") not in (None, rows[-1].get("gio")):
                return loi("lượt cuối đã đổi: xem lại rồi bấm lần nữa", 409)
            if (S.ext.get("busy") or {}).get("kem") == khoa:
                return loi("đang lấy mẫu cho lượt này, chờ xong rồi xoá", 409)
            try:
                mau = [m["id"] for m in hc.doc(S.data_root) if m["luot_do"] == khoa]
                for i in mau:
                    hc.xoa(S.data_root, i)
                place_log.xoa_cuoi(S.data_root, diem)
            except OSError as e:
                return loi(f"không ghi được tệp: {e}", 500)
            nho.update(noi=None, khoa="")
        return jsonify({"ok": True, "so_mau": len(mau)})

    @app.route("/api/do/thay")
    def do_thay():
        """Tag lọt trọn khung ở một tư thế xe (dự đoán, cùng phép với gợi ý hiệu chuẩn)."""
        S.touch()
        try:
            x, y, th = (float(request.args[k]) for k in ("x", "y", "yaw"))
        except (KeyError, ValueError):
            return loi("thiếu x, y, yaw")
        if S.cfg is None or S.plan_K is None or not all(map(math.isfinite, (x, y, th))):
            return loi("chưa có cấu hình định vị")
        return jsonify({"ok": True, "tags": sorted(hieu_chinh_ext.tag_thay_duoc(
            S.cfg, S.plan_K, (x / 1000, y / 1000, geo.wrap_pi(math.radians(th)))))})

    def so_sanh():
        """Localize so với lượt đo thước mới nhất -> dict cho trang; có `so` chỉ khi số còn đúng để so."""
        L = luot_moi(S.data_root)
        if L is None:
            return {"luot": None, "ly_do": "Chưa có lượt đo thước nào."}
        ra = {"luot": {"diem": L["diem"], "gio": L["row"]["gio"], "tuoi_s": round(L["tuoi_s"]), "moi": L["tuoi_s"] <= do_tag.THUOC_MOI_S}}
        if not ra["luot"]["moi"]:
            return {**ra, "ly_do": "Lượt đo đã quá 10 phút, không so. Đo lại ở mục 3."}
        diag, cam, xe = pose_cam()
        di, d = da_di(L, cam, xe, ham["odo_web"](), nho["xe"] if khoa_luot(L["diem"], L["row"]) == nho["khoa"] else None)
        if di:
            return {**ra, "ly_do": "Xe đã đi chỗ khác sau khi đo (%.0f mm, %.0f°), không so. Đo lại ở mục 3." % d}
        if diag is None:
            return {**ra, "ly_do": "Live đang tắt: bật Live để so."}
        that = (L["that"][0] / 1000, L["that"][1] / 1000, L["that"][2])
        so = verify.compare(that, diag.get("pose"), diag.get("conf"))
        if so is None:
            return {**ra, "ly_do": "Camera chưa ra pose: không tag nào qua bộ lọc."}
        return {**ra, "so": so, "khong_ro": di is None, "_that": that, "_diag": diag}

    @app.route("/api/do/so")
    def do_so():
        S.touch()
        return jsonify({"ok": True, **{k: v for k, v in so_sanh().items() if k[0] != "_"}})
    return so_sanh
