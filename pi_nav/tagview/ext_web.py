# -*- coding: utf-8 -*-
"""API của mục "Hiệu chuẩn extrinsic" (AGV Live › Hiệu chỉnh): /api/ext/*.

Ghi mẫu dùng đúng pipeline đo của check_pose.measure (30 khung). apriltag.yaml chỉ bị ghi ở `ap_dung` / `quay_lai`, qua
ext_table (đường ghi duy nhất của khối camera_extrinsic), khi người dùng bấm và xe đứng yên, không có lộ trình.
Không mở esp.sock, không khởi động lại dịch vụ nào.
"""
import copy
import math
import os
import threading
import time
from types import SimpleNamespace

from flask import Response, jsonify, request

import calib_session
import check_pose
import do_tag
import ext_table
import giai_ext
import hieu_chuan as hc
import loc_service
import place_log
from navconfig import ConfigError, load_config

SO_KHUNG = 30
KHOI_DONG_LAI = "agv-loc, agv-tag và agv-map"
LENH = "sudo systemctl restart agv-loc agv-tag agv-map"


def _so(d, k, ten, thap, cao):
    try:
        v = float(d[k])
    except (KeyError, TypeError, ValueError):
        raise hc.Loi(f"chưa nhập {ten}") from None
    if not thap <= v <= cao:
        raise hc.Loi(f"{ten} ngoài khoảng {thap:g}…{cao:g}")
    return v


def gan(app, S, calib_loc, walls, loi, pose_cam=lambda: None):
    """Gắn các đường /api/ext/* vào `app`; trả về các hàm do_xe.py dùng (`bat_dau`). S = trạng thái trang; pose_cam() = tâm xe theo camera (mm, mm, độ) hoặc None; calib_loc() = Localizer riêng cho lúc chụp."""
    nho = {"cfg": (None, None), "kq": (None, None), "kh": (None, None)}
    khoa_giai = threading.Lock()

    def cau_hinh():
        """Cấu hình đọc từ TỆP (không phải bản trang đang chạy): sau Áp dụng thấy ngay số mới."""
        if S.cfg is None or S.plan_K is None:
            raise hc.Loi("chưa có cấu hình định vị")
        try:
            st = os.stat(S.cfg.path)
            moc = (S.cfg.path, st.st_mtime_ns, st.st_size)
            if nho["cfg"][0] != moc:
                nho["cfg"] = moc, load_config(S.cfg.path)
        except (OSError, ConfigError) as e:
            raise hc.Loi(f"không đọc được apriltag.yaml: {e}") from None
        return nho["cfg"][1]

    def nen():
        """-> (cfg, dấu hiện tại, mọi mẫu, mẫu dùng được)."""
        cfg = cau_hinh()
        nay = {**hc.dau(cfg, S.plan_K), "khung": hc.khung(S.data_root)}
        ds = hc.doc(S.data_root)
        return cfg, nay, ds, [m for m in ds if not hc.khac(m, nay)]

    def tham_so(d, cfg):
        """Ô nhập của trang -> tham số đo của cách đang chọn."""
        cach = int(_so(d, "cach", "cách hiệu chuẩn", 1, 3))
        if cach == 3:
            try:
                do = [_so(d, k, k, 0, 20000) for k in place_log.DO]
                return cach, {"do": do, "rong": _so(d, "rong", "bề rộng bánh", 50, 600),
                              "wall": place_log.chon_tuong_tu(walls(), cfg.tags, d)}
            except ValueError as e:
                raise hc.Loi(str(e)) from None
        roi = str(d.get("roi", "")).lower() in ("1", "true")
        size = _so(d, "size", "cạnh tag", 20, 1000) if roi else None
        z = _so(d, "z", "độ cao tâm tag", 0, 3000) if roi and cach == 1 else None
        ts = {"tag": hc.tag_dung(cfg, _so(d, "tag_id", "ID tag", 0, 586), roi, size, z), "roi": roi}
        if cach == 2:
            ts.update(kinh=_so(d, "kinh", "khoảng cách từ mặt kính", 100, 5000),
                      truc=_so(d, "truc", "khoảng cách từ trục bánh", 100, 6000))
        return cach, ts

    def boc(f):
        """Hc.Loi -> 400 kèm lý do; các thao tác ghi đòi JSON."""
        def g(*a, **k):
            S.touch()
            if request.method == "POST" and not isinstance(request.get_json(silent=True), dict):
                return loi("cần thân JSON", 415)
            try:
                return f(*a, **k)
            except hc.Loi as e:
                return loi(str(e))
            except OSError as e:
                return loi(f"không ghi / đọc được tệp: {e}", 500)
        g.__name__ = "ext_" + f.__name__
        return g

    @app.route("/api/ext/trang_thai")
    @boc
    def trang_thai():
        cfg, nay, ds, dung = nen()
        e = cfg.extrinsic
        chay = S.cfg.extrinsic
        moc = (nay["dau_camera"], nay["dau_yaml"])
        if nho["kh"][0] != moc:
            nho["kh"] = moc, giai_ext.ke_hoach(cfg, S.plan_K)
        with S.lock:
            viec = dict(S.ext)
        return jsonify({
            "ok": True, "dang_dung": dict(zip(ext_table.KHOA, map(float, (*e.t, *e.rpy_deg)))),
            "can_khoi_dong": LENH if (*e.t, *e.rpy_deg) != (*chay.t, *chay.rpy_deg) else "", "tien_do": hc.tien_do(dung),
            "mau": [hc.dong_mau(m, nay) for m in ds], "khung": nay["khung"],
            "tags": [{"id": t.id, "size": round(1000 * t.size_m, 2), "z": round(1000 * t.z, 1)} for t in cfg.tags.values()],
            "goi_y": giai_ext.goi_y(nho["kh"][1], hc.cho_giai(dung)[2], cfg, S.plan_K), "quay_lai": ext_table.quay_lai_duoc(cfg.path), **viec})

    @app.route("/api/ext/lech")
    @boc
    def lech():
        """Số lệch hiện tại, từ kết quả dò của Live (không chạy lại detector, không ghi)."""
        cfg = cau_hinh()
        d = request.args
        if d.get("cach") == "3":
            return lech_3(d, cfg)
        if not S.diag_fresh():
            raise hc.Loi("Live đang tắt: bật Live để xem số lệch")
        with S.lock:
            thay = {t["id"]: t for t in (S.diag or {}).get("tags") or []}
        thu = {**d.to_dict(), "kinh": d.get("kinh") or 1000, "truc": d.get("truc") or 1000}
        cach, ts = tham_so(thu, cfg)
        t = ts["tag"]
        if t.id not in thay:
            raise hc.Loi(f"chưa thấy ID{t.id} trong ảnh")
        gia = copy.copy(cfg)
        gia.tags = {t.id: t}
        o = do_tag.do_mot_tag(thay[t.id], S.plan_K, gia, (0.0, 0.0, 0.0))
        if o is None:
            raise hc.Loi(f"ID{t.id} xoay nghiêng quá, không xếp được 4 góc")
        uv = [[o[f"{c}_u"], o[f"{c}_v"]] for c in hc.CORNERS]
        kq = hc.tinh_1([{"uv": uv, "d": o["dist_m"]}], t, S.plan_K, float(cfg.extrinsic.t[2])) if cach == 1 else \
            hc.tinh_2(uv, t, S.plan_K, float(d.get("kinh") or 0), float(d.get("truc") or 0))
        return jsonify({"ok": True, **kq})

    def lech_3(d, cfg):
        """Mục 3: tag trong bảng đang thấy, tâm xe theo camera, và số thước so với camera khi đã đủ 4 số. Live tắt vẫn trả lời."""
        live = S.diag_fresh()
        with S.lock:
            thay = [t["id"] for t in (S.diag or {}).get("tags") or []] if live else []
        cam = pose_cam()
        kq = {"live": live, "tags": sorted(i for i in thay if i in cfg.tags),
              "cam": cam and {"x": round(cam[0]), "y": round(cam[1]), "th": round(cam[2], 1)},
              "cham": cam and place_log.tuong_cham(cam, walls())}
        if all(d.get(k) for k in place_log.DO):
            ts = tham_so(d, cfg)[1]
            try:
                p = place_log.tinh(ts["do"], ts["wall"], (0, 0, 0), ts["rong"])
                so = place_log.doi_chieu(ts["do"], ts["wall"], cam, walls(), cfg.tags) if cam else {}
            except ValueError:
                raise hc.Loi("hai bánh trùng nhau: kiểm lại Lx Ly Rx Ry") from None
            kq.update(x=p["x_that"], y=p["y_that"], th=p["th_that"], kc=p["kc_banh_mm"], lech_banh=p["lech_banh"], **so)
        return jsonify({"ok": True, **kq})

    def viec_do(cach, ts, cfg, nay, kem):
        def nhip():
            S.hold_cam()
            with S.lock:
                S.ext["busy"]["n"] += 1
        ra, loc, cu = {"cach": cach, "error": "", "canh": [], "id": ""}, None, None
        try:
            loc = calib_loc()
            cu, loc.cfg = loc.cfg, copy.copy(cfg)
            if cach != 3:                                       # tag rời không có trong bảng: chỉ dò đúng tag này
                loc.cfg.tags = {ts["tag"].id: ts["tag"]}
            src = calib_session.SimSource(S.cfg, S.sim.render, S.robot or (0.0, 0.0, 0.0), on_frame=nhip) \
                if S.sim is not None else calib_session.StreamSource(S.reader, on_frame=nhip)
            _, corners = check_pose.measure(loc, src, SO_KHUNG, 5.0)
            rows, ra["canh"] = hc.dung_mau(cach, ts, corners, cfg, S.plan_K, nay)
            hc.luu(S.data_root, [dict(r, luot_do=kem) for r in rows])
            ra["id"] = rows[0]["id"]
        except hc.Loi as e:
            ra["error"] = str(e)
        except Exception as e:                                  # noqa: BLE001 – báo lên trang, không chết luồng
            ra["error"] = f"{type(e).__name__}: {e}"
        finally:
            if cu is not None:
                loc.cfg = cu
            with S.lock:
                S.ext = {"busy": None, "last": dict(ra, gio=time.strftime("%H:%M:%S"))}
                S.capturing = False

    @app.route("/api/ext/mau", methods=["POST"])
    @boc
    def ghi_mau():
        """Ghi một mẫu: trung vị 30 khung. Chỉ ghi data/<ngày>/hieu_chuan_ext.csv."""
        bat_dau(request.get_json())
        return jsonify({"ok": True})

    def bat_dau(d, kem=""):
        """Bắt đầu lấy khung cho một mẫu (luồng nền). `kem` = khoá lượt đo thước đi cùng. Không làm được -> hc.Loi."""
        cfg, nay, _, _ = nen()
        cach, ts = tham_so(d, cfg)
        if S.reader is None and S.sim is None:
            raise hc.Loi("chưa có nguồn ảnh")
        with S.lock:
            if S.capturing:
                raise hc.Loi("đang chụp mẫu khác hoặc đang tự chỉnh camera, chờ xong")
            S.capturing = True
            S.ext = {"busy": {"cach": cach, "n": 0, "total": SO_KHUNG, "kem": kem}, "last": None}
        threading.Thread(target=viec_do, args=(cach, ts, cfg, nay, kem), daemon=True).start()

    @app.route("/api/ext/xoa", methods=["POST"])
    @boc
    def xoa_mau():
        if not hc.xoa(S.data_root, str(request.get_json().get("id", ""))):
            return loi("mẫu này không còn", 404)
        return jsonify({"ok": True})

    @app.route("/api/ext/khung", methods=["POST"])
    @boc
    def dat_khung():
        hc.dat_khung(S.data_root, request.get_json().get("khung", ""))
        return jsonify({"ok": True, "khung": hc.khung(S.data_root)})

    @app.route("/api/ext/csv")
    @boc
    def tai_csv():
        return Response("\ufeff" + hc.ra_csv(S.data_root), mimetype="text/csv",
                        headers={"Content-Disposition": f"attachment; filename={hc.TEP}"})

    def giai(chon):
        """Kết quả chung, nhớ theo mẫu + cấu hình (mỗi lần giải mất 1–3 giây trên Pi)."""
        cfg, nay, _, dung = nen()
        chon = sorted(set(ext_table.KHOA if chon is None else chon) & set(ext_table.KHOA))
        with khoa_giai:
            moc = (tuple(sorted(nay.items())), tuple(m["id"] for m in dung), tuple(chon))
            if nho["kq"][0] != moc:
                f = cfg.filters
                kq = giai_ext.ket_qua((*cfg.extrinsic.t, *cfg.extrinsic.rpy_deg), *hc.cho_giai(dung), cfg.tags, S.plan_K, chon,
                                      f["tilt_prior_deg"], f["corner_sigma_px"])
                if any(m["cach"] == 2 and abs(m["lech_pt"]) > hc.LECH_THANG_PT for m in dung):
                    kq["canh_thang"] = "Có mẫu cách 2 lệch thang đo hơn 1 %: xem lại cạnh tag hoặc intrinsic."
                nho["kq"] = moc, kq
            return cfg, nho["kq"][1]

    @app.route("/api/ext/ket_qua")
    @boc
    def ket_qua():
        chon = request.args.get("chon")
        return jsonify({"ok": True, **giai(None if chon is None else chon.split(","))[1]})

    def duoc_ghi():
        """Lý do không được ghi apriltag.yaml lúc này -> (câu, mã) hoặc None."""
        if not loc_service.allowed_ip(request.remote_addr):
            return "chỉ cho phép từ 127.0.0.1 hoặc Tailscale", 403
        if request.get_json().get("confirm") is not True:
            return "thiếu xác nhận của người dùng", 409
        if S.chay_fn is None:
            return "không kiểm được trạng thái xe (đang giả lập?): không ghi", 409
        why = S.chay_fn()
        return (f"xe chưa sẵn sàng: {why}", 409) if why else None

    def nhat_ky():
        return os.path.join(S.data_root, time.strftime("%Y-%m-%d"), "hieu_chuan_ext.log")

    @app.route("/api/ext/ap_dung", methods=["POST"])
    @boc
    def ap_dung():
        """Ghi các tham số đề xuất đã chọn. Máy chủ tự giải lại và kiểm mọi điều kiện, không tin số của trang."""
        chan = duoc_ghi()
        if chan:
            return loi(*chan)
        d = request.get_json()
        cfg, kq = giai(d.get("chon") or [])
        if not kq["mo"]:
            return loi("chưa đủ điều kiện: " + "; ".join(kq["ly_do"]), 409)
        moi = {h["ten"]: h for h in kq["hang"] if h["de_xuat"]}
        thay = d.get("gia_tri") if isinstance(d.get("gia_tri"), dict) else {}
        if set(thay) != set(moi) or any(abs(float(thay[k]) - moi[k]["moi"]) > 1e-6 for k in moi):
            return loi("kết quả đã đổi sau khi trang hiện: xem lại rồi bấm lần nữa", 409)
        ghi_chu = "AGV Live %s, %s" % (time.strftime("%d/%m/%Y %H:%M"), ", ".join(sorted({h["nguon"] for h in moi.values()})))
        try:
            sao = ext_table.ghi(cfg.path, {k: h["moi"] for k, h in moi.items()}, ghi_chu, nhat_ky(), khoa=list(moi))
        except ext_table.ExtError as e:
            return loi(str(e), 409)
        return jsonify({"ok": True, "sao_luu": os.path.basename(sao), "khoi_dong_lai": KHOI_DONG_LAI, "lenh": LENH})

    @app.route("/api/ext/quay_lai", methods=["POST"])
    @boc
    def quay_lai():
        chan = duoc_ghi()
        if chan:
            return loi(*chan)
        try:
            sao = ext_table.quay_lai(S.cfg.path, nhat_ky())
        except ext_table.ExtError as e:
            return loi(str(e), 409)
        return jsonify({"ok": True, "sao_luu": sao, "khoi_dong_lai": KHOI_DONG_LAI, "lenh": LENH})
    return SimpleNamespace(bat_dau=bat_dau)
