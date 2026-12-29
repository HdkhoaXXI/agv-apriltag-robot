"use strict";
// ===== Hình xe chạy MƯỢT trên bản đồ (29/12/2026) =====
// Mẫu $ODO (~20 Hz) tới bằng hai đường trong cùng luồng SSE, chung số thứ tự n: sự kiện `mau` (ngay khi có mẫu) và live.mau của gói đầy đủ (5 Hz):
// {n, p = phiên máy chủ, m: [[t_ms, x_mm, y_mm, th_mrad, dut?], …]}.
// Trang phát lại các mẫu đó TRỄ khoảng 100 ms (không có sự kiện `mau`: 250 ms) và nội suy giữa hai mẫu. Hết mẫu thì đứng ở mẫu cuối, KHÔNG đoán trước.
// CHỈ hình vẽ dùng vị trí này (xeVeTai): thân xe, nón camera, đoạn nối tới đích, vòng quét, "Theo xe".
// Chữ x, y, θ, luật khoá nút, cách biên, POSE và mọi lệnh vẫn đọc live.pose (số thật mới nhất).

// ---------------------------------------------------------------- bộ đệm mẫu (thuần, không DOM; giờ tính bằng ms)
const MUOT_TRE = 250, MUOT_TRE_MAU = 100, MUOT_TRE_MAX = 450;      // độ trễ phát: chỉ có gói 5 Hz / có sự kiện `mau`; tự nới khi mạng giật, rồi thu về
const MUOT_HO_MS = 1000;                      // hai mẫu cách quá mức này: không nối
const MUOT_PI2 = 2 * Math.PI;
const muotGoc = a => a - MUOT_PI2 * Math.round(a / MUOT_PI2);            // về [-π, π]

const muotTao = () => ({ m: [], n: null, p: undefined, lech: null, tre: MUOT_TRE, phat: -Infinity, mau: false, thu: false, luc: -Infinity });

function muotMatMau(b) {                      // hết sự kiện `mau`: nới một lần cho đủ nhịp gói 5 Hz
    if (b.mau) { b.mau = false; b.tre = Math.max(b.tre, MUOT_TRE); }
}

// Nạp một gói. `tuoi` = tuổi (ms) của mẫu cuối lúc máy chủ gửi; `rieng` = từ sự kiện `mau`. -> số mẫu mới
function muotThem(b, goi, now, tuoi, rieng) {
    if (!goi || !Array.isArray(goi.m)) return 0;
    if (b.n !== null && (goi.p !== b.p || goi.n < b.n)) {
        if (goi.p !== undefined && goi.p === b.p) return 0;              // gói poll về muộn: mẫu của nó đã có đủ
        b.m = []; b.n = null;                                            // máy chủ vừa khởi động lại
    }
    b.p = goi.p;
    const tu = goi.n - goi.m.length;                                     // số thứ tự ngay trước mẫu đầu của gói
    const moi = goi.m.filter((p, k) => b.n === null || tu + k + 1 > b.n); // nối lại SSE: bỏ mẫu đã có
    b.n = goi.n;
    if (!moi.length) return 0;
    // gói tới muộn vì chính trang đang khựng (vòng vẽ cũng đứng, còn mẫu để vẽ) thì không phải mạng giật: tính tới khung vừa vẽ
    const den = b.mau && b.m.length > 1 ? Math.min(now, b.luc + 20) : now;
    let doi = false, cuoiCu = b.m.length ? b.m[b.m.length - 1].t : null, chay = 0;       // chay = số mẫu mới có vị trí đổi
    if (rieng && !b.mau) { b.mau = b.thu = true; if (b.m.length < 2) b.tre = MUOT_TRE_MAU; }      // không phát gì: đổi ngay; đang phát: thu trong ~3 s
    for (const [t, x, y, thMrad, dut] of moi) {
        let c = b.m[b.m.length - 1];
        if (c && (dut === 2 || t < c.t)) { b.m = []; c = undefined; doi = true; }     // ESP khởi động lại: bỏ hết mẫu cũ
        if (c && t === c.t) continue;
        // xe đứng yên thì hết mẫu cũng không thấy khựng: chỉ tính từ mẫu ngay trước lúc xe nhúc nhích
        if (c && !chay && b.mau) cuoiCu = c.t;
        if (!c || Math.hypot(x - c.x, y - c.y) > .01 || Math.abs(muotGoc(thMrad / 1000 - c.th)) > 1e-4) chay++;
        const goc = thMrad / 1000, dg = c ? muotGoc(goc - c.th) : 0, dt = c ? t - c.t : 0;
        // góc cộng dồn theo đường NGẮN NHẤT -> quay nhiều vòng, qua ±180° vẫn liền. Nhanh hơn xe chạy được = đặt lại pose
        const nhay = !c || !!dut || dt > MUOT_HO_MS || Math.hypot(x - c.x, y - c.y) > 50 + dt || Math.abs(dg) > .17 + dt * .008;
        b.m.push({ t, x, y, th: c ? c.th + dg : goc, nhay });
    }
    const cuoi = b.m[b.m.length - 1].t, lech = now - tuoi - cuoi;        // giờ trang ứng với t_ms = 0 của ESP
    if (!rieng && chay > 2) muotMatMau(b);                               // gói 5 Hz phải chở mẫu lúc đang chạy = sự kiện `mau` không tới
    const nen = b.mau ? MUOT_TRE_MAU : MUOT_TRE, nhip = b.mau ? .25 : 1; // `mau` tới dày gấp ~4: mỗi lần chỉnh bằng 1/4
    if (doi || b.lech === null || Math.abs(lech - b.lech) > 2000) {
        b.lech = lech; b.tre = nen; b.phat = -Infinity;
    } else {
        b.lech = lech < b.lech ? lech : b.lech + (lech - b.lech) * .05 * nhip;     // gói tới sớm nhất cho số đúng nhất; trôi đồng hồ thì theo dần
        if (cuoiCu === null || (b.mau && !chay)) return moi.length;                           // đứng yên: gói thưa là bình thường, không phải mạng giật
        const can = Math.max(nen, Math.min(MUOT_TRE_MAX, den - b.lech - cuoiCu + 10));      // đủ để không cạn mẫu trước gói này
        b.tre += can > b.tre ? Math.min(20, can - b.tre) : Math.max(b.mau && b.thu ? -2.5 : -2 * nhip, can - b.tre);
        if (b.tre <= can) b.thu = false;
    }
    return moi.length;
}

// Vị trí cần vẽ lúc `now`; null = chưa có mẫu. Giờ phát không bao giờ lùi.
function muotTai(b, now) {
    if (!b.m.length) return null;
    b.luc = now;
    b.phat = Math.max(b.phat, now - b.lech - b.tre);
    while (b.m.length > 1 && b.m[1].t <= b.phat) b.m.shift();
    const a = b.m[0], c = b.m[1];
    const f = !c || c.nhay ? 0 : Math.max(0, (b.phat - a.t) / (c.t - a.t));
    return f ? { x: a.x + (c.x - a.x) * f, y: a.y + (c.y - a.y) * f, th: a.th + (c.th - a.th) * f } : { x: a.x, y: a.y, th: a.th };
}

// còn mẫu phía trước khác chỗ đang vẽ (quá 1,5 mm / 2 mrad; $ODO làm tròn tới 1 mm / 1 mrad)?
const muotCon = (b, p) => b.m.some((q, k) => k > 0 && (q.nhay || Math.hypot(q.x - p.x, q.y - p.y) > 1.5 || Math.abs(q.th - p.th) > .002));

// xe đứng yên: bỏ phần dao động dưới 1,5 mm, đứng đúng mẫu cuối
function muotChot(b) {
    b.m.splice(0, b.m.length - 1);
    return { x: b.m[0].x, y: b.m[0].y, th: b.m[0].th };
}

// ---------------------------------------------------------------- vị trí để VẼ
const muotBo = muotTao();
let muotHien = null;                          // {x_mm, y_mm, th_mrad} đang vẽ

function xeVeTai() {
    const p = typeof live !== "undefined" && live ? live.pose : null;
    return p && live.mau && muotHien ? muotHien : p;
}

function muotCapNhat(now) {                   // -> còn phải vẽ tiếp?
    let p = muotTai(muotBo, now);
    if (!p) { muotHien = null; return false; }
    const con = muotCon(muotBo, p);
    if (!con) p = muotChot(muotBo);
    muotHien = { x_mm: p.x, y_mm: p.y, th_mrad: p.th * 1000 };
    return con;
}

// ---------------------------------------------------------------- vòng vẽ
// Chỉ chạy khi xe đang di chuyển và tab đang hiện. "nen" = lưới, vật cản, tường, tag: vẽ lại khi có gì gọi draw() (đổi dữ liệu,
// kéo, thu phóng); "tren" = phần theo gói live. Mỗi khung chỉ ghép ảnh hai lớp đó với xe, nón, đoạn nối, vòng quét.
let muotRaf = 0, muotTrangThai = "";
const muotBan = { nen: true, tren: true };    // lớp nào phải vẽ lại
const muotLop = [];                           // [{cv, cx, khoa, v = khung nhìn lúc vẽ, net = các nét đã vẽ}]
const MUOT_LE = 96;                           // lề (px CSS) quanh lớp khi "Theo xe": khung nhìn trôi trong lề thì chỉ dịch ảnh

const muotAn = () => !!document.hidden;
const muotGio = () => (typeof performance === "object" ? performance.now() : Date.now());

// draw() hỏi: vòng vẽ đang chạy thì khung kế vẽ thay; tab ẩn thì để lúc hiện lại
function muotNhanVe() {
    muotBan.nen = muotBan.tren = true;
    return !!muotRaf || muotAn();
}

function muotBatDau() {                       // -> vòng vẽ có đang chạy không
    if (!muotRaf && typeof requestAnimationFrame === "function") muotRaf = requestAnimationFrame(muotKhung);
    return !!muotRaf;
}

function muotDung() {
    if (muotRaf) cancelAnimationFrame(muotRaf);
    muotRaf = 0;
}

function muotKhung() {
    muotRaf = 0;
    if (muotAn() || !mapData || !live) return;
    const con = muotCapNhat(muotGio());
    if (con) muotRaf = requestAnimationFrame(muotKhung);
    followTick();
    muotGhep();
}

// Sự kiện `mau`: chỉ nạp bộ đệm và đánh thức vòng vẽ. KHÔNG cập nhật chữ, nút, `live`.
function muotOnMau(goi) {
    const now = muotGio();
    muotThem(muotBo, goi, now, goi.tuoi || 0, true);
    if (muotAn()) { muotBo.m.splice(0, muotBo.m.length - 64); return; }
    if (!muotRaf && mapData && live && muotCapNhat(now)) muotBatDau();
}

// live.js gọi mỗi gói đầy đủ, thay cho followTick() + draw()
function muotOnLive(d) {
    const now = muotGio();
    muotThem(muotBo, d.mau, now, ((d.pose && d.pose.age_s) || 0) * 1000);
    const lt = (d.ctl && d.ctl.lo_trinh) || {}, tt = [d.sta && d.sta.mode, !!lt.chay, !!lt.tam_dung].join();
    if (tt !== muotTrangThai) { muotTrangThai = tt; muotBan.nen = true; }                  // thẻ Tag / Bản đồ khoá, mở theo trạng thái
    muotBan.tren = true;
    if (muotAn()) return;                     // tab ẩn: không vẽ; hiện lại thì vẽ ngay (dưới)
    if ((muotCapNhat(now) && muotBatDau()) || muotRaf) return;       // khung kế sẽ vẽ
    followTick();
    veHet();
}

document.addEventListener("visibilitychange", () => {
    if (muotAn()) { muotDung(); return; }
    if (!mapData) return;
    if (muotBo.m.length) { const p = muotChot(muotBo); muotHien = { x_mm: p.x, y_mm: p.y, th_mrad: p.th * 1000 }; }      // không tua lại đoạn đã lỡ
    followTick();
    draw();
});

// ---------------------------------------------------------------- lớp lưu sẵn
// Lớp "tren" bị hỏi lại mỗi gói live nhưng ít khi đổi: chạy các hàm vẽ với ctx CHỈ GHI LẠI lời gọi, giống lần trước thì giữ ảnh cũ.
const muotVat = new WeakMap();                // Path2D -> số, để so được bằng chữ
let muotVatN = 0;

function muotGhi(that, ve) {                  // ve = true: vừa ghi vừa vẽ thật lên `that`
    const ds = [], tt = {};
    const so = v => {
        if (v === null || typeof v !== "object" || Array.isArray(v)) return v;
        if (!muotVat.has(v)) muotVat.set(v, ++muotVatN);
        return "#" + muotVat.get(v);
    };
    const cx = new Proxy({}, {
        get(_, k) {
            if (typeof that[k] !== "function") return !ve && k in tt ? tt[k] : that[k];
            return (...a) => {
                ds.push(k, a.map(so));
                if (k === "measureText" && !ve && tt.font) that.font = tt.font;
                return ve || k === "measureText" ? that[k](...a) : undefined;
            };
        },
        set(_, k, v) { ds.push(k, v); tt[k] = v; if (ve) that[k] = v; return true; },
    });
    return { cx, chu: () => JSON.stringify(ds) };
}

function muotVoi(cx, v, ds) {                 // chạy các hàm vẽ với ctx và khung nhìn tạm
    const chinh = ctx, nhin = view;
    ctx = cx; view = v;
    try { for (const f of ds) f(); } finally { ctx = chinh; view = nhin; }
}

function muotLopVe(k, b, dpr) {               // -> [lớp, x, y (px thiết bị), vừa vẽ lại?]
    const m = followVehicle ? Math.round(MUOT_LE * dpr) : 0, rong = canvas.width + 2 * m, cao = canvas.height + 2 * m;
    const l = muotLop[k] || (muotLop[k] = { cv: document.createElement("canvas") });
    if (!l.cx) l.cx = l.cv.getContext("2d");
    if (l.khoa === b.khoa && l.cv.width === rong && l.cv.height === cao && l.v.scale === scale) {
        const dx = Math.round((l.v.panX - view.panX) * scale * dpr), dy = Math.round((view.panY - l.v.panY) * scale * dpr);
        if (Math.abs(dx) <= m && Math.abs(dy) <= m) {
            let cu = !muotBan[b.nhom];
            if (!cu && b.nhom === "tren") {
                const g = muotGhi(l.cx, false);
                muotVoi(g.cx, l.v, b.ds);
                cu = g.chu() === l.net;
            }
            if (cu) return [l, dx - m, dy - m, false];
        }
    }
    if (l.cv.width !== rong || l.cv.height !== cao) { l.cv.width = rong; l.cv.height = cao; }
    l.cx.setTransform(1, 0, 0, 1, 0, 0);
    l.cx.clearRect(0, 0, rong, cao);
    l.cx.setTransform(dpr, 0, 0, dpr, m, m);
    l.v = Object.assign({}, view);
    const g = b.nhom === "tren" ? muotGhi(l.cx, true) : null;
    muotVoi(g ? g.cx : l.cx, l.v, b.ds);
    l.net = g ? g.chu() : "";
    l.khoa = b.khoa;
    return [l, -m, -m, true];
}

// khung bao (px CSS) mọi thứ đi theo hình xe: [x0, y0, x1, y1]
function muotHop() {
    const p = xeOday(), ds = [];
    if (!p) return null;
    const them = (x, y, r) => { const [a, b] = mmToCanvas(x, y); ds.push([a - r, b - r], [a + r, b + r]); };
    if (showVehicle) {
        them(p.x_mm, p.y_mm, xeBanKinh());
        if (showCone && NON.that.hien) for (const q of nonDaGiac(p) || []) them(q[0], q[1], 0);
    }
    if (liveNoiCo()) { them(p.x_mm, p.y_mm, 2); them(live.target.x_mm, live.target.y_mm, 2); }
    const v = quetVong();
    if (v) them(v.x_mm, v.y_mm, sanPx(v.r_mm * 2) / 2);
    const xs = ds.map(q => q[0]), ys = ds.map(q => q[1]), le = 4;
    return ds.length ? [Math.min(...xs) - le, Math.min(...ys) - le, Math.max(...xs) + le, Math.max(...ys) + le] : null;
}

let muotCu = null;                            // khung trước do muotGhep vẽ: {hop, cho}; null = bản đồ vừa được vẽ thẳng

function muotGhep() {
    const dpr = window.devicePixelRatio || 1, khoi = [];
    // vòng quét đi qua một tag thì viền tag đó đổi: vẽ lại lớp nền
    const trong = (mapData.tags || []).filter(t => quetTrong(t.x_mm, t.y_mm)).map(t => t.id).join();
    if (trong !== muotGhep.trong) { muotGhep.trong = trong; muotBan.nen = true; }
    let nhan = false;
    for (const [nhom, ten, f, co] of veBuoc()) {
        if (co && !co()) continue;            // phần động đang tắt: hai lớp hai bên gộp làm một
        if (ten === "quetnhan") nhan = true;
        const c = khoi[khoi.length - 1];
        if (nhom !== "dong" && c && c.nhom === nhom) { c.ds.push(f); c.khoa += "," + ten; }
        else khoi.push({ nhom, ds: [f], khoa: nhom + ":" + ten });
    }
    let k = 0;
    const lop = khoi.map(b => (b.nhom === "dong" ? null : muotLopVe(k++, b, dpr)));
    muotLop.length = k;
    muotBan.nen = muotBan.tren = false;
    // chỉ vẽ lại vùng xe vừa rời và vừa tới; lớp nào đổi hay khung nhìn dịch thì vẽ cả bản đồ
    const hop = muotHop(), cho = lop.map(l => l && l.slice(1, 3)).join("|"), W = canvas.width, H = canvas.height;
    let v = [0, 0, W, H];
    if (muotCu && muotCu.hop && hop && !nhan && muotCu.cho === cho && !lop.some(l => l && l[3])) {
        const c = muotCu.hop;
        v = [Math.max(0, Math.floor(Math.min(c[0], hop[0]) * dpr)), Math.max(0, Math.floor(Math.min(c[1], hop[1]) * dpr)),
             Math.min(W, Math.ceil(Math.max(c[2], hop[2]) * dpr)), Math.min(H, Math.ceil(Math.max(c[3], hop[3]) * dpr))];
    }
    muotCu = { hop: nhan ? null : hop, cho };
    const w = v[2] - v[0], h = v[3] - v[1];
    if (w <= 0 || h <= 0) return;             // xe ở ngoài khung nhìn
    ctx.save();
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.beginPath(); ctx.rect(v[0], v[1], w, h); ctx.clip();
    ctx.clearRect(v[0], v[1], w, h);
    khoi.forEach((b, i) => {
        if (lop[i]) {
            const [l, dx, dy] = lop[i];
            ctx.setTransform(1, 0, 0, 1, 0, 0);
            ctx.drawImage(l.cv, v[0] - dx, v[1] - dy, w, h, v[0], v[1], w, h);
        } else {
            ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
            b.ds[0]();
        }
    });
    ctx.restore();
}
