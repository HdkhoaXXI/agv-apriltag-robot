# -*- coding: utf-8 -*-
"""Tự chỉnh camera V4L2 cho AprilTag (người dùng yêu cầu 2026-12-24).

Đo bộ đang nạp, đưa các control được dò về MẶC ĐỊNH CỦA DRIVER rồi dò lần lượt từng control từ đó (26/12/2026: kết quả không
phụ thuộc lần chỉnh trước); từ mặc định không tìm được tag thì dò từ bộ đang nạp, trừ khi chính bộ đó cũng không thấy tag
(27/12/2026: khi đó bỏ qua, báo `KHONG_TAG`). Hai cách dò (`CACH`):
- 2 giai đoạn: vòng kín độ sáng tới Y ≈ 150, rồi tỉ lệ vàng trên log2(phơi sáng) và thử một mức mỗi phía cho 4 control còn lại;
- 2 vòng: vòng 1 bước rộng tới hai đầu thang, vòng 2 bước nhỏ quanh giá trị tốt nhất, giá trị kém bị bỏ sau 2–4 khung.
Cuối cùng đo xen kẽ bộ dò được và bộ cũ, TRẢ camera về bộ cũ và đưa ra ĐỀ XUẤT. Chỉ ghi bộ đề xuất khi bấm "Áp dụng".

Chỉ chạy khi chế độ = Agent tự chỉnh, không có lượt chạy, xe đứng yên theo ODO. Các điều kiện xe được kiểm
lại trong lúc dò: hỏng là dừng và trả bộ cũ. Chỉ chạm `auto_exposure` + `THU`; không bao giờ độ phân giải / focus / zoom.
Module không tự mở camera / mạng: hàm đo và hàm kiểm điều kiện do app.py (hoặc test) đưa vào.
"""
import csv
import json
import math
import os
import subprocess
import threading
import time
import urllib.request

import che_do
import v4l2mon

THU = ("exposure_time_absolute", "gain", "brightness", "contrast", "gamma", "sharpness")
AE = "auto_exposure"
PHOI = "exposure_time_absolute"
AE_TAY = 1                    # mục "Manual Mode" của driver UVC
SO_VONG = 2
N_KHUNG = 10                  # số khung của một phép đo đủ (bộ cũ, giá trị được chọn, bộ đề xuất)
N_THO = 4                     # dò thô: sau ngần này khung mà chưa hơn thì bỏ, chỉ giá trị hứa hẹn mới đo đủ N_KHUNG
MAT_TAG = 0.9                 # ít tag hơn ngần này so với giá trị tốt nhất -> bỏ ngay từ khung thứ hai
LECH_TAG = 0.3                # khi mới có N_THO khung: chênh dưới ngần này coi như cùng số tag (một khung chập chờn)
KEM_RO = 30.0                 # kém ngần này điểm = kém rõ rệt: không thử giá trị xa hơn cùng phía
ON_DINH_S = 0.5               # sau khi ghi: bỏ khung nhận trước mốc này (ống camera + MJPEG còn khung cũ)
CHO_KHUNG_S = 15.0            # không có khung mới quá ngần này -> báo lỗi (camlive có thể vừa phải bật camera)
T_TONG_S = 180.0              # tổng thời gian tối đa của một lượt
T_MAX_S = 150.0               # hết giờ thì dừng dò, phần còn lại dành cho so xen kẽ + trả bộ cũ
SO_CAP = 2                    # so cuối: ngần này cặp (bộ dò được, bộ cũ) đo xen kẽ
CHO_AE_S = 1.5                # bộ cũ ở phơi sáng tự động: chờ thêm cho camera tự ổn định
CO_TAG = 0.5                  # số tag trung bình dưới ngần này = không thấy tag
SO_MUC_THO = 5                # quét thô: tối đa ngần này mức mỗi control
HAI_GIAI_DOAN, HAI_VONG = "2_giai_doan", "2_vong"
CACH = {HAI_GIAI_DOAN: "2 giai đoạn", HAI_VONG: "2 vòng"}
CACH_MAC_DINH = HAI_VONG      # so trên camera giả 26/12: 2 giai đoạn nhanh hơn nhưng điểm cuối thấp hơn, dễ sót tag hơn (README)
Y_DICH, Y_THAP, Y_CAO = 150.0, 135.0, 165.0                    # vòng kín độ sáng: đích và dải dừng
K_SANG, BUOC_SANG = 0.8, 6
GAIN_LOG2 = 3.0               # cả thang gain coi như ngần này nấc log2 độ sáng (đo 26/12: 24..40 trên 63 đổi 0,5 nấc)
VANG = (5 ** 0.5 - 1) / 2
RONG_VANG = 0.25              # tỉ lệ vàng: dừng khi khoảng log2(phơi sáng) hẹp hơn ngần này
COT_VONG = ("k", "E", "gain", "Y", "sai_so_log2", "vung", "so_tag", "diem", "t_s")
TU_MD = "Bắt đầu từ mặc định"
TU_CU = "mặc định không thấy tag, dò từ bộ đang nạp"
CU_MU = "bộ đang dùng không thấy tag, thử từ mặc định"
KHONG_TAG = "Không thấy tag ở mức sáng nào. Kiểm tra hướng xe, vật che, đèn phòng."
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
    Độ rung chỉ tính trên các khung thấy CÙNG bộ tag hay gặp nhất (đổi bộ tag tự nó đã làm pose nhảy).
    `sang_tag` (nếu có) = độ sáng TB vùng tag, chỉ dùng cho vòng kín độ sáng."""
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
    sang_tag = [k["sang_tag"] for k in khung if k.get("sang_tag") is not None]
    return {"so_tag": _tb([len(k["ids"]) for k in khung]), "margin": _tb(margin),
            "chieu_lai_px": _tb([r for k in khung for r in k["reproj"]]),
            "rung_mm": 1000 * (_lech([p[0] for p in ps]) ** 2 + _lech([p[1] for p in ps]) ** 2) ** 0.5 if rung else None,
            "rung_do": _lech([p[2] for p in ps]) if rung else None,
            "chay_pt": 100 * _tb([k["sat"] for k in khung]), "toi_pt": 100 * _tb([k["dark"] for k in khung]),
            "sang_tb": _tb([k["mean"] for k in khung]), "so_khung": n,
            "sang_tag": _tb(sang_tag) if sang_tag else None}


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


def cham_nhip(m):
    return (m.get("fps") or FPS_CAM) < FPS_GIU * FPS_CAM


def lai_nhip(truoc, sau):
    """`truoc` làm camera chậm mà `sau` trả lại đủ nhịp, không mất tag."""
    return cham_nhip(truoc) and FPS_GIU * FPS_CAM <= (sau.get("fps") or 0) and sau["so_tag"] >= truoc["so_tag"] - LECH_TAG


def nen_de_xuat(truoc, sau):
    """-> (có đề xuất, lý do không). Bộ cũ làm camera chậm mà bộ mới trả lại đủ nhịp, không mất tag: đề xuất dù điểm không hơn.
    Bộ cũ không thấy tag mà bộ mới thấy: luôn đề xuất."""
    if truoc["so_tag"] < CO_TAG <= sau["so_tag"]:
        return True, ""
    why = xau_hon(sau, truoc)
    if why:
        return False, why
    if sau["diem"] > truoc["diem"] + CHENH_MIN or lai_nhip(truoc, sau):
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
    return f"{m['so_tag']:g} tag · margin " + (f"{m['margin']:.0f}" if m["so_tag"] else "–")


def bo_trong(m):
    """Số đo cho bảng kết quả: không thấy tag thì các số tính từ tag là None (trang hiện "–"), không phải 0."""
    return m if m["so_tag"] else dict(m, margin=None, chieu_lai_px=None, rung_mm=None, rung_do=None)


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


def _khop(c, t):
    """Giá trị hợp lệ (đúng bước, trong khoảng) gần `t` nhất."""
    lo, buoc = c["min"], max(1, int(c.get("step") or 1))
    return int(lo + buoc * max(0, min((c["max"] - lo) // buoc, round((t - lo) / buoc))))


def ung_vien(name, c, v, vong):
    """Các giá trị thử quanh `v` (gần trước, xa sau), trong khoảng + đúng bước của driver, không gồm `v`.
    Vòng 1 đi hết thang về cả hai phía (1/8 thang mỗi bước; phơi sáng theo TỈ LỆ, căn 2 mỗi bước), vòng 2 = nửa bước đó."""
    lo, hi, buoc = c["min"], c["max"], max(1, int(c.get("step") or 1))
    ti_le = name == PHOI
    goc = max(1, v)
    tho = []
    for phia in (-1, 1):
        for k in range(1, 40) if vong == 1 else (0.5,):
            t = goc * 2 ** (phia * k / 2) if ti_le else v + phia * k * (hi - lo) / 8
            if round((t - lo) / buoc) == round((v - lo) / buoc):         # khoảng hẹp (vd độ nét 0..6): ít nhất một bước
                t = v + phia * buoc
            tho.append(t)
            if not max(lo, 1 if ti_le else lo) < t < hi:
                break
    out = {_khop(c, t) for t in tho} - {v}
    return sorted(out, key=lambda q: (max(q, goc) / max(1, min(q, goc)) if ti_le else abs(q - v), q))


def chia_buoc(d, dang, c_phoi, c_gain):
    """Đổi độ sáng `d` nấc log2 -> bộ mới. Tăng: phơi sáng tới trần rồi mới gain; giảm: gain xuống đáy rồi mới phơi sáng.
    `c_gain` None = không đụng gain."""
    moi = dict(dang)
    moc_gain = (c_gain["max"] - c_gain["min"]) / GAIN_LOG2 if c_gain else 0.0        # số đơn vị gain cho một nấc

    def phoi(d):
        e = max(1, moi[PHOI])
        moi[PHOI] = _khop(c_phoi, e * 2 ** d)
        return d - math.log2(max(1, moi[PHOI]) / e) if moi[PHOI] in (c_phoi["max"], c_phoi["min"]) else 0.0

    def gain(d):
        if not moc_gain:
            return d
        g = moi["gain"]
        moi["gain"] = _khop(c_gain, g + d * moc_gain)
        return d - (moi["gain"] - g) / moc_gain if moi["gain"] in (c_gain["max"], c_gain["min"]) else 0.0
    for viec in (phoi, gain) if d > 0 else (gain, phoi):
        if abs(d) > 1e-6:
            d = viec(d)
    return moi


def muc_tho(name, c, v):
    """Các mức quét thô khi không thấy tag, từ sáng xuống tối, bỏ mức sát `v` (đã đo rồi)."""
    if name == PHOI:
        ds = [_khop(c, c["max"] / 3 ** k) for k in range(SO_MUC_THO)]
        ds = [q for q in ds if max(q, v) > 1.2 * max(1, min(q, v))]
    else:
        r = c["max"] - c["min"]
        ds = [_khop(c, c["max"] - k * r / (SO_MUC_THO - 1)) for k in range(SO_MUC_THO)]
        ds = [q for q in ds if abs(q - v) > r / 16]
    return list(dict.fromkeys(ds))


def mac_dinh(mo_ta, ten, tran):
    """(giá trị mặc định của driver cho các control `ten`, [control driver không cho mặc định hợp lệ]). Phơi sáng ≤ `tran`."""
    md, thieu = {}, []
    for n in ten:
        v = mo_ta[n].get("default")
        if not isinstance(v, int) or v4l2mon.invalid_value(mo_ta[n], v):
            thieu.append(n)
        else:
            md[n] = min(v, tran) if n == PHOI else v
    return md, thieu


def gop(ds):
    """Trung bình các lần đo của cùng một bộ (bỏ ô không đo được), chấm điểm lại."""
    m = {}
    for k in ds[0]:
        v = [d[k] for d in ds if d.get(k) is not None]
        m[k] = round(_tb(v), 2) if v else None
    m["so_khung"] = sum(d["so_khung"] for d in ds)
    m["diem"] = diem(m)
    return m


def cham(name, c, v, tran):
    """Ghi chú khi giá trị nằm ở đầu / cuối thang; "" = không."""
    if v is None:
        return ""
    if v == c["min"]:
        return "đầu thang"
    if name == PHOI and v == tran:
        return "trần dò"
    return "cuối thang" if v == _khop(c, c["max"]) else ""


# ------------------------------------------------------------------------------------------------- máy trạng thái
class TuChinh:
    """do_fn(n_khung, kiem, du) -> số đo `tong_hop`, kèm "gio_ms" nếu có (gọi kiem() giữa các khung; kiem ném Dung / BoQua
    thì để nó thoát ra; du(khung) đúng thì thôi không lấy thêm khung).
    kiem_fn() -> lý do không được chạy ("" = được). giu_fn(True/False): giữ / nhả nguồn ảnh."""

    def __init__(self, mon, do_fn, kiem_fn=lambda: "", giu_fn=lambda on: "", csv_dir=None, t_max=T_MAX_S,
                 gio=time.monotonic):
        self.mon, self.do_fn, self.kiem_fn, self.giu_fn = mon, do_fn, kiem_fn, giu_fn
        self.csv_dir, self.t_max, self.gio = csv_dir, t_max, gio
        self.cach = CACH_MAC_DINH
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
    def bat(self, nguon="web", cach=None):
        """`cach` None = cách mặc định. -> "" (đã bắt đầu) hoặc lý do từ chối."""
        cach = cach or CACH_MAC_DINH
        with self.khoa:
            why = "cách dò không hợp lệ" if cach not in CACH else self._chan() or self.giu_fn(True)
            if why:
                return why
            self.cach = cach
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
                if tu_dong and PHOI in con and (now.get(AE) or {}).get("value") != AE_TAY:
                    viec = [q for q in viec if q[0] != PHOI]     # đang tự động: giá trị vô nghĩa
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
            if PHOI not in bo_cu or AE not in bo_cu:
                raise BoQua("camera không có control phơi sáng tay")
            che_do.nho_bo_cu(bo_cu)
            kq = _Luot(self, bo_cu).chay()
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


class _Luot:
    """Một lượt dò: đo bộ cũ, về mặc định, tìm (`CACH`), so xen kẽ. Không tự trả bộ cũ: `TuChinh._chay` luôn làm việc đó."""

    def __init__(self, tc, bo_cu):
        self.tc, self.bo_cu, self.t0 = tc, bo_cu, tc.gio()
        self.thu_cu = {n: v for n, v in bo_cu.items() if n != AE}
        self.moc = {}                                          # số đo lúc bắt đầu dò: mốc của độ rung và nhịp khung
        self.so_thu, self.qua_gio, self.ghi_chu, self.dau = 0, False, [], TU_MD
        self.csv, self.csv_vong = None, None
        if tc.csv_dir:
            thu_muc = os.path.join(tc.csv_dir, time.strftime("%Y-%m-%d"))
            os.makedirs(thu_muc, exist_ok=True)
            self.csv = os.path.join(thu_muc, "v4l2_tu_chinh_" + time.strftime("%H%M%S") + ".csv")
            self._dong(self.csv, COT + COT_THEM + tuple("ms_" + c for c in COT_GIO), "w")

    @staticmethod
    def _dong(tep, hang, mode="a"):
        with open(tep, mode, newline="", encoding="utf-8") as fh:
            csv.writer(fh).writerow(hang)

    # ---------------------------------------------------------------- viec nho
    def thu(self, vong, name, value, bo, tot=None, ghi_ms=None, n=None):
        """Một phép đo với bộ `bo` đang nằm trong camera. -> (số đo, có hơn `tot` không; không có `tot`: có thấy tag không)"""
        self.tc._kiem()
        som = []

        def du(khung):
            if tot is not None and not cham_nhip(tot) and bo_som(khung, tot):
                som.append(1)
            return bool(som)
        m = self.tc.do_fn(n or N_KHUNG, self.tc._kiem, du)
        gio_ms = dict(m.pop("gio_ms", None) or {}, ghi=ghi_ms)
        d = diem(m)
        chon = m["so_tag"] >= CO_TAG if tot is None else not som and self.hon(tot, dict(m, diem=d))
        self.so_thu += 1
        if self.csv:
            self._dong(self.csv, [time.strftime("%H:%M:%S"), self.so_thu, vong, name, value] + [bo.get(n, "") for n in THU]
                       + ["" if m[k] is None else round(m[k], 2) for k in COT[5 + len(THU):-2]] + [d, int(chon)]
                       + ["" if m.get(c) is None else round(m[c], 1) for c in COT_THEM]
                       + ["" if gio_ms.get(c) is None else round(gio_ms[c]) for c in COT_GIO])
        return dict({k: None if v is None else round(v, 2) for k, v in m.items()}, diem=d), chon

    def hon(self, tot, m):
        return (m["diem"] > tot["diem"] + CHENH_MIN or lai_nhip(tot, m)) and not xau_hon(m, self.moc)

    def ghi_thu(self, vong, name, v, dang, tot=None, n=None):
        """Ghi một control rồi đo. -> None nếu camera không nhận, không thì như `thu`."""
        self.tc._kiem()
        t = time.monotonic()
        if not self.tc._ghi(name, v):
            return None
        return self.thu(vong, name, v, dict(dang, **{name: v}), tot, 1000 * (time.monotonic() - t), n)

    def ghi_chac(self, name, v):
        if not self.tc._ghi(name, v):
            raise OSError(f"camera không nhận {name} = {v}")

    def het_gio(self):
        self.qua_gio = self.qua_gio or self.tc.gio() - self.t0 > self.tc.t_max
        return self.qua_gio

    def buoc(self, chu, phan=0.0):
        self.tc._dat(buoc=f"{self.dau} · {chu}" if chu else self.dau,
                     tien_do=int(min(95, 100 * max(phan, (self.tc.gio() - self.t0) / (self.tc.t_max + 10)))))

    def ghi_doi(self, viec, name, cu, moi, a, b):
        self.tc.ghi_nk(f"{viec} · {TEN_CTRL.get(name, name)} {_gt(name, cu)} → {_gt(name, moi)} · "
                       f"điểm {a['diem']:g} → {b['diem']:g} · {chu_do(b)}")

    def nap(self, bo):
        """Phơi sáng tay + các giá trị của `bo` -> giá trị camera thật sự nhận."""
        tc = self.tc
        tc._kiem()
        if tc.mon.read()[AE]["value"] != AE_TAY and not tc._ghi(AE, AE_TAY):
            raise OSError("camera không chuyển được sang phơi sáng tay")
        now = tc.mon.read()
        for n in THU:
            if n in bo and now[n]["value"] != bo[n]:
                tc._ghi(n, bo[n])
        now = tc.mon.read()
        return {n: now[n]["value"] for n in THU if n in bo}

    def dat_tran(self, tran):
        c = self.c_goc[PHOI]
        self.tran = max(c["min"], min(c["max"], tran))
        self.mo_ta = dict(self.c_goc, **{PHOI: dict(c, max=self.tran)})

    # ---------------------------------------------------------------- tìm chỗ xuất phát
    def vong_sang(self, dang, tot):
        """Vòng kín độ sáng trên log2: phơi sáng tới trần rồi mới tăng gain, giảm thì hạ gain trước. Trạng thái là giá trị đã
        kẹp nên không cộng dồn khi chạm giới hạn. -> (bộ, số đo) của bước THẤY TAG gần 150 nhất, None nếu chưa bước nào thấy."""
        if self.csv:
            self.csv_vong = self.csv.replace("v4l2_tu_chinh_", "v4l2_vong_sang_")
            if not os.path.exists(self.csv_vong):
                self._dong(self.csv_vong, COT_VONG, "w")
        dang, gain, tot_nhat = dict(dang), self.mo_ta["gain"] if "gain" in dang else None, None
        for k in range(BUOC_SANG + 1):
            y, vung = (tot["sang_tag"], "tag") if tot["so_tag"] >= CO_TAG and tot.get("sang_tag") else (tot["sang_tb"], "ảnh")
            sai = math.log2(Y_DICH / max(1.0, y))
            if self.csv_vong:
                self._dong(self.csv_vong, [k, dang[PHOI], dang.get("gain", ""), round(y, 1), round(sai, 3), vung,
                                           round(tot["so_tag"], 2), tot["diem"], round(self.tc.gio() - self.t0, 2)])
            if tot["so_tag"] >= CO_TAG and (tot_nhat is None or abs(sai) < tot_nhat[0]):
                tot_nhat = abs(sai), dict(dang), tot
            if Y_THAP <= y <= Y_CAO or k == BUOC_SANG or self.het_gio():
                break
            moi = chia_buoc(K_SANG * sai, dang, self.mo_ta[PHOI], gain)
            if moi == dang:
                break                                          # chạm giới hạn: không còn gì để chỉnh
            self.buoc(f"chỉnh độ sáng {k + 1}/{BUOC_SANG}: Y = {y:.0f}, Phơi sáng = {moi[PHOI]}, Gain = {moi.get('gain', '–')}")
            self.tc._kiem()
            for n in ("gain", PHOI):
                if n in moi and moi[n] != dang[n]:
                    self.ghi_chac(n, moi[n])
            dang = moi
            tot = self.thu(0, "vong_sang", k + 1, dang, n=N_THO)[0]
        if tot_nhat is None:
            return None
        for n, v in tot_nhat[1].items():
            if dang[n] != v:
                self.ghi_chac(n, v)
        _sai, dang, tot = tot_nhat
        self.tc.ghi_nk(f"chỉnh độ sáng {k} bước · Phơi sáng {dang[PHOI]}, Gain {dang.get('gain', '–')} · {chu_do(tot)}")
        return dang, tot

    def quet_tho(self, dang, tot):
        """Cách 2 vòng: thử vài mức phơi sáng, rồi gain (ở mức phơi cho ảnh sáng vừa nhất). -> (bộ, số đo) | None"""
        dang = dict(dang)
        for name in (PHOI, "gain"):
            if name not in dang:
                continue
            camera, vua = dang[name], (abs(tot["sang_tb"] - Y_DICH), dang[name])
            for v in muc_tho(name, self.mo_ta[name], dang[name]):
                if self.het_gio():
                    return None
                self.buoc(f"không thấy tag, quét thô: {TEN_CTRL.get(name, name)} = {v}")
                camera, kq = v, self.ghi_thu(0, name, v, dang)
                if kq is None:
                    continue
                if kq[1]:
                    self.ghi_doi("quét thô", name, dang[name], v, tot, kq[0])
                    return dict(dang, **{name: v}), kq[0]
                vua = min(vua, (abs(kq[0]["sang_tb"] - Y_DICH), v))
            dang[name] = vua[1]
            if camera != vua[1]:
                self.ghi_chac(name, vua[1])
        return None

    # ---------------------------------------------------------------- cách 1: dò lần lượt từng control, 2 vòng
    def hai_vong(self, dang, tot):
        cac = [n for n in THU if n in dang]
        tong, xong = SO_VONG * len(cac), 0
        for vong in range(1, SO_VONG + 1):
            hon_vong = False
            for name in cac:
                goc = dang[name]
                camera = goc                                   # giá trị đang nằm trong camera
                kem = set()                                    # phía (True = lớn hơn `goc`) đã thấy kém rõ rệt
                for v in ung_vien(name, self.mo_ta[name], goc, vong):
                    if self.het_gio():
                        break
                    if (v > goc) in kem:
                        continue
                    self.buoc(f"vòng {vong}/{SO_VONG}: {TEN_CTRL.get(name, name)} = {v}", xong / tong)
                    camera, kq = v, self.ghi_thu(vong, name, v, dang, tot)
                    if kq is None:
                        continue                               # driver không nhận giá trị này: bỏ, thử giá trị khác
                    m, hon = kq
                    if hon:
                        self.ghi_doi(f"vòng {vong}", name, dang[name], v, tot, m)
                        tot, dang[name], hon_vong = m, v, True
                    elif tot["so_tag"] >= CO_TAG and m["diem"] < tot["diem"] - KEM_RO:
                        kem.add(v > goc)
                if camera != dang[name]:
                    self.ghi_chac(name, dang[name])
                xong += 1
            if not hon_vong:
                break                                          # cả vòng không giá trị nào hơn: dò tinh cũng vô ích

    # ---------------------------------------------------------------- cách 2: tỉ lệ vàng trên phơi sáng, rồi mỗi control một mức
    def ti_le_vang(self, dang, tot):
        """Tối đa điểm trên log2(phơi sáng) trong ±1 quanh giá trị đang có. -> số đo của giá trị được chọn (đã ghi)"""
        c, goc = self.mo_ta[PHOI], dang[PHOI]
        da_do = {goc: tot}

        def f(x):
            e = _khop(c, 2 ** x)
            if e not in da_do and not self.het_gio():
                self.buoc(f"tỉ lệ vàng: Phơi sáng = {e}", 0.4)
                kq = self.ghi_thu(1, PHOI, e, dang)
                da_do[e] = kq[0] if kq else dict(tot, diem=-1e9)
            return da_do[e]["diem"] if e in da_do else -1e9
        x = math.log2(max(1, goc))
        a, b = max(math.log2(max(1, c["min"])), x - 1), min(math.log2(c["max"]), x + 1)
        x1, x2 = b - VANG * (b - a), a + VANG * (b - a)
        f1, f2 = f(x1), f(x2)
        while b - a >= RONG_VANG and not self.het_gio():
            if f1 >= f2 - CHENH_MIN:                           # coi như bằng nhau: giữ phía phơi sáng ngắn
                b, x2, f2 = x2, x1, f1
                x1 = b - VANG * (b - a)
                f1 = f(x1)
            else:
                a, x1, f1 = x1, x2, f2
                x2 = a + VANG * (b - a)
                f2 = f(x2)
        duoc = {e: m for e, m in da_do.items() if e == goc or not xau_hon(m, self.moc)}
        nguong = max(m["diem"] for m in duoc.values()) - CHENH_MIN
        e = min(e for e, m in duoc.items() if m["diem"] >= nguong)
        self.ghi_chac(PHOI, e)
        if e != goc:
            self.ghi_doi("tỉ lệ vàng", PHOI, goc, e, tot, da_do[e])
        dang[PHOI] = e
        return da_do[e]

    def hai_giai_doan(self, dang, tot):
        tot = self.ti_le_vang(dang, tot)
        cac = [n for n in THU if n in dang and n not in (PHOI, "gain")]
        for i, name in enumerate(cac):
            goc = camera = dang[name]
            for phia in (-1, 1):
                c = self.mo_ta[name]
                v = _khop(c, goc + phia * max(c.get("step") or 1, (c["max"] - c["min"]) / 8))
                if v == goc or self.het_gio():
                    continue
                self.buoc(f"thử {TEN_CTRL.get(name, name)} = {v}", 0.6 + 0.3 * i / len(cac))
                camera, kq = v, self.ghi_thu(2, name, v, dang, tot)
                if kq is None or not kq[1]:
                    continue
                lai, hon = self.thu(2, name, v, dict(dang, **{name: v}), tot)       # đo lại vẫn hơn mới đổi
                if hon:
                    m = gop([kq[0], lai])
                    self.ghi_doi("thử một mức", name, dang[name], v, tot, m)
                    tot, dang[name] = m, v
            if camera != dang[name]:
                self.ghi_chac(name, dang[name])

    # ---------------------------------------------------------------- cả lượt
    def chay(self):
        tc, bo_cu, thu_cu = self.tc, self.bo_cu, self.thu_cu
        truoc, cu_thay = self.thu(0, "bo_cu", "", bo_cu)
        tc.ghi_nk(f"đang dùng · {chu_bo(bo_cu)} · điểm {truoc['diem']:g} · {chu_do(truoc)}")
        if not cu_thay:
            tc.ghi_nk(CU_MU, "canh")
        self.c_goc = tc.mon.read()
        self.dat_tran(TRAN_PHOI)
        md, thieu = mac_dinh(self.c_goc, list(thu_cu), self.tran)
        if thieu:
            self._luu_y("driver không có mặc định, giữ nguyên: " + ", ".join(TEN_CTRL.get(n, n) for n in thieu))
        self.buoc("")
        dang = self.nap(dict(dict(thu_cu, **{PHOI: min(thu_cu[PHOI], self.tran)}), **md))
        tu_choi = [n for n in md if dang[n] != md[n]]
        if tu_choi:
            self._luu_y("camera không nhận mặc định: " + ", ".join(TEN_CTRL.get(n, n) for n in tu_choi))
        bo_md = dict(dang)
        mac, thay = self.thu(0, "mac_dinh", "", dang)
        tc.ghi_nk(f"{TU_MD} · {chu_bo(dang)} · điểm {mac['diem']:g} · {chu_do(mac)}")
        hai_vong = tc.cach == HAI_VONG
        if not hai_vong:
            dau = self.vong_sang(dang, mac)
        else:
            dau = (dang, mac) if thay else self.quet_tho(dang, mac)
        if dau is None and not cu_thay:                        # bộ cũ cũng không có tag: không có gì để quay về mà dò
            if not hai_vong and not self.het_gio():            # vòng độ sáng chỉ đi một đường: quét thô nốt rồi mới bỏ cuộc
                dau = self.quet_tho(self.nap(bo_md), mac)
            if dau is None:
                raise BoQua("hết giờ mà chưa thấy tag" if self.qua_gio else KHONG_TAG)
        if dau is None:
            self.dau = TU_CU
            self._luu_y(TU_CU)
            tu_dong = bo_cu[AE] != AE_TAY
            self.dat_tran(tran_phoi(bo_cu[PHOI], tu_dong, truoc.get("fps")))
            dang = self.nap(dict(thu_cu, **{PHOI: min(thu_cu[PHOI], self.tran)}))
            dau = dang, truoc
            if dict(dang, **{AE: AE_TAY}) != bo_cu:
                m, thay = self.thu(0, "tu_bo_cu", "", dang)
                dau = (not thay and not hai_vong and self.vong_sang(dang, m)) or (dang, m)
        dang, tot = dict(dau[0]), dau[1]
        if tot["so_khung"] < N_KHUNG:                          # vòng độ sáng chỉ đo ít khung: đo đủ trước khi chấm điểm
            self.buoc("đo điểm xuất phát")
            dang = self.nap(dang)
            tot = self.thu(0, "xuat_phat", "", dang)[0]
        tc.dang = dang
        self.moc.update(tot, fps=max((m["fps"] for m in ((truoc, tot) if cu_thay else (tot,)) if m.get("fps")), default=None))
        (self.hai_vong if hai_vong else self.hai_giai_doan)(dang, tot)
        de_xuat = dict(dang, **{AE: AE_TAY})
        truoc, sau = self.so_cuoi(de_xuat)
        if de_xuat == bo_cu:
            co, ly_do = False, "bộ dò được trùng bộ đang dùng"
        else:
            co, ly_do = nen_de_xuat(truoc, sau)
        bang = [{"name": n, "ten": TEN_CTRL.get(n, n), "cu": bo_cu[n], "mac_dinh": None if n in thieu else bo_md[n], "moi": dang[n]}
                for n in THU if n in dang]
        for d in bang:
            d["cham"] = {k: cham(d["name"], self.c_goc[d["name"]], d[k], self.tran) for k in ("cu", "mac_dinh", "moi")}
        return {"truoc": bo_trong(truoc), "mac_dinh": bo_trong(mac), "sau": bo_trong(sau), "bo_cu": bo_cu, "de_xuat": de_xuat, "so_thu": self.so_thu,
                "tot_hon": co, "ly_do_giu": ly_do, "tran_phoi": self.tran, "het_gio": self.qua_gio, "csv": self.csv,
                "csv_vong": self.csv_vong, "cach": tc.cach, "tu_mac_dinh": self.dau == TU_MD, "ghi_chu": "; ".join(self.ghi_chu),
                "bang": bang, "giay": round(tc.gio() - self.t0), "luc": time.strftime("%Y-%m-%d %H:%M:%S"),
                "da_ap_dung": False, "file": None,
                "doi": [{"name": n, "ten": TEN_CTRL.get(n, n), "cu": bo_cu[n], "moi": de_xuat[n]}
                        for n in (AE,) + THU if n in bo_cu and bo_cu[n] != de_xuat[n]]}

    def _luu_y(self, chu):
        self.ghi_chu.append(chu)
        self.tc.ghi_nk(chu, "canh")

    def so_cuoi(self, de_xuat):
        """Đo xen kẽ bộ dò được và bộ cũ -> (bộ cũ, bộ dò được). Bộ cũ đo sau cùng nên camera đã nằm sẵn ở bộ cũ."""
        tc, do_moi, do_cu = self.tc, [], []
        for cap in range(SO_CAP):
            if cap and tc.gio() - self.t0 > T_TONG_S - 15:
                break
            tc._dat(buoc=f"so bộ dò được với bộ đang dùng, lần {cap + 1}/{SO_CAP}", tien_do=96 + cap)
            for ten, bo, ds in (("de_xuat", de_xuat, do_moi), ("bo_cu", self.bo_cu, do_cu)):
                tc._kiem()
                lech = tc._tra(bo)
                if lech:
                    raise OSError("camera LỆCH khi đo so sánh: " + "; ".join(lech))
                han = time.monotonic() + (CHO_AE_S if bo[AE] != AE_TAY else 0)
                while time.monotonic() < han:
                    tc._kiem()
                    time.sleep(0.05)
                ds.append(self.thu(SO_VONG + 1, ten, "", bo)[0])
        truoc, sau = gop(do_cu), gop(do_moi)
        if max(sau["so_tag"], truoc["so_tag"]) < CO_TAG:
            raise BoQua("mất tag khi so với bộ cũ")
        return truoc, sau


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
