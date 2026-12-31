// SCAN / TAGOK (2.4.0). Nút #ctl-scan cùng hàng, cùng cỡ với RUN/STOP. Mọi trạng thái do MÁY CHỦ giữ (/api/quet);
// trang chỉ vẽ lại.
//
// 2.4.0 (người dùng yêu cầu 2026-12-19): KHÔNG còn hộp nổi "Soát bản đồ trước khi quét". Việc soát + sửa điểm dò
// nằm trong mục gập / mở "Lộ trình dò tag" của thẻ Điều khiển (`quet_sua.js`), hình vẽ ngay trên bản đồ chính;
// nút SCAN chỉ MỞ / CUỘN TỚI mục đó. Hộp lệnh nạp (C2) và TAGOK vẫn dùng hộp hỏi CHUNG của trang
// (`hoiMo` / `hoiMoManHep` trong phong.js, hàng lệnh `tkLenhHang` trong map.js). Đang SCAN: máy chủ trả 409
// "Đang SCAN" cho mọi thao tác ghi khác; ở đây thêm `inert` cho phần giao diện đó.
//
// 2.4.2 (người dùng yêu cầu 2026-12-19): bấm SCAN là vào CHẾ ĐỘ QUÉT (máy chủ giữ cờ `che_do_quet`, API trả 409
// "Đang ở chế độ quét…" cho mọi đường ghi khác). Khoá giao diện nằm MỘT chỗ: `qKhoaUi`. Nút STOP luôn bấm được;
// thẻ Sự kiện chỉ xem vẫn mở. Ra khỏi chế độ: TAGOK, hoặc nút "Thoát quét" (hỏi lại bằng hộp chung).
"use strict";
const qEl = (id) => document.getElementById(id);
let qTT = null;                 // /api/quet gần nhất
let qBusy = false;
let qEdHienTai = null;          // mô hình khung sửa điểm đang mở (null = mục đóng / chưa nạp)
let qMsg = "";

function qMk(tag, attrs, ...con) {
    const e = document.createElement(tag);
    for (const k in attrs || {}) {
        if (k === "class") e.className = attrs[k];
        else if (k === "text") e.textContent = attrs[k];
        else if (k === "value") e.value = String(attrs[k]);
        else if (k.startsWith("on")) e.addEventListener(k.slice(2), attrs[k]);
        else if (attrs[k] == null) continue;
        else e.setAttribute(k, attrs[k]);
    }
    for (const c of con) if (c != null) e.append(c);
    return e;
}

async function qApi(path, body, method) {
    try {
        const r = await fetch("/api/quet" + path, method === "GET" ? undefined : {
            method: "POST", headers: { "Content-Type": "application/json" },
            body: JSON.stringify(Object.assign({ cid: typeof ctlCid !== "undefined" ? ctlCid : "" }, body || {})) });
        return await r.json();
    } catch (e) { return { ok: false, ma_loi: "MANG", info: "mất kết nối máy chủ AGV Map (" + (e && e.message ? e.message : e) + ")" }; }
}

function qDangQuet() { return !!(qTT && qTT.pha === "DANG_QUET"); }

// CHẾ ĐỘ QUÉT (2.4.2): trạng thái do MÁY CHỦ giữ (`/api/quet` -> che_do_quet), không phải cờ của trang.
function qCheDo() { return !!(qTT && qTT.che_do_quet) || qDangQuet(); }

// --------------------------------------------------------------------------------- khoá giao diện (MỘT chỗ duy nhất)
// Chế độ quét: chỉ mục "Lộ trình dò tag" (+ khối Đang SCAN) hoạt động; thẻ Sự kiện chỉ xem vẫn mở; nút STOP
// (dừng khẩn) LUÔN bấm được. Ngoài chế độ quét: ngược lại, mục "Lộ trình dò tag" mờ.
const QUET_NHOM_MO = ["ctl-nhom-bao", "ctl-nhom-dau", "quet-nhom", "quet-lo-nhom"];

// máy đang xem (không giữ quyền điều khiển): các thẻ sửa vẫn khoá khi ra khỏi chế độ quét
function qXemThoi(p) {
    return typeof quyenLai === "function" && !quyenLai() && QUYEN_THE.indexOf(p.dataset.panel) >= 0;
}

function qKhoaUi(on) {
    document.body.classList.toggle("dang-scan", on);
    const giu = new Set(["ctl", "evt"]);                       // thẻ Sự kiện (chỉ xem) không khoá
    document.querySelectorAll(".drawer .panel").forEach((p) => {
        if (!giu.has(p.dataset.panel)) p.inert = on || qXemThoi(p);
    });
    const ctl = document.querySelector('.panel[data-panel="ctl"]');
    if (!ctl) return;
    ctl.querySelectorAll(".group").forEach((g) => {
        g.inert = on ? QUET_NHOM_MO.indexOf(g.id) < 0 : g.id === "quet-lo-nhom";
    });
    const cot = ctl.querySelector(".ctl-cot");                 // POSE / Chờ ở mốc / Quét tag / Tốc độ… (MỐC, LOOP TOUR nằm trong khối "Lộ trình" ở trên)
    if (cot) cot.inert = on;
    const pose = qEl("ctl-pose-khoi");                         // POSE nằm trong cụm ghim đầu thẻ
    if (pose) pose.inert = on;
    if (on && typeof vttMo !== "undefined" && vttMo) vttDong();
    const hep = qEl("noi-pause");                              // PAUSE duy nhất của trang: khoá như máy chủ
    if (hep) hep.inert = on && !qDangQuet();                   // (chế độ quét: 409; đang SCAN: cho PAUSE)
    const m = qEl("ctl-stop"), ms = qEl("noi-stop");           // NGOẠI LỆ an toàn: STOP luôn bấm được
    if (m) m.inert = false;
    if (ms) ms.inert = false;
    const bang = qEl("quet-che-do");
    if (bang) bang.hidden = !on;
    const ra = qEl("quet-thoat");
    if (ra) ra.hidden = qDangQuet() || !!(qTT && qTT.fw_quet_tren_xe);
}

// Vào chế độ quét (máy chủ giữ trạng thái) -> true nếu vào được
async function qVaoQuet() {
    if (qCheDo()) return true;
    const j = await qApi("/che_do", { bat: true });
    if (!j.ok) {                                               // lý do hiện cả dưới nút lẫn trong mục
        qBao(j.info || j.ma_loi || "máy chủ từ chối (không có lý do)");
        qLoTrong(qMsg);
        return false;
    }
    qTT = j;
    qRender();
    return true;
}

// "Thoát quét": hỏi lại rồi trả thẻ Điều khiển về bình thường (không xoá config_scan.h, không gửi gì tới xe)
async function qThoatQuet() {
    const v = await qHoi([["Thoát chế độ quét?", "dam"],
        ["Các mục khác của thẻ Điều khiển mở lại; lộ trình dò đã soát và config_scan.h vẫn giữ nguyên.", ""]],
    [["Thoát quét", true], ["Huỷ", false]]);
    if (v !== true) return;
    const j = await qApi("/che_do", { bat: false });
    if (!j.ok) { qBao(j.info || j.ma_loi || "máy chủ từ chối (không có lý do)"); return; }
    qTT = j;
    const d = qEl("quet-lo-nhom");
    if (d && d.open) d.open = false;
    qLoDongLai();
    qRender();
}

// ---------------------------------------------------------------------------------------------- nút SCAN / TAGOK
function qNut() {
    const b = qEl("ctl-scan");
    if (!qTT) { b.disabled = true; return; }
    const dang = qDangQuet();
    b.className = dang ? "tagok" : "scan";
    qEl("ctl-scan-text").textContent = dang ? "TAGOK" : "SCAN";
    b.disabled = !(typeof ctlReady === "function" && ctlReady()) || qBusy;
    b.title = dang ? "TAGOK: kết thúc SCAN, phân tích ảnh đã ghi" : "SCAN: mở mục \"Lộ trình dò tag\" để soát bản đồ và điểm dò";
    b.setAttribute("aria-label", b.title);
}


// Hộp hỏi chung: chu = [[dòng, lớp]], nut = [[nhãn, giá trị]], them = phần tử dưới chữ. -> giá trị nút bấm | null
function qHoi(chu, nut, them) {
    if (typeof hoiMoManHep !== "function") return Promise.resolve(null);
    return hoiMoManHep(chu, nut, "quet", them);
}

// Lý do (từ chối / lỗi) LUÔN hiện thành thông báo nổi, lỗi ở lại tới khi đóng, và, khi có hộp, trong hộp.
function qBao(text) {
    qMsg = text || "";
    const st = qEl("quet-st");
    st.textContent = qMsg;
    st.className = "small" + (qMsg && /KHÔNG|không|lỗi|Lỗi|chưa|CHƯA|mất|từ chối/.test(qMsg) ? " err" : "");
}

async function qBam() {
    if (qBusy) return;
    try {
        if (qDangQuet()) return await qTagok();
        if (!await qVaoQuet()) return;             // SCAN = vào CHẾ ĐỘ QUÉT (máy chủ nhớ)
        return await qLoMo();                      // rồi mở / cuộn tới mục "Lộ trình dò tag"
    } catch (e) {
        qBusy = false; qNut();
        const m = "Lỗi giao diện SCAN: " + (e && e.message ? e.message : e);
        qBao(m);
        await qHoi([[m, "dam"]], [["Đóng", null]]);
    }
}

// -> pv | null (lý do đã hiện ở #quet-st)
async function qXemTruoc(kh) {
    qBusy = true; qBao("đang soát bản đồ…"); qNut();
    let j;
    try { j = await qApi("/xem_truoc", kh ? { ke_hoach: kh } : {}); } finally { qBusy = false; qNut(); }
    if (!j.ok) { qBao(j.info || j.ma_loi || "máy chủ từ chối (không có lý do)"); return null; }
    qBao("");
    return j;
}

// ------------------------------------------------------------------- mục "Lộ trình dò tag" (thẻ Điều khiển)
function qLoMoKhong() {
    const d = qEl("quet-lo-nhom");
    return !!(d && d.open);
}

function qLoThan() { return qEl("quet-lo-than"); }

function qLoTrong(chu) {
    const th = qLoThan();
    if (th) th.replaceChildren(qMk("p", { class: "small mut", text: chu }));
}

// Nạp (hoặc nạp lại) mô hình sửa điểm vào mục; mở mục + cuộn tới nếu `cuon`.
async function qLoMo(cuon) {
    const d = qEl("quet-lo-nhom");
    if (d && !d.open) d.open = true;
    if (typeof setPanel === "function") setPanel("ctl", false);
    if (d && d.scrollIntoView && cuon !== false) d.scrollIntoView({ block: "nearest" });
    if (qEdHienTai) { qLoVe(); return qEdHienTai; }
    qLoTrong("đang soát bản đồ…");
    // 2.4.3: ĐÃ CÓ bản xác nhận còn hiệu lực (sau F5, sau khi nạp firmware quét) -> dựng lại ĐÚNG kế hoạch đó,
    // KHÔNG xin mẫu đề xuất mới. Trước đây mục quay về mẫu 4 góc, bấm xác nhận lần nữa là ghi đè config_scan.h
    // bằng mã quét khác với firmware đang chạy trên xe.
    const xn0 = qTT && qTT.xac_nhan, kh0 = xn0 && xn0.ke_hoach;
    const pv = await qXemTruoc(kh0 || undefined);
    if (!pv) { qLoTrong(qMsg); return null; }
    try {
        qEdHienTai = qSuaDiem(pv);
    } catch (e) {
        qEdHienTai = null;
        const m = "Lỗi giao diện SCAN: " + (e && e.message ? e.message : e);
        qBao(m); qLoTrong(m);
        return null;
    }
    qLoThan().replaceChildren(qEdHienTai.el);
    qLoVe();
    // Có bản xác nhận khớp firmware -> mở luôn hộp C2 ("Lệnh nạp & Xác nhận SCAN"): người dùng không phải
    // bấm "Xác nhận & tạo lệnh nạp" lần nữa (lần bấm đó sẽ ghi đè config_scan.h bằng kế hoạch đang hiện).
    if (kh0) qC2VeSau();
    return qEdHienTai;
}

// Mở hộp C2 ở nhịp sau (để qLoMo trả về trước) và KHÔNG BAO GIỜ im lặng khi hỏng.
function qC2VeSau() {
    Promise.resolve().then(() => qC2()).catch((e) => {
        const m = "Lỗi giao diện SCAN (hộp lệnh nạp): " + (e && e.message ? e.message : e);
        qBao(m);
        if (qEdHienTai) qEdHienTai.baoXn(m);
    });
}

function qLoDongLai() {
    qEdHienTai = null;
    qLoTrong("Bấm SCAN (hoặc mở lại mục này) để soát bản đồ.");
    qLoVe();
}

// Gọi /xac_nhan một lần (ghi config_scan.h). `ghiDe` = người dùng đã đồng ý ghi đè bản đang nạp trên xe.
async function qGhiXacNhan(ed, ghiDe) {
    qBusy = true; qBao(ghiDe ? "đang ghi đè config_scan.h…" : "đang ghi config_scan.h…"); qNut();
    try {
        return await qApi("/xac_nhan", {
            ke_hoach: ed.plan(), tick: ed.tick.checked, ten_phong: ed.ten.value, ghi_de: !!ghiDe});
    } finally { qBusy = false; qNut(); }
}

// "Xác nhận & tạo lệnh nạp": kiểm lại đúng chỗ vừa sửa, ghi config_scan.h, rồi mở hộp lệnh nạp (C2)
async function qXacNhanLo() {
    const ed = qEdHienTai;
    if (!ed || qBusy) return;
    ed.baoXn("");
    const loi = await ed.chot();
    if (loi.length) { qBao("Chưa xác nhận được – sửa điểm sai: " + loi.join("; ")); ed.baoXn("Chưa xác nhận được – sửa điểm sai ở trên."); return; }
    let j = await qGhiXacNhan(ed, false);
    // 2.4.3: mã quét mới khác bản đang chạy trên xe -> máy chủ đòi hỏi lại trước khi ghi đè config_scan.h
    if (!j.ok && j.ma_loi === "GHI_DE") {
        const v = await qHoi([["Ghi đè config_scan.h?", "dam"], [j.info || "", ""],
            ["Bản quét đang nạp trên xe sẽ không còn khớp: phải build + nạp lại theo lệnh mới.", ""]],
        [["Ghi đè", true], ["Huỷ", false]]);
        if (v !== true) { qBao("Chưa ghi đè config_scan.h."); ed.baoXn("Chưa ghi đè config_scan.h."); return; }
        j = await qGhiXacNhan(ed, true);
    }
    // Lý do hiện ở CẢ hai chỗ: dòng dưới nút SCAN (đầu thẻ) và ngay dưới nút này (chỗ người dùng đang nhìn).
    if (!j.ok) { const m = j.info || j.ma_loi || "máy chủ từ chối (không có lý do)"; qBao(m); ed.baoXn(m); return; }
    ed.baoXn("");
    qBao("Đã xác nhận bản đồ. Chạy các lệnh trong terminal.");
    await qLay();
    return qC2();
}

// ---------------------------------------------------------------------------------------------- C2: lệnh nạp + Xác nhận SCAN
async function qC2() {
    let thong = "";
    for (;;) {
        await qLay();
        const t = qTT, x = t && t.xac_nhan;
        if (!x) { qBao("Bản xác nhận không còn hiệu lực: soát lại bản đồ."); return qLoMo(); }
        if (qDangQuet()) return;
        const dk = t.dieu_kien || { ok: false, ly_do: [] };
        const chu = [["Đã xác nhận bản đồ", "dam"],
            [`${x.ten_phong} · mã khung ${x.ma_khung} · mã quét ${x.ma_quet} · ${x.gio}`, ""],
            ["Xe phải ở ĐÚNG điểm xuất phát; không tắt pin 3S khi nạp. Chạy từng lệnh trong terminal.", ""]];
        (dk.ly_do || []).forEach((l) => chu.push([l, "dam"]));
        if (thong) chu.push([thong, "dam"]);
        const nut = (dk.ok ? [["Xác nhận SCAN", "bd"]] : []).concat([["Kiểm lại điều kiện", "lai"], ["Sửa lộ trình dò", "pv"], ["Đóng", null]]);
        const v = await qHoi(chu, nut, qCacBuoc(t.buoc));
        if (v === null || v === undefined) return;
        if (v === "pv") return qLoMo();
        if (v === "bd") {
            const j = await qBatDau();
            if (j.ok) return;
            thong = j.info || j.ma_loi || "máy chủ từ chối (không có lý do)";
        } else thong = "";
    }
}

async function qBatDau() {
    if (typeof oSangTat === "function") oSangTat("quet");
    qBusy = true; qBao("đang gửi SCAN START…"); qNut();
    let j;
    try { j = await qApi("/bat_dau", {}); } finally { qBusy = false; qNut(); }
    if (!j.ok) { qBao(j.info || j.ma_loi || "máy chủ từ chối (không có lý do)"); return j; }
    qBao("");
    await qLay();
    return j;
}

// ---------------------------------------------------------------------------------------------- C4: TAGOK
let qDaDoiEl = null, qNeoEl = null;
const qIds = (el) => (el ? el.value.split(/[ ,;]+/).filter(Boolean).map(Number).filter(Number.isInteger) : []);
function qNeo() { return qIds(qNeoEl); }
function qDaDoi() {
    return qIds(qDaDoiEl);
}

async function qTagok(force) {
    if (!force) {
        const hoi = await qHoi([["Kết thúc SCAN (TAGOK)?", "dam"],
            ["Nếu xe còn đang quét sẽ gửi SCAN STOP, rồi dừng ghi và phân tích ảnh đã ghi.", ""]], [["TAGOK", true], ["Huỷ", false]]);
        if (hoi !== true) return;
    }
    qBusy = true; qBao("đang dừng quét và phân tích…"); qNut();
    let j;
    try { j = await qApi("/tagok", { force: !!force, da_doi: qDaDoi(), neo: qNeo() }); } finally { qBusy = false; qNut(); }
    if (!j.ok) {
        qBao(j.info || j.ma_loi || "máy chủ từ chối (không có lý do)");
        if (j.ma_loi === "KHONG_DUNG") {
            const v = await qHoi([[qMsg, "dam"], ["Vẫn kết thúc ghi và phân tích (xe có thể còn chạy)?", ""]], [["Vẫn kết thúc", true], ["Huỷ", false]]);
            if (v === true) return qTagok(true);
        } else await qHoi([[qMsg, "dam"]], [["Đóng", null]]);
        return;
    }
    qBao("");
    await qLay();
    await qKetQuaHop();
}

async function qKetQuaHop() {
    for (;;) {
        const kq = qTT && qTT.ket_qua;
        if (!kq) return;
        const chu = [["Kết quả khảo sát (TAGOK)", "dam"], [`${kq.n_dong} dòng · ${kq.csv}`, ""]];
        (kq.canh_bao || []).forEach((t) => chu.push([t, "dam"]));
        const v = await qHoi(chu, [["Phân tích lại", "lai"], ["Đóng", null]], qKetQuaDom(true));
        if (v !== "lai") return;
        const j = await qApi("/phan_tich", { csv: kq.csv, da_doi: qDaDoi(), neo: qNeo() });
        if (j.ok) { qTT.ket_qua = j.ket_qua; if (typeof tinTai === "function") tinTai(); }
        else qBao(j.info || j.ma_loi);
        qRender();
    }
}

async function qTiep() {
    const j = await qApi("/tiep", {});
    qBao(j.ok && j.ok_xe ? "đã gửi GO" : "GO không được nhận: " + (j.ma_loi || j.info || ""));
}

async function qLay() {
    try {
        const r = await fetch("/api/quet");
        const j = await r.json();
        if (j.ok) qTT = j;
    } catch (e) { /* giữ trạng thái cũ */ }
    qRender();
}

// ---------------------------------------------------------------------------------------------- vẽ
function qCacBuoc(buoc) {
    const goc = qMk("div", { class: "nap-khoi" });
    (buoc || []).forEach((b, k) => {
        goc.append(qMk("div", { class: "nap-dau", text: (k + 1) + ". " + b.tieu_de }));
        b.lenh.forEach((l) => tkLenhHang(goc, l));
        if (b.ghi_chu) b.ghi_chu.split("\n").forEach((t) => goc.append(qMk("div", { class: "nap-ghi", text: t })));
    });
    return goc;
}

function qBang(cot, hang, cls) {
    const t = qMk("table", { class: cls || "quet-bang" });
    const th = qMk("tr");
    cot.forEach((c) => th.append(qMk("th", { text: c })));
    t.append(qMk("thead", {}, th));
    const tb = qMk("tbody");
    hang.forEach((h) => { const tr = qMk("tr"); h.forEach((v) => tr.append(qMk("td", { text: v == null ? "—" : String(v) }))); tb.append(tr); });
    t.append(tb);
    return qMk("div", { "data-cuon-ngang": "1" }, t);
}

function qDangChayDom() {
    const f = document.createDocumentFragment(), t = qTT, ev = (t.xe && t.xe.scan_ev) || {}, td = t.tien_do || {};
    f.append(qMk("h4", { text: "Đang SCAN" }));
    f.append(qMk("p", { class: "small", "data-so": "1", text: `Trạng thái ${ev.state || "—"} · vòng ${ev.vong ?? "—"} · điểm ${ev.diem ?? "—"} · hướng ${ev.huong_deg ?? "—"}°` + (ev.why ? ` (${ev.why})` : "") }));
    const tt = td.theo_tag || {};
    f.append(qMk("p", { class: "small", "data-so": "1", text: "Quan sát: " + (Object.keys(tt).length ? Object.entries(tt).map(([k, v]) => `ID${k}=${v}`).join("  ") : "chưa có") + ` · ${td.n_dong || 0} dòng` }));
    if (t.khoi_dong_lai) f.append(qMk("p", { class: "canh small", text: "Máy chủ vừa khởi động lại: KHÔNG ghi tiếp. Bấm TAGOK để phân tích phần đã ghi." }));
    f.append(qMk("button", { type: "button", text: "Chạy tiếp (GO)", onclick: () => qTiep() }));
    f.append(qMk("p", { class: "small mut", text: "Tạm dừng: nút PAUSE dưới bản đồ. Dừng khẩn cấp là công tắc pin." }));
    return f;
}

function qKetQuaDom(trongHop) {
    const kq = qTT.ket_qua, f = qMk("div", { class: "nap-khoi" });
    if (!trongHop) {
        f.append(qMk("h4", { text: "Kết quả khảo sát" }));
        f.append(qMk("div", { class: "small", "data-so": "1", text: `${kq.n_dong} dòng · ${kq.csv}` }));
        (kq.canh_bao || []).forEach((t) => f.append(qMk("div", { class: "canh", text: t })));
    }
    if ((kq.bang || []).length) {
        const ks = Object.keys(kq.bang[0]);
        f.append(qBang(ks, kq.bang.map((r) => ks.map((k) => (typeof r[k] === "number" ? Math.round(r[k] * 1000) / 1000 : r[k])))));
    }
    qDaDoiEl = qMk("input", { type: "text", value: (kq.da_doi || []).join(","), autocomplete: "off" });
    f.append(qMk("label", { class: "small", text: "Tag đã dời (ID, cách nhau dấu phẩy) " }, qDaDoiEl));
    // "Tag neo" (2026-12-20): ID người dùng KHAI là chắc chắn chưa dời -> coi như "đạt" để làm mốc đo các tag
    // còn lại. Cần khi không khung nào thấy >= 2 tag đã biết (phép so chéo không chạy được).
    qNeoEl = qMk("input", { type: "text", value: (kq.neo || []).join(","), autocomplete: "off" });
    f.append(qMk("label", { class: "small", title: "Lời khai của bạn, không phải kết quả đo: tag này được coi là đạt",
                            text: "Tag neo – chắc chắn CHƯA dời (ID) " }, qNeoEl));
    if ((kq.yaml || []).length) {
        f.append(qMk("div", { class: "nap-dau", text: "Khối yaml đề xuất (CHỈ in, không ghi apriltag.yaml)" }));
        tkLenhHang(f, kq.yaml.join("\n"));
    }
    f.append(qMk("a", { class: "small", href: "/api/quet/csv?f=" + encodeURIComponent(kq.csv), text: "Tải CSV" }));
    f.append(qNapLaiDom(qTT.nap_lai));
    return f;
}

function qNapLaiDom(n) {
    const f = qMk("div", { class: "nap-khoi" });
    f.append(qMk("div", { class: "nap-dau", text: "Nạp lại firmware sa bàn" }));
    if (!n) return f;
    f.append(qMk("div", { class: "small", text: n.ten ? "Bản đã nạp trước firmware quét: " + n.ten : "Chưa biết bản đã nạp trước đó." }));
    n.lenh.forEach((l) => tkLenhHang(f, l));
    if (n.ghi_chu) f.append(qMk("div", { class: "small", text: n.ghi_chu }));
    return f;
}

let qSig = "";
function qRender() {
    const g = qEl("quet-nhom");
    if (!g || !qTT) return;
    qNut();
    const dang = qDangQuet();
    qKhoaUi(qCheDo());
    // nút "Lệnh nạp & Xác nhận SCAN" chỉ có nghĩa khi đã có bản xác nhận còn hiệu lực
    const nl = qEl("quet-lo-c2");
    if (nl) nl.hidden = !(qTT.da_xac_nhan && !dang);
    // chỉ dựng lại khi nội dung đổi: dựng lại mỗi 2 s sẽ xoá chữ người dùng đang gõ trong ô
    const t = qTT, sig = JSON.stringify([dang, t.fw_quet_tren_xe, t.ket_qua && t.ket_qua.csv, t.khoi_dong_lai,
        dang ? [t.tien_do, t.xe && t.xe.scan_ev && [t.xe.scan_ev.state, t.xe.scan_ev.vong, t.xe.scan_ev.diem, t.xe.scan_ev.huong_deg]] : 0,
        t.ket_qua && t.ket_qua.n_dong]);
    if (sig === qSig) return;
    const banner = t.fw_quet_tren_xe && !dang;
    g.hidden = !(dang || banner || t.ket_qua);
    const th = qEl("quet-than");
    th.replaceChildren();
    try {
        if (dang) th.append(qDangChayDom());
        else {
            if (banner) {
                th.append(qMk("p", { class: "err", text: "Firmware QUÉT đang trên xe – nạp lại bản sa bàn trước khi chạy lộ trình." }));
                th.append(qNapLaiDom(t.nap_lai));
            }
            if (t.ket_qua) th.append(qKetQuaDom(false));
        }
        qSig = sig;
    } catch (e) {
        qSig = "";                                   // KHÔNG nuốt lỗi dựng giao diện
        const m = "Lỗi giao diện SCAN: " + (e && e.message ? e.message : e);
        qBao(m);
        th.append(qMk("p", { class: "err", text: m }));
    }
}

qEl("ctl-scan").addEventListener("click", () => qBam());
(function () { const r = qEl("quet-thoat"); if (r) r.addEventListener("click", () => qThoatQuet()); })();
(function () {
    const d = qEl("quet-lo-nhom"), c2 = qEl("quet-lo-c2");
    if (d) d.addEventListener("toggle", () => { if (d.open) qLoMo(false); else qLoDongLai(); });
    if (c2) c2.addEventListener("click", () => qC2VeSau());
})();
setInterval(qLay, 2000);
qLay();
