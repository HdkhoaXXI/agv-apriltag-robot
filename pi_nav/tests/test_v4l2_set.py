# -*- coding: utf-8 -*-
"""1.8.3: ghi MỘT control (đọc lại), chặn control cấm, khoá khi chạy lộ trình, web hiệu chuẩn, bố cục Agvtag.
Camera GIẢ hoàn toàn – không gọi v4l2-ctl, không chạm camera thật."""
import importlib
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
import urllib.error

HERE = os.path.dirname(os.path.abspath(__file__))
PI_NAV = os.path.dirname(HERE)
TV = os.path.join(PI_NAV, "tagview")
sys.path.insert(0, TV)
sys.path.insert(0, PI_NAV)
import v4l2mon                          # noqa: E402

try:
    from py_mini_racer import MiniRacer
except ImportError:
    MiniRacer = None

CALIB = os.path.expanduser("~/calibration_codes")


class Cam:
    """Camera giả: nhớ mọi lệnh ghi."""

    def __init__(self):
        self.v = {"gain": 5, "auto_exposure": 3, "exposure_time_absolute": 100, "focus_absolute": 10,
                  "brightness": 0}
        self.ghi = []

    def read(self):
        base = {"gain": {"type": "int", "min": 0, "max": 63, "step": 1, "default": 32},
                "brightness": {"type": "int", "min": -128, "max": 127, "step": 1, "default": 0},
                "auto_exposure": {"type": "menu", "min": 0, "max": 3, "default": 3},
                "exposure_time_absolute": {"type": "int", "min": 1, "max": 5000, "step": 1, "default": 313},
                "focus_absolute": {"type": "int", "min": 0, "max": 250, "default": 0}}
        if self.v["auto_exposure"] == 3:
            base["exposure_time_absolute"]["flags"] = "inactive"
        return {n: dict(c, value=self.v[n]) for n, c in base.items()}

    def set(self, device, name, value):
        self.ghi.append((name, value))
        self.v[name] = value
        return 0, ""


class TestGhiMotControl(unittest.TestCase):
    def setUp(self):
        self.cam = Cam()

    def ghi(self, name, value, set_fn=None):
        return v4l2mon.set_one("gia", name, value, self.cam.read, set_fn or self.cam.set)

    def test_ghi_roi_doc_lai(self):
        r = self.ghi("gain", 40)
        self.assertTrue(r["ok"], r)
        self.assertEqual((r["got"], r["controls"]["gain"]["value"], self.cam.ghi), (40, 40, [("gain", 40)]))

    def test_camera_khong_nhan_thi_bao_loi(self):
        r = self.ghi("gain", 40, set_fn=lambda *a: (0, ""))
        self.assertFalse(r["ok"])
        self.assertEqual(r["got"], 5)

    def test_chan_truoc_khi_ghi(self):
        for name, value in (("focus_absolute", 1), ("zoom_absolute", 1), ("width", 640), ("frame_rate", 5),
                            ("gain", 64), ("gain", -1), ("gain", "5"), ("gain", True), (None, 1), ("gamma", 5),
                            ("exposure_time_absolute", 50)):        # inactive khi đang tự động
            self.assertFalse(self.ghi(name, value)["ok"], (name, value))
        self.assertEqual(self.cam.ghi, [])

    def test_bang_chi_co_control_duoc_phep(self):
        hang = v4l2mon.panel_controls(self.cam.read())
        self.assertEqual([h["name"] for h in hang],
                         ["auto_exposure", "exposure_time_absolute", "gain", "brightness"])
        self.assertEqual((hang[3]["min"], hang[3]["max"], hang[3]["default"]), (-128, 127, 0))
        self.assertEqual({n for n, _ in v4l2mon.PANEL}, set(v4l2mon.ALLOW_CTRLS))


TEXT_L = """
                     brightness 0x00980900 (int)    : min=-128 max=127 step=1 default=0 value=0
        white_balance_automatic 0x0098090c (bool)   : default=1 value=0
         backlight_compensation 0x0098091c (int)    : min=0 max=1 step=1 default=0 value=1
           power_line_frequency 0x00980918 (menu)   : min=0 max=2 default=1 value=1 (50 Hz)
				0: Disabled
				1: 50 Hz
				2: 60 Hz
                  auto_exposure 0x009a0901 (menu)   : min=0 max=3 default=3 value=3 (Aperture Priority Mode)
				1: Manual Mode
				3: Aperture Priority Mode
         exposure_time_absolute 0x009a0902 (int)    : min=1 max=5000 step=1 default=313 value=99 flags=inactive
"""


class CamL(Cam):
    """Giả lập theo đúng danh sách driver: menu chỉ nhận mục có thật (sai -> rc 255 như v4l2-ctl)."""

    def __init__(self, nuot=0):
        self.c = v4l2mon.parse_ctrls(TEXT_L)
        self.ghi, self.nuot = [], nuot               # `nuot` lần đầu ghi auto_exposure bị camera bỏ qua

    def read(self):
        c = {n: dict(v) for n, v in self.c.items()}
        if c["auto_exposure"]["value"] == 1:
            c["exposure_time_absolute"].pop("flags", None)
        return c

    def set(self, device, name, value):
        self.ghi.append((name, value))
        c = self.read()[name]
        if v4l2mon.invalid_value(c, value) or "inactive" in c.get("flags", ""):
            return 255, "VIDIOC_S_EXT_CTRLS: failed: Invalid argument"
        if name == "auto_exposure" and self.nuot:
            self.nuot -= 1
            return 255, "Invalid argument"
        self.c[name]["value"] = value
        return 0, ""


FILE_CU = {n: {"value": v} for n, v in (("exposure_time_absolute", 99), ("auto_exposure", 1),
                                        ("power_line_frequency", 1), ("backlight_compensation", 0))}


class TestTheoDriver(unittest.TestCase):
    def test_menu_va_kieu_doc_tu_driver(self):
        hang = {h["name"]: h for h in v4l2mon.panel_controls(CamL().read())}
        self.assertEqual(hang["auto_exposure"]["menu"], [[1, "Manual Mode"], [3, "Aperture Priority Mode"]])
        self.assertEqual([t for _, t in hang["power_line_frequency"]["menu"]], ["Disabled", "50 Hz", "60 Hz"])
        self.assertEqual((hang["brightness"]["min"], hang["white_balance_automatic"]["type"]), (-128, "bool"))

    def test_gia_tri_ngoai_menu_bi_chan_truoc_khi_ghi(self):
        cam = CamL()
        for v in (0, 2):
            r = v4l2mon.set_one("gia", "auto_exposure", v, cam.read, cam.set)
            self.assertIn("Manual Mode", r["error"])
        self.assertEqual(cam.ghi, [])
        plan, skip = v4l2mon.plan_writes({"auto_exposure": {"value": 2}}, cam.read())
        self.assertEqual((plan, [q["name"] for q in skip]), ([], ["auto_exposure"]))

    def test_file_cu_ghi_dung_thu_tu_va_thu_lai_mot_lan(self):
        cam = CamL(nuot=1)
        plan, skip = v4l2mon.plan_writes(FILE_CU, cam.read())
        self.assertEqual((plan[0]["name"], plan[-1]["name"], skip), ("auto_exposure", "exposure_time_absolute", []))
        _r, after, bad, held = v4l2mon.apply_verified("gia", plan, cam.read, cam.set)
        self.assertEqual((bad, held, after["auto_exposure"]["value"], after["exposure_time_absolute"]["value"]),
                         ([], [], 1, 99))
        self.assertEqual([n for n, _ in cam.ghi].count("auto_exposure"), 2)

    def test_van_lech_thi_canh_bao_den_khi_dung(self):
        cam = CamL(nuot=9)
        _r, after, bad, _h = v4l2mon.apply_verified("gia", v4l2mon.plan_writes(FILE_CU)[0], cam.read, cam.set)
        self.assertEqual([r["name"] for r in bad], ["auto_exposure"])
        self.assertEqual([n for n, _ in cam.ghi].count("auto_exposure"), 2)          # chỉ thử lại MỘT lần
        mon = v4l2mon.V4l2Monitor("gia", read_fn=lambda: TEXT_L)
        mon.lech = {r["name"]: r["want"] for r in bad}
        self.assertEqual(mon.canh(after), "CAMERA LỆCH: auto_exposure muốn 1, đang 3")
        after["auto_exposure"]["value"] = 1
        self.assertEqual((mon.canh(after), mon.lech), ("", {}))

    @unittest.skipIf(MiniRacer is None, "khong co py_mini_racer – JS CHUA KIEM")
    def test_bang_tick_o_chon_va_xam(self):
        c = MiniRacer()
        c.eval(DOM_GIA)
        c.eval(TestBoCuc.doc("static", "v4l2panel.js"))
        c.eval("var p = V4L2Panel({}); p.show(%s);" % json.dumps(
            {"controls": v4l2mon.panel_controls(CamL().read()), "khoa": False, "canh": "CAMERA LỆCH: x"}))
        html = c.eval("__els['v4l2-ctrls'].innerHTML")
        o = {m.group(1): m.group(0) for m in re.finditer(r'<(?:input|select)[^>]*data-v4="(\w+)"[^>]*>', html)}
        self.assertIn('type="checkbox"', o["white_balance_automatic"])
        self.assertIn('type="checkbox"', o["backlight_compensation"])
        self.assertIn(" checked", o["backlight_compensation"])
        self.assertTrue(o["auto_exposure"].startswith("<select"))
        self.assertIn('<option value="3" selected>Aperture Priority Mode</option>', html)
        self.assertNotIn('<option value="2">Aperture', html)
        self.assertIn(" disabled", o["exposure_time_absolute"])
        self.assertEqual(c.eval("__els['v4l2-lech'].textContent"), "CAMERA LỆCH: x")
        c.eval("__els['v4l2-ctrls'].l.change({ target: { type: 'checkbox', checked: true, value: 'on',"
               " dataset: { v4: 'white_balance_automatic' } } });")
        self.assertEqual(json.loads(c.eval("JSON.stringify(__log.filter(function (x) { return x[0] === '/api/v4l2/set'; }))")),
                         [["/api/v4l2/set", {"name": "white_balance_automatic", "value": 1}]])


class _TraLoi:
    def __init__(self, d):
        self.d = d

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self):
        return json.dumps(self.d).encode()


class TestHoiKhoa(unittest.TestCase):
    def test_cac_truong_hop(self):
        def mo(d):
            return v4l2mon.lock_from_map(opener=lambda *a, **k: _TraLoi(d))

        def loi(e):
            def op(*a, **k):
                raise e
            return v4l2mon.lock_from_map(opener=op)
        self.assertEqual(mo({"khoa": False, "ly_do": ""}), "")
        self.assertEqual(mo({"khoa": True, "ly_do": "đang chạy lộ trình"}), "đang chạy lộ trình")
        self.assertEqual(loi(urllib.error.URLError(ConnectionRefusedError())), "")   # pi_map không chạy
        self.assertTrue(loi(urllib.error.URLError(TimeoutError())))                  # không chắc -> khoá
        self.assertTrue(loi(ValueError("rac")))


class TestApiTagview(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tv = importlib.import_module("app") if "pi_nav/tagview" in str(
            getattr(sys.modules.get("app"), "__file__", "pi_nav/tagview")) else None
        if cls.tv is None:                      # tên "app" đã là pi_map trong cùng tiến trình
            spec = importlib.util.spec_from_file_location("tagview_app_v4l2", os.path.join(TV, "app.py"))
            cls.tv = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(cls.tv)

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="agvtag_v4l2_set_")
        self.cam = Cam()
        S = self.tv.S
        self.cu = (S.mon, S.v4l2_lock_fn)
        text = lambda: "".join(                                                 # noqa: E731
            f"{n} 0x00980900 ({c['type']}) : min={c['min']} max={c['max']} default={c['default']} value={c['value']}"
            + (f" flags={c['flags']}" if c.get("flags") else "") + "\n" for n, c in self.cam.read().items())
        S.mon = v4l2mon.V4l2Monitor("gia", folder=self.dir, read_fn=text, set_fn=self.cam.set)
        S.v4l2_lock_fn = None
        self.cli = self.tv.app.test_client()

    def tearDown(self):
        self.tv.S.mon, self.tv.S.v4l2_lock_fn = self.cu
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_doc_ghi(self):
        d = self.cli.get("/api/v4l2/controls").get_json()
        self.assertTrue(d["ok"], d)
        self.assertNotIn("focus_absolute", [c["name"] for c in d["controls"]])
        r = self.cli.post("/api/v4l2/set", json={"name": "gain", "value": 33}).get_json()
        self.assertTrue(r["ok"], r)
        self.assertEqual(self.cam.ghi, [("gain", 33)])
        self.assertIsNone(self.tv.S.mon.event)

    def test_hang_rao(self):
        than = {"name": "gain", "value": 33}
        self.assertEqual(self.cli.post("/api/v4l2/set", json=than,
                                       environ_base={"REMOTE_ADDR": "192.168.1.9"}).status_code, 403)
        self.assertEqual(self.cli.post("/api/v4l2/set", data="name=gain").status_code, 415)
        self.assertFalse(self.cli.post("/api/v4l2/set", json={"name": "focus_absolute", "value": 1}).get_json()["ok"])
        self.assertEqual(self.cam.ghi, [])

    def test_khoa_khi_chay_lo_trinh(self):
        name = self.cli.post("/api/v4l2/save", json={}).get_json()["file"]
        self.tv.S.v4l2_lock_fn = lambda: "đang chạy lộ trình"
        r = self.cli.post("/api/v4l2/set", json={"name": "gain", "value": 33})
        self.assertEqual((r.status_code, r.get_json()["ly_do"]), (409, "đang chạy lộ trình"))
        self.assertEqual(self.cli.post("/api/v4l2/apply", json={"file": name, "confirm": True}).status_code, 409)
        self.assertTrue(self.cli.get("/api/v4l2/controls").get_json()["khoa"])
        self.assertEqual(self.cam.ghi, [])


@unittest.skipUnless(os.path.isfile(os.path.join(CALIB, "cam_web_server.py")), "không có web hiệu chuẩn")
class TestWebHieuChuan(unittest.TestCase):
    """Cổng 5000 vẫn đọc / ghi được qua module chung; hàm đọc / ghi camera bị thay bằng camera giả."""

    @classmethod
    def setUpClass(cls):
        cu, sys.dont_write_bytecode = sys.dont_write_bytecode, True
        sys.path.append(CALIB)
        try:
            cls.ws = importlib.import_module("cam_web_server")
        finally:
            sys.dont_write_bytecode = cu

    def setUp(self):
        self.cam, self.cu = Cam(), (self.ws._v4l2_read, v4l2mon._set_ctrl, os.getcwd())
        self.dir = tempfile.mkdtemp(prefix="calib_web_")
        os.chdir(self.dir)                                  # v4l2_saved_config.json ghi theo thư mục làm việc
        self.ws._v4l2_read = self.cam.read
        v4l2mon._set_ctrl = self.cam.set
        self.cli = self.ws.app.test_client()

    def tearDown(self):
        self.ws._v4l2_read, v4l2mon._set_ctrl = self.cu[0], self.cu[1]
        os.chdir(self.cu[2])
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_module_chung(self):
        self.assertIs(self.ws.v4l2mon, v4l2mon)

    def test_doc_ghi_dung_dang_cu(self):
        d = self.cli.get("/api/get_v4l2_controls").get_json()
        self.assertEqual(d["status"], "success")
        gain = next(c for c in d["data"] if c["name"] == "gain")
        self.assertEqual(gain, {"name": "gain", "type": "int", "min": 0, "max": 63, "step": 1,
                                "default": 32, "value": 5})
        r = self.cli.post("/api/set_v4l2", json={"control": "gain", "value": 20}).get_json()
        self.assertEqual(r["status"], "success", r)
        with open(os.path.join(self.dir, "v4l2_saved_config.json"), encoding="utf-8") as fh:
            self.assertEqual(json.load(fh), {"gain": 20})
        r = self.cli.post("/api/set_v4l2", json={"control": "focus_absolute", "value": 1}).get_json()
        self.assertEqual(r["status"], "error")
        self.assertEqual(self.cam.ghi, [("gain", 20)])


DOM_GIA = r"""
var __els = {}, __log = [], __tra = {};
function El() { this.l = {}; this.innerHTML = ""; this.textContent = ""; this.value = ""; this.hidden = false; this.disabled = false; }
El.prototype.addEventListener = function (t, f) { this.l[t] = f; };
El.prototype.querySelectorAll = function () { return []; };
var document = { getElementById: function (i) { return __els[i] || (__els[i] = new El()); }, activeElement: null };
function setInterval() {}
function fetch(u, o) {
  __log.push([u, o && o.body ? JSON.parse(o.body) : null]);
  var j = __tra[u.split("?")[0]] || {};
  return Promise.resolve({ json: function () { return Promise.resolve(j); } });
}
"""


@unittest.skipIf(MiniRacer is None, "khong co py_mini_racer – JS CHUA KIEM")
class TestBangTrongV8(unittest.TestCase):
    def setUp(self):
        self.c = MiniRacer()
        self.c.eval(DOM_GIA)
        self.c.eval(TestBoCuc.doc("static", "v4l2panel.js"))
        self.c.eval("var p = V4L2Panel({});")
        self.hang = v4l2mon.panel_controls(Cam().read())

    def js(self, s):
        return json.loads(self.c.eval(f"JSON.stringify({s})"))

    def test_hang_va_khoa(self):
        self.c.eval(f"p.show({json.dumps({'controls': self.hang, 'khoa': False})});")
        html = self.js("__els['v4l2-ctrls'].innerHTML")
        self.assertEqual(html.count('class="v4r"'), 4)
        self.assertIn('min="-128" max="127"', html)
        self.assertEqual(html.count(" disabled"), 2)                  # chỉ ô phơi sáng (inactive): thanh + ô số
        self.c.eval(f"p.show({json.dumps({'controls': self.hang[:2], 'khoa': True, 'ly_do': 'đang chạy lộ trình'})});")
        self.assertEqual(self.js("__els['v4l2-ctrls'].innerHTML").count(" disabled"), 4)
        self.assertEqual(self.js("[__els['v4l2-lock'].textContent, __els['v4l2-load'].disabled]"),
                         ["KHOÁ: đang chạy lộ trình", True])

    def test_doi_o_thi_gui_dung_mot_lenh_ghi(self):
        self.c.eval("__tra['/api/v4l2/set'] = {ok: true, got: 40, controls: []};")
        self.c.eval("__els['v4l2-ctrls'].l.change({target: {value: '40', dataset: {v4: 'gain'}}});")
        for _ in range(5):
            self.c.eval("0")
        ghi = [x for x in self.js("__log") if x[0] == "/api/v4l2/set"]
        self.assertEqual(ghi, [["/api/v4l2/set", {"name": "gain", "value": 40}]])


@unittest.skipIf(MiniRacer is None, "khong co py_mini_racer – JS CHUA KIEM")
class TestNutTaiBamHaiLan(unittest.TestCase):
    """"Tải cấu hình đang chọn": lần 1 chỉ xem kế hoạch, lần 2 (cùng file, trong 4 s) mới ghi. DOM / mạng đều giả."""

    CHU = "Tải cấu hình đang chọn"

    def setUp(self):
        self.c = MiniRacer()
        self.c.eval(DOM_GIA)
        self.c.eval("""
var __tm = [], __cls = [];
function setTimeout(f, ms) { __tm.push([f, ms]); return __tm.length; }
function clearTimeout(i) { if (__tm[i - 1]) __tm[i - 1] = null; }
function mkTr(f) { return { dataset: { f: f }, onclick: null, querySelector: function () { return null; },
                            classList: { toggle: function () {} } }; }
var __tr = [mkTr('a.json'), mkTr('b.json')];
__els['v4l2-list'] = new El();
__els['v4l2-list'].querySelectorAll = function (q) { return q === 'tr[data-f]' ? __tr : []; };
var nut = __els['v4l2-load'] = new El();
nut.textContent = '%s'; nut.title = 'tip0';
nut.classList = { add: function (c) { __cls.push('+' + c); }, remove: function (c) { __cls.push('-' + c); } };
__tra['/api/v4l2/list'] = { files: [{ file: 'a.json', time: '', reason: '', changed: [] }] };
__tra['/api/v4l2/plan'] = { plan: [{ name: 'gain', value: 5 }], skip: [{ name: 'focus_absolute', reason: 'cấm' }] };
__tra['/api/v4l2/apply'] = { ok: true, compare: [{ ok: true }] };
""" % self.CHU)
        self.c.eval(TestBoCuc.doc("static", "v4l2panel.js"))
        self.c.eval("var p = V4L2Panel({});")
        self.bom()
        self.c.eval("p.loadList();")
        self.bom()

    def bom(self):
        for _ in range(12):
            self.c.eval("0")

    def js(self, s):
        return json.loads(self.c.eval(f"JSON.stringify({s})"))

    def bam(self):
        self.c.eval("nut.l.click();")
        self.bom()

    def chon(self, i):
        self.c.eval(f"__tr[{i}].onclick({{target: {{}}}});")

    def n_ghi(self):
        return len([x for x in self.js("__log") if x[0] == "/api/v4l2/apply"])

    def test_chua_chon_file(self):
        self.bam()
        self.assertIn("Chọn 1 file", self.js("__els['v4l2-msg'].innerHTML"))
        self.assertEqual(self.js("[nut.textContent, __log.length]")[0], self.CHU)

    def test_lan_1_chi_cho_lan_2_moi_ghi(self):
        self.chon(0)
        self.bam()
        self.assertEqual(self.js("nut.textContent"), self.CHU + "?")
        self.assertIn("+v4-cho", self.js("__cls"))
        self.assertIn("gain=5", self.js("nut.title"))
        self.assertIn("focus_absolute", self.js("nut.title"))
        self.assertIn("Bấm lần nữa để ghi 1 control từ a.json", self.js("__els['v4l2-msg'].innerHTML"))
        self.assertEqual(self.n_ghi(), 0)
        self.assertEqual(self.js("__tm[__tm.length - 1][1]"), 4000)
        self.bam()
        self.assertEqual(self.n_ghi(), 1)
        ghi = [x for x in self.js("__log") if x[0] == "/api/v4l2/apply"][0]
        self.assertEqual(ghi[1], {"file": "a.json", "confirm": True})
        self.assertEqual((self.js("nut.textContent"), self.js("nut.title")), (self.CHU, "tip0"))
        self.assertIn("-v4-cho", self.js("__cls"))
        self.assertIn("khớp", self.js("__els['v4l2-msg'].innerHTML"))
        self.assertFalse(self.js("nut.disabled"))

    def test_qua_4_giay_tu_huy(self):
        self.chon(0)
        self.bam()
        self.c.eval("__tm[__tm.length - 1][0]();")
        self.assertEqual((self.js("nut.textContent"), self.js("nut.title")), (self.CHU, "tip0"))
        self.assertEqual(self.js("__els['v4l2-msg'].innerHTML"), "")
        self.bam()                                                    # sau khi huỷ, bấm lại = lần 1 mới, không ghi
        self.assertEqual(self.n_ghi(), 0)
        self.assertEqual(self.js("nut.textContent"), self.CHU + "?")

    def test_doi_file_huy(self):
        self.chon(0)
        self.bam()
        self.chon(1)
        self.assertEqual(self.js("nut.textContent"), self.CHU)
        self.bam()
        self.assertEqual(self.n_ghi(), 0)

    def test_bi_khoa_huy(self):
        self.chon(0)
        self.bam()
        self.c.eval("p.show({controls: [], khoa: true, ly_do: 'x'});")
        self.assertEqual(self.js("nut.textContent"), self.CHU)
        self.assertTrue(self.js("nut.disabled"))

    def test_loi_ke_hoach_khong_doi_trang_thai(self):
        self.c.eval("__tra['/api/v4l2/plan'] = { error: 'khong doc duoc file' };")
        self.chon(0)
        self.bam()
        self.assertEqual(self.js("nut.textContent"), self.CHU)
        self.assertIn("khong doc duoc file", self.js("__els['v4l2-msg'].innerHTML"))

    def test_ghi_loi_tra_nut(self):
        self.c.eval("__tra['/api/v4l2/apply'] = { ok: false, error: 'xe dang chay' };")
        self.chon(0)
        self.bam()
        self.bam()
        self.assertEqual(self.js("nut.textContent"), self.CHU)
        self.assertIn("xe dang chay", self.js("__els['v4l2-msg'].innerHTML"))
        self.assertFalse(self.js("nut.disabled"))


@unittest.skipUnless(os.path.isfile(os.path.join(CALIB, "cam_web_server.py")), "không có web hiệu chuẩn")
class TestTaiCauHinhDaLuu(TestWebHieuChuan):
    """Cổng 5000: không tự ghi lúc khởi động; chỉ nút "Tải cấu hình đã lưu" mới ghi."""

    def luu(self, d):
        with open(os.path.join(self.dir, "v4l2_saved_config.json"), "w", encoding="utf-8") as fh:
            json.dump(d, fh)

    def tai(self):
        return self.cli.post("/api/load_saved_v4l2", json={}).get_json()

    def test_khong_con_tu_ghi_luc_khoi_dong(self):
        for ten in os.listdir(CALIB):
            if ten.endswith(".py") and ten != "cam_web_server.py":
                with open(os.path.join(CALIB, ten), encoding="utf-8") as fh:
                    src = fh.read()
                self.assertNotIn("v4l2_saved_config", src, ten)
                self.assertNotRegex(src, r"v4l2-ctl[^\n]*[\"']-c[\"']", ten)

    def test_nut_ghi_dung_thu_tu_va_giu_nguyen_file(self):
        saved = {"exposure_time_absolute": 200, "gain": 7, "auto_exposure": 1, "focus_absolute": 99}
        self.luu(saved)
        self.assertEqual(self.cam.ghi, [])
        r = self.tai()
        self.assertEqual(r["status"], "success", r)
        self.assertEqual(self.cam.ghi, [("auto_exposure", 1), ("gain", 7), ("exposure_time_absolute", 200)])
        self.assertIn("không ghi: focus_absolute", r["message"])
        with open(os.path.join(self.dir, "v4l2_saved_config.json"), encoding="utf-8") as fh:
            self.assertEqual(json.load(fh), saved)

    def test_thieu_file_va_camera_khong_nhan(self):
        self.assertEqual(self.tai()["status"], "error")
        self.assertEqual(self.cli.post("/api/load_saved_v4l2", data="x").status_code, 415)
        self.assertEqual(self.cam.ghi, [])
        self.luu({"gain": 7})
        v4l2mon._set_ctrl = lambda *a: (0, "")
        r = self.tai()
        self.assertEqual(r["status"], "error", r)
        self.assertIn("LỆCH", r["message"])

    def test_co_nut_tren_trang(self):
        html = self.cli.get("/").get_data(as_text=True)
        self.assertIn('onclick="loadSavedV4L2()">Tải cấu hình đã lưu<', html)
        self.assertEqual(html.count("loadSavedV4L2("), 2)          # nút + định nghĩa: không tự gọi


class TestBoCuc(unittest.TestCase):
    @staticmethod
    def doc(*p):
        with open(os.path.join(TV, *p), encoding="utf-8") as fh:
            return fh.read()

    def test_vi_tri_cac_khoi(self):
        html = self.doc("templates", "index.html")
        trai = html[html.index('<section id="left">'):html.index('<section id="right">')]
        phai = html[html.index('<section id="right">'):]
        # dưới ảnh: dòng số liệu + ô tô điểm cháy + chú giải "?"
        self.assertLess(trai.index('id="frame"'), trai.index('id="img-line"'))
        for i in ("img-line", "opt-sat", "legend-q", "legend-pop"):
            self.assertIn(f'id="{i}"', trai, i)
        self.assertNotIn('<div id="imgwrap" title=', html)
        # ô Vị trí xe THẬT trên cùng cột phải, trên "Tag thấy được"
        self.assertRegex(phai, r'^<section id="right">\s*<form id="robot-form"')
        self.assertLess(phai.index('id="robot-clear"'), phai.index("Tag thấy được"))
        css = self.doc("static", "tagview.css")
        self.assertIn("#legend-q:hover #legend-pop", css)
        self.assertNotIn("grid-column: 1 / -1", css)                 # không còn thanh ghim đáy

    def test_bang_camera_mot_hang_moi_control(self):
        html, css = self.doc("templates", "index.html"), self.doc("static", "v4l2panel.css")
        for i in ("v4l2-ctrls", "v4l2-lock", "v4l2-note", "v4l2-save", "v4l2-load", "v4l2-list"):
            self.assertIn(f'id="{i}"', html, i)
        self.assertRegex(css, r"\.v4r \{[^}]*grid-template-columns: [^;]+;[^}]*height: 22px")
        self.assertRegex(css, r"\.v4-hang \{[^}]*flex-wrap: wrap")                  # hẹp: nút xuống dòng
        self.assertNotRegex(css, r"\.v4n \{[^}]*(ellipsis|nowrap)")                  # nhãn hiện đủ chữ
        self.assertRegex(css, r"\.hist table \{[^}]*table-layout: fixed")
        self.assertRegex(css, r"\.hist \{ max-height: calc\(3 \*")
        js = self.doc("static", "v4l2panel.js")
        self.assertIn("min ${c.min}", js)
        self.assertIn("mặc định ${c.default}", js)
        self.assertEqual(len(re.findall(r"<details>", js)), 1)       # cột "đổi so với trước" thu gọn


if __name__ == "__main__":
    unittest.main()
