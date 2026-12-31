// Nút POSE của thẻ Điều khiển (gộp thao tác 25/12/2026). Màu nút POSE = trạng thái xe (ctlCanPose, ctlPoseWhy trong ctl.js).
//   1. bấm POSE: hiện "Từ map" / "Từ cam"   2. bấm một nút (xanh): chờ chạm ô / chờ pose camera
//   3. đủ x, y, θ (cam + "?"): bấm lại CHÍNH nút đó = xác nhận, gửi `pose`   4. ESP nhận thì đóng, lỗi thì giữ nút cam
// "Từ lượt đo cuối" (khối Vị trí thực tế) là cách thứ ba, vào thẳng bước 3. Chỉ vttXacNhan() gửi lệnh; mọi đường khác không gửi gì.
const VTT_CAP = ["ctl-px", "ctl-py", "ctl-pth"];
const VTT_NUT = { map: ["ctl-pose-chon", "Từ map"], cam: ["ctl-pose-cam", "Từ cam"], do: ["ctl-pose-do", "Từ lượt đo cuối"] };
const VTT_DUP_MS = 500;      // vừa sang bước 3: bỏ qua lần bấm trong khoảng này (bấm đúp)
const VTT_CAM_HAN_MS = 10000;                 // pose lấy từ camera cũ hơn thì phải lấy lại
const VTT_LAN_V = 10, VTT_LAN_W = 30;         // |v| mm/s, |w| mrad/s: xe đang di chuyển (cùng ngưỡng máy chủ)
const VTT_LECH_MM = 20, VTT_LECH_DEG = 2;     // $ODO đổi quá mức này từ lúc lấy: xe đã di chuyển
let vttMo = false;           // đang hiện hai nút
let vttCach = "";            // "" | map | cam | do
let vttBuoc = 0;             // 0 đóng · 1 chọn cách · 2 chờ x, y, θ · 3 đã có, chờ xác nhận
let vttNguon = "tay";        // tay | camera | camera tham khảo | ô | đo thước (gửi kèm lệnh pose để ghi sự kiện)
let vttChoose = false;       // đang nhận cú chạm ô trên bản đồ ("Từ map", bước 2 và 3)
let vttT0 = 0;               // lúc sang bước 3 / lúc ESP từ chối
let vttTLay = 0;             // lúc lấy pose camera
let vttXe = null;            // $ODO lúc lấy pose camera
let vttTSua = 0;             // lần cuối pose của xe được sửa (POSE_FIX)
let vttTkChu = "";           // pose vừa lấy là THAM KHẢO: tag đã dùng
let vttBao = "";             // "Từ cam" hết hạn: vì sao; bấm lại nút để lấy pose khác
let vttLoi = "";             // ESP / máy chủ không nhận lần gửi vừa rồi
let vttTin = "";             // câu báo tự ẩn sau khi đóng
let vttTinLan = 0;
let vttDangGui = false;
let vttLuot = 0;             // tăng mỗi lần đóng: trả lời của lượt cũ không đụng lượt mới
let vttLanT = 0;             // lần cuối thấy xe di chuyển
let vttMapDung = null;       // bản đồ đang dùng trên Pi
let vttCamLy = "chờ máy chủ";   // camera chưa có pose: vì sao
let vttDo = null;            // dòng đo thước mới nhất hôm nay (máy chủ)
let vttLan = 0;

function vttSo(id) {
    const s = String($(id).value).trim();
    return s === "" ? NaN : Number(s.replace(",", "."));
}

const vttChuSo = v => String(v).replace("-", "−").replace(".", ",");
const vttChuPose = p => `(${vttChuSo(p.x_mm)}; ${vttChuSo(p.y_mm)}; ${vttChuSo(p.th_deg)}°)`;

// ba ô -> { p } gửi được, hoặc { loi }
function vttKiem() {
    const x = Math.round(vttSo("ctl-px")), y = Math.round(vttSo("ctl-py")), th = vttSo("ctl-pth");
    if (!isFinite(x) || !isFinite(y) || !isFinite(th)) return { loi: "Nhập đủ x, y, θ bằng số" };
    if (Math.abs(th) > 180) return { loi: "θ phải trong −180…180" };
    const k = ctlInfo && ctlInfo.khung ? tkDG(ctlInfo.khung) : null;       // chưa có: máy chủ vẫn kiểm
    if (k && !tkTrong(k, x, y) && tkCachBien2(k, x, y) > 0) {
        const b = tkBao4(k);
        return { loi: `Ngoài diện tích chạy (bao x ${b.x_min_mm}…${b.x_max_mm}, y ${b.y_min_mm}…${b.y_max_mm})` };
    }
    return { p: { x_mm: x, y_mm: y, th_deg: Math.round(th * 10) / 10 } };
}

// -> [chữ, vàng?] của dòng chú thích dưới nút
function vttChu(why) {
    if (why) return [why, false];
    if (vttTin) return [vttTin, false];
    if (!vttMo) return [ctlCanPose() ? "Cần đặt pose: " + ctlCanPose() : "Xe đang có pose", false];
    if (vttDangGui) return ["Đang gửi…", false];
    if (vttBuoc === 1) return ["Chọn cách đặt pose", false];
    if (vttBuoc === 2) return [vttCach === "map" ? "Chạm một ô trên bản đồ" : vttBao || `Chưa lấy được: ${vttCamLy}`, false];
    const k = vttKiem(), dong = [];
    dong.push(vttLoi ? `Lỗi: ${vttLoi}. Bấm lại để gửi lại` : k.loi || `Đặt ${vttChuPose(k.p)}? Bấm lại để xác nhận`);
    if (vttCach === "cam") {
        const giay = `lấy ${Math.max(0, Math.floor((Date.now() - vttTLay) / 1000))} s trước`;
        dong.push(vttTkChu ? `Tham khảo: ${vttTkChu}, có thể lệch nhiều · ${giay}` : `Camera, ${giay}`);
    }
    if (vttCach === "do" && vttDo) dong.push(`Lượt đo ${vttDo.gio} (${vttDo.tep})`);
    return [dong.join("\n"), vttCach === "cam" && !!vttTkChu];
}

// số dòng giữ chỗ của dòng chú thích (style.css .d3 / .d4 / .d5; rỗng = 2). Không đổi trong suốt lúc ba ô x, y, θ đang hiện
function vttCao() {
    if (vttCach === "do") return " d3";
    return vttCach !== "cam" ? "" : vttBuoc !== 3 ? " d5" : !vttTkChu ? " d3" : vttTkChu.split("ID").length <= 4 ? " d4" : " d5";
}

const vttLop = (e, lop) => { if (e.className !== lop) e.className = lop; };      // ghi lại y hệt cũng làm trình duyệt tính lại kiểu

function vttRender() {
    const why = ctlPoseWhy();
    if (why && vttMo) { vttDong(); return; }              // xe chạy, mất quyền, khoá web, mất liên kết: huỷ
    if (vttHetHan()) return;
    const b = $("ctl-pose");
    b.disabled = !!why;
    vttLop(b, why ? "" : ctlCanPose() ? "trang" : "xanh");
    b.title = why || (vttMo ? "Bấm để huỷ, không gửi gì" : "Đặt pose cho xe");
    $("ctl-pose-hai").hidden = !vttMo;
    $("ctl-pose-o").hidden = vttBuoc !== 3;
    const du = vttBuoc === 3 && !vttKiem().loi;
    for (const c in VTT_NUT) {
        const n = $(VTT_NUT[c][0]), chon = vttCach === c;
        vttLop(n, !chon ? "trang" : du ? "cam" : "chon");
        ctlChuDoi(VTT_NUT[c][0], VTT_NUT[c][1] + (chon && du ? " ?" : ""));
        n.setAttribute("aria-pressed", String(chon));
    }
    $("ctl-pose-do").disabled = !!why || (!vttDo && vttCach !== "do");
    const [chu, vang] = vttChu(why), e = $("ctl-pose-note");
    if (e.textContent !== chu) e.textContent = e.title = chu;
    vttLop(e, "ctl-pose-chu" + vttCao() + (vang ? " canh" : ""));
    ctlChuDoi("ctl-pose-do-chu", vttCach === "do" ? chu : "");
    $("ctl-pose-do-chu").hidden = vttCach !== "do";
}

// bỏ x, y, θ và mọi hình xem trước của cách đang chọn
function vttBo(quen) {
    for (const id of VTT_CAP) $(id).value = "";
    vttGocVe();
    vttNguon = "tay";
    vttChoose = false;
    vttTkChu = vttBao = vttLoi = "";
    vttXe = null;
    if (typeof oSangTat === "function") oSangTat("pose");
    vttNonTat(quen);
}

// đóng hai nút, không gửi gì
function vttDong(quen) {
    const mo = vttMo;
    vttMo = false;
    vttCach = "";
    vttBuoc = 0;
    if (mo) vttLuot++;
    if (mo || quen) vttBo(quen);
    vttRender();
}

function vttPoseBam() {
    if (vttDangGui || ctlPoseWhy()) return;
    if (vttMo) { vttDong(); return; }
    vttTin = "";
    vttMo = true;
    vttBuoc = 1;
    vttRender();
}

function vttBam(cach) {
    if (vttDangGui || ctlPoseWhy()) return;
    if (cach === vttCach) {
        if (vttBuoc === 3) return vttXacNhan();
        if (cach === "cam" && vttBao) vttCamLay();
        return;
    }
    if (cach === "do" && !vttDo) return;
    vttBo();
    vttTin = "";
    vttMo = true;
    vttCach = cach;
    vttBuoc = 2;
    if (cach === "cam") return vttCamLay();
    if (cach === "do") return vttDien(vttDo.x_mm, vttDo.y_mm, vttDo.th_deg, "đo thước");
    if (ctlPickOn()) ctlPickSet(false);
    vttChoose = true;
    vttRender();
    if (ctlNarrow() && typeof setPanel === "function") setPanel("", false);     // màn hẹp: ngăn kéo che bản đồ
}

async function vttXacNhan() {
    if (vttDangGui || Date.now() - vttT0 < VTT_DUP_MS) return;
    if (ctlPoseWhy()) { vttDong(); return; }
    if (vttHetHan()) return;
    const k = vttKiem(), luot = vttLuot;
    if (k.loi) { vttRender(); return; }
    vttLoi = "";
    vttDangGui = true;
    vttRender();
    const j = await ctlPost("pose", Object.assign({ nguon: vttNguon }, k.p));
    vttDangGui = false;
    const con = vttMo && luot === vttLuot;
    if (j.ok) {                                      // khung live kế tiếp nói lại đúng như vậy
        if (ctlInfo) { ctlInfo.can_pose = false; if (ctlInfo.tien_do) ctlInfo.tien_do.pose_ok = true; }
        if (ctlSta && ctlSta.loc === 0) ctlSta.loc = 1;
        if (con) vttDong();
        vttTinDat(`Xe đã nhận pose ${vttChuPose(k.p)}`, 3000);
        ctlRender();
        return;
    }
    const ly = (["TIMEOUT", "LOI_SOCKET", "KHONG_NOI"].indexOf(j.ma_loi) < 0 && j.info) || CTL_MA[j.ma_loi] || j.info || j.ma_loi;
    if (con) { vttLoi = ly; vttT0 = Date.now(); vttRender(); }
    else vttTinDat(`Lỗi đặt pose: ${ly}`, 6000);     // đã đóng trong lúc chờ trả lời
}

function vttTinDat(chu, ms) {
    const lan = ++vttTinLan;
    vttTin = chu;
    vttRender();
    setTimeout(() => { if (lan === vttTinLan) { vttTin = ""; vttRender(); } }, ms);
}

// ----- "Từ cam": một lần lấy, giữ cố định; quá hạn hoặc xe di chuyển thì về bước 2, phải bấm lại để lấy pose khác -----
function vttCamLay() {
    vttBao = "";
    vttCamLy = "đang chờ camera";
    vttLan = 0;
    vttRender();
    vttTai();
}

function vttXeLan() {
    const p = ctlPose;
    return !!p && !(p.age_s > 2) && (Math.abs(p.v_mm_s) > VTT_LAN_V || Math.abs(p.w_mrad_s) > VTT_LAN_W);
}

function vttXeDi() {
    const p = ctlPose, a = vttXe;
    if (vttXeLan()) return true;
    if (!p || !a) return false;
    const dth = Math.abs(((p.th_mrad - a.th_mrad) * .18 / Math.PI + 540) % 360 - 180);
    return Math.hypot(p.x_mm - a.x_mm, p.y_mm - a.y_mm) > VTT_LECH_MM || dth > VTT_LECH_DEG;
}

function vttHetHan() {
    if (vttCach !== "cam" || vttBuoc !== 3 || vttDangGui) return false;
    const di = vttXeDi();
    if (!di && Date.now() - vttTLay <= VTT_CAM_HAN_MS) return false;
    vttBo();
    vttBuoc = 2;
    vttBao = (di ? "Xe đã di chuyển" : "Pose đã quá 10 s") + ". Bấm Từ cam để lấy lại";
    vttRender();
    return true;
}

function vttCamDen(j) {
    vttCamLy = j.cam_ly_do || "chưa có POSE";
    if (vttCach !== "cam" || vttBuoc !== 2 || vttBao) return;
    const c = j.camera || j.tham_khao;
    if (!c) return;
    // pose chụp trước lúc xe dừng hẳn thì không dùng
    if (vttXeLan() || (c.tuoi_s || 0) * 1000 > Date.now() - vttLanT) { vttCamLy = "xe vừa di chuyển, chờ ảnh mới"; return; }
    vttTkChu = j.camera ? "" : c.chu;
    vttTLay = vttTSua = Date.now();
    vttXe = ctlPose ? Object.assign({}, ctlPose) : null;
    vttDien(c.x_mm, c.y_mm, c.yaw_deg, j.camera ? "camera" : "camera tham khảo");
}

// đổi giá trị ở ba ô
function vttDoi() {
    vttLoi = "";
    vttNon = true;
    vttGocVe();
    vttRender();
    vttTagHoi();
    ctlDraw();                                  // ô tô sáng và nón đi theo x, y, θ
}

function vttDien(x, y, th, nguon) {
    [x, y, th].forEach((v, k) => { $(VTT_CAP[k]).value = v; });
    vttNguon = nguon;
    if (vttBuoc !== 3) { vttBuoc = 3; vttT0 = Date.now(); }
    vttDoi();
}

// "θ nhanh": một giá trị, ghi vào ô θ; θ khác bốn góc thì để "—"
function vttGoc() {
    if ($("ctl-pose-goc").value === "") return;
    $(VTT_CAP[2]).value = $("ctl-pose-goc").value;
    vttNguon = vttNguon === "ô" ? "ô" : "tay";
    vttDoi();
}
function vttGocVe() {
    const th = vttSo("ctl-pth");
    $("ctl-pose-goc").value = [0, 90, 180, -90].indexOf(th) < 0 ? "" : String(th);
}

// ----- Nón xem trước: hiện khi ba ô có pose, tắt khi bỏ pose. Không gửi gì tới xe -----
const VTT_TAG_TRE_MS = 150;  // gõ liên tục: chờ yên rồi mới hỏi máy chủ tag nào thấy được (nón thì vẽ ngay)
let vttNon = false;          // đang hiện nón của pose đang nhập
let vttNonCuoi = null;       // pose gần nhất đã hiện: chỗ đặt mẫu ở thẻ Hiển thị (lotrinh_ve.js)
let vttTag = null;           // {ids, …} của pose đang nhập; null = chưa có
let vttTagLan = 0, vttTagHen = null;

// pose trong ba ô; null khi thiếu / không phải số / θ ngoài −180…180 (nút POSE cũng không nhận)
function vttPose() {
    const [x_mm, y_mm, th_deg] = VTT_CAP.map(vttSo);
    return isFinite(x_mm) && isFinite(y_mm) && Math.abs(th_deg) <= 180 ? { x_mm, y_mm, th_deg } : null;
}

function vttNonTat(quen) {
    if (quen) vttNonCuoi = null;
    if (!vttNon) return;
    vttNon = false;
    vttTagHoi();
    ctlDraw();
}

function vttTagChu(chu) { $("ctl-pose-thay").textContent = $("ctl-pose-thay").title = chu || "Pose này thấy: –"; }

function vttTagHoi() {
    const p = vttNon ? vttPose() : null, lan = ++vttTagLan;
    vttTag = null;
    if (p) vttNonCuoi = p;
    if (vttTagHen !== null) { clearTimeout(vttTagHen); vttTagHen = null; }
    vttTagChu("");
    if (p && showPredict) vttTagHen = setTimeout(() => { vttTagHen = null; vttTagTai(p, lan); }, VTT_TAG_TRE_MS);
}

async function vttTagTai(p, lan) {
    let j = null;
    try { j = await (await fetch(`/api/live/thay?x_mm=${p.x_mm}&y_mm=${p.y_mm}&th_deg=${p.th_deg}`)).json(); } catch (e) {}
    if (lan !== vttTagLan) return;                       // pose đã đổi trong lúc chờ
    vttTag = j && j.ok ? j : null;
    vttTagChu(!vttTag ? "Chưa tính được số tag pose này thấy"
        : `Pose này thấy ${vttTag.ids.length} tag` + (vttTag.ids.length ? ": " + vttTag.ids.join(", ") : ""));
    ctlDraw();
}

function drawVttNon() {
    const p = vttNon ? vttPose() : null;
    if (!p) return;
    drawNonPose(p);
    if (showPredict && vttTag) veVongTag(vttTag.ids, TAG_VONG_POSE, nonVien("pose"), .25);     // ngoài khung tag dự đoán của xe thật
}

// ô chứa x, y đang nhập; null khi còn trống / chưa thành số
function vttO() {
    const x = vttSo("ctl-px"), y = vttSo("ctl-py"), o = ctlInfo && ctlInfo.o;
    return o && isFinite(x) && isFinite(y) ? [Math.floor((x - o.x0_mm) / o.cell_mm), Math.floor((y - o.y0_mm) / o.cell_mm)] : null;
}

// map.js gọi khi bấm chuột trái / chạm; true = đã nhận. Chạm ô khác thì đổi ô, giữ θ đang có
function vttPickDown(e) {
    if (!vttChoose || !ctlInfo) return false;
    if (vttDangGui) return true;
    if (ctlPoseWhy()) { vttDong(); return true; }
    const o = ctlInfo.o;
    const [mx, my] = canvasToMm(e.offsetX, e.offsetY);
    const i = Math.floor((mx - o.x0_mm) / o.cell_mm), j = Math.floor((my - o.y0_mm) / o.cell_mm);
    const th = vttSo("ctl-pth");
    vttDien(o.x0_mm + (i + .5) * o.cell_mm, o.y0_mm + (j + .5) * o.cell_mm, isFinite(th) ? th : 0, "ô");
    if (typeof oSangDat === "function") oSangDat("pose", vttO);
    if (ctlNarrow() && typeof setPanel === "function" && uiPanel !== "ctl") setPanel("ctl", false);     // mở lại để xác nhận
    return true;
}

async function vttTai() {
    if (Date.now() - vttLan < (vttCach === "cam" && vttBuoc === 2 ? 1000 : 3000)) return;
    vttLan = Date.now();
    try {
        const j = await (await fetch("/api/vitri")).json();
        vttDo = j.do_cuoi || null;
        vttCamDen(j);
    } catch (e) { vttCamLy = "mất kết nối máy chủ"; }
    vttRender();
}

// liên kết sang AGV Live (cổng 8083): host lấy từ địa chỉ đang mở, không ghi cứng IP
function vttLien() {
    const lien = $("vtt-lien");
    if (lien && typeof location !== "undefined") lien.href = `${location.protocol}//${location.hostname}:8083/#do-thuoc`;
}

// ctl.js gọi ngay khi có $ODO mới, trước khi vẽ lại nút: xe có đang / vừa di chuyển không
function vttTheoXe(d) {
    if (vttXeLan()) vttLanT = Date.now();
    // agv-loc vừa sửa pose của xe: $ODO nhảy mà xe đứng yên
    for (const f of (d && d.fixes) || []) {
        const t = Date.now() - f.age_s * 1000;
        if ((f.kind === "SET" || f.kind === "BLEND") && t > vttTSua + 300) {
            vttTSua = t;
            if (vttXe && ctlPose) vttXe = Object.assign({}, ctlPose);
        }
    }
}

// ctl.js gọi mỗi khung live
function vttOnLive(d) {
    const canh = (d && d.canh_vung) || "";
    $("vtt-canh").textContent = canh;
    $("vtt-canh").title = canh;
    $("vtt-canh").hidden = !canh;
    const m = ctlInfo && ctlInfo.map_dung && ctlInfo.map_dung.file;
    if (m && vttMapDung && m !== vttMapDung) vttDong(true);          // đổi bản đồ đang dùng (kể cả từ máy khác)
    if (m) vttMapDung = m;
    vttRender();
    vttTai();
}

(function () {
    if (!$("ctl-pose-hai")) return;
    $("ctl-pose").addEventListener("click", vttPoseBam);
    for (const c in VTT_NUT) $(VTT_NUT[c][0]).addEventListener("click", () => vttBam(c));
    $("ctl-pose-goc").addEventListener("change", vttGoc);
    for (const id of VTT_CAP) $(id).addEventListener("input", () => { vttNguon = "tay"; vttDoi(); });
    setInterval(vttRender, 1000);                // khung live ngừng tới: vẫn đếm giây, hết hạn, mờ nút
    vttLien();
    vttRender();
})();
