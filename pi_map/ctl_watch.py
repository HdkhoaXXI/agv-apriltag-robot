# -*- coding: utf-8 -*-
"""NHỊP SỐNG của trình duyệt đang lái (Pha 2, người dùng duyệt 2026-12-03).

Module này KHÔNG chạm socket: mọi lệnh đi qua ``client.command()`` (``esp_ctl.EspCtl``).

Luật: sau một ``GOTO`` / ``GO`` / ``TURN`` của web, nếu quá ``HB_TIMEOUT_S`` không nhận nhịp sống của ĐÚNG trình
duyệt đã ra lệnh trong khi ``$STA`` (còn mới) báo ``RUN`` → gửi ``PAUSE`` ĐÚNG MỘT lần, ghi log,
giữ cảnh báo cho trang. Thôi theo dõi khi: web ``PAUSE`` / ``STOP`` được ACK; lượt chạy đã kết thúc
(RUN → khác); hoặc sau lệnh ``NO_RUN_GRACE_S`` mà xe vẫn không chạy – để lượt chạy sau do chương trình
KHÁC ra lệnh không bị web dừng.

pi_map chết thì cơ chế này không còn gì bảo vệ.

KHOÁ LỆNH CỦA WEB (bản 1.4.2, người dùng duyệt 2026-12-03, phương án A): đang khoá thì ``GOTO`` / ``GO`` / ``TURN`` của web
bị từ chối (``KHOA``), không byte nào được gửi. ``STOP`` được ACK → khoá; mở khoá không gửi gì. pi_map khởi động
là ĐANG KHOÁ. Chỉ chặn đường đi qua web: lệnh gõ từ terminal vẫn tới xe.
"""
from __future__ import annotations

import logging
import threading
import time

HB_TIMEOUT_S = 3.0
STA_FRESH_S = 1.0          # $STA cũ hơn mức này không được coi là "đang RUN"
NO_RUN_GRACE_S = 2.0
TICK_S = 0.2
RUN_CMDS = ("GOTO", "GO", "TURN")
STOP_CMDS = ("PAUSE", "STOP")

log = logging.getLogger("agvmap.ctl")


class Deadman:
    def __init__(self, client, state, clock=time.monotonic):
        self.client = client
        self.state = state                      # live_state.LiveState (chỉ đọc sta_now())
        self._clock = clock
        self._lk = threading.Lock()
        self._armed = None                      # {owner, last_hb, t_cmd, run_end0}
        self._warn = None                       # {text, ok, t}
        self._stop = threading.Event()
        self._th = None
        self.route = None                       # ctl_lotrinh.LoTrinh (app gắn)
        self.khoa = True                        # khoá lệnh chạy của web (mọi trình duyệt thấy chung)

    # ---------- lệnh từ web ----------
    def execute(self, name, owner, *args, last_hb=None):
        """`last_hb` (chặng của lộ trình): giữ nhịp THẬT của trình duyệt, không tính lại từ lúc gửi."""
        if name in RUN_CMDS and self.khoa:
            return {"ok": False, "ma_loi": "KHOA", "info": "web dang khoa lenh", "da_gui": False}
        run_end0 = self.state.sta_now()["n_run_end"]
        res = self.client.command(name, *args)
        if name == "STOP" and res["ok"]:
            self.khoa = True
        now = self._clock()
        with self._lk:
            # hết giờ / đứt socket SAU khi gửi: lệnh có thể đã chạy -> vẫn theo dõi
            if name in RUN_CMDS and (res["ok"] or (res["da_gui"] and res["ma_loi"] in ("TIMEOUT", "LOI_SOCKET"))):
                self._armed = {"owner": owner, "last_hb": now if last_hb is None else last_hb, "t_cmd": now,
                               "run_end0": run_end0}
                self._warn = None
            elif name in STOP_CMDS and res["ok"]:
                self._armed = None
        log.warning("web %s %s -> %s", name, " ".join(map(str, args)), "ACK" if res["ok"] else res["ma_loi"])
        return res

    def heartbeat(self, owner):
        with self._lk:
            mine = bool(owner) and self._armed is not None and self._armed["owner"] == owner
            if mine:
                self._armed["last_hb"] = self._clock()
            return mine

    # ---------- vòng canh ----------
    def tick(self):
        sta = self.state.sta_now()
        now = self._clock()
        fresh = sta["mode"] is not None and sta["age_s"] <= STA_FRESH_S
        with self._lk:
            a = self._armed
            if a is None:
                return
            if sta["n_run_end"] != a["run_end0"]:
                self._armed = None
                return
            if not fresh:
                return                          # không biết xe đang làm gì: giữ theo dõi, chưa gửi
            if sta["mode"] != "RUN":
                if now - a["t_cmd"] > NO_RUN_GRACE_S:
                    self._armed = None
                return
            if now - a["last_hb"] <= HB_TIMEOUT_S:
                return
            silent = now - a["last_hb"]
            self._armed = None                  # nhận việc trước khi gửi: đúng MỘT lần
        res = self.client.command("PAUSE")
        if res["ok"]:
            text = f"Mất nhịp sống của trình duyệt {silent:.1f} s khi xe đang RUN: pi_map đã tự gửi PAUSE (ACK)."
        else:
            text = (f"Mất nhịp sống {silent:.1f} s: tự gửi PAUSE THẤT BẠI ({res['ma_loi']}). "
                    "Xe có thể vẫn chạy – dùng công tắc pin.")
        log.error(text)
        if self.route is not None:
            self.route.note(text)
        with self._lk:
            self._warn = {"text": text, "ok": res["ok"], "t": now}

    def snapshot(self):
        with self._lk:
            w = None
            if self._warn:
                w = {"text": self._warn["text"], "ok": self._warn["ok"],
                     "age_s": round(self._clock() - self._warn["t"], 1)}
            return {"theo_doi": self._armed is not None, "canh_bao": w, "khoa": self.khoa}

    # ---------- vòng đời ----------
    def start(self):
        if self._th is None:
            self._th = threading.Thread(target=self._run, name="ctl-watch", daemon=True)
            self._th.start()
        return self

    def stop(self):
        self._stop.set()
        if self._th is not None:
            self._th.join(2.0)
            self._th = None

    def _run(self):
        while not self._stop.wait(TICK_S):
            try:
                self.tick()
            except Exception:                   # luồng canh không được chết im lặng
                log.exception("loi vong canh nhip song")
