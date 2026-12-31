#!/usr/bin/env python3
"""Bản đồ web AGV – Flask, cổng 8082. Chạy: python3 app.py [--sim]"""
from __future__ import annotations
import os
import sys
_PI_LINK = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "pi_link")
if _PI_LINK not in sys.path:
    sys.path.insert(0, _PI_LINK)
from agvlink.help_fmt import make_parser  # noqa: E402

import argparse, functools, ipaddress, json, logging, math, os, subprocess, sys, threading, time
from pathlib import Path

from flask import Flask, Response, render_template, jsonify, request, send_from_directory
from werkzeug.serving import WSGIRequestHandler

import map_store
import map_layers
import agv_state
import v4l2_cfg
import tu_ne
import vat_tu_dong
import lap_duong
import esp_listen
import live_state
import esp_ctl
import ctl_watch
import ctl_lotrinh
import cho_pose
import ctl_csv
import tag_predict
import tham_khao
import thoat_bien
import xoay_tay
import giu_lai
import huong_dan_nap
import quet_tag
import quyen_lai
import xuat_phong
import xac_nhan
from gen_default import generate, write_default, APRILTAG_YAML, OUT as DEFAULT_OUT
_PI_NAV = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "pi_nav")
if _PI_NAV not in sys.path:
    sys.path.append(_PI_NAV)
import navconfig
import tag_table
import tag_wls
import tin_tag
import td_luu
import tuong_phong
import vi_tri_thuc

# Lỗi NATIVE (OpenCV / detector AprilTag…) không để lại Traceback Python: 20/12/2026 15:18:47 agv-map chết SEGV
# lúc bấm TAGOK, journal chỉ có "status=11/SEGV". Bật faulthandler để lần sau in được ngăn xếp của MỌI luồng
# vào stderr (journalctl -u agv-map). Chỉ ghi log, không đổi hành vi.
import faulthandler                                            # noqa: E402
faulthandler.enable()

app = Flask(__name__, static_folder="static", template_folder="templates")

PHIEN_BAN_WEB = "2.8.0"             # bản phía Pi (trang web); firmware vẫn theo FW_VERSION trong config.h
DATA_DIR = Path(__file__).resolve().parent.parent / "data"      # CSV lộ trình: data/<ngày>/
log = logging.getLogger("pi_map")
TAG_CFG = str(APRILTAG_YAML)            # bảng tag (thẻ "Tag"); test trỏ sang bản tạm
TAG_LOG = str(Path(__file__).resolve().parent.parent / "docs" / "tag_changes.log")
TAG_ACK_DIR = os.path.expanduser("~/agv_link")     # cờ "đã nạp bảng tag" của agv-loc / Agvtag; test trỏ chỗ khác
TAG_ACK_NAMES = ("agv-loc", "agv-tag")
TAG_ACK_TIMEOUT_S = 15.0
_TAG_BUSY = threading.Lock()
SIM_MODE = False
STATE = live_state.LiveState()          # trạng thái LIVE suy từ khung ESP tự phát
LISTENER = None                         # esp_listen.EspListener (CHỈ NGHE esp.sock)
PREDICTOR = tag_predict.TagPredictor()  # dự đoán tag (tái dùng localize.predict)
LIVE_HZ = 5.0                           # nhịp đẩy SSE / poll của trang
V4L2 = None                             # v4l2mon.V4l2Monitor của Agvtag (tạo trong main / test)
V4L2_NAP = None                         # file "đã nạp cấu hình camera" do Agvtag ghi; main() gắn khi chạy thật
CTL = None                              # ctl_watch.Deadman (Pha 2); None = điều khiển TẮT (--sim, test)
QUET = None                             # quet_tag.QuetTag (SCAN / TAGOK, 2.3.0); tạo trong start_ctl, test gắn bản giả
TAILNET = ipaddress.ip_network("100.64.0.0/10")
POSE_DIR = os.path.expanduser("~/agv_link")        # nơi localize ghi pose_last.json; start_ctl gắn theo esp.sock
NGUON_POSE = ("tay", "camera", "camera tham khảo", "ô", "đo thước")


ICONS_SVG = ""                          # sprite biểu tượng, nhúng thẳng vào trang (xem icons_svg())


def icons_svg():
    """Nội dung `static/icons.svg` – NHÚNG vào trang (không CDN, không thêm yêu cầu HTTP).

    Nhúng thay vì `<use href="/static/icons.svg#i-…">` vì: `currentColor` lấy đúng màu chữ của
    giao diện đang dùng, và `static/icons.js` đọc được `d` của từng path để vẽ trên canvas."""
    global ICONS_SVG
    if not ICONS_SVG:
        try:
            ICONS_SVG = (Path(__file__).resolve().parent / "static" / "icons.svg").read_text(encoding="utf-8")
        except OSError as e:
            print(f"Không đọc được static/icons.svg: {e}")
            ICONS_SVG = "<svg xmlns=\"http://www.w3.org/2000/svg\"></svg>"
    return ICONS_SVG


@app.route("/")
def index():
    return render_template("index.html", sim=SIM_MODE, icons=icons_svg(), ver=PHIEN_BAN_WEB,
                           o_toi_da=tuong_phong.O_TOI_DA)


@app.after_request
def _khong_cache(resp):
    """Mọi /api/ là trạng thái SỐNG: trình duyệt không được dùng lại bản cũ (10/12).

    Lỗi cũ: sau khi lưu / đổi bản đồ, trang đôi khi vẽ lại bằng bản đã nằm trong bộ nhớ đệm."""
    if request.path.startswith("/api/"):
        resp.headers["Cache-Control"] = "no-store"
    return resp


def _ma_room_esp():
    """Mã khung của phòng xe đang nạp ($EVT,ROOM), hoặc None."""
    r = STATE.room_now() if STATE is not None else None
    if r and r.get("ma"):
        return r["ma"]
    return None


@app.route("/api/maps")
def api_list_maps():
    return jsonify(map_store.list_maps(_ma_room_esp()))


@app.route("/api/map/<name>")
def api_load_map(name):
    data = map_store.load_map(name)
    if data is None:
        return jsonify({"error": "not found"}), 404
    return jsonify(data)


@app.route("/api/map", methods=["POST"])
def api_save_map():
    data = request.get_json()
    if not data:
        return jsonify({"error": "no data"}), 400
    filename = data.pop("_filename", None)
    path = map_store.save_map(data, filename)
    return jsonify({"ok": True, "path": path})


@app.route("/api/map/<name>", methods=["DELETE"])
def api_delete_map(name):
    ok = map_store.delete_map(name)
    return jsonify({"ok": ok})


@app.route("/api/map-dang-dung")
def api_map_dang_dung():
    return jsonify(map_store.dang_dung())


def _xe_dang_chay() -> bool:
    """Xe RUN, hoặc lộ trình / "Đi ngay" đang chạy (tạm dừng thì không tính)."""
    r = _route().snapshot() if CTL is not None else None
    sta = STATE.sta_now()
    return bool((r and r["chay"] and not r["tam_dung"]) or (sta["mode"] == "RUN" and (sta["age_s"] or 0) < 5))


@app.route("/api/map/<name>/dung", methods=["POST"])
def api_map_dung(name):
    """"Cập nhật map" (2.0.0): ghi tường / diện tích chạy (nếu có bản nháp), ghi room_* vào apriltag.yaml rồi đặt
    bản đồ này là bản đang dùng. Chỉ ghi file trên Pi, không gửi gì tới ESP."""
    body = request.get_json(silent=True) if request.is_json else None
    if not isinstance(body, dict):
        return _ctl_err("CAN_JSON", "can than JSON (Content-Type: application/json)", 415)
    return _dung_ban_do(name, body)


def _dung_ban_do(name, body):
    """Luồng "dùng bản đồ" DUY NHẤT ("Cập nhật map" và tự mở theo firmware)."""
    if _xe_dang_chay():
        return _ctl_err("DANG_CHAY", "Xe đang chạy", 409)
    m = map_store.load_map(name)
    if m is None:
        return _ctl_err("KHONG_CO", "không có bản đồ này", 404)
    sua = "tuong" in body or "khung" in body
    if sua and m.get("readonly"):
        return _ctl_err("CHI_DOC", "bản đồ chỉ đọc", 403)
    tuong = tuong_phong.check_walls(body["tuong"]) if "tuong" in body else m["tuong"]
    if tuong is None:
        return _ctl_err("SAI", "tường không hợp lệ (tự cắt / dưới 3 góc)", 400)
    khung = tuong_phong.check_khung(body["khung"] if "khung" in body else m["khung_chay"], tuong)
    if khung is None:
        return _ctl_err("SAI", "diện tích chạy phải là đa giác vuông liền khối, nằm trong tường, "
                        f"tối đa {tuong_phong.O_TOI_DA}×{tuong_phong.O_TOI_DA} ô", 400)
    if not _TAG_BUSY.acquire(blocking=False):
        return _ctl_err("BAN", "đang cập nhật bảng tag", 409)
    try:
        try:
            tag_table.set_room(TAG_CFG, tuong_phong.bbox(tuong), TAG_LOG)
        except (tag_table.TagError, OSError) as e:
            return _ctl_err("ROOM", f"không ghi được room_* vào apriltag.yaml: {e}", 409)
        if sua:
            map_store.save_room(name, tuong, khung)
        map_store.dat_dang_dung(name)
        XAC_NHAN.moi()                                      # đổi bản đồ: phải xác nhận phòng lại
    finally:
        _TAG_BUSY.release()
    return jsonify({"ok": True, "dang_dung": map_store.dang_dung()})


# ---------------------------------------------------------------- tự mở bản đồ khớp phòng firmware
_MA_CACHE = {}                           # tệp -> (mtime_ns, mục); đổi tệp thì đọc lại
_TU_MO_LOCK = threading.Lock()           # hai trình duyệt tải lại liên tiếp: chỉ đổi một lần


def _muc_ban_do(tep, path):
    """{file, name, ma, so_tag, modified} của một bản đồ đã lưu, hoặc None nếu đọc không được."""
    try:
        t = os.stat(path).st_mtime_ns
    except OSError:
        return None
    c = _MA_CACHE.get(path)
    if c and c[0] == t:
        return c[1]
    d = map_store.load_map(tep)
    muc = None if d is None else {"file": tep, "name": d.get("name", tep), "ma": xuat_phong.ma_khung(d["khung_chay"]),
                                  "so_tag": len(d.get("tags") or []), "modified": d.get("modified", "")}
    _MA_CACHE[path] = (t, muc)
    return muc


def _theo_phong():
    """Phòng trong xe (ROOM đã nghe) so với bản đồ đang dùng và các bản đồ đã lưu. CHỈ ĐỌC."""
    r = STATE.room_now() if STATE is not None else None
    if not (r and r.get("ma")):
        r = None
    dang = map_store.dang_dung()
    d = {"ok": True, "ma": r["ma"] if r else None, "ten_room": r["ten"] if r else None,
         "dang_dung": dang["file"], "ten_dang_dung": dang["name"],
         "ma_dung": xuat_phong.ma_khung(dang["khung"]), "xe_run": _xe_dang_chay(), "trung": []}
    if r:
        ds = (_muc_ban_do(m["file"], m["path"]) for m in map_store.list_maps())
        d["trung"] = [m for m in ds if m and m["ma"] == r["ma"]]
    return d


@app.route("/api/phong/ban-do")
def api_phong_ban_do():
    return jsonify(_theo_phong())


@app.route("/api/phong/tu-mo", methods=["POST"])
def api_phong_tu_mo():
    """Trang gọi sau khi tải: đổi bản đồ đang dùng CHỈ KHI đã nghe ROOM, bản đang dùng khác mã, đúng một bản đã
    lưu trùng mã, xe không chạy và tab gọi không có nháp. Không gửi gì tới ESP. `ly_do` = vì sao (không) đổi."""
    if not ctl_ip_ok(request.remote_addr):
        return _ctl_err("CAM_IP", "chi nhan tu 127.0.0.1 hoac Tailscale", 403)
    body = request.get_json(silent=True) if request.is_json else None
    if not isinstance(body, dict):
        return _ctl_err("CAN_JSON", "can than JSON (Content-Type: application/json)", 415)
    with _TU_MO_LOCK:
        d = _theo_phong()
        if not d["ma"]:
            d["ly_do"] = "CHUA_ROOM"
        elif d["ma"] == d["ma_dung"]:
            d["ly_do"] = "KHOP"
        elif d["xe_run"]:
            d["ly_do"] = "RUN"
        elif not d["trung"]:
            d["ly_do"] = "KHONG_CO"
        elif len(d["trung"]) > 1:
            d["ly_do"] = "NHIEU"
        elif body.get("nhap") is not False:
            d["ly_do"] = "NHAP"
        else:
            m = d["trung"][0]
            kq = _dung_ban_do(m["file"], {})
            if isinstance(kq, tuple):                        # (lỗi, mã HTTP)
                d.update(ly_do="LOI", info=kq[0].get_json().get("info", ""))
            else:
                d.update(ly_do="DOI", file=m["file"], name=m["name"], dang_dung=m["file"])
                log.warning("tự mở bản đồ %s theo firmware (mã %s)", m["file"], d["ma"])
                STATE.note_event(f"Đã tự mở bản đồ {m['name']} theo firmware (mã {d['ma']})")
    return jsonify(d)


@app.route("/api/map/clone", methods=["POST"])
def api_clone_map():
    """Nhân bản. Không truyền `name` thì máy chủ tự đặt "<tên> (bản sao 1)", "(bản sao 2)"…"""
    d = request.get_json() or {}
    path = map_store.clone_map(d.get("src", ""), d.get("name") or None)
    if not path:
        return jsonify({"error": "not found"}), 404
    ten = os.path.basename(path)
    return jsonify({"ok": True, "path": path, "file": ten,
                    "name": (map_store.load_map(ten) or {}).get("name", "")})


@app.route("/api/map/rename", methods=["POST"])
def api_rename_map():
    d = request.get_json()
    ok = map_store.rename_map(d.get("file", ""), d.get("name", ""))
    return jsonify({"ok": ok})


@app.route("/api/map/new", methods=["POST"])
def api_new_map():
    d = request.get_json()
    path = map_store.new_empty_map(
        d.get("name", "Bản đồ mới"),
        d.get("bounds", {"x_min_mm": -2000, "x_max_mm": 2000,
                          "y_min_mm": -2000, "y_max_mm": 2000})
    )
    return jsonify({"ok": True, "path": path})


# Chướng ngại (hình vẽ, 1.4.2): chỉ ghi file trên Pi, không gửi gì tới ESP. Từ 1.6.0 bộ lập đường đọc (hinh_chan).
_OB_LOCK = threading.Lock()


@app.route("/api/obstacles/<name>", methods=["GET", "POST"])
def api_obstacles(name):
    if map_store.load_map(name) is None:
        return jsonify({"ok": False, "ma_loi": "KHONG_CO"}), 404
    if request.method == "GET":
        return jsonify(dict(map_store.load_obstacles(name), ok=True))
    body = request.get_json(silent=True) if request.is_json else None
    hinh = map_store.check_shapes(body.get("hinh")) if isinstance(body, dict) else None
    if hinh is None:
        return jsonify({"ok": False, "ma_loi": "SAI"}), 400
    with _OB_LOCK:
        cu = map_store.load_obstacles(name)
        if body.get("ver") != cu["ver"]:                 # máy khác vừa sửa: không đè
            return jsonify(dict(cu, ok=False, ma_loi="CU")), 409
        map_store.save_obstacles(name, hinh, cu["ver"] + 1)
    return jsonify({"ok": True, "ver": cu["ver"] + 1})


# ---------------------------------------------------------------- vật cản tự phát hiện (mức A, 2.0.0)
# Chỉ ghi tệp chướng ngại của bản đồ ĐANG DÙNG; không gửi gì tới ESP. Chỉ bật khi chạy thật (start_ctl).
VAT = {"bat": False, "n": 0, "ban_do": "", "canh_key": None, "canh": ""}


def _o_moc():
    if CTL is None:
        return []
    r = _route()
    s = r.snapshot()
    return [(m["i"], m["j"]) for m in r.points()["diem"] + (s["diem"] if s["chay"] else [])]


def vat_can_tu_dong(d):
    """Thêm ô vật cản, rồi báo cho bộ tự né ô nào vừa chặn xe (hoặc vì sao không có ô)."""
    bao = {"o": None, "ly_do": "lỗi khi thêm ô vật cản"}
    try:
        return _vat_can(d, bao)
    finally:
        if CTL is not None:
            _route().bao_vat(d["why"], bao["o"], bao["ly_do"])


def _vat_can(d, bao):
    """`d` = {"why": "TOF"|"BUMP", "ben": {"L","R"}, "pose": (x, y, θ rad) | None, "loc", "tof_mm"} từ live_state."""
    nguon = "ToF" if d["why"] == "TOF" else "cản"
    if d["pose"] is None or d["loc"] == 0:
        bao["ly_do"] = "chưa có vị trí xe"
        STATE.note_event(f"Vật cản ({nguon}): KHÔNG thêm ô – chưa có vị trí xe", True)
        return None
    x, y, th = d["pose"]
    o, nhan = vat_tu_dong.o_va_nhan(d["why"], d["ben"], x, y, th, d.get("tof_mm"), lap_duong.doc_mat_tof())
    tof = d["why"] == "TOF"
    if tof:
        o = vat_tu_dong.kep(o, khung_dung())                       # ngoài lưới bản đồ: ô gần nhất trong lưới
    bao["o"] = o
    ten = map_store.dang_dung()["file"]
    with _OB_LOCK:
        try:
            hinh = hinh_chan(ten)
        except ValueError as e:
            bao["ly_do"] = str(e)
            STATE.note_event(f"Vật cản ({nhan}): KHÔNG thêm ô – {e}", True)
            return None
        why = vat_tu_dong.ly_do_khong_them(o, hinh, lap_duong.o_cua(x, y), _o_moc(), khung_dung(), tof)
        if why:
            bao["ly_do"] = "" if why == vat_tu_dong.DA_CO else why    # đã có hình ở đó: né được theo hình đó
            STATE.note_event(f"Vật cản ({nhan}): không thêm ô ({o[0]}, {o[1]}) – {why}")
            return None
        m = vat_tu_dong.hinh_moi(hinh, o, nhan, time.strftime("%H:%M"), time.time())
        map_store.save_obstacles(ten, hinh + [m], map_store.load_obstacles(ten)["ver"] + 1)
    bao["ly_do"] = ""
    VAT.update(n=VAT["n"] + 1, ban_do=ten, canh_key=None)
    STATE.note_event(f"Thêm ô vật cản ({o[0]}, {o[1]}) – {nhan} {m['gio']}", True)
    return m


def vat_info():
    """Cho trang: bộ đếm ô mới + cảnh báo "mốc không còn đường tới" (chỉ khi có ô tự động)."""
    ra = {"n": VAT["n"], "ban_do": VAT["ban_do"], "canh": ""}
    if not VAT["bat"] or CTL is None:
        return ra
    try:
        ten = map_store.dang_dung()["file"]
        moc = [(m["i"], m["j"]) for m in _route().points()["diem"]]
        p = STATE.route_now().get("pose")
        xe = lap_duong.o_cua(p[0], p[1]) if p else None
        key = (ten, map_store.load_obstacles(ten)["ver"], tuple(moc), xe)
        if key != VAT["canh_key"]:
            why, hinh = "", hinh_chan(ten)
            if moc and any(h.get("tu_dong") for h in hinh):
                bd = lap_duong.BanDoChan(hinh, *lap_duong.doc_cau_hinh(), khung=khung_dung())
                why = lap_duong.kiem_tuyen(bd, moc)[1]
                if not why and p:
                    why = lap_duong.ke_hoach(bd, p[0], p[1], moc[0])[2]
            VAT.update(canh_key=key, canh=f"Vật cản: {why}" if why else "")
        ra["canh"] = VAT["canh"]
    except (OSError, ValueError) as e:
        ra["canh"] = f"Không đọc được chướng ngại ({e})"
    return ra


@app.route("/api/firmware")
def api_firmware():
    """GIỚI HẠN FIRMWARE (config.h, qua maps/default.json) – để trang cảnh báo khi lớp
    "Diện tích chạy" bị sửa lệch. CHỈ ĐỌC: pi_map không bao giờ đổi giới hạn firmware."""
    d = map_store.load_map("default.json") or {}
    return jsonify({"bounds": d.get("bounds"), "room": d.get("room"),
                    "grid": {k: (d.get("grid") or {}).get(k)
                             for k in ("cell_mm", "margin_mm", "turn_clear_mm", "cells_x", "cells_y")},
                    "nguon": (d.get("source") or {}).get("config_h")})


@app.route("/api/loc-nguong")
def api_loc_nguong():
    """NGƯỠNG KHOẢNG CÁCH của dịch vụ định vị (apriltag.yaml qua navconfig) – để trang tô lớp hiển thị
    "Vùng định vị được". CHỈ ĐỌC: không mở camera, không gửi gì cho xe."""
    return jsonify(tag_predict.nguong_khoang_cach())


@app.route("/api/state")
def api_state():
    return jsonify(agv_state.get_lock_state())


def live_payload(trail_s=20.0, predict=True, ctl_allowed=False, mau=None):
    """Ảnh chụp LIVE: trạng thái từ khung ESP + tag dự đoán + số client của agv-link."""
    snap = STATE.snapshot(trail_s, link=LISTENER.link() if LISTENER else {}, mau=mau)
    status = agv_state.read_status()
    snap["agv_link"] = {"clients": status.get("clients"), "mode": status.get("mode"),
                        "state": status.get("state"), "phien": agv_state.read_phien()["state"]}
    pose = snap.get("pose")
    snap["tags_du_doan"] = (PREDICTOR.predict(pose["x_mm"], pose["y_mm"], pose["th_mrad"])
                            if predict and pose else None)
    snap["ctl"] = ctl_info(ctl_allowed)
    snap["vat"] = vat_info()
    snap["canh_vung"] = canh_vung(pose)
    snap["caution"] = _route().sat() if CTL is not None else None
    return snap


def canh_vung(pose):
    """Một dòng khi pose nằm ngoài vùng ESP cho chạy (khung firmware trừ lề); "" nếu trong vùng / không biết."""
    if not pose or pose.get("age_s", 99) > 5:
        return ""
    d = map_store.load_map("default.json") or {}
    if not d.get("bounds"):
        return ""
    return vi_tri_thuc.canh_ngoai_vung(pose["x_mm"], pose["y_mm"], d["bounds"],
                                       (d.get("grid") or {}).get("margin_mm", 200))


# ---------------------------------------------------------------- hàng POSE: camera, lượt đo thước cuối
def _odo_hien_tai():
    """(x_mm, y_mm, th_deg) odometry còn mới, hoặc None."""
    p = STATE.snapshot(0).get("pose")
    if not p or p.get("age_s", 99) > 5:
        return None
    return (p["x_mm"], p["y_mm"], math.degrees(p["th_mrad"] / 1000.0))


@app.route("/api/vitri")
def api_vitri():
    """Chỉ đọc: POSE camera mới nhất (≤ 5 s; không có thì pose THAM KHẢO từ tag bị loại, hoặc lý do), tường của bản đồ đang dùng, dòng đo thước cuối hôm nay."""
    wx, wy = vi_tri_thuc.place_log.goc_tuong(map_store.dang_dung()["tuong"])
    cam = vi_tri_thuc.camera_moi(POSE_DIR)
    tk, ly_do = (None, "") if cam else tham_khao.doc(POSE_DIR)
    return jsonify({"camera": cam, "tham_khao": tk, "cam_ly_do": ly_do, "tuong_x": wx, "tuong_y": wy,
                    "do_cuoi": vi_tri_thuc.do_cuoi(DATA_DIR)})


@app.route("/api/live")
def api_live():
    """Poll (dự phòng khi trình duyệt không dùng được SSE)."""
    allowed = ctl_ip_ok(request.remote_addr)
    return jsonify(dict(live_payload(request.args.get("trail_s", 20.0, type=float), ctl_allowed=allowed,
                                     mau=request.args.get("mau", type=int)),
                        quyen=QUYEN.xem(_tab_xem()[0] if allowed else "", allowed)))


@app.route("/api/live/cam")
def api_live_cam():
    """Nón tầm nhìn camera: extrinsic (hệ xe) + FOV, từ apriltag.yaml + file hiệu chuẩn."""
    return jsonify(PREDICTOR.camera())


@app.route("/api/live/thay")
def api_live_thay():
    """Tag camera thấy được nếu xe đứng ở pose ?x_mm=&y_mm=&th_deg= (pose đang nhập, chưa đặt). CHỈ TÍNH: không gửi gì tới xe."""
    p = [request.args.get(k, type=float) for k in ("x_mm", "y_mm", "th_deg")]
    if any(v is None or not math.isfinite(v) or abs(v) > 1e5 for v in p):
        return jsonify({"ok": False, "ma_loi": "THAM_SO"}), 400
    kq = PREDICTOR.predict_tai(*p)
    return jsonify({"ok": kq is not None, **(kq or {})})


class KetNoi(WSGIRequestHandler):
    """Gửi ngay từng sự kiện nhỏ: thuật toán Nagle giữ sự kiện `mau` lại chờ ACK của gói trước (tới 40 ms)."""
    disable_nagle_algorithm = True


@app.route("/api/live/stream")
def api_live_stream():
    """SSE: gói đầy đủ 5 Hz như /api/live, xen giữa là sự kiện `mau` chỉ chứa mẫu $ODO mới (~20 Hz lúc xe chạy, cho hình vẽ).
    Hai loại dùng chung số thứ tự mẫu `n` của tab này: mẫu nào đã đi theo loại này thì không đi theo loại kia."""
    trail_s = request.args.get("trail_s", 20.0, type=float)
    allowed = ctl_ip_ok(request.remote_addr)
    cid, trang = _tab_xem() if allowed else ("", "")
    mau = request.args.get("mau", type=int)

    def gen():
        n = mau                                     # mẫu $ODO tab NÀY đã nhận
        QUYEN.mo_sse(cid, trang)
        try:
            while True:
                d = live_payload(trail_s, ctl_allowed=allowed, mau=n)
                n = d["mau"]["n"]
                yield "data: " + json.dumps(dict(d,
                                                 quyen=QUYEN.xem(cid, allowed))) + "\n\n"
                han = time.monotonic() + 1.0 / LIVE_HZ
                while (con := han - time.monotonic()) > 0:
                    m = STATE.cho_mau(n, con)
                    if m:
                        n = m["n"]
                        yield "event: mau\ndata: " + json.dumps(m) + "\n\n"
        finally:                                    # trình duyệt ngắt: máy chủ đóng generator này
            QUYEN.dong_sse(cid, trang)

    return Response(gen(), mimetype="text/event-stream",
                    headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.route("/api/live/trail", methods=["DELETE"])
def api_live_clear_trail():
    """Nút "Xoá vệt" – chỉ xoá vệt trong RAM của trang, không gửi gì tới ESP."""
    STATE.clear_trail()
    return jsonify({"ok": True})


# ---------------------------------------------------------------- điều khiển xe (Pha 2, duyệt 2026-12-03)
# Đường ghi nằm trọn trong esp_ctl.py (TURN do lộ trình và nút "Xoay" gửi). Chỉ nhận từ 127.0.0.1 và dải Tailscale 100.64.0.0/10.
# Đòi thân JSON: trang web lạ mở trên máy trong tailnet không gửi được POST kiểu này sang đây.

def ctl_ip_ok(addr):
    if addr == "127.0.0.1":
        return True
    try:
        return ipaddress.ip_address(addr or "") in TAILNET
    except ValueError:
        return False


def phong_info(khung):
    """PHÒNG (bản 1.6.0): mã khung của bản đồ đang dùng, phòng ESP đang nạp, và lý do khoá chạy thật."""
    d = {"ma": xuat_phong.ma_khung(khung), "so_hinh": len(tuong_phong.hinh_cam(khung)),
         "obst_max": xuat_phong.OBST_MAX, "esp": None, "khop": None,
         "ten_goi_y": xuat_phong.slug(Path(map_store.dang_dung().get("file") or "phong").stem)}
    r = STATE.room_now() if STATE is not None else None
    if r:
        d["esp"] = r
        d["khop"] = r.get("ma") == d["ma"]
    d["chi_mo_phong"] = _route().chi_mo_phong(khung) if CTL is not None else ""
    return d


def _map_dung():
    """{file, name} của bản đồ đang dùng: trang đang xem bản khác thì cảnh báo và khoá lệnh chạy."""
    tep = tuong_phong.ten_dang_dung(map_store.USER_DIR)
    path = map_store.DEFAULT_MAP if tep in ("default", "default.json") else map_store.USER_DIR / tep
    muc = _muc_ban_do(tep, str(path))
    return {"file": tep, "name": muc["name"] if muc else tep}


def ctl_info(allowed):
    khung = khung_dung()
    o = sorted(tuong_phong.o_lap(khung))
    ii, jj = [c[0] for c in o], [c[1] for c in o]
    d = {"bat": CTL is not None, "duoc_phep": bool(allowed), "theo_doi": False, "canh_bao": None,
         "o": {"x0_mm": esp_ctl.X0_MM, "y0_mm": esp_ctl.Y0_MM, "cell_mm": esp_ctl.CELL_MM,
               "i": [min(ii), max(ii)], "j": [min(jj), max(jj)],          # khung BAO của các ô lập đường
               "o_lap": [list(c) for c in o],                             # tập ô lập đường (đa giác vuông)
               "chay_that": tuong_phong.la_khung_fw(khung)}}
    d["khung"] = khung
    d["phong"] = phong_info(khung)
    d["map_dung"] = _map_dung()
    d["cho_moc"] = cho_moc_info()
    d["quet_tag"] = quet_tag_bat()
    d["quet_r"] = quet_r_info()
    d["tu_ne"] = dict(map_store.load_ne(d["map_dung"]["file"]), min=tu_ne.CHO_MIN_S, max=tu_ne.CHO_MAX_S, md=tu_ne.CHO_MAC_DINH_S)
    # `khoa` = đang có lượt chạy, kể cả lúc PAUSE: web không đổi được tốc độ (terminal thì được)
    d["toc_do"] = dict(_route().toc_do() if CTL is not None else {"mm_s": None, "tran": ctl_lotrinh.V_XE_MAX_MD,
                       "tran_md": ctl_lotrinh.V_XE_MAX_MD, "ly": "", "khoa": True}, min=esp_ctl.V_MIN_MM_S, max=esp_ctl.V_MAX_MM_S, buoc=esp_ctl.V_BUOC)
    gt = STATE.route_now()["gt"] if CTL is not None else {}
    d["gia_toc"] = {"acc": gt.get("acc"), "dec": gt.get("dec"), "min": esp_ctl.GT_MIN, "max": esp_ctl.GT_MAX, "md": esp_ctl.GT_MD}
    d["thoat"] = thoat_info(khung)
    d["xoay_tay"] = xoay_tay_info(khung)
    d["giu"] = giu_info()
    d["lo_trinh"] = None
    if CTL is not None:
        d.update(CTL.snapshot())
        d["lo_trinh"] = _route().snapshot()
        d["tien_do"] = _route().tien_do_info()
        d["can_pose_vi"] = STATE.can_pose_vi()
        d["can_pose"] = bool(d["can_pose_vi"])
        if allowed:
            d["ds"] = _route().points()
    return d


# ---------------------------------------------------------------- "RA KHỎI BIÊN" (thử nghiệm, người dùng duyệt 2026-12-26)
THOAT = thoat_bien.Xem()
THOAT_VI = {"ROOM": "xe ngoài khung phòng – đẩy tay", "NARROW": "khe hẹp hoặc ngõ cụt – đẩy tay",
            "CLEAR": "xe không ở vùng sát biên", "WALL": "hướng mũi xe này không thoát được",
            "VAT": "có vật cản phía trước"}


def thoat_info(khung):
    """Xe đứng trong vùng sát biên thì quạt hướng + quãng để trang vẽ; None = không ở đó / không biết. KHÔNG gửi gì tới xe.
    Trang và /api/ctl/thoat cùng dùng kết luận này, mỗi lần gọi đều đọc lại vật cản của bản đồ đang dùng."""
    if CTL is None:
        return None
    s, sta = STATE.route_now(), STATE.sta_now()
    if s["pose"] is None or s["th_mrad"] is None or not s["loc"] or sta["mode"] not in ("IDLE", "DONE", "PAUSE") \
            or sta["age_s"] > ctl_watch.STA_FRESH_S or STATE._clock() - s["pose"][2] > 2.0:
        return None
    x, y = s["pose"][:2]
    loi, hinh, r = "", [], lap_duong.XE_BAN_KINH_MM
    try:
        hinh, r = hinh_dang_dung(), lap_duong.doc_cau_hinh()[0]
    except (OSError, ValueError, KeyError, TypeError):
        loi = "không đọc được vật cản của bản đồ"             # KHÔNG coi là không có vật cản
    d = THOAT.xem(khung, x, y, math.degrees(s["th_mrad"] / 1000.0), s["still_since"] is not None, hinh, r)
    if d["cho"] == thoat_bien.CLEAR:
        return None
    if loi:
        d.update(nhat=[], dam=[], tot=None, loi=loi)
        if d["di"] == thoat_bien.OK:
            d["di"] = thoat_bien.VAT
    tuoi = STATE.tuoi_pose()
    d.update(x_mm=round(x), y_mm=round(y), pose_s=None if tuoi is None else round(tuoi),
             khoa=_route().chi_mo_phong(khung) or _route().thoat_khoa())
    return d


# ---------------------------------------------------------------- NÚT "XOAY TẠI CHỖ" (thử nghiệm, người dùng yêu cầu 2026-12-29)
XOAY_TAY = xoay_tay.Xem()


def xoay_tay_info(khung):
    """Khoảng cách tới biên / vật cản và lý do vị trí này không quay được; None = điều khiển tắt. KHÔNG gửi gì tới xe.
    Trang và /api/ctl/xoay_tay cùng dùng kết luận này, mỗi lần gọi đều đọc lại vật cản của bản đồ đang dùng."""
    if CTL is None:
        return None
    s, cap = STATE.route_now(), STATE.cap("TURN_TAY")
    them = {"max_do": xoay_tay.max_do(cap, STATE.cap("TURN_MAX")), "rad_s": round(xoay_tay.rad_s(s["v_dat"], s["tay_w"]), 3),
            "quay": s["tay_w"] and dict(s["tay_w"], min=esp_ctl.QUAY_MIN, md=esp_ctl.QUAY_MD)}
    if s["pose"] is None or not s["loc"] or STATE._clock() - s["pose"][2] > ctl_lotrinh.POSE_MOI_S:
        return {"cach_mm": None, "vat_mm": None, "min_mm": xoay_tay.QUAY_MM if cap is None else cap, "tay": cap is not None,
                "ly": "chưa rõ vị trí xe", **them}
    try:
        hinh = hinh_dang_dung()
    except (OSError, ValueError, KeyError, TypeError):
        hinh = None
    return dict(XOAY_TAY.xem(khung, *s["pose"][:2], hinh, cap), **them)


# ---------------------------------------------------------------- NHẤN GIỮ ĐỂ LÁI TAY (thử nghiệm, người dùng yêu cầu 2026-12-30)
def _giu_cho_phep(cid, noi_tiep):
    """Vì sao chưa được bắt đầu một lần giữ. `noi_tiep` = vừa thả nút khác: $STA có thể còn RUN do chính lần giữ đó."""
    sta = STATE.sta_now()
    if CTL.khoa:
        return "KHOA", "web đang khoá – bấm Mở khoá"
    if STATE.cap("JOG") is None:
        return "FW_CU", f"cần firmware {giu_lai.BAN_CAN}"
    if not _giu().da_hoi:
        return "CHUA_HOI", "chưa xác nhận lái tay"
    if _route().active():
        return "LO_TRINH", "đang có lượt chạy"
    if sta["mode"] is None or sta["age_s"] > ctl_watch.STA_FRESH_S:
        return "STATE", "không rõ trạng thái xe"
    if sta["mode"] not in ("IDLE", "DONE") + (("RUN",) if noi_tiep else ()) or CTL.snapshot()["theo_doi"]:
        return "STATE", f"xe đang {sta['mode']}"
    return ("CHAN", why) if (why := _route().chi_mo_phong()) else ("", "")


def _giu():
    if getattr(CTL, "giu", None) is None:
        CTL.giu = giu_lai.GiuLai(CTL.client, _giu_cho_phep, con_quyen=lambda cid: QUYEN.giu(cid), ket_xe=STATE.jog_now, ghi=STATE.note_event)
    return CTL.giu


def giu_info():
    """Cho 4 nút lái tay: firmware hiểu chưa, còn phải hỏi lại không, đã có vị trí chưa, lần vừa rồi dừng vì sao."""
    if CTL is None:
        return None
    k = STATE.jog_now()
    return {"fw": STATE.cap("JOG") is not None, "hoi": not _giu().da_hoi, "dang": _giu().dang(), "pose": bool(STATE.route_now()["loc"]),
            "ket": k and dict(k, vi=giu_lai.VI.get(k["ket"], k["ket"])), "can": STATE.can_pose_vi() == "BUMP", "doi_pose": STATE.jog_doi_pose()}


TD_FILE = td_luu.TEP
CHO_FILE = None                                    # None = pi_map/cho_on_dinh.json (test gắn file tạm)


def cho_moc_info():
    lo, hi = cho_pose.khoang_t_max()
    try:
        v = cho_pose.doc_cau_hinh(CHO_FILE)["t_max_ms"]
    except (OSError, ValueError):
        v = None
    return {"t_max_ms": v, "min": lo, "max": hi, "da_chinh": cho_pose.da_chinh(CHO_FILE)}


def quet_tag_bat():
    """Công tắc "Quét tag khi dừng". File cấu hình hỏng → tắt (không tự xoay xe)."""
    try:
        return cho_pose.doc_cau_hinh(CHO_FILE)["quet_tag"]
    except (OSError, ValueError):
        return False


def quet_r():
    """Phạm vi quét tag (m). File cấu hình hỏng → mặc định (lúc đó công tắc đã tắt)."""
    try:
        return cho_pose.doc_cau_hinh(CHO_FILE)["quet_tag_r_m"]
    except (OSError, ValueError):
        return cho_pose.QUET_R_MAC_DINH


def quet_r_info():
    return {"r_m": quet_r(), "min": cho_pose.QUET_R_MIN, "max": cho_pose.QUET_R_MAX}


def khung_dung():
    """Diện tích chạy của bản đồ đang dùng (đồng thời đặt lại danh sách trắng ô của lớp GHI)."""
    k = tuong_phong.khung_dang_dung(map_store.USER_DIR)
    esp_ctl.set_room(tuong_phong.bao(k))
    return k


def _route():
    if CTL.route is None:
        CTL.route = ctl_lotrinh.LoTrinh(CTL, STATE, esp_ctl.cell_center)
        CTL.route.attach_area(khung_dung)
    return CTL.route


def hinh_chan(ban_do):
    """Hình chướng ngại của bản đồ, cho bộ lập đường. Tệp hỏng → lỗi (KHÔNG coi là không có chướng ngại)."""
    m = map_store.load_map(ban_do)
    if m is None:
        raise ValueError(f"không có bản đồ '{ban_do}'")
    d = map_store.load_obstacles(ban_do)
    if d["co_file"]:
        return d["hinh"]
    if map_store.co_tep_chuong_ngai(ban_do):
        raise ValueError(f"tệp chướng ngại của '{ban_do}' bị hỏng")
    hinh = map_store.check_shapes(m.get("shapes") or [])        # dữ liệu cũ: hình nằm trong tệp bản đồ
    if hinh is None:
        raise ValueError(f"hình trong bản đồ '{ban_do}' không đọc được")
    return hinh


_HINH = {"khoa": None, "hinh": []}                  # vật cản của bản đồ đang dùng, đọc lại khi tệp đổi


def _tep_hinh():
    """(tên bản đồ đang dùng, dấu nhận biết tệp vật cản | None = chưa có tệp)."""
    ten = lap_duong.tuong_phong.ten_dang_dung(map_store.USER_DIR)
    tep = map_store._obstacle_file(ten)
    try:
        st = tep.stat()
    except OSError:
        return ten, None
    return ten, (str(tep), st.st_mtime_ns, st.st_size, st.st_ino)


def hinh_dang_dung():
    """Mọi hình vật cản của bản đồ đang dùng (tự động + vẽ tay, cả hình ẩn). Tệp hỏng → lỗi như hinh_chan. Gọi được mỗi nhịp."""
    global _HINH
    ten, khoa = _tep_hinh()
    if khoa is None:
        return hinh_chan(ten)                       # dữ liệu cũ: hình nằm trong tệp bản đồ
    nho = _HINH
    if khoa != nho["khoa"]:
        nho = _HINH = {"khoa": khoa, "hinh": hinh_chan(ten)}     # thay cả cục: nhiều luồng cùng đọc
    return nho["hinh"]


def o_sat(x, y):
    """CAUTION: ô tự động sát tâm xe trên bản đồ đang dùng, hoặc None. Gọi mỗi nhịp canh (5 Hz)."""
    if _tep_hinh()[1] is None:
        return None                                 # chưa có tệp vật cản = chưa có ô tự động nào
    hinh = [h for h in hinh_dang_dung() if h.get("tu_dong")]
    r, le = lap_duong.doc_cau_hinh() if hinh else (0, 0)
    return lap_duong.o_sat(hinh, x, y, r + le + vat_tu_dong.NET_MM / 2)


def _ban_do(body):
    v = body.get("ban_do")
    return v if isinstance(v, str) and 0 < len(v) <= 80 else "default"


@app.route("/api/track")
def api_track():
    """Đường xe đã đi trong lượt lộ trình gần nhất (chỉ xem)."""
    if CTL is None:
        return jsonify({"lan": 0, "tu": 0, "diem": []})
    return jsonify(_route().vet(request.args.get("lan", 0, type=int), max(0, request.args.get("tu", 0, type=int))))


@app.route("/api/track", methods=["DELETE"])
def api_track_clear():
    """Nút "Xoá" của lớp "Quỹ đạo xe" – chỉ xoá đường đang giữ để vẽ, không gửi gì tới ESP, không xoá CSV."""
    if CTL is not None:
        _route().vet_xoa()
    return jsonify({"ok": True})


@app.route("/api/plan/<name>")
def api_plan(name):
    """Ô / cạnh bị chặn + đường dự kiến (chỉ xem)."""
    if CTL is not None:
        return jsonify(_route().xem_truoc(name))
    xem = ctl_lotrinh.LoTrinh(None, STATE, esp_ctl.cell_center)
    xem.attach_obstacles(hinh_chan)
    xem.attach_area(khung_dung)
    return jsonify(xem.xem_truoc(name))


def _ctl_err(ma_loi, info, code):
    return jsonify({"ok": False, "ma_loi": ma_loi, "info": info}), code


def ctl_route(fn):
    """Hàng rào chung của /api/ctl/*: IP → JSON → điều khiển đang bật."""
    @functools.wraps(fn)
    def wrap():
        if not ctl_ip_ok(request.remote_addr):
            return _ctl_err("CAM_IP", "chi nhan tu 127.0.0.1 hoac Tailscale", 403)
        body = request.get_json(silent=True) if request.is_json else None
        if not isinstance(body, dict):
            return _ctl_err("CAN_JSON", "can than JSON (Content-Type: application/json)", 415)
        if CTL is None:
            return _ctl_err("TAT", "dieu khien dang tat (gia lap hoac chua khoi tao)", 503)
        return _chay_lenh(fn, body)
    return wrap


# ---------------------------------------------------------------- QUYỀN ĐIỀU KHIỂN (2.7.0)
# Một thời điểm chỉ MỘT tab được ra lệnh / sửa. Kiểm ở ĐÂY cho MỌI yêu cầu ghi dưới /api/ (mặc định là cần quyền);
# chỉ các đường sau không cần. PAUSE / STOP: trình duyệt nào cũng bấm được. Terminal / Agvterm không đi qua web.
KHONG_CAN_QUYEN = ("/api/ctl/pause", "/api/ctl/stop", "/api/ctl/heartbeat", "/api/ctl/giu_tha")        # giu_tha: chỉ dừng lần giữ của chính tab đó
DAT_CHU = ("/api/ctl/thoat", "/api/ctl/xoay", "/api/ctl/xoay_tay", "/api/ctl/goto", "/api/ctl/tiep", "/api/ctl/route", "/api/quet/bat_dau", "/api/quet/tiep")


DOI_POSE = ("/api/ctl/goto", "/api/ctl/tiep", "/api/ctl/route")


def _ghi_quyen(cau, xau):
    log.warning("%s", cau)
    STATE.note_event(cau, xau)


def _chuyen_quyen(cid, tiep):
    if CTL is not None:
        _giu().huy("đổi người điều khiển")
        _giu().da_hoi = False
        _route().chuyen_chu(cid, quyen_lai.HAN_CAP_S if tiep else 0.0, tiep)


def _noi_xong_quyen(cid):
    """Trang của người vừa được cấp đã tải lại xong: tính là một lần liên lạc, rồi về luật mất nhịp thường."""
    if CTL is not None:
        _route().heartbeat(cid)
        CTL.heartbeat(cid)
        CTL.het_han_cap()


def _bo_quyen():
    if CTL is not None:
        CTL.het_han_cap()
        _giu().huy("người điều khiển đã nhả quyền")
        _route().ne_huy("người điều khiển đã nhả quyền")


QUYEN = quyen_lai.QuyenLai(ghi=_ghi_quyen, chuyen=_chuyen_quyen, noi_xong=_noi_xong_quyen, bo=_bo_quyen)


def _tab_xem():
    """(cid, trang) của tab mở luồng live (tham số trên đường dẫn)."""
    return request.args.get("cid", "")[:64], request.args.get("trang", "")[:32]


def _cid():
    """cid của yêu cầu ghi: trường `cid` trong thân JSON, không có thì đầu đề X-Agv-Cid (quyen_id.js gắn)."""
    body = request.get_json(silent=True) if request.is_json else None
    v = body.get("cid") if isinstance(body, dict) else None
    return str(v or request.headers.get("X-Agv-Cid") or "")[:64]


def _khong_quyen():
    n = QUYEN.xem()["nguoi_lai"]
    return jsonify({"ok": False, "ma_loi": "KHONG_CO_QUYEN", "da_gui": False, "nguoi_lai": n,
                    "info": f"{n['ten']} đang điều khiển, máy này chỉ xem" if n
                    else "chưa có quyền – bấm Yêu cầu điều khiển"}), 423


@app.before_request
def _can_quyen():
    p = request.path
    if (request.method in ("GET", "HEAD", "OPTIONS") or not p.startswith("/api/") or p in KHONG_CAN_QUYEN
            or p.startswith("/api/quyen/")):
        return None
    if not ctl_ip_ok(request.remote_addr):
        return _ctl_err("CAM_IP", "chi nhan tu 127.0.0.1 hoac Tailscale", 403)
    return None if QUYEN.giu(_cid()) else _khong_quyen()


def _chay_lenh(fn, body):
    """Chạy một API điều khiển. Lệnh đặt chủ cho xe thì không được xen với việc chuyển quyền."""
    cid = _cid()
    if request.path not in DAT_CHU:
        return fn(body, cid)
    if CTL is not None and _giu().dang():
        return _ctl_err("DANG_GIU", "đang nhấn giữ lái tay", 409)
    if CTL is not None and request.path in DOI_POSE and STATE.jog_doi_pose():
        return _ctl_err("CAN_POSE", "cần POSE trước: xe chạm cản hoặc kẹt bánh", 409)
    with QUYEN.lenh(cid) as con:
        return fn(body, cid) if con else _khong_quyen()


def quyen_route(fn):
    """Hàng rào của /api/quyen/*: IP → JSON → có cid."""
    @functools.wraps(fn)
    def wrap():
        if not ctl_ip_ok(request.remote_addr):
            return _ctl_err("CAM_IP", "chi nhan tu 127.0.0.1 hoac Tailscale", 403)
        body = request.get_json(silent=True) if request.is_json else None
        if not isinstance(body, dict):
            return _ctl_err("CAN_JSON", "can than JSON (Content-Type: application/json)", 415)
        cid = _cid()
        if not cid:
            return _ctl_err("RANGE", "thieu cid", 400)
        return fn(body, cid, str(body.get("trang") or "")[:32])
    return wrap


def _quyen_reply(cid, **kw):
    return jsonify(dict({"ok": True}, quyen=QUYEN.xem(cid), **kw))


@app.route("/api/quyen/xin", methods=["POST"])
@quyen_route
def api_quyen_xin(body, cid, trang):
    kq = QUYEN.xin(cid, body.get("ten"), request.remote_addr, trang)
    if kq == "day":
        return _ctl_err("DAY", "quá nhiều yêu cầu đang chờ", 429)
    return _quyen_reply(cid, ket_qua=kq)


@app.route("/api/quyen/thoi", methods=["POST"])
@quyen_route
def api_quyen_thoi(body, cid, trang):
    QUYEN.thoi_xin(cid)
    return _quyen_reply(cid)


@app.route("/api/quyen/tra_loi", methods=["POST"])
@quyen_route
def api_quyen_tra_loi(body, cid, trang):
    """Người đang giữ quyền cấp (`cap` = true) hoặc từ chối yêu cầu `id`."""
    loi = QUYEN.tra_loi(cid, body.get("id"), body.get("cap") is True)
    if loi == "KHONG_CO_QUYEN":
        return _khong_quyen()
    if loi:
        return _ctl_err(loi, "yêu cầu này không còn", 409)
    return _quyen_reply(cid)


@app.route("/api/quyen/nha", methods=["POST"])
@quyen_route
def api_quyen_nha(body, cid, trang):
    return _quyen_reply(cid) if QUYEN.nha(cid) else _khong_quyen()


@app.route("/api/quyen/ten", methods=["POST"])
@quyen_route
def api_quyen_ten(body, cid, trang):
    QUYEN.dat_ten(cid, body.get("ten"), request.remote_addr)
    return _quyen_reply(cid)


@app.route("/api/quyen/roi", methods=["POST"])
@quyen_route
def api_quyen_roi(body, cid, trang):
    """Trang đang đóng (sendBeacon). Tính là lần liên lạc cuối: xe đang RUN thì PAUSE sau 3 s kể từ đây."""
    giu = QUYEN.giu(cid)
    QUYEN.roi(cid, trang)               # TRƯỚC nhịp cuối: hết ân hạn (người chờ nhận quyền) không muộn hơn hạn PAUSE
    if giu and CTL is not None:
        _route().heartbeat(cid)
        CTL.heartbeat(cid)
    return jsonify({"ok": True})


@app.route("/api/quyen/ep", methods=["POST"])
def api_quyen_ep():
    """Ép nhả quyền: CHỈ từ chính máy Pi (127.0.0.1). Có người chờ thì họ nhận như khi nhả tay. Không gửi gì tới xe."""
    if request.remote_addr != "127.0.0.1":
        return _ctl_err("CAM_IP", "chi nhan tu 127.0.0.1", 403)
    if not request.is_json:
        return _ctl_err("CAN_JSON", "can than JSON (Content-Type: application/json)", 415)
    return jsonify({"ok": True, "da_nha": QUYEN.ep_nha()})


# ---------------------------------------------------------------- SCAN / TAGOK (2.3.0)
# Đang SCAN: máy chủ trả 409 cho mọi yêu cầu GHI trừ các đường sau (PAUSE / GO / STOP / TAGOK / nhịp sống / xem).
SCAN_CHO_PHEP = ("/api/quyen/", "/api/quet/", "/api/ctl/pause", "/api/ctl/stop", "/api/ctl/heartbeat", "/api/live/trail", "/api/track")
# CHẾ ĐỘ QUÉT (2.4.2, chưa chạy SCAN): chỉ mục "Lộ trình dò tag" + STOP (dừng khẩn) + nhịp sống + xem.
# 2.4.3: thêm /api/ctl/unlock – nút Mở khoá phải bấm được ngay trong chế độ quét, nếu không thì
# điều kiện "Web đang khoá lệnh chạy" không bao giờ gỡ được và nút "Xác nhận SCAN" không bao giờ hiện.
CHEDO_CHO_PHEP = ("/api/quyen/", "/api/quet/", "/api/ctl/stop", "/api/ctl/unlock", "/api/ctl/heartbeat",
                  "/api/live/trail", "/api/track")
CHEDO_LY_DO = "Đang ở chế độ quét – bấm TAGOK hoặc Thoát quét"
# Firmware QUÉT còn trên xe (không ở SCAN): chặn các đường chạy lộ trình thường.
SCAN_CHAN_FW = ("/api/ctl/giu", "/api/ctl/thoat", "/api/ctl/xoay", "/api/ctl/xoay_tay", "/api/ctl/goto", "/api/ctl/tiep", "/api/ctl/route")


@app.before_request
def _khoa_dang_scan():
    if QUET is None or request.method in ("GET", "HEAD", "OPTIONS"):
        return None
    p = request.path
    if QUET.dang_quet():
        if not p.startswith(SCAN_CHO_PHEP):
            return _ctl_err("DANG_SCAN", "Đang SCAN", 409)
    elif QUET.che_do_quet():
        if not p.startswith(CHEDO_CHO_PHEP):
            return _ctl_err("CHE_DO_QUET", CHEDO_LY_DO, 409)
    elif p in SCAN_CHAN_FW:
        ly = QUET.chan_lo_trinh()
        if ly:
            return jsonify({"ok": False, "ma_loi": "FW_QUET", "info": ly, "da_gui": False,
                            "nap_lai": QUET.nap_lai()}), 409
    return None


def _quet_ban_do():
    d = map_store.dang_dung()
    return {"file": d["file"], "name": d["name"], "khung": d["khung"], "tuong": d["tuong"]}


def _quet_route(fn):
    """Hàng rào chung của /api/quet/* (ghi): IP + JSON + QuetLoi -> JSON có mã lỗi."""
    @functools.wraps(fn)
    def wrap():
        if not ctl_ip_ok(request.remote_addr):
            return _ctl_err("CAM_IP", "chi nhan tu 127.0.0.1 hoac Tailscale", 403)
        body = request.get_json(silent=True) if request.is_json else None
        if not isinstance(body, dict):
            return _ctl_err("CAN_JSON", "can than JSON (Content-Type: application/json)", 415)
        if QUET is None:
            return _ctl_err("TAT", "SCAN chua khoi tao", 503)
        try:
            kq = _chay_lenh(fn, body)
            return kq if isinstance(kq, tuple) else jsonify({"ok": True, **kq})
        except quet_tag.QuetLoi as e:
            return jsonify({"ok": False, "ma_loi": e.ma_loi, "info": e.info, **e.them}), e.code
    return wrap


@app.route("/api/quet")
def api_quet():
    if QUET is None:
        return jsonify({"ok": False, "ma_loi": "TAT", "info": "SCAN chua khoi tao"}), 503
    return jsonify({"ok": True, **QUET.trang_thai()})


@app.route("/api/quet/che_do", methods=["POST"])
@_quet_route
def api_quet_che_do(body, cid):
    """Vào / ra CHẾ ĐỘ QUÉT (2.4.2). Trạng thái ở máy chủ nên tải lại trang / nhiều tab vẫn đúng."""
    return QUET.dat_che_do(body.get("bat") is True)


@app.route("/api/quet/xem_truoc", methods=["POST"])
@_quet_route
def api_quet_xem_truoc(body, cid):
    return QUET.xem_truoc(body.get("ke_hoach"), bool(body.get("nhap")), body.get("o_canh"))


@app.route("/api/quet/xac_nhan", methods=["POST"])
@_quet_route
def api_quet_xac_nhan(body, cid):
    r = QUET.xac_nhan(body.get("ke_hoach"), bool(body.get("nhap")), body.get("tick") is True, body.get("ten_phong"),
                      ghi_de=body.get("ghi_de") is True)
    r.pop("ok", None)
    return r


@app.route("/api/quet/bat_dau", methods=["POST"])
@_quet_route
def api_quet_bat_dau(body, cid):
    r = QUET.bat_dau(cid)
    r.pop("ok", None)
    return r


@app.route("/api/quet/tiep", methods=["POST"])
@_quet_route
def api_quet_tiep(body, cid):
    """Chạy tiếp sau PAUSE: gửi GO (firmware quét chuyển cho máy trạng thái quét). Chỉ khi đang SCAN."""
    if not QUET.dang_quet():
        raise quet_tag.QuetLoi("KHONG_SCAN", "Không có phiên SCAN đang mở.", 409)
    res = CTL.execute("GO", cid)
    return {"ok_xe": res["ok"], "ma_loi": res["ma_loi"], "da_gui": res["da_gui"]}


@app.route("/api/quet/tagok", methods=["POST"])
@_quet_route
def api_quet_tagok(body, cid):
    return {"ket_qua": QUET.tagok(body.get("da_doi") or [], body.get("force") is True,
                                  neo=body.get("neo") or [])}


@app.route("/api/quet/phan_tich", methods=["POST"])
@_quet_route
def api_quet_phan_tich(body, cid):
    csv = body.get("csv")
    if not isinstance(csv, str):
        raise quet_tag.QuetLoi("SAI", "thieu csv", 400)
    kq = QUET.phan_tich(csv, body.get("da_doi") or [], body.get("neo") or [])
    kq["nap_lai"] = QUET.nap_lai()
    QUET.ket_qua = kq
    return {"ket_qua": kq}


@app.route("/api/quet/csv")
def api_quet_csv():
    if not ctl_ip_ok(request.remote_addr) or QUET is None:
        return _ctl_err("CAM_IP", "chi nhan tu 127.0.0.1 hoac Tailscale", 403)
    try:
        p = QUET._csv_hop_le(request.args.get("f", ""))
    except quet_tag.QuetLoi as e:
        return _ctl_err(e.ma_loi, e.info, e.code)
    if not p.exists():
        return _ctl_err("KHONG_CO", "chưa có dòng nào được ghi", 404)
    return Response(p.read_bytes(), mimetype="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="%s"' % p.name})


# ---------------------------------------------------------------- người xác nhận trước lệnh chạy
XAC_NHAN = xac_nhan.PhienXacNhan()


def _xac_nhan_hoi(body):
    """(mã phiên, đã xác nhận?, nội dung cho hộp hỏi)."""
    dang = map_store.dang_dung()
    ma, lan = STATE.room_ma()
    phien, da = XAC_NHAN.xem((ma, lan, dang["file"], xuat_phong.ma_khung(dang["khung"])))
    r = STATE.room_now()
    m = map_store.load_map(dang["file"])
    tags = None if m is None else m.get("tags") or []       # số tag lấy từ TỆP BẢN ĐỒ (như hộp chọn bản đồ)
    n_yaml = None                                           # chỉ báo khi apriltag.yaml khác tệp bản đồ
    try:
        yml = tag_table.table(TAG_CFG)["tags"]
        if tags is not None and sorted(int(t["id"]) for t in yml) != sorted(int(t["id"]) for t in tags):
            n_yaml = len(yml)
    except Exception:                                       # noqa: BLE001 – yaml hỏng: vẫn hỏi được
        pass
    return phien, da, {"phien": phien, "ten_room": r["ten"] if r else None, "ma": ma,
                       "n_tag": None if tags is None else len(tags), "n_tag_yaml": n_yaml, "ten_map": dang["name"]}


def _chua_xac_nhan(body):
    """Câu trả lời từ chối nếu phiên này chưa xác nhận phòng, ngược lại None. CHỈ cho lệnh CHẠY (GOTO, GO, lộ
    trình; kể cả nút "Xoay") – PAUSE / STOP không bao giờ gọi hàm này. Web đang khoá thì để luật khoá lo."""
    if CTL.khoa:
        return None
    _, da, xn = _xac_nhan_hoi(body)
    if da:
        return None
    return jsonify({"ok": False, "ma_loi": "CHUA_XN", "info": "chưa xác nhận xe đang ở đúng phòng", "da_gui": False,
                    "xn": xn}), 409


@app.route("/api/ctl/xac_nhan", methods=["POST"])
@ctl_route
def api_ctl_xac_nhan(body, cid):
    """Người dùng bấm "Xác nhận" trên hộp hỏi. Không gửi gì tới ESP."""
    _, _, xn = _xac_nhan_hoi(body)
    if not XAC_NHAN.xac_nhan(body.get("phien")):
        return jsonify({"ok": False, "ma_loi": "CU", "info": "phòng hoặc bản đồ vừa đổi – bấm chạy lại",
                        "xn": xn}), 409
    STATE.note_event(f"Xác nhận phòng: bản đồ {xn['ten_map']}, mã trong xe {xn['ma'] or '(xe chưa báo)'}")
    return jsonify({"ok": True})


@app.route("/api/ctl/goto", methods=["POST"])
@ctl_route
def api_ctl_goto(body, cid):
    why = _route().chi_mo_phong()
    if why:
        return _ctl_err("CHAN", why, 409)
    xy = esp_ctl.cell_center(body.get("i"), body.get("j"))
    if xy is None:
        return _ctl_err("RANGE", "o ngoai vung lap duong duoc (i 1..9, j 1..6)", 400)
    chan = _chua_xac_nhan(body)
    if chan:
        return chan
    res = dict(_route().di_ngay(cid, body.get("i"), body.get("j"), _ban_do(body)))
    snap = _route().snapshot()
    if snap["ngay"] and snap["chay"]:
        res["lo_trinh"] = snap
    return jsonify(res)


@app.route("/api/ctl/xoay", methods=["POST"])
@ctl_route
def api_ctl_xoay(body, cid):
    """Nút "Xoay" ở danh sách mốc: quay tại chỗ NGAY `goc` độ (TURN). Cùng hàng rào với "Đi ngay"; lỗi góc thì 400."""
    why = _route().chi_mo_phong()
    if why:
        return _ctl_err("CHAN", why, 409)
    goc = body.get("goc")
    if type(goc) is not int or not goc or abs(goc) > ctl_lotrinh.XOAY_MAX:
        return _ctl_err("RANGE", "góc phải là số nguyên khác 0, từ -180 đến 180", 400)
    return _chua_xac_nhan(body) or jsonify(_route().xoay_ngay(cid, goc))


@app.route("/api/ctl/xoay_tay", methods=["POST"])
@ctl_route
def api_ctl_xoay_tay(body, cid):
    """Nút "Xoay tại chỗ" (thử nghiệm): như /api/ctl/xoay, thêm kiểm biên / vật cản tại đây và cờ TAY nếu firmware hiểu."""
    khung = khung_dung()
    why = _route().chi_mo_phong(khung)
    if why:
        return _ctl_err("CHAN", why, 409)
    goc = body.get("goc")
    d = xoay_tay_info(khung)
    if type(goc) is not int or not goc or abs(goc) > d["max_do"]:
        cu = f" (firmware cũ, quá 180° cần bản {xoay_tay.BAN_VONG})" if d["max_do"] < xoay_tay.MAX_DO else ""
        return _ctl_err("RANGE", f"góc phải là số nguyên khác 0, từ -{d['max_do']} đến {d['max_do']}{cu}", 400)
    if d["ly"]:
        return _ctl_err("CHAN", d["ly"], 409)
    return _chua_xac_nhan(body) or jsonify(_route().xoay_ngay(cid, goc, tay=d["tay"], toi_da=d["max_do"]))


def _so(v, lo, hi):
    return type(v) is int and lo <= v <= hi


@app.route("/api/ctl/giu", methods=["POST"])
@ctl_route
def api_ctl_giu(body, cid):
    """Một nhịp của lần nhấn giữ: `lan` (mã, chỉ tăng), `n` (số thứ tự), `huong` F | B | L | R. Xem giu_lai.py."""
    lan, n, huong = body.get("lan"), body.get("n"), body.get("huong")
    if not _so(lan, 1, 2 ** 53) or not _so(n, 1, 10 ** 6) or huong not in giu_lai.HUONG:
        return _ctl_err("RANGE", "nhịp không hợp lệ", 400)
    if _giu().moi(cid, lan):
        chan = _chua_xac_nhan(body)
        if chan:
            return chan
    return jsonify(_giu().nhip(cid, lan, n, huong))


@app.route("/api/ctl/giu_tha", methods=["POST"])
@ctl_route
def api_ctl_giu_tha(body, cid):
    """Thả nút: giảm tốc rồi dừng. Không cần quyền, chỉ dừng được lần giữ của chính tab này."""
    lan = body.get("lan")
    if not _so(lan, 1, 2 ** 53):
        return _ctl_err("RANGE", "thiếu mã lần giữ", 400)
    return jsonify(_giu().tha(cid, lan))


@app.route("/api/ctl/giu_hoi", methods=["POST"])
@ctl_route
def api_ctl_giu_hoi(body, cid):
    """Người dùng bấm "Đã hiểu" ở hộp hỏi đầu tiên sau khi mở khoá. Không gửi gì tới xe."""
    if body.get("xac_nhan") is not True:
        return _ctl_err("CHUA_HOI", "chưa xác nhận", 400)
    if CTL.khoa:
        return _ctl_err("KHOA", "web đang khoá – bấm Mở khoá", 409)
    chan = _chua_xac_nhan(body)
    if chan:
        return chan
    _giu().da_hoi = True
    return jsonify({"ok": True})


@app.route("/api/ctl/thoat", methods=["POST"])
@ctl_route
def api_ctl_thoat(body, cid):
    """Nút "Ra khỏi biên": gửi EXIT. Đòi `xac_nhan` = true (hộp hỏi của trang). ESP tự kiểm lại hướng và quãng."""
    if body.get("xac_nhan") is not True:
        return _ctl_err("CHUA_HOI", "chưa xác nhận vị trí xe", 400)
    d = thoat_info(khung_dung())
    if d is None:
        return _ctl_err("CLEAR", "xe không ở vùng sát biên, đang chạy, hoặc chưa rõ vị trí", 409)
    if d["khoa"] or d["di"] != thoat_bien.OK:
        return _ctl_err("CHAN", d["khoa"] or d.get("loi") or THOAT_VI[d["di"]], 409)
    chan = _chua_xac_nhan(body)
    if chan:
        return chan
    return jsonify(_route().thoat(cid))


@app.route("/api/ctl/pose", methods=["POST"])
@ctl_route
def api_ctl_pose(body, cid):
    """Đặt pose tay: gửi dòng chữ `pose x y th` như Agvterm. Chỉ DONE / IDLE / PAUSE."""
    x, y, th = body.get("x_mm"), body.get("y_mm"), body.get("th_deg")
    nguon = body.get("nguon")
    k = khung_dung()                                   # trước pose_line: giới hạn số theo phòng đang dùng
    if nguon not in NGUON_POSE or esp_ctl.pose_line(x, y, th) is None:
        return _ctl_err("RANGE", "x, y (mm, số nguyên) / θ (−180…180) không hợp lệ", 400)
    if not tuong_phong.trong_khung(k, x, y):
        b = tuong_phong.bao(k)
        return _ctl_err("RANGE", "ngoài diện tích chạy (khung bao x %d…%d, y %d…%d mm)" % (
            b["x_min_mm"], b["x_max_mm"], b["y_min_mm"], b["y_max_mm"]), 400)
    cu = _odo_hien_tai()
    res = dict(_route().dat_pose(x, y, th))
    truoc = "(%d, %d, %.1f°)" % cu if cu else "(không rõ)"
    STATE.note_event(f"Đặt pose {truoc} → ({x}, {y}, {th:g}°), nguồn {nguon}: "
                     + ("OK" if res["ok"] else f"LỖI {res['ma_loi']}"), not res["ok"])
    return jsonify(res)


@app.route("/api/ctl/toc_do", methods=["POST"])
@ctl_route
def api_ctl_toc_do(body, cid):
    """Đổi tốc độ chạy: gửi dòng chữ `v <mm/s>` như Agvterm. Chỉ khi không có lượt chạy (RUN / PAUSE → 409).
    Quá trần `vmax` của xe: đòi `nang_tran` = true (trang đã hỏi lại), gửi `vmax` trước. `ve_200` = true: `vmax def` rồi `v 200`."""
    v, ve = body.get("mm_s"), body.get("ve_200") is True
    if ve:
        v = ctl_lotrinh.V_XE_MAX_MD
    elif esp_ctl.v_line(v) is None:
        return _ctl_err("RANGE", f"tốc độ phải là bội 10, từ {esp_ctl.V_MIN_MM_S} đến {esp_ctl.V_MAX_MM_S} mm/s", 400)
    cu = STATE.route_now()["v_dat"]
    res = _route().ve_200() if ve else _route().dat_v(v, body.get("nang_tran") is True)
    if not res["ok"]:
        STATE.note_event(f"Tốc độ: KHÔNG đổi sang {v} mm/s – {res['info']}", True)
        return jsonify(res), 409 if res["ma_loi"] in ("LO_TRINH", "STATE", "QUA_TRAN") else 200
    STATE.note_event("Tốc độ: %s → %d mm/s (web)%s%s" % ("?" if cu is None else "%.0f" % cu, res["mm_s"],
                     "" if res["mm_s"] == v else f", xe kẹp từ {v}", f", trần xe nay {res['tran']} mm/s" if "tran" in res else ""))
    return jsonify(res)


@app.route("/api/ctl/gia_toc", methods=["POST"])
@ctl_route
def api_ctl_gia_toc(body, cid):
    """Đổi gia tốc / giảm tốc: dòng chữ `acc <n>` / `dec <n>`, `mac_dinh` = true: `acc def` / `dec def`. Cùng luật khoá với ô Tốc độ."""
    ten, so = body.get("ten"), body.get("so")
    if body.get("mac_dinh") is True:
        so = None
    elif so is None:
        ten = None                                     # thiếu số: không được hiểu thành "về mặc định"
    if esp_ctl.gia_toc_line(ten, so) is None:
        return _ctl_err("RANGE", f"acc / dec phải là số nguyên từ {esp_ctl.GT_MIN} đến {esp_ctl.GT_MAX} mm/s²", 400)
    res = _route().dat_gia_toc(ten, so)
    STATE.note_event(f"{ten}: " + (f"{res['so']} mm/s² (web)" + ("" if res["luu"] else ", xe KHÔNG lưu được vào Flash") if res["ok"]
                                   else f"KHÔNG đổi – {res['info']}"), not (res["ok"] and res["luu"]))
    return jsonify(res), 409 if res["ma_loi"] in ("LO_TRINH", "STATE") else 200


@app.route("/api/ctl/toc_do_quay", methods=["POST"])
@ctl_route
def api_ctl_toc_do_quay(body, cid):
    """Tốc độ quay của RIÊNG nút "Xoay tại chỗ": dòng chữ `wtay <°/s>`, `mac_dinh` = true: `wtay def`. Cùng luật khoá với ô Tốc độ."""
    md, so = body.get("mac_dinh") is True, body.get("do_s")
    if not md and (so is None or esp_ctl.quay_line(so) is None):
        return _ctl_err("RANGE", f"tốc độ quay phải là số nguyên từ {esp_ctl.QUAY_MIN} đến {esp_ctl.QUAY_MAX} °/s", 400)
    res = _route().dat_quay(None if md else so)
    STATE.note_event("Tốc độ quay: " + (f"{res['so']} °/s (web), chạy thật {res['that']:.0f}" if res["ok"] else f"KHÔNG đổi – {res['info']}"), not res["ok"])
    return jsonify(res), {"LO_TRINH": 409, "STATE": 409, "UNK": 409, "RANGE": 400}.get(res["ma_loi"], 200)


@app.route("/api/ctl/cho_moc", methods=["POST"])
@ctl_route
def api_ctl_cho_moc(body, cid):
    """Đổi thời gian chờ hiệu chỉnh pose ở mốc (file .local trên Pi, không gửi gì tới ESP). Hiệu lực từ lượt chạy sau."""
    sta = CTL.state.sta_now()
    ms = body.get("t_max_ms")

    def tu_choi(ma, info, code=409):
        STATE.note_event(f"Chờ ở mốc: KHÔNG đổi – {info}", True)
        return _ctl_err(ma, info, code)
    if CTL.khoa:
        return tu_choi("KHOA", "web đang khoá")
    if sta["mode"] is None or sta["age_s"] > ctl_watch.STA_FRESH_S:
        return tu_choi("STATE", "không rõ trạng thái xe")
    if sta["mode"] == "RUN":
        return tu_choi("STATE", "xe đang RUN")
    cu = cho_moc_info()["t_max_ms"]
    try:
        if body.get("mac_dinh") is True:
            cho_pose.ve_mac_dinh(CHO_FILE)
            ms = cho_moc_info()["t_max_ms"]
        else:
            cho_pose.dat_t_max(ms, CHO_FILE)
    except ValueError as e:
        return tu_choi("RANGE", str(e), 400)
    except OSError as e:
        return tu_choi("LOI_DIA", str(e), 500)
    STATE.note_event(f"Chờ ở mốc: {cu} → {ms} ms (từ lượt chạy sau)")
    return jsonify({"ok": True, "t_max_ms": ms})


@app.route("/api/ctl/quet_tag", methods=["POST"])
@ctl_route
def api_ctl_quet_tag(body, cid):
    """Bật / tắt quét tag khi dừng (``bat``), đặt phạm vi quét (``r_m``; ``mac_dinh``: về 1.0) – file .local trên Pi, không gửi gì tới ESP). Khoá khi lộ trình đang chạy."""
    def tu_choi(ma, info, code=409):
        STATE.note_event(f"Quét tag khi dừng: KHÔNG đổi – {info}", True)
        return _ctl_err(ma, info, code)
    if _route().active():
        return tu_choi("LO_TRINH", "đang có lộ trình chạy")
    try:
        if body.get("mac_dinh") is True:
            cho_pose.dat_quet_r(None, CHO_FILE)
        elif "r_m" in body:
            if body["r_m"] is None:
                raise ValueError("quet_tag_r_m phải là số")
            cho_pose.dat_quet_r(body["r_m"], CHO_FILE)
        else:
            cho_pose.dat_quet(body.get("bat"), CHO_FILE)
    except ValueError as e:
        return tu_choi("RANGE", str(e), 400)
    except OSError as e:
        return tu_choi("LOI_DIA", str(e), 500)
    bat, r_m = quet_tag_bat(), quet_r()
    STATE.note_event("Quét tag khi dừng: " + ("BẬT" if bat else "TẮT") + f", phạm vi {r_m:.1f} m")
    return jsonify({"ok": True, "quet_tag": bat, "r_m": r_m})


@app.route("/api/ctl/tu_ne", methods=["POST"])
@ctl_route
def api_ctl_tu_ne(body, cid):
    """Ô tick "Tự né" (``bat``) và "Chờ (s)" (``cho_s``) của bản đồ ĐANG DÙNG; đổi được cả khi xe chạy. Chỉ ghi file trên
    Pi. Bỏ tick → huỷ đếm ngược ngay; ``cho_s`` có hiệu lực từ lần dừng kế."""
    ten = map_store.dang_dung()["file"]
    cfg = map_store.load_ne(ten)
    try:
        if "bat" in body:
            if type(body["bat"]) is not bool:
                raise ValueError("bat phải là true / false")
            cfg["bat"] = body["bat"]
        if "cho_s" in body:
            cfg["cho_s"] = tu_ne.kiem_cho(body["cho_s"])
    except ValueError as e:
        return _ctl_err("RANGE", str(e), 400)
    if not cfg["bat"]:
        _route().ne_huy("bỏ tick Tự né")                       # trước khi ghi đĩa: lỗi đĩa cũng không né
    try:
        map_store.save_ne(ten, cfg)
    except OSError as e:
        return _ctl_err("LOI_DIA", str(e), 500)
    STATE.note_event(f"Tự né: {'BẬT' if cfg['bat'] else 'TẮT'}, chờ {cfg['cho_s']:.1f} s")
    return jsonify({"ok": True, **cfg})


@app.route("/api/ctl/go_chan", methods=["POST"])
@ctl_route
def api_ctl_go_chan(body, cid):
    """Nút "Gỡ chặn" của mốc `k` (ô `o` người dùng thấy): xoá các ô ToF TỰ ĐỘNG đang chặn mốc đó trên bản đồ đang dùng.
    Không đụng hình vẽ tay, ô "cản", ô đã khoá. Chỉ ghi file trên Pi, không gửi gì tới ESP."""
    if _route().active():
        return _ctl_err("LO_TRINH", "đang có lộ trình chạy", 409)
    k, m, ds = body.get("k"), ctl_lotrinh.moc(body.get("o"), ctl_lotrinh.o_bat_ky), _route().points()["diem"]
    if not (type(k) is int and 0 <= k < len(ds) and m and ctl_lotrinh.cung_o(ds[k], m)):
        return _ctl_err("CU", "danh sách mốc vừa đổi", 409)
    ten, o = map_store.dang_dung()["file"], (m["i"], m["j"])
    try:
        with _OB_LOCK:
            hinh = hinh_chan(ten)
            chan = vat_tu_dong.tof_chan(hinh, [o], khung_dung()).get(o, [])
            xoa = [h for h in chan if not h.get("locked")]
            if not xoa:
                return _ctl_err("KHONG_CO", "ô ToF đang khoá, mở khoá ở thẻ Vật cản" if chan else "không còn ô ToF nào chặn mốc", 409)
            map_store.save_obstacles(ten, [h for h in hinh if not any(h is x for x in xoa)],
                                     map_store.load_obstacles(ten)["ver"] + 1)
    except (OSError, ValueError) as e:
        return _ctl_err("LOI_DIA", str(e), 500)
    VAT.update(n=VAT["n"] + 1, ban_do=ten, canh_key=None)                 # mọi tab tải lại hình
    STATE.note_event(f"Gỡ chặn mốc {ctl_lotrinh.nhan(k)} ô ({o[0]}, {o[1]}): xoá {len(xoa)} ô ToF")
    return jsonify({"ok": True, "xoa": len(xoa), "con_khoa": len(chan) - len(xoa)})


PHONG_FILE = None                                  # None = ESP32_AGV/include/config_room.h (test gắn file tạm)
KHO_FW = None                                      # None = ESP32_AGV/firmware (test gắn thư mục tạm)


def _huong_dan():
    """Các bước nạp firmware cho bản đồ đang dùng. CHỈ ĐỌC (header + kho firmware)."""
    return huong_dan_nap.tao(khung_dung(), PHONG_FILE or xuat_phong.HEADER, KHO_FW,
                             map_store.dang_dung()["name"])


@app.route("/api/phong/huong-dan")
def api_phong_huong_dan():
    try:
        return jsonify({"ok": True, **_huong_dan()})
    except Exception as e:                                      # noqa: BLE001 - báo nội dung, không 500 trần
        app.logger.exception("huong dan nap")
        return _ctl_err("LOI_HUONG_DAN", "%s: %s" % (type(e).__name__, e), 500)


@app.route("/api/phong/xuat", methods=["POST"])
def api_phong_xuat():
    """Sinh `ESP32_AGV/include/config_room.h` từ diện tích chạy của bản đồ đang dùng.

    CHỈ ghi một file mã nguồn firmware trên Pi – KHÔNG build, KHÔNG nạp, KHÔNG gửi gì tới ESP, nên không
    đổi gì trên xe cho tới khi người dùng tự `Agvflash`. Cùng hàng rào IP như /api/ctl/*."""
    if not ctl_ip_ok(request.remote_addr):
        return _ctl_err("CAM_IP", "chi nhan tu 127.0.0.1 hoac Tailscale", 403)
    body = request.get_json(silent=True) if request.is_json else None
    if not isinstance(body, dict):
        return _ctl_err("CAN_JSON", "can than JSON (Content-Type: application/json)", 415)
    khung = khung_dung()
    ten = xuat_phong.slug(body.get("ten") or phong_info(khung)["ten_goi_y"])
    try:
        res = xuat_phong.viet(ten, khung, PHONG_FILE, ban_do=map_store.dang_dung().get("file") or "",
                              luc=time.strftime("%Y-%m-%d %H:%M:%S"))
    except xuat_phong.LoiPhong as e:
        return _ctl_err("RANGE", str(e), 400)
    except OSError as e:
        return _ctl_err("LOI_DIA", "không ghi được config_room.h (bản cũ giữ nguyên): %s" % e, 500)
    except Exception as e:                                      # noqa: BLE001 - báo nội dung, không 500 trần
        app.logger.exception("xuat cau hinh phong")
        return _ctl_err("LOI_XUAT", "%s: %s (config_room.h cũ giữ nguyên)" % (type(e).__name__, e), 500)
    if STATE is not None:
        STATE.note_event(f"Xuất cấu hình phòng '{res['ten']}' mã {res['ma']} (chưa nạp vào xe)")
    res["phong"] = phong_info(khung)
    res["ten_map"] = map_store.dang_dung()["name"]           # bản ĐÃ LƯU vừa dùng để xuất
    try:
        res["huong_dan"] = _huong_dan()
    except Exception as e:                                      # noqa: BLE001 - file đã ghi xong, vẫn báo thành công
        app.logger.exception("huong dan nap")
        res["huong_dan"], res["huong_dan_loi"] = None, "%s: %s" % (type(e).__name__, e)
    return jsonify({"ok": True, **res})


@app.route("/api/ctl/tiep", methods=["POST"])
@ctl_route
def api_ctl_tiep(body, cid):
    """"Chạy mốc hiện tại" (và "Đi ngay" đang tạm dừng): GO nếu lộ trình PAUSE, không thì chạy nốt mốc dở."""
    chan = _chua_xac_nhan(body)
    if chan:
        return chan
    res = dict(_route().chay_tiep(cid, _ban_do(body)))
    res["lo_trinh"] = _route().snapshot()
    return jsonify(res)


def _xe_dung(res):
    """Trạng thái xe kèm câu trả lời PAUSE / STOP không được ACK (trang dùng để báo đúng sự thật). CHỈ ĐỌC."""
    st = CTL.state
    if res.get("ma_loi") == "STATE":
        _route().cho_het_run()
    d = st.snapshot(trail_s=0)
    sta, p, boot = d["sta"], d["pose"], d["boot"]
    tt = agv_state.read_status().get("state")
    return {"mode": sta.get("mode") or "", "age_s": sta.get("age_s"), "why": d["pause_why"],
            "lan": bool(p and p["age_s"] <= ctl_watch.STA_FRESH_S and (abs(p["v_mm_s"]) > 10 or abs(p["w_mrad_s"]) > 30)),
            "boot_s": boot["age_s"] if boot else None, "link": None if tt is None else tt == "UP",
            "can_pose": st.can_pose(), "lt_chay": _route().active(),
            "scan_nghi": (st.scan_now()["ev"] or {}).get("state") == "PAUSE"}


def _lenh_dung(ten, cid):
    _giu().huy(f"bấm {ten}", gui=False)                         # nhịp tới sau bị bỏ; lệnh dừng đi ngay dưới đây
    truoc = _route().snapshot()
    res = dict(_route().command(ten, cid))
    if not res["ok"]:
        xe = _xe_dung(res)
        xe["huy_ne"] = bool(truoc.get("ne"))
        res["xe"] = xe
    return res


@app.route("/api/ctl/pause", methods=["POST"])
@ctl_route
def api_ctl_pause(body, cid):
    return jsonify(_lenh_dung("PAUSE", cid))


@app.route("/api/ctl/stop", methods=["POST"])
@ctl_route
def api_ctl_stop(body, cid):
    return jsonify(_lenh_dung("STOP", cid))


@app.route("/api/ctl/unlock", methods=["POST"])
@ctl_route
def api_ctl_unlock(body, cid):
    _giu().da_hoi = False
    _route().unlock()                                           # khoá lại = /api/ctl/stop được ACK
    return jsonify({"ok": True, "ma_loi": "", "info": ""})


@app.route("/api/ctl/heartbeat", methods=["POST"])
@quyen_route
def api_ctl_heartbeat(body, cid, trang):
    """Nhịp sống 1 s của tab ĐANG GIỮ QUYỀN; tab khác thì không tính (chủ cũ không giữ xe chạy được nữa)."""
    giu = QUYEN.nhip(cid, trang)
    if not giu or CTL is None:
        return jsonify({"ok": True, "theo_doi": False, "giu_quyen": giu})
    _route().heartbeat(cid)
    return jsonify({"ok": True, "theo_doi": CTL.heartbeat(cid), "giu_quyen": True})


# Danh sách điểm đích (lưu ở máy chủ). Không lệnh nào tới ESP; hàng rào như các API điều khiển.
@app.route("/api/ctl/points", methods=["GET"])
def api_ctl_points():
    if not ctl_ip_ok(request.remote_addr):
        return _ctl_err("CAM_IP", "chi nhan tu 127.0.0.1 hoac Tailscale", 403)
    if CTL is None:
        return _ctl_err("TAT", "dieu khien dang tat (gia lap hoac chua khoi tao)", 503)
    return jsonify(dict(_route().points(), ok=True))


def _points_reply(res):
    code = {"": 200, "LO_TRINH": 409, "CU": 409}.get(res["ma_loi"], 400)
    return jsonify(res), code


@app.route("/api/ctl/points", methods=["POST"])
@ctl_route
def api_ctl_points_add(body, cid):
    return _points_reply(_route().add_point(body.get("i"), body.get("j"), _ban_do(body)))


@app.route("/api/ctl/points", methods=["PUT"], endpoint="api_ctl_points_xoay")   # ô "Xoay" của một mốc
@ctl_route
def api_ctl_points_xoay(body, cid):
    return _points_reply(_route().set_turn(body.get("k"), body.get("o"), body.get("xoay")))


@app.route("/api/ctl/points", methods=["DELETE"], endpoint="api_ctl_points_del")
@ctl_route
def api_ctl_points_del(body, cid):
    if body.get("tat_ca") is True:
        return _points_reply(_route().clear_points())
    return _points_reply(_route().remove_point(body.get("k"), body.get("o")))


# Lộ trình (duyệt 2026-12-03 10:50): một lần bấm, pi_map gửi GOTO từng chặng – ctl_lotrinh.py.
@app.route("/api/ctl/route", methods=["POST"])
@ctl_route
def api_ctl_route(body, cid):
    why = _route().chi_mo_phong()
    if why:
        return _ctl_err("CHAN", why, 409)
    pts, why = ctl_lotrinh.check_points(body.get("diem"), esp_ctl.cell_center)
    if pts is None:
        return _ctl_err("RANGE", why, 400)
    if not cid:
        return _ctl_err("RANGE", "thieu cid", 400)
    so_vong = body.get("so_vong", 1)
    why = ctl_lotrinh.check_loop(pts, so_vong)
    if why:
        return _ctl_err("RANGE", why, 400)
    chan = _chua_xac_nhan(body)
    if chan:
        return chan
    res = dict(_route().start_route(cid, pts, so_vong, _ban_do(body)))
    res["lo_trinh"] = _route().snapshot()
    return jsonify(res)


@app.route("/api/ctl/route_cancel", methods=["POST"])
@ctl_route
def api_ctl_route_cancel(body, cid):
    huy, pause = _route().user_cancel(cid)                      # PAUSE trước (nếu xe chạy), rồi huỷ
    tu_choi = bool(pause) and ctl_lotrinh.is_nak(pause)          # NAK: lộ trình KHÔNG bị huỷ
    if pause and not pause["ok"]:
        pause = dict(pause, xe=_xe_dung(pause))
    return jsonify({"ok": True, "huy": huy, "tu_choi": tu_choi, "pause": pause,
                    "lo_trinh": _route().snapshot()})


# ---------------------------------------------------------------- cấu hình camera v4l2
# TÁI DÙNG `pi_nav/tagview/v4l2mon.py` qua `v4l2_cfg` – pi_map không có bản sao nào của danh sách
# control cho phép / thứ tự ghi / định dạng file. GHI control CHỈ khi người dùng thao tác trên trang:
# tải file (confirm) hoặc chỉnh một control (`/api/v4l2/set`, 1.8.3); cả hai bị khoá khi xe / lộ trình đang chạy.

def _v4l2_err(msg, code=400, **kw):
    return jsonify({"ok": False, "error": msg, **kw}), code


def _v4l2_chan():
    """Lý do chặn thao tác ghi / lưu camera THỦ CÔNG: xe đang chạy, hoặc chế độ "Agent tự chỉnh" (đặt ở AGV Live)."""
    return v4l2_lock() or v4l2_cfg.v4l2mon.che_do.chan_ghi()


def v4l2_lock():
    """Lý do khoá bảng camera ("" = không khoá): đang chạy lộ trình hoặc $STA = RUN. CHỈ ĐỌC trạng thái."""
    if CTL is not None and _route().snapshot()["chay"]:
        return "đang chạy lộ trình"
    sta = STATE.sta_now()
    if sta["mode"] == "RUN" and (sta["age_s"] or 0) < 5:
        return "xe đang chạy (RUN)"
    return ""


@app.route("/static_chung/<any('v4l2panel.js', 'v4l2panel.css', 'ui_chung.css', 'tip.js', 'chuyen_trang.js', 'pin.js', 'noi_bao.js'):ten>")
def static_chung(ten):
    """File dùng chung với AGV Live: MỘT bản ở pi_nav/tagview/static."""
    return send_from_directory(os.path.join(_PI_NAV, "tagview", "static"), ten)


@app.route("/api/v4l2/lock")
def api_v4l2_lock():
    why = v4l2_lock()
    return jsonify({"khoa": bool(why), "ly_do": why})


@app.route("/api/v4l2/controls")
def api_v4l2_controls():
    """Giá trị control hiện tại (CHỈ ĐỌC) cho bảng điều khiển."""
    why = v4l2_lock()
    d = {"ok": False, "controls": [], "khoa": bool(why), "ly_do": why,
         "nap": v4l2_cfg.v4l2mon.nap_line(V4L2_NAP), "che_do": v4l2_cfg.v4l2mon.che_do.dang_dung()}
    if V4L2 is None:
        return jsonify(dict(d, error="khong quan ly v4l2 (--no-v4l2)"))
    try:
        now = V4L2.read()
        return jsonify(dict(d, ok=True, controls=v4l2_cfg.v4l2mon.panel_controls(now), canh=V4L2.canh(now)))
    except (OSError, ValueError, subprocess.SubprocessError) as e:
        return jsonify(dict(d, error=str(e)))


@app.route("/api/v4l2/set", methods=["POST"])
def api_v4l2_set():
    """Người dùng kéo thanh trượt / gõ ô số: ghi MỘT control (danh sách cho phép) rồi đọc lại."""
    if not ctl_ip_ok(request.remote_addr):
        return _v4l2_err("chi nhan tu 127.0.0.1 hoac Tailscale", 403)
    d = request.get_json(silent=True) if request.is_json else None
    if not isinstance(d, dict):
        return _v4l2_err("can than JSON", 415)
    if V4L2 is None:
        return _v4l2_err("khong quan ly v4l2 (--no-v4l2)")
    why = _v4l2_chan()
    if why:
        return _v4l2_err(why, 409, khoa=True, ly_do=why)
    mon = v4l2_cfg.v4l2mon
    res = mon.set_one(V4L2.device, d.get("name"), d.get("value"), V4L2.read, V4L2.set_fn)
    if res["controls"] is not None:
        if res["ok"]:
            V4L2.lech.pop(res["name"], None)
        elif res.get("da_ghi"):
            V4L2.lech[res["name"]] = res["want"]
        res["canh"] = V4L2.canh(res["controls"])
        res["controls"] = mon.panel_controls(res["controls"])
    return jsonify(res)


@app.route("/api/v4l2/list")
def api_v4l2_list():
    """File cấu hình trong thư mục dùng chung với Agvtag (mới nhất trước). KHÔNG đọc camera."""
    if V4L2 is None:
        return jsonify({"error": "khong quan ly v4l2 (--no-v4l2)", "files": []})
    return jsonify({"device": V4L2.device, "folder": V4L2.folder, "files": v4l2_cfg.list_files(V4L2)})


@app.route("/api/v4l2/file/<name>")
def api_v4l2_file(name):
    try:
        return jsonify(v4l2_cfg.v4l2mon.load_snapshot(V4L2.folder, name))
    except (OSError, ValueError, AttributeError) as e:
        return jsonify({"error": str(e)}), 404


@app.route("/api/v4l2/save", methods=["POST"])
def api_v4l2_save():
    """Nút "Lưu cấu hình hiện tại": ĐỌC control rồi lưu 1 file (không ghi đè, không ghi camera).
    Trường `stats` = {"nguon": "pi_map, khong co thong ke anh"} – pi_map không có thống kê ảnh."""
    if V4L2 is None:
        return _v4l2_err("khong quan ly v4l2 (--no-v4l2)")
    why = v4l2_cfg.v4l2mon.che_do.chan_ghi()
    if why:
        return _v4l2_err(why, 409, khoa=True, ly_do=why)
    note = (request.get_json(silent=True) or {}).get("note") or ""
    try:
        ctrls = V4L2.read()
        name, changes = V4L2.save(ctrls, v4l2_cfg.REASON, note=note)
    except (OSError, ValueError) as e:
        return _v4l2_err(f"khong luu duoc: {e}", 500)
    return jsonify({"ok": True, "file": name, "n_ctrl": len(ctrls), "nguon": v4l2_cfg.NGUON,
                    "changed": [v4l2_cfg.v4l2mon.format_change(c) for c in changes]})


@app.route("/api/v4l2/plan")
def api_v4l2_plan():
    """Xem TRƯỚC sẽ ghi control nào (không ghi gì) – để trang hỏi xác nhận trong trang."""
    if V4L2 is None:
        return _v4l2_err("khong quan ly v4l2 (--no-v4l2)")
    try:
        doc = v4l2_cfg.v4l2mon.load_snapshot(V4L2.folder, request.args.get("file", ""))
    except (OSError, ValueError) as e:
        return jsonify({"error": str(e)}), 404
    plan, skip = v4l2_cfg.v4l2mon.plan_writes(doc.get("controls"))
    return jsonify({"file": request.args.get("file"), "time": doc.get("time"), "note": doc.get("note", ""),
                    "plan": plan, "skip": skip, "allow": list(v4l2_cfg.v4l2mon.ALLOW_CTRLS)})


@app.route("/api/v4l2/apply", methods=["POST"])
def api_v4l2_apply():
    """Nút "Tải cấu hình đang chọn": ghi v4l2 chỉ khi có `confirm`.
    Dùng nguyên `plan_writes` / `apply_controls` / `compare_controls` của Agvtag (thứ tự + so khớp)."""
    if V4L2 is None:
        return _v4l2_err("khong quan ly v4l2 (--no-v4l2)")
    d = request.get_json(silent=True) or {}
    if not d.get("confirm"):
        return _v4l2_err("thieu xac nhan cua nguoi dung", 409, need_confirm=True)
    why = _v4l2_chan()
    if why:
        return _v4l2_err(why, 409, khoa=True, ly_do=why)
    try:
        doc = v4l2_cfg.v4l2mon.load_snapshot(V4L2.folder, d.get("file") or "")
    except (OSError, ValueError) as e:
        return _v4l2_err(f"khong doc duoc file: {e}", 404)
    mon = v4l2_cfg.v4l2mon
    if not mon.plan_writes(doc.get("controls"))[0]:
        return _v4l2_err("file khong co control nao duoc phep ghi")
    after, err, results = None, "", []
    try:
        plan, skip = mon.plan_writes(doc.get("controls"), V4L2.read())
        results, after, bad, _held = mon.apply_verified(V4L2.device, plan, V4L2.read, V4L2.set_fn)
        V4L2.lech = {r["name"]: r["want"] for r in bad}
    except OSError as e:
        plan, skip = mon.plan_writes(doc.get("controls"))
        err = str(e)
    return jsonify({"ok": True, "file": d.get("file"), "plan": plan, "skip": skip, "results": results,
                    "compare": mon.compare_controls(plan, after), "read_error": err})


# ---------------------------------------------------------------- bảng tag AprilTag (1.8.0)
# Ghi apriltag.yaml chỉ qua `pi_nav/tag_table.py` (sao lưu + hoàn tác), cùng hàng rào IP / JSON như /api/ctl/*.
# Không gửi gì tới ESP; agv-loc và Agvtag tự nạp lại theo mtime.

def _tags_payload():
    d = tag_table.table(TAG_CFG)
    d.update(ok=True, hoan_tac=tag_table.undo_available(TAG_CFG))
    return d


# ---------------------------------------------------------------- điểm tin cậy tag (2026-12-20)
# CHỈ ĐỌC: `tag_tin.json` do agv-loc (localize.py) ghi cạnh esp.sock + kết quả TAGOK gần nhất trong bộ nhớ.
# Không ghi file nào ở đây; việc ghi apriltag.yaml vẫn đi qua /api/tags/batch (sao lưu + hoàn tác + chờ nạp lại).

def _tin_song():
    """Trạng thái tin cậy agv-loc đang báo, hoặc None."""
    try:
        with open(os.path.join(POSE_DIR, tin_tag.TEP_TIN), encoding="utf-8") as fh:
            d = json.load(fh)
        return d if isinstance(d, dict) else None
    except (OSError, ValueError, TypeError):
        return None


@app.route("/api/tag_tin")
def api_tag_tin():
    """Xếp loại tin cậy từng tag + bảng đề xuất. Nguồn ưu tiên: lần khảo sát TAGOK gần nhất (quét cả phòng),
    không có thì lấy trạng thái sống của agv-loc."""
    song = _tin_song()
    quet = (QUET.ket_qua or {}).get("tin_cay") if QUET is not None and QUET.ket_qua else None
    goc, nguon = (quet, "quet") if quet else ((song or {}), "song" if song else "")
    loai = {int(i): t.get("loai") for i, t in ((goc.get("tom_tat") or {}).get("tag") or {}).items()}
    de_xuat = goc.get("de_xuat") or []
    # Kho WLS cộng dồn (data/tag_wls.json, `pi_nav/tag_wls.py`) – CHỈ ĐỌC: qua cổng σ̂ / n thì số của nó thay
    # số của riêng lần quét này, vì kho gồm cả số đo tay và mọi lần quét trước.
    try:
        cfg_tin = navconfig.load_config(TAG_CFG)
        ng = tin_tag.nguong(cfg_tin.tin_tag)
        uoc = tag_wls.uoc_luong(tag_wls.tai(str(DATA_DIR / tag_wls.TEP_KHO)), ng)
        de_xuat = tag_wls.hop_de_xuat(de_xuat, uoc, ng, cfg_tin.room_mm(), tin_tag.tuong_gan_nhat, cfg_tin.tags)
    except Exception as e:                                  # noqa: BLE001 – kho hỏng không được làm hỏng trang
        log.warning("khong doc duoc kho WLS: %s", e)
    for d in de_xuat:
        if d.get("moi"):
            loai.setdefault(int(d["id"]), "moi")
    return jsonify({"ok": True, "nguon": nguon, "loai": {str(k): v for k, v in sorted(loai.items())},
                    "de_xuat": de_xuat, "tom_tat": goc.get("tom_tat"),
                    "t_song": (song or {}).get("t"), "co_song": song is not None,
                    "duoc_sua": ctl_ip_ok(request.remote_addr)})


@app.route("/api/tags")
def api_tags():
    try:
        return jsonify(dict(_tags_payload(), duoc_sua=ctl_ip_ok(request.remote_addr)))
    except Exception as e:                                  # noqa: BLE001 – yaml hỏng: báo, trang vẫn chạy
        return _ctl_err("DOC", f"không đọc được apriltag.yaml: {e}", 500)


def _tag_gate():
    """Hàng rào chung của mọi API ghi bảng tag -> (thân JSON, None) hoặc (None, trả lời lỗi)."""
    if not ctl_ip_ok(request.remote_addr):
        return None, _ctl_err("CAM_IP", "chi nhan tu 127.0.0.1 hoac Tailscale", 403)
    body = request.get_json(silent=True) if request.is_json else None
    if not isinstance(body, dict):
        return None, _ctl_err("CAN_JSON", "can than JSON (Content-Type: application/json)", 415)
    sta = STATE.sta_now()
    if (CTL is not None and _route().snapshot()["chay"]) or (sta["mode"] == "RUN" and (sta["age_s"] or 0) < 5):
        return None, _ctl_err("DANG_CHAY", "xe đang chạy – không sửa bảng tag lúc này", 409)
    return body, None


def _gen_default():
    try:
        write_default()                                     # bản đồ mặc định vẽ lại theo bảng mới
        return ""
    except Exception as e:                                  # noqa: BLE001
        return f"không sinh lại được default.json: {e}"


def _tag_write(action):
    body, err = _tag_gate()
    if err:
        return err
    if not _TAG_BUSY.acquire(blocking=False):
        return _ctl_err("BAN", "đang có một lần cập nhật bảng tag khác", 409)
    try:
        mo_ta = action(body)
    except tag_table.TagError as e:
        return _ctl_err(e.ma, str(e), 409 if e.ma in ("CU", "HET") else 400)
    except OSError as e:
        return _ctl_err("GHI", f"không ghi được: {e}", 500)
    finally:
        _TAG_BUSY.release()
    STATE.note_event("Bảng tag: " + mo_ta)
    loi = _gen_default()
    return jsonify(dict(_tags_payload(), mo_ta=mo_ta, canh_bao=f"đã lưu nhưng {loi}" if loi else ""))


def _tag_wait_ack(ver, t0):
    """Chờ agv-loc và Agvtag ghi cờ "đã nạp" đúng phiên bản `ver`, mới hơn t0. -> "" hoặc câu lỗi."""
    cho = list(TAG_ACK_NAMES)
    han = time.monotonic() + TAG_ACK_TIMEOUT_S
    while True:
        for name in list(cho):
            try:
                with open(navconfig.ack_path(os.path.join(TAG_ACK_DIR, "-"), name), encoding="utf-8") as fh:
                    d = json.load(fh)
                if d.get("ver") != ver or float(d.get("t", 0)) < t0:
                    continue
            except (OSError, ValueError, TypeError, AttributeError):
                continue
            if d.get("loi"):
                return f"{name} không nạp được bảng mới: {d['loi']}"
            cho.remove(name)
        if not cho:
            return ""
        if time.monotonic() >= han:
            return (f"{', '.join(cho)} không báo đã nạp lại sau {TAG_ACK_TIMEOUT_S:g} s "
                    f"(dịch vụ đang tắt, hoặc chưa khởi động lại từ bản 1.8.2)")
        time.sleep(0.1)


def _tag_commit(action):
    """Ghi (cả bản nháp / hoàn tác) rồi chờ cờ. Lỗi -> trả file cũ. action(body) -> (mô tả, số, huy)."""
    body, err = _tag_gate()
    if err:
        return err
    if not _TAG_BUSY.acquire(blocking=False):
        return _ctl_err("BAN", "đang có một lần cập nhật bảng tag khác", 409)
    try:
        t0 = time.time()
        try:
            mo_ta, n, huy = action(body)
        except tag_table.TagError as e:
            return _ctl_err(e.ma, str(e), 409 if e.ma in ("CU", "HET") else 400)
        except OSError as e:
            return _ctl_err("GHI", f"không ghi được: {e}", 500)
        try:
            loi = _gen_default() or _tag_wait_ack(_tags_payload()["ver"], t0)
        except Exception as e:                              # noqa: BLE001 – lỗi gì cũng phải trả bảng cũ
            loi = f"lỗi khi chờ nạp lại: {e}"
        if loi:
            try:
                huy()
                loi += " – đã giữ bảng tag cũ"
            except (tag_table.TagError, OSError) as e:
                loi += f" – KHÔNG trả lại được bảng cũ: {e}"
            _gen_default()
            STATE.note_event("Bảng tag KHÔNG cập nhật: " + loi)
            return _ctl_err("CHO", loi, 504)
        STATE.note_event("Bảng tag: " + mo_ta)
        return jsonify(dict(_tags_payload(), mo_ta=mo_ta, so_thay_doi=n))
    finally:
        _TAG_BUSY.release()


@app.route("/api/tags/batch", methods=["POST"])
def api_tags_batch():
    return _tag_commit(lambda b: tag_table.apply_batch(TAG_CFG, b.get("ops"), b.get("ver"), TAG_LOG))


@app.route("/api/tags/batch/undo", methods=["POST"])
def api_tags_batch_undo():
    return _tag_commit(lambda b: tag_table.undo_batch(TAG_CFG, TAG_LOG))


@app.route("/api/tags", methods=["POST"], endpoint="api_tags_change")
def api_tags_change():
    return _tag_write(lambda b: tag_table.change(TAG_CFG, b.get("thao_tac"), b, b.get("ver"), TAG_LOG))


@app.route("/api/tags/undo", methods=["POST"])
def api_tags_undo():
    return _tag_write(lambda b: tag_table.undo(TAG_CFG, TAG_LOG))


@app.route("/api/gen_default", methods=["POST"])
def api_gen_default():
    write_default()
    return jsonify({"ok": True})


def start_listener(sim=False, path=esp_listen.SOCK_PATH):
    """Bật luồng đọc. `sim` = nguồn khung giả lập (không nối socket nào)."""
    global LISTENER
    if LISTENER is not None:
        return LISTENER
    if sim:
        import sim_source
        LISTENER = esp_listen.EspListener(STATE, sim=sim_source.sim_lines)
    else:
        LISTENER = esp_listen.EspListener(STATE, path=path)
    LISTENER.start()
    return LISTENER


def start_quet(link_dir=None):
    """Dựng SCAN / TAGOK (chỉ nhớ trạng thái + ghi tệp; lệnh tới xe vẫn đi qua CTL). Gọi cả ở --sim (không có CTL)."""
    global QUET
    if QUET is None:
        QUET = quet_tag.QuetTag(
            STATE, lambda: CTL, map_store.USER_DIR, DATA_DIR, link_dir or os.path.expanduser("~/agv_link"),
            _quet_ban_do, lambda: navconfig.load_config(TAG_CFG),
            header_room=PHONG_FILE or xuat_phong.HEADER, camera_fn=PREDICTOR.camera)
    return QUET


def start_ctl(sim=False, path=esp_listen.SOCK_PATH):
    """Bật đường điều khiển. `--sim` KHÔNG BAO GIỜ có đường ghi."""
    global CTL, POSE_DIR
    start_quet(os.path.dirname(path))
    if sim:
        CTL = None
    elif CTL is None:
        CTL = ctl_watch.Deadman(esp_ctl.EspCtl(path), STATE).start()
        CTL.truoc_tick = lambda: QUYEN.xet()
        _giu()
        _route().attach_csv(ctl_csv.NhatKy(DATA_DIR))
        _route().attach_obstacles(hinh_chan)           # né chướng ngại (1.6.0)
        thu_muc = os.path.dirname(path)                # localize ghi pose_last.json cạnh esp.sock
        POSE_DIR = thu_muc
        _route().attach_wait(cho_pose.doc_cau_hinh,    # chờ ổn định + POSE (1.7.0); đọc lại mỗi lượt
                             lambda seq: cho_pose.thong_tin_pose(thu_muc, seq))
        _route().attach_scan(quet_tag_bat, PREDICTOR, quet_r)   # xoay tại chỗ tìm tag khi chưa có POSE (2.1.0)
        _route().attach_ne(map_store.load_ne)          # tự né khi PAUSE vì ToF (2.8.0, mặc định tắt)
        _route().attach_sat(o_sat)                     # nhãn CAUTION khi xe sát ô vật cản tự động (2.8.0)
        _route().attach_store(map_store.load_route, map_store.save_route)
        _route().attach_progress(TD_FILE)
        _route().start()
        VAT["bat"] = True
        STATE.on_stop = vat_can_tu_dong                # ToF / cản dừng xe -> thêm ô vật cản
    return CTL


def main():
    global SIM_MODE, V4L2, V4L2_NAP
    parser = make_parser(
        "Agvmap", "Ban do web AGV (cong 8082)",
        dung=["Agvmap start | stop | sim", "python3 pi_map/app.py [tuy chon]"],
        vi_du=[("Agvmap start", "bat ban do o cong 8082"),
               ("Agvmap sim", "gia lap vi tri xe")],
        luu_y=["Chi doc status.json / phien.json cua agv-link.",
               "Doc xe qua ~/agv_link/esp.sock (CHI NGHE). The Dieu khien gui GOTO/GO/PAUSE/STOP khi"
               " nguoi dung bam (chi tu 127.0.0.1 / Tailscale); --sim khong gui gi.",
               "STOP tren web khong phai dung khan cap: dung khan cap la cong tac pin.",
               "Cau hinh camera v4l2 dung module cua Agvtag; chi GHI control khi nguoi dung chinh bang dieu khien"
               " hoac bam 'Tai cau hinh dang chon'; khoa khi xe dang chay (--no-v4l2 de tat han)."],
        xem_them=["pi_map/README.md"])
    parser.add_argument("--sim", action="store_true", help="Bật chế độ giả lập vị trí xe")
    parser.add_argument("--port", type=int, default=8082)
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--v4l2-dev", help="Thiết bị camera cho cấu hình v4l2 (mặc định ID_CAM như Agvtag)")
    parser.add_argument("--no-v4l2", action="store_true", help="Không quản lý cấu hình camera v4l2")
    args = parser.parse_args()
    SIM_MODE = args.sim
    if not args.no_v4l2:
        # Cùng thư mục + cùng định dạng file với Agvtag (data/v4l2/); --sim dùng camera giả lập.
        V4L2 = v4l2_cfg.make_monitor(sim=args.sim, device=args.v4l2_dev)
        V4L2_NAP = None if args.sim else v4l2_cfg.v4l2mon.NAP_STATE    # chỉ đọc, để hiện một dòng

    if not DEFAULT_OUT.exists():
        print("Sinh default.json lần đầu...")
        write_default()

    start_listener(sim=SIM_MODE)
    logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(name)s %(message)s")
    start_ctl(sim=SIM_MODE)
    # Nạp trước cfg + file hiệu chuẩn cho bộ dự đoán tag (numpy / cv2 ~1 s) để lần vẽ đầu không chờ.
    threading.Thread(target=PREDICTOR.available, name="tag-warmup", daemon=True).start()
    print("Nguồn xe LIVE: " + ("giả lập (--sim)" if SIM_MODE
                               else f"{esp_listen.SOCK_PATH} (đọc: chỉ nghe; điều khiển: GOTO/GO/PAUSE/STOP khi bấm nút)"))
    print(f"Bản đồ AGV: http://0.0.0.0:{args.port}")
    app.run(host=args.host, port=args.port, debug=False, threaded=True, request_handler=KetNoi)


if __name__ == "__main__":
    main()
