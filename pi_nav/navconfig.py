"""Nạp + kiểm tra pi_nav/config/apriltag.yaml. Sai cấu hình -> ConfigError liệt kê mọi lý do."""
import hashlib
import json
import math
import os
import time
from dataclasses import dataclass

import numpy as np
import yaml

import tin_tag
from geometry import Extrinsic

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_CONFIG = os.path.join(HERE, "config", "apriltag.yaml")
WALL_TOL_M = 0.05           # tag dán trên tường: tâm tag được lệch khỏi biên tường tối đa chừng này
AXIS_TOL = 0.02             # sai lệch trực chuẩn cho phép của xt, yt, zt


def tag_R_from_yaw(yaw_deg):
    """R_map_tag cua tag DAN DUNG tu MOT goc yaw (do).

    yaw = huong PHAP TUYEN mat tag (chieu nhin VAO phong) so voi +x ban do, duong = nguoc chieu kim dong ho
    (vd tag tren tuong +x nhin ve -x -> yaw = 180). Quy uoc AprilTag: zt di VAO tuong = -phap tuyen,
    yt chi XUONG san, xt = yt x zt. Goc tuy y (179.5, -90.4...) deu duoc.
    """
    yaw = math.radians(float(yaw_deg))
    zt = np.array([-math.cos(yaw), -math.sin(yaw), 0.0])
    yt = np.array([0.0, 0.0, -1.0])
    return np.array([np.cross(yt, zt), yt, zt]).T          # cot = xt, yt, zt


class ConfigError(Exception):
    def __init__(self, problems):
        self.problems = list(problems)
        super().__init__("; ".join(self.problems))


@dataclass
class Tag:
    id: int
    size_m: float
    x: float
    y: float
    z: float
    yaw: float      # rad, hướng pháp tuyến vào phòng (= −zt chiếu xuống sàn)
    R: np.ndarray   # R_map_tag, cột = xt, yt, zt (quy ước AprilTag: phải, xuống, vào tường)


@dataclass
class NavConfig:
    path: str
    family: str
    calibration_npz: str
    image_size: tuple
    camlive_url: str
    extrinsic: Extrinsic
    detector: dict
    filters: dict
    limits: dict
    send: dict
    tags: dict      # id -> Tag
    map: dict       # {'x': (min, max), 'y': (min, max), 'obstacles': [(x0, x1, y0, y1), ...]} (m)
    tin_tag: dict = None        # ngưỡng điểm tin cậy tag (tin_tag.py); mặc định = tin_tag.NGUONG_MAC_DINH
    phong_xe: tuple = None      # (x0, x1, y0, y1) m: phòng NẠP KÈM mà xe đang báo ($EVT,ROOM); None = không

    def room_mm(self):
        """Biên PHÒNG THẬT theo mm, dạng tin_tag / tag_table dùng."""
        return {k: (1000.0 * v[0], 1000.0 * v[1]) for k, v in self.map["room"].items()}

    def dat_phong_xe(self, ma, x_min_mm, x_max_mm, y_min_mm, y_max_mm):
        """Theo khung `$EVT,ROOM`. Mã "00000000" = firmware không nạp kèm phòng -> chỉ dùng map.x/y."""
        self.phong_xe = (None if ma == "00000000" else
                         (x_min_mm / 1000.0, x_max_mm / 1000.0, y_min_mm / 1000.0, y_max_mm / 1000.0))

    def in_walls(self, x, y, tol=0.0):
        """Trong map.x/y HOẶC trong phòng xe đang nạp (chỉ nới, không bao giờ hẹp hơn map)."""
        khung = [(self.map['x'][0], self.map['x'][1], self.map['y'][0], self.map['y'][1])]
        if self.phong_xe:
            khung.append(self.phong_xe)
        return any(x0 - tol <= x <= x1 + tol and y0 - tol <= y <= y1 + tol for x0, x1, y0, y1 in khung)

    def in_obstacle(self, x, y):
        return any(x0 <= x <= x1 and y0 <= y <= y1 for x0, x1, y0, y1 in self.map['obstacles'])

    def grid_shape(self):
        """(số ô theo x, theo y) – ô phải nằm trọn trong tường (như MAP_CELLS_X/Y của firmware, tính theo tường đo thực tế)."""
        c = self.map['cell']
        return (int((self.map['x'][1] - self.map['x'][0]) / c + 1e-9), int((self.map['y'][1] - self.map['y'][0]) / c + 1e-9))

    def cell_center(self, i, j):
        c = self.map['cell']
        return self.map['x'][0] + (i + 0.5) * c, self.map['y'][0] + (j + 0.5) * c

    def cell_usable(self, i, j):
        """Ô xe được đứng: tâm ô cách cả 4 tường >= lề và ô không giao vật cản đã nới lề.

        Tính bằng mm NGUYÊN như gridUsable() của firmware (grid.h): tính bằng float thì −0,7 + 0,2 ≠ −0,5 nên 3 ô
        (1..3, 4) chạm đúng mép lề vật cản 1 bị loại nhầm (bản đồ cũ: 78 thay vì 81 ô – rà soát 2026-11-13, T4)."""
        nx, ny = self.grid_shape()
        if not (0 <= i < nx and 0 <= j < ny):
            return False

        def mm(v):
            return int(round(v * 1000))
        c, mg = mm(self.map['cell']), mm(self.map['margin'])
        wx0, wx1, wy0, wy1 = mm(self.map['x'][0]), mm(self.map['x'][1]), mm(self.map['y'][0]), mm(self.map['y'][1])
        cx0, cy0 = wx0 + i * c, wy0 + j * c
        cx1, cy1 = cx0 + c, cy0 + c
        x, y = cx0 + c // 2, cy0 + c // 2
        if not (wx0 + mg <= x <= wx1 - mg and wy0 + mg <= y <= wy1 - mg):
            return False
        return not any(cx0 < mm(x1) + mg and cx1 > mm(x0) - mg and cy0 < mm(y1) + mg and cy1 > mm(y0) - mg
                       for x0, x1, y0, y1 in self.map['obstacles'])

    def view_blocked(self, ax, ay, bx, by, shrink=0.05):
        """Đoạn thẳng (camera -> tâm tag) trên mặt sàn có cắt vật cản che tầm nhìn (map.view_blockers) không.
        Vật cản thu nhỏ `shrink` m mỗi phía để tag dán sát mép vật cản không tự bị che."""
        for k in self.map['view_blockers']:
            x0, x1, y0, y1 = self.map['obstacles'][k]
            x0, x1, y0, y1 = x0 + shrink, x1 - shrink, y0 + shrink, y1 - shrink
            if x0 >= x1 or y0 >= y1:
                continue
            t0, t1, ok = 0.0, 1.0, True                 # cắt đoạn thẳng theo Liang–Barsky
            for p, q in ((ax - bx, ax - x0), (bx - ax, x1 - ax), (ay - by, ay - y0), (by - ay, y1 - ay)):
                if abs(p) < 1e-12:
                    ok = ok and q >= 0
                elif p < 0:
                    t0 = max(t0, q / p)
                else:
                    t1 = min(t1, q / p)
            if ok and t0 <= t1:
                return True
        return False


_FILTER_DEFAULTS = {"max_hamming": 0, "min_margin": 30, "max_view_deg": 60, "max_dist_per_size": 18.0,
                    # Bộ lọc thô 1.7.0 (số rút từ log agv-loc 03/12, docs/DANH_GIA_NHAN_TAG_031226.md)
                    "min_dist_m": 0.40, "max_dist_m": 1.75, "min_edge_px": 40, "min_border_px": 2,
                    "max_reproj_px": 2.0, "max_dz_m": 0.20, "corner_sigma_px": 0.3, "joint_max_rms_px": 8.0,
                    # Δpitch / Δroll extrinsic được nới tối đa chừng này (độ) trong tối ưu chung: sai số
                    # lắp đặt luôn còn (±0,65° pitch / ±0,45° roll theo bộ hiệu chuẩn 2026-11-21); coi
                    # pitch là CHÍNH XÁC thì toạ độ dọc góc tag bị hiểu thành khoảng cách.
                    "tilt_prior_deg": 1.5,
                    "conf_ref_mm": 30.0, "conf_ref_deg": 2.0, "tag_disagree_mm": 200, "edge_warn_px": 20, "gate_mm": 300,
                    "gate_deg": 20,
                    "gate_speed_mm_s": 200, "gate_rate_deg_s": 60, "gate_accept_after": 3}
# idle_period_s (18/12/2026): --send mà send() chắc chắn từ chối thì chỉ đọc 1 khung giữ ấm mỗi chừng này giây
# (phải < --client-idle-stop 30 s của camlive; localize.py kẹp vào 1..25).
_LIMIT_DEFAULTS = {"fps": 5, "rss_limit_mb": 400, "min_avail_mb": 200, "idle_period_s": 10}
# min_conf: KHÔNG còn dùng để chặn gửi từ 1.7.0 (giữ khoá vì apriltag.yaml vẫn có).
_SEND_DEFAULTS = {"sock": "~/agv_link/esp.sock", "max_hz": 2.0, "min_conf": 0.5,
                  "still_v_mm_s": 50, "still_w_mrad_s": 200}


def load_config(path=None):
    path = os.path.abspath(os.path.expanduser(path or DEFAULT_CONFIG))
    try:
        with open(path, encoding="utf-8") as fh:
            d = yaml.safe_load(fh) or {}
    except (OSError, yaml.YAMLError) as e:
        raise ConfigError([f"khong doc duoc {path}: {e}"])

    problems = []
    family = d.get("family")
    if family != "tag36h11":
        problems.append(f"family = {family!r}, du an chi dung 'tag36h11'")
    size = tuple(int(v) for v in (d.get("image_size") or ()))
    if len(size) != 2:
        problems.append("image_size phai la [rong, cao]")
    npz = d.get("calibration_npz")
    if not npz:
        problems.append("thieu calibration_npz")

    e = d.get("camera_extrinsic") or {}
    miss = [k for k in ("x_m", "y_m", "z_m") if k not in e]
    if miss:
        problems.append("camera_extrinsic thieu: " + ", ".join(miss))
        ext = None
    else:
        ext = Extrinsic(e["x_m"], e["y_m"], e["z_m"], e.get("roll_deg", 0.0), e.get("pitch_deg", 0.0),
                        e.get("yaw_deg", 0.0))

    m = d.get("map") or {}
    try:
        mp = {"x": (float(m["x_min_m"]), float(m["x_max_m"])), "y": (float(m["y_min_m"]), float(m["y_max_m"])),
              "obstacles": [tuple(float(v) for v in o) for o in (m.get("obstacles") or [])],
              "cell": float(m.get("cell_m", 0.25)), "margin": float(m.get("margin_m", 0.20)),
              "view_blockers": [int(v) for v in (m.get("view_blockers") or [])]}
        if mp["cell"] <= 0 or mp["margin"] < 0 or any(not 0 <= k < len(mp["obstacles"]) for k in mp["view_blockers"]):
            raise ValueError("cell_m <= 0, margin_m < 0 hoac view_blockers ngoai danh sach vat can")
        if mp["x"][0] >= mp["x"][1] or mp["y"][0] >= mp["y"][1] or any(len(o) != 4 for o in mp["obstacles"]):
            raise ValueError("min >= max hoac vat can khong du 4 so")
        # Phòng thật (chỉ để kiểm tra bảng tag): mặc định = vùng chạy; phải bao vùng chạy (biên y có thể là giới hạn tạm).
        mp["room"] = {"x": (float(m.get("room_x_min_m", mp["x"][0])), float(m.get("room_x_max_m", mp["x"][1]))),
                      "y": (float(m.get("room_y_min_m", mp["y"][0])), float(m.get("room_y_max_m", mp["y"][1])))}
        rx, ry = mp["room"]["x"], mp["room"]["y"]
        if rx[0] > mp["x"][0] or rx[1] < mp["x"][1] or ry[0] > mp["y"][0] or ry[1] < mp["y"][1]:
            raise ValueError("room_*_m phai bao vung chay x/y_min/max_m")
    except (KeyError, TypeError, ValueError) as ex:
        problems.append(f"map: thieu / sai truong ({ex})")
        mp = None

    tags = {}
    for i, t in enumerate(d.get("tags") or []):
        try:
            vec = [k for k in ("xt", "yt", "zt") if k in t]
            if "yaw_deg" in t:
                # Cách khai gọn: 1 góc yaw (hướng pháp tuyến mặt tag vào phòng). Không được khai kèm vector.
                if vec:
                    raise ValueError("khai trung huong tag: co yaw_deg thi khong duoc co " + ", ".join(vec))
                R = tag_R_from_yaw(t["yaw_deg"])
            else:
                R = np.array([t["xt"], t["yt"], t["zt"]], dtype=float).T    # cột = trục tag trong hệ bản đồ
                if R.shape != (3, 3):
                    raise ValueError("xt, yt, zt phai co 3 thanh phan")
            tag = Tag(int(t["id"]), float(t["size_mm"]) / 1000.0, float(t["x_mm"]) / 1000.0,
                      float(t["y_mm"]) / 1000.0, float(t["z_mm"]) / 1000.0, math.atan2(-R[1, 2], -R[0, 2]), R)
        except (KeyError, TypeError, ValueError) as ex:
            problems.append(f"tags[{i}]: thieu / sai truong ({ex})")
            continue
        if np.abs(R.T @ R - np.eye(3)).max() > AXIS_TOL:
            problems.append(f"tag {tag.id}: xt, yt, zt khong truc chuan (R^T.R khac I)")
        elif np.linalg.det(R) < 0:
            problems.append(f"tag {tag.id}: det(R_map_tag) = -1 (he truc trai tay: xt x yt phai = zt)")
        elif abs(R[2, 2]) > 0.05:
            problems.append(f"tag {tag.id}: zt khong nam ngang – pipeline gia thiet tag dan dung")
        if tag.id in tags:
            problems.append(f"tag id {tag.id} bi trung")
        if not 0 <= tag.id <= 586:
            problems.append(f"tag id {tag.id} ngoai dai tag36h11 (0..586)")
        if tag.size_m <= 0:
            problems.append(f"tag {tag.id}: size_mm phai > 0")
        if mp is not None:
            def inside(x, y, tol):              # theo PHÒNG THẬT (map.room_*), không theo vùng chạy tạm
                rx, ry = mp["room"]["x"], mp["room"]["y"]
                return rx[0] - tol <= x <= rx[1] + tol and ry[0] - tol <= y <= ry[1] + tol
            if not inside(tag.x, tag.y, WALL_TOL_M):
                problems.append(f"tag {tag.id}: ({tag.x}, {tag.y}) nam ngoai tuong ban do")
            # điểm cách mặt tag 0,3 m theo pháp tuyến (−zt) phải nằm trong phòng, nếu không là nhập ngược zt
            elif not inside(tag.x + 0.3 * math.cos(tag.yaw), tag.y + 0.3 * math.sin(tag.yaw), 0.0):
                problems.append(f"tag {tag.id}: zt lam phap tuyen chi RA NGOAI phong (zt phai di VAO tuong)")
        tags[tag.id] = tag
    if not tags:
        problems.append("khong co tag nao trong 'tags'")

    if problems:
        raise ConfigError(problems)
    return NavConfig(
        path=path, family=family, calibration_npz=os.path.expanduser(npz), image_size=size,
        camlive_url=str(d.get("camlive_url", "http://127.0.0.1:8081")).rstrip("/"), extrinsic=ext,
        detector={"nthreads": 2, "quad_decimate": 1.0, **(d.get("detector") or {})},
        filters={**_FILTER_DEFAULTS, **(d.get("filters") or {})},
        limits={**_LIMIT_DEFAULTS, **(d.get("limits") or {})},
        send={**_SEND_DEFAULTS, **(d.get("send") or {})},
        tags=tags, map=mp, tin_tag=tin_tag.nguong(d.get("tin_tag")))


# --------------------------------------------------------------------------------------------- nạp lại bảng tag
def _dau_file(path):
    try:
        st = os.stat(path)
    except OSError:
        return None
    return st.st_mtime_ns, st.st_size


def _tag_key(tags):
    return {i: (t.size_m, t.x, t.y, t.z, t.R.round(9).tolist()) for i, t in tags.items()}


# ---- cờ "đã nạp lại bảng tag" (1.8.2): dịch vụ ghi sau khi nạp, pi_map chờ cờ rồi mới báo xong
ACK_PREFIX = "tags_ack_"


def ack_path(sock_path, name):
    """File cờ của dịch vụ `name`, đặt CẠNH esp.sock (không mở socket)."""
    return os.path.join(os.path.dirname(os.path.expanduser(sock_path)), f"{ACK_PREFIX}{name}.json")


def _file_ver(path):
    """Cùng cách tính với `tag_table.version`."""
    try:
        with open(path, "rb") as fh:
            return hashlib.sha256(fh.read()).hexdigest()[:16]
    except OSError:
        return None


class TagWatch:
    """apriltag.yaml đổi (mtime / cỡ file) -> thay `cfg.tags` tại chỗ (1.8.0). CHỈ bảng tag: extrinsic, bộ lọc…
    vẫn phải khởi động lại dịch vụ. File mới hỏng -> giữ bảng cũ và báo MỘT lần.
    `ack` (1.8.2): đường file cờ, ghi {ver, t, loi} sau mỗi lần xử lý file mới."""

    def __init__(self, cfg, ack=None):
        self.cfg = cfg
        self.ack = ack
        self.seen = _dau_file(cfg.path)

    def _bao(self, ver, loi=""):
        if not self.ack or ver is None:
            return
        try:
            with open(self.ack + ".tmp", "w", encoding="utf-8") as fh:
                json.dump({"ver": ver, "t": time.time(), "loi": loi}, fh)
            os.replace(self.ack + ".tmp", self.ack)
        except OSError:
            pass                                    # lỗi đĩa không được làm chết định vị

    def poll(self):
        """-> câu để ghi log nếu vừa nạp lại hoặc nạp lỗi, None nếu không có gì."""
        sig = _dau_file(self.cfg.path)
        if sig is None or sig == self.seen:
            return None
        ver = _file_ver(self.cfg.path)
        self.seen = sig
        try:
            tags = load_config(self.cfg.path).tags
        except Exception as e:                      # noqa: BLE001 – định vị không được chết vì file hỏng
            self._bao(ver, str(e))
            return f"apriltag.yaml đổi nhưng KHONG NAP DUOC, giữ bảng tag cũ: {e}"
        if _file_ver(self.cfg.path) != ver:         # file đổi giữa lúc đọc -> lần poll sau làm lại
            self.seen = None
            return None
        changed = _tag_key(tags) != _tag_key(self.cfg.tags)
        if changed:
            self.cfg.tags = tags
        self._bao(ver)
        return "đã nạp lại bảng tag: " + ", ".join(f"ID{i}" for i in tags) if changed else None
