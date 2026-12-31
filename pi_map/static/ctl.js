"use strict";
// ===== Thẻ "Điều khiển" (Pha 2): GOTO / GO / PAUSE / STOP; ô góc -> máy chủ gửi TURN trong lộ trình, nút "Xoay" -> TURN ngay =====
// Mỗi lệnh chỉ đi khi người dùng bấm nút; không tự gửi lại. Vùng chọn đích lấy từ máy chủ (live.ctl.o).
// Nút "Mở khoá" / "Khoá lại" (#ctl-stop) = KHOÁ LỆNH CỦA WEB, trạng thái do máy chủ giữ (live.ctl.khoa), mọi trình duyệt thấy chung:
//   LAM "Khoá lại" = web đang cho ra lệnh; bấm -> gửi STOP; ESP ACK thì máy chủ khoá (không ACK: vẫn mở, bấm lại)
//   ĐỎ  "Mở khoá"  = web đã khoá (GOTO / GO bị máy chủ từ chối); bấm -> chỉ mở khoá, KHÔNG gửi gì tới ESP
// PAUSE luôn bấm được (cặp PAUSE / STOP duy nhất: #noi-lenh, dưới bản đồ). KHÔNG liên quan cờ phiên `Agvrun` của agv-link; lệnh gõ terminal vẫn tới xe.

let ctlInfo = null;          // d.ctl của khung live gần nhất
let ctlLocked = true;
let ctlPicking = false;
// ĐÚNG MỘT ô được đánh dấu: {cell: [i, j], mode: "chon" (chờ xác nhận) | "gui" (chờ ACK) | "chay", t0}
let ctlMark = null;
let ctlPose = null;          // tư thế xe gần nhất ($ODO) của khung live
let ctlSta = null;           // $STA còn mới (null = chưa có / cũ)
let ctlPaused = false;       // $STA (còn mới) báo PAUSE -> mới bấm được GO
let ctlLoop = false;         // LOOP TOUR bật: "Chạy lộ trình" chạy lặp `ctl-vong` vòng, hoặc liên tục
const CTL_LIEN_TUC = 0;      // so_vong gửi máy chủ khi tích "Lặp liên tục"
const ctlLap = r => !!r && (r.so_vong === CTL_LIEN_TUC || r.so_vong > 1);
const ctlVong = r => `${r.vong}/${r.so_vong === CTL_LIEN_TUC ? "∞" : r.so_vong}`;
const ctlReplies = [];       // trả lời của ESP, mới nhất trước; vẽ chung danh sách sự kiện (live.js)
let ctlNoteSeen = "";
let ctlWhy = "";             // lý do của $EVT,PAUSE gần nhất

const CTL_LY_DO = {
    USER: "người dùng bấm PAUSE, hoặc pi_map tự PAUSE khi mất nhịp sống", TOF: "ToF thấy vật cản",
    BUMP: "chạm cản va chạm", BATT: "pin 1S cạn", BAT3S: "pin 3S cạn", NOFIX: "thiếu POSE định vị",
    LINK: "mất liên lạc với Pi", BOUNDS: "ra ngoài biên bản đồ", TIMEOUT: "quá thời gian",
    TURN: "chỗ này không được quay tại chỗ", POSE_JUMP: "tư thế định vị nhảy xa",
    GYRO_SAT: "gyro bão hoà lúc quay, góc không còn chắc", GYRO_BAD: "gyro lỗi lúc quay, góc không còn chắc",
    STALL_L: "bánh trái bị kẹt", STALL_R: "bánh phải bị kẹt",
    EXIT_LAW: "Ra khỏi biên: tới quá gần biên", EXIT_DIST: "Ra khỏi biên: quá 300 mm chưa ra", EXIT_YAW: "Ra khỏi biên: lệch hướng quá 10°"
};

function ctlGoNote() {
    const ly = !ctlWhy ? "không rõ (chưa nhận $EVT,PAUSE)"
        : ctlWhy + (CTL_LY_DO[ctlWhy] ? " – " + CTL_LY_DO[ctlWhy] : "");
    const r = ctlRoute;
    let chang = "";
    if (r && r.chay && r.diem[r.da_toi]) {
        const k = r.da_toi;
        chang = `\nTiếp tục chặng ${k ? ctlNhan(k - 1) : "xuất phát"} → ${ctlNhan(k)} của lộ trình.`;
    }
    return `Xe đang PAUSE, lý do: ${ly}.${chang}` + (ctlLocked ? "\nBấm Mở khoá trước." : "");
}

// Lý do "danh sách / nút đang bận" khi máy chủ CHƯA chạy lộ trình nào ("" = không phải): trang đang chờ
// người dùng trả lời hộp hỏi phòng, hoặc đang chờ máy chủ trả lời.
function ctlChoLy() {
    if (ctlRoute && ctlRoute.chay) return "";
    if (ctlChoXn) return "chờ xác nhận phòng";
    return ctlRouteSent ? "đang gửi lộ trình" : "";
}

// Trang đang XEM bản đồ khác bản đang dùng trên Pi ("" = không): khoá mọi lệnh CHẠY ở trang này.
function ctlXemKhac() {
    const d = ctlInfo && ctlInfo.map_dung;
    if (!d || typeof mapFile === "undefined" || !mapFile || mapFile === d.file) return "";
    const xem = typeof mapData !== "undefined" && mapData && mapData.name;
    return `Đang xem ${xem || mapFile}, xe đang dùng ${d.name}`;
}

function ctlMapKhacVe() {
    const t = ctlXemKhac();
    $("map-khac").hidden = !t;
    if ($("map-khac-chu").textContent !== t) $("map-khac-chu").textContent = t;
}

// Khoá mọi thao tác CHỈNH lộ trình khi xe / lộ trình đang chạy ("" = cho chỉnh).
// Gồm cả lúc PAUSE giữa lộ trình: danh sách mốc phải giữ nguyên để còn chạy tiếp.
// KHÔNG áp cho PAUSE / STOP / "Huỷ lộ trình", và không áp cho POSE / "Chạy mốc hiện tại"
// (hai thứ đó theo luật riêng của ctlPoseWhy / ctlTiepWhy).
function ctlBanWhy() {
    if (ctlRunning() && ctlRoute && ctlRoute.chay && ctlRoute.quay) return ctlPaused ? "Đang dừng dở lúc xoay" : "Xe đang xoay tại chỗ";
    if (ctlRunning()) return ctlPaused ? "Lộ trình đang dừng dở" : "Lộ trình đang chạy";
    const m = ctlSta && ctlSta.mode;
    // PAUSE mà máy chủ không còn lộ trình nào (đã "Huỷ lộ trình"): cho chỉnh lại danh sách
    if (m && m !== "PAUSE" && ["IDLE", "READY", "DONE"].indexOf(m) < 0) return `Xe đang ${m}`;
    return "";
}

// Tab này không giữ quyền điều khiển (quyen.js): chỉ xem, trừ PAUSE / STOP
function ctlXemThoi() { return typeof quyenLai === "function" && !quyenLai(); }

// Máy này chưa / không điều khiển được ("" = được), cùng điều kiện với ctlReady()
function ctlMayWhy() {
    if (!ctlInfo) return "chờ máy chủ";
    if (!ctlInfo.bat) return "điều khiển đang tắt";
    if (!ctlInfo.duoc_phep) return "máy này chỉ được xem";
    return ctlXemThoi() ? "chưa có quyền điều khiển" : "";
}

// ctlBanWhy() viết nối sau "Khoá: "; đang chờ hộp hỏi phòng / chờ máy chủ thì nói đúng việc đó
function ctlBanLy() {
    const ban = ctlBanWhy();
    return ban && (ctlChoLy() || ban[0].toLowerCase() + ban.slice(1));
}

// "Chạy từ mốc đầu": "" = bấm được. Chữ hiện nguyên văn ở dòng #ctl-run-ly ngay dưới nút.
function ctlRunWhy() {
    if (ctlMayWhy()) return "Khoá: " + ctlMayWhy();
    if (ctlXemKhac()) return "Khoá: đang xem map khác";
    if (ctlBanWhy()) return "Khoá: " + ctlBanLy();
    if (ctlLocked) return "Khoá: bấm Mở khoá";
    if (!ctlList.length) return "Khoá: chưa có mốc nào";
    if (ctlChiMoPhong()) return "Khoá: " + ctlChiMoLy();
    if (ctlInfo.giu && ctlInfo.giu.doi_pose) return "Khoá: cần POSE trước";
    const k = ctlList.findIndex(ctlNgoai);
    return k < 0 ? "" : `Khoá: mốc ${ctlNhan(k)} ngoài diện tích chạy`;
}

// "Chạy mốc hiện tại": "" = bấm được. Chữ hiện nguyên văn ở dòng #ctl-tiep-ly ngay dưới nút.
// Lộ trình đang PAUSE là lúc nút này PHẢI bấm được, nên ctlBanWhy() chỉ tính ngoài trường hợp đó.
function ctlTiepWhy() {
    if (ctlXemThoi()) return "Khoá: " + ctlMayWhy();
    if (ctlChoLy()) return "Khoá: " + ctlChoLy();
    if (ctlXemKhac()) return "Khoá: đang xem map khác";
    const dung = ctlRunning() && ctlPaused;
    if (dung && ctlInfo && ctlInfo.can_pose) return "Khoá: cần POSE trước";
    if (!dung) {
        const t = ctlInfo && ctlInfo.tien_do;
        if (ctlBanWhy()) return "Khoá: " + ctlBanLy();
        if (!t) return "Khoá: chưa có chặng dừng";
        if (!t.pose_ok) return "Khoá: cần POSE trước";
        if (ctlChiMoPhong()) return "Khoá: " + ctlChiMoLy();
    }
    if (ctlMayWhy()) return "Khoá: " + ctlMayWhy();
    return ctlLocked ? "Khoá: bấm Mở khoá" : "";
}

function ctlTiep() {
    if (ctlTiepWhy()) return;
    ctlPickSet(false);
    ctlSangTat("moc");
    ctlSend("Chạy mốc hiện tại", "tiep", { ban_do: ctlBanDo() }).then(j => {
        if (j.lo_trinh) ctlRouteUpdate(j.lo_trinh);
        ctlRender();
        ctlDraw();
    });
}

function ctlTdText() {
    const r = ctlRoute, t = ctlInfo && ctlInfo.tien_do;
    let con, tong, k;
    if (r && r.chay && !r.ngay) { k = r.da_toi; tong = r.diem.length; con = tong - k; }
    else if (t) ({ k, tong, con } = t);
    return con > 0 ? `Còn ${con}/${tong} mốc – tiếp theo: ${ctlNhan(k)}` : "";
}

// vì sao LOOP TOUR bị khoá ("" = bật được): mốc đầu phải trùng mốc cuối
function ctlLoopWhy() {
    if (ctlChiMoPhong()) return ctlChiMoLy();
    if (!ctlReady()) return "chưa điều khiển được.";
    if (ctlRunning()) return (ctlChoLy() || "đang chạy lộ trình") + ".";
    if (ctlList.length < 3) return "cần ít nhất 3 mốc, mốc cuối trùng mốc đầu.";
    const a = ctlList[0], b = ctlList[ctlList.length - 1];
    if (!ctlCung(a, b))
        return `mốc đầu ${ctlNhan(0)} ô (${a.i}, ${a.j}) khác mốc cuối ${ctlNhan(ctlList.length - 1)} ô (${b.i}, ${b.j}).`;
    return "";
}

// lý do khoá LOOP TOUR rút còn một dòng (bản đầy đủ ở tooltip)
function ctlLoopNgan(why) {
    if (why.startsWith("cần ít nhất")) return "cần ít nhất 3 mốc";
    if (why.startsWith("mốc đầu")) return "mốc cuối khác mốc đầu";
    return why.replace(/\.$/, "");
}

function ctlRenderLoop() {
    const why = ctlLoopWhy(), r = ctlRoute;
    const chay = ctlRunning();
    if (why && !chay) ctlLoop = false;                    // danh sách đổi: tắt, không tự bật lại
    const bat = chay ? !!(r && r.chay && ctlLap(r)) || (ctlRouteSent && ctlLoop) : ctlLoop;
    const b = $("ctl-loop");
    b.disabled = !!why;
    b.classList.toggle("bat", bat);
    if (b.setAttribute) b.setAttribute("aria-pressed", bat ? "true" : "false");
    $("ctl-vong-row").hidden = !bat || chay;
    // "Lặp liên tục" không bao giờ tự bật: LOOP TOUR tắt (kể cả lúc mới tải trang) thì bỏ tích
    if (!ctlLoop && !chay) $("ctl-lientuc").checked = false;
    $("ctl-vong").disabled = !!$("ctl-lientuc").checked;
    let t = why ? "Khoá: " + ctlLoopNgan(why) : bat ? "Chạy lặp: STOP / Huỷ để dừng" : "";
    if (r && r.chay && ctlLap(r)) t = `Đang chạy lặp${r.so_vong === CTL_LIEN_TUC ? " liên tục" : ""}: vòng ${ctlVong(r)}.`;
    ctlChuDoi("ctl-loop-note", t);
    $("ctl-loop-note").title = why ? "Khoá: " + why : t;
    b.title = why ? "Khoá: " + why
        : bat ? "Đang bật: \"Chạy lộ trình\" sẽ chạy lặp" : "Đang tắt: \"Chạy lộ trình\" chạy 1 lần. Bấm để chạy lặp.";
}

function ctlRenderNotes() {
    const ds = (ctlRoute && ctlRoute.su_kien) || [];
    const sig = JSON.stringify(ds);
    if (sig === ctlNoteSeen) return;
    ctlNoteSeen = sig;
    const ul = $("ctl-notes");
    ul.innerHTML = "";
    for (let k = ds.length - 1; k >= 0; k--) {
        const li = document.createElement("li");
        li.className = ds[k].bad ? "bad" : "";
        li.textContent = `${ds[k].gio}  ${ds[k].text}`;
        ul.appendChild(li);
    }
}

// ----- lộ trình -----
const CTL_MAX_DIEM = 26;
const CTL_MOC_MM = 120;          // cỡ biểu tượng mốc khi chưa nạp lớp "Mốc"
let ctlList = [];            // mốc [{i, j[, xoay]}, ...] theo thứ tự tạo; nhãn a, b, c… = vị trí trong mảng
// Danh sách THẬT nằm ở máy chủ (live.ctl.ds); trang sửa trước bản trong tay rồi gửi lần lượt.
let ctlListVer = 0, ctlPending = 0, ctlQueue = Promise.resolve();
let ctlRoute = null;         // trạng thái lộ trình của MÁY CHỦ (live.ctl.lo_trinh)
let ctlRouteSent = false;    // đang chờ máy chủ trả lời "Chạy lộ trình"
let ctlXoaySent = false;     // đang chờ máy chủ trả lời nút "Xoay"
let ctlChoXn = 0;            // số hộp hỏi phòng đang treo
let ctlEdited = 0;           // id lộ trình đã bị sửa danh sách sau đó (thôi đánh dấu "đã tới")
let ctlSeen = null;          // số thứ tự trả lời GOTO chặng đã ghi vào nhật ký
let ctlListSig = "";
let ctlAskYes = null, ctlAskReopen = false, ctlAskTuDo = false;
// Tránh chướng ngại (1.6.0): máy chủ tính, trang chỉ vẽ. {o: [[i,j]], canh: [[[i,j],[i,j]]], chang, loi, mp}
// chang: [{tu, toi, dau, cuoi, o | null}]; mp: dữ liệu mô phỏng (lotrinh_ve.js)
let ctlPlan = null, ctlPlanKey = "", ctlPlanBusy = false;

const ctlNhan = k => String.fromCharCode(97 + k);
const ctlSame = (a, b) => JSON.stringify(a) === JSON.stringify(b);
const ctlCung = (a, b) => a.i === b.i && a.j === b.j;           // cùng ô
const ctlChep = c => Object.assign({}, c);
const CTL_XOAY_MAX = 180;
const ctlGoc = x => `${x > 0 ? "+" : ""}${x}°`;
// Tập ô lập đường của diện tích chạy (đa giác vuông) -> Set "i,j"; dựng lại khi máy chủ đổi danh sách.
let ctlOArr = null, ctlOSet = new Set();
function ctlOLap() {
    const ds = (ctlInfo && ctlInfo.o && ctlInfo.o.o_lap) || [];
    if (ds !== ctlOArr) { ctlOArr = ds; ctlOSet = new Set(ds.map(c => c[0] + "," + c[1])); }
    return ctlOSet;
}
const ctlTrongKhung = (i, j) => ctlOLap().has(i + "," + j);
// ô sát rìa vùng lập đường: xe dừng lệch về phía tường vài mm là cách biên < 350 mm -> ESP NAK WALL
function ctlOria(c) {
    if (!ctlOLap().size) return false;
    return [[1, 0], [-1, 0], [0, 1], [0, -1]].some(d => !ctlTrongKhung(c.i + d[0], c.j + d[1]));
}
const ctlCanhXoay = c => (c.xoay && ctlOria(c) ? "Ô rìa: có thể bị NAK WALL khi xoay (lộ trình sẽ huỷ)." : "");
const ctlNgoai = c => ctlOLap().size > 0 && !ctlTrongKhung(c.i, c.j);      // mốc ngoài diện tích chạy
// LÝ DO chỉ mô phỏng ("" = chạy thật được). Máy chủ quyết: khung khác firmware, HOẶC (firmware 1.6.0)
// mã khung của phòng trong xe khác bản đồ đang dùng. Máy chủ cũ chưa gửi `phong` -> rơi về luật khung.
function ctlChiMoLy() {
    if (ctlInfo && ctlInfo.phong && typeof ctlInfo.phong.chi_mo_phong === "string") return ctlInfo.phong.chi_mo_phong;
    return (ctlInfo && ctlInfo.o && ctlInfo.o.chay_that === false) ? "Khung tuỳ chỉnh: chỉ mô phỏng" : "";
}
const ctlChiMoPhong = () => !!ctlChiMoLy();
const ctlBiChan = (i, j) => !!(ctlPlan && ctlPlan.o.some(c => c[0] === i && c[1] === j));
// mốc bị ô ToF tự động chặn (máy chủ xét, /api/plan `moc_chan`); null = không bị
const ctlTofChan = c => (ctlPlan && ctlPlan.moc_chan || []).find(m => m.o[0] === c.i && m.o[1] === c.j) || null;
const CTL_CHAN_TT = { bo: "lượt chạy sẽ bỏ qua", moi: "lượt đang chạy chưa tính ô này", thu: "lượt đang chạy sẽ thử lại",
    khac: "còn vật cản khác chặn, lộ trình KHÔNG chạy", tat: "Tự né đang tắt, lộ trình KHÔNG chạy" };
const ctlTofChu = m => `Bị ô ToF ${m.tof.map(t => `(${t.o[0]},${t.o[1]}) chặn lúc ${t.gio || "?"}`).join(", ")} – ${CTL_CHAN_TT[m.tt]}`;
const ctlTofQua = c => { const m = ctlTofChan(c); return !!m && ["bo", "moi", "thu"].indexOf(m.tt) >= 0; };
const ctlCanhMoc = c => [ctlNgoai(c) ? "Mốc ngoài diện tích chạy: lộ trình sẽ KHÔNG chạy." : "",
    ctlBiChan(c.i, c.j) && !ctlTofQua(c) ? "Ô bị chướng ngại chặn: lộ trình sẽ KHÔNG chạy." : "", ctlCanhXoay(c)]
    .filter(x => x).join(" ");
const ctlBanDo = () => (typeof mapFile !== "undefined" && mapFile) || "default";

// hỏi lại khi danh sách / lộ trình / vị trí xe đổi, và mỗi 3 s (hình có thể được sửa ở máy khác)
async function ctlPlanPoll() {
    if (!ctlInfo || ctlPlanBusy) return;
    const o = ctlInfo.o, p = ctlPose;
    const xe = p ? [Math.floor((p.x_mm - o.x0_mm) / o.cell_mm), Math.floor((p.y_mm - o.y0_mm) / o.cell_mm)] : null;
    const key = JSON.stringify([ctlBanDo(), typeof obVer === "undefined" ? 0 : obVer, ctlList, ctlRunning(),
                                ctlRoute && ctlRoute.da_toi, ctlRoute && ctlRoute.ne_n, ctlInfo.tu_ne && ctlInfo.tu_ne.bat, xe, Math.floor(Date.now() / 3000)]);
    if (key === ctlPlanKey) return;
    ctlPlanKey = key;
    ctlPlanBusy = true;
    let j = null;
    try { j = await (await fetch("/api/plan/" + encodeURIComponent(ctlBanDo()))).json(); } catch (e) {}
    ctlPlanBusy = false;
    if (j && Array.isArray(j.o)) { ctlPlanSet(j); ctlDraw(); }
}

function ctlPlanSet(j) {
    ctlPlan = j;
    $("ctl-plan-msg").textContent = j.loi ? "Đường dự kiến: " + j.loi : "";
    ctlListSig = "";
    ctlRenderList();
    if (typeof simRender === "function") simRender();
}

// ô bị chặn (tô) và cạnh bị chặn (vạch cắt ngang)
function drawCtlChan() {
    if (!ctlPlan || !ctlInfo) return;
    const o = ctlInfo.o;
    const diem = (i, j) => mmToCanvas(o.x0_mm + i * o.cell_mm, o.y0_mm + j * o.cell_mm);
    const tam = c => diem(c[0] + .5, c[1] + .5);
    ctx.save();
    ctx.setLineDash([]);
    const chan = typeof kieuOChan === "function" ? kieuOChan() : { mau: TH.obst, alpha: .25 };
    ctx.fillStyle = chan.mau;
    ctx.globalAlpha = chan.alpha;
    for (const [i, j] of ctlPlan.o) {
        const [ax, ay] = diem(i, j + 1), [bx, by] = diem(i + 1, j);
        ctx.fillRect(ax, ay, bx - ax, by - ay);
    }
    ctx.globalAlpha = 1;
    ctx.strokeStyle = TH.bad;
    ctx.lineWidth = 3;
    for (const [a, b] of ctlPlan.canh) {                    // vạch nằm trên ranh giữa hai ô
        const doc = a[0] !== b[0];
        const p = diem(doc ? Math.max(a[0], b[0]) : a[0] + .25, doc ? a[1] + .25 : Math.max(a[1], b[1]));
        const q = diem(doc ? Math.max(a[0], b[0]) : a[0] + .75, doc ? a[1] + .75 : Math.max(a[1], b[1]));
        ctx.beginPath(); ctx.moveTo(p[0], p[1]); ctx.lineTo(q[0], q[1]); ctx.stroke();
    }
    ctx.restore();
}
function ctlRunning() { return ctlRouteSent || !!(ctlRoute && ctlRoute.chay); }
// số điểm đã tới + chỉ số điểm đang tới (-1 = không) theo lộ trình khớp danh sách hiện tại
function ctlProgress() {
    const r = ctlRoute;
    if (!r || r.id === ctlEdited || !ctlSame(r.diem, ctlList)) return { xong: 0, toi: -1 };
    return { xong: r.da_toi, toi: r.chay ? r.da_toi : -1 };
}

const CTL_MA = {
    STATE: "xe không ở trạng thái cho phép (đang chạy, chưa định vị, chưa có đường…)",
    RANGE: "ngoài vùng cho phép", NOPATH: "không lập được đường", FULL: "đường quá dài",
    FAULT: "xe đang lỗi", TIMEOUT: "không thấy trả lời – KHÔNG RÕ ESP đã nhận chưa",
    KHONG_CO_QUYEN: "máy này không giữ quyền điều khiển",
    LOI_SOCKET: "đứt kết nối esp.sock – KHÔNG RÕ ESP đã nhận chưa",
    KHONG_NOI: "không nối được agv-link, chưa gửi gì", CAM_IP: "máy này không được điều khiển",
    TAT: "điều khiển đang tắt", MANG: "không gọi được máy chủ pi_map",
    KHOA: "web đang khoá lệnh (bấm Mở khoá)", LO_TRINH: "đang có lộ trình chạy", HUY: "lộ trình đã bị huỷ",
    NOLOC: "xe chưa định vị", WALL: "quá sát biên để quay tại chỗ (cần 350 mm; nút Xoay tại chỗ: 200 mm)", BUMP: "đang chạm cản",
    BATT: "pin cạn", TOF: "ToF còn thấy vật cản",
    UNK: "firmware trên xe không hiểu lệnh – cần nạp bản mới", ROOM: "xe ngoài khung phòng", CLEAR: "xe không ở vùng sát biên",
    NARROW: "khe hẹp hoặc ngõ cụt",
    CHAN: "chướng ngại: không chạy", LECH: "không gửi GO",
    QUA_TRAN: "quá trần của xe", TU_CHOI: "xe không nhận số này",
    DAY: "đã đủ 26 điểm", TRUNG: "trùng điểm liền trước", CU: "danh sách vừa đổi ở nơi khác"
};

function ctlReady() { return !!(ctlInfo && ctlInfo.bat && ctlInfo.duoc_phep); }
function ctlPickOn() { return ctlPicking; }

// màn hẹp: ngăn kéo phủ gần hết bản đồ (cùng ngưỡng 900 px với style.css)
function ctlNarrow() {
    try { return !!window.matchMedia("(max-width: 900px)").matches; } catch (e) { return false; }
}
function ctlDraw() { if (typeof draw === "function") draw(); }
function ctlSangTat(kieu) { if (typeof oSangTat === "function") oSangTat(kieu); }     // o_sang.js

// ---------------- nút POSE: các bước đặt pose nằm ở vitri.js; ở đây là hai điều kiện quyết định màu nút
const CTL_LIVE_CU_MS = 3000; // không có khung live nào trong ngần này: mất kết nối máy chủ
let ctlLiveT = 0;

// lý do khoá đặt pose; "" = được
function ctlPoseWhy() {
    if (!ctlInfo) return "Khoá: chờ trạng thái máy chủ";
    if (Date.now() - ctlLiveT > CTL_LIVE_CU_MS) return "Khoá: mất kết nối máy chủ";
    if (!ctlInfo.bat) return "Khoá: điều khiển đang tắt";
    if (ctlMayWhy()) return "Khoá: " + ctlMayWhy();
    if (!ctlSta) return "Khoá: mất liên kết ESP";
    if (ctlSta.mode === "RUN") return "Khoá: xe đang chạy";
    if (["IDLE", "DONE", "PAUSE"].indexOf(ctlSta.mode) < 0) return `Khoá: xe đang ${ctlSta.mode}`;
    if (ctlChoLy()) return "Khoá: " + ctlChoLy();
    if (ctlRunning() && !ctlPaused) return "Khoá: lộ trình đang chạy";
    return ctlLocked ? "Khoá: bấm Mở khoá" : "";
}

// xe cần đặt pose: vì sao; "" = đang có pose dùng được. Mọi số do xe / máy chủ giữ nên tải lại trang không đổi
function ctlCanPose() {
    if (ctlSta && ctlSta.loc === 0) return "ESP vừa khởi động lại";       // $STA loc = 0: ESP từ chối GOTO (NOLOC)
    if (ctlInfo && ctlInfo.can_pose)
        return /^GYRO_/.test(ctlInfo.can_pose_vi || "") ? "gyro lỗi, hướng có thể lệch" : /^STALL_/.test(ctlInfo.can_pose_vi || "") ? "kẹt bánh, odometry có thể lệch" : "xe chạm cản hoặc mất định vị";
    const t = ctlInfo && ctlInfo.tien_do;
    return t && !t.pose_ok && !(ctlRunning() && ctlPaused) ? "lộ trình đã dừng giữa chừng" : "";
}

function ctlPoseRender() { if (typeof vttRender === "function") vttRender(); }

// ---------------- ô "Quét tag khi dừng": công tắc quet_tag trên Pi (không gửi gì tới ESP)
let ctlQuetMsg = "";
let ctlQuetRSua = false;                     // đang gõ dở: không ghi đè ô bằng giá trị máy chủ
const CTL_QUET_R_BO_MS = 5000;               // rời ô mà không Đặt: sau chừng này ô và vòng về số đang dùng
let ctlQuetRHen = null, ctlQuetRLan = 0;     // hẹn giờ trên; quãng lăn chuột cộng dồn

// Bán kính (m) vòng trên bản đồ phải vẽ: số trong ô khi đang sửa dở (kẹp, làm tròn như máy chủ), không thì số đang dùng
function ctlQuetRXem() {
    const r = ctlInfo && ctlInfo.quet_r;
    if (!r) return NaN;
    const v = ctlQuetRSua ? vttSo("ctl-quet-r") : NaN;
    return Number.isFinite(v) ? ctlQuetRKep(v) : r.r_m;
}

function ctlQuetRKep(v) {
    const r = ctlInfo.quet_r;
    return Math.round(Math.min(r.max, Math.max(r.min, v)) * 10) / 10;
}

function ctlQuetRNhan() {
    const v = ctlQuetRXem();
    return ctlQuetRSua && v !== ctlInfo.quet_r.r_m ? `${v.toFixed(1).replace(".", ",")} m · chưa đặt` : "";
}

function ctlQuetRHuyHen() {
    if (ctlQuetRHen !== null) clearTimeout(ctlQuetRHen);
    ctlQuetRHen = null;
}

function ctlQuetRHenBo() {
    ctlQuetRHuyHen();
    if (ctlQuetRSua) ctlQuetRHen = setTimeout(() => {
        ctlQuetRHen = null;
        if (document.activeElement !== $("ctl-quet-r")) ctlQuetRBo();      // đã quay lại ô: chờ lần rời sau
    }, CTL_QUET_R_BO_MS);
}

// bỏ số gõ dở: ô và vòng về số đang dùng
function ctlQuetRBo() {
    ctlQuetRHuyHen();
    ctlQuetRSua = false;
    ctlQuetRender();
    ctlDraw();
}

// gõ, mũi tên, lăn chuột: CHỈ xem trước trên bản đồ, không gửi gì
function ctlQuetRDoi() {
    ctlQuetRSua = true;
    ctlQuetMsg = "";
    if (document.activeElement === $("ctl-quet-r")) ctlQuetRHuyHen(); else ctlQuetRHenBo();
    ctlQuetRender();
    ctlDraw();
}

// chỉ khi con trỏ đang ở trong ô, để cuộn ngăn kéo ngang qua không làm đổi số
function ctlQuetRCuon(e) {
    const o = $("ctl-quet-r");
    if (o.disabled || document.activeElement !== o || !e.deltaY) return;
    e.preventDefault();
    ctlQuetRLan += e.deltaMode ? Math.sign(e.deltaY) * 100 : e.deltaY;
    if (Math.abs(ctlQuetRLan) < 50) return;      // bàn di chuột gửi nhiều quãng nhỏ
    const buoc = ctlQuetRLan < 0 ? 0.1 : -0.1;
    ctlQuetRLan = 0;
    o.value = ctlQuetRKep(ctlQuetRXem() + buoc).toFixed(1);
    ctlQuetRDoi();
}

// ô số của trình duyệt có thể không nhận dấu phẩy: đổi thành dấu chấm ngay lúc gõ / dán
function ctlQuetRPhay(e) {
    if (!e.data || e.data.indexOf(",") < 0) return;
    e.preventDefault();
    document.execCommand("insertText", false, e.data.replace(",", "."));
}

function ctlQuetWhy() {
    if (!ctlInfo) return "Khoá: chờ trạng thái máy chủ";
    if (!ctlInfo.bat) return "Khoá: điều khiển đang tắt";
    if (ctlMayWhy()) return "Khoá: " + ctlMayWhy();
    if (ctlRunning()) return "Khoá: đang chạy lộ trình";
    return "";
}

function ctlQuetRender() {
    const why = ctlQuetWhy();
    $("ctl-quet").disabled = !!why;
    $("ctl-quet").checked = !!(ctlInfo && ctlInfo.quet_tag);
    const r = ctlInfo && ctlInfo.quet_r, o = $("ctl-quet-r");
    for (const id of ["ctl-quet-r", "ctl-quet-r-dat", "ctl-quet-r-md"]) $(id).disabled = !!why || !r;
    if (r && why && ctlQuetRSua) {                // vừa bị khoá: không còn Đặt được nên bỏ số gõ dở
        ctlQuetRHuyHen();
        ctlQuetRSua = false;
    }
    if (r && !ctlQuetRSua && o.value !== r.r_m.toFixed(1)) o.value = r.r_m.toFixed(1);
    ctlChuDoi("ctl-quet-r-dang", r ? r.r_m.toFixed(1) : "—");
    const t = why || ctlQuetMsg || (r ? `${r.min}…${r.max} m, từ lần dừng kế` : "—");
    ctlChuDoi("ctl-quet-note", t);
    $("ctl-quet-note").title = t;
}

async function ctlQuetGui(bat) {
    if (ctlQuetWhy()) return ctlQuetRender();
    const j = await ctlPost("quet_tag", { bat });
    if (j.ok) ctlInfo.quet_tag = j.quet_tag;
    ctlQuetMsg = j.ok ? `Đã ${j.quet_tag ? "bật" : "tắt"}, từ lần dừng kế` : `Lỗi: ${j.info || j.ma_loi}`;
    ctlQuetRender();
}

// r = null: về mặc định. Ngoài khoảng: máy chủ kẹp và trả số đã dùng
async function ctlQuetRGui(r) {
    if (ctlQuetWhy() || !ctlInfo.quet_r) return ctlQuetRender();
    if (r !== null && !Number.isFinite(r)) {
        ctlQuetMsg = "Lỗi: nhập số";
        return ctlQuetRender();
    }
    ctlQuetRHuyHen();
    const j = await ctlPost("quet_tag", r === null ? { mac_dinh: true } : { r_m: r });
    if (j.ok) { ctlInfo.quet_r.r_m = j.r_m; ctlQuetRSua = false; $("ctl-quet-r").value = j.r_m.toFixed(1); }
    else ctlQuetRHenBo();
    ctlQuetMsg = j.ok ? `Phạm vi ${j.r_m.toFixed(1)} m, từ lần dừng kế` : `Lỗi: ${j.info || j.ma_loi}`;
    ctlQuetRender();
    ctlDraw();
}

// ---------------- "Tự né" + "Chờ (s)": lưu theo bản đồ đang dùng; đổi được cả khi xe chạy, chỉ người giữ quyền
let ctlNeMsg = "";

function ctlNeWhy() {
    if (!ctlInfo || !ctlInfo.tu_ne) return "Khoá: chờ trạng thái máy chủ";
    if (!ctlInfo.bat) return "Khoá: điều khiển đang tắt";
    if (ctlMayWhy()) return "Khoá: " + ctlMayWhy();
    return "";
}

function ctlNeRender() {
    const why = ctlNeWhy(), c = ctlInfo && ctlInfo.tu_ne, o = $("ctl-ne-cho"), r = ctlRoute;
    $("ctl-ne").disabled = o.disabled = $("ctl-ne-dat").disabled = $("ctl-ne-md").disabled = !!why;
    ctlChuDoi("ctl-ne-dang", c ? c.cho_s.toFixed(1) : "—");
    $("ctl-ne").checked = !!(c && c.bat);
    if (c && document.activeElement !== o) o.value = c.cho_s.toFixed(1);
    const dem = r && r.chay && r.ne ? `Tự né sau ${r.ne.con_s.toFixed(1)} s` : "";
    const dung = r && r.chay && r.ne_ly ? `Không tự né: ${r.ne_ly}` : "";
    const t = dem || dung || why || ctlNeMsg || `Chờ ${c.min}…${c.max} s rồi né`;
    ctlChuDoi("ctl-ne-note", t);
    $("ctl-ne-note").title = t;
}

// ---------------- "Tốc độ", acc / dec (gia_toc.js), góc "Xoay tại chỗ" (xoay_tay.js): cùng một luật khoá
let ctlDatGui = false;                           // đang chờ xe trả lời một lệnh đặt thông số
// gọi 5 lần/giây: chỉ ghi khi chữ KHÁC, ghi lại y hệt vẫn bắt trình duyệt tô lại cả thẻ (hình xe khựng)
function ctlChuDoi(id, t) { const e = $(id); if (e.textContent !== t) e.textContent = t; }
const ctlChu = (id, t) => { const e = $(id); if (e.textContent !== t) e.textContent = e.title = t; };

// lý do khoá; "" = đặt được. Không xét "Mở khoá": các lệnh này không làm xe chạy
function ctlDatWhy() {
    if (!ctlInfo || !ctlInfo.toc_do) return "chờ trạng thái máy chủ";
    if (Date.now() - ctlLiveT > CTL_LIVE_CU_MS) return "mất kết nối máy chủ";
    if (!ctlInfo.bat) return "điều khiển đang tắt";
    if (ctlMayWhy()) return ctlMayWhy();
    if (!ctlSta) return "mất liên kết ESP";
    if (ctlInfo.toc_do.ly) return ctlInfo.toc_do.ly;
    if (ctlInfo.toc_do.khoa) return "đang có lượt chạy";
    if (ctlSta.mode === "RUN" || ctlSta.mode === "PAUSE") return `xe đang ${ctlSta.mode}`;
    return ctlDatGui ? "đang gửi lệnh" : "";
}

// ---------------- "Tốc độ": dòng chữ `v <mm/s>`; quá trần `vmax` của xe thì hỏi lại rồi máy chủ đổi trần trước
let ctlVMsg = "", ctlVSua = false;               // ctlVSua: đang gõ số mới, đừng ghi đè

function ctlVRender() {
    const why = ctlDatWhy(), v = ctlInfo && ctlInfo.toc_do, o = $("ctl-v-o"), cao = !!v && v.tran > v.tran_md;
    ctlChuDoi("ctl-v", v && v.mm_s ? String(Math.round(v.mm_s)) : "chưa rõ");
    $("ctl-v-khoa").hidden = !why;
    if (why) ctlVSua = false;
    o.disabled = $("ctl-v-dat").disabled = $("ctl-v-200").disabled = !!why;
    if (v) { o.min = v.min; o.max = v.max; o.step = v.buoc; }
    if (!ctlVSua && document.activeElement !== o) o.value = v && v.mm_s ? String(Math.round(v.mm_s)) : "";
    ctlChu("ctl-v-note", why ? "Khoá: " + why : ctlVMsg || (v ? `${v.min}…${v.max}, bước ${v.buoc}` : "—"));
    ctlChu("ctl-v-tran", !v ? "—" : why ? `Trần ${v.tran}` : cao ? `Trần ${v.tran}, phanh dài hơn` : `Trần ${v.tran}, cao hơn thì hỏi lại`);
    $("ctl-v-tran").classList.toggle("canh-chu", cao);
}

// số ngoài khoảng / không đúng bước: báo lỗi, không gửi, không làm tròn
function ctlVGui(mm) {
    if (ctlDatWhy()) return ctlVRender();
    const c = ctlInfo.toc_do;
    if (!Number.isInteger(mm) || mm < c.min || mm > c.max || mm % c.buoc) {
        ctlVMsg = `Lỗi: nhập ${c.min}…${c.max}, bước ${c.buoc}`;
        return ctlVRender();
    }
    if (mm <= c.tran) return ctlVPost({ mm_s: mm }, mm);
    const dec = ctlInfo.gia_toc && ctlInfo.gia_toc.dec;
    ctlPickSet(false);
    ctlAsk(`Đặt ${mm} mm/s, nâng trần của xe từ ${c.tran} lên ${mm}?\n`
        + "Phanh dài hơn: tính trên giấy 150 mm ở 300 mm/s, so với 67 mm ở 200"
        + (dec && dec !== 300 ? `\nSố trên tính với giảm tốc 300, xe đang dùng ${dec}` : ""),
        `Đặt ${mm}`, "duoi", () => ctlVPost({ mm_s: mm, nang_tran: true }, mm), true);
    ctlDraw();
}

async function ctlVPost(body, mm) {
    if (ctlDatWhy()) {                           // trạng thái xe có thể đã đổi trong lúc hỏi
        ctlVMsg = "";
        return ctlVRender();
    }
    ctlVMsg = "đang gửi…";
    ctlDatGui = true;
    ctlRender();
    const j = await ctlPost("toc_do", body);
    ctlDatGui = false;
    const c = ctlInfo && ctlInfo.toc_do;
    if (c && j.tran) c.tran = j.tran;
    if (j.ok) { if (c) c.mm_s = j.mm_s; ctlVSua = false; $("ctl-v-o").value = String(j.mm_s); }
    ctlVMsg = !j.ok ? `Lỗi: ${j.info || CTL_MA[j.ma_loi] || j.ma_loi}` : j.mm_s !== mm ? `Xe chỉ nhận ${j.mm_s} mm/s`
        : `Đã đặt ${mm} mm/s` + (j.tran_luu === false ? ", trần KHÔNG lưu được" : "");
    $("ctl-msg").textContent = j.ok ? "" : "Tốc độ – " + ctlVMsg;      // dòng dưới nút cắt "…", ở đây đủ câu
    ctlRender();
}

async function ctlNeGui(d) {
    if (ctlNeWhy()) return ctlNeRender();
    const c = ctlInfo.tu_ne;
    if ("cho_s" in d && !(d.cho_s >= c.min && d.cho_s <= c.max)) {
        ctlNeMsg = `Lỗi: nhập ${c.min}…${c.max} s`;
        return ctlNeRender();
    }
    const j = await ctlPost("tu_ne", d);
    if (j.ok) Object.assign(ctlInfo.tu_ne, { bat: j.bat, cho_s: j.cho_s });
    ctlNeMsg = j.ok ? `Tự né ${j.bat ? "BẬT" : "TẮT"}, chờ ${j.cho_s.toFixed(1)} s` : `Lỗi: ${j.info || j.ma_loi}`;
    ctlNeRender();
}

// ---------------- ô "Chờ ở mốc": t_max_ms trên Pi (không gửi gì tới ESP)
let ctlChoMsg = "";

function ctlChoWhy() {
    if (!ctlInfo) return "Khoá: chờ trạng thái máy chủ";
    if (!ctlInfo.bat) return "Khoá: điều khiển đang tắt";
    if (ctlMayWhy()) return "Khoá: " + ctlMayWhy();
    if (ctlLocked) return "Khoá: bấm Mở khoá";
    if (!ctlSta) return "Khoá: chưa có trạng thái xe";
    if (ctlSta.mode === "RUN") return "Khoá: xe đang chạy";
    return "";
}

function ctlChoRender() {
    const why = ctlChoWhy(), c = ctlInfo && ctlInfo.cho_moc;
    ctlChuDoi("ctl-cho-dang", !c ? "—" : c.t_max_ms === null ? "lỗi đọc" : String(c.t_max_ms));
    $("ctl-cho-dat").disabled = !!why || !c;
    $("ctl-cho-md").disabled = !!why || !c;
    const t = why || ctlChoMsg || (c ? `${c.min}…${c.max}, ${c.da_chinh ? "đã chỉnh trên web" : "đúng mặc định"}; đổi thì từ lượt chạy sau` : "—");
    ctlChuDoi("ctl-cho-note", t);
    $("ctl-cho-note").title = t;
}

// ms ngoài khoảng / không nguyên: báo lỗi, không gửi, không làm tròn. ms = null: về mặc định
async function ctlChoGui(ms) {
    if (ctlChoWhy() || !ctlInfo.cho_moc) return;
    const c = ctlInfo.cho_moc;
    if (ms !== null && (!Number.isInteger(ms) || ms < c.min || ms > c.max)) {
        ctlChoMsg = `Lỗi: nhập số nguyên ${c.min}…${c.max}`;
        ctlChoRender();
        return;
    }
    ctlChoMsg = "đang gửi…";
    ctlChoRender();
    const j = await ctlPost("cho_moc", ms === null ? { mac_dinh: true } : { t_max_ms: ms });
    ctlChoMsg = j.ok ? `Đã đặt ${j.t_max_ms} ms, từ lượt chạy sau` : `Lỗi: ${j.info || j.ma_loi}`;
    ctlChoRender();
}

function ctlRender() {
    const ready = ctlReady();
    let st = "chờ trạng thái máy chủ…", day = st;
    if (ctlInfo) {
        st = !ctlInfo.bat ? "Điều khiển TẮT (giả lập)" : !ctlInfo.duoc_phep ? "Máy này chỉ được XEM" : "Điều khiển BẬT";
        day = !ctlInfo.bat ? "Điều khiển TẮT (chế độ giả lập): không gửi gì tới ESP."
            : !ctlInfo.duoc_phep ? "Máy này chỉ được XEM. Điều khiển chỉ từ 127.0.0.1 hoặc Tailscale (100.x)."
            : "Điều khiển BẬT: gửi được GOTO, GO, PAUSE, STOP (nút Xoay, lộ trình có góc xoay hoặc quét tag: thêm TURN)."
              + (ctlInfo.theo_doi ? " Đang canh nhịp sống (mất > 3 s khi RUN thì tự PAUSE)." : "");
    }
    ctlChuDoi("ctl-st", st);
    $("ctl-st").title = day;

    const s = $("ctl-stop");
    s.disabled = !ready;
    if (s.className !== (ctlLocked ? "khoa" : "mo")) s.className = ctlLocked ? "khoa" : "mo";
    iconSet(s, ctlLocked ? "i-lock" : "i-unlock");
    ctlChuDoi("ctl-stop-text", ctlLocked ? "Mở khoá" : "Khoá lại");
    s.title = ctlLocked ? "Web đã khoá lệnh – bấm để cho chạy, không gửi gì tới xe" : "Gửi STOP tới xe và khoá lệnh của web";
    if (s.setAttribute) s.setAttribute("aria-label", s.title);
    ctlChuDoi("ctl-lock", !ready ? "Chưa điều khiển được" : ctlLocked ? "Web khoá; terminal vẫn gửi được" : "Web mở; bấm để khoá");
    const tiep = ctlTiepWhy();
    $("ctl-tiep").disabled = !!tiep;
    $("ctl-tiep").title = tiep || (ctlPaused ? ctlGoNote() : "Chạy từ mốc đang dở tới hết");
    ctlChu("ctl-tiep-ly", tiep || "Sẵn sàng");
    ctlChu("ctl-td", ctlTdText() || "Còn lại: –");
    ctlPoseRender();
    ctlChoRender();
    ctlQuetRender();
    ctlNeRender();
    ctlVRender();
    if (typeof gtRender === "function") gtRender();
    if (typeof tbRender === "function") tbRender();
    if (typeof xtRender === "function") xtRender();
    if (typeof giuRender === "function") giuRender();
    const ban = ctlBanWhy();
    $("ctl-ban").hidden = !ban;
    $("ctl-moc-goi").hidden = !!ban;                              // hai câu dùng chung một dòng
    ctlChu("ctl-ban", ban
        ? (ctlRoute && ctlRoute.chay && ctlRoute.quay ? "Đang xoay" : "Đang chạy") + " – khoá chỉnh lộ trình (PAUSE/STOP/Huỷ vẫn dùng được)" : "");
    $("ctl-pick").disabled = !ready || ctlLocked || !!ban;
    $("ctl-pick").title = ban ? `Khoá: ${ban}` : "Bật rồi bấm ô để thêm mốc";
    $("noi-pause").disabled = !ready;
    $("noi-stop").disabled = !ready;
    ctlMapKhacVe();
    const run = ctlRunWhy();
    $("ctl-run").disabled = !!run;
    $("ctl-run").title = run || "Chạy cả lộ trình từ mốc đầu";
    ctlChu("ctl-run-ly", run || "Sẵn sàng");
    $("ctl-khung").hidden = !ctlChiMoPhong();
    if (ctlChiMoPhong()) ctlChuDoi("ctl-khung", ctlChiMoLy());
    const xoay = ctlXoayWhy();
    $("ctl-xoay-ly").hidden = !ctlList.length;
    ctlChu("ctl-xoay-ly", "Nút Xoay: " + (xoay ? "khoá, " + xoay : "quay tại chỗ ngay theo góc"));
    $("ctl-clear").disabled = !ready || !!ban || !ctlList.length;
    $("ctl-clear").title = ban ? `Khoá: ${ban}` : "";
    $("ctl-cancel").hidden = !ctlRunning();
    $("ctl-cancel").disabled = !ready;
    ctlRenderList();
    ctlRenderLoop();
    ctlRenderNotes();
    ctlChuDoi("ctl-route-st", ctlRouteText());

    const w = $("ctl-warn"), cb = ctlInfo && ctlInfo.canh_bao;
    w.hidden = !cb;
    w.textContent = cb ? `${cb.text} (${Math.round(cb.age_s)} s trước)` : "";
}

function ctlListKey() {
    const ready = ctlReady();
    return JSON.stringify([ctlList, ctlProgress(), ctlRunning(), ctlBanWhy(), ready, ready && !ctlLocked, !!ctlInfo,
                           ctlPlan && ctlPlan.o, ctlPlan && ctlPlan.moc_chan, ctlInfo && ctlInfo.o, ctlPaused, ctlRoute && ctlRoute.ngay, ctlInfo && ctlInfo.can_pose,
                           !!ctlXemKhac(), ctlXoayWhy()]);
}

// ----- nút "Xoay": hỏi lại rồi quay tại chỗ theo góc trong ô (máy chủ gửi TURN) -----
// vì sao cả cột nút bị khoá ("" = được), cùng điều kiện với "Đi ngay"; xe phải IDLE / DONE
function ctlXoayWhy() {
    if (ctlMayWhy()) return ctlMayWhy();
    if (Date.now() - ctlLiveT > CTL_LIVE_CU_MS) return "mất kết nối máy chủ";
    if (ctlXemKhac()) return "đang xem map khác";
    if (ctlBanWhy()) return ctlBanLy();
    if (ctlXoaySent) return "đang gửi lệnh";
    if (ctlLocked) return "bấm Mở khoá";
    if (ctlChiMoPhong()) return ctlChiMoLy();
    if (!ctlSta) return "mất liên kết ESP";
    if (["IDLE", "DONE"].indexOf(ctlSta.mode) < 0) return `xe đang ${ctlSta.mode}`;
    return ctlInfo.theo_doi ? "chờ xong lệnh trước" : "";
}

// góc trong ô không quay được: vì sao ("" = được)
function ctlGocWhy(text, max = CTL_XOAY_MAX) {
    const t = String(text).trim(), x = Number(t);
    if (t === "") return "chưa nhập góc";
    if (!Number.isInteger(x) || Math.abs(x) > max) return `góc phải nguyên, ±${max}`;
    return x ? "" : "góc 0";
}

// nút + dòng chữ của một mốc theo góc ĐANG gõ (chưa cần rời ô)
function ctlXoayVe(nut, canh, c, text) {
    const goc = ctlGocWhy(text), why = ctlXoayWhy() || goc, dau = ctlCanhMoc(c);
    nut.disabled = !!why;
    nut.title = why ? "Khoá: " + why : `Quay tại chỗ ngay ${ctlGoc(Number(text))} (+ = ngược chiều kim đồng hồ)`;
    const t = [dau, goc ? "Nút Xoay khoá: " + goc : ""].filter(x => x).join(" ");
    canh.classList.toggle("nhe", !dau);
    if (canh.textContent !== t) canh.textContent = canh.title = t;
}

function ctlXoayNgay(k, text) {
    if (ctlXoayWhy() || ctlGocWhy(text) || !ctlList[k]) return;
    const goc = Number(text);
    ctlPickSet(false);
    // lưu góc vào danh sách TRƯỚC khi hỏi: ô góc mất focus lúc hộp đang mở (điện thoại đóng ngăn kéo) mà góc còn mới thì ctlSetTurn đóng luôn hộp
    ctlSetTurn(k, text);
    ctlAsk(`Xe quay tại chỗ ${ctlGoc(goc)} (${goc > 0 ? "ngược" : "cùng"} chiều kim đồng hồ) từ hướng đang đứng?`,
        "Quay", "duoi", () => ctlXoayGui(goc));
    ctlRender();
    ctlDraw();
}

async function ctlXoayGui(goc) {
    const why = ctlXoayWhy();                    // trạng thái xe có thể đã đổi trong lúc hỏi
    if (why) {
        $("ctl-msg").textContent = "Không quay: " + why;
        ctlDraw();
        return;
    }
    ctlXoaySent = true;                          // bấm hai lần không gửi hai lệnh
    ctlRender();
    await ctlQueue;                              // góc vừa sửa lưu xong đã: lúc xe quay danh sách bị khoá
    const j = await ctlPost("xoay", { goc });
    ctlXoaySent = false;
    if (j.lo_trinh) ctlRouteUpdate(j.lo_trinh);  // gồm cả trả lời TURN của ESP
    else ctlLog(`Xoay ${ctlGoc(goc)}`, j);
    ctlRender();
    ctlDraw();
}

// trả về false nếu không đặt được (giá trị sai / đang chạy)
function ctlSetTurn(k, text) {
    const c = ctlList[k];
    if (!c || ctlBanWhy() || !ctlReady()) return false;
    const x = String(text).trim() === "" ? 0 : Number(text);
    if (!Number.isInteger(x) || x < -CTL_XOAY_MAX || x > CTL_XOAY_MAX) {
        $("ctl-msg").textContent = `Góc xoay phải là số nguyên từ -${CTL_XOAY_MAX} đến ${CTL_XOAY_MAX}.`;
        return false;
    }
    if (x === (c.xoay || 0)) return true;
    ctlConfirmClose();
    const moi = { i: c.i, j: c.j };                 // thứ tự khoá như máy chủ trả (so bằng JSON)
    if (x) moi.xoay = x;
    ctlEdit("PUT", { k, o: ctlChep(c), xoay: x });
    ctlList[k] = moi;
    $("ctl-msg").textContent = ctlCanhXoay(moi);
    if (ctlRoute) ctlEdited = ctlRoute.id;
    return true;
}

// chỉ dựng lại khi đổi (khung live đến 5 Hz: dựng liên tục thì bấm nút trượt)
function ctlRenderList() {
    const p = ctlProgress(), run = ctlRunning(), ready = ctlReady(), ban = ctlBanWhy();
    const di = ready && !ctlLocked && !ctlChiMoPhong() && !ctlXemKhac() && !ban;
    const sig = ctlListKey();
    if (sig === ctlListSig) return;
    ctlListSig = sig;
    const ul = $("ctl-list");
    ul.innerHTML = "";
    ctlList.forEach((c, k) => {
        const li = document.createElement("li");
        li.className = (k === p.toi ? "toi" : k < p.xong ? "xong" : "") + (ctlNgoai(c) ? " ngoai" : "");
        const t = document.createElement("span");
        t.className = "ctl-ten";
        t.textContent = `${ctlNhan(k)}  ô (${c.i}, ${c.j})`;
        t.title = t.textContent;
        const tof = ctlTofChan(c);
        if (tof) {
            li.className += " chan";
            const w = document.createElement("span");
            w.className = "ctl-tof"; w.tabIndex = 0; w.title = ctlTofChu(tof);       // tabIndex: chạm cũng hiện chú thích
            w.setAttribute("role", "img");
            w.innerHTML = '<svg class="ic ic-sm" aria-hidden="true"><use href="#i-warn"></use></svg>';
            const chu = document.createElement("span");
            chu.textContent = t.textContent;
            t.textContent = "";
            t.appendChild(w);
            t.appendChild(chu);
        }
        li.appendChild(t);
        const nhan = document.createElement("span");
        nhan.className = "ctl-xoay";
        const nut = document.createElement("button");
        nut.type = "button"; nut.textContent = "Xoay";
        const goc = document.createElement("input");
        goc.type = "number"; goc.min = String(-CTL_XOAY_MAX); goc.max = String(CTL_XOAY_MAX); goc.step = "1";
        goc.value = String(c.xoay || 0);
        goc.disabled = !!ban || !ready;
        goc.title = ban ? `Khoá: ${ban}`
            : "Góc (độ, + = ngược chiều kim đồng hồ). Chạy lộ trình: tới mốc rồi quay thêm góc này, 0 = không quay.";
        if (goc.setAttribute) goc.setAttribute("aria-label", `Góc xoay mốc ${ctlNhan(k)} (độ)`);
        nhan.appendChild(nut);
        nhan.appendChild(goc);
        li.appendChild(nhan);
        if (!run) {
            const b = document.createElement("button");
            b.type = "button"; b.textContent = "Đi ngay"; b.disabled = !di || ctlNgoai(c);
            b.addEventListener("click", () => ctlGoNow(k));
            li.appendChild(b);
        } else if (ctlPaused && ctlRoute && ctlRoute.ngay && !ctlRoute.quay && ctlCung(ctlRoute.diem[0], c)) {
            const b = document.createElement("button");              // "Đi ngay" đang PAUSE: bấm là chạy tiếp
            b.type = "button"; b.textContent = "Đi ngay"; b.disabled = !!ctlTiepWhy();
            b.title = ctlTiepWhy();
            b.addEventListener("click", ctlTiep);
            li.appendChild(b);
        } else li.appendChild(document.createElement("span"));        // giữ cột "Đi ngay"
        const x = document.createElement("button");
        x.type = "button"; x.textContent = "Xoá"; x.disabled = !!ban || !ready;
        if (ban) x.title = `Khoá: ${ban}`;
        x.addEventListener("click", () => ctlRemove(k));
        li.appendChild(x);
        const canh = document.createElement("small");
        canh.className = "ctl-canh";
        ctlXoayVe(nut, canh, c, goc.value);
        li.appendChild(canh);
        const tt = document.createElement("em");
        tt.className = "ctl-tt";
        tt.textContent = k === p.toi ? "đang tới" : k < p.xong ? "đã tới" : ctlNgoai(c) ? "ngoài khung" : "";
        li.appendChild(tt);
        if (tof) {
            const g = document.createElement("button"), khac = ctlXemKhac();
            g.type = "button"; g.className = "ctl-go"; g.textContent = "Gỡ chặn";
            g.disabled = !!ban || !ready || !!khac;
            g.title = ban ? `Khoá: ${ban}` : khac ? "Khoá: đang xem bản đồ khác" : "Xoá các ô ToF tự động đang chặn mốc này; hình vẽ tay giữ nguyên";
            g.addEventListener("click", () => ctlGoChan(k));
            li.appendChild(g);
        }
        nut.addEventListener("click", () => ctlXoayNgay(k, goc.value));
        goc.addEventListener("input", () => ctlXoayVe(nut, canh, ctlList[k] || c, goc.value));
        goc.addEventListener("change", () => {
            const dat = ctlSetTurn(k, goc.value);
            if (!dat) goc.value = String(ctlList[k] && ctlList[k].xoay || 0);
            ctlXoayVe(nut, canh, ctlList[k] || c, goc.value);
            if (!dat) return;
            ctlListSig = ctlListKey();           // không dựng lại: giữ con trỏ trong ô đang bấm mũi tên
        });
        ul.appendChild(li);
    });
}

function ctlRouteText() {
    const r = ctlRoute;
    if (!r || !r.id) return "";
    const ds = (a, b) => r.diem.slice(a, b).map((c, k) => ctlNhan(a + k)).join(", ") || "không có";
    if (r.quay) {
        return r.chay ? (r.tam_dung ? "TẠM DỪNG (xe PAUSE) – bấm “Chạy mốc hiện tại” để quay nốt. " : "") + `Đang xoay tại chỗ ${ctlGoc(r.quay)}.`
            : r.xong ? `Xoay tại chỗ ${ctlGoc(r.quay)}: đã xong.` : `Xoay tại chỗ ĐÃ HUỶ: ${r.ly_do}.`;
    }
    if (r.ngay) {
        const c = r.diem[0];
        return r.chay ? (r.tam_dung ? "TẠM DỪNG (xe PAUSE) – bấm “Chạy mốc hiện tại” để đi tiếp. " : "") + `Đi ngay (né chướng ngại): tới ô (${c.i}, ${c.j}).`
            : r.xong ? "Đi ngay: đã tới." : `Đi ngay ĐÃ HUỶ: ${r.ly_do}.`;
    }
    const toi = `Đã tới: ${ds(0, r.da_toi)}.`;
    const vong = ctlLap(r) ? `Vòng ${ctlVong(r)}. ` : "";
    if (r.chay) {
        if (r.nghi) return vong + "Xong vòng, nghỉ vài giây (xét pin) rồi chạy vòng kế.";
        const c = r.diem[r.da_toi];
        if (r.quet !== null && r.quet !== undefined)
            return vong + `Đang quét tag ID ${r.quet} tại mốc ${ctlNhan(r.da_toi)}. ${toi}`;
        if (r.xoay !== null && r.xoay !== undefined)
            return vong + (r.tam_dung ? "TẠM DỪNG (xe PAUSE) – bấm “Chạy mốc hiện tại” để quay nốt. " : "")
                + `Đang xoay ${ctlGoc(r.xoay)} tại ${ctlNhan(r.da_toi)} ô (${c.i}, ${c.j}). Còn lại: ${ds(r.da_toi + 1)}.`;
        return vong + (r.tam_dung ? "TẠM DỪNG (xe PAUSE) – bấm “Chạy mốc hiện tại” để đi tiếp. " : "")
            + `Chặng đang chạy: tới ${ctlNhan(r.da_toi)} ô (${c.i}, ${c.j}). ${toi} Còn lại: ${ds(r.da_toi + 1)}.`;
    }
    if (r.xong) return `${vong}Xong lộ trình. ${toi}`;
    const dung = r.ly_do.indexOf("pin yếu") === 0 ? "ĐÃ DỪNG" : "ĐÃ HUỶ";
    return `${vong}Lộ trình ${dung}: ${r.ly_do}. ${toi} Chưa tới: ${ds(r.da_toi)}.`;
}

function ctlRouteUpdate(r) {
    ctlRoute = r || null;
    if (!r) return;
    if (r.chay) {                                    // lộ trình đang chạy quyết định danh sách (cả khi tải lại trang)
        if (!r.ngay) ctlList = r.diem.map(ctlChep);  // "Đi ngay" không đụng danh sách mốc
        if (ctlPicking) ctlPickSet(false);
        if (ctlMark) ctlMark = null;
    }
    const log = r.log || [], max = log.length ? log[log.length - 1].n : 0;
    if (ctlSeen === null) ctlSeen = max;             // tải trang: không chép lại chuyện cũ
    if (max < ctlSeen) ctlSeen = 0;                  // máy chủ khởi động lại
    for (const e of log) if (e.n > ctlSeen) ctlLog(e.ten, e);
    ctlSeen = Math.max(ctlSeen, max);
}

// khoá (từ nút này hay máy khác): đóng chế độ thêm mốc, hộp xác nhận, dấu đích
function ctlSetLock(khoa) {
    if (khoa && !ctlLocked) {
        if (ctlPicking) ctlPickSet(false);
        ctlConfirmClose();
        ctlMark = null;
        ctlDraw();
    }
    ctlLocked = khoa;
}

function ctlOnLive(d) {
    ctlInfo = d && d.ctl ? d.ctl : null;
    ctlLiveT = Date.now();
    ctlPose = d && d.pose ? d.pose : null;
    if (typeof vttTheoXe === "function") vttTheoXe(d);
    const sta = (d && d.sta) || {};
    ctlSta = sta.mode && !(sta.age_s > 2) ? sta : null;         // $STA cũ: không biết -> khoá GO
    ctlPaused = !!ctlSta && ctlSta.mode === "PAUSE";
    ctlWhy = (d && d.pause_why) || "";
    if (ctlPicking && !ctlReady()) ctlPickSet(false);
    if (ctlInfo && typeof ctlInfo.khoa === "boolean") ctlSetLock(ctlInfo.khoa);
    // PATH_DONE MỚI HƠN lúc gửi GOTO -> đã tới đích (kết quả của lượt trước thì già hơn)
    if (ctlMark && ctlMark.mode === "chay" && d.done && d.done.age_s * 1000 <= Date.now() - ctlMark.t0)
        ctlMark = null;                          // live.js vẽ lại ngay sau hàm này
    const ds = ctlInfo && ctlInfo.ds;
    if (ds && !ctlPending && ds.ver > ctlListVer) ctlAdopt(ds);
    ctlRouteUpdate(ctlInfo && ctlInfo.lo_trinh);
    ctlRender();
    ctlPlanPoll();
    if (typeof vttOnLive === "function") vttOnLive(d);
    if (typeof dbOnLive === "function") dbOnLive(d);
    if (typeof vetPoll === "function") vetPoll();
    if (typeof simRender === "function") simRender();
}

// NAK STATE của GOTO: xe đứng ở ô ngoài vùng xuất phát? (tính từ $ODO còn mới; "" = không phải lý do này)
function ctlStartWhy() {
    if (!ctlInfo || !ctlPose || ctlPose.age_s > 2) return "";
    const o = ctlInfo.o;
    const i = Math.floor((ctlPose.x_mm - o.x0_mm) / o.cell_mm), j = Math.floor((ctlPose.y_mm - o.y0_mm) / o.cell_mm);
    if (ctlTrongKhung(i, j)) return "";
    return `Vị trí xe hiện tại ở ô (${i}, ${j}), ngoài diện tích chạy (khung bao i ${o.i[0]}–${o.i[1]}, `
        + `j ${o.j[0]}–${o.j[1]}). Dời xe vào trong vùng rồi thử lại.`;
}

function ctlGhi(text, bad) {                     // thêm một dòng của trang vào thẻ Sự kiện
    ctlReplies.unshift({ t: Date.now(), text, bad });
    ctlReplies.length = Math.min(ctlReplies.length, 8);
    if (typeof renderEvents === "function") renderEvents();
}

// `j.bao` = câu viết sẵn cho người dùng: hiện NGUYÊN VĂN, không kèm tên lệnh / mã lỗi / giờ
function ctlLog(ten, j) {
    let text = `${ten}: ` + (j.mo ? "OK" : j.ok
        ? "ACK" + (j.info ? " " + j.info : "")
        : `NAK/LỖI ${j.ma_loi}` + (CTL_MA[j.ma_loi] ? " – " + CTL_MA[j.ma_loi] : ""));
    const them = !j.ok && j.ma_loi === "STATE" && ten.indexOf("GOTO") === 0 ? ctlStartWhy() : "";
    if (them) text += "\n" + them;
    if (!j.ok && (j.ma_loi === "CHAN" || j.ma_loi === "LECH") && j.info) text += "\n" + j.info;
    if (j.bao) text = j.bao;
    const cau = !j.ok && j.cau;                  // PAUSE / STOP: câu theo đúng trạng thái xe
    if (cau) text = `${ten}: NAK/LỖI ${j.ma_loi} – ${cau.chu}`;
    ctlGhi(text, cau ? cau.muc !== "xanh" : !j.ok);
    // trả lời nằm ở thẻ Sự kiện: lỗi thì nhắc ngay tại thẻ Điều khiển
    if (!j.ok) $("ctl-msg").textContent = j.bao || (cau && cau.chu) || `${new Date().toLocaleTimeString()}  ${text}`;
}

// Lệnh CHẠY bị máy chủ từ chối vì chưa xác nhận phòng: hỏi (phong.js), xác nhận thì gửi lại ĐÚNG lệnh đó một lần.
// PAUSE / STOP đi thẳng và đóng luôn câu hỏi đang treo (= Huỷ).
async function ctlPost(path, body, method) {
    if ((path === "pause" || path === "stop") && typeof giuTha === "function") giuTha("");
    if ((path === "pause" || path === "stop" || path === "route_cancel") && typeof hoiHuy === "function")
        hoiHuy("xn");
    const j = await ctlGui(path, body, method);
    if (!j || j.ma_loi !== "CHUA_XN" || typeof phXacNhan !== "function") return j;
    ctlChoXn++;
    ctlListSig = "";
    ctlRender();                                 // ghi đúng lý do khoá trong lúc chờ
    const dung = await phXacNhan(j.xn);
    ctlChoXn--;
    if (!dung) return { ok: false, ma_loi: "HUY", bao: "Đã huỷ: chưa xác nhận phòng" };
    const k = await ctlGui("xac_nhan", { phien: j.xn.phien });
    return k.ok ? ctlGui(path, body, method) : k;
}

async function ctlGui(path, body, method) {
    let r = null;
    try {
        r = await fetch("/api/ctl/" + path, {
            method: method || "POST", headers: { "Content-Type": "application/json" },
            body: JSON.stringify(Object.assign({ cid: ctlCid },
                path === "goto" || path === "route" || (path === "points" && !method) || method === "POST"
                    ? { ban_do: ctlBanDo() } : {}, body || {})) });
        return await r.json();
    } catch (e) {
        return { ok: false, ma_loi: r ? "LOI_MAY_CHU" : "MANG" };      // có trả lời nhưng không phải JSON = lỗi trong máy chủ
    }
}

async function ctlSend(ten, path, body) {
    $("ctl-msg").textContent = `đang gửi ${ten}…`;
    const j = await ctlPost(path, body);
    $("ctl-msg").textContent = "";
    if ((ten === "PAUSE" || ten === "STOP") && typeof dbHien === "function") j.cau = dbHien(ten, j);     // dung_bao.js
    ctlLog(ten, j);
    return j;
}

// đóng hộp xác nhận: bỏ đánh dấu CHƯA gửi (đích đang chạy không đụng)
function ctlConfirmClose() {
    const mo = ctlAskYes !== null;
    ctlAskYes = null;
    $("ctl-confirm").hidden = true;
    if (ctlMark && ctlMark.mode === "chon") ctlMark = null;
    ctlSangTat("goto");
    if (mo && ctlAskReopen && typeof setPanel === "function") setPanel("ctl", false);
}

// hộp xác nhận nổi trên bản đồ; màn hẹp đóng ngăn kéo để thấy, trả lời xong mở lại
// tuDo: việc không làm xe chạy (đổi tốc độ), trả lời được cả khi web đang khoá lệnh / xem map khác
function ctlAsk(text, nutOk, cls, onYes, tuDo = false) {
    ctlConfirmClose();
    ctlAskYes = onYes;
    ctlAskTuDo = tuDo;
    ctlAskReopen = ctlNarrow() && typeof setPanel === "function";
    if (ctlAskReopen) setPanel("", false);
    $("ctl-ask").textContent = text;
    $("ctl-yes").textContent = nutOk;
    $("ctl-confirm").className = cls;
    $("ctl-confirm").hidden = false;
}

function ctlPickSet(on) {
    ctlPicking = !!on;
    if (ctlPicking && typeof setTool === "function") setTool("");     // tắt công cụ vẽ
    ctlConfirmClose();
    const b = $("ctl-pick");
    b.classList.toggle("active", ctlPicking);
    if (b.setAttribute) b.setAttribute("aria-pressed", ctlPicking ? "true" : "false");
    $("ctl-msg").textContent = "";
    $("ctl-moc-nhac").hidden = !ctlPicking;
    ctlDraw();
}

function ctlAdopt(ds) {
    ctlList = ds.diem.map(ctlChep);
    ctlListVer = ds.ver || 0;
}

// gửi một thay đổi danh sách; lần lượt để thứ tự điểm ở máy chủ đúng thứ tự bấm
function ctlEdit(method, body) {
    ctlPending++;
    ctlQueue = ctlQueue.then(() => ctlPost("points", body, method)).then(j => {
        ctlPending--;
        if (!j.ok) {
            $("ctl-msg").textContent = "Máy chủ không nhận thay đổi: " + (CTL_MA[j.ma_loi] || j.ma_loi);
            if (j.diem) ctlAdopt(j);
            else ctlListVer = 0;                 // khung live kế tiếp đồng bộ lại
        } else if (!ctlPending && j.diem && j.ver > ctlListVer) {
            ctlAdopt(j);
        }
        ctlRender();
        ctlDraw();
    });
}

function ctlListChanged() {
    if (ctlRoute) ctlEdited = ctlRoute.id;
    ctlRender();
    ctlDraw();
}

// trả về "" nếu thêm được, ngược lại lý do
function ctlAdd(i, j) {
    if (ctlBanWhy()) return (ctlChoLy() || ctlBanWhy().toLowerCase()) + ": danh sách bị khoá";
    if (ctlList.length >= CTL_MAX_DIEM) return `đã đủ ${CTL_MAX_DIEM} điểm`;
    if (ctlList.length && ctlCung(ctlList[ctlList.length - 1], { i, j })) return `ô (${i}, ${j}) trùng điểm liền trước`;
    if (ctlBiChan(i, j)) return `ô (${i}, ${j}) nằm trong vùng chướng ngại chặn: không thêm mốc`;
    ctlList.push({ i, j });
    ctlEdit("POST", { i, j });
    ctlListChanged();
    return "";
}

// "Gỡ chặn": máy chủ xoá đúng các ô ToF tự động đang chặn mốc k, rồi mọi tab tự tải lại hình (vatOnLive)
async function ctlGoChan(k) {
    if (ctlBanWhy() || !ctlReady() || ctlXemKhac() || !ctlList[k]) return;
    const ten = ctlNhan(k), j = await ctlPost("go_chan", { k, o: ctlList[k] });
    $("ctl-msg").textContent = !j.ok ? `Gỡ chặn ${ten}: ${j.info || j.ma_loi}`
        : `Đã xoá ${j.xoa} ô ToF chặn mốc ${ten}` + (j.con_khoa ? `, còn ${j.con_khoa} ô đang khoá` : "");
    ctlPlanKey = "";
    ctlPlanPoll();
}

function ctlRemove(k) {
    if (ctlBanWhy() || !ctlReady() || !ctlList[k]) return;
    ctlConfirmClose();
    ctlEdit("DELETE", { k, o: ctlList[k] });
    ctlList.splice(k, 1);
    ctlListChanged();
}

// map.js gọi khi bấm chuột trái; true = đã nhận (không chọn / vẽ hình)
function ctlPickDown(e) {
    if (!ctlPicking || !ctlInfo) return false;
    const o = ctlInfo.o;
    const [mx, my] = canvasToMm(e.offsetX, e.offsetY);
    const i = Math.floor((mx - o.x0_mm) / o.cell_mm), j = Math.floor((my - o.y0_mm) / o.cell_mm);
    ctlConfirmClose();
    if (!ctlTrongKhung(i, j)) {
        $("ctl-msg").textContent = `ô (${i}, ${j}) không chọn được`;
        ctlDraw();
        return true;
    }
    const why = ctlAdd(i, j);
    $("ctl-msg").textContent = why || `Đã thêm ${ctlNhan(ctlList.length - 1)} ô (${i}, ${j}).`;
    // mốc bị xoá (tab này, máy khác, máy chủ không nhận) thì thôi sáng
    if (!why && typeof oSangDat === "function") oSangDat("moc", () => ctlList.some(c => c.i === i && c.j === j) ? [i, j] : false);
    return true;
}

// "Đi ngay": GOTO đơn, vẫn phải xác nhận
function ctlGoNow(k) {
    const c = ctlList[k];
    if (!c || ctlBanWhy() || !ctlReady() || ctlLocked || ctlXemKhac()) return;
    ctlPickSet(false);
    let cls = "duoi";
    if (typeof view !== "undefined") {
        const o = ctlInfo.o;
        cls = mmToCanvas(0, o.y0_mm + (c.j + .5) * o.cell_mm)[1] > view.h / 2 ? "tren" : "duoi";
    }
    ctlAsk(`Đi tới điểm ${ctlNhan(k)}, ô (${c.i}, ${c.j})?`, "Gửi GOTO", cls, async () => {
        const m = ctlMark = { cell: [c.i, c.j], mode: "gui", t0: Date.now() };
        ctlDraw();
        $("ctl-msg").textContent = "đang gửi…";
        const j = await ctlPost("goto", { i: c.i, j: c.j });
        $("ctl-msg").textContent = "";
        if (j.lo_trinh) {                        // có chướng ngại: máy chủ chạy như lộ trình một mốc
            if (ctlMark === m) ctlMark = null;
            ctlRouteUpdate(j.lo_trinh);          // gồm cả trả lời GOTO đầu
            ctlRender();
            ctlDraw();
            return;
        }
        ctlLog(`GOTO ${ctlNhan(k)} (${c.i}, ${c.j})`, j);
        if (ctlMark !== m) return;               // đã STOP / đi điểm khác trong lúc chờ
        if (j.ok) m.mode = "chay";
        else ctlMark = null;                     // NAK / lỗi: không coi là đích đang chạy
        ctlDraw();
    });
    ctlMark = { cell: [c.i, c.j], mode: "chon", t0: 0 };
    if (typeof oSangDat === "function") oSangDat("goto", () => [c.i, c.j]);
    ctlDraw();
}

function ctlRunRoute() {
    if (!ctlList.length || ctlBanWhy() || !ctlReady() || ctlLocked || ctlXemKhac()) return;
    ctlPickSet(false);
    const trung = ctlList.findIndex((c, k) => k && ctlCung(c, ctlList[k - 1]));
    if (trung > 0) {                             // chỉ xảy ra sau khi xoá điểm ở giữa
        $("ctl-msg").textContent = `Điểm ${ctlNhan(trung)} trùng điểm liền trước – xoá một điểm rồi chạy.`;
        return;
    }
    let soVong = 1;
    if (ctlLoop && !ctlLoopWhy()) {
        if ($("ctl-lientuc").checked) soVong = CTL_LIEN_TUC;
        else {
            soVong = Number($("ctl-vong").value);
            if (!Number.isSafeInteger(soVong) || soVong < 2) {
                $("ctl-msg").textContent = "Số vòng phải là số nguyên từ 2 trở lên.";
                return;
            }
        }
    }
    // KHÔNG hộp xác nhận (người dùng yêu cầu): bấm là chạy. Máy chủ ghi "Bắt đầu lộ trình …" vào Sự kiện.
    ctlSendRoute(ctlList.map(ctlChep), soVong);
}

async function ctlSendRoute(diem, soVong) {
    ctlRouteSent = true;                         // khoá nút ngay: bấm hai lần không gửi hai lộ trình
    ctlMark = null;
    ctlSangTat("moc");
    ctlRender();
    const j = await ctlPost("route", { diem, so_vong: soVong });
    ctlRouteSent = false;
    if (j.lo_trinh) ctlRouteUpdate(j.lo_trinh);          // gồm cả trả lời GOTO chặng đầu
    if (!j.lo_trinh || j.ma_loi === "CHAN") ctlLog("Chạy lộ trình", j);
    ctlRender();
    ctlDraw();
}

// Lớp "Mốc" (lotrinh_ve.js): mốc có nhãn a, b, c… Đang tới = viền gấp đôi; đã tới = mờ nếu bật ô đó.
function drawCtlDich() {
    if (!ctlList.length || !ctlInfo || (typeof LT !== "undefined" && !LT.moc.hien)) return;
    const l = typeof LT !== "undefined" ? LT.moc : { hinh: "tron", mau: "", co: CTL_MOC_MM, alpha: 1, chu: true, mo: false };
    const mauLop = l.mau || TH.pick;
    const o = ctlInfo.o;
    const tam = c => mmToCanvas(o.x0_mm + (c.i + .5) * o.cell_mm, o.y0_mm + (c.j + .5) * o.cell_mm);
    const p = ctlProgress();
    const toi = k => k === p.toi || (!ctlRunning() && ctlMark && ctlMark.mode === "chay" && ctlSame(ctlMark.cell, [ctlList[k].i, ctlList[k].j]));
    ctx.save();
    ctx.setLineDash([]);            // đường nối mốc: lớp "Lộ trình dự kiến" (lotrinh_ve.js)
    const o2 = new Map();                        // nhiều điểm cùng ô: gộp nhãn "A,C"
    ctlList.forEach((c, k) => {
        const key = c.i + "," + c.j;
        if (!o2.has(key)) o2.set(key, { c, ks: [] });
        o2.get(key).ks.push(k);
    });
    // cỡ THẬT (mm, thuộc tính lớp "Mốc"); chữ co theo, tối thiểu 9 px
    const co = sanPx(l.co), r = co / 2;
    ctx.font = `700 ${Math.max(9, Math.round(co * 0.55))}px system-ui, sans-serif`;
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    for (const { c, ks } of o2.values()) {
        const [x, y] = tam(c), dam = ks.some(toi);
        ctx.globalAlpha = l.alpha * (l.mo && !dam && ks.every(k => k < p.xong) ? .35 : 1);
        // mốc ngoài diện tích chạy: luôn đỏ, bất kể màu của lớp
        const mau = ks.some(k => ctlNgoai(ctlList[k])) ? TH.bad : mauLop, day = Math.max(1, r / 6) * (dam ? 2 : 1);
        let tx = x, ty = y, mauChu = TH.fg;
        if (l.hinh === "tron" || l.hinh === "vuong") {              // nền đặc để chữ đọc được trên lưới
            ctx.beginPath();
            if (l.hinh === "tron") ctx.arc(x, y, r, 0, 2 * Math.PI); else ctx.rect(x - r, y - r, co, co);
            ctx.fillStyle = TH.bg; ctx.fill();
            ctx.lineWidth = day; ctx.strokeStyle = mau; ctx.stroke();
        } else {
            drawMoc(l.hinh, x, y, r, mau, day);
            if (l.hinh === "ghim") { ty = y - 1.8 * r; mauChu = themeTextOn(mau, TH.bg); }
            else if (l.hinh === "co") ty = y + r;
            else if (l.hinh === "chu_thap") { tx = x + .7 * r; ty = y - .7 * r; }
        }
        if (ks.some(k => ctlTofChan(ctlList[k]))) {                  // bị ô ToF chặn: thêm viền cam ngoài hình mốc
            const d = Math.max(2, r / 5);
            ctx.beginPath();
            if (l.hinh === "vuong") ctx.rect(x - r - d, y - r - d, co + 2 * d, co + 2 * d); else ctx.arc(x, y, r + d, 0, 2 * Math.PI);
            ctx.lineWidth = d; ctx.strokeStyle = TH.warn; ctx.stroke();
        }
        if (l.chu) { ctx.fillStyle = mauChu; ctx.fillText(ks.map(ctlNhan).join(), tx, ty); }
    }
    ctx.restore();
}

// Lớp điều khiển trên bản đồ: khi chọn đích thì làm mờ ngoài vùng + viền ô thường 1 px;
// ô đích (nếu có) viền 2 px màu nhấn, nét đứt khi là "đích đang chạy". Độ dày theo px màn hình ở mọi mức zoom.
function drawCtlPick() {
    if (!ctlInfo || (!ctlPicking && !ctlMark)) return;
    const o = ctlInfo.o;
    const canh = (i, j) => mmToCanvas(o.x0_mm + i * o.cell_mm, o.y0_mm + j * o.cell_mm);
    const vien = (i, j) => {
        const [ax, ay] = canh(i, j + 1), [bx, by] = canh(i + 1, j);
        ctx.strokeRect(ax + 1, ay + 1, bx - ax - 2, by - ay - 2);
    };
    ctx.save();
    ctx.setLineDash([]);
    if (ctlPicking) {
        // mờ TOÀN BỘ trừ các ô lập đường (đa giác vuông): một path, tô kiểu "evenodd"
        ctx.fillStyle = TH.pickDim;
        ctx.beginPath();
        ctx.rect(-view.w, -view.h, 3 * view.w, 3 * view.h);      // dư ra ngoài: lớp lưu sẵn có lề (muot.js)
        for (const [i, j] of ((o && o.o_lap) || [])) {
            const [ax, ay] = canh(i, j + 1), [bx, by] = canh(i + 1, j);
            ctx.rect(ax, ay, bx - ax, by - ay);
        }
        ctx.fill("evenodd");
        ctx.strokeStyle = TH.grid;
        ctx.lineWidth = 1;
        for (const [i, j] of ((o && o.o_lap) || [])) vien(i, j);
    }
    if (ctlMark && (typeof LT === "undefined" || LT.vt.hien)) {
        ctx.strokeStyle = TH.pick;
        ctx.lineWidth = 2;
        ctx.setLineDash(ctlMark.mode === "chay" ? [6, 4] : []);
        vien(ctlMark.cell[0], ctlMark.cell[1]);
        ctx.setLineDash([]);
    }
    ctx.restore();
}

$("ctl-stop").addEventListener("click", async () => {
    if (!ctlReady()) return;
    if (ctlLocked) {
        const j = await ctlPost("unlock");
        ctlLog("Mở khoá web (không gửi gì tới xe)", j.ok ? { ok: true, mo: true } : j);
        if (j.ok) ctlSetLock(false);
        ctlRender();
        return;
    }
    await ctlStop();
});

// gửi STOP; ESP ACK thì máy chủ khoá web. -> true nếu được xác nhận
async function ctlStop() {
    ctlPickSet(false);
    const j = await ctlSend("STOP", "stop");
    if (j.ok) { ctlSetLock(true); ctlMark = null; ctlDraw(); }
    else $("ctl-msg").textContent = (j.cau ? j.cau.chu : `STOP: ${CTL_MA[j.ma_loi] || j.ma_loi}.`) + " Web CHƯA khoá lệnh.";
    ctlRender();
    return j.ok;
}

// PAUSE / STOP cố định ngoài ngăn kéo: cặp DUY NHẤT của trang, hiện ở mọi độ rộng. STOP ở đây LUÔN gửi STOP (kể cả khi web đang khoá, không mở khoá).
// Kết quả hiện ở băng #dung-bao trên bản đồ (dung_bao.js) vì ngăn kéo có thể đang đóng.
$("noi-pause").addEventListener("click", () => { if (ctlReady()) ctlSend("PAUSE", "pause"); });
$("noi-stop").addEventListener("click", () => { if (ctlReady()) ctlStop(); });
$("map-khac-ve").addEventListener("click", async () => {
    const d = ctlInfo && ctlInfo.map_dung;
    if (!d || typeof phMoBanDo !== "function") return;
    await phMoBanDo(d.file);                      // bản nháp của bản đang xem đã tự cất trong trình duyệt
    ctlRender();
    ctlDraw();
});

$("ctl-tiep").addEventListener("click", ctlTiep);
$("ctl-loop").addEventListener("click", () => {
    if (ctlLoopWhy()) return;
    ctlLoop = !ctlLoop;                          // chỉ đổi cách chạy, không gửi gì
    ctlRender();
});
$("ctl-lientuc").checked = false;             // trình duyệt không được tự điền lại
$("ctl-lientuc").addEventListener("change", () => ctlRender());
$("ctl-quet").addEventListener("change", () => ctlQuetGui($("ctl-quet").checked));
$("ctl-quet-r-dat").addEventListener("click", () => ctlQuetRGui(vttSo("ctl-quet-r")));
$("ctl-quet-r-md").addEventListener("click", () => ctlQuetRGui(null));
$("ctl-quet-r").addEventListener("input", ctlQuetRDoi);
$("ctl-quet-r").addEventListener("focus", ctlQuetRHuyHen);
$("ctl-quet-r").addEventListener("blur", ctlQuetRHenBo);
$("ctl-quet-r").addEventListener("wheel", ctlQuetRCuon, { passive: false });
$("ctl-quet-r").addEventListener("beforeinput", ctlQuetRPhay);
$("ctl-ne").addEventListener("change", () => ctlNeGui({ bat: $("ctl-ne").checked }));
let ctlNeVua = false;                            // rời ô số đã gửi rồi: bấm "Đặt" ngay sau đó không gửi lần hai
$("ctl-ne-cho").addEventListener("input", () => { ctlNeVua = false; });
$("ctl-ne-cho").addEventListener("change", () => { ctlNeVua = true; ctlNeGui({ cho_s: vttSo("ctl-ne-cho") }); });
$("ctl-ne-dat").addEventListener("click", () => { if (!ctlNeVua) ctlNeGui({ cho_s: vttSo("ctl-ne-cho") }); ctlNeVua = false; });
$("ctl-ne-md").addEventListener("click", () => { ctlNeVua = false; if (ctlInfo && ctlInfo.tu_ne) ctlNeGui({ cho_s: ctlInfo.tu_ne.md }); });
$("ctl-v-200").addEventListener("click", () => ctlVPost({ ve_200: true }, 200));
$("ctl-v-dat").addEventListener("click", () => ctlVGui(vttSo("ctl-v-o")));
$("ctl-v-o").addEventListener("input", () => { ctlVSua = true; ctlVMsg = ""; ctlVRender(); });
$("ctl-cho-dat").addEventListener("click", () => ctlChoGui(vttSo("ctl-cho")));
$("ctl-cho-md").addEventListener("click", () => ctlChoGui(null));
$("ctl-cho").addEventListener("input", () => { ctlChoMsg = ""; ctlChoRender(); });
$("ctl-pick").addEventListener("click", () => {
    if (!ctlReady() || ctlLocked || ctlRunning()) return;
    if (!ctlPicking && typeof vttDong === "function") vttDong();     // hai chế độ cùng dùng cú chạm ô
    ctlPickSet(!ctlPicking);
    // màn hẹp: đóng ngăn kéo để thấy bản đồ mà chạm ô
    if (ctlPicking && ctlNarrow() && typeof setPanel === "function") setPanel("", false);
});
$("ctl-no").addEventListener("click", () => { ctlConfirmClose(); ctlDraw(); });
$("ctl-yes").addEventListener("click", () => {
    const fn = ctlAskYes;
    if (!fn) return;
    if (!ctlReady() || (!ctlAskTuDo && (ctlLocked || ctlXemKhac()))) { ctlConfirmClose(); ctlDraw(); return; }
    ctlMark = null;                              // fn tự đặt dấu mới nếu cần
    ctlConfirmClose();
    fn();
});
$("ctl-run").addEventListener("click", ctlRunRoute);
$("ctl-clear").addEventListener("click", () => {
    if (ctlBanWhy() || !ctlReady()) return;
    ctlConfirmClose();
    ctlEdit("DELETE", { tat_ca: true });
    ctlList = [];
    ctlListChanged();
});
$("ctl-cancel").addEventListener("click", async () => {
    if (!ctlReady()) return;
    const j = await ctlPost("route_cancel");
    if (!j.ok) { ctlLog("Huỷ lộ trình", j); return; }
    ctlRouteUpdate(j.lo_trinh);
    const p = j.pause;                           // null = xe không chạy, máy chủ không gửi gì
    if (p && typeof dbHien === "function") p.cau = dbHien("PAUSE", p);
    if (p) ctlLog("PAUSE (huỷ lộ trình)", p);
    const cau = p && p.cau ? p.cau.chu : "";
    $("ctl-msg").textContent = !p ? "Đã huỷ lộ trình (xe không chạy, không gửi gì)."
        : j.tu_choi ? `LỖI: KHÔNG huỷ được lộ trình – ESP từ chối PAUSE (NAK ${p.ma_loi}). Lộ trình chưa huỷ: bấm STOP để huỷ. ${cau}`
        : p.ok ? "Đã gửi PAUSE và huỷ lộ trình. POSE rồi bấm Chạy mốc hiện tại."
        : `Đã huỷ lộ trình. ${cau}`;
    ctlRender();
    ctlDraw();
});
ctlRender();
