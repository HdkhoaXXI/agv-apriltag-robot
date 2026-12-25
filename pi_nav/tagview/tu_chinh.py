# -*- coding: utf-8 -*-
"""Tự chỉnh camera V4L2 cho AprilTag (người dùng yêu cầu 2026-12-24).

Dò lần lượt từng control (coordinate descent) quanh cấu hình đang nạp: vòng 1 bước rộng, vòng 2 bước nhỏ quanh giá trị tốt
nhất, giá trị kém bị bỏ sau 2–4 khung, vòng nào không cải thiện thì thôi. Chấm điểm bằng chính bộ dò tag, rồi TRẢ
camera về bộ cũ và đưa ra ĐỀ XUẤT. Chỉ ghi bộ đề xuất khi người dùng bấm "Áp dụng".

Chỉ chạy khi chế độ = Agent tự chỉnh, không có lượt chạy, xe đứng yên theo ODO, thấy ≥ 1 tag. Các điều kiện xe được kiểm
lại trong lúc dò: hỏng là dừng và trả bộ cũ. Chỉ chạm `auto_exposure` + `THU`; không bao giờ độ phân giải / focus / zoom.
Module không tự mở camera / mạng: hàm đo và hàm kiểm điều kiện do app.py (hoặc test) đưa vào.
"""
import csv
import json
import os
import subprocess
import threading
import time
import urllib.request

import che_do
import v4l2mon

THU = ("exposure_time_absolute", "gain", "brightness", "contrast", "gamma", "sharpness")
AE = "auto_exposure"
AE_TAY = 1                    # mục "Manual Mode" của driver UVC
SO_VONG = 2
N_KHUNG = 10                  # số khung của một phép đo đủ (bộ cũ, giá trị được chọn, bộ đề xuất)
N_THO = 4                     # dò thô: sau ngần này khung mà chưa hơn thì bỏ, chỉ giá trị hứa hẹn mới đo đủ N_KHUNG
MAT_TAG = 0.9                 # ít tag hơn ngần này so với giá trị tốt nhất -> bỏ ngay từ khung thứ hai
LECH_TAG = 0.3                # khi mới có N_THO khung: chênh dưới ngần này coi như cùng số tag (một khung chập chờn)
KEM_RO = 30.0                 # kém ngần này điểm = kém rõ rệt: không thử giá trị xa hơn cùng phía
ON_DINH_S = 0.5               # sau khi ghi: bỏ khung nhận trước mốc này (ống camera + MJPEG còn khung cũ)
CHO_KHUNG_S = 15.0            # không có khung mới quá ngần này -> báo lỗi (camlive có thể vừa phải bật camera)
T_MAX_S = 105.0               # hết giờ thì dừng dò, còn chỗ cho phép đo cuối + trả bộ cũ (tổng ≤ ~2 phút)
CHENH_MIN = 3.0               # phải hơn ngần này điểm mới đổi (chống chọn theo nhiễu: đo lại cùng một bộ vẫn chênh vài điểm)
FPS_CAM = 30.0                # nhịp camlive xin camera
FPS_GIU = 0.85                # nhịp đo được dưới ngần này lần mốc = camera đã chậm đi
TRAN_PHOI = int(10000 / FPS_CAM)       # đơn vị driver 100 µs: phơi dài hơn một chu kỳ khung thì camera phải giảm nhịp
RUNG_THEM_MM, RUNG_THEM_TL = 1.0, 0.3  # độ rung tăng quá max(1 mm, 30 %) = xấu hơn rõ rệt
CUNG_TAG = 0.5                # chênh số tag dưới ngần này = "số tag bằng nhau"
KIEM_S = 1.0                  # nhịp kiểm lại điều kiện xe khi đang dò
URL_LIVE = "http://127.0.0.1:8082/api/live?trail_s=0"
V_YEN_MM_S, W_YEN_MRAD_S, ODO_TUOI_S = 3.0, 15.0, 1.0
COT = ("gio", "lan", "vong", "control", "gia_tri") + THU + (
    "so_tag", "margin", "chieu_lai_px", "rung_mm", "rung_do", "chay_pt", "toi_pt", "sang_tb", "so_khung", "diem", "chon")
COT_THEM = ("fps",)            # cột mới chỉ thêm vào sau
COT_GIO = ("ghi", "cho", "lay", "giai", "pose", "khac")     # ms từng khâu của phép thử


SO_DONG_NK = 60               # số dòng nhật ký giữ cho trang


class Dung(Exception):
    """Người dùng bấm Dừng."""


class BoQua(Exception):
    """Không đủ điều kiện (xe chạy, không thấy tag…) – không phải lỗi máy."""


# ------------------------------------------------------------------------------------------------- phần thuần
def odo_ly_do(d):
    """Nội dung /api/live của pi_map -> lý do KHÔNG coi là đứng yên; "" = đứng yên."""
    p = (d or {}).get("pose") or {}
    tuoi, v, w = p.get("age_s"), p.get("v_mm_s"), p.get("w_mrad_s")
    if tuoi is None or v is None or w is None:
        return "không có ODO của xe"
    if tuoi > ODO_TUOI_S:
        return f"ODO cũ {tuoi:.0f} s"
    if abs(v) > V_YEN_MM_S or abs(w) > W_YEN_MRAD_S:
        return "xe đang di chuyển (ODO)"
    return ""


def odo_tu_map(url=URL_LIVE, opener=urllib.request.urlopen):
    try:
        with opener(url, timeout=1.5) as r:
            return odo_ly_do(json.loads(r.read().decode("utf-8")))
    except (OSError, ValueError) as e:
        return f"không đọc được ODO từ pi_map ({e})"


def _tb(v):
    return sum(v) / len(v) if v else 0.0


def _lech(v):
    m = _tb(v)
    return (sum((a - m) ** 2 for a in v) / len(v)) ** 0.5 if v else 0.0


def tong_hop(khung):
    """[{ids, margin: [...], reproj: [...], pose: (x, y, th_độ) | None, sat, dark, mean}] -> số đo của một phép thử.
    Độ rung chỉ tính trên các khung thấy CÙNG bộ tag hay gặp nhất (đổi bộ tag tự nó đã làm pose nhảy)."""
    n = len(khung)
    if not n:
        raise ValueError("không có khung nào")
    margin = [m for k in khung for m in k["margin"]]
    nhom = {}
    for k in khung:
        if k["pose"] is not None:
            nhom.setdefault(tuple(sorted(k["ids"])), []).append(k["pose"])
    ps = max(nhom.values(), key=len) if nhom else []
    rung = len(ps) >= 3
    return {"so_tag": _tb([len(k["ids"]) for k in khung]), "margin": _tb(margin),
            "chieu_lai_px": _tb([r for k in khung for r in k["reproj"]]),
            "rung_mm": 1000 * (_lech([p[0] for p in ps]) ** 2 + _lech([p[1] for p in ps]) ** 2) ** 0.5 if rung else None,
            "rung_do": _lech([p[2] for p in ps]) if rung else None,
            "chay_pt": 100 * _tb([k["sat"] for k in khung]), "toi_pt": 100 * _tb([k["dark"] for k in khung]),
            "sang_tb": _tb([k["mean"] for k in khung]), "so_khung": n}


def diem(m):
    """Điểm của một phép thử. 1 tag = 1000 điểm, mọi phần còn lại gộp trong [-430, +300], nên thấy thêm một tag luôn
    thắng. Mục tiêu cháy < 5 %, tối < 5 %, sáng TB 120–180 (cùng ngưỡng với imgstd)."""
    if not m["so_tag"]:
        rung = lai = 100.0
    else:
        lai = min(100.0, 20 * m["chieu_lai_px"])
        rung = 30.0 if m["rung_mm"] is None else min(100.0, m["rung_mm"] + 20 * m["rung_do"])
    sang = max(0.0, 120 - m["sang_tb"], m["sang_tb"] - 180)
    return round(1000 * m["so_tag"] + min(300.0, m["margin"]) - lai - rung
                 - min(100.0, 5 * max(0.0, m["chay_pt"] - 5)) - min(100.0, 5 * max(0.0, m["toi_pt"] - 5))
                 - min(30.0, 0.3 * sang), 1)


def tran_phoi(phoi, tu_dong, fps):
    """Trần phơi sáng của lần dò: một chu kỳ khung. Bộ cũ phơi dài hơn mà camera vẫn đủ nhịp thì lấy chính giá trị đó –
    không bao giờ cao hơn nó, nên dò lặp lại không đẩy phơi sáng tăng dần."""
    if tu_dong or fps is None or fps < FPS_GIU * FPS_CAM:
        return TRAN_PHOI
    return max(TRAN_PHOI, phoi)


def xau_hon(m, truoc):
    """Lý do không được chọn số đo `m` thay cho bộ cũ `truoc` dù điểm cao hơn; "" = được."""
    if m.get("fps") and truoc.get("fps") and m["fps"] < FPS_GIU * min(FPS_CAM, truoc["fps"]):
        return f"nhịp khung giảm {truoc['fps']:.0f} → {m['fps']:.0f} khung/s"
    if m["so_tag"] - truoc["so_tag"] < CUNG_TAG and truoc["rung_mm"] is not None:
        if m["rung_mm"] is None:
            return "không đo được độ rung pose"
        if m["rung_mm"] > truoc["rung_mm"] + max(RUNG_THEM_MM, RUNG_THEM_TL * truoc["rung_mm"]):
            return f"độ rung pose tăng {truoc['rung_mm']:.1f} → {m['rung_mm']:.1f} mm"
    return ""


def nen_de_xuat(truoc, sau):
    """-> (có đề xuất, lý do không). Bộ cũ làm camera chậm mà bộ mới trả lại đủ nhịp, không mất tag: đề xuất dù điểm không hơn."""
    why = xau_hon(sau, truoc)
    if why:
        return False, why
    nhanh = (truoc.get("fps") or FPS_CAM) < FPS_GIU * FPS_CAM <= (sau.get("fps") or 0)
    if sau["diem"] > truoc["diem"] + CHENH_MIN or (nhanh and sau["so_tag"] >= truoc["so_tag"] - LECH_TAG):
        return True, ""
    return False, "điểm không hơn bộ cũ"


TEN_CTRL = dict(v4l2mon.PANEL)


def _gt(name, v):
    return {AE_TAY: "tay"}.get(v, "tự động") if name == AE else str(v)


def chu_bo(bo):
    """Bộ thông số -> "Phơi sáng 438, Gain 28, …"."""
    return ", ".join(f"{TEN_CTRL.get(n, n)} {_gt(n, bo[n])}" for n in (AE,) + THU if n in bo)


def chu_doi(cu, moi):
    """Các thông số khác nhau giữa hai bộ -> "Phơi sáng 438 → 333, Gain 28 → 32"; "" = không đổi gì."""
    return ", ".join(f"{TEN_CTRL.get(n, n)} {_gt(n, cu[n])} → {_gt(n, moi[n])}" for n in (AE,) + THU
                     if n in cu and n in moi and cu[n] != moi[n])


def chu_do(m):
    return f"{m['so_tag']:g} tag · margin {m['margin']:.0f}"


def bo_som(khung, tot):
    """Giá trị đang thử (các khung đã có) kém bộ tốt nhất `tot` thì khỏi đo tiếp. Chỉ LOẠI sớm: muốn được CHỌN vẫn phải
    đo đủ N_KHUNG."""
    n = len(khung)
    if n < 2:
        return False
    m = tong_hop(khung)
    lech = m["so_tag"] - tot["so_tag"]
    if lech <= -MAT_TAG:
        return True
    if n != N_THO or lech >= LECH_TAG:
        return False
    if m["rung_mm"] is None:                                  # quá ít khung để biết độ rung: chưa phạt
        m.update(rung_mm=tot["rung_mm"], rung_do=tot["rung_do"])
    return lech <= -LECH_TAG or diem(dict(m, so_tag=1)) <= diem(dict(tot, so_tag=1)) + CHENH_MIN


def ung_vien(name, c, v, vong, rong=False):
    """Các giá trị thử quanh `v` (gần trước, xa sau), trong khoảng + đúng bước của driver, không gồm `v`.
    Phơi sáng thử theo TỈ LỆ (`rong` = trước đó đang tự động, giá trị tay chưa biết đúng cỡ nên quét rộng)."""
    lo, hi, buoc = c["min"], c["max"], max(1, int(c.get("step") or 1))
    if name == "exposure_time_absolute":
        he = ((0.06, 0.125, 0.25, 0.5, 2.0) if rong else (0.5, 0.7, 1.4, 2.0)) if vong == 1 else (0.85, 1.18)
        tho = [v * h for h in he]
    else:
        r = hi - lo
        tho = [v + d * r for d in ((-0.25, -0.125, 0.125, 0.25) if vong == 1 else (-0.0625, 0.0625))]
    out = []
    for t in tho:
        k = round((t - lo) / buoc)
        if k == round((v - lo) / buoc):                       # khoảng hẹp (vd độ nét 0..6): ít nhất một bước
            k += 1 if t >= v else -1
        q = max(lo, min(lo + ((hi - lo) // buoc) * buoc, lo + k * buoc))
        if q != v and q not in out:
            out.append(int(q))
    return sorted(out, key=lambda q: (max(q, v) / max(1, min(q, v)) if name == "exposure_time_absolute" else abs(q - v), q))


# ------------------------------------------------------------------------------------------------- máy trạng thái
class TuChinh:
    """do_fn(n_khung, kiem, du) -> số đo `tong_hop`, kèm "gio_ms" nếu có (gọi kiem() giữa các khung; kiem ném Dung / BoQua
    thì để nó thoát ra; du(khung) đúng thì thôi không lấy thêm khung).
    kiem_fn() -> lý do không được chạy ("" = được). giu_fn(True/False): giữ / nhả nguồn ảnh."""

    def __init__(self, mon, do_fn, kiem_fn=lambda: "", giu_fn=lambda on: "", csv_dir=None, t_max=T_MAX_S,
                 gio=time.monotonic):
        self.mon, self.do_fn, self.kiem_fn, self.giu_fn = mon, do_fn, kiem_fn, giu_fn
        self.csv_dir, self.t_max, self.gio = csv_dir, t_max, gio
        self.khoa = threading.RLock()
        self.dung_co = threading.Event()
        self.luong = None
        self.t_kiem = 0.0
        self.st = {"trang_thai": "nghi", "tien_do": 0, "buoc": "", "loi": "", "bo_qua": False, "nguon": ""}
        self.kq = None
        self.nk = []                                           # nhật ký cho trang, cũ trước
        self.dang = {}                                         # bộ tốt nhất tới lúc này của lần dò đang chạy
        mon.dang_do = self.dang_do

    # ---------------------------------------------------------------- trạng thái
    def dang_do(self):
        return self.st["trang_thai"] == "dang_do"

    def xem(self):
        with self.khoa:
            return dict(self.st, kq=self.kq, nhat_ky=list(self.nk))

    def ghi_nk(self, chu, muc="tin"):
        """Một dòng Nhật ký của AGV Live (kèm log dịch vụ). `so` luôn tăng, kể cả sau khi dịch vụ khởi động lại."""
        with self.khoa:
            so = max(int(time.time() * 1000), self.nk[-1]["so"] + 1 if self.nk else 0)
            self.nk = (self.nk + [{"so": so, "gio": time.strftime("%H:%M:%S"), "muc": muc, "chu": "Tự chỉnh camera: " + chu}])[-SO_DONG_NK:]
        print(f"v4l2 tu chinh: {chu}", flush=True)

    def _dat(self, **kw):
        with self.khoa:
            self.st = dict(self.st, **kw)

    def _chan(self):
        if che_do.dang_dung() != che_do.AGENT:
            return 'phải ở chế độ "Agent tự chỉnh"'
        if self.dang_do():
            return "đang tự chỉnh"
        return self.kiem_fn()

    def xoa(self):
        with self.khoa:
            if not self.dang_do():
                self.kq = None
                self._dat(trang_thai="nghi", tien_do=0, buoc="", loi="", bo_qua=False)

    # ---------------------------------------------------------------- lệnh từ trang
    def bat(self, nguon="web"):
        """-> "" (đã bắt đầu) hoặc lý do từ chối."""
        with self.khoa:
            why = self._chan() or self.giu_fn(True)
            if why:
                return why
            self.dung_co.clear()
            self.kq = None
            self._dat(trang_thai="dang_do", tien_do=0, buoc="đo cấu hình đang nạp", loi="", bo_qua=False, nguon=nguon)
            self.luong = threading.Thread(target=self._chay, name="tu-chinh", daemon=True)
            self.luong.start()
        return ""

    def dung(self):
        self.dung_co.set()
        return "" if self.dang_do() else "không có lần tự chỉnh nào đang chạy"

    def ap_dung(self):
        """Ghi bộ đề xuất + một dòng nhật ký. -> (lỗi, tên file, [lệch])."""
        co = bool(self.kq and self.kq["tot_hon"] and not self.kq["da_ap_dung"])
        loi, ten, lech = self._ap_dung()
        if co:
            doi = chu_doi(self.kq["bo_cu"], self.kq["de_xuat"])
            self.ghi_nk(f"áp dụng LỖI: {'; '.join([loi] + lech)} · {doi}" if loi else f"đã áp dụng · {doi} · lưu {ten}",
                        "canh" if loi else "tin")
        return loi, ten, lech

    def _ap_dung(self):
        """Ghi bộ đề xuất, đọc lại, khớp hết mới lưu file. -> (lỗi, tên file, [lệch])."""
        with self.khoa:
            why = self._chan()
            if why:
                return why, None, []
            if not self.kq or not self.kq["tot_hon"]:
                return "không có đề xuất nào để áp dụng", None, []
            if self.kq["da_ap_dung"]:
                return "đề xuất này đã áp dụng", None, []
            try:
                with v4l2mon.WRITE_LOCK:
                    plan, skip = v4l2mon.plan_writes({n: {"value": v} for n, v in self.kq["de_xuat"].items()}, self.mon.read())
                    _r, sau, lech, _g = v4l2mon.apply_verified(self.mon.device, plan, self.mon.read, self.mon.set_fn)
            except (OSError, subprocess.SubprocessError) as e:
                return f"lỗi khi ghi camera: {e}", None, []
            lech = [f"{r['name']}: muốn {r['want']}, đọc {r['got']}" for r in lech]
            lech += [f"{q['name']}: {q['reason']}" for q in skip]
            self._cap_nhat(sau, {n: v for n, v in self.kq["de_xuat"].items() if (sau.get(n) or {}).get("value") != v})
            self.kq = dict(self.kq, da_ap_dung=True)         # có lệch vẫn đã ghi: "Quay lại bộ cũ" phải trả được
            if lech:
                return "camera LỆCH sau khi ghi, chưa lưu file", None, lech
            t, s = self.kq["truoc"]["diem"], self.kq["sau"]["diem"]
            try:
                ten, _d = self.mon.save(sau, v4l2mon.USER_REASON + " (tu chinh AprilTag)", duoi="_tu_chinh",
                                        note=f"Tự chỉnh AprilTag: điểm {t:g} -> {s:g}, {self.kq['so_thu']} phép thử")
            except OSError as e:
                return f"đã ghi camera nhưng không lưu được file: {e}", None, []
            self.kq = dict(self.kq, file=ten)
            return "", ten, []

    def quay_lai(self):
        """Trả bộ cũ + một dòng nhật ký. -> (lỗi, [lệch])."""
        kq = self.kq
        loi, lech = self._quay_lai()
        if kq:
            doi = chu_doi(kq["de_xuat"], kq["bo_cu"]) if kq["da_ap_dung"] else "camera vốn đang ở bộ cũ"
            self.ghi_nk(f"quay lại bộ cũ LỖI: {'; '.join([loi] + lech)}" if loi else f"đã quay lại bộ cũ · {doi or 'không đổi gì'}",
                        "canh" if loi else "tin")
        return loi, lech

    def _quay_lai(self):
        """Trả bộ cũ. Đã lưu file đề xuất thì lưu thêm bộ cũ thành file MỚI NHẤT, để lần khởi động sau không nạp lại
        bộ vừa bị bỏ (Agvtag tự nạp file mới nhất). -> (lỗi, [lệch])."""
        with self.khoa:
            why = self._chan()
            if why:
                return why, []
            if not self.kq:
                return "không có bộ cũ để quay lại", []
            try:
                lech = self._tra(self.kq["bo_cu"])
                if self.kq.get("file") and not lech:
                    self.mon.save(self.mon.read(), v4l2mon.USER_REASON + " (quay lai bo cu)", note="Quay lại bộ cũ sau tự chỉnh")
            except (OSError, subprocess.SubprocessError) as e:
                return f"lỗi khi ghi camera: {e}", []
            if lech:
                return "camera LỆCH sau khi trả bộ cũ", lech
            self.xoa()
            return "", []

    # ---------------------------------------------------------------- ghi camera
    def _cap_nhat(self, ctrls, lech):
        with self.mon.lock:
            self.mon.controls = ctrls
        self.mon.prev = None                                  # không báo banner "đã đổi" vì chính lần ghi này
        self.mon.lech = dict(lech)

    def _ghi(self, name, value):
        """Ghi + đọc lại một control. -> True nếu camera nhận đúng."""
        with v4l2mon.WRITE_LOCK:
            _r, sau, lech, _g = v4l2mon.apply_verified(self.mon.device, [{"name": name, "value": int(value)}],
                                                       self.mon.read, self.mon.set_fn)
        return not lech and (sau.get(name) or {}).get("value") == value

    def _tra(self, bo):
        """Trả bộ cũ. Bộ cũ ở phơi sáng tự động: ghi các control khác TRƯỚC, bật tự động SAU CÙNG (đang tự động thì
        driver không nhận giá trị phơi sáng). -> [mô tả lệch]"""
        lech = []
        with v4l2mon.WRITE_LOCK:
            for _lan in range(2):
                now = self.mon.read()
                con = {n: v for n, v in bo.items() if (now.get(n) or {}).get("value") != v}
                viec = [(n, con[n]) for n in THU if n in con]
                tu_dong = bo.get(AE, AE_TAY) != AE_TAY
                if tu_dong and "exposure_time_absolute" in con and (now.get(AE) or {}).get("value") != AE_TAY:
                    viec = [q for q in viec if q[0] != "exposure_time_absolute"]     # đang tự động: giá trị vô nghĩa
                if AE in con:
                    viec = viec + [(AE, bo[AE])] if tu_dong else [(AE, bo[AE])] + viec
                v4l2mon.apply_controls(self.mon.device, [{"name": n, "value": v} for n, v in viec], self.mon.set_fn)
                now = self.mon.read()
                sai = {n: v for n, v in bo.items() if (now.get(n) or {}).get("value") != v
                       and "inactive" not in str((now.get(n) or {}).get("flags") or "")}
                lech = [f"{n}: muốn {v}, đọc {(now.get(n) or {}).get('value')}" for n, v in sai.items()]
                if not lech:
                    break
        self._cap_nhat(now, sai)
        return lech

    # ---------------------------------------------------------------- dò
    def _kiem(self):
        if self.dung_co.is_set():
            raise Dung()
        now = self.gio()
        if now - self.t_kiem >= KIEM_S:
            self.t_kiem = now
            why = self.kiem_fn()
            if why:
                raise BoQua(why)

    def _chay(self):
        bo_cu, loi, bo_qua, kq, t0 = None, "", False, None, self.gio()
        self.dang = {}
        try:
            now = self.mon.read()
            bo_cu = {n: now[n]["value"] for n in (AE,) + THU if n in now and v4l2mon.is_writable(n)
                     and "read-only" not in str(now[n].get("flags") or "")}
            if "exposure_time_absolute" not in bo_cu or AE not in bo_cu:
                raise BoQua("camera không có control phơi sáng tay")
            che_do.nho_bo_cu(bo_cu)
            kq = self._do(bo_cu)
        except Dung:
            loi, bo_qua = "đã dừng theo yêu cầu, camera về bộ cũ", True
        except BoQua as e:
            loi, bo_qua = str(e), True
        except Exception as e:                                # noqa: BLE001 – luồng nền: báo lên trang, vẫn trả bộ cũ
            loi = f"{type(e).__name__}: {e}"
        if bo_cu:
            try:
                lech = self._tra(bo_cu)
                if not lech:
                    che_do.nho_bo_cu(None)
            except Exception as e:                            # noqa: BLE001
                lech = [f"{type(e).__name__}: {e}"]
            if lech:
                loi, bo_qua = (loi + "; " if loi else "") + "KHÔNG trả được bộ cũ: " + "; ".join(lech), False
        self.giu_fn(False)
        with self.khoa:
            self.kq = kq
            self._dat(trang_thai="loi" if loi else "xong", tien_do=100, buoc="", loi=loi, bo_qua=bo_qua)
        if loi:
            doi = chu_doi(bo_cu or {}, self.dang)
            self.ghi_nk(f"{loi} · {self.gio() - t0:.0f} s" + (f" · đang dò được: {doi}" if doi else ""), "tin" if bo_qua else "canh")
        else:
            doi = chu_doi(kq["bo_cu"], kq["de_xuat"]) or "như bộ cũ"
            self.ghi_nk(f"xong {kq['giay']} s, {kq['so_thu']} phép thử · điểm {kq['truoc']['diem']:g} → {kq['sau']['diem']:g} · "
                        + (f"đề xuất: {doi}" if kq["tot_hon"] else f"không đề xuất ({kq['ly_do_giu']}); bộ dò được: {doi}"))

    def _do(self, bo_cu):
        t0 = self.gio()
        nhat_ky = []
        ten_csv = None
        if self.csv_dir:
            thu_muc = os.path.join(self.csv_dir, time.strftime("%Y-%m-%d"))
            os.makedirs(thu_muc, exist_ok=True)
            ten_csv = os.path.join(thu_muc, "v4l2_tu_chinh_" + time.strftime("%H%M%S") + ".csv")
            with open(ten_csv, "w", newline="", encoding="utf-8") as fh:
                csv.writer(fh).writerow(COT + COT_THEM + tuple("ms_" + c for c in COT_GIO))

        def thu(vong, name, value, bo, tot=None, ghi_ms=None):
            self._kiem()
            som = []

            def du(khung):
                if tot is not None and bo_som(khung, tot):
                    som.append(1)
                return bool(som)
            m = self.do_fn(N_KHUNG, self._kiem, du)
            gio_ms = dict(m.pop("gio_ms", None) or {}, ghi=ghi_ms)
            d = diem(m)
            chon = not som and (tot is None or (d > tot["diem"] + CHENH_MIN and not xau_hon(m, truoc)))
            nhat_ky.append(d)
            if ten_csv:
                with open(ten_csv, "a", newline="", encoding="utf-8") as fh:
                    csv.writer(fh).writerow(
                        [time.strftime("%H:%M:%S"), len(nhat_ky), vong, name, value] + [bo.get(n, "") for n in THU]
                        + ["" if m[k] is None else round(m[k], 2) for k in COT[5 + len(THU):-2]] + [d, int(chon)]
                        + ["" if m.get(c) is None else round(m[c], 1) for c in COT_THEM]
                        + ["" if gio_ms.get(c) is None else round(gio_ms[c]) for c in COT_GIO])
            return dict({k: None if v is None else round(v, 2) for k, v in m.items()}, diem=d), chon

        truoc, _ = thu(0, "bo_cu", "", bo_cu)
        if truoc["so_tag"] < 0.5:
            raise BoQua("không thấy tag nào")
        self.ghi_nk(f"bắt đầu · {chu_bo(bo_cu)} · điểm {truoc['diem']:g} · {chu_do(truoc)}")
        dang = self.dang = {n: v for n, v in bo_cu.items() if n != AE}

        def ghi_doi(vong, name, cu, moi, a, b):
            self.ghi_nk(f"{f'vòng {vong}' if vong else 'chuẩn bị'} · {TEN_CTRL.get(name, name)} {_gt(name, cu)} → {_gt(name, moi)} · "
                        f"điểm {a['diem']:g} → {b['diem']:g} · {chu_do(b)}")
        tu_dong = bo_cu[AE] != AE_TAY
        tot = truoc
        if tu_dong:
            if not self._ghi(AE, AE_TAY):
                raise OSError("camera không chuyển được sang phơi sáng tay")
            dang["exposure_time_absolute"] = self.mon.read()["exposure_time_absolute"]["value"]
            tot = thu(0, AE, AE_TAY, dang)[0]
            ghi_doi(0, AE, bo_cu[AE], AE_TAY, truoc, tot)
        mo_ta = self.mon.read()
        phoi = "exposure_time_absolute"
        tran = max(mo_ta[phoi]["min"], tran_phoi(bo_cu[phoi], tu_dong, truoc.get("fps")))
        mo_ta[phoi] = dict(mo_ta[phoi], max=min(mo_ta[phoi]["max"], tran))
        if dang[phoi] > tran:                                  # bộ cũ đang làm camera chậm: dò từ trần trở xuống
            if not self._ghi(phoi, tran):
                raise OSError(f"camera không nhận {phoi} = {tran}")
            cu, dang[phoi], a = dang[phoi], tran, tot
            tot = thu(0, phoi, tran, dang)[0]
            ghi_doi(0, phoi, cu, tran, a, tot)
        nhan = TEN_CTRL
        cac = [n for n in THU if n in dang]
        tong, xong, het_gio = SO_VONG * len(cac), 0, False
        for vong in range(1, SO_VONG + 1):
            hon_vong = False
            for name in cac:
                goc = dang[name]
                camera = goc                                   # giá trị đang nằm trong camera
                kem = set()                                    # phía (True = lớn hơn `goc`) đã thấy kém rõ rệt
                for v in ung_vien(name, mo_ta[name], goc, vong, tu_dong):
                    het_gio = het_gio or self.gio() - t0 > self.t_max
                    if het_gio:
                        break
                    if (v > goc) in kem:
                        continue
                    self._dat(buoc=f"vòng {vong}/{SO_VONG}: {nhan.get(name, name)} = {v}",
                              tien_do=int(min(95, 100 * max(xong / tong, (self.gio() - t0) / (self.t_max + 10)))))
                    self._kiem()
                    camera, t_ghi = v, time.monotonic()
                    if not self._ghi(name, v):
                        continue                               # driver không nhận giá trị này: bỏ, thử giá trị khác
                    kq, hon = thu(vong, name, v, dict(dang, **{name: v}), tot, 1000 * (time.monotonic() - t_ghi))
                    if hon:
                        ghi_doi(vong, name, dang[name], v, tot, kq)
                        tot, dang[name], hon_vong = kq, v, True
                    elif kq["diem"] < tot["diem"] - KEM_RO:
                        kem.add(v > goc)
                if camera != dang[name] and not self._ghi(name, dang[name]):
                    raise OSError(f"camera không nhận {name} = {dang[name]}")
                xong += 1
            if not hon_vong:
                break                                          # cả vòng không giá trị nào hơn: dò tinh cũng vô ích
        self._dat(buoc="đo lại bộ tốt nhất", tien_do=97)
        sau, _ = thu(SO_VONG + 1, "de_xuat", "", dang)
        de_xuat = dict(dang, **{AE: AE_TAY})
        co, ly_do = nen_de_xuat(truoc, sau)
        return {"truoc": truoc, "sau": sau, "bo_cu": bo_cu, "de_xuat": de_xuat, "so_thu": len(nhat_ky),
                "tot_hon": co, "ly_do_giu": ly_do, "tran_phoi": tran, "het_gio": het_gio, "csv": ten_csv,
                "giay": round(self.gio() - t0), "luc": time.strftime("%Y-%m-%d %H:%M:%S"), "da_ap_dung": False, "file": None,
                "doi": [{"name": n, "ten": nhan.get(n, n), "cu": bo_cu[n], "moi": de_xuat[n]}
                        for n in (AE,) + THU if n in bo_cu and bo_cu[n] != de_xuat[n]]}


def tra_bo_do_dang(mon):
    """Agvtag vừa khởi động lại giữa lúc đang dò: trả bộ cũ còn nhớ trong file trạng thái. -> True nếu đã ghi."""
    bo = che_do.bo_cu_do_dang()
    if not isinstance(bo, dict):
        return False
    bo = {n: v for n, v in bo.items() if n in (AE,) + THU and isinstance(v, int)}
    try:
        lech = TuChinh(mon, None)._tra(bo)
    except (OSError, subprocess.SubprocessError) as e:
        lech = [str(e)]
    print("v4l2 tu chinh: tra bo cu cua lan do bi ngat" + (": LECH " + "; ".join(lech) if lech else ""), flush=True)
    if not lech:
        che_do.nho_bo_cu(None)
    return True
