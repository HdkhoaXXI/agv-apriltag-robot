"use strict";
// ===== QUYỀN ĐIỀU KHIỂN, phần giao diện: thanh #quyen-thanh + khoá giao diện của máy đang xem (2.7.0) =====
// Trạng thái do MÁY CHỦ giữ (khối `quyen` của khung live); ở đây chỉ vẽ lại. Máy chủ vẫn kiểm mọi lệnh (423).
// PAUSE / STOP dưới bản đồ không bao giờ bị khoá theo quyền.

let quyenTT = null;              // khối `quyen` gần nhất (null = chưa có khung nào)
let quyenSig = "";
let quyenBao = "";               // lỗi của lần bấm gần nhất

function quyenLai() { return !!(quyenTT && quyenTT.la_toi); }

// Thẻ có thao tác điều khiển / sửa. Hiển thị, Sự kiện, Mô phỏng chỉ ảnh hưởng trình duyệt này nên vẫn dùng được.
const QUYEN_THE = ["map", "draw", "tag", "ctl"];

function quyenKhoaUi() {
    const xem = !quyenLai();
    document.body.classList.toggle("dang-xem", xem);
    const quet = typeof qCheDo === "function" && qCheDo();     // chế độ quét khoá thêm (quet.js)
    document.querySelectorAll(".drawer .panel").forEach(p => {
        if (QUYEN_THE.indexOf(p.dataset.panel) >= 0) p.inert = xem || (quet && p.dataset.panel !== "ctl");
    });
    // lớp bản đồ lưu CHUNG trong tệp bản đồ; nút xoá quỹ đạo xoá cả ở máy chủ
    for (const id of ["layer-list", "btn-trail-clear"]) $(id).inert = xem;
    if (!xem) return;
    if (typeof ctlPicking !== "undefined" && ctlPicking) ctlPickSet(false);
    if (typeof ctlConfirmClose === "function") ctlConfirmClose();
    if (typeof hoiHuy === "function") for (const loai of ["xn", "quet", "chon", "nhap"]) hoiHuy(loai);
    if (typeof currentTool === "string" && currentTool && !(typeof xeVe !== "undefined" && xeVe)) setTool("");
    if (typeof tagPicking !== "undefined" && tagPicking) tagPickSet(false);
    if (typeof vttDong === "function") vttDong();
    selectedIdx = -1;
    shapeBarHide();
}

function quyenChu() {
    const t = quyenTT, n = t && t.nguoi_lai;
    if (!t) return "Chờ máy chủ…";
    if (t.la_toi) return "Bạn đang điều khiển";
    if (!t.duoc_phep) return "Đang xem · máy này chỉ được xem";
    if (t.toi === "cho") return `Đang chờ ${n ? n.ten : "máy chủ"} trả lời`;
    if (t.toi === "tu_choi") return `${t.tu_choi_boi} đã từ chối yêu cầu`;
    return n ? `Đang xem · ${n.ten} đang điều khiển` : "Đang xem · chưa ai điều khiển";
}

function quyenNut(chu, title, lam, cls) {
    const b = document.createElement("button");
    b.type = "button";
    b.textContent = chu;
    b.title = title;
    if (cls) b.className = cls;
    b.addEventListener("click", lam);
    return b;
}

function quyenVe() {
    const t = quyenTT, chu = quyenBao || quyenChu();
    const el = $("quyen-chu"), lop = quyenBao ? "loi" : t && t.la_toi ? "lai" : "xem";
    if (el.textContent !== chu) el.textContent = el.title = chu;                  // gọi 5 lần/giây: ghi lại y hệt là tô lại cả thanh
    if ($("quyen-thanh").className !== lop) $("quyen-thanh").className = lop;
    const cho = !!t && t.toi === "cho", lai = quyenLai();
    $("quyen-xin").hidden = !t || lai || cho || !t.duoc_phep;
    $("quyen-thoi").hidden = !cho;
    $("quyen-nha").hidden = !lai;
    $("quyen-ten").hidden = !t || !t.duoc_phep;
    const ds = (lai && t.yeu_cau) || [];
    const sig = JSON.stringify(ds.map(y => [y.id, y.ten, y.ip, y.so]));
    if (sig === quyenSig) return;                    // khung live 5 Hz: dựng lại liên tục thì bấm nút trượt
    quyenSig = sig;
    const ul = $("quyen-ds");
    ul.hidden = !ds.length;
    ul.innerHTML = "";
    for (const y of ds) {
        const li = document.createElement("li"), ten = document.createElement("span");
        ten.textContent = y.ten === y.ip ? `${y.ip} #${y.so}` : `${y.ten} (${y.ip}) #${y.so}`;
        li.appendChild(ten);
        li.appendChild(quyenNut("Cấp", `Chuyển quyền điều khiển cho ${ten.textContent}`, () => quyenTraLoi(y.id, true)));
        li.appendChild(quyenNut("Từ chối", `Từ chối ${ten.textContent}`, () => quyenTraLoi(y.id, false)));
        ul.appendChild(li);
    }
}

// Trạng thái mới từ máy chủ (khung live, hoặc trả lời của một lần bấm)
function quyenNhan(q) {
    if (!q) return;
    const truoc = quyenTT === null ? null : quyenLai();
    quyenTT = q;
    const lai = quyenLai();
    quyenGiu = lai;
    quyenGhi("agvmap.giu", lai ? "1" : "");
    if (lai) quyenNhip();
    if (lai && quyenDoc("agvmap.lan") !== q.lan) {   // vừa được cấp: tải lại trang ĐÚNG MỘT lần cho lần cấp này
        quyenGhi("agvmap.lan", q.lan);
        if (quyenNho && quyenDoc("agvmap.lan") === q.lan) { quyenTaiLai(); return; }
    }
    if (truoc !== lai) {
        quyenKhoaUi();
        if (typeof ctlRender === "function") ctlRender();
        if (typeof draw === "function") draw();
    }
    quyenVe();
}

async function quyenBam(viec, than) {
    const j = await quyenGoi(viec, than);
    quyenBao = j.ok ? "" : `Lỗi: ${j.info || j.ma_loi}`;
    if (!j.ok) setTimeout(() => { quyenBao = ""; quyenVe(); }, 6000);
    if (j.quyen) quyenNhan(j.quyen);
    else quyenVe();
    return j;
}

function quyenXin() { return quyenBam("xin", { ten: quyenTen() }); }
function quyenTraLoi(id, cap) { return quyenBam("tra_loi", { id, cap }); }

async function quyenNha() {
    // chỉ khi pi_map đang canh nhịp sống: xe chạy bằng lệnh terminal thì nhả quyền không đụng gì tới xe
    const chay = typeof ctlRunning === "function" && (ctlRunning() || !!(ctlInfo && ctlInfo.theo_doi));
    if (chay && !(await hoiMo("Xe đang chạy. Nhả quyền mà không ai nhận: xe tự PAUSE sau 3 s.",
                              [["Nhả quyền", true], ["Huỷ", false]], "quyen", true))) return;
    await quyenBam("nha");
}

async function quyenDoiTen() {
    const o = document.createElement("input");
    o.type = "text";
    o.maxLength = 24;
    o.value = quyenTen();
    o.placeholder = "để trống: dùng IP";
    if (o.setAttribute) o.setAttribute("aria-label", "Tên máy này");
    if (!(await hoiMo("Tên máy này (người khác sẽ thấy)", [["Lưu", true], ["Huỷ", false]], "quyen", true, o))) return;
    try { localStorage.setItem("agvmap.ten_may", o.value.trim()); } catch (e) {}
    await quyenBam("ten", { ten: quyenTen() });
}

$("quyen-xin").addEventListener("click", quyenXin);
$("quyen-thoi").addEventListener("click", () => quyenBam("thoi"));
$("quyen-nha").addEventListener("click", quyenNha);
$("quyen-ten").addEventListener("click", quyenDoiTen);
quyenKhoaUi();                   // chưa biết quyền: coi như đang xem
quyenVe();
