"""Tạm ngưng dò khi --send mà send() chắc chắn từ chối (18/12/2026): lý do không gửi, máy trạng thái, vòng main().

KHÔNG chạm phần cứng: không dựng PoseSender thật (gọi hàm của lớp trên đối tượng giả có cùng thuộc tính), nguồn ảnh,
bộ dò, bộ gửi và đồng hồ trong main() đều là đối tượng giả."""
import io
import os
import sys
import types
import unittest
from contextlib import redirect_stdout
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import localize                                                 # noqa: E402
from localize import PoseGate, PoseSender, TamNgung             # noqa: E402
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from navconfig import load_config                               # noqa: E402
from cauhinh import CO_DINH                                     # noqa: E402

CFG_SEND = {"max_hz": 2.5, "still_v_mm_s": 50, "still_w_mrad_s": 200}


def gia_sender(odo, sock=object(), still=True, last_send=0.0):
    """Đối tượng có đúng thuộc tính mà ly_do_khong_gui() / send() dùng; odo = (t, v, w) hoặc None."""
    return types.SimpleNamespace(still_check=still, odo=odo, sock=sock, c=CFG_SEND, last_send=last_send,
                                 ly_do_khong_gui=None)


def ly_do(ns, now):
    return PoseSender.ly_do_khong_gui(ns, now)


class TestLyDo(unittest.TestCase):
    def test_khong_odo(self):
        self.assertIn("$ODO", ly_do(gia_sender(None), 10.0))

    def test_odo_cu(self):
        self.assertIn("$ODO", ly_do(gia_sender((8.0, 0, 0)), 10.0))      # 2 s trước > 1 s

    def test_xe_dang_chay(self):
        self.assertEqual(ly_do(gia_sender((9.9, 120, 0)), 10.0), "xe dang chay")
        self.assertEqual(ly_do(gia_sender((9.9, 0, -300)), 10.0), "xe dang chay")

    def test_dung_yen_co_sock(self):
        self.assertEqual(ly_do(gia_sender((9.9, 10, 20)), 10.0), "")

    def test_mat_sock(self):
        self.assertIn("esp.sock", ly_do(gia_sender((9.9, 0, 0), sock=None), 10.0))

    def test_khong_xet_max_hz(self):
        """Vừa gửi xong (last_send = now) vẫn không có lý do: max_hz KHÔNG thuộc điều kiện tạm ngưng."""
        self.assertEqual(ly_do(gia_sender((9.9, 0, 0), last_send=10.0), 10.0), "")

    def test_no_still_check_chi_xet_sock(self):
        self.assertEqual(ly_do(gia_sender(None, still=False), 10.0), "")
        self.assertIn("esp.sock", ly_do(gia_sender(None, still=False, sock=None), 10.0))

    def test_send_giu_nguyen_thong_bao(self):
        """send() vẫn trả đúng các chuỗi cũ."""
        send = lambda ns: PoseSender.send(types.SimpleNamespace(**{**vars(ns), "ly_do_khong_gui":
                                          lambda now, ns=ns: PoseSender.ly_do_khong_gui(ns, now)}),
                                          0, 0, 0, 1.0)
        # send() gọi self.ly_do_khong_gui(now): dùng bản gắn vào đối tượng giả
        import time
        now = time.monotonic()
        self.assertEqual(send(gia_sender(None)),
                         "KHONG GUI (chua co $ODO de biet xe dung yen; --no-still-check de bo qua)")
        self.assertEqual(send(gia_sender((now, 300, 0))), "KHONG GUI (xe dang chay)")
        self.assertEqual(send(gia_sender((now, 0, 0), sock=None)),
                         "KHONG GUI (chua noi duoc esp.sock – agv-link co chay khong?)")


class TestTamNguong(unittest.TestCase):
    def test_chuoi_trang_thai(self):
        t = TamNgung(10)
        self.assertEqual(t.buoc("", 0.0), ("do", "", False))
        v, tb, lai = t.buoc("xe dang chay", 1.0)
        self.assertEqual((v, lai), ("bo", False))
        self.assertTrue(tb.startswith("TAM NGUNG DO: xe dang chay"))
        for now in (1.5, 2.0, 10.9):                                   # đang tạm ngưng: im lặng, bỏ vòng
            self.assertEqual(t.buoc("xe dang chay", now), ("bo", "", False))
        self.assertEqual(t.buoc("xe dang chay", 11.0), ("giu_am", "", False))   # đủ 10 s từ lúc ngưng
        self.assertEqual(t.buoc("xe dang chay", 11.5), ("bo", "", False))
        self.assertEqual(t.buoc("xe dang chay", 21.0), ("giu_am", "", False))
        v, tb, lai = t.buoc("", 22.0)
        self.assertEqual((v, lai), ("do", True))
        self.assertTrue(tb.startswith("DO LAI"))
        self.assertEqual(t.buoc("", 22.5), ("do", "", False))             # không in lại mỗi vòng

    def test_doi_ly_do_khong_in_lai(self):
        t = TamNgung(10)
        self.assertNotEqual(t.buoc("chua co $ODO", 0.0)[1], "")
        self.assertEqual(t.buoc("xe dang chay", 0.5)[1], "")


class TestGateSauDoLai(unittest.TestCase):
    def setUp(self):
        self.f = dict(load_config(CO_DINH).filters)

    def test_khung_dau_sau_do_lai_khong_ngoai_lai_oan(self):
        """Xe chạy 400 mm/s (vmax) trong 3 s tạm ngưng: nhanh hơn mức cổng nới (gate_speed 200 mm/s) nên KHÔNG reset
        thì khung đầu bị NGOAI_LAI; reset (main() gọi khi DO LAI) thì nhận ngay."""
        g = PoseGate(self.f)
        self.assertTrue(g.check((0, 0, 0), 0.0)[0])
        moi = (1.2, 0.0, 0.0)                                           # 1,2 m sau 3 s
        g_khong_reset = PoseGate(self.f)
        g_khong_reset.last = g.last
        self.assertFalse(g_khong_reset.check(moi, 3.0)[0])              # chứng minh nguy cơ có thật
        g.reset()
        self.assertEqual(g.check(moi, 3.0), (True, "OK"))


# ------------------------------------------------------------------------------------------ vòng main() với đồ giả
class DongHo:
    def __init__(self):
        self.t = 100.0

    def monotonic(self):
        return self.t

    def sleep(self, dt):
        self.t += max(dt, 0.0)

    def time(self):
        return self.t


class NguonGia:
    def __init__(self, dong_ho, het):
        self.dh, self.het, self.doc = dong_ho, het, []

    def check(self):
        pass

    def read(self):
        if self.dh.t >= self.het:
            raise StopIteration
        self.doc.append(self.dh.t)
        return object(), "ok"


class DoGia:
    def __init__(self, ds):
        self.ds = ds
        self.K, self.calib_id, self.unknown_ids = None, "gia", set()

    def process_raw(self, img, prior=None):
        self.ds.append(1)
        return {"pose": (0.0, 0.0, 0.0), "conf": 1.0, "tags": [], "n_used": 0, "sig_mm": 1.0, "sig_deg": 0.1,
                "rms": 0.1, "amb": False}


class GuiGia:
    """Thay PoseSender: ly_do_khong_gui() đọc kịch bản theo giờ giả."""
    still_check = True

    def __init__(self, kich_ban, dong_ho):
        self.kb, self.dh, self.gui = kich_ban, dong_ho, 0

    def ly_do_khong_gui(self, now=None):
        return self.kb(self.dh.t)

    def send(self, *a, **k):
        self.gui += 1
        return "GUI gia"

    def close(self):
        pass


class TestVongMain(unittest.TestCase):
    def chay(self, kich_ban, het=140.0, idle=10):
        dh = DongHo()
        nguon = NguonGia(dh, het)
        dos = []
        sender = GuiGia(kich_ban, dh)
        cfg = load_config(CO_DINH)
        cfg.limits["idle_period_s"] = idle
        cfg.limits["fps"] = 2
        cfg.send["still_v_mm_s"] = 50
        gia_time = types.SimpleNamespace(monotonic=dh.monotonic, sleep=dh.sleep, time=dh.time)
        tag_watch = types.SimpleNamespace(poll=lambda: "")
        out = io.StringIO()
        with mock.patch.object(localize, "load_config", return_value=cfg), \
             mock.patch.object(localize, "Localizer", side_effect=lambda c: DoGia(dos)), \
             mock.patch.object(localize, "CamliveSource", side_effect=lambda *a: nguon), \
             mock.patch.object(localize, "PoseSender", side_effect=lambda *a, **k: sender), \
             mock.patch.object(localize, "TagWatch", side_effect=lambda *a, **k: tag_watch), \
             mock.patch.object(localize, "mem_mb", return_value=(100.0, 1000.0)), \
             mock.patch.object(localize, "time", gia_time), \
             mock.patch.object(sys, "argv", ["localize.py", "--send"]), \
             redirect_stdout(out):
            rc = localize.main()
        return rc, nguon, dos, sender, out.getvalue()

    def test_tam_ngung_chi_doc_1_khung_moi_idle_period(self):
        # t = 100..140 s: xe đứng yên 100-110 (dò 2 Hz), chạy 110-130 (tạm ngưng), đứng yên lại từ 130
        kb = lambda t: "xe dang chay" if 110.0 <= t < 130.0 else ""
        rc, nguon, dos, sender, log = self.chay(kb)
        self.assertEqual(rc, 0)
        trong = [t for t in nguon.doc if 110.0 <= t < 130.0]
        # 20 s tạm ngưng, giữ ấm mỗi 10 s -> tối đa 2 khung (không phải 40)
        self.assertLessEqual(len(trong), 2)
        self.assertGreaterEqual(len(trong), 1)
        # khung giữ ấm chỉ đọc, KHÔNG dò: số lần dò = số khung đọc ngoài lúc tạm ngưng
        self.assertEqual(len(dos), len(nguon.doc) - len(trong))
        self.assertEqual(log.count("TAM NGUNG DO"), 1)
        self.assertEqual(log.count("DO LAI"), 1)
        self.assertGreaterEqual(len(dos), 38)                           # 10 s trước + 10 s sau, 2 Hz

    def test_khong_tam_ngung_khi_luon_dung_yen(self):
        rc, nguon, dos, sender, log = self.chay(lambda t: "", het=120.0)
        self.assertEqual(len(dos), len(nguon.doc))
        self.assertNotIn("TAM NGUNG", log)

    def test_mat_link_khong_dang_dung_ca_vong(self):
        rc, nguon, dos, sender, log = self.chay(lambda t: "chua noi duoc esp.sock", het=160.0)
        self.assertEqual(len(dos), 0)
        self.assertLessEqual(len(nguon.doc), 7)                          # 60 s / 10 s (+1)
        self.assertEqual(sender.gui, 0)


if __name__ == "__main__":
    unittest.main()
