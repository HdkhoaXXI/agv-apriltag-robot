# -*- coding: utf-8 -*-
"""Chuẩn UI (docs/UI_GUIDE.md) đo trên trang THẬT dựng bằng WebKit: 360 / 1440 px, sáng / tối.

Bỏ qua nếu máy không có WebKit2GTK + broadwayd (khi đó giao diện CHƯA được kiểm)."""
import json
import os
import sys
import unittest

import test_js_dom as dom                                    # PANELS, đường dẫn
import ui_trang

sys.path.append(os.path.join(os.path.dirname(dom.PI_MAP), "tools", "uitest"))
import bocuc                                                 # noqa: E402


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


def buoc_kiem():
    b = [{"ten": "nap", "js": bocuc.doc_js()}]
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
        b.append({"ten": "nap khoi", "js": NAP, "cho_ms": 700})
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
        b.append({"ten": "nap lai", "js": f"location.reload(); 'ok'", "cho_ms": 1800})
        b.append({"ten": "nap", "js": bocuc.doc_js()})
        b.append({"ten": "mo", "js": f"setPanel('{p}', false); 'ok'", "cho_ms": 400})
        b.append({"ten": f"vt1 {p}", "js": "if (liveSrc) { liveSrc.close(); liveSrc = null; } stopPoll();"
                                          " JSON.stringify(UiDo.vi_tri('#drawer'))"})
        b.append({"ten": "dai", "js": ui_trang.DAI, "cho_ms": 400})
        b.append({"ten": f"vt2 {p}", "js": "JSON.stringify(UiDo.vi_tri('#drawer'))"})
        b.append({"ten": f"dai {p}", "js": "JSON.stringify(UiDo.kiem('#drawer'))"})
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
    const o = [...li.children].slice(0, 4), r = li.getBoundingClientRect();
    return { cao: Math.round(r.height), tt: li.children[5].textContent,
             lech: Math.round(Math.max(...o.map(giua)) - Math.min(...o.map(giua))),
             tran: Math.round(Math.max(...o.map(e => e.getBoundingClientRect().right)) - r.right),
             ten: Math.round(o[0].getBoundingClientRect().width) };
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


# PAUSE / STOP cố định: nhìn thấy và KHÔNG bị gì che, kể cả ngăn kéo / hộp hỏi / hộp xác nhận / lớp phủ đang mở
NOI = """(function () {
  if (liveSrc) { liveSrc.close(); liveSrc = null; }
  stopPoll();
  const xem = () => ['noi-pause', 'noi-stop'].map(id => {
    const b = document.getElementById(id), r = b.getBoundingClientRect();
    const tren = r.width ? document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2) : null;
    return { hien: r.width >= 44 && r.height >= 32 && r.top >= 0 && r.bottom <= innerHeight && r.right <= innerWidth,
             tren: tren === b };
  });
  const ra = {};
  // thanh "đang xem map khác" (tên dài) cùng hiện: không được đẩy nút ra ngoài màn hình
  mapFile = 'khac.json';
  mapData.name = 'Phòng thử mặc định (bản sao 12) rất dài';
  ctlRender();
  const tk = document.getElementById('map-khac').getBoundingClientRect();
  ra.thanh = { hien: tk.height > 0 && tk.right <= innerWidth, loi: UiDo.kiem('#map-khac') };
  setPanel('', false); ra.dong = xem();
  setPanel('ctl', false); ra.ngan_keo = xem();
  setPanel('', false);
  phXacNhan({ phien: 'p', ten_room: 'phong_thu_mac_dinh_sao_12', ma: 'abcd1234', n_tag: 12, n_tag_yaml: 7,
              ten_map: 'Phòng thử mặc định (bản sao 12) rất dài', });
  ctlAsk('Đi tới điểm a, ô (1, 1)?', 'Gửi GOTO', 'duoi', () => {});
  ra.hop = xem();
  document.getElementById('tk-busy').hidden = false; ra.phu = xem();
  document.getElementById('tk-busy').hidden = true;
  return JSON.stringify(ra);
})()"""


@unittest.skipUnless(bocuc.CO_WEBKIT, "khong co WebKit2GTK / broadwayd – BO CUC CHUA DUOC KIEM")
class TestNutNoi(unittest.TestCase):
    def test_pause_stop_luon_hien_o_man_hep(self):
        with ui_trang.ung_dung() as app:
            kq = bocuc.chay(app, [{"ten": "nap", "js": bocuc.doc_js()},
                                  {"ten": "noi", "js": NOI, "cho_ms": 400, "anh": bocuc.anh("map_noi_hop")}])
        for rong in (360, 1440):
            self.assertEqual(kq[rong, "noi"].pop("thanh"), {"hien": True, "loi": []}, rong)
        hep = kq[360, "noi"]
        for khi, ds in hep.items():
            self.assertEqual(ds, [{"hien": True, "tren": True}] * 2, khi)
        self.assertFalse(any(d["hien"] for d in kq[1440, "noi"]["dong"]))     # màn rộng: nút trong thẻ Điều khiển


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


if __name__ == "__main__":
    unittest.main()
