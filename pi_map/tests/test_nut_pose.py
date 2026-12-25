# -*- coding: utf-8 -*-
"""Nút POSE gộp thao tác (vitri.js, 25/12/2026): màu theo trạng thái xe, bốn bước, đổi cách, mọi đường huỷ không gửi gì."""
import json
import unittest

import live_state
import test_ctl_js as cj
import test_js_dom as dom

DUNG = r"""
CTL_ON.khung = { x_min_mm: -1510, x_max_mm: 1355, y_min_mm: -1000, y_max_mm: 1200 };
CTL_ON.map_dung = { file: "default.json", name: "Phòng thử" };
var __gio = 1e6; Date.now = function () { return __gio; };                     // đồng hồ giả (ms)
var __hen = []; setTimeout = function (f, ms) { __hen.push([__gio + ms, f]); return __hen.length; };
var __vt = { camera: null, tham_khao: null, cam_ly_do: "không thấy tag nào", do_cuoi: null }, __treo = null;
var __f0 = fetch; fetch = function (u, o) {
  if (u === "/api/vitri") return Promise.resolve({ json: function () { return Promise.resolve(JSON.parse(JSON.stringify(__vt))); } });
  if (u.indexOf("/api/live/thay") === 0) return Promise.resolve({ json: function () { return Promise.resolve({ ok: false }); } });
  if (u === "/api/ctl/pose" && __treo !== null) { __f0(u, o); return new Promise(function (r) { __treo = function (tl) {
    r({ json: function () { return Promise.resolve(tl); } }); }; }); }
  return __f0(u, o); };
var __sta = { mode: "DONE", loc: 2 }, __odo = { x_mm: 0, y_mm: 0, th_mrad: 0, v_mm_s: 0, w_mrad_s: 0 }, __them = {};
function __song() { ctlOnLive(Object.assign({ ctl: CTL_ON, sta: Object.assign({ age_s: 0 }, __sta),
  pose: Object.assign({ age_s: 0 }, __odo) }, __them)); }
function __qua(ms) { for (var t = 0; t < ms; t += 200) { __gio += 200;
  var h = __hen; __hen = []; h.forEach(function (x) { if (x[0] <= __gio) x[1](); else __hen.push(x); }); __song(); } }
function __o(i, j) { var p = mmToCanvas(-1510 + 250 * i + 125, -1000 + 250 * j + 125);
  chuotXuong({ offsetX: p[0], offsetY: p[1], button: 0, detail: 1 }); }
function __cham(i, j) { var p = mmToCanvas(-1510 + 250 * i + 125, -1000 + 250 * j + 125);
  canvas.fire("touchstart", { touches: [{ clientX: p[0], clientY: p[1] }], preventDefault: function () {} }); canvas.fire("touchend", { touches: [] }); }
function __go(id, v) { var e = $(id); e.value = v; e.fire("input", {}); }
function __nut(id) { var e = $(id); return e.disabled ? "mo" : e.className; }
"""
CAM = "{ x_mm: 1009, y_mm: 675, yaw_deg: -158.1, tuoi_s: 0.2, tags: '4' }"
TK = "{ x_mm: 1005, y_mm: 692, yaw_deg: -157.4, tuoi_s: 0.2, chu: 'ID2 2,49 m' }"


@unittest.skipIf(dom.MiniRacer is None, "khong co py_mini_racer")
class PoseBase(cj.CtlBase):
    def setUp(self):
        super().setUp()
        for f in ("quet_sua.js", "vitri.js", "lotrinh_ve.js"):
            self.c.eval(dom._doc("static", f))
        self.v(DUNG + "__unlock(); setPanel('ctl', false); __song();")

    def v(self, js):
        self.c.eval(js)
        for _ in range(8):
            self.c.eval("1")                                         # nhả vi tác vụ

    def bam(self, *nut):
        for n in nut:
            self.v("__click('%s');" % {"POSE": "ctl-pose", "map": "ctl-pose-chon", "cam": "ctl-pose-cam", "do": "ctl-pose-do"}[n])

    def nut(self, ten="pose"):
        return self.j("__nut('ctl-%s')" % ten)

    def hai(self):
        """(hai nút đang hiện?, màu Từ map, màu Từ cam, ô nhập hiện?)"""
        return tuple(self.j("[!$('ctl-pose-hai').hidden, __nut('ctl-pose-chon'), __nut('ctl-pose-cam'), !$('ctl-pose-o').hidden]"))

    def chu(self):
        return self.j("$('ctl-pose-note').textContent")

    def gui(self):
        return [{k: p[1][k] for k in ("x_mm", "y_mm", "th_deg", "nguon")} for p in self.j("__posts") if p[0] == "pose"]

    def cap(self):
        return [None if x == "" else float(x) for x in self.j("VTT_CAP.map(function (i) { return $(i).value; })")]

    def cam(self, camera="null", tham_khao="null"):
        self.v("__vt.camera = %s; __vt.tham_khao = %s;" % (camera, tham_khao))

    def den3(self, cach):
        """tới bước 3 bằng một trong hai nút, đã qua 0,5 s"""
        self.cam(CAM)
        self.bam("POSE", cach)
        if cach == "map":
            self.v("__o(6, 4);")
        self.v("__qua(600);")

    def dong(self, msg=None):
        self.assertEqual(self.hai(), (False, "trang", "trang", False), msg)
        self.assertEqual((self.cap(), self.j("[vttNon, vttChoose, oSang]")), ([None] * 3, [False, False, None]), msg)


class TestBonBuoc(PoseBase):
    def test_tu_map(self):
        self.assertEqual((self.nut(), self.chu()), ("xanh", "Xe đang có pose"))
        self.bam("POSE")
        self.assertEqual((self.hai(), self.chu()), ((True, "trang", "trang", False), "Chọn cách đặt pose"))
        self.bam("map")
        self.assertEqual((self.hai(), self.chu()), ((True, "chon", "trang", False), "Chạm một ô trên bản đồ"))
        self.bam("map")                                              # chưa có ô: bấm lại không làm gì
        self.v("__o(6, 4);")
        self.assertEqual(self.hai(), (True, "cam", "trang", True))
        self.assertEqual(self.j("$('ctl-pose-chon').textContent"), "Từ map ?")
        self.assertEqual((self.cap(), self.chu()), ([115, 125, 0], "Đặt (115; 125; 0°)? Bấm lại để xác nhận"))
        self.v("$('ctl-pose-goc').value = '180'; $('ctl-pose-goc').fire('change', {}); __o(3, 2);")       # đổi ô, giữ θ
        self.assertEqual((self.cap(), self.j("oSang.lay()")), ([-635, -375, 180], [3, 2]))
        self.v("__qua(20000);")                                      # "Từ map" không có hạn
        self.assertEqual((self.hai()[1], self.gui()), ("cam", []))
        self.bam("map")
        self.assertEqual(self.gui(), [{"x_mm": -635, "y_mm": -375, "th_deg": 180, "nguon": "ô"}])
        self.dong()
        self.assertEqual((self.nut(), self.chu()), ("xanh", "Xe đã nhận pose (−635; −375; 180°)"))
        self.v("__qua(2800);")
        self.assertIn("Xe đã nhận", self.chu())
        self.v("__qua(400);")
        self.assertEqual(self.chu(), "Xe đang có pose")

    def test_tu_cam(self):
        self.bam("POSE", "cam")
        self.assertEqual((self.hai(), self.chu()), ((True, "trang", "chon", False), "Chưa lấy được: không thấy tag nào"))
        self.cam(CAM)
        self.v("__qua(1200);")                                       # pose tới sau: tự nhận
        self.assertEqual((self.hai(), self.cap()), ((True, "trang", "cam", True), [1009, 675, -158.1]))
        self.assertIn("Đặt (1009; 675; −158,1°)? Bấm lại để xác nhận", self.chu())
        self.cam("{ x_mm: 1, y_mm: 2, yaw_deg: 3, tuoi_s: 0 }")
        self.v("__qua(4000);")                                       # camera có pose khác: không đổi theo
        self.assertEqual(self.cap(), [1009, 675, -158.1])
        self.assertRegex(self.chu(), "lấy [345] s trước")
        self.assertEqual(self.gui(), [])
        self.bam("cam")
        self.assertEqual(self.gui(), [{"x_mm": 1009, "y_mm": 675, "th_deg": -158.1, "nguon": "camera"}])
        self.dong()

    def test_pose_tham_khao_nhan_vang_khong_bao_gio_tu_gui(self):
        self.cam(tham_khao=TK)
        self.v("__qua(5000);")
        self.assertEqual(self.cap(), [None] * 3)                     # chưa bấm: không tự điền
        self.bam("POSE", "cam")
        self.v("__qua(5000);")
        self.assertEqual(self.cap(), [1005, 692, -157.4])
        self.assertIn("Tham khảo: ID2 2,49 m, có thể lệch nhiều", self.chu())
        self.assertEqual((self.j("$('ctl-pose-note').className"), self.gui()), ("ctl-pose-chu dat canh", []))
        self.bam("cam")
        self.assertEqual([p["nguon"] for p in self.gui()], ["camera tham khảo"])

    def test_sua_so_truoc_khi_gui(self):
        for cach in ("map", "cam"):
            self.v("__posts.length = 0;")
            self.den3(cach)
            for o, sai, loi in (("ctl-px", "", "Nhập đủ"), ("ctl-pth", "181", "θ phải"), ("ctl-px", "1356", "Ngoài diện tích chạy")):
                cu = self.j("$('%s').value" % o)
                self.v("__go('%s', '%s');" % (o, sai))
                self.assertIn(loi, self.chu())
                self.bam(cach)
                self.assertEqual(self.gui(), [], (cach, sai))
                self.assertIn("chon", self.hai())                    # chưa đủ: không phải nút cam
                self.v("__go('%s', '%s');" % (o, cu))
            self.v("__go('ctl-px', '10.4'); __go('ctl-pth', '90.04');")
            self.assertIn("Đặt (10; ", self.chu())
            self.bam(cach)
            self.assertEqual([(p["x_mm"], p["th_deg"], p["nguon"]) for p in self.gui()], [(10, 90, "tay")])

    def test_cham_nhu_chuot(self):
        self.bam("POSE", "map")
        self.v("__cham(6, 4);")
        self.assertEqual((self.hai()[1], self.cap()), ("cam", [115, 125, 0]))
        self.v("__cham(3, 2);")
        self.assertEqual((self.cap(), self.gui()), ([-635, -375, 0], []))

    def test_man_hep_dong_ngan_de_cham_roi_mo_lai(self):
        self.v("ctlNarrow = function () { return true; };")
        self.bam("POSE", "map")
        self.assertEqual((self.j("uiPanel"), self.hai()[1]), ("", "chon"))
        self.v("__cham(6, 4);")
        self.assertEqual((self.j("uiPanel"), self.hai()[1]), ("ctl", "cam"))


class TestBamDup(PoseBase):
    def test_bam_dup_khong_gui(self):
        for cach in ("map", "cam"):
            self.cam(CAM)
            self.bam("POSE", cach)
            if cach == "map":
                self.v("__o(6, 4);")
            self.bam(cach, cach)
            self.v("__gio += 499;")
            self.bam(cach)
            self.assertEqual((self.gui(), "cam" in self.hai()), ([], True), cach)
            self.v("__gio += 1;")
            self.bam(cach)
            self.assertEqual(len(self.gui()), 1, cach)
            self.v("__posts.length = 0;")

    def test_dang_gui_thi_moi_lan_bam_deu_bo_qua(self):
        self.den3("map")
        self.v("__treo = 1;")
        self.bam("map", "map", "cam", "POSE")
        self.v("__o(1, 1);")
        self.assertEqual((len(self.gui()), self.chu(), self.cap()), (1, "Đang gửi…", [115, 125, 0]))
        self.v("__treo({ ok: true });")
        self.dong()


class TestDoiCach(PoseBase):
    def test_doi_o_buoc_2_va_3_ca_hai_chieu(self):
        for tu, sang, i, k in (("map", "cam", 1, 2), ("cam", "map", 2, 1)):
            for buoc in (2, 3):
                self.cam()
                self.bam("POSE", tu)
                if buoc == 3:
                    if tu == "map":
                        self.v("__o(6, 4);")
                    else:
                        self.cam(CAM)
                        self.v("__qua(1200);")
                self.assertEqual(self.hai()[i], "chon" if buoc == 2 else "cam", (tu, buoc))
                self.cam()
                self.bam(sang)
                h = self.hai()
                self.assertEqual((h[i], h[k], h[3]), ("trang", "chon", False), (tu, buoc))
                self.assertEqual((self.cap(), self.j("[vttNon, oSang]")), ([None] * 3, [False, None]), (tu, buoc))
                self.assertEqual(self.j("vttChoose"), sang == "map")
                self.bam("POSE")
                self.dong((tu, buoc))
        self.assertEqual(self.gui(), [])


class TestHuy(PoseBase):
    CACH = (("bam POSE", "__click('ctl-pose');"), ("Esc", "document.fire('keydown', { key: 'Escape' });"),
            ("doi the", "setPanel('show', false);"),
            ("doi ban do", "loadMap('khac' + (__lan = (globalThis.__lan || 0) + 1) + '.json').catch(function () {});"),
            ("nhan ban", "mapDaNap = 'a.json'; mapFile = 'b.json'; loadMap('b.json').catch(function () {});"),
            ("ban do dang dung", "CTL_ON.map_dung = { file: 'x' + (__lan = (globalThis.__lan || 0) + 1), name: 'x' }; __song();"),
            ("mat quyen", "quyenLai = function () { return false; }; __song();"),
            ("web khoa", "ctlSetLock(true); ctlRender();"),
            ("xe chay", "__sta.mode = 'RUN'; __song();"), ("mat ESP", "__them = { sta: { mode: 'DONE', age_s: 3 } }; __song();"),
            ("mat may chu", "__gio += 3500; vttRender();"), ("bat MOC", "__click('ctl-pick');"))

    def test_moi_duong_huy_khong_gui(self):
        for ten, js in self.CACH:
            for cach in (None, "map", "cam"):
                for buoc in ((1,) if cach is None else (2, 3)):
                    self.v("__sta.mode = 'DONE'; __them = {}; quyenLai = function () { return true; }; ctlPickSet(false);"
                           " __unlock(); setPanel('ctl', false); __song();")
                    self.cam()
                    if buoc == 3:
                        self.den3(cach)
                    else:
                        self.bam("POSE", *([cach] if cach else []))
                    self.assertEqual((self.hai()[0], self.j("vttBuoc")), (True, buoc), (ten, cach))
                    self.v(js)
                    self.assertEqual((self.j("[$('ctl-pose-hai').hidden, $('ctl-pose-o').hidden, vttNon, vttChoose, oSang]"), self.cap()),
                                     ([True, True, False, False, None], [None] * 3), (ten, cach, buoc))
        self.assertEqual(self.gui(), [])

    def test_vao_che_do_quet_thi_huy(self):
        """Đường thật của trang: qVaoQuet() -> máy chủ nhận -> qRender -> qKhoaUi."""
        self.v("""var __pn = new El("div"), __qs1 = document.querySelector; __pn.dataset.panel = "ctl"; __pn.querySelectorAll = function () { return []; };
            __pn.querySelector = function () { return null; };
            document.querySelector = function (s) { return s === '.panel[data-panel="ctl"]' ? __pn : __qs1.call(document, s); };
            var __f1 = fetch, __quet = false; fetch = function (u, o) { if (u.indexOf("/api/quet") !== 0) return __f1(u, o);
              if (u === "/api/quet/che_do") __quet = JSON.parse(o.body).bat;
              return Promise.resolve({ status: 200, json: function () { return Promise.resolve({ ok: true, pha: "NGHI", che_do_quet: __quet,
                dieu_kien: { ok: false, ly_do: [] }, xe: {}, buoc: [] }); } }); };""")
        self.c.eval(dom._doc("static", "quet.js"))
        for cach, buoc in ((None, 1), ("map", 2), ("map", 3), ("cam", 2), ("cam", 3)):
            self.v("qTT = null; __quet = false;")
            self.cam()
            if buoc == 3:
                self.den3(cach)
            else:
                self.bam("POSE", *([cach] if cach else []))
            self.assertEqual((self.hai()[0], self.j("vttBuoc")), (True, buoc), (cach, buoc))
            self.v("qVaoQuet();")
            self.assertTrue(self.j("qCheDo()"))
            self.dong((cach, buoc))
        self.assertEqual(self.gui(), [])

    def test_dong_ngan_keo_khong_phai_huy(self):
        self.den3("map")
        self.v("setPanel('', false);")
        self.assertEqual(self.hai()[1], "cam")
        self.v("document.fire('keydown', { key: 'Escape' });")
        self.dong()

    def test_sai_quyen_nut_mo_kem_ly_do(self):
        for js, chu in (("quyenLai = function () { return false; };", "chưa có quyền"), ("CTL_ON.duoc_phep = false;", "chỉ được xem")):
            self.v(js + " __song();")
            self.bam("POSE", "map", "cam", "do")
            self.assertEqual((self.nut(), self.hai()[0]), ("mo", False))
            self.assertIn(chu, self.chu())
            self.v("quyenLai = function () { return true; }; CTL_ON.duoc_phep = true;")
        self.assertEqual(self.gui(), [])


class TestCamHetHan(PoseBase):
    def test_qua_10_s(self):
        self.den3("cam")
        self.v("__qua(9200);")
        self.assertEqual(self.hai()[2], "cam")
        self.v("__qua(400);")
        self.assertEqual((self.hai(), self.cap(), self.j("vttNon")), ((True, "trang", "chon", False), [None] * 3, False))
        self.assertEqual(self.chu(), "Pose đã quá 10 s. Bấm Từ cam để lấy lại")
        self.v("__qua(3000);")
        self.assertEqual(self.cap(), [None] * 3)                     # không tự lấy lại
        self.bam("cam")
        self.assertEqual((self.hai()[2], self.cap()[0], self.gui()), ("cam", 1009, []))

    def test_khung_live_ngung_van_khong_gui_pose_cu(self):
        self.den3("cam")
        self.v("__gio += 10500; ctlLiveT = __gio;")
        self.bam("cam")
        self.assertEqual((self.gui(), self.hai()[2]), ([], "chon"))

    def test_xe_da_di_chuyen(self):
        for doi in ("__odo.x_mm += 25;", "__odo.th_mrad += 40;", "__odo.v_mm_s = 40;", "__odo.w_mrad_s = -60;"):
            self.v("__odo.v_mm_s = __odo.w_mrad_s = 0; __gio += 60000; __song();")
            self.den3("cam")
            self.assertEqual(self.hai()[2], "cam", doi)
            self.v(doi + " __song();")
            self.assertEqual((self.hai()[2], self.chu()), ("chon", "Xe đã di chuyển. Bấm Từ cam để lấy lại"), doi)
            self.bam("POSE")
        self.assertEqual(self.gui(), [])

    def test_agv_loc_sua_pose_khong_phai_xe_di(self):
        self.den3("cam")
        self.v("__odo.x_mm += 300; __them = { fixes: [{ kind: 'SET', age_s: 0 }] }; __song();")
        self.assertEqual(self.hai()[2], "cam")
        self.v("__them = { fixes: [{ kind: 'SET', age_s: 0.2 }] }; __gio += 200; __odo.x_mm += 25; __song();")
        self.assertEqual(self.hai()[2], "chon")                      # lần sửa đó đã tính rồi

    def test_pose_chup_truoc_luc_xe_dung_thi_bo(self):
        self.v("__odo.v_mm_s = 100; __song(); __odo.v_mm_s = 0; __gio += 1000; __song();")
        self.cam("{ x_mm: 1, y_mm: 2, yaw_deg: 3, tuoi_s: 3 }")
        self.bam("POSE", "cam")
        self.assertEqual((self.hai()[2], self.chu()), ("chon", "Chưa lấy được: xe vừa di chuyển, chờ ảnh mới"))
        self.cam(CAM)
        self.v("__qua(1200);")
        self.assertEqual(self.hai()[2], "cam")


class TestLoi(PoseBase):
    def test_nak_va_het_gio_giu_nut_cam(self):
        for cach, i in (("map", 1), ("cam", 2)):
            for tl, chu in (("{ ok: false, ma_loi: 'STATE', info: 'xe đang RUN' }", "xe đang RUN"),
                            ("{ ok: false, ma_loi: 'TIMEOUT', info: 'khong thay' }", "KHÔNG RÕ ESP đã nhận chưa"),
                            ("{ ok: false, ma_loi: 'KHONG_CO_QUYEN' }", "không giữ quyền")):
                self.den3(cach)
                self.v("__posts.length = 0; __reply = %s;" % tl)
                self.bam(cach)
                self.assertEqual((self.hai()[i], self.hai()[3]), ("cam", True), (cach, tl))
                self.assertIn(chu, self.chu())
                self.bam(cach)                                       # bấm dồn ngay sau lỗi: chưa gửi lại
                self.v("__qua(3000);")
                self.assertIn(chu, self.chu())
                self.assertEqual(len(self.gui()), 1)                 # không tự gửi lại
                self.v("__reply = { ok: true };")
                self.bam(cach)
                self.assertEqual(len(self.gui()), 2)
                self.dong()

    def test_huy_trong_luc_cho_van_bao_ket_qua(self):
        for tl, chu in (("{ ok: true }", "Xe đã nhận pose"), ("{ ok: false, ma_loi: 'TIMEOUT' }", "Lỗi đặt pose")):
            self.v("__treo = null;")
            self.den3("map")
            self.v("__treo = 1;")
            self.bam("map")
            self.v("document.fire('keydown', { key: 'Escape' });")
            self.dong()
            self.v("__treo(%s);" % tl)
            self.assertIn(chu, self.chu())
            self.dong()


class TestMau(PoseBase):
    """Màu theo đúng khung mà máy chủ gửi: LiveState thật -> JSON -> trang."""
    def setUp(self):
        super().setUp()
        self.t = 100.0
        self.st = live_state.LiveState(clock=lambda: self.t)

    def khung(self, *ds):
        for k in ds:
            self.st.apply(k)

    def mau(self, tien_do=None, lo_trinh=None, trang_moi=False):
        if trang_moi:
            PoseBase.setUp(self)
        self.v("CTL_ON.can_pose = %s; CTL_ON.can_pose_vi = %s; CTL_ON.tien_do = %s; CTL_ON.lo_trinh = %s; ctlOnLive(Object.assign(%s, { ctl: CTL_ON }));" % (
            json.dumps(self.st.can_pose()), json.dumps(self.st.can_pose_vi()), json.dumps(tien_do), json.dumps(lo_trinh), json.dumps(self.st.snapshot())))
        return self.nut()

    STA = staticmethod(lambda m, loc=2: {"kind": "STA", "mode": m, "loc": loc})

    def test_xanh_giu_khi_f5_va_khi_xong_chang(self):
        self.khung(self.STA("IDLE", 1))
        self.assertEqual(self.mau(), "xanh")
        self.assertEqual(self.mau(trang_moi=True), "xanh")
        self.khung(self.STA("RUN"))
        self.assertEqual((self.mau(), self.chu()), ("mo", "Khoá: xe đang chạy"))
        self.khung({"kind": "EVT", "code": "PATH_DONE", "x_mm": 1, "y_mm": 2}, self.STA("DONE"))
        self.assertEqual(self.mau(), "xanh")
        self.assertEqual(self.mau(trang_moi=True), "xanh")

    def test_esp_khoi_dong_lai_thi_trang_toi_khi_co_pose(self):
        self.khung(self.STA("DONE"), {"kind": "BOOT", "fw": "1.8.2"}, self.STA("IDLE", 0))
        for f5 in (False, True):
            self.assertEqual((self.mau(trang_moi=f5), self.chu()), ("trang", "Cần đặt pose: ESP vừa khởi động lại"))
        self.den3("map")                                             # trắng vẫn bấm được
        self.bam("map")
        self.assertEqual((len(self.gui()), self.nut()), (1, "xanh"))
        self.khung(self.STA("IDLE", 1))
        self.assertEqual(self.mau(), "xanh")

    def test_bump_limit_nofix_trang_ly_do_khac_xanh(self):
        for why, mau in (("BUMP", "trang"), ("LIMIT", "trang"), ("NOFIX", "trang"), ("STALL_L", "trang"), ("STALL_R", "trang"),
                         ("TOF", "xanh"), ("USER", "xanh"), ("TIMEOUT", "xanh")):
            self.khung(self.STA("RUN"), {"kind": "EVT", "code": "PAUSE", "why": why}, self.STA("PAUSE"))
            self.assertEqual(self.mau(), mau, why)
            self.st.pose_xac_nhan()
            self.assertEqual(self.mau(), "xanh", why)

    def test_ket_banh_trang_khoa_chay_moc_toi_khi_co_pose_moi(self):
        lt = {"id": 1, "chay": True, "tam_dung": True, "ngay": False, "diem": [{"i": 6, "j": 4}, {"i": 3, "j": 2}], "da_toi": 0, "ly_do": "",
              "xong": False, "vong": 1, "so_vong": 1, "nghi": False, "su_kien": [], "log": []}
        for why in ("STALL_L", "STALL_R"):
            for cach in ("dat tay", "tag"):
                self.khung(self.STA("RUN"), {"kind": "EVT", "code": "PAUSE", "why": why}, self.STA("PAUSE"))
                for f5 in (False, True):
                    self.assertEqual((self.mau(lo_trinh=lt, trang_moi=f5), self.chu()),
                                     ("trang", "Cần đặt pose: kẹt bánh, odometry có thể lệch"), (why, cach))
                    self.assertEqual(self.j("ctlTiepWhy()"), "Khoá: cần POSE trước")
                if cach == "tag":
                    self.khung({"kind": "EVT", "code": "POSE_FIX", "fix_kind": "HOLD"})       # không được áp: vẫn đòi
                    self.assertEqual(self.mau(lo_trinh=lt), "trang")
                    self.khung({"kind": "EVT", "code": "POSE_FIX", "fix_kind": "BLEND"})
                else:
                    self.st.pose_xac_nhan()
                self.assertEqual((self.mau(lo_trinh=lt), self.chu()), ("xanh", "Xe đang có pose"), (why, cach))
                self.assertEqual(self.j("ctlTiepWhy()"), "")

    def test_lo_trinh_dung_giua_chung_trang(self):
        self.khung(self.STA("IDLE"))
        td = {"k": 1, "con": 1, "tong": 2, "pose_ok": False}
        self.assertEqual((self.mau(tien_do=td), self.chu()), ("trang", "Cần đặt pose: lộ trình đã dừng giữa chừng"))
        self.assertEqual(self.mau(tien_do=dict(td, pose_ok=True)), "xanh")

    def test_mat_lien_ket_esp_thi_mo(self):
        self.khung(self.STA("DONE"))
        self.t += 3
        self.assertEqual((self.mau(), self.chu()), ("mo", "Khoá: mất liên kết ESP"))

    def test_mau_khong_theo_thao_tac(self):
        for can, mau in (("false", "xanh"), ("true", "trang")):
            self.v("CTL_ON.can_pose = %s; __song();" % can)
            for nut in ("POSE", "map", "cam", "POSE"):
                self.bam(nut)
                self.assertEqual(self.nut(), mau, nut)


class TestLuotDoCuoi(PoseBase):
    def test_o_khoi_vi_tri_thuc_te(self):
        cot, vtt = dom.HTML.index('class="ctl-cot"'), dom.HTML.index('id="vtt"')
        self.assertLess(cot, vtt)
        self.assertLess(vtt, dom.HTML.index('id="ctl-pose-do"'))
        for cu in ("ctl-pose-co", "ctl-pose-khong", "ctl-pose-xn"):
            self.assertNotIn('id="%s"' % cu, dom.HTML)
        self.assertIn('id="ctl-yes"', dom.HTML)                      # lệnh khác giữ hộp xác nhận

    def test_dien_o_roi_bam_lai_moi_gui(self):
        self.assertEqual(self.nut("pose-do"), "mo")                  # chưa có lượt đo
        self.v("__vt.do_cuoi = { x_mm: -135, y_mm: -375, th_deg: 90, gio: '10:30:15', tep: 'vi_tri_thuc.csv' }; __qua(3400);")
        self.assertEqual(self.nut("pose-do"), "trang")
        self.bam("do")
        self.assertEqual((self.nut("pose-do"), self.cap(), self.j("vttNon")), ("cam", [-135, -375, 90], True))
        self.assertIn("10:30:15", self.j("$('ctl-pose-do-chu').textContent"))
        self.bam("do")                                               # bấm đúp
        self.assertEqual(self.gui(), [])
        self.v("__qua(600);")
        self.bam("map")                                              # đổi cách: bỏ số của lượt đo
        self.assertEqual((self.nut("pose-do"), self.cap()), ("trang", [None] * 3))
        self.bam("do")
        self.v("__qua(600);")
        self.bam("do")
        self.assertEqual(self.gui(), [{"x_mm": -135, "y_mm": -375, "th_deg": 90, "nguon": "đo thước"}])
        self.dong()


if __name__ == "__main__":
    unittest.main()
