"use strict";
// ===== Cụm ghim đầu thẻ Điều khiển (#ctl-ghim) =====
// Ghim bằng CSS sticky. Ở đây chỉ đo chiều cao: phần POSE đang mở cao tối đa 45 % thẻ, và ô đang chọn không nằm khuất dưới cụm.
const ghimCuon = document.querySelector(".drawer-inner"), ghimCum = document.getElementById("ctl-ghim");

function ghimDo() {
    ghimCuon.style.setProperty("--the-cao", ghimCuon.clientHeight + "px");
    ghimCuon.style.setProperty("--ghim-cao", ghimCum.offsetHeight + "px");      // thẻ khác: 0
}

// `e` khuất dưới cụm ghim thì cuộn xuống vừa đủ thấy
function ghimLo(e) {
    if (!e || !ghimCum.offsetHeight || !ghimCuon.contains(e) || ghimCum.contains(e)) return;
    const khuat = ghimCum.getBoundingClientRect().bottom + 8 - e.getBoundingClientRect().top;
    if (khuat > 0) ghimCuon.scrollTop -= khuat;
}

const ghimRo = new ResizeObserver(ghimDo);
ghimRo.observe(ghimCuon);
ghimRo.observe(ghimCum);
document.addEventListener("focusin", ev => ghimLo(ev.target));

// trong cụm chỉ mở một thứ: chú thích chung, chú thích POSE, hoặc phần đặt pose
const ghimHoi = ghimCum.querySelector("details.hoi");
ghimHoi.addEventListener("toggle", () => {
    const n = ghimCum.querySelector('.hd-nut[aria-expanded="true"]');
    if (ghimHoi.open && n) n.click();
});
document.getElementById("ctl-pose-khoi").addEventListener("click", () => { ghimHoi.open = false; });

// ctl-msg là thông báo nổi (noi_bao.js): câu báo việc đã xong thì tự ẩn, câu còn lại là lỗi, ở lại tới khi đóng
const ghimMsg = document.getElementById("ctl-msg");
new MutationObserver(() => {
    ghimMsg.classList.toggle("err", !!ghimMsg.textContent && !/^(Đã |đang gửi)/.test(ghimMsg.textContent));
}).observe(ghimMsg, { childList: true, characterData: true, subtree: true });
