"use strict";
// ===== Ngăn kéo, bên phải hoặc bên trái (phong cách web hiệu chuẩn) =====
// Nhớ trạng thái mở / thẻ đang mở + nút "Theo xe" bằng localStorage (BỌC try/catch: chế độ riêng tư,
// site data bị chặn hay xem trong khung nhúng đều có thể làm localStorage ném lỗi).

const UI_KEY = "agvmap.ui.";

function uiRemember(k, v) {
    try { localStorage.setItem(UI_KEY + k, v); } catch (e) {}
}
function uiRecall(k, mac_dinh) {
    try { const v = localStorage.getItem(UI_KEY + k); return v === null ? mac_dinh : v; }
    catch (e) { return mac_dinh; }
}

const $ = (id) => document.getElementById(id);
const esc = (s) => String(s === null || s === undefined ? "" : s)
    .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");

// ---------------------------------------------------------------- giao diện Sáng / Tối
// Nút trên thanh trên chỉ có HAI trạng thái: Sáng <-> Tối (bỏ "Theo máy" 2026-12-09). Lựa chọn luôn
// được NHỚ bằng localStorage (bọc try/catch); ai đang lưu "auto" (hoặc chưa chọn gì) thì lần mở
// trang sau quy về đúng theme máy đang dùng lúc đó rồi lưu lại thành "light" / "dark".
// Mọi màu – kể cả màu canvas – là token CSS, nên chỉ cần đặt `data-theme` trên <html> rồi gọi
// readTheme() để map.js/live.js vẽ lại bằng màu mới.
const THEME_ICON = { light: "i-sun", dark: "i-moon" };

function heThongToi() {
    try { return !!(window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches); }
    catch (e) { return false; }
}

// Theme đang lưu, đã quy về "light" / "dark" (ghi lại nếu phải quy đổi). Giữ thêm trong biến để
// localStorage ném lỗi (chế độ riêng tư) thì nút vẫn đổi qua lại đúng trong phiên xem.
let themeNay = "";

function themeDangLuu() {
    if (themeNay) return themeNay;
    const nho = uiRecall("theme", "");
    themeNay = themePick(nho, heThongToi());
    if (nho !== themeNay) uiRemember("theme", themeNay);
    return themeNay;
}

function apTheme(t) {
    const dung = themeNay = (t === "light" ? "light" : "dark");
    document.documentElement.setAttribute("data-theme", dung);
    const b = $("btn-theme");
    if (b) {
        iconSet(b, THEME_ICON[dung]);
        b.title = "Giao diện: " + (dung === "light" ? "Sáng" : "Tối") + " – bấm để đổi";
        if (b.setAttribute) b.setAttribute("aria-label", b.title);
    }
    if (typeof readTheme === "function") readTheme();
    return dung;
}

function doiTheme() {
    const moi = themeDangLuu() === "light" ? "dark" : "light";
    uiRemember("theme", moi);
    apTheme(moi);
}

// ---------------------------------------------------------------- ngăn kéo
const drawer = $("drawer");
let uiPanel = "";

function setPanel(name, nho) {
    uiPanel = name || "";
    // rời thẻ Vẽ (thẻ khác / đóng khung): tắt công cụ, bỏ hình đang vẽ dở (1.6.1)
    if (uiPanel !== "draw" && typeof currentTool === "string" && currentTool) setTool("");
    // sang thẻ khác: thôi tô sáng ô vừa chọn. Chỉ đóng ngăn (điện thoại phải đóng mới thấy bản đồ) thì giữ
    if (uiPanel && uiPanel !== "ctl" && typeof oSangTat === "function") oSangTat();
    if (uiPanel && uiPanel !== "ctl" && typeof vttDong === "function") vttDong();     // đang đặt pose: huỷ
    drawer.classList.toggle("open", !!uiPanel);
    drawer.querySelectorAll(".panel").forEach(el => { el.hidden = el.dataset.panel !== uiPanel; });
    drawer.querySelectorAll(".rail-btn").forEach(b => {
        const on = b.dataset.panel === uiPanel;
        b.classList.toggle("active", on);
        if (b.setAttribute) b.setAttribute("aria-pressed", on ? "true" : "false");
    });
    if (nho !== false) { uiRemember("panel", uiPanel); uiRemember("open", uiPanel ? "1" : "0"); }
    if (typeof resize === "function") resize();          // ngăn kéo đổi bề rộng khung nhìn
    if (uiPanel === "show") uiLayerList();
    if (uiPanel === "show" && typeof ltHien === "function") ltHien();
    if (uiPanel !== "show" && typeof ltThuTat === "function") ltThuTat();     // rời thẻ Hiển thị: bỏ mẫu xem trước
    if (typeof tagPanel === "function") tagPanel(uiPanel === "tag");
    if (typeof xeVePanel === "function") xeVePanel(uiPanel === "show");   // rời thẻ Hiển thị: thôi vẽ hình xe
    if (uiPanel !== "map" && typeof tkBoNhap === "function") tkBoNhap();   // đổi thẻ: bỏ nháp tường
    if (uiPanel !== "ctl" && typeof giuTha === "function") giuTha("đổi thẻ");
    if (typeof ghimDo === "function") ghimDo();      // cụm ghim của thẻ Điều khiển hiện / ẩn
    if (typeof draw === "function") draw();      // xe ảo + đoạn "xe → mốc đầu" phụ thuộc thẻ đang mở
}

drawer.querySelectorAll(".rail-btn").forEach(b =>
    b.addEventListener("click", () => setPanel(uiPanel === b.dataset.panel ? "" : b.dataset.panel)));

// Ngăn ở bên nào: CHỈ đổi chỗ (class trên <body>, style.css lật), KHÔNG qua setPanel nên thẻ đang mở, nháp tường, công cụ vẽ,
// pose đang đặt giữ nguyên. Tâm và mức zoom của khung nhìn tính theo tâm canvas nên đo lại là đủ.
let nganTrai = uiRecall("ben", "phai") === "trai";
function nganBen(trai) {
    nganTrai = trai;
    document.body.classList.toggle("ngan-trai", trai);
    const b = $("btn-drawer");
    b.title = trai ? "Chuyển menu sang phải" : "Chuyển menu sang trái";
    b.setAttribute("aria-label", b.title);
    if (typeof resize === "function") resize();
}
$("btn-drawer").addEventListener("click", () => { nganBen(!nganTrai); uiRemember("ben", nganTrai ? "trai" : "phai"); });
document.addEventListener("keydown", e => {
    if (typeof tagBan === "function" && tagBan()) return;          // đang ghi bảng tag: bỏ qua phím
    if (e.key === "Escape" && typeof tagEsc === "function" && tagEsc()) return;   // huỷ chọn tag / xác nhận
    // Esc: ưu tiên TẮT công cụ vẽ (trả chuột về mặc định), sau đó mới đóng ngăn kéo
    if (e.key === "Escape" && typeof xeVeEsc === "function" && xeVeEsc()) return;  // thôi vẽ hình xe
    if (e.key === "Escape" && typeof vttMo !== "undefined" && vttMo) { vttDong(); return; }     // huỷ đặt pose
    if (e.key === "Escape") {
        if (typeof currentTool === "string" && currentTool) { setTool(""); return; }
        if (uiPanel) setPanel("");
        return;
    }
    if (e.key === "d" && !e.ctrlKey && !e.altKey && !/^(INPUT|SELECT|TEXTAREA)$/.test(document.activeElement.tagName))
        setPanel(uiPanel ? "" : (uiRecall("panel", "map") || "map"));
});
// ngăn kéo dùng transition bề rộng -> canvas phải đo lại sau khi chạy xong
drawer.addEventListener("transitionend", e => { if (e.propertyName === "width") resize(); });

// ---------------------------------------------------------------- LỚP BẢN ĐỒ (thẻ Hiển thị)
// Danh sách KÉO-THẢ: trên cùng = vẽ sau cùng (đè lớp dưới). Mỗi lớp có ô bật/tắt và (nếu là lớp
// diện tích) màu nền / màu khung / kiểu nét / độ dày / độ trong suốt.
// Lớp "Diện tích chạy" CHỈ để hiển thị: pi_map không gửi gì cho ESP, không đổi giới hạn firmware –
// sửa lệch thì hiện cảnh báo mờ "khác giới hạn firmware".
let FW_BOUNDS = null;              // giới hạn firmware (/api/firmware)
let layerKeo = -1;                 // chỉ số lớp đang kéo

// ----- component danh sách lớp, DÙNG CHUNG cho "Lớp bản đồ" và "Lớp lộ trình" -----
// nút bánh răng: mở / đóng menu thuộc tính của lớp (mặc định đóng)
function uiBanhRang(btn) { btn.onclick = () => btn.closest("li").classList.toggle("mo"); }

// kéo-thả đổi thứ tự: doi(chỉ số lớp đang kéo, chỉ số chỗ thả)
function uiKeoTha(lis, chiSo, doi) {
    lis.forEach(li => {
        li.addEventListener("dragstart", e => {
            layerKeo = chiSo(li);
            li.classList.add("keo");
            if (e.dataTransfer) e.dataTransfer.effectAllowed = "move";
        });
        li.addEventListener("dragend", () => { li.classList.remove("keo"); layerKeo = -1; });
        li.addEventListener("dragover", e => {
            if (e.preventDefault) e.preventDefault();
            li.classList.add("tren");
        });
        li.addEventListener("dragleave", () => li.classList.remove("tren"));
        li.addEventListener("drop", e => {
            if (e.preventDefault) e.preventDefault();
            li.classList.remove("tren");
            const tu = layerKeo, den = chiSo(li);
            layerKeo = -1;
            if (tu >= 0 && den >= 0 && tu !== den) doi(tu, den);
        });
    });
}

function uiLayerNap() {
    let nho = null;
    try { nho = JSON.parse(uiRecall("layers-" + mapFile, "null")); } catch (e) {}
    if (nho) mapData.layers = layerApply(mapData.layers || [], nho);
    draw();
}

// ô màu / nét / dày / α của lớp bản đồ thứ i
function uiLayerKieu(ly, i) {
    const k = ly.kieu;
    if (!k) return "";
    const mau = (f, ten, title, v) => `<label title="${title}">${ten}<input type="color" data-i="${i}" data-f="${f}"
              value="${esc(themeHex(v))}"></label>`;
    let dau = ly.id === LAYER_BIEN
        ? mau("khung", "biên tạm", "Nét biên y tạm (màu ô bị chặn: lớp Diện tích chạy)", k.khung || TH.boundTemp)
        : mau("nen", "nền", "Màu nền", layerNen(ly)) + mau("khung", "khung", "Màu khung", layerKhung(ly));
    if (ly.id === LAYER_CHAY) {
        dau += mau("chan", "ô chặn", "Màu mọi ô bị chặn: viền khung và ô do chướng ngại", k.chan || TH.obst)
            + `<label title="Độ trong suốt của ô bị chặn (%)">α chặn<input type="number" min="0" max="100" step="5"
              data-i="${i}" data-f="chan_alpha" value="${Math.round((typeof k.chan_alpha === "number" ? k.chan_alpha : 0.25) * 100)}"></label>`;
    }
    return `<div class="lay-kieu">${dau}
            <label title="Kiểu nét khung">nét<select data-i="${i}" data-f="net">${
              LAYER_NET.map(n => `<option value="${n}"${n === k.net ? " selected" : ""}>${
                LAYER_NET_TEN[n]}</option>`).join("")}</select></label>
            <label title="Độ dày khung (px)">dày<input type="number" min="1" max="20"
              data-i="${i}" data-f="day" value="${k.day}"></label>
            <label title="Độ trong suốt (%)">α<input type="number" min="0" max="100" step="5"
              data-i="${i}" data-f="alpha" value="${Math.round((k.alpha === undefined ? 1 : k.alpha) * 100)}"></label>
          </div>`;
}

// một thuộc tính của lớp bản đồ thứ i đổi
function uiLayerDat(i, f, v) {
    const ly = (mapData.layers || [])[i];
    if (!ly) return;
    if (f === "hien") ly.hien = !!v;
    else if (f === "net") ly.kieu.net = v;
    else if (f === "day") ly.kieu.day = Math.max(1, Math.min(20, parseInt(v, 10) || 2));
    else if (f === "chan_alpha") ly.kieu.chan_alpha = Math.max(0, Math.min(100, parseFloat(v) || 0)) / 100;
    else if (f === "alpha") {
        ly.kieu.alpha = Math.max(0, Math.min(100, parseFloat(v) || 0)) / 100;
        // màu theo giao diện đã mang alpha riêng: muốn α có tác dụng thì chốt màu đang thấy làm màu lớp
        if (!ly.kieu.nen && ly.id !== LAYER_BIEN) ly.kieu.nen = themeHex(layerNen(ly));
    } else ly.kieu[f] = v;
    uiLayerSave();
}

function uiLayerDoi(tu, den) {
    mapData.layers = layerMove(mapData.layers, tu, den);
    uiLayerList();
    uiLayerSave();
}

function uiLayerSave() {
    draw();
    if (mapData && mapData.readonly) uiRemember("layers-" + mapFile, JSON.stringify(layerNho(mapData.layers)));
    if (typeof saveCurrentMap === "function") saveCurrentMap();
    uiLayerWarn();
}

function uiLayerWarn() {
    const box = $("layer-warn");
    if (!box) return;
    const sai = typeof layerKhacFirmware === "function" && FW_BOUNDS
        ? layerKhacFirmware(mapData, FW_BOUNDS) : [];
    if (!sai.length) { box.className = "hidden"; box.innerHTML = ""; return; }
    box.className = "";
    box.innerHTML = "Lớp \u201cDiện tích chạy\u201d <b>khác giới hạn firmware</b> – chỉ ảnh hưởng hình vẽ "
        + "trên trang, KHÔNG đổi giới hạn thật trong firmware.<br>" + sai.map(esc).join("<br>");
}

function uiLayerList() {
    const ul = $("layer-list");
    if (!ul || !mapData) return;
    const ls = mapData.layers || [];
    ul.innerHTML = ls.map((ly, i) => `<li draggable="true" class="gon" data-i="${i}">
          <div class="lay-hd">
            <span class="tay" title="Kéo để đổi thứ tự" aria-hidden="true"><svg class="ic ic-sm" aria-hidden="true"><use href="#i-grip"></use></svg></span>
            <label class="lay-ten"><input type="checkbox" data-i="${i}" data-f="hien"${
              ly.hien === false ? "" : " checked"}> ${esc(ly.ten)}</label>
            ${ly.kieu ? `<button type="button" class="ic-btn" data-i="${i}" data-f="mo"
              title="Thuộc tính của lớp" aria-label="Thuộc tính của lớp ${esc(ly.ten)}"
              ><svg class="ic ic-sm" aria-hidden="true"><use href="#i-gear"></use></svg></button>` : ""}
          </div>${uiLayerKieu(ly, i)}</li>`).join("");

    ul.querySelectorAll("input, select, button").forEach(el => {
        const i = parseInt(el.dataset.i, 10), f = el.dataset.f;
        if (f === "mo") { uiBanhRang(el); return; }
        const ev = el.tagName === "SELECT" || el.type === "checkbox" ? "change" : "input";
        el.addEventListener(ev, () => uiLayerDat(i, f, el.type === "checkbox" ? el.checked : el.value));
    });
    uiKeoTha(ul.querySelectorAll("li"), li => parseInt(li.dataset.i, 10), uiLayerDoi);
    uiLayerWarn();
}

fetch("/api/firmware").then(r => r.json()).then(d => {
    FW_BOUNDS = d && d.bounds ? d.bounds : null;
    uiLayerWarn();
}).catch(() => {});

// Thẻ V4L2 đã BỎ ở 2.5.3 (chỉnh camera chỉ ở AGV Live 8083 → Cấu hình): trang không nạp
// `v4l2panel.js` nữa. API `/api/v4l2/*` của pi_map vẫn còn – xem ghi chú trong templates/index.html.

// ---------------------------------------------------------------- nhớ số giây vệt + ô bật / tắt lớp
// Biến của map.js / live.js / ctl.js; chạy ở DOMContentLoaded nên mọi file đã nạp xong. Lớp bản đồ
// (kéo-thả) đã lưu theo tệp bản đồ, không nhớ ở đây. KHÔNG nhớ ô nào của thẻ Điều khiển.
const UI_LOP = {
    "show-grid": v => { showGrid = v; }, "show-tags": v => { showTags = v; },
    "show-vehicle": v => { showVehicle = v; }, "show-cone": v => { showCone = v; },
    "show-predict": v => { showPredict = v; }, "show-path": v => { showPath = v; },
    "show-fix": v => { showFix = v; }, "show-scan-r": v => { showScanR = v; },
    "show-loc-zone": v => { showLocZone = v; }
};

function uiNhoLop() {
    for (const id in UI_LOP) {
        const el = $(id), nho = uiRecall(id, null);
        if (nho === "0" || nho === "1") { el.checked = nho === "1"; UI_LOP[id](el.checked); }
        el.addEventListener("change", e => uiRemember(id, e.target.checked ? "1" : "0"));
    }
    const vet = $("trail-s"), s = parseFloat(uiRecall("trail-s", ""));
    if (s >= 0 && s <= 300) {
        vet.value = String(s);
        trailS = s;
        if (liveSrc) openSse();
    }
    vet.addEventListener("change", () => uiRemember("trail-s", String(trailS)));   // sau khi live.js đã kẹp
    // cỡ chữ nhãn ô tự động: cũng là một ô của thẻ Hiển thị, nhớ bằng localStorage (shapes.js).
    // Phải gọi Ở ĐÂY, không trong init() của map.js: init() chạy TRƯỚC khi ui.js nạp nên chưa có uiRecall.
    if (typeof obChuMdGan === "function") obChuMdGan();
    if (typeof draw === "function" && mapData) draw();
}
document.addEventListener("DOMContentLoaded", uiNhoLop);

// ---------------------------------------------------------------- khôi phục trạng thái đã nhớ
$("btn-theme").addEventListener("click", doiTheme);
apTheme(themeDangLuu());
nganBen(nganTrai);
setPanel(uiRecall("open", "1") === "1" ? uiRecall("panel", "map") : "", false);
if (uiRecall("follow", "0") === "1" && typeof setFollow === "function") setFollow(true);
