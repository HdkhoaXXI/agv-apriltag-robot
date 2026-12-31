# -*- coding: utf-8 -*-
"""ĐO nút giữ lái tay bằng mô phỏng (không phải unittest): máy chủ pi_map thật qua HTTP, mạng giả trễ mỗi chiều ngẫu nhiên, agv-link + ESP giả.

    cd pi_map && python3 tests/do_giu.py [số lần giữ]

In: từ lúc thả nút tới lúc ESP nhận lệnh dừng; nếu mất hẳn tin thả thì tới lúc ESP tự ngắt; số lần dừng oan và số lần chạy lại sau khi thả."""
import json
import os
import random
import socket
import statistics
import sys
import tempfile
import threading
import time
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tests  # noqa: F401, E402  (cô lập trạng thái máy thật)
import app as webapp  # noqa: E402
import ctl_watch  # noqa: E402
import esp_ctl  # noqa: E402
from agvlink import protocol  # noqa: E402
from werkzeug.serving import make_server  # noqa: E402


class Esp:
    """agv-link + ESP giả: 3 ms đường UART, luật mã giữ và 300 ms như jog_core.h."""

    def __init__(self, path):
        self.lk, self.chet, self.id, self.t, self.nk = threading.Lock(), set(), None, 0, []       # nk: (lúc, "chay" | "dung" | "tu ngat", mã)
        self.s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.s.bind(path)
        self.s.listen(16)
        threading.Thread(target=self.nhan, daemon=True).start()
        threading.Thread(target=self.canh, daemon=True).start()

    def nhan(self):
        while True:
            c, _ = self.s.accept()
            threading.Thread(target=self.mot, args=(c,), daemon=True).start()

    def mot(self, c):
        with c:
            d = c.recv(4096)
            res, f = protocol.parse(d.strip())
            if res != protocol.OK:
                return
            time.sleep(.003)
            ma, ok = int(f[3]), True
            with self.lk:
                now = time.monotonic()
                if f[2] == "0":
                    self.chet.add(ma)
                    if self.id == ma:
                        self.id = None
                        self.nk.append((now, "dung", ma))
                elif ma in self.chet:
                    ok = False
                else:
                    if self.id != ma:
                        self.nk.append((now, "chay", ma))
                    self.id, self.t = ma, now
            c.sendall(protocol.build("ACK", f[1], "JOG") if ok else protocol.build("NAK", f[1], "JOG", "END"))
            time.sleep(.01)

    def canh(self):
        while True:
            time.sleep(.005)
            with self.lk:
                if self.id is not None and time.monotonic() - self.t > .3:
                    self.chet.add(self.id)
                    self.nk.append((time.monotonic(), "tu ngat", self.id))
                    self.id = None


def main(lan_do=40):
    random.seed(1)
    d = tempfile.mkdtemp(prefix="do_giu_")
    esp = Esp(os.path.join(d, "gia.sock"))
    webapp.CTL = ctl_watch.Deadman(esp_ctl.EspCtl(os.path.join(d, "gia.sock")), webapp.STATE)
    webapp.CTL.khoa = False
    webapp._route().chi_mo_phong = lambda khung=None: ""
    webapp._chua_xac_nhan = lambda body: None
    webapp.QUYEN.xin("ca", "may do", "127.0.0.1")
    webapp.QUYEN.giu = lambda cid: cid == "ca"
    webapp.STATE.apply({"kind": "EVT", "code": "CAP", "ten": "JOG", "gia_tri": 300})
    webapp._giu().da_hoi = True
    sv = make_server("127.0.0.1", 0, webapp.app, threaded=True)
    threading.Thread(target=sv.serve_forever, daemon=True).start()
    goc = f"http://127.0.0.1:{sv.server_port}/api/ctl/"
    threading.Thread(target=lambda: [(webapp.STATE.apply({"kind": "STA", "mode": "IDLE", "loc": 2}), time.sleep(.2)) for _ in iter(int, 1)], daemon=True).start()
    lan, bay = [int(time.time() * 1000)], [0]

    def gui(viec, than, tre):
        def di():
            time.sleep(random.uniform(*tre))
            try:
                r = urllib.request.Request(goc + viec, json.dumps(dict(than, cid="ca")).encode(), {"Content-Type": "application/json"})
                urllib.request.urlopen(r, timeout=5).read()
                time.sleep(random.uniform(*tre))
            except OSError:
                pass
            bay[0] -= viec == "giu"
        bay[0] += viec == "giu"
        threading.Thread(target=di, daemon=True).start()

    print("trễ mỗi chiều | tin thả | thả → ESP dừng (ms): trung vị / lớn nhất | dừng oan | chạy lại sau khi thả")
    for ten, tre in (("gần như 0", (0, .002)), ("50-150 ms", (.05, .15))):
        for mat in (False, True):
            ra, oan, lai = [], 0, 0
            for _ in range(lan_do // 2):
                lan[0] += 1
                n0, t0, giu_s, n = len(esp.nk), time.monotonic(), random.uniform(.4, 1.0), 0
                bay[0] = 0
                while time.monotonic() - t0 < giu_s:                  # như giu.js: 100 ms, tối đa 3 nhịp đang bay
                    if bay[0] < 3:
                        n += 1
                        gui("giu", {"lan": lan[0], "n": n, "huong": "F"}, tre)
                    time.sleep(min(.1, max(0, giu_s - (time.monotonic() - t0))) or .001)
                tha = time.monotonic()
                if not mat:
                    gui("giu_tha", {"lan": lan[0]}, tre)
                time.sleep(.75)
                nk = esp.nk[n0:]
                dung = [t for t, k, _ in nk if k != "chay"]
                oan += sum(t < tha for t in dung)
                lai += sum(k == "chay" for _, k, _ in nk) - 1
                ra += [(t - tha) * 1000 for t in dung if t >= tha][:1]
            print(f"{ten:13} | {'MẤT' if mat else 'tới':7} | {statistics.median(ra):.0f} / {max(ra):.0f} ({len(ra)} lần) | {oan} | {lai}", flush=True)
    sv.shutdown()


if __name__ == "__main__":
    main(*[int(a) for a in sys.argv[1:2]])
