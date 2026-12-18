#!/usr/bin/env python3
"""link_stress.py - Bai thu tai (stress test) duong lien ket Pi <-> ESP32 QUA ~/agv_link/esp.sock.

Chi gui lenh `$PING,<seq>*CS` (lenh VO HAI: khong chuyen dong, firmware chi tra `$ACK,<seq>,PING`).
Do: so gui / ACK / mat, RTT min/avg/p50/p99/max, NAK, dong sai khung; so bo dem TO / CS / Khung cua
`agvlink status` truoc - sau bai thu.

AN TOAN - script nay:
  - KHONG mo /dev/ttyAMA* hay /dev/ttyUSB* (chi noi vao Unix socket cua agv-link),
  - KHONG dung / khoi dong lai agv-link, KHONG sudo, KHONG nap code, KHONG cham GPIO,
  - KHONG gui bat ky lenh chuyen dong nao (chi PING),
  - dung seq 0..59999 (dai 60000..65535 danh rieng cho $PING cua agv-link, PLAN 3.2),
  - PING KHONG qua chong lap seq cua firmware (protocol.cpp: `seq >= PROTO_PING_SEQ_MIN ||
    cmd == "PING"` -> khong chong lap) nen gui nhanh bao nhieu cung duoc ACK tung khung,
  - PING la khung hop le -> nap lai watchdog lenh 500 ms cua ESP; khong co setpoint nao duoc dat.

TRAN LY THUYET (115200 8N1 = 11 520 byte/s moi chieu, full duplex):
  khung `$PING,59999*CS\\n` = 15 byte (chieu Pi -> ESP),
  khung `$ACK,59999,PING*CS\\n` = 19 byte (chieu ESP -> Pi)  <- chieu NGHEN
  -> tru nhip PING 5 Hz cua agv-link: toi da ~600 PING/s. Xem --help va `--rate` de biet so tinh
  theo seq thuc te.

Vi du:
    tools/link_stress.py --rate 20  --duration 60
    tools/link_stress.py --rate 100 --duration 60
    tools/link_stress.py --rate 450 --duration 60 --csv /tmp/stress450.csv
"""

import argparse
import collections
import json
import math
import os
import select
import socket
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from agvlink.help_fmt import make_parser  # noqa: E402
from agvlink import protocol  # noqa: E402
from agvlink import flashlock  # noqa: E402 - G4: cho khi dang nap firmware

SEQ_MIN_CLIENT = 0
SEQ_MAX_CLIENT = 59999          # 60000..65535 danh cho agv-link
BITS_PER_BYTE = 10              # 8N1: 1 start + 8 data + 1 stop
RATE_HARD_MAX = 2000.0          # tran cung cua script (khong cho go nham 100000)
DURATION_HARD_MAX = 900.0       # 15 phut
PASS_RTT_P99_MS = 20.0          # tieu chi dat (nguoi dung chot 2026-11-20)

# Bo dem cua agv-link duoc so truoc - sau (ten trong status.json -> cot cua `agvlink status`)
STATUS_COUNTERS = ("timeouts", "cs_err", "frame_err", "tx_lines", "rx_lines", "tx_err", "open_err")
STATUS_COUNTER_LABEL = {"timeouts": "TO", "cs_err": "CS", "frame_err": "Khung"}
# Bo dem toan cuc (ngoai 2 duong) - phai KHONG tang trong bai thu
STATUS_GLOBALS = ("switches", "esp_resets", "reopens", "link_resets", "dropped_tx")


# --------------------------------------------------------------------------- tran ly thuyet
def ping_frame_len(seq=SEQ_MAX_CLIENT):
    """So byte tren day cua khung $PING,<seq>*CS\\n."""
    return len(protocol.build("PING", seq))


def ack_frame_len(seq=SEQ_MAX_CLIENT):
    """So byte tren day cua khung $ACK,<seq>,PING*CS\\n."""
    return len(protocol.build("ACK", seq, "PING"))


def theoretical_max_hz(baud=115200, seq=SEQ_MAX_CLIENT, heartbeat_hz=5.0):
    """Tra ve (hz_tran, hz_chieu_pi_esp, hz_chieu_esp_pi, n_ping, n_ack).

    Hai chieu doc lap (full duplex) nen tran = chieu nao nghen hon. Tru phan nhip PING cua
    agv-link (heartbeat_hz PING + ACK moi giay) vi no dung chung day voi client.
    """
    cap = baud / float(BITS_PER_BYTE)                 # byte/s moi chieu
    n_ping, n_ack = ping_frame_len(seq), ack_frame_len(seq)
    hz_up = (cap - heartbeat_hz * n_ping) / n_ping    # Pi -> ESP
    hz_dn = (cap - heartbeat_hz * n_ack) / n_ack      # ESP -> Pi
    return min(hz_up, hz_dn), hz_up, hz_dn, n_ping, n_ack


# --------------------------------------------------------------------------- thong ke
class Stats:
    def __init__(self):
        self.sent = 0
        self.acked = 0
        self.nak = 0
        self.lost = 0
        self.dup = 0          # ACK/NAK PING khong khop seq dang cho (tra muon / trung)
        self.other = 0        # khung hop le khac ($LOG, $STA, $BOOT...)
        self.bad = 0          # dong sai checksum / sai khung / khong phai khung
        self.late = 0         # so lan nhip gui bi tre > 1 chu ky (Pi khong theo kip --rate)
        self.closed = False   # agv-link dong socket giua bai thu
        self.rtts = []        # ms
        self.t0 = 0.0
        self.elapsed = 0.0

    # --- RTT ---
    def pct(self, q):
        """Phan vi theo hang gan nhat (nearest-rank): p99 = mau thu ceil(0.99*n)."""
        if not self.rtts:
            return float("nan")
        v = sorted(self.rtts)
        i = min(len(v) - 1, max(0, math.ceil(q / 100.0 * len(v)) - 1))
        return v[i]

    def rtt_min(self):
        return min(self.rtts) if self.rtts else float("nan")

    def rtt_max(self):
        return max(self.rtts) if self.rtts else float("nan")

    def rtt_avg(self):
        return sum(self.rtts) / len(self.rtts) if self.rtts else float("nan")

    def rate_hz(self):
        return self.sent / self.elapsed if self.elapsed > 0 else 0.0

    def loss_pct(self):
        return 100.0 * self.lost / self.sent if self.sent else 0.0


def _handle_line(line, now, pending, stats):
    res, f = protocol.parse(line)
    if res != protocol.OK:
        stats.bad += 1
        return
    if f[0] in ("ACK", "NAK") and len(f) >= 3 and f[2] == "PING":
        try:
            s = int(f[1])
        except ValueError:
            stats.other += 1
            return
        t = pending.pop(s, None)
        if t is None:
            stats.dup += 1
        elif f[0] == "ACK":
            stats.acked += 1
            stats.rtts.append((now - t) * 1000.0)
        else:
            stats.nak += 1
    else:
        stats.other += 1


def _expire(order, pending, now, ack_timeout, stats):
    while order:
        s0 = order[0]
        if s0 not in pending:
            order.popleft()
            continue
        if now - pending[s0] > ack_timeout:
            order.popleft()
            del pending[s0]
            stats.lost += 1
            continue
        break


def run_stress(sock, rate, duration, seq_start=SEQ_MIN_CLIENT, seq_max=SEQ_MAX_CLIENT,
               ack_timeout=0.5, monotonic=time.monotonic, progress=None):
    """Gui PING dieu nhip `rate` Hz trong `duration` s tren `sock`, tra ve Stats.

    `sock` can co sendall() / recv() / fileno(). Khong ghi gi ra man hinh (tru `progress`).
    """
    if not (SEQ_MIN_CLIENT <= seq_start <= seq_max <= SEQ_MAX_CLIENT):
        raise ValueError("seq phai nam trong 0..%d (dai cua agv-link la 60000+)" % SEQ_MAX_CLIENT)
    st = Stats()
    period = 1.0 / rate
    pending = {}                       # seq -> t_gui
    order = collections.deque()        # seq theo thu tu gui (de het han som nhat truoc)
    buf = b""
    seq = seq_start
    t0 = monotonic()
    st.t0 = t0
    t_end = t0 + duration
    next_tx = t0
    drain_until = None
    t_prog = t0

    while True:
        now = monotonic()
        if now < t_end:
            if now >= next_tx:
                if now - next_tx > period:     # tre nhip: bam lai moc, khong gui bu don cuc
                    st.late += 1
                    next_tx = now
                try:
                    sock.sendall(protocol.build("PING", seq))
                except OSError:
                    st.closed = True
                    break
                pending[seq] = now
                order.append(seq)
                st.sent += 1
                seq = seq_start if seq >= seq_max else seq + 1
                next_tx += period
            wait = max(0.0, min(next_tx, now + 0.05) - now)
        else:
            if drain_until is None:            # het gio: cho not ACK con treo
                drain_until = now + ack_timeout + 0.05
            if now >= drain_until or not pending:
                break
            wait = min(0.05, drain_until - now)

        try:
            r, _, _ = select.select([sock], [], [], wait)
        except (OSError, ValueError):
            st.closed = True
            break
        now = monotonic()
        if r:
            try:
                data = sock.recv(65536)
            except OSError:
                st.closed = True
                break
            if not data:
                st.closed = True
                break
            buf += data
            while b"\n" in buf:
                i = buf.index(b"\n")
                line, buf = buf[:i + 1], buf[i + 1:]
                _handle_line(line, now, pending, st)
        _expire(order, pending, now, ack_timeout, st)
        if progress is not None and now - t_prog >= 5.0:
            t_prog = now
            progress(st, now - t0)

    st.lost += len(pending)             # con treo luc ket thuc = mat
    pending.clear()
    st.elapsed = monotonic() - t0 if duration <= 0 else min(monotonic() - t0, duration)
    return st


# --------------------------------------------------------------------------- bo dem agv-link
def read_status(path):
    """Doc status.json (chi doc file, khong goi tien trinh nao). Loi -> None."""
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def status_counters(st):
    """Tra ve dict {('duong', 'bo_dem'): gia_tri} + {('*', 'bo_dem_toan_cuc'): gia_tri}."""
    out = {}
    if not st:
        return out
    for name, p in (st.get("paths") or {}).items():
        c = p.get("counters") or {}
        for k in STATUS_COUNTERS:
            out[(name, k)] = int(c.get(k, 0))
    for k in STATUS_GLOBALS:
        out[("*", k)] = int(st.get(k, 0) or 0)
    return out


def counter_deltas(before, after):
    """Chi tra ve cac bo dem CO TANG: {(duong, bo_dem): (truoc, sau, tang)}."""
    d = {}
    for k in sorted(set(before) | set(after)):
        a, b = before.get(k, 0), after.get(k, 0)
        if b != a:
            d[k] = (a, b, b - a)
    return d


def err_delta_sum(deltas):
    """Tong muc tang cua 3 bo dem loi TO / CS / Khung tren moi duong."""
    return sum(v[2] for (path, key), v in deltas.items()
               if path != "*" and key in ("timeouts", "cs_err", "frame_err"))


# --------------------------------------------------------------------------- bao cao
def verdict(st, deltas, rtt_p99_max=PASS_RTT_P99_MS):
    """Tra ve (dat?, danh_sach_ly_do_khong_dat)."""
    bad = []
    if st.closed:
        bad.append("agv-link dong socket giua bai thu")
    if st.sent == 0:
        bad.append("khong gui duoc PING nao")
    if st.lost:
        bad.append("mat %d PING (%.2f%%) - tieu chi: 0" % (st.lost, st.loss_pct()))
    if st.nak:
        bad.append("%d NAK" % st.nak)
    if st.bad:
        bad.append("%d dong sai khung / sai checksum" % st.bad)
    n_err = err_delta_sum(deltas)
    if n_err:
        bad.append("bo dem TO/CS/Khung cua agv-link tang %d - tieu chi: 0" % n_err)
    g = [k for (p, k), v in deltas.items() if p == "*"]
    if g:
        bad.append("agv-link co su kien: " + ", ".join(sorted(g)))
    p99 = st.pct(99)
    if st.rtts and p99 >= rtt_p99_max:
        bad.append("RTT p99 = %.1f ms (tieu chi < %.0f ms)" % (p99, rtt_p99_max))
    return (not bad), bad


def print_report(st, deltas, rate_req, rtt_p99_max=PASS_RTT_P99_MS):
    print("\n==== KET QUA (%.0f Hz yeu cau, %.1f s) ====" % (rate_req, st.elapsed))
    print("  Gui      : %d PING  (nhip thuc te %.1f Hz%s)"
          % (st.sent, st.rate_hz(), ", tre nhip %d lan" % st.late if st.late else ""))
    print("  ACK      : %d" % st.acked)
    print("  MAT      : %d  (%.3f %%)" % (st.lost, st.loss_pct()))
    print("  NAK      : %d" % st.nak)
    print("  ACK la   : %d (khong khop seq dang cho)" % st.dup)
    print("  Khung khac ($LOG/$STA/$BOOT...): %d" % st.other)
    print("  Dong sai khung / sai checksum  : %d" % st.bad)
    if st.rtts:
        print("  RTT (ms) : min %.2f | avg %.2f | p50 %.2f | p99 %.2f | max %.2f"
              % (st.rtt_min(), st.rtt_avg(), st.pct(50), st.pct(99), st.rtt_max()))
    else:
        print("  RTT      : khong co mau")
    print("\n  Bo dem agv-link (truoc -> sau):")
    if not deltas:
        print("    khong bo dem nao thay doi")
    for (path, key), (a, b, dl) in deltas.items():
        label = STATUS_COUNTER_LABEL.get(key, key)
        print("    %-6s %-10s %d -> %d  (%+d)" % (path, label, a, b, dl))
    ok, bad = verdict(st, deltas, rtt_p99_max)
    print("\n  => %s" % ("DAT" if ok else "KHONG DAT"))
    for b in bad:
        print("     - %s" % b)
    return ok


def write_csv(path, st):
    with open(path, "w") as f:
        f.write("# link_stress.py: RTT tung PING (ms)\n")
        f.write("i,rtt_ms\n")
        for i, v in enumerate(st.rtts):
            f.write("%d,%.3f\n" % (i, v))
    print("  CSV RTT: %s (%d dong)" % (path, len(st.rtts)))


# --------------------------------------------------------------------------- main
def build_parser(hz_cap=None):
    ap = make_parser(
        "link_stress.py", "Thu tai duong Pi <-> ESP32 bang $PING qua ~/agv_link/esp.sock",
        dung=["python3 pi_link/tools/link_stress.py [tuy chon]"],
        vi_du=[("... --rate 50 --duration 30", "50 PING/s trong 30 s"),
               ("... --max-hz", "chi in tran ly thuyet roi thoat")],
        luu_y=["Chi doc/ghi esp.sock, khong mo cong serial truc tiep."],
        xem_them=["Agvlink status --help", "pi_link/README.md"])
    ap.add_argument("--rate", type=float, default=20.0, help="so PING moi giay (mac dinh 20)")
    ap.add_argument("--duration", type=float, default=60.0, help="thoi gian chay, giay (mac dinh 60)")
    ap.add_argument("--ack-timeout", type=float, default=0.5, metavar="S",
                    help="cho ACK bao lau truoc khi tinh la MAT (mac dinh 0,5 s)")
    ap.add_argument("--seq-start", type=int, default=0, help="seq dau tien (0..59999)")
    ap.add_argument("--seq-max", type=int, default=SEQ_MAX_CLIENT, help="seq lon nhat truoc khi quay vong")
    ap.add_argument("--sock", default=None, help="duong dan esp.sock (mac dinh: theo config.ini)")
    ap.add_argument("--rtt-p99", type=float, default=PASS_RTT_P99_MS, metavar="MS",
                    help="nguong dat cho RTT p99 (mac dinh 20 ms)")
    ap.add_argument("--csv", default=None, help="ghi RTT tung PING ra file CSV")
    ap.add_argument("--quiet", action="store_true", help="khong in tien do moi 5 s")
    ap.add_argument("--no-status", action="store_true",
                    help="khong doc status.json (khong so bo dem, khong kiem PROTO)")
    ap.add_argument("--force", action="store_true",
                    help="chay du link khong UP/PROTO hoac --rate vuot tran ly thuyet")
    ap.add_argument("--max-hz", action="store_true",
                    help="chi in tran ly thuyet roi thoat (khong noi socket)")
    return ap


def main(argv=None):
    ap = build_parser()
    args = ap.parse_args(argv)

    try:
        from agvlink.config import Config
        cfg = Config()
    except Exception as e:                                  # pragma: no cover
        print("LOI: khong doc duoc pi_link/config.ini: %r" % (e,), file=sys.stderr)
        return 1
    sock_path = args.sock or cfg.sock_path
    hz_cap, hz_up, hz_dn, n_ping, n_ack = theoretical_max_hz(
        cfg.baud, args.seq_max, 1.0 / cfg.heartbeat_s if cfg.heartbeat_s else 0.0)

    print("== Tran ly thuyet @ %d baud 8N1 ==" % cfg.baud)
    print("  khung $PING = %d byte -> chieu Pi  -> ESP: %.0f PING/s" % (n_ping, hz_up))
    print("  khung $ACK  = %d byte -> chieu ESP -> Pi : %.0f PING/s   <- chieu nghen"
          % (n_ack, hz_dn))
    print("  => tran ~%.0f PING/s (da tru nhip PING %.1f Hz cua agv-link)"
          % (hz_cap, 1.0 / cfg.heartbeat_s if cfg.heartbeat_s else 0.0))
    if args.max_hz:
        return 0

    if not (0 < args.rate <= RATE_HARD_MAX):
        print("LOI: --rate phai trong (0; %.0f]" % RATE_HARD_MAX, file=sys.stderr)
        return 1
    if not (0 < args.duration <= DURATION_HARD_MAX):
        print("LOI: --duration phai trong (0; %.0f] s" % DURATION_HARD_MAX, file=sys.stderr)
        return 1
    if args.rate > hz_cap and not args.force:
        print("LOI: --rate %.0f Hz vuot tran ly thuyet %.0f Hz -> se mat PING vi het bang thong,"
              " khong phai vi duong day.\n     Muon thu bao hoa thi them --force."
              % (args.rate, hz_cap), file=sys.stderr)
        return 1

    before = None
    if not args.no_status:
        before = read_status(cfg.status_file)
        if before is None:
            print("LOI: khong doc duoc %s (agv-link khong chay?)" % cfg.status_file, file=sys.stderr)
            return 1
        print("\n== agv-link truoc bai thu ==")
        print("  duong %s, %s/%s, RTT %s ms, phien %s"
              % (before.get("active"), before.get("state"), before.get("mode"),
                 before.get("rtt_ms"), (before.get("phien") or {}).get("state")))
        if (before.get("state"), before.get("mode")) != ("UP", "PROTO") and not args.force:
            print("LOI: link khong phai UP/PROTO -> khong thu tai. (--force de bo qua)",
                  file=sys.stderr)
            return 1

    # G4: dang nap firmware -> CHO (cong cu nay GUI $PING nen tuyet doi khong duoc chen vao).
    flashlock.cho_het_nap(logf=lambda m: print(m, file=sys.stderr))
    try:
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.connect(sock_path)
    except OSError as e:
        print("LOI: khong noi duoc %s: %s" % (sock_path, e), file=sys.stderr)
        return 1
    print("\n== Chay: %.0f Hz x %.0f s qua %s (chi gui $PING) ==" % (args.rate, args.duration, sock_path))

    def progress(st, t):
        print("  [%5.1fs] gui %d, ACK %d, mat %d, RTT p99 %.1f ms"
              % (t, st.sent, st.acked, st.lost, st.pct(99)))

    try:
        st = run_stress(s, args.rate, args.duration, seq_start=args.seq_start,
                        seq_max=args.seq_max, ack_timeout=args.ack_timeout,
                        progress=None if args.quiet else progress)
    except KeyboardInterrupt:
        print("\n(Ctrl+C) - bo bai thu", file=sys.stderr)
        return 130
    finally:
        s.close()

    deltas = {}
    if not args.no_status:
        time.sleep(1.0)                    # cho agv-link ghi status.json (moi 0,5 s)
        deltas = counter_deltas(status_counters(before), status_counters(read_status(cfg.status_file)))
    ok = print_report(st, deltas, args.rate, args.rtt_p99)
    if args.csv:
        write_csv(args.csv, st)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
