# -*- coding: utf-8 -*-
"""Bản 1.6.0 – XUẤT CẤU HÌNH PHÒNG: sinh config_room.h, mã khung, khung $EVT,ROOM, khoá chạy thật.

Không chạm phần cứng: chỉ ghi header vào thư mục tạm, lớp đọc / ghi ESP đều là giả lập của test_phong.
"""
import json
import os
import re
import shlex
import shutil
import subprocess
import tempfile
import unittest
import unittest.mock
from pathlib import Path

import test_lap_duong as ld            # đặt đường dẫn + hàng rào phần cứng  # noqa: F401
import app as webapp
import ctl_lotrinh
import esp_ctl
import esp_frames
import huong_dan_nap as H
import live_state
import xuat_phong as X
from lap_duong import tuong_phong as T

FW = T.chu_nhat(T.KHUNG_FW)
CHU_L = [[-1510, -1000], [1355, -1000], [1355, 200], [105, 200], [105, 1200], [-1510, 1200]]
# Hằng số bản đồ của fm1.5.2 (ESP32_AGV/include/config.h trước khi có phòng nạp kèm)
FM152 = {"x_min_mm": -1510, "x_max_mm": 1355, "y_min_mm": -1000, "y_max_mm": 1200}
CONFIG_H = Path(__file__).resolve().parent.parent.parent / "ESP32_AGV" / "include" / "config.h"


def _khung(than):
    """Một dòng `$...*CS` hợp lệ (XOR các byte giữa `$` và `*`)."""
    cs = 0
    for c in than.encode("ascii"):
        cs ^= c
    return "$%s*%02X" % (than, cs)


def _so(noi, ten):
    """Số của `#define TEN (-123)` / `#define TEN 123` / `constexpr int TEN = 123;`."""
    for re_ in (r"#define %s \((-?\d+)\)" % ten, r"#define %s (-?\d+)" % ten,
                r"constexpr \w+ %s = (-?\d+);" % ten):
        m = re.search(re_, noi)
        if m:
            return int(m.group(1))
    return None


class TestTen(unittest.TestCase):
    def test_slug_bo_dau(self):
        self.assertEqual(X.slug("Phòng Lab 301"), "phong_lab_301")
        self.assertEqual(X.slug("Đường B2"), "duong_b2")
        self.assertEqual(X.slug("   "), "phong")
        self.assertEqual(X.slug("a" * 40), "a" * 24)

    def test_ten_sai_bi_tu_choi(self):
        for t in ("", "Lab", "phòng", "-lab", "a" * 25, "lab 1"):
            with self.assertRaises(X.LoiPhong):
                X.kiem_ten(t)


class TestMaKhung(unittest.TestCase):
    def test_ma_8_hex_va_on_dinh(self):
        ma = X.ma_khung(FW)
        self.assertRegex(ma, r"^[0-9a-f]{8}$")
        self.assertEqual(ma, X.ma_khung(T.KHUNG_FW))        # chữ nhật dict cho CÙNG mã
        self.assertEqual(ma, X.ma_khung(list(reversed(FW))))  # dạng chuẩn hoá -> cùng mã

    def test_ma_doi_theo_hinh_khong_doi_theo_ten(self):
        self.assertNotEqual(X.ma_khung(FW), X.ma_khung(CHU_L))
        self.assertEqual(X.noi_dung("macdinh", FW).count(X.ma_khung(FW)), 1)
        self.assertEqual(X.ma_khung(FW), X.ma_khung(FW))     # tên không nằm trong mã


class TestHeader(unittest.TestCase):
    def test_phong_macdinh_trung_hang_so_fm152(self):
        """Điều kiện người dùng: fm1.6.0-macdinh phải sinh hằng số bản đồ TRÙNG config.h của fm1.5.2."""
        noi = X.noi_dung("macdinh", FW)
        self.assertEqual({k: _so(noi, "ROOM_" + k.upper().replace("_MM", "_MM"))
                          for k in ("x_min_mm", "x_max_mm", "y_min_mm", "y_max_mm")}, FM152)
        self.assertEqual(_so(noi, "ROOM_OBST_N"), 0)
        self.assertIn('#define ROOM_NAME "macdinh"', noi)
        # và đúng là số đang nằm trong config.h (11 x 8 ô 250 mm, lề 200, khoảng quay 350)
        c = CONFIG_H.read_text(encoding="utf-8")
        self.assertEqual([_so(c, n) for n in ("GRID_CELL_MM", "MAP_MARGIN_MM", "MAP_TURN_CLEAR_MM")],
                         [250, 200, 350])
        self.assertEqual((FM152["x_max_mm"] - FM152["x_min_mm"]) // 250, 11)
        self.assertEqual((FM152["y_max_mm"] - FM152["y_min_mm"]) // 250, 8)
        self.assertEqual(len(T.o_lap(FW)), 54)

    def test_hinh_khong_chay_cua_chu_l(self):
        noi = X.noi_dung("chul", CHU_L)
        self.assertIn("#define ROOM_OBST_LIST", noi)
        self.assertIn("{105, 200, 1355, 1200}", noi)
        self.assertEqual(_so(noi, "ROOM_OBST_N"), 1)

    def test_viet_file_ascii(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "config_room.h"
            res = X.viet("lab301", CHU_L, p)
            self.assertEqual(res["so_hinh"], 1)
            self.assertEqual(res["so_o"], 34)
            noi = p.read_text(encoding="ascii")
            self.assertIn('#define ROOM_NAME "lab301"', noi)
            self.assertNotIn(".h.tmp", [x.suffix for x in Path(d).iterdir()])

    def test_khung_sai_khong_xuat_duoc(self):
        with self.assertRaises(X.LoiPhong):
            X.noi_dung("lab", [[-1510, -1000], [1355, -900], [1355, 1200], [-1510, 1200]])


class TestKhungRoom(unittest.TestCase):
    def test_tach_khung_evt_room(self):
        fr = esp_frames.parse_line(_khung("EVT,1234,ROOM,macdinh,a933186b,-1510,1355,-1000,1200,0"))
        self.assertEqual((fr["code"], fr["ten"], fr["ma"]), ("ROOM", "macdinh", "a933186b"))
        self.assertEqual((fr["x_min_mm"], fr["x_max_mm"], fr["y_min_mm"], fr["y_max_mm"]),
                         (-1510, 1355, -1000, 1200))
        self.assertEqual(fr["obst_n"], 0)
        self.assertFalse(fr["bad"])

    def test_room_khong_vao_danh_sach_su_kien(self):
        st = live_state.LiveState()
        st.reset_all()
        st.apply({"kind": "EVT", "t_ms": 1, "code": "ROOM", "ten": "macdinh", "ma": "a933186b",
                  "x_min_mm": -1510, "x_max_mm": 1355, "y_min_mm": -1000, "y_max_mm": 1200, "obst_n": 0})
        self.assertEqual(st.snapshot()["events"], [])
        self.assertEqual(st.room_now()["ten"], "macdinh")
        self.assertEqual(st.snapshot()["room"]["ma"], "a933186b")

    def test_doi_phong_giua_chung_la_su_kien_do(self):
        st = live_state.LiveState()
        st.reset_all()
        for ma in ("a933186b", "a933186b", "deadbeef"):
            st.apply({"kind": "EVT", "t_ms": 1, "code": "ROOM", "ten": "lab", "ma": ma,
                      "x_min_mm": -1510, "x_max_mm": 1355, "y_min_mm": -1000, "y_max_mm": 1200,
                      "obst_n": 0})
        ev = st.snapshot()["events"]
        self.assertEqual(len(ev), 1)
        self.assertTrue(ev[0]["bad"] and "deadbeef" in ev[0]["text"])


class TestLechChiSoO(unittest.TestCase):
    """Firmware đếm ô từ mép khung của CHÍNH phòng đang nạp; pi_map đếm từ gốc lưới cố định."""

    LECH = T.chu_nhat({"x_min_mm": -1260, "x_max_mm": 1105, "y_min_mm": -750, "y_max_mm": 1200})

    def test_lech_o(self):
        self.assertEqual(T.lech_o(FW), (0, 0))
        self.assertEqual(T.lech_o(self.LECH), (1, 1))

    def _st(self, room=None):
        st = live_state.LiveState()
        st.reset_all()
        if room:
            st.apply(dict(room, kind="EVT", t_ms=1, code="ROOM", ten="lab", ma="x", obst_n=0))
        st.apply({"kind": "EVT", "t_ms": 2, "code": "NODE", "idx": 0, "i": 3, "j": 2, "err_mm": 5})
        return st.snapshot()["nodes"][0]

    def test_node_duoc_bu_theo_phong(self):
        b = T.bao(self.LECH)
        n = self._st({"x_min_mm": b["x_min_mm"], "x_max_mm": b["x_max_mm"],
                      "y_min_mm": b["y_min_mm"], "y_max_mm": b["y_max_mm"]})
        self.assertEqual((n["i"], n["j"]), (4, 3))

    def test_khong_co_room_thi_khong_bu(self):
        self.assertEqual((self._st()["i"], self._st()["j"]), (3, 2))

    def test_mep_le_thi_khong_bu(self):
        n = self._st({"x_min_mm": -1400, "x_max_mm": 1105, "y_min_mm": -750, "y_max_mm": 1200})
        self.assertEqual((n["i"], n["j"]), (3, 2))

    def test_tam_o_pi_trung_tam_o_firmware(self):
        """Mép phòng lệch TRÒN ô -> tập tâm ô theo mm của hai bên trùng nhau (GOTO gửi mm)."""
        b = T.bao(self.LECH)
        di, dj = T.lech_o(self.LECH)
        for i, j in sorted(T.o_lap(self.LECH))[:8]:
            fw = (b["x_min_mm"] + T.O_MM * (i - di) + T.O_MM // 2,
                  b["y_min_mm"] + T.O_MM * (j - dj) + T.O_MM // 2)
            self.assertEqual(T.tam_o(i, j), fw)


class TestKhoaChayThat(unittest.TestCase):
    """Mã khung trong xe khác bản đồ -> CHỈ MÔ PHỎNG; pi_map không gửi gì xuống ESP."""

    class _St:
        def __init__(self, room=None):
            self._room = room

        def room_now(self):
            return self._room

    def _lo(self, room, khung):
        lo = ctl_lotrinh.LoTrinh(None, self._St(room), lambda i, j: (0, 0))
        lo.attach_area(lambda: khung)
        return lo

    def test_khong_nghe_room_thi_giu_luat_khung(self):
        self.assertEqual(self._lo(None, FW).chi_mo_phong(), "")
        self.assertEqual(self._lo(None, CHU_L).chi_mo_phong(), ctl_lotrinh.CHI_MO_PHONG)

    def test_ma_khop_thi_chay_that_duoc_du_khung_khac_firmware(self):
        r = {"ten": "chul", "ma": X.ma_khung(CHU_L), "age_s": 1.0}
        self.assertEqual(self._lo(r, CHU_L).chi_mo_phong(), "")

    def test_ma_lech_thi_chi_mo_phong(self):
        r = {"ten": "chul", "ma": X.ma_khung(CHU_L), "age_s": 1.0}
        self.assertEqual(self._lo(r, FW).chi_mo_phong(), ctl_lotrinh.CHI_KHAC_PHONG)

    def test_boot_va_mat_lien_ket_thi_quen_phong(self):
        for quen in (lambda st: st.apply(esp_frames.parse_line(_khung("BOOT,82,1.7.0,NEW,15,1,MAP"))),
                     lambda st: st.clear_room()):
            st = live_state.LiveState()
            st.apply(esp_frames.parse_line(_khung("EVT,9,ROOM,chul,abc,0,1,0,1,0")))
            quen(st)
            self.assertIsNone(st.room_now())
            self.assertEqual(st.room_ma(), ("abc", 1))
            st.apply(esp_frames.parse_line(_khung("EVT,19,ROOM,chul,abc,0,1,0,1,0")))
            self.assertEqual(st.room_ma(), ("abc", 1))      # cùng mã: không đòi xác nhận lại


def _vuong(x0, y0, x1, y1):
    return {"type": "rect", "points": [[x0, y0], [x1, y1]], "width_mm": 10}


class TestHeaderNhieuHinh(unittest.TestCase):
    """Phòng có từ 2 hình cấm (từ đa giác tường) phải biên dịch được, ô lập đường trùng firmware."""

    # hai bậc khuyết ở mép phải -> 2 hình cấm
    BAC = [[-1510, -1000], [1355 + 1000, -1000], [2355, 200], [1855, 200], [1855, 700], [1355, 700],
           [1355, 1200], [-1510, 1200]]

    @unittest.skipIf(shutil.which("g++") is None, "khong co g++ - CHUA SO voi grid.h")
    def test_bien_dich_va_o_lap_trung_firmware(self):
        hinh = T.hinh_cam(self.BAC)
        self.assertGreaterEqual(len(hinh), 2)
        with tempfile.TemporaryDirectory() as d:
            for f in ("config.h", "grid.h", "map_bounds.h"):
                shutil.copy(CONFIG_H.parent / f, d)
            X.viet("bac", self.BAC, Path(d) / "config_room.h")
            src, exe = os.path.join(d, "o.cpp"), os.path.join(d, "o")
            Path(src).write_text('#include <cstdio>\n#include "grid.h"\nint main() {\n'
                                 '  for (int i = 0; i < MAX_GRID; i++) for (int j = 0; j < MAX_GRID; j++)\n'
                                 '    if (gridPlanOk(i, j)) printf("%d %d\\n", i, j);\n}\n')
            subprocess.run(["g++", "-std=c++17", "-I", d, src, "-o", exe], check=True)
            ra = subprocess.run([exe], check=True, capture_output=True, text=True).stdout.split()
        lech = T.lech_o(self.BAC)
        self.assertEqual({(int(i) + lech[0], int(j) + lech[1]) for i, j in zip(ra[::2], ra[1::2])},
                         set(T.o_lap(self.BAC)))


class TestVatCanChiPiNe(unittest.TestCase):
    """Vật cản vẽ tay KHÔNG vào firmware: mã khung và config_room.h không đổi; Pi vẫn né."""

    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.addCleanup(self.d.cleanup)
        cu = webapp.map_store.USER_DIR                      # không đọc ~/agv_maps thật
        webapp.map_store.USER_DIR = Path(self.d.name) / "maps"
        self.addCleanup(setattr, webapp.map_store, "USER_DIR", cu)
        webapp.PHONG_FILE = str(Path(self.d.name) / "config_room.h")
        self.addCleanup(setattr, webapp, "PHONG_FILE", None)
        self.cl = webapp.app.test_client()

    def _xuat(self):
        j = self.cl.post("/api/phong/xuat", json={"ten": "lab"}).get_json()
        self.assertTrue(j["ok"], j)
        noi = Path(j["duong"]).read_text(encoding="ascii")
        return j["ma"], j["so_hinh"], re.sub(r"sinh luc .*", "", noi)

    def test_them_vat_can_ma_va_header_khong_doi(self):
        truoc = self._xuat()
        ma_web = webapp.phong_info(webapp.khung_dung())["ma"]
        vat = [_vuong(600, 600, 650, 650)]
        with unittest.mock.patch.object(webapp, "hinh_chan", lambda ban_do: vat):
            self.assertEqual(self._xuat(), truoc)
            self.assertEqual(webapp.phong_info(webapp.khung_dung())["ma"], ma_web)

    def test_pi_van_ne(self):
        o = ld.L.o_cua(625, 625)
        bd = ld.L.BanDoChan([_vuong(600, 600, 650, 650)], khung=FW)
        self.assertIn(o, bd.o)
        self.assertNotIn(o, ld.L.BanDoChan([], khung=FW).o)
        self.assertIsNone(ld.L.ke_hoach(bd, 115, 125, o)[0])


class TestGenDefaultDocPhong(unittest.TestCase):
    def test_doc_lai_dung_danh_sach_vua_xuat(self):
        import gen_default
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "config_room.h"
            X.viet("lab", CHU_L, p)
            self.assertEqual(gen_default._vat_phong(p), [list(X._so(r)) for r in T.hinh_cam(CHU_L)])
            X.viet("lab", FW, p)
            self.assertEqual(gen_default._vat_phong(p), [])


class TestPoseTheoPhong(unittest.TestCase):
    def test_gioi_han_nhu_cu_va_noi_theo_phong_lon(self):
        esp = esp_ctl
        self.addCleanup(esp.set_room)
        esp.set_room()
        self.assertIsNone(esp.pose_line(2001, 0, 0))
        self.assertIsNotNone(esp.pose_line(2000, -2000, 0))
        esp.set_room({"x_min_mm": -1510, "x_max_mm": 8490, "y_min_mm": -1000, "y_max_mm": 1200})
        self.assertIsNotNone(esp.pose_line(8490, 2000, 0))
        self.assertIsNone(esp.pose_line(8491, 0, 0))
        self.assertIsNone(esp.pose_line(0, 2001, 0))


class TestApi(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.addCleanup(self.d.cleanup)
        cu = webapp.map_store.USER_DIR                      # không đọc ~/agv_maps thật
        webapp.map_store.USER_DIR = Path(self.d.name) / "maps"
        self.addCleanup(setattr, webapp.map_store, "USER_DIR", cu)
        webapp.PHONG_FILE = str(Path(self.d.name) / "config_room.h")
        self.addCleanup(setattr, webapp, "PHONG_FILE", None)
        webapp.KHO_FW = str(Path(self.d.name) / "kho")
        self.addCleanup(setattr, webapp, "KHO_FW", None)
        self.cl = webapp.app.test_client()

    def test_ban_do_ten_co_dau_xuat_duoc_header_ascii(self):
        tep = "phòng_thử_mặc_định_sao.json"
        cu = webapp.map_store.dang_dung()
        with unittest.mock.patch.object(webapp.map_store, "dang_dung", lambda: dict(cu, file=tep, name="Phòng ò")):
            j = self.cl.post("/api/phong/xuat", json={}).get_json()
        self.assertTrue(j["ok"], j)
        noi = Path(j["duong"]).read_bytes().decode("ascii")          # byte ngoài ASCII -> lỗi ở đây
        self.assertIn("ban do phong_thu_mac_dinh_sao.json |", noi)
        self.assertEqual(j["ten"], "phong_thu_mac_dinh_sao")           # không kèm đuôi .json

    def test_phan_dau_ban_do_sao(self):
        """Hình của bản đồ (sao): khung 11 × 16 ô, 4 hình cấm."""
        khung = [[240, -2250], [1240, -2250], [1240, 1200], [-510, 1200], [-510, 1750], [-1510, 1750],
                 [-1510, -1000], [240, -1000]]
        cu = webapp.map_store.dang_dung()
        sao = dict(cu, file="phòng_thử_mặc_định_sao.json", name="Phòng thử mặc định (sao)", khung=khung)
        with unittest.mock.patch.object(webapp.map_store, "dang_dung", lambda: sao), \
                unittest.mock.patch.object(webapp, "khung_dung", lambda: khung):
            hd = self.cl.post("/api/phong/xuat", json={}).get_json()["huong_dan"]
        ma, fw = X.ma_khung(khung), H.fwstore.doc_fw_version()
        self.assertEqual(ma, "f88713d7")
        self.assertEqual(hd["tieu_de"], "Đã xuất cấu hình phòng")
        self.assertEqual([d["chu"] + d["ma"] for d in hd["dau"]], [
            "Nguồn: bản đồ đã lưu «Phòng thử mặc định (sao)»",
            "Tệp: ESP32_AGV/include/config_room.h",
            "Phòng: phong_thu_mac_dinh_sao · mã khung %s" % ma,
            "Khung chạy: x [−1510; 1240] mm, y [−2250; 1750] mm (11 × 16 ô; 70 ô lập đường); 4 hình cấm",
            "Bản firmware cần tạo: fm%s-phong_thu_mac_dinh_sao_%s" % (fw, ma[:4]),
            "Firmware trên xe chưa thay đổi. Cấu hình chỉ có hiệu lực sau khi build và nạp; web không tự thực hiện"
            " hai bước này.",
            "Điều kiện nạp: xe ở trạng thái IDLE, kê bánh, không cắm cáp USB."])
        self.assertEqual(hd["dau"][1]["ma"], "ESP32_AGV/include/config_room.h")

    def test_khong_dau_thay_ky_tu_la(self):
        self.assertEqual(X.khong_dau("Đường ò 図\n\\.json"), "Duong o ___.json")

    def test_loi_khi_ghi_khong_de_tmp_giu_header_cu(self):
        p = Path(webapp.PHONG_FILE)
        p.write_text("ban cu\n", encoding="ascii")
        for loi, ma in ((OSError("dia day"), "LOI_DIA"),
                        (UnicodeEncodeError("ascii", "ò", 0, 1, "ordinal not in range(128)"), "LOI_XUAT")):
            def ghi(self_, *a, **k):
                self_.touch()                                        # đã tạo .tmp rồi mới hỏng
                raise loi
            with unittest.mock.patch.object(Path, "write_text", ghi):
                r = self.cl.post("/api/phong/xuat", json={"ten": "lab"})
            j = r.get_json()
            self.assertEqual((r.status_code, j["ok"], j["ma_loi"]), (500, False, ma))
            self.assertIn("dia day" if ma == "LOI_DIA" else "UnicodeEncodeError", j["info"])
            self.assertEqual(p.read_bytes(), b"ban cu\n")
            self.assertEqual(list(p.parent.glob("*.tmp")), [])

    def test_huong_dan_dung_ten_ban_ma_va_lenh_fwstore(self):
        j = self.cl.post("/api/phong/xuat", json={"ten": "Phòng Lab"}).get_json()
        hd, fw = j["huong_dan"], H.fwstore.doc_fw_version()
        ten = "fm%s-phong_lab_%s" % (fw, j["ma"][:4])
        self.assertEqual((hd["ten_ban"], hd["ma"], hd["trong_kho"], hd["can_xuat"]), (ten, j["ma"], None, False))
        self.assertIn("Mã khung %s · x [−1510; 1355] mm · y [−1000; 1200] mm · 0 hình cấm" % j["ma"], hd["tom_tat"])
        self.assertEqual([b["tieu_de"] for b in hd["buoc"]], ["Build", "Đưa vào kho", "Nạp", "Kiểm", "Đường lùi"])
        build, kho, nap, kiem, lui = (b["lenh"] for b in hd["buoc"])
        self.assertEqual(build, ["cd ~/codes_AGV/ESP32_AGV && pio run -e new_release"])
        dung, chay = ("sudo systemctl %s agv-loc agv-map agv-tag" % v for v in ("stop", "start"))
        self.assertEqual(nap, [dung, "Agvflash -n " + ten, "Agvflash " + ten, chay])
        self.assertEqual(lui, [dung, "Agvflash fm1.5.2", chay])
        self.assertEqual(kiem, ["Agvterm", "planbench"])
        self.assertEqual(kho[1], "Agvflash --firmware")
        self.assertEqual(hd["buoc"][1]["ghi_chu"], "Danh sách phải có %s (mã %s)." % (ten, j["ma"]))
        for chu in ("giữ nút BOOT", "tắt/bật pin 3S rồi `Agvlink status`"):
            self.assertIn(chu, hd["buoc"][2]["ghi_chu"])
        self.assertNotIn("en-manual", json.dumps(hd))
        for b in hd["buoc"]:
            for lenh in b["lenh"]:
                lenh.encode("ascii")
        # lệnh fwstore đọc được bằng CHÍNH bộ phân tích của fwstore.py (nguồn của --help)
        tu = shlex.split(kho[0].split(" && ", 1)[1])
        self.assertEqual(tu[:3], ["python3", "tools/fwstore.py", "them"])
        a = H.fwstore._parser().parse_args(tu[2:])
        self.assertEqual((a.lenh, a.ten, a.build, a.ma_khung), ("them", ten, "new_release", j["ma"]))
        self.assertEqual((a.phong, a.khung), X.mo_ta_kho("phong_lab", webapp.khung_dung()))
        self.assertTrue(H.fwstore.la_ten_ban(a.ten))
        # hiện lại (bấm dòng "Mã …") cho cùng nội dung
        self.assertEqual(self.cl.get("/api/phong/huong-dan").get_json(), dict(hd, ok=True))

    def _ban_kho(self, ten, ma):
        d = Path(webapp.KHO_FW) / ten
        d.mkdir(parents=True)
        for n in H.fwstore.FILES:
            (d / n).write_bytes(b"x")
        (d / "fm.json").write_text(json.dumps({"ten": ten, "ma_khung": ma}))

    def test_ten_ban_khong_trung_ban_khac_ma_trong_kho(self):
        fw = H.fwstore.doc_fw_version()
        cu = "fm%s-phong_lab" % fw                                   # tên kiểu cũ, mã khác
        self._ban_kho(cu, "00000000")
        hd = self.cl.post("/api/phong/xuat", json={"ten": "Phòng Lab"}).get_json()["huong_dan"]
        ma = hd["ma"]
        self.assertEqual(hd["ten_ban"], "%s_%s" % (cu, ma[:4]))
        self.assertEqual(hd["canh_bao"], [])
        self._ban_kho(hd["ten_ban"], ma[:4] + "0000")                # trùng cả 4 hex đầu, khác mã
        hd = self.cl.get("/api/phong/huong-dan").get_json()
        self.assertEqual(hd["ten_ban"], "%s_%s" % (cu, ma))
        self.assertIsNone(hd["trong_kho"])

    def test_ten_sinh_ra_duoc_fwstore_chap_nhan(self):
        kho = Path(webapp.KHO_FW)
        for phong in ("lab", "phong-thu-2", "a" * X.TEN_DAI_MAX, "phong_thu_mac_dinh_sao"):
            ten = H.ten_moi("1.7.0", phong, "5b819dc3", kho)
            self.assertTrue(H.fwstore.la_ten_ban(ten), ten)
            H.fwstore.thu_muc(ten, kho)                              # không ném LoiKho
            self.assertEqual(ten.count("-"), 1, ten)
            self._ban_kho(ten, "00000000")                           # buộc đuôi đủ 8 hex
            dai = H.ten_moi("1.7.0", phong, "5b819dc3", kho)
            self.assertTrue(H.fwstore.la_ten_ban(dai), dai)
            self.assertEqual((dai.count("-"), dai[-9:]), (1, "_5b819dc3"))
        self.assertEqual(H.ten_moi("1.7.0", "phong_thu_mac_dinh_sao", "5b819dc3", kho / "trong"),
                         "fm1.7.0-phong_thu_mac_dinh_sao_5b81")

    def test_huong_dan_header_cua_ban_do_khac_thi_bao_xuat_truoc(self):
        for noi in (None, X.noi_dung("lab", CHU_L)):
            if noi:
                Path(webapp.PHONG_FILE).write_text(noi, encoding="ascii")
            hd = self.cl.get("/api/phong/huong-dan").get_json()
            self.assertEqual((hd["can_xuat"], hd["buoc"], hd["ten_ban"]), (True, [], None))
            self.assertIn("Xuất cấu hình phòng", hd["canh_bao"][0])

    def test_kho_da_co_ban_trung_ma_chi_con_buoc_nap(self):
        ma = X.ma_khung(webapp.khung_dung())
        d = Path(webapp.KHO_FW) / "fm1.6.0-macdinh"
        d.mkdir(parents=True)
        for n in H.fwstore.FILES:
            (d / n).write_bytes(b"x")
        (d / "fm.json").write_text(json.dumps({"ten": d.name, "ma_khung": ma, "fw_version": "1.6.0"}))
        hd = self.cl.get("/api/phong/huong-dan").get_json()          # không cần header
        self.assertEqual((hd["trong_kho"], hd["ten_ban"], hd["can_xuat"]), (d.name, d.name, False))
        self.assertEqual([b["tieu_de"] for b in hd["buoc"]], ["Nạp", "Kiểm", "Đường lùi"])
        self.assertIn("Agvflash fm1.6.0-macdinh", hd["buoc"][0]["lenh"])
        (d / "firmware.bin").unlink()                                # thiếu file nạp: không tính là có
        self.assertIsNone(self.cl.get("/api/phong/huong-dan").get_json()["trong_kho"])

    def test_xuat_ghi_file_va_tra_ma(self):
        j = self.cl.post("/api/phong/xuat", json={"ten": "Phòng Lab"}).get_json()
        self.assertTrue(j["ok"])
        self.assertEqual(j["ten"], "phong_lab")
        self.assertEqual(j["ma"], X.ma_khung(webapp.khung_dung()))
        self.assertIn('#define ROOM_NAME "phong_lab"', Path(j["duong"]).read_text(encoding="ascii"))

    def test_nguon_khac_bi_403(self):
        j = self.cl.post("/api/phong/xuat", json={"ten": "lab"},
                         environ_overrides={"REMOTE_ADDR": "192.168.1.9"}).get_json()
        self.assertEqual(j["ma_loi"], "CAM_IP")
        self.assertFalse(Path(webapp.PHONG_FILE).exists())


if __name__ == "__main__":
    unittest.main()
