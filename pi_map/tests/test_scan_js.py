# -*- coding: utf-8 -*-
"""Mục "Lộ trình dò tag" + nút SCAN (`static/quet.js`, `static/quet_sua.js`) chạy trong V8 với DOM giả, cùng
`phong.js` (hộp hỏi CHUNG `hoiMo`) và `map.js` (`tkLenhHang`, `draw`).

2.4.0 (người dùng yêu cầu 2026-12-19): KHÔNG còn hộp nổi "Soát bản đồ trước khi quét" – danh sách điểm dò nằm
trong mục gập / mở của thẻ Điều khiển, HÌNH vẽ trên bản đồ chính (`drawQuetLo`), và thước đo là ĐỘ PHỦ TƯỜNG
(không dùng bảng tag / ID / toạ độ tag). Hộp lệnh nạp (C2) và TAGOK vẫn dùng hộp hỏi chung.

Lỗi 2.3.0 (giữ test hồi quy): bấm SCAN, nút xám ~2 s rồi không thấy gì (lỗi dựng giao diện bị nuốt)."""
import json
import unittest
from pathlib import Path

import test_js_dom as dom

EXTRA = r"""
El.prototype.append = function () { for (var i = 0; i < arguments.length; i++) {
  var c = arguments[i]; if (c === null || c === undefined) continue;
  if (typeof c === "string") c = { tagName: "#text", _text: c, children: [], hidden: false };
  if (c.__frag) { for (var k = 0; k < c.children.length; k++) this.children.push(c.children[k]); } else this.children.push(c); } };
El.prototype.replaceChildren = function () { this.children = []; this._text = ""; this.append.apply(this, arguments); };
El.prototype.removeAttribute = function (k) { delete this.attrs[k]; };
El.prototype.scrollIntoView = function () { this.__cuon = true; };
document.createDocumentFragment = function () { var f = new El("frag"); f.__frag = true; return f; };
document.createElementNS = function (ns, t) { return new El(t); };
function __txt(e) { if (!e) return ""; var s = e._text || ""; (e.children || []).forEach(function (c) { s += " " + __txt(c); }); return s; }
var __reply = {}, __calls = [];
fetch = function (url, opt) {
  __calls.push(url);
  var r = __reply[url];
  if (typeof r === "function") r = r(opt && opt.body ? JSON.parse(opt.body) : {});
  if (r === undefined) r = { ok: false, ma_loi: "?", info: "khong co tra loi gia cho " + url };
  return Promise.resolve({ status: 200, json: function () { return Promise.resolve(r); } });
};
function __all(e, f, out) { out = out || []; if (!e) return out; if (f(e)) out.push(e);
  (e.children || []).forEach(function (c) { __all(c, f, out); }); return out; }
function __cls(e) { return (e.className || (e.attrs && e.attrs["class"]) || ""); }
function __muc() { return document.getElementById("quet-lo-than"); }
function __btn(txt, n) { var l = __all(__muc(), function (e) { return e.tagName === "BUTTON" && e._text === txt; });
  return l[n || 0]; }
function __click(txt, n) { var b = __btn(txt, n); if (!b) throw new Error("khong co nut " + txt); b.fire("click", {}); }
function __rows() { return __all(__muc(), function (e) { return /quet-hang/.test(__cls(e)) && e.attrs && e.attrs["data-k"] !== undefined; }); }
function __clickAria(lbl) { var e = __all(__muc(), function (x) { return x.tagName === "BUTTON" && x.attrs && x.attrs["aria-label"] === lbl; })[0];
  if (!e) throw new Error("khong co nut " + lbl); e.fire("click", {}); }
function __byLabel(lbl) { return __all(__muc(), function (e) { return e.attrs && e.attrs["aria-label"] === lbl; })[0]; }
function ctlReady() { return true; }
// thẻ + mục giả để đo lớp khoá CHUNG của chế độ quét (qKhoaUi); các selector khác giữ nguyên hàm cũ
var __panelsGia = ["map", "obst", "tag", "show", "v4l2", "sim", "ctl", "evt"].map(function (p) {
  var e = new El("div"); e.dataset.panel = p; return e; });
var __ctlPanel = __panelsGia[6], __cot = new El("div");
var __gr = ["ctl-nhom-dau", "quet-nhom", "quet-lo-nhom", "ctl-nhom-vtt", "ctl-nhom-cuoi"].map(function (id) {
  var e = new El("div"); e.id = id; return e; });
__ctlPanel.querySelectorAll = function (sel) { return sel === ".group" ? __gr : []; };
__ctlPanel.querySelector = function (sel) { return sel === ".ctl-cot" ? __cot : null; };
var __qsaCu = document.querySelectorAll, __qsCu = document.querySelector;
document.querySelectorAll = function (sel) { return sel === ".drawer .panel" ? __panelsGia : __qsaCu.call(document, sel); };
document.querySelector = function (sel) { return sel === '.panel[data-panel="ctl"]' ? __ctlPanel : __qsCu.call(document, sel); };
function __inert() { var r = {}; __panelsGia.forEach(function (p) { r["the:" + p.dataset.panel] = !!p.inert; });
  __gr.forEach(function (g) { r["nhom:" + g.id] = !!g.inert; });
  r["cot"] = !!__cot.inert; r["stop"] = !!document.getElementById("ctl-stop").inert;
  r["stop_hep"] = !!document.getElementById("noi-stop").inert;
  r["pause_hep"] = !!document.getElementById("noi-pause").inert; return r; }
var navigator = { clipboard: { writeText: function () { return Promise.resolve(); } } };
"""

TT = {"ok": True, "pha": "NGHI", "khoi_dong_lai": False, "ban_do": {"file": "p.json", "name": "P"}, "da_xac_nhan": False,
      "xac_nhan": None, "xe": {"scan_ev": None, "scan_cfg": None}, "dieu_kien": {"ok": False, "ly_do": ["Chưa có bản xác nhận"]},
      "fw_quet_tren_xe": False, "ket_qua": None, "nap_lai": None, "buoc": [], "phien": None, "tien_do": None}


def cell(i, j, huong):
    x, y = -1510 + 250 * i + 125, -1000 + 250 * j + 125
    return {"i": i, "j": j, "x_mm": x, "y_mm": y, "huong": huong}


TUONG = [[-1522, -1577], [1355, -1577], [1355, 1805], [-1522, 1805]]


def doan(n, dem):
    """n đoạn tường giả nằm trên tường +x, số điểm phủ lấy theo `dem` (lặp lại)."""
    ds = []
    for k in range(n):
        y = -1577 + k * 250
        ds.append({"x1": 1355, "y1": y, "x2": 1355, "y2": y + 250, "n": dem[k % len(dem)],
                   "mau": "xanh" if dem[k % len(dem)] >= 2 else ("vang" if dem[k % len(dem)] else "do")})
    return ds


DOAN = doan(6, [2, 2, 1, 0, 2, 2])
PV = {"ok": True, "ban_do": {"file": "p.json", "name": "Phòng thử"}, "phong": {"ten": "phong_thu", "ten_goi_y": "p", "da_xuat": True},
      "ma_khung": "5b819dc3", "bao": {"x_min_mm": -1510, "x_max_mm": 1240, "y_min_mm": -2250, "y_max_mm": 1750}, "so_hinh": 1,
      "hinh_cam": [{"x_min_mm": 240, "x_max_mm": 1240, "y_min_mm": 1000, "y_max_mm": 1750}], "tuong": TUONG,
      "ke_hoach": {"diem": [cell(5, 2, []), cell(6, 3, [0, 45, 90]), cell(4, 3, [90, 135, 180]),
                            cell(4, 1, [180, -135, -90]), cell(6, 1, [-90, -45, 0]), cell(5, 2, [])],
                   "so_vong": 2, "dung_ms": 3000},
      "ma_quet": "aaaa0001", "loi": [], "loi_diem": {}, "canh_bao": [],
      "o_canh": 1, "goc_quet": {"tong_deg": 360.0, "ho": []},
      "chi_tiet": [{}, {"0": [0, 1, 4], "45": [], "90": [2]}, {}, {}, {}, {}],
      "camera": {"x_mm": 126, "y_mm": 0, "yaw_deg": 0, "fov_x_deg": 46.6, "d_min_mm": 500, "d_max_mm": 2500},
      "doan": DOAN,
      "phu_tuong": {"dai_mm": 1500.0, "phan_tram": 66.7, "phan_tram_1": 83.3, "n_do": 1, "n_vang": 1, "n_xanh": 4,
                    "dai_do_mm": 250.0},
      "goi_y": [{"i": 6, "j": 5, "huong": 45, "n_moi": 2}], "uoc_luong_s": 196}

# trả lời giả của máy chủ cho /xem_truoc: không kèm kế hoạch -> sinh MẪU 4 GÓC quanh ô gốc 5;2 theo `o_canh`;
# có kế hoạch -> kiểm luật ô như firmware (i > 9 hoặc j > 6 là sai), mã quét + tổng góc quét đổi theo kế hoạch
SERVER = r"""
__reply["/api/quet/xem_truoc"] = function (b) {
  var pv = JSON.parse(JSON.stringify(__PV)), kh = b.ke_hoach;
  if (!kh) {                                                  // mẫu 4 góc (như lo_trinh_quet.sinh)
    var k = Math.max(1, Math.min(3, Number(b.o_canh) || 1)), g = [5, 2];
    var lech = [[1, 1], [-1, 1], [-1, -1], [1, -1]], cung = [[0, 45, 90], [90, 135, 180], [180, -135, -90], [-90, -45, 0]];
    var ds = [{ i: g[0], j: g[1], huong: [] }];
    lech.forEach(function (d, t) { ds.push({ i: g[0] + d[0] * k, j: g[1] + d[1] * k, huong: cung[t].slice() }); });
    ds.push({ i: g[0], j: g[1], huong: [] });
    ds.forEach(function (d) { d.x_mm = -1510 + 250 * d.i + 125; d.y_mm = -1000 + 250 * d.j + 125; });
    pv.ke_hoach = { diem: ds, so_vong: 2, dung_ms: 3000 };
    pv.o_canh = k;
    pv.ma_quet = "deXuat" + k;
    return pv;
  }
  var ds = kh.diem.map(function (d) { return { i: d.i, j: d.j, x_mm: -1510 + 250 * d.i + 125, y_mm: -1000 + 250 * d.j + 125, huong: d.huong }; });
  if (ds.length >= 2) { ds[ds.length - 1].i = ds[0].i; ds[ds.length - 1].j = ds[0].j; ds[ds.length - 1].huong = []; }
  pv.ke_hoach = { diem: ds, so_vong: kh.so_vong, dung_ms: kh.dung_ms };
  pv.ma_quet = "q" + JSON.stringify(ds.map(function (d) { return [d.i, d.j, d.huong]; })).length + "_" + ds.length;
  pv.loi = []; pv.loi_diem = {};
  ds.forEach(function (d, k) { if (d.i > 9 || d.j > 6) { pv.loi.push("điểm " + k + ": ô (" + d.i + ";" + d.j + ") không lập đường được theo luật firmware");
    pv.loi_diem[String(k)] = ["ô (" + d.i + ";" + d.j + ") không lập đường được theo luật firmware"]; } });
  pv.chi_tiet = ds.map(function (d, k) { return k === 1 ? __PV.chi_tiet[1] : {}; });
  var ne = ds.filter(function (d) { return (d.huong || []).length; }).length;     // 4 góc đủ hướng -> 360°
  pv.goc_quet = ne >= 4 ? { tong_deg: 360, ho: [] } : { tong_deg: 90 * ne, ho: [[-157, -113]] };
  return pv;
};
"""


@unittest.skipIf(dom.MiniRacer is None, "khong co py_mini_racer (pip install mini-racer) – JS CHUA KIEM")
class TestScanJs(unittest.TestCase):
    def setUp(self):
        self.c = dom.TestTrangTrongV8.ctx(dom.TestTrangTrongV8())
        self.c.eval(EXTRA)
        self.c.eval(dom.dom_phong())                          # hoiMo / hoiMoManHep thật của trang
        self.c.eval("var __PV = %s;" % json.dumps(PV))
        self.c.eval(SERVER)
        self.c.eval("var __TT = %s; var __dangQuet = false;" % json.dumps(TT))
        self.c.eval("""var __che = false;
            __reply["/api/quet/che_do"] = function (b) {
              if (!b.bat && __dangQuet) return { ok: false, ma_loi: "DANG_SCAN", info: "Đang SCAN: bấm TAGOK trước" };
              __che = b.bat === true;
              return Object.assign({ ok: true }, __TT, { che_do_quet: __che || __dangQuet });
            };
            __reply["/api/quet"] = function () { return Object.assign({}, __TT, { che_do_quet: __che || __dangQuet }); };""")
        self.c.eval(dom._doc("static", "quet_sua.js"))
        self.c.eval(dom._doc("static", "quet.js"))
        self.run_async("qLay()")

    def dat_tt(self, **kw):
        """Đổi /api/quet mà vẫn giữ cờ chế độ quét do "máy chủ" giả nhớ."""
        self.c.eval("__TT = Object.assign({}, __TT, %s);" % json.dumps(kw))
        if "pha" in kw:
            self.c.eval("__dangQuet = %s;" % ("true" if kw["pha"] == "DANG_QUET" else "false"))

    def reply(self, url, obj):
        self.c.eval("__reply[%s] = %s;" % (json.dumps(url), json.dumps(obj)))

    def run_async(self, expr):
        self.c.eval("var __done = false; (%s).then(function () { __done = true; }, function (e) { __done = String(e); });" % expr)
        return self.pump()

    def pump(self):
        for _ in range(60):
            self.c.eval("1")                                  # nhả hàng đợi vi tác vụ
            if self.c.eval("__done") is not False:
                break
        return self.c.eval("__done")

    def pump_cho(self):
        """Chờ lần hỏi máy chủ đang treo của khung sửa điểm."""
        return self.run_async("qEdHienTai.cho")

    def j(self, expr):
        return json.loads(self.c.eval("JSON.stringify(%s)" % expr))

    def text(self, id_):
        return self.c.eval('__txt(document.getElementById("%s"))' % id_)

    def muc(self):
        return self.c.eval("__txt(__muc())")

    def hop_mo(self):
        """Hộp hỏi chung đang hiện? (DOM giả không tự đặt `hidden`, nên xét theo hàng nút)"""
        return not self.c.eval('document.getElementById("hoi-hop").hidden') \
            and self.c.eval('document.getElementById("hoi-nut").children.length') > 0

    def nut_hop(self):
        return self.j('document.getElementById("hoi-nut").children.map(function (b) { return b._text; })')

    def bam_hop(self, nhan):
        self.c.eval('(function () { var bs = document.getElementById("hoi-nut").children;'
                    ' for (var i = 0; i < bs.length; i++) if (bs[i]._text === %s) { bs[i].fire("click", {}); return; }'
                    ' throw new Error("khong co nut " + %s); })()' % (json.dumps(nhan), json.dumps(nhan)))

    def mo(self):
        """Bấm SCAN: mở mục "Lộ trình dò tag" và nạp khung sửa điểm."""
        self.run_async("qBam()")
        self.assertTrue(self.c.eval('document.getElementById("quet-lo-nhom").open'))
        self.assertTrue(self.c.eval("!!qEdHienTai"), "chưa dựng được khung sửa điểm")

    def chot(self):
        """Gửi ngay lần kiểm đang chờ (thay cho bộ hẹn giờ 250 ms) và chờ trả lời."""
        self.run_async("qEdHienTai.chot()")

    def diem(self):
        return self.j("qEdHienTai.diem")

    def loi_xn(self):
        """Chữ đỏ (role="alert") ngay dưới nút "Xác nhận & tạo lệnh nạp"; "" nếu không có."""
        return self.c.eval('__all(__muc(), function (e) { return e.attrs && e.attrs["role"] === "alert"'
                           ' && /err/.test(__cls(e)); }).map(__txt).join(" ")')

    def plan(self):
        return self.j("qEdHienTai.plan()")

    def ops(self):
        """Các nét vẽ của lần draw() gần nhất: [[loại, màu, alpha, dày, đường]]"""
        self.c.eval("draw();")
        return self.j("__ctx.__ops")

    # ----------------------------------------------------------------------------------------- không còn hộp nổi
    def test_khong_con_hop_noi_va_khong_con_svg_rieng(self):
        goc = Path(__file__).resolve().parent.parent
        html = (goc / "templates" / "index.html").read_text(encoding="utf-8")
        css = (goc / "static" / "style.css").read_text(encoding="utf-8")
        js = dom._doc("static", "quet.js") + dom._doc("static", "quet_sua.js")
        self.assertNotIn("quet-hop", html + css + js)
        self.assertNotIn("quet-svg", html + css + js)          # không còn hình riêng trong hộp
        self.assertNotIn("→3", html)                           # chip theo ID tag của 2.3.x
        self.assertNotIn("window.confirm", js)
        self.assertIn('id="quet-lo-nhom"', html)
        self.assertIn('id="quet-lo-than"', html)
        self.assertIn("hoiMoManHep", js)                       # hộp lệnh nạp / TAGOK vẫn dùng hộp chung

    def test_muc_nam_ngay_duoi_muc_lo_trinh(self):
        html = (Path(__file__).resolve().parent.parent / "templates" / "index.html").read_text(encoding="utf-8")
        i_lo = html.index("Lộ trình <span")
        i_do = html.index('id="quet-lo-nhom"')
        i_vtt = html.index('id="vtt"')
        self.assertLess(i_lo, i_do)
        self.assertLess(i_do, i_vtt)

    def test_bam_scan_mo_muc_va_khong_mo_hop(self):
        self.mo()
        t = self.muc()
        for s in ("Điểm dừng dò tag", "+ Thêm điểm", "Chọn ô trên bản đồ", "Về đề xuất", "điểm VỀ = điểm đầu",
                  "Cạnh nửa vuông (ô)", "4 góc hình vuông quanh ô xe", "Tổng góc quét: 360°",
                  "Độ phủ tường", "Xác nhận & tạo lệnh nạp", "Đúng bản đồ, đúng phòng, đúng vị trí tag", "5b819dc3"):
            self.assertIn(s, t)
        self.assertFalse(self.hop_mo(), "2.4.0 không mở hộp nổi nữa")
        self.assertNotIn("Lỗi giao diện", t + self.text("quet-st"))
        self.assertEqual(self.text("quet-st").strip(), "")

    def test_dong_muc_thi_bo_lop_ve(self):
        self.mo()
        self.c.eval('(function () { var d = document.getElementById("quet-lo-nhom"); d.open = false; d.fire("toggle", {}); })()')
        self.assertIsNone(self.j("qEdHienTai"))
        self.assertIn("Bấm SCAN", self.muc())

    def test_ban_do_chua_luu_hien_chu_ca_hai_cho(self):
        self.reply("/api/quet/xem_truoc", {"ok": False, "ma_loi": "CHUA_LUU", "info": "Bản đồ có thay đổi CHƯA LƯU"})
        self.run_async("qBam()")
        self.assertIn("CHƯA LƯU", self.muc())
        self.assertIn("CHƯA LƯU", self.text("quet-st"))

    def test_mat_ket_noi_van_co_chu(self):
        self.c.eval('fetch = function () { return Promise.reject(new Error("net")); };')
        self.run_async("qBam()")
        self.assertIn("mất kết nối", self.text("quet-st"))
        self.assertIn("mất kết nối", self.muc())

    def test_loi_dung_giao_dien_khong_bi_nuot(self):
        self.reply("/api/quet/xem_truoc", dict(PV, bao=None))   # dữ liệu hỏng -> dựng giao diện ném lỗi
        self.run_async("qBam()")
        self.assertIn("Lỗi giao diện", self.text("quet-st"))
        self.assertIn("Lỗi giao diện", self.muc())

    # ----------------------------------------------------------------------------------------- chế độ quét (2.4.2)
    def test_scan_vao_che_do_quet_va_khoa_moi_thu_tru_stop(self):
        self.assertFalse(self.j("qCheDo()"))
        kh0 = self.j("__inert()")
        self.assertFalse(kh0["the:map"])
        self.assertTrue(kh0["nhom:quet-lo-nhom"], "ngoài chế độ quét: mục Lộ trình dò tag phải mờ")
        self.mo()
        self.assertTrue(self.j("qCheDo()"))
        self.assertIn("/api/quet/che_do", self.j("__calls"))
        kh = self.j("__inert()")
        for p in ("map", "obst", "tag", "show", "sim"):
            self.assertTrue(kh["the:" + p], p)                                  # thẻ khác bị khoá
        self.assertFalse(kh["the:evt"], "thẻ Sự kiện chỉ xem vẫn mở")
        self.assertFalse(kh["the:ctl"])
        self.assertTrue(kh["nhom:ctl-nhom-vtt"] and kh["nhom:ctl-nhom-cuoi"])    # mục khác của thẻ Điều khiển
        self.assertFalse(kh["nhom:quet-lo-nhom"])                               # mục dò mở ra
        self.assertFalse(kh["nhom:ctl-nhom-dau"])
        self.assertTrue(kh["cot"], "POSE / Chọn ô / MỐC / Lộ trình… bị khoá")
        self.assertFalse(kh["stop"] or kh["stop_hep"], "STOP (dừng khẩn) LUÔN bấm được, cả hàng màn hẹp")
        self.assertTrue(kh["pause_hep"], "chế độ quét, chưa SCAN: PAUSE khoá (máy chủ cũng trả 409)")
        self.assertTrue(self.c.eval('document.body.classList.contains("dang-scan")'))

    def test_bang_che_do_quet_va_nut_scan_doi_ten(self):
        self.assertTrue(self.c.eval('document.getElementById("quet-che-do").hidden'))
        self.mo()
        self.assertFalse(self.c.eval('document.getElementById("quet-che-do").hidden'))
        html = (Path(__file__).resolve().parent.parent / "templates" / "index.html").read_text(encoding="utf-8")
        self.assertIn("Đang ở chế độ quét – bấm TAGOK hoặc Thoát quét", html)      # chữ nằm sẵn trong trang
        self.assertFalse(self.c.eval('document.getElementById("quet-thoat").hidden'))
        self.assertEqual(self.text("ctl-scan-text").strip(), "SCAN")
        self.dat_tt(pha="DANG_QUET")                                            # đang SCAN -> nút thành TAGOK
        self.run_async("qLay()")
        self.assertEqual(self.text("ctl-scan-text").strip(), "TAGOK")
        self.assertTrue(self.c.eval('document.getElementById("quet-thoat").hidden'), "đang SCAN: không Thoát quét")
        self.assertFalse(self.j('__inert()')["stop"])
        self.assertFalse(self.j('__inert()')["pause_hep"], "đang SCAN: nút PAUSE duy nhất phải bấm được")
        self.assertNotIn('text: "PAUSE"', dom._doc("static", "quet.js"))         # không có nút PAUSE thứ hai

    def test_nut_thoat_quet_hoi_lai_roi_mo_lai_moi_thu(self):
        self.mo()
        self.c.eval('document.getElementById("quet-thoat").fire("click", {});')
        self.pump()
        self.assertTrue(self.hop_mo())
        self.assertIn("Thoát chế độ quét?", self.text("hoi-chu"))
        self.bam_hop("Huỷ")
        self.pump()
        self.assertTrue(self.j("qCheDo()"))                                     # huỷ: vẫn ở chế độ quét
        self.c.eval('document.getElementById("quet-thoat").fire("click", {});')
        self.pump()
        self.bam_hop("Thoát quét")
        self.pump()
        self.assertFalse(self.j("qCheDo()"))
        kh = self.j("__inert()")
        self.assertFalse(kh["the:map"] or kh["cot"] or kh["nhom:ctl-nhom-vtt"])
        self.assertTrue(kh["nhom:quet-lo-nhom"])                                # mục dò mờ lại
        self.assertTrue(self.c.eval('document.getElementById("quet-che-do").hidden'))
        self.assertIsNone(self.j("qEdHienTai"))

    def test_fw_quet_tren_xe_thi_an_nut_thoat_quet(self):
        self.dat_tt(fw_quet_tren_xe=True)
        self.mo()
        self.assertTrue(self.c.eval('document.getElementById("quet-thoat").hidden'))

    def test_tai_lai_trang_van_o_che_do_quet(self):
        """Trạng thái ở MÁY CHỦ: trang mới chỉ gọi /api/quet là đã khoá đúng."""
        self.c.eval("__che = true;")                                            # máy chủ giả đang ở chế độ quét
        self.run_async("qLay()")
        self.assertTrue(self.j("qCheDo()"))
        kh = self.j("__inert()")
        self.assertTrue(kh["the:map"] and kh["cot"])
        self.assertFalse(kh["nhom:quet-lo-nhom"] or kh["stop"])
        self.assertFalse(self.c.eval('document.getElementById("quet-che-do").hidden'))

    def test_khoa_chi_o_mot_cho(self):
        """Không rải disabled từng nút: chỉ `qKhoaUi` đụng `inert` của thẻ / mục."""
        js = dom._doc("static", "quet.js") + dom._doc("static", "quet_sua.js")
        than = js[js.index("function qKhoaUi"):js.index("// Vào chế độ quét")]
        self.assertEqual(js.count(".inert ="), than.count(".inert ="))
        self.assertGreaterEqual(than.count(".inert ="), 4)

    # ----------------------------------------------------------------------------------------- khung sửa điểm
    def test_danh_sach_diem_chip_huong_va_diem_ve_khoa(self):
        """Mẫu 4 góc (2.4.1): điểm 0 = ô gốc (không hướng), 4 góc chéo, điểm về = điểm đầu."""
        self.mo()
        self.assertEqual(self.diem(), [{"i": 5, "j": 2, "huong": []}, {"i": 6, "j": 3, "huong": [0, 45, 90]},
                                       {"i": 4, "j": 3, "huong": [90, 135, 180]},
                                       {"i": 4, "j": 1, "huong": [180, -135, -90]},
                                       {"i": 6, "j": 1, "huong": [-90, -45, 0]}])
        self.assertEqual(len(self.j("__rows().map(function (e) { return 1; })")), 5)
        t = self.muc()
        self.assertIn("0° ·3", t)                 # chip: hướng + SỐ ĐOẠN TƯỜNG quét được (không phải ID tag)
        self.assertIn("45° ·0", t)
        self.assertIn("#5 ô 5;2", t)              # hàng điểm về = điểm đầu, khoá
        self.assertEqual(self.plan()["diem"][-1], {"i": 5, "j": 2, "huong": []})

    def test_them_diem_gui_ke_hoach_co_diem_ve_va_doi_ma_quet(self):
        self.mo()
        ma0 = self.j("qEdHienTai.pv.ma_quet")
        self.c.eval('__click("+ Thêm điểm")')
        self.chot()
        self.assertEqual(len(self.diem()), 6)
        p = self.plan()["diem"]
        self.assertEqual((len(p), p[-1]["i"], p[-1]["j"], p[-1]["huong"]), (7, 5, 2, []))
        self.assertNotEqual(self.j("qEdHienTai.pv.ma_quet"), ma0)
        self.assertIn(self.j("qEdHienTai.pv.ma_quet"), self.muc())        # mã quét hiện trong mục

    def test_xoa_diem(self):
        self.mo()
        self.c.eval('__click("Xoá", 0)')
        self.chot()
        self.assertEqual([(d["i"], d["j"]) for d in self.diem()], [(6, 3), (4, 3), (4, 1), (6, 1)])
        self.assertEqual(self.plan()["diem"][-1]["i"], 6)                           # điểm về đi theo điểm đầu mới

    def test_doi_thu_tu_len_xuong(self):
        self.mo()
        self.c.eval('__clickAria("Đưa điểm 0 xuống")')
        self.assertEqual([d["i"] for d in self.diem()][:2], [6, 5])
        self.c.eval('__clickAria("Đưa điểm 1 lên")')
        self.assertEqual([d["i"] for d in self.diem()][:2], [5, 6])
        self.c.eval('__clickAria("Đưa điểm 0 lên")')                                # đã ở đầu: không đổi
        self.assertEqual([d["i"] for d in self.diem()][:2], [5, 6])

    def test_them_bo_huong_va_chan_trung_lap(self):
        self.mo()
        self.c.eval('__click("#0")')                                                # chọn điểm 0 -> hiện nút hướng nhanh
        self.c.eval('__click("-90")')
        self.assertEqual(self.diem()[0]["huong"], [-90])
        self.c.eval('__click("-90")')                                               # trùng: từ chối bằng chữ
        self.assertEqual(self.diem()[0]["huong"], [-90])
        self.assertIn("không trùng", self.muc())
        self.c.eval('__clickAria("Bỏ hướng 0")')                                    # bỏ hướng 0° của điểm 1
        self.assertEqual(self.diem()[1]["huong"], [45, 90])
        inp = 'var e = __byLabel("hướng thêm cho điểm 1"); e.value = "135"; '
        self.c.eval(inp + '__click("+", 1)')
        self.assertEqual(self.diem()[1]["huong"], [45, 90, 135])

    def test_toi_da_bon_huong(self):
        self.mo()
        self.c.eval('__click("#1")')                                                # điểm 1 đã có 3 hướng
        self.c.eval('__click("-90")')
        self.assertEqual(len(self.diem()[1]["huong"]), 4)
        self.c.eval('__click("135")')
        self.assertEqual(len(self.diem()[1]["huong"]), 4)
        self.assertIn("tối đa 4 hướng", self.muc())

    def test_diem_sai_to_do_va_chan_xac_nhan(self):
        self.mo()
        e = '__byLabel("ô i điểm 1")'
        self.c.eval("var __e = %s; __e.value = '10'; __e.fire('change', {});" % e)
        self.chot()
        t = self.muc()
        self.assertIn("không lập đường được theo luật firmware", t)
        self.assertIn("loi", self.j('__rows()[1].className'))                       # hàng sai tô đỏ
        n = self.c.eval("__calls.filter(function (u) { return u === '/api/quet/xac_nhan'; }).length")
        self.run_async("qXacNhanLo()")
        self.assertIn("sửa điểm sai", self.text("quet-st"))
        self.assertEqual(self.c.eval("__calls.filter(function (u) { return u === '/api/quet/xac_nhan'; }).length"), n)
        # sửa lại cho đúng -> xác nhận được
        self.reply("/api/quet/xac_nhan", {"ok": True})
        self.c.eval("var __e2 = __byLabel('ô i điểm 1'); __e2.value = '4'; __e2.fire('change', {});")
        self.run_async("qXacNhanLo()")
        self.assertEqual(self.c.eval("__calls.filter(function (u) { return u === '/api/quet/xac_nhan'; }).length"), n + 1)

    def test_ve_de_xuat_xin_may_chu_sinh_lai_mau_4_goc(self):
        self.mo()
        gia = self.diem()
        self.c.eval('__click("+ Thêm điểm"); __click("Xoá", 0)')
        self.assertNotEqual(self.diem(), gia)
        self.run_async('(__click("Về đề xuất"), qEdHienTai.cho)')
        self.assertEqual(self.diem(), gia)
        self.assertIn("/api/quet/xem_truoc", self.j("__calls"))

    def test_canh_nua_vuong_sinh_lai_mau_rong_hon(self):
        self.mo()
        self.c.eval('var e = __byLabel("cạnh nửa hình vuông (ô)"); e.value = "2"; e.fire("change", {});')
        self.pump_cho()
        self.assertEqual([(d["i"], d["j"]) for d in self.diem()],
                         [(5, 2), (7, 4), (3, 4), (3, 0), (7, 0)])
        self.assertEqual(self.j("Number(qEdHienTai.oCanh.value)"), 2)
        self.assertEqual([d["huong"] for d in self.diem()][1], [0, 45, 90])          # cung 90° giữ nguyên

    def test_tong_goc_quet_va_cung_thieu(self):
        self.mo()
        self.assertIn("Tổng góc quét: 360°", self.muc())
        self.assertNotIn("Thiếu cung", self.muc())
        self.c.eval('qEdHienTai.diem[1].huong.slice().forEach(function (h) { qEdHienTai.boHuong(1, h); })')
        self.chot()
        t = self.muc()
        self.assertIn("Tổng góc quét: 270°", t)
        self.assertIn("Thiếu cung: −157°…−113°", t)

    # ----------------------------------------------------------------------------------------- bản đồ chính
    def test_chon_o_tren_ban_do(self):
        self.mo()
        self.c.eval('__click("#1")')
        self.c.eval('__click("Chọn ô trên bản đồ")')
        self.assertTrue(self.j("qEdHienTai.chon"))
        # bấm tâm ô (7;2) = (365, -375) mm trên canvas thật của trang
        self.c.eval("__boot();")
        self.c.eval("var __p = mmToCanvas(365, -375);"
                    " qLoDown({ offsetX: __p[0], offsetY: __p[1], button: 0 });")
        self.assertEqual((self.diem()[1]["i"], self.diem()[1]["j"]), (7, 2))
        self.assertFalse(self.j("qEdHienTai.chon"))                                 # thoát chế độ chọn ô

    def test_chon_o_khi_khong_chon_diem_thi_them_diem(self):
        self.mo()
        self.c.eval("qEdHienTai.sel = null; qEdHienTai.chonO(6, 4);")
        self.assertEqual(self.diem()[-1], {"i": 6, "j": 4, "huong": []})

    def test_doi_o_luoi(self):
        self.assertEqual(self.j("qOTu(-1385, -875)"), [0, 0])
        self.assertEqual(self.j("qOTu(365, -375)"), [7, 2])
        self.assertEqual(self.j("qTamO(7, 2)"), [365, -375])

    def test_ve_doan_tuong_theo_mau_do_phu(self):
        self.mo()
        self.c.eval("__boot();")
        ops = self.ops()
        mau = [o[1] for o in ops if o[0] == "stroke" and o[3] == 5]                  # QS_VE.tuong = 5 px
        self.assertEqual(len(mau), len(DOAN))
        ok = self.c.eval("String(TH.ok)")
        bad = self.c.eval("String(TH.bad)")
        warn = self.c.eval("String(TH.warn)")
        self.assertEqual(mau.count(ok), 4)
        self.assertEqual(mau.count(warn), 1)
        self.assertEqual(mau.count(bad), 1)

    def test_ve_diem_danh_so_va_quat_khi_chon(self):
        self.mo()
        self.c.eval("__boot();")
        so = [o[1] for o in self.ops() if o[0] == "text"]
        self.assertIn("0", so)
        self.assertIn("1", so)
        self.assertEqual(len([o for o in self.ops() if o[0] == "fill" and len(o[4]) > 20]), 0)   # chưa chọn: không quạt
        self.c.eval('__click("0° ·3")')                                             # chọn điểm 1, hướng 0°
        quat = [o for o in self.ops() if o[0] == "fill" and len(o[4]) == 22]        # hai cung 11 điểm
        self.assertEqual(len(quat), 1)
        self.c.eval('__click("#1")')                                                # cả điểm: một quạt mỗi hướng
        self.assertEqual(len([o for o in self.ops() if o[0] == "fill" and len(o[4]) == 22]), 3)

    def test_quat_dung_fov_va_dai_khoang_cach(self):
        # camera ở gốc, nhìn +x (yaw 0), FOV 90°, d 500–1000 -> đỉnh cung ngoài ở ±45°, cách 1000 (toạ độ BẢN ĐỒ)
        pts = self.j('qQuat({ x_mm: 0, y_mm: 0, yaw_deg: 0, fov_x_deg: 90, d_min_mm: 500, d_max_mm: 1000 }, 0, 0, 0)')
        self.assertEqual(len(pts), 22)
        x0, y0 = pts[0]
        self.assertAlmostEqual((x0 ** 2 + y0 ** 2) ** .5, 1000, delta=1)
        self.assertAlmostEqual(abs(y0 / x0), 1.0, delta=0.01)                        # lệch 45°
        xi, yi = pts[-1]
        self.assertAlmostEqual((xi ** 2 + yi ** 2) ** .5, 500, delta=1)

    # ----------------------------------------------------------------------------------------- phủ tường, không tag
    def test_dong_tong_do_phu_tuong_va_goi_y(self):
        self.mo()
        t = self.muc()
        self.assertIn("Độ phủ tường", t)
        self.assertIn("66.7 % chu vi tường phủ ≥ 2 lần", t)
        self.assertIn("4 đoạn xanh / 1 vàng / 1 đỏ", t)
        self.assertIn("thêm điểm ô 6;5 hướng 45° (chữa 2 đoạn)", t)
        self.c.eval('__click("Thêm")')                                               # nút gợi ý: thêm điểm + hướng
        self.assertEqual(self.diem()[-1], {"i": 6, "j": 5, "huong": [45]})

    def test_khong_dung_bang_tag(self):
        """Không bảng tag, không "Độ phủ mỗi tag", không chip "→3", không gợi ý theo ID."""
        self.mo()
        t = self.muc()
        for s in ("ID", "→", "Độ phủ: mỗi tag", "thấy TRỌN"):
            self.assertNotIn(s, t)
        js = dom._doc("static", "quet_sua.js")
        for s in ('"tron"', "mot_phan", "q-tag", "pv.tags", "pv.phu["):
            self.assertNotIn(s, js)

    def test_chu_thich_mau_la_danh_sach_4_dong_ve_tuong(self):
        self.mo()
        r = self.j('(function () { var ul = __all(__muc(), function (e) { return /quet-ct-ds/.test(__cls(e)); })[0];'
                   ' return ul ? ul.children.map(function (c) { return __txt(c); }) : null; })()')
        self.assertEqual(len(r), 4)
        for s, t in zip(("Tường xanh:", "Vàng:", "Đỏ:", "Quạt:"), r):
            self.assertIn(s, t)

    # ----------------------------------------------------------------------------------------- hướng dẫn điền
    def hd(self):
        return self.j('(function () { var d = __all(__muc(), function (e) { return e.tagName === "DETAILS"; })[0];'
                      ' return d ? { open: d.open, chu: __txt(d) } : null; })()')

    def test_huong_dan_mac_dinh_mo_va_day_du(self):
        self.mo()
        h = self.hd()
        self.assertTrue(h["open"])
        for s in ("Hướng dẫn điền", "Mỗi điểm (#0, #1…) = ô i;j nơi xe dừng", "Sửa ô i, ô j để dời điểm",
                  "0 = +x, 90 = +y, −90 = −y, 180 = −x", "số đoạn tường", "rồi bấm +", "bấm × trên chip",
                  "Xoá bỏ cả điểm", "≥ 2 điểm", "Điểm cuối tự quay về điểm đầu"):
            self.assertIn(s, h["chu"])

    def test_huong_dan_la_danh_sach_7_buoc_theo_thu_tu(self):
        self.mo()
        r = self.j('(function () { var d = __all(__muc(), function (e) { return e.tagName === "DETAILS"; })[0];'
                   ' var ol = __all(d, function (e) { return e.tagName === "OL"; })[0];'
                   ' return ol ? ol.children.map(function (c) { return c.tagName + ":" + __txt(c); }) : null; })()')
        self.assertEqual(len(r), 7)
        self.assertTrue(all(x.startswith("LI:") for x in r))
        self.assertIn("nơi xe dừng", r[0])
        self.assertIn("Thêm hướng", r[3])
        self.assertIn("Điểm cuối", r[6])

    def test_huong_dan_nho_trang_thai_gap_mo(self):
        self.mo()
        self.c.eval('(function () { var d = __all(__muc(), function (e) { return e.tagName === "DETAILS"; })[0];'
                    ' d.open = false; d.fire("toggle", {}); })()')
        self.assertEqual(self.j('__LS["agvmap.ui.quet_huong_dan"]'), "0")

    def test_huong_dan_da_gap_tu_truoc(self):
        self.c.eval('__LS["agvmap.ui.quet_huong_dan"] = "0";')
        self.mo()
        self.assertFalse(self.hd()["open"])

    def test_nhan_o_va_placeholder(self):
        self.mo()
        t = self.muc()
        for s in ("ô i", "ô j", "góc (°)"):
            self.assertIn(s, t)
        ph = self.j('__byLabel("hướng thêm cho điểm 0").attrs.placeholder')
        self.assertEqual(ph, "vd 90")

    def test_tooltip_cac_nut_va_chip(self):
        self.mo()
        tips = self.j('__all(__muc(), function (e) { return e.tagName === "BUTTON" && e.attrs && e.attrs.title; })'
                      '.map(function (e) { return [(e.attrs && e.attrs["aria-label"]) || e._text, e.attrs.title]; })')
        d = {k: v for k, v in tips}
        self.assertIn("góc đã gõ", d["Thêm hướng"])
        self.assertIn("lên sớm hơn", d["Đưa điểm 0 lên"])
        self.assertIn("xuống muộn hơn", d["Đưa điểm 0 xuống"])
        self.assertIn("Xoá điểm này", d["Xoá"])
        chip = [v for k, v in tips if k and k.startswith("0°")][0]
        self.assertIn("quét được 3 đoạn tường", chip)

    def test_la_ban(self):
        self.mo()
        t = self.j('__all(__muc(), function (e) { return /quet-laban/.test((e.attrs && e.attrs["class"]) || ""); })'
                   '.map(function (e) { return __txt(e); })')
        self.assertEqual(len(t), 1)
        for s in ("0°", "90°", "180°", "−90°"):
            self.assertIn(s, t[0])

    def test_loi_tai_cho_ngay_duoi_hang_cua_diem(self):
        self.mo()
        self.c.eval('__click("#1")')
        self.c.eval('__click("0")')                                  # 0° đã có ở điểm 1
        self.assertIn("Hướng 0° đã có ở điểm 1", self.j('__txt(__rows()[1])'))
        self.assertNotIn("Hướng 0° đã có", self.j('__txt(__rows()[0])'))
        self.c.eval('var e = __byLabel("hướng thêm cho điểm 0"); e.value = "200"; __click("+", 0)')
        self.assertIn("Góc phải là số nguyên trong (−180; 180]", self.j('__txt(__rows()[0])'))
        self.c.eval('__click("#1"); __click("-90")')                  # đủ 4 hướng rồi thêm nữa
        self.c.eval('__click("135")')
        self.assertIn("tối đa 4 hướng", self.j('__txt(__rows()[1])'))
        self.assertEqual(self.j("qEdHienTai.loiHang"), 1)

    def test_muc_hoi_va_readme_noi_ve_lo_trinh_do_tag(self):
        goc = Path(__file__).resolve().parent.parent
        html = (goc / "templates" / "index.html").read_text(encoding="utf-8")
        md = (goc / "README.md").read_text(encoding="utf-8")
        self.assertIn("Lộ trình dò tag", html)
        self.assertIn("Lộ trình dò tag", md)
        self.assertRegex(html, r"xanh là đủ, vàng là còn thiếu, đỏ là chưa quét được")
        self.assertIn("phủ tường", md.lower())
        self.assertIn("quet_huong_dan", dom._doc("static", "quet_sua.js"))

    # ----------------------------------------------------------------------------------------- các bước sau
    def test_xac_nhan_thieu_tick_bi_tu_choi_va_hien_ly_do(self):
        self.reply("/api/quet/xac_nhan", {"ok": False, "ma_loi": "CHUA_TICK", "info": "Chưa tick xác nhận"})
        self.mo()
        self.run_async("qXacNhanLo()")
        self.assertIn("Chưa tick xác nhận", self.text("quet-st"))
        self.assertIn("Chưa tick xác nhận", self.loi_xn())                           # và ngay dưới nút xác nhận
        self.assertEqual(self.diem()[0]["i"], 5)                                     # mô hình sửa vẫn còn

    def test_ly_do_tu_choi_hien_ngay_duoi_nut_xac_nhan(self):
        """Lý do 400 (vd sai tên phòng) phải hiện NGAY dưới nút, không chỉ ở dòng dưới nút SCAN (đầu thẻ, dễ sót)."""
        self.reply("/api/quet/xac_nhan", {"ok": False, "ma_loi": "SAI_TEN",
                                          "info": "Tên phòng gõ lại không khớp config_room.h (\"phong_thu\")."})
        self.mo()
        self.assertEqual(self.loi_xn(), "")                                          # chưa bấm thì không có chữ đỏ
        self.run_async("qXacNhanLo()")
        self.assertIn("không khớp config_room.h", self.loi_xn())                      # chữ ĐỎ (lớp err) trong mục
        self.assertIn("không khớp config_room.h", self.text("quet-st"))               # dòng dưới nút SCAN vẫn có
        self.reply("/api/quet/xac_nhan", {"ok": True})                               # xác nhận được -> chữ đỏ biến mất
        self.run_async("qXacNhanLo()")
        self.assertEqual(self.loi_xn(), "")

    def test_ten_phong_that_hien_ro_va_nut_dien(self):
        """Ô "Gõ lại tên phòng" để TRỐNG; tên thật hiện thành chữ rõ + nút "Điền" chép một lần."""
        self.mo()
        self.assertIsNone(self.j("qEdHienTai.ten.attrs.placeholder || null"), "ô phải trống, không gợi ý chữ xám")
        self.assertIn("Tên phòng thật", self.muc())
        self.assertIn("phong_thu", self.muc())
        self.assertEqual(self.j("qEdHienTai.ten.value"), "")
        self.c.eval('__click("Điền")')
        self.assertEqual(self.j("qEdHienTai.ten.value"), "phong_thu")

    def test_da_xac_nhan_hien_lenh_va_ly_do_chan_nut_xac_nhan_scan(self):
        t = dict(TT, da_xac_nhan=True, xac_nhan={"ten_phong": "p", "ma_khung": "5b819dc3", "ma_quet": "8205fcc3", "gio": "g"},
                 buoc=[{"tieu_de": "Build", "lenh": ["pio run -e new_scan"], "ghi_chu": ""}],
                 dieu_kien={"ok": False, "ly_do": ["Mã quét trên xe KHÁC bản xác nhận"]})
        self.reply("/api/quet", t)
        self.run_async("qLay()")
        self.assertFalse(self.c.eval('document.getElementById("quet-lo-c2").hidden'))
        self.c.eval('document.getElementById("quet-lo-c2").fire("click", {});')
        self.pump()
        self.assertTrue(self.hop_mo())
        tx = self.text("hoi-chu")
        self.assertIn("pio run -e new_scan", tx)
        self.assertIn("Mã quét trên xe KHÁC", tx)
        self.assertNotIn("Xác nhận SCAN", self.nut_hop())

    def test_sau_f5_nap_lai_ke_hoach_da_xac_nhan_chu_khong_phai_de_xuat(self):
        """2.4.3: có bản xác nhận còn hiệu lực -> mục dựng lại ĐÚNG kế hoạch đó (không xin mẫu 4 góc) và mở hộp C2.

        Lỗi 20/12/2026: sau F5 mục quay về mẫu đề xuất; bấm xác nhận lần nữa là ghi đè config_scan.h bằng mã
        quét khác với firmware đang chạy trên xe."""
        kh = {"diem": [cell(5, 2, []), cell(7, 4, [0, 45]), cell(3, 4, [90, 135]), cell(3, 1, [180, -135]),
                       cell(7, 1, [-90, -45]), cell(5, 2, [])], "so_vong": 3, "dung_ms": 2500}
        self.dat_tt(da_xac_nhan=True, buoc=[{"tieu_de": "Build", "lenh": ["pio run -e new_scan"], "ghi_chu": ""}],
                    xac_nhan={"ten_phong": "phong_thu", "ma_khung": "5b819dc3", "ma_quet": "7467daab",
                              "gio": "13:13:12", "ke_hoach": kh},
                    dieu_kien={"ok": False, "ly_do": ["Web đang khoá lệnh chạy"]})
        self.run_async("qLay()")
        self.mo()
        self.assertEqual([(d["i"], d["j"]) for d in self.diem()], [(5, 2), (7, 4), (3, 4), (3, 1), (7, 1)])
        self.assertEqual(self.j("qEdHienTai.plan().so_vong"), 3)
        self.assertNotIn("deXuat", self.j("qEdHienTai.pv.ma_quet"), "không được xin mẫu đề xuất mới")
        self.pump()
        self.assertTrue(self.hop_mo(), "phải mở sẵn hộp C2")
        self.assertIn("pio run -e new_scan", self.text("hoi-chu"))

    def test_nut_c2_hong_thi_bao_chu_khong_im_lang(self):
        self.dat_tt(da_xac_nhan=True, xac_nhan={"ten_phong": "p", "ma_khung": "5b819dc3",
                                                "ma_quet": "7467daab", "gio": "g"})
        self.run_async("qLay()")
        self.c.eval("hoiMoManHep = function () { throw new Error('hop hong'); };")
        self.c.eval('document.getElementById("quet-lo-c2").fire("click", {});')
        self.pump()
        self.assertIn("hop hong", self.text("quet-st"))


if __name__ == "__main__":
    unittest.main()
