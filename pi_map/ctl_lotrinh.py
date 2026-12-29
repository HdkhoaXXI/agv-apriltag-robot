# -*- coding: utf-8 -*-
"""LỘ TRÌNH nhiều điểm (người dùng duyệt 2026-12-03 10:50): bấm "Chạy lộ trình" MỘT lần, pi_map gửi
``GOTO`` từng chặng. Module KHÔNG chạm socket: mọi lệnh đi qua ``watch.execute()`` → ``esp_ctl``.

Chặng kế CHỈ gửi khi, sau ``GOTO`` của chặng này, đã nhận ``$EVT,PATH_DONE`` (đúng quanh đích) rồi ``$STA``
báo ``DONE``. Firmware tới đích thì đứng ở ``DONE``, KHÔNG tự về ``IDLE``; ``IDLE`` chỉ do ``STOP`` → huỷ.

Tạm dừng: ``$STA`` = ``PAUSE`` (người dùng bấm ``GO`` thì chạy tiếp). Huỷ, không tự chạy lại: ``STOP``
(web, hoặc thấy ``IDLE``), NAK của ``GOTO``/``GO``/``STOP``, ``GOTO`` không được ACK, mất nhịp
sống > 3 s, "Huỷ lộ trình", ESP khởi động lại / ``FAULT``, ``DONE`` mà không thấy ``PATH_DONE``.
NAK của ``POSE`` (định vị gửi) và NAK của ``PAUSE`` (xe đã dừng sẵn) KHÔNG tính.

Danh sách điểm đích cũng ở đây (mọi trình duyệt thấy chung), ghi ra đĩa qua hàm app đưa vào. Nạp lại
sau khi pi_map khởi động KHÔNG BAO GIỜ chạy tiếp lộ trình.

"Huỷ lộ trình" (duyệt 2026-12-03): xe đang chạy (hoặc không chắc) thì gửi ``PAUSE`` TRƯỚC rồi mới huỷ.
Bản 1.4.0: ESP trả NAK cho ``PAUSE`` đó thì KHÔNG huỷ (lộ trình còn chạy), trang phải báo lỗi.

CHẠY LẶP: ``so_vong`` ≥ 2 (bản 1.4.1 bỏ giới hạn trên) hoặc ``LIEN_TUC`` = 0 (lặp liên tục, người dùng
duyệt 2026-12-03), mốc cuối trùng mốc đầu. Mọi điều kiện huỷ / dừng ở trên áp y như nhau. Vòng 2 trở đi
bắt đầu từ mốc thứ hai (xe đang đứng ở mốc đầu). Giữa hai vòng nghỉ ``ROUND_REST_S`` để firmware kịp
xét pin 3S (chỉ xét khi đứng yên ≥ 2 s); đã thấy cờ pin yếu trong ``$STA`` thì dừng, không chạy vòng kế.

MỐC = dict ``{"i": …, "j": …}`` (trên dây, trong bộ nhớ và trên đĩa), thêm ``"xoay"`` khi khác 0.

XOAY TẠI MỐC (bản 1.5.0, người dùng duyệt 2026-12-03): ``xoay`` = góc quay THÊM, độ nguyên −180…180,
+ = ngược chiều kim đồng hồ, so với hướng xe lúc tới mốc. Tới mốc (PATH_DONE + DONE) mà ``xoay`` ≠ 0 thì
gửi ``TURN``, chờ ``$EVT,TURN_DONE`` + ``DONE`` rồi mới sang chặng kế. ``TURN`` bị NAK / không được ACK /
quá ``TURN_TIMEOUT_S`` / firmware PAUSE vì ``TIMEOUT`` → huỷ. Tạm dừng và ``GO`` giữa lúc quay như một chặng.

TRÁNH CHƯỚNG NGẠI (bản 1.6.0, người dùng duyệt 2026-12-03; ``lap_duong.py``): bản đồ có hình thì mỗi mốc được đi
bằng các ``GOTO`` con qua điểm rẽ (cùng hàng / cột), lập lại từ vị trí thật trước MỖI ``GOTO`` (sửa hình có hiệu
lực từ chặng con kế tiếp). ``Xoay`` chỉ làm ở mốc thật. "Đi ngay" thành lộ trình một mốc (``ngay``), không đụng
danh sách đã lưu. ``GO`` khi xe lệch đoạn đang đi > ``LECH_DOAN_MM`` → từ chối, huỷ lộ trình. Không có hình thì
hành vi y như 1.5.x. Không đọc được chướng ngại / cấu hình → KHÔNG chạy.

CHỜ Ở MỐC / ĐIỂM RẼ (bản 1.7.0, ``cho_on_dinh.json``): sau ``DONE`` (tới nơi, hoặc quay xong) chờ xe ĐỨNG YÊN
ỔN ĐỊNH (``$ODO`` v, w trong ngưỡng liên tục ``t_on_ms``), rồi chờ ``$EVT,POSE_FIX`` SET / BLEND phát sinh SAU
lúc đó, tối đa ``t_max_ms``. Có → đi tiếp; hết giờ → đi tiếp, ghi ``NOFIX``. Xe nhúc nhích → đếm lại từ đầu.
Trong lúc chờ: ``PAUSE`` → huỷ (xe đang đứng, không được tự chạy tiếp); mọi điều kiện huỷ khác giữ nguyên.
Giữa hai vòng vẫn đứng tối thiểu ``ROUND_REST_S`` kể từ lúc tới (pin 3S), tính CHUNG với lúc chờ này.

QUÉT TAG KHI DỪNG (bản 2.1.0, người dùng duyệt 2026-12-17; công tắc ``quet_tag``, phạm vi ``quet_tag_r_m``): lần chờ ở trên hết giờ mà chưa có
POSE, và có tag cách tâm xe ≤ 1 m, thì xét từng tag từ GẦN đến XA: quay tới đó mà tag không lọt khung → bỏ; tag đã
trong khung → không quay (vừa chờ xong ở hướng này); còn lại gửi ``TURN`` (camera cố định: quay XE), chờ ``TURN_DONE``
+ ``DONE`` rồi chờ POSE như trên. Có POSE → thôi quét; hết tag → ``NOFIX``, đi tiếp. KHÔNG quay về hướng cũ.
ESP trả NAK ``WALL`` → bỏ tag đó, lộ trình chạy tiếp (khác ô "Xoay"); NAK khác / quá hạn / PAUSE như ``TURN`` của
"Xoay". Mốc có "Xoay": quét SAU khi đã xoay (góc Xoay vẫn tính theo hướng lúc tới). ``t_max_ms`` = 0 thì không quét.

XOAY NGAY (nút "Xoay" ở danh sách mốc, người dùng yêu cầu 2026-12-28, ``xoay_ngay``): một lượt chạy chỉ có MỘT ``TURN``
(``ngay`` + ``quay`` = góc, ``diem`` rỗng: không mốc, không CSV, không đụng danh sách và tiến độ đã lưu). Mọi điều kiện
tạm dừng / huỷ như ``TURN`` của lộ trình; quay xong là hết lượt, không chờ POSE, không quét tag.

Nút "Xoay tại chỗ" (29/12/2026, thử nghiệm) dùng chung lượt này, thêm cờ ``tay``: khung là ``TURN,<mrad>,TAY``, ESP cho quay khi cách
biên ≥ 200 mm. Điều kiện vị trí (biên, vật cản trên bản đồ, firmware có hiểu không) ở ``xoay_tay.py``.

TỰ NÉ (Pi 2.8.0, người dùng duyệt 2026-12-24; mặc định TẮT): PAUSE vì ToF giữa một chặng → xem ``tu_ne.py``.
"""
from __future__ import annotations

import logging
import math
import threading
import time

import cho_pose
import ctl_watch
import lap_duong
from lap_duong import tuong_phong
import td_luu
import tu_ne
import vat_tu_dong
import mo_phong
import xuat_phong

MAX_POINTS = 26
V_XE_MAX_MD = tuong_phong.hang_so_fw("V_XE_MAX_MM_S")     # trần tốc độ khi chưa nghe xe báo `vmax`
POSE_MOI_S = 2.0           # $ODO cũ hơn thì không lập đường / không cho GO
VET_MIN_MM = 10            # "Lộ trình xe chạy": ghi điểm mới khi xe đi quá chừng này
VET_NHAY_MM = 150          # hai điểm cách quá mức này (POSE đặt lại) -> đoạn mới, không nối
VET_MAX = 20000
RE_MAX = 30                # số GOTO con tối đa cho một mốc (chặn lặp vô hạn)
STA_LAG_S = 0.3            # $STA nhận sau ACK ít nhất chừng này mới phản ánh trạng thái SAU lệnh
NO_DONE_S = 2.0            # DONE chừng này mà không có PATH_DONE -> không rõ đã tới chưa
XOAY_MAX = 180             # độ
TURN_TIMEOUT_S = 40.0      # > NAV_PHASE_MAX_MS 30 s của firmware; không tính lúc PAUSE
# TURN kèm TAY (1.8.5-quay): firmware báo hạn thật bằng $EVT,TURN_HAN mỗi lần quay; pi_map luôn chờ thêm TAY_THEM_S. Mất khung đó thì
# góc > 180° chờ theo trần cứng của firmware, nên không lúc nào ngắn hơn hạn của nó.
TAY_THEM_S = 10.0
TAY_HAN_MAX_S = tuong_phong.hang_so_fw("TURN_TAY_HAN_MAX_MS") / 1000.0 + TAY_THEM_S
DONE_TOL_MM = 250.0        # PATH_DONE xa đích hơn 1 ô -> không phải của chặng này
LOG_MAX = 8
NOTE_MAX = 10              # dòng "lý do huỷ / dừng" hiện ở thẻ Sự kiện
VONG_MIN = 2
LIEN_TUC = 0               # so_vong: lặp liên tục, không có vòng cuối
ROUND_REST_S = 3.0         # > BAT3S_IDLE_MS 2 s của firmware
ODO_MOI_S = 0.5            # lúc chờ ổn định: $ODO cũ hơn mức này -> không coi là đứng yên
CHO_LAU_S = 10.0           # chưa ổn định sau chừng này -> một dòng báo ở thẻ Sự kiện (vẫn chờ)
# cờ pin trong $STA err_hex (safety.h): ERR_BATT_LOW / CRIT, ERR_BAT3S_LOW / CRIT
PIN_YEU_MASK = (1 << 4) | (1 << 5) | (1 << 12) | (1 << 13)
TRANSPORT_ERR = ("TIMEOUT", "LOI_SOCKET", "KHONG_NOI", "CAM", "KHOA")      # không phải ESP trả NAK

log = logging.getLogger("agvmap.ctl")


DUNG_CHO_S = 0.4            # NAK STATE về trước khung $STA mới (200 ms một khung): chờ tối đa chừng này


EXIT_CU = "firmware trên xe chưa có lệnh này – cần nạp bản 1.8.3-bien"


def is_nak(res):
    return not res["ok"] and res["ma_loi"] not in TRANSPORT_ERR


def nhan(k):
    return chr(97 + k)


def moc(p, cell_center):
    """Một mốc từ [i, j] hoặc {"i", "j"[, "xoay"]} → dict mới, None nếu không hợp lệ (khoá lạ bị từ chối).

    ``xoay`` = 0 thì KHÔNG giữ khoá (mốc không xoay giống hệt bản trước 1.5.0)."""
    xoay = 0
    if isinstance(p, (list, tuple)) and len(p) == 2:
        i, j = p
    elif isinstance(p, dict) and set(p) - {"xoay"} == {"i", "j"}:
        i, j, xoay = p["i"], p["j"], p.get("xoay", 0)
    else:
        return None
    if type(xoay) is not int or not -XOAY_MAX <= xoay <= XOAY_MAX or not cell_center(i, j):
        return None
    return {"i": i, "j": j, "xoay": xoay} if xoay else {"i": i, "j": j}


def o_bat_ky(i, j):
    """Mọi ô của lưới chung (để GIỮ mốc đã lưu, kể cả ngoài diện tích chạy hiện tại). Không dùng để gửi."""
    return type(i) is int and type(j) is int and -200 <= i <= 200 and -200 <= j <= 200


CHI_MO_PHONG = "Khung tuỳ chỉnh: chỉ mô phỏng"
MOI_MOC_CHAN = "mọi mốc còn lại đều bị ô ToF chặn"
CHI_KHAC_PHONG = "Phòng trong xe khác bản đồ đang dùng: chỉ mô phỏng"


def mrad(do):
    return round(math.radians(do) * 1000)


def ten_xoay(do):
    return f"{do:+d}°"


def mo_ta_lo_trinh(pts, so_vong):
    """'a→b(+180°)→c, 2 vòng' – cho thẻ Sự kiện."""
    duong = "→".join(nhan(k) + (f"({ten_xoay(m['xoay'])})" if m.get("xoay") else "") for k, m in enumerate(pts))
    return duong + (", lặp liên tục" if so_vong == LIEN_TUC else f", {so_vong} vòng")


def cung_o(a, b):
    return (a["i"], a["j"]) == (b["i"], b["j"])


def tong_vong(so_vong):
    """Tổng số vòng để ghi CSV."""
    return "lien_tuc" if so_vong == LIEN_TUC else so_vong


def vong_tren(vong, so_vong):
    return f"{vong}/{'∞' if so_vong == LIEN_TUC else so_vong}"


def check_points(pts, cell_center):
    """Danh sách mốc hợp lệ → (list dict, ""), ngược lại (None, lý do)."""
    if not isinstance(pts, list) or not 1 <= len(pts) <= MAX_POINTS:
        return None, f"can 1..{MAX_POINTS} diem"
    out = []
    for p in pts:
        m = moc(p, cell_center)
        if m is None:
            return None, "o ngoai vung lap duong duoc (i 1..9, j 1..6) hoac goc xoay sai (-180..180, so nguyen)"
        if out and cung_o(out[-1], m):
            return None, "co diem trung diem lien truoc"
        out.append(m)
    return out, ""


def check_loop(pts, so_vong):
    """`so_vong` = 1 (chạy một lần); ≥ VONG_MIN hoặc LIEN_TUC với lộ trình khép kín → "" nếu được."""
    if type(so_vong) is not int or not (so_vong in (1, LIEN_TUC) or so_vong >= VONG_MIN):
        return f"so vong phai la 1, >= {VONG_MIN}, hoac {LIEN_TUC} (lien tuc)"
    if so_vong != 1 and not (len(pts) >= 3 and cung_o(pts[0], pts[-1])):
        return "chay lap can moc cuoi trung moc dau (it nhat 3 moc)"
    return ""


class LoTrinh(tu_ne.TuNe):
    def __init__(self, watch, state, cell_center, clock=time.monotonic):
        self.watch = watch
        self.cell_center = cell_center        # app đưa vào: module này không nhập lớp ghi
        self.state = state
        self._clock = clock
        self._lk = threading.Lock()          # trạng thái
        self._gate = threading.Lock()        # thứ tự lệnh: STOP không bao giờ bị GOTO chặng chen sau
        self._r = None                       # lượt gần nhất
        self._n = 0
        self._log = []                       # trả lời ESP của các GOTO chặng
        self._n_log = 0
        self._notes = []                     # lý do huỷ / dừng (thẻ Sự kiện)
        self._n_note = 0
        self._csv = None                     # ctl_csv.NhatKy (app đưa vào); None = không ghi
        self._stop = threading.Event()
        self._th = None
        self._list = []                      # mốc [{"i","j"}, ...]
        self._ver = int(time.time() * 1000)  # chỉ tăng, cả qua lần khởi động lại
        self._save = None
        self._save_lk = threading.Lock()
        self._hinh = None                    # hàm(ban_do) -> danh sách hình (app đưa vào); None = không né
        self._khung = None                   # hàm() -> diện tích chạy của bản đồ đang dùng; None = khung firmware
        self._doan = None                    # (điểm đầu, điểm cuối) mm của GOTO đã lập đang / chưa xong
        self._vet = []                       # đường xe đã đi trong lượt gần nhất: [x, y, đoạn mới]
        self._vet_lan = 0
        self._vet_bo = 0                     # số điểm đầu đã bỏ (quá VET_MAX)
        self._xp = None                      # [x, y] xe lúc bắt đầu lượt (lớp "Vị trí đầu"), chỉ để vẽ
        self._cho_load = None                # hàm() -> cấu hình chờ ở mốc (app đưa vào); None = đi tiếp ngay
        self._cho = None                     # cấu hình của lượt đang chạy
        self._pose_info = None               # hàm(seq) -> {"conf", "tags"} | None
        self._quet_bat = None                # hàm() -> công tắc quét tag (đọc ở MỖI lần dừng)
        self._quet_tag = None                # tag_predict.TagPredictor; None = không quét
        self._quet_r = None                  # hàm() -> phạm vi quét (m), đọc ở MỖI lần dừng
        self._exit_unk = None                # số lần $BOOT lúc ESP trả NAK UNK cho EXIT (firmware cũ); None = chưa
        self._ne_khoi_tao()
        self._sat_fn = None                  # hàm(x, y) -> ô tự động sát xe | None (CAUTION); None = không xét
        self._sat = self._sat_hien = None    # ô ở lần xét gần nhất / ô đang hiện trên trang (mất vị trí thì không hiện)
        self._td = None                      # lộ trình dừng dở: {diem, k, t, n0}
        self._td_tep = None                  # file ghi tiến độ (app đưa vào); None = chỉ trong RAM

    # ---------- nhật ký ----------
    def attach_csv(self, nhat_ky):
        self._csv = nhat_ky

    def note(self, text, bad=True):
        """Một dòng lý do huỷ / dừng cho thẻ Sự kiện (giữ NOTE_MAX dòng, trong RAM)."""
        with self._lk:
            self._n_note += 1
            self._notes = (self._notes + [{"n": self._n_note, "gio": time.strftime("%H:%M:%S"),
                                           "text": text, "bad": bool(bad)}])[-NOTE_MAX:]

    def attach_wait(self, load, pose_info=None):
        """`load()` = cho_pose.doc_cau_hinh, đọc lại ở MỖI lượt chạy."""
        self._cho_load, self._pose_info = load, pose_info

    def attach_scan(self, bat, predictor, pham_vi=None):
        self._quet_bat, self._quet_tag, self._quet_r = bat, predictor, pham_vi

    def _nap_cho(self):
        """-> "" hoặc lý do không chạy được."""
        if self._cho_load is None:
            return ""
        try:
            cho = dict(self._cho_load())
        except Exception as e:
            log.exception("khong doc duoc cau hinh cho o moc")
            return f"không đọc được cho_on_dinh.json ({e})"
        self._cho = cho
        self.state.set_still_thr(cho["v_mm_s"], cho["w_mrad_s"])
        return ""

    # ---------- chướng ngại ----------
    def attach_obstacles(self, load):
        self._hinh = load

    def attach_area(self, load):
        self._khung = load

    def khung(self):
        """Đọc LÚC BẮT ĐẦU mỗi lệnh; lộ trình đang chạy giữ khung đã đọc."""
        return tuong_phong._dg(self._khung()) if self._khung else tuong_phong.chu_nhat(tuong_phong.KHUNG_FW)

    def chi_mo_phong(self, khung=None):
        """"" nếu được chạy thật, ngược lại LÝ DO (chỉ mô phỏng).

        Xe chạy firmware 1.6.0 có phát ``$EVT,ROOM,<tên>,<mã>…``: so MÃ KHUNG của bản đồ đang dùng với
        mã trong xe – khớp thì chạy thật được dù phòng không phải khung mặc định. Không nghe thấy khung
        ROOM nào (firmware cũ) thì giữ luật cũ: chỉ khung firmware mới được chạy thật.
        pi_map CHỈ từ chối tại đây, KHÔNG gửi gì xuống ESP."""
        k = self.khung() if khung is None else khung
        r = self.state.room_now() if hasattr(self.state, "room_now") else None
        if r and r.get("ma"):
            return "" if r["ma"] == xuat_phong.ma_khung(k) else CHI_KHAC_PHONG
        return "" if tuong_phong.la_khung_fw(k) else CHI_MO_PHONG

    def _ngoai(self, ban_do, pts, khung, ten=None):
        """Lý do không chạy vì có mốc / chướng ngại ngoài diện tích chạy."""
        o = tuong_phong.o_lap(khung)
        for k, m in enumerate(pts):
            if (m["i"], m["j"]) not in o:
                return f"mốc {ten[k] if ten else nhan(k)} ngoài diện tích chạy"
        if self._hinh is not None:
            try:
                n = lap_duong.hinh_ngoai(self._hinh(ban_do), khung)
            except Exception:                                   # đọc hỏng: _chan() báo lý do
                return ""
            if n:
                return f"{n} chướng ngại nằm ngoài diện tích chạy"
        return ""

    def _chan(self, ban_do, khung=None, truoc=None, tam=None):
        """(BanDoChan | None = không có hình, lý do không dùng được).
        `truoc` = lúc lượt đang chạy bắt đầu: ô tự động thêm SAU đó chỉ có hiệu lực từ lệnh chạy kế tiếp.
        `tam` = hàm(hình) -> hình, bỏ các ô lượt này sẽ thử lại (`_loc_tam`)."""
        if self._hinh is None:
            return None, ""
        try:
            hinh = self._hinh(ban_do)
            if truoc:
                hinh = [h for h in hinh if not (h.get("tu_dong") and h.get("luc", 0) > truoc)]
            if tam:
                hinh = tam(hinh)
            return (lap_duong.BanDoChan(hinh, *lap_duong.doc_cau_hinh(), khung=khung) if hinh else None), ""
        except Exception as e:                                  # hỏng ở đâu cũng KHÔNG được chạy mù
            log.exception("khong doc duoc chuong ngai")
            return None, f"không đọc được chướng ngại / tranh_vat.json ({e})"

    def _vi_tri(self):
        s = self.state.route_now()
        p = s.get("pose")
        if p is None or self._clock() - p[2] > POSE_MOI_S:
            return None, "chưa có vị trí xe mới ($ODO)"
        if s.get("loc") == 0:
            return None, "xe chưa định vị"
        return (p[0], p[1]), ""

    def xem_truoc(self, ban_do):
        """Ô / cạnh bị chặn, đường dự kiến từng chặng, dữ liệu mô phỏng (chỉ đọc, không gửi gì)."""
        d = {"o": [], "canh": [], "chang": [], "loi": "", "mp": None, "moc_chan": []}
        with self._lk:
            r = self._r
            khung = r["khung"] if r and r["chay"] and r.get("khung") else None
            t0 = r.get("t0") if r and r["chay"] else None
        khung = khung or self.khung()
        bd, why = self._chan(ban_do, khung, t0)
        if why:
            d["loi"] = why
            return d
        co_hinh = bd is not None
        if not co_hinh:
            bd = lap_duong.BanDoChan([], khung=khung)      # không hình: đường của firmware trên lưới trống
        with self._lk:
            r = self._r
            chay = bool(r and r["chay"] and not r.get("quay"))      # đang Xoay ngay: vẫn hiện danh sách mốc như lúc đứng
            k0 = r["da_toi"] if chay else 0
            moc = [dict(m) for m in (r["diem"] if chay else self._list)]
        d["o"] = sorted(list(c) for c in bd.o)
        d["canh"] = sorted(sorted(list(c) for c in e) for e in bd.canh)
        if co_hinh:
            d["ban_kinh_mm"], d["le_mm"] = bd.ban_kinh, bd.le
        if not moc[k0:]:
            return d
        d["moc_chan"], bo_o = self._moc_chan(ban_do, khung, t0, moc, chay)
        bo = {k for k, m in enumerate(moc) if (m["i"], m["j"]) in bo_o}
        if not [k for k in range(k0, len(moc)) if k not in bo]:
            d["loi"] = MOI_MOC_CHAN
            return d
        ngoai = [k for k, m in enumerate(moc) if (m["i"], m["j"]) not in bd.o_lap]
        if ngoai:                                      # mốc ngoài diện tích chạy: giữ nguyên, không mô phỏng
            d["loi"] = f"mốc {nhan(ngoai[0])} ngoài diện tích chạy"
            return d
        mocs = [((m["i"], m["j"]), m.get("xoay", 0)) for m in moc]
        vt = self._vi_tri()[0]
        xe = lap_duong.o_cua(*vt) if vt else None
        di = [k for k in range(k0, len(mocs)) if k not in bo]
        if chay and r["tam"]:                          # lượt sẽ thử lại các mốc này: đường vẽ không tính ô ToF ở đó
            bd = self._chan(ban_do, khung, t0, lambda ds: self._cua_luot(r, ds, lambda o: True))[0] or \
                lap_duong.BanDoChan([], khung=khung)
        cap = [("xe", xe, di[0])] if xe else []
        cap += [(nhan(a), mocs[a][0], b) for a, b in zip(di, di[1:])]
        for tu, a, k in cap:
            b = mocs[k][0]
            o = mo_phong.duong_thuc(bd, a, b)
            d["chang"].append({"tu": tu, "toi": nhan(k), "dau": list(a), "cuoi": list(b),
                               "o": None if o is None else [list(c) for c in o]})
            if o is None and not d["loi"]:
                d["loi"] = f"chặng {tu}→{nhan(k)}: không có đường"
        if chay:
            return d
        that = xe is not None and xe in bd.o_lap        # ô bị chặn vẫn đi ra được
        if that:
            x, y = vt
            th = (self.state.route_now().get("th_mrad") or 0.0) / 1000.0
        else:
            (x, y), th = lap_duong.tam(mocs[di[0]][0]), 0.0
        mp = mo_phong.mo_phong(bd, co_hinh, mocs, x, y, th, bo)
        mp["diem"] = moc
        mp["xuat_phat"] = "vị trí xe thật" if that else "giả định tại mốc " + nhan(di[0]) + ", hướng +x"
        d["mp"] = mp
        return d

    # ---------- đường xe đã đi ----------
    def _moc_chan(self, ban_do, khung, t0, moc, chay):
        """Mốc bị ô ToF chặn, cho trang: ([{o, tof: [{o, gio}], tt}], các ô lượt chạy bỏ qua).
        `tt`: "bo" = lượt chạy bỏ qua · "moi" = lượt đang chạy chưa tính ô này · "thu" = lượt đang chạy sẽ thử lại · "khac" = còn vật khác chặn · "tat" = tắt Tự né."""
        if self._hinh is None:
            return [], set()
        with self._lk:
            r = self._r if chay else None
            ngay = bool(r and r.get("ngay"))
        ra, bat = [], self._ne_cfg(ban_do)["bat"] and not ngay
        het, thay = self._tac(ban_do, khung, None, moc), self._tac(ban_do, khung, t0, moc)
        nay = self._tac(ban_do, khung, t0, moc, r)
        for c, ds in sorted(vat_tu_dong.tof_chan(self._hinh(ban_do), [(m["i"], m["j"]) for m in moc], khung).items()):
            tt = "khac" if c not in het else "moi" if chay and c not in thay else "thu" if c not in nay else "bo" if bat else "tat"
            ra.append({"o": list(c), "tt": tt, "tof": [
                {"o": list(lap_duong.o_cua(*[(a + b) / 2 for a, b in zip(*h["points"][:2])])), "gio": h.get("gio", "")}
                for h in ds]})
        return ra, (nay if bat else set())

    def attach_sat(self, fn):
        self._sat_fn = fn

    def sat(self):
        """Ô vật cản tự động đang sát xe [i, j] cho nhãn CAUTION, None = ngoài vùng / không biết vị trí."""
        with self._lk:
            return list(self._sat_hien) if self._sat_hien else None

    def _xet_sat(self):
        """CAUTION: chỉ hiện và ghi khi ĐỔI trạng thái vào / ra. Không gửi gì tới xe, không đổi tốc độ."""
        if self._sat_fn is None:
            return
        vt, why = self._vi_tri()
        if not why:
            try:
                o = self._sat_fn(*vt)
            except Exception as e:                      # không đọc được hình: không hiện, không ghi "ra"
                log.warning("khong xet duoc CAUTION: %s", e)
                why = str(e)
        with self._lk:
            if why:
                self._sat_hien = None
                return
            cu, self._sat, self._sat_hien = self._sat, o, o
            r = self._r if self._r and self._r["chay"] else None
            ghi = r is not None and bool(r.get("sat")) != bool(o)       # lượt bắt đầu ngay trong vùng: cũng có dòng vào
            if ghi:
                r["sat"] = bool(o)
        o_ghi = o or cu
        noi = f"xe ({vt[0]:.0f}, {vt[1]:.0f}) mm" + (f", ô vật cản ({o_ghi[0]}, {o_ghi[1]})" if o_ghi else "")
        if bool(cu) != bool(o):
            self.state.note_event(f"CAUTION (sát vật cản): {'VÀO' if o else 'RA khỏi'} vùng – {noi}", bool(o))
        if ghi:
            self._row(r, "CAUTION_VAO" if o else "CAUTION_RA", ly_do=noi)

    def _ghi_vet(self):
        s = self.state.route_now()
        p = s.get("pose")
        if p is None or self._clock() - p[2] > POSE_MOI_S:
            return
        with self._lk:
            if self._vet:
                d = math.hypot(p[0] - self._vet[-1][0], p[1] - self._vet[-1][1])
                if d < VET_MIN_MM:
                    return
            else:
                d = 0.0
            self._vet.append([round(p[0]), round(p[1]), 1 if d > VET_NHAY_MM else 0])
            if len(self._vet) > VET_MAX:
                bo = len(self._vet) - VET_MAX
                del self._vet[:bo]
                self._vet_bo += bo

    def vet_xoa(self):
        """Nút "Xoá" của lớp "Quỹ đạo xe": bỏ đường đã đi của lượt gần nhất (chỉ trong RAM, CSV giữ nguyên).
        Đổi số lượt để mọi trang đang mở bỏ phần đã tải; lượt đang chạy thì ghi tiếp từ điểm hiện tại."""
        with self._lk:
            self._vet, self._vet_bo = [], 0
            self._vet_lan = max(int(time.time() * 1000), self._vet_lan + 1)

    def vet(self, lan, tu):
        """Các điểm từ chỉ số `tu` của lượt `lan` (khác lượt đang giữ thì trả từ đầu)."""
        with self._lk:
            if lan != self._vet_lan or tu < self._vet_bo:
                tu = self._vet_bo
            return {"lan": self._vet_lan, "tu": tu, "diem": [list(p) for p in self._vet[tu - self._vet_bo:]]}

    def _row(self, r, su_kien, k=None, toi=None, ly_do="", xoay=None, o=None, cho=None):
        """Một dòng CSV của lượt `r`; `k` = chỉ số mốc (mặc định mốc đang tới)."""
        if self._csv is None or not r or r.get("ngay"):
            return
        k = r["da_toi"] if k is None else k
        k = min(k, len(r["diem"]) - 1)
        m = r["diem"][k]
        dich = self.cell_center(*o) if o else self.cell_center(m["i"], m["j"])
        sai = math.hypot(toi[0] - dich[0], toi[1] - dich[1]) if toi else None
        self._csv.dong(r.get("csv"), su_kien, r["vong"], nhan(k), dich, toi, sai, ly_do, tong_vong(r["so_vong"]),
                       xoay, cho)

    # ---------- đĩa ----------
    def attach_store(self, load, save):
        """Nạp danh sách + trạng thái đã ghi, từ đây mỗi thay đổi đều ghi lại."""
        d = load() or {}
        doc = [moc({k: p[k] for k in ("i", "j", "xoay") if k in p} if isinstance(p, dict) else p, o_bat_ky)
               for p in d.get("diem") or []]                    # tệp cũ ghi [i, j]
        cells = [m for m in doc if m][:MAX_POINTS]
        r = d.get("lo_trinh")
        dut = None
        with self._lk:
            self._list = cells
            self._ver += 1
            self._n = int(d.get("n") or 0)
            self._r = None
            if isinstance(r, dict) and cells:
                ly_do = str(r.get("ly_do") or "")
                if r.get("chay"):
                    ly_do = "pi_map khởi động lại"
                self._r = {"id": self._n, "owner": "", "diem": [dict(m) for m in cells], "chay": False,
                           "tam_dung": False, "da_toi": max(0, min(int(r.get("da_toi") or 0), len(cells))),
                           "xong": bool(r.get("xong")), "ly_do": ly_do, "last_hb": 0.0, "leg": None,
                           "vong": int(r.get("vong") or 1),
                           "so_vong": int(1 if r.get("so_vong") is None else r["so_vong"]),
                           "pin_yeu": 0, "csv": str(r.get("csv") or "")}
                if r.get("chay"):
                    dut = self._r
        self._save = save
        if dut:
            self.note("Lộ trình HUỶ: pi_map khởi động lại")
            self._row(dut, "HUY", ly_do="pi_map khởi động lại")

    def _persist(self):
        if self._save is None:
            return
        with self._save_lk:                  # chụp trong khoá ghi: bản cũ không đè bản mới
            with self._lk:
                r = None if self._r and self._r.get("ngay") else self._r      # "Đi ngay" không ghi đĩa
                d = {"diem": [dict(m) for m in self._list], "n": self._n,
                     "lo_trinh": {k: r[k] for k in ("chay", "da_toi", "xong", "ly_do", "vong", "so_vong", "csv")}
                     if r else None}
            try:
                self._save(d)
            except OSError:
                log.exception("khong ghi duoc danh sach diem")

    # ---------- tiến độ lộ trình dừng dở ----------
    def attach_progress(self, tep):
        """Nạp tiến độ đã ghi. Sau khi khởi động lại phải có POSE MỚI."""
        self._td_tep = tep
        d = td_luu.doc(tep)
        with self._lk:
            if d and d["diem"] == self._list:
                self._td = dict(d, n0=self.state.n_pose)

    def _dat_td(self, diem=None, k=0):
        co = diem is not None and k < len(diem)
        with self._lk:
            self._td = {"diem": [dict(m) for m in diem], "k": k, "t": time.time(), "n0": self.state.n_pose} if co else None
            d = {x: self._td[x] for x in ("diem", "k", "t")} if co else None
        if self._td_tep is not None:
            try:
                td_luu.ghi(self._td_tep, d)
            except OSError:
                log.exception("khong ghi duoc tien do")

    def tien_do_info(self):
        with self._lk:
            t = self._td
            if not t:
                return None
            return {"k": t["k"], "con": len(t["diem"]) - t["k"], "tong": len(t["diem"]),
                    "pose_ok": self.state.n_pose > t["n0"]}

    def chay_tiep(self, owner, ban_do="default"):
        """Nút "Chạy mốc hiện tại": lộ trình đang PAUSE -> GO; đã dừng hẳn -> chạy từ mốc dở (cần POSE)."""
        def tu_choi(ma, info):
            return {"ok": False, "ma_loi": ma, "info": info, "da_gui": False}
        if self.watch.khoa:
            return tu_choi("KHOA", "web dang khoa lenh")
        sta = self.state.sta_now()
        if self.active():
            if sta["mode"] != "PAUSE":
                return tu_choi("LO_TRINH", "đang có lộ trình chạy")
            if self.state.can_pose():
                return tu_choi("CAN_POSE", "cần POSE trước")
            return self.command("GO", owner)
        info = self.tien_do_info()
        if not info:
            return tu_choi("CHUA_CO", "chưa có chặng dừng")
        if not info["pose_ok"]:
            return tu_choi("CAN_POSE", "cần POSE trước")
        if sta["mode"] == "RUN":
            return tu_choi("STATE", "xe đang RUN")
        with self._lk:
            diem, k = [dict(m) for m in self._td["diem"]], self._td["k"]
        return self.start_route(owner, diem, 1, ban_do, bat_dau=k)

    # ---------- danh sách điểm ----------
    def points(self):
        with self._lk:
            return {"diem": [dict(m) for m in self._list], "ver": self._ver}

    def _edit(self, fn):
        """`fn()` sửa self._list, trả mã lỗi hoặc "". Đang chạy lộ trình thì khoá."""
        with self._lk:
            if self._r and self._r["chay"]:
                why = "LO_TRINH"
            else:
                why = fn()
                if not why:
                    self._ver += 1
                    self._r = None           # trạng thái lượt cũ không còn khớp danh sách
        if not why:
            self._persist()
            self._dat_td()                   # sửa / xoá mốc: bỏ tiến độ
        return dict(self.points(), ok=not why, ma_loi=why)

    def add_point(self, i, j, ban_do="default"):
        khung = self.khung()
        bd = self._chan(ban_do, khung)[0]
        o_cho_phep = tuong_phong.o_lap(khung)

        def fn():
            if not (o_bat_ky(i, j) and (i, j) in o_cho_phep):
                return "RANGE"
            if bd and (i, j) in bd.o:
                return "CHAN"
            if len(self._list) >= MAX_POINTS:
                return "DAY"
            m = {"i": i, "j": j}
            if self._list and cung_o(self._list[-1], m):
                return "TRUNG"
            self._list.append(m)
            return ""
        return self._edit(fn)

    def remove_point(self, k, cell):
        """`cell` = ô người dùng thấy ở vị trí k: danh sách đã đổi ở máy khác thì không xoá nhầm."""
        def fn():
            m = moc(cell, o_bat_ky)
            if not (type(k) is int and 0 <= k < len(self._list) and m and cung_o(self._list[k], m)):
                return "CU"
            del self._list[k]
            return ""
        return self._edit(fn)

    def set_turn(self, k, cell, xoay):
        """Đặt góc xoay của mốc k; `cell` = ô người dùng thấy (như remove_point)."""
        def fn():
            m = moc(cell, o_bat_ky)
            if not (type(k) is int and 0 <= k < len(self._list) and m and cung_o(self._list[k], m)):
                return "CU"
            moi = moc({"i": m["i"], "j": m["j"], "xoay": xoay}, o_bat_ky)
            if moi is None:
                return "RANGE"
            self._list[k] = moi
            return ""
        return self._edit(fn)

    def clear_points(self):
        def fn():
            self._list.clear()
            return ""
        return self._edit(fn)

    # ---------- đọc ----------
    def active(self):
        with self._lk:
            return bool(self._r and self._r["chay"])

    def snapshot(self):
        with self._lk:
            r = self._r
            d = {"chay": False, "tam_dung": False, "id": 0, "diem": [], "da_toi": 0, "ly_do": "",
                 "xong": False, "vong": 0, "so_vong": 1, "nghi": False, "log": list(self._log),
                 "su_kien": list(self._notes), "xoay": None, "ngay": bool(r and r.get("ngay")),
                 "ne": None, "ne_n": 0, "ne_ly": "", "quay": r.get("quay") if r else None}
            if r:
                d.update({k: r[k] for k in ("chay", "tam_dung", "id", "da_toi", "ly_do", "xong", "vong",
                                            "so_vong")})
                d["diem"] = [dict(m) for m in r["diem"]]
                d["xuat_phat"] = self._xp
                d["nghi"] = self._resting(r)
                d.update(self._ne_snap(r))
                if r["chay"] and r["leg"]:
                    q = r["leg"].get("quet")
                    d["quet"] = q["tag"] if q else None   # đang quét tag này (xoay / chờ POSE), None = không
                    d["xoay"] = None if q else r["leg"].get("turn")   # đang xoay tại mốc da_toi (độ), None = không
            return d

    @staticmethod
    def _resting(r):
        return bool(r and r["chay"] and r["leg"] and r["leg"].get("nghi") is not None)

    # ---------- lệnh từ web ----------
    def di_ngay(self, owner, i, j, ban_do="default"):
        """"Đi ngay": không có hình thì một GOTO như trước; có hình thì lộ trình một mốc."""
        if self.watch.khoa:
            return {"ok": False, "ma_loi": "KHOA", "info": "web dang khoa lenh", "da_gui": False}
        if self.active():
            return {"ok": False, "ma_loi": "LO_TRINH", "info": "dang co lo trinh chay", "da_gui": False}
        khung = self.khung()
        why = self.chi_mo_phong() or self._ngoai(ban_do, [{"i": i, "j": j}], khung)
        if why:
            self.note(f"KHÔNG chạy được Đi ngay: {why}")
            return {"ok": False, "ma_loi": "CHAN", "info": why, "da_gui": False}
        bd, why = self._chan(ban_do, khung)
        if why:
            self.note(f"KHÔNG chạy được Đi ngay: {why}")
            return {"ok": False, "ma_loi": "CHAN", "info": why, "da_gui": False}
        if bd is None:
            return self.command("GOTO", owner, *self.cell_center(i, j))
        return self.start_route(owner, [{"i": i, "j": j}], 1, ban_do, ngay=True)

    def xoay_ngay(self, owner, do, tay=False, toi_da=XOAY_MAX):
        """Nút "Xoay" ở danh sách mốc: quay tại chỗ `do` độ (+ = ngược chiều kim đồng hồ) từ hướng hiện tại.
        `tay` = nút "Xoay tại chỗ" và firmware hiểu ``TAY`` (xoay_tay.py): ESP xét biên ở 200 mm. Lộ trình không bao giờ đặt cờ này.
        `toi_da` = góc lớn nhất firmware nhận khi có ``TAY`` (xoay_tay.max_do); không có ``TAY`` thì luôn ±180."""
        def tu_choi(ma, info):
            return {"ok": False, "ma_loi": ma, "info": info, "da_gui": False}
        han = toi_da if tay else XOAY_MAX
        if type(do) is not int or not do or abs(do) > han:
            return tu_choi("RANGE", f"góc phải là số nguyên khác 0, từ -{han} đến {han}")
        why = self.chi_mo_phong()
        if why:
            return tu_choi("CHAN", why)
        with self._gate:
            if self.watch.khoa:
                return tu_choi("KHOA", "web dang khoa lenh")
            if self.active():
                return tu_choi("LO_TRINH", "dang co lo trinh chay")
            sta = self.state.sta_now()
            if sta["mode"] is None or sta["age_s"] > ctl_watch.STA_FRESH_S:
                return tu_choi("STATE", "không rõ trạng thái xe")
            if sta["mode"] not in ("IDLE", "DONE") or self.watch.snapshot()["theo_doi"]:
                return tu_choi("STATE", f"xe đang {sta['mode']}, chưa hết lượt chạy")
            with self._lk:
                self._n += 1
                rid = self._n
                self._r = {"id": rid, "owner": owner, "diem": [], "da_toi": 0, "chay": True, "tam_dung": False,
                           "xong": False, "ly_do": "", "last_hb": self._clock(), "leg": None, "vong": 1, "so_vong": 1,
                           "pin_yeu": 0, "csv": "", "ngay": True, "quay": do, "vua_toi": None, "tay": bool(tay)}
            self._doan = None                           # ESP bỏ đường cũ
        self.note(f"Xoay tại chỗ {ten_xoay(do)}: bắt đầu", False)
        res = self._send_turn(rid)
        if res is None:
            return tu_choi("HUY", "đã bị huỷ trước khi gửi")
        return dict(res, lo_trinh=self.snapshot())

    def _kiem_truoc(self, pts, ban_do, ngay, khung=None, ten=None):
        khung = khung or self.khung()
        why = self.chi_mo_phong(khung) or self._ngoai(ban_do, pts, khung, ten)
        if why:
            return why
        bd, why = self._chan(ban_do, khung)
        if why or bd is None:
            return why
        vt, why = self._vi_tri()
        if why:
            return why
        mocs = [(m["i"], m["j"]) for m in pts]
        if ngay:
            return lap_duong.ke_hoach(bd, vt[0], vt[1], mocs[0])[2]
        return lap_duong.kiem_tuyen(bd, mocs, vi_tri=vt, ten=ten)[1]

    def start_route(self, owner, pts, so_vong=1, ban_do="default", ngay=False, bat_dau=0):
        pts = [moc(p, o_bat_ky) for p in pts]
        if self.watch.khoa:
            return {"ok": False, "ma_loi": "KHOA", "info": "web dang khoa lenh"}
        with self._lk:
            if self._r and self._r["chay"]:
                return {"ok": False, "ma_loi": "LO_TRINH", "info": "dang co lo trinh chay"}
        ten = "Đi ngay" if ngay else "lộ trình"
        khung, meta0 = self.khung(), self.state.route_now()["meta_n"]
        tac = self._tac(ban_do, khung, None, pts) if not ngay and self._ne_cfg(ban_do)["bat"] else set()
        di = [k for k in range(bat_dau, len(pts)) if (pts[k]["i"], pts[k]["j"]) not in tac]
        why = ("" if di else MOI_MOC_CHAN) or self._kiem_truoc([pts[k] for k in di], ban_do, ngay, khung,
                                                                 [nhan(k) for k in di]) or self._nap_cho()
        if why:
            self.note(f"KHÔNG chạy được {ten}: {why}")
            return {"ok": False, "ma_loi": "CHAN", "info": why, "da_gui": False}
        duong_dan = self._csv.mo() if self._csv and not ngay else ""
        with self._lk:
            if self._r and self._r["chay"]:
                return {"ok": False, "ma_loi": "LO_TRINH", "info": "dang co lo trinh chay"}
            self._n += 1
            self._r = {"id": self._n, "owner": owner, "diem": pts, "da_toi": bat_dau, "chay": True, "tam_dung": False,
                       "xong": False, "ly_do": "", "last_hb": self._clock(), "leg": None,
                       "vong": 1, "so_vong": so_vong, "pin_yeu": 0, "csv": duong_dan,
                       "ban_do": ban_do, "khung": khung, "t0": time.time(), "t_dau": time.time(), "ngay": ngay, "vua_toi": None, "so_re": 0,
                       "meta0": meta0, "v": None, "tam": set(), "tam_qua": set(), "bo_moc": {}}
            self._vet, self._vet_bo = [], 0                 # lượt mới: xoá đường đã đi
            self._vet_lan = int(time.time() * 1000)
            if not ngay:
                self._list = [dict(m) for m in pts]      # đúng thứ người dùng vừa bấm chạy
                self._ver += 1
        if not ngay:
            self._dat_td()                                  # lượt mới: tiến độ cũ hết hiệu lực
        self._ghi_vet()
        with self._lk:
            self._xp = self._vet[0][:2] if self._vet else None
        self._persist()
        log.warning("lo trinh %d: bat dau %s, %s vong", self._n, pts, tong_vong(so_vong))
        self.note(f"Đi ngay (tránh chướng ngại) tới ô ({pts[0]['i']}, {pts[0]['j']})" if ngay
                  else "Bắt đầu lộ trình " + mo_ta_lo_trinh(pts, so_vong), False)
        res = self._send_leg(self._n)
        return res or {"ok": False, "ma_loi": "HUY", "info": "lo trinh da bi huy"}

    def cancel(self, why, su_kien="HUY", toi=None):
        with self._lk:
            r = self._r
            if not r or not r["chay"]:
                return False
            turn = r["leg"].get("turn") if r["leg"] else None
            q = r["leg"].get("quet") if r["leg"] else None
            r.update(chay=False, tam_dung=False, ly_do=why, leg=None, ne=None)
        self.note(f"{'Xoay tại chỗ' if r.get('quay') else 'Lộ trình'} {'DỪNG' if su_kien == 'DUNG_PIN_YEU' else 'HUỶ'}: {why}")
        self._row(r, su_kien, toi=toi, ly_do=why, xoay=None if turn is None else (turn, None, None))
        self._persist()
        if not r.get("ngay"):                    # đang xoay tại mốc = mốc đó đã tới
            self._dat_td(r["diem"], r["da_toi"] + (turn is not None and not (q and q["tiep"] == "re")))
        self._ne_tong(r)
        log.warning("lo trinh %d: %s – %s", r["id"], su_kien, why)
        return True

    def dat_pose(self, x_mm, y_mm, th_deg):
        """Đặt pose tay (nút POSE, nút "Đặt"). Chỉ khi web không khoá, $STA còn mới và là DONE / IDLE / PAUSE."""
        def tu_choi(ma, info):
            return {"ok": False, "ma_loi": ma, "info": info, "da_gui": False}
        with self._gate:
            if self.watch.khoa:
                return tu_choi("KHOA", "web đang khoá – bấm Mở khoá")
            sta = self.watch.state.sta_now()
            if sta["mode"] is None or sta["age_s"] > ctl_watch.STA_FRESH_S:
                return tu_choi("STATE", "không rõ trạng thái xe")
            if sta["mode"] not in ("DONE", "IDLE", "PAUSE"):
                return tu_choi("STATE", f"xe đang {sta['mode']}")
            if self.active() and sta["mode"] != "PAUSE":
                return tu_choi("LO_TRINH", "đang có lộ trình chạy")
            res = self.watch.client.set_pose(x_mm, y_mm, th_deg)
            if res["ok"]:
                self.state.pose_xac_nhan()
        log.warning("web pose %s %s %s -> %s", x_mm, y_mm, th_deg, "OK" if res["ok"] else res["ma_loi"])
        return res

    def toc_do(self):
        """Ô "Tốc độ": số xe đang dùng, trần `vmax` (chưa nghe xe báo thì mặc định của firmware), đang khoá?"""
        s = self.state.route_now()
        return {"mm_s": s["v_dat"], "tran": s["vmax"] or V_XE_MAX_MD, "tran_md": V_XE_MAX_MD, "ly": self._khoa_dat()[1],
                "khoa": self.active() or s["mode"] in ("RUN", "PAUSE") or self.watch.snapshot()["theo_doi"]}

    def _khoa_dat(self):
        """(mã, lý do) không đặt được tốc độ / acc / dec và không gõ được góc xoay; ("", "") = được. Lượt chạy gồm cả lúc PAUSE, đứng chờ ở
        mốc, đếm ngược Tự né, nghỉ giữa hai vòng."""
        with self._lk:
            r = self._r if self._r and self._r["chay"] else None
            leg = (r and r["leg"]) or {}
            if r:
                return "LO_TRINH", ("đang chờ Tự né" if r.get("ne") else "lượt chạy đang PAUSE" if r["tam_dung"]
                                    else "đang chờ ở mốc" if leg.get("cho") else "đang nghỉ giữa hai vòng" if leg.get("nghi") is not None
                                    else "xe đang xoay tại chỗ" if r.get("quay") else "đang có lượt chạy")
        sta = self.watch.state.sta_now()
        if sta["mode"] is None or sta["age_s"] > ctl_watch.STA_FRESH_S:
            return "STATE", "mất liên kết với xe"
        if sta["mode"] not in ("IDLE", "DONE", "READY"):
            return "STATE", f"xe đang {sta['mode']}"
        return ("STATE", "chờ xong lệnh trước") if self.watch.snapshot()["theo_doi"] else ("", "")

    def _dat(self, nhat_ky, gui):
        """Gửi một lệnh chữ đổi thông số khi xe không có lượt chạy. `gui(client)` -> kết quả của esp_ctl."""
        with self._gate:
            ma, ly = self._khoa_dat()
            res = {"ok": False, "ma_loi": ma, "info": ly, "da_gui": False} if ly else gui(self.watch.client)
        log.warning("web %s -> %s", nhat_ky, "OK" if res["ok"] else res["ma_loi"])
        return res

    def dat_gia_toc(self, ten, so):
        """Ô acc / dec (người dùng yêu cầu 2026-12-29); `so` = None: về mặc định."""
        return self._dat(f"{ten} {'def' if so is None else so}", lambda c: c.set_gia_toc(ten, so))

    def dat_quay(self, do_s):
        """Ô "Tốc độ quay" (°/s) của nút "Xoay tại chỗ", chỉ trong RAM của xe; None = về mặc định. Trần theo số xe báo."""
        w = self.state.route_now()["tay_w"]
        if w is None:
            return {"ok": False, "ma_loi": "UNK", "info": "firmware cũ, cần bản 1.8.5-quay", "da_gui": False}
        if do_s is not None and do_s > w["tran"]:
            return {"ok": False, "ma_loi": "RANGE", "info": f"quá trần của xe ({w['tran']} °/s)", "da_gui": False}
        return self._dat(f"wtay {'def' if do_s is None else do_s}", lambda c: c.set_quay(do_s))

    def ve_200(self):
        """Nút "Về 200": `vmax def`, xe xác nhận rồi mới `v 200`."""
        return self._dat("vmax def, v %d" % V_XE_MAX_MD, lambda c: self._tran_roi_v(c, None, V_XE_MAX_MD))

    @staticmethod
    def _tran_roi_v(c, tran, v):
        """Đổi trần trước. Trần chưa được xe xác nhận đúng số thì KHÔNG gửi `v`."""
        t = c.set_vmax(tran)
        if t["ok"] and t["so"] != v:
            t = dict(t, ok=False, ma_loi="SAI_SO", info=f"xe báo trần {t['so']} mm/s")
        if not t["ok"]:
            return dict(t, info=f"xe chưa đổi trần ({t['info']}), KHÔNG gửi tốc độ")
        res = dict(c.set_v(v), tran=t["so"], tran_luu=t["luu"])
        return res if res["ok"] else dict(res, info=f"trần đã là {t['so']} mm/s nhưng tốc độ CHƯA đổi ({res['info']})")

    def dat_v(self, mm_s, nang_tran=False):
        """Ô "Tốc độ" (người dùng duyệt 2026-12-24): chỉ khi KHÔNG có lượt chạy, để cả lượt giữ một tốc độ. Không xét khoá
        "Mở khoá": lệnh `v` không làm xe chạy. Quá trần `vmax` của xe thì đòi `nang_tran` (trang đã hỏi lại), đổi trần trước. Lệnh `v` gõ ở terminal không đi qua đây và không bị chặn."""
        def gui(c):
            tran = self.toc_do()["tran"]
            if mm_s <= tran:
                return c.set_v(mm_s)
            if not nang_tran:
                return {"ok": False, "ma_loi": "QUA_TRAN", "info": f"quá trần của xe ({tran} mm/s)", "da_gui": False}
            return self._tran_roi_v(c, mm_s, mm_s)
        return self._dat(f"v {mm_s}", gui)

    def command(self, name, owner, *args):
        """GOTO đơn / GO / PAUSE / STOP của người dùng."""
        if name in ("PAUSE", "GO"):                      # STOP: cancel() bỏ luôn đếm ngược
            with self._lk:
                if self._r:                              # PAUSE tay luôn thắng, kể cả khi ToF vừa dừng xe chưa kịp đếm
                    self._r["ne_cam"] = name == "PAUSE"
            self.ne_huy(f"người dùng bấm {name}")
        dung = ""                                        # lộ trình bị lệnh này dừng ở đâu (cho băng thông báo)
        if name == "STOP":
            cho_nao = self._dang_o()
            if self.cancel("người dùng bấm STOP"):       # huỷ TRƯỚC khi gửi
                dung = cho_nao
            else:
                with self._lk:                           # STOP lần nữa: POSE phải mới hơn lần này
                    if self._td:
                        self._td["n0"] = self.state.n_pose
        if name == "GO" and not self.watch.khoa:
            tu_choi = self._xet_go()
            if tu_choi:
                return tu_choi
        with self._gate:
            if name == "GOTO" and self.active():
                return {"ok": False, "ma_loi": "LO_TRINH", "info": "dang co lo trinh chay", "da_gui": False}
            if name == "PAUSE":
                cho_nao = self._dang_o()
                with self._lk:
                    nghi = self._resting(self._r)
                    cho = bool(self._r and self._r["chay"] and self._r["leg"] and self._r["leg"].get("cho"))
                if nghi:                                # xe đang đứng giữa hai vòng: không được tự chạy tiếp
                    dung = cho_nao if self.cancel("người dùng bấm PAUSE lúc nghỉ giữa hai vòng") else ""
                elif cho:
                    dung = cho_nao if self.cancel("người dùng bấm PAUSE lúc xe đứng chờ ở mốc / điểm rẽ") else ""
            if name == "GOTO":
                self._doan = None                       # đích thẳng, không phải đoạn đã lập
            res = self.watch.execute(name, owner, *args)
            if name == "PAUSE" and is_nak(res) and self.active():
                dung = self._pause_bi_nak(res)          # còn giữ _gate: không chặng nào kịp chen vào
            if dung:
                res = dict(res, lt_dung=dung)
            if name == "STOP" and res["ok"]:
                self._doan = None                       # ESP bỏ đường cũ
        if name == "PAUSE":
            da_dung = res["ma_loi"] == "STATE"            # ESP chỉ trả mã này khi không ở RUN
            self.note("Người dùng bấm PAUSE: " + ("ESP ACK" if res["ok"] else "ESP báo xe không ở trạng thái chạy (STATE)"
                      if da_dung else f"LỖI {res['ma_loi']}"), not (res["ok"] or da_dung))
        elif name == "STOP":
            self.note("Người dùng gửi STOP: " + ("ESP ACK – web đã khoá lệnh" if res["ok"]
                      else f"LỖI {res['ma_loi']} – web CHƯA khoá"), not res["ok"])
        if name != "PAUSE" and is_nak(res):
            self.cancel(f"{name} bị NAK {res['ma_loi']}")
        return res

    # ---------- "Ra khỏi biên" (thử nghiệm, 26/12/2026): CHỈ nút của người dùng gọi, lộ trình không bao giờ gọi ----------
    def thoat_khoa(self):
        """Firmware trên xe đã trả NAK UNK cho EXIT: không gửi lại tới khi ESP khởi động lại. "" = chưa thấy gì."""
        return EXIT_CU if self._exit_unk is not None and self._exit_unk == self.state.route_now()["boot_n"] else ""

    def thoat(self, owner):
        """Gửi EXIT đúng MỘT lần (người gọi đã xét vị trí + hộp xác nhận). Lộ trình đang PAUSE thì huỷ trước, giữ tiến độ."""
        def tu_choi(ma, info):
            return {"ok": False, "ma_loi": ma, "info": info, "da_gui": False}
        with self._gate:
            if self.watch.khoa:
                return tu_choi("KHOA", "web dang khoa lenh")
            cu = self.thoat_khoa()
            if cu:
                return tu_choi("UNK", cu)
            sta = self.state.sta_now()
            if sta["mode"] not in ("IDLE", "DONE", "PAUSE") or sta["age_s"] > ctl_watch.STA_FRESH_S:
                return tu_choi("STATE", "xe đang chạy hoặc không rõ trạng thái")
            if self.active() and sta["mode"] != "PAUSE":
                return tu_choi("LO_TRINH", "dang co lo trinh chay")
            self.cancel("người dùng bấm Ra khỏi biên")
            self._doan = None                           # ESP bỏ đường cũ
            boot = self.state.route_now()["boot_n"]
            res = self.watch.execute("EXIT", owner)
            if res["ma_loi"] == "UNK":
                self._exit_unk = boot
                res = dict(res, info=EXIT_CU)
        self.note("Ra khỏi biên: " + (f"ESP nhận, dự kiến đi {res['info']} mm" if res["ok"]
                  else f"KHÔNG chạy, {res['ma_loi']}" + (f" – {EXIT_CU}" if res["ma_loi"] == "UNK" else "")), not res["ok"])
        return res

    def cho_het_run(self):
        """ESP vừa trả NAK STATE (không ở RUN) mà $STA trong tay còn ghi RUN: chờ khung mới."""
        han = time.monotonic() + DUNG_CHO_S
        while self.state.sta_now()["mode"] == "RUN" and time.monotonic() < han:
            time.sleep(0.02)

    def _pause_bi_nak(self, res):
        """PAUSE bị NAK khi lộ trình còn chạy (vd khe ngay sau DONE ở mốc): dừng lộ trình như lúc đang chờ ở mốc.
        Đang giữ `_gate`. Xe đã PAUSE sẵn thì lộ trình đang tạm dừng, không gửi chặng nào: giữ để GO đi tiếp được."""
        if res["ma_loi"] == "STATE":
            self.cho_het_run()
        sta = self.state.sta_now()
        if sta["mode"] == "PAUSE" and sta["age_s"] <= ctl_watch.STA_FRESH_S:
            return ""
        cho_nao = self._dang_o()
        return cho_nao if self.cancel(f"người dùng bấm PAUSE, ESP trả NAK {res['ma_loi']} – dừng {cho_nao or 'xoay tại chỗ'}") else ""

    def _dang_o(self):
        """Lộ trình đang ở đâu: "tại mốc b" / "tại điểm rẽ trước mốc b" / "trên đường tới mốc b"; "" = không chạy."""
        s = self.state.route_now()
        with self._lk:
            r = self._r
            if not r or not r["chay"] or r.get("quay"):
                return ""
            leg, k = r["leg"], r["da_toi"]
            ten = (lambda n: "ô đích") if r.get("ngay") else (lambda n: f"mốc {nhan(n)}")
            if leg is None:                              # giữa hai chặng: chặng trước xong, chặng kế chưa gửi
                if k and r["vua_toi"] == (r["diem"][k - 1]["i"], r["diem"][k - 1]["j"]):
                    return "tại " + ten(k - 1)
                return ("tại điểm rẽ trước " if r["vua_toi"] else "trước khi tới ") + ten(k)
            c, q = leg.get("cho"), leg.get("quet")
            re_ = (c or q)["tiep"] == "re" if c or q else bool(leg.get("re"))
            if leg["turn"] is not None or c or leg["nghi"] is not None or s["done_n"] > leg["done0"]:
                return ("tại điểm rẽ trước " if re_ else "tại ") + ten(k)
            return "trên đường tới " + ten(k)

    def _xet_go(self):
        """GO sau PAUSE đi tiếp ĐƯỜNG CŨ của ESP: xe đã rời đoạn đó thì có thể cắt chướng ngại."""
        doan = self._doan
        if doan is None:
            return None
        vt, why = self._vi_tri()
        if why:                                         # không kiểm được: không gửi, lộ trình còn nguyên
            self.note(f"KHÔNG gửi GO: {why}")
            return {"ok": False, "ma_loi": "LECH", "info": why, "da_gui": False}
        d = lap_duong.cach_doan(vt, *doan)
        if d <= lap_duong.LECH_DOAN_MM:
            return None
        why = (f"xe lệch đoạn đang đi {d:.0f} mm (> {lap_duong.LECH_DOAN_MM} mm), đường cũ có thể cắt chướng ngại"
               " – bấm STOP, POSE rồi Chạy mốc hiện tại")
        self.note(f"TỪ CHỐI GO: {why}")
        self.cancel("GO bị từ chối: xe lệch đoạn đang đi")
        return {"ok": False, "ma_loi": "LECH", "info": why, "da_gui": False}

    def unlock(self):
        """Người dùng bấm nút "Mở khoá": mở khoá lệnh của web, KHÔNG gửi gì."""
        with self._gate:
            self.watch.khoa = False
        self.note("Người dùng bấm Mở khoá: mở khoá lệnh của web (không gửi gì)", False)

    def user_cancel(self, owner):
        """Nút "Huỷ lộ trình" → (đã huỷ?, trả lời PAUSE | None nếu không gửi).

        ESP trả NAK cho PAUSE (bản 1.4.0): KHÔNG huỷ, lộ trình vẫn chạy."""
        res = None
        with self._gate:                          # không chặng nào chen vào giữa PAUSE và huỷ
            if not self.active():
                return False, None
            if self._maybe_running():
                res = self.watch.execute("PAUSE", owner)
                if is_nak(res):
                    why = f"ESP từ chối PAUSE (NAK {res['ma_loi']})"
                    with self._lk:
                        r = self._r
                    self.note(f"KHÔNG huỷ được lộ trình: {why} – lộ trình VẪN chạy")
                    self._row(r, "HUY_BI_TU_CHOI", ly_do=why)
                    return False, res
            huy = self.cancel("người dùng bấm Huỷ lộ trình")
        return huy, res

    def _maybe_running(self):
        """False CHỈ khi $STA còn mới, đã phản ánh GOTO chặng này, và không phải RUN."""
        s = self.state.route_now()
        with self._lk:
            leg = self._r and self._r["leg"]
        if s["sta_t"] is None or self._clock() - s["sta_t"] > ctl_watch.STA_FRESH_S:
            return True
        if leg and (leg["t_ack"] is None or s["sta_t"] < leg["t_ack"] + STA_LAG_S):
            return True
        return s["mode"] == "RUN"

    def chuyen_chu(self, moi, han_s=0.0, tiep=True):
        """Quyền điều khiển sang trình duyệt `moi` (2.7.0): `moi` TIẾP NỐI lộ trình đang chạy và nhịp sống.

        Giữ `_gate`: không chặng nào đang gửi dở mang chủ cũ. Không gửi gì tới xe."""
        with self._gate:
            with self._lk:
                doi = bool(self._r and self._r.get("owner") != moi)
            if doi:
                self.ne_huy("đổi người điều khiển")
            with self._lk:
                r = self._r
                chay = bool(r and r["chay"])
                if chay:
                    r["owner"] = moi
                    if tiep:
                        r["last_hb"] = self._clock()
                self.watch.chuyen_chu(moi, han_s, tiep)
        if chay and tiep:
            self.note("Lộ trình chuyển sang người điều khiển mới, chạy tiếp", False)
        return chay

    def heartbeat(self, owner):
        with self._lk:
            r = self._r
            mine = bool(owner and r and r["chay"] and r["owner"] == owner)
            if mine:
                r["last_hb"] = self._clock()
            return mine

    # ---------- gửi chặng ----------
    def _send_leg(self, rid, ne=None):
        """Gửi GOTO kế tiếp tới mốc da_toi: mốc đó, hoặc điểm rẽ trên đường né chướng ngại.

        `ne` = lần đếm ngược tự né vừa hết giờ (xe đang PAUSE): lượt này thấy mọi ô tự động có tới lúc này; không có
        đường thì giữ PAUSE thay vì huỷ. Vật nằm đúng ô mốc đang tới: gửi tới mốc kế (chỉ đổi `da_toi` khi có đường)."""
        with self._gate:
            with self._lk:
                r = self._r
                if not r or r["id"] != rid or not r["chay"]:
                    return None
                k = r["da_toi"]
                owner, last_hb = r["owner"], r["last_hb"]
                ban_do, vua_toi, khung, t0 = r["ban_do"], r["vua_toi"], r.get("khung"), r.get("t0")
            bo = []                                     # các mốc bỏ qua vì bị ô ToF chặn (chỉ khi bật Tự né)
            if ne is not None:
                if not self._ne_nhan(r, ne):
                    return None
                vua_toi, t0 = None, time.time()
                k, bo, why_ne = self._ne_vat_moc(r, ne, k)
            else:
                with self._lk:
                    r["ne_cam"] = False
                if not r["ngay"] and self._ne_cfg(ban_do)["bat"]:
                    tac = self._tac(ban_do, khung, t0, r["diem"], r)
                    n = self._qua(r["diem"], k, tac)
                    bo = list(range(k, n))
                    if n >= len(r["diem"]):
                        self._het_moc(rid, r, bo, tac)
                        return None
                    k = n
            cell = r["diem"][k]
            moc_o = (cell["i"], cell["j"])
            o, doan = moc_o, None
            thay = tuple(ne["vat"]["o"]) if ne is not None and ne["vat"]["o"] else None
            bd, why = self._chan(ban_do, khung, t0, self._loc_tam(r, moc_o, khung, thay))
            if ne is not None and not why:
                why = why_ne or ("không có ô vật cản nào trên bản đồ" if bd is None else "")
            if not why and bd is not None:
                vt, why = self._vi_tri()
                if not why:
                    diem, _, why = lap_duong.ke_hoach(
                        bd, vt[0], vt[1], moc_o, vua_toi,
                        (self.state.route_now().get("th_mrad") or 0.0) / 1000.0 if ne is not None else None)
                    if not why:
                        o = diem[0]
                        doan = (vt, self.cell_center(*o))
                        if ne is not None:
                            why = self._ne_kiem(khung, vt, diem)
            if ne is not None:
                if why:
                    self._ne_dung(r, ne, why if not bo else f"bỏ mốc {', '.join(map(nhan, bo))}, tới mốc {nhan(k)}: {why}")
                    return None
                with self._lk:
                    r["so_re"], r["t0"] = 0, t0             # số lần né không giới hạn; ô mới có hiệu lực từ đây
            if not why and r["so_re"] >= RE_MAX:
                why = f"quá {RE_MAX} GOTO con mà chưa tới mốc"
            if why:
                self.cancel(f"không đi tiếp được tới mốc {nhan(k)}: {why}")
                return {"ok": False, "ma_loi": "CHAN", "info": why, "da_gui": False}
            re = o != moc_o
            with self._lk:
                now = self.state.route_now()
                r["so_re"] += 1
                r["da_toi"] = k
                r["leg"] = self._leg_moi(now, o, re)
                leg = r["leg"]
                self._doan = doan
            if bo and ne is None:
                self._ne_bo_moc(r, None, bo, k)
            self._row(r, "GUI_GOTO_RE" if re else "GUI_GOTO", k, o=o if re else None)
            res = self.watch.execute("GOTO", owner, *self.cell_center(*o), last_hb=last_hb)
        with self._lk:
            leg["t_ack"] = self._clock()
            self._n_log += 1
            ten = f"GOTO rẽ ({o[0]}, {o[1]}) → {nhan(k)}" if re else f"GOTO {nhan(k)} ({o[0]}, {o[1]})"
            self._log = (self._log + [{"n": self._n_log, "ten": ten,
                                       "ok": res["ok"], "ma_loi": res["ma_loi"], "info": res["info"]}])[-LOG_MAX:]
        if ne is not None:
            if res["ok"] and bo:
                self._ne_bo_moc(r, ne, bo, k)
                self._persist()
            elif res["ok"]:
                self._ne_ghi(r, ne, "ne")
            else:
                self._ne_loi(r, ne, "GOTO", res)
            return res
        if not res["ok"]:
            self.cancel(f"GOTO điểm {nhan(k)} bị NAK {res['ma_loi']}" if is_nak(res)
                        else f"GOTO điểm {nhan(k)} không được ACK ({res['ma_loi']}) – xe CÓ THỂ đang chạy")
        return res

    @staticmethod
    def _leg_moi(now, o, re):
        return {"done0": now["done_n"], "nak0": now["nak_n"], "boot0": now["boot_n"], "t_ack": None, "t_nodone": None,
                "nghi": None, "turn": None, "han": None, "wall0": now["wall_n"], "o": o, "re": re}

    def _het_moc(self, rid, r, bo, tac):
        """Xe đang đứng, mọi mốc còn lại của vòng đều bị bỏ qua: hết vòng như thường (nghỉ + xét pin nếu còn vòng)."""
        if all((m["i"], m["j"]) in tac for m in r["diem"]):
            self.cancel(MOI_MOC_CHAN)
            return
        k = len(r["diem"]) - 1
        leg = self._leg_moi(self.state.route_now(), (r["diem"][k]["i"], r["diem"][k]["j"]), False)
        leg["t_ack"] = self._clock()
        with self._lk:
            if not r["chay"]:
                return
            r["da_toi"], r["leg"] = k, leg
        self._ne_bo_moc(r, None, bo, None)
        self._advance(rid, r, leg, k, self._clock())

    def _send_turn(self, rid):
        """Xe đã tới mốc da_toi và mốc đó có góc xoay, hoặc nút "Xoay": gửi TURN (một lần).
        -> trả lời của ESP; None = lượt đã bị huỷ, không gửi."""
        with self._gate:
            with self._lk:
                r = self._r
                if not r or r["id"] != rid or not r["chay"]:
                    return None
                k = r["da_toi"]
                do, owner, last_hb = r.get("quay") or r["diem"][k]["xoay"], r["owner"], r["last_hb"]
                ten, tai = (f"TURN {ten_xoay(do)}", "") if r.get("quay") else \
                    (f"TURN {nhan(k)} {ten_xoay(do)}", f" tại mốc {nhan(k)}")
                now = self.state.route_now()
                r["leg"] = {"done0": now["turn_n"], "nak0": now["nak_n"], "boot0": now["boot_n"],
                            "t_ack": None, "t_nodone": None, "nghi": None, "turn": do, "han": None,
                            "wall0": now["wall_n"], "han_n": now["han_n"],
                            "han_s": TAY_HAN_MAX_S if r.get("quay") and abs(do) > XOAY_MAX else TURN_TIMEOUT_S}
                r["tam_dung"] = False
                leg = r["leg"]
            self._row(r, "GUI_TURN", k, xoay=(do, None, None))
            them = ("TAY",) if r.get("quay") and r.get("tay") else ()
            res = self.watch.execute("TURN", owner, mrad(do), *them, last_hb=last_hb)
        with self._lk:
            leg["t_ack"] = self._clock()
            leg["han"] = leg["t_ack"] + leg["han_s"]
            self._n_log += 1
            self._log = (self._log + [{"n": self._n_log, "ten": ten,
                                       "ok": res["ok"], "ma_loi": res["ma_loi"], "info": res["info"]}])[-LOG_MAX:]
        if not res["ok"]:
            self.cancel(f"TURN{tai} bị NAK {res['ma_loi']}" if is_nak(res)
                        else f"TURN{tai} không được ACK ({res['ma_loi']}) – xe CÓ THỂ đang quay")
        return res

    # ---------- vòng canh ----------
    def tick(self):
        self.watch.xet_quyen()
        self._xet_sat()
        s = self.state.route_now()
        now = self._clock()
        with self._lk:
            r = self._r
            if not r or not r["chay"]:
                return
            leg, rid = r["leg"], r["id"]
        self._ghi_vet()
        self._xet_toc_do(r, s)
        with self._lk:
            lost = self.watch.mat_nhip(r["last_hb"])
        if lost:
            self.cancel("mất nhịp sống của trình duyệt")
            return
        if not leg or leg["t_ack"] is None:
            return
        if r.get("tay") and leg.get("han_n") is not None and s["han_n"] > leg["han_n"]:
            leg["han_n"] = s["han_n"]                        # firmware vừa (lại) bắt đầu quay với hạn này
            leg["han_s"] = max(TURN_TIMEOUT_S, s["han"][1] / 1000.0 + TAY_THEM_S)
            leg["han"] = max(s["han"][0], leg["t_ack"]) + leg["han_s"]
        if (leg["turn"] is not None and leg["nghi"] is None and not leg.get("cho") and not r["tam_dung"]
                and now > leg["han"]):
            self.cancel(f"TURN hết giờ ({leg.get('han_s', TURN_TIMEOUT_S):.0f} s chưa thấy TURN_DONE) – xe CÓ THỂ còn đang quay")
            return
        if s["boot_n"] > leg["boot0"]:
            self.cancel("ESP khởi động lại")
        elif s["nak_n"] > leg["nak0"] or (s["wall_n"] > leg["wall0"] and not r.get("da_quet")):
            self.cancel(f"ESP trả NAK {s['nak']}")
        elif s["sta_t"] is None or s["sta_t"] < leg["t_ack"] + STA_LAG_S:
            return
        elif s["mode"] == "IDLE":
            self.cancel("xe đã STOP (IDLE)")
        elif s["mode"] == "FAULT":
            self.cancel("xe báo FAULT")
        else:
            with self._lk:
                r["pin_yeu"] |= s["err"] & PIN_YEU_MASK       # chốt: áp hồi lại cũng không xoá
            if leg["nghi"] is not None:
                self._rest(rid, r, leg, s, now)
            elif leg.get("cho"):
                self._wait(rid, r, leg, s, now)
            elif s["mode"] in ("RUN", "PAUSE"):
                self._pause_state(r, leg, s)
            elif s["mode"] == "DONE":
                if leg["turn"] is None:
                    self._leg_done(rid, r, leg, s, now)
                else:
                    self._turn_done(rid, r, leg, s, now)

    def _xet_toc_do(self, r, s):
        """Ghi tốc độ của lượt ngay khi xe báo (CSV META của lần RUN đầu). Web chỉ đổi được khi không có lượt chạy; terminal lúc nào cũng được."""
        v, cu = s["v_dat"], r.get("v")
        if r.get("quay") or not v or v == cu or s["meta_n"] <= r["meta0"]:
            return
        r["v"] = v
        t = f"tốc độ của lượt: {v:.0f} mm/s" if cu is None else f"tốc độ bị đổi giữa lượt (terminal): {cu:.0f} → {v:.0f} mm/s"
        self.note(t[0].upper() + t[1:], cu is not None)
        self._row(r, "TOC_DO", ly_do=t)

    def _pause_state(self, r, leg, s):
        dung = s["mode"] == "PAUSE"
        quay = leg["turn"] is not None
        if quay and dung:
            if s["why"] == "TIMEOUT":
                self.cancel("TURN hết giờ (ESP PAUSE vì TIMEOUT)")
                return
            leg["han"] = self._clock() + leg.get("han_s", TURN_TIMEOUT_S)     # lúc PAUSE không tính vào hạn
        with self._lk:
            doi = r["tam_dung"] != dung
            r["tam_dung"] = dung
            leg["t_nodone"] = None
            if not dung:
                r["ne"], r["ne_ly"] = None, ""
        if doi:
            self._bao_pause(r, s, dung, quay)
        if dung:
            self._ne_pause(r, leg, s, self._clock())

    def _bao_pause(self, r, s, dung, quay):
        why = s["why"] or "không rõ"
        if r.get("quay"):
            self.note(f"Xoay tại chỗ TẠM DỪNG: ESP PAUSE vì {why}" if dung else "Xoay tại chỗ: quay tiếp", dung)
        elif dung:
            self.note(f"Lộ trình TẠM DỪNG khi {'đang xoay tại' if quay else 'tới'} {nhan(r['da_toi'])}: ESP PAUSE vì {why}")
            self._row(r, "TAM_DUNG", ly_do=why)
        else:
            self._row(r, "CHAY_TIEP")

    def _leg_done(self, rid, r, leg, s, now):
        if s["done_n"] <= leg["done0"]:                  # DONE của chặng trước, hoặc mất khung PATH_DONE
            if leg["t_nodone"] is None:
                leg["t_nodone"] = now
            elif now - leg["t_nodone"] > NO_DONE_S:
                self.cancel("xe báo DONE nhưng không thấy PATH_DONE")
            return
        if s["sta_t"] < s["done_t"]:
            return
        k = r["da_toi"]
        m = r["diem"][k]
        tx, ty = self.cell_center(*leg["o"])
        xy = s["done_xy"]
        if xy:
            d = math.hypot(xy[0] - tx, xy[1] - ty)
            if d > DONE_TOL_MM:
                self.cancel(f"PATH_DONE xa mốc {nhan(k)}: cách {d:.0f} mm, ngưỡng {DONE_TOL_MM:.0f} mm "
                            f"(đích {tx};{ty}, ESP báo tới {xy[0]};{xy[1]} – có chương trình khác ra lệnh?)",
                            toi=xy)
                return
        with self._lk:
            if not r["chay"] or r["leg"] is not leg:
                return
            r["vua_toi"] = leg["o"]
            self._doan = None                            # đoạn đã đi xong, không còn gì để GO tiếp
            r["tam_dung"] = False
            if not leg["re"]:
                r["so_re"] = 0
                r["tam_qua"] |= r["tam"] & {(m["i"], m["j"])}    # vào được mốc: lượt này không tính ô ToF ở đó nữa
        if leg["re"]:                                    # điểm rẽ: không Xoay, đi tiếp tới mốc
            self._row(r, "TOI_RE", k, toi=xy, o=leg["o"])
        else:
            self._row(r, "TOI", k, toi=xy)
        self._arrived(rid, r, leg, k, now, "re" if leg["re"] else "xoay" if m.get("xoay") else "moc")

    def _arrived(self, rid, r, leg, k, now, tiep):
        """Xe vừa DONE: chờ ổn định + POSE (nếu bật) rồi mới `_continue`."""
        if self._cho is None:
            self._continue(rid, r, leg, k, now, tiep)
            return
        with self._lk:
            if not r["chay"] or r["leg"] is not leg:
                return
            leg["cho"] = {"t0": now, "on_t": None, "tiep": tiep, "bao": False}

    def _continue(self, rid, r, leg, k, t_toi, tiep):
        if tiep == "xoay":
            self._send_turn(rid)
            return
        if tiep == "re":
            with self._lk:
                if not r["chay"] or r["leg"] is not leg:
                    return
                r["leg"] = None
            self._send_leg(rid)
            return
        self._advance(rid, r, leg, k, t_toi)

    def _wait(self, rid, r, leg, s, now):
        """Đứng chờ ở mốc / điểm rẽ."""
        if s["mode"] != "DONE":
            self.cancel(f"xe đổi sang {s['mode']} lúc đứng chờ ở mốc (có chương trình khác ra lệnh?)")
            return
        c, cfg, k = leg["cho"], self._cho, r["da_toi"]
        t_on = cfg["t_on_ms"] / 1000.0
        since, p = s["still_since"], s["pose"]
        yen = since is not None and p is not None and now - p[2] <= ODO_MOI_S
        if c["on_t"] is not None and (not yen or since > c["on_t"]):
            c["on_t"] = None                             # xe nhúc nhích lại: đếm lại từ đầu
        if c["on_t"] is None:
            if yen and now - max(since, c["t0"]) >= t_on - 1e-9:
                c["on_t"] = now
            elif not c["bao"] and now - c["t0"] > CHO_LAU_S:
                c["bao"] = True
                self.note(f"Mốc {nhan(k)}: {CHO_LAU_S:.0f} s chưa đứng yên ổn định (hoặc mất $ODO) – vẫn chờ")
            return
        co = s["fix_t"] is not None and s["fix_t"] > c["on_t"]
        if not co and now - c["on_t"] < cfg["t_max_ms"] / 1000.0 - 1e-9:
            return
        if not co and self._quet(rid, r, leg, s, c):
            return                                       # đang quay tìm tag (hoặc lộ trình đã huỷ)
        q = leg.get("quet")
        t_toi = q["t_toi"] if q else c["t0"]             # lúc tới mốc (nghỉ giữa vòng tính từ đó)
        cho_on = round((c["on_t"] - c["t0"]) * 1000)
        cho_pose = round(((s["fix_t"] if co else now) - c["on_t"]) * 1000)
        d = {"cho_on_dinh_ms": cho_on, "cho_pose_ms": cho_pose, "co_pose": int(co)}
        chu = ""
        if co:
            d["loai_pose"] = s["fix_kind"]
            info = self._pose_info(s["fix_seq"]) if self._pose_info and s["fix_seq"] is not None else None
            if info:
                d["tag_id"] = "+".join(str(i) for i, _ in info["tags"])
                d["tin_cay"] = f"{info['conf']:.2f}"
                d["khoang_cach_m"] = "+".join(f"{m:.2f}" for _, m in info["tags"])
                chu = f" (ID {d['tag_id']}, {d['khoang_cach_m']} m, tin cậy {d['tin_cay']})"
        ten = f"điểm rẽ → {nhan(k)}" if c["tiep"] == "re" else f"Mốc {nhan(k)}"
        o = leg["o"] if c["tiep"] == "re" else None
        self._row(r, "CO_POSE" if co else "NOFIX", k, o=o, cho=d)
        self.note(f"{ten}: ổn định {cho_on} ms, " + (f"POSE {s['fix_kind']} sau {cho_pose} ms{chu}" if co
                  else f"NOFIX sau {cho_pose} ms – đi tiếp"), not co)
        leg["cho"] = leg["quet"] = None
        self._continue(rid, r, leg, k, t_toi, c["tiep"])

    # ---------- quét tag khi dừng ----------
    def _quet(self, rid, r, leg, s, c):
        """Lần chờ vừa hết giờ không có POSE: quay tới tag kế. True = đã gửi TURN (hoặc đã huỷ lộ trình);
        False = không còn gì để quét, người gọi ghi NOFIX và đi tiếp."""
        if self._quet_tag is None or c["tiep"] == "xoay" or self._cho["t_max_ms"] <= 0:
            return False
        x, y, th = s["pose"][0], s["pose"][1], s["th_mrad"]
        q = leg.get("quet")
        if q is None:
            try:
                if not self._quet_bat():
                    return False
            except Exception:
                log.exception("khong doc duoc cong tac quet tag")
                return False
            tam = self._quet_r() if self._quet_r else cho_pose.QUET_R_MAC_DINH
            q = {"con": list(self._quet_tag.tag_gan(x, y, tam)), "tiep": c["tiep"], "t_toi": c["t0"], "tag": None,
                 "tam": tam}
            log.info("quet tag: pham vi %.1f m, %d tag trong pham vi", tam, len(q["con"]))
        k = r["da_toi"]
        ten = f"điểm rẽ → {nhan(k)}" if q["tiep"] == "re" else f"Mốc {nhan(k)}"
        while q["con"]:
            tid, d = q["con"].pop(0)
            goc = self._quet_tag.quay_toi(tid, x, y, th)
            if not goc:                                  # None: không lọt khung; 0: vừa chờ ở hướng này rồi
                continue
            res = self._send_quet(rid, r, leg, q, tid, goc)
            if res is None:
                return True
            do = math.degrees(goc / 1000.0)
            if res["ok"]:
                self.note(f"{ten}: chưa có POSE, xoay {do:+.0f}° tìm tag ID {tid} ({d:.2f} m, phạm vi {q['tam']:.1f} m)", False)
                return True
            if res["ma_loi"] == "WALL":
                self.note(f"{ten}: ESP NAK WALL khi xoay tìm tag ID {tid} – bỏ tag này")
                self._row(r, "QUET_BO", k, ly_do=f"ID {tid}: NAK WALL")
                with self._lk:
                    leg["turn"] = None
                continue
            self.cancel(f"TURN quét tag ID {tid} bị NAK {res['ma_loi']}" if is_nak(res)
                        else f"TURN quét tag ID {tid} không được ACK ({res['ma_loi']}) – xe CÓ THỂ đang quay")
            return True
        leg["quet"] = q if q["tag"] is not None else None
        return False

    def _send_quet(self, rid, r, leg, q, tid, goc):
        """Gửi một TURN quét (`goc` mrad). None = lượt chạy đã đổi, không gửi."""
        with self._gate:
            do = round(math.degrees(goc / 1000.0), 1)
            with self._lk:
                if r["id"] != rid or not r["chay"] or r["leg"] is not leg:
                    return None
                owner, last_hb = r["owner"], r["last_hb"]
                now = self.state.route_now()
                q["tag"] = tid
                r["da_quet"] = True
                r["tam_dung"] = False
                leg.update(done0=now["turn_n"], nak0=now["nak_n"], wall0=now["wall_n"], boot0=now["boot_n"],
                           t_ack=None, t_nodone=None, turn=do, turn_mrad=goc, han=None, cho=None, quet=q)
            self._row(r, "GUI_QUET", xoay=(do, None, None), ly_do=f"pham vi {q['tam']:.1f} m")
            res = self.watch.execute("TURN", owner, goc, last_hb=last_hb)
        with self._lk:
            leg["t_ack"] = self._clock()
            leg["han"] = leg["t_ack"] + TURN_TIMEOUT_S
            self._n_log += 1
            self._log = (self._log + [{"n": self._n_log, "ten": f"TURN quét ID {tid} {do:+.0f}°",
                                       "ok": res["ok"], "ma_loi": res["ma_loi"], "info": res["info"]}])[-LOG_MAX:]
        return res

    def _turn_done(self, rid, r, leg, s, now):
        if s["turn_n"] <= leg["done0"]:                  # chưa có TURN_DONE (hoặc mất khung)
            if leg["t_nodone"] is None:
                leg["t_nodone"] = now
            elif now - leg["t_nodone"] > NO_DONE_S:
                self.cancel("xe báo DONE nhưng không thấy TURN_DONE")
            return
        if s["sta_t"] < s["turn_t"]:
            return
        k, do = r["da_toi"], leg["turn"]
        req, act, err = s["turn"]
        q = leg.get("quet")
        yc = leg["turn_mrad"] if q else mrad(do)
        if None in (req, act, err) or abs(req - yc) > 1:
            self.cancel(f"TURN_DONE{'' if r.get('quay') else f' tại mốc {nhan(k)}'} không khớp lệnh (yêu cầu {yc} mrad, ESP báo {req} – "
                        "có chương trình khác ra lệnh?)")
            return
        if r.get("quay"):
            with self._lk:
                if not r["chay"] or r["leg"] is not leg:
                    return
                r.update(chay=False, tam_dung=False, xong=True, leg=None)
            self.note(f"Xoay tại chỗ {ten_xoay(do)}: XONG, quay thực {math.degrees(act / 1000.0):+.1f}°", False)
            return
        self._row(r, "QUET_XONG" if q else "XOAY_XONG", k,
                  xoay=(do, math.degrees(act / 1000.0), math.degrees(err / 1000.0)))
        leg["turn"] = None
        self._arrived(rid, r, leg, k, now, q["tiep"] if q else "moc")

    def _advance(self, rid, r, leg, k, now):
        """Xong mốc k (tới nơi, và xoay xong nếu có): sang chặng kế / nghỉ giữa vòng / kết thúc.
        `now` = lúc xe DONE (nghỉ giữa vòng tính từ đó, gồm cả lúc chờ POSE)."""
        with self._lk:
            if not r["chay"]:
                return
            r["da_toi"] += 1
            r["tam_dung"] = False
            het_vong = r["da_toi"] >= len(r["diem"])
            nghi = het_vong and (r["so_vong"] == LIEN_TUC or r["vong"] < r["so_vong"])
            if nghi:
                leg["nghi"] = now + ROUND_REST_S
                leg["turn"] = None
            else:
                r["leg"] = None
                if het_vong:
                    r.update(chay=False, xong=True)
        if nghi:
            self._row(r, "XONG_VONG", k)
        elif het_vong:
            self._row(r, "HOAN_THANH", k)
            self.note(f"Lộ trình XONG ({r['so_vong']} vòng)", False)
            self._ne_tong(r)
        self._persist()
        if not het_vong:
            self._send_leg(rid)

    def _rest(self, rid, r, leg, s, now):
        """Đứng giữa hai vòng: hết giờ nghỉ thì xét pin rồi mới gửi mốc đầu của vòng kế."""
        if s["mode"] != "DONE":
            self.cancel(f"xe đổi sang {s['mode']} lúc nghỉ giữa hai vòng (có chương trình khác ra lệnh?)")
            return
        if now < leg["nghi"] or now - s["sta_t"] > ctl_watch.STA_FRESH_S:
            return
        if r["pin_yeu"]:
            self.cancel(f"pin yếu (cờ $STA {r['pin_yeu']:X}): dừng sau vòng {vong_tren(r['vong'], r['so_vong'])}",
                        su_kien="DUNG_PIN_YEU")
            return
        with self._lk:
            if not r["chay"] or r["leg"] is not leg:
                return
            r["vong"] += 1
            r["da_toi"] = 1                              # đang đứng ở mốc đầu (= mốc cuối)
            r["leg"] = None
        self._persist()
        self._send_leg(rid)

    # ---------- vòng đời ----------
    def start(self):
        if self._th is None:
            self._th = threading.Thread(target=self._run, name="ctl-lotrinh", daemon=True)
            self._th.start()
        return self

    def stop(self):
        self._stop.set()
        if self._th is not None:
            self._th.join(2.0)
            self._th = None

    def _run(self):
        while not self._stop.wait(ctl_watch.TICK_S):
            try:
                self.tick()
            except Exception:
                log.exception("loi vong lo trinh")
                self.cancel("lỗi trong pi_map")
