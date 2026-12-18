# -*- coding: utf-8 -*-
"""Phiên xác nhận "xe đang ở đúng phòng": một mã phiên cho mỗi bộ (phòng trong xe, bản đồ đang dùng), máy chủ giữ.

Người xác nhận MỘT lần cho mọi trình duyệt. Đổi mã ROOM, đổi bản đồ (tự hay tay) hoặc khởi động lại pi_map thì
phải xác nhận lại. Module này KHÔNG gửi gì tới ESP; PAUSE / STOP không đi qua đây."""
from __future__ import annotations
import secrets
import threading


class PhienXacNhan:
    def __init__(self):
        self._lk = threading.Lock()
        self._khoa = None
        self._ma = ""
        self._da = False

    def xem(self, khoa):
        """-> (mã phiên của `khoa`, đã xác nhận?). `khoa` đổi thì sinh phiên mới."""
        with self._lk:
            if khoa != self._khoa or not self._ma:
                self._khoa, self._ma, self._da = khoa, secrets.token_hex(4), False
            return self._ma, self._da

    def moi(self):
        """Bỏ phiên hiện tại (vừa "dùng bản đồ", kể cả đổi qua lại rồi về bản cũ)."""
        with self._lk:
            self._ma = ""

    def xac_nhan(self, phien) -> bool:
        with self._lk:
            if not self._ma or phien != self._ma:
                return False
            self._da = True
            return True
