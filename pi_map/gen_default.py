"""Sinh default.json từ config.h + apriltag.yaml. Chạy 1 lần, kết quả CHỈ ĐỌC."""
from __future__ import annotations
import json, math, os, re, sys, datetime
from pathlib import Path
from typing import Any, Dict

sys.path.insert(0, str(Path(__file__).resolve().parent))
import yaml

import map_layers
from map_grid import classify_grid

REPO = Path(__file__).resolve().parent.parent
CONFIG_H = REPO / "ESP32_AGV" / "include" / "config.h"
# Phong nap kem (firmware 1.6.0): co file nay thi bien vung chay + so hinh khong chay lay tu no.
CONFIG_ROOM_H = REPO / "ESP32_AGV" / "include" / "config_room.h"
APRILTAG_YAML = REPO / "pi_nav" / "config" / "apriltag.yaml"
OUT = Path(__file__).resolve().parent / "maps" / "default.json"


_DEF_RE = re.compile(r'^[ \t]*#define[ \t]+(\w+)[ \t]+\(?(-?\d+)\)?[ \t]*(?://.*)?$', re.M)


def _defines(text: str, vals: Dict[str, Any]) -> None:
    """`#define TEN 123` / `#define TEN (-123)`. `setdefault` -> file phòng (đọc trước) thắng config.h."""
    for m in _DEF_RE.finditer(text):
        vals.setdefault(m.group(1), int(m.group(2)))


def _co_phong() -> bool:
    """Có đọc config_room.h không. Biến AGV_ROOM_FORCE_DEFAULT (test) ép khung mặc định, như cờ cùng ý ở firmware."""
    return not os.environ.get("AGV_ROOM_FORCE_DEFAULT") and CONFIG_ROOM_H.exists()


def _vat_phong(path: Path) -> list:
    """Hình không chạy của phòng nạp kèm: [x0, y0, x1, y1] (mm), đúng thứ tự ROOM_OBST_LIST."""
    text = path.read_text(encoding="utf-8")
    vals: Dict[str, Any] = {}
    _defines(text, vals)
    m = re.search(r'#define[ \t]+ROOM_OBST_LIST[ \t]*((?:.*\\\n)*.*)', text)
    ds = re.findall(r'\{\s*(-?\d+)\s*,\s*(-?\d+)\s*,\s*(-?\d+)\s*,\s*(-?\d+)\s*\}', m.group(1)) if m else []
    return [[int(v) for v in r] for r in ds[:vals.get("ROOM_OBST_N", 0)]]


def _parse_config_h(path: Path, phong: bool = None) -> Dict[str, Any]:
    text = path.read_text()
    vals: Dict[str, Any] = {}
    if _co_phong() if phong is None else phong:     # ROOM_* của phòng nạp kèm, nếu có
        _defines(CONFIG_ROOM_H.read_text(), vals)
    _defines(text, vals)                            # rồi mới tới mặc định trong config.h
    for m in re.finditer(r'constexpr\s+\w+\s+(\w+)\s*=\s*([^;]+);', text):
        name, expr = m.group(1), m.group(2).strip()
        expr = re.sub(r'\b(\w+)\b', lambda mm: str(vals.get(mm.group(1), mm.group(0))), expr)
        try:
            vals[name] = eval(expr, {"__builtins__": {}})
        except Exception:
            pass
    for m in re.finditer(r'constexpr\s+bool\s+(\w+)\s*=\s*(true|false)\s*;', text):
        vals[m.group(1)] = m.group(2) == "true"
    return vals


def _parse_apriltag_yaml(path: Path) -> Dict[str, Any]:
    with open(path) as f:
        return yaml.safe_load(f)


def generate(phong: bool = None) -> Dict[str, Any]:
    """`phong`: có lấy khung + hình của phòng nạp kèm (`config_room.h`) không. None = có file thì lấy (như firmware);
    False = luôn dùng khung mặc định của `config.h` (bản đồ mặc định trên đĩa, xem `write_default`)."""
    co_phong = _co_phong() if phong is None else phong
    cfg = _parse_config_h(CONFIG_H, co_phong)
    at = _parse_apriltag_yaml(APRILTAG_YAML)

    x_min = int(cfg["MAP_X_MIN_MM"])
    x_max = int(cfg["MAP_X_MAX_MM"])
    y_min = int(cfg["MAP_Y_MIN_MM"])
    y_max = int(cfg["MAP_Y_MAX_MM"])
    cell_mm = int(cfg["GRID_CELL_MM"])
    margin_mm = int(cfg["MAP_MARGIN_MM"])
    turn_clear_mm = int(cfg["MAP_TURN_CLEAR_MM"])
    cells_x = int(cfg["MAP_CELLS_X"])
    cells_y = int(cfg["MAP_CELLS_Y"])
    y_is_wall = bool(cfg.get("MAP_Y_BOUND_IS_WALL", False))

    obstacles = []
    obst_n = int(cfg.get("MAP_OBST_N", 0))
    at_obs = at.get("map", {}).get("obstacles", [])
    if co_phong:                                    # phòng nạp kèm: hình không chạy nằm trong header
        obstacles = _vat_phong(CONFIG_ROOM_H)
    else:
        for obs in at_obs[:obst_n]:
            if len(obs) == 4:
                obstacles.append(list(obs))

    grid = classify_grid(cells_x, cells_y, x_min, x_max, y_min, y_max,
                         cell_mm, margin_mm, turn_clear_mm, obstacles)

    tags = []
    for t in at.get("tags", []):
        # Hướng mặt tag: apriltag.yaml khai bằng vector zt HOẶC bằng 1 góc yaw_deg (tag nghiêng góc tuỳ ý).
        # default.json luôn xuất CẢ HAI: zt (mũi tên pháp tuyến) và yaw_deg (xoay hình tag) – xem pi_map/static/map.js.
        if "yaw_deg" in t:
            yaw_deg = float(t["yaw_deg"])
            yaw = math.radians(yaw_deg)
            zt = [round(-math.cos(yaw), 9), round(-math.sin(yaw), 9), 0.0]
        else:
            zt = list(t["zt"])
            yaw_deg = round(math.degrees(math.atan2(-zt[1], -zt[0])), 6)
        tags.append({
            "id": t["id"],
            "x_mm": t["x_mm"],
            "y_mm": t["y_mm"],
            "z_mm": t["z_mm"],
            "size_mm": t["size_mm"],
            "zt": zt,
            "yaw_deg": yaw_deg,          # hướng pháp tuyến mặt tag (vào phòng) so với +x bản đồ, độ
        })

    cam = at.get("camera_extrinsic", {})

    room = at.get("map", {})

    bounds = {
        "x_min_mm": x_min, "x_max_mm": x_max, "y_min_mm": y_min, "y_max_mm": y_max,
        "x_is_wall": True, "y_is_wall": y_is_wall,
    }
    room_mm = {
        "x_min_mm": int(room.get("room_x_min_m", x_min / 1000) * 1000),
        "x_max_mm": int(room.get("room_x_max_m", x_max / 1000) * 1000),
        "y_min_mm": int(room.get("room_y_min_m", y_min / 1000) * 1000),
        "y_max_mm": int(room.get("room_y_max_m", y_max / 1000) * 1000),
    }

    now = datetime.datetime.now().isoformat(timespec="seconds")
    return {
        "version": 1,
        "map_format": map_layers.MAP_FORMAT,
        "name": "Phòng thử mặc định",
        "created": now,
        "modified": now,
        "readonly": True,
        "bounds": bounds,
        "room": room_mm,
        # Lớp bản đồ (định dạng 2): "Diện tích chạy" = giới hạn firmware, "Diện tích thật" = phòng thật.
        "layers": map_layers.default_layers(bounds, room_mm),
        "obstacles": obstacles,
        "grid": {
            "cell_mm": cell_mm,
            "margin_mm": margin_mm,
            "turn_clear_mm": turn_clear_mm,
            "cells_x": cells_x,
            "cells_y": cells_y,
            "classification": grid,
        },
        "tags": tags,
        "camera_extrinsic": {
            "x_m": cam.get("x_m", 0),
            "y_m": cam.get("y_m", 0),
            "z_m": cam.get("z_m", 0),
            "pitch_deg": cam.get("pitch_deg", 0),
            "yaw_deg": cam.get("yaw_deg", 0),
        },
        "origin": {"x_mm": 0, "y_mm": 0, "th_deg": 0},
        "source": {
            "config_h": str(CONFIG_H.relative_to(REPO)),
            "apriltag_yaml": str(APRILTAG_YAML.relative_to(REPO) if REPO in APRILTAG_YAML.parents
                                  else APRILTAG_YAML),
        },
    }


def write_default():
    # maps/default.json = bản đồ MẶC ĐỊNH, chỉ từ config.h + apriltag.yaml. KHÔNG lấy config_room.h: file đó không
    # vào git, đổi theo phòng đang nạp, nên nếu lấy thì file trên đĩa sẽ lệch nguồn (test_gen_default bắt lỗi này).
    data = generate(phong=False)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Đã ghi {OUT}  ({len(data['tags'])} tag, {data['grid']['cells_x']}×{data['grid']['cells_y']} ô)")
    return data


def _parser():
    sys.path.insert(0, str(REPO / "pi_link"))
    from agvlink.help_fmt import make_parser
    return make_parser(
        "gen_default.py", "Sinh lai pi_map/maps/default.json tu config.h + apriltag.yaml",
        dung=["python3 pi_map/gen_default.py [-n]", "python3 pi_map/gen_default.py --help"],
        vi_du=[("python3 pi_map/gen_default.py -n", "chi in tom tat, khong ghi file"),
               ("python3 pi_map/gen_default.py", "ghi de maps/default.json")],
        luu_y=["GHI DE pi_map/maps/default.json (ban do mac dinh, CHI DOC tren web).",
               "Chi doc config.h + apriltag.yaml; KHONG lay config_room.h (phong nap kem).",
               "Phai chay lai sau moi lan sua ESP32_AGV/include/config.h hoac pi_nav/config/apriltag.yaml.",
               "Khong dong toi ban do nguoi dung trong ~/agv_maps/."],
        xem_them=["pi_map/README.md", "Agvmap --help"])


if __name__ == "__main__":
    ap = _parser()
    ap.add_argument("-n", "--dry-run", action="store_true", help="Chi in tom tat, khong ghi file")
    a = ap.parse_args()
    if a.dry_run:
        d = generate(phong=False)
        print(f"(thu) se ghi {OUT}  ({len(d['tags'])} tag: "
              f"{', '.join('ID%d z=%g' % (t['id'], t['z_mm']) for t in d['tags'])}; "
              f"{d['grid']['cells_x']}x{d['grid']['cells_y']} o)")
    else:
        write_default()
