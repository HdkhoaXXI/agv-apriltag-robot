# -*- coding: utf-8 -*-
"""bang_dinh.js trong V8 (DOM giả): bảng nhập số tường / diện tích chạy. Không máy chủ, không phần cứng."""
import json
import unittest

import test_js_dom as dom

TUONG = [[-1522, -1577], [1355, -1577], [1355, 1805], [-1522, 1805]]
KHUNG = [[-1510, -1000], [1355, -1000], [1355, 1200], [-1510, 1200]]


def la_ma(n):
    chuc = ["", "X", "XX", "XXX", "XL", "L", "LX"]
    don = ["", "I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX"]
    return chuc[n // 10] + don[n % 10]


@unittest.skipIf(dom.MiniRacer is None, "khong co py_mini_racer (pip install mini-racer) – JS CHUA KIEM")
class TestBangDinh(unittest.TestCase):
    def setUp(self):
        self.c = dom.TestTrangTrongV8.ctx(dom.TestTrangTrongV8())
        self.c.eval(dom.CHUOT_GIA)
        self.c.eval("__boot(); mapData = JSON.parse(JSON.stringify(__MAP)); mapData.readonly = false;"
                    " mapFile = 'a.json'; tkDung = null; tkNap(); fitView(); tkSua();")

    def j(self, expr):
        return json.loads(self.c.eval("JSON.stringify(%s)" % expr))

    def ap(self, loai, cot, k, v):
        return self.j("tkbApDung(%s, %s, %d, %s)" % (json.dumps(loai), json.dumps(cot), k, json.dumps(v)))

    def hinh(self):
        return self.j("[tkNhap.tuong, tkNhap.khung]")

    def test_so_la_ma_1_60_va_ten_canh(self):
        self.assertEqual(self.j("Array.from({length: 60}, (_, k) => tkbLaMa(k + 1))"),
                         [la_ma(n) for n in range(1, 61)])
        self.assertEqual(self.j("[tkbTenCanh(0, 4), tkbTenCanh(3, 4)]"), ["I–II", "IV–I"])

    def test_do_dai_canh_tuong_chi_doi_dinh_cuoi(self):
        self.assertTrue(self.ap("tuong", "dai", 0, "3000"))
        self.assertEqual(self.j("tkNhap.tuong"), [TUONG[0], [1478, -1577], TUONG[2], TUONG[3]])
        self.assertEqual(self.j("tkbHang.find(h => h.kieu === 'canh' && h.k === 0).o[0].value"), "3000")

    def test_goc_trong_xoay_canh_di_ra(self):
        self.assertEqual(self.j("[0,1,2,3].map(k => tkbGoc(tkNhap.tuong, k))"), [90, 90, 90, 90])
        self.assertEqual(self.j("tkbGoc(tkNhap.tuong.slice().reverse(), 0)"), 90)        # chiều kim đồng hồ
        self.assertTrue(self.ap("tuong", "goc", 1, "100"))
        t = self.j("tkNhap.tuong")
        self.assertEqual([t[0], t[1], t[3]], [TUONG[0], TUONG[1], TUONG[3]])
        self.assertEqual(t[2], [1942, 1754])
        self.assertAlmostEqual(self.j("tkbGoc(tkNhap.tuong, 1)"), 100, delta=0.05)
        self.assertEqual(self.j("tkbDai(tkNhap.tuong[1], tkNhap.tuong[2]).toFixed(0)"), "3382")

    def test_doi_canh_dien_tich_chay(self):
        self.assertTrue(self.ap("khung", "doi", 1, "-250"))
        self.assertEqual(self.j("tkNhap.khung"), [KHUNG[0], [1105, -1000], [1105, 1200], KHUNG[3]])
        self.assertTrue(self.ap("khung", "doi", 1, "250"))
        self.assertEqual(self.j("tkNhap.khung"), KHUNG)
        self.assertTrue(self.ap("khung", "doi", 2, "240"))                               # không bội 250
        self.assertEqual(self.j("tkNhap.khung[2]"), [1355, 1450])
        self.assertEqual(self.j("[tkbLoi.mau, tkbLoi.chu]"), ["canh", "Đã làm tròn về 250"])

    def test_so_lech_luoi_bi_lam_tron_va_mep_firmware_giu_nguyen(self):
        self.assertTrue(self.ap("khung", "x", 1, "1000"))
        self.assertEqual(self.j("[tkNhap.khung[1], tkNhap.khung[2]]"), [[990, -1000], [990, 1200]])
        self.assertEqual(self.j("[tkbLoi.mau, tkbLoi.chu, tkbLoi.k]"), ["canh", "Đã làm tròn về 990", 1])
        self.assertTrue(self.ap("khung", "x", 1, "1355"))
        self.assertEqual(self.j("tkNhap.khung"), KHUNG)
        self.assertIsNone(self.j("tkbLoi"))

    def test_vi_pham_bi_tu_choi_va_bao_tai_hang(self):
        truoc = self.hinh()
        for loai, cot, k, v, chu in [("tuong", "x", 1, "-3000", "tự cắt"),
                                     ("khung", "doi", 1, "250", "không lọt trong tường"),
                                     ("tuong", "y", 0, "-900", "không lọt trong tường"),
                                     ("tuong", "x", 0, "12.5", "số nguyên"),
                                     ("tuong", "goc", 0, "0", "0–360"),
                                     ("tuong", "dai", 0, "-5", "lớn hơn 0")]:
            self.assertFalse(self.ap(loai, cot, k, v), (loai, cot, v))
            self.assertIn(chu, self.j("tkbLoi.chu"), (loai, cot, v))
        self.assertEqual(self.hinh(), truoc)
        self.assertEqual(self.j("tkLs.length"), 0)

    def test_hinh_dang_do_van_sua_duoc_bang_so(self):
        self.c.eval("tkNhap.khung = [[-1510, -1000], [1605, -1000], [1605, 1200], [-1510, 1200]]; tkTinh();")
        self.assertIn("không lọt trong tường", self.j("tkNhap.ksai"))
        self.assertTrue(self.ap("khung", "doi", 1, "-500"))
        self.assertEqual(self.j("tkNhap.ksai"), "")

    def test_o_nhap_change_hoan_tac_va_dong_do(self):
        self.c.eval("var o = tkbHang[1].o[0]; o.value = '-3000'; o.fire('change', {});")
        self.assertEqual(self.j("[o.value, tkbHang[1].nhacTr.hidden, tkbHang[1].nhac.className]"),
                         ["1355", False, "err"])
        self.c.eval("o.value = '1400'; o.fire('change', {});")
        self.assertEqual(self.j("[tkNhap.tuong[1][0], tkbHang[1].nhacTr.hidden, o.value]"), [1400, True, "1400"])
        self.assertEqual(self.j("tkNhapDoc().tuong[1][0]"), 1400)                        # tự lưu nháp
        self.c.eval("o.fire('keydown', { ctrlKey: true, key: 'z', preventDefault: function () {} });")
        self.assertEqual(self.j("[tkNhap.tuong, o.value]"), [TUONG, "1355"])
        self.c.eval("document.getElementById('tkb-toi').fire('click', {});")
        self.assertEqual(self.j("tkNhap.tuong[1][0]"), 1400)
        self.c.eval("document.getElementById('tkb-lui').fire('click', {});")
        self.assertEqual(self.j("tkNhap.tuong"), TUONG)

    def test_hoan_tac_chung_voi_keo_chuot_buoc_50(self):
        self.c.eval("__keo([1355, 1805], [1622, 1888]);")
        self.assertEqual(self.j("tkNhap.tuong[2]"), [1600, 1900])
        self.assertTrue(self.ap("tuong", "x", 2, "1700"))
        self.c.eval("tkHoanTac();")
        self.assertEqual(self.j("tkNhap.tuong[2]"), [1600, 1900])
        self.c.eval("tkHoanTac();")
        self.assertEqual(self.j("tkNhap.tuong"), TUONG)

    def test_bam_tren_ban_do_mo_dung_hang(self):
        self.c.eval("__scrolls.length = 0; canvas.fire('mousedown', __ev(1355, 100)); canvas.fire('mouseup',"
                    " __ev(1355, 100));")
        self.assertEqual(self.j("[tkbTab, tkbChon]"), ["khung", {"loai": "khung", "kieu": "canh", "k": 1}])
        self.assertEqual(self.j("[tkbHang.filter(h => h.tr.classList.contains('sang')).length, __scrolls.length]"),
                         [1, 1])
        self.c.eval("canvas.fire('mousedown', __ev(1355, 1805)); canvas.fire('mouseup', __ev(1355, 1805));")
        self.assertEqual(self.j("tkbChon"), {"loai": "tuong", "kieu": "dinh", "k": 2})
        self.c.eval("tkbHang[0].tr.fire('click', {});")
        self.assertEqual(self.j("tkbChon"), {"loai": "tuong", "kieu": "dinh", "k": 0})

    def test_thoat_sua_an_bang(self):
        self.assertFalse(self.j("document.getElementById('tk-bang').hidden"))
        self.c.eval("tkBoNhap();")
        self.assertTrue(self.j("document.getElementById('tk-bang').hidden"))


if __name__ == "__main__":
    unittest.main()
