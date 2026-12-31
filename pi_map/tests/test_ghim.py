# -*- coding: utf-8 -*-
"""Cụm ghim đầu thẻ Điều khiển (static/ghim.js, .ctl-ghim): luôn thấy và bấm được Khoá, SCAN, POSE khi cuộn; không che ô đang chọn, PAUSE / STOP."""
import os
import sys
import unittest

import tests  # noqa: F401  (cô lập trạng thái máy thật)
import ui_trang

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "tools", "uitest"))
import bocuc  # noqa: E402

DO = """(() => {
  const cuon = document.querySelector('.drawer-inner'), g = $('ctl-ghim'), R = e => e.getBoundingClientRect();
  const bam = i => { const e = $(i), r = R(e); return [[.5, .5], [.15, .2], [.85, .8]].every(([a, b]) => { const t = document.elementFromPoint(r.left + r.width * a, r.top + r.height * b); return t === e || e.contains(t); }); };
  const cum = ten => ({ ten, cao: Math.round(R(g).height), dinh: Math.round(R(g).top - R(cuon).top), nut: ['ctl-stop', 'ctl-scan', 'ctl-pose'].map(bam),
    nutcao: Math.min(...['ctl-stop', 'ctl-scan', 'ctl-pose'].map(i => R($(i)).height)), hang: R($('ctl-stop')).top === R($('ctl-scan')).top,
    lenh: ['noi-pause', 'noi-stop'].map(bam), ho: [2, 6].map(y => { const t = document.elementFromPoint(R(cuon).left + 40, R(cuon).top + y); return g.contains(t); }), loi: UiDo.kiem('#drawer') });
  vttDong(); $('ctl-ghim').querySelector('details').open = false; document.activeElement.blur(); onLive(xtD);
  const ra = [];
  cuon.scrollTop = 0; ra.push(Object.assign(cum('dau'), { dinh: 0, ho: [true, true] }));
  for (const i of ['ctl-list', 'quet-lo-nhom', 'vtt']) { $(i).scrollIntoView({ block: 'start' }); ra.push(cum(i)); }
  cuon.scrollTop = 1e6; ra.push(cum('cuoi'));
  // Tab / "?" ngược lên: ô được chọn không khuất dưới cụm
  const khuat = [];
  for (const i of ['ctl-cho', 'ctl-v-o', 'ctl-acc-o', 'ctl-xt-o', 'ctl-xw-o', 'ctl-ne-cho']) { const e = $(i), tat = e.disabled; e.disabled = false; cuon.scrollTop = 1e6; e.focus(); if (R(e).top < R(g).bottom || document.activeElement !== e) khuat.push(i);
    const k = R(e).top - R(g).bottom; cuon.scrollTop += k + 20; e.blur(); e.focus(); if (R(e).top < R(g).bottom) khuat.push(i + ' cuon'); e.disabled = tat; }
  for (const n of document.querySelectorAll('.ctl-cot .hd-nut')) { n.scrollIntoView({ block: 'start' }); n.click(); const h = $('hd-' + n.dataset.hd); if (R(n).top < R(g).bottom - 1 || h.hidden) khuat.push(n.dataset.hd); n.click(); }
  return JSON.stringify({ ra, khuat, nen: getComputedStyle(g).backgroundColor, vien: getComputedStyle(g).borderBottomWidth });
})()"""
# mở POSE lúc đang cuộn ở dưới: từng cách đặt, phần mở ≤ 45 % thẻ, cuộn được bên trong tới "θ nhanh"
POSE = """(() => {
  const cuon = document.querySelector('.drawer-inner'), g = $('ctl-ghim'), mo = $('ctl-pose-mo'), R = e => e.getBoundingClientRect(), ra = [];
  ctlPoseWhy = () => ''; vttDong(); ctlRender(); cuon.scrollTop = 1e6; const gon = R(g).height, y = cuon.scrollTop;
  const xem = ten => { const t = document.elementFromPoint(R($('noi-stop')).left + 20, R($('noi-stop')).top + 15);
    ra.push([ten, R(mo).height <= cuon.clientHeight * .45 + 1, R(g).bottom <= R($('noi-stop')).top, $('noi-stop').contains(t), UiDo.kiem('#drawer')]); };
  $('ctl-pose').click(); xem('mo');
  vttCach = 'cam'; vttBuoc = 2; vttTkChu = 'ID2 2,49 m, ID11 2,39 m, ID12 2,61 m'; vttTLay = Date.now(); vttDien(-1005, -692, -157.4, 'camera tham khảo'); xem('x y');
  const c = $('ctl-pose-goc'); c.focus(); c.scrollIntoView({ block: 'nearest' }); const r = R(c), t = document.elementFromPoint(r.left + 5, r.top + r.height / 2);
  ra.push(['goc', c === t, r.bottom <= R(mo).bottom + 1, true, []]);
  window.__gon = gon;
  return JSON.stringify(ra); })()"""
DONG = """(() => { vttDong(); const r = $('ctl-ghim').getBoundingClientRect(); return JSON.stringify(Math.round(r.height - window.__gon)); })()"""
# chế độ quét: STOP / SCAN còn bấm được, POSE bị khoá; dòng báo lỗi thấy được khi cuộn ở dưới; nhắc dưới nút MỐC
KHAC = """(() => { const cuon = document.querySelector('.drawer-inner'), R = e => e.getBoundingClientRect(), khoa = i => !!$(i).closest('[inert]');
  const ra = {}; qKhoaUi(true); ra.quet = ['ctl-stop', 'ctl-scan', 'ctl-pose', 'ctl-cho', 'ctl-pick', 'quet-thoat'].map(khoa); ra.bang = !$('quet-che-do').hidden;
  qKhoaUi(false); ra.thoi = ['ctl-stop', 'ctl-scan', 'ctl-pose', 'ctl-cho', 'ctl-pick'].map(khoa);
  cuon.scrollTop = 1e6; ctlPickSet(true); const a = R($('ctl-moc-nhac')), b = R($('ctl-pick')); ra.moc = [$('ctl-moc-nhac').textContent, a.top - b.bottom < 16 && a.top >= b.bottom, a.height > 0];
  ctlPickSet(false); ra.moc.push($('ctl-moc-nhac').hidden);
  $('ctl-msg').textContent = 'Không quay: xe đang chạy'; return JSON.stringify(ra); })()"""
MSG = """(() => { const m = $('ctl-msg'), r = m.getBoundingClientRect(), t = document.elementFromPoint(r.left + 5, r.top + r.height / 2), l = $('noi-lenh').getBoundingClientRect();
  const ra = [m === t, r.bottom <= l.top, m.classList.contains('err')]; m.textContent = ''; return JSON.stringify(ra); })()"""
HOI = """(() => { const c = $('ctl-confirm'), n = [...c.querySelectorAll('button')].filter(e => e.offsetHeight), ok = n.map(e => { const r = e.getBoundingClientRect(); return e.contains(document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2)); });
  ctlConfirmClose(); return JSON.stringify([c.hidden, ok.length >= 2 && ok.every(Boolean)]); })()"""


@unittest.skipUnless(bocuc.CO_WEBKIT, "khong co WebKit2GTK - GIAO DIEN CHUA KIEM")
class TestGhim(unittest.TestCase):
    def do(self, khung):
        import test_bo_cuc_map as bc
        b = [{"ten": "nap", "js": bc.DO_JS, "cho_ms": 600}, {"ten": "xt", "js": bc.XT_DO, "cho_ms": 300}]
        for gd in bocuc.GIAO_DIEN:
            b += [{"ten": "gd", "js": f"document.documentElement.setAttribute('data-theme', '{gd}'); setPanel('ctl', false); 'ok'", "cho_ms": 400},
                  {"ten": gd, "js": DO}, {"ten": "dau", "js": "document.activeElement.blur(); document.querySelector('.drawer-inner').scrollTop = 0; 'ok'", "cho_ms": 200},
                  {"ten": "a1", "js": "'ok'", "anh": bocuc.anh("ghim_dau_" + gd)},
                  {"ten": "giua", "js": "$('ctl-list').scrollIntoView({ block: 'start' }); 'ok'", "cho_ms": 200}, {"ten": "a2", "js": "'ok'", "anh": bocuc.anh("ghim_giua_" + gd)},
                  {"ten": gd + " pose", "js": POSE, "cho_ms": 300}, {"ten": "a3", "js": "'ok'", "anh": bocuc.anh("ghim_pose_" + gd)},
                  {"ten": gd + " dong", "js": DONG}]
        b += [{"ten": "khac", "js": KHAC, "cho_ms": 200}, {"ten": "msg", "js": MSG, "anh": bocuc.anh("ghim_msg")},
              {"ten": "hoi0", "js": "document.querySelector('.drawer-inner').scrollTop = 1e6; onLive(xtD); $('ctl-xt-o').value = '90'; xtHoi(); 'ok'", "cho_ms": 400},
              {"ten": "hoi", "js": HOI, "cho_ms": 300},
              {"ten": "the khac", "js": "setPanel('show', false); JSON.stringify([$('ctl-ghim').offsetHeight, getComputedStyle(document.querySelector('.drawer-inner')).scrollPaddingTop])"}]
        with ui_trang.ung_dung() as app:
            kq = bocuc.chay(app, b, khung=khung)
        for rong, cao in khung:
            for gd in bocuc.GIAO_DIEN:
                d, o = kq[rong, gd], (rong, cao, gd)
                self.assertIsInstance(d, dict, (o, d))
                self.assertEqual(d["khuat"], [], o)
                self.assertRegex(d["nen"], r"^rgb\(", o)                         # nền đục
                self.assertNotEqual(d["vien"], "0px", o)
                for r in d["ra"]:
                    self.assertEqual((r["dinh"], r["nut"], r["hang"], r["lenh"], r["ho"], r["loi"]), (0, [True] * 3, True, [True] * 2, [True] * 2, []), (o, r))
                    self.assertGreaterEqual(r["nutcao"], 40, o)
                    self.assertLessEqual(r["cao"], 150 if rong > 900 else 134, (o, r["ten"]))
                if os.environ.get("UI_ANH"):
                    print(o, "cum cao", sorted({r["cao"] for r in d["ra"]}))
                for r in kq[rong, gd + " pose"]:
                    self.assertEqual(r[1:], [True, True, True, []], (o, r))
                self.assertEqual(kq[rong, gd + " dong"], 0, o)
            k = kq[rong, "khac"]
            self.assertEqual((k["quet"], k["bang"], k["thoi"]), ([False, False, True, True, True, False], True, [False] * 5), rong)
            self.assertEqual(k["moc"], ["Bấm ô sáng để thêm mốc", True, True, True], rong)
            self.assertEqual(kq[rong, "msg"], [True, True, True], rong)
            self.assertEqual(kq[rong, "hoi"], [True, True], rong)
            self.assertEqual(kq[rong, "the khac"][0], 0, rong)

    def test_360_va_1440(self):
        self.do([[360, 740], [1440, 900]])

    def test_430_va_man_thap(self):
        self.do([[430, 932], [1280, 600]])


if __name__ == "__main__":
    unittest.main()
