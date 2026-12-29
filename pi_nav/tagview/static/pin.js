// Cảnh báo pin dùng chung AGV Map + AGV Live (một bản; pi_map nạp qua /static_chung).
"use strict";
// ===== CÂU CHỮ – SỬA Ở ĐÂY, cả hai trang và mọi chỗ hiện đều theo =====
// {pin} = tên pin (1S / 3S), {so} = số đo. Mỗi pin tự lấy câu theo mức của nó.
const PIN_CHU = {
    thuong: "{pin} = {so} mV",              // bình thường
    yeu:    "{pin} yếu ({so} mV)",          // yếu
    can:    "PIN {pin} CẠN ({so} mV)",      // nguy kịch
    mat:    "{pin} = –",                    // mất ESP / không có số đo
    giua:   " · ",                          // giữa hai pin
};
// ===== hết phần câu chữ =====

// Mức pin lấy từ cờ err_hex trong $STA (safety.h), chính là mức đang điều khiển còi và đã có vùng trễ. KHÔNG so số ở đây.
const PIN_DS = [
    { ten: "1S", so: "mv", yeu: 1 << 4, can: 1 << 5 },              // ERR_BATT_LOW / ERR_BATT_CRIT
    { ten: "3S", so: "mv3s", yeu: 1 << 12, can: 1 << 13 },          // ERR_BAT3S_LOW / ERR_BAT3S_CRIT
];
const PIN_KHUNG_S = 1, PIN_SO_S = 5;        // khung ESP cũ hơn 1 s = mất ESP; $PWR (1 Hz) / $STA (5 Hz) cũ hơn 5 s = không có số
let pinLuc = 0;                             // lúc nhận số liệu gần nhất của máy chủ (ms)

// d = ảnh chụp /api/live (frame_age_s, sta, batt) hoặc null -> [{ten, muc, chu}] theo thứ tự PIN_DS
function pinDoc(d) {
    const moi = (t, han) => t !== null && t !== undefined && t <= han;
    const sta = (d && d.sta) || {}, batt = (d && d.batt) || {};
    const co = parseInt(sta.err_hex, 16);
    const nghe = !!d && moi(d.frame_age_s, PIN_KHUNG_S) && moi(sta.age_s, PIN_SO_S) && !isNaN(co);
    return PIN_DS.map((p) => {
        const so = nghe && moi(batt.age_s, PIN_SO_S) && batt[p.so] ? String(batt[p.so]) : "";
        const muc = !nghe ? "mat" : co & p.can ? "can" : co & p.yeu ? "yeu" : so ? "thuong" : "mat";
        return { ten: p.ten, muc: muc, chu: PIN_CHU[muc].replace("{pin}", p.ten).replace("{so}", so || "–") };
    });
}

// Vẽ vào mọi phần tử .pin-hang và dải đỏ #pin-dai của trang.
function pinVe(d) {
    if (d) pinLuc = Date.now();
    const ds = pinDoc(d);
    for (const o of document.querySelectorAll(".pin-hang")) {
        if (o.children.length !== ds.length) {
            o.textContent = "";
            ds.forEach((p, i) => {
                if (i) o.append(PIN_CHU.giua);
                o.append(document.createElement("span"));
            });
        }
        ds.forEach((p, i) => {
            const s = o.children[i];
            if (s.textContent !== p.chu) s.textContent = p.chu;
            if (s.className !== "pin-" + p.muc) s.className = "pin-" + p.muc;
        });
    }
    const dai = document.getElementById("pin-dai");
    if (!dai) return;
    const can = ds.filter((p) => p.muc === "can").map((p) => p.chu).join(PIN_CHU.giua);
    if (dai.textContent !== can) dai.textContent = can;
    dai.hidden = !can;
    document.body.classList.toggle("pin-nguy", !!can);
}

// Máy chủ thôi gửi (tắt, đứt mạng): không để số cũ nằm lại như còn mới.
if (typeof setInterval === "function")
    setInterval(() => { if (pinLuc && Date.now() - pinLuc > 1000 * PIN_SO_S) { pinLuc = 0; pinVe(null); } }, 1000);
