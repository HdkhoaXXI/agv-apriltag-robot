# -*- coding: utf-8 -*-
"""`tools/pi_setup/install_web_services.sh` – sudo / systemctl / ss / /proc / thư mục unit đều GIẢ."""
import os
import subprocess
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCRIPT = os.path.join(REPO, "tools", "pi_setup", "install_web_services.sh")
UNITS = ("agv-map", "agv-tag", "agv-loc")


class Base(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.tmp = t.name
        self.units, self.proc = os.path.join(self.tmp, "units"), os.path.join(self.tmp, "proc")
        os.mkdir(self.units)
        os.mkdir(self.proc)
        self.log = os.path.join(self.tmp, "lenh.log")
        self.ports = os.path.join(self.tmp, "ports")
        os.mkdir(self.ports)
        self.env = dict(os.environ, UNIT_DIR=self.units, PROC_ROOT=self.proc,
                        SUDO=self.fake("sudo", 'echo "sudo $*" >>"%s"; "$@"' % self.log),
                        SYSTEMCTL=self.fake("systemctl", 'echo "systemctl $*" >>"%s"; '
                                            '[ "$1" = is-active ] && echo active; exit 0' % self.log),
                        SS=self.fake("ss", 'cat "%s/${2##*:}" 2>/dev/null; exit 0' % self.ports))

    def fake(self, name, body):
        p = os.path.join(self.tmp, name)
        with open(p, "w") as f:
            f.write("#!/bin/bash\n%s\n" % body)
        os.chmod(p, 0o755)
        return p

    def proc_gia(self, pid, argv, cgroup="/user.slice/session-1.scope", port=None):
        d = os.path.join(self.proc, str(pid))
        os.mkdir(d)
        with open(os.path.join(d, "cmdline"), "wb") as f:
            f.write(b"\0".join(a.encode() for a in argv) + b"\0")
        with open(os.path.join(d, "cgroup"), "w") as f:
            f.write("0::%s\n" % cgroup)
        if port:
            with open(os.path.join(self.ports, str(port)), "w") as f:
                f.write('LISTEN 0 128 0.0.0.0:%d 0.0.0.0:* users:(("python3",pid=%d,fd=3))\n' % (port, pid))

    def run_sh(self, *args):
        return subprocess.run(["bash", SCRIPT, *args], env=self.env, capture_output=True, text=True, timeout=30)

    def calls(self):
        if not os.path.exists(self.log):
            return []
        with open(self.log) as f:
            return f.read().splitlines()

    def installed(self):
        return sorted(os.listdir(self.units))


class TestCai(Base):
    def test_dry_run_khong_lam_gi(self):
        for args in ((), ("--uninstall",), ("--help",), ("-h",)):
            r = self.run_sh(*args)
            self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("[dry-run]", self.run_sh().stdout)
        self.assertEqual((self.calls(), self.installed()), ([], []))
        self.assertEqual(self.run_sh("--aply").returncode, 2)

    def test_apply_chay_lai_nhieu_lan(self):
        for _ in range(2):
            r = self.run_sh("--apply")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.installed(), sorted(u + ".service" for u in UNITS))
        c = self.calls()
        self.assertIn("systemctl daemon-reload", c)
        self.assertIn("systemctl enable --now agv-map agv-tag agv-loc", c)
        self.assertFalse([x for x in c if "restart" in x])               # không đổi gì: không khởi động lại
        for u in ("agv-link", "camlive") + UNITS:
            self.assertIn("%s: active" % u, r.stdout)

    def test_unit_doi_noi_dung_thi_try_restart(self):
        with open(os.path.join(self.units, "agv-tag.service"), "w") as f:
            f.write("cu\n")
        self.assertEqual(self.run_sh("--apply").returncode, 0)
        self.assertIn("systemctl try-restart agv-tag", self.calls())

    def check_chan(self, *chu):
        r = self.run_sh("--apply")
        self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
        for c in chu:
            self.assertIn(c, r.stdout)
        self.assertEqual((self.calls(), self.installed()), ([], []))
        self.assertEqual(self.run_sh().returncode, 0)                    # xem trước vẫn in được

    def test_cong_bi_chiem_boi_tien_trinh_tay(self):
        self.proc_gia(4242, ["python3", "app.py", "--port", "8083"], port=8083)
        self.check_chan("cong 8083: BI CHIEM", "PID 4242")

    def test_cong_khong_doc_duoc_pid(self):
        with open(os.path.join(self.ports, "8082"), "w") as f:
            f.write("LISTEN 0 128 0.0.0.0:8082 0.0.0.0:*\n")
        self.check_chan("cong 8082: DANG BI CHIEM")

    def test_localize_chay_tay_ke_ca_dry(self):
        self.proc_gia(77, ["/usr/bin/python3", "localize.py"])
        self.check_chan("localize.py dang chay tay, PID 77")

    def test_tien_trinh_cua_chinh_dich_vu_khong_chan(self):
        self.proc_gia(11, ["/usr/bin/python3", "/x/app.py"], "/system.slice/agv-map.service", port=8082)
        self.proc_gia(12, ["/usr/bin/python3", "/x/app.py"], "/system.slice/agv-tag.service", port=8083)
        self.proc_gia(13, ["/usr/bin/python3", "/x/localize.py", "--send"], "/system.slice/agv-loc.service")
        self.proc_gia(14, ["grep", "localize.py"])
        r = self.run_sh("--apply")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_go_cai(self):
        self.run_sh("--apply")
        r = self.run_sh("--uninstall")                                   # không --apply: giữ nguyên
        self.assertEqual(len(self.installed()), 3, r.stdout)
        r = self.run_sh("--uninstall", "--apply")
        self.assertEqual((r.returncode, self.installed()), (0, []), r.stderr)
        self.assertIn("systemctl disable --now agv-map agv-tag agv-loc", self.calls())
        n = len(self.calls())
        self.assertEqual(self.run_sh("--uninstall", "--apply").returncode, 0)
        self.assertEqual(len(self.calls()), n)


if __name__ == "__main__":
    unittest.main()
