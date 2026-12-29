# -*- coding: utf-8 -*-
"""Cảnh báo pin trên AGV Live: /api/pin chỉ chép từ AGV Map; bố cục trên trang thật (WebKit), camera giả lập."""
import json
import os
import shutil
import tempfile
import unittest

from tests.test_bo_cuc_tag import HAVE_ARUCO, bocuc, ung_dung
from tests.test_tu_chinh import nap_app

YEU1, YEU3, CAN1, CAN3 = 1 << 4, 1 << 12, 1 << 5, 1 << 13


class TestApiPin(unittest.TestCase):
    def test_chep_tu_agv_map_va_mat_agv_map(self):
        tv = nap_app()
        d = tempfile.mkdtemp(prefix="pin_")
        self.addCleanup(shutil.rmtree, d, True)
        self.addCleanup(setattr, tv.S, "live_url", tv.S.live_url)
        tv.S.live_url = os.path.join(d, "live.json")
        cli, truoc = tv.app.test_client(), tv.S.last_req
        self.assertEqual(cli.get("/api/pin").get_json(), {"live": None})
        gui = {"frame_age_s": 0.1, "sta": {"err_hex": "10", "age_s": 0.1}, "batt": {"mv": 3390, "age_s": 0.4}}
        with open(tv.S.live_url, "w", encoding="utf-8") as fh:
            json.dump(dict(gui, pose={"x_mm": 1}, quyen={"cid": "x"}), fh)
        self.assertEqual(cli.get("/api/pin").get_json(), {"live": gui})
        self.assertEqual(tv.S.last_req, truoc)                          # hỏi pin không đánh thức xử lý ảnh
        self.assertEqual(cli.post("/api/pin").status_code, 405)


CANH = (("thuong", 3851, 11923, 0, 0.1), ("yeu", 3390, 11923, YEU1, 0.1), ("yeu2", 3390, 10403, YEU1 | YEU3, 0.1),
        ("yeu_can", 3390, 9103, YEU1 | CAN3, 0.1), ("can", 3201, 9103, CAN1 | CAN3, 0.1), ("mat", 3201, 9103, CAN1 | CAN3, 9))
GIA = """(function () { const goc = window.fetch; window.__pin = null;
  window.fetch = (u, o) => String(u).indexOf('/api/pin') < 0 ? goc(u, o)
    : Promise.resolve(new Response(JSON.stringify({ live: window.__pin }))); })(); 'ok'"""
DAT = """(function (mv, mv3s, co, tuoi) {
  window.__pin = { frame_age_s: tuoi, sta: { err_hex: co.toString(16), age_s: 0.1 }, batt: { mv: mv, mv3s: mv3s, age_s: 0.3 } };
  document.dispatchEvent(new Event('visibilitychange')); return 'ok'; })(%s)"""
DO = """(function () {
  const g = i => document.getElementById(i), dai = g('pin-dai'), b = dai.getBoundingClientRect();
  const r = e => { const q = e.getBoundingClientRect(); return [q.left, q.top, q.width, q.height].map(Math.round); };
  return JSON.stringify({ chu: g('top-pin').textContent, lop: [...g('top-pin').children].map(s => s.className),
    dau: r(document.querySelector('header')).concat(r(g('khu-tabs')), r(g('btn-theme'))),
    dai: dai.hidden ? null : [Math.round(b.left), Math.round(b.width), dai.textContent, dai.scrollWidth <= dai.clientWidth],
    cuon: innerWidth > 900 ? document.documentElement.scrollHeight - innerHeight : 0 });
})()"""


def buoc():
    b = [{"ten": "nap", "js": bocuc.doc_js(), "cho_ms": 1200}, {"ten": "gia", "js": GIA}]
    for gd in bocuc.GIAO_DIEN:
        dat = "removeAttribute('data-theme')" if gd == "dark" else "setAttribute('data-theme', 'light')"
        b.append({"ten": "gd", "js": f"document.documentElement.{dat}; 'ok'"})
        for ten, *so in CANH:
            b.append({"ten": "dat", "js": DAT % ", ".join(map(str, so)), "cho_ms": 300})
            b.append({"ten": f"{gd} {ten}", "js": DO, "anh": bocuc.anh(f"pin_live_{gd}_{ten}")})
            b.append({"ten": f"loi {gd} {ten}", "js": "JSON.stringify(UiDo.kiem())"})
    return b


@unittest.skipUnless(bocuc.CO_WEBKIT and HAVE_ARUCO, "khong co WebKit2GTK / broadwayd – BO CUC CHUA DUOC KIEM")
class TestBoCucPinLive(unittest.TestCase):
    KHUNG = [[360, 740], [620, 800], [900, 800], [1440, 900]]
    CHU = {"thuong": "1S = 3851 mV · 3S = 11923 mV", "yeu": "1S yếu (3390 mV) · 3S = 11923 mV",
           "yeu2": "1S yếu (3390 mV) · 3S yếu (10403 mV)", "yeu_can": "1S yếu (3390 mV) · PIN 3S CẠN (9103 mV)",
           "can": "PIN 1S CẠN (3201 mV) · PIN 3S CẠN (9103 mV)", "mat": "1S = – · 3S = –"}

    @classmethod
    def setUpClass(cls):
        with ung_dung() as app:
            cls.kq = bocuc.chay(app, buoc(), khung=cls.KHUNG)

    def test_moi_muc(self):
        self.assertEqual([f"{k}: {v}" for k, ds in self.kq.items() if k[1].startswith("loi ") for v in ds], [])
        for rong, _ in self.KHUNG:
            for gd in bocuc.GIAO_DIEN:
                for ten, *_so in CANH:
                    d = self.kq[rong, f"{gd} {ten}"]
                    self.assertEqual(d["chu"], self.CHU[ten], (rong, gd))
                    self.assertEqual(d["dau"], self.kq[rong, f"{gd} thuong"]["dau"], (rong, gd, ten))     # nút, thẻ không xê dịch
                    self.assertEqual(d["dai"] is not None, ten in ("can", "yeu_can"), (rong, gd, ten))
                    if d["dai"]:
                        self.assertEqual((d["dai"][0], d["dai"][3]), (0, True))
                        self.assertGreaterEqual(d["dai"][1], rong - 20)                      # trừ thanh cuộn của trang
                    self.assertLessEqual(d["cuon"], 0, (rong, gd, ten))


if __name__ == "__main__":
    unittest.main()
