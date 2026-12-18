# -*- coding: utf-8 -*-
"""LỚP BẢN ĐỒ (`layers`) – định dạng file bản đồ **phiên bản 2** (thêm 2026-11-22).

Mỗi bản đồ có nhiều lớp; trước mắt ba lớp:

| id | Tên | Là gì |
|---|---|---|
| `dien_tich_that` | Diện tích thật | **tường phòng thực tế** (mặc định = `room` của `apriltag.yaml`) |
| `dien_tich_chay` | Diện tích chạy | **vùng xe được phép chạy** + lưới ô 250 mm (mặc định = giới hạn firmware) |
| `hinh_ve` | Hình vẽ | các hình người dùng vẽ (`shapes`) |

Thứ tự trong `layers` là thứ tự **TRÊN → DƯỚI** như người dùng thấy trong danh sách kéo-thả:
`layers[0]` nằm TRÊN CÙNG nên được **vẽ SAU CÙNG** (đè các lớp dưới). Lớp xe / tag / nón camera /
đường đi KHÔNG nằm trong danh sách này – chúng luôn vẽ trên tất cả.

**Lớp "Diện tích chạy" CHỈ để HIỂN THỊ**: không gửi gì cho ESP, không đổi giới hạn firmware
(`MAP_X_MIN_MM`… trong `ESP32_AGV/include/config.h`). Người dùng sửa lệch khỏi giới hạn firmware thì
trang hiện cảnh báo mờ "khác giới hạn firmware" – xem `khac_firmware()`.

TƯƠNG THÍCH NGƯỢC: file cũ (`map_format` thiếu / = 1) vẫn mở được – `ensure_layers()` dựng `layers`
**trong RAM** lúc đọc và **KHÔNG ghi đĩa**; chỉ khi người dùng bấm lưu thì file mới có `layers`.
Các khoá cũ (`bounds`, `room`, `grid`, `tags`, `obstacles`, `camera_extrinsic`, `origin`) **giữ
nguyên vị trí và giá trị**, nên mọi công cụ đang đọc file bản đồ (Agvmapgen…) không bị ảnh hưởng
(test: `tests/test_map_layers.py`).
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

MAP_FORMAT = 2

LAYER_THAT = "dien_tich_that"
LAYER_CHAY = "dien_tich_chay"
LAYER_HINH = "hinh_ve"
LAYER_BIEN = "bien_gioi_han"          # 1.8.1: ô ngoài biên lập đường, ô cấm quay, biên y tạm – mặc định TẮT
LAYER_IDS = (LAYER_HINH, LAYER_BIEN, LAYER_CHAY, LAYER_THAT)        # thứ tự mặc định: TRÊN -> DƯỚI

LAYER_TEN = {LAYER_THAT: "Diện tích thật", LAYER_CHAY: "Diện tích chạy", LAYER_HINH: "Hình vẽ",
             LAYER_BIEN: "Biên giới hạn"}
NET_KIEU = ("lien", "dut", "cham")                      # liền / đứt / chấm

# Phòng mặc định (người dùng chốt 2026-11-22; tường +y đổi 02/12/2026: 1208 -> 1805) – dùng khi file không có `room`
ROOM_MAC_DINH = {"x_min_mm": -1522, "x_max_mm": 1355, "y_min_mm": -1577, "y_max_mm": 1805}
# Giới hạn firmware mặc định (config.h, bản đồ chính thức 2026-11-14)
CHAY_MAC_DINH = {"x_min_mm": -1510, "x_max_mm": 1355, "y_min_mm": -1000, "y_max_mm": 1200}


def _kieu(net: str = "lien", day: int = 2, alpha: float = 0.10) -> Dict[str, Any]:
    """Kiểu vẽ của lớp. `nen` / `khung` = None nghĩa là **theo token theme** (sáng / tối)."""
    return {"nen": None, "khung": None, "net": net, "day": day, "alpha": alpha}


def _bounds(d: Optional[Dict[str, Any]], mac_dinh: Dict[str, int]) -> Dict[str, int]:
    out = dict(mac_dinh)
    for k in ("x_min_mm", "x_max_mm", "y_min_mm", "y_max_mm"):
        if isinstance(d, dict) and isinstance(d.get(k), (int, float)):
            out[k] = int(d[k])
    return out


def default_layers(bounds: Optional[Dict[str, Any]] = None,
                   room: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
    """Ba lớp mặc định, thứ tự TRÊN -> DƯỚI (Hình vẽ trên cùng)."""
    chay = _bounds(bounds, CHAY_MAC_DINH)
    that = _bounds(room, ROOM_MAC_DINH)
    return [
        {"id": LAYER_HINH, "ten": LAYER_TEN[LAYER_HINH], "hien": True,
         "bounds": None, "kieu": None, "luoi": False},
        {"id": LAYER_BIEN, "ten": LAYER_TEN[LAYER_BIEN], "hien": False, "bounds": None, "luoi": False,
         "kieu": dict(_kieu("dut", 2, 1.0), mau_ngoai=None, mau_cam=None)},
        {"id": LAYER_CHAY, "ten": LAYER_TEN[LAYER_CHAY], "hien": True,
         "bounds": chay, "kieu": dict(_kieu("lien", 2, 0.10), chan=None, chan_alpha=0.25),   # chan: MỌI ô bị chặn
         "luoi": True},
        {"id": LAYER_THAT, "ten": LAYER_TEN[LAYER_THAT], "hien": True,
         "bounds": that, "kieu": _kieu("dut", 2, 0.08), "luoi": False},
    ]


def ensure_layers(m: Dict[str, Any]) -> Dict[str, Any]:
    """Thêm `map_format` + `layers` nếu thiếu, và vá các trường thiếu của từng lớp. SỬA TẠI CHỖ.

    KHÔNG ghi đĩa, KHÔNG đổi / xoá khoá cũ nào."""
    if not isinstance(m, dict):
        return m
    mac = default_layers(m.get("bounds"), m.get("room"))
    cu = m.get("layers")
    if not isinstance(cu, list) or not cu:
        m["layers"] = mac
        m["map_format"] = MAP_FORMAT
        return m

    theo_id = {d["id"]: d for d in mac}
    ra: List[Dict[str, Any]] = []
    da_co = set()
    for ly in cu:
        if not isinstance(ly, dict) or ly.get("id") not in theo_id or ly["id"] in da_co:
            continue                                     # bỏ lớp lạ / lặp
        d = theo_id[ly["id"]]
        da_co.add(ly["id"])
        kieu = d["kieu"]
        if kieu is not None:
            k = dict(kieu)
            if isinstance(ly.get("kieu"), dict):
                for key in ("nen", "khung", "mau_ngoai", "mau_cam", "chan"):
                    if key in k and ly["kieu"].get(key):
                        k[key] = str(ly["kieu"][key])
                if ly["kieu"].get("net") in NET_KIEU:
                    k["net"] = ly["kieu"]["net"]
                if isinstance(ly["kieu"].get("day"), (int, float)):
                    k["day"] = max(1, min(20, int(ly["kieu"]["day"])))
                if isinstance(ly["kieu"].get("alpha"), (int, float)):
                    k["alpha"] = max(0.0, min(1.0, float(ly["kieu"]["alpha"])))
                if "chan_alpha" in k and isinstance(ly["kieu"].get("chan_alpha"), (int, float)):
                    k["chan_alpha"] = max(0.0, min(1.0, float(ly["kieu"]["chan_alpha"])))
            kieu = k
        ra.append({"id": ly["id"], "ten": str(ly.get("ten") or d["ten"]),
                   "hien": bool(ly.get("hien", d["hien"])),
                   "bounds": _bounds(ly.get("bounds"), d["bounds"]) if d["bounds"] else None,
                   "kieu": kieu, "luoi": bool(ly.get("luoi", d["luoi"]))})
    for d in mac:                                        # lớp còn thiếu -> thêm vào cuối (dưới cùng)
        if d["id"] in da_co:
            continue
        duoi = [n for n, x in enumerate(ra) if x["id"] == LAYER_CHAY]
        if d["id"] == LAYER_BIEN and duoi:               # "Biên giới hạn" phải nằm trên "Diện tích chạy"
            ra.insert(duoi[0], d)
        else:
            ra.append(d)
    m["layers"] = ra
    m["map_format"] = MAP_FORMAT
    return m


def get_layer(m: Dict[str, Any], lid: str) -> Optional[Dict[str, Any]]:
    for ly in (m or {}).get("layers") or []:
        if ly.get("id") == lid:
            return ly
    return None


def khac_firmware(m: Dict[str, Any], fw: Optional[Dict[str, Any]] = None) -> List[str]:
    """Lớp "Diện tích chạy" lệch khỏi giới hạn firmware -> danh sách mô tả chênh lệch (rỗng = khớp).

    CHỈ để hiện cảnh báo trên trang: pi_map không gửi gì cho ESP và không đổi giới hạn firmware."""
    ly = get_layer(m, LAYER_CHAY)
    if not ly or not isinstance(ly.get("bounds"), dict):
        return []
    g = _bounds(fw, CHAY_MAC_DINH)
    out = []
    for k, ten in (("x_min_mm", "x nhỏ nhất"), ("x_max_mm", "x lớn nhất"),
                   ("y_min_mm", "y nhỏ nhất"), ("y_max_mm", "y lớn nhất")):
        if int(ly["bounds"][k]) != int(g[k]):
            out.append(f"{ten}: bản đồ {int(ly['bounds'][k])} mm, firmware {int(g[k])} mm")
    return out
