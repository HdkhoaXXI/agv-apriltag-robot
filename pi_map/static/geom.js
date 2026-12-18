"use strict";
// ===== Hình học cho thẻ VẼ – THUẦN, KHÔNG DOM (test: pi_map/tests/test_geom.py) =====
// Toạ độ vào/ra đều là mm của bản đồ; ngưỡng "gần" tính bằng pixel màn hình nên cần `scale` (px/mm).

var GEOM_EPS = 1e-9;

function geomDist(a, b) { return Math.hypot(b[0] - a[0], b[1] - a[1]); }

// Giao điểm 2 ĐOẠN thẳng ab và cd -> [x, y] hoặc null.
//   · cắt chéo: trả giao điểm;
//   · song song / trùng nhau (kể cả chồng một đoạn): trả null (không có MỘT giao điểm xác định);
//   · chạm đầu mút (t hoặc u = 0 / 1): CÓ tính, trả đúng điểm chạm.
function geomSegInt(a, b, c, d) {
    var r = [b[0] - a[0], b[1] - a[1]], s = [d[0] - c[0], d[1] - c[1]];
    var den = r[0] * s[1] - r[1] * s[0];
    if (Math.abs(den) < GEOM_EPS) return null;                 // song song hoặc trùng
    var t = ((c[0] - a[0]) * s[1] - (c[1] - a[1]) * s[0]) / den;
    var u = ((c[0] - a[0]) * r[1] - (c[1] - a[1]) * r[0]) / den;
    if (t < -GEOM_EPS || t > 1 + GEOM_EPS || u < -GEOM_EPS || u > 1 + GEOM_EPS) return null;
    return [a[0] + t * r[0], a[1] + t * r[1]];
}

// Thêm MỘT điểm vào đa giác đang vẽ.
//   points = các điểm đã chốt (>= 1), p = điểm vừa bấm, scale = px/mm, closePx = ngưỡng "gần điểm đầu".
// Trả {points, closed, vi_sao}:
//   · "diem_dau": bấm gần điểm đầu (<= closePx px màn hình) -> khép, giữ nguyên các điểm;
//   · "tu_cat": đoạn mới cắt một đoạn CŨ của chính hình đang vẽ -> khép NGAY tại giao điểm,
//     bỏ phần đuôi thừa (các điểm trước giao điểm) -> đa giác kín [X, p_{i+1}, …, p_n];
//   · "" : chỉ thêm điểm, chưa khép.
function geomPolyAdd(points, p, scale, closePx) {
    var pts = points.map(function (q) { return [q[0], q[1]]; });
    var lim = (closePx === undefined ? 10 : closePx) / (scale > 0 ? scale : 1);     // px -> mm
    if (pts.length >= 3 && geomDist(pts[0], p) <= lim)
        return { points: pts, closed: true, vi_sao: "diem_dau" };

    var n = pts.length - 1;                        // chỉ số điểm cuối đã chốt
    var tot = null;                                // giao điểm gần điểm cuối nhất (t nhỏ nhất)
    for (var i = 0; i + 1 <= n - 1; i++) {         // bỏ đoạn kề (p_{n-1}, p_n) vì luôn chạm ở p_n
        var x = geomSegInt(pts[n], p, pts[i], pts[i + 1]);
        if (!x) continue;
        var t = geomDist(pts[n], x);
        if (tot === null || t < tot.t) tot = { t: t, i: i, x: x };
    }
    if (tot !== null) {
        var ra = [tot.x].concat(pts.slice(tot.i + 1));
        return { points: ra, closed: true, vi_sao: "tu_cat" };
    }
    pts.push([p[0], p[1]]);
    return { points: pts, closed: false, vi_sao: "" };
}

// ---------------------------------------------------------------- QUẦNG CHỌN (hình đang chọn)
// Hình đang chọn KHÔNG đổi màu; thay vào đó vẽ thêm một lớp "quầng" nằm DƯỚI hình gốc: cùng hình
// dạng, cùng màu / kiểu nét, mờ 50 %, LỚN HƠN 10 %. Để còn thấy được khi thu nhỏ, quầng phải lệch
// ra ngoài hình gốc ít nhất `minPx` pixel MÀN HÌNH -> lấy giá trị LỚN HƠN giữa 10 % và minPx.
// Quầng chỉ để hiển thị: không lưu vào file bản đồ, không ảnh hưởng hit-test.

var GEOM_HALO_PCT = 0.10;        // 10 %
var GEOM_HALO_MIN_PX = 6;        // tối thiểu 6 px màn hình

// Trọng tâm = TRUNG BÌNH CÁC ĐỈNH (hình vuông cho đúng tâm; đa giác cho điểm giữa các đỉnh)
function geomCentroid(points) {
    var sx = 0, sy = 0;
    for (var i = 0; i < points.length; i++) { sx += points[i][0]; sy += points[i][1]; }
    return [sx / points.length, sy / points.length];
}

// Khoảng cách từ p tới ĐOẠN ab
function geomDistSeg(p, a, b) {
    var dx = b[0] - a[0], dy = b[1] - a[1];
    var l2 = dx * dx + dy * dy;
    if (l2 < GEOM_EPS) return geomDist(p, a);
    var t = Math.max(0, Math.min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / l2));
    return geomDist(p, [a[0] + t * dx, a[1] + t * dy]);
}

// Khoảng cách NGẮN NHẤT từ trọng tâm tới viền hình (mm) – chỗ quầng "mỏng" nhất
function geomInradius(points, closed) {
    var c = geomCentroid(points), r = null;
    var n = points.length;
    for (var i = 0; i + 1 < n; i++) {
        var d = geomDistSeg(c, points[i], points[i + 1]);
        if (r === null || d < r) r = d;
    }
    if (closed && n >= 3) {
        var d2 = geomDistSeg(c, points[n - 1], points[0]);
        if (r === null || d2 < r) r = d2;
    }
    if (r === null) r = 0;
    return r;
}

// Hệ số phóng của quầng: max(1 + pct, 1 + minPx_mm / r) với r = khoảng cách trọng tâm -> viền
function geomHaloFactor(points, closed, scale, minPx, pct) {
    var p = pct === undefined ? GEOM_HALO_PCT : pct;
    var mp = minPx === undefined ? GEOM_HALO_MIN_PX : minPx;
    var sc = scale > 0 ? scale : 1;
    var r = geomInradius(points, closed);
    var f = 1 + p;
    if (r > GEOM_EPS) f = Math.max(f, 1 + (mp / sc) / r);
    return f;
}

// Hình vuông / đa giác kín: phóng quanh trọng tâm
function geomHaloPoints(points, closed, scale, minPx, pct) {
    var f = geomHaloFactor(points, closed, scale, minPx, pct);
    var c = geomCentroid(points);
    return points.map(function (q) {
        return [c[0] + (q[0] - c[0]) * f, c[1] + (q[1] - c[1]) * f];
    });
}

// Đoạn thẳng / gấp khúc hở: cùng đường, chỉ dày hơn. Mỗi bên phải phình ra >= minPx
// -> độ dày quầng = max(day * (1 + pct), day + 2 * minPx_mm)
function geomHaloWidth(width_mm, scale, minPx, pct) {
    var p = pct === undefined ? GEOM_HALO_PCT : pct;
    var mp = minPx === undefined ? GEOM_HALO_MIN_PX : minPx;
    var sc = scale > 0 ? scale : 1;
    var w = Math.max(0, width_mm || 0);
    return Math.max(w * (1 + p), w + 2 * mp / sc);
}

// Giữ Shift khi kéo "Hình vuông": ép thành ô vuông đúng (giữ hướng kéo).
function geomSquare(a, b) {
    var dx = b[0] - a[0], dy = b[1] - a[1];
    var m = Math.max(Math.abs(dx), Math.abs(dy));
    return [a[0] + (dx < 0 ? -m : m), a[1] + (dy < 0 ? -m : m)];
}

// Nón nhìn của camera cắt bởi TƯỜNG: đa giác [[x, y], ...] (hoặc chữ nhật {x_min_mm, x_max_mm, y_min_mm, y_max_mm}).
// apex = [x, y] tâm camera; heading = hướng nhìn, half = nửa góc nhìn ngang (rad, 0 < half < pi/2).
// Trả đa giác [apex, điểm chạm tia TRÁI, ... góc tường nhìn thấy giữa hai tia (trái -> phải) ..., điểm chạm tia
// PHẢI], hoặc null nếu camera nằm ngoài phòng / dữ liệu không dùng được.
function geomCone(apex, heading, half, box) {
    var x = apex[0], y = apex[1];
    if (!box || !isFinite(x + y + heading) || !(half > 0 && half < Math.PI / 2)) return null;
    var t = Array.isArray(box) ? box : [[box.x_min_mm, box.y_min_mm], [box.x_max_mm, box.y_min_mm],
                                        [box.x_max_mm, box.y_max_mm], [box.x_min_mm, box.y_max_mm]];
    var canh = t.map(function (p, k) { return [p, t[(k + 1) % t.length]]; });
    var trong = false;
    for (var k = 0; k < canh.length; k++) {
        var a = canh[k][0], b = canh[k][1];
        if (geomDistSeg(apex, a, b) <= 1e-6) { trong = true; break; }          // đứng đúng trên tường
        if ((a[1] > y) !== (b[1] > y) && x < a[0] + (y - a[1]) * (b[0] - a[0]) / (b[1] - a[1])) trong = !trong;
    }
    if (!trong) return null;
    function cham(g) {                                  // tia từ apex theo góc g chạm tường đầu tiên
        var dx = Math.cos(g), dy = Math.sin(g), gan = Infinity;
        canh.forEach(function (c) {
            var ex = c[1][0] - c[0][0], ey = c[1][1] - c[0][1], d = dx * ey - dy * ex;
            if (Math.abs(d) < 1e-12) return;
            var s = ((c[0][0] - x) * ey - (c[0][1] - y) * ex) / d, u = ((c[0][0] - x) * dy - (c[0][1] - y) * dx) / d;
            if (s >= -1e-7 && s < gan && u >= -1e-9 && u <= 1 + 1e-9) gan = Math.max(0, s);
        });
        if (gan === Infinity) gan = 0;
        return [x + gan * dx, y + gan * dy];
    }
    var giua = [];
    t.forEach(function (g) {
        var d = Math.atan2(g[1] - y, g[0] - x) - heading;
        d = Math.atan2(Math.sin(d), Math.cos(d));       // góc lệch so với hướng nhìn, (-pi, pi]
        if (Math.abs(d) < half - 1e-7 && geomDist(apex, g) > 1e-6) giua.push([d, g]);
    });
    giua.sort(function (p, q) { return q[0] - p[0]; });
    var ra = [[x, y]];
    function them(p, laGoc) {
        var cuoi = ra[ra.length - 1];
        if (ra.length > 1 && geomDist(cuoi, p) < 0.5) { if (laGoc) ra[ra.length - 1] = p; return; }
        ra.push(p);
    }
    them(cham(heading + half));
    giua.forEach(function (m) {                         // hai tia sát bên góc: thấy được bóng khuất sau góc lõm
        var g = m[1], goc = heading + m[0];
        them(cham(goc + 1e-6));
        if (geomDist(apex, cham(goc)) >= geomDist(apex, g) - 0.5) them(g.slice(), true);
        them(cham(goc - 1e-6));
    });
    them(cham(heading - half));
    return ra;
}

if (typeof module !== "undefined" && module.exports) {
    module.exports = { geomCone: geomCone, geomDist: geomDist, geomSegInt: geomSegInt, geomPolyAdd: geomPolyAdd,
                       geomSquare: geomSquare, geomCentroid: geomCentroid, geomDistSeg: geomDistSeg,
                       geomInradius: geomInradius, geomHaloFactor: geomHaloFactor,
                       geomHaloPoints: geomHaloPoints, geomHaloWidth: geomHaloWidth,
                       GEOM_HALO_PCT: GEOM_HALO_PCT, GEOM_HALO_MIN_PX: GEOM_HALO_MIN_PX };
}
