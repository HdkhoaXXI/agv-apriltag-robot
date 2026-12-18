"""Test agvlink/uartbusy.py - AI dang giu cong UART (hang muc E1, 2026-11-28).

KHONG mo cong serial nao, KHONG doc /proc that: moi bai dung mot cay /proc GIA trong thu muc tam
(thu muc <pid>/fd voi cac lien ket mem tro tung dich). Dung voi luat "TEST KHONG DUOC CHAM PHAN CUNG".

Chay: cd pi_link && python3 -m unittest discover -s tests
"""

import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from agvlink import uartbusy   # noqa: E402

PORT = "/dev/ttyAMA1"          # ten duong CHUOI thoi - khong he mo file nay


class ProcGia:
    """Cay /proc gia: them tien trinh bang pid + ten + danh sach fd (duong dan dich)."""

    def __init__(self):
        self.root = tempfile.mkdtemp(prefix="procgia_")

    def them(self, pid, comm, cmdline, fds=(), fd_khong_doc_duoc=False):
        d = os.path.join(self.root, str(pid))
        os.makedirs(d)
        with open(os.path.join(d, "comm"), "w") as f:
            f.write(comm + "\n")
        with open(os.path.join(d, "cmdline"), "wb") as f:
            f.write(("\0".join(cmdline.split(" ")) + "\0").encode())
        fdd = os.path.join(d, "fd")
        os.makedirs(fdd)
        for i, dich in enumerate(fds):
            os.symlink(dich, os.path.join(fdd, str(i)))
        if fd_khong_doc_duoc:
            os.chmod(fdd, 0o000)        # mo phong /proc cua user KHAC
        return d

    def xoa(self):
        for dirpath, dirnames, _ in os.walk(self.root):
            for d in dirnames:
                try:
                    os.chmod(os.path.join(dirpath, d), 0o700)
                except OSError:
                    pass
        shutil.rmtree(self.root, ignore_errors=True)


class TestNhanDienAgvlink(unittest.TestCase):
    def test_ten_va_dong_lenh_deu_tinh(self):
        self.assertTrue(uartbusy.la_agvlink("python3", "/usr/bin/python3 pi_link/bin/agvlink run"))
        self.assertTrue(uartbusy.la_agvlink("agv-link", ""))
        self.assertTrue(uartbusy.la_agvlink("", "agv_link/daemon.py"))

    def test_tien_trinh_khac_khong_bi_nham(self):
        self.assertFalse(uartbusy.la_agvlink("python3", "pio device monitor"))
        self.assertFalse(uartbusy.la_agvlink("minicom", "minicom -D /dev/ttyAMA1"))


class TestQuet(unittest.TestCase):
    def setUp(self):
        self.p = ProcGia()
        self.addCleanup(self.p.xoa)

    def test_khong_ai_giu_thi_sach(self):
        self.p.them(101, "bash", "-bash", fds=("/dev/null",))
        kq = uartbusy.quet(PORT, proc_root=self.p.root)
        self.assertTrue(kq.sach)
        self.assertTrue(kq.nap_duoc)

    def test_chi_agvlink_giu_thi_VAN_nap_duoc(self):
        self.p.them(222, "python3", "/usr/bin/python3 /home/x/pi_link/bin/agvlink run", fds=(PORT,))
        kq = uartbusy.quet(PORT, proc_root=self.p.root)
        self.assertFalse(kq.sach)
        self.assertTrue(kq.nap_duoc)                 # script tu `systemctl stop agv-link`
        self.assertEqual([h.pid for h in kq.agvlink], [222])
        self.assertEqual(kq.khac, [])
        self.assertIn("agv-link giu", uartbusy.dong_bao_cao(kq)[0])

    def test_tien_trinh_KHAC_giu_thi_DUNG(self):
        self.p.them(333, "python3", "python3 -m serial.tools.miniterm /dev/ttyAMA1", fds=(PORT,))
        kq = uartbusy.quet(PORT, proc_root=self.p.root)
        self.assertFalse(kq.nap_duoc)
        self.assertEqual([h.pid for h in kq.khac], [333])
        dong = uartbusy.dong_bao_cao(kq, "truoc read_mac")
        self.assertIn("DANG BI GIU", dong[0])
        self.assertIn("truoc read_mac", dong[0])
        self.assertTrue(any("PID 333" in d for d in dong))          # PID + ten phai duoc in ra
        self.assertTrue(any("miniterm" in d for d in dong))
        self.assertTrue(any("KHONG TU KILL" in d.upper() for d in dong))

    def test_ca_agvlink_va_tien_trinh_khac(self):
        self.p.them(222, "python3", "pi_link/bin/agvlink run", fds=(PORT,))
        self.p.them(444, "cat", "cat /dev/ttyAMA1", fds=(PORT,))
        kq = uartbusy.quet(PORT, proc_root=self.p.root)
        self.assertFalse(kq.nap_duoc)                # mot tien trinh khac la du de DUNG
        self.assertEqual([h.pid for h in kq.khac], [444])

    def test_fd_tro_cho_khac_thi_khong_tinh(self):
        self.p.them(555, "cat", "cat /dev/ttyAMA0", fds=("/dev/ttyAMA0", "/dev/null"))
        self.assertTrue(uartbusy.quet(PORT, proc_root=self.p.root).sach)

    def test_bo_qua_chinh_minh(self):
        self.p.them(777, "python3", "flash_gpio.py new_release", fds=(PORT,))
        kq = uartbusy.quet(PORT, proc_root=self.p.root, bo_qua_pid=777)
        self.assertTrue(kq.sach)

    def test_khong_doc_duoc_proc_thi_NOI_RO_chu_khong_bao_sach(self):
        if os.geteuid() == 0:
            self.skipTest("chay bang root thi doc duoc moi /proc")
        self.p.them(888, "x", "x", fds=("/dev/null",), fd_khong_doc_duoc=True)
        kq = uartbusy.quet(PORT, proc_root=self.p.root)
        self.assertEqual(kq.khong_doc_duoc, 1)
        self.assertTrue(kq.nap_duoc)                 # khong co bang chung bi giu -> di tiep
        self.assertTrue(any("khong soi duoc /proc" in d for d in uartbusy.dong_bao_cao(kq)))

    def test_proc_khong_ton_tai_khong_nem_ngoai_le(self):
        kq = uartbusy.quet(PORT, proc_root=os.path.join(self.p.root, "khong-co"))
        self.assertTrue(kq.sach)


if __name__ == "__main__":
    unittest.main()
