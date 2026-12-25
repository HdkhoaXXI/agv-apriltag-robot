"use strict";
// ===== Màu theo THEME – THUẦN, KHÔNG DOM (test: pi_map/tests/test_theme.py) =====
//
// Quy tắc (yêu cầu người dùng 2026-11-22):
//   · TOÀN BỘ màu là token CSS; map.js / live.js KHÔNG được có một mã màu viết cứng nào
//     (hàng rào: tests/test_theme.py::TestKhongVietCungMau). Mọi màu mặc định nằm ở đây.
//   · Chữ vẽ trên nền (nhãn ô lưới, ID tag, nhãn hình người dùng tự chọn màu) chọn ĐEN hoặc TRẮNG
//     theo độ chói (WCAG 2.1 relative luminance) sao cho tương phản ≥ 4,5:1; chọn bên nào tương
//     phản cao hơn, nên luôn lấy được mức tốt nhất có thể với một nền bất kỳ.

// Token CSS của canvas + màu dự phòng (khi getComputedStyle chưa có giá trị).
var THEME_KEYS = {
    bg: ["--bg", "#f2f4f8"],
    fg: ["--fg", "#14181f"],
    acc: ["--acc", "#3aa0ff"],
    ok: ["--ok", "#3ddc84"],
    bad: ["--bad", "#ff5d5d"],
    warn: ["--warn", "#ffb340"],
    // vùng bản đồ
    area: ["--map-area", "rgba(58,160,255,0.10)"],
    real: ["--map-real", "rgba(120,130,145,0.10)"],
    realEdge: ["--map-real-edge", "#5b6575"],
    wall: ["--map-wall", "#1673c4"],
    boundTemp: ["--map-bound-temp", "#e07c00"],
    room: ["--map-room", "rgba(20,24,31,0.25)"],
    grid: ["--map-grid", "rgba(20,24,31,0.18)"],
    cellBlocked: ["--map-cell-blocked", "rgba(200,60,60,0.22)"],
    cellNoTurn: ["--map-cell-noturn", "rgba(230,170,40,0.22)"],
    cellOk: ["--map-cell-ok", "rgba(60,190,110,0.18)"],
    cellOther: ["--map-cell-other", "rgba(120,130,145,0.12)"],
    locZone: ["--map-loc-zone", "rgba(20,160,180,0.30)"],
    obst: ["--map-obst", "rgba(220,50,50,0.55)"],
    tag: ["--map-tag", "rgba(255,190,40,0.85)"],
    // tô tag theo điểm tin cậy (2026-12-20): đạt / nghi dời / mới; "chưa rõ" dùng chính `tag` (vàng)
    tagDat: ["--map-tag-dat", "rgba(60,190,110,0.85)"],
    tagDoi: ["--map-tag-doi", "rgba(220,60,60,0.85)"],
    tagMoi: ["--map-tag-moi", "rgba(160,100,220,0.85)"],
    tagEdge: ["--map-tag-edge", "rgba(20,24,31,0.65)"],
    tagNormal: ["--map-tag-normal", "#e0245e"],
    origin: ["--map-origin", "#0f9bb5"],
    originFill: ["--map-origin-fill", "rgba(15,155,181,0.25)"],
    shape: ["--map-shape", "rgba(200,60,60,0.85)"],
    shapeFill: ["--map-shape-fill", "rgba(200,60,60,0.25)"],
    draw: ["--map-draw", "#c98f00"],
    // xe chạy LIVE
    trail: ["--live-trail", "rgba(0,170,110,0.65)"],
    car: ["--live-car", "rgba(35,165,85,0.60)"],
    carEdge: ["--live-car-edge", "#15803d"],
    old: ["--live-old", "rgba(130,140,155,0.45)"],
    oldEdge: ["--live-old-edge", "#6b7280"],
    cone: ["--live-cone", "rgba(230,180,0,0.14)"],
    coneEdge: ["--live-cone-edge", "rgba(230,180,0,0.55)"],
    conePose: ["--live-cone-pose", "rgba(0,131,148,0.16)"],          // nón + khung xe + tag của pose ĐANG NHẬP
    conePoseEdge: ["--live-cone-pose-edge", "rgba(0,105,120,0.95)"],
    predOk: ["--live-pred-ok", "#15803d"],
    pred: ["--live-pred", "#c98f00"],
    scan: ["--live-scan", "#7c4dcc"],
    node: ["--live-node", "rgba(40,130,220,0.85)"],
    nodeEdge: ["--live-node-edge", "#0b4f93"],
    target: ["--live-target", "#b8860b"],
    goal: ["--live-goal", "#e2571f"],
    fixSet: ["--live-fix-set", "#1673c4"],
    fixBlend: ["--live-fix-blend", "#4f8f23"],
    fixHold: ["--live-fix-hold", "#6b7280"],
    fixJump: ["--live-fix-jump", "#d32f2f"],
    pickDim: ["--map-pick-dim", "rgba(242,244,248,.72)"],
    pick: ["--map-pick", "#1668c7"],
    oSang: ["--map-o-sang", "#b0008e"],            // ô vừa chọn (o_sang.js)
};

// "#abc" / "#aabbcc" / "rgb(1,2,3)" / "rgba(1,2,3,.5)" -> [r, g, b, a]; không hiểu -> null
function themeParseColor(s) {
    if (!s) return null;
    s = String(s).trim();
    var m = /^#([0-9a-f]{3,8})$/i.exec(s);
    if (m) {
        var h = m[1];
        if (h.length === 3 || h.length === 4)
            h = h.split("").map(function (c) { return c + c; }).join("");
        if (h.length !== 6 && h.length !== 8) return null;
        return [parseInt(h.slice(0, 2), 16), parseInt(h.slice(2, 4), 16), parseInt(h.slice(4, 6), 16),
                h.length === 8 ? parseInt(h.slice(6, 8), 16) / 255 : 1];
    }
    m = /^rgba?\(([^)]+)\)$/i.exec(s);
    if (m) {
        var p = m[1].split(/[,\/\s]+/).filter(function (x) { return x !== ""; });
        if (p.length < 3) return null;
        var v = p.slice(0, 3).map(function (x) {
            return x.indexOf("%") >= 0 ? Math.round(parseFloat(x) * 2.55) : parseFloat(x);
        });
        var a = p.length > 3 ? (p[3].indexOf("%") >= 0 ? parseFloat(p[3]) / 100 : parseFloat(p[3])) : 1;
        if (v.some(isNaN) || isNaN(a)) return null;
        return [v[0], v[1], v[2], a];
    }
    return null;
}

// Màu có alpha đè lên nền đục -> màu đục tương đương
function themeBlendOver(fg, bg) {
    var f = themeParseColor(fg), b = themeParseColor(bg) || [255, 255, 255, 1];
    if (!f) return b;
    var a = f[3];
    return [f[0] * a + b[0] * (1 - a), f[1] * a + b[1] * (1 - a), f[2] * a + b[2] * (1 - a), 1];
}

// Độ chói tương đối WCAG 2.1
function themeLuminance(rgb) {
    var c = rgb.slice(0, 3).map(function (v) {
        v = Math.min(255, Math.max(0, v)) / 255;
        return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4);
    });
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2];
}

function themeContrast(rgb1, rgb2) {
    var a = themeLuminance(rgb1), b = themeLuminance(rgb2);
    return (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
}

var THEME_BLACK = "#000000", THEME_WHITE = "#ffffff";

// [r,g,b,a] -> chuỗi CSS dùng được cho ctx.fillStyle
function themeRgbStr(rgb) {
    var r = Math.round(rgb[0]), g = Math.round(rgb[1]), b = Math.round(rgb[2]);
    var a = rgb.length > 3 ? rgb[3] : 1;
    return a >= 1 ? "rgb(" + r + "," + g + "," + b + ")" : "rgba(" + r + "," + g + "," + b + "," + a + ")";
}

// Chữ ĐEN hay TRẮNG trên nền `bg` (có thể trong suốt, đè lên `under`) – chọn bên tương phản cao hơn.
function themeTextOn(bg, under) {
    var rgb = themeBlendOver(bg, under || THEME_WHITE);
    return themeContrast(rgb, [0, 0, 0]) >= themeContrast(rgb, [255, 255, 255]) ? THEME_BLACK : THEME_WHITE;
}

// Tương phản thật của chữ đã chọn so với nền (để test khẳng định ≥ 4,5:1 ở chỗ dùng được)
function themeTextContrast(bg, under) {
    var rgb = themeBlendOver(bg, under || THEME_WHITE);
    return Math.max(themeContrast(rgb, [0, 0, 0]), themeContrast(rgb, [255, 255, 255]));
}

// Màu bất kỳ -> "#rrggbb" (bỏ alpha) cho <input type="color">
function themeHex(c) {
    var v = themeParseColor(c) || [128, 128, 128, 1];
    return "#" + [0, 1, 2].map(function (i) {
        return ("0" + Math.round(Math.min(255, Math.max(0, v[i]))).toString(16)).slice(-2);
    }).join("");
}

// getVar(tenToken) -> giá trị CSS (chuỗi rỗng = chưa có) -> bảng màu đầy đủ cho canvas
function themeRead(getVar) {
    var out = {};
    for (var k in THEME_KEYS) {
        if (!Object.prototype.hasOwnProperty.call(THEME_KEYS, k)) continue;
        var v = "";
        try { v = (getVar(THEME_KEYS[k][0]) || "").trim(); } catch (e) { v = ""; }
        out[k] = v || THEME_KEYS[k][1];
    }
    return out;
}

// Quy giá trị đã nhớ về theme dùng thật: "light" | "dark" giữ nguyên; mọi giá trị khác
// (chưa chọn, hoặc "auto" của bản trước 2026-12-09) -> theo theme máy đang dùng.
function themePick(nho, heThongToi) {
    if (nho === "light" || nho === "dark") return nho;
    return heThongToi ? "dark" : "light";
}

if (typeof module !== "undefined" && module.exports) {
    module.exports = { themeParseColor: themeParseColor, themeBlendOver: themeBlendOver,
                       themeRgbStr: themeRgbStr, themeHex: themeHex,
                       themeLuminance: themeLuminance, themeContrast: themeContrast,
                       themeTextOn: themeTextOn, themeTextContrast: themeTextContrast,
                       themeRead: themeRead, themePick: themePick, THEME_KEYS: THEME_KEYS };
}
