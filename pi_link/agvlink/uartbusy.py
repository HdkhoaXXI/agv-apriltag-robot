"""uartbusy.py - AI DANG GIU CONG UART cua Pi (hang muc E1, 2026-11-28).

VI SAO CO MODULE NAY (su co 22:00 ngay 28/11): lan nap luc 22:00 bao
"Invalid head of packet (0x24)" o ca hai bac EN 2000 / 3000 ms. 0x24 = ky tu '$' = dau khung cua
firmware -> esptool dang noi chuyen voi APP DANG CHAY. Co HAI nguyen nhan cho cung mot hien tuong:

  (a) ESP khong vao duoc che do DOWNLOAD (xung EN khong reset duoc) - viec cua esp_boot;
  (b) CONG UART bi mot tien trinh KHAC giu, nen esptool khong doc duoc byte sach.

Truoc hang muc E, cong cu nap chi biet doan (a). Module nay lo (b): TRA LOI AI dang giu cong,
bang PID + ten tien trinh, TRUOC khi chao chan nao.

QUY TAC (nguoi dung chot 2026-11-28):
  - `agv-link` giu cong la BINH THUONG: chinh script nap se tu `systemctl stop` no.
  - Tien trinh KHAC giu cong -> DUNG LAI, in huong dan, **KHONG BAO GIO tu kill**.

CACH DO: quet /proc/<pid>/fd (khong can `fuser` / `lsof`, khong can sudo). agv-link chay bang
CHINH user nay (`User=<PI_USER>` trong agv-link.service) nen /proc cua no doc duoc. Tien trinh cua
user KHAC thi /proc/<pid>/fd khong doc duoc -> dem vao `khong_doc_duoc` va NOI RO, tuyet doi khong
bao "cong sach" khi con cho chua soi duoc.

Thuan Python (duong /proc truyen vao duoc) -> test o pi_link/tests/test_uartbusy.py.
"""

import os

# Dau hieu nhan ra agv-link trong dong lenh / ten tien trinh (viet thuong het truoc khi so).
AGVLINK_MARKS = ("agvlink", "agv-link", "agv_link")


class Holder:
    """Mot tien trinh dang giu cong."""

    def __init__(self, pid, name, cmdline, la_agvlink):
        self.pid = int(pid)
        self.name = name
        self.cmdline = cmdline
        self.la_agvlink = bool(la_agvlink)

    def __repr__(self):                                  # pragma: no cover - chi de doc khi go loi
        return "Holder(pid=%d, name=%r, agvlink=%s)" % (self.pid, self.name, self.la_agvlink)

    def mo_ta(self):
        return "PID %d (%s)%s" % (self.pid, self.name or "?", " = agv-link" if self.la_agvlink else "")


def la_agvlink(name, cmdline):
    """True neu ten / dong lenh cho thay day la dich vu agv-link (hoac cong cu agvlink)."""
    s = ("%s %s" % (name or "", cmdline or "")).lower()
    return any(m in s for m in AGVLINK_MARKS)


def _doc(path):
    try:
        with open(path, "rb") as f:
            return f.read().decode("utf-8", "replace")
    except OSError:
        return ""


def ten_tien_trinh(pid, proc_root="/proc"):
    """(ten, dong_lenh) cua PID. Thieu quyen / tien trinh da chet -> ("", "")."""
    d = os.path.join(proc_root, str(pid))
    name = _doc(os.path.join(d, "comm")).strip()
    cmd = _doc(os.path.join(d, "cmdline")).replace("\0", " ").strip()
    if not name and cmd:
        name = os.path.basename(cmd.split(" ")[0])
    return name, cmd


class KetQua:
    """Ket qua quet: ai dang giu cong + bao nhieu tien trinh khong soi duoc."""

    def __init__(self, port, holders, khong_doc_duoc=0, tu_minh=None):
        self.port = port
        self.holders = list(holders)
        self.khong_doc_duoc = int(khong_doc_duoc)
        self.tu_minh = tu_minh                     # PID cua chinh minh (bo qua khi ket luan)

    @property
    def agvlink(self):
        return [h for h in self.holders if h.la_agvlink]

    @property
    def khac(self):
        """Tien trinh KHAC agv-link - day moi la cai lam dung viec nap."""
        return [h for h in self.holders if not h.la_agvlink]

    @property
    def sach(self):
        """True = khong con ai giu cong (ke ca agv-link)."""
        return not self.holders

    @property
    def nap_duoc(self):
        """True = duoc phep di tiep (chi agv-link giu, hoac khong ai giu)."""
        return not self.khac


def quet(port, proc_root="/proc", bo_qua_pid=None):
    """Quet /proc tim tien trinh dang mo `port`. Tra ve KetQua. KHONG BAO GIO nem ngoai le."""
    holders = []
    kodoc = 0
    try:
        pids = [p for p in os.listdir(proc_root) if p.isdigit()]
    except OSError:
        return KetQua(port, [], 0, bo_qua_pid)
    for p in sorted(pids, key=int):
        pid = int(p)
        if bo_qua_pid is not None and pid == int(bo_qua_pid):
            continue
        fdd = os.path.join(proc_root, p, "fd")
        try:
            fds = os.listdir(fdd)
        except PermissionError:
            kodoc += 1
            continue
        except OSError:
            continue                 # tien trinh vua chet giua luc quet - khong phai loi
        giu = False
        for fd in fds:
            try:
                if os.readlink(os.path.join(fdd, fd)) == port:
                    giu = True
                    break
            except OSError:
                continue
        if giu:
            name, cmd = ten_tien_trinh(pid, proc_root)
            holders.append(Holder(pid, name, cmd, la_agvlink(name, cmd)))
    return KetQua(port, holders, kodoc, bo_qua_pid)


def dong_bao_cao(kq, giai_doan=""):
    """Cac dong log cho mot lan kiem. Dong DAU TIEN luon la ket luan ngan gon."""
    gd = (" [%s]" % giai_doan) if giai_doan else ""
    if kq.khac:
        out = ["UART%s: cong %s DANG BI GIU boi tien trinh KHAC agv-link - DUNG, khong nap." % (gd, kq.port)]
        out += ["  %s" % h.mo_ta() for h in kq.khac]
        if kq.cmdline_dai():
            out += ["  dong lenh: %s" % c for c in kq.cmdline_dai()]
        out += ["Cach xu ly: tu dong tien trinh do roi chay lai (vd `pio device monitor`, `Agvterm`,",
                "  `cat` cong serial, mot phien nap khac). CONG CU NAY KHONG TU KILL tien trinh nao."]
        return out
    if kq.agvlink:
        out = ["UART%s: cong %s dang do agv-link giu (%s) - script se tu `systemctl stop agv-link`."
               % (gd, kq.port, ", ".join("PID %d" % h.pid for h in kq.agvlink))]
    else:
        out = ["UART%s: cong %s SACH (khong tien trinh nao dang mo)." % (gd, kq.port)]
    if kq.khong_doc_duoc:
        out.append("  LUU Y: %d tien trinh khong soi duoc /proc (cua user khac) - khong the khang dinh"
                   " tuyet doi la sach." % kq.khong_doc_duoc)
    return out


def _cmdline_dai(self):
    """Dong lenh day du cua cac tien trinh KHAC (chi khi dai hon ten) - de nguoi dung nhan ra."""
    return [h.cmdline for h in self.khac if h.cmdline and h.cmdline != h.name]


KetQua.cmdline_dai = _cmdline_dai
