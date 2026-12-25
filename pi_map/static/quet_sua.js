"use strict";
// Mục "LỘ TRÌNH DÒ TAG" của thẻ Điều khiển (AGV Map 2.4.0 / 2.4.1, người dùng yêu cầu 2026-12-19). Nạp TRƯỚC quet.js.
//
// Thay cho hộp nổi "Soát bản đồ trước khi quét" của 2.3.x: danh sách điểm dừng nằm trong ngăn kéo, còn HÌNH thì vẽ
// thẳng trên BẢN ĐỒ CHÍNH (lớp riêng `drawQuetLo`, chỉ bật khi mục đang mở).
//
// Chế độ DÒ nên KHÔNG dùng bảng tag / ID / toạ độ tag: thước đo là ĐỘ PHỦ TƯỜNG do máy chủ tính
// (`pi_nav/phu_tuong.py`) – mỗi đoạn tường cần lọt quạt camera ở ≥ 2 điểm dừng (xanh), 1 điểm là vàng, 0 là đỏ.
// Mỗi lần sửa: vẽ lại ngay và (trễ 250 ms) hỏi lại `/api/quet/xem_truoc` -> luật firmware, mã quét, độ phủ, gợi ý.
// Không có phép tính hình học riêng ở đây ngoài quạt tầm nhìn (vẽ theo `camera` máy chủ trả) và chỉ số ô.
//
// 2.4.1: ĐỀ XUẤT mặc định là mẫu 4 GÓC HÌNH VUÔNG quanh ô xe (`lo_trinh_quet.sinh`), mỗi góc quét một cung 90°
// ra ngoài -> "Tổng góc quét: 360°". Ô "Cạnh nửa vuông (ô)" (1–3) và nút "Về đề xuất" đều xin máy chủ sinh lại.

const QS_GOC = { x: -1510, y: -1000, o: 250 };                  // gốc lưới ô (đúng tuong_phong.LUOI_X0 / LUOI_Y0 / O_MM)
const QS_HUONG_NHANH = [-90, 0, 90, 180, 45, 135];
const QS_HUONG_MAX = 4, QS_DIEM_MAX = 8;
const QS_TRE_MS = 250;
const QS_I_MAX = 10, QS_J_MAX = 7;
const QS_O_CANH_MIN = 1, QS_O_CANH_MAX = 3, QS_O_CANH_MD = 1;   // cạnh NỬA hình vuông của mẫu 4 góc (ô)

const QS_HD_KEY = "quet_huong_dan";             // nhớ gập / mở hướng dẫn (ui.js: uiRemember / uiRecall)
const QS_HD_BUOC = [                           // theo thứ tự thao tác
    "Mỗi điểm (#0, #1…) = ô i;j nơi xe dừng. Sửa ô i, ô j để dời điểm.",
    "Mỗi chip = 1 hướng quay tại điểm đó (độ): 0 = +x, 90 = +y, −90 = −y, 180 = −x (xem la bàn).",
    "Số trên chip = số đoạn tường quạt camera quét được ở hướng đó.",
    "Thêm hướng: gõ góc vào ô \"góc (°)\" rồi bấm +. Bỏ hướng: bấm × trên chip.",
    "\u2191 \u2193 đổi thứ tự đi; Xoá bỏ cả điểm.",
    "Mỗi đoạn tường nên được quét ở ≥ 2 điểm (đoạn xanh trên bản đồ); 4 góc ghép lại nên đủ 360°.",
    "Điểm cuối tự quay về điểm đầu.",
];

// hướng dẫn gập / mở được; lần đầu mở sẵn, sau đó theo lựa chọn đã nhớ
function qHuongDan() {
    const d = qMk("details", { class: "quet-hd small" });
    d.append(qMk("summary", { text: "Hướng dẫn điền", title: "Bấm để gập / mở hướng dẫn" }), qMk("ol", { class: "quet-hd-ds" }, ...QS_HD_BUOC.map((t) => qMk("li", { text: t }))));
    d.open = typeof uiRecall !== "function" || uiRecall(QS_HD_KEY, "1") !== "0";
    d.addEventListener("toggle", () => { if (typeof uiRemember === "function") uiRemember(QS_HD_KEY, d.open ? "1" : "0"); });
    return d;
}

// la bàn nhỏ theo trục bản đồ: +x sang phải = 0°, +y lên trên = 90°
function qLaBan() {
    const NS = "ht" + "tp://www.w3.org/2000/svg", s = document.createElementNS(NS, "svg");
    s.setAttribute("viewBox", "-60 -60 120 120");
    s.setAttribute("class", "quet-laban");
    s.setAttribute("role", "img");
    s.setAttribute("aria-label", "La bàn: 0° sang phải (+x), 90° lên (+y), 180° sang trái, −90° xuống");
    const th = (tag, a, chu) => { const e = document.createElementNS(NS, tag); for (const k in a) e.setAttribute(k, a[k]); if (chu) e.textContent = chu; s.append(e); return e; };
    th("circle", { cx: 0, cy: 0, r: 30, class: "q-lb-vong" });
    th("line", { x1: -30, y1: 0, x2: 30, y2: 0, class: "q-lb-truc" });
    th("line", { x1: 0, y1: -30, x2: 0, y2: 30, class: "q-lb-truc" });
    th("text", { x: 36, y: 5, class: "q-lb-chu" }, "0°");
    th("text", { x: -9, y: -35, class: "q-lb-chu" }, "90°");
    th("text", { x: -58, y: 5, class: "q-lb-chu" }, "180°");
    th("text", { x: -14, y: 50, class: "q-lb-chu" }, "−90°");
    return s;
}

// biểu tượng từ sprite của trang (không dùng ký tự mũi tên: test_icons)
function qIcon(id) {
    const NS = "ht" + "tp://www.w3.org/2000/svg", s = document.createElementNS(NS, "svg"), u = document.createElementNS(NS, "use");
    s.setAttribute("class", "ic ic-sm");
    s.setAttribute("aria-hidden", "true");
    u.setAttribute("href", "#" + id);
    s.append(u);
    return s;
}

function qTamO(i, j) { return [QS_GOC.x + QS_GOC.o * i + QS_GOC.o / 2, QS_GOC.y + QS_GOC.o * j + QS_GOC.o / 2]; }

function qOTu(xMm, yMm) { return [Math.floor((xMm - QS_GOC.x) / QS_GOC.o), Math.floor((yMm - QS_GOC.y) / QS_GOC.o)]; }

// Quạt tầm nhìn camera: đa giác (toạ độ BẢN ĐỒ, mm) giữa hai cung d_min..d_max; trục = hướng xe + yaw camera;
// camera lệch tâm xe (x_mm, y_mm). Trả [[x, y], …] – nơi gọi tự đổi sang toạ độ canvas.
function qQuat(cam, px, py, hDeg) {
    const h = hDeg * Math.PI / 180, c = Math.cos(h), s = Math.sin(h);
    const cx = px + c * cam.x_mm - s * cam.y_mm, cy = py + s * cam.x_mm + c * cam.y_mm;
    const truc = h + cam.yaw_deg * Math.PI / 180, nua = cam.fov_x_deg * Math.PI / 360, N = 10, p = [];
    for (let k = 0; k <= N; k++) { const a = truc - nua + 2 * nua * k / N; p.push([cx + cam.d_max_mm * Math.cos(a), cy + cam.d_max_mm * Math.sin(a)]); }
    for (let k = N; k >= 0; k--) { const a = truc - nua + 2 * nua * k / N; p.push([cx + cam.d_min_mm * Math.cos(a), cy + cam.d_min_mm * Math.sin(a)]); }
    return p;
}

// ---------------------------------------------------------------------------------- mô hình sửa điểm
function qSuaDiem(pv0) {
    const ed = { pv: pv0, sel: null, hover: null, chon: false, seq: 0, timer: null, cho: null, loiMay: "", loiHang: null,
        loiXn: "" };
    // lỗi tại chỗ: hiện ngay dưới hàng của điểm sai (k) và vẫn nằm trong danh sách lỗi chặn xác nhận
    const bao = (k, m) => { ed.loiMay = m; ed.loiHang = k; ed.ve(); return false; };
    // lý do máy chủ từ chối /xac_nhan: hiện NGAY DƯỚI nút "Xác nhận & tạo lệnh nạp" (dòng dưới nút SCAN ở xa, dễ sót)
    ed.baoXn = (m) => { ed.loiXn = m || ""; ed.ve(); };
    const goc = JSON.parse(JSON.stringify(pv0.ke_hoach));
    const tuKH = (kh) => kh.diem.slice(0, Math.max(0, kh.diem.length - 1)).map((p) => ({ i: p.i, j: p.j, huong: (p.huong || []).slice() }));
    ed.diem = tuKH(goc);
    ed.el = qMk("div", { class: "quet-sua" });
    const chuThich = qMk("div", { class: "quet-chu-thich small" });
    const dsBox = qMk("div", { class: "quet-ds" }), tt = qMk("div", { class: "quet-tt small" });
    const phu = qMk("div", { class: "quet-phu small" }), xn = qMk("div", { class: "quet-xn" });
    const mkNum = (v, min, max) => qMk("input", { type: "number", value: v, min, max, step: 1, autocomplete: "off" });
    ed.vong = mkNum(goc.so_vong, 1, 20);
    ed.dung = mkNum(goc.dung_ms, 500, 30000);
    ed.oCanh = mkNum(pv0.o_canh || QS_O_CANH_MD, QS_O_CANH_MIN, QS_O_CANH_MAX);
    ed.oCanh.setAttribute("aria-label", "cạnh nửa hình vuông (ô)");
    ed.oCanh.setAttribute("title", "Cạnh NỬA hình vuông, tính bằng ô (" + QS_O_CANH_MIN + "–" + QS_O_CANH_MAX + "): 4 góc nằm chéo cách ô gốc bấy nhiêu ô");
    ed.oCanh.addEventListener("change", () => ed.deXuat());
    ed.tick = qMk("input", { type: "checkbox" });
    // Ô trống, KHÔNG gợi ý bằng placeholder xám (dễ tưởng đã gõ rồi); tên thật hiện thành chữ rõ + nút "Điền".
    ed.ten = qMk("input", { type: "text", maxlength: "24", autocomplete: "off" });
    ed.ten.setAttribute("aria-label", "gõ lại tên phòng của config_room.h");
    const camTxt = pv0.camera ? "ngang " + Math.round(pv0.camera.fov_x_deg) + "°, " + (pv0.camera.d_min_mm / 1000) + "–" + (pv0.camera.d_max_mm / 1000) + " m" : "chưa rõ";
    chuThich.append(qMk("ul", { class: "quet-ct-ds" },
        qMk("li", { text: "Tường xanh: quét được ở ≥ 2 điểm" }),
        qMk("li", { text: "Vàng: chỉ 1 điểm" }),
        qMk("li", { text: "Đỏ: chưa điểm nào quét" }),
        qMk("li", { text: "Quạt: tầm nhìn camera (" + camTxt + ")" })),
        qMk("p", { text: "Rê chuột / bấm một điểm hoặc một hướng để xem quạt trên bản đồ." }));

    // ------------------------------------------------------------------ kế hoạch gửi máy chủ
    ed.plan = () => {
        const ds = ed.diem.map((p) => ({ i: p.i, j: p.j, huong: p.huong.slice() }));
        if (ds.length) ds.push({ i: ds[0].i, j: ds[0].j, huong: [] });        // điểm VỀ = điểm đầu (khoá)
        return { diem: ds, so_vong: Number(ed.vong.value), dung_ms: Number(ed.dung.value) };
    };
    ed.loi = () => (ed.loiMay ? [ed.loiMay] : []).concat(ed.pv.loi || []);
    ed.kiem = () => {
        const mine = ++ed.seq;
        ed.cho = qApi("/xem_truoc", { ke_hoach: ed.plan() }).then((j) => {
            if (mine !== ed.seq) return;
            if (j.ok) { ed.pv = j; ed.loiMay = ""; ed.loiHang = null; } else { ed.loiMay = j.info || j.ma_loi || "máy chủ từ chối"; ed.loiHang = null; }
            ed.ve();
        });
        return ed.cho;
    };
    ed.hen = () => {
        if (ed.timer !== null && typeof clearTimeout === "function") clearTimeout(ed.timer);
        ed.timer = setTimeout(() => { ed.timer = null; ed.kiem(); }, QS_TRE_MS);
    };
    ed.chot = async () => { if (ed.timer !== null && typeof clearTimeout === "function") clearTimeout(ed.timer); ed.timer = null; await ed.kiem(); return ed.loi(); };
    ed.doi = () => { ed.ve(); ed.hen(); };

    // ------------------------------------------------------------------ thao tác
    ed.them = (i, j, huong) => {
        if (ed.diem.length >= QS_DIEM_MAX) return bao(null, "Tối đa " + QS_DIEM_MAX + " điểm dò.");
        ed.diem.push({ i, j, huong: huong || [] });
        ed.sel = { k: ed.diem.length - 1, h: null };
        ed.doi();
        return true;
    };
    ed.xoa = (k) => { ed.diem.splice(k, 1); ed.sel = null; ed.doi(); };
    ed.doiCho = (k, d) => {
        const m = k + d;
        if (m < 0 || m >= ed.diem.length) return;
        [ed.diem[k], ed.diem[m]] = [ed.diem[m], ed.diem[k]];
        if (ed.sel && ed.sel.k === k) ed.sel.k = m;
        ed.doi();
    };
    ed.datO = (k, i, j) => { if (Number.isInteger(i) && Number.isInteger(j)) { ed.diem[k].i = i; ed.diem[k].j = j; ed.doi(); } };
    ed.themHuong = (k, h) => {
        h = Math.round(Number(h));
        const hs = ed.diem[k].huong;
        if (!Number.isFinite(h) || h <= -180 || h > 180) return bao(k, "Góc phải là số nguyên trong (−180; 180] độ.");
        if (hs.indexOf(h) >= 0) return bao(k, "Hướng " + h + "° đã có ở điểm " + k + " (không trùng).");
        if (hs.length >= QS_HUONG_MAX) return bao(k, "Mỗi điểm tối đa " + QS_HUONG_MAX + " hướng.");
        hs.push(h);
        ed.sel = { k, h };
        ed.doi();
        return true;
    };
    ed.boHuong = (k, h) => { ed.diem[k].huong = ed.diem[k].huong.filter((x) => x !== h); ed.sel = { k, h: null }; ed.doi(); };
    // "Về đề xuất": xin máy chủ sinh lại MẪU 4 GÓC với cạnh nửa hình vuông đang chọn (2.4.1)
    ed.deXuat = () => {
        const mine = ++ed.seq;
        ed.cho = qApi("/xem_truoc", { o_canh: Number(ed.oCanh.value) }).then((j) => {
            if (mine !== ed.seq) return;
            if (j.ok && j.ke_hoach) {
                ed.pv = j; ed.diem = tuKH(j.ke_hoach); ed.sel = null; ed.loiMay = ""; ed.loiHang = null;
                if (j.o_canh) ed.oCanh.value = String(j.o_canh);
            } else { ed.loiMay = j.info || j.ma_loi || "máy chủ không sinh được đề xuất"; ed.loiHang = null; }
            ed.ve();
        });
        return ed.cho;
    };
    ed.veDeXuat = () => ed.deXuat();
    ed.chonO = (i, j) => {                                         // "Chọn ô trên bản đồ": đổi ô của điểm đang chọn, hoặc thêm điểm
        ed.chon = false;
        if (i < 0 || j < 0 || i > QS_I_MAX || j > QS_J_MAX) { bao(ed.sel ? ed.sel.k : null, "Ô (" + i + ";" + j + ") nằm ngoài lưới (i 0–" + QS_I_MAX + ", j 0–" + QS_J_MAX + ")."); return; }
        const duoc = ed.sel && ed.diem[ed.sel.k] ? (ed.datO(ed.sel.k, i, j), true) : ed.them(i, j, []);
        if (duoc && typeof oSangDat === "function") {              // theo ĐIỂM, không theo số thứ tự: sửa i / j, đổi chỗ vẫn đúng
            const p = ed.diem[ed.sel.k];
            oSangDat("quet", () => qEdHienTai !== ed || ed.diem.indexOf(p) < 0 ? false : qLoVeDuoc() ? [p.i, p.j] : null);
        }
        ed.ve();
    };

    // ------------------------------------------------------------------ vẽ
    const rowBad = (k) => (ed.pv.loi_diem && ed.pv.loi_diem[String(k)]) || [];
    const soDoan = (k, h) => {                                     // số đoạn tường hướng này quét được (máy chủ tính)
        const ct = ed.pv.chi_tiet && ed.pv.chi_tiet[k] && ed.pv.chi_tiet[k][String(h)];
        return ct ? ct.length : null;
    };

    function veDs() {
        const f = qMk("div");
        ed.diem.forEach((p, k) => {
            const bad = rowBad(k), chon = ed.sel && ed.sel.k === k;
            const r = qMk("div", { class: "quet-hang" + (bad.length ? " loi" : "") + (chon ? " chon" : ""), "data-k": String(k) });
            r.addEventListener("mouseenter", () => { ed.hover = { k, h: null }; ed.hoverVe = false; qLoVe(); });
            r.addEventListener("mouseleave", () => { ed.hover = null; qLoVe(); });
            r.append(qMk("button", { type: "button", class: "quet-so", text: "#" + k, title: "Chọn điểm này", onclick: () => { ed.sel = { k, h: null }; ed.ve(); } }));
            const i = qMk("input", { type: "number", value: p.i, min: 0, max: QS_I_MAX, step: 1, autocomplete: "off", "aria-label": "ô i điểm " + k,
                title: "Chỉ số ô theo trục x (0–" + QS_I_MAX + "); tâm ô là chỗ xe dừng" });
            const j = qMk("input", { type: "number", value: p.j, min: 0, max: QS_J_MAX, step: 1, autocomplete: "off", "aria-label": "ô j điểm " + k,
                title: "Chỉ số ô theo trục y (0–" + QS_J_MAX + "); tâm ô là chỗ xe dừng" });
            const dat = () => ed.datO(k, Number(i.value), Number(j.value));
            i.addEventListener("change", dat); j.addEventListener("change", dat);
            r.append(qMk("label", { class: "small", text: "ô i " }, i), qMk("label", { class: "small", text: "ô j " }, j));
            const chips = qMk("span", { class: "quet-chips" });
            p.huong.forEach((h) => {
                const n = soDoan(k, h);
                const c = qMk("span", { class: "quet-chip" + (chon && ed.sel.h === h ? " chon" : "") + (n === 0 ? " khong" : "") });
                const b = qMk("button", { type: "button", class: "quet-chip-h", text: h + "°" + (n === null ? "" : " ·" + n),
                    title: (n === null ? "Hướng " + h + "°" : n ? "Hướng " + h + "°: quét được " + n + " đoạn tường" : "Hướng " + h + "°: không quét được đoạn tường nào")
                        + " (bấm để xem quạt tầm nhìn trên bản đồ)", onclick: () => { ed.sel = { k, h }; ed.ve(); } });
                b.addEventListener("mouseenter", () => { ed.hover = { k, h }; ed.hoverVe = false; qLoVe(); });
                b.addEventListener("mouseleave", () => { ed.hover = null; qLoVe(); });
                c.append(b);
                c.append(qMk("button", { type: "button", class: "quet-chip-x", text: "×", title: "Bỏ hướng " + h + "°", "aria-label": "Bỏ hướng " + h, onclick: () => ed.boHuong(k, h) }));
                chips.append(c);
            });
            r.append(chips);
            const hn = mkNum("", -179, 180);
            hn.setAttribute("aria-label", "hướng thêm cho điểm " + k);
            hn.setAttribute("placeholder", "vd 90");
            hn.setAttribute("title", "Góc quay (độ) thêm tại điểm này: 0 = +x, 90 = +y, −90 = −y, 180 = −x");
            hn.addEventListener("keydown", (ev) => { if (ev.key === "Enter" && hn.value !== "") ed.themHuong(k, hn.value); });
            r.append(qMk("label", { class: "small", text: "góc (°) " }, hn),
                qMk("button", { type: "button", class: "quet-nho", text: "+", title: "Thêm hướng quay có góc đã gõ", "aria-label": "Thêm hướng", onclick: () => { if (hn.value !== "") ed.themHuong(k, hn.value); } }));
            if (chon) {
                const q = qMk("span", { class: "quet-nhanh" });
                QS_HUONG_NHANH.forEach((h) => q.append(qMk("button", { type: "button", class: "quet-nho", text: String(h), title: "Thêm hướng " + h + "°", onclick: () => ed.themHuong(k, h) })));
                r.append(q);
            }
            r.append(qMk("button", { type: "button", class: "quet-nho", title: "Đưa điểm này lên sớm hơn trong thứ tự đi", "aria-label": "Đưa điểm " + k + " lên", onclick: () => ed.doiCho(k, -1) }, qIcon("i-up")),
                qMk("button", { type: "button", class: "quet-nho", title: "Đưa điểm này xuống muộn hơn trong thứ tự đi", "aria-label": "Đưa điểm " + k + " xuống", onclick: () => ed.doiCho(k, 1) }, qIcon("i-down")),
                qMk("button", { type: "button", class: "quet-nho", text: "Xoá", title: "Xoá điểm này khỏi lộ trình dò", onclick: () => ed.xoa(k) }));
            bad.forEach((m) => r.append(qMk("div", { class: "err small quet-ly-do", text: m })));
            if (ed.loiHang === k && ed.loiMay) r.append(qMk("div", { class: "err small quet-ly-do", text: ed.loiMay }));
            f.append(r);
        });
        if (ed.diem.length) {
            const d = ed.diem[0];
            f.append(qMk("div", { class: "quet-hang khoa small", text: `#${ed.diem.length} ô ${d.i};${d.j} — điểm VỀ = điểm đầu (khoá, không hướng dừng)` }));
        }
        const tay = qMk("div", { class: "quet-cong-cu" });
        tay.append(qMk("button", { type: "button", text: "+ Thêm điểm", title: "Thêm một điểm dừng mới (cùng ô với điểm cuối)", onclick: () => { const d = ed.diem[ed.diem.length - 1] || { i: 5, j: 2 }; ed.them(d.i, d.j, []); } }),
            qMk("button", { type: "button", "aria-pressed": ed.chon ? "true" : "false", text: ed.chon ? "Bấm ô trên bản đồ…" : "Chọn ô trên bản đồ",
                title: "Bấm rồi bấm một ô trên bản đồ: đổi ô của điểm đang chọn (hoặc thêm điểm mới)",
                onclick: () => { ed.chon = !ed.chon; ed.ve(); } }),
            qMk("button", { type: "button", text: "Về đề xuất", title: "Sinh lại mẫu 4 góc hình vuông quanh ô xe (bỏ mọi sửa tay)", onclick: () => ed.deXuat() }));
        f.append(tay);
        f.append(qMk("div", { class: "quet-cong-cu small" },
            qMk("label", { class: "small", text: "Cạnh nửa vuông (ô) " }, ed.oCanh),
            qMk("span", { class: "mut", text: "Đề xuất = 4 góc hình vuông quanh ô xe, mỗi góc quét một cung 90° ra ngoài." })));
        return f;
    }

    // độ phủ tường + gợi ý thêm điểm (thay bảng tag / độ phủ mỗi tag của 2.3.x)
    function vePhu() {
        const pv = ed.pv, p = pv.phu_tuong, f = qMk("div");
        f.append(qMk("div", { class: "nap-dau", text: "Độ phủ tường" }));
        f.append(qMk("div", { class: "small", "data-so": "1", text: p
            ? `${p.phan_tram} % chu vi tường phủ ≥ 2 lần · ${p.n_xanh} đoạn xanh / ${p.n_vang} vàng / ${p.n_do} đỏ`
            : "chưa tính được (thiếu hiệu chuẩn camera)" }));
        if (p && (p.n_do || p.n_vang)) {
            (pv.goi_y || []).forEach((g) => {
                const d = qMk("div", { class: "canh", text: `Gợi ý: thêm điểm ô ${g.i};${g.j} hướng ${g.huong}° (chữa ${g.n_moi} đoạn).` });
                d.append(qMk("button", { type: "button", class: "quet-nho", text: "Thêm", title: "Thêm điểm này vào lộ trình dò", onclick: () => ed.them(g.i, g.j, [g.huong]) }));
                f.append(d);
            });
            if (!(pv.goi_y || []).length) f.append(qMk("div", { class: "canh", text: "Không ô nào trong vùng chạy quét thêm được đoạn còn thiếu." }));
        }
        return f;
    }

    // vòng quét quanh xe: tổng các cung camera (máy chủ tính), và cung còn HỞ khi người dùng sửa tay
    function veGocQuet(f) {
        const g = ed.pv.goc_quet;
        f.append(qMk("div", { class: "small", "data-so": "1",
            text: "Tổng góc quét: " + (g ? Math.round(g.tong_deg) + "°" : "chưa tính được (thiếu hiệu chuẩn camera)") }));
        if (g && (g.ho || []).length) {
            const dg = (v) => String(Math.round(v)).replace("-", "\u2212") + "°";     // dấu trừ in ấn, như la bàn
            f.append(qMk("div", { class: "canh", text: "Thiếu cung: "
                + g.ho.map((c) => `${dg(c[0])}…${dg(c[1])}`).join(", ")
                + " – thêm hướng ở góc gần nhất để đủ 360°." }));
        }
    }

    function veTT() {
        const pv = ed.pv, f = qMk("div");
        f.append(qMk("label", { class: "small", text: "Số vòng " }, ed.vong), qMk("label", { class: "small", text: " Dừng (ms) " }, ed.dung));
        veGocQuet(f);
        f.append(qMk("div", { class: "small", "data-so": "1", text: (pv.uoc_luong_s ? `Ước lượng ~${Math.max(1, Math.round(pv.uoc_luong_s / 60))} phút` : "Ước lượng: chưa tính được")
            + " · mã quét " + (pv.ma_quet || "—") }));
        ed.loi().forEach((m) => { if (ed.loiHang === null || m !== ed.loiMay) f.append(qMk("div", { class: "err", text: m })); });
        (pv.canh_bao || []).forEach((m) => f.append(qMk("div", { class: "canh", text: m })));
        return f;
    }

    // tick + tên phòng + nút xác nhận (2.3.x để trong hộp nổi; nay nằm ngay trong mục)
    function veXn() {
        const pv = ed.pv, f = qMk("div");
        f.append(qMk("div", { class: "small", "data-so": "1", text: `Bản đồ ${pv.ban_do.name} · mã khung ${pv.ma_khung} · vùng chạy x ${pv.bao.x_min_mm}…${pv.bao.x_max_mm}, y ${pv.bao.y_min_mm}…${pv.bao.y_max_mm} mm · ${pv.so_hinh} hình cấm` }));
        if (!pv.phong.da_xuat) f.append(qMk("div", { class: "canh", text: "config_room.h chưa là của bản đồ này: bấm \"Xuất cấu hình phòng\" ở thẻ Bản đồ trước khi xác nhận." }));
        f.append(qMk("label", { class: "small" }, ed.tick, qMk("span", { text: " Đúng bản đồ, đúng phòng, đúng vị trí tag" })));
        // Tên phòng THẬT = ROOM_NAME trong config_room.h; đúng chuỗi máy chủ đem so khi xác nhận.
        if (pv.phong.ten) {
            f.append(qMk("div", { class: "quet-xn-ten small" },
                qMk("span", { class: "mut", text: "Tên phòng thật:" }),
                qMk("b", { id: "quet-lo-ten-that", class: "quet-xn-id", text: pv.phong.ten }),
                qMk("button", { type: "button", id: "quet-lo-dien", class: "quet-nho", text: "Điền",
                    title: "Chép tên phòng thật vào ô gõ lại",
                    onclick: () => { ed.ten.value = pv.phong.ten; ed.baoXn("");
                        if (typeof ed.ten.focus === "function") ed.ten.focus(); } })));
        }
        f.append(qMk("label", { class: "small", text: "Gõ lại tên phòng " }, ed.ten));
        f.append(qMk("button", { type: "button", id: "quet-lo-xn", text: "Xác nhận & tạo lệnh nạp",
            title: "Ghi config_scan.h rồi hiện lệnh build / nạp (web KHÔNG build, KHÔNG nạp)",
            onclick: () => { if (typeof qXacNhanLo === "function") qXacNhanLo(); } }));
        if (ed.loiXn) f.append(qMk("div", { id: "quet-lo-xn-loi", class: "err small", role: "alert", text: ed.loiXn }));
        return f;
    }

    ed.veHinh = () => qLoVe();
    ed.ve = () => {
        dsBox.replaceChildren(veDs());
        phu.replaceChildren(vePhu());
        tt.replaceChildren(veTT());
        xn.replaceChildren(veXn());
        qLoVe();
    };
    const dau = qMk("div", { class: "quet-sua-dau" });
    dau.append(qMk("div", { class: "nap-dau", text: "Điểm dừng dò tag" }), qLaBan());
    ed.el.append(dau, qHuongDan(), dsBox, chuThich, phu, tt, xn);
    ed.ve();
    return ed;
}

// ---------------------------------------------------------------------------------- vẽ trên BẢN ĐỒ CHÍNH
const QS_VE = { tuong: 5, diem: 9, huong: 42, duong: 2 };     // bề dày nét (px) / bán kính điểm (px) / dài mũi hướng (px)

function qLoVeDuoc() {
    return !!(typeof qEdHienTai !== "undefined" && qEdHienTai && typeof qLoMoKhong === "function" && qLoMoKhong()
              && typeof ctx !== "undefined" && typeof mmToCanvas === "function");
}

function qLoVe() { if (typeof draw === "function") draw(); }

function qLoMauDoan(m) {
    return m === "xanh" ? TH.ok : m === "vang" ? TH.warn : TH.bad;
}

// Lớp riêng của mục "Lộ trình dò tag": tường tô theo độ phủ, đường đi, điểm đánh số, mũi tên hướng, quạt FOV.
function drawQuetLo() {
    if (!qLoVeDuoc()) return;
    const ed = qEdHienTai, pv = ed.pv;
    ctx.save();
    ctx.setLineDash([]);
    ctx.lineCap = "butt";
    (pv.doan || []).forEach((s) => {                       // độ phủ tường
        const a = mmToCanvas(s.x1, s.y1), b = mmToCanvas(s.x2, s.y2);
        ctx.strokeStyle = qLoMauDoan(s.mau);
        ctx.lineWidth = QS_VE.tuong;
        ctx.beginPath(); ctx.moveTo(a[0], a[1]); ctx.lineTo(b[0], b[1]); ctx.stroke();
    });
    const dang = ed.hover || ed.sel;
    if (dang && pv.camera && ed.diem[dang.k]) {            // quạt tầm nhìn của điểm / hướng đang chọn
        const [x, y] = qTamO(ed.diem[dang.k].i, ed.diem[dang.k].j);
        const hs = dang.h !== null && dang.h !== undefined ? [dang.h] : ed.diem[dang.k].huong;
        ctx.fillStyle = TH.cone; ctx.strokeStyle = TH.coneEdge; ctx.lineWidth = 1;
        hs.forEach((h) => {
            const p = qQuat(pv.camera, x, y, h);
            ctx.beginPath();
            p.forEach((q, t) => { const c = mmToCanvas(q[0], q[1]); if (t) ctx.lineTo(c[0], c[1]); else ctx.moveTo(c[0], c[1]); });
            ctx.closePath(); ctx.fill(); ctx.stroke();
        });
    }
    if (ed.diem.length > 1) {                              // đường đi giữa các điểm (khép về điểm đầu)
        ctx.strokeStyle = TH.scan; ctx.lineWidth = QS_VE.duong; ctx.setLineDash([6, 4]);
        ctx.beginPath();
        ed.diem.concat([ed.diem[0]]).forEach((p, t) => {
            const c = mmToCanvas(...qTamO(p.i, p.j));
            if (t) ctx.lineTo(c[0], c[1]); else ctx.moveTo(c[0], c[1]);
        });
        ctx.stroke();
        ctx.setLineDash([]);
    }
    ed.diem.forEach((p, k) => {                            // điểm đánh số + mũi tên hướng
        const [cx, cy] = mmToCanvas(...qTamO(p.i, p.j));
        const chon = ed.sel && ed.sel.k === k, sai = ((pv.loi_diem && pv.loi_diem[String(k)]) || []).length > 0;
        ctx.strokeStyle = TH.scan; ctx.lineWidth = 2;
        p.huong.forEach((h) => {
            const r = h * Math.PI / 180;
            ctx.lineWidth = chon && ed.sel.h === h ? 4 : 2;
            ctx.beginPath(); ctx.moveTo(cx, cy);
            ctx.lineTo(cx + QS_VE.huong * Math.cos(r), cy - QS_VE.huong * Math.sin(r));
            ctx.stroke();
        });
        ctx.beginPath(); ctx.arc(cx, cy, QS_VE.diem, 0, Math.PI * 2);
        ctx.fillStyle = sai ? TH.bad : TH.scan;
        ctx.fill();
        if (chon) { ctx.strokeStyle = themeTextOn(TH.bg); ctx.lineWidth = 2; ctx.stroke(); }
        ctx.fillStyle = themeTextOn(sai ? TH.bad : TH.scan);
        ctx.font = `bold ${QS_VE.diem + 2}px monospace`;
        ctx.textAlign = "center"; ctx.textBaseline = "middle";
        ctx.fillText(String(k), cx, cy);
    });
    ctx.restore();
}

// điểm dò gần con trỏ nhất (trong bán kính bấm) -> {k, h} | null
function qLoTrungDiem(px, py) {
    if (!qLoVeDuoc()) return null;
    const ed = qEdHienTai;
    for (let k = 0; k < ed.diem.length; k++) {
        const [cx, cy] = mmToCanvas(...qTamO(ed.diem[k].i, ed.diem[k].j));
        if (Math.hypot(px - cx, py - cy) <= QS_VE.diem + 4) return { k, h: null };
    }
    return null;
}

// map.js gọi khi bấm chuột trái; true = đã nhận (không chọn / vẽ hình)
function qLoDown(e) {
    if (!qLoVeDuoc()) return false;
    const ed = qEdHienTai;
    if (ed.chon) {
        const [mx, my] = canvasToMm(e.offsetX, e.offsetY);
        const [i, j] = qOTu(mx, my);
        ed.chonO(i, j);
        return true;
    }
    const t = qLoTrungDiem(e.offsetX, e.offsetY);
    if (!t) return false;
    ed.sel = t;
    ed.ve();
    return true;
}

// map.js gọi khi rê chuột: hiện quạt tầm nhìn của điểm dưới con trỏ
function qLoDi(e) {
    if (!qLoVeDuoc()) return;
    const ed = qEdHienTai, t = qLoTrungDiem(e.offsetX, e.offsetY);
    if (t) {
        if (!ed.hoverVe || !ed.hover || ed.hover.k !== t.k) { ed.hover = t; ed.hoverVe = true; qLoVe(); }
        return;
    }
    if (ed.hoverVe) { ed.hover = null; ed.hoverVe = false; qLoVe(); }      // rê khỏi điểm: chỉ xoá cái do bản đồ đặt
}
