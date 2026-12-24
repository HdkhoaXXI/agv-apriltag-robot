# -*- coding: utf-8 -*-
"""QUYỀN ĐIỀU KHIỂN của web (bản 2.7.0, người dùng yêu cầu 2026-12-23): tại một thời điểm chỉ MỘT tab trình duyệt
được ra lệnh / sửa. Thiết kế: ``docs/KHOA_DIEU_KHIEN.md``.

Module này KHÔNG chạm socket, không gửi gì tới xe. Mọi trạng thái nằm trong bộ nhớ: khởi động lại pi_map là quyền rỗng.

- ``cid`` = mã của tab (sessionStorage, F5 giữ nguyên) – là thứ chứng minh quyền nên KHÔNG phát cho trình duyệt khác;
  luồng live chỉ mang ``ma`` = mã rút gọn một chiều của nó.
- ``trang`` = mã của MỘT lần tải trang. Nhờ nó mà tín hiệu "đóng trang" của trang cũ tới muộn không làm mất
  quyền của trang mới sau F5.
- Hạn (ân hạn, nhịp sống) được xét mỗi lần có người gọi vào (``_xet``): luồng live gọi 5 lần / giây nên không cần luồng riêng.
"""
from __future__ import annotations

import contextlib
import hashlib
import threading
import time

AN_HAN_S = 3.0             # đóng tab / đứt SSE: cùng cid nối lại trong hạn này thì giữ quyền
HAN_CAP_S = 10.0           # trình duyệt VỪA ĐƯỢC CẤP tự tải lại trang: hạn riêng của lần đó, tính từ lúc cấp
NHIP_QUA_HAN_S = 10.0      # dự phòng: không có nhịp sống nào (mạng chết mà SSE chưa báo ngắt)
TU_CHOI_HIEN_S = 30.0      # người xin thấy "bị từ chối" trong bấy lâu
CHO_TOI_DA = 20            # số yêu cầu chờ cùng lúc
TEN_DAI = 24


def ma_cong_khai(cid):
    return hashlib.sha256(cid.encode("utf-8")).hexdigest()[:8] if cid else ""


def sach_ten(ten, ip):
    """Tên máy do người dùng đặt: bỏ ký tự điều khiển, gộp khoảng trắng, cắt ngắn; rỗng → IP."""
    s = "".join(c if c.isprintable() else " " for c in ten) if isinstance(ten, str) else ""
    return " ".join(s.split())[:TEN_DAI].strip() or ip


class QuyenLai:
    def __init__(self, clock=time.monotonic, dong_ho=time.time, ghi=None, chuyen=None, noi_xong=None,
                 bo=None):
        """ghi(câu, xấu): ghi vào Sự kiện. chuyen(cid mới, tiep): chuyển chủ lộ trình + nhịp sống (app gắn);
        tiep = False: người trước nhận quyền mà chưa hề nối lại, xe đã không có ai canh -> để vòng canh PAUSE.
        noi_xong(cid): trang của người vừa được cấp đã tải lại xong. bo(): quyền thành rỗng, không ai nhận."""
        self._clock, self._dong_ho = clock, dong_ho
        self.ghi, self.chuyen, self.noi_xong, self.bo = ghi, chuyen, noi_xong, bo
        self._vua_bo, self._tiep = False, True
        self._lk = threading.RLock()
        # Lệnh ĐẶT CHỦ cho xe (GOTO, GO, lộ trình, SCAN) và việc chuyển quyền loại trừ nhau: không có lệnh của
        # người cũ nào chạy xong SAU khi quyền đã sang người mới. PAUSE / STOP / nhịp sống không bao giờ chờ khoá này.
        self._lenh = threading.RLock()
        self._nguoi = None       # {cid, ten, ip, tu_luc, nhip, mat_tu, vi_sao, lan, han_cap, trang_cu, da_noi}
        self._sse = {}           # cid -> {trang: số luồng SSE đang mở}
        self._da_roi = {}        # (cid, trang) -> lúc báo đóng: trang đó không được nối lại
        self._trang = {}         # cid -> trang đã thấy gần nhất (của người giữ)
        self._cho = []           # yêu cầu chờ [{id, cid, ten, ip, trang, so, nhom, luc, mat_tu}]
        self._tu_choi = {}       # cid -> {ten, t}
        self._n = 0

    # ---------------------------------------------------------------- trong khoá
    def _bao(self, cau, xau=False):
        if self.ghi is not None:
            self.ghi(cau, xau)

    def _bo_quyen(self, vi_sao, tiep=True):
        n, self._nguoi = self._nguoi, None
        self._tiep = tiep
        self._vua_bo = True      # `_xet` cấp tiếp cho người chờ, hoặc báo `bo`
        self._bao(f"Quyền điều khiển: {n['ten']} ({n['ip']}) nhả – {vi_sao}")

    def _xet(self):
        now, n = self._clock(), self._nguoi
        if n is not None:
            if n["han_cap"] is not None and now > n["han_cap"]:
                n["han_cap"] = None                      # quá hạn riêng: về luật thường
            if n["mat_tu"] is not None and now - n["mat_tu"] >= AN_HAN_S and n["han_cap"] is None:
                self._bo_quyen(n["vi_sao"], n["da_noi"])
            elif now - n["nhip"] > NHIP_QUA_HAN_S:
                self._bo_quyen(f"mất nhịp sống quá {NHIP_QUA_HAN_S:g} s", False)
        self._cho = [y for y in self._cho if y["mat_tu"] is None or now - y["mat_tu"] < AN_HAN_S]
        self._tu_choi = {c: t for c, t in self._tu_choi.items() if now - t["t"] < TU_CHOI_HIEN_S}
        self._da_roi = {k: t for k, t in self._da_roi.items() if now - t < 60.0}
        if self._nguoi is None:
            self._cap_ke()

    def _cap_ke(self):
        """Quyền rỗng: tự cấp cho người xin ĐẦU TIÊN còn kết nối (luồng SSE đang mở). Tab đã mất thì bỏ qua."""
        y = min((y for y in self._cho if y["mat_tu"] is None and y["cid"] in self._sse),
                key=lambda y: y["id"], default=None)
        if y is not None:
            # Đang có lệnh của người cũ chạy dở: KHÔNG chờ ở đây (sẽ kẹt chéo khoá), lần gọi sau cấp.
            if not self._lenh.acquire(blocking=False):
                return
            try:
                self._vua_bo = False
                self._dat_nguoi(y["cid"], y["ten"], y["ip"], y["trang"])
                if self.chuyen is not None:
                    self.chuyen(y["cid"], self._tiep)
            finally:
                self._lenh.release()
            self._bao(f"Quyền điều khiển: tự chuyển cho {y['ten']} ({y['ip']}), người chờ đầu tiên")
        elif self._vua_bo:
            self._vua_bo = False
            if self.bo is not None:
                self.bo()

    def _dat_nguoi(self, cid, ten, ip, trang):
        now = self._clock()
        self._n += 1
        self._nguoi = {"cid": cid, "ten": ten, "ip": ip, "tu_luc": self._dong_ho(), "nhip": now, "mat_tu": None,
                       "vi_sao": "", "han_cap": now + HAN_CAP_S, "trang_cu": trang, "da_noi": False,
                       "lan": f"{int(self._dong_ho() * 1000)}-{self._n}"}
        self._trang[cid] = trang
        self._cho = [y for y in self._cho if y["cid"] != cid]
        self._tu_choi.pop(cid, None)

    def _noi(self, cid, trang):
        """Cùng cid nối lại kịp: thôi đếm ân hạn."""
        n = self._nguoi
        if n and n["cid"] == cid:
            n["mat_tu"] = None
            n["nhip"] = self._clock()
            if n["han_cap"] is not None and trang != n["trang_cu"]:
                n["han_cap"], n["da_noi"] = None, True   # trang tải lại sau khi được cấp đã nối xong: hết hạn riêng
                if self.noi_xong is not None:
                    self.noi_xong(cid)
        for y in self._cho:
            if y["cid"] == cid:
                y["mat_tu"], y["trang"] = None, trang

    def _mat(self, cid, vi_sao):
        now = self._clock()
        n = self._nguoi
        if n and n["cid"] == cid and n["mat_tu"] is None:
            n["mat_tu"], n["vi_sao"] = now, vi_sao
        for y in self._cho:
            if y["cid"] == cid and y["mat_tu"] is None:
                y["mat_tu"] = now

    # ---------------------------------------------------------------- hiện diện của tab
    def mo_sse(self, cid, trang):
        if not cid:
            return
        with self._lk:
            self._xet()
            if (cid, trang) in self._da_roi:
                return
            t = self._sse.setdefault(cid, {})
            t[trang] = t.get(trang, 0) + 1
            self._noi(cid, trang)
            if self._nguoi and self._nguoi["cid"] == cid:
                self._trang[cid] = trang

    def dong_sse(self, cid, trang):
        with self._lk:
            t = self._sse.get(cid)
            if not t or trang not in t:
                return                                   # đã tính lúc trang báo đóng
            t[trang] -= 1
            if t[trang] <= 0:
                del t[trang]
            if not t:
                del self._sse[cid]
                self._mat(cid, "mất kết nối với trình duyệt")
            self._xet()

    def roi(self, cid, trang):
        """Trang báo đang đóng (pagehide + sendBeacon). F5 cũng đi qua đây."""
        if not cid:
            return
        with self._lk:
            self._xet()
            self._da_roi[(cid, trang)] = self._clock()
            t = self._sse.get(cid)
            if t:
                t.pop(trang, None)
                if t:
                    return                               # trang mới của cùng tab đã nối rồi
                del self._sse[cid]
            elif self._trang.get(cid, trang) != trang:
                return                                   # trang mới đã gửi nhịp, tin của trang cũ tới muộn
            self._mat(cid, "đóng trang")

    def nhip(self, cid, trang):
        """Nhịp sống của tab. -> True nếu tab này đang giữ quyền."""
        with self._lk:
            self._xet()
            n = self._nguoi
            if not n or n["cid"] != cid:
                return False
            n["nhip"] = self._clock()
            n["da_noi"] = n["da_noi"] or n["han_cap"] is None      # trang không tự tải lại được nhưng vẫn sống
            if trang and trang != self._trang.get(cid) and (cid, trang) not in self._da_roi:
                # trang MỚI của tab (F5) đã chạy: tính là nối lại, cho thêm một ân hạn để mở luồng SSE
                self._trang[cid] = trang
                if n["mat_tu"] is not None:
                    n["mat_tu"] = self._clock()
            return True

    def dat_ten(self, cid, ten, ip):
        with self._lk:
            for o in ([self._nguoi] if self._nguoi else []) + self._cho:
                if o["cid"] == cid:
                    o["ten"] = sach_ten(ten, ip)

    # ---------------------------------------------------------------- xin / cấp / nhả
    def xet(self):
        """Vòng canh nhịp sống gọi TRƯỚC khi xét hạn: người chờ nhận quyền kịp thì xe không bị PAUSE oan."""
        with self._lk:
            self._xet()

    def giu(self, cid):
        with self._lk:
            self._xet()
            return bool(cid) and self._nguoi is not None and self._nguoi["cid"] == cid

    @contextlib.contextmanager
    def lenh(self, cid):
        """Giữ nguyên người lái trong lúc chạy một lệnh đặt chủ cho xe; yield False nếu đã mất quyền."""
        with self._lenh:
            yield self.giu(cid)

    def xin(self, cid, ten, ip, trang=""):
        """-> "duoc" (đã có quyền) | "cho" (đang chờ người giữ trả lời) | "day"."""
        ten = sach_ten(ten, ip)
        with self._lenh, self._lk:
            self._xet()
            n = self._nguoi
            if n and n["cid"] == cid:
                return "duoc"
            if n is None:
                self._vua_bo = False
                self._dat_nguoi(cid, ten, ip, trang)
                if self.chuyen is not None:
                    self.chuyen(cid, True)
                self._bao(f"Quyền điều khiển: {ten} ({ip}) nhận quyền")
                return "duoc"
            self._tu_choi.pop(cid, None)
            if any(y["cid"] == cid for y in self._cho):
                return "cho"
            if len(self._cho) >= CHO_TOI_DA:
                return "day"
            cung = [y for y in self._cho if y["ip"] == ip]             # cùng IP: đứng cạnh nhau, đánh số nối tiếp
            self._n += 1
            self._cho.append({"id": self._n, "cid": cid, "ten": ten, "ip": ip, "trang": trang,
                              "luc": self._clock(), "mat_tu": None,
                              "so": 1 + max((y["so"] for y in cung), default=0),
                              "nhom": cung[0]["nhom"] if cung else self._n})
            self._bao(f"Quyền điều khiển: {ten} ({ip}) xin quyền")
            return "cho"

    def thoi_xin(self, cid):
        with self._lk:
            self._cho = [y for y in self._cho if y["cid"] != cid]
            self._tu_choi.pop(cid, None)

    def tra_loi(self, cid, yid, cap):
        """Người giữ cấp / từ chối yêu cầu ``yid``. -> "" | "KHONG_CO_QUYEN" | "HET" (yêu cầu không còn)."""
        with self._lenh, self._lk:
            self._xet()
            n = self._nguoi
            if not n or n["cid"] != cid:
                return "KHONG_CO_QUYEN"
            y = next((y for y in self._cho if y["id"] == yid), None)
            if y is None:
                return "HET"
            if not cap:
                self._cho.remove(y)
                self._tu_choi[y["cid"]] = {"ten": n["ten"], "t": self._clock()}
                self._bao(f"Quyền điều khiển: {n['ten']} từ chối {y['ten']} ({y['ip']})")
                return ""
            self._dat_nguoi(y["cid"], y["ten"], y["ip"], y["trang"])
            if y["mat_tu"] is not None:                  # tab người xin đang đứt: chờ nối lại trong hạn vừa cấp
                self._nguoi.update(mat_tu=y["mat_tu"], vi_sao="mất kết nối với trình duyệt")
            if self.chuyen is not None:
                self.chuyen(y["cid"], True)
            self._bao(f"Quyền điều khiển: {n['ten']} chuyển cho {y['ten']} ({y['ip']})")
            return ""

    def nha(self, cid):
        with self._lk:
            if not self.giu(cid):
                return False
            self._bo_quyen("tự nhả")
            self._xet()
            return True

    def ep_nha(self):
        with self._lk:
            self._xet()
            if self._nguoi is None:
                return False
            self._bo_quyen("bị ép nhả từ máy Pi")
            self._xet()
            return True

    # ---------------------------------------------------------------- phát cho trình duyệt
    def xem(self, cid="", duoc_phep=True):
        """Khối ``quyen`` của khung live. Danh sách yêu cầu chỉ gửi cho người giữ; không bao giờ có cid."""
        with self._lk:
            self._xet()
            n, now = self._nguoi, self._clock()
            la_toi = bool(cid) and n is not None and n["cid"] == cid
            d = {"nguoi_lai": None, "la_toi": la_toi, "duoc_phep": bool(duoc_phep), "toi": "", "tu_choi_boi": "",
                 "so_cho": len(self._cho)}
            if n:
                d["nguoi_lai"] = {"ma": ma_cong_khai(n["cid"]), "ten": n["ten"], "ip": n["ip"],
                                  "tu_luc": round(n["tu_luc"], 1)}
            if la_toi:
                d["lan"] = n["lan"]
                d["yeu_cau"] = [{"id": y["id"], "ten": y["ten"], "ip": y["ip"], "so": y["so"],
                                 "cho_s": round(now - y["luc"], 1)}
                                for y in sorted(self._cho, key=lambda y: (y["nhom"], y["so"]))]
            elif cid and any(y["cid"] == cid for y in self._cho):
                d["toi"] = "cho"
            elif cid in self._tu_choi:
                d["toi"], d["tu_choi_boi"] = "tu_choi", self._tu_choi[cid]["ten"]
            return d
