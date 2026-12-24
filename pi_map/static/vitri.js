// Hàng POSE của thẻ Điều khiển: "Lấy từ camera", "Từ lượt đo cuối", "Chọn ô" + θ nhanh, cảnh báo ngoài vùng ESP.
// Chỉ ĐIỀN ba ô x, y, θ (ctl-px, ctl-py, ctl-pth); gửi `pose` vẫn là nút POSE + xác nhận 2 bước của ctl.js.
// Đo thước + bảng sai số đã chuyển sang AGV Live, mục Hiệu chỉnh, Đo thực tế (2.3.5).
const VTT_CAP = ["ctl-px", "ctl-py", "ctl-pth"];
let vttNguon = "tay";        // tay | camera | ô | đo thước (gửi kèm lệnh pose để ghi sự kiện)
let vttChoose = false;       // đang chờ bấm ô trên bản đồ
let vttCam = null;           // POSE camera mới nhất (máy chủ)
let vttDo = null;            // dòng đo thước mới nhất hôm nay (máy chủ)
let vttLan = 0;

function vttSo(id) {
    const s = String($(id).value).trim();
    return s === "" ? NaN : Number(s.replace(",", "."));
}

function vttRender() {
    const khoa = !!ctlPoseWhy();                // cùng luật khoá với nút POSE (ctl.js)
    $("ctl-pose-cam").disabled = !vttCam || khoa;
    $("ctl-pose-do").disabled = !vttDo || khoa;
    $("ctl-pose-chon").disabled = khoa;         // xe đang chạy: không chọn ô để đặt pose
    if (khoa && vttChoose) vttChonDat(false);
    $("ctl-pose-chon").setAttribute("aria-pressed", String(vttChoose));
}

// đổi giá trị ở ba ô: câu hỏi xác nhận đang mở không còn đúng
function vttDoi(chu) {
    ctlPoseBo();
    ctlPoseMsg = chu || "";
    ctlPoseRender();
}

function vttDien(x, y, th, nguon, chu) {
    [x, y, th].forEach((v, k) => { $(VTT_CAP[k]).value = v; });
    vttNguon = nguon;
    vttDoi(chu);
}

function vttTuCam() {
    if (vttCam) vttDien(vttCam.x_mm, vttCam.y_mm, vttCam.yaw_deg, "camera",
        `Camera: (${vttCam.x_mm}, ${vttCam.y_mm}, ${vttCam.yaw_deg}°) · tag ${vttCam.tags || "?"} – bấm POSE để đặt`);
}

function vttTuDo() {
    if (!vttDo) return;
    vttDien(vttDo.x_mm, vttDo.y_mm, vttDo.th_deg, "đo thước",
        `Lượt đo ${vttDo.gio} (${vttDo.tep}): bấm POSE để đặt`);
}

// "θ nhanh": một giá trị, ghi vào ô θ
function vttGoc() {
    $(VTT_CAP[2]).value = $("ctl-pose-goc").value;
    vttDoi();
}

function vttChonDat(on) {
    vttChoose = on;
    if (on && typeof ctlPickOn === "function" && ctlPickOn()) ctlPickSet(false);
    $("ctl-pose-goc-hang").hidden = !on && vttNguon !== "ô";
    vttDoi(on ? "Bấm một ô trên bản đồ" : "");
    vttRender();
}

// map.js gọi khi bấm chuột trái; true = đã nhận
function vttPickDown(e) {
    if (!vttChoose || !ctlInfo) return false;
    const o = ctlInfo.o;
    const [mx, my] = canvasToMm(e.offsetX, e.offsetY);
    const i = Math.floor((mx - o.x0_mm) / o.cell_mm), j = Math.floor((my - o.y0_mm) / o.cell_mm);
    vttDien(o.x0_mm + (i + .5) * o.cell_mm, o.y0_mm + (j + .5) * o.cell_mm, Number($("ctl-pose-goc").value || 0), "ô",
        `Ô (${i}, ${j}): chọn θ rồi bấm POSE`);
    vttChonDat(false);
    ctlPoseMsg = `Ô (${i}, ${j}): chọn θ rồi bấm POSE`;
    ctlPoseRender();
    return true;
}

async function vttTai() {
    if (Date.now() - vttLan < 3000) return;
    vttLan = Date.now();
    try {
        const j = await (await fetch("/api/vitri")).json();
        vttCam = j.camera;
        vttDo = j.do_cuoi || null;
    } catch (e) { /* mất mạng: giữ số cũ */ }
    vttRender();
}

// liên kết sang AGV Live (cổng 8083): host lấy từ địa chỉ đang mở, không ghi cứng IP
function vttLien() {
    const lien = $("vtt-lien");
    if (lien && typeof location !== "undefined") lien.href = `${location.protocol}//${location.hostname}:8083/#hc`;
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
    if (!$("ctl-pose-cam")) return;
    $("ctl-pose-cam").addEventListener("click", vttTuCam);
    $("ctl-pose-do").addEventListener("click", vttTuDo);
    $("ctl-pose-chon").addEventListener("click", () => { if (!ctlPoseWhy()) vttChonDat(!vttChoose); });
    $("ctl-pose-goc").addEventListener("change", vttGoc);
    for (const id of VTT_CAP) $(id).addEventListener("input", () => { vttNguon = "tay"; vttDoi(); });
    vttLien();
})();
