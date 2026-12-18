"use strict";
// ===== Bảng nhập số cho TƯỜNG và DIỆN TÍCH CHẠY (khối "Thiết kế", chỉ khi đang chỉnh sửa). Nạp SAU map.js.
// Mọi sửa đi vào CÙNG bản nháp `tkNhap`, cùng bộ kiểm (tkTuCat / tkKhungLoi), cùng lịch sử Ctrl+Z với kéo chuột.

const TKB_MM_TOI_DA = 100000;                      // = tuong_phong._mm
let tkbTab = "tuong";                              // "tuong" | "khung"
let tkbChon = null;                                // {loai, kieu: "dinh"|"canh", k} đang tô sáng
let tkbLoi = null;                                 // {loai, kieu, k, chu, mau, dau}: dòng nhắc tại MỘT hàng
let tkbHang = [], tkbKhoaHang = "";                // hàng đang dựng: {kieu, k, tr, o: [ô], nhac, nhacTr}

function tkbLaMa(n) {
    let ra = "";
    for (const [so, chu] of [[50, "L"], [40, "XL"], [10, "X"], [9, "IX"], [5, "V"], [4, "IV"], [1, "I"]])
        while (n >= so) { ra += chu; n -= so; }
    return ra;
}
const tkbTenDinh = k => tkbLaMa(k + 1);
const tkbTenCanh = (k, n) => tkbLaMa(k + 1) + "–" + tkbLaMa((k + 1) % n + 1);

// ----- hình học -----
const tkbDt2 = pts => tkCanh(pts).reduce((s, [a, b]) => s + a[0] * b[1] - a[1] * b[0], 0);
const tkbDai = (a, b) => Math.hypot(b[0] - a[0], b[1] - a[1]);
// góc trong tại đỉnh k (độ, 0..360)
function tkbGoc(pts, k) {
    const n = pts.length, p = pts[k], t = pts[(k + n - 1) % n], s = pts[(k + 1) % n];
    const aT = Math.atan2(t[1] - p[1], t[0] - p[0]), aS = Math.atan2(s[1] - p[1], s[0] - p[0]);
    const d = (tkbDt2(pts) >= 0 ? aT - aS : aS - aT) * 180 / Math.PI;
    return ((d % 360) + 360) % 360;
}

// ----- kiểm tra: chỉ từ chối lỗi MỚI (hình đang đỏ do kéo chuột vẫn sửa được dần bằng số) -----
function tkbDsLoi(tuong, khung) {
    if (tkTuCat(tuong)) return ["Cạnh tường tự cắt nhau."];
    return tkKhungLoi(khung, tuong).map(l => l.text);
}
function tkbLoiMoi(tuong, khung) {
    const goc = s => s.replace(/-?\d+/g, "#");
    const cu = tkbDsLoi(tkNhap.tuong, tkNhap.khung).map(goc);
    return tkbDsLoi(tuong, khung).find(s => !cu.includes(goc(s))) || "";
}

const tkbDau = () => JSON.stringify([tkNhap.tuong, tkNhap.khung]);

// làm tròn về lưới 250 tính từ (-1510; -1000); giữ nguyên hai mép mặc định của firmware (1355; 1200)
function tkbTron(v, truc) {
    const lo = truc ? KHUNG_FW.y_min_mm : KHUNG_FW.x_min_mm;
    if (v === (truc ? KHUNG_FW.y_max_mm : KHUNG_FW.x_max_mm)) return v;
    return lo + Math.round((v - lo) / TK_O_MM) * TK_O_MM;
}

// Tính hình MỚI từ một ô vừa gõ. -> {tuong, khung, nhac} hoặc {loi}
// cot: "x" | "y" | "goc" (đỉnh); "dai" (cạnh tường); "doi" (cạnh diện tích chạy)
function tkbThu(loai, cot, k, chu) {
    const v = typeof chu === "number" ? chu : String(chu).trim() === "" ? NaN : Number(chu);
    if (!isFinite(v)) return { loi: "Phải gõ một số." };
    if (cot !== "goc" && !Number.isInteger(v)) return { loi: "Phải là số nguyên (mm)." };
    const tuong = tkNhap.tuong.map(p => p.slice()), khung = tkNhap.khung.map(p => p.slice());
    const pts = loai === "tuong" ? tuong : khung, n = pts.length, sau = (k + 1) % n;
    let nhac = "";
    if (loai === "tuong") {
        if (cot === "x" || cot === "y") pts[k][cot === "y" ? 1 : 0] = v;
        else if (cot === "dai") {                     // dời đỉnh CUỐI dọc hướng cạnh
            const a = pts[k], b = pts[sau], d = tkbDai(a, b);
            if (v <= 0) return { loi: "Độ dài phải lớn hơn 0." };
            if (!d) return { loi: "Cạnh dài 0: sửa toạ độ đỉnh trước." };
            pts[sau] = [Math.round(a[0] + (b[0] - a[0]) * v / d), Math.round(a[1] + (b[1] - a[1]) * v / d)];
        } else {                                      // góc trong: xoay cạnh đi ra, giữ độ dài
            if (!(v > 0 && v < 360)) return { loi: "Góc phải trong khoảng 0–360°." };
            const p = pts[k], t = pts[(k + n - 1) % n], dai = tkbDai(p, pts[sau]), huong = Math.sign(tkbDt2(pts));
            const a = Math.atan2(t[1] - p[1], t[0] - p[0]) - (huong >= 0 ? 1 : -1) * v * Math.PI / 180;
            pts[sau] = [Math.round(p[0] + dai * Math.cos(a)), Math.round(p[1] + dai * Math.sin(a))];
            if (Math.sign(tkbDt2(pts)) !== huong) return { loi: "Góc đó làm tường lật chiều." };
        }
        if (pts.some(p => Math.abs(p[0]) > TKB_MM_TOI_DA || Math.abs(p[1]) > TKB_MM_TOI_DA))
            return { loi: "Toạ độ quá lớn." };
    } else {
        let ban = khung;
        if (cot === "x" || cot === "y") {
            const truc = cot === "y" ? 1 : 0;
            if (v === pts[k][truc]) return { tuong, khung, nhac };
            const t = tkbTron(v, truc);
            if (t !== v) nhac = "Đã làm tròn về " + t;
            tkKeoKGoc(ban, k, truc ? ban[k][0] : t, truc ? t : ban[k][1]);
        } else {                                      // dời cả cạnh song song
            const d = Math.round(v / TK_O_MM) * TK_O_MM;
            if (d !== v) nhac = "Đã làm tròn về " + d;
            if (!d) return { tuong, khung, nhac };
            const truc = ban[k][0] === ban[sau][0] ? 0 : 1;
            ban[k][truc] += d;
            ban[sau][truc] += d;
        }
        const moi = tkKhungThu(ban);
        if (!moi) return { loi: "Diện tích chạy không còn là đa giác vuông (tự cắt hoặc mất cạnh)." };
        return { tuong, khung: moi, nhac };
    }
    return { tuong, khung, nhac };
}

// Áp dụng một ô. -> true nếu nhận; sai thì KHÔNG đổi gì, dòng đỏ ở đúng hàng.
function tkbApDung(loai, cot, k, chu) {
    if (!tkNhap || tkDangGhi) return false;
    const kieu = cot === "dai" || cot === "doi" ? "canh" : "dinh";
    tkbChon = { loai, kieu, k };
    const r = tkbThu(loai, cot, k, chu);
    const loi = r.loi || tkbLoiMoi(r.tuong, r.khung);
    if (loi) {
        tkbLoi = { loai, kieu, k, chu: loi, mau: "err", dau: tkbDau() };
        tkbVe();
        draw();
        return false;
    }
    const doi = !tkBang(r.tuong, tkNhap.tuong) || !tkBang(r.khung, tkNhap.khung);
    if (doi) {
        tkGhiLs();
        tkNhap.tuong = r.tuong;
        tkNhap.khung = r.khung;
        tkChonDinh(-1);
    }
    tkbLoi = r.nhac ? { loai, kieu, k, chu: r.nhac, mau: "canh", dau: tkbDau() } : null;
    if (doi) tkTinh(); else tkbVe();                   // tkTinh: tự lưu nháp + vẽ lại bảng
    draw();
    return true;
}

// ----- bảng -----
function tkbEl(tag, chu, lop) {
    const e = document.createElement(tag);
    if (chu) e.textContent = chu;
    if (lop) e.className = lop;
    return e;
}

function tkbO(loai, cot, k, ten) {
    const i = tkbEl("input");
    i.type = "number";
    i.step = cot === "goc" ? "0.1" : "1";
    i.dataset.dai = cot === "goc" ? "359.9" : "-10000";
    i.setAttribute("aria-label", ten);
    i.addEventListener("change", () => {
        if (i.value === i.dataset.cu || (cot === "doi" && i.value === "")) return;
        const chu = i.value;
        i.value = i.dataset.cu;                        // ô trở về số thật; nhận thì tkbVe điền số mới
        tkbApDung(loai, cot, k, chu);
    });
    i.addEventListener("keydown", e => {              // Ctrl+Z trong ô CHƯA gõ dở = hoàn tác bản nháp
        const z = e.ctrlKey && (e.key === "z" || e.key === "Z"), y = e.ctrlKey && (e.key === "y" || e.key === "Y");
        if ((!z && !y) || i.value !== i.dataset.cu) return;
        e.preventDefault();
        if (z) tkHoanTac(); else tkLamLai();
    });
    return i;
}

function tkbHangMoi(loai, kieu, k, ten, oDs) {
    const tr = tkbEl("tr"), nhacTr = tkbEl("tr", "", "tkb-nhac"), nhac = tkbEl("td");
    tr.appendChild(tkbEl("th", ten));
    for (const o of oDs) {
        const td = tkbEl("td");
        td.appendChild(o);
        tr.appendChild(td);
    }
    nhac.colSpan = oDs.length + 1;
    nhacTr.appendChild(nhac);
    nhacTr.hidden = true;
    const chon = () => {
        if (tkbChon && tkbChon.loai === loai && tkbChon.kieu === kieu && tkbChon.k === k) return;
        tkbChon = { loai, kieu, k };
        tkbToSang();
        draw();
    };
    tr.addEventListener("click", chon);
    tr.addEventListener("focusin", chon);
    return { kieu, k, tr, o: oDs, nhac, nhacTr };
}

function tkbDung(loai, n) {
    const hop = document.getElementById("tkb-hop");
    hop.innerHTML = "";
    tkbHang = [];
    const tuong = loai === "tuong";
    for (const [kieu, cot] of [["dinh", ["Đỉnh", "x mm", "y mm", "Góc °"]],
                               ["canh", tuong ? ["Cạnh", "Dài mm"] : ["Cạnh", "Dài mm", "Dời ± mm"]]]) {
        const bang = tkbEl("table", "", "tkb"), dau = tkbEl("tr");
        for (const c of cot) dau.appendChild(tkbEl("th", c));
        bang.appendChild(dau);
        for (let k = 0; k < n; k++) {
            const ten = kieu === "dinh" ? tkbTenDinh(k) : tkbTenCanh(k, n);
            let o;
            if (kieu === "dinh")
                o = [tkbO(loai, "x", k, "x đỉnh " + ten), tkbO(loai, "y", k, "y đỉnh " + ten),
                     tuong ? tkbO(loai, "goc", k, "góc đỉnh " + ten) : tkbEl("span")];
            else
                o = tuong ? [tkbO(loai, "dai", k, "độ dài cạnh " + ten)]
                          : [tkbEl("span"), tkbO(loai, "doi", k, "dời cạnh " + ten)];
            const h = tkbHangMoi(loai, kieu, k, ten, o);
            tkbHang.push(h);
            bang.appendChild(h.tr);
            bang.appendChild(h.nhacTr);
        }
        hop.appendChild(bang);
    }
}

// điền số, giữ nguyên ô đang gõ dở
function tkbDien(o, v) {
    const s = String(v), dangGo = document.activeElement === o && o.value !== o.dataset.cu;
    o.dataset.cu = s;
    if (!dangGo) o.value = s;
}

function tkbToSang() {
    for (const h of tkbHang) {
        const sang = !!(tkbChon && tkbChon.loai === tkbTab && tkbChon.kieu === h.kieu && tkbChon.k === h.k);
        h.tr.classList.toggle("sang", sang);
    }
}

function tkbVe() {
    const khoi = document.getElementById("tk-bang");
    if (!khoi) return;                                 // trang cũ (chưa restart agv-map)
    khoi.hidden = !tkNhap;
    if (!tkNhap) { tkbChon = null; tkbLoi = null; tkbKhoaHang = ""; return; }
    for (const [id, loai] of [["tkb-tab-tuong", "tuong"], ["tkb-tab-khung", "khung"]])
        document.getElementById(id).setAttribute("aria-pressed", tkbTab === loai ? "true" : "false");
    document.getElementById("tkb-lui").disabled = tkDangGhi || !tkLs.length;
    document.getElementById("tkb-toi").disabled = tkDangGhi || !tkLsSau.length;
    const pts = tkbTab === "tuong" ? tkNhap.tuong : tkNhap.khung, n = pts.length;
    if (tkbKhoaHang !== tkbTab + n) { tkbDung(tkbTab, n); tkbKhoaHang = tkbTab + n; }
    if (tkbLoi && tkbLoi.dau !== tkbDau()) tkbLoi = null;      // hình đã đổi: dòng nhắc hết đúng
    for (const h of tkbHang) {
        const a = pts[h.k], b = pts[(h.k + 1) % n];
        if (h.kieu === "dinh") {
            tkbDien(h.o[0], a[0]);
            tkbDien(h.o[1], a[1]);
            if (tkbTab === "tuong") tkbDien(h.o[2], tkbGoc(pts, h.k).toFixed(1));
            else h.o[2].textContent = Math.round(tkbGoc(pts, h.k)) + "°";
        } else if (tkbTab === "tuong") {
            tkbDien(h.o[0], Math.round(tkbDai(a, b)));
        } else {
            h.o[0].textContent = String(Math.round(tkbDai(a, b)));
            h.o[1].title = a[0] === b[0] ? "Dời cạnh theo x (+ sang hướng x tăng)" : "Dời cạnh theo y (+ sang hướng y tăng)";
            tkbDien(h.o[1], "");
        }
        const l = tkbLoi && tkbLoi.loai === tkbTab && tkbLoi.kieu === h.kieu && tkbLoi.k === h.k ? tkbLoi : null;
        h.nhac.textContent = l ? l.chu : "";
        h.nhac.className = l ? l.mau : "";
        h.nhacTr.hidden = !l;
    }
    tkbToSang();
}

function tkbDoiTab(loai) {
    tkbTab = loai;
    tkbVe();
    draw();
}

// bấm đỉnh / cạnh trên bản đồ (`h` của tkTim; null = chỗ trống) -> mở đúng tab, cuộn tới hàng
function tkbTuVe(h) {
    if (!h) { tkbChon = null; tkbToSang(); return; }
    const loai = h.loai.charAt(0) === "k" ? "khung" : "tuong";
    tkbChon = { loai, kieu: h.loai.endsWith("goc") ? "dinh" : "canh", k: h.k };
    tkbTab = loai;
    tkbVe();
    const hang = tkbHang.find(x => x.kieu === tkbChon.kieu && x.k === h.k);
    if (hang && hang.tr.scrollIntoView) hang.tr.scrollIntoView({ block: "nearest", inline: "nearest" });
}

// ô đang gõ dở: chốt TRƯỚC khi một phép kéo trên bản đồ chụp ảnh bản nháp
function tkbChot() {
    const o = document.activeElement;
    if (o && o.tagName === "INPUT" && o.dataset && o.dataset.cu !== undefined && o.blur) o.blur();
}

// ----- vẽ trên bản đồ: số La Mã (tường: ngoài đa giác; diện tích chạy: trong) + tô sáng -----
function tkbNhanCho(pts, k, raNgoai) {
    const n = pts.length, p = pts[k], [px, py] = mmToCanvas(p[0], p[1]);
    let dx = 0, dy = 0;
    for (const q of [pts[(k + n - 1) % n], pts[(k + 1) % n]]) {
        const d = tkbDai(p, q) || 1;
        dx += (q[0] - p[0]) / d;
        dy += (q[1] - p[1]) / d;
    }
    let l = Math.hypot(dx, dy);
    if (l < 1e-6) {                                    // đỉnh thẳng: lấy pháp tuyến vào trong
        const q = pts[(k + 1) % n], s = tkbDt2(pts) >= 0 ? 1 : -1;
        dx = -(q[1] - p[1]) * s;
        dy = (q[0] - p[0]) * s;
        l = Math.hypot(dx, dy) || 1;
    } else if (tkbGoc(pts, k) > 180) l = -l;           // đỉnh lõm: phân giác chỉ ra ngoài
    const h = raNgoai ? -1 : 1;
    return [px + h * 16 * dx / l, py - h * 16 * dy / l];       // trục y màn hình ngược
}

function tkbVeNhan() {
    if (!tkNhap) return;
    ctx.save();
    ctx.setLineDash([]);
    ctx.font = "bold 12px system-ui, sans-serif";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    for (const [pts, ngoai, mau] of [[tkNhap.tuong, true, TH.fg], [tkNhap.khung, false, TH.pick]]) {
        for (let k = 0; k < pts.length; k++) {
            const [x, y] = tkbNhanCho(pts, k, ngoai), chu = tkbTenDinh(k);
            ctx.lineWidth = 3;
            ctx.strokeStyle = TH.bg;
            if (ctx.strokeText) ctx.strokeText(chu, x, y);
            ctx.fillStyle = mau;
            ctx.fillText(chu, x, y);
        }
    }
    if (tkbChon) {
        const pts = tkbChon.loai === "tuong" ? tkNhap.tuong : tkNhap.khung, k = tkbChon.k;
        if (k < pts.length) {
            ctx.strokeStyle = tkbChon.loai === "tuong" ? TH.fg : TH.pick;
            ctx.lineWidth = 6;
            ctx.beginPath();
            const [x0, y0] = mmToCanvas(pts[k][0], pts[k][1]);
            if (tkbChon.kieu === "dinh") ctx.arc(x0, y0, 10, 0, 2 * Math.PI);
            else {
                const b = pts[(k + 1) % pts.length], [x1, y1] = mmToCanvas(b[0], b[1]);
                ctx.moveTo(x0, y0);
                ctx.lineTo(x1, y1);
            }
            ctx.stroke();
        }
    }
    ctx.restore();
}

if (document.getElementById("tk-bang")) {
    document.getElementById("tkb-tab-tuong").addEventListener("click", () => tkbDoiTab("tuong"));
    document.getElementById("tkb-tab-khung").addEventListener("click", () => tkbDoiTab("khung"));
    document.getElementById("tkb-lui").addEventListener("click", () => tkHoanTac());
    document.getElementById("tkb-toi").addEventListener("click", () => tkLamLai());
}
