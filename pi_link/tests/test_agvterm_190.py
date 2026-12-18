"""Test ban 1.9.0: :raw, nhat ky phien, tach log nguoi dung / log nen, `Agvterm lenh`, lenh cu.

KHONG mo socket / cong that: HOME tro vao thu muc tam, esp.sock thay bang socketpair / gia lap.
"""
import io
import os
import socket
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

from agvlink import agvterm as at
from agvlink import cli, protocol


def fr(*parts):
    return protocol.build(*parts).decode("ascii").strip()


class Goc(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = tmp.name

    def mo(self):
        phien = at.termrec.PhienGhi(os.path.join(self.d, "data"))
        self.addCleanup(phien.close)
        sent, out = [], []
        rec = at.termrec.Recorder(phien, None, "")
        t = at.Term(sent.append, out.append, rec, seq=at.Seq(101), color=True, clock=lambda: "12:34:56",
                    nhat_ky=phien)
        return t, sent, out, phien

    def doc(self, path):
        with open(path, encoding="utf-8") as f:
            return f.read()


class XemTho(Goc):
    def test_raw_in_nguyen_moi_khung_khong_loc_khong_mau(self):
        t, sent, out, _ = self.mo()
        t.on_input(":raw on", 0.0)
        out.clear()
        dong = [fr("ODO", 1, 0, 0, 0), fr("ODO", 2, 0, 0, 0), fr("STA", 1, "IDLE"), fr("PWR", 1, 3800),
                fr("ACK", 5, "POSE"), fr("CSV", "NAV", 1, 2), fr("NAK", 6, "GO", "STATE"), "rac khong khung"]
        with redirect_stderr(io.StringIO()):
            for ln in dong:
                t.on_line(ln, 1.0)
        t.tick(20.0)
        self.assertEqual(out, dong)
        self.assertEqual(sent, [])
        self.assertEqual(t.rec.rows, 1)                    # $CSV van ghi file

    def test_raw_off_ve_lai_nhu_cu_va_info(self):
        t, sent, out, _ = self.mo()
        t.on_input(":raw on", 0.0)
        t.on_input(":info", 0.0)                           # dang xem tho: khong gom nhom
        out.clear()
        ln = fr("LOG", 1, "pose x 0")
        t.on_line(ln, 0.1)
        self.assertEqual(out, [ln])
        t.on_input(":raw off", 1.0)
        out.clear()
        t.on_line(fr("ODO", 3, 0, 0, 0), 2.0)
        t.on_line(fr("PWR", 1, 3800), 2.0)
        t.tick(9.0)
        self.assertEqual(out, [])
        self.assertEqual(sent, [b"info\n"])

    def test_raw_thieu_tham_so_khong_gui_va_khac_voi_raw_gui(self):
        t, sent, out, _ = self.mo()
        t.on_input(":raw", 0.0)
        self.assertIn("KHONG gui gi", out[-1])
        self.assertFalse(t.raw)
        t.on_input("raw PAUSE", 0.0)
        self.assertEqual(protocol.parse(sent[0])[1], ["PAUSE", "101"])
        self.assertIn(":raw on|off", "\n".join(at.help_lines()))


class NhatKy(Goc):
    def test_log_co_lenh_va_tra_loi_co_gio_khong_co_dong_dinh_ky(self):
        t, _, _, phien = self.mo()
        t.on_input("turn 90", 0.0)
        t.on_input("tunr 90", 0.0)
        t.on_input(":note abc", 0.0)
        for ln in (fr("ACK", 101, "TURN"), fr("NAK", 1, "GO", "STATE"), fr("EVT", 2, "PATH_DONE"),
                   fr("LOG", 3, "xin chao"), fr("ODO", 1, 0, 0, 0), fr("STA", 1, "IDLE"), fr("PWR", 1, 3800)):
            t.on_line(ln, 1.0)
        txt = self.doc(phien.log_path)
        for x in ("> turn 90", "[gui] $TURN,101,1571*", "> tunr 90", "lenh khong hop le: tunr", "> :note abc",
                  "$ACK,101,TURN", "$NAK,1,GO", "$EVT,2,PATH_DONE", "$LOG,3,xin chao"):
            self.assertIn(x, txt)
        for x in ("$ODO", "$STA", "$PWR"):
            self.assertNotIn(x, txt)
        for ln in txt.splitlines()[1:]:
            self.assertRegex(ln, r"^\d\d:\d\d:\d\d  ")

    def test_moi_khoi_csv_mot_file_va_phien_cung_giay_khong_ghi_de(self):
        t, _, _, phien = self.mo()
        with redirect_stderr(io.StringIO()):
            for kind in ("MOVE", "NAV"):
                t.on_line(fr("CSV", "META", kind, "L"), 1.0)
                t.on_line(fr("CSV", kind, 1, 2), 1.0)
                t.on_line(fr("CSV", "END", kind, "OK"), 1.0)
        self.assertIn("# loai=MOVE", self.doc(phien.stem + ".csv"))
        self.assertIn("# loai=NAV", self.doc(phien.stem + "_2.csv"))
        self.assertIn("# nguon=Agvterm", self.doc(phien.stem + ".csv"))
        now = at.termrec.dt.datetime(2026, 12, 4, 10, 0, 0)
        a = at.termrec.PhienGhi(self.d, now)
        b = at.termrec.PhienGhi(self.d, now)
        self.addCleanup(a.close)
        self.addCleanup(b.close)
        self.assertEqual(os.path.basename(a.log_path), "term_100000.log")
        self.assertEqual(os.path.basename(b.log_path), "term_100000-2.log")

    def test_ca_phien_chi_ghi_trong_data_ngay_term(self):
        """Chay main() that (socket gia): log nen ~/agv_logs khong bi tao / ghi."""
        nen = os.path.join(self.d, "agv_logs")
        os.makedirs(nen)
        with open(os.path.join(nen, "link.log"), "w") as f:
            f.write("nen\n")
        a, b = socket.socketpair()
        b.sendall((fr("EVT", 1, "X") + "\n" + fr("CSV", "NAV", 1) + "\n").encode())
        b.shutdown(socket.SHUT_WR)
        doc_fd, ghi_fd = os.pipe()
        self.addCleanup(b.close)
        self.addCleanup(os.close, ghi_fd)
        with os.fdopen(doc_fd) as vao, mock.patch.dict(os.environ, {"HOME": self.d}), \
             mock.patch.object(at, "noi", return_value=a), mock.patch.object(at.sys, "stdin", vao), \
             redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            self.assertEqual(at.main(["--data", "~/data", "--note", "thu"]), 0)
        moi = sorted(os.path.relpath(os.path.join(r, f), self.d) for r, _, fs in os.walk(self.d) for f in fs)
        self.assertEqual(moi[0], os.path.join("agv_logs", "link.log"))
        self.assertEqual(self.doc(os.path.join(nen, "link.log")), "nen\n")
        for p in moi[1:]:
            self.assertRegex(p, r"^data/\d{4}-\d\d-\d\d/term/term_\d{6}\.(csv|log)$")
        self.assertEqual(len(moi), 3)


class LenhCon(Goc):
    def test_lenh_chi_gui_help(self):
        a, b = socket.socketpair()
        self.addCleanup(b.close)
        b.sendall((fr("ODO", 1, 0) + "\n" + fr("LOG", 1, "goto x y") + "\n").encode())
        out = io.StringIO()
        with mock.patch.object(at, "noi", return_value=a), mock.patch.object(at, "LENH_CHO_S", 0.2), \
             mock.patch.object(at.termrec, "PhienGhi", side_effect=AssertionError("lenh khong ghi file")), \
             redirect_stdout(out):
            with mock.patch.object(at, "hoi_help", lambda s, f=at.hoi_help: f(s, 0.2)):
                self.assertEqual(at.main(["lenh"]), 0)
        self.assertEqual(b.recv(100), b"help\n")
        self.assertEqual(b.recv(100), b"")                  # khong gui gi them
        for x in (":raw on|off", ":pin <V>", "goto x y"):
            self.assertIn(x, out.getvalue())
        self.assertNotIn("$ODO,", out.getvalue())

    def test_lenh_con_la_khong_noi(self):
        with mock.patch.object(at, "noi", side_effect=AssertionError("khong duoc noi")), \
             redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as e:
            at.main(["8.2"])
        self.assertEqual(e.exception.code, 2)

    def test_help_dung_muc_va_hai_loai_log(self):
        txt = at.build_parser().format_help()
        vi_tri = [txt.index(x) for x in ("Dung:", "Lenh con:", "Tuy chon:", "Vi du:", "Luu y:", "Xem them:")]
        self.assertEqual(vi_tri, sorted(vi_tri))
        for x in ("data/<ngay>/term/", "~/agv_logs/link.log", "~/agv_logs/telemetry.log", "journalctl -u"):
            self.assertIn(x, txt)
        self.assertTrue(txt.isascii())
        self.assertTrue(all(len(d) <= 100 for d in txt.splitlines()), txt)


class LenhCu(unittest.TestCase):
    def test_agvlink_term_chi_in_mot_dong(self):
        for argv in (["term"], ["term", "--help"], ["-c", "/khong/co.ini", "term"]):
            out = io.StringIO()
            with mock.patch.object(cli, "Config", side_effect=AssertionError("khong doc config")), \
                 mock.patch.object(cli.subprocess, "run", side_effect=AssertionError("khong chay gi")), \
                 redirect_stdout(out):
                self.assertEqual(cli.main(argv), 2)
            self.assertEqual(out.getvalue(), "Đã thay bằng Agvterm — gõ Agvterm --help\n")

    def test_lenh_khac_khong_bi_nham(self):
        self.assertFalse(cli.goi_term_cu(["status"]))
        self.assertFalse(cli.goi_term_cu(["-c", "term", "log"]))
        self.assertNotIn("term", cli.build_parser().format_help().replace("Agvterm", ""))


class TestAnRoom(unittest.TestCase):
    def test_an_room_chi_an_man_hinh(self):
        from agvlink import agvterm
        ra, nk = [], []
        t = agvterm.Term(lambda b: None, ra.append, None, color=False)
        t._nk = nk.append
        t.an_room = True
        dong = "$EVT,5,ROOM,a,b,0,1,0,1,0*00"
        t.on_line(dong, 0.0)
        self.assertEqual(ra, [])
        self.assertIn(dong, nk)


if __name__ == "__main__":
    unittest.main()
