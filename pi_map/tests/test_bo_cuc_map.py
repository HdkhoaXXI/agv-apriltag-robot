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
  thu('chon o pose', () => { ['ctl-px', 'ctl-py'].forEach(i => { o(i).value = ''; }); vttChonDat(true); }, () => ong([3, 2]),
      () => [o('ctl-px').value, o('ctl-py').value, vttChoose], () => vttChonDat(false));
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
  vttChonDat(true); const p = mmToCanvas(0, 300);
  cham('touchstart', [p]); cham('touchend', []); ra.tren_hinh = [vttChoose, selectedIdx]; vttChonDat(false);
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
            self.assertEqual((ra.pop("ve_chan"), ra.pop("hinh_chan"), ra.pop("tren_hinh")), (0, 0, [False, -1]), rong)
            self.assertEqual({k: v["cham"]["kq"] for k, v in ra.items()},
                             {"moc": [[3, 2]], "chon o pose": [str(x), str(y), False], "dat tag": ["+x", "500", False],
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


if __name__ == "__main__":
    unittest.main()
