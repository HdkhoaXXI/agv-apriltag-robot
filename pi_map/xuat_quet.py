# -*- coding: utf-8 -*-
"""XUẤT CẤU HÌNH QUÉT TAG cho firmware 1.9.0 (env `new_scan`): sinh `ESP32_AGV/include/config_scan.h`.

Giống `xuat_phong.py` (config_room.h): file KHÔNG vào git, chỉ MỘT file header được ghi, KHÔNG build, KHÔNG nạp,
KHÔNG gửi gì tới ESP. Firmware quét (`scan.cpp`) không build được nếu thiếu `config_scan.h` hoặc `config_room.h`, và
`static_assert` mã khung hai file khớp nhau.

* **Mã quét** = 8 hex đầu của sha256 trên (mã khung + điểm + hướng dừng). Không gồm số vòng / thời gian dừng
  (hai số đó xe báo riêng trong `$EVT,SCAN_CFG`). Đổi một điểm hay một hướng -> mã đổi.
* Điểm là TÂM ô lập đường của khung (`tuong_phong.o_lap`): luật kiểm nằm một chỗ ở `pi_nav/lo_trinh_quet.kiem`.
"""
from __future__ import annotations

import hashlib
import shlex
import sys
from pathlib import Path

import xuat_phong

_PI_NAV = str(Path(__file__).resolve().parent.parent / "pi_nav")
if _PI_NAV not in sys.path:
    sys.path.append(_PI_NAV)
import lo_trinh_quet                                                  # noqa: E402
import tuong_phong                                                    # noqa: E402

_FW_TOOLS = str(Path(__file__).resolve().parent.parent / "ESP32_AGV" / "tools")
if _FW_TOOLS not in sys.path:
    sys.path.append(_FW_TOOLS)
import fwstore                                                        # noqa: E402

HEADER = Path(__file__).resolve().parent.parent / "ESP32_AGV" / "include" / "config_scan.h"
ENV = "new_scan"
CD = "cd ~/codes_AGV/ESP32_AGV"
DICH_VU = "agv-loc agv-map agv-tag"
MAX_DIEM = tuong_phong.hang_so_fw("SCAN_MAX_POINTS")          # đọc từ config.h: firmware và web không lệch


class LoiQuet(Exception):
    """Kế hoạch quét không hợp lệ / không xuất được."""


def ma_quet(ma_khung: str, diem) -> str:
    """8 hex: nhận diện (mã khung, danh sách điểm + hướng). Thứ tự điểm / hướng có nghĩa."""
    chuoi = "q1|%s|%s" % (ma_khung, ";".join("%d,%d,%s" % (p["x_mm"], p["y_mm"], ".".join(str(h) for h in p["huong"]))
                                             for p in diem))
    return hashlib.sha256(chuoi.encode("utf-8")).hexdigest()[:8]


def kiem(ke_hoach, khung):
    """-> khung đã chuẩn. Sai -> LoiQuet (nêu MỌI lý do một lượt)."""
    k, _, _ = xuat_phong.kiem_khung(khung)
    loi = lo_trinh_quet.kiem(ke_hoach, k)
    if len(ke_hoach.get("diem") or []) > MAX_DIEM:
        loi.append("quá %d điểm (kể cả điểm về)" % MAX_DIEM)
    if loi:
        raise LoiQuet("; ".join(loi))
    return k


def noi_dung(ke_hoach, khung, ban_do: str = "", luc: str = "") -> str:
    """Nội dung config_scan.h (ASCII, không dấu – nó là mã nguồn firmware)."""
    k = kiem(ke_hoach, khung)
    ma_k, ma_q = xuat_phong.ma_khung(k), ma_quet(xuat_phong.ma_khung(k), ke_hoach["diem"])
    ds = ", \\\n    ".join("{%d, %d, %d, {%s}}" % (p["x_mm"], p["y_mm"], len(p["huong"]),
                                                  ", ".join(str(h) for h in (list(p["huong"]) + [0] * 4)[:4]))
                           for p in ke_hoach["diem"])
    return "".join([
        "// config_scan.h - CAU HINH QUET TAG (firmware 1.9.0, env new_scan), do AGV Map sinh ra. KHONG SUA TAY, KHONG commit.\n",
        "// Nguon: ban do %s | sinh luc %s\n" % (xuat_phong.khong_dau(ban_do) or "(khong ro)",
                                               xuat_phong.khong_dau(luc) or "(khong ro)"),
        "// %d diem (ke ca diem ve), %d vong, dung %d ms moi huong. Ma khung phai khop config_room.h (static_assert).\n"
        % (len(ke_hoach["diem"]), ke_hoach["so_vong"], ke_hoach["dung_ms"]),
        "#pragma once\n\n",
        '#define SCAN_ROOM_HASH "%s"\n' % ma_k,
        '#define SCAN_CODE "%s"\n' % ma_q,
        "#define SCAN_ROUNDS %d\n" % ke_hoach["so_vong"],
        "#define SCAN_DWELL_MS %d\n" % ke_hoach["dung_ms"],
        "#define SCAN_POINTS_N %d\n" % len(ke_hoach["diem"]),
        "#define SCAN_POINTS_LIST \\\n    %s\n" % ds,
    ])


def viet(ke_hoach, khung, duong=None, ban_do: str = "", luc: str = "") -> dict:
    """Ghi config_scan.h -> {ma_quet, ma_khung, duong, so_diem}. Ghi đè bản cũ (không vào git)."""
    noi = noi_dung(ke_hoach, khung, ban_do, luc)
    p = Path(duong or HEADER)
    p.parent.mkdir(parents=True, exist_ok=True)
    tam = p.with_suffix(".h.tmp")
    try:
        tam.write_text(noi, encoding="ascii")
        tam.replace(p)
    finally:
        tam.unlink(missing_ok=True)
    mk = xuat_phong.ma_khung(khung)
    return {"ma_quet": ma_quet(mk, ke_hoach["diem"]), "ma_khung": mk, "duong": str(p), "so_diem": len(ke_hoach["diem"])}


def doc_header(duong=None):
    """(mã khung, mã quét) ghi trong config_scan.h, hoặc ("", "")."""
    import re
    try:
        s = Path(duong or HEADER).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return "", ""
    ra = []
    for khoa in ("SCAN_ROOM_HASH", "SCAN_CODE"):
        m = re.search(r'#define[ \t]+%s[ \t]+"([^"]*)"' % khoa, s)
        ra.append(m.group(1) if m else "")
    return tuple(ra)


# ------------------------------------------------------------------------------------------- lệnh cho người dùng
def ten_ban(fw: str, ten_phong: str, ma_q: str) -> str:
    """fm<x.y.z>-quet-<tenphong>_<ma4>; tên phòng cắt cho vừa giới hạn tên bản của kho (33 ký tự sau dấu '-')."""
    so = "".join(c for c in fw if c.isdigit() or c == ".").strip(".")
    goc = "".join(c if c.isalnum() or c == "_" else "_" for c in ten_phong).strip("_") or "phong"
    ten = "fm%s-quet-%s_%s" % (so, goc[:33 - len("quet-_") - 4], ma_q[:4])
    if not fwstore.la_ten_ban(ten):
        raise LoiQuet("không tạo được tên bản firmware hợp lệ từ %r" % ten_phong)
    return ten


def lenh_nap(ten_ban_, ten_phong, khung, ke_hoach):
    """Các bước người dùng tự chạy (MỖI lệnh một khối chép – Agvflash hỏi xác nhận, dán cả cụm thì dòng sau bị nuốt).
    Cú pháp `fwstore.py them` khớp `ESP32_AGV/tools/fwstore.py --help` (test_quet kiểm)."""
    k = tuong_phong.check_khung(khung)
    ma_k = xuat_phong.ma_khung(k)
    ma_q = ma_quet(ma_k, ke_hoach["diem"])
    phong, o = xuat_phong.mo_ta_kho(ten_phong, k)
    them = ["python3", "tools/fwstore.py", "them", ten_ban_, ENV, "--phong", phong, "--khung", o, "--ma-khung", ma_k,
            "--ma-quet", ma_q, "--tom-tat",
            "Firmware QUET TAG: %d diem x %d vong, dung %d ms (khong dung de chay lo trinh thuong)"
            % (len(ke_hoach["diem"]) - 1, ke_hoach["so_vong"], ke_hoach["dung_ms"])]
    return [
        {"tieu_de": "Build", "lenh": [CD + " && pio run -e " + ENV],
         "ghi_chu": "Cần cả config_room.h (Xuất cấu hình phòng) và config_scan.h (vừa sinh); lệch mã khung là lỗi biên dịch."},
        {"tieu_de": "Đưa vào kho", "lenh": [CD + " && " + " ".join(shlex.quote(x) for x in them), "Agvflash --firmware"],
         "ghi_chu": "Danh sách phải có %s (mã quét %s)." % (ten_ban_, ma_q)},
        {"tieu_de": "Nạp", "lenh": ["sudo systemctl stop " + DICH_VU, "Agvflash -n " + ten_ban_, "Agvflash " + ten_ban_,
                                    "sudo systemctl start " + DICH_VU, "Agvlink status"],
         "ghi_chu": "\n".join([
             "Đặt xe ĐÚNG điểm xuất phát (tâm ô đầu tiên của lộ trình quét), kê bánh khi nạp. KHÔNG tắt pin 3S khi nạp (pin 3S nuôi cả ESP);"
             " không cắm USB.",
             "Chạy từng lệnh. Lệnh có -n chỉ xem trước. Sau nạp: Agvlink status phải là PROTO.",
             "Dừng khẩn cấp = CÔNG TẮC PIN trong tay người đi kèm (nút STOP trên web không phải dừng khẩn cấp)."])},
    ]


def lenh_nap_lai(ten_truoc):
    """Nạp lại firmware sa bàn sau khi quét xong. `ten_truoc` = bản đã nạp TRƯỚC lúc nạp bản quét (đọc từ
    ~/agv_link/fw_nap_cuoi.json, không ghi cứng); None -> chỉ nói cách liệt kê kho."""
    if not ten_truoc:
        return {"ten": None, "lenh": ["Agvflash --firmware"],
                "ghi_chu": "Không biết bản đã nạp trước đó: chọn một bản KHÔNG phải bản quét trong danh sách, rồi:"
                           " Agvflash -n <bản>, Agvflash <bản>, Agvlink status."}
    return {"ten": ten_truoc,
            "lenh": ["sudo systemctl stop " + DICH_VU, "Agvflash -n " + ten_truoc, "Agvflash " + ten_truoc,
                     "sudo systemctl start " + DICH_VU, "Agvlink status"],
            "ghi_chu": "Bản sa bàn đã nạp trước khi nạp firmware quét."}
