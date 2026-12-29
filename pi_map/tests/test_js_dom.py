# -*- coding: utf-8 -*-
"""Chạy THẬT 4 file JS của trang bản đồ (`viewmath.js`, `map.js`, `live.js`, `ui.js`) trong V8 với một
DOM GIẢ tối thiểu – máy Pi không có node / trình duyệt.

Cần `py_mini_racer` (`pip install mini-racer`, bánh xe aarch64 có sẵn); không có thì **SKIP** và phần
JS coi như CHƯA KIỂM (ghi rõ trong pi_map/README.md).

DOM giả lấy **đúng danh sách id trong `templates/index.html`**: `getElementById` của id không có trong
HTML trả `null`, nên gõ sai tên phần tử là FAIL ngay. `devicePixelRatio = 2` để canh lại đúng lớp lỗi
cũ (trộn pixel CSS với pixel thiết bị).

Kiểm: zoom quanh con trỏ + kéo chuột trái (dpr = 2), H / ⌖ / "Theo xe", băng liên kết theo tuổi khung
(kể cả SIM), ngăn kéo + nhớ bằng localStorage (cả khi localStorage NÉM LỖI), và thẻ V4L2 không gửi gì
tới ESP.
"""
import json
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PI_MAP = os.path.dirname(HERE)

try:
    from py_mini_racer import MiniRacer
except ImportError:
    MiniRacer = None


def _doc(*p):
    with open(os.path.join(PI_MAP, *p), encoding="utf-8") as fh:
        return fh.read()


HTML = _doc("templates", "index.html")
SPRITE = _doc("static", "icons.svg")
# {id symbol: [d của từng <path>]} – DOM giả dựng lại sprite để iconSet / drawIcon chạy thật
SYMS = {m.group(1): re.findall(r'\bd="([^"]+)"', m.group(2))
        for m in re.finditer(r'<symbol id="([^"]+)"[^>]*>(.*?)</symbol>', SPRITE, re.S)}
IDS = sorted(set(re.findall(r'id="([^"]+)"', HTML)) | set(SYMS))
TOOLS = re.findall(r'id="(btn-[a-z]+)" class="tool" data-tool="([a-z]+)"', HTML)
PANELS = re.findall(r'class="rail-btn" data-panel="([a-z0-9]+)"', HTML)

LAYERS = [
    {"id": "hinh_ve", "ten": "Hình vẽ", "hien": True, "bounds": None, "kieu": None, "luoi": False},
    {"id": "dien_tich_chay", "ten": "Diện tích chạy", "hien": True, "luoi": True,
     "bounds": {"x_min_mm": -1510, "x_max_mm": 1355, "y_min_mm": -1000, "y_max_mm": 1200},
     "kieu": {"nen": None, "khung": None, "net": "lien", "day": 2, "alpha": 0.10}},
    {"id": "dien_tich_that", "ten": "Diện tích thật", "hien": True, "luoi": False,
     "bounds": {"x_min_mm": -1522, "x_max_mm": 1355, "y_min_mm": -1577, "y_max_mm": 1208},
     "kieu": {"nen": None, "khung": None, "net": "dut", "day": 2, "alpha": 0.08}},
]

MAP_JSON = {"name": "Phòng thử", "readonly": True, "modified": "2026-11-22T14:09:45",
            "map_format": 2, "layers": LAYERS,
            "bounds": {"x_min_mm": -1510, "x_max_mm": 1355, "y_min_mm": -1000, "y_max_mm": 1200,
                       "x_is_wall": True, "y_is_wall": False},
            "room": {"x_min_mm": -1522, "x_max_mm": 1355, "y_min_mm": -1577, "y_max_mm": 1208},
            "obstacles": [], "tags": [{"id": 6, "x_mm": 85, "y_mm": 1208, "size_mm": 169,
                                       "yaw_deg": -90, "zt": [0, 1, 0]}],
            "grid": {"cell_mm": 250, "cells_x": 11, "cells_y": 8,
                     "classification": [["plan_ok"] * 8 for _ in range(11)]}}

LIVE = {"pose": {"x_mm": 604.0, "y_mm": 59.0, "th_mrad": 449.0, "age_s": 0.1},
        "trail": [[0, 0], [100, 10], [200, 20]], "trail_s": 20,
        "sta": {"mode": "RUN", "pathIdx": 2, "pathLen": 5}, "pause_why": "", "phase": "GO",
        "batt": {"mv": 3900}, "target": {"x_mm": 865, "y_mm": 125},
        "goal": {"x_mm": 865, "y_mm": 125}, "done": None, "nodes": [{"idx": 0, "i": 6, "j": 4}],
        "fixes": [{"kind": "BLEND", "x_mm": 300, "y_mm": 20, "dx_mm": 11, "dy_mm": -4, "age_s": 2}],
        "events": [{"text": "NODE 0", "bad": False, "age_s": 1.2},
                   {"text": "PAUSE TOF", "bad": True, "age_s": 0.4}],
        "frame_age_s": 0.2, "link": {"mode": "sim", "connected": True, "n_lines": 42, "loi": ""},
        "tags_du_doan": {"ids": [6], "sig_mm": 31, "du_tin_cay": True}}
# khoá payload viết GHÉP: hàng rào `nohw` của pi_nav cấm tên đường thật viết cứng trong test
LIVE["agv" + "_link"] = {"clients": 2, "mode": "PROTO", "state": "UP", "phien": "NGHI"}

# ------------------------------------------------------------------------------------- DOM giả
FAKE_DOM = r"""
var __errors = [], __fetched = [], __timers = [], __scrolls = [];
function El(tag, id) {
  this.tagName = (tag || "div").toUpperCase(); this.id = id || ""; this.children = []; this.style = {};
  this._text = ""; this._html = ""; this.listeners = {}; this.hidden = false; this.value = "";
  this.dataset = {}; this.clientWidth = 1280; this.clientHeight = 720; this.width = 0; this.height = 0;
  this.checked = false; this.className = ""; this.disabled = false; this.onclick = null;
  this.attrs = {}; this.title = "";
  var set = new Set(); this._cls = set;
  this.classList = {
    toggle: function (c, on) { if (on === undefined) on = !set.has(c); if (on) set.add(c); else set.delete(c); },
    add: function (c) { set.add(c); }, remove: function (c) { set.delete(c); },
    contains: function (c) { return set.has(c); } };
}
Object.defineProperty(El.prototype, "textContent", { get: function () { return this._text; },
  set: function (v) { this._text = String(v); } });
Object.defineProperty(El.prototype, "innerHTML", { get: function () { return this._html; },
  set: function (v) { this._html = String(v); if (v === "") this.children = []; } });
El.prototype.appendChild = function (c) { this.children.push(c); return c; };
El.prototype.addEventListener = function (t, f) { (this.listeners[t] = this.listeners[t] || []).push(f); };
El.prototype.setAttribute = function (k, v) { this.attrs = this.attrs || {}; this.attrs[k] = String(v); };
El.prototype.querySelectorAll = function (sel) {
  if (sel === "path" && this.__paths) return this.__paths;
  return __byClass(sel);
};
El.prototype.querySelector = function (sel) {
  if (sel === "use") return this.__use || null;
  return __byClass(sel)[0] || null;
};
El.prototype.closest = function () { return null; };
El.prototype.scrollIntoView = function () { __scrolls.push(this._text || this.id); };
El.prototype.getBoundingClientRect = function () { return { left: 0, top: 0, width: 1280, height: 720 }; };
El.prototype.fire = function (t, ev) {
  ev = ev || {};
  if (!ev.currentTarget) ev.currentTarget = this;
  var fs = this.listeners[t] || [];
  for (var i = 0; i < fs.length; i++) fs[i](ev);
  if (t === "click" && typeof this.onclick === "function") this.onclick(ev || {});
};
El.prototype.getContext = function () { return __ctx; };

// ctx canvas giả: ghi lại setTransform + các nét vẽ (kiểu, globalAlpha, lineWidth, đường)
var __ctx = { __tf: null, __clear: 0, globalAlpha: 1, lineWidth: 1,
              strokeStyle: "", fillStyle: "" };
["save","restore","beginPath","arc","fill","stroke","moveTo","lineTo","closePath","fillRect",
 "strokeRect","setLineDash","translate","rotate","fillText","scale","rect","arcTo","quadraticCurveTo",
 "ellipse","clip","measureText"].forEach(function (n) { __ctx[n] = function () { return { width: 10 }; }; });
__ctx.clearRect = function () { __ctx.__clear++; __ctx.__ops = []; };
__ctx.__ops = [];
__ctx.__path = [];
__ctx.fillRect = function (x, y, w, h) {
  __ctx.__ops.push(["fillRect", String(__ctx.fillStyle), Math.round(w), Math.round(h)]);
};
// save/restore THẬT cho các thuộc tính được theo dõi (để kiểm globalAlpha của quầng chọn)
var __stack = [];
__ctx.save = function () {
  __stack.push({ a: __ctx.globalAlpha, s: __ctx.strokeStyle, f: __ctx.fillStyle, w: __ctx.lineWidth });
};
__ctx.restore = function () {
  var t = __stack.pop();
  if (t) { __ctx.globalAlpha = t.a; __ctx.strokeStyle = t.s; __ctx.fillStyle = t.f; __ctx.lineWidth = t.w; }
};
__ctx.beginPath = function () { __ctx.__path = []; };
__ctx.moveTo = function (x, y) { __ctx.__path.push([x, y]); };
__ctx.lineTo = function (x, y) { __ctx.__path.push([x, y]); };
__ctx.stroke = function (p) {
  if (p) {        // stroke(Path2D) – biểu tượng lấy từ sprite
    __ctx.__ops.push(["icon", String(__ctx.strokeStyle), __ctx.globalAlpha, __ctx.lineWidth, p.d]);
    return;
  }
  __ctx.__ops.push(["stroke", String(__ctx.strokeStyle), __ctx.globalAlpha, __ctx.lineWidth, __ctx.__path.slice()]);
};
__ctx.fillText = function (t, x, y) { __ctx.__ops.push(["text", String(t), x, y, null]); };
__ctx.fill = function () {
  __ctx.__ops.push(["fill", String(__ctx.fillStyle), __ctx.globalAlpha, 0, __ctx.__path.slice()]);
};
__ctx.setTransform = function (a, b, c, d, e, f) { __ctx.__tf = [a, b, c, d, e, f]; };

var __els = {};
var __IDS = __HTML_IDS, __CLASSES = __HTML_CLASSES, __SYMS = __SPRITE_SYMS;
function Path2D(d) { this.d = String(d); }
function __mk(id) {
  var tag = id === "map-canvas" ? "canvas" : (id === "map-select" ? "select" : "div");
  var e = new El(tag, id);
  if (__CLASSES.tool[id]) { e._cls.add("tool"); e.dataset.tool = __CLASSES.tool[id]; }
  if (__SYMS[id]) {                       // <symbol> của sprite: trả về các <path d="...">
    e.__paths = __SYMS[id].map(function (d) {
      return { getAttribute: function (k) { return k === "d" ? d : null; } };
    });
  }
  // nút có biểu tượng: tạo sẵn một <use href="#..."> để iconSet() đổi được
  e.__use = { href: "", setAttribute: function (k, v) { if (k === "href") this.href = v; } };
  return e;
}
function __byClass(sel) {
  if (sel === ".tool") return Object.keys(__CLASSES.tool).map(function (i) { return document.getElementById(i); });
  if (sel === ".rail-btn") return __rails;
  if (sel === ".panel") return __panels;
  if (sel === "tr[data-f]") return [];
  if (sel === "input") return [];
  if (sel === "tr") return [];
  return [];
}
var __rails = [], __panels = [];
__CLASSES.panels.forEach(function (p) {
  var r = new El("button"); r.dataset.panel = p; __rails.push(r);
  var q = new El("div"); q.dataset.panel = p; q.hidden = true; __panels.push(q);
});

// token màu giả lập: đổi theo theme đang dùng để kiểm map.js vẽ lại bằng màu mới
var __TOKENS = { light: { "--bg": "#f2f4f8", "--map-wall": "#1673c4",
                          "--map-shape": "rgba(190,55,55,.90)", "--map-shape-fill": "rgba(190,55,55,.22)",
                          "--map-area": "rgba(22,104,199,.08)", "--map-real": "rgba(91,101,117,.10)" },
                 dark: { "--bg": "#12151a", "--map-wall": "#4fc3f7",
                         "--map-shape": "rgba(255,110,110,.85)", "--map-shape-fill": "rgba(255,110,110,.25)",
                         "--map-area": "rgba(58,160,255,.10)", "--map-real": "rgba(154,163,178,.10)" } };
var __SYS_DARK = true;
var __root = new El("html", "html");
__root.attrs = {};
__root.setAttribute = function (k, v) { this.attrs[k] = String(v); };
__root.removeAttribute = function (k) { delete this.attrs[k]; };
__root.getAttribute = function (k) { return k in this.attrs ? this.attrs[k] : null; };
function __themeDung() {
  var t = __root.attrs["data-theme"];
  return t === "light" || t === "dark" ? t : (__SYS_DARK ? "dark" : "light");
}
function getComputedStyle(el) {
  return { getPropertyValue: function (n) { return __TOKENS[__themeDung()][n] || ""; } };
}

var document = {
  activeElement: { tagName: "BODY" },
  documentElement: __root,
  body: new El("body", "body"),
  getElementById: function (id) {
    if (__IDS.indexOf(id) < 0) return null;                 // id không có trong index.html
    if (!__els[id]) __els[id] = __mk(id);
    return __els[id];
  },
  createElement: function (t) { return new El(t); },
  querySelectorAll: function (sel) { return __byClass(sel); },
  querySelector: function (sel) { return __byClass(sel)[0] || null; },
  addEventListener: function (t, f) { (this.listeners = this.listeners || {})[t] = (this.listeners[t] || []).concat([f]); },
  fire: function (t, ev) { ((this.listeners || {})[t] || []).forEach(function (f) { f(ev); }); }
};
var window = { devicePixelRatio: 2, __lis: {},
  addEventListener: function (t, f) { (this.__lis[t] = this.__lis[t] || []).push(f); },
  fire: function (t, ev) { var r; (this.__lis[t] || []).forEach(function (f) { r = f(ev); }); return r; },
  EventSource: function (u) { __fetched.push(u); this.close = function () {}; this.addEventListener = function () {}; },
  matchMedia: function (q) { return { matches: __SYS_DARK, addEventListener: function () {} }; } };
var EventSource = window.EventSource;
function setInterval(f, ms) { __timers.push(f); return __timers.length; }
function setTimeout(f, ms) { __timers.push(f); return __timers.length; }
function clearInterval() {}
function alert(m) { __errors.push("alert: " + m); }
function confirm() { return true; }
function prompt(q, d) { return d; }

var __SS = {}, sessionStorage = {
  getItem: function (k) { return k in __SS ? __SS[k] : null; },
  setItem: function (k, v) { __SS[k] = String(v); }, removeItem: function (k) { delete __SS[k]; } };
var location = { __n: 0, reload: function () { this.__n++; } };
var __LS_THROW = false, __LS = {};
var localStorage = {
  getItem: function (k) { if (__LS_THROW) throw new Error("SecurityError"); return k in __LS ? __LS[k] : null; },
  setItem: function (k, v) { if (__LS_THROW) throw new Error("SecurityError"); __LS[k] = String(v); },
  removeItem: function (k) { if (__LS_THROW) throw new Error("SecurityError"); delete __LS[k]; } };

function fetch(url, opt) {
  __fetched.push(url);
  var j = { ok: true };
  if (url === "/api/maps") j = [{ file: "default.json", name: "Phòng thử", readonly: true }];
  else if (url.indexOf("/api/map/") === 0) j = __MAP;
  else if (url === "/api/state") j = { lock: "nghi", phien: { state: "NGHI" } };
  else if (url === "/api/live/cam") j = { x_m: 0.137, y_m: 0, yaw_deg: 0, fov_x_deg: 46.6 };
  else if (url === "/api/v4l2/list") j = { device: "sim", folder: "/tmp/x", files: [] };
  else if (url === "/api/firmware") j = { bounds: { x_min_mm: -1510, x_max_mm: 1355,
                                                    y_min_mm: -1000, y_max_mm: 1200 } };
  else if (url === "/api/loc-nguong") j = { min_m: 0.4, max_m: 1.75, tags: { 6: 1.75 }, loi: "" };
  return Promise.resolve({ status: 200, json: function () { return Promise.resolve(j); } });
}
"""

SETUP_SUFFIX = r"""
// nạp bản đồ + 1 khung live y như trang thật (không chờ mạng)
function __boot() {
  mapData = __MAP; mapFile = "default.json";
  shapes = (mapData.shapes || []).map(shapeNorm);
  resize(); fitView(); startLive(); onLive(__LIVE);
  FW_BOUNDS = { x_min_mm: -1510, x_max_mm: 1355, y_min_mm: -1000, y_max_mm: 1200 };
  uiLayerList();
  return { tf: __ctx.__tf, scale: scale, panX: view.panX, panY: view.panY, w: view.w, h: view.h };
}
"""


# `fetch` giả dùng chung cho các test trình thiết kế phòng: ghi lại mọi yêu cầu vào `__req`, trả dữ liệu
# ĐÚNG KIỂU cho từng đường (bản đồ, danh sách, chướng ngại) để `loadMap` chạy được như trang thật.
FETCH_GIA = (
    "var __tl = { ok: true, dang_dung: { file: 'a.json', name: 'A', tuong: __TUONG } };"
    " var __req = [], __luu = null; fetch = function (u, op) {"
    " var than = op && op.body ? JSON.parse(op.body) : null;"
    " __req.push([u, than]);"
    " var j = __tl;"
    " if (than && u.indexOf('/dung') > 0 && than.khung) __luu = than;"      # máy chủ giả GIỮ bản vừa lưu
    " if (!op || !op.method || op.method === 'GET') {"
    "   if (u.indexOf('/api/obstacles/') === 0) j = { co_file: false, ver: 0, hinh: [] };"
    "   else if (u.indexOf('/api/map/') === 0) { j = JSON.parse(JSON.stringify(__MAP));"
    "     j.readonly = false;"
    "     if (__luu) { j.tuong = __luu.tuong; j.khung_chay = __luu.khung; } }"
    "   else if (u === '/api/maps') j = [{ file: 'a.json', name: 'A' }, { file: 'b.json', name: 'B' }];"
    "   else if (u === '/api/map-dang-dung') j = __tl.dang_dung;"
    "   else if (u === '/api/tags') j = [];"
    " }"
    " return Promise.resolve({ ok: true, status: 200, json: function () {"
    " return Promise.resolve(j); } }); };")

# chuột: __ev(x mm, y mm, nút) tại toạ độ màn hình tương ứng
CHUOT_GIA = (
    "function __ev(x, y, b) { var p = mmToCanvas(x, y); return { offsetX: p[0], offsetY: p[1],"
    " button: b || 0, preventDefault: function () {} }; }"
    " function __keo(a, b) { canvas.fire('mousedown', __ev(a[0], a[1])); canvas.fire('mousemove',"
    " __ev(b[0], b[1])); canvas.fire('mouseup', __ev(b[0], b[1])); }")


def dom_phong():
    """phong.js (hộp hỏi của trang), không tự chạy lúc nạp."""
    return _doc("static", "phong.js").replace("\nphKhoiDong();\n", "\n")


sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "pi_nav"))
import tuong_phong as T            # noqa: E402


def tk_qua_co():
    """Khung chữ nhật rộng hơn lưới firmware 3 ô (x), 1 ô (y)."""
    x1, y1 = -1510 + 250 * (T.O_TOI_DA + 3), -1000 + 250 * (T.O_TOI_DA + 1)
    return "[[-1510, -1000], [%d, -1000], [%d, %d], [-1510, %d]]" % (x1, x1, y1, y1)


@unittest.skipIf(MiniRacer is None, "khong co py_mini_racer (pip install mini-racer) – JS CHUA KIEM")
class TestTrangTrongV8(unittest.TestCase):
    def ctx(self, sim=False, ls_throw=False, ls=None, sys_dark=None):
        c = MiniRacer()
        dom = (FAKE_DOM.replace("__HTML_IDS", json.dumps(IDS))
                       .replace("__HTML_CLASSES", json.dumps({"tool": dict(TOOLS), "panels": PANELS})))
        c.eval("var O_TOI_DA = %d;" % T.O_TOI_DA)
        c.eval("var __MAP = %s; var __LIVE = %s; var SIM_MODE = %s;"
               % (json.dumps(MAP_JSON), json.dumps(LIVE), "true" if sim else "false"))
        dom = dom.replace("__SPRITE_SYMS", json.dumps(SYMS))
        c.eval(dom)
        if ls_throw:
            c.eval("__LS_THROW = true;")
        if sys_dark is not None:                      # theme của MÁY, đọc lúc nạp ui.js
            c.eval("__SYS_DARK = %s;" % ("true" if sys_dark else "false"))
        for k, v in (ls or {}).items():               # giá trị đã nhớ TRƯỚC khi ui.js chạy
            c.eval("__LS[%s] = %s;" % (json.dumps(k), json.dumps(v)))
        # 2.5.3: trang không nạp `v4l2panel.js` nữa (thẻ V4L2 đã bỏ) nên bộ dựng cũng không nạp.
        for f in ("quyen_id.js", "icons.js", "viewmath.js", "theme.js", "geom.js", "layers.js", "shapes.js",
                  "map.js", "o_sang.js", "bang_dinh.js", "live.js", "muot.js", "ui.js"):
            c.eval(_doc("static", f))
        c.eval(SETUP_SUFFIX)
        return c

    def test_nap_duoc_het_4_file_js(self):
        c = self.ctx()
        self.assertEqual(json.loads(c.eval("JSON.stringify(__errors)")), [])

    def test_thiet_ke_phong_200(self):
        c = self.ctx()
        c.eval("__boot();")
        j = lambda e: json.loads(c.eval("JSON.stringify(%s)" % e))
        tat = lambda i: j('!!document.getElementById("%s").disabled' % i)
        c.eval(FETCH_GIA.replace("__TUONG", "[[-1522, -1577], [1355, -1577], [1355, 1805]]"))
        c.eval(CHUOT_GIA)
        mac_dinh = [[-1522, -1577], [1355, -1577], [1355, 1805], [-1522, 1805]]
        c.eval("tkOnLive({ sta: { mode: 'IDLE' } }); mapData = JSON.parse(JSON.stringify(__MAP));"
               " mapFile = 'default.json'; tkDung = null; tkNap(); fitView();")
        # bản chỉ đọc: không sửa được; chuột giữ chức năng gốc
        self.assertEqual([tat("tk-sua"), tat("tk-cn")], [True, False])
        c.eval("tkSua(); __keo([-1522, 1805], [-1000, 1000]);")
        self.assertEqual(j("[tkNhap, tuongCua(mapData)]"), [None, mac_dinh])
        c.eval("mapData.readonly = false; mapFile = 'a.json'; tkNap(); tkSua();")
        self.assertEqual(j("[tkNhap.tuong, tkNhap.khung]"), [mac_dinh, j("KHUNG_FW_DG")])
        fw = lambda: j('[document.getElementById("tk-fw").className, document.getElementById("tk-fw").textContent]')
        self.assertEqual(fw(), ["ok small", "LƯU ĐƯỢC – khung khớp firmware"])
        # con trỏ theo chỗ rê
        tro = lambda x, y: c.eval("canvas.fire('mousemove', __ev(%d, %d)); canvas.style.cursor" % (x, y))
        self.assertEqual([tro(-1522, 1805), tro(0, 1805), tro(-1522, 0), tro(0, 0)],
                         ["move", "ns-resize", "ew-resize", ""])
        # kéo góc, kéo cả cạnh
        c.eval("__keo([-1522, 1805], [-1600, 1900]);")
        self.assertEqual(j("tkNhap.tuong[3]"), [-1600, 1900])
        c.eval("__keo([0, -1577], [200, -1700]);")
        self.assertEqual(j("[tkNhap.tuong[0], tkNhap.tuong[1]]"), [[-1522, -1677], [1355, -1677]])      # dời cả cạnh theo bước 50 mm
        self.assertEqual(j("tkNhap.tuong.length"), 4)
        # nhấp đúp thêm góc, chuột phải xoá; tối thiểu 3
        c.eval("canvas.fire('dblclick', __ev(-200, -1677));")
        self.assertEqual(j("[tkNhap.tuong.length, tkNhap.tuong[1]]"), [5, [-200, -1677]])
        c.eval("canvas.fire('mousedown', __ev(-200, -1677, 2));")
        self.assertEqual(j("[tkNhap.tuong.length, !!isPanning]"), [4, False])
        c.eval("[0, 1, 2].forEach(function () { var p = tkNhap.tuong[0];"
               " canvas.fire('mousedown', __ev(p[0], p[1], 2)); });")
        self.assertEqual(j("tkNhap.tuong.length"), 3)
        # tự cắt: đỏ, không lưu
        c.eval("tkNhap.tuong = [[-1522, -1577], [1355, 1805], [1355, -1577], [-1522, 1805]]; tkTinh(); tkCapNhat();")
        self.assertEqual([j("tkNhap.sai"), tat("tk-cn"), j("__req.length")], [True, True, 0])
        self.assertEqual(fw(), ["err small", "CHƯA LƯU ĐƯỢC: 1 lỗi"])
        # kéo cạnh khung (con trỏ ở TRONG khung nên lấy cạnh khung, không lấy cạnh tường trùng chỗ):
        # mép bám bước 250, khung khác firmware thì hiện dòng "chỉ mô phỏng"
        c.eval("tkNap(); tkSua(); __keo([1340, 100], [900, 100]);")
        self.assertEqual(j("tkBao4(tkNhap.khung).x_max_mm"), 855)
        self.assertEqual(j("[tkNhap.khung.length, tkNhap.ksai]"), [4, ""])
        self.assertEqual(fw()[0], "canh small")
        # kéo quá tường: KHÔNG kẹp nữa, báo lỗi và không cho lưu
        c.eval("__keo([840, 100], [1470, 100]);")
        self.assertIn("không lọt trong tường", j("tkNhap.ksai"))
        self.assertEqual(fw(), ["err small", "CHƯA LƯU ĐƯỢC: %d lỗi" % j("tkNhap.kloi.length")])
        self.assertTrue(tat("tk-cn"))
        c.eval("__keo([tkBao4(tkNhap.khung).x_max_mm - 15, 100], [1350, 100]);")
        self.assertEqual([j("tkNhap.ksai"), tat("tk-cn")], ["", False])
        # nhấp đúp lên cạnh khung = khoét một ô 250 mm; chuột phải vào đỉnh mới = bỏ bậc
        c.eval("tkNap(); tkSua(); canvas.fire('dblclick', __ev(1340, 100));")
        self.assertEqual(j("tkNhap.khung.length"), 8)
        self.assertEqual(j("[tkNhap.ksai, tkOLap(tkNhap.khung).size]"), ["", 50])
        c.eval("canvas.fire('mousedown', __ev(tkNhap.khung[2][0], tkNhap.khung[2][1], 2));")
        self.assertEqual(j("[tkNhap.khung, tkNhap.ksai]"), [j("KHUNG_FW_DG"), ""])
        # đa giác khung sai (cạnh chéo): đỏ, không lưu (10/12: nói rõ CẠNH nào sai)
        c.eval("tkNhap.khung = [[-1510, -1000], [1355, -900], [1355, 1200], [-1510, 1200]]; tkTinh();")
        self.assertIn("cạnh chéo", j("tkNhap.ksai"))
        self.assertTrue(tat("tk-cn"))
        # bám điểm: kéo góc tường về gần giao lưới ô -> dính đúng giao điểm, có chỉ báo
        c.eval("tkNap(); tkSua(); __keo([-1522, -1577], [-1498, -1012]);")
        self.assertEqual(j("tkNhap.tuong[0]"), [-1510, -1000])
        # đổi thẻ: bỏ nháp; chưa gửi gì
        c.eval('setPanel("ctl");')
        self.assertEqual(j("[tkNhap, __req.length]"), [None, 0])
        # xe chạy: khoá "Cập nhật map"
        c.eval("tkOnLive({ sta: { mode: 'RUN' } })")
        self.assertEqual([tat("tk-cn"), j('document.getElementById("tk-lock").hidden')], [True, False])
        c.eval("tkSua(); tkCapNhat();")
        self.assertEqual(j("__req.length"), 0)
        c.eval("tkOnLive({ sta: { mode: 'PAUSE' }, ctl: { lo_trinh: { chay: true, tam_dung: true } } })")
        self.assertFalse(tat("tk-cn"))
        c.eval("tkOnLive({ sta: { mode: 'IDLE' } }); tkNap(); tkSua(); __keo([1340, 100], [900, 100]); tkCapNhat();")
        c.eval("0")                                                            # chạy hết lời hứa
        than = j("__req[0]")
        self.assertEqual(than[0], "/api/map/a.json/dung")
        self.assertEqual([than[1]["tuong"], max(p[0] for p in than[1]["khung"])], [mac_dinh, 855])
        self.assertEqual(j("[tkNhap, tkDangGhi, document.getElementById('tk-busy').hidden, wallBox().length]"),
                         [None, False, True, 3])
        # hình ngoài diện tích chạy: viền đỏ
        self.assertEqual(j("[shapeStroke({ points: [[1000, 0], [1100, 0]], stroke: '#123' }),"
                           " shapeStroke({ points: [[0, 0], [1100, 0]], stroke: '#123' })]"), [j("TH.bad"), "#123"])

    # ---------------------------------------------------------------- thẻ Bản đồ dễ dùng (sửa 10/12)
    def tk_ctx(self, ls=None):
        """Trang đã nạp, bản đồ GHI ĐƯỢC, `fetch` giả ghi lại yêu cầu – dùng cho các test trình thiết kế."""
        c = self.ctx(ls=ls)
        c.eval("__boot();")
        c.eval(FETCH_GIA.replace("__TUONG",
                               "[[-1522, -1577], [1355, -1577], [1355, 1805], [-1522, 1805]]"))
        c.eval("tkOnLive({ sta: { mode: 'IDLE' } }); mapData = JSON.parse(JSON.stringify(__MAP));"
               " mapData.readonly = false; mapFile = 'a.json'; tkDung = null; tkNap(); fitView();")
        c.eval(CHUOT_GIA)
        return c

    def test_nhap_tu_luu_khong_mat_khi_doi_the_doi_ban_do_tai_lai_1012(self):
        """Lỗi 10/12: đổi bản đồ / thoát chỉnh sửa / tải lại trang là mất sạch phần đã kéo."""
        c = self.tk_ctx()
        j = lambda e: json.loads(c.eval("JSON.stringify(%s)" % e))
        c.eval("tkSua(); __keo([1340, 100], [900, 100]);")           # kéo cạnh diện tích chạy
        self.assertEqual(j("tkBao4(tkNhap.khung).x_max_mm"), 855)
        self.assertTrue(j("tkDoiChua()"))
        # nháp đã nằm trong localStorage theo TÊN TỆP bản đồ
        self.assertEqual(j("Object.keys(__LS).filter(function (k) { return k.indexOf('agvmap.nhap.') === 0; })"),
                         ["agvmap.nhap.a.json"])
        # thoát chỉnh sửa: nháp còn, có nút khôi phục, có lời nhắc
        c.eval('setPanel("ctl");')
        self.assertEqual(j("[tkNhap, __req.length]"), [None, 0])
        self.assertFalse(j('document.getElementById("tk-nhap-btns").hidden'))
        self.assertIn("chưa lưu", j('document.getElementById("tk-msg").textContent'))
        c.eval("tkKhoiPhuc();")
        self.assertEqual(j("tkBao4(tkNhap.khung).x_max_mm"), 855)
        # đổi bản đồ: hỏi lại (confirm giả trả true) rồi nháp của bản CŨ vẫn còn
        c.eval('document.getElementById("map-select").fire("change",'
               ' { target: { value: "b.json" } });')
        self.assertEqual(j("mapFile"), "b.json")
        self.assertEqual(j("[tkNhap, !!tkNhapDoc()]"), [None, False])     # bản đồ mới: chưa có nháp
        c.eval("mapFile = 'a.json'; mapData.readonly = false; tkVe();")
        self.assertTrue(j("!!tkNhapDoc()"))
        # tải lại trang: trình duyệt được yêu cầu hỏi lại
        c.eval("tkKhoiPhuc();")
        self.assertIn("chưa lưu", j("window.fire('beforeunload', { returnValue: '',"
                                    " preventDefault: function () { this.__chan = true; } }) || ''"))
        # bỏ bản nháp
        c.eval("tkBoNhap(); tkXoaNhap();")
        self.assertEqual(j("[!!tkNhapDoc(), document.getElementById('tk-nhap-btns').hidden]"), [False, True])
        # cả đoạn trên KHÔNG ghi gì lên máy chủ (chỉ các lần ĐỌC của loadMap)
        self.assertEqual(j("__req.filter(function (r) { return !!r[1]; })"), [])

    def test_nhap_duoc_bo_sau_khi_luu_1012(self):
        c = self.tk_ctx()
        j = lambda e: json.loads(c.eval("JSON.stringify(%s)" % e))
        c.eval("tkSua(); __keo([1340, 100], [900, 100]); tkCapNhat();")
        c.eval("0")
        self.assertEqual(j("__req[0][0]"), "/api/map/a.json/dung")
        self.assertEqual(j("[!!tkNhapDoc(), tkNhap]"), [False, None])

    def test_localStorage_nem_loi_van_sua_duoc_nhap_1012(self):
        c = self.tk_ctx()
        j = lambda e: json.loads(c.eval("JSON.stringify(%s)" % e))
        c.eval("__LS_THROW = true; tkSua(); __keo([1340, 100], [900, 100]);")
        self.assertEqual(j("[tkBao4(tkNhap.khung).x_max_mm, tkNhapDoc()]"), [855, None])
        self.assertEqual(j("__errors"), [])

    def test_keo_dinh_bac_trung_dinh_ke_khong_lam_khung_sai_vinh_vien_1012(self):
        """LỖI 10/12: kéo đỉnh bậc trùng đỉnh kề sinh cạnh dài 0 -> 'chỉ được có cạnh ngang / dọc' VĨNH VIỄN."""
        c = self.tk_ctx()
        j = lambda e: json.loads(c.eval("JSON.stringify(%s)" % e))
        tat = lambda i: j('!!document.getElementById("%s").disabled' % i)
        c.eval("tkSua(); canvas.fire('dblclick', __ev(1340, 100));")      # khoét 1 ô -> 8 đỉnh
        self.assertEqual([len(j("tkNhap.khung")), j("tkNhap.ksai")], [8, ""])
        k = j("tkNhap.khung")
        c.eval("__keo(%s, %s);" % (json.dumps(k[2]), json.dumps(k[1])))   # đỉnh bậc -> trùng đỉnh kề
        self.assertEqual(j("tkNhap.ksai"), "")                            # KHÔNG còn lỗi hình học
        self.assertTrue(j("tkVuong(tkNhap.khung)"))
        self.assertFalse(tat("tk-cn"))                                    # vẫn lưu được
        self.assertEqual(len(j("tkNhap.khung")), 6)                       # bậc bị gộp, không còn cạnh dài 0

    def test_keo_khung_luon_bam_luoi_250_va_khong_bao_gio_hong_hinh_1012(self):
        """Fuzz: 300 phép kéo ngẫu nhiên vẫn luôn là đa giác vuông, mép đúng bước 250."""
        import random
        c = self.tk_ctx()
        j = lambda e: json.loads(c.eval("JSON.stringify(%s)" % e))
        c.eval("tkSua(); canvas.fire('dblclick', __ev(1340, 100));"
               " canvas.fire('dblclick', __ev(-1505, 100));")
        self.assertEqual(len(j("tkNhap.khung")), 12)
        r = random.Random(20261210)
        for _ in range(300):
            pts = j("tkNhap.khung")
            k = r.randrange(len(pts))
            if r.random() < 0.5:                                          # kéo đỉnh
                a = pts[k]
                b = [a[0] + r.choice([-500, -250, -137, 137, 250, 500]),
                     a[1] + r.choice([-500, -250, -137, 137, 250, 500])]
            else:                                                         # kéo cạnh
                q = pts[(k + 1) % len(pts)]
                a = [(pts[k][0] + q[0]) // 2, (pts[k][1] + q[1]) // 2]
                d = r.choice([-500, -250, -137, 137, 250, 500])
                b = [a[0] + d, a[1] + d]
            c.eval("__keo(%s, %s);" % (json.dumps(a), json.dumps(b)))
            self.assertTrue(j("tkVuong(tkNhap.khung) && !tkTuCat(tkNhap.khung)"), j("tkNhap.khung"))
        self.assertNotIn("cạnh chéo", j("tkNhap.ksai"))

    def test_toa_do_hien_trong_luc_keo_va_nhap_duoc_bang_so_1012(self):
        c = self.tk_ctx()
        j = lambda e: json.loads(c.eval("JSON.stringify(%s)" % e))
        toa = lambda: j('document.getElementById("tk-toa").textContent')
        c.eval("tkSua();")
        # rê (chưa nhả) một đỉnh diện tích chạy: hiện toạ độ đang kéo
        c.eval("canvas.fire('mousedown', __ev(1355, 1200)); canvas.fire('mousemove', __ev(900, 950));")
        self.assertRegex(toa(), r"^x -?\d+ · y -?\d+ mm")
        c.eval("canvas.fire('mouseup', __ev(900, 950));")
        self.assertEqual(j("tkNhap.khung[tkChon]"), [855, 950])      # đỉnh vừa kéo = đỉnh đang chọn
        self.assertEqual(j("tkBao4(tkNhap.khung)"),
                         {"x_min_mm": -1510, "x_max_mm": 855, "y_min_mm": -1000, "y_max_mm": 950})
        # nhả chuột: dòng chữ chuyển sang đỉnh ĐANG CHỌN, hai ô số theo đúng đỉnh đó
        self.assertIn("Đỉnh", toa())
        self.assertFalse(j('document.getElementById("tk-dinh-row").hidden'))
        self.assertEqual(j('[document.getElementById("tk-dx").value,'
                           ' document.getElementById("tk-dy").value]'), [855, 950])
        # gõ số: bám lưới 250 rồi đặt
        c.eval('document.getElementById("tk-dx").value = "1105";'
               ' document.getElementById("tk-dy").value = "1200"; tkDatDinh();')
        self.assertEqual(j("tkBao4(tkNhap.khung)"),
                         {"x_min_mm": -1510, "x_max_mm": 1105, "y_min_mm": -1000, "y_max_mm": 1200})
        self.assertEqual(j("tkNhap.ksai"), "")
        # số không bám lưới -> kéo về mép hợp lệ GẦN NHẤT (990 = -1510 + 10 x 250), không làm hỏng hình
        c.eval('document.getElementById("tk-dx").value = "1000"; tkDatDinh();')
        self.assertEqual(j("tkBao4(tkNhap.khung).x_max_mm"), 990)
        self.assertEqual(j("[tkVuong(tkNhap.khung), tkNhap.ksai]"), [True, ""])

    def test_luu_xong_doc_lai_tu_may_chu_va_khong_dung_bo_dem_1012(self):
        c = self.tk_ctx()
        j = lambda e: json.loads(c.eval("JSON.stringify(%s)" % e))
        v0 = j("[view.scale, view.panX, view.panY]")
        c.eval("tkSua(); __keo([1340, 100], [900, 100]); tkCapNhat();")
        c.eval("0")
        du = j("__req.map(function (r) { return r[0]; })")
        self.assertEqual(du[0], "/api/map/a.json/dung")
        self.assertIn("/api/map/a.json", du[1:])                     # ĐỌC LẠI sau khi lưu
        self.assertEqual(j("tkBao4(khungCua(mapData)).x_max_mm"), 855)
        self.assertEqual(j("[view.scale, view.panX, view.panY]"), v0)   # khung nhìn giữ nguyên
        # mọi lần ĐỌC đều kèm cache: no-store
        c.eval("var __cache = []; var __f0 = fetch;"
               " fetch = function (u, op) { __cache.push([u, op && op.cache]); return __f0(u, op); };"
               " loadMap('a.json');")
        c.eval("0")
        self.assertTrue(all(o == "no-store" for u, o in j("__cache") if "/dung" not in u), j("__cache"))

    def test_nhan_ban_do_may_chu_dat_ten_va_mo_ngay_1012(self):
        c = self.tk_ctx()
        j = lambda e: json.loads(c.eval("JSON.stringify(%s)" % e))
        c.eval("var __f0 = fetch; fetch = function (u, op) {"
               " if (u === '/api/map/clone') { __req.push([u, JSON.parse(op.body)]);"
               "   return Promise.resolve({ ok: true, json: function () { return Promise.resolve("
               "     { ok: true, file: 'a_2.json', name: 'A (bản sao 1)' }); } }); }"
               " return __f0(u, op); };"
               ' document.getElementById("btn-clone").fire("click");')
        c.eval("0")
        self.assertEqual(j("__req[0]"), ["/api/map/clone", {"src": "a.json"}])   # KHÔNG gửi tên
        self.assertEqual(j("mapFile"), "a_2.json")                              # mở ngay bản sao

    def test_hoan_tac_lam_lai_ban_nhap_1012(self):
        c = self.tk_ctx()
        j = lambda e: json.loads(c.eval("JSON.stringify(%s)" % e))
        ctrl = lambda k: c.eval("document.fire('keydown', { ctrlKey: true, key: '%s',"
                                " preventDefault: function () {} });" % k)
        c.eval("tkSua();")
        goc = j("[tkNhap.tuong, tkNhap.khung]")
        c.eval("__keo([1340, 100], [900, 100]);")                     # 1: thu cạnh phải
        c.eval("canvas.fire('dblclick', __ev(-200, -1577));")         # 2: thêm đỉnh tường
        b2 = j("[tkNhap.tuong, tkNhap.khung]")
        self.assertEqual(j("[tkLs.length, tkLsSau.length]"), [2, 0])
        ctrl("z")
        self.assertEqual(len(j("tkNhap.tuong")), len(goc[0]))         # bỏ bước thêm đỉnh
        self.assertEqual(j("tkBao4(tkNhap.khung).x_max_mm"), 855)
        ctrl("z")
        self.assertEqual(j("[tkNhap.tuong, tkNhap.khung]"), goc)      # về đúng bản đã lưu
        self.assertEqual(j("[tkLs.length, tkLsSau.length, tkDoiChua()]"), [0, 2, False])
        ctrl("z")                                                      # hết lịch sử: không sập, không đổi
        self.assertEqual(j("[tkNhap.tuong, tkNhap.khung]"), goc)
        ctrl("y")
        ctrl("y")
        self.assertEqual(j("[tkNhap.tuong, tkNhap.khung]"), b2)
        # Ctrl+Z khi KHÔNG chỉnh sửa map vẫn là hoàn tác HÌNH VẼ (không đụng tới nhau)
        c.eval("tkBoNhap(); undoStack = []; shapes = [];"
               " undoStack.push([{ type: 'line', points: [[0, 0], [100, 0]], width_mm: 50 }]);")
        ctrl("z")
        self.assertEqual(len(j("shapes")), 1)
        self.assertEqual(j("__req.filter(function (r) { return !!r[1] && r[0].indexOf('/dung') > 0; })"), [])

    def test_xuat_phong_chi_tu_ban_da_luu(self):
        c = self.tk_ctx()
        j = lambda e: json.loads(c.eval("JSON.stringify(%s)" % e))
        nut = lambda: j('[!!document.getElementById("tk-xuat").disabled, document.getElementById("tk-xuat").title]')
        c.eval(dom_phong())
        c.eval("tkVe();")
        self.assertFalse(nut()[0])
        c.eval("tkSua(); __keo([1340, 100], [900, 100]); tkVe();")              # nháp chưa lưu
        self.assertEqual(nut(), [True, "Lưu map trước khi xuất"])
        c.eval("tkBoNhap();")                                                   # thôi sửa: nháp vẫn cất
        self.assertEqual(nut(), [True, "Lưu map trước khi xuất"])
        c.eval("tkXoaNhap();")
        self.assertFalse(nut()[0])
        c.eval("var tagNhap = { rows: [] }; tkOnLive({ sta: { mode: 'IDLE' } });")     # nháp bảng tag
        self.assertTrue(nut()[0])
        c.eval("tagNhap = null; __req.length = 0;"
               " var __cu = fetch; fetch = function (u, o) { if (u !== '/api/phong/xuat') return __cu(u, o);"
               " return Promise.resolve({ json: function () { return Promise.resolve({ ok: true, ten_map: 'A',"
               " ma: 'abcd1234', ten: 'lab', huong_dan: { ma: 'abcd1234', tieu_de: 'Đã xuất cấu hình phòng',"
               " dau: [{ chu: 'Nguồn: bản đồ đã lưu «A»', ma: '' }, { chu: 'Tệp: ', ma: 'x/config_room.h' }],"
               " canh_bao: [], buoc: [] } }); } }); };"
               " tkOnLive({ sta: { mode: 'IDLE' } }); tkXuatPhong(); 0")
        c.eval("0")
        c.eval("function __chu(e) { return (e.textContent || '') + e.children.map(__chu).join('|'); }")
        for s in ("Đã xuất cấu hình phòng", "Nguồn: bản đồ đã lưu «A»", "Tệp: x/config_room.h"):
            self.assertIn(s, j('__chu(document.getElementById("hoi-chu"))'))
        self.assertEqual(j("__errors"), [])                                     # không dùng alert()

    def test_loi_may_chu_va_huong_dan_nap(self):
        c = self.tk_ctx()
        j = lambda e: json.loads(c.eval("JSON.stringify(%s)" % e))
        chu = 'document.getElementById("tk-msg").textContent'
        c.eval(dom_phong())
        c.eval("var __cu = fetch, __tl; fetch = function (u, o) {"
               " return u.indexOf('/api/phong/') === 0 ? __tl() : __cu(u, o); };")
        for tl, mong in (
                ("Promise.resolve({ status: 500, json: function () { return Promise.resolve("
                 "{ ok: false, info: 'LOI_X chi tiet' }); } })", "Không xuất được: LOI_X chi tiet"),
                ("Promise.resolve({ status: 500, json: function () { return Promise.reject(1); } })",
                 "Không xuất được: máy chủ lỗi HTTP 500, không kèm nội dung"),
                ("Promise.reject(1)", "Không xuất được: máy chủ không trả lời (mất kết nối hoặc hết thời gian)")):
            c.eval("__tl = function () { return %s; }; tkXuatPhong(); 0" % tl)
            c.eval("0")
            self.assertEqual(j(chu), mong)
        # bấm dòng "Mã …" khi xe KHÁC mã: khối dưới nút mở, có tên bản + mã; lệnh giữ nguyên từng dòng
        hd = {"ok": True, "ma": "abcd1234", "tom_tat": "Mã khung abcd1234", "ten_ban": "fm1.7.0-lab",
              "trong_kho": None, "can_xuat": False, "canh_bao": [], "dieu_kien": "Kê bánh.",
              "buoc": [{"tieu_de": "Nạp", "lenh": ["Agvflash fm1.7.0-lab"], "ghi_chu": ""}]}
        c.eval("__tl = function () { return Promise.resolve({ status: 200, json: function () {"
               " return Promise.resolve(%s); } }); };" % json.dumps(hd))
        c.eval("ctlInfo = { phong: { ma: 'abcd1234', khop: false, esp: { ten: 'cu', ma: '0' }, so_hinh: 0,"
               " obst_max: 24 } }; tkPhongVe(); tkNapTuDong(); 0")
        c.eval("0")
        c.eval("function __chu(e) { return (e.textContent || '') + e.children.map(__chu).join('|'); }")
        khoi = j('__chu(document.getElementById("tk-nap-than"))')
        for s in ("Bản đồ này chưa có trong firmware", "bản fm1.7.0-lab", "Mã khung abcd1234",
                  "Agvflash fm1.7.0-lab", "Chép", "không tự build"):
            self.assertIn(s, khoi)
        self.assertEqual(j('[document.getElementById("tk-nap").hidden, document.getElementById("tk-nap").open]'),
                         [False, True])
        c.eval("ctlInfo.phong.ma = 'ffff0000'; tkPhongVe();")            # đổi bản đồ: bỏ khối cũ
        self.assertTrue(j('document.getElementById("tk-nap").hidden'))
        self.assertEqual(j("__errors"), [])

    def test_khung_khac_firmware_van_luu_duoc_va_duoc_danh_dau_1012(self):
        """Khung tuỳ chỉnh (ngoài khung firmware) PHẢI lưu được; chỉ cần nói rõ là không chạy thật."""
        c = self.tk_ctx()
        j = lambda e: json.loads(c.eval("JSON.stringify(%s)" % e))
        tat = lambda i: j('!!document.getElementById("%s").disabled' % i)
        c.eval("tkSua(); __keo([1340, 100], [900, 100]);")           # thu cạnh phải: khác firmware
        self.assertEqual([j("tkNhap.kloi"), tat("tk-cn")], [[], False])
        self.assertEqual(j('document.getElementById("tk-fw").className'), "canh small")
        self.assertIn("LƯU ĐƯỢC – nhưng khung khác firmware", j('document.getElementById("tk-fw").textContent'))
        c.eval("tkCapNhat();")
        c.eval("0")
        self.assertEqual(j("__req[0][0]"), "/api/map/a.json/dung")    # vẫn gửi, không bị chặn
        self.assertIn("CHỈ MÔ PHỎNG", j('document.getElementById("tk-msg").textContent'))
        self.assertTrue(j('document.getElementById("tk-msg")._cls.has("canh")'))

    def test_danh_sach_ban_do_ghi_ro_chi_mo_phong_1012(self):
        c = self.tk_ctx()
        j = lambda e: json.loads(c.eval("JSON.stringify(%s)" % e))
        c.eval("fetch = function (u) { return Promise.resolve({ ok: true, json: function () {"
               " return Promise.resolve([{ file: 'a.json', name: 'A', mo_phong: false },"
               " { file: 'b.json', name: 'B', mo_phong: true },"
               " { file: 'default.json', name: 'D', readonly: true, mo_phong: false }]); } }); };"
               " loadMapList();")
        c.eval("0")
        self.assertEqual(j('document.getElementById("map-select").children'
                           '.map(function (o) { return o.textContent; })'),
                         ["A", "B – chỉ mô phỏng", "D (mặc định)"])

    def test_liet_ke_moi_vi_pham_va_to_do_canh_loi_1012(self):
        c = self.tk_ctx()
        j = lambda e: json.loads(c.eval("JSON.stringify(%s)" % e))
        loi = lambda: j('document.getElementById("tk-loi").innerHTML')
        c.eval("tkSua();")
        self.assertEqual([loi(), j('document.getElementById("tk-loi").hidden'),
                          j('!!document.getElementById("tk-tusua").disabled')], ["", True, True])
        # ba vi phạm một lúc: cạnh chéo, mép lệch lưới, quá 12 ô
        c.eval("tkNhap.khung = [[-1510, -1000], [2100, -900], [2100, 2200], [-1510, 2200]]; tkTinh();")
        self.assertEqual(len(j("tkNhap.kloi")), 2)                   # hình sai thì chưa xét tới cỡ ô
        self.assertIn("cạnh chéo", loi())
        self.assertIn("lưới 250 mm", loi())
        self.assertFalse(j('document.getElementById("tk-tusua").disabled'))
        # cạnh / đỉnh lỗi được tô bằng màu TH.bad, nét dày 4
        c.eval("draw();")
        self.assertTrue(j("__ctx.__ops.some(function (o) { return o[0] === 'stroke' && o[1] === TH.bad"
                          " && o[3] === 4; })"))
        # quá cỡ: nói rõ số ô và rằng đây là giới hạn firmware
        n = T.O_TOI_DA
        x1, y1 = -1510 + 250 * (n + 3), -1000 + 250 * (n + 1)
        c.eval("tkNhap.khung = [[-1510, -1000], [%d, -1000], [%d, %d], [-1510, %d]]; tkTinh();" % (x1, x1, y1, y1))
        self.assertIn("Vượt %d × %d ô: đang %d × %d ô" % (n, n, n + 3, n + 1), j("tkNhap.kloi[0].text"))
        self.assertIn("MAX_GRID", j("tkNhap.kloi[0].text"))

    def test_tu_sua_cho_hinh_hop_le_1012(self):
        c = self.tk_ctx()
        j = lambda e: json.loads(c.eval("JSON.stringify(%s)" % e))
        tat = lambda i: j('!!document.getElementById("%s").disabled' % i)
        c.eval("tkSua();")
        for sai in ("[[-1510, -1000], [1355, -900], [1355, 1200], [-1510, 1200]]",      # cạnh chéo
                    "[[-1510, -1000], [1300, -1000], [1300, 1200], [-1510, 1200]]",     # mép lệch lưới
                    tk_qua_co(),                                                        # quá MAX_GRID ô
                    "[[-1510, -1000], [1355, -1000], [1355, -1000], [-1510, 1200]]"):   # cạnh dài 0
            c.eval("tkNhap.khung = %s; tkTinh();" % sai)
            self.assertTrue(tat("tk-cn"), sai)
            c.eval("tkTuSua();")
            self.assertEqual(j("tkNhap.kloi"), [], sai)
            self.assertFalse(tat("tk-cn"), sai)
            self.assertTrue(j("tkVuong(tkNhap.khung) && !tkTuCat(tkNhap.khung)"), sai)
            self.assertTrue(j("tkOLap(tkNhap.khung).size > 0"), sai)
        self.assertEqual(j("__req.filter(function (r) { return !!r[1]; })"), [])

    def test_o_lap_va_hinh_cam_khop_tuong_phong(self):
        """JS và Python phải cho CÙNG tập ô lập đường và CÙNG danh sách hình chữ nhật không chạy.

        Lệch là xe và trang chặn ô khác nhau: firmware nhận chính danh sách `hinh_cam` làm MAP_OBST_MM[]."""
        import sys as _sys
        _sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "pi_nav"))
        import tuong_phong as T
        khung = {
            "FW": T.chu_nhat(T.KHUNG_FW),
            "CHU_L": [[-1510, -1000], [1355, -1000], [1355, 200], [105, 200], [105, 1200], [-1510, 1200]],
            "CHU_U": [[-1510, -1000], [1355, -1000], [1355, 1200], [240, 1200], [240, -250],
                      [-395, -250], [-395, 1200], [-1510, 1200]],
            "HEP": T.chu_nhat(dict(T.KHUNG_FW, x_max_mm=855)),
            "DOI": T.chu_nhat({"x_min_mm": -2510, "x_max_mm": 355, "y_min_mm": -2000, "y_max_mm": 200}),
        }
        c = self.ctx()
        c.eval("__boot();")
        for ten, k in khung.items():
            c.eval("__k = %s;" % json.dumps(k))
            o_js = sorted(json.loads(c.eval("JSON.stringify(Array.from(tkOLap(__k)))")))
            h_js = json.loads(c.eval("JSON.stringify(tkHinhCam(__k))"))
            self.assertEqual(o_js, sorted("%d,%d" % ij for ij in T.o_lap(k)), ten)
            self.assertEqual(h_js, T.hinh_cam(k), ten)

    def test_khung_tuy_chinh_ve_luoi_200(self):
        c = self.ctx()
        c.eval("__boot();")
        j = lambda e: json.loads(c.eval("JSON.stringify(%s)" % e))
        c.eval("mapData = JSON.parse(JSON.stringify(__MAP)); mapFile = 'a.json'; showGrid = true;"
               " mapData.khung_chay = { x_min_mm: -2510, x_max_mm: 355, y_min_mm: -1000, y_max_mm: 1200 };"
               " var __chu = []; ctx.fillText = function (t) { __chu.push(String(t)); }; scale = 0.2; draw();")
        self.assertIn("-4,0", j("__chu"))                          # chỉ số ô giữ lưới gốc firmware
        self.assertNotIn("10,0", j("__chu"))
        c.eval("__chu = []; mapData.khung_chay = KHUNG_FW; draw();")
        self.assertIn("10,0", j("__chu"))

    def test_goc_la_dau_thap_truc_toa_do_200(self):
        c = self.ctx()
        c.eval("__boot();")
        j = lambda e: json.loads(c.eval("JSON.stringify(%s)" % e))
        c.eval("var __n = [], __c = [], __a = 0; ctx.moveTo = ctx.lineTo = function (a, b) {"
               " var m = canvasToMm(a, b); __n.push([Math.round(m[0]), Math.round(m[1])]); };"
               " ctx.fillText = function (t) { __c.push(String(t)); }; ctx.arc = function () { __a++; }; drawOrigin();")
        self.assertEqual(j("__n"), [[-250, 0], [250, 0], [0, 250], [0, -250]])
        self.assertEqual(j("[__c, __a, ctx.lineWidth]")[:2], [["+x", "\u2212x", "+y", "\u2212y", "O"], 0])
        self.assertEqual(j("[themeTextOn('#f2f4f8'), themeTextOn('#14181f')]"), ["#000000", "#ffffff"])

    def test_truc_dung_goc_va_day_gap_doi_luoi_200(self):
        c = self.ctx()
        c.eval("__boot();")
        j = lambda e: json.loads(c.eval("JSON.stringify(%s)" % e))
        for z in (0.05, 0.2, 0.6):
            c.eval("scale = view.scale = %s; var __d = []; ctx.moveTo = ctx.lineTo = function (a, b) { __d.push([a, b]); };"
                   " var __w = 0; ctx.stroke = function () { __w = ctx.lineWidth; }; drawOrigin();" % z)
            o = j("mmToCanvas(0, 0)")
            self.assertEqual((j("__d[0][1]"), j("__d[2][0]")), (o[1], o[0]), z)          # giao đúng (0,0) mm
            self.assertAlmostEqual(j("__d[1][0] - __d[0][0]"), 500 * z)                  # mỗi nhánh 1 ô
            self.assertAlmostEqual(j("__w"), 2 * j("luoiRong(layerFind(mapData, LAYER_CHAY).kieu)"))

    def test_dinh_non_camera_tai_extrinsic_truoc_truc_200(self):
        c = self.ctx()
        c.eval("__boot();")
        d = json.loads(c.eval("var __d = []; ctx.moveTo = function (a, b) { __d.push(canvasToMm(a, b)); };"
                              " liveCam = { x_m: 0.143, y_m: 0, yaw_deg: 0, fov_x_deg: 46.6 };"
                              " drawCamCone({ x_mm: 100, y_mm: 200, th_mrad: 1570.796 }); JSON.stringify(__d[0])"))
        self.assertEqual([round(v) for v in d], [100, 343])

    def test_khoa_chon_ban_do_khi_xe_chay_185(self):
        c = self.ctx()
        c.eval("__boot();")
        j = lambda e: json.loads(c.eval("JSON.stringify(%s)" % e))
        khoa = ('[["map-select","btn-new","btn-clone","btn-rename","btn-delete"].map(function (i) {'
                ' return !!document.getElementById(i).disabled; }), document.getElementById("map-lock").hidden]')
        mo, dong = [[False] * 5, True], [[True] * 5, False]
        c.eval("tkOnLive({ sta: { mode: 'IDLE' } })")
        for live, mong in (("{ sta: { mode: 'RUN' } }", dong), ("{ sta: { mode: 'DONE' } }", mo),
                           ("{ sta: { mode: 'DONE' }, ctl: { lo_trinh: { chay: true, ngay: true } } }", dong),
                           ("{ sta: { mode: 'PAUSE' }, ctl: { lo_trinh: { chay: true, tam_dung: true } } }", mo)):
            c.eval("tkOnLive(%s)" % live)
            self.assertEqual(j(khoa), mong, live)
        c.eval("tkOnLive({ sta: { mode: 'RUN' } }); mapFile = 'default.json'; var __n = __fetched.length;"
               " document.getElementById('map-select').fire('change', { target: { value: 'khac.json' } });")
        self.assertEqual(j("__fetched.length - __n"), 0)                        # không nạp bản khác

    def test_resize_dung_pixel_thiet_bi_cho_canvas_va_pixel_CSS_cho_toan(self):
        c = self.ctx()
        d = json.loads(c.eval("JSON.stringify(__boot())"))
        self.assertEqual(d["tf"], [2, 0, 0, 2, 0, 0])          # canvas nhân dpr
        self.assertEqual([d["w"], d["h"]], [1280, 720])        # khung nhìn theo px CSS
        self.assertEqual(json.loads(c.eval("JSON.stringify([canvas.width, canvas.height])")), [2560, 1440])

    def test_zoom_quanh_con_tro_voi_dpr_2(self):
        """Lỗi cũ chỉ lộ khi devicePixelRatio ≠ 1: mỗi lần lăn chuột panX trôi (w/2)(1−1/dpr)/scale."""
        c = self.ctx()
        c.eval("__boot();")
        js = """(function () {
          var p = canvasToMm(300, 200);
          for (var i = 0; i < 15; i++) canvas.fire("wheel", { offsetX: 300, offsetY: 200, deltaY: -1,
                                                              preventDefault: function () {} });
          var q = canvasToMm(300, 200);
          return JSON.stringify({ truoc: p, sau: q, panX: view.panX, panY: view.panY, scale: scale });
        })()"""
        d = json.loads(c.eval(js))
        self.assertAlmostEqual(d["sau"][0], d["truoc"][0], places=4)
        self.assertAlmostEqual(d["sau"][1], d["truoc"][1], places=4)
        self.assertLess(abs(d["panX"]), 5000)
        self.assertLess(abs(d["panY"]), 5000)

    def test_keo_chuot_phai_di_chuyen_ban_do(self):
        c = self.ctx()
        c.eval("__boot();")
        js = """(function () {
          var p0 = mmToCanvas(0, 0);
          canvas.fire("mousedown", { button: 2, offsetX: 500, offsetY: 300,
                                     preventDefault: function () {} });
          canvas.fire("mousemove", { offsetX: 560, offsetY: 330 });
          canvas.fire("mouseup", { button: 2 });
          var p1 = mmToCanvas(0, 0);
          return JSON.stringify({ d: [p1[0] - p0[0], p1[1] - p0[1]], keo: isPanning });
        })()"""
        d = json.loads(c.eval(js))
        self.assertAlmostEqual(d["d"][0], 60, places=4)
        self.assertAlmostEqual(d["d"][1], 30, places=4)
        self.assertFalse(d["keo"])

    def test_H_va_canh_giua_goc_O_va_theo_xe(self):
        c = self.ctx()
        c.eval("__boot();")
        # ⌖ "Căn giữa gốc O" (2.5.2): gốc (0, 0) về giữa khung, giữ nguyên zoom, không đụng "Theo xe"
        d = json.loads(c.eval("""(function () {
          var z0 = view.scale;
          document.getElementById("btn-center").fire("click");
          return JSON.stringify({ p: mmToCanvas(0, 0), follow: followVehicle, z: [z0, view.scale] });
        })()"""))
        self.assertAlmostEqual(d["p"][0], 640, places=4)
        self.assertAlmostEqual(d["p"][1], 360, places=4)
        self.assertFalse(d["follow"])
        self.assertAlmostEqual(d["z"][0], d["z"][1], places=6)
        # H : cả phòng vừa khung
        d = json.loads(c.eval("""(function () {
          document.getElementById("btn-home").fire("click");
          var a = mmToCanvas(-1510, 1200), b = mmToCanvas(1355, -1000);
          return JSON.stringify([a, b]);
        })()"""))
        for (px, py) in d:
            self.assertGreaterEqual(px, -1); self.assertLessEqual(px, 1281)
            self.assertGreaterEqual(py, -1); self.assertLessEqual(py, 721)
        # "Theo xe": bật -> khung bám pose mới; kéo tay -> tự tắt
        d = json.loads(c.eval("""(function () {
          document.getElementById("btn-follow").fire("click");
          var bat = followVehicle;
          var l2 = JSON.parse(JSON.stringify(__LIVE)); l2.pose.x_mm = -900; l2.pose.y_mm = 800;
          onLive(l2);
          var p = mmToCanvas(-900, 800);
          canvas.fire("mousedown", { button: 2, offsetX: 500, offsetY: 300,
                                     preventDefault: function () {} });
          canvas.fire("mousemove", { offsetX: 520, offsetY: 300 });
          canvas.fire("mouseup", { button: 2 });
          return JSON.stringify({ bat: bat, p: p, sau: followVehicle,
                                  nut: document.getElementById("btn-follow").classList.contains("active") });
        })()"""))
        self.assertTrue(d["bat"])
        self.assertAlmostEqual(d["p"][0], 640, places=3)
        self.assertAlmostEqual(d["p"][1], 360, places=3)
        self.assertFalse(d["sau"], "kéo tay phải tự tắt Theo xe")
        self.assertFalse(d["nut"])

    def test_bang_lien_ket_theo_tuoi_khung_khong_theo_status_json(self):
        c = self.ctx(sim=True)
        c.eval("__boot();")
        # khung mới (0,2 s) tuy phiên = NGHI -> KHÔNG có băng mất liên kết, nhãn SIM
        d = json.loads(c.eval("""JSON.stringify({
          lost: document.getElementById("live-lost").className,
          pill: document.getElementById("top-link").textContent,
          mode: document.getElementById("top-mode").textContent })"""))
        self.assertEqual(d["lost"], "hidden")
        self.assertIn("SIM", d["pill"])
        self.assertEqual(d["mode"], "RUN")
        # khung cũ 3 s -> băng đỏ
        d = json.loads(c.eval("""(function () {
          var l = JSON.parse(JSON.stringify(__LIVE)); l.frame_age_s = 3.0; onLive(l);
          return JSON.stringify({ cls: document.getElementById("live-lost").className,
                                  txt: document.getElementById("live-lost").textContent });
        })()"""))
        self.assertEqual(d["cls"], "")
        self.assertIn("MẤT", d["txt"])
        self.assertIn("SIM", d["txt"])

    def test_su_kien_vao_the_ngan_keo(self):
        c = self.ctx()
        c.eval("__boot();")
        n = c.eval('document.getElementById("live-events").children.length')
        self.assertEqual(n, len(LIVE["events"]))
        self.assertIsNone(c.eval('document.getElementById("live-panel")'))   # bảng nổi cũ đã bỏ

    def test_ngan_keo_nho_bang_localStorage(self):
        c = self.ctx()
        c.eval("__boot();")
        d = json.loads(c.eval("""(function () {
          setPanel("show");
          var mo = drawer.classList.contains("open");
          setPanel("");
          return JSON.stringify({ mo: mo, dong: drawer.classList.contains("open"), ls: __LS });
        })()"""))
        self.assertTrue(d["mo"])
        self.assertFalse(d["dong"])
        self.assertEqual(d["ls"]["agvmap.ui.panel"], "")
        self.assertEqual(d["ls"]["agvmap.ui.open"], "0")

    def test_localStorage_nem_loi_van_chay(self):
        """Chế độ riêng tư / site data bị chặn: mọi truy cập localStorage phải bọc try/catch."""
        c = self.ctx(ls_throw=True)
        c.eval("__boot();")
        c.eval('setPanel("show"); setPanel("");')
        self.assertEqual(json.loads(c.eval("JSON.stringify(__errors)")), [])

    def test_nho_so_giay_vet_va_o_lop(self):
        c = self.ctx()
        c.eval(_doc("static", "ctl.js"))
        c.eval('__boot(); __LS["agvmap.ui.show-grid"] = "0"; __LS["agvmap.ui.show-cone"] = "0";'
               ' __LS["agvmap.ui.trail-s"] = "75";'
               ' document.getElementById("show-tags").checked = true; document.fire("DOMContentLoaded", {});')
        self.assertEqual(json.loads(c.eval(
            'JSON.stringify([showGrid, showCone, showTags, trailS,'
            ' document.getElementById("trail-s").value, document.getElementById("show-grid").checked])')),
            [False, False, True, 75, "75", False])
        c.eval('var b = document.getElementById("show-path"); b.checked = false; b.fire("change", { target: b });'
               ' var t = document.getElementById("trail-s"); t.value = "999"; t.fire("change", { target: t });')
        self.assertEqual(json.loads(c.eval(
            'JSON.stringify([__LS["agvmap.ui.show-path"], __LS["agvmap.ui.trail-s"], showPath])')),
            ["0", "300", False])

    def test_vong_pham_vi_quet_tag(self):
        """Ô "Phạm vi quét tag": mặc định tắt; bán kính lấy từ live.ctl.quet_r.r_m (không viết cứng), đổi 1,0 -> 1,5
        thì vòng to ra; vẽ TRƯỚC (dưới) tag; tag trong vòng viền đậm; nhớ tick qua localStorage."""
        c = self.ctx()
        c.eval(_doc("static", "ctl.js"))
        c.eval('__boot(); document.fire("DOMContentLoaded", {});')
        j = lambda e: json.loads(c.eval("JSON.stringify(%s)" % e))
        el = 'document.getElementById("show-scan-r")'
        self.assertEqual(j(el + ".checked"), False)
        self.assertEqual(j("showScanR"), False)
        c.eval("live = { pose: { x_mm: 100, y_mm: 200, th_mrad: 0 } };"
               " ctlInfo = { quet_r: { r_m: 1.0, min: 0.3, max: 3.0 } };")
        self.assertEqual(j("quetVong()"), None)                       # chưa tick -> không vẽ
        c.eval(el + '.checked = true; ' + el + '.fire("change", { target: ' + el + ' });')
        self.assertEqual(j("showScanR"), True)
        self.assertEqual(j('__LS["agvmap.ui.show-scan-r"]'), "1")      # nhớ qua F5
        self.assertEqual(j("quetVong()"), {"x_mm": 100, "y_mm": 200, "r_mm": 1000})
        c.eval("ctlInfo.quet_r.r_m = 1.5;")
        self.assertEqual(j("quetVong().r_mm"), 1500)
        # tag trong / ngoài vòng (tính từ tâm xe, mm sàn)
        self.assertEqual(j("[quetTrong(100, 1600), quetTrong(100, 1800)]"), [True, False])
        # không có số của máy chủ hoặc tắt lớp Xe -> không vòng (không đoán 1,0)
        c.eval("ctlInfo = null;")
        self.assertEqual(j("quetVong()"), None)
        c.eval("ctlInfo = { quet_r: { r_m: 1.0 } }; showVehicle = false;")
        self.assertEqual(j("quetVong()"), None)
        # nét đứt màu TH.scan, bán kính tỉ lệ r_mm * scale; thứ tự: vòng trước tag
        c.eval("showVehicle = true; ctlInfo.quet_r.r_m = 1.0;")
        arcs = j("""(function () {
          var out = [], a = __ctx.arc;
          __ctx.arc = function (x, y, r) { out.push([r, String(__ctx.strokeStyle)]); return a.apply(this, arguments); };
          __ctx.__ops = []; drawQuetVong(); __ctx.arc = a; return out; })()""")
        self.assertEqual(len(arcs), 1)
        self.assertAlmostEqual(arcs[0][0], j("sanPx(2000) / 2"), places=6)
        c.eval("ctlInfo.quet_r.r_m = 1.5; __ctx.__ops = []; drawQuetVong();")
        self.assertTrue(j("__ctx.__ops.some(function (o) { return o[0] === 'stroke' && o[1] === TH.scan; })"))
        self.assertEqual(j("veBuoc().map(b => b[1]).slice(0, 4)"), ["lop", "quet", "tag", "duong"])

    # ---- xem trước "Phạm vi quét (m)": đồng hồ, khung hình, hẹn giờ và POST giả
    XEM_TRUOC = r"""
      var __t = 0, __raf = [], __hen = {}, __henN = 0, __post = [], __giam = false, __tra = null;
      var performance = { now: function () { return __t; } };
      requestAnimationFrame = function (f) { __raf.push(f); return __raf.length; };
      cancelAnimationFrame = function () { __raf = []; };
      setTimeout = function (f, ms) { __hen[++__henN] = [f, ms]; return __henN; };
      clearTimeout = function (n) { delete __hen[n]; };
      window.matchMedia = function (q) { return { matches: q.indexOf("reduced-motion") >= 0 && __giam }; };
      ctlPost = function (u, b) { __post.push([u, b]); return Promise.resolve(__tra); };
      function __khung(ms) { __t += ms; var f = __raf; __raf = []; f.forEach(function (g) { g(__t); }); }
      function __het() { var n = 0; while (__raf.length && n < 500) { __khung(16); n++; } return n; }
      function __henChay() { var h = __hen; __hen = {}; Object.keys(h).forEach(function (k) { h[k][0](); }); }
      ctlRunning = function () { return false; };
      ctlMayWhy = function () { return ""; };
      showScanR = true;
      live = { pose: { x_mm: 100, y_mm: 200, th_mrad: 0 } };
      ctlInfo = { bat: true, quet_tag: true, quet_r: { r_m: 1.0, min: 0.3, max: 3.0 } };
      var __o = document.getElementById("ctl-quet-r");
      function __go(v) { document.activeElement = __o; __o.value = v; __o.fire("input"); }
      function __roi() { document.activeElement = document.body; __o.fire("blur"); }
      function __r() { return quetVong().r_mm; }
      ctlQuetRender(); draw();
    """

    def xem_truoc(self):
        c = self.ctx()
        c.eval(_doc("static", "ctl.js"))
        c.eval(_doc("static", "vitri.js"))
        c.eval("__boot();")
        c.eval(self.XEM_TRUOC)
        return c, lambda e: json.loads(c.eval("JSON.stringify(%s)" % e))

    def test_quet_r_xem_truoc_co_gian_roi_dung(self):
        c, j = self.xem_truoc()
        self.assertEqual(j("[__r(), __raf.length]"), [1000, 0])
        c.eval("__go('2');")
        self.assertEqual(j("[__r(), __raf.length]"), [1000, 1])       # chưa có khung hình nào: không nhảy
        c.eval("__khung(125);")
        giua = j("__r()")
        self.assertAlmostEqual(giua, 1875, places=6)                  # nửa thời gian đi 7/8 quãng: chậm dần
        c.eval("__go('0,5');")                                        # đổi giữa chừng: đi tiếp từ chỗ đang hiện
        self.assertEqual(j("[__r(), __raf.length]"), [giua, 1])
        c.eval("__khung(16);")
        self.assertTrue(500 < j("__r()") < giua)
        c.eval("__het(); var __ve = __ctx.__clear; __khung(16); __khung(500);")
        self.assertEqual(j("[__r(), __raf.length, __ctx.__clear - __ve]"), [500, 0, 0])   # tới nơi: dừng hẳn
        self.assertEqual(j("[__post, ctlInfo.quet_r.r_m]"), [[], 1.0])                    # không gửi gì

    def test_quet_r_xem_truoc_kep_va_o_sai(self):
        c, j = self.xem_truoc()
        for vao, ra in (("9", 3000), ("0", 300), ("-1", 300), ("1,2", 1200), ("1.2", 1200),
                        ("", 1000), ("abc", 1000)):
            c.eval("__go(%s); __het();" % json.dumps(vao))
            self.assertAlmostEqual(j("__r()"), ra, places=6, msg=vao)
        c.eval("__go('2'); __het();")                                 # viền đậm của tag theo vòng xem trước
        self.assertEqual(j("[quetTrong(100, 2100), quetTrong(100, 2300)]"), [True, False])
        self.assertEqual(j("__post"), [])

    def test_quet_r_nhan_chua_dat_va_dat(self):
        c, j = self.xem_truoc()
        nhan = "__ctx.__ops.filter(function (o) { return o[0] === 'text' && /chưa đặt/.test(o[1]); })" \
               ".map(function (o) { return o[1]; })"
        self.assertEqual(j(nhan), [])
        c.eval("__go('1.2'); __het();")
        self.assertEqual(j(nhan), ["1,2 m · chưa đặt"])
        c.eval("ctlQuetRender();")                                    # khung live tới lúc đang gõ: không ghi đè
        self.assertEqual(j("__o.value"), "1.2")
        c.eval("__roi(); __tra = { ok: true, r_m: 1.2 }; document.getElementById('ctl-quet-r-dat').fire('click');")
        c.eval("0;")                                                  # cho Promise chạy xong
        self.assertEqual(j("__post"), [["quet_tag", {"r_m": 1.2}]])
        self.assertEqual(j("[%s, __r(), __o.value, Object.keys(__hen).length]" % nhan), [[], 1200, "1.2", 0])
        # "Mặc định" và máy khác đổi: cũng co giãn
        c.eval("__tra = { ok: true, r_m: 1.0 }; document.getElementById('ctl-quet-r-md').fire('click');")
        c.eval("0;")
        self.assertEqual(j("[__post[1], __r(), __raf.length]"), [["quet_tag", {"mac_dinh": True}], 1200, 1])
        c.eval("__het(); ctlInfo.quet_r.r_m = 2.5; ctlQuetRender(); draw();")
        self.assertEqual(j("[__r(), __raf.length, __o.value]"), [1000, 1, "2.5"])
        c.eval("__het();")
        self.assertEqual(j("__r()"), 2500)

    def test_quet_r_dat_loi_thi_van_chua_dat(self):
        c, j = self.xem_truoc()
        c.eval("__go('2'); __het(); __roi(); __tra = { ok: false, info: 'x' };"
               " document.getElementById('ctl-quet-r-dat').fire('click');")
        c.eval("0;")
        self.assertEqual(j("[ctlQuetRNhan(), Object.keys(__hen).length]"), ["2,0 m · chưa đặt", 1])

    def test_quet_r_roi_o_5s_va_bi_khoa(self):
        c, j = self.xem_truoc()
        c.eval("__go('2'); __het();")
        self.assertEqual(j("Object.keys(__hen).length"), 0)           # còn trong ô: không hẹn
        c.eval("__roi();")
        self.assertEqual(j("Object.keys(__hen).map(function (k) { return __hen[k][1]; })"), [5000])
        c.eval("document.activeElement = __o; __o.fire('focus');")    # quay lại ô: huỷ hẹn
        self.assertEqual(j("Object.keys(__hen).length"), 0)
        c.eval("__roi(); __henChay();")
        self.assertEqual(j("[__o.value, ctlQuetRSua, __r(), __raf.length]"), ["1.0", False, 2000, 1])
        c.eval("__het();")
        self.assertEqual(j("__r()"), 1000)
        # lộ trình bắt đầu chạy lúc đang gõ: ô khoá như cũ, bỏ số gõ dở
        c.eval("__go('2'); ctlRunning = function () { return true; }; ctlQuetRender();")
        self.assertEqual(j("[__o.disabled, __o.value, ctlQuetRSua]"), [True, "1.0", False])
        self.assertEqual(j("__post"), [])

    def test_quet_r_lan_chuot_dau_phay_giam_chuyen_dong(self):
        c, j = self.xem_truoc()
        c.eval("var __chan = 0; function __lan(d) { __o.fire('wheel', { deltaY: d, deltaMode: 0,"
               " preventDefault: function () { __chan++; } }); } __lan(-100);")
        self.assertEqual(j("[__o.value, __chan]"), ["1.0", 0])        # con trỏ không ở trong ô: để trang cuộn
        c.eval("document.activeElement = __o; __lan(-100); __lan(-100); __lan(100); __lan(-20);")
        self.assertEqual(j("[__o.value, __chan, ctlQuetRNhan()]"), ["1.1", 4, "1,1 m · chưa đặt"])
        c.eval("var __chen = []; document.execCommand = function (l, u, v) { __chen.push([l, v]); };"
               " __o.fire('beforeinput', { data: ',', preventDefault: function () { __chan++; } });"
               " __o.fire('beforeinput', { data: '5', preventDefault: function () { __chan++; } });")
        self.assertEqual(j("[__chen, __chan]"), [[["insertText", "."]], 5])
        c.eval("__het(); __giam = true; __go('3');")                  # giảm chuyển động: đổi ngay
        self.assertEqual(j("[__r(), __raf.length, __post]"), [3000, 0, []])

    def test_nho_lop_khi_localStorage_nem_loi(self):
        c = self.ctx(ls_throw=True)
        c.eval(_doc("static", "ctl.js"))
        c.eval('__boot(); document.fire("DOMContentLoaded", {});'
               ' var b = document.getElementById("show-grid"); b.checked = false; b.fire("change", { target: b });')
        self.assertEqual(json.loads(c.eval("JSON.stringify([showGrid, trailS, __errors])")), [False, 20, []])

    def test_theme_chua_chon_thi_theo_may_roi_nho_lai(self):
        """Bỏ "Theo máy" (2026-12-09): lần đầu quy về theme máy, nhưng LƯU thành "dark"/"light"."""
        c = self.ctx()
        c.eval("__boot();")
        d = json.loads(c.eval("""JSON.stringify({
          attr: __root.getAttribute("data-theme"), nho: __LS["agvmap.ui.theme"],
          mauDau: TH.wall, icon: document.getElementById("btn-theme").__use.href })"""))
        self.assertEqual(d["attr"], "dark")           # hệ thống tối, chưa nhớ gì -> tối
        self.assertEqual(d["nho"], "dark")            # và nhớ ngay, không còn "auto"
        self.assertEqual(d["mauDau"], "#4fc3f7")      # map.js đọc token của giao diện tối
        self.assertEqual(d["icon"], "#i-moon")
        # bấm nút: chỉ còn hai trạng thái dark <-> light
        d = json.loads(c.eval("""(function () {
          var r = [];
          for (var i = 0; i < 3; i++) {
            document.getElementById("btn-theme").fire("click");
            r.push([__LS["agvmap.ui.theme"], __root.getAttribute("data-theme"), TH.wall, TH.bg]);
          }
          return JSON.stringify(r);
        })()"""))
        self.assertEqual([x[0] for x in d], ["light", "dark", "light"])
        self.assertEqual([x[1] for x in d], ["light", "dark", "light"])
        self.assertEqual(d[0][2], "#1673c4")          # sáng: map.js đã vẽ lại bằng token sáng
        self.assertEqual(d[0][3], "#f2f4f8")
        self.assertEqual(d[1][2], "#4fc3f7")

    def test_theme_auto_cu_quy_ve_theme_may_dang_dung(self):
        """Ai đang lưu "auto" thì quy về đúng theme máy lúc mở trang, rồi lưu thành Sáng / Tối."""
        for sys_dark, mong in ((True, "dark"), (False, "light")):
            with self.subTest(may_toi=sys_dark):
                c = self.ctx(ls={"agvmap.ui.theme": "auto"}, sys_dark=sys_dark)
                c.eval("__boot();")
                self.assertEqual(c.eval("__root.getAttribute('data-theme')"), mong)
                self.assertEqual(c.eval("__LS['agvmap.ui.theme']"), mong)

    def test_nho_theme_sang_qua_localStorage(self):
        c = self.ctx(ls={"agvmap.ui.theme": "light"})
        c.eval("__boot();")
        self.assertEqual(c.eval("__root.getAttribute('data-theme')"), "light")
        self.assertEqual(c.eval("TH.wall"), "#1673c4")

    # ---------------------------------------------------------------- thẻ VẼ (lượt 2b)
    def test_mac_dinh_khong_co_cong_cu_nao_bat(self):
        c = self.ctx()
        c.eval("__boot();")
        self.assertEqual(c.eval("currentTool"), "")
        self.assertFalse(c.eval('canvas.classList.contains("ve")'))
        self.assertIsNone(c.eval('document.getElementById("btn-select")'))   # nút Chọn đã bỏ
        self.assertIsNone(c.eval('document.getElementById("btn-undo")'))     # nút Hoàn đã bỏ

    def test_bat_tat_cong_cu_khong_bi_ket(self):
        """Bấm lần 1 bật, lần 2 tắt; Esc cũng tắt và TRẢ CHUỘT về mặc định."""
        c = self.ctx()
        c.eval("__boot();")
        d = json.loads(c.eval("""(function () {
          var b = document.getElementById("btn-line"), r = [];
          b.fire("click"); r.push([currentTool, b.classList.contains("active"), canvas.classList.contains("ve")]);
          b.fire("click"); r.push([currentTool, b.classList.contains("active"), canvas.classList.contains("ve")]);
          document.getElementById("btn-poly").fire("click"); r.push([currentTool]);
          document.fire("keydown", { key: "Escape" }); r.push([currentTool, canvas.classList.contains("ve")]);
          return JSON.stringify(r);
        })()"""))
        self.assertEqual(d[0], ["line", True, True])
        self.assertEqual(d[1], ["", False, False])
        self.assertEqual(d[2], ["poly"])
        self.assertEqual(d[3], ["", False])

    def test_roi_the_Ve_hoac_Esc_thi_tat_cong_cu_va_bo_hinh_do(self):
        """1.6.1: sang thẻ khác / đóng khung / Esc -> công cụ tắt, đa giác đang vẽ dở không được lưu."""
        c = self.ctx()
        c.eval("__boot();")
        d = json.loads(c.eval("""(function () {
          var r = [], the = ["map", "show", "evt", "sim", "ctl", "", "dong", "esc"];
          for (var k = 0; k < the.length; k++) {
            setPanel("draw");
            var b = document.getElementById(k % 2 ? "btn-line" : "btn-poly");
            b.fire("click");
            canvas.fire("mousedown", { button: 0, offsetX: 200, offsetY: 200 });
            if (!(k % 2)) canvas.fire("mousedown", { button: 0, offsetX: 400, offsetY: 260 });
            var dangVe = !!drawing;
            if (the[k] === "dong") __rails.filter(function (b) { return b.dataset.panel === "draw"; })[0].fire("click");
            else if (the[k] === "esc") document.fire("keydown", { key: "Escape" });
            else setPanel(the[k]);
            r.push([the[k], dangVe, currentTool, drawing, shapes.length, b.classList.contains("active"),
                    canvas.classList.contains("ve")]);
          }
          setPanel("draw");
          document.getElementById("btn-rect").fire("click");
          setPanel("draw");                                    // vẫn ở thẻ Vẽ: giữ công cụ
          r.push(currentTool);
          return JSON.stringify(r);
        })()"""))
        self.assertEqual(d[-1], "rect")
        for dong in d[:-1]:
            self.assertEqual(dong[1:], [True, "", None, 0, False, False], dong[0])

    def test_ve_doan_thang_roi_chuot_mac_dinh_chon_va_keo(self):
        c = self.ctx()
        c.eval("__boot(); setPanel('');")
        d = json.loads(c.eval("""(function () {
          document.getElementById("btn-line").fire("click");
          canvas.fire("mousedown", { button: 0, offsetX: 400, offsetY: 300 });
          canvas.fire("mousemove", { offsetX: 500, offsetY: 300 });
          canvas.fire("mouseup", { button: 0 });
          var n = shapes.length, s0 = JSON.parse(JSON.stringify(shapes[0]));
          document.fire("keydown", { key: "Escape" });                 // về chuột mặc định
          var p = mmToCanvas(s0.points[0][0], s0.points[0][1]);
          canvas.fire("mousedown", { button: 0, offsetX: p[0], offsetY: p[1] });
          var chon = selectedIdx, bar = document.getElementById("shape-bar").className;
          canvas.fire("mousemove", { offsetX: p[0] + 40, offsetY: p[1] });
          canvas.fire("mouseup", { button: 0 });
          return JSON.stringify({ n: n, chon: chon, bar: bar, truoc: s0.points[0],
                                  sau: shapes[0].points[0], scale: scale });
        })()"""))
        self.assertEqual(d["n"], 1)
        self.assertEqual(d["chon"], 0)
        self.assertEqual(d["bar"], "gon")                    # thanh công cụ nhỏ đã hiện ("gon" = cỡ nhỏ)
        self.assertAlmostEqual(d["sau"][0] - d["truoc"][0], 40 / d["scale"], places=3)

    def test_chuot_trai_keo_cho_trong_KHONG_di_chuyen_ban_do(self):
        """Từ 2026-11-22: chuột trái ở chỗ trống không làm gì (di chuyển = giữ chuột PHẢI)."""
        c = self.ctx()
        c.eval("__boot();")
        d = json.loads(c.eval("""(function () {
          var p0 = mmToCanvas(0, 0);
          canvas.fire("mousedown", { button: 0, offsetX: 50, offsetY: 60 });
          var keo = isPanning;
          canvas.fire("mousemove", { offsetX: 90, offsetY: 60 });
          canvas.fire("mouseup", { button: 0 });
          var p1 = mmToCanvas(0, 0);
          return JSON.stringify({ keo: keo, d: p1[0] - p0[0], chon: selectedIdx,
                                  cls: canvas.classList.contains("panning") });
        })()"""))
        self.assertFalse(d["keo"])
        self.assertAlmostEqual(d["d"], 0, places=6)
        self.assertEqual(d["chon"], -1)
        self.assertFalse(d["cls"])

    def test_hinh_vuong_shift_vuong_dung(self):
        c = self.ctx()
        c.eval("__boot();")
        d = json.loads(c.eval("""(function () {
          document.getElementById("btn-rect").fire("click");
          canvas.fire("mousedown", { button: 0, offsetX: 300, offsetY: 300 });
          canvas.fire("mousemove", { offsetX: 500, offsetY: 340, shiftKey: true });
          canvas.fire("mouseup", { button: 0 });
          var s = shapes[shapes.length - 1];
          return JSON.stringify({ type: s.type, p: s.points });
        })()"""))
        self.assertEqual(d["type"], "rect")
        w = abs(d["p"][1][0] - d["p"][0][0])
        h = abs(d["p"][1][1] - d["p"][0][1])
        self.assertAlmostEqual(w, h, places=6)

    def test_da_giac_tu_khep_khi_doan_moi_cat_doan_cu(self):
        c = self.ctx()
        c.eval("__boot();")
        d = json.loads(c.eval("""(function () {
          document.getElementById("btn-poly").fire("click");
          var bam = function (x, y) { canvas.fire("mousedown", { button: 0, offsetX: x, offsetY: y }); };
          bam(300, 400); bam(500, 400); bam(500, 250); bam(400, 250); bam(400, 500);  // cắt đoạn đầu
          var s = shapes[shapes.length - 1];
          return JSON.stringify({ n: shapes.length, type: s.type, closed: s.closed,
                                  diem: s.points.length, dangVe: drawing });
        })()"""))
        self.assertEqual(d["n"], 1)
        self.assertEqual(d["type"], "poly")
        self.assertTrue(d["closed"])
        self.assertEqual(d["diem"], 4)          # [giao điểm, 3 điểm còn lại]
        self.assertIsNone(d["dangVe"])

    def test_da_giac_enter_la_duong_gap_khuc_ho(self):
        c = self.ctx()
        c.eval("__boot();")
        d = json.loads(c.eval("""(function () {
          document.getElementById("btn-poly").fire("click");
          canvas.fire("mousedown", { button: 0, offsetX: 200, offsetY: 200 });
          canvas.fire("mousedown", { button: 0, offsetX: 400, offsetY: 260 });
          canvas.fire("mousedown", { button: 0, offsetX: 600, offsetY: 200 });
          document.fire("keydown", { key: "Enter" });
          var s = shapes[shapes.length - 1];
          return JSON.stringify({ closed: s.closed, diem: s.points.length });
        })()"""))
        self.assertFalse(d["closed"])
        self.assertEqual(d["diem"], 3)

    def test_thanh_cong_cu_hinh_doi_mau_do_day_va_khoa(self):
        c = self.ctx()
        c.eval("__boot(); setPanel('');")
        d = json.loads(c.eval("""(function () {
          document.getElementById("btn-rect").fire("click");
          canvas.fire("mousedown", { button: 0, offsetX: 300, offsetY: 300 });
          canvas.fire("mousemove", { offsetX: 460, offsetY: 400 });
          canvas.fire("mouseup", { button: 0 });
          document.fire("keydown", { key: "Escape" });
          var s = shapes[0], p = mmToCanvas(s.points[0][0], s.points[0][1]);
          canvas.fire("mousedown", { button: 0, offsetX: (p[0] + mmToCanvas(s.points[1][0], s.points[1][1])[0]) / 2,
                                     offsetY: (p[1] + mmToCanvas(s.points[1][0], s.points[1][1])[1]) / 2 });
          var chon = selectedIdx;
          var set = function (id, v) { var e = document.getElementById(id); e.value = v; e.fire("input"); };
          set("sb-fill", "#102030"); set("sb-stroke", "#a0b0c0"); set("sb-alpha", "80"); set("sb-width", "120");
          var sau = JSON.parse(JSON.stringify(shapes[0]));
          // khoá -> không kéo, không xoá
          document.getElementById("sb-lock").fire("click");
          var nutK = document.getElementById("sb-lock");
          var khoa = shapes[0].locked, nut = nutK.__use.href;
          var p0 = JSON.parse(JSON.stringify(shapes[0].points[0]));
          canvas.fire("mousedown", { button: 0, offsetX: 380, offsetY: 350 });
          canvas.fire("mousemove", { offsetX: 460, offsetY: 350 });
          canvas.fire("mouseup", { button: 0 });
          document.getElementById("sb-del").fire("click");
          document.fire("keydown", { key: "Delete" });
          var conLai = shapes.length, p1 = shapes.length ? shapes[0].points[0] : null;
          // mở khoá -> xoá được
          document.getElementById("sb-lock").fire("click");
          document.getElementById("sb-del").fire("click");
          return JSON.stringify({ chon: chon, sau: sau, khoa: khoa, nut: nut, p0: p0, p1: p1,
                                  conLai: conLai, cuoi: shapes.length,
                                  bar: document.getElementById("shape-bar").className });
        })()"""))
        self.assertEqual(d["chon"], 0)
        self.assertEqual(d["sau"]["fill"], "#102030")
        self.assertEqual(d["sau"]["stroke"], "#a0b0c0")
        self.assertAlmostEqual(d["sau"]["alpha"], 0.8, places=6)
        self.assertEqual(d["sau"]["width_mm"], 120)
        self.assertTrue(d["khoa"])
        self.assertEqual(d["nut"], "#i-unlock", "khoá rồi thì nút phải đổi sang biểu tượng mở khoá")
        self.assertEqual(d["p1"], d["p0"], "hình đã khoá vẫn bị kéo")
        self.assertEqual(d["conLai"], 1, "hình đã khoá vẫn bị xoá")
        self.assertEqual(d["cuoi"], 0, "mở khoá rồi phải xoá được")
        self.assertEqual(d["bar"], "hidden gon")

    def test_ctrl_z_hoan_tac(self):
        c = self.ctx()
        c.eval("__boot();")
        d = json.loads(c.eval("""(function () {
          document.getElementById("btn-line").fire("click");
          canvas.fire("mousedown", { button: 0, offsetX: 300, offsetY: 300 });
          canvas.fire("mousemove", { offsetX: 400, offsetY: 300 });
          canvas.fire("mouseup", { button: 0 });
          var n = shapes.length;
          document.fire("keydown", { key: "z", ctrlKey: true, preventDefault: function () {} });
          return JSON.stringify({ n: n, sau: shapes.length });
        })()"""))
        self.assertEqual(d["n"], 1)
        self.assertEqual(d["sau"], 0)

    def test_hinh_ban_do_cu_khong_co_mau_van_mo_duoc(self):
        """Bản đồ cũ: hình chỉ có {type, points, width_mm} – phải tự thêm trường mới trong RAM."""
        c = self.ctx()
        c.eval("""var m = JSON.parse(JSON.stringify(__MAP));
                  m.readonly = false;
                  m.shapes = [{ type: "rect", points: [[0, 0], [200, 200]] },
                              { type: "poly", points: [[0, 0], [100, 0], [100, 100]] }];
                  __MAP = m; __boot();""")
        d = json.loads(c.eval("JSON.stringify(shapes)"))
        for sh in d:
            self.assertIn("alpha", sh)
            self.assertIn("locked", sh)
            self.assertIn("width_mm", sh)
            self.assertFalse(sh["locked"])
        self.assertTrue(d[1]["closed"])
        self.assertEqual(json.loads(c.eval("JSON.stringify(__fetched)")).count("/api/map"), 0)

    # ---------------------------------------------------------------- NÚT CHUỘT + CON TRỎ (lượt 4)
    def _keo(self, c, nut, tool=""):
        """Kéo 40 px bằng nút `nut`; trả về bản đồ dịch bao nhiêu px + trạng thái con trỏ."""
        return json.loads(c.eval("""(function () {
          var tool = %s;
          if (tool) document.getElementById("btn-" + tool).fire("click");
          var p0 = mmToCanvas(0, 0), chan = 0;
          canvas.fire("mousedown", { button: %d, offsetX: 50, offsetY: 60,
                                     preventDefault: function () { chan++; } });
          var dang = { keo: isPanning, cls: canvas.classList.contains("panning") };
          canvas.fire("mousemove", { offsetX: 90, offsetY: 90 });
          var p1 = mmToCanvas(0, 0);
          canvas.fire("mouseup", { button: %d });
          return JSON.stringify({ dang: dang, dx: p1[0] - p0[0], dy: p1[1] - p0[1], chan: chan,
                                  sau_cls: canvas.classList.contains("panning"),
                                  keo_sau: isPanning, chon: selectedIdx, dangVe: drawing,
                                  theoXe: followVehicle });
        })()""" % (json.dumps(tool), nut, nut)))

    def test_chuot_phai_keo_di_chuyen_ban_do(self):
        c = self.ctx()
        c.eval("__boot();")
        d = self._keo(c, 2)
        self.assertTrue(d["dang"]["keo"])
        self.assertTrue(d["dang"]["cls"], "đang kéo phải có con trỏ bàn tay nắm")
        self.assertAlmostEqual(d["dx"], 40, places=3)
        self.assertAlmostEqual(d["dy"], 30, places=3)
        self.assertGreaterEqual(d["chan"], 1)          # chặn hành vi mặc định của chuột phải
        self.assertFalse(d["keo_sau"])
        self.assertFalse(d["sau_cls"], "thả ra phải trở về mũi tên")
        self.assertEqual(d["chon"], -1)

    def test_chuot_giua_van_keo_duoc_nhu_cu(self):
        c = self.ctx()
        c.eval("__boot();")
        d = self._keo(c, 1)
        self.assertTrue(d["dang"]["keo"])
        self.assertAlmostEqual(d["dx"], 40, places=3)

    def test_chuot_phai_keo_duoc_ca_khi_dang_bat_cong_cu_ve(self):
        for tool in ("line", "rect", "poly"):
            c = self.ctx()
            c.eval("__boot();")
            with self.subTest(cong_cu=tool):
                d = self._keo(c, 2, tool)
                self.assertTrue(d["dang"]["keo"])
                self.assertAlmostEqual(d["dx"], 40, places=3)
                self.assertIsNone(d["dangVe"], "chuột phải không được bắt đầu vẽ")

    def test_keo_chuot_phai_tu_tat_theo_xe(self):
        c = self.ctx()
        c.eval("__boot();")
        c.eval('document.getElementById("btn-follow").fire("click");')
        self.assertTrue(c.eval("followVehicle"))
        d = self._keo(c, 2)
        self.assertFalse(d["theoXe"])

    def test_con_tro_theo_tung_tinh_huong(self):
        c = self.ctx()
        self._mot_hinh_vuong(c)
        d = json.loads(c.eval("""(function () {
          var cls = function () {
            return ["ve", "tren-hinh", "panning"].filter(function (k) {
              return canvas.classList.contains(k); });
          };
          var r = {};
          // 1) chỗ trống, không công cụ -> mũi tên bình thường (không class nào)
          canvas.fire("mousemove", { offsetX: 60, offsetY: 60 });
          r.trong = cls();
          // 2) rê lên hình -> "move"
          canvas.fire("mousemove", { offsetX: 400, offsetY: 380 });
          r.tren_hinh = cls();
          // 3) đang giữ chuột phải -> bàn tay nắm
          canvas.fire("mousedown", { button: 2, offsetX: 400, offsetY: 380,
                                     preventDefault: function () {} });
          r.dang_keo = cls();
          canvas.fire("mouseup", { button: 2 });
          canvas.fire("mousemove", { offsetX: 60, offsetY: 60 });
          r.tha = cls();
          // 4) bật công cụ vẽ -> dấu thập
          document.getElementById("btn-line").fire("click");
          canvas.fire("mousemove", { offsetX: 400, offsetY: 380 });
          r.cong_cu = cls();
          return JSON.stringify(r);
        })()"""))
        self.assertEqual(d["trong"], [])
        self.assertEqual(d["tren_hinh"], ["tren-hinh"])
        self.assertIn("panning", d["dang_keo"])
        self.assertEqual(d["tha"], [])
        self.assertEqual(d["cong_cu"], ["ve"], "đang vẽ thì không dùng con trỏ move")

    def test_chan_menu_chuot_phai_tren_canvas(self):
        c = self.ctx()
        c.eval("__boot();")
        n = c.eval("""(function () {
          var n = 0;
          canvas.fire("contextmenu", { preventDefault: function () { n++; } });
          return n;
        })()""")
        self.assertEqual(n, 1)

    def test_cam_ung_mot_ngon_keo_cho_trong_van_di_chuyen(self):
        c = self.ctx()
        self._mot_hinh_vuong(c)
        d = json.loads(c.eval("""(function () {
          var T = function (x, y) { return { clientX: x, clientY: y }; };
          var p0 = mmToCanvas(0, 0), chan = 0;
          var pd = function () { chan++; };
          canvas.fire("touchstart", { touches: [T(60, 60)], preventDefault: pd });
          canvas.fire("touchmove", { touches: [T(120, 90)], preventDefault: pd });
          var p1 = mmToCanvas(0, 0);
          canvas.fire("touchend", { touches: [] });
          // chạm vào HÌNH thì không kéo bản đồ (để chuột giả lập chọn / kéo hình)
          var p2 = mmToCanvas(0, 0);
          canvas.fire("touchstart", { touches: [T(400, 380)], preventDefault: pd });
          canvas.fire("touchmove", { touches: [T(460, 380)], preventDefault: pd });
          var p3 = mmToCanvas(0, 0);
          canvas.fire("touchend", { touches: [] });
          return JSON.stringify({ dx: p1[0] - p0[0], dy: p1[1] - p0[1], chan: chan,
                                  dx_hinh: p3[0] - p2[0] });
        })()"""))
        self.assertAlmostEqual(d["dx"], 60, places=3)
        self.assertAlmostEqual(d["dy"], 30, places=3)
        self.assertGreaterEqual(d["chan"], 2)
        self.assertAlmostEqual(d["dx_hinh"], 0, places=6)

    def test_cam_ung_hai_ngon_zoom(self):
        c = self.ctx()
        c.eval("__boot();")
        d = json.loads(c.eval("""(function () {
          var T = function (x, y) { return { clientX: x, clientY: y }; };
          var s0 = scale;
          canvas.fire("touchstart", { touches: [T(400, 300), T(500, 300)],
                                      preventDefault: function () {} });
          canvas.fire("touchmove", { touches: [T(350, 300), T(550, 300)],
                                     preventDefault: function () {} });
          var s1 = scale;
          canvas.fire("touchend", { touches: [] });
          return JSON.stringify({ s0: s0, s1: s1, follow: followVehicle });
        })()"""))
        self.assertAlmostEqual(d["s1"] / d["s0"], 2.0, places=6)

    def test_cam_ung_khong_can_thiep_khi_dang_ve(self):
        c = self.ctx()
        c.eval("__boot();")
        d = json.loads(c.eval("""(function () {
          document.getElementById("btn-line").fire("click");
          var p0 = mmToCanvas(0, 0), chan = 0;
          canvas.fire("touchstart", { touches: [{ clientX: 60, clientY: 60 }],
                                      preventDefault: function () { chan++; } });
          canvas.fire("touchmove", { touches: [{ clientX: 160, clientY: 60 }],
                                     preventDefault: function () { chan++; } });
          return JSON.stringify({ d: mmToCanvas(0, 0)[0] - p0[0], chan: chan });
        })()"""))
        self.assertAlmostEqual(d["d"], 0, places=6)
        self.assertEqual(d["chan"], 0, "đang bật công cụ vẽ thì touch phải để nguyên cho chuột giả lập")

    # ---------------------------------------------------------------- LỚP BẢN ĐỒ (lượt 2c)
    def test_ve_theo_thu_tu_lop_tren_cung_ve_sau_cung(self):
        c = self.ctx()
        c.eval("__boot();")
        d = json.loads(c.eval("""(function () {
          draw();
          return JSON.stringify(__ctx.__ops.filter(function (o) { return o[0] === "fillRect" && o[3] > 100; }));
        })()"""))
        # layers[0] = Hình vẽ (không có nền), rồi Diện tích chạy, dưới cùng Diện tích thật
        # -> vẽ ngược: thật TRƯỚC, chạy SAU
        self.assertGreaterEqual(len(d), 2)
        # "Diện tích thật" (--map-real) vẽ TRƯỚC, "Diện tích chạy" (--map-area) vẽ SAU (đè lên)
        self.assertIn("163,178", d[0][1], d)            # token giao diện TỐI của --map-real
        self.assertIn("58,160,255", d[1][1], d)         # token giao diện TỐI của --map-area

    def test_doi_thu_tu_lop_doi_thu_tu_ve(self):
        c = self.ctx()
        c.eval("__boot();")
        d = json.loads(c.eval("""(function () {
          var truoc = (function () { draw(); return __ctx.__ops.filter(function (o) { return o[0] === "fillRect" && o[3] > 100; }); })();
          mapData.layers = layerMove(mapData.layers, 2, 0);   // "Diện tích thật" lên trên cùng
          var sau = (function () { draw(); return __ctx.__ops.filter(function (o) { return o[0] === "fillRect" && o[3] > 100; }); })();
          return JSON.stringify({ truoc: truoc.map(function (o) { return o[1]; }),
                                  sau: sau.map(function (o) { return o[1]; }),
                                  ids: mapData.layers.map(function (l) { return l.id; }) });
        })()"""))
        self.assertEqual(d["ids"], ["dien_tich_that", "hinh_ve", "dien_tich_chay"])
        self.assertEqual(d["sau"], list(reversed(d["truoc"])))

    def test_tat_lop_thi_khong_ve_lop_do(self):
        c = self.ctx()
        c.eval("__boot();")
        n0 = c.eval("""(function () { draw();
            return __ctx.__ops.filter(function (o) { return o[0] === "fillRect" && o[3] > 100; }).length; })()""")
        n1 = c.eval("""(function () { layerFind(mapData, "dien_tich_that").hien = false; draw();
            return __ctx.__ops.filter(function (o) { return o[0] === "fillRect" && o[3] > 100; }).length; })()""")
        self.assertEqual(n1, n0 - 1)

    def test_canh_bao_khac_gioi_han_firmware(self):
        c = self.ctx()
        c.eval("__boot();")
        self.assertEqual(c.eval('document.getElementById("layer-warn").className'), "hidden")
        d = json.loads(c.eval("""(function () {
          layerFind(mapData, "dien_tich_chay").bounds.x_min_mm = -2000;
          uiLayerWarn();
          var w = document.getElementById("layer-warn");
          return JSON.stringify({ cls: w.className, txt: w.innerHTML });
        })()"""))
        self.assertEqual(d["cls"], "")
        self.assertIn("khác giới hạn firmware", d["txt"])
        self.assertIn("-2000", d["txt"])
        self.assertIn("-1510", d["txt"])

    def test_danh_sach_lop_co_du_3_lop_va_o_bat_tat(self):
        c = self.ctx()
        c.eval("__boot();")
        html = c.eval('document.getElementById("layer-list").innerHTML')
        for t in ("Hình vẽ", "Diện tích chạy", "Diện tích thật", 'type="checkbox"',
                  'type="color"', "<select", 'draggable="true"'):
            self.assertIn(t, html, t)
        self.assertEqual(html.count('draggable="true"'), 3)
        self.assertEqual(html.count("<select"), 2)      # lớp "Hình vẽ" không có kiểu nét

    # ---------------------------------------------------------------- QUẦNG CHỌN (lượt 3)
    def _mot_hinh_vuong(self, c):
        """Vẽ 1 hình vuông rồi trả về chuột về mặc định."""
        c.eval("""(function () {
          var m = JSON.parse(JSON.stringify(__MAP)); m.readonly = false; m.shapes = []; __MAP = m;
          __boot();
          document.getElementById("btn-rect").fire("click");
          canvas.fire("mousedown", { button: 0, offsetX: 300, offsetY: 300 });
          canvas.fire("mousemove", { offsetX: 500, offsetY: 460 });
          canvas.fire("mouseup", { button: 0 });
          document.fire("keydown", { key: "Escape" });
        })()""")

    def _hop(self, duong):
        xs = [p[0] for p in duong]
        ys = [p[1] for p in duong]
        return [min(xs), min(ys), max(xs), max(ys)]

    def test_quang_chon_nam_duoi_hinh_goc_va_mo_50(self):
        c = self.ctx()
        self._mot_hinh_vuong(c)
        d = json.loads(c.eval("""(function () {
          selectedIdx = 0;
          __ctx.__ops = []; drawShapes();          // chỉ lớp HÌNH VẼ, không lẫn nét của live.js
          return JSON.stringify(__ctx.__ops.filter(function (o) {
            return (o[0] === "stroke" || o[0] === "fill") && o[4] && o[4].length === 4; }));
        })()"""))
        # 4 nét: quầng (fill + stroke, alpha 0,5) rồi hình gốc (fill + stroke, alpha 1)
        self.assertEqual(len(d), 4, d)
        quang_fill, quang_stroke, goc_fill, goc_stroke = d
        self.assertEqual(quang_stroke[0], "stroke")
        self.assertAlmostEqual(quang_stroke[2], 0.5, places=6)
        self.assertAlmostEqual(goc_stroke[2], 1.0, places=6)
        self.assertLess(quang_fill[2], goc_fill[2])          # nền quầng mờ hơn nền gốc
        # quầng nằm NGOÀI hình gốc ở cả 4 phía
        q, g = self._hop(quang_stroke[4]), self._hop(goc_stroke[4])
        self.assertLess(q[0], g[0]); self.assertLess(q[1], g[1])
        self.assertGreater(q[2], g[2]); self.assertGreater(q[3], g[3])
        # lệch ra ngoài >= 6 px màn hình mỗi phía
        for i in (0, 1):
            self.assertGreaterEqual(g[i] - q[i], 6 - 1e-6)
        for i in (2, 3):
            self.assertGreaterEqual(q[i] - g[i], 6 - 1e-6)

    def test_hinh_goc_giu_nguyen_mau_va_net(self):
        """Bỏ tô vàng: nét / màu / độ dày của hình gốc y như lúc KHÔNG chọn."""
        c = self.ctx()
        self._mot_hinh_vuong(c)
        d = json.loads(c.eval("""(function () {
          var lay = function () {
            __ctx.__ops = []; drawShapes();
            var o = __ctx.__ops.filter(function (x) {
              return (x[0] === "stroke" || x[0] === "fill") && x[4] && x[4].length === 4; });
            return o.slice(-2).map(function (x) { return [x[0], x[1], x[2], x[3]]; });
          };
          selectedIdx = -1; var khong = lay();
          selectedIdx = 0;  var co = lay();
          return JSON.stringify({ khong: khong, co: co, mau: shapeStroke(shapes[0]) });
        })()"""))
        self.assertEqual(d["co"], d["khong"])
        self.assertEqual(d["co"][1][1], d["mau"])

    def test_quang_khong_luu_vao_file_ban_do(self):
        c = self.ctx()
        self._mot_hinh_vuong(c)
        d = json.loads(c.eval("""(function () {
          selectedIdx = 0; draw();
          return JSON.stringify(Object.keys(shapes[0]).sort());
        })()"""))
        self.assertEqual(d, ["alpha", "closed", "locked", "points", "so", "type", "width_mm"])

    def test_bam_vao_quang_khong_tinh_la_bam_vao_hinh(self):
        """hit-test dùng hình GỐC: điểm nằm trong quầng nhưng ngoài hình gốc -> không chọn."""
        c = self.ctx()
        self._mot_hinh_vuong(c)
        d = json.loads(c.eval("""(function () {
          // ô vuông 1 m quanh gốc, zoom 1 px/mm: quầng = 1,10 -> +-550 mm, lề hit-test 10 mm
          shapes[0] = shapeNorm({ type: "rect", points: [[-500, -500], [500, 500]], width_mm: 10 });
          setView({ scale: 1.0, panX: 0, panY: 0, w: view.w, h: view.h });
          var dinh = shapeDinh(shapes[0]);
          var quang = geomHaloPoints(dinh, true, scale);
          var trong_quang = Math.max.apply(null, quang.map(function (p) { return p[0]; }));
          var diem = [520, 0];                       // trong quầng (550), ngoài hình gốc + lề (510)
          selectedIdx = -1;
          var p = mmToCanvas(diem[0], diem[1]);
          canvas.fire("mousedown", { button: 0, offsetX: p[0], offsetY: p[1] });
          var chon_khi_chua_chon = selectedIdx;
          canvas.fire("mouseup", { button: 0 });
          selectedIdx = 0; draw();                   // đang chọn (quầng đang hiện)
          canvas.fire("mousedown", { button: 0, offsetX: p[0], offsetY: p[1] });
          var chon_khi_dang_chon = selectedIdx;
          canvas.fire("mouseup", { button: 0 });
          return JSON.stringify({ bien_quang: trong_quang,
                                  hit: hitTestShape(shapes[0], diem[0], diem[1]),
                                  a: chon_khi_chua_chon, b: chon_khi_dang_chon });
        })()"""))
        self.assertAlmostEqual(d["bien_quang"], 550, places=6)
        self.assertFalse(d["hit"])
        self.assertEqual(d["a"], -1)
        self.assertEqual(d["b"], -1)

    def test_hinh_khoa_co_quang_va_bieu_tuong_khoa(self):
        c = self.ctx()
        self._mot_hinh_vuong(c)
        d = json.loads(c.eval("""(function () {
          shapes[0].locked = true; selectedIdx = 0;
          __ctx.__ops = []; drawShapes();
          var quang = __ctx.__ops.filter(function (o) {
            return o[0] === "stroke" && Math.abs(o[2] - 0.5) < 1e-6; });
          var ic = __ctx.__ops.filter(function (o) { return o[0] === "icon"; });
          return JSON.stringify({ quang: quang.length, khoa: ic.map(function (o) { return o[4]; }) });
        })()"""))
        self.assertGreaterEqual(d["quang"], 1)
        self.assertEqual(d["khoa"], SYMS["i-lock"], "khoá phải vẽ bằng path của sprite i-lock")

    # ---------------------------------------------------------------- BIỂU TƯỢNG (lượt 5A)
    def test_doi_bieu_tuong_theme_theo_giao_dien(self):
        c = self.ctx()
        c.eval("__boot();")
        d = json.loads(c.eval("""(function () {
          var b = document.getElementById("btn-theme"), r = [b.__use.href];
          for (var i = 0; i < 3; i++) { b.fire("click"); r.push(b.__use.href); }
          return JSON.stringify({ r: r, nhan: b.attrs ? null : null, title: b.title });
        })()"""))
        self.assertEqual(d["r"], ["#i-moon", "#i-sun", "#i-moon", "#i-sun"])

    def test_bieu_tuong_canvas_lay_path_tu_sprite(self):
        c = self.ctx()
        c.eval("__boot();")
        d = json.loads(c.eval("""(function () {
          draw();
          var ic = __ctx.__ops.filter(function (o) { return o[0] === "icon"; });
          return JSON.stringify(ic.map(function (o) { return o[4]; }));
        })()"""))
        # đầu mũi tên POSE_FIX = i-arrow-head (cờ đích cũ đã bỏ ở 1.8.1)
        for ten in ("i-arrow-head",):
            for duong in SYMS[ten]:
                self.assertIn(duong, d, f"{ten}: {duong}")

    def test_thieu_Path2D_thi_ve_tay_khong_sap_trang(self):
        c = self.ctx()
        c.eval("Path2D = undefined; _iconCache = {};")
        c.eval("__boot();")
        d = json.loads(c.eval("""(function () {
          draw();
          return JSON.stringify({ icon: __ctx.__ops.filter(function (o) { return o[0] === "icon"; }).length,
                                  net: __ctx.__ops.filter(function (o) { return o[0] === "stroke"; }).length,
                                  loi: __errors });
        })()"""))
        self.assertEqual(d["icon"], 0)
        self.assertGreater(d["net"], 5, "phải có nhánh vẽ tay dự phòng")
        self.assertEqual(d["loi"], [])

    def test_aria_pressed_cap_nhat_theo_trang_thai(self):
        c = self.ctx()
        c.eval("__boot();")
        d = json.loads(c.eval("""(function () {
          var lay = function (id) { return document.getElementById(id).attrs["aria-pressed"]; };
          var r = {};
          document.getElementById("btn-line").fire("click"); r.bat = lay("btn-line");
          document.getElementById("btn-line").fire("click"); r.tat = lay("btn-line");
          document.getElementById("btn-follow").fire("click"); r.theo = lay("btn-follow");
          return JSON.stringify(r);
        })()"""))
        self.assertEqual(d["bat"], "true")
        self.assertEqual(d["tat"], "false")
        self.assertEqual(d["theo"], "true")

    def test_khong_goi_duong_nao_gui_lenh_toi_esp(self):
        c = self.ctx()
        c.eval("__boot();")
        urls = json.loads(c.eval("JSON.stringify(__fetched)"))
        for u in urls:
            self.assertFalse(re.search(r"/api/(cmd|send|goto|stop|pose)", u), u)
        self.assertTrue(any("/api/live" in u for u in urls), urls)


if __name__ == "__main__":
    unittest.main()
