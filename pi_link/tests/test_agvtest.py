"""Test Agvtest (menu phep thu chuong 5). KHONG mo esp.sock / cong serial that:
dung mot cap socketpair hoac socket gia trong bo nho, dong ho gia."""
import os
import socket
import tempfile
import unittest

from agvlink import agvtest as A
from agvlink import protocol


def fr(*parts):
    return protocol.build(*parts)


class SockGia:
    """Socket gia dung mot ong (os.pipe) de `select` lam viec that: `gui` giu lai moi byte da gui,
    cac dong truyen vao duoc xep san o dau doc. KHONG mo esp.sock, khong cong serial."""

    def __init__(self, *dong):
        self.gui = []
        self._r, self._w = os.pipe()          # dau ghi GIU MO -> het du lieu thi select cho, khong EOF
        if dong:
            os.write(self._w, b"".join(dong))

    def sendall(self, data):
        self.gui.append(data.decode("ascii").strip())

    def recv(self, n):
        return os.read(self._r, n)

    def fileno(self):
        return self._r

    def close(self):
        for fd in (self._r, self._w):
            try:
                os.close(fd)
            except OSError:
                pass

    __del__ = close


class Dong:
    """Dong ho gia: khong ngu that."""

    def __init__(self):
        self.t = 0.0

    def __call__(self):
        self.t += 0.01
        return self.t


class TestTrangThai(unittest.TestCase):
    def test_doc_sta_odo_pwr_evt_log(self):
        st = A.TrangThai()
        for d in (fr("STA", 10, "RUN", "2", "5", "0", "0", "2"),
                  fr("ODO", 11, "865", "125", "0", "140", "0"),
                  fr("PWR", 12, "3800", "500", "1900", "11200"),
                  fr("EVT", 13, "PAUSE", "TOF", "2"),
                  fr("LOG", 14, "tof BAT: tho 180 mm, loc 175 mm")):
            st.nap(d.decode("ascii"))
        self.assertEqual(st.mode, "RUN")
        self.assertEqual(st.pose[:2], (865, 125))
        self.assertEqual(st.mv3s, 11200)
        self.assertEqual(st.tof_mm, 180)
        self.assertIn("PAUSE,TOF,2", st.evt)
        self.assertIn("pin3S 11.20 V", st.dong())

    def test_pwr_mat_ina219_khong_coi_la_pin_kiet(self):
        st = A.TrangThai()
        st.nap(fr("PWR", 12, "3800", "", "", "").decode("ascii"))
        self.assertIsNone(st.mv3s)
        self.assertIn("pin3S —", st.dong())

    def test_khung_la_khong_lam_hong(self):
        st = A.TrangThai()
        for d in ("", "rac", "$STA", "$ODO,1,2*AA", "$EVT,1"):
            st.nap(d)
        self.assertIsNone(st.mode)


class TestBangMuc(unittest.TestCase):
    def setUp(self):
        self.ds = A.danh_sach_muc()
        self.theo_ma = {m.ma: m for m in self.ds}

    def test_du_cac_muc_nguoi_dung_chot(self):
        self.assertEqual([m.ma for m in self.ds], ["0", "0b", "1", "2", "3", "4", "5", "6", "7", "8", "9"])

    def test_toa_do_o_dung_tam_o(self):
        self.assertEqual(A.tam_o(2, 4), (-885, 125))
        self.assertEqual(A.tam_o(9, 4), (865, 125))
        self.assertEqual(self.theo_ma["1"].lenh(), ["pose -885 125 0"])
        self.assertEqual(self.theo_ma["2"].lenh(), ["goto 865 125", "go"])

    def test_lo_trinh_4_moc_moi_chang_co_ca_goto_va_go(self):
        self.assertEqual(self.theo_ma["9"].lenh(),
                         ["goto -135 125", "go", "goto -135 625", "go",
                          "goto -885 625", "go", "goto -885 125", "go"])

    def test_moi_lenh_deu_hop_le_voi_agvterm(self):
        """Khong muc nao gui lenh la: translate() phai nhan het."""
        seq = A.agvterm.Seq(0)
        for m in self.ds:
            for lenh in m.lenh():
                data, loi = A.agvterm.translate(lenh, seq)
                self.assertIsNone(loi, (m.ma, lenh, loi))
                self.assertTrue(data)


class TestChayMuc(unittest.TestCase):
    def phien(self, *dong):
        s = SockGia(*dong)
        return A.Phien(s, clock=Dong()), s

    def test_muc_chuan_bi_gui_dung_ba_lenh(self):
        p, s = self.phien()
        m = {x.ma: x for x in A.danh_sach_muc()}["0"]
        kq = A.chay_muc(p, m)
        self.assertEqual(s.gui, ["vmax def", "v 140", "fix off"])
        self.assertTrue(kq.dat)

    def test_chay_thang_ket_thuc_khi_path_done(self):
        p, s = self.phien(fr("ODO", 1, "865", "125", "0", "0", "0"),
                          fr("EVT", 2, "PATH_DONE", "865", "125", "0", "12"))
        m = {x.ma: x for x in A.danh_sach_muc()}["2"]
        kq = A.chay_muc(p, m)
        self.assertEqual(s.gui, ["goto 865 125", "go"])
        self.assertTrue(kq.dat)
        self.assertIn("PATH_DONE", kq.su_kien)
        self.assertEqual(kq.pose[:2], (865, 125))

    def test_pause_sai_ly_do_la_khong_dat_va_khong_gui_them(self):
        p, s = self.phien(fr("EVT", 2, "PAUSE", "BUMP", "1"))
        m = {x.ma: x for x in A.danh_sach_muc()}["4"]        # muc ToF: chi PAUSE,TOF moi dat
        kq = A.chay_muc(p, m)
        self.assertFalse(kq.dat)
        self.assertIn("PAUSE,BUMP", kq.su_kien)

    def test_pause_dung_ly_do_la_dat(self):
        p, _ = self.phien(fr("EVT", 2, "PAUSE", "TOF", "1"))
        m = {x.ma: x for x in A.danh_sach_muc()}["4"]
        self.assertTrue(A.chay_muc(p, m).dat)

    def test_het_gio_cho_thi_gui_stop_va_khong_dat(self):
        p, s = self.phien()                                   # khong co su kien nao ve
        m = A.Muc("t", "thu", [("gui", "go"), ("cho", A.ket_thuc_nav, 0.05)])
        kq = A.chay_muc(p, m)
        self.assertFalse(kq.dat)
        self.assertIn("HET GIO", kq.su_kien)
        self.assertEqual(s.gui[-1], "stop")

    def test_lenh_la_thi_dung_va_gui_stop(self):
        p, s = self.phien()
        kq = A.chay_muc(p, A.Muc("t", "thu", [("gui", "rm -rf /")]))
        self.assertFalse(kq.dat)
        self.assertIn("LENH SAI", kq.su_kien)
        self.assertEqual(s.gui, ["stop"])

    def test_tom_tat_vtest(self):
        p, _ = self.phien(fr("EVT", 2, "PAUSE", "USER", "0"))
        p.st.evt = ["XONG: 5 muc", "DE XUAT vmax 180", "PAUSE,USER"]
        self.assertEqual(A.tom_tat_vtest(p.st), "XONG: 5 muc ; DE XUAT vmax 180")

    def test_stop_luon_gui_duoc_khi_socket_hong(self):
        class Hong(SockGia):
            def sendall(self, data):
                raise OSError("dong roi")
        self.assertFalse(A.Phien(Hong(), clock=Dong()).stop())


class TestCsv(unittest.TestCase):
    def test_ghi_dong_co_tieu_de_mot_lan(self):
        with tempfile.TemporaryDirectory() as d:
            p = A.duong_csv(d, luc=0)
            m = {x.ma: x for x in A.danh_sach_muc()}["2"]
            kq = A.KetQua(True, "PATH_DONE", (865, 125, 0.4), 12.3)
            A.ghi_csv(p, A.hang_csv(m, kq, "863", gio="10:00:00"))
            A.ghi_csv(p, A.hang_csv(m, kq, "", gio="10:01:00"))
            with open(p, encoding="utf-8") as fh:
                dong = fh.read().splitlines()
            self.assertEqual(dong[0], ",".join(A.COT))
            self.assertEqual(len(dong), 3)
            self.assertIn("goto 865 125 ; go", dong[1])
            self.assertTrue(dong[1].endswith("863,DAT"))
            self.assertTrue(os.path.basename(p).startswith("agvtest_"))


class TestSocketThat(unittest.TestCase):
    """Doc / gui qua socketpair THAT (van khong phai esp.sock cua xe)."""

    def test_doc_duoc_dong_cat_lam_doi(self):
        a, b = socket.socketpair()
        self.addCleanup(a.close)
        self.addCleanup(b.close)
        p = A.Phien(a)
        d = fr("STA", 1, "PAUSE", "0", "0", "0", "0", "2")
        b.sendall(d[:5])
        b.sendall(d[5:])
        p.doc(0.3)
        self.assertEqual(p.st.mode, "PAUSE")
        self.assertEqual(p.gui("stop"), "")
        self.assertEqual(b.recv(100).strip(), b"stop")


if __name__ == "__main__":
    unittest.main()
