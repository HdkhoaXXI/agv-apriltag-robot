# -*- coding: utf-8 -*-
"""Băng kết quả PAUSE / STOP (2.8.0): mỗi ca một câu đúng sự thật. ESP giả trong thư mục tạm + `static/dung_bao.js` trong V8."""
import json
import os
import re
import unittest
from unittest import mock

import tests  # noqa: F401
import agv_state
import app as webapp
import ctl_lotrinh
import ctl_watch
import test_ctl_js as tcj
import test_esp_ctl as tec

YEN = {"mode": "IDLE", "age_s": .1, "why": "", "lan": False, "boot_s": None, "link": True, "can_pose": False,
       "lt_chay": False, "scan_nghi": False, "huy_ne": False}
LY_DO = ("USER", "BUMP", "TOF", "BATT", "BAT3S", "NOFIX", "LINK", "BOUNDS", "TIMEOUT", "TURN", "POSE_JUMP", "STALL_L", "STALL_R", "GYRO_SAT", "GYRO_BAD",
         "EXIT_LAW", "EXIT_DIST", "EXIT_YAW")


def xe(**k):
    return dict(YEN, **k)


def nak(ma):
    return {"ok": False, "ma_loi": ma}


def dung(j, o="tại mốc b"):
    return dict(j, lt_dung=o)


# (tên, trả lời, trạng thái xe, ca, màu, chữ phải có)
BANG = [("ACK", {"ok": True}, xe(), "ACK", "xanh", "dừng")]
BANG += [("PAUSE sẵn vì " + w, nak("STATE"), xe(mode="PAUSE", why=w), "STATE_PAUSE", "xanh",
          "PAUSE từ trước" if w == "USER" else "(%s)" % w) for w in LY_DO]
BANG += [
    ("BUMP, chưa có POSE mới", nak("STATE"), xe(mode="PAUSE", why="BUMP", can_pose=True), "STATE_PAUSE", "xanh",
     "vì chạm cản (BUMP) – không cần bấm lại. Đặt lại POSE để chạy tiếp."),
    ("ToF đang đếm Tự né", nak("STATE"), xe(mode="PAUSE", why="TOF", huy_ne=True), "STATE_PAUSE", "xanh", "Đã huỷ Tự né"),
    ("PAUSE vì pin 1S", nak("STATE"), xe(mode="PAUSE", why="BATT"), "STATE_PAUSE", "xanh", "pin cạn"),
    ("PAUSE vì pin 3S", nak("STATE"), xe(mode="PAUSE", why="BAT3S"), "STATE_PAUSE", "xanh", "pin 3S cạn"),
    ("PAUSE lý do lạ", nak("STATE"), xe(mode="PAUSE", why="XYZ"), "STATE_PAUSE", "xanh", "(XYZ)"),
    ("IDLE", nak("STATE"), xe(), "STATE_YEN", "xanh", "đứng yên (IDLE)"),
    ("DONE", nak("STATE"), xe(mode="DONE"), "STATE_YEN", "xanh", "đứng yên (DONE)"),
    ("khe sau DONE: dừng lộ trình", dung(nak("STATE")), xe(mode="DONE"), "STATE_HUY_LT", "xanh", "Đã dừng lộ trình tại mốc b."),
    ("dừng ở điểm rẽ", dung(nak("STATE"), "tại điểm rẽ trước mốc b"), xe(mode="DONE"), "STATE_HUY_LT", "xanh", "điểm rẽ trước mốc b."),
    ("ACK kèm dừng lộ trình", dung({"ok": True}), xe(), "ACK", "xanh", "Đã dừng lộ trình tại mốc b."),
    ("dừng lộ trình, khung cũ", dung(nak("STATE")), xe(mode="DONE", age_s=9), "STATE_CU", "vang", "Đã dừng lộ trình tại mốc b."),
    ("dừng lộ trình, xe còn RUN", dung(nak("STATE")), xe(mode="RUN"), "STATE_RUN", "do", "Đã dừng lộ trình"),
    ("dừng lộ trình, NAK CS khi RUN", dung(nak("CS")), xe(mode="RUN"), "NAK_KHAC", "do", "Đã dừng lộ trình"),
    ("dừng lộ trình, NAK CS khi đứng", dung(nak("CS")), xe(mode="DONE"), "NAK_KHAC", "vang", "Đã dừng lộ trình tại mốc b."),
    ("vừa DONE, lộ trình còn chạy", nak("STATE"), xe(mode="DONE", lt_chay=True), "STATE_LT", "vang", "bấm STOP"),
    ("SCAN đang nghỉ", nak("STATE"), xe(mode="DONE", scan_nghi=True), "STATE_SCAN", "xanh", "SCAN"),
    ("FAULT", nak("STATE"), xe(mode="FAULT"), "STATE_FAULT", "vang", "FAULT"),
    ("từ chối mà vẫn RUN", nak("STATE"), xe(mode="RUN"), "STATE_RUN", "do", "công tắc pin"),
    ("PAUSE mà xe còn lăn", nak("STATE"), xe(mode="PAUSE", why="USER", lan=True), "STATE_LAN", "do", "công tắc pin"),
    ("STATE, khung cũ", nak("STATE"), xe(age_s=9), "STATE_CU", "vang", "nhìn lại xe"),
    ("vừa khởi động lại", nak("TIMEOUT"), xe(boot_s=1), "BOOT", "vang", "khởi động lại"),
]
for ma, ca, them in (("TIMEOUT", "TIMEOUT", {}), ("TIMEOUT", "LINK_DOWN", {"link": False}), ("LOI_SOCKET", "LOI_SOCKET", {}),
                     ("KHONG_NOI", "KHONG_NOI", {}), ("MANG", "MANG", {}), ("LOI_MAY_CHU", "LOI_MAY_CHU", {}),
                     ("CS", "NAK_KHAC", {}), ("FMT", "NAK_KHAC", {}), ("CAM_IP", "TU_CHOI", {}), ("TAT", "TU_CHOI", {}),
                     ("CHE_DO_QUET", "TU_CHOI", {})):
    BANG += [(ca + " khi RUN", nak(ma), xe(mode="RUN", **them), ca, "do", "công tắc pin"),
             (ca + " chưa có khung nào", nak(ma), xe(mode="", age_s=None, **them), ca, "do", "công tắc pin"),
             (ca + " khi RUN, khung cũ", nak(ma), xe(mode="RUN", age_s=30, **them), ca, "do", "công tắc pin"),
             (ca + " khi đứng yên", nak(ma), xe(mode="PAUSE", why="BUMP", **them), ca, "vang", "đứng yên (PAUSE, BUMP)"),
             (ca + " đứng yên, khung cũ", nak(ma), xe(age_s=30, **them), ca, "vang", "30 s trước")]


class TestCau(tcj.CtlBase):
    def cau(self, ten, j, x):
        return self.j("dungBao(%s, %s, %s)" % tuple(json.dumps(v) for v in (ten, j, x)))

    def test_moi_ca_dung_cau_dung_mau(self):
        for ten in ("PAUSE", "STOP"):
            for ca_ten, j, x, ca, muc, chu in BANG:
                with self.subTest(lenh=ten, ca=ca_ten):
                    b = self.cau(ten, j, x)
                    self.assertEqual((b["ca"], b["muc"]), (ca, muc), b)
                    self.assertIn(chu, b["chu"])
                    self.assertEqual("ngắt công tắc pin" in b["chu"], muc == "do", b["chu"])     # chỉ mức đỏ khuyên ngắt pin
                    self.assertNotRegex(b["chu"], "undefined|null|NaN")

    def test_ma_ly_do_trong_firmware_deu_co_cau(self):
        goc = os.path.join(os.path.dirname(os.path.dirname(tcj.dom.HERE)), "ESP32_AGV", "src")
        ma = set()
        for f in ("nav.cpp", "safety.cpp", "scan.cpp"):
            with open(os.path.join(goc, f), encoding="utf8") as h:
                t = h.read()
            for goi in re.findall(r"navPause\(([^;]*)\);", t):
                ma |= set(re.findall(r'"([A-Z0-9_]+)"', goi))
            ma |= set(re.findall(r'why = "([A-Z0-9_]+)"', t)) if f == "safety.cpp" else set()
        self.assertTrue({"USER", "BUMP", "TOF", "LINK"} <= ma, ma)
        self.assertLessEqual(ma, set(self.j("Object.keys(DB_VI)")))


class TestBang(tcj.CtlBase):
    def setUp(self):
        super().setUp()
        self.c.eval("var __t = 1000000; Date.now = () => __t;")

    def bam(self, j, nut="noi-pause"):
        self.c.eval("__reply = %s; __click('%s')" % (json.dumps(j), nut))

    def bang(self):
        return self.j("[document.getElementById('dung-bao').hidden, dbDang && dbDang.muc,"
                      " document.getElementById('dung-bao-chu').textContent]")

    def live(self, mode, why="", tre=1000, v=0):
        self.c.eval("__t += %d; ctlOnLive({ ctl: CTL_ON, sta: { mode: '%s', age_s: 0 }, pause_why: '%s',"
                    " pose: { x_mm: 0, y_mm: 0, age_s: 0, v_mm_s: %d, w_mrad_s: 0 } })" % (tre, mode, why, v))

    def test_ca_20_13(self):
        """24/12 20:12:43 chạm cản; 20:12:55 bấm PAUSE, ESP trả NAK STATE: xe đã đứng sẵn."""
        self.bam(dict(nak("STATE"), xe=xe(mode="PAUSE", why="BUMP", can_pose=True)))
        cau = "Xe đã dừng sẵn vì chạm cản (BUMP) – không cần bấm lại. Đặt lại POSE để chạy tiếp."
        self.assertEqual(self.bang(), [False, "xanh", cau])
        self.assertEqual(self.j("document.getElementById('ctl-msg').textContent"), cau)
        self.assertEqual(self.j("[ctlReplies[0].text, ctlReplies[0].bad]"), ["PAUSE: NAK/LỖI STATE – " + cau, False])
        self.live("PAUSE", "BUMP")                                       # trạng thái chưa đổi: còn nguyên
        self.assertFalse(self.bang()[0])
        self.live("IDLE")
        self.assertTrue(self.bang()[0])
        self.assertIn("Ẩn thông báo PAUSE: xe chuyển sang IDLE", self.j("ctlReplies[0].text"))

    def test_khung_cu_ngay_sau_khi_bam_khong_lam_an(self):
        self.bam(dict(nak("STATE"), xe=xe(mode="PAUSE", why="TOF")))
        self.live("RUN", tre=200)
        self.assertFalse(self.bang()[0])
        self.live("RUN")
        self.assertTrue(self.bang()[0])

    def test_muc_do_chi_an_khi_xe_dung_yen(self):
        self.live("RUN", v=140)
        self.bam(dict(nak("TIMEOUT"), xe=xe(mode="RUN")))
        self.assertEqual(self.bang()[:2], [False, "do"])
        self.live("RUN", v=140)
        self.live("PAUSE", "USER", v=100)                                # báo PAUSE nhưng còn lăn
        self.assertFalse(self.bang()[0])
        self.live("PAUSE", "USER")
        self.assertTrue(self.bang()[0])

    def test_nut_x_an_va_ghi_su_kien(self):
        self.bam(dict(nak("TIMEOUT"), xe=xe(mode="RUN")), "noi-stop")
        self.assertIn("Web CHƯA khoá", self.j("document.getElementById('ctl-msg').textContent"))
        n = self.j("__cmds().length")
        self.c.eval("__click('dung-bao-dong')")
        self.assertTrue(self.bang()[0])
        self.assertIn("Ẩn thông báo STOP: người dùng bấm nút đóng", self.j("ctlReplies[0].text"))
        self.assertEqual(self.j("__cmds().length"), n)                   # không gửi gì

    def test_ack_xanh_roi_tu_an(self):
        self.c.eval("__timers.length = 0")
        self.bam({"ok": True, "ma_loi": ""})
        self.assertEqual(self.bang()[:2], [False, "xanh"])
        self.live("PAUSE", "USER")                                       # chính là kết quả của lệnh: chưa ẩn
        self.assertFalse(self.bang()[0])
        self.c.eval("__timers.forEach(f => f())")
        self.assertTrue(self.bang()[0])

    def test_mat_may_chu_dung_khung_live_cuoi(self):
        self.live("PAUSE", "TOF")
        self.c.eval("__t += 20000; fetch = () => Promise.reject(new Error('x')); __click('noi-pause')")
        self.assertEqual(self.bang()[1], "vang")
        self.assertIn("20 s trước", self.bang()[2])
        self.live("RUN")
        self.c.eval("__click('noi-pause')")
        self.assertEqual(self.bang()[1], "do")
        self.c.eval("fetch = () => Promise.resolve({ status: 500, json: () => Promise.reject(new Error('html')) }); __click('noi-pause')")
        self.assertIn("web lỗi", self.bang()[2])

    def test_huy_lo_trinh_khi_pause_khong_ack(self):
        self.c.eval("__reply = { ok: true, huy: true, tu_choi: false, lo_trinh: null, pause: %s }; __click('ctl-cancel')"
                    % json.dumps(dict(nak("TIMEOUT"), xe=xe(mode="PAUSE", why="TOF"))))
        self.assertEqual(self.bang()[1], "vang")
        msg = self.j("document.getElementById('ctl-msg').textContent")
        self.assertIn("Đã huỷ lộ trình", msg)
        self.assertNotIn("công tắc pin", msg)


class TestMayChu(tec.TestApi):
    """Trả lời của /api/ctl/pause · stop kèm `xe`, ghép với câu của trang."""

    def setUp(self):
        super().setUp()
        va = mock.patch.object(webapp, "STATE", self.state)              # như máy chủ thật: một trạng thái xe duy nhất
        va.start()
        self.addCleanup(va.stop)
        self.addCleanup(lambda p=agv_state.STATUS_FILE: p.unlink() if p.exists() else None)
        self.js = None if tcj.dom.MiniRacer is None else tcj.dom.MiniRacer()
        if self.js:
            t = tcj.dom._doc("static", "dung_bao.js")
            self.js.eval(t[:t.index("// ---------------- hiện / ẩn")])

    def link_state(self, tt):
        agv_state.STATUS_FILE.parent.mkdir(parents=True, exist_ok=True)
        agv_state.STATUS_FILE.write_text(json.dumps({"state": tt}))

    def gui(self, ten="pause"):
        j = self.post(ten).get_json()
        if self.js is None:
            self.skipTest("khong co py_mini_racer – JS CHUA KIEM")
        return j, json.loads(self.js.eval("JSON.stringify(dungBao('%s', %s, %s))" % (ten.upper(), json.dumps(j), json.dumps(j.get("xe")))))

    def sta(self, mode, why=None):
        if why:
            self.state.apply({"kind": "EVT", "code": "PAUSE", "why": why, "path_idx": 2})
        self.state.apply({"kind": "STA", "mode": mode})

    def test_ack_khong_kem_trang_thai(self):
        j, b = self.gui()
        self.assertEqual((j["ok"], "xe" in j, b["ca"]), (True, False, "ACK"))

    def test_nak_state_vi_bump_roi_dat_pose(self):
        self.link.nak = {"PAUSE": "STATE"}
        self.sta("RUN")
        self.sta("PAUSE", "BUMP")
        j, b = self.gui()
        self.assertEqual((j["xe"]["mode"], j["xe"]["why"], j["xe"]["can_pose"], b["muc"]), ("PAUSE", "BUMP", True, "xanh"))
        self.assertIn("Đặt lại POSE", b["chu"])
        self.state.pose_xac_nhan()
        self.assertNotIn("POSE", self.gui()[1]["chu"])

    def test_khe_sau_done_banner_ghi_ro_moc(self):
        rt = webapp._route()
        self.assertTrue(rt.start_route("w1", [(6, 4), (8, 4)])["ok"])
        self.sta("RUN")
        self.state.apply({"kind": "EVT", "code": "PATH_DONE", "x_mm": 115, "y_mm": 125, "err_mm": 0})
        self.sta("DONE")
        self.link.nak = {"PAUSE": "STATE"}
        b = self.gui()[1]
        self.assertEqual((b["muc"], b["chu"]), ("xanh", "Đã dừng lộ trình tại mốc a. Xe đang đứng, không tự đi tiếp."))
        self.assertFalse(rt.active())
        self.assertEqual(self.link.names().count("GOTO"), 1)

    def test_nak_state_cho_khung_moi(self):
        """Chạm cản đúng lúc bấm: NAK về trước khung $STA mới."""
        self.link.nak = {"PAUSE": "STATE"}
        self.sta("RUN")
        import threading
        threading.Timer(0.12, lambda: self.sta("PAUSE", "BUMP")).start()
        self.assertEqual(self.gui()[1]["ca"], "STATE_PAUSE")

    def test_nak_state_van_run_la_do(self):
        self.link.nak = {"PAUSE": "STATE"}
        self.sta("RUN")
        with mock.patch.object(ctl_lotrinh, "DUNG_CHO_S", 0.05):
            self.assertEqual(self.gui()[1]["ca"], "STATE_RUN")

    def test_im_lang_link_up_va_down(self):
        self.link.mute = True
        for tt, ca in (("UP", "TIMEOUT"), ("DOWN", "LINK_DOWN"), ("PROBING", "LINK_DOWN")):
            self.link_state(tt)
            self.sta("RUN")
            for ten in ("pause", "stop"):
                b = self.gui(ten)[1]
                self.assertEqual((b["ca"], b["muc"]), (ca, "do"))
            self.sta("IDLE")
            self.assertEqual(self.gui()[1]["muc"], "vang")

    def test_khong_noi_duoc_agv_link(self):
        self.link.close()
        os.unlink(self.link.path)
        self.sta("RUN")
        self.assertEqual([self.gui(t)[1]["ca"] for t in ("pause", "stop")], ["KHONG_NOI"] * 2)

    def test_khung_hong_va_vua_khoi_dong(self):
        self.link.nak = {"PAUSE": "CS", "STOP": "CS"}
        self.sta("RUN")
        self.assertEqual([self.gui(t)[1]["ca"] for t in ("pause", "stop")], ["NAK_KHAC"] * 2)
        self.state.apply({"kind": "BOOT", "fw": "1.8.2"})
        self.sta("IDLE")
        self.assertEqual(self.gui()[1]["ca"], "BOOT")

    def test_con_lan_banh(self):
        self.link.nak = {"PAUSE": "STATE"}
        self.state.apply({"kind": "ODO", "x_mm": 0, "y_mm": 0, "th_mrad": 0, "v_mm_s": 90, "w_mrad_s": 0, "t_ms": 1})
        self.sta("PAUSE", "USER")
        self.assertEqual(self.gui()[1]["ca"], "STATE_LAN")

    def test_su_kien_may_chu_khong_goi_la_loi(self):
        self.link.nak = {"PAUSE": "STATE"}
        self.sta("IDLE")
        self.post("pause")
        n = webapp._route().snapshot()["su_kien"][-1]
        self.assertIn("ESP báo xe không ở trạng thái chạy", n["text"])
        self.assertFalse(n["bad"])

    def test_tu_pause_khi_mat_nhip_gap_nak_state(self):
        self.link.nak = {"PAUSE": "STATE"}
        d = webapp.CTL
        self.sta("RUN")
        d.theo_doi("w1")
        with mock.patch.object(d, "mat_nhip", return_value=True):
            d.tick()
        t = d.snapshot()["canh_bao"]["text"]
        self.assertIn("không còn chạy", t)
        self.assertNotIn("công tắc pin", t)


# các test của lớp cha đã chạy ở test_esp_ctl
for _t in [t for t in dir(tec.TestApi) if t.startswith("test_") and t not in vars(TestMayChu)]:
    setattr(TestMayChu, _t, None)

if __name__ == "__main__":
    unittest.main()
