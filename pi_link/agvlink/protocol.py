"""Khung giao thuc Pi <-> ESP32 theo docs/PLAN_AGV_NEW.md muc 3.2.

    $<LENH>,<f1>,<f2>,...*<CS>\n
    CS = XOR 8 bit moi byte GIUA '$' va '*', 2 ky tu hex in hoa.
    Do dai toi da 120 byte (gom '$' va '*CS').
"""

MAX_FRAME = 120

# Ket qua phan tich mot dong
NOT_FRAME = "not_frame"     # dong khong bat dau bang '$' (vd ROM bootloader, firmware cu)
OK = "ok"
BAD_CS = "bad_cs"           # sai checksum
BAD_FMT = "bad_fmt"         # thieu '*CS', qua dai, ky tu la


def checksum(body: bytes) -> int:
    cs = 0
    for b in body:
        cs ^= b
    return cs


def build(cmd: str, *fields) -> bytes:
    body = ",".join([cmd] + [str(f) for f in fields]).encode("ascii")
    return b"$" + body + b"*%02X\n" % checksum(body)


def parse(line: bytes):
    """Tra ve (ket_qua, danh_sach_truong). Truong[0] la ten lenh."""
    line = line.rstrip(b"\r\n")
    if not line.startswith(b"$"):
        return NOT_FRAME, None
    if len(line) > MAX_FRAME:
        return BAD_FMT, None
    star = line.rfind(b"*")
    if star < 0 or len(line) - star != 3:
        return BAD_FMT, None
    body = line[1:star]
    try:
        cs = int(line[star + 1:], 16)
        text = body.decode("ascii")
    except ValueError:
        return BAD_FMT, None
    if not text.isprintable():
        return BAD_FMT, None
    if checksum(body) != cs:
        return BAD_CS, None
    return OK, text.split(",")


def is_valid_raw(line: bytes) -> bool:
    """Che do RAW_ALIVE: dong chi gom ASCII in duoc (+ \\t \\r \\n)."""
    if not line:
        return False
    for b in line:
        if not (32 <= b < 127 or b in (9, 10, 13)):
            return False
    return True
