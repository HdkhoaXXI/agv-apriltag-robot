"use strict";
// ===== Hình người dùng vẽ: màu / khoá / thanh công cụ nhỏ cạnh hình =====
// Mỗi hình tự lưu màu nền, màu viền, độ trong suốt, độ dày (mm) và cờ khoá:
//   {type, points, width_mm, fill, stroke, alpha, locked, closed, so, an}   (so = số trong tên o1, o2…; an = ẩn)
// Thiếu trường nào (bản đồ cũ) thì vẽ bằng TOKEN của theme – xem shapeFill()/shapeStroke().

var SHAPE_ALPHA = 0.30;        // độ trong suốt mặc định của màu nền
var SHAPE_WIDTH_MM = 50;       // độ dày nét mặc định (mm THẬT trên sàn)

// ---------------------------------------------------------------- cỡ chữ nhãn ô tự động (mm bản đồ)
// Nhãn "Cản T 17:01" của ô vật cản tự động trước đây vẽ bằng `11px` CỨNG nên chữ nhỏ khi phóng to và
// đè đúng lên chỉ số ô (cả hai vẽ ở TÂM ô). Nay cỡ tính bằng mm BẢN ĐỒ -> phóng theo zoom như mọi
// hình khác, và nhãn dời LÊN TRÊN mép hình (map.js) nên không đè số ô nữa.
var OB_CHU_MD_MM = 60;         // mặc định (đổi trong thẻ Hiển thị, trình duyệt nhớ)
var OB_CHU_MIN_MM = 20;
var OB_CHU_MAX_MM = 400;
var OB_CHU_KHOA_NHO = "ob-chu-mm";

function obChuKep(v) {         // -> số trong [MIN, MAX], không đọc được thì null
    var n = parseFloat(v);
    if (!isFinite(n)) return null;
    return Math.max(OB_CHU_MIN_MM, Math.min(OB_CHU_MAX_MM, n));
}

// Cỡ chữ của MỘT hình: trường riêng của hình nếu có, không thì giá trị mặc định đang đặt.
// Bản đồ cũ (và ô tự động do máy chủ vừa tạo) KHÔNG có `chu_mm` -> dùng mặc định; vì vậy `shapeNorm`
// cố ý KHÔNG điền trường này.
function shapeChuMm(s) {
    var v = obChuKep(s && s.chu_mm);
    return v === null ? OB_CHU_MD_MM : v;
}

function shapeNorm(s) {        // bản đồ cũ -> thêm trường mới, KHÔNG ghi đĩa (chỉ trong RAM)
    if (s.width_mm === undefined || s.width_mm === null) s.width_mm = SHAPE_WIDTH_MM;
    if (s.alpha === undefined || s.alpha === null) s.alpha = SHAPE_ALPHA;
    if (s.locked === undefined) s.locked = false;
    if (s.closed === undefined) s.closed = s.type !== "line";
    return s;
}

function shapeStroke(s) {          // hình nằm ngoài diện tích chạy: viền đỏ (không tự xoá)
    return typeof hinhNgoaiKhung === "function" && !s.thu && hinhNgoaiKhung(s) ? TH.bad : s.stroke || (s.tu_dong ? shapeMauTuDong() : TH.shape);
}
function shapeFill(s) { return s.fill || (s.tu_dong ? shapeMauTuDong() : TH.shapeFill); }
// Ô tự động: màu + α theo lớp "Ô vật cản tự động" (LT.vat, lotrinh_ve.js). Màu / α đặt riêng cho hình thì hình thắng.
function shapeMauTuDong() { return typeof LT !== "undefined" && LT.vat.mau || TH.warn; }
function shapeAlpha(s) { return s.tu_dong && s.alpha === SHAPE_ALPHA && typeof LT !== "undefined" ? LT.vat.alpha : s.alpha; }
function obNhanTuDong(s) { return s.tu_dong + " " + (s.gio || ""); }
function shapeHasFill(s) { return s.type === "rect" || (s.type === "poly" && s.closed); }

// ---------------------------------------------------------------- thanh công cụ nhỏ cạnh hình
function shapeBarEl(id) { return document.getElementById(id); }

function shapeBarHide() {
    var b = shapeBarEl("shape-bar");
    if (b) b.className = "hidden gon";          // "gon" = ô nhập / nút cỡ nhỏ (style.css)
}

function shapeBarShow(idx) {
    var bar = shapeBarEl("shape-bar");
    if (!bar) return;
    if (idx < 0 || idx >= shapes.length) { shapeBarHide(); return; }
    var s = shapeNorm(shapes[idx]);
    bar.className = "gon";
    // đặt cạnh hình: góc trên–phải của hộp bao, kẹp trong vùng canvas
    var xs = s.points.map(function (p) { return p[0]; }), ys = s.points.map(function (p) { return p[1]; });
    var p = mmToCanvas(Math.max.apply(null, xs), Math.max.apply(null, ys));
    bar.style.left = Math.max(4, Math.min(view.w - 300, p[0] + 10)) + "px";
    bar.style.top = Math.max(4, Math.min(view.h - 46, p[1] - 6)) + "px";

    var nut = shapeBarEl("sb-lock");
    iconSet(nut, s.locked ? "i-unlock" : "i-lock");
    nut.title = s.locked ? "Mở khoá hình" : "Khoá hình (không kéo, không xoá được)";
    if (nut.setAttribute) {
        nut.setAttribute("aria-label", nut.title);
        nut.setAttribute("aria-pressed", s.locked ? "true" : "false");
    }
    shapeBarEl("sb-del").disabled = s.locked;
    shapeBarEl("sb-fill").value = themeHex(shapeFill(s));
    shapeBarEl("sb-stroke").value = themeHex(shapeStroke(s));
    shapeBarEl("sb-alpha").value = Math.round(s.alpha * 100);
    shapeBarEl("sb-width").value = s.width_mm;
    shapeBarEl("sb-chu").value = shapeChuMm(s);
    shapeBarEl("sb-fill").disabled = s.locked || !shapeHasFill(s);
    shapeBarEl("sb-stroke").disabled = s.locked;
    shapeBarEl("sb-alpha").disabled = s.locked || !shapeHasFill(s);
    shapeBarEl("sb-width").disabled = s.locked;
    // chỉ ô tự động có nhãn để phóng; hình người dùng vẽ không vẽ chữ nào
    shapeBarEl("sb-chu").disabled = s.locked || !s.tu_dong;
}

function shapeBarBind() {
    var bar = shapeBarEl("shape-bar");
    if (!bar) return;
    var sua = function (fn) {
        return function (e) {
            if (selectedIdx < 0 || selectedIdx >= shapes.length) return;
            var s = shapeNorm(shapes[selectedIdx]);
            if (s.locked && e.currentTarget.id !== "sb-lock") return;   // khoá: chỉ cho mở khoá
            fn(s, e.currentTarget.value);
            shapeBarShow(selectedIdx);
            draw();
            saveCurrentMap();
        };
    };
    shapeBarEl("sb-lock").addEventListener("click", sua(function (s) { s.locked = !s.locked; }));
    shapeBarEl("sb-del").addEventListener("click", function () {
        if (selectedIdx < 0) return;
        if (shapeNorm(shapes[selectedIdx]).locked) return;              // hình đã khoá: không xoá
        undoStack.push(JSON.parse(JSON.stringify(shapes)));
        shapes.splice(selectedIdx, 1);
        selectedIdx = -1;
        shapeBarHide();
        draw();
        saveCurrentMap();
    });
    shapeBarEl("sb-fill").addEventListener("input", sua(function (s, v) { s.fill = v; }));
    shapeBarEl("sb-stroke").addEventListener("input", sua(function (s, v) { s.stroke = v; }));
    shapeBarEl("sb-alpha").addEventListener("input", sua(function (s, v) {
        s.alpha = Math.max(0, Math.min(100, parseFloat(v) || 0)) / 100;
    }));
    shapeBarEl("sb-width").addEventListener("input", sua(function (s, v) {
        s.width_mm = Math.max(1, Math.min(500, parseInt(v, 10) || SHAPE_WIDTH_MM));
    }));
    shapeBarEl("sb-chu").addEventListener("input", sua(function (s, v) {
        var n = obChuKep(v);
        s.chu_mm = n === null ? OB_CHU_MD_MM : n;
    }));
}

// ---------------------------------------------------------------- cỡ chữ mặc định (thẻ Hiển thị)
// Giá trị mặc định do TRÌNH DUYỆT nhớ (localStorage), không nằm trong bản đồ: ô tự động do máy chủ tạo
// không có `chu_mm`, nên mỗi máy vẽ theo cỡ mình chọn cho tới khi người dùng đặt cỡ riêng cho hình đó.
function obChuMdGan() {
    var o = shapeBarEl("ob-chu-md");
    if (!o) return;
    var v = obChuKep(uiRecall(OB_CHU_KHOA_NHO, OB_CHU_MD_MM));
    OB_CHU_MD_MM = v === null ? OB_CHU_MD_MM : v;
    o.value = OB_CHU_MD_MM;
    o.addEventListener("input", function () {
        var n = obChuKep(o.value);
        if (n === null) return;                 // đang gõ dở: chưa đổi gì
        OB_CHU_MD_MM = n;
        uiRemember(OB_CHU_KHOA_NHO, String(n));
        if (selectedIdx >= 0 && selectedIdx < shapes.length) shapeBarShow(selectedIdx);
        draw();
    });
    o.addEventListener("change", function () { o.value = OB_CHU_MD_MM; });   // kẹp lại số ngoài khoảng
}

// ---------------------------------------------------------------- Chướng ngại: lưu trên Pi + danh sách
// Một tệp cho mỗi bản đồ (/api/obstacles/<file>). Từ 1.6.0 web né các hình này (cả hình ẩn).
var OB_LOAI = { line: "đoạn thẳng", rect: "hình vuông", poly: "đa giác" };
var obVer = 0, obSig = "[]", obDirty = false, obSaving = false, obListSig = "";

function obName(s) { return "o" + s.so; }

// tên giữ nguyên khi ẩn / xoá hình khác; hình mới lấy số lớn nhất + 1
function obAssign() {
    var max = 0;
    shapes.forEach(function (s) { if (s.so > max) max = s.so; });
    shapes.forEach(function (s) { if (!s.so) s.so = ++max; });
}

function obMsg(t) { var e = shapeBarEl("ob-msg"); if (e) e.textContent = t; }

// thay toàn bộ hình bằng bản của máy chủ (lúc mở bản đồ / máy khác vừa sửa)
function obAdopt(j) {
    obVer = j.ver || 0;
    if (j.co_file) shapes = j.hinh.map(shapeNorm);
    obAssign();
    obSig = JSON.stringify(shapes);
    undoStack = [];
    selectedIdx = -1;
    shapeBarHide();
}

async function obLoad(name) {
    obDirty = false;
    var j = null;
    try { j = await (await fetch("/api/obstacles/" + encodeURIComponent(name), { cache: "no-store" })).json(); } catch (e) {}
    if (name !== mapFile) return;
    if (j && j.hinh) obAdopt(j);
    else { obVer = 0; obAssign(); obSig = JSON.stringify(shapes); obMsg("Không đọc được chướng ngại đã lưu."); }
    obRender();
    draw();
}

// bản CHƯA lên được Pi: cất trong trình duyệt theo tên tệp bản đồ, lưu được thì bỏ
const OB_NHAP_KEY = "agvmap.nhap_vc.";
function obNhapCat(name, hinh) {
    try {
        if (hinh) localStorage.setItem(OB_NHAP_KEY + name, JSON.stringify({ hinh: hinh, luc: Date.now() }));
        else localStorage.removeItem(OB_NHAP_KEY + name);
    } catch (e) {}
}
function obChuaLuu() { return !!mapFile && JSON.stringify(shapes) !== obSig; }

// gửi lần lượt: đang gửi mà sửa tiếp thì gửi lại bản mới nhất sau khi có số phiên bản mới
async function obSave() {
    obAssign();
    obRender();
    if (!mapFile || JSON.stringify(shapes) === obSig) return;
    obNhapCat(mapFile, shapes);
    obDirty = true;
    if (obSaving) return;
    obSaving = true;
    while (obDirty) {
        obDirty = false;
        var name = mapFile, sig = JSON.stringify(shapes), j;
        try {
            j = await (await fetch("/api/obstacles/" + encodeURIComponent(name), {
                method: "POST", headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ ver: obVer, hinh: shapes }) })).json();
        } catch (e) { j = { ok: false }; }
        if (name !== mapFile) continue;
        if (j.ok) { obSig = sig; if (j.ver) obVer = j.ver; obMsg(""); if (!obDirty) obNhapCat(name, null); }
        else if (j.ma_loi === "CU") {
            obAdopt(j);
            obDirty = false;
            obMsg("Máy khác vừa sửa chướng ngại: đã tải lại, thay đổi vừa rồi KHÔNG được lưu.");
            obRender(); draw();
        } else obMsg("KHÔNG lưu được chướng ngại lên Pi.");
    }
    obSaving = false;
}

function obSelect(k) {
    var s = shapes[k];
    if (!s || s.an) { obMsg(s ? obName(s) + " đang ẩn – bấm Hiện để chọn." : ""); return; }
    if (currentTool) setTool("");
    selectedIdx = k;
    shapeBarShow(k);
    draw();
}

function obChange(fn) {
    undoStack.push(JSON.parse(JSON.stringify(shapes)));
    fn();
    selectedIdx = -1;
    shapeBarHide();
    draw();
    saveCurrentMap();
}

// "Xoá hết" giữ lại hình đã khoá (cùng luật với phím Delete)
function obClear() {
    if (!shapes.some(function (s) { return !s.locked; })) return;
    if (!confirm("Xoá hết chướng ngại (hình đã khoá được giữ lại)?")) return;
    obChange(function () { shapes = shapes.filter(function (s) { return s.locked; }); });
}

// draw() gọi mỗi lần vẽ: chỉ dựng lại khi danh sách đổi
function obRender() {
    var ul = shapeBarEl("ob-list");
    if (!ul) return;
    var tuDong = shapeBarEl("ob-auto-clear");
    if (tuDong) tuDong.disabled = !shapes.some(function (s) { return s.tu_dong && !s.locked; });
    var sig = JSON.stringify([shapes.map(function (s) { return [s.so, s.type, !!s.an, !!s.locked, s.tu_dong || ""]; }), selectedIdx]);
    if (sig === obListSig) return;
    obListSig = sig;
    ul.innerHTML = "";
    shapes.forEach(function (s, k) {
        var li = document.createElement("li");
        li.className = (k === selectedIdx ? "chon" : "") + (s.an ? " an" : "");
        var t = document.createElement("span");
        t.textContent = obName(s) + "  " + (s.tu_dong ? "tự động: " + obNhanTuDong(s) : OB_LOAI[s.type] || s.type) +
            (s.locked ? " – khoá" : "");
        li.appendChild(t);
        var h = document.createElement("button");
        h.type = "button"; h.textContent = s.an ? "Hiện" : "Ẩn";
        h.addEventListener("click", function (e) {
            if (e && e.stopPropagation) e.stopPropagation();
            s.an = !s.an;
            selectedIdx = -1; shapeBarHide(); draw(); saveCurrentMap();
        });
        li.appendChild(h);
        var x = document.createElement("button");
        x.type = "button"; x.textContent = "Xoá"; x.disabled = !!s.locked;
        x.addEventListener("click", function (e) {
            if (e && e.stopPropagation) e.stopPropagation();
            if (!s.locked) obChange(function () { shapes.splice(k, 1); });
        });
        li.appendChild(x);
        li.addEventListener("click", function () { obSelect(k); });
        ul.appendChild(li);
    });
    shapeBarEl("ob-clear").disabled = !shapes.some(function (s) { return !s.locked; });
}

if (shapeBarEl("ob-clear")) shapeBarEl("ob-clear").addEventListener("click", obClear);
if (shapeBarEl("ob-auto-clear")) shapeBarEl("ob-auto-clear").addEventListener("click", function () {
    if (!shapes.some(function (s) { return s.tu_dong && !s.locked; })) return;
    obChange(function () { shapes = shapes.filter(function (s) { return !s.tu_dong || s.locked; }); });
});

// ---------------------------------------------------------------- vật cản tự phát hiện: nhận ô máy chủ thêm
var vatN = null;

// Ô máy chủ vừa thêm vào được đưa vào ngăn hoàn tác, nên Ctrl+Z bỏ được như ô vẽ tay.
async function obGop(name) {
    var j = null;
    try { j = await (await fetch("/api/obstacles/" + encodeURIComponent(name), { cache: "no-store" })).json(); } catch (e) {}
    if (!j || !j.co_file || name !== mapFile || obSaving || j.ver === obVer) return;
    undoStack.push(JSON.parse(JSON.stringify(shapes)));
    shapes = j.hinh.map(shapeNorm);
    obVer = j.ver;
    obAssign();
    obSig = JSON.stringify(shapes);
    obRender();
    draw();
}

function vatOnLive(d) {
    var v = d && d.vat;
    if (!v) return;
    var e = shapeBarEl("ctl-vat");
    if (e) { e.textContent = v.canh || ""; e.title = v.canh || ""; e.hidden = !v.canh; }
    var moi = vatN !== null && v.n !== vatN;
    vatN = v.n;
    if (moi && v.ban_do === mapFile) obGop(v.ban_do);
}
