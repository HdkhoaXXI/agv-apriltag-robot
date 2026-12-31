"use strict";
// ===== Nút "?" cạnh từng ô / nút của thẻ Điều khiển =====
// Bấm thì mở hộp #hd-<mã> ngay dưới ô đó, bấm lại thì đóng; mỗi lúc chỉ mở một hộp. Chỉ hiện chữ, không gửi gì.
document.addEventListener("click", ev => {
    const nut = ev.target.closest && ev.target.closest(".hd-nut");
    if (!nut) return;
    const mo = nut.getAttribute("aria-expanded") !== "true";
    document.querySelectorAll(".hd-nut").forEach(b => {
        const la = mo && b === nut;
        b.setAttribute("aria-expanded", String(la));
        document.getElementById("hd-" + b.dataset.hd).hidden = !la;
    });
    if (!mo) return;
    document.getElementById("hd-" + nut.dataset.hd).scrollIntoView({ block: "nearest" });
    if (typeof ghimLo === "function") ghimLo(nut);
});
