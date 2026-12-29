#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""tagview – trang web chẩn đoán AprilTag trực tiếp (Flask, cổng 8083).

  python3 app.py                 # đọc MJPEG camlive http://127.0.0.1:8081/stream.mjpg
  python3 app.py --sim           # ảnh tổng hợp (không cần camera; cần cv2.aruco)
  python3 app.py --fps 2         # giới hạn 2 khung/giây (mặc định 0 = KHÔNG giới hạn)

Phát hiện + lọc tag = đúng `localize.Localizer` với `pi_nav/config/apriltag.yaml` (không có bộ lọc riêng).
Chỉ xử lý khi có người đang mở trang (yêu cầu trong 15 s gần nhất); không ai xem -> ngắt luồng camlive.
Không mở /dev/video, không bật / tắt camlive, không tự gửi gì cho ESP32. apriltag.yaml: CHỈ ghi khối
`camera_extrinsic` khi người dùng bấm "Áp dụng" / "Quay lại bộ cũ" ở mục Hiệu chuẩn extrinsic (ext_web.py).
Ngoại lệ duyệt 2026-12-02: nút "Bật định vị" (/api/loc/start) CHỈ `start` agv-loc.service (dịch vụ đó gửi POSE).
Control v4l2 được GHI khi người dùng thao tác trên trang, và (1.8.4) tự nạp file đã lưu mới nhất khi khởi động /
cắm lại camera; chỉ các control trong `v4l2mon.ALLOW_CTRLS` – xem v4l2mon.py. Chế độ "Agent tự chỉnh": che_do.py, tu_chinh.py.
"""
import os
import subprocess
import sys
_PI_LINK = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))), "pi_link")
if _PI_LINK not in sys.path:
    sys.path.insert(0, _PI_LINK)
from agvlink.help_fmt import make_parser  # noqa: E402

import argparse
import json
import math
import os
import sys
import threading
import time
import urllib.request

import cv2
import numpy as np
from flask import Flask, Response, jsonify, render_template, request

HERE = os.path.dirname(os.path.abspath(__file__))
PI_NAV = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, PI_NAV)

import calib_session                                             # noqa: E402
import check_pose                                                # noqa: E402
import imgstd                                                    # noqa: E402
import loc_service                                               # noqa: E402
import place_log                                                 # noqa: E402
import thuc_te                                                  # noqa: E402
import do_tag                                                   # noqa: E402
import ext_web                                                  # noqa: E402
import prof                                                      # noqa: E402
import tagdiag                                                   # noqa: E402
import che_do                                                    # noqa: E402
import tu_chinh                                                  # noqa: E402
import v4l2mon                                                   # noqa: E402
import do_xe                                                     # noqa: E402
import verify                                                    # noqa: E402
from mjpeg import MjpegReader                                    # noqa: E402
from localize import Localizer, SourceError, mem_mb, tao_detector  # noqa: E402
from sysload import CpuMeter                                     # noqa: E402
from navconfig import ConfigError, TagWatch, ack_path, load_config   # noqa: E402

LIVE_IDLE_S = 15.0        # Live bật nhưng không còn nhịp tim / luồng xem trong ngần này giây -> tự nghỉ (2.2.1)
LIVE_FPS_MIN, LIVE_FPS_DEF = 1.0, 5.0   # nhịp lấy khung khi Live bật (ô chỉnh trên trang)
LIVE_FPS_CAP = 120.0      # 2.2.6: hết trần 15. Số lớn hơn nhịp camera vô nghĩa; chỉ chặn số rác. 0 / "max" = MAX (theo nhịp khung camlive)
IDLE_S = 15.0             # không có yêu cầu nào trong ngần này giây -> nghỉ
WAIT_FRAME_S = 0.5        # chờ khung mới của camlive tối đa ngần này (Condition, không vòng bận)
OVERLAY_JPEG_Q = 70       # chất lượng JPEG của /overlay.mjpg (2.2.2: 80 -> 70; đo trên khung thật: nhỏ hơn ~8 %)
SIM_FPS = 10.0            # --sim không có nhịp khung thật -> nhịp mặc định cho chế độ giả lập
DET_THREADS = 1           # (2.2.1: 2 -> 1, Live chạy ≤ 15 fps) nthreads của detector RIÊNG cho tagview. Đo 2026-11-26 (ảnh ID5 thật, nhịp vào
                          # 30 fps): nthreads 1 -> 6,8 fps; 2 -> 8,2 fps; 4 -> 8,7 fps nhưng CPU 167 -> 183 %.
                          # Người dùng chốt giữ 2 để chừa CPU cho localize.py.
                          # KHÔNG đổi `detector.nthreads` trong apriltag.yaml – localize.py dùng chung
NICE = 10                 # nhường CPU cho agv-link và localize.py
DETECT_HZ = 2.0           # 2.2.5: nhịp DÒ TAG (B + B2) – tách khỏi nhịp vẽ (A + C = fps Live). Khung không dò dùng kết quả gần nhất.
                          # Đo 2026-12-18: dò tag chiếm 58–68 % CPU của agv-tag. Ô Live fps ≤ DETECT_HZ thì mọi khung đều dò.
GHI_TUOI_MAX_S = max(1.0, 2.0 / DETECT_HZ)   # "Ghi mẫu" / ghi kiểm chứng chỉ nhận kết quả dò THẬT không cũ hơn ngần này (trước 3 s)
STALE_BASE_MS = 450.0     # lề ngoài chu kỳ dò. Lịch sử: tuổi kết quả tư thế vượt mức này -> overlay vẽ XÁM + ghi "cũ".
                          # 300 ms (2026-11-26) nhấp nháy vì chính chặng giải tư thế đã mất ~150 ms:
                          # soak 10 phút cho tuổi TB 275 ms, trung vị 259, max 603 -> báo "cũ" 28 % số lần.
                          # Người dùng chốt 450 ms (2026-11-27) để chỉ cảnh báo khi thực sự bất thường
STALE_MS = 1000.0 / DETECT_HZ + STALE_BASE_MS   # 2.2.5: dò 2 Hz thì tuổi bình thường tới ~chu kỳ dò + độ trễ dò -> 950 ms

app = Flask(__name__, static_folder="static", template_folder="templates")


class State:
    def __init__(self):
        self.lock = threading.Condition()     # Condition: công bố khung mới thì notify cho /overlay.mjpg
        self.n_late = 0                       # khung về muộn (worker chặng B xong lệch thứ tự) -> bỏ
        self.n_skip = 0                       # khung KHÔNG giải mã vì cả 2 chặng sau còn đang bận
        self.last_req = 0.0
        self.live = False         # nút Bật/Tắt Live; mặc định TẮT
        self.live_ping = 0.0
        self.live_fps = LIVE_FPS_DEF
        self.hold_t = -1e9
        self.jpeg = None          # ảnh overlay JPEG
        self.diag = None
        self.seq = 0              # số khung HIỂN THỊ đã công bố (/overlay.mjpg theo số này)
        self.err = ""
        self.proc_ms = 0.0        # độ trễ đường HIỂN THỊ: nhận khung -> khung đã vẽ xong
        self.fps_disp = 0.0       # fps HIỂN THỊ (nhịp khung đẩy ra trang)
        self.fps_pose = 0.0       # fps GIẢI TƯ THẾ (nhịp kết quả detect + pose + chẩn đoán)
        self.t_pose = 0.0         # mốc CHỤP của khung đã dùng để giải tư thế (monotonic)
        self.pose_age_ms = 0.0    # tuổi kết quả tư thế so với khung hiển thị gần nhất
        self.show_sat = True
        self.robot = None         # (x, y, th) xe THẬT nhập tay, hoặc None
        self.info = {}
        self.mon = None           # v4l2mon.V4l2Monitor (chỉ đọc) hoặc None
        self.v4l2_lock_fn = None  # () -> lý do khoá bảng camera; main() gắn v4l2mon.lock_from_map
        self.tc = None            # tu_chinh.TuChinh; main() gắn (test tự gắn)
        self.odo_fn = None        # () -> lý do KHÔNG coi là xe đứng yên; main() gắn tu_chinh.odo_tu_map
        self.v4l2_nap = None      # file trạng thái tự nạp camera; main() gắn khi chạy thật
        self.t_diag = 0.0
        self.hidden_event = None  # id sự kiện v4l2 người dùng đã đóng banner
        # hướng dẫn đặt xe theo bảng tag (kế hoạch điểm đo) – phiên 6 điểm trên web đã BỎ 2026-11-22
        self.cfg = None
        self.watch = None         # navconfig.TagWatch: nạp lại bảng tag khi apriltag.yaml đổi
        self.plan_K = None
        self.reader = None
        self.sim = None
        self.plan = None          # dữ liệu điểm đo (plan_calib_poses.plan_data)
        self.plan_loi = None      # lý do ngắn của lần lập kế hoạch gần nhất bị lỗi (None = lập được)
        self.calib_loc = None     # Localizer RIÊNG cho lúc chụp (không dùng chung với luồng hiển thị)
        self.capturing = False
        self.data_root = check_pose.DATA_ROOT
        # đo thước ở "Đặt xe theo bảng tag": main() gắn khi chạy thật (None = không đọc gì của dịch vụ đang chạy)
        self.maps_dir = None      # thư mục bản đồ của pi_map (None = mặc định)
        self.live_url = None      # /api/live của pi_map (CHỈ GET)
        self.pose_file = None     # pose_last.json của localize (chỉ đọc)
        self.tk = None            # thuc_te.ThongKe
        # "Hiệu chuẩn extrinsic" (ext_web.py)
        self.ext = {"busy": None, "last": None}
        self.chay_fn = None       # () -> lý do KHÔNG được ghi extrinsic (xe chạy / có lộ trình); None = không kiểm được
        self.slots = {}           # tên chặng -> Slot (chỉ để /api/diag báo số khung bỏ)

    def touch(self):
        self.last_req = time.monotonic()

    # 2.2.1: xử lý ảnh (giải mã, dò tag, vẽ, nén) CHỈ chạy khi Live bật và còn nhịp tim từ trang.
    # Mở trang / gọi API số liệu KHÔNG còn đánh thức nó. agv-loc và camlive không liên quan tới cờ này.
    def live_set(self, on, fps=None):
        with self.lock:
            if fps is not None:
                self.live_fps = 0.0 if fps == 0 else min(LIVE_FPS_CAP, max(LIVE_FPS_MIN, float(fps)))   # 0 = MAX
            self.live = bool(on)
            self.live_ping = time.monotonic()
            self.lock.notify_all()

    def live_beat(self):
        self.live_ping = time.monotonic()

    def active(self):
        return self.live and time.monotonic() - self.live_ping < LIVE_IDLE_S

    def hold_cam(self):
        """Giữ luồng đọc camlive trong lúc chụp điểm hiệu chuẩn (không bật xử lý hiển thị)."""
        self.hold_t = time.monotonic()

    def reader_active(self):
        return self.active() or time.monotonic() - self.hold_t < IDLE_S

    def diag_fresh(self, max_s=GHI_TUOI_MAX_S):
        return self.diag is not None and time.monotonic() - self.t_diag < max_s


S = State()
CPU = CpuMeter()                    # CPU của agv-tag và của cả Pi (đọc /proc, mốc lần hỏi trước)


def lap_ke_hoach():
    """Lập (lại) kế hoạch điểm đo. Lỗi -> giữ kế hoạch cũ (nếu có) và nhớ lý do cho trang."""
    try:
        S.plan, S.plan_loi = calib_session.build_plan(S.cfg, S.plan_K), None
    except Exception as e:                       # noqa: BLE001 – trang vẫn chạy
        loi = calib_session.ly_do(e)
        if loi != S.plan_loi:                    # trang hỏi lại nhiều lần: chỉ ghi log khi lý do đổi
            print(f"CANH BAO: khong lap duoc ke hoach diem do: {type(e).__name__}: {e}", flush=True)
        S.plan_loi = loi


def reload_tags():
    """apriltag.yaml đổi -> thay bảng tag tại chỗ (cfg dùng chung mọi chặng) và lập lại kế hoạch điểm đo."""
    with S.lock:
        msg = S.watch.poll() if S.watch is not None else None
    if not msg:
        return
    print(msg, flush=True)
    lap_ke_hoach()


def stage_tags():
    """Nạp lại bảng tag cả khi không ai mở trang (các chặng ảnh đang ngủ) – pi_map chờ cờ "đã nạp" (1.8.2)."""
    while True:
        reload_tags()
        time.sleep(0.5)


def parse_robot(txt):
    """'x_m y_m yaw_deg' (dấu phẩy hoặc cách) -> (x, y, th_rad); rỗng -> None. Sai -> ValueError."""
    txt = (txt or "").strip()
    if not txt:
        return None
    v = [float(p) for p in txt.replace(",", " ").split()]
    if len(v) != 3 or not all(math.isfinite(a) for a in v):
        raise ValueError("can 3 so: x_m y_m yaw_deg")
    return v[0], v[1], math.radians(v[2])


# --------------------------------------------------------------------------------------------- nguồn giả lập
class SimSource:
    """Ảnh tổng hợp đã khử méo (vẽ tag như tests/test_pipeline.render) + hiệu ứng loá / mờ để thấy lý do loại."""

    POSES = [((0.0, 0.0, math.radians(-15)), None), ((0.0, 0.0, math.radians(-15)), "loa"),
             ((-0.4, 0.3, math.radians(15)), "toi"), ((0.0, -0.3, math.radians(-90)), None),
             ((0.6, 0.0, math.radians(0)), "loa")]

    def __init__(self, cfg):
        sys.path.insert(0, os.path.join(PI_NAV, "tests"))
        from test_pipeline import K, render              # chỉ giả lập; cần cv2.aruco
        self.K, self.render, self.cfg = K, render, cfg
        self.cache = {}
        self.t0 = time.monotonic()

    def frame(self):
        k = int((time.monotonic() - self.t0) / 4.0) % len(self.POSES)
        robot, fx = self.POSES[k]
        if k not in self.cache:
            img = 30 + 0.75 * self.render(self.cfg, robot).astype(np.float32)     # trắng ~220 như ảnh thật
            h, w = img.shape
            if fx == "loa":                              # đốm loá trắng lớn ở nửa phải
                yy, xx = np.mgrid[0:h, 0:w]
                img += 400 * np.exp(-(((xx - 0.7 * w) / 90) ** 2 + ((yy - 0.35 * h) / 70) ** 2))
            elif fx == "toi":                            # tối + tương phản thấp
                img = 0.18 * img + 20
            self.cache[k] = np.clip(img, 0, 255).astype(np.uint8)
        return self.cache[k], robot


# --------------------------------------------------------------------------------------------- ống xử lý
class Slot:
    """Hàng đợi dài 1: `put` GHI ĐÈ khung đang chờ (bỏ khung cũ, luôn giữ khung MỚI NHẤT);
    `get` ngủ thật bằng Condition tới khi có khung (không vòng bận)."""

    def __init__(self):
        self.cv = threading.Condition()
        self.item = None
        self.n_drop = 0

    def put(self, item):
        with self.cv:
            if self.item is not None:
                self.n_drop += 1
            self.item = item
            self.cv.notify()

    def get(self, timeout=WAIT_FRAME_S):
        with self.cv:
            if self.item is None:
                self.cv.wait(timeout)
            it, self.item = self.item, None
            return it

    def ready(self):
        """True = đã có khung đang chờ (chặng sau còn đang bận với khung trước)."""
        with self.cv:
            return self.item is not None


def _err(e, nap=0.0):
    with S.lock:
        S.err = str(e) if isinstance(e, SourceError) else f"{type(e).__name__}: {e}"
    if nap:
        time.sleep(nap)


def set_det_threads(loc, cfg, nthreads):
    """Đặt `nthreads` của detector RIÊNG cho tagview, KHÔNG sửa `apriltag.yaml` (localize.py dùng chung file đó).
    Họ tag / quad_decimate giữ nguyên theo cấu hình."""
    loc.detector = tao_detector(cfg, nthreads)
    return loc


def be_nice(level=NICE):
    """Hạ ưu tiên tiến trình xuống `level` (không bao giờ nâng lên): agv-link và localize.py được CPU trước."""
    try:
        cur = os.nice(0)
        if cur < level:
            os.nice(level - cur)
    except OSError:
        pass
    return os.nice(0)


def _ema_fps(dt_ema, t_prev, now):
    """EMA trên KHOẢNG THỜI GIAN rồi mới nghịch đảo (EMA trực tiếp trên 1/dt báo fps cao hơn thực tế).
    -> (dt_ema moi, fps) ; fps = None khi chưa đủ 2 mốc."""
    if t_prev is None:
        return dt_ema, None
    dt = max(now - t_prev, 1e-3)
    dt_ema = dt if dt_ema is None else 0.7 * dt_ema + 0.3 * dt
    return dt_ema, 1.0 / dt_ema


class DetectPacer:
    """Nhịp dò tag: `due(now)` True mỗi 1/hz giây (bộ tích pha, không trôi theo lưới khung vẽ).
    hz <= 0 hoặc >= nhịp khung -> luôn True. Lỡ nhịp quá một chu kỳ thì tính lại từ bây giờ."""

    def __init__(self, hz):
        self.period = 0.0 if hz <= 0 else 1.0 / hz
        self.next = 0.0

    def due(self, now):
        if now < self.next:
            return False
        self.next = now + self.period if now - self.next > self.period else self.next + self.period
        return True


def stage_grab(reader, sim, loc, out_pose, out_disp, fps, detect_hz=None):
    """CHẶNG A: chờ khung mới của camlive -> giải mã JPEG -> KHỬ MÉO MỘT LẦN -> đẩy sang
    chặng C (hiển thị, MỌI khung) và chặng B (giải tư thế, chỉ khung tới nhịp `detect_hz`, 2.2.5).

    Khử méo ngay ở đây nên chỉ `remap` 1 lần cho cả hai đường, và chặng B nhận ảnh đã khử méo
    (`undistorted=True`) – vẫn đúng pipeline localize (cùng kiểm tra độ phân giải, cùng map1/map2).
    Khung chưa tới nhịp dò mà chặng hiển thị còn bận, hoặc tới nhịp dò mà chặng B còn bận -> KHÔNG
    giải mã khung đó. Vòng lặp luôn ngủ đủ chu kỳ 1/fps, kể cả nhánh bỏ khung (2.2.5: trước đây nhánh này
    không ngủ nên giải mã / vẽ vượt fps đặt khi quá tải)."""
    pacer = DetectPacer(DETECT_HZ if detect_hz is None else detect_hz)
    last_seq = -1
    n_sim = 0
    while True:
        t0 = time.monotonic()
        if not S.active() or S.capturing:      # đang chụp điểm hiệu chuẩn: nhường CPU cho measure()
            time.sleep(0.3)
            continue
        try:
            if sim is not None:
                gray, _ = sim.frame()          # giả lập: ảnh đã khử méo sẵn
                n_sim += 1
                item = (n_sim, gray, time.monotonic())
                if pacer.due(item[2]):
                    out_pose.put(item)
                out_disp.put(item)
            else:
                jpg, seq, _t_fr = reader.wait_new(last_seq, WAIT_FRAME_S)   # ngủ thật tới khi có khung mới
                if jpg is None or seq == last_seq:
                    with S.lock:
                        S.err = reader.error or ("dang noi camlive..." if jpg is None else S.err)
                    continue
                last_seq = seq
                now = time.monotonic()
                want_pose = now >= pacer.next and not out_pose.ready()
                want_disp = not out_disp.ready()
                if not (want_pose or want_disp):
                    with S.lock:
                        S.n_skip += 1
                else:
                    t_work = now               # mốc NHẬN khung -> chặng C lấy ra làm proc_ms = ĐỘ TRỄ
                                               # (không gồm thời gian ngồi chờ khung mới của camlive)
                    _t = prof.bat()
                    gray = cv2.imdecode(np.frombuffer(jpg, np.uint8), cv2.IMREAD_GRAYSCALE)   # như CamliveSource
                    prof.ghi("A.imdecode", _t)
                    if gray is None:
                        raise SourceError("JPEG hong")
                    _t = prof.bat()
                    und = tagdiag.undistort_like_localize(loc, gray)     # 1 lần remap cho cả 2 đường
                    prof.ghi("A.undistort", _t)
                    item = (seq, und, t_work)
                    if want_pose and pacer.due(now):
                        out_pose.put(item)
                    if want_disp:
                        out_disp.put(item)
        except SourceError as e:
            _err(e, 1.0)
        except Exception as e:                       # noqa: BLE001 – báo lên trang, không chết luồng
            _err(e, 1.0)
        fps = S.live_fps
        if fps > 0:                      # fps = 0: chạy theo nhịp khung mới của camlive, không giới hạn
            dt = 1.0 / fps - (time.monotonic() - t0)
            if dt > 0:
                time.sleep(dt)


def stage_detect(loc, cfg, src, dst):
    """CHẶNG B (nặng, ~150 ms khi có tag): detect + giải tư thế trên ảnh ĐÃ khử méo của chặng A.
    Mỗi worker có Localizer RIÊNG (detector không dùng chung được giữa các luồng)."""
    while True:
        it = src.get()
        if it is None:
            continue
        seq, und, t_work = it
        try:
            reload_tags()
            _t = prof.bat()
            _und, res, dets = tagdiag.detect_pose(loc, cfg, und, undistorted=True)
            prof.ghi("B.detect_pose", _t)
            prof.dem("B.tag_phat_hien", len(dets))
            dst.put((seq, und, res, dets, t_work))
        except SourceError as e:
            _err(e, 1.0)
        except Exception as e:                       # noqa: BLE001
            _err(e, 1.0)


def stage_describe(loc, cfg, src):
    """CHẶNG B2 (~16 ms): dựng dict chẩn đoán cho trang và công bố kết quả TƯ THẾ (không vẽ, không nén).
    Tách khỏi chặng B để `describe` chạy song song với `detect` -> nhịp tư thế không bị cộng thêm.
    Nhiều worker chặng B có thể xong lệch thứ tự -> kết quả CŨ HƠN kết quả đã công bố thì bỏ."""
    last_pub = -1
    t_prev = dt_ema = None
    while True:
        it = src.get()
        if it is None:
            continue
        seq, und, res, dets, t_work = it
        if seq <= last_pub:                   # kết quả cũ về muộn: bỏ, trang luôn thấy kết quả mới nhất
            with S.lock:
                S.n_late += 1
            continue
        try:
            _t = prof.bat()
            diag = tagdiag.describe(loc, cfg, und, res, dets, robot=S.robot)
            prof.ghi("B2.describe", _t)
            diag["size"] = [int(und.shape[1]), int(und.shape[0])]   # độ phân giải khung THẬT nhận được
            now = time.monotonic()
            last_pub = seq
            dt_ema, fps = _ema_fps(dt_ema, t_prev, now)
            t_prev = now
            with S.lock:
                if fps is not None:
                    S.fps_pose = fps
                S.diag = diag
                S.t_diag = now
                S.t_pose = t_work             # mốc CHỤP khung đã giải tư thế -> chặng C tính TUỔI
                S.err = ""
        except SourceError as e:
            _err(e, 1.0)
        except Exception as e:                       # noqa: BLE001
            _err(e, 1.0)


def stage_draw(src):
    """CHẶNG C (~13 ms): vẽ overlay của kết quả tư thế GẦN NHẤT lên khung MỚI NHẤT rồi nén JPEG và đẩy
    cho trang. Chạy theo nhịp camlive (nhanh hơn chặng tư thế) -> ảnh mượt, còn số tư thế đi kèm TUỔI của
    nó; tuổi > STALE_MS thì overlay vẽ xám + ghi CU (2026-11-26, đề xuất #3 người dùng duyệt)."""
    t_prev = dt_ema = None
    while True:
        it = src.get()
        if it is None:
            continue
        seq, und, t_work = it
        try:
            with S.lock:
                diag, t_pose = S.diag, S.t_pose
            age_ms = 1000 * max(0.0, t_work - t_pose) if diag is not None else None
            stale = age_ms is not None and age_ms > STALE_MS
            _t = prof.bat()
            img = tagdiag.draw_overlay(und, diag, show_sat=S.show_sat, stale=stale)
            prof.ghi("C.draw_overlay", _t)
            _t = prof.bat()
            ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, OVERLAY_JPEG_Q])
            prof.ghi("C.imencode", _t)
            now = time.monotonic()
            dt_ema, fps = _ema_fps(dt_ema, t_prev, now)
            t_prev = now
            with S.lock:
                S.proc_ms = 1000 * (now - t_work)        # độ trễ hiển thị: nhận khung -> vẽ xong
                S.pose_age_ms = age_ms or 0.0
                if fps is not None:
                    S.fps_disp = fps
                S.jpeg = buf.tobytes() if ok else S.jpeg
                S.seq += 1
                S.lock.notify_all()           # /overlay.mjpg đẩy khung mới ngay, không phải hỏi định kỳ
        except SourceError as e:
            _err(e, 1.0)
        except Exception as e:                       # noqa: BLE001
            _err(e, 1.0)


# --------------------------------------------------------------------------------------------- chất lượng ảnh
def quality():
    """Bảng tiêu chuẩn + gợi ý theo khung đang xử lý (None nếu chưa có khung)."""
    with S.lock:
        d, t_d = S.diag, S.t_diag
    if d is None:
        return None
    ex = d["exposure"]
    contrast, src = imgstd.tag_contrast(d)
    ctrls = baseline = None
    if S.mon is not None:
        with S.mon.lock:
            ctrls = S.mon.controls
        baseline = S.mon.baseline_fz
    fz = imgstd.focus_zoom_state(ctrls, baseline) if S.mon is not None else (imgstd.NA, "khong theo doi v4l2")
    tag_ex = imgstd.tag_exposure(d)
    rows, passed = imgstd.evaluate(ex, contrast, d.get("size"), fz, tag_ex)
    return {"rows": rows, "passed": passed, "suggest": imgstd.suggest(ex, contrast, rows, tag_ex),
            "scope": "vung tag" if tag_ex else "toan khung",
            "contrast_src": src, "age_s": round(time.monotonic() - t_d, 1)}


def snapshot_stats():
    """Thống kê ảnh ghi vào snapshot v4l2."""
    with S.lock:
        d, t_d = S.diag, S.t_diag
    if d is None:
        return None
    ex = d["exposure"]
    c, _ = imgstd.tag_contrast(d)
    q = quality()
    return {"chay": round(ex["sat"], 4), "toi": round(ex["dark"], 4), "tb": round(ex["mean"], 1),
            "p99": round(ex["p99"], 1), "tuong_phan_tag": None if c is None else round(c, 1),
            "so_tag_phat_hien": d["n_det"], "so_tag_dung": d["n_used"],
            "dat_chuan": q["passed"] if q else None, "goi_y": q["suggest"] if q else None,
            "tuoi_khung_s": round(time.monotonic() - t_d, 1)}


# --------------------------------------------------------------------------------------------- web
@app.route("/")
def index():
    S.touch()
    return render_template("index.html", info=S.info, live={"fps": S.live_fps, "min": LIVE_FPS_MIN, "max": LIVE_FPS_CAP})


@app.route("/frame.jpg")
def frame():
    S.touch()
    with S.lock:
        jpg = S.jpeg
    if jpg is None:
        return Response(status=204)
    return Response(jpg, mimetype="image/jpeg", headers={"Cache-Control": "no-store"})


@app.route("/api/live", methods=["GET", "POST"])
def api_live():
    """Nút Bật/Tắt Live. POST {on, fps?}: bật/tắt xử lý ảnh (cũng là nhịp tim, trang gửi mỗi 5 s).
    Không ghi gì vào camera / xe / cấu hình; chỉ điều khiển tiến trình này."""
    if request.method == "POST":
        d = request.get_json(silent=True, force=True) or {}
        try:
            fps = None if d.get("fps") in (None, "") else (0.0 if str(d["fps"]).strip().lower() == "max" else float(d["fps"]))
        except (TypeError, ValueError):
            return _json_err("fps phai la so")
        S.live_set(bool(d.get("on")), fps)
    return jsonify({"ok": True, "on": S.active(), "fps": S.live_fps,
                    "fps_min": LIVE_FPS_MIN, "fps_max": LIVE_FPS_CAP, "max": S.live_fps <= 0})


@app.route("/overlay.mjpg")
def overlay_stream():
    """Luồng MJPEG ĐẨY khung overlay ngay khi có khung mới (thay cho việc trang hỏi /frame.jpg định kỳ).
    Chờ bằng Condition nên không vòng bận; mỗi khung gửi đi cũng tính là "có người xem" (S.touch)."""
    def gen():
        last = -1
        while True:
            if not S.active():
                return                        # Live tắt / hết nhịp tim: đóng luồng, trang tự nối lại khi bật
            S.live_beat()
            with S.lock:
                if S.seq == last:
                    S.lock.wait(2.0)
                jpg, seq = S.jpeg, S.seq
            if jpg is None or seq == last:
                continue                      # hết 2 s không có khung mới: vòng lại (vẫn giữ kết nối)
            last = seq
            yield (b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: "
                   + str(len(jpg)).encode() + b"\r\n\r\n" + jpg + b"\r\n")
    return Response(gen(), mimetype="multipart/x-mixed-replace; boundary=frame",
                    headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})


@app.route("/api/diag")
def api_diag():
    S.touch()
    rss, avail = mem_mb()
    cpu_pct, cpu_sys = CPU.doc()
    extra = _extra()                 # ngoài khoá: quality() tự lấy S.lock
    pipe = _pipe_stats()             # ngoài khoá: hàm này tự lấy khoá của từng Slot
    with S.lock:
        return jsonify({"seq": S.seq, "diag": S.diag, "err": S.err, "proc_ms": round(S.proc_ms),
                        "fps": round(S.fps_disp, 1),            # giữ tên cũ = fps HIỂN THỊ
                        "fps_disp": round(S.fps_disp, 1), "fps_pose": round(S.fps_pose, 1),
                        "pose_age_ms": round(S.pose_age_ms), "stale": S.pose_age_ms > STALE_MS,
                        "stale_ms": STALE_MS, "ong": pipe, "show_sat": S.show_sat,
                        "live": S.active(), "live_fps": S.live_fps,
                        "robot": None if S.robot is None else [S.robot[0], S.robot[1], math.degrees(S.robot[2])],
                        "ram_mb": round(rss), "avail_mb": round(avail),
                        "cpu_pct": None if cpu_pct is None else round(cpu_pct, 1),
                        "cpu_sys": None if cpu_sys is None else round(cpu_sys, 1), "info": S.info,
                        "quality": None, "v4l2": None, "verify": None, "prof": prof.baocao()} | extra)


@app.route("/api/prof/xoa", methods=["POST", "GET"])
def api_prof_xoa():
    """Xoá bộ đếm thời gian theo chặng (chỉ số đo, không ảnh hưởng xử lý). Không cần xác nhận."""
    S.touch()
    prof.xoa()
    return jsonify({"ok": True})


def _pipe_stats():
    """Số khung bỏ của từng chặng (chẩn đoán hiệu năng, không ảnh hưởng kết quả)."""
    out = {"khong_giai_ma": S.n_skip, "ve_muon": S.n_late}
    for name, sl in S.slots.items():
        out["bo_" + name] = sl.n_drop
    return out


def _extra():
    out = {"quality": quality(), "verify": _verify_now()[0]}
    m = S.mon
    if m is not None:
        with m.lock:
            ev = m.event
            out["v4l2"] = {"device": m.device, "error": m.error, "n_ctrl": len(m.controls or {}),
                           "event": None if ev is None or ev["id"] == S.hidden_event else ev}
            out["v4l2"]["canh"] = m.canh()
    return out


def _verify_now():
    """(kết quả kiểm chứng, vị trí thật, diag) – so pose localize với 'Vị trí xe THẬT' đã nhập."""
    with S.lock:
        d, rb = S.diag, S.robot
    if rb is None or d is None:
        return None, rb, d
    real = (rb[0], rb[1], math.degrees(rb[2]))
    return verify.compare(real, d.get("pose"), d.get("conf")), real, d


def _v4l2_lock():
    """Lý do khoá bảng camera; S.v4l2_lock_fn chỉ được gắn trong main() (hỏi pi_map), test tự gắn giả."""
    fn = getattr(S, "v4l2_lock_fn", None)
    return fn() if fn else ""


def _v4l2_chan():
    """Lý do chặn thao tác ghi / lưu THỦ CÔNG: xe đang chạy, hoặc đang ở chế độ Agent tự chỉnh."""
    return _v4l2_lock() or che_do.chan_ghi()


def _tc_kiem():
    """Lý do không được tự chỉnh: có lượt chạy, hoặc xe không đứng yên theo ODO."""
    return _v4l2_lock() or (S.odo_fn() if S.odo_fn else "")


def _tc_giu(on):
    """Giữ / nhả nguồn ảnh khi tự chỉnh (chung cờ với chụp mẫu: hai việc không chạy cùng lúc). -> lý do từ chối."""
    with S.lock:
        if on and S.capturing:
            return "đang chụp mẫu, chờ xong"
        S.capturing = bool(on)
    return ""


class _DoGiai:
    """Bọc bộ dò tag của Localizer chụp mẫu để tách thời gian giải tag khỏi thời gian tính pose."""

    def __init__(self, det):
        self.det, self.giay = det, 0.0

    def detect(self, anh):
        t = time.monotonic()
        try:
            return self.det.detect(anh)
        finally:
            self.giay += time.monotonic() - t


def _tc_do(n, kiem, du=None):
    """Đo tối đa `n` khung MỚI (nhận sau khi giá trị vừa ghi đã ổn định) bằng đúng pipeline localize; du(khung) -> thôi."""
    loc = _calib_loc()
    goc = loc.detector
    loc.detector = _DoGiai(goc)
    try:
        return _tc_do_khung(loc, n, kiem, du)
    finally:
        loc.detector = goc


def _tc_do_khung(loc, n, kiem, du):
    t0 = time.monotonic()
    moc, seq, t_dau = t0 + tu_chinh.ON_DINH_S, -1, None
    t_lay = t_xl = 0.0
    nhip = []                                        # (số khung đã nhận, giờ nhận): đo nhịp camera
    khung, t_cu, han = [], 0.0, time.monotonic() + tu_chinh.CHO_KHUNG_S
    while len(khung) < n:
        kiem()
        S.hold_cam()
        if S.sim is not None:
            time.sleep(0.02)
            und = S.sim.frame()[0]
        else:
            jpg, seq, t_fr = S.reader.wait_new(seq, WAIT_FRAME_S)
            if jpg is not None and t_fr >= moc - 0.25:
                nhip = [nhip[0] if nhip else (seq, t_fr), (seq, t_fr)]
            if jpg is None or t_fr < moc or t_fr <= t_cu:
                if time.monotonic() > han:
                    raise SourceError(S.reader.error or "không có khung mới từ camlive")
                continue
            t_cu, han = t_fr, time.monotonic() + tu_chinh.CHO_KHUNG_S
            nay = time.monotonic()                   # khung đầu: từ lúc ghi xong; khung sau: từ lúc xử lý xong khung trước
            if t_dau is None:
                t_dau = nay
            else:
                t_lay += nay - t_xong
            t_xong = nay
            raw = cv2.imdecode(np.frombuffer(jpg, np.uint8), cv2.IMREAD_GRAYSCALE)
            if raw is None:
                continue
            und = tagdiag.undistort_like_localize(loc, raw)
        t_a = time.monotonic()
        res = loc.process_undistorted(und, lenient=True)
        t_xl += time.monotonic() - t_a
        dung = [o for o in res["tags"] if "reject" not in o]
        ex, p = tagdiag.exposure_stats(und), res["pose"]
        khung.append({"sang_tag": tagdiag.sang_vung_tag(und, [o["goc_px"] for o in dung]), "ids": [o["id"] for o in dung], "margin": [o["margin"] for o in dung],
                      "reproj": [o["reproj"] for o in dung], "sat": ex["sat"], "dark": ex["dark"], "mean": ex["mean"],
                      "pose": None if p is None else (p[0], p[1], math.degrees(p[2]))})
        if len(khung) == 3 and not any(k["ids"] for k in khung):
            break                                    # ba khung đầu không thấy gì: bỏ sớm, dành giờ cho giá trị khác
        if du is not None and du(khung):
            break
        t_xong = time.monotonic()
    cho = (t_dau or t0) - t0
    giai = loc.detector.giay
    dt = nhip[1][1] - nhip[0][1] if nhip else 0.0
    return dict(tu_chinh.tong_hop(khung), fps=(nhip[1][0] - nhip[0][0]) / dt if dt > 0 else None, gio_ms={
        "cho": 1000 * cho, "lay": 1000 * t_lay, "giai": 1000 * giai, "pose": 1000 * (t_xl - giai),
        "khac": 1000 * max(0.0, time.monotonic() - t0 - cho - t_lay - t_xl)})


def _che_do_kq():
    return {"che_do": che_do.dang_dung(), "su_kien": che_do.su_kien()[:5],
            "tu_chinh": S.tc.xem() if S.tc is not None else None}


@app.route("/api/v4l2/controls")
def api_v4l2_controls():
    """Giá trị control hiện tại (CHỈ ĐỌC) cho bảng điều khiển."""
    S.touch()
    why = _v4l2_lock()
    d = {"ok": False, "controls": [], "khoa": bool(why), "ly_do": why, "nap": v4l2mon.nap_line(S.v4l2_nap)}
    d.update(_che_do_kq())
    if S.mon is None:
        return jsonify(dict(d, error="khong theo doi v4l2 (--no-v4l2)"))
    try:
        now = S.mon.read()
        return jsonify(dict(d, ok=True, controls=v4l2mon.panel_controls(now), canh=S.mon.canh(now)))
    except (OSError, ValueError, subprocess.SubprocessError) as e:
        return jsonify(dict(d, error=str(e)))


@app.route("/api/v4l2/set", methods=["POST"])
def api_v4l2_set():
    """Người dùng kéo thanh trượt / gõ ô số: ghi MỘT control (danh sách cho phép) rồi đọc lại."""
    S.touch()
    if not loc_service.allowed_ip(request.remote_addr):
        return _json_err("chi cho phep tu 127.0.0.1 hoac Tailscale", 403)
    d = request.get_json(silent=True) if request.is_json else None
    if not isinstance(d, dict):
        return _json_err("can than JSON", 415)
    if S.mon is None:
        return _json_err("khong theo doi v4l2 (--no-v4l2)")
    why = _v4l2_chan()
    if why:
        return _json_err(why, 409, khoa=True, ly_do=why)
    res = v4l2mon.set_one(S.mon.device, d.get("name"), d.get("value"), S.mon.read, S.mon.set_fn)
    after = res["controls"]
    if after is not None:
        with S.mon.lock:
            S.mon.controls = after
        S.mon.prev = after                      # tránh banner "da doi" do chính lần ghi này
        if res["ok"]:
            S.mon.lech.pop(res["name"], None)   # người dùng tự đặt giá trị mới
        elif res.get("da_ghi"):
            S.mon.lech[res["name"]] = res["want"]
        res["canh"] = S.mon.canh(after)
        res["controls"] = v4l2mon.panel_controls(after)
    return jsonify(res)


@app.route("/api/v4l2/list")
def api_v4l2_list():
    S.touch()
    if S.mon is None:
        return jsonify([])
    out = []
    for n in v4l2mon.list_snapshots(S.mon.folder):
        try:
            doc = v4l2mon.load_snapshot(S.mon.folder, n)
        except (OSError, ValueError):
            continue
        out.append({"file": n, "time": doc.get("time"), "reason": doc.get("reason"),
                    "note": doc.get("note", ""),
                    "changed": [v4l2mon.format_change(c) for c in doc.get("changed", [])]})
    return jsonify(out)


@app.route("/api/v4l2/file/<name>")
def api_v4l2_file(name):
    S.touch()
    try:
        return jsonify(v4l2mon.load_snapshot(S.mon.folder, name))
    except (OSError, ValueError, AttributeError) as e:
        return jsonify({"error": str(e)}), 404


@app.route("/api/v4l2/save", methods=["POST"])
def api_v4l2_save():
    """Lưu MỘT file cấu hình: toàn bộ control đọc được + thống kê ảnh lúc lưu + ghi chú. Không ghi đè."""
    S.touch()
    if S.mon is None:
        return _json_err("khong theo doi v4l2 (--no-v4l2)")
    why = che_do.chan_ghi()                     # đang dò thì control là giá trị thử, không được lưu thành cấu hình
    if why:
        return _json_err(why, 409, khoa=True, ly_do=why)
    note = (request.get_json(silent=True) or {}).get("note") or ""
    try:
        ctrls = S.mon.read()
        name, changes = S.mon.save(ctrls, "nguoi dung luu", note=note)
    except (OSError, ValueError) as e:
        return _json_err(f"khong luu duoc: {e}", 500)
    return jsonify({"ok": True, "file": name, "n_ctrl": len(ctrls),
                    "changed": [v4l2mon.format_change(c) for c in changes]})


@app.route("/api/v4l2/plan")
def api_v4l2_plan():
    """Xem TRƯỚC sẽ ghi những control nào của file đang chọn (không ghi gì) – để trang hỏi xác nhận."""
    S.touch()
    try:
        doc = v4l2mon.load_snapshot(S.mon.folder, request.args.get("file", ""))
    except (OSError, ValueError, AttributeError) as e:
        return jsonify({"error": str(e)}), 404
    plan, skip = v4l2mon.plan_writes(doc.get("controls"))
    return jsonify({"file": request.args.get("file"), "time": doc.get("time"), "note": doc.get("note", ""),
                    "plan": plan, "skip": skip, "allow": list(v4l2mon.ALLOW_CTRLS)})


@app.route("/api/v4l2/apply", methods=["POST"])
def api_v4l2_apply():
    """GHI control của file đang chọn vào camera, chỉ khi
    người dùng bấm nút "Tải cấu hình đang chọn" HAI LẦN (lần 1 xem /api/v4l2/plan, lần 2 trong 4 s mới gọi đây; phải kèm confirm = true). Chỉ control trong ALLOW_CTRLS;
    đúng thứ tự (auto_exposure trước exposure, white_balance_automatic trước temperature); ghi xong ĐỌC LẠI so khớp."""
    S.touch()
    if S.mon is None:
        return _json_err("khong theo doi v4l2 (--no-v4l2)")
    d = request.get_json(silent=True) or {}
    if not d.get("confirm"):
        return _json_err("thieu xac nhan cua nguoi dung", 409, need_confirm=True)
    why = _v4l2_chan()
    if why:
        return _json_err(why, 409, khoa=True, ly_do=why)
    try:
        doc = v4l2mon.load_snapshot(S.mon.folder, d.get("file") or "")
    except (OSError, ValueError) as e:
        return _json_err(f"khong doc duoc file: {e}", 404)
    if not v4l2mon.plan_writes(doc.get("controls"))[0]:
        return _json_err("file khong co control nao duoc phep ghi")
    after, err, results = None, "", []
    try:
        plan, skip = v4l2mon.plan_writes(doc.get("controls"), S.mon.read())
        results, after, bad, _held = v4l2mon.apply_verified(S.mon.device, plan, S.mon.read, S.mon.set_fn)
        S.mon.lech = {r["name"]: r["want"] for r in bad}
    except OSError as e:
        plan, skip = v4l2mon.plan_writes(doc.get("controls"))
        err = str(e)
    with S.mon.lock:
        if after:
            S.mon.controls = after
    S.mon.prev = after or S.mon.prev            # tránh banner "da doi" do chính lần ghi này
    return jsonify({"ok": True, "file": d.get("file"), "plan": plan, "skip": skip, "results": results,
                    "compare": v4l2mon.compare_controls(plan, after), "read_error": err})


@app.route("/api/v4l2/che_do", methods=["GET", "POST"])
def api_v4l2_che_do():
    """GET: chế độ + trạng thái tự chỉnh (chỉ đọc). POST {che_do, confirm: true}: nút "Xác nhận"."""
    if request.method == "GET":
        return jsonify(dict(_che_do_kq(), ok=True))
    if not loc_service.allowed_ip(request.remote_addr):
        return _json_err("chi cho phep tu 127.0.0.1 hoac Tailscale", 403)
    d = request.get_json(silent=True) if request.is_json else None
    if not isinstance(d, dict):
        return _json_err("can than JSON", 415)
    if S.tc is None:
        return _json_err("khong theo doi v4l2 (--no-v4l2)")
    if d.get("che_do") not in che_do.TEN:
        return _json_err("chế độ không hợp lệ")
    if d.get("confirm") is not True:
        return _json_err("thieu xac nhan cua nguoi dung", 409, need_confirm=True)
    with S.tc.khoa:                             # không để một lần dò bắt đầu xen giữa kiểm và đổi
        why = "đang tự chỉnh, bấm Dừng trước" if S.tc.dang_do() else _v4l2_lock()
        if why:
            return _json_err(why, 409, ly_do=why)
        try:
            doi = che_do.dang_dung() != d["che_do"]
            che_do.dat(d["che_do"], request.remote_addr)
        except OSError as e:
            return _json_err(f"không ghi được chế độ: {e}", 500)
        if doi:
            S.tc.xoa()                          # đề xuất cũ thuộc cấu hình trước lúc đổi
    return jsonify(dict(_che_do_kq(), ok=True))


@app.route("/api/v4l2/tu_chinh/<any(bat, dung, ap_dung, quay_lai):viec>", methods=["POST"])
def api_v4l2_tu_chinh(viec):
    """Nút Tự chỉnh / Dừng / Áp dụng / Quay lại bộ cũ. Không việc nào tự ghi bộ đề xuất: chỉ `ap_dung`."""
    if not loc_service.allowed_ip(request.remote_addr):
        return _json_err("chi cho phep tu 127.0.0.1 hoac Tailscale", 403)
    d = request.get_json(silent=True) if request.is_json else None
    if not isinstance(d, dict):
        return _json_err("can than JSON", 415)
    if S.tc is None:
        return _json_err("khong theo doi v4l2 (--no-v4l2)")
    ten, lech = None, []
    if viec == "bat":
        loi = S.tc.bat("khoi_dong" if d.get("nguon") == "khoi_dong" else "web", d.get("cach"))
    elif viec == "dung":
        loi = S.tc.dung()
    elif viec == "ap_dung":
        loi, ten, lech = S.tc.ap_dung()
    else:
        loi, lech = S.tc.quay_lai()
    kq = dict(_che_do_kq(), ok=not loi, error=loi, ly_do=loi, file=ten, lech=lech)
    return jsonify(kq), 409 if loi else 200


@app.route("/api/loc/status")
def api_loc_status():
    """Trạng thái agv-loc (`systemctl is-active`). Chỉ đọc. KHÔNG gọi S.touch(): hỏi trạng thái không đánh thức xử lý ảnh."""
    return jsonify(dict(loc_service.status(), ok=True, allowed=loc_service.allowed_ip(request.remote_addr)))


@app.route("/api/loc/start", methods=["POST"])
def api_loc_start():
    """BẬT agv-loc.service. Chỉ từ 127.0.0.1 / Tailscale; đòi confirm = true; không nhận tham số nào khác."""
    if not loc_service.allowed_ip(request.remote_addr):
        return _json_err("chi cho phep tu 127.0.0.1 hoac Tailscale", 403)
    d = request.get_json(silent=True)          # chỉ nhận Content-Type JSON -> trang lạ không POST chéo được
    if not isinstance(d, dict) or d.get("confirm") is not True:
        return _json_err("thieu xac nhan cua nguoi dung", 409, need_confirm=True)
    code, body = loc_service.start()
    return jsonify(body), code


@app.route("/api/v4l2/dismiss", methods=["POST"])
def api_v4l2_dismiss():
    S.touch()
    if S.mon is not None and S.mon.event:
        S.hidden_event = S.mon.event["id"]
    return jsonify({"ok": True})


@app.route("/api/opts", methods=["POST"])
def api_opts():
    S.touch()
    d = request.get_json(silent=True) or {}
    if "show_sat" in d:
        S.show_sat = bool(d["show_sat"])
    if "robot" in d:
        try:
            S.robot = parse_robot(d["robot"])
        except ValueError as e:
            return jsonify({"ok": False, "error": str(e)}), 400
    return jsonify({"ok": True})


# ------------------------------------------------------------------------- hướng dẫn đặt xe theo bảng tag
def _calib_loc():
    if S.calib_loc is None:
        if S.sim is not None:
            S.calib_loc = calib_session.identity_remap(Localizer(S.cfg, camera_matrix=S.sim.K))
        else:
            S.calib_loc = Localizer(S.cfg)
    return S.calib_loc


def _json_err(msg, code=400, **kw):
    return jsonify({"ok": False, "error": msg, **kw}), code


@app.route("/api/calib/plan")
def api_calib_plan():
    """Kế hoạch điểm đo (hướng dẫn đo thước + bảng 'camera thấy tag nào' + sơ đồ phòng). CHỈ ĐỌC."""
    S.touch()
    reload_tags()
    # "Cập nhật map" bên pi_map đổi tường / vùng chạy, hoặc lần trước lỗi -> lập lại
    if S.cfg is not None and S.plan_K is not None and (S.plan_loi or not S.plan or calib_session.plan_cu(S.plan)):
        lap_ke_hoach()
    if not S.plan:
        return _json_err(S.plan_loi or "chưa có cấu hình định vị", 200)      # trang vẫn chạy, chỉ hiện lý do
    return jsonify(dict(S.plan, loi_lap_lai=S.plan_loi) if S.plan_loi else S.plan)


# ----------------------------------------------- "Đặt xe theo bảng tag": mốc lộ trình + đo thước rìa bánh (2.0.0)
def _walls():
    return place_log.tuong_phong.tuong_dang_dung(S.maps_dir)


def _marks():
    """Mốc của AGV Map + cảnh báo sát tường (cùng luật với các điểm Tag)."""
    walls, khung = _walls(), place_log.tuong_phong.khung_dang_dung(S.maps_dir)
    pcp = calib_session.pcp
    return [dict(m, warns=pcp.check_bounds(m["x_mm"], m["y_mm"], walls, khung))
            for m in place_log.moc_lo_trinh(S.maps_dir)]


def _read_json(src):
    try:
        if src.startswith("http"):
            with urllib.request.urlopen(src, timeout=1.5) as r:
                return json.load(r)
        with open(src, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def _pose_web():
    live = _read_json(S.live_url) if S.live_url else None
    info = (_read_json(S.pose_file) or {}) if S.pose_file else None
    return place_log.pose_web(live, info)


@app.route("/api/pin")
def api_pin():
    """Pin + cờ mức của ESP, chép từ AGV Map (CHỈ GET). AGV Map không trả lời -> live = null. Không đánh thức xử lý ảnh."""
    d = _read_json(S.live_url) if S.live_url else None
    return jsonify({"live": {k: d.get(k) for k in ("frame_age_s", "sta", "batt")} if isinstance(d, dict) else None})


@app.route("/api/place/marks")
def api_place_marks():
    S.touch()
    wx, wy = place_log.goc_tuong(_walls())
    return jsonify({"marks": _marks(), "wall_x": wx, "wall_y": wy, "rong": place_log.RONG_MM,
                    "tuong": {t: place_log.cac_tuong(t, _walls(), getattr(S.cfg, "tags", None)) for t in "xy"}})


@app.route("/api/place/log")
def api_place_log():
    S.touch()
    return jsonify({"rows": place_log.lich_su(S.data_root, request.args.get("diem", ""))})


def _so(d, k, thap=0.0, cao=20000.0):
    try:
        v = float(d[k])
    except (KeyError, TypeError, ValueError):
        raise ValueError(f"thieu so {k}") from None
    if not (math.isfinite(v) and thap <= v <= cao):
        raise ValueError(f"{k} ngoai khoang {thap:g}..{cao:g}")
    return v


def _odo_web():
    """(x_mm, y_mm, th_deg) odometry của AGV Map còn mới (≤ 5 s), hoặc None."""
    p = ((_read_json(S.live_url) if S.live_url else None) or {}).get("pose")
    if not p or p.get("age_s", 99) > thuc_te.CAM_MOI_S:
        return None
    return p["x_mm"], p["y_mm"], math.degrees(p["th_mrad"] / 1000.0)


def _pose_cam():
    """Tâm xe theo camera (mm, mm, độ): Live còn mới thì lấy từ đó, không thì POSE localize vừa gửi (≤ 5 s); không có -> None."""
    with S.lock:
        diag = S.diag if S.diag_fresh() else None
    if diag is not None:
        p = diag.get("pose")
        return p and (1000 * p["x"], 1000 * p["y"], p["yaw"])
    c = thuc_te.camera_moi(os.path.dirname(S.pose_file)) if S.pose_file else None
    return c and (c["x_mm"], c["y_mm"], c["yaw_deg"])


def _save_tu_do(d, do, rong, wall):
    """Tab "Tự do": không có điểm kế hoạch. Ghi data/<ngày>/vi_tri_thuc.csv (đúng cột thuc_te.COT)."""
    try:
        huong = _so(d, "huong", -180, 180)
        cam = thuc_te.camera_moi(os.path.dirname(S.pose_file)) if S.pose_file else None
        row, canh = thuc_te.ghi(S.data_root, do, huong, wall, web=_odo_web(), cam=cam,
                                luot=d.get("luot", ""), ghi_chu=d.get("ghi_chu", ""), rong=rong)
    except ValueError as e:
        return {"ok": False, "error": str(e)}, 400
    except OSError as e:
        return {"ok": False, "error": f"khong ghi duoc file: {e}"}, 500
    kq = {k: row[k] for k in ("x_that", "y_that", "th_that", "kc_banh_mm")}
    return {"ok": True, "file": os.path.join(S.data_root, time.strftime("%Y-%m-%d"), thuc_te.TEN), "kq": kq, "canh": canh,
            "row": row}, 200


@app.route("/api/place/save", methods=["POST"])
def api_place_save():
    """Ghi MỘT lượt đo (đường cũ; trang dùng /api/do/luu). Điểm Tag / mốc đòi Live bật."""
    S.touch()
    d = request.get_json(silent=True)
    if not isinstance(d, dict):
        return _json_err("can than JSON")
    j, ma = _luu_luot(d, True)
    j.pop("row", None)
    return jsonify(j), ma


def _luu_luot(d, can_live):
    """Ghi một lượt đo -> (dict trả lời, mã HTTP); ghi được thì có thêm `row`. Toạ độ kế hoạch do máy chủ tự lấy (không tin số
    của trang), trừ hướng sửa tay của mốc. Lệch camera quá ngưỡng mà chưa `xac_nhan` -> 409, không ghi. can_live = False: Live tắt vẫn ghi, cột camera để trống."""
    def _json_err(msg, code=400):
        return {"ok": False, "error": msg}, code
    diem = str(d.get("diem", ""))
    try:
        do = [_so(d, k) for k in place_log.DO]
        rong = _so(d, "rong", 50, 600)
        tags = getattr(S.cfg, "tags", None)
        wall = place_log.chon_tuong_tu(_walls(), tags, d)
        cam_xe = None if d.get("xac_nhan") is True else _pose_cam()
        so = place_log.doi_chieu(do, wall, cam_xe, _walls(), tags) if cam_xe else {"qua": False}
    except (TypeError, ValueError) as e:
        return _json_err(str(e))
    if so["qua"]:
        return {"ok": False, "can_xac_nhan": True, "error": f"lệch camera {so['lech_mm']} mm, {so['lech_deg']:g}°, chưa xác nhận", **so}, 409
    if diem == place_log.TU_DO:
        return _save_tu_do(d, do, rong, wall)
    extra, tag = {}, None
    if place_log.loai_diem(diem) == "tag":
        plan = S.plan or {}
        pt = next((p for p in plan.get("points", []) if f"ID{p['tag_id']}" == diem), None)
        if pt is None:
            return _json_err(f"khong co diem {diem}", 404)
        kh = (pt["x_mm"], pt["y_mm"], pt["yaw_deg"])
        tag = next(t for t in plan["tags"] if t["id"] == pt["tag_id"])
    else:
        m = next((m for m in _marks() if m["moc"] == diem), None)
        if m is None:
            return _json_err(f"khong co moc {diem}", 404)
        if (d.get("o_i", m["i"]), d.get("o_j", m["j"])) != (m["i"], m["j"]):
            return _json_err(f"moc {diem} da doi ben AGV Map: tai lai trang", 409)
        try:
            yaw = _so(d, "yaw", -180, 180) if d.get("yaw") not in (None, "") else m["yaw_deg"]
        except ValueError as e:
            return _json_err(str(e))
        kh = (m["x_mm"], m["y_mm"], yaw)
        extra = {"o_i": m["i"], "o_j": m["j"], "xoay_deg": m["xoay"]}
    if not S.diag_fresh():
        if can_live:
            return _json_err("Live dang tat: bat Live de co khung moi truoc khi ghi")
        diag = {}
    else:
        with S.lock:
            diag = S.diag or {}
    c = diag.get("camera")
    cam = (place_log.tron(c["x"] * 1000), place_log.tron(c["y"] * 1000), c["yaw"]) if c else None
    try:
        kq = place_log.tinh(do, wall, kh, rong)
    except ValueError as e:
        return _json_err(str(e))
    if tag is not None:
        ngang = abs(tag["normal_x"]) > abs(tag["normal_y"])       # tag trên tường ±x: toạ độ dọc tường là y
        n = tag["normal_x"] if ngang else tag["normal_y"]
        cx = float(((S.plan or {}).get("cam_ext") or {}).get("x_m", 0.0)) * 1000.0
        th = math.radians(kq["th_that"])
        seen = next((t for t in diag.get("tags") or [] if t.get("id") == tag["id"]), {})
        extra = {"tuong": ("-" if n > 0 else "+") + ("x" if ngang else "y"),
                 "bang_doc_tuong_mm": place_log.tron(tag["y_mm"] if ngang else tag["x_mm"]),
                 "cam_dat_x": place_log.tron(kq["x_that"] + cx * math.cos(th)),
                 "cam_dat_y": place_log.tron(kq["y_that"] + cx * math.sin(th)),
                 "dist_m": seen.get("dist_m", "")}
    row, kq = place_log.dong_moi(diem, do, kh, wall, rong, luot=str(d.get("luot", ""))[:20],
                                 ghi_chu=str(d.get("ghi_chu", ""))[:200], gio=time.strftime("%H:%M:%S"),
                                 web=_pose_web(), cam=cam, extra=extra)
    try:
        path = place_log.them_dong(S.data_root, place_log.loai_diem(diem), time.strftime("%Y-%m-%d"), row)
    except OSError as e:
        return _json_err(f"khong ghi duoc file: {e}", 500)
    return {"ok": True, "file": path, "kq": kq, "row": row}, 200


@app.route("/api/place/delete", methods=["POST"])
def api_place_delete():
    """Xoá lượt đo cuối của một điểm (chỉ dòng do trang này ghi); đòi confirm."""
    S.touch()
    d = request.get_json(silent=True)
    if not isinstance(d, dict) or d.get("confirm") is not True:
        return _json_err("thieu xac nhan cua nguoi dung", 409)
    try:
        path = place_log.xoa_cuoi(S.data_root, str(d.get("diem", "")))
    except OSError as e:
        return _json_err(f"khong ghi duoc file: {e}", 500)
    if path is None:
        return _json_err("khong co dong nao de xoa", 404)
    return jsonify({"ok": True, "file": path})


@app.route("/api/place/csv")
def api_place_csv():
    loai = request.args.get("loai")
    loai = loai if loai in place_log.TEP else "tag"          # tag | moc | tudo | dotag
    path = place_log.tep_moi_nhat(S.data_root, loai)
    if path is None:
        return _json_err("chua co file", 404)
    with open(path, "rb") as fh:
        body = fh.read()
    ten = f"{os.path.basename(os.path.dirname(path))}_{place_log.TEP[loai]}"
    return Response(body, mimetype="text/csv", headers={"Content-Disposition": f"attachment; filename={ten}"})


# ------------------------------------------------------------------------- "Đo tag tại chỗ" (2.3.0)
def _xe_nguon(nguon, diem):
    """Tư thế xe theo nguồn: "thuoc" (lượt thước ≤ 10 phút của tab), "web" (pose AGV Map), "localize" (chỉ xem)."""
    if nguon == "thuoc":
        return do_tag.pose_thuoc(place_log.lich_su(S.data_root, diem))
    if nguon == "web":
        return do_tag.pose_web(_odo_web(), _pose_web())
    if nguon == "localize":
        with S.lock:
            return do_tag.pose_localize(S.diag)
    return {"loi": "nguồn tư thế xe không hợp lệ"}


@app.route("/api/dotag/xem")
def api_dotag_xem():
    """Chỉ đọc: mỗi tag đang thấy (cả tag lạ) một hàng, từ kết quả dò của Live (không chạy lại detector)."""
    S.touch()
    nguon = request.args.get("nguon", "thuoc")
    if not S.diag_fresh() or S.plan_K is None:
        return jsonify({"ok": True, "live": False, "tags": [], "xe": None,
                        "thong_bao": "Live đang tắt hoặc kết quả dò cũ: bật Live để xem tag"})
    xe = _xe_nguon(nguon, request.args.get("diem", ""))
    with S.lock:
        diag = S.diag or {}
    pose = None if "loi" in xe else do_tag.pose_m(xe)
    hang = [do_tag.hang_xem(r, S.plan_K, S.cfg, pose) for r in diag.get("tags") or []]
    return jsonify({"ok": True, "live": True, "tags": hang, "nguon": nguon, "loi_xe": xe.get("loi", ""),
                    "xe": None if pose is None else {k: xe[k] for k in ("x_mm", "y_mm", "th_deg", "nguon_pose")}})


@app.route("/api/dotag/save", methods=["POST"])
def api_dotag_save():
    """Lưu MỘT tag: N khung dò mới -> trung vị -> data/<ngày>/do_tag_tai_cho.csv. Cấm nguồn localize."""
    S.touch()
    d = request.get_json(silent=True)
    if not isinstance(d, dict):
        return _json_err("can than JSON")
    nguon = str(d.get("nguon", ""))
    if nguon == "localize":
        return _json_err("nguon localize chi de xem: chon 'thuoc' hoac 'web' de luu", 400)
    if nguon not in do_tag.NGUON:
        return _json_err("nguon tu the xe khong hop le")
    try:
        tag_id = int(d["tag_id"])
        n = int(d.get("n", do_tag.N_MAC_DINH))
        if not do_tag.N_MIN <= n <= do_tag.N_MAX:
            raise ValueError("n ngoai khoang")
        z_thuoc = "" if d.get("z_thuoc") in (None, "") else _so(d, "z_thuoc", 0, 3000)
        doc = "" if d.get("doc_tuong_thuoc") in (None, "") else _so(d, "doc_tuong_thuoc", -20000, 20000)
    except (KeyError, TypeError, ValueError) as e:
        return _json_err(f"so khong hop le: {e}")
    if not S.diag_fresh() or S.plan_K is None:
        return _json_err("Live dang tat hoac ket qua do cu: bat Live de co khung moi truoc khi ghi")
    diem = str(d.get("diem", ""))[:20]
    xe = _xe_nguon(nguon, diem)
    if "loi" in xe:
        return _json_err(xe["loi"])
    pose = do_tag.pose_m(xe)

    def lay():
        return S.t_diag, S.diag, S.diag_fresh()
    rows, loi = do_tag.thu_khung(lay, n, tag_id, n / DETECT_HZ + 4.0, giu=S.hold_cam)
    if loi:
        return _json_err(loi)
    obs = [do_tag.do_mot_tag(r, S.plan_K, S.cfg, pose) for r in rows]
    if any(o is None for o in obs):
        return _json_err(f"tag {tag_id}: khong xep duoc 4 goc o mot so khung, khong ghi")
    row = do_tag.dong_ghi(diem, xe, S.cfg.tags.get(tag_id), do_tag.trung_vi(obs), S.cfg, z_thuoc, doc,
                          str(d.get("ghi_chu", ""))[:200], time.strftime("%H:%M:%S"))
    try:
        path = place_log.them_dong(S.data_root, "dotag", time.strftime("%Y-%m-%d"), row)
    except OSError as e:
        return _json_err(f"khong ghi duoc file: {e}", 500)
    return jsonify({"ok": True, "file": path, "row": row})


@app.route("/api/dotag/log")
def api_dotag_log():
    S.touch()
    rows = place_log._doc(place_log.duong_dan(S.data_root, "dotag", time.strftime("%Y-%m-%d")))[1]
    return jsonify({"rows": rows, "goi_y": do_tag.goi_y(rows, getattr(S.cfg, "tags", {}) or {})})


@app.route("/api/dotag/delete", methods=["POST"])
def api_dotag_delete():
    """Xoá dòng đo tag cuối cùng (của hôm nay); đòi confirm."""
    S.touch()
    d = request.get_json(silent=True)
    if not isinstance(d, dict) or d.get("confirm") is not True:
        return _json_err("thieu xac nhan cua nguoi dung", 409)
    path = place_log.duong_dan(S.data_root, "dotag", time.strftime("%Y-%m-%d"))
    cot, rows = place_log._doc(path)
    if not rows:
        return _json_err("khong co dong nao de xoa", 404)
    try:
        place_log._ghi(path, cot, rows[:-1])
    except OSError as e:
        return _json_err(f"khong ghi duoc file: {e}", 500)
    return jsonify({"ok": True, "file": path})


@app.route("/api/do_thuc/thong_ke")
def api_tk():
    """Sai số odometry / camera so với thước, tính từ cả ba tệp đo; chỉ chạy khi trang hỏi (không luồng nền)."""
    S.touch()
    return jsonify(_tk().lay())


@app.route("/api/do_thuc/thong_ke.csv")
def api_tk_csv():
    S.touch()
    return Response("\ufeff" + thuc_te.tk_csv(_tk().lay()["dong"]), mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=thong_ke_do_thuc_te.csv"})


def _tk():
    if S.tk is None or str(S.tk.root) != str(S.data_root):
        S.tk = thuc_te.ThongKe(S.data_root, getattr(S.cfg, "path", None))
    return S.tk


# ------------------------------------------------------------------------- kiểm chứng định vị (2026-11-22)
@app.route("/api/verify/write", methods=["POST"])
def api_verify_write():
    """Ghi 1 dòng kiểm chứng -> data/<ngày>/verify_<HHMMSS>.csv (không ghi đè). {"nguon": "thuoc"} = vị trí thật lấy từ lượt đo
    thước mới nhất (mục "Kiểm tra sai số"); không có = ô "Vị trí xe THẬT" như cũ."""
    S.touch()
    if (request.get_json(silent=True) or {}).get("nguon") == "thuoc":
        s = SO_SANH()
        if "so" not in s:
            return _json_err(s["ly_do"], 409)
        r, real, d = s["so"], s["_that"], s["_diag"]
    else:
        r, real, d = _verify_now()
    if real is None:
        return _json_err("chua nhap 'Vi tri xe THAT'")
    if not S.diag_fresh():
        return _json_err("Live dang tat: bat Live de co khung moi truoc khi ghi")
    if r is None:
        return _json_err("chua co pose localize (khong tag nao qua bo loc)")
    try:
        path = verify.write_row(os.path.join(S.data_root, time.strftime("%Y-%m-%d")),
                                verify.row_from(real, d, r))
    except OSError as e:
        return _json_err(f"khong ghi duoc file: {e}", 500)
    return jsonify({"ok": True, "file": path, "verify": r})


# ------------------------------------------------------- "Hiệu chuẩn extrinsic": 3 cách + kết quả chung
SO_SANH = do_xe.gan(app, S, {"luu_luot": _luu_luot, "odo_web": lambda: _odo_web()},
                    ext_web.gan(app, S, _calib_loc, _walls, _json_err, lambda: _pose_cam()), _json_err)


def main():
    ap = make_parser(
        "Agvtag", "Trang web chan doan AprilTag (cong 8083)",
        dung=["Agvtag start | stop | sim", "python3 pi_nav/tagview/app.py [tuy chon]"],
        vi_du=[("Agvtag start", "bat trang o cong 8083"),
               ("Agvtag sim", "anh tong hop, khong can camera")],
        luu_y=["Khong mo esp.sock. Chi ghi extrinsic vao apriltag.yaml khi bam Ap dung / Quay lai bo cu.",
               "Ghi control v4l2 khi nguoi dung thao tac tren trang.",
               "Khi khoi dong / cam lai camera: tu nap file moi nhat trong data/v4l2/ (--no-v4l2 de tat)."],
        xem_them=["pi_nav/tagview/README.md"])
    ap.add_argument("--port", type=int, default=8083)
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--fps", type=float, default=LIVE_FPS_DEF,
                    help="nhip LAY KHUNG ban dau khi Live bat (khung/giay, mac dinh 5; doi duoc tren trang, toi da MAX = 0); "
                         "0 = KHONG gioi han, chay theo nhip camlive")
    ap.add_argument("--workers", type=int, default=1,
                    help="so worker cho chang detect + tu the (mac dinh 1; do 2026-11-26, anh ID5 that, "
                         "nhip vao 30 fps: 1 worker 8,2 fps - 2 worker 4,6-5,8 - 3 worker 2,25, cang nhieu "
                         "cang CHAM vi nghen GIL)")
    ap.add_argument("--det-threads", type=int, default=DET_THREADS,
                    help=f"nthreads cua detector RIENG cho tagview (mac dinh {DET_THREADS}); "
                         "khong doi apriltag.yaml (localize.py dung chung)")
    ap.add_argument("--sim", action="store_true", help="anh tong hop, khong can camera")
    ap.add_argument("--config", help="mac dinh pi_nav/config/apriltag.yaml")
    ap.add_argument("--v4l2-dev", help="thiet bi camera cho control v4l2 (mac dinh ID_CAM trong ~/.bashrc.d/00-config.sh)")
    ap.add_argument("--no-v4l2", action="store_true", help="khong theo doi v4l2")
    a = ap.parse_args()
    be_nice()                        # nice +10: agv-link / localize.py luôn được ưu tiên CPU
    try:
        cfg = load_config(a.config)
    except ConfigError as e:
        print("LOI cau hinh:\n  - " + "\n  - ".join(e.problems))
        return 2
    sim = reader = None
    try:
        if a.sim:
            sim = SimSource(cfg)
            loc = Localizer(cfg, camera_matrix=sim.K)
        else:
            loc = Localizer(cfg)
    except Exception as e:                           # noqa: BLE001 – CalibrationError / thiếu aruco
        print(f"LOI khoi tao: {e}")
        return 2
    url = cfg.camlive_url.rstrip("/") + "/stream.mjpg"
    if sim is None:
        reader = MjpegReader(url, active=S.reader_active).start()
    fps = max(0.0, a.fps)            # 0 = không giới hạn (không còn trần FPS_MAX)
    if sim is not None and fps <= 0:
        fps = SIM_FPS                # giả lập: ảnh dựng xong gần như tức thì -> vẫn phải giới hạn, kẻo vòng bận
    S.live_fps = fps                 # nhịp lấy khung ban đầu; trang đổi được qua /api/live (1…; 0 / "max" = MAX)
    f = cfg.filters
    S.info = {"mode": "GIA LAP (anh tong hop)" if sim else f"camlive {url}", "calib": loc.calib_id,
              "fps_set": fps, "config": cfg.path, "extrinsic": repr(cfg.extrinsic),
              "filters": {k: f[k] for k in ("max_hamming", "min_margin", "max_view_deg", "max_dist_per_size",
                                          "min_dist_m", "max_dist_m", "min_edge_px", "min_border_px",
                                            "max_reproj_px", "max_dz_m", "joint_max_rms_px", "edge_warn_px")},
              "sat_level": tagdiag.SAT_LEVEL, "dark_level": tagdiag.DARK_LEVEL,
              "region_warn": tagdiag.REGION_SAT_WARN, "region_min_contrast": tagdiag.REGION_MIN_CONTRAST}
    S.cfg, S.reader, S.sim = cfg, reader, sim
    # cờ "đã nạp bảng tag" chỉ ghi khi chạy thật (giả lập không được làm pi_map tưởng dịch vụ đã nạp)
    S.watch, S.plan_K = TagWatch(cfg, ack=ack_path(cfg.send["sock"], "agv-tag") if sim is None else None), loc.K
    if sim is not None:
        S.data_root = os.path.join("/tmp", "agvtag_calib_sim")      # giả lập: không ghi vào data/
    if sim is None:
        S.live_url = "http://127.0.0.1:8082/api/live?trail_s=0"
        S.pose_file = os.path.join(os.path.dirname(os.path.expanduser(cfg.send["sock"])), "pose_last.json")
        S.chay_fn = lambda: v4l2mon.lock_from_map() or tu_chinh.odo_tu_map()
    lap_ke_hoach()                               # lỗi thì trang vẫn chạy, panel hiện lý do
    if not a.no_v4l2:
        if sim is not None:          # giả lập: không chạm camera, lịch sử ở thư mục tạm
            che_do.TEP = os.path.join("/tmp", "agvtag_v4l2_sim", "che_do.json")
            cam = v4l2mon.SimCamera()
            S.mon = v4l2mon.V4l2Monitor("sim", folder=os.path.join("/tmp", "agvtag_v4l2_sim"),
                                        stats_fn=snapshot_stats, read_fn=cam.read, set_fn=cam.set)
        else:
            S.mon = v4l2mon.V4l2Monitor(a.v4l2_dev or v4l2mon.default_device(), stats_fn=snapshot_stats)
            S.v4l2_lock_fn = v4l2mon.lock_from_map    # đang chạy lộ trình -> khoá bảng camera
            S.odo_fn = tu_chinh.odo_tu_map
            # 1.8.4: camera mất cấu hình khi mất điện -> nạp file người dùng lưu mới nhất (khởi động / cắm lại)
            S.v4l2_nap = v4l2mon.NAP_STATE
            S.mon.auto = v4l2mon.AutoLoader(S.mon.device, S.mon.read, folder=S.mon.folder,
                                            lock_fn=lambda: "đang tự chỉnh" if S.mon.dang_do() else S.v4l2_lock_fn())
        try:
            che_do.khoi_dong()
        except OSError as e:
            print(f"CANH BAO: khong ghi duoc che do camera ({e}), dung Thu cong", flush=True)
        if S.v4l2_lock_fn is None or not S.v4l2_lock_fn():
            tu_chinh.tra_bo_do_dang(S.mon)
        S.tc = tu_chinh.TuChinh(S.mon, _tc_do, _tc_kiem, _tc_giu, csv_dir=S.data_root)
        S.mon.start()
        S.info["v4l2"] = {"device": S.mon.device, "folder": S.mon.folder}
    # Ống 4 chặng, mỗi chặng 1 luồng, hàng đợi dài 1 (bỏ khung cũ, luôn giữ khung mới nhất):
    #   A lấy + giải mã + khử méo  ->  B detect + tư thế  ->  B2 chẩn đoán   (nhịp TƯ THẾ, ~7-11 fps)
    #                              ->  C vẽ overlay + nén JPEG              (nhịp HIỂN THỊ, ~30 fps)
    # Chặng C dùng kết quả tư thế GẦN NHẤT nên ảnh mượt theo camlive; tuổi kết quả hiện ngay trên khung.
    nw = max(1, a.workers)
    slot_pose, slot_desc, slot_disp = Slot(), Slot(), Slot()
    locs = [loc] + [Localizer(cfg, camera_matrix=sim.K if sim is not None else None) for _ in range(nw - 1)]
    for lc in locs:
        set_det_threads(lc, cfg, a.det_threads)
    S.slots = {"tu_the": slot_pose, "chan_doan": slot_desc, "hien_thi": slot_disp}
    threading.Thread(target=stage_grab, args=(reader, sim, loc, slot_pose, slot_disp, fps), daemon=True).start()
    for lc in locs:
        threading.Thread(target=stage_detect, args=(lc, cfg, slot_pose, slot_desc), daemon=True).start()
    threading.Thread(target=stage_describe, args=(loc, cfg, slot_desc), daemon=True).start()
    threading.Thread(target=stage_draw, args=(slot_disp,), daemon=True).start()
    threading.Thread(target=stage_tags, name="nap-tag", daemon=True).start()
    lim = "khong gioi han fps" if fps <= 0 else f"gioi han {fps:g} fps"
    S.info["stale_ms"] = STALE_MS
    print(f"tagview: http://0.0.0.0:{a.port}  ({S.info['mode']}, {lim}, ong 4 chang "
          f"[do tag {DETECT_HZ:g} Hz tach khoi ve, cu sau {STALE_MS:.0f} ms], {nw} worker detect, "
          f"nthreads {a.det_threads}, nice {os.nice(0)}, hieu chuan {loc.calib_id})", flush=True)
    app.run(host=a.host, port=a.port, debug=False, threaded=True)
    return 0


if __name__ == "__main__":
    rc = main()
    sys.stdout.flush()
    os._exit(rc or 0)      # như localize: destructor pupil_apriltags đôi khi segfault lúc thoát
