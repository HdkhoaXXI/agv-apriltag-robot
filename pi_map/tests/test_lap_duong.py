# -*- coding: utf-8 -*-
"""Tránh chướng ngại (1.6.0): hình -> ô / cạnh chặn, wavefront khớp pathfinder.h, điểm rẽ, bộ điều phối."""
import itertools
import json
import os
import random
import shutil
import subprocess
import tempfile
import unittest

import test_ctl_lotrinh as lt          # đặt đường dẫn + hàng rào phần cứng
import app as webapp
import esp_ctl
import lap_duong as L
import map_store

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def net(x0, y0, x1, y1, w=50, **kw):
    return dict({"type": "line", "points": [[x0, y0], [x1, y1]], "width_mm": w}, **kw)


O1 = net(-172.39, 545.0, -161.62, -408.58)          # hình o1 người dùng vẽ 03/12
O1_HO = net(-172, 545, -166, -300)                   # o1 rút ngắn đầu dưới: còn đường ở hàng j = 1

CPP = r"""
#include <cstdio>
#include <cstdlib>
#include <iostream>
#include <string>
#include "pathfinder.h"
int obstacleMap[MAX_GRID][MAX_GRID];
int waveMap[MAX_GRID][MAX_GRID];
int main() {
    std::string m;
    int si, sj, gi, gj;
    while (std::cin >> m >> si >> sj >> gi >> gj) {
        if ((int)m.size() != MAX_GRID * MAX_GRID) std::exit(1);
        clearObstacles();
        for (int i = 0; i < MAX_GRID; i++)
            for (int j = 0; j < MAX_GRID; j++)
                if (m[i * MAX_GRID + j] == '1') addObstacle(i, j);
        Node path[MAX_GRID * MAX_GRID]; int n = 0;
        if (!planWavefront(si, sj, gi, gj, path, n, MAX_GRID, MAX_GRID)) { std::puts("-"); continue; }
        for (int k = 0; k < n; k++) std::printf("%d,%d ", path[k].x, path[k].y);
        std::puts("");
    }
}
"""


class TestSoPathfinderH(unittest.TestCase):
    @unittest.skipIf(shutil.which("g++") is None, "khong co g++ - CHUA SO voi pathfinder.h")
    def test_wavefront_giong_het_firmware(self):
        rnd = random.Random(1612)
        o = sorted(L.O_LAP)
        ca = []
        for k in range(600):
            chan = set() if k < 100 else set(rnd.sample(o, rnd.randint(1, 25)))
            s, g = rnd.sample([c for c in o if c not in chan], 2)
            ca.append((chan, s, g))
        vao = "".join("%s %d %d %d %d\n" % ("".join("0" if (i, j) in L.O_LAP and (i, j) not in chan else "1"
                      for i in range(L.GRID) for j in range(L.GRID)), s[0], s[1], g[0], g[1]) for chan, s, g in ca)
        with tempfile.TemporaryDirectory() as d:
            src, exe = os.path.join(d, "a.cpp"), os.path.join(d, "a")
            with open(src, "w") as fh:
                fh.write(CPP)
            subprocess.run(["g++", "-std=c++17", "-DROOM_FORCE_DEFAULT", "-I", os.path.join(REPO, "ESP32_AGV", "include"), src, "-o", exe],
                           check=True)
            ra = subprocess.run([exe], input=vao, capture_output=True, text=True, check=True).stdout.splitlines()
        self.assertEqual(len(ra), len(ca))
        for (chan, s, g), dong in zip(ca, ra):
            py = L.wavefront(s, g, lambda c: c not in L.O_LAP or c in chan)
            cpp = None if dong == "-" else [tuple(map(int, t.split(","))) for t in dong.split()]
            self.assertEqual(py, cpp, (sorted(chan), s, g))


class TestHinhHoc(unittest.TestCase):
    def test_luoi_khop_lop_ghi(self):
        self.assertEqual((L.X0_MM, L.Y0_MM, L.CELL_MM, L.I_MIN, L.I_MAX, L.J_MIN, L.J_MAX),
                         (esp_ctl.X0_MM, esp_ctl.Y0_MM, esp_ctl.CELL_MM, esp_ctl.I_MIN, esp_ctl.I_MAX,
                          esp_ctl.J_MIN, esp_ctl.J_MAX))
        self.assertEqual(len(L.O_LAP), 54)

    def test_cau_hinh_va_ban_kinh(self):
        self.assertEqual(L.doc_cau_hinh(), (150, 50))
        self.assertEqual(L.BanDoChan([], *L.doc_cau_hinh()).r(25), 225)
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "c.json")
            for sai in ({}, {"ban_kinh_xe_mm": -1, "le_mm": 50}, {"ban_kinh_xe_mm": 150, "le_mm": "50"}):
                with open(p, "w") as fh:
                    json.dump(sai, fh)
                with self.assertRaises(ValueError):
                    L.doc_cau_hinh(p)

    def test_o1_ban_kinh_225(self):
        bd = L.BanDoChan([O1])
        self.assertEqual(sorted(bd.o), [(4, j) for j in range(2, 6)] + [(5, j) for j in range(1, 7)])
        self.assertEqual(bd.canh, set())
        self.assertIsNone(bd.duong((4, 4), (6, 3)))
        self.assertIsNone(bd.duong((3, 4), (6, 3)))          # cột i = 5 kín: bản đồ bị cắt đôi

    def test_an_van_chan_va_hinh_dac(self):
        self.assertEqual(L.BanDoChan([dict(O1, an=True)]).o, L.BanDoChan([O1]).o)
        vuong = {"type": "rect", "points": [[-900, -600], [200, 600]], "width_mm": 1}
        self.assertIn((4, 3), L.BanDoChan([vuong]).o)        # giữa hình, xa mọi cạnh hơn r
        ho = {"type": "poly", "points": [[-900, -600], [200, -600], [200, 600], [-900, 600]], "width_mm": 1,
              "closed": False}
        self.assertNotIn((4, 3), L.BanDoChan([ho]).o)
        self.assertIn((4, 3), L.BanDoChan([dict(ho, closed=True)]).o)

    def test_net_manh_giua_hai_tam_chan_canh(self):
        x = -510                                              # giữa tâm cột 3 (-635) và cột 4 (-385)
        bd = L.BanDoChan([net(x, -2000, x, 2000, w=1)], ban_kinh=50, le=0)
        self.assertEqual(bd.o, set())
        self.assertEqual(bd.canh, {frozenset(((3, j), (4, j))) for j in range(1, 7)})
        self.assertIsNone(bd.duong((3, 3), (4, 3)))

    def test_duong_ne_va_diem_re(self):
        bd = L.BanDoChan([O1_HO])
        d = bd.duong((3, 4), (6, 3))
        self.assertTrue(d and not set(d) & bd.o)
        diem = [(3, 4)] + L.diem_re(d)
        for a, b in zip(diem, diem[1:]):                      # luôn cùng hàng hoặc cùng cột
            self.assertTrue(a[0] == b[0] or a[1] == b[1], diem)
        self.assertEqual(diem[-1], (6, 3))
        self.assertTrue(any(c[1] == 1 for c in diem), diem)
        # mọi đoạn thẳng giữa hai điểm rẽ cách hình >= r
        for a, b in zip(diem, diem[1:]):
            self.assertGreaterEqual(L.cach_hai_doan(L.tam(a), L.tam(b), (-172, 545), (-166, -300)), 225)

    def test_goto_cung_hang_trong_vung_trong_la_duong_thang(self):
        """Cơ sở của điểm rẽ: không có vật cản (firmware) thì hai ô cùng hàng / cột chỉ có một đường, thẳng."""
        for a, b in itertools.permutations(sorted(L.O_LAP), 2):
            if a[0] != b[0] and a[1] != b[1]:
                continue
            d = L.wavefront(a, b, lambda c: c not in L.O_LAP)
            self.assertEqual(len(d), abs(a[0] - b[0]) + abs(a[1] - b[1]) + 1)
            self.assertTrue(all(c[0] == a[0] for c in d) if a[0] == b[0] else all(c[1] == a[1] for c in d))

    def test_ke_hoach_ve_tam_truoc(self):
        bd = L.BanDoChan([O1_HO])
        x, y = L.tam((3, 4))
        self.assertEqual(L.ke_hoach(bd, x + 20, y, (3, 6))[0], [(3, 6)])
        self.assertEqual(L.ke_hoach(bd, x + 90, y, (3, 6))[0], [(3, 4), (3, 6)])
        self.assertEqual(L.ke_hoach(bd, x + 90, y, (3, 6), vua_toi=(3, 4))[0], [(3, 6)])   # không lặp mãi
        self.assertEqual(L.ke_hoach(bd, x, y, (3, 4))[0], [(3, 4)])
        diem, duong, why = L.ke_hoach(bd, *L.tam((5, 4)), (3, 4))          # ô xe đứng bị chặn: vẫn đi RA
        self.assertEqual((why, duong[0], diem[0], duong[-1]), ("", (5, 4), duong[1], (3, 4)))
        self.assertFalse(any(c in bd.o for c in duong[1:]))
        self.assertIn("đích", L.ke_hoach(bd, x, y, (5, 4))[2])


class NeBase(lt.CsvBase):
    HINH = [O1_HO]

    def setUp(self):
        super().setUp()
        self.hinh = list(self.HINH)
        self.route.attach_obstacles(lambda ban_do: self.hinh)
        self.xe((3, 4))

    def xe(self, o, dx=0, dy=0, loc=1):
        x, y = L.tam(o)
        self.state.apply({"kind": "ODO", "t_ms": 1, "x_mm": x + dx, "y_mm": y + dy, "th_mrad": 0.0})
        self.state.apply({"kind": "STA", "mode": "IDLE", "loc": loc})

    def di(self, cells, **kw):
        return self.route.start_route("w1", [{"i": i, "j": j} if len(c) == 2 else
                                             {"i": i, "j": j, "xoay": c[2]} for c in cells
                                             for i, j in [c[:2]]], **kw)

    def toi_goto(self, dx=5):
        """Xe chạy rồi tới đúng đích của GOTO gần nhất."""
        x, y = self.gotos()[-1]
        self.t += 0.5
        self.state.apply({"kind": "STA", "mode": "RUN", "loc": 1})
        self.step()
        self.t += 0.5
        self.state.apply({"kind": "ODO", "t_ms": 1, "x_mm": x + dx, "y_mm": y, "th_mrad": 0.0})
        self.frame("EVT", 1000, "PATH_DONE", x + dx, y, 0, dx)
        self.state.apply({"kind": "STA", "mode": "DONE", "loc": 1})
        self.step()

    def o_goto(self):
        return [L.o_cua(*xy) for xy in self.gotos()]


class TestDieuPhoi(NeBase):
    def test_goto_lan_luot_qua_diem_re_va_xoay_chi_o_moc(self):
        r = self.di([(6, 3, 90)])
        self.assertTrue(r["ok"], r)
        bd = L.BanDoChan(self.hinh)
        diem = L.diem_re(bd.duong((3, 4), (6, 3)))
        self.assertGreater(len(diem), 1)
        for _ in diem:
            self.assertNotIn("TURN", self.link.names())
            self.toi_goto()
        self.assertEqual(self.o_goto(), diem)
        self.assertEqual(self.link.names(), ["GOTO"] * len(diem) + ["TURN"])
        su = [x["su_kien"] for x in self.rows()]
        self.assertEqual((su.count("GUI_GOTO_RE"), su.count("TOI_RE"), su.count("TOI")), (len(diem) - 1,
                                                                                        len(diem) - 1, 1))

    def test_khong_co_duong_thi_khong_gui_gi(self):
        self.hinh = [O1]
        r = self.di([(6, 3)])
        self.assertEqual((r["ok"], r["ma_loi"]), (False, "CHAN"))
        self.assertIn("không có đường", r["info"])
        self.assertIn("KHÔNG chạy", self.notes()[-1])
        self.zero_bytes()

    def test_chang_sau_khong_co_duong_cung_khong_chay(self):
        self.hinh = [O1]
        r = self.di([(2, 4), (6, 4)])
        self.assertIn("a→b", r["info"])
        self.zero_bytes()

    def test_thieu_vi_tri_chua_dinh_vi_tep_hong_thi_khong_chay(self):
        self.t += 5                                           # $ODO cũ
        self.assertIn("$ODO", self.di([(3, 6)])["info"])
        self.xe((3, 4), loc=0)
        self.assertIn("định vị", self.di([(3, 6)])["info"])
        self.xe((3, 4))

        def hong(ban_do):
            raise ValueError("hong")
        self.route.attach_obstacles(hong)
        self.assertEqual(self.di([(3, 6)])["ma_loi"], "CHAN")
        self.assertEqual(self.route.di_ngay("w1", 3, 6)["ma_loi"], "CHAN")
        self.zero_bytes()

    def test_sua_hinh_ap_dung_tu_goto_ke(self):
        self.di([(6, 3)])
        self.hinh = [O1]                                      # đóng lối trong lúc đang đi đoạn đầu
        self.toi_goto()
        self.assertEqual(len(self.gotos()), 1)
        self.assertFalse(self.snap()["chay"])
        self.assertIn("không đi tiếp được", self.snap()["ly_do"])

    def test_di_ngay_khong_dung_danh_sach(self):
        self.assertTrue(self.route.add_point(2, 2)["ok"])
        truoc = self.route.points()["diem"]
        r = self.route.di_ngay("w1", 6, 3)
        self.assertTrue(r["ok"], r)
        self.assertTrue(self.snap()["ngay"])
        while self.snap()["chay"]:
            self.toi_goto()
        self.assertGreater(len(self.gotos()), 1)
        self.assertEqual(L.o_cua(*self.gotos()[-1]), (6, 3))
        self.assertEqual(self.route.points()["diem"], truoc)
        self.assertEqual(self.files(), [])                    # "Đi ngay" không ghi CSV

    def test_di_ngay_khong_co_hinh_nhu_cu(self):
        self.hinh = []
        self.t += 5                                           # không cần vị trí khi không có hình
        self.assertTrue(self.route.di_ngay("w1", 6, 3)["ok"])
        self.assertFalse(self.snap()["chay"])
        self.assertEqual(self.o_goto(), [(6, 3)])

    def test_moc_trong_o_chan_bao_khi_them(self):
        r = self.route.add_point(5, 4)
        self.assertEqual((r["ok"], r["ma_loi"]), (False, "CHAN"))
        self.assertEqual(self.route.points()["diem"], [])

    def pause(self, dx, dy):
        x, y = L.tam((3, 4))
        self.t += 0.5
        self.state.apply({"kind": "ODO", "t_ms": 1, "x_mm": x + dx, "y_mm": y + dy, "th_mrad": 0.0})
        self.state.apply({"kind": "STA", "mode": "PAUSE", "loc": 1})
        self.step()

    def test_go_trong_60_mm_thi_gui(self):
        self.di([(3, 6)])                                     # đoạn thẳng đứng từ tâm (3, 4)
        self.pause(40, 100)
        self.assertTrue(self.route.command("GO", "w1")["ok"])
        self.assertEqual(self.link.names(), ["GOTO", "GO"])

    def test_go_lech_hon_60_mm_tu_choi_va_huy(self):
        self.di([(3, 6)])
        self.pause(90, 100)
        for _ in range(2):                                    # bấm lại sau khi đã huỷ vẫn không cho
            r = self.route.command("GO", "w1")
            self.assertEqual((r["ok"], r["ma_loi"]), (False, "LECH"))
        self.assertIn("lệch", r["info"])
        self.assertFalse(self.snap()["chay"])
        self.assertEqual(self.link.names(), ["GOTO"])
        self.route.command("STOP", "w1")                      # ESP bỏ đường cũ: hết chặn
        self.watch.khoa = False
        self.assertTrue(self.route.command("GO", "w1")["ok"])

    def test_xem_truoc(self):
        self.route.add_point(6, 3)
        d = self.route.xem_truoc("default")
        self.assertEqual((d["loi"], d["ban_kinh_mm"], d["le_mm"]), ("", 150, 50))
        self.assertIn([5, 4], d["o"])
        self.assertEqual((d["chang"][0]["o"][0], d["chang"][-1]["o"][-1]), ([3, 4], [6, 3]))


class TestApp(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        old = map_store.USER_DIR
        map_store.USER_DIR = type(old)(self.tmp.name)
        self.addCleanup(setattr, map_store, "USER_DIR", old)

    def test_hinh_chan_va_tep_hong(self):
        self.assertEqual(webapp.hinh_chan("default"), [])
        map_store.save_obstacles("default", map_store.check_shapes([O1]), 1)
        self.assertEqual(len(webapp.hinh_chan("default.json")), 1)
        map_store._obstacle_file("default").write_text("{hong")
        with self.assertRaises(ValueError):
            webapp.hinh_chan("default")
        with self.assertRaises(ValueError):
            webapp.hinh_chan("khong_co")

    def test_api_plan_va_chay_that_co_gan_bo_ne(self):
        map_store.save_obstacles("default", map_store.check_shapes([O1]), 1)
        d = webapp.app.test_client().get("/api/plan/default.json").get_json()
        self.assertEqual((len(d["o"]), d["loi"]), (10, ""))
        with open(os.path.join(REPO, "pi_map", "app.py"), encoding="utf-8") as fh:
            self.assertIn("_route().attach_obstacles(hinh_chan)", fh.read())


if __name__ == "__main__":
    unittest.main()
