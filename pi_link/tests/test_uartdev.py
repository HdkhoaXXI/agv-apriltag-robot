"""Test agvlink/uartdev.py tren CAY SYSFS GIA - khong doc /sys that, khong mo cong nao.

Chay: cd pi_link && python3 -m unittest discover -s tests

Boi canh (ban 5.20, 2026-11-20): duong GPIO doi tu PL011 so 0 (`ttyAMA0`, `serial0`, GPIO14/15)
sang UART4 (GPIO8/9). UART4 KHONG phai `serial0`, va so N trong `/dev/ttyAMAN` do thu tu probe cua
kernel quyet dinh -> KHONG DOAN duoc. uartdev do theo nut device-tree `serial@7e201800`
(nguon: /proc/device-tree/__symbols__/uart4 tren may, doc 2026-11-20).
"""

import io
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from agvlink import uartdev  # noqa: E402


class CaySysfsGia:
    """Dung `/sys/class/tty/<ten>/device/of_node -> .../<nut>` gia trong thu muc tam."""

    def __init__(self):
        self.root = tempfile.mkdtemp(prefix="agv-uartdev-test-")
        self.sysfs = os.path.join(self.root, "sys", "class", "tty")
        self.dev = os.path.join(self.root, "dev")
        self.of = os.path.join(self.root, "of")
        for d in (self.sysfs, self.dev, self.of):
            os.makedirs(d)

    def them(self, ten, nut):
        """Them cong `ten` (vd "ttyAMA1") voi nut device-tree `nut` (vd "serial@7e201800")."""
        dev_dir = os.path.join(self.sysfs, ten, "device")
        os.makedirs(dev_dir)
        dich = os.path.join(self.of, nut)
        if not os.path.isdir(dich):
            os.makedirs(dich)
        os.symlink(dich, os.path.join(dev_dir, "of_node"))

    def them_khong_of_node(self, ten):
        """Cong khong co `device/of_node` (vd tty ao) - phai bi bo qua, khong gay loi."""
        os.makedirs(os.path.join(self.sysfs, ten, "device"))

    def don(self):
        shutil.rmtree(self.root, ignore_errors=True)


class TestFindByOfNode(unittest.TestCase):
    def setUp(self):
        self.c = CaySysfsGia()

    def tearDown(self):
        self.c.don()

    def _tim(self, nut=uartdev.UART4_NODE):
        return uartdev.find_by_of_node(nut, sysfs=self.c.sysfs, dev_dir=self.c.dev)

    def test_nut_uart4_lay_tu_device_tree_cua_may(self):
        """Dia chi thanh ghi cua UART4 tren BCM2711 - KHONG duoc doan lai."""
        self.assertEqual(uartdev.UART4_NODE, "serial@7e201800")
        self.assertEqual(uartdev.UART0_NODE, "serial@7e201000")

    def test_khong_co_cong_nao(self):
        self.assertIsNone(self._tim())

    def test_chi_co_uart0_thi_khong_nhan(self):
        """Truong hop THAT TE truoc khi bat overlay: chi co ttyAMA0 = uart0 -> phai tra None."""
        self.c.them("ttyAMA0", uartdev.UART0_NODE)
        self.assertIsNone(self._tim())

    def test_tim_dung_uart4_khi_co_ca_uart0(self):
        """Truong hop THAT TE sau khi bat overlay: uart0 van bat -> uart4 KHONG phai ttyAMA0."""
        self.c.them("ttyAMA0", uartdev.UART0_NODE)
        self.c.them("ttyAMA1", uartdev.UART4_NODE)
        self.assertEqual(self._tim(), os.path.join(self.c.dev, "ttyAMA1"))

    def test_so_tty_khong_co_dinh(self):
        """Cung mot UART4 co the ra so khac tuy thu tu probe -> khong duoc viet cung ten."""
        self.c.them("ttyAMA0", "serial@7e201400")
        self.c.them("ttyAMA1", "serial@7e201600")
        self.c.them("ttyAMA3", uartdev.UART4_NODE)
        self.assertEqual(self._tim(), os.path.join(self.c.dev, "ttyAMA3"))

    def test_uart4_la_ttyama0_khi_uart0_tat(self):
        self.c.them("ttyAMA0", uartdev.UART4_NODE)
        self.assertEqual(self._tim(), os.path.join(self.c.dev, "ttyAMA0"))

    def test_bo_qua_cong_khong_co_of_node(self):
        self.c.them_khong_of_node("ttyAMA0")
        self.c.them("ttyAMA1", uartdev.UART4_NODE)
        self.assertEqual(self._tim(), os.path.join(self.c.dev, "ttyAMA1"))

    def test_of_node_name_tra_none_khi_khong_co(self):
        self.c.them_khong_of_node("ttyAMA5")
        self.assertIsNone(uartdev.of_node_name(os.path.join(self.c.sysfs, "ttyAMA5")))

    def test_of_node_name_doc_dung_ten(self):
        self.c.them("ttyAMA2", uartdev.UART4_NODE)
        self.assertEqual(uartdev.of_node_name(os.path.join(self.c.sysfs, "ttyAMA2")),
                         uartdev.UART4_NODE)

    def test_nhieu_cong_trung_nut_thi_lay_ten_nho_nhat(self):
        """Khong xay ra tren phan cung thuc, nhung phai on dinh (khong phu thuoc thu tu glob)."""
        self.c.them("ttyAMA2", uartdev.UART4_NODE)
        self.c.them("ttyAMA1", uartdev.UART4_NODE)
        self.assertEqual(self._tim(), os.path.join(self.c.dev, "ttyAMA1"))

    def test_sysfs_khong_ton_tai_thi_tra_none(self):
        self.assertIsNone(uartdev.find_by_of_node(uartdev.UART4_NODE,
                                                  sysfs="/khong-co-thu-muc-nay/tty",
                                                  dev_dir=self.c.dev))


class TestResolve(unittest.TestCase):
    """`gpio_dev` cua config.ini -> duong dan cong that."""

    def setUp(self):
        self.c = CaySysfsGia()

    def tearDown(self):
        self.c.don()

    def _resolve(self, val):
        return uartdev.resolve(val, uartdev.UART4_NODE, sysfs=self.c.sysfs, dev_dir=self.c.dev)

    def test_auto_tim_duoc(self):
        self.c.them("ttyAMA1", uartdev.UART4_NODE)
        dev, why = self._resolve("auto")
        self.assertEqual(dev, os.path.join(self.c.dev, "ttyAMA1"))
        self.assertIn("of_node", why)

    def test_auto_khong_tim_duoc_thi_none_va_noi_ro_ly_do(self):
        self.c.them("ttyAMA0", uartdev.UART0_NODE)
        dev, why = self._resolve("auto")
        self.assertIsNone(dev)
        self.assertIn("dtoverlay=uart4", why)
        self.assertIn(uartdev.UART4_NODE, why)

    def test_rong_cung_coi_la_auto(self):
        self.c.them("ttyAMA1", uartdev.UART4_NODE)
        self.assertEqual(self._resolve("")[0], os.path.join(self.c.dev, "ttyAMA1"))
        self.assertEqual(self._resolve(None)[0], os.path.join(self.c.dev, "ttyAMA1"))

    def test_auto_khong_phan_biet_chu_hoa(self):
        self.c.them("ttyAMA1", uartdev.UART4_NODE)
        self.assertEqual(self._resolve("AUTO")[0], os.path.join(self.c.dev, "ttyAMA1"))
        self.assertEqual(self._resolve(" auto ")[0], os.path.join(self.c.dev, "ttyAMA1"))

    def test_ep_bang_tay_thi_dung_y_nguyen(self):
        """Nguoi dung ep ten trong config.ini -> KHONG do lai, khong doi gia tri."""
        dev, why = self._resolve("/dev/ttyAMA7")
        self.assertEqual(dev, "/dev/ttyAMA7")
        self.assertIn("ep bang tay", why)

    def test_ep_bang_tay_duoc_ton_trong_du_do_duoc_cong_khac(self):
        self.c.them("ttyAMA1", uartdev.UART4_NODE)
        self.assertEqual(self._resolve("/dev/ttyAMA7")[0], "/dev/ttyAMA7")


class TestKhongChamPhanCung(unittest.TestCase):
    """uartdev chi doc chan de sysfs - khong mo cong, khong cham GPIO."""

    def test_khong_mo_cong_khong_cham_gpio(self):
        with io.open(uartdev.__file__, encoding="utf-8") as f:
            src = f.read()
        for xau in ("import serial", "gpiomem", "gpiomux", "Serial(", "sudo"):
            self.assertNotIn(xau, src, "uartdev khong duoc dung %r" % xau)

    def test_chi_dung_glob_va_os(self):
        self.assertTrue(hasattr(uartdev, "glob") and hasattr(uartdev, "os"))


if __name__ == "__main__":
    unittest.main()
