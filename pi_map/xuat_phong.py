# -*- coding: utf-8 -*-
"""XUẤT CẤU HÌNH PHÒNG cho firmware (bản 1.6.0, người dùng duyệt 2026-12-09).

Sinh `ESP32_AGV/include/config_room.h` từ **diện tích chạy** (đa giác vuông) của một bản đồ pi_map.
File đó KHÔNG vào git; không có nó thì firmware chạy y hệt 1.5.2 (xem `include/config.h`).

Thuần Python, chỉ đọc bản đồ và GHI MỘT file header. KHÔNG build, KHÔNG nạp, KHÔNG gửi gì tới ESP.

* Hình chữ nhật không chạy = `tuong_phong.hinh_cam()` – đúng danh sách `MAP_OBST_MM[]` mà firmware nhận,
  và cũng chính là danh sách `tuong_phong.o_lap()` dùng để chặn ô, nên hai bên không thể lệch nhau.
* **Mã khung** = 8 ký tự hex đầu của sha256 trên chuỗi chuẩn hoá của khung bao + danh sách hình chữ nhật
  + bước ô. KHÔNG gồm tên phòng: đổi tên phòng không làm lệch mã, đổi hình thì lệch.
"""
from __future__ import annotations

import hashlib
import re
import sys
import unicodedata
from pathlib import Path

_PI_NAV = str(Path(__file__).resolve().parent.parent / "pi_nav")
if _PI_NAV not in sys.path:
    sys.path.append(_PI_NAV)
import tuong_phong                                                    # noqa: E402

HEADER = Path(__file__).resolve().parent.parent / "ESP32_AGV" / "include" / "config_room.h"
OBST_MAX = tuong_phong.hang_so_fw("MAP_OBST_MAX")     # đọc từ config.h
TEN_DAI_MAX = 24
TEN_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,%d}$" % (TEN_DAI_MAX - 1))
MA_MAC_DINH = "00000000"      # firmware không có config_room.h báo mã này


class LoiPhong(Exception):
    """Không xuất được: tên sai, khung sai, quá nhiều hình chữ nhật…"""


def khong_dau(s) -> str:
    """Chuỗi bất kỳ -> ASCII in được, dùng được trong mã nguồn firmware: bỏ dấu tiếng Việt, mọi ký tự còn lại
    ngoài ASCII (và xuống dòng, "\\" - nối dòng trong chú thích //) thành "_"."""
    t = unicodedata.normalize("NFD", str(s or "")).replace("đ", "d").replace("Đ", "D")
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return "".join(c if " " <= c <= "~" and c != "\\" else "_" for c in t)


def slug(ten: str) -> str:
    """Tên người dùng gõ -> tên phòng hợp lệ: bỏ dấu, thường hoá, chỉ giữ a-z 0-9 _ -."""
    t = khong_dau(ten).lower()
    t = re.sub(r"[^a-z0-9]+", "_", t).strip("_")[:TEN_DAI_MAX]
    return t or "phong"


def kiem_ten(ten: str) -> str:
    if not TEN_RE.match(str(ten or "")):
        raise LoiPhong("tên phòng chỉ gồm a-z 0-9 _ - , bắt đầu bằng chữ hoặc số, tối đa %d ký tự"
                       % TEN_DAI_MAX)
    return ten


def _so(r):
    return (r["x_min_mm"], r["y_min_mm"], r["x_max_mm"], r["y_max_mm"])


def ma_khung(khung) -> str:
    """8 ký tự hex: nhận diện HÌNH của diện tích chạy (không gồm tên phòng)."""
    b, hh = tuong_phong.bao(khung), tuong_phong.hinh_cam(khung)
    chuoi = "v1|%d,%d,%d,%d|%d|%s" % (
        b["x_min_mm"], b["x_max_mm"], b["y_min_mm"], b["y_max_mm"], tuong_phong.O_MM,
        ";".join("%d,%d,%d,%d" % _so(r) for r in hh))
    return hashlib.sha256(chuoi.encode("utf-8")).hexdigest()[:8]


def kiem_khung(khung):
    """-> (khung đã chuẩn, khung bao, hình cấm). Sai -> LoiPhong với lý do đọc được."""
    k = tuong_phong.check_khung(khung)
    if k is None:
        raise LoiPhong("diện tích chạy không hợp lệ (xem luật ở pi_map/README.md)")
    b, hh = tuong_phong.bao(k), tuong_phong.hinh_cam(k)
    if len(hh) > OBST_MAX:
        raise LoiPhong("phòng có %d hình cấm, firmware chỉ nhận %d – vẽ gọn lại"
                       % (len(hh), OBST_MAX))
    o = tuong_phong.o_lap(k)
    if not o:
        raise LoiPhong("phòng không còn ô lập đường nào")
    if not (b["x_min_mm"] + tuong_phong.QUAY_MM <= 0 <= b["x_max_mm"] - tuong_phong.QUAY_MM
            and b["y_min_mm"] + tuong_phong.QUAY_MM <= 0 <= b["y_max_mm"] - tuong_phong.QUAY_MM):
        raise LoiPhong("phòng không chứa gốc (0, 0): điểm xuất phát phải cách mỗi mép >= %d mm"
                       % tuong_phong.QUAY_MM)
    for truc in ("x", "y"):
        n = (b[truc + "_max_mm"] - b[truc + "_min_mm"]) // tuong_phong.O_MM
        if not 1 <= n <= tuong_phong.O_TOI_DA:
            raise LoiPhong("phòng quá lớn theo trục %s: %d ô, firmware chỉ nhận %d"
                           % (truc, n, tuong_phong.O_TOI_DA))
    return k, b, hh


def noi_dung(ten: str, khung, ban_do: str = "", luc: str = "") -> str:
    """Nội dung file config_room.h (ASCII, không dấu – nó là mã nguồn firmware)."""
    kiem_ten(ten)
    k, b, hh = kiem_khung(khung)
    ma, o = ma_khung(k), tuong_phong.o_lap(k)
    # mỗi dòng của macro phải kết bằng "\\" (bản 1.6.0 thiếu: phòng từ 2 hình trở lên không biên dịch được)
    ds = ", \\\n    ".join("{%d, %d, %d, %d}" % _so(r) for r in hh) or "{0, 0, 0, 0}"
    return "".join([
        "// config_room.h - PHONG NAP KEM, do AGV Map sinh ra. KHONG SUA TAY, KHONG commit.\n",
        "// Nguon: ban do %s | sinh luc %s\n" % (khong_dau(ban_do) or "(khong ro)", khong_dau(luc) or "(khong ro)"),
        "// Xoa file nay -> firmware tro ve phong mac dinh (y het ban 1.5.2).\n",
        "// Khung bao %d x %d mm (%d x %d o 250 mm), %d hinh chu nhat khong chay, %d o lap duong.\n"
        % (b["x_max_mm"] - b["x_min_mm"], b["y_max_mm"] - b["y_min_mm"],
           (b["x_max_mm"] - b["x_min_mm"]) // tuong_phong.O_MM,
           (b["y_max_mm"] - b["y_min_mm"]) // tuong_phong.O_MM, len(hh), len(o)),
        "#pragma once\n\n",
        '#define ROOM_NAME "%s"\n' % ten,
        '#define ROOM_HASH "%s"\n' % ma,
        "#define ROOM_X_MIN_MM (%d)\n" % b["x_min_mm"],
        "#define ROOM_X_MAX_MM (%d)\n" % b["x_max_mm"],
        "#define ROOM_Y_MIN_MM (%d)\n" % b["y_min_mm"],
        "#define ROOM_Y_MAX_MM (%d)\n" % b["y_max_mm"],
        "#define ROOM_OBST_LIST \\\n    %s\n" % ds,
        "#define ROOM_OBST_N %d\n" % len(hh),
    ])


def viet(ten: str, khung, duong=None, ban_do: str = "", luc: str = "") -> dict:
    """Ghi config_room.h -> {ten, ma, duong, bao, so_hinh, so_o}. Ghi đè bản cũ (file không vào git)."""
    noi = noi_dung(ten, khung, ban_do, luc)
    p = Path(duong or HEADER)
    p.parent.mkdir(parents=True, exist_ok=True)
    tam = p.with_suffix(".h.tmp")
    try:
        tam.write_text(noi, encoding="ascii")
        tam.replace(p)
    finally:
        tam.unlink(missing_ok=True)             # ghi lỗi: không để .tmp sót, bản cũ giữ nguyên
    k = tuong_phong.check_khung(khung)
    return {"ten": ten, "ma": ma_khung(k), "duong": str(p), "bao": tuong_phong.bao(k),
            "so_hinh": len(tuong_phong.hinh_cam(k)), "so_o": len(tuong_phong.o_lap(k))}


def mo_ta_kho(ten: str, khung) -> tuple:
    """(chuỗi `phong`, chuỗi `khung`) cho fm.json / MOTA.md của kho firmware (ASCII)."""
    k, b, hh = kiem_khung(khung)
    o = tuong_phong.o_lap(k)
    return ("%s - x [%d; %d] mm, y [%d; %d] mm, %d hinh chu nhat khong chay, ma %s"
            % (ten, b["x_min_mm"], b["x_max_mm"], b["y_min_mm"], b["y_max_mm"], len(hh), ma_khung(k)),
            "%d x %d o %d mm, lap duong tren %d o"
            % ((b["x_max_mm"] - b["x_min_mm"]) // tuong_phong.O_MM,
               (b["y_max_mm"] - b["y_min_mm"]) // tuong_phong.O_MM, tuong_phong.O_MM, len(o)))
