#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""So sánh các cách tự chỉnh camera trên cùng bộ camera GIẢ LẬP (cam_gia.py). Không chạm camera thật, không ghi file."""
import contextlib
import io
import math
import os
import random
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
for d in (HERE, os.path.join(REPO, "pi_link"), os.path.join(REPO, "pi_nav", "tagview")):
    sys.path.insert(0, d)
import cam_gia                          # noqa: E402
import che_do                           # noqa: E402
import tu_chinh                         # noqa: E402
import v4l2mon                          # noqa: E402

KET = 30.0                              # bộ dò được kém bộ tốt nhất quá ngần này điểm = kẹt


def mot_luot(mod, cach, canh, bo, hat, tam):
    """-> (camera, kết quả | None, lỗi, giây ảo)"""
    cam = cam_gia.CamCanh(mod, canh, bo, hat)
    mon = v4l2mon.V4l2Monitor("gia", folder=os.path.join(tam, "v4l2"), read_fn=cam.text, set_fn=cam.set)
    tc = mod.TuChinh(mon, cam.do, gio=cam.gio)
    with contextlib.redirect_stdout(io.StringIO()):
        loi = tc.bat("web", cach) if cach else tc.bat()
        if loi:
            raise SystemExit(loi)
        tc.luong.join()
    st = tc.xem()
    return cam, st["kq"], st["loi"], cam.t


def phan_vi(v, p):
    v = sorted(v)
    return v[min(len(v) - 1, int(p * len(v)))] if v else float("nan")


def chay(so_canh, so_bo, cach, hat=26):
    """cach = [(tên, module, cách)] -> {tên: [dòng]}; dòng = dict(loai, canh, tot, do, cuoi, thu, giay, loi)"""
    rd, tam, cu = random.Random(hat), tempfile.mkdtemp(prefix="so_sanh_"), che_do.TEP
    ra = {t: [] for t, _m, _c in cach}
    try:
        che_do.TEP = os.path.join(tam, "che_do.json")
        che_do.dat(che_do.AGENT, "gia lap")
        for i in range(so_canh):
            loai, canh = cam_gia.canh_ngau_nhien(rd)
            nhat = cam_gia.CamCanh(tu_chinh, canh).tot_nhat()[0]
            bo = []
            for _ in range(4000):                               # chỉ so các bộ đang nạp thấy tag
                b = cam_gia.bo_ngau_nhien(rd)
                if len(bo) < so_bo and cam_gia.CamCanh(tu_chinh, canh).diem_that(b) > 900:
                    bo.append(b)
            for j, b in enumerate(bo):
                for ten, mod, c in cach:
                    cam, kq, loi, giay = mot_luot(mod, c, canh, b, 1000 * i + j, tam)
                    d = {"loai": loai, "canh": i, "tot": nhat, "cu": cam.diem_that(b), "giay": giay, "loi": loi, "thu": cam.so_do}
                    if kq:
                        d["do"] = cam.diem_that(kq["de_xuat"])
                        d["cuoi"] = d["do"] if kq["tot_hon"] else d["cu"]
                        d["md"] = kq.get("tu_mac_dinh")
                    ra[ten].append(d)
    finally:
        che_do.TEP = cu
        shutil.rmtree(tam, True)
    return ra


def bang(ra):
    ra_chu = ["| Cách | lượt | kém bộ tốt nhất: TB / trung vị / p90 | kẹt | sót tag | điểm sau khi áp dụng, kém tốt nhất TB | "
              "phép thử TB / max | giây TB / max | lệch giữa các bộ xuất phát (trung vị) | lỗi |", "|" + "---|" * 10]
    for ten, ds in ra.items():
        ok = [d for d in ds if "do" in d]
        kem = [max(0.0, d["tot"] - d["do"]) for d in ok]
        nhom = {}
        for d in ok:
            nhom.setdefault(d["canh"], []).append(d["do"])
        lech = [max(v) - min(v) for v in nhom.values() if len(v) > 1]
        tb = lambda v: sum(v) / len(v) if v else math.nan            # noqa: E731
        ra_chu.append(
            f"| {ten} | {len(ds)} | {tb(kem):.0f} / {phan_vi(kem, .5):.0f} / {phan_vi(kem, .9):.0f} | {100 * tb([k > KET for k in kem]):.0f} % | "
            f"{100 * tb([k > 500 for k in kem]):.0f} % | {tb([max(0, d['tot'] - d['cuoi']) for d in ok]):.0f} | "
            f"{tb([d['thu'] for d in ok]):.0f} / {max(d['thu'] for d in ok)} | {tb([d['giay'] for d in ok]):.0f} / {max(d['giay'] for d in ok):.0f} | "
            f"{phan_vi(lech, .5):.0f} | {len(ds) - len(ok)} |")
    return "\n".join(ra_chu)


def main():
    from agvlink.help_fmt import make_parser
    ap = make_parser("so_sanh_tu_chinh.py", "So sanh cac cach tu chinh camera tren camera GIA LAP (khong cham camera that)",
                     dung=["python3 pi_nav/tests/so_sanh_tu_chinh.py [tuy chon]"],
                     vi_du=[("python3 pi_nav/tests/so_sanh_tu_chinh.py --canh 60 --bo 3", "60 canh, 3 bo xuat phat moi canh")])
    ap.add_argument("--canh", type=int, default=60, metavar="N", help="So canh ngau nhien (mac dinh: 60)")
    ap.add_argument("--bo", type=int, default=3, metavar="N", help="So bo xuat phat moi canh (mac dinh: 3)")
    ap.add_argument("--hat", type=int, default=26, metavar="N", help="Hat ngau nhien (mac dinh: 26)")
    ap.add_argument("--cu", metavar="FILE", help="File tu_chinh.py cua ban truoc, dua vao so cung")
    a = ap.parse_args()
    cach = [(ten, tu_chinh, c) for c, ten in tu_chinh.CACH.items()]
    if a.cu:
        import importlib.util
        spec = importlib.util.spec_from_file_location("tu_chinh_cu", a.cu)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        cach.append(("bản trước", mod, None))
    ra = chay(a.canh, a.bo, cach, a.hat)
    print("Tất cả\n" + bang(ra))
    for loai in sorted({d["loai"] for ds in ra.values() for d in ds}):
        print(f"\n{loai}\n" + bang({t: [d for d in ds if d["loai"] == loai] for t, ds in ra.items()}))
    print("\nTìm được từ mặc định: " + ", ".join(
        f"{t} {sum(bool(d.get('md')) for d in ds)}/{len(ds)}" for t, ds in ra.items() if any("md" in d and d["md"] is not None for d in ds)))


if __name__ == "__main__":
    main()
