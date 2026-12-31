"use strict";
// ===== 4 nút "nhấn giữ để lái tay" (THỬ NGHIỆM, 30/12/2026) =====
// Giữ: gửi nhịp mỗi 100 ms {lan, n, huong}; `lan` = mã của lần giữ (chỉ tăng), `n` = số thứ tự. Thả / mất tiêu điểm / đổi thẻ / ẩn tab: gửi
// "giu_tha" ngay. Máy chủ (giu_lai.py) và ESP đều bỏ nhịp của lần giữ đã thả; hết nhịp 300 ms là ESP tự ngắt động cơ.
const GIU_MS = 100, GIU_MAX_MS = 15000, GIU_BAY = 3, GIU_TEN = { F: "tới", B: "lùi", L: "xoay trái", R: "xoay phải" };
let giu = null;                                  // lần đang giữ {huong, lan, n, bay, t0, hen, ngon}
let giuLan = 0, giuT = 0, giuTin = "";           // mã gần nhất; lúc vừa thả; lý do lần giữ vừa rồi bị dừng

const giuInfo = () => (ctlInfo && ctlInfo.giu) || null;

// lý do 4 nút mờ; "" = bấm được
function giuWhy() {
    const g = giuInfo(), why = ctlXoayWhy();
    if (g && ctlSta && !g.fw) return "cần firmware 1.8.6-giu";
    if (!g) return why || "chờ trạng thái máy chủ";
    return Date.now() - giuT < 2000 && /xe đang RUN$/i.test(why) ? "" : why;      // xe còn đang giảm tốc của lần vừa thả: đổi hướng được ngay
}

function giuChu(g, why) {
    if (giu) return `Đang ${giu.huong === "F" || giu.huong === "B" ? "chạy " : ""}${GIU_TEN[giu.huong]}, thả là dừng.`;
    if (why) return "Khoá: " + why;
    if (g.can) return "Cản vừa chạm: chỉ đi ngược lại, chậm, tối đa 100 mm. Đang ép một cản thì không biết cản kia cùng bên có chạm không.";
    if (giuTin) return giuTin;
    return g.pose ? "Nhấn giữ để chạy, thả là dừng. Tối đa 15 giây mỗi lần."
        : "Chưa có vị trí: chỉ chạy chậm 60 mm/s, xoay 30°/s, xe KHÔNG biết biên ở đâu.";
}

function giuRender() {
    const why = giuWhy(), g = giuInfo();
    if (giu && (ctlMayWhy() || ctlLocked || !ctlSta)) giuTha("mất quyền hoặc web khoá");
    for (const h in GIU_TEN) {
        const b = $("giu-" + h);
        b.disabled = !giu && !!why;
        b.classList.toggle("dang", !!giu && giu.huong === h);
    }
    ctlChu("giu-chu", giuChu(g, why));
    $("giu-chu").classList.toggle("canh-chu", !giu && !why && (!g.pose || g.can || !!giuTin));
}

function giuGoi(viec, than) {
    return fetch("/api/ctl/" + viec, { method: "POST", keepalive: true, headers: { "Content-Type": "application/json" },
        body: JSON.stringify(Object.assign({ cid: ctlCid, ban_do: ctlBanDo() }, than)) }).then(r => r.json());
}

function giuNhip(g) {
    if (giu !== g) return;
    if (Date.now() - g.t0 >= GIU_MAX_MS) return giuTha("đủ 15 giây, thả ra rồi nhấn lại");
    if (!$("giu-F").offsetHeight) return giuTha("đổi thẻ");          // nút không còn trên màn hình
    if (g.bay >= GIU_BAY) return;                                      // mạng đang nghẽn: đừng dồn thêm, để xe tự dừng
    g.bay++;
    giuGoi("giu", { lan: g.lan, n: ++g.n, huong: g.huong }).then(j => {
        g.bay--;
        if (j.ok) return;
        if (j.cuoi) giuLan = Math.max(giuLan, j.cuoi);
        if (giu !== g) return;
        giuTin = "Dừng: " + (j.ma_loi === "CHUA_XN" ? "chưa xác nhận phòng" : j.info || j.ma_loi);
        giuTha("");
    }).catch(() => { g.bay--; });
}

function giuBat(huong, ngon) {
    if (giu || giuWhy()) return;
    if (giuInfo().hoi) return giuHoi();
    giuTin = "";
    ctlPickSet(false);
    giuLan = Math.max(giuLan + 1, Date.now());
    const g = giu = { huong, ngon, lan: giuLan, n: 0, bay: 0, t0: Date.now(), hen: 0 };
    g.hen = setInterval(() => giuNhip(g), GIU_MS);
    giuNhip(g);
    giuRender();
}

// `ly` = lý do hiện ra khi không phải do người dùng thả nút
function giuTha(ly) {
    const g = giu;
    if (!g) return;
    giu = null;
    giuT = Date.now();
    clearInterval(g.hen);
    if (ly) giuTin = "Dừng: " + ly;
    const gui = lan => giuGoi("giu_tha", { lan: g.lan }).catch(() => { if (lan < 3) setTimeout(() => gui(lan + 1), 50); });
    gui(1);
    giuRender();
}

function giuHoi() {
    ctlAsk("Lái tay bằng 4 nút: nhấn giữ thì xe chạy, thả ra thì dừng.\n"
        + "Phía sau không có cảm biến, chỉ có cản.\n"
        + "Cản trước và cản sau cùng bên dùng chung một dây: đang ép một cản thì không biết cản kia có chạm không.\n"
        + "Đứng cạnh xe, tay sẵn công tắc pin.", "Đã hiểu", "duoi",
        () => ctlPost("giu_hoi", { xac_nhan: true }).then(j => {
            if (j.ok && giuInfo()) ctlInfo.giu.hoi = false;
            giuTin = j.ok ? "Đã xác nhận, nhấn giữ nút để chạy." : "Lỗi: " + (j.bao || j.info || j.ma_loi);
            giuRender();
        }));
}

for (const h in GIU_TEN) {
    const b = $("giu-" + h);
    b.addEventListener("pointerdown", ev => {
        if (ev.button) return;                    // chỉ ngón tay / chuột trái
        if (ev.preventDefault) ev.preventDefault();
        if (giu) return;                          // ngón thứ hai: bỏ
        try { b.setPointerCapture(ev.pointerId); } catch (e) {}          // kéo ra ngoài nút rồi thả vẫn nhận được
        giuBat(h, ev.pointerId);
    });
    for (const t of ["pointerup", "pointercancel", "lostpointercapture"])
        b.addEventListener(t, ev => { if (giu && ev.pointerId === giu.ngon) giuTha(""); });
}
// không chọn chữ, không menu chuột phải, không cuộn trang khi đang đặt tay trên cụm nút
for (const t of ["contextmenu", "selectstart", "dragstart", "touchstart", "touchmove"])
    $("giu-o").addEventListener(t, ev => { if (ev.cancelable !== false && ev.preventDefault) ev.preventDefault(); }, { passive: false });
window.addEventListener("blur", () => giuTha("trang mất tiêu điểm"));
window.addEventListener("pagehide", () => giuTha("rời trang"));
document.addEventListener("visibilitychange", () => { if (document.hidden) giuTha("trang bị ẩn"); });
