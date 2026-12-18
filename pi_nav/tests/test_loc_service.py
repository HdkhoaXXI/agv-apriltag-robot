# -*- coding: utf-8 -*-
"""API bật định vị (agv-loc). KHÔNG gọi systemctl / sudo thật: RUN / POPEN / PROC_ROOT đều là giả."""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

PI_NAV = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PI_NAV)
sys.path.insert(0, os.path.join(PI_NAV, "tagview"))
import app as tv                    # noqa: E402
import loc_service                  # noqa: E402

TS = "100.101.102.103"
START = ["/usr/bin/sudo", "-n", "/usr/bin/systemctl", "start", "agv-loc.service"]


class Done:
    def __init__(self, rc=0, out="", cham=False):
        self.returncode, self.out, self.cham = rc, out, cham

    def communicate(self, timeout=None):
        if self.cham and timeout is not None:
            raise subprocess.TimeoutExpired("x", timeout)
        return self.out, None


class Base(unittest.TestCase):
    def setUp(self):
        self.old = (loc_service.RUN, loc_service.POPEN, loc_service.PROC_ROOT)
        self.proc = tempfile.mkdtemp(prefix="agvloc_proc_")
        self.state = "inactive"
        self.calls = []                     # mọi lệnh có tác động
        self.result = Done()

        def run(cmd, **kw):
            self.assertEqual(cmd, ["/usr/bin/systemctl", "is-active", "agv-loc.service"])
            return subprocess.CompletedProcess(cmd, 0 if self.state == "active" else 3, self.state + "\n", "")

        def popen(cmd, **kw):
            self.calls.append(list(cmd))
            self.assertNotIn("shell", kw)
            return self.result

        loc_service.RUN, loc_service.POPEN, loc_service.PROC_ROOT = run, popen, self.proc
        self.c = tv.app.test_client()

    def tearDown(self):
        loc_service.RUN, loc_service.POPEN, loc_service.PROC_ROOT = self.old
        shutil.rmtree(self.proc)

    def fake_proc(self, pid, *argv):
        d = os.path.join(self.proc, str(pid))
        os.mkdir(d)
        with open(os.path.join(d, "cmdline"), "wb") as f:
            f.write(b"\0".join(a.encode() for a in argv) + b"\0")

    def post(self, ip=TS, **kw):
        if "json" not in kw and "data" not in kw:
            kw["json"] = {"confirm": True}
        return self.c.post("/api/loc/start", environ_base={"REMOTE_ADDR": ip}, **kw)


class TestNguon(Base):
    def test_nguon_ngoai_bi_tu_choi(self):
        for ip in ("192.168.1.20", "10.0.0.5", "8.8.8.8", "100.63.255.255", "100.128.0.1", "100.0.0.1",
                   "127.0.0.2", "::1", ""):
            with self.subTest(ip=ip):
                self.assertEqual(self.post(ip).status_code, 403)
        self.assertEqual(self.calls, [])

    def test_x_forwarded_for_khong_duoc_tin(self):
        r = self.post("192.168.1.20", headers={"X-Forwarded-For": "127.0.0.1"})
        self.assertEqual(r.status_code, 403)
        self.assertEqual(self.calls, [])

    def test_localhost_va_tailscale_duoc_nhan(self):
        for ip in ("127.0.0.1", "100.64.0.1", TS, "100.127.255.254"):
            with self.subTest(ip=ip):
                self.assertEqual(self.post(ip).status_code, 200)
        self.assertEqual(self.calls, [START] * 4)


class TestXacNhan(Base):
    def test_thieu_confirm_bi_tu_choi(self):
        for kw in ({"json": {}}, {"json": {"confirm": False}}, {"json": {"confirm": "true"}}, {"json": {"confirm": 1}},
                   {"json": [True]}, {"data": "confirm=true", "content_type": "application/x-www-form-urlencoded"},
                   {"data": '{"confirm": true}', "content_type": "text/plain"}, {"data": ""}):
            with self.subTest(kw=kw):
                r = self.post(**kw)
                self.assertEqual(r.status_code, 409)
                self.assertTrue(r.get_json()["need_confirm"])
        self.assertEqual(self.calls, [])

    def test_get_khong_bat_duoc(self):
        self.assertEqual(self.c.get("/api/loc/start", environ_base={"REMOTE_ADDR": TS}).status_code, 405)
        self.assertEqual(self.calls, [])

    def test_tham_so_cua_client_khong_vao_lenh(self):
        r = self.post(json={"confirm": True, "unit": "agv-link.service", "action": "stop", "args": ["x"]})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.calls, [START])


class TestDangChay(Base):
    def test_dang_chay_thi_khong_goi_lai(self):
        for s in ("active", "activating", "reloading", "deactivating"):
            with self.subTest(state=s):
                self.state = s
                self.assertEqual(self.post().status_code, 409)
        self.assertEqual(self.calls, [])

    def test_chay_tay_trong_terminal_thi_khong_bat_them(self):
        self.fake_proc(4321, "python3", "/home/x/pi_nav/localize.py", "--send")
        r = self.post()
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.get_json()["manual_pids"], [4321])
        self.assertEqual(self.calls, [])

    def test_tien_trinh_khac_khong_bi_nham(self):
        self.fake_proc(10, "python3", "localize.py")                    # --dry
        self.fake_proc(11, "grep", "localize.py", "--send")
        self.fake_proc(12, "python3", "other.py", "--send")
        self.fake_proc(13, "bash", "-c", "python3 localize.py --send")
        self.assertEqual(loc_service.sender_pids(), [])

    def test_khong_doc_duoc_trang_thai_thi_khong_bat(self):
        def hong(cmd, **kw):
            raise OSError("khong co systemctl")
        loc_service.RUN = hong
        self.assertEqual(self.post().status_code, 500)
        self.assertEqual(self.calls, [])

    def test_failed_thi_bat_lai_duoc(self):
        self.state = "failed"
        self.assertEqual(self.post().status_code, 200)
        self.assertEqual(self.calls, [START])


class TestKetQua(Base):
    def test_sudo_loi_thi_bao_loi(self):
        self.result = Done(1, "sudo: a password is required")
        r = self.post()
        self.assertEqual(r.status_code, 500)
        self.assertIn("password is required", r.get_json()["error"])

    def test_khoi_dong_lau_thi_tra_pending(self):
        self.result = Done(cham=True)
        r = self.post()
        self.assertEqual(r.status_code, 202)
        self.assertTrue(r.get_json()["pending"])

    def test_status(self):
        for state, locked in (("inactive", False), ("active", True), ("activating", True), ("failed", False)):
            self.state = state
            d = self.c.get("/api/loc/status", environ_base={"REMOTE_ADDR": TS}).get_json()
            self.assertEqual((d["state"], d["locked"], d["allowed"]), (state, locked, True))
        d = self.c.get("/api/loc/status", environ_base={"REMOTE_ADDR": "192.168.1.9"}).get_json()
        self.assertFalse(d["allowed"])
        self.assertEqual(self.calls, [])


class TestFileCai(unittest.TestCase):
    def rd(self, name):
        with open(os.path.join(PI_NAV, "systemd", name), encoding="utf-8") as f:
            return [ln.strip() for ln in f if ln.strip() and not ln.lstrip().startswith("#")]

    def test_sudoers_dung_mot_lenh_va_khop_lenh_goi(self):
        lines = self.rd("agv-loc.sudoers")
        self.assertEqual(lines, ["pi ALL=(root) NOPASSWD: " + " ".join(loc_service.START_CMD[2:])])

    def test_unit(self):
        u = self.rd("agv-loc.service")
        self.assertIn("After=agv-link.service camlive.service", u)
        self.assertIn("ExecStart=/usr/bin/python3 /home/pi/codes_AGV/pi_nav/localize.py --send", u)
        for cam in ("Requires=", "BindsTo="):
            self.assertFalse([ln for ln in u if ln.startswith(cam)], cam)
        self.assertNotIn("--no-still-check", " ".join(u))

    def test_ba_unit_thong_nhat(self):
        """Duyệt 03/12/2026 11:10: cả ba tự chạy khi khởi động."""
        repo = os.path.dirname(PI_NAV)
        goc = "/home/pi/codes_AGV/"
        units = {"pi_nav/systemd/agv-loc.service": ("pi_nav", "pi_nav/localize.py --send"),
                 "pi_map/systemd/agv-map.service": ("pi_map", "pi_map/app.py --port 8082"),
                 "pi_nav/tagview/systemd/agv-tag.service": ("pi_nav/tagview", "pi_nav/tagview/app.py --port 8083")}
        for path, (wd, cmd) in units.items():
            with open(os.path.join(repo, path), encoding="utf-8") as f:
                u = [ln.strip() for ln in f if ln.strip() and not ln.startswith("#")]
            for dong in ("User=pi", "WorkingDirectory=" + goc + wd, "ExecStart=/usr/bin/python3 " + goc + cmd,
                         "After=agv-link.service camlive.service", "Wants=agv-link.service camlive.service",
                         "Restart=always", "RestartSec=2", "[Install]", "WantedBy=multi-user.target"):
                self.assertIn(dong, u, path)
        for dong in ("MemoryMax=400M", "Nice=10", "CPUWeight=20"):
            self.assertIn(dong, u, "agv-tag")


if __name__ == "__main__":
    unittest.main()
