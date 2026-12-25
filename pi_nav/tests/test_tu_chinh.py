# -*- coding: utf-8 -*-
"""Chế độ camera (Thủ công / Agent tự chỉnh) + tự chỉnh V4L2 cho AprilTag. Camera, ảnh, ODO, dịch vụ web đều GIẢ:
không gọi v4l2-ctl, không chạm camera / tmux / file trạng thái thật."""
import csv
import glob
import importlib
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PI_NAV = os.path.dirname(HERE)
REPO = os.path.dirname(PI_NAV)
TV = os.path.join(PI_NAV, "tagview")
sys.path.insert(0, TV)
sys.path.insert(0, PI_NAV)
import che_do                           # noqa: E402
import tu_chinh                         # noqa: E402
import v4l2mon                          # noqa: E402

try:
    from py_mini_racer import MiniRacer
except ImportError:
    MiniRacer = None

CALIB = os.path.expanduser("~/calibration_codes")
DRIVER = """
                     brightness 0x00980900 (int)    : min=-128 max=127 step=1 default=0 value={brightness}
                       contrast 0x00980901 (int)    : min=0 max=95 step=1 default=32 value={contrast}
                          gamma 0x00980910 (int)    : min=72 max=500 step=1 default=100 value={gamma}
                           gain 0x00980913 (int)    : min=0 max=63 step=1 default=32 value={gain}
                      sharpness 0x0098091b (int)    : min=0 max=6 step=1 default=3 value={sharpness}
                  auto_exposure 0x009a0901 (menu)   : min=0 max=3 default=3 value={auto_exposure}
				1: Manual Mode
				3: Aperture Priority Mode
         exposure_time_absolute 0x009a0902 (int)    : min=1 max=5000 step=1 default=313 value={exposure_time_absolute}{co}
                 focus_absolute 0x009a090a (int)    : min=0 max=250 step=5 default=0 value=10
"""
TOT = {"exposure_time_absolute": 120, "gain": 40, "brightness": 10, "contrast": 45, "gamma": 150, "sharpness": 4}


class Cam:
    """Driver giả: phơi sáng tự động thì ô phơi sáng inactive và không nhận ghi (như camera thật)."""

    def __init__(self, ae=1):
        self.v = {"auto_exposure": ae, "exposure_time_absolute": 313, "gain": 32, "brightness": 0, "contrast": 32,
                  "gamma": 100, "sharpness": 3}
        self.ghi, self.nuot = [], set()

    def text(self):
        return DRIVER.format(co=" flags=inactive" if self.v["auto_exposure"] != 1 else "", **self.v)

    def set(self, device, name, value):
        self.ghi.append((name, value))
        if name in self.nuot or (name == "exposure_time_absolute" and self.v["auto_exposure"] != 1):
            return 255, "Invalid argument"
        self.v[name] = value
        return 0, ""


def anh_gia(cam, so_tag=1):
    """Số đo giả: càng gần TOT margin càng cao, phơi quá thì cháy; tự động = chất lượng trung bình."""
    v = cam.v
    xa = abs(math.log2(v["exposure_time_absolute"] / TOT["exposure_time_absolute"])) if v["auto_exposure"] == 1 else 1.5
    xa += sum(abs(v[n] - TOT[n]) / r for n, r in (("gain", 63), ("brightness", 255), ("contrast", 95), ("gamma", 428),
                                                  ("sharpness", 6)))
    k = {"ids": list(range(so_tag)), "margin": [max(5.0, 100 - 25 * xa)] * so_tag, "reproj": [0.3] * so_tag,
         "pose": (0.0, 0.0, 0.0) if so_tag else None, "sat": 0.02 * xa, "dark": 0.01, "mean": 150}
    return tu_chinh.tong_hop([k] * 10)


class Nen(unittest.TestCase):
    AE = 1

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="tu_chinh_")
        self.addCleanup(shutil.rmtree, self.dir, True)
        cu = che_do.TEP
        self.addCleanup(setattr, che_do, "TEP", cu)
        che_do.TEP = os.path.join(self.dir, "che_do.json")
        che_do.dat(che_do.AGENT, "test")
        self.cam, self.so_tag, self.chan = Cam(self.AE), 1, ""
        self.moi_khung = lambda: None
        self.mon = v4l2mon.V4l2Monitor("gia", folder=os.path.join(self.dir, "v4l2"), read_fn=self.cam.text,
                                       set_fn=self.cam.set)

        def do(n, kiem, du=None):
            self.moi_khung()
            kiem()
            return anh_gia(self.cam, self.so_tag)
        self.tc = tu_chinh.TuChinh(self.mon, do, lambda: self.chan, csv_dir=self.dir)
        kiem_s, tu_chinh.KIEM_S = tu_chinh.KIEM_S, 0.0
        self.addCleanup(setattr, tu_chinh, "KIEM_S", kiem_s)

    def chay(self):
        self.assertEqual(self.tc.bat(), "")
        self.tc.luong.join(20)
        return self.tc.xem()


class TestPhanThuan(unittest.TestCase):
    def test_them_mot_tag_luon_thang(self):
        tot1 = dict(so_tag=1, margin=300, chieu_lai_px=0, rung_mm=0, rung_do=0, chay_pt=0, toi_pt=0, sang_tb=150)
        xau2 = dict(so_tag=2, margin=0, chieu_lai_px=99, rung_mm=999, rung_do=9, chay_pt=99, toi_pt=99, sang_tb=0)
        self.assertGreater(tu_chinh.diem(xau2), tu_chinh.diem(tot1))

    def test_phat_tung_thanh_phan(self):
        nen = dict(so_tag=1, margin=80, chieu_lai_px=0.3, rung_mm=1, rung_do=0.1, chay_pt=1, toi_pt=1, sang_tb=150)
        for doi in ({"margin": 60}, {"chieu_lai_px": 1}, {"rung_mm": 5}, {"rung_do": 1}, {"chay_pt": 9}, {"toi_pt": 9},
                    {"sang_tb": 60}, {"rung_mm": None}):
            self.assertLess(tu_chinh.diem(dict(nen, **doi)), tu_chinh.diem(nen), doi)
        self.assertEqual(tu_chinh.diem(dict(nen, chay_pt=4.9, toi_pt=4.9)), tu_chinh.diem(nen))      # dưới 5 %: không phạt

    def test_do_rung_chi_tinh_trong_cung_bo_tag(self):
        k = lambda ids, x: dict(ids=ids, margin=[50], reproj=[0.2], pose=(x, 0, 0), sat=0, dark=0, mean=150)  # noqa: E731
        m = tu_chinh.tong_hop([k([1], 1.0)] * 5 + [k([1, 2], 2.0)] * 4)
        self.assertEqual((m["rung_mm"], round(m["so_tag"], 2)), (0.0, 1.44))
        self.assertIsNone(tu_chinh.tong_hop([k([1], 1.0)] * 2)["rung_mm"])

    def test_ung_vien_trong_khoang_dung_buoc(self):
        for lo, hi, buoc in ((0, 6, 1), (-128, 127, 1), (0, 250, 5), (1, 5000, 1), (0, 1, 1)):
            for name in ("gain", "exposure_time_absolute"):
                for vong in (1, 2):
                    for v in (lo, hi - (hi - lo) % buoc, lo + (hi - lo) // buoc // 2 * buoc):
                        uv = tu_chinh.ung_vien(name, {"min": lo, "max": hi, "step": buoc}, v, vong, rong=vong == 1)
                        self.assertTrue(uv, (name, lo, hi, v))
                        self.assertNotIn(v, uv)
                        self.assertTrue(all(lo <= q <= hi and (q - lo) % buoc == 0 for q in uv), (uv, lo, hi, buoc))

    def test_odo(self):
        yen = {"age_s": 0.01, "v_mm_s": 0.0, "w_mrad_s": 0.0}
        self.assertEqual(tu_chinh.odo_ly_do({"pose": yen}), "")
        for doi, chu in (({"v_mm_s": 40}, "di chuyển"), ({"w_mrad_s": -200}, "di chuyển"), ({"age_s": 9}, "cũ")):
            self.assertIn(chu, tu_chinh.odo_ly_do({"pose": dict(yen, **doi)}))
        self.assertIn("không có ODO", tu_chinh.odo_ly_do({"pose": None}))

        def hong(*a, **k):
            raise OSError("tu choi")
        self.assertIn("không đọc được ODO", tu_chinh.odo_tu_map(opener=hong))


class TestCheDo(Nen):
    def test_mac_dinh_va_file_hong_la_thu_cong(self):
        for nd in (None, "{rac", "[]", '{"che_do": "agent"}'):
            if nd is None:
                os.unlink(che_do.TEP)
            else:
                with open(che_do.TEP, "w", encoding="utf-8") as fh:
                    fh.write(nd)
            self.assertEqual((che_do.dang_dung(), che_do.chan_ghi()), (che_do.THU_CONG, ""), nd)

    def test_dich_vu_chet_thi_coi_nhu_thu_cong(self):
        self.assertEqual(che_do.dang_dung(), che_do.AGENT)
        self.sua(sinh="1")                          # pid đã được tiến trình khác dùng lại
        self.assertEqual(che_do.dang_dung(), che_do.THU_CONG)

    def sua(self, **kw):
        with open(che_do.TEP, encoding="utf-8") as fh:
            d = dict(json.load(fh), **kw)
        with open(che_do.TEP, "w", encoding="utf-8") as fh:
            json.dump(d, fh)

    def test_khoi_dong_lai_dich_vu_ve_thu_cong(self):
        self.assertEqual(che_do.khoi_dong(), che_do.THU_CONG)
        self.assertEqual((che_do.dang_dung(), che_do.su_kien()[0]["sang"]), (che_do.THU_CONG, che_do.THU_CONG))

    def test_bat_pi_giu_che_do_mot_lan(self):
        che_do.nho_bo_cu({"gain": 1})
        self.sua(boot_id="lan-bat-truoc")
        self.assertEqual(che_do.khoi_dong(), che_do.AGENT)
        self.assertIsNone(che_do.bo_cu_do_dang())
        self.assertEqual(che_do.khoi_dong(), che_do.THU_CONG)          # dịch vụ khởi động lại trong cùng lần bật

    def test_moi_lan_doi_ghi_mot_su_kien(self):
        n = len(che_do.su_kien())
        che_do.dat(che_do.AGENT, "x")                                  # không đổi gì: không ghi
        self.assertEqual(len(che_do.su_kien()), n)
        che_do.dat(che_do.THU_CONG, "1.2.3.4")
        e = che_do.su_kien()[0]
        self.assertEqual((len(che_do.su_kien()), e["tu"], e["sang"], e["ai"]), (n + 1, "agent", "thu_cong", "1.2.3.4"))


class TestDo(Nen):
    def test_tim_bo_tot_hon_roi_tra_bo_cu(self):
        cu = dict(self.cam.v)
        st = self.chay()
        self.assertEqual((st["trang_thai"], st["loi"]), ("xong", ""))
        k = st["kq"]
        self.assertTrue(k["tot_hon"])
        self.assertGreater(k["sau"]["diem"], k["truoc"]["diem"] + 20)
        self.assertLess(abs(math.log2(k["de_xuat"]["exposure_time_absolute"] / 120)), 0.5)
        self.assertLess(abs(k["de_xuat"]["gain"] - 40), 6)
        self.assertEqual((self.cam.v, k["da_ap_dung"]), (cu, False))   # chưa bấm Áp dụng: camera ở bộ cũ
        self.assertFalse(os.path.exists(self.mon.folder))              # chưa lưu file nào
        self.assertLessEqual({n for n, _ in self.cam.ghi}, set(tu_chinh.THU) | {"auto_exposure"})
        self.assertIsNone(che_do.bo_cu_do_dang())

    def test_csv_tung_phep_thu(self):
        k = self.chay()["kq"]
        with open(k["csv"], encoding="utf-8") as fh:
            hang = list(csv.DictReader(fh))
        self.assertEqual((len(hang), tuple(hang[0])), (k["so_thu"], tu_chinh.COT + tu_chinh.COT_THEM + tuple("ms_" + c for c in tu_chinh.COT_GIO)))
        self.assertEqual((hang[0]["control"], hang[-1]["control"]), ("bo_cu", "de_xuat"))
        self.assertEqual(float(hang[-1]["diem"]), k["sau"]["diem"])

    def test_gia_tri_driver_khong_nhan_thi_bo_qua(self):
        self.cam.nuot = {"gamma"}
        k = self.chay()["kq"]
        self.assertEqual(k["de_xuat"]["gamma"], 100)
        self.assertNotIn("gamma", [d["name"] for d in k["doi"]])

    def test_dung_giua_chung_tra_bo_cu(self):
        cu, dem = dict(self.cam.v), []

        def khung():
            dem.append(1)
            if len(dem) == 4:
                self.tc.dung()
        self.moi_khung = khung
        st = self.chay()
        self.assertEqual((st["trang_thai"], st["kq"], self.cam.v), ("loi", None, cu))
        self.assertIn("đã dừng", st["loi"])

    def test_xe_chay_giua_chung_tra_bo_cu(self):
        cu, dem = dict(self.cam.v), []

        def khung():
            dem.append(1)
            if len(dem) == 5:
                self.chan = "đang chạy lộ trình"
        self.moi_khung = khung
        st = self.chay()
        self.assertEqual((st["bo_qua"], st["loi"], self.cam.v), (True, "đang chạy lộ trình", cu))

    def test_loi_doc_anh_van_tra_bo_cu(self):
        cu, dem = dict(self.cam.v), []

        def khung():
            dem.append(1)
            if len(dem) == 3:
                raise RuntimeError("camlive mat")
        self.moi_khung = khung
        st = self.chay()
        self.assertEqual((st["bo_qua"], self.cam.v), (False, cu))
        self.assertIn("camlive mat", st["loi"])

    def test_khong_thay_tag(self):
        self.so_tag = 0
        st = self.chay()
        self.assertEqual((st["bo_qua"], st["loi"], self.cam.ghi), (True, "không thấy tag nào", []))

    def test_het_gio_van_co_ket_qua(self):
        self.tc.t_max = -1
        st = self.chay()
        self.assertTrue(st["kq"]["het_gio"])
        self.assertFalse(st["kq"]["tot_hon"])

    def test_dieu_kien_bat(self):
        self.chan = "xe đang di chuyển (ODO)"
        self.assertIn("di chuyển", self.tc.bat())
        self.chan = ""
        che_do.dat(che_do.THU_CONG)
        self.assertIn("Agent tự chỉnh", self.tc.bat())
        self.assertEqual(self.cam.ghi, [])

    def test_khong_bao_banner_khi_dang_do(self):
        self.moi_khung = lambda: self.mon.step(settle=False)
        self.chay()
        self.mon.step(settle=False)
        self.assertIsNone(self.mon.event)


class TestTocDo(Nen):
    """Dò thô ít khung, bỏ sớm giá trị kém, dừng khi một vòng không cải thiện."""
    TOT = dict(so_tag=2.0, margin=80, chieu_lai_px=0.1, rung_mm=3.0, rung_do=0.1, chay_pt=0, toi_pt=0, sang_tb=150)

    @staticmethod
    def k(so_tag, margin=80, x=0.0):
        return dict(ids=list(range(so_tag)), margin=[margin] * so_tag, reproj=[0.1] * so_tag, pose=(x, 0, 0), sat=0, dark=0,
                    mean=150)

    def test_bo_som(self):
        k, b = self.k, lambda ks: tu_chinh.bo_som(ks, self.TOT)
        self.assertFalse(b([k(0)]))                                    # một khung chưa nói lên gì
        self.assertTrue(b([k(1)] * 2))                                 # mất hẳn một tag
        self.assertFalse(b([k(2), k(1)]))
        self.assertTrue(b([k(2, 40)] * 4))                             # cùng số tag, margin kém
        self.assertFalse(b([k(2, 120)] * 4))                           # hứa hẹn: đo tiếp cho đủ
        self.assertFalse(b([k(3, 40)] * 4))                            # thêm tag
        self.assertFalse(b([k(2, 40)] * 5))                            # đã qua mốc dò thô: đo cho hết

    def test_gia_tri_kem_ton_it_khung_gia_tri_chon_do_du(self):
        so = []

        def do(n, kiem, du=None):
            kiem()
            goc, ks = anh_gia(self.cam, 1), []
            while len(ks) < n:
                ks.append(self.k(1, goc["margin"]))
                if du is not None and du(ks):
                    break
            so.append(len(ks))
            return tu_chinh.tong_hop(ks)
        self.tc.do_fn = do
        k = self.chay()["kq"]
        with open(k["csv"], encoding="utf-8") as fh:
            hang = list(csv.DictReader(fh))
        self.assertTrue(k["tot_hon"])
        self.assertTrue(all(h["so_khung"] == str(tu_chinh.N_KHUNG) for h in hang if h["chon"] == "1"))
        self.assertGreater(sum(n == tu_chinh.N_THO for n in so), 5)
        self.assertLess(sum(so), 0.75 * len(so) * tu_chinh.N_KHUNG)

    def test_mot_vong_khong_cai_thien_thi_dung(self):
        self.cam.v.update(TOT)
        k = self.chay()["kq"]
        with open(k["csv"], encoding="utf-8") as fh:
            vong = {h["vong"] for h in csv.DictReader(fh)}
        self.assertEqual((vong, k["tot_hon"]), ({"0", "1", str(tu_chinh.SO_VONG + 1)}, False))

    def test_phia_kem_ro_ret_khong_thu_xa_hon(self):
        do_goc = self.tc.do_fn
        self.tc.do_fn = lambda n, kiem, du=None: do_goc(n, kiem) if self.cam.v["gain"] >= 32 else anh_gia(self.cam, 0)
        self.chay()
        thu = [v for n, v in self.cam.ghi if n == "gain" and v < 32]
        self.assertIn(24, thu)
        self.assertNotIn(16, thu)                                      # 24 mất tag: không thử 16


class TestTranPhoi(Nen):
    """Ca 25/12/2026 10:47: phơi sáng 438 -> 876, nhịp 31 -> 11 khung/s, rung 3,1 -> 6,1 mm mà vẫn được đề xuất."""

    def setUp(self):
        super().setUp()
        self.con_nhanh = 438                                            # phơi dài hơn mức này: camera tụt nhịp
        self.rung = lambda v: 3.0

        def do(n, kiem, du=None):                                       # cảnh tối: phơi càng lâu điểm càng cao
            kiem()
            v = self.cam.v["exposure_time_absolute"]
            return dict(so_tag=2.0, margin=20 * math.log2(v), chieu_lai_px=0.1, rung_mm=self.rung(v), rung_do=0.1, chay_pt=0,
                        toi_pt=0, sang_tb=150, so_khung=10, fps=31.0 if v <= self.con_nhanh else 11.0)
        self.tc.do_fn = do

    def lap(self, phoi, lan=6):
        """Dò + áp dụng `lan` lần liên tiếp -> phơi sáng đã thử / đã áp dụng cao nhất."""
        self.cam.v["exposure_time_absolute"] = phoi
        ra = []
        for _ in range(lan):
            n = len(self.cam.ghi)
            self.chay()
            thu = [v for t, v in self.cam.ghi[n:-1] if t == "exposure_time_absolute"]
            self.tc.ap_dung()
            ra.append((max(thu, default=0), self.cam.v["exposure_time_absolute"]))
        return ra

    def test_do_lap_lai_khong_day_phoi_sang_vuot_tran(self):
        for phoi, tran in ((100, tu_chinh.TRAN_PHOI), (313, tu_chinh.TRAN_PHOI), (438, 438)):
            with self.subTest(phoi=phoi):
                self.assertLessEqual(max(x[1] for x in self.lap(phoi)), tran)
                self.assertLessEqual(max(v for t, v in self.cam.ghi if t == "exposure_time_absolute"), tran)
                self.cam.ghi.clear()

    def test_bo_cu_dang_lam_cham_camera_thi_keo_ve_tran(self):
        self.assertEqual(self.lap(876, 1)[0][1], tu_chinh.TRAN_PHOI)    # điểm thấp hơn 876 nhưng trả lại đủ nhịp
        self.assertEqual((self.tc.kq["truoc"]["fps"], self.tc.kq["sau"]["fps"]), (11.0, 31.0))

    def test_nhip_tut_thi_khong_chon(self):
        self.con_nhanh = 250                                            # camera tụt nhịp sớm hơn trần tính theo lý thuyết
        self.assertLessEqual(self.lap(200, 3)[-1][1], 250)

    def test_rung_xau_hon_ro_ret_thi_khong_de_xuat(self):
        self.rung = lambda v: 3.1 if v <= 200 else 6.1
        self.assertEqual(self.lap(200, 2)[-1][1], 200)
        m = dict(so_tag=2.0, rung_mm=3.14, fps=31.0, diem=1956.0)
        self.assertIn("độ rung pose tăng 3.1 → 6.1 mm", tu_chinh.nen_de_xuat(m, dict(m, rung_mm=6.08, diem=2039.2))[1])
        self.assertIn("nhịp khung giảm 31 → 11", tu_chinh.nen_de_xuat(m, dict(m, fps=11.0, diem=2039.2))[1])
        self.assertTrue(tu_chinh.nen_de_xuat(m, dict(m, rung_mm=3.9, diem=2039.2))[0])          # tăng nhẹ: nhiễu đo
        self.assertTrue(tu_chinh.nen_de_xuat(m, dict(m, so_tag=3.0, rung_mm=6.08, diem=3000))[0])   # thêm hẳn một tag


class TestNhatKyDo(Nen):
    def dong(self):
        return [d["chu"].split(": ", 1)[1] for d in self.tc.xem()["nhat_ky"]]

    def test_mot_luot_du_dong_va_phep_thu_khong_hon_chi_vao_csv(self):
        k = self.chay()["kq"]
        ds = self.dong()
        self.assertRegex(ds[0], r"^bắt đầu · Chế độ phơi tay, Phơi sáng 313, Gain 32, .*Độ nét 3 · điểm [\d.]+ · 1 tag · margin \d+$")
        self.assertRegex(ds[1], r"^vòng 1 · Phơi sáng 313 → \d+ · điểm [\d.]+ → [\d.]+ · 1 tag · margin \d+$")
        self.assertRegex(ds[-1], r"^xong \d+ s, %d phép thử · điểm .* · đề xuất: Phơi sáng 313 → " % k["so_thu"])
        with open(k["csv"], encoding="utf-8") as fh:
            chon = sum(h["chon"] == "1" and h["vong"] in "12" for h in csv.DictReader(fh))
        self.assertEqual(len(ds), chon + 2)
        so = [d["so"] for d in self.tc.xem()["nhat_ky"]]
        self.assertEqual(so, sorted(set(so)))

    def test_ap_dung_quay_lai_moi_viec_mot_dong(self):
        self.chay()
        n = len(self.dong())
        self.tc.ap_dung()
        self.tc.ap_dung()                                              # bấm lần hai bị từ chối: không ghi thêm
        self.tc.quay_lai()
        ds = self.dong()[n:]
        self.assertEqual(len(ds), 2)
        self.assertRegex(ds[0], r"^đã áp dụng · Phơi sáng 313 → \d+, .* · lưu v4l2_.*_tu_chinh\.json$")
        self.assertRegex(ds[1], r"^đã quay lại bộ cũ · Phơi sáng \d+ → 313, ")

    def test_dung_va_loi(self):
        dem = []

        def khung():
            dem.append(1)
            if len(dem) == 4:
                self.tc.dung()
        self.moi_khung = khung
        self.chay()
        self.assertIn("đã dừng theo yêu cầu", self.dong()[-1])
        self.assertIn("đang dò được: Phơi sáng 313 → ", self.dong()[-1])

        def hong():
            raise RuntimeError("camlive mat")
        self.moi_khung = hong
        self.chay()
        d = self.tc.xem()["nhat_ky"][-1]
        self.assertEqual(d["muc"], "canh")
        self.assertIn("camlive mat", d["chu"])


class TestApDung(Nen):
    def test_ap_dung_luu_file_va_duoc_tu_nap(self):
        k = self.chay()["kq"]
        loi, ten, lech = self.tc.ap_dung()
        self.assertEqual((loi, lech), ("", []))
        self.assertRegex(ten, r"^v4l2_\d{6}_\d{6}_tu_chinh\.json$")
        self.assertEqual({n: self.cam.v[n] for n in k["de_xuat"]}, k["de_xuat"])
        doc = v4l2mon.load_snapshot(self.mon.folder, ten)
        self.assertIn("Tự chỉnh AprilTag: điểm", doc["note"])
        self.assertEqual(v4l2mon.pick_newest_saved(self.mon.folder)[0], ten)
        self.assertIn("đã áp dụng", self.tc.ap_dung()[0])

    def test_quay_lai_sau_ap_dung(self):
        cu = dict(self.cam.v)
        self.chay()
        self.tc.ap_dung()
        self.assertNotEqual(self.cam.v, cu)
        self.assertEqual(self.tc.quay_lai(), ("", []))
        self.assertEqual((self.cam.v, self.tc.xem()["kq"]), (cu, None))
        moi = v4l2mon.pick_newest_saved(self.mon.folder)[1]          # lần khởi động sau nạp bộ cũ, không phải bộ vừa bỏ
        self.assertEqual(moi["controls"]["gain"]["value"], cu["gain"])

    def test_quay_lai_khi_chua_ap_dung_khong_luu_file(self):
        self.chay()
        self.assertEqual(self.tc.quay_lai(), ("", []))
        self.assertFalse(os.path.exists(self.mon.folder))

    def test_ghi_lech_thi_bao_va_khong_luu(self):
        self.chay()
        self.cam.nuot = {"gain"}
        loi, ten, lech = self.tc.ap_dung()
        self.assertIn("LỆCH", loi)
        self.assertEqual((ten, len(lech), os.path.exists(self.mon.folder)), (None, 1, False))
        self.assertIn("gain", self.mon.canh())

    def test_khong_co_de_xuat(self):
        self.assertIn("không có đề xuất", self.tc.ap_dung()[0])
        self.assertIn("không có bộ cũ", self.tc.quay_lai()[0])
        self.assertEqual(self.cam.ghi, [])


class TestTuTuDong(TestApDung):
    """Bộ cũ đang ở phơi sáng TỰ ĐỘNG: chuyển sang tay để dò, trả lại phải về đúng tự động."""
    AE = 3

    def test_chuyen_tay_roi_tra_tu_dong(self):
        k = self.chay()["kq"]
        self.assertEqual((k["bo_cu"]["auto_exposure"], k["de_xuat"]["auto_exposure"]), (3, 1))
        self.assertEqual(self.cam.v["auto_exposure"], 3)
        self.assertEqual(self.cam.v["exposure_time_absolute"], 313)

    def test_dich_vu_chet_giua_chung_thi_lan_sau_tra_bo_cu(self):
        cu = dict(self.cam.v)
        che_do.nho_bo_cu(cu)
        self.cam.v.update(auto_exposure=1, exposure_time_absolute=5000, gain=0)
        self.assertTrue(tu_chinh.tra_bo_do_dang(self.mon))
        self.assertEqual(self.cam.v, cu)
        self.assertFalse(tu_chinh.tra_bo_do_dang(self.mon))


def nap_app():
    """Module app của tagview (tên "app" có thể đã là pi_map trong cùng tiến trình)."""
    m = sys.modules.get("app")
    if m is None or "tagview" in str(getattr(m, "__file__", "")):
        return importlib.import_module("app")
    spec = importlib.util.spec_from_file_location("tagview_app_tc", os.path.join(TV, "app.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def gan_app(t):
    """Gắn camera / bộ dò giả của ca kiểm `t` vào trang tagview; trả lại sau khi kiểm."""
    t.tv = nap_app()
    S = t.tv.S
    cu = {n: getattr(S, n) for n in ("mon", "tc", "v4l2_lock_fn", "odo_fn")}
    t.addCleanup(lambda: vars(S).update(cu))
    S.mon, S.tc, S.odo_fn, S.v4l2_lock_fn = t.mon, t.tc, None, lambda: t.chan


class TestApi8083(Nen):
    def setUp(self):
        super().setUp()
        gan_app(self)
        self.tc.kiem_fn = self.tv._tc_kiem
        self.cli = self.tv.app.test_client()

    def dat(self, cd, **kw):
        return self.cli.post("/api/v4l2/che_do", json=dict(che_do=cd, confirm=True, **kw))

    def test_agent_chan_ghi_thu_cong(self):
        for url, than in (("set", {"name": "gain", "value": 5}), ("apply", {"file": "x", "confirm": True}), ("save", {})):
            r = self.cli.post("/api/v4l2/" + url, json=than)
            self.assertEqual((r.status_code, "Agent tự chỉnh" in r.get_json()["ly_do"]), (409, True), url)
        self.assertEqual(self.cam.ghi, [])
        self.assertEqual(self.dat("thu_cong").status_code, 200)
        self.assertTrue(self.cli.post("/api/v4l2/set", json={"name": "gain", "value": 5}).get_json()["ok"])

    def test_doi_che_do_can_xac_nhan_va_ip(self):
        self.assertEqual(self.cli.post("/api/v4l2/che_do", json={"che_do": "thu_cong"}).status_code, 409)
        self.assertEqual(self.dat("xyz").status_code, 400)
        for url in ("che_do", "tu_chinh/bat", "tu_chinh/ap_dung"):
            r = self.cli.post("/api/v4l2/" + url, json={"che_do": "thu_cong", "confirm": True},
                              environ_base={"REMOTE_ADDR": "192.168.1.9"})
            self.assertEqual(r.status_code, 403, url)
        self.assertEqual(self.cli.post("/api/v4l2/tu_chinh/bat", data="x").status_code, 415)
        self.assertEqual(che_do.dang_dung(), che_do.AGENT)

    def test_doi_che_do_khi_xe_chay_bi_tu_choi(self):
        self.chan = "đang chạy lộ trình"
        for cd in ("thu_cong", "agent"):
            r = self.dat(cd)
            self.assertEqual((r.status_code, r.get_json()["ly_do"]), (409, "đang chạy lộ trình"))
        self.assertEqual(self.cli.post("/api/v4l2/tu_chinh/bat", json={}).status_code, 409)
        self.assertEqual(che_do.dang_dung(), che_do.AGENT)

    def test_doi_che_do_khi_dang_do_bi_tu_choi(self):
        cho, vao = threading.Event(), threading.Event()
        self.moi_khung = lambda: (vao.set(), cho.wait(10))
        self.assertEqual(self.cli.post("/api/v4l2/tu_chinh/bat", json={}).status_code, 200)
        vao.wait(10)
        r = self.dat("thu_cong")
        self.assertEqual((r.status_code, "đang tự chỉnh" in r.get_json()["ly_do"]), (409, True))
        self.assertEqual(self.cli.post("/api/v4l2/tu_chinh/bat", json={}).status_code, 409)
        self.assertEqual(self.cli.post("/api/v4l2/tu_chinh/dung", json={}).status_code, 200)
        cho.set()
        self.tc.luong.join(10)
        self.assertEqual(self.dat("thu_cong").status_code, 200)

    def test_xe_di_chuyen_theo_odo_thi_khong_do(self):
        self.tv.S.odo_fn = lambda: "xe đang di chuyển (ODO)"
        r = self.cli.post("/api/v4l2/tu_chinh/bat", json={})
        self.assertEqual((r.status_code, r.get_json()["ly_do"]), (409, "xe đang di chuyển (ODO)"))

    def test_ca_luot_qua_api(self):
        self.cli.post("/api/v4l2/tu_chinh/bat", json={})
        self.tc.luong.join(20)
        d = self.cli.get("/api/v4l2/che_do").get_json()
        self.assertEqual((d["che_do"], d["tu_chinh"]["trang_thai"]), ("agent", "xong"))
        r = self.cli.post("/api/v4l2/tu_chinh/ap_dung", json={}).get_json()
        self.assertTrue(r["ok"] and r["file"].endswith("_tu_chinh.json"), r)
        self.assertEqual(self.cli.post("/api/v4l2/tu_chinh/quay_lai", json={}).status_code, 200)


@unittest.skipUnless(os.path.isfile(os.path.join(CALIB, "cam_web_server.py")), "không có web hiệu chuẩn")
class TestCong5000(Nen):
    def test_chan_409_ca_hai_duong_ghi(self):
        cu, sys.dont_write_bytecode = sys.dont_write_bytecode, True
        sys.path.append(CALIB)
        try:
            ws = importlib.import_module("cam_web_server")
        finally:
            sys.dont_write_bytecode = cu
        giu = (ws._v4l2_read, v4l2mon._set_ctrl, os.getcwd())
        self.addCleanup(lambda: (setattr(ws, "_v4l2_read", giu[0]), setattr(v4l2mon, "_set_ctrl", giu[1]), os.chdir(giu[2])))
        ws._v4l2_read, v4l2mon._set_ctrl = self.mon.read, self.cam.set
        os.chdir(self.dir)
        with open("v4l2_saved_config.json", "w", encoding="utf-8") as fh:
            json.dump({"gain": 7}, fh)
        cli = ws.app.test_client()
        for url, than in (("set_v4l2", {"control": "gain", "value": 9}), ("load_saved_v4l2", {})):
            r = cli.post("/api/" + url, json=than)
            self.assertEqual((r.status_code, r.get_json()["status"]), (409, "error"), url)
            self.assertIn("Agent tự chỉnh", r.get_json()["message"])
        self.assertEqual(self.cam.ghi, [])
        che_do.dat(che_do.THU_CONG)
        r = cli.post("/api/set_v4l2", json={"control": "gain", "value": 9})
        self.assertEqual((r.status_code, r.get_json()["status"], self.cam.v["gain"]), (200, "success", 9))


DOM = r"""
var __els = {}, __log = [], __tra = {}, __nhip = [];
function El() { this.l = {}; this.innerHTML = ""; this.textContent = ""; this.value = ""; this.hidden = false; this.disabled = false; this.className = ""; }
El.prototype.addEventListener = function (t, f) { this.l[t] = f; };
var document = { getElementById: function (i) { return __els[i] || (__els[i] = new El()); } };
function setInterval(f) { __nhip.push(f); }
function fetch(u, o) { __log.push([u, o && o.body ? JSON.parse(o.body) : null]);
  return Promise.resolve({ json: function () { return Promise.resolve(__tra[u] || {}); } }); }
var __doc = [], panel = { datChiDoc: function (v) { __doc.push(v); }, loadCtrls: function () {}, loadList: function () {} };
"""


@unittest.skipIf(MiniRacer is None, "khong co py_mini_racer – JS CHUA KIEM")
class TestTrangV8(unittest.TestCase):
    def setUp(self):
        self.c = MiniRacer()
        self.c.eval(DOM)
        with open(os.path.join(TV, "static", "v4l2agent.js"), encoding="utf-8") as fh:
            self.c.eval(fh.read())
        self.c.eval("var a = V4L2Agent(panel, function () { return true; });")

    def js(self, s):
        return json.loads(self.c.eval(f"JSON.stringify({s})"))

    def show(self, che_do_, **t):
        self.c.eval("a.show(%s)" % json.dumps({"che_do": che_do_, "su_kien": [],
                                               "tu_chinh": dict({"trang_thai": "nghi", "tien_do": 0, "kq": None}, **t)}))

    def nut(self):
        return {i: not self.js(f"__els['{i}'].disabled || __els['{i}'].hidden") for i in ("tc-bat", "tc-dung", "tc-ap", "tc-lai")}

    KQ = {"truoc": {"diem": 1000, "fps": 31.2}, "sau": {"diem": 1100, "fps": 30}, "doi": [{"name": "gain", "ten": "Gain", "cu": 1, "moi": 2}],
          "tot_hon": True, "da_ap_dung": False, "so_thu": 30, "giay": 90}

    def test_nut_theo_che_do_va_trang_thai(self):
        self.show("thu_cong")
        self.assertEqual((set(self.nut().values()), self.js("__els['v4-tay'].hidden")), ({False}, False))
        self.show("agent")
        self.assertEqual((self.nut(), self.js("__els['v4-tay'].hidden"), self.js("__doc")),
                         ({"tc-bat": True, "tc-dung": False, "tc-ap": False, "tc-lai": False}, True, [False, True]))
        self.show("agent", trang_thai="dang_do", tien_do=40, buoc="vòng 1/2: Gain = 5")
        self.assertEqual(self.nut(), {"tc-bat": False, "tc-dung": True, "tc-ap": False, "tc-lai": False})
        self.assertIn("40 %", self.js("__els['tc-chu'].textContent"))
        self.show("agent", trang_thai="xong", kq=self.KQ)
        self.assertEqual(self.nut(), {"tc-bat": True, "tc-dung": False, "tc-ap": True, "tc-lai": True})
        self.assertIn("<td>Gain</td><td>1</td><td>2</td>", self.js("__els['tc-kq'].innerHTML"))
        self.assertIn("<td>Nhịp khung (khung/s)</td><td>31</td><td>30</td>", self.js("__els['tc-kq'].innerHTML"))
        self.show("agent", trang_thai="xong", kq=dict(self.KQ, tot_hon=False))
        self.assertFalse(self.nut()["tc-ap"])

    def test_nhat_ky_moi_dong_mot_lan_dung_gio(self):
        self.c.eval("var window = globalThis, __nk = []; window.NhatKy = { them: function (m, c, g) { __nk.push([m, c, g]); }, doi: function () {} };")
        d = [{"so": 5, "gio": "10:47:01", "muc": "tin", "chu": "a"}, {"so": 6, "gio": "10:47:02", "muc": "canh", "chu": "b"}]
        self.show("agent", nhat_ky=d[:1])
        self.show("agent", nhat_ky=d)
        self.show("agent", nhat_ky=d)
        self.assertEqual(self.js("__nk"), [["tin", "a", "10:47:01"], ["canh", "b", "10:47:02"]])

    def test_chi_doi_khi_bam_xac_nhan(self):
        self.show("thu_cong")
        self.c.eval("__els['v4-cd-chon'].value = 'agent'; __els['v4-cd-chon'].l.change();")
        self.assertFalse(self.js("__els['v4-cd-ok'].disabled"))
        self.assertFalse([x for x in self.js("__log") if x[1]])
        self.show("thu_cong")                                          # lần hỏi sau không đè lựa chọn chưa xác nhận
        self.assertEqual(self.js("__els['v4-cd-chon'].value"), "agent")
        self.c.eval("__els['v4-cd-ok'].l.click();")
        self.assertEqual([x for x in self.js("__log") if x[1]], [["/api/v4l2/che_do", {"che_do": "agent", "confirm": True}]])


if __name__ == "__main__":
    unittest.main()
