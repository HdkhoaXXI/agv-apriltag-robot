// Chế độ camera (Thủ công / Agent tự chỉnh) + tự chỉnh cho AprilTag. Máy chủ giữ trạng thái và kiểm mọi điều kiện;
// trang chỉ hiện và gửi nút bấm. Bộ đề xuất chỉ được ghi khi bấm "Áp dụng".
"use strict";
function V4L2Agent(panel, visible) {
    const el = (i) => document.getElementById(i);
    const esc = (s) => String(s === null || s === undefined ? "" : s).replace(/[&<>"]/g,
        (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
    const TEN = { thu_cong: "Thủ công", agent: "Agent tự chỉnh" };
    const chon = el("v4-cd-chon"), ok = el("v4-cd-ok"), bat = el("tc-bat");
    let cheDo = null, dangGui = false, loiGui = "", chay = false, soNk = 0;

    const so = (v, le) => (v === null || v === undefined ? "–" : Number(v).toFixed(le));
    const HANG = [["Điểm", "diem", 0], ["Số tag thấy", "so_tag", 1], ["Decision margin", "margin", 0],
        ["Sai số chiếu lại (px)", "chieu_lai_px", 2], ["Độ rung pose (mm)", "rung_mm", 1],
        ["Cháy trắng (%)", "chay_pt", 1], ["Tối đen (%)", "toi_pt", 1], ["Độ sáng TB", "sang_tb", 0],
        ["Nhịp khung (khung/s)", "fps", 0]];

    function bangKq(k) {
        if (!k) return "";
        const dong = (ten, ds) => `<tr><td>${esc(ten)}</td>${ds.map((o) => `<td>${o}</td>`).join("")}</tr>`;
        const gt = (d, c) => esc(so(d[c], 0)) + (d.cham[c] ? ` <span class="dim">(${esc(d.cham[c])})</span>` : "");
        const tuDong = k.doi.some((d) => d.name === "auto_exposure");
        return "<table><thead><tr><th></th><th>Đang dùng</th><th>Mặc định</th><th>Đề xuất</th></tr></thead><tbody>" +
            HANG.map(([t, m, le]) => dong(t, [k.truoc, k.mac_dinh, k.sau].map((o) => so(o[m], le)))).join("") +
            (tuDong ? dong("Phơi tự động", ["bật", "tắt", "tắt"]) : "") +
            k.bang.map((d) => dong(d.ten, ["cu", "mac_dinh", "moi"].map((c) => gt(d, c)))).join("") +
            "</tbody></table>";
    }

    function chu(t) {
        const k = t.kq;
        if (loiGui) return [loiGui, true];
        if (t.trang_thai === "dang_do") return [`Đang dò, ${t.tien_do} % – ${t.buoc}`, false];
        if (t.trang_thai === "loi") return [t.loi, !t.bo_qua];
        if (t.trang_thai !== "xong" || !k) return ["", false];
        if (k.da_ap_dung) return [k.file ? `Đã áp dụng, lưu ${k.file}` : "Đã ghi vào camera nhưng chưa lưu file", !k.file];
        const them = k.ghi_chu ? ` Lưu ý: ${k.ghi_chu}.` : "";
        if (!k.tot_hon) return [`Không đề xuất${k.ly_do_giu ? ": " + k.ly_do_giu : ""}. Camera giữ bộ cũ.${them}`, false];
        return [`Có đề xuất (${k.so_thu} phép thử, ${k.giay} s). Camera đang ở bộ cũ.${them}`, false];
    }

    function show(j) {
        if (!TEN[j.che_do]) return;                            // máy chủ báo lỗi / bản cũ: giữ nguyên trang
        if (cheDo !== j.che_do) {                              // chỉ đổi ô chọn khi MÁY CHỦ đổi (không đè lựa chọn dở)
            cheDo = j.che_do;
            chon.value = cheDo;
            el("v4-cd-nhan").textContent = TEN[cheDo];
            el("v4-cd-nhan").className = "v4-nhan" + (cheDo === "agent" ? " v4-agent" : "");
            el("v4-tay").hidden = cheDo === "agent";
            panel.datChiDoc(cheDo === "agent");
        }
        const agent = cheDo === "agent", t = j.tu_chinh || { trang_thai: "nghi" }, k = t.kq;
        const vuaXong = chay && t.trang_thai !== "dang_do";
        chay = t.trang_thai === "dang_do";
        chon.disabled = chay || dangGui;
        ok.disabled = chay || dangGui || chon.value === cheDo;
        bat.disabled = !agent || chay || dangGui || !j.tu_chinh;
        el("tc-dung").hidden = !agent;
        el("tc-cach").hidden = !agent;
        el("tc-cach").disabled = chay || dangGui;
        el("tc-ap").hidden = !agent;
        el("tc-lai").hidden = !agent;
        el("tc-dung").disabled = !chay;
        el("tc-ap").disabled = chay || dangGui || !k || !k.tot_hon || k.da_ap_dung;
        el("tc-lai").disabled = chay || dangGui || !k;
        el("tc-td").hidden = !chay;
        el("tc-td").value = t.tien_do || 0;
        const [c, do_] = agent || loiGui ? chu(t) : ["", false];
        el("tc-chu").textContent = c;
        el("tc-chu").className = "small" + (do_ ? " v4-do" : "");
        const html = agent && !chay ? bangKq(k) : "";
        if (el("tc-kq").innerHTML !== html) el("tc-kq").innerHTML = html;
        if (chay || vuaXong) panel.loadCtrls(true);            // thanh trượt chạy theo giá trị đang thử
        nhatKy(t.nhat_ky);
        const e = (j.su_kien || [])[0];
        if (e && typeof window !== "undefined" && window.NhatKy) {
            window.NhatKy.doi("v4-che-do", "tin", `${e.gio} – chế độ camera: ${TEN[e.tu]} → ${TEN[e.sang]} (${e.ai})`);
        }
    }

    // dòng mới của máy chủ -> khối Nhật ký; tải lại trang thì các dòng còn giữ hiện lại đúng giờ cũ
    function nhatKy(ds) {
        if (typeof window === "undefined" || !window.NhatKy) return;
        for (const d of ds || []) {
            if (d.so <= soNk) continue;
            soNk = d.so;
            window.NhatKy.them(d.muc, d.chu, d.gio);
        }
    }

    async function nap() {
        try { show(await (await fetch("/api/v4l2/che_do", { cache: "no-store" })).json()); } catch (e) { /* lần sau */ }
    }

    async function gui(url, than) {
        if (dangGui) return;
        dangGui = true;
        loiGui = "";
        for (const b of [ok, bat, el("tc-ap"), el("tc-lai")]) b.disabled = true;
        try {
            const j = await (await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" },
                body: JSON.stringify(than || {}) })).json();
            if (!j.ok) loiGui = (j.error || "lỗi") + ((j.lech || []).length ? ": " + j.lech.join("; ") : "");
        } catch (e) { loiGui = String(e); }
        dangGui = false;
        await nap();
        panel.loadCtrls(true);
        panel.loadList();
    }

    chon.addEventListener("change", () => { ok.disabled = chay || dangGui || chon.value === cheDo; });
    ok.addEventListener("click", () => gui("/api/v4l2/che_do", { che_do: chon.value, confirm: true }));
    bat.addEventListener("click", () => gui("/api/v4l2/tu_chinh/bat", { cach: el("tc-cach").value }));
    el("tc-dung").addEventListener("click", () => gui("/api/v4l2/tu_chinh/dung"));
    el("tc-ap").addEventListener("click", () => gui("/api/v4l2/tu_chinh/ap_dung"));
    el("tc-lai").addEventListener("click", () => gui("/api/v4l2/tu_chinh/quay_lai"));

    let nhip = 0;
    setInterval(() => {
        nhip++;                                // thẻ Cấu hình đang đóng: hỏi thưa, chỉ để nhật ký vẫn chạy
        if (!dangGui && (visible() ? chay || nhip % 3 === 0 : nhip % 6 === 0)) nap();
    }, 700);
    nap();
    return { show, nap };
}
