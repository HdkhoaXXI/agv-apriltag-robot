# -*- coding: utf-8 -*-
"""Chuẩn UI (docs/UI_GUIDE.md) đo trên trang THẬT dựng bằng WebKit: 360 / 1440 px, sáng / tối.

Bỏ qua nếu máy không có WebKit2GTK + broadwayd (khi đó giao diện CHƯA được kiểm)."""
import json
import os
import sys
import time
import unittest

import test_js_dom as dom                                    # PANELS, đường dẫn
import ui_trang
import quyen_lai

sys.path.append(os.path.join(os.path.dirname(dom.PI_MAP), "tools", "uitest"))
import bocuc                                                 # noqa: E402

# Đo bố cục CUỐI CÙNG: tắt hiệu ứng trượt, nếu không máy bận thì đo trúng lúc ngăn còn đang mở dở.
DO_JS = bocuc.doc_js() + """
;(function () { const s = document.createElement('style'); s.textContent = '* { transition: none !important; }';
  document.head.appendChild(s); })(); 'ok'"""


HOP = """(function () {
  setPanel('', false);
  phBao('Chưa có map nào trùng mã abcd1234 – Xuất cấu hình phòng để tạo', 'canh');
  const ten = 'Phòng thử mặc định (bản sao 12) rất dài · 12 tag · 2026-12-14 10:26';
  hoiMo([['Map: ' + ten, 'dam'], ['Xe: phòng phong_thu_mac_dinh_sao_12', ''], ['Xe đang ở đúng phòng này?', ''],
         ['apriltag.yaml: 7 tag, khác map', 'canh']], [[ten, 1], ['Đúng, chạy', 2], ['Huỷ', 3]], 'thu', true);
  return 'ok';
})()"""


# hướng dẫn nạp firmware: khối dưới nút (mở) rồi hộp thoại sau khi xuất, tên phòng dài nhất
NAP = """(function () {
  setPanel('map', false);
  fetch('/api/phong/xuat', { method: 'POST', headers: {'Content-Type': 'application/json'},
                             body: JSON.stringify({ ten: 'phong_thu_mac_dinh_saoo' }) })
    .then(r => r.json()).then(j => { window.__hd = j.huong_dan; tkNapHien(window.__hd, '', true);
                                     document.getElementById('tk-nap').scrollIntoView(); });
  return 'ok';
})()"""
NAP_HOP = """(function () {
  setPanel('', false);
  hoiMo('', [['Đã hiểu', 1]], 'thu', true, tkNapKhoi(window.__hd));
  return 'ok';
})()"""


# Hộp kết quả khảo sát (C2 sau TAGOK): bảng 14 cột `white-space: nowrap` – trước 20/12/2026 nó TRÀN NGANG ra
# ngoài hộp ở màn 360 px vì `data-cuon-ngang` không có luật CSS nào (nay ở `ui_chung.css`).
QUET_KQ = """(function () {
  setPanel('', false);
  const cot = ['id', 'n', 'known', 'doi', 'x_mm', 'y_mm', 'z_mm', 'yaw_deg', 'mad_x_mm', 'mad_y_mm', 'mad_z_mm',
               'mad_yaw_deg', 'so_diem', 'tuong'];
  const hang = [cot.map((c, k) => (k ? -1234.567 : 11)), cot.map((c, k) => (k ? 2345.678 : 10))];
  hoiMo([['Kết quả khảo sát', 'dam']], [['Đã hiểu', 1]], 'thu', true, qBang(cot, hang));
  return 'ok';
})()"""


def buoc_kiem():
    b = [{"ten": "nap", "js": DO_JS}, {"ten": "pv gia", "js": ui_trang.QUET_PV_GIA}]
    for gd in bocuc.GIAO_DIEN:
        b.append({"ten": "gd", "js": f"document.documentElement.setAttribute('data-theme', '{gd}'); draw(); 'ok'"})
        for p in dom.PANELS:
            b.append({"ten": "mo", "js": ui_trang.MO_THE % json.dumps(p), "cho_ms": 250})
            b.append({"ten": f"{gd} {p}", "js": "JSON.stringify(UiDo.kiem('#drawer').concat(UiDo.kiem()))",
                      "anh": bocuc.anh(f"map_{gd}_{p}")})
            b.append({"ten": f"{gd} {p} tip", "js": "JSON.stringify(UiDo.tip())"})
        # hộp hỏi + dòng thông báo phòng (phong.js), chữ và tên dài nhất
        b.append({"ten": "hop", "js": HOP, "cho_ms": 250})
        b.append({"ten": f"{gd} hop", "js": "JSON.stringify(UiDo.kiem())", "anh": bocuc.anh(f"map_{gd}_hop")})
        b.append({"ten": "dong hop", "js": "hoiHuy('thu'); phBao(''); 'ok'"})
        b.append({"ten": "nap khoi", "js": NAP, "cho_ms": 1500})
        b.append({"ten": f"{gd} nap-khoi", "js": "JSON.stringify(window.__hd ? UiDo.kiem('#drawer') : ['chua co'])",
                  "anh": bocuc.anh(f"map_{gd}_nap_khoi")})
        b.append({"ten": "nap hop", "js": NAP_HOP, "cho_ms": 250})
        b.append({"ten": f"{gd} nap-hop", "js": "JSON.stringify(UiDo.kiem())", "anh": bocuc.anh(f"map_{gd}_nap_hop")})
        b.append({"ten": "dong nap", "js": "hoiHuy('thu'); document.getElementById('tk-nap').hidden = true; 'ok'"})
    # xô lệch: vị trí điều khiển không đổi khi dữ liệu đổi từ ngắn sang dài nhất
    for p in ("ctl", "show"):
        if p not in dom.PANELS:
            continue
        # trạng thái thường (KHÔNG bung phần ẩn) rồi đổ dữ liệu dài nhất
        b.append({"ten": "nap lai", "js": f"location.reload(); 'ok'", "cho_ms": 3000})
        b.append({"ten": "nap", "js": DO_JS})
        b.append({"ten": "mo", "js": f"setPanel('{p}', false); 'ok'", "cho_ms": 400})
        b.append({"ten": f"vt1 {p}", "js": "if (liveSrc) { liveSrc.close(); liveSrc = null; } stopPoll();"
                                          " JSON.stringify(UiDo.vi_tri('#drawer'))"})
        b.append({"ten": "dai", "js": ui_trang.DAI, "cho_ms": 400})
        b.append({"ten": f"vt2 {p}", "js": "JSON.stringify(UiDo.vi_tri('#drawer'))"})
        b.append({"ten": f"dai {p}", "js": "JSON.stringify(UiDo.kiem('#drawer'))"})
    # hộp kết quả khảo sát (C2): đo CUỐI CÙNG, sau khi nạp lại trang, để không xê dịch nhịp các bước trên
    b.append({"ten": "nap lai", "js": "location.reload(); 'ok'", "cho_ms": 3000})
    b.append({"ten": "nap", "js": DO_JS})
    for gd in bocuc.GIAO_DIEN:
        b.append({"ten": "gd", "js": f"document.documentElement.setAttribute('data-theme', '{gd}'); draw(); 'ok'"})
        b.append({"ten": "quet kq", "js": QUET_KQ, "cho_ms": 400})
        b.append({"ten": f"{gd} quet-kq", "js": "JSON.stringify(UiDo.kiem())",
                  "anh": bocuc.anh(f"map_{gd}_quet_kq")})
        b.append({"ten": "dong quet kq", "js": "hoiHuy('thu'); 'ok'", "cho_ms": 400})
    return b


@unittest.skipUnless(bocuc.CO_WEBKIT, "khong co WebKit2GTK / broadwayd – BO CUC CHUA DUOC KIEM")
class TestBoCucAgvMap(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with ui_trang.ung_dung() as app:
            cls.kq = bocuc.chay(app, buoc_kiem(), timeout=280)

    def test_khong_vi_pham(self):
        loi = {}
        for (rong, ten), kq in self.kq.items():
            if ten.startswith(("light", "dark", "dai ")):
                self.assertIsInstance(kq, list, (rong, ten, kq))
                for v in kq:
                    loi.setdefault(v, []).append(f"{rong} {ten}")
        self.assertEqual([f"{v}  [{ds[0]}, +{len(ds) - 1}]" for v, ds in loi.items()], [])

    def test_khong_xo_lech(self):
        lech = []
        for (rong, ten), a in self.kq.items():
            if not ten.startswith("vt1 "):
                continue
            b = self.kq[rong, "vt2 " + ten[4:]]
            lech += [f"{rong} {ten[4:]} {k}: {a[k]} -> {b[k]}" for k in a
                     if k in b and any(abs(x - y) > 1 for x, y in zip(a[k], b[k]))]
        self.assertEqual(lech, [])


# 15 mốc, đủ trạng thái (đã tới / đang tới / chưa tới / ngoài khung / có cảnh báo) rồi đo từng dòng
DS15 = """(function (chay) {
  if (liveSrc) { liveSrc.close(); liveSrc = null; }
  stopPoll(); setPanel('ctl', false);
  const diem = [];
  for (let k = 0; k < 15; k++) diem.push({ i: k === 12 ? 10 : 1 + k % 9, j: 1 + k % 6, xoay: k % 2 ? -180 : 0 });
  const d = JSON.parse(JSON.stringify(live));
  d.ctl.ds = { diem: diem, ver: 1000 + chay };
  d.ctl.lo_trinh = { id: 50 + chay, diem: diem, da_toi: 6, chay: !!chay, tam_dung: false, xong: false, ly_do: 'x',
                     vong: 1, so_vong: 1, ngay: false, xoay: null, nghi: false };
  onLive(d);
  const ul = document.getElementById('ctl-list');
  const giua = e => { const r = e.getBoundingClientRect(); return r.top + r.height / 2; };
  return JSON.stringify([...ul.children].map(li => {
    const o = [...li.children].slice(innerWidth <= 480 ? 1 : 0, 4), r = li.getBoundingClientRect();
    return { cao: Math.round(r.height), tt: li.children[5].textContent,
             lech: Math.round(Math.max(...o.map(giua)) - Math.min(...o.map(giua))),
             tran: Math.round(Math.max(...o.map(e => e.getBoundingClientRect().right)) - r.right),
             ten: Math.round(li.children[0].getBoundingClientRect().width) };
  }));
})(CHAY_)"""


@unittest.skipUnless(bocuc.CO_WEBKIT, "khong co WebKit2GTK / broadwayd – BO CUC CHUA DUOC KIEM")
class TestDanhSachMoc(unittest.TestCase):
    def test_15_moc_moi_dong_mot_hang_cao_bang_nhau(self):
        with ui_trang.ung_dung() as app:
            kq = bocuc.chay(app, [{"ten": f"c{c}", "js": DS15.replace("CHAY_", str(c)), "cho_ms": 300} for c in (1, 0)])
        for khoa, dong in kq.items():
            self.assertEqual(len(dong), 15, (khoa, dong))
            self.assertEqual(len({d["cao"] for d in dong}), 1, (khoa, dong))
            self.assertEqual([d for d in dong if d["lech"] > 2 or d["tran"] > 1 or d["ten"] < 24], [], khoa)
            co = {d["tt"] for d in dong}
            self.assertTrue({"đã tới", ""} <= co, (khoa, co))
            self.assertEqual("đang tới" in co, khoa[1] == "c1", (khoa, co))


# nút "Xoay" (28/12/2026): thấy đủ chữ, bấm được bằng ngón tay, không đè ô góc / "Đi ngay"; lý do khoá là chữ hiện sẵn
NUT_XOAY = """(function (goc) {
  if (liveSrc) { liveSrc.close(); liveSrc = null; }
  stopPoll(); setPanel('ctl', false);
  ctlPlanPoll = () => {};
  window.quyenLai = () => true;
  const d = JSON.parse(JSON.stringify(live));
  d.sta = Object.assign(d.sta || {}, { mode: 'IDLE', age_s: 0.1 });
  d.ctl.lo_trinh = null; d.ctl.khoa = false; d.ctl.theo_doi = false;
  d.ctl.bat = d.ctl.duoc_phep = true;
  if (d.ctl.map_dung) d.ctl.map_dung.file = mapFile;
  if (d.ctl.phong) d.ctl.phong.chi_mo_phong = '';
  d.ctl.ds = { diem: [{ i: 5, j: 4, xoay: -180 }, { i: 5, j: 5 }, { i: 9, j: 6, xoay: 90 }], ver: Date.now() };
  onLive(d);
  document.getElementById('ctl-list').scrollIntoView();
  const ra = [...document.querySelectorAll('#ctl-list li')].map(li => {
    const [ten, cum, di] = li.children, nut = cum.children[0], o = cum.children[1], c = li.querySelector('.ctl-canh');
    const a = nut.getBoundingClientRect(), b = o.getBoundingClientRect(), g = di.getBoundingClientRect(), t = ten.getBoundingClientRect();
    const tren = document.elementFromPoint(a.left + a.width / 2, a.top + a.height / 2);
    return { chu: nut.textContent, khoa: nut.disabled, cat: nut.scrollWidth > nut.clientWidth + 1, trung: tren === nut || nut.contains(tren),
             de: a.right > b.left + 1 || b.right > g.left + 1 || (t.right > a.left + 1 && t.bottom > a.top + 1), rong: Math.round(a.width), cao: Math.round(a.height),
             ten: Math.round(t.width), ten_cat: ten.scrollWidth > ten.clientWidth + 1, ly: c.textContent, ly_cat: c.scrollWidth > c.clientWidth + 1 };
  });
  return JSON.stringify({ ra, chung: document.getElementById('ctl-xoay-ly').textContent, loi: UiDo.kiem('#drawer') });
})()"""


@unittest.skipUnless(bocuc.CO_WEBKIT, "khong co WebKit2GTK / broadwayd – BO CUC CHUA DUOC KIEM")
class TestNutXoay(unittest.TestCase):
    def test_nut_va_ly_do_360_den_1280(self):
        buoc = [{"ten": "nap", "js": DO_JS}]
        for gd in bocuc.GIAO_DIEN:
            buoc += [{"ten": "gd", "js": f"document.documentElement.setAttribute('data-theme', '{gd}'); 'ok'"},
                     {"ten": gd, "js": NUT_XOAY, "cho_ms": 300, "anh": bocuc.anh("map_nut_xoay_" + gd)}]
        with ui_trang.ung_dung() as app:
            kq = bocuc.chay(app, buoc, khung=[[360, 740], [390, 844], [430, 932], [480, 900], [1280, 800]])
        for rong in (360, 390, 430, 480, 1280):
            for gd in bocuc.GIAO_DIEN:
                d = kq[rong, gd]
                self.assertIsInstance(d, dict, (rong, gd, d))
                self.assertEqual((d["loi"], d["chung"]), ([], "Nút Xoay: quay tại chỗ ngay theo góc"), (rong, gd))
                self.assertEqual([(r["chu"], r["khoa"], r["cat"], r["trung"], r["de"], r["ten_cat"]) for r in d["ra"]],
                                 [("Xoay", k, False, True, False, False) for k in (False, True, False)], (rong, gd, d["ra"]))
                self.assertEqual((d["ra"][1]["ly"], d["ra"][1]["ly_cat"]), ("Nút Xoay khoá: góc 0", False))
                self.assertTrue(all(r["rong"] >= 40 and r["cao"] >= (40 if rong <= 480 else 24) for r in d["ra"]), (rong, d["ra"]))


# mốc bị ô ToF chặn (2.8.0): tam giác cam + nút "Gỡ chặn"; đo ở dòng nhãn dài nhất, có cả cảnh báo và trạng thái
CHAN_TOF = """(function () {
  if (liveSrc) { liveSrc.close(); liveSrc = null; }
  stopPoll(); setPanel('ctl', false);
  ctlPlanPoll = () => {};
  const d = JSON.parse(JSON.stringify(live));
  d.sta = Object.assign(d.sta || {}, { mode: 'IDLE' });
  d.ctl.lo_trinh = null;
  delete d.ctl.ds;
  onLive(d);
  ctlList = [{ i: 5, j: 4 }, { i: 9, j: 6, xoay: -180 }, { i: 1, j: 1 }];
  const tof = [{ o: [10, 6], gio: '14:11' }, { o: [9, 5], gio: '14:12' }];
  const plan = ds => ctlPlanSet({ o: [[5, 4], [9, 6]], canh: [], chang: [], loi: '', mp: null, moc_chan: ds });
  const hang = () => [...document.querySelectorAll('#ctl-list li')];
  plan([]); const thuong = hang().map(l => l.querySelectorAll('.ctl-tof, .ctl-go').length);
  plan([{ o: [5, 4], tt: 'bo', tof: tof.slice(0, 1) }, { o: [9, 6], tt: 'khac', tof: tof }]);
  draw();
  document.getElementById('ctl-list').scrollIntoView();
  const cam = document.createElement('i'); cam.style.color = 'var(--warn)'; document.body.appendChild(cam);
  const mau = getComputedStyle(cam).color; cam.remove();
  const ra = hang().map(l => {
    const w = l.querySelector('.ctl-tof'), g = l.querySelector('.ctl-go');
    if (!w) return null;
    const a = w.getBoundingClientRect(), b = g.getBoundingClientRect(), t = l.children[0].getBoundingClientRect(),
          r = l.getBoundingClientRect(), c = l.querySelector('.ctl-canh').getBoundingClientRect();
    UiTip.show(w);                                  // chờ 5 s: test_tip.py
    const hop = document.getElementById('tip-noi'), h = hop && hop.getBoundingClientRect();
    const n = w.nextSibling.getBoundingClientRect();
    return { truoc: a.right <= n.left + 1 && Math.abs(a.top + a.height / 2 - n.top - n.height / 2) < 5, cam: getComputedStyle(w).color === mau, icon: a.width >= 12 && a.left >= t.left - 1 && a.right <= t.right + 1,
             nut: b.height >= 20 && b.right <= r.right + 1 && b.bottom <= r.bottom + 1 && g.scrollWidth <= g.clientWidth + 1,
             de: c.right > b.left + 1, bat: !g.disabled, tip: hop && !hop.hidden ? hop.textContent : '',
             tip_trong: !!h && h.left >= 0 && h.right <= innerWidth };
  });
  UiTip.hide();
  return JSON.stringify({ thuong, ra, loi: UiDo.kiem('#drawer') });
})()"""


@unittest.skipUnless(bocuc.CO_WEBKIT, "khong co WebKit2GTK / broadwayd – BO CUC CHUA DUOC KIEM")
class TestMocBiChan(unittest.TestCase):
    def test_tam_giac_va_go_chan_360_1440(self):
        buoc = [{"ten": "nap", "js": DO_JS}]
        for gd in bocuc.GIAO_DIEN:
            buoc += [{"ten": "gd", "js": f"document.documentElement.setAttribute('data-theme', '{gd}'); 'ok'"},
                     {"ten": gd, "js": CHAN_TOF, "cho_ms": 300, "anh": bocuc.anh("map_moc_chan_" + gd)}]
        buoc += [{"ten": "dong", "js": "setPanel('', false); fitView && fitView(); 'ok'", "cho_ms": 400,
                  "anh": bocuc.anh("map_moc_chan_ban_do")}]
        with ui_trang.ung_dung() as app:
            kq = bocuc.chay(app, buoc)
        dung = {"truoc": True, "cam": True, "icon": True, "nut": True, "de": False, "bat": True, "tip_trong": True}
        for rong in (360, 1440):
            for gd in bocuc.GIAO_DIEN:
                d = kq[rong, gd]
                self.assertIsInstance(d, dict, (rong, gd, d))
                self.assertEqual((d["thuong"], d["loi"], d["ra"][2]), ([0, 0, 0], [], None), (rong, gd))
                for r, chu in zip(d["ra"], ("Bị ô ToF (10,6) chặn lúc 14:11 – lượt chạy sẽ bỏ qua",
                                            "Bị ô ToF (10,6) chặn lúc 14:11, (9,5) chặn lúc 14:12 – còn vật cản khác")):
                    self.assertTrue(r.pop("tip").startswith(chu), (rong, gd, r))
                    self.assertEqual(r, dung, (rong, gd))


# nhãn CAUTION cạnh nhãn trạng thái dài nhất: hiện đủ chữ, không đè, không đẩy nút khỏi thanh trên
CAUTION = """(function () {
  if (liveSrc) { liveSrc.close(); liveSrc = null; }
  stopPoll(); setPanel('', false);
  const cao = document.getElementById('topbar').getBoundingClientRect().height;
  const ra = {};
  const cho = (ten, mode, why, o) => {
    live = Object.assign({}, live, { sta: { mode: mode }, pause_why: why, caution: o, frame_age_s: 0.1, link: { n_lines: 123456 } });
    updateLiveUi();
    const hien = [...document.getElementById('topbar').children].filter(e => e.getClientRects().length);
    const h = hien.map(e => e.getBoundingClientRect());
    const c = document.getElementById('top-caution'), m = document.getElementById('top-mode');
    const du = e => e.scrollWidth <= e.clientWidth + 1;
    ra[ten] = { hien: c.getClientRects().length > 0, chu: c.textContent, du: du(c) && du(m),
                mau: getComputedStyle(c).backgroundColor === 'rgb(255, 179, 64)',
                trong: h.every(r => r.left >= 0 && r.right <= innerWidth + .5), // đè = giao nhau cả ngang lẫn dọc (màn hẹp: hàng pin nằm dưới)
                de: h.some((r, k) => h.some((q, n) => n < k && r.left < q.right - .5 && q.left < r.right - .5 && r.top < q.bottom - .5 && q.top < r.bottom - .5)),
                cao: Math.abs(document.getElementById('topbar').getBoundingClientRect().height - cao) < 1,
                nut: ['btn-drawer', 'btn-theme'].every(i => document.getElementById(i).getClientRects().length), loi: UiDo.kiem('#topbar') };
  };
  cho('tat', 'RUN', 'TOF', null); cho('run', 'RUN', 'TOF', [6, 4]); cho('pause', 'PAUSE', 'BUMP', [6, 4]);
  return JSON.stringify(ra);
})()"""


@unittest.skipUnless(bocuc.CO_WEBKIT, "khong co WebKit2GTK / broadwayd – BO CUC CHUA DUOC KIEM")
class TestNhanCaution(unittest.TestCase):
    def test_nhan_dai_360_1440(self):
        buoc = [{"ten": "nap", "js": DO_JS}]
        for gd in bocuc.GIAO_DIEN:
            buoc += [{"ten": "gd", "js": f"document.documentElement.setAttribute('data-theme', '{gd}'); 'ok'"},
                     {"ten": gd, "js": CAUTION, "cho_ms": 300, "anh": bocuc.anh("map_caution_" + gd)}]
        with ui_trang.ung_dung() as app:
            kq = bocuc.chay(app, buoc)
        for rong in (360, 1440):
            for gd in bocuc.GIAO_DIEN:
                d = kq[rong, gd]
                self.assertIsInstance(d, dict, (rong, gd, d))
                self.assertFalse(d["tat"]["hien"])
                for ten in ("run", "pause"):
                    self.assertEqual(d[ten], {"hien": True, "chu": "CAUTION (sát vật cản)", "du": True, "mau": True, "trong": True,
                                              "de": False, "cao": True, "nut": True, "loi": []}, (rong, gd, ten))


@unittest.skipUnless(bocuc.CO_WEBKIT, "khong co WebKit2GTK / broadwayd – BO CUC CHUA DUOC KIEM")
class TestNutChuyenTrang(unittest.TestCase):
    def test_nut_sang_agv_live_360_1440(self):
        from tests.test_chuyen_trang import DO_NUT, muon
        b = [{"ten": "nap", "js": DO_JS}, {"ten": "dong", "js": "setPanel('', false); 'ok'", "cho_ms": 300}]
        for gd in bocuc.GIAO_DIEN:
            b += [{"ten": "gd", "js": f"document.documentElement.setAttribute('data-theme', '{gd}'); 'ok'"},
                  {"ten": gd, "js": DO_NUT, "cho_ms": 200, "anh": bocuc.anh("chuyen_map_" + gd)}]
        with ui_trang.ung_dung() as app:
            kq = bocuc.chay(app, b)
        for rong in (360, 1440):
            for gd in bocuc.GIAO_DIEN:
                self.assertEqual(kq[rong, gd], muon(rong, "agv-map", "agv-live", "AGV Live"), (rong, gd))


# Ô vừa chọn (o_sang.js): đọc ĐIỂM ẢNH của khung + nhãn trên canvas thật, ở góc bản đồ (nhãn dễ ra ngoài nhất) và ở giữa
O_SANG = """(function () {
  if (liveSrc) { liveSrc.close(); liveSrc = null; }
  stopPoll(); hoiHuy('thu'); ctlConfirmClose();
  window.fetch = () => new Promise(() => {});
  drawer.style.transition = 'none';
  ctlPoseWhy = ctlBanWhy = () => ''; shapes = [];
  setPanel(innerWidth > 900 ? 'ctl' : '', false); apTheme(document.documentElement.getAttribute('data-theme')); fitView();
  const ra = {}, tl = canvas.width / view.w, o = ctlInfo.o;
  const mau = (x, y) => [...ctx.getImageData(Math.round(x * tl), Math.round(y * tl), 1, 1).data].slice(0, 3);
  const nhan = document.createElement('canvas').getContext('2d');
  const muon = c => { nhan.fillStyle = c; nhan.fillRect(0, 0, 1, 1); return [...nhan.getImageData(0, 0, 1, 1).data].slice(0, 3); };
  const gan = (a, b) => a.every((v, k) => Math.abs(v - b[k]) <= 12);
  for (const [i, j] of [[1, 1], [9, 6], [0, 7], [10, 0], [6, 4]]) {
    vttDong(); vttPoseBam(); vttBam('map');
    const p = mmToCanvas(o.x0_mm + (i + .5) * o.cell_mm, o.y0_mm + (j + .5) * o.cell_mm);
    draw(); const g = o.cell_mm * view.scale * .3, truoc = mau(p[0] + g, p[1] - g);      // góc ô: ngoài hình mốc
    const r = canvas.getBoundingClientRect(), bam = l => { const e = new Event(l, { bubbles: true, cancelable: true });
      e.touches = l === 'touchend' ? [] : [{ clientX: r.left + p[0], clientY: r.top + p[1] }]; canvas.dispatchEvent(e); };
    bam('touchstart'); bam('touchend');
    const k = oSangHop(oSangO()), n = k && oSangNhan(k, 48);
    ra[i + ',' + j] = !k ? null : { o: k.o, khung: [[k.x, k.y + k.h / 4], [k.x + k.w, k.y + k.h / 4], [k.x + k.w / 4, k.y + k.h]]   // 1/4 cạnh: nét lộ trình đi qua giữa
        .every(q => gan(mau(q[0], q[1]), muon(TH.oSang))),
      nen: JSON.stringify(mau(p[0] + g, p[1] - g)) !== JSON.stringify(truoc),
      nhan: gan(mau(n.x + 2, n.y + 2), muon(TH.oSang)), trong: n.x >= 0 && n.y >= 0 && n.x + n.w <= view.w && n.y + n.h <= view.h,
      de: n.y < k.y + k.h && n.y + n.h > k.y };
  }
  return JSON.stringify(ra);
})()"""


@unittest.skipUnless(bocuc.CO_WEBKIT, "khong co WebKit2GTK / broadwayd – BO CUC CHUA DUOC KIEM")
class TestOVuaChon(unittest.TestCase):
    def test_khung_va_nhan_360_1440(self):
        buoc = []
        for gd in bocuc.GIAO_DIEN:
            buoc += [{"ten": "gd", "js": f"document.documentElement.setAttribute('data-theme', '{gd}'); 'ok'"},
                     {"ten": gd, "js": O_SANG, "cho_ms": 300, "anh": bocuc.anh("map_o_sang_" + gd)}]
        with ui_trang.ung_dung() as app:
            kq = bocuc.chay(app, buoc)
        for rong in (360, 1440):
            for gd in bocuc.GIAO_DIEN:
                d = kq[rong, gd]
                self.assertIsInstance(d, dict, (rong, gd, d))
                self.assertEqual(len(d), 5, (rong, gd))
                for o, r in d.items():
                    self.assertEqual(r, {"o": [int(v) for v in o.split(",")], "khung": True, "nen": True, "nhan": True,
                                         "trong": True, "de": False}, (rong, gd, o))


# Hình tag (thanh 1 ô x 1/4 ô): vẽ thật ở mức xem vừa phòng, đọc điểm ảnh và bề rộng chữ thật
TAG_THANH = """(function () {
  if (liveSrc) { liveSrc.close(); liveSrc = null; }
  stopPoll(); drawer.style.transition = 'none'; setPanel('', false);
  apTheme(document.documentElement.getAttribute('data-theme'));
  const t = (id, x, y, yaw) => ({ id, x_mm: x, y_mm: y, z_mm: 450, size_mm: 168.5, yaw_deg: yaw, ghi_chu: '' });
  mapData.tags = [t(1, -1515, 1000, 0), t(4, 1353, -553, 180), t(3, -120, -1575, 90), t(586, -370, 1800, -90), t(20, 500, 1150, 30),
    t(11, -1515, 500, 0), t(12, -1515, 500, 0), t(13, -1515, 500, 0)];
  shapes = []; LT.dk.hien = LT.moc.hien = false; TIN = null; live.tags_du_doan = null; fitView();
  const tl = canvas.width / view.w, ra = {};
  const mau = (x, y) => {                             // canvas trong suốt ngoài lớp diện tích: ghép lên nền trang
    const d = ctx.getImageData(Math.round(x * tl), Math.round(y * tl), 1, 1).data;
    return themeBlendOver(`rgba(${d[0]},${d[1]},${d[2]},${d[3] / 255})`, TH.bg).slice(0, 3); };
  for (const c of tagChum(mapData.tags)) {
    const h = tagChumHinh(c), chu = tagChumChu(c), k = tagNhanHop(h, chu), nen = themeParseColor(nenVungChay());
    ctx.font = `bold ${k.co}px monospace`;
    const d = ctx.getImageData(Math.floor((k.x - k.rong / 2) * tl), Math.floor((k.y - k.cao / 2) * tl), Math.ceil(k.rong * tl), Math.ceil(k.cao * tl)).data;
    let tp = 0;
    for (let i = 0; i < d.length; i += 4) tp = Math.max(tp, themeContrast([d[i], d[i + 1], d[i + 2]], nen));
    const vang = themeBlendOver(TH.tag, nenVungChay()), giua = mau(...h.tam);
    ra[chu] = { rong: ctx.measureText(chu).width <= k.rong, co: k.co >= 10, doc: tp >= 4.5,
                thanh: Math.max(...giua.map((v, i) => Math.abs(v - vang[i]))) < 40, tran: Math.max(...tagTran()) <= 0.5 };
  }
  return JSON.stringify(ra);
})()"""


@unittest.skipUnless(bocuc.CO_WEBKIT, "khong co WebKit2GTK / broadwayd – GIAO DIEN CHUA KIEM")
class TestTagThanh(unittest.TestCase):
    def test_thanh_va_chu_390_1280(self):
        buoc = []
        for gd in bocuc.GIAO_DIEN:
            buoc += [{"ten": "gd", "js": f"document.documentElement.setAttribute('data-theme', '{gd}'); 'ok'"},
                     {"ten": gd, "js": TAG_THANH, "cho_ms": 300, "anh": bocuc.anh("map_tag_thanh_" + gd)}]
        with ui_trang.ung_dung() as app:
            kq = bocuc.chay(app, buoc, khung=[[390, 844], [1280, 800]])
        for rong in (390, 1280):
            for gd in bocuc.GIAO_DIEN:
                d = kq[rong, gd]
                self.assertEqual(sorted(d), ["1", "20", "3", "3 Tag", "4", "586"], (rong, gd, d))
                for chu, r in d.items():
                    self.assertEqual([k for k, v in r.items() if not v], [], (rong, gd, chu))


# Ba lớp mới của "Lớp lộ trình" (2.8.0): mở menu, chỉnh từng lớp, đọc ĐIỂM ẢNH của mẫu xem trước; đóng ngăn thì mẫu mất
MAU_LOP = """(function () {
  if (liveSrc) { liveSrc.close(); liveSrc = null; }
  stopPoll(); hoiHuy('thu'); ctlConfirmClose();
  drawer.style.transition = 'none';
  apTheme(document.documentElement.getAttribute('data-theme'));
  Object.assign(LT.chon, { nen: '', khung: '', day: 4, alpha: .35 }); Object.assign(LT.vat, { mau: '', alpha: .3 });
  Object.assign(LT.vien, { mau: '', alpha: .15 }); shapes = []; LT.dk.hien = LT.moc.hien = false;
  setPanel('show', false); fitView();
  const ra = { menu: [], mau: {} }, tl = canvas.width / view.w, o = ctlInfo.o, el = i => document.getElementById(i);
  const cham = (x, y) => { const p = mmToCanvas(x, y);
    return [...ctx.getImageData(Math.round(p[0] * tl), Math.round(p[1] * tl), 1, 1).data].slice(0, 3); };
  const khac = (a, b) => Math.max(...a.map((v, k) => Math.abs(v - b[k])));
  const x0 = o.x0_mm + 5 * o.cell_mm, y0 = o.y0_mm + 4 * o.cell_mm;          // ô mẫu (5, 4): giữa khung chạy
  const diem = { chon: [x0 + 80, y0 + 190], vat: [x0 + 80, y0 + 190], vien: [x0 + 80, y0 - 35] };
  for (const k of ['chon', 'vat', 'vien']) {
    const li = el('lt-lop-' + k), nut = el('lt-gear-' + k), i = el('lt-' + k + '-alpha');
    ltThuTat(); draw(); const nen = cham(...diem[k]);
    if (li.classList.contains('mo')) nut.click();                            // còn mở từ lượt theme trước
    nut.click();
    const md = khac(cham(...diem[k]), nen);
    i.value = '90'; i.dispatchEvent(new Event('input', { bubbles: true }));
    const dam = khac(cham(...diem[k]), nen);
    setPanel('', false); const tat = khac(cham(...diem[k]), nen); setPanel('show', false);
    ra.mau[k] = { md: md >= 12, dam: dam > md, tat: tat === 0 };
    const r = li.getBoundingClientRect(), t = li.querySelector('.lay-ten');
    ra.menu.push({ mo: li.classList.contains('mo'), trong: [...li.querySelectorAll('input, button, label')].every(e => {
        const q = e.getBoundingClientRect(); return q.width > 0 && q.left >= r.left - .5 && q.right <= r.right + .5; }),
      chu: t.scrollWidth <= t.clientWidth + 1 });
  }
  el('lt-gear-chon').click(); el('lt-gear-chon').click();
  el('lt-lop-chon').scrollIntoView();
  ra.loi = UiDo.kiem('#drawer');
  return JSON.stringify(ra);
})()"""


@unittest.skipUnless(bocuc.CO_WEBKIT, "khong co WebKit2GTK / broadwayd – BO CUC CHUA DUOC KIEM")
class TestMauLop(unittest.TestCase):
    def test_menu_va_mau_xem_truoc_360_1440(self):
        buoc = [{"ten": "nap", "js": DO_JS}]
        for gd in bocuc.GIAO_DIEN:
            buoc += [{"ten": "gd", "js": f"document.documentElement.setAttribute('data-theme', '{gd}'); 'ok'"},
                     {"ten": gd, "js": MAU_LOP, "cho_ms": 300, "anh": bocuc.anh("map_mau_lop_" + gd)}]
        with ui_trang.ung_dung() as app:
            kq = bocuc.chay(app, buoc)
        for rong in (360, 1440):
            for gd in bocuc.GIAO_DIEN:
                d = kq[rong, gd]
                self.assertIsInstance(d, dict, (rong, gd, d))
                self.assertEqual(d["loi"], [], (rong, gd))
                self.assertEqual(d["menu"], [{"mo": True, "trong": True, "chu": True}] * 3, (rong, gd))
                self.assertEqual(d["mau"], {k: {"md": True, "dam": True, "tat": True} for k in ("chon", "vat", "vien")}, (rong, gd))


# Nón của pose đang nhập + menu "Nón xe" (2.8.0): dòng "Pose này thấy N tag" không xô lệch, nón thật sự lên canvas
NON_POSE = """(function () {
  if (liveSrc) { liveSrc.close(); liveSrc = null; }
  stopPoll(); hoiHuy('thu'); ctlConfirmClose(); ctlPoseWhy = () => ''; shapes = [];
  drawer.style.transition = 'none';
  apTheme(document.documentElement.getAttribute('data-theme'));
  liveCam = { x_m: .143, y_m: 0, yaw_deg: 0, fov_x_deg: 46.6 }; LT.dk.hien = LT.moc.hien = false;
  const el = i => document.getElementById(i), tl = canvas.width / view.w, ra = {};
  const go = (i, v) => { el(i).value = v; el(i).dispatchEvent(new Event('input', { bubbles: true })); };
  const cham = (x, y) => { const p = mmToCanvas(x, y);
    return [...ctx.getImageData(Math.round(p[0] * tl), Math.round(p[1] * tl), 1, 1).data].slice(0, 3); };
  const khac = (a, b) => Math.max(...a.map((v, k) => Math.abs(v - b[k])));
  setPanel('ctl', false);
  const thay = el('ctl-pose-thay'), vt = () => JSON.stringify([el('ctl-pose-chon').getBoundingClientRect().top, thay.getBoundingClientRect().height]);
  const mo = () => { vttPoseBam(); vttBam('map'); setPanel('ctl', false); vttDien('', '', '', 'tay'); };
  vttDong(); mo();
  fitView(); const v0 = vt(), nen = cham(560, 60);
  go('ctl-px', '0'); go('ctl-py', '0'); go('ctl-pth', '0');
  vttTag = { ids: [4, 5] }; vttTagChu('Pose này thấy 4 tag: 4, 5, 10, 11'); draw();
  ra.non = khac(cham(560, 60), nen) >= 10; ra.lech = vt() === v0;
  ra.chu = thay.scrollWidth <= thay.clientWidth + 1 && thay.getClientRects().length > 0;
  ra.loi_ctl = UiDo.kiem('#drawer');
  setPanel('show', false); ra.tat = khac(cham(560, 60), nen) === 0;
  el('non-kieu').hidden = true; el('non-gear').click();
  const g = el('non-kieu').getBoundingClientRect();
  ra.trong = [...el('non-kieu').querySelectorAll('input, select, label')].every(e => { const r = e.getBoundingClientRect();
    return r.width > 0 && r.left >= g.left - .5 && r.right <= g.right + .5; });
  ra.mau = khac(cham(560, 60), nen) >= 10;                                   // mẫu xem trước: đúng pose vừa nhập
  el('non-kieu').scrollIntoView({ block: 'center' });
  ra.loi_show = UiDo.kiem('#drawer');
  return JSON.stringify(ra);
})()"""


@unittest.skipUnless(bocuc.CO_WEBKIT, "khong co WebKit2GTK / broadwayd – BO CUC CHUA DUOC KIEM")
class TestNonPose(unittest.TestCase):
    def test_non_va_menu_360_1440(self):
        buoc = [{"ten": "nap", "js": DO_JS}]
        for gd in bocuc.GIAO_DIEN:
            buoc += [{"ten": "gd", "js": f"document.documentElement.setAttribute('data-theme', '{gd}'); 'ok'"},
                     {"ten": gd, "js": NON_POSE, "cho_ms": 300, "anh": bocuc.anh("map_non_pose_" + gd)},
                     {"ten": "ctl", "js": "setPanel(innerWidth > 900 ? 'ctl' : '', false); ctlPoseWhy = () => ''; vttDong(); vttPoseBam(); vttBam('map'); vttDien(0, 0, 0, 'ô'); setPanel(innerWidth > 900 ? 'ctl' : '', false); vttTag = { ids: [4, 5, 10] };"
                                          " vttTagChu('Pose này thấy 3 tag: 4, 5, 10'); draw(); 'ok'", "cho_ms": 200,
                      "anh": bocuc.anh("map_non_ctl_" + gd)}]
        with ui_trang.ung_dung() as app:
            kq = bocuc.chay(app, buoc)
        for rong in (360, 1440):
            for gd in bocuc.GIAO_DIEN:
                d = kq[rong, gd]
                self.assertIsInstance(d, dict, (rong, gd, d))
                self.assertEqual((d.pop("loi_ctl"), d.pop("loi_show")), ([], []), (rong, gd))
                self.assertEqual(d, {k: True for k in ("non", "lech", "chu", "tat", "trong", "mau")}, (rong, gd))


# Nút POSE: bốn bước bằng cú bấm thật trên trang thật; màu, hai nút cạnh nhau, chú thích đủ chữ, không xê dịch
NUT_POSE = """(function () {
  if (liveSrc) { liveSrc.close(); liveSrc = null; }
  stopPoll(); hoiHuy('thu'); ctlConfirmClose(); shapes = [];
  window.fetch = () => new Promise(() => {});
  drawer.style.transition = 'none'; ctlPoseWhy = () => ''; ctlCanPose = () => window.__can || '';
  const gui = []; ctlPost = (d, p) => { gui.push([d, p]); return new Promise(() => {}); };
  const el = i => document.getElementById(i), ra = { mau: {}, chu: {}, loi: [] };
  const nen = i => getComputedStyle(el(i)).backgroundColor;
  const token = t => { const e = document.createElement('i'); e.style.background = `var(${t})`; document.body.appendChild(e);
    const m = getComputedStyle(e).backgroundColor; e.remove(); return m; };
  const T = { ok: token('--ok'), trang: token('--card'), chon: token('--acc'), cam: token('--warn') };
  const ten = i => Object.keys(T).find(k => T[k] === nen(i)) || nen(i);
  const cham = o => { const p = mmToCanvas(o[0], o[1]), r = canvas.getBoundingClientRect(); for (const l of ['touchstart', 'touchend']) {
    const e = new Event(l, { bubbles: true, cancelable: true }); e.touches = l === 'touchend' ? [] : [{ clientX: r.left + p[0], clientY: r.top + p[1] }];
    canvas.dispatchEvent(e); } };
  const chup = b => { setPanel('ctl', false); const n = el('ctl-pose-note');
    ra.mau[b] = [ten('ctl-pose'), ten('ctl-pose-chon'), ten('ctl-pose-cam')];
    ra.chu[b] = n.scrollHeight <= n.clientHeight + 1 && n.scrollWidth <= n.clientWidth + 1;
    ra.loi.push(...UiDo.kiem('#drawer')); const r = n.getBoundingClientRect();
    return { tren: Math.round(r.top - el('ctl-pose').getBoundingClientRect().top), cao: Math.round(r.height), top: r.top }; };
  vttDong(); fitView(); window.__can = ''; vttRender(); chup('xanh'); window.__can = 'xe chạm cản hoặc mất định vị'; vttRender(); chup('trang');
  el('ctl-pose').click(); const n1 = chup('b1');
  const a = el('ctl-pose-chon').getBoundingClientRect(), b = el('ctl-pose-cam').getBoundingClientRect();
  ra.canh = Math.abs(a.top - b.top) < 1 && a.right <= b.left && Math.abs(a.width - b.width) < 1 && n1.top >= a.bottom;
  el('ctl-pose-chon').click(); const n2 = chup('map2'); cham([-1385, 875]); const n3 = chup('map3');
  vttT0 = Date.now(); el('ctl-pose-chon').click(); ra.dup = gui.length;                                 // bấm đúp
  el('ctl-pose-cam').click(); vttCamLy = 'ID11, ID12 chưa có trong bảng; ID2 bị cắt ở mép ảnh'; vttRender(); chup('cam2');
  vttCamDen({ tham_khao: { x_mm: -1005, y_mm: -692, yaw_deg: -157.4, chu: 'ID2 2,49 m, ID11 2,39 m, ID12 2,61 m' } });
  const n4 = chup('cam3'); ra.vang = getComputedStyle(el('ctl-pose-note')).color === T.cam;
  ra.yen = [n2, n3].every(r => r.tren === n1.tren && r.cao === n1.cao) && n4.tren === n1.tren;
  el('ctl-pose').scrollIntoView({ block: 'start' }); draw();
  vttT0 = 0; ra.truoc = gui.length; el('ctl-pose-cam').click(); ra.gui = gui.map(g => [g[0], g[1].nguon]);
    vttDangGui = false; vttRender();
  return JSON.stringify(ra);
})()"""


@unittest.skipUnless(bocuc.CO_WEBKIT, "khong co WebKit2GTK / broadwayd – BO CUC CHUA DUOC KIEM")
class TestNutPose(unittest.TestCase):
    def test_bon_buoc_360_1440_sang_toi(self):
        buoc = [{"ten": "nap", "js": DO_JS}]
        for gd in bocuc.GIAO_DIEN:
            buoc += [{"ten": "gd", "js": f"apTheme('{'light' if gd == 'light' else 'dark'}'); 'ok'"},
                     {"ten": gd, "js": NUT_POSE, "cho_ms": 400, "anh": bocuc.anh("map_nut_pose_" + gd)}]
        with ui_trang.ung_dung() as app:
            kq = bocuc.chay(app, buoc)
        for rong in (360, 1440):
            for gd in bocuc.GIAO_DIEN:
                d = kq[rong, gd]
                self.assertIsInstance(d, dict, (rong, gd, d))
                self.assertEqual(d["mau"], {"xanh": ["ok", "trang", "trang"], "trang": ["trang"] * 3, "b1": ["trang"] * 3,
                                            "map2": ["trang", "chon", "trang"], "map3": ["trang", "cam", "trang"],
                                            "cam2": ["trang", "trang", "chon"], "cam3": ["trang", "trang", "cam"]}, (rong, gd))
                self.assertEqual({k: v for k, v in d["chu"].items() if not v}, {}, (rong, gd, "chu bi cat"))
                self.assertEqual((d["loi"], d["canh"], d["yen"], d["vang"], d["dup"], d["truoc"], d["gui"]),
                                 ([], True, True, True, 0, 0, [["pose", "camera tham khảo"]]), (rong, gd))


# Chú thích dưới nút POSE: cao vừa đủ theo từng cách, mọi cảnh báo có thật không bị cắt và không đẩy ba ô x, y, θ
CAO_POSE = """(function () {
  if (liveSrc) { liveSrc.close(); liveSrc = null; }
  stopPoll(); hoiHuy('thu'); ctlConfirmClose(); shapes = []; window.fetch = () => new Promise(() => {});
  ctlPoseWhy = () => ''; vttXeDi = () => false; setPanel('ctl', false);
  const el = i => document.getElementById(i), n = el('ctl-pose-note'), loi = [], cao = {};
  const LOI = [''].concat(['TIMEOUT', 'LOI_SOCKET', 'KHONG_NOI'].map(k => CTL_MA[k]), ['x, y (mm, số nguyên) / θ (−180…180) không hợp lệ',
    'web đang khoá – bấm Mở khoá', 'không rõ trạng thái xe']);
  const em = parseFloat(getComputedStyle(n).lineHeight);
  const thu = (ten, cach, tk) => { vttDong(); vttMo = true; vttCach = cach; vttBuoc = 2; vttTkChu = tk || ''; vttTLay = Date.now();
    vttDo = { x_mm: 0, y_mm: 0, th_deg: 0, gio: '14:25:36', tep: 'kiem_tag_6diem.csv' };
    vttDien(-1005, -692, -157.4, 'ô'); const top0 = el('ctl-px').getBoundingClientRect().top; let nhieu = 0;
    const xet = k => { vttRender(); if (Math.abs(el('ctl-px').getBoundingClientRect().top - top0) > .5) loi.push(ten + ' nhay ' + k);
      if (n.scrollHeight > n.clientHeight + 1) loi.push(ten + ' cat: ' + n.textContent);
      n.style.height = 'auto'; nhieu = Math.max(nhieu, Math.round(n.getBoundingClientRect().height / em)); n.style.height = ''; };
    for (const l of LOI) { vttLoi = l; xet('loi ' + l); } vttLoi = '';
    for (const [x, t] of [['99999', '0'], ['', '0'], ['0', '999']]) { el('ctl-px').value = x; el('ctl-pth').value = t; xet('o ' + x); }
    cao[ten] = [Math.round(n.getBoundingClientRect().height / em), nhieu]; };
  thu('map', 'map'); thu('cam', 'cam'); thu('do', 'do');
  thu('tk3', 'cam', 'ID2 2,49 m, ID11 2,39 m, ID12 2,61 m'); thu('tk5', 'cam', 'ID2 2,49 m, ID9 2,70 m, ID10 2,55 m, ID11 2,39 m, ID12 2,61 m');
  thu('map', 'map'); el('ctl-pose').scrollIntoView({ block: 'start' });
  return JSON.stringify({ loi, cao, bo_cuc: UiDo.kiem('#drawer') });
})()"""


@unittest.skipUnless(bocuc.CO_WEBKIT, "khong co WebKit2GTK / broadwayd – BO CUC CHUA DUOC KIEM")
class TestCaoChuThichPose(unittest.TestCase):
    def test_vua_du_va_ba_o_khong_nhay(self):
        khung = [[360, 740], [412, 800], [900, 800], [1000, 800], [1440, 900], [1920, 1000]]
        with ui_trang.ung_dung() as app:
            kq = bocuc.chay(app, [{"ten": "nap", "js": DO_JS}, {"ten": "cao", "js": CAO_POSE, "cho_ms": 200, "anh": bocuc.anh("map_cao_pose")}],
                            khung=khung)
        nhieu = {}
        for rong, _ in khung:
            d = kq[rong, "cao"]
            self.assertIsInstance(d, dict, (rong, d))
            self.assertEqual((d["loi"], d["bo_cuc"]), ([], []), rong)
            self.assertEqual({k: v[0] for k, v in d["cao"].items()}, {"map": 2, "cam": 3, "do": 3, "tk3": 4, "tk5": 5}, rong)
            for k, v in d["cao"].items():
                nhieu[k] = max(nhieu.get(k, 0), v[1])
        self.assertEqual(nhieu, {"map": 2, "cam": 3, "do": 3, "tk3": 4, "tk5": 5})       # chỗ giữ = trường hợp nhiều dòng nhất


# Chú thích nổi trên trang THẬT: đồng hồ giả chỉ cho hẹn giờ 5 s của tip.js (chi tiết: pi_nav/tests/test_tip.py)
TIP_CHO = """(function () {
  setPanel('', false); UiTip.hide();
  const g0 = window.setTimeout, c0 = window.clearTimeout; let gio = 0, h = null;
  window.setTimeout = (f, ms) => { if (ms !== TIP_CHO_MS) return g0(f, ms); h = [gio + ms, f]; return -7; };
  window.clearTimeout = n => { if (n === -7) h = null; else c0(n); };
  const qua = ms => { gio += ms; if (h && h[0] <= gio) { const f = h[1]; h = null; f(); } };
  const b = document.getElementById('btn-home'), k = document.getElementById('btn-center'), ra = [];
  const hien = () => { const t = document.getElementById('tip-noi'); ra.push(t && !t.hidden ? t.textContent : null); };
  const p = (e, t, r, o) => e.dispatchEvent(new PointerEvent(t, Object.assign({ bubbles: true, relatedTarget: r, pointerType: 'mouse' }, o)));
  p(b, 'pointerover', null); qua(4900); hien(); qua(200); hien(); p(b, 'pointerout', k); hien();
  p(b, 'pointerover', k); qua(4900); p(b, 'pointerout', k); p(k, 'pointerover', b); qua(4900); hien(); qua(200); hien();
  p(k, 'pointerdown', null); hien(); k.focus(); qua(9000); hien(); k.blur(); p(k, 'pointerout', b);
  p(b, 'pointerover', k); qua(4900); b.style.display = 'none'; qua(200); hien(); b.style.display = '';
  window.setTimeout = g0; window.clearTimeout = c0; UiTip.hide();
  return JSON.stringify([ra, document.querySelectorAll('body *:not(svg *)[title]').length]);
})()"""


@unittest.skipUnless(bocuc.CO_WEBKIT, "khong co WebKit2GTK / broadwayd – BO CUC CHUA DUOC KIEM")
class TestTipCho(unittest.TestCase):
    def test_trang_that(self):
        with ui_trang.ung_dung() as app:
            kq = bocuc.chay(app, [{"ten": "nap", "js": DO_JS}, {"ten": "tip", "js": TIP_CHO}], khung=[[1440, 900]])
        self.assertEqual(kq[1440, "tip"], [[None, "Vừa cả phòng (H)", None, None, "Căn giữa gốc O", None, None, None], 0])


# Băng kết quả PAUSE / STOP (2.8.0): mọi câu <= 2 dòng, ✕ và PAUSE / STOP vẫn bấm được
BANG_DUNG = """(function (ds) {
  if (liveSrc) { liveSrc.close(); liveSrc = null; }
  stopPoll(); hoiHuy('thu'); setPanel('', false);
  const el = i => document.getElementById(i), loi = [], mau = {};
  const bam = id => { const r = el(id).getBoundingClientRect(), e = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
    return !!e && !!e.closest('#' + id); };
  drawer.style.transition = 'none';
  const rong0 = document.documentElement.scrollWidth;
  for (const [ten, j, xe] of ds) {
    const b = dbHien(ten, Object.assign({}, j, { xe })), c = el('dung-bao-chu');
    const dong = Math.round(c.getBoundingClientRect().height / parseFloat(getComputedStyle(c).lineHeight));
    if (dong > 2) loi.push([dong, b.chu]);
    if (!bam('dung-bao-dong') || !bam('noi-pause') || !bam('noi-stop')) loi.push(['bam', b.chu]);
    mau[b.muc] = getComputedStyle(el('dung-bao')).backgroundColor;
  }
  if (document.documentElement.scrollWidth > Math.max(rong0, innerWidth)) loi.push('trang ' + rong0);
  el('dung-bao-dong').click();
  if (!el('dung-bao').hidden) loi.push('dong');
  dbHien(...VE_);
  return JSON.stringify({ loi: loi.concat(UiDo.kiem('#dung-bao')), mau: new Set(Object.values(mau)).size });
})(DS_)"""


@unittest.skipUnless(bocuc.CO_WEBKIT, "khong co WebKit2GTK / broadwayd – BO CUC CHUA DUOC KIEM")
class TestBangDung(unittest.TestCase):
    def test_moi_cau_toi_da_2_dong(self):
        import test_dung_bao as tdb
        ds = [[ten, j, x] for ten in ("PAUSE", "STOP") for _, j, x, *_ in tdb.BANG]
        ve = {"xanh": ["PAUSE", dict(tdb.nak("STATE"), xe=tdb.xe(mode="PAUSE", why="BUMP", can_pose=True))],
              "vang": ["PAUSE", dict(tdb.nak("TIMEOUT"), xe=tdb.xe(age_s=30))],
              "do": ["STOP", dict(tdb.nak("TIMEOUT"), xe=tdb.xe(mode="RUN"))]}
        buoc = [{"ten": "nap", "js": DO_JS}]
        for gd in bocuc.GIAO_DIEN:
            buoc += [{"ten": "gd", "js": f"document.documentElement.setAttribute('data-theme', '{gd}'); 'ok'"}]
            buoc += [{"ten": gd + m, "js": BANG_DUNG.replace("DS_", json.dumps(ds)).replace("VE_", json.dumps(v)), "cho_ms": 200,
                      "anh": bocuc.anh("map_dung_%s_%s" % (m, gd))} for m, v in ve.items()]
        with ui_trang.ung_dung() as app:
            kq = bocuc.chay(app, buoc)
        for rong in (360, 1440):
            for gd in bocuc.GIAO_DIEN:
                for m in ve:
                    self.assertEqual(kq[rong, gd + m]["loi"], [], (rong, gd, m))
                    self.assertEqual(kq[rong, gd + m]["mau"], 3)


# PAUSE / STOP cố định: ở MỌI độ rộng đều nhìn thấy và KHÔNG bị gì che, kể cả ngăn kéo / hộp hỏi / hộp xác nhận /
# lớp phủ đang mở; và trên trang luôn có ĐÚNG MỘT nút PAUSE, MỘT cặp PAUSE / STOP
NOI_RONG = [[r, 800] for r in (360, 480, 700, 900, 901, 1280, 1920)]
NOI = """(function () {
  if (liveSrc) { liveSrc.close(); liveSrc = null; }
  stopPoll();
  const xem = () => ['noi-pause', 'noi-stop'].map(id => {
    const b = document.getElementById(id), r = b.getBoundingClientRect();
    const tren = r.width ? document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2) : null;
    return { hien: r.width >= 44 && r.height >= 32 && r.top >= 0 && r.bottom <= innerHeight && r.right <= innerWidth,
             tren: tren === b };
  });
  const ra = {}, dem = {};
  // nút PAUSE nhìn thấy được trên cả trang; #ctl-stop (khoá RUN / STOP của web) không thuộc cặp này
  const so = () => ['PAUSE', 'STOP'].map(t => [...document.querySelectorAll('button:not(#ctl-stop)')]
    .filter(b => b.textContent.trim() === t && b.getClientRects().length).length);
  // thanh "đang xem map khác" (tên dài) cùng hiện: không được đẩy nút ra ngoài màn hình
  mapFile = 'khac.json';
  mapData.name = 'Phòng thử mặc định (bản sao 12) rất dài';
  ctlRender();
  const tk = document.getElementById('map-khac').getBoundingClientRect();
  ra.thanh = { hien: tk.height > 0 && tk.right <= innerWidth, loi: UiDo.kiem('#map-khac') };
  setPanel('', false); ra.dong = xem(); dem.dong = so();
  setPanel('ctl', false); ra.ngan_keo = xem(); dem.ngan_keo = so();
  // lý do khoá nằm ngay dưới đúng nút của nó
  ra.ly = ['ctl-run', 'ctl-tiep'].map(id => {
    const b = document.getElementById(id).getBoundingClientRect(), e = document.getElementById(id + '-ly');
    const p = e.getBoundingClientRect();
    return e.textContent.startsWith('Khoá: ') && p.height > 0 && p.top >= b.bottom - 1 && p.top - b.bottom < 16
      && Math.abs(p.left - b.left) < 2;
  });
  setPanel('', false);
  phXacNhan({ phien: 'p', ten_room: 'phong_thu_mac_dinh_sao_12', ma: 'abcd1234', n_tag: 12, n_tag_yaml: 7,
              ten_map: 'Phòng thử mặc định (bản sao 12) rất dài', });
  ctlAsk('Đi tới điểm a, ô (1, 1)?', 'Gửi GOTO', 'duoi', () => {});
  ra.hop = xem();
  document.getElementById('tk-busy').hidden = false; ra.phu = xem();
  document.getElementById('tk-busy').hidden = true;
  ra.dem = dem;
  return JSON.stringify(ra);
})()"""


@unittest.skipUnless(bocuc.CO_WEBKIT, "khong co WebKit2GTK / broadwayd – BO CUC CHUA DUOC KIEM")
class TestNutNoi(unittest.TestCase):
    def test_dung_mot_cap_pause_stop_o_moi_do_rong(self):
        with ui_trang.ung_dung() as app:
            kq = bocuc.chay(app, [{"ten": "nap", "js": DO_JS},
                                  {"ten": "noi", "js": NOI, "cho_ms": 400, "anh": bocuc.anh("map_noi_hop")},
                                  {"ten": "keo", "js": "hoiHuy('xn'); ctlConfirmClose(); setPanel('ctl', false);"
                                                       " document.getElementById('ctl-run').scrollIntoView(); 'ok'",
                                   "cho_ms": 300, "anh": bocuc.anh("map_noi_keo")}],
                            khung=NOI_RONG)
        for rong, _ in NOI_RONG:
            ra = kq[rong, "noi"]
            self.assertEqual(ra.pop("thanh"), {"hien": True, "loi": []}, rong)
            self.assertEqual(ra.pop("dem"), {"dong": [1, 1], "ngan_keo": [1, 1]}, rong)
            self.assertEqual(ra.pop("ly"), [True, True], rong)
            self.assertEqual(sorted(ra), ["dong", "hop", "ngan_keo", "phu"])
            for khi, ds in ra.items():
                self.assertEqual(ds, [{"hien": True, "tren": True}] * 2, (rong, khi))


@unittest.skipUnless(bocuc.CO_WEBKIT, "khong co WebKit2GTK / broadwayd – BO CUC CHUA DUOC KIEM")
class TestCotThe(unittest.TestCase):
    def test_man_thap_van_du_moi_the(self):
        """Hàng PAUSE / STOP lấy bớt chiều cao: cột thẻ vẫn phải nằm trọn giữa thanh trên và hàng nút."""
        js = """(function () { setPanel('ctl', false);
          const d = document.getElementById('drawer').getBoundingClientRect();
          return JSON.stringify([...document.querySelectorAll('.rail-btn')].filter(b => {
            const r = b.getBoundingClientRect(); return r.top < d.top - 1 || r.bottom > d.bottom + 1; })
            .map(b => b.dataset.panel)); })()"""
        with ui_trang.ung_dung() as app:
            kq = bocuc.chay(app, [{"ten": "the", "js": js, "cho_ms": 200, "anh": bocuc.anh("map_cot_the")}],
                            khung=[[1366, 650], [1280, 720], [1440, 821], [360, 740]])
        self.assertEqual({k[0]: v for k, v in kq.items()}, {1366: [], 1280: [], 1440: [], 360: []})


# Thanh quyền điều khiển: 4 trạng thái, tên dài nhất, 6 yêu cầu chờ từ 3 IP
QUYEN = """(function (k) {
  if (liveSrc) { liveSrc.close(); liveSrc = null; }
  stopPoll(); setPanel('ctl', false);
  window.fetch = () => new Promise(() => {});
  const nguoi = { ma: 'abcd1234', ten: 'Điện thoại phòng thí ng', ip: '100.127.255.254', tu_luc: 1 };
  const q = { nguoi_lai: nguoi, la_toi: k === 'lai' || k === 'lai_cho', duoc_phep: true, lan: '', tu_choi_boi: '',
              toi: k === 'cho' ? 'cho' : '', so_cho: 0 };
  if (q.la_toi) q.yeu_cau = k === 'lai' ? [] : [1, 2, 3, 4, 5, 6].map(n => ({ id: n, ten: 'Máy tính bàn số ' + n,
    ip: '100.100.200.' + (100 + Math.ceil(n / 2)), so: 2 - n % 2, cho_s: 1 }));
  quyenNhan(q);
  const r = id => { const e = document.getElementById(id); return e.getClientRects().length ? e.getBoundingClientRect() : null; };
  const trong = b => !!b && b.width > 0 && b.left >= 0 && b.right <= innerWidth + .5;
  const bam = id => { const b = r(id); if (!b) return false;
    const e = document.elementFromPoint(b.left + b.width / 2, b.top + b.height / 2);
    return !!e && !!e.closest('#' + id); };
  const ds = document.getElementById('quyen-ds'), the = [...document.querySelectorAll('.drawer .panel')];
  const chay = document.getElementById('ctl-loop').getBoundingClientRect();
  return JSON.stringify({ loi: UiDo.kiem('#quyen-thanh'), chu: document.getElementById('quyen-chu').textContent,
    chu_rong: Math.round(r('quyen-chu').width),
    nut: ['quyen-xin', 'quyen-thoi', 'quyen-nha'].filter(i => r(i)), trong: ['quyen-chu', 'quyen-ten'].every(i => trong(r(i))),
    nut_bam: ['quyen-xin', 'quyen-thoi', 'quyen-nha'].filter(i => r(i)).every(i => trong(r(i)) && bam(i)),
    ds: r('quyen-ds') ? { trong: trong(r('quyen-ds')), rong: Math.round(r('quyen-ds').width), cuon: ds.scrollWidth > ds.clientWidth,
      thanh_cuon_doc: ds.scrollHeight > ds.clientHeight + 1, n: ds.children.length } : null,
    khoa: the.filter(p => p.inert).map(p => p.dataset.panel), mo: getComputedStyle(the.find(p => p.dataset.panel === 'ctl')).opacity,
    ps: bam('noi-pause') && bam('noi-stop') && !document.getElementById('noi-pause').disabled
        && !document.getElementById('noi-stop').disabled,
    trang: document.documentElement.scrollWidth <= innerWidth });
})('K_')"""


@unittest.skipUnless(bocuc.CO_WEBKIT, "khong co WebKit2GTK / broadwayd – BO CUC CHUA DUOC KIEM")
class TestThanhQuyen(unittest.TestCase):
    RONG = [[360, 740], [900, 800], [1920, 1000]]

    def test_bon_trang_thai_o_360_900_1920(self):
        buoc = [{"ten": "nap", "js": DO_JS}]
        for k in ("xem", "cho", "lai", "lai_cho"):
            buoc.append({"ten": k, "js": QUYEN.replace("K_", k), "cho_ms": 250, "anh": bocuc.anh("map_quyen_" + k)})
        with ui_trang.ung_dung() as app:
            kq = bocuc.chay(app, buoc, khung=self.RONG)
        nut = {"xem": ["quyen-xin"], "cho": ["quyen-thoi"], "lai": ["quyen-nha"], "lai_cho": ["quyen-nha"]}
        for rong, _ in self.RONG:
            for k, n in nut.items():
                ra, o = kq[rong, k], (rong, k)
                self.assertEqual((ra["loi"], ra["nut"], ra["trong"], ra["nut_bam"], ra["ps"], ra["trang"]),
                                 ([], n, True, True, True, True), (o, ra))
                self.assertGreaterEqual(ra["chu_rong"], 100, o)
                xem = k in ("xem", "cho")
                self.assertEqual((ra["khoa"], ra["mo"]), (["map", "draw", "tag", "ctl"], "0.45") if xem else ([], "1"), o)
                self.assertEqual(ra["ds"] is not None, k == "lai_cho", o)
            ds = kq[rong, "lai_cho"]["ds"]
            self.assertEqual((ds["trong"], ds["n"], ds["thanh_cuon_doc"]), (True, 6, False), (rong, ds))
            self.assertGreaterEqual(ds["rong"], 300, rong)                 # đủ chỗ cho trọn một yêu cầu + hai nút
            if rong < 1920:
                self.assertTrue(ds["cuon"], rong)


# TRÌNH DUYỆT THẬT với bộ giữ quyền thật: xin quyền, tự tải lại trang ĐÚNG MỘT lần, F5 giữ quyền
@unittest.skipUnless(bocuc.CO_WEBKIT, "khong co WebKit2GTK / broadwayd – BO CUC CHUA DUOC KIEM")
class TestTaiLaiThat(unittest.TestCase):
    def test_xin_quyen_tu_tai_lai_mot_lan_roi_f5_van_giu(self):
        xem = ("JSON.stringify([quyenTT && quyenTT.la_toi, null, window.__cu === 1,"
               " document.getElementById('quyen-chu').textContent, ctlCid])")
        q = quyen_lai.QuyenLai()
        with ui_trang.ung_dung(q) as app:
            kq = bocuc.chay(app, [
                {"ten": "dau", "js": xem},
                {"ten": "bam", "js": "window.__cu = 1; document.getElementById('quyen-xin').click(); 'ok'", "cho_ms": 4500},
                {"ten": "sau xin", "js": xem},                              # __cu mất = trang đã tải lại
                {"ten": "dat moc", "js": "window.__cu = 1; 'ok'", "cho_ms": 4500},
                {"ten": "khong tai nua", "js": xem},
                {"ten": "f5", "js": "location.reload(); 'ok'", "cho_ms": 4500},
                {"ten": "sau f5", "js": xem},
                {"ten": "cho", "js": "'ok'", "cho_ms": 3500},
                {"ten": "sau 3 s", "js": xem}], khung=[[900, 800]])
            ra = {k[1]: v for k, v in kq.items()}
            time.sleep(quyen_lai.AN_HAN_S + 0.7)                            # trình duyệt đã đóng
            con = q.xem()["nguoi_lai"]
        self.assertEqual(ra["dau"][0], False)
        self.assertEqual((ra["sau xin"][0], ra["sau xin"][2]), (True, False), ra)
        self.assertEqual((ra["khong tai nua"][0], ra["khong tai nua"][2]), (True, True), ra)
        self.assertEqual((ra["sau f5"][0], ra["sau f5"][2]), (True, False), ra)
        self.assertEqual((ra["sau 3 s"][0], ra["sau 3 s"][3]), (True, "Bạn đang điều khiển"), ra)
        self.assertEqual(len({v[4] for k, v in ra.items() if isinstance(v, list)}), 1)      # cid giữ nguyên
        self.assertIsNone(con)


# Bấm vào vùng bản đồ = đóng ngăn bên phải (2.7.0). Sự kiện chuột / chạm phát vào phần tử THẬT dưới điểm bấm.
NGAN = """(function () {
  if (liveSrc) { liveSrc.close(); liveSrc = null; }
  stopPoll(); hoiHuy('thu'); ctlConfirmClose();
  const goi = []; window.fetch = u => { goi.push(String(u)); return new Promise(() => {}); };
  drawer.style.transition = 'none';
  const chuot = (el, loai, x, y, o) => el.dispatchEvent(new MouseEvent(loai, Object.assign(
    { bubbles: true, cancelable: true, clientX: x, clientY: y, button: 0, detail: 1 }, o)));
  const cham = (loai, ds) => { const e = new Event(loai, { bubbles: true, cancelable: true });
    e.touches = ds.map(p => ({ clientX: p[0], clientY: p[1] })); canvas.dispatchEvent(e); };
  // chỗ bấm: điểm canvas lộ ra, quanh nó 30 px cũng là canvas
  const cho = () => { const r = canvas.getBoundingClientRect();
    for (let y = r.top + 40; y < r.bottom - 40; y += 7) for (let x = r.left + 5; x < r.right - 5; x += 5)
      if ([[0, 0], [0, 30], [0, -8]].every(d => document.elementFromPoint(x + d[0], y + d[1]) === canvas)) return [x, y];
    return null; };
  const bam = (p, o) => { chuot(canvas, 'mousedown', p[0], p[1], o); chuot(canvas, 'mouseup', p[0], p[1], o);
    chuot(canvas, 'click', p[0], p[1], o); };
  const keo = (p, d, o) => { chuot(canvas, 'mousedown', p[0], p[1], o); chuot(canvas, 'mousemove', p[0], p[1] + d, o);
    chuot(canvas, 'mouseup', p[0], p[1] + d, o); };
  const anh = () => JSON.stringify([shapes, selectedIdx, undoStack.length, view.scale, view.panX, view.panY, view.cx, view.cy,
                                    ctlList, goi, currentTool, mapData.tags]);
  const ra = { dong: {}, khong: {}, che_do: {}, yen: [] };
  const mo = p => { setPanel(p, false); goi.length = 0; return cho(); };
  const thu = (ten, nhom, p, lam) => { const q = mo(p); if (!q) { ra[nhom][ten] = 'khong co cho bam'; return; }
    lam(q); ra[nhom][ten] = uiPanel; };
  // 1. bấm / chạm thường: đóng ở mọi thẻ, và không để lại việc gì khác – kể cả khi bấm trúng một hình
  for (const p of ['map', 'draw', 'tag', 'show', 'evt', 'ctl', 'sim']) {
    const q = mo(p), r = canvas.getBoundingClientRect(), [mx, my] = canvasToMm(q[0] - r.left, q[1] - r.top);
    shapes = [shapeNorm({ type: 'rect', points: [[mx - 300, my - 300], [mx + 300, my + 300]] })];
    selectedIdx = -1; draw();                                // draw() gán số thứ tự cho hình
    let t = anh(); bam(q); ra.dong['chuot ' + p] = uiPanel; if (anh() !== t) ra.yen.push('chuot ' + p);
    shapes = []; const q2 = mo(p); t = anh();
    cham('touchstart', [q2]); cham('touchmove', [[q2[0], q2[1] + 4]]); cham('touchend', []);
    ra.dong['cham ' + p] = uiPanel; if (anh() !== t) ra.yen.push('cham ' + p);
  }
  thu('rung 5 px', 'dong', 'ctl', q => keo(q, 5));
  // 2. kéo / phóng / nút khác
  thu('keo trai 20 px', 'khong', 'ctl', q => keo(q, 20));
  thu('chuot phai', 'khong', 'ctl', q => bam(q, { button: 2 }));
  thu('chuot giua', 'khong', 'ctl', q => bam(q, { button: 1 }));
  thu('con lan', 'khong', 'ctl', q => canvas.dispatchEvent(new WheelEvent('wheel',
    { bubbles: true, cancelable: true, clientX: q[0], clientY: q[1], deltaY: -100 })));
  thu('lan khi dang giu', 'khong', 'ctl', q => { chuot(canvas, 'mousedown', q[0], q[1]);
    canvas.dispatchEvent(new WheelEvent('wheel', { cancelable: true, clientX: q[0], clientY: q[1], deltaY: 100 }));
    chuot(canvas, 'mouseup', q[0], q[1]); });
  thu('mot ngon keo', 'khong', 'ctl', q => { cham('touchstart', [q]); cham('touchmove', [[q[0], q[1] + 20]]);
    cham('touchmove', [q]); cham('touchend', []); });
  thu('hai ngon', 'khong', 'ctl', q => { cham('touchstart', [q]); cham('touchstart', [q, [q[0], q[1] + 30]]);
    cham('touchend', [q]); cham('touchend', []); });
  thu('nha ngoai ban do', 'khong', 'ctl', q => { chuot(canvas, 'mousedown', q[0], q[1]); chuot(document.body, 'mouseup', 1, 1);
    chuot(canvas, 'mouseup', q[0], q[1]); });
  // 3. nút nổi, thanh quyền, PAUSE / STOP, hộp hỏi
  hoiMo('Câu hỏi thử', [['Có', 1], ['Không', 0]], 'xn');
  document.getElementById('ctl-confirm').hidden = false;
  for (const id of ['btn-zoom-in', 'btn-zoom-out', 'btn-home', 'btn-center', 'btn-follow', 'quyen-thanh', 'quyen-chu',
                    'noi-pause', 'noi-stop', 'hoi-hop', 'hoi-chu', 'ctl-confirm', 'ctl-ask']) {
    setPanel('ctl', false);
    const e = document.getElementById(id), b = e.getBoundingClientRect(), x = b.left + 2, y = b.top + 2;
    chuot(e, 'mousedown', x, y); chuot(e, 'mouseup', x, y); chuot(e, 'click', x, y);
    ra.khong[id] = uiPanel;
  }
  hoiHuy('xn'); document.getElementById('ctl-confirm').hidden = true;
  // 4. từng chế độ dùng cú bấm trên bản đồ: bấm chuột và chạm đều không đóng
  const cd = (ten, p, bat, tat) => { for (const kieu of ['chuot', 'cham']) {
    setPanel(p, false); bat(); const q = cho(), ban = banDoBan();
    if (kieu === 'chuot') bam(q); else { cham('touchstart', [q]); cham('touchend', []); }
    ra.che_do[ten + ' ' + kieu] = [ban, uiPanel]; tat(); } };
  cd('chon o pose', 'ctl', () => { vttChoose = true; }, () => { vttChoose = false; });
  cd('moc', 'ctl', () => ctlPickSet(true), () => ctlPickSet(false));
  for (const b of document.querySelectorAll('.tool'))
    cd('ve ' + b.dataset.tool, 'draw', () => setTool(b.dataset.tool), () => setTool(''));
  cd('dat tag', 'tag', () => tagPickSet(true), () => tagPickSet(false));
  cd('ve hinh xe', 'show', () => xeVeBat(true), () => xeVeBat(false));
  cd('sua dinh hinh xe', 'show', () => { xeVeBat(true); setTool(''); }, () => xeVeBat(false));
  const nhom = document.getElementById('quet-lo-nhom'), ed0 = qEdHienTai;
  cd('lo trinh do tag', 'ctl', () => { nhom.open = true; qEdHienTai = { diem: [], pv: {}, chon: false, ve() {} }; },
     () => { nhom.open = false; qEdHienTai = ed0; });
  const ro = mapData.readonly, tep = mapFile;
  cd('chinh sua map', 'map', () => { mapData.readonly = false; mapFile = 'thu.json'; tkNap(); tkSua(); },
     () => { tkBoNhap(); mapData.readonly = ro; mapFile = tep; });
  thu('tat het che do', 'dong', 'ctl', bam);
  // 5. máy đang xem cũng đóng được
  const lai = quyenLai; quyenLai = () => false; thu('may dang xem', 'dong', 'evt', bam); quyenLai = lai;
  ra.ngan_mo = drawer.classList.contains('open');
  return JSON.stringify(ra);
})()"""


@unittest.skipUnless(bocuc.CO_WEBKIT, "khong co WebKit2GTK / broadwayd – BO CUC CHUA DUOC KIEM")
class TestBamBanDoDongNgan(unittest.TestCase):
    RONG = [[360, 740], [900, 800], [1920, 1000]]

    def test_dong_khi_bam_thuong_con_lai_thi_khong(self):
        with ui_trang.ung_dung() as app:
            kq = bocuc.chay(app, [{"ten": "ngan", "js": NGAN}], khung=self.RONG)
        for rong, _ in self.RONG:
            ra = kq[rong, "ngan"]
            self.assertEqual({k: v for k, v in ra["dong"].items() if v != ""}, {}, (rong, "phai dong"))
            self.assertEqual(len(ra["dong"]), 17, rong)
            self.assertEqual(ra["yen"], [], (rong, "cu bam dong ngan gay them viec"))
            self.assertEqual({k: v for k, v in ra["khong"].items() if v != "ctl"}, {}, (rong, "khong duoc dong"))
            self.assertEqual(len(ra["khong"]), 21, rong)
            self.assertEqual({k: v for k, v in ra["che_do"].items() if not (v[0] and v[1])}, {}, (rong, "che do"))
            self.assertGreaterEqual(len(ra["che_do"]), 2 * 8, rong)
            self.assertFalse(ra["ngan_mo"], rong)


# Cảm ứng ở từng chế độ chọn bằng cú bấm: chạm = chọn đúng chỗ, kéo / hai ngón = kéo, phóng bản đồ (không chọn).
CHAM = """(function () {
  if (liveSrc) { liveSrc.close(); liveSrc = null; }
  stopPoll(); hoiHuy('thu'); ctlConfirmClose();
  window.fetch = () => new Promise(() => {});
  drawer.style.transition = 'none'; setPanel('', false); fitView();
  ctlBanWhy = ctlPoseWhy = () => ''; shapes = [];
  let chan = 0;
  const cham = (loai, ds) => { const r = canvas.getBoundingClientRect(), e = new Event(loai, { bubbles: true, cancelable: true });
    e.touches = ds.map(p => ({ clientX: r.left + p[0], clientY: r.top + p[1] })); canvas.dispatchEvent(e);
    chan = e.defaultPrevented ? 1 : 0; };
  const nhin = () => JSON.stringify([view.scale, mmToCanvas(0, 0)]);
  const ong = o => mmToCanvas(ctlInfo.o.x0_mm + (o[0] + .5) * ctlInfo.o.cell_mm, ctlInfo.o.y0_mm + (o[1] + .5) * ctlInfo.o.cell_mm);
  const ra = {};
  // bat(): bật chế độ; cho(): điểm chạm (px canvas); doc(): kết quả chọn
  const thu = (ten, bat, cho, doc, tat) => {
    const r = ra[ten] = {};
    const lan = (kieu, lam) => { fitView(); bat(); const p = cho(), v0 = nhin(), d0 = JSON.stringify(doc()); lam(p);
      r[kieu] = { chon: JSON.stringify(doc()) !== d0, kq: doc(), nhin: nhin() !== v0 }; tat(); };
    lan('cham', p => { cham('touchstart', [p]); r.chan = chan; cham('touchmove', [[p[0] + 3, p[1] + 4]]); cham('touchend', []); });
    lan('keo', p => { cham('touchstart', [p]); cham('touchmove', [[p[0], p[1] + 25]]); cham('touchend', []); });
    lan('keo roi ve', p => { cham('touchstart', [p]); cham('touchmove', [[p[0], p[1] + 25]]); cham('touchmove', [p]);
                             cham('touchend', []); });
    lan('hai ngon', p => { cham('touchstart', [p]); cham('touchstart', [p, [p[0], p[1] + 40]]);
                           cham('touchmove', [p, [p[0], p[1] + 80]]); cham('touchend', [p]); cham('touchend', []); });
    lan('huy', p => { cham('touchstart', [p]); cham('touchcancel', []); cham('touchend', []); });
  };
  const o = i => document.getElementById(i);
  thu('moc', () => { ctlList = []; ctlPickSet(true); }, () => ong([3, 2]), () => ctlList.map(c => [c.i, c.j]), () => ctlPickSet(false));
  thu('chon o pose', () => { vttDong(); vttPoseBam(); vttBam('map'); }, () => ong([3, 2]),
      () => [o('ctl-px').value, o('ctl-py').value, vttChoose], () => vttDong());
  thu('dat tag', () => { o('tag-doc').value = ''; tagPickSet(true); },
      () => mmToCanvas(TAGS.room.x_max_mm === undefined ? 1355 : TAGS.room.x_max_mm, 500),
      () => [o('tag-tuong').value, o('tag-doc').value, tagPicking], () => tagPickSet(false));
  const nhom = o('quet-lo-nhom');
  const quet = chon => () => { nhom.open = true; qEdHienTai = qSuaDiem(JSON.parse(JSON.stringify(QUET_PV_GIA)));
    qEdHienTai.sel = { k: 1, h: null }; qEdHienTai.chon = chon; };
  const quetTat = () => { nhom.open = false; qEdHienTai = null; };
  thu('do tag: chon o', quet(true), () => mmToCanvas(...qTamO(3, 2)),
      () => [qEdHienTai.diem[1].i, qEdHienTai.diem[1].j, qEdHienTai.chon], quetTat);
  thu('do tag: chon diem', quet(false), () => mmToCanvas(...qTamO(4, 3)), () => qEdHienTai.sel.k, quetTat);
  thu('chinh sua map: chon dinh', () => { mapData.readonly = false; mapFile = 'thu.json'; tkNap(); tkSua(); },
      () => mmToCanvas(...tkNhap.khung[2]), () => tkChon, () => tkBoNhap());
  // vẽ đa giác, và chạm hình lúc không có chế độ nào: trình duyệt tự sinh sự kiện chuột -> trang không được chặn
  setTool('poly'); cham('touchstart', [ong([3, 2])]); ra.ve_chan = chan; cham('touchend', []); setTool('');
  shapes = [shapeNorm({ type: 'rect', points: [[-400, 0], [400, 600]] })];
  cham('touchstart', [mmToCanvas(0, 300)]); ra.hinh_chan = chan; cham('touchend', []);
  // có hình ngay dưới ngón: chế độ vẫn được ưu tiên
  vttDong(); vttPoseBam(); vttBam('map'); const p = mmToCanvas(0, 300);
  cham('touchstart', [p]); cham('touchend', []); ra.tren_hinh = [vttBuoc, selectedIdx]; vttDong();
  shapes = []; ra.x0 = ctlInfo.o.x0_mm; ra.y0 = ctlInfo.o.y0_mm;
  return JSON.stringify(ra);
})()"""


@unittest.skipUnless(bocuc.CO_WEBKIT, "khong co WebKit2GTK / broadwayd – BO CUC CHUA DUOC KIEM")
class TestChamChonTrenBanDo(unittest.TestCase):
    RONG = [[360, 740], [900, 800]]

    def test_cham_thi_chon_keo_thi_khong(self):
        with ui_trang.ung_dung() as app:
            kq = bocuc.chay(app, [{"ten": "pv", "js": ui_trang.QUET_PV_GIA}, {"ten": "cham", "js": CHAM}], khung=self.RONG)
        for rong, _ in self.RONG:
            ra = kq[rong, "cham"]
            self.assertNotIn("loi_js", ra, rong)
            x, y = ra.pop("x0") + 875, ra.pop("y0") + 625                       # tâm ô (3, 2)
            self.assertEqual((ra.pop("ve_chan"), ra.pop("hinh_chan"), ra.pop("tren_hinh")), (0, 0, [3, -1]), rong)
            self.assertEqual({k: v["cham"]["kq"] for k, v in ra.items()},
                             {"moc": [[3, 2]], "chon o pose": [str(x), str(y), True], "dat tag": ["+x", "500", False],
                              "do tag: chon o": [3, 2, False], "do tag: chon diem": 2, "chinh sua map: chon dinh": 2}, rong)
            for ten, v in ra.items():
                self.assertEqual(v.pop("chan"), 1, (rong, ten, "phai chan su kien chuot gia lap, khong thi chon hai lan"))
                self.assertEqual({k: (r["chon"], r["nhin"]) for k, r in v.items()},
                                 {"cham": (True, False), "keo": (False, True), "keo roi ve": (False, False),
                                  "hai ngon": (False, True), "huy": (False, False)}, (rong, ten))


# nút bật/tắt đang BẬT: tương phản chữ / nền >= 4.5, nền khác lúc tắt, không đổi cỡ
BAT = """(function (theme) {
  document.documentElement.setAttribute('data-theme', theme);
  const lum = c => c.match(/[0-9.]+/g).slice(0, 3).map(v => v / 255)
    .map(v => v <= .03928 ? v / 12.92 : Math.pow((v + .055) / 1.055, 2.4))
    .reduce((s, v, i) => s + v * [.2126, .7152, .0722][i], 0);
  const ra = [];
  for (const b of document.querySelectorAll('button[aria-pressed]')) {
    b.style.transition = 'none';
    const cu = [b.getAttribute('aria-pressed'), b.classList.contains('active'), b.disabled];
    const dat = on => { b.setAttribute('aria-pressed', on); b.classList.toggle('active', on); };
    b.disabled = false;
    dat(false);
    const tat = getComputedStyle(b).backgroundColor, w0 = b.offsetWidth, h0 = b.offsetHeight;
    dat(true);
    const s = getComputedStyle(b), a = lum(s.color), n = lum(s.backgroundColor);
    ra.push({ nut: b.id || b.dataset.panel || b.textContent.trim(), tp: (Math.max(a, n) + .05) / (Math.min(a, n) + .05),
              khac: tat !== s.backgroundColor, co: w0 === b.offsetWidth && h0 === b.offsetHeight });
    b.setAttribute('aria-pressed', cu[0]); b.classList.toggle('active', cu[1]); b.disabled = cu[2];
  }
  return JSON.stringify(ra);
})('THEME_')"""


@unittest.skipUnless(bocuc.CO_WEBKIT, "khong co WebKit2GTK / broadwayd – BO CUC CHUA DUOC KIEM")
class TestNutBat(unittest.TestCase):
    def test_nut_dang_bat_doc_duoc_ca_hai_theme(self):
        with ui_trang.ung_dung() as app:
            kq = bocuc.chay(app, [{"ten": t, "js": BAT.replace("THEME_", t), "cho_ms": 300} for t in ("light", "dark")])
        for khoa, ds in kq.items():
            self.assertIn("btn-follow", [d["nut"] for d in ds], khoa)
            self.assertEqual([d for d in ds if d["tp"] < 4.5 or not d["khac"] or not d["co"]], [], khoa)


# nút "Xoay tại chỗ" (29/12/2026): câu dài nhất vẫn đủ chữ, chữ đổi không đẩy gì, hộp hỏi hiện đủ dòng "Sát biên"
XT_DO = """(() => {
  if (liveSrc) { liveSrc.close(); liveSrc = null; }
  stopPoll(); ctlPlanPoll = () => {}; window.quyenLai = () => true; setPanel('ctl', false);
  const d = JSON.parse(JSON.stringify(live)); d.sta = Object.assign(d.sta || {}, { mode: 'IDLE', age_s: .1 });
  Object.assign(d.ctl, { lo_trinh: null, khoa: false, theo_doi: false, bat: true, duoc_phep: true });
  d.ctl.toc_do = { mm_s: 140, tran: 200, tran_md: 200, ly: '', min: 40, max: 300, buoc: 10, khoa: false };
  d.ctl.gia_toc = { acc: null, dec: 300, min: 100, max: 600, md: 300 };
  if (d.ctl.map_dung) d.ctl.map_dung.file = mapFile;
  if (d.ctl.phong) d.ctl.phong.chi_mo_phong = '';
  const p = $('ctl-xt-ly').closest('.tt-chu'), nut = $('ctl-xt-nut'), ra = [];
  for (const [cach, tay, ly] of [[252, true, ''], [1052, false, ''], [252, false, 'cách biên 252 mm, cần ≥ 350 mm (firmware cũ, cần bản 1.8.4-xoay)'],
      [1052, true, 'vật cản trên bản đồ cách 123 mm, cần ≥ 200 mm'], [-100, true, 'xe ngoài khung phòng hoặc trong hình cấm 1000 mm']]) {
    d.ctl.xoay_tay = { cach_mm: cach, vat_mm: null, min_mm: tay ? 200 : 350, tay, ly, max_do: 180, rad_s: 1.5 }; onLive(JSON.parse(JSON.stringify(d)));
    nut.scrollIntoView({ block: 'center' });
    ra.push([nut.disabled, p.textContent, p.scrollHeight <= p.clientHeight + 1 && p.scrollWidth <= p.clientWidth + 1,
             $('ctl-list').offsetTop, UiDo.kiem('#drawer')]);
  }
  d.ctl.xoay_tay = { cach_mm: 252, vat_mm: null, min_mm: 200, tay: true, ly: '', max_do: 36000, rad_s: 2.367,
    quay: { dat: 200, that: 135.6, tran: 200, min: 30, md: 86 } }; onLive(d); window.xtD = d;
  return JSON.stringify(ra);
})()"""


@unittest.skipUnless(bocuc.CO_WEBKIT, "khong co WebKit2GTK - GIAO DIEN CHUA KIEM")
class TestXoayTaiCho(unittest.TestCase):
    def test_nut_ly_do_hop_hoi(self):
        b = [{"ten": "nap", "js": DO_JS}]
        for gd in bocuc.GIAO_DIEN:
            b += [{"ten": "gd", "js": f"document.documentElement.setAttribute('data-theme', '{gd}'); 'ok'"},
                  {"ten": gd, "js": XT_DO, "cho_ms": 300, "anh": bocuc.anh("map_xoay_tai_cho_" + gd)},
                  {"ten": gd + " bam", "js": "$('ctl-xt-nut').click(); 'ok'", "cho_ms": 300},
                  {"ten": gd + " hoi", "js": "JSON.stringify([$('ctl-confirm').hidden, $('ctl-ask').textContent, UiDo.kiem()])",
                   "anh": bocuc.anh("map_xoay_tai_cho_hoi_" + gd)},
                  {"ten": "dong", "js": "ctlConfirmClose(); 'ok'"}]
        khung = [[360, 740], [430, 932], [1440, 900]]
        with ui_trang.ung_dung() as app:
            kq = bocuc.chay(app, b, khung=khung)
        for rong, _ in khung:
            for gd in bocuc.GIAO_DIEN:
                d = kq[rong, gd]
                self.assertIsInstance(d, list, (rong, gd, d))
                self.assertEqual([r[0] for r in d], [False, False, True, True, True], (rong, d))
                self.assertEqual([r[1:] for r in d if not r[2] or r[4]], [], rong)
                self.assertEqual(len({r[3] for r in d}), 1, (rong, d))
                an, chu, loi = kq[rong, gd + " hoi"]
                self.assertEqual((an, loi), (False, []), (rong, gd))
                self.assertIn("252 mm.\nTốc độ quay 136°/s (đặt 200, trần xe 200 mm/s)\nSát biên: nhìn quanh xe, ToF không dừng xe khi quay", chu)


# ô Tốc độ + acc / dec: trạng thái dài nhất vẫn đủ chữ, không đẩy nút xoay bên dưới; đang quay thì STOP thấy và bấm được dù ngăn kéo mở
GT_DO = """(() => {
  const d = xtD, ra = [], ds = ['ctl-v-note', 'ctl-v-tran', 'ctl-acc-note', 'ctl-acc-nhac', 'ctl-dec-note', 'ctl-dec-nhac', 'ctl-xw-note'];
  const ve = (t, g, ly) => { Object.assign(d.ctl.toc_do, t, { ly }); Object.assign(d.ctl.gia_toc, g); onLive(JSON.parse(JSON.stringify(d)));
    ra.push([ds.map(i => $(i).closest('.tt-chu')).filter(e => e.scrollWidth > e.clientWidth + 1 || e.scrollHeight > e.clientHeight + 1).map(e => e.textContent), $('ctl-xt-nut').offsetTop, UiDo.kiem('#drawer')]); };
  ve({}, {}, ''); ve({ mm_s: 300, tran: 300 }, { acc: 600, dec: 150 }, 'đang nghỉ giữa hai vòng'); ve({}, {}, '');
  $('ctl-xt-nut').scrollIntoView({ block: 'end' });
  return JSON.stringify(ra);
})()"""
QUAY_DO = """(() => {
  const d = xtD; d.sta.mode = 'RUN'; d.ctl.toc_do.ly = 'xe đang xoay tại chỗ'; d.ctl.toc_do.khoa = true;
  d.ctl.lo_trinh = { chay: true, quay: 36000, ngay: true, id: 9, diem: [], da_toi: 0, log: [], su_kien: [], so_vong: 1, vong: 1, ly_do: '', tam_dung: false };
  const ra = [];
  for (const p of ['ctl', '']) { setPanel(p, false); onLive(JSON.parse(JSON.stringify(d)));
    const b = $('noi-stop'), r = b.getBoundingClientRect(), tren = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
    ra.push([b.disabled, b === tren || b.contains(tren), r.left >= 0 && r.top >= 0 && r.right <= innerWidth && r.bottom <= innerHeight, $('ctl-xt-o').disabled && $('ctl-xw-o').disabled]); }
  return JSON.stringify(ra);
})()"""


@unittest.skipUnless(bocuc.CO_WEBKIT, "khong co WebKit2GTK - GIAO DIEN CHUA KIEM")
class TestTocDoGiaTocQuay(unittest.TestCase):
    def test_o_hop_hoi_va_stop(self):
        b = [{"ten": "nap", "js": DO_JS}, {"ten": "xt", "js": XT_DO, "cho_ms": 300}]
        hoi = "JSON.stringify([$('ctl-confirm').hidden, $('ctl-ask').textContent, UiDo.kiem()])"
        for gd in bocuc.GIAO_DIEN:
            b += [{"ten": "gd", "js": f"document.documentElement.setAttribute('data-theme', '{gd}'); setPanel('ctl', false); 'ok'", "cho_ms": 300},
                  {"ten": gd, "js": GT_DO, "cho_ms": 300, "anh": bocuc.anh("map_gia_toc_" + gd)},
                  {"ten": "v", "js": "ctlInfo.toc_do.tran = 200; ctlVGui(300); 'ok'", "cho_ms": 300},
                  {"ten": gd + " hoi v", "js": hoi, "anh": bocuc.anh("map_hoi_300_" + gd)},
                  {"ten": "q", "js": "ctlConfirmClose(); onLive(xtD); $('ctl-xt-o').value = '36000'; xtHoi(); 'ok'", "cho_ms": 300},
                  {"ten": gd + " hoi quay", "js": hoi, "anh": bocuc.anh("map_hoi_100_vong_" + gd)},
                  {"ten": "dong", "js": "ctlConfirmClose(); 'ok'", "cho_ms": 300}]
        b.append({"ten": "stop", "js": QUAY_DO, "cho_ms": 400, "anh": bocuc.anh("map_dang_quay")})
        khung = [[360, 740], [430, 932], [1440, 900]]
        with ui_trang.ung_dung() as app:
            kq = bocuc.chay(app, b, khung=khung)
        for rong, _ in khung:
            for gd in bocuc.GIAO_DIEN:
                d = kq[rong, gd]
                self.assertIsInstance(d, list, (rong, gd, d))
                self.assertEqual([[r[0], r[2]] for r in d], [[[], []]] * 3, (rong, gd))
                self.assertEqual(len({r[1] for r in d}), 1, (rong, d))
                for ten, chu in ((" hoi v", "150 mm ở 300 mm/s, so với 67 mm ở 200"), (" hoi quay", "100 vòng, ước tính khoảng 4 phút 26 giây.\nToF KHÔNG dừng xe khi đang quay")):
                    an, hoi_chu, loi = kq[rong, gd + ten]
                    self.assertEqual((an, loi), (False, []), (rong, gd + ten))
                    self.assertIn(chu, hoi_chu)
            self.assertEqual(kq[rong, "stop"], [[False, True, True, True]] * 2, rong)


# thẻ thông số: hai cột, "Đặt" thẳng hàng ô số, cao gọn, không nhảy khi trạng thái đổi
THE_SO = """(() => {
  const R = e => e.getBoundingClientRect(), d = xtD, the = [...document.querySelectorAll('.ctl-cot > .tt')];
  const do1 = () => the.map(t => { const nut = [...t.querySelectorAll('.tt-phai button')], o = t.querySelector('input[type=number]'), r = R(t), chu = t.querySelector('.tt-chu');
    return { cao: Math.round(r.height), trai: Math.round(R(t.querySelector('.tt-trai')).width / r.width * 100), nut: nut.map(b => Math.round(R(b).height)), rong: new Set(nut.map(b => Math.round(R(b).width))).size,
      thang: Math.abs(R(nut[nut.length - 1]).bottom - R(o).bottom) <= 1 && (nut.length < 2 || Math.abs(R(nut[1]).top - R(o).top) <= 1),
      trong: chu.textContent.trim().length > 3, nghieng: getComputedStyle(chu).fontStyle }; });
  const loi = [], ra = [];
  const ve = f => { f(); onLive(JSON.parse(JSON.stringify(d))); ra.push(do1()); loi.push(...UiDo.kiem('#drawer'), ...UiDo.trong('.ctl-cot')); };
  const t0 = JSON.stringify([d.ctl.toc_do, d.ctl.gia_toc]);
  ve(() => { d.sta.mode = 'IDLE'; d.ctl.toc_do.ly = ''; });
  ve(() => { Object.assign(d.ctl.toc_do, { mm_s: 300, tran: 300 }); Object.assign(d.ctl.gia_toc, { acc: 600, dec: 150 }); });
  ve(() => { d.ctl.toc_do.ly = 'đang nghỉ giữa hai vòng'; d.ctl.toc_do.khoa = true; });
  const [a, b] = JSON.parse(t0); d.ctl.toc_do = a; d.ctl.gia_toc = b; onLive(JSON.parse(JSON.stringify(d)));
  $('ctl-cho').scrollIntoView({ block: 'start' });
  return JSON.stringify({ ra, loi, dv: [...document.querySelectorAll('.ctl-cot .tt-ten > span')].map(e => e.textContent.trim()) });
})()"""


@unittest.skipUnless(bocuc.CO_WEBKIT, "khong co WebKit2GTK - GIAO DIEN CHUA KIEM")
class TestTheThongSo(unittest.TestCase):
    def test_mot_kieu_the(self):
        b = [{"ten": "nap", "js": DO_JS}, {"ten": "xt", "js": XT_DO, "cho_ms": 300}]
        for gd in bocuc.GIAO_DIEN:
            b += [{"ten": "gd", "js": f"document.documentElement.setAttribute('data-theme', '{gd}'); setPanel('ctl', false); 'ok'", "cho_ms": 300},
                  {"ten": gd, "js": THE_SO, "cho_ms": 200, "anh": bocuc.anh("the_so_tren_" + gd)},
                  {"ten": "x", "js": "$('ctl-dec-o').closest('.tt').scrollIntoView({ block: 'start' }); 'ok'", "cho_ms": 200},
                  {"ten": "a", "js": "'ok'", "anh": bocuc.anh("the_so_duoi_" + gd)}]
        khung = [[360, 740], [430, 932], [1440, 900]]
        with ui_trang.ung_dung() as app:
            kq = bocuc.chay(app, b, khung=khung)
        for rong, _ in khung:
            for gd in bocuc.GIAO_DIEN:
                d, o = kq[rong, gd], (rong, gd)
                self.assertIsInstance(d, dict, (o, d))
                self.assertEqual(d["loi"], [], o)
                self.assertEqual(len(d["dv"]), 7, o)
                for lan in d["ra"]:
                    self.assertEqual(len(lan), 8, o)
                    for k, t in enumerate(lan):
                        self.assertTrue(105 <= t["cao"] <= 135, (o, k, t))
                        self.assertTrue(60 <= t["trai"] <= 74, (o, k, t))
                        self.assertTrue(min(t["nut"]) >= 40 and t["rong"] == 1 and t["thang"] and t["trong"], (o, k, t))
                        self.assertEqual((t["nghieng"], len(t["nut"])), ("italic", 1 if k == 7 else 2), (o, k))
                    self.assertEqual([t["cao"] for t in lan], [t["cao"] for t in d["ra"][0]], o)        # trạng thái đổi: thẻ không nhảy


# MỐC / LOOP TOUR: ngay dưới hai nút chạy, cùng hàng, cùng cột và bề rộng; chế độ quét thì cả hai bị khoá
MOC_LOOP = """(() => {
  const r = i => { const b = (typeof i === 'string' ? $(i) : i).getBoundingClientRect(); return [b.left, b.top, b.width, b.height].map(Math.round); };
  const xem = () => ({ nut: ['ctl-run', 'ctl-tiep', 'ctl-pick', 'ctl-loop'].map(i => r($(i).closest('.hd-dau') || $(i))), note: r('ctl-loop-note'), vong: r('ctl-vong-row'),
    ly: r('ctl-tiep-ly'), duoi: r('ctl-clear')[1], loi: UiDo.kiem('#drawer') });
  $('ctl-clear').scrollIntoView({ block: 'end' });
  $('ctl-vong-row').hidden = true;
  const ra = { tat: xem() };
  const c = [...document.querySelector('.ctl-cot').children].filter(e => e.offsetHeight);
  ra.trong = Math.max(...c.slice(1).map((e, i) => e.offsetTop - c[i].offsetTop - c[i].offsetHeight));
  const khoa = i => !!$(i).closest('[inert]');
  qKhoaUi(true); ra.quet = [khoa('ctl-pick'), khoa('ctl-loop')];
  qKhoaUi(false); ra.thoi = [khoa('ctl-pick'), khoa('ctl-loop')];
  $('ctl-vong-row').hidden = false; ra.bat = xem();
  return JSON.stringify(ra);
})()"""


@unittest.skipUnless(bocuc.CO_WEBKIT, "khong co WebKit2GTK - GIAO DIEN CHUA KIEM")
class TestMocLoopTour(unittest.TestCase):
    def test_vi_tri_va_khoa_khi_quet(self):
        b = [{"ten": "nap", "js": DO_JS}, {"ten": "xt", "js": XT_DO, "cho_ms": 300}]
        for gd in bocuc.GIAO_DIEN:
            b += [{"ten": "gd", "js": f"document.documentElement.setAttribute('data-theme', '{gd}'); setPanel('ctl', false); 'ok'", "cho_ms": 300},
                  {"ten": gd, "js": MOC_LOOP, "cho_ms": 300, "anh": bocuc.anh("map_moc_loop_" + gd)}]
        khung = [[360, 740], [430, 932], [1440, 900]]
        with ui_trang.ung_dung() as app:
            kq = bocuc.chay(app, b, khung=khung)
        for rong, _ in khung:
            for gd in bocuc.GIAO_DIEN:
                d, o = kq[rong, gd], (rong, gd)
                self.assertEqual((d["quet"], d["thoi"]), ([True, True], [False, False]), o)
                self.assertLessEqual(d["trong"], 12, o)                      # chỗ cũ không để lại khoảng trống
                for k in ("tat", "bat"):
                    run, tiep, moc, loop = d[k]["nut"]
                    self.assertEqual(d[k]["loi"], [], o)
                    self.assertEqual((moc[0], moc[2], loop[0], loop[2]), (run[0], run[2], tiep[0], tiep[2]), o)
                    self.assertEqual(moc[1], loop[1], o)
                    ly = d[k]["ly"][1] + d[k]["ly"][3]
                    self.assertTrue(ly <= moc[1] <= ly + 16, (o, d[k]))
                    self.assertGreaterEqual(d[k]["note"][1], moc[1] + moc[3], o)
                self.assertGreaterEqual(d["bat"]["vong"][1], d["bat"]["note"][1] + d["bat"]["note"][3], o)
                self.assertGreaterEqual(d["bat"]["duoi"], d["bat"]["vong"][1] + d["bat"]["vong"][3], o)


@unittest.skipUnless(bocuc.CO_WEBKIT, "khong co WebKit2GTK - GIAO DIEN CHUA KIEM")
class TestThoatBien(unittest.TestCase):
    """"Ra khỏi biên": khối nút trong thẻ Điều khiển, quạt trên bản đồ, hộp hỏi (xe cách biên +x 179 mm)."""

    def test_nut_quat_hop_hoi_360_1440(self):
        b = [{"ten": "nap", "js": DO_JS}, {"ten": "cho", "js": "'ok'", "cho_ms": 1500}]
        for gd in bocuc.GIAO_DIEN:
            b.append({"ten": "gd", "js": f"document.documentElement.setAttribute('data-theme', '{gd}'); draw(); 'ok'"})
            b.append({"ten": "mo", "js": "ctlConfirmClose(); setPanel('ctl', false); 'ok'", "cho_ms": 400})
            b.append({"ten": f"{gd} the", "js": "JSON.stringify(UiDo.kiem('#drawer'))", "anh": bocuc.anh(f"thoat_{gd}_the")})
            b.append({"ten": f"{gd} nut", "js": "JSON.stringify([$('ctl-thoat').hidden, $('ctl-thoat-ly').textContent])"})
            b.append({"ten": f"{gd} vat", "js": "(() => { const p = $('ctl-thoat-ly'); ctlInfo.thoat.di = 'VAT'; tbRender();"
                      " return JSON.stringify([p.textContent, p.scrollWidth <= p.clientWidth && p.scrollHeight <= p.clientHeight + 1,"
                      " $('ctl-thoat-nut').disabled, UiDo.kiem('#drawer')]); })()"})
            b.append({"ten": "hoi", "js": "setPanel('', false); ctlInfo.thoat.di = 'OK'; ctlLocked = false; ctlInfo.khoa = false; ctlInfo.thoat.khoa = '';"
                                          " view.scale = scale = .3; view.panX = 1000; view.panY = 115; tbHoi(); draw(); 'ok'"})
            b.append({"ten": f"{gd} hoi", "js": "JSON.stringify([$('ctl-confirm').hidden, UiDo.kiem()])",
                      "anh": bocuc.anh(f"thoat_{gd}_hoi")})
            b.append({"ten": "menu", "js": "ctlConfirmClose(); setPanel('show', false); $('non-kieu').hidden = true; $('non-gear').click();"
                                           " $('non-kieu').scrollIntoView({ block: 'center' }); 'ok'", "cho_ms": 300})
            b.append({"ten": f"{gd} menu", "js": "JSON.stringify(UiDo.kiem('#drawer'))", "anh": bocuc.anh(f"thoat_{gd}_menu")})
        with ui_trang.ung_dung(xe=(1176, 115, -2579)) as app:
            webapp = ui_trang.webapp
            cu, webapp.CTL.khoa = webapp.CTL.khoa, False
            try:
                kq = bocuc.chay(app, b)
            finally:
                webapp.CTL.khoa = cu
        for (rong, ten), v in kq.items():
            if ten.endswith((" the", " menu")):
                self.assertEqual(v, [], (rong, ten))
            elif ten.endswith(" nut"):
                self.assertFalse(v[0], (rong, v))
                self.assertIn("Đi thẳng khoảng", v[1])
            elif ten.endswith(" vat"):                                            # có vật cản phía trước: câu dài nhất
                self.assertRegex(v[0], r"^Khoá: có vật cản phía trước · xoay tay mũi xe về -?\d+°$", rong)
                self.assertEqual(v[1:], [True, True, []], (rong, ten))
            elif ten.endswith(" hoi"):
                self.assertEqual(v, [False, []], (rong, ten))


# Không vùng trống ở 390 / 1280 (thẻ gập như lúc mở và bung hết); thông báo nổi không đẩy gì, không che PAUSE / STOP
THANH_DUOI = """(function (chu) { if (liveSrc) { liveSrc.close(); liveSrc = null; } stopPoll();
  document.querySelectorAll('#status-bar > span:not(.sep)').forEach(e => { e.textContent = chu; });
  return JSON.stringify(document.getElementById('noi-stop').getBoundingClientRect().top); })(%s)"""
NOI_BAO_DO = """(function () {
  const o = [...document.querySelectorAll('#noi-bao .nb-o')].filter(e => e.getClientRects().length);
  const r = document.getElementById('noi-bao').getBoundingClientRect(), l = document.getElementById('noi-lenh').getBoundingClientRect();
  return JSON.stringify({ n: o.length, loi: o.map(e => e.classList.contains('nb-loi')), tren_lenh: r.bottom <= l.top, trong: r.left >= 0 && r.right <= innerWidth && r.top >= 0 });
})()"""


@unittest.skipUnless(bocuc.CO_WEBKIT, "khong co WebKit2GTK / broadwayd – BO CUC CHUA DUOC KIEM")
class TestKhongVungTrong(unittest.TestCase):
    def test_moi_the_390_1280(self):
        b = [{"ten": "nap", "js": DO_JS, "cho_ms": 1200}]
        for mo in (0, 1):
            for p in dom.PANELS:
                b += [{"ten": "mo", "js": ui_trang.MO_THE % repr(p) if mo else f"setPanel('{p}', false); 'ok'", "cho_ms": 400},
                      {"ten": f"{p} {mo}", "js": "JSON.stringify(UiDo.trong().concat(UiDo.kiem()))", "anh": bocuc.anh(f"map_trong_{p}_{mo}")}]
        b += [{"ten": "vt0", "js": "setPanel('ctl', false); JSON.stringify(UiDo.vi_tri('#main-row'))"},
              {"ten": "nb", "js": "tinBao('Đã ghi: ' + 'tag 5 x 1355 y 537; '.repeat(6)); qBao('không gửi được: ' + 'xe đang chạy '.repeat(9)); 'ok'", "cho_ms": 200},
              {"ten": "vt1", "js": "JSON.stringify(UiDo.vi_tri('#main-row'))"},
              {"ten": "sb0", "js": THANH_DUOI % "'—'"}, {"ten": "sb1", "js": THANH_DUOI % "'chữ trạng thái rất dài '.repeat(4)", "cho_ms": 200},
              {"ten": "nb_do", "js": NOI_BAO_DO, "anh": bocuc.anh("map_noi_bao")}]
        with ui_trang.ung_dung() as app:
            kq = bocuc.chay(app, b, khung=[[390, 800], [1280, 800]])
        for rong in (390, 1280):
            self.assertEqual({k: v for (r, k), v in kq.items() if r == rong and k[-2:] in (" 0", " 1") and v}, {}, rong)
            self.assertTrue(kq[rong, "vt0"])
            self.assertEqual(kq[rong, "vt0"], kq[rong, "vt1"], rong)
            if rong <= 600:                                                      # màn rộng: thanh dưới tự xuống hàng, giữ như cũ
                self.assertEqual(kq[rong, "sb0"], kq[rong, "sb1"], rong)
            self.assertEqual(kq[rong, "nb_do"], {"n": 2, "loi": [False, True], "tren_lenh": True, "trong": True}, rong)


if __name__ == "__main__":
    unittest.main()
