# -*- coding: utf-8 -*-
"""HƯỚNG DẪN NẠP FIRMWARE sau "Xuất cấu hình phòng": sinh các lệnh người dùng tự chạy trong terminal.

CHỈ ĐỌC `config_room.h` và kho firmware. Không build, không nạp, không chạy lệnh nào.
Cú pháp `fwstore.py them` phải khớp `ESP32_AGV/tools/fwstore.py --help` (test_xuat_phong kiểm).
"""
from __future__ import annotations

import re
import shlex
import sys
from pathlib import Path

import xuat_phong

_FW_TOOLS = str(Path(__file__).resolve().parent.parent / "ESP32_AGV" / "tools")
if _FW_TOOLS not in sys.path:
    sys.path.append(_FW_TOOLS)
import fwstore                                                        # noqa: E402

ENV = "new_release"
DICH_VU = "agv-loc agv-map agv-tag"
BAN_LUI = "fm1.5.2"
CD = "cd ~/codes_AGV/ESP32_AGV"


def doc_header(duong):
    """(tên phòng, mã) đang ghi trong config_room.h; ("", "") nếu không có / không đọc được."""
    try:
        s = Path(duong).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return "", ""
    ra = []
    for khoa in ("ROOM_NAME", "ROOM_HASH"):
        m = re.search(r'#define[ \t]+%s[ \t]+"([^"]*)"' % khoa, s)
        ra.append(m.group(1) if m else "")
    return tuple(ra)


def ban_trung_ma(ma, kho=None):
    """Mô tả bản MỚI NHẤT trong kho có cùng mã khung và đủ file nạp, hoặc None."""
    ds = [m for m in fwstore.danh_sach(kho) if m.get("ma_khung") == ma and not fwstore.thieu_file(m)]
    return ds[-1] if ds else None


def ten_moi(fw, ten_phong, ma, kho=None):
    """fm<fw>-<ten_phong>_<ma4>, chỉ một dấu '-' (ngay sau phiên bản). Kho đã có tên đó với mã KHÁC (trùng 4 hex đầu) -> dùng đủ 8 hex."""
    goc = "fm%s-%s_" % (fw, ten_phong.replace("-", "_"))
    ten = goc + ma[:4]
    if fwstore.co_ban(ten, kho) and fwstore.doc(ten, kho).get("ma_khung") != ma:
        ten = goc + ma
    return ten


def _buoc(tieu_de, lenh, ghi_chu=""):
    """`lenh` = danh sách, MỖI lệnh một khối chép: Agvflash hỏi xác nhận, dán cả cụm thì dòng sau bị nuốt."""
    return {"tieu_de": tieu_de, "lenh": list(lenh), "ghi_chu": ghi_chu}


def _nap(ten, xem_truoc=True):
    return (["sudo systemctl stop " + DICH_VU] + (["Agvflash -n " + ten] if xem_truoc else [])
            + ["Agvflash " + ten, "sudo systemctl start " + DICH_VU])


def _so(v):
    """Số hiển thị trên web: dấu trừ U+2212 (lệnh chép vẫn ASCII)."""
    return str(v).replace("-", "\u2212")


def _dau(ten_map, ten_phong, ma, b, so_o, so_hinh, ten_ban, trong_kho):
    """Phần đầu hộp thoại / khối hướng dẫn: [{chu, ma}] – `ma` là đoạn hiện dạng mã sau `chu`."""
    nx = (b["x_max_mm"] - b["x_min_mm"]) // xuat_phong.tuong_phong.O_MM
    ny = (b["y_max_mm"] - b["y_min_mm"]) // xuat_phong.tuong_phong.O_MM
    ds = [("Nguồn: bản đồ đã lưu «%s»" % ten_map, ""),
          ("Tệp: ", "ESP32_AGV/include/config_room.h"),
          ("Phòng: %s · mã khung %s" % (ten_phong, ma), ""),
          ("Khung chạy: x [%s; %s] mm, y [%s; %s] mm (%d × %d ô; %d ô lập đường); %d hình cấm"
           % (_so(b["x_min_mm"]), _so(b["x_max_mm"]), _so(b["y_min_mm"]), _so(b["y_max_mm"]),
              nx, ny, so_o, so_hinh), ""),
          ("Bản firmware cần tạo: %s" % ten_ban if not trong_kho
           else "Bản firmware cần nạp: %s (đã có trong kho)" % ten_ban, ""),
          ("Firmware trên xe chưa thay đổi. Cấu hình chỉ có hiệu lực sau khi build và nạp; web không tự thực hiện"
           " hai bước này.", ""),
          ("Điều kiện nạp: xe ở trạng thái IDLE, kê bánh, không cắm cáp USB.", "")]
    return [{"chu": c, "ma": m} for c, m in ds]


def tao(khung, header, kho=None, ten_map="") -> dict:
    """-> {ma, ten_phong, ten_ban, bao, so_hinh, trong_kho, can_xuat, tieu_de, dau, canh_bao, buoc}.

    `tieu_de` / `dau` chỉ có khi config_room.h đúng là của bản đồ này (đã xuất); còn lại dùng `tom_tat`."""
    k, b, hh = xuat_phong.kiem_khung(khung)
    ma = xuat_phong.ma_khung(k)
    ten_h, ma_h = doc_header(header)
    fw = fwstore.doc_fw_version()
    co = ban_trung_ma(ma, kho)
    d = {"ma": ma, "ten_phong": ten_h if ma_h == ma else "", "bao": b, "so_hinh": len(hh), "ten_ban": None,
         "trong_kho": co["ten"] if co else None, "can_xuat": False, "canh_bao": [], "buoc": [],
         "tieu_de": "", "dau": [],
         "tom_tat": "Mã khung %s · x [%s; %s] mm · y [%s; %s] mm · %d hình cấm"
                    % (ma, _so(b["x_min_mm"]), _so(b["x_max_mm"]), _so(b["y_min_mm"]), _so(b["y_max_mm"]),
                       len(hh))}
    if co:
        ten = d["ten_ban"] = co["ten"]
        if co.get("fw_version") and co["fw_version"] != fw:
            d["canh_bao"].append("Bản %s build từ firmware %s; mã nguồn hiện là %s." % (ten, co["fw_version"], fw))
    else:
        if ma_h != ma:
            d["can_xuat"] = True
            d["canh_bao"].append("config_room.h chưa phải của bản đồ này: bấm \"Xuất cấu hình phòng\" trước.")
            return d
        ten = d["ten_ban"] = ten_moi(fw, ten_h, ma, kho)
        if not fwstore.la_ten_ban(ten):
            d["can_xuat"] = True
            d["canh_bao"].append("Tên phòng trong config_room.h không hợp lệ: xuất lại cấu hình phòng.")
            return d
        if fwstore.co_ban(ten, kho):
            d["canh_bao"].append("Kho đã có %s nhưng thiếu file nạp: lệnh \"them\" sẽ bị từ chối. Xuất lại với tên"
                                 " phòng khác." % ten)
        phong, o = xuat_phong.mo_ta_kho(ten_h, k)
        them = ["python3", "tools/fwstore.py", "them", ten, ENV, "--phong", phong, "--khung", o, "--ma-khung", ma]
        d["buoc"] += [
            _buoc("Build", [CD + " && pio run -e " + ENV]),
            _buoc("Đưa vào kho", [CD + " && " + " ".join(shlex.quote(x) for x in them), "Agvflash --firmware"],
                  "Danh sách phải có %s (mã %s)." % (ten, ma))]
    if ma_h == ma:
        d["tieu_de"] = "Đã xuất cấu hình phòng"
        d["dau"] = _dau(ten_map, ten_h, ma, b, len(xuat_phong.tuong_phong.o_lap(k)), len(hh), ten, co)
    d["buoc"] += [
        _buoc("Nạp", _nap(ten), "\n".join([
            "Chạy từng lệnh. Lệnh có -n chỉ xem trước, không chạm chân nào.",
            "Nếu cả 3 bậc báo \"DANG CHAY APP\" và hiện \"NHAN va NHA nut EN\": giữ nút BOOT trên board ESP →"
            " tắt/bật pin 3S → nhả BOOT → Enter.",
            "Nạp xong mà agv-link không lên: tắt/bật pin 3S rồi `Agvlink status`."])),
        _buoc("Kiểm", ["Agvterm", "planbench"],
              "Gõ planbench bên trong Agvterm: phải DAT, ≤ 10 000 µs. Rồi F5 trang này: xe phải báo mã %s." % ma),
        _buoc("Đường lùi", _nap(BAN_LUI, False), "Sau khi nạp, chọn lại bản đồ mặc định.")]
    return d
