# -*- coding: utf-8 -*-
"""Ô "Tốc độ" trên web (2.8.0): dòng chữ `v <mm/s>`, chỉ khi không có lượt chạy. Socket giả trong thư mục tạm."""
import re
import time
import unittest

import test_ctl_js as cj
import test_js_dom as dom
import test_quyen_lai as ql
import test_vitri as vt

import app as webapp
import esp_ctl
import live_state
import tuong_phong
from agvlink import protocol


class EspV(vt.EspGia):
    """Trả lời lệnh `v` như t08_path.cpp; `vmax` = trần của xe."""
    vmax = 200

    def _run(self):
        while not self._stop.is_set():
            try:
                c, _ = self.srv.accept()
            except OSError:
                continue
            c.settimeout(1.0)
            try:
                line = c.recv(200)
                self.rx.append(line)
                if self.tra == "im":
                    time.sleep(0.5)                      # quá hạn chờ của EspCtl (0,3 s)
                else:
                    v = int(line.split()[1])
                    if v > self.vmax:
                        c.sendall(protocol.build("LOG", 1, f"v {v} > toi da {self.vmax} mm/s - kep ve {self.vmax}; khong tang them"))
                    c.sendall(protocol.build("LOG", 2, f"v {min(v, self.vmax)} mm/s (chi trong RAM)"))
                time.sleep(0.05)
            except OSError:
                pass
            finally:
                c.close()


class TestMayChu(ql.Base):
    def setUp(self):
        super().setUp()
        self.esp = EspV(self.tmp.name)
        self.addCleanup(self.esp.close)
        self.lenh = self.watch.client
        self.watch.client = esp_ctl.EspCtl(self.esp.path, timeout_s=0.3)
        self.a.mo()
        self.a.quyen("xin", ten="A")
        self.xe("IDLE")

    def xe(self, mode):
        self.state.apply({"kind": "STA", "mode": mode, "loc": 2})

    def dat(self, v, tab=None):
        return (tab or self.a).goi("/api/ctl/toc_do", mm_s=v)

    def khoa(self):
        return webapp.ctl_info(True)["toc_do"]["khoa"]

    def test_doi_duoc_khi_khong_chay_ke_ca_web_khoa(self):
        for mode, v in (("IDLE", 100), ("DONE", 40), ("READY", 200)):
            self.xe(mode)
            self.watch.khoa = True                       # vừa STOP = web khoá: `v` không làm xe chạy nên vẫn đổi được
            r = self.dat(v)
            self.assertEqual((r.status_code, r.get_json()["mm_s"]), (200, v), mode)
        self.assertEqual(self.esp.rx, [b"v 100\n", b"v 40\n", b"v 200\n"])

    def test_run_va_pause_thi_409_khong_gui(self):
        for mode in ("RUN", "PAUSE", "FAULT"):           # kể cả lượt do terminal ra lệnh
            self.xe(mode)
            r = self.dat(100)
            self.assertEqual((r.status_code, r.get_json()["ma_loi"]), (409, "STATE"), mode)
        self.xe("RUN")
        self.assertTrue(self.khoa())
        self.assertEqual(self.esp.rx, [])

    def test_ca_luot_bi_khoa_mo_lai_sau_stop(self):
        self.watch.client = self.lenh
        self.watch.khoa = False
        self.assertTrue(self.route.start_route("ca", [ql.A])["ok"])
        n = len(self.link.names())
        for mode in ("RUN", "PAUSE", "DONE"):            # DONE = đang đứng chờ giữa hai chặng
            self.xe(mode)
            r = self.dat(100)
            self.assertEqual((r.status_code, r.get_json()["ma_loi"]), (409, "LO_TRINH"), mode)
            self.assertTrue(self.khoa())
        self.assertEqual(len(self.link.names()), n)
        self.route.command("STOP", "ca")
        self.xe("IDLE")
        self.watch.tick()
        self.assertFalse(self.khoa())
        self.watch.client = esp_ctl.EspCtl(self.esp.path, timeout_s=0.3)
        self.assertEqual(self.dat(100).status_code, 200)

    def test_vua_gui_goto_ma_sta_chua_doi_thi_van_khoa(self):
        self.watch.theo_doi("ca")
        self.assertEqual(self.dat(100).status_code, 409)
        self.assertEqual(self.esp.rx, [])

    def test_sta_cu_hoac_sai_quyen(self):
        self.assertEqual(self.dat(100, self.b).status_code, 423)
        self.t += 5
        self.a.mo()
        self.assertEqual(self.dat(100).get_json()["ma_loi"], "STATE")
        self.assertEqual(self.esp.rx, [])

    def test_gioi_han_theo_vmax_cua_xe(self):
        for sai in (30, 45, 100.0, "100", None, True, 410):
            self.assertEqual(self.dat(sai).status_code, 400, sai)
        self.assertEqual(self.dat(210).get_json()["ma_loi"], "RANGE")          # chưa nghe vmax: mặc định 200
        self.assertEqual(self.esp.rx, [])
        self.frame("LOG", 1, "vmax 300 mm/s - DA LUU NVS (giu sau khi khoi dong lai)")
        self.esp.vmax = 300
        self.assertEqual(self.dat(250).status_code, 200)
        self.frame("LOG", 1, "V_XE_MAX 150 mm/s (go tay / NVS; mac dinh 200)")
        self.assertEqual(self.dat(160).status_code, 400)

    def test_xe_kep_thi_bao_so_that_va_im_lang_thi_khong_gui_lai(self):
        self.esp.vmax = 120
        self.assertEqual(self.dat(200).get_json()["mm_s"], 120)
        self.esp.tra = "im"
        self.assertEqual(self.dat(100).get_json()["ma_loi"], "TIMEOUT")
        self.assertEqual(len(self.esp.rx), 2)


class TestThuan(unittest.TestCase):
    def test_hang_so_khop_firmware(self):
        cfg = (tuong_phong._CONFIG_H).read_text(encoding="utf-8")
        self.assertEqual(int(re.search(r"MOVE_V_MIN_MM_S = (\d+)", cfg)[1]), esp_ctl.V_MIN_MM_S)
        self.assertEqual(tuong_phong.hang_so_fw("VMAX_MAX_MM_S"), esp_ctl.V_MAX_MM_S)

    def test_nghe_vmax_tu_log(self):
        s = live_state.LiveState()
        for chu, mong in (("vmax 250 mm/s (go tay / NVS; cho phep 100..400; mac dinh 200) - `vmax <mm/s>` doi", 250),
                          ("vmax: lenh v / goto / profile vuot so nay bi KEP ve no (khong tu choi)", 250),
                          ("vmax: `900` khong hop le hoac ngoai 100..400 mm/s - KHONG doi (hien 250)", 250),
                          ("vmax def: da XOA so trong NVS - ve 200 mm/s", 200),
                          ("vmax: nap tu NVS 180 mm/s (mac dinh 200) - go `vmax def` de ve mac dinh", 180),
                          ("v 250 > toi da 190 mm/s - kep ve 190; khong tang them", 190),
                          ("dung: v <mm/s> (>= 40; hien 140; tren 170 thi bi KEP; khong tu choi)", 170),
                          ("v 140 mm/s (chi trong RAM)", 170)):
            s.apply({"kind": "LOG", "text": chu})
            self.assertEqual(s.route_now()["vmax"], mong, chu)
        self.assertEqual(s.route_now()["v_dat"], 140)
        s.apply({"kind": "BOOT", "fw": "1.8.2"})
        self.assertIsNone(s.route_now()["vmax"])


@unittest.skipIf(dom.MiniRacer is None, "khong co py_mini_racer – JS CHUA KIEM")
class TestGiaoDien(cj.CtlBase):
    def live(self, khoa="false", v="140"):
        self.c.eval('ctlOnLive({ sta: { mode: "IDLE", age_s: 0.1 }, ctl: Object.assign({}, CTL_ON, { toc_do: { mm_s: %s, max: 200,'
                    ' min: 40, buoc: 10, khoa: %s } }) });' % (v, khoa))

    def el(self, i, thuoc="textContent"):
        return self.j('document.getElementById("%s").%s' % (i, thuoc))

    def test_khoa_thi_mo_va_hien_so_dang_dung(self):
        self.live("true")
        self.assertEqual((self.el("ctl-v-o", "disabled"), self.el("ctl-v-dat", "disabled"), self.el("ctl-v-khoa", "hidden")),
                         (True, True, False))
        self.assertEqual((self.el("ctl-v"), self.el("ctl-v-o", "value")), ("140 mm/s", "140"))
        self.assertIn("đang có lượt chạy", self.el("ctl-v-note"))
        self.c.eval("ctlVGui(100)")
        self.assertEqual(self.j("__cmds()"), [])
        self.live()
        self.assertEqual((self.el("ctl-v-o", "disabled"), self.el("ctl-v-khoa", "hidden")), (False, True))

    def test_gui_va_chan_so_sai(self):
        self.live()
        self.c.eval('__reply = { ok: true, mm_s: 100 };')
        for sai in ("30", "105", "210", "NaN"):
            self.c.eval("ctlVGui(%s)" % sai)
            self.assertIn("Lỗi", self.el("ctl-v-note"), sai)
        self.assertEqual(self.j("__cmds()"), [])
        self.c.eval("ctlVGui(100)")
        self.assertEqual(self.j("__cmds()"), ["toc_do"])


if __name__ == "__main__":
    unittest.main()
