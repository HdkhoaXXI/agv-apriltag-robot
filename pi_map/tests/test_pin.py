# -*- coding: utf-8 -*-
"""Cảnh báo pin (pin.js): câu chữ, mức lấy từ cờ $STA của ESP, mất ESP; bố cục trên trang AGV Map thật (WebKit).

Đường dữ liệu trong test là đường thật: dòng khung -> esp_frames -> live_state -> pin.js. Không mở socket nào."""
import json
import os
import sys
import unittest

import esp_frames
import live_state
import test_js_dom as dom
import ui_trang

sys.path.append(os.path.join(os.path.dirname(dom.PI_MAP), "tools", "uitest"))
import bocuc                                                 # noqa: E402

try:
    from py_mini_racer import MiniRacer
except ImportError:
    MiniRacer = None

PIN_JS = os.path.join(os.path.dirname(dom.PI_MAP), "pi_nav", "tagview", "static", "pin.js")
YEU1, CAN1, YEU3, CAN3, INA = 1 << 4, 1 << 5, 1 << 12, 1 << 13, 1 << 7


def khung(*o):
    s = ",".join(str(x) for x in o)
    cs = 0
    for c in s.encode():
        cs ^= c
    return esp_frames.parse_line("$%s*%02X" % (s, cs))


@unittest.skipIf(MiniRacer is None, "khong co py_mini_racer – JS CHUA KIEM")
class TestCauChu(unittest.TestCase):
    def setUp(self):
        self.t = 100.0
        self.st = live_state.LiveState(clock=lambda: self.t)
        self.c = MiniRacer()
        with open(PIN_JS, encoding="utf-8") as fh:
            self.c.eval(fh.read())

    def esp(self, mv1, mv3, co):
        self.assertIsNotNone(khung("PWR", 1, mv1, "", "", mv3))
        self.st.apply(khung("PWR", 1, mv1, "", "", mv3))
        self.st.apply(khung("STA", 1, "PAUSE", 0, 0, "%X" % co, 0, 2))

    def doc(self):
        ds = json.loads(self.c.eval("JSON.stringify(pinDoc(%s))" % json.dumps(self.st.snapshot(0))))
        return " · ".join(p["chu"] for p in ds), [p["muc"] for p in ds]

    def kiem(self, mv1, mv3, co, chu, muc):
        self.esp(mv1, mv3, co)
        self.assertEqual(self.doc(), (chu, muc))

    def test_tung_muc_tung_pin(self):
        for a in ((3851, 11923, 0, "1S = 3851 mV · 3S = 11923 mV", ["thuong", "thuong"]),
                  (3390, 11923, YEU1, "1S yếu (3390 mV) · 3S = 11923 mV", ["yeu", "thuong"]),
                  (3851, 10403, YEU3, "1S = 3851 mV · 3S yếu (10403 mV)", ["thuong", "yeu"]),
                  (3390, 10403, YEU1 | YEU3, "1S yếu (3390 mV) · 3S yếu (10403 mV)", ["yeu", "yeu"]),
                  (3201, 11923, CAN1, "PIN 1S CẠN (3201 mV) · 3S = 11923 mV", ["can", "thuong"]),
                  (3851, 9103, CAN3, "1S = 3851 mV · PIN 3S CẠN (9103 mV)", ["thuong", "can"]),
                  (3390, 9103, YEU1 | CAN3, "1S yếu (3390 mV) · PIN 3S CẠN (9103 mV)", ["yeu", "can"]),
                  (3201, 9103, CAN1 | CAN3, "PIN 1S CẠN (3201 mV) · PIN 3S CẠN (9103 mV)", ["can", "can"])):
            self.kiem(*a)

    def test_vung_tre_theo_co_cua_esp(self):
        """3499 còn cờ -> vẫn yếu, 3500 hết cờ -> thường. Web không có ngưỡng: cờ đổi thì mức đổi dù số giống nhau."""
        self.kiem(3499, 11923, YEU1, "1S yếu (3499 mV) · 3S = 11923 mV", ["yeu", "thuong"])
        self.kiem(3500, 11923, 0, "1S = 3500 mV · 3S = 11923 mV", ["thuong", "thuong"])
        self.kiem(3499, 11923, 0, "1S = 3499 mV · 3S = 11923 mV", ["thuong", "thuong"])

    def test_co_khac_khong_phai_pin(self):
        self.kiem(3851, 11923, 0xFFFF & ~(YEU1 | CAN1 | YEU3 | CAN3), "1S = 3851 mV · 3S = 11923 mV", ["thuong", "thuong"])

    def test_mat_ina219_khong_phai_pin_can(self):
        self.kiem(3851, 11923, 0, "1S = 3851 mV · 3S = 11923 mV", ["thuong", "thuong"])
        self.kiem(3851, "", INA, "1S = 3851 mV · 3S = –", ["thuong", "mat"])
        self.kiem("", 11923, 0, "1S = – · 3S = 11923 mV", ["mat", "thuong"])       # số cũ của pin kia không nằm lại

    def test_mat_esp(self):
        mat = ("1S = – · 3S = –", ["mat", "mat"])
        self.assertEqual(self.doc(), mat)                                          # chưa có khung nào
        self.esp(3201, 9103, CAN1 | CAN3)
        self.t += 1.5
        self.assertEqual(self.doc(), mat)
        self.esp(3851, 11923, 0)
        for _ in range(6):                                                         # khung khác vẫn tới, $PWR thì không
            self.t += 1
            self.st.apply(khung("STA", 1, "PAUSE", 0, 0, 0, 0, 2))
        self.assertEqual(self.doc(), mat)
        self.assertEqual(json.loads(self.c.eval("JSON.stringify(pinDoc(null).map(p => p.chu))")), ["1S = –", "3S = –"])


# (tên, 1S, 3S, cờ, caution, khung cũ)
CANH = (("thuong", 3851, 11923, 0, None, 0.1), ("yeu", 3390, 11923, YEU1, None, 0.1), ("yeu3", 3851, 10403, YEU3, None, 0.1),
        ("yeu2", 3390, 10403, YEU1 | YEU3, None, 0.1), ("yeu2 caution", 3390, 10403, YEU1 | YEU3, [6, 4], 0.1),
        ("yeu_can", 3390, 9103, YEU1 | CAN3, None, 0.1), ("can", 3201, 9103, CAN1 | CAN3, None, 0.1),
        ("mat", 3201, 9103, CAN1 | CAN3, None, 9))
DAT = """(function (mv, mv3s, co, caution, tuoi) {
  if (liveSrc) { liveSrc.close(); liveSrc = null; } stopPoll();
  const d = JSON.parse(JSON.stringify(live));
  d.frame_age_s = tuoi; d.caution = caution; d.pause_why = 'BUMP';
  d.sta = Object.assign({}, d.sta, { mode: 'PAUSE', err_hex: co.toString(16), age_s: 0.1 });
  d.batt = { mv: mv, mv3s: mv3s, age_s: 0.3 };
  const mat = document.getElementById('live-lost'); onLive(d); mat.style.display = 'none';   // băng mất liên kết có từ trước
  return 'ok';
})(%s)"""
DO = """(function () {
  const g = i => document.getElementById(i), r = e => { const b = e.getBoundingClientRect();
    return [b.left, b.top, b.width, b.height].map(Math.round); };
  const bam = e => { const b = e.getBoundingClientRect();
    return document.elementFromPoint(b.left + b.width / 2, b.top + b.height / 2) === e; };
  const dai = g('pin-dai'), nut = [...document.querySelectorAll('#map-ctl button')];
  return JSON.stringify({ vt: { pause: r(g('noi-pause')), stop: r(g('noi-stop')), canvas: r(g('map-canvas')), dau: r(g('topbar')) },
    bam: bam(g('noi-pause')) && bam(g('noi-stop')), nut: nut.every(b => bam(b) || b.contains(document.elementFromPoint(
      b.getBoundingClientRect().left + 8, b.getBoundingClientRect().top + 8))),
    tren: g('top-pin').textContent, duoi: g('live-batt').textContent, lop: [...g('top-pin').children].map(s => s.className),
    mau: [...g('top-pin').children].map(s => getComputedStyle(s).backgroundColor),
    chu: [...g('top-pin').children].map(s => getComputedStyle(s).fontSize), pause: getComputedStyle(g('top-mode')).fontSize,
    dai: dai.hidden ? null : { r: r(dai), chu: dai.textContent, du: dai.scrollWidth <= dai.clientWidth },
    rong: innerWidth, hoat: [...document.querySelectorAll('.pin-hang span, #pin-dai')].every(e => getComputedStyle(e).animationName === 'none') });
})()"""


def buoc_kiem():
    b = [{"ten": "nap", "js": bocuc.doc_js() + "; setPanel('', false); 'ok'", "cho_ms": 800}]
    for gd in bocuc.GIAO_DIEN:
        b.append({"ten": "gd", "js": f"document.documentElement.setAttribute('data-theme', '{gd}'); draw(); 'ok'"})
        for ten, mv, mv3, co, caution, tuoi in CANH:
            b.append({"ten": "dat", "js": DAT % ", ".join(json.dumps(x) for x in (mv, mv3, co, caution, tuoi)), "cho_ms": 250})
            b.append({"ten": f"{gd} {ten}", "js": DO, "anh": bocuc.anh(f"pin_map_{gd}_{ten.replace(' ', '_')}")})
            b.append({"ten": f"loi {gd} {ten}", "js": "JSON.stringify(UiDo.kiem())"})
    return b


@unittest.skipUnless(bocuc.CO_WEBKIT, "khong co WebKit2GTK / broadwayd – BO CUC CHUA DUOC KIEM")
class TestBoCucPin(unittest.TestCase):
    KHUNG = [[360, 740], [620, 800], [900, 800], [1440, 900]]

    @classmethod
    def setUpClass(cls):
        with ui_trang.ung_dung() as app:
            cls.kq = bocuc.chay(app, buoc_kiem(), timeout=280, khung=cls.KHUNG)

    def moi(self):
        for rong, _ in self.KHUNG:
            for gd in bocuc.GIAO_DIEN:
                for c in CANH:
                    yield rong, gd, c[0], self.kq[rong, f"{gd} {c[0]}"]

    def test_khong_tran(self):
        loi = [f"{k}: {v}" for k, ds in self.kq.items() if k[1].startswith("loi ") for v in ds]
        self.assertEqual(loi, [])

    def test_khong_day_khong_che(self):
        for rong, gd, ten, d in self.moi():
            self.assertEqual(d["vt"], self.kq[rong, f"{gd} thuong"]["vt"], (rong, gd, ten))
            self.assertTrue(d["bam"] and d["nut"] and d["hoat"], (rong, gd, ten, d))

    def test_mau_co_dai_do(self):
        cam, do_ = "rgb(255, 179, 64)", "rgb(198, 40, 40)"
        for rong, gd, ten, d in self.moi():
            self.assertEqual(d["tren"], d["duoi"], (rong, gd, ten))
            for lop, mau, co in zip(d["lop"], d["mau"], d["chu"]):
                self.assertEqual(mau, {"pin-yeu": cam, "pin-can": do_}.get(lop, "rgba(0, 0, 0, 0)"), (rong, gd, ten, d))
                if lop == "pin-yeu" and "caution" not in ten:
                    self.assertEqual(co, d["pause"], (rong, gd, ten))
            self.assertEqual(d["dai"] is not None, ten in ("can", "yeu_can"), (rong, gd, ten))
            if d["dai"]:
                self.assertEqual((d["dai"]["r"][0], d["dai"]["r"][2], d["dai"]["du"]), (0, rong, True))
        d = self.kq[360, "light yeu_can"]
        self.assertEqual((d["tren"], d["dai"]["chu"]), ("1S yếu (3390 mV) · PIN 3S CẠN (9103 mV)", "PIN 3S CẠN (9103 mV)"))


if __name__ == "__main__":
    unittest.main()
