"""Co "phien chay xe" cua agv-link (nguoi dung yeu cau 2026-11-15).

Muc dich: phan biet HAI tinh huong mat ESP32 hoan toan khac nhau.
  - CHAY_XE : dang lam viec voi xe. Mat ESP = LOI UART/nguon -> bao ro, giu nguyen thang bac
              tu phuc hoi day du (recover.py).
  - NGHI    : nguoi dung CHU DONG tat nguon ESP (vd buoi toi). Mat ESP la binh thuong ->
              chi tham do nhe (mo cong + PING moi `nghi_ping_s`), KHONG nhap baud, KHONG reset ESP,
              va log khong duoc lap (xem logutil.set_nghi_gate).
Thay cho viec phai `sudo systemctl stop agv-link` moi toi.

Co luu o ~/agv_link/phien.json -> con giu sau reboot. THIEU FILE / FILE SAI = NGHI (an toan:
khong tu reset ESP, khong bao loi tran lan khi khong ai lam viec voi xe).

Module nay chi doc/ghi JSON + quyet dinh chuyen trang thai (thuan Python, khong serial) -> test duoc.
"""

import json
import os
import time

CHAY_XE = "CHAY_XE"
NGHI = "NGHI"
STATES = (CHAY_XE, NGHI)

TAY = "tay"            # nguoi dung go Agvrun
TU_DONG = "tu_dong"    # daemon tu chuyen

NHAN = {CHAY_XE: "CHAY XE", NGHI: "NGHI"}


def normalize(raw, now_wall=None):
    """dict doc tu file (hoac None / sai kieu) -> dict hop le. Thieu/sai = NGHI."""
    now = time.time() if now_wall is None else now_wall
    if not isinstance(raw, dict):
        return {"state": NGHI, "since": now, "by": TU_DONG, "ly_do": "thieu file co phien"}
    state = raw.get("state")
    if state not in STATES:
        return {"state": NGHI, "since": now, "by": TU_DONG,
                "ly_do": "trang thai trong file khong hop le (%r)" % (state,)}
    try:
        since = float(raw.get("since"))
    except (TypeError, ValueError):
        since = now
    by = raw.get("by") if raw.get("by") in (TAY, TU_DONG) else TU_DONG
    ly_do = raw.get("ly_do")
    return {"state": state, "since": since, "by": by,
            "ly_do": ly_do if isinstance(ly_do, str) else ""}


def read_file(path, now_wall=None):
    """Doc co phien. Khong co file / JSON hong -> NGHI (xem docstring module)."""
    try:
        with open(path) as f:
            raw = json.load(f)
    except (OSError, ValueError):
        raw = None
    return normalize(raw, now_wall)


def write_file(path, state, by, ly_do="", now_wall=None):
    """Ghi co phien (ghi tam roi os.replace -> daemon khong bao gio doc file nua vien)."""
    if state not in STATES:
        raise ValueError("trang thai phien khong hop le: %r" % (state,))
    d = {"state": state, "since": time.time() if now_wall is None else now_wall,
         "by": by if by in (TAY, TU_DONG) else TU_DONG, "ly_do": ly_do}
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(d, f)
    os.replace(tmp, path)
    return d


def plan_auto(state, esp_proto, lost_s, auto_on, auto_nghi_s):
    """Chuyen trang thai TU DONG. Tra ve (trang_thai_moi, ly_do) hoac (None, None).

    - NGHI ma ESP len PROTO            -> CHAY_XE (nguoi dung da bat nguon ESP de lam viec).
    - CHAY_XE ma mat ESP lien tuc qua
      auto_nghi_phut                   -> NGHI (coi nhu da tat nguon; neu khong thi day la LOI).
    `lost_s`: so giay lien tuc KHONG o che do PROTO (0 khi dang PROTO).
    """
    if not auto_on:
        return None, None
    if state == NGHI and esp_proto:
        return CHAY_XE, "ESP len PROTO khi dang NGHI -> chuyen CHAY XE"
    if state == CHAY_XE and not esp_proto and lost_s > auto_nghi_s:
        return NGHI, ("mat ESP qua %.0f phut - neu khong chu dong tat nguon thi day la LOI"
                      % (auto_nghi_s / 60.0))
    return None, None


def mo_ta(ph, wall_now=None):
    """'CHAY XE tu 21:40 (tay)' - dung cho `agvlink status` va dong chao."""
    try:
        hhmm = time.strftime("%H:%M", time.localtime(ph["since"]))
    except (ValueError, OSError, TypeError):
        hhmm = "??:??"
    return "%s tu %s (%s)" % (NHAN[ph["state"]], hhmm, ph["by"].replace("_", " "))
