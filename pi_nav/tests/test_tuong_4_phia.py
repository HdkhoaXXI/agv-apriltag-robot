# -*- coding: utf-8 -*-
"""Đo thước tới tường −x / +x, −y / +y: phép tính, CSV cũ và mới, đối chiếu camera, xác nhận khi lưu. Chỉ thư mục tạm."""
import csv
import json
import math
import os
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from test_do_xe import NGAY, NenDo, MiniRacer, TV, do_xe, hc, pl, tv      # noqa: E402
from test_giai_ext import CFG                                            # noqa: E402
from test_hieu_chuan import CHU_L, VUONG                                        # noqa: E402

TX = ((-1522, 1), (1355, -1))
TY = ((-2312, 1), (-1575, 1), (1805, -1))
CA = dict(Lx=1358, Rx=1353, Ly=2287, Ry=2091)                            # ca đo thật: quay đầu xe, đo tới tường +x


def so_do(x, y, th, wx, px, wy, py):
    s, c = 96 * math.sin(math.radians(th)), 96 * math.cos(math.radians(th))
    return px * (x - s - wx), py * (y + c - wy), px * (x + s - wx), py * (y - c - wy)


class TestTinh(unittest.TestCase):
    def test_moi_phia_tuong_moi_huong_mui(self):
        for wx, px in TX:
            for wy, py in TY:
                for th in (0, 90, 180, -90, 7.5, -172):
                    w = pl.chon_tuong(VUONG, CFG.tags, wy, py, wx, px)
                    self.assertEqual(w, (wx, wy, px, py))
                    k = pl.tinh(so_do(120, 340, th, wx, px, wy, py), w, (120, 340, th))
                    self.assertEqual((k["x_that"], k["y_that"], k["sai_huong_deg"], k["kc_banh_mm"]), (120, 340, 0.0, 192), (w, th))

    def test_ca_quay_dau_xe_do_toi_tuong_duong_x(self):
        k = pl.tinh([CA[n] for n in pl.DO], (1355, -1575, -1, 1), (0, 0, 0))
        self.assertAlmostEqual(k["x_that"], -1, delta=1)
        self.assertEqual(k["y_that"], 614)
        self.assertAlmostEqual(k["th_that"], 1.5, delta=0.1)

    def test_tuong_la_hoac_sai_phia_bi_tu_choi(self):
        for kw in ({"x": 1000}, {"x": 1355, "phia_x": 1}, {"x": 1355}, {"y": 1805}, {"y": -1575, "phia_y": -1}, {"x": "abc"}):
            self.assertRaises(ValueError, pl.chon_tuong, VUONG, CFG.tags, **kw)
        self.assertEqual(pl.chon_tuong(VUONG, CFG.tags), (-1522, -2312, 1, 1))              # trang cũ: tường −x, −y

    @unittest.skipIf(MiniRacer is None, "khong co py_mini_racer – JS CHUA KIEM")
    def test_ky_vong_js_khop_py(self):
        c = MiniRacer()
        c.eval("var window = {}, __e = { addEventListener: function () {} }; var document = { getElementById: function () { return __e; } };")
        with open(os.path.join(TV, "static", "place.js"), encoding="utf-8") as fh:
            c.eval(fh.read())
        for wx, px in TX:
            for wy, py in TY:
                for th in (0, 90, 180, -90):
                    k = json.loads(c.eval("JSON.stringify(window.PlaceBox.kyVong(120, 340, %d, 192, %d, %d, %d, %d))" % (th, wx, wy, px, py)))
                    self.assertEqual([k[n] for n in pl.DO], [round(v) for v in so_do(120, 340, th, wx, px, wy, py)])

    def test_doi_chieu(self):
        do = [CA[n] for n in pl.DO]
        r = pl.doi_chieu(do, (-1522, -1575, 1, 1), (-5, 610, 2.0), VUONG, CFG.tags)
        self.assertEqual((r["qua"], r["doi"]["tuong_x"], r["doi"]["phia_x"], r["doi"]["tuong_y"], r["doi"]["ngan"]),
                         (True, 1355, -1, -1575, "tường ID4, ID5, ID10"))
        self.assertEqual(r["lech_mm"], 162)
        r = pl.doi_chieu(do, (-1522, -2312, 1, 1), (-5, 610, 2.0), VUONG, CFG.tags)          # sai cả hai trục
        self.assertEqual(r["doi"]["ngan"], "tường ID4, ID5, ID10 và tường ID3, ID9")
        r = pl.doi_chieu(do, (1355, -1575, -1, 1), (-5, 610, 2.0), VUONG, CFG.tags)
        self.assertEqual((r["qua"], r["doi"]), (False, None))
        r = pl.doi_chieu(do, (1355, -1575, -1, 1), (-5, 610, 178.0), VUONG, CFG.tags)        # đúng chỗ, ngược đầu: đổi tường không chữa được
        self.assertEqual((r["qua"], r["khac_huong"], r["doi"]), (True, True, None))
        do = so_do(0, 0, 0, -1522, 1, -2312, 1)
        for mm, dg, qua in ((pl.LECH_CAM_MM, 0, False), (pl.LECH_CAM_MM + 1, 0, True), (0, pl.LECH_CAM_DEG, False), (0, pl.LECH_CAM_DEG + 1, True)):
            self.assertEqual(pl.doi_chieu(do, (-1522, -2312), (mm, 0, dg), VUONG, CFG.tags)["qua"], qua, (mm, dg))


# ô lõm ở cả 4 phía; hai vai cùng phía −x cùng toạ độ, các phía khác mỗi vai một toạ độ
LOM = [[-1000, -1200], [-300, -1200], [-300, -2000], [300, -2000], [300, -1000], [1000, -1000], [1000, -300], [1800, -300], [1800, 300], [1100, 300],
       [1100, 1000], [300, 1000], [300, 1900], [-300, 1900], [-300, 1300], [-1000, 1300], [-1000, 300], [-1700, 300], [-1700, -300], [-1000, -300]]


class TestMoiPhong(unittest.TestCase):
    def v(self, walls, tags=None):
        return {t: [(q["v"], q["phia"]) for q in pl.cac_tuong(t, walls, tags)] for t in "xy"}

    def test_chu_nhat_dung_4_tuong(self):
        self.assertEqual(self.v(VUONG), {"x": [(-1522, 1), (1355, -1)], "y": [(-2312, 1), (1805, -1)]})
        self.assertEqual([q["ten"] for q in pl.cac_tuong("y", VUONG)], ["Tường −y (y = −2312)", "Tường +y (y = 1805)"])

    def test_chu_l(self):
        self.assertEqual(self.v(CHU_L, CFG.tags), {"x": [(-1522, 1), (240, 1), (1355, -1)], "y": [(-2312, 1), (-1577, 1), (1805, -1)]})
        self.assertEqual([q["ten"] for q in pl.cac_tuong("y", CHU_L, CFG.tags)][:2], ["Tường −y (y = −2312)", "Tường ID3, ID9 (y = −1577)"])

    def test_lom_ca_4_phia(self):
        self.assertEqual(self.v(LOM), {"x": [(-1700, 1), (-1000, 1), (-300, 1), (1800, -1), (1100, -1), (1000, -1), (300, -1)],
                                       "y": [(-2000, 1), (-1200, 1), (-1000, 1), (-300, 1), (1900, -1), (1300, -1), (1000, -1), (300, -1)]})
        for t in "xy":                                                       # chọn được mọi tường, tính đúng ở mọi tường
            for q in pl.cac_tuong(t, LOM):
                w = pl.chon_tuong(LOM, None, **{t: q["v"], "phia_" + t: q["phia"]})
                k = pl.tinh(so_do(10, 20, 90, w[0], w[2], w[1], w[3]), w, (10, 20, 90))
                self.assertEqual((k["x_that"], k["y_that"], k["sai_huong_deg"]), (10, 20, 0.0))

    def test_tuong_cham_dau_tien(self):
        p = lambda cam, walls: {t: [(q["trai"], q["phai"]) for q in ds] for t, ds in pl.tuong_cham(cam, walls).items()}       # noqa: E731
        self.assertEqual(p((0, 0, 0), VUONG), {"x": [(-1522,) * 2, (1355,) * 2], "y": [(-2312,) * 2, (1805,) * 2]})
        self.assertEqual(p((0, 0, 0), LOM), {"x": [(-1700,) * 2, (1800,) * 2], "y": [(-2000,) * 2, (1900,) * 2]})
        self.assertEqual(p((700, 700, 90), LOM), {"x": [(-1000,) * 2, (1100,) * 2], "y": [(-1000,) * 2, (1000,) * 2]})
        self.assertEqual(p((240, 0, 90), CHU_L)["y"], [(-1577, -2312), (1805, 1805)])        # hai bánh hai bên góc lõm
        self.assertEqual(p((240, 0, 0), CHU_L)["y"][0], (-1577, -1577))
        self.assertEqual(p((5000, 0, 0), VUONG)["x"], [(None, None)] * 2)

    def test_doi_chieu_moi_to_hop_chon_lech_nho_nhat(self):
        cam = (700, 700, 90)
        for x in pl.cac_tuong("x", LOM):
            for y in pl.cac_tuong("y", LOM):
                do = so_do(*cam, x["v"], x["phia"], y["v"], y["phia"])
                r = pl.doi_chieu(do, (-1700, -2000), cam, LOM)
                if (x["v"], y["v"]) == (-1700, -2000):
                    self.assertFalse(r["qua"])
                    continue
                self.assertEqual([r["doi"][k] for k in pl.TUONG_KHOA], [x["v"], x["phia"], y["v"], y["phia"]])
        gan = [[0, 0], [1000, 0], [1000, 60], [2000, 60], [2000, 2000], [0, 2000]]          # y = 0 và y = 60 đều dưới ngưỡng: lấy tường lệch ít hơn
        do = so_do(500, 500, 0, 0, 1, 60, 1)
        self.assertEqual(pl.doi_chieu(do, (0, 2000, 1, -1), (500, 500, 0), gan)["doi"]["tuong_y"], 60)


class TestLuu(NenDo):
    DUONG = {"tuong_x": 1355, "phia_x": -1, "tuong_y": -1575, "phia_y": 1}

    def camera(self, x, y, th):
        self.live(True, pose={"x": x / 1000, "y": y / 1000, "yaw": th}, conf=0.9)

    def lech(self, **kw):
        return self.lay("lech?cach=3&rong=192&" + "&".join(f"{k}={v}" for k, v in {**CA, **kw}.items()))

    def test_ca_that_goi_y_doi_tuong_roi_luu_dung(self):
        self.camera(-5, 610, 2.0)
        j = self.lech(tuong_x=-1522, phia_x=1, tuong_y=-1575, phia_y=1)
        self.assertEqual((j["x"], j["lech_mm"], j["doi"]["ngan"], j["cam"]["th"]), (-166, 162, "tường ID4, ID5, ID10", 2.0))
        sai = dict(CA, tuong_x=-1522, phia_x=1, tuong_y=-1575, phia_y=1)
        for u, diem in (("do/luu", "TUDO"), ("do/luu", "ID5"), ("do/luu", "a"), ("place/save", "TUDO")):          # mọi đường lưu đều bị chặn
            r = self.c.post("/api/" + u, json={"diem": diem, "rong": 192, "huong": 0, **sai})
            self.assertEqual((r.status_code, r.get_json()["can_xac_nhan"], r.get_json()["lech_mm"]), (409, True, 162), (u, diem))
        self.assertFalse(os.path.exists(os.path.join(self.root, NGAY)))
        self.assertTrue(self.luu("TUDO", **sai, xac_nhan=True)["ok"])
        j = self.luu("TUDO", **CA, **self.DUONG)
        self.assertTrue(j["ok"], j)
        a, b = self.rows("TUDO")
        self.assertEqual((a["phia_x"], b["phia_x"], b["phia_y"], b["tuong_x"], b["Lx"]), ("am", "duong", "am", "1355", "1358"))
        self.assertEqual((b["y_that"], b["th_that"]), ("614", "1.5"))
        self.assertEqual(do_xe.luot_moi(self.root)["that"][1], 614.0)

    def test_khong_co_camera_thi_luu_khong_hoi_va_tuong_la_bi_tu_choi(self):
        self.live(False)
        self.assertTrue(self.luu("TUDO", **CA)["ok"])
        j = self.lech()
        self.assertEqual((j["live"], j["cam"], "lech_mm" in j), (False, None, False))
        self.assertIn("không có trong bản đồ", self.luu("TUDO", **CA, tuong_x=900, phia_x=-1)["error"])

    def test_live_tat_van_so_voi_pose_localize(self):
        self.live(False)
        tv.S.pose_file = os.path.join(self.d, "pose_last.json")
        with open(tv.S.pose_file, "w", encoding="utf-8") as fh:
            json.dump({"pose": [{"t": time.time(), "x_mm": -5, "y_mm": 610, "yaw_deg": 2.0, "tags": []}]}, fh)
        self.assertTrue(self.luu("TUDO", **CA, tuong_y=-1575)["can_xac_nhan"])

    def test_mau_hieu_chuan_toi_tuong_duong(self):
        x, y = self.xy
        do = dict(zip(pl.DO, map(round, so_do(x, y, 0, 1355, -1, 1805, -1))))
        self.assertEqual(self.luu("TUDO", True, **do, tuong_x=1355, phia_x=-1, tuong_y=1805, phia_y=-1)["mau"], "dang_lay")
        (m,) = self.mau()
        self.assertEqual((m["x_that"], m["y_that"], m["th_that"], m["tuong_x"]), (x, y, 0.0, 1355))
        cot, ds = self.dong(hc.TEP)
        self.assertEqual((cot[-3:], ds[0]["phia_x"], ds[0]["phia_y"]), (["luot_do", "phia_x", "phia_y"], "duong", "duong"))

    def test_csv_cu_doc_dung_them_dong_khong_doi_so_cu(self):
        for loai, diem, kw in (("tudo", "TUDO", {}), ("tag", "ID5", {}), ("moc", "a", {"yaw": 0})):
            cu_cot = [c for c in pl._cot(loai, None) if not c.startswith("phia_")]
            p = pl.duong_dan(self.root, loai, NGAY)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            cu = dict.fromkeys(cu_cot, "") | {"gio": "00:00:01", "Lx": "1522", "Ly": "2408", "Rx": "1522", "Ry": "2216", "tuong_x": "-1522", "tuong_y": "-2312",
                                             "x_that": "0", "y_that": "0", "th_that": "0.0", "x_thuoc_mm": "0", "y_thuoc_mm": "0", "huong_thuoc_deg": "0.0",
                                             "tag": "ID5", "moc": "a", "ghi_chu": "a, b"}
            with open(p, "w", encoding="utf-8", newline="") as fh:
                w = csv.DictWriter(fh, cu_cot, extrasaction="ignore")
                w.writeheader()
                w.writerow(cu)
            (r,) = self.rows(diem)
            wall = pl.chon_tuong(VUONG, None, r["tuong_y"], r.get("phia_y"), r["tuong_x"], r.get("phia_x"))       # không có cột phía = −x, −y
            self.assertEqual(pl.tinh([r[n] for n in pl.DO], wall, (0, 0, 0))["sai_vi_tri_mm"], 0)
            self.assertTrue(self.luu(diem, **CA, **self.DUONG, **kw)["ok"])
            cot, ds = pl._doc(p)
            self.assertEqual((cot, len(ds)), (cu_cot + ["phia_x", "phia_y"], 2), loai)
            self.assertEqual({k: ds[0][k] for k in cu_cot}, {k: cu[k] for k in cu_cot})
            self.assertEqual((ds[0]["phia_x"], ds[1]["phia_x"], ds[1]["Lx"]), ("", "duong", "1358"))


if __name__ == "__main__":
    unittest.main()
