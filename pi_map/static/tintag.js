"use strict";
// ===== Điểm tin cậy tag + bảng đề xuất vị trí (2026-12-20) =====
// Nguồn: /api/tag_tin (CHỈ ĐỌC) – xếp loại do `pi_nav/tin_tag.py` tính, lấy từ lần khảo sát TAGOK gần nhất,
// không có thì lấy trạng thái sống của agv-loc (`tag_tin.json` cạnh esp.sock).
// Ghi apriltag.yaml VẪN đi qua /api/tags/batch (sao lưu + hoàn tác + chờ agv-loc / Agvtag nạp lại) – ở đây chỉ
// dựng các thao tác rồi gửi khi người dùng bấm "Áp dụng" HAI lần. Không gửi gì tới ESP.

const TIN_HOI_MS = 5000;                 // không bấm lại trong chừng này -> huỷ xác nhận
const TIN_LOAI_CHU = { dat: "đạt", chua_ro: "chưa rõ", nghi_doi: "nghi dời", moi: "mới" };
const TIN_LOAI_MAU = { dat: "tagDat", chua_ro: "tag", nghi_doi: "tagDoi", moi: "tagMoi" };

let TIN = null;                 // trả lời gần nhất của /api/tag_tin
let tinChon = new Set();        // ID các dòng đề xuất đã tick
let tinHoi = false;             // đang chờ bấm lần hai
let tinHoiSo = 0;

// Màu tô một tag trên bản đồ theo xếp loại (map.js gọi; không biết xếp loại -> null = giữ màu cũ).
function tinTagMau(id) {
    const l = TIN && TIN.loai ? TIN.loai[String(id)] : null;
    return l && TIN_LOAI_MAU[l] ? TH[TIN_LOAI_MAU[l]] : null;
}

// Các dòng đề xuất cho tag CHƯA có trong bảng (map.js vẽ ô vuông nét đứt màu tím).
function tinTagMoi() {
    return ((TIN && TIN.de_xuat) || []).filter(d => d.moi);
}

const tinSo = (v, n) => (v === null || v === undefined || Number.isNaN(v) ? "—" : Number(v).toFixed(n || 0));

async function tinTai() {
    try {
        const j = await (await fetch("/api/tag_tin", { cache: "no-store" })).json();
        if (j && j.ok) TIN = j;
    } catch (e) { /* giữ trạng thái cũ */ }
    for (const id of Array.from(tinChon)) {
        if (!((TIN && TIN.de_xuat) || []).some(d => Number(d.id) === id && d.ap_dung_duoc)) tinChon.delete(id);
    }
    tinRender();
    if (typeof draw === "function") draw();
}

function tinBao(text, loi) {
    const p = $("tin-msg");
    if (!p) return;
    p.textContent = text || "";
    p.className = loi ? "err small giu-cho" : "mut small giu-cho";
}

function tinRender() {
    const bang = $("tin-bang"), dx = $("tin-dx"), ng = $("tin-nguon");
    if (!bang || !dx || !ng) return;
    const tt = (TIN && TIN.tom_tat) || null;
    ng.textContent = !TIN || !TIN.nguon
        ? "Chưa có dữ liệu tin cậy (chưa chạy khảo sát TAGOK, agv-loc chưa ghi trạng thái)."
        : (TIN.nguon === "quet" ? "Nguồn: lần khảo sát TAGOK gần nhất" : "Nguồn: agv-loc đang chạy")
          + (tt ? ` · ${tt.n_khung} khung · ${tt.n_khung_doi} khung thấy ≥ 2 tag đã biết` : "");
    bang.innerHTML = "";
    const hang = tt && tt.tag ? Object.keys(tt.tag).sort((a, b) => Number(a) - Number(b)) : [];
    if (hang.length) {
        bang.insertAdjacentHTML("beforeend",
            "<thead><tr><th>ID</th><th>xếp loại</th><th>nguồn</th><th>khớp</th><th>lệch</th>"
            + "<th title=\"Số vị trí xe khác nhau đã xét\">vị trí</th>"
            + "<th title=\"Trung vị lệch so với các tag khác trong cùng khung\">lệch mm</th>"
            + "<th title=\"Chỉ để đối chiếu: KHÔNG dùng để kết luận\">so odo mm</th></tr></thead>");
        const tb = document.createElement("tbody");
        for (const k of hang) {
            const t = tt.tag[k], tr = document.createElement("tr");
            tr.innerHTML = `<td>${esc(k)}</td><td class="tin-${esc(t.loai)}">${esc(TIN_LOAI_CHU[t.loai] || t.loai)}</td>`
                + `<td>${esc(t.nguon || "—")}</td><td>${esc(t.dat)}</td><td>${esc(t.lech)}</td>`
                + `<td>${esc(t.n_vi_tri)}</td><td>${esc(tinSo(t.lech_mm))}</td><td>${esc(tinSo(t.lech_odo_mm))}</td>`;
            tr.title = t.ly_do || "";
            tb.appendChild(tr);
        }
        bang.appendChild(tb);
    }
    dx.innerHTML = "";
    const ds = (TIN && TIN.de_xuat) || [];
    if (ds.length) {
        dx.insertAdjacentHTML("beforeend",
            "<thead><tr><th></th><th>ID</th><th>cũ (x; y; z)</th><th>đề xuất (x; y; z)</th><th>lệch mm</th>"
            + "<th>n</th><th>MAD x/y</th><th title=\"Ước lượng WLS cộng dồn (data/tag_wls.json)\">σ̂ WLS</th>"
            + "<th>tường</th><th>quyết định</th></tr></thead>");
        const tb = document.createElement("tbody");
        for (const d of ds) {
            const tr = document.createElement("tr");
            const o = document.createElement("td");
            const ck = document.createElement("input");
            ck.type = "checkbox";
            ck.checked = tinChon.has(Number(d.id));
            ck.disabled = !d.ap_dung_duoc || !(TIN && TIN.duoc_sua);
            ck.title = d.ap_dung_duoc ? "Chọn dòng này để ghi vào apriltag.yaml" : d.quyet_dinh;
            ck.addEventListener("change", () => {
                if (ck.checked) tinChon.add(Number(d.id)); else tinChon.delete(Number(d.id));
                tinNut();
            });
            o.appendChild(ck);
            tr.appendChild(o);
            tr.insertAdjacentHTML("beforeend",
                `<td>${esc(d.id)}</td>`
                + `<td>${d.moi ? "—" : esc(`${tinSo(d.cu_x_mm)}; ${tinSo(d.cu_y_mm)}; ${tinSo(d.cu_z_mm)}`)}</td>`
                + `<td>${esc(`${tinSo(d.x_mm)}; ${tinSo(d.y_mm)}; ${tinSo(d.z_mm)}`)}</td>`
                + `<td>${esc(d.lech_mm === null || d.lech_mm === undefined ? "—" : tinSo(d.lech_mm))}</td>`
                + `<td>${esc(d.n)}</td><td>${esc(tinSo(d.mad_x_mm) + "/" + tinSo(d.mad_y_mm))}</td>`
                + `<td>${esc(d.wls ? `${tinSo(d.wls.sigma_mm, 1)} mm (n=${d.wls.n})` : "—")}</td>`
                + `<td>${esc(d.tuong)}</td><td>${esc(d.quyet_dinh)}</td>`);
            tb.appendChild(tr);
        }
        dx.appendChild(tb);
    }
    tinNut();
}

function tinNut() {
    const b = $("tin-ap");
    if (!b) return;
    const n = tinChon.size;
    b.disabled = !n || !(TIN && TIN.duoc_sua) || (typeof tagBan === "function" && tagBan());
    b.textContent = tinHoi ? `Ghi ${n} dòng vào apriltag.yaml?` : "Áp dụng các dòng đã chọn"
        + (n ? ` (${n})` : "");
    b.classList.toggle("hoi", tinHoi);
}

// Dòng đề xuất -> thao tác cho /api/tags/batch (cùng dạng thẻ Tag dùng: đặt tag lên mặt phẳng tường).
function tinOps() {
    return ((TIN && TIN.de_xuat) || []).filter(d => tinChon.has(Number(d.id)) && d.ap_dung_duoc).map(d => ({
        thao_tac: d.moi ? "them" : "sua",
        id: Number(d.id),
        id_cu: d.moi ? null : Number(d.id),
        tuong: d.tuong,
        doc_mm: Math.round(Number(d.doc_mm)),
        z_mm: Math.round(Number(d.z_mm)),
        size_mm: Number(d.size_mm || TAG_SIZE_MM),
    }));
}

async function tinApDung() {
    const ops = tinOps();
    if (!ops.length) return;
    if (!tinHoi) {                                  // bấm lần một: hỏi lại
        tinHoi = true;
        tinNut();
        clearTimeout(tinHoiSo);
        tinHoiSo = setTimeout(() => { tinHoi = false; tinNut(); }, TIN_HOI_MS);
        return;
    }
    tinHoi = false;
    clearTimeout(tinHoiSo);
    tinBao("Đang ghi bảng tag và chờ agv-loc / Agvtag nạp lại…");
    try {
        const r = await fetch("/api/tags/batch", {
            method: "POST", headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ ops, ver: TAGS ? TAGS.ver : "" }),
        });
        const j = await r.json();
        if (!j.ok) {
            tinBao((j.info || j.ma_loi || "không ghi được") + (j.ma_loi ? ` (${j.ma_loi})` : ""), true);
        } else {
            tinBao("Đã ghi: " + (j.mo_ta || ""));
            tinChon.clear();
            if (typeof tagNhan === "function") tagNhan(j);
        }
    } catch (e) {
        tinBao("Lỗi gọi máy chủ: " + e, true);
    }
    tinTai();
}

(function tinGan() {
    const ap = $("tin-ap"), tai = $("tin-tai");
    if (ap) ap.addEventListener("click", tinApDung);
    if (tai) tai.addEventListener("click", () => { tinBao(""); tinTai(); });
    tinTai();
})();
