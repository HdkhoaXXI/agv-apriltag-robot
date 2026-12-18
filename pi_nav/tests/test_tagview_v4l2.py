"""Test tagview: bảng tiêu chuẩn ảnh, luật gợi ý, file cấu hình v4l2 (tên file, thứ tự, so sánh, phát hiện đổi)
và GHI control v4l2 (danh sách cho phép, thứ tự ghi, đọc lại so khớp) – quy tắc mới 2026-11-22.

Mọi test GHI control dùng `set_fn` GIẢ LẬP: không bao giờ chạm camera thật."""
import datetime as dt
import json
import os
import shutil
import sys
import tempfile
import unittest

PI_NAV = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(PI_NAV, "tagview"))
import imgstd                                                 # noqa: E402
import v4l2mon                                                # noqa: E402

GOOD = {"sat": 0.01, "dark": 0.01, "mean": 150.0, "p99": 240.0}


def st(**kw):
    return {**GOOD, **kw}


class TestStandards(unittest.TestCase):
    def status(self, stats=None, contrast=150.0, size=(640, 480), fz=(imgstd.OK, "")):
        rows, passed = imgstd.evaluate(stats or GOOD, contrast, size, fz)
        return {r["key"]: r["status"] for r in rows}, passed

    def test_all_good(self):
        rows, passed = imgstd.evaluate(GOOD, 150.0, (640, 480), (imgstd.OK, ""))
        self.assertTrue(passed)
        self.assertEqual({r["status"] for r in rows if r["counts"]}, {"ok"})
        self.assertEqual({r["key"] for r in rows if r["counts"]}, {"sat", "dark", "p99", "res", "focus_zoom"})

    def test_sat_thresholds(self):
        """Không tag: cháy toàn khung < 5 % mới đạt (luật 2026-11-18 lần 3, bỏ mức 'tạm')."""
        self.assertEqual(self.status(st(sat=0.0499))[0]["sat"], "ok")
        for v in (0.05, 0.07, 0.1001):
            s, passed = self.status(st(sat=v))
            self.assertEqual(s["sat"], "bad", v)
            self.assertFalse(passed, v)

    def test_other_thresholds(self):
        self.assertEqual(self.status(st(dark=0.05))[0]["dark"], "bad")
        self.assertEqual(self.status(st(dark=0.049))[0]["dark"], "ok")
        self.assertEqual(self.status(contrast=100)[0]["contrast"], "ok")
        self.assertEqual(self.status(contrast=99.9)[0]["contrast"], "bad")
        self.assertEqual(self.status(contrast=None)[0]["contrast"], "na")
        self.assertTrue(self.status(contrast=None)[1])           # không tag: tương phản chỉ tham khảo
        for m, want in ((119.9, "bad"), (120, "ok"), (180, "ok"), (180.1, "bad")):
            s, passed = self.status(st(mean=m))
            self.assertEqual(s["mean"], want, m)
            self.assertTrue(passed, m)                           # độ sáng TB chỉ tham khảo
        self.assertEqual(self.status(st(p99=249))[0]["p99"], "ok")
        s, passed = self.status(st(p99=250))
        self.assertEqual(s["p99"], "bad")
        self.assertFalse(passed)                                 # không tag: p99 tính vào kết luận
        self.assertEqual(self.status(size=(640, 360))[0]["res"], "bad")
        self.assertEqual(self.status(size=None)[0]["res"], "na")
        self.assertEqual(self.status(fz=(imgstd.BAD, "x"))[0]["focus_zoom"], "bad")

    def test_focus_zoom_state(self):
        c = {"focus_absolute": {"value": 10}, "gain": {"value": 1}}
        self.assertEqual(imgstd.focus_zoom_state({"gain": {"value": 1}}, None)[0], "ok")
        self.assertEqual(imgstd.focus_zoom_state(c, None)[0], "ok")
        self.assertEqual(imgstd.focus_zoom_state(c, {"focus_absolute": {"value": 10}})[0], "ok")
        s, txt = imgstd.focus_zoom_state(c, {"focus_absolute": {"value": 12}})
        self.assertEqual(s, "bad")
        self.assertIn("12 -> 10", txt)
        self.assertEqual(imgstd.focus_zoom_state(None, None)[0], "na")

    def test_tag_contrast(self):
        d = {"tags": [{"region": {"contrast": 180.0}}, {"region": {"contrast": 90.0}}, {"region": None}],
             "predicted": [{"region": {"contrast": 10.0}}]}
        self.assertEqual(imgstd.tag_contrast(d), (90.0, "tags"))
        self.assertEqual(imgstd.tag_contrast({"tags": [], "predicted": [{"region": {"contrast": 10.0}}]}),
                         (10.0, "predicted"))
        self.assertEqual(imgstd.tag_contrast({"tags": []}), (None, None))


class TestSuggest(unittest.TestCase):
    def sug(self, contrast=150.0, **kw):
        return imgstd.suggest(st(**kw), contrast)

    def test_branches(self):
        self.assertEqual(self.sug(sat=0.11), ["chay trang > 10% -> giam exposure"])
        self.assertEqual(self.sug(sat=0.07), ["chay trang 5-10% -> giam exposure nhe"])
        self.assertEqual(self.sug(dark=0.06, sat=0.01), ["toi den > 5% va chay < 2% -> tang exposure"])
        out = self.sug(dark=0.06, sat=0.03)                    # chay >= 2 %: không gợi ý tăng exposure
        self.assertEqual(len(out), 1)
        self.assertIn("chua dat: tối đen", out[0])               # không tag: tối toàn khung vẫn tính kết luận
        self.assertEqual(self.sug(contrast=80, sat=0.03),
                         ["tuong phan vung tag < 100 va chay < 5% -> tang gain tung nac nho"])
        self.assertEqual(self.sug(contrast=80, sat=0.07),
                         ["chay trang 5-10% -> giam exposure nhe",
                          "tuong phan < 100 va chay >= 5% -> giam exposure truoc, dung tang gain"])
        self.assertEqual(self.sug(p99=252), ["p99 >= 250 -> van con bao hoa, giam exposure"])
        self.assertEqual(self.sug(), ["DAT CHUAN - khong can chinh them"])

    def test_no_rule_but_not_passed(self):
        rows, passed = imgstd.evaluate(GOOD, 150, (640, 360), (imgstd.OK, ""))
        self.assertFalse(passed)
        out = imgstd.suggest(GOOD, 150, rows)
        self.assertEqual(len(out), 1)
        self.assertIn("chua dat", out[0])
        self.assertIn("độ phân giải", out[0])
        rows, passed = imgstd.evaluate(st(mean=100), 150, (640, 480), (imgstd.OK, ""))
        self.assertTrue(passed)                                  # TB thấp chỉ tham khảo
        self.assertEqual(imgstd.suggest(st(mean=100), 150, rows), [imgstd.TXT_OK])

    def test_no_contrast_skips_contrast_rules(self):
        self.assertEqual(self.sug(contrast=None), ["DAT CHUAN - khong can chinh them"])


V4L2_TEXT = """
User Controls

                     brightness 0x00980900 (int)    : min=-128 max=127 step=1 default=0 value=-30
                           gain 0x00980913 (int)    : min=0 max=63 step=1 default=32 value={gain}
        white_balance_automatic 0x0098090c (bool)   : default=1 value=0
      white_balance_temperature 0x0098091a (int)    : min=2800 max=6500 step=1 default=4000 value=4000 flags=inactive
      power_line_frequency 0x00980918 (menu)   : min=0 max=2 default=1 value=1 (50 Hz)

Camera Controls

                  auto_exposure 0x009a0901 (menu)   : min=0 max=3 default=3 value=1 (Manual Mode)
         exposure_time_absolute 0x009a0902 (int)    : min=1 max=5000 step=1 default=313 value={exp}
"""


class TestV4l2(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_parse(self):
        c = v4l2mon.parse_ctrls(V4L2_TEXT.format(gain=1, exp=150))
        self.assertEqual(len(c), 7)
        self.assertEqual(c["brightness"]["value"], -30)
        self.assertEqual(c["exposure_time_absolute"], {"id": "0x009a0902", "type": "int", "min": 1, "max": 5000,
                                                       "step": 1, "default": 313, "value": 150})
        self.assertEqual(c["auto_exposure"]["label"], "Manual Mode")
        self.assertEqual(c["power_line_frequency"]["label"], "50 Hz")
        self.assertEqual(c["white_balance_temperature"]["flags"], "inactive")

    def test_diff(self):
        a = v4l2mon.parse_ctrls(V4L2_TEXT.format(gain=1, exp=150))
        b = v4l2mon.parse_ctrls(V4L2_TEXT.format(gain=4, exp=150))
        self.assertEqual(v4l2mon.diff_controls(a, a), [])
        self.assertEqual(v4l2mon.diff_controls(a, b), [{"name": "gain", "old": 1, "new": 4}])
        c = dict(b)
        del c["brightness"]
        c["focus_absolute"] = {"value": 0}
        self.assertEqual(v4l2mon.diff_controls(a, c), [{"name": "brightness", "old": -30, "new": None},
                                                       {"name": "focus_absolute", "old": None, "new": 0},
                                                       {"name": "gain", "old": 1, "new": 4}])

    def test_name_format_saigon(self):
        utc = dt.datetime(2026, 11, 18, 2, 5, 9, tzinfo=dt.timezone.utc)       # 09:05:09 giờ VN
        self.assertEqual(v4l2mon.snapshot_name(utc), "v4l2_181126_090509.json")
        t = v4l2mon.parse_snapshot_name("v4l2_181126_090509.json")
        self.assertEqual((t.year, t.month, t.day, t.hour, t.minute, t.second), (2026, 11, 18, 9, 5, 9))
        self.assertEqual(t.utcoffset(), dt.timedelta(hours=7))
        for bad in ("v4l2_181126_0905.json", "v4l2_321126_090509.json", "x_181126_090509.json", "../etc/passwd"):
            self.assertIsNone(v4l2mon.parse_snapshot_name(bad), bad)

    def test_sorted_newest_first(self):
        # ddmmyy KHÔNG xếp được theo chữ: 01/12/26 phải mới hơn 30/11/26, 31/12/25 cũ nhất
        names = ["v4l2_301126_235959.json", "v4l2_011226_000001.json", "v4l2_311225_120000.json",
                 "v4l2_011226_000000.json", "khac.json", "v4l2_301126_000000.json"]
        for n in names:
            open(os.path.join(self.dir, n), "w").close()
        self.assertEqual(v4l2mon.list_snapshots(self.dir),
                         ["v4l2_011226_000001.json", "v4l2_011226_000000.json", "v4l2_301126_235959.json",
                          "v4l2_301126_000000.json", "v4l2_311225_120000.json"])

    def test_load_rejects_bad_name(self):
        with self.assertRaises(ValueError):
            v4l2mon.load_snapshot(self.dir, "../x.json")

    def test_monitor_detects_change_without_saving(self):
        """Luật mới 2026-11-22: vòng theo dõi KHÔNG tự lưu file; đổi control chỉ sinh sự kiện banner."""
        state = {"gain": 1, "exp": 150}
        clock = [dt.datetime(2026, 11, 18, 9, 0, 0, tzinfo=v4l2mon.TZ)]
        m = v4l2mon.V4l2Monitor("fake", folder=self.dir, stats_fn=lambda: {"chay": 0.01},
                                read_fn=lambda: V4L2_TEXT.format(**state), now_fn=lambda: clock[0])
        self.assertIsNone(m.step(settle=False))                       # lần đọc đầu: chỉ nhớ, không banner
        self.assertEqual(v4l2mon.list_snapshots(self.dir), [])        # KHÔNG tự lưu
        clock[0] += dt.timedelta(seconds=2)
        self.assertIsNone(m.step(settle=False))                       # không đổi -> không banner
        state["exp"] = 90
        clock[0] += dt.timedelta(seconds=2)
        ev = m.step(settle=False)
        self.assertEqual(ev["text"], ["da doi exposure_time_absolute: 150 -> 90"])
        self.assertNotIn("file", ev)
        self.assertEqual(v4l2mon.list_snapshots(self.dir), [])        # vẫn KHÔNG có file nào
        self.assertEqual(m.controls["exposure_time_absolute"]["value"], 90)
        self.assertIsNone(m.step(settle=False))                       # đổi rồi đứng yên -> hết banner
        state["gain"] = 2
        ev2 = m.step(settle=False)
        self.assertEqual([c["name"] for c in ev2["changes"]], ["gain"])
        self.assertNotEqual(ev2["id"], ev["id"])                      # id khác -> banner mới, nút Đóng vẫn đúng

    def test_user_save_writes_one_file_never_overwrites(self):
        """Nút 'Lưu cấu hình hiện tại': 1 file, TOÀN BỘ control + thống kê ảnh + ghi chú; không ghi đè."""
        clock = [dt.datetime(2026, 11, 18, 9, 0, 0, tzinfo=v4l2mon.TZ)]
        m = v4l2mon.V4l2Monitor("fake", folder=self.dir, stats_fn=lambda: {"chay": 0.01, "dat_chuan": True},
                                read_fn=lambda: V4L2_TEXT.format(gain=1, exp=150), now_fn=lambda: clock[0])
        name, changes = m.save(m.read(), "nguoi dung luu", note="dat chuan anh")
        self.assertEqual(name, "v4l2_181126_090000.json")
        self.assertEqual(changes, [])
        doc = v4l2mon.load_snapshot(self.dir, name)
        self.assertEqual(doc["note"], "dat chuan anh")
        self.assertEqual(doc["reason"], "nguoi dung luu")
        self.assertEqual(doc["stats"], {"chay": 0.01, "dat_chuan": True})
        self.assertEqual(len(doc["controls"]), 7)
        self.assertEqual(doc["controls"]["exposure_time_absolute"]["value"], 150)
        json.dumps(doc)
        # bấm lại trong cùng 1 giây: tên mới, file cũ KHÔNG bị ghi đè
        name2, changes2 = m.save(v4l2mon.parse_ctrls(V4L2_TEXT.format(gain=4, exp=150)), "nguoi dung luu")
        self.assertNotEqual(name2, name)
        self.assertEqual(changes2, [{"name": "gain", "old": 1, "new": 4}])
        self.assertEqual(v4l2mon.load_snapshot(self.dir, name)["controls"]["gain"]["value"], 1)
        self.assertEqual(v4l2mon.list_snapshots(self.dir)[0], name2)
        self.assertEqual(len(v4l2mon.list_snapshots(self.dir)), 2)


class TestV4l2Write(unittest.TestCase):
    """GHI control – chỉ khi người dùng bấm nút. Giả lập hoàn toàn: KHÔNG chạm camera thật."""

    FULL = v4l2mon.parse_ctrls(V4L2_TEXT.format(gain=4, exp=120) + """
                 focus_absolute 0x009a090a (int)    : min=0 max=250 step=5 default=0 value=30
                     zoom_absolute 0x009a090d (int) : min=100 max=400 step=1 default=100 value=200
                   frame_rate 0x009a0920 (int)      : min=1 max=30 step=1 default=30 value=15
""")

    def test_allow_list_only(self):
        plan, skip = v4l2mon.plan_writes(self.FULL)
        names = [q["name"] for q in plan]
        for bad in ("focus_absolute", "zoom_absolute", "frame_rate"):
            self.assertNotIn(bad, names, bad)
            self.assertIn(bad, [q["name"] for q in skip], bad)
        self.assertFalse(v4l2mon.is_writable("focus_absolute"))
        self.assertFalse(v4l2mon.is_writable("zoom_absolute"))
        self.assertFalse(v4l2mon.is_writable("frame_rate"))
        self.assertFalse(v4l2mon.is_writable("khong_co_trong_danh_sach"))
        self.assertTrue(v4l2mon.is_writable("exposure_time_absolute"))
        self.assertEqual({q["reason"] for q in skip if q["name"] == "focus_absolute"},
                         {"ngoai danh sach cho phep"})
        # hàng rào thứ hai: mọi tên trong ALLOW_CTRLS không được khớp DENY_RE
        for n in v4l2mon.ALLOW_CTRLS:
            self.assertIsNone(v4l2mon.DENY_RE.search(n), n)
            self.assertTrue(v4l2mon.is_writable(n), n)

    def test_write_order(self):
        """auto_exposure TRƯỚC exposure_time_absolute; white_balance_automatic TRƯỚC temperature."""
        plan, _ = v4l2mon.plan_writes(self.FULL)
        names = [q["name"] for q in plan]
        self.assertLess(names.index("auto_exposure"), names.index("exposure_time_absolute"))
        self.assertLess(names.index("white_balance_automatic"), names.index("white_balance_temperature"))
        calls = []
        res = v4l2mon.apply_controls("/dev/videoX", plan,
                                     set_fn=lambda d, n, v: (calls.append((d, n, v)), (0, ""))[1])
        self.assertEqual([c[1] for c in calls], names)               # ghi đúng thứ tự plan
        self.assertEqual({c[0] for c in calls}, {"/dev/videoX"})
        self.assertEqual([r["rc"] for r in res], [0] * len(plan))

    def test_readback_compare(self):
        plan, _ = v4l2mon.plan_writes(self.FULL)
        after = dict(self.FULL)
        after["gain"] = dict(after["gain"], value=63)                # camera kẹp lại -> LỆCH
        rows = {r["name"]: r for r in v4l2mon.compare_controls(plan, after)}
        self.assertFalse(rows["gain"]["ok"])
        self.assertEqual((rows["gain"]["want"], rows["gain"]["got"]), (4, 63))
        self.assertTrue(rows["exposure_time_absolute"]["ok"])
        self.assertTrue(all(r["ok"] for n, r in rows.items() if n != "gain"))
        miss = v4l2mon.compare_controls([{"name": "gain", "value": 4}], None)
        self.assertEqual(miss, [{"name": "gain", "want": 4, "got": None, "ok": False}])

    def test_set_fn_error_does_not_stop(self):
        def boom(d, n, v):
            if n == "brightness":
                raise OSError("v4l2-ctl loi")
            return 0, ""
        res = v4l2mon.apply_controls("x", [{"name": "brightness", "value": 1}, {"name": "gain", "value": 2}], boom)
        self.assertEqual(res[0]["rc"], -1)
        self.assertIn("v4l2-ctl loi", res[0]["msg"])
        self.assertEqual(res[1]["rc"], 0)

    def test_only_apply_controls_may_write(self):
        """Lệnh ghi `-c` chỉ nằm trong `_set_ctrl` (do `apply_controls` gọi), không ở chỗ nào khác."""
        src = open(v4l2mon.__file__, encoding="utf-8").read()
        self.assertEqual(src.count('"-c"'), 1)
        self.assertIn('["v4l2-ctl", "-d", device, "-c", f"{name}={value}"]', src)
        self.assertIn('["v4l2-ctl", "-d", self.device, "-L"]', src)
        # vòng theo dõi (step/run) không gọi set
        i = src.index("    def step(self")
        self.assertNotIn("set_fn", src[i:])

    def test_api_apply_needs_confirm_and_uses_sim(self):
        """API /api/v4l2/apply: thiếu confirm -> 409 và KHÔNG ghi gì; có confirm -> ghi qua set_fn giả lập."""
        try:
            import app as tv
        except ImportError as e:
            self.skipTest(str(e))
        tmp = tempfile.mkdtemp()
        cam = v4l2mon.SimCamera()
        calls = []

        def spy(d, n, v):
            calls.append((n, v))
            return cam.set(d, n, v)
        old = tv.S.mon
        tv.S.mon = v4l2mon.V4l2Monitor("sim", folder=tmp, read_fn=cam.read, set_fn=spy,
                                       stats_fn=lambda: {"chay": 0.0})
        try:
            c = tv.app.test_client()
            r = c.post("/api/v4l2/save", json={"note": "goc"})
            self.assertTrue(r.get_json()["ok"])
            f = r.get_json()["file"]
            self.assertEqual(c.post("/api/v4l2/apply", json={"file": f}).status_code, 409)
            self.assertEqual(calls, [])                                   # chưa xác nhận -> không ghi
            pl = c.get("/api/v4l2/plan?file=" + f).get_json()
            self.assertEqual([q["name"] for q in pl["plan"]][0], "auto_exposure")
            j = c.post("/api/v4l2/apply", json={"file": f, "confirm": True}).get_json()
            self.assertTrue(j["ok"])
            self.assertEqual([n for n, _ in calls], [q["name"] for q in j["plan"]])
            self.assertTrue(all(c2["ok"] for c2 in j["compare"]), j["compare"])
            self.assertEqual(c.post("/api/v4l2/apply", json={"file": "../x", "confirm": True}).status_code, 404)
        finally:
            tv.S.mon = old
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
