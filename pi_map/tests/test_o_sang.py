# -*- coding: utf-8 -*-
"""Ô vừa chọn được tô sáng (static/o_sang.js, 2.8.0): hiện / tắt theo từng điều kiện, ở mọi chế độ "Chọn ô" của thẻ
Điều khiển. Trang chạy trong V8 với máy chủ giả."""
import re
import unittest

import test_ctl_js as cj
import test_js_dom as dom
import test_scan_js as sj
from test_theme import Mirror, khoi_sang, khoi_toi_chon, khoi_toi_media

XEM = r"""
__ctx.fillText = function (t) { __ctx.__ops.push(["text", String(t), String(__ctx.fillStyle)]); };
function __bam(i, j) { var o = CTL_ON.o, p = mmToCanvas(o.x0_mm + (i + .5) * 250, o.y0_mm + (j + .5) * 250);
  chuotXuong({ offsetX: p[0], offsetY: p[1], button: 0, detail: 1 }); }
function __go(id, v) { var e = document.getElementById(id); e.value = v; e.fire("input", {}); }
// [i, j] của ô đang sáng, chỉ khi canvas THẬT SỰ có nhãn của ô đó; null = không sáng
function __sang() { draw();
  var n = __ctx.__ops.filter(function (o) { return o[0] === "text" && /^\(-?\d+, -?\d+\)$/.test(o[1]); });
  var nen = __ctx.__ops.filter(function (o) { return o[0] === "fillRect" && o[1] === TH.oSang; });
  if (!n.length && !nen.length) return null;
  if (n.length !== 1 || nen.length !== 2) return "sai: " + n.length + " nhan, " + nen.length + " nen";
  return n[0][1].match(/-?\d+/g).map(Number); }
"""


@unittest.skipIf(dom.MiniRacer is None, "khong co py_mini_racer")
class TestOSang(cj.CtlBase):
    def setUp(self):
        super().setUp()
        self.c.eval(dom._doc("static", "quet_sua.js"))
        self.c.eval(dom._doc("static", "vitri.js"))
        self.c.eval(dom._doc("static", "lotrinh_ve.js"))
        self.c.eval(XEM)
        self.c.eval("CTL_ON.khung = { x_min_mm: -1510, x_max_mm: 1355, y_min_mm: -1000, y_max_mm: 1200 };"
                    "var __ON = { ctl: CTL_ON, sta: { mode: 'DONE', age_s: 0 } }; __unlock(); ctlOnLive(__ON); setPanel('ctl', false);")

    def v(self, js):
        self.c.eval(js)
        self.c.eval("1")                                             # nhả vi tác vụ

    def sang(self):
        return self.j("__sang()")

    def lenh(self):
        return self.j("__cmds()")

    def chon_pose(self, i=6, j=4):
        self.v("if (vttCach !== 'map') { if (!vttMo) __click('ctl-pose'); __click('ctl-pose-chon'); } __bam(%d, %d);" % (i, j))

    def chon_moc(self, i=6, j=4):
        self.v("__click('ctl-pick'); __bam(%d, %d);" % (i, j))

    # ------------------------------------------------------------------ hiện, không gửi gì
    def test_moi_che_do_chon_xong_thi_sang(self):
        self.assertIsNone(self.sang())
        self.chon_pose()
        self.assertEqual(self.sang(), [6, 4])
        self.chon_moc(3, 2)
        self.assertEqual(self.sang(), [3, 2])
        self.v("ctlPickSet(false);")                                 # thôi thêm mốc: vẫn sáng
        self.assertEqual(self.sang(), [3, 2])
        self.v("ctlGoNow(0);")
        self.assertEqual((self.sang(), self.j("oSang.kieu")), ([3, 2], "goto"))
        self.assertEqual(self.lenh(), [])

    def test_ban_do_chua_co_luoi_van_sang(self):
        self.v("mapData.grid = null;")
        self.chon_pose()
        self.assertEqual(self.sang(), [6, 4])

    def test_chon_o_khac_thi_chuyen(self):
        self.chon_pose()
        self.chon_pose(2, 1)
        self.assertEqual(self.sang(), [2, 1])
        self.chon_moc(3, 2)
        self.v("__bam(4, 2);")
        self.assertEqual(self.sang(), [4, 2])

    def test_moc_khong_nhan_thi_giu_o_cu(self):
        self.chon_moc(3, 2)
        self.v("__bam(0, 0);")                                       # ngoài vùng: không phải lần chọn thành công
        self.assertEqual(self.sang(), [3, 2])

    # ------------------------------------------------------------------ POSE
    def test_sua_tay_x_y_thi_di_theo(self):
        self.chon_pose()
        self.v("__go('ctl-px', '-1000');")
        self.assertEqual(self.sang(), [2, 4])
        self.v("__go('ctl-py', '-900');")
        self.assertEqual(self.sang(), [2, 0])
        self.v("__go('ctl-pth', '90');")
        self.assertEqual(self.sang(), [2, 0])

    def test_xoa_o_nhap_thi_tat(self):
        for sai in ("", "abc", "-"):
            self.chon_pose()
            self.v("__go('ctl-px', '%s');" % sai)
            self.assertIsNone(self.sang(), sai)
            self.v("__go('ctl-px', '120');")                         # gõ lại số: theo ô mới
            self.assertEqual(self.sang(), [6, 4])

    def test_huy_pose_thi_tat(self):
        self.chon_pose()
        self.assertEqual(self.sang(), [6, 4])                        # đang hỏi: còn sáng
        self.v("__click('ctl-pose');")
        self.assertIsNone(self.sang())
        self.assertEqual(self.lenh(), [])

    def test_gui_pose_thi_tat(self):
        self.chon_pose()
        self.v("vttT0 = 0; __click('ctl-pose-chon');")
        self.assertEqual(self.lenh(), ["pose"])
        self.assertIsNone(self.sang())

    # ------------------------------------------------------------------ MỐC, Đi ngay
    def test_goto_huy_va_gui_thi_tat(self):
        for nut, lenh in (("ctl-no", []), ("ctl-yes", ["goto"])):
            self.v("ctlList = [{ i: 3, j: 2 }]; ctlGoNow(0);")
            self.assertEqual(self.sang(), [3, 2])
            self.v("__click('%s');" % nut)
            self.assertIsNone(self.sang(), nut)
            self.assertEqual(self.lenh(), lenh)

    def test_moc_chay_lo_trinh_thi_tat(self):
        self.chon_moc(3, 2)
        self.v("__click('ctl-run');")
        self.assertEqual(self.lenh(), ["route"])
        self.assertIsNone(self.sang())

    def test_moc_bi_xoa_thi_tat(self):
        for js in ("ctlRemove(0);", "__click('ctl-clear');", "ctlAdopt({ diem: [], ver: 99 });"):
            self.v("ctlList = [];")
            self.chon_moc(3, 2)
            self.assertEqual(self.sang(), [3, 2])
            self.v(js)
            self.assertIsNone(self.sang(), js)
            self.v("ctlPickSet(false);")

    # ------------------------------------------------------------------ đổi thẻ, đổi bản đồ
    def test_doi_the_thi_tat_dong_ngan_thi_giu(self):
        for chon in (self.chon_pose, self.chon_moc):
            self.v("ctlList = []; setPanel('ctl', false);")
            chon()
            self.v("ctlPickSet(false); setPanel('', false);")        # điện thoại đóng ngăn để thấy bản đồ
            self.assertEqual(self.sang(), [6, 4])
            self.v("setPanel('ctl', false);")
            self.assertEqual(self.sang(), [6, 4])
            self.v("setPanel('show', false);")
            self.assertIsNone(self.sang())
            self.v("setPanel('ctl', false);")                        # quay lại không tự sáng
            self.assertIsNone(self.sang())

    def test_doi_ban_do_thi_tat_nap_lai_cung_ban_do_thi_giu(self):
        nap = ("var __f0 = fetchJson, __xong = 0; fetchJson = function () { return Promise.resolve(JSON.parse(JSON.stringify(__MAP))); };"
               " loadMap('%s').catch(function () {}).then(function () { __xong = 1; });")
        for ten, muon in (("' + mapFile + '", [6, 4]), ("khac.json", None)):
            self.chon_pose()
            self.c.eval(nap.replace("'%s'", "'" + ten + "'"))
            for _ in range(20):
                self.c.eval("1")
            self.assertEqual(self.j("__xong"), 1)
            self.assertEqual(self.sang(), muon, ten)

    # ------------------------------------------------------------------ chạm
    def test_cham_dien_thoai(self):
        cham = """(function () { var p = mmToCanvas(115, 125), t = [{ clientX: p[0], clientY: p[1] }];
          canvas.fire("touchstart", { touches: t, preventDefault: function () {} }); canvas.fire("touchend", { touches: [] }); })()"""
        for nut in ("ctl-pose-chon", "ctl-pick"):
            self.v("oSangTat(); setPanel('', false); if (!vttMo) __click('ctl-pose'); __click('%s'); %s" % (nut, cham))
            self.assertEqual(self.sang(), [6, 4], nut)


@unittest.skipIf(dom.MiniRacer is None, "khong co py_mini_racer")
class TestOSangDoTag(sj.TestScanJs):
    """Lộ trình dò tag: ô tô sáng gắn với ĐIỂM vừa đặt."""
    def setUp(self):
        super().setUp()
        self.c.eval(dom._doc("static", "ctl.js") + "\n;__boot(); var CTL_ON = { o: { x0_mm: -1510, y0_mm: -1000 } };" + XEM)
        self.c.eval(dom._doc("static", "lotrinh_ve.js"))
        self.mo()

    def chon(self, i, j):
        self.c.eval('__click("#1"); __click("Chọn ô trên bản đồ"); __bam(%d, %d);' % (i, j))

    def sang(self):
        return self.j("__sang()")

    def test_do_tag(self):
        self.assertIsNone(self.sang())
        self.chon(7, 2)
        self.assertEqual(self.sang(), [7, 2])
        self.chon(3, 5)                                              # chọn ô khác
        self.assertEqual(self.sang(), [3, 5])
        self.c.eval("var __e = __byLabel('ô i điểm 1'); __e.value = '4'; __e.fire('change', {});")
        self.assertEqual(self.sang(), [4, 5])                        # sửa tay
        self.c.eval("qEdHienTai.doiCho(1, 1);")
        self.assertEqual(self.sang(), [4, 5])                        # đổi thứ tự: vẫn là điểm đó
        self.c.eval("qEdHienTai.xoa(2);")
        self.assertIsNone(self.sang())

    def test_them_diem_ngoai_luoi_dong_muc_doi_the_scan(self):
        self.c.eval('qEdHienTai.sel = null; __click("Chọn ô trên bản đồ"); __bam(6, 4);')
        self.assertEqual(self.sang(), [6, 4])
        self.chon(-2, 4)                                             # ngoài lưới: không nhận, giữ ô cũ
        self.assertEqual(self.sang(), [6, 4])
        self.c.eval("setPanel('show', false);")
        self.assertIsNone(self.sang())
        self.c.eval("setPanel('ctl', false);")
        for tat in ("qLoDongLai();", "qBatDau();"):
            self.mo()
            self.chon(7, 2)
            self.assertEqual(self.sang(), [7, 2], tat)
            self.c.eval(tat)
            self.assertIsNone(self.sang(), tat)


# không chạy lại các ca của TestScanJs dưới tên lớp con
for _t in [t for t in dir(sj.TestScanJs) if t.startswith("test_")]:
    setattr(TestOSangDoTag, _t, None)


class TestMau(unittest.TestCase):
    def test_tuong_phan_va_khac_mau_khac(self):
        m = Mirror()
        for khoi in (khoi_sang(), khoi_toi_media(), khoi_toi_chon()):
            t = dict(re.findall(r"(--[\w-]+):\s*([^;]+);", khoi))
            o = t["--map-o-sang"]
            self.assertGreaterEqual(m.contrast(m.parse(o), m.parse(t["--bg"])), 4.5)
            self.assertGreaterEqual(m.text_contrast(o), 4.5)
            for k in ("--map-pick", "--warn", "--caution", "--map-goal", "--map-scan", "--ok", "--bad"):
                if k in t:
                    a, b = m.parse(o), m.parse(t[k])
                    self.assertGreater(sum((x - y) ** 2 for x, y in zip(a[:3], b[:3])) ** .5, 90, k)

    def test_chi_ve_khong_gui(self):
        js = dom._doc("static", "o_sang.js")
        for s in ("fetch", "ctlPost", "qApi", "localStorage", "uiRemember"):
            self.assertNotIn(s, js)


if __name__ == "__main__":
    unittest.main()
