# -*- coding: utf-8 -*-
"""SCAN / TAGOK của AGV Map (bản 2.3.0, người dùng yêu cầu 2026-12-18): dẫn luồng KHẢO SÁT TAG bằng firmware quét riêng.

Luồng (mọi bước có người dùng bấm; không bước nào tự build / nạp):
  1. SCAN -> `xem_truoc` + `xac_nhan`: mục "Lộ trình dò tag" của thẻ Điều khiển (2.4.0, không còn hộp nổi) soát bản
     đồ / phòng / điểm dò và ĐỘ PHỦ TƯỜNG (`pi_nav/phu_tuong.py`; KHÔNG dùng bảng tag), rồi tick xác nhận,
     gõ lại tên phòng. Chỉ khi đó mới ghi `ESP32_AGV/include/config_scan.h` + bản xác nhận `~/agv_maps/<bản đồ>.quet`
     (JSON: giờ, mã khung, mã quét; không đuôi .json để `map_store.list_maps` không nhặt nhầm).
  2. Web HIỆN lệnh (build / kho / nạp). Người dùng tự chạy trong terminal.
  3. `bat_dau` ("Xác nhận SCAN"): chỉ khi xe BÁO ĐÚNG – $EVT,ROOM mã khung khớp, $EVT,SCAN_CFG mã quét khớp, đã có pose.
     Gửi `SCAN START` (lệnh duy nhất mới của pi_map: START / STOP), bật bộ GHI (pi_nav/khao_sat.py), nút thành TAGOK.
     Đang SCAN: máy chủ trả 409 cho mọi chức năng khác (app.py `_khoa_dang_scan`).
  4. `tagok`: còn chạy thì gửi `SCAN STOP` (chờ ACK), dừng GHI, PHÂN TÍCH, trả bảng + khối yaml; kèm lệnh nạp LẠI firmware
     sa bàn (tên bản lấy từ ~/agv_link/fw_nap_cuoi.json ghi lại TRƯỚC khi nạp bản quét).

Máy chủ restart giữa SCAN: KHÔNG tự chạy tiếp, KHÔNG gửi gì tới xe; file `quet_phien` còn -> trang vẫn hiện TAGOK để phân tích
phần đã ghi. Mọi lệnh tới xe đi qua `ctl.client` (esp_ctl). Test không bao giờ gửi tới ESP thật.
"""
from __future__ import annotations

import json
import math
import os
import re
import sys
import threading
import time
from pathlib import Path

import huong_dan_nap
import xuat_phong
import xuat_quet

_PI_NAV = str(Path(__file__).resolve().parent.parent / "pi_nav")
if _PI_NAV not in sys.path:
    sys.path.append(_PI_NAV)
import khao_sat                                                       # noqa: E402
import lo_trinh_quet                                                  # noqa: E402
import phu_tuong                                                      # noqa: E402
import tuong_phong                                                    # noqa: E402

FILE_PHIEN = "quet_phien"
FILE_CHE_DO = "quet_che_do"
DUOI_XN = ".quet"
SO_TOI_DA_DA_DOI = 20
STOP_TIMEOUT_NOTE = "Chưa dừng được xe (SCAN STOP không được ACK): dùng công tắc pin. Bấm lại TAGOK, hoặc tick \"vẫn kết thúc\"."
PHAN_TICH_TOOL = "quet_phan_tich.py"        # cùng thư mục với file này
PHAN_TICH_TIMEOUT_S = 180.0


class QuetLoi(Exception):
    def __init__(self, ma_loi, info, code=409, **them):
        super().__init__(info)
        self.ma_loi, self.info, self.code, self.them = ma_loi, info, code, them


def _phan_tich_tien_trinh_rieng(csv, ids, neo=()):
    """Chạy `quet_phan_tich.py` ở TIẾN TRÌNH RIÊNG -> dict kết quả.

    Người dùng yêu cầu 2026-12-20 sau khi `agv-map` chết SEGV (status=11) lúc bấm TAGOK ngày 20/12: phần phân tích
    kéo theo numpy / OpenCV / detector AprilTag (mã native, `nthreads: 2`), một cú SEGV ở đó trước đây giết cả
    trang web. Tiến trình con chết thì chỉ lần phân tích này hỏng – web vẫn sống và báo lỗi ra trang.
    """
    import subprocess
    tool = Path(__file__).resolve().parent / PHAN_TICH_TOOL
    env = dict(os.environ, OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1",
               NUMEXPR_NUM_THREADS="1")
    cmd = [sys.executable, str(tool), "--csv", str(csv)]
    if ids:
        cmd += ["--da-doi", ",".join(str(int(i)) for i in ids)]
    if neo:
        cmd += ["--neo", ",".join(str(int(i)) for i in neo)]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=PHAN_TICH_TIMEOUT_S, env=env)
    except subprocess.TimeoutExpired:
        raise QuetLoi("PHAN_TICH_QUA_HAN", "phân tích quá %.0f s, đã huỷ tiến trình con (ảnh đã ghi vẫn còn: %s)"
                      % (PHAN_TICH_TIMEOUT_S, csv), 504)
    except OSError as e:
        raise QuetLoi("PHAN_TICH_LOI", "không chạy được %s: %s" % (tool.name, e), 500)
    if r.returncode != 0:
        duoi = " ".join((r.stderr or "").split())[-300:]
        chet = "tiến trình con bị tín hiệu %d (có thể SEGV)" % -r.returncode if r.returncode < 0 \
            else "tiến trình con lỗi (mã %d)" % r.returncode
        raise QuetLoi("PHAN_TICH_LOI", "%s – ảnh đã ghi vẫn còn (%s). Chi tiết: %s" % (chet, csv, duoi or "không có"),
                      500)
    try:
        return json.loads(r.stdout)
    except ValueError as e:
        raise QuetLoi("PHAN_TICH_LOI", "kết quả phân tích không phải JSON: %s" % e, 500)


def sach(v):
    """Đệ quy: NaN / inf -> None, numpy -> số thường (jsonify an toàn)."""
    if isinstance(v, dict):
        return {str(k): sach(x) for k, x in v.items()}
    if isinstance(v, (list, tuple, set)):
        return [sach(x) for x in v]
    if isinstance(v, float):
        return v if math.isfinite(v) else None
    if hasattr(v, "item"):
        return sach(v.item())
    return v


class QuetTag:
    def __init__(self, state, ctl_fn, user_dir, data_dir, link_dir, ban_do_fn, cfg_fn,
                 header_room=None, header_scan=None, tao_ghi=None, clock=time.monotonic, dong_ho=time.time,
                 camera_fn=None, phan_tich_fn=None):
        """state: live_state.LiveState; ctl_fn() -> ctl_watch.Deadman | None;
        ban_do_fn() -> {file, name, khung, tuong}; cfg_fn() -> navconfig.NavConfig (chỉ dùng khi PHÂN TÍCH ảnh);
        camera_fn() -> extrinsic + FOV camera; tao_ghi(csv) -> (GhiKhaoSat, luồng chụp | None);
        phan_tich_fn(csv, ids, neo) -> dict kết quả phân tích (mặc định: chạy `quet_phan_tich.py` ở TIẾN TRÌNH RIÊNG).
        Từ 2.4.0 lập lộ trình dò KHÔNG dùng bảng tag: thước đo là độ phủ tường (`pi_nav/phu_tuong.py`)."""
        self.state, self._ctl, self.user_dir = state, ctl_fn, Path(user_dir)
        self.data_dir, self.link_dir = Path(data_dir), link_dir
        self._ban_do, self._cfg = ban_do_fn, cfg_fn
        self.header_room = header_room or xuat_phong.HEADER
        self.header_scan = header_scan or xuat_quet.HEADER
        self._tao_ghi = tao_ghi or self._tao_ghi_that
        self._camera = camera_fn                                   # tag_predict.camera (FOV + extrinsic)
        self._phan_tich_fn = phan_tich_fn or _phan_tich_tien_trinh_rieng
        self._uv_nho = {}                                          # ứng viên điểm dò (đắt) nhớ theo (khung, tường, camera)
        self._clock, self._dong_ho = clock, dong_ho
        self._lk = threading.RLock()
        self.phien = None                 # {csv, bat_dau, ma_quet, ma_khung, ban_do}
        self.khoi_dong_lai = False
        self.ghi = self.vong = None
        self.ket_qua = None
        self._che_do = False              # CHẾ ĐỘ QUÉT (2.4.2): vào bằng SCAN, ra bằng TAGOK / "Thoát quét"
        self._khoi_phuc()

    # ------------------------------------------------------------------------------ tệp
    def _tep_phien(self):
        return self.user_dir / FILE_PHIEN

    def _tep_che_do(self):
        return self.user_dir / FILE_CHE_DO

    def _tep_xn(self, ban_do_file):
        return self.user_dir / (Path(ban_do_file).stem + DUOI_XN)

    def _doc(self, p):
        try:
            d = json.loads(Path(p).read_text(encoding="utf-8"))
            return d if isinstance(d, dict) else None
        except (OSError, ValueError):
            return None

    def _ghi_json(self, p, d):
        Path(p).parent.mkdir(parents=True, exist_ok=True)
        tam = Path(str(p) + ".tmp")
        try:
            tam.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
            tam.replace(p)
        finally:
            tam.unlink(missing_ok=True)

    def _khoi_phuc(self):
        d = self._doc(self._tep_phien())
        if d and d.get("csv"):
            self.phien, self.khoi_dong_lai = d, True      # KHÔNG gửi gì, KHÔNG ghi tiếp: chỉ chờ TAGOK
        c = self._doc(self._tep_che_do())
        self._che_do = bool(c and c.get("bat"))           # tải lại trang / nhiều tab vẫn đúng chế độ

    # ------------------------------------------------------------------------------ trạng thái
    def dang_quet(self):
        return self.phien is not None

    def che_do_quet(self):
        """CHẾ ĐỘ QUÉT (2.4.2, người dùng yêu cầu 2026-12-19): chỉ mục "Lộ trình dò tag" (và STOP) làm việc được.
        Đang SCAN thì đương nhiên vẫn trong chế độ quét. Trạng thái giữ ở MÁY CHỦ, không ở trình duyệt."""
        with self._lk:
            return self._che_do or self.dang_quet()

    def dat_che_do(self, bat):
        """Vào / ra chế độ quét. Đang SCAN thì KHÔNG cho ra (phải TAGOK trước)."""
        bat = bool(bat)
        with self._lk:
            if not bat and self.dang_quet():
                raise QuetLoi("DANG_SCAN", "Đang SCAN: bấm TAGOK để kết thúc trước khi thoát chế độ quét", 409)
            self._che_do = bat
            try:
                self._ghi_json(self._tep_che_do(), {"bat": bat, "gio": self._dong_ho()})
            except OSError:                               # không ghi được thì vẫn đổi trong bộ nhớ
                pass
        return self.trang_thai()

    def fw_quet_tren_xe(self):
        """Xe đang chạy firmware QUÉT (nghe SCAN_CFG gần đây, hoặc $BOOT báo bản "-quet")."""
        sc = self.state.scan_now()
        return bool(sc["cfg"]) or "quet" in str(sc.get("fw") or "").lower()

    def _xe(self):
        sc = self.state.scan_now()
        r = self.state.room_now()
        return {"room_ma": r["ma"] if r else None, "room_ten": r["ten"] if r else None, "scan_cfg": sc["cfg"],
                "scan_ev": sc["ev"], "loc": sc["loc"], "mode": sc["mode"], "fw": sc["fw"]}

    # ------------------------------------------------------------------------------ bước 1: xem trước + xác nhận
    def _khung(self, bd):
        try:
            k, b, hh = xuat_phong.kiem_khung(bd["khung"])
        except xuat_phong.LoiPhong as e:
            raise QuetLoi("SAI", "diện tích chạy không hợp lệ: %s" % e, 400)
        return k, b, hh

    def _cam(self):
        """Camera cho phép tính phủ tường, hoặc None nếu chưa có hiệu chuẩn."""
        if not self._camera:
            return None
        try:
            c = self._camera()
            if not c.get("fov_x_deg"):
                return None
            return {"x_mm": c["x_m"] * 1000.0, "y_mm": c["y_m"] * 1000.0, "yaw_deg": c["yaw_deg"],
                    "fov_x_deg": c["fov_x_deg"], "d_min_mm": khao_sat.DIST_MIN_M * 1000.0,
                    "d_max_mm": khao_sat.DIST_MAX_M * 1000.0}
        except Exception:                                 # noqa: BLE001 - thiếu npz / cấu hình
            return None

    def _tuong(self, bd):
        t = tuong_phong.check_walls(bd.get("tuong"))
        if t is None:
            raise QuetLoi("SAI", "bản đồ chưa có đa giác tường hợp lệ: vẽ tường rồi lưu bản đồ trước khi dò tag", 409)
        return t

    def _doan(self, tuong):
        return phu_tuong.doan_tuong(tuong)

    def _ung_vien(self, khung, tuong, cam, doans):
        """Nhớ đệm theo (mã khung, tường, camera): một lần tính ~vài trăm ms."""
        khoa = (xuat_phong.ma_khung(khung), tuple(map(tuple, tuong)),
                tuple(round(cam[k], 4) for k in ("x_mm", "y_mm", "yaw_deg", "fov_x_deg", "d_min_mm", "d_max_mm")))
        if khoa not in self._uv_nho:
            self._uv_nho = {khoa: phu_tuong.ung_vien(khung, tuong, cam, doans)}
        return self._uv_nho[khoa]

    def _xe_mm(self):
        """Vị trí xe (x_mm, y_mm) nếu biết, để lấy ô GỐC của mẫu 4 góc; chưa có pose -> None (lấy gốc bản đồ)."""
        try:
            p = self.state.route_now().get("pose")
            return (p[0], p[1]) if p else None
        except Exception:                                     # noqa: BLE001
            return None

    def sinh(self, khung, tuong, cam, doans=None, o_canh=None, goc=None):
        """Đề xuất mặc định = mẫu 4 góc hình vuông quanh ô xe (2.4.1)."""
        return lo_trinh_quet.sinh(khung, tuong, cam, doans=doans, goc=goc, xe=self._xe_mm(),
                                  o_canh=lo_trinh_quet.O_CANH_MD if o_canh is None else o_canh)

    @staticmethod
    def chuan_ke_hoach(kh):
        """Đưa kế hoạch từ trình duyệt về dạng chuẩn: ô (i, j) là gốc, x / y suy ra từ ô, điểm cuối = điểm đầu (không
        hướng), hướng là số nguyên. Dữ liệu rác -> giữ nguyên để `xuat_quet.kiem` báo lỗi bằng chữ."""
        try:
            ds = []
            for p in kh["diem"]:
                i, j = int(p["i"]), int(p["j"])
                x, y = lo_trinh_quet.tam_mm(i, j)
                ds.append({"i": i, "j": j, "x_mm": x, "y_mm": y, "huong": [int(h) for h in (p.get("huong") or [])]})
            if len(ds) >= 2:
                ds[-1] = dict(ds[0], huong=[])
            return {"diem": ds, "so_vong": kh["so_vong"], "dung_ms": kh["dung_ms"]}
        except (KeyError, TypeError, ValueError, AttributeError):
            return kh

    def xem_truoc(self, ke_hoach=None, nhap=False, o_canh=None):
        """Mọi thứ người dùng cần soát (và sửa) trước khi xác nhận. Bản đồ chưa lưu / đang có thay đổi chưa lưu -> từ chối.
        Gọi lại MỖI LẦN người dùng sửa điểm: luật firmware, mã quét, ĐỘ PHỦ TƯỜNG, gợi ý đều tính lại ở đây.
        Chế độ dò KHÔNG dùng bảng tag / ID / toạ độ tag."""
        if nhap:
            raise QuetLoi("CHUA_LUU", "Bản đồ có thay đổi CHƯA LƯU: lưu rồi mới SCAN (SCAN chỉ dùng bản đã lưu).", 409)
        bd = self._ban_do()
        khung, bao, hh = self._khung(bd)
        ma_k = xuat_phong.ma_khung(khung)
        tuong = self._tuong(bd)
        cam = self._cam()
        doans = self._doan(tuong)
        canh_bao = []
        if ke_hoach is None:
            if cam is None:
                raise QuetLoi("KHONG_SINH", "chưa nạp được hiệu chuẩn camera nên không tính được tầm nhìn: "
                                            "không sinh được lộ trình dò", 503)
            try:
                ke_hoach = self.sinh(khung, tuong, cam, doans, o_canh)
            except QuetLoi:
                raise
            except Exception as e:                        # noqa: BLE001
                raise QuetLoi("KHONG_SINH", "không sinh được lộ trình dò: %s: %s" % (type(e).__name__, e), 503)
        else:
            ke_hoach = self.chuan_ke_hoach(ke_hoach)
        loi, loi_diem = [], {}
        try:
            xuat_quet.kiem(ke_hoach, khung)
        except xuat_quet.LoiQuet as e:
            for m in str(e).split("; "):
                mm = re.match(r"điểm (\d+): ", m)
                if mm:
                    loi_diem.setdefault(int(mm.group(1)), []).append(m[mm.end():])
                loi.append(m)
        diem = ke_hoach.get("diem") or []
        tot = not loi
        canh_bao += [] if ke_hoach.get("canh_bao") is None else list(ke_hoach["canh_bao"])
        # ------------------------------------------------------------------ độ phủ tường
        dem, tt, chi_tiet, goi_y = [0] * len(doans), None, [], []
        if cam is None:
            canh_bao.append("Chưa nạp được hiệu chuẩn camera: không tính được độ phủ tường.")
        else:
            hc = tuong_phong.hinh_cam(khung)
            chan = phu_tuong._canh_chan(tuong, hc)
            for p in diem:
                ct = {}
                for h in (p.get("huong") or []) if isinstance(p, dict) else []:
                    try:
                        ct[str(h)] = sorted(phu_tuong.doan_thay(cam, p["x_mm"], p["y_mm"], h, doans, tuong, hc, chan))
                    except Exception:                     # noqa: BLE001
                        ct[str(h)] = []
                chi_tiet.append(ct)
            dem = [0] * len(doans)
            for ct in chi_tiet:
                for k in {k for ds in ct.values() for k in ds}:
                    dem[k] += 1
            tt = phu_tuong.tom_tat(doans, dem)
            if tot:
                try:
                    uv = self._ung_vien(khung, tuong, cam, doans)
                    goi_y = phu_tuong.goi_y(uv, dem, {(p["i"], p["j"]) for p in diem})
                except Exception:                         # noqa: BLE001 - không gợi ý được thì thôi
                    goi_y = []
        ten_h, ma_h = huong_dan_nap.doc_header(self.header_room)
        return sach({
            "ban_do": {"file": bd["file"], "name": bd["name"]},
            "phong": {"ten": ten_h if ma_h == ma_k else "", "ten_goi_y": xuat_phong.slug(Path(bd["file"]).stem),
                      "da_xuat": ma_h == ma_k, "ma_header": ma_h},
            "ma_khung": ma_k, "bao": bao, "so_hinh": len(hh), "hinh_cam": hh, "tuong": tuong,
            "ke_hoach": {k: ke_hoach[k] for k in ("diem", "so_vong", "dung_ms") if k in ke_hoach},
            "ma_quet": xuat_quet.ma_quet(ma_k, diem) if tot else None, "loi": loi, "loi_diem": loi_diem,
            "canh_bao": canh_bao, "camera": cam, "chi_tiet": chi_tiet, "goi_y": goi_y,
            "doan": [{"x1": round(s["x1"], 1), "y1": round(s["y1"], 1), "x2": round(s["x2"], 1),
                      "y2": round(s["y2"], 1), "n": dem[k], "mau": phu_tuong.mau(dem[k])}
                     for k, s in enumerate(doans)],
            "phu_tuong": tt,
            "o_canh": ke_hoach.get("o_canh"),
            "goc_quet": lo_trinh_quet.goc_quet(diem, cam["fov_x_deg"]) if cam else None,
            "uoc_luong_s": lo_trinh_quet.uoc_luong_s(ke_hoach) if tot else None})

    def xac_nhan(self, ke_hoach, nhap, tick, ten_phong, ghi_de=False):
        """Ghi config_scan.h + bản xác nhận. Cần: tick, tên phòng gõ lại khớp config_room.h, config_room.h là của bản đồ này.

        2.4.3: xe đang chạy firmware quét với MÃ QUÉT khác kế hoạch mới thì đòi `ghi_de` (trang hỏi lại) – ghi đè
        config_scan.h sẽ làm bản đang nạp trên xe không còn khớp bản xác nhận, tức là phải build + nạp lại."""
        if not tick:
            raise QuetLoi("CHUA_TICK", "Chưa tick \"Đúng bản đồ, đúng phòng, đúng vị trí tag\".", 400)
        pv = self.xem_truoc(ke_hoach, nhap)
        if pv["loi"]:
            raise QuetLoi("SAI", "kế hoạch quét không hợp lệ: " + "; ".join(pv["loi"]), 400)
        ten_h, ma_h = huong_dan_nap.doc_header(self.header_room)
        if ma_h != pv["ma_khung"]:
            raise QuetLoi("CHUA_XUAT_PHONG", "config_room.h chưa là của bản đồ này: bấm \"Xuất cấu hình phòng\" trước "
                          "(firmware quét cần cả hai file, mã khung phải khớp).", 409)
        if str(ten_phong or "").strip().lower() != ten_h.lower():
            raise QuetLoi("SAI_TEN", "Tên phòng gõ lại không khớp config_room.h (\"%s\")." % ten_h, 400)
        ma_xe = (self._xe()["scan_cfg"] or {}).get("ma_quet")
        if not ghi_de and ma_xe and ma_xe != pv["ma_quet"]:
            raise QuetLoi("GHI_DE", "Xe đang chạy bản quét mã %s, kế hoạch mới có mã %s: ghi đè config_scan.h thì "
                          "phải build + nạp lại xe. Xác nhận ghi đè?" % (ma_xe, pv["ma_quet"]), 409,
                          ma_xe=ma_xe)
        bd = self._ban_do()
        khung = self._khung(bd)[0]
        kh = pv["ke_hoach"]
        gio = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(self._dong_ho()))
        try:
            res = xuat_quet.viet(kh, khung, self.header_scan, ban_do=bd["file"], luc=gio)
        except (xuat_quet.LoiQuet, OSError) as e:
            raise QuetLoi("LOI_XUAT", "không ghi được config_scan.h: %s" % e, 500)
        import fwstore
        fw = fwstore.doc_fw_version(quet=True)
        ten_ban = xuat_quet.ten_ban(fw, ten_h, res["ma_quet"])
        cu = self._doc(self._tep_xn(bd["file"])) or {}
        ban_truoc = self._ban_da_nap_truoc() or cu.get("ban_truoc")
        rec = {"gio": gio, "ban_do": bd["file"], "ten_phong": ten_h, "ma_khung": res["ma_khung"], "ma_quet": res["ma_quet"],
               "ten_ban": ten_ban, "ke_hoach": kh, "ban_truoc": ban_truoc}
        self._ghi_json(self._tep_xn(bd["file"]), rec)
        if self.state is not None:
            self.state.note_event("SCAN: đã xác nhận bản đồ, ghi config_scan.h (mã quét %s, chưa build / nạp)" % res["ma_quet"])
        return {"ok": True, **sach(rec), "buoc": xuat_quet.lenh_nap(ten_ban, ten_h, khung, kh), "pv": pv}

    def _ban_da_nap_truoc(self):
        """Tên bản ĐÃ NẠP gần nhất theo ~/agv_link/fw_nap_cuoi.json nếu đó KHÔNG phải bản quét, ngược lại None."""
        import fwstore
        try:
            rec = fwstore.doc_nap_cuoi(self.link_dir)
            if not rec:                                        # không có file ở THƯ MỤC NÀY: không rơi về file mặc định của máy
                return None
            ten = fwstore.dang_chay(fwstore.danh_sach(), rec)
            if ten and not fwstore.doc(ten).get("ma_quet"):
                return ten
        except Exception:                                      # noqa: BLE001 - không biết thì để trống, không đoán
            pass
        return None

    # ------------------------------------------------------------------------------ bản xác nhận còn hiệu lực?
    def _xn_hien_hanh(self):
        """Bản xác nhận của bản đồ đang dùng nếu còn khớp (mã khung + mã quét tính lại), ngược lại None."""
        bd = self._ban_do()
        d = self._doc(self._tep_xn(bd["file"]))
        if not d:
            return None, bd
        try:
            khung = self._khung(bd)[0]
            ma_k = xuat_phong.ma_khung(khung)
            kh = d.get("ke_hoach") or {}
            if d.get("ma_khung") != ma_k or xuat_quet.ma_quet(ma_k, kh.get("diem") or []) != d.get("ma_quet"):
                return None, bd
        except QuetLoi:
            return None, bd
        ma_k_h, ma_q_h = xuat_quet.doc_header(self.header_scan)
        if ma_q_h != d["ma_quet"]:
            return None, bd                                    # config_scan.h đã bị ghi đè bởi bản đồ khác
        return d, bd

    def dieu_kien(self, xn=None):
        """(ok, [lý do cụ thể]) cho nút "Xác nhận SCAN"."""
        ly = []
        xn = xn or self._xn_hien_hanh()[0]
        xe = self._xe()
        if self.dang_quet():
            return False, ["Đang SCAN."]
        if xn is None:
            return False, ["Chưa có bản xác nhận còn hiệu lực cho bản đồ đang dùng (bấm SCAN để xác nhận bản đồ)."]
        if xe["room_ma"] is None:
            ly.append("Chưa nghe $EVT,ROOM của xe (xe chưa báo phòng đang nạp).")
        elif xe["room_ma"] != xn["ma_khung"]:
            ly.append("Mã khung trên xe %s KHÁC bản đồ %s: nạp đúng bản firmware quét." % (xe["room_ma"], xn["ma_khung"]))
        cfg = xe["scan_cfg"]
        if cfg is None:
            ly.append("Xe chưa báo $EVT,SCAN_CFG: xe chưa chạy firmware QUÉT (nạp theo lệnh ở trên).")
        elif cfg.get("ma_quet") != xn["ma_quet"]:
            ly.append("Mã quét trên xe %s KHÁC bản xác nhận %s: nạp đúng bản firmware quét." % (cfg.get("ma_quet"), xn["ma_quet"]))
        elif cfg.get("so_vong") != (xn["ke_hoach"] or {}).get("so_vong"):
            ly.append("Số vòng trên xe (%s) khác bản xác nhận (%s)." % (cfg.get("so_vong"), (xn["ke_hoach"] or {}).get("so_vong")))
        if not xe["loc"]:
            ly.append("Xe chưa có pose đặt tay: đặt xe đúng điểm xuất phát rồi dùng khối \"Vị trí thực tế\" của thẻ Điều khiển.")
        if xe["mode"] not in ("IDLE", "DONE"):
            ly.append("Xe đang ở trạng thái %s (cần IDLE hoặc DONE)." % (xe["mode"] or "chưa rõ"))
        ctl = self._ctl()
        if ctl is None:
            ly.append("Điều khiển đang tắt (chế độ giả lập).")
        elif ctl.khoa:
            ly.append("Web đang khoá lệnh chạy: bấm Mở khoá rồi SCAN.")
        return not ly, ly

    # ------------------------------------------------------------------------------ bước 3: bắt đầu
    def _tao_ghi_that(self, csv):
        import cho_pose
        import navconfig
        from localize import CamliveSource
        cfg = self._cfg()
        ch = cho_pose.doc_cau_hinh()
        ghi = khao_sat.GhiKhaoSat(csv, ch["v_mm_s"], ch["w_mrad_s"])
        nguon = CamliveSource(cfg.camlive_url, cfg.image_size)
        nguon.check()
        vong = khao_sat.VongChup(ghi, nguon, khao_sat.BoDoTag(cfg))
        return ghi, vong

    def bat_dau(self, cid):
        with self._lk:
            ok, ly = self.dieu_kien()
            if not ok:
                raise QuetLoi("DIEU_KIEN", " ".join(ly), 409, ly_do=ly)
            xn, bd = self._xn_hien_hanh()
            ctl = self._ctl()
            ngay = time.strftime("%Y-%m-%d", time.localtime(self._dong_ho()))
            csv = str(self.data_dir / ngay / ("khaosat_%s_obs.csv" % time.strftime("%H%M%S", time.localtime(self._dong_ho()))))
            try:
                ghi, vong = self._tao_ghi(csv)
            except Exception as e:                            # noqa: BLE001 - camera / camlive / cấu hình: chưa gửi gì tới xe
                raise QuetLoi("KHONG_GHI", "không bật được bộ ghi ảnh (xe CHƯA nhận lệnh): %s: %s" % (type(e).__name__, e), 503)
            self.ghi, self.vong = ghi, vong
            self.state.tap = self._tap
            res = ctl.client.command("SCAN", "START")
            if not res["ok"]:
                self._dung_ghi()
                raise QuetLoi("NAK", "xe không nhận SCAN START: %s %s" % (res["ma_loi"], res["info"]), 409, ma_xe=res["ma_loi"])
            if vong is not None:
                vong.start()
            self.phien = {"csv": csv, "bat_dau": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(self._dong_ho())),
                          "ma_quet": xn["ma_quet"], "ma_khung": xn["ma_khung"], "ban_do": bd["file"]}
            self.khoi_dong_lai, self.ket_qua = False, None
            self._ghi_json(self._tep_phien(), self.phien)
            ctl.theo_doi(cid)                                  # mất nhịp sống trình duyệt khi xe RUN -> PAUSE một lần
            self.state.note_event("SCAN bắt đầu (mã quét %s), ghi %s" % (xn["ma_quet"], csv))
            return {"ok": True, "phien": self.phien}

    def _tap(self, fr):
        g = self.ghi
        if g is None:
            return
        k = fr.get("kind")
        if k == "ODO":
            g.on_odo(fr["x_mm"], fr["y_mm"], fr["th_mrad"], fr.get("v_mm_s") or 0.0, fr.get("w_mrad_s") or 0.0)
        elif k == "EVT":
            c = fr.get("code")
            if c == "SCAN_DUNG":
                g.on_evt("SCAN_DUNG", fr.get("vong"), fr.get("diem"), fr.get("huong_deg"))
            elif c in ("SCAN_DI", "SCAN_DONE", "SCAN_PAUSE", "SCAN_STOP", "SCAN_ABORT"):
                g.on_evt("SCAN_DONE" if c == "SCAN_DONE" else "SCAN_DI")

    def _dung_ghi(self):
        self.state.tap = None
        v, g = self.vong, self.ghi
        self.vong = self.ghi = None
        if v is not None and v.is_alive():
            v.dung()
        elif g is not None:
            g.dong()

    # ------------------------------------------------------------------------------ bước 4: TAGOK
    def tagok(self, da_doi=(), force=False, neo=()):
        with self._lk:
            if self.phien is None:
                raise QuetLoi("KHONG_SCAN", "Không có phiên SCAN nào đang mở.", 409)
            canh_bao = []
            sc = self.state.scan_now()
            ctl = self._ctl()
            if sc["cfg"] is not None and ctl is not None:         # firmware quét còn trên xe: dừng (idempotent)
                res = ctl.client.command("SCAN", "STOP")
                if not res["ok"] and res["ma_loi"] != "STATE":
                    if not force:
                        raise QuetLoi("KHONG_DUNG", STOP_TIMEOUT_NOTE, 502, ma_xe=res["ma_loi"])
                    canh_bao.append("SCAN STOP không được ACK (%s): đã kết thúc ghi theo ý bạn." % res["ma_loi"])
            self._dung_ghi()
            phien, self.phien = self.phien, None
            self._tep_phien().unlink(missing_ok=True)
            kq = self.phan_tich(phien["csv"], da_doi, neo)
            kq["canh_bao"] = canh_bao + kq["canh_bao"]
            kq["khoi_dong_lai"] = self.khoi_dong_lai
            kq["nap_lai"] = self.nap_lai()
            self.ket_qua, self.khoi_dong_lai = kq, False
            self._che_do = False                                  # TAGOK = ra khỏi chế độ quét
            try:
                self._ghi_json(self._tep_che_do(), {"bat": False, "gio": self._dong_ho()})
            except OSError:
                pass
            if self.state is not None:
                self.state.note_event("TAGOK: đã dừng ghi, phân tích %d dòng" % kq["n_dong"])
            return kq

    def nap_lai(self):
        bd = self._ban_do()
        d = self._doc(self._tep_xn(bd["file"])) or {}
        return xuat_quet.lenh_nap_lai(d.get("ban_truoc"))

    def _csv_hop_le(self, csv):
        p = Path(csv).resolve()
        try:
            p.relative_to(self.data_dir.resolve())
        except ValueError:
            raise QuetLoi("CSV_NGOAI", "chỉ đọc CSV khảo sát trong data/", 400)
        if not re.fullmatch(r"khaosat_\d{6}_obs\.csv", p.name):
            raise QuetLoi("CSV_TEN", "tên tệp không phải khaosat_<giờ>_obs.csv", 400)
        return p

    def phan_tich(self, csv, da_doi=(), neo=()):
        """Phân tích một CSV khảo sát đã ghi -> dict JSON-hoá (bảng theo ID, khối yaml, cảnh báo). CHỈ ĐỌC."""
        p = self._csv_hop_le(csv)
        ids = []
        for v in list(da_doi or [])[:SO_TOI_DA_DA_DOI]:
            try:
                ids.append(int(v))
            except (TypeError, ValueError):
                raise QuetLoi("SAI", "ID tag đã dời phải là số nguyên", 400)
        ids_neo = []
        for v in list(neo or [])[:SO_TOI_DA_DA_DOI]:
            try:
                ids_neo.append(int(v))
            except (TypeError, ValueError):
                raise QuetLoi("SAI", "ID tag neo phải là số nguyên", 400)
        self._cfg()                                   # cấu hình hỏng thì báo ngay, không đẩy sang tiến trình con
        if not p.exists():
            return {"csv": str(p), "n_dong": 0, "bang": [], "yaml": [], "bao_cao": [], "da_doi": ids,
                    "canh_bao": ["Không có dòng nào được ghi (không thấy tag lúc xe dừng, hoặc chưa tới điểm dừng đầu tiên)."],
                    "nghi": [], "troi_odo": None, "loai": {}, "neo": ids_neo, "tin_cay": None}
        return self._phan_tich_fn(str(p), ids, ids_neo)

    # ------------------------------------------------------------------------------ trạng thái cho trang
    def trang_thai(self):
        xn, bd = self._xn_hien_hanh()
        ok, ly = self.dieu_kien(xn)
        d = {"pha": "DANG_QUET" if self.dang_quet() else "NGHI", "khoi_dong_lai": self.khoi_dong_lai,
             "che_do_quet": self.che_do_quet(),
             "ban_do": {"file": bd["file"], "name": bd["name"]}, "da_xac_nhan": xn is not None,
             "xac_nhan": None, "xe": self._xe(), "dieu_kien": {"ok": ok, "ly_do": ly},
             "fw_quet_tren_xe": self.fw_quet_tren_xe(), "ket_qua": self.ket_qua, "nap_lai": None, "buoc": [],
             "phien": self.phien, "tien_do": self.ghi.tien_do() if self.ghi is not None else None}
        if xn is not None:
            d["xac_nhan"] = {k: xn.get(k) for k in ("gio", "ma_khung", "ma_quet", "ten_phong", "ten_ban", "ke_hoach")}
            try:
                khung = self._khung(bd)[0]
                d["buoc"] = xuat_quet.lenh_nap(xn["ten_ban"], xn["ten_phong"], khung, xn["ke_hoach"])
            except QuetLoi:
                pass
        if d["xac_nhan"] or d["fw_quet_tren_xe"] or self.ket_qua or self.phien:
            d["nap_lai"] = self.nap_lai()
        return sach(d)

    def chan_lo_trinh(self):
        """Lý do chặn lộ trình thường (C5), hoặc "" nếu không chặn."""
        if self.fw_quet_tren_xe() and not self.dang_quet():
            return "Firmware QUÉT đang trên xe: nạp lại bản sa bàn trước khi chạy lộ trình thường."
        return ""
