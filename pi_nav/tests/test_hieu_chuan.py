# -*- coding: utf-8 -*-
"""Mục "Hiệu chuẩn extrinsic" của AGV Live: tính cách 1 / 2, sổ mẫu, tường chữ L, API, áp dụng và quay lại (ca (e)).

Chỉ thư mục tạm và bản sao cấu hình; đo khung hình được thay bằng góc tag giả lập. KHÔNG đụng apriltag.yaml thật."""
import json
import math
import os
import re
import shutil
import sys
import tempfile
import time
import unittest

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
PI_NAV = os.path.dirname(HERE)
TV = os.path.join(PI_NAV, "tagview")
for p in (HERE, PI_NAV, TV):
    sys.path.insert(0, p)
import app as tv                                                # noqa: E402
import ext_table                                                # noqa: E402
import geometry as geo                                          # noqa: E402
import hieu_chuan as hc                                         # noqa: E402
import place_log as pl                                          # noqa: E402
from cauhinh import CO_DINH                                     # noqa: E402
from navconfig import load_config                               # noqa: E402
from test_giai_ext import CFG, K, P0, VI_TRI, mau_gia            # noqa: E402
from test_hieu_chinh_ext import BANG_TAG, EXT                    # noqa: E402

try:
    from py_mini_racer import MiniRacer
except ImportError:
    MiniRacer = None

CHU_L = [[-1522, -1577], [240, -1577], [240, -2312], [1355, -2312], [1355, 1805], [-1522, 1805]]
VUONG = [[-1522, -2312], [1355, -2312], [1355, 1805], [-1522, 1805]]


def yaml_tam(d):
    """Bản sao cấu hình cố định với bảng 10 tag + extrinsic khung V11."""
    p = os.path.join(d, "apriltag.yaml")
    with open(CO_DINH, encoding="utf-8") as fh:
        s = fh.read()
    s = re.sub(r"room_y_min_m: \S+", "room_y_min_m: -2.312", re.sub(r"room_y_max_m: +\S+", "room_y_max_m: 1.805", s))
    s = s[:s.index("\ntags:")] + "\ntags:\n" + "".join(
        "  - {id: %d, size_mm: 168.5, x_mm: %d, y_mm: %d, z_mm: %d, yaw_deg: %d}   # ghi chú tag\n" % t for t in BANG_TAG)
    with open(p, "w", encoding="utf-8") as fh:
        fh.write(s)
    ext_table.ghi(p, dict(zip(ext_table.KHOA, (*EXT.t, *EXT.rpy_deg))))
    for f in os.listdir(d):
        if f != "apriltag.yaml":
            os.unlink(os.path.join(d, f))
    return p


def chieu_tag(tag, cam_xyz, rpy):
    """4 góc của `tag` khi camera ở `cam_xyz`, hướng `rpy` (độ) trong hệ bản đồ."""
    P = geo.tag_corners_map(tag.x, tag.y, tag.z, tag.yaw, tag.size_m)
    return geo.project_points((0, 0, 0), geo.Extrinsic(*cam_xyz, *rpy), K, P)[0]


class TestTinh(unittest.TestCase):
    def test_cach_1_tim_lai_roll_pitch_va_mui_ten(self):
        t = hc.tag_dung(CFG, 99, True, 100, 300)                       # tag rời 100 mm, tâm cao 300; camera cao 310
        uv = chieu_tag(t, (1.0, 0.0, 0.310), (1.2, 0.6, 180.0))
        kq = hc.tinh_1([{"uv": uv, "d": 1.0}], t, K, 0.310)
        self.assertTrue(kq["giua"])
        self.assertAlmostEqual(kq["roll_deg"], 1.2, delta=0.05)
        self.assertAlmostEqual(kq["pitch_deg"], 0.6, delta=0.05)
        kq = hc.tinh_1([{"uv": chieu_tag(t, (1.0, 0.05, 0.35), (0, 0, 180.0)), "d": 1.0}], t, K, 0.35)
        self.assertFalse(kq["giua"])
        self.assertAlmostEqual(kq["nang_mm"], 50, delta=2)              # tag thấp hơn tâm 50 mm -> phải nâng
        self.assertEqual(np.sign(kq["xoay_deg"]), np.sign(kq["dx_px"]))

    def test_tag_roi_trung_id_trong_bang_bi_tu_choi(self):
        with self.assertRaises(hc.Loi) as e:
            hc.tag_dung(CFG, 5, True, 100, 300)
        self.assertIn("đã có trong bảng tag", str(e.exception))
        self.assertRaises(hc.Loi, hc.tag_dung, CFG, 99, False)

    def test_cach_2_x_chi_tu_thuoc_va_canh_bao_thang_do(self):
        t = hc.tag_dung(CFG, 5, False)
        uv = chieu_tag(t, (1.0, 0.0, 0.4), (0, 0, 180.0))
        kq = hc.tinh_2(uv, t, K, 1000, 1143)
        self.assertEqual((kq["x_m"], kq["canh"]), (0.143, []))
        self.assertAlmostEqual(kq["cam_mm"], 1000, delta=1)
        kq = hc.tinh_2(uv, t, K, 980, 1123)                             # lệch 2 %: cảnh báo, x vẫn là số thước
        self.assertEqual(kq["x_m"], 0.143)
        self.assertIn("cạnh tag hoặc intrinsic", kq["canh"][0])
        self.assertIn("vuông góc", hc.tinh_2(chieu_tag(t, (1, 0, .4), (0, 0, 172.0)), t, K, 1000, 1143)["canh"][-1])


class TestTuong(unittest.TestCase):
    def test_tuong_tu_ban_do_chu_l_hoac_tu_bang_tag(self):
        self.assertEqual([(t["v"], t["phia"], t["ten"]) for t in pl.cac_tuong("y", VUONG, CFG.tags)],
                         [(-2312, 1, "Tường −y (y = −2312)"), (-1575, 1, "Tường ID3, ID9 (y = −1575)"), (1805, -1, "Tường ID7, ID8 (y = 1805)")])
        self.assertEqual([(t["v"], t["phia"], t["ten"]) for t in pl.cac_tuong("x", VUONG, CFG.tags)],
                         [(-1522, 1, "Tường ID1, ID2, ID11 (x = −1522)"), (1355, -1, "Tường ID4, ID5, ID10 (x = 1355)")])
        self.assertEqual([t["v"] for t in pl.cac_tuong("y", CHU_L, CFG.tags)], [-2312, -1577, 1805])    # cạnh bản đồ thắng mặt tag
        self.assertEqual([(t["v"], t["ngan"]) for t in pl.cac_tuong("x", CHU_L)],
                         [(-1522, "tường −x (x = −1522)"), (240, "tường −x (x = 240)"), (1355, "tường +x (x = 1355)")])

    def test_do_toi_hai_tuong_ra_cung_mot_tam(self):
        a = pl.tinh((1400, 2500, 1400, 2308), pl.chon_tuong(CHU_L, CFG.tags), (0, 0, 0))
        b = pl.tinh((1400, 2500 - 735, 1400, 2308 - 735), pl.chon_tuong(CHU_L, CFG.tags, "-1577"), (0, 0, 0))
        self.assertEqual(a, b)
        self.assertRaises(ValueError, pl.chon_tuong, CHU_L, CFG.tags, -1000)


class Nen(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="hcext_")
        self.addCleanup(shutil.rmtree, self.d, True)
        self.y = yaml_tam(self.d)
        self.root = os.path.join(self.d, "data")
        giu = dict(vars(tv.S))
        self.addCleanup(lambda: vars(tv.S).update(giu))
        S = tv.S
        S.cfg, S.plan_K, S.data_root, S.maps_dir = load_config(self.y), K, self.root, os.path.join(self.d, "maps")
        S.reader, S.sim, S.capturing, S.diag, S.ext = object(), None, False, None, {"busy": None, "last": None}
        S.calib_loc = type("Loc", (), {"cfg": S.cfg})()
        S.chay_fn = lambda: ""
        self.c = tv.app.test_client()

    def nhieu_mau(self, p_that=P0, n=6, seed=0):
        cfg = load_config(self.y)
        nay = {**hc.dau(cfg, K), "khung": hc.khung(self.root)}
        for k, (m, (x, y, d)) in enumerate(zip(mau_gia(seed, p_that, VI_TRI[:n]), VI_TRI)):
            s, c = math.sin(math.radians(d)) * 96, math.cos(math.radians(d)) * 96
            do = [round(1522 + 1000 * x - s), round(2312 + 1000 * y + c), round(1522 + 1000 * x + s), round(2312 + 1000 * y - c)]
            corners = {i: [{"uv": uv, "d": 1.0}] * 30 for i, uv in m["goc"].items()}
            rows, _ = hc.dung_mau(3, {"do": do, "rong": 192.0, "wall": (-1522, -2312)}, corners, cfg, K, nay,
                                  time.localtime(1.79e9 + 60 * k))
            hc.luu(self.root, rows, "2026-12-26")

    def lay(self, u):
        return self.c.get("/api/ext/" + u).get_json()

    def gui(self, u, **d):
        r = self.c.post("/api/ext/" + u, json=d)
        return r.status_code, r.get_json()

    def doc_file(self):
        with open(self.y, "rb") as fh:
            return fh.read()


class TestSoMau(Nen):
    def test_luu_doc_xoa_tai_lai_va_csv(self):
        self.nhieu_mau(n=3)
        t = self.lay("trang_thai")
        self.assertEqual((len(t["mau"]), t["tien_do"]["3"]["n"], t["tien_do"]["3"]["tt"], t["tien_do"]["1"]["tt"]),
                         (3, 3, "đang làm", "chưa có mẫu"))
        self.assertTrue(t["goi_y"])
        id_xoa = t["mau"][1]["id"]
        self.assertEqual(self.gui("xoa", id=id_xoa)[0], 200)
        self.assertEqual(self.gui("xoa", id=id_xoa)[0], 404)
        self.assertEqual([m["id"] for m in self.lay("trang_thai")["mau"]], [t["mau"][0]["id"], t["mau"][2]["id"]])
        csv = self.c.get("/api/ext/csv").data.decode("utf-8-sig").splitlines()
        self.assertEqual(csv[0].split(","), hc.COT)
        self.assertEqual({r.split(",")[0] for r in csv[1:]}, {t["mau"][0]["id"], t["mau"][2]["id"]})

    def test_doi_yaml_hoac_khung_thi_mau_cu_khong_dung_chung(self):
        self.nhieu_mau(n=2)
        self.gui("khung", khung="V12")
        t = self.lay("trang_thai")
        self.assertEqual((t["tien_do"]["3"]["n"], t["mau"][0]["khac"]), (0, ["khung xe"]))
        self.gui("khung", khung="")
        ext_table.ghi(self.y, {"x_m": 0.15}, khoa=["x_m"])
        self.assertEqual(self.lay("trang_thai")["mau"][0]["khac"], ["bảng tag hoặc extrinsic"])
        ext_table.quay_lai(self.y)
        self.assertEqual(self.lay("trang_thai")["tien_do"]["3"]["n"], 2)       # về đúng bản cũ thì dùng lại được
        tv.S.plan_K = K * [[1.01], [1], [1]]
        self.assertEqual(self.lay("trang_thai")["mau"][0]["khac"], ["camera"])

    def test_ghi_mau_qua_api_ca_ba_cach(self):
        """measure() thật được thay bằng góc tag giả; tag rời thay bảng tag chỉ trong lúc chụp."""
        goi = {}

        def measure(loc, src, n, fps):
            goi["tags"] = sorted(loc.cfg.tags)
            return [], {i: [{"uv": uv, "d": 1.0}] * n for i, uv in goi["goc"].items()}
        cu, tv.ext_web.check_pose.measure = tv.ext_web.check_pose.measure, measure
        self.addCleanup(setattr, tv.ext_web.check_pose, "measure", cu)
        stream, tv.ext_web.calib_session.StreamSource = tv.ext_web.calib_session.StreamSource, lambda *a, **k: None
        self.addCleanup(setattr, tv.ext_web.calib_session, "StreamSource", stream)

        def ghi(**d):
            ma, j = self.gui("mau", **d)
            if ma != 200:
                return j["error"]
            han = time.monotonic() + 10
            while tv.S.capturing and time.monotonic() < han:
                time.sleep(0.01)
            return self.lay("trang_thai")["last"]
        roi = hc.tag_dung(CFG, 99, True, 100, 310)
        goi["goc"] = {99: chieu_tag(roi, (1.0, 0, 0.310), (0.5, 0.2, 180))}
        L = ghi(cach=1, roi=True, tag_id=99, size=100, z=310)
        self.assertEqual((L["error"], goi["tags"], sorted(tv.S.calib_loc.cfg.tags)), ("", [99], sorted(CFG.tags)))
        self.assertIn("đã có trong bảng", ghi(cach=1, roi=True, tag_id=5, size=100, z=310))
        goi["goc"] = {99: chieu_tag(roi, (1.0, 0, 0.360), (0, 0, 180))}
        self.assertIn("còn lệch", ghi(cach=1, roi=True, tag_id=99, size=100, z=310)["error"])
        goi["goc"] = {5: chieu_tag(hc.tag_dung(CFG, 5, False), (1.0, 0, 0.4), (0, 0, 180))}
        self.assertEqual(ghi(cach=2, roi=False, tag_id=5, kinh=1000, truc=1143)["error"], "")
        self.assertIn("chưa nhập", ghi(cach=2, roi=False, tag_id=5, kinh=1000, truc=""))
        goi["goc"] = mau_gia(0, P0, VI_TRI[:1])[0]["goc"]
        cu_t, pl.tuong_phong.tuong_dang_dung = pl.tuong_phong.tuong_dang_dung, lambda d=None: VUONG
        self.addCleanup(setattr, pl.tuong_phong, "tuong_dang_dung", cu_t)
        x, y, _ = VI_TRI[0]
        do = dict(Lx=1522 + 1000 * x, Ly=1575 + 1000 * y + 96, Rx=1522 + 1000 * x, Ry=1575 + 1000 * y - 96)
        self.assertEqual(ghi(cach=3, rong=192, tuong_y=-1575, **do)["error"], "")
        self.assertIn("hai điểm đo", ghi(cach=3, rong=192, **{**do, "Ly": do["Ly"] + 40})["error"])
        ds = {m["cach"]: m for m in hc.doc(self.root)}
        self.assertEqual(sorted(ds), [1, 2, 3])
        self.assertAlmostEqual(ds[1]["roll_deg"], 0.5, delta=0.05)
        self.assertEqual(ds[2]["x_m"], 0.143)
        self.assertEqual((ds[3]["x_that"], ds[3]["y_that"], ds[3]["tuong_y"]), (round(1000 * x), round(1000 * y), -1575))

    def test_lech_can_live(self):
        self.assertIn("bật Live", self.lay("lech?cach=1&roi=true&tag_id=99&size=100&z=310")["error"])
        uv = chieu_tag(hc.tag_dung(CFG, 99, True, 100, 310), (1.0, 0.05, 0.310), (0, 0, 180))     # bộ dò trả TR, TL, BL, BR
        tv.S.diag, tv.S.t_diag = {"tags": [{"id": 99, "corners": uv[[1, 0, 3, 2]].tolist(), "margin": 80, "hamming": 0}]}, time.monotonic()
        j = self.lay("lech?cach=1&roi=true&tag_id=99&size=100&z=310")
        self.assertTrue(j["ok"], j)
        self.assertGreater(abs(j["dx_px"]), 10)
        self.assertAlmostEqual(self.lay("lech?cach=2&roi=true&tag_id=99&size=100&kinh=1000&truc=")["cam_mm"], 1000, delta=1)
        self.assertIn("chưa thấy", self.lay("lech?cach=1&roi=false&tag_id=5")["error"])
        self.assertEqual(self.lay("lech?cach=3&Lx=&Ly=&Rx=&Ry=&rong=192")["tags"], [])


class TestApDung(Nen):
    def test_e_ap_dung_chi_ghi_so_duoc_chon_va_quay_lai_dung_tung_byte(self):
        self.nhieu_mau(P0 + [0, 0, 0, 0, 0, -0.8])
        goc = self.doc_file()
        kq = self.lay("ket_qua")
        self.assertTrue(kq["mo"], kq["ly_do"])
        gt = {h["ten"]: h["moi"] for h in kq["hang"] if h["de_xuat"]}
        self.assertEqual(list(gt), ["yaw_deg"])
        chon = list(ext_table.KHOA)
        self.assertEqual(self.gui("ap_dung", chon=chon, gia_tri=gt)[0], 409)                        # thiếu xác nhận
        self.assertEqual(self.gui("ap_dung", chon=chon, gia_tri={"yaw_deg": 9}, confirm=True)[0], 409)   # số khác số đã giải
        for why in (lambda: "đang chạy lộ trình", None):
            tv.S.chay_fn = why
            self.assertEqual(self.gui("ap_dung", chon=chon, gia_tri=gt, confirm=True)[0], 409)
        tv.S.chay_fn = lambda: ""
        self.assertEqual(self.c.post("/api/ext/ap_dung", json={"confirm": True}, environ_base={"REMOTE_ADDR": "192.168.1.9"}).status_code, 403)
        self.assertEqual(self.doc_file(), goc)

        ma, j = self.gui("ap_dung", chon=chon, gia_tri=gt, confirm=True)
        self.assertEqual(ma, 200, j)
        self.assertIn("systemctl restart", j["lenh"])
        with open(os.path.join(self.d, j["sao_luu"]), "rb") as fh:
            self.assertEqual(fh.read(), goc)
        a, b = goc.decode().splitlines(), self.doc_file().decode().splitlines()
        khac = [(x, y) for x, y in zip(a, b) if x != y]
        self.assertEqual((len(a), len(khac)), (len(b), 1))
        self.assertIn(khac[0][0].split("#", 1)[1].strip(), khac[0][1])                               # ghi chú cũ còn nguyên
        self.assertAlmostEqual(load_config(self.y).extrinsic.rpy_deg[2], gt["yaw_deg"], places=3)
        t = self.lay("trang_thai")
        self.assertTrue(t["can_khoi_dong"])
        self.assertEqual((t["tien_do"]["3"]["n"], t["quay_lai"]), (0, ""))

        tv.S.chay_fn = lambda: "xe đang di chuyển"
        self.assertEqual(self.gui("quay_lai", confirm=True)[0], 409)
        tv.S.chay_fn = lambda: ""
        self.assertEqual(self.gui("quay_lai", confirm=True)[0], 200)
        self.assertEqual(self.doc_file(), goc)
        self.assertEqual(self.gui("quay_lai", confirm=True)[0], 409)

    def test_quay_lai_tu_choi_khi_tep_da_doi_sau_do(self):
        ext_table.ghi(self.y, {"yaw_deg": 1.0}, khoa=["yaw_deg"])
        with open(self.y, "a", encoding="utf-8") as fh:
            fh.write("# người dùng sửa thêm\n")
        sau = self.doc_file()
        with self.assertRaises(ext_table.ExtError) as e:
            ext_table.quay_lai(self.y)
        self.assertIn("đã đổi sau lần áp dụng", str(e.exception))
        self.assertEqual(self.doc_file(), sau)

    def test_d_chua_du_thi_api_cung_khoa(self):
        self.nhieu_mau(P0 + [0, 0, 0, 0, 0, -0.8], n=5)
        goc = self.doc_file()
        self.assertFalse(self.lay("ket_qua")["mo"])
        ma, j = self.gui("ap_dung", chon=list(ext_table.KHOA), gia_tri={}, confirm=True)
        self.assertEqual(ma, 409)
        self.assertIn("còn thiếu 1 vị trí", j["error"])
        self.assertEqual(self.doc_file(), goc)


@unittest.skipIf(MiniRacer is None, "khong co py_mini_racer – JS CHUA KIEM")
class TestJs(unittest.TestCase):
    def setUp(self):
        self.c = MiniRacer()
        self.c.eval(r"""
          var window = globalThis, __e = {}, localStorage = { getItem: function () { return null; }, setItem: function () {} };
          function El() { var e = { value: "", innerHTML: "", textContent: "", open: false, dataset: {}, nghe: {},
            addEventListener: function (t, f) { (e.nghe[t] = e.nghe[t] || []).push(f); },
            keu: function (t) { (e.nghe[t] || []).forEach(function (f) { f({ target: e }); }); } }; return e; }
          var document = { hidden: false, getElementById: function (i) { return __e[i] || (__e[i] = El()); } };
          var setTimeout = function () {}, setInterval = function () {};
          var fetch = function () { return new Promise(function () {}); };""")
        for f in ("place.js", "hieuchuan.js"):
            with open(os.path.join(TV, "static", f), encoding="utf-8") as fh:
                self.c.eval(fh.read())

    def j(self, e):
        return json.loads(self.c.eval("JSON.stringify(%s)" % e))

    def test_mo_mot_muc_thi_cac_muc_kia_gap(self):
        self.c.eval("__e['hc-c1'].open = true; __e['hc-c1'].keu('toggle'); __e['hc-c3'].open = true; __e['hc-c3'].keu('toggle');")
        self.assertEqual(self.j("[1, 2, 3, 4].map(function (c) { return __e['hc-c' + c].open; })"), [False, False, True, False])
        self.c.eval("__e['hc-c4'].open = true; __e['hc-c4'].keu('toggle');")
        self.assertEqual(self.j("[1, 2, 3, 4].map(function (c) { return __e['hc-c' + c].open; })"), [False, False, False, True])
        self.assertTrue(self.j("__e['hc-ext'].open"))                      # mục lớn mặc định mở

    def test_mau_cach_3_xong_thi_bao_o_muc_3_va_xoa_o(self):
        """Chỉ còn một bộ ô thước (pl-*): mẫu xong thì trống ô, lỗi thì giữ số."""
        self.c.eval("document.getElementById('pl-Lx').value = '1400'; window.PlaceBox.xongMau('không thấy tag', []);")
        self.assertEqual(self.j("[__e['pl-Lx'].value, __e['pl-msg'].textContent]"),
                         ["1400", "Đã lưu lượt đo. Chưa dùng để hiệu chuẩn: không thấy tag."])
        self.c.eval("window.PlaceBox.xongMau('', []);")
        self.assertEqual(self.j("__e['pl-Lx'].value"), "")

    def test_mui_ten_cach_1(self):
        s = self.j("window.HieuChuan.chuLech(1, { ok: true, dx_px: 40, dy_px: -30, giua: false, xoay_deg: 3.1, nang_mm: -40, dist_m: 1, roll_deg: 0, pitch_deg: 0 })")
        self.assertIn("→ xoay phải 3,1°", s)
        self.assertIn("↓ hạ tag 40 mm", s)


if __name__ == "__main__":
    unittest.main()
