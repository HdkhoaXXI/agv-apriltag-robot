// Mục 4, "Vị trí tag so với bảng tag" (2.3.0): bảng tag camera đang thấy + toạ độ trên bản đồ + Δ so bảng; lưu MỘT tag (trung vị N khung).
// Máy chủ tính hết; trang chỉ hiện và gửi. Chỉ hỏi khi mục đang mở (không đánh thức gì khi đóng).
"use strict";
(function () {
  const $d = (id) => document.getElementById(id);
  const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const N = (v, d = 1) => (v === null || v === undefined || v === "" ? "–" : Number(v).toFixed(d));
  const nhap = {};                                   // id tag -> {z, doc, ghi}: giữ số đang gõ giữa các lần vẽ lại
  let timer = null, dangLuu = false, lan = 0;

  // vị trí của lượt đo thước mới nhất; chưa có thì vị trí đang chọn ở mục 3
  const diem = () => (window.SaiSo && window.SaiSo.diem()) || (window.PlaceBox && window.PlaceBox.diem ? window.PlaceBox.diem() : "");
  const nguon = () => $d("dt-nguon").value;
  function say(text, bad) {
    const m = $d("dt-msg"); m.textContent = text; m.className = bad ? "err" : "";
    if (text && window.NhatKy) window.NhatKy.them(bad ? "canh" : "tin", `Đo tag: ${text}`);
  }
  const dangGo = () => { const a = document.activeElement; return !!(a && a.closest && a.closest("#dt-bang")); };

  function giuNhap() {
    for (const el of document.querySelectorAll ? document.querySelectorAll("#dt-bang input[data-id]") : []) {
      const o = nhap[el.dataset.id] = nhap[el.dataset.id] || {};
      o[el.dataset.k] = el.value;
    }
  }

  function veBang(j) {
    const tb = $d("dt-bang");
    $d("dt-xe").textContent = j.xe ? `xe (${Math.round(j.xe.x_mm)}, ${Math.round(j.xe.y_mm)}, ${N(j.xe.th_deg)}°)`
      + (j.xe.nguon_pose ? " · " + j.xe.nguon_pose : "") : (j.loi_xe || j.thong_bao || "");
    if (!j.tags || !j.tags.length) {
      tb.innerHTML = `<tr><td>${esc(j.live ? "camera chưa thấy tag nào" : j.thong_bao || "bật Live")}</td></tr>`;
      return;
    }
    const ct = "<tr><th>ID</th><th>dist m</th><th>view°</th><th>margin</th><th>hamming</th><th>mép</th>" +
      "<th>x cam</th><th>y cam</th><th>z cam</th><th>yaw°</th><th>Δ dọc tường</th><th>Δ vuông góc</th><th>Δz</th><th>Δyaw°</th>" +
      "<th>z thước</th><th>dọc tường thước</th><th>ghi chú</th><th></th></tr>";
    tb.innerHTML = ct + j.tags.map((r) => {
      const o = nhap[r.id] || {};
      const inp = (k, v, cls) => `<input data-id="${r.id}" data-k="${k}" ${cls ? `class="${cls}"` : ""} ${k === "ghi" ? "" : 'type="number" inputmode="decimal"'} value="${esc(v ?? "")}">`;
      return `<tr><td>${r.id}${r.known ? "" : " (lạ)"}</td><td>${N(r.dist_m, 3)}</td><td>${N(r.view_deg)}</td><td>${N(r.margin)}</td>` +
        `<td>${r.hamming ?? "–"}</td><td${r.sat_mep ? ' class="xau"' : ""}>${r.sat_mep ? "sát" : "–"}</td>` +
        `<td>${N(r.x_cam_mm, 0)}</td><td>${N(r.y_cam_mm, 0)}</td><td>${N(r.z_cam_mm, 0)}</td><td>${N(r.yaw_cam_deg)}</td>` +
        `<td>${N(r.d_doc_tuong_mm)}</td><td${r.nghi ? ' class="xau" title="Lệch vuông góc tường > 30 mm: nghi extrinsic / tư thế xe"' : ""}>${N(r.d_vuong_goc_mm)}</td>` +
        `<td>${N(r.dz_cam_mm)}</td><td>${N(r.dyaw_deg, 2)}</td>` +
        `<td>${inp("z", o.z)}</td><td>${inp("doc", o.doc)}</td><td>${inp("ghi", o.ghi, "dt-ghi")}</td>` +
        `<td><button type="button" data-luu="${r.id}">Lưu tag này</button></td></tr>`;
    }).join("");
    for (const b of document.querySelectorAll ? document.querySelectorAll("#dt-bang button[data-luu]") : []) {
      b.addEventListener("click", () => luu(Number(b.dataset.luu)));
    }
  }

  async function xem() {
    const so = ++lan;
    try {
      const j = await (await fetch("/api/dotag/xem?nguon=" + nguon() + "&diem=" + encodeURIComponent(diem()), { cache: "no-store" })).json();
      if (so !== lan || dangLuu || dangGo()) return;
      giuNhap();
      veBang(j);
    } catch (e) { /* mất mạng: giữ bảng cũ */ }
  }

  async function veSo() {
    let j;
    try { j = await (await fetch("/api/dotag/log", { cache: "no-store" })).json(); } catch (e) { return; }
    const rows = j.rows || [];
    $d("dt-log").innerHTML = rows.length ? "<table><tr><th>lúc</th><th>điểm</th><th>ID</th><th>xe</th><th>n</th><th>x cam</th><th>y cam</th>" +
      "<th>z cam</th><th>Δ dọc</th><th>Δ vuông</th><th>z thước</th><th>ghi chú</th></tr>" + rows.slice(-30).map((r) =>
      `<tr><td>${esc(r.gio)}</td><td>${esc(r.diem)}</td><td>${esc(r.tag_id)}</td><td>${esc(r.nguon_xe)}</td><td>${esc(r.so_khung)}</td>` +
      `<td>${esc(r.x_cam_mm)}</td><td>${esc(r.y_cam_mm)}</td><td>${esc(r.z_cam_mm)}</td><td>${esc(r.d_doc_tuong_mm)}</td>` +
      `<td>${esc(r.d_vuong_goc_mm)}</td><td>${esc(r.z_thuoc_mm)}</td><td>${esc(r.ghi_chu)}</td></tr>`).join("") + "</table>"
      : "<span class='dim'>chưa có lượt nào hôm nay</span>";
    $d("dt-xoa").disabled = !rows.length;
    $d("dt-goiy").innerHTML = (j.goi_y || []).map((g) =>
      `<div>ID${g.id}: n=${g.n} · z thước ${N(g.z_thuoc)} (n=${g.n_thuoc}) · z cam ${N(g.z_cam)} ± MAD ${N(g.mad_z_cam)}` +
      (g.canh_bao ? ` <span class="err">${esc(g.canh_bao)}</span>` : "") + (g.yaml ? `<code>${esc(g.yaml)}</code>` : "") + "</div>").join("")
      + ((j.goi_y || []).length ? "<div class='dim'>Gợi ý chỉ để xem: tự chép vào apriltag.yaml hoặc nhập ở thẻ Tag của AGV Map.</div>" : "");
  }

  async function luu(id) {
    giuNhap();
    const o = nhap[id] || {};
    const body = { diem: diem(), nguon: nguon(), tag_id: id, n: Number($d("dt-n").value) || 10,
                   z_thuoc: o.z ?? "", doc_tuong_thuoc: o.doc ?? "", ghi_chu: o.ghi ?? "" };
    dangLuu = true;
    say(`đang đo tag ${id} (${body.n} khung)…`);
    let j;
    try {
      j = await (await fetch("/api/dotag/save", { method: "POST", headers: { "Content-Type": "application/json" },
                                                  body: JSON.stringify(body) })).json();
    } catch (e) { j = { ok: false, error: String(e) }; }
    dangLuu = false;
    if (!j.ok) { say(j.error, true); return; }
    delete nhap[id];
    say(`đã lưu tag ${id}: x ${j.row.x_cam_mm}, y ${j.row.y_cam_mm}, z ${j.row.z_cam_mm}, yaw ${j.row.yaw_cam_deg}° (${j.row.so_khung} khung)`);
    veSo();
  }

  async function xoa() {
    if (!window.confirm("Xoá dòng đo tag cuối cùng của hôm nay?")) return;
    let j;
    try {
      j = await (await fetch("/api/dotag/delete", { method: "POST", headers: { "Content-Type": "application/json" },
                                                    body: JSON.stringify({ confirm: true }) })).json();
    } catch (e) { j = { ok: false, error: String(e) }; }
    say(j.ok ? "đã xoá dòng cuối" : j.error, !j.ok);
    veSo();
  }

  const dangXem = () => $d("dt-box").open && $d("hc-c4").open && (!window.HieuChuan || window.HieuChuan.dangXem());
  function doi() {
    if (timer) { clearInterval(timer); timer = null; }
    if (!$d("dt-box").open || !$d("hc-c4").open) return;
    const mot = async () => { if (window.SaiSo) await window.SaiSo.xem(); xem(); };
    mot(); veSo();
    timer = setInterval(() => { if (dangXem() && !document.hidden) mot(); }, 1000);
  }
  for (const i of ["dt-box", "hc-c4"]) $d(i).addEventListener("toggle", doi);
  $d("dt-nguon").addEventListener("change", xem);
  $d("dt-xoa").addEventListener("click", xoa);
  window.DoTag = { xem, veSo, luu, veBang };
})();
