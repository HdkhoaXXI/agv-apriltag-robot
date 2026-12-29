// Thông báo nổi dùng chung AGV Map + AGV Live (docs/UI_GUIDE.md, luật 7). Trang khai <div id="noi-bao"> chứa các <div id="...">;
// mã của trang chỉ ghi chữ vào các div đó như thường. Có chữ thì hiện, rỗng thì ẩn. Tin thường tự ẩn sau 6 s; lỗi và div khai
// `data-giu` ở lại tới khi bấm đóng. Hộp nằm trên thanh PAUSE / STOP (nếu có), đè ô đang nhập thì nhảy sang mép kia.
"use strict";
(function () {
  const NOI_BAO_MS = 6000;
  const khung = document.getElementById("noi-bao");
  if (!khung) return;
  function datCho() {
    const lenh = document.getElementById("noi-lenh"), a = document.activeElement;
    khung.style.setProperty("--nb-day", (lenh ? Math.round(innerHeight - lenh.getBoundingClientRect().top) : 0) + 8 + "px");
    khung.classList.remove("doi");
    if (!a || !/^(INPUT|SELECT|TEXTAREA)$/.test(a.tagName)) return;
    const o = a.getBoundingClientRect(), r = khung.getBoundingClientRect();
    if (r.height && o.top < r.bottom && o.bottom > r.top && o.left < r.right && o.right > r.left) khung.classList.add("doi");
  }
  for (const e of [...khung.children]) {
    const hop = document.createElement("div"), nut = document.createElement("button");
    let hen = 0;
    hop.className = "nb-o";
    hop.hidden = true;
    nut.type = "button";
    nut.className = "nb-dong";
    nut.textContent = "×";
    nut.setAttribute("aria-label", "Đóng thông báo");
    khung.insertBefore(hop, e);
    hop.append(e, nut);
    const dong = () => { clearTimeout(hen); hop.hidden = true; };
    const xet = () => {
      clearTimeout(hen);
      hop.hidden = !e.textContent.trim();
      if (hop.hidden) return;
      const loi = e.classList.contains("err") || Boolean(e.querySelector(".err")) || /^(⚠|LỖI)/.test(e.textContent);
      hop.classList.toggle("nb-loi", loi);
      if (!loi && !e.hasAttribute("data-giu")) hen = setTimeout(dong, NOI_BAO_MS);
      datCho();
    };
    nut.addEventListener("click", dong);
    new MutationObserver(xet).observe(e, { childList: true, characterData: true, subtree: true, attributes: true, attributeFilter: ["class"] });
    xet();
  }
  document.addEventListener("focusin", datCho);
  window.addEventListener("resize", datCho);
  // thanh trạng thái dưới cao lên / thấp xuống làm PAUSE, STOP dời chỗ: hộp dời theo
  const lenh = document.getElementById("noi-lenh");
  if (lenh && window.ResizeObserver) {
    const ro = new ResizeObserver(datCho);
    for (const e of [lenh.previousElementSibling, lenh, lenh.nextElementSibling]) if (e) ro.observe(e);
  }
})();
