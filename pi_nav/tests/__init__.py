# -*- coding: utf-8 -*-
"""Gói test pi_nav. Cài HÀNG RÀO "không chạm phần cứng" cho toàn bộ tiến trình test ngay khi nạp gói
(`python3 -m unittest discover -s tests` hoặc `-m unittest tests.test_x`): mọi lần nối socket tới
`~/agv_link/esp.sock` / PTY / `/dev/tty*` đều FAIL ngay. Chi tiết + cách dùng: `tests/nohw.py`.

Chạy một file test trực tiếp thì gói này không được nạp, nên file nào có thể chạm phần cứng vẫn phải tự
`import nohw; nohw.install()`.
"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import nohw          # noqa: E402

nohw.install()
# chế độ camera (Thủ công / Agent tự chỉnh): không đọc / ghi file trạng thái thật của Agvtag
os.environ["AGV_V4L2_CHE_DO"] = os.path.join(tempfile.mkdtemp(prefix="agv_che_do_test_"), "che_do.json")
os.environ["AGV_ROOM_FORCE_DEFAULT"] = "1"     # test không phụ thuộc ESP32_AGV/include/config_room.h cục bộ
