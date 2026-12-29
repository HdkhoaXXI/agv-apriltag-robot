"use strict";
// ===== Thẻ "Tag" (1.8.0; khoá + bản nháp 1.8.2): bảng tag AprilTag của apriltag.yaml.
// Mặc định KHOÁ. "Chỉnh sửa tag" -> mọi thay đổi chỉ là BẢN NHÁP trên trang; "Cập nhật tag" bấm hai lần mới
// gửi CẢ bản nháp. Máy chủ kiểm, ghi một lần, chờ agv-loc + Agvtag nạp lại (pi_nav/tag_table.py). Không gửi gì tới ESP.

const TAG_SIZE_MM = 168.5;
const TAG_ID_MAX = 586, TAG_Z_MAX = 2000;
const TAG_HOI_MS = 5000;            // không bấm lại trong chừng này -> huỷ xác nhận
const TAG_CHO_MS = 25000;           // máy chủ chờ tối đa 15 s; quá mức này coi như mất trả lời

let TAGS = null;            // trả lời gần nhất của /api/tags
let tagEdit = false;        // đã mở khoá
let tagNhap = null;         // bản nháp {ver, rows: [{k, goc, v, st}]}, null = không có thay đổi
let tagSel = null;          // khoá `k` của dòng đang chọn; null = đang thêm mới
let tagPicking = false;     // đang đặt tag trên bản đồ
let tagGhost = null;        // {tuong, doc_mm, x_mm, y_mm} thanh tag bám chuột
let tagHoi = null;          // "update" | "undo" đang chờ bấm lần hai
let tagHoiSo = 0;
let tagDangGhi = false;
let tagChay = "";           // lý do khoá vì xe đang chạy
let tagDem = 0;
let tagIdTruoc = null;      // ID trước lần bấm mũi tên của ô số

function tagPickOn() { return tagPicking; }
function tagBan() { return tagDangGhi; }

// ---------------------------------------------------------------- dữ liệu
const tagDocCua = t => t.doc_mm;
const tagGia = t => ({ id: t.id, tuong: t.tuong, doc_mm: tagDocCua(t), z_mm: t.z_mm, size_mm: t.size_mm,
                       x_mm: t.x_mm, y_mm: t.y_mm, yaw_deg: t.yaw_deg, ghi_chu: t.ghi_chu || "" });

function tagRows() {
    if (tagNhap) return tagNhap.rows;
    return ((TAGS && TAGS.tags) || []).map(t => ({ k: "g" + t.id, goc: t.id, v: tagGia(t), st: "" }));
}

const tagRow = k => tagRows().find(r => r.k === k) || null;
const tagDoi = () => tagRows().filter(r => r.st !== "");

// ID đã dùng (dòng đang chọn và dòng đã đánh dấu xoá không tính)
function tagDaDung(bo) { return new Set(tagRows().filter(r => r.k !== bo && r.st !== "xoa").map(r => r.v.id)); }

function tagIdTrong() {
    const co = tagDaDung(null);
    let i = 0;
    while (co.has(i)) i++;
    return i;
}

function tagNhan(j) {
    if (!j || !Array.isArray(j.tags)) return false;
    TAGS = j;
    if (mapData) mapData.tags = j.tags;
    if (tagSel !== null && !tagRow(tagSel)) tagSel = null;
    tagRender();
    if (typeof draw === "function") draw();
    return true;
}

async function tagApply() {
    try { tagNhan(await (await fetch("/api/tags", { cache: "no-store" })).json()); } catch (e) {}
}

function tagChu(r) {
    const t = r.v;
    return `ID ${t.id} · ` + (t.tuong ? `tường ${t.tuong} · ${t.tuong.slice(1) === "x" ? "y" : "x"}=${t.doc_mm}`
        : `nghiêng ${t.yaw_deg}° · (${t.x_mm}, ${t.y_mm})`) + ` · z=${t.z_mm}`;
}

const TAG_ST = { sua: " [đã sửa]", them: " [thêm mới]", xoa: " [sẽ xoá]" };

// ---------------------------------------------------------------- "Thông tin tag" (2.0.0)
// Chi tiết các tag đang xem (CHỈ ĐỌC, không gửi gì). Nhấp đúp một tag trên bản đồ -> mở thẻ Tag, cuộn tới
// và tô sáng dòng trong "Bảng tag", liệt kê ở đây; nhiều tag cùng chỗ chỉ khác z thì liệt kê đủ cả chùm.
let tagHienKeys = [];               // khoá `k` các dòng đang xem; rỗng -> "Chọn một tag"

const TAG_INFO_O = [
    ["ID", v => `${v.id}`],
    ["x", v => `${v.x_mm} mm`],
    ["y", v => `${v.y_mm} mm`],
    ["z (cao)", v => `${v.z_mm} mm`],
    ["góc", v => `${v.yaw_deg}°`],
    ["kích thước", v => `${v.size_mm} mm`],
    ["ghi chú", v => v.ghi_chu || "—"],
];

function tagInfoRender() {
    const rows = tagHienKeys.map(k => tagRow(k)).filter(r => r);
    const h = [];
    if (rows.length > 1) {
        const a = rows[0].v;
        const cung = rows.every(r => Math.abs(r.v.x_mm - a.x_mm) <= TAG_TRUNG_MM
                                  && Math.abs(r.v.y_mm - a.y_mm) <= TAG_TRUNG_MM);
        h.push(`<tr><th colspan="2">${rows.length} tag${cung ? " cùng chỗ (khác z)" : ""}</th></tr>`);
    }
    rows.forEach((r, i) => TAG_INFO_O.forEach(([ten, f], j) => h.push(
        `<tr${i && !j ? ' class="tag-info-dau"' : ""}><th>${esc(ten)}</th><td>${esc(f(r.v))}</td></tr>`)));
    $("tag-info").innerHTML = h.length ? h.join("") : "<tr><td>Chọn một tag</td></tr>";
}

// Xem chi tiết các dòng `keys` của "Bảng tag": tô sáng, cuộn tới dòng đầu, vẽ lại bản đồ.
function tagHien(keys) {
    tagHienKeys = (keys || []).filter(k => tagRow(k));
    tagRender();
    const i = tagRows().findIndex(r => r.k === tagHienKeys[0]);
    const b = i >= 0 ? $("tag-list").children[i].children[0] : null;
    if (b && b.scrollIntoView) b.scrollIntoView({ block: "nearest" });
    if (typeof draw === "function") draw();
}

// Nhấp đúp lên tag trên bản đồ (map.js gọi trước khi kết thúc đa giác).
function tagDoiNhap(e) {
    if (currentTool || drawing || tagPicking || typeof tagChumTai !== "function") return false;
    const [mx, my] = canvasToMm(e.offsetX, e.offsetY);
    const c = tagChumTai(mx, my);
    if (!c) return false;
    tagMoChum(c);
    return true;
}

function tagMoChum(c) {
    setPanel("tag");
    tagHien(c.tags.map(t => "g" + t.id));
}

function tagBaoLoi(text, loi) {
    $("tag-msg").textContent = text;
    $("tag-msg").className = loi ? "err small" : "mut small";
}

// ---------------------------------------------------------------- hiển thị
function tagRender() {
    const ul = $("tag-list");
    ul.innerHTML = "";
    ul.classList.toggle("khoa", !tagEdit);
    for (const r of tagRows()) {
        const li = document.createElement("li");
        const b = document.createElement("button");
        b.type = "button";
        b.textContent = tagChu(r) + (TAG_ST[r.st] || "");
        b.title = `size ${r.v.size_mm} mm`;
        b.className = (r.k === tagSel ? "chon " : "") + (tagHienKeys.includes(r.k) ? "sang " : "") + r.st;
        b.disabled = !tagEdit;
        b.addEventListener("click", () => { if (tagEdit) tagChon(r.k); });
        li.appendChild(b);
        ul.appendChild(li);
    }
    const sua = $("tag-edit"), cn = $("tag-update"), ht = $("tag-undo");
    sua.setAttribute("aria-pressed", tagEdit ? "true" : "false");
    sua.classList.toggle("active", tagEdit);
    sua.disabled = !!tagChay;
    cn.disabled = !!tagChay;
    cn.textContent = tagHoi === "update" ? "Cập nhật tag?" : "Cập nhật tag";
    cn.classList.toggle("hoi", tagHoi === "update");
    ht.textContent = tagHoi === "undo" ? "Hoàn tác?" : "Hoàn tác lần cập nhật trước";
    ht.classList.toggle("hoi", tagHoi === "undo");
    const coTruoc = !!(TAGS && TAGS.hoan_tac);
    ht.disabled = !!tagChay || !!tagNhap || !coTruoc;
    ht.title = tagNhap ? "Đang có bản nháp chưa cập nhật (tải lại trang để bỏ)"
        : coTruoc ? "Hoàn tác: " + TAGS.hoan_tac : "Chưa có lần cập nhật nào";
    $("tag-lock").hidden = !tagChay;
    $("tag-lock").textContent = tagChay;
    const r = tagSel === null ? null : tagRow(tagSel);
    $("tag-new").disabled = !tagEdit;
    $("tag-del").disabled = !tagEdit || !r || r.st === "xoa";
    $("tag-form").hidden = !tagEdit;
    $("tag-form-ten").textContent = r ? "Sửa tag ID " + r.v.id : "Thêm tag";
    tagKiemId();
    tagInfoRender();
}

function tagKiemId() {
    const s = String($("tag-id").value).trim(), id = Number(s);
    let loi = "";
    if (s === "" || !Number.isInteger(id) || id < 0 || id > TAG_ID_MAX) loi = `ID 0..${TAG_ID_MAX}`;
    else if (tagDaDung(tagSel).has(id)) loi = `ID ${id} đã có`;
    $("tag-id-loi").textContent = tagEdit ? loi : "";
    $("tag-save").disabled = !tagEdit || !!loi;
    return !loi;
}

function tagDien(v) {
    $("tag-id").value = String(v.id);
    if (v.tuong) $("tag-tuong").value = v.tuong;
    $("tag-doc").value = v.doc_mm === null || v.doc_mm === undefined ? "" : String(v.doc_mm);
    $("tag-z").value = String(v.z_mm);
    $("tag-size").value = String(v.size_mm);
    tagIdTruoc = v.id;
}

function tagChon(k) {
    const r = tagRow(k);
    if (!r) return;
    tagSel = k;
    tagHienKeys = [k];
    tagDien(r.v);
    tagBaoLoi(r.v.tuong ? "" : "Tag nghiêng: không sửa trên web (xoá rồi thêm, hoặc sửa tay).");
    tagRender();
    if (typeof draw === "function") draw();
}

function tagMoi() {
    tagSel = null;
    tagHienKeys = [];
    const id = tagIdTrong();
    $("tag-id").value = String(id);
    $("tag-doc").value = "";
    $("tag-z").value = "";
    $("tag-size").value = String(TAG_SIZE_MM);
    tagIdTruoc = id;
    tagBaoLoi("");
    tagRender();
    if (typeof draw === "function") draw();
}

// ---------------------------------------------------------------- ô số: tự kẹp
const tagSo = id => { const s = String($(id).value).trim(); return s === "" ? null : Number(s); };
const tagCo = () => { const s = tagSo("tag-size"); return s !== null && s >= 1 ? s : TAG_SIZE_MM; };

// khoảng đặt tâm tag dọc tường (cả tag nằm trên tường), mm nguyên
function tagKhoang(room, tuong, size) {
    const [lo, hi] = tuong.slice(1) === "x" ? room.y : room.x;
    return [Math.ceil(lo + size / 2), Math.floor(hi - size / 2)];
}

const tagKep = (v, lo, hi) => Math.max(lo, Math.min(hi, v));

function tagKepO() {
    const z = tagSo("tag-z"), size = tagSo("tag-size"), doc = tagSo("tag-doc");
    if (z !== null && z < 0) $("tag-z").value = "0";
    if (size !== null && size < 1) $("tag-size").value = "1";
    if (doc !== null && TAGS) {
        const [lo, hi] = tagKhoang(TAGS.room, $("tag-tuong").value, tagCo());
        const k = tagKep(doc, lo, hi);
        if (k !== doc) $("tag-doc").value = String(k);
    }
}

// mũi tên của ô ID (không có inputType) nhảy qua các ID đã có
function tagIdNhap(e) {
    let id = tagSo("tag-id");
    const mui_ten = !e || !e.inputType || e.inputType === "insertReplacementText";
    if (mui_ten && tagSel === null && id !== null && tagIdTruoc !== null) {
        const co = tagDaDung(null), buoc = id >= tagIdTruoc ? 1 : -1;
        while (co.has(id) && id + buoc >= 0 && id + buoc <= TAG_ID_MAX) id += buoc;
        if (!co.has(id)) $("tag-id").value = String(id); else $("tag-id").value = String(tagIdTruoc);
    }
    tagIdTruoc = tagSo("tag-id");
    tagKiemId();
}

// ---------------------------------------------------------------- bản nháp
function tagNhapMo() {
    if (!tagNhap) tagNhap = { ver: TAGS.ver, rows: tagRows() };
}

function tagNhapXong() {
    if (!tagNhap.rows.some(r => r.st !== "")) tagNhap = null;
    tagNhapCat();
}

// tự cất bản nháp vào trình duyệt sau mỗi thay đổi (mở lại trang thì phong.js hỏi khôi phục)
const TAG_NHAP_KEY = "agvmap.nhap_tag";
function tagNhapCat() {
    try {
        if (tagNhap) localStorage.setItem(TAG_NHAP_KEY, JSON.stringify({ nhap: tagNhap, luc: Date.now() }));
        else localStorage.removeItem(TAG_NHAP_KEY);
    } catch (e) {}
}

function tagXY(room, tuong, doc) {
    const wall = (tuong.slice(1) === "x" ? room.x : room.y)[tuong[0] === "+" ? 1 : 0];
    return tuong.slice(1) === "x" ? [wall, doc] : [doc, wall];
}

function tagGhiNhap() {
    if (!tagEdit || !TAGS || !tagKiemId()) return;
    const cu = tagSel === null ? null : tagRow(tagSel);
    if (cu && !cu.v.tuong) { tagBaoLoi("Tag nghiêng: không sửa trên web.", true); return; }
    tagKepO();
    const v = { id: tagSo("tag-id"), tuong: $("tag-tuong").value, doc_mm: tagSo("tag-doc"),
                z_mm: tagSo("tag-z"), size_mm: tagSo("tag-size") };
    if (v.doc_mm === null || v.z_mm === null || v.size_mm === null) {
        tagBaoLoi("Điền đủ dọc tường, z, size.", true); return;
    }
    if (v.z_mm < v.size_mm / 2 || v.z_mm > TAG_Z_MAX) {
        tagBaoLoi(`z phải trong ${v.size_mm / 2}..${TAG_Z_MAX} mm (tâm tag so với sàn).`, true); return;
    }
    [v.x_mm, v.y_mm] = tagXY(TAGS.room, v.tuong, v.doc_mm);
    v.ghi_chu = cu ? cu.v.ghi_chu : "";                 // nháp: giữ chú thích cũ để xem, máy chủ sẽ ghi lại
    tagNhapMo();
    let r = tagSel === null ? null : tagRow(tagSel);
    if (!r) {
        r = { k: "n" + (++tagDem), goc: null, v, st: "them" };
        tagNhap.rows.push(r);
        tagSel = r.k;
    } else {
        r.v = v;
        if (r.goc !== null) {
            const g = TAGS.tags.find(t => t.id === r.goc);
            const nhu_cu = g && ["id", "tuong", "doc_mm", "z_mm", "size_mm"].every(f => g[f] === v[f]);
            if (nhu_cu) r.v = tagGia(g);
            r.st = nhu_cu ? "" : "sua";
        }
    }
    tagNhapXong();
    tagPickSet(false);
    tagBaoLoi(tagNhap ? `Bản nháp: ${tagDoi().length} thay đổi, chưa ghi – bấm "Cập nhật tag".` : "Không có thay đổi.");
    tagRender();
    if (typeof draw === "function") draw();
}

function tagXoa() {
    const r = tagSel === null ? null : tagRow(tagSel);
    if (!tagEdit || !r || r.st === "xoa") return;
    tagNhapMo();
    const d = tagRow(tagSel);
    if (d.goc === null) tagNhap.rows.splice(tagNhap.rows.indexOf(d), 1);
    else {
        const g = TAGS.tags.find(t => t.id === d.goc);
        if (g) d.v = tagGia(g);
        d.st = "xoa";
    }
    tagNhapXong();
    tagMoi();
    tagBaoLoi(tagNhap ? `Bản nháp: ${tagDoi().length} thay đổi, chưa ghi – bấm "Cập nhật tag".` : "Không có thay đổi.");
}

function tagOps() {
    return tagDoi().map(r => {
        if (r.st === "xoa") return { thao_tac: "xoa", id: r.goc };
        const o = { thao_tac: r.st, id: r.v.id, tuong: r.v.tuong, doc_mm: r.v.doc_mm, z_mm: r.v.z_mm,
                    size_mm: r.v.size_mm };
        if (r.st === "sua") o.id_cu = r.goc;
        return o;
    });
}

// ---------------------------------------------------------------- khoá / mở, xác nhận hai lần, ghi
function tagKhoa() {
    tagEdit = false;
    tagSel = null;
    tagPickSet(false);
}

function tagSuaBam() {
    if (tagChay || !TAGS) return;
    tagHuyHoi();
    if (tagEdit) { tagKhoa(); tagRender(); if (typeof draw === "function") draw(); return; }
    tagEdit = true;
    tagMoi();
}

function tagHuyHoi() {
    if (!tagHoi) return;
    tagHoi = null;
    tagHoiSo++;
    tagRender();
}

function tagHoiLai(viec, cau) {
    tagHoi = viec;
    const so = ++tagHoiSo;
    setTimeout(() => { if (so === tagHoiSo) tagHuyHoi(); }, TAG_HOI_MS);
    tagBaoLoi(cau);
    tagRender();
}

function tagCapNhatBam() {
    if (tagChay || !TAGS || tagDangGhi) return;
    if (tagHoi === "update") {
        tagHoi = null; tagHoiSo++;
        tagGui("/api/tags/batch", { ver: tagNhap.ver, ops: tagOps() });
        return;
    }
    tagHuyHoi();
    tagKhoa();
    if (!tagNhap) { tagBaoLoi("Không có thay đổi."); tagRender(); if (typeof draw === "function") draw(); return; }
    tagHoiLai("update", `${tagDoi().length} thay đổi sẽ ghi vào apriltag.yaml. Bấm "Cập nhật tag?" trong 5 s.`);
    if (typeof draw === "function") draw();
}

function tagHoanTacBam() {
    if (tagChay || tagDangGhi || tagNhap || !TAGS || !TAGS.hoan_tac) return;
    if (tagHoi === "undo") { tagHoi = null; tagHoiSo++; tagGui("/api/tags/batch/undo", {}); return; }
    tagHuyHoi();
    tagKhoa();
    tagHoiLai("undo", `Hoàn tác: ${TAGS.hoan_tac}? Bấm "Hoàn tác?" trong 5 s.`);
}

// phủ mờ toàn trang: chặn chuột (lớp phủ) và bàn phím (inert + tagBan trong ui.js)
function tagPhu(on) {
    tagDangGhi = on;
    $("tag-busy").hidden = !on;
    for (const id of ["topbar", "main-row"]) { const el = document.getElementById(id); if (el) el.inert = on; }
}

async function tagGui(url, than) {
    const undo = url.endsWith("/undo");
    $("tag-busy-chu").textContent = undo ? "Đang hoàn tác và chờ nạp lại…" : "Đang cập nhật và chờ nạp lại…";
    tagPhu(true);
    tagRender();
    let j = null;
    try {
        const opt = { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(than) };
        if (typeof AbortSignal !== "undefined" && AbortSignal.timeout) opt.signal = AbortSignal.timeout(TAG_CHO_MS);
        j = await (await fetch(url, opt)).json();
    } catch (e) { j = null; }
    tagPhu(false);
    if (!j) {
        tagBaoLoi("LỖI: không nhận được trả lời của máy chủ – tải lại trang để xem bảng thật. Bản nháp còn nguyên.", true);
        tagRender();
        return;
    }
    if (!j.ok) {
        tagBaoLoi((undo ? "Không hoàn tác: " : "Không cập nhật: ") + (j.info || j.ma_loi)
            + (tagNhap ? ". Bản nháp còn nguyên." : ""), true);
        await tagApply();
        tagRender();
        return;
    }
    tagNhap = null;
    tagNhapCat();
    tagSel = null;
    tagNhan(j);
    tagBaoLoi(undo ? "Đã hoàn tác: " + j.mo_ta.replace(/^hoàn tác: /, "") : `Đã cập nhật ${j.so_thay_doi} thay đổi.`);
}

// live.js gọi mỗi khung
function tagOnLive(d) {
    const lt = d && d.ctl && d.ctl.lo_trinh;
    const ly_do = lt && lt.chay ? "Xe đang chạy lộ trình – khoá sửa / cập nhật tag."
        : d && d.sta && d.sta.mode === "RUN" ? "Xe đang chạy (RUN) – khoá sửa / cập nhật tag." : "";
    if (ly_do === tagChay) return;
    tagChay = ly_do;
    if (tagChay) { tagHoi = null; tagHoiSo++; tagKhoa(); }
    tagRender();
}

// ---------------------------------------------------------------- đặt tag trên bản đồ
// (mx, my) mm -> chỗ đặt trên tường GẦN NHẤT: {tuong, doc_mm, x_mm, y_mm}
function tagBam(room, mx, my, size) {
    let tot = null;
    for (const tuong of ["+x", "-x", "+y", "-y"]) {
        const x_wall = tuong.slice(1) === "x";
        const [lo, hi] = x_wall ? room.y : room.x;
        const doc = x_wall ? my : mx;
        const [px, py] = tagXY(room, tuong, tagKep(doc, lo, hi));
        const d = Math.hypot(mx - px, my - py);
        if (!tot || d < tot.d) tot = { d, tuong, doc };
    }
    const [lo, hi] = tagKhoang(room, tot.tuong, size);
    const doc_mm = tagKep(Math.round(tot.doc), lo, hi);
    const [x_mm, y_mm] = tagXY(room, tot.tuong, doc_mm);
    return { tuong: tot.tuong, doc_mm, x_mm, y_mm };
}

function tagPickSet(on) {
    tagPicking = !!on;
    if (!tagPicking) tagGhost = null;
    const b = $("tag-pick");
    b.setAttribute("aria-pressed", tagPicking ? "true" : "false");
    b.classList.toggle("active", tagPicking);
    b.textContent = tagPicking ? "Đang chọn… (Esc để huỷ)" : "Chọn trên bản đồ";
    if (typeof draw === "function") draw();
}

function tagPickMove(e) {
    if (!tagPicking || !TAGS) return;
    const [mx, my] = canvasToMm(e.offsetX, e.offsetY);
    tagGhost = tagBam(TAGS.room, mx, my, tagCo());
    draw();
}

function tagPickDown(e) {
    if (!tagPicking || !TAGS) return false;
    tagPickMove(e);
    const g = tagGhost;
    $("tag-tuong").value = g.tuong;
    $("tag-doc").value = String(g.doc_mm);
    tagPickSet(false);
    tagBaoLoi(`Đã chọn tường ${g.tuong}, dọc tường ${g.doc_mm} mm.`);
    return true;
}

// Esc: huỷ chọn trên bản đồ / câu xác nhận (ui.js gọi trước khi đóng ngăn kéo)
function tagEsc() {
    if (tagPicking) { tagPickSet(false); return true; }
    if (tagHoi) { tagHuyHoi(); return true; }
    return false;
}

function drawTagPick() {
    const g = tagPicking && tagGhost;
    if (!g) return;
    const h = tagHinh(Object.assign({ size_mm: tagCo() }, g));      // cùng hình với drawTags
    const chu = `tường ${g.tuong}, dọc tường ${g.doc_mm} mm`;
    ctx.save();
    tagDuongVien(h);
    ctx.fillStyle = TH.tag;
    ctx.fill();
    ctx.strokeStyle = TH.acc;
    ctx.lineWidth = 2;
    ctx.stroke();
    tagVeMuiTen(h);
    // nhãn nằm trước mặt tag, quá đầu mũi tên; gần góc phòng thì dời ngang cho đủ chữ trong khung nhìn
    ctx.font = "bold 13px monospace";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    const nua = ctx.measureText(chu).width / 2, xa = h.mui + 6 + Math.abs(h.n[0]) * nua + Math.abs(h.n[1]) * 7;
    const x = Math.max(nua + 4, Math.min(view.w - nua - 4, h.x + h.n[0] * xa)), y = h.y + h.n[1] * xa;
    ctx.lineJoin = "round"; ctx.lineWidth = 3;
    ctx.strokeStyle = nenVungChay();
    if (ctx.strokeText) ctx.strokeText(chu, x, y);
    ctx.fillStyle = TH.acc;
    ctx.fillText(chu, x, y);
    ctx.restore();
}

// rời thẻ Tag: tắt chọn tường, bỏ xác nhận, thôi sáng tag (bản nháp và trạng thái mở khoá giữ nguyên)
function tagPanel(open) {
    if (open) { tagApply(); return; }
    tagPickSet(false);
    tagHuyHoi();
}

function drawTagSel() {
    const r = tagSel !== null && $("tag-form").hidden === false ? tagRow(tagSel) : null;
    if (!r) return;
    const le = tagVongLe(TAG_VONG_CHON);
    ctx.save();
    ctx.strokeStyle = TH.acc;
    ctx.lineWidth = Math.max(1, Math.min(3, le / 2));
    ctx.lineJoin = "round";
    tagDuongVien(tagHinh(r.v), le);
    ctx.stroke();
    ctx.restore();
}

$("tag-edit").addEventListener("click", tagSuaBam);
$("tag-update").addEventListener("click", tagCapNhatBam);
$("tag-undo").addEventListener("click", tagHoanTacBam);
$("tag-new").addEventListener("click", () => { if (tagEdit) tagMoi(); });
$("tag-del").addEventListener("click", tagXoa);
$("tag-save").addEventListener("click", tagGhiNhap);
$("tag-pick").addEventListener("click", () => tagPickSet(!tagPicking));
$("tag-id").addEventListener("input", tagIdNhap);
for (const id of ["tag-z", "tag-size", "tag-doc", "tag-tuong"]) $(id).addEventListener("change", tagKepO);
canvas.addEventListener("mousemove", tagPickMove);
canvas.addEventListener("mouseleave", () => { if (tagGhost) { tagGhost = null; draw(); } });
// bấm chỗ khác -> huỷ câu xác nhận (bản nháp giữ nguyên)
document.addEventListener("mousedown", e => {
    if (tagHoi && e.target !== $(tagHoi === "update" ? "tag-update" : "tag-undo")) tagHuyHoi();
});
tagRender();
tagApply();                 // bản đồ có thể đã nạp trước khi file này chạy
