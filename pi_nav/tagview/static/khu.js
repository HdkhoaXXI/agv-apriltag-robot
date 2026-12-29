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
  const doThuoc = location.hash === "#do-thuoc";            // liên kết từ AGV Map: mở thẳng mục 3 "Đo xe bằng thước"
  if (location.hash === "#hc" || doThuoc) khu = "hc";
  mo(khu === "ch" || khu === "hc" ? khu : "xm", false);

  if (doThuoc) {
    document.getElementById("hc-ext").open = document.getElementById("hc-c3").open = true;
    setTimeout(() => document.getElementById("hc-c3").scrollIntoView(), 300);
  }

  // mục gập / mở: mặc định gập, nhớ trạng thái
  for (const id of ["gap-map"]) {
    const d = document.getElementById(id);
    if (!d) continue;
    try { d.open = localStorage.getItem("agvtag." + id) === "1"; } catch (e) {}
    d.addEventListener("toggle", () => { try { localStorage.setItem("agvtag." + id, d.open ? "1" : "0"); } catch (e) {} });
  }
})();
