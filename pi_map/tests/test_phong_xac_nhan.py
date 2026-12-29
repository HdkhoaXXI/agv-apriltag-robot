# -*- coding: utf-8 -*-
"""Người xác nhận phòng trước lệnh chạy. ESP là máy chủ giả của test_esp_ctl; bản đồ trong thư mục tạm."""
import os
import shutil
import unittest

import test_ctl_lotrinh as lt
import tests  # noqa: F401, E402  (cô lập trạng thái máy thật)
import app as webapp
import quyen_thu
import esp_ctl
import map_store
import xac_nhan
import xuat_phong as X
from lap_duong import tuong_phong as T

M, A, B = lt.M, lt.A, lt.B
FW_MA = X.ma_khung(T.KHUNG_FW)


class TestPhien(unittest.TestCase):
    def test_doi_khoa_hoac_moi_thi_phai_xac_nhan_lai(self):
        p = xac_nhan.PhienXacNhan()
        ma, da = p.xem("a")
        self.assertFalse(da)
        self.assertFalse(p.xac_nhan("sai"))
        self.assertTrue(p.xac_nhan(ma))
        self.assertEqual(p.xem("a"), (ma, True))
        ma2, da = p.xem("b")
        self.assertEqual((ma2 != ma, da, p.xac_nhan(ma)), (True, False, False))
        p.xac_nhan(ma2)
        p.moi()
        self.assertFalse(p.xem("b")[1])


class TestApi(lt.RouteBase):
    def setUp(self):
        super().setUp()
        self.va_xn.stop()                                   # test này chạy bước xác nhận THẬT
        yml = os.path.join(self.tmp.name, "apriltag.yaml")
        shutil.copy(webapp.TAG_CFG, yml)
        cu = (webapp.TAG_CFG, webapp.TAG_LOG, webapp.STATE, webapp.CTL, map_store.USER_DIR, webapp.XAC_NHAN)
        self.addCleanup(self._tra, cu)
        webapp.TAG_CFG, webapp.TAG_LOG = yml, os.path.join(self.tmp.name, "log")
        webapp.STATE, webapp.CTL, webapp.XAC_NHAN = self.state, self.watch, xac_nhan.PhienXacNhan()
        map_store.USER_DIR = map_store.Path(self.tmp.name) / "maps"
        self.sta("IDLE")
        esp_ctl.set_room()                                  # test khác có thể đã đổi danh sách ô

    def _tra(self, cu):
        webapp.TAG_CFG, webapp.TAG_LOG, webapp.STATE, webapp.CTL, map_store.USER_DIR, webapp.XAC_NHAN = cu

    def room(self, ma=FW_MA):
        self.state.apply({"kind": "EVT", "t_ms": 1, "code": "ROOM", "ten": "lab", "ma": ma})

    def post(self, path, ip="127.0.0.1", **body):
        return quyen_thu.may().post("/api/ctl/" + path, json=dict(body, cid="w1"),
                                             environ_base={"REMOTE_ADDR": ip})

    def hoi(self, path="goto", **body):
        j = self.post(path, **(body or {"i": 1, "j": 1})).get_json()
        self.assertEqual(j["ma_loi"], "CHUA_XN", j)
        return j["xn"]

    def test_moi_lenh_chay_bi_chan_toi_khi_xac_nhan(self):
        self.room()
        xn = self.hoi()
        self.assertEqual((xn["ten_room"], xn["ma"], xn["ten_map"] != "", xn["n_tag"] > 0), ("lab", FW_MA, True, True))
        self.hoi("route", diem=M(A, B))
        self.hoi("route", diem=M(A, B, A), so_vong=0)
        self.hoi("tiep")
        self.hoi("xoay", goc=90)
        self.zero_bytes()
        self.assertEqual(self.post("xac_nhan", phien=xn["phien"]).status_code, 200)
        self.assertTrue(self.post("goto", i=1, j=1).get_json()["ok"])     # "trình duyệt 2": không hỏi lại
        self.assertEqual(self.link.names(), ["GOTO"])

    def test_pause_stop_luon_di(self):
        self.room()
        for p, lenh in (("pause", "PAUSE"), ("stop", "STOP")):
            self.assertTrue(self.post(p).get_json()["ok"], p)
        self.assertEqual(self.link.names(), ["PAUSE", "STOP"])

    def test_doi_ma_room_hoac_doi_ban_do_thi_hoi_lai(self):
        self.room()
        self.assertEqual(self.post("xac_nhan", phien=self.hoi()["phien"]).status_code, 200)
        self.room("deadbeef")                                 # đổi phòng rồi quay lại: vẫn là phiên mới
        self.room()
        xn = self.hoi()
        self.post("xac_nhan", phien=xn["phien"])
        r = quyen_thu.may().post("/api/map/default.json/dung", json={})
        self.assertTrue(r.get_json()["ok"], r.get_json())
        moi = self.hoi()
        self.assertNotEqual(moi["phien"], xn["phien"])
        cu = self.post("xac_nhan", phien=xn["phien"])         # hộp hỏi cũ còn treo ở máy khác
        self.assertEqual((cu.status_code, cu.get_json()["ma_loi"]), (409, "CU"))
        self.zero_bytes()

    def test_firmware_cu_van_hoi(self):
        xn = self.hoi()
        self.assertEqual((xn["ma"], xn["ten_room"]), (None, None))

    def test_so_tag_lay_tu_tep_ban_do_va_chi_bao_yaml_khi_khac(self):
        co = len(map_store.load_map("default.json")["tags"])
        xn = self.hoi()
        yml = len(webapp.tag_table.table(webapp.TAG_CFG)["tags"])
        self.assertEqual((xn["n_tag"], "ten_xem" in xn), (co, False))
        ten = os.path.basename(map_store.new_empty_map("it tag", {"x_min_mm": -1000, "x_max_mm": 1000,
                                                                  "y_min_mm": -1000, "y_max_mm": 1000}))
        map_store.dat_dang_dung(ten)
        xn = self.hoi()
        self.assertEqual((xn["n_tag"], xn["n_tag_yaml"]), (0, yml))
        self.assertEqual(webapp.ctl_info(True)["map_dung"], {"file": ten, "name": "it tag"})

    def test_web_khoa_thi_bao_khoa_va_ip_ngoai_khong_xac_nhan_duoc(self):
        xn = self.hoi()
        self.assertEqual(self.post("xac_nhan", ip="192.168.1.2", phien=xn["phien"]).status_code, 403)
        self.watch.khoa = True
        self.assertNotEqual(self.post("tiep").get_json()["ma_loi"], "CHUA_XN")
        self.zero_bytes()


if __name__ == "__main__":
    unittest.main()
