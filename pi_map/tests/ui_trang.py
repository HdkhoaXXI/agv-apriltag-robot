# -*- coding: utf-8 -*-
"""Trang AGV Map với dữ liệu giả để đo bố cục (docs/UI_GUIDE.md). Thư mục tạm; không socket, không camera thật."""
import contextlib
import json
import pathlib
import shutil
import tempfile
import threading

import app as webapp
import agv_state
import ctl_watch
import live_state
import map_store
import v4l2_cfg


class ClientGia:
    """Thay `esp_ctl.EspCtl`: không mở gì cả."""

    def command(self, name, *args):
        return {"ok": False, "ma_loi": "KHONG_NOI", "info": "gia", "seq": 0, "da_gui": False}

    set_pose = command


@contextlib.contextmanager
def ung_dung():
    t = pathlib.Path(tempfile.mkdtemp(prefix="uimap_"))
    luu = []

    def gan(obj, ten, moi):
        luu.append((obj, ten, getattr(obj, ten)))
        setattr(obj, ten, moi)
    state = live_state.LiveState()
    for k in ({"kind": "STA", "mode": "PAUSE", "loc": 2},
              {"kind": "ODO", "x_mm": -1500, "y_mm": -1577, "th_mrad": -3141}):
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
    gan(webapp, "THONG_KE", None)
    gan(webapp, "TAG_ACK_DIR", str(t))
    gan(webapp, "STATE", state)
    gan(webapp, "CTL", ctl_watch.Deadman(ClientGia(), state))
    gan(webapp, "LISTENER", None)
    dung = threading.Event()

    def nhip():                                           # khung còn mới -> không hiện băng "MẤT LIÊN KẾT"
        while not dung.wait(0.2):
            state.apply({"kind": "ODO", "x_mm": -1500, "y_mm": -1577, "th_mrad": -3141})
            state.apply({"kind": "STA", "mode": "PAUSE", "loc": 2})
    threading.Thread(target=nhip, daemon=True).start()
    gan(webapp, "V4L2", v4l2_cfg.make_monitor(sim=True, folder=str(t / "v4l2")))
    gan(webapp, "V4L2_NAP", None)
    gan(webapp, "ctl_ip_ok", lambda ip: True)
    gan(webapp, "PHONG_FILE", str(t / "config_room.h"))              # không đọc / ghi file thật
    gan(webapp, "KHO_FW", str(t / "kho"))
    ngay = t / "data" / "2026-12-04"
    ngay.mkdir(parents=True)
    (ngay / "vi_tri_thuc.csv").write_text(
        "x_that,y_that,th_that,x_web,y_web,th_web,cam_xe_x,cam_xe_y,cam_xe_yaw,tag_dung,dist_m\n"
        "0,0,0,1500,1500,-179.9,-1500,-1500,179.9,4 5,1.9\n0,0,0,3,3,1,2,2,1,7,0.9\n", encoding="utf-8")
    try:
        c = webapp.app.test_client()
        for i, j in [(1, 1), (9, 6), (5, 5), (1, 6)] * 3:
            c.post("/api/ctl/points", json={"cid": "ui", "i": i, "j": j})
        yield webapp.app
    finally:
        dung.set()
        for obj, ten, cu in reversed(luu):
            setattr(obj, ten, cu)
        shutil.rmtree(t, ignore_errors=True)


# mở một thẻ và bung mọi phần ẩn của nó
MO_THE = """(function (p) {
  setPanel(p, false);
  const g = document.querySelector('.panel[data-panel="' + p + '"]');
  g.querySelectorAll('.lop-list li').forEach(li => li.classList.add('mo'));
  g.querySelectorAll('#xe-kieu, #xe-cn, #xe-dg, #ctl-vong-row, #ctl-pose-xn, #vtt-xn, #vtt-goc-hang, #ctl-pose-goc-hang, #vtt-kq-dat, #ctl-vat, #vtt-canh, #tk-nhap-btns, #tk-dinh-row')
   .forEach(e => { e.hidden = false; });
  g.querySelectorAll('details').forEach(d => { d.open = true; });
  // thẻ Bản đồ: mở trình sửa để đo bảng nhập số (kèm một dòng đỏ), đo xong thoát ở thẻ sau
  if (typeof tkNhap !== 'undefined' && mapData) {
    if (p === 'map' && !tkNhap) { mapData.readonly = false; tkSua(); tkbApDung('tuong', 'dai', 0, 0); }
    else if (p !== 'map' && tkNhap) tkNap();
  }
  // "Thông tin tag": đổ đủ mọi tag vào bảng (nội dung dài nhất) bằng đúng hàm của trang
  if (p === 'tag' && typeof tagHien === 'function') tagHien(((TAGS && TAGS.tags) || []).map(t => 'g' + t.id));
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
