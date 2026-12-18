# -*- coding: utf-8 -*-
"""Pi 2.2.5: histogram thay np.percentile (sai lệch ≤ 1 mức xám, thực tế 0) + nhịp dò tag tách khỏi nhịp vẽ."""
import glob
import os
import sys
import unittest

import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tagview"))
sys.path.insert(0, os.path.join(HERE, ".."))
import tagdiag  # noqa: E402
import app as tv  # noqa: E402


def _cu(g):
    n = float(g.size)
    return {"sat": np.count_nonzero(g >= tagdiag.SAT_LEVEL) / n, "dark": np.count_nonzero(g <= tagdiag.DARK_LEVEL) / n,
            "mean": float(g.mean()), "p50": float(np.percentile(g, 50)), "p99": float(np.percentile(g, 99))}


def _anh():
    rng = np.random.default_rng(7)
    out = [rng.integers(0, 256, (480, 640), dtype=np.uint8), np.full((480, 640), 255, np.uint8),
           np.zeros((480, 640), np.uint8), (rng.random((480, 640)) ** 4 * 255).astype(np.uint8),
           np.full((3, 3), 9, np.uint8)]
    root = os.path.join(HERE, "..", "..", "data")
    for f in sorted(glob.glob(os.path.join(root, "**", "*.jpg"), recursive=True))[:5]:
        g = cv2.imread(f, 0)
        if g is not None:
            out.append(g)
    return out


class TestHistogram(unittest.TestCase):
    def test_exposure_khop_np_percentile(self):
        for g in _anh():
            a, b = tagdiag.exposure_stats(g), _cu(g)
            for k in b:
                self.assertLessEqual(abs(a[k] - b[k]), 1e-9, k)

    def test_region_khop_np_percentile(self):
        for g in _anh():
            h, w = g.shape
            uv = np.array([[w * .2, h * .2], [w * .7, h * .2], [w * .7, h * .6], [w * .2, h * .6]])
            r = tagdiag.region_stats(g, uv)
            if r is None:
                continue
            x0, y0, x1, y1 = r["box"]
            roi = g[y0:y1, x0:x1]
            self.assertLessEqual(abs(r["lo"] - np.percentile(roi, 5)), 1.0)
            self.assertLessEqual(abs(r["hi"] - np.percentile(roi, 95)), 1.0)
            self.assertLessEqual(abs(r["p99"] - np.percentile(roi, 99)), 1.0)

    def test_anh_khong_phai_uint8_dung_duong_cu(self):
        g = np.random.default_rng(1).random((20, 20)).astype(np.float32) * 255
        self.assertAlmostEqual(tagdiag.exposure_stats(g)["p50"], float(np.percentile(g, 50)))


class TestNhipDo(unittest.TestCase):
    def test_pacer_2hz_voi_khung_5fps(self):
        p = tv.DetectPacer(2.0)
        ts = [1000 + 0.2 * i for i in range(50)]            # 10 s, khung 5 fps
        n = sum(1 for t in ts if p.due(t))
        self.assertTrue(18 <= n <= 21, n)                    # ≈ 2 Hz: 10 s -> 18–21 lần

    def test_pacer_hz_ca_hon_khung_thi_moi_khung_deu_do(self):
        p = tv.DetectPacer(10.0)
        self.assertTrue(all(p.due(1000 + 0.2 * i) for i in range(10)))

    def test_pacer_lo_nhip_khong_don_cuc(self):
        p = tv.DetectPacer(2.0)
        self.assertTrue(p.due(1000))
        self.assertTrue(p.due(1100))                         # trễ 100 s -> tính lại từ bây giờ, không bắn liên tiếp
        self.assertFalse(p.due(1100.1))

    def test_stale_theo_nhip_do(self):
        self.assertAlmostEqual(tv.STALE_MS, 1000 / tv.DETECT_HZ + tv.STALE_BASE_MS)
        self.assertLessEqual(tv.GHI_TUOI_MAX_S, 3.0)


if __name__ == "__main__":
    unittest.main()
