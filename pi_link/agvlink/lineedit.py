"""Bo soan 1 dong cho terminal che do cbreak, de log in chen KHONG lam hong dong dang go (Agvterm).

Thuan Python, khong dung I/O: `feed(ky tu)` nhan phim, `render()` / `above()` tra ve chuoi de ghi ra man hinh.
Dong dai hon man hinh thi CUON NGANG (luon chiem dung 1 hang) - de xoa va ve lai duoc chac chan.

Phim: Backspace, Delete, mui ten trai / phai, Home / End (Ctrl+A / Ctrl+E), Ctrl+U xoa ca dong,
Ctrl+K xoa toi cuoi, mui ten len / xuong = lich su, Enter, Ctrl+D tren dong rong = thoat.
"""

ENTER, EOF = "enter", "eof"
_CLEAR = "\r\033[K"

# chuoi ESC -> ten phim
_SEQ = {"[A": "up", "[B": "down", "[C": "right", "[D": "left", "OA": "up", "OB": "down", "OC": "right",
        "OD": "left", "[H": "home", "[F": "end", "OH": "home", "OF": "end", "[1~": "home", "[4~": "end",
        "[7~": "home", "[8~": "end", "[3~": "del"}


class LineEditor:
    def __init__(self, prompt="> ", width=80):
        self.prompt = prompt
        self.width = width
        self.buf = ""
        self.pos = 0
        self.history = []
        self._hi = 0                    # vi tri dang xem trong lich su (len(history) = dong dang soan)
        self._draft = ""
        self._esc = None                # None = khong o trong chuoi ESC

    # ---------------------------------------------------------- phim
    def feed(self, text):
        """-> danh sach su kien (ENTER, dong) / (EOF, None)."""
        ev = []
        for ch in text:
            if self._esc is not None:
                if self._escape(ch):
                    continue
            if ch == "\033":
                self._esc = ""
            elif ch in "\r\n":
                ev.append((ENTER, self._enter()))
            elif ch in "\x7f\x08":
                if self.pos:
                    self.buf = self.buf[:self.pos - 1] + self.buf[self.pos:]
                    self.pos -= 1
            elif ch == "\x15":          # Ctrl+U
                self.buf, self.pos = "", 0
            elif ch == "\x0b":          # Ctrl+K
                self.buf = self.buf[:self.pos]
            elif ch == "\x01":
                self._key("home")
            elif ch == "\x05":
                self._key("end")
            elif ch == "\x04":          # Ctrl+D
                if not self.buf:
                    ev.append((EOF, None))
                else:
                    self._key("del")
            elif ch.isprintable():
                self.buf = self.buf[:self.pos] + ch + self.buf[self.pos:]
                self.pos += 1
        return ev

    def _escape(self, ch):
        """Gom chuoi ESC (co the bi cat giua 2 lan doc). False = ky tu nay khong thuoc chuoi ESC."""
        if self._esc == "":
            if ch in "[O":
                self._esc = ch
                return True
            self._esc = None            # ESC don le -> bo, xu ly ch binh thuong
            return False
        if ch < " ":                    # chuoi hong
            self._esc = None
            return False
        self._esc += ch
        if self._esc[0] == "O" or "@" <= ch <= "~":
            self._key(_SEQ.get(self._esc))
            self._esc = None
        return True

    def _key(self, k):
        if k == "left":
            self.pos = max(0, self.pos - 1)
        elif k == "right":
            self.pos = min(len(self.buf), self.pos + 1)
        elif k == "home":
            self.pos = 0
        elif k == "end":
            self.pos = len(self.buf)
        elif k == "del":
            self.buf = self.buf[:self.pos] + self.buf[self.pos + 1:]
        elif k == "up" and self._hi > 0:
            if self._hi == len(self.history):
                self._draft = self.buf
            self._hi -= 1
            self._set(self.history[self._hi])
        elif k == "down" and self._hi < len(self.history):
            self._hi += 1
            self._set(self._draft if self._hi == len(self.history) else self.history[self._hi])

    def _set(self, s):
        self.buf, self.pos = s, len(s)

    def _enter(self):
        line = self.buf
        if line.strip() and (not self.history or self.history[-1] != line):
            self.history.append(line)
        self._hi, self._draft = len(self.history), ""
        self._set("")
        return line

    # ---------------------------------------------------------- ve
    def render(self):
        """Ve lai dong dang go, de con tro dung vi tri."""
        room = max(8, self.width - len(self.prompt) - 1)
        start = max(0, self.pos - room)
        view = self.buf[start:start + room]
        back = len(view) - (self.pos - start)
        return _CLEAR + self.prompt + view + ("\033[%dD" % back if back else "")

    def above(self, text):
        """In `text` (ket thuc bang '\\n') PHIA TREN dong dang go."""
        return _CLEAR + text + self.render()
