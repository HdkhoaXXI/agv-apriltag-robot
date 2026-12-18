"""Kiem tra tools/link_stress.py: tran ly thuyet, vong gui/nhan (socket mo phong), bo dem, ket luan.

Khong mo cong serial, khong can agv-link: "ESP" la mot luong tra loi tren dau kia cua socketpair.
"""

import importlib.util
import os
import socket
import threading
import unittest

_HERE = os.path.dirname(os.path.abspath(__file__))
_SCRIPT = os.path.normpath(os.path.join(_HERE, "..", "tools", "link_stress.py"))


def _load():
    spec = importlib.util.spec_from_file_location("link_stress", _SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


LS = _load()
from agvlink import protocol  # noqa: E402  (sau khi script da dat sys.path)


class FakeEsp(threading.Thread):
    """Doc $PING tren socket, tra $ACK. Co the bo / NAK / lam meo mot so khung."""

    daemon = True

    def __init__(self, sock, drop_every=0, nak_every=0, extra=b"", corrupt_every=0):
        super().__init__()
        self.sock = sock
        self.drop_every = drop_every
        self.nak_every = nak_every
        self.corrupt_every = corrupt_every
        self.extra = extra
        self.n = 0
        self.stop = threading.Event()

    def run(self):
        buf = b""
        self.sock.settimeout(0.05)
        if self.extra:
            self.sock.sendall(self.extra)
        while not self.stop.is_set():
            try:
                data = self.sock.recv(4096)
            except socket.timeout:
                continue
            except OSError:
                return
            if not data:
                return
            buf += data
            while b"\n" in buf:
                i = buf.index(b"\n")
                line, buf = buf[:i + 1], buf[i + 1:]
                res, f = protocol.parse(line)
                if res != protocol.OK or f[0] != "PING":
                    continue
                self.n += 1
                seq = int(f[1])
                if self.drop_every and self.n % self.drop_every == 0:
                    continue
                if self.nak_every and self.n % self.nak_every == 0:
                    out = protocol.build("NAK", seq, "PING", "CS")
                elif self.corrupt_every and self.n % self.corrupt_every == 0:
                    out = b"$ACK,%d,PING*00\n" % seq          # sai checksum
                else:
                    out = protocol.build("ACK", seq, "PING")
                try:
                    self.sock.sendall(out)
                except OSError:
                    return


class SendSpy:
    """Boc socket lai de ghi nho tung byte script gui di."""

    def __init__(self, sock):
        self.sock = sock
        self.seen = []

    def sendall(self, data):
        self.seen.append(data)
        self.sock.sendall(data)

    def recv(self, n):
        return self.sock.recv(n)

    def fileno(self):
        return self.sock.fileno()


class Harness:
    """Cap socket + luong ESP gia; dung trong `with`."""

    def __init__(self, **kw):
        self.a, self.b = socket.socketpair()
        self.esp = FakeEsp(self.b, **kw)

    def __enter__(self):
        self.esp.start()
        return self.a

    def __exit__(self, *exc):
        self.esp.stop.set()
        self.esp.join(timeout=1.0)
        self.a.close()
        self.b.close()
        return False


class TestTheoreticalMax(unittest.TestCase):
    def test_frame_lengths(self):
        # $PING,59999*CS\n = 15 byte ; $ACK,59999,PING*CS\n = 19 byte
        self.assertEqual(LS.ping_frame_len(59999), 15)
        self.assertEqual(LS.ack_frame_len(59999), 19)
        self.assertEqual(LS.ping_frame_len(0), 11)
        self.assertEqual(LS.ack_frame_len(0), 15)

    def test_max_hz_115200(self):
        cap, up, dn, n_ping, n_ack = LS.theoretical_max_hz(115200, 59999, 5.0)
        self.assertEqual((n_ping, n_ack), (15, 19))
        self.assertAlmostEqual(up, 11520.0 / 15 - 5.0, places=3)
        self.assertAlmostEqual(dn, 11520.0 / 19 - 5.0, places=3)
        self.assertEqual(cap, dn)                       # chieu ESP -> Pi nghen hon
        self.assertTrue(595 < cap < 610, cap)           # ~601 PING/s

    def test_max_hz_scales_with_baud(self):
        c1 = LS.theoretical_max_hz(115200)[0]
        c2 = LS.theoretical_max_hz(460800)[0]
        self.assertTrue(3.9 < c2 / c1 < 4.1)


class TestRunStress(unittest.TestCase):
    def test_all_acked(self):
        with Harness() as sock:
            st = LS.run_stress(sock, rate=200.0, duration=0.4, ack_timeout=0.3)
        self.assertGreater(st.sent, 10)
        self.assertEqual(st.lost, 0)
        self.assertEqual(st.acked, st.sent)
        self.assertEqual((st.nak, st.bad, st.dup, st.other), (0, 0, 0, 0))
        self.assertEqual(len(st.rtts), st.sent)
        self.assertGreater(st.rate_hz(), 50.0)
        self.assertFalse(st.closed)
        self.assertEqual(st.loss_pct(), 0.0)

    def test_loss_counted(self):
        with Harness(drop_every=3) as sock:
            st = LS.run_stress(sock, rate=100.0, duration=0.4, ack_timeout=0.1)
        self.assertGreater(st.lost, 0)
        self.assertEqual(st.sent, st.acked + st.lost)
        self.assertGreater(st.loss_pct(), 20.0)

    def test_nak_and_bad_and_other(self):
        with Harness(nak_every=4, corrupt_every=5, extra=protocol.build("BOOT", 1)) as sock:
            st = LS.run_stress(sock, rate=100.0, duration=0.4, ack_timeout=0.2)
        self.assertGreater(st.nak, 0)
        self.assertGreater(st.bad, 0)            # khung ACK sai checksum
        self.assertGreater(st.other, 0)          # $BOOT
        # khung sai checksum -> khong ghep duoc seq -> tinh la MAT
        self.assertGreater(st.lost, 0)

    def test_seq_wraps_without_dup(self):
        with Harness() as sock:
            st = LS.run_stress(sock, rate=300.0, duration=0.3, seq_start=0, seq_max=4,
                               ack_timeout=0.2)
        self.assertGreater(st.sent, 5)           # da quay vong it nhat 1 lan
        self.assertEqual(st.dup, 0)

    def test_seq_out_of_client_range_refused(self):
        a, b = socket.socketpair()
        try:
            with self.assertRaises(ValueError):
                LS.run_stress(a, rate=10.0, duration=0.1, seq_start=60000, seq_max=65535)
            with self.assertRaises(ValueError):
                LS.run_stress(a, rate=10.0, duration=0.1, seq_start=0, seq_max=60000)
        finally:
            a.close()
            b.close()

    def test_closed_socket_marked(self):
        a, b = socket.socketpair()
        b.close()
        try:
            st = LS.run_stress(a, rate=100.0, duration=1.0, ack_timeout=0.1)
        finally:
            a.close()
        self.assertTrue(st.closed)

    def test_only_ping_is_sent(self):
        """Khong duoc gui bat ky lenh nao khac PING (nhat la lenh chuyen dong)."""
        with Harness() as sock:
            spy = SendSpy(sock)
            LS.run_stress(spy, rate=200.0, duration=0.2, ack_timeout=0.2)
        seen = spy.seen
        self.assertTrue(seen)
        for d in seen:
            res, f = protocol.parse(d)
            self.assertEqual(res, protocol.OK)
            self.assertEqual(f[0], "PING")
            self.assertTrue(0 <= int(f[1]) <= LS.SEQ_MAX_CLIENT)


class TestStats(unittest.TestCase):
    def test_percentiles(self):
        st = LS.Stats()
        st.rtts = [float(i) for i in range(1, 101)]
        st.sent, st.acked, st.elapsed = 100, 100, 10.0
        self.assertEqual(st.rtt_min(), 1.0)
        self.assertEqual(st.rtt_max(), 100.0)
        self.assertAlmostEqual(st.rtt_avg(), 50.5)
        self.assertEqual(st.pct(50), 50.0)      # hang gan nhat: mau thu 50
        self.assertEqual(st.pct(99), 99.0)
        self.assertEqual(st.rate_hz(), 10.0)

    def test_empty_rtt_is_nan(self):
        st = LS.Stats()
        self.assertNotEqual(st.pct(99), st.pct(99))      # NaN


class TestCounters(unittest.TestCase):
    ST = {
        "switches": 1, "esp_resets": 0, "reopens": 0, "link_resets": 0, "dropped_tx": 0,
        "paths": {
            "usb": {"counters": {}},
            "gpio": {"counters": {"timeouts": 2, "cs_err": 0, "frame_err": 1,
                                  "tx_lines": 100, "rx_lines": 100}},
        },
    }

    def test_status_counters(self):
        c = LS.status_counters(self.ST)
        self.assertEqual(c[("gpio", "timeouts")], 2)
        self.assertEqual(c[("gpio", "frame_err")], 1)
        self.assertEqual(c[("usb", "timeouts")], 0)
        self.assertEqual(c[("*", "switches")], 1)
        self.assertEqual(LS.status_counters(None), {})

    def test_deltas_only_changes(self):
        after = {"switches": 1, "esp_resets": 0, "reopens": 0, "link_resets": 0, "dropped_tx": 0,
                 "paths": {"usb": {"counters": {}},
                           "gpio": {"counters": {"timeouts": 5, "cs_err": 0, "frame_err": 1,
                                                 "tx_lines": 200, "rx_lines": 200}}}}
        d = LS.counter_deltas(LS.status_counters(self.ST), LS.status_counters(after))
        self.assertEqual(d[("gpio", "timeouts")], (2, 5, 3))
        self.assertNotIn(("gpio", "frame_err"), d)       # khong doi -> khong bao
        self.assertEqual(LS.err_delta_sum(d), 3)         # tx/rx_lines khong tinh la loi

    def test_tx_rx_lines_not_errors(self):
        d = {("gpio", "tx_lines"): (1, 9, 8), ("gpio", "rx_lines"): (1, 9, 8)}
        self.assertEqual(LS.err_delta_sum(d), 0)


class TestVerdict(unittest.TestCase):
    def _good(self):
        st = LS.Stats()
        st.sent = st.acked = 100
        st.elapsed = 1.0
        st.rtts = [4.0] * 100
        return st

    def test_pass(self):
        ok, bad = LS.verdict(self._good(), {})
        self.assertTrue(ok, bad)
        self.assertEqual(bad, [])

    def test_loss_fails(self):
        st = self._good()
        st.lost = 1
        ok, bad = LS.verdict(st, {})
        self.assertFalse(ok)
        self.assertIn("mat 1 PING", " ".join(bad))

    def test_counter_growth_fails(self):
        ok, bad = LS.verdict(self._good(), {("gpio", "cs_err"): (0, 2, 2)})
        self.assertFalse(ok)
        self.assertIn("TO/CS/Khung", " ".join(bad))

    def test_esp_reset_fails(self):
        ok, bad = LS.verdict(self._good(), {("*", "esp_resets"): (0, 1, 1)})
        self.assertFalse(ok)
        self.assertIn("esp_resets", " ".join(bad))

    def test_p99_fails(self):
        st = self._good()
        st.rtts = [4.0] * 90 + [25.0] * 10
        ok, bad = LS.verdict(st, {})
        self.assertFalse(ok)
        self.assertIn("p99", " ".join(bad))

    def test_tx_rx_lines_growth_is_ok(self):
        ok, bad = LS.verdict(self._good(), {("gpio", "tx_lines"): (0, 100, 100),
                                            ("gpio", "rx_lines"): (0, 100, 100)})
        self.assertTrue(ok, bad)


class TestCli(unittest.TestCase):
    def test_defaults(self):
        a = LS.build_parser().parse_args([])
        self.assertEqual((a.rate, a.duration), (20.0, 60.0))
        self.assertEqual(a.rtt_p99, 20.0)
        self.assertFalse(a.force)

    def test_steps(self):
        for hz in (20, 100, 450):
            a = LS.build_parser().parse_args(["--rate", str(hz), "--duration", "60"])
            self.assertEqual(a.rate, float(hz))

    def test_help_has_no_motion_command(self):
        txt = LS.build_parser().format_help()
        for cmd in ("VEL", "WHL", "PWM", "GO,", "GOTO", "SPD"):
            self.assertNotIn(cmd, txt)
        self.assertIn("PING", txt)


if __name__ == "__main__":
    unittest.main()
