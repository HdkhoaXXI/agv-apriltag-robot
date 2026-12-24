// Ba khu của trang: "Xem" (xm, 2.2.0) | "Hiệu chỉnh" (hc) | "Cấu hình" (ch). Chỉ ẩn / hiện khối [data-khu]; nhớ khu đang mở.
"use strict";
(function () {
  const KHOA = "agvtag.khu";
  const main = document.getElementById("khung");
  function mo(khu, nho) {
    main.setAttribute("data-khu-mo", khu);
    for (const k of ["xm", "hc", "ch"]) document.getElementById("khu-" + k).setAttribute("aria-pressed", k === khu ? "true" : "false");
    document.dispatchEvent(new CustomEvent("khu", { detail: khu }));
    if (nho) { try { localStorage.setItem(KHOA, khu); } catch (e) {} }
  }
  for (const k of ["xm", "hc", "ch"]) document.getElementById("khu-" + k).onclick = () => mo(k, true);
  let khu = null;
  try { khu = localStorage.getItem(KHOA); } catch (e) {}
  if (location.hash === "#xem") khu = "xm";                 // chuyển hướng từ cổng 8081
  if (location.hash === "#hc") khu = "hc";                  // liên kết từ AGV Map (Đo thực tế)
  mo(khu === "ch" || khu === "hc" ? khu : "xm", false);

  // mục gập / mở: mặc định gập, nhớ trạng thái
  for (const id of ["gap-vis", "gap-map", "gap-extr", "gap-verify"]) {
    const d = document.getElementById(id);
    if (!d) continue;
    try { d.open = localStorage.getItem("agvtag." + id) === "1"; } catch (e) {}
    d.addEventListener("toggle", () => { try { localStorage.setItem("agvtag." + id, d.open ? "1" : "0"); } catch (e) {} });
  }
})();
