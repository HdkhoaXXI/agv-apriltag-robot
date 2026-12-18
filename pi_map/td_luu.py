# -*- coding: utf-8 -*-
"""Tiến độ lộ trình bị dừng (``lo_trinh_tien_do.local.json``, không theo dõi bằng git): {diem, k, t}."""
import json
import os
from pathlib import Path

TEP = Path(__file__).resolve().parent / "lo_trinh_tien_do.local.json"


def doc(path):
    """dict | None (không có / hỏng)."""
    try:
        d = json.loads(Path(path).read_text(encoding="utf-8"))
        return d if isinstance(d, dict) and type(d.get("k")) is int and 0 <= d["k"] < len(d["diem"]) else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def ghi(path, d):
    """``d`` = None: xoá file."""
    p = Path(path)
    if d is None:
        p.unlink(missing_ok=True)
        return
    tam = p.with_name(p.name + ".tam")
    tam.write_text(json.dumps(d) + "\n", encoding="utf-8")
    os.replace(tam, p)
