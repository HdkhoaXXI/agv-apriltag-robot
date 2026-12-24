#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Phân tích MỘT file CSV khảo sát tag (SCAN / TAGOK) ở TIẾN TRÌNH RIÊNG, in kết quả JSON ra stdout.

Vì sao tách tiến trình (người dùng yêu cầu 2026-12-20): 15:18:47 ngày 20/12/2026 `agv-map` chết SEGV
(status=11, systemd tự khởi động lại) ngay khi bấm TAGOK. Không có Traceback Python, không phải hết RAM
(dữ liệu chỉ 281 dòng / 54 KB, còn ~1,5 GB trống, không có dòng OOM nào trong journal) ⇒ lỗi nằm trong mã
NATIVE (OpenCV / detector AprilTag `pupil_apriltags` đang chạy `nthreads: 2` trong cùng tiến trình web, lúc
TAGOK vừa dừng luồng chụp vừa phân tích). Chạy phần phân tích ở tiến trình riêng thì một cú SEGV như vậy
chỉ làm hỏng lần phân tích đó, KHÔNG giết trang web.

CHỈ ĐỌC: đọc CSV + `apriltag.yaml`, không ghi file nào, không mở socket, không gửi gì tới ESP.
Chạy MỘT luồng (OPENBLAS/OMP/MKL = 1, `cv2.setNumThreads(0)`) cho nhẹ Pi và bớt chỗ cho lỗi đa luồng.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

# Đặt TRƯỚC khi numpy / cv2 được nạp.
for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ.setdefault(_v, "1")

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
for _p in (str(HERE), str(REPO / "pi_nav"), str(REPO / "pi_link")):
    if _p not in sys.path:
        sys.path.insert(0, _p)


def phan_tich_file(csv, da_doi=(), neo=()):
    """-> dict y hệt `quet_tag.QuetTag.phan_tich` trả về (đã `sach()`, JSON-hoá được).

    `neo` = ID tag người dùng KHAI là chắc chắn chưa dời: được coi như "đạt" để làm mốc đo các tag còn lại
    (lối thoát khi không khung nào thấy >= 2 tag đã biết)."""
    import navconfig
    import khao_sat
    try:
        import cv2
        cv2.setNumThreads(0)
    except Exception:                                    # noqa: BLE001 - không có cv2 thì phần này không cần
        pass
    from quet_tag import sach

    cfg = navconfig.load_config()
    ids = [int(v) for v in da_doi]
    ids_neo = [int(v) for v in neo]
    rows = khao_sat.doc_csv(str(csv))
    kq = khao_sat.phan_tich(rows, cfg.tags, cfg.extrinsic, ids, tuple(cfg.image_size),
                            ng=cfg.tin_tag, room=cfg.room_mm(), neo=ids_neo)
    return sach({"csv": str(csv), "n_dong": kq["n_dong"], "n_dung": kq["n_dung"], "loai": kq["loai"],
                 "bang": list(kq["theo_tag"].values()), "nghi": kq["nghi"], "troi_odo": kq["troi_odo"],
                 "canh_bao": kq["canh_bao"], "da_doi": ids, "neo": ids_neo,
                 "tin_cay": kq["tin_cay"],
                 "yaml": khao_sat.khoi_yaml(kq["de_xuat"]) if kq["de_xuat"] else [],
                 "bao_cao": khao_sat.bao_cao(kq)})


def _parser():
    from agvlink.help_fmt import make_parser
    return make_parser(
        "quet_phan_tich.py", "Phan tich CSV khao sat tag (SCAN / TAGOK) o tien trinh rieng, in JSON",
        dung=["python3 pi_map/quet_phan_tich.py --csv <duong_dan> [--da-doi 1,2]",
              "python3 pi_map/quet_phan_tich.py --help"],
        vi_du=[("python3 pi_map/quet_phan_tich.py --csv data/2026-12-20/khaosat_140144_obs.csv",
                "in JSON ket qua phan tich"),
               ("python3 pi_map/quet_phan_tich.py --csv <file> --da-doi 8,10", "coi ID 8 va 10 la tag DA DOI")],
        luu_y=["CHI DOC: khong ghi file nao, KHONG ghi apriltag.yaml, khong mo socket, khong gui lenh ESP.",
               "Chay mot luong. agv-map goi file nay bang subprocess de SEGV cua ma native khong giet trang web.",
               "In JSON ra stdout; loi in ra stderr va tra ma khac 0."],
        xem_them=["pi_map/README.md", "pi_nav/khao_sat.py"])


def main(argv=None):
    ap = _parser()
    ap.add_argument("--csv", required=True, help="Duong dan CSV khao sat (khaosat_<gio>_obs.csv)")
    ap.add_argument("--da-doi", default="", help="ID tag da doi / ha, cach nhau dau phay")
    ap.add_argument("--neo", default="", help="ID tag KHAI la chua doi (lam moc do cac tag con lai)")
    a = ap.parse_args(argv)
    ids = [v.strip() for v in a.da_doi.split(",") if v.strip()]
    neo = [v.strip() for v in a.neo.split(",") if v.strip()]
    # `print` chứ không `sys.stdout.write`: hàng rào `pi_map/tests/test_no_write.py` cấm MỌI lời gọi hàm ghi
    # trong mã pi_map (chỉ `esp_ctl.py` được ghi) – giữ nguyên hàng rào, không nới.
    print(json.dumps(phan_tich_file(a.csv, ids, neo), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
