#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Camlive v2 - daemon chay thuong truc tren Pi: chuong trinh DUY NHAT mo camera.
  * phat chung 1 luong (1 camera, nhieu nguoi xem),
  * API BAT/TAT camera, doi do phan giai, chay cam_calibration.py (danh sach lenh co dinh).
Khong co giao dien rieng (tu Pi 2.2.0): trang dieu khien la AGV Live o cong 8083; "/" chuyen huong sang do.
Tat camera / doi do phan giai / chay hieu chuan bi tu choi (409) khi xe hoac lo trinh dang chay.
  Tu bat theo client: client mo /stream.mjpg hoac /snapshot.jpg khi camera dang tat -> camlive tu bat camera,
  cho khung dau roi phat; khong con client nao trong N giay -> tu tat (tru khi da bat bang tay tu web).
  API        GET  /api/status
             POST /api/start | /api/stop            bat/tat luong camera
             POST /api/script/calibration           dung luong, chay cam_calibration.py (xong tu bat lai luong)
             POST /api/script/stop                  dung script dang chay
             GET  /api/lock                         xe dang chay thi khoa ba lenh tren
  Luong      /stream.mjpg  /snapshot.jpg  /live.m3u  /cam.sdp  tcp://<IP>:5000  RTP (--rtp-host)

Chay:  python3 camlive.py [--autostart] [--rtp-host IP] [--http-port 8081] [--tcp-port 5000|0]
       [--no-client-autostart] [--client-idle-stop 30] [--client-start-timeout 8] [--client-stop-grace 5]
Chay luc khoi dong may: bash install_camlive_service.sh
"""
import argparse
import json
import os
import shlex
import signal
import socket
import subprocess
import sys
import threading
import time
from urllib.parse import parse_qs
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

DEFAULT_DEVICE = "/dev/v4l/by-id/usb-icSpring_icspring_camera_202412091011-video-index0"
HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_CALIB_DIR = os.environ.get("CAMLIVE_CALIB_DIR") or os.path.expanduser("~/calibration_codes")
# luat khoa "xe dang chay" dung chung voi Agvtag (hoi pi_map); realpath vi dich vu chay qua lien ket
sys.path.append(os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "pi_nav", "tagview"))
from v4l2mon import lock_from_map          # noqa: E402
UI_PORT = 8083                             # trang AGV Live
BOUNDARY = "frame"

VIRTUAL_IFACES = ("docker", "br-", "veth", "virbr", "lo", "zt", "wg", "tun", "tap")

def get_lan_ips():
    """Tra ve danh sach (ten_giao_dien, ip) cua cac IP LAN hien tai."""
    out = []
    try:
        raw = subprocess.check_output(
            ["ip", "-o", "-4", "addr", "show", "scope", "global"],
            text=True, timeout=3,
        )
        for line in raw.splitlines():
            parts = line.split()
            if len(parts) < 4:
                continue
            name, ip = parts[1], parts[3].split("/")[0]
            if name.startswith("tailscale") or ip.startswith("100."):
                continue
            if name.startswith(VIRTUAL_IFACES):
                continue
            out.append((name, ip))
    except Exception:
        pass
    out.sort(key=lambda x: (not x[0].startswith("eth"), x[0]))
    return out

class FrameHub:
    """Giu khung JPEG moi nhat; moi client cho khung moi bang Condition."""
    def __init__(self):
        self.cond = threading.Condition()
        self.frame = None
        self.seq = 0
        self.last_time = 0.0
        self.count = 0
        self.viewers = 0

    def publish(self, jpeg):
        with self.cond:
            self.frame = jpeg
            self.seq += 1
            self.count += 1
            self.last_time = time.time()
            self.cond.notify_all()

    def reset(self):
        with self.cond:
            self.frame = None
            self.last_time = 0.0
            self.cond.notify_all()

    def wait_next(self, last_seq, timeout=5.0):
        with self.cond:
            self.cond.wait_for(lambda: self.seq != last_seq, timeout=timeout)
            return self.seq, self.frame

    def add_viewer(self, d):
        with self.cond:
            self.viewers += d


hub = FrameHub()
stop_event = threading.Event()      # tat ca daemon
want_stream = threading.Event()     # dang muon phat camera
manual_stream = threading.Event()   # dang bat BANG TAY (web / --autostart): khong tu tat theo client
ctl_lock = threading.RLock()
state = {"proc": None, "script": None, "script_name": "", "resume": False, "cfg": None}

dem_lock = threading.Lock()
demand = {"last": 0.0, "block_until": 0.0, "auto_on": False}   # luot client gan nhat / khoang chan sau khi tat tay


def log(msg):
    print(f">> {time.strftime('%H:%M:%S')} {msg}", flush=True)


def touch_demand():
    """Ghi nhan vua co client dung luong (de dem nguoc tu tat)."""
    with dem_lock:
        demand["last"] = time.time()


def demand_blocked():
    with dem_lock:
        return time.time() < demand["block_until"]


def wait_first_frame(timeout):
    """Cho khung JPEG dau tien sau khi bat camera. True = da co khung."""
    t0 = time.time()
    with hub.cond:
        while hub.frame is None:
            left = timeout - (time.time() - t0)
            if left <= 0 or stop_event.is_set() or not want_stream.is_set():
                break
            hub.cond.wait(min(0.25, left))
        return hub.frame is not None


def ensure_stream_for_client(ip, what):
    """Client goi luong khi camera dang tat -> tu bat va cho khung dau.

    -> (True, "") neu co khung de phat; (False, ly_do) neu khong."""
    a = state["cfg"]
    touch_demand()
    if want_stream.is_set():
        return (True, "") if wait_first_frame(a.client_start_timeout) else \
               (False, "camera dang bat nhung chua co khung hinh")
    if not getattr(a, "client_autostart", True):
        return False, "camera dang tat (tu bat theo client dang tat: --no-client-autostart)"
    if script_running():
        return False, f"dang chay script {state['script_name']}, camera dang duoc script giu"
    if demand_blocked():
        return False, "camera vua duoc tat bang tay tu web; bam 'Bat camera' hoac thu lai sau vai giay"
    with ctl_lock:
        if script_running():
            return False, "dang chay script, camera dang duoc script giu"
        if not want_stream.is_set():
            want_stream.set()
            with dem_lock:
                demand["auto_on"] = True
            log(f"camera bat theo yeu cau client {ip} ({what})")
    if wait_first_frame(a.client_start_timeout):
        return True, ""
    return False, (f"khong mo duoc camera trong {a.client_start_timeout:.0f} s "
                   f"(kiem tra {a.device} va gst-launch-1.0)")


def idle_loop(a):
    """Tu tat camera khi khong con client nao trong client_idle_stop giay (chi khi dang bat tu dong)."""
    while not stop_event.is_set():
        time.sleep(0.5)
        if a.client_idle_stop <= 0 or manual_stream.is_set() or not want_stream.is_set():
            continue
        with dem_lock:
            auto_on, last = demand["auto_on"], demand["last"]
        if not auto_on or script_running():
            continue
        if hub.viewers > 0:
            touch_demand()
            continue
        if time.time() - last < a.client_idle_stop:
            continue
        with ctl_lock:
            if manual_stream.is_set() or not want_stream.is_set() or script_running():
                continue
            log(f"tat sau {a.client_idle_stop:.0f} s khong client")
            with dem_lock:
                demand["auto_on"] = False
        stop_stream()

RES_FILE = os.path.join(HERE, "camlive_res.json")
_sizes_cache = {"t": 0.0, "v": []}


def load_saved_res():
    try:
        with open(RES_FILE, encoding="utf-8") as fh:
            d = json.load(fh)
        return int(d["width"]), int(d["height"])
    except (OSError, ValueError, KeyError, TypeError):
        return None


def supported_sizes(a):
    """Cac kich thuoc MJPG camera ho tro (doc tu v4l2-ctl, cache 60 giay). Rong neu khong doc duoc."""
    if time.time() - _sizes_cache["t"] < 60:
        return _sizes_cache["v"]
    try:
        out = subprocess.run(["v4l2-ctl", "-d", a.device, "--list-formats-ext"],
                             capture_output=True, text=True, timeout=4).stdout
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
        return _sizes_cache["v"]
    sizes, is_mjpg = set(), False
    for line in out.splitlines():
        s = line.strip()
        if s.startswith("["):
            is_mjpg = "'MJPG'" in s
        elif is_mjpg and s.startswith("Size: Discrete"):
            try:
                w, h = s.split()[-1].split("x")
                sizes.add((int(w), int(h)))
            except ValueError:
                pass
    _sizes_cache.update(t=time.time(), v=sorted(sizes))
    return _sizes_cache["v"]


def set_resolution(a, w, h):
    if not (160 <= w <= 4096 and 120 <= h <= 4096):
        return False, "do phan giai ngoai khoang 160x120 .. 4096x4096"
    sizes = supported_sizes(a)
    if sizes and (w, h) not in sizes:
        return False, f"camera khong ho tro MJPG {w}x{h}; ho tro: " + ", ".join(f"{x}x{y}" for x, y in sizes)
    with ctl_lock:
        if script_running():
            return False, "dang chay script, camera dang duoc script giu"
        a.width, a.height = w, h
        p = state["proc"]
    try:
        with open(RES_FILE, "w", encoding="utf-8") as fh:
            json.dump({"width": w, "height": h}, fh)
    except OSError:
        pass
    kill_proc(p)            # capture_loop tu mo lai voi kich thuoc moi neu dang phat
    hub.reset()
    return True, f"da dat {w}x{h}" + (" (dang khoi dong lai luong)" if want_stream.is_set() else "")

SAVE_DIR = os.path.expanduser("~/calibration_images")
MAX_UPLOAD = 8 * 1024 * 1024


def save_snapshot(raw):
    """Luu anh JPEG web gui len vao SAVE_DIR. Ten file do Pi tu dat, khong nhan duong dan tu client."""
    if len(raw) < 1000 or raw[:2] != b"\xff\xd8" or raw[-2:] != b"\xff\xd9":
        return False, "du lieu khong phai anh JPEG hop le"
    try:
        os.makedirs(SAVE_DIR, exist_ok=True)
    except OSError as e:
        return False, f"khong tao duoc thu muc luu: {e}"
    data, ext = raw, ".jpg"
    w, h = state["cfg"].width, state["cfg"].height      # du phong neu khong doc duoc kich thuoc that
    try:                                   # co OpenCV thi doi sang PNG va lay kich thuoc that cua anh
        import cv2
        import numpy as np
        img = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
        if img is not None:
            h, w = img.shape[:2]
            ok, buf = cv2.imencode(".png", img)
            if ok:
                data, ext = buf.tobytes(), ".png"
    except ImportError:
        pass
    base = time.strftime(f"Picture_web_{w}x{h}_%d%m%y_%H%M%S")
    path, k = os.path.join(SAVE_DIR, base + ext), 2
    while os.path.exists(path):
        path = os.path.join(SAVE_DIR, f"{base}_{k}{ext}")
        k += 1
    try:
        with open(path + ".tmp", "wb") as fh:
            fh.write(data)
        os.replace(path + ".tmp", path)
    except OSError as e:
        return False, f"khong ghi duoc file: {e}"
    return True, f"da luu {path} ({w}x{h})"

def build_command(a):
    custom = os.environ.get("CAMLIVE_SRC_CMD")   # chi de kiem thu: lenh tu xuat JPEG ra stdout
    if custom:
        return shlex.split(custom)
    caps = f"image/jpeg,width={a.width},height={a.height},framerate={a.fps}/1"
    q = "queue leaky=downstream max-size-buffers=3"
    parts = [f"v4l2src device={a.device} ! {caps} ! tee name=t",
             f"t. ! {q} ! fdsink fd=1 sync=false"]
    if a.tcp_port:
        parts.append(f"t. ! {q} ! multipartmux ! tcpserversink host=0.0.0.0 port={a.tcp_port} sync=false")
    if a.rtp_host:
        parts.append(f"t. ! {q} ! rtpjpegpay ! udpsink host={a.rtp_host} port={a.rtp_port} sync=false")
    return ["gst-launch-1.0", "-q"] + shlex.split(" ".join(parts))


def read_frames(p):
    """Tach tung khung JPEG (SOI FFD8 ... EOI FFD9) tu stdout cua tien trinh."""
    buf = bytearray()
    while want_stream.is_set() and not stop_event.is_set():
        chunk = p.stdout.read(65536)
        if not chunk:
            return
        buf += chunk
        while True:
            s = buf.find(b"\xff\xd8")
            if s < 0:
                del buf[:-1]          # giu 1 byte phong khi FF nam cuoi chunk
                break
            e = buf.find(b"\xff\xd9", s + 2)
            if e < 0:
                if s > 0:
                    del buf[:s]
                break
            hub.publish(bytes(buf[s:e + 2]))
            del buf[:e + 2]
        if len(buf) > 8 * 1024 * 1024:  # chong tran bo nho khi du lieu hong
            buf.clear()


def kill_proc(p, wait=3.0):
    if p is None or p.poll() is not None:
        return
    p.terminate()
    try:
        p.wait(wait)
    except subprocess.TimeoutExpired:
        p.kill()
        p.wait()


def capture_loop(a):
    """Vong chay nen: khi want_stream bat thi chay gst, camera mat thi tu thu lai sau 2 giay."""
    while not stop_event.is_set():
        if not want_stream.is_set():
            time.sleep(0.2)
            continue
        cmd = build_command(a)
        try:
            p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=0)
        except FileNotFoundError:
            print(">> LOI: khong tim thay gst-launch-1.0 (sudo apt install gstreamer1.0-tools gstreamer1.0-plugins-good)")
            time.sleep(3)
            continue
        state["proc"] = p
        try:
            read_frames(p)
        finally:
            kill_proc(p)
            state["proc"] = None
            hub.reset()
        if want_stream.is_set() and not stop_event.is_set():
            time.sleep(2)


def start_stream():
    with ctl_lock:
        if script_running():
            return False, "dang chay script, camera dang duoc script giu"
        want_stream.set()
        manual_stream.set()                 # bat bang tay: giu bat bat ke co client hay khong
        with dem_lock:
            demand["auto_on"] = False
            demand["block_until"] = 0.0
        log("camera bat bang tay tu web")
        return True, "da bat luong camera"


def stop_stream(wait=True, manual=False):
    with ctl_lock:
        want_stream.clear()
        manual_stream.clear()
        with dem_lock:
            demand["auto_on"] = False
            if manual:
                demand["block_until"] = time.time() + state["cfg"].client_stop_grace
        p = state["proc"]
    kill_proc(p)
    if wait:
        t0 = time.time()
        while state["proc"] is not None and time.time() - t0 < 4:
            time.sleep(0.05)
    hub.reset()


def script_running():
    sp = state["script"]
    return sp is not None and sp.poll() is None


def script_cmd(a, name):
    """Danh sach lenh duoc phep chay tu web. KHONG nhan lenh tu client."""
    if name == "calibration":
        path = os.path.join(a.calib_dir, "cam_calibration.py")
        if not os.path.exists(path):
            return None, f"khong tim thay {path}"
        return [sys.executable, path] + shlex.split(a.calib_args), ""
    return None, "script khong nam trong danh sach cho phep"


def run_script(a, name):
    with ctl_lock:
        if script_running():
            return False, f"dang chay {state['script_name']}"
        cmd, err = script_cmd(a, name)
        if cmd is None:
            return False, err
        state["resume"] = manual_stream.is_set()
        stop_stream(wait=True)              # camera chi mo duoc boi 1 chuong trinh
        time.sleep(0.5)
        state["script"] = subprocess.Popen(cmd, cwd=a.calib_dir, stdin=subprocess.DEVNULL,
                                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        state["script_name"] = name
    threading.Thread(target=watch_script, args=(state["script"],), daemon=True).start()
    return True, f"da chay {name} (pid {state['script'].pid})"


def watch_script(sp):
    sp.wait()
    with ctl_lock:
        if state["script"] is sp and state["resume"]:
            time.sleep(1.5)                 # cho camera/cong duoc nha han
            want_stream.set()
            manual_stream.set()
        state["resume"] = False


def stop_script():
    with ctl_lock:
        sp = state["script"]
        if sp is None or sp.poll() is not None:
            return False, "khong co script dang chay"
    sp.send_signal(signal.SIGINT)           # ngat nhe nhu Ctrl+C de script tu don dep
    def escalate():
        try:
            sp.wait(15)
        except subprocess.TimeoutExpired:
            sp.kill()
    threading.Thread(target=escalate, daemon=True).start()
    return True, "da gui yeu cau dung script"


def all_ips():
    """Tra ve (tailscale_ip, [ip LAN...]). Tailscale = dai 100.64.0.0/10."""
    found = []
    try:
        out = subprocess.run(["tailscale", "ip", "-4"], capture_output=True, text=True, timeout=3)
        found += out.stdout.split() if out.returncode == 0 else []
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
        pass
    try:
        out = subprocess.run(["hostname", "-I"], capture_output=True, text=True, timeout=3)
        found += out.stdout.split()
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
        pass

    def is_ts(ip):
        p = ip.split(".")
        return len(p) == 4 and p[0] == "100" and 64 <= int(p[1]) <= 127
    v4 = [ip for ip in dict.fromkeys(found) if ip.count(".") == 3]
    ts = next((ip for ip in v4 if is_ts(ip)), "")
    lan = [ip for ip in v4 if not is_ts(ip) and not ip.startswith("127.") and not ip.startswith("172.17.")]
    return ts, lan


def local_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


_ip_cache = {"t": 0.0, "v": ("", [])}


def cached_ips():
    if time.time() - _ip_cache["t"] > 30:
        _ip_cache["v"], _ip_cache["t"] = all_ips(), time.time()
    return _ip_cache["v"]


def status_dict(server):
    age = time.time() - hub.last_time if hub.last_time else None
    fresh = age is not None and age < 3
    if script_running():
        stream = "script"
    elif not want_stream.is_set():
        stream = "idle"
    else:
        stream = "streaming" if fresh else "starting"
    ts, lan = cached_ips()
    with dem_lock:
        auto_on = demand["auto_on"]
    return {"stream": stream, "frames": hub.count, "last_frame_age_s": age, "viewers": hub.viewers,
        "manual": manual_stream.is_set(), "auto_on_demand": auto_on,
        "client_autostart": bool(state["cfg"].client_autostart),
        "client_idle_stop_s": state["cfg"].client_idle_stop,
        "script": state["script_name"] if script_running() else "",
        "rtp_host": server.rtp_host, "tcp_port": server.tcp_port,
        "tailscale_ip": ts, "lan_ips": lan, "calib_port": 5000,
        "width": state["cfg"].width, "height": state["cfg"].height, "fps": state["cfg"].fps,
        "sizes": [f"{w}x{h}" for w, h in supported_sizes(state["cfg"])]}


def host_of(handler):
    return handler.headers.get("Host") or f"{local_ip()}:{handler.server.server_port}"


lock_fn = lock_from_map                    # test thay bang ham gia


def ui_host(handler):
    """Ten may trong header Host (bo cong) de chuyen huong sang dung dia chi nguoi dung dang mo."""
    h = host_of(handler)
    name = h[:h.index("]") + 1] if h.startswith("[") and "]" in h else h.split(":")[0]
    return name if name and all(c.isalnum() or c in ".-[]:" for c in name) else local_ip()


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "Camlive/2.0"
    disable_nagle_algorithm = True   # TCP_NODELAY: tranh tre ~50 ms do Nagle/delayed-ACK

    def log_message(self, fmt, *args):   # khong in moi request ra terminal
        pass

    def _send(self, code, body, ctype, extra=None):
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Access-Control-Allow-Origin", "*")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, code, obj):
        self._send(code, json.dumps(obj), "application/json")

    def do_OPTIONS(self):
        self._send(204, b"", "text/plain", {"Access-Control-Allow-Methods": "GET, POST, OPTIONS",
                                            "Access-Control-Allow-Headers": "*",
                                            "Access-Control-Allow-Private-Network": "true"})

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n > MAX_UPLOAD:
            return self._json(413, {"ok": False, "message": "du lieu qua lon"})
        raw = self.rfile.read(n) if n else b""
        path = self.path.split("?", 1)[0]
        a = state["cfg"]
        if path in ("/api/stop", "/api/resolution", "/api/script/calibration"):
            why = lock_fn()
            if why:
                return self._json(409, {"ok": False, "message": f"khoa: {why}", "status": status_dict(self.server)})
        if path == "/api/start":
            ok, msg = start_stream()
        elif path == "/api/stop":
            stop_stream(manual=True)
            log("camera tat bang tay tu web")
            ok, msg = True, "da tat luong camera"
        elif path == "/api/save_snapshot":
            ok, msg = save_snapshot(raw)
        elif path == "/api/resolution":
            try:
                d = json.loads(raw or b"{}")
                ok, msg = set_resolution(a, int(d["width"]), int(d["height"]))
            except (ValueError, KeyError, TypeError):
                ok, msg = False, "thieu hoac sai width/height"
        elif path.startswith("/api/script/"):
            name = path.rsplit("/", 1)[1]
            ok, msg = stop_script() if name == "stop" else run_script(a, name)
        else:
            return self._json(404, {"ok": False, "message": "khong co API nay"})
        self._json(200 if ok else 409, {"ok": ok, "message": msg, "status": status_dict(self.server)})

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path in ("/", "/index.html", "/Cam_Live.html"):
            url = f"http://{ui_host(self)}:{UI_PORT}/#xem"
            return self._send(302, f"Trang camera da chuyen sang AGV Live: {url}\n", "text/plain; charset=utf-8",
                              {"Location": url})
        if path == "/api/lan":
            body = json.dumps([{"iface": n, "ip": i} for n, i in get_lan_ips()]).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if path == "/api/lock":
            why = lock_fn()
            return self._json(200, {"khoa": bool(why), "ly_do": why})
        if path == "/stream.mjpg":
            return self._stream()
        if path in ("/snapshot.jpg", "/snapshot"):
            ok, why = ensure_stream_for_client(self.client_address[0], "snapshot.jpg")
            if not ok:
                return self._send(503, f"Chua co khung hinh tu camera: {why}", "text/plain; charset=utf-8")
            seq, frame = hub.wait_next(-1, timeout=5.0)
            if frame is None:
                return self._send(503, "Chua co khung hinh tu camera", "text/plain; charset=utf-8")
            return self._send(200, frame, "image/jpeg")
        if path in ("/live.m3u", "/live.m3u8"):
            body = f"#EXTM3U\n#EXTINF:-1,Camera Live\nhttp://{host_of(self)}/stream.mjpg\n"
            return self._send(200, body, "audio/x-mpegurl",
                              {"Content-Disposition": 'attachment; filename="live.m3u"'})
        if path == "/cam.sdp":
            cip = self.client_address[0]
            body = f"v=0\r\nm=video {self.server.rtp_port} RTP/AVP 26\r\na=rtpmap:26 JPEG/90000\r\nc=IN IP4 {cip}\r\n"
            return self._send(200, body, "application/sdp",
                              {"Content-Disposition": 'attachment; filename="cam.sdp"'})
        if path in ("/api/status", "/health"):
            return self._json(200, status_dict(self.server))
        self._send(404, "Not found", "text/plain; charset=utf-8")

    def _fps_yeu_cau(self):
        """?fps=N trên /stream.mjpg: 1–30 (kẹp). Không có / không phải số -> None = như cũ (mọi khung)."""
        try:
            v = parse_qs(self.path.split("?", 1)[1]).get("fps", [""])[0] if "?" in self.path else ""
            return min(30.0, max(1.0, float(v))) if v != "" else None
        except (ValueError, IndexError):
            return None

    def _stream(self):
        ok, why = ensure_stream_for_client(self.client_address[0], "stream.mjpg")
        if not ok:
            return self._send(503, f"Camera chua phat: {why}", "text/plain; charset=utf-8")
        self.send_response(200)
        self.send_header("Content-Type", f"multipart/x-mixed-replace; boundary={BOUNDARY}")
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
        self.send_header("Pragma", "no-cache")
        self.send_header("Connection", "close")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.close_connection = True
        hub.add_viewer(1)
        last = -1
        fps = self._fps_yeu_cau()          # chỉ BỎ BỚT khung theo thời gian; không giải mã / nén lại (CPU ≈ 0)
        chu_ky, ke = (1.0 / fps if fps else 0.0), 0.0
        try:
            while not stop_event.is_set() and want_stream.is_set():
                seq, frame = hub.wait_next(last, timeout=5.0)
                if frame is None or seq == last:
                    continue
                last = seq
                touch_demand()
                if chu_ky:
                    now = time.monotonic()
                    if now < ke - 0.004:
                        continue                                  # chưa tới nhịp: bỏ khung này
                    ke = now if now - ke > chu_ky else ke + chu_ky
                self.wfile.write((f"--{BOUNDARY}\r\nContent-Type: image/jpeg\r\n"
                                  f"Content-Length: {len(frame)}\r\n\r\n").encode() + frame + b"\r\n")
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
            pass
        finally:
            hub.add_viewer(-1)


def main():
    ap = argparse.ArgumentParser(description="Camlive daemon: xem chung + dieu khien tu web")
    ap.add_argument("--device", default=DEFAULT_DEVICE)
    ap.add_argument("--width", type=int, default=None)
    ap.add_argument("--height", type=int, default=None)
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--http-port", type=int, default=8081)
    ap.add_argument("--tcp-port", type=int, default=5000, help="0 = tat luong TCP multipart")
    ap.add_argument("--rtp-host", default="", help="IP thiet bi nhan RTP/UDP (bo trong = tat)")
    ap.add_argument("--rtp-port", type=int, default=5000)
    ap.add_argument("--autostart", action="store_true", help="bat luong camera ngay khi daemon khoi dong")
    ap.add_argument("--no-client-autostart", dest="client_autostart", action="store_false",
                    help="TAT viec tu bat camera khi co client goi /stream.mjpg hoac /snapshot.jpg")
    ap.add_argument("--client-idle-stop", type=float, default=30.0,
                    help="tu tat camera sau bao nhieu giay khong con client (0 = khong tu tat); mac dinh 30")
    ap.add_argument("--client-start-timeout", type=float, default=8.0,
                    help="cho khung hinh dau tien bao nhieu giay sau khi tu bat camera; mac dinh 8")
    ap.add_argument("--client-stop-grace", type=float, default=5.0,
                    help="sau khi bam TAT tren web, khong tu bat lai theo client trong bao nhieu giay; mac dinh 5")
    ap.add_argument("--calib-args", default="", help="doi so truyen cho cam_calibration.py")
    ap.add_argument("--calib-dir", default=DEFAULT_CALIB_DIR,
                    help="thu muc chua cam_calibration.py, cung la cwd khi chay (mac dinh $CAMLIVE_CALIB_DIR hoac ~/calibration_codes)")
    a = ap.parse_args()
    a.calib_dir = os.path.abspath(os.path.expanduser(a.calib_dir))
    if not os.path.isfile(os.path.join(a.calib_dir, "cam_calibration.py")):
        print(f"[CANH BAO] khong thay cam_calibration.py trong {a.calib_dir} - nut 'Chay hieu chuan' se bao loi")
    saved = load_saved_res()
    a.width = a.width or (saved[0] if saved else 1280)
    a.height = a.height or (saved[1] if saved else 720)
    state["cfg"] = a

    if a.autostart:
        want_stream.set()
        manual_stream.set()
    threading.Thread(target=capture_loop, args=(a,), daemon=True).start()
    threading.Thread(target=idle_loop, args=(a,), daemon=True).start()

    srv = ThreadingHTTPServer(("0.0.0.0", a.http_port), Handler)
    srv.daemon_threads = True
    srv.rtp_host, srv.rtp_port, srv.tcp_port = a.rtp_host, a.rtp_port, a.tcp_port

    ts, lan = all_ips()
    targets = [("Tailscale", ts)] + [("LAN", x) for x in lan]
    targets = [(n, x) for n, x in targets if x] or [("Local", local_ip())]
    print("\n[ CAMLIVE DAEMON ]")
    for name, ip in targets:
        print(f" |- {name:<9} AGV Live: http://{ip}:{UI_PORT}/   VLC: http://{ip}:{a.http_port}/stream.mjpg"
              + (f"   TCP: tcp://{ip}:{a.tcp_port}" if a.tcp_port else ""))
    print(f" |- Camera: {'DANG PHAT' if a.autostart else 'tat (cho yeu cau tu web hoac client goi luong)'}")
    print(f" |- Tu bat theo client: {'BAT' if a.client_autostart else 'tat'}"
          + (f", tu tat sau {a.client_idle_stop:.0f} s khong client" if a.client_idle_stop > 0 else ", khong tu tat"))
    print(" `- Nhan Ctrl + C de tat daemon\n")

    def shutdown(*_):
        stop_event.set()
        want_stream.clear()
        kill_proc(state["proc"])
        if script_running():
            state["script"].send_signal(signal.SIGINT)
        threading.Thread(target=srv.shutdown, daemon=True).start()

    signal.signal(signal.SIGINT, shutdown)
    signal.signal(signal.SIGTERM, shutdown)
    try:
        srv.serve_forever()
    finally:
        stop_event.set()
        srv.server_close()


if __name__ == "__main__":
    main()
