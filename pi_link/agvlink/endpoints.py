"""Diem ket noi on dinh cho chuong trinh khac (khong phu thuoc duong vat ly).

  ~/agv_link/esp.sock : Unix socket (SOCK_STREAM), nhieu client cung luc.
  ~/agv_link/esp      : symlink toi PTY, mo nhu cong serial (pyserial, minicom, screen).

Ca hai: ESP -> client = tung dong nguyen ven; client -> ESP = gom du 1 dong roi moi gui
(de khong xen giua nhip PING cua agv-link).
"""

import errno
import logging
import os
import pty
import select
import socket
import tty

log = logging.getLogger("agvlink")
MAX_LINE = 512
MAX_OUTBUF = 64 * 1024


class _LineBuf:
    def __init__(self):
        self.buf = b""

    def feed(self, data):
        self.buf += data
        lines = []
        while True:
            i = self.buf.find(b"\n")
            if i < 0:
                break
            lines.append(self.buf[:i + 1])
            self.buf = self.buf[i + 1:]
        if len(self.buf) > MAX_LINE:          # dong qua dai khong co \n: day ra luon
            lines.append(self.buf)
            self.buf = b""
        return lines


class SockClient:
    def __init__(self, conn):
        self.conn = conn
        self.conn.setblocking(False)
        self.inbuf = _LineBuf()
        self.out = b""
        self.dropped = 0

    def fileno(self):
        return self.conn.fileno()


class Hub:
    def __init__(self, cfg):
        self.cfg = cfg
        os.makedirs(cfg.run_dir, exist_ok=True)
        # Unix socket
        try:
            os.unlink(cfg.sock_path)
        except FileNotFoundError:
            pass
        self.srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.srv.bind(cfg.sock_path)
        os.chmod(cfg.sock_path, 0o660)
        self.srv.listen(8)
        self.srv.setblocking(False)
        self.clients = []
        # PTY
        self.pty_master, slave = pty.openpty()
        tty.setraw(slave)
        name = os.ttyname(slave)
        os.close(slave)                 # khong giu slave: biet duoc khi nao co client mo
        os.set_blocking(self.pty_master, False)
        tmp = cfg.pty_link + ".tmp"
        try:
            os.unlink(tmp)
        except FileNotFoundError:
            pass
        os.symlink(name, tmp)
        os.replace(tmp, cfg.pty_link)
        self.pty_name = name
        self.pty_in = _LineBuf()
        self.pty_open = False
        self.dropped_tx = 0             # dong tu client bi bo vi khong co link

    # --- danh sach fd cho select ---
    def rfds(self):
        fds = [self.srv] + self.clients
        if self.pty_open:
            fds.append(self.pty_master)
        return fds

    def wfds(self):
        return [c for c in self.clients if c.out]

    def poll_pty(self):
        """Kiem tra co ai dang mo PTY (khong HUP) hay khong."""
        p = select.poll()
        p.register(self.pty_master, select.POLLIN | select.POLLHUP)
        ev = dict(p.poll(0)).get(self.pty_master, 0)
        was = self.pty_open
        self.pty_open = not (ev & select.POLLHUP)
        if self.pty_open != was:
            log.info("PTY %s: %s", self.pty_name, "co client mo" if self.pty_open else "khong co client")

    new_client = False          # co client socket moi noi (daemon doc roi ha co)

    def n_clients(self):
        return len(self.clients) + (1 if self.pty_open else 0)

    # --- xu ly su kien, tra ve cac dong client muon gui toi ESP ---
    def handle_readable(self, fd):
        lines = []
        if fd is self.srv:
            try:
                conn, _ = self.srv.accept()
                self.clients.append(SockClient(conn))
                self.new_client = True
                log.info("socket: client moi (tong %d)", len(self.clients))
            except OSError:
                pass
        elif fd is self.pty_master:
            try:
                data = os.read(self.pty_master, 4096)
                lines = self.pty_in.feed(data)
            except OSError as e:
                if e.errno == errno.EIO:
                    self.pty_open = False
        elif isinstance(fd, SockClient):
            try:
                data = fd.conn.recv(4096)
            except BlockingIOError:
                data = None
            except OSError:
                data = b""
            if data == b"":
                self._drop(fd)
            elif data:
                lines = fd.inbuf.feed(data)
        return lines

    def handle_writable(self, c):
        try:
            n = c.conn.send(c.out)
            c.out = c.out[n:]
        except BlockingIOError:
            pass
        except OSError:
            self._drop(c)

    def _drop(self, c):
        try:
            c.conn.close()
        except OSError:
            pass
        if c in self.clients:
            self.clients.remove(c)
        log.info("socket: client roi (con %d)", len(self.clients))

    def broadcast(self, line):
        for c in self.clients:
            if len(c.out) + len(line) > MAX_OUTBUF:
                c.dropped += 1
            else:
                c.out += line
        if self.pty_open:
            try:
                os.write(self.pty_master, line)
            except OSError:
                pass

    def close(self):
        for c in list(self.clients):
            self._drop(c)
        for fn in (self.cfg.sock_path, self.cfg.pty_link):
            try:
                os.unlink(fn)
            except OSError:
                pass
        self.srv.close()
        os.close(self.pty_master)
