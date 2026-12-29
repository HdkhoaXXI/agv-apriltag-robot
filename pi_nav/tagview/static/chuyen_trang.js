"use strict";
// Nút chuyển nhanh AGV Map <-> AGV Live trên thanh đầu – MỘT bản cho hai trang (pi_map nạp qua /static_chung/).
// Địa chỉ = tên máy đang mở + cổng trang kia (data-cong). Mỗi trang một tên tab cố định: target = trang kia, data-toi = trang này.
// Tab trang kia đang mở thì CHỈ đưa ra trước, không nạp lại: nạp lại AGV Map làm đứt nhịp sống, nạp lại AGV Live làm tắt Live.
(function () {
  const a = document.getElementById("chuyen-trang");
  if (!a) return;
  window.name = a.dataset.toi;
  a.href = `${location.protocol}//${location.hostname}:${a.dataset.cong}/`;
  a.addEventListener("click", ev => {
    if (ev.button || ev.ctrlKey || ev.metaKey || ev.shiftKey || ev.altKey) return;      // mở kiểu khác: để trình duyệt lo
    const w = window.open("", a.target);          // địa chỉ rỗng: tab cùng tên thì trả về nguyên trạng, chưa có thì tab trắng
    if (!w) return;                               // bị chặn: đi theo thẻ <a>
    ev.preventDefault();
    let trang = false;
    try { trang = w.location.href === "about:blank"; } catch (e) {}      // khác cổng thì không đọc được = đang mở sẵn trang kia
    if (trang) w.location.href = a.href;
    w.focus();
  });
})();
