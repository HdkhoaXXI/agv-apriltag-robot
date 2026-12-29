"use strict";
// ===== "Ra khỏi biên" (THỬ NGHIỆM, 26/12/2026) =====
// Máy chủ tính (thoat_bien.py), trang chỉ vẽ: live.ctl.thoat = {cho, di, dung_mm, nhat, dam, tot, x_mm, y_mm, pose_s, khoa, loi?};
// null = xe không ở vùng sát biên -> ẩn hẳn. Lệnh chỉ đi khi bấm nút VÀ xác nhận trong hộp hỏi; ESP tự kiểm lại hướng.
const TB_R_MM = 300;                 // bán kính quạt = quãng tối đa của lệnh

const tbInfo = () => (ctlInfo && ctlInfo.thoat) || null;
const tbDo = a => `${a > 0 ? "+" : ""}${Math.round(a)}°`;

// lý do nút mờ; "" = bấm được
function tbWhy() {
    const t = tbInfo();
    if (!t) return "Khoá: xe không ở vùng sát biên";
    if (t.cho === "ROOM") return "Đẩy tay: xe ngoài khung phòng";
    if (t.loi) return "Khoá: " + t.loi;
    if (t.di === "VAT") return "Khoá: có vật cản phía trước" + (t.tot ? ` · xoay tay mũi xe về ${tbDo(t.tot[0])}` : "");
    if (t.cho === "NARROW" || (t.cho === "OK" && !t.tot)) return "Đẩy tay: không có hướng tự ra";
    if (t.khoa) return "Khoá: " + t.khoa;
    if (typeof qCheDo === "function" && qCheDo()) return "Khoá: đang ở chế độ quét";
    if (ctlXemKhac()) return "Khoá: đang xem map khác";
    if (ctlLocked) return "Khoá: bấm Mở khoá";
    if (ctlRunning() && !ctlPaused) return "Khoá: lộ trình đang chạy";
    if (t.di !== "OK") return `Xoay tay mũi xe về ${tbDo(t.tot[0])}`;
    return "";
}

function tbTuoi(s) {
    if (s === null || s === undefined) return "chưa có POSE nào";
    return "POSE cuối " + (s < 90 ? `${s} giây` : s < 5400 ? `${Math.round(s / 60)} phút` : `${Math.round(s / 3600)} giờ`) + " trước";
}

function tbRender() {
    const t = tbInfo();
    $("ctl-thoat").hidden = !t || !!ctlMayWhy();
    if (!t) return;
    const why = tbWhy();
    $("ctl-thoat-nut").disabled = !!why;
    const chu = why || `Đi thẳng khoảng ${t.dung_mm} mm · ${tbTuoi(t.pose_s)}`;
    $("ctl-thoat-ly").textContent = chu;
    $("ctl-thoat-ly").title = chu;
}

// hàm "Đúng, cho chạy" của hộp hỏi; cũng là dấu nhận biết hộp đang mở là hộp này
function tbGui() { return ctlSend("Ra khỏi biên", "thoat", { xac_nhan: true }); }
const tbDangHoi = () => ctlAskYes === tbGui;

function tbHoi() {
    if (tbWhy()) return tbRender();
    const t = tbInfo();
    const lt = ctlRunning() ? " Lộ trình đang tạm dừng sẽ bị huỷ." : "";
    ctlAsk("Nhìn xe thật: vị trí và hướng trên bản đồ có đúng không? "
        + `Xe sẽ tiến thẳng khoảng ${t.dung_mm} mm (${tbTuoi(t.pose_s)}).${lt}`,
        "Đúng, cho chạy", mmToCanvas(0, t.y_mm)[1] > view.h / 2 ? "tren" : "duoi", tbGui);
    ctlDraw();                       // hình đang ẩn thì hiện trong lúc hỏi
}

// ---------------- hình trên bản đồ. Kiểu: menu "Nón xe" (NON, live.js). Ẩn hình KHÔNG đổi nút, lý do khoá, hộp hỏi.
const TB_MAU = { nhat: [[-90, 90]], dam: [[-45, 45]], tot: [0, 200] };      // hình mẫu lúc chỉnh kiểu
const drawThoatCo = () => { const t = tbInfo(); return !!t && t.cho === "OK" && !ctlMayWhy(); };

function tbCung(t, a, b, k, alpha) {
    const n = Math.max(2, Math.ceil((b - a) / 5));
    ctx.beginPath();
    if (b - a < 360) ctx.moveTo(...mmToCanvas(t.x_mm, t.y_mm));
    for (let m = 0; m <= n; m++) {
        const g = (a + (b - a) * m / n) * Math.PI / 180;
        ctx.lineTo(...mmToCanvas(t.x_mm + TB_R_MM * Math.cos(g), t.y_mm + TB_R_MM * Math.sin(g)));
    }
    ctx.closePath();
    ctx.globalAlpha = alpha;
    ctx.fillStyle = nonVien(k);
    ctx.fill();
    if (NON[k].net === "khong") return;
    ctx.globalAlpha = 1;
    ctx.setLineDash(layerDash(NON[k].net, 1.5));
    ctx.strokeStyle = nonVien(k);
    ctx.lineWidth = 1.5;
    ctx.stroke();
}

function tbTia(t, do_, mm) {                 // -> [gốc, ngọn, hướng] trên canvas
    const g = do_ * Math.PI / 180, p = mmToCanvas(t.x_mm, t.y_mm);
    const q = mmToCanvas(t.x_mm + mm * Math.cos(g), t.y_mm + mm * Math.sin(g));
    return [p, q, Math.atan2(q[1] - p[1], q[0] - p[0])];
}

// `ds` = các hình cần vẽ (khoá của NON). Mỗi mẫu 1°, vẽ rộng thêm nửa độ mỗi mép; đủ vòng thì không nới.
// `ro`: đang hỏi xác nhận, độ đậm không thấp hơn mặc định để chắc chắn thấy được.
function tbVe(t, ds, ro) {
    ctx.save();
    for (const k of ["nhat", "dam"]) if (ds.indexOf(k) >= 0)
        for (const [a, b] of t[k]) {
            const e = b - a >= 360 ? 0 : .5;
            tbCung(t, a - e, b + e, k, ro ? Math.max(nonAlpha(k), nonAlphaMd(k)) : nonAlpha(k));
        }
    if (ds.indexOf("mui") >= 0 && t.tot) {
        const [p, q, h] = tbTia(t, t.tot[0], TB_R_MM * 1.15), dai = Math.max(8, Math.hypot(q[0] - p[0], q[1] - p[1]) * .15);
        ctx.globalAlpha = 1;
        ctx.strokeStyle = nonVien("mui");
        ctx.lineWidth = 3;
        ctx.setLineDash(layerDash(NON.mui.net, 3));
        ctx.beginPath(); ctx.moveTo(p[0], p[1]); ctx.lineTo(q[0], q[1]); ctx.stroke();
        ctx.setLineDash([]);
        ctx.beginPath();
        for (const e of [-.5, .5]) { ctx.moveTo(q[0], q[1]); ctx.lineTo(q[0] - dai * Math.cos(h + e), q[1] - dai * Math.sin(h + e)); }
        ctx.stroke();
    }
    ctx.restore();
}

// Đường xe SẼ đi: theo MŨI XE (lệnh không theo mũi tên), dài đúng quãng dự kiến; vạch mảnh màu chữ, gạch ngang ở chỗ dừng
function tbVeDi(t) {
    if (t.di !== "OK" || !ctlPose) return;
    const [p, q, h] = tbTia(t, ctlPose.th_mrad * .18 / Math.PI, t.dung_mm), g = 6;
    ctx.save();
    ctx.setLineDash([]);
    ctx.globalAlpha = 1;
    ctx.strokeStyle = TH.fg;
    ctx.lineWidth = 1.5;
    ctx.beginPath();
    ctx.moveTo(p[0], p[1]); ctx.lineTo(q[0], q[1]);
    ctx.moveTo(q[0] - g * Math.sin(h), q[1] + g * Math.cos(h)); ctx.lineTo(q[0] + g * Math.sin(h), q[1] - g * Math.cos(h));
    ctx.stroke();
    ctx.restore();
}

function drawThoat() {
    if (!drawThoatCo()) return;
    const t = tbInfo(), hoi = tbDangHoi();
    const ds = ["nhat", "dam", "mui"].filter(k => (showCone && NON[k].hien) || (hoi && k !== "nhat"));
    if (ds.length) tbVe(t, ds, hoi);
    if (showCone || hoi) tbVeDi(t);
}

$("ctl-thoat-nut").addEventListener("click", tbHoi);
