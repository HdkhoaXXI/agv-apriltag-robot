"use strict";
// ===== Bản đồ web AGV – canvas rendering =====
// Khung nhìn (zoom / pan / vừa cả phòng / căn giữa gốc O / theo xe) tính bằng `static/viewmath.js`
// – THUẦN, test được. Mọi phép đổi mm <-> pixel ở đây dùng PIXEL CSS (xem chú thích trong viewmath.js).

const canvas = document.getElementById("map-canvas");
let ctx = canvas.getContext("2d");        // muot.js tạm trỏ sang lớp lưu sẵn trong lúc vẽ lớp đó
const wrap = document.getElementById("canvas-wrap");

// --- State ---
let mapData = null;         // JSON bản đồ hiện tại
let mapFile = null;         // tên file đang mở
let mapDaNap = null;        // tên file loadMap() đã nạp xong gần nhất
let shapes = [];            // hình vẽ người dùng [{type, points, width_mm, ...}]
let undoStack = [];
let currentTool = "";       // "" = chuột MẶC ĐỊNH (chọn / kéo hình / kéo bản đồ)
let drawing = null;         // {type, points, closed} đang vẽ dở
let selectedIdx = -1;
let dragOffset = null;

// Khung nhìn: w/h = px CSS; scale = px/mm; panX/panY = mm ở TÂM khung nhìn
let view = { scale: 0.18, panX: 0, panY: 0, w: 1, h: 1 };
let scale = view.scale;     // bản sao cho live.js (độ lớn nét vẽ)
let isPanning = false;
let panStart = null;        // {x, y, view0}
let followVehicle = false;  // nút "Theo xe"

// Options
let showGrid = true, showTags = true, showVehicle = true;
// Lớp "Vùng định vị được" (thẻ Hiển thị) – MẶC ĐỊNH TẮT. `locNguong` = /api/loc-nguong (apriltag.yaml).
let showLocZone = false, locNguong = null;

// ===== Màu canvas theo THEME (token CSS – xem static/theme.js; không mã màu viết cứng ở file này) =====
let TH = themeRead(function () { return ""; });

function readTheme() {
    const cs = getComputedStyle(document.documentElement);
    TH = themeRead(function (n) { return cs.getPropertyValue(n); });
    draw();
}

// Nền ĐỤC nằm dưới chữ vẽ trên vùng chạy (để chọn chữ đen/trắng theo độ chói)
function nenVungChay() { return themeRgbStr(themeBlendOver(TH.area, TH.bg)); }

function setView(v, boiNguoiDung) {
    view = viewClampPan(v, mapData ? mapData.bounds : null);
    scale = view.scale;
    if (boiNguoiDung && followVehicle) setFollow(false);   // kéo / zoom tay thì tự tắt "Theo xe"
    const z = document.getElementById("view-zoom");
    if (z) z.textContent = "zoom " + view.scale.toFixed(3) + " px/mm";
    draw();
}

// ===== Toạ độ (dùng chung với live.js) =====
function mmToCanvas(x_mm, y_mm) { return viewMmToPx(view, x_mm, y_mm); }
function canvasToMm(cx, cy) { return viewPxToMm(view, cx, cy); }

// 1.8.3: biểu tượng trên bản đồ có cỡ THẬT trên sàn (mm), co giãn như lưới ô; tối thiểu SAN_MIN_PX để không mất.
const SAN_MIN_PX = 6;
const OB_CHU_PX_MIN = 7;     // nhãn ô tự động: cỡ px nhỏ nhất (thu nhỏ hết vẫn đọc mò được)
const OB_CHU_LE_PX = 3;      // khe giữa chân chữ và mép trên của hình
function sanPx(mm) { return Math.max(SAN_MIN_PX, mm * scale); }      // cỡ (đường kính / cạnh) -> px CSS

// ===== Resize =====
function resize() {
    const dpr = window.devicePixelRatio || 1;
    const w = Math.max(1, wrap.clientWidth), h = Math.max(1, wrap.clientHeight);
    canvas.width = Math.round(w * dpr); canvas.height = Math.round(h * dpr);
    canvas.style.width = w + "px"; canvas.style.height = h + "px";
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);     // mọi lệnh vẽ sau đây tính theo PX CSS
    view.w = w; view.h = h;
    draw();
}
window.addEventListener("resize", resize);

// ===== Thiết kế phòng: TƯỜNG = đa giác (`tuong`), DIỆN TÍCH CHẠY = ĐA GIÁC VUÔNG (`khung_chay`) =====
// Cùng luật với pi_nav/tuong_phong.py; máy chủ kiểm lại khi "Cập nhật map".
// Diện tích chạy: chỉ cạnh ngang / dọc (ghép nhiều hình chữ nhật), mép đúng bước 250 mm so với MỘT trong hai
// mép mặc định cùng trục, không tự cắt, ô lập đường phải liền khối. Dạng chữ nhật (dict) của 2.0.0 vẫn đọc được.
const TUONG_MAC_DINH = [[-1522, -1577], [1355, -1577], [1355, 1805], [-1522, 1805]];
const KHUNG_FW = { x_min_mm: -1510, x_max_mm: 1355, y_min_mm: -1000, y_max_mm: 1200 };
const KHUNG_KHOA = ["x_min_mm", "x_max_mm", "y_min_mm", "y_max_mm"];
const TK_O_MM = 250, TK_GOC_TOI_DA = 40, TK_GAN_GOC = 10, TK_GAN_CANH = 7;
const TK_KHUNG_GOC_TOI_DA = 60;          // = tuong_phong.KHUNG_GOC_TOI_DA
const TK_LE_MM = 200, TK_QUAY_MM = 350;  // MAP_MARGIN_MM, MAP_TURN_CLEAR_MM
const TK_BAM_PX = 12;                    // ngưỡng bám điểm (px màn hình)
const TK_KEO_MM = 50;                    // bước kéo tường bằng chuột khi không bám điểm
const tkBuocKeo = v => Math.round(v / TK_KEO_MM) * TK_KEO_MM;

const tkChuNhat = k => [[k.x_min_mm, k.y_min_mm], [k.x_max_mm, k.y_min_mm], [k.x_max_mm, k.y_max_mm],
                        [k.x_min_mm, k.y_max_mm]];
const tkDG = k => (Array.isArray(k) ? k.map(p => [p[0], p[1]]) : tkChuNhat(k));
const KHUNG_FW_DG = tkChuNhat(KHUNG_FW);
const tuongCua = m => {                                 // máy chủ cũ chưa trả `tuong`: mặc định
    const t = m && m.tuong;
    return !t ? TUONG_MAC_DINH : Array.isArray(t) ? t : tkChuNhat(t);
};
const khungCua = m => tkDG((m && m.khung_chay) || KHUNG_FW);
const tkCanh = pts => pts.map((p, k) => [p, pts[(k + 1) % pts.length]]);
function tkBao4(pts) {
    const xs = pts.map(p => p[0]), ys = pts.map(p => p[1]);
    return { x_min_mm: Math.min.apply(null, xs), x_max_mm: Math.max.apply(null, xs),
             y_min_mm: Math.min.apply(null, ys), y_max_mm: Math.max.apply(null, ys) };
}

const tkHuong = (p, q, r) => Math.sign((q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0]));
const tkTren = (p, a, b) => Math.min(a[0], b[0]) <= p[0] && p[0] <= Math.max(a[0], b[0])
    && Math.min(a[1], b[1]) <= p[1] && p[1] <= Math.max(a[1], b[1]);
function tkCham(a, b, c, d) {
    const h1 = tkHuong(a, b, c), h2 = tkHuong(a, b, d), h3 = tkHuong(c, d, a), h4 = tkHuong(c, d, b);
    if (h1 * h2 < 0 && h3 * h4 < 0) return true;
    return (h1 === 0 && tkTren(c, a, b)) || (h2 === 0 && tkTren(d, a, b))
        || (h3 === 0 && tkTren(a, c, d)) || (h4 === 0 && tkTren(b, c, d));
}
// đa giác tự cắt / chạm chính nó, cạnh dài 0, diện tích 0
function tkTuCat(pts) {
    const n = pts.length, cc = tkCanh(pts);
    if (n < 3 || cc.some(([a, b]) => a[0] === b[0] && a[1] === b[1])) return true;
    if (cc.reduce((s, [a, b]) => s + a[0] * b[1] - a[1] * b[0], 0) === 0) return true;
    for (let k = 0; k < n; k++) {
        const [a, b] = cc[k], c = cc[(k + 1) % n][1];
        if (tkHuong(a, b, c) === 0 && (a[0] - b[0]) * (c[0] - b[0]) + (a[1] - b[1]) * (c[1] - b[1]) > 0) return true;
        for (let m = k + 2; m < n; m++)
            if (!(k === 0 && m === n - 1) && tkCham(a, b, cc[m][0], cc[m][1])) return true;
    }
    return false;
}
function tkTrong(pts, x, y) {
    let ra = false;
    for (const [a, b] of tkCanh(pts))
        if ((a[1] > y) !== (b[1] > y) && x < a[0] + (y - a[1]) * (b[0] - a[0]) / (b[1] - a[1])) ra = !ra;
    return ra;
}
// chữ nhật nằm trong đa giác (được chạm cạnh)
function tkNamTrong(k, pts) {
    const x0 = k.x_min_mm + .5, x1 = k.x_max_mm - .5, y0 = k.y_min_mm + .5, y1 = k.y_max_mm - .5;
    for (const [[ax, ay], [bx, by]] of tkCanh(pts)) {
        let t0 = 0, t1 = 1;
        for (const [p, q] of [[-(bx - ax), ax - x0], [bx - ax, x1 - ax], [-(by - ay), ay - y0], [by - ay, y1 - ay]]) {
            if (p === 0) { if (q < 0) { t0 = 1; t1 = 0; } }
            else if (p < 0) t0 = Math.max(t0, q / p);
            else t1 = Math.min(t1, q / p);
        }
        if (t0 < t1) return false;
    }
    return tkTrong(pts, (x0 + x1) / 2, (y0 + y1) / 2);
}

// ----- đa giác vuông: bước 250, khoảng cách tới mép, ô lập đường -----
const tkMod250 = v => ((v % TK_O_MM) + TK_O_MM) % TK_O_MM;
const tkBuocOk = (v, lo, hi) => tkMod250(v - lo) === 0 || tkMod250(v - hi) === 0;
function tkBamBuoc(v, lo, hi) {                      // giá trị hợp lệ gần nhất (một trong hai lưới mép)
    const a = lo + Math.round((v - lo) / TK_O_MM) * TK_O_MM;
    const b = hi + Math.round((v - hi) / TK_O_MM) * TK_O_MM;
    return Math.abs(v - a) <= Math.abs(v - b) ? a : b;
}
const tkBamX = v => tkBamBuoc(v, KHUNG_FW.x_min_mm, KHUNG_FW.x_max_mm);
const tkBamY = v => tkBamBuoc(v, KHUNG_FW.y_min_mm, KHUNG_FW.y_max_mm);

// chỉ cạnh ngang / dọc, so le, mép đúng bước 250
function tkVuong(pts) {
    const n = pts.length;
    if (n < 4 || n % 2 || n > TK_KHUNG_GOC_TOI_DA) return false;
    const cc = tkCanh(pts);
    let truoc = null;
    for (const [a, b] of cc) {
        const doc = a[0] === b[0], ngang = a[1] === b[1];
        if (doc === ngang) return false;                        // cạnh dài 0 hoặc cạnh chéo
        if (truoc !== null && truoc === doc) return false;      // hai cạnh kề cùng phương
        truoc = doc;
        if (doc && !tkBuocOk(a[0], KHUNG_FW.x_min_mm, KHUNG_FW.x_max_mm)) return false;
        if (ngang && !tkBuocOk(a[1], KHUNG_FW.y_min_mm, KHUNG_FW.y_max_mm)) return false;
    }
    return truoc !== (cc[0][0][0] === cc[0][1][0]);
}

function tkCachDoan2(x, y, a, b) {
    const dx = b[0] - a[0], dy = b[1] - a[1], d2 = dx * dx + dy * dy;
    const t = (x - a[0]) * dx + (y - a[1]) * dy;
    if (!d2 || t <= 0) return (x - a[0]) * (x - a[0]) + (y - a[1]) * (y - a[1]);
    if (t >= d2) return (x - b[0]) * (x - b[0]) + (y - b[1]) * (y - b[1]);
    const nn = (x - a[0]) * dy - (y - a[1]) * dx;
    return nn * nn / d2;
}
const tkCachBien2 = (pts, x, y) => Math.min.apply(null, tkCanh(pts).map(([a, b]) => tkCachDoan2(x, y, a, b)));
// khoảng cách tới mép, ÂM khi điểm nằm ngoài
const tkCachBien = (pts, x, y) => (tkTrong(pts, x, y) ? 1 : -1) * Math.sqrt(tkCachBien2(pts, x, y));

const tkTamO = (i, j) => [KHUNG_FW.x_min_mm + TK_O_MM * i + TK_O_MM / 2,
                          KHUNG_FW.y_min_mm + TK_O_MM * j + TK_O_MM / 2];
function tkOBao(pts) {                               // [i0, i1) × [j0, j1) phủ khung bao
    const b = tkBao4(pts);
    return [Math.floor((b.x_min_mm - KHUNG_FW.x_min_mm) / TK_O_MM),
            Math.ceil((b.x_max_mm - KHUNG_FW.x_min_mm) / TK_O_MM),
            Math.floor((b.y_min_mm - KHUNG_FW.y_min_mm) / TK_O_MM),
            Math.ceil((b.y_max_mm - KHUNG_FW.y_min_mm) / TK_O_MM)];
}
// mapRectHit (map_bounds.h): điểm nằm TRONG hình chữ nhật đã nới `le` mm (bất đẳng thức NGẶT)
const tkChamHinh = (r, x, y, le) => r.x_min_mm - le < x && x < r.x_max_mm + le
                                 && r.y_min_mm - le < y && y < r.y_max_mm + le;
// gridHitsObstacle (grid.h): cả Ô (không chỉ tâm) giao hình chữ nhật đã nới `le` mm
function tkOChamHinh(r, i, j, le) {
    const [x0, y0] = [KHUNG_FW.x_min_mm + TK_O_MM * i, KHUNG_FW.y_min_mm + TK_O_MM * j];
    return x0 < r.x_max_mm + le && x0 + TK_O_MM > r.x_min_mm - le
        && y0 < r.y_max_mm + le && y0 + TK_O_MM > r.y_min_mm - le;
}
// Set "i,j" ô lập đường được – ĐÚNG phép kiểm gridPlanOk() của firmware (xem tuong_phong.o_lap):
// ô trọn trong khung bao, không giao hình cấm đã nới 200 mm, tâm cách 4 mép >= 350 mm và không nằm
// trong hình cấm đã nới 350 mm (phép HỘP, không phải khoảng cách Euclid).
function tkOLap(pts) {
    const b = tkBao4(pts), hh = tkHinhCam(pts), ra = new Set();
    const i0 = Math.floor((b.x_min_mm - KHUNG_FW.x_min_mm) / TK_O_MM);
    const j0 = Math.floor((b.y_min_mm - KHUNG_FW.y_min_mm) / TK_O_MM);
    const nx = Math.floor((b.x_max_mm - b.x_min_mm) / TK_O_MM);
    const ny = Math.floor((b.y_max_mm - b.y_min_mm) / TK_O_MM);
    for (let i = i0; i < i0 + nx; i++)
        for (let j = j0; j < j0 + ny; j++) {
            const [x, y] = tkTamO(i, j);
            if (!(b.x_min_mm + TK_QUAY_MM <= x && x <= b.x_max_mm - TK_QUAY_MM
                  && b.y_min_mm + TK_QUAY_MM <= y && y <= b.y_max_mm - TK_QUAY_MM)) continue;
            if (hh.some(r => tkOChamHinh(r, i, j, TK_LE_MM) || tkChamHinh(r, x, y, TK_QUAY_MM))) continue;
            ra.add(i + "," + j);
        }
    return ra;
}
function tkLienThong(o) {                            // tập ô liền khối theo 4 hướng
    if (!o.size) return false;
    const dau = o.values().next().value, tham = new Set([dau]), hang = [dau];
    while (hang.length) {
        const [i, j] = hang.pop().split(",").map(Number);
        for (const n of [(i + 1) + "," + j, (i - 1) + "," + j, i + "," + (j + 1), i + "," + (j - 1)])
            if (o.has(n) && !tham.has(n)) { tham.add(n); hang.push(n); }
    }
    return tham.size === o.size;
}
// chia đa giác vuông thành các hình chữ nhật rời nhau (cột theo x)
function tkRectChia(pts) {
    const xs = Array.from(new Set(pts.map(p => p[0]))).sort((a, b) => a - b), ra = [];
    for (let k = 0; k + 1 < xs.length; k++) {
        const xm = (xs[k] + xs[k + 1]) / 2;
        const ys = tkCanh(pts).filter(([a, b]) => a[1] === b[1]
            && Math.min(a[0], b[0]) < xm && xm < Math.max(a[0], b[0])).map(([a]) => a[1]).sort((a, b) => a - b);
        for (let t = 0; t + 1 < ys.length; t += 2)
            ra.push({ x_min_mm: xs[k], x_max_mm: xs[k + 1], y_min_mm: ys[t], y_max_mm: ys[t + 1] });
    }
    return ra;
}
// Phần KHÔNG chạy = khung bao trừ đa giác, chia thành hình chữ nhật (= MAP_OBST_MM[] của firmware;
// cùng cách chia với tuong_phong.hinh_cam, nếu không hai bên sẽ chặn ô khác nhau).
function tkHinhCam(pts) {
    const b = tkBao4(pts);
    const xs = Array.from(new Set(pts.map(p => p[0]))).sort((a, c) => a - c), cot = [];
    for (let k = 0; k + 1 < xs.length; k++) {
        const xm = (xs[k] + xs[k + 1]) / 2;
        const ys = tkCanh(pts).filter(([a, c]) => a[1] === c[1]
            && Math.min(a[0], c[0]) < xm && xm < Math.max(a[0], c[0])).map(([a]) => a[1]).sort((a, c) => a - c);
        const ho = [];
        let y = b.y_min_mm;
        for (let t = 0; t + 1 < ys.length; t += 2) {
            if (ys[t] > y) ho.push([y, ys[t]]);
            y = Math.max(y, ys[t + 1]);
        }
        if (y < b.y_max_mm) ho.push([y, b.y_max_mm]);
        cot.push([xs[k], xs[k + 1], ho]);
    }
    const ra = [];
    for (const [x0, x1, ho] of cot) {                 // gộp cột liền nhau có cùng các lỗ
        const tr = ra[ra.length - 1];
        if (tr && tr[1] === x0 && JSON.stringify(tr[2]) === JSON.stringify(ho)) tr[1] = x1;
        else ra.push([x0, x1, ho.map(h => h.slice())]);
    }
    const out = [];
    for (const [x0, x1, ho] of ra)
        for (const [ya, yb] of ho) out.push({ x_min_mm: x0, x_max_mm: x1, y_min_mm: ya, y_max_mm: yb });
    return out;
}

const tkKhungTrongTuong = (k, t) => { const rr = tkRectChia(k); return !!rr.length && rr.every(r => tkNamTrong(r, t)); };

// TẤT CẢ lý do không lưu được, kèm chỉ số đỉnh / cạnh để tô đỏ trên bản đồ. [] = hợp lệ.
// Cùng bộ luật với `tuong_phong.check_khung` (máy chủ kiểm lại khi bấm "Cập nhật map").
function tkKhungLoi(pts, tuong) {
    const ra = [], them = (text, dinh, canh) => ra.push({ text, dinh: dinh || [], canh: canh || [] });
    const n = pts.length, cc = tkCanh(pts);
    const xau = [], dinhLe = [];
    cc.forEach(([a, b], k) => {
        const doc = a[0] === b[0], ngang = a[1] === b[1];
        if (doc === ngang) xau.push(k);                              // cạnh dài 0 hoặc cạnh chéo
        else if (doc && !tkBuocOk(a[0], KHUNG_FW.x_min_mm, KHUNG_FW.x_max_mm)) dinhLe.push(k);
        else if (ngang && !tkBuocOk(a[1], KHUNG_FW.y_min_mm, KHUNG_FW.y_max_mm)) dinhLe.push(k);
    });
    const keNhau = [];
    for (let k = 0; k < n; k++)
        if ((cc[k][0][0] === cc[k][1][0]) === (cc[(k + 1) % n][0][0] === cc[(k + 1) % n][1][0]))
            keNhau.push(k);
    if (xau.length) them("Có cạnh chéo hoặc dài 0 mm (" + xau.length + " cạnh).", xau, xau);
    if (dinhLe.length) them("Có mép không nằm trên lưới 250 mm (" + dinhLe.length + " cạnh).", dinhLe, dinhLe);
    if (keNhau.length && !xau.length) them("Hai cạnh kề cùng phương (" + keNhau.length + " chỗ).", keNhau, keNhau);
    if (n < 4 || n % 2) them("Số đỉnh phải chẵn và từ 4 trở lên (đang " + n + ").");
    if (n > TK_KHUNG_GOC_TOI_DA) them("Quá " + TK_KHUNG_GOC_TOI_DA + " đỉnh (đang " + n + ").");
    if (ra.length) return ra;                                        // hình còn sai, chưa xét tiếp được
    if (tkTuCat(pts)) them("Diện tích chạy tự cắt nhau.");
    const b = tkBao4(pts);
    const ox = Math.floor((b.x_max_mm - b.x_min_mm) / TK_O_MM), oy = Math.floor((b.y_max_mm - b.y_min_mm) / TK_O_MM);
    if (ox > O_TOI_DA || oy > O_TOI_DA)
        them(`Vượt ${O_TOI_DA} × ${O_TOI_DA} ô: đang ${ox} × ${oy} ô (${b.x_max_mm - b.x_min_mm} × ${b.y_max_mm - b.y_min_mm} mm).`
             + ` Giới hạn của firmware (MAX_GRID = ${O_TOI_DA}), không nới được.`);
    if (tkMod250(b.x_min_mm - KHUNG_FW.x_min_mm) || tkMod250(b.y_min_mm - KHUNG_FW.y_min_mm))
        them("Mép nhỏ nhất phải đúng bước 250 mm so với mép (-1510; -1000).");
    if (ra.length) return ra;
    const o = tkOLap(pts);
    if (!o.size) them("Không còn ô lập đường nào (mỗi chiều cần ít nhất 3 ô).");
    else if (!tkLienThong(o)) them("Ô lập đường bị cắt thành nhiều vùng rời nhau.");
    if (tuong && !tkKhungTrongTuong(pts, tuong)) them("Diện tích chạy không lọt trong tường.");
    return ra;
}

// "" = hợp lệ, khác "" = lý do ĐẦU TIÊN (các nơi chỉ cần một dòng)
function tkKhungSai(pts, tuong) {
    const l = tkKhungLoi(pts, tuong);
    return l.length ? l[0].text : "";
}
const tkLaFw = k => { const p = tkDG(k); return p.length === 4 && KHUNG_FW_DG.every(
    q => p.some(r => r[0] === q[0] && r[1] === q[1])); };
// Hai khung cùng một hình (cùng tập đỉnh).
const tkCungKhung = (a, b) => { const p = tkDG(a), q = tkDG(b);
    return p.length === q.length && q.every(v => p.some(r => r[0] === v[0] && r[1] === v[1])); };
// Khung đang xem = khung của bản đồ ĐANG DÙNG và mã khung đó trùng phòng xe đang nạp ($EVT,ROOM).
// MÃ KHUNG là nguồn sự thật: khớp thì chạy thật được dù khung khác khung mặc định.
function tkKhopXe(k) {
    const p = tkCtlInfo().phong;
    return !!(p && p.khop === true && tkDung && tkDung.khung && tkCungKhung(k, tkDung.khung));
}

// bỏ đỉnh nằm giữa hai cạnh cùng phương cùng chiều
function tkGop(pts) {
    const n = pts.length, ra = [];
    for (let k = 0; k < n; k++) {
        const a = pts[(k + n - 1) % n], b = pts[k], c = pts[(k + 1) % n];
        if (tkHuong(a, b, c) !== 0 || (a[0] - b[0]) * (c[0] - b[0]) + (a[1] - b[1]) * (c[1] - b[1]) > 0)
            ra.push([b[0], b[1]]);
    }
    return ra;
}

// ----- sửa đa giác khung: kéo đỉnh / kéo cạnh / khoét ô / xoá bậc -----
// LỖI 10/12 (đã tái hiện): `tkKeoKGoc` / `tkKeoKCanh` sửa THẲNG vào `tkNhap.khung`, không kiểm hình
// học và không có đường lùi. Kéo một đỉnh bậc trùng đỉnh kề là sinh cạnh dài 0 -> `tkVuong` sai VĨNH
// VIỄN ("chỉ được có cạnh ngang / dọc, mép theo bước 250 mm"), nút "Cập nhật map" mờ và không phép
// kéo nào chữa lại được. Nay mọi phép kéo đi qua `tkKhungThu`: bám lưới 250, GỘP đỉnh thừa (kéo trùng
// đỉnh kề = bỏ bậc), rồi chỉ nhận khi còn là đa giác vuông không tự cắt.
function tkKhungThu(pts) {
    let q = pts.map(p => [tkBamX(p[0]), tkBamY(p[1])]);
    for (let i = 0; i < 4; i++) {                        // gộp tới khi không còn đỉnh thừa
        const r = tkGop(q);
        if (r.length === q.length) break;
        q = r;
    }
    return (q.length >= 4 && q.length % 2 === 0 && q.length <= TK_KHUNG_GOC_TOI_DA
            && tkVuong(q) && !tkTuCat(q)) ? q : null;
}

function tkKeoKGoc(pts, k, x, y) {
    const n = pts.length, p = pts[k], cu = [p[0], p[1]];
    const nx = tkBamX(x), ny = tkBamY(y);
    for (const q of [pts[(k + n - 1) % n], pts[(k + 1) % n]]) {
        if (q[0] === cu[0]) q[0] = nx; else q[1] = ny;
    }
    p[0] = nx; p[1] = ny;
    return [nx, ny];
}
function tkKeoKCanh(pts, k, x, y) {
    const n = pts.length, a = pts[k], b = pts[(k + 1) % n];
    if (a[0] === b[0]) { const v = tkBamX(x); a[0] = b[0] = v; return [v, y]; }
    const v = tkBamY(y); a[1] = b[1] = v; return [x, v];
}
// nhấp đúp lên cạnh khung = khoét / đắp MỘT ô 250 mm tại đó (rồi kéo cạnh để nới)
function tkKhuyet(pts, k, mx, my) {
    if (pts.length + 4 > TK_KHUNG_GOC_TOI_DA) return null;
    const n = pts.length, a = pts[k], b = pts[(k + 1) % n];
    const truc = a[0] === b[0] ? 1 : 0;                      // trục chạy dọc cạnh
    const lo = truc ? KHUNG_FW.y_min_mm : KHUNG_FW.x_min_mm;
    const hi = truc ? KHUNG_FW.y_max_mm : KHUNG_FW.x_max_mm;
    const t0 = Math.min(a[truc], b[truc]), t1 = Math.max(a[truc], b[truc]);
    let u0 = tkBamBuoc(truc ? my : mx, lo, hi) - TK_O_MM / 2;
    u0 = tkBamBuoc(u0, lo, hi);
    if (u0 <= t0) u0 += TK_O_MM;
    if (u0 + TK_O_MM >= t1) u0 -= TK_O_MM;
    if (u0 <= t0 || u0 + TK_O_MM >= t1) return null;         // cạnh ngắn quá, không khoét được
    const xuoi = b[truc] > a[truc];
    const sau = u => { const p = [a[0], a[1]]; p[truc] = u; return p; };
    const p1 = sau(xuoi ? u0 : u0 + TK_O_MM), p4 = sau(xuoi ? u0 + TK_O_MM : u0);
    const vao = [-Math.sign(b[1] - a[1]) * TK_O_MM, Math.sign(b[0] - a[0]) * TK_O_MM];   // pháp tuyến VÀO trong
    const moi = pts.slice(0, k + 1).concat(
        [p1, [p1[0] + vao[0], p1[1] + vao[1]], [p4[0] + vao[0], p4[1] + vao[1]], p4], pts.slice(k + 1));
    return tkVuong(moi) && !tkTuCat(moi) ? moi : null;
}
// chuột phải vào đỉnh khung = bỏ BẬC chứa đỉnh đó (4 đỉnh liền nhau)
function tkXoaBuoc(pts, k) {
    const n = pts.length;
    if (n <= 4) return null;
    for (let d = 0; d < 4; d++) {
        const s = ((k - d) % n + n) % n, bo = new Set();
        for (let t = 0; t < 4; t++) bo.add((s + t) % n);
        const moi = tkGop(pts.filter((p, i) => !bo.has(i)));
        if (moi.length >= 4 && tkVuong(moi) && !tkTuCat(moi)) return moi;
    }
    return null;
}

// ----- điểm bám (lưới ô, đỉnh/cạnh tường, vật cản, tag, mốc) -----
// Trả {x, y, nhan} khi có điểm bám trong TK_BAM_PX px màn hình, ngược lại null. Điểm thắng cạnh/lưới.
function tkDiemBam(px, py, boGoc) {
    const [mx, my] = canvasToMm(px, py);
    const diem = [], doan = [];
    const them = (p, nhan) => diem.push({ x: p[0], y: p[1], nhan: nhan });
    if (tkNhap) {
        tkNhap.tuong.forEach((p, k) => { if (!(boGoc === k)) them(p, "đỉnh tường"); });
        tkCanh(tkNhap.tuong).forEach(([a, b], k) => { if (boGoc === null) doan.push({ a: a, b: b, nhan: "cạnh tường" }); });
        tkNhap.khung.forEach(p => them(p, "đỉnh diện tích chạy"));
    }
    for (const s of (typeof shapes !== "undefined" ? shapes : [])) {
        const dd = shapeDinh(s);
        dd.forEach(p => them(p, "đỉnh vật cản"));
        for (const [a, b] of (shapeKin(s) ? tkCanh(dd) : dd.slice(1).map((p, k) => [dd[k], p])))
            doan.push({ a: a, b: b, nhan: "cạnh vật cản" });
    }
    for (const c of (typeof tagChum === "function" ? tagChum(mapData && mapData.tags) : []))
        them([c.x_mm, c.y_mm], "tâm tag");
    for (const c of (typeof ctlList !== "undefined" && ctlList ? ctlList : []))
        them(tkTamO(c.i, c.j), "mốc lộ trình");
    // lưới ô 250: giao điểm rồi tới đường lưới
    const gx = KHUNG_FW.x_min_mm + Math.round((mx - KHUNG_FW.x_min_mm) / TK_O_MM) * TK_O_MM;
    const gy = KHUNG_FW.y_min_mm + Math.round((my - KHUNG_FW.y_min_mm) / TK_O_MM) * TK_O_MM;
    them([gx, gy], "giao lưới ô");
    let tot = null;
    for (const d of diem) {
        const [cx, cy] = mmToCanvas(d.x, d.y), r = Math.hypot(px - cx, py - cy);
        if (r <= TK_BAM_PX && (!tot || r < tot.r)) tot = { x: d.x, y: d.y, nhan: d.nhan, r: r };
    }
    if (tot) return tot;
    for (const d of doan) {
        const r = tkGanDoan(px, py, d.a, d.b);
        if (r > TK_BAM_PX || (tot && r >= tot.r)) continue;
        const dx = d.b[0] - d.a[0], dy = d.b[1] - d.a[1], l2 = dx * dx + dy * dy;
        const t = l2 ? Math.max(0, Math.min(1, ((mx - d.a[0]) * dx + (my - d.a[1]) * dy) / l2)) : 0;
        tot = { x: Math.round(d.a[0] + t * dx), y: Math.round(d.a[1] + t * dy), nhan: d.nhan, r: r };
    }
    if (tot) return tot;
    for (const g of [{ x: gx, y: my, nhan: "đường lưới dọc" }, { x: mx, y: gy, nhan: "đường lưới ngang" }]) {
        const [cx, cy] = mmToCanvas(g.x, g.y), r = Math.hypot(px - cx, py - cy);
        if (r <= TK_BAM_PX && (!tot || r < tot.r))
            tot = { x: Math.round(g.x), y: Math.round(g.y), nhan: g.nhan, r: r };
    }
    return tot;
}

// ----- trạng thái -----
let tkNhap = null;          // bản nháp trên trang {tuong, khung, sai, ksai}; null = khoá, không sửa
let tkKeo = null;           // đang kéo: {loai: "goc"|"canh"|"kgoc"|"kcanh", ...}
let tkDung = null;          // bản đồ đang dùng do MÁY CHỦ giữ: {file, name, tuong, khung}
let tkChay = false;         // xe / lộ trình đang chạy: khoá "Cập nhật map"
let tkDangGhi = false;
let tkBamHien = null;       // chỉ báo đang bám: {x, y, nhan}
let tkChon = -1;            // đỉnh diện tích chạy đang chọn (ô nhập toạ độ); -1 = không chọn
let tkKeoKhong = "";        // lý do phép kéo vừa rồi bị từ chối (hiện trong lúc kéo)

// ----- bản nháp TỰ LƯU trong trình duyệt, mỗi bản đồ một bản (10/12) -----
// Vì sao cần: trước đây đổi bản đồ / đổi thẻ / tải lại trang là MẤT hết phần đã kéo, không một lời
// cảnh báo. Nay mỗi thay đổi nháp được ghi ngay vào localStorage theo tên tệp bản đồ, nên quay lại
// vẫn còn và bấm "Khôi phục bản nháp" là mở lại đúng chỗ đang dở.
const TK_NHAP_KEY = "agvmap.nhap.";

function tkNhoDoc(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }
function tkNhoGhi(k, v) {
    try { if (v === null) localStorage.removeItem(k); else localStorage.setItem(k, v); } catch (e) {}
}

const tkNhapKhoa = () => TK_NHAP_KEY + (mapFile || "?");
const tkBang = (a, b) => JSON.stringify(a) === JSON.stringify(b);
// tường / diện tích chạy ĐÃ LƯU của bản đồ đang xem
const tkDaLuu = () => ({ tuong: tuongCua(mapData).map(p => p.slice()), khung: khungCua(mapData) });

// nháp khác bản đã lưu? (dùng cho mọi lời cảnh báo "chưa lưu")
function tkDoiChua() {
    if (!tkNhap) return false;
    const g = tkDaLuu();
    return !(tkBang(tkNhap.tuong, g.tuong) && tkBang(tkNhap.khung, g.khung));
}

// {tuong, khung, luc} đã tự lưu cho bản đồ đang xem, hoặc null
function tkNhapDoc() {
    let d = null;
    try { d = JSON.parse(tkNhoDoc(tkNhapKhoa()) || "null"); } catch (e) { d = null; }
    const dg = v => Array.isArray(v) && v.every(p => Array.isArray(p) && p.length === 2
        && typeof p[0] === "number" && typeof p[1] === "number");
    return (d && dg(d.tuong) && d.tuong.length >= 3 && dg(d.khung) && d.khung.length >= 4) ? d : null;
}

// ghi / xoá bản nháp – gọi sau MỖI thay đổi nháp (tkTinh)
function tkNhapGhi() {
    if (!mapFile) return;
    if (!tkNhap || !tkDoiChua()) {           // mới mở để sửa, chưa đụng gì: GIỮ nháp cũ đang cất
        if (tkLs.length || tkLsSau.length) tkNhoGhi(tkNhapKhoa(), null);
        return;
    }
    tkNhoGhi(tkNhapKhoa(), JSON.stringify({ tuong: tkNhap.tuong, khung: tkNhap.khung, luc: Date.now() }));
}

function tkGio(ms) {
    const d = new Date(ms);
    return isNaN(d.getTime()) ? "—" : ("0" + d.getHours()).slice(-2) + ":" + ("0" + d.getMinutes()).slice(-2);
}

// ----- hoàn tác / làm lại bản nháp (Ctrl+Z / Ctrl+Y, 10/12) -----
// Riêng của trình thiết kế phòng; `undoStack` / `hoanTac()` phía dưới là của HÌNH VẼ vật cản.
const TK_LS_MAX = 60;
let tkLs = [], tkLsSau = [];

const tkAnh = () => ({ tuong: tkNhap.tuong.map(p => p.slice()), khung: tkNhap.khung.map(p => p.slice()) });

function tkLsDay(a) {                                // ghi một bước vào lịch sử
    if (!tkNhap) return;
    tkLs.push(a || tkAnh());
    if (tkLs.length > TK_LS_MAX) tkLs.shift();
    tkLsSau = [];
}
const tkGhiLs = () => tkLsDay(null);

function tkDatAnh(a) {
    tkNhap.tuong = a.tuong.map(p => p.slice());
    tkNhap.khung = a.khung.map(p => p.slice());
    tkChonDinh(-1);
    tkBao("");
    tkTinh();
    draw();
}

function tkHoanTac() {                               // false = không có gì để hoàn tác
    if (!tkNhap || tkDangGhi || !tkLs.length) return false;
    tkLsSau.push(tkAnh());
    tkDatAnh(tkLs.pop());
    return true;
}

function tkLamLai() {
    if (!tkNhap || tkDangGhi || !tkLsSau.length) return false;
    tkLs.push(tkAnh());
    tkDatAnh(tkLsSau.pop());
    return true;
}

// ----- toạ độ trong lúc kéo + nhập toạ độ đỉnh bằng số (10/12) -----
// `b` = điểm đang kéo / đang bám ({x, y, nhan}). Rời chuột thì gọi tkToaVe(null).
function tkToaVe(b) {
    const el = document.getElementById("tk-toa");
    if (!el) return;
    el.hidden = !tkNhap;                                  // chỉ có khi đang chỉnh sửa, khi đó luôn có chữ
    if (!b) { el.textContent = !tkNhap ? "" : tkChon >= 0 && tkDinhChu() || "Chưa chọn đỉnh"; el.classList.remove("err"); return; }
    el.textContent = tkKeoKhong ? tkKeoKhong
        : `x ${Math.round(b.x)} · y ${Math.round(b.y)} mm` + (b.nhan ? " · bám " + b.nhan : "");
    el.classList.toggle("err", !!tkKeoKhong);
}

const tkDinhChu = () => {
    const p = tkNhap.khung[tkChon];
    return p ? `Đỉnh ${tkChon + 1}/${tkNhap.khung.length}: x ${p[0]} · y ${p[1]} mm` : "";
};

// chọn / bỏ chọn một đỉnh diện tích chạy; -1 = bỏ chọn
function tkChonDinh(k) {
    tkChon = (tkNhap && k >= 0 && k < tkNhap.khung.length) ? k : -1;
    const row = document.getElementById("tk-dinh-row");
    if (row) row.hidden = tkChon < 0;
    if (tkChon >= 0) {
        const p = tkNhap.khung[tkChon];
        const dx = document.getElementById("tk-dx"), dy = document.getElementById("tk-dy");
        if (dx) dx.value = p[0];
        if (dy) dy.value = p[1];
    }
    tkToaVe(null);
}

// "Đặt": đưa đỉnh đang chọn tới đúng toạ độ đã gõ (bám lưới 250, kiểm hình học như khi kéo)
function tkDatDinh() {
    if (!tkNhap || tkDangGhi || tkChon < 0) return;
    const sx = document.getElementById("tk-dx"), sy = document.getElementById("tk-dy");
    const x = parseInt(sx && sx.value, 10), y = parseInt(sy && sy.value, 10);
    if (!isFinite(x) || !isFinite(y)) { tkBao("Toạ độ đỉnh phải là số mm."); return; }
    const ban = tkNhap.khung.map(p => p.slice());
    tkKeoKGoc(ban, tkChon, x, y);
    const moi = tkKhungThu(ban);
    if (!moi) { tkBao("Đỉnh ở toạ độ đó làm diện tích chạy không còn là đa giác vuông."); return; }
    tkGhiLs();
    tkNhap.khung = moi;
    tkChonDinh(Math.min(tkChon, moi.length - 1));
    tkBao("");
    tkTinh();
    draw();
}

// dòng chữ + hai nút của bản nháp
function tkNhapVe() {
    const el = document.getElementById("tk-nhap");
    if (!el) return;
    const d = tkNhapDoc(), btns = document.getElementById("tk-nhap-btns");
    el.textContent = tkNhap ? (d ? "Bản nháp tự lưu lúc " + tkGio(d.luc) : "Chưa có thay đổi")
                            : (d ? "Có bản nháp CHƯA LƯU lúc " + tkGio(d.luc) : "");
    el.hidden = !el.textContent;
    el.classList.toggle("err", !tkNhap && !!d);
    if (btns) btns.hidden = !!tkNhap || !d;
}

// khung đang HIỂN THỊ: nháp, nếu không thì của bản đồ đang xem
const tkKhungXem = () => (tkNhap && tkNhap.khung) || khungCua(mapData);
const tkKhongLuu = () => !!(tkNhap && (tkNhap.sai || tkNhap.ksai));

function tkTinh() {                                  // sau mỗi thay đổi nháp: đánh dấu lỗi + tự lưu nháp
    tkNhap.sai = tkTuCat(tkNhap.tuong);
    tkNhap.kloi = tkNhap.sai ? [] : tkKhungLoi(tkNhap.khung, tkNhap.tuong);
    tkNhap.ksai = tkNhap.kloi.length ? tkNhap.kloi[0].text : "";
    tkBao(tkNhap.sai ? "Cạnh tường tự cắt nhau: không lưu được." : "");
    tkNhapGhi();
    tkVe();
}

// Danh sách ĐẦY ĐỦ lý do không lưu được, ngay cạnh nút "Cập nhật map".
function tkLoiVe() {
    const el = document.getElementById("tk-loi");
    if (!el) return;
    const ll = (tkNhap && tkNhap.kloi) || [];
    el.innerHTML = ll.map(l => "<li>" + (typeof esc === "function" ? esc(l.text) : l.text) + "</li>").join("");
    el.hidden = !ll.length;
    const nt = document.getElementById("tk-tusua");
    if (nt) nt.disabled = !tkNhap || tkDangGhi || !ll.length;
}

// Chỉ số đỉnh / cạnh đang lỗi (tô đỏ khi vẽ)
function tkLoiDinh() {
    const d = new Set();
    for (const l of (tkNhap && tkNhap.kloi) || []) for (const k of l.dinh) d.add(k);
    return d;
}
function tkLoiCanh() {
    const d = new Set();
    for (const l of (tkNhap && tkNhap.kloi) || []) for (const k of l.canh) d.add(k);
    return d;
}

// "Tự sửa": bám lưới toàn bộ; vẫn sai thì lấy khung bao, thu dần về hình chữ nhật hợp lệ.
function tkTuSuaThu(pts, tuong) {
    const ok = q => q && !tkKhungLoi(q, tuong).length;
    const q = tkKhungThu(pts);                       // bám lưới 250 + gộp đỉnh thừa
    if (ok(q)) return q;
    const b = tkBao4(q || pts);
    const buoc = (v, lo) => lo + Math.round((v - lo) / TK_O_MM) * TK_O_MM;
    const x0 = buoc(b.x_min_mm, KHUNG_FW.x_min_mm), y0 = buoc(b.y_min_mm, KHUNG_FW.y_min_mm);
    const nx = Math.min(O_TOI_DA, Math.floor((b.x_max_mm - x0) / TK_O_MM));
    const ny = Math.min(O_TOI_DA, Math.floor((b.y_max_mm - y0) / TK_O_MM));
    for (let i = nx; i >= 3; i--)
        for (let jj = ny; jj >= 3; jj--) {
            const r = tkChuNhat({ x_min_mm: x0, x_max_mm: x0 + i * TK_O_MM,
                                  y_min_mm: y0, y_max_mm: y0 + jj * TK_O_MM });
            if (ok(r)) return r;
        }
    return ok(KHUNG_FW_DG) ? KHUNG_FW_DG.map(p => p.slice()) : null;
}

function tkTuSua() {
    if (!tkNhap || tkDangGhi || !tkNhap.kloi || !tkNhap.kloi.length) return;
    const moi = tkTuSuaThu(tkNhap.khung, tkNhap.tuong);
    if (!moi) { tkBao("Không tự sửa được: hãy kéo tường cho rộng ra rồi thử lại."); return; }
    tkGhiLs();
    tkNhap.khung = moi;
    tkChonDinh(-1);
    tkBao("Đã tự sửa diện tích chạy về hình hợp lệ gần nhất – xem lại trước khi lưu.", "canh");
    tkTinh();
    draw();
}

// hình nằm HOÀN TOÀN ngoài diện tích chạy (tô đỏ, máy chủ không cho chạy thật)
function hinhNgoaiKhung(s) {
    if (!mapData || !s || !s.points || !s.points.length) return false;
    const k = tkBao4(tkKhungXem()), b = tkBao4(s.points);
    return b.x_max_mm < k.x_min_mm || b.x_min_mm > k.x_max_mm || b.y_max_mm < k.y_min_mm || b.y_min_mm > k.y_max_mm;
}

// ----- vẽ -----
function tkDuong(pts) {
    ctx.beginPath();
    pts.forEach((p, k) => { const [x, y] = mmToCanvas(p[0], p[1]); if (k) ctx.lineTo(x, y); else ctx.moveTo(x, y); });
    ctx.closePath();
    ctx.stroke();
}

// tường của bản đồ đang XEM; đang nháp: nét đứt, kèm khung chạy + khung firmware + tay nắm + chỉ báo bám
function drawTuong() {
    ctx.save();
    if (tkNhap) {
        ctx.setLineDash([]);
        ctx.strokeStyle = TH.grid;
        ctx.lineWidth = 1;
        tkDuong(KHUNG_FW_DG);                                  // khung firmware: nét mảnh xám
    }
    const t = tkNhap ? tkNhap.tuong : tuongCua(mapData);
    ctx.setLineDash(tkNhap ? [8, 6] : []);
    ctx.strokeStyle = tkNhap && tkNhap.sai ? TH.bad : TH.fg;
    ctx.lineWidth = 2;
    tkDuong(t);
    if (tkNhap) {
        const k = tkNhap.khung;
        ctx.setLineDash([4, 4]);
        ctx.strokeStyle = tkNhap.ksai ? TH.bad : TH.pick;
        tkDuong(k);
        const lc = tkLoiCanh(), ld = tkLoiDinh();        // cạnh / đỉnh lỗi: nét đỏ dày
        if (lc.size) {
            ctx.save();
            ctx.setLineDash([]);
            ctx.strokeStyle = TH.bad;
            ctx.lineWidth = 4;
            tkCanh(k).forEach(([a, b], i) => {
                if (!lc.has(i)) return;
                const [x0, y0] = mmToCanvas(a[0], a[1]), [x1, y1] = mmToCanvas(b[0], b[1]);
                ctx.beginPath(); ctx.moveTo(x0, y0); ctx.lineTo(x1, y1); ctx.stroke();
            });
            ctx.restore();
        }
        ctx.setLineDash([]);
        k.forEach((p, i) => {
            const [x, y] = mmToCanvas(p[0], p[1]), r = i === tkChon ? 6 : 4;
            ctx.fillStyle = ld.has(i) ? TH.bad : (i === tkChon ? TH.pick : TH.bg);
            ctx.fillRect(x - r, y - r, 2 * r, 2 * r); ctx.strokeRect(x - r, y - r, 2 * r, 2 * r);
        });
        ctx.strokeStyle = tkNhap.sai ? TH.bad : TH.fg;
        for (const p of t) {
            const [x, y] = mmToCanvas(p[0], p[1]);
            ctx.beginPath(); ctx.arc(x, y, 6, 0, 2 * Math.PI); ctx.fill(); ctx.stroke();
        }
        if (typeof tkbVeNhan === "function") tkbVeNhan();      // số La Mã + tô sáng (bang_dinh.js)
        if (tkBamHien) {                                       // chỉ báo đang bám
            const [x, y] = mmToCanvas(tkBamHien.x, tkBamHien.y);
            ctx.strokeStyle = TH.pick; ctx.lineWidth = 2;
            ctx.beginPath(); ctx.arc(x, y, TK_BAM_PX * .75, 0, 2 * Math.PI); ctx.stroke();
            ctx.fillStyle = TH.pick;
            ctx.font = "11px system-ui, sans-serif";
            ctx.textAlign = "left"; ctx.textBaseline = "bottom";
            ctx.fillText("bám " + tkBamHien.nhan, x + 12, y - 8);
        }
    }
    ctx.restore();
}

// ----- chuột (CHỈ khi đang chỉnh sửa) -----
function tkGanDoan(px, py, a, b) {                          // px màn hình tới đoạn a-b (mm)
    const [ax, ay] = mmToCanvas(a[0], a[1]), [bx, by] = mmToCanvas(b[0], b[1]);
    const dx = bx - ax, dy = by - ay, l2 = dx * dx + dy * dy;
    const t = l2 ? Math.max(0, Math.min(1, ((px - ax) * dx + (py - ay) * dy) / l2)) : 0;
    return Math.hypot(px - ax - t * dx, py - ay - t * dy);
}
const tkGanDiem = (px, py, p) => { const [x, y] = mmToCanvas(p[0], p[1]); return Math.hypot(px - x, py - y); };

// -> tay nắm dưới con trỏ. Hai cạnh trùng nhau: con trỏ ở TRONG khung chạy lấy khung, ở ngoài lấy tường.
function tkTim(px, py) {
    const t = tkNhap.tuong, k = tkNhap.khung, [mx, my] = canvasToMm(px, py);
    const trongK = tkTrong(k, mx, my);
    const goc = t.findIndex(p => tkGanDiem(px, py, p) <= TK_GAN_GOC);
    const kgoc = k.findIndex(p => tkGanDiem(px, py, p) <= TK_GAN_GOC);
    if (kgoc >= 0 && (goc < 0 || trongK)) return { loai: "kgoc", k: kgoc };
    if (goc >= 0) return { loai: "goc", k: goc };
    const canhT = tkCanh(t).findIndex(([a, b]) => tkGanDoan(px, py, a, b) <= TK_GAN_CANH);
    const canhK = tkCanh(k).findIndex(([a, b]) => tkGanDoan(px, py, a, b) <= TK_GAN_CANH);
    if (canhK >= 0 && (canhT < 0 || trongK)) return { loai: "kcanh", k: canhK };
    return canhT >= 0 ? { loai: "canh", k: canhT } : null;
}

function tkConTro(h) {
    if (!h) return "";
    const doc = (pts, k) => { const [a, b] = tkCanh(pts)[k];
        return Math.abs(b[0] - a[0]) < Math.abs(b[1] - a[1]) ? "ew-resize" : "ns-resize"; };
    if (h.loai === "goc" || h.loai === "kgoc") return "move";
    return doc(h.loai === "kcanh" ? tkNhap.khung : tkNhap.tuong, h.k);
}

// true = đã nhận sự kiện
function tkChuotXuong(e) {
    if (!tkNhap || tkDangGhi || e.button === 1) return false;
    if (typeof tkbChot === "function") tkbChot();
    const h = tkTim(e.offsetX, e.offsetY);
    if (e.button === 2) {                       // chuột phải: góc tường = xoá (tối thiểu 3); đỉnh khung = bỏ bậc
        if (!h || (h.loai !== "goc" && h.loai !== "kgoc")) return false;
        if (e.preventDefault) e.preventDefault();
        if (h.loai === "goc") {
            if (tkNhap.tuong.length > 3) { tkGhiLs(); tkNhap.tuong.splice(h.k, 1); tkTinh(); draw(); }
        } else {
            const moi = tkXoaBuoc(tkNhap.khung, h.k);
            if (moi) { tkGhiLs(); tkNhap.khung = moi; tkTinh(); draw(); }
            else tkBao("Không bỏ được bậc ở đỉnh này.");
        }
        return true;
    }
    if (typeof tkbTuVe === "function" && e.button === 0) tkbTuVe(h);
    if (e.button !== 0 || !h) { tkChonDinh(-1); return false; }
    const [mx, my] = canvasToMm(e.offsetX, e.offsetY);
    // ẢNH CHỤP cả tường và diện tích chạy lúc bấm: mỗi lần rê chuột tính LẠI từ ảnh chụp này, nên một
    // phép kéo bị từ chối không để lại nửa vời, và kéo tiếp vẫn mượt.
    tkKeo = Object.assign(h, { mx, my, goc: tkNhap.tuong.map(p => p.slice()),
                               kgoc: tkNhap.khung.map(p => p.slice()), truoc: tkAnh() });
    tkChonDinh(h.loai === "kgoc" ? h.k : -1);
    return true;
}

// kéo -> true; không kéo thì chỉ đổi con trỏ -> false
function tkChuotDi(e) {
    if (!tkNhap || tkDangGhi) { canvas.style.cursor = ""; tkBamHien = null; return false; }
    if (!tkKeo) { canvas.style.cursor = tkConTro(tkTim(e.offsetX, e.offsetY)); tkBamHien = null; return false; }
    const h = tkKeo, t = tkNhap.tuong;
    let [mx, my] = canvasToMm(e.offsetX, e.offsetY);
    let tuDo = [true, true];                                // trục KHÔNG bị điểm bám giữ: đi theo bước 50
    if (h.loai === "goc" || h.loai === "canh") {            // tường: bám điểm / cạnh / lưới
        const b = tkDiemBam(e.offsetX, e.offsetY, h.loai === "goc" ? h.k : null);
        tkBamHien = b;
        if (b) {
            mx = b.x; my = b.y;
            tuDo = [b.nhan === "đường lưới ngang", b.nhan === "đường lưới dọc"];
        }
    }
    if (h.loai === "goc") t[h.k] = [tuDo[0] ? tkBuocKeo(mx) : Math.round(mx), tuDo[1] ? tkBuocKeo(my) : Math.round(my)];
    else if (h.loai === "canh") {                           // cạnh đứng chỉ đi ngang, cạnh nằm chỉ đi dọc
        const n = t.length, [a, b] = tkCanh(h.goc)[h.k];
        const truc = Math.abs(b[0] - a[0]) < Math.abs(b[1] - a[1]) ? 0 : 1;
        const d = tkBuocKeo(truc ? my - h.my : mx - h.mx);
        for (const k of [h.k, (h.k + 1) % n]) { t[k] = h.goc[k].slice(); t[k][truc] += d; }
        if (!tuDo[truc]) { t[h.k][truc] = Math.round(truc ? my : mx); t[(h.k + 1) % n][truc] = t[h.k][truc]; }
    } else {
        const ban = h.kgoc.map(p => p.slice());                // tính lại từ ảnh chụp lúc bấm chuột
        const p = h.loai === "kgoc" ? tkKeoKGoc(ban, h.k, mx, my) : tkKeoKCanh(ban, h.k, mx, my);
        const moi = tkKhungThu(ban);
        if (moi) {
            tkNhap.khung = moi;
            if (h.loai === "kgoc" && moi.length !== h.kgoc.length) tkChonDinh(-1);   // bậc vừa bị gộp
            tkKeoKhong = "";
        } else {
            tkKeoKhong = "Kéo tới đó thì diện tích chạy không còn là đa giác vuông – giữ chỗ cũ.";
        }
        tkBamHien = { x: p[0], y: p[1], nhan: "lưới ô 250 mm" };
    }
    tkToaVe(tkBamHien || { x: mx, y: my, nhan: "" });
    tkTinh();
    draw();
    return true;
}

function tkChuotNha() {
    const co = !!tkKeo, truoc = tkKeo && tkKeo.truoc;
    tkKeo = null; tkBamHien = null; tkKeoKhong = "";
    if (!co) return false;
    if (truoc && (!tkBang(truoc.tuong, tkNhap.tuong) || !tkBang(truoc.khung, tkNhap.khung)))
        tkLsDay(truoc);                            // một phép kéo = MỘT bước hoàn tác
    tkChonDinh(tkChon);                            // ô số theo đỉnh vừa kéo xong
    tkTinh();
    return true;
}

// nhấp đúp lên cạnh tường = thêm góc; lên cạnh khung = khoét một ô 250 mm
function tkNhapDoi(e) {
    if (!tkNhap || tkDangGhi) return false;
    const h = tkTim(e.offsetX, e.offsetY);
    if (!h || (h.loai !== "canh" && h.loai !== "kcanh")) return !!h;
    const [mx, my] = canvasToMm(e.offsetX, e.offsetY);
    if (h.loai === "kcanh") {
        const moi = tkKhuyet(tkNhap.khung, h.k, mx, my);
        if (moi) { tkGhiLs(); tkNhap.khung = moi; tkTinh(); draw(); }
        else tkBao("Cạnh này ngắn quá, không khoét thêm ô được.");
        return true;
    }
    if (tkNhap.tuong.length < TK_GOC_TOI_DA) {
        tkGhiLs();
        const [a, b] = tkCanh(tkNhap.tuong)[h.k];
        const dx = b[0] - a[0], dy = b[1] - a[1];
        const u = Math.max(0.05, Math.min(0.95, ((mx - a[0]) * dx + (my - a[1]) * dy) / (dx * dx + dy * dy)));
        tkNhap.tuong.splice(h.k + 1, 0, [Math.round(a[0] + u * dx), Math.round(a[1] + u * dy)]);
        tkTinh();
        draw();
    }
    return true;
}

// `loai` = "canh": lời nhắc màu cảnh báo (lưu được); mặc định màu lỗi (không lưu được).
function tkBao(s, loai) {
    const el = document.getElementById("tk-msg");
    if (!el) return;
    el.textContent = s;
    el.hidden = !s;
    el.classList.toggle("canh", loai === "canh");
    el.classList.toggle("err", loai !== "canh");
}

// nhóm "Chọn bản đồ": khoá khi xe / lộ trình đang chạy để chướng ngại, lộ trình không đổi giữa chừng
const MAP_KHOA = ["map-select", "btn-new", "btn-clone", "btn-rename", "btn-delete"];
function mapKhoaVe() {
    const dong = document.getElementById("map-lock");
    if (!dong) return;
    for (const id of MAP_KHOA) document.getElementById(id).disabled = tkChay;
    dong.hidden = !tkChay;
}

// trạng thái nút / dòng chữ
function tkVe() {
    const sua = document.getElementById("tk-sua");
    if (!sua) return;                          // trang cũ (chưa restart agv-map) không có mục này
    sua.disabled = !mapData || !!mapData.readonly || tkDangGhi;
    sua.classList.toggle("active", !!tkNhap);
    sua.setAttribute("aria-pressed", tkNhap ? "true" : "false");
    document.getElementById("tk-cn").disabled = !mapData || tkChay || tkDangGhi || tkKhongLuu();
    document.getElementById("tk-lock").hidden = !tkChay;
    document.getElementById("tk-huong").hidden = !tkNhap;
    const t = tkNhap ? tkNhap.tuong : tuongCua(mapData), b = tkBao4(t), k = tkKhungXem();
    const kb = tkBao4(k), no = tkOLap(k).size;
    document.getElementById("tk-so").textContent =
        `Tường: ${t.length} góc, ${b.x_max_mm - b.x_min_mm} × ${b.y_max_mm - b.y_min_mm} mm. `
        + `Diện tích chạy: ${k.length} góc, bao ${kb.x_max_mm - kb.x_min_mm} × ${kb.y_max_mm - kb.y_min_mm} mm, `
        + `${no} ô lập đường.`;
    tkFwVe(k);
    document.getElementById("tk-dung").textContent = tkDung ? "Đang dùng: " + tkDung.name : "";
    tkXuatVe();
    tkNhapVe();
    tkLoiVe();
    tkPhongVe();
    if (typeof tkbVe === "function") tkbVe();
}

// dòng trạng thái thiết kế: có lỗi (đỏ) / khung khác firmware (cam) / khớp (xanh)
function tkFwVe(k) {
    const el = document.getElementById("tk-fw");
    const loi = tkNhap ? (tkNhap.sai ? 1 : (tkNhap.kloi || []).length) : 0;
    el.hidden = !mapData;
    const khop = !loi && !tkLaFw(k) && tkKhopXe(k);
    el.className = (loi ? "err" : (tkLaFw(k) || khop) ? "ok" : "canh") + " small";
    el.textContent = loi ? `CHƯA LƯU ĐƯỢC: ${loi} lỗi`
        : tkLaFw(k) ? "LƯU ĐƯỢC – khung khớp firmware"
        : khop ? "LƯU ĐƯỢC – mã khung trùng phòng trong xe: chạy thật được"
        : "LƯU ĐƯỢC – nhưng khung khác firmware: chỉ mô phỏng, xe không chạy thật";
}

// "Xuất cấu hình phòng" chỉ xuất bản ĐÃ LƯU: tab còn nháp chưa lưu / lỗi đỏ thì khoá, tránh tưởng xuất bản đang sửa
const TK_XUAT_TIP = "Sinh ESP32_AGV/include/config_room.h từ diện tích chạy của bản đồ đang dùng. Chỉ ghi một file"
    + " mã nguồn trên Pi: xe KHÔNG đổi gì cho tới khi bạn tự build và nạp bằng Agvflash.";
function tkConNhap() {
    return tkDoiChua() || tkKhongLuu() || !!tkNhapDoc() || !!(tkDung && tkNhoDoc(TK_NHAP_KEY + tkDung.file))
        || (typeof tagNhap !== "undefined" && tagNhap !== null) || (typeof obChuaLuu === "function" && obChuaLuu());
}

function tkXuatVe() {
    const nx = document.getElementById("tk-xuat");
    if (!nx) return;
    const nhap = tkConNhap();
    nx.disabled = !mapData || tkChay || tkDangGhi || nhap;
    const t = nhap ? "Lưu map trước khi xuất" : TK_XUAT_TIP;
    if (nx._tip !== t) { nx._tip = t; nx.title = t; }
}

// thôi sửa (bản nháp đã tự lưu vẫn còn trong trình duyệt)
function tkNap() {
    if (!document.getElementById("tk-sua")) return;
    tkNhap = null; tkKeo = null; tkBamHien = null; tkKeoKhong = "";
    tkLs = []; tkLsSau = [];
    canvas.style.cursor = "";
    tkChonDinh(-1);
    tkBao("");
    tkVe();
}

// Thoát chỉnh sửa / đổi thẻ: KHÔNG mất gì – còn thay đổi chưa lưu thì nhắc ngay dưới nút.
function tkBoNhap() {
    if (!tkNhap || tkDangGhi) return;
    const con = tkDoiChua();
    tkNap();
    if (con) tkBao("Thoát chỉnh sửa khi còn thay đổi chưa lưu – bấm \"Khôi phục bản nháp\" để sửa tiếp.",
                   "canh");
    draw();
}

// `nhapCu` = true: mở lại bản nháp đã tự lưu thay vì bản đã lưu trên máy chủ
function tkSua(nhapCu) {
    if (!mapData || mapData.readonly || tkDangGhi) return;
    if (tkNhap) { tkBoNhap(); return; }
    const g = tkDaLuu(), d = nhapCu === true ? tkNhapDoc() : null;
    tkNhap = { tuong: (d ? d.tuong : g.tuong).map(p => [p[0], p[1]]),
               khung: (d ? d.khung : g.khung).map(p => [p[0], p[1]]),
               sai: false, ksai: "" };
    tkLs = []; tkLsSau = [];
    tkChonDinh(-1);
    tkTinh();
    draw();
}

function tkKhoiPhuc() {                              // nút "Khôi phục bản nháp"
    if (tkNhap || !tkNhapDoc()) return;
    tkSua(true);
}

function tkXoaNhap() {                               // nút "Bỏ bản nháp"
    if (tkNhap || !tkNhapDoc()) return;
    if (!confirm("Bỏ bản nháp chưa lưu của bản đồ này?")) return;
    tkNhoGhi(tkNhapKhoa(), null);
    tkBao("");
    tkVe();
}

function tkPhu(on) {
    tkDangGhi = on;
    document.getElementById("tk-busy").hidden = !on;
    for (const id of ["topbar", "main-row"]) { const el = document.getElementById(id); if (el) el.inert = on; }
}

// "Cập nhật map": ghi nháp (nếu có) + đặt bản đang xem làm bản đang dùng
async function tkCapNhat() {
    if (!mapData || tkChay || tkDangGhi) return;
    if (tkKhongLuu()) return;
    const than = tkNhap ? { tuong: tkNhap.tuong, khung: tkNhap.khung } : {};
    const ten = mapFile;
    tkPhu(true);
    tkVe();
    const { j, r } = await tkGui("/api/map/" + encodeURIComponent(ten) + "/dung", than);
    tkPhu(false);
    if (!j || !j.ok) { tkVe(); tkBao("Không cập nhật: " + tkLoiMay(j, r)); return; }
    tkDung = j.dang_dung;
    const mp = than.khung && !tkLaFw(than.khung) && !tkKhopXe(than.khung);
    tkNhoGhi(TK_NHAP_KEY + ten, null);               // đã lưu: bỏ bản nháp của bản đồ đó
    tkNap();
    if (mapFile === ten) {                           // đọc LẠI từ máy chủ, giữ nguyên khung nhìn
        const v = view;
        await loadMap(ten);
        setView(v);
    }
    // Khung tuỳ chỉnh LƯU ĐƯỢC (và mô phỏng được); chỉ chạy thật thì không, nên nói thẳng ra.
    tkBao(mp ? "Đã lưu. Khung khác firmware nên CHỈ MÔ PHỎNG: muốn chạy thật thì bấm"
             + " \"Xuất cấu hình phòng\" rồi build + nạp bằng Agvflash." : "", "canh");
    draw();
    if (typeof tagApply === "function") await tagApply();          // room_* trong apriltag.yaml vừa đổi
}

// POST JSON -> {j: thân trả về | null, r: đáp ứng | null khi mất kết nối / hết thời gian}
async function tkGui(url, than) {
    let j = null, r = null;
    try {
        r = await fetch(url, { method: "POST", headers: {"Content-Type": "application/json"},
                               body: JSON.stringify(than) });
        j = await r.json();
    } catch (e) {}
    return { j, r };
}

// nội dung lỗi ĐÚNG như máy chủ trả; "không trả lời" chỉ khi không nhận được đáp ứng nào
function tkLoiMay(j, r) {
    if (j && (j.info || j.ma_loi)) return j.info || j.ma_loi;
    return r ? `máy chủ lỗi HTTP ${r.status}, không kèm nội dung`
             : "máy chủ không trả lời (mất kết nối hoặc hết thời gian)";
}

// ---------------------------------------------------------------- hướng dẫn nạp firmware (huong_dan_nap.py)
let tkNapMa = null;                      // mã khung của khối đang hiện dưới nút

function tkEl(the, lop, chu) {
    const el = document.createElement(the);
    if (lop) el.className = lop;
    if (chu !== undefined) el.textContent = chu;
    return el;
}

// navigator.clipboard chỉ có trên https / localhost: trang mở qua http thì bôi đen rồi execCommand
async function tkChep(lenh, pre, bao) {
    let ok = false;
    try { await navigator.clipboard.writeText(lenh); ok = true; } catch (e) {}
    if (!ok) {
        try {
            const s = window.getSelection(), v = document.createRange();
            v.selectNodeContents(pre);
            s.removeAllRanges();
            s.addRange(v);
            ok = document.execCommand("copy") === true;
        } catch (e) {}
    }
    bao.textContent = ok ? "Đã chép" : "Trình duyệt chặn chép: bôi đen lệnh rồi chép tay";
    bao.className = ok ? "nap-bao ok" : "nap-bao err";
}

// một hàng "lệnh + nút Chép + dòng báo" trong khối `goc` (dùng chung: hướng dẫn nạp phòng và hộp SCAN, static/quet.js)
function tkLenhHang(goc, lenh) {
    const hang = goc.appendChild(tkEl("div", "nap-hang"));
    const pre = hang.appendChild(tkEl("pre", "nap-lenh", lenh));
    const nut = hang.appendChild(tkEl("button", "nap-chep", "Chép"));
    nut.type = "button";
    const bao = goc.appendChild(tkEl("div", "nap-bao"));
    nut.addEventListener("click", () => tkChep(lenh, pre, bao));
}

function tkNapKhoi(hd, mo) {
    const goc = tkEl("div", "nap-khoi");
    const dong = (lop, chu) => goc.appendChild(tkEl("div", lop, chu));
    if (mo) dong("canh", mo);
    if (hd.tieu_de) {                                     // config_room.h đúng của bản đồ này
        dong("dam nap-tieu-de", hd.tieu_de);
        for (const d of hd.dau) {
            const el = dong("nap-dong", d.chu);
            if (d.ma) el.appendChild(tkEl("code", "", d.ma));
        }
    } else {
        dong("dam", hd.tom_tat + (hd.ten_ban ? ` · bản ${hd.ten_ban}` : ""));
        if (hd.trong_kho) dong("dam", `Đã có bản ${hd.trong_kho} trong kho`);
        if (!hd.can_xuat) dong("", "Web không tự build hay nạp. Điều kiện nạp: xe ở trạng thái IDLE, kê bánh,"
                                   + " không cắm cáp USB.");
    }
    for (const c of hd.canh_bao) dong("canh", c);
    if (hd.can_xuat) return goc;
    hd.buoc.forEach((b, k) => {
        dong("nap-dau", `${k + 1}. ${b.tieu_de}`);
        for (const lenh of b.lenh) tkLenhHang(goc, lenh);
        if (b.ghi_chu) for (const g of b.ghi_chu.split("\n")) dong("nap-ghi", g);
    });
    return goc;
}

// khối thu gọn được ngay dưới nút "Xuất cấu hình phòng"
function tkNapHien(hd, mo, bung) {
    const d = document.getElementById("tk-nap"), than = document.getElementById("tk-nap-than");
    if (!d || !than) return;
    than.innerHTML = "";
    than.appendChild(tkNapKhoi(hd, mo));
    tkNapMa = hd.ma;
    d.hidden = false;
    d.open = !!bung;
}

// bấm dòng "Mã …" khi xe không (hoặc chưa báo) chạy đúng mã đó
async function tkNapTuDong() {
    const p = tkCtlInfo().phong;
    if (!p || p.khop === true) return;
    let j = null, r = null;
    try { r = await fetch("/api/phong/huong-dan"); j = await r.json(); } catch (e) {}
    if (!j || !j.ok) { tkBao("Không lấy được hướng dẫn nạp: " + tkLoiMay(j, r)); return; }
    tkNapHien(j, p.esp ? "Bản đồ này chưa có trong firmware – làm các bước sau."
                       : "Xe chưa báo phòng. Chưa nạp bản đồ này thì làm các bước sau.", true);
}

// ctl.js nạp SAU map.js: chỉ đọc `ctlInfo` khi nó đã tồn tại (trang chỉ xem không có ctl.js).
function tkCtlInfo() { return (typeof ctlInfo !== "undefined" && ctlInfo) ? ctlInfo : {}; }

// "Xuất cấu hình phòng": sinh config_room.h từ diện tích chạy của bản đồ ĐANG DÙNG (không phải nháp).
// Chỉ ghi một file mã nguồn trên Pi – xe không đổi gì cho tới khi người dùng tự build + nạp.
async function tkXuatPhong() {
    if (tkChay || tkDangGhi || tkConNhap()) return;
    const p = tkCtlInfo().phong || {};
    const ten = prompt("Tên phòng (a-z, 0-9, _ -):", p.ten_goi_y || "phong");
    if (ten === null) return;
    const { j, r } = await tkGui("/api/phong/xuat", { ten: ten });
    if (!j || !j.ok) { tkBao("Không xuất được: " + tkLoiMay(j, r)); return; }
    tkBao(j.huong_dan_loi ? "Đã ghi file, nhưng không sinh được hướng dẫn nạp: " + j.huong_dan_loi : "", "canh");
    if (j.huong_dan) tkNapHien(j.huong_dan, "", false);
    tkVe();
    // màn hẹp: ngăn kéo che hộp thoại
    const hep = typeof ctlNarrow === "function" && ctlNarrow() && typeof setPanel === "function";
    if (hep) setPanel("", false);
    // không sinh được hướng dẫn: vẫn báo đã ghi file
    await hoiMo(j.huong_dan ? "" : `Đã xuất cấu hình phòng\nPhòng: ${j.ten} · mã khung ${j.ma}\n`
        + "Firmware trên xe chưa thay đổi.",
        [["Đã hiểu", true]], "xuat", false, j.huong_dan ? tkNapKhoi(j.huong_dan) : null);
    if (hep) setPanel("map", false);
}

// dòng thông tin phòng trong thẻ "Thiết kế" (mã khung bản đồ / phòng trong xe)
function tkPhongVe() {
    const el = document.getElementById("tk-phong");
    if (!el) return;
    const p = tkCtlInfo().phong || null;
    const bam = !!p && p.khop !== true;                   // bấm được: hiện hướng dẫn nạp
    el.classList.toggle("bam", bam);
    el.tabIndex = bam ? 0 : -1;
    const nap = document.getElementById("tk-nap");
    if (nap && p && tkNapMa && tkNapMa !== p.ma) { tkNapMa = null; nap.hidden = true; }   // đổi bản đồ: bỏ khối cũ
    if (!p) { el.textContent = "Mã –"; return; }
    const xe = p.esp ? (p.khop ? "khớp xe" : "KHÁC xe") : "xe chưa báo";
    el.textContent = `Mã ${p.ma} · ${p.so_hinh}/${p.obst_max} hình cấm · ${xe}`;
    el.title = `Mã khung của bản đồ đang dùng: ${p.ma}. Diện tích chạy có ${p.so_hinh} hình cấm`
        + ` (chữ nhật; firmware nhận tối đa ${p.obst_max}). `
        + (p.esp ? `Xe đang nạp phòng "${p.esp.ten}", mã ${p.esp.ma}`
                   + (p.khop ? " – khớp, chạy thật được." : " – KHÁC bản đồ: chỉ mô phỏng.")
                 : "Xe chưa báo phòng (firmware cũ hơn 1.6.0): chỉ khung mặc định mới chạy thật được.")
        + (bam ? " Bấm để xem hướng dẫn nạp." : "");
}

// hỏi máy chủ bản đồ đang dùng
async function tkNapDung() {
    let j = null;
    try { j = await fetchJson("/api/map-dang-dung"); } catch (e) {}
    if (j && j.tuong) tkDung = j;
    tkVe();
}

// live.js gọi mỗi khung
function tkOnLive(d) {
    const lt = d && d.ctl && d.ctl.lo_trinh;
    const chay = !!((lt && lt.chay && !lt.tam_dung) || (d && d.sta && d.sta.mode === "RUN"));
    if (chay !== tkChay) { tkChay = chay; tkVe(); mapKhoaVe(); }
    else tkXuatVe();                        // nháp vật cản / tag đổi mà không qua tkVe
}

// ===== Vừa cả phòng / căn giữa gốc O / theo xe =====
function fitBox() {
    const b = mapData.bounds, room = mapData.room || {};
    for (const ly of (mapData.layers || [])) {        // lớp người dùng mở rộng -> vẫn vừa khung
        if (!ly.bounds) continue;
        room.x_min_mm = Math.min(room.x_min_mm === undefined ? ly.bounds.x_min_mm : room.x_min_mm, ly.bounds.x_min_mm);
        room.x_max_mm = Math.max(room.x_max_mm === undefined ? ly.bounds.x_max_mm : room.x_max_mm, ly.bounds.x_max_mm);
        room.y_min_mm = Math.min(room.y_min_mm === undefined ? ly.bounds.y_min_mm : room.y_min_mm, ly.bounds.y_min_mm);
        room.y_max_mm = Math.max(room.y_max_mm === undefined ? ly.bounds.y_max_mm : room.y_max_mm, ly.bounds.y_max_mm);
    }
    const t = tkBao4(tuongCua(mapData));
    return {
        x_min_mm: Math.min(b.x_min_mm, t.x_min_mm, room.x_min_mm === undefined ? b.x_min_mm : room.x_min_mm),
        x_max_mm: Math.max(b.x_max_mm, t.x_max_mm, room.x_max_mm === undefined ? b.x_max_mm : room.x_max_mm),
        y_min_mm: Math.min(b.y_min_mm, t.y_min_mm, room.y_min_mm === undefined ? b.y_min_mm : room.y_min_mm),
        y_max_mm: Math.max(b.y_max_mm, t.y_max_mm, room.y_max_mm === undefined ? b.y_max_mm : room.y_max_mm),
    };
}

function fitView() {
    if (!mapData) return;
    const hop = fitBox();
    setView(viewFitBounds(view, hop, 200));
    for (let k = 0; showTags && k < 10; k++) {           // thanh / chữ của tag sát mép còn tràn thì nới khung
        const t = tagTran();
        if (Math.max(...t) <= 0.5) return;           // tagTran đã chừa lề 2 px
        hop.x_min_mm -= t[0] / scale; hop.x_max_mm += t[1] / scale;
        hop.y_max_mm += t[2] / scale; hop.y_min_mm -= t[3] / scale;
        setView(viewFitBounds(view, hop, 200));
    }
}

// Nút "Căn giữa gốc O" (btn-center): đưa khung nhìn về gốc toạ độ (0, 0), GIỮ NGUYÊN mức zoom.
// Không đụng cờ "Theo xe" (đang bám xe thì khung nhìn quay lại xe ở khung live kế tiếp).
function centerOnOrigin() {
    setView(viewCenterOn(view, 0, 0));
}

const xeOday = () => (typeof xeVeTai === "function" ? xeVeTai() : typeof live !== "undefined" && live ? live.pose : null);     // chỗ đang VẼ xe

function centerOnVehicle() {
    const p = xeOday();
    if (!p) return false;
    setView(viewCenterOn(view, p.x_mm, p.y_mm));
    return true;
}

function setFollow(on) {
    followVehicle = !!on;
    const b = document.getElementById("btn-follow");
    if (b) {
        b.classList.toggle("active", followVehicle);
        if (b.setAttribute) b.setAttribute("aria-pressed", followVehicle ? "true" : "false");
    }
    if (typeof uiRemember === "function") uiRemember("follow", followVehicle ? "1" : "0");
}

// gọi mỗi khung vẽ: bám xe khi bật "Theo xe"
function followTick() {
    if (!followVehicle) return;
    const p = xeOday();
    if (!p) return;
    view = viewClampPan(viewCenterOn(view, p.x_mm, p.y_mm), mapData ? mapData.bounds : null);
    scale = view.scale;
}

// ===== Draw =====
// Các bước vẽ, dưới trước: [nhóm, tên, hàm, có gì để vẽ không (chỉ phần động)].
// Nhóm: "nen" = bản đồ, đổi khi có gì gọi draw() · "tren" = theo gói live · "dong" = đi theo hình xe, vẽ mỗi khung (muot.js).
function veBuoc() {
    const goi = (ten, f) => ["tren", ten, () => { if (typeof f() === "function") f()(); }];
    return [
        ["nen", "lop", drawLopBanDo],
        ["dong", "quet", () => { if (typeof drawQuetVong === "function") drawQuetVong(); },     // vòng phạm vi quét tag: dưới tag (live.js)
            () => !!quetVong()],
        ["nen", "tag", drawLopTag],
        // Lớp xe / nón camera / đường đi LUÔN nằm trên bản đồ (không nằm trong danh sách lớp).
        goi("duong", () => typeof drawLiveDuoi !== "undefined" && drawLiveDuoi),                // node, đích (live.js)
        ["dong", "noi", () => { if (typeof drawLiveNoi === "function") drawLiveNoi(); }, () => liveNoiCo()],
        goi("sua", () => typeof drawLiveGiua !== "undefined" && drawLiveGiua),                  // POSE_FIX, tag dự đoán
        ["dong", "xe", () => { if (typeof drawLiveXe === "function") drawLiveXe(); }],          // xe + nón camera
        goi("non", () => typeof drawVttNon !== "undefined" && drawVttNon),                      // nón + khung xe tại pose đang nhập (vitri.js)
        // ô / cạnh bị chướng ngại chặn: đi cùng lớp "Hình vẽ"
        goi("chan", () => typeof drawCtlChan !== "undefined" && layerHien(mapData, LAYER_HINH) && drawCtlChan),
        goi("thoat", () => typeof drawThoat !== "undefined" && drawThoat),                      // quạt hướng ra khỏi biên (thoat_bien.js)
        goi("chon", () => typeof drawCtlPick !== "undefined" && drawCtlPick),                   // lớp chọn đích (ctl.js)
        goi("lt", () => typeof drawLoTrinhVe !== "undefined" && drawLoTrinhVe),                 // lớp lộ trình, ô vừa chọn, xe ảo (lotrinh_ve.js)
        goi("quetlo", () => typeof drawQuetLo !== "undefined" && drawQuetLo),                   // lớp "Lộ trình dò tag" (quet_sua.js)
        goi("xeve", () => typeof drawXeVe !== "undefined" && drawXeVe),                         // neo + tay nắm hình xe đang sửa
        goi("dangve", () => drawDrawing),
        ["dong", "quetnhan", () => { if (typeof drawQuetNhan === "function") drawQuetNhan(); }, // "… m · chưa đặt" cạnh vòng quét (live.js)
            () => !!quetVong() && !!ctlQuetRNhan()],
        goi("onhan", () => typeof drawOSangNhan !== "undefined" && drawOSangNhan),
    ];
}

function drawLopBanDo() {
    // LỚP BẢN ĐỒ: layers[0] nằm TRÊN CÙNG nên vẽ SAU CÙNG -> chạy ngược danh sách.
    const ls = mapData.layers || [];
    for (let i = ls.length - 1; i >= 0; i--) {
        const ly = ls[i];
        if (!ly || ly.hien === false) continue;
        if (ly.id === LAYER_HINH) drawShapes();
        else if (ly.id === LAYER_BIEN) drawLayerBound(ly);
        else drawLayerArea(ly);
    }
    if (showLocZone) drawVungDinhVi();                 // vùng định vị được: trên các lớp diện tích, dưới tường
    drawTuong();                                       // khung tường nét liền, trên các lớp diện tích
}

function drawLopTag() {
    if (showTags) drawTags();
    if (showTags && typeof drawTagSel === "function") drawTagSel();   // tag đang chọn ở thẻ Tag (tags.js)
    if (typeof drawTagPick === "function") drawTagPick();             // thanh tag đang đặt, bám chuột (tags.js)
    if (showGrid) drawOrigin();                        // gốc (0,0) đi cùng ô "Lưới"
}

// Gọi khi có gì đổi. Vòng vẽ của muot.js đang chạy (xe di chuyển) thì khung kế vẽ thay, không vẽ hai lần.
function draw() {
    if (mapData) {
        obAssign();
        obRender();
        if (typeof muotNhanVe === "function" && muotNhanVe()) return;
    }
    veHet();
}

// vẽ thẳng mọi thứ lên bản đồ
function veHet() {
    if (typeof muotCu !== "undefined") muotCu = null;
    ctx.clearRect(0, 0, view.w, view.h);
    if (!mapData) return;
    for (const b of veBuoc()) b[2]();
}

// Màu của một lớp: `nen` / `khung` để trống = THEO TOKEN THEME (sáng / tối).
function layerNen(ly) {
    const k = ly.kieu || {};
    return k.nen || (ly.id === LAYER_CHAY ? TH.area : TH.real);
}
function layerKhung(ly) {
    const k = ly.kieu || {};
    return k.khung || (ly.id === LAYER_CHAY ? TH.wall : TH.realEdge);
}

// Một lớp diện tích: nền + khung theo kiểu nét của lớp. Lớp "Diện tích chạy" kéo theo lưới ô
// (nếu bật) và danh sách vật cản.
// Khung tuỳ chỉnh thay khung của lớp "Diện tích chạy"; khung mặc định giữ nguyên cách vẽ cũ.
// `bounds` = khung BAO của đa giác (dùng để kẹp / đo); hình tô lấy từ `dg`.
function lopChay(ly) {
    const k = tkKhungXem();
    return ly && ly.id === LAYER_CHAY && !tkLaFw(k)
        ? Object.assign({}, ly, { bounds: tkBao4(k), dg: k }) : ly;
}

// -> {x0, y0, nx, ny, cell, i0, j0, lop(i, j)} của lưới đang hiển thị (i, j = chỉ số theo gốc firmware)
function luoiXem(bMacDinh) {
    const g = mapData.grid, k = tkKhungXem();
    if (tkLaFw(k))
        return { x0: bMacDinh.x_min_mm, y0: bMacDinh.y_min_mm, nx: g.cells_x, ny: g.cells_y, cell: g.cell_mm,
                 i0: 0, j0: 0, lop: (i, j) => g.classification[i] && g.classification[i][j] };
    const [i0, i1, j0, j1] = tkOBao(k);
    const lop = (i, j) => {
        if (i < i0 || i >= i1 || j < j0 || j >= j1) return undefined;
        const d = tkCachBien(k, tkTamO(i, j)[0], tkTamO(i, j)[1]);
        return d < TK_LE_MM ? "blocked" : d < TK_QUAY_MM ? "no_turn" : "plan_ok";
    };
    return { x0: KHUNG_FW.x_min_mm + i0 * TK_O_MM, y0: KHUNG_FW.y_min_mm + j0 * TK_O_MM,
             nx: i1 - i0, ny: j1 - j0, cell: TK_O_MM, i0: i0, j0: j0, lop };
}

function drawLayerArea(ly) {
    ly = lopChay(ly);
    const b = ly.bounds;
    if (!b) return;
    const k = ly.kieu || {};
    ctx.save();
    // token theme đã mang alpha riêng; chỉ màu NGƯỜI DÙNG chọn mới nhân thêm alpha của lớp
    if (k.nen) ctx.globalAlpha = k.alpha === undefined ? 1 : k.alpha;
    ctx.fillStyle = layerNen(ly);
    if (ly.dg) {                                      // diện tích chạy là ĐA GIÁC vuông: tô theo đường biên
        ctx.beginPath();
        ly.dg.forEach((p, t) => { const q = mmToCanvas(p[0], p[1]);
            if (t) ctx.lineTo(q[0], q[1]); else ctx.moveTo(q[0], q[1]); });
        ctx.closePath();
        ctx.fill();
    } else {                                          // chữ nhật: giữ nguyên cách vẽ cũ
        const [x0, y0] = mmToCanvas(b.x_min_mm, b.y_max_mm);
        const [x1, y1] = mmToCanvas(b.x_max_mm, b.y_min_mm);
        ctx.fillRect(x0, y0, x1 - x0, y1 - y0);
    }
    ctx.globalAlpha = 1;

    ctx.lineWidth = Math.max(1, k.day || 2);
    ctx.strokeStyle = layerKhung(ly);
    ctx.setLineDash(layerDash(k.net, k.day));
    if (ly.dg) ctx.stroke();                          // đường biên đã dựng ở trên
    else {
        const canh = (ax, ay, bx, by) => {
            const p = mmToCanvas(ax, ay), q = mmToCanvas(bx, by);
            ctx.beginPath(); ctx.moveTo(p[0], p[1]); ctx.lineTo(q[0], q[1]); ctx.stroke();
        };
        canh(b.x_min_mm, b.y_min_mm, b.x_min_mm, b.y_max_mm);
        canh(b.x_max_mm, b.y_min_mm, b.x_max_mm, b.y_max_mm);
        canh(b.x_min_mm, b.y_min_mm, b.x_max_mm, b.y_min_mm);
        canh(b.x_min_mm, b.y_max_mm, b.x_max_mm, b.y_max_mm);
    }
    ctx.setLineDash([]);
    ctx.restore();

    if (ly.id === LAYER_CHAY) {
        if (showGrid && ly.luoi !== false) drawGrid(ly);
        drawObstacles();
    }
}

// Lưới ô 250 mm: nét ĐỒNG BỘ với lớp "Diện tích chạy". Ô không tô riêng – mọi ô cùng màu nền của lớp đó.
// Màu ô ngoài biên lập đường / cấm quay thuộc lớp "Biên giới hạn" (drawLayerBound).
function drawGrid(ly) {
    const g = mapData.grid;
    if (!g || !g.classification) return;
    const b = ly && ly.bounds ? ly.bounds : mapData.bounds;
    const k = (ly && ly.kieu) || {};
    const mau = layerNen(ly || { id: LAYER_CHAY });
    const nen = nenVungChay();
    const l = luoiXem(b);
    for (let i = 0; i < l.nx; i++) {
        for (let j = 0; j < l.ny; j++) {
            const x0 = l.x0 + i * l.cell;
            const y0 = l.y0 + j * l.cell;
            const [cx, cy] = mmToCanvas(x0, y0 + l.cell);
            const sz = l.cell * scale;
            ctx.strokeStyle = layerKhung(ly || { id: LAYER_CHAY });
            ctx.globalAlpha = 0.55;
            ctx.lineWidth = luoiRong(k);
            ctx.setLineDash(layerDash(k.net, Math.max(1, (k.day || 2) / 2)));
            ctx.strokeRect(cx, cy, sz, sz);
            ctx.setLineDash([]);
            ctx.globalAlpha = 1;
            // chỉ số ô
            if (scale > 0.08) {
                // chữ đen / trắng theo độ chói của nền ô (tương phản ≥ 4,5:1)
                ctx.fillStyle = themeTextOn(mau, nen);
                ctx.globalAlpha = 0.75;
                ctx.font = `${Math.max(8, sz * 0.18)}px monospace`;
                ctx.textAlign = "center";
                ctx.fillText(`${i + l.i0},${j + l.j0}`, cx + sz / 2, cy + sz / 2 + 4);
                ctx.globalAlpha = 1;
            }
        }
    }
}

// Lớp "Vùng định vị được" (ô tích thẻ Hiển thị, MẶC ĐỊNH TẮT): tô nhạt ô mà TÂM Ô cách ít nhất MỘT tag
// trong tầm khoảng cách của DỊCH VỤ định vị (`min_dist_m` … `max_dist_m` của apriltag.yaml, lấy qua
// /api/loc-nguong – không viết cứng ở đây).
// CHỈ HIỂN THỊ và CHỈ XÉT KHOẢNG CÁCH PHẲNG: chưa xét hướng camera, tầm nhìn, vật che, chênh cao tag.
// Vì vậy ô được tô là điều kiện CẦN, không phải đủ, để xe định vị được ở đó.
function drawVungDinhVi() {
    const ng = locNguong, g = mapData.grid;
    if (!ng || ng.loi || ng.min_m === null || !g || !mapData.tags || !mapData.tags.length) return;
    const ly = lopChay(layerFind(mapData, LAYER_CHAY));
    const l = luoiXem((ly && ly.bounds) || mapData.bounds);
    const minMm = 1000 * ng.min_m;
    const maxMm = (t) => 1000 * ((ng.tags && ng.tags[t.id] !== undefined) ? ng.tags[t.id] : ng.max_m);
    ctx.save();
    ctx.fillStyle = TH.locZone;
    for (let i = 0; i < l.nx; i++) {
        for (let j = 0; j < l.ny; j++) {
            const tx = l.x0 + (i + 0.5) * l.cell, ty = l.y0 + (j + 0.5) * l.cell;
            if (!mapData.tags.some(t => {
                const d = Math.hypot(t.x_mm - tx, t.y_mm - ty);
                return d >= minMm && d <= maxMm(t);
            })) continue;
            const [cx, cy] = mmToCanvas(l.x0 + i * l.cell, l.y0 + (j + 1) * l.cell);
            ctx.fillRect(cx, cy, l.cell * scale, l.cell * scale);
        }
    }
    ctx.restore();
}

// Lớp "Biên giới hạn" (mặc định tắt): tô ô ngoài biên lập đường / ô cấm quay < 350 mm và nét biên y TẠM.
// CHỈ hiển thị – giới hạn của firmware và bộ lập đường không đổi.
// MỌI ô bị chặn (ngoài biên / cấm quay của viền khung, ô do chướng ngại) cùng một màu + α,
// chọn ở lớp "Diện tích chạy".
function kieuOChan() {
    const ly = mapData && layerFind(mapData, LAYER_CHAY), k = (ly && ly.kieu) || {};
    return { mau: themeHex(k.chan || TH.obst), alpha: typeof k.chan_alpha === "number" ? k.chan_alpha : 0.25 };
}

function drawLayerBound(ly) {
    const k = ly.kieu || {}, g = mapData.grid;
    const chay = layerFind(mapData, LAYER_CHAY);
    const b = (chay && chay.bounds) || mapData.bounds;
    if (!b) return;
    const l = g && g.classification ? luoiXem(b) : null, bx = chay ? lopChay(chay).bounds || b : b;
    ctx.save();
    ctx.globalAlpha = k.alpha === undefined ? 1 : k.alpha;
    if (g && g.classification) {
        const chan = kieuOChan();
        const mau = { blocked: chan.mau, no_turn: chan.mau };
        ctx.save();
        ctx.globalAlpha = chan.alpha;
        const sz = l.cell * scale;
        for (let i = 0; i < l.nx; i++) {
            for (let j = 0; j < l.ny; j++) {
                const m = mau[l.lop(i + l.i0, j + l.j0)];
                if (!m) continue;
                const [cx, cy] = mmToCanvas(l.x0 + i * l.cell, l.y0 + (j + 1) * l.cell);
                ctx.fillStyle = m;
                ctx.fillRect(cx, cy, sz, sz);
            }
        }
        ctx.restore();
    }
    if (mapData.bounds && mapData.bounds.y_is_wall === false) {     // biên y: giới hạn tạm, không phải tường
        ctx.strokeStyle = k.khung || TH.boundTemp;
        ctx.lineWidth = Math.max(1, k.day || 2);
        ctx.setLineDash(layerDash(k.net, k.day));
        for (const y of [bx.y_min_mm, bx.y_max_mm]) {
            const p = mmToCanvas(bx.x_min_mm, y), q = mmToCanvas(bx.x_max_mm, y);
            ctx.beginPath(); ctx.moveTo(p[0], p[1]); ctx.lineTo(q[0], q[1]); ctx.stroke();
        }
        ctx.setLineDash([]);
    }
    ctx.restore();
}

function drawObstacles() {
    if (!mapData.obstacles) return;
    ctx.fillStyle = TH.obst;
    for (const obs of mapData.obstacles) {
        const [cx, cy] = mmToCanvas(obs[0], obs[3]);
        const w = (obs[2] - obs[0]) * scale;
        const h = (obs[3] - obs[1]) * scale;
        ctx.fillRect(cx, cy, w, h);
    }
}

// ===== Nhiều tag cùng chỗ, chỉ khác z (2.0.0) =====
// Cùng chỗ = |Δx| và |Δy| ≤ TAG_TRUNG_MM. Mỗi chùm vẽ MỘT thanh + MỘT nhãn "N Tag" (không chồng số).
const TAG_TRUNG_MM = 1;
const TAG_CO_MD_MM = 169;                               // size_mm thiếu thì lấy mặc định này

function tagChum(tags) {
    const out = [];
    for (const t of tags || []) {
        const c = out.find(u => Math.abs(u.x_mm - t.x_mm) <= TAG_TRUNG_MM
                             && Math.abs(u.y_mm - t.y_mm) <= TAG_TRUNG_MM);
        if (c) {
            c.tags.push(t);
            c.size_mm = Math.max(c.size_mm, t.size_mm || TAG_CO_MD_MM);
        } else {
            out.push({ x_mm: t.x_mm, y_mm: t.y_mm, size_mm: t.size_mm || TAG_CO_MD_MM, tags: [t] });
        }
    }
    return out;
}

// ===== Hình tag trên bản đồ: THANH chữ nhật nhìn từ trên xuống. MỌI chỗ vẽ / bấm tag dùng chung `tagHinh`. =====
// Cạnh trước nằm đúng toạ độ mặt tag, phần dày lùi về sau mặt tag. Chỉ là hình vẽ: không liên quan size_mm, định vị.
const TAG_DAI_O = 1;                                    // dài dọc mặt tag, theo cạnh ô lưới
const TAG_DAY_O = 1 / 4;                                // dày, theo cạnh ô lưới
const TAG_BAM_MIN_PX = 24;                              // mỗi chiều vùng bấm tối thiểu
const TAG_CHU_MIN_PX = 10, TAG_CHU_O = 0.3;             // cỡ chữ: px tối thiểu, phần cạnh ô
const TAG_CHU_KHE_PX = 4;                               // khe giữa đầu mũi tên và chữ
const TAG_YAW_TUONG = { "+x": 180, "-x": 0, "+y": -90, "-y": 90 };

const tagOMm = () => (mapData && mapData.grid && mapData.grid.cell_mm) || TK_O_MM;

// hướng pháp tuyến mặt tag (vào phòng), độ: yaw_deg; thiếu thì suy từ −zt, rồi từ tên tường
function tagYaw(t) {
    if (t.yaw_deg !== undefined && t.yaw_deg !== null) return t.yaw_deg;
    if (t.zt) return Math.atan2(-t.zt[1], -t.zt[0]) * 180 / Math.PI;
    return TAG_YAW_TUONG[t.tuong] || 0;
}

// -> px CSS: x, y = điểm giữa cạnh trước; n = pháp tuyến, d = dọc mặt tag (vectơ đơn vị trên canvas, y xuống);
//    dai, day; tam = tâm thanh; mui = chiều dài mũi tên pháp tuyến
function tagHinh(t) {
    const [x, y] = mmToCanvas(t.x_mm, t.y_mm), g = tagYaw(t) * Math.PI / 180;
    const n = [Math.cos(g), -Math.sin(g)], o = sanPx(tagOMm());
    const dai = o * TAG_DAI_O, day = o * TAG_DAY_O;
    return { x, y, n, d: [-n[1], n[0]], dai, day, tam: [x - n[0] * day / 2, y - n[1] * day / 2],
             mui: sanPx(t.size_mm || TAG_CO_MD_MM) };
}

// 4 góc của thanh, nới đều `le` px
function tagGoc(h, le) {
    const a = h.dai / 2 + (le || 0), b = h.day / 2 + (le || 0);
    return [[-a, b], [a, b], [a, -b], [-a, -b]].map(([u, v]) =>
        [h.tam[0] + u * h.d[0] + v * h.n[0], h.tam[1] + u * h.d[1] + v * h.n[1]]);
}

function tagDuongVien(h, le) {
    ctx.beginPath();
    tagGoc(h, le).forEach((p, k) => { if (k) ctx.lineTo(p[0], p[1]); else ctx.moveTo(p[0], p[1]); });
    ctx.closePath();
}

// chữ của tag: luôn đứng thẳng, nằm trước mặt tag, quá đầu mũi tên. x, y = tâm chữ; rong tính theo phông đơn cách
function tagNhanHop(h, chu) {
    const co = Math.max(TAG_CHU_MIN_PX, Math.min(20, h.dai * TAG_CHU_O));
    const rong = chu.length * Math.ceil(co * 0.62);      // trình duyệt làm tròn bề rộng từng ký tự
    const xa = h.mui + TAG_CHU_KHE_PX + Math.abs(h.n[0]) * rong / 2 + Math.abs(h.n[1]) * co / 2;
    return { x: h.x + h.n[0] * xa, y: h.y + h.n[1] * xa, rong, cao: co, co };
}

function tagVeNhan(h, chu) {
    const k = tagNhanHop(h, chu), nen = nenVungChay();
    ctx.font = `bold ${k.co}px monospace`;
    ctx.textAlign = "center"; ctx.textBaseline = "middle";
    ctx.lineJoin = "round"; ctx.lineWidth = 3; ctx.setLineDash([]);
    ctx.strokeStyle = nen;                              // viền màu nền: đọc được khi đè lên lưới / chỉ số ô
    if (ctx.strokeText) ctx.strokeText(chu, k.x, k.y);
    ctx.fillStyle = themeTextOn(nen);
    ctx.fillText(chu, k.x, k.y);
}

function tagVeMuiTen(h) {
    ctx.strokeStyle = TH.tagNormal;
    ctx.lineWidth = 2;
    ctx.beginPath(); ctx.moveTo(h.x, h.y); ctx.lineTo(h.x + h.n[0] * h.mui, h.y + h.n[1] * h.mui); ctx.stroke();
}

const tagChumChu = c => (c.tags.length > 1 ? `${c.tags.length} Tag` : `${c.tags[0].id}`);
const tagChumHinh = c => tagHinh(Object.assign({}, c.tags[0], { x_mm: c.x_mm, y_mm: c.y_mm, size_mm: c.size_mm }));
// tag đề xuất: hướng theo tường sẽ dán (yaw_tuong_deg, thiếu thì theo tên tường)
const tagMoiHinh = d => tagHinh({ x_mm: d.x_mm, y_mm: d.y_mm, size_mm: d.size_mm, tuong: d.tuong, yaw_deg: d.yaw_tuong_deg });

// Chùm tag tại (mx, my) mm: trong thanh đã xoay, mỗi chiều nới tới TAG_BAM_MIN_PX; nhiều tag thì lấy tâm gần nhất.
function tagChumTai(mx, my) {
    const [px, py] = mmToCanvas(mx, my), EPS = 0.01;
    let tot = null, xa = Infinity;
    for (const c of tagChum(mapData && mapData.tags)) {
        const h = tagChumHinh(c), dx = px - h.tam[0], dy = py - h.tam[1];
        if (Math.abs(dx * h.d[0] + dy * h.d[1]) > Math.max(h.dai, TAG_BAM_MIN_PX) / 2 + EPS
            || Math.abs(dx * h.n[0] + dy * h.n[1]) > Math.max(h.day, TAG_BAM_MIN_PX) / 2 + EPS) continue;
        const r = Math.hypot(dx, dy);
        if (r < xa) { xa = r; tot = c; }
    }
    return tot;
}

// Tag sát mép: phần thanh / chữ tràn khỏi khung nhìn, px mỗi phía [trái, phải, trên, dưới]. Tag ở hẳn ngoài khung: bỏ qua.
function tagTran() {
    const LE = 2, tran = [0, 0, 0, 0];
    const xet = (h, chu) => {
        if (h.x < 0 || h.x > view.w || h.y < 0 || h.y > view.h) return;
        const k = tagNhanHop(h, chu);
        for (const [x, y] of tagGoc(h, LE).concat([[k.x - k.rong / 2 - LE, k.y - k.cao / 2 - LE],
                                                   [k.x + k.rong / 2 + LE, k.y + k.cao / 2 + LE]])) {
            tran[0] = Math.max(tran[0], -x); tran[1] = Math.max(tran[1], x - view.w);
            tran[2] = Math.max(tran[2], -y); tran[3] = Math.max(tran[3], y - view.h);
        }
    };
    for (const c of tagChum(mapData.tags)) xet(tagChumHinh(c), tagChumChu(c));
    if (typeof tinTagMoi === "function") for (const d of tinTagMoi()) xet(tagMoiHinh(d), `${d.id}?`);
    return tran;
}

function drawTags() {
    if (!mapData.tags) return;
    const ds = tagChum(mapData.tags).map(c => ({ c, h: tagChumHinh(c) }));
    ctx.save();
    for (const { c, h } of ds) {
        // màu theo điểm tin cậy (tintag.js): đạt / chưa rõ / nghi dời; chưa xếp loại -> màu tag thường
        const mauTin = (typeof tinTagMau === "function" && c.tags.length === 1) ? tinTagMau(c.tags[0].id) : null;
        tagDuongVien(h);
        ctx.fillStyle = mauTin || TH.tag;
        ctx.fill();
        ctx.strokeStyle = TH.tagEdge;
        ctx.lineWidth = typeof quetTrong === "function" && quetTrong(c.x_mm, c.y_mm) ? 2.5 : 1;   // trong vòng quét: viền đậm
        ctx.stroke();
        tagVeMuiTen(h);
    }
    for (const { c, h } of ds) tagVeNhan(h, tagChumChu(c));           // chữ sau cùng: không bị thanh khác che
    ctx.restore();
    drawTagMoi();
}

// Tag MỚI đang được đề xuất (chưa có trong apriltag.yaml): thanh nét ĐỨT màu tím + "ID?" – chỉ là đề xuất,
// phải bấm "Áp dụng các dòng đã chọn" ở thẻ Tag mới thành tag thật.
function drawTagMoi() {
    if (typeof tinTagMoi !== "function") return;
    for (const d of tinTagMoi()) {
        const h = tagMoiHinh(d);
        ctx.save();
        tagDuongVien(h);
        ctx.setLineDash([5, 4]);
        ctx.strokeStyle = TH.tagMoi;
        ctx.lineWidth = 2;
        ctx.stroke();
        ctx.setLineDash([]);
        tagVeMuiTen(h);
        tagVeNhan(h, `${d.id}?`);
        ctx.restore();
    }
}

// Độ dày đường lưới ô (px) theo thuộc tính "dày" của lớp "Diện tích chạy".
const luoiRong = k => Math.max(0.5, ((k && k.day) || 2) / 2.5);

// Gốc (0,0): dấu thập trục toạ độ đúng tại (0,0) mm (không bám lưới), mỗi nhánh 1 ô; nét dày gấp 2 đường lưới;
// đen ở giao diện sáng, trắng ở giao diện tối.
const GOC_NHANH_MM = 250;
function drawOrigin() {
    const [cx, cy] = mmToCanvas(0, 0);
    const [xp] = mmToCanvas(GOC_NHANH_MM, 0), [xm] = mmToCanvas(-GOC_NHANH_MM, 0);
    const [, yp] = mmToCanvas(0, GOC_NHANH_MM), [, ym] = mmToCanvas(0, -GOC_NHANH_MM);
    const mau = themeTextOn(TH.bg);
    const lop = mapData && layerFind(mapData, LAYER_CHAY);
    ctx.save();
    ctx.setLineDash([]);
    ctx.strokeStyle = mau; ctx.lineWidth = 2 * luoiRong(lop && lop.kieu);
    ctx.beginPath(); ctx.moveTo(xm, cy); ctx.lineTo(xp, cy); ctx.moveTo(cx, yp); ctx.lineTo(cx, ym); ctx.stroke();
    // chữ đậm, cỡ bằng nhãn ô lưới
    ctx.fillStyle = mau; ctx.font = `700 ${Math.max(8, 45 * scale)}px monospace`;
    const chu = (t, x, y, ngang, doc) => { ctx.textAlign = ngang; ctx.textBaseline = doc; ctx.fillText(t, x, y); };
    chu("+x", xp + 4, cy, "left", "middle");
    chu("\u2212x", xm - 4, cy, "right", "middle");
    chu("+y", cx, yp - 3, "center", "bottom");
    chu("\u2212y", cx, ym + 3, "center", "top");
    chu("O", cx + 4, cy - 3, "left", "bottom");
    ctx.restore();
}

// Đỉnh thật của một hình (hình vuông lưu 2 góc -> trả 4 đỉnh)
function shapeDinh(s) {
    if (s.type === "rect" && s.points.length >= 2) {
        const p0 = s.points[0], p1 = s.points[1];
        return [[p0[0], p0[1]], [p1[0], p0[1]], [p1[0], p1[1]], [p0[0], p1[1]]];
    }
    return s.type === "line" ? s.points.slice(0, 2) : s.points;
}

function shapeKin(s) {
    return s.type === "rect" || (s.type === "poly" && !!s.closed);
}

// Vẽ một đường gấp khúc theo mm
function veDuong(pts, kin) {
    ctx.beginPath();
    let q = mmToCanvas(pts[0][0], pts[0][1]);
    ctx.moveTo(q[0], q[1]);
    for (let k = 1; k < pts.length; k++) {
        q = mmToCanvas(pts[k][0], pts[k][1]);
        ctx.lineTo(q[0], q[1]);
    }
    if (kin) ctx.closePath();
}

// QUẦNG CHỌN: lớp nằm DƯỚI hình gốc, cùng hình dạng / màu / kiểu nét, mờ 50 %, lớn hơn 10 %
// (ít nhất 6 px màn hình). CHỈ để hiển thị – không lưu vào file, không ảnh hưởng hit-test.
function drawHalo(s) {
    const dinh = shapeDinh(s);
    if (dinh.length < 2) return;
    const kin = shapeKin(s);
    ctx.save();
    ctx.globalAlpha = 0.5;
    ctx.lineCap = "round"; ctx.lineJoin = "round";
    ctx.strokeStyle = shapeStroke(s);
    if (kin) {
        ctx.lineWidth = Math.max(1, s.width_mm * scale);
        veDuong(geomHaloPoints(dinh, true, scale), true);
        ctx.save();
        ctx.globalAlpha = 0.5 * shapeAlpha(s);
        ctx.fillStyle = shapeFill(s);
        ctx.fill();
        ctx.restore();
        ctx.stroke();
    } else {
        // đoạn thẳng / gấp khúc hở: cùng đường, chỉ DÀY hơn
        ctx.lineWidth = Math.max(1, geomHaloWidth(s.width_mm, scale) * scale);
        veDuong(dinh, false);
        ctx.stroke();
    }
    ctx.restore();
}

// Viền quanh ô vật cản tự động: hình vuông to 1,5 lần ô (375 × 375 mm), cùng tâm, nền mờ, nằm DƯỚI ô.
// Đánh dấu vùng CAUTION. CHỈ là hình vẽ: không lưu, không chặn đường (ô tự động chỉ chặn đúng ô của nó).
// Màu, α, bật / tắt: lớp "Viền CAUTION 375 mm" (LT.vien, lotrinh_ve.js).
const VIEN_TU_DONG = 1.5;
function vienTuDong(s) {            // -> [x0, y0, x1, y1] mm, hoặc null
    if (!s.tu_dong || s.an || s.type !== "rect" || s.points.length < 2) return null;
    const [[ax, ay], [bx, by]] = s.points;
    const cx = (ax + bx) / 2, cy = (ay + by) / 2;
    const dx = Math.abs(bx - ax) / 2 * VIEN_TU_DONG, dy = Math.abs(by - ay) / 2 * VIEN_TU_DONG;
    return [cx - dx, cy - dy, cx + dx, cy + dy];
}
function drawVienTuDong(ds) {
    if (typeof LT === "undefined" || !LT.vien.hien) return;
    ctx.save();
    ctx.globalAlpha = LT.vien.alpha;
    for (const s of ds || shapes) {
        const v = vienTuDong(s);
        if (!v) continue;
        const [x0, y0] = mmToCanvas(v[0], v[3]), [x1, y1] = mmToCanvas(v[2], v[1]);
        ctx.fillStyle = LT.vien.mau || s.fill || TH.warn;
        ctx.fillRect(x0, y0, x1 - x0, y1 - y0);
    }
    ctx.restore();
}

function drawShapes() {
    const duoi = typeof ltVatDuoi === "function" ? ltVatDuoi() : ["vien", "vat"];      // dưới cùng trước
    const vat = duoi.indexOf("vat"), vien = duoi.indexOf("vien"), vienTren = vat >= 0 && vien > vat;
    if (vien >= 0 && !vienTren) drawVienTuDong();
    shapes.forEach((s, idx) => { if (vat >= 0 || !s.tu_dong) drawHinh(shapeNorm(s), idx === selectedIdx); });
    if (vienTren) drawVienTuDong();
}

// lớp "Ô vật cản tự động" khi được kéo lên trên lớp lộ trình khác
function drawVatTuDong() {
    shapes.forEach((s, idx) => { if (s.tu_dong) drawHinh(shapeNorm(s), idx === selectedIdx); });
}

function drawHinh(s, dangChon) {
    // "Ẩn" (và lớp ô tự động đang tắt) vẫn chặn đường: còn viền mờ. Hình đang chọn thì vẫn vẽ đủ
    if (s.an || (s.tu_dong && !dangChon && typeof LT !== "undefined" && !LT.vat.hien)) { drawShapeAn(s); return; }
    // hình đang chọn: quầng vẽ TRƯỚC nên nằm DƯỚI hình gốc; hình gốc giữ nguyên màu / nét
    if (dangChon) drawHalo(s);
    ctx.save();
    ctx.strokeStyle = shapeStroke(s);
    ctx.lineWidth = Math.max(1, s.width_mm * scale);
    ctx.lineCap = "round"; ctx.lineJoin = "round";

    const toNen = () => {
        ctx.save();
        ctx.globalAlpha = shapeAlpha(s);
        ctx.fillStyle = shapeFill(s);
        ctx.fill();
        ctx.restore();
    };

    if (s.type === "line" && s.points.length >= 2) {
        veDuong(s.points.slice(0, 2), false);
        ctx.stroke();
    } else if (s.type === "rect" && s.points.length >= 2) {
        veDuong(shapeDinh(s), true);
        toNen(); ctx.stroke();
    } else if (s.type === "poly" && s.points.length >= 2) {
        veDuong(s.points, !!s.closed);
        if (s.closed) toNen();
        ctx.stroke();
    }
    // dấu khoá: biểu tượng "i-lock" nhỏ ở GÓC hình (dùng chung path với sprite)
    if (s.locked) {
        const q = mmToCanvas(s.points[0][0], s.points[0][1]);
        drawIcon(ctx, "i-lock", q[0], q[1], sanPx(80), shapeStroke(s));
    }
    // Nhãn ô tự động ("Cản T 17:01"): MỘT dòng, cỡ theo mm bản đồ (phóng cùng zoom), đặt NGAY TRÊN
    // mép trên của hình. Trước đây vẽ 2 dòng `11px` cứng ở TÂM ô, đúng chỗ chỉ số ô (i,j) -> đè nhau.
    if (s.tu_dong && s.points.length >= 2) {
        const xs = s.points.map(p => p[0]), ys = s.points.map(p => p[1]);
        const q = mmToCanvas((Math.min(...xs) + Math.max(...xs)) / 2, Math.max(...ys));
        const px = Math.max(OB_CHU_PX_MIN, shapeChuMm(s) * scale);
        ctx.fillStyle = TH.fg;
        ctx.font = px + "px sans-serif";
        ctx.textAlign = "center";
        ctx.textBaseline = "bottom";
        ctx.fillText(obNhanTuDong(s), q[0], q[1] - OB_CHU_LE_PX);
        ctx.textBaseline = "alphabetic";
    }
    ctx.restore();
}

// hình đang ẩn: chỉ viền mảnh, mờ, không nền, không chọn được
function drawShapeAn(s) {
    if (s.points.length < 2) return;
    ctx.save();
    ctx.globalAlpha = .3;
    ctx.strokeStyle = shapeStroke(s);
    ctx.lineWidth = 1;
    if (s.type === "line") veDuong(s.points.slice(0, 2), false);
    else if (s.type === "rect") veDuong(shapeDinh(s), true);
    else veDuong(s.points, !!s.closed);
    ctx.stroke();
    ctx.restore();
}

function drawDrawing() {
    if (!drawing || drawing.points.length < 1) return;
    const pts = drawing.points;
    ctx.save();
    ctx.strokeStyle = TH.draw; ctx.lineWidth = 2;
    ctx.setLineDash([6, 4]);
    if (drawing.type === "line" && pts.length === 2) {
        const [ax, ay] = mmToCanvas(pts[0][0], pts[0][1]);
        const [bx, by] = mmToCanvas(pts[1][0], pts[1][1]);
        ctx.beginPath(); ctx.moveTo(ax, ay); ctx.lineTo(bx, by); ctx.stroke();
    } else if (drawing.type === "rect" && pts.length === 2) {
        const [ax, ay] = mmToCanvas(pts[0][0], Math.max(pts[0][1], pts[1][1]));
        const w = (pts[1][0] - pts[0][0]) * scale;
        const h = Math.abs(pts[1][1] - pts[0][1]) * scale;
        ctx.strokeRect(ax, ay, w, h);
    } else if (drawing.type === "poly") {
        ctx.beginPath();
        let q = mmToCanvas(pts[0][0], pts[0][1]);
        ctx.moveTo(q[0], q[1]);
        for (let k = 1; k < pts.length; k++) {
            q = mmToCanvas(pts[k][0], pts[k][1]);
            ctx.lineTo(q[0], q[1]);
        }
        if (drawing.hover) {                      // đoạn đang kéo theo con trỏ
            q = mmToCanvas(drawing.hover[0], drawing.hover[1]);
            ctx.lineTo(q[0], q[1]);
        }
        ctx.stroke();
        // vòng gợi ý "bấm vào đây để khép"
        if (pts.length >= 3) {
            const a = mmToCanvas(pts[0][0], pts[0][1]);
            ctx.setLineDash([]);
            ctx.beginPath(); ctx.arc(a[0], a[1], POLY_CLOSE_PX, 0, Math.PI * 2); ctx.stroke();
        }
    }
    ctx.restore();
}

// ===== API =====
// Đọc: KHÔNG dùng bộ nhớ đệm (máy chủ cũng trả Cache-Control: no-store cho /api/).
async function fetchJson(url, opts) {
    const r = await fetch(url, opts || { cache: "no-store" });
    return r.json();
}

async function loadMapList() {
    const sel = document.getElementById("map-select");
    const maps = await fetchJson("/api/maps");
    sel.innerHTML = "";
    for (const m of maps) {
        const opt = document.createElement("option");
        opt.value = m.file;
        opt.textContent = m.name + (m.readonly ? " (mặc định)" : "")
            + (m.mo_phong ? " – chỉ mô phỏng" : "");
        sel.appendChild(opt);
    }
    await tkNapDung();
    if (mapFile) sel.value = mapFile;
    else if (maps.length) {                                   // mở đúng bản đồ đang dùng
        const ten = tkDung && maps.some(m => m.file === tkDung.file) ? tkDung.file : maps[0].file;
        sel.value = ten;
        await loadMap(ten);
    }
}

async function loadMap(name) {
    mapData = await fetchJson("/api/map/" + encodeURIComponent(name));
    // đổi bản đồ: ô vừa chọn, pose đang đặt không còn đúng. Nhân bản / tự mở map gán mapFile trước khi gọi hàm này
    const doi = name !== mapFile || (mapDaNap !== null && name !== mapDaNap);
    if (doi && typeof oSangTat === "function") { oSangTat(); oSangCuoi = null; }
    if (doi && typeof vttDong === "function") vttDong(true);
    mapFile = mapDaNap = name;
    shapes = (mapData.shapes || []).map(shapeNorm);
    undoStack = [];
    selectedIdx = -1;
    shapeBarHide();
    const t = document.getElementById("top-map");
    if (t) t.textContent = "· " + mapData.name + (mapData.readonly ? " (mặc định)" : "");
    const info = document.getElementById("map-info");
    if (info) {
        // Khung bao của DIỆN TÍCH CHẠY (thiết kế phòng). `bounds` của tệp là khung firmware mặc định,
        // bản đồ cũ không cập nhật nó nên hiện số đó sẽ nói ngược thẻ "Thiết kế".
        const b = tkBao4(khungCua(mapData));
        info.textContent = `x [${b.x_min_mm}; ${b.x_max_mm}] · y [${b.y_min_mm}; ${b.y_max_mm}] mm`
            + (mapData.readonly ? " · CHỈ ĐỌC" : "") + ` · sửa ${mapData.modified || "—"}`;
    }
    // bản đồ chỉ đọc: lớp theo phần trang đã nhớ (ui.js)
    if (mapData.readonly && typeof uiLayerNap === "function") uiLayerNap();
    if (typeof uiLayerList === "function") uiLayerList();
    tkNap();
    if (typeof tagApply === "function") await tagApply();   // tag theo apriltag.yaml, không theo bản chép trong tệp
    fitView();
    await obLoad(name);
}

async function saveCurrentMap() {
    obSave();                                  // chướng ngại lưu riêng, cả với bản đồ chỉ đọc
    if (!mapData || mapData.readonly) return;
    mapData.shapes = shapes;
    mapData._filename = mapFile;
    await fetchJson("/api/map", { method: "POST", headers: {"Content-Type": "application/json"},
                                   body: JSON.stringify(mapData) });
}

// ===== Công cụ vẽ =====
// Bấm lần 1 = bật, bấm lần 2 (hoặc Esc) = TẮT, chuột trở về mặc định:
//   mặc định = bấm vào hình để chọn, kéo hình để di chuyển, kéo chỗ trống để di chuyển bản đồ.
const POLY_CLOSE_PX = 10;    // bấm gần điểm đầu <= 10 px màn hình thì khép đa giác

function setTool(name) {
    currentTool = name || "";
    if (currentTool && typeof ctlPickSet === "function") ctlPickSet(false);
    document.querySelectorAll(".tool").forEach(b => {
        const on = b.dataset.tool === currentTool;
        b.classList.toggle("active", on);
        if (b.setAttribute) b.setAttribute("aria-pressed", on ? "true" : "false");
    });
    canvas.classList.toggle("ve", !!currentTool);
    drawing = null;
    if (currentTool) { selectedIdx = -1; shapeBarHide(); }
    draw();
}

document.querySelectorAll(".tool").forEach(btn => {
    btn.addEventListener("click", () => setTool(currentTool === btn.dataset.tool ? "" : btn.dataset.tool));
});

function hoanTac() {
    if (!undoStack.length) return;
    shapes = undoStack.pop();
    selectedIdx = -1;
    shapeBarHide();
    draw();
    saveCurrentMap();
}

function xoaHinhDangChon() {
    if (selectedIdx < 0 || selectedIdx >= shapes.length) return;
    if (shapeNorm(shapes[selectedIdx]).locked) return;        // hình đã khoá: không xoá được
    undoStack.push(JSON.parse(JSON.stringify(shapes)));
    shapes.splice(selectedIdx, 1);
    selectedIdx = -1;
    shapeBarHide();
    draw();
    saveCurrentMap();
}

function ketThucDaGiac(kin) {
    if (!drawing || drawing.type !== "poly" || drawing.points.length < 2) return false;
    // đang vẽ hình xe (thẻ Hiển thị): cùng công cụ, chỉ khác chỗ nhận kết quả – KHÔNG thành vật cản
    if (typeof xeVeNhan === "function" && xeVeNhan(drawing.points)) { drawing = null; draw(); return true; }
    undoStack.push(JSON.parse(JSON.stringify(shapes)));
    shapes.push(shapeNorm({ type: "poly", points: drawing.points, closed: !!kin,
                            width_mm: doDayDangChon() }));
    drawing = null;
    draw();
    saveCurrentMap();
    return true;
}

function doDayDangChon() {
    return parseInt(document.getElementById("line-width").value, 10) || SHAPE_WIDTH_MM;
}

// Máy đang xem (không giữ quyền điều khiển, quyen.js): bản đồ chỉ kéo / phóng. Vẽ hình xe (thẻ Hiển thị) là của
// riêng trình duyệt nên vẫn được.
function chiXem() {
    return typeof quyenLai === "function" && !quyenLai() && !(typeof xeVe !== "undefined" && xeVe);
}

document.addEventListener("keydown", e => {
    if (chiXem()) return;
    const o = document.activeElement;
    if (o && /^(INPUT|SELECT|TEXTAREA)$/.test(o.tagName)) return;
    if (e.ctrlKey && (e.key === "z" || e.key === "Z")) {
        e.preventDefault();
        if (!tkHoanTac()) hoanTac();               // đang chỉnh sửa map thì hoàn tác bản nháp
        return;
    }
    if (e.ctrlKey && (e.key === "y" || e.key === "Y")) { e.preventDefault(); tkLamLai(); return; }
    if (e.key === "Delete") { xoaHinhDangChon(); return; }
    if (e.key === "Enter") ketThucDaGiac(false);     // Enter = đường gấp khúc HỞ
});

// ===== Bấm vào vùng bản đồ = ĐÓNG ngăn bên phải (2.7.0) =====
// Cú bấm đóng ngăn không làm gì khác: chuột trái xuống chỉ GHI NHỚ (`nganCho`); nhả tại chỗ -> đóng ngăn, còn đi quá
// NGAN_KEO_PX -> trả lại cú bấm đó cho bản đồ (kéo hình như cũ).
const NGAN_KEO_PX = 6;
const NGAN_DOI_MS = 600;     // cú bấm thứ hai của nhấp đúp ngay sau khi đóng: cũng không chọn / kéo hình
let nganCho = null;          // {offsetX, offsetY, button} chuột trái vừa xuống, chưa biết là bấm hay kéo
let nganVua = null;          // {t, chum} lúc vừa đóng; chum = tag dưới con trỏ, để nhấp đúp lên tag vẫn mở thẻ Tag

// Chế độ đang dùng cú bấm trên bản đồ: không đóng ngăn. THÊM CHẾ ĐỘ MỚI DÙNG CHUỘT TRÁI -> khai ở đây.
function banDoBan() {
    return !!(currentTool || drawing || tkNhap                              // vẽ vật cản, chỉnh sửa map / thiết kế phòng
        || (typeof xeVe !== "undefined" && xeVe)                            // hình xe: vẽ / sửa đỉnh
        || (typeof ctlPicking !== "undefined" && ctlPicking)                // MỐC
        || (typeof vttChoose !== "undefined" && vttChoose)                  // POSE, "Từ map"
        || (typeof tagPicking !== "undefined" && tagPicking)                // đặt tag lên tường
        || (typeof qLoVeDuoc === "function" && qLoVeDuoc()));               // lộ trình dò tag
}

function nganDongDuoc() { return typeof uiPanel === "string" && !!uiPanel && !banDoBan(); }

function nganDong(x, y) {
    const [mx, my] = canvasToMm(x, y);
    nganVua = { t: Date.now(), chum: tagChumTai(mx, my) };
    setPanel("");
}

const nganVuaDong = () => !!nganVua && Date.now() - nganVua.t < NGAN_DOI_MS;

// ===== Canvas events =====
// Lăn chuột = zoom QUANH CON TRỎ (giới hạn VIEW_SCALE_MIN..VIEW_SCALE_MAX trong viewmath.js).
canvas.addEventListener("wheel", e => {
    e.preventDefault();
    nganCho = null;
    setView(viewZoomAt(view, e.offsetX, e.offsetY, e.deltaY < 0 ? 1.15 : 1 / 1.15), true);
}, { passive: false });

// DI CHUYỂN BẢN ĐỒ = GIỮ CHUỘT PHẢI (nút 2) hoặc CHUỘT GIỮA (nút 1) rồi kéo – ở MỌI chế độ,
// kể cả khi đang bật công cụ vẽ (yêu cầu người dùng 2026-11-22). Chuột TRÁI kéo chỗ trống
// KHÔNG di chuyển bản đồ nữa. Menu chuột phải của trình duyệt bị chặn, CHỈ trên canvas.
const KEO_BAN_DO_NUT = [1, 2];

function batDauKeo(e) {
    isPanning = true;
    panStart = { x: e.offsetX, y: e.offsetY, view0: view };
    canvas.classList.add("panning");
}

canvas.addEventListener("mousedown", e => {
    nganCho = null;
    if (e.button === 0 && nganDongDuoc()) {
        nganCho = { offsetX: e.offsetX, offsetY: e.offsetY, button: 0 };
        return;
    }
    if (e.button === 0 && e.detail > 1 && nganVuaDong()) return;
    chuotXuong(e);
});

function chuotXuong(e) {
    if (!chiXem() && tkChuotXuong(e)) return;               // đang chỉnh sửa map: kéo góc / cạnh, chuột phải xoá góc
    // đang sửa hình xe "đa giác" (lotrinh_ve.js): kéo đỉnh, chuột phải xoá đỉnh
    if (typeof xeVeXuong === "function" && xeVeXuong(e)) return;
    if (KEO_BAN_DO_NUT.indexOf(e.button) >= 0) {
        if (e.preventDefault) e.preventDefault();
        batDauKeo(e);
        return;
    }
    if (e.button !== 0 || chiXem()) return;
    // đang chọn tường cho tag (tags.js)
    if (typeof tagPickDown === "function" && tagPickDown(e)) return;
    // chế độ chọn đích (ctl.js) nhận chuột trái trước mọi thứ khác
    if (typeof vttPickDown === "function" && vttPickDown(e)) return;
    if (typeof ctlPickDown === "function" && ctlPickDown(e)) return;
    if (typeof qLoDown === "function" && qLoDown(e)) return;    // mục "Lộ trình dò tag": chọn ô / chọn điểm
    dragOffset = null;                        // không để sót lần kéo trước
    const [mx, my] = canvasToMm(e.offsetX, e.offsetY);

    if (!currentTool) {                       // ===== chuột MẶC ĐỊNH =====
        for (let i = shapes.length - 1; i >= 0; i--) {
            if (hitTestShape(shapes[i], mx, my)) {
                selectedIdx = i;
                shapeBarShow(i);
                // hình đã KHOÁ: chọn được để mở khoá nhưng KHÔNG kéo
                if (!shapeNorm(shapes[i]).locked) dragOffset = { x: mx, y: my };
                draw();
                return;
            }
        }
        // chỗ trống: chuột TRÁI không làm gì (muốn di chuyển bản đồ thì giữ chuột PHẢI)
        selectedIdx = -1; shapeBarHide();
        draw(); return;
    }

    if (currentTool === "poly") {
        if (!drawing) { drawing = { type: "poly", points: [[mx, my]], closed: false }; draw(); return; }
        const r = geomPolyAdd(drawing.points, [mx, my], scale, POLY_CLOSE_PX);
        drawing.points = r.points;
        if (r.closed) { ketThucDaGiac(true); return; }   // tự cắt / bấm gần điểm đầu -> khép ngay
        draw(); return;
    }

    drawing = { type: currentTool, points: [[mx, my]] };
}

canvas.addEventListener("mousemove", e => {
    if (nganCho && Math.hypot(e.offsetX - nganCho.offsetX, e.offsetY - nganCho.offsetY) > NGAN_KEO_PX) {
        const xuong = nganCho;
        nganCho = null;
        chuotXuong(xuong);
    }
    if (isPanning && panStart) {
        setView(viewPanBy(panStart.view0, e.offsetX - panStart.x, e.offsetY - panStart.y), true);
        if (selectedIdx >= 0) shapeBarShow(selectedIdx);
        return;
    }
    const [mx, my] = canvasToMm(e.offsetX, e.offsetY);
    document.getElementById("cursor-pos").textContent = `x=${mx.toFixed(0)} y=${my.toFixed(0)} mm`;

    if (tkChuotDi(e)) return;
    if (typeof xeVeDi === "function" && xeVeDi(e)) return;      // kéo đỉnh hình xe
    if (typeof qLoDi === "function") qLoDi(e);                  // rê lên điểm dò: hiện quạt tầm nhìn

    if (mapData && mapData.grid) {
        const b = mapData.bounds, g = mapData.grid;
        // chỉ số ô theo lưới Pi (gốc cố định), không theo mép của bản đồ đang xem
        const [ci, cj] = [Math.floor((mx - KHUNG_FW.x_min_mm) / g.cell_mm),
                          Math.floor((my - KHUNG_FW.y_min_mm) / g.cell_mm)];
        const l = g.classification && luoiXem(b);
        const cls = (l && l.lop(ci, cj)) || "—";
        document.getElementById("cell-info").textContent = `ô (${ci},${cj}) ${cls}`;
    }

    // Con trỏ: "move" khi rê lên một hình vẽ (chỉ ở chuột mặc định); còn lại là mũi tên bình thường
    canvas.classList.toggle("tren-hinh", !currentTool && !chiXem()
        && (!!dragOffset || shapes.some(h => hitTestShape(h, mx, my))));

    if (!currentTool && dragOffset && selectedIdx >= 0
            && !shapeNorm(shapes[selectedIdx]).locked) {      // hàng rào 2: hình khoá không kéo
        const dx = mx - dragOffset.x, dy = my - dragOffset.y;
        for (const p of shapes[selectedIdx].points) { p[0] += dx; p[1] += dy; }
        dragOffset = { x: mx, y: my };
        shapeBarShow(selectedIdx);
        draw(); return;
    }

    if (drawing && drawing.type === "poly") {
        drawing.hover = [mx, my];               // đoạn xem trước theo con trỏ
        draw(); return;
    }

    if (drawing) {
        // "Hình vuông": kéo ra chữ nhật; GIỮ SHIFT = vuông đúng
        const p = e.shiftKey && drawing.type === "rect"
            ? geomSquare(drawing.points[0], [mx, my]) : [mx, my];
        if (drawing.points.length === 1) drawing.points.push(p);
        else drawing.points[1] = p;
        draw();
    }
});

function hetKeo() {
    if (!isPanning) return false;
    isPanning = false; panStart = null; canvas.classList.remove("panning");
    return true;
}

canvas.addEventListener("mouseup", e => {
    if (nganCho && e.button === 0) {
        const { offsetX, offsetY } = nganCho;
        nganCho = null;
        if (nganDongDuoc()) nganDong(offsetX, offsetY);
        return;
    }
    chuotNha();
});

function chuotNha() {
    if (tkChuotNha()) return;
    if (typeof xeVeNha === "function" && xeVeNha()) return;
    if (hetKeo()) return;
    if (!currentTool && dragOffset) { dragOffset = null; saveCurrentMap(); return; }
    if (drawing && drawing.type !== "poly" && drawing.points.length >= 2) {
        undoStack.push(JSON.parse(JSON.stringify(shapes)));
        drawing.width_mm = doDayDangChon();
        shapes.push(shapeNorm(drawing));
        drawing = null;
        draw();
        saveCurrentMap();
    }
}
canvas.addEventListener("mouseleave", () => { hetKeo(); canvas.classList.remove("tren-hinh"); });
// nhả chuột ngoài canvas (kéo quá nhanh ra khỏi vùng bản đồ) vẫn phải thôi kéo
window.addEventListener("mouseup", () => { nganCho = null; tkChuotNha(); hetKeo(); });

// Nhấp đúp: nháp tường -> tag trên bản đồ -> kết thúc đa giác thành đường gấp khúc HỞ (như Enter)
canvas.addEventListener("dblclick", e => {
    if (nganVuaDong()) {                                         // cú đầu đã đóng ngăn, bản đồ có thể vừa dời chỗ
        const c = nganVua.chum;
        nganVua = null;
        if (c && typeof tagMoChum === "function") tagMoChum(c);
        return;
    }
    if (!chiXem() && tkNhapDoi(e)) return;
    if (typeof xeVeDoi === "function" && xeVeDoi(e)) return;    // thêm đỉnh cho hình xe
    if (typeof tagDoiNhap === "function" && tagDoiNhap(e)) return;
    ketThucDaGiac(false);
});

// Chặn menu chuột phải – CHỈ trên canvas (chỗ khác của trang vẫn dùng menu bình thường)
canvas.addEventListener("contextmenu", e => { e.preventDefault(); });

// ===== Màn hình cảm ứng: 1 ngón kéo chỗ trống = di chuyển bản đồ, 2 ngón = zoom =====
// Chế độ dùng cú bấm (`banDoBan`: MỐC, POSE "Từ map", đặt tag, lộ trình dò tag, chỉnh sửa map): CHẠM = cú bấm chuột trái tại
// chỗ đặt ngón, đi quá NGAN_KEO_PX = kéo bản đồ. Đang bật công cụ vẽ, hoặc chạm vào hình lúc không có chế độ nào: để
// trình duyệt tự sinh sự kiện chuột (vẽ / chọn hình) như cũ.
let touchPan = null;        // {x, y, view0, cham}; cham = chưa đi quá NGAN_KEO_PX: nhấc tay là "bam" (cú bấm) / "dong" (đóng ngăn)
let touchZoom = null;       // {d, giua, view0}

function touchXY(t) {
    const r = canvas.getBoundingClientRect();
    return [t.clientX - r.left, t.clientY - r.top];
}

canvas.addEventListener("touchstart", e => {
    touchPan = touchZoom = null;
    if (currentTool) return;
    if (e.touches.length === 2) {
        const a = touchXY(e.touches[0]), b = touchXY(e.touches[1]);
        touchZoom = { d: Math.hypot(b[0] - a[0], b[1] - a[1]),
                      giua: [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2], view0: view };
        if (e.preventDefault) e.preventDefault();
        return;
    }
    if (e.touches.length !== 1) return;
    const p = touchXY(e.touches[0]);
    const [mx, my] = canvasToMm(p[0], p[1]), bam = banDoBan();
    if (!bam && !chiXem() && shapes.some(h => hitTestShape(h, mx, my))) return;   // chạm vào hình: để chuột giả lập xử lý
    touchPan = { x: p[0], y: p[1], view0: view, cham: bam ? "bam" : nganDongDuoc() ? "dong" : "" };
    if (e.preventDefault) e.preventDefault();
}, { passive: false });

canvas.addEventListener("touchmove", e => {
    if (touchZoom && e.touches.length === 2) {
        const a = touchXY(e.touches[0]), b = touchXY(e.touches[1]);
        const d = Math.hypot(b[0] - a[0], b[1] - a[1]);
        if (touchZoom.d > 1 && d > 1) {
            setView(viewZoomAt(touchZoom.view0, touchZoom.giua[0], touchZoom.giua[1],
                               d / touchZoom.d), true);
        }
        if (e.preventDefault) e.preventDefault();
        return;
    }
    if (touchPan && e.touches.length === 1) {
        const p = touchXY(e.touches[0]);
        if (touchPan.cham && Math.hypot(p[0] - touchPan.x, p[1] - touchPan.y) <= NGAN_KEO_PX) return;
        touchPan.cham = "";
        setView(viewPanBy(touchPan.view0, p[0] - touchPan.x, p[1] - touchPan.y), true);
        if (e.preventDefault) e.preventDefault();
    }
}, { passive: false });

canvas.addEventListener("touchend", () => {
    const c = touchPan;
    touchPan = touchZoom = null;
    if (!c || !c.cham) return;
    if (c.cham === "dong") { if (nganDongDuoc()) nganDong(c.x, c.y); return; }
    if (!banDoBan()) return;                                    // chế độ vừa bị tắt trong lúc giữ ngón
    chuotXuong({ offsetX: c.x, offsetY: c.y, button: 0, detail: 1 });
    chuotNha();
});
canvas.addEventListener("touchcancel", () => { touchPan = touchZoom = null; });

function hitTestShape(s, mx, my) {
    if (s.an) return false;                       // hình ẩn: không chọn / kéo được
    const margin = Math.max(10, 8 / scale);       // 8 px màn hình, ít nhất 10 mm
    if (s.type === "rect" && s.points.length >= 2) {
        const x0 = Math.min(s.points[0][0], s.points[1][0]) - margin;
        const x1 = Math.max(s.points[0][0], s.points[1][0]) + margin;
        const y0 = Math.min(s.points[0][1], s.points[1][1]) - margin;
        const y1 = Math.max(s.points[0][1], s.points[1][1]) + margin;
        return mx >= x0 && mx <= x1 && my >= y0 && my <= y1;
    }
    if (s.type === "line" && s.points.length >= 2) {
        const [ax, ay] = s.points[0], [bx, by] = s.points[1];
        const len = Math.hypot(bx - ax, by - ay);
        if (len < 1) return Math.hypot(mx - ax, my - ay) < margin;
        const t = Math.max(0, Math.min(1, ((mx - ax) * (bx - ax) + (my - ay) * (by - ay)) / (len * len)));
        const dist = Math.hypot(mx - (ax + t * (bx - ax)), my - (ay + t * (by - ay)));
        return dist < margin + (s.width_mm || 50) / 2;
    }
    if (s.type === "poly" && s.points.length >= 2 && !s.closed) {
        for (let k = 0; k + 1 < s.points.length; k++) {
            const [ax, ay] = s.points[k], [bx, by] = s.points[k + 1];
            const len = Math.hypot(bx - ax, by - ay);
            if (len < 1) continue;
            const t = Math.max(0, Math.min(1, ((mx - ax) * (bx - ax) + (my - ay) * (by - ay)) / (len * len)));
            if (Math.hypot(mx - (ax + t * (bx - ax)), my - (ay + t * (by - ay)))
                < margin + (s.width_mm || SHAPE_WIDTH_MM) / 2) return true;
        }
        return false;
    }
    if (s.type === "poly" && s.points.length >= 3) {
        let inside = false;
        for (let i = 0, j = s.points.length - 1; i < s.points.length; j = i++) {
            const [xi, yi] = s.points[i], [xj, yj] = s.points[j];
            if ((yi > my) !== (yj > my) && mx < (xj - xi) * (my - yi) / (yj - yi) + xi)
                inside = !inside;
        }
        return inside;
    }
    return false;
}

// ===== Nút bản đồ (ngăn kéo) =====
document.getElementById("map-select").addEventListener("change", e => {
    if (tkChay) { e.target.value = mapFile; return; }          // khoá giữa lúc danh sách đang mở
    if (tkDoiChua() && !confirm("Bản đồ đang mở còn thay đổi CHƯA LƯU.\n\nBản nháp vẫn được giữ trong"
            + " trình duyệt (nút \"Khôi phục bản nháp\"). Đổi sang bản đồ khác?")) {
        e.target.value = mapFile;
        return;
    }
    loadMap(e.target.value);
});

document.getElementById("btn-new").addEventListener("click", async () => {
    const name = prompt("Tên bản đồ mới:", "Bản đồ mới");
    if (!name) return;
    await fetchJson("/api/map/new", { method: "POST", headers: {"Content-Type": "application/json"},
        body: JSON.stringify({ name, bounds: { x_min_mm: -2000, x_max_mm: 2000, y_min_mm: -2000, y_max_mm: 2000,
                                                x_is_wall: true, y_is_wall: true }})});
    await loadMapList();
});

document.getElementById("btn-clone").addEventListener("click", async () => {
    if (!mapFile) return;
    // Tên do MÁY CHỦ đặt: "… (bản sao 1)", "(bản sao 2)"… – không bao giờ ghi đè bản đã có.
    const j = await fetchJson("/api/map/clone", { method: "POST",
        headers: {"Content-Type": "application/json"}, body: JSON.stringify({ src: mapFile })});
    if (!j || !j.file) { alert("Không nhân bản được bản đồ này."); return; }
    mapFile = j.file;
    await loadMapList();
    await loadMap(j.file);
});

document.getElementById("btn-rename").addEventListener("click", async () => {
    if (!mapFile || !mapData || mapData.readonly) { alert("Không đổi tên được bản đồ mặc định"); return; }
    const name = prompt("Tên mới:", mapData.name);
    if (!name) return;
    await fetchJson("/api/map/rename", { method: "POST", headers: {"Content-Type": "application/json"},
        body: JSON.stringify({ file: mapFile, name })});
    await loadMapList();
});

document.getElementById("btn-delete").addEventListener("click", async () => {
    if (!mapFile || !mapData || mapData.readonly) { alert("Không xoá được bản đồ mặc định"); return; }
    if (!confirm(`Xoá "${mapData.name}"?`)) return;
    await fetchJson("/api/map/" + encodeURIComponent(mapFile), { method: "DELETE" });
    mapFile = null;
    await loadMapList();
});

if (document.getElementById("tk-sua")) {            // trang cũ (chưa restart agv-map) không có mục này
    document.getElementById("tk-sua").addEventListener("click", () => tkSua());
    document.getElementById("tk-cn").addEventListener("click", tkCapNhat);
    const nx = document.getElementById("tk-xuat");
    if (nx) nx.addEventListener("click", tkXuatPhong);
    const np = document.getElementById("tk-phong");
    if (np) {
        np.addEventListener("click", tkNapTuDong);
        np.addEventListener("keydown", e => { if (e.key === "Enter") tkNapTuDong(); });
    }
    const nk = document.getElementById("tk-khoi");
    if (nk) nk.addEventListener("click", tkKhoiPhuc);
    const nb = document.getElementById("tk-xoanhap");
    if (nb) nb.addEventListener("click", tkXoaNhap);
    const nd = document.getElementById("tk-ddat");
    if (nd) nd.addEventListener("click", tkDatDinh);
    const nts = document.getElementById("tk-tusua");
    if (nts) nts.addEventListener("click", tkTuSua);
    for (const id of ["tk-dx", "tk-dy"]) {
        const el = document.getElementById(id);
        if (el) el.addEventListener("keydown", e => { if (e.key === "Enter") tkDatDinh(); });
    }
}

// Tải lại / đóng trang khi còn thay đổi chưa lưu: để trình duyệt hỏi lại.
window.addEventListener("beforeunload", e => {
    if (!tkDoiChua()) return undefined;
    const s = "Còn thay đổi chưa lưu trong thẻ Bản đồ.";
    if (e && e.preventDefault) e.preventDefault();
    if (e) e.returnValue = s;
    return s;
});

document.getElementById("show-grid").addEventListener("change", e => { showGrid = e.target.checked; draw(); });
document.getElementById("show-tags").addEventListener("change", e => { showTags = e.target.checked; draw(); });
document.getElementById("show-vehicle").addEventListener("change", e => { showVehicle = e.target.checked; draw(); });
document.getElementById("show-loc-zone").addEventListener("change", e => { showLocZone = e.target.checked; draw(); });

// Ngưỡng khoảng cách của DỊCH VỤ định vị (apriltag.yaml) – hỏi một lần, chỉ để vẽ lớp "Vùng định vị được".
fetch("/api/loc-nguong").then(r => r.json()).then(d => {
    locNguong = d;
    if (showLocZone) draw();
}).catch(() => {});

// ===== Nút khung nhìn (góc phải dưới) =====
document.getElementById("btn-zoom-in").addEventListener("click",
    () => setView(viewZoomAt(view, view.w / 2, view.h / 2, 1.3), true));
document.getElementById("btn-zoom-out").addEventListener("click",
    () => setView(viewZoomAt(view, view.w / 2, view.h / 2, 1 / 1.3), true));
document.getElementById("btn-home").addEventListener("click", () => { setFollow(false); fitView(); });
document.getElementById("btn-center").addEventListener("click", centerOnOrigin);
document.getElementById("btn-follow").addEventListener("click", () => {
    setFollow(!followVehicle);
    if (followVehicle) { centerOnVehicle(); setFollow(true); }   // centerOnVehicle không tắt cờ
});

// ===== Trạng thái phiên (CHỈ phiên NGHI – liên kết ESP lấy từ tuổi khung live, xem live.js) =====
async function pollState() {
    try {
        const st = await fetchJson("/api/state");
        const banner = document.getElementById("banner");
        const stSpan = document.getElementById("agv-state");
        // SIM: không làm mờ trang (không cần phiên CHAY_XE để xem giả lập)
        if (st.lock === "nghi" && !SIM_MODE) {
            banner.className = "nghi"; banner.textContent = "AGV chưa khởi động (phiên NGHI – Agvrun start)";
            document.body.classList.add("dimmed");
            stSpan.textContent = "phiên NGHI";
        } else {
            banner.className = "hidden";
            document.body.classList.remove("dimmed");
            stSpan.textContent = SIM_MODE ? "SIM" : "phiên " + ((st.phien && st.phien.state) || "—");
        }
    } catch (e) {}
}

// ===== Init =====
(async function init() {
    readTheme();
    shapeBarBind();
    resize();
    await loadMapList();
    pollState();
    setInterval(pollState, 2000);
    if (typeof startLive === "function") startLive();   // live.js: SSE 5 Hz tu /api/live/stream
})();
