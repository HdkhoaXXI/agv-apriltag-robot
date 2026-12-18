# -*- coding: utf-8 -*-
"""Nhật ký CSV của lộ trình (bản 1.4.0): mỗi lượt chạy một file ``<data>/<YYYY-MM-DD>/lotrinh_<HHMMSS>.csv``.

Chỉ ghi FILE trên đĩa, không chạm socket nào. Mỗi dòng mở – ghi – đóng nên mất điện chỉ mất dòng cuối.
Lỗi đĩa chỉ ghi log: không được làm hỏng điều phối lộ trình.
"""
from __future__ import annotations

import csv
import datetime
import logging
import pathlib
import threading

COT = ("thoi_gian", "vong", "moc", "dich_x_mm", "dich_y_mm", "toi_x_mm", "toi_y_mm", "sai_so_mm",
       "su_kien", "ly_do_huy", "tong_vong",
       "xoay_yc_do", "xoay_thuc_do", "sai_goc_do",     # bản 1.5.0: cột góc THÊM Ở CUỐI
       # bản 1.7.0: chờ ở mốc / điểm rẽ – chỉ có ở dòng su_kien CO_POSE / NOFIX
       "cho_on_dinh_ms", "cho_pose_ms", "co_pose", "loai_pose", "tag_id", "tin_cay", "khoang_cach_m")
COT_CHO = COT[-7:]

log = logging.getLogger("agvmap.ctl")


class NhatKy:
    def __init__(self, thu_muc, now=datetime.datetime.now):
        self.thu_muc = pathlib.Path(thu_muc)
        self._now = now
        self._lk = threading.Lock()

    def mo(self):
        """Tạo file cho một lượt mới (kèm dòng tiêu đề) → đường dẫn (str), "" nếu không ghi được."""
        t = self._now()
        ngay = self.thu_muc / t.strftime("%Y-%m-%d")
        with self._lk:
            try:
                ngay.mkdir(parents=True, exist_ok=True)
                goc = "lotrinh_" + t.strftime("%H%M%S")
                p, n = ngay / (goc + ".csv"), 1
                while p.exists():                       # hai lượt trong cùng một giây
                    n += 1
                    p = ngay / f"{goc}_{n}.csv"
                with open(p, "x", encoding="utf-8", newline="") as fh:
                    csv.writer(fh).writerow(COT)
            except OSError:
                log.exception("khong tao duoc file CSV lo trinh")
                return ""
        return str(p)

    def dong(self, duong_dan, su_kien, vong="", moc="", dich=None, toi=None, sai=None, ly_do="", tong_vong="",
             xoay=None, cho=None):
        """`xoay` = (yêu cầu, thực | None, sai | None) theo độ, hoặc None; `cho` = dict theo COT_CHO."""
        if not duong_dan:
            return
        dx, dy = dich or ("", "")
        tx, ty = toi or ("", "")
        hang = (self._now().isoformat(timespec="milliseconds"), vong, moc, dx, dy, tx, ty,
                "" if sai is None else round(sai), su_kien, ly_do, tong_vong,
                *("" if v is None else f"{v:.1f}" for v in (xoay or (None, None, None))),
                *((cho or {}).get(k, "") for k in COT_CHO))
        with self._lk:
            try:
                with open(duong_dan, "a", encoding="utf-8", newline="") as fh:
                    csv.writer(fh).writerow(hang)
            except OSError:
                log.exception("khong ghi duoc CSV lo trinh")
