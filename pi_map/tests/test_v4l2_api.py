# -*- coding: utf-8 -*-
"""API cấu hình camera v4l2 của pi_map – **TÁI DÙNG module của Agvtag**, chạy bằng CAMERA GIẢ LẬP.

KHÔNG chạm camera thật: `v4l2_cfg.make_monitor(sim=True)` dùng `v4l2mon.SimCamera` (không gọi
`v4l2-ctl`), thư mục lưu là thư mục TẠM (không phải `data/v4l2/` thật).

Test khẳng định:
  · pi_map gọi ĐÚNG `pi_nav/tagview/v4l2mon.py` (không có bản sao danh sách / thứ tự / định dạng);
  · file lưu từ pi_map có trường `nguon = "pi_map, khong co thong ke anh"` và cùng định dạng tagview;
  · `/api/v4l2/apply` KHÔNG ghi gì khi thiếu xác nhận của người dùng;
  · ghi đúng thứ tự `auto_exposure` → `exposure_time_absolute` và đọc lại so khớp.
"""
import ast
import json
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PI_MAP = os.path.dirname(HERE)
sys.path.insert(0, PI_MAP)

import app as webapp
import quyen_thu
import live_state
import v4l2_cfg


class TestDungChungModuleTagview(unittest.TestCase):
    def test_v4l2mon_la_file_cua_tagview(self):
        duong = os.path.abspath(v4l2_cfg.v4l2mon.__file__)
        self.assertEqual(duong, os.path.join(os.path.dirname(PI_MAP), "pi_nav", "tagview", "v4l2mon.py"))

    def test_cung_thu_muc_data_v4l2(self):
        """Chế độ THẬT dùng đúng thư mục `data/v4l2/` của tagview (không sinh thư mục riêng)."""
        self.assertEqual(v4l2_cfg.v4l2mon.HIST_DIR,
                         os.path.join(os.path.dirname(PI_MAP), "data", "v4l2"))

    def test_pi_map_khong_co_ban_sao_danh_sach_control(self):
        """Hàng rào: mã pi_map không được định nghĩa lại ALLOW_CTRLS / DENY_RE / ORDER_RANK."""
        for n in sorted(os.listdir(PI_MAP)):
            if not n.endswith(".py"):
                continue
            with open(os.path.join(PI_MAP, n), encoding="utf-8") as fh:
                tree = ast.parse(fh.read(), n)
            ten = {t.id for node in ast.walk(tree) if isinstance(node, ast.Assign)
                   for t in node.targets if isinstance(t, ast.Name)}
            for xau in ("ALLOW_CTRLS", "DENY_RE", "ORDER_RANK"):
                self.assertNotIn(xau, ten, f"{n} dinh nghia lai {xau} (phai dung cua v4l2mon)")


class TestApiV4l2(unittest.TestCase):
    """Camera GIẢ LẬP + thư mục tạm."""

    @classmethod
    def setUpClass(cls):
        webapp.app.config["TESTING"] = True
        cls.cli = quyen_thu.may()

    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="agvmap_v4l2_test_")
        self.cu, self.cu_sta = webapp.V4L2, webapp.STATE
        webapp.STATE = live_state.LiveState()          # test khác có thể để lại $STA = RUN
        webapp.V4L2 = v4l2_cfg.make_monitor(sim=True, folder=self.folder)

    def tearDown(self):
        webapp.V4L2, webapp.STATE = self.cu, self.cu_sta
        shutil.rmtree(self.folder, ignore_errors=True)

    def _luu(self, note="ghi chu thu"):
        return self.cli.post("/api/v4l2/save", json={"note": note}).get_json()

    def test_luc_dau_khong_co_file_nao(self):
        d = self.cli.get("/api/v4l2/list").get_json()
        self.assertEqual(d["files"], [])
        self.assertEqual(d["device"], "sim")
        self.assertEqual(d["folder"], self.folder)

    def test_luu_ghi_ro_nguon_pi_map(self):
        j = self._luu("dat chuan anh")
        self.assertTrue(j["ok"], j)
        self.assertEqual(j["nguon"], "pi_map, khong co thong ke anh")
        with open(os.path.join(self.folder, j["file"]), encoding="utf-8") as fh:
            doc = json.load(fh)
        # cùng định dạng file với tagview + trường nguồn
        for k in ("time", "device", "reason", "note", "prev_file", "changed", "stats", "controls"):
            self.assertIn(k, doc, k)
        self.assertEqual(doc["stats"], {"nguon": "pi_map, khong co thong ke anh"})
        self.assertEqual(doc["note"], "dat chuan anh")
        self.assertIn("pi_map", doc["reason"])
        self.assertIn("exposure_time_absolute", doc["controls"])

    def test_ten_file_dung_quy_uoc_tagview(self):
        j = self._luu()
        self.assertIsNotNone(v4l2_cfg.v4l2mon.parse_snapshot_name(j["file"]), j["file"])

    def test_list_moi_nhat_truoc(self):
        a, b = self._luu("mot"), self._luu("hai")
        self.assertNotEqual(a["file"], b["file"])           # không bao giờ ghi đè
        files = [it["file"] for it in self.cli.get("/api/v4l2/list").get_json()["files"]]
        self.assertEqual(files, sorted(files, reverse=True))
        it = self.cli.get("/api/v4l2/list").get_json()["files"][0]
        self.assertEqual(it["nguon"], "pi_map, khong co thong ke anh")

    def test_plan_chi_control_duoc_phep_va_dung_thu_tu(self):
        f = self._luu()["file"]
        p = self.cli.get("/api/v4l2/plan?file=" + f).get_json()
        ten = [q["name"] for q in p["plan"]]
        for n in ten:
            self.assertIn(n, v4l2_cfg.v4l2mon.ALLOW_CTRLS, n)
            self.assertIsNone(v4l2_cfg.v4l2mon.DENY_RE.search(n), n)
        self.assertLess(ten.index("auto_exposure"), ten.index("exposure_time_absolute"))

    def test_apply_thieu_xac_nhan_thi_KHONG_ghi(self):
        f = self._luu()["file"]
        truoc = webapp.V4L2.read()
        r = self.cli.post("/api/v4l2/apply", json={"file": f})
        self.assertEqual(r.status_code, 409)
        self.assertTrue(r.get_json()["need_confirm"])
        self.assertEqual(webapp.V4L2.read()["gain"]["value"], truoc["gain"]["value"])

    def test_apply_co_xac_nhan_thi_ghi_va_doc_lai_khop(self):
        f = self._luu()["file"]
        # sửa giá trị trong FILE (không chạm camera) rồi tải lại -> camera giả lập phải nhận đúng
        path = os.path.join(self.folder, f)
        with open(path, encoding="utf-8") as fh:
            doc = json.load(fh)
        doc["controls"]["gain"]["value"] = 42
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(doc, fh)
        j = self.cli.post("/api/v4l2/apply", json={"file": f, "confirm": True}).get_json()
        self.assertTrue(j["ok"], j)
        self.assertEqual(j["read_error"], "")
        self.assertTrue(all(c["ok"] for c in j["compare"]), j["compare"])
        self.assertEqual(webapp.V4L2.read()["gain"]["value"], 42)

    def test_tat_han_bang_no_v4l2(self):
        webapp.V4L2 = None
        self.assertEqual(self.cli.get("/api/v4l2/list").get_json()["files"], [])
        self.assertEqual(self.cli.post("/api/v4l2/save", json={}).status_code, 400)
        self.assertEqual(self.cli.post("/api/v4l2/apply", json={"confirm": True}).status_code, 400)

    def test_ghi_mot_control_roi_doc_lai(self):
        d = self.cli.get("/api/v4l2/controls").get_json()
        self.assertTrue(d["ok"], d)
        self.assertFalse(d["khoa"])
        r = self.cli.post("/api/v4l2/set", json={"name": "gain", "value": 41}).get_json()
        self.assertTrue(r["ok"], r)
        self.assertEqual((r["got"], webapp.V4L2.read()["gain"]["value"]), (41, 41))
        self.assertFalse(self.cli.post("/api/v4l2/set", json={"name": "focus_absolute", "value": 1}).get_json()["ok"])
        self.assertEqual(self.cli.post("/api/v4l2/set", json={"name": "gain", "value": 1},
                                       environ_base={"REMOTE_ADDR": "192.168.1.9"}).status_code, 403)
        self.assertEqual(self.cli.post("/api/v4l2/set", data="x").status_code, 415)

    def test_khoa_khi_chay_lo_trinh(self):
        f = self._luu()["file"]
        truoc = webapp.V4L2.read()["gain"]["value"]
        cu = webapp.v4l2_lock
        webapp.v4l2_lock = lambda: "đang chạy lộ trình"
        try:
            self.assertEqual(self.cli.get("/api/v4l2/lock").get_json(), {"khoa": True, "ly_do": "đang chạy lộ trình"})
            self.assertTrue(self.cli.get("/api/v4l2/controls").get_json()["khoa"])
            r = self.cli.post("/api/v4l2/set", json={"name": "gain", "value": truoc + 1})
            self.assertEqual((r.status_code, r.get_json()["ly_do"]), (409, "đang chạy lộ trình"))
            self.assertEqual(self.cli.post("/api/v4l2/apply", json={"file": f, "confirm": True}).status_code, 409)
        finally:
            webapp.v4l2_lock = cu
        self.assertEqual(webapp.V4L2.read()["gain"]["value"], truoc)

    def test_lock_theo_lo_trinh_va_STA_RUN(self):
        class Lt:
            def snapshot(self):
                return {"chay": True}
        cu = (webapp.CTL, webapp._route)
        webapp.CTL, webapp._route = object(), lambda: Lt()
        try:
            self.assertEqual(webapp.v4l2_lock(), "đang chạy lộ trình")
        finally:
            webapp.CTL, webapp._route = cu
        webapp.STATE.sta_now = lambda: {"mode": "RUN", "age_s": 0.2}
        self.assertEqual(webapp.v4l2_lock(), "xe đang chạy (RUN)")

    def test_van_phuc_vu_file_dung_chung(self):
        """2.5.3: AGV Map không nạp `v4l2panel.*` nữa, nhưng route `/static_chung/` GIỮ NGUYÊN
        (web hiệu chuẩn cổng 5000 dùng chung) và vẫn chỉ phục vụ đúng danh sách trắng."""
        for ten in ("v4l2panel.js", "v4l2panel.css"):
            r = self.cli.get("/static_chung/" + ten)
            self.assertEqual(r.status_code, 200, ten)
            r.close()
        self.assertEqual(self.cli.get("/static_chung/tagview.js").status_code, 404)

    def test_trang_khong_con_the_v4l2(self):
        """Thẻ "Camera V4L2" đã BỎ ở 2.5.3 – không còn nút ray, không còn bảng, không nạp v4l2panel.*.
        Ngăn kéo và các nút khung nhìn phải còn nguyên."""
        html = self.cli.get("/").get_data(as_text=True)
        for tu in ('data-panel="v4l2"', "v4l2-save", "v4l2-load", "v4l2-list", "v4l2-confirm",
                   "v4l2-ctrls", "v4l2panel.js", "v4l2panel.css", "Camera V4L2"):
            self.assertNotIn(tu, html, tu)
        for tu in ("rail-btn", "drawer", "btn-follow", "btn-home", "btn-center", "viewmath.js", "ui.js"):
            self.assertIn(tu, html, tu)


if __name__ == "__main__":
    unittest.main()
