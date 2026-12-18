# -*- coding: utf-8 -*-
"""Đường dẫn bản cấu hình CỐ ĐỊNH cho test (`apriltag_co_dinh.yaml`).

Test hình học đọc bản này để không hỏng khi sa bàn thật đổi. Chỉ test kiểm "cấu hình thật hợp lệ"
mới đọc `pi_nav/config/apriltag.yaml` (gọi `load_config()` không tham số)."""
import os

CO_DINH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "apriltag_co_dinh.yaml")
