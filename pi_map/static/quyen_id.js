"use strict";
// ===== QUYỀN ĐIỀU KHIỂN, phần nạp SỚM NHẤT (trong <head>): mã của tab + nhịp sống + báo đóng trang (2.7.0) =====
// Nạp trước mọi file khác để sau F5 nhịp sống có lại ngay, không đợi bản đồ vẽ xong. Giao diện nằm ở quyen.js.
//   cid   = mã của TAB (sessionStorage): F5 giữ nguyên, tab khác có mã khác. Đây là thứ chứng minh quyền.
//   trang = mã của lần tải trang này (máy chủ phân biệt trang cũ / trang mới của cùng một tab).
//   ten   = tên máy tự đặt (localStorage); rỗng = máy chủ dùng IP.

const QUYEN_NHIP_MS = 1000;
let quyenNho = true;             // sessionStorage dùng được? (không thì không tự tải lại trang, tránh lặp)

function quyenDoc(k) { try { return sessionStorage.getItem(k) || ""; } catch (e) { quyenNho = false; return ""; } }
function quyenGhi(k, v) {
    try { if (v) sessionStorage.setItem(k, v); else sessionStorage.removeItem(k); } catch (e) { quyenNho = false; }
}
function quyenMa() {
    const a = new Uint8Array(12);
    try { crypto.getRandomValues(a); } catch (e) { for (let i = 0; i < a.length; i++) a[i] = Math.random() * 256; }
    return "w" + Array.from(a, x => x.toString(16).padStart(2, "0")).join("");
}

let ctlCid = quyenDoc("agvmap.cid");
if (!ctlCid) { ctlCid = quyenMa(); quyenGhi("agvmap.cid", ctlCid); }
const quyenTrang = quyenMa().slice(0, 13);
let quyenGiu = quyenDoc("agvmap.giu") === "1";       // lúc rời trang (F5) tab này đang giữ quyền
let quyenNhipCuoi = 0;

function quyenTen() { try { return localStorage.getItem("agvmap.ten_may") || ""; } catch (e) { return ""; } }

async function quyenGoi(viec, than) {
    try {
        const r = await fetch("/api/quyen/" + viec, {
            method: "POST", headers: { "Content-Type": "application/json" },
            body: JSON.stringify(Object.assign({ cid: ctlCid, trang: quyenTrang }, than || {})) });
        return await r.json();
    } catch (e) { return { ok: false, ma_loi: "MANG", info: "mất kết nối máy chủ" }; }
}

// Nhịp sống: chỉ khi đang giữ quyền. Gọi từ hẹn giờ VÀ từ khung live (tab nền: trình duyệt bóp hẹn giờ).
function quyenNhip() {
    if (!quyenGiu || Date.now() - quyenNhipCuoi < QUYEN_NHIP_MS * 0.9) return;
    quyenNhipCuoi = Date.now();
    try {
        Promise.resolve(fetch("/api/ctl/heartbeat", {
            method: "POST", headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ cid: ctlCid, trang: quyenTrang }) })).catch(() => {});
    } catch (e) {}
}
quyenNhip();
setInterval(quyenNhip, QUYEN_NHIP_MS);

// Mọi yêu cầu ghi dưới /api/ mang mã của tab, để máy chủ kiểm quyền ở một chỗ.
(function () {
    const goc = window.fetch;
    if (typeof goc !== "function") return;
    window.fetch = function (url, opt) {
        if (typeof url === "string" && url.indexOf("/api/") === 0 && opt && opt.method && opt.method !== "GET")
            opt = Object.assign({}, opt, { headers: Object.assign({}, opt.headers, { "X-Agv-Cid": ctlCid }) });
        return goc.call(window, url, opt);
    };
})();

// Đóng trang / F5: báo máy chủ; nối lại trong 3 s thì giữ quyền.
window.addEventListener("pagehide", () => {
    const than = JSON.stringify({ cid: ctlCid, trang: quyenTrang });
    try { navigator.sendBeacon("/api/quyen/roi", new Blob([than], { type: "application/json" })); } catch (e) {}
});
window.addEventListener("pageshow", e => { if (e && e.persisted) location.reload(); });   // bấm Lùi: trang cũ đã báo đóng

// "Nhân đôi tab" chép cả sessionStorage: tab mới hỏi, tab đang dùng mã đó trả lời -> tab mới lấy mã khác.
(function () {
    if (typeof BroadcastChannel !== "function") return;
    const kenh = new BroadcastChannel("agvmap.cid");
    kenh.onmessage = ev => {
        const d = ev.data || {};
        if (d.cid !== ctlCid || d.trang === quyenTrang) return;
        if (d.hoi) kenh.postMessage({ cid: ctlCid, trang: quyenTrang, toi: d.trang });
        else if (d.toi === quyenTrang) {
            quyenGiu = false;
            quyenGhi("agvmap.giu", "");
            quyenGhi("agvmap.lan", "");
            quyenGhi("agvmap.cid", quyenMa());
            if (quyenNho) quyenTaiLai();
        }
    };
    kenh.postMessage({ hoi: true, cid: ctlCid, trang: quyenTrang });
})();

// Tự tải lại trang: bỏ qua câu hỏi "Còn thay đổi chưa lưu" (bản nháp đã cất trong trình duyệt).
let quyenDangTai = false;
window.addEventListener("beforeunload", e => {
    if (quyenDangTai && e && e.stopImmediatePropagation) e.stopImmediatePropagation();
});
function quyenTaiLai() { quyenDangTai = true; location.reload(); }
