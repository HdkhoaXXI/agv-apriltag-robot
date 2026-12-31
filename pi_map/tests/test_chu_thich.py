# -*- coding: utf-8 -*-
"""Nút "?" của thẻ Điều khiển: 13 ô / nút có chú thích ngắn, mỗi lúc mở một cái, không tràn (static/chu_thich.js)."""
import json
import os
import re
import sys
import unittest

import tests  # noqa: F401  (cô lập trạng thái máy thật)
import test_js_dom as dom
import ui_trang

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "tools", "uitest"))
import bocuc  # noqa: E402

# mã chú thích -> id của ô / nút nó giải thích
O = {"pose": "ctl-pose", "cho": "ctl-cho", "quet": "ctl-quet", "ne": "ctl-ne", "v": "ctl-v-o", "acc": "ctl-acc-o", "dec": "ctl-dec-o",
     "goc": "ctl-xt-o", "xw": "ctl-xw-o", "xt": "ctl-xt-nut", "giu": "giu-L", "moc": "ctl-pick", "loop": "ctl-loop"}
CAM = r"/api/|\bNAK\b|\b4\d\d\b|GOTO|\bTURN\b|config|\$|\d+\.\d+\.\d+|\d+/\d+/\d+|\w_\w|firmware"


def tu(html):
    return re.sub(r"<[^>]+>", " ", html).split()


class TestChu(unittest.TestCase):
    def test_du_13_ngan_dung_mau(self):
        hop = dict(re.findall(r'<div class="hd" id="hd-(\w+)" hidden>(.*?)</div>', dom.HTML, re.S))
        self.assertEqual(set(hop), set(O))
        self.assertEqual(sorted(re.findall(r'class="hd-nut" data-hd="(\w+)"', dom.HTML)), sorted(O))
        for k, h in hop.items():
            self.assertLess(len(tu(h)), 45, k)
            self.assertEqual(re.findall(r"<p><b>(.*?):</b>", h), ["Là gì", "Nên đặt", "Lưu ý"], k)
            self.assertNotRegex(" ".join(tu(h)), CAM, k)

    def test_muc_chung_va_an_toan(self):
        muc = re.findall(r'<details class="hoi">.*?</summary>(.*?)</details>', dom.HTML, re.S)
        self.assertEqual(len(muc), 7)
        chung = next(m for m in muc if "Quyền điều khiển" in m)
        self.assertLessEqual(len(tu(chung)), 120)
        chu = " ".join(tu(chung))
        for cau in ("STOP trên web không phải dừng khẩn cấp", "Dừng khẩn cấp là công tắc pin", "mất nhịp sống quá 3 giây", "tự PAUSE"):
            self.assertIn(cau, chu)
        for m in muc:
            self.assertNotRegex(" ".join(tu(m)), CAM)
            self.assertLessEqual(len(tu(m)), 150)
        for so, cau in (("goc", "số dương để quay ngược chiều"), ("xt", "200 mm"), ("xt", "ToF KHÔNG dừng xe khi quay"), ("dec", "ngắt động cơ ngay")):
            self.assertIn(cau, " ".join(tu(re.search(rf'id="hd-{so}" hidden>(.*?)</div>', dom.HTML, re.S).group(1))))


BAM = """(() => { const O = %s, ra = {}; setPanel('ctl', false); const mo = () => [...document.querySelectorAll('.hd')].filter(e => e.offsetHeight).map(e => e.id);
  document.querySelectorAll('.panel[data-panel="ctl"] .group, .ctl-cot').forEach(e => { e.inert = false; });
  for (const k in O) {
    const n = document.querySelector('.hd-nut[data-hd="' + k + '"]'); n.scrollIntoView({ block: 'center' });
    const q = n.getBoundingClientRect(), x = q.left + q.width / 2, y = q.top + q.height / 2;
    const trung = [[0, 0], [-10, 0], [8, 0], [0, -11], [0, 11]].every(([a, b]) => document.elementFromPoint(x + a, y + b) === n);     // đầu ngón tay
    n.click();
    const h = $('hd-' + k), r = h.getBoundingClientRect(), o = $(O[k]).getBoundingClientRect(), hang = Math.max(o.bottom, n.getBoundingClientRect().bottom);
    ra[k] = [mo(), n.getAttribute('aria-expanded'), trung, r.top >= hang - 1 && r.top - hang < (k === 'moc' || k === 'loop' ? 44 : k === 'quet' || k === 'ne' ? 70 : 20), UiDo.kiem('#drawer')]; }
  document.querySelector('.hd-nut[data-hd="loop"]').click(); ra.dong = mo();
  return JSON.stringify(ra); })()"""


@unittest.skipUnless(bocuc.CO_WEBKIT, "khong co WebKit2GTK - GIAO DIEN CHUA KIEM")
class TestTrang(unittest.TestCase):
    def test_bam_mo_dong_khong_tran(self):
        b = [{"ten": "nap", "js": bocuc.doc_js(), "cho_ms": 800}]
        for gd in bocuc.GIAO_DIEN:
            b += [{"ten": "gd", "js": f"document.documentElement.setAttribute('data-theme', '{gd}'); setPanel('ctl', false); 'ok'", "cho_ms": 400},
                  {"ten": gd, "js": BAM % json.dumps(O)},
                  {"ten": "mo v", "js": "document.querySelector('.hd-nut[data-hd=v]').click(); $('ctl-v-o').scrollIntoView({ block: 'center' }); 'ok'", "cho_ms": 200},
                  {"ten": "anh", "js": "'ok'", "anh": bocuc.anh("chu_thich_v_" + gd)},
                  {"ten": "mo loop", "js": "document.querySelector('.hd-nut[data-hd=loop]').click(); $('ctl-loop').scrollIntoView({ block: 'center' }); 'ok'", "cho_ms": 200},
                  {"ten": "anh2", "js": "document.querySelector('.hd-nut[data-hd=loop]').click(); 'ok'", "anh": bocuc.anh("chu_thich_loop_" + gd)}]
        with ui_trang.ung_dung() as app:
            kq = bocuc.chay(app, b, khung=[[360, 740], [430, 932], [1440, 900]])
        for rong in (360, 430, 1440):
            for gd in bocuc.GIAO_DIEN:
                d = kq[rong, gd]
                self.assertIsInstance(d, dict, d)
                self.assertEqual(d.pop("dong"), [])
                for k, v in d.items():
                    self.assertEqual(v, [["hd-" + k], "true", True, True, []], (rong, gd, k))


if __name__ == "__main__":
    unittest.main()
