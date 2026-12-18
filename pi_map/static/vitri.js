// Khối "Vị trí thực tế" (thẻ Điều khiển): đặt pose tay, đo thước, bảng thống kê sai số.
// Đặt pose luôn qua xác nhận 2 bước tại chỗ rồi POST /api/ctl/pose; không tự gửi gì.
// Ô x, y, θ của khung POSE và của khối này là MỘT bộ giá trị: ghi qua vttDien / vttDongBo.
const VTT_CAP = [["vtt-x", "ctl-px"], ["vtt-y", "ctl-py"], ["vtt-th", "ctl-pth"]];
let vttNguon = "tay";        // tay | camera | ô | đo thước
let vttChoose = false;       // đang chờ bấm ô trên bản đồ
let vttCam = null;           // POSE camera mới nhất (máy chủ)
let vttKq = null;            // kết quả đo vừa lưu
let vttCho = null;           // pose đang chờ xác nhận
let vttLan = 0;

function vttSo(id) {
    const s = String($(id).value).trim();
    return s === "" ? NaN : Number(s.replace(",", "."));
}

function vttDatDuoc() {
    return !ctlPoseWhy();                       // cùng luật khoá với nút POSE (ctl.js)
}

function vttRender() {
    const duoc = vttDatDuoc();
    $("vtt-dat").disabled = !duoc;
    $("vtt-kq-dat").disabled = !duoc;
    $("vtt-cam").disabled = !vttCam;
    for (const id of ["vtt-chon", "ctl-pose-chon"]) $(id).setAttribute("aria-pressed", String(vttChoose));
    if (!duoc && vttCho) vttBoXacNhan();
}

// đổi giá trị ở bất kỳ đâu: câu hỏi xác nhận đang mở của cả hai khung không còn đúng
function vttDoi() {
    vttBoXacNhan();
    ctlPoseBo();
    ctlPoseMsg = "";
    ctlPoseRender();
}

function vttGhi(k, v) {
    for (const id of VTT_CAP[k]) $(id).value = v;
}

function vttDien(x, y, th, nguon) {
    [x, y, th].forEach((v, k) => vttGhi(k, v));
    vttNguon = nguon;
    vttDoi();
}

// gõ tay ở một ô: chép sang ô cùng cặp
function vttDongBo(k, id) {
    const v = $(id).value;
    for (const kia of VTT_CAP[k]) if (kia !== id) $(kia).value = v;
    vttNguon = "tay";
    vttDoi();
}

// "θ nhanh" (hai ô chọn, một giá trị)
function vttGoc(id) {
    const v = $(id).value;
    for (const s of ["vtt-goc", "ctl-pose-goc"]) $(s).value = v;
    vttGhi(2, v);
    vttDoi();
}

function vttBaoChon(chu) {
    $("vtt-msg").textContent = chu;
    ctlPoseMsg = chu;
    ctlPoseRender();
}

function vttBoXacNhan() {
    vttCho = null;
    $("vtt-xn").hidden = true;
}

// bước 1: đọc ba ô, hỏi lại ngay tại chỗ
function vttHoi() {
    const x = Math.round(vttSo("vtt-x")), y = Math.round(vttSo("vtt-y")), th = vttSo("vtt-th");
    if (!isFinite(x) || !isFinite(y) || !(Math.abs(th) <= 180)) {
        $("vtt-msg").textContent = "Nhập đủ x, y và θ (−180…180)";
        return;
    }
    if (!vttDatDuoc()) return;
    vttCho = { x_mm: x, y_mm: y, th_deg: Math.round(th * 10) / 10, nguon: vttNguon };
    $("vtt-hoi").textContent = `Đặt (${x}, ${y}, ${vttCho.th_deg}°)?`;
    $("vtt-xn").hidden = false;
    $("vtt-msg").textContent = "";
}

// bước 2
async function vttGui() {
    const p = vttCho;
    vttBoXacNhan();
    if (!p || !vttDatDuoc()) return;
    $("vtt-msg").textContent = "đang gửi…";
    const j = await ctlPost("pose", p);
    $("vtt-msg").textContent = j.ok ? "Đã đặt pose" : `Không đặt được: ${j.info || j.ma_loi}`;
}

function vttTuCam() {
    if (vttCam) vttDien(vttCam.x_mm, vttCam.y_mm, vttCam.yaw_deg, "camera");
}

function vttChonDat(on) {
    vttChoose = on;
    if (on && typeof ctlPickOn === "function" && ctlPickOn()) ctlPickSet(false);
    if (on) vttBaoChon("Bấm một ô trên bản đồ");
    for (const id of ["vtt-goc-hang", "ctl-pose-goc-hang"]) $(id).hidden = !on && vttNguon !== "ô";
    vttRender();
}

// map.js gọi khi bấm chuột trái; true = đã nhận
function vttPickDown(e) {
    if (!vttChoose || !ctlInfo) return false;
    const o = ctlInfo.o;
    const [mx, my] = canvasToMm(e.offsetX, e.offsetY);
    const i = Math.floor((mx - o.x0_mm) / o.cell_mm), j = Math.floor((my - o.y0_mm) / o.cell_mm);
    vttDien(o.x0_mm + (i + .5) * o.cell_mm, o.y0_mm + (j + .5) * o.cell_mm, Number($("vtt-goc").value || 0), "ô");
    vttChonDat(false);
    vttBaoChon(`Ô (${i}, ${j}): chọn θ rồi bấm Đặt hoặc POSE`);
    return true;
}

async function vttLuu() {
    const body = { luot: $("vtt-luot").value, huong: Number($("vtt-huong").value || 0), ghi_chu: $("vtt-ghi").value };
    for (const k of ["Lx", "Ly", "Rx", "Ry"]) {
        body[k] = vttSo("vtt-" + k);
        if (!isFinite(body[k])) { $("vtt-kq").textContent = `Thiếu số ${k}`; return; }
    }
    let j;
    try {
        const r = await fetch("/api/vitri/do", { method: "POST", headers: { "Content-Type": "application/json" },
                                                body: JSON.stringify(body) });
        j = await r.json();
    } catch (e) { j = { ok: false, info: "mất mạng" }; }
    if (!j.ok) { $("vtt-kq").textContent = `Chưa lưu: ${j.info || j.ma_loi}`; return; }
    vttKq = j.row;
    $("vtt-kq").textContent = `Đã lưu: thật (${vttKq.x_that}, ${vttKq.y_that}, ${vttKq.th_that}°)`
        + (j.canh.length ? " – " + j.canh.join("; ") : "");
    $("vtt-kq-dat").hidden = false;
    for (const k of ["Lx", "Ly", "Rx", "Ry"]) $("vtt-" + k).value = "";
    vttLan = 0;
    await vttTai();
}

function vttDatThucTe() {
    if (!vttKq) return;
    vttDien(vttKq.x_that, vttKq.y_that, vttKq.th_that, "đo thước");
    vttHoi();
}

const VTT_NGUON = { odometry: "odo", camera: "cam" };

function vttBang(tk) {
    const o = v => v === "" || v === undefined ? "–" : v;
    const mm = v => o(v) === "–" ? "–" : Math.round(v);          // bảng hẹp: mm làm tròn, CSV giữ số lẻ
    const dong = (tk.dong || []).map(d => {
        const nhom = d.nhom === "tất cả" ? "tất cả" : d.nhom === "tag" ? (d.gia_tri === "không rõ tag" ? d.gia_tri
            : "tag " + d.gia_tri) : d.gia_tri;
        return `<tr><td>${esc(nhom)} · ${VTT_NGUON[d.nguon]}</td><td>${d.vt_n || d.huong_n}</td>`
            + `<td>${mm(d.vt_tb)}/${mm(d.vt_rms)}/${mm(d.vt_max)}</td>`
            + `<td>${o(d.huong_tb)}/${o(d.huong_rms)}/${o(d.huong_max)}</td></tr>`;
    });
    $("vtt-tk").innerHTML = dong.length
        ? "<tr><th>nhóm</th><th>n</th><th title='trung bình / RMS / lớn nhất'>mm</th>"
          + "<th title='trung bình / RMS / lớn nhất'>độ</th></tr>" + dong.join("")
        : "<tr><td>chưa có số đo</td></tr>";
}

async function vttTai() {
    if (Date.now() - vttLan < 3000) return;
    vttLan = Date.now();
    try {
        const j = await (await fetch("/api/vitri")).json();
        vttCam = j.camera;
        $("vtt-cam-st").textContent = vttCam
            ? `Camera: (${vttCam.x_mm}, ${vttCam.y_mm}, ${vttCam.yaw_deg}°) · tag ${vttCam.tags || "?"}`
            : "Camera: không có POSE mới";
        vttBang(j.thong_ke || {});
    } catch (e) { /* mất mạng: giữ số cũ */ }
    vttRender();
}

// ctl.js gọi mỗi khung live
function vttOnLive(d) {
    const canh = (d && d.canh_vung) || "";
    $("vtt-canh").textContent = canh;
    $("vtt-canh").title = canh;
    $("vtt-canh").hidden = !canh;
    vttRender();
    vttTai();
}

(function () {
    if (!$("vtt-dat")) return;
    $("vtt-dat").addEventListener("click", vttHoi);
    $("vtt-co").addEventListener("click", vttGui);
    $("vtt-khong").addEventListener("click", vttBoXacNhan);
    $("vtt-cam").addEventListener("click", vttTuCam);
    $("vtt-chon").addEventListener("click", () => vttChonDat(!vttChoose));
    $("ctl-pose-chon").addEventListener("click", () => vttChonDat(!vttChoose));
    for (const id of ["vtt-goc", "ctl-pose-goc"]) $(id).addEventListener("change", () => vttGoc(id));
    VTT_CAP.forEach((cap, k) => { for (const id of cap) $(id).addEventListener("input", () => vttDongBo(k, id)); });
    $("vtt-luu").addEventListener("click", vttLuu);
    $("vtt-kq-dat").addEventListener("click", vttDatThucTe);
})();
