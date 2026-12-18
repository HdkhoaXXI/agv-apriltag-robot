"""Test KHO FIRMWARE (ESP32_AGV/tools/fwstore.py) + duong nap theo TEN BAN cua Agvflash.

Khong cham phan cung: moi thu muc kho la thu muc tam, moi file .bin la file gia vai chuc byte,
esptool / chan / systemd deu la ban gia. Khong doc / ghi ~/agv_link that.

Chay: cd pi_link && python3 -m unittest discover -s tests
"""

import importlib.util
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

_HERE = os.path.dirname(os.path.abspath(__file__))
_TOOLS = os.path.normpath(os.path.join(_HERE, "..", "..", "ESP32_AGV", "tools"))


def _load(ten):
    spec = importlib.util.spec_from_file_location(ten, os.path.join(_TOOLS, ten + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _build_gia(d, boot_app0=True):
    """Mot thu muc .pio/build gia: 3-4 file .bin noi dung khac nhau."""
    os.makedirs(d, exist_ok=True)
    noi_dung = {"bootloader.bin": b"BL" * 10, "partitions.bin": b"PT" * 10,
                "firmware.bin": b"FW" * 100}
    if boot_app0:
        noi_dung["boot_app0.bin"] = b"B0" * 10
    for n, b in noi_dung.items():
        with open(os.path.join(d, n), "wb") as f:
            f.write(b)
    return d


class TestTen(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fw = _load("fwstore")

    def test_ten_dung_dang(self):
        for t in ("fm1.5.2", "fm0.0.1", "fm12.3.45"):
            self.assertTrue(self.fw.la_ten_ban(t), t)

    def test_ten_khong_phai_ban(self):
        """Ten env PlatformIO va duong dan KHONG duoc coi la ten ban."""
        for t in ("new_release", "new_t02_io", "old_t08_path_map", "fm1.5", "fm", "1.5.2", "", None):
            self.assertFalse(self.fw.la_ten_ban(t), t)

    def test_ten_sai_thi_bao_loi(self):
        with self.assertRaises(self.fw.LoiKho):
            self.fw.thu_muc("new_release")


class TestThemVaKhoa(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fw = _load("fwstore")

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.kho = os.path.join(self.tmp.name, "firmware")
        self.build = _build_gia(os.path.join(self.tmp.name, "build", "new_release"))

    def tearDown(self):
        for r, _, fs in os.walk(self.tmp.name):      # ban khoa bi chmod 0444
            for f in fs:
                os.chmod(os.path.join(r, f), 0o644)
        self.tmp.cleanup()

    def _them(self, ten="fm1.0.0", **kw):
        kw.setdefault("kho", self.kho)
        return self.fw.them(ten, self.build, **kw)

    def test_them_du_4_file_va_mo_ta(self):
        mt = self._them(tom_tat="ban thu", khung="11 x 8 o")
        for n in self.fw.FILES:
            self.assertTrue(os.path.isfile(os.path.join(mt["_dir"], n)), n)
        self.assertTrue(os.path.isfile(os.path.join(mt["_dir"], self.fw.META)))
        self.assertTrue(os.path.isfile(os.path.join(mt["_dir"], self.fw.MOTA)))
        self.assertEqual(mt["env"], "new_release")
        self.assertEqual(mt["tom_tat"], "ban thu")
        self.assertEqual(len(mt["sha256"]), 4)

    def test_sha256_la_cua_file_that(self):
        mt = self._them()
        that = self.fw.sha256_file(os.path.join(mt["_dir"], "firmware.bin"))
        self.assertEqual(mt["sha256"]["firmware.bin"], that)
        self.assertEqual(self.fw.kiem(self.fw.doc("fm1.0.0", self.kho)), [])

    def test_file_nap_copy_dung_byte(self):
        mt = self._them()
        for n in self.fw.FILES:
            with open(os.path.join(self.build, n), "rb") as a, \
                 open(os.path.join(mt["_dir"], n), "rb") as b:
                self.assertEqual(a.read(), b.read(), n)

    def test_khoa_thi_khong_ghi_de(self):
        self._them(khoa=True)
        with self.assertRaises(self.fw.LoiKho) as e:
            self._them(khoa=True, ghi_de=True)
        self.assertIn("DA KHOA", str(e.exception))

    def test_ban_khoa_cac_file_chi_doc(self):
        mt = self._them(khoa=True)
        for n in self.fw.FILES:
            self.assertFalse(os.stat(os.path.join(mt["_dir"], n)).st_mode & 0o222, n)

    def test_chua_khoa_van_doi_ghi_de_ro_rang(self):
        self._them()
        with self.assertRaises(self.fw.LoiKho):
            self._them()                     # thieu ghi_de
        self.assertTrue(self._them(ghi_de=True))

    def test_thieu_file_nguon_thi_tu_choi(self):
        os.remove(os.path.join(self.build, "firmware.bin"))
        with self.assertRaises(self.fw.LoiKho):
            self._them()

    def test_sua_file_thi_kiem_bao_loi(self):
        mt = self._them()
        p = os.path.join(mt["_dir"], "firmware.bin")
        os.chmod(p, 0o644)
        with open(p, "ab") as f:
            f.write(b"X")
        loi = self.fw.kiem(self.fw.doc("fm1.0.0", self.kho))
        self.assertTrue(any("sha256 KHAC" in x for x in loi), loi)

    def test_boot_app0_lay_tu_goi_khi_build_khong_co(self):
        """.pio/build khong co boot_app0.bin -> lay cua goi PlatformIO, nhung VAN copy vao kho."""
        b2 = _build_gia(os.path.join(self.tmp.name, "b2", "new_release"), boot_app0=False)
        goi = os.path.join(self.tmp.name, "goi", "packages", "framework-arduinoespressif32",
                           "tools", "partitions")
        os.makedirs(goi)
        with open(os.path.join(goi, "boot_app0.bin"), "wb") as f:
            f.write(b"GOI")
        mt = self.fw.them("fm2.0.0", b2, kho=self.kho, pio_dir=os.path.join(self.tmp.name, "goi"))
        with open(os.path.join(mt["_dir"], "boot_app0.bin"), "rb") as f:
            self.assertEqual(f.read(), b"GOI")

    def test_danh_sach_sap_theo_so(self):
        for t in ("fm1.10.0", "fm1.2.0", "fm10.0.0"):
            self._them(t)
        self.assertEqual([m["ten"] for m in self.fw.danh_sach(self.kho)],
                         ["fm1.2.0", "fm1.10.0", "fm10.0.0"])

    def test_thu_muc_la_khong_lam_do_danh_sach(self):
        self._them("fm1.2.0")
        os.makedirs(os.path.join(self.kho, "rac"))
        with open(os.path.join(self.kho, "README.md"), "w") as f:
            f.write("x")
        self.assertEqual([m["ten"] for m in self.fw.danh_sach(self.kho)], ["fm1.2.0"])

    def test_commit_chi_ra_thi_ghi_dung_commit_do(self):
        mt = self._them(commit="deadbee", commit_ngay="2026-12-04 10:14:42 +0700")
        self.assertEqual(mt["commit"], "deadbee")
        self.assertFalse(mt["co_thay_doi_chua_commit"])


class TestBanDangChay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fw = _load("fwstore")

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()

    def _ds(self):
        return [{"ten": "fm1.0.0", "sha256": {"firmware.bin": "aaa"}},
                {"ten": "fm1.1.0", "sha256": {"firmware.bin": "bbb"}}]

    def test_chua_co_ban_ghi_thi_khong_doan(self):
        self.assertIsNone(self.fw.dang_chay(self._ds(), None))
        self.assertIsNone(self.fw.doc_nap_cuoi(self.tmp.name))

    def test_khop_truoc_bang_sha256(self):
        r = {"ten": "ten-khac", "sha256_firmware": "bbb"}
        self.assertEqual(self.fw.dang_chay(self._ds(), r), "fm1.1.0")

    def test_khop_bang_ten_khi_khong_co_sha(self):
        self.assertEqual(self.fw.dang_chay(self._ds(), {"ten": "fm1.0.0"}), "fm1.0.0")

    def test_nap_bang_env_thi_khong_biet(self):
        """Nap bang ten env (khong qua kho) -> khong co ten ban -> KHONG doan la ban nao."""
        self.assertIsNone(self.fw.dang_chay(self._ds(), {"ten": None, "env": "new_release"}))

    def test_ghi_roi_doc_lai(self):
        self.assertTrue(self.fw.ghi_nap_cuoi("fm1.1.0", env="new_release", sha="bbb",
                                             thu_muc_link=self.tmp.name, now=123.0))
        r = self.fw.doc_nap_cuoi(self.tmp.name)
        self.assertEqual((r["ten"], r["env"], r["sha256_firmware"], r["luc"]),
                         ("fm1.1.0", "new_release", "bbb", 123.0))

    def test_khong_ghi_duoc_thi_tra_ve_False(self):
        self.assertFalse(self.fw.ghi_nap_cuoi("fm1.1.0", thu_muc_link="/proc/khong-ghi-duoc"))


class TestDongMoTa(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fw = _load("fwstore")

    def _mt(self, **kw):
        mt = {"ten": "fm1.5.2", "ngay_build": "2026-12-04 10:23", "commit": "475afb1",
              "env": "new_release", "fw_version": "1.5.2", "khoa": True,
              "co": {"firmware.bin": 388944}, "sha256": {"firmware.bin": "a" * 64},
              "tom_tat": "ban chot", "_dir": "/khong-co"}
        mt.update(kw)
        return mt

    def test_moi_ban_tu_3_den_5_dong(self):
        """1 dong ten + 2..4 dong mo ta (dong LOI chi hien khi ban hong)."""
        ln = self.fw.dong_mo_ta(self._mt(_dir=os.path.dirname(os.path.abspath(__file__))))
        self.assertGreaterEqual(len(ln), 3)
        self.assertLessEqual(len(ln), 5)

    def test_dong_khong_dai_qua_98(self):
        mt = self._mt(tom_tat="x" * 300, khung="y" * 300)
        for d in self.fw.dong_mo_ta(mt):
            self.assertLessEqual(len(d), 98, d)

    def test_sha256_in_du_64_ky_tu(self):
        txt = "\n".join(self.fw.dong_mo_ta(self._mt()))
        self.assertIn("a" * 64, txt)

    def test_danh_dau_ban_dang_chay(self):
        co = "\n".join(self.fw.dong_mo_ta(self._mt(), "fm1.5.2"))
        khong = "\n".join(self.fw.dong_mo_ta(self._mt(), "fm9.9.9"))
        self.assertIn(">>", co)
        self.assertIn("dang chay", co)
        self.assertNotIn(">>", khong)

    def test_ban_khoa_co_nhan(self):
        self.assertIn("[KHOA]", self.fw.dong_mo_ta(self._mt())[0])

    def test_mota_md_co_sha256_va_dia_chi(self):
        mt = self._mt(dia_chi=dict(zip(self.fw.FILES, self.fw.DIA_CHI)))
        md = self.fw.mota_md(mt)
        for mark in ("fm1.5.2", "0x10000", "a" * 64, "475afb1", "new_release"):
            self.assertIn(mark, md)


class TestAgvflashTheoTenBan(unittest.TestCase):
    """Agvflash <fm*>: tim dung thu muc kho, hoi xac nhan, ghi lai lan nap."""

    @classmethod
    def setUpClass(cls):
        cls.m = _load("flash_gpio")
        cls.fw = cls.m.fwstore

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.kho = os.path.join(self.tmp.name, "firmware")
        build = _build_gia(os.path.join(self.tmp.name, "build", "new_release"))
        self.mt = self.fw.them("fm1.0.0", build, kho=self.kho, tom_tat="ban thu")

    def tearDown(self):
        self.tmp.cleanup()

    def test_build_dir_cua_ten_ban_la_thu_muc_kho(self):
        self.assertEqual(self.m.build_dir_of("fm1.5.2"), self.fw.thu_muc("fm1.5.2"))

    def test_build_dir_cua_env_khong_doi(self):
        self.assertTrue(self.m.build_dir_of("new_release").endswith(".pio/build/new_release"))

    def test_flash_files_dung_boot_app0_trong_kho(self):
        files = self.m.flash_files(self.mt["_dir"], "/goi-khong-co")
        self.assertEqual(files[5], os.path.join(self.mt["_dir"], "boot_app0.bin"))
        self.assertEqual(files[0::2], list(self.fw.DIA_CHI))

    def test_flash_files_env_van_lay_boot_app0_cua_goi(self):
        files = self.m.flash_files("/b/new_release", "/goi")
        self.assertTrue(files[5].startswith("/goi/packages/"))

    def test_xac_nhan_in_sha256_va_hoi(self):
        ra, hoi = [], []
        ok = self.m.xac_nhan_ban(self.mt, hoi=lambda q: (hoi.append(q), "y")[1], out=ra.append)
        self.assertTrue(ok)
        self.assertEqual(len(hoi), 1)
        txt = "\n".join(ra)
        for n in self.fw.FILES:
            self.assertIn(n, txt)
        self.assertIn(self.mt["sha256"]["firmware.bin"], txt)

    def test_khong_go_y_thi_khong_nap(self):
        for tl in ("", "n", "Y ", "co"):
            with self.subTest(tl=tl):
                ok = self.m.xac_nhan_ban(self.mt, hoi=lambda q: tl, out=lambda s: None)
                self.assertEqual(ok, tl.strip().lower() in ("y", "yes"))

    def test_sha256_lech_thi_KHONG_HOI_GI(self):
        """Ban hong -> dung ngay, khong duoc hoi (tranh nguoi dung go 'y' theo quan tinh)."""
        p = os.path.join(self.mt["_dir"], "firmware.bin")
        with open(p, "ab") as f:
            f.write(b"X")
        hoi = []
        ok = self.m.xac_nhan_ban(self.mt, hoi=lambda q: hoi.append(q) or "y",
                                 out=lambda s: None, errf=lambda s: None)
        self.assertFalse(ok)
        self.assertEqual(hoi, [])

    def _header(self, ma):
        p = os.path.join(self.tmp.name, "config_room.h")
        with open(p, "w", encoding="ascii") as f:
            f.write('#define ROOM_HASH "%s"\n' % ma)
        return p

    def _xac_nhan(self, mt, header):
        ra, hoi = [], []
        ok = self.m.xac_nhan_ban(mt, hoi=lambda q: (hoi.append(q), "y")[1], out=ra.append, header=header)
        self.assertEqual((ok, len(hoi)), (True, 1))          # canh bao KHONG chan viec nap
        return "\n".join(ra)

    def test_ma_khung_lech_thi_canh_bao_vang_van_cho_nap(self):
        txt = self._xac_nhan(dict(self.mt, ma_khung="f88713d7"), self._header("5b819dc3"))
        self.assertIn("ma khung f88713d7", txt)
        self.assertIn(self.m.VANG + "CANH BAO", txt)
        self.assertIn("5b819dc3", txt)

    def test_ma_khung_trung_hoac_khong_co_header_thi_khong_canh_bao(self):
        mt = dict(self.mt, ma_khung="5b819dc3")
        for p in (self._header("5b819dc3"), os.path.join(self.tmp.name, "khong-co.h")):
            self.assertNotIn("CANH BAO", self._xac_nhan(mt, p))

    def test_ban_khong_co_ma_khung_ghi_khung_mac_dinh(self):
        """fm1.5.2: khong co ma_khung."""
        mt = dict(self.mt, ten="fm1.5.2")
        mt.pop("ma_khung", None)
        txt = self._xac_nhan(mt, os.path.join(self.tmp.name, "khong-co.h"))
        self.assertIn("khung mac dinh", txt)
        self.assertNotIn("CANH BAO", txt)
        self.assertIn("CANH BAO", self._xac_nhan(mt, self._header("5b819dc3")))
        self.assertIn("khung mac dinh", self.fw.dong_mo_ta(mt)[0])

    def test_ten_ban_co_ma4_va_ten_phong_dai(self):
        for t in ("fm1.7.0-phong_thu_mac_dinh_sao_5b81", "fm1.7.0-%s_5b819dc3" % ("a" * 24)):
            self.assertTrue(self.fw.la_ten_ban(t), t)

    def test_ghi_lan_nap_chi_khi_rc_0(self):
        goi = []
        self.m.ghi_lan_nap(0, self.mt, "new_release", ghi=lambda *a, **k: goi.append((a, k)) or True)
        self.m.ghi_lan_nap(2, self.mt, "new_release", ghi=lambda *a, **k: goi.append("rc2") or True)
        self.m.ghi_lan_nap(0, self.mt, "new_release", dry_run=True,
                           ghi=lambda *a, **k: goi.append("dry") or True)
        self.assertEqual(len(goi), 1)
        self.assertEqual(goi[0][0][0], "fm1.0.0")
        self.assertEqual(goi[0][1]["sha"], self.mt["sha256"]["firmware.bin"])

    def test_ghi_lan_nap_bang_env_khong_co_ten_ban(self):
        goi = []
        self.m.ghi_lan_nap(0, None, "new_release", ghi=lambda *a, **k: goi.append((a, k)) or True)
        self.assertIsNone(goi[0][0][0])
        self.assertEqual(goi[0][1]["env"], "new_release")

    def test_in_kho_danh_dau_ban_dang_chay(self):
        ra = []
        rc = self.m.in_kho(ds=[self.mt], rec={"ten": "fm1.0.0"}, out=ra.append)
        self.assertEqual(rc, 0)
        self.assertIn(">>", "\n".join(ra))

    def test_in_kho_khong_biet_thi_noi_that(self):
        ra = []
        self.m.in_kho(ds=[self.mt], rec={}, out=ra.append)
        self.assertIn("Chua doc duoc", "\n".join(ra))
        self.assertNotIn(">>", "\n".join(ra))

    def test_in_kho_nap_bang_env_thi_noi_khong_biet(self):
        ra = []
        self.m.in_kho(ds=[self.mt], rec={"ten": None, "env": "new_release"}, out=ra.append)
        txt = "\n".join(ra)
        self.assertNotIn(">>", txt)
        self.assertIn("khong biet", txt)

    def test_in_kho_rong(self):
        ra = []
        self.assertEqual(self.m.in_kho(ds=[], rec=None, out=ra.append), 0)
        self.assertIn("chua co ban nao", "\n".join(ra))

    def test_main_firmware_khong_cham_gi(self):
        """`--firmware` chi doc file: khong duoc dung dich vu, khong mo cong, khong cham chan."""
        m = self.m
        goi = []
        g = m.main.__globals__
        cu = {k: g[k] for k in ("in_kho", "with_flash_lock", "open_pins", "run_cmd")}
        g["in_kho"] = lambda *a, **k: goi.append("in_kho") or 0
        for k in ("with_flash_lock", "open_pins", "run_cmd"):
            g[k] = lambda *a, **kw: (_ for _ in ()).throw(AssertionError("cham phan cung!"))
        try:
            self.assertEqual(m.main(["--firmware"]), 0)
        finally:
            g.update(cu)
        self.assertEqual(goi, ["in_kho"])

    def test_main_ten_ban_khong_co_trong_kho_thi_bao_loi(self):
        rc = self.m.main(["fm9.9.9"])
        self.assertEqual(rc, 2)

    def test_fm_json_doc_duoc_bang_json(self):
        with open(os.path.join(self.mt["_dir"], self.fw.META), "r", encoding="utf-8") as f:
            self.assertEqual(json.load(f)["ten"], "fm1.0.0")


if __name__ == "__main__":
    unittest.main()
