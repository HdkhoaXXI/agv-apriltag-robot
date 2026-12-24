# -*- coding: utf-8 -*-
"""Thẻ "Tag" (1.8.0): API /api/tags trên bản apriltag.yaml TẠM. Không đụng file thật, không có socket."""
import json
import os
import shutil
import tempfile
import threading
import time
import unittest

import test_js_dom as dom
import app as webapp
import quyen_thu
import navconfig
import tag_table

CO_DINH = os.path.join(os.path.dirname(dom.PI_MAP), "pi_nav", "tests", "apriltag_co_dinh.yaml")
MOI = {"thao_tac": "them", "id": 20, "tuong": "+x", "doc_mm": 0, "z_mm": 465, "size_mm": 168.5}


class TestApiTags(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="tags_api_")
        self.addCleanup(shutil.rmtree, self.dir)
        self.path = os.path.join(self.dir, "apriltag.yaml")
        shutil.copy(CO_DINH, self.path)
        self.gen = []
        cu = (webapp.TAG_CFG, webapp.TAG_LOG, webapp.write_default, webapp.CTL)
        self.addCleanup(lambda: [setattr(webapp, k, v) for k, v in
                                 zip(("TAG_CFG", "TAG_LOG", "write_default", "CTL"), cu)])
        webapp.TAG_CFG, webapp.TAG_LOG = self.path, os.path.join(self.dir, "log")
        webapp.write_default, webapp.CTL = lambda: self.gen.append(1), None
        self.cli = quyen_thu.may()

    def post(self, than, url="/api/tags", ip="127.0.0.1", ver=True):
        if ver:
            than = dict(than, ver=tag_table.table(self.path)["ver"])
        return self.cli.post(url, json=than, environ_base={"REMOTE_ADDR": ip})

    def ids(self):
        return [t["id"] for t in self.cli.get("/api/tags").get_json()["tags"]]

    def test_them_hoan_tac_va_su_kien(self):
        goc = self.ids()
        r = self.post(MOI).get_json()
        self.assertTrue(r["ok"], r)
        self.assertEqual(self.ids(), goc + [20])
        self.assertTrue(r["hoan_tac"])
        self.assertEqual(self.gen, [1])                                   # sinh lại default.json
        ev = [e["text"] for e in webapp.STATE.snapshot()["events"]]
        self.assertTrue(any("thêm ID20" in e for e in ev), ev)
        self.assertTrue(self.post({}, "/api/tags/undo", ver=False).get_json()["ok"])
        self.assertEqual(self.ids(), goc)

    def test_sai_du_lieu_va_nguon_la(self):
        with open(self.path, "rb") as fh:
            truoc = fh.read()
        self.assertEqual(self.post(dict(MOI, id=5)).status_code, 400)
        self.assertEqual(self.post(MOI, ip="192.168.1.9").status_code, 403)
        self.assertEqual(self.post({}, "/api/tags/undo", ip="192.168.1.9").status_code, 403)
        self.assertEqual(self.cli.post("/api/tags", data="x").status_code, 415)
        self.assertEqual(self.post(dict(MOI, ver="cu"), ver=False).status_code, 409)
        with open(self.path, "rb") as fh:
            self.assertEqual(fh.read(), truoc)
        self.assertEqual(self.gen, [])

    def test_xe_dang_chay_thi_tu_choi(self):
        cu = webapp.STATE.sta_now
        webapp.STATE.sta_now = lambda: {"mode": "RUN", "age_s": 0.1}
        try:
            self.assertEqual(self.post(MOI).get_json()["ma_loi"], "DANG_CHAY")
        finally:
            webapp.STATE.sta_now = cu


class TestCapNhatCaBanNhap(unittest.TestCase):
    """POST /api/tags/batch (1.8.2): ghi một lần, chờ cờ "đã nạp" của hai dịch vụ; lỗi thì giữ bảng cũ."""

    def setUp(self):
        TestApiTags.setUp(self)
        cu = (webapp.TAG_ACK_DIR, webapp.TAG_ACK_TIMEOUT_S)
        self.addCleanup(lambda: (setattr(webapp, "TAG_ACK_DIR", cu[0]), setattr(webapp, "TAG_ACK_TIMEOUT_S", cu[1])))
        webapp.TAG_ACK_DIR, webapp.TAG_ACK_TIMEOUT_S = self.dir, 3.0
        self.stop = threading.Event()
        self.threads = []
        self.addCleanup(self.dung)

    post, ids = TestApiTags.post, TestApiTags.ids

    def dung(self):
        self.stop.set()
        for t in self.threads:
            t.join()

    def dich_vu(self, *names):
        """Dịch vụ giả: TagWatch THẬT trên yaml tạm, ghi cờ như agv-loc / Agvtag."""
        for name in names:
            watch = navconfig.TagWatch(navconfig.load_config(self.path),
                                       ack=navconfig.ack_path(os.path.join(self.dir, "x"), name))

            def chay(w=watch):
                while not self.stop.wait(0.02):
                    w.poll()
            t = threading.Thread(target=chay)
            t.start()
            self.threads.append(t)

    def doc(self):
        with open(self.path, "rb") as fh:
            return fh.read()

    def ban_sao(self):
        return [n for n in os.listdir(self.dir) if n.startswith("apriltag_web_")]

    def batch(self, ops):
        return self.post({"ops": ops}, "/api/tags/batch")

    OPS = [dict(MOI), {"thao_tac": "sua", "id_cu": 5, "id": 5, "tuong": "+x", "doc_mm": 520, "z_mm": 481,
                       "size_mm": 168.5}, {"thao_tac": "xoa", "id": 3}]

    def test_ghi_mot_lan_co_co_hoan_tat_roi_hoan_tac(self):
        goc, goc_ids = self.doc(), self.ids()
        self.dich_vu("agv-loc", "agv-tag")
        r = self.batch(self.OPS).get_json()
        self.assertTrue(r["ok"], r)
        self.assertEqual(r["so_thay_doi"], 3)
        self.assertEqual(sorted(self.ids()), sorted([i for i in goc_ids if i != 3] + [20]))
        self.assertEqual([t["doc_mm"] for t in r["tags"] if t["id"] == 5], [520])
        self.assertEqual((len(self.ban_sao()), self.gen), (1, [1]))
        r = self.post({}, "/api/tags/batch/undo", ver=False).get_json()
        self.assertTrue(r["ok"], r)
        self.assertEqual(self.doc(), goc)
        self.assertEqual(r["hoan_tac"], "")

    def test_khong_co_co_thi_giu_bang_cu(self):
        webapp.TAG_ACK_TIMEOUT_S = 0.4
        goc = self.doc()
        self.dich_vu("agv-loc")                                   # Agvtag không chạy
        resp = self.batch(self.OPS)
        j = resp.get_json()
        self.assertEqual((resp.status_code, j["ma_loi"]), (504, "CHO"), j)
        self.assertIn("agv-tag không báo đã nạp lại", j["info"])
        self.assertNotIn("agv-loc", j["info"])
        self.assertEqual(self.doc(), goc)
        self.assertEqual((self.ban_sao(), tag_table.undo_available(self.path)), ([], ""))
        self.assertEqual(self.gen, [1, 1])                        # default.json sinh lại theo bảng cũ

    def test_co_cu_hoac_bao_loi_hoac_gen_default_hong(self):
        webapp.TAG_ACK_TIMEOUT_S = 0.3
        goc = self.doc()

        def co(t_lech, loi=""):
            def gen():
                ver = tag_table.version(self.doc())
                for name in webapp.TAG_ACK_NAMES:
                    with open(navconfig.ack_path(os.path.join(self.dir, "x"), name), "w") as fh:
                        json.dump({"ver": ver, "t": time.time() + t_lech, "loi": loi}, fh)
            return gen
        webapp.write_default = co(-100)                           # cờ cũ: không tính
        self.assertEqual(self.batch(self.OPS).status_code, 504)
        webapp.write_default = co(0, "hỏng ABC")
        self.assertIn("hỏng ABC", self.batch(self.OPS).get_json()["info"])

        def vo():
            raise RuntimeError("config.h")
        webapp.write_default = vo
        self.assertIn("default.json", self.batch(self.OPS).get_json()["info"])
        self.assertEqual(self.doc(), goc)

    def test_hoan_tac_loi_thi_van_con_hoan_tac(self):
        self.dich_vu("agv-loc", "agv-tag")
        self.assertTrue(self.batch(self.OPS).get_json()["ok"])
        self.dung()
        moi, mo_ta = self.doc(), tag_table.undo_available(self.path)
        webapp.TAG_ACK_TIMEOUT_S = 0.3
        self.assertEqual(self.post({}, "/api/tags/batch/undo", ver=False).status_code, 504)
        self.assertEqual((self.doc(), tag_table.undo_available(self.path)), (moi, mo_ta))

    def test_mot_muc_sai_thi_khong_ghi_gi(self):
        goc = self.doc()
        for ops, chu in (([dict(MOI), dict(MOI, id=21, z_mm=10)], "ID 21"),
                         ([dict(MOI), dict(MOI)], "ID 20"),
                         ([dict(MOI, id=5)], "đã có"),
                         ([{"thao_tac": "xoa", "id": 99}], "99"),
                         ([], "không có thay đổi")):
            r = self.batch(ops)
            self.assertEqual(r.status_code, 400, ops)
            self.assertIn(chu, r.get_json()["info"])
        self.assertEqual(self.post({"ops": self.OPS, "ver": "cu"}, "/api/tags/batch", ver=False).status_code, 409)
        self.assertEqual(self.post({"ops": self.OPS}, "/api/tags/batch", ip="192.168.1.9").status_code, 403)
        cu = webapp.STATE.sta_now
        webapp.STATE.sta_now = lambda: {"mode": "RUN", "age_s": 0.1}
        try:
            self.assertEqual(self.batch(self.OPS).get_json()["ma_loi"], "DANG_CHAY")
        finally:
            webapp.STATE.sta_now = cu
        self.assertEqual((self.doc(), self.gen, self.ban_sao()), (goc, [], []))

    def test_doi_cho_hai_ID(self):
        self.dich_vu("agv-loc", "agv-tag")
        t = {x["id"]: x for x in tag_table.table(self.path)["tags"]}

        def sua(cu, moi):
            return dict({k: t[cu][k] for k in ("tuong", "doc_mm", "z_mm", "size_mm")},
                        thao_tac="sua", id_cu=cu, id=moi)
        r = self.batch([sua(1, 2), sua(2, 1)]).get_json()
        self.assertTrue(r["ok"], r)
        sau = {x["id"]: x["doc_mm"] for x in r["tags"]}
        self.assertEqual((sau[1], sau[2]), (t[2]["doc_mm"], t[1]["doc_mm"]))


class TestCoDaNap(unittest.TestCase):
    def test_ghi_co_ca_khi_bang_khong_doi_va_khong_ghi_khi_ack_none(self):
        d = tempfile.mkdtemp(prefix="ack_")
        self.addCleanup(shutil.rmtree, d)
        path = os.path.join(d, "apriltag.yaml")
        shutil.copy(CO_DINH, path)
        ack = navconfig.ack_path(os.path.join(d, "x"), "agv-loc")
        im = navconfig.TagWatch(navconfig.load_config(path))
        w = navconfig.TagWatch(navconfig.load_config(path), ack=ack)
        with open(path, "a", encoding="utf-8") as fh:
            fh.write("# chỉ đổi chú thích\n")
        self.assertIsNone(im.poll())
        self.assertFalse(os.path.exists(ack))
        self.assertIsNone(w.poll())
        with open(ack, encoding="utf-8") as fh, open(path, "rb") as y:
            j = json.load(fh)
            self.assertEqual((j["ver"], j["loi"]), (tag_table.version(y.read()), ""))
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("tags: [")
        self.assertIn("KHONG NAP DUOC", w.poll())
        with open(ack, encoding="utf-8") as fh:
            self.assertTrue(json.load(fh)["loi"])


@unittest.skipIf(dom.MiniRacer is None, "khong co py_mini_racer (pip install mini-racer) – JS CHUA KIEM")
class TestTheTagVaQuyDaoJs(unittest.TestCase):
    def setUp(self):
        self.c = dom.TestTrangTrongV8.ctx(dom.TestTrangTrongV8())
        self.c.eval('var __req = []; var __f = fetch; fetch = function (u, o) {'
                    ' __req.push([u, (o && o.method) || "GET", o && o.body ? JSON.parse(o.body) : null]);'
                    ' return __f(u, o); };'
                    ' var ctlPlan = null, ctlInfo = null, ctlList = [], ctlLoop = false;'
                    ' function ctlRunning() { return false; } function ctlDraw() { draw(); }')
        for f in ("lotrinh_ve.js", "tags.js"):
            self.c.eval(dom._doc("static", f))
        self.c.eval('__boot(); document.fire("DOMContentLoaded", {}); __req.length = 0;')

    def j(self, expr):
        import json
        return json.loads(self.c.eval("JSON.stringify(%s)" % expr))

    def ve(self, che):
        """Số điểm của đường quỹ đạo vẽ ra ở chế độ `che`."""
        self.c.eval('document.getElementById("qd-che-do").value = "%s";'
                    ' document.getElementById("qd-che-do").fire("change", {});' % che)
        return self.j("(function () { var n = 0; ctx.moveTo = function () { n++; }; ctx.lineTo = function () { n++; };"
                      " drawXeChay(); return n; })()")

    def test_ba_che_do_va_nut_xoa(self):
        self.c.eval("vetNhan({ lan: 1, tu: 0, diem: [[0,0,0],[100,0,0]] }); live = { trail: [[0,0],[10,0],[20,0]] };")
        self.assertEqual([self.ve("lo"), self.ve("giay"), self.ve("tat")], [2, 3, 0])
        self.assertIn('"che":"tat"', self.j('__LS["agvmap.ui.lop-lo-trinh"]'))
        self.ve("lo")
        self.c.eval('document.getElementById("btn-trail-clear").fire("click", {})')
        self.assertEqual((self.j("vetDiem.length"), self.j("live.trail.length")), (0, 3))
        self.assertEqual(self.j("__req.filter(function (r) { return r[1] === 'DELETE'; }).map(function (r) {"
                                " return r[0]; })"), ["/api/track"])          # 1.8.1: xoá cả ở máy chủ
        self.c.eval("__req.length = 0")
        self.ve("giay")
        self.c.eval('document.getElementById("btn-trail-clear").fire("click", {})')
        self.assertEqual(self.j("live.trail.length"), 0)
        self.assertEqual(self.j("__req.filter(function (r) { return r[1] === 'DELETE'; }).map(function (r) {"
                                " return r[0]; })"), ["/api/live/trail"])


if __name__ == "__main__":
    unittest.main()
