"""Agvtest ban 2026-12-20: muc "Hieu chinh camera" + nhom "Kich ban video".

KHONG mo esp.sock / cong serial / camera that: socket gia (test_agvtest.SockGia), dong ho gia,
module pi_nav gia. Khong muc nao duoc gui lenh la."""
import io
import os
import sys
import tempfile
import unittest

from agvlink import agvtest as A

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_agvtest import Dong, SockGia, fr        # noqa: E402  (socket gia + dong ho gia dung chung)

# Goi "ke hoach" gia (nhu kich_ban_video.ke_hoach tra ve) - khong doc ban do that.
def _d(o):
    return {"o": o, "mm": (250 * o[0] - 1385, 250 * o[1] - 875), "ten": ""}


def ke_hoach_gia(loi=""):
    if loi:
        return {"loi": loi, "ban_do": "", "ma": "", "moc": [], "chang": [], "chang_thang": None}
    ten = ["a", "b", "c", "d"]
    moc = [(2, 1), (9, 1), (9, 6), (2, 6)]
    kh = {"loi": "", "ban_do": "Phong thu", "ma": "abcd1234", "co_file_hinh": True, "n_hinh": 0,
          "moc": [dict(_d(o), ten=t) for o, t in zip(moc, ten)], "chang": [], "chang_thang": None}
    for k, (a, b) in enumerate(zip(moc, moc[1:] + [moc[0]])):
        kh["chang"].append({"tu": ten[k], "den": ten[(k + 1) % 4], "o_tu": a, "o_den": b,
                            "diem": [_d(b)]})
    kh["chang_thang"] = {"tu": _d((2, 3)), "den": _d((9, 3))}
    return kh


class TestTrangThaiMoi(unittest.TestCase):
    def test_doc_fix_phong_va_tof_trung_vi(self):
        st = A.TrangThai()
        st.nap(fr("LOG", 1, "fix off (POSE cua Pi bi bo qua)").decode("ascii"))
        self.assertEqual(st.fix, "off")
        st.nap(fr("LOG", 2, "t08 [MAP]: v 140 mm/s; dwell 500 ms; fix on; PID 1.0/0.1/0.0").decode("ascii"))
        self.assertEqual(st.fix, "on")
        st.nap(fr("LOG", 3, "tof: tho 420 mm | trung vi 5 mau = 405 mm | bu 0 mm").decode("ascii"))
        self.assertEqual(st.tof_mm, 405)
        st.nap(fr("EVT", 4, "ROOM", "phong_thu", "e9f8a8bc", "-1510", "1355", "-2312", "1805", "2")
               .decode("ascii"))
        self.assertEqual(st.phong, ("phong_thu", "e9f8a8bc"))

    def test_dong_huong_dan_khong_lam_doi_trang_thai_fix(self):
        st = A.TrangThai()
        st.fix = "on"
        st.nap(fr("LOG", 5, "t08: fix on|off | fake <x> <y> <do> | v <mm/s>").decode("ascii"))
        self.assertEqual(st.fix, "on")


class TestBuocMoi(unittest.TestCase):
    def phien(self, *dong):
        s = SockGia(*dong)
        return A.Phien(s, clock=Dong()), s

    def test_buoc_in_va_kiem_va_do(self):
        p, s = self.phien(fr("ODO", 1, "865", "125", "0", "0", "0"))
        ra = []
        m = A.Muc("t", "thu", [("ngu", 0.2), ("in", "\u26a0 DAT VAT CHAN"),
                               ("kiem", lambda st: (True, "pin on")),
                               ("do", (865, 100), "moc b")])
        kq = A.chay_muc(p, m, in_ra=ra.append)
        self.assertEqual(s.gui, [])
        self.assertIn("\u26a0 DAT VAT CHAN", ra)
        self.assertTrue(kq.dat)
        self.assertIn("pin on", kq.ghi_chu)
        self.assertIn("moc b: lech 25 mm", kq.ghi_chu)

    def test_kiem_sai_thi_khong_dat(self):
        p, _ = self.phien()
        kq = A.chay_muc(p, A.Muc("t", "thu", [("kiem", lambda st: (False, "thieu ROOM"))]),
                        in_ra=lambda s: None)
        self.assertFalse(kq.dat)
        self.assertIn("thieu ROOM", kq.ghi_chu)

    def test_do_khi_chua_co_pose_thi_khong_dat(self):
        p, _ = self.phien()
        kq = A.chay_muc(p, A.Muc("t", "thu", [("do", (0, 0), "moc a")]), in_ra=lambda s: None)
        self.assertFalse(kq.dat)

    def test_dung_som_bo_cac_buoc_sau_va_gui_stop(self):
        p, s = self.phien(fr("EVT", 2, "PAUSE", "BUMP", "1"))
        m = A.Muc("t", "thu", [("gui", "go"), ("cho", A.ket_thuc_pause("TOF"), 5.0, True),
                               ("gui", "goto 100 0")])
        kq = A.chay_muc(p, m, in_ra=lambda s: None)
        self.assertFalse(kq.dat)
        self.assertEqual(s.gui, ["go", "stop"])

    def test_khong_dung_som_thi_chay_not_nhu_truoc(self):
        p, s = self.phien(fr("EVT", 2, "PAUSE", "BUMP", "1"))
        m = A.Muc("t", "thu", [("gui", "go"), ("cho", A.ket_thuc_pause("TOF"), 5.0),
                               ("gui", "bt none")])
        A.chay_muc(p, m, in_ra=lambda s: None)
        self.assertEqual(s.gui, ["go", "bt none"])

    def test_cho_pose_fix_du_hai_khung(self):
        p, _ = self.phien(fr("EVT", 1, "POSE_FIX", "3", "-2", "1", "SET"),
                          fr("EVT", 2, "POSE_FIX", "1", "0", "0", "BLEND"))
        kq = A.chay_muc(p, A.Muc("t", "thu", [("cho", A.ket_thuc_pose_fix(2), 5.0)]))
        self.assertTrue(kq.dat)
        self.assertIn("POSE_FIX x2", kq.su_kien)

    def test_cho_pose_fix_bi_pause_la_khong_dat(self):
        p, _ = self.phien(fr("EVT", 1, "PAUSE", "BUMP", "0"))
        kq = A.chay_muc(p, A.Muc("t", "thu", [("cho", A.ket_thuc_pose_fix(2), 5.0)]))
        self.assertFalse(kq.dat)


class TestLatSuKien(unittest.TestCase):
    """`Lat`: moi buoc `cho` chi xet su kien CHUA dung, va `$STA DONE` cu khong duoc tinh la ve dich."""

    def st(self, *dong):
        s = A.TrangThai()
        for d in dong:
            s.nap(d.decode("ascii"))
        return s

    def test_sta_done_cu_khong_ket_thuc_khi_xe_chua_chay(self):
        st = self.st(fr("STA", 1, "DONE", "0", "0", "0", "0", "2"))
        lat = A.Lat(st, 0, st.so_run)
        self.assertEqual(A.ket_thuc_nav(lat), (False, ""))
        st.nap(fr("STA", 2, "RUN", "0", "0", "0", "0", "2").decode("ascii"))
        st.nap(fr("STA", 3, "DONE", "0", "0", "0", "0", "2").decode("ascii"))
        self.assertEqual(A.ket_thuc_nav(lat), (True, "STA DONE"))

    def test_goi_thang_trang_thai_van_giu_hanh_vi_cu(self):
        st = self.st(fr("STA", 1, "DONE", "0", "0", "0", "0", "2"))
        self.assertEqual(A.ket_thuc_nav(st), (True, "STA DONE"))

    def test_su_kien_da_dung_khong_duoc_tinh_lai(self):
        st = self.st(fr("EVT", 1, "PATH_DONE", "0", "0", "0", "1"))
        self.assertEqual(A.ket_thuc_nav(A.Lat(st, 0, 0))[0], True)
        n1 = A.tien_evt(st, 0, "PATH_DONE,0,0,0,1")
        self.assertEqual(n1, 1)
        self.assertEqual(A.ket_thuc_nav(A.Lat(st, n1, 0)), (False, ""))

    def test_hai_chang_chi_mot_PATH_DONE_thi_chang_sau_het_gio_va_gui_stop(self):
        s = SockGia(fr("EVT", 1, "PATH_DONE", "0", "0", "0", "1"))
        p = A.Phien(s, clock=Dong())
        m = A.Muc("t", "hai chang", [("gui", "goto 100 0"), ("cho", A.ket_thuc_nav, 0.05, True),
                                     ("gui", "goto 200 0"), ("cho", A.ket_thuc_nav, 0.05, True)])
        kq = A.chay_muc(p, m, in_ra=lambda s: None)
        self.assertFalse(kq.dat)
        self.assertIn("HET GIO", kq.su_kien)
        self.assertEqual(s.gui, ["goto 100 0", "goto 200 0", "stop"])


class TestKichBanVideo(unittest.TestCase):
    def setUp(self):
        self.kh = ke_hoach_gia()
        self.ds = A.danh_sach_video(self.kh)
        self.theo_ma = {m.ma: m for m in self.ds}

    def test_du_cac_canh_theo_thu_tu(self):
        self.assertEqual([m.ma for m in self.ds], ["V0", "V1", "V2", "V3", "V4", "V5", "V6"])
        for m in self.ds:
            self.assertEqual(m.nhom, A.NHOM_VIDEO)
            self.assertEqual(m.csv, "video")

    def test_moi_lenh_deu_hop_le_voi_agvterm(self):
        seq = A.agvterm.Seq(0)
        for m in self.ds:
            for lenh in m.lenh():
                data, loi = A.agvterm.translate(lenh, seq)
                self.assertIsNone(loi, (m.ma, lenh, loi))
                self.assertTrue(data)

    def test_khong_lenh_nao_ngoai_danh_sach_cho_phep(self):
        """Canh quay chi duoc dung cac lenh nay - khong co lenh ghi Flash / doi hieu chuan."""
        cho_phep = {"vmax", "v", "fix", "pwr", "tof", "raw", "pose", "goto", "go", "stop", "turn"}
        for m in self.ds:
            for lenh in m.lenh():
                self.assertIn(lenh.split()[0], cho_phep, (m.ma, lenh))

    def test_toa_do_goto_lay_tu_ke_hoach_khong_viet_cung(self):
        goto = [l for l in self.theo_ma["V2"].lenh() if l.startswith("goto")]
        cho = ["goto %d %d" % c["diem"][-1]["mm"] for c in self.kh["chang"][:-1]]
        self.assertEqual(goto, cho)
        self.assertEqual([l for l in self.theo_ma["V6"].lenh() if l.startswith("goto")],
                         ["goto %d %d" % self.kh["chang"][-1]["diem"][-1]["mm"]])
        self.assertIn("goto %d %d" % self.kh["chang_thang"]["den"]["mm"], self.theo_ma["V3"].lenh())

    def test_canh_co_xe_chay_deu_co_canh_bao_viet_hoa_va_o_xuat_phat(self):
        for ma in ("V2", "V3", "V4", "V5", "V6"):
            m = self.theo_ma[ma]
            self.assertTrue(m.canh_bao.startswith("\u26a0"), ma)
            self.assertEqual(m.canh_bao, m.canh_bao.upper(), ma)
        for ma in ("V2", "V3", "V4", "V6"):
            self.assertTrue(self.theo_ma[ma].o_dau, ma)
        for ma in ("V0", "V1"):                         # xe khong chay -> khong canh bao xe chay
            self.assertEqual(self.theo_ma[ma].canh_bao, "")

    def test_xem_truoc_in_canh_bao_truoc_tien(self):
        out = io.StringIO()
        A.xem_truoc(self.theo_ma["V3"], out)
        dong = [d for d in out.getvalue().splitlines() if d.strip()]
        self.assertIn("Muc V3", dong[0])
        self.assertTrue(dong[1].strip().startswith("\u26a0"), dong[1])
        self.assertIn("DAT TAM TRUC BANH", dong[2])

    def test_v0_doi_chieu_ma_khung_va_canh_bao_pin(self):
        f = A._kiem_chuan_bi(self.kh)
        st = A.TrangThai()
        st.mv3s, st.tof_mm, st.fix = 11950, 400, "on"
        st.phong = ("phong_thu", "abcd1234")
        dat, chu = f(st)
        self.assertTrue(dat)
        self.assertIn("phong_thu abcd1234", chu)
        self.assertNotIn("\u26a0", chu)
        st.phong = ("phong_khac", "00000000")
        dat, chu = f(st)
        self.assertFalse(dat)
        self.assertIn("MA KHUNG TRONG XE KHAC", chu)
        st.phong, st.mv3s = ("phong_thu", "abcd1234"), 10900
        dat, chu = f(st)
        self.assertTrue(dat)                            # pin yeu chi CANH BAO, khong chan
        self.assertIn("PIN 3S DUOI", chu)

    def test_v0_thieu_room_la_khong_dat_va_mat_ina219_khong_phai_pin_kiet(self):
        dat, chu = A._kiem_chuan_bi(self.kh)(A.TrangThai())
        self.assertFalse(dat)
        self.assertIn("KHONG tra loi $EVT,ROOM", chu)
        self.assertIn("mat INA219", chu)

    def test_ban_do_loi_thi_khong_co_canh_chay_xe(self):
        ds = A.danh_sach_video(ke_hoach_gia(loi="khong doc duoc ban do dang dung"))
        self.assertEqual([m.ma for m in ds], ["V0", "V1", "V!"])
        self.assertEqual(ds[-1].lenh(), [])
        self.assertIn("khong doc duoc ban do", ds[-1].ghi_chu)

    def test_bang_muc_gop_ba_nhom(self):
        ds = A.bang_muc(ke_hoach_gia())
        self.assertEqual([m.nhom for m in ds][-7:], [A.NHOM_VIDEO] * 7)
        self.assertEqual([m.ma for m in ds if m.nhom == A.NHOM_HC], ["C"])
        self.assertEqual([m.ma for m in ds if m.nhom == A.NHOM_C5][:2], ["0", "0b"])


class TestCsvVideo(unittest.TestCase):
    def test_canh_video_ghi_file_rieng(self):
        with tempfile.TemporaryDirectory() as d:
            p = A.duong_csv(d, luc=0, ten="video")
            self.assertTrue(os.path.basename(p).startswith("video_"))
            self.assertNotEqual(p, A.duong_csv(d, luc=0))


class TestHieuChinh(unittest.TestCase):
    """Muc "Hieu chinh camera" voi module pi_nav GIA (khong camera, khong doc apriltag.yaml that)."""

    class HcGia:
        GIAY_MOI_DIEM = 5.0

        def __init__(self, dat=True):
            self.dat = dat
            self.da_giai = None

        def chon_diem(self, cfg, K):
            return [A_DIEM(1), A_DIEM(2), A_DIEM(3), A_DIEM(4)], ""

        def thu_mau(self, loc, src, diem, cfg, nghi=None):
            return [{"diem": diem.ma, "tag_id": 5, "so_khung": 30, "d_m": 1.0, "view_deg": 10.0}], 10

        def giai(self, obs, ext):
            self.da_giai = obs
            return {"ten": ["x_m"], "p0": [0.1], "p": [0.14], "n_obs": len(obs), "n_diem": len({o["diem"] for o in obs}),
                    "dat": self.dat, "bo": [], "n_dung": len(obs),
                    "sau": {"rms_mm": 12.0, "rms_deg": 0.8, "tb_mm": 10.0, "tb_deg": 0.5},
                    "truoc": {"rms_mm": 60.0, "rms_deg": 3.0, "tb_mm": 55.0, "tb_deg": 2.5},
                    "lech_truoc": [], "lech_sau": [], "cham_bien": []}

        def bang(self, kq):
            return ["bang gia"]

    class ExtGia:
        def __init__(self):
            self.da_ghi = None

        def ghi(self, path, gia_tri, ghi_chu=""):
            self.da_ghi = (path, dict(gia_tri), ghi_chu)
            return path + "_sao_luu"

        def dong_ghi_chu(self, nguon=""):
            return "ghi chu " + nguon

    def gia(self, hc, ext):
        class Cfg:
            path = "/tmp/khong-co-that/apriltag.yaml"
            camlive_url = "http://127.0.0.1:8081"
            image_size = (640, 480)
            extrinsic = None
        return {"hc": hc, "ext_table": ext, "localize": None,
                "navconfig": type("N", (), {"load_config": staticmethod(lambda p=None: Cfg())})}

    def chay(self, dong, phim, hc=None, ext=None, mode_run=False):
        hc = hc or self.HcGia()
        ext = ext or self.ExtGia()
        s = SockGia(*dong)
        p = A.Phien(s, clock=Dong())
        goc = A.nhap_pi_nav
        A.nhap_pi_nav = lambda: (self.gia(hc, ext), "")
        try:
            it = iter(phim)
            kq = A.chay_hieu_chinh(p, A.muc_hieu_chinh(), io.StringIO(), None,
                                   cho_phim=lambda: next(it, "enter"),
                                   mo=lambda: (type("L", (), {"K": None})(),
                                               type("S", (), {"check": lambda self: None})()))
        finally:
            A.nhap_pi_nav = goc
        return kq, s, hc, ext

    def test_khong_chay_khi_xe_dang_RUN(self):
        s = SockGia(fr("STA", 1, "RUN", "0", "0", "0", "0", "2"))
        kq = A.chay_hieu_chinh(A.Phien(s, clock=Dong()), A.muc_hieu_chinh(), io.StringIO(), None,
                               cho_phim=lambda: "enter")
        self.assertFalse(kq.dat)
        self.assertIn("dang RUN", kq.su_kien)
        self.assertEqual(s.gui, [])                     # khong gui gi khi xe dang chay

    def test_tat_fix_khi_chay_va_tra_lai_fix_on(self):
        kq, s, hc, ext = self.chay([fr("LOG", 1, "fix on (POSE cua Pi duoc ap dung qua cong)")],
                                   ["enter", "enter", "enter", "enter", "y"])
        self.assertEqual(s.gui[:2], ["fix", "fix off"])
        self.assertEqual(s.gui[-1], "fix on")
        self.assertNotIn("stop", s.gui)                 # muc nay KHONG chay xe
        self.assertTrue(all(not l.startswith(("goto", "go", "turn")) for l in s.gui), s.gui)
        self.assertTrue(kq.dat)
        self.assertIsNotNone(ext.da_ghi)
        self.assertEqual(ext.da_ghi[1], {"x_m": 0.14})

    def test_khong_go_y_thi_khong_ghi_yaml(self):
        kq, _, _, ext = self.chay([], ["enter"] * 5)
        self.assertTrue(kq.dat)
        self.assertIsNone(ext.da_ghi)

    def test_chua_dat_thi_khong_hoi_ghi(self):
        kq, _, _, ext = self.chay([], ["enter"] * 5, hc=self.HcGia(dat=False))
        self.assertFalse(kq.dat)
        self.assertIsNone(ext.da_ghi)

    def test_huy_giua_chung_van_tra_lai_fix(self):
        kq, s, hc, _ = self.chay([fr("LOG", 1, "fix on (POSE cua Pi duoc ap dung qua cong)")],
                                 ["enter", "q"])
        self.assertFalse(kq.dat)
        self.assertIn("nguoi dung dung", kq.su_kien)
        self.assertEqual(s.gui[-1], "fix on")

    def test_bo_qua_diem_thi_van_giai_voi_cac_diem_con_lai(self):
        kq, _, hc, _ = self.chay([], ["enter", "s", "enter", "enter", "enter"])
        self.assertEqual(sorted(o["diem"] for o in hc.da_giai), [1, 3, 4])


class A_DIEM:                       # noqa: N801 - diem gia cho test (giong hieu_chinh_ext.Diem)
    def __init__(self, ma):
        self.ma, self.i, self.j, self.yaw_deg = ma, 6, 4, 0
        self.x_m, self.y_m = 0.115, 0.125
        self.tags = {5: 1.0, 4: 1.2}

    @property
    def pose(self):
        return (self.x_m, self.y_m, 0.0)

    def canh_bao(self):
        return "\u26a0 DAT TAM TRUC BANH DUNG TAM O (6, 4)"

    def mo_ta(self):
        return "o (6, 4) +X"


if __name__ == "__main__":
    unittest.main()
