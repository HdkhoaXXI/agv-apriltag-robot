# -*- coding: utf-8 -*-
"""Phân tích khung ESP32 → dict (THUẦN Python, không socket, không ghi gì).

Chỉ xét các bản tin ESP **tự phát** khi không ai hỏi (đọc trực tiếp từ firmware
`ESP32_AGV/src/nav.cpp`, `telemetry.cpp`, `uart_link.cpp`, env `new_t08_path_map` – xem
`docs/ARCHITECTURE.md` mục 5). Dạng khung: ``$<TÊN>,<f1>,...*<CS>``; checksum do
`agvlink.protocol.parse` (pi_link, CHỈ ĐỌC) kiểm.

Bảng khung dùng được cho trang bản đồ:

| Khung | Trường | Tần số | Dùng để |
|---|---|---|---|
| ``$ODO,t_ms,x_mm,y_mm,th_mrad,v_mm_s,w_mrad_s`` | pose + tốc độ | 20 Hz | vị trí + mũi tên hướng, vệt |
| ``$STA,t_ms,mode,pathIdx,pathLen,err_hex,uart_err,loc`` | chế độ IDLE/READY/RUN/PAUSE/DONE/FAULT | 5 Hz + khi đổi | thanh trạng thái, số node |
| ``$EVT,t_ms,NODE,idx,i,j,sai_mm`` | node vừa qua (Ô LƯỚI) | khi xảy ra | chấm node đã qua |
| ``$EVT,t_ms,PATH_DONE,x_mm,y_mm,th_mrad,sai_mm`` | về đích | khi xảy ra | đích thật + sai số |
| ``$EVT,t_ms,POSE_FIX,dx_mm,dy_mm,dth_mrad,SET\\|BLEND\\|HOLD`` | lượng sửa pose | khi xảy ra | chấm + mũi tên dx/dy |
| ``$EVT,t_ms,POSE_JUMP,dx_mm,dy_mm,dth_mrad,n`` | POSE lệch lớn | khi xảy ra | sự kiện (đỏ) |
| ``$EVT,t_ms,PAUSE,lý_do,pathIdx`` | lý do PAUSE | khi xảy ra | thanh trạng thái |
| ``$EVT,t_ms,ROOM,tên,mã,x_min,x_max,y_min,y_max,n_hình`` | phòng đang nạp (1.6.0) | sau `$BOOT` / khi hỏi | khoá / mở chạy thật |
| ``$EVT,t_ms,CAP,TURN_TAY,mm`` | firmware nhận ``TURN …,TAY`` khi cách biên ≥ mm (1.8.4-xoay) | ngay trước ROOM | nút "Xoay tại chỗ" |
| ``$EVT,t_ms,CAP,TURN_MAX,mrad`` | ``TURN …,TAY`` nhận tới ±mrad (1.8.5-quay) | cùng lúc | góc lớn nhất của nút "Xoay tại chỗ" |
| ``$EVT,t_ms,CAP,JOG,ms`` | hiểu ``$JOG`` (nhấn giữ lái tay), tự ngắt sau ms không có nhịp (1.8.6-giu) | cùng lúc | 4 nút lái tay |
| ``$EVT,t_ms,JOG,lý do,hướng,mm,mrad`` | một lần giữ vừa kết thúc (1.8.6-giu) | mỗi lần thả / dừng | 4 nút lái tay, đòi POSE sau BUMP / STALL |
| ``$EVT,t_ms,TAY_W,đặt,thật×10,trần`` | tốc độ quay của ``TURN …,TAY`` (°/s; 1.8.5-quay) | sau CAP, mỗi lần quay, khi ``wtay`` / ``vmax`` / ``wb`` đổi | ô "Tốc độ quay" |
| ``$EVT,t_ms,TURN_HAN,ms`` | hạn cả lần chạy của ``TURN …,TAY`` (1.8.5-quay) | mỗi lần bắt đầu quay, kể cả GO | pi_map chờ lâu hơn hạn này |
| ``$EVT,t_ms,SCAN_CFG,mã_quét,số_điểm,số_vòng`` · ``SCAN_START\\|PAUSE,lý_do\\|GO\\|STOP,lý_do\\|ABORT,lý_do\\|DONE`` · ``SCAN_DUNG,vòng,điểm,hướng_độ`` · ``SCAN_DI`` · ``SCAN_SKIP,vòng,điểm,hướng,lý_do`` | firmware QUÉT TAG 1.9.0 (env new_scan) | 5 s / khi xảy ra | thẻ SCAN: ghi ảnh tag theo SCAN_DUNG … SCAN_DI |
| ``$EVT,t_ms,LIMIT,L\\|R`` · ``TOF_FAIL`` · ``LOWBAT,mV`` · ``BATT_CRIT,mV`` · ``PI_LOST`` · ``PI_BACK,giây``
  · ``BAT3S_LOW,mV`` · ``BAT3S_CRIT,mV`` (pin 3S, bản 5.23) | an toàn | khi xảy ra | danh sách sự kiện |
| ``$CSV,NAV,t_ms,x,y,th_độ,pha,node,đích_x,đích_y,pwmL,pwmR`` | ĐÍCH node hiện tại (mm) | 10 Hz khi RUN | điểm đích đang đi tới, pha |
| ``$CSV,META,NAV,B,...,<đích_x>/<đích_y>,B_mm`` | đích CUỐI của lệnh GOTO (mm) | 1 lần mỗi RUN | cờ đích cuối |
| ``$CSV,END,NAV,OK\\|ABORT`` | kết thúc lượt chạy | khi xảy ra | sự kiện |
| ``$PWR,t_ms,bat1s_mV,cur_mA,pow_mW,bat3s_mV`` | áp pin 1S của Pi (mV) + dòng / công suất / áp pin 3S của motor từ INA219; **3 trường sau RỖNG khi mất INA219 – rỗng KHÔNG có nghĩa là pin kiệt**. Trường thứ 5 thêm 2026-11-24 (firmware bản 5.22); khung 4 trường của firmware cũ vẫn đọc được | 1 Hz | thanh trạng thái |
| ``$BOOT,t_ms,fw,board,has_mask,reset_reason,run_mode`` | ESP khởi động lại | 1 lần | sự kiện + xoá trạng thái cũ |
| ``$NAK,seq,LỆNH,mã`` | lệnh bị từ chối (vd ``POSE,RANGE``) | mỗi lệnh | sự kiện ĐỎ |
| ``$ACK,seq,LỆNH[,info]`` | lệnh được nhận (vd ``POSE,SET``) | mỗi lệnh | sự kiện |
| ``$LOG,t_ms,văn bản`` | log chữ | env thử | danh sách sự kiện |

**KHÔNG có trong khung tự phát** (nên trang không vẽ được – xem `pi_map/README.md`):
đường đi ĐẦY ĐỦ (``$PATH`` chỉ trả lời lệnh ``GET,PATH`` – pi_map KHÔNG gửi lệnh),
khoảng cách ToF (kênh ``$SNS`` chưa hiện thực), trạng thái cản va chạm (chỉ có khi nhấn, qua ``$EVT,LIMIT``).
"""
from __future__ import annotations

import os
import sys

_PI_LINK = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "pi_link")
if _PI_LINK not in sys.path:
    sys.path.insert(0, _PI_LINK)

from agvlink import protocol  # noqa: E402  (CHỈ ĐỌC: checksum + tách trường)

# Mã $EVT và các trường sau mã (tên, hàm đổi kiểu). None = lấy nguyên chuỗi.
_EVT_FIELDS = {
    "NODE": (("idx", int), ("i", int), ("j", int), ("err_mm", int)),
    "PATH_DONE": (("x_mm", int), ("y_mm", int), ("th_mrad", int), ("err_mm", int)),
    "POSE_FIX": (("dx_mm", int), ("dy_mm", int), ("dth_mrad", int), ("fix_kind", str)),
    "POSE_JUMP": (("dx_mm", int), ("dy_mm", int), ("dth_mrad", int), ("n", int)),
    # `tof_mm` (số đo ToF lúc dừng): firmware <= 1.8.1 CHƯA gửi -> None. Trường tuỳ chọn ở CUỐI, đọc sẵn từ Pi 2.8.0.
    "PAUSE": (("why", str), ("path_idx", int), ("tof_mm", int)),
    # Lệnh TURN quay xong (firmware 1.5.0): góc yêu cầu, góc thực, sai số = thực - yêu cầu (mrad).
    "TURN_DONE": (("req_mrad", int), ("act_mrad", int), ("err_mrad", int)),
    "TAY_W": (("dat", int), ("that10", int), ("tran", int)),   # firmware 1.8.5-quay: °/s đặt, 0,1 °/s thật sau khi kẹp, trần
    "TURN_HAN": (("ms", int),),               # firmware 1.8.5-quay: hạn của lần quay TAY vừa bắt đầu
    # Lệnh EXIT kết thúc (firmware 1.8.3-bien, thử nghiệm): OK hoặc lý do dừng, quãng đã đi, lệch hướng.
    "EXIT": (("ket", str), ("mm", int), ("lech_mrad", int)),
    # Lần nhấn giữ lái tay kết thúc (firmware 1.8.6-giu, thử nghiệm): OK / TIME / DIST / HB / BOUNDS / …, hướng, quãng, góc.
    "JOG": (("ket", str), ("huong", str), ("mm", int), ("mrad", int)),
    # Trường "dir" THÊM Ở CUỐI 2026-12-20 (khung xe 4 cản, firmware suy hướng lúc chạm):
    # F / B / CCW / CW / 0. Firmware cũ chỉ gửi 1 trường -> dir = None ("không rõ").
    "LIMIT": (("side", str), ("dir", str)),
    "TOF_FAIL": (),
    "LOWBAT": (("mv", int),),
    "BATT_CRIT": (("mv", int),),
    # Pin 3S cua nhanh motor (ban 5.23, 2026-11-24). KHAC HAN LOWBAT / BATT_CRIT (pin 1S cap cho Pi).
    "BAT3S_LOW": (("mv", int),),
    "BAT3S_CRIT": (("mv", int),),
    "PI_LOST": (),
    "PI_BACK": (("lost_s", int),),
    # Thêm 2026-11-24 (firmware bản 5.22): mất / có lại một thiết bị trên bus I2C.
    "I2C_LOST": (("dev", str),),
    "I2C_BACK": (("dev", str),),
    # Thêm 2026-12-09 (firmware bản 1.6.0): PHÒNG đang nạp trong ESP. Khung RIÊNG, nhắc lại mỗi 5 s;
    # $BOOT KHÔNG đổi. pi_map so `ma` với mã khung của bản đồ đang dùng để quyết cho chạy thật hay không.
    # Thêm 2026-12-29 (firmware 1.8.4-xoay): khả năng thêm của firmware, gửi ngay trước ROOM. CAP,TURN_TAY,<mm> = hiểu $TURN,…,TAY.
    "CAP": (("ten", str), ("gia_tri", int)),
    "ROOM": (("ten", str), ("ma", str), ("x_min_mm", int), ("x_max_mm", int),
             ("y_min_mm", int), ("y_max_mm", int), ("obst_n", int)),
    # FIRMWARE QUÉT TAG (1.9.0, env new_scan). Chỉ firmware đó phát; firmware thường không bao giờ có các khung này.
    "SCAN_CFG": (("ma_quet", str), ("so_diem", int), ("so_vong", int)),      # nhắc lại mỗi 5 s
    "SCAN_START": (), "SCAN_GO": (), "SCAN_DONE": (), "SCAN_DI": (),
    "SCAN_PAUSE": (("why", str),), "SCAN_STOP": (("why", str),), "SCAN_ABORT": (("why", str),),
    "SCAN_DUNG": (("vong", int), ("diem", int), ("huong_deg", int)),
    "SCAN_SKIP": (("vong", int), ("diem", int), ("huong_deg", int), ("why", str)),
}

# Mã sự kiện nên tô ĐỎ trên trang.
EVT_BAD = ("POSE_JUMP", "PAUSE", "LIMIT", "TOF_FAIL", "BATT_CRIT", "PI_LOST", "I2C_LOST",
           "BAT3S_CRIT", "SCAN_ABORT")


def _num(txt, cast=int, default=None):
    try:
        return cast(txt)
    except (TypeError, ValueError):
        return default


def _pack(fields, spec, out):
    """Gán `fields` theo `spec`; trường thiếu / sai kiểu = None (không ném lỗi)."""
    for k, (name, cast) in enumerate(spec):
        txt = fields[k] if k < len(fields) else None
        out[name] = txt if cast is str else _num(txt, cast)
    return out


def parse_line(raw):
    """Một dòng thô (bytes / str) → dict, hoặc None nếu không dùng được.

    Dict luôn có ``kind``; khung sai checksum trả ``{"kind": "BAD_CS"}``, dòng không phải khung
    (bootloader, log trần) trả None. KHÔNG ném lỗi với bất kỳ dòng rác nào.
    """
    if isinstance(raw, str):
        raw = raw.encode("utf-8", "replace")
    res, f = protocol.parse(raw)
    if res == protocol.BAD_CS:
        return {"kind": "BAD_CS"}
    if res != protocol.OK or not f:
        return None

    name = f[0]
    a = f[1:]                       # các trường sau tên khung

    if name == "ODO":
        return {"kind": "ODO", "t_ms": _num(a[0] if a else None),
                "x_mm": _num(a[1] if len(a) > 1 else None, float),
                "y_mm": _num(a[2] if len(a) > 2 else None, float),
                "th_mrad": _num(a[3] if len(a) > 3 else None, float),
                "v_mm_s": _num(a[4] if len(a) > 4 else None, float),
                "w_mrad_s": _num(a[5] if len(a) > 5 else None, float)}

    if name == "STA":
        return _pack(a[1:], (("mode", str), ("path_idx", int), ("path_len", int),
                             ("err_hex", str), ("uart_err", int), ("loc", int)),
                     {"kind": "STA", "t_ms": _num(a[0] if a else None)})

    if name == "EVT":
        if len(a) < 2:
            return None
        code = a[1]
        out = {"kind": "EVT", "t_ms": _num(a[0]), "code": code, "bad": code in EVT_BAD}
        spec = _EVT_FIELDS.get(code)
        if spec is None:                       # mã lạ (firmware mới hơn): giữ nguyên trường thô
            out["args"] = list(a[2:])
            return out
        return _pack(a[2:], spec, out)

    if name == "PWR":
        # Trường 5 (áp pin 3S của motor, INA219) thêm 2026-11-24 - firmware CŨ chỉ có 4 trường nên
        # `batt3s_mv` = None. Trường rỗng -> None (KHÔNG đổi thành 0: "không có số đo" khác "pin kiệt").
        return {"kind": "PWR", "t_ms": _num(a[0] if a else None),
                "batt_mv": _num(a[1] if len(a) > 1 else None),
                "cur_ma": _num(a[2] if len(a) > 2 else None),
                "pow_mw": _num(a[3] if len(a) > 3 else None),
                "batt3s_mv": _num(a[4] if len(a) > 4 else None)}

    if name == "CSV":
        return _parse_csv(a)

    if name == "BOOT":
        return _pack(a[1:], (("fw", str), ("board", str), ("has_mask", int),
                             ("reset_reason", int), ("run_mode", str)),
                     {"kind": "BOOT", "t_ms": _num(a[0] if a else None)})

    if name == "PATH":          # chỉ xuất hiện khi CHƯƠNG TRÌNH KHÁC gửi GET,PATH (pi_map không gửi)
        return _pack(a[1:], (("idx", int), ("i", int), ("j", int)),
                     {"kind": "PATH", "t_ms": _num(a[0] if a else None)})

    if name == "LOG":
        return {"kind": "LOG", "t_ms": _num(a[0] if a else None),
                "text": ",".join(a[1:]) if len(a) > 1 else ""}

    if name in ("ACK", "NAK"):
        return {"kind": name, "seq": _num(a[0] if a else None),
                "cmd": a[1] if len(a) > 1 else "", "info": a[2] if len(a) > 2 else ""}

    return {"kind": "KHAC", "name": name, "args": list(a)}


def _parse_csv(a):
    """``$CSV,...``: chỉ NAV / META,NAV / END,NAV là của bước 8."""
    if not a:
        return None
    if a[0] == "NAV":
        return _pack(a[1:], (("t_ms", int), ("x_mm", float), ("y_mm", float), ("th_deg", float),
                             ("phase", str), ("node", int), ("target_x_mm", float),
                             ("target_y_mm", float), ("pwm_l", float), ("pwm_r", float)),
                     {"kind": "CSV_NAV"})
    if a[0] == "META" and len(a) > 1 and a[1] == "NAV":
        # CSV,META,NAV,B,cprL,cprR,kp,ki,kd,rpm,dur_ms,ma_win,run_mode,<đích_x>/<đích_y>,B_mm
        out = {"kind": "CSV_META", "goal_x_mm": None, "goal_y_mm": None,
               "run_mode": a[11] if len(a) > 11 else None,
               "v_mm_s": _num(a[8] if len(a) > 8 else None, float)}
        if len(a) > 12 and "/" in a[12]:
            gx, _, gy = a[12].partition("/")
            out["goal_x_mm"], out["goal_y_mm"] = _num(gx, float), _num(gy, float)
        return out
    if a[0] == "END":
        return {"kind": "CSV_END", "what": a[1] if len(a) > 1 else "",
                "result": a[2] if len(a) > 2 else ""}
    return None
