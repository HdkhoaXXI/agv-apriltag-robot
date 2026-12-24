# -*- coding: utf-8 -*-
"""SCAN / TAGOK (2.4.0): xác nhận bản đồ, điều kiện bắt đầu, khoá 409, TAGOK, khởi động lại giữa SCAN, mã quét, fwstore.

Từ 2.4.0 lộ trình dò KHÔNG dùng bảng tag: `xem_truoc` trả ĐỘ PHỦ TƯỜNG (`pi_nav/phu_tuong.py`) thay cho bảng tag,
"du_kien", "chi_tiet" theo ID và "phu" theo tag.

Không chạm phần cứng: trạng thái LIVE nạp bằng dict, lệnh tới xe là máy chủ giả đếm lệnh, bộ ghi là giả.
"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import test_lap_duong as ld            # đặt đường dẫn + hàng rào phần cứng  # noqa: F401
import app as webapp
import quyen_thu
import live_state
import quet_tag
import xuat_phong
import xuat_quet
from lap_duong import tuong_phong as T

KHUNG = T.chu_nhat(T.KHUNG_FW)
TUONG = T.TUONG_MAC_DINH
REPO = Path(__file__).resolve().parent.parent.parent
TAGS = {1: SimpleNamespace(x=1.355, y=0.0), 2: SimpleNamespace(x=-1.51, y=0.0)}
CAM = {"x_m": 0.126, "y_m": 0.0, "yaw_deg": 0.0, "fov_x_deg": 46.6}


def cell(i, j, huong):
    x, y = T.tam_o(i, j)
    return {"i": i, "j": j, "x_mm": x, "y_mm": y, "huong": huong}


def ke_hoach(**kw):
    d = [cell(2, 2, [0, 90]), cell(8, 2, [90]), cell(8, 5, [180]), cell(5, 5, [-90]), cell(2, 2, [])]
    return {"diem": d, "so_vong": 2, "dung_ms": 3000, **kw}


class Ctl:
    khoa = False

    def __init__(self):
        self.lenh, self.hb = [], []
        self.client = self
        self.tra = {"ok": True, "ma_loi": "", "info": "", "da_gui": True}

    def command(self, name, *a):
        self.lenh.append((name,) + a)
        return dict(self.tra)

    def execute(self, name, owner, *a):
        return self.command(name, *a)

    def theo_doi(self, owner):
        self.hb.append(owner)


class Ghi:
    def __init__(self):
        self.dong_ = False

    def tien_do(self):
        return {"n_dong": 0}

    def dong(self):
        self.dong_ = True


class Vong:
    def __init__(self):
        self.bat = self.dung_ = False

    def start(self):
        self.bat = True

    def is_alive(self):
        return self.bat and not self.dung_

    def dung(self):
        self.dung_ = True


def khung_evt(code, **kw):
    return {"kind": "EVT", "code": code, "t_ms": 1, **kw}


class Co(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.addCleanup(self.d.cleanup)
        d = Path(self.d.name)
        self.user, self.data, self.link = d / "maps", d / "data", d / "link"
        for p in (self.user, self.data, self.link):
            p.mkdir()
        self.room_h, self.scan_h = d / "config_room.h", d / "config_scan.h"
        self.state = live_state.LiveState()
        self.ctl = Ctl()
        self.csv = None
        self.dat_nhap = False
        self.ghi, self.vong = Ghi(), Vong()
        self.q = self.moi()
        k, _, _ = xuat_phong.kiem_khung(KHUNG)
        self.ma_k = xuat_phong.ma_khung(k)

    def moi(self):
        return quet_tag.QuetTag(
            self.state, lambda: self.ctl, self.user, self.data, str(self.link),
            lambda: {"file": "p.json", "name": "Phong thu", "khung": KHUNG, "tuong": TUONG},
            lambda: SimpleNamespace(tags=TAGS, extrinsic=None, image_size=(640, 480)),
            header_room=self.room_h, header_scan=self.scan_h, camera_fn=lambda: dict(CAM),
            tao_ghi=lambda csv: (self.ghi, self.vong))

    def xuat_phong_h(self):
        xuat_phong.viet("phong_thu", KHUNG, self.room_h)

    def xac_nhan(self, kh=None):
        self.xuat_phong_h()
        return self.q.xac_nhan(kh or ke_hoach(), False, True, "phong_thu")

    def xe_dung(self, ma_quet, ma_khung=None):
        self.state.apply(khung_evt("ROOM", ten="phong_thu", ma=ma_khung or self.ma_k, x_min_mm=-1510, x_max_mm=1355,
                                   y_min_mm=-1000, y_max_mm=1200, obst_n=0))
        self.state.apply(khung_evt("SCAN_CFG", ma_quet=ma_quet, so_diem=3, so_vong=2))
        self.state.apply({"kind": "STA", "mode": "IDLE", "loc": 1, "path_idx": 0, "path_len": 0, "err_hex": None,
                          "uart_err": 0})


class TestMaQuet(Co):
    def test_on_dinh_va_doi_khi_doi_diem(self):
        a = xuat_quet.ma_quet("5b819dc3", ke_hoach()["diem"])
        self.assertEqual(a, xuat_quet.ma_quet("5b819dc3", ke_hoach()["diem"]))
        self.assertRegex(a, r"^[0-9a-f]{8}$")
        kh = ke_hoach()
        kh["diem"][1]["huong"] = [91]
        self.assertNotEqual(a, xuat_quet.ma_quet("5b819dc3", kh["diem"]))
        kh = ke_hoach()
        kh["diem"][1] = cell(7, 2, [90])
        self.assertNotEqual(a, xuat_quet.ma_quet("5b819dc3", kh["diem"]))
        self.assertNotEqual(a, xuat_quet.ma_quet("00000000", ke_hoach()["diem"]))

    def test_header_ghi_ma_dung(self):
        self.xuat_phong_h()
        r = xuat_quet.viet(ke_hoach(), KHUNG, self.scan_h, "p.json", "t")
        self.assertEqual(xuat_quet.doc_header(self.scan_h), (self.ma_k, r["ma_quet"]))
        s = self.scan_h.read_text()
        self.assertIn("#define SCAN_POINTS_N 5", s)
        self.assertIn("{%d, %d, 2, {0, 90, 0, 0}}" % tuple(T.tam_o(2, 2)), s)

    def test_diem_sai_bi_tu_choi(self):
        kh = ke_hoach()
        kh["diem"][1] = cell(10, 7, [0])               # ô cấm quay tại chỗ
        with self.assertRaises(xuat_quet.LoiQuet):
            xuat_quet.noi_dung(kh, KHUNG)


class TestXacNhan(Co):
    def test_ban_do_chua_luu_bi_tu_choi(self):
        with self.assertRaises(quet_tag.QuetLoi) as c:
            self.q.xem_truoc(ke_hoach(), nhap=True)
        self.assertEqual(c.exception.ma_loi, "CHUA_LUU")
        with self.assertRaises(quet_tag.QuetLoi) as c:
            self.q.xac_nhan(ke_hoach(), True, True, "phong_thu")
        self.assertEqual(c.exception.ma_loi, "CHUA_LUU")
        self.assertFalse(self.scan_h.exists())

    def test_thieu_tick_hoac_sai_ten(self):
        self.xuat_phong_h()
        with self.assertRaises(quet_tag.QuetLoi) as c:
            self.q.xac_nhan(ke_hoach(), False, False, "phong_thu")
        self.assertEqual(c.exception.ma_loi, "CHUA_TICK")
        with self.assertRaises(quet_tag.QuetLoi) as c:
            self.q.xac_nhan(ke_hoach(), False, True, "phong_khac")
        self.assertEqual(c.exception.ma_loi, "SAI_TEN")
        self.assertFalse(self.scan_h.exists())

    def test_chua_xuat_phong(self):
        with self.assertRaises(quet_tag.QuetLoi) as c:
            self.q.xac_nhan(ke_hoach(), False, True, "phong_thu")
        self.assertEqual(c.exception.ma_loi, "CHUA_XUAT_PHONG")

    def test_xac_nhan_ghi_header_va_ban_ghi(self):
        r = self.xac_nhan()
        self.assertTrue(self.scan_h.exists())
        rec = json.loads((self.user / "p.quet").read_text())
        self.assertEqual((rec["ma_khung"], rec["ma_quet"]), (self.ma_k, r["ma_quet"]))
        self.assertTrue(r["ten_ban"].startswith("fm1.9.0-quet-phong_thu_"))
        self.assertEqual([b["tieu_de"] for b in r["buoc"]], ["Build", "Đưa vào kho", "Nạp"])
        self.assertIn("pio run -e new_scan", r["buoc"][0]["lenh"][0])
        self.assertFalse(any(p.suffix == ".json" and p.stem.endswith("quet") for p in self.user.iterdir()))

    def test_ma_quet_khac_tren_xe_doi_ghi_de(self):
        """2.4.3: xe đang chạy bản quét mã khác -> hỏi lại trước khi ghi đè config_scan.h."""
        r = self.xac_nhan()
        self.xe_dung(r["ma_quet"])
        kh = ke_hoach()
        kh["diem"][1]["huong"] = [91]                                        # kế hoạch khác -> mã quét khác
        truoc = self.scan_h.read_text()
        with self.assertRaises(quet_tag.QuetLoi) as c:
            self.q.xac_nhan(kh, False, True, "phong_thu")
        self.assertEqual(c.exception.ma_loi, "GHI_DE")
        self.assertEqual(c.exception.them["ma_xe"], r["ma_quet"])
        self.assertEqual(self.scan_h.read_text(), truoc)                     # chưa ghi gì
        r2 = self.q.xac_nhan(kh, False, True, "phong_thu", ghi_de=True)      # đồng ý -> ghi
        self.assertNotEqual(r2["ma_quet"], r["ma_quet"])
        self.assertNotEqual(self.scan_h.read_text(), truoc)

    def test_ma_quet_trung_tren_xe_khong_hoi_lai(self):
        r = self.xac_nhan()
        self.xe_dung(r["ma_quet"])
        self.assertEqual(self.xac_nhan()["ma_quet"], r["ma_quet"])           # ghi lại y hệt: không hỏi

    def test_lenh_kho_khop_cu_phap_fwstore(self):
        r = self.xac_nhan()
        lenh = r["buoc"][1]["lenh"][0].split(" && ", 1)[1]
        import shlex
        argv = shlex.split(lenh)
        out = subprocess.run([sys.executable, str(REPO / "ESP32_AGV/tools/fwstore.py"), "them", "--help"],
                             capture_output=True, text=True, check=True).stdout
        for co in ("--phong", "--khung", "--ma-khung", "--ma-quet"):
            self.assertIn(co, argv)
            self.assertIn(co, out)


class TestDieuKien(Co):
    def test_khong_khop_ma_thi_chan(self):
        self.xac_nhan()
        ok, ly = self.q.dieu_kien()
        self.assertFalse(ok)
        self.assertTrue(any("ROOM" in x for x in ly) and any("SCAN_CFG" in x for x in ly))
        self.xe_dung("11111111")
        ok, ly = self.q.dieu_kien()
        self.assertFalse(ok)
        self.assertTrue(any("Mã quét trên xe 11111111" in x for x in ly), ly)
        with self.assertRaises(quet_tag.QuetLoi) as c:
            self.q.bat_dau("c1")
        self.assertEqual(c.exception.ma_loi, "DIEU_KIEN")
        self.assertEqual(self.ctl.lenh, [])

    def test_ma_khung_xe_khac(self):
        r = self.xac_nhan()
        self.xe_dung(r["ma_quet"], "deadbeef")
        ok, ly = self.q.dieu_kien()
        self.assertFalse(ok)
        self.assertTrue(any("Mã khung trên xe deadbeef" in x for x in ly))

    def test_khop_het_thi_bat_dau_gui_scan_start(self):
        r = self.xac_nhan()
        self.xe_dung(r["ma_quet"])
        ok, ly = self.q.dieu_kien()
        self.assertTrue(ok, ly)
        res = self.q.bat_dau("c1")
        self.assertTrue(res["ok"])
        self.assertEqual(self.ctl.lenh, [("SCAN", "START")])
        self.assertEqual(self.ctl.hb, ["c1"])
        self.assertTrue(self.vong.bat)
        self.assertTrue(self.q.dang_quet())
        self.assertTrue((self.user / "quet_phien").exists())

    def test_xe_nak_thi_khong_vao_scan(self):
        r = self.xac_nhan()
        self.xe_dung(r["ma_quet"])
        self.ctl.tra = {"ok": False, "ma_loi": "STATE", "info": "x", "da_gui": True}
        with self.assertRaises(quet_tag.QuetLoi):
            self.q.bat_dau("c1")
        self.assertFalse(self.q.dang_quet())
        self.assertIsNone(self.state.tap)

    def test_doi_ban_do_sau_xac_nhan_thi_het_hieu_luc(self):
        r = self.xac_nhan()
        self.xe_dung(r["ma_quet"])
        self.scan_h.write_text(self.scan_h.read_text().replace(r["ma_quet"], "abababab"))
        ok, ly = self.q.dieu_kien()
        self.assertFalse(ok)


class TestTagok(Co):
    def chay(self):
        r = self.xac_nhan()
        self.xe_dung(r["ma_quet"])
        self.q.bat_dau("c1")
        return r

    def test_tagok_gui_scan_stop_va_phan_tich(self):
        self.chay()
        kq = self.q.tagok()
        self.assertEqual(self.ctl.lenh, [("SCAN", "START"), ("SCAN", "STOP")])
        self.assertFalse(self.q.dang_quet())
        self.assertTrue(self.vong.dung_)
        self.assertFalse((self.user / "quet_phien").exists())
        self.assertEqual(kq["n_dong"], 0)
        self.assertIn("nap_lai", kq)
        self.assertEqual(kq["nap_lai"]["lenh"], ["Agvflash --firmware"])      # chưa biết bản trước: không đoán

    def test_phan_tich_chay_o_tien_trinh_rieng(self):
        """2.4.3: phân tích TAGOK chạy bằng `quet_phan_tich.py` ở tiến trình riêng – tiến trình con chết (SEGV)
        thì chỉ lần phân tích hỏng, máy chủ web KHÔNG chết."""
        import subprocess
        goi = {}

        def gia(cmd, **kw):
            goi["cmd"], goi["env"] = cmd, kw.get("env") or {}
            return SimpleNamespace(returncode=-11, stdout="", stderr="")

        csv = self.data / "khaosat_010203_obs.csv"
        csv.write_text("gio,vong\n")
        cu = subprocess.run
        subprocess.run = gia
        self.addCleanup(setattr, subprocess, "run", cu)
        with self.assertRaises(quet_tag.QuetLoi) as c:
            quet_tag.QuetTag(self.state, lambda: self.ctl, self.user, self.data, str(self.link),
                             lambda: {"file": "p.json", "name": "P", "khung": KHUNG, "tuong": TUONG},
                             lambda: SimpleNamespace(tags=TAGS, extrinsic=None, image_size=(640, 480)),
                             header_room=self.room_h, header_scan=self.scan_h,
                             tao_ghi=lambda c2: (self.ghi, self.vong)).phan_tich(str(csv), [8])
        self.assertEqual(c.exception.ma_loi, "PHAN_TICH_LOI")
        self.assertIn("tín hiệu 11", c.exception.info)                      # SEGV của con, web vẫn sống
        self.assertIn(quet_tag.PHAN_TICH_TOOL, " ".join(goi["cmd"]))
        self.assertIn("--da-doi", goi["cmd"])
        self.assertEqual(goi["env"].get("OPENBLAS_NUM_THREADS"), "1")       # một luồng

    def test_tagok_nak_khong_ep(self):
        self.chay()
        self.ctl.tra = {"ok": False, "ma_loi": "TIMEOUT", "info": "", "da_gui": True}
        with self.assertRaises(quet_tag.QuetLoi) as c:
            self.q.tagok()
        self.assertEqual(c.exception.ma_loi, "KHONG_DUNG")
        self.assertTrue(self.q.dang_quet())
        self.q.tagok(force=True)
        self.assertFalse(self.q.dang_quet())

    def test_khoi_dong_lai_giua_scan_khong_tu_chay(self):
        self.chay()
        n = len(self.ctl.lenh)
        q2 = self.moi()                                 # như agv-map restart
        self.assertTrue(q2.dang_quet() and q2.khoi_dong_lai)
        self.assertEqual(len(self.ctl.lenh), n)         # không gửi gì
        self.assertIsNone(q2.ghi)
        self.assertIsNone(q2.vong)
        self.assertIn("DANG_QUET", q2.trang_thai()["pha"])
        kq = q2.tagok()                                 # vẫn phân tích được phần đã ghi
        self.assertTrue(kq["khoi_dong_lai"])


class TestXemTruocSua(Co):
    """Mục "Lộ trình dò tag" (2.4.0): mỗi lần sửa máy chủ kiểm lại luật firmware, mã quét, độ phủ TƯỜNG, gợi ý."""

    def test_chuan_hoa_diem_ve_va_toa_do(self):
        kh = {"diem": [{"i": 5, "j": 2, "huong": [0]}, {"i": 4, "j": 3, "huong": [90]}, {"i": 7, "j": 7, "huong": [9]}],
              "so_vong": 2, "dung_ms": 3000}
        c = self.q.chuan_ke_hoach(kh)
        self.assertEqual((c["diem"][-1]["i"], c["diem"][-1]["j"], c["diem"][-1]["huong"]), (5, 2, []))   # điểm về = điểm đầu
        self.assertEqual((c["diem"][0]["x_mm"], c["diem"][0]["y_mm"]), tuple(T.tam_o(5, 2)))            # x, y suy ra từ ô
        self.assertEqual(self.q.chuan_ke_hoach({"diem": "rac"}), {"diem": "rac"})                       # rác giữ nguyên

    def test_diem_sai_bao_theo_tung_diem(self):
        kh = ke_hoach()
        kh["diem"][1] = cell(10, 7, [0])
        pv = self.q.xem_truoc(kh)
        self.assertEqual(list(pv["loi_diem"]), ["1"])
        self.assertIn("không lập đường được", pv["loi_diem"]["1"][0])
        self.assertTrue(pv["loi"])
        self.assertIsNone(pv["ma_quet"])
        self.assertEqual(pv["goi_y"], [])                                       # kế hoạch sai thì không gợi ý

    def test_ma_quet_doi_theo_diem_va_huong(self):
        a = self.q.xem_truoc(ke_hoach())["ma_quet"]
        kh = ke_hoach()
        kh["diem"][0]["huong"].append(135)
        b = self.q.xem_truoc(kh)["ma_quet"]
        kh = ke_hoach()
        kh["diem"][1], kh["diem"][2] = kh["diem"][2], kh["diem"][1]          # đổi thứ tự điểm
        c = self.q.xem_truoc(kh)["ma_quet"]
        self.assertEqual(len({a, b, c}), 3)
        self.assertEqual(a, self.q.xem_truoc(ke_hoach())["ma_quet"])

    def test_camera_va_chi_tiet_theo_doan_tuong(self):
        pv = self.q.xem_truoc(ke_hoach())
        self.assertEqual(pv["camera"]["fov_x_deg"], 46.6)
        self.assertEqual((pv["camera"]["d_min_mm"], pv["camera"]["d_max_mm"]), (500.0, 2500.0))
        self.assertEqual(pv["camera"]["x_mm"], 126.0)
        self.assertEqual(sorted(pv["chi_tiet"][0]), ["0", "90"])                 # mỗi hướng -> danh sách đoạn tường
        self.assertTrue(all(isinstance(k, int) for k in pv["chi_tiet"][0]["0"]))
        self.assertEqual(pv["chi_tiet"][-1], {})                                # điểm về không có hướng

    def test_khong_dung_bang_tag(self):
        """Chế độ dò: không trả bảng tag / độ phủ theo ID (người dùng yêu cầu 2026-12-19)."""
        pv = self.q.xem_truoc(ke_hoach())
        for k in ("tags", "du_kien", "phu"):
            self.assertNotIn(k, pv)
        self.assertEqual(json.dumps(pv, ensure_ascii=False).count("\"ID"), 0)

    def test_phu_tuong_va_goi_y(self):
        pv = self.q.xem_truoc(ke_hoach())
        p = pv["phu_tuong"]
        self.assertGreater(len(pv["doan"]), 10)
        self.assertEqual(len(pv["tuong"]), len(TUONG))
        self.assertEqual(p["n_xanh"] + p["n_vang"] + p["n_do"], len(pv["doan"]))
        self.assertTrue(0 <= p["phan_tram"] <= 100)
        self.assertTrue(all(d["mau"] == ("xanh" if d["n"] >= 2 else "vang" if d["n"] else "do") for d in pv["doan"]))
        if p["n_do"] or p["n_vang"]:                                            # còn thiếu -> có gợi ý ô + hướng
            self.assertTrue(all(set(g) == {"i", "j", "huong", "n_moi"} for g in pv["goi_y"]))

    def test_de_xuat_tu_sinh_mau_bon_goc_du_360(self):
        """`xem_truoc()` không kèm kế hoạch -> máy chủ tự sinh MẪU 4 GÓC (2.4.1), tổng góc quét 360°."""
        pv = self.q.xem_truoc()
        self.assertEqual(pv["loi"], [])
        ds = pv["ke_hoach"]["diem"]
        self.assertEqual(len(ds), 6)
        g = (ds[0]["i"], ds[0]["j"])
        self.assertEqual([(p["i"] - g[0], p["j"] - g[1]) for p in ds[1:-1]], [(1, 1), (-1, 1), (-1, -1), (1, -1)])
        self.assertEqual(pv["o_canh"], 1)
        self.assertEqual(pv["goc_quet"], {"tong_deg": 360.0, "ho": []})
        self.assertIsNotNone(pv["phu_tuong"])                                   # độ phủ tường vẫn tính

    def test_canh_nua_vuong_va_cung_thieu(self):
        pv = self.q.xem_truoc(o_canh=2)
        ds = pv["ke_hoach"]["diem"]
        g = (ds[0]["i"], ds[0]["j"])
        self.assertEqual(pv["o_canh"], 2)
        self.assertEqual([(p["i"] - g[0], p["j"] - g[1]) for p in ds[1:-1]], [(2, 2), (-2, 2), (-2, -2), (2, -2)])
        sua = {"diem": [dict(p, huong=[] if k == 3 else p["huong"]) for k, p in enumerate(ds)],
               "so_vong": 2, "dung_ms": 3000}
        pv2 = self.q.xem_truoc(sua)                                             # bỏ một cung -> báo hở
        self.assertLess(pv2["goc_quet"]["tong_deg"], 360.0)
        self.assertEqual(len(pv2["goc_quet"]["ho"]), 1)

    def test_thieu_hieu_chuan_camera_van_kiem_duoc_luat(self):
        self.q._camera = None
        pv = self.q.xem_truoc(ke_hoach())
        self.assertIsNone(pv["camera"])
        self.assertIsNone(pv["phu_tuong"])
        self.assertEqual(pv["loi"], [])
        self.assertTrue(any("hiệu chuẩn camera" in c for c in pv["canh_bao"]))
        with self.assertRaises(quet_tag.QuetLoi) as c:
            self.q.xem_truoc()                                                  # không sinh được đề xuất
        self.assertEqual(c.exception.ma_loi, "KHONG_SINH")


class TestKhoaHttp(Co):
    def setUp(self):
        super().setUp()
        cu = webapp.QUET
        webapp.QUET = self.q
        self.addCleanup(setattr, webapp, "QUET", cu)
        self.cl = quyen_thu.may()

    def post(self, url, **kw):
        return self.cl.post(url, json=kw, environ_base={"REMOTE_ADDR": "127.0.0.1"})

    def test_409_khi_dang_scan_nhung_pause_stop_van_qua(self):
        r = self.xac_nhan()
        self.xe_dung(r["ma_quet"])
        self.q.bat_dau("c1")
        for url in ("/api/ctl/goto", "/api/ctl/pose", "/api/ctl/route", "/api/ctl/tiep", "/api/ctl/cho_moc",
                    "/api/v4l2/set", "/api/phong/xuat", "/api/tag/sua", "/api/ban_do/luu"):
            res = self.post(url)
            self.assertEqual(res.status_code, 409, url)
            self.assertEqual(res.get_json()["info"], "Đang SCAN", url)
        for url in ("/api/ctl/pause", "/api/ctl/stop", "/api/ctl/heartbeat"):
            self.assertNotEqual(self.post(url).status_code, 409, url)
        self.assertEqual(self.cl.get("/api/quet", environ_base={"REMOTE_ADDR": "127.0.0.1"}).status_code, 200)

    def test_che_do_quet_khoa_muc_khac_nhung_stop_van_qua(self):
        """2.4.2: bấm SCAN -> chế độ quét (máy chủ giữ); chỉ /api/quet/* + STOP + nhịp sống đi qua."""
        self.assertFalse(self.cl.get("/api/quet", environ_base={"REMOTE_ADDR": "127.0.0.1"}).get_json()["che_do_quet"])
        j = self.post("/api/quet/che_do", bat=True).get_json()
        self.assertTrue(j["ok"] and j["che_do_quet"])
        for url in ("/api/ctl/goto", "/api/ctl/pose", "/api/ctl/route", "/api/ctl/tiep", "/api/ctl/cho_moc",
                    "/api/ctl/pause", "/api/v4l2/set", "/api/phong/xuat", "/api/tag/sua", "/api/ban_do/luu"):
            res = self.post(url)
            self.assertEqual(res.status_code, 409, url)
            self.assertIn("chế độ quét", res.get_json()["info"], url)
        for url in ("/api/ctl/stop", "/api/ctl/unlock", "/api/ctl/heartbeat", "/api/quet/xem_truoc"):
            self.assertNotEqual(self.post(url).status_code, 409, url)
        self.assertEqual(self.cl.get("/api/quet", environ_base={"REMOTE_ADDR": "127.0.0.1"}).status_code, 200)

    def test_che_do_quet_stop_do_mo_duoc_khoa_web(self):
        """2.4.3: nút Mở khoá (/api/ctl/unlock) phải đi qua được hàng rào chế độ quét – nếu không thì
        điều kiện "Web đang khoá lệnh chạy" không bao giờ gỡ được và nút "Xác nhận SCAN" không bao giờ hiện."""
        self.ctl.khoa = True
        self.addCleanup(setattr, self.ctl, "khoa", False)
        self.post("/api/quet/che_do", bat=True)
        self.xe_dung(self.xac_nhan()["ma_quet"])
        self.assertIn("Web đang khoá lệnh chạy", " ".join(self.q.dieu_kien()[1]))
        r = self.post("/api/ctl/unlock")                     # không bị hàng rào chế độ quét chặn
        self.assertNotEqual(r.status_code, 409)
        self.assertNotEqual((r.get_json() or {}).get("ma_loi"), "CHE_DO_QUET")
        self.ctl.khoa = False                                # máy chủ thật mở khoá ở đây
        self.assertNotIn("Web đang khoá lệnh chạy", " ".join(self.q.dieu_kien()[1]))

    def test_thoat_che_do_quet_mo_lai_moi_thu(self):
        self.post("/api/quet/che_do", bat=True)
        j = self.post("/api/quet/che_do", bat=False).get_json()
        self.assertTrue(j["ok"])
        self.assertFalse(j["che_do_quet"])
        self.assertNotEqual(self.post("/api/ctl/pose").status_code, 409)

    def test_che_do_quet_giu_qua_tai_lai_trang_va_khoi_dong_lai(self):
        self.post("/api/quet/che_do", bat=True)
        moi = self.moi()                                                  # máy chủ khởi động lại từ cùng thư mục
        self.assertTrue(moi.che_do_quet())
        self.assertTrue(moi.trang_thai()["che_do_quet"])

    def test_dang_scan_khong_thoat_duoc_che_do(self):
        r = self.xac_nhan()
        self.xe_dung(r["ma_quet"])
        self.q.bat_dau("c1")
        res = self.post("/api/quet/che_do", bat=False)
        self.assertEqual(res.status_code, 409)
        self.assertEqual(res.get_json()["ma_loi"], "DANG_SCAN")
        self.assertTrue(self.q.che_do_quet())

    def test_tagok_ra_khoi_che_do_quet(self):
        self.post("/api/quet/che_do", bat=True)
        r = self.xac_nhan()
        self.xe_dung(r["ma_quet"])
        self.q.bat_dau("c1")
        self.q.tagok()
        self.assertFalse(self.q.che_do_quet())
        self.assertNotEqual(self.post("/api/ctl/pose").status_code, 409)

    def test_het_scan_het_khoa(self):
        r = self.xac_nhan()
        self.xe_dung(r["ma_quet"])
        self.q.bat_dau("c1")
        self.q.tagok()
        self.assertNotEqual(self.post("/api/ctl/pose").status_code, 409)

    def test_firmware_quet_tren_xe_chan_lo_trinh(self):
        self.xe_dung("11111111")
        res = self.post("/api/ctl/goto")
        self.assertEqual(res.status_code, 409)
        self.assertEqual(res.get_json()["ma_loi"], "FW_QUET")
        self.assertIn("nap_lai", res.get_json())

    def test_xem_truoc_ban_do_chua_luu_tra_ly_do_chu(self):
        res = self.post("/api/quet/xem_truoc", nhap=True)
        j = res.get_json()
        self.assertEqual((res.status_code, j["ok"], j["ma_loi"]), (409, False, "CHUA_LUU"))
        self.assertIn("CHƯA LƯU", j["info"])

    def test_chua_xac_nhan_thi_trang_thai_cho_mo_hop(self):
        j = self.cl.get("/api/quet", environ_base={"REMOTE_ADDR": "127.0.0.1"}).get_json()
        self.assertFalse(j["da_xac_nhan"])
        self.assertEqual(j["buoc"], [])
        self.assertTrue(j["dieu_kien"]["ly_do"])             # có lý do bằng chữ cho nút "Xác nhận SCAN"

    def test_trang_co_hop_xac_nhan_va_dong_trang_thai(self):
        html = (Path(__file__).resolve().parent.parent / "templates" / "index.html").read_text(encoding="utf-8")
        for i in ("quet-st", "quet-than", "ctl-scan", "hoi-hop", "quet-che-do", "quet-thoat"):
            self.assertIn('id="%s"' % i, html)

    def test_ngoai_ip_bi_403(self):
        res = self.cl.post("/api/quet/bat_dau", json={}, environ_base={"REMOTE_ADDR": "8.8.8.8"})
        self.assertEqual(res.status_code, 403)


class TestFwstore(unittest.TestCase):
    def test_ma_quet_vao_fm_json(self):
        sys.path.insert(0, str(REPO / "ESP32_AGV/tools"))
        import fwstore
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        kho = Path(d.name)
        bd = kho / "build"
        bd.mkdir()
        for n in ("firmware.bin", "bootloader.bin", "partitions.bin"):
            (bd / n).write_bytes(b"x" * 64)
        (bd / "firmware.elf").write_bytes(b"x")
        r = subprocess.run([sys.executable, str(REPO / "ESP32_AGV/tools/fwstore.py"), "them", "--help"],
                           capture_output=True, text=True)
        self.assertIn("--ma-quet", r.stdout)
        self.assertIn("ma_quet", fwstore.them.__code__.co_varnames)


if __name__ == "__main__":
    unittest.main()
