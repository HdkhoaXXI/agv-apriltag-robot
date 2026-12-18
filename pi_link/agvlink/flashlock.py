"""flashlock.py - KHOA NAP (flash lock): mot file duy nhat noi "dang nap firmware, dung cham UART".

Hang muc G (nguoi dung chot 2026-11-28). Vi sao can:
  - E1 (`uartbusy.py`) la lop PHAT HIEN: no thay ai DANG giu cong, nhung chi thay SAU khi tien trinh
    kia da mo cong. Neu agv-link / Agvterm / localize --send mo cong DUNG LUC esptool dang ghi flash
    thi phat hien la qua muon.
  - Khoa nay la lop NGAN: Agvflash tao `~/agv_link/flash.lock` TRUOC khi dung dich vu va truoc khi
    cham chan nao; moi tien trinh khac thay khoa thi CHO, khong mo cong, khong gui byte nao xuong ESP.
Hai lop KHONG thay the nhau: khoa ngan nguoi tu te, E1 phat hien nguoi khong doc khoa (vd `cat`).

Dac tinh:
  - Ghi NGUYEN TU: ghi file tam roi `os.link` (link that bai neu dich DA CO -> hai Agvflash chay song
    song thi mot cai bi tu choi, khong co cua so tranh chap).
  - Noi dung JSON: pid, thoi diem (epoch + chu), env, duong (gpio/usb), may, lenh.
  - Khoa MO COI (tien trinh da chet, HOAC qua `STALE_S` = 15 phut) -> tu don, co log ro ly do.
    Lam the vi mat dien giua lan nap se de lai khoa vinh vien, va mot khoa mo coi se treo agv-link.
  - KHONG dung `fcntl.flock`: khoa phai doc duoc tu tien trinh khac (de in PID + thoi diem) va phai
    song sot khi tien trinh nap bi kill -9 (luc do PID chet -> mo coi -> tu don).

File nay KHONG mo cong serial, KHONG cham GPIO, khong goi systemctl.
"""
import json
import os
import socket
import sys
import time

LOCK_NAME = "flash.lock"
STALE_S = 900.0            # 15 phut: qua lau thi coi la mo coi (nguoi dung chot)
RUN_DIR = "~/agv_link"


def lock_path(run_dir=None):
    """Duong dan khoa. Mac dinh ~/agv_link/flash.lock (run_dir cua agv-link)."""
    d = run_dir or os.path.expanduser(RUN_DIR)
    return os.path.join(os.path.expanduser(d), LOCK_NAME)


def doc(path=None):
    """Doc khoa -> dict. Khong co file / file hong -> {}. KHONG BAO GIO nem loi."""
    try:
        with open(path or lock_path(), "r") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def con_song(pid):
    """PID con song khong? Khong co quyen gui tin hieu (EPERM) van la CON SONG."""
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return False
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return os.path.isdir("/proc/%d" % pid)


def mo_coi(d, now=None, stale_s=STALE_S, alive=None):
    """Khoa `d` co mo coi khong -> (True/False, ly_do).

    Mo coi = tien trinh tao khoa da chet, hoac khoa qua `stale_s` giay (mat dien giua lan nap).
    Khoa rong / khong co pid cung la mo coi.
    """
    if not d:
        return False, ""
    pid = d.get("pid")
    if not pid:
        return True, "khoa khong co pid"
    if not (alive or con_song)(pid):
        return True, "tien trinh pid %s khong con song" % pid
    t = d.get("t")
    try:
        tuoi = (now if now is not None else time.time()) - float(t)
    except (TypeError, ValueError):
        return True, "khoa khong co thoi diem hop le"
    if tuoi > stale_s:
        return True, "khoa da %.0f phut (> %.0f phut)" % (tuoi / 60.0, stale_s / 60.0)
    return False, ""


def mo_ta(d):
    """Mot dong nguoi doc duoc ve khoa."""
    if not d:
        return "(khong co khoa)"
    return "pid %s, env %s, duong %s, tao luc %s" % (
        d.get("pid", "?"), d.get("env") or "?", d.get("duong") or "?", d.get("luc") or "?")


def _ghi_nguyen_tu(path, noi_dung):
    """Ghi file tam roi os.link -> dich. Tra (True, "") hoac (False, "ton tai"/"loi ...").

    `os.link` that bai voi FileExistsError neu dich DA CO: day chinh la phep "tao neu chua co"
    nguyen tu ma hai Agvflash chay song song can.
    """
    d = os.path.dirname(path) or "."
    try:
        os.makedirs(d, exist_ok=True)
    except OSError as e:
        return False, "khong tao duoc %s: %s" % (d, e)
    tmp = "%s.tmp.%d" % (path, os.getpid())
    try:
        with open(tmp, "w") as f:
            f.write(noi_dung)
            f.flush()
            os.fsync(f.fileno())
        try:
            os.link(tmp, path)
        except FileExistsError:
            return False, "ton tai"
        except OSError:
            # He thong tep khong ho tro hard link -> lui ve rename (kem nguyen tu hon mot chut:
            # rename GHI DE, nen nguoi goi phai da kiem khoa cu truoc do).
            os.replace(tmp, path)
            tmp = None
        return True, ""
    except OSError as e:
        return False, "ghi khoa loi: %s" % e
    finally:
        if tmp:
            try:
                os.unlink(tmp)
            except OSError:
                pass


def tao(env=None, duong=None, path=None, pid=None, now=None, logf=None, stale_s=STALE_S,
        alive=None):
    """G1 + G3: tao khoa nap. Tra (True, d) hoac (False, d_cua_lan_nap_dang_chay).

    Khoa cu con song -> TU CHOI (nguoi goi in PID + thoi diem roi thoat voi rc rieng).
    Khoa cu mo coi    -> don roi tao tiep, co log ly do.
    """
    p = path or lock_path()
    pid = os.getpid() if pid is None else pid
    t = time.time() if now is None else now
    say = logf or (lambda s: None)

    cu = doc(p)
    if cu:
        coi, ly_do = mo_coi(cu, now=t, stale_s=stale_s, alive=alive)
        if coi:
            say("KHOA NAP: khoa MO COI (%s) -> tu don: %s" % (ly_do, mo_ta(cu)))
            try:
                os.unlink(p)
            except OSError as e:
                return False, dict(cu, loi="khong xoa duoc khoa mo coi: %s" % e)
        else:
            return False, cu

    d = {"pid": pid, "t": t, "luc": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(t)),
         "env": env, "duong": duong, "may": socket.gethostname(),
         "lenh": " ".join(sys.argv[:3])}
    ok, loi = _ghi_nguyen_tu(p, json.dumps(d, ensure_ascii=True) + "\n")
    if not ok:
        if loi == "ton tai":
            # Co tien trinh khac vua chen vao giua kiem va ghi -> doc lai va tu choi.
            return False, doc(p) or {"pid": "?", "luc": "?"}
        return False, {"loi": loi}
    say("KHOA NAP: tao %s (%s)" % (p, mo_ta(d)))
    return True, d


def xoa(path=None, pid=None, logf=None, ly_do=""):
    """G2: xoa khoa. Chi xoa khoa CUA MINH (pid khop) - khong bao gio xoa khoa cua tien trinh khac.

    `pid = None` -> os.getpid(). Tra True neu khoa da khong con (xoa duoc, hoac vonkhong co).
    """
    p = path or lock_path()
    me = os.getpid() if pid is None else pid
    say = logf or (lambda s: None)
    d = doc(p)
    if not d:
        if os.path.exists(p):
            try:
                os.unlink(p)        # file hong (khong doc duoc JSON) - don luon
                say("KHOA NAP: xoa %s (file hong)" % p)
                return True
            except OSError:
                return False
        return True
    try:
        cua_minh = int(d.get("pid")) == int(me)
    except (TypeError, ValueError):
        cua_minh = False
    if not cua_minh:
        say("KHOA NAP: KHONG xoa - khoa cua tien trinh khac (%s)" % mo_ta(d))
        return False
    try:
        os.unlink(p)
    except OSError as e:
        say("KHOA NAP: xoa that bai: %s" % e)
        return False
    say("KHOA NAP: xoa%s" % (" (%s)" % ly_do if ly_do else ""))
    return True


def dang_nap(path=None, now=None, stale_s=STALE_S, logf=None, alive=None, don=True):
    """G4: co lan nap nao DANG chay khong -> (True/False, d).

    Dung cho MOI client cua esp.sock va cho agv-link truoc khi mo cong. Khoa mo coi duoc coi la
    KHONG nap (va tu don khi `don` - de mot khoa chet khong treo agv-link mai mai).
    """
    p = path or lock_path()
    d = doc(p)
    if not d:
        return False, {}
    coi, ly_do = mo_coi(d, now=now, stale_s=stale_s, alive=alive)
    if not coi:
        return True, d
    if don:
        try:
            os.unlink(p)
            (logf or (lambda s: None))("KHOA NAP: khoa MO COI (%s) -> da don: %s" % (ly_do, mo_ta(d)))
        except OSError:
            pass
    return False, d


CHO_LOG_S = 15.0        # bao nhieu giay in lai mot dong "dang cho"


def cho_het_nap(path=None, timeout_s=None, sleep=time.sleep, logf=None, now=time.monotonic,
                moi_s=1.0, log_s=CHO_LOG_S, stale_s=STALE_S, alive=None):
    """G4 (phia client): dang nap thi CHO cho den khi khoa bien mat. Tra True = di tiep duoc.

    KHONG bao loi do - dang nap la trang thai BINH THUONG, khong phai loi. Khong gui gi xuong ESP
    trong luc cho (ham nay khong mo socket nao ca).
    `timeout_s = None` -> cho khong gioi han (nhung khoa mo coi tu bien mat sau 15 phut).
    """
    say = logf or (lambda s: None)
    dang, d = dang_nap(path, stale_s=stale_s, alive=alive)
    if not dang:
        return True
    t0 = now()
    say("DANG NAP - cho (%s). Khong mo cong, khong gui gi toi ESP." % mo_ta(d))
    t_log = t0
    while True:
        if timeout_s is not None and now() - t0 >= timeout_s:
            say("DANG NAP - cho qua %.0f s van con khoa -> bo qua lan nay (%s)"
                % (timeout_s, mo_ta(d)))
            return False
        sleep(moi_s)
        dang, d = dang_nap(path, stale_s=stale_s, alive=alive)
        if not dang:
            say("KHOA NAP da bien mat sau %.0f s - di tiep" % (now() - t0))
            return True
        if now() - t_log >= log_s:
            t_log = now()
            say("DANG NAP - van dang cho (%.0f s): %s" % (now() - t0, mo_ta(d)))
