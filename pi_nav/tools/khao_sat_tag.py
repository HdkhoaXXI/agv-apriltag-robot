#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Khảo sát tag: phân tích CSV đã ghi, ước lượng WLS cộng dồn, in lộ trình quét đề xuất. KHÔNG ghi apriltag.yaml,
không mở esp.sock, không chạm camera. (Việc GHI nằm ở nút SCAN của Agvmap.)"""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PI_NAV = os.path.dirname(HERE)
REPO = os.path.dirname(PI_NAV)
for _p in (PI_NAV, os.path.join(REPO, "pi_link")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from agvlink.help_fmt import add_parser, add_subparsers, make_parser     # noqa: E402
import navconfig                                                         # noqa: E402


def _ids(txt):
    return [int(s) for s in str(txt or "").replace(",", " ").split()]


def _parser():
    ap = make_parser(
        "khao_sat_tag.py", "Khao sat tag: phan tich CSV da ghi / in lo trinh quet de xuat (CHI DOC, CHI IN)",
        dung=["python3 pi_nav/tools/khao_sat_tag.py phan-tich CSV [--da-doi ID,ID] [--config YAML]",
              "python3 pi_nav/tools/khao_sat_tag.py lo-trinh [--vong N] [--dung-ms MS] [--config YAML]",
              "python3 pi_nav/tools/khao_sat_tag.py --help"],
        luu_y=["KHONG ghi apriltag.yaml: khoi yaml chi IN, nguoi dung tu chep (hoac nhap o the Tag cua Agvmap).",
               "Tag KHONG doi ma lech > 30 mm -> bao nghi extrinsic / odo, KHONG de xuat so nao.",
               "Ghi CSV do nut SCAN cua Agvmap lam: data/<ngay>/khaosat_<gio>_obs.csv.",
               "lo-trinh toi uu theo DO PHU TUONG (khong dung bang tag): moi doan tuong can >= 2 diem dung."],
        xem_them=["pi_nav/README.md", "pi_map/README.md"])
    sub = add_subparsers(ap, dest="lenh")
    p = add_parser(sub, "phan-tich", "khao_sat_tag.py phan-tich", "Phan tich mot CSV khao sat",
                   dung=["python3 pi_nav/tools/khao_sat_tag.py phan-tich CSV [--da-doi ID,ID] [--config YAML]"],
                   vi_du=[("... phan-tich data/2026-12-18/khaosat_101500_obs.csv --da-doi 3,5",
                           "ID3, ID5 la tag da ha / doi; cac tag con lai la doi chung")])
    p.add_argument("csv", help="File khaosat_<gio>_obs.csv")
    p.add_argument("--da-doi", default="", metavar="ID,ID", help="Tag da ha / doi cho (khong dung lam doi chung)")
    p.add_argument("--neo", default="", metavar="ID,ID",
                   help="Tag KHAI la chac chan chua doi: coi nhu 'dat' de lam moc do cac tag con lai")
    p.add_argument("--dung-odo", action="store_true",
                   help="Cho phep dung ODOMETRY lam chung cu xep loai tin cay (mac dinh chi tinh de tham khao)")
    p.add_argument("--config", default=navconfig.DEFAULT_CONFIG, help="apriltag.yaml (chi DOC)")
    p = add_parser(sub, "wls", "khao_sat_tag.py wls",
                   "Uoc luong vi tri tag bang binh phuong toi thieu co trong so, CONG DON vao data/tag_wls.json",
                   dung=["python3 pi_nav/tools/khao_sat_tag.py wls [CSV ...] [--neo ID,ID] [--do-tay FILE] [--thu]"],
                   vi_du=[("... wls data/2026-12-20/khaosat_140144_obs.csv --neo 5",
                           "cong lan quet do vao kho roi in bang uoc luong"),
                          ("... wls --do-tay data/2026-12-20/do_tay_tag.csv",
                           "nhap so do tay (sigma 10 mm) vao kho"),
                          ("... wls --thu", "chi in bang uoc luong tu kho, KHONG ghi gi")],
                   luu_y=["Pose xe chi lay tu tag 'dat' trong cung khung – KHONG dung odometry.",
                          "Moi lan quet chi CONG THEM; cung mot CSV cong hai lan se bi tu choi.",
                          "File nay KHONG ghi apriltag.yaml: viec ghi van qua nut duyet cua the Tag."])
    p.add_argument("csv", nargs="*", help="Mot hoac nhieu khaosat_<gio>_obs.csv")
    p.add_argument("--neo", default="", metavar="ID,ID", help="Tag KHAI la chac chan chua doi (lam moc pose xe)")
    p.add_argument("--do-tay", metavar="FILE", help="CSV so do tay (id,x_mm,y_mm,z_mm,yaw_deg) – nhap sigma 10 mm")
    p.add_argument("--kho", default="", metavar="FILE", help="Mac dinh data/tag_wls.json cua repo")
    p.add_argument("--fx", type=float, help="Tieu cu fx (px); mac dinh lay tu file hieu chuan da duyet")
    p.add_argument("--thu", action="store_true", help="Chi in, KHONG ghi kho")
    p.add_argument("--config", default=navconfig.DEFAULT_CONFIG, help="apriltag.yaml (chi DOC)")
    p = add_parser(sub, "lo-trinh", "khao_sat_tag.py lo-trinh", "In lo trinh DO TAG de xuat (toi uu theo do phu tuong) cho ban do dang dung",
                   dung=["python3 pi_nav/tools/khao_sat_tag.py lo-trinh [--vong N] [--dung-ms MS] [--config YAML]"])
    p.add_argument("--vong", type=int, default=2, metavar="N", help="So vong (mac dinh 2)")
    p.add_argument("--dung-ms", type=int, default=3000, metavar="MS", help="Thoi gian dung moi huong (mac dinh 3000)")
    p.add_argument("--config", default=navconfig.DEFAULT_CONFIG, help="apriltag.yaml (chi DOC)")
    return ap


def _doc_do_tay(path):
    """CSV số đo tay -> {id: (x_mm, y_mm, z_mm, yaw_deg)}. Bỏ dòng chú thích bắt đầu bằng '#'."""
    import csv
    with open(os.path.expanduser(path), encoding="utf-8") as fh:
        rows = list(csv.DictReader(ln for ln in fh if not ln.lstrip().startswith("#")))
    return {int(r["id"]): (float(r["x_mm"]), float(r["y_mm"]), float(r["z_mm"]), float(r["yaw_deg"]))
            for r in rows if (r.get("id") or "").strip()}


def _fx(cfg, cho_truoc):
    """Tiêu cự fx (px) của bản hiệu chuẩn đã duyệt; không đọc được thì None (phía gọi báo)."""
    if cho_truoc:
        return float(cho_truoc), "tham so --fx"
    try:
        sys.path.append(os.path.expanduser("~/calibration_codes"))
        from cam_calib_loader import load_calibration
        cal = load_calibration(cfg.calibration_npz, size=tuple(cfg.image_size), undistorted=True,
                               require_verified=True)
        return float(cal.new_camera_matrix[0, 0]), "hieu chuan " + str(cal.run_id)
    except Exception as e:                                  # noqa: BLE001 – chỉ cần một con số
        print("  (khong doc duoc file hieu chuan: %s)" % e)
        return None, ""


def _wls(a, cfg):
    import khao_sat
    import tag_wls
    import tin_tag
    kho_path = os.path.expanduser(a.kho) if a.kho else os.path.join(REPO, "data", tag_wls.TEP_KHO)
    ng = tin_tag.nguong(cfg.tin_tag)
    kho = tag_wls.tai(kho_path)
    doi = False
    if a.do_tay:
        khoa = "do_tay:" + os.path.basename(a.do_tay)
        if tag_wls.da_cong(kho, khoa):
            print("So do tay '%s' DA nam trong kho – bo qua." % os.path.basename(a.do_tay))
        else:
            bang = _doc_do_tay(a.do_tay)
            tag_wls.them_do_tay(kho, bang, ng, os.path.basename(a.do_tay))
            doi = True
            print("Da nhap %d tag tu so do tay (sigma %.0f mm): %s"
                  % (len(bang), ng["wls_sigma_thuoc_mm"], ", ".join("ID%d" % i for i in sorted(bang))))
    fx = loai_fx = None
    if a.csv:
        fx, nguon_fx = _fx(cfg, a.fx)
        if fx is None:
            print("LOI: khong co fx -> khong tinh duoc trong so. Dua --fx <px>.")
            return 2
        print("fx = %.1f px (%s)" % (fx, nguon_fx))
        loai_fx = nguon_fx
    for duong in a.csv:
        ten = os.path.basename(duong)
        if tag_wls.da_cong(kho, ten):
            print("%s: DA cong vao kho truoc day – bo qua (xoa dong trong kho neu muon cong lai)." % ten)
            continue
        rows = khao_sat.doc_csv(duong)
        tin = khao_sat.tin_cay(rows, cfg.tags, cfg.extrinsic, ng, tuple(cfg.image_size), cfg.room_mm(),
                               _ids(a.neo), fx_px=fx, do_het=True)
        lan = tin["wls_lan"]
        if not lan:
            print("%s: khong co quan sat nao dung duoc (can >= 1 tag DAT lam moc; xem --neo)." % ten)
            for c in tin["canh_bao"]:
                print("  CANH BAO: " + c)
            continue
        tong_qs = 0
        for tid, phan in sorted(lan.items()):
            tag_wls.cong(kho, tid, phan)
            tong_qs += phan["n"]
            print("%s: ID%-3d %d quan sat doc lap (%d khung), sigma_lan=%.1f mm, ha trong so %d"
                  % (ten, tid, phan["n"], phan.get("so_khung", phan["n"]),
                     1.0 / math.sqrt(phan["sw"]) if phan["sw"] > 0 else float("nan"), phan["bo_bot"]))
        tag_wls.ghi_lan(kho, ten, "quet (fx %s)" % (loai_fx or "?"), len(lan), tong_qs)
        doi = True
    if doi and not a.thu:
        tag_wls.luu(kho_path, kho)
        print("Da ghi kho: %s" % kho_path)
    elif doi:
        print("--thu: KHONG ghi kho (%s giu nguyen)" % kho_path)
    _in_bang_wls(kho, cfg, ng, tag_wls)
    return 0


def _in_bang_wls(kho, cfg, ng, tag_wls):
    uoc = tag_wls.uoc_luong(kho, ng)
    print("")
    print("UOC LUONG WLS CONG DON (%s), nguong de xuat: sigma_mu <= %.0f mm va n >= %d"
          % (kho.get("cap_nhat") or "chua ghi", ng["wls_sigma_dat_mm"], ng["wls_n_toi_thieu"]))
    print("  ID    x_mm    y_mm   z_mm   yaw   sigma_mu   n  nguon            | bang tag hien co   lech_mm")
    for tid, u in sorted(uoc.items()):
        t = cfg.tags.get(tid)
        if t is None:
            cu, lech = "chua co trong bang", "      -"
        else:
            cu = "%7.0f %7.0f %5.0f" % (1000 * t.x, 1000 * t.y, 1000 * t.z)
            lech = "%7.0f" % math.hypot(u["x_mm"] - 1000 * t.x, u["y_mm"] - 1000 * t.y)
        print("  %-4d %7.0f %7.0f %6.0f %6.1f %8.1f %4d  %-16s | %-18s %s%s"
              % (tid, u["x_mm"], u["y_mm"], u["z_mm"], u["yaw_deg"], u["sigma_mm"], u["n"],
                 ",".join("%s=%d" % kv for kv in sorted(u["nguon"].items())), cu, lech,
                 "  <= DE XUAT" if u["dat"] else ""))
    if kho.get("lan"):
        print("  Cac lan da cong: " + "; ".join("%s (%d quan sat)" % (l["khoa"], l.get("so_quan_sat", 0))
                                                for l in kho["lan"]))


def main(argv=None):
    a = _parser().parse_args(argv)
    if a.lenh is None:
        _parser().print_help()
        return 2
    cfg = navconfig.load_config(os.path.expanduser(a.config))
    import khao_sat
    if a.lenh == "phan-tich":
        rows = khao_sat.doc_csv(a.csv)
        ng = dict(cfg.tin_tag)
        if a.dung_odo:
            ng["dung_odo"] = True
        kq = khao_sat.phan_tich(rows, cfg.tags, cfg.extrinsic, _ids(a.da_doi), tuple(cfg.image_size),
                                ng=ng, room=cfg.room_mm(), neo=_ids(a.neo))
        for ln in khao_sat.bao_cao(kq):
            print(ln)
        return 0
    if a.lenh == "wls":
        return _wls(a, cfg)
    import lo_trinh_quet
    import tuong_phong
    sys.path.append(os.path.expanduser("~/calibration_codes"))
    from cam_calib_loader import load_calibration
    cal = load_calibration(cfg.calibration_npz, size=tuple(cfg.image_size), undistorted=True, require_verified=True)
    ext = cfg.extrinsic
    cam = {"x_mm": float(ext.t[0]) * 1000.0, "y_mm": float(ext.t[1]) * 1000.0,
           "yaw_deg": float(ext.rpy_deg[2]), "fov_x_deg": float(cal.fov_deg[0]),
           "d_min_mm": khao_sat.DIST_MIN_M * 1000.0, "d_max_mm": khao_sat.DIST_MAX_M * 1000.0}
    import phu_tuong
    khung, tuong = tuong_phong.khung_dang_dung(), tuong_phong.tuong_dang_dung()
    doans = phu_tuong.doan_tuong(tuong)
    kh = lo_trinh_quet.sinh(khung, tuong, cam, a.vong, a.dung_ms, doans=doans)
    loi = lo_trinh_quet.kiem(kh, khung)
    for k, p in enumerate(kh["diem"]):
        print("diem %d: o (%d;%d) tam (%d, %d) mm, huong %s" % (k, p["i"], p["j"], p["x_mm"], p["y_mm"],
                                                                 p["huong"] or "(ve cho xuat phat)"))
    tt = phu_tuong.tom_tat(doans, phu_tuong.dem_phu(cam, kh["diem"], doans, tuong, tuong_phong.hinh_cam(khung)))
    print("phu tuong: %.0f%% chu vi >= %d diem (%d doan xanh / %d vang / %d do)"
          % (tt["phan_tram"], lo_trinh_quet.PHU_MOI_DOAN, tt["n_xanh"], tt["n_vang"], tt["n_do"]))
    print("so vong %d, dung %d ms; uoc luong ~%.0f phut" % (kh["so_vong"], kh["dung_ms"], lo_trinh_quet.uoc_luong_s(kh) / 60))
    for c in kh["canh_bao"] + ["LOI luat firmware: " + e for e in loi]:
        print("CANH BAO: " + c)
    return 1 if loi else 0


if __name__ == "__main__":
    sys.exit(main())
