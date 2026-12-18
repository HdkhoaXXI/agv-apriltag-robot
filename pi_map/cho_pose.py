# -*- coding: utf-8 -*-
"""Cấu hình chờ ở mốc / điểm rẽ (bản 1.7.0) và thông tin tag của POSE do ``localize.py`` ghi. Web chỉ ghi ``cho_on_dinh.local.json`` (``t_max_ms``, ô "Chờ ở mốc"; ``quet_tag``, ô "Quét tag khi dừng"; ``quet_tag_r_m``, ô "Phạm vi quét")."""
from __future__ import annotations

import json
import logging
import math
import os
from pathlib import Path

CAU_HINH = Path(__file__).resolve().parent / "cho_on_dinh.json"
_KHOANG = {"v_mm_s": (0, 50), "w_mrad_s": (0, 200), "t_on_ms": (100, 5000), "t_max_ms": (0, 2000)}
TEN_FILE_POSE = "pose_last.json"       # localize.POSE_INFO_NAME
QUET_R_MIN, QUET_R_MAX, QUET_R_MAC_DINH = 0.3, 3.0, 1.0   # quet_tag_r_m: TÂM XE → tâm tag (m), bước 0,1
log = logging.getLogger(__name__)
_da_bao = set()                        # trang đọc cấu hình liên tục: mỗi giá trị lệch chỉ log một lần


def file_local(path=None):
    """File ghi đè ``t_max_ms`` (không theo dõi bằng git), cạnh file mặc định."""
    return Path(path or CAU_HINH).with_suffix(".local.json")


def _so(d, k, ten_file):
    lo, hi = _KHOANG[k]
    v = d.get(k) if isinstance(d, dict) else None
    if type(v) not in (int, float) or not lo <= v <= hi:
        raise ValueError(f"{ten_file}: '{k}' phải là số {lo}..{hi}")
    return v


def _bool(d, ten_file):
    v = d.get("quet_tag", True) if isinstance(d, dict) else True
    if type(v) is not bool:
        raise ValueError(f"{ten_file}: 'quet_tag' phải là true / false")
    return v


def _r(d, ten_file):
    """``quet_tag_r_m``: không khai → 1.0; làm tròn bước 0,1; ngoài 0.3..3.0 → kẹp + log."""
    v = d.get("quet_tag_r_m", QUET_R_MAC_DINH) if isinstance(d, dict) else QUET_R_MAC_DINH
    if type(v) not in (int, float) or not math.isfinite(v):
        raise ValueError(f"{ten_file}: 'quet_tag_r_m' phải là số")
    kep = round(min(max(v, QUET_R_MIN), QUET_R_MAX), 1)
    if not QUET_R_MIN <= v <= QUET_R_MAX and (ten_file, v) not in _da_bao:
        _da_bao.add((ten_file, v))
        log.warning("%s: quet_tag_r_m = %s ngoai %s..%s -> kep ve %s", ten_file, v, QUET_R_MIN, QUET_R_MAX, kep)
    return float(kep)


def doc_cau_hinh(path=None):
    """dict 4 số + ``quet_tag`` + ``quet_tag_r_m``; khoá nào có trong file .local thì lấy ở đó. Thiếu / ngoài khoảng → ValueError /
    OSError. ``quet_tag`` không khai thì là true.

    Trần v / w là ngưỡng đứng yên của cổng POSE firmware (50 mm/s, 200 mrad/s)."""
    p = Path(path or CAU_HINH)
    d = json.loads(p.read_text(encoding="utf-8"))
    ra = {k: _so(d, k, p.name) for k in _KHOANG}
    ra["quet_tag"] = _bool(d, p.name)
    ra["quet_tag_r_m"] = _r(d, p.name)
    local = file_local(p)
    if local.exists():
        rieng = json.loads(local.read_text(encoding="utf-8"))
        if not isinstance(rieng, dict) or "t_max_ms" in rieng or not {"quet_tag", "quet_tag_r_m"} & set(rieng):
            ra["t_max_ms"] = _so(rieng, "t_max_ms", local.name)
        if "quet_tag" in rieng:
            ra["quet_tag"] = _bool(rieng, local.name)
        if "quet_tag_r_m" in rieng:
            ra["quet_tag_r_m"] = _r(rieng, local.name)
    return ra


def khoang_t_max():
    return _KHOANG["t_max_ms"]


def _doc_local(path):
    try:
        d = json.loads(file_local(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return d if isinstance(d, dict) else {}


def _ghi_local(d, path):
    p = file_local(path)
    if not d:
        p.unlink(missing_ok=True)
        return
    tam = p.with_name(p.name + ".tam")
    tam.write_text(json.dumps(d) + "\n", encoding="utf-8")
    os.replace(tam, p)                      # lượt chạy đang đọc không bao giờ thấy file dở


def da_chinh(path=None):
    """``t_max_ms`` đang bị file .local ghi đè."""
    return "t_max_ms" in _doc_local(path)


def dat_t_max(ms, path=None):
    """Ghi file .local (số nguyên trong khoảng, KHÔNG kẹp)."""
    lo, hi = khoang_t_max()
    if type(ms) is not int or not lo <= ms <= hi:
        raise ValueError(f"t_max_ms phải là số nguyên {lo}..{hi}")
    _ghi_local(dict(_doc_local(path), t_max_ms=ms), path)


def dat_quet(bat, path=None):
    """Công tắc quét tag khi dừng – ghi file .local."""
    if type(bat) is not bool:
        raise ValueError("quet_tag phải là true / false")
    _ghi_local(dict(_doc_local(path), quet_tag=bat), path)


def dat_quet_r(r_m, path=None):
    """Ô "Phạm vi quét (m)" – ghi file .local (ngoài khoảng thì kẹp). None = bỏ khoá, về mặc định."""
    d = _doc_local(path)
    if r_m is None:
        d.pop("quet_tag_r_m", None)
    else:
        d["quet_tag_r_m"] = _r({"quet_tag_r_m": r_m}, "web")
    _ghi_local(d, path)


def ve_mac_dinh(path=None):
    """Nút "Mặc định" của ô "Chờ ở mốc": chỉ bỏ ``t_max_ms``, công tắc quét tag giữ nguyên."""
    d = _doc_local(path)
    d.pop("t_max_ms", None)
    _ghi_local(d, path)


def thong_tin_pose(thu_muc, seq):
    """{"conf", "tags": [[id, d_m]…]} của POSE mang `seq`, None nếu không có (POSE do chương trình khác gửi…)."""
    try:
        ds = json.loads((Path(thu_muc) / TEN_FILE_POSE).read_text(encoding="utf-8"))["pose"]
        return next((p for p in reversed(ds) if p["seq"] == seq), None)
    except (OSError, ValueError, KeyError, TypeError):
        return None
