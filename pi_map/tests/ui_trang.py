# -*- coding: utf-8 -*-
"""Trang AGV Map với dữ liệu giả để đo bố cục (docs/UI_GUIDE.md). Thư mục tạm; không socket, không camera thật."""
import contextlib
import json
import pathlib
import shutil
import tempfile
import threading
import time

import app as webapp
import agv_state
import ctl_watch
import live_state
import quyen_lai
import map_store
import quyen_thu
import v4l2_cfg


class ClientGia:
    """Thay `esp_ctl.EspCtl`: không mở gì cả."""

    def command(self, name, *args):
        return {"ok": False, "ma_loi": "KHONG_NOI", "info": "gia", "seq": 0, "da_gui": False}

    set_pose = set_v = set_vmax = set_quay = set_gia_toc = command


class QuyenGia(quyen_lai.QuyenLai):
    """Trang đang mở được cấp quyền ngay khi nối luồng live, không hết hạn, không bắt tải lại trang (lan rỗng)."""

    def __init__(self):
        super().__init__(clock=lambda: 0.0)

    def mo_sse(self, cid, trang):
        super().mo_sse(cid, trang)
        self._nguoi = None
        self.xin(cid, "Máy thử", "127.0.0.1", trang)

    def xem(self, cid="", duoc_phep=True):
        d = super().xem(cid, duoc_phep)
        if "lan" in d:
            d["lan"] = ""
        return d


@contextlib.contextmanager
def ung_dung(quyen=None, xe=(-1500, -1577, -3141), nhip_xe=True):
    """`quyen`: bộ giữ quyền dùng cho trang (mặc định: trang đang mở là người lái). `xe` = x mm, y mm, θ mrad.
    `nhip_xe=False`: người gọi tự phát khung $ODO."""
    t = pathlib.Path(tempfile.mkdtemp(prefix="uimap_"))
    luu = []

    def gan(obj, ten, moi):
        luu.append((obj, ten, getattr(obj, ten)))
        setattr(obj, ten, moi)
    state = live_state.LiveState()
    for k in ({"kind": "STA", "mode": "PAUSE", "loc": 2},
              {"kind": "ODO", "x_mm": xe[0], "y_mm": xe[1], "th_mrad": xe[2], "v_mm_s": 0, "w_mrad_s": 0}):
        state.apply(k)
    for i in range(12):
        state.note_event(f"Sự kiện thử rất dài số {i}: Đặt pose (-1522, -1577, -180.0°) → (-1135, -875, 180°)", i % 3 == 0)
    gan(agv_state, "PHIEN_FILE", t / "phien.json")
    gan(agv_state, "STATUS_FILE", t / "status.json")
    (t / "phien.json").write_text('{"state": "CHAY_XE"}', encoding="utf-8")          # không hiện băng "chưa khởi động"
    gan(map_store, "USER_DIR", t / "maps")
    gan(webapp, "DATA_DIR", t / "data")
    gan(webapp, "POSE_DIR", str(t))
    shutil.copy(pathlib.Path(webapp.__file__).parent / "cho_on_dinh.json", t / "cho.json")
    gan(webapp, "CHO_FILE", t / "cho.json")
    gan(webapp, "TAG_ACK_DIR", str(t))
    gan(webapp, "STATE", state)
    gan(webapp, "CTL", ctl_watch.Deadman(ClientGia(), state))
    gan(webapp, "LISTENER", None)
    gan(webapp, "QUYEN", webapp.QUYEN)
    dung = threading.Event()

    def nhip():                                           # khung còn mới -> không hiện băng "MẤT LIÊN KẾT"
        while not dung.wait(0.2):
            state.apply({"kind": "ODO", "x_mm": xe[0], "y_mm": xe[1], "th_mrad": xe[2], "v_mm_s": 0, "w_mrad_s": 0})
            state.apply({"kind": "STA", "mode": "PAUSE", "loc": 2})
    if nhip_xe:
        threading.Thread(target=nhip, daemon=True).start()
    gan(webapp, "V4L2", v4l2_cfg.make_monitor(sim=True, folder=str(t / "v4l2")))
    gan(webapp, "V4L2_NAP", None)
    gan(webapp, "ctl_ip_ok", lambda ip: True)
    gan(webapp, "PHONG_FILE", str(t / "config_room.h"))              # không đọc / ghi file thật
    gan(webapp, "KHO_FW", str(t / "kho"))
    gio = time.time() + 3600                                         # nhãn dài nhất dưới nút POSE
    (t / "pose_tk.json").write_text(json.dumps({"t": gio, "ngung": "", "thay": [], "pose": {
        "t": gio, "x_mm": -1005, "y_mm": -692, "yaw_deg": -157.4, "tags": [[12, 2.49], [11, 2.39]]}}), encoding="utf-8")
    ngay = t / "data" / "2026-12-04"
    ngay.mkdir(parents=True)
    (ngay / "vi_tri_thuc.csv").write_text(
        "x_that,y_that,th_that,x_web,y_web,th_web,cam_xe_x,cam_xe_y,cam_xe_yaw,tag_dung,dist_m\n"
        "0,0,0,1500,1500,-179.9,-1500,-1500,179.9,4 5,1.9\n0,0,0,3,3,1,2,2,1,7,0.9\n", encoding="utf-8")
    try:
        c = quyen_thu.may("ui")
        for i, j in [(1, 1), (9, 6), (5, 5), (1, 6)] * 3:
            c.post("/api/ctl/points", json={"cid": "ui", "i": i, "j": j})
        webapp.QUYEN = quyen or QuyenGia()
        yield webapp.app
    finally:
        dung.set()
        for obj, ten, cu in reversed(luu):
            setattr(obj, ten, cu)
        shutil.rmtree(t, ignore_errors=True)


# dữ liệu giả cho mục "Lộ trình dò tag" (dài nhất có thể: 4 hướng, lỗi tại chỗ, gợi ý, đoạn đỏ)
QUET_PV_GIA = """window.QUET_PV_GIA = (function () {
  const o = (i, j, h) => ({ i, j, huong: h, x_mm: -1510 + 250 * i + 125, y_mm: -1000 + 250 * j + 125 });
  const doan = [], dem = [2, 2, 1, 0, 2, 2, 2, 1];
  for (let k = 0; k < 8; k++) {
    const n = dem[k], y = -1577 + k * 250;
    doan.push({ x1: 1355, y1: y, x2: 1355, y2: y + 250, n,
                mau: n >= 2 ? 'xanh' : (n ? 'vang' : 'do') });
  }
  return {
    ok: true, ban_do: { file: 'p.json', name: 'Phòng thử mặc định' },
    phong: { ten: 'phong_thu_mac_dinh', ten_goi_y: 'phong_thu_mac_dinh', da_xuat: true },
    ma_khung: '5b819dc3', so_hinh: 1, tuong: [[-1522, -1577], [1355, -1577], [1355, 1805], [-1522, 1805]],
    bao: { x_min_mm: -1510, x_max_mm: 1240, y_min_mm: -2250, y_max_mm: 1750 }, hinh_cam: [],
    ke_hoach: { diem: [o(5, 2, []), o(6, 3, [0, 45, 90]), o(4, 3, [90, 135, 180]),
                       o(9, 6, [180, -135, -90, 170]), o(6, 1, [-90, -45, 0]), o(5, 2, [])],
                so_vong: 2, dung_ms: 3000 },
    ma_quet: 'aaaa0001',
    loi: ['điểm 3: ô (9;6) quá sát tường, xe không quay tại chỗ được theo luật firmware'],
    loi_diem: { '3': ['ô (9;6) quá sát tường, xe không quay tại chỗ được theo luật firmware'] },
    canh_bao: ['Phủ tường 75 % chu vi từ >= 2 điểm; còn 1 đoạn chưa quét, 2 đoạn chỉ 1 điểm.',
                'Góc phạm luật firmware (lề tường / khoảng quay / ô chặn): ô 9;6 – sửa tay hoặc giảm cạnh hình vuông (đang 1 ô).'],
    chi_tiet: [{}, { '0': [0, 1, 4], '45': [], '90': [2] }, { '90': [2] }, {}, {}, {}],
    o_canh: 1, goc_quet: { tong_deg: 316.6, ho: [[-157, -113]] },
    camera: { x_mm: 126, y_mm: 0, yaw_deg: 0, fov_x_deg: 46.6, d_min_mm: 500, d_max_mm: 2500 },
    doan,
    phu_tuong: { dai_mm: 2000, phan_tram: 75, phan_tram_1: 87.5, n_do: 1, n_vang: 2, n_xanh: 5, dai_do_mm: 250 },
    goi_y: [{ i: 6, j: 5, huong: 45, n_moi: 2 }, { i: 3, j: 1, huong: -90, n_moi: 1 }],
    uoc_luong_s: 196,
  };
})(); 'ok'"""

# mở một thẻ và bung mọi phần ẩn của nó
MO_THE = """(function (p) {
  setPanel(p, false);
  const g = document.querySelector('.panel[data-panel="' + p + '"]');
  g.querySelectorAll('.lop-list li').forEach(li => li.classList.add('mo'));
  g.querySelectorAll('#xe-kieu, #non-kieu, #xe-cn, #xe-dg, #ctl-vong-row, #ctl-vat, #vtt-canh, #tk-nhap-btns, #tk-dinh-row')
   .forEach(e => { e.hidden = false; });
  g.querySelectorAll('details').forEach(d => { d.open = true; });
  if (p === 'ctl') {                             // đặt pose ở bước 3, chú thích dài nhất
    ctlPoseWhy = () => ''; vttXe = null; vttMo = true; vttCach = 'cam'; vttBuoc = 2;
    vttTkChu = 'ID2 2,49 m, ID11 2,39 m, ID12 2,61 m'; vttTLay = Date.now() + 1e7;
    vttDien(-1005, -692, -157.4, 'camera tham khảo');
  }
  // thẻ Bản đồ: mở trình sửa để đo bảng nhập số (kèm một dòng đỏ), đo xong thoát ở thẻ sau
  if (typeof tkNhap !== 'undefined' && mapData) {
    if (p === 'map' && !tkNhap) { mapData.readonly = false; tkSua(); tkbApDung('tuong', 'dai', 0, 0); }
    else if (p !== 'map' && tkNhap) tkNap();
  }
  // "Thông tin tag": đổ đủ mọi tag vào bảng (nội dung dài nhất) bằng đúng hàm của trang
  if (p === 'tag' && typeof tagHien === 'function') tagHien(((TAGS && TAGS.tags) || []).map(t => 'g' + t.id));
  // mục "Lộ trình dò tag": dựng khung sửa điểm bằng dữ liệu giả (máy chủ ở đây không có bản đồ phòng)
  if (p === 'ctl' && typeof qSuaDiem === 'function' && !qEdHienTai) {
    qEdHienTai = qSuaDiem(QUET_PV_GIA);
    qLoThan().replaceChildren(qEdHienTai.el);
    qLoVe();
  }
  // đo mục "Lộ trình dò tag" như lúc đang ở chế độ quét (ngoài chế độ, qKhoaUi để nó inert)
  if (p === 'ctl') { const d = document.getElementById('quet-lo-nhom'); if (d) d.inert = false; }
})(%s); 'ok'"""

# dữ liệu live dài nhất có thể (dùng đúng hàm của trang)
DAI = """(function () {
  if (liveSrc) { liveSrc.close(); liveSrc = null; }
  stopPoll();
  const d = JSON.parse(JSON.stringify(live));
  d.pose = Object.assign(d.pose || {}, { x_mm: -1522, y_mm: -1577, th_mrad: -3141, age_s: 0 });
  d.sta = Object.assign(d.sta || {}, { mode: 'PAUSE', age_s: 0 });
  d.pause_why = 'POSE_JUMP';
  d.canh_vung = 'Pose (-1522, -1577) ngoài vùng ESP cho chạy';
  d.vat = { n: 0, ban_do: 'x', canh: 'Vật cản: không có đường ra khỏi ô (10, 7) bị chặn tới ô (9, 6) của mốc z' };
  onLive(d);
})(); 'ok'"""
