"use strict";
// ===== Nút "Xoay tại chỗ" (THỬ NGHIỆM, 29/12/2026) =====
// Không phụ thuộc mốc, không lưu góc vào lộ trình. Máy chủ tính vị trí (xoay_tay.py): live.ctl.xoay_tay =
// {cach_mm, vat_mm, min_mm, tay, ly}. Lệnh chỉ đi khi bấm nút VÀ bấm "Quay" trong hộp hỏi; máy chủ và ESP tự kiểm lại.
const XT_SAT_MM = 350, XT_VONG = 360;

const xtInfo = () => (ctlInfo && ctlInfo.xoay_tay) || null;

// lý do nút mờ; "" = bấm được
function xtWhy() {
    const why = ctlDatWhy() || ctlXoayWhy(), d = xtInfo();
    if (why) return why;
    return d ? d.ly : "chờ trạng thái máy chủ";
}

// góc lớn nhất máy chủ cho (firmware chưa báo CAP,TURN_MAX: ±180)
const xtMax = () => (xtInfo() || {}).max_do || CTL_XOAY_MAX;

function xtGocWhy(text) {
    const why = ctlGocWhy(text, xtMax());
    return why && Math.abs(Number(text)) > CTL_XOAY_MAX && xtMax() === CTL_XOAY_MAX ? why + " (firmware cũ)" : why;
}

// "2 vòng", "khoảng 1 phút 5 giây"
const xtVong = goc => `${String(Math.round(Math.abs(goc) / 36) / 10).replace(".", ",")} vòng`;
function xtLau(goc) {
    const s = Math.round(Math.abs(goc) * Math.PI / 180 / (xtInfo().rad_s || 1.5) + 1);
    return "khoảng " + (s < 60 ? `${s} giây` : `${Math.floor(s / 60)} phút ${s % 60} giây`);
}

// ----- ô "Tốc độ quay": dòng chữ `wtay`, chỉ trong RAM của xe; số thật + trần do xe báo ($EVT,TAY_W)
let xwSua = false, xwTin = "";

function xwWhy() {
    return ctlDatWhy() || (!xtInfo() ? "chờ trạng thái máy chủ" : xtInfo().quay ? "" : "firmware cũ, cần bản 1.8.5-quay");
}

// vì sao tốc độ thật khác số đặt ("" = chạy đúng số đặt)
function xwKep(q) {
    if (q.that < q.dat - 0.5) return `trần xe ${ctlInfo.toc_do ? ctlInfo.toc_do.tran : "?"} mm/s`;
    return q.that > q.dat + 0.5 ? "bánh chậm nhất 40 mm/s" : "";
}

function xwRender() {
    const q = xtInfo() && xtInfo().quay, why = xwWhy(), o = $("ctl-xw-o");
    if (why) xwSua = false;
    for (const id of ["o", "dat", "md"]) $("ctl-xw-" + id).disabled = !!why;
    if (q) { o.min = String(q.min); o.max = String(q.tran); }
    ctlChu("ctl-xw", q ? String(q.dat) : "chưa rõ");
    if (!xwSua && document.activeElement !== o) o.value = q ? String(q.dat) : "";
    const kep = q ? xwKep(q) : "";
    ctlChu("ctl-xw-note", why ? "Khoá: " + why : (xwTin && kep ? xwTin + ". " : xwTin)
        + (kep ? `Chạy thật ${Math.round(q.that)}°/s: ${kep}` : xwTin ? "" : `${q.min}…${q.tran}, mặc định ${q.md}; tắt xe thì về mặc định`));
    $("ctl-xw-note").classList.toggle("canh-chu", !why && !!kep);
}

// so = null: về mặc định
async function xwGui(so) {
    if (xwWhy()) return xwRender();
    const q = xtInfo().quay;
    if (so !== null && (!Number.isInteger(so) || so < q.min || so > q.tran)) {
        xwTin = `Lỗi: nhập số nguyên ${q.min}…${q.tran}`;
        return xwRender();
    }
    xwTin = "đang gửi…";
    ctlDatGui = true;
    ctlRender();
    const j = await ctlPost("toc_do_quay", so === null ? { mac_dinh: true } : { do_s: so });
    ctlDatGui = false;
    const d = xtInfo();
    if (j.ok) {
        if (d && d.quay) { d.quay = Object.assign({}, d.quay, { dat: j.so, that: j.that }); d.rad_s = j.that * Math.PI / 180; }
        xwSua = false;
        $("ctl-xw-o").value = String(j.so);
    }
    xwTin = j.ok ? `Đã đặt ${j.so}°/s` : `Lỗi: ${j.info || CTL_MA[j.ma_loi] || j.ma_loi}`;
    $("ctl-msg").textContent = j.ok ? "" : "Tốc độ quay – " + xwTin;
    ctlRender();
}

function xtRender() {
    xwRender();
    const d = xtInfo(), o = $("ctl-xt-o"), goc = o.value, why = xtWhy() || xtGocWhy(goc);
    o.disabled = !!ctlDatWhy();
    o.min = String(-xtMax()); o.max = String(xtMax());
    $("ctl-xt-nut").disabled = !!why;
    let t = why ? "Khoá: " + why : `Cách biên ${d.cach_mm} mm, cần ≥ ${d.min_mm} mm`;
    if (!why && xtMax() === CTL_XOAY_MAX) t += `, tối đa ${CTL_XOAY_MAX}° (firmware cũ)`;
    const p = $("ctl-xt-ly");
    if (p.textContent !== t) p.textContent = p.title = t;
}

function xtHoi() {
    const text = $("ctl-xt-o").value;
    if (xtWhy() || xtGocWhy(text)) return xtRender();
    const goc = Number(text), d = xtInfo(), nhieu = Math.abs(goc) > XT_VONG;
    ctlPickSet(false);
    ctlAsk(`Xe quay tại chỗ ${ctlGoc(goc)} (${goc > 0 ? "ngược" : "cùng"} chiều kim đồng hồ) từ hướng đang đứng?\n`
        + `Cách biên gần nhất ${d.cach_mm} mm.`
        + (d.quay ? `\nTốc độ quay ${Math.round(d.quay.that)}°/s` + (xwKep(d.quay) ? ` (đặt ${d.quay.dat}, ${xwKep(d.quay)})` : "") : "")
        + (nhieu ? `\n${xtVong(goc)}, ước tính ${xtLau(goc)}.\nToF KHÔNG dừng xe khi đang quay` : "")
        + (d.cach_mm < XT_SAT_MM ? "\nSát biên: nhìn quanh xe" + (nhieu ? "" : ", ToF không dừng xe khi quay") : ""),
        "Quay", "duoi", () => xtGui(goc));
    ctlDraw();
}

async function xtGui(goc) {
    const why = xtWhy() || xtGocWhy(goc);        // trạng thái, vị trí có thể đã đổi trong lúc hỏi
    if (why) {
        $("ctl-msg").textContent = "Không quay: " + why;
        return;
    }
    ctlXoaySent = true;                          // chung với nút "Xoay" của mốc: không gửi hai lệnh
    ctlRender();
    const j = await ctlPost("xoay_tay", { goc });
    ctlXoaySent = false;
    if (j.lo_trinh) ctlRouteUpdate(j.lo_trinh);  // gồm cả trả lời TURN của ESP
    else ctlLog(`Xoay tại chỗ ${ctlGoc(goc)}`, j);
    ctlRender();
    ctlDraw();
}

$("ctl-xw-dat").addEventListener("click", () => xwGui(vttSo("ctl-xw-o")));
$("ctl-xw-md").addEventListener("click", () => xwGui(null));
$("ctl-xw-o").addEventListener("input", () => { xwSua = true; xwTin = ""; xwRender(); });
$("ctl-xt-nut").addEventListener("click", xtHoi);
$("ctl-xt-o").addEventListener("input", xtRender);
