"use strict";
// ===== Hai ô gia tốc (acc) / giảm tốc (dec), 29/12/2026 =====
// Dòng chữ `acc <n>` / `dec <n>` / `acc def` / `dec def`; "Đã đặt" chỉ khi xe xác nhận bằng $LOG. Khoá như ô "Tốc độ" (ctlDatWhy).
const GT = { acc: { sua: false, tin: "" }, dec: { sua: false, tin: "" } };

function gtRender() {
    const c = ctlInfo && ctlInfo.gia_toc, why = ctlDatWhy() || (c ? "" : "chờ trạng thái máy chủ");
    for (const ten of ["acc", "dec"]) {
        const g = GT[ten], o = $(`ctl-${ten}-o`), so = c ? c[ten] : null;
        if (why) g.sua = false;
        for (const id of ["o", "dat", "md"]) $(`ctl-${ten}-${id}`).disabled = !!why;
        ctlChu(`ctl-${ten}`, so === null ? "chưa rõ" : String(so));
        if (!g.sua && document.activeElement !== o) o.value = so === null ? "" : String(so);
        ctlChu(`ctl-${ten}-note`, why ? "Khoá: " + why : g.tin || `${c.min}…${c.max}, số nguyên`);
        const khac = so !== null && so !== c.md;
        ctlChu(`ctl-${ten}-nhac`, khac ? `Khác mặc định ${c.md}, xe lưu cả khi tắt nguồn` : c ? `${so === null ? "Mặc định" : "Đúng mặc định"} ${c.md}, xe lưu cả khi tắt nguồn` : "—");
        $(`ctl-${ten}-nhac`).classList.toggle("canh-chu", khac);
    }
}

// so = null: về mặc định. Số ngoài khoảng: báo lỗi, không gửi, không làm tròn
async function gtGui(ten, so) {
    const c = ctlInfo && ctlInfo.gia_toc, g = GT[ten];
    if (ctlDatWhy() || !c) return gtRender();
    if (so !== null && (!Number.isInteger(so) || so < c.min || so > c.max)) {
        g.tin = `Lỗi: nhập số nguyên ${c.min}…${c.max}`;
        return gtRender();
    }
    g.tin = "đang gửi…";
    ctlDatGui = true;
    ctlRender();
    const j = await ctlPost("gia_toc", so === null ? { ten, mac_dinh: true } : { ten, so });
    ctlDatGui = false;
    if (j.ok) { if (ctlInfo && ctlInfo.gia_toc) ctlInfo.gia_toc[ten] = j.so; g.sua = false; $(`ctl-${ten}-o`).value = String(j.so); }
    g.tin = !j.ok ? `Lỗi: ${j.info || CTL_MA[j.ma_loi] || j.ma_loi}` : `Đã đặt ${j.so}` + (j.luu ? "" : ", xe KHÔNG lưu được");
    $("ctl-msg").textContent = j.ok ? "" : `${ten} – ${g.tin}`;           // dòng dưới nút cắt "…", ở đây đủ câu
    ctlRender();
}

for (const ten of ["acc", "dec"]) {
    $(`ctl-${ten}-dat`).addEventListener("click", () => gtGui(ten, vttSo(`ctl-${ten}-o`)));
    $(`ctl-${ten}-md`).addEventListener("click", () => gtGui(ten, null));
    $(`ctl-${ten}-o`).addEventListener("input", () => { GT[ten].sua = true; GT[ten].tin = ""; gtRender(); });
}
