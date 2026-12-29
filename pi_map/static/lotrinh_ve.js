"use strict";
// ===== Lớp "Lộ trình dự kiến", "Quỹ đạo xe" và thẻ "Mô phỏng" (1.6.2). Chỉ VẼ: không gửi gì tới ESP, =====
// ===== không gọi API điều khiển. Dữ liệu: ctlPlan (/api/plan, máy chủ tính bằng bộ lập đường) và /api/track. =====

const LT_KHOA_NHO = "lop-lo-trinh";
// "Lớp lộ trình" (thẻ Hiển thị), kéo-thả như "Lớp bản đồ": dk = lộ trình dự kiến, xc = quỹ đạo xe,
// vt = vị trí (đầu + đích), moc = mốc a, b, c… (lớp riêng). xc.che = "lo" (lượt lộ trình, /api/track) | "giay" (N giây, live.trail) | "tat".
// thu_tu[0] nằm TRÊN CÙNG (vẽ sau cùng). Toàn bộ được trình duyệt nhớ.
const LT = {
    dk: { hien: true, mau: "", net: "dut", day: 3, alpha: 1 },
    xc: { che: "lo", mau: "", net: "lien", day: 3, alpha: 0.8 },
    vt: { hien: true, sai: true },
    moc: { hien: true, hinh: "tron", mau: "", co: 120, alpha: 1, chu: true, mo: false },   // mọi `co` là mm THẬT trên sàn
    dau: { hien: true, hinh: "tron", mau: "", co: 150, alpha: 1 },
    dich: { hien: true, hinh: "ghim", mau: "", co: 150, alpha: 1 },
    // 2.8.0: ô vừa chọn (o_sang.js) và vật cản tự động (map.js); alpha = độ đậm của NỀN
    chon: { hien: true, nen: "", khung: "", day: 4, alpha: 0.35, nhan: true },
    vat: { hien: true, mau: "", alpha: SHAPE_ALPHA },
    vien: { hien: true, mau: "", alpha: 0.15 },
    don_vi: "mm",
    thu_tu: ["vt", "moc", "dk", "xc", "chon", "vat", "vien"],
};
const LT_LOP = LT.thu_tu.slice();
const LT_CO_MAU_THU = ["chon", "vat", "vien"];         // lớp có mẫu xem trước ở thẻ Hiển thị
const LT_CO_MIN_MM = 20, LT_CO_MAX_MM = 500;
const LT_CHE = ["lo", "giay", "tat"];
const LT_HINH = ["tron", "vuong", "tam_giac", "ghim", "co", "chu_thap"];
// ô nhập của từng nhóm: [trường, id]
const LT_O = {
    dk: ["hien", "mau", "net", "day", "alpha"].map(f => [f, `lt-dk-${f}`]),
    xc: [["che", "qd-che-do"]].concat(["mau", "net", "day", "alpha"].map(f => [f, `lt-xc-${f}`])),
    vt: [["hien", "vt-hien"], ["sai", "vt-dich-sai"]],
    moc: ["hien", "hinh", "mau", "co", "alpha", "chu", "mo"].map(f => [f, `moc-${f}`]),
    dau: ["hien", "hinh", "mau", "co", "alpha"].map(f => [f, `vt-dau-${f}`]),
    dich: ["hien", "hinh", "mau", "co", "alpha"].map(f => [f, `vt-dich-${f}`]),
    chon: ["hien", "nen", "khung", "day", "alpha", "nhan"].map(f => [f, `lt-chon-${f}`]),
    vat: ["hien", "mau", "alpha"].map(f => [f, `lt-vat-${f}`]),
    vien: ["hien", "mau", "alpha"].map(f => [f, `lt-vien-${f}`]),
};
const LT_BOOL = ["hien", "sai", "chu", "mo", "nhan"];
const LT_TRUONG_MAU = ["mau", "nen", "khung"];
const LT_MAC_MAU = { moc: () => TH.pick, dk: () => TH.goal, xc: () => TH.acc, dau: () => TH.ok, dich: () => TH.goal,
                     chon: () => TH.oSang, vat: () => TH.warn, vien: () => TH.warn };
const ltMau = (k, f) => LT[k][f || "mau"] || LT_MAC_MAU[k]();             // "" = theo giao diện
const ltSo = (v, thap, cao, mac) => { const n = parseInt(v, 10); return isNaN(n) ? mac : Math.max(thap, Math.min(cao, n)); };
let ltCheTruoc = "lo";                       // chế độ quỹ đạo trước khi bỏ tích lớp

function ltDat(k, f, v) {
    const l = LT[k];
    if (LT_BOOL.indexOf(f) >= 0) l[f] = !!v;
    else if (f === "che") l.che = LT_CHE.indexOf(v) >= 0 ? v : "lo";
    else if (f === "hinh") l.hinh = LT_HINH.indexOf(v) >= 0 ? v : "tron";
    else if (f === "net") l.net = LAYER_NET.indexOf(v) >= 0 ? v : "lien";
    else if (LT_TRUONG_MAU.indexOf(f) >= 0) l[f] = String(v);
    else if (f === "day") l.day = ltSo(v, 1, 20, k === "chon" ? 4 : 3);
    else if (f === "co") l.co = ltSo(v, LT_CO_MIN_MM, LT_CO_MAX_MM, k === "moc" ? 120 : 150);
    else if (f === "alpha") l.alpha = Math.max(0, Math.min(100, Number(v) || 0)) / 100;
}

const ltLuu = () => uiRemember(LT_KHOA_NHO, JSON.stringify(LT));

// đưa giá trị đang dùng lên các ô nhập (khi tải trang và khi mở thẻ Hiển thị)
function ltHien() {
    for (const k in LT_O) {
        for (const [f, id] of LT_O[k]) {
            const el = $(id);
            if (LT_BOOL.indexOf(f) >= 0) el.checked = LT[k][f];
            else if (LT_TRUONG_MAU.indexOf(f) >= 0) el.value = themeHex(ltMau(k, f));
            else if (f === "alpha") el.value = String(Math.round(LT[k].alpha * 100));
            else el.value = String(LT[k][f]);
        }
    }
    const che = LT.xc.che;
    $("lt-xc-hien").checked = che !== "tat";
    $("trail-s").disabled = che !== "giay";
    $("btn-trail-clear").disabled = che === "tat";
}

// thứ tự lớp: xếp lại các <li> theo LT.thu_tu
function ltXep() {
    for (const k of LT.thu_tu) $("lt-list").appendChild($("lt-lop-" + k));
}

function ltDoiThuTu(tu, den) {
    LT.thu_tu = layerMove(LT.thu_tu, tu, den);
    ltXep();
    ltLuu();
    ctlDraw();
}

function ltNap() {
    let nho = {};
    try { nho = JSON.parse(uiRecall(LT_KHOA_NHO, "{}")) || {}; } catch (e) {}
    if (!nho.vt && uiRecall("show-dich", "1") === "0") LT.vt.hien = false;     // ô "Vị trí đích" của bản cũ
    for (const k in LT_O) {
        for (const [f] of LT_O[k]) {
            const v = nho[k] && nho[k][f];
            if (f === "co" && nho.don_vi !== "mm") continue;          // số nhớ của bản cũ là px: bỏ
            if (v !== undefined) ltDat(k, f, f === "alpha" ? v * 100 : v);
        }
    }
    // bản nhớ trước khi "Mốc" thành lớp riêng: mốc đi theo ô bật của Vị trí, đứng ngay dưới Vị trí
    if (nho.vt && !(nho.moc && nho.moc.hien !== undefined)) LT.moc.hien = LT.vt.hien;
    let tt = Array.isArray(nho.thu_tu) ? nho.thu_tu.slice() : null;
    if (tt && tt.length === 3 && tt.indexOf("moc") < 0) tt.splice(tt.indexOf("vt") + 1, 0, "moc");
    if (tt && tt.length === 4) tt = tt.concat(LT_CO_MAU_THU);      // bản nhớ trước 2.8.0: ba lớp mới nằm dưới cùng
    if (tt && tt.length === LT_LOP.length && LT_LOP.every(k => tt.indexOf(k) >= 0)) LT.thu_tu = tt;
    ltHien();
    ltXep();
}

const ltDoi = () => { ltHien(); ltLuu(); ctlDraw(); };

function ltGan() {
    for (const k in LT_O) {
        for (const [f, id] of LT_O[k]) {
            const el = $(id);
            const chon = LT_BOOL.indexOf(f) >= 0 || f === "che" || f === "hinh" || f === "net";
            el.addEventListener(chon ? "change" : "input", () => {
                ltDat(k, f, LT_BOOL.indexOf(f) >= 0 ? el.checked : el.value);
                if (LT_CO_MAU_THU.indexOf(k) >= 0) ltThu = k;
                if (chon) ltDoi(); else { ltLuu(); ctlDraw(); }          // đang gõ số: không ghi đè ô
            });
        }
    }
    $("lt-xc-hien").addEventListener("change", () => {
        if (!$("lt-xc-hien").checked) { ltCheTruoc = LT.xc.che === "tat" ? ltCheTruoc : LT.xc.che; ltDat("xc", "che", "tat"); }
        else ltDat("xc", "che", ltCheTruoc);
        ltDoi();
    });
    for (const k of LT_LOP) uiBanhRang($("lt-gear-" + k));
    for (const k of LT_CO_MAU_THU) {                     // mở bánh răng là thấy mẫu, đóng thì thôi
        const nut = $("lt-gear-" + k), mo = nut.onclick;
        nut.onclick = () => {
            mo();
            if ($("lt-lop-" + k).classList.contains("mo")) ltThu = k; else if (ltThu === k) ltThu = "";
            ctlDraw();
        };
    }
    uiKeoTha(LT_LOP.map(k => $("lt-lop-" + k)),
             li => LT.thu_tu.indexOf(String(li.id).replace("lt-lop-", "")), ltDoiThuTu);
}

// ----- vật cản tự động: hai lớp nằm dưới cùng danh sách (mặc định) thì vẽ cùng lớp "Hình vẽ" của bản đồ, dưới tag và xe;
// kéo lên trên một lớp lộ trình khác thì vẽ ở đúng chỗ đó -----
function ltVatDuoi() {                       // -> các lớp vẽ cùng "Hình vẽ", dưới cùng trước
    const r = [];
    for (let i = LT.thu_tu.length - 1; i >= 0 && (LT.thu_tu[i] === "vat" || LT.thu_tu[i] === "vien"); i--) r.push(LT.thu_tu[i]);
    return r;
}

function ltVatTren(k) {
    if (ltVatDuoi().indexOf(k) < 0 && layerHien(mapData, LAYER_HINH)) (k === "vat" ? drawVatTuDong : drawVienTuDong)();
}

// ----- mẫu xem trước: chỉ ở thẻ Hiển thị, cho lớp đang chỉnh; hình tạm, KHÔNG vào danh sách vật cản, không lưu -----
let ltThu = "";                              // "" | "chon" | "vat" | "vien" | "non-<khoá của NON>"
function ltThuTat() { ltThu = ""; }

function ltThuO() {                          // ô chọn gần nhất, chưa có thì ô giữa diện tích chạy
    if (oSangCuoi) return oSangCuoi;
    const l = oSangLuoi(), b = tkBao4(khungCua(mapData));
    return l && [Math.floor(((b.x_min_mm + b.x_max_mm) / 2 - l.x0_mm) / l.cell_mm), Math.floor(((b.y_min_mm + b.y_max_mm) / 2 - l.y0_mm) / l.cell_mm)];
}

function drawMauThu() {
    if (!ltThu || uiPanel !== "show") return;
    if (ltThu.indexOf("non-") === 0) { nonMauVe(ltThu.slice(4)); return; }
    if (!LT[ltThu].hien) return;
    const o = ltThuO();
    if (!o) return;
    if (ltThu === "chon") { oSangVe(oSangHop(o)); oSangVeNhan(oSangHop(o)); return; }
    const l = oSangLuoi(), x = l.x0_mm + o[0] * l.cell_mm, y = l.y0_mm + o[1] * l.cell_mm;
    const s = shapeNorm({ type: "rect", points: [[x, y], [x + l.cell_mm, y + l.cell_mm]], tu_dong: "Mẫu", thu: true });
    if (ltThu === "vat") drawHinh(s, false); else drawVienTuDong([s]);
}

const ltTam = c => {
    const o = ctlInfo.o;
    return mmToCanvas(o.x0_mm + (c[0] + .5) * o.cell_mm, o.y0_mm + (c[1] + .5) * o.cell_mm);
};

function ltDuong(diem) {
    ctx.beginPath();
    diem.forEach((p, k) => { if (k) ctx.lineTo(p[0], p[1]); else ctx.moveTo(p[0], p[1]); });
    ctx.stroke();
}

const simDangMo = () => typeof uiPanel === "string" && uiPanel === "sim";
// Đoạn "vị trí xe → mốc" (tu = "xe"): chỉ vẽ khi lộ trình / Đi ngay đang chạy, hoặc đang ở thẻ Mô phỏng (1.8.5)
const ltBoQua = c => c.tu === "xe" && !ctlRunning() && !simDangMo();

function drawDuKien() {
    if (!LT.dk.hien || !ctlInfo || !ctlPlan || !ctlPlan.chang) return;
    ctx.save();
    ctx.globalAlpha = LT.dk.alpha;
    ctx.lineWidth = LT.dk.day;
    ctx.lineJoin = "round";
    ctx.setLineDash(layerDash(LT.dk.net, LT.dk.day));
    ctx.font = "700 12px system-ui, sans-serif";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    for (const c of ctlPlan.chang) {
        if (ltBoQua(c)) continue;
        if (c.o) {
            ctx.strokeStyle = ltMau("dk");
            if (c.o.length > 1) ltDuong(c.o.map(ltTam));
        } else {                                        // không có đường: đoạn đỏ chỉ để biết chặng nào
            const a = ltTam(c.dau), b = ltTam(c.cuoi);
            ctx.strokeStyle = TH.bad;
            ltDuong([a, b]);
            ctx.fillStyle = TH.bad;
            ctx.fillText("không có đường", (a[0] + b[0]) / 2, (a[1] + b[1]) / 2 - 8);
        }
    }
    ctx.restore();
}

// ----- đường xe đã đi -----
let vetLan = 0, vetTu = 0, vetDiem = [], vetBan = false, vetLuc = 0;

function vetNhan(j) {
    if (!j || !Array.isArray(j.diem)) return;
    if (j.lan !== vetLan) { vetLan = j.lan; vetDiem = []; vetTu = 0; }
    else if (j.tu !== vetTu) vetDiem = [];              // máy chủ bỏ bớt điểm cũ
    vetDiem = vetDiem.concat(j.diem);
    vetTu = j.tu + j.diem.length;
    if (j.diem.length) ctlDraw();
}

async function vetPoll() {
    if (vetBan || LT.xc.che !== "lo" || Date.now() - vetLuc < 1000) return;
    vetBan = true;
    vetLuc = Date.now();
    let j = null;
    try { j = await (await fetch(`/api/track?lan=${vetLan}&tu=${vetTu}`)).json(); } catch (e) {}
    vetBan = false;
    vetNhan(j);
}

function drawXeChay() {
    const diem = LT.xc.che === "lo" ? vetDiem : LT.xc.che === "giay" ? (live && live.trail) || [] : [];
    if (diem.length < 2) return;
    ctx.save();
    ctx.globalAlpha = LT.xc.alpha;
    ctx.strokeStyle = ltMau("xc");
    ctx.lineWidth = LT.xc.day;
    ctx.lineJoin = "round";
    ctx.setLineDash(layerDash(LT.xc.net, LT.xc.day));
    ctx.beginPath();
    diem.forEach((p, k) => {
        const q = mmToCanvas(p[0], p[1]);
        if (!k || p[2]) ctx.moveTo(q[0], q[1]); else ctx.lineTo(q[0], q[1]);
    });
    ctx.stroke();
    ctx.restore();
}

// ----- mô phỏng -----
// mp = bản chụp lúc bắt đầu (null = đang ở đầu); k = bước, t = giây trong bước; che: "" | "chay";
// dong = dòng danh sách vừa nhảy tới bằng nút "bước kế" (null = vị trí theo thời gian)
const SIM = { mp: null, sig: "", che: "", vong: 1, k: 0, t: 0, het: false, dong: null, hen: null, luc: 0 };
// Một nhịp hẹn giờ không tiến quá chừng này: bộ hẹn giờ bị trễ thì xe ảo chạy chậm lại chứ không nhảy cóc
const SIM_NHIP_MAX_S = 0.2;

const simSoVong = () => {
    if (!ctlLoop || ctlLoopWhy()) return 1;
    if ($("ctl-lientuc").checked) return CTL_LIEN_TUC;
    const n = Number($("ctl-vong").value);
    return Number.isSafeInteger(n) && n >= 2 ? n : 1;
};
const simSig = () => JSON.stringify([ctlList, simSoVong(), ctlPlan && ctlPlan.o, ctlPlan && ctlPlan.canh]);

// dữ liệu mô phỏng của máy chủ, chỉ khi nó đúng với danh sách đang thấy
function simData() {
    const mp = ctlPlan && ctlPlan.mp;
    const gon = ds => ds.map(c => [c.i, c.j, c.xoay || 0]);
    return mp && JSON.stringify(gon(mp.diem)) === JSON.stringify(gon(ctlList)) ? mp : null;
}

function simWhy() {
    if (ctlRunning()) return "Khoá: xe thật đang chạy lộ trình.";
    if (!ctlList.length) return "Khoá: chưa có mốc nào";
    const mp = SIM.mp || simData();
    if (!mp) return ctlPlan && ctlPlan.loi ? "Khoá: " + ctlPlan.loi : "Khoá: đang chờ đường dự kiến từ máy chủ.";
    if (mp.loi) return "Khoá: " + mp.loi;
    return "";
}

function simStop() {
    SIM.che = "";
    if (SIM.hen) { clearInterval(SIM.hen); SIM.hen = null; }
}

function simReset() {
    simStop();
    Object.assign(SIM, { mp: null, vong: 1, k: 0, t: 0, het: false, dong: null });
}

const simBuoc = () => (SIM.vong === 1 ? SIM.mp.vong1 : SIM.mp.lap);

const simConVong = () => !!SIM.mp.lap.length && (SIM.soVong === CTL_LIEN_TUC || SIM.vong < SIM.soVong);

// tiến `dt` giây (thuần, để test)
function simTick(dt) {
    while (SIM.che && SIM.mp) {
        const b = simBuoc()[SIM.k];
        if (SIM.t + dt < b.t) { SIM.t += dt; break; }
        dt -= b.t - SIM.t;
        if (SIM.k + 1 < simBuoc().length) { SIM.k++; SIM.t = 0; }
        else if (simConVong()) { SIM.vong++; SIM.k = 0; SIM.t = 0; }
        else { SIM.t = b.t; SIM.het = true; simStop(); }
    }
    simRender();
    ctlDraw();
}

// bản chụp dữ liệu lúc bắt đầu (đã hết lộ trình thì về đầu); false = không bắt đầu được
function simBatDau() {
    if (simWhy()) return false;
    if (SIM.het) simReset();
    if (!SIM.mp) {
        const mp = simData();
        if (!mp || !mp.vong1.length) return false;
        Object.assign(SIM, { mp, soVong: simSoVong(), sig: simSig() });
    }
    return true;
}

function simPlay() {
    if (!simBatDau()) return;
    SIM.dong = null;
    SIM.che = "chay";
    SIM.luc = Date.now();
    if (!SIM.hen) SIM.hen = setInterval(() => {
        const now = Date.now(), dt = Math.min(SIM_NHIP_MAX_S, (now - SIM.luc) / 1000);
        SIM.luc = now;
        if (simDangMo()) simTick(dt);             // rời thẻ: đứng yên, quay lại chạy tiếp từ đúng chỗ
    }, 50);
    simRender();
}

// Nhảy NGAY tới trạng thái cuối của dòng kế trong danh sách; đang chạy / dừng giữa dòng thì tới cuối dòng đó
function simNhay() {
    const moi = !SIM.mp || SIM.het;
    if (!simBatDau()) return;
    let ds = simHanhDong(simBuoc(), SIM.mp.diem);
    let n = moi ? 0 : SIM.dong === null ? simDong(ds) : SIM.dong + 1;
    if (n >= ds.length) {                               // sang vòng sau (còn vòng, vì chưa "het")
        SIM.vong++;
        ds = simHanhDong(simBuoc(), SIM.mp.diem);
        n = 0;
    }
    simStop();
    SIM.dong = n;
    SIM.k = ds[n].buoc;
    SIM.t = simBuoc()[SIM.k].t;
    SIM.het = n === ds.length - 1 && !simConVong();
    simRender();
    ctlDraw();
}

function simPause() { simStop(); simRender(); ctlDraw(); }

function simViTri() {
    const mp = SIM.mp || simData();
    if (!mp || mp.loi || !mp.vong1.length) return null;
    const b = SIM.mp ? simBuoc()[SIM.k] : mp.vong1[0];
    const f = SIM.mp && b.t > 0 ? Math.min(1, SIM.t / b.t) : SIM.het ? 1 : 0;
    const l = (a, c) => a + (c - a) * f;
    return { x: l(b.x0, b.x1), y: l(b.y0, b.y1), h: l(b.h0, b.h1), b };
}

// quãng đường (mm) và thời gian (s) của một danh sách bước
const simTongBuoc = ds => ds.reduce((s, b) => [s[0] + Math.hypot(b.x1 - b.x0, b.y1 - b.y0), s[1] + b.t], [0, 0]);
const simChu = ([mm, s]) => `${(mm / 1000).toFixed(2)} m, khoảng ${Math.floor(s / 60)} phút ${Math.round(s % 60)} giây`;

function simTongText(mp, soVong) {
    const a = simTongBuoc(mp.vong1), b = simTongBuoc(mp.lap);
    if (soVong === CTL_LIEN_TUC) return `Vòng đầu: ${simChu(a)}. Mỗi vòng sau: ${simChu(b)} (lặp liên tục).`;
    const n = mp.lap.length ? soVong - 1 : 0;
    return `Cả lộ trình (${n + 1} vòng): ${simChu([a[0] + n * b[0], a[1] + n * b[1]])}.`;
}

// ----- danh sách hành động (lập từ đúng các bước mô phỏng của một vòng) -----
const simO = (x, y) => {
    const o = ctlInfo.o;
    return `(${Math.floor((x - o.x0_mm) / o.cell_mm)},${Math.floor((y - o.y0_mm) / o.cell_mm)})`;
};
const simDo = d => (d > 0 ? "+" : d < 0 ? "−" : "") + Math.abs(d) + "°";

// -> [{buoc: chỉ số bước, chu}] ; "Tới mốc" đứng trước dòng Xoay của mốc đó
function simHanhDong(buoc, diem) {
    const ds = [];
    buoc.forEach((b, k) => {
        const ten = ctlNhan(b.moc), giay = ` · ${b.t.toFixed(1)} s`;
        const toi = i => ds.push({ buoc: i, chu: `Tới mốc ${ten} (${diem[b.moc].i},${diem[b.moc].j})` });
        const quay = Math.round((b.h1 - b.h0) * 180 / Math.PI);
        if (b.loai === "quay") {
            const huong = ((Math.round(b.h1 * 180 / Math.PI) + 180) % 360 + 360) % 360 - 180;
            ds.push({ buoc: k, chu: `Quay tới hướng ${simDo(huong)} tại ${simO(b.x0, b.y0)} (quay ${simDo(quay)})${giay}` });
        } else if (b.loai === "thang") {
            ds.push({ buoc: k, chu: `Đi thẳng ${Math.round(Math.hypot(b.x1 - b.x0, b.y1 - b.y0))} mm: `
                + `${simO(b.x0, b.y0)} → ${simO(b.x1, b.y1)}${giay}` });
        } else if (b.loai === "xoay") {
            ds.push({ buoc: k, chu: `Xoay ${simDo(quay)} tại ${ten}${giay}` });
        } else if (b.t > 0) {
            ds.push({ buoc: k, chu: `Nghỉ giữa hai vòng${giay}` });
        }
        if (b.het) {
            if (b.loai === "xoay") {                    // tới mốc xong mới Xoay
                const x = ds.pop();
                toi(k - 1);
                ds.push(x);
            } else toi(k);
        }
    });
    return ds.map((d, n) => ({ buoc: d.buoc, chu: `${n + 1}. ${d.chu}` }));
}

// dòng đang sáng: -1 = chưa bắt đầu
function simDong(ds) {
    if (!SIM.mp) return -1;
    if (SIM.dong !== null) return SIM.dong;
    if (SIM.het) return ds.length - 1;
    return ds.findIndex(d => d.buoc >= SIM.k);
}

let simDsSig = "", simDsCur = -2, simDs = [];

function simDanhSach(mp) {
    const ol = $("sim-ds");
    const buoc = mp ? (SIM.mp ? simBuoc() : mp.vong1) : [];
    const soVong = SIM.mp ? SIM.soVong : simSoVong();
    $("sim-vong").textContent = !mp || soVong === 1 ? ""
        : `Vòng ${SIM.mp ? SIM.vong : 1}/${soVong === CTL_LIEN_TUC ? "∞" : soVong}`;
    const sig = mp ? JSON.stringify([buoc, mp.diem]) : "";
    if (sig !== simDsSig) {
        simDsSig = sig;
        simDsCur = -2;
        simDs = mp ? simHanhDong(buoc, mp.diem) : [];
        ol.innerHTML = "";
        for (const d of simDs) {
            const li = document.createElement("li");
            li.textContent = d.chu;
            ol.appendChild(li);
        }
    }
    const cur = simDong(simDs);
    if (cur === simDsCur) return;
    simDsCur = cur;
    for (let n = 0; n < simDs.length; n++) ol.children[n].className = n === cur ? "dang" : n < cur ? "xong" : "";
    const li = cur >= 0 ? ol.children[cur] : ol.children[0];
    if (li) ol.scrollTop = Math.max(0, (li.offsetTop || 0) - (ol.clientHeight || 0) / 2);     // chỉ cuộn danh sách
}

function simRender() {
    if ((SIM.mp && simSig() !== SIM.sig) || ctlRunning()) simReset();   // lộ trình / chướng ngại đổi: về đầu
    const why = simWhy(), mp = SIM.mp || simData();
    $("sim-khoa").textContent = why;
    $("sim-khoa").title = why;
    $("sim-chay").disabled = !!why || SIM.che === "chay";
    $("sim-buoc").disabled = !!why;
    $("sim-dung").disabled = !!why || !SIM.che;
    simDanhSach(why ? null : mp);
    if (why || !mp) { $("sim-chang").textContent = ""; $("sim-tong").textContent = ""; return; }
    const soVong = SIM.mp ? SIM.soVong : simSoVong();
    const k = SIM.mp ? simBuoc()[SIM.k].moc : 0;
    const tu = k ? ctlNhan(k - 1) : SIM.vong > 1 ? ctlNhan(mp.diem.length - 1) : "xuất phát";
    const vong = soVong === 1 ? "" : ` (vòng ${SIM.vong}/${soVong === CTL_LIEN_TUC ? "∞" : soVong})`;
    $("sim-chang").textContent = (SIM.het ? "Đã hết lộ trình." : `Chặng mô phỏng: ${tu} → ${ctlNhan(k)}${vong}.`)
        + ` Xuất phát: ${mp.xuat_phat}.`;
    $("sim-tong").textContent = simTongText(mp, soVong) + " Mô phỏng, thời gian chỉ ước lượng.";
}

// xe ảo: màu riêng, nửa trong suốt; CHỈ vẽ khi đang mở thẻ Mô phỏng (1.8.5)
function drawXeAo() {
    if (ctlRunning() || !simDangMo()) return;
    const p = simViTri();
    if (!p) return;
    const [cx, cy] = mmToCanvas(p.x, p.y);
    ctx.save();
    ctx.translate(cx, cy);
    ctx.rotate(-p.h);
    ctx.globalAlpha = .45;
    ctx.fillStyle = TH.warn;
    xeDuong(); ctx.fill();                       // cùng hình với xe thật (live.js)
    ctx.globalAlpha = .9;
    ctx.strokeStyle = TH.warn;
    ctx.lineWidth = 2;
    ctx.stroke();
    ctx.restore();
}

// ----- lớp "Vị trí": đầu = điểm xuất phát của lộ trình / chặng, đích = mốc đang tới -----
const vtO = c => {
    const o = typeof ctlInfo !== "undefined" && ctlInfo && ctlInfo.o;
    return o && c ? [o.x0_mm + ((c.i !== undefined ? c.i : c[0]) + .5) * o.cell_mm,
                     o.y0_mm + ((c.j !== undefined ? c.j : c[1]) + .5) * o.cell_mm] : null;
};
const vtChay = () => (typeof ctlRoute !== "undefined" && ctlRoute && ctlRoute.chay && !ctlRoute.quay ? ctlRoute : null);

function vtDich() {
    const r = vtChay();
    if (r && r.diem && r.diem[r.da_toi]) return vtO(r.diem[r.da_toi]);
    if (typeof ctlMark !== "undefined" && ctlMark && ctlMark.mode === "chay") return vtO(ctlMark.cell);
    const g = typeof live !== "undefined" && live && live.goal;          // lệnh goto từ terminal
    return g ? [g.x_mm, g.y_mm] : null;
}

function vtDau() {
    const r = vtChay();
    if (r) {
        if (r.da_toi > 0) return vtO(r.diem[r.da_toi - 1]);
        if (r.vong > 1) return vtO(r.diem[r.diem.length - 1]);
        return r.xuat_phat || null;
    }
    const c = typeof ctlPlan !== "undefined" && ctlPlan && ctlPlan.chang && ctlPlan.chang[0];
    return c && typeof ctlList !== "undefined" && ctlList.length ? vtO(c.dau) : null;
}

function drawViTri() {
    if (!LT.vt.hien) return;
    for (const [k, mm] of [["dau", vtDau()], ["dich", vtDich()]]) {
        const l = LT[k];
        if (!l.hien || !mm) continue;
        const [x, y] = mmToCanvas(mm[0], mm[1]);
        ctx.save();
        ctx.globalAlpha = l.alpha;
        const co = sanPx(l.co), nua = co / 2, chu = Math.max(10, Math.round(co * 0.25));
        drawMoc(l.hinh, x, y, nua, ltMau(k));
        const d = k === "dich" && LT.vt.sai && typeof live !== "undefined" && live && live.done;
        if (d && d.x_mm !== null && Math.hypot(d.x_mm - mm[0], d.y_mm - mm[1]) <= 300) {
            ctx.fillStyle = ltMau(k); ctx.font = `700 ${chu}px system-ui, sans-serif`; ctx.textAlign = "center";
            ctx.fillText(`sai ${d.err_mm} mm`, x, y + nua + chu);
        }
        ctx.restore();
    }
}

function drawLoTrinhVe() {
    const ve = { dk: drawDuKien, xc: drawXeChay, vt: drawViTri, chon: drawOSang,
                 vat: () => ltVatTren("vat"), vien: () => ltVatTren("vien"),
                 moc: () => { if (typeof drawCtlDich === "function") drawCtlDich(); } };       // mốc a, b, c…
    for (let i = LT.thu_tu.length - 1; i >= 0; i--) ve[LT.thu_tu[i]]();
    if (typeof showVehicle === "undefined" || showVehicle) drawXeAo();   // xe ảo đi cùng ô "Xe"
    drawMauThu();
}

// ---------------------------------------------------------------- menu "Hình xe" (ô "Xe"), trình duyệt nhớ
const XE_KHOA_NHO = "hinh-xe";
const XE_HINH = ["tron", "chu_nhat", "da_giac"];
const XE_SO = { truoc: [0, 1000], sau: [0, 1000], rong: [10, 1000], bo: [0, 500] };

function xeDat(f, v) {
    if (f === "hinh") XE.hinh = XE_HINH.indexOf(v) >= 0 ? v : "tron";
    else if (f === "mau") XE.mau = String(v);
    else if (f === "alpha") XE.alpha = Math.max(0, Math.min(100, Number(v) || 0)) / 100;
    else if (f === "diem") { const d = xeDocDiem(v); if (d) XE.diem = d; return !!d; }
    else XE[f] = ltSo(v, XE_SO[f][0], XE_SO[f][1], XE[f]);
    return true;
}

function xeHien() {
    $("xe-hinh").value = XE.hinh;
    $("xe-mau").value = themeHex(XE.mau || TH.carEdge);
    $("xe-alpha").value = String(Math.round(XE.alpha * 100));
    for (const f in XE_SO) $("xe-" + f).value = String(XE[f]);
    $("xe-cn").hidden = XE.hinh !== "chu_nhat";
    $("xe-dg").hidden = XE.hinh !== "da_giac";
    if (XE.hinh !== "da_giac" && xeVe) xeVeBat(false);
    xeDgHien();
}

const xeLuu = () => uiRemember(XE_KHOA_NHO, JSON.stringify(XE));

// ---------------------------------------------------------------- hình xe "đa giác": vẽ trên bản đồ
// DÙNG LẠI đúng công cụ "Đa giác" của thẻ Vật cản (`currentTool = "poly"`, `geomPolyAdd`, Enter /
// nhấp đúp, bám điểm đầu) – chỉ thay chỗ NHẬN kết quả: điểm đổi sang hệ xe rồi vào `XE.diem` thay vì
// vào danh sách hình. Sửa đỉnh dùng lại các hàm đo khoảng cách của phần chỉnh sửa map (`tkGanDiem`,
// `tkGanDoan`, `TK_GAN_GOC`, `TK_GAN_CANH`). Hình xe CHỈ để hiển thị: không gửi gì tới ESP, không đụng
// lập đường, không đụng firmware.
// Hệ toạ độ: gốc = tâm xe, +x = hướng mũi, +y = bên trái; neo (chỗ đặt gốc trên bản đồ) ĐÓNG BĂNG lúc bật.
let xeVe = null;            // {neo: {x, y, th}} – đang vẽ / đang sửa đỉnh; null = tắt
let xeKeo = null;           // chỉ số đỉnh đang kéo
const XE_DIEM_TOI_DA = 1000;        // |x|, |y| tối đa (mm) – như bản nhập tay trước đây
const XE_DINH_TOI_DA = 40;

function xeNeoLay() {
    const p = typeof live === "object" && live && live.pose;
    return p ? { x: p.x_mm, y: p.y_mm, th: p.th_mrad / 1000 } : { x: 0, y: 0, th: 0 };
}

const xeRaMap = (q, n) => [n.x + q[0] * Math.cos(n.th) - q[1] * Math.sin(n.th),
                           n.y + q[0] * Math.sin(n.th) + q[1] * Math.cos(n.th)];

function xeVaoXe(mx, my, n) {
    const dx = mx - n.x, dy = my - n.y;
    return [Math.round(dx * Math.cos(n.th) + dy * Math.sin(n.th)),
            Math.round(-dx * Math.sin(n.th) + dy * Math.cos(n.th))];
}

const xeTrongHan = p => p.every(v => Math.abs(v) <= XE_DIEM_TOI_DA);

function xeDgHien(chu) {
    const el = $("xe-dg-msg");
    if (el) el.textContent = chu !== undefined ? chu
        : xeVe ? `${XE.diem.length} đỉnh · kéo để sửa, chuột phải để xoá`
        : `${XE.diem.length} đỉnh`;
    const b = $("xe-ve");
    if (b) {
        b.setAttribute("aria-pressed", xeVe ? "true" : "false");
        b.classList.toggle("active", !!xeVe);
        b.textContent = xeVe ? "Xong" : "Vẽ trên bản đồ";
    }
}

function xeVeBat(on) {
    if (on) {
        if (typeof tagPickSet === "function") tagPickSet(false);
        if (typeof ctlPickSet === "function") ctlPickSet(false);
        xeVe = { neo: xeNeoLay() };
        xeKeo = null;
        if (typeof setTool === "function") setTool("poly");     // đúng công cụ của thẻ Vật cản
        xeDgHien("Bấm từng đỉnh quanh xe; bấm lại đỉnh đầu để xong");
    } else {
        xeVe = null;
        xeKeo = null;
        if (typeof currentTool === "string" && currentTool === "poly" && typeof setTool === "function")
            setTool("");
        xeDgHien();
    }
    ctlDraw();
}

// map.js gọi khi một đa giác vẽ xong (Enter / nhấp đúp / tự khép): true = đã nhận, không thêm vật cản
function xeVeNhan(points) {
    if (!xeVe) return false;
    const q = points.map(p => xeVaoXe(p[0], p[1], xeVe.neo));
    if (q.length < 3 || !q.every(xeTrongHan)) {
        xeDgHien(q.length < 3 ? "Cần ít nhất 3 đỉnh – vẽ lại" : `Đỉnh ngoài ±${XE_DIEM_TOI_DA} mm – vẽ lại`);
        return true;                                             // vẫn NHẬN: không biến thành vật cản
    }
    XE.diem = q.slice(0, XE_DINH_TOI_DA);
    XE.hinh = "da_giac";
    xeLuu();
    if (typeof setTool === "function") setTool("");              // vẽ xong: sang sửa đỉnh
    xeHien();
    ctlDraw();
    return true;
}

// đỉnh dưới con trỏ (px màn hình) – dùng lại `tkGanDiem` của phần chỉnh sửa map
function xeDinhTai(px, py) {
    if (!xeVe) return -1;
    return XE.diem.findIndex(q => tkGanDiem(px, py, xeRaMap(q, xeVe.neo)) <= TK_GAN_GOC);
}

// map.js: chuột xuống. true = đã nhận sự kiện
function xeVeXuong(e) {
    if (!xeVe || currentTool) return false;
    if (typeof tagPickOn === "function" && tagPickOn()) return false;
    if (typeof ctlPickOn === "function" && ctlPickOn()) return false;
    const i = xeDinhTai(e.offsetX, e.offsetY);
    if (e.button === 2) {                                        // chuột phải lên đỉnh = xoá (tối thiểu 3)
        if (i < 0) return false;
        if (e.preventDefault) e.preventDefault();
        if (XE.diem.length > 3) { XE.diem.splice(i, 1); xeLuu(); xeHien(); ctlDraw(); }
        else xeDgHien("Đa giác phải còn ít nhất 3 đỉnh");
        return true;
    }
    if (e.button !== 0) return false;
    xeKeo = i >= 0 ? i : null;
    return true;                                                 // nuốt chuột trái: không chọn / kéo hình vẽ
}

function xeVeDi(e) {
    if (!xeVe || currentTool) return false;
    if (xeKeo === null) {
        canvas.style.cursor = xeDinhTai(e.offsetX, e.offsetY) >= 0 ? "move" : "";
        return false;
    }
    const q = xeVaoXe(...canvasToMm(e.offsetX, e.offsetY), xeVe.neo);
    if (xeTrongHan(q)) { XE.diem[xeKeo] = q; ctlDraw(); }
    return true;
}

function xeVeNha() {
    if (xeKeo === null) return false;
    xeKeo = null;
    xeLuu();
    xeHien();
    return true;
}

// nhấp đúp lên cạnh = thêm đỉnh (như thêm góc tường)
function xeVeDoi(e) {
    if (!xeVe || currentTool) return false;
    const pts = XE.diem.map(q => xeRaMap(q, xeVe.neo));
    const k = pts.findIndex((a, i) => tkGanDoan(e.offsetX, e.offsetY, a, pts[(i + 1) % pts.length]) <= TK_GAN_CANH);
    if (k < 0) return false;
    if (XE.diem.length >= XE_DINH_TOI_DA) { xeDgHien(`Tối đa ${XE_DINH_TOI_DA} đỉnh`); return true; }
    const a = XE.diem[k], b = XE.diem[(k + 1) % XE.diem.length];
    XE.diem.splice(k + 1, 0, [Math.round((a[0] + b[0]) / 2), Math.round((a[1] + b[1]) / 2)]);
    xeLuu();
    xeHien();
    ctlDraw();
    return true;
}

function xeVeEsc() {
    if (!xeVe) return false;
    xeVeBat(false);
    return true;
}

function xeVePanel(mo) { if (!mo && xeVe) xeVeBat(false); }

function xeMacDinh() {
    XE.diem = XE_DIEM_MD.map(p => p.slice());
    xeLuu();
    xeHien();
    xeDgHien("Đã về 4 đỉnh mặc định");
    ctlDraw();
}

// neo + đa giác + tay nắm (map.js gọi trong draw)
const XE_MUI_MM = 200;              // chiều dài mũi tên "+x = hướng mũi"

function drawXeVe() {
    if (!xeVe) return;
    const n = xeVe.neo, pts = XE.diem.map(q => xeRaMap(q, n));
    ctx.save();
    ctx.strokeStyle = TH.acc;
    ctx.lineWidth = 1.5;
    if (pts.length >= 2) {
        ctx.setLineDash([6, 4]);
        ctx.beginPath();
        pts.forEach((p, k) => { const [x, y] = mmToCanvas(p[0], p[1]); if (k) ctx.lineTo(x, y); else ctx.moveTo(x, y); });
        ctx.closePath();
        ctx.stroke();
        ctx.setLineDash([]);
    }
    const [ox, oy] = mmToCanvas(n.x, n.y);                       // gốc = tâm xe
    const [ax, ay] = mmToCanvas(...xeRaMap([XE_MUI_MM, 0], n));
    ctx.beginPath(); ctx.moveTo(ox - 6, oy); ctx.lineTo(ox + 6, oy);
    ctx.moveTo(ox, oy - 6); ctx.lineTo(ox, oy + 6); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(ox, oy); ctx.lineTo(ax, ay); ctx.stroke();   // +x = hướng mũi
    ctx.fillStyle = TH.acc;
    for (const p of pts) {
        const [x, y] = mmToCanvas(p[0], p[1]);
        ctx.beginPath(); ctx.arc(x, y, 4, 0, Math.PI * 2); ctx.fill();
    }
    ctx.restore();
}


// ---------------------------------------------------------------- menu "Nón xe", trình duyệt nhớ (vẽ: live.js, thoat_bien.js)
const NON_KHOA_NHO = "non-cam";       // tên cũ của mục: GIỮ để cấu hình đã lưu không mất
const NON_TRUONG = k => ["hien", "mau", "alpha", "net"].filter(f => f in NON[k]);
const nonNetOk = (k, v) => LAYER_NET.indexOf(v) >= 0 || (v === "khong" && k in NON_QUAT_ALPHA);     // "không" viền: chỉ hai quạt

function nonDat(k, f, v) {
    const l = NON[k];
    if (f === "hien") l.hien = !!v;
    else if (f === "mau") l.mau = String(v);
    else if (f === "net") l.net = nonNetOk(k, v) ? v : "lien";
    else l.alpha = v === null ? null : Math.max(0, Math.min(100, Number(v) || 0)) / 100;
}

function nonHien() {
    for (const k in NON) {
        $(`non-${k}-hien`).checked = NON[k].hien;
        $(`non-${k}-mau`).value = themeHex(NON[k].mau || nonNen(k));
        if ("alpha" in NON[k]) $(`non-${k}-alpha`).value = String(Math.round(nonAlpha(k) * 100));
        $(`non-${k}-net`).value = NON[k].net;
    }
}

function nonGan() {
    let nho = {};
    try { nho = JSON.parse(uiRecall(NON_KHOA_NHO, "{}")) || {}; } catch (e) {}
    for (const k in NON) for (const f of NON_TRUONG(k)) {
        const v = nho[k] && nho[k][f];
        if (v !== undefined) nonDat(k, f, f === "alpha" && v !== null ? v * 100 : v);
    }
    nonHien();
}

// Mẫu: nón xe thật đang hiện sẵn thì khỏi vẽ thêm. Chỗ đặt: pose nhập gần nhất, chưa có thì tâm ô mẫu, θ = 0
function nonMauVe(k) {
    if (!showCone || !NON[k].hien || (k === "that" && showVehicle && live && live.pose)) return;
    let p = typeof vttNonCuoi !== "undefined" ? vttNonCuoi : null;
    if (!p) {
        const o = ltThuO(), l = oSangLuoi();
        if (!o) return;
        p = { x_mm: l.x0_mm + (o[0] + .5) * l.cell_mm, y_mm: l.y0_mm + (o[1] + .5) * l.cell_mm, th_deg: 0 };
    }
    if (nonLaQuat(k)) { if (!drawThoatCo()) tbVe(Object.assign({ cho: "OK" }, TB_MAU, { x_mm: p.x_mm, y_mm: p.y_mm }), [k]); return; }
    if (k === "pose") drawNonPose(p); else drawCamCone({ x_mm: p.x_mm, y_mm: p.y_mm, th_mrad: p.th_deg * Math.PI / .18 }, k);
}

$("non-gear").addEventListener("click", () => {
    const g = $("non-kieu");
    g.hidden = !g.hidden;
    if (!g.hidden) { nonHien(); ltThu = "non-pose"; } else if (ltThu.indexOf("non-") === 0) ltThu = "";
    ctlDraw();
});
for (const k in NON) for (const f of NON_TRUONG(k)) {
    const el = $(`non-${k}-${f}`);
    el.addEventListener(f === "mau" || f === "alpha" ? "input" : "change", () => {
        nonDat(k, f, f === "hien" ? el.checked : el.value);
        ltThu = "non-" + k;
        uiRemember(NON_KHOA_NHO, JSON.stringify(NON));
        ctlDraw();
    });
}

function xeGan() {
    $("xe-gear").addEventListener("click", () => { $("xe-kieu").hidden = !$("xe-kieu").hidden; });
    $("xe-ve").addEventListener("click", () => xeVeBat(!xeVe));
    $("xe-md").addEventListener("click", xeMacDinh);
    for (const f of ["hinh", "mau", "alpha"].concat(Object.keys(XE_SO))) {
        const el = $("xe-" + f);
        el.addEventListener(f === "mau" || f === "alpha" ? "input" : "change", () => {
            if (!xeDat(f, el.value)) return;
            xeLuu();
            if (f !== "mau" && f !== "alpha") xeHien();
            ctlDraw();
        });
    }
    let nho = {};
    try { nho = JSON.parse(uiRecall(XE_KHOA_NHO, "{}")) || {}; } catch (e) {}
    for (const f in XE) {
        if (nho[f] === undefined) continue;
        xeDat(f, f === "alpha" ? nho[f] * 100 : f === "diem" ? [].concat(nho[f]).map(p => String(p)).join(";") : nho[f]);
    }
    xeHien();
}

$("sim-chay").addEventListener("click", simPlay);
$("sim-buoc").addEventListener("click", simNhay);
$("sim-dung").addEventListener("click", simPause);
ltGan();
ltNap();
xeGan();
nonGan();
simRender();
