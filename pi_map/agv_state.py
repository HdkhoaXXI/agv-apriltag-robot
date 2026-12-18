"""Đọc trạng thái AGV: phiên (CHAY_XE / NGHI), kết nối ESP, $ODO."""
from __future__ import annotations
import json, time
from pathlib import Path
from typing import Any, Dict, Optional

PHIEN_FILE = Path.home() / "agv_link" / "phien.json"
STATUS_FILE = Path.home() / "agv_link" / "status.json"


def read_phien() -> Dict[str, Any]:
    """Trả về {state, since, by, ly_do}. Thiếu file = NGHI."""
    try:
        data = json.loads(PHIEN_FILE.read_text())
        return {
            "state": data.get("state", "NGHI"),
            "since": data.get("since", ""),
            "by": data.get("by", ""),
            "ly_do": data.get("ly_do", ""),
        }
    except Exception:
        return {"state": "NGHI", "since": "", "by": "", "ly_do": ""}


def read_status() -> Dict[str, Any]:
    """Trả về status.json của agv-link (kết nối, proto, ...)."""
    try:
        return json.loads(STATUS_FILE.read_text())
    except Exception:
        return {}


def get_lock_state() -> Dict[str, Any]:
    """Trạng thái khoá trang:
    - 'ok': CHAY_XE + PROTO → bình thường
    - 'no_esp': CHAY_XE nhưng mất ESP → băng đỏ
    - 'nghi': NGHI → trang mờ
    """
    phien = read_phien()
    status = read_status()

    if phien["state"] != "CHAY_XE":
        return {"lock": "nghi", "phien": phien, "status": status}

    proto = status.get("proto", False)
    link_state = status.get("state", "")
    if proto or link_state == "PROTO":
        return {"lock": "ok", "phien": phien, "status": status}
    else:
        return {"lock": "no_esp", "phien": phien, "status": status}
