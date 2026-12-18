"""Test bo loc hien thi + ghi $CSV cua agvlink/termrec.py (truoc 1.9.0: analysis/test_termrec.py)."""
import io
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from agvlink import termrec  # noqa: E402


def frame(body):
    x = 0
    for ch in body.encode("ascii"):
        x ^= ch
    return "$%s*%02X" % (body, x)


class FakeRec:
    """Ghi lai MOI body hop le ma handle_line dua cho recorder (= duong ghi file)."""
    def __init__(self):
        self.bodies = []

    def feed(self, body):
        self.bodies.append(body)
        return False


class TestDisplayFilter(unittest.TestCase):
    def setUp(self):
        lines = [frame("ODO,%d,0,0,0" % (i * 25)) for i in range(40)]
        lines.insert(10, frame("ACK,12,GOTO"))
        lines.insert(30, frame("ACK,13,STOP"))
        self.lines = lines                                   # 42 dong trong 1 s (t = 0 .. 0.976)
        self.times = [i / 42.0 for i in range(42)]

    def run_lines(self, filt):
        rec, out = FakeRec(), []
        for ln, t in zip(self.lines, self.times):
            out += termrec.handle_line(ln, rec, filt, False, t)
        return rec, out

    def test_loc_odo_giu_ack(self):
        filt = termrec.DisplayFilter()
        rec, out = self.run_lines(filt)
        out += filt.tick(1.0)
        odo = [o for o in out if o.startswith("$ODO")]
        ack = [o for o in out if o.startswith("$ACK")]
        self.assertTrue(1 <= len(odo) <= 2, odo)
        self.assertEqual(len(ack), 2)
        self.assertIn("(an ", odo[-1])
        self.assertTrue(odo[-1].startswith(self.lines[-1]))  # dong moi nhat
        self.assertEqual(len(rec.bodies), 42)                 # duong ghi file nhan du

    def test_odo_off(self):
        filt = termrec.DisplayFilter()
        filt.set_on(False)
        rec, out = self.run_lines(filt)
        out += filt.tick(5.0)
        self.assertEqual([o for o in out if o.startswith("$ODO")], [])
        self.assertEqual(len([o for o in out if o.startswith("$ACK")]), 2)
        self.assertEqual(len(rec.bodies), 42)

    def test_su_kien_khong_loc(self):
        filt = termrec.DisplayFilter()
        for k in ("LOG", "ACK", "NAK", "EVT", "BOOT", "STAT"):
            ln = frame(k + ",1")
            self.assertEqual(filt.process(ln, 0.0), [ln])
            self.assertEqual(filt.process(ln, 0.01), [ln])

    def test_sta_rieng_odo(self):
        filt = termrec.DisplayFilter()
        self.assertEqual(len(filt.process(frame("ODO,1"), 0.0)), 1)
        self.assertEqual(len(filt.process(frame("STA,1"), 0.1)), 1)   # loai khac -> khong bi gop

    # --- :pose (dong cua localize.py --send; dong GIA, khong noi esp.sock)
    POSE = {
        "ack_blend": frame("ACK,42,POSE,BLEND"),
        "ack_set":   frame("ACK,43,POSE,SET"),
        "ack_tran":  frame("ACK,44,POSE"),
        "blend":     frame("EVT,1000,POSE_FIX,12,-30,25,BLEND"),
        "blend2":    frame("EVT,2000,POSE_FIX,-70,5,-9,BLEND"),
        "set":       frame("EVT,3000,POSE_FIX,200,0,8,SET"),
        "hold":      frame("EVT,4000,POSE_FIX,5,5,1,HOLD"),
        "nak":       frame("NAK,45,POSE,RANGE"),
        "jump":      frame("EVT,5000,POSE_JUMP,400,0,900,2"),
    }

    def test_pose_mac_dinh(self):
        self.assertEqual(termrec.DisplayFilter().pose, "on")               # khong -q: nhu cu
        self.assertEqual(termrec.DisplayFilter(quiet=True).pose, "tom")    # -q: tom

    def test_pose_on_in_het(self):
        filt = termrec.DisplayFilter()
        for ten, ln in self.POSE.items():
            self.assertEqual(filt.process(ln, 0.0), [ln], ten)

    def test_pose_off_an_het(self):
        filt = termrec.DisplayFilter()
        filt.set_pose("off")
        for ten in ("ack_blend", "ack_set", "ack_tran", "blend", "set", "hold"):
            self.assertEqual(filt.process(self.POSE[ten], 0.0), [], ten)
        for ten in ("nak", "jump"):                                        # NAK / POSE_JUMP khong bao gio an
            self.assertEqual(filt.process(self.POSE[ten], 0.0), [self.POSE[ten]], ten)
        self.assertEqual(filt.tick(100.0), [])                             # off: khong co dong tom tat

    def test_pose_tom_an_blend_giu_set_hold_nak(self):
        filt = termrec.DisplayFilter()
        filt.set_pose("tom")
        for ten in ("ack_blend", "ack_tran", "blend", "blend2"):
            self.assertEqual(filt.process(self.POSE[ten], 0.0), [], ten)
        for ten in ("ack_set", "set", "hold", "nak", "jump"):
            self.assertEqual(filt.process(self.POSE[ten], 0.0), [self.POSE[ten]], ten)

    def test_pose_tom_dong_tom_tat_10s(self):
        filt = termrec.DisplayFilter()
        filt.set_pose("tom")
        filt.process(self.POSE["blend"], 0.0)       # dx 12, dy -30, dth 25
        filt.process(self.POSE["blend2"], 1.0)      # dx -70, dy 5, dth -9
        self.assertEqual(filt.tick(9.9), [])                               # chua du 10 s
        out = filt.tick(10.0)
        self.assertEqual(out, ["[rec] POSE: 2 BLEND, |dx|max 70 mm, |dth|max 25 mrad"])
        self.assertEqual(filt.tick(25.0), [])                              # da in, bo dem ve 0
        filt.process(self.POSE["blend"], 25.0)
        self.assertEqual(filt.tick(34.9), [])
        self.assertEqual(filt.tick(35.0), ["[rec] POSE: 1 BLEND, |dx|max 30 mm, |dth|max 25 mrad"])

    def test_pose_khong_doi_duong_ghi_csv(self):
        filt = termrec.DisplayFilter(quiet=True)                            # pose = tom
        rec = FakeRec()
        for ln in self.POSE.values():
            termrec.handle_line(ln, rec, filt, False, 0.0)
        self.assertEqual(len(rec.bodies), len(self.POSE))                   # file nhan du moi dong

    def test_pose_line_khong_nhan_dong_khac(self):
        for ln in (frame("ACK,1,GOTO"), frame("EVT,1,BUMP,1"), frame("NAK,1,POSE,RANGE"),
                   frame("ODO,1,0,0,0"), frame("EVT,1,POSE_FIX,1,2"), "rac"):
            self.assertIsNone(termrec.pose_line(ln), ln)

    def test_quiet(self):
        filt = termrec.DisplayFilter(quiet=True)
        rec, out = self.run_lines(filt)
        out += filt.tick(5.0)
        self.assertEqual([o for o in out if o.startswith("$ODO")], [])
        self.assertEqual(len([o for o in out if o.startswith("$ACK")]), 2)
        self.assertEqual(len(rec.bodies), 42)                 # van ghi du
        for k in ("LOG", "EVT", "ACK", "NAK"):
            ln = frame(k + ",1")
            self.assertEqual(filt.process(ln, 9.0), [ln])
        for k in ("STA", "ODO", "BOOT", "PWR", "LOGX"):
            self.assertEqual(filt.process(frame(k + ",1"), 9.0), [], k)
        filt.set_on(True)                                     # :odo on khong thang --quiet
        self.assertEqual(filt.process(frame("ODO,1"), 20.0), [])
        self.assertEqual(filt.tick(30.0), [])


class TestRecorderPwr(unittest.TestCase):
    """Loai CSV "PWR" cua env new_t09_power (them 2026-11-24): cot + META mo rong."""

    def setUp(self):
        import tempfile
        self.d = tempfile.mkdtemp(prefix="termrec_pwr_")
        self.phien = termrec.PhienGhi(self.d)
        self.rec = termrec.Recorder(self.phien, None, "test t09")

    def tearDown(self):
        self.rec.close("TEST")
        self.phien.close()

    def _doc_file(self):
        with io.open(self.rec.path, encoding="utf-8") as f:
            return f.read()

    def test_meta_pwr_mo_file_va_ghi_pin_dong_ho(self):
        meta = ("CSV,META,PWR,B,2036.0,2044.0,0.5000,0.8000,0.0000,100.0,180000,5,MAP,50%,157.0,"
                "12.100,11980,-120")
        self.assertTrue(self.rec.feed(meta))
        self.assertEqual(self.rec.kind, "PWR")
        txt = self._doc_file()
        self.assertIn("# loai=PWR", txt)
        self.assertIn("# che_do=MAP", txt)
        self.assertIn("# muc_tieu=50%", txt)
        self.assertIn("# pin_dong_ho_V=12.100", txt)         # 3 khoa rieng cua t09
        self.assertIn("# ina_mV=11980", txt)
        self.assertIn("# lech_mV=-120", txt)
        self.assertIn("t_ms,bat3s_mV,cur_mA,pow_mW,bat1s_mV", txt)

    def test_dong_pwr_va_truong_rong_khi_mat_ina(self):
        self.rec.feed("CSV,META,PWR,B,2036.0,2044.0,0.5,0.8,0.0,100.0,180000,5,MAP,25%,157.0,12.1,12050,-50")
        self.assertTrue(self.rec.feed("CSV,PWR,100,11950,850,10157,3720,50,115,125,0.0,21,22"))
        self.assertTrue(self.rec.feed("CSV,PWR,200,,,,3715,50,120,125,0.1,21,22"))   # mat INA219
        self.rec.close("OK")
        lines = self._doc_file().splitlines()
        self.assertIn("100,11950,850,10157,3720,50,115,125,0.0,21,22", lines)
        self.assertIn("200,,,,3715,50,120,125,0.1,21,22", lines)      # RONG, khong phai 0
        self.assertIn("# so_dong=2", self._doc_file())

    def test_meta_cu_khong_doi(self):
        """Chuong trinh khac (NAV) gui it truong hon -> 3 khoa moi de RONG, hanh vi khong doi."""
        self.rec.feed("CSV,META,NAV,B,2036.0,2044.0,0.5,0.8,0.0,140.0,180000,5,MAP,615/125,157.0")
        txt = self._doc_file()
        self.assertIn("# loai=NAV", txt)
        self.assertNotIn("pin_dong_ho_V", txt)
        self.assertIn("t_ms,x_mm,y_mm,th_deg,pha", txt)


if __name__ == "__main__":
    unittest.main()
