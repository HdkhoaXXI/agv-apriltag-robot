// Panel "Hiệu chuẩn extrinsic" – hướng dẫn ĐẶT XE theo bảng tag (1 điểm / tag của apriltag.yaml) + sơ đồ phòng,
// lấy lại từ plan_calib_poses.py (--html) qua /api/calib/plan (CHỈ ĐỌC). Không thư viện ngoài.
// Phiên 6 điểm / --fit trên web đã BỎ 2026-11-22 (check_pose.py --fit vẫn chạy từ terminal).
"use strict";
(function () {
  const $c = (id) => document.getElementById(id);
  const escC = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const f0 = (v) => (v === null || v === undefined ? "–" : Number(v).toFixed(0));
  let D = null, selected = -1, PTS = [];       // PTS: điểm Tag rồi tới mốc lộ trình
  const ten = (p) => (p.moc ? `Mốc ${p.moc}` : `Tag ${p.tag_id}`);

  async function api(url, body) {
    const opt = body === undefined ? { cache: "no-store" } :
      { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
    const r = await fetch(url, opt);
    let j = {};
    try { j = await r.json(); } catch (e) { j = { ok: false, error: "HTTP " + r.status }; }
    j._status = r.status;
    return j;
  }

  // ------------------------------------------------------------------ sơ đồ (như plan_calib_poses.py)
  // Mục riêng #calmap trong cột trái. Toán (khung, zoom, bước lưới, số viền, trục gốc, đặt nhãn) ở static/mapview.js;
  // ở đây chỉ VẼ. Lớp: gGrid (lưới) < tĩnh (tường, mặt tag – kích thước thật) < dyn (xe + nón nhìn – kích thước thật)
  // < ov (trục gốc, chấm, nhãn, dải số viền – tính lại theo px màn hình mỗi lần zoom / kéo / đổi bước / đổi cỡ).
  const MV = MapView, NS = "http://www.w3.org/2000/svg";
  const NSS = { "vector-effect": "non-scaling-stroke" };       // nét giữ độ dày trên màn hình khi zoom
  let svg, gGrid, dyn, ov, fr = null, view = null, gridIdx = 0, drag = null, lastWheel = 0, rafPending = false;
  let autoMsg = "", autoMsgT = 0;
  const scene = { tags: [], run: null, car: null, cam: null, truth: null };
  function el(tag, attrs, parent) {
    const e = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attrs || {})) e.setAttribute(k, v);
    (parent || svg).appendChild(e);
    return e;
  }
  function clear(g) { while (g && g.firstChild) g.removeChild(g.firstChild); }
  const P = (x, y) => MV.P(fr, x, y);

  function drawStatic() {
    svg = $c("cal-map");
    fr = MV.frame(D.room);
    const room = D.room, run = D.run_area, S = MV.SCALE;
    svg.innerHTML = "";
    const defs = el("defs", {});
    function marker(id, color) {                                  // mũi tên kích thước thật, phóng to cùng vật
      const m = el("marker", { id, viewBox: "0 0 10 10", refX: "10", refY: "5", markerUnits: "userSpaceOnUse",
        markerWidth: "9", markerHeight: "9", orient: "auto-start-reverse" }, defs);
      el("path", { d: "M0,0 L10,5 L0,10 z", fill: color }, m);
    }
    marker("c-arrow-tag", "var(--tag-fill)"); marker("c-arrow-car", "var(--car)"); marker("c-arrow-cam", "var(--accent2)");
    gGrid = el("g", {});
    // tường phòng: đa giác của bản đồ đang dùng (khung `room` chỉ để định cỡ sơ đồ)
    const walls = D.walls || [[room.x_min, room.y_min], [room.x_max, room.y_min], [room.x_max, room.y_max],
                              [room.x_min, room.y_max]];
    el("polygon", { points: walls.map((p) => P(p[0], p[1]).join(",")).join(" "), fill: "none",
      stroke: "var(--wall)", "stroke-width": 2, ...NSS });
    // vùng chạy: cả hai biên y là giới hạn phần mềm (y_min, y_max) -> nét đứt
    const c = [P(run.x_max, run.y_max), P(run.x_max, run.y_min), P(run.x_min, run.y_min), P(run.x_min, run.y_max)];
    const seg = (a, b, dash) => el("line", { x1: a[0], y1: a[1], x2: b[0], y2: b[1], stroke: "var(--wall)", "stroke-width": 1.5,
      ...NSS, ...(dash ? { "stroke-dasharray": "6,3" } : {}) });
    seg(c[0], c[1], false); seg(c[1], c[2], true); seg(c[2], c[3], false); seg(c[3], c[0], true);
    // tag: mặt tag + mũi tên pháp tuyến vào phòng (nhãn ID ở lớp phủ)
    D.tags.forEach((t) => {
      const ctr = P(t.x_mm, t.y_mm), half = 110;                  // nửa bề rộng vạch mặt tag (mm, như bản gốc)
      const a = P(t.x_mm - t.normal_y * half, t.y_mm + t.normal_x * half), b = P(t.x_mm + t.normal_y * half, t.y_mm - t.normal_x * half);
      el("line", { x1: a[0], y1: a[1], x2: b[0], y2: b[1], stroke: "var(--tag-stroke)", "stroke-width": 3, ...NSS });
      const n = P(t.x_mm + t.normal_x * 70, t.y_mm + t.normal_y * 70);
      el("line", { x1: ctr[0], y1: ctr[1], x2: n[0], y2: n[1], stroke: "var(--tag-fill)", "stroke-width": 1.5, ...NSS, "marker-end": "url(#c-arrow-tag)" });
    });
    dyn = el("g", {});
    ov = el("g", {});
    scene.tags = D.tags; scene.run = run;
    if (!view) view = MV.home(fr.base);
    schedule();
  }

  function drawPoint(idx) {
    if (!dyn) return;
    clear(dyn);
    const pt = PTS[idx], S = MV.SCALE;
    const tag = D.tags.find((t) => t.id === pt.tag_id);
    const yaw = (pt.yaw_deg * Math.PI) / 180, cs = Math.cos(yaw), sn = Math.sin(yaw);
    const carMm = (fwd, left) => [pt.x_mm + fwd * cs - left * sn, pt.y_mm + fwd * sn + left * cs];
    const carPt = (fwd, left) => P(...carMm(fwd, left));
    const body = [carPt(-100, -70), carPt(120, -70), carPt(120, 70), carPt(-100, 70)];
    el("polygon", { points: body.map((p) => p.join(",")).join(" "), fill: "var(--cam-cone)", stroke: "var(--car)", "stroke-width": 1.5, ...NSS }, dyn);
    const c0 = carPt(0, 0), nose = carPt(140, 0);
    el("line", { x1: c0[0], y1: c0[1], x2: nose[0], y2: nose[1], stroke: "var(--car)", "stroke-width": 2, ...NSS, "marker-end": "url(#c-arrow-car)" }, dyn);
    [carPt(0, 85), carPt(0, -85)].forEach((w) => el("circle", { cx: w[0], cy: w[1], r: 15 * S, fill: "var(--wall)" }, dyn));   // bánh Ø30 mm
    // camera + nón tầm nhìn
    const cx = D.cam_ext.x_m * 1000, cy = D.cam_ext.y_m * 1000;
    const cam = carPt(cx, cy);
    const hf = (Math.max(D.half_fov_h_left, D.half_fov_h_right) * Math.PI) / 180, L = D.dist_m * 1000 * 1.3;
    const cl = carPt(cx + L * Math.cos(hf), cy + L * Math.sin(hf)), cr = carPt(cx + L * Math.cos(hf), cy - L * Math.sin(hf));
    el("polygon", { points: [cam, cl, cr].map((p) => p.map((v) => v.toFixed(1)).join(",")).join(" "),
      fill: "var(--cam-cone)", stroke: "var(--accent2)", "stroke-width": 1, ...NSS, "stroke-dasharray": "3,2" }, dyn);
    if (tag) {
      const tp = P(tag.x_mm, tag.y_mm);
      el("line", { x1: cam[0], y1: cam[1], x2: tp[0], y2: tp[1], stroke: "var(--accent2)", "stroke-width": 1, ...NSS, "stroke-dasharray": "4,3", "marker-end": "url(#c-arrow-cam)" }, dyn);
    }
    // chấm + nhãn ở lớp phủ: nhãn dài nếu có chỗ, không thì nhãn ngắn (đầy đủ ở dòng tiêu đề sơ đồ)
    const full = `(${f0(pt.x_mm)}, ${f0(pt.y_mm)}) mm, ${Number(pt.yaw_deg).toFixed(0)}°`;
    const nhan = pt.moc ? ten(pt) : `Điểm ${idx + 1}`;
    scene.car = { x: pt.x_mm, y: pt.y_mm, labels: [`${nhan}: ${full}`, nhan] };
    const cm = carMm(cx, cy);
    scene.cam = { x: cm[0], y: cm[1] };
    $c("calmap-sel").textContent = `– đang xem ${pt.moc ? `mốc ${pt.moc}` : `điểm ${idx + 1}: Tag ${pt.tag_id}`}, kế hoạch ${full}`;
    schedule();
  }

  // ------------------------------------------------------------------ vẽ lớp phủ (lưới, trục, nhãn) theo khung nhìn
  function schedule() {
    if (rafPending) return;
    rafPending = true;
    (window.requestAnimationFrame || ((f) => setTimeout(f, 16)))(render);
  }
  function render() {
    rafPending = false;
    if (!svg || !fr || !view) return;
    svg.setAttribute("viewBox", MV.viewBox(fr.base, view).map((v) => v.toFixed(3)).join(" "));
    const z = MV.zoomOf(view), g = MV.GRID[gridIdx];
    $c("map-zoom").textContent = `zoom ${z}×`;
    $c("map-grid").innerHTML = `${g.name}<small>ô ${g.mm} mm</small>`;
    $c("map-in").disabled = z >= MV.ZOOM_MAX;
    $c("map-out").disabled = z <= MV.ZOOM_MIN;
    // chuột kéo được ở MỌI mức zoom (con trỏ grab đặt trong CSS); .pannable chỉ chặn cuộn trang khi > 1×
    svg.classList.toggle("pannable", z > 1);
    const q = dims();
    const L = MV.layout(fr, view, q.cw, q.ch, gridIdx, scene);
    clear(gGrid); clear(ov);
    for (const l of L.grid) el("line", { x1: l.x1, y1: l.y1, x2: l.x2, y2: l.y2, class: l.major ? "grid-major" : "grid", ...NSS }, gGrid);
    for (const a of L.arms) {                        // nhánh 250 mm; bị cắt ở mép -> mũi ">" ở đầu cắt
      el("line", { x1: a.x1, y1: a.y1, x2: a.x2, y2: a.y2, class: a.clipped ? "arm clipped" : "arm", ...NSS }, ov);
      for (const h of a.head) el("line", { x1: h.x1, y1: h.y1, x2: h.x2, y2: h.y2, class: "arm", ...NSS }, ov);
    }
    for (const d of L.dots) el("circle", { cx: d.x, cy: d.y, r: d.r, class: "dot-" + d.cls }, ov);
    const halo = L.s > 0 ? 3 / L.s : 0;              // viền tối quanh chữ, 3 px màn hình
    const text = (t) => {
      el("text", { x: t.x, y: t.y, "font-size": t.fs, "text-anchor": t.anchor, class: "t-" + t.cls, "stroke-width": halo }, ov).textContent = t.text;
    };
    L.texts.filter((t) => t.cls !== "tick").forEach(text);
    // dải số viền trên cùng (có nền): kéo sơ đồ thì nhãn cố định trôi xuống dưới dải bị che, không đè chữ
    for (const b of L.bands) el("rect", { x: b.x, y: b.y, width: Math.max(0, b.w), height: Math.max(0, b.h), class: "band" }, ov);
    for (const t of L.ticks) el("line", { x1: t.x1, y1: t.y1, x2: t.x2, y2: t.y2, class: "tickmark", ...NSS }, ov);
    L.texts.filter((t) => t.cls === "tick").forEach(text);
    const note = L.note || (Date.now() - autoMsgT < 5000 ? autoMsg : "");
    $c("map-note").textContent = note;
    $c("map-note").hidden = !note;
    $c("map-unit").textContent = L.unit ? `số viền: ${L.unit}` : "";
    const ax = $c("map-axis");
    if (ax) ax.textContent = L.armClipped ? ` – đang phóng to: nhánh bị cắt ở mép khung (mũi > = còn tiếp), độ dài thật vẫn ${L.armMm} mm` : "";
  }

  // ------------------------------------------------------------------ nút / chuột
  // cỡ vùng vẽ (px): đo div bọc (clientWidth của <svg> không tin được trên mọi trình duyệt) trừ viền 1 px mỗi bên
  function dims() {
    const w = svg.parentNode;
    return { cw: Math.max(0, w.clientWidth - 2), ch: Math.max(0, w.clientHeight - 2) };
  }
  function sizePx() { const q = dims(); q.s = MV.pxPerUnit(fr.base, view, q.cw, q.ch); return q; }
  function svgPoint(evt) {                          // toạ độ màn hình -> SVG ("meet", căn giữa – cùng công thức layout)
    const r = svg.getBoundingClientRect(), q = sizePx();
    if (!(q.s > 0)) return null;
    return { x: view.cx + (evt.clientX - r.left - 1 - q.cw / 2) / q.s,
             y: view.cy + (evt.clientY - r.top - 1 - q.ch / 2) / q.s };
  }
  function zoomBy(dir, evt) {
    if (!fr) return;
    const a = evt ? svgPoint(evt) : null;
    view = a ? MV.step(fr.base, view, dir, a.x, a.y) : MV.step(fr.base, view, dir);
    schedule();
  }
  function setupMapControls() {
    $c("map-in").onclick = () => zoomBy(+1);
    $c("map-out").onclick = () => zoomBy(-1);
    $c("map-home").onclick = () => { if (fr) { view = MV.home(fr.base); schedule(); } };   // giữ bước lưới
    $c("map-grid").onclick = () => {
      if (!fr) return;
      const q = sizePx(), r = MV.cycleGrid(fr.base, view, gridIdx, q.cw, q.ch);
      gridIdx = r.gi; view = r.view;
      const g = MV.GRID[gridIdx];
      autoMsg = r.autoZoom ? (r.enough ? `tự phóng to lên ${MV.zoomOf(view)}× để thấy lưới ${g.mm} mm`
        : `đã lên trần ${MV.ZOOM_MAX}× nhưng màn hình quá hẹp cho lưới ${g.mm} mm`) : "";
      autoMsgT = Date.now();
      if (autoMsg) setTimeout(schedule, 5100);
      schedule();
    };
    svg.addEventListener("wheel", (e) => {
      e.preventDefault();
      const now = Date.now();
      if (now - lastWheel < 120 || !e.deltaY) return;   // touchpad bắn nhiều sự kiện nhỏ: tối đa 1 nấc / 120 ms
      lastWheel = now;
      zoomBy(e.deltaY < 0 ? +1 : -1, e);
    }, { passive: false });
    svg.addEventListener("pointerdown", (e) => {
      // CHUỘT: kéo ở mọi mức zoom. CẢM ỨNG / bút: chỉ khi > 1× để ≤ 1× còn cuộn được trang trên điện thoại.
      const touch = e.pointerType && e.pointerType !== "mouse";
      if (!view || e.button !== 0 || (touch && MV.zoomOf(view) <= 1)) return;
      const q = sizePx();
      if (!(q.s > 0)) return;
      drag = { id: e.pointerId, x: e.clientX, y: e.clientY, k: 1 / q.s };   // đơn vị SVG / px màn hình
      svg.setPointerCapture(e.pointerId);
      svg.classList.add("dragging");
      e.preventDefault();
    });
    svg.addEventListener("pointermove", (e) => {
      if (!drag || e.pointerId !== drag.id) return;
      view = MV.pan(fr.base, view, (e.clientX - drag.x) * drag.k, (e.clientY - drag.y) * drag.k);
      drag.x = e.clientX; drag.y = e.clientY;
      schedule();
    });
    const endDrag = (e) => {
      if (drag && e.pointerId === drag.id) { drag = null; svg.classList.remove("dragging"); }
    };
    svg.addEventListener("pointerup", endDrag);
    svg.addEventListener("pointercancel", endDrag);
    if (window.ResizeObserver) new ResizeObserver(schedule).observe(svg);   // đổi cỡ cửa sổ -> tính lại lưới / nhãn
    else window.addEventListener("resize", schedule);
  }

  // ------------------------------------------------------------------ hướng dẫn + bảng tầm nhìn
  function updateInfo(idx) {
    const pt = PTS[idx];
    const xDir = pt.x_mm >= 0 ? "phía +x (trước gốc)" : "phía −x (sau gốc)";
    const yDir = pt.y_mm >= 0 ? "phía +y (sang trái)" : "phía −y (sang phải)";
    $c("cal-info").innerHTML = `<b>${pt.moc ? `${ten(pt)}: ô (${pt.i},${pt.j})` : `Điểm ${idx + 1}: Tag ${pt.tag_id}`}</b>
      <div>Toạ độ tâm xe kế hoạch: x = ${f0(pt.x_mm)} mm, y = ${f0(pt.y_mm)} mm, yaw = ${Number(pt.yaw_deg).toFixed(1)}°</div>
      <div><b>Đo từ gốc (0,0) bằng thước:</b></div>
      <ul><li>Theo trục x: ${f0(Math.abs(pt.x_mm))} mm ${xDir}</li>
        <li>Theo trục y: ${f0(Math.abs(pt.y_mm))} mm ${yDir}</li>
        ${pt.direction ? `<li>${escC(pt.direction)}</li>` : ""}</ul>`;
    const vis = D.visibility[idx];
    if (!vis) { $c("cal-vis").innerHTML = "<p class='dim'>Chỉ tính cho điểm Tag.</p>"; return; }
    let h = `<table><thead><tr><th>Tag</th><th>Khoảng cách sàn</th><th>Chênh cao</th>
      <th>pitch ${D.cam_ext.pitch_deg}° (yaml)</th><th>pitch −4.24° (fit cũ)</th></tr></thead><tbody>`;
    vis.forEach((v) => {
      const a = v.do_tay, b = v.fit_cu;
      h += `<tr><td><b>ID${v.tag_id}</b>${v.is_target ? " ★" : ""}</td><td>${f0(a.dist_floor_mm)} mm</td>
        <td>${a.dz_mm >= 0 ? "+" : ""}${f0(a.dz_mm)} mm</td>
        <td class="${a.visible ? "ok" : "ng"}">${escC(a.reason)}${a.visible ? ` (lề ${f0(a.margin_px)} px)` : ""}</td>
        <td class="${b.visible ? "ok" : "ng"}">${escC(b.reason)}${b.visible ? ` (lề ${f0(b.margin_px)} px)` : ""}</td></tr>`;
    });
    $c("cal-vis").innerHTML = h + "</tbody></table>";
  }

  // ------------------------------------------------------------------ cảnh báo (chỉ đổi lời; số liệu từ máy chủ)
  const soVN = (v) => String(v).replace("-", "−").replace(".", ",");
  function loiDiem(w) {
    let m = /^NGOAI BIEN (\w+)$/.exec(w);
    if (m) return `điểm đặt xe nằm ngoài vùng chạy theo trục ${m[1]}.`;
    m = /^SAT TUONG ?(.*) \(le (-?\d+) mm < (\d+)\)$/.exec(w);
    if (m) return `điểm đặt xe quá sát tường${m[1] ? " " + m[1] : ""} (cách ${soVN(m[2])} mm, cần ít nhất ${m[3]} mm).`;
    return w;
  }
  function canhBao(p, i) {
    const ra = [], dich = !p.moc && (D.visibility[i] || []).find((v) => v.is_target);
    for (const [k, pitch] of dich ? [["do_tay", D.cam_ext.pitch_deg], ["fit_cu", -4.24]] : []) {
      const r = dich[k];
      if (!r || r.visible) continue;
      const loi = r.reason === "phía sau camera" ? "thẻ nằm phía sau camera" : "thẻ bị cắt mép khung ảnh";
      ra.push(`${ten(p)}: ${loi} ở điểm đặt xe (pitch ${soVN(pitch)}°).` +
        (D.dist_m > 0.8 ? " Chọn điểm gần thẻ hơn (khoảng 0,8 m)." : ""));
    }
    for (const w of p.warns || []) ra.push(`${ten(p)}: ${loiDiem(w)}`);
    return [...new Set(ra)];
  }

  // dấu ⚠ trên nút: chú thích = nội dung, bấm = tới dòng nhật ký
  function danhDau(nut, ds) {
    const d = document.createElement("span");
    d.className = "nk-dau"; d.textContent = "⚠"; d.title = ds.join("\n");
    d.onclick = (e) => { e.stopPropagation(); if (window.NhatKy) window.NhatKy.toi("canh", ds[0]); };
    nut.appendChild(d);
  }

  function select(idx) {
    selected = idx;
    [...$c("cal-tags").children].forEach((b, i) => b.classList.toggle("active", i === idx));
    drawPoint(idx);
    updateInfo(idx);
    if (window.PlaceBox) window.PlaceBox.chon(PTS[idx], () => drawPoint(idx));    // sửa hướng mốc -> vẽ lại xe
  }

  // ------------------------------------------------------------------ khởi tạo
  async function init() {
    D = await api("/api/calib/plan");
    if (!D || !D.points) {
      $c("calib").insertAdjacentHTML("beforeend", "<p class='err'>Không lập được kế hoạch điểm đo.</p>");
      if (window.NhatKy) window.NhatKy.them("canh", "Không lập được kế hoạch điểm đo.");
      return;
    }
    const m = await api("/api/place/marks");
    PTS = D.points.concat((m && m.marks) || []);
    if (window.PlaceBox) window.PlaceBox.nap(m);
    PTS.forEach((p, i2) => {
      const b = document.createElement("button");
      b.type = "button"; b.textContent = p.moc || ten(p); b.onclick = () => select(i2);
      if (p.moc) { b.className = "moc"; b.title = `Mốc lộ trình ${p.moc} (AGV Map)`; }
      const cb = canhBao(p, i2);
      if (cb.length) danhDau(b, cb);
      $c("cal-tags").appendChild(b);
    });
    const td = document.createElement("button");               // "Tự do": đo thước không cần điểm kế hoạch
    td.type = "button"; td.textContent = "Tự do"; td.className = "moc"; td.title = "Đo thước tâm + hướng xe ở chỗ bất kỳ";
    td.onclick = () => {
      selected = -1;
      [...$c("cal-tags").children].forEach((b) => b.classList.toggle("active", b === td));
      $c("cal-info").innerHTML = "<b>Tự do</b><div>Đặt xe ở chỗ bất kỳ, chọn hướng mũi, nhập Lx, Ly, Rx, Ry.</div>";
      if (window.PlaceBox) window.PlaceBox.chonTuDo();
    };
    $c("cal-tags").appendChild(td);
    // mới nhất ở trên: ghi ngược để điểm đầu danh sách nằm đầu nhật ký
    if (window.NhatKy) PTS.flatMap(canhBao).reverse().forEach((c) => window.NhatKy.them("canh", c));
    drawStatic();
    setupMapControls();
    // mục gập: lúc đóng sơ đồ không có kích thước -> mở ra thì vẽ lại
    const gap = $c("gap-map");
    if (gap && gap.addEventListener) gap.addEventListener("toggle", schedule);
    select(0);
  }
  init();
})();
