"use strict";
// ===== Toán KHUNG NHÌN bản đồ – THUẦN, KHÔNG DOM (test được bằng V8: pi_map/tests/test_viewmath.py) =====
//
// Khung nhìn: view = {scale, panX, panY, w, h}
//   · scale = px / mm (px = pixel CSS, KHÔNG phải pixel thiết bị)
//   · panX, panY = toạ độ bản đồ (mm) ứng với TÂM khung nhìn
//   · w, h = kích thước khung nhìn theo px CSS
//
// LỖI CŨ (sửa 2026-11-22): map.js trộn pixel CSS với pixel thiết bị (`canvas.width` đã nhân
// devicePixelRatio) nên mỗi lần lăn chuột panX bị dịch thêm (w/2)·(1 − 1/dpr)/scale; zoom vài lần là
// bản đồ bay khỏi khung và toạ độ chuột nhảy lên hàng trăm nghìn mm. Mọi phép đổi toạ độ giờ chỉ
// dùng px CSS, và nằm ở ĐÚNG MỘT chỗ là file này.

var VIEW_SCALE_MIN = 0.01;      // px/mm – xa nhất (~ nhìn 100 m ngang màn hình)
var VIEW_SCALE_MAX = 4.0;       // px/mm – gần nhất (1 mm = 4 px)
var VIEW_PAN_SLACK_MM = 1500;   // kéo ra ngoài biên bản đồ nhiều nhất 1,5 m (không để mất bản đồ)

function viewClampScale(s) {
    if (!isFinite(s) || s <= 0) return VIEW_SCALE_MIN;
    return Math.max(VIEW_SCALE_MIN, Math.min(VIEW_SCALE_MAX, s));
}

// mm -> px CSS (y đảo: canvas y tăng xuống, bản đồ y tăng lên)
function viewMmToPx(view, x_mm, y_mm) {
    return [(x_mm - view.panX) * view.scale + view.w / 2,
            -(y_mm - view.panY) * view.scale + view.h / 2];
}

// px CSS -> mm
function viewPxToMm(view, px, py) {
    return [(px - view.w / 2) / view.scale + view.panX,
            -(py - view.h / 2) / view.scale + view.panY];
}

// Zoom QUANH CON TRỎ: điểm bản đồ dưới con trỏ phải đứng yên tại (px, py).
function viewZoomAt(view, px, py, factor) {
    var p = viewPxToMm(view, px, py);
    var s = viewClampScale(view.scale * factor);
    return { scale: s,
             panX: p[0] - (px - view.w / 2) / s,
             panY: p[1] + (py - view.h / 2) / s,
             w: view.w, h: view.h };
}

// Kéo chuột: dịch đi (dpx, dpy) pixel so với lúc bấm (view0 = khung nhìn lúc bấm).
function viewPanBy(view0, dpx, dpy) {
    return { scale: view0.scale, w: view0.w, h: view0.h,
             panX: view0.panX - dpx / view0.scale,
             panY: view0.panY + dpy / view0.scale };
}

function viewCenterOn(view, x_mm, y_mm) {
    return { scale: view.scale, w: view.w, h: view.h, panX: x_mm, panY: y_mm };
}

// Vừa cả phòng: hộp [x_min..x_max] × [y_min..y_max] (mm) + lề pad_mm mỗi phía.
function viewFitBounds(view, box, pad_mm) {
    var pad = pad_mm === undefined ? 200 : pad_mm;
    var x0 = Math.min(box.x_min_mm, box.x_max_mm) - pad, x1 = Math.max(box.x_min_mm, box.x_max_mm) + pad;
    var y0 = Math.min(box.y_min_mm, box.y_max_mm) - pad, y1 = Math.max(box.y_min_mm, box.y_max_mm) + pad;
    var dx = Math.max(1, x1 - x0), dy = Math.max(1, y1 - y0);
    var w = Math.max(1, view.w), h = Math.max(1, view.h);
    return { scale: viewClampScale(Math.min(w / dx, h / dy)),
             panX: (x0 + x1) / 2, panY: (y0 + y1) / 2, w: view.w, h: view.h };
}

// Chặn kéo/zoom làm MẤT bản đồ: tâm khung nhìn không ra ngoài biên quá VIEW_PAN_SLACK_MM.
function viewClampPan(view, box, slack_mm) {
    if (!box) return view;
    var sl = slack_mm === undefined ? VIEW_PAN_SLACK_MM : slack_mm;
    var x0 = Math.min(box.x_min_mm, box.x_max_mm) - sl, x1 = Math.max(box.x_min_mm, box.x_max_mm) + sl;
    var y0 = Math.min(box.y_min_mm, box.y_max_mm) - sl, y1 = Math.max(box.y_min_mm, box.y_max_mm) + sl;
    return { scale: view.scale, w: view.w, h: view.h,
             panX: Math.max(x0, Math.min(x1, view.panX)),
             panY: Math.max(y0, Math.min(y1, view.panY)) };
}

// Trạng thái liên kết CHỈ theo TUỔI KHUNG LIVE (không lấy từ status.json – yêu cầu 2026-11-22).
//   age_s = frame_age_s của /api/live (null = chưa có khung nào)
//   -> {ok, mat, text, cls}
function viewLinkState(age_s, sim, max_age_s) {
    var lim = max_age_s === undefined ? 1.0 : max_age_s;
    var nhan = sim ? "SIM" : "ESP";
    if (age_s === null || age_s === undefined)
        return { ok: false, mat: true, cls: "cho",
                 text: nhan + " – chưa có khung nào" + (sim ? " giả lập" : "") };
    if (age_s > lim)
        return { ok: false, mat: true, cls: "mat",
                 text: nhan + " – MẤT KHUNG " + age_s.toFixed(1) + " s" +
                       (sim ? "" : " (thử nối lại mỗi 2 s)") };
    return { ok: true, mat: false, cls: "ok", text: nhan + " – khung " + age_s.toFixed(1) + " s" };
}

if (typeof module !== "undefined" && module.exports) {
    module.exports = { viewClampScale: viewClampScale, viewMmToPx: viewMmToPx, viewPxToMm: viewPxToMm,
                       viewZoomAt: viewZoomAt, viewPanBy: viewPanBy, viewCenterOn: viewCenterOn,
                       viewFitBounds: viewFitBounds, viewClampPan: viewClampPan,
                       viewLinkState: viewLinkState };
}
