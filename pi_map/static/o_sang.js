"use strict";
// ===== Ô VỪA CHỌN trên bản đồ: tô sáng + nhãn toạ độ, dùng chung cho mọi chế độ chọn ô của thẻ Điều khiển (2.8.0) =====
// CHỈ là hình vẽ của trình duyệt này: không lưu, không gửi gì. Mỗi lúc một ô.
//   kieu: "pose" = POSE, "Từ map" · "moc" = MỐC · "goto" = Đi ngay, đang hỏi · "quet" = lộ trình dò tag
//   lay() đọc ô NGAY LÚC VẼ nên tự đi theo ô nhập: [i, j] · null = tạm không có ô (ô nhập trống) · false = ô không còn, tắt hẳn
let oSang = null;

function oSangDat(kieu, lay) {
    oSang = { kieu, lay };
    draw();
}

// kieu bỏ trống = tắt bất kể đang là chế độ nào
function oSangTat(kieu) {
    if (!oSang || (kieu && oSang.kieu !== kieu)) return;
    oSang = null;
    draw();
}

let oSangCuoi = null;            // ô sáng gần nhất của bản đồ này: chỗ đặt mẫu xem trước (lotrinh_ve.js)

function oSangO() {
    const o = oSang ? oSang.lay() : null;
    if (o === false) oSang = null;
    if (o) oSangCuoi = o;
    return o || null;
}

// lưới ô của Pi (gốc cố định). KHÔNG lấy mapData.grid: bản đồ mới tạo để trống trường đó
function oSangLuoi() {
    if (typeof ctlInfo !== "undefined" && ctlInfo && ctlInfo.o) return ctlInfo.o;
    return typeof QS_GOC !== "undefined" ? { x0_mm: QS_GOC.x, y0_mm: QS_GOC.y, cell_mm: QS_GOC.o } : null;
}

function oSangHop(o) {           // ô [i, j] -> {o, x, y, w, h} px màn hình, hoặc null
    const l = oSangLuoi();
    if (!o || !l) return null;
    const [x, y] = mmToCanvas(l.x0_mm + o[0] * l.cell_mm, l.y0_mm + (o[1] + 1) * l.cell_mm);
    const [x1, y1] = mmToCanvas(l.x0_mm + (o[0] + 1) * l.cell_mm, l.y0_mm + o[1] * l.cell_mm);
    return { o, x, y, w: x1 - x, h: y1 - y };
}

// Lớp "Ô đang chọn" (LT.chon, lotrinh_ve.js giữ màu + thứ tự). Khung hai nét (nền trang ở ngoài, màu khung ở trong)
// để nổi trên mọi màu ô, kể cả màu người dùng tự chọn.
function oSangVe(k) {
    if (!k) return;
    const l = LT.chon;
    ctx.save();
    ctx.setLineDash([]);
    ctx.globalAlpha = l.alpha;
    ctx.fillStyle = ltMau("chon", "nen");
    ctx.fillRect(k.x, k.y, k.w, k.h);
    ctx.globalAlpha = 1;
    ctx.strokeStyle = TH.bg; ctx.lineWidth = l.day + 3;
    ctx.strokeRect(k.x, k.y, k.w, k.h);
    ctx.strokeStyle = ltMau("chon", "khung"); ctx.lineWidth = l.day;
    ctx.strokeRect(k.x, k.y, k.w, k.h);
    ctx.restore();
}

function drawOSang() {
    const k = oSangHop(oSangO());
    if (LT.chon.hien) oSangVe(k);
}

// nhãn "(i, j)" ngay trên ô; sát mép trên thì xuống dưới ô, không ra ngoài hai bên
function oSangNhan(k, rong) {
    const cao = 20, x = Math.max(2, Math.min(view.w - rong - 2, k.x + k.w / 2 - rong / 2));
    return { x, y: k.y - cao - 5 >= 2 ? k.y - cao - 5 : k.y + k.h + 5, w: rong, h: cao };
}

function oSangVeNhan(k) {
    if (!k || !LT.chon.nhan || k.x + k.w < 0 || k.x > view.w || k.y + k.h < 0 || k.y > view.h) return;
    const chu = `(${k.o[0]}, ${k.o[1]})`, mau = ltMau("chon", "khung");
    ctx.save();
    ctx.font = "bold 13px system-ui, sans-serif";
    const n = oSangNhan(k, Math.ceil(chu.length * 8 + 8));
    ctx.fillStyle = mau;
    ctx.fillRect(n.x, n.y, n.w, n.h);
    ctx.fillStyle = themeTextOn(mau);
    ctx.textAlign = "center"; ctx.textBaseline = "middle";
    ctx.fillText(chu, n.x + n.w / 2, n.y + n.h / 2);
    ctx.restore();
}

function drawOSangNhan() {       // vẽ TRÊN CÙNG, bất kể thứ tự lớp
    if (typeof LT !== "undefined" && LT.chon.hien) oSangVeNhan(oSangHop(oSangO()));
}
