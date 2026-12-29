# -*- coding: utf-8 -*-
"""Nút chuyển nhanh AGV Map <-> AGV Live (static/chuyen_trang.js, dùng chung): địa chỉ theo tên máy đang mở, tên tab cố
định, không nạp lại tab đang mở, không gọi mạng. Kiểm trên HTML thật của CẢ HAI trang; pi_map/tests chạy lại đúng file này."""
import json
import os
import re
import unittest

try:
    from py_mini_racer import MiniRacer
except ImportError:
    MiniRacer = None

GOC = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TV = os.path.join(GOC, "pi_nav", "tagview")
# trang: (thư mục, tên, tên tab của mình, tên trang kia, tab trang kia, cổng trang kia, thẻ phiên bản, đường nạp JS)
TRANG = {"map": (os.path.join(GOC, "pi_map"), "AGV Map", "agv-map", "AGV Live", "agv-live", "8083", '<span id="top-ver"', "/static_chung/"),
         "live": (TV, "AGV Live", "agv-live", "AGV Map", "agv-map", "8082", "<small", "/static/")}


def doc(*p):
    with open(os.path.join(*p), encoding="utf-8") as f:
        return f.read()


def the_a(html):
    return re.search(r'<a id="chuyen-trang".*?</a>', html, re.S).group(0)


class TestHtml(unittest.TestCase):
    def test_vi_tri_va_thuoc_tinh(self):
        for k, (d, ten, minh, kia, tab, cong, ver, nap) in TRANG.items():
            html = doc(d, "templates", "index.html")
            dau = html[html.index("<header"):html.index("</header>")]
            a = the_a(html)
            self.assertRegex(dau, re.escape(ten) + r"</b>\s*" + re.escape(a) + r"\s*" + re.escape(ver), k)   # tên, nút, phiên bản
            tt = dict(re.findall(r'([\w-]+)="([^"]*)"', a.split(">")[0]))
            self.assertEqual((tt["target"], tt["data-toi"], tt["data-cong"], tt["aria-label"]), (tab, minh, cong, kia), k)
            self.assertIn(f"<span>{kia}</span>", a)
            self.assertIn("<svg", a)
            self.assertTrue(tt["title"])
            self.assertNotIn("rel=", a)                          # noopener làm trình duyệt luôn mở tab mới
            self.assertIn(f'<script src="{nap}chuyen_trang.js">', html)

    def test_khong_ip_khong_goi_mang(self):
        js = doc(TV, "static", "chuyen_trang.js")
        self.assertNotRegex(js, r"\d+\.\d+\.\d+\.\d+|fetch|XMLHttpRequest|sendBeacon|EventSource|POST|/api/")


@unittest.skipIf(MiniRacer is None, "khong co py_mini_racer – JS CHUA KIEM")
class TestJs(unittest.TestCase):
    def nap(self, k, may="192.168.1.9", tab="null"):
        """`tab`: tab trang kia lúc bấm – 'null' bị chặn, 'moi' = trắng, 'san' = đang mở (khác cổng, đọc địa chỉ thì ném lỗi)."""
        a = the_a(doc(TRANG[k][0], "templates", "index.html"))
        tt = dict(re.findall(r'([\w-]+)="([^"]*)"', a.split(">")[0]))
        c = MiniRacer()
        c.eval("""var nghe, mo = [], ghi = [], chan = 0, focus = 0, a = { target: %s, dataset: { toi: %s, cong: %s }, addEventListener: function (t, f) { nghe = f; } };
          var location = { protocol: "http:", hostname: %s }, document = { getElementById: function () { return a; } };
          var vt = {}; Object.defineProperty(vt, "href", { get: function () { if ("%s" === "san") throw new Error("khac nguon"); return "about:blank"; },
            set: function (v) { ghi.push(v); } });
          var window = { name: "", open: function (u, t) { mo.push([u, t]); return "%s" === "null" ? null : { location: vt, focus: function () { focus++; } }; } };
          function bam(o) { nghe(Object.assign({ button: 0, preventDefault: function () { chan++; } }, o)); }"""
               % (json.dumps(tt["target"]), json.dumps(tt["data-toi"]), json.dumps(tt["data-cong"]), json.dumps(may), tab, tab))
        c.eval(doc(TV, "static", "chuyen_trang.js"))
        return c

    @staticmethod
    def j(c, e):
        return json.loads(c.eval("JSON.stringify(%s)" % e))

    def test_dia_chi_theo_ten_may_va_ten_tab(self):
        for k, v in TRANG.items():
            for may in ("192.168.1.9", "100.101.102.103", "10.42.0.1", "raspi.local", "localhost", "[fd7a::1]"):
                c = self.nap(k, may)
                self.assertEqual(self.j(c, "[a.href, window.name]"), [f"http://{may}:{v[5]}/", v[2]])

    def test_tab_moi_thi_mo_trang(self):
        c = self.nap("map", tab="moi")
        c.eval("bam({})")
        self.assertEqual(self.j(c, "[mo, ghi, chan, focus]"), [[["", "agv-live"]], ["http://192.168.1.9:8083/"], 1, 1])

    def test_tab_dang_mo_chi_dua_ra_truoc_khong_nap_lai(self):
        for k in TRANG:
            c = self.nap(k, tab="san")
            c.eval("bam({}); bam({}); bam({})")
            self.assertEqual(self.j(c, "[mo, ghi, chan, focus]"), [[["", TRANG[k][4]]] * 3, [], 3, 3])

    def test_bi_chan_hoac_mo_kieu_khac_thi_de_the_a_lo(self):
        c = self.nap("live")
        c.eval("bam({})")
        self.assertEqual(self.j(c, "[ghi, chan]"), [[], 0])
        c = self.nap("live", tab="moi")
        c.eval("bam({ ctrlKey: true }); bam({ button: 1 }); bam({ shiftKey: true }); bam({ metaKey: true })")
        self.assertEqual(self.j(c, "[mo, ghi, chan]"), [[], [], 0])


# chạy trong trang thật (WebKit); hai test bố cục dùng chung: pi_nav/tests/test_bo_cuc_tag.py, pi_map/tests/test_bo_cuc_map.py
DO_NUT = """(function () {
  const a = document.getElementById('chuyen-trang'), h = a.closest('header'), r = a.getBoundingClientRect(), k = h.getBoundingClientRect();
  const con = [...h.children].filter(e => e.getClientRects().length).map(e => e.getBoundingClientRect());
  const ten = a.previousElementSibling, m = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
  return JSON.stringify({ cao: Math.round(r.height), rong44: r.width >= 44, chu: a.querySelector('span').getClientRects().length > 0,
    trong: r.top >= k.top && r.bottom <= k.bottom, vua: con.every(x => x.left >= -.5 && x.right <= innerWidth + .5),
    // đè = giao nhau cả ngang lẫn dọc (màn hẹp: hàng pin nằm dưới)
    de: con.some((x, n) => con.some((q, m) => m < n && x.left < q.right - .5 && q.left < x.right - .5 && x.top < q.bottom - .5 && q.top < x.bottom - .5)), ten: ten.scrollWidth <= ten.clientWidth + 1 && ten.getClientRects().length > 0,
    bam: a.contains(m), nhan: a.getAttribute('aria-label'), tab: [window.name, a.target], loi: UiDo.kiem('header'),
    href: a.href === location.protocol + '//' + location.hostname + ':' + a.dataset.cong + '/' });
})()"""


def muon(rong, minh, tab, nhan):
    return {"cao": 44 if rong == 360 else 24, "rong44": True, "chu": rong != 360, "trong": True, "vua": True, "de": False, "ten": True,
            "bam": True, "nhan": nhan, "tab": [minh, tab], "loi": [], "href": True}


if __name__ == "__main__":
    unittest.main()
