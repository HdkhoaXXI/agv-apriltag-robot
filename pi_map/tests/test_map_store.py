"""Test lưu / mở / xoá bản đồ người dùng."""
import sys, os, json, shutil, tempfile, unittest
from pathlib import Path
import yaml
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import tests                                          # noqa: F401, E402  (rào phần cứng + apriltag.yaml)
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import map_store
import quyen_thu


class TestMapStore(unittest.TestCase):
    def setUp(self):
        self._orig = map_store.USER_DIR
        self._tmp = tempfile.mkdtemp()
        map_store.USER_DIR = type(map_store.USER_DIR)(self._tmp)

    def tearDown(self):
        map_store.USER_DIR = self._orig
        shutil.rmtree(self._tmp, ignore_errors=True)

    def test_new_save_load_delete(self):
        path = map_store.new_empty_map("Test", {"x_min_mm": -1000, "x_max_mm": 1000,
                                                  "y_min_mm": -1000, "y_max_mm": 1000})
        self.assertTrue(os.path.exists(path))
        fname = os.path.basename(path)
        data = map_store.load_map(fname)
        self.assertIsNotNone(data)
        self.assertEqual(data["name"], "Test")
        self.assertFalse(data["readonly"])
        ok = map_store.delete_map(fname)
        self.assertTrue(ok)
        self.assertIsNone(map_store.load_map(fname))

    # ----- tường đa giác + diện tích chạy (2.0.0) -----
    MOI = [[-1600, -1700], [1400, -1700], [1400, 1900], [-1600, 1900]]
    FW = [[-1510, -1000], [1355, -1000], [1355, 1200], [-1510, 1200]]
    HEP = [[-1510, -1000], [855, -1000], [855, 1200], [-1510, 1200]]
    FW_CN = {"x_min_mm": -1510, "x_max_mm": 1355, "y_min_mm": -1000, "y_max_mm": 1200}   # dạng cũ 2.0.0
    CHU_L = [[-1510, -1000], [1355, -1000], [1355, 200], [105, 200], [105, 1200], [-1510, 1200]]

    def _moi(self):
        return os.path.basename(map_store.new_empty_map("Tuong", {"x_min_mm": -1000, "x_max_mm": 1000,
                                                                  "y_min_mm": -1000, "y_max_mm": 1000}))

    def test_phong_mac_dinh_va_chuyen_4_tuong_cu(self):
        md = map_store.TUONG_MAC_DINH
        self.assertEqual(md, [[-1522, -1577], [1355, -1577], [1355, 1805], [-1522, 1805]])
        d = map_store.load_map("default.json")
        self.assertEqual((d["tuong"], d["khung_chay"]), (md, self.FW))
        f = self._moi()
        p = map_store.USER_DIR / f
        d = json.loads(p.read_text())
        del d["tuong"], d["khung_chay"]                                # tệp cũ không có trường
        p.write_text(json.dumps(d))
        m = map_store.load_map(f)
        self.assertEqual((m["tuong"], m["khung_chay"]), (md, self.FW))
        self.assertNotIn("tuong", json.loads(p.read_text()))          # đọc không ghi đĩa
        d["tuong"] = {"x_min_mm": -900, "x_max_mm": 800, "y_min_mm": -700, "y_max_mm": 600}   # dạng 1.8.5
        p.write_text(json.dumps(d))
        self.assertEqual(map_store.load_map(f)["tuong"], [[-900, -700], [800, -700], [800, 600], [-900, 600]])

    def test_phong_luu_va_nhan_ban(self):
        f = self._moi()
        truoc = map_store.load_map(f)
        self.assertEqual(map_store.save_room(f, self.MOI, self.HEP), "")
        sau = map_store.load_map(f)
        self.assertEqual((sau["tuong"], sau["khung_chay"]), (self.MOI, self.HEP))
        for k in ("bounds", "layers", "grid"):
            self.assertEqual(sau[k], truoc[k], k)
        ban = os.path.basename(map_store.clone_map(f, "Ban sao"))
        self.assertEqual(map_store.load_map(ban)["khung_chay"], self.HEP)

    def test_phong_da_giac_chu_l(self):
        f = self._moi()
        self.assertEqual(map_store.save_room(f, self.MOI, self.CHU_L), "")
        self.assertEqual(map_store.load_map(f)["khung_chay"], self.CHU_L)
        xoay = self.CHU_L[2:] + self.CHU_L[:2]                      # cùng hình, kể từ đỉnh khác -> về dạng chuẩn
        self.assertEqual(map_store.save_room(f, self.MOI, xoay), "")
        self.assertEqual(map_store.load_map(f)["khung_chay"], self.CHU_L)

    def test_phong_tu_choi(self):
        f = self._moi()
        truoc = (map_store.USER_DIR / f).read_text()
        cat = [[0, 0], [1000, 1000], [1000, 0], [0, 1000]]
        for t in (None, cat, self.MOI[:2], [[0, 0], [1.5, 0], [0, 9]]):
            self.assertEqual(map_store.save_room(f, t, self.FW), "SAI", t)
        for sai in ({"x_max_mm": 1300}, {"x_max_mm": 1605}, {"x_min_mm": -2010}, {"x_max_mm": -1260}):
            self.assertEqual(map_store.save_room(f, self.MOI, dict(self.FW_CN, **sai)), "SAI", sai)
        for sai in ([[0, 0], [250, 0], [250, 250]],                              # lẻ số đỉnh
                    [[-1510, -1000], [1355, -900], [1355, 1200], [-1510, 1200]],  # cạnh chéo
                    [[-1510, -1000], [1300, -1000], [1300, 1200], [-1510, 1200]]):  # mép lệch bước 250
            self.assertEqual(map_store.save_room(f, self.MOI, sai), "SAI", sai)
        self.assertEqual((map_store.USER_DIR / f).read_text(), truoc)
        self.assertEqual(map_store.save_room("default.json", self.MOI, self.FW), "CHI_DOC")
        self.assertEqual(map_store.save_room("khong_co.json", self.MOI, self.FW), "KHONG_CO")

    def dir_yaml(self):
        if not hasattr(self, "_yaml_dir"):
            self._yaml_dir = tempfile.mkdtemp()
            self.addCleanup(shutil.rmtree, self._yaml_dir)
        return self._yaml_dir

    def _api(self, sta=None, route=None):
        import app as webapp
        cu = (webapp.STATE.sta_now, webapp.CTL, webapp._route)
        self.addCleanup(lambda: (setattr(webapp.STATE, "sta_now", cu[0]), setattr(webapp, "CTL", cu[1]),
                                 setattr(webapp, "_route", cu[2])))
        yaml_tam = Path(self.dir_yaml()) / "apriltag.yaml"          # KHÔNG ghi file thật
        if not yaml_tam.exists():
            shutil.copy(webapp.APRILTAG_YAML, yaml_tam)
        self.addCleanup(setattr, webapp, "TAG_CFG", webapp.TAG_CFG)
        self.addCleanup(setattr, webapp, "TAG_LOG", webapp.TAG_LOG)
        webapp.TAG_CFG, webapp.TAG_LOG = str(yaml_tam), str(yaml_tam) + ".log"
        webapp.STATE.sta_now = lambda: sta or {"mode": "IDLE", "age_s": 0.1}
        webapp.CTL = None if route is None else object()
        webapp._route = lambda: type("R", (), {"snapshot": lambda self: route})()
        return quyen_thu.may()

    def test_phong_api_cap_nhat_va_ban_dang_dung(self):
        import app as webapp
        import tag_table
        import navconfig
        c = self._api()
        f = self._moi()
        self.assertEqual(c.get("/api/map-dang-dung").get_json()["file"], "default.json")
        with open(webapp.TAG_CFG, "rb") as fh:
            goc = fh.read()
        r = c.post(f"/api/map/{f}/dung", json={"tuong": self.MOI, "khung": self.HEP})
        self.assertEqual((r.status_code, r.get_json()["dang_dung"]["tuong"]), (200, self.MOI))
        d = c.get("/api/map-dang-dung").get_json()
        self.assertEqual((d["file"], d["name"], d["tuong"], d["khung"]), (f, "Tuong", self.MOI, self.HEP))
        self.assertEqual(map_store.tuong_phong.tuong_dang_dung(map_store.USER_DIR), self.MOI)  # tagview đọc
        # room_* = khung bao đa giác; map.x/y và phần còn lại giữ nguyên; file vẫn nạp được; có sao lưu
        cu, moi = yaml.safe_load(goc), yaml.safe_load(Path(webapp.TAG_CFG).read_text(encoding="utf-8"))
        self.assertEqual(tag_table.room_bounds_mm(moi), {"x": (-1600, 1400), "y": (-1700, 1900)})
        for k in ("x_min_m", "x_max_m", "y_min_m", "y_max_m"):
            self.assertEqual(moi["map"][k], cu["map"][k], k)
        self.assertEqual(moi["tags"], cu["tags"])
        navconfig.load_config(webapp.TAG_CFG)
        self.assertEqual(len([n for n in os.listdir(self.dir_yaml()) if "_web_" in n]), 1)
        self.assertEqual([m["file"] for m in map_store.list_maps()], ["default.json", f])
        r = c.post("/api/map/default.json/dung", json={})          # chọn lại bản chỉ đọc: được
        self.assertEqual(r.get_json()["dang_dung"]["tuong"], map_store.TUONG_MAC_DINH)

    def test_room_luon_gom_vung_dinh_vi_va_tag(self):
        import app as webapp
        import tag_table
        import navconfig
        self._api()
        nho = {"x_min_mm": -300, "x_max_mm": 300, "y_min_mm": -300, "y_max_mm": 300}
        tag_table.set_room(webapp.TAG_CFG, nho)
        doc = yaml.safe_load(Path(webapp.TAG_CFG).read_text(encoding="utf-8"))
        room = tag_table.room_bounds_mm(doc)
        self.assertLessEqual(room["x"][0], 1000 * doc["map"]["x_min_m"])
        self.assertGreaterEqual(room["y"][1], max(t["y_mm"] for t in doc["tags"]))
        navconfig.load_config(webapp.TAG_CFG)
        self.assertFalse(tag_table.set_room(webapp.TAG_CFG, nho))   # không đổi thì không ghi, không sao lưu thêm

    def test_phong_api_tu_choi(self):
        c = self._api()
        f = self._moi()
        self.assertEqual(c.post("/api/map/default.json/dung", json={"tuong": self.MOI}).status_code, 403)
        for than in ({"tuong": {}}, {"khung": dict(self.FW_CN, x_max_mm=1300)},
                     {"khung": [[-1510, -1000], [1355, -900], [1355, 1200], [-1510, 1200]]},
                     {"tuong": [[0, 0], [500, 0], [500, 500]]}):       # khung không lọt trong tường
            self.assertEqual(c.post(f"/api/map/{f}/dung", json=than).status_code, 400, than)
        self.assertEqual(c.post(f"/api/map/{f}/dung", data="x").status_code, 415)
        self.assertEqual(c.post("/api/map/khong_co.json/dung", json={}).status_code, 404)
        self.assertEqual(map_store.dang_dung()["file"], "default.json")

    def test_tuong_khoa_khi_xe_chay(self):
        f = self._moi()
        chay = {"chay": True, "tam_dung": False}
        for kw in ({"sta": {"mode": "RUN", "age_s": 0.1}}, {"route": chay}):
            r = self._api(**kw).post(f"/api/map/{f}/dung", json={"tuong": self.MOI})
            self.assertEqual((r.status_code, r.get_json()["ma_loi"]), (409, "DANG_CHAY"), kw)
        self.assertEqual(map_store.load_map(f)["tuong"], map_store.TUONG_MAC_DINH)
        self.assertEqual(map_store.dang_dung()["file"], "default.json")
        for kw in ({"sta": {"mode": "DONE", "age_s": 0.1}}, {"sta": {"mode": "PAUSE", "age_s": 0.1}},
                   {"sta": {"mode": "PAUSE", "age_s": 0.1}, "route": {"chay": True, "tam_dung": True}}):
            self.assertEqual(self._api(**kw).post(f"/api/map/{f}/dung", json={}).status_code, 200, kw)

    def test_xoa_ban_dang_dung_ve_mac_dinh(self):
        f = self._moi()
        map_store.dat_dang_dung(f)
        map_store.delete_map(f)
        self._moi()                                                   # trùng tên tệp cũ
        self.assertEqual(map_store.dang_dung()["file"], "default.json")

    def test_ban_sao_dat_ten_tang_dan_va_khong_ghi_de_1012(self):
        """Trước đây hai bản đồ cùng tên dùng cùng một tệp: bản mới GHI ĐÈ bản cũ, không báo gì."""
        f = os.path.basename(map_store.new_empty_map("Phòng A", {"x_min_mm": -100, "x_max_mm": 100,
                                                                 "y_min_mm": -100, "y_max_mm": 100}))
        ten, tep = [], []
        for _ in range(3):
            p = map_store.clone_map(f)                       # không truyền tên: máy chủ tự đặt
            self.assertIsNotNone(p)
            tep.append(os.path.basename(p))
            ten.append(map_store.load_map(os.path.basename(p))["name"])
        self.assertEqual(ten, ["Phòng A (bản sao 1)", "Phòng A (bản sao 2)", "Phòng A (bản sao 3)"])
        self.assertEqual(len(set(tep)), 3)                   # ba tệp KHÁC nhau
        self.assertEqual(len(map_store.list_maps()), 5)      # default + gốc + 3 bản sao
        # bản đồ MỚI trùng tên cũng không ghi đè
        g = os.path.basename(map_store.new_empty_map("Phòng A", {"x_min_mm": -100, "x_max_mm": 100,
                                                                 "y_min_mm": -100, "y_max_mm": 100}))
        self.assertNotEqual(g, f)
        self.assertEqual(len(map_store.list_maps()), 6)

    def test_api_khong_cache_va_clone_tra_ten_tep_1012(self):
        c = self._api()
        self.assertEqual(c.get("/api/maps").headers.get("Cache-Control"), "no-store")
        self.assertEqual(c.get("/").headers.get("Cache-Control"), None)
        f = self._moi()
        r = c.post("/api/map/clone", json={"src": f}).get_json()
        self.assertEqual(r["name"], "Tuong (bản sao 1)")
        self.assertTrue(r["file"].endswith(".json"))
        self.assertEqual(map_store.load_map(r["file"])["name"], "Tuong (bản sao 1)")

    def test_danh_sach_danh_dau_ban_chi_mo_phong_1012(self):
        """Bản đồ có diện tích chạy khác khung firmware: LƯU ĐƯỢC, nhưng phải được đánh dấu."""
        f = self._moi()
        ds = {m["file"]: m for m in map_store.list_maps()}
        self.assertEqual([ds["default.json"]["mo_phong"], ds[f]["mo_phong"]], [False, False])
        self.assertEqual(map_store.save_room(f, self.MOI, self.HEP), "")       # khung hẹp hơn firmware
        self.assertTrue({m["file"]: m for m in map_store.list_maps()}[f]["mo_phong"])

    def test_cannot_delete_default(self):
        self.assertFalse(map_store.delete_map("default.json"))

    def test_clone(self):
        map_store.new_empty_map("Src", {"x_min_mm": 0, "x_max_mm": 100,
                                         "y_min_mm": 0, "y_max_mm": 100})
        path = map_store.clone_map("src.json", "Copy")
        self.assertIsNotNone(path)
        data = map_store.load_map(os.path.basename(path))
        self.assertEqual(data["name"], "Copy")
        self.assertFalse(data["readonly"])

    def test_rename(self):
        map_store.new_empty_map("Old", {"x_min_mm": 0, "x_max_mm": 100,
                                         "y_min_mm": 0, "y_max_mm": 100})
        ok = map_store.rename_map("old.json", "New Name")
        self.assertTrue(ok)
        data = map_store.load_map("old.json")
        self.assertEqual(data["name"], "New Name")

    def test_list_maps(self):
        map_store.new_empty_map("A", {"x_min_mm": 0, "x_max_mm": 1, "y_min_mm": 0, "y_max_mm": 1})
        maps = map_store.list_maps()
        names = [m["name"] for m in maps]
        self.assertIn("A", names)

    def test_version_increments(self):
        map_store.new_empty_map("V", {"x_min_mm": 0, "x_max_mm": 1, "y_min_mm": 0, "y_max_mm": 1})
        d = map_store.load_map("v.json")
        v1 = d["version"]
        map_store.save_map(d, "v.json")
        d2 = map_store.load_map("v.json")
        self.assertEqual(d2["version"], v1 + 1)

    # --- 10/12: lỗi 500 thật trong journal lúc 02:39:27 (POST /api/obstacles đọc file đang ghi) ---

    def test_ghi_ban_do_la_nguyen_tu_khong_ai_thay_tep_cut_1012(self):
        """Giữa lúc save_map ghi, người đọc phải thấy BẢN CŨ nguyên vẹn, không bao giờ thấy tệp cụt."""
        map_store.new_empty_map("At", {"x_min_mm": 0, "x_max_mm": 100,
                                        "y_min_mm": 0, "y_max_mm": 100})
        d = map_store.load_map("at.json")
        d["name"] = "At 2"
        thay = []
        that = map_store.os.replace

        def replace_gia(a, b):                   # đúng lúc đổi tên: bản cũ vẫn phải đọc được
            thay.append(map_store.load_map("at.json"))
            return that(a, b)

        map_store.os.replace = replace_gia
        try:
            map_store.save_map(d, "at.json")
        finally:
            map_store.os.replace = that
        self.assertEqual(len(thay), 1)
        self.assertEqual(thay[0]["name"], "At")              # chưa đổi: vẫn là bản cũ
        self.assertEqual(map_store.load_map("at.json")["name"], "At 2")
        self.assertEqual(list(Path(self._tmp).glob("*.tam")), [])   # không để lại tệp tạm

    def test_ban_do_cut_tra_None_chu_khong_nem_loi_1012(self):
        """Tệp rỗng / không phải JSON: load_map trả None (API ra 404) thay vì lỗi 500."""
        for noi_dung in ("", "{", "null", "[1, 2]"):
            (Path(self._tmp) / "hong.json").write_text(noi_dung)
            self.assertIsNone(map_store.load_map("hong.json"), noi_dung)
        self.assertNotIn("hong.json", [m["file"] for m in map_store.list_maps()])


if __name__ == "__main__":
    unittest.main()
