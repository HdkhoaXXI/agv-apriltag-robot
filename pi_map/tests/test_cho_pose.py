# -*- coding: utf-8 -*-
"""Bản 1.7.0: đứng yên ổn định → chờ POSE_FIX → đi; hết t_max → NOFIX → đi; xe nhúc nhích → đếm lại.

CHỈ máy chủ AF_UNIX giả, đồng hồ giả, không luồng nền."""
import json
import pathlib
import tempfile
import unittest

import test_ctl_lotrinh as goc          # CsvBase (+ hàng rào nohw)

import tests  # noqa: F401, E402  (cô lập trạng thái máy thật)
import cho_pose

A, B = goc.A, goc.B
CHO = {"v_mm_s": 10, "w_mrad_s": 30, "t_on_ms": 500, "t_max_ms": 3000}      # đồng hồ giả; file thật <= 2000


class TestKhoangTMax(unittest.TestCase):
    def test_0_den_2000_ngoai_khoang_tu_choi(self):
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / "c.json"
            for ms, duoc in ((0, True), (2000, True), (-1, False), (2001, False)):
                p.write_text(json.dumps(dict(CHO, t_max_ms=ms)))
                if duoc:
                    self.assertEqual(cho_pose.doc_cau_hinh(p)["t_max_ms"], ms)
                else:
                    self.assertRaises(ValueError, cho_pose.doc_cau_hinh, p)


class ChoBase(goc.CsvBase):
    def setUp(self):
        super().setUp()
        self.info = {}
        self.route.attach_wait(lambda: CHO, self.info.get)

    def odo(self, v=0, w=0):
        self.frame("ODO", 1000, 100, 100, 0, v, w)

    def chay(self, secs, v=0, w=0, mode="DONE"):
        """`secs` giây: $ODO + $STA đều, tick mỗi 0,1 s."""
        for _ in range(round(secs * 10)):
            self.t += 0.1
            self.odo(v, w)
            self.sta(mode)
            self.route.heartbeat("w1")
            self.watch.heartbeat("w1")
            self.route.tick()
            self.watch.tick()

    def fix(self, kind="BLEND", seq=77):
        self.frame("ACK", seq, "POSE", kind)
        self.frame("EVT", 1000, "POSE_FIX", 1, 2, 3, kind)

    def toi(self, cell):
        """Xe tới đích (DONE) nhưng còn đang trôi."""
        self.t += 0.5
        self.odo(80, 0)
        self.evt_done(cell)
        self.sta("DONE")
        self.step()

    def bat_dau(self, *pts):
        self.assertTrue(self.route.start_route("w1", list(pts or (A, B)))["ok"])
        self.run_leg()

    def dong(self, su_kien):
        return [r for r in self.rows() if r["su_kien"] == su_kien]


class TestCho(ChoBase):
    def test_on_dinh_roi_pose_roi_di(self):
        self.info[77] = {"conf": 0.31, "tags": [[2, 0.89], [5, 1.2]]}
        self.bat_dau()
        self.toi(A)
        self.chay(0.4)                                   # chưa đủ t_on
        self.fix()                                       # POSE TRƯỚC khi xác nhận ổn định: không tính
        self.chay(0.4)
        self.assertEqual(len(self.gotos()), 1)
        self.chay(0.5)
        self.fix("SET")
        self.chay(0.1)
        self.assertEqual(len(self.gotos()), 2)
        r, = self.dong("CO_POSE")
        self.assertEqual((r["co_pose"], r["loai_pose"], r["tag_id"], r["tin_cay"], r["khoang_cach_m"], r["moc"]),
                         ("1", "SET", "2+5", "0.31", "0.89+1.20", "a"))
        self.assertTrue(500 <= int(r["cho_on_dinh_ms"]) <= 800, r)
        self.assertTrue(0 < int(r["cho_pose_ms"]) < 1500, r)
        self.assertIn("POSE SET", self.snap()["su_kien"][-1]["text"])

    def test_het_3000_ms_ghi_nofix_roi_di(self):
        self.bat_dau()
        self.toi(A)
        self.frame("ACK", 5, "POSE", "HOLD")             # HOLD không được áp -> không tính
        self.chay(0.7)
        self.frame("EVT", 1000, "POSE_FIX", 400, 0, 0, "HOLD")
        self.chay(2.7)
        self.assertEqual(len(self.gotos()), 1)
        self.chay(0.4)
        self.assertEqual(len(self.gotos()), 2)
        r, = self.dong("NOFIX")
        self.assertEqual((r["co_pose"], r["loai_pose"], r["tag_id"]), ("0", "", ""))
        self.assertTrue(3000 <= int(r["cho_pose_ms"]) <= 3200, r)
        self.assertTrue(any("NOFIX" in n["text"] and n["bad"] for n in self.snap()["su_kien"]))

    def test_nhuc_nhich_dem_lai_tu_dau(self):
        self.bat_dau()
        self.toi(A)
        self.chay(0.3)
        self.chay(0.1, v=40)                             # nhúc nhích trước khi đủ t_on
        self.chay(0.4)
        self.chay(2.0)                                   # đã ổn định, đang chờ POSE
        self.chay(0.1, w=60)                             # nhúc nhích lúc chờ POSE: t_max cũng đếm lại
        self.chay(2.5)
        self.assertEqual((len(self.gotos()), self.dong("NOFIX")), (1, []))
        self.chay(1.5)
        self.assertEqual(len(self.gotos()), 2)
        self.assertGreater(int(self.dong("NOFIX")[0]["cho_on_dinh_ms"]), 2500)

    def test_mot_mau_nhuc_nhich_giua_hai_tick_cung_tinh(self):
        self.bat_dau()
        self.toi(A)
        self.chay(1.0)
        self.t += 0.05
        self.odo(0, 200)                                 # một khung duy nhất, không có tick
        self.t += 0.05
        self.odo()
        self.fix()                                       # POSE ngay sau đó: chưa đủ ổn định lại
        self.chay(0.2)
        self.assertEqual(len(self.gotos()), 1)

    def test_mat_odo_thi_khong_di(self):
        self.bat_dau()
        self.toi(A)
        for _ in range(120):
            self.t += 0.1
            self.sta("DONE")
            self.step(0.0)
        self.assertEqual(len(self.gotos()), 1)
        self.assertTrue(any("chưa đứng yên" in n["text"] for n in self.snap()["su_kien"]))

    def test_pause_luc_cho_thi_huy(self):
        self.bat_dau()
        self.toi(A)
        self.chay(0.3)
        self.route.command("PAUSE", "w1")
        self.chay(5)
        self.assertEqual((self.snap()["chay"], len(self.gotos())), (False, 1))
        self.assertIn("đứng chờ", self.snap()["ly_do"])

    def test_stop_huy_va_xe_la_chay_luc_cho(self):
        self.bat_dau()
        self.toi(A)
        self.chay(0.3)
        self.chay(0.5, mode="RUN")
        self.assertIn("lúc đứng chờ", self.snap()["ly_do"])
        self.assertEqual(len(self.gotos()), 1)

    def test_moc_cuoi_cung_cho_roi_moi_xong(self):
        self.bat_dau(A)
        self.toi(A)
        self.assertTrue(self.snap()["chay"])
        self.chay(0.7)
        self.fix()
        self.chay(0.1)
        self.assertEqual((self.snap()["chay"], self.snap()["xong"]), (False, True))
        self.assertEqual(len(self.dong("CO_POSE")), 1)

    def test_xoay_cho_truoc_turn_va_sau_turn_done(self):
        self.assertTrue(self.route.start_route("w1", [{"i": A[0], "j": A[1], "xoay": 90},
                                                      {"i": B[0], "j": B[1]}])["ok"])
        self.run_leg()
        self.toi(A)
        self.assertNotIn("TURN", self.link.names())
        self.chay(4.0)                                   # NOFIX -> TURN
        self.assertEqual(self.link.names(), ["GOTO", "TURN"])
        self.chay(0.5, w=800, mode="RUN")
        self.t += 0.5
        self.odo(0, 300)
        self.frame("EVT", 2000, "TURN_DONE", 1571, 1575, 4)
        self.sta("DONE")
        self.step()
        self.assertEqual(len(self.gotos()), 1)
        self.chay(0.7)
        self.fix()
        self.chay(0.1)
        self.assertEqual(self.link.names(), ["GOTO", "TURN", "GOTO"])
        self.assertEqual(len(self.dong("NOFIX")) + len(self.dong("CO_POSE")), 2)

    def test_nghi_giua_vong_van_it_nhat_3_giay_tu_luc_toi(self):
        self.assertTrue(self.route.start_route("w1", [A, B, A], 2)["ok"])
        for cell in (A, B):
            self.run_leg()
            self.toi(cell)
            self.chay(0.7)
            self.fix()
            self.chay(0.1)
        self.run_leg()
        self.toi(A)
        t0 = self.t
        self.chay(0.7)
        self.fix()
        self.chay(0.1)
        self.assertTrue(self.snap()["nghi"])
        self.chay(1.9)
        self.assertEqual(len(self.gotos()), 3)
        self.chay(0.5)
        self.assertEqual(len(self.gotos()), 4)
        self.assertLess(self.t - t0, 3.6)

    def test_cau_hinh_sai_thi_khong_chay(self):
        def hong():
            raise ValueError("hong")
        self.route.attach_wait(hong)
        res = self.route.start_route("w1", [A])
        self.assertEqual((res["ok"], res["ma_loi"]), (False, "CHAN"))
        self.assertEqual(self.link.names(), [])


class TestCauHinh(unittest.TestCase):
    def test_file_that(self):
        d = cho_pose.doc_cau_hinh()                         # t_max_ms có thể bị file .local ghi đè
        self.assertEqual(d, dict(CHO, t_max_ms=d["t_max_ms"], quet_tag=True, quet_tag_r_m=d["quet_tag_r_m"]))

    def test_sai_bi_tu_choi(self):
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / "c.json"
            for bad in ({}, dict(CHO, v_mm_s=500), dict(CHO, t_max_ms="3000")):
                p.write_text(json.dumps(bad))
                with self.assertRaises(ValueError):
                    cho_pose.doc_cau_hinh(p)

    def test_thong_tin_pose(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertIsNone(cho_pose.thong_tin_pose(d, 1))
            (pathlib.Path(d) / cho_pose.TEN_FILE_POSE).write_text(
                json.dumps({"pose": [{"seq": 1, "conf": 0.5, "tags": [[2, 1.0]]}]}))
            self.assertEqual(cho_pose.thong_tin_pose(d, 1)["tags"], [[2, 1.0]])
            self.assertIsNone(cho_pose.thong_tin_pose(d, 2))

    def test_ten_file_khop_localize_va_app_co_noi(self):
        goc_ = pathlib.Path(cho_pose.__file__).resolve().parents[1]
        self.assertIn(f'POSE_INFO_NAME = "{cho_pose.TEN_FILE_POSE}"', (goc_ / "pi_nav/localize.py").read_text())
        self.assertIn("attach_wait(cho_pose.doc_cau_hinh", (goc_ / "pi_map/app.py").read_text())


if __name__ == "__main__":
    unittest.main()
