# -*- coding: utf-8 -*-
"""NHẤN GIỮ ĐỂ LÁI TAY (thử nghiệm, người dùng yêu cầu 2026-12-30): lần giữ của trang -> ``$JOG,seq,<F|B|L|R|0>,<mã giữ>``.

Module này KHÔNG chạm socket: gửi qua ``client.command`` (``esp_ctl.EspCtl``), chỉ ``JOG``. KHÔNG đụng lộ trình đang lưu.

- Trang gửi nhịp khoảng 100 ms một lần: `lan` (mã của lần giữ, chỉ tăng theo tab) và `n` (số thứ tự). Mỗi nhịp MỚI NHẤT thành đúng một
  khung; Pi không bao giờ tự sinh nhịp, nên mạng đứt là ESP hết nhịp sau 300 ms và tự ngắt động cơ.
- Lần giữ kết thúc (thả, STOP / PAUSE, mất quyền, mất nhịp > ``HB_S``, ESP từ chối) thì mã đó chết hẳn: nhịp tới muộn bị bỏ.
- Lệnh thả đi ngay, không chờ nhịp đang gửi dở. ESP cũng nhớ mã đã chết nên hai khung có đảo thứ tự cũng không làm xe chạy lại.
- Mọi luật an toàn (biên, ToF, cản, pin, 15 giây) nằm ở ESP (``jog_core.h``), không dựa vào đây.
"""
from __future__ import annotations

import logging
import random
import threading
import time

HUONG = ("F", "B", "L", "R")
TEN = {"F": "tới", "B": "lùi", "L": "xoay trái", "R": "xoay phải"}
HB_S = 0.3                      # = JOG_HB_MS của firmware
ACK_S = 0.2                     # chờ ACK một nhịp: ngắn hơn HB_S để nhịp sau còn kịp
NOI_TIEP_S = 2.0                # vừa thả xong thì $STA có thể còn RUN (xe đang giảm tốc): cho đổi hướng ngay
TICK_S = 0.05
BAN_CAN = "1.8.6-giu"
KHONG_THAY = ("TIMEOUT", "LOI_SOCKET", "KHONG_NOI")
VI = {"BOUNDS": "tới biên", "WALL": "sát biên, hướng này không đi được", "TOF": "ToF thấy vật phía trước", "BUMP": "cản đang chạm, hướng này bị chặn",
      "BATT": "pin cạn", "BAT3S": "pin động cơ cạn", "HB": "mất nhịp", "TIME": "đủ 15 giây, thả ra rồi nhấn lại", "DIST": "đã đi 100 mm khỏi cản, thả ra rồi nhấn lại",
      "STALL_L": "bánh trái kẹt", "STALL_R": "bánh phải kẹt", "GYRO_SAT": "gyro lỗi", "GYRO_BAD": "gyro lỗi", "LINK": "mất liên kết", "STATE": "xe đang bận",
      "STOP": "đã STOP", "USER": "đã PAUSE", "END": "lần giữ này đã hết, thả ra rồi nhấn lại", "POSE_JUMP": "vị trí nhảy xa", "UNK": f"cần firmware {BAN_CAN}"}

log = logging.getLogger("agvmap.giu")


def _loi(ma, info, **kw):
    return dict({"ok": False, "ma_loi": ma, "info": info, "da_gui": False}, **kw)


class GiuLai:
    """`cho_phep(cid, noi_tiep)` -> (mã, lý do) không được bắt đầu, ("", "") = được. `ket_xe()` -> {"ket", …} của $EVT,JOG gần nhất | None."""

    def __init__(self, client, cho_phep, con_quyen=lambda cid: True, ket_xe=lambda: None, ghi=lambda cau, xau: None, clock=time.monotonic):
        self.client, self._cho_phep, self._con_quyen, self._ket_xe, self._ghi = client, cho_phep, con_quyen, ket_xe, ghi
        self._clock = clock
        self._lk = threading.Lock()
        self._gui_lk = threading.Lock()         # nhịp đi lần lượt; lệnh thả KHÔNG qua khoá này
        self._h = None                          # {cid, lan, n, huong, id, t, t0}
        self._cuoi = {}                         # cid -> `lan` lớn nhất đã chết
        self._id = random.randrange(1, 65535)
        self._t_ket = None
        self._chay = threading.Event()
        self._th = None
        self.da_hoi = False                     # đã hỏi lại kể từ lần mở khoá gần nhất

    # ---------- trong khoá _lk ----------
    def _bo(self, h):
        """Lần giữ `h` chết. -> h nếu nó đang chạy."""
        self._cuoi[h["cid"]] = max(h["lan"], self._cuoi.get(h["cid"], 0))
        if self._h is not h:
            return None
        self._h, self._t_ket = None, self._clock()
        return h

    def _het(self, cid):
        return _loi("HET", VI["END"], cuoi=self._cuoi.get(cid, 0))

    # ---------- từ trang ----------
    def dang(self):
        with self._lk:
            return self._h["huong"] if self._h else None

    def moi(self, cid, lan):
        """Nhịp này mở một lần giữ mới? (người gọi xét thêm điều kiện của phòng)"""
        with self._lk:
            return not (self._h and self._h["cid"] == cid and self._h["lan"] == lan) and lan > self._cuoi.get(cid, 0)

    def nhip(self, cid, lan, n, huong):
        with self._lk:
            h = self._h
            if h and h["cid"] == cid and h["lan"] == lan:
                if huong != h["huong"]:
                    return _loi("RANGE", "một lần giữ chỉ một hướng")
                if n <= h["n"]:
                    return {"ok": True, "bo": True}                      # tới muộn / trùng
                h["n"], h["t"] = n, self._clock()
                cu = None
            else:
                if lan <= self._cuoi.get(cid, 0):
                    return self._het(cid)
                noi = h is not None or (self._t_ket is not None and self._clock() - self._t_ket < NOI_TIEP_S)
                if h and h["cid"] != cid:
                    self._cuoi[cid] = lan
                    return _loi("BAN", "nơi khác đang nhấn giữ")
                ma, ly = self._cho_phep(cid, noi)
                if ma:
                    self._cuoi[cid] = lan
                    return _loi(ma, ly)
                cu = self._bo(h) if h else None                          # nút trước chưa kịp báo thả
                self._id = self._id % 65535 + 1
                h = self._h = {"cid": cid, "lan": lan, "n": n, "huong": huong, "id": self._id, "t": self._clock(), "t0": self._clock()}
        if cu:
            self._gui_tha(cu)
        if h["n"] == n and not self._con_quyen(cid):                     # quyền vừa chuyển đi giữa chừng
            self.huy("mất quyền")
            return self._het(cid)
        self._canh()
        return self._gui_nhip(h, n)

    def _gui_nhip(self, h, n):
        if not self._gui_lk.acquire(timeout=ACK_S):
            return {"ok": True, "bo": True}
        try:
            with self._lk:
                if self._h is not h:
                    return self._het(h["cid"])
                if h["n"] != n:
                    return {"ok": True, "bo": True}                      # đã có nhịp mới hơn đang chờ
            res = self.client.command("JOG", h["huong"], h["id"], han_s=ACK_S)
        finally:
            self._gui_lk.release()
        if res["ok"] or res["ma_loi"] in KHONG_THAY:                     # mất một ACK: ESP tự dừng nếu nhịp sau cũng mất
            return {"ok": True, "cham": not res["ok"]}
        ma = res["ma_loi"]
        if ma == "END":                                                  # xe đã tự kết thúc: nói đúng lý do của nó
            ma = (self._ket_xe() or {}).get("ket") or ma
        with self._lk:
            la = self._bo(h)
        if la:
            self._ghi(f"Lái tay {TEN[h['huong']]}: xe dừng / không chạy, {VI.get(ma, ma)}", ma not in ("TIME", "DIST"))
        return _loi(ma, VI.get(ma, ma))

    def tha(self, cid, lan):
        """Trang báo thả. Tới trước nhịp đầu thì nhịp đó cũng bị bỏ."""
        with self._lk:
            h = self._h
            if h and h["cid"] == cid and h["lan"] <= lan:
                self._bo(h)
            else:
                h = None
            self._cuoi[cid] = max(lan, self._cuoi.get(cid, 0))
        return self._gui_tha(h) if h else {"ok": True, "bo": True}

    def _gui_tha(self, h):
        res = self.client.command("JOG", "0", h["id"], han_s=ACK_S)
        log.warning("lai tay %s: tha sau %.1f s -> %s", h["huong"], self._clock() - h["t0"], "ACK" if res["ok"] else res["ma_loi"])
        return res

    def huy(self, vi_sao, gui=True):
        """Dừng từ phía máy chủ (mất quyền, STOP, …). `gui` = False: người gọi tự gửi STOP / PAUSE."""
        with self._lk:
            h = self._h
            if h:
                self._bo(h)
        if not h:
            return False
        if gui:                                                          # có thể đang giữ khoá của lớp quyền: không chờ ACK ở đây
            threading.Thread(target=self._gui_tha, args=(h,), daemon=True).start()
        self._ghi(f"Lái tay {TEN[h['huong']]}: dừng vì {vi_sao}", False)
        return True

    # ---------- canh nhịp ----------
    def xet(self):
        with self._lk:
            h = self._h
            if not h or self._clock() - h["t"] <= HB_S:
                return
            self._bo(h)
        self._gui_tha(h)
        self._ghi(f"Lái tay {TEN[h['huong']]}: dừng vì mất nhịp của trang quá {HB_S * 1000:.0f} ms", True)

    def _canh(self):
        with self._lk:
            if self._th is None:
                self._th = threading.Thread(target=self._vong, name="giu-lai", daemon=True)
                self._th.start()
        self._chay.set()

    def _vong(self):
        while True:
            self._chay.wait()
            if self.dang() is None:
                self._chay.clear()
                if self.dang() is None:
                    continue
                self._chay.set()
            time.sleep(TICK_S)
            try:
                self.xet()
            except Exception:                   # luồng canh không được chết im lặng
                log.exception("loi canh nhip lai tay")
