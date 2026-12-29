// Mục 4 "Kiểm tra sai số": localize so với lượt đo thước mới nhất (/api/do/so) + ghi verify_*.csv. Chỉ hỏi khi mục đang mở.
"use strict";
(function () {
  const $s = (id) => document.getElementById(id);
  const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const vn = (v, le) => (v === null || v === undefined ? "–" : Number(v).toFixed(le).replace("-", "−").replace(".", ","));
  let luot = null, dangHoi = false, dangGhi = false;

  const mo = () => $s("hc-c4").open && $s("tk-box").open && (!window.HieuChuan || window.HieuChuan.dangXem());
  const ten = (d) => (d === "TUDO" ? "Tự do" : d.startsWith("ID") ? "Tag " + d.slice(2) : "mốc " + d);
  const tuoi = (s) => (s < 60 ? `${s} giây` : s < 3600 ? `${Math.floor(s / 60)} phút` : "hơn 1 giờ") + " trước";

  function ve(j) {
    luot = j.luot || null;
    $s("so-luot").title = $s("so-luot").textContent = luot ? `Lượt đo mới nhất: ${ten(luot.diem)}, ${luot.gio} (${tuoi(luot.tuoi_s)})` : "Lượt đo mới nhất: –";
    const s = j.so;
    $s("so-ghi").disabled = !s || dangGhi;
    $s("so-kq").className = "vbox" + (s ? (s.ok ? " vpass" : " vfail") : "");
    $s("so-kq").innerHTML = !s ? `<div data-bo="2">localize lệch thước –</div><div data-bo="1">Δx – · Δy – · tin cậy –</div><div class="viol">${esc(j.ly_do || j.error)}</div>`
      : `<div><b>${s.ok ? "ĐẠT" : "TRƯỢT"}</b> · localize lệch thước <b>${vn(s.d_mm, 0)} mm, ${vn(s.dyaw_deg, 1)}°</b></div>` +
        `<div data-bo="1">Δx ${vn(s.dx_mm, 0)} · Δy ${vn(s.dy_mm, 0)} mm · tin cậy ${vn(s.conf, 2)}</div>` +
        `<div class="small">Ngưỡng ${vn(s.tol_mm, 0)} mm, ${vn(s.tol_deg, 0)}°, tin cậy ${vn(s.conf_min, 2)}` +
        `${j.khong_ro ? '. <span class="viol">Không rõ xe còn đứng yên không.</span>' : ""}</div>`;
    if (window.HieuChuan && window.HieuChuan.vua) window.HieuChuan.vua($s("so-kq"));
  }
  async function xem() {
    if (dangHoi) return;
    dangHoi = true;
    try { ve(await (await fetch("/api/do/so", { cache: "no-store" })).json()); } catch (e) { ve({ luot, ly_do: "Không gọi được máy chủ." }); }
    dangHoi = false;
  }
  async function ghi() {
    if (dangGhi) return;
    dangGhi = true;
    $s("so-ghi").disabled = true;
    let j;
    try {
      j = await (await fetch("/api/verify/write", { method: "POST", headers: { "Content-Type": "application/json" }, body: '{"nguon":"thuoc"}' })).json();
    } catch (e) { j = { ok: false, error: "không gọi được máy chủ" }; }
    dangGhi = false;
    const chu = j.ok ? "Đã ghi " + j.file.split("/").pop() : "Không ghi: " + j.error;
    $s("so-tb").textContent = chu; $s("so-tb").className = "hc-tb" + (j.ok ? "" : " err");
    if (window.NhatKy) window.NhatKy.them(j.ok ? "tin" : "canh", "Kiểm tra sai số: " + chu);
    xem();
  }

  $s("so-ghi").addEventListener("click", ghi);
  for (const i of ["hc-c4", "tk-box"]) $s(i).addEventListener("toggle", () => { if (mo()) xem(); });
  setInterval(() => { if (mo() && !document.hidden) xem(); }, 1000);
  // nguồn "thước" của phần Đo tag: vị trí của lượt đo mới nhất (còn trong 10 phút)
  window.SaiSo = { xem, ve, diem: () => (luot && luot.moi ? luot.diem : "") };
})();
