"""Agvtest - menu chay phep thu chuong 5, hieu chinh camera va kich ban quay video (chi phia Pi).

Moi muc in ra TRUOC cac lenh SE GUI, phai bam Enter moi chay. Chi noi ~/agv_link/esp.sock nhu Agvterm
(dung chung agvterm.translate / agvterm.noi - KHONG mo cong serial thu hai, khong go lenh tu do).
Ket qua moi luot ghi mot dong vao data/<ngay>/agvtest_<HHMMSS>.csv (kich ban video: video_<HHMMSS>.csv).

Ba nhom muc:
  - "Phep thu chuong 5": nhu truoc (toa do o cua BAN DO MAC DINH).
  - "Hieu chinh camera" (2026-12-20): dat xe tay o 6-8 diem, moi diem ghi 5 s quan sat tag, roi giai
    binh phuong toi thieu co trong so + Huber ra camera_extrinsic. Chay voi `fix off`, tra lai trang
    thai fix cu khi xong. KHONG gui lenh chay xe.
  - "Kich ban video" (2026-12-20): cac canh quay V0..V6. Moc va chang doc TU BAN DO DANG DUNG cua
    pi_map (khung chay + hinh chuong ngai), khong viet cung.

AN TOAN: thoat giua chung, Ctrl+C va het gio cho -> LUON gui `stop`. Dung khan cap van la cong tac pin.
"""
import csv
import os
import re
import select
import socket
import sys
import termios
import time
import tty as ttymod

_PI_LINK = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
if _PI_LINK not in sys.path:
    sys.path.append(_PI_LINK)

from agvlink import agvterm                                     # noqa: E402  (noi / translate / Seq)
from agvlink.help_fmt import make_parser                        # noqa: E402

PHIEN_BAN = agvterm.PHIEN_BAN
CHO_MAC_DINH_S = 60.0        # het gio cho -> gui `stop`, muc tinh la KHONG DAT
CHO_VTEST_S = 300.0          # `vtest floor` quet nhieu muc toc do nen lau hon; van gui `stop` khi het gio
CHO_CHANG_S = 90.0           # mot chang cua kich ban video (co the dai 2,7 m + cho POSE o moc)
NHIP_TRANG_THAI_S = 0.5      # nhip ve lai dong trang thai khi dang cho

NHOM_C5 = "Phep thu chuong 5"
NHOM_HC = "Hieu chinh camera"
NHOM_VIDEO = "Kich ban video"
NHOM = (NHOM_C5, NHOM_HC, NHOM_VIDEO)

PIN3S_CANH_BAO_MV = 11100    # canh bao truoc khi quay: pin 3S duoi 11,1 V thi dong co yeu dan giua canh
V_VIDEO_MM_S = 140           # toc do cac canh chay thuong
V_VIDEO_CHAM_MM_S = 90       # canh "can va cham": chay cham cho an toan nguoi gat can

# Tam o 250 mm cua BAN DO MAC DINH (goc i = 0 tai x = -1510, j = 0 tai y = -1000) - dung so nay vi cac
# moc nguoi dung chot deu theo no: o (2,4) = (-885; 125), o (9,4) = (865; 125).
O_MM, O_X0_MM, O_Y0_MM = 250, -1510, -1000


def tam_o(i, j):
    return O_X0_MM + O_MM * i + O_MM // 2, O_Y0_MM + O_MM * j + O_MM // 2


# ------------------------------------------------------------------ trang thai xe (chi doc khung)
class TrangThai:
    """Gom khung ESP32 thanh dong trang thai. Thuan: `nap(dong)`, khong socket, khong file."""

    _TOF = re.compile(r"tof[^0-9-]*(-?\d+)\s*mm", re.I)
    _TOF_LOC = re.compile(r"trung vi \d+ mau = (-?\d+) mm", re.I)
    # `fix` / `info` in "fix on" | "fix off"; dong HUONG DAN in "fix on|off" -> phai loai bang (?![|\w])
    _FIX = re.compile(r"\bfix (on|off)(?![|\w])", re.I)

    def __init__(self):
        self.mode = None
        self.pose = None          # (x_mm, y_mm, th_do)
        self.mv3s = None          # pin 3S (mV) tu $PWR truong 5
        self.tof_mm = None        # chi co khi firmware vua in mot dong $LOG co so ToF
        self.evt = []             # ($EVT) cac su kien tu luc dat lai
        self.fix = None           # "on" / "off" theo dong $LOG cua lenh `fix` (None = chua hoi)
        self.phong = None         # ($EVT,ROOM) (ten, ma) phong nap kem trong firmware
        self.so_run = 0           # so lan $STA chuyen SANG RUN - de biet xe da thuc su chay chua

    def dat_lai(self):
        self.evt = []

    def nap(self, dong):
        d = dong.strip()
        if not d.startswith("$"):
            return
        than = d.split("*")[0][1:]
        o = than.split(",")
        ten = o[0]
        if ten == "STA" and len(o) >= 3:
            if o[2] == "RUN" and self.mode != "RUN":
                self.so_run += 1
            self.mode = o[2]
        elif ten == "ODO" and len(o) >= 5:
            try:
                self.pose = (int(o[2]), int(o[3]), int(o[4]) / 1000.0 * 180.0 / 3.141592653589793)
            except ValueError:
                pass
        elif ten == "PWR" and len(o) >= 6:
            self.mv3s = int(o[5]) if o[5].strip().lstrip("-").isdigit() else None
        elif ten == "EVT" and len(o) >= 3:
            self.evt.append(",".join(o[2:]))
            if o[2] == "ROOM" and len(o) >= 5:
                self.phong = (o[3], o[4])
        elif ten == "LOG":
            m = self._TOF_LOC.search(than) or self._TOF.search(than)
            if m:
                self.tof_mm = int(m.group(1))
            m = self._FIX.search(than)
            if m:
                self.fix = m.group(1).lower()

    def dong(self):
        p = "pose —" if not self.pose else "pose %+5d %+5d mm %+6.1f°" % self.pose
        pin = "pin3S —" if self.mv3s is None else "pin3S %.2f V" % (self.mv3s / 1000.0)
        tof = "ToF —" if self.tof_mm is None else "ToF %d mm" % self.tof_mm
        return "[%s]  %s  %s  %s" % (self.mode or "—", p, pin, tof)


# ------------------------------------------------------------------ dieu kien ket thuc
class Lat:
    """Xem trang thai nhung CHI thay $EVT CHUA bi buoc `cho` truoc do dung, va biet xe DA chay chua.

    Hai cho sai neu doc thang `TrangThai`: (1) chang sau cua lo trinh an $EVT,PATH_DONE cua chang
    truoc -> ket thuc ngay; (2) `$STA` con dong DONE cu tu luot chay truoc -> coi nhu da ve dich
    trong khi xe vua moi bat dau chay. `n0` / `run0` do `chay_muc` giu va chi tien khi mot buoc `cho`
    ket thuc, nen su kien ve trong luc chuyen buoc KHONG bi mat."""

    def __init__(self, st, n0=0, run0=0):
        self._st, self._n0, self._run0 = st, n0, run0

    def __getattr__(self, k):
        return getattr(self._st, k)

    @property
    def evt(self):
        return self._st.evt[self._n0:]

    @property
    def da_chay(self):
        return self._st.so_run > self._run0


def tien_evt(st, n0, su_kien):
    """Chi so $EVT ke tiep sau su kien vua lam buoc `cho` ket thuc (su kien do coi nhu DA DUNG)."""
    for k in range(n0, len(st.evt)):
        if st.evt[k] == su_kien:
            return k + 1
    return n0


def _da_chay(st):
    """Buoc `cho` luon chay qua `Lat`; goi thang TrangThai (test / tuong thich) thi coi nhu da chay."""
    return getattr(st, "da_chay", True)


def ket_thuc_nav(st):
    """DONE / PAUSE / IDLE / FAULT -> (xong, su kien). Dung cho cac muc chay xe."""
    for e in st.evt:
        if e.startswith("PAUSE") or e.startswith("PATH_DONE"):
            return True, e
    if st.mode in ("DONE", "FAULT", "IDLE") and _da_chay(st):
        return True, "STA " + st.mode
    return False, ""


def ket_thuc_pause(why):
    """Chi nhan PAUSE dung ly do (muc ToF / pin): PAUSE khac van la ket thuc nhung KHONG DAT."""
    def f(st):
        for e in st.evt:
            if e.startswith("PAUSE"):
                return True, e
        if st.mode in ("DONE", "FAULT", "IDLE") and _da_chay(st):
            return True, "STA " + st.mode
        return False, ""
    f.can = "PAUSE," + why
    return f


def ket_thuc_pose_fix(n=2):
    """Cho du `n` khung POSE duoc firmware AP (`$EVT,POSE_FIX`). PAUSE / FAULT van ket thuc (KHONG DAT)."""
    def f(st):
        so = sum(1 for e in st.evt if e.startswith("POSE_FIX"))
        if so >= n:
            return True, "POSE_FIX x%d" % so
        for e in st.evt:
            if e.startswith("PAUSE"):
                return True, e
        if st.mode == "FAULT":
            return True, "STA FAULT"
        return False, ""
    f.can = "POSE_FIX"
    return f


def ket_thuc_vtest(st):
    """`vtest floor` xong khi co dong $LOG 'XONG' (hoac bi dung)."""
    for e in st.evt:
        if e.startswith("PAUSE"):
            return True, e
    return False, ""


# ------------------------------------------------------------------ cac muc
class Muc:
    """Mot phep thu / canh quay.

    `buoc` = day cac buoc:
      ("gui", lenh)             gui mot lenh (qua agvterm.translate; lenh la thi DUNG + `stop`)
      ("ngu", giay)             doc khung, khong gui gi
      ("cho", ham, giay[, dung_som])  cho dieu kien; het gio -> `stop`, muc KHONG DAT.
                                dung_som = True: su kien sai (PAUSE khac ly do / FAULT) thi `stop` va
                                BO cac buoc con lai (kich ban video: khong gui not cac chang sau)
      ("in", chu)               in mot dong (canh bao giua chung, vd "dat vat chan NGAY BAY GIO")
      ("kiem", ham)             ham(st) -> (dat, chu): ghi chu vao ket qua, sai thi muc KHONG DAT
      ("do", (x_mm, y_mm), ten) do lech pose hien tai so voi diem do -> ghi chu
    `canh_bao` in VIET HOA kem dau ⚠ o DAU man hinh xem truoc (buoc co xe chay).
    `o_dau` = o phai dat xe truoc khi bam Enter. `chay` != None: muc tu dieu khien (hieu chinh camera).
    """

    def __init__(self, ma, ten, buoc, ghi_chu="", cho_s=CHO_MAC_DINH_S, canh_bao="", o_dau=None,
                 nhom=NHOM_C5, csv="agvtest", chay=None):
        self.ma, self.ten, self.buoc, self.ghi_chu, self.cho_s = ma, ten, buoc, ghi_chu, cho_s
        self.canh_bao, self.o_dau, self.nhom, self.csv, self.chay = canh_bao, o_dau, nhom, csv, chay

    def lenh(self):
        return [b[1] for b in self.buoc if b[0] == "gui"]


def _chay_thang(dich_mm):
    x, y = dich_mm
    return [("gui", "goto %d %d" % (x, y)), ("gui", "go"), ("cho", ket_thuc_nav, CHO_MAC_DINH_S)]


def danh_sach_muc():
    """Bang muc (hang so, khong doc file). Tach ham de test goi duoc."""
    o24, o94 = tam_o(2, 4), tam_o(9, 4)
    lo_trinh = [tam_o(5, 4), tam_o(5, 6), tam_o(2, 6), tam_o(2, 4)]
    m = [
        Muc("0", "Chuan bi (fix off)", [("gui", "vmax def"), ("gui", "v 140"), ("gui", "fix off")],
            "tra vmax ve mac dinh, dat toc do 140 mm/s, TAT ghep pose cua Pi"),
        Muc("0b", "Chuan bi (fix on)", [("gui", "vmax def"), ("gui", "v 140"), ("gui", "fix on")],
            "nhu muc 0 nhung BAT ghep pose cua Pi"),
        Muc("1", "Dat xe o o (2,4)", [("gui", "pose %d %d 0" % o24)],
            "chi bao cho xe biet no dang o dau - xe KHONG chay"),
        Muc("2", "Chay thang o (2,4) -> (9,4)", _chay_thang(o94), "cho DONE / PAUSE"),
        Muc("3", "Dap ung toc do (vtest floor)", [("gui", "vtest floor"), ("cho", ket_thuc_vtest, CHO_VTEST_S)],
            "xe TU chay cac muc toc do tren san; tom tat cac dong XONG / DE XUAT", cho_s=CHO_VTEST_S),
        Muc("4", "An toan ToF", _chay_thang(o94)[:2] + [("cho", ket_thuc_pause("TOF"), CHO_MAC_DINH_S)],
            "dat vat can truoc mui xe TRUOC khi bam Enter; cho PAUSE TOF"),
        Muc("5", "Pin 1S kiet (ep bang bt crit)",
            _chay_thang(o94)[:2] + [("ngu", 2.0), ("gui", "bt crit"),
                                    ("cho", ket_thuc_pause("BATT"), CHO_MAC_DINH_S),
                                    ("gui", "bt none"), ("gui", "stop")],
            "muc pin ep chi de thu duong dung xe; mV do duoc khong doi"),
        Muc("6", "Pin 3S kiet (ep bang mbt crit)",
            _chay_thang(o94)[:2] + [("ngu", 2.0), ("gui", "mbt crit"),
                                    ("cho", ket_thuc_pause("BAT3S"), CHO_MAC_DINH_S),
                                    ("gui", "mbt none"), ("gui", "stop")],
            "nhu muc 5 nhung la pin 3S cua nhanh motor"),
        Muc("7", "Coi mat Pi (pl test)",
            _chay_thang(o94)[:2] + [("gui", "pl test"), ("ngu", 3.0), ("gui", "pl none"), ("gui", "stop")],
            "chi NGHE coi: PI_LOST khong dung motor"),
        Muc("8", "STOP ngay", [("gui", "stop")], "dung xe lap tuc (khong phai dung khan cap)"),
    ]
    # Moi chang: `goto` chi LAP DUONG, `go` moi chay (t08_path.cpp cmdGotoRaw) -> phai co ca hai.
    buoc = []
    for x, y in lo_trinh:
        buoc += [("gui", "goto %d %d" % (x, y)), ("gui", "go"), ("cho", ket_thuc_nav, CHO_MAC_DINH_S)]
    m.append(Muc("9", "Lo trinh 4 moc (5,4)->(5,6)->(2,6)->(2,4)", buoc, "cho DONE moi chang"))
    return m


# ------------------------------------------------------------------ kich ban video (canh quay)
_GOC_REPO = os.path.dirname(_PI_LINK)


def nhap_kich_ban():
    """Nhap `pi_map/kich_ban_video.py` (doc ban do dang dung). -> (module, "") hoac (None, ly do)."""
    for p in (os.path.join(_GOC_REPO, "pi_map"), os.path.join(_GOC_REPO, "pi_nav")):
        if p not in sys.path:
            sys.path.append(p)
    try:
        import kich_ban_video
        return kich_ban_video, ""
    except Exception as e:                      # noqa: BLE001 - thieu file / loi nhap
        return None, "khong nhap duoc kich_ban_video: %s" % e


def _kiem_chuan_bi(kh):
    """Canh V0: doi chieu pin 3S / ToF / phong nap kem trong xe voi ban do dang dung."""
    def f(st):
        chu, dat = [], True
        if st.mv3s is None:
            chu.append("pin3S: KHONG doc duoc (mat INA219 khong phai pin kiet)")
        else:
            chu.append("pin3S %.2f V" % (st.mv3s / 1000.0))
            if st.mv3s < PIN3S_CANH_BAO_MV:
                chu.append("\u26a0 PIN 3S DUOI %.1f V - SAC TRUOC KHI QUAY" % (PIN3S_CANH_BAO_MV / 1000.0))
        chu.append("ToF: KHONG doc duoc" if st.tof_mm is None else "ToF %d mm" % st.tof_mm)
        chu.append("fix %s" % (st.fix or "?"))
        if not st.phong:
            chu.append("phong: xe KHONG tra loi $EVT,ROOM")
            dat = False
        else:
            chu.append("phong %s %s (ban do dang dung: %s %s)" % (st.phong[0], st.phong[1],
                                                                  kh.get("ban_do", "?"), kh.get("ma", "?")))
            if kh.get("ma") and st.phong[1] != kh["ma"]:
                chu.append("\u26a0 MA KHUNG TRONG XE KHAC BAN DO DANG DUNG - KHONG CHAY CAC CANH SAU")
                dat = False
        return dat, " | ".join(chu)
    return f


def _buoc_chang(chang, dung_s=2.0, cho_s=CHO_CHANG_S):
    """Cac buoc di het mot chang: `goto` + `go` qua tung diem re, roi dung + do lech o moc."""
    b = []
    for d in chang["diem"]:
        b += [("gui", "goto %d %d" % d["mm"]), ("gui", "go"), ("cho", ket_thuc_nav, cho_s, True)]
    if dung_s:
        b.append(("ngu", dung_s))
    b.append(("do", chang["diem"][-1]["mm"] if chang["diem"] else (0, 0), "moc " + chang["den"]))
    return b


def _o(d):
    return "(%d, %d)" % tuple(d["o"])


CB_CHAY = "\u26a0 XE SAP CHAY: NGUOI DI KEM CAM CONG TAC PIN, DUONG DI PHAI TRONG"


def danh_sach_video(kh):
    """Bang cac canh quay V0..V6 tu goi `kich_ban_video.ke_hoach()`. Loi doc ban do -> chi V0, V1."""
    def M(ma, ten, buoc, ghi_chu="", **kw):
        kw.setdefault("nhom", NHOM_VIDEO)
        kw.setdefault("csv", "video")
        return Muc(ma, ten, buoc, ghi_chu, **kw)

    ds = [M("V0", "Chuan bi (vmax def, v %d, fix on)" % V_VIDEO_MM_S,
            [("gui", "vmax def"), ("gui", "v %d" % V_VIDEO_MM_S), ("gui", "fix on"),
             ("gui", "pwr"), ("ngu", 0.8), ("gui", "tof"), ("ngu", 0.8),
             ("gui", "raw GET,ROOM"), ("ngu", 1.2), ("kiem", _kiem_chuan_bi(kh))],
            "xe KHONG chay; in pin 3S / ToF / phong nap kem va doi chieu ma khung"),
          M("V1", "Dat pose bang tag (cho 2 khung POSE)",
            [("cho", ket_thuc_pose_fix(2), CHO_MAC_DINH_S),
             ("gui", "pose"), ("ngu", 0.8),
             ("kiem", lambda st: (bool(st.pose), "pose %s" % (
                 "—" if not st.pose else "x %d y %d th %.1f do" % st.pose)))],
            "xe DUNG YEN; can agv-loc dang chay (dinh vi gui POSE). Xe khong chay.")]
    if kh.get("loi"):
        ds.append(M("V!", "Cac canh chay xe: KHONG dung duoc", [],
                    "khong dung duoc ban do dang dung: " + kh["loi"]))
        return ds
    moc = {d["ten"]: d for d in kh["moc"]}
    ct = kh["chang_thang"]
    thang = [("gui", "goto %d %d" % ct["den"]["mm"]), ("gui", "go")]
    b2 = []
    for ch in kh["chang"][:-1]:                 # a->b, b->c, c->d (chang cuoi d->a danh cho canh V6)
        b2 += _buoc_chang(ch)
    ds += [
        M("V2", "Lo trinh 4 moc %s" % " -> ".join("%s %s" % (d["ten"], _o(d)) for d in kh["moc"]),
          b2, "dung 2 s va in sai so o moi moc; moc a = o xuat phat",
          canh_bao=CB_CHAY, o_dau=_o(moc["a"]), cho_s=CHO_CHANG_S),
        M("V3", "An toan ToF (chang thang %s -> %s)" % (_o(ct["tu"]), _o(ct["den"])),
          [("gui", "v %d" % V_VIDEO_MM_S)] + thang +
          [("in", "\u26a0 DAT VAT CHAN TRUOC XE KHI XE DANG CHAY"),
           ("cho", ket_thuc_pause("TOF"), CHO_CHANG_S), ("gui", "stop")],
          "cho PAUSE TOF roi gui stop", canh_bao=CB_CHAY, o_dau=_o(ct["tu"]), cho_s=CHO_CHANG_S),
        M("V4", "Can va cham (chay cham %d mm/s)" % V_VIDEO_CHAM_MM_S,
          [("gui", "v %d" % V_VIDEO_CHAM_MM_S)] + thang +
          [("in", "\u26a0 GAT CAN CAN TRUOC"),
           ("cho", ket_thuc_pause("BUMP"), CHO_CHANG_S), ("gui", "stop")],
          "cho PAUSE BUMP roi gui stop; $EVT,LIMIT cho biet ben nao cham",
          canh_bao=CB_CHAY, o_dau=_o(ct["tu"]), cho_s=CHO_CHANG_S),
        M("V5", "Quay tai cho 90 / -90 / 180 do",
          [("gui", "turn 90"), ("cho", ket_thuc_nav, CHO_MAC_DINH_S, True),
           ("gui", "turn -90"), ("cho", ket_thuc_nav, CHO_MAC_DINH_S, True),
           ("gui", "turn 180"), ("cho", ket_thuc_nav, CHO_MAC_DINH_S, True)],
          "turn chi nhan khi IDLE / DONE; can cach tuong >= 350 mm", canh_bao=CB_CHAY),
        M("V6", "Ve diem xuat phat (moc a %s)" % _o(moc["a"]),
          _buoc_chang(kh["chang"][-1], dung_s=0.0), "chang %s -> a" % kh["chang"][-1]["tu"],
          canh_bao=CB_CHAY, o_dau=_o(moc[kh["chang"][-1]["tu"]]), cho_s=CHO_CHANG_S),
    ]
    return ds


# ------------------------------------------------------------------ hieu chinh extrinsic camera
def nhap_pi_nav():
    """Nhap cac module pi_nav can cho muc hieu chinh. -> (dict module, "") hoac (None, ly do)."""
    p = os.path.join(_GOC_REPO, "pi_nav")
    if p not in sys.path:
        sys.path.insert(0, p)
    try:
        import ext_table
        import hieu_chinh_ext
        import localize
        import navconfig
        return {"ext_table": ext_table, "hc": hieu_chinh_ext, "localize": localize,
                "navconfig": navconfig}, ""
    except Exception as e:                      # noqa: BLE001 - thieu OpenCV / pupil_apriltags / npz
        return None, "khong nhap duoc module pi_nav: %s" % e


def doc_fix(phien, han_s=2.0):
    """Hoi trang thai `fix` cua firmware (`fix` khong tham so chi IN ra, khong doi gi). -> "on"/"off"/None.

    Khong tra loi kip thi lay lai gia tri da thay trong cac dong $LOG truoc do (vd dong cua `info`)."""
    cu = phien.st.fix
    phien.st.fix = None
    if phien.gui("fix"):
        phien.st.fix = cu
        return cu
    phien.doc(han_s)
    return phien.st.fix or cu


def chay_hieu_chinh(phien, muc, out, fd, cho_phim=None, mo=None):
    """Muc "Hieu chinh camera": dat xe tay o 6-8 diem, moi diem ghi 5 s quan sat tag, roi giai extrinsic.

    KHONG gui lenh chay xe. Chay voi `fix off`; tra lai trang thai fix cu khi xong (ke ca khi huy).
    `cho_phim` / `mo` chi de test thay ban phim va nguon anh."""
    cho_phim = cho_phim or (lambda: doc_phim(fd) if fd is not None else
                            ((sys.stdin.readline() or "").strip() or "enter"))

    def in_ra(s=""):
        out.write(s + "\n")
        out.flush()

    t0 = phien.clock()
    phien.doc(0.3)
    if phien.st.mode == "RUN":                  # kiem TRUOC khi nap module nang (OpenCV / pupil_apriltags)
        return KetQua(False, "KHONG CHAY: xe dang RUN", phien.st.pose, phien.clock() - t0)
    mod, loi = nhap_pi_nav()
    if mod is None:
        return KetQua(False, "KHONG CHAY: " + loi, phien.st.pose, phien.clock() - t0)
    try:
        cfg = mod["navconfig"].load_config(None)
    except Exception as e:                      # noqa: BLE001
        return KetQua(False, "KHONG CHAY: cau hinh - %s" % e, phien.st.pose, phien.clock() - t0)
    try:
        loc, src = mo() if mo else (mod["localize"].Localizer(cfg),
                                    mod["localize"].CamliveSource(cfg.camlive_url, cfg.image_size))
        src.check()
    except Exception as e:                      # noqa: BLE001
        return KetQua(False, "KHONG CHAY: nguon anh / hieu chuan - %s" % e, phien.st.pose,
                      phien.clock() - t0)

    hc = mod["hc"]
    fix_cu = doc_fix(phien)
    in_ra("   fix dang %s -> tat trong luc hieu chinh (pose khong bi keo), tra lai khi xong"
          % (fix_cu or "?"))
    if phien.gui("fix off"):
        return KetQua(False, "KHONG CHAY: khong gui duoc `fix off`", phien.st.pose, phien.clock() - t0)
    phien.doc(0.5)
    try:
        in_ra("   dang lap diem do (bang tag + extrinsic dang dung)...")
        ds, thieu = hc.chon_diem(cfg, loc.K)
        if thieu:
            return KetQua(False, "KHONG CHAY: " + thieu, phien.st.pose, phien.clock() - t0)
        in_ra("   %d diem:" % len(ds))
        for d in ds:
            in_ra("     %d. %s" % (d.ma, d.mo_ta()))
        obs, bo = [], []
        for d in ds:
            in_ra("")
            in_ra("   " + d.canh_bao())
            in_ra("   diem %d/%d - Enter = ghi %.0f s (xe DUNG YEN, khong gui lenh chay), "
                  "s = bo qua, Esc/q = dung" % (d.ma, len(ds), hc.GIAY_MOI_DIEM))
            p = cho_phim()
            if p in ("esc", "q", "Q", "ctrlc"):
                return KetQua(False, "nguoi dung dung o diem %d" % d.ma, phien.st.pose,
                              phien.clock() - t0, "da ghi %d diem" % len({o["diem"] for o in obs}))
            if p in ("s", "S"):
                bo.append(d.ma)
                continue
            q, n = hc.thu_mau(loc, src, d, cfg, nghi=phien.doc)
            in_ra("     %d khung, %d tag dung duoc: %s" % (n, len(q), ", ".join(
                "ID%d (%d khung, %.2f m, %.0f do)" % (o["tag_id"], o["so_khung"], o["d_m"], o["view_deg"])
                for o in q) or "khong co"))
            obs += q
        if len({o["diem"] for o in obs}) < 3:
            return KetQua(False, "chi ghi duoc %d diem co tag (can >= 3)" % len({o["diem"] for o in obs}),
                          phien.st.pose, phien.clock() - t0)
        kq = hc.giai(obs, cfg.extrinsic)
        in_ra("")
        for dong in hc.bang(kq):
            in_ra("   " + dong)
        if bo:
            in_ra("   (bo qua diem %s)" % ", ".join(str(k) for k in bo))
        ghi_chu = "%d diem / %d tag, RMS %.0f mm %.2f do" % (
            kq["n_diem"], kq["n_obs"], kq["sau"]["rms_mm"], kq["sau"]["rms_deg"]) if "p" in kq else ""
        if not kq.get("dat"):
            return KetQua(False, "sai so sau hieu chinh CHUA DAT", phien.st.pose, phien.clock() - t0,
                          ghi_chu)
        in_ra("   Ghi vao apriltag.yaml? (y = ghi, Enter = bo qua): ")
        if cho_phim() not in ("y", "Y"):
            return KetQua(True, "DAT - nguoi dung khong ghi yaml", phien.st.pose, phien.clock() - t0,
                          ghi_chu)
        gia_tri = dict(zip(kq["ten"], kq["p"]))
        try:
            ban_sao = mod["ext_table"].ghi(cfg.path, gia_tri,
                                           mod["ext_table"].dong_ghi_chu(ghi_chu))
        except Exception as e:                  # noqa: BLE001
            return KetQua(False, "KHONG ghi duoc yaml: %s" % e, phien.st.pose, phien.clock() - t0,
                          ghi_chu)
        in_ra("   da ghi %s (ban truoc: %s)" % (cfg.path, os.path.basename(ban_sao) or "khong doi"))
        in_ra("   NHAC: extrinsic chi co hieu luc sau khi khoi dong lai dinh vi:")
        in_ra("        sudo systemctl restart agv-loc agv-tag")
        return KetQua(True, "DAT - da ghi yaml", phien.st.pose, phien.clock() - t0, ghi_chu)
    finally:
        if fix_cu == "on":                      # tra lai trang thai fix cu, ke ca khi huy giua chung
            phien.gui("fix on")
            phien.doc(0.3)
            in_ra("   da tra lai `fix on`")


def muc_hieu_chinh():
    return Muc("C", "Hieu chinh camera (6-8 diem dat tay)", [],
               "xe KHONG chay; moi diem dat xe bang tay, ghi 5 s quan sat tag; cuoi cung hoi co ghi "
               "apriltag.yaml hay khong", nhom=NHOM_HC, chay=chay_hieu_chinh)


# ------------------------------------------------------------------ phien lam viec
class Phien:
    """Boc socket esp.sock: gui lenh (qua agvterm.translate) + doc dong + cho dieu kien."""

    def __init__(self, sock, st=None, in_ra=print, clock=time.monotonic):
        self.sock, self.st, self.in_ra, self.clock = sock, st or TrangThai(), in_ra, clock
        self.seq = agvterm.Seq()
        self._buf = b""

    def gui(self, lenh):
        """-> "" neu da gui, chuoi loi neu lenh khong hop le (KHONG gui lenh la)."""
        data, loi = agvterm.translate(lenh, self.seq)
        if loi or data is None:
            return loi or "khong co gi de gui"
        self.sock.sendall(data)
        return ""

    def doc(self, han_s):
        """Doc toi da `han_s`, nap vao trang thai. -> so dong doc duoc."""
        n = 0
        het = self.clock() + han_s
        while True:
            con = het - self.clock()
            if con <= 0:
                return n
            if not select.select([self.sock], [], [], con)[0]:
                return n
            d = self.sock.recv(4096)
            if not d:
                raise OSError("agv-link dong socket")
            self._buf += d
            while b"\n" in self._buf:
                raw, self._buf = self._buf.split(b"\n", 1)
                self.st.nap(raw.decode("ascii", "replace"))
                n += 1

    def cho(self, dieu_kien, han_s, ve=None):
        """Cho toi khi `dieu_kien(trang_thai)` bao xong. -> (xong, su_kien, giay)."""
        t0 = self.clock()
        while True:
            xong, ev = dieu_kien(self.st)
            if xong:
                return True, ev, self.clock() - t0
            if self.clock() - t0 >= han_s:
                return False, "HET GIO %g s" % han_s, self.clock() - t0
            self.doc(min(NHIP_TRANG_THAI_S, han_s - (self.clock() - t0)))
            if ve:
                ve(self.st)

    def stop(self):
        """LUON goi khi thoat giua chung / Ctrl+C / het gio."""
        try:
            self.sock.sendall(b"stop\n")
            self.doc(0.3)
            return True
        except OSError:
            return False


# ------------------------------------------------------------------ chay mot muc
class KetQua:
    def __init__(self, dat, su_kien, pose, giay, ghi_chu=""):
        self.dat, self.su_kien, self.pose, self.giay, self.ghi_chu = dat, su_kien, pose, giay, ghi_chu

    def dong(self):
        p = "—" if not self.pose else "x %d y %d th %.1f°" % self.pose
        return "%s | %s | %s | %.1f s%s" % ("DAT" if self.dat else "KHONG DAT", self.su_kien or "—", p,
                                            self.giay, (" | " + self.ghi_chu) if self.ghi_chu else "")


def lech_moc(st, dich_mm):
    """(dat, chu) - sai so vi tri so voi diem do. Chua co pose thi KHONG DAT (khong doan)."""
    if not st.pose:
        return False, "chua co pose de do lech"
    d = ((st.pose[0] - dich_mm[0]) ** 2 + (st.pose[1] - dich_mm[1]) ** 2) ** 0.5
    return True, "lech %.0f mm (x %+d y %+d so voi %+d;%+d)" % (
        d, st.pose[0] - dich_mm[0], st.pose[1] - dich_mm[1], dich_mm[0], dich_mm[1])


def chay_muc(phien, muc, ve=None, in_ra=None):
    """Chay het cac buoc cua `muc`. -> KetQua. Het gio / loi -> gui `stop`."""
    t0 = phien.clock()
    phien.st.dat_lai()
    in_ra = in_ra or phien.in_ra
    su_kien, dat, ghi = "", True, []
    n0, run0 = len(phien.st.evt), phien.st.so_run
    for b in muc.buoc:
        if b[0] == "gui":
            loi = phien.gui(b[1])
            if loi:
                phien.stop()
                return KetQua(False, "LENH SAI: " + loi, phien.st.pose, phien.clock() - t0)
            phien.doc(0.15)
        elif b[0] == "ngu":
            phien.doc(b[1])
        elif b[0] == "in":
            in_ra(b[1])
        elif b[0] == "kiem":
            ok, chu = b[1](phien.st)
            ghi.append(chu)
            in_ra(chu)
            dat = dat and ok
        elif b[0] == "do":
            ok, chu = lech_moc(phien.st, b[1])
            ghi.append("%s: %s" % (b[2], chu))
            in_ra(ghi[-1])
            dat = dat and ok
        else:
            lat = Lat(phien.st, n0, run0)       # chi xet su kien CHUA dung (xem lop Lat)
            xong, ev, _ = phien.cho(lambda _st, f=b[1]: f(lat), b[2], ve)
            n0, run0 = tien_evt(phien.st, n0, ev), phien.st.so_run
            su_kien = ev if not su_kien else su_kien + " ; " + ev
            can = getattr(b[1], "can", None)
            if not xong:
                phien.stop()
                dat = False
                break
            if ev.startswith("STA FAULT") or (can and not ev.startswith(can)):
                dat = False
                # Buoc co co `dung_som` (kich ban video): PAUSE sai ly do / FAULT thi DUNG han, khong
                # gui not cac chang sau. Cac muc chuong 5 khong co co nay -> chay not (vd `bt none`).
                if len(b) > 3 and b[3]:
                    phien.stop()
                    break
        if ve:
            ve(phien.st)
    if muc.ma == "3":
        ghi.append(tom_tat_vtest(phien.st))
    return KetQua(dat, su_kien or "(khong cho su kien nao)", phien.st.pose, phien.clock() - t0,
                  " ; ".join(c for c in ghi if c))


def tom_tat_vtest(st):
    """Cac dong $LOG 'XONG' / 'DE XUAT' cua vtest, ghep lai mot dong."""
    ds = [e for e in st.evt if "XONG" in e.upper() or "DE XUAT" in e.upper()]
    return " ; ".join(ds)


# ------------------------------------------------------------------ CSV
COT = ("gio", "muc", "lenh", "su_kien", "x_mm", "y_mm", "th_do", "do_thuoc_mm", "ghi_chu")


def duong_csv(goc, luc=None, ten="agvtest"):
    t = time.localtime(luc if luc is not None else time.time())
    d = os.path.join(os.path.expanduser(goc), time.strftime("%Y-%m-%d", t))
    return os.path.join(d, time.strftime(ten + "_%H%M%S.csv", t))


def ghi_csv(path, hang):
    """Them mot hang (tu tao thu muc + dong tieu de o lan dau)."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    moi = not os.path.exists(path)
    with open(path, "a", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        if moi:
            w.writerow(COT)
        w.writerow(hang)


def hang_csv(muc, kq, do_thuoc, gio=None):
    x, y, th = kq.pose if kq.pose else ("", "", "")
    return [gio or time.strftime("%H:%M:%S"), muc.ma, " ; ".join(muc.lenh()), kq.su_kien,
            x, y, "" if th == "" else round(th, 1), do_thuoc,
            ("DAT" if kq.dat else "KHONG DAT") + ((" | " + kq.ghi_chu) if kq.ghi_chu else "")]


# ------------------------------------------------------------------ man hinh
def doc_phim(fd, han_s=None):
    """Mot phim: 'len' / 'xuong' / 'enter' / 'esc' / ky tu. None neu het gio."""
    if not select.select([fd], [], [], han_s)[0]:
        return None
    c = os.read(fd, 1)
    if c == b"\x1b":
        if select.select([fd], [], [], 0.05)[0]:
            r = os.read(fd, 2)
            return {b"[A": "len", b"[B": "xuong"}.get(r, "esc")
        return "esc"
    if c in (b"\r", b"\n"):
        return "enter"
    if c == b"\x03":
        return "ctrlc"
    return c.decode("ascii", "replace")


def ve_menu(muc, chon, st, out=sys.stdout):
    out.write("\033[H\033[J")
    out.write("Agvtest %s - phep thu / hieu chinh / kich ban video.  Enter = chay muc dang chon, "
              "q = thoat\n" % PHIEN_BAN)
    out.write(st.dong() + "\n")
    nhom_cu = None
    for k, m in enumerate(muc):
        if m.nhom != nhom_cu:
            nhom_cu = m.nhom
            out.write("\n %s\n" % m.nhom.upper())
        out.write(" %s %-3s %s\n" % (">" if k == chon else " ", m.ma, m.ten))
    out.write("\n  q   Thoat (KHONG dung xe)\n")
    out.flush()


def xem_truoc(muc, out=sys.stdout):
    out.write("\n-- Muc %s: %s --\n" % (muc.ma, muc.ten))
    if muc.canh_bao:                            # canh bao an toan: DAU tien, VIET HOA, co dau ⚠
        out.write("   %s\n" % muc.canh_bao.upper())
    if muc.o_dau:
        out.write("   \u26a0 DAT TAM TRUC BANH DUNG TAM O %s TREN MAP TRUOC KHI BAM ENTER\n" % muc.o_dau)
    if muc.ghi_chu:
        out.write("   %s\n" % muc.ghi_chu)
    out.write("   Se gui: %s\n" % ("  |  ".join(muc.lenh()) or "(khong co lenh)"))
    out.write("   Enter = chay, Esc / q = huy: ")
    out.flush()


# ------------------------------------------------------------------ vong chay
def vong(phien, muc_ds, csv_path, fd=None, out=sys.stdout, hoi_do=None, csv_video=None):
    """Vong menu. `fd` = file descriptor ban phim (None = khong co tty -> doc dong)."""
    chon = 0
    duong = {"agvtest": csv_path, "video": csv_video or csv_path}
    while True:
        phien.doc(0.05)
        ve_menu(muc_ds, chon, phien.st, out)
        p = doc_phim(fd, NHIP_TRANG_THAI_S) if fd is not None else (sys.stdin.readline() or "q").strip()
        if p is None:
            continue
        if p in ("q", "Q"):
            return 0
        if p == "ctrlc":
            phien.stop()
            return 130
        if p == "len":
            chon = (chon - 1) % len(muc_ds)
            continue
        if p == "xuong":
            chon = (chon + 1) % len(muc_ds)
            continue
        m = None
        if p == "enter":
            m = muc_ds[chon]
        else:
            m = next((x for x in muc_ds if x.ma == p or x.ma.startswith(p) and len(p) > 0), None)
            if m is None:
                continue
            chon = muc_ds.index(m)
        xem_truoc(m, out)
        xn = doc_phim(fd) if fd is not None else (sys.stdin.readline() or "").strip() or "enter"
        if xn != "enter":
            out.write("\n   da huy\n")
            continue
        out.write("\n")
        try:
            if m.chay:
                kq = m.chay(phien, m, out, fd)
            elif not m.buoc:
                out.write("   muc nay khong chay duoc: %s\n" % m.ghi_chu)
                continue
            else:
                kq = chay_muc(
                    phien, m, ve=lambda st: out.write("\r   " + st.dong() + "   ") or out.flush(),
                    in_ra=lambda s: out.write("\n   " + s + "\n") or out.flush())
        except KeyboardInterrupt:
            phien.stop()
            out.write("\n   Ctrl+C -> da gui stop\n")
            return 130
        except OSError as e:
            phien.stop()
            out.write("\n   loi socket: %s\n" % e)
            return 1
        out.write("\n   %s\n" % kq.dong())
        do = hoi_do() if hoi_do else _hoi_do(fd, out)
        p_csv = duong[m.csv]
        ghi_csv(p_csv, hang_csv(m, kq, do))
        out.write("   -> %s\n   Enter de ve menu: " % p_csv)
        out.flush()
        if fd is not None:
            while doc_phim(fd) not in ("enter", "esc", "q"):
                pass


def _hoi_do(fd, out):
    """Hoi so do thuoc. Doc tung phim (dang cbreak) de khong pha che do tty."""
    out.write("   Nhap so do thuoc (mm), Enter de bo qua: ")
    out.flush()
    if fd is None:
        return (sys.stdin.readline() or "").strip()
    s = ""
    while True:
        p = doc_phim(fd)
        if p in ("enter", None):
            out.write("\n")
            return s.strip()
        if p == "esc":
            out.write("\n")
            return ""
        if p in ("\x7f", "\b"):
            s = s[:-1]
            out.write("\b \b")
        elif p and len(p) == 1 and (p.isdigit() or p in "-., "):
            s += p
            out.write(p)
        out.flush()


def build_parser():
    return make_parser(
        "Agvtest", "(ban %s) Menu phep thu chuong 5 / hieu chinh camera / kich ban video qua esp.sock, "
        "ghi data/<ngay>/agvtest_<gio>.csv (video: video_<gio>.csv)" % PHIEN_BAN,
        dung=["Agvtest [--sock DUONG_DAN] [--data THU_MUC]", "Agvtest --muc", "Agvtest --help"],
        vi_du=[("Agvtest", "mo menu"), ("Agvtest --muc", "in bang muc va lenh se gui, KHONG gui gi")],
        luu_y=["Chi noi esp.sock (nhu Agvterm), KHONG mo cong serial. Khong co o go lenh tu do.",
               "Khong muc nao tu chay: phai bam Enter o man hinh xem truoc.",
               "Thoat giua chung, Ctrl+C va het gio cho (60 s; vtest 300 s) -> LUON gui `stop`.",
               "`stop` o day KHONG phai dung khan cap - dung khan cap la cong tac pin.",
               "Muc 4 can dat vat can truoc mui xe TRUOC khi bam Enter.",
               "Muc C (hieu chinh camera) doc anh qua camlive va CO THE ghi apriltag.yaml - chi khi "
               "ban go `y`; xe khong chay.",
               "Kich ban video V2..V6 doc moc / chang TU BAN DO DANG DUNG cua pi_map."],
        xem_them=["Agvterm --help", "pi_link/README.md", "pi_nav/README.md"])


def bang_muc(kh=None):
    """Ca ba nhom muc. `kh` = goi kich_ban_video.ke_hoach() (None -> tu doc; loi thi chi V0/V1)."""
    ds = danh_sach_muc() + [muc_hieu_chinh()]
    if kh is None:
        mod, loi = nhap_kich_ban()
        kh = mod.ke_hoach() if mod else {"loi": loi}
    return ds + danh_sach_video(kh)


def main(argv=None):
    ap = build_parser()
    ap.add_argument("--sock", default="~/agv_link/esp.sock", help="socket agv-link (mac dinh: ~/agv_link/esp.sock)")
    ap.add_argument("--data", default="~/codes_AGV/data", help="thu muc goc du lieu (mac dinh: ~/codes_AGV/data)")
    ap.add_argument("--muc", action="store_true", help="in bang muc roi thoat (khong noi socket, khong gui gi)")
    a = ap.parse_args(argv)
    ds = bang_muc()
    if a.muc:
        nhom_cu = None
        for m in ds:
            if m.nhom != nhom_cu:
                nhom_cu = m.nhom
                print("\n" + m.nhom.upper())
            print("%-3s %-44s %s" % (m.ma, m.ten, "  |  ".join(m.lenh())))
        return 0
    sock = agvterm.noi(a.sock)
    if sock is None:
        return 1
    phien = Phien(sock)
    luc = time.time()
    csv_path = duong_csv(a.data, luc)
    csv_video = duong_csv(a.data, luc, "video")
    fd = sys.stdin.fileno() if sys.stdin.isatty() else None
    cu = termios.tcgetattr(fd) if fd is not None else None
    try:
        if fd is not None:
            ttymod.setcbreak(fd)
        return vong(phien, ds, csv_path, fd, csv_video=csv_video)
    except KeyboardInterrupt:
        phien.stop()
        return 130
    finally:
        if cu is not None:
            termios.tcsetattr(fd, termios.TCSADRAIN, cu)
        sock.close()


if __name__ == "__main__":
    sys.exit(main())
