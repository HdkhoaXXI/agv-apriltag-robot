"""Kiem tra giai ma thanh ghi cua tools/show_pins.py (khong mo /dev/gpiomem).

Cac tu thanh ghi duoi day la SO DOC THAT tren Pi luc 2026-11-20 (agv-link dang chay duong gpio,
chua nap code): GPIO8/9 o ALT4 (UART4), GPIO17/22 INPUT pull UP va MUC = 1 (keo len trong Pi theo
`gpio=17,22=ip,pu` + 10 kom phia LV cua module BSS138). Day la moc de khoi giai ma lech offset /
lech shift giua cac chan.
"""

import contextlib
import importlib.util
import io
import os
import unittest

_HERE = os.path.dirname(os.path.abspath(__file__))
_SCRIPT = os.path.normpath(os.path.join(_HERE, "..", "tools", "show_pins.py"))


def _load():
    spec = importlib.util.spec_from_file_location("show_pins", _SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


SP = _load()
from agvlink import gpiomux  # noqa: E402

# So doc that 2026-11-20 tren Pi 4 nay.
REGS = {
    gpiomux._GPFSEL0 + 0: 0x1B000000,     # GPFSEL0: GPIO8/9 = ALT4
    gpiomux._GPFSEL0 + 4: 0x00024000,     # GPFSEL1: GPIO17 = INPUT
    gpiomux._GPFSEL0 + 8: 0x12000000,     # GPFSEL2: GPIO22 = INPUT
    gpiomux._GPLEV0: 0xD04243FF,
    gpiomux._PUPPDN0 + 0: 0x4AA45555,
    gpiomux._PUPPDN0 + 4: 0x19AA9AA6,     # GPIO16..31: 17 va 22 = UP
}


def rd(off):
    return REGS[off]


class TestGiaiMa(unittest.TestCase):
    def test_bon_chan_ban_5_20(self):
        p = gpiomux.DEFAULT_PINS
        self.assertEqual(SP.trang_thai(rd, p.tx), ("ALT4", "NONE", 1))
        self.assertEqual(SP.trang_thai(rd, p.rx), ("ALT4", "UP", 1))
        self.assertEqual(SP.trang_thai(rd, p.en), ("INPUT", "UP", 1))
        self.assertEqual(SP.trang_thai(rd, p.boot), ("INPUT", "UP", 1))

    def test_en_nghi_o_muc_HIGH(self):
        """Chan EN (GPIO22) nghi o MUC 1 - day chinh la gia tri cu ma ban cu doc duoc ngay sau khi
        bat OUTPUT (su co 2026-11-20 19:31), nen doc GPLEV mot lan la khong du."""
        self.assertEqual(SP.trang_thai(rd, gpiomux.DEFAULT_PINS.en)[2], 1)

    def test_khong_lech_sang_chan_ben_canh(self):
        # GPIO22 va GPIO23 cung GPFSEL2, cung PUPPDN1 - phai ra ket qua khac nhau
        self.assertEqual(SP.trang_thai(rd, 22), ("INPUT", "UP", 1))
        self.assertEqual(SP.trang_thai(rd, 23), ("INPUT", "DOWN", 0))

    def test_in_bang_khong_ghi_gi(self):
        """in_bang chi goi ham doc; neu co ai do them duong ghi thi test nay vo."""
        seen = []

        def spy(off):
            seen.append(off)
            return REGS[off]

        with contextlib.redirect_stdout(io.StringIO()):
            SP.in_bang(spy, gpiomux.DEFAULT_PINS)
        self.assertTrue(seen)
        self.assertTrue(set(seen) <= set(REGS))


if __name__ == "__main__":
    unittest.main()
