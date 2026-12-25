# -*- coding: utf-8 -*-
"""Chế độ chỉnh camera V4L2 dùng chung cho cả ba cổng: "thu_cong" (mặc định) / "agent" (Agent tự chỉnh).

Agvtag (8083) là nơi DUY NHẤT ghi file trạng thái; pi_map (8082) và web hiệu chuẩn (5000) chỉ đọc qua `v4l2mon`.
File ghi kèm boot_id + pid + giờ sinh của tiến trình Agvtag: Agvtag không còn sống (hoặc file thiếu / hỏng) thì
coi như THỦ CÔNG, nên không có chuyện web bị khoá mãi vì dịch vụ đã chết.

Khởi động lại dịch vụ -> về Thủ công. Riêng lần chạy ĐẦU TIÊN sau khi bật Pi thì giữ chế độ đã chọn: nếu không, việc
tự đề xuất lúc bật Pi (chỉ chạy khi chế độ = Agent tự chỉnh) sẽ không bao giờ xảy ra.
"""
import json
import os
import threading
import time

THU_CONG, AGENT = "thu_cong", "agent"
TEN = {THU_CONG: "Thủ công", AGENT: "Agent tự chỉnh"}
TEP = os.environ.get("AGV_V4L2_CHE_DO") or os.path.expanduser("~/agv_link/v4l2_che_do.json")
BOOT_ID_FILE = "/proc/sys/kernel/random/boot_id"
LY_DO_CHAN = 'Camera đang ở chế độ "Agent tự chỉnh": chuyển về "Thủ công" ở AGV Live (8083), thẻ Cấu hình, rồi mới ghi'
SO_SU_KIEN = 20
_KHOA = threading.Lock()


def boot_id():
    try:
        with open(BOOT_ID_FILE, encoding="ascii") as fh:
            return fh.read().strip()
    except OSError:
        return ""


def _gio_sinh(pid):
    """Trường starttime của /proc/<pid>/stat (chống nhầm pid dùng lại); None = tiến trình không còn."""
    try:
        with open(f"/proc/{int(pid)}/stat", encoding="utf-8", errors="replace") as fh:
            return fh.read().rsplit(")", 1)[1].split()[19]
    except (OSError, ValueError, TypeError, IndexError):
        return None


def _tho(tep=None):
    try:
        with open(tep or TEP, encoding="utf-8") as fh:
            d = json.load(fh)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def dang_dung():
    """Chế độ đang có hiệu lực (mọi tiến trình gọi được)."""
    d = _tho()
    song = d.get("boot_id") == boot_id() and d.get("sinh") and d.get("sinh") == _gio_sinh(d.get("pid"))
    return AGENT if d.get("che_do") == AGENT and song else THU_CONG


def _tra_409():
    """Đang trong một yêu cầu Flask -> trả mã 409. Web cổng 5000 (mã ngoài repo) luôn trả 200 kèm lỗi, nên mã trạng
    thái được đặt ở đây để cả ba cổng giống nhau mà không phải sửa web đó."""
    try:
        from flask import after_this_request, has_request_context
    except ImportError:
        return
    if has_request_context():
        @after_this_request
        def _doi_ma(resp):
            resp.status_code = 409
            return resp


def chan_ghi():
    """Lý do chặn một lần ghi THỦ CÔNG; "" = được ghi."""
    if dang_dung() != AGENT:
        return ""
    _tra_409()
    return LY_DO_CHAN


def su_kien():
    return list(_tho().get("su_kien") or [])


def _ghi(d):
    d.update(boot_id=boot_id(), pid=os.getpid(), sinh=_gio_sinh(os.getpid()))
    os.makedirs(os.path.dirname(TEP), exist_ok=True)
    tam = f"{TEP}.{os.getpid()}.tmp"
    with open(tam, "w", encoding="utf-8") as fh:
        json.dump(d, fh, ensure_ascii=False)
    os.replace(tam, TEP)


def dat(che_do, ai=""):
    """Đổi chế độ + ghi sự kiện (file trạng thái và log dịch vụ). Người gọi đã kiểm điều kiện. OSError nếu không ghi được."""
    if che_do not in TEN:
        raise ValueError("chế độ không hợp lệ")
    with _KHOA:
        d = _tho()
        cu = d.get("che_do", THU_CONG)
        gio = time.strftime("%Y-%m-%d %H:%M:%S")
        if cu != che_do:
            d["su_kien"] = ([{"gio": gio, "tu": cu, "sang": che_do, "ai": ai}] + list(d.get("su_kien") or []))[:SO_SU_KIEN]
            print(f"v4l2 che do: {cu} -> {che_do} ({ai})", flush=True)
        d["che_do"] = che_do
        _ghi(d)


def khoi_dong():
    """Agvtag gọi MỘT lần lúc bắt đầu. -> chế độ sau khi khởi động."""
    d = _tho()
    lan_dau_sau_bat_pi = bool(d.get("boot_id")) and d["boot_id"] != boot_id()
    giu = d.get("che_do") == AGENT and lan_dau_sau_bat_pi
    if lan_dau_sau_bat_pi:
        nho_bo_cu(None)                         # camera đã mất điện: bộ cũ dở dang của lần bật trước không còn nghĩa
    dat(AGENT if giu else THU_CONG, "bật Pi: giữ chế độ đã chọn" if giu else "dịch vụ khởi động lại")
    return AGENT if giu else THU_CONG


# ---- bộ giá trị cũ khi đang dò: dịch vụ chết giữa chừng thì lần chạy sau trả lại được
def nho_bo_cu(bo):
    """bo = {tên: giá trị} trước khi dò; None = đã trả xong."""
    with _KHOA:
        d = _tho()
        if bo is None:
            d.pop("bo_cu_do_dang", None)
        else:
            d["bo_cu_do_dang"] = bo
        _ghi(d)


def bo_cu_do_dang():
    """Bộ cũ còn sót lại của lần dò bị ngắt TRONG CÙNG lần bật Pi (bật Pi lại thì camera đã mất điện)."""
    d = _tho()
    return d.get("bo_cu_do_dang") if d.get("boot_id") == boot_id() else None
