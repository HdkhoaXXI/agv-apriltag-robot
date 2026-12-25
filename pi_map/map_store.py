"""Lưu / mở / xoá bản đồ người dùng (~/agv_maps/*.json). Có phiên bản + thời gian sửa.

Định dạng **phiên bản 2** (2026-11-22) thêm `map_format` + `layers` – xem `map_layers.py`.
File cũ vẫn mở được: `load_map()` dựng `layers` **trong RAM** lúc đọc (`ensure_layers`) và
**KHÔNG ghi đĩa**; file chỉ đổi khi người dùng bấm lưu (`save_map`).
"""
from __future__ import annotations
import json, logging, os, re, shutil, datetime, sys
from pathlib import Path
from typing import Any, Dict, List, Optional

import map_layers
import tu_ne

USER_DIR = Path.home() / "agv_maps"
DEFAULT_MAP = Path(__file__).resolve().parent / "maps" / "default.json"


# ---------------------------------------------------------------- tường phòng (mục "Thiết kế", 1.8.5)
# Trường RIÊNG `tuong` của từng bản đồ: chỉ để VẼ khung tường và cắt nón camera. KHÔNG phải vùng lập đường
# (`bounds`, firmware) và không đụng `room` / lớp "Diện tích thật". Thiếu hoặc sai -> TUONG_MAC_DINH.
_PI_NAV = str(Path(__file__).resolve().parent.parent / "pi_nav")
if _PI_NAV not in sys.path:
    sys.path.append(_PI_NAV)
import tuong_phong                                                    # noqa: E402
import xuat_phong                                                     # noqa: E402  (mã khung)
from tuong_phong import KHUNG_FW, TUONG_MAC_DINH, check_khung, check_walls, chu_nhat   # noqa: E402

log = logging.getLogger(__name__)


def _them_phong(data: Dict[str, Any]) -> Dict[str, Any]:
    """`tuong` (đa giác; 4 tường của 1.8.5 tự thành chữ nhật) và `khung_chay`; thiếu / sai -> mặc định."""
    data["tuong"] = check_walls(data.get("tuong")) or [list(p) for p in TUONG_MAC_DINH]
    data["khung_chay"] = check_khung(data.get("khung_chay")) or chu_nhat(KHUNG_FW)
    return data


def save_room(name: str, tuong, khung) -> str:
    """Ghi tường + diện tích chạy của một bản đồ người dùng. "" = đã lưu; "KHONG_CO"/"CHI_DOC"/"SAI" = không ghi."""
    data = load_map(name)
    if data is None:
        return "KHONG_CO"
    if name in ("default", "default.json") or data.get("readonly"):
        return "CHI_DOC"
    t = check_walls(tuong)
    k = check_khung(khung, t) if t else None
    if k is None:
        return "SAI"
    data["tuong"], data["khung_chay"] = t, k
    save_map(data, name)
    return ""


def dang_dung() -> Dict[str, Any]:
    """{file, name, tuong, khung} của bản đồ đang dùng (máy chủ giữ, không phải bản trình duyệt đang xem)."""
    ten = tuong_phong.ten_dang_dung(USER_DIR)
    d = load_map(ten) or {}
    return {"file": ten, "name": d.get("name", ten), "tuong": tuong_phong.tuong_dang_dung(USER_DIR),
            "khung": tuong_phong.khung_dang_dung(USER_DIR)}


def dat_dang_dung(name: str) -> None:
    tuong_phong.dat_dang_dung("default.json" if name == "default" else name, USER_DIR)


def _ensure_dir():
    USER_DIR.mkdir(parents=True, exist_ok=True)


def _slug(name: str) -> str:
    s = name.strip().lower().replace(" ", "_")
    return "".join(c for c in s if c.isalnum() or c == "_")[:64] or "map"


# ---------------------------------------------------------------- tên chưa dùng (10/12)
# Trước đây hai bản đồ cùng tên cho cùng một `_slug` nên bản mới GHI ĐÈ bản cũ, không một lời báo.
_SAO_RE = re.compile(r"\s*\(bản sao \d+\)$")


def ten_ban_sao(ten_goc: str) -> str:
    """"<tên> (bản sao 1)", "(bản sao 2)"… – số đầu tiên chưa có trong danh sách."""
    goc = _SAO_RE.sub("", (ten_goc or "").strip()).strip() or "Bản đồ"
    dang = {m["name"] for m in list_maps()}
    k = 1
    while f"{goc} (bản sao {k})" in dang:
        k += 1
    return f"{goc} (bản sao {k})"


def tep_trong(ten: str) -> str:
    """Tên tệp chưa dùng cho một tên bản đồ (không bao giờ ghi đè bản đã có)."""
    g = _slug(ten)
    f, k = g + ".json", 2
    while (USER_DIR / f).exists():
        f = f"{g}_{k}.json"
        k += 1
    return f


# Danh sách điểm đích + trạng thái lộ trình (ctl_lotrinh). Thư mục CON: list_maps() coi mọi *.json
# ngay trong USER_DIR là bản đồ.
def _route_file() -> Path:
    return USER_DIR / "lo_trinh" / "diem_dich.json"


def load_route() -> Optional[Dict[str, Any]]:
    try:
        d = json.loads(_route_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return d if isinstance(d, dict) else None


def save_route(data: Dict[str, Any]) -> None:
    """Ghi nguyên tử: mất điện giữa chừng không để lại tệp cụt."""
    p = _route_file()
    p.parent.mkdir(parents=True, exist_ok=True)
    tam = p.with_suffix(".tam")
    tam.write_text(json.dumps(data, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tam, p)


# ---------------------------------------------------------------- chướng ngại (hình vẽ), 1.4.2
# Một tệp cho mỗi bản đồ (= phòng), kể cả bản đồ mặc định chỉ đọc. Từ 1.6.0 bộ lập đường
# (lap_duong.py, qua app.hinh_chan) đọc nó để né. Chưa có tệp thì dùng `shapes` nằm trong file bản đồ (dữ liệu cũ).
HINH_LOAI = ("line", "rect", "poly")
HINH_MAX = 500
# Nhãn ô tự động. "cản T" / "cản P" là của bản trước 2026-12-20 (chỉ 2 cản trước) – GIỮ LẠI để bản đồ
# người dùng đã lưu vẫn đọc được. Khung 4 cản thêm "cản TT/TP/ST/SP" và "cản ?" (không suy được hướng).
TU_DONG = ("ToF", "cản", "cản T", "cản P", "cản ?", "cản TT", "cản TP", "cản ST", "cản SP")
CHU_MIN_MM = 20                  # cỡ chữ nhãn (mm bản đồ) - khớp OB_CHU_MIN_MM / OB_CHU_MAX_MM của shapes.js
CHU_MAX_MM = 400


def _obstacle_file(map_file: str) -> Path:
    return USER_DIR / "chuong_ngai" / (Path(map_file).stem + ".json")


def co_tep_chuong_ngai(map_file: str) -> bool:
    return _obstacle_file(map_file).exists()


def check_shapes(hinh) -> Optional[List[Dict[str, Any]]]:
    """Danh sách hình hợp lệ (chỉ giữ khoá đã biết, toạ độ mm) hoặc None."""
    if not isinstance(hinh, list) or len(hinh) > HINH_MAX:
        return None

    def so(v):
        return type(v) in (int, float) and -1e6 < v < 1e6

    ra = []
    for h in hinh:
        if not isinstance(h, dict) or h.get("type") not in HINH_LOAI:
            return None
        pts, w = h.get("points"), h.get("width_mm")
        if not (isinstance(pts, list) and 2 <= len(pts) <= 1000 and so(w) and 0 < w <= 500
                and all(isinstance(p, list) and len(p) == 2 and so(p[0]) and so(p[1]) for p in pts)):
            return None
        m = {"type": h["type"], "points": [[p[0], p[1]] for p in pts], "width_mm": w}
        if type(h.get("so")) is int and h["so"] > 0:
            m["so"] = h["so"]
        for k in ("locked", "closed", "an"):
            if k in h:
                m[k] = bool(h[k])
        for k in ("fill", "stroke"):
            if isinstance(h.get(k), str) and len(h[k]) <= 40:
                m[k] = h[k]
        if so(h.get("alpha")):
            m["alpha"] = max(0, min(1, h["alpha"]))
        # Cỡ chữ nhãn (mm bản đồ). THIẾU trường = dùng mặc định của trang (shapes.js `shapeChuMm`), nên
        # bản đồ cũ mở bình thường. Số ngoài khoảng thì KẸP, không loại cả hình.
        if so(h.get("chu_mm")):
            m["chu_mm"] = max(CHU_MIN_MM, min(CHU_MAX_MM, h["chu_mm"]))
        if h.get("tu_dong") in TU_DONG:                  # ô tự thêm khi ESP dừng vì ToF / cản
            m["tu_dong"] = h["tu_dong"]
            if isinstance(h.get("gio"), str) and len(h["gio"]) <= 8:
                m["gio"] = h["gio"]
            if type(h.get("luc")) in (int, float) and 0 < h["luc"] < 1e11:
                m["luc"] = h["luc"]
        ra.append(m)
    return ra


def load_obstacles(map_file: str) -> Dict[str, Any]:
    """{"co_file", "ver", "hinh"}; tệp hỏng coi như chưa có."""
    try:
        d = json.loads(_obstacle_file(map_file).read_text(encoding="utf-8"))
        hinh = check_shapes(d["hinh"])
        if hinh is not None:
            return {"co_file": True, "ver": int(d.get("ver") or 0), "hinh": hinh}
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return {"co_file": False, "ver": 0, "hinh": []}


def save_obstacles(map_file: str, hinh: List[Dict[str, Any]], ver: int) -> None:
    p = _obstacle_file(map_file)
    p.parent.mkdir(parents=True, exist_ok=True)
    tam = p.with_suffix(".tam")
    tam.write_text(json.dumps({"ban_do": Path(map_file).stem, "ver": ver, "don_vi": "mm", "hinh": hinh},
                              ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tam, p)


# ---------------------------------------------------------------- tự né (Pi 2.8.0): một tệp cho mỗi bản đồ
def _ne_file(map_file: str) -> Path:
    return USER_DIR / "tu_ne" / (Path(map_file).stem + ".json")


def load_ne(map_file: str) -> Dict[str, Any]:
    """{"bat", "cho_s"}; chưa có / hỏng -> tắt."""
    try:
        return tu_ne.cau_hinh(json.loads(_ne_file(map_file).read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return tu_ne.cau_hinh()


def save_ne(map_file: str, cfg: Dict[str, Any]) -> None:
    p = _ne_file(map_file)
    p.parent.mkdir(parents=True, exist_ok=True)
    tam = p.with_suffix(".tam")
    tam.write_text(json.dumps(tu_ne.cau_hinh(cfg)) + "\n", encoding="utf-8")
    os.replace(tam, p)


def _mo_phong(d: Dict[str, Any], ma_esp: Optional[str] = None) -> bool:
    """Bản đồ CHỈ MÔ PHỎNG: diện tích chạy khác khung firmware nên xe không chạy thật với nó.

    `ma_esp` = mã khung của phòng xe đang nạp ($EVT,ROOM, firmware 1.6.0). MÃ KHUNG là nguồn sự thật:
    trùng mã thì chạy thật được dù khung khác khung mặc định – cùng luật với
    `ctl_lotrinh.Route.chi_mo_phong()`, để danh sách bản đồ không nói ngược thẻ Điều khiển."""
    k = check_khung(d.get("khung_chay")) or chu_nhat(KHUNG_FW)
    if ma_esp and ma_esp == xuat_phong.ma_khung(k):
        return False
    return not tuong_phong.la_khung_fw(k)


def list_maps(ma_esp: Optional[str] = None) -> List[Dict[str, Any]]:
    """`ma_esp`: xem `_mo_phong()`."""
    result = []
    if DEFAULT_MAP.exists():
        d = json.loads(DEFAULT_MAP.read_text())
        result.append({"file": DEFAULT_MAP.name, "name": d.get("name", "default"),
                        "readonly": True, "modified": d.get("modified", ""),
                        "mo_phong": _mo_phong(d, ma_esp), "path": str(DEFAULT_MAP)})
    _ensure_dir()
    for f in sorted(USER_DIR.glob("*.json")):
        try:
            d = json.loads(f.read_text())
            result.append({"file": f.name, "name": d.get("name", f.stem),
                            "readonly": False, "modified": d.get("modified", ""),
                            "mo_phong": _mo_phong(d, ma_esp), "path": str(f)})
        except Exception:
            pass
    return result


def _doc_json(p: Path) -> Optional[Dict[str, Any]]:
    """Đọc một tệp bản đồ. Tệp cụt / rỗng → None (coi như không có), KHÔNG để lỗi 500
    bay ra API: lỗi 02:39:27 ngày 10/12 là POST /api/obstacles đọc file đang được ghi."""
    try:
        d = json.loads(p.read_text())
    except (OSError, ValueError):
        log.warning("bản đồ %s đọc không được (tệp cụt hoặc không phải JSON)", p.name)
        return None
    return _them_phong(map_layers.ensure_layers(d)) if isinstance(d, dict) else None


def load_map(name_or_file: str) -> Optional[Dict[str, Any]]:
    """Đọc bản đồ + **tự chuyển đổi sang định dạng 2 trong RAM** (không ghi đĩa)."""
    if name_or_file == "default.json" or name_or_file == "default":
        return _doc_json(DEFAULT_MAP) if DEFAULT_MAP.exists() else None
    p = USER_DIR / name_or_file
    if not p.suffix:
        p = p.with_suffix(".json")
    return _doc_json(p) if p.exists() else None


def save_map(data: Dict[str, Any], filename: Optional[str] = None) -> str:
    _ensure_dir()
    map_layers.ensure_layers(data)              # chỉ lúc GHI mới đưa layers vào file
    data["modified"] = datetime.datetime.now().isoformat(timespec="seconds")
    data["version"] = data.get("version", 0) + 1
    if not filename:
        filename = _slug(data.get("name", "map")) + ".json"
    if not filename.endswith(".json"):
        filename += ".json"
    p = USER_DIR / filename
    tam = p.with_suffix(".tam")                 # ghi nguyên tử: người khác đọc giữa lúc ghi
    tam.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tam, p)                          # không bao giờ thấy tệp cụt (lỗi 500 ngày 10/12)
    return str(p)


def delete_map(filename: str) -> bool:
    if filename in ("default.json", "default"):
        return False
    p = USER_DIR / filename
    if p.exists():
        if tuong_phong.ten_dang_dung(USER_DIR) == filename:        # bản mới trùng tên không được tự thành bản dùng
            dat_dang_dung("default.json")
        p.unlink()
        _obstacle_file(p.name).unlink(missing_ok=True)
        _ne_file(p.name).unlink(missing_ok=True)
        return True
    return False


def clone_map(src_file: str, new_name: Optional[str] = None) -> Optional[str]:
    src = load_map(src_file)
    if not src:
        return None
    _ensure_dir()
    src["name"] = new_name or ten_ban_sao(src.get("name") or Path(src_file).stem)
    src["readonly"] = False
    src["created"] = datetime.datetime.now().isoformat(timespec="seconds")
    path = save_map(src, tep_trong(src["name"]))
    ob = load_obstacles(src_file)
    if ob["co_file"]:
        save_obstacles(Path(path).name, ob["hinh"], 1)
    else:
        _obstacle_file(Path(path).name).unlink(missing_ok=True)
    save_ne(Path(path).name, load_ne(src_file))
    return path


def rename_map(filename: str, new_name: str) -> bool:
    if filename in ("default.json", "default"):
        return False
    data = load_map(filename)
    if not data:
        return False
    data["name"] = new_name
    save_map(data, filename)
    return True


def new_empty_map(name: str, bounds: Dict[str, int]) -> str:
    now = datetime.datetime.now().isoformat(timespec="seconds")
    data = {
        "version": 1,
        "map_format": map_layers.MAP_FORMAT,
        "name": name,
        "created": now,
        "modified": now,
        "readonly": False,
        "bounds": bounds,
        "obstacles": [],
        "walls": [],
        "tuong": [list(p) for p in TUONG_MAC_DINH],
        "khung_chay": chu_nhat(KHUNG_FW),
        "shapes": [],
        "tags": [],
        "grid": None,
        "layers": map_layers.default_layers(bounds, bounds),
    }
    _ensure_dir()
    tep = tep_trong(name)
    _obstacle_file(tep).unlink(missing_ok=True)                       # bản đồ mới: không thừa hình cũ
    _ne_file(tep).unlink(missing_ok=True)
    return save_map(data, tep)
