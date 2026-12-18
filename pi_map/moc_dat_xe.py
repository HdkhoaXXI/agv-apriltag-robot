# -*- coding: utf-8 -*-
"""Mốc lộ trình cho mục "Đặt xe theo bảng tag" của Agvtag (2.0.0). CHỈ ĐỌC tệp của pi_map.

Việc đọc bản đồ / lộ trình nằm ở pi_map để đổi định dạng chỉ phải sửa một chỗ.
"""
import json
import math
import os

import lap_duong
import map_store
import mo_phong
import tuong_phong              # pi_nav, đã được lap_duong thêm vào sys.path

O_XUAT_PHAT = (6, 4)            # ô chứa gốc (0,0)


def lam_tron_huong(a):
    """Làm tròn về 0 / 90 / 180 / −90."""
    v = (int(round(a / 90.0)) % 4) * 90
    return -90 if v == 270 else v


def moc_lo_trinh(maps_dir=None):
    """Mốc a, b, c… của AGV Map: tâm ô + hướng = đoạn CUỐI đường dự kiến từ mốc trước (mốc a: từ mốc cuối)."""
    d = str(maps_dir or map_store.USER_DIR)
    try:
        with open(os.path.join(d, "lo_trinh", "diem_dich.json"), encoding="utf-8") as fh:
            ds = [((int(p["i"]), int(p["j"])), p.get("xoay") or 0) for p in json.load(fh)["diem"]][:26]
    except (OSError, ValueError, KeyError, TypeError):
        return []
    ban_do = tuong_phong.ten_dang_dung(d)
    khung = tuong_phong.khung_dang_dung(d)
    try:
        hinh = map_store.load_obstacles(ban_do)["hinh"] if maps_dir is None else []
        bd = lap_duong.BanDoChan(hinh, *(lap_duong.doc_cau_hinh() if hinh else ()), khung=khung)
    except Exception:                                        # noqa: BLE001 – hướng chỉ là gợi ý, sửa được
        bd = lap_duong.BanDoChan([], khung=khung)
    ra = []
    for k, (o, xoay) in enumerate(ds):
        truoc = next((p for p, _ in (ds[:k][::-1] + ds[k:][::-1]) if p != o), O_XUAT_PHAT)
        duong = mo_phong.duong_thuc(bd, truoc, o)
        if not duong or len(duong) < 2:
            duong = [truoc, o]
        (i0, j0), (i1, j1) = duong[-2], duong[-1]
        x, y = lap_duong.tam(o)
        ra.append({"moc": chr(97 + k), "i": o[0], "j": o[1], "x_mm": x, "y_mm": y, "xoay": xoay,
                   "yaw_deg": lam_tron_huong(math.degrees(math.atan2(j1 - j0, i1 - i0)))})
    return ra
