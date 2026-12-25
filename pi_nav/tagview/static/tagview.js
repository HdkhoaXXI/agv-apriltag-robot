// tagview – ảnh: luồng MJPEG /overlay.mjpg (máy chủ ĐẨY từng khung, không giới hạn nhịp).
// Ảnh chạy theo nhịp camlive; overlay là kết quả tư thế GẦN NHẤT, tuổi (ms) ghi ở dòng dưới ảnh.
// Bảng số: hỏi /api/diag ~4 lần/giây. Không thư viện ngoài.
"use strict";
const $ = (id) => document.getElementById(id);

const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const num = (v, d = 1) => (v === null || v === undefined ? "–" : Number(v).toFixed(d));
const pct = (v) => (100 * v).toFixed(1) + " %";


function card(label, val, warn) {
  return `<div class="card${warn ? " warn" : ""}"><span class="dim small">${label}</span><b>${val}</b></div>`;
}

function regionCell(r) {
  if (!r) return "–";
  const s = `cháy ${pct(r.sat)} · tối ${pct(r.dark)} · tương phản ${num(r.contrast, 0)}`;
  return r.warn ? `<span class="viol">${esc(r.warn)}</span><br><span class="dim small">${s}</span>` : `<span class="small">${s}</span>`;
}

function centerCell(t) {
  // lệch từ TÂM TAG (giao 2 đường chéo) tới ĐIỂM CHÍNH (cx, cy) của new_camera_matrix
  if (t.dx_px === null || t.dx_px === undefined) return "–";
  const s = `${num(t.dx_px, 1)}, ${num(t.dy_px, 1)}`;
  return t.centered
    ? `<span class="tag-ok">GIỮA ẢNH</span><br><span class="small">${s}</span>`
    : `<span class="small">${s}</span>`;
}

// Ô của bảng cao CỐ ĐỊNH (bố cục không nhảy theo số tag / độ dài chữ); chữ dài cắt "…", đủ chữ ở tooltip.
function oCo(h) {
  const tip = String(h).replace(/<br>/g, "\n").replace(/<[^>]*>/g, "").replace(/"/g, "&quot;").trim();
  return `<div class="o" title="${tip}">${String(h).replace(/<br>/g, " · ")}</div>`;
}

// Dòng số liệu dưới ảnh (statline.js dựng danh sách mục; giải thích dài nằm trong tooltip).
function renderLine(j) {
  const o = statLine(j, j.info || {});
  const span = (m) => `<span title="${esc(m.tip)}">${esc(m.t)}</span>`;
  const el = $("img-line");
  el.innerHTML = o.may.map(span).join(" · ") + " | " + o.anh.map(span).join(" · ");
  el.className = (j.stale ? "viol" : "dim") + " small";
}

const luoi = window.Luoi ? Luoi.gan($("luoi-phu"), $("luoi-thanh"), "agvtag_grid") : null;

function render(j) {
  const info = j.info || {};
  renderLine(j);
  $("st-err").textContent = j.err || "";
  if (window.NhatKy) window.NhatKy.doi("anh", "canh",
    j.err && !j.err.startsWith("dang noi") ? "Lỗi nguồn ảnh camera (chi tiết ở dòng dưới ảnh)." : "");
  const d = j.diag;
  if (!d) return;

  // phơi sáng
  const ex = d.exposure;
  const regWarn = d.tags.filter((t) => t.region && t.region.warn).length + (d.predicted || []).filter((p) => p.region && p.region.warn).length;
  $("expo").innerHTML =
    card(`cháy trắng (≥ ${info.sat_level})`, pct(ex.sat), ex.sat > 0.05) +
    card(`tối đen (≤ ${info.dark_level})`, pct(ex.dark), ex.dark > 0.05) +
    card("độ sáng TB", num(ex.mean, 0), ex.mean > 200 || ex.mean < 40) +
    card("p99", num(ex.p99, 0), ex.p99 >= 254) +
    card("vùng tag cháy / tương phản thấp", regWarn, regWarn > 0);

  // bảng tag
  $("n-tags").textContent = `(${d.n_det} phát hiện, ${d.n_used} được dùng)`;
  const rows = d.tags.map((t) => {
    const cls = t.accepted ? "ok" : "bad";
    let res;
    if (t.accepted) {
      res = `<span class="tag-ok">ĐẠT</span>${t.amb ? " <span class='viol'>(nghiệm mơ hồ)</span>" : ""}`;
      // Trang chạy lenient=True nên nới tầm / cạnh tag / mép khung; dịch vụ gửi POSE thì không.
      if (t.dich_vu_bo && t.dich_vu_bo.length) {
        res += `<br><span class="tag-bad">${t.dich_vu_bo.indexOf("xa") >= 0
          ? "QUÁ XA – không gửi POSE" : "DỊCH VỤ LOẠI – không gửi POSE"}</span>` +
          `<br><span class="small">${(t.dich_vu_bo_text || []).map(esc).join("; ")}</span>`;
      }
    } else {
      res = `<span class="tag-bad">LOẠI: ${esc(t.reason_short)}</span><br><span class="small">${esc(t.reason)}</span>`;
      if (t.also_text && t.also_text.length)
        res += `<br><span class="viol small">cũng vượt: ${t.also_text.map(esc).join("; ")}</span>`;
      if (t.check_pose_ok) res += `<br><span class="dim small">check_pose vẫn ghi 4 góc (--fit dùng được)</span>`;
    }
    if (t.edge_warn) res += `<br><span class="viol small">sát mép ${esc(t.edge_side)} (${num(t.edge_px, 0)} px)</span>`;
    const o = [`${t.known ? "" : "?"}${t.id}`, num(t.margin, 1), t.hamming, num(t.view_deg, 1), num(t.dist_m, 2),
      num(t.reproj_px, 2), num(t.dz_mm, 0), centerCell(t), regionCell(t.region)].map((h) => `<td>${oCo(h)}</td>`);
    return `<tr class="${cls}">${o.join("")}<td class="res">${oCo(res)}</td></tr>`;
  });
  $("tags").tBodies[0].innerHTML = rows.join("") ||
    `<tr><td colspan="10" class="res">${'<div class="o" title="Không phải bị bộ lọc loại. Xem tỉ lệ cháy / tối; nhập vị trí xe thật để thấy chỗ tag phải xuất hiện.">' +
      '<span class="tag-bad">Detector KHÔNG phát hiện tag nào</span></div>'}</td></tr>`;

  if (luoi && d.principal && $("khung").dataset.khuMo !== "xm") {                       // dấu tâm tại ĐIỂM CHÍNH, ô = dung sai ±center_tol_px
    const [w, h] = d.size || [640, 480], t = 2 * (d.center_tol_px || 10);
    luoi.tam(d.principal[0] / w * 100, d.principal[1] / h * 100, t / w * 100, t / h * 100);
  }
  if (d.principal) $("ctr-pp").textContent = `(cx, cy) = ${num(d.principal[0], 1)}, ${num(d.principal[1], 1)} px · dung sai ±${num(d.center_tol_px, 0)} px`;

  // tag dự kiến (khi có vị trí xe nhập tay)
  const seen = new Set(d.tags.map((t) => t.id));
  const pred = (d.predicted || []).map((p) => {
    const st = seen.has(p.id) ? "<span class='tag-ok'>đã phát hiện</span>" : "<span class='tag-bad'>KHÔNG phát hiện</span>";
    return `<li>ID${p.id}: ${st}, dist ${num(p.dist_m, 2)} m, view ${num(p.view_deg, 0)}°${p.inside ? "" : " <span class='viol'>(lọt một phần ra ngoài khung)</span>"} – ${regionCell(p.region)}</li>`;
  });
  $("pred").innerHTML = j.robot
    ? `<h2>Dự kiến tại xe (${j.robot.map((v, i) => num(v, i < 2 ? 3 : 1)).join(", ")})</h2>` +
      (pred.length ? `<ul class="small">${pred.join("")}</ul>` : `<p class="dim" title="Theo extrinsic hiện tại không tag nào lọt vào khung.">Không có tag dự kiến trong khung</p>`)
    : "";

  // camera
  const camRow = (name, c) => "<tr>" + [name, num(c.x, 3), num(c.y, 3), num(c.z, 3), num(c.yaw, 1), num(c.pitch, 1),
    num(c.roll, 1)].map((h) => `<td>${oCo(h)}</td>`).join("") + "</tr>";
  const cams = d.tags.filter((t) => t.camera).map((t) => camRow(`tag ${t.id}${t.accepted ? "" : " (bị loại)"}`, t.camera));
  if (d.camera) cams.push(camRow("<b>pose xe + extrinsic</b>", d.camera));
  $("cams").tBodies[0].innerHTML = cams.join("") || `<tr><td colspan="7" class="dim">chưa có tag xếp được 4 góc</td></tr>`;

  const ex2 = d.tags.filter((t) => t.extr);
  $("extr").innerHTML = ex2.length
    ? `<div class="tw"><table><thead><tr><th>tag</th><th>x m</th><th>y m</th><th>z m</th><th>yaw°</th><th>pitch°</th><th>roll°</th></tr></thead><tbody>` +
      ex2.map((t) => camRow(`tag ${t.id}`, t.extr)).join("") +
      `</tbody></table></div><p class="dim small">yaml hiện tại: ${esc(info.extrinsic)}</p>`
    : `<span class="dim small">chưa có – nhập Vị trí xe THẬT (cần tag xếp được 4 góc).</span>`;

  renderVerify(j, d);
  // Không tag nào qua nổi ngưỡng của DỊCH VỤ: pose dưới đây chỉ là số của trang chẩn đoán.
  const chiCd = d.n_dich_vu === 0
    ? `<br><span class="viol small">(chỉ chẩn đoán, dịch vụ KHÔNG gửi)</span>` : "";
  $("pose").innerHTML = d.pose
    ? `<p>Pose XE: x ${num(d.pose.x, 3)} · y ${num(d.pose.y, 3)} m · yaw ${num(d.pose.yaw, 1)}° · tin cậy ${num(d.conf, 2)}
       (±${num(d.sig_mm, 0)} mm ±${num(d.sig_deg, 1)}°, rms ${num(d.rms, 2)} px${d.amb ? ", MƠ HỒ" : ""})${chiCd}</p>`
    : `<p class="dim">Pose xe: không có (không tag nào qua bộ lọc).</p>`;
  $("pose").title = $("pose").textContent.trim();
}


// ---------------------------------------------------------------- ô KIỂM CHỨNG (pose localize vs xe THẬT)
function renderVerify(j, d) {
  const box = $("verify");
  if (!j.robot) {
    box.className = "";
    box.innerHTML = `<span class="dim small" title="Nhập Vị trí xe THẬT (ô dưới ảnh) để so pose localize với số đo thước">chưa nhập vị trí xe thật.</span>`;
    return;
  }
  const v = j.verify;
  if (!v) {
    box.className = "vbox";
    box.innerHTML = `<b>Kiểm chứng</b><br><span class="dim" title="Không tag nào qua bộ lọc nên chưa so được">chưa có pose localize</span>`;
    return;
  }
  box.className = "vbox " + (v.ok ? "vpass" : "vfail");
  const r = j.robot;
  box.innerHTML = `<b>Kiểm chứng ${v.ok ? "ĐẠT" : "TRƯỢT"}</b>
    <span class="dim small">(ngưỡng |Δ| ≤ ${num(v.tol_mm, 0)} mm, |Δyaw| ≤ ${num(v.tol_deg, 0)}°, conf ≥ ${num(v.conf_min, 2)})</span>
    <div class="tw"><table><thead><tr><th>Δx mm</th><th>Δy mm</th><th>|Δ| mm</th><th>Δyaw °</th><th>conf</th></tr></thead>
    <tbody><tr><td>${num(v.dx_mm, 1)}</td><td>${num(v.dy_mm, 1)}</td><td><b>${num(v.d_mm, 1)}</b></td>
    <td><b>${num(v.dyaw_deg, 2)}</b></td><td>${num(v.conf, 2)}</td></tr></tbody></table></div>
    <div class="small">xe THẬT (${r.map((x, i) => num(x, i < 2 ? 3 : 1)).join(", ")}) · Δ = localize − thật</div>
    ${v.fail.length ? `<div class="small viol">TRƯỢT: ${v.fail.map(esc).join("; ")}</div>` : ""}
    <div class="ctl"><div><button type="button" id="vf-write">Ghi kiểm chứng</button>
      <span id="vf-msg" class="dim small">${esc(vfMsg)}</span></div></div>`;
  $("vf-write").onclick = async () => {
    vfMsg = "đang ghi…";
    $("vf-msg").textContent = vfMsg;
    const r2 = await (await fetch("/api/verify/write", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" })).json();
    vfMsg = r2.ok ? "đã ghi " + r2.file : "LỖI: " + r2.error;
    $("vf-msg").textContent = vfMsg;
  };
}
let vfMsg = "";

async function tick() {
  if ($("khung").dataset.khuMo === "xm") { setTimeout(tick, 500); return; }     // thẻ Xem: không giải tag
  try {
    const r = await fetch("/api/diag", { cache: "no-store" });
    const j = await r.json();
    render(j);
    renderQuality(j);
    // ảnh do /overlay.mjpg tự đẩy (MJPEG) -> không kéo /frame.jpg theo seq nữa
  } catch (e) {
    $("st-err").textContent = "mất kết nối tới tagview: " + e;
    if (window.NhatKy) window.NhatKy.doi("anh", "canh", "Mất kết nối tới AGV Live.");
  }
  setTimeout(tick, 250);
}

async function post(body) {
  const r = await fetch("/api/opts", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  const j = await r.json();
  $("robot-msg").textContent = j.ok ? "" : j.error;
  return j;
}

$("opt-sat").onchange = (e) => post({ show_sat: e.target.checked });
$("robot-form").onsubmit = (e) => { e.preventDefault(); post({ robot: $("robot").value }).then((j) => { if (j.ok) $("robot-msg").textContent = "đã đặt"; }); };
$("robot-clear").onclick = () => { $("robot").value = ""; post({ robot: "" }); };
$("thr").textContent = JSON.stringify(window.TV_INFO.filters, null, 1) + `\nvùng tag cảnh báo khi > ${100 * window.TV_INFO.region_warn} % điểm ảnh cháy hoặc tương phản (p95−p5) < ${window.TV_INFO.region_min_contrast}`;
tick();

// ---------------------------------------------------------------- tiêu chuẩn ảnh + v4l2
const ST_TXT = { ok: "đạt", warn: "tạm", bad: "CHƯA ĐẠT", na: "chưa đo được" };
const ST_REF = { ok: "trong ngưỡng", warn: "ngoài ngưỡng", bad: "ngoài ngưỡng", na: "–" };

const STD_MS = 1000;                 // làm mới bảng ~1 lần/giây
const STD_GIU = 2;                   // trạng thái mới phải thấy liên tiếp từng này lần mới đổi
let stdLuc = 0;
const stdNho = {};

// trạng thái đang hiển thị của một dòng (chống nhấp nháy)
function stdOn(khoa, moi) {
  const o = stdNho[khoa] || (stdNho[khoa] = { hien: moi, cho: moi, n: 0 });
  if (moi === o.hien) o.n = 0;
  else {
    o.n = moi === o.cho ? o.n + 1 : 1;
    if (o.n >= STD_GIU) { o.hien = moi; o.n = 0; }
  }
  o.cho = moi;
  return o.hien;
}

function stdChu(el, chu, title) {
  if (el.textContent !== chu) el.textContent = chu;
  const t = title === undefined ? chu : title;
  if (el.title !== t) el.title = t;
}

function renderStd(q) {
  const gio = Date.now();
  if (gio - stdLuc < STD_MS) return;
  stdLuc = gio;
  stdChu($("std-age"), `(khung cách đây ${q.age_s} s)`);
  const [dat, pham] = stdOn("tong", `${q.passed ? 1 : 0}|${q.scope}`).split("|");
  const tot = $("std-total");
  const lop = "total " + (dat === "1" ? "pass" : "fail");
  if (tot.className !== lop) tot.className = lop;
  stdChu(tot, (dat === "1" ? "ẢNH ĐẠT CHUẨN" : "ẢNH CHƯA ĐẠT") +
    (pham === "vung tag" ? " – chấm theo tag xấu nhất (margin, tương phản, cháy vùng tag)" : " – chưa có tag - chấm theo toàn khung"));
  const hang = $("std").tBodies[0].rows;
  for (let i = 0; i < hang.length; i++) {
    const tr = hang[i], r = q.rows[i];
    let o = ["", "", "", ""], cls = "";
    if (r) {
      const [tinh, st] = stdOn(r.key, `${r.counts === false ? 0 : 1}|${r.status}`).split("|");
      const ref = tinh === "0";
      cls = "st-" + (ref ? "ref" : st);
      o = [r.name + (ref ? " (tham khảo)" : ""), r.rule, `${(ref ? ST_REF : ST_TXT)[st]} · ${r.current}`, r.note];
    }
    if (tr.className !== cls) tr.className = cls;
    o.forEach((chu, k) => stdChu(tr.cells[k], chu));
  }
  const li = $("std-suggest").querySelectorAll("li");
  for (let i = 0; i < li.length; i++) {
    const g = q.suggest[i] || "";
    const lop2 = g.startsWith("DAT CHUAN") ? "good" : "";
    if (li[i].className !== lop2) li[i].className = lop2;
    stdChu(li[i], g);
  }
}

function renderQuality(j) {
  const q = j.quality;
  if (!q) return;
  renderStd(q);
  const v = j.v4l2;
  if (!v) { $("v4l2-st").textContent = "đang tắt"; return; }
  $("v4l2-canh").textContent = v.canh || "";                     // đỏ ở hàng đầu trang
  $("v4l2-canh").title = v.canh || "";
  $("v4l2-canh").hidden = !v.canh;
  if (window.NhatKy) {
    window.NhatKy.doi("v4l2", "canh", v.canh || "");
    window.NhatKy.doi("v4l2-doi", "tin", v.event ? `Camera đổi cấu hình lúc ${v.event.time}: ${v.event.text.join("; ")}` : "");
  }
  $("v4l2-st").textContent = v.error ? "LỖI: " + v.error : `${v.n_ctrl} control · ${v.device}`;
  const b = $("v4l2-banner");
  if (v.event) {
    b.hidden = false;
    b.title = "Không tự lưu file – bấm \"Lưu cấu hình hiện tại\" nếu muốn giữ";
    b.innerHTML = `<button type="button" id="ban-x">Đóng</button><b>${v.event.time} – ${v.event.text.map(esc).join("; ")}</b>
      <br>Gợi ý theo ảnh hiện tại: ${q.suggest.map(esc).join(" · ")}`;
    $("ban-x").onclick = () => fetch("/api/v4l2/dismiss", { method: "POST" });
  } else b.hidden = true;
}

const fmtVal = (v) => (v === null || v === undefined ? "(không có)" : esc(v));

// bấm một file trong danh sách -> xem đủ nội dung (bảng điều khiển + danh sách: v4l2panel.js)
async function showSnap(f) {
  const d = await (await fetch("/api/v4l2/file/" + encodeURIComponent(f))).json();
  if (d.error) { $("v4l2-view").textContent = d.error; return; }
  const st = d.stats ? Object.entries(d.stats).map(([k, v]) => `${esc(k)}=${esc(JSON.stringify(v))}`).join(" · ") : "không có khung lúc chụp";
  $("v4l2-view").innerHTML = `<h2>${esc(f)}</h2><p class="small">${esc(d.time)} · ${esc(d.device)} · ${esc(d.reason)}
    ${d.note ? "<br><b>Ghi chú:</b> " + esc(d.note) : ""}
    ${d.changed && d.changed.length ? "<br><b>Đổi:</b> " + d.changed.map((c) => `${esc(c.name)}: ${fmtVal(c.old)} → ${fmtVal(c.new)}`).join("; ") : ""}</p>
    <p class="small"><b>Ảnh lúc chụp:</b> ${st}</p>
    <div class="tw"><table><thead><tr><th>control</th><th>value</th><th>min</th><th>max</th><th>default</th><th>flags</th></tr></thead><tbody>` +
    Object.entries(d.controls || {}).map(([n, c]) => `<tr><td>${esc(n)}</td><td>${esc(c.value)}${c.label ? " (" + esc(c.label) + ")" : ""}</td>
      <td>${esc(c.min ?? "")}</td><td>${esc(c.max ?? "")}</td><td>${esc(c.default ?? "")}</td><td>${esc(c.flags ?? "")}</td></tr>`).join("") +
    "</tbody></table></div>";
}

const v4l2Panel = V4L2Panel({ onSelect: showSnap, visible: () => $("khung").getAttribute("data-khu-mo") === "ch" });
v4l2Panel.refresh();
const v4l2Agent = V4L2Agent(v4l2Panel, () => $("khung").getAttribute("data-khu-mo") === "ch");

// ---------------------------------------------------------------- mẫu "tâm tag ở ĐIỂM CHÍNH" (roll/pitch/z)
const CTR_COLS = [["tag_id", "tag", 0], ["dx_px", "dx px", 1], ["dy_px", "dy px", 1], ["dist_m", "dist m", 3],
                  ["cam_z_m", "z m", 4], ["roll_deg", "roll°", 2], ["pitch_deg", "pitch°", 2], ["yaw_deg", "yaw°", 2],
                  ["reproj_px", "chiếu lại px", 2], ["so_khung", "khung", 0], ["std_z_mm", "std z mm", 1],
                  ["std_pitch_deg", "std pitch°", 2]];

function renderCenter(c) {
  const msg = $("ctr-msg"), out = $("ctr-out");
  if (c.busy) {
    msg.textContent = `đang lấy khung ${c.busy.n}/${c.busy.total}…`;
    return true;
  }
  const L = c.last;
  if (!L) { msg.textContent = ""; return false; }
  if (window.NhatKy) window.NhatKy.doi("ctr", L.error ? "canh" : "tin",
    L.error ? `Ghi mẫu tâm tag: ${L.error}` : `${L.time} – đã ghi ${L.rows.length} dòng mẫu tâm tag.`);
  if (L.error) {
    msg.innerHTML = `<span class="err">${esc(L.error)}</span>`;
    out.innerHTML = "";
    return false;
  }
  msg.textContent = `${L.time} – đã ghi ${L.rows.length} dòng`;
  out.innerHTML = `<p class="small">Đã ghi <code>${esc(L.file)}</code></p>` +
    `<div class="tw"><table><thead><tr>${CTR_COLS.map((c2) => `<th>${c2[1]}</th>`).join("")}<th>giữa ảnh</th></tr></thead><tbody>` +
    L.rows.map((r) => `<tr><td>${CTR_COLS.map((c2) => num(r[c2[0]], c2[2])).join("</td><td>")}</td>` +
      `<td>${r.giua_anh ? '<span class="tag-ok">GIỮA ẢNH</span>' : '<span class="viol">chưa giữa</span>'}</td></tr>`).join("") +
    "</tbody></table></div>";
  return false;
}

async function pollCenter() {
  try {
    const c = await (await fetch("/api/center/state", { cache: "no-store" })).json();
    if (renderCenter(c)) setTimeout(pollCenter, 400);
  } catch (e) { $("ctr-msg").textContent = "lỗi: " + e; }
}

$("ctr-sample").onclick = async () => {
  $("ctr-msg").textContent = "đang bắt đầu…";
  const r = await fetch("/api/center/sample", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ frames: Number($("ctr-frames").value) }),
  });
  const j = await r.json();
  if (!j.ok) { $("ctr-msg").innerHTML = `<span class="err">${esc(j.error)}</span>`; return; }
  pollCenter();
};
pollCenter();
