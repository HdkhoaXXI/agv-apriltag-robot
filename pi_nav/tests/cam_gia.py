# -*- coding: utf-8 -*-
"""Camera + cảnh có AprilTag GIẢ LẬP cho tự chỉnh V4L2 (không chạm camera thật).

Mô hình: ánh sáng tuyến tính × phơi sáng × gain -> kẹp ở mức bão hoà -> gamma -> tương phản quanh 128 + độ sáng -> kẹp 0..255.
Tag thấy được khi trắng / đen đủ chênh và chênh đủ hơn nhiễu; margin theo độ chênh; rung theo nhiễu. Giờ là đồng hồ ảo:
một phép thử = 0,575 s + 0,0745 s mỗi khung (đo trên xe 26/12/2026, v4l2_tu_chinh_141433.csv)."""
import math
import random

DRIVER = """
                     brightness 0x00980900 (int)    : min=-128 max=127 step=1{brightness_d} value={brightness}
                       contrast 0x00980901 (int)    : min=0 max=63 step=1{contrast_d} value={contrast}
                     saturation 0x00980902 (int)    : min=0 max=128 step=1 default=62 value=40
                          gamma 0x00980910 (int)    : min=1 max=500 step=1{gamma_d} value={gamma}
                           gain 0x00980913 (int)    : min=0 max=63 step=1{gain_d} value={gain}
                      sharpness 0x0098091b (int)    : min=0 max=31 step=1{sharpness_d} value={sharpness}
                  auto_exposure 0x009a0901 (menu)   : min=0 max=3 default=3 value={auto_exposure}
				1: Manual Mode
				3: Aperture Priority Mode
         exposure_time_absolute 0x009a0902 (int)    : min=1 max=5000 step=1{exposure_time_absolute_d} value={exposure_time_absolute}
"""
MD = {"exposure_time_absolute": 313, "gain": 32, "brightness": 0, "contrast": 32, "gamma": 100, "sharpness": 3}
THANG = {"exposure_time_absolute": (1, 333), "gain": (0, 63), "brightness": (-128, 127), "contrast": (0, 63), "gamma": (1, 500),
         "sharpness": (0, 31)}


class Canh:
    """tags = [(độ sáng của tag so với mức bão hoà ở mặc định, margin tối đa)], nen = các mức sáng của nền."""

    def __init__(self, tags, nen, nhieu=0.012, dao=3.0):
        self.tags, self.nen, self.nhieu, self.dao = tags, nen, nhieu, dao


class CamCanh:
    """Camera giả có cảnh. `do` dùng thẳng làm do_fn của TuChinh, `gio` làm đồng hồ."""

    def __init__(self, tu_chinh, canh, bo=None, hat=0, thieu=()):
        self.tc, self.canh, self.rd, self.t, self.thieu = tu_chinh, canh, random.Random(hat), 0.0, set(thieu)
        self.v = dict(MD, auto_exposure=1, **{})
        self.v.update(bo or {})
        self.ghi, self.so_do, self.khi_do = [], 0, lambda: None

    # driver
    def text(self):
        return DRIVER.format(**self.v, **{n + "_d": "" if n in self.thieu else f" default={v}" for n, v in MD.items()})

    def set(self, _device, name, value):
        self.ghi.append((name, value))
        self.v[name] = value
        return 0, ""

    def gio(self):
        return self.t

    # ảnh
    def _pixel(self, anh_sang, v):
        """(giá trị điểm ảnh, độ lệch chuẩn của nhiễu trên ảnh)."""
        he = v["exposure_time_absolute"] / MD["exposure_time_absolute"] * 2 ** (4 * (v["gain"] - 32) / 63)
        s, kd = anh_sang * he, 2 ** (4 * (v["gain"] - 32) / 63)

        def ra(x):
            y = 255 * min(1.0, max(0.0, x)) ** (100 / max(1, v["gamma"]))
            return min(255.0, max(0.0, 128 + (y - 128) * v["contrast"] / 32 + v["brightness"]))
        n = self.canh.nhieu * math.sqrt(kd * max(s, 0) + 0.3 * kd * kd) * (1 + 0.03 * v["sharpness"])
        return ra(s), (ra(s + n) - ra(s - n)) / 2 + 1.0

    def that(self, v=None):
        """Số đo KỲ VỌNG (không nhiễu đo) của một bộ, từng tag một -> dict như một khung + xác suất thấy."""
        v = dict(self.v, **(v or {}))
        tags = []
        for sang, m_max in self.canh.tags:
            (w, nw), (b, nb) = self._pixel(sang, v), self._pixel(sang * 0.08 + 0.004, v)
            chenh, nhieu = w - b, (nw + nb) / 2
            thay = 1 / (1 + math.exp(-(min(chenh - 30, 6 * (chenh / nhieu - 4))) / 4))
            net = 1 - 0.0006 * (v["sharpness"] - 6) ** 2
            tags.append((thay, max(5.0, m_max * (chenh / 255) ** 0.7 * net - 1.2 * nhieu), nhieu / max(1.0, chenh), 0.54 * w + 0.46 * b))
        nen = [self._pixel(x, v)[0] for x in self.canh.nen]
        return tags, {"mean": sum(nen) / len(nen), "sat": sum(x >= 250 for x in nen) / len(nen),
                      "dark": sum(x <= 10 for x in nen) / len(nen)}

    def _fps(self, v):
        return min(30.0, 10000 / v["exposure_time_absolute"])

    def diem_that(self, v):
        """Điểm kỳ vọng của một bộ."""
        tags, anh = self.that(v)
        so = sum(t[0] for t in tags)
        tb = lambda i: sum(t[0] * t[i] for t in tags) / so if so > 1e-6 else 0.0           # noqa: E731
        co = so >= 0.5
        return self.tc.diem(dict(so_tag=round(so, 2) if co else 0, margin=tb(1), chieu_lai_px=0.2, rung_mm=1 + 30 * tb(2), rung_do=0.05,
                                 chay_pt=100 * anh["sat"], toi_pt=100 * anh["dark"], sang_tb=anh["mean"]))

    def do(self, n, kiem, du=None):
        self.so_do += 1
        self.khi_do()
        self.t += 0.575
        tags, anh = self.that()
        khung = []
        while len(khung) < n:
            kiem()
            self.t += 0.0745
            co = [i for i, t in enumerate(tags) if self.rd.random() < t[0]]
            r = 1 + 30 * sum(tags[i][2] for i in co) / len(co) if co else 0
            khung.append({"ids": co, "margin": [tags[i][1] + self.rd.gauss(0, self.canh.dao) for i in co],
                          "reproj": [0.2] * len(co), "sang_tag": sum(tags[i][3] for i in co) / len(co) if co else None,
                          "pose": (self.rd.gauss(0, r / 1414), self.rd.gauss(0, r / 1414), 0.0) if co else None, **anh})
            if (len(khung) == 3 and not any(k["ids"] for k in khung)) or (du is not None and du(khung)):
                break
        return dict(self.tc.tong_hop(khung), fps=self._fps(self.v))

    def tot_nhat(self, hat=1, n=3000):
        """Điểm kỳ vọng cao nhất tìm được bằng quét ngẫu nhiên rồi leo dốc (chuẩn để tính kẹt). -> (điểm, bộ)"""
        rd = random.Random(hat)
        ds = [dict(MD)] + [{k: (round(2 ** rd.uniform(0, math.log2(hi))) if k == "exposure_time_absolute" else rd.randint(lo, hi))
                            for k, (lo, hi) in THANG.items()} for _ in range(n)]
        ds = sorted(((self.diem_that(v), i) for i, v in enumerate(ds)), reverse=True)[:4], ds
        ra = []
        for d, i in ds[0]:
            v, buoc = ds[1][i], 0.25
            while buoc > 0.01:
                hon = False
                for k, (lo, hi) in THANG.items():
                    for phia in (-1, 1):
                        x = v[k] * 2 ** (phia * buoc * 4) if k == "exposure_time_absolute" else v[k] + phia * max(1, buoc * (hi - lo))
                        moi = dict(v, **{k: max(lo, min(hi, round(x)))})
                        dm = self.diem_that(moi)
                        if dm > d:
                            d, v, hon = dm, moi, True
                buoc = buoc if hon else buoc / 2
            ra.append((d, sorted(v.items())))
        d, v = max(ra)
        return d, dict(v)


def canh_ngau_nhien(rd):
    """-> (loại, Canh). Các loại cảnh trong phòng: vừa, tối, chói, ngược sáng, hai tag chênh sáng."""
    loai = rd.choice(("vua", "toi", "choi", "nguoc_sang", "hai_tag"))
    L = {"vua": rd.uniform(0.3, 1.2), "toi": 2 ** rd.uniform(-6, -3), "choi": 2 ** rd.uniform(1, 5), "nguoc_sang": 2 ** rd.uniform(-4, -1),
         "hai_tag": 2 ** rd.uniform(-3, 2)}[loai]
    m = lambda: rd.uniform(70, 130)          # noqa: E731
    tags = [(L, m())]
    if loai == "hai_tag" or rd.random() < 0.3:
        tags.append((L * 2 ** (rd.choice((-1, 1)) * rd.uniform(*(2, 4) if loai == "hai_tag" else (0, 1))), m()))
    nen_tb = L * (2 ** rd.uniform(2, 4) if loai == "nguoc_sang" else 2 ** rd.uniform(-1.5, 0.5))
    nen = [nen_tb * 2 ** rd.gauss(0, 1.2) for _ in range(12)] + [t[0] for t in tags] + [0.05 * t[0] for t in tags]
    return loai, Canh(tags, nen, nhieu=rd.uniform(0.006, 0.02), dao=rd.uniform(1.5, 5))


def bo_ngau_nhien(rd):
    return {k: (round(2 ** rd.uniform(3, math.log2(hi))) if k == "exposure_time_absolute" else rd.randint(lo, hi)) for k, (lo, hi) in THANG.items()}
