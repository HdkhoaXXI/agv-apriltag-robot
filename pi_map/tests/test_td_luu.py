# -*- coding: utf-8 -*-
"""Chạy tiếp lộ trình sau khi dừng. CHỈ máy chủ giả, đồng hồ giả, file tạm."""
import json
import pathlib
import tempfile
import unittest

import test_ctl_lotrinh as goc          # (+ hàng rào nohw)

import td_luu

A, B = goc.A, goc.B


class TestTienDo(goc.CsvBase):
    def setUp(self):
        super().setUp()
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.tep = pathlib.Path(d.name) / "td.json"
        self.route.attach_progress(self.tep)

    def chay(self):
        self.route.watch.khoa = False
        self.assertTrue(self.route.start_route("w1", [dict(A), dict(B)] if isinstance(A, dict) else [A, B])["ok"])

    def stop(self):
        self.route.command("STOP", "w1")
        self.route.unlock()
        self.sta("IDLE")

    def pose(self, loc=2, x=300):
        self.frame("ODO", 1000, 0, 0, 0, 0, 0)
        self.frame("LOG", 1000, f"pose x {x} y 0 mm th 0.0 do; o (6;4); IDLE loc {loc}")

    def lenh(self):
        return [x for x in self.link.names() if x in ("GOTO", "GO", "STOP", "PAUSE")]

    def test_stop_luu_va_can_pose_moi_chay_tiep(self):
        self.chay()
        self.stop()
        self.assertEqual(json.loads(self.tep.read_text())["k"], 0)
        self.assertEqual(self.route.chay_tiep("w1")["ma_loi"], "CAN_POSE")
        self.pose(loc=0)
        self.assertFalse(self.route.tien_do_info()["pose_ok"])
        self.pose()
        res = self.route.chay_tiep("w1")
        self.assertTrue(res["ok"], res)
        self.assertEqual(self.lenh(), ["GOTO", "STOP", "GOTO"])
        self.assertIsNone(self.route.tien_do_info())
        self.assertFalse(self.tep.exists())

    def test_camera_ap_pose_cung_tinh_hold_thi_khong(self):
        self.chay()
        self.stop()
        n = self.state.n_pose
        self.state.apply({"kind": "EVT", "code": "POSE_FIX", "fix_kind": "HOLD"})
        self.assertEqual(self.state.n_pose, n)
        self.state.apply({"kind": "EVT", "code": "POSE_FIX", "fix_kind": "BLEND"})
        self.assertTrue(self.route.tien_do_info()["pose_ok"])

    def test_con_sau_khoi_dong_lai_nhung_doi_pose_moi(self):
        self.chay()
        self.stop()
        self.pose()
        self.route._td = None
        self.route.attach_progress(self.tep)
        self.assertEqual((self.route.tien_do_info()["con"], self.route.tien_do_info()["pose_ok"]), (2, False))

    def test_sua_xoa_moc_thi_mat_tien_do(self):
        self.chay()
        self.stop()
        self.assertTrue(self.route.clear_points()["ok"])
        self.assertIsNone(self.route.tien_do_info())
        self.assertFalse(self.tep.exists())
        self.assertEqual(self.route.chay_tiep("w1")["ma_loi"], "CHUA_CO")

    def test_dang_pause_thi_GO_khong_can_pose(self):
        self.chay()
        self.sta("PAUSE")
        self.assertTrue(self.route.chay_tiep("w1")["ok"])
        self.assertEqual(self.lenh(), ["GOTO", "GO"])

    def test_pause_vi_can_hoac_nofix_doi_pose_moi(self):
        self.chay()
        for why in ("BUMP", "LIMIT", "NOFIX", "STALL_L", "STALL_R"):
            self.sta("RUN")
            self.state.apply({"kind": "EVT", "code": "PAUSE", "why": why})
            self.sta("PAUSE")
            self.state.apply({"kind": "EVT", "code": "PAUSE", "why": "USER"})      # không xoá yêu cầu
            self.assertEqual(self.route.chay_tiep("w1")["ma_loi"], "CAN_POSE", why)
            self.pose(x=0)                                                         # chỉ xem
            self.assertEqual((self.state.can_pose(), self.state.can_pose_vi()), (True, why))
            self.pose()
            self.assertEqual((self.state.can_pose(), self.state.can_pose_vi()), (False, ""), why)
        self.assertEqual(self.lenh(), ["GOTO"])
        self.assertTrue(self.route.chay_tiep("w1")["ok"])
        self.assertEqual(self.lenh(), ["GOTO", "GO"])

    def test_pause_do_nguoi_bam_khong_doi_pose(self):
        self.chay()
        self.sta("RUN")
        self.state.apply({"kind": "EVT", "code": "PAUSE", "why": "USER"})
        self.assertFalse(self.state.can_pose())

    def test_pause_khong_co_lo_trinh_thi_khong_gui_GO(self):
        self.route.watch.khoa = False
        self.sta("PAUSE")
        self.assertEqual(self.route.chay_tiep("w1")["ma_loi"], "CHUA_CO")
        self.assertEqual(self.lenh(), [])

    def test_chay_tu_moc_dau_xoa_tien_do(self):
        self.chay()
        self.stop()
        self.chay()
        self.assertIsNone(self.route.tien_do_info())
        self.assertEqual(self.route.snapshot()["da_toi"], 0)

    def test_lenh_pose_khong_tham_so_khong_mo_khoa(self):
        self.chay()
        self.stop()
        self.pose(x=0)                          # `pose` chỉ xem: trả đúng vị trí đang có
        self.assertEqual(self.route.chay_tiep("w1")["ma_loi"], "CAN_POSE")
        self.pose(x=300)                        # đặt toạ độ: vị trí đổi
        self.assertTrue(self.route.tien_do_info()["pose_ok"])

    def test_file_hong(self):
        self.tep.write_text("{")
        self.assertIsNone(td_luu.doc(self.tep))


if __name__ == "__main__":
    unittest.main()
