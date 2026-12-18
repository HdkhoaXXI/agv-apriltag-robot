# -*- coding: utf-8 -*-
"""Lưu / tải cấu hình camera v4l2 cho pi_map – **TÁI DÙNG module của Agvtag, KHÔNG sao chép mã**.

Mọi logic (danh sách cho phép `ALLOW_CTRLS`, hàng rào `DENY_RE`, thứ tự ghi `auto_exposure` trước
`exposure_time_absolute` / `white_balance_automatic` trước `white_balance_temperature`, đọc lại so khớp,
đặt tên file, không ghi đè) nằm ở **`pi_nav/tagview/v4l2mon.py`** và được gọi trực tiếp từ đây.
pi_map KHÔNG định nghĩa lại bất kỳ danh sách / thứ tự / định dạng file nào.

Khác tagview đúng một chỗ: pi_map không có khung ảnh chẩn đoán, nên trường `stats` của file lưu
ghi rõ **`nguon = "pi_map, khong co thong ke anh"`** (`stats_fn` là điểm mở rộng có sẵn của v4l2mon,
nên hành vi của tagview không đổi một dòng nào).

QUY TẮC (người dùng duyệt 2026-11-22): chỉ GHI control khi người dùng bấm "Tải cấu hình đang chọn"
(app.py: `/api/v4l2/apply` đòi `confirm`). Vòng theo dõi định kỳ là việc của Agvtag – pi_map không
chạy luồng nào, chỉ đọc khi người dùng mở thẻ V4L2 hoặc bấm nút.
"""
from __future__ import annotations

import os
import sys

_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_TAGVIEW = os.path.join(_REPO, "pi_nav", "tagview")
if _TAGVIEW not in sys.path:
    sys.path.insert(0, _TAGVIEW)

import v4l2mon                     # noqa: E402  (pi_nav/tagview/v4l2mon.py – CHỈ ĐỌC, không sửa)

NGUON = "pi_map, khong co thong ke anh"
REASON = "nguoi dung luu (pi_map)"
SIM_FOLDER = os.path.join("/tmp", "agvmap_v4l2_sim")


def stats_pi_map():
    """`stats` của file lưu từ pi_map: không có thống kê ảnh, chỉ ghi nguồn."""
    return {"nguon": NGUON}


def make_monitor(sim=False, device=None, folder=None):
    """`v4l2mon.V4l2Monitor` dùng cho pi_map – KHÔNG `start()` (không có luồng theo dõi).

    `sim=True`: camera giả lập `v4l2mon.SimCamera` + thư mục tạm → test / `Agvmap sim` không chạm
    camera thật và không ghi vào `data/v4l2/`."""
    if sim:
        cam = v4l2mon.SimCamera()
        return v4l2mon.V4l2Monitor("sim", folder=folder or SIM_FOLDER, stats_fn=stats_pi_map,
                                   read_fn=cam.read, set_fn=cam.set)
    return v4l2mon.V4l2Monitor(device or v4l2mon.default_device(),
                               folder=folder or v4l2mon.HIST_DIR, stats_fn=stats_pi_map)


def list_files(mon):
    """Danh sách file cấu hình trong thư mục dùng chung – MỚI NHẤT TRƯỚC (thứ tự của v4l2mon)."""
    out = []
    for n in v4l2mon.list_snapshots(mon.folder):
        try:
            doc = v4l2mon.load_snapshot(mon.folder, n)
        except (OSError, ValueError):
            continue
        out.append({"file": n, "time": doc.get("time"), "reason": doc.get("reason"),
                    "note": doc.get("note", ""),
                    "nguon": (doc.get("stats") or {}).get("nguon") if isinstance(doc.get("stats"), dict) else None,
                    "changed": [v4l2mon.format_change(c) for c in doc.get("changed", [])]})
    return out
