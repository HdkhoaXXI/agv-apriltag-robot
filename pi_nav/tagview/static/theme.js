"use strict";
// Nút Sáng / Tối của Agvtag (2.0.0). Mặc định TỐI; lựa chọn nhớ bằng localStorage (bọc try/catch như AGV Map).
// Chỉ đặt data-theme trên <html>: mọi màu đổi bằng CSS. Ảnh camera và lớp vẽ tag do máy chủ vẽ nên không đổi.
(function () {
  const KEY = "agvtag.ui.theme";
  const goc = document.documentElement, nut = document.getElementById("btn-theme");
  function ap(t) {
    if (t === "light") goc.setAttribute("data-theme", "light");
    else goc.removeAttribute("data-theme");
    nut.title = "Giao diện: " + (t === "light" ? "Sáng" : "Tối") + " – bấm để đổi";
    nut.setAttribute("aria-label", nut.title);
  }
  let t = "dark";
  try { if (localStorage.getItem(KEY) === "light") t = "light"; } catch (e) {}
  ap(t);
  nut.addEventListener("click", function () {
    t = t === "light" ? "dark" : "light";
    try { localStorage.setItem(KEY, t); } catch (e) {}
    ap(t);
  });
})();
