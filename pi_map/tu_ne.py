# -*- coding: utf-8 -*-
"""TỰ NÉ vật cản (Pi 2.8.0, người dùng duyệt 2026-12-24): ngoại lệ tự gửi lệnh, MẶC ĐỊNH TẮT, bật theo từng bản đồ.

Xe PAUSE vì ToF trong lượt đang chạy → đếm ngược ``cho_s`` giây. Hết giờ:

- ToF đã nhả (``$STA`` err_hex không còn ``ERR_OBST``) → gửi ``GO``, đi tiếp đường cũ;
- còn vật → cho lượt này thấy ô tự động nó vừa tạo, lập lại đường từ vị trí hiện tại tới mốc đang đi, gửi ``GOTO``;
- ô vật trùng một MỐC của lộ trình: ô vẫn ghi vào bản đồ, nhưng chính lượt đã thấy nó (``r["tam"]``) thì tới lượt mốc đó vẫn thử lại;
- mốc phải tới trùng ô ToF → bỏ qua (cả nhiều mốc liền nhau), đi tới mốc kế (``NE_BO_MOC``). Áp dụng cả lúc bấm
  chạy và lúc rời một mốc; LOOP TOUR vòng sau xét lại. Mốc còn bị vật vẽ tay / ô "cản" chặn thì không bỏ;
- không né được (hết đường, mốc bị chặn, sát biên không quay được, mất pose, không đánh dấu được ô…) → KHÔNG gửi gì:
  xe giữ PAUSE, lộ trình còn nguyên, trang báo lý do.

Không giới hạn số lần. Huỷ đếm ngược ngay: người dùng bấm PAUSE / STOP / GO / "Huỷ lộ trình", bỏ tick, đổi người điều
khiển. ESP từ chối (NAK) hoặc không trả lời → huỷ lộ trình như mọi lệnh chạy khác.

Module KHÔNG chạm socket: lệnh đi qua ``watch.execute()`` như ``ctl_lotrinh``. ``TuNe`` là phần trộn của ``LoTrinh``.
"""
from __future__ import annotations

import logging
import math
import time

import ctl_watch
import lap_duong
import vat_tu_dong
from lap_duong import tuong_phong

CHO_MIN_S, CHO_MAX_S, CHO_MAC_DINH_S = 0.5, 30.0, 3.0
ERR_OBST = 1 << 2          # safety.h: chốt vật cản ToF còn giữ
ERR_TOF = 1 << 8           # safety.h: mất cảm biến ToF
HUONG_VAT_DO = 45.0        # đường mới đi trong góc này so với mũi xe = vẫn hướng vào vật

log = logging.getLogger("agvmap.ctl")


def cau_hinh(d=None):
    """dict đã lưu → {"bat", "cho_s"}; thiếu / sai → TẮT, 3,0 s."""
    d = d if isinstance(d, dict) else {}
    try:
        cho = kiem_cho(d.get("cho_s"))
    except ValueError:
        cho = CHO_MAC_DINH_S
    return {"bat": d.get("bat") is True, "cho_s": cho}


def kiem_cho(v):
    """Thời gian chờ hợp lệ (s, làm tròn 0,1) hoặc ValueError."""
    if type(v) not in (int, float) or not CHO_MIN_S <= v <= CHO_MAX_S:
        raise ValueError(f"thời gian chờ phải là số {CHO_MIN_S:g}…{CHO_MAX_S:g} s")
    return round(float(v), 1)


class TuNe:
    """Trộn vào LoTrinh: dùng ``_r``, ``_lk``, ``_gate``, ``watch``, ``state``, ``_send_leg``, ``cancel``."""

    def _ne_khoi_tao(self):
        self._ne_load = None                 # hàm(ban_do) -> {"bat", "cho_s"}; None = không có tính năng
        self._vat = None                     # báo cáo ô vật cản của lần dừng vừa rồi, chưa xét

    def attach_ne(self, load):
        self._ne_load = load

    def _ne_cfg(self, ban_do):
        if self._ne_load is None:
            return cau_hinh()
        try:
            return cau_hinh(self._ne_load(ban_do))
        except Exception:                    # đọc hỏng: coi như tắt, không tự chạy
            log.exception("khong doc duoc cau hinh tu ne")
            return cau_hinh()

    def bao_vat(self, why, o=None, ly_do=""):
        """App báo sau mỗi $EVT,PAUSE,TOF|BUMP: `o` = ô vật cản, `ly_do` khác "" = ô đó KHÔNG có trên bản đồ."""
        with self._lk:
            self._vat = {"why": why, "o": o, "ly_do": ly_do}

    def ne_huy(self, vi_sao):
        """Bỏ đếm ngược (nếu có). Xe giữ PAUSE, không gửi gì."""
        with self._lk:
            r = self._r
            if not r or not r.get("ne"):
                return False
            r["ne"], r["ne_ly"] = None, vi_sao
        self.note(f"Tự né: huỷ đếm ngược – {vi_sao}", False)
        return True

    def _ne_snap(self, r):
        """Trong khoá."""
        n = r.get("ne") if r["chay"] else None
        return {"ne": {"con_s": round(max(0.0, n["han"] - self._clock()), 1), "cho_s": n["cho_s"],
                       "o": n["vat"]["o"]} if n else None,
                "ne_n": len(r.get("ne_kq") or ()), "ne_ly": r.get("ne_ly", "") if r["chay"] else ""}

    # ---------- vòng canh (luồng lộ trình) ----------
    def _ne_pause(self, r, leg, s, now):
        """Gọi mỗi tick khi $STA = PAUSE."""
        with self._lk:
            vat, self._vat = self._vat, None
            ne = r.get("ne")
        if vat is not None:
            self._ne_bat_dau(r, leg, vat, now)
            return
        if ne is None or now < ne["han"]:
            return
        if now - s["sta_t"] > ctl_watch.STA_FRESH_S:
            self._ne_dung(r, ne, "không rõ trạng thái xe ($STA cũ)")
        elif s["err"] & ERR_TOF:
            self._ne_dung(r, ne, "mất cảm biến ToF")
        elif s["err"] & ERR_OBST:
            self._send_leg(r["id"], ne=ne)
        else:
            self._ne_di_tiep(r, leg, ne)

    def _ne_bat_dau(self, r, leg, vat, now):
        if vat["why"] != "TOF" or leg["turn"] is not None:
            return
        cfg = self._ne_cfg(r["ban_do"])
        if not cfg["bat"]:
            return
        with self._lk:
            if not r["chay"] or r["leg"] is not leg or r.get("ne_cam"):       # ne_cam: đã bấm PAUSE ở chặng này
                return
            r["ne"], r["ne_ly"] = {"han": now + cfg["cho_s"], "cho_s": cfg["cho_s"], "vat": vat}, ""
        self.note(f"Tự né: ToF thấy vật, chờ {cfg['cho_s']:.1f} s")

    def _ne_nhan(self, r, ne):
        """Nhận việc trước khi gửi (đang giữ `_gate`): đếm ngược đã bị huỷ thì False."""
        with self._lk:
            if self._r is not r or not r["chay"] or r.get("ne") is not ne:
                return False
            r["ne"] = None
            return True

    def _ne_di_tiep(self, r, leg, ne):
        """ToF đã nhả: GO đi tiếp đường cũ của ESP."""
        with self._gate:
            if not self._ne_nhan(r, ne):
                return
            vt, why = self._vi_tri()
            if not why and self._doan is not None:
                d = lap_duong.cach_doan(vt, *self._doan)
                if d > lap_duong.LECH_DOAN_MM:
                    why = f"xe lệch đoạn đang đi {d:.0f} mm (> {lap_duong.LECH_DOAN_MM} mm)"
            if why:
                self._ne_dung(r, ne, why)
                return
            res = self.watch.execute("GO", r["owner"], last_hb=r["last_hb"])
            with self._lk:
                leg["t_ack"] = self._clock()
        if not res["ok"]:
            self._ne_loi(r, ne, "GO", res)
            return
        self._ne_ghi(r, ne, "tiep")

    @staticmethod
    def _cua_luot(r, hinh, bo_qua):
        """Bỏ các ô ToF nằm trên mốc mà CHÍNH lượt này vừa thấy (``r["tam"]``) nếu `bo_qua(ô)`: tới lượt mốc đó là thử lại."""
        return [h for h in hinh if lap_duong.o_tof(h) not in r["tam"] or not bo_qua(lap_duong.o_tof(h))]

    def _tac(self, ban_do, khung, truoc, diem, r=None, vua_thay=None):
        """Các ô mốc bị ô ToF chặn (bỏ qua được). Mốc còn bị vật khác chặn thì KHÔNG tính: hết đường như thường.
        `truoc` như `_chan`; `r` = lượt đang chạy: không tính ô trên mốc nó đã thấy, trừ ô `vua_thay`."""
        if self._hinh is None:
            return set()
        try:
            hinh = [h for h in self._hinh(ban_do) if not (truoc and h.get("tu_dong") and h.get("luc", 0) > truoc)]
            if r:
                hinh = self._cua_luot(r, hinh, lambda o: o != vua_thay)
            khac = lap_duong.BanDoChan([h for h in hinh if h.get("tu_dong") != "ToF"], *lap_duong.doc_cau_hinh(),
                                       khung=khung).o
            return set(vat_tu_dong.tof_chan(hinh, [(m["i"], m["j"]) for m in diem], khung)) - khac
        except Exception:                                   # đọc hỏng: không bỏ mốc nào, _chan() báo lý do
            log.exception("khong xet duoc moc bi chan")
            return set()

    @staticmethod
    def _qua(diem, k, tac):
        """Mốc đầu tiên từ k không bị chặn (len(diem) = không còn)."""
        while k < len(diem) and (diem[k]["i"], diem[k]["j"]) in tac:
            k += 1
        return k

    def _ne_vat_moc(self, r, ne, k):
        """Xét mốc phải tới khi né. -> (mốc phải tới, các mốc bỏ qua, lý do không né được)."""
        o, ly_do = ne["vat"]["o"], ne["vat"]["ly_do"]
        if ly_do:
            return k, [], f"không đánh dấu được ô vật cản: {ly_do}"
        o = tuple(o) if o else None
        if o in {(m["i"], m["j"]) for m in r["diem"]}:
            try:                                            # ô có từ trước lượt này thì vẫn chặn cả lượt
                moi = any(lap_duong.o_tof(h) == o and h.get("luc", 0) > r["t_dau"] for h in self._hinh(r["ban_do"]))
            except Exception:                               # _chan() báo lý do
                moi = False
            if moi:
                with self._lk:
                    r["tam"].add(o)
                    r["tam_qua"].discard(o)
        n = self._qua(r["diem"], k, self._tac(r["ban_do"], r["khung"], time.time(), r["diem"], r, o))
        if n < len(r["diem"]):
            return n, list(range(k, n)), ""
        m = r["diem"][k]
        return k, [], f"mốc {chr(97 + k)} ô ({m['i']}, {m['j']}) bị chướng ngại chặn, không còn mốc sau"

    def _loc_tam(self, r, dich, khung, vua_thay=None):
        """hàm(hình) cho `_chan`: ô ToF trên mốc mà lượt này đã thấy và đang làm tắc chính ô `dich` thì bỏ qua (thử lại; còn
        vật thì ToF dừng xe lần nữa), hoặc mốc ở ô đó đã vào được. Ô `vua_thay` luôn giữ."""
        def loc(hinh):
            def bo_qua(o):
                h = [h for h in hinh if lap_duong.o_tof(h) == o]
                return o != vua_thay and (o in r["tam_qua"] or bool(vat_tu_dong.tof_chan(h, [dich], khung)))
            return self._cua_luot(r, hinh, bo_qua)
        return loc

    def _ne_kiem(self, khung, vt, diem):
        """Lý do không né được dù đã có đường, "" = gửi được."""
        x, y = vt
        gx, gy = lap_duong.tam(diem[0])
        th = self.state.route_now().get("th_mrad") or 0.0
        lech = math.degrees(math.atan2(gy - y, gx - x)) - math.degrees(th / 1000.0)
        if abs((lech + 180) % 360 - 180) < HUONG_VAT_DO:
            return "đường mới vẫn hướng vào vật"
        cach = math.sqrt(tuong_phong.cach_bien2(tuong_phong._dg(khung), x, y))
        if cach < tuong_phong.QUAY_MM:
            return f"không quay được: cách biên {cach:.0f} mm (< {tuong_phong.QUAY_MM} mm)"
        return ""

    def _ne_dung(self, r, ne, why):
        """Không né được: KHÔNG gửi gì, xe giữ PAUSE, lộ trình còn nguyên (người dùng GO / STOP)."""
        with self._lk:
            if r.get("ne") is ne:
                r["ne"] = None
            r["ne_ly"] = why
        self._ne_ghi(r, ne, "het", why)

    def _ne_loi(self, r, ne, ten, res):
        """ESP từ chối / không trả lời lệnh tự gửi: huỷ lộ trình như lệnh chạy thường."""
        nak = not res["ok"] and res["ma_loi"] not in ("TIMEOUT", "LOI_SOCKET", "KHONG_NOI", "CAM", "KHOA")
        why = f"{ten} tự né " + (f"bị NAK {res['ma_loi']}" if nak else
                                 f"không được ACK ({res['ma_loi']})" + (" – xe CÓ THỂ đang chạy"
                                                                        if res.get("da_gui", True) else ""))
        self._ne_ghi(r, ne, "het", why)
        self.cancel(why)

    # ---------- nhật ký ----------
    KQ = {"tiep": ("NE_CHAY_TIEP", "chạy tiếp đường cũ"), "ne": ("NE_DUOC", "né được, đi đường vòng"),
          "bo": ("NE_BO_MOC", "bỏ qua mốc"), "het": ("NE_HET_DUONG", "hết đường, giữ PAUSE")}

    def _ne_bo_moc(self, r, ne, bo, toi):
        """Ghi từng mốc trong `bo` đã bỏ qua để tới mốc `toi` (None = hết vòng). `ne` = None: bỏ lúc xe đang đứng."""
        for n, k in enumerate(bo):
            with self._lk:
                r["bo_moc"][k] = lan = r["bo_moc"].get(k, 0) + 1
            m = r["diem"][k]
            t = (f"{chr(97 + k)} ô ({m['i']}, {m['j']}), lần bỏ thứ {lan} của mốc này, "
                 + ("không còn mốc sau" if toi is None else f"đi tới mốc {chr(97 + toi)}"))
            if ne is not None:
                self._ne_ghi(r, ne, "bo", t, k, dem=n == 0)
            else:
                self.note(f"Bỏ qua mốc bị ô ToF chặn: {t}")
                self._row(r, "NE_BO_MOC", k, ly_do=f"bị ô ToF chặn; bỏ qua mốc: {t}")

    def _ne_ghi(self, r, ne, kq, why="", k=None, dem=True):
        with self._lk:
            r.setdefault("ne_kq", [])
            if dem:
                r["ne_kq"].append(kq)
            n = len(r["ne_kq"])
        p = self.state.route_now().get("pose")
        o = ne["vat"]["o"]
        noi = f"xe ({p[0]:.0f}, {p[1]:.0f}), " if p else "xe (không rõ), "
        noi += f"vật ô ({o[0]}, {o[1]})" if o else "vật (không rõ ô)"
        ma, chu = self.KQ[kq]
        chu += f": {why}" if why else ""
        self.note(f"Tự né lần {n}: {noi} – {chu}", kq == "het")
        self._row(r, ma, k, ly_do=f"lần {n}; {noi}; {chu}")

    def _ne_tong(self, r):
        """Cuối lượt: tổng số lần né. Tắt tự né và chưa né lần nào thì không ghi gì."""
        kq = r.get("ne_kq") or []
        if not kq and not self._ne_cfg(r.get("ban_do", "")).get("bat"):
            return
        t = (f"{len(kq)} lần (chạy tiếp {kq.count('tiep')}, né được {kq.count('ne')}, "
             f"bỏ mốc {kq.count('bo')}, hết đường {kq.count('het')})")
        self.note(f"Tự né cả lượt: {t}", False)
        self._row(r, "TONG_NE", ly_do=t)
