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
                elif line.split()[0] != b"v":
                    self.nvs(c, *line.decode().split())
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

    kieu = "luu"                                             # "luu" | "ram" | "run" | "im": cách trả lời vmax / acc / dec

    def nvs(self, c, ten, so):
        """Chữ y như cmdVmax / cmdAccDec của t08_path.cpp (linkLog đổi "," thành ";")."""
        dv, md, lo, hi = ("mm/s", 200, 100, 400) if ten == "vmax" else ("mm/s2", 300, 50, 3000)
        if self.kieu == "im":
            return time.sleep(0.5)
        if self.kieu == "run":
            chu = f"{ten}: dang RUN - khong doi"
        elif self.kieu == "tu_choi":
            chu = f"{ten}: `{so}` khong hop le hoac ngoai {lo}..{hi} {dv} - KHONG doi (hien {md})"
        elif so == "def":
            chu = f"{ten} def: " + (f"da XOA so trong NVS - ve {md} {dv}" if self.kieu == "luu"
                                    else f"ve {md} {dv} trong RAM; nhung KHONG xoa duoc NVS")
            so = md
        else:
            chu = f"{ten} {so} {dv} - " + ("DA LUU NVS (giu sau khi khoi dong lai)" if self.kieu == "luu"
                                          else "KHONG luu duoc NVS (chi RAM den khi reset)")
        if ten == "vmax" and self.kieu in ("luu", "ram"):
            self.vmax = int(so)
        c.sendall(protocol.build("LOG", 1, chu))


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
        self.assertEqual(self.dat(310).status_code, 400)
        r = self.dat(210)                                                      # chưa nghe vmax: mặc định 200
        self.assertEqual((r.status_code, r.get_json()["ma_loi"]), (409, "QUA_TRAN"))
        self.assertEqual(self.esp.rx, [])
        self.frame("LOG", 1, "vmax 300 mm/s - DA LUU NVS (giu sau khi khoi dong lai)")
        self.esp.vmax = 300
        self.assertEqual(self.dat(250).status_code, 200)
        self.frame("LOG", 1, "V_XE_MAX 150 mm/s (go tay / NVS; mac dinh 200)")
        self.assertEqual(self.dat(160).get_json()["ma_loi"], "QUA_TRAN")

    def test_xe_kep_thi_bao_so_that_va_im_lang_thi_khong_gui_lai(self):
        self.esp.vmax = 120
        self.assertEqual(self.dat(200).get_json()["mm_s"], 120)
        self.esp.tra = "im"
        self.assertEqual(self.dat(100).get_json()["ma_loi"], "TIMEOUT")
        self.assertEqual(len(self.esp.rx), 2)


    # ---------- nâng trần tới 300 (29/12/2026) ----------
    def nang(self, v, **kw):
        r = self.a.goi("/api/ctl/toc_do", mm_s=v, nang_tran=True, **kw)
        return r.status_code, r.get_json()

    def test_qua_tran_doi_vmax_truoc_roi_moi_v(self):
        ma, j = self.nang(300)
        self.assertEqual((ma, j["ok"], j["mm_s"], j["tran"], j["tran_luu"]), (200, True, 300, 300, True))
        self.assertEqual(self.esp.rx, [b"vmax 300\n", b"v 300\n"])
        self.esp.rx.clear()                                  # trong trần thì không đụng vmax dù có cờ
        self.nang(200)
        self.assertEqual(self.esp.rx, [b"v 200\n"])

    def test_vmax_khong_xac_nhan_thi_khong_gui_v(self):
        for kieu, ma_loi in (("tu_choi", "TU_CHOI"), ("run", "STATE"), ("im", "TIMEOUT")):
            self.esp.kieu = kieu
            self.esp.rx.clear()
            for goi in (lambda: self.nang(250)[1], lambda: self.a.goi("/api/ctl/toc_do", ve_200=True).get_json()):
                j = goi()
                self.assertEqual((j["ok"], j["ma_loi"]), (False, ma_loi), kieu)
                self.assertIn("KHÔNG gửi tốc độ", j["info"])
            self.assertEqual(self.esp.rx, [b"vmax 250\n", b"vmax def\n"], kieu)

    def test_vmax_duoc_nhung_v_im_lang(self):
        self.watch.client.set_v = lambda v: {"ok": False, "ma_loi": "TIMEOUT", "info": "im", "seq": None, "da_gui": True}
        j = self.nang(300)[1]
        self.assertEqual((j["ok"], j["tran"]), (False, 300))
        self.assertIn("trần đã là 300 mm/s nhưng tốc độ CHƯA đổi", j["info"])

    def test_ve_200(self):
        for kieu, luu in (("luu", True), ("ram", False)):
            self.esp.rx.clear()
            self.esp.kieu, self.esp.vmax = kieu, 300
            j = self.a.goi("/api/ctl/toc_do", ve_200=True).get_json()
            self.assertEqual((j["ok"], j["mm_s"], j["tran"], j["tran_luu"]), (True, 200, 200, luu))
            self.assertEqual(self.esp.rx, [b"vmax def\n", b"v 200\n"])

    def test_so_sai_du_co_co(self):
        for sai in (310, 305, 400, 301, "300", None, True, 299.0):
            self.assertEqual(self.nang(sai)[0], 400, sai)
        self.assertEqual(self.esp.rx, [])

    # ---------- acc / dec ----------
    def gt(self, ten="acc", tab=None, **kw):
        r = (tab or self.a).goi("/api/ctl/gia_toc", ten=ten, **kw)
        return r.status_code, r.get_json()

    def test_gia_toc_bien_va_ngoai_bien(self):
        for ten in ("acc", "dec"):
            self.esp.rx.clear()
            for so in (100, 101, 300, 599, 600):
                ma, j = self.gt(ten, so=so)
                self.assertEqual((ma, j["ok"], j["so"], j["luu"]), (200, True, so, True))
            self.assertEqual(self.esp.rx, [b"%s %d\n" % (ten.encode(), n) for n in (100, 101, 300, 599, 600)])
            self.esp.rx.clear()
            for so in (99, 601, 0, -300, 300.0, "300", None, True):
                self.assertEqual(self.gt(ten, so=so)[0], 400, so)
            self.assertEqual(self.esp.rx, [])
            self.assertEqual(self.gt(ten, mac_dinh=True)[1]["so"], 300)
            self.assertEqual(self.esp.rx, [b"%s def\n" % ten.encode()])
        self.assertEqual(self.gt("vmax", so=300)[0], 400)
        self.assertEqual(self.gt("acc")[0], 400)

    def test_gia_toc_tu_choi_im_lang_khong_luu(self):
        for kieu, ma_loi, http in (("tu_choi", "TU_CHOI", 200), ("run", "STATE", 409), ("im", "TIMEOUT", 200)):
            self.esp.kieu = kieu
            self.esp.rx.clear()
            for kw in ({"so": 400}, {"mac_dinh": True}):
                ma, j = self.gt(**kw)
                self.assertEqual((ma, j["ok"], j["ma_loi"]), (http, False, ma_loi), (kieu, kw))
            self.assertEqual(len(self.esp.rx), 2)                # mỗi lần bấm đúng một lần gửi
        time.sleep(0.6)                                          # ESP giả còn đang "im" ở lần trước
        self.esp.kieu = "ram"
        for kw in ({"so": 400}, {"mac_dinh": True}):
            self.assertEqual([self.gt(**kw)[1][k] for k in ("ok", "luu")], [True, False])

    def test_khoa_chung_kem_ly_do(self):
        def ca(ly, khoa=True):
            t = webapp.ctl_info(True)["toc_do"]
            self.assertEqual((t["ly"], t["khoa"]), (ly, khoa))
            self.esp.rx.clear()
            for url, kw in (("toc_do", {"mm_s": 100}), ("toc_do", {"ve_200": True}), ("gia_toc", {"ten": "dec", "so": 300})):
                r = self.a.goi("/api/ctl/" + url, **kw)
                self.assertEqual((r.status_code, r.get_json()["info"]), (409, ly), (url, kw))
                self.assertEqual(self.b.goi("/api/ctl/" + url, **kw).status_code, 423)
            self.assertEqual(self.esp.rx, [])
        for mode in ("RUN", "PAUSE"):
            self.xe(mode)
            ca(f"xe đang {mode}")
        self.xe("DONE")
        r = {"id": 1, "chay": True, "tam_dung": False, "leg": {"cho": {"t0": 0}}, "diem": [{"i": 7, "j": 4}], "da_toi": 0, "vong": 1, "so_vong": 1,
             "ly_do": "", "xong": False}
        for doi, ly in (({}, "đang chờ ở mốc"), ({"leg": {"nghi": 1}}, "đang nghỉ giữa hai vòng"), ({"leg": {}}, "đang có lượt chạy"),
                        ({"leg": {}, "tam_dung": True}, "lượt chạy đang PAUSE"), ({"leg": {}, "quay": 90}, "xe đang xoay tại chỗ")):
            self.route._r = dict(r, **doi)
            ca(ly)
        self.route._r = dict(r, tam_dung=True, ne={"den": self.t + 5})
        self.assertEqual(self.route.toc_do()["ly"], "đang chờ Tự né")
        self.route._r = None
        self.t += 2                                              # $STA cũ hơn 1 s
        self.a.nhip()
        self.assertEqual(self.route.toc_do()["ly"], "mất liên kết với xe")
        self.assertEqual(self.a.goi("/api/ctl/gia_toc", ten="acc", so=300).status_code, 409)
        self.assertEqual(self.esp.rx, [])


class TestThuan(unittest.TestCase):
    def test_hang_so_khop_firmware(self):
        cfg = (tuong_phong._CONFIG_H).read_text(encoding="utf-8")
        self.assertEqual(int(re.search(r"MOVE_V_MIN_MM_S = (\d+)", cfg)[1]), esp_ctl.V_MIN_MM_S)
        self.assertGreaterEqual(tuong_phong.hang_so_fw("VMAX_MAX_MM_S"), esp_ctl.V_MAX_MM_S)
        self.assertEqual(esp_ctl.V_MAX_MM_S, 300)
        self.assertEqual(tuong_phong.hang_so_fw("VMAX_MIN_MM_S"), esp_ctl.VMAX_MIN_MM_S)
        self.assertEqual(tuong_phong.hang_so_fw("V_XE_MAX_MM_S"), 200)
        self.assertEqual(int(re.search(r"float MOVE_ACC_MM_S2 = (\d+)", cfg)[1]), esp_ctl.GT_MD)
        for ten in ("ACC", "DEC"):
            self.assertLessEqual(int(re.search(ten + r"_MIN_MM_S2 = (\d+)", cfg)[1]), esp_ctl.GT_MIN)
            self.assertGreaterEqual(int(re.search(ten + r"_MAX_MM_S2 = (\d+)", cfg)[1]), esp_ctl.GT_MAX)

    def test_nghe_gia_toc_tu_log(self):
        s = live_state.LiveState()
        self.assertEqual(s.route_now()["gt"], {})
        for chu, acc, dec in (("acc: nap tu NVS 400 mm/s2 (mac dinh 300) - go `acc def` de ve mac dinh", 400, None),
                              ("dec 250 mm/s2 - DA LUU NVS (giu sau khi khoi dong lai)", 400, 250),
                              ("dec 250 mm/s2 -> quang phanh tu 200 mm/s la 80 mm", 400, 250),
                              ("acc def: da XOA so trong NVS - ve 300 mm/s2", 300, 250),
                              ("dec def: ve 300 mm/s2 trong RAM; nhung KHONG xoa duoc NVS", 300, 300),
                              ("acc 350 / dec 280 mm/s2 (NVS / NVS; mac dinh 300) - quang phanh tu V_XE_MAX 71 mm", 350, 280),
                              ("acc: `9000` khong hop le hoac ngoai 50..3000 mm/s2 - KHONG doi (hien 360)", 360, 280),
                              ("acc 370 mm/s2 (mac dinh; cho phep 50..3000; mac dinh 300) - `acc <mm/s2>` doi", 370, 280),
                              ("acc: dang RUN - khong doi doc gia toc giua chang", 370, 280)):
            s.apply({"kind": "LOG", "text": chu})
            self.assertEqual((s.route_now()["gt"].get("acc"), s.route_now()["gt"].get("dec")), (acc, dec), chu)
        s.apply({"kind": "BOOT", "fw": "1.8.5-quay"})
        self.assertEqual(s.route_now()["gt"], {})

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
    def setUp(self):
        super().setUp()
        self.c.eval(dom._doc("static", "gia_toc.js"))

    def live(self, khoa="false", v="140", tran=200, ly="", acc="null", dec="300"):
        self.c.eval('ctlOnLive({ sta: { mode: "IDLE", age_s: 0.1 }, ctl: Object.assign({}, CTL_ON, { toc_do: { mm_s: %s, max: 300,'
                    ' tran: %d, tran_md: 200, ly: "%s", min: 40, buoc: 10, khoa: %s }, gia_toc: { acc: %s, dec: %s, min: 100, max: 600, md: 300 } }) });'
                    % (v, tran, ly, khoa, acc, dec))

    def el(self, i, thuoc="textContent"):
        return self.j('document.getElementById("%s").%s' % (i, thuoc))

    def test_khoa_thi_mo_va_hien_so_dang_dung(self):
        self.live("true")
        self.assertEqual((self.el("ctl-v-o", "disabled"), self.el("ctl-v-dat", "disabled"), self.el("ctl-v-khoa", "hidden")),
                         (True, True, False))
        self.assertEqual((self.el("ctl-v"), self.el("ctl-v-o", "value")), ("140", "140"))
        self.assertIn("đang có lượt chạy", self.el("ctl-v-note"))
        self.c.eval("ctlVGui(100)")
        self.assertEqual(self.j("__cmds()"), [])
        self.live()
        self.assertEqual((self.el("ctl-v-o", "disabled"), self.el("ctl-v-khoa", "hidden")), (False, True))

    def test_gui_va_chan_so_sai(self):
        self.live()
        self.c.eval('__reply = { ok: true, mm_s: 100 };')
        for sai in ("30", "105", "310", "NaN"):
            self.c.eval("ctlVGui(%s)" % sai)
            self.assertIn("Lỗi", self.el("ctl-v-note"), sai)
        self.assertEqual(self.j("__cmds()"), [])
        self.c.eval("ctlVGui(100)")
        self.assertEqual(self.j("__cmds()"), ["toc_do"])

    def body(self):
        return self.j("__posts.filter(p => p[0] === 'toc_do' || p[0] === 'gia_toc').map(p => { const b = Object.assign({}, p[1]); delete b.cid; return b; })")

    def test_qua_tran_thi_hoi_lai(self):
        self.live()
        self.c.eval("ctlVGui(300)")
        self.assertEqual(self.body(), [])
        self.assertIn("Phanh dài hơn: tính trên giấy 150 mm ở 300 mm/s, so với 67 mm ở 200", self.el("ctl-ask"))
        self.c.eval('__click("ctl-no"); __click("ctl-yes")')
        self.assertEqual(self.body(), [])
        self.c.eval('__reply = { ok: true, mm_s: 300, tran: 300, tran_luu: true }; ctlSetLock(true); ctlVGui(300); __click("ctl-yes")')      # web khoá vẫn đặt được
        self.assertEqual(self.body(), [{"mm_s": 300, "nang_tran": True}])
        self.assertEqual((self.el("ctl-v-note"), self.el("ctl-v-tran")), ("Đã đặt 300 mm/s", "Trần xe đang 300, trên 200: phanh dài hơn"))
        self.c.eval('ctlVGui(290)')                       # trần đã 300: không hỏi nữa
        self.assertEqual(len(self.body()), 2)
        self.live(dec="150")
        self.c.eval("ctlVGui(250)")
        self.assertIn("giảm tốc 300, xe đang dùng 150", self.el("ctl-ask"))
        self.live(ly="xe đang RUN")                       # đổi trạng thái trong lúc hỏi
        self.c.eval('__click("ctl-yes")')
        self.assertEqual(len(self.body()), 2)

    def test_ve_200_va_loi(self):
        self.live(tran=300, v="300")
        self.assertIn("Trần xe đang 300", self.el("ctl-v-tran"))
        self.c.eval('__reply = { ok: false, ma_loi: "TIMEOUT", info: "xe chưa đổi trần" }; __click("ctl-v-200")')
        self.assertEqual(self.body(), [{"ve_200": True}])
        self.assertEqual(self.el("ctl-v-note"), "Lỗi: xe chưa đổi trần")
        self.c.eval('__reply = { ok: true, mm_s: 200, tran: 200, tran_luu: true }; __click("ctl-v-200")')
        self.assertEqual((self.el("ctl-v-tran"), self.el("ctl-v")), ("Trần xe 200 mm/s, đặt cao hơn thì hỏi lại", "200"))

    def test_acc_dec(self):
        self.live()
        self.assertEqual([self.el(i) for i in ("ctl-acc", "ctl-acc-nhac", "ctl-dec", "ctl-dec-nhac")], ["chưa rõ", "Mặc định 300, xe lưu cả khi tắt nguồn", "300",
                          "Đúng mặc định 300, xe lưu cả khi tắt nguồn"])
        for sai in ("99", "601", "300.5", "NaN"):
            self.c.eval('gtGui("acc", %s)' % sai)
            self.assertIn("Lỗi", self.el("ctl-acc-note"), sai)
        self.assertEqual(self.body(), [])
        self.c.eval('__reply = { ok: true, so: 600, luu: true }; gtGui("acc", 600)')
        self.assertEqual((self.el("ctl-acc-note"), self.el("ctl-acc-nhac"), self.el("ctl-acc")),
                         ("Đã đặt 600", "Khác mặc định 300, xe lưu cả khi tắt nguồn", "600"))
        self.c.eval('__reply = { ok: false, ma_loi: "TIMEOUT", info: "khong thay" }; gtGui("dec", 100)')
        self.assertEqual((self.el("ctl-dec-note"), self.el("ctl-dec")), ("Lỗi: khong thay", "300"))
        self.c.eval('__reply = { ok: true, so: 300, luu: false }; __click("ctl-dec-md")')
        self.assertEqual(self.body(), [{"ten": "acc", "so": 600}, {"ten": "dec", "so": 100}, {"ten": "dec", "mac_dinh": True}])
        self.assertIn("KHÔNG lưu được", self.el("ctl-dec-note"))

    def test_ba_o_khoa_kem_ly_do(self):
        o = ("ctl-v-o", "ctl-v-dat", "ctl-v-200", "ctl-acc-o", "ctl-acc-dat", "ctl-acc-md", "ctl-dec-o", "ctl-dec-dat", "ctl-dec-md")
        self.live()
        self.assertEqual([self.el(i, "disabled") for i in o], [False] * 9)
        ds = [('ctlOnLive({ sta: { mode: "RUN", age_s: 0.1 }, ctl: ctlInfo })', "xe đang RUN"),
              ('ctlOnLive({ sta: { mode: "PAUSE", age_s: 0.1 }, ctl: ctlInfo })', "xe đang PAUSE"),
              ('ctlOnLive({ sta: { mode: "IDLE", age_s: 5 }, ctl: ctlInfo })', "mất liên kết ESP"),
              ('ctlLiveT = Date.now() - 4000; ctlRender()', "mất kết nối máy chủ"),
              ('window.quyenLai = quyenLai = function () { return false; }; ctlRender()', "chưa có quyền điều khiển")]
        ds[2:2] = [(None, ly) for ly in ("đang chờ ở mốc", "đang chờ Tự né")]
        for js, ly in ds:
            self.live(ly="" if js else ly)
            if js:
                self.c.eval(js)
            self.assertEqual([self.el(i, "disabled") for i in o], [True] * 9, ly)
            for i in ("ctl-v-note", "ctl-acc-note", "ctl-dec-note"):
                self.assertEqual(self.el(i), "Khoá: " + ly)
            self.c.eval('ctlVGui(100); gtGui("acc", 300); __click("ctl-v-200")')
            self.assertEqual(self.body(), [], ly)


if __name__ == "__main__":
    unittest.main()
