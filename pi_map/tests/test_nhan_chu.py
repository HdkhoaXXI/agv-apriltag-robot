# -*- coding: utf-8 -*-
"""Cỡ chữ nhãn ô vật cản tự động (`chu_mm`, mm BẢN ĐỒ nên phóng theo zoom).

Trước đây nhãn "Cản T 17:01" vẽ bằng `11px` CỨNG ở TÂM ô – đúng chỗ chỉ số ô (i,j) nên đè nhau, và
chữ không to ra khi phóng bản đồ. Nay:

- cỡ lưu theo TỪNG hình (`chu_mm`), kẹp về [20, 400] khi lưu (`map_store.check_shapes`);
- THIẾU trường (bản đồ cũ, hoặc ô máy chủ vừa tạo) -> dùng mặc định của trang (`shapes.js shapeChuMm`),
  mặc định đó đổi được trong thẻ Hiển thị và trình duyệt nhớ;
- nhãn vẽ MỘT dòng, NGAY TRÊN mép trên của hình -> không đè chỉ số ô nữa.

Phần JS cần `py_mini_racer`; không có thì các test JS **SKIP** (giao diện coi như chưa kiểm).
"""
import json
import os
import re
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import tests                                          # noqa: F401, E402  (rào phần cứng)

import map_store                                      # noqa: E402
import vat_tu_dong                                    # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
PI_MAP = os.path.dirname(HERE)

try:
    from py_mini_racer import MiniRacer
except ImportError:
    MiniRacer = None


def _doc(*p):
    with open(os.path.join(PI_MAP, *p), encoding="utf-8") as fh:
        return fh.read()


def _o(chu=None, pts=None):
    h = {"type": "rect", "points": pts or [[0, 0], [250, 250]], "width_mm": 50,
         "tu_dong": "cản T", "gio": "17:01", "luc": 1.0}
    if chu is not None:
        h["chu_mm"] = chu
    return h


class TestLuuCoChu(unittest.TestCase):
    """`map_store.check_shapes`: giữ, kẹp, và chịu được bản đồ cũ."""

    def test_giu_gia_tri_trong_khoang(self):
        ra = map_store.check_shapes([_o(120)])
        self.assertEqual(ra[0]["chu_mm"], 120)

    def test_kep_tren_va_duoi(self):
        self.assertEqual(map_store.check_shapes([_o(5000)])[0]["chu_mm"], map_store.CHU_MAX_MM)
        self.assertEqual(map_store.check_shapes([_o(1)])[0]["chu_mm"], map_store.CHU_MIN_MM)
        self.assertEqual(map_store.check_shapes([_o(-30)])[0]["chu_mm"], map_store.CHU_MIN_MM)

    def test_dung_bien_thi_khong_doi(self):
        for v in (map_store.CHU_MIN_MM, map_store.CHU_MAX_MM):
            self.assertEqual(map_store.check_shapes([_o(v)])[0]["chu_mm"], v)

    def test_ban_do_cu_thieu_truong_van_mo_duoc(self):
        """Không có `chu_mm` -> hình vẫn hợp lệ và KHÔNG bị điền sẵn (trang tự dùng mặc định)."""
        ra = map_store.check_shapes([_o()])
        self.assertIsNotNone(ra)
        self.assertNotIn("chu_mm", ra[0])

    def test_gia_tri_rac_thi_bo_truong_chu_khong_loai_hinh(self):
        for v in ("to", None, [60], {}, True):
            ra = map_store.check_shapes([_o(v)])
            self.assertIsNotNone(ra, v)
            self.assertNotIn("chu_mm", ra[0], v)

    def test_o_tu_dong_may_chu_tao_khong_co_chu_mm(self):
        """`hinh_moi` cố ý KHÔNG đặt `chu_mm`: mỗi máy vẽ theo cỡ mặc định của mình."""
        h = vat_tu_dong.hinh_moi([], (3, 2), "cản T", "17:01", 1.0)
        self.assertNotIn("chu_mm", h)
        self.assertIsNotNone(map_store.check_shapes([h]))


class TestLuuDocLaiTuDia(unittest.TestCase):
    def setUp(self):
        self._orig = map_store.USER_DIR
        self._tmp = tempfile.mkdtemp()
        map_store.USER_DIR = type(map_store.USER_DIR)(self._tmp)

    def tearDown(self):
        map_store.USER_DIR = self._orig
        shutil.rmtree(self._tmp, ignore_errors=True)

    def test_ghi_roi_doc_lai_giu_co_chu(self):
        map_store.save_obstacles("a.json", map_store.check_shapes([_o(90), _o(9999)]), 1)
        ob = map_store.load_obstacles("a.json")
        self.assertEqual([h.get("chu_mm") for h in ob["hinh"]], [90, map_store.CHU_MAX_MM])

    def test_doc_lai_ban_do_cu_tren_dia(self):
        map_store.save_obstacles("b.json", map_store.check_shapes([_o()]), 1)
        ob = map_store.load_obstacles("b.json")
        self.assertNotIn("chu_mm", ob["hinh"][0])


HTML = _doc("templates", "index.html")


class TestHtml(unittest.TestCase):
    def test_hai_o_nhap_co_mat_va_dung_khoang(self):
        for oid in ("sb-chu", "ob-chu-md"):
            m = re.search(r'<input type="number" id="%s"([^>]*)>' % oid, HTML)
            self.assertIsNotNone(m, oid)
            self.assertIn('min="%d"' % map_store.CHU_MIN_MM, m.group(1), oid)
            self.assertIn('max="%d"' % map_store.CHU_MAX_MM, m.group(1), oid)

    def test_moi_o_co_title_giai_thich(self):
        """Luật 5 của UI_GUIDE: chú thích dài đưa vào `title`, không in thẳng ra trang."""
        for oid in ("sb-chu", "ob-chu-md"):
            m = re.search(r'<label title="([^"]+)">(?:(?!</label>).)*id="%s"' % oid, HTML, re.S)
            self.assertIsNotNone(m, oid)
            self.assertIn("mm", m.group(1), oid)


@unittest.skipIf(MiniRacer is None, "chua co py_mini_racer -> phan JS CHUA DUOC KIEM")
class TestJs(unittest.TestCase):
    """Chạy thật `shapes.js` + phần vẽ nhãn của `map.js` trong V8 (không cần DOM)."""

    def vm(self):
        """`shapes.js` có vài dòng gắn sự kiện ở mức tệp -> cần DOM giả tối thiểu.

        `getElementById` luôn trả `null` ở đây: test này chỉ đo phần TÍNH TOÁN (cỡ chữ, nhãn), còn
        bố cục / sự kiện thật do `test_js_dom.py` và `test_bo_cuc_map.py` lo."""
        c = MiniRacer()
        c.eval("var document = { getElementById: function () { return null; },"
               " addEventListener: function () {}, querySelectorAll: function () { return []; } };"
               " var localStorage = { getItem: function () { return null; }, setItem: function () {} };")
        c.eval(_doc("static", "shapes.js"))
        return c

    def j(self, c, e):
        return json.loads(c.eval("JSON.stringify(%s)" % e))

    def test_mac_dinh_khi_thieu_truong(self):
        c = self.vm()
        self.assertEqual(self.j(c, "shapeChuMm({})"), self.j(c, "OB_CHU_MD_MM"))
        self.assertEqual(self.j(c, "shapeChuMm({chu_mm: null})"), self.j(c, "OB_CHU_MD_MM"))

    def test_doi_mac_dinh_thi_hinh_thieu_truong_doi_theo(self):
        c = self.vm()
        c.eval("OB_CHU_MD_MM = 150;")
        self.assertEqual(self.j(c, "shapeChuMm({})"), 150)
        self.assertEqual(self.j(c, "shapeChuMm({chu_mm: 80})"), 80)   # hình có cỡ riêng: không đổi

    def test_kep_trong_js_giong_may_chu(self):
        c = self.vm()
        lo, hi = self.j(c, "OB_CHU_MIN_MM"), self.j(c, "OB_CHU_MAX_MM")
        self.assertEqual((lo, hi), (map_store.CHU_MIN_MM, map_store.CHU_MAX_MM))
        self.assertEqual(self.j(c, "shapeChuMm({chu_mm: 1e9})"), hi)
        self.assertEqual(self.j(c, "shapeChuMm({chu_mm: 0})"), lo)
        self.assertEqual(self.j(c, "obChuKep('abc')"), None)

    def test_nhan_mot_dong_gom_nguon_va_gio(self):
        c = self.vm()
        self.assertEqual(c.eval("obNhanTuDong({tu_dong: 'cản T', gio: '17:01'})"), "cản T 17:01")

    def test_shapeNorm_khong_dien_chu_mm(self):
        """Phải để trống mới phân biệt được "dùng mặc định" với "đã đặt riêng"."""
        c = self.vm()
        c.eval("var s = shapeNorm({type: 'rect', points: [[0,0],[250,250]]});")
        self.assertNotIn("chu_mm", self.j(c, "s"))

    def test_co_chu_phong_theo_zoom_va_co_san_toi_thieu(self):
        """Công thức trong map.js: `max(OB_CHU_PX_MIN, chu_mm * scale)`."""
        src = _doc("static", "map.js")
        self.assertIn("Math.max(OB_CHU_PX_MIN, shapeChuMm(s) * scale)", src)
        c = self.vm()
        c.eval(re.search(r"^const OB_CHU_PX_MIN = \d+;", src, re.M).group(0).replace("const", "var"))
        c.eval("function px(mm, scale) { return Math.max(OB_CHU_PX_MIN, mm * scale); }")
        self.assertEqual(self.j(c, "px(60, 1)"), 60)        # 1 px / mm
        self.assertEqual(self.j(c, "px(60, 2)"), 120)       # phóng 2 lần -> chữ to gấp đôi
        self.assertEqual(self.j(c, "px(60, 0.001)"), self.j(c, "OB_CHU_PX_MIN"))   # thu hết: sàn

    def test_nhan_ve_tren_mep_tren_khong_de_so_o(self):
        """Chỉ số ô vẽ ở TÂM ô (`cy + sz/2`); nhãn phải vẽ ở mép TRÊN với baseline "bottom"."""
        src = _doc("static", "map.js")
        khoi = re.search(r"if \(s\.tu_dong && s\.points\.length >= 2\) \{(.*?)\n        \}", src, re.S).group(1)
        self.assertIn('Math.max(...ys)', khoi)             # y lớn nhất = mép trên (map +y hướng lên)
        self.assertIn('ctx.textBaseline = "bottom"', khoi)
        self.assertIn("q[1] - OB_CHU_LE_PX", khoi)         # lùi lên khỏi mép, không vào trong ô
        self.assertNotIn("11px", khoi)                     # cỡ px cứng cũ đã bỏ
        self.assertEqual(khoi.count("fillText"), 1)        # một dòng, không phải hai

    def test_thanh_cong_cu_chi_bat_o_co_chu_cho_o_tu_dong(self):
        src = _doc("static", "shapes.js")
        self.assertIn('shapeBarEl("sb-chu").disabled = s.locked || !s.tu_dong;', src)


if __name__ == "__main__":
    unittest.main()
