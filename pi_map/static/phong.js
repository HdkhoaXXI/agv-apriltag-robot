"use strict";
// ===== Phòng firmware: hộp hỏi dùng chung + tự mở bản đồ khớp phòng xe đang nạp. Nạp SAU CÙNG.

const PH_CHO_MS = 2000, PH_THU = 8;      // $EVT,ROOM phát mỗi 5 s: chờ tối đa ~16 s sau khi tải trang
const PH_BAO_MS = 8000;

// ---------------------------------------------------------------- hộp hỏi (một hộp, xếp hàng)
let hoiHang = [];                        // [{chu, nut: [[nhãn, giá trị]], loai, xong}]; phần tử đầu đang hiện
let hoiSo = 0;

function hoiVe() {
    const hop = document.getElementById("hoi-hop"), h = hoiHang[0];
    if (!hop) return;
    hop.hidden = !h;
    if (!h) return;
    const so = ++hoiSo;
    const chu = document.getElementById("hoi-chu");     // chu: chuỗi, hoặc [[dòng, lớp], …]
    chu.innerHTML = "";
    chu.textContent = typeof h.chu === "string" ? h.chu : "";
    for (const [dong, lop] of typeof h.chu === "string" ? [] : h.chu) {
        const d = document.createElement("span");
        d.textContent = dong;
        d.className = lop;
        chu.appendChild(d);
    }
    if (h.them) chu.appendChild(h.them);
    hop.classList.toggle("rong", !!h.them);
    const nut = document.getElementById("hoi-nut");
    nut.innerHTML = "";
    for (const [nhan, giaTri] of h.nut) {
        const b = document.createElement("button");
        b.type = "button";
        b.textContent = nhan;
        b.addEventListener("click", () => { if (so === hoiSo) hoiDong(h, giaTri); });
        nut.appendChild(b);
    }
}

function hoiDong(h, giaTri) {
    const k = hoiHang.indexOf(h);
    if (k < 0) return;
    hoiHang.splice(k, 1);
    hoiVe();
    h.xong(giaTri);
}

// -> Promise(giá trị nút bấm; null nếu bị huỷ). `gap` = chen lên đầu hàng; `them` = phần tử đặt dưới chữ.
function hoiMo(chu, nut, loai, gap, them) {
    return new Promise(xong => {
        const h = { chu, nut, loai: loai || "", them: them || null, xong };
        if (gap) hoiHang.unshift(h); else hoiHang.push(h);
        hoiVe();
    });
}

function hoiHuy(loai) { for (const h of hoiHang.filter(x => x.loai === loai)) hoiDong(h, null); }

// ---------------------------------------------------------------- thông báo nhỏ
let phBaoSo = 0;
function phBao(s, loai, ms) {
    const el = document.getElementById("phong-bao");
    if (!el) return;
    const so = ++phBaoSo;
    el.textContent = s;
    el.hidden = !s;
    el.classList.toggle("canh", loai === "canh");
    if (ms) setTimeout(() => { if (so === phBaoSo) phBao(""); }, ms);
}

async function phPost(url, than) {
    const { j, r } = await tkGui(url, than);
    return j || (r ? { ok: false, info: tkLoiMay(j, r) } : null);      // null = mất kết nối
}

// ---------------------------------------------------------------- xác nhận phòng trước lệnh chạy
// -> Promise(true nếu bấm "Đúng, chạy"). Một câu hỏi tại một thời điểm: bấm chạy lần nữa thì câu cũ tính là Huỷ.
// Chỉ nói về bản đồ ĐANG DÙNG trên Pi; trang đang xem bản khác thì đã bị khoá lệnh chạy (ctl.js).
async function phXacNhan(x) {
    hoiHuy("xn");
    const dong = [[`Map: ${x.ten_map} · ${x.n_tag === null ? "?" : x.n_tag} tag`, "dam"],
                  [x.ma ? `Xe: phòng ${x.ten_room || "—"}` : "Xe: chưa báo phòng", ""],
                  ["Xe đang ở đúng phòng này?", ""]];
    if (typeof x.n_tag_yaml === "number") dong.push([`apriltag.yaml: ${x.n_tag_yaml} tag, khác map`, "canh"]);
    return (await hoiMoManHep(dong, [["Đúng, chạy", true], ["Huỷ", false]], "xn")) === true;
}

// Như hoiMo (chen lên đầu hàng) nhưng ở màn hẹp ngăn kéo che hộp hỏi -> đóng ngăn kéo, trả lời xong mở lại thẻ Điều khiển
// (như hộp xác nhận đích của ctl.js). Dùng cho xác nhận phòng và các hộp SCAN / TAGOK (static/quet.js).
async function hoiMoManHep(chu, nut, loai, them) {
    const moLai = typeof ctlNarrow === "function" && ctlNarrow() && typeof setPanel === "function";
    if (moLai) setPanel("", false);
    const v = await hoiMo(chu, nut, loai, true, them);
    if (moLai) setPanel("ctl", false);
    return v;
}

// ---------------------------------------------------------------- tự mở bản đồ
// Tab này còn thay đổi chưa lưu? (kể cả bản nháp đang cất trong trình duyệt: không tự đổi)
async function phCoNhap() {
    return tkDoiChua() || tagNhap !== null || obChuaLuu() || (await phNhapDs()).length > 0;
}

// ---------------------------------------------------------------- bản nháp đã cất
function phDoc(k) {
    try { return JSON.parse(localStorage.getItem(k) || "null"); } catch (e) { return null; }
}

// -> [{loai: "tag"|"vc"|"tk", file, ten, khoa, d}] – thứ tự khôi phục: "tk" sau cùng (giữ thẻ Bản đồ mở)
async function phNhapDs() {
    let maps = [];
    try { maps = await fetchJson("/api/maps"); } catch (e) {}
    if (!Array.isArray(maps)) maps = [];
    const ds = [];
    const t = phDoc(TAG_NHAP_KEY);
    if (t && t.nhap && Array.isArray(t.nhap.rows)) ds.push({ loai: "tag", ten: "bảng tag", khoa: TAG_NHAP_KEY, d: t });
    for (const [loai, tien, co] of [["vc", OB_NHAP_KEY, d => Array.isArray(d.hinh)],
                                    ["tk", TK_NHAP_KEY, d => Array.isArray(d.tuong) && Array.isArray(d.khung)]]) {
        for (const m of maps) {
            const d = phDoc(tien + m.file);
            if (d && co(d)) ds.push({ loai, file: m.file, ten: m.name, khoa: tien + m.file, d });
        }
    }
    return ds;
}

const PH_LOAI = { tag: "bảng tag", vc: "vật cản", tk: "tường / vùng chạy" };

async function phKhoiPhuc(n) {
    if (n.loai === "tag") {
        setPanel("tag");
        await tagApply();
        tagNhap = n.d.nhap;              // máy chủ kiểm `ver` khi "Cập nhật tag": bảng đã đổi thì bị từ chối
        tagDem = tagNhap.rows.reduce((a, r) => Math.max(a, Number(String(r.k).slice(1)) || 0), tagDem);
        tagRender();
        tagBaoLoi(`Đã khôi phục bản nháp: ${tagDoi().length} thay đổi, chưa ghi.`);
        draw();
        return;
    }
    await phMoBanDo(n.file);
    if (n.loai === "vc") {
        shapes = n.d.hinh.map(shapeNorm);
        await obSave();                  // lưu lại lên Pi
        draw();
    } else {
        setPanel("map");
        tkKhoiPhuc();
    }
}

async function phHoiNhap() {
    for (const n of await phNhapDs()) {
        const v = await hoiMo(`Có bản nháp ${n.ten} (${PH_LOAI[n.loai]}) lúc ${tkGio(n.d.luc)} chưa lưu.`,
                              [["Khôi phục", "khoi"], ["Bỏ", "bo"]], "nhap");
        if (v === "khoi") await phKhoiPhuc(n);
        else if (v === "bo") { try { localStorage.removeItem(n.khoa); } catch (e) {} }
    }
    tkVe();
}

window.addEventListener("beforeunload", e => {
    if (tagNhap === null && !obChuaLuu()) return undefined;      // tường / vùng chạy: map.js lo
    const s = "Còn thay đổi chưa lưu.";
    if (e && e.preventDefault) e.preventDefault();
    if (e) e.returnValue = s;
    return s;
});

async function phMoBanDo(file) {
    mapFile = file;
    await loadMapList();                 // chọn đúng mục trong danh sách + đọc bản đồ đang dùng
    await loadMap(file);
}

async function phXuLy(j) {
    if (j.ly_do === "DOI") {
        await phMoBanDo(j.file);
        phBao(`Đã tự mở map ${j.name} theo firmware`, "", PH_BAO_MS);
    } else if (j.ly_do === "NHIEU") {
        const nut = j.trung.map(m => [`${m.name} · ${m.so_tag} tag · ${String(m.modified).slice(0, 16).replace("T", " ")
                                       || "—"}`, m.file]);
        const file = await hoiMo(`Xe nạp phòng "${j.ten_room}" (mã ${j.ma}). Chọn bản đồ để mở:`,
                                 nut.concat([["Huỷ", null]]), "chon");
        if (!file) return;               // giữ cảnh báo, khoá chạy như cũ
        const k = await phPost("/api/map/" + encodeURIComponent(file) + "/dung", {});
        if (k && k.ok) await phMoBanDo(file);
        else phBao("Không mở được bản đồ: " + ((k && (k.info || k.ma_loi)) || tkLoiMay(null, null)), "canh");
    } else if (j.ly_do === "KHONG_CO") {
        phBao(`Chưa có map nào trùng mã ${j.ma} – Xuất cấu hình phòng để tạo`, "canh");
    } else if (j.ly_do === "NHAP") {
        phBao(`Xe nạp mã ${j.ma} nhưng còn bản nháp chưa lưu: không tự đổi bản đồ`, "canh");
    } else if (j.ly_do === "LOI") {
        phBao("Không tự mở được bản đồ: " + j.info, "canh");
    }
}

async function phTuMo() {
    for (let k = 0; k < PH_THU; k++) {
        const j = await phPost("/api/phong/tu-mo", { nhap: await phCoNhap() });
        if (!j || !j.ok) return;
        if (j.ly_do !== "CHUA_ROOM") return phXuLy(j);
        await new Promise(r => setTimeout(r, PH_CHO_MS));
    }
}

async function phKhoiDong() {
    for (let k = 0; !mapData && k < 100; k++) await new Promise(r => setTimeout(r, 100));
    if (!mapData) return;
    // máy đang xem: không hỏi nháp, không tự đổi bản đồ. Được cấp quyền thì trang tự tải lại và đi qua đây.
    for (let k = 0; typeof quyenTT !== "undefined" && !quyenTT && k < 100; k++) await new Promise(r => setTimeout(r, 100));
    if (typeof quyenLai === "function" && !quyenLai()) return;
    await phHoiNhap();                   // hỏi nháp TRƯỚC: còn nháp thì không tự đổi bản đồ
    if (!SIM_MODE) await phTuMo();
}

phKhoiDong();
