# -*- coding: utf-8 -*-
"""Bộ điều phối LỘ TRÌNH (`ctl_lotrinh`) – CHỈ máy chủ AF_UNIX giả, đồng hồ giả, không luồng nền."""
import unittest
from unittest import mock

import csv
import json
import pathlib
import threading
import time

import test_esp_ctl as goc          # FakeLink + nohw.install()

import tests  # noqa: F401, E402  (cô lập trạng thái máy thật)
import app as webapp
import quyen_thu
import ctl_csv
import ctl_lotrinh
import ctl_watch
import esp_ctl
import esp_frames
import live_state
import map_store
from agvlink import protocol

A, B, C = (6, 4), (8, 4), (8, 6)
XY = {c: esp_ctl.cell_center(*c) for c in (A, B, C)}
WHITE = {"GOTO", "GO", "PAUSE", "STOP", "TURN"}


def M(*cells):
    """Mốc trên dây / trên đĩa: dict {"i", "j"}."""
    return [{"i": i, "j": j} for i, j in cells]


class RouteBase(goc.Base):
    def setUp(self):
        super().setUp()
        self.t = 100.0
        clock = lambda: self.t
        self.state = live_state.LiveState(clock=clock)
        self.watch = ctl_watch.Deadman(self.ctl, self.state, clock=clock)
        self.watch.khoa = False              # mặc định khoá (TestKhoa)
        self.route = self.watch.route = ctl_lotrinh.LoTrinh(self.watch, self.state, esp_ctl.cell_center,
                                                          clock=clock)

    def tearDown(self):
        self.assertTrue(set(self.link.names()) <= WHITE, self.link.names())

    def frame(self, *f):
        fr = esp_frames.parse_line(protocol.build(*f).strip())
        self.assertIsNotNone(fr, f)
        self.state.apply(fr)

    def sta(self, mode):
        self.state.apply({"kind": "STA", "mode": mode})

    def evt_done(self, cell, dx=20):
        x, y = XY[cell]
        self.frame("EVT", 1000, "PATH_DONE", x + dx, y, 0, dx)

    def step(self, dt=0.5, hb=True):
        self.t += dt
        if hb:
            self.route.heartbeat("w1")
            self.watch.heartbeat("w1")
        self.route.tick()
        self.watch.tick()

    def go(self, *cells):
        return self.route.start_route("w1", [tuple(c) for c in (cells or (A, B, C))])

    def run_leg(self):
        self.t += 0.5
        self.sta("RUN")
        self.step()

    def arrive(self, cell):
        self.t += 0.5
        self.evt_done(cell)
        self.sta("DONE")
        self.step()

    def gotos(self):
        return [(int(f[2]), int(f[3])) for f in self.link.frames() if f[0] == "GOTO"]

    def snap(self):
        return self.route.snapshot()


class TestThuTu(RouteBase):
    def test_su_kien_bat_dau_lo_trinh(self):
        mo = ctl_lotrinh.mo_ta_lo_trinh
        pts = [{"i": 6, "j": 4}, {"i": 8, "j": 4, "xoay": 180}, {"i": 6, "j": 4, "xoay": -90}]
        self.assertEqual(mo(pts, 1), "a→b(+180°)→c(-90°), 1 vòng")
        self.assertEqual(mo(pts[:2], 3), "a→b(+180°), 3 vòng")
        self.assertEqual(mo(pts[:2], ctl_lotrinh.LIEN_TUC), "a→b(+180°), lặp liên tục")
        self.assertTrue(self.go()["ok"])
        n = self.snap()["su_kien"][-1]
        self.assertEqual((n["text"], n["bad"]), ("Bắt đầu lộ trình a→b→c, 1 vòng", False))

    def test_gui_dung_thu_tu_va_ket_thuc(self):
        self.assertTrue(self.go()["ok"])
        self.assertEqual(self.gotos(), [XY[A]])
        for k, cell in enumerate((A, B, C)):
            self.run_leg()
            self.assertEqual(len(self.gotos()), k + 1)
            self.arrive(cell)
        self.assertEqual(self.gotos(), [XY[A], XY[B], XY[C]])
        s = self.snap()
        self.assertEqual((s["chay"], s["xong"], s["da_toi"], s["ly_do"]), (False, True, 3, ""))
        self.assertEqual([e["ten"] for e in s["log"]], ["GOTO a (6, 4)", "GOTO b (8, 4)", "GOTO c (8, 6)"])
        self.assertEqual(self.link.names(), ["GOTO"] * 3)

    def test_chi_gui_chang_ke_sau_path_done_va_done(self):
        self.go()
        self.run_leg()
        for _ in range(4):                                    # đang chạy lâu: không gửi gì
            self.sta("RUN")
            self.step()
        self.evt_done(A)                                      # PATH_DONE nhưng $STA còn RUN
        self.step()
        self.assertEqual(len(self.gotos()), 1)
        self.t += 0.1
        self.sta("DONE")
        self.step()
        self.assertEqual(len(self.gotos()), 2)
        # DONE của chặng trước vẫn còn trên đường: không được coi là chặng B đã tới
        self.t += 0.5
        self.sta("DONE")
        self.step(0.1)
        self.assertEqual((len(self.gotos()), self.snap()["da_toi"]), (2, 1))

    def test_done_khong_co_path_done_thi_huy(self):
        self.go()
        self.run_leg()
        for _ in range(6):
            self.sta("DONE")
            self.step()
        self.assertIn("không thấy PATH_DONE", self.snap()["ly_do"])
        self.assertEqual(len(self.gotos()), 1)

    def test_path_done_xa_diem_dang_toi_thi_huy(self):
        self.go()
        self.run_leg()
        self.arrive(C)
        self.assertEqual((self.snap()["chay"], len(self.gotos())), (False, 1))


class TestTamDungHuy(RouteBase):
    def test_pause_tam_dung_go_chay_tiep(self):
        self.go()
        self.run_leg()
        self.assertTrue(self.route.command("PAUSE", "w1")["ok"])
        for _ in range(8):
            self.sta("PAUSE")
            self.step()
        s = self.snap()
        self.assertEqual((s["chay"], s["tam_dung"], len(self.gotos())), (True, True, 1))
        self.assertTrue(self.route.command("GO", "w1")["ok"])
        self.run_leg()
        self.assertFalse(self.snap()["tam_dung"])
        self.arrive(A)
        self.assertEqual(self.link.names(), ["GOTO", "PAUSE", "GO", "GOTO"])

    def check_huy(self, ly_do):
        """Đã huỷ: dù xe sau đó báo tới đích cũng không gửi thêm GOTO nào."""
        s = self.snap()
        self.assertEqual((s["chay"], s["xong"]), (False, False))
        self.assertIn(ly_do, s["ly_do"])
        n = len(self.gotos())
        self.sta("RUN")
        self.step()
        self.arrive(A)
        self.assertEqual(len(self.gotos()), n)

    def test_stop_web_huy_va_la_lenh_cuoi(self):
        self.go()
        self.run_leg()
        self.route.command("STOP", "w1")
        self.check_huy("STOP")
        self.assertEqual(self.link.names(), ["GOTO", "STOP"])

    def test_stop_huy_ca_khi_khong_duoc_ack(self):
        self.go()
        self.link.mute = True
        self.route.command("STOP", "w1")
        self.link.mute = False
        self.check_huy("STOP")

    def test_idle_do_stop_ngoai_web_huy(self):
        self.go()
        self.run_leg()
        self.t += 0.5
        self.sta("IDLE")
        self.step()
        self.check_huy("STOP")

    def test_nak_goto_chang_dau(self):
        self.link.nak["GOTO"] = "NOPATH"
        self.assertEqual(self.go()["ma_loi"], "NOPATH")
        self.link.nak = {}
        self.check_huy("NAK NOPATH")

    def test_nak_goto_chang_sau(self):
        self.go()
        self.run_leg()
        self.link.nak["GOTO"] = "STATE"
        self.arrive(A)
        self.check_huy("điểm b bị NAK STATE")
        self.assertEqual(self.snap()["da_toi"], 1)

    def test_nak_go_cua_web_va_nak_nghe_duoc(self):
        self.go()
        self.link.nak["GO"] = "STATE"
        self.route.command("GO", "w1")
        self.check_huy("GO bị NAK")
        self.link.nak = {}
        for cmd in ("GOTO", "GO", "STOP"):                   # chương trình khác bị NAK
            self.go()
            self.frame("NAK", 7, cmd, "STATE")
            self.step()
            self.check_huy("ESP trả NAK %s STATE" % cmd)

    def test_pause_hai_lan_khong_mat_lo_trinh(self):
        self.go()
        self.run_leg()
        self.assertTrue(self.route.command("PAUSE", "w1")["ok"])
        self.sta("PAUSE")
        self.link.nak["PAUSE"] = "STATE"
        self.assertEqual(self.route.command("PAUSE", "w1")["ma_loi"], "STATE")
        self.frame("NAK", 8, "PAUSE", "STATE")               # cùng NAK đó nghe được ở lớp đọc
        self.step()
        s = self.snap()
        self.assertEqual((s["chay"], s["ly_do"]), (True, ""))
        self.link.nak = {}
        self.assertTrue(self.route.command("GO", "w1")["ok"])
        self.run_leg()
        self.arrive(A)
        self.assertEqual(self.link.names(), ["GOTO", "PAUSE", "PAUSE", "GO", "GOTO"])

    def test_nak_pose_cua_dinh_vi_khong_tinh(self):
        self.go()
        self.run_leg()
        self.frame("NAK", 9, "POSE", "STATE")
        self.step()
        self.assertTrue(self.snap()["chay"])

    def test_goto_khong_duoc_ack_huy_khong_gui_lai(self):
        self.link.mute = True
        self.assertEqual(self.go()["ma_loi"], "TIMEOUT")
        self.link.mute = False
        self.check_huy("CÓ THỂ đang chạy")
        self.assertEqual(self.link.names(), ["GOTO"])

    def test_mat_nhip_song_khi_run_huy_va_pause_mot_lan(self):
        self.go()
        self.run_leg()
        for _ in range(12):
            self.sta("RUN")
            self.step(hb=False)
        self.check_huy("mất nhịp sống")
        self.assertEqual(self.link.names(), ["GOTO", "PAUSE"])

    def test_mat_nhip_song_khi_dang_pause_van_huy(self):
        self.go()
        for _ in range(8):
            self.sta("PAUSE")
            self.step(hb=False)
        self.check_huy("mất nhịp sống")
        self.assertEqual(self.link.names(), ["GOTO"])

    def test_chang_ke_khong_lam_moi_nhip_song(self):
        self.go()
        self.run_leg()                                       # nhịp cuối ở đây
        self.t += 2.0
        self.evt_done(A)
        self.sta("DONE")
        self.step(0.1, hb=False)                             # 2,1 s im: còn trong hạn, gửi chặng B
        self.assertEqual(len(self.gotos()), 2)
        self.sta("RUN")
        self.step(1.0, hb=False)                             # 3,1 s kể từ nhịp thật
        self.assertEqual(self.link.names()[-1], "PAUSE")
        self.assertFalse(self.snap()["chay"])

    def test_huy_khi_xe_chay_gui_pause_truoc_roi_huy(self):
        self.go()
        self.run_leg()
        seen, goc_exec = [], self.watch.execute

        def spy(name, *a, **kw):
            seen.append((name, self.route.active()))         # lúc gửi PAUSE lộ trình CHƯA huỷ
            return goc_exec(name, *a, **kw)

        self.watch.execute = spy
        huy, res = self.route.user_cancel("w1")
        self.watch.execute = goc_exec
        self.assertEqual((huy, res["ok"], seen), (True, True, [("PAUSE", True)]))
        self.check_huy("Huỷ lộ trình")
        self.assertEqual(self.link.names(), ["GOTO", "PAUSE"])

    def test_huy_ngay_sau_goto_khi_sta_chua_kip_run_van_pause(self):
        self.sta("DONE")
        self.go()
        self.sta("DONE")                                     # khung cũ, chưa phản ánh GOTO
        self.assertIsNotNone(self.route.user_cancel("w1")[1])
        self.assertEqual(self.link.names(), ["GOTO", "PAUSE"])

    def test_huy_khi_sta_cu_thi_van_pause(self):
        self.go()
        self.run_leg()
        self.sta("PAUSE")
        self.t += 5.0                                        # mất khung: không chắc
        self.assertIsNotNone(self.route.user_cancel("w1")[1])

    def test_huy_khi_xe_da_dung_khong_gui_gi(self):
        self.go()
        self.run_leg()
        self.t += 0.5
        self.sta("PAUSE")
        self.assertEqual(self.route.user_cancel("w1"), (True, None))
        self.check_huy("Huỷ lộ trình")
        self.assertEqual(self.link.names(), ["GOTO"])
        self.assertEqual(self.route.user_cancel("w1"), (False, None))     # không còn lộ trình

    def test_huy_ma_pause_khong_duoc_ack_van_huy_va_bao_lai(self):
        self.go()
        self.run_leg()
        self.link.mute = True
        huy, res = self.route.user_cancel("w1")
        self.link.mute = False
        self.assertEqual((huy, res["ok"], res["ma_loi"]), (True, False, "TIMEOUT"))
        self.check_huy("Huỷ lộ trình")

    def test_boot_va_fault(self):
        for fr, why in ((lambda: self.state.apply({"kind": "BOOT"}), "khởi động"),
                        (lambda: self.sta("FAULT"), "FAULT")):
            self.go()
            self.t += 0.5
            fr()
            self.step()
            self.assertIn(why, self.snap()["ly_do"])

    def test_dang_chay_thi_khong_nhan_goto_don_hay_lo_trinh_moi(self):
        self.go()
        self.assertEqual(self.route.command("GOTO", "w2", *XY[C])["ma_loi"], "LO_TRINH")
        self.assertEqual(self.route.start_route("w2", [C])["ma_loi"], "LO_TRINH")
        self.assertEqual(self.link.names(), ["GOTO"])


class TestApiLoTrinh(RouteBase):
    def setUp(self):
        super().setUp()
        old = webapp.CTL
        webapp.CTL = self.watch
        self.addCleanup(setattr, webapp, "CTL", old)
        self.c = quyen_thu.may()

    def post(self, path, body, ip="127.0.0.1"):
        return self.c.post("/api/ctl/" + path, json=body, environ_base={"REMOTE_ADDR": ip})

    def test_kiem_diem(self):
        ok = [[6, 4], [8, 4], [6, 4]]
        for diem in (None, [], [[0, 4]], [[6, 4], [6, 4]], [[6, 4, 1]], [["6", 4]], "x", [[6, 4], [8, 4]] * 13 + [[6, 4]]):
            self.assertEqual(self.post("route", {"cid": "w1", "diem": diem}).status_code, 400, diem)
        self.c.environ_base.pop("HTTP_X_AGV_CID")
        self.assertEqual(self.post("route", {"diem": ok}).status_code, 423)          # thiếu cid: không có quyền
        self.zero_bytes()
        self.assertEqual(len(ctl_lotrinh.check_points([[6, 4], [8, 4]] * 13, esp_ctl.cell_center)[0]), 26)

    def test_ip_la_403_va_khong_gui(self):
        for path in ("route", "route_cancel"):
            self.assertEqual(self.post(path, {"cid": "w1", "diem": [[6, 4]]}, ip="192.168.1.5").status_code, 403)
        self.zero_bytes()

    def test_chay_huy_gui_pause_va_trang_thai_trong_live(self):
        r = self.post("route", {"cid": "w1", "diem": [[6, 4], [8, 4]]}).get_json()
        self.assertTrue(r["ok"] and r["lo_trinh"]["chay"], r)
        self.assertTrue(webapp.ctl_info(True)["lo_trinh"]["chay"])
        r = self.post("route_cancel", {"cid": "w1"}).get_json()
        self.assertEqual((r["huy"], r["lo_trinh"]["chay"], r["pause"]["ok"]), (True, False, True))
        self.assertEqual(self.link.names(), ["GOTO", "PAUSE"])

    def test_stop_qua_api_huy_lo_trinh(self):
        self.post("route", {"cid": "w1", "diem": [[6, 4], [8, 4]]})
        self.post("stop", {"cid": "w1"})
        self.assertFalse(self.route.active())
        self.assertEqual(self.link.names(), ["GOTO", "STOP"])


class StoreBase(RouteBase):
    """Đĩa thật nhưng trong thư mục tạm (không bao giờ ghi ~/agv_maps)."""

    def setUp(self):
        super().setUp()
        old = map_store.USER_DIR
        map_store.USER_DIR = pathlib.Path(self.tmp.name) / "maps"
        self.addCleanup(setattr, map_store, "USER_DIR", old)
        self.route.attach_store(map_store.load_route, map_store.save_route)

    def restart(self):
        self.route = self.watch.route = ctl_lotrinh.LoTrinh(self.watch, self.state, esp_ctl.cell_center,
                                                            clock=lambda: self.t)
        self.route.attach_store(map_store.load_route, map_store.save_route)

    def cells(self):
        return self.route.points()["diem"]


class TestDanhSachMayChu(StoreBase):
    def test_them_xoa_luat_va_ver_tang(self):
        v0 = self.route.points()["ver"]
        self.assertTrue(self.route.add_point(*A)["ok"])
        self.assertEqual(self.route.add_point(*A)["ma_loi"], "TRUNG")
        for bad in ((0, 4), ("6", 4), (None, None)):
            self.assertEqual(self.route.add_point(*bad)["ma_loi"], "RANGE")
        self.route.add_point(*B)
        self.assertEqual(self.route.remove_point(0, list(B))["ma_loi"], "CU")
        self.assertEqual(self.route.remove_point(5, list(B))["ma_loi"], "CU")
        self.assertTrue(self.route.remove_point(0, list(A))["ok"])
        self.assertEqual(self.cells(), M(B))
        self.assertGreaterEqual(self.route.points()["ver"], v0 + 3)
        self.route.clear_points()
        for k in range(27):
            r = self.route.add_point(1 + k % 9, 1 + k // 9)
        self.assertEqual((r["ma_loi"], len(self.cells())), ("DAY", 26))
        self.zero_bytes()                                        # sửa danh sách không gửi gì tới ESP

    def test_khoi_dong_lai_khong_mat_va_khong_chay_tiep(self):
        self.go()
        self.run_leg()
        self.arrive(A)
        n = len(self.gotos())
        self.restart()                                           # pi_map chết giữa chặng B
        self.assertEqual(self.cells(), M(A, B, C))
        s = self.snap()
        self.assertEqual((s["chay"], s["da_toi"], s["ly_do"]), (False, 1, "pi_map khởi động lại"))
        self.sta("DONE")
        self.evt_done(B)
        for _ in range(5):
            self.step()
        self.assertEqual(len(self.gotos()), n)

    def test_trang_thai_xong_va_huy_cung_giu(self):
        self.go(A)
        self.run_leg()
        self.arrive(A)
        self.restart()
        self.assertEqual((self.snap()["xong"], self.snap()["da_toi"]), (True, 1))
        old_id = self.snap()["id"]
        self.go(B, C)
        self.assertGreater(self.snap()["id"], old_id)
        self.route.cancel("người dùng bấm Huỷ lộ trình")
        self.restart()
        self.assertEqual(self.snap()["ly_do"], "người dùng bấm Huỷ lộ trình")

    def test_dang_chay_thi_khoa_sua_xong_thi_sua_xoa_trang_thai_cu(self):
        self.go(A, B)
        self.assertEqual(self.cells(), M(A, B))
        for res in (self.route.add_point(*C), self.route.remove_point(0, list(A)), self.route.clear_points()):
            self.assertEqual(res["ma_loi"], "LO_TRINH")
        self.route.cancel("x")
        self.assertTrue(self.route.add_point(*C)["ok"])
        self.assertEqual((self.snap()["id"], self.snap()["ly_do"]), (0, ""))

    def test_tep_hong_hoac_la_thi_bo_qua_va_khong_hien_nhu_ban_do(self):
        self.route.add_point(*A)
        tep = map_store.USER_DIR / "lo_trinh" / "diem_dich.json"
        self.assertEqual(json.loads(tep.read_text())["diem"], M(A))
        self.assertFalse([m for m in map_store.list_maps() if "diem_dich" in m["file"]])
        for noi_dung in ("{hong", "[1,2]", '{"diem": [[999,0],"x",[6,4,1]]}'):
            tep.write_text(noi_dung)
            self.restart()
            self.assertEqual(self.cells(), [], noi_dung)

    def test_ghi_dia_loi_khong_lam_hong_dieu_phoi(self):
        def hong(d):
            raise OSError("dia day")
        self.route.attach_store(lambda: None, hong)
        with self.assertLogs("agvmap.ctl", "ERROR"):
            self.assertTrue(self.route.add_point(*A)["ok"])
        self.assertEqual(self.cells(), M(A))


class TestApiDanhSach(StoreBase):
    def setUp(self):
        super().setUp()
        old = webapp.CTL
        webapp.CTL = self.watch
        self.addCleanup(setattr, webapp, "CTL", old)
        self.c = quyen_thu.may()

    def call(self, method, body=None, ip="127.0.0.1", **kw):
        if body is not None:
            kw["json"] = body
        return self.c.open("/api/ctl/points", method=method, environ_base={"REMOTE_ADDR": ip}, **kw)

    def test_get_post_delete(self):
        r = self.call("POST", {"cid": "w1", "i": 6, "j": 4})
        self.assertEqual((r.status_code, r.get_json()["diem"]), (200, M((6, 4))))
        self.assertEqual(self.call("GET", ip="100.80.1.2").get_json()["diem"], M((6, 4)))
        self.assertEqual(self.call("POST", {"i": 6, "j": 4}).status_code, 400)
        self.assertEqual(self.call("DELETE", {"k": 0, "o": [1, 1]}).status_code, 409)
        self.assertEqual(self.call("DELETE", {"k": 0, "o": [6, 4]}).get_json()["diem"], [])
        self.call("POST", {"i": 6, "j": 4})
        self.assertEqual(self.call("DELETE", {"tat_ca": True}).get_json()["diem"], [])
        self.zero_bytes()

    def test_hang_rao_ip_va_json(self):
        self.call("POST", {"i": 6, "j": 4})
        for method, body in (("GET", None), ("POST", {"i": 8, "j": 4}), ("DELETE", {"tat_ca": True})):
            self.assertEqual(self.call(method, body, ip="192.168.1.5").status_code, 403, method)
        for method in ("POST", "DELETE"):
            r = self.call(method, data='{"tat_ca": true}', content_type="text/plain")
            self.assertEqual(r.status_code, 415, method)
        self.assertEqual(self.cells(), M((6, 4)))
        self.assertEqual(webapp.ctl_info(True)["ds"]["diem"], M((6, 4)))
        self.assertNotIn("ds", webapp.ctl_info(False))
        webapp.CTL = None
        self.assertEqual(self.call("GET").status_code, 503)


class CsvBase(RouteBase):
    def setUp(self):
        super().setUp()
        self.dir = pathlib.Path(self.tmp.name) / "data"
        self.route.attach_csv(ctl_csv.NhatKy(self.dir))

    def files(self):
        return sorted(self.dir.glob("*/lotrinh_*.csv"))

    def rows(self, k=-1):
        with open(self.files()[k], encoding="utf-8", newline="") as fh:
            return list(csv.DictReader(fh))

    def notes(self):
        return [n["text"] for n in self.snap()["su_kien"]]


class TestHuyBiTuChoi(CsvBase):
    """B1: ESP trả NAK cho PAUSE của "Huỷ lộ trình" thì KHÔNG huỷ."""

    def test_nak_pause_khong_huy_bao_lai_va_lo_trinh_chay_tiep(self):
        self.go()
        self.run_leg()
        self.link.nak["PAUSE"] = "STATE"
        huy, res = self.route.user_cancel("w1")
        self.assertEqual((huy, res["ok"], res["ma_loi"]), (False, False, "STATE"))
        s = self.snap()
        self.assertEqual((s["chay"], s["ly_do"]), (True, ""))
        self.assertIn("KHÔNG huỷ được lộ trình: ESP từ chối PAUSE (NAK STATE)", self.notes()[-1])
        self.assertEqual(self.rows()[-1]["su_kien"], "HUY_BI_TU_CHOI")
        self.link.nak = {}
        self.arrive(A)
        self.assertEqual(len(self.gotos()), 2)
        self.assertTrue(self.route.user_cancel("w1")[0])         # thử lại được

    def test_api_bao_tu_choi(self):
        old, webapp.CTL = webapp.CTL, self.watch
        self.addCleanup(setattr, webapp, "CTL", old)
        c = quyen_thu.may()
        c.post("/api/ctl/route", json={"cid": "w1", "diem": M(A, B)})
        self.link.nak["PAUSE"] = "STATE"
        r = c.post("/api/ctl/route_cancel", json={"cid": "w1"}).get_json()
        self.assertEqual((r["huy"], r["tu_choi"], r["lo_trinh"]["chay"]), (False, True, True))


class TestKheSauDone(CsvBase):
    """PAUSE / STOP bấm đúng khe giữa lúc xe báo DONE và lúc pi_map xử lý (người dùng yêu cầu 24/12/2026)."""

    def den(self, cell):                                         # xe báo tới nơi, CHƯA có tick nào
        self.run_leg()
        self.t += 0.5
        self.evt_done(cell)
        self.sta("DONE")
        self.link.nak["PAUSE"] = "STATE"                         # firmware: không ở RUN thì NAK STATE

    def dung(self, o, n):
        for _ in range(6):
            self.sta("DONE")
            self.step()
        s = self.snap()
        self.assertEqual((s["chay"], len(self.gotos()), self.link.names().count("TURN")), (False, n, 0))
        self.assertIn(o, s["ly_do"])

    def test_pause_trong_khe(self):
        self.go()
        self.den(A)
        r = self.route.command("PAUSE", "w1")
        self.assertEqual((r["ma_loi"], r["lt_dung"]), ("STATE", "tại mốc a"))
        self.dung("NAK STATE – dừng tại mốc a", 1)
        self.assertEqual(self.rows()[-1]["su_kien"], "HUY")

    def test_pause_trong_khe_moc_thu_hai(self):
        self.go()
        self.run_leg()
        self.arrive(A)
        self.den(B)
        self.assertEqual(self.route.command("PAUSE", "w1")["lt_dung"], "tại mốc b")
        self.dung("tại mốc b", 2)

    def test_stop_trong_khe(self):
        self.go()
        self.den(A)
        r = self.route.command("STOP", "w1")
        self.assertEqual((r["ok"], r["lt_dung"]), (True, "tại mốc a"))
        self.dung("STOP", 1)

    def test_moc_co_xoay_khong_gui_turn(self):
        self.route.start_route("w1", [dict(M(A)[0], xoay=90)] + M(B))
        self.den(A)
        self.assertEqual(self.route.command("PAUSE", "w1")["lt_dung"], "tại mốc a")
        self.dung("tại mốc a", 1)

    def test_nak_ve_truoc_khung_done(self):
        """$STA trong tay còn RUN: chờ khung mới rồi vẫn phải dừng."""
        self.go()
        self.run_leg()
        self.link.nak["PAUSE"] = "STATE"

        def den():
            self.evt_done(A)
            self.sta("DONE")
        h = threading.Timer(0.1, den)
        h.start()
        r = self.route.command("PAUSE", "w1")
        h.join()
        self.assertEqual(r["lt_dung"], "tại mốc a")
        self.dung("tại mốc a", 1)

    def test_giua_hai_chang_chua_gui(self):
        """tick đã xong mốc a, đang đợi khoá để gửi GOTO b đúng lúc PAUSE giữ khoá: GOTO b không được đi."""
        self.go()
        self.den(A)
        gui, vao = self.watch.execute, threading.Event()

        def cham(name, *a, **k):
            if name == "PAUSE":
                vao.set()
                time.sleep(0.2)
            return gui(name, *a, **k)
        ra = []
        with mock.patch.object(self.watch, "execute", cham):
            h = threading.Thread(target=lambda: ra.append(self.route.command("PAUSE", "w1")))
            h.start()
            self.assertTrue(vao.wait(2.0))
            self.step()                                          # muốn gửi GOTO b, phải đợi khoá
            h.join()
        self.assertEqual(ra[0]["lt_dung"], "tại mốc a")
        self.dung("tại mốc a", 1)

    def test_nak_khac_khi_dang_chay(self):
        self.go()
        self.run_leg()
        self.link.nak["PAUSE"] = "CS"
        self.assertEqual(self.route.command("PAUSE", "w1")["lt_dung"], "trên đường tới mốc a")
        self.evt_done(A)
        self.dung("NAK CS", 1)

    def test_dang_pause_san_thi_giu_lo_trinh(self):
        self.go()
        self.run_leg()
        self.frame("EVT", 1000, "PAUSE", "TOF", 1)
        self.sta("PAUSE")
        self.link.nak["PAUSE"] = "STATE"
        self.assertNotIn("lt_dung", self.route.command("PAUSE", "w1"))
        for _ in range(4):
            self.sta("PAUSE")
            self.step()
        self.assertEqual((self.snap()["chay"], self.snap()["tam_dung"], len(self.gotos())), (True, True, 1))


class TestLyDo(CsvBase):
    """B2: mỗi lần huỷ / dừng đều có lý do trong thẻ Sự kiện."""

    def test_huy_stop_pause_va_tam_dung(self):
        self.go()
        self.run_leg()
        self.route.command("PAUSE", "w1")
        self.frame("EVT", 1, "PAUSE", "TOF", 0)
        self.sta("PAUSE")
        self.step()
        self.route.command("STOP", "w1")
        t = " | ".join(self.notes())
        for chu in ("Người dùng bấm PAUSE: ESP ACK", "TẠM DỪNG khi tới a: ESP PAUSE vì TOF",
                    "Lộ trình HUỶ: người dùng bấm STOP", "Người dùng gửi STOP: ESP ACK"):
            self.assertIn(chu, t)

    def test_giu_10_dong(self):
        for k in range(25):
            self.route.note(str(k))
        self.assertEqual(self.notes(), [str(k) for k in range(15, 25)])

    def test_path_done_xa_moc_bao_nguong_va_khoang_cach(self):
        self.go()
        self.run_leg()
        self.t += 0.5
        self.evt_done(A, dx=300)
        self.sta("DONE")
        self.step()
        ly = self.snap()["ly_do"]
        self.assertIn("PATH_DONE xa mốc a: cách 300 mm, ngưỡng 250 mm", ly)
        self.assertIn(ly, self.notes()[-1])
        self.assertEqual(ctl_lotrinh.DONE_TOL_MM, 250.0)         # không tự đổi ngưỡng
        row = self.rows()[-1]
        self.assertEqual((row["su_kien"], row["sai_so_mm"], row["ly_do_huy"]), ("HUY", "300", ly))

    def test_pi_map_tu_pause_khi_goto_don_mat_nhip(self):
        self.route.command("GOTO", "w1", *XY[A])
        for _ in range(12):
            self.sta("RUN")
            self.step(hb=False)
        self.assertIn("đã tự gửi PAUSE", self.notes()[-1])


class TestCsv(CsvBase):
    """B3: mỗi lượt một file, đủ cột."""

    def test_cot_ten_file_va_cac_dong(self):
        self.go(A, B)
        for cell in (A, B):
            self.run_leg()
            self.arrive(cell)
        (f,) = self.files()
        self.assertRegex(str(f.relative_to(self.dir)), r"^\d{4}-\d\d-\d\d/lotrinh_\d{6}\.csv$")
        rows = self.rows()
        self.assertEqual(tuple(rows[0]), ("thoi_gian", "vong", "moc", "dich_x_mm", "dich_y_mm", "toi_x_mm",
                                          "toi_y_mm", "sai_so_mm", "su_kien", "ly_do_huy", "tong_vong",
                                          "xoay_yc_do", "xoay_thuc_do", "sai_goc_do",
                                          "cho_on_dinh_ms", "cho_pose_ms", "co_pose", "loai_pose", "tag_id",
                                          "tin_cay", "khoang_cach_m"))
        self.assertEqual([(r["su_kien"], r["moc"]) for r in rows],
                         [("GUI_GOTO", "a"), ("TOI", "a"), ("GUI_GOTO", "b"), ("TOI", "b"), ("HOAN_THANH", "b")])
        r = rows[1]
        self.assertEqual((r["vong"], int(r["dich_x_mm"]), int(r["dich_y_mm"]), int(r["toi_x_mm"]),
                          int(r["toi_y_mm"]), r["sai_so_mm"], r["ly_do_huy"]),
                         ("1", XY[A][0], XY[A][1], XY[A][0] + 20, XY[A][1], "20", ""))

    def test_moi_luot_mot_file_ke_ca_cung_giay(self):
        for _ in range(3):
            self.go(A)
            self.route.cancel("x")
        self.assertEqual(len(self.files()), 3)
        for k in range(3):
            self.assertEqual(self.rows(k)[-1]["ly_do_huy"], "x")

    def test_khong_ghi_duoc_dia_van_chay(self):
        chan = pathlib.Path(self.tmp.name) / "chan"
        chan.write_text("x")
        self.route.attach_csv(ctl_csv.NhatKy(chan))
        with self.assertLogs("agvmap.ctl", "ERROR"):
            self.assertTrue(self.go()["ok"])


class TestLap(CsvBase):
    """Chạy lặp từ 2 vòng (không giới hạn trên), mốc cuối trùng mốc đầu."""

    def start_loop(self, n):
        self.assertTrue(self.route.start_route("w1", M(A, B, A), n)["ok"])

    def leg(self, cell):
        self.run_leg()
        self.arrive(cell)

    def rest(self, secs=ctl_lotrinh.ROUND_REST_S):
        for _ in range(int(secs / 0.5) + 1):
            self.sta("DONE")
            self.step()

    def test_so_vong_va_khep_kin(self):
        pts = M(A, B, A)
        for n in (0, 1, 2, 10, 11, 500):
            self.assertEqual(ctl_lotrinh.check_loop(pts, n), "", n)
        for n in (-1, None, "3", 2.0, True, float("inf")):
            self.assertNotEqual(ctl_lotrinh.check_loop(pts, n), "", n)
        self.assertNotEqual(ctl_lotrinh.check_loop(M(A, B, C), 2), "")
        self.assertNotEqual(ctl_lotrinh.check_loop(M(A), 2), "")

    def test_api_tu_choi_lap_sai(self):
        old, webapp.CTL = webapp.CTL, self.watch
        self.addCleanup(setattr, webapp, "CTL", old)
        c = quyen_thu.may()
        for body in ({"diem": M(A, B, C), "so_vong": 2}, {"diem": M(A, B, A), "so_vong": -1}, {"diem": M(A, B, C), "so_vong": 0}):
            self.assertEqual(c.post("/api/ctl/route", json=dict(body, cid="w1")).status_code, 400, body)
        self.zero_bytes()

    def test_chay_du_vong_bo_moc_dau_tu_vong_2_roi_dung(self):
        self.start_loop(3)
        self.leg(A)
        self.leg(B)
        self.leg(A)
        for vong in (2, 3):
            n = len(self.gotos())
            self.rest(2.0)                                       # chưa hết giờ nghỉ: chưa gửi
            self.assertEqual((len(self.gotos()), self.snap()["nghi"]), (n, True))
            self.rest(1.5)
            self.assertEqual((len(self.gotos()), self.snap()["vong"]), (n + 1, vong))
            self.leg(B)
            self.leg(A)
        self.rest(6.0)
        s = self.snap()
        self.assertEqual((s["chay"], s["xong"], s["vong"], s["so_vong"]), (False, True, 3, 3))
        self.assertEqual(self.gotos(), [XY[A], XY[B], XY[A], XY[B], XY[A], XY[B], XY[A]])
        self.assertEqual([r["vong"] for r in self.rows() if r["su_kien"] == "XONG_VONG"], ["1", "2"])

    def test_pin_yeu_chay_xong_vong_roi_dung(self):
        for bit in (4, 5, 12, 13):
            with self.subTest(bit=bit):
                self.start_loop(5)
                n = len(self.gotos())
                self.run_leg()
                self.state.apply({"kind": "STA", "mode": "RUN", "err_hex": "%X" % (1 << bit)})
                self.step()
                self.arrive(A)                                   # $STA sau đó đã hết cờ: vẫn nhớ
                self.leg(B)
                self.leg(A)
                self.assertTrue(self.snap()["chay"])             # vòng đang chạy được đi hết
                self.rest()
                s = self.snap()
                self.assertEqual((s["chay"], s["xong"], len(self.gotos()) - n), (False, False, 2))
                self.assertIn("pin yếu", s["ly_do"])
                self.assertIn("dừng sau vòng 1/5", s["ly_do"])
                self.assertEqual(self.rows()[-1]["su_kien"], "DUNG_PIN_YEU")

    def test_co_khac_khong_phai_pin_yeu(self):
        self.start_loop(2)
        for cell in (A, B, A):
            self.run_leg()
            self.state.apply({"kind": "STA", "mode": "RUN", "err_hex": "%X" % (1 << 7)})     # ERR_INA
            self.step()
            self.arrive(cell)
        self.rest()
        self.assertEqual(self.snap()["vong"], 2)

    def to_rest(self):
        self.start_loop(3)
        for cell in (A, B, A):
            self.leg(cell)

    def check_khong_chay_tiep(self, ly_do):
        n = len(self.gotos())
        self.rest(8.0)
        self.assertEqual((self.snap()["chay"], len(self.gotos())), (False, n))
        self.assertIn(ly_do, self.snap()["ly_do"])

    def test_pause_luc_nghi_thi_huy_khong_tu_chay_lai(self):
        self.to_rest()
        self.link.nak["PAUSE"] = "STATE"                         # xe ở DONE: firmware từ chối PAUSE
        self.route.command("PAUSE", "w1")
        self.check_khong_chay_tiep("PAUSE lúc nghỉ")

    def test_stop_va_huy_luc_nghi(self):
        self.to_rest()
        self.assertEqual(self.route.user_cancel("w1"), (True, None))
        self.check_khong_chay_tiep("Huỷ lộ trình")
        self.to_rest()
        self.route.command("STOP", "w1")
        self.check_khong_chay_tiep("STOP")

    def test_mat_nhip_va_xe_la_chay_luc_nghi(self):
        self.to_rest()
        for _ in range(8):
            self.sta("DONE")
            self.step(hb=False)
        self.check_khong_chay_tiep("mất nhịp sống")
        self.to_rest()
        self.t += 0.5
        self.sta("RUN")
        self.step()
        self.check_khong_chay_tiep("lúc nghỉ giữa hai vòng")


class TestLienTuc(TestLap.__bases__[0]):
    """Lặp liên tục (so_vong = 0): chạy mãi, mọi điều kiện dừng vẫn áp."""
    start_loop = TestLap.start_loop
    leg = TestLap.leg
    rest = TestLap.rest
    check_khong_chay_tiep = TestLap.check_khong_chay_tiep

    def vong_dau(self, n=12):
        """Đi hết n vòng, đang ở chặng đầu (tới b) của vòng n + 1."""
        self.start_loop(0)
        self.leg(A)
        self.leg(B)
        self.leg(A)
        for _ in range(n - 1):
            self.rest()
            self.leg(B)
            self.leg(A)
        self.rest()
        s = self.snap()
        self.assertEqual((s["chay"], s["xong"], s["vong"], s["so_vong"]), (True, False, n + 1, 0))

    def dang_nghi(self):
        self.vong_dau()
        self.leg(B)
        self.leg(A)
        self.assertTrue(self.snap()["nghi"])

    def test_chay_qua_10_vong_va_csv_ghi_lien_tuc(self):
        self.vong_dau()
        self.assertEqual({r["tong_vong"] for r in self.rows()}, {"lien_tuc"})
        self.assertNotIn("HOAN_THANH", [r["su_kien"] for r in self.rows()])

    def test_csv_lo_trinh_co_han_ghi_so(self):
        self.start_loop(3)
        self.assertEqual({r["tong_vong"] for r in self.rows()}, {"3"})

    def test_api_nhan_0(self):
        old, webapp.CTL = webapp.CTL, self.watch
        self.addCleanup(setattr, webapp, "CTL", old)
        r = quyen_thu.may().post("/api/ctl/route", json={"diem": M(A, B, A), "so_vong": 0, "cid": "w1"})
        self.assertEqual((r.status_code, r.get_json()["lo_trinh"]["so_vong"]), (200, 0))

    def test_pause_tam_dung_go_chay_tiep(self):
        self.vong_dau()
        self.run_leg()
        self.assertTrue(self.route.command("PAUSE", "w1")["ok"])
        n = len(self.gotos())
        for _ in range(8):
            self.sta("PAUSE")
            self.step()
        self.assertEqual((self.snap()["chay"], self.snap()["tam_dung"], len(self.gotos())), (True, True, n))
        self.assertTrue(self.route.command("GO", "w1")["ok"])
        self.run_leg()
        self.assertFalse(self.snap()["tam_dung"])

    def test_pause_luc_nghi_huy(self):
        self.dang_nghi()
        self.link.nak["PAUSE"] = "STATE"
        self.route.command("PAUSE", "w1")
        self.check_khong_chay_tiep("PAUSE lúc nghỉ")

    def test_stop_huy(self):
        self.vong_dau()
        self.run_leg()
        self.route.command("STOP", "w1")
        self.check_khong_chay_tiep("STOP")
        self.assertEqual(self.link.names()[-1], "STOP")

    def test_nut_huy_pause_roi_huy_va_nak_thi_giu(self):
        self.vong_dau()
        self.run_leg()
        self.link.nak["PAUSE"] = "STATE"
        self.assertFalse(self.route.user_cancel("w1")[0])
        self.assertTrue(self.snap()["chay"])
        self.link.nak = {}
        self.assertTrue(self.route.user_cancel("w1")[0])
        self.check_khong_chay_tiep("Huỷ lộ trình")
        self.assertEqual(self.link.names()[-1], "PAUSE")

    def test_mat_nhip_song_khi_run_huy_va_pause_mot_lan(self):
        self.vong_dau()
        self.run_leg()
        dau = len(self.link.names())
        for _ in range(10):
            self.t += 0.5
            self.sta("RUN")
            self.step(0, hb=False)
        self.assertEqual(self.link.names()[dau:], ["PAUSE"])
        self.check_khong_chay_tiep("mất nhịp sống")

    def test_nak_goto_huy(self):
        self.vong_dau()
        self.run_leg()
        self.link.nak["GOTO"] = "STATE"
        self.arrive(B)
        self.link.nak = {}
        self.check_khong_chay_tiep("bị NAK STATE")

    def test_pin_yeu_dung_sau_vong(self):
        self.vong_dau()
        self.run_leg()
        self.state.apply({"kind": "STA", "mode": "RUN", "err_hex": "%X" % (1 << 4)})
        self.step()
        self.arrive(B)
        self.leg(A)
        self.assertTrue(self.snap()["chay"])
        self.rest()
        self.check_khong_chay_tiep("dừng sau vòng 13/∞")
        self.assertEqual(self.rows()[-1]["su_kien"], "DUNG_PIN_YEU")


class TestKhoa(CsvBase):
    """Khoá lệnh của web (1.4.2, phương án A)."""

    def api(self, path):
        old, webapp.CTL = webapp.CTL, self.watch
        self.addCleanup(setattr, webapp, "CTL", old)
        c = quyen_thu.may()
        return lambda p, **body: c.post("/api/ctl/" + p, json=dict(body, cid="w1")).get_json()

    def test_pi_map_khoi_dong_la_dang_khoa_va_khong_gui_byte_nao(self):
        self.watch = ctl_watch.Deadman(self.ctl, self.state)
        self.assertTrue(self.watch.snapshot()["khoa"])
        post = self.api("")
        for path, body in (("goto", {"i": 6, "j": 4}), ("tiep", {}), ("route", {"diem": M(A, B)})):
            self.assertEqual(post(path, **body)["ma_loi"], "KHOA", path)
        self.zero_bytes()
        self.assertEqual(self.files(), [])
        self.assertFalse(self.watch.route.active())

    def test_run_gui_stop_roi_khoa_va_mo_khoa_khong_gui(self):
        post = self.api("")
        self.assertTrue(post("stop")["ok"])
        self.assertEqual((self.link.names(), self.watch.khoa), (["STOP"], True))
        self.assertEqual(post("goto", i=6, j=4)["ma_loi"], "KHOA")
        self.assertTrue(post("unlock")["ok"])
        self.assertEqual((self.link.names(), self.watch.khoa), (["STOP"], False))
        self.assertTrue(post("goto", i=6, j=4)["ok"])
        self.assertEqual(self.link.names(), ["STOP", "GOTO"])
        notes = " | ".join(self.notes())
        self.assertIn("gửi STOP: ESP ACK – web đã khoá", notes)
        self.assertIn("bấm Mở khoá: mở khoá", notes)

    def test_stop_khong_ack_thi_chua_khoa(self):
        self.link.mute = True
        self.route.command("STOP", "w1")
        self.assertFalse(self.watch.khoa)
        self.assertIn("web CHƯA khoá", self.notes()[-1])

    def test_pause_van_gui_khi_khoa_va_khoa_huy_lo_trinh(self):
        self.go()
        self.run_leg()
        self.route.command("STOP", "w1")
        self.assertFalse(self.route.active())
        self.assertTrue(self.route.command("PAUSE", "w1")["ok"])
        self.assertEqual(self.link.names(), ["GOTO", "STOP", "PAUSE"])

    def test_unlock_cung_hang_rao_ip(self):
        old, webapp.CTL = webapp.CTL, self.watch
        self.addCleanup(setattr, webapp, "CTL", old)
        self.watch.khoa = True
        r = quyen_thu.may().post("/api/ctl/unlock", json={}, environ_base={"REMOTE_ADDR": "192.168.1.9"})
        self.assertEqual((r.status_code, self.watch.khoa), (403, True))


class TestCauTrucMoc(StoreBase):
    """B4: mốc là dict – 1.5.0 thêm khoá góc xoay."""

    def test_dict_tren_dia_doc_duoc_tep_cu_dang_mang(self):
        tep = map_store.USER_DIR / "lo_trinh" / "diem_dich.json"
        tep.parent.mkdir(parents=True, exist_ok=True)
        tep.write_text('{"diem": [[6,4], {"i": 8, "j": 4, "goc": 90}]}')
        self.restart()
        self.assertEqual(self.cells(), M(A, B))

    def test_khoa_la_tren_day_bi_tu_choi(self):
        self.assertIsNone(ctl_lotrinh.moc({"i": 6, "j": 4, "goc": 90}, esp_ctl.cell_center))
        self.assertEqual(ctl_lotrinh.moc([6, 4], esp_ctl.cell_center), {"i": 6, "j": 4})


class TestXoay(CsvBase):
    """Bản 1.5.0: mốc có "Xoay" → tới mốc, gửi TURN, chờ TURN_DONE, rồi mới sang chặng kế."""

    def start(self, goc=90, pts=None):
        pts = pts or [{"i": 6, "j": 4, "xoay": goc}, {"i": 8, "j": 4}]
        self.assertTrue(self.route.start_route("w1", pts)["ok"])
        self.run_leg()

    def turns(self):
        return [int(f[2]) for f in self.link.frames() if f[0] == "TURN"]

    def turn_done(self, req, act):
        self.t += 0.5
        self.frame("EVT", 2000, "TURN_DONE", req, act, act - req)
        self.sta("DONE")
        self.step()

    def test_toi_moc_thi_turn_roi_moi_goto_tiep(self):
        self.start(90)
        self.assertEqual(self.turns(), [])
        self.arrive(A)
        self.assertEqual((self.turns(), len(self.gotos())), ([1571], 1))
        s = self.snap()
        self.assertEqual((s["xoay"], s["da_toi"], s["chay"]), (90, 0, True))
        self.t += 0.5                                          # DONE cũ còn trên đường, chưa có TURN_DONE
        self.sta("DONE")
        self.step(0.1)
        self.assertEqual(len(self.gotos()), 1)
        self.run_leg()                                         # đang quay
        self.turn_done(1571, 1553)
        self.assertEqual((len(self.gotos()), self.snap()["da_toi"], self.snap()["xoay"]), (2, 1, None))
        self.run_leg()
        self.arrive(B)
        self.assertTrue(self.snap()["xong"])
        self.assertEqual(self.link.names(), ["GOTO", "TURN", "GOTO"])
        rows = self.rows()
        self.assertEqual([r["su_kien"] for r in rows],
                         ["GUI_GOTO", "TOI", "GUI_TURN", "XOAY_XONG", "GUI_GOTO", "TOI", "HOAN_THANH"])
        self.assertEqual((rows[2]["xoay_yc_do"], rows[2]["xoay_thuc_do"]), ("90.0", ""))
        self.assertEqual((rows[3]["xoay_yc_do"], rows[3]["xoay_thuc_do"], rows[3]["sai_goc_do"]),
                         ("90.0", "89.0", "-1.0"))
        self.assertIn("TURN a +90°", [e["ten"] for e in self.snap()["log"]])

    def test_goc_am_va_180(self):
        for goc, mr in ((-180, -3142), (180, 3142), (-1, -17)):
            self.route.cancel("x")
            self.start(goc)
            self.arrive(A)
            self.assertEqual(self.turns()[-1], mr)

    def test_moc_cuoi_co_xoay_thi_xong_sau_turn_done(self):
        self.start(pts=[{"i": 6, "j": 4, "xoay": 90}])
        self.arrive(A)
        self.assertTrue(self.snap()["chay"])
        self.run_leg()
        self.turn_done(1571, 1571)
        self.assertEqual((self.snap()["chay"], self.snap()["xong"]), (False, True))

    def test_turn_bi_nak_thi_huy_ghi_ly_do(self):
        for ma in ("WALL", "STATE", "NOLOC", "BUMP", "BATT", "TOF", "RANGE"):
            self.route.cancel("x")
            self.link.nak = {"TURN": ma}
            n = len(self.gotos())
            self.start(90)
            self.arrive(A)
            s = self.snap()
            self.assertEqual((s["chay"], s["ly_do"]), (False, f"TURN tại mốc a bị NAK {ma}"))
            self.assertEqual(len(self.gotos()), n + 1)
        self.assertEqual(self.rows()[-1]["ly_do_huy"], "TURN tại mốc a bị NAK RANGE")
        self.assertEqual(self.rows()[-1]["xoay_yc_do"], "90.0")

    def test_turn_het_gio_thi_huy(self):
        self.start(90)
        self.arrive(A)
        n = len(self.link.names())
        for _ in range(int(ctl_lotrinh.TURN_TIMEOUT_S / 0.5) + 2):
            self.sta("RUN")
            self.step()
        self.assertIn("TURN hết giờ", self.snap()["ly_do"])
        self.assertEqual(len(self.link.names()), n)            # không tự gửi thêm gì

    def test_esp_pause_timeout_khi_dang_quay_thi_huy(self):
        self.start(90)
        self.arrive(A)
        self.run_leg()
        self.t += 0.5
        self.frame("EVT", 3000, "PAUSE", "TIMEOUT", 0)
        self.sta("PAUSE")
        self.step()
        self.assertIn("TURN hết giờ", self.snap()["ly_do"])

    def test_pause_giua_luc_quay_tam_dung_go_quay_not(self):
        self.start(90)
        self.arrive(A)
        self.run_leg()
        self.assertTrue(self.route.command("PAUSE", "w1")["ok"])
        self.frame("EVT", 3000, "PAUSE", "USER", 0)
        for _ in range(int(ctl_lotrinh.TURN_TIMEOUT_S / 0.5) * 2):   # lúc PAUSE không tính hạn
            self.sta("PAUSE")
            self.step()
        s = self.snap()
        self.assertEqual((s["chay"], s["tam_dung"], s["xoay"]), (True, True, 90))
        self.assertTrue(self.route.command("GO", "w1")["ok"])
        self.run_leg()
        self.turn_done(1571, 1571)
        self.assertEqual((self.snap()["da_toi"], len(self.gotos())), (1, 2))

    def test_stop_giua_luc_quay_huy(self):
        self.start(90)
        self.arrive(A)
        self.route.command("STOP", "w1")
        self.assertEqual((self.snap()["chay"], len(self.gotos())), (False, 1))

    def test_done_khong_co_turn_done_thi_huy(self):
        self.start(90)
        self.arrive(A)
        for _ in range(8):
            self.sta("DONE")
            self.step()
        self.assertIn("không thấy TURN_DONE", self.snap()["ly_do"])

    def test_turn_done_khong_khop_lenh_thi_huy(self):
        self.start(90)
        self.arrive(A)
        self.run_leg()
        self.turn_done(-1571, -1571)
        self.assertIn("không khớp lệnh", self.snap()["ly_do"])

    def test_nak_turn_nghe_duoc_va_mat_nhip_song(self):
        self.start(90)
        self.arrive(A)
        self.frame("NAK", 5, "TURN", "STATE")
        self.step()
        self.assertIn("NAK TURN STATE", self.snap()["ly_do"])
        self.start(90)
        self.arrive(A)
        self.run_leg()
        for _ in range(8):
            self.sta("RUN")
            self.step(hb=False)
        self.assertIn("mất nhịp sống", self.snap()["ly_do"])
        self.assertEqual(self.link.names().count("PAUSE"), 1)

    def test_khoa_web_chan_turn(self):
        self.watch.khoa = True
        res = self.watch.execute("TURN", "w1", 1571)
        self.assertEqual(res["ma_loi"], "KHOA")
        self.assertEqual(self.turns(), [])

    def test_esp_ctl_chan_turn_sai(self):
        for args in ((), (3143,), (-3143,), (1.5,), ("90",), (1, 2), (1, "tay"), (1, "TAY", "TAY"), (628320, "TAY")):
            self.assertEqual(self.ctl.command("TURN", *args)["ma_loi"], "CAM", args)
        self.assertEqual(self.turns(), [])

    def test_moc_xoay_hop_le(self):
        cc = esp_ctl.cell_center
        self.assertEqual(ctl_lotrinh.moc({"i": 6, "j": 4, "xoay": 0}, cc), {"i": 6, "j": 4})
        self.assertEqual(ctl_lotrinh.moc({"i": 6, "j": 4, "xoay": -180}, cc), {"i": 6, "j": 4, "xoay": -180})
        for x in (181, -181, 1.5, "90", None, True):
            self.assertIsNone(ctl_lotrinh.moc({"i": 6, "j": 4, "xoay": x}, cc), x)


class TestXoayNgay(TestXoay.__bases__[0]):
    """Nút "Xoay" (28/12/2026): một TURN ngay tại chỗ, không GOTO, không CSV, xong là hết lượt."""
    turns, turn_done = TestXoay.turns, TestXoay.turn_done

    def dung(self, mode="IDLE"):
        self.t += 0.5
        self.sta(mode)

    def xoay(self, goc=90, mode="IDLE"):
        self.dung(mode)
        return self.route.xoay_ngay("w1", goc)

    def quay(self, goc=90):
        self.assertTrue(self.xoay(goc)["ok"])
        self.run_leg()

    def test_gui_dung_mot_turn_xong_la_het_luot(self):
        for goc, mr, mode in ((90, 1571, "IDLE"), (-180, -3142, "DONE")):
            res = self.xoay(goc, mode)
            self.assertTrue(res["ok"])
            s = res["lo_trinh"]
            self.assertEqual((s["quay"], s["xoay"], s["chay"], s["diem"], s["ngay"]), (goc, goc, True, [], True))
            self.run_leg()
            self.turn_done(mr, mr - 17)
            s = self.snap()
            self.assertEqual((s["chay"], s["xong"], s["ly_do"], self.turns()[-1]), (False, True, "", mr))
        self.assertEqual((self.link.names(), self.files()), (["TURN", "TURN"], []))
        self.assertEqual(self.notes()[-2:], ["Xoay tại chỗ -180°: bắt đầu", "Xoay tại chỗ -180°: XONG, quay thực -181.0°"])
        self.assertEqual(self.snap()["log"][-1]["ten"], "TURN -180°")

    def test_khong_cho_pose_khong_quet_tag(self):
        self.route._cho = {"t_max_ms": 2000}                   # còn lại từ lượt lộ trình trước
        self.route._quet_tag = mock.Mock()
        self.quay()
        self.turn_done(1571, 1571)
        self.assertEqual((self.snap()["chay"], self.link.names()), (False, ["TURN"]))
        self.route._quet_tag.assert_not_called()

    def test_dieu_kien_tu_choi_khong_gui_byte_nao(self):
        for goc in (0, 181, -181, 1.5, "90", None, True):
            self.assertEqual(self.xoay(goc)["ma_loi"], "RANGE", goc)
        for mode in ("RUN", "PAUSE", "FAULT", "READY"):
            self.assertEqual(self.xoay(90, mode)["ma_loi"], "STATE", mode)
        self.dung()
        self.t += ctl_watch.STA_FRESH_S + 0.5                  # mất liên kết: $STA cũ
        self.assertEqual(self.route.xoay_ngay("w1", 90)["ma_loi"], "STATE")
        self.watch.khoa = True
        self.assertEqual(self.xoay()["ma_loi"], "KHOA")
        self.watch.khoa = False
        with mock.patch.object(self.route, "chi_mo_phong", return_value="khung khác"):
            self.assertEqual(self.xoay()["ma_loi"], "CHAN")
        self.assertEqual((self.link.names(), self.snap()["id"]), ([], 0))

    def test_dang_co_lo_trinh_hoac_lenh_chua_xong_thi_tu_choi(self):
        self.go()
        self.assertEqual(self.xoay(90, "DONE")["ma_loi"], "LO_TRINH")
        self.assertTrue(self.snap()["chay"])                   # lộ trình không bị đụng tới
        self.route.cancel("x")
        self.sta("DONE")
        self.assertTrue(self.route.command("GOTO", "w1", *XY[A])["ok"])
        self.assertEqual(self.route.xoay_ngay("w1", 90)["ma_loi"], "STATE")      # GOTO vừa ACK, chưa thấy RUN
        self.assertEqual(self.turns(), [])

    def test_dang_xoay_thi_khong_nhan_lenh_chay_khac(self):
        self.quay()
        self.assertEqual(self.xoay(45, "RUN")["ma_loi"], "LO_TRINH")
        self.assertEqual(self.go()["ma_loi"], "LO_TRINH")
        self.assertEqual(self.route.command("GOTO", "w1", *XY[A])["ma_loi"], "LO_TRINH")
        self.assertEqual(self.link.names(), ["TURN"])

    def test_nak_va_khong_ack_thi_huy(self):
        for ma in ("WALL", "STATE", "NOLOC", "BUMP", "BATT"):
            self.link.nak = {"TURN": ma}
            res = self.xoay()
            self.assertEqual((res["ok"], res["ma_loi"], res["lo_trinh"]["chay"]), (False, ma, False))
            self.assertEqual(self.snap()["ly_do"], f"TURN bị NAK {ma}")
        self.assertEqual(self.notes()[-1], "Xoay tại chỗ HUỶ: TURN bị NAK BATT")
        self.link.nak, self.link.mute = {}, True
        self.assertEqual(self.xoay()["ma_loi"], "TIMEOUT")
        self.assertIn("CÓ THỂ đang quay", self.snap()["ly_do"])
        self.assertEqual(len(self.turns()), 6)                 # không tự gửi lại

    def test_pause_go_quay_not(self):
        self.quay()
        self.assertTrue(self.route.command("PAUSE", "w1")["ok"])
        self.frame("EVT", 3000, "PAUSE", "USER", 0)
        for _ in range(int(ctl_lotrinh.TURN_TIMEOUT_S / 0.5) * 2):       # lúc PAUSE không tính hạn
            self.sta("PAUSE")
            self.step()
        self.assertEqual((self.snap()["chay"], self.snap()["tam_dung"]), (True, True))
        self.assertIn("Xoay tại chỗ TẠM DỪNG: ESP PAUSE vì USER", self.notes())
        self.assertTrue(self.route.chay_tiep("w1")["ok"])
        self.run_leg()
        self.turn_done(1571, 1571)
        self.assertTrue(self.snap()["xong"])
        self.assertEqual(self.link.names(), ["TURN", "PAUSE", "GO"])

    def test_stop_va_huy(self):
        self.quay()
        self.assertTrue(self.route.command("STOP", "w1")["ok"])
        self.assertEqual((self.snap()["chay"], self.watch.khoa), (False, True))
        self.assertIn("Xoay tại chỗ HUỶ: người dùng bấm STOP", self.notes())
        self.watch.khoa = False
        self.step()
        self.quay()
        self.assertTrue(self.route.user_cancel("w1")[0])
        self.assertEqual(self.link.names(), ["TURN", "STOP", "TURN", "PAUSE"])

    def test_qua_han_va_timeout_cua_esp(self):
        self.quay()
        for _ in range(int(ctl_lotrinh.TURN_TIMEOUT_S / 0.5) + 2):
            self.sta("RUN")
            self.step()
        self.assertIn("TURN hết giờ", self.snap()["ly_do"])
        self.sta("DONE")
        self.frame("EVT", 2000, "TURN_DONE", 1571, 1571, 0)
        for _ in range(6):
            self.dung("DONE")
            self.step()
        self.quay()
        self.t += 0.5
        self.frame("EVT", 3000, "PAUSE", "TIMEOUT", 0)
        self.sta("PAUSE")
        self.step()
        self.assertIn("ESP PAUSE vì TIMEOUT", self.snap()["ly_do"])

    def test_mat_nhip_song_huy_va_pause_mot_lan(self):
        self.quay()
        for _ in range(12):
            self.sta("RUN")
            self.step(hb=False)
        self.assertIn("mất nhịp sống", self.snap()["ly_do"])
        self.assertEqual(self.link.names(), ["TURN", "PAUSE"])

    def test_turn_done_khong_khop_va_esp_khoi_dong_lai(self):
        self.quay()
        self.turn_done(-1571, -1571)
        self.assertIn("không khớp lệnh", self.snap()["ly_do"])

    def test_giu_danh_sach_va_tien_do_lo_trinh_dung_do(self):
        self.go()
        self.run_leg()
        self.arrive(A)
        self.route.cancel("x")
        ds, td = self.route.points()["diem"], self.route.tien_do_info()
        self.assertEqual(td["k"], 1)
        for _ in range(6):
            self.dung("DONE")
            self.step()
        self.quay()
        self.route.xem_truoc("default")                        # đang quay: trang vẫn hỏi đường dự kiến
        self.turn_done(1571, 1571)
        self.assertEqual((self.route.points()["diem"], self.route.tien_do_info()["k"]), (ds, 1))


class TestApiXoayNgay(TestApiLoTrinh):
    test_kiem_diem = test_ip_la_403_va_khong_gui = test_chay_huy_gui_pause_va_trang_thai_trong_live = None
    test_stop_qua_api_huy_lo_trinh = None

    def xoay(self, goc=90, **kw):
        self.t += 0.5
        self.sta("IDLE")
        return self.post("xoay", {"cid": "w1", "goc": goc}, **kw)

    def test_quay_roi_stop(self):
        r = self.xoay()
        j = r.get_json()
        self.assertEqual((r.status_code, j["ok"], j["lo_trinh"]["quay"]), (200, True, 90))
        self.assertEqual(webapp.ctl_info(True)["lo_trinh"]["quay"], 90)
        self.assertNotIn("lt_dung", self.post("stop", {"cid": "w1"}).get_json())      # không nói "đã dừng lộ trình"
        self.assertFalse(self.route.active())
        self.assertEqual(self.link.names(), ["TURN", "STOP"])

    def test_goc_sai_ip_la_khong_quyen_web_khoa(self):
        for goc in (0, None, 181, -181, "90", 1.5, True):
            self.assertEqual(self.xoay(goc).status_code, 400, goc)
        self.assertEqual(self.xoay(ip="192.168.1.5").status_code, 403)
        self.watch.khoa = True
        self.assertEqual(self.xoay().get_json()["ma_loi"], "KHOA")
        self.watch.khoa = False
        self.c.environ_base["HTTP_X_AGV_CID"] = "w2"
        self.assertEqual(self.post("xoay", {"cid": "w2", "goc": 90}).status_code, 423)
        self.zero_bytes()

    def test_cung_hang_rao_voi_di_ngay(self):
        for bang in (webapp.DAT_CHU, webapp.SCAN_CHAN_FW):
            self.assertIn("/api/ctl/goto", bang)
            self.assertIn("/api/ctl/xoay", bang)
            self.assertIn("/api/ctl/xoay_tay", bang)


class TestApiXoay(StoreBase):
    def put(self, body, ip="127.0.0.1"):
        return quyen_thu.may().open("/api/ctl/points", method="PUT", json=body,
                                             environ_base={"REMOTE_ADDR": ip})

    def setUp(self):
        super().setUp()
        old = webapp.CTL
        webapp.CTL = self.watch
        self.addCleanup(setattr, webapp, "CTL", old)

    def test_put_dat_goc_ghi_dia_va_nap_lai(self):
        self.route.add_point(*A)
        r = self.put({"k": 0, "o": {"i": 6, "j": 4}, "xoay": -45})
        self.assertEqual((r.status_code, r.get_json()["diem"]), (200, [{"i": 6, "j": 4, "xoay": -45}]))
        self.restart()
        self.assertEqual(self.route.points()["diem"], [{"i": 6, "j": 4, "xoay": -45}])
        self.assertEqual(self.link.names(), [])

    def test_put_sai_va_hang_rao_ip(self):
        self.route.add_point(*A)
        self.assertEqual(self.put({"k": 0, "o": {"i": 6, "j": 4}, "xoay": 181}).status_code, 400)
        self.assertEqual(self.put({"k": 0, "o": {"i": 8, "j": 4}, "xoay": 1}).status_code, 409)
        self.assertEqual(self.put({"k": 0, "o": {"i": 6, "j": 4}, "xoay": 1}, ip="192.168.1.9").status_code, 403)

if __name__ == "__main__":
    unittest.main()
