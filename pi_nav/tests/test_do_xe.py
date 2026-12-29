# -*- coding: utf-8 -*-
"""Mục "Đo xe bằng thước" + "Kiểm tra sai số": /api/do/*, lượt đo kèm mẫu hiệu chuẩn, so localize với lượt đo mới nhất.

Chỉ thư mục tạm; góc tag giả lập thay cho 30 khung camera."""
import json
import os
import sys
import time
import types
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PI_NAV = os.path.dirname(HERE)
TV = os.path.join(PI_NAV, "tagview")
for p in (HERE, PI_NAV, TV):
    sys.path.insert(0, p)
import app as tv                                                # noqa: E402
import do_xe                                                    # noqa: E402
import hieu_chuan as hc                                         # noqa: E402
import place_log as pl                                          # noqa: E402
from test_giai_ext import P0, VI_TRI, mau_gia                   # noqa: E402
from test_hieu_chuan import VUONG, Nen                          # noqa: E402

sys.path.append(os.path.join(os.path.dirname(PI_NAV), "pi_map"))
import vi_tri_thuc                                              # noqa: E402

try:
    from py_mini_racer import MiniRacer
except ImportError:
    MiniRacer = None

NGAY = time.strftime("%Y-%m-%d")
MOC = [{"moc": "a", "i": 7, "j": 5, "x_mm": 365, "y_mm": 375, "yaw_deg": -90, "xoay": 0}]


class NenDo(Nen):
    def setUp(self):
        super().setUp()
        S = tv.S
        S.live_url = S.pose_file = None
        S.plan = {"points": [{"tag_id": 5, "x_mm": 212.0, "y_mm": 537.0, "yaw_deg": 0.0}],
                  "tags": [{"id": 5, "x_mm": 1355.0, "y_mm": 537.0, "normal_x": -1.0, "normal_y": 0.0}], "cam_ext": {"x_m": 0.143}}
        for o, ten, gia in ((pl.tuong_phong, "tuong_dang_dung", lambda d=None: VUONG), (tv, "_marks", lambda: MOC),
                            (tv.ext_web.calib_session, "StreamSource", lambda *a, **k: None),
                            (tv.ext_web.check_pose, "measure", self.measure)):
            self.addCleanup(setattr, o, ten, getattr(o, ten))
            setattr(o, ten, gia)
        self.goc, self.cham = mau_gia(0, P0, VI_TRI[:1])[0]["goc"], 0.0
        x, y, _ = VI_TRI[0]
        self.xy = round(1000 * x), round(1000 * y)
        self.do = dict(Lx=1522 + self.xy[0], Ly=2312 + self.xy[1] + 96, Rx=1522 + self.xy[0], Ry=2312 + self.xy[1] - 96)
        self.live(True)

    def measure(self, loc, src, n, fps):
        time.sleep(self.cham)
        return [], {i: [{"uv": uv, "d": 1.0}] * n for i, uv in self.goc.items()}

    def live(self, bat, **diag):
        tv.S.diag = {"tags": [], "camera": None, "pose": None, "conf": None, **diag} if bat else None
        tv.S.t_diag = time.monotonic() + 1e4

    def luu(self, diem, hieu_chuan=False, cho=True, **kw):
        r = self.c.post("/api/do/luu", json={"diem": diem, "rong": 192, "huong": 0, "luot": "1", "hieu_chuan": hieu_chuan, **self.do, **kw})
        han = time.monotonic() + 10
        while cho and tv.S.capturing and time.monotonic() < han:
            time.sleep(0.01)
        return r.get_json()

    def rows(self, diem):
        return self.c.get("/api/do/log?diem=" + diem).get_json()["rows"]

    def mau(self):
        return hc.doc(self.root)

    def dong(self, ten):
        p = os.path.join(self.root, NGAY, ten)
        return pl._doc(p) if os.path.exists(p) else ([], [])


class TestLuu(NenDo):
    def test_bon_kieu_vi_tri_dung_tep_dung_cot(self):
        for diem, tep, loai, kw in (("ID5", "kiem_tag_6diem.csv", "tag", {}), ("a", "do_lo_trinh.csv", "moc", {"yaw": -90, "o_i": 7, "o_j": 5}),
                                    ("TUDO", "vi_tri_thuc.csv", "tudo", {})):
            for tich in (False, True):
                n, m = len(self.dong(tep)[1]), len(self.mau())
                j = self.luu(diem, tich, ghi_chu="tich" if tich else "", Lx=self.do["Lx"] + tich, Rx=self.do["Rx"] + tich, **kw)
                self.assertTrue(j["ok"], j)
                self.assertEqual(j["mau"], "dang_lay" if tich else "")
                cot, ds = self.dong(tep)
                self.assertEqual((len(ds) - n, len(self.mau()) - m), (1, int(tich)), (diem, tich))
                self.assertEqual(cot, pl.COT_CU[loai] + [c for c in pl.COT_MOI[loai] if c not in pl.COT_CU[loai]])
                self.assertEqual((ds[-1]["Ly"], ds[-1]["ghi_chu"]), (str(self.do["Ly"]), "tich" if tich else ""))
                self.assertEqual(self.rows(diem)[-1]["co_mau"], tich)
        self.assertEqual(len({m["luot_do"] for m in self.mau()}), 3)

    def test_live_tat_van_luu_ca_bon_kieu(self):
        self.live(False)
        for diem in ("ID5", "a", "TUDO"):
            j = self.luu(diem, True)
            self.assertEqual((j["ok"], j["mau"], j["ly_do"]), (True, "", "Live đang tắt"), diem)
            self.assertEqual(len(self.rows(diem)), 1)
        self.assertEqual(self.dong("kiem_tag_6diem.csv")[1][0]["cam_tinh_x"], "")
        self.assertEqual(self.mau(), [])
        self.assertFalse(self.c.post("/api/place/save", json={"diem": "ID5", "rong": 192, **self.do}).get_json()["ok"])   # API cũ y nguyên

    def test_khong_thay_tag_van_luu_va_bao_ly_do(self):
        self.goc = {}
        self.assertEqual(self.luu("ID5", True)["mau"], "dang_lay")
        self.assertEqual((len(self.rows("ID5")), self.mau()), (1, []))
        L = self.lay("trang_thai")["last"]
        self.assertEqual(L["cach"], 3)
        self.assertIn("không thấy tag đủ số khung", L["error"])
        # thấy tag rồi bấm lại cùng số: chỉ thêm mẫu, không thêm lượt
        self.goc = mau_gia(0, P0, VI_TRI[:1])[0]["goc"]
        j = self.luu("ID5", True)
        self.assertEqual((j["trung"], j["mau"], len(self.rows("ID5")), len(self.mau())), (True, "dang_lay", 1, 1))

    def test_so_do_hai_banh_sai_van_luu_khong_thanh_mau(self):
        self.assertTrue(self.luu("TUDO", True, Ly=self.do["Ly"] + 40)["ok"])
        self.assertIn("hai điểm đo cách", self.lay("trang_thai")["last"]["error"])
        self.assertEqual((len(self.rows("TUDO")), self.mau()), (1, []))

    def test_bam_dup_mot_luot_mot_mau(self):
        self.cham = 0.3
        a, b = self.luu("TUDO", True, cho=False), self.luu("TUDO", True)
        self.assertEqual((a["trung"], b["trung"], b["mau"]), (False, True, "dang_lay"))
        c = self.luu("TUDO", True)                                             # bấm lần nữa khi mẫu đã xong
        self.assertTrue(c["trung"])
        self.assertEqual((len(self.rows("TUDO")), len(self.mau())), (1, 1))
        self.assertTrue(self.luu("TUDO", False, Lx=self.do["Lx"] + 5, Rx=self.do["Rx"] + 5)["ok"])       # số khác: lượt mới
        self.assertEqual(len(self.rows("TUDO")), 2)

    def test_dang_chup_viec_khac_van_luu(self):
        tv.S.capturing = True
        self.assertIn("đang chụp mẫu khác", self.luu("TUDO", True, cho=False)["ly_do"])
        self.assertEqual(len(self.rows("TUDO")), 1)

    def test_so_sai_khong_ghi_gi(self):
        for kw in ({"diem": "TUDO", "Lx": ""}, {"diem": "ID99"}, {"diem": "TUDO", "Lx": 5, "Ly": 5, "Rx": 5, "Ry": 5}):
            self.assertFalse(self.luu(**{"hieu_chuan": True, **kw})["ok"], kw)
        self.assertFalse(os.path.exists(os.path.join(self.root, NGAY)))


class TestXoa(NenDo):
    def xoa(self, diem, **kw):
        r = self.c.post("/api/do/xoa", json={"diem": diem, "confirm": True, **kw})
        return r.status_code, r.get_json()

    def test_xoa_kem_mau_va_khong_kem(self):
        self.luu("ID5", True)
        self.luu("ID5", False, Lx=self.do["Lx"] + 3, Rx=self.do["Rx"] + 3)
        self.luu("TUDO", True)
        self.assertEqual(self.c.post("/api/do/xoa", json={"diem": "ID5"}).status_code, 409)       # chưa xác nhận
        self.assertEqual(self.xoa("ID5", gio="00:00:00")[0], 409)                                 # trang đang hiện lượt khác
        self.assertEqual(self.xoa("ID5")[1]["so_mau"], 0)
        self.assertEqual((len(self.rows("ID5")), len(self.mau())), (1, 2))
        self.assertEqual(self.xoa("ID5")[1]["so_mau"], 1)
        self.assertEqual((self.rows("ID5"), [m["luot_do"].split()[0] for m in self.mau()]), ([], ["TUDO"]))   # mẫu vị trí khác còn
        self.assertEqual(self.xoa("ID5")[0], 404)
        self.assertFalse(self.luu("ID5", False, Lx=self.do["Lx"] + 3, Rx=self.do["Rx"] + 3)["trung"])   # xoá rồi thì lưu lại được

    def test_dang_lay_mau_thi_chua_cho_xoa(self):
        self.cham = 0.3
        self.luu("TUDO", True, cho=False)
        self.assertEqual(self.xoa("TUDO")[0], 409)
        while tv.S.capturing:
            time.sleep(0.01)
        self.assertEqual(self.xoa("TUDO")[1]["so_mau"], 1)

    def test_mau_va_csv_cu_khong_co_cot_moi(self):
        self.nhieu_mau(n=1)
        p = os.path.join(self.root, "2026-12-26", hc.TEP)
        cot, rows = pl._doc(p)
        with open(p, "w", encoding="utf-8") as fh:                            # tệp đúng như bản trước ghi ra
            fh.write(",".join(c for c in cot if c != "luot_do") + "\n")
            fh.writelines(",".join(r[c] for c in cot if c != "luot_do") + "\n" for r in rows)
        cu = open(p, encoding="utf-8").read()
        t = self.lay("trang_thai")
        self.assertEqual((t["tien_do"]["3"]["n"], t["mau"][0]["luot_do"]), (1, ""))
        os.makedirs(os.path.join(self.root, "2026-12-04"))
        cu_tag = ",".join(pl.COT_CU["tag"] + ["Lx", "Ly", "Rx", "Ry", "x_that", "y_that", "th_that"]) + "\n10:05,ID5,,,,,,,,,,1,2,3,4,10,20,90\n"
        with open(os.path.join(self.root, "2026-12-04", "kiem_tag_6diem.csv"), "w", encoding="utf-8") as fh:
            fh.write(cu_tag)
        self.assertEqual((self.rows("ID5")[0]["gio"], self.rows("ID5")[0]["co_mau"]), ("10:05", False))
        self.luu("ID5", True)
        self.assertEqual(len(self.rows("ID5")), 2)
        self.xoa("ID5")
        with open(os.path.join(self.root, "2026-12-04", "kiem_tag_6diem.csv"), encoding="utf-8") as fh:
            self.assertEqual(fh.read(), cu_tag)
        if NGAY != "2026-12-26":
            self.assertEqual(open(p, encoding="utf-8").read(), cu)


class TestSoSanh(NenDo):
    def so(self):
        return self.c.get("/api/do/so").get_json()

    def pose(self, dx=0, dy=0, th=0.0):
        x, y = (self.xy[0] + dx) / 1000, (self.xy[1] + dy) / 1000
        self.live(True, pose={"x": x, "y": y, "yaw": th}, camera={"x": x + 0.143, "y": y, "yaw": th}, conf=0.9)

    def test_nut_pose_va_so_sanh_lay_luot_moi_nhat(self):
        self.assertIn("Chưa có lượt đo", self.so()["ly_do"])
        for k, diem in enumerate(("TUDO", "ID5", "a", "TUDO", "ID5")):                # cùng phút: giây quyết định
            if k:
                time.sleep(1.05)
            self.luu(diem, diem == "TUDO", Lx=self.do["Lx"] + k, Rx=self.do["Rx"] + k)
            d = vi_tri_thuc.do_cuoi(self.root)
            self.assertEqual((d["x_mm"], d["y_mm"], d["th_deg"]), (self.xy[0] + k, self.xy[1], 0.0), diem)
            self.assertEqual(self.so()["luot"]["diem"], diem)

    def test_so_dat_truot_va_ghi_verify(self):
        self.pose(10, 0)
        self.luu("ID5")
        j = self.so()
        self.assertEqual((j["so"]["ok"], j["so"]["d_mm"], j["khong_ro"]), (True, 10.0, False))
        self.assertEqual([k for k in j if k[0] == "_"], [])
        r = self.c.post("/api/verify/write", json={"nguon": "thuoc"}).get_json()
        self.assertTrue(r["ok"], r)
        self.assertTrue(os.path.basename(r["file"]).startswith("verify_"))
        self.assertEqual(pl._doc(r["file"])[1][0]["that_x_mm"], str(float(self.xy[0])))

    def test_xe_da_di_thi_khong_so(self):
        for diem in ("ID5", "a", "TUDO"):
            self.pose()
            if diem == "TUDO":                                                       # tệp Tự do lấy camera từ pose_last.json
                tv.S.pose_file = os.path.join(self.d, "pose_last.json")
                with open(tv.S.pose_file, "w", encoding="utf-8") as fh:
                    json.dump({"pose": [{"t": time.time(), "x_mm": self.xy[0], "y_mm": self.xy[1], "yaw_deg": 0, "tags": [[5, 1.0]]}]}, fh)
            self.luu(diem)
            self.assertIn("so", self.so(), diem)
            self.pose(120)
            j = self.so()
            self.assertNotIn("so", j)
            self.assertIn("đã đi chỗ khác", j["ly_do"])
            r = self.c.post("/api/verify/write", json={"nguon": "thuoc"})
            self.assertEqual(r.status_code, 409)
            time.sleep(1.05)
        self.assertEqual([f for f in os.listdir(os.path.join(self.root, NGAY)) if f.startswith("verify")], [])

    def test_tu_do_khong_co_pose_localize_van_biet_xe_da_di(self):
        self.pose()
        self.luu("TUDO")
        self.assertEqual((self.so()["so"]["d_mm"], self.so()["khong_ro"]), (0.0, False))
        self.pose(120)
        self.assertIn("đã đi chỗ khác", self.so()["ly_do"])

    def test_qua_10_phut_live_tat_va_khong_co_pose(self):
        self.luu("TUDO")
        self.assertIn("không tag nào", self.so()["ly_do"])
        self.live(False)
        self.assertIn("bật Live", self.so()["ly_do"])
        L = do_xe.luot_moi(self.root, time.time() + 601)
        self.assertGreater(L["tuoi_s"], 600)
        thoi, do_xe.time = do_xe.time, types.SimpleNamespace(time=lambda: time.time() + 700, monotonic=time.monotonic)
        self.addCleanup(setattr, do_xe, "time", thoi)
        self.pose()
        j = self.so()
        self.assertIn("quá 10 phút", j["ly_do"])
        self.assertEqual(("so" in j, j["luot"]["moi"]), (False, False))

    def test_da_di_theo_odometry_khi_khong_co_camera(self):
        L = {"diem": "ID5", "that": (100.0, 0.0, 0.0), "row": {"x_web": "150", "y_web": "0", "th_web": "0"}}
        self.assertEqual(do_xe.da_di(L, None, None, None), (None, None))
        self.assertFalse(do_xe.da_di(L, None, None, (155, 0, 0))[0])
        self.assertFalse(do_xe.da_di(L, None, None, (101, 0, 0))[0])               # vừa đặt pose theo lượt đo
        self.assertTrue(do_xe.da_di(L, None, None, (190, 0, 0))[0])
        self.assertTrue(do_xe.da_di(L, None, None, (150, 0, 20))[0])

    def test_tag_thay_du_doan(self):
        x, y, d = VI_TRI[0]
        j = self.c.get(f"/api/do/thay?x={1000 * x}&y={1000 * y}&yaw={d}").get_json()
        self.assertTrue(j["ok"] and j["tags"], j)
        self.assertEqual(self.c.get("/api/do/thay?x=a").status_code, 400)


GIA = r"""
  var window = globalThis, __e = {}, __post = [], __tra = { ok: true, kq: {}, mau: "", trung: false }, __goi = [];
  function El() { var e = { value: "", innerHTML: "", textContent: "", open: false, hidden: false, checked: false, disabled: false, dataset: {},
    nghe: {}, children: [], classList: { toggle: function () {}, add: function () {}, remove: function () {} }, appendChild: function (c) { e.children.push(c); },
    addEventListener: function (t, f) { (e.nghe[t] = e.nghe[t] || []).push(f); }, insertAdjacentHTML: function () {},
    keu: function (t) { (e.nghe[t] || []).forEach(function (f) { f({ target: e }); }); } }; return e; }
  var document = { getElementById: function (i) { return __e[i] || (__e[i] = El()); }, createElement: El };
  var MapView = {};
  var setInterval = function () {}, setTimeout = function () {};
  window.confirm = function (c) { __goi.push(c); return true; };
  window.HieuChuan = { g: { x_mm: 100, y_mm: 200, yaw_deg: 90, tags: [7], ly_do: "ô (3, 4)" }, lech: function () { __goi.push("lech"); }, goiY: function () { return this.g; },
    daHet: function () { return !this.g; }, nap: function () { __goi.push("nap"); }, dangXem: function () { return true; } };
  var __log = [{ ngay: "2026-12-26", gio: "10:00:01", Lx: 1, Ly: 2, Rx: 3, Ry: 4, co_mau: true, kc_banh_mm: 192, rong_banh_mm: 192 }];
  var fetch = function (u, o) { var j = { ok: true, tags: [5, 10] };
    if (o && o.method === "POST") { __post.push([u, JSON.parse(o.body)]); j = __tra; }
    else if (u === "/api/calib/plan") j = { ok: false, error: "x" };
    else if (u === "/api/place/marks") j = { wall_x: -1522, wall_y: -2312, rong: 192, tuong: {
      x: [{ v: -1522, phia: 1, ids: [1, 2, 11], ngan: "tường ID1, ID2, ID11", ten: "X1" }, { v: 1355, phia: -1, ids: [4, 5, 10], ngan: "tường ID4, ID5, ID10", ten: "X2" }],
      y: [{ v: -2312, phia: 1, ids: [], ngan: "tường −y (y = −2312)", ten: "Y1" }, { v: -1575, phia: 1, ids: [3, 9], ngan: "tường ID3, ID9", ten: "Y2" },
        { v: 1805, phia: -1, ids: [7, 8], ngan: "tường ID7, ID8", ten: "Y3" }] }, marks: [{ moc: "a", i: 7, j: 5,
      x_mm: 365, y_mm: 375, yaw_deg: -90, warns: [] }] };
    else if (u.indexOf("/api/do/log") === 0) j = { rows: __log };
    return Promise.resolve({ status: 200, json: function () { return Promise.resolve(j); } }); };
"""


@unittest.skipIf(MiniRacer is None, "khong co py_mini_racer – JS CHUA KIEM")
class TestJs(unittest.TestCase):
    def setUp(self):
        self.c = MiniRacer()
        self.c.eval(GIA)
        for f in ("place.js", "calib.js", "saiso.js"):
            with open(os.path.join(TV, "static", f), encoding="utf-8") as fh:
                self.c.eval(fh.read())

    def j(self, e):
        return json.loads(self.c.eval("JSON.stringify(%s)" % e))

    def chon(self, chu):
        self.c.eval("__e['cal-tags'].children.filter(function (b) { return b.textContent === '%s'; })[0].onclick();" % chu)

    def go(self, *so):
        self.c.eval("['Lx','Ly','Rx','Ry'].forEach(function (n, k) { __e['pl-' + n].value = String(%s[k]); }); __e['pl-luu'].keu('click');" % list(so))

    TUONG = {"tuong_x": -1522, "phia_x": 1, "tuong_y": -2312, "phia_y": 1}

    def test_mac_dinh_tu_do_co_tich_tag_va_moc_o_muc_4(self):
        self.assertEqual(self.j("__e['cal-tags'].children.map(function (b) { return b.textContent; })"), ["a"])
        self.assertEqual(self.j("[__e['pl-hc'].checked, __e['pl-huong-hang'].hidden, __e['pl-ky'].hidden, window.PlaceBox.diem()]"), [True, False, True, "TUDO"])
        self.assertEqual(self.j("__e['do-goi'].textContent"), "Nên đo tiếp: mũi hướng về tường ID7.")
        self.c.eval("window.PlaceBox.camThay([5]);")
        self.assertEqual(self.j("__e['do-thay'].textContent"), "Đang thấy: ID5")
        self.chon("a")
        self.assertEqual(self.j("[__e['pl-hc'].checked, __e['pl-ky'].hidden, window.PlaceBox.diem(), __e['pl-cho4'].children.length]"), [False, False, "a", 1])
        self.assertEqual(self.j("__e['do-thay'].textContent"), "Thấy: ID5, ID10 · đang thấy: ID5")
        self.c.eval("__e['hc-c3'].open = true; __e['hc-c3'].keu('toggle');")                       # mở mục 3: về Tự do
        self.assertEqual(self.j("[__e['pl-hc'].checked, window.PlaceBox.diem()]"), [True, "TUDO"])

    def test_nhan_va_so_gui_theo_tuong_dang_chon(self):
        self.assertEqual(self.j("__e['pl-nLx'].textContent"), "Lx: bánh trái → tường ID1, ID2, ID11")
        self.c.eval("__e['pl-tuong-x'].value = '1355|-1'; __e['pl-tuong-x'].keu('change'); __e['pl-tuong-y'].value = '1805|-1'; __e['pl-tuong-y'].keu('change');")
        self.assertEqual(self.j("[__e['pl-nLx'].textContent, __e['pl-nRy'].textContent]"),
                         ["Lx: bánh trái → tường ID4, ID5, ID10", "Ry: bánh phải → tường ID7, ID8"])
        self.go(1, 2, 3, 4)
        d = self.j("__post[0][1]")
        self.assertEqual((d["tuong_x"], d["phia_x"], d["tuong_y"], d["phia_y"]), (1355, -1, 1805, -1))
        self.c.eval("window.PlaceBox.doiTuong({ tuong_x: -1522, phia_x: 1, tuong_y: -1575, phia_y: 1 });")
        self.assertEqual(self.j("[__e['pl-tuong-x'].value, __e['pl-nLy'].textContent]"), ["-1522|1", "Ly: bánh trái → tường ID3, ID9"])

    def test_tuong_cham_truoc_len_dau_danh_sach(self):
        xep = lambda *y: self.c.eval("window.PlaceBox.xepTuong({ x: [{ phia: 1, trai: -1522, phai: -1522 }, { phia: -1, trai: 1355, phai: 1355 }],"    # noqa: E731
                                     " y: [{ phia: 1, trai: %d, phai: %d }, { phia: -1, trai: 1805, phai: 1805 }] });" % y)
        xep(-1575, -1575)
        self.assertEqual(self.j("__e['pl-tuong-y'].innerHTML.match(/value=.-?\\d+/g)"), ['value="-1575', 'value="1805', 'value="-2312'])      # bị che: xuống cuối, vẫn còn
        self.assertEqual(self.j("[__e['pl-tuong-y'].value, __e['pl-nLy'].textContent, window.PlaceBox.haiTuong()]"),
                         ["-1575|1", "Ly: bánh trái → tường ID3, ID9", False])
        self.c.eval("__e['pl-Lx'].value = '5';")                                  # đã gõ số: chỉ xếp lại, không đổi tường đang chọn
        xep(-2312, -1575)
        self.assertEqual(self.j("[__e['pl-tuong-y'].value, window.PlaceBox.haiTuong()]"), ["-1575|1", True])
        self.c.eval("__e['pl-tuong-y'].value = '1805|-1'; __e['pl-tuong-y'].keu('change');")
        self.assertFalse(self.j("window.PlaceBox.haiTuong()"))                   # đo phía kia thì hai bánh cùng một tường
        self.c.eval("__e['pl-Lx'].value = '';")
        xep(-2312, -2312)
        self.assertEqual(self.j("__e['pl-tuong-y'].value"), "1805|-1")           # đã chọn tay: giữ

    def test_tu_do_gui_tudo_kem_huong_bam_dup_gui_mot_lan(self):
        self.c.eval("['Lx','Ly','Rx','Ry'].forEach(function (n, k) { __e['pl-' + n].value = String(100 + k); }); __e['pl-huong'].value = '90';"
                    "__e['pl-luu'].keu('click'); __e['pl-luu'].keu('click');")
        self.assertEqual(self.j("__post"), [["/api/do/luu", {"diem": "TUDO", "rong": 192, "luot": "", "ghi_chu": "", "hieu_chuan": True,
                                                            "Lx": 100, "Ly": 101, "Rx": 102, "Ry": 103, "huong": 90, **self.TUONG}]])

    def test_huong_mui_tu_dien_theo_camera_sua_tay_thi_giu_toi_khi_luu(self):
        cam = lambda th: self.c.eval("window.PlaceBox.camXe({ x: 0, y: 0, th: %g });" % th)                  # noqa: E731
        for th, v in ((3, "0"), (91.5, "90"), (-88, "-90"), (178, "180"), (-179, "180"), (44, "0"), (46, "90")):
            cam(th)
            self.assertEqual(self.j("__e['pl-huong'].value"), v, th)
        self.assertFalse(self.j("window.PlaceBox.khacHuong({ th: 80 })"))
        self.c.eval("__e['pl-huong'].value = '180'; __e['pl-huong'].keu('change');")
        cam(2)
        self.assertEqual(self.j("[__e['pl-huong'].value, window.PlaceBox.khacHuong({ th: 2 })]"), ["180", True])
        self.go(1, 2, 3, 4)
        cam(2)
        self.assertEqual(self.j("__e['pl-huong'].value"), "0")

    def test_lech_camera_thi_hoi_khong_luu_ngam(self):
        self.c.eval("__tra = { ok: false, can_xac_nhan: true, lech_mm: 143, khac_huong: false, error: 'x' }; window.confirm = function (c) { __goi.push(c); return false; };")
        self.go(1, 2, 3, 4)
        self.assertEqual((self.j("__goi.pop()"), self.j("__post.length"), self.j("__e['pl-Lx'].value")), ("Lệch camera 143 mm. Vẫn lưu?", 1, "1"))
        self.assertNotIn("xac_nhan", self.j("__post[0][1]"))
        self.c.eval("window.confirm = function () { __tra = { ok: true, kq: {}, mau: '', trung: false }; return true; };")
        self.go(1, 2, 3, 4)
        self.assertEqual((self.j("__post.length"), self.j("__post[2][1].xac_nhan"), self.j("__e['pl-Lx'].value")), (3, True, ""))

    def test_ly_do_chua_hieu_chuan_giu_so_de_bam_lai(self):
        self.c.eval("__tra = { ok: true, kq: {}, mau: '', ly_do: 'Live đang tắt', trung: false };")
        self.go(1, 2, 3, 4)
        self.assertEqual(self.j("[__e['pl-msg'].textContent, __e['pl-Lx'].value]"), ["Đã lưu lượt đo. Chưa dùng để hiệu chuẩn: Live đang tắt.", "1"])
        self.c.eval("__tra = { ok: true, kq: {}, mau: 'dang_lay', trung: true };")
        self.go(1, 2, 3, 4)
        self.c.eval("window.PlaceBox.xongMau('', []);")
        self.assertEqual(self.j("[__e['pl-msg'].textContent, __e['pl-Lx'].value]"), ["Đã lưu lượt đo và mẫu hiệu chuẩn.", ""])

    def test_goi_y_doi_thi_chi_doi_dong_nhac(self):
        self.c.eval("__e['pl-Lx'].value = '55'; window.HieuChuan.g = { x_mm: -300, y_mm: 0, yaw_deg: 0, tags: [], ly_do: '' }; window.DiemDo.goiYDoi();")
        self.assertEqual(self.j("[__e['do-goi'].textContent, __e['pl-Lx'].value]"), ["Nên đo tiếp: mũi hướng về tường ID4, ID5, ID10.", "55"])
        self.c.eval("window.HieuChuan.g = null; window.DiemDo.goiYDoi();")
        self.assertEqual(self.j("__e['do-goi'].textContent"), "Đã đo đủ các hướng gợi ý.")

    def test_xoa_hoi_lai_va_noi_ro_mau_di_kem(self):
        self.c.eval("__tra = { ok: true, so_mau: 1 }; __e['pl-xoa'].keu('click');")
        self.assertEqual(self.j("__goi[0]"), "Xoá lượt đo 10:00:01 (Tự do) và mẫu hiệu chuẩn đi kèm?")
        self.assertEqual(self.j("__post[0]"), ["/api/do/xoa", {"diem": "TUDO", "gio": "10:00:01", "confirm": True}])

    def test_so_sanh_khong_so_thi_khoa_nut(self):
        self.c.eval("window.SaiSo.ve({ luot: { diem: 'ID5', gio: '10:00:01', tuoi_s: 700, moi: false }, ly_do: 'Lượt đo đã quá 10 phút, không so.' });")
        self.assertIn("quá 10 phút", self.j("__e['so-kq'].innerHTML"))
        self.assertEqual(self.j("[__e['so-ghi'].disabled, window.SaiSo.diem()]"), [True, ""])
        self.c.eval("window.SaiSo.ve({ luot: { diem: 'ID5', gio: '10:00:01', tuoi_s: 65, moi: true }, so: { ok: true, dx_mm: 3, dy_mm: 4, d_mm: 5,"
                    " dyaw_deg: 0.2, conf: 0.9, tol_mm: 50, tol_deg: 3, conf_min: 0.5 } });")
        self.assertEqual(self.j("[__e['so-ghi'].disabled, window.SaiSo.diem(), __e['so-luot'].textContent]"),
                         [False, "ID5", "Lượt đo mới nhất: Tag 5, 10:00:01 (1 phút trước)"])
        self.assertIn("5 mm, 0,2°", self.j("__e['so-kq'].innerHTML"))


if __name__ == "__main__":
    unittest.main()
