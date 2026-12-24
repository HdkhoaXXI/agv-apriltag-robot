# -*- coding: utf-8 -*-
"""Tự mở bản đồ khớp phòng firmware. Chỉ tệp tạm và lớp đọc giả: không ESP, không apriltag.yaml thật."""
import os
import shutil
import tempfile
import unittest

import test_lap_duong as ld            # đặt đường dẫn + hàng rào phần cứng  # noqa: F401
import tests  # noqa: F401, E402  (cô lập trạng thái máy thật)
import app as webapp
import quyen_thu
import live_state
import map_store
import xuat_phong as X
from lap_duong import tuong_phong as T

FW = T.chu_nhat(T.KHUNG_FW)
CHU_L = [[-1510, -1000], [1355, -1000], [1355, 200], [105, 200], [105, 1200], [-1510, 1200]]
TAILNET = {"REMOTE_ADDR": "100.64.0.9"}


class Base(unittest.TestCase):
    """Bản đồ đang dùng = default (khung firmware); xe nạp phòng chữ L."""

    def setUp(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        yml = os.path.join(d, "apriltag.yaml")
        shutil.copy(webapp.TAG_CFG, yml)
        cu = (webapp.TAG_CFG, webapp.TAG_LOG, webapp.STATE, webapp.CTL, map_store.USER_DIR)
        self.addCleanup(self._tra, cu)
        self.t = 100.0
        webapp.TAG_CFG, webapp.TAG_LOG, webapp.CTL = yml, os.path.join(d, "log"), None
        webapp.STATE = live_state.LiveState(clock=lambda: self.t)
        map_store.USER_DIR = map_store.Path(d) / "maps"
        webapp._MA_CACHE.clear()
        self.c = quyen_thu.may()

    def _tra(self, cu):
        webapp.TAG_CFG, webapp.TAG_LOG, webapp.STATE, webapp.CTL, map_store.USER_DIR = cu

    def room(self, khung=CHU_L, ten="lab"):
        webapp.STATE.apply({"kind": "EVT", "t_ms": 1, "code": "ROOM", "ten": ten, "ma": X.ma_khung(khung)})

    def ban_do(self, ten, khung=CHU_L):
        path = map_store.new_empty_map(ten, T.KHUNG_FW)
        f = os.path.basename(path)
        self.assertEqual(map_store.save_room(f, T.TUONG_MAC_DINH, khung), "")
        return f

    def tu_mo(self, nhap=False, addr=TAILNET):
        return self.c.post("/api/phong/tu-mo", json={"nhap": nhap}, environ_base=addr)

    def ly_do(self, **kw):
        return self.tu_mo(**kw).get_json()["ly_do"]


class TestTuMo(Base):
    def test_khong_ban_trung(self):
        self.room()
        j = self.tu_mo().get_json()
        self.assertEqual((j["ly_do"], j["trung"], j["ma"]), ("KHONG_CO", [], X.ma_khung(CHU_L)))
        self.assertEqual(map_store.dang_dung()["file"], "default.json")

    def test_mot_ban_trung_thi_doi_va_ghi_mot_dong(self):
        f = self.ban_do("Phòng L")
        self.room()
        j = self.tu_mo().get_json()
        self.assertEqual((j["ly_do"], j["file"], j["name"]), ("DOI", f, "Phòng L"))
        self.assertEqual(map_store.dang_dung()["file"], f)
        ev = [e["text"] for e in webapp.STATE.snapshot()["events"]]
        self.assertEqual(sum("tự mở bản đồ" in s for s in ev), 1, ev)

    def test_hai_trinh_duyet_chi_doi_mot_lan(self):
        self.ban_do("Phòng L")
        self.room()
        self.assertEqual([self.ly_do(), self.ly_do()], ["DOI", "KHOP"])

    def test_hai_ban_trung_thi_khong_doi(self):
        ten = [self.ban_do("A"), self.ban_do("B")]
        self.room()
        j = self.tu_mo().get_json()
        self.assertEqual(j["ly_do"], "NHIEU")
        self.assertEqual([m["file"] for m in j["trung"]], ten)
        self.assertEqual(set(j["trung"][0]), {"file", "name", "ma", "so_tag", "modified"})
        self.assertEqual(map_store.dang_dung()["file"], "default.json")

    def test_mat_lien_ket_va_firmware_cu(self):
        self.ban_do("Phòng L")
        self.assertEqual(self.ly_do(), "CHUA_ROOM")                  # firmware cũ: không có ROOM
        self.room()
        webapp.STATE.clear_room()                                    # mất esp.sock: quên phòng
        self.assertEqual(self.ly_do(), "CHUA_ROOM")
        self.assertEqual(map_store.dang_dung()["file"], "default.json")

    def test_xe_run_hoac_co_nhap_thi_khong_doi(self):
        self.ban_do("Phòng L")
        self.room()
        webapp.STATE.apply({"kind": "STA", "mode": "RUN"})
        self.assertEqual(self.ly_do(), "RUN")
        webapp.STATE.apply({"kind": "STA", "mode": "IDLE"})
        self.assertEqual(self.ly_do(nhap=True), "NHAP")
        self.assertEqual(self.c.post("/api/phong/tu-mo", json={}, environ_base=TAILNET).get_json()["ly_do"], "NHAP")
        self.assertEqual(map_store.dang_dung()["file"], "default.json")

    def test_hang_rao_ip_va_api_chi_doc(self):
        self.ban_do("Phòng L")
        self.room()
        self.assertEqual(self.tu_mo(addr={"REMOTE_ADDR": "192.168.1.5"}).status_code, 403)
        j = self.c.get("/api/phong/ban-do").get_json()
        self.assertEqual([m["name"] for m in j["trung"]], ["Phòng L"])
        self.assertEqual(map_store.dang_dung()["file"], "default.json")

    def test_cache_theo_mtime(self):
        f = self.ban_do("Phòng L")
        self.room()
        self.assertEqual(len(self.c.get("/api/phong/ban-do").get_json()["trung"]), 1)
        self.assertEqual(map_store.save_room(f, T.TUONG_MAC_DINH, FW), "")
        self.assertEqual(self.c.get("/api/phong/ban-do").get_json()["trung"], [])


if __name__ == "__main__":
    unittest.main()
