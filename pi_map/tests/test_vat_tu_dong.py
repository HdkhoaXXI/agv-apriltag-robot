# -*- coding: utf-8 -*-
"""Vật cản tự phát hiện (mức A) + chú thích gọn: khung ESP giả, thư mục tạm, không chạm phần cứng."""
import json
import math
import pathlib
import re
import tempfile
import unittest

import test_js_dom as dom

import app as webapp
import ctl_lotrinh
import esp_ctl
import lap_duong as L
import live_state
import map_store
import vat_tu_dong as V


def evt(code, **kw):
    return dict(kind="EVT", code=code, **kw)


class TestO(unittest.TestCase):
    X, Y = L.tam((5, 3))

    def test_tof_la_o_truoc_mat_theo_huong(self):
        for deg, o in ((0, (6, 3)), (90, (5, 4)), (180, (4, 3)), (-90, (5, 2))):
            self.assertEqual(V.o_va_nhan("TOF", set(), self.X, self.Y, math.radians(deg)), (o, "ToF"), deg)

    def test_khong_ro_huong_thi_ve_nhu_ban_cu(self):
        """Firmware cũ (không có trường hướng) hoặc chạm lúc đứng yên: ô trước mặt lệch bên, nhãn "cản ?"."""
        f = lambda ben, deg=0: V.o_va_nhan("BUMP", ben, self.X, self.Y, math.radians(deg))
        self.assertEqual((f({"L"}), f({"R"})), (((6, 4), "cản ?"), ((6, 2), "cản ?")))
        self.assertEqual((f({"L": None}), f({"R": "0"})), (((6, 4), "cản ?"), ((6, 2), "cản ?")))
        self.assertEqual((f({"L"}, 90), f({"R"}, 90)), (((4, 4), "cản ?"), ((6, 4), "cản ?")))

    def test_cham_ca_hai_ben_hoac_khong_ben_nao(self):
        f = lambda ben: V.o_va_nhan("BUMP", ben, self.X, self.Y, 0.0)
        self.assertEqual((f({"L", "R"}), f(set())), (((6, 3), "cản"), ((6, 3), "cản")))
        self.assertEqual(f({"L": "F", "R": "F"}), ((6, 3), "cản"))

    # Bảng chốt 2026-12-20 (giống hệt bumpSpotOf() của firmware, ESP32_AGV/include/bump_dir_core.h)
    GOC = {("L", "F"): "TT", ("R", "F"): "TP", ("L", "B"): "ST", ("R", "B"): "SP",
           ("L", "CCW"): "ST", ("R", "CCW"): "TP", ("L", "CW"): "TT", ("R", "CW"): "SP",
           ("L", "0"): None, ("R", "0"): None}

    def test_bang_2_ben_x_5_huong_x_4_theta(self):
        """Ô vẽ tính ĐỘC LẬP: góc trước -> điểm trước mũi, góc sau -> điểm sau đuôi; lệch sang bên của
        chính công tắc đó. 2 bên × 5 hướng × 4 hướng xe = 40 trường hợp."""
        for deg in (0, 90, 180, 270):
            th = math.radians(deg)
            trai = (round(-math.sin(th)), round(math.cos(th)))     # véc-tơ "sang trái xe" theo ô
            for (ben, huong), goc in self.GOC.items():
                dau = -1 if goc in ("ST", "SP") else +1            # cản sau: điểm gốc nằm sau xe
                bx = self.X + dau * V.TRUOC_MM * math.cos(th)
                by = self.Y + dau * V.TRUOC_MM * math.sin(th)
                i, j = L.o_cua(bx, by)
                k = 1 if ben == "L" else -1
                cho = (i + k * trai[0], j + k * trai[1])
                nhan = "cản " + goc if goc else "cản ?"
                self.assertEqual(V.o_va_nhan("BUMP", {ben: huong}, self.X, self.Y, th), (cho, nhan),
                                 (deg, ben, huong))

    def test_goc_can_khop_bang(self):
        for (ben, huong), goc in self.GOC.items():
            self.assertEqual(V.goc_can(ben, huong), goc, (ben, huong))
        self.assertIsNone(V.goc_can("L", None))
        self.assertIsNone(V.goc_can("X", "F"))


class TestSuKienEsp(unittest.TestCase):
    def setUp(self):
        self.t = [100.0]
        self.s = live_state.LiveState(clock=lambda: self.t[0])
        self.got = []
        self.s.on_stop = self.got.append
        self.s.apply({"kind": "STA", "mode": "RUN", "loc": 2})
        self.s.apply({"kind": "ODO", "x_mm": 115, "y_mm": 125, "th_mrad": 0})

    def test_pause_tof_va_bump_kem_ben(self):
        self.s.apply(evt("PAUSE", why="USER", path_idx=0))
        self.s.apply(evt("TOF_FAIL"))
        self.assertEqual(self.got, [])
        self.s.apply(evt("PAUSE", why="TOF", path_idx=0))
        self.s.apply(evt("LIMIT", side="L", dir="F"))
        self.s.apply(evt("PAUSE", why="BUMP", path_idx=0))
        # `ben` nay la dict {ben: huong luc cham} (truoc 2026-12-20 la set cac ben)
        self.assertEqual([(d["why"], d["ben"]) for d in self.got], [("TOF", {}), ("BUMP", {"L": "F"})])
        self.assertEqual(self.got[0]["pose"], (115, 125, 0.0))

    def test_can_cham_luc_khong_chay_khong_them_o_va_ben_cu_bi_bo(self):
        self.s.apply(evt("LIMIT", side="R"))
        self.assertEqual(self.got, [])
        self.t[0] += 5
        self.s.apply({"kind": "ODO", "x_mm": 115, "y_mm": 125, "th_mrad": 0})
        self.s.apply(evt("PAUSE", why="BUMP", path_idx=0))
        self.assertEqual(self.got[0]["ben"], {})


class TestThemO(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        old, map_store.USER_DIR = map_store.USER_DIR, pathlib.Path(tmp.name)
        self.addCleanup(setattr, map_store, "USER_DIR", old)
        self.moc = []
        cu, webapp._o_moc = webapp._o_moc, lambda: self.moc
        self.addCleanup(setattr, webapp, "_o_moc", cu)
        webapp.STATE.reset_all()

    def them(self, why="TOF", ben=(), o_xe=(5, 3), deg=0, loc=2):
        x, y = L.tam(o_xe)
        return webapp.vat_can_tu_dong({"why": why, "ben": set(ben), "pose": (x, y, math.radians(deg)), "loc": loc})

    def hinh(self):
        return map_store.load_obstacles("default.json")["hinh"]

    def su_kien(self):
        return webapp.STATE.snapshot()["events"][0]["text"]

    def test_them_o_vuong_dung_mot_o_va_ghi_su_kien(self):
        n = webapp.VAT["n"]
        m = self.them()
        x, y = L.tam((6, 3))
        self.assertEqual((m["type"], m["points"], m["tu_dong"]), ("rect", [[x - 125, y - 125], [x + 125, y + 125]], "ToF"))
        h = self.hinh()
        self.assertEqual((len(h), h[0]["tu_dong"], h[0]["gio"], webapp.VAT["n"]), (1, "ToF", m["gio"], n + 1))
        self.assertGreater(h[0]["luc"], 1e9)                       # giữ được thời điểm qua tệp
        self.assertIn("Thêm ô vật cản (6, 3) – ToF", self.su_kien())
        self.them("BUMP", {"L"})
        self.assertEqual([q["so"] for q in self.hinh()], [1, 2])

    def o(self):
        return [L.o_tof(h) for h in self.hinh()]

    def test_tof_ghi_o_moi_vi_tri_khong_nhan_doi(self):
        self.them()
        self.assertIsNone(self.them())                              # đã có: không nhân đôi, vẫn ghi sự kiện
        self.assertIn("không thêm ô (6, 3) – đã có", self.su_kien())
        self.moc = [(5, 4)]
        self.assertIsNotNone(self.them(deg=90))                     # ô có mốc
        self.assertIn("Thêm ô vật cản (5, 4)", self.su_kien())
        self.assertIsNotNone(self.them(o_xe=(10, 3)))               # ngoài lưới: kẹp về cột cuối, là ô xe đang đứng
        self.assertIn("Thêm ô vật cản (10, 3)", self.su_kien())
        self.assertIsNone(self.them(loc=0))
        self.assertIn("chưa có vị trí", self.su_kien())
        self.assertEqual(self.o(), [(6, 3), (5, 4), (10, 3)])

    def test_can_van_khong_them_len_moc_va_duoi_xe(self):
        self.moc = [(6, 3)]
        self.assertIsNone(self.them("BUMP"))
        self.assertIn("có mốc", self.su_kien())
        self.assertIn("đang đứng", V.ly_do_khong_them((5, 3), [], (5, 3), [], webapp.khung_dung()))
        self.assertEqual(V.ly_do_khong_them((5, 3), [], (5, 3), [(5, 3)], webapp.khung_dung(), True), "")

    def test_kep_trong_luoi(self):
        k = [[240, -2250], [1240, -2250], [1240, 1250], [-10, 1250], [-10, 1750], [-1510, 1750], [-1510, -1000],
             [-510, -1000], [-510, -1550], [240, -1550]]           # phòng thử thực tế
        for o, cho in (((5, 7), (5, 7)), ((9, 10), (9, 10)), ((0, -4), (0, -4)), ((12, 11), (10, 10)), ((-2, -9), (0, -5))):
            self.assertEqual(V.kep(o, k), cho)                      # ngoài đa giác nhưng trong lưới: giữ nguyên
            self.assertEqual(L.hinh_ngoai([V.hinh_moi([], cho, "ToF", "", 1.0)], k), 0)      # không làm từ chối lượt chạy
        self.assertEqual(V.kep((11, 9), webapp.khung_dung()), (10, 7))

    def test_luot_dang_chay_khong_thay_o_moi_lenh_sau_thi_thay(self):
        r = ctl_lotrinh.LoTrinh(None, webapp.STATE, esp_ctl.cell_center)
        r.attach_obstacles(webapp.hinh_chan)
        r.attach_area(webapp.khung_dung)
        m = self.them()
        self.assertIsNone(r._chan("default.json", truoc=m["luc"] - 1)[0])       # lượt bắt đầu trước đó
        self.assertIn((6, 3), r._chan("default.json", truoc=m["luc"] + 1)[0].o)
        self.assertIn((6, 3), r._chan("default.json")[0].o)

    def test_o_tu_dong_chi_chan_dung_o(self):
        self.them()
        bd = L.BanDoChan(self.hinh(), 150, 50)
        self.assertEqual((bd.o, bd.canh), ({(6, 3)}, set()))
        self.assertEqual(bd.duong((5, 4), (7, 4)), [(5, 4), (6, 4), (7, 4)])       # đi qua ô kề ô tự động
        tay = [{k: v for k, v in h.items() if k != "tu_dong"} for h in self.hinh()]
        bd = L.BanDoChan(tay, 150, 50)                              # cùng hình nhưng vẽ tay: vẫn nở
        self.assertEqual(bd.o, {(i, j) for i in (5, 6, 7) for j in (2, 3, 4)})
        self.assertFalse(set(bd.duong((4, 4), (8, 4))) & bd.o)


class TestDiRaKhoiOBiChan(unittest.TestCase):
    """ToF dừng -> ô tự động -> lệnh kế tiếp lập được đường vòng."""

    def ke_hoach(self, deg, dich):
        o_xe = (5, 3)
        x, y = L.tam(o_xe)
        o, nhan = V.o_va_nhan("TOF", set(), x, y, math.radians(deg))
        bd = L.BanDoChan([V.hinh_moi([], o, nhan, "12:00", 1.0)], 150, 50)
        self.assertEqual(bd.o, {o})
        self.assertIn(o_xe, bd.sat)                                 # xe đứng ở ô kề: không chặn, chỉ CAUTION
        return bd, o, L.ke_hoach(bd, x + 40, y, dich)

    def test_duong_vong_toi_dich_phia_sau_vat(self):
        bd, vat, (diem, duong, why) = self.ke_hoach(0, (8, 3))
        self.assertEqual(why, "")
        self.assertEqual((duong[0], duong[1], duong[-1], diem[0]), ((5, 3), (5, 4), (8, 3), (5, 4)))
        self.assertFalse(set(duong[1:]) & bd.o)                     # chỉ ô xuất phát được miễn
        self.assertNotIn(vat, duong)

    def test_khong_di_xuyen_hinh_va_dich_bi_chan_van_tu_choi(self):
        bd, vat, (_, _, why) = self.ke_hoach(0, vat_o := (6, 3))
        self.assertIn("đích", why)
        tuong = {"type": "line", "points": [[L.tam((5, 3))[0] - 30, -1000], [L.tam((5, 3))[0] - 30, 1200]], "width_mm": 20}
        bd = L.BanDoChan([tuong], 150, 50)                          # vật ngay sau lưng: không lùi xuyên qua
        diem, duong, why = L.ke_hoach(bd, *L.tam((5, 3)), (2, 3))
        self.assertEqual((diem, duong), (None, None))
        self.assertIn("không có đường ra khỏi ô", why)

    def test_dung_dung_o_tof_van_di_ra(self):
        o = (5, 3)
        x, y = L.tam(o)
        tof = V.hinh_moi([], o, "ToF", "", 1.0)
        bd = L.BanDoChan([tof], 150, 50)
        for th, dich, dau in ((0, (8, 3), {(5, 4), (5, 2)}), (0, (2, 3), {(4, 3)}), (math.pi, (8, 3), {(6, 3)})):
            diem, duong, why = L.ke_hoach(bd, x, y, dich, th=th)
            self.assertEqual(why, "")
            self.assertIn(diem[0], dau)                             # ra bằng ô không ở phía mũi xe
            self.assertFalse(set(duong[2:]) & bd.o)
        self.assertEqual(bd.duong(o, (6, 3)), [o, (6, 3)])          # ô kề là đích: vào được
        tay = {k: v for k, v in tof.items() if k != "tu_dong"}
        self.assertIsNone(L.BanDoChan([tay], 150, 50).duong(o, (8, 3)))        # hình vẽ tay: luật cũ
        kin = [tof] + [V.hinh_moi([], c, "cản", "", 1.0) for c in ((6, 3), (4, 3), (5, 4), (5, 2))]
        self.assertIsNone(L.BanDoChan(kin, 150, 50).duong(o, (8, 5)))          # bốn ô kề đều có vật: không ra

    def test_ngoai_vung_lap_duong_van_tu_choi(self):
        bd = L.BanDoChan([], 150, 50)
        self.assertIn("ngoài vùng lập đường", L.ke_hoach(bd, *L.tam((10, 3)), (5, 3))[2])


EXTRA = r"""
var __ob = { co_file: true, ver: 2, hinh: [] };
// Phân biệt ĐỌC / GHI theo `method` (từ 10/12 lần đọc nào cũng kèm { cache: "no-store" }).
fetch = function (u, o) { var ghi = !!(o && o.method && o.method !== "GET");
  return Promise.resolve({ ok: true, json: function () {
  return Promise.resolve(ghi ? { ok: true, ver: __ob.ver + 1 } : __ob); } }); };
confirm = function () { return true; };
"""


@unittest.skipIf(dom.MiniRacer is None, "khong co py_mini_racer – JS CHUA KIEM")
class TestTrang(unittest.TestCase):
    def setUp(self):
        self.c = dom.TestTrangTrongV8.ctx(dom.TestTrangTrongV8())
        self.c.eval(EXTRA)
        self.c.eval('__boot(); mapFile = "default.json"; obAdopt({ co_file: true, ver: 1, hinh: [] });')

    def j(self, e):
        return json.loads(self.c.eval("JSON.stringify(%s)" % e))

    def test_o_may_chu_them_vao_hoan_tac_va_xoa_duoc(self):
        o = {"type": "rect", "points": [[0, 0], [250, 250]], "width_mm": 1, "so": 1, "tu_dong": "ToF", "gio": "15:32"}
        self.c.eval("__ob.hinh = [%s];" % json.dumps(o))
        self.c.eval('vatOnLive({ vat: { n: 0, ban_do: "", canh: "" } });')
        self.c.eval('vatOnLive({ vat: { n: 1, ban_do: "default.json", canh: "Vật cản: x" } });')
        self.assertEqual(self.j("[shapes.length, undoStack.length, obVer]"), [1, 1, 2])
        self.assertEqual(self.j('document.getElementById("ob-list").children[0].children[0].textContent'),
                         "o1  tự động: ToF 15:32")
        self.assertEqual(self.j('document.getElementById("ctl-vat").textContent'), "Vật cản: x")
        self.assertEqual(self.j("shapeStroke(shapes[0]) === TH.warn"), True)
        self.c.eval('shapes.push(shapeNorm({ type: "line", points: [[0,0],[1,1]], so: 2 })); obRender();')
        self.c.eval('document.getElementById("ob-auto-clear").fire("click", {})')
        self.assertEqual(self.j("shapes.map(obName)"), ["o2"])
        self.c.eval("hoanTac()")
        self.assertEqual(self.j("shapes.length"), 2)


class TestChuThich(unittest.TestCase):
    def nhom(self):
        than = dom.HTML.split('id="drawer"')[1]
        return than

    def test_ten_the_va_dong_an_toan(self):
        self.assertIn("<span>Vật cản</span>", dom.HTML)
        self.assertNotIn("<h2>Vẽ</h2>", dom.HTML)
        self.assertEqual(dom.HTML.count("<b>Dừng khẩn cấp: công tắc pin</b>"), 1)

    def test_moi_dong_hien_san_toi_da_10_tu(self):
        hien = re.sub(r'<details class="hoi">.*?</details>', "", self.nhom(), flags=re.S)
        for p in re.findall(r'<p[^>]*class="mut small"[^>]*>(.*?)</p>', hien, flags=re.S):
            self.assertLessEqual(len(re.sub(r"<[^>]+>", "", p).split()), 10, p)

    def test_giai_thich_dai_con_trong_dau_hoi(self):
        trong = " ".join(re.findall(r'<details class="hoi">(.*?)</details>', dom.HTML, flags=re.S)
                         + re.findall(r'<div class="hd" .*?</div>', dom.HTML, flags=re.S))
        for chu in ("giữ CHUỘT PHẢI", "tự khép", "cả hình đang ẩn", "không phải dừng khẩn cấp", "Lệnh gõ terminal vẫn tới xe",
                    "chưa gửi gì tới xe", "ngược chiều kim đồng hồ", "Không gửi gì tới xe", "pin yếu"):
            self.assertIn(chu, trong, chu)
