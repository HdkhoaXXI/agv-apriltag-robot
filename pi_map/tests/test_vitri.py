# -*- coding: utf-8 -*-
"""Khối "Vị trí thực tế": đặt pose (esp giả), đo thước, thống kê, JS. Thư mục tạm, không chạm phần cứng."""
import csv
import json
import os
import pathlib
import socket
import tempfile
import threading
import time
import unittest

import test_ctl_js as cj
import test_js_dom as dom

import tests  # noqa: F401, E402  (cô lập trạng thái máy thật)
import app as webapp
import quyen_thu
import ctl_watch
import esp_ctl
import live_state
import map_store
import vi_tri_thuc as V
from agvlink import protocol


class EspGia:
    """Socket trong thư mục tạm; nhận dòng chữ, trả `$LOG` như firmware."""

    def __init__(self, thu_muc, tra="pose"):
        self.path = os.path.join(thu_muc, "e.sock")
        self.rx, self.tra = [], tra
        self.srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.srv.bind(self.path)
        self.srv.listen(4)
        self.srv.settimeout(0.05)
        self._stop = threading.Event()
        self.th = threading.Thread(target=self._run, daemon=True)
        self.th.start()

    def _run(self):
        while not self._stop.is_set():
            try:
                c, _ = self.srv.accept()
            except (socket.timeout, OSError):
                continue
            c.settimeout(1.0)
            try:
                line = c.recv(200)
                self.rx.append(line)
                f = line.split()
                if self.tra == "pose":
                    x, y, th = int(f[1]), int(f[2]), float(f[3])
                    c.sendall(protocol.build("LOG", 1, "pose x 5 y 5 mm th 0.0 do; o (6;4); DONE loc 2")   # dòng cũ
                              + protocol.build("LOG", 2, f"pose x {x} y {y} mm th {th:.1f} do; o (6;4); DONE loc 2"))
                elif self.tra == "run":
                    c.sendall(protocol.build("LOG", 1, "dang RUN - chi nhan stop / pause / fake / info / path"))
                time.sleep(0.2)
            except OSError:
                pass
            finally:
                c.close()

    def close(self):
        self._stop.set()
        self.th.join(1.0)
        self.srv.close()


class Base(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.tmp = t.name
        for obj, ten, moi in ((webapp, "DATA_DIR", pathlib.Path(self.tmp) / "data"), (webapp, "POSE_DIR", self.tmp),
                              (webapp, "SIM_MODE", False),
                              (map_store, "USER_DIR", pathlib.Path(self.tmp) / "maps")):
            self.addCleanup(setattr, obj, ten, getattr(obj, ten))
            setattr(obj, ten, moi)
        self.esp = EspGia(self.tmp)
        self.addCleanup(self.esp.close)
        self.state = live_state.LiveState()
        for ten, moi in (("STATE", self.state),
                         ("CTL", ctl_watch.Deadman(esp_ctl.EspCtl(self.esp.path, timeout_s=0.3), self.state))):
            self.addCleanup(setattr, webapp, ten, getattr(webapp, ten))
            setattr(webapp, ten, moi)
        self.c = quyen_thu.may()
        webapp.CTL.khoa = False
        self.xe("DONE")

    def xe(self, mode, x=115, y=125, th=0):
        self.state.apply({"kind": "STA", "mode": mode, "loc": 2})
        self.state.apply({"kind": "ODO", "x_mm": x, "y_mm": y, "th_mrad": th})

    def pose(self, ip="127.0.0.1", **kw):
        body = dict({"cid": "w1", "x_mm": -135, "y_mm": -625, "th_deg": 90, "nguon": "tay"}, **kw)
        return self.c.post("/api/ctl/pose", json=body, environ_base={"REMOTE_ADDR": ip})

    def su_kien(self):
        return [e["text"] for e in self.state.snapshot()["events"]]


class TestDatPose(Base):
    def test_gui_dung_dong_nhu_agvterm_va_ghi_su_kien(self):
        j = self.pose().get_json()
        self.assertTrue(j["ok"], j)
        self.assertEqual(self.esp.rx, [b"pose -135 -625 90.0\n"])
        self.assertIn("Đặt pose (115, 125, 0.0°) → (-135, -625, 90°), nguồn tay: OK", self.su_kien())

    def test_chi_done_idle_pause(self):
        for mode, duoc in (("IDLE", True), ("PAUSE", True), ("RUN", False), ("FAULT", False)):
            self.xe(mode)
            truoc = len(self.esp.rx)
            self.assertEqual(self.pose().get_json()["ok"], duoc, mode)
            self.assertEqual(len(self.esp.rx), truoc + duoc, mode)

    def test_web_khoa_hoac_ngoai_bien_thi_khong_gui(self):
        webapp.CTL.khoa = True
        self.assertEqual(self.pose().get_json()["ma_loi"], "KHOA")
        webapp.CTL.khoa = False
        for kw in ({"x_mm": -1511}, {"x_mm": 1356}, {"y_mm": -1001}, {"y_mm": 1201}):
            self.assertEqual(self.pose(**kw).status_code, 400, kw)
        self.assertEqual(self.esp.rx, [])
        self.assertTrue(self.pose(x_mm=1355, y_mm=-1000).get_json()["ok"])

    def test_so_sai_ip_la_hoac_nguon_la_thi_khong_gui(self):
        for kw in ({"x_mm": 1.5}, {"x_mm": "1"}, {"x_mm": 5000}, {"th_deg": 181}, {"th_deg": None},
                   {"nguon": "x\nstop"}):
            self.assertEqual(self.pose(**kw).status_code, 400, kw)
        self.assertEqual(self.pose(ip="192.168.1.9").status_code, 403)
        self.assertEqual(self.esp.rx, [])

    def test_firmware_bao_run_hoac_im_lang(self):
        self.esp.tra = "run"
        self.assertEqual(self.pose().get_json()["ma_loi"], "STATE")
        self.esp.tra = "im"
        self.assertEqual(self.pose().get_json()["ma_loi"], "TIMEOUT")
        self.assertEqual(len(self.esp.rx), 2)                       # không tự gửi lại

    def test_module_ghi_chi_nhan_ba_so(self):
        self.assertEqual(esp_ctl.pose_line(1, -2, -90.04), b"pose 1 -2 -90.0\n")
        for sai in ((True, 0, 0), (0, "0", 0), (0, 0, float("nan")), (2001, 0, 0)):
            self.assertIsNone(esp_ctl.pose_line(*sai), sai)


def dong_pose(thu_muc, tuoi=0.0):
    with open(os.path.join(thu_muc, "pose_last.json"), "w") as fh:
        json.dump({"pose": [{"seq": 1, "t": time.time() - tuoi, "conf": .5, "x_mm": -132, "y_mm": -380,
                             "yaw_deg": 2.0, "tags": [[4, 1.29]]}]}, fh)


class TestDoCuoiVaCamera(Base):
    def test_api_vitri_chi_con_camera_tuong_va_do_cuoi(self):
        dong_pose(self.tmp)
        d = self.c.get("/api/vitri").get_json()
        self.assertEqual(sorted(d), ["camera", "do_cuoi", "tuong_x", "tuong_y"])
        self.assertEqual((d["camera"]["x_mm"], d["camera"]["yaw_deg"], d["do_cuoi"]), (-132, 2.0, None))
        self.assertEqual(self.esp.rx, [])                           # chỉ đọc: không gửi gì tới xe

    def test_do_cuoi_lay_dong_moi_nhat_cua_ba_tep(self):
        goc = pathlib.Path(self.tmp) / "data" / time.strftime("%Y-%m-%d")
        goc.mkdir(parents=True)
        (goc / "vi_tri_thuc.csv").write_text("gio,x_that,y_that,th_that\n09:00:00,1,2,3\n10:30:15,-135,-375,90.04\n",
                                             encoding="utf-8")
        (goc / "do_lo_trinh.csv").write_text("gio,x_thuoc_mm,y_thuoc_mm,huong_thuoc_deg\n10:05,7,8,9\n", encoding="utf-8")
        (goc / "kiem_tag_6diem.csv").write_text("gio,tag,x_that,y_that,th_that\n08:00,ID1,,,\n", encoding="utf-8")
        r = V.do_cuoi(pathlib.Path(self.tmp) / "data")
        self.assertEqual(r, {"x_mm": -135, "y_mm": -375, "th_deg": 90.0, "gio": "10:30:15", "tep": "vi_tri_thuc.csv"})
        (goc / "kiem_tag_6diem.csv").write_text("gio,tag,x_that,y_that,th_that\n10:40,ID3,500,600,-90\n", encoding="utf-8")
        self.assertEqual(V.do_cuoi(pathlib.Path(self.tmp) / "data")["tep"], "kiem_tag_6diem.csv")
        self.assertIsNone(V.do_cuoi(pathlib.Path(self.tmp) / "data", "2000-01-01"))

    def test_khong_con_duong_do_va_thong_ke(self):
        for url, m in (("/api/vitri/do", "post"), ("/api/vitri/thong-ke.csv", "get")):
            self.assertEqual(getattr(self.c, m)(url, json={}).status_code, 404, url)
        self.assertFalse(hasattr(V, "ThongKe") or hasattr(V, "ghi"))


class TestChoMoc(Base):
    def setUp(self):
        super().setUp()
        self.tep = pathlib.Path(self.tmp) / "cho.json"
        self.tep.write_text((pathlib.Path(webapp.__file__).parent / "cho_on_dinh.json").read_text(encoding="utf-8"),
                            encoding="utf-8")
        self.addCleanup(setattr, webapp, "CHO_FILE", webapp.CHO_FILE)
        webapp.CHO_FILE = self.tep

    def dat(self, ms, ip="127.0.0.1"):
        return self.c.post("/api/ctl/cho_moc", json={"cid": "w1", "t_max_ms": ms}, environ_base={"REMOTE_ADDR": ip})

    def doc(self):
        d = webapp.cho_moc_info()
        return d["t_max_ms"], d["da_chinh"]

    def test_ghi_file_local_khong_dung_file_mac_dinh_va_ve_mac_dinh(self):
        goc = self.tep.read_text(encoding="utf-8")
        for ms in (0, 2000):
            self.assertTrue(self.dat(ms).get_json()["ok"], ms)
            self.assertEqual(self.doc(), (ms, True))
        self.assertEqual(self.tep.read_text(encoding="utf-8"), goc)
        j = self.c.post("/api/ctl/cho_moc", json={"mac_dinh": True}, environ_base={"REMOTE_ADDR": "127.0.0.1"}).get_json()
        self.assertEqual((j["t_max_ms"], self.doc()), (1500, (1500, False)))
        self.assertFalse(webapp.cho_pose.file_local(self.tep).exists())
        self.assertIn("Chờ ở mốc: 0 → 2000 ms (từ lượt chạy sau)", self.su_kien())
        self.assertEqual(self.esp.rx, [])                           # không gửi gì tới xe

    def test_ngoai_khoang_khoa_run_hoac_ip_la_thi_khong_ghi(self):
        truoc = self.doc()
        for sai in (-1, 2001, 100.5, "100", None, True):
            self.assertEqual(self.dat(sai).status_code, 400, sai)
        self.assertEqual(self.dat(100, ip="192.168.1.9").status_code, 403)
        self.xe("RUN")
        self.assertEqual(self.dat(100).get_json()["ma_loi"], "STATE")
        self.xe("DONE")
        webapp.CTL.khoa = True
        self.assertEqual(self.dat(100).get_json()["ma_loi"], "KHOA")
        self.assertEqual(self.doc(), truoc)


class TestCanhVung(unittest.TestCase):
    def test_khung_firmware_tru_le_200(self):
        f = lambda x, y: webapp.canh_vung({"x_mm": x, "y_mm": y, "age_s": 0})
        self.assertEqual((f(-1310, -800), f(1155, 1000), f(0, 0)), ("", "", ""))
        for xy in ((-1311, 0), (1156, 0), (0, -815), (0, 1001)):
            self.assertIn("ngoài vùng ESP cho chạy", f(*xy), xy)
        self.assertEqual(webapp.canh_vung(None), "")


@unittest.skipIf(dom.MiniRacer is None, "khong co py_mini_racer")
class TestJs(cj.CtlBase):
    def setUp(self):
        super().setUp()
        self.c.eval(dom._doc("static", "vitri.js"))
        self.c.eval("CTL_ON.khung = { x_min_mm: -1510, x_max_mm: 1355, y_min_mm: -1000, y_max_mm: 1200 };"
                    "var __ON = { ctl: CTL_ON, sta: { mode: 'DONE', age_s: 0 } }; __unlock();")

    def v(self, js):
        self.c.eval(js)

    def val(self, i):
        return self.j('document.getElementById("%s").value' % i)

    def poses(self):
        return [p for p in self.j("__posts") if p[0] == "pose"]

    def nut_pose(self, x, y, th):
        self.v("ctlOnLive(__ON); " + " ".join("document.getElementById('%s').value = '%s';" % kv
               for kv in (("ctl-px", x), ("ctl-py", y), ("ctl-pth", th))) + " __click('ctl-pose');")

    def chu(self):
        return self.j('document.getElementById("ctl-pose-note").textContent')

    def test_nut_pose_xac_nhan_roi_gui_va_hien_phan_hoi(self):
        self.v("__reply = { ok: true, info: 'pose x -135 y -625 mm' };")
        self.nut_pose("-135.4", "-624.6", "90.04")
        self.assertEqual(self.poses(), [])
        self.v("__click('ctl-pose-co');")
        self.assertEqual({k: self.poses()[0][1][k] for k in ("x_mm", "y_mm", "th_deg", "nguon")},
                         {"x_mm": -135, "y_mm": -625, "th_deg": 90, "nguon": "tay"})

    def test_nut_pose_so_sai_khong_hoi(self):
        for x, y, th, chu in (("", "0", "0", "Nhập đủ"), ("0", "0", "181", "θ phải"),
                              ("1356", "0", "0", "Ngoài diện tích chạy"), ("0", "-1001", "0", "Ngoài diện tích chạy")):
            self.nut_pose(x, y, th)
            self.assertIn(chu, self.chu(), (x, y, th))
            self.assertTrue(self.j('document.getElementById("ctl-pose-xn").hidden'))
        self.assertEqual(self.poses(), [])

    def test_nut_pose_va_nut_dien_cung_khoa(self):
        self.v("vttCam = { x_mm: 1, y_mm: 2, yaw_deg: 3 }; vttDo = { x_mm: 1, y_mm: 2, th_deg: 3, gio: '1', tep: 't' };"
               " vttLan = Date.now();")                              # không để vttTai() ghi đè số giả
        for js, chu in (("ctlSetLock(true); ctlRender(); vttRender();", "Mở khoá"),
                        ("__unlock(); ctlOnLive({ ctl: CTL_ON, sta: { mode: 'RUN', age_s: 0 } });", "đang chạy")):
            self.v("ctlOnLive(__ON); " + js)
            self.assertEqual(self.j('["ctl-pose", "ctl-pose-cam", "ctl-pose-do"].map(i => document.getElementById(i).disabled)'),
                             [True, True, True])
            self.assertIn(chu, self.chu())
        self.v("__unlock(); ctlOnLive(__ON);")
        self.assertEqual(self.j('["ctl-pose", "ctl-pose-cam", "ctl-pose-do"].map(i => document.getElementById(i).disabled)'),
                         [False, False, False])

    def test_chon_o_khoa_khi_xe_dang_chay(self):
        """21/12/2026: "Chọn ô" phải mờ theo cùng luật với nút POSE."""
        self.v("ctlOnLive(__ON); vttChonDat(true);")
        self.assertEqual(self.j('[!!document.getElementById("ctl-pose-chon").disabled, vttChoose]'), [False, True])
        self.v("ctlOnLive({ ctl: CTL_ON, sta: { mode: 'RUN', age_s: 0 } });")
        self.assertEqual(self.j('[!!document.getElementById("ctl-pose-chon").disabled, vttChoose]'), [True, False])
        self.v("__click('ctl-pose-chon');")                      # bấm lúc khoá: không bật lại
        self.assertFalse(self.j("vttChoose"))
        self.v("ctlOnLive(__ON);")
        self.assertFalse(self.j('!!document.getElementById("ctl-pose-chon").disabled'))

    def test_cho_moc_ngoai_khoang_khong_gui_va_mac_dinh(self):
        self.v("CTL_ON.cho_moc = { t_max_ms: 500, min: 0, max: 2000, da_chinh: true }; ctlOnLive(__ON);")
        gui = lambda: [p[1].get("t_max_ms", p[1].get("mac_dinh")) for p in self.j("__posts") if p[0] == "cho_moc"]
        for sai in ("", "-1", "2001", "10.5"):
            self.v("document.getElementById('ctl-cho').value = '%s'; __click('ctl-cho-dat');" % sai)
            self.assertIn("Lỗi", self.j('document.getElementById("ctl-cho-note").textContent'), sai)
        self.assertEqual(gui(), [])
        self.v("document.getElementById('ctl-cho').value = '0'; __click('ctl-cho-dat'); __click('ctl-cho-md');")
        self.assertEqual(gui(), [0, True])

    def cap(self):
        return [self.val(i) for i in ("ctl-px", "ctl-py", "ctl-pth")]

    def go(self, i, v):
        self.v("var __e = document.getElementById('%s'); __e.value = '%s'; __e.fire('input', {});" % (i, v))

    def test_lay_tu_camera_chi_dien_o_khong_gui(self):
        self.v("ctlOnLive(__ON); vttLan = Date.now(); vttCam = { x_mm: 1, y_mm: 2, yaw_deg: 3, tags: '4' }; vttRender(); __click('ctl-pose-cam');")
        self.assertEqual(self.cap(), [1, 2, 3])
        self.assertEqual(self.j("vttNguon"), "camera")
        self.assertEqual(self.poses(), [])                          # chưa bấm POSE + xác nhận thì không gửi gì
        self.assertTrue(self.j('document.getElementById("ctl-pose-xn").hidden'))
        self.v("__click('ctl-pose'); __click('ctl-pose-co');")
        self.assertEqual({k: self.poses()[0][1][k] for k in ("x_mm", "y_mm", "th_deg", "nguon")},
                         {"x_mm": 1, "y_mm": 2, "th_deg": 3, "nguon": "camera"})

    def test_tu_luot_do_cuoi_chi_dien_o_khong_gui(self):
        self.v("ctlOnLive(__ON); vttLan = Date.now(); vttDo = { x_mm: -135, y_mm: -375, th_deg: 90, gio: '10:30:15', tep: 'vi_tri_thuc.csv' };"
               " vttRender(); __click('ctl-pose-do');")
        self.assertEqual(self.cap(), [-135, -375, 90])
        self.assertEqual(self.j("vttNguon"), "đo thước")
        self.assertIn("10:30:15", self.chu())
        self.assertEqual(self.poses(), [])
        self.v("__click('ctl-pose'); __click('ctl-pose-co');")
        self.assertEqual(self.poses()[0][1]["nguon"], "đo thước")

    def test_go_tay_dat_lai_nguon_va_huy_xac_nhan(self):
        self.v("ctlOnLive(__ON); vttDien(0, 0, 0, 'camera'); __click('ctl-pose');")
        self.assertFalse(self.j('document.getElementById("ctl-pose-xn").hidden'))
        self.go("ctl-px", "10")
        self.assertEqual((self.j("vttNguon"), self.j('document.getElementById("ctl-pose-xn").hidden')), ("tay", True))
        self.v("__click('ctl-pose-co');")
        self.assertEqual(self.poses(), [])

    def test_khung_pose_chon_o_va_goc_nhanh(self):
        self.v("ctlOnLive(__ON); __click('ctl-pose-chon');")
        self.assertFalse(self.j('document.getElementById("ctl-pose-goc-hang").hidden'))
        self.v("var __p = mmToCanvas(120, 100); vttPickDown({ offsetX: __p[0], offsetY: __p[1] });")
        self.assertEqual(self.cap()[:2], [115, 125])
        self.assertIn("rồi bấm POSE", self.chu())
        self.v("var __s = document.getElementById('ctl-pose-goc'); __s.value = '180'; __s.fire('change', {});")
        self.assertEqual(self.cap()[2], "180")
        self.assertEqual(self.poses(), [])
        self.v("__click('ctl-pose'); __click('ctl-pose-co');")
        self.assertEqual({k: self.poses()[0][1][k] for k in ("x_mm", "y_mm", "th_deg", "nguon")},
                         {"x_mm": 115, "y_mm": 125, "th_deg": 180, "nguon": "ô"})
        self.assertEqual(self.j("vttPickDown({ offsetX: 0, offsetY: 0 })"), False)

    def test_lien_ket_sang_agv_live_lay_host_tu_location(self):
        self.v("globalThis.location = { protocol: 'http:', hostname: 'pi.local' }; vttLien();")
        self.assertEqual(self.j('document.getElementById("vtt-lien").href'), "http://pi.local:8083/#hc")

    def test_canh_bao_ngoai_vung(self):
        self.v("ctlOnLive({ ctl: CTL_ON, canh_vung: 'Pose (0, -815) ngoài vùng ESP cho chạy' });")
        self.assertFalse(self.j('document.getElementById("vtt-canh").hidden'))
        self.v("ctlOnLive({ ctl: CTL_ON, canh_vung: '' });")
        self.assertTrue(self.j('document.getElementById("vtt-canh").hidden'))

if __name__ == "__main__":
    unittest.main()
