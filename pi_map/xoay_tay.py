# -*- coding: utf-8 -*-
"""NÚT "XOAY TẠI CHỖ" (thử nghiệm, người dùng yêu cầu 2026-12-29): vị trí này có quay tại chỗ được không.

Thuần Python, không I/O, không gửi gì. Khoảng cách tới biên / hình cấm: ``thoat_bien.Phong.cach`` (phép HỘP như ``mapClearWhyIn`` của
firmware). Firmware báo ``$EVT,CAP,TURN_TAY,<mm>`` thì ngưỡng là số đó và lệnh kèm ``TAY``; không báo (bản cũ) thì giữ
``MAP_TURN_CLEAR_MM`` = 350 mm và lệnh ``TURN`` như trước. ESP luôn tự kiểm lại biên bằng pose của nó.

Vật cản trên bản đồ (ToF / cản tự thêm, hình vẽ tay, kể cả đang ẩn): ESP KHÔNG biết, chỉ web khoá, luôn ở ``TAY_MM``.
"""
from __future__ import annotations

import math
import threading

import thoat_bien
from lap_duong import tuong_phong

QUAY_MM = tuong_phong.QUAY_MM                                # 350: TURN thường
TAY_MM = tuong_phong.hang_so_fw("MAP_TURN_TAY_MM")           # 200: thân xe 150 (đo tay) + lề 50
BAN_CAN = "1.8.4-xoay"
MAX_DO = 36000                                               # 100 vòng = TURN_TAY_MAX_MRAD của firmware 1.8.5-quay
CU_DO = 180                                                  # chưa nghe CAP,TURN_MAX
BAN_VONG = "1.8.5-quay"
W_MAX_RAD_S, V_MD_MM_S, BANH_MM = 1.5, 140, 169              # = W_MAX_RAD_S, V_MAX_M_S (config.h), WHEEL_BASE_MM (board_new.h)


def max_do(cap, cap_max):
    """Góc lớn nhất (độ) của nút theo hai CAP của firmware; thiếu một cái là giữ ±180."""
    if cap is None or not cap_max:
        return CU_DO
    return max(CU_DO, min(MAX_DO, math.floor(math.degrees(cap_max / 1000.0) + 0.05)))


def rad_s(v_mm_s, tay_w=None):
    """Tốc độ quay thật: xe báo (`tay_w`, 1.8.5-quay) thì dùng số đó; bản cũ quay theo `v`, thân xe kẹp ở W_MAX (None = chưa nghe `v`)."""
    if tay_w:
        return math.radians(tay_w["that"])
    return min(W_MAX_RAD_S, 2.0 * (v_mm_s or V_MD_MM_S) / BANH_MM)


class Xem:
    def __init__(self):
        self._lk = threading.Lock()                          # nhiều trình duyệt cùng hỏi, 5 Hz
        self._k = self._phong = self._vk = self._vat = None

    def xem(self, khung, x, y, hinh, cap):
        """`hinh` = None: không đọc được vật cản. `cap` = số mm firmware báo, None = bản cũ.
        -> {"cach_mm", "vat_mm", "min_mm", "tay", "ly"}; `ly` = "" thì quay được. Số mm làm tròn XUỐNG để không nói quá."""
        with self._lk:
            k = repr(khung)
            if k != self._k:
                self._k, self._phong = k, thoat_bien.Phong(khung)
            k = repr(hinh)
            if k != self._vk:
                self._vk, self._vat = k, thoat_bien.VatCan(hinh or (), 0)
            phong, vat = self._phong, self._vat
        can = QUAY_MM if cap is None else max(cap, TAY_MM)
        cach = min(phong.cach(x, y))
        gan = min((vat.cach((x, y), h) for h in vat.hinh), default=None)
        d = {"cach_mm": math.floor(cach), "vat_mm": None if gan is None else max(0, math.floor(gan)), "min_mm": can,
             "tay": cap is not None, "ly": ""}
        if cach < 0:
            d["ly"] = f"xe ngoài khung phòng hoặc trong hình cấm {math.ceil(-cach)} mm"
        elif cach < can:
            d["ly"] = f"cách biên {d['cach_mm']} mm, cần ≥ {can} mm" + \
                ("" if d["tay"] or cach < TAY_MM else f" (firmware cũ, cần bản {BAN_CAN})")
        elif hinh is None:
            d["ly"] = "không đọc được vật cản của bản đồ"     # KHÔNG coi là không có vật cản
        elif gan is not None and gan < TAY_MM:
            d["ly"] = f"vật cản trên bản đồ cách {d['vat_mm']} mm, cần ≥ {TAY_MM} mm"
        return d
