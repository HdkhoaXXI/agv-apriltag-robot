# -*- coding: utf-8 -*-
"""1.8.4: tự nạp cấu hình camera (file người dùng lưu mới nhất) khi khởi động / cắm lại.
Camera GIẢ, thư mục tạm – không gọi v4l2-ctl, không chạm camera thật, không đọc ~/agv_link."""
import datetime as dt
import json
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
TV = os.path.join(os.path.dirname(HERE), "tagview")
sys.path.insert(0, TV)
import v4l2mon                          # noqa: E402

GIO = dt.datetime(2026, 12, 4, 9, 30, 5, tzinfo=v4l2mon.TZ)


class Cam:
    """Camera giả vừa mất điện: tự động phơi / WB, gain 0."""

    def __init__(self):
        self.v = {"auto_exposure": 3, "exposure_time_absolute": 313, "gain": 0, "gamma": 100,
                  "white_balance_automatic": 1, "white_balance_temperature": 4000, "focus_absolute": 7,
                  "zoom_absolute": 1}
        self.ghi = []
        self.hong = False                    # True = không đọc được
        self.bo_qua = set()                  # control camera "không nhận"

    def read(self):
        if self.hong:
            raise OSError("camera chua san sang")
        out = {n: {"value": v} for n, v in self.v.items()}
        if self.v["auto_exposure"] == 3:
            out["exposure_time_absolute"]["flags"] = "inactive"
        if self.v["white_balance_automatic"] == 1:
            out["white_balance_temperature"]["flags"] = "inactive"
        return out

    def set(self, device, name, value):
        self.ghi.append((name, value))
        if name not in self.bo_qua:
            self.v[name] = value
        return 0, ""


MONG = {"auto_exposure": 1, "exposure_time_absolute": 99, "gain": 37, "gamma": 130,
        "white_balance_automatic": 0, "white_balance_temperature": 6500}
CAM_KHONG_GHI = {"focus_absolute": 200, "zoom_absolute": 9, "width": 1920, "height": 1080, "frame_rate": 5,
                 "pixelformat": 1}


class Nen(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="v4l2_nap_")
        self.addCleanup(shutil.rmtree, self.dir, True)

    def luu(self, name, time, controls=None, reason="nguoi dung luu", raw=None):
        with open(os.path.join(self.dir, name), "w", encoding="utf-8") as fh:
            if raw is not None:
                fh.write(raw)
                return
            c = MONG if controls is None else controls
            json.dump({"time": time, "reason": reason, "controls": {n: {"value": v} for n, v in c.items()}}, fh)


class TestChonFile(Nen):
    def test_theo_thoi_diem_trong_file_khong_theo_ten(self):
        self.luu("v4l2_031226_184043.json", "2026-12-03T18:40:43+07:00")
        self.luu("v4l2_291126_143745.json", "2026-12-04T07:00:00+07:00")    # tên cũ hơn, giờ trong file mới hơn
        self.assertEqual(v4l2mon.pick_newest_saved(self.dir)[0], "v4l2_291126_143745.json")

    def test_nguoi_dung_luu_tu_pi_map_cung_tinh(self):
        self.luu("v4l2_031226_100000.json", "2026-12-03T10:00:00+07:00")
        self.luu("v4l2_031226_110000.json", "2026-12-03T11:00:00+07:00", reason="nguoi dung luu (pi_map)")
        self.assertEqual(v4l2mon.pick_newest_saved(self.dir)[0], "v4l2_031226_110000.json")

    def test_bo_qua_file_khong_hop_le(self):
        moi = "2027-01-01T00:00:00+07:00"
        self.luu("v4l2_031226_100000.json", "2026-12-03T10:00:00+07:00")
        self.luu("v4l2_041226_000001.json", moi, reason="tu dong")                  # tự sinh
        self.luu("v4l2_041226_000002.json", None)                                   # thiếu giờ
        self.luu("v4l2_041226_000003.json", moi, raw="{hong")                       # JSON hỏng
        self.luu("v4l2_041226_000004.json", moi, controls=CAM_KHONG_GHI)            # không có gì được ghi
        self.luu("v4l2_041226_000005.json", moi, raw="[1, 2]")
        self.luu("v4l2_041226_000006.json.bak", moi)                                # sao lưu
        self.luu(".v4l2_041226_000007.json.tmp", moi)                               # tạm
        self.luu("v4l2_041226_000008 (copy).json", moi)
        self.assertEqual(v4l2mon.pick_newest_saved(self.dir)[0], "v4l2_031226_100000.json")

    def test_khong_co_file(self):
        self.assertEqual(v4l2mon.pick_newest_saved(self.dir), (None, None))


class TestTuNap(Nen):
    def setUp(self):
        super().setUp()
        self.cam, self.log, self.ident, self.khoa = Cam(), [], ("video0", 1), ""
        self.state = os.path.join(self.dir, "trang_thai", "nap.json")
        self.luu("v4l2_031226_184043.json", "2026-12-03T18:40:43+07:00", controls=dict(MONG, **CAM_KHONG_GHI))
        self.a = v4l2mon.AutoLoader("gia", self.cam.read, folder=self.dir, set_fn=self.cam.set,
                                    lock_fn=lambda: self.khoa, state_path=self.state,
                                    ident_fn=lambda d: self.ident, log=self.log.append, now_fn=lambda: GIO)

    def test_ghi_dung_thu_tu_doc_lai_mot_lan(self):
        self.assertTrue(self.a.poll())
        self.assertEqual({n: self.cam.v[n] for n in MONG}, MONG)
        thu_tu = [n for n, _ in self.cam.ghi]
        self.assertLess(thu_tu.index("auto_exposure"), thu_tu.index("exposure_time_absolute"))
        self.assertLess(thu_tu.index("white_balance_automatic"), thu_tu.index("white_balance_temperature"))
        self.assertIn("khop 6/6", "\n".join(self.log))
        self.assertIn("v4l2_031226_184043.json", "\n".join(self.log))
        self.assertEqual(v4l2mon.nap_line(self.state),
                         "Đã nạp lúc khởi động: v4l2_031226_184043.json, 09:30:05 04/12")
        self.assertFalse(self.a.poll())
        self.assertEqual(len(self.cam.ghi), 6)

    def test_danh_sach_cam(self):
        self.a.poll()
        self.assertEqual({n for n, _ in self.cam.ghi}, set(MONG))
        self.assertEqual((self.cam.v["focus_absolute"], self.cam.v["zoom_absolute"]), (7, 1))

    def test_control_khong_khop_duoc_ghi_log(self):
        self.cam.bo_qua = {"gain"}
        self.assertTrue(self.a.poll())
        self.assertIn("KHONG KHOP gain: muon 37, doc 0", "\n".join(self.log))
        self.assertIn("LỆCH: gain", v4l2mon.nap_line(self.state))

    def test_cam_lai(self):
        self.a.poll()
        self.ident = None
        self.assertFalse(self.a.poll())
        self.cam.__init__()
        self.ident = ("video0", 2)
        self.assertTrue(self.a.poll())
        self.assertEqual(self.cam.v["gain"], 37)
        self.assertIn("(cắm lại camera)", v4l2mon.nap_line(self.state))

    def test_cam_lai_nhanh_hon_mot_vong(self):
        self.a.poll()
        self.ident = ("video0", 2)
        self.assertTrue(self.a.poll())
        self.assertIn("(cắm lại camera)", v4l2mon.nap_line(self.state))

    def test_khoa_va_camera_chua_san_sang_thi_thu_lai(self):
        self.khoa = "đang chạy lộ trình"
        self.assertFalse(self.a.poll())
        self.assertFalse(self.a.poll())
        self.khoa, self.cam.hong = "", True
        self.assertFalse(self.a.poll())
        self.assertEqual((self.cam.ghi, v4l2mon.nap_line(self.state)), ([], ""))
        self.assertEqual(len(self.log), 2)                      # mỗi lý do ghi một lần
        self.cam.hong = False
        self.assertTrue(self.a.poll())

    def test_khong_co_file_hop_le(self):
        os.remove(os.path.join(self.dir, "v4l2_031226_184043.json"))
        self.assertFalse(self.a.poll())
        self.assertEqual(self.cam.ghi, [])
        self.assertIn("không có file hợp lệ", v4l2mon.nap_line(self.state))

    def test_dong_cua_lan_bat_may_truoc_khong_hien(self):
        self.a.poll()
        with open(self.state, encoding="utf-8") as fh:
            d = json.load(fh)
        d["boot_id"] = "lan-truoc"
        with open(self.state, "w", encoding="utf-8") as fh:
            json.dump(d, fh)
        self.assertEqual(v4l2mon.nap_line(self.state), "")
        self.assertEqual(v4l2mon.nap_line(None), "")

    def test_vong_theo_doi_nap_truoc_va_khong_bao_banner(self):
        def text():
            return "".join(f"{n} 0x00980900 (int) : value={c['value']}\n" for n, c in self.cam.read().items())
        mon = v4l2mon.V4l2Monitor("gia", folder=self.dir, read_fn=text, set_fn=self.cam.set)
        self.assertIsNone(mon.auto)                             # mặc định KHÔNG tự ghi (test / --sim)
        mon.step(settle=False)
        self.assertEqual(self.cam.ghi, [])
        mon.auto = self.a
        self.assertIsNone(mon.step(settle=False))
        self.assertEqual(mon.controls["gain"]["value"], 37)


class TestNhanDangThietBi(Nen):
    def test_nut_moi_la_khac(self):
        p = os.path.join(self.dir, "video_gia")
        self.assertIsNone(v4l2mon.device_identity(p))
        open(p, "w").close()
        a = v4l2mon.device_identity(p)
        os.rename(p, p + ".cu")                                 # giữ inode cũ để inode mới chắc chắn khác
        open(p, "w").close()
        self.assertNotEqual(a, v4l2mon.device_identity(p))


if __name__ == "__main__":
    unittest.main()
