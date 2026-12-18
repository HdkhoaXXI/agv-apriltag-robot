"use strict";
// ===== LỚP BẢN ĐỒ – phần THUẦN, KHÔNG DOM (test: pi_map/tests/test_map_layers.py) =====
// Bản sao JS của `pi_map/map_layers.py` ở mức tối thiểu: thứ tự lớp, kiểu nét, cảnh báo lệch
// firmware. Danh sách lớp / giá trị mặc định do PHÍA PI sinh ra (`map_layers.py`) – file này chỉ
// vá cho đủ khi dữ liệu thiếu, KHÔNG định nghĩa lại phòng mặc định.
//
// `layers[0]` nằm TRÊN CÙNG (vẽ SAU CÙNG). Lớp xe / tag / nón camera / đường đi luôn trên tất cả.

var LAYER_HINH = "hinh_ve", LAYER_CHAY = "dien_tich_chay", LAYER_THAT = "dien_tich_that";
var LAYER_BIEN = "bien_gioi_han";
var LAYER_NET = ["lien", "dut", "cham"];
var LAYER_NET_TEN = { lien: "liền", dut: "đứt", cham: "chấm" };

// Kiểu nét -> mảng cho ctx.setLineDash (dày càng lớn thì vạch càng dài cho dễ thấy)
function layerDash(net, day) {
    var d = Math.max(1, day || 2);
    if (net === "dut") return [d * 4, d * 3];
    if (net === "cham") return [d, d * 2];
    return [];
}

// Đổi thứ tự lớp (kéo-thả): lấy phần tử `tu` chèn vào vị trí `den`
function layerMove(arr, tu, den) {
    var a = arr.slice();
    if (tu < 0 || tu >= a.length) return a;
    den = Math.max(0, Math.min(a.length - 1, den));
    a.splice(den, 0, a.splice(tu, 1)[0]);
    return a;
}

function layerFind(mapData, lid) {
    var ls = (mapData && mapData.layers) || [];
    for (var i = 0; i < ls.length; i++) if (ls[i].id === lid) return ls[i];
    return null;
}

function layerHien(mapData, lid) {
    var l = layerFind(mapData, lid);
    return l ? l.hien !== false : true;
}

// Lớp "Diện tích chạy" lệch giới hạn firmware -> danh sách mô tả (rỗng = khớp).
// CHỈ để hiện cảnh báo: trang không gửi gì cho ESP, không đổi giới hạn firmware.
function layerKhacFirmware(mapData, fw) {
    var l = layerFind(mapData, LAYER_CHAY);
    if (!l || !l.bounds || !fw) return [];
    var ten = { x_min_mm: "x nhỏ nhất", x_max_mm: "x lớn nhất",
                y_min_mm: "y nhỏ nhất", y_max_mm: "y lớn nhất" };
    var ra = [];
    for (var k in ten) {
        if (!Object.prototype.hasOwnProperty.call(ten, k)) continue;
        if (fw[k] === undefined || fw[k] === null) continue;
        if (Math.round(l.bounds[k]) !== Math.round(fw[k]))
            ra.push(ten[k] + ": bản đồ " + Math.round(l.bounds[k]) + " mm, firmware "
                    + Math.round(fw[k]) + " mm");
    }
    return ra;
}

// Bản đồ CHỈ ĐỌC không lưu được vào tệp: trang tự nhớ thứ tự + bật/tắt + kiểu của lớp
function layerNho(ls) {
    return (ls || []).map(function (l) { return { id: l.id, hien: l.hien !== false, kieu: l.kieu }; });
}

// Áp phần đã nhớ lên danh sách lớp của bản đồ; lớp không có trong phần nhớ giữ nguyên chỗ
function layerApply(ls, nho) {
    if (!Array.isArray(nho)) return ls;
    var theo = {}, thu = [];
    (ls || []).forEach(function (l) { theo[l.id] = l; });
    nho.forEach(function (n) {
        var l = n && theo[n.id];
        if (!l || thu.indexOf(l) >= 0) return;
        l.hien = n.hien !== false;
        if (l.kieu && n.kieu) for (var k in l.kieu) if (n.kieu[k] !== undefined) l.kieu[k] = n.kieu[k];
        thu.push(l);
    });
    var i = 0;
    return (ls || []).map(function (l) { return thu.indexOf(l) >= 0 ? thu[i++] : l; });
}

if (typeof module !== "undefined" && module.exports) {
    module.exports = { layerDash: layerDash, layerMove: layerMove, layerFind: layerFind,
                       layerHien: layerHien, layerKhacFirmware: layerKhacFirmware,
                       layerNho: layerNho, layerApply: layerApply, LAYER_BIEN: LAYER_BIEN,
                       LAYER_HINH: LAYER_HINH, LAYER_CHAY: LAYER_CHAY, LAYER_THAT: LAYER_THAT };
}
