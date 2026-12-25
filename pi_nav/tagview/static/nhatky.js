// Khối "Nhật ký" cuối trang: cảnh báo / thông báo, mới nhất ở trên, dòng trùng gộp "(x N)", tối đa 100 dòng.
"use strict";
(function () {
  const $n = (id) => document.getElementById(id);
  const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const TOI_DA = 100, KHOA = "agvtag.nk.daxem";
  const TEN = { canh: "cảnh báo", tin: "thông tin" };
  let ds = [], so = 0;
  const nguonCu = {};
  let daXem = [];                                    // cảnh báo người dùng đã xem (không tự mở lại)
  try { daXem = JSON.parse(localStorage.getItem(KHOA)) || []; } catch (e) {}

  const haiSo = (v) => String(v).padStart(2, "0");
  const gio = () => { const d = new Date(); return [d.getHours(), d.getMinutes(), d.getSeconds()].map(haiSo).join(":"); };
  const tim = (muc, chu) => ds.find((r) => r.muc === muc && r.chu === chu);

  function ve() {
    $n("nk-so").textContent = ds.length ? `(${ds.length})` : "";
    $n("nk-ds").innerHTML = ds.length
      ? ds.map((r) => `<li id="nk-${r.id}" class="nk-${r.muc}"><span class="nk-gio">${r.gio}</span> <b>${TEN[r.muc]}</b> ` +
          `<span>${esc(r.chu)}${r.n > 1 ? ` (x ${r.n})` : ""}</span></li>`).join("")
      : '<li class="dim">chưa có gì</li>';
    $n("nk-xoa").disabled = !ds.length;
  }

  // `luc`: giờ máy chủ ghi dòng đó (bỏ trống = bây giờ)
  function them(muc, chu, luc) {
    let r = tim(muc, chu);
    if (r) { r.n += 1; ds.splice(ds.indexOf(r), 1); }
    else {
      r = { id: ++so, muc, chu, n: 1 };
      if (muc === "canh" && !daXem.includes(chu)) $n("nhat-ky").open = true;
    }
    r.gio = luc || gio();
    ds.unshift(r);
    ds.length = Math.min(ds.length, TOI_DA);
    ve();
    return r;
  }

  // trạng thái hỏi lặp lại: chỉ ghi khi nội dung của nguồn đó ĐỔI ("" = hết)
  function doi(nguon, muc, chu) {
    if (nguonCu[nguon] === chu) return;
    nguonCu[nguon] = chu;
    if (chu) them(muc, chu);
  }

  // mở khối, cuộn tới dòng (đã xoá thì ghi lại)
  function toi(muc, chu) {
    const r = tim(muc, chu) || them(muc, chu);
    $n("nhat-ky").open = true;
    const li = $n("nk-" + r.id);
    if (li && li.scrollIntoView) li.scrollIntoView({ block: "center", behavior: "smooth" });
    if (li && li.classList) { li.classList.add("nk-chon"); setTimeout(() => li.classList.remove("nk-chon"), 2000); }
  }

  $n("nhat-ky").addEventListener("toggle", () => {
    if ($n("nhat-ky").open) return;                  // gập lại = đã xem
    daXem = [...new Set(daXem.concat(ds.filter((r) => r.muc === "canh").map((r) => r.chu)))].slice(-TOI_DA);
    try { localStorage.setItem(KHOA, JSON.stringify(daXem)); } catch (e) {}
  });
  $n("nk-xoa").addEventListener("click", () => { ds = []; ve(); });
  ve();

  window.NhatKy = { them, doi, toi };
})();
