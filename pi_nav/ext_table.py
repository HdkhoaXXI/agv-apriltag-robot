# -*- coding: utf-8 -*-
"""Ghi khối `camera_extrinsic:` của apriltag.yaml – ĐƯỜNG GHI DUY NHẤT cho extrinsic camera.

Tách khỏi `tag_table.py` (chỉ được ghi khối `tags:` và 4 dòng `map.room_*`) để mỗi khối của file cấu
hình có đúng một chỗ ghi, dễ rà soát. Dùng cho mục "Hiệu chỉnh camera" của Agvtest.

Nguyên tắc như `tag_table`: CHỈ sửa SỐ của 6 dòng (chú thích cũ giữ nguyên, ghi chú mới nối vào
cuối dòng), mọi phần khác của file không đụng tới; thử nạp bản mới bằng `navconfig.load_config`
trước khi ghi; sao lưu có giờ; ghi nhật ký.
"""
import hashlib
import json
import os
import re
import tempfile
import time

import navconfig
import tag_table

KHOA = ("x_m", "y_m", "z_m", "roll_deg", "pitch_deg", "yaw_deg")
GIOI_HAN = {"x_m": (-1.0, 1.0), "y_m": (-1.0, 1.0), "z_m": (0.0, 2.0),
            "roll_deg": (-45.0, 45.0), "pitch_deg": (-45.0, 45.0), "yaw_deg": (-45.0, 45.0)}


class ExtError(Exception):
    pass


def doc(path):
    """{khoá: số} đang có trong file (thiếu khoá -> 0.0 như navconfig)."""
    e = tag_table.load_yaml(path).get("camera_extrinsic") or {}
    return {k: float(e.get(k, 0.0)) for k in KHOA}


def _kiem(gia_tri, khoa=KHOA):
    thieu = [k for k in khoa if k not in gia_tri]
    if thieu:
        raise ExtError("thieu tham so: " + ", ".join(thieu))
    for k in khoa:
        v = gia_tri[k]
        lo, hi = GIOI_HAN[k]
        if not isinstance(v, (int, float)) or v != v or not lo <= float(v) <= hi:
            raise ExtError("%s = %r ngoai khoang %g..%g" % (k, v, lo, hi))


def ghi(path, gia_tri, ghi_chu="", log_path=None, khoa=KHOA):
    """Ghi các dòng `khoa` (mặc định cả 6) của `camera_extrinsic`. -> đường dẫn bản sao lưu. Không đổi gì -> "".

    `ghi_chu` được nối vào CUỐI dòng (sau chú thích cũ) để còn dấu vết nguồn số, như bảng tag. Dòng ngoài `khoa`
    không đụng tới. Ghi xong nhớ bản sao lưu để `quay_lai` trả đúng từng byte."""
    khoa = [k for k in KHOA if k in set(khoa)]
    if not khoa:
        raise ExtError("chua chon tham so nao de ghi")
    _kiem(gia_tri, khoa)
    with tag_table._LOCK:                                   # dùng chung khoá với tag_table: cùng một file
        with open(path, "rb") as fh:
            raw = fh.read()
        text = raw.decode("utf-8")
        cu = doc(path)
        muon = {**cu, **{k: float(gia_tri[k]) for k in khoa}}
        if all(abs(cu[k] - muon[k]) < 5e-5 for k in KHOA):
            return ""
        for k in khoa:
            so = ("%.4f" % float(gia_tri[k])).rstrip("0").rstrip(".") or "0"

            def thay(g, so=so):
                sau = g.group(2).strip()
                if ghi_chu:
                    sau = (sau + " | " + ghi_chu) if sau.startswith("#") else ("# " + ghi_chu)
                return "%s%s%s" % (g.group(1), so, ("   " + sau) if sau else "")
            text, n = re.subn(r"(?m)^([ \t]+%s:[ \t]*)[-+0-9.eE]+(.*)$" % re.escape(k),
                              thay, text, count=1)
            if n != 1:
                raise ExtError("khong sua duoc dong %s trong %s" % (k, os.path.basename(path)))
        data = text.encode("utf-8")
        fd, tam = tempfile.mkstemp(suffix=".yaml", dir=os.path.dirname(os.path.abspath(path)))
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(data)
            try:
                moi = navconfig.load_config(tam).extrinsic
            except Exception as e:                           # noqa: BLE001 – file hỏng thì KHÔNG ghi
                raise ExtError("file moi khong nap duoc: %s" % e)
            if any(abs(v - muon[k]) > 5e-4
                   for k, v in zip(KHOA, (*moi.t, *moi.rpy_deg))):
                raise ExtError("doc lai khong khop so vua ghi")
        finally:
            os.unlink(tam)
        ban_sao = tag_table._backup(path)
        tag_table._write_atomic(path, data)
        tag_table._log(log_path, "camera_extrinsic " + " ".join(
            "%s=%g" % (k, muon[k]) for k in khoa) + " (ban truoc: %s)" % os.path.basename(ban_sao))
        with open(_tep_quay_lai(path), "w", encoding="utf-8") as fh:
            json.dump({"ban_sao": os.path.basename(ban_sao), "sha": _sha(data)}, fh)
        return ban_sao


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _tep_quay_lai(path):
    return os.path.join(os.path.dirname(os.path.abspath(path)), "ext_undo.json")


def _doc_quay_lai(path):
    """-> (đường dẫn bản sao lưu, "") hoặc (None, lý do không quay lại được)."""
    try:
        with open(_tep_quay_lai(path), encoding="utf-8") as fh:
            d = json.load(fh)
        ban_sao = os.path.join(os.path.dirname(os.path.abspath(path)), os.path.basename(d["ban_sao"]))
        with open(path, "rb") as fh:
            sha = _sha(fh.read())
    except (OSError, ValueError, KeyError, TypeError):
        return None, "chưa có lần áp dụng nào để quay lại"
    if not os.path.isfile(ban_sao):
        return None, "không còn bản sao lưu %s" % os.path.basename(ban_sao)
    if sha != d.get("sha"):
        return None, "apriltag.yaml đã đổi sau lần áp dụng; bản cũ còn ở %s" % os.path.basename(ban_sao)
    return ban_sao, ""


def quay_lai_duoc(path):
    """"" = quay lại được, không thì lý do."""
    return _doc_quay_lai(path)[1]


def quay_lai(path, log_path=None):
    """Trả file về đúng từng byte trước lần `ghi` gần nhất. File đã bị sửa sau đó -> từ chối (không xoá việc của ai).
    -> tên bản sao lưu đã dùng."""
    with tag_table._LOCK:
        ban_sao, ly_do = _doc_quay_lai(path)
        if ly_do:
            raise ExtError(ly_do)
        with open(ban_sao, "rb") as fh:
            data = fh.read()
        tag_table._backup(path)
        tag_table._write_atomic(path, data)
        os.unlink(_tep_quay_lai(path))
        tag_table._log(log_path, "camera_extrinsic quay lai %s" % os.path.basename(ban_sao))
        return os.path.basename(ban_sao)


def dong_ghi_chu(nguon=""):
    """Chú thích chuẩn gắn vào 6 dòng vừa ghi (ngày + nguồn số, như quy tắc dự án)."""
    return ("Agvtest hieu chinh %s%s" % (time.strftime("%d/%m/%Y %H:%M"), ", " + nguon if nguon else ""))
