// Kết quả PAUSE / STOP: một câu đúng sự thật + mức màu (xanh = đã dừng, không cần làm gì; vàng = kiểm tra; đỏ = KHÔNG chắc xe
// đã dừng). Chỉ mức đỏ mới khuyên ngắt công tắc pin; khung gần nhất cho thấy xe đứng yên thì không bao giờ đỏ. Không gửi gì tới xe.
"use strict";

const DB_ACK_MS = 5000;          // câu "đã xác nhận" tự ẩn
const DB_TRE_MS = 500;           // khung live tới ngay sau khi bấm có thể còn cũ hơn câu trả lời: chưa xét
const DB_STA_S = 1.0;            // $STA (200 ms một khung) cũ hơn mức này = không còn biết xe đang làm gì
const DB_BOOT_S = 5.0;
const DB_PIN = "ngắt công tắc pin";
const DB_VI = {                  // lý do $EVT,PAUSE -> [vì sao dừng, việc cần làm trước khi chạy tiếp]
    USER: ["đã PAUSE trước đó", ""], BUMP: ["chạm cản", "Gỡ khỏi vật rồi chạy tiếp."],
    TOF: ["ToF thấy vật cản", "Dọn vật rồi chạy tiếp."], BATT: ["pin cạn", "Sạc pin trước khi chạy."],
    BAT3S: ["pin 3S cạn", "Sạc pin trước khi chạy."], NOFIX: ["thiếu POSE định vị", ""],
    LINK: ["mất liên lạc với Pi", ""], BOUNDS: ["ra ngoài biên", "Đưa xe vào trong."],
    TIMEOUT: ["quá thời gian", ""], TURN: ["chỗ quá hẹp để quay", "Dời xe ra."],
    POSE_JUMP: ["định vị nhảy xa", ""], STALL_L: ["bánh trái bị kẹt", "Gỡ kẹt rồi chạy tiếp."],
    STALL_R: ["bánh phải bị kẹt", "Gỡ kẹt rồi chạy tiếp."],
    GYRO_SAT: ["gyro bão hoà", "Quay chậm hơn."],
    GYRO_BAD: ["gyro lỗi", "Định vị lại."],
    EXIT_LAW: ["tới quá gần biên", ""],
    EXIT_DIST: ["đi quá 300 mm", ""],
    EXIT_YAW: ["lệch hướng", ""]
};
const DB_TU_CHOI = {             // máy chủ / web từ chối: lệnh CHƯA tới xe
    CAM_IP: "máy này bị chặn", TAT: "điều khiển đang tắt", CAN_JSON: "yêu cầu sai dạng",
    CHE_DO_QUET: "chế độ quét chỉ nhận STOP", DANG_SCAN: "đang SCAN", KHONG_CO_QUYEN: "không có quyền", CAM: "lệnh bị chặn"
};

const dbMoi = xe => !!xe.mode && xe.age_s !== null && xe.age_s !== undefined && xe.age_s <= DB_STA_S;
// "dung" = khung gần nhất nói xe đứng yên · "chay" = RUN hoặc còn đo thấy chuyển động · "" = chưa từng có khung
function dbXe(xe) {
    if (!xe.mode) return "";
    return xe.mode === "RUN" || (dbMoi(xe) && xe.lan) ? "chay" : "dung";
}
const dbTen = xe => xe.mode === "PAUSE" && xe.why ? `PAUSE, ${xe.why}` : xe.mode;

// (tên lệnh, trả lời của máy chủ, trạng thái xe) -> { ca, muc: "xanh" | "vang" | "do", chu }. Hàm thuần.
function dungBao(ten, j, xe) {
    xe = xe || {};
    const ra = (ca, muc, chu) => ({ ca, muc, chu });
    const ma = j.ma_loi, s = dbXe(xe), khac = ten === "STOP" ? "PAUSE" : "STOP";
    const lt = j.lt_dung ? `Đã dừng lộ trình ${j.lt_dung}.` : "";              // máy chủ đã huỷ lộ trình vì lần bấm này
    if (j.ok && lt) return ra("ACK", "xanh", ten === "STOP" ? `${lt} Web đã khoá lệnh chạy.` : `${lt} Xe đã dừng.`);
    if (j.ok) return ra("ACK", "xanh", ten === "STOP" ? "Xe đã nhận STOP và dừng. Web đã khoá lệnh chạy." : "Xe đã nhận PAUSE và dừng.");

    if (xe.boot_s !== null && xe.boot_s !== undefined && xe.boot_s <= DB_BOOT_S && s !== "chay")
        return ra("BOOT", "vang", "ESP vừa khởi động lại, xe không chạy. Đặt lại POSE trước khi chạy.");

    if (ma === "STATE") {                        // chính ESP nói: không ở RUN, không có gì để PAUSE
        if (dbMoi(xe) && xe.mode === "RUN" && lt)
            return ra("STATE_RUN", "do", `Đã dừng lộ trình nhưng xe còn báo RUN – bấm STOP hoặc ${DB_PIN}.`);
        if (dbMoi(xe) && xe.mode === "RUN")
            return ra("STATE_RUN", "do", `Xe từ chối ${ten}, vẫn báo RUN – bấm ${khac}; còn chạy thì ${DB_PIN}.`);
        if (s === "chay" && xe.mode !== "RUN")
            return ra("STATE_LAN", "do", `Xe báo ${xe.mode} nhưng vẫn đang lăn – bấm STOP hoặc ${DB_PIN}.`);
        if (!dbMoi(xe) && lt) return ra("STATE_CU", "vang", `${lt} Chưa có khung trạng thái mới – nhìn lại xe.`);
        if (!dbMoi(xe)) return ra("STATE_CU", "vang", "ESP báo xe không chạy, nhưng chưa có khung trạng thái mới – nhìn lại xe.");
        if (xe.scan_nghi) return ra("STATE_SCAN", "xanh", "SCAN đang tạm dừng sẵn – không cần bấm lại.");
        if (xe.lt_chay && xe.mode !== "PAUSE")
            return ra("STATE_LT", "vang", "Xe đang đứng nhưng lộ trình còn chạy, sẽ đi tiếp – bấm STOP để dừng hẳn.");
        if (xe.mode === "PAUSE") {
            const v = DB_VI[xe.why], nhan = xe.why && xe.why !== "USER" ? ` (${xe.why})` : "";
            const dau = xe.why === "USER" ? "Xe đã PAUSE từ trước" : v ? `Xe đã dừng sẵn vì ${v[0]}${nhan}` : `Xe đã dừng sẵn${nhan}`;
            const viec = xe.huy_ne ? "Đã huỷ Tự né." : xe.can_pose ? "Đặt lại POSE để chạy tiếp." : v ? v[1] : "";
            return ra("STATE_PAUSE", "xanh", `${dau} – không cần bấm lại.${viec ? " " + viec : ""}`);
        }
        if (xe.mode === "FAULT") return ra("STATE_FAULT", "vang", "Xe đang báo lỗi (FAULT), không chạy – xem thẻ Sự kiện.");
        if (lt) return ra("STATE_HUY_LT", "xanh", `${lt} Xe đang đứng, không tự đi tiếp.`);
        return ra("STATE_YEN", "xanh", `Xe đang đứng yên (${xe.mode}), không có gì để ${ten}.`);
    }

    // Từ đây: lệnh KHÔNG được thực hiện, hoặc không rõ
    let ca, vi;
    if (DB_TU_CHOI[ma]) { ca = "TU_CHOI"; vi = `${ten} chưa gửi: ${DB_TU_CHOI[ma]}`; }
    else if (ma === "MANG") { ca = "MANG"; vi = `${ten} chưa chắc đã gửi: mất mạng tới Pi`; }
    else if (ma === "LOI_MAY_CHU") { ca = "LOI_MAY_CHU"; vi = `${ten} chưa chắc đã gửi: web lỗi`; }
    else if (ma === "KHONG_NOI") { ca = "KHONG_NOI"; vi = `${ten} chưa gửi: agv-link không chạy`; }
    else if (ma === "LOI_SOCKET") { ca = "LOI_SOCKET"; vi = `${ten} chưa rõ: đứt agv-link`; }
    else if (ma === "TIMEOUT" && xe.link === false) { ca = "LINK_DOWN"; vi = `${ten} không tới xe: agv-link mất ESP`; }
    else if (ma === "TIMEOUT") { ca = "TIMEOUT"; vi = `${ten} chưa thấy xe trả lời`; }
    else { ca = "NAK_KHAC"; vi = `Xe không nhận ${ten} (lỗi ${ma || "?"})`; }
    if (ca === "NAK_KHAC" && lt)
        return s === "dung" ? ra(ca, "vang", `${lt} Xe đang đứng yên (${dbTen(xe)}).`)
            : ra(ca, "do", `Đã dừng lộ trình, xe chưa nhận ${ten} – bấm lại hoặc ${DB_PIN}.`);
    if (s === "dung") {
        return ra(ca, "vang", dbMoi(xe) ? `${vi}. Xe đang đứng yên (${dbTen(xe)}).`
            : `${vi}. Khung cuối${xe.age_s > 0 ? ` ${Math.round(xe.age_s)} s trước` : ""}: đứng yên (${dbTen(xe)}).`);
    }
    const lam = ["KHONG_NOI", "LINK_DOWN", "MANG", "TU_CHOI"].includes(ca) ? `Chưa dừng thì ${DB_PIN}.`
        : `Bấm lại; chưa dừng thì ${DB_PIN}.`;
    return ra(ca, "do", `${vi}. ${lam}`);
}

// ---------------- hiện / ẩn
let dbDang = null;               // { ten, ca, muc, chu, nen, t0 }
let dbLive = null;               // { mode, why, age_s, lan, t } của khung live gần nhất

const dbKy = xe => !dbMoi(xe) ? "" : xe.mode + "|" + (xe.mode === "PAUSE" ? xe.why || "" : "");

function dbHien(ten, j) {
    const cu = dbLive ? Object.assign({}, dbLive, { age_s: dbLive.age_s === null ? null : dbLive.age_s + (Date.now() - dbLive.t) / 1000 }) : {};
    const xe = j.xe || cu;                       // không có câu trả lời của máy chủ: dùng khung live gần nhất của trang
    const b = Object.assign(dungBao(ten, j, xe), { ten, nen: dbKy(xe), t0: Date.now() });
    dbDang = b;
    const el = document.getElementById("dung-bao");
    document.getElementById("dung-bao-chu").textContent = b.chu;
    el.classList.remove("xanh", "vang", "do");
    el.classList.add(b.muc);
    el.hidden = false;
    if (b.ca === "ACK") setTimeout(() => { if (dbDang === b) dbAn(""); }, DB_ACK_MS);
    return b;
}

function dbAn(vi) {
    if (!dbDang) return;
    const ten = dbDang.ten;
    dbDang = null;
    document.getElementById("dung-bao").hidden = true;
    if (vi && typeof ctlGhi === "function") ctlGhi(`Ẩn thông báo ${ten}: ${vi}`, false);
}

// Trạng thái xe đổi -> câu cũ hết đúng. Mức đỏ chỉ ẩn khi xe đã được thấy là đứng yên.
function dbOnLive(d) {
    const sta = (d && d.sta) || {}, p = d && d.pose;
    dbLive = { mode: sta.mode || "", why: (d && d.pause_why) || "", age_s: sta.age_s === undefined ? null : sta.age_s, t: Date.now(),
               lan: !!(p && p.age_s <= DB_STA_S && (Math.abs(p.v_mm_s) > 10 || Math.abs(p.w_mrad_s) > 30)) };
    const b = dbDang;
    if (!b || b.ca === "ACK" || Date.now() - b.t0 < DB_TRE_MS) return;
    const ky = dbKy(dbLive);
    if (!ky || ky === b.nen && b.muc !== "do") return;
    if (b.muc === "do" && dbXe(dbLive) !== "dung") return;
    dbAn(`xe chuyển sang ${dbTen(dbLive)}`);
}

document.getElementById("dung-bao-dong").addEventListener("click", () => dbAn("người dùng bấm nút đóng"));
