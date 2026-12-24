# -*- coding: utf-8 -*-
"""Phần của hàng POSE (thẻ Điều khiển) mà AGV Map dùng: POSE camera mới nhất, lượt đo thước cuối, cảnh báo ngoài vùng ESP.

Đo thước + thống kê sai số đã chuyển sang AGV Live (``pi_nav/tagview/thuc_te.py``, 2.3.5); ở đây chỉ nhập lại,
không chép. Chỉ ĐỌC tệp; không ghi gì, không mở esp.sock (đặt pose đi qua ``esp_ctl.py``).
"""
from __future__ import annotations

import csv
import os
import sys
import time
from pathlib import Path

_TAGVIEW = str(Path(__file__).resolve().parent.parent / "pi_nav" / "tagview")
if _TAGVIEW not in sys.path:
    sys.path.append(_TAGVIEW)                  # cuối danh sách: không che app.py của pi_map
import place_log                                                      # noqa: E402
import thuc_te                                                        # noqa: E402
from thuc_te import camera_moi                                        # noqa: E402,F401


def _gio_s(gio):
    for fmt in ("%H:%M:%S", "%H:%M"):
        try:
            t = time.strptime(gio, fmt)
            return t.tm_hour * 3600 + t.tm_min * 60 + t.tm_sec
        except ValueError:
            continue
    return None


def do_cuoi(root, ngay=None):
    """Dòng đo thước MỚI NHẤT của hôm nay trong ba tệp (vi_tri_thuc / kiem_tag_6diem / do_lo_trinh) -> dict
    {x_mm, y_mm, th_deg, gio, tep}, hoặc None. Mới nhất = giờ lớn nhất; bằng giờ thì tệp sửa sau cùng."""
    ngay = ngay or time.strftime("%Y-%m-%d")
    tot = None
    for ten in thuc_te.TEP_DOC:
        p = Path(root) / ngay / ten
        try:
            mt = os.stat(p).st_mtime_ns
            with open(p, encoding="utf-8", newline="") as fh:
                rows = list(csv.DictReader(fh))
        except (OSError, csv.Error, ValueError):
            continue
        cx, cy, cth = thuc_te.COT_TEP[ten][0]
        for r in rows:
            x, y, th, g = thuc_te._so(r.get(cx)), thuc_te._so(r.get(cy)), thuc_te._so(r.get(cth)), _gio_s(r.get("gio", ""))
            if None in (x, y, th) or g is None:
                continue
            khoa = (g, mt)
            if tot is None or khoa >= tot[0]:
                tot = (khoa, {"x_mm": round(x), "y_mm": round(y), "th_deg": round(th, 1), "gio": r["gio"], "tep": ten})
    return tot[1] if tot else None


# ------------------------------------------------------------------------------------------- vùng ESP cho chạy
def canh_ngoai_vung(x, y, bounds, le):
    """"" nếu tâm xe cách cả 4 biên firmware >= `le` mm, ngược lại một dòng cảnh báo."""
    if (bounds["x_min_mm"] + le <= x <= bounds["x_max_mm"] - le
            and bounds["y_min_mm"] + le <= y <= bounds["y_max_mm"] - le):
        return ""
    return f"Pose ({round(x)}, {round(y)}) ngoài vùng ESP cho chạy"
