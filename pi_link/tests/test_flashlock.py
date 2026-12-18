"""Test agvlink/flashlock.py - KHOA NAP (hang muc G, 2026-11-28).

KHONG cham phan cung: moi bai dung mot file khoa trong thu muc TAM, PID gia, dong ho gia.
Chay: cd pi_link && python3 -m unittest discover -s tests
"""

import json
import os
import re
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from agvlink import flashlock as fl   # noqa: E402


class Tmp(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="flashlock_")
        self.p = os.path.join(self.d, "flash.lock")

    def ghi(self, **kw):
        """Ghi san mot khoa. Mac dinh `t` = GIO THAT -> khoa con hieu luc (khong bi coi la mo coi)."""
        d = {"pid": os.getpid(), "t": time.time(), "luc": "2026-11-28 22:00:00",
             "env": "new_release", "duong": "gpio"}
        d.update(kw)
        with open(self.p, "w") as f:
            json.dump(d, f)
        return d


class TestTaoXoa(Tmp):
    def test_tao_ghi_du_thong_tin(self):
        ok, d = fl.tao(env="new_release", duong="gpio", path=self.p, pid=4242, now=1000.0)
        self.assertTrue(ok)
        tren_dia = json.load(open(self.p))
        self.assertEqual(tren_dia["pid"], 4242)
        self.assertEqual(tren_dia["env"], "new_release")
        self.assertEqual(tren_dia["duong"], "gpio")
        self.assertEqual(tren_dia["t"], 1000.0)
        # `luc` = gio NGUOI DOC DUOC cua chinh `t` (day la dong ho GIA 1000.0 -> 1970), khong chi epoch
        self.assertRegex(tren_dia["luc"], r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$")
        self.assertIn("may", tren_dia)

    def test_khong_de_lai_file_tam(self):
        fl.tao(path=self.p, env="x", duong="gpio")
        self.assertEqual(os.listdir(self.d), ["flash.lock"])

    def test_xoa_roi_tao_lai_duoc(self):
        self.assertTrue(fl.tao(path=self.p, pid=os.getpid())[0])
        self.assertTrue(fl.xoa(self.p))
        self.assertFalse(os.path.exists(self.p))
        self.assertTrue(fl.tao(path=self.p, pid=os.getpid())[0])

    def test_xoa_khi_khong_co_khoa_cung_la_True(self):
        self.assertTrue(fl.xoa(self.p))

    def test_KHONG_xoa_khoa_cua_tien_trinh_khac(self):
        self.ghi(pid=os.getpid())
        ra = []
        self.assertFalse(fl.xoa(self.p, pid=os.getpid() + 1, logf=ra.append))
        self.assertTrue(os.path.exists(self.p))     # khoa cua nguoi khac VAN CON
        self.assertIn("KHONG xoa", " ".join(ra))

    def test_file_hong_thi_don_duoc(self):
        with open(self.p, "w") as f:
            f.write("{khong phai json")
        self.assertEqual(fl.doc(self.p), {})
        self.assertTrue(fl.xoa(self.p))
        self.assertFalse(os.path.exists(self.p))

    def test_tao_duoc_ca_khi_thu_muc_chua_ton_tai(self):
        p = os.path.join(self.d, "chua_co", "flash.lock")
        self.assertTrue(fl.tao(path=p, env="x", duong="gpio")[0])
        self.assertTrue(os.path.exists(p))


class TestSongSong(Tmp):
    def test_nap_thu_hai_BI_TU_CHOI_va_biet_PID_gio(self):
        ok1, d1 = fl.tao(env="new_release", duong="gpio", path=self.p, pid=os.getpid(), now=1000.0)
        self.assertTrue(ok1)
        ok2, cu = fl.tao(env="khac", duong="gpio", path=self.p, pid=os.getpid() + 1, now=1001.0)
        self.assertFalse(ok2)
        self.assertEqual(cu["pid"], os.getpid())
        self.assertIn(str(os.getpid()), fl.mo_ta(cu))
        self.assertRegex(fl.mo_ta(cu), r"tao luc \d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}")
        self.assertEqual(json.load(open(self.p))["env"], "new_release")   # khoa KHONG bi ghi de

    def test_tu_choi_khong_lam_hong_khoa_dang_chay(self):
        fl.tao(env="dau", duong="gpio", path=self.p, pid=os.getpid())
        fl.tao(env="sau", duong="usb", path=self.p, pid=os.getpid() + 1)
        self.assertEqual(fl.doc(self.p)["duong"], "gpio")


class TestMoCoi(Tmp):
    def test_pid_chet_la_mo_coi(self):
        d = self.ghi(pid=999999, t=1000.0)
        coi, ly_do = fl.mo_coi(d, now=1000.0, alive=lambda pid: False)
        self.assertTrue(coi)
        self.assertIn("khong con song", ly_do)

    def test_qua_15_phut_la_mo_coi_du_pid_con_song(self):
        d = self.ghi(t=1000.0)
        coi, ly_do = fl.mo_coi(d, now=1000.0 + 901, alive=lambda pid: True)
        self.assertTrue(coi)
        self.assertIn("phut", ly_do)

    def test_trong_15_phut_va_pid_song_thi_KHONG_mo_coi(self):
        d = self.ghi(t=1000.0)
        self.assertFalse(fl.mo_coi(d, now=1000.0 + 899, alive=lambda pid: True)[0])

    def test_thieu_pid_hoac_thieu_thoi_diem_la_mo_coi(self):
        self.assertTrue(fl.mo_coi({"t": 1.0})[0])
        self.assertTrue(fl.mo_coi({"pid": 1, "t": "hong"}, alive=lambda p: True)[0])

    def test_khoa_mo_coi_duoc_TU_DON_khi_tao(self):
        self.ghi(pid=999999, t=1000.0)
        ra = []
        ok, d = fl.tao(env="moi", duong="gpio", path=self.p, pid=os.getpid(), logf=ra.append,
                       alive=lambda pid: pid == os.getpid())
        self.assertTrue(ok)
        self.assertEqual(fl.doc(self.p)["env"], "moi")
        self.assertIn("MO COI", " ".join(ra))
        self.assertIn("999999", " ".join(ra))        # noi ro khoa nao bi don

    def test_dang_nap_tu_don_khoa_mo_coi(self):
        self.ghi(pid=999999, t=1000.0)
        dang, d = fl.dang_nap(self.p, alive=lambda pid: False)
        self.assertFalse(dang)
        self.assertFalse(os.path.exists(self.p))      # don luon, khong treo agv-link mai mai

    def test_con_song(self):
        self.assertTrue(fl.con_song(os.getpid()))
        self.assertFalse(fl.con_song(0))
        self.assertFalse(fl.con_song("khong phai so"))
        self.assertFalse(fl.con_song(None))


class TestClientCho(Tmp):
    def test_khong_co_khoa_thi_di_tiep_ngay(self):
        ngu = []
        self.assertTrue(fl.cho_het_nap(self.p, sleep=ngu.append))
        self.assertEqual(ngu, [])                     # khong ngu mot nhip nao

    def test_co_khoa_thi_CHO_roi_di_tiep_khi_khoa_mat(self):
        self.ghi(pid=os.getpid())
        ra, n = [], []

        def sleep(_s):
            n.append(1)
            if len(n) == 3:
                os.unlink(self.p)                     # lan nap xong -> khoa bien mat

        self.assertTrue(fl.cho_het_nap(self.p, sleep=sleep, logf=ra.append,
                                       now=lambda: float(len(n))))
        self.assertEqual(len(n), 3)
        self.assertIn("DANG NAP - cho", ra[0])
        self.assertIn("bien mat", ra[-1])

    def test_cho_khong_bao_loi_do_va_khong_gui_gi(self):
        self.ghi(pid=os.getpid())
        ra = []
        fl.cho_het_nap(self.p, sleep=lambda s: os.unlink(self.p), logf=ra.append)
        van_ban = " ".join(ra).lower()
        self.assertNotIn("loi", van_ban)              # dang nap la BINH THUONG, khong phai loi
        self.assertIn("khong gui gi", van_ban)

    def test_het_han_cho_thi_tra_False(self):
        self.ghi(pid=os.getpid())
        t = [0.0]

        def sleep(s):
            t[0] += s

        self.assertFalse(fl.cho_het_nap(self.p, timeout_s=5.0, sleep=sleep, now=lambda: t[0]))

    def test_cho_lau_thi_in_lai_dong_dang_cho(self):
        self.ghi(pid=os.getpid())
        ra, t = [], [0.0]

        def sleep(s):
            t[0] += s
            if t[0] > 40:
                os.unlink(self.p)

        fl.cho_het_nap(self.p, sleep=sleep, logf=ra.append, now=lambda: t[0], log_s=15.0)
        self.assertGreaterEqual(len([x for x in ra if "van dang cho" in x]), 2)


class TestDangNap(Tmp):
    def test_dang_nap_doc_duoc_mo_ta(self):
        fl.tao(env="new_release", duong="gpio", path=self.p, pid=os.getpid())
        dang, d = fl.dang_nap(self.p)
        self.assertTrue(dang)
        t = fl.mo_ta(d)
        for x in ("new_release", "gpio", str(os.getpid())):
            self.assertIn(x, t)

    def test_khong_co_file_la_khong_nap(self):
        self.assertEqual(fl.dang_nap(self.p), (False, {}))

    def test_lock_path_mac_dinh_o_run_dir_cua_agv_link(self):
        self.assertTrue(fl.lock_path().endswith("/" + "agv" + "_link/flash.lock"))
        self.assertEqual(fl.lock_path("/x/y"), "/x/y/flash.lock")


class TestMoiClientDeuChoKhoa(unittest.TestCase):
    """Quet MA: moi client cua esp.sock phai goi flashlock.cho_het_nap() TRUOC khi connect.

    Hang rao kieu quet ma (nhu pi_map/tests/test_no_write.py): them client moi ma quen cho khoa
    thi bai nay FAIL ngay, khong cho den luc nap de phat hien.
    """

    REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    CLIENT = ["pi_link/agvlink/agvterm.py", "tools/telemetry_log.py", "pi_nav/localize.py",
              "pi_link/tools/link_stress.py"]

    def test_moi_client_goi_cho_het_nap(self):
        thieu = []
        for ten in self.CLIENT:
            ma = open(os.path.join(self.REPO, ten)).read()
            if "cho_het_nap(" not in ma:
                thieu.append(ten)
        self.assertEqual(thieu, [], "client KHONG cho khoa nap: %s" % thieu)

    def test_cho_truoc_khi_connect(self):
        """Trong tung file, lan goi cho_het_nap phai dung TRUOC lenh connect dau tien sau do."""
        sai = []
        for ten in self.CLIENT:
            ma = open(os.path.join(self.REPO, ten)).read()
            i_cho = ma.find("cho_het_nap(")
            i_conn = ma.find(".connect(")
            if i_cho < 0 or i_conn < 0 or i_cho > i_conn:
                sai.append(ten)
        self.assertEqual(sai, [], "goi cho_het_nap SAU connect: %s" % sai)

    def test_daemon_gac_cong_truoc_khi_mo(self):
        ma = open(os.path.join(self.REPO, "pi_link", "agvlink", "daemon.py")).read()
        self.assertIn("flash_dang_nap()", ma)
        i_gac = ma.find("if self.flash_dang_nap():")
        i_mo = ma.find("serial.Serial()")
        self.assertGreater(i_gac, 0)
        self.assertLess(i_gac, i_mo)


if __name__ == "__main__":
    unittest.main()
