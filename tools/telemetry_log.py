#!/usr/bin/env python3
"""telemetry_log.py - client CHI-DOC cua esp.sock, ghi telemetry ra file (viec E-11, 2026-11-21).

Ly do co file nay: daemon agv-link KHONG luu $PWR / $EVT ra file, chi phat qua esp.sock cho client
dang mo. Khi Pi sap luc 21/11 22:33:08 thi client cuoi da roi tu 21:50:48 -> KHONG co bang chung
dien ap pin nao trong 15 phut truoc su co (xem docs/noi_bo/AUDIT_PENDING_TASKS.md muc E-11).

Nguyen tac (quy tac du an):
  - KHONG mo /dev/ttyUSB* / /dev/ttyAMA* truc tiep: chi noi ~/agv_link/esp.sock.
  - CHI DOC: khong bao gio gui byte nao toi ESP32 (khong shutdown() huong ghi de khong gui EOF).
    Da kiem chung 2026-11-21: hub cua agv-link broadcast cho MOI client, moi client co bo dem rieng
    (endpoints.py: Hub.broadcast + SockClient.out, listen(8), MAX_OUTBUF 64 KiB) -> chay song song
    voi Agvterm KHONG lam ai mat du lieu.
  - Ghi xong moi dong la flush + fsync: Pi sap dot ngot van con dong cuoi.

Ghi gi:
  $PWR  : LAY MAU 1 dong / --pwr-every giay (mac dinh 10 s) - dong giua cac mau bi bo, nhung neu
          truong dien ap nhay qua --pwr-jump mV so voi dong da ghi gan nhat thi ghi NGAY (bat suot ap).
  $EVT / $NAK / $BOOT : ghi NGUYEN VAN moi dong, khong lay mau (day la cac moc can cho hau kiem).
  Them: dong LINK khi mat / noi lai esp.sock, va dong WARN neu qua --no-pwr-warn giay ma khong
  thay $PWR nao.

CAN FIRMWARE CO PHAT $PWR: firmware chinh (src/main.cpp) va env hwtest t07_odom / t08_path / t09_power
(telemetryPwrTick() 1 Hz, them 2026-11-21 - nguoi dung duyet). Cac env hwtest khac (t01..t06) KHONG
phat $PWR - luc do file nay chi ghi duoc $EVT / $NAK / $BOOT (muc WARN / CRIT cua pin van co vi
battPoll() chay o moi env).

Khuon dong ghi ra: <gio Pi ISO> <nhan> <noi dung nguyen van>
"""

import os
import sys

_PI_LINK = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "pi_link")
if _PI_LINK not in sys.path:
    sys.path.insert(0, _PI_LINK)
from agvlink.help_fmt import make_parser  # noqa: E402
from agvlink import flashlock  # noqa: E402 - G4: cho khi dang nap firmware

import errno  # noqa: E402
import re  # noqa: E402
import select  # noqa: E402
import socket  # noqa: E402
import time  # noqa: E402

# Cac ban tin ghi nguyen van, khong lay mau.
GHI_HET = ("$EVT", "$NAK", "$BOOT")
# Ban tin lay mau theo thoi gian.
GHI_MAU = "$PWR"


def gio(t=None):
    t = time.time() if t is None else t
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(t)) + ".%03d" % int((t % 1) * 1000)


class Logger:
    """Ghi file + xoay vong theo dung luong. flush + fsync moi dong."""

    def __init__(self, path, max_bytes, backups):
        self.path = os.path.expanduser(path)
        self.max_bytes = max_bytes
        self.backups = backups
        os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        self.f = open(self.path, "a", encoding="utf-8")
        self.size = self.f.tell()

    def _xoay(self):
        """telemetry.log -> .1 -> .2 ... -> .<backups> (ban cu nhat bi xoa)."""
        self.f.close()
        for i in range(self.backups - 1, 0, -1):
            cu, moi = "%s.%d" % (self.path, i), "%s.%d" % (self.path, i + 1)
            if os.path.exists(cu):
                os.replace(cu, moi)
        if self.backups > 0:
            os.replace(self.path, self.path + ".1")
        else:
            os.unlink(self.path)
        self.f = open(self.path, "a", encoding="utf-8")
        self.size = 0

    def ghi(self, nhan, noi_dung, t=None):
        dong = "%s %-5s %s\n" % (gio(t), nhan, noi_dung)
        if self.max_bytes and self.size + len(dong) > self.max_bytes:
            self._xoay()
        self.f.write(dong)
        self.size += len(dong.encode("utf-8"))
        self.f.flush()
        os.fsync(self.f.fileno())

    def close(self):
        try:
            self.f.close()
        except OSError:
            pass


def mv_cua_pwr(dong):
    """$PWR,<t_ms>,<bat1s_mV>,<cur_mA>,<pow_mW>[,<bat3s_mV>]*CS -> bat1s_mV (int) hoac None neu rong.

    Truong 2 van la ap PIN 1S CUA PI (nghia KHONG doi o ban 5.22 ngay 2026-11-24, khi them truong
    thu 5 = ap pin 3S cua motor) -> ham nay khong can sua, va chay duoc voi ca khung 4 va 5 truong.
    """
    m = re.match(r"^\$PWR,\d+,(-?\d+)?,", dong)
    if not m or not m.group(1):
        return None
    try:
        return int(m.group(1))
    except ValueError:
        return None


def chay(args, log):
    sock_path = os.path.expanduser(args.sock)
    buf = b""
    pwr_cuoi_ghi = 0.0          # moc ghi mau $PWR gan nhat
    pwr_mv_cuoi = None          # mV cua dong $PWR da ghi gan nhat
    pwr_thay_lan_cuoi = None    # moc thay $PWR bat ky (de canh bao khi khong co)
    canh_bao_cuoi = 0.0
    noi_loi_truoc = False

    while True:
        s = None
        # G4: dang nap firmware -> CHO, khong mo socket. Khong phai loi, nen chi ghi dong LINK.
        flashlock.cho_het_nap(logf=lambda m: log.ghi("LINK", m))
        try:
            s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            s.settimeout(5.0)
            s.connect(sock_path)
            s.setblocking(False)
        except OSError as e:
            if s is not None:
                s.close()
            if not noi_loi_truoc:
                log.ghi("LINK", "khong noi duoc %s (%s) - thu lai moi %.0f s"
                        % (sock_path, errno.errorcode.get(e.errno, e), args.retry))
                noi_loi_truoc = True
            time.sleep(args.retry)
            continue

        log.ghi("LINK", "da noi %s (chi doc, khong gui lenh)" % sock_path)
        noi_loi_truoc = False
        buf = b""
        if pwr_thay_lan_cuoi is None:
            pwr_thay_lan_cuoi = time.time()

        while True:
            try:
                r, _, _ = select.select([s], [], [], 1.0)
            except OSError:
                break
            now = time.time()

            if r:
                try:
                    data = s.recv(8192)
                except BlockingIOError:
                    data = None
                except OSError:
                    data = b""
                if data == b"":
                    log.ghi("LINK", "esp.sock dong (agv-link dung hoac khoi dong lai) - se noi lai")
                    break
                if data:
                    buf += data
                    if len(buf) > 1 << 20:      # chan hau: dong qua dai / khong co '\n'
                        buf = buf[-4096:]
                    while b"\n" in buf:
                        raw, buf = buf.split(b"\n", 1)
                        dong = raw.decode("ascii", "replace").strip()
                        if not dong:
                            continue
                        if dong.startswith(GHI_HET):
                            log.ghi("ESP", dong, now)
                        elif dong.startswith(GHI_MAU):
                            pwr_thay_lan_cuoi = now
                            mv = mv_cua_pwr(dong)
                            nhay = (mv is not None and pwr_mv_cuoi is not None
                                    and abs(mv - pwr_mv_cuoi) >= args.pwr_jump)
                            if now - pwr_cuoi_ghi >= args.pwr_every or nhay:
                                log.ghi("PWR", dong + ("   <- nhay >= %d mV" % args.pwr_jump if nhay else ""),
                                        now)
                                pwr_cuoi_ghi = now
                                if mv is not None:
                                    pwr_mv_cuoi = mv

            # Canh bao khi KHONG co $PWR nao: firmware hwtest new_t0x khong goi telemetryPoll().
            if (args.no_pwr_warn and pwr_thay_lan_cuoi is not None
                    and now - pwr_thay_lan_cuoi >= args.no_pwr_warn
                    and now - canh_bao_cuoi >= args.no_pwr_warn):
                log.ghi("WARN", "khong thay $PWR nao trong %.0f s - firmware dang chay co the la env "
                                "hwtest t01..t06 (khong phat $PWR) -> KHONG co dien ap dinh ky"
                        % (now - pwr_thay_lan_cuoi), now)
                canh_bao_cuoi = now

        try:
            s.close()
        except OSError:
            pass
        time.sleep(args.retry)


def main():
    ap = make_parser(
        "telemetry_log.py", "Ghi $PWR / $EVT / $NAK / $BOOT tu esp.sock ra ~/agv_logs/telemetry.log",
        dung=["python3 tools/telemetry_log.py [tuy chon]"],
        vi_du=[("python3 tools/telemetry_log.py", "chay nen thuong tru (crontab @reboot)"),
               ("... --pwr-every 30", "lay mau $PWR 1 dong / 30 s thay vi 10 s"),
               ("tail -f ~/agv_logs/telemetry.log", "xem log dang chay"),
               ("grep LOWBAT ~/agv_logs/telemetry.log*", "tim moi lan bao pin yeu")],
        luu_y=["CHI DOC: khong gui byte nao toi ESP32, khong mo cong serial.",
               "Chay song song duoc voi Agvterm: hub agv-link broadcast cho",
               "  moi client, moi client mot bo dem rieng -> khong ai mat du lieu.",
               "Can firmware CO phat $PWR: hien chi src/main.cpp va env t07_odom / t08_path / t09_power",
               "  (them 2026-11-21). Env hwtest khac (t01..t06) KHONG phat -> chi co $EVT, va log",
               "  se ghi 1 dong WARN nhac dieu nay sau --no-pwr-warn giay.",
               "Ghi xong moi dong la flush + fsync -> Pi sap dot ngot van con dong cuoi."],
        xem_them=["Agvlink --help", "pi_link/README.md", "docs/noi_bo/AUDIT_PENDING_TASKS.md (E-11)"])
    ap.add_argument("--sock", metavar="DUONG", default="~/agv_link/esp.sock",
                    help="socket agv-link (mac dinh: ~/agv_link/esp.sock)")
    ap.add_argument("--log", metavar="DUONG", default="~/agv_logs/telemetry.log",
                    help="file log (mac dinh: ~/agv_logs/telemetry.log)")
    ap.add_argument("--max-bytes", metavar="N", type=int, default=5 * 1024 * 1024,
                    help="dung luong 1 file truoc khi xoay vong [byte] (mac dinh: 5242880 = 5 MiB)")
    ap.add_argument("--backups", metavar="N", type=int, default=5,
                    help="so file cu giu lai .1 .. .N (mac dinh: 5)")
    ap.add_argument("--pwr-every", metavar="S", type=float, default=10.0,
                    help="lay mau $PWR: 1 dong moi bao nhieu giay (mac dinh: 10)")
    ap.add_argument("--pwr-jump", metavar="MV", type=int, default=150,
                    help="dien ap nhay >= bao nhieu mV thi ghi ngay khong cho het chu ky [mV] "
                         "(mac dinh: 150)")
    ap.add_argument("--no-pwr-warn", metavar="S", type=float, default=300.0,
                    help="bao nhieu giay khong thay $PWR thi ghi 1 dong WARN, 0 = tat (mac dinh: 300)")
    ap.add_argument("--retry", metavar="S", type=float, default=5.0,
                    help="cho bao nhieu giay truoc khi noi lai esp.sock (mac dinh: 5)")
    args = ap.parse_args()

    if args.backups < 0 or args.max_bytes < 4096:
        ap.error("--backups phai >= 0 va --max-bytes phai >= 4096")

    log = Logger(args.log, args.max_bytes, args.backups)
    log.ghi("START", "telemetry_log.py pid %d | sock %s | mau $PWR %.0f s (nhay %d mV) | xoay %d MiB x %d"
            % (os.getpid(), args.sock, args.pwr_every, args.pwr_jump,
               args.max_bytes // (1024 * 1024), args.backups))
    try:
        chay(args, log)
    except KeyboardInterrupt:
        log.ghi("STOP", "nhan Ctrl+C -> thoat")
    finally:
        log.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
