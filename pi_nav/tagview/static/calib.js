// Vị trí đo thước: mục 3 luôn là Tự do (kèm dòng nhắc nên đo gì tiếp); mục 4 có hàng nút Tag, mốc. Sơ đồ phòng vẽ theo vị trí đang chọn;
// điểm Tag lấy lại từ plan_calib_poses.py (--html) qua /api/calib/plan (CHỈ ĐỌC). Không thư viện ngoài.
// Phiên 6 điểm / --fit trên web đã BỎ 2026-11-22 (check_pose.py --fit vẫn chạy từ terminal).
"use strict";
(function () {
  const $c = (id) => document.getElementById(id);
  const escC = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const f0 = (v) => (v === null || v === undefined ? "–" : Number(v).toFixed(0).replace(/^-0$/, "0").replace("-", "−"));
  let D = null, dangChon = null, PTS = [];      // PTS: điểm Tag rồi tới mốc lộ trình
  const ten = (p) => (p.tu_do ? "Tự do" : p.moc ? `Mốc ${p.moc}` : `Tag ${p.tag_id}`);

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
    // vùng chạy (đa giác vuông của bản đồ đang dùng): cạnh dọc ở mép ngoài nét liền, còn lại nét đứt
    const rp = D.run_poly || [[run.x_min, run.y_min], [run.x_max, run.y_min], [run.x_max, run.y_max], [run.x_min, run.y_max]];
    const seg = (a, b, dash) => el("line", { x1: a[0], y1: a[1], x2: b[0], y2: b[1], stroke: "var(--wall)", "stroke-width": 1.5,
      ...NSS, ...(dash ? { "stroke-dasharray": "6,3" } : {}) });
    rp.forEach((p, i) => {
      const q = rp[(i + 1) % rp.length];
      seg(P(p[0], p[1]), P(q[0], q[1]), !(p[0] === q[0] && (p[0] === run.x_min || p[0] === run.x_max)));
    });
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

  function drawPoint(pt) {
    if (!dyn) return;
    clear(dyn);
    scene.car = scene.cam = null;
    $c("calmap-sel").textContent = `– ${ten(pt)}`;
    if (pt.x_mm === undefined) { schedule(); return; }            // không có chỗ đặt xe định trước
    const S = MV.SCALE;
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
    // chấm + nhãn ở lớp phủ; toạ độ ghi ở dòng "đặt tâm xe" phía trên sơ đồ
    scene.car = { x: pt.x_mm, y: pt.y_mm, labels: [ten(pt)] };
    const cm = carMm(cx, cy);
    scene.cam = { x: cm[0], y: cm[1] };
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

  // ------------------------------------------------------------------ hướng dẫn đặt xe (một dòng)
  function updateInfo(pt) {
    const phu = pt.moc ? ` · ô (${pt.i}, ${pt.j})` : "";
    $c("cal-info").innerHTML = pt.tu_do ? "Chọn Tag hoặc mốc để đo ở điểm định trước."
      : `<b>${ten(pt)}:</b> `
        + `đặt tâm xe ở x ${f0(pt.x_mm)}, y ${f0(pt.y_mm)} mm, hướng ${f0(pt.yaw_deg)}°${phu}`;
  }

  // ------------------------------------------------------------------ cảnh báo (chỉ đổi lời; số liệu từ máy chủ)
  const soVN = (v) => String(v).replace("-", "−").replace(".", ",");
  function loiDiem(w) {
    let m = /^NGOAI BIEN (\w+)$/.exec(w);
    if (m) return `điểm đặt xe nằm ngoài vùng chạy theo trục ${m[1]}.`;
    if (w === "NGOAI VUNG CHAY") return "điểm đặt xe nằm ngoài vùng chạy của bản đồ.";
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

  function ve(p) { if (D) drawPoint(p); updateInfo(p); }
  function select(p, nut) {
    dangChon = p;
    [...$c("cal-tags").children].forEach((b) => b.classList.toggle("active", b === nut));
    ve(p);
    if (window.PlaceBox) window.PlaceBox.chon(p, () => ve(p));            // sửa hướng mốc -> vẽ lại xe
  }
  const tuDo = () => select({ tu_do: true, yaw_deg: 0 }, null);
  // một dòng nhắc, không bắt đặt đúng toạ độ; hieuchuan.js báo khi gợi ý đổi (vừa có trạng thái, vừa ghi / xoá mẫu)
  function goiYDoi() {
    const H = window.HieuChuan, g = H && H.goiY(), t = g && window.PlaceBox && window.PlaceBox.tuongMui(g);
    $c("do-goi").textContent = t ? `Nên đo tiếp: mũi hướng về ${t}.` : H && H.daHet() ? "Đã đo đủ các hướng gợi ý." : "Chưa có gợi ý đo tiếp.";
  }
  window.DiemDo = { goiYDoi };

  function themNut(chu, lop, title, lay) {
    const b = document.createElement("button");
    b.type = "button"; b.textContent = chu; b.className = lop;
    if (title) b.title = title;
    b.onclick = () => select(lay(), b);
    $c("cal-tags").appendChild(b);
    return b;
  }

  // ------------------------------------------------------------------ khởi tạo
  async function init() {
    const k = await api("/api/calib/plan");
    if (k && k.points) D = k;
    else {
      const loi = `Không lập được kế hoạch điểm đo: ${(k && k.error) || "máy chủ không nêu lý do"}.`;
      $c("cal-info").insertAdjacentHTML("afterend", `<p class='err'>${escC(loi)}</p>`);
      if (window.NhatKy) window.NhatKy.them("canh", loi);
    }
    if (D && D.loi_lap_lai && window.NhatKy) {
      window.NhatKy.them("canh", `Đang dùng kế hoạch điểm đo cũ, lập lại bị lỗi: ${D.loi_lap_lai}.`);
    }
    const m = await api("/api/place/marks");
    PTS = (D ? D.points : []).concat((m && m.marks) || []);
    if (window.PlaceBox) window.PlaceBox.nap(m);
    goiYDoi();
    PTS.forEach((p, i) => {
      const b = themNut(p.moc || ten(p), p.moc ? "moc" : "", p.moc ? `Mốc lộ trình ${p.moc} (AGV Map)` : p.direction, () => p);
      const cb = canhBao(p, i);
      if (cb.length) danhDau(b, cb);
    });
    // mới nhất ở trên: ghi ngược để điểm đầu danh sách nằm đầu nhật ký
    if (window.NhatKy) PTS.flatMap(canhBao).reverse().forEach((c) => window.NhatKy.them("canh", c));
    if (D) {
      drawStatic();
      setupMapControls();
      // mục gập: lúc đóng sơ đồ không có kích thước -> mở ra thì vẽ lại
      for (const i of ["gap-map", "hc-c3", "hc-c4", "dat-box"]) if ($c(i).addEventListener) $c(i).addEventListener("toggle", schedule);
    }
    if (!dangChon) tuDo();                                         // có thể đã bấm một nút trong lúc chờ
  }
  if ($c("hc-c3").addEventListener) $c("hc-c3").addEventListener("toggle", () => { if ($c("hc-c3").open && dangChon && !dangChon.tu_do) tuDo(); });
  init();
})();
