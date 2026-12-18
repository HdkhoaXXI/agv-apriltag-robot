"use strict";
// ===== Vẽ biểu tượng của sprite lên CANVAS (dùng chung đúng đường path với <use>) =====
// Sprite `static/icons.svg` được nhúng thẳng trong trang; ở đây chỉ đọc thuộc tính `d` của các
// <path> trong <symbol> rồi dựng Path2D. Nhờ vậy biểu tượng trên canvas (cờ đích, gốc (0,0), khoá ở
// góc hình, mũi tên POSE_FIX) luôn cùng phong cách với biểu tượng trong giao diện.
//
// Thiếu sprite hoặc trình duyệt không có Path2D -> trả null và nơi gọi tự bỏ qua (không vẽ gì,
// không bao giờ ném lỗi).

var ICON_GRID = 24;            // lưới của sprite
var ICON_STROKE = 1.75;        // độ dày nét trong sprite
var _iconCache = {};

function iconPaths(id) {
    if (Object.prototype.hasOwnProperty.call(_iconCache, id)) return _iconCache[id];
    var ra = null;
    try {
        var sym = document.getElementById(id);
        if (sym && typeof Path2D === "function" && sym.querySelectorAll) {
            var ds = [];
            var ps = sym.querySelectorAll("path");
            for (var i = 0; i < ps.length; i++) {
                var d = ps[i].getAttribute("d");
                if (d) ds.push(new Path2D(d));
            }
            if (ds.length) ra = ds;
        }
    } catch (e) {
        ra = null;
    }
    _iconCache[id] = ra;
    return ra;
}

// Vẽ biểu tượng `id` vào canvas: tâm (cx, cy) px, cỡ `px` px, màu `mau`, xoay `goc` rad.
// Trả true nếu vẽ được.
function drawIcon(ctx, id, cx, cy, px, mau, goc) {
    var ps = iconPaths(id);
    if (!ps) return false;
    var k = px / ICON_GRID;
    ctx.save();
    ctx.translate(cx, cy);
    if (goc) ctx.rotate(goc);
    ctx.scale(k, k);
    ctx.translate(-ICON_GRID / 2, -ICON_GRID / 2);
    ctx.strokeStyle = mau;
    ctx.lineWidth = ICON_STROKE;
    ctx.lineCap = "round";
    ctx.lineJoin = "round";
    for (var i = 0; i < ps.length; i++) ctx.stroke(ps[i]);
    ctx.restore();
    return true;
}

// Đổi biểu tượng của một nút: iconSet(nut, "i-unlock")
function iconSet(el, id) {
    if (!el || !el.querySelector) return;
    var u = el.querySelector("use");
    if (!u) return;
    if (u.setAttribute) u.setAttribute("href", "#" + id);
}

if (typeof module !== "undefined" && module.exports) {
    module.exports = { iconPaths: iconPaths, drawIcon: drawIcon, iconSet: iconSet,
                       ICON_GRID: ICON_GRID };
}
