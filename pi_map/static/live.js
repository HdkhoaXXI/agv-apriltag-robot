"use strict";
// ===== Xe chạy LIVE trên bản đồ (nguồn: /api/live/stream, SSE: gói đầy đủ 5 Hz + sự kiện `mau` ~20 Hz) =====
// Dữ liệu CHỈ đến từ các khung ESP tự phát ($ODO, $STA, $EVT, $CSV, $PWR) – file này không gửi gì tới ESP
// (lệnh điều khiển nằm riêng ở ctl.js).
// Phần không vẽ được vì khung tự phát không có: ĐƯỜNG ĐI đầy đủ ($PATH chỉ trả lời lệnh GET,PATH)
// và khoảng cách ToF ($SNS chưa hiện thực) – xem pi_map/README.md.

let live = null;            // ảnh chụp gần nhất của /api/live
let liveCam = null;         // /api/live/cam: extrinsic + FOV
let trailS = 20;            // vệt N giây gần nhất (chỉnh được)
let showCone = true, showPredict = true, showPath = true, showFix = true, showScanR = false;
let liveSrc = null, livePollTimer = null, liveStarted = false;

// ===== Nhận dữ liệu =====
// kèm mã của tab: máy chủ biết luồng này của ai (quyền điều khiển, quyen_id.js)
function liveUrl(base) {
    return base + "?trail_s=" + encodeURIComponent(trailS)
        + (typeof muotBo !== "undefined" && muotBo.n !== null ? "&mau=" + muotBo.n : "")       // chỉ lấy mẫu $ODO chưa có
        + (typeof quyenTrang === "string" ? `&cid=${encodeURIComponent(ctlCid)}&trang=${quyenTrang}` : "");
}

function startLive() {
    if (liveStarted) return;                  // map.js gọi lúc khởi tạo; DOMContentLoaded gọi dự phòng
    liveStarted = true;
    fetch("/api/live/cam").then(r => r.json()).then(d => { liveCam = d; }).catch(() => {});
    openSse();
}

function openSse() {
    if (liveSrc) { liveSrc.close(); liveSrc = null; }
    if (!window.EventSource) { startPoll(); return; }
    liveSrc = new EventSource(liveUrl("/api/live/stream"));
    liveSrc.onmessage = ev => { onLive(JSON.parse(ev.data)); };
    // mẫu vị trí riêng: CHỈ vào bộ đệm hình vẽ, không đụng chữ, nút hay `live`
    if (typeof muotOnMau === "function") liveSrc.addEventListener("mau", ev => { muotOnMau(JSON.parse(ev.data)); });
    liveSrc.onerror = () => {                 // SSE đứt: thử lại sau 2 s, đồng thời poll để không chết trang
        if (liveSrc) { liveSrc.close(); liveSrc = null; }
        if (typeof muotMatMau === "function") muotMatMau(muotBo);
        startPoll();
        setTimeout(openSse, 2000);
    };
}

function startPoll() {
    if (livePollTimer) return;
    livePollTimer = setInterval(async () => {
        try { onLive(await (await fetch(liveUrl("/api/live"))).json()); } catch (e) {}
    }, 200);
}

function stopPoll() { if (livePollTimer) { clearInterval(livePollTimer); livePollTimer = null; } }

function onLive(d) {
    live = d;
    if (liveSrc) stopPoll();                  // SSE đã chạy lại thì thôi poll
    updateLiveUi();
    if (typeof quyenNhan === "function") quyenNhan(d.quyen);   // quyền điều khiển (quyen.js)
    if (typeof ctlOnLive === "function") ctlOnLive(d);   // thẻ Điều khiển (ctl.js)
    if (typeof tkOnLive === "function") tkOnLive(d);     // mục Thiết kế: khoá "Cập nhật map" (map.js)
    if (typeof vatOnLive === "function") vatOnLive(d);   // ô vật cản tự phát hiện (shapes.js)
    if (typeof tagOnLive === "function") tagOnLive(d);   // thẻ Tag: khoá khi xe đang chạy (tags.js)
    if (typeof muotOnLive === "function") { muotOnLive(d); return; }     // vẽ + "Theo xe" theo vị trí nội suy (muot.js)
    if (typeof followTick === "function") followTick();
    draw();
}

// ===== Thanh trạng thái + danh sách sự kiện =====
// Ghi chữ / lớp CHỈ KHI KHÁC: gói live tới 5 lần/giây, ghi lại y hệt vẫn bắt trình duyệt tô lại cả trang làm hình xe khựng.
function liveGhi(el, chu, lop) {
    if (el.textContent !== chu) el.textContent = chu;
    if (lop !== undefined && el.className !== lop) el.className = lop;
}

function updateLiveUi() {
    if (!live) return;
    const sta = live.sta || {}, link = live.link || {}, al = live.agv_link || {};
    const age = live.frame_age_s;
    // Trạng thái liên kết CHỈ theo TUỔI KHUNG LIVE (> 1 s = mất) – KHÔNG lấy từ status.json
    // (sửa 2026-11-22: băng đỏ "Mất kết nối ESP!" hiện cả khi khung giả lập vẫn tới).
    const ls = viewLinkState(age, SIM_MODE || link.mode === "sim");
    const set = (id, txt, cls) => {
        const el = document.getElementById(id);
        if (!el) return;
        liveGhi(el, txt, cls || "");
    };
    set("live-mode", (sta.mode || "—") + (live.pause_why ? " (" + live.pause_why + ")" : "")
        + (live.phase && sta.mode === "RUN" ? " · " + live.phase : ""),
        sta.mode === "RUN" ? "ok" : (sta.mode === "PAUSE" || sta.mode === "FAULT" ? "bad" : ""));
    if (typeof pinVe === "function") pinVe(live);       // pin ở thanh trên, thanh dưới, dải đỏ (pin.js)
    set("live-tof", "ToF —", "mo");           // không có trong khung tự phát
    set("live-age", age === null ? "chưa có khung" : "khung " + age.toFixed(1) + " s",
        age === null || age > 1.0 ? "bad" : "ok");
    set("live-clients", "client " + (al.clients === undefined || al.clients === null ? "—" : al.clients));
    const pose = live.pose;
    set("live-pose", pose ? `x ${pose.x_mm.toFixed(0)} y ${pose.y_mm.toFixed(0)} mm θ ${(pose.th_mrad / 1000 * 180 / Math.PI).toFixed(1)}°` : "pose —");
    const tags = live.tags_du_doan;
    set("live-tags", tags ? ("tag dự đoán: " + (tags.ids.length ? tags.ids.join(", ") +
        (tags.sig_mm !== null ? ` (±${tags.sig_mm} mm)` : "") : "không thấy")) : "tag dự đoán: —",
        tags && tags.ids.length ? (tags.du_tin_cay ? "ok" : "") : "mo");

    const lost = document.getElementById("live-lost");
    if (lost) {
        liveGhi(lost, ls.mat ? ("MẤT LIÊN KẾT: " + ls.text + (link.loi ? " – " + link.loi : "")) : "", ls.mat ? "" : "hidden");
    }
    const pill = document.getElementById("top-link");
    if (pill) {
        liveGhi(pill, ls.text + (SIM_MODE || link.mode === "sim" ? "" : " · " + (link.n_lines || 0) + " dòng"), "pill " + ls.cls);
    }
    const tm = document.getElementById("top-mode");
    if (tm) {
        const md = sta.mode || "—";
        liveGhi(tm, md + (live.pause_why ? " (" + live.pause_why + ")" : ""),
                "mode" + ({ RUN: " m-run", PAUSE: " m-pause", FAULT: " m-fault", DONE: " m-done" }[md] || ""));
    }
    // CAUTION: xe sát ô vật cản tự động (máy chủ xét). Mất khung thì không biết xe ở đâu: ẩn.
    const ca = document.getElementById("top-caution");
    if (ca) {
        const o = ls.mat ? null : live.caution;
        const chu = o ? `Xe đang sát ô vật cản tự động (${o[0]}, ${o[1]})` : "";
        if (ca.hidden !== !o) ca.hidden = !o;
        if (ca.title !== chu) ca.title = chu;
        const tb = document.getElementById("topbar"), lop = o ? "co-caution" : "";
        if (tb.className !== lop) tb.className = lop;
    }

    renderEvents();
}

// Một danh sách chung, mới nhất trước: sự kiện của máy chủ + trả lời của ESP cho lệnh của trang này (ctl.js).
function renderEvents() {
    const ul = document.getElementById("live-events");
    if (!ul) return;
    const ds = ((live && live.events) || []).slice();
    if (typeof ctlReplies !== "undefined")
        for (const r of ctlReplies)
            ds.push({ age_s: Math.max(0, (Date.now() - r.t) / 1000), text: r.text, bad: r.bad });
    ds.sort((a, b) => a.age_s - b.age_s);
    ul.innerHTML = "";
    for (const e of ds) {
        const li = document.createElement("li");
        li.className = e.bad ? "bad" : "";
        li.textContent = `${e.age_s.toFixed(1)}s  ${e.text}`;
        li.title = e.text;
        ul.appendChild(li);
    }
}

// ===== Vẽ =====
function cellCenterMm(i, j) {
    if (!mapData || !mapData.grid) return null;
    const c = mapData.grid.cell_mm;               // (i, j) theo lưới Pi: gốc cố định, không theo mép bản đồ
    return [KHUNG_FW.x_min_mm + i * c + c / 2, KHUNG_FW.y_min_mm + j * c + c / 2];
}

// Ba phần tĩnh theo gói live + hai phần đi theo hình xe (thứ tự: veBuoc của map.js)
const liveCo = () => !!live && !!mapData;
function drawLiveDuoi() { if (liveCo() && showPath) drawLivePath(); }
function drawLiveGiua() {
    if (liveCo() && showFix) drawLiveFixes();
    if (liveCo() && showPredict) drawPredictedTags();
}
function drawLiveXe() { if (liveCo() && showVehicle && live.pose) drawLiveVehicle(); }

// Hình xe (menu của ô "Xe"): hệ xe, gốc = tâm trục, +x = mũi xe, mm. "tron" = hình tròn bán kính 80 mm như cũ.
const XE_DIEM_MD = [[143, 100], [143, -100], [-80, -100], [-80, 100]];   // đa giác mặc định (nút "Về mặc định")
const XE = { hinh: "tron", mau: "", alpha: 1, truoc: 143, sau: 80, rong: 200, bo: 20,
             diem: XE_DIEM_MD.map(p => p.slice()) };

// "x,y; x,y; …" → danh sách điểm; null nếu dưới 3 điểm, không phải số hoặc quá ±1000 mm
function xeDocDiem(chuoi) {
    const ra = String(chuoi).split(";").map(s => s.trim()).filter(s => s).map(s => {
        const p = s.split(",");
        return p.length === 2 && p.every(v => v.trim() !== "") ? [Number(p[0]), Number(p[1])] : [NaN, NaN];
    });
    return ra.length >= 3 && ra.every(p => p.every(v => Math.abs(v) <= 1000)) ? ra : null;
}

// đường bao xe trong ngữ cảnh đã dời tới tâm trục và xoay theo θ (canvas y hướng xuống)
function xeDuong() {
    ctx.beginPath();
    if (XE.hinh === "da_giac") {
        XE.diem.forEach((p, k) => {
            if (k) ctx.lineTo(p[0] * scale, -p[1] * scale); else ctx.moveTo(p[0] * scale, -p[1] * scale);
        });
        ctx.closePath();
    } else if (XE.hinh === "chu_nhat") {
        const x0 = -XE.sau * scale, x1 = XE.truoc * scale, y1 = XE.rong * scale / 2, y0 = -y1;
        const r = Math.max(0, Math.min(XE.bo * scale, (x1 - x0) / 2, y1));
        ctx.moveTo(x0 + r, y0);
        ctx.arcTo(x1, y0, x1, y1, r); ctx.arcTo(x1, y1, x0, y1, r);
        ctx.arcTo(x0, y1, x0, y0, r); ctx.arcTo(x0, y0, x1, y0, r);
        ctx.closePath();
    } else ctx.arc(0, 0, Math.max(6, 80 * scale), 0, Math.PI * 2);
}

// bán kính (px) hình tròn quanh tâm trục phủ hết thân xe + nét viền
function xeBanKinh() {
    const mm = XE.hinh === "da_giac" ? Math.max(...XE.diem.map(p => Math.hypot(p[0], p[1])))
        : XE.hinh === "chu_nhat" ? Math.hypot(Math.max(XE.truoc, XE.sau), XE.rong / 2) : 80;
    return Math.max(6, mm * scale) + 2;
}

function drawLiveVehicle() {
    const p = xeOday();
    const th = p.th_mrad / 1000.0;
    const [cx, cy] = mmToCanvas(p.x_mm, p.y_mm);
    const cu = (live.frame_age_s !== null && live.frame_age_s <= 1.0);

    if (showCone && NON.that.hien) drawCamCone(p, "that");      // toạ độ bản đồ: vẽ trước khi xoay theo xe

    ctx.save();
    ctx.translate(cx, cy);
    ctx.rotate(-th);                          // canvas y hướng xuống
    xeDuong();
    // số liệu cũ: luôn xám; màu chọn riêng: nền nhạt hơn viền
    const rieng = cu && XE.mau;
    ctx.globalAlpha = XE.alpha * (rieng ? .6 : 1);
    ctx.fillStyle = rieng ? XE.mau : (cu ? TH.car : TH.old);
    ctx.fill();
    ctx.globalAlpha = XE.alpha;
    ctx.strokeStyle = rieng ? XE.mau : (cu ? TH.carEdge : TH.oldEdge); ctx.lineWidth = 1.5; ctx.stroke();
    ctx.restore();
}

// Nón nhìn cắt tại tường của bản đồ ĐANG DÙNG (máy chủ giữ), không theo bản đang xem hay bản nháp.
function wallBox() {
    return (typeof tkDung === "object" && tkDung && tkDung.tuong && tuongCua(tkDung)) || TUONG_MAC_DINH;
}

// Nón tầm nhìn camera: từ tâm camera (extrinsic x_m, y_m trong hệ xe, yaw) mở đúng FOV ngang của file
// hiệu chuẩn, hai tia biên kéo tới tường (geomCone). Chưa có /api/live/cam thì không vẽ.
// Kiểu (menu của ô "Nón xe", lotrinh_ve.js lưu): that = tại pose xe thật · pose = tại pose đang nhập (vitri.js).
// dam / nhat = quạt thoát được / không phạm luật, mui = mũi tên hướng thoát (thoat_bien.js vẽ).
// mau "" / alpha null = theo giao diện. Dòng nào không có một thuộc tính thì menu cũng không có ô đó.
const NON = { that: { hien: true, mau: "", alpha: null, net: "lien" }, pose: { hien: true, mau: "", alpha: null, net: "dut" },
    dam: { hien: true, mau: "", alpha: null, net: "khong" }, nhat: { hien: true, mau: "", alpha: null, net: "khong" },
    mui: { hien: true, mau: "", net: "lien" } };
const NON_QUAT_ALPHA = { dam: .35, nhat: .15 };
const nonLaQuat = k => k !== "that" && k !== "pose";
const nonNen = k => (nonLaQuat(k) ? TH.ok : k === "pose" ? TH.conePose : TH.cone);
const nonVien = k => (NON[k].mau ? themeHex(NON[k].mau) : nonLaQuat(k) ? TH.ok : k === "pose" ? TH.conePoseEdge : TH.coneEdge);
const nonAlphaMd = k => NON_QUAT_ALPHA[k] || (themeParseColor(nonNen(k)) || [0, 0, 0, 1])[3];
const nonAlpha = k => (NON[k].alpha === null ? nonAlphaMd(k) : NON[k].alpha);

// đường bao nón của camera khi xe ở pose `p` (mm); null = chưa biết camera, hoặc camera ngoài khung phòng
function nonDaGiac(p) {
    const cam = liveCam;
    if (!cam || !(cam.fov_x_deg > 0)) return null;
    const th = p.th_mrad / 1000.0, c = Math.cos(th), s = Math.sin(th);
    const mx = (cam.x_m || 0) * 1000, my = (cam.y_m || 0) * 1000;
    return geomCone([p.x_mm + mx * c - my * s, p.y_mm + mx * s + my * c],
        th + (cam.yaw_deg || 0) * Math.PI / 180, cam.fov_x_deg / 2 * Math.PI / 180, wallBox());
}

function drawCamCone(p, k) {
    k = k || "that";
    const poly = nonDaGiac(p);
    if (!poly) return;
    ctx.save();
    ctx.beginPath();
    poly.forEach((q, n) => {
        const [x, y] = mmToCanvas(q[0], q[1]);
        if (n) ctx.lineTo(x, y); else ctx.moveTo(x, y);
    });
    ctx.closePath();
    ctx.globalAlpha = nonAlpha(k);
    ctx.fillStyle = themeHex(NON[k].mau || nonNen(k)); ctx.fill();
    ctx.globalAlpha = 1;
    ctx.setLineDash(layerDash(NON[k].net, 2));
    ctx.strokeStyle = nonVien(k); ctx.lineWidth = k === "pose" ? 1.5 : 1; ctx.stroke();
    ctx.restore();
}

// Pose ĐANG NHẬP (chưa đặt) {x_mm, y_mm, th_deg}: nón + khung xe mờ, có vạch chỉ mũi xe (hình tròn không thấy hướng)
function drawNonPose(p) {
    if (!showCone || !NON.pose.hien) return;
    const th = p.th_deg * Math.PI / 180, [cx, cy] = mmToCanvas(p.x_mm, p.y_mm), dai = Math.max(16, 200 * scale);
    drawCamCone({ x_mm: p.x_mm, y_mm: p.y_mm, th_mrad: th * 1000 }, "pose");
    ctx.save();
    ctx.translate(cx, cy);
    ctx.rotate(-th);
    ctx.strokeStyle = ctx.fillStyle = nonVien("pose");
    ctx.lineWidth = 1.5;
    ctx.setLineDash(layerDash(NON.pose.net, 1.5));
    xeDuong();
    ctx.globalAlpha = .25; ctx.fill();
    ctx.globalAlpha = 1; ctx.stroke();
    ctx.setLineDash([]);
    ctx.beginPath(); ctx.moveTo(0, 0); ctx.lineTo(dai, 0);
    ctx.moveTo(dai - 6, -4); ctx.lineTo(dai, 0); ctx.lineTo(dai - 6, 4); ctx.stroke();
    ctx.restore();
}

// Tag DỰ ĐOÁN thấy được tại pose hiện tại (tái dùng localize.predict qua /api/live).
// Vòng "Phạm vi quét tag": tâm = tâm xe đang hiện (lớp Xe), bán kính = ô "Phạm vi quét" của thẻ Điều khiển do máy chủ
// báo (live.ctl.quet_r.r_m, không viết cứng), hoặc số đang gõ dở trong ô (chỉ xem trước, ctlQuetRXem của ctl.js).
// Vẽ TRƯỚC tag (map.js draw) nên nằm dưới tag và nhãn tag.
function quetVong() {
    const q = typeof ctlInfo !== "undefined" && ctlInfo ? ctlInfo.quet_r : null;
    const r = q ? Number(ctlQuetRXem()) : NaN;
    if (!showScanR || !showVehicle || !live || !live.pose || !(r > 0)) {
        quetCoBo();                           // vòng đang ẩn: lần hiện sau vẽ ngay đúng cỡ
        return null;
    }
    const p = xeOday();
    return { x_mm: p.x_mm, y_mm: p.y_mm, r_mm: quetCoToi(r * 1000) };
}

// Co giãn vòng: chỉ vẽ lại khi bán kính còn đổi, tới nơi thì dừng hẳn.
const QUET_CO_MS = 250;
let quetCo = null;                            // { r, tu, dich (mm), t0, raf }; raf = 0: đang đứng yên

function quetCoNgay() {
    if (typeof requestAnimationFrame !== "function") return true;
    try { return !!window.matchMedia("(prefers-reduced-motion: reduce)").matches; } catch (e) { return false; }
}

function quetCoBo() {
    if (quetCo && quetCo.raf) cancelAnimationFrame(quetCo.raf);
    quetCo = null;
}

// đặt đích mới (mm), trả bán kính cần vẽ LÚC NÀY; đổi đích giữa chừng thì đi tiếp từ bán kính đang hiện
function quetCoToi(dich) {
    if (quetCo && quetCo.dich === dich) return quetCo.r;
    if (!quetCo || quetCoNgay()) {
        quetCoBo();
        quetCo = { r: dich, tu: dich, dich, t0: 0, raf: 0 };
        return dich;
    }
    quetCo.tu = quetCo.r;
    quetCo.dich = dich;
    quetCo.t0 = performance.now();
    if (!quetCo.raf) quetCo.raf = requestAnimationFrame(quetCoBuoc);
    return quetCo.r;
}

function quetCoBuoc() {
    const q = quetCo;
    if (!q) return;
    const k = Math.min(1, Math.max(0, (performance.now() - q.t0) / QUET_CO_MS));
    q.r = k >= 1 ? q.dich : q.tu + (q.dich - q.tu) * (1 - Math.pow(1 - k, 3));      // chậm dần ở cuối
    q.raf = k >= 1 ? 0 : requestAnimationFrame(quetCoBuoc);
    draw();
}

function drawQuetVong() {
    const v = quetVong();
    if (!v) return;
    const [cx, cy] = mmToCanvas(v.x_mm, v.y_mm);
    const r = sanPx(v.r_mm * 2) / 2;
    ctx.save();
    ctx.beginPath(); ctx.arc(cx, cy, r, 0, Math.PI * 2);
    ctx.strokeStyle = TH.scan; ctx.lineWidth = 1.5; ctx.setLineDash([8, 6]); ctx.stroke();
    ctx.restore();
}

// nhãn "1,2 m · chưa đặt" cạnh vòng khi số trong ô khác số đang dùng; không ra ngoài khung bản đồ
function drawQuetNhan() {
    const v = quetVong(), chu = v ? ctlQuetRNhan() : "";
    if (!chu) return;
    const [cx, cy] = mmToCanvas(v.x_mm, v.y_mm), r = sanPx(v.r_mm * 2) / 2, cao = 20;
    ctx.save();
    ctx.font = "bold 12px system-ui, sans-serif";
    const rong = Math.ceil(ctx.measureText(chu).width) + 12;
    const x = Math.max(2, Math.min(view.w - rong - 2, cx + r * Math.SQRT1_2 + 6));
    const y = Math.max(2, Math.min(view.h - cao - 2, cy - r * Math.SQRT1_2 - cao));
    ctx.fillStyle = TH.scan;
    ctx.fillRect(x, y, rong, cao);
    ctx.fillStyle = themeTextOn(TH.scan);
    ctx.textAlign = "center"; ctx.textBaseline = "middle";
    ctx.fillText(chu, x + rong / 2, y + cao / 2);
    ctx.restore();
}

// tag có tâm (mm sàn) nằm trong vòng quét -> drawTags viền đậm hơn
function quetTrong(x_mm, y_mm) {
    const v = quetVong();
    return !!v && Math.hypot(x_mm - v.x_mm, y_mm - v.y_mm) <= v.r_mm;
}

function drawPredictedTags() {
    const t = live.tags_du_doan;
    if (t) veVongTag(t.ids, TAG_VONG_DOAN, t.du_tin_cay ? TH.predOk : TH.pred, 0);
}

// Khung quanh thanh tag, cách thanh [phần cạnh ô, px tối thiểu]: đang chọn < dự đoán < pose đang nhập
const TAG_VONG_CHON = [0.10, 3], TAG_VONG_DOAN = [0.20, 6], TAG_VONG_POSE = [0.36, 10];
const tagVongLe = v => Math.max(v[1], v[0] * tagOMm() * scale);

// khung nét đứt quanh thanh của các tag `ids`; `nen` > 0 = tô thêm nền
function veVongTag(ids, vong, mau, nen) {
    if (!ids || !ids.length || !mapData.tags) return;
    for (const tg of mapData.tags) {
        if (ids.indexOf(tg.id) < 0) continue;
        const le = tagVongLe(vong), net = Math.max(1, Math.min(2.5, le / 3));
        ctx.save();
        ctx.lineJoin = "round";
        tagDuongVien(tagHinh(tg), le);
        ctx.strokeStyle = ctx.fillStyle = mau;
        if (nen) { ctx.globalAlpha = nen; ctx.fill(); ctx.globalAlpha = 1; }
        ctx.lineWidth = net; ctx.setLineDash([2 * net, 1.6 * net]); ctx.stroke();
        ctx.restore();
    }
}

// Node ĐÃ QUA ($EVT,NODE – ô lưới) và đích node hiện tại ($CSV,NAV). Đích CUỐI: lớp "Vị trí" (lotrinh_ve.js).
function drawLivePath() {
    const nodes = live.nodes || [];
    ctx.save();
    for (const n of nodes) {
        if (n.i === null || n.j === null || n.i === undefined) continue;
        const c = cellCenterMm(n.i, n.j);
        if (!c) continue;
        const [cx, cy] = mmToCanvas(c[0], c[1]);
        ctx.beginPath(); ctx.arc(cx, cy, sanPx(48) / 2, 0, Math.PI * 2);
        ctx.fillStyle = TH.node; ctx.fill();
        ctx.strokeStyle = TH.nodeEdge; ctx.lineWidth = 1; ctx.stroke();
        if (scale > 0.1) {
            ctx.fillStyle = TH.nodeEdge; ctx.font = `${Math.max(9, 45 * scale)}px monospace`; ctx.textAlign = "left";
            ctx.fillText(`${n.idx}`, cx + sanPx(48) / 2, cy - sanPx(48) / 2);
        }
    }
    const tg = live.target;
    if (tg) {
        const [cx, cy] = mmToCanvas(tg.x_mm, tg.y_mm);
        const s = sanPx(80) / 2;
        ctx.strokeStyle = TH.target; ctx.lineWidth = 2;
        ctx.beginPath(); ctx.moveTo(cx - s, cy); ctx.lineTo(cx + s, cy);
        ctx.moveTo(cx, cy - s); ctx.lineTo(cx, cy + s); ctx.stroke();
    }
    ctx.restore();
}

// đoạn nối xe → đích node hiện tại
const liveNoiCo = () => liveCo() && showPath && !!live.target && !!live.pose;
function drawLiveNoi() {
    if (!liveNoiCo()) return;
    const p = xeOday(), [px, py] = mmToCanvas(p.x_mm, p.y_mm), [cx, cy] = mmToCanvas(live.target.x_mm, live.target.y_mm);
    ctx.save();
    ctx.setLineDash([6, 5]); ctx.strokeStyle = TH.target; ctx.globalAlpha = 0.5; ctx.lineWidth = 1.5;
    ctx.beginPath(); ctx.moveTo(px, py); ctx.lineTo(cx, cy); ctx.stroke();
    ctx.restore();
}

// Biểu tượng một vị trí (lớp "Vị trí"): `co` = nửa cỡ theo px màn hình (người gọi đổi từ mm bằng sanPx); (x, y) là đúng điểm được đánh dấu.
function drawMoc(hinh, x, y, co, mau, day) {
    ctx.strokeStyle = mau; ctx.fillStyle = mau; ctx.lineWidth = day || Math.max(1, co / 4); ctx.setLineDash([]);
    const duong = (ds, kin) => {
        ctx.beginPath();
        ds.forEach((p, k) => { if (k) ctx.lineTo(x + p[0] * co, y + p[1] * co); else ctx.moveTo(x + p[0] * co, y + p[1] * co); });
        if (kin) ctx.closePath();
        ctx.stroke();
    };
    if (hinh === "vuong") duong([[-1, -1], [1, -1], [1, 1], [-1, 1], [-1, -1]], true);
    else if (hinh === "tam_giac") duong([[0, -1.2], [1.1, .8], [-1.1, .8], [0, -1.2]], true);
    else if (hinh === "chu_thap") { duong([[-1.2, 0], [1.2, 0]]); duong([[0, -1.2], [0, 1.2]]); }
    else if (hinh === "ghim") {                       // mũi nhọn đặt đúng điểm, đầu tròn phía trên
        duong([[0, 0], [-.6, -1.4]]); duong([[0, 0], [.6, -1.4]]);
        ctx.beginPath(); ctx.arc(x, y - 1.8 * co, .75 * co, 0, Math.PI * 2); ctx.fill();
    } else if (hinh === "co") {                       // gốc cột cờ đặt đúng điểm
        if (!drawIcon(ctx, "i-flag", x + co * .8, y - co * 1.1, co * 3, mau))
            duong([[0, 0], [0, -2.2], [1.4, -1.7], [0, -1.2]]);
    } else { ctx.beginPath(); ctx.arc(x, y, co, 0, Math.PI * 2); ctx.stroke(); }
}

function fixColor(kind) {
    return { SET: TH.fixSet, BLEND: TH.fixBlend, HOLD: TH.fixHold, JUMP: TH.fixJump }[kind] || TH.fg;
}

// $EVT,POSE_FIX / POSE_JUMP: chấm tại chỗ sửa + mũi tên dx/dy. Lệch nhỏ thì phóng ×6 cho thấy được; từ
// FIX_ZOOM_BELOW_MM trở lên (vd nhấc xe đặt chỗ khác) vẽ đúng tỉ lệ thật để mũi tên dừng ở vị trí mới.
const FIX_ZOOM_BELOW_MM = 100, FIX_ZOOM = 6;

function drawLiveFixes() {
    for (const f of (live.fixes || [])) {
        if (f.x_mm === null || f.x_mm === undefined) continue;
        const col = fixColor(f.kind);
        const [cx, cy] = mmToCanvas(f.x_mm, f.y_mm);
        const K = Math.hypot(f.dx_mm || 0, f.dy_mm || 0) < FIX_ZOOM_BELOW_MM ? FIX_ZOOM : 1;
        const [ex, ey] = mmToCanvas(f.x_mm + (f.dx_mm || 0) * K, f.y_mm + (f.dy_mm || 0) * K);
        ctx.save();
        ctx.globalAlpha = Math.max(0.25, 1 - Math.round(f.age_s / 3) / 20);        // mờ dần từng nấc 3 s: ảnh lớp giữ được giữa hai nấc
        ctx.fillStyle = col;
        ctx.beginPath(); ctx.arc(cx, cy, sanPx(32) / 2, 0, Math.PI * 2); ctx.fill();
        ctx.strokeStyle = col; ctx.lineWidth = 1.5;
        ctx.beginPath(); ctx.moveTo(cx, cy); ctx.lineTo(ex, ey); ctx.stroke();
        // ĐẦU MŨI TÊN: biểu tượng "i-arrow-head" của sprite, xoay theo hướng sửa pose
        const a = Math.atan2(ey - cy, ex - cx), dau = sanPx(60), h = dau / 2;
        if (!drawIcon(ctx, "i-arrow-head", ex, ey, dau, col, a)) {
            ctx.beginPath(); ctx.moveTo(ex, ey);
            ctx.lineTo(ex - h * Math.cos(a - 0.4), ey - h * Math.sin(a - 0.4));
            ctx.lineTo(ex - h * Math.cos(a + 0.4), ey - h * Math.sin(a + 0.4));
            ctx.closePath(); ctx.fill();
        }
        ctx.restore();
    }
}

// ===== Điều khiển =====
document.addEventListener("DOMContentLoaded", () => {
    startLive();
    const tin = document.getElementById("trail-s");
    if (tin) tin.addEventListener("change", () => {
        trailS = Math.max(0, Math.min(300, parseFloat(tin.value) || 0));
        if (liveSrc) openSse();               // mở lại SSE với trail_s mới
    });
    // Lớp "Quỹ đạo xe", nút "Xoá": xoá đường đang hiển thị CẢ Ở MÁY CHỦ (tải lại trang không hiện lại).
    const btn = document.getElementById("btn-trail-clear");
    if (btn) btn.addEventListener("click", async () => {
        if (LT.xc.che === "lo") {
            vetDiem = []; vetLan = 0; vetTu = 0;
            await fetch("/api/track", { method: "DELETE" });
        } else if (LT.xc.che === "giay") {
            if (live) live.trail = [];
            await fetch("/api/live/trail", { method: "DELETE" });
        }
        draw();
    });
    const bind = (id, fn) => {
        const el = document.getElementById(id);
        if (el) el.addEventListener("change", e => { fn(e.target.checked); draw(); });
    };
    bind("show-cone", v => { showCone = v; });
    bind("show-predict", v => { showPredict = v; if (typeof vttTagHoi === "function") vttTagHoi(); });
    bind("show-path", v => { showPath = v; });
    bind("show-fix", v => { showFix = v; });
    bind("show-scan-r", v => { showScanR = v; });
});
