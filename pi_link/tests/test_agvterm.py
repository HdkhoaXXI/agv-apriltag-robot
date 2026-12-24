"""Test Agvterm (ban 1.5.1, 1.9.0). KHONG mo socket / cong that: `send` va `out` la danh sach gia lap."""
import math
import os
import re
import tempfile
import unittest

from agvlink import agvterm as at
from agvlink import lineedit, protocol

FW = os.path.join(os.path.dirname(__file__), "..", "..", "ESP32_AGV", "src")


def log(text, ms=100):
    return protocol.build("LOG", ms, text).decode("ascii").strip()


def fr(*parts):
    return protocol.build(*parts).decode("ascii").strip()


INFO_MAU = [
    "t08 [MAP]: v 200 mm/s; dwell 0 ms; fix on; PID 0.50/0.80/0.00",
    "V_XE_MAX 200 mm/s (NVS; mac dinh 200) - `vmax <mm/s>` doi; `vmax def` ve mac dinh",
    "acc 500 / dec 500 mm/s2 (mac dinh)",
    "goc ngoc 0.1 do (ok)",
    "tam xe B 159.0 mm (board)",
    "gyro ok: gk 1.0270",
    "bien x -1510..1355 y(tam) -1000..1200 mm",
    "can ok (L 0 R 0) | pin",
    "ToF ok | duong dung xe BAT",
    "ToF bu -21 mm (board; board -21 mm)",
    "log: cat 0 dong",
    "pwr INA219 0x40: pin 3S 11800 mV",
    "i2c MPU: ok | doc 1",
    "cong POSE: tron",
    "nf: T_cho 2000 ms",
    "nf diem (1/4)",
    "pose x 0 y 0 mm th 0.0 do; o (6;4); IDLE loc 1",
    "PAUSE vi: USER (node 1/3)",
]


class Rec:
    """Recorder gia: khong ghi file."""
    def __init__(self):
        self.pin, self.note, self.csv = None, "", []

    def feed(self, body):
        if body.startswith("CSV,"):
            self.csv.append(body)
            return True
        return False


def term(seq=101, color=False):
    sent, out = [], []
    t = at.Term(sent.append, out.append, Rec(), seq=at.Seq(seq), color=color, clock=lambda: "12:34:56")
    return t, sent, out


class Khung(unittest.TestCase):
    def test_do_sang_mrad(self):
        for deg, mrad in ((90, 1571), (180, 3142), (-180, -3142), (-90, -1571), (0, 0), (1, 17), (45.5, 794)):
            self.assertEqual(at.deg_to_mrad(deg), mrad, deg)
        for bad in (180.1, -181, 360, math.inf, math.nan):
            with self.assertRaises(ValueError):
                at.deg_to_mrad(bad)

    def test_so_voi_khung_da_dung(self):
        self.assertEqual(at.turn_frame("90", at.Seq(101)), b"$TURN,101,1571*2F\n")
        self.assertEqual(at.turn_frame("180", at.Seq(104)), b"$TURN,104,3142*2C\n")
        self.assertEqual(at.raw_frame("PAUSE", at.Seq(107)), b"$PAUSE,107*48\n")

    def test_raw_them_tham_so_va_checksum(self):
        out = at.raw_frame("goto, 615, 125", at.Seq(5))
        self.assertEqual(protocol.parse(out), (protocol.OK, ["GOTO", "5", "615", "125"]))
        self.assertEqual(protocol.parse(at.raw_frame("GET,STA", at.Seq(6)))[1], ["GET", "6", "STA"])

    def test_seq_tang_dan_va_quay_vong(self):
        s = at.Seq(59998)
        self.assertEqual([s.next() for _ in range(3)], [59998, 59999, 0])
        for _ in range(50):
            self.assertTrue(0 <= at.Seq().v < 60000)

    def test_lenh_sai_khong_gui_khong_ton_seq(self):
        s = at.Seq(10)
        for line in ("turn", "turn abc", "turn 200", "raw", "raw GOTO,,1", "raw GOTO,1*2",
                     "raw GOTO," + "1" * 130, "raw quay phải"):
            data, err = at.translate(line, s)
            self.assertIsNone(data, line)
            self.assertIn("KHONG gui", err, line)
        self.assertEqual(s.v, 10)

    def test_tu_la_khong_gui(self):
        s = at.Seq(10)
        for line, tu in (("tunr 90", "tunr"), ("STOP", "STOP"), ("quay phải", "quay"), ("sqq 100", "sqq"),
                         ("$PAUSE,107*48", "$PAUSE,107*48"), ("gooo", "gooo")):
            self.assertEqual(at.translate(line, s), (None, "lenh khong hop le: %s (xem lai bang ':help')" % tu))
        self.assertEqual(s.v, 10)

    def test_lenh_thuong_di_nguyen_van(self):
        s = at.Seq(10)
        for line in ("stop", "go", "goto 615 125", "tof bu -21", "help"):
            self.assertEqual(at.translate(line, s), (line.encode() + b"\n", None))
        self.assertEqual(at.translate("   ", s), (None, None))
        for arg in ("sqq 100", "$PAUSE,107*48", "gkk"):                # raw ngoai khung: nguyen van
            self.assertEqual(at.translate("raw " + arg, s), (arg.encode() + b"\n", None))
        self.assertEqual(s.v, 10)


class BangLenh(unittest.TestCase):
    def test_khop_lenh_go_tay_cua_firmware(self):
        src = open(os.path.join(FW, "hwtest", "t08_path.cpp"), encoding="utf-8").read()
        than = src[src.index("static void onRaw("):src.index("static void tick()")]
        self.assertEqual(set(re.findall(r'strcmp\(cmd, "(\w+)"\)', than)), set(at.LENH_FW))

    def test_khop_lenh_go_tay_cua_env_thu(self):
        """LENH_THU = lenh go tay CHI co o env thu (t03/t05/t06/t07/t09 + scan.cpp), tru nhung lenh da co o
        LENH_FW va `turn` (Agvterm tu tao khung $TURN)."""
        tu = set()
        for ten in ("hwtest/t03_encoder.cpp", "hwtest/t05_speed.cpp", "hwtest/t06_move.cpp", "hwtest/t07_odom.cpp",
                    "hwtest/t09_power.cpp", "scan.cpp"):
            src = open(os.path.join(FW, ten), encoding="utf-8").read()
            tu |= set(re.findall(r'strcmp\(cmd, "([a-z0-9_]+)"\)', src))
        self.assertEqual(tu - set(at.LENH_FW) - {"turn"}, set(at.LENH_THU))
        self.assertEqual(set(at.LENH_THU) & set(at.LENH_FW), set())

    def test_lenh_env_thu_gui_nguyen_van(self):
        s = at.Seq(10)
        for line in ("zero", "enc", "cal 1000", "sweep", "jog L", "scan start"):
            self.assertEqual(at.translate(line, s), (line.encode() + b"\n", None))
        self.assertEqual(s.v, 10)

    def test_khop_bang_khung_cua_firmware(self):
        src = open(os.path.join(FW, "protocol.cpp"), encoding="utf-8").read()
        than = src[src.index("CMDS[] = {"):src.index("findCmd(const char")]
        self.assertEqual(set(re.findall(r'\{"([A-Z]+)",', than)), set(at.KHUNG))

    def test_moi_lenh_deu_co_trong_help(self):
        tu = set(re.findall(r"[a-z0-9_]+", " ".join(c for _, ds in at.HELP_NHOM for c, _ in ds)))
        self.assertEqual(set(at.LENH_FW) - tu, set())


def man_hinh(text):
    """Terminal gia toi thieu (\\r, \\n, ESC[K, ESC[nD) -> (cac hang, cot con tro)."""
    hang, cot = [""], 0
    for tok in re.findall(r"\033\[\d*[A-Za-z]|.", text, re.S):
        if tok == "\r":
            cot = 0
        elif tok == "\n":
            hang.append("")
            cot = 0
        elif tok == "\033[K":
            hang[-1] = hang[-1][:cot]
        elif tok.startswith("\033[") and tok.endswith("D"):
            cot -= int(tok[2:-1])
        else:
            hang[-1] = hang[-1][:cot].ljust(cot) + tok + hang[-1][cot + 1:]
            cot += 1
    return hang, cot


LEFT, RIGHT, UP, DOWN, DEL, HOME = "\033[D", "\033[C", "\033[A", "\033[B", "\033[3~", "\033[H"


class SoanDong(unittest.TestCase):
    def go(self, ed, keys):
        return [x for k, x in ed.feed(keys) if k == lineedit.ENTER]

    def test_backspace_mui_ten_ctrl_u(self):
        ed = lineedit.LineEditor()
        self.assertEqual(self.go(ed, "gx\x7fo\r"), ["go"])
        self.assertEqual(self.go(ed, "tun 90" + LEFT * 4 + "r\r"), ["turn 90"])
        self.assertEqual(self.go(ed, "xgo" + HOME + DEL + RIGHT + "t\r"), ["gto"])
        self.assertEqual(self.go(ed, "rac rac\x15stop\r"), ["stop"])

    def test_lich_su_giu_dong_dang_go(self):
        ed = lineedit.LineEditor()
        self.go(ed, "go\rstop\rstop\r\r")
        self.assertEqual(ed.history, ["go", "stop"])
        ed.feed("tur" + UP + UP + UP)
        self.assertEqual(ed.buf, "go")
        ed.feed(DOWN + DOWN)
        self.assertEqual(ed.buf, "tur")

    def test_chuoi_esc_bi_cat_va_ctrl_d(self):
        ed = lineedit.LineEditor()
        for ch in "ab" + LEFT + DEL:
            ed.feed(ch)
        self.assertEqual((ed.buf, ed.pos), ("a", 1))
        ed.feed("\033[15~\033x")                       # F5 la, ESC don le
        self.assertEqual(ed.buf, "ax")
        self.assertEqual(ed.feed("\x04"), [])
        self.assertEqual(ed.feed("\x15\x04"), [(lineedit.EOF, None)])

    def test_log_chen_khong_hong_dong_dang_go(self):
        ed = lineedit.LineEditor()
        s = ed.render()
        ed.feed("goto 615 125" + LEFT * 4)
        s += ed.render() + ed.above("$LOG mot dong rat dai hon dong dang go\n$EVT hai\n")
        hang, cot = man_hinh(s)
        self.assertEqual(hang, ["$LOG mot dong rat dai hon dong dang go", "$EVT hai", "> goto 615 125"])
        self.assertEqual(cot, 2 + len("goto 615"))
        ed.feed("9")                                    # go tiep dung cho
        self.assertEqual(man_hinh(s + ed.render())[0][-1], "> goto 6159 125")

    def test_dong_dai_chi_chiem_mot_hang(self):
        ed = lineedit.LineEditor(width=20)
        ed.feed("a" * 30 + "XYZ")
        hang, cot = man_hinh(ed.render())
        self.assertEqual((len(hang), len(hang[0]) < 20, cot), (1, True, len(hang[0])))
        self.assertTrue(hang[0].endswith("XYZ"))
        ed.feed(HOME)
        self.assertEqual(man_hinh(ed.render())[1], 2)


class Loc(unittest.TestCase):
    def test_mac_dinh_an_odo_sta_va_bat_lai(self):
        t, _, out = term()
        t.on_line(fr("ODO", 1, 0, 0, 0), 1.0)
        t.on_line(fr("STA", 1, "IDLE"), 1.0)
        t.tick(5.0)
        self.assertEqual(out, [])
        t.on_input(":odo on", 5.0)
        out.clear()
        t.on_line(fr("STA", 2, "IDLE"), 6.0)
        self.assertEqual(len(out), 1)
        self.assertIn("$STA,2,IDLE", out[0])
        t.on_input(":odo off", 7.0)
        out.clear()
        t.on_line(fr("ODO", 3, 0, 0, 0), 9.0)
        self.assertEqual(out, [])

    def test_pwr_mac_dinh_an_bat_tat_rieng(self):
        t, sent, out = term()
        pwr = fr("PWR", 1, 3800, "", "", "")
        t.on_line(pwr, 1.0)
        t.tick(5.0)
        self.assertEqual(out, [])
        t.on_input(":odo on", 5.0)                       # :odo khong bat $PWR
        out.clear()
        t.on_line(pwr, 6.0)
        self.assertEqual(out, [])
        t.on_input(":pwr on", 7.0)
        out.clear()
        t.on_line(pwr, 8.0)
        self.assertEqual(out, ["12:34:56  " + pwr])
        t.on_input(":pwr off", 9.0)
        out.clear()
        t.on_line(pwr, 10.0)
        evt = fr("EVT", 2, "LOWBAT", 3380)               # canh bao pin van hien
        t.on_line(evt, 10.0)
        self.assertEqual(out, ["12:34:56  " + evt])
        self.assertEqual(sent, [])
        self.assertIn(":pwr on|off", "\n".join(at.help_lines()))

    def test_su_kien_hien_kem_gio_csv_an_nhung_van_ghi(self):
        t, _, out = term()
        ln = fr("ACK", 101, "TURN")
        t.on_line(ln, 1.0)
        t.on_line(fr("CSV", "NAV", 1, 2), 1.0)
        self.assertEqual(out, ["12:34:56  " + ln])
        self.assertEqual(t.rec.csv, ["CSV,NAV,1,2"])

    def test_mau(self):
        for dau, ma in (("$ACK", "32"), ("$NAK", "31"), ("$EVT", "33")):
            self.assertEqual(at.colorize(dau + ",1*00"), "\033[%sm%s,1*00\033[0m" % (ma, dau))
            self.assertEqual(at.colorize(dau + ",1*00", color=False), dau + ",1*00")
        for ln in ("$LOG,1,x*00", "$BOOT,70*00", "rac", "$ACKX,1"):
            self.assertEqual(at.colorize(ln), ln)


class Info(unittest.TestCase):
    def test_xep_nhom_giu_nguyen_noi_dung(self):
        nhom = dict(at.group_info(INFO_MAU))
        self.assertNotIn("Khac", nhom)
        self.assertEqual(nhom["Chay"], [INFO_MAU[0], INFO_MAU[17]])
        self.assertEqual(nhom["An toan"], [INFO_MAU[7], INFO_MAU[8]])
        self.assertIn(INFO_MAU[9], nhom["Cau hinh"])                 # 'ToF bu' khong lot sang An toan
        self.assertEqual(sorted(x for ds in nhom.values() for x in ds), sorted(INFO_MAU))
        self.assertEqual([n for n, _ in at.group_info(INFO_MAU)], [n for n in at.NHOM if n in nhom])
        self.assertEqual(at.group_info(["dong la"]), [("Khac", ["dong la"])])

    def test_lenh_info(self):
        t, sent, out = term()
        t.on_input(":info", 10.0)
        self.assertEqual(sent, [b"info\n"])
        for i, x in enumerate(INFO_MAU):
            t.on_line(log(x), 10.1 + i * 0.01)
        nak = fr("NAK", 1, "GO", "STATE")
        t.on_line(nak, 10.4)
        self.assertEqual(out, ["12:34:56  " + nak])                  # $NAK khong bi giu
        t.tick(10.5)
        self.assertEqual(len(out), 1)
        t.tick(11.5)
        self.assertEqual(out[1], "== Chay ==")
        self.assertIn("  " + INFO_MAU[16], out)
        self.assertIsNone(t.info)
        out.clear()
        t.on_line(log("sau do"), 12.0)
        self.assertEqual(len(out), 1)                                # het gom thi in binh thuong

    def test_info_khong_tra_loi(self):
        t, _, out = term()
        t.on_input(":info", 0.0)
        t.tick(at.INFO_MAX_S + 0.1)
        self.assertIn("khong nhan dong info", out[0])


class LenhCucBo(unittest.TestCase):
    def test_turn_gui_va_seq_tang(self):
        t, sent, out = term(seq=101)
        t.on_input("turn 90", 0)
        t.on_input("raw PAUSE", 0)
        self.assertEqual(sent[0], b"$TURN,101,1571*2F\n")
        self.assertEqual(protocol.parse(sent[1])[1], ["PAUSE", "102"])
        self.assertIn("[gui] $TURN,101,1571*2F", out[0])

    def test_help_du_nhom_va_khong_gui(self):
        t, sent, out = term()
        t.on_input(":help", 0)
        text = "\n".join(out)
        for n in ("Chay", "Dinh vi", "An toan", "Cau hinh", "Chan doan", "Cuc bo"):
            self.assertIn("== %s ==" % n, text)
        for c in ("turn <do>", "raw <LENH", "goto", "fake", "mbt", "gkcw", "vtest", ":note", ":odo", ":pwr",
                  "Ctrl+U"):
            self.assertIn(c, text)
        self.assertEqual(sent, [])

    def test_lenh_cuc_bo_khong_bao_gio_gui(self):
        t, sent, _ = term()
        for line in (":note thu 1", ":pin 11.8", ":pin x", ":odo", ":show", ":pose on", ":stop", ":", ":helpp"):
            self.assertTrue(t.on_input(line, 0), line)
        self.assertEqual(sent, [])
        self.assertEqual((t.rec.note, t.rec.pin), ("thu 1", 11.8))
        self.assertFalse(t.on_input(":q", 0))
        out = t.out.__self__
        out.clear()
        t.on_input(":helpp", 0)
        t.on_input("tunr 90", 0)
        self.assertEqual(out, ["lenh khong hop le: :helpp (xem lai bang ':help')",
                               "lenh khong hop le: tunr (xem lai bang ':help')"])


class GhiCsv(unittest.TestCase):
    def test_ghi_vao_data_ngay_term(self):
        with tempfile.TemporaryDirectory() as d:
            phien = at.termrec.PhienGhi(d)
            rec = at.termrec.Recorder(phien, 11.9, "thu")
            t = at.Term(lambda b: None, lambda s: None, rec, color=False)
            for body in (("CSV", "META", "MOVE", "L"), ("CSV", "MOVE", 1, 2, 3), ("CSV", "END", "MOVE", "OK")):
                t.on_line(fr(*body), 1.0)
            ngay = os.listdir(d)
            self.assertEqual(len(ngay), 1)
            phien.close()
            self.assertEqual(os.listdir(os.path.join(d, ngay[0])), ["term"])
            files = sorted(os.listdir(os.path.join(d, ngay[0], "term")))
            self.assertEqual([f.rsplit(".", 1)[1] for f in files], ["csv", "log"])
            self.assertTrue(all(f.startswith("term_") for f in files))


if __name__ == "__main__":
    unittest.main()
