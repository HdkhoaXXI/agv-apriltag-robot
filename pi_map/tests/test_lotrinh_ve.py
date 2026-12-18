# -*- coding: utf-8 -*-
"""1.6.2: đường dự kiến khớp bộ lập đường, mô phỏng, đường xe đã đi (phía máy chủ)."""
import itertools
import math
import os
import re
import unittest

import test_lap_duong as ld
import app as webapp
import lap_duong as L
import mo_phong as M

REPO = ld.REPO


def hang(ten, tep="config.h"):
    with open(os.path.join(REPO, "ESP32_AGV", "include", tep), encoding="utf-8") as fh:
        return float(re.search(r"\b%s\s*=\s*([0-9.]+)" % ten, fh.read()).group(1))


class TestDuongVaMoPhong(unittest.TestCase):
    def test_hang_so_khop_firmware(self):
        self.assertEqual((M.V_MM_S, M.GIA_TOC, M.W_MAX, M.LECH_HUONG, M.LANG_S * 1000),
                         (hang("V_MAX_M_S") * 1000, hang("MOVE_ACC_MM_S2"), hang("W_MAX_RAD_S"),
                          hang("FOLLOW_AIM_TOL_RAD"), hang("MOVE_SETTLE_MS")))
        self.assertEqual(M.B_MM, hang("WHEEL_BASE_MM", "board_new.h"))

    def test_duong_thuc_khong_hinh_la_duong_firmware(self):
        bd = L.BanDoChan([])
        for a, b in itertools.permutations(sorted(L.O_LAP), 2):
            self.assertEqual(M.duong_thuc(bd, a, b), L.wavefront(a, b, lambda c: c not in L.O_LAP), (a, b))

    def test_duong_thuc_ne_dung_nhu_bo_dieu_phoi(self):
        bd = L.BanDoChan([ld.O1_HO])
        d = M.duong_thuc(bd, (3, 4), (6, 3))
        self.assertFalse(set(d) & bd.o)
        self.assertTrue(all(abs(a[0] - b[0]) + abs(a[1] - b[1]) == 1 for a, b in zip(d, d[1:])))
        c, diem = (3, 4), []
        while c != (6, 3):                       # đúng cách _send_leg lập lại ở mỗi điểm rẽ
            c = L.ke_hoach(bd, *L.tam(c), (6, 3), c)[0][0]
            diem.append(c)
        self.assertEqual(L.diem_re(d), diem)
        self.assertIsNone(M.duong_thuc(L.BanDoChan([ld.O1]), (3, 4), (6, 3)))

    def test_mo_phong_quay_thang_xoay_lap(self):
        bd = L.BanDoChan([])
        mocs = [((6, 4), 0), ((6, 6), 90), ((6, 4), 0)]
        x, y = L.tam((6, 4))
        r = M.mo_phong(bd, False, mocs, x, y, 0.0)
        self.assertEqual(r["loi"], "")
        v1 = [(b["loai"], b["moc"], b["het"]) for b in r["vong1"]]
        self.assertEqual(v1, [("dung", 0, True), ("quay", 1, False), ("thang", 1, False), ("xoay", 1, True),
                              ("quay", 2, False), ("thang", 2, True)])
        thang = r["vong1"][2]
        self.assertAlmostEqual(thang["t"], 500 / 140 + 140 / 300 + 0.5, places=2)
        xoay = r["vong1"][3]
        self.assertAlmostEqual(xoay["h1"] - xoay["h0"], math.pi / 2)
        self.assertEqual((r["lap"][0]["loai"], r["lap"][0]["t"]), ("dung", M.NGHI_S))
        self.assertEqual(r["lap"][-1]["moc"], 2)
        self.assertEqual(M.mo_phong(bd, False, mocs[:2], x, y, 0.0)["lap"], [])
        self.assertIn("không có đường", M.mo_phong(L.BanDoChan([ld.O1]), True, [((3, 4), 0), ((6, 3), 0)],
                                                   *L.tam((3, 4)), 0.0)["loi"])


class TestMayChu(ld.NeBase):
    def test_xem_truoc_tung_chang_va_mo_phong(self):
        for c in ((6, 3), (3, 6)):
            self.route.add_point(*c)
        d = self.route.xem_truoc("default")
        self.assertEqual([(c["tu"], c["toi"]) for c in d["chang"]], [("xe", "a"), ("a", "b")])
        bd = L.BanDoChan(self.hinh)
        self.assertEqual(d["chang"][0]["o"], [list(c) for c in M.duong_thuc(bd, (3, 4), (6, 3))])
        self.assertEqual((d["mp"]["loi"], d["mp"]["xuat_phat"]), ("", "vị trí xe thật"))
        self.assertEqual(d["mp"]["diem"], self.route.points()["diem"])
        self.hinh = [ld.O1]
        d = self.route.xem_truoc("default")
        self.assertEqual([c["o"] is None for c in d["chang"]], [True, True])
        self.assertIn("không có đường", d["loi"])
        self.assertTrue(d["mp"]["loi"])
        self.zero_bytes()

    def test_khong_hinh_van_co_duong_va_khong_can_vi_tri(self):
        self.hinh = []
        self.t += 10
        for c in ((2, 2), (4, 3)):
            self.route.add_point(*c)
        d = self.route.xem_truoc("default")
        self.assertEqual([(c["tu"], c["toi"], c["o"]) for c in d["chang"]],
                         [("a", "b", [[2, 2], [3, 2], [4, 2], [4, 3]])])
        self.assertIn("giả định", d["mp"]["xuat_phat"])
        self.zero_bytes()

    def odo(self, x, y):
        self.t += 0.2
        self.state.apply({"kind": "ODO", "t_ms": 1, "x_mm": x, "y_mm": y, "th_mrad": 0.0})
        self.route.heartbeat("w1")
        self.route.tick()

    def test_duong_xe_chay_ghi_theo_luot(self):
        self.odo(0, 0)
        self.assertEqual(self.route.vet(0, 0)["diem"], [])       # chưa chạy lộ trình: không ghi
        self.xe((3, 4))
        self.di([(3, 6)])
        for y in (200, 205, 300, 700):                          # 205: dưới 10 mm; 700: nhảy
            self.odo(-635, y)
        v = self.route.vet(0, 0)
        self.assertEqual(v["diem"], [[-635, 125, 0], [-635, 200, 0], [-635, 300, 0], [-635, 700, 1]])
        self.assertEqual(self.route.vet(v["lan"], 3)["diem"], [[-635, 700, 1]])
        self.route.cancel("thử")
        self.odo(0, 0)
        self.assertEqual(len(self.route.vet(0, 0)["diem"]), 4)   # giữ sau khi xong, không ghi thêm
        self.xe((3, 4))
        time_lan = v["lan"]
        import time as _t
        _t.sleep(0.01)
        self.di([(3, 5)])
        moi = self.route.vet(time_lan, 4)
        self.assertEqual((moi["lan"] != time_lan, moi["tu"], len(moi["diem"])), (True, 0, 1))


class TestApiTrack(unittest.TestCase):
    def test_tat_dieu_khien_tra_rong(self):
        cu, webapp.CTL = webapp.CTL, None
        self.addCleanup(setattr, webapp, "CTL", cu)
        self.assertEqual(webapp.app.test_client().get("/api/track").get_json(), {"lan": 0, "tu": 0, "diem": []})


if __name__ == "__main__":
    unittest.main()
