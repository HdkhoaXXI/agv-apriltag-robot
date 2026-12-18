// Sơ đồ phòng tagview – CHỈ TOÁN, không đụng DOM (calib.js vẽ + gắn nút / chuột). Chạy được trong V8 trần
// (tests/test_tagview_mapview.py dùng py_mini_racer nếu có).
//
// Hệ toạ độ: bản đồ (x, y) mm, +x LÊN, +y TRÁI -> SVG (u, v) = (PAD + (y_max − y)·SCALE, PAD + (x_max − x)·SCALE).
// Zoom / kéo = đổi viewBox. Vật có kích thước thật (tường, mặt tag, thân xe, nón nhìn) phóng to theo viewBox;
// lớp phủ (lưới, số viền, trục gốc, chấm, nhãn) tính lại MỖI lần đổi khung nhìn theo px màn hình (layout()).
"use strict";
const MapView = (function () {
  const SCALE = 0.18, PAD = 46;                       // đơn vị SVG / mm, lề quanh phòng (đơn vị SVG)
  // Nấc zoom. Trần 40×: ô 2,5 mm cần 8 px -> zoom ≥ 8 / (2,5 · px_per_mm_ở_1×). Khung 1× rộng ~660 đơn vị (cả phòng
  // + lề, gốc ở giữa): màn ~4,3 mm/px cần ~14× (nấc 16×), sơ đồ 900 px cần ~19× (24×), điện thoại 360 px cần ~32,6×,
  // 300 px cần ~39× -> 40×.
  const LEVELS = [0.5, 0.75, 1, 1.5, 2, 3, 4, 6, 8, 12, 16, 24, 32, 40];
  const ZOOM_MIN = LEVELS[0], ZOOM_MAX = LEVELS[LEVELS.length - 1], HOME = LEVELS.indexOf(1);
  const GRID = [{ name: "1x", mm: 250 }, { name: "0.1x", mm: 25 }, { name: "0.01x", mm: 2.5 }];   // bước lưới
  const GRID_MIN_PX = 8;                              // ô lưới < 8 px màn hình -> không vẽ, lùi về lưới thô hơn
  const CHAR_W = 0.6;                                 // bề rộng 1 ký tự ≈ 0,6 × cỡ chữ (ước lượng hộp nhãn)
  const NICE = [1, 2, 5, 10, 20, 50, 100, 200, 500, 1000];
  const TICK_PX = 11;                                 // cỡ chữ số viền (px màn hình, không đổi theo zoom)
  const ARM_MM = 250;                                 // mỗi nhánh trục gốc dài 250 mm THẬT, không theo bước lưới
  // vùng trống để vẽ nhánh trục (px màn hình): phải nhường cột nút + / − / H, trên nhường dòng chú thích
  const ARM_INSET = { top: 36, right: 84, left: 8, bottom: 8 };

  // ------------------------------------------------------------------ khung bản đồ
  function P(fr, x, y) { return [PAD + (fr.room.y_max - y) * SCALE, PAD + (fr.room.x_max - x) * SCALE]; }
  function mmX(fr, v) { return fr.room.x_max - (v - PAD) / SCALE; }      // v SVG -> x mm
  function mmY(fr, u) { return fr.room.y_max - (u - PAD) / SCALE; }      // u SVG -> y mm
  // base = khung mặc định: cả phòng vừa khung VÀ gốc (0,0) ở giữa; minX..maxY = vùng tâm khung được kéo tới
  function frame(room) {
    const fr = { room, totU: (room.y_max - room.y_min) * SCALE + 2 * PAD, totV: (room.x_max - room.x_min) * SCALE + 2 * PAD };
    const o = P(fr, 0, 0);
    const hw = Math.max(o[0], fr.totU - o[0]), hh = Math.max(o[1], fr.totV - o[1]);
    fr.base = { cx: o[0], cy: o[1], w: 2 * hw, h: 2 * hh, minX: 0, minY: 0, maxX: fr.totU, maxY: fr.totV };
    return fr;
  }

  // ------------------------------------------------------------------ zoom / kéo
  function home(base) { return { i: HOME, cx: base.cx, cy: base.cy }; }    // nút H: zoom 1×, gốc ở giữa
  function zoomOf(v) { return LEVELS[v.i]; }
  // Giới hạn kéo (nới 2026-11-22): CHỈ cần còn một phần phòng trong khung – tâm khung được ra ngoài hộp phòng
  // tới nửa khung nhìn, trừ lại KEEP_FRAC để luôn còn dải phòng nhìn thấy. Nhờ vậy kéo được ở MỌI mức zoom,
  // kể cả <= 1× (trước đây kẹp tâm trong hộp phòng nên ở <= 1× không kéo được gì).
  const KEEP_FRAC = 0.25;
  function panLimits(base, v) {
    const z = LEVELS[v.i], w = base.w / z, h = base.h / z;
    const kx = Math.min(w, base.maxX - base.minX) * KEEP_FRAC, ky = Math.min(h, base.maxY - base.minY) * KEEP_FRAC;
    return { x0: base.minX - w / 2 + kx, x1: base.maxX + w / 2 - kx,
             y0: base.minY - h / 2 + ky, y1: base.maxY + h / 2 - ky };
  }
  function clampCenter(base, v) {
    const L = panLimits(base, v);
    v.cx = Math.min(Math.max(L.x0, L.x1), Math.max(Math.min(L.x0, L.x1), v.cx));
    v.cy = Math.min(Math.max(L.y0, L.y1), Math.max(Math.min(L.y0, L.y1), v.cy));
    return v;
  }
  // dir > 0: phóng to 1 nấc, dir < 0: thu nhỏ 1 nấc; (ax, ay) = điểm đứng yên (con trỏ), bỏ trống = tâm khung
  function step(base, v, dir, ax, ay) {
    const i = Math.min(LEVELS.length - 1, Math.max(0, v.i + (dir > 0 ? 1 : dir < 0 ? -1 : 0)));
    if (i === v.i) return v;
    if (ax === undefined || ay === undefined) { ax = v.cx; ay = v.cy; }
    const k = LEVELS[v.i] / LEVELS[i];
    return clampCenter(base, { i, cx: ax + (v.cx - ax) * k, cy: ay + (v.cy - ay) * k });
  }
  function pan(base, v, dx, dy) { return clampCenter(base, { i: v.i, cx: v.cx - dx, cy: v.cy - dy }); }
  function viewBox(base, v) {
    const z = LEVELS[v.i], w = base.w / z, h = base.h / z;
    return [v.cx - w / 2, v.cy - h / 2, w, h];
  }
  // px màn hình / đơn vị SVG (preserveAspectRatio "meet": lấy chiều chật hơn)
  function pxPerUnit(base, v, cw, ch) { return LEVELS[v.i] * Math.min(cw / base.w, ch / base.h); }

  // ------------------------------------------------------------------ bước lưới
  function nextGrid(gi) { return (gi + 1) % GRID.length; }               // 1x -> 0.1x -> 0.01x -> 1x
  // ô của bước gi < 8 px -> lùi dần về bước thô hơn; cả 250 mm cũng < 8 px -> không vẽ lưới (gi = −1)
  function effectiveGrid(gi, pxPerMm) {
    for (let g = gi; g >= 0; g--) if (GRID[g].mm * pxPerMm >= GRID_MIN_PX) return { gi: g, mm: GRID[g].mm, fallback: g !== gi };
    return { gi: -1, mm: null, fallback: true };
  }
  // nấc zoom nhỏ nhất để ô bước gi >= 8 px (pxPerMm1 = px/mm ở 1×); trần không đủ -> −1
  function levelFor(gi, pxPerMm1) {
    for (let i = 0; i < LEVELS.length; i++) if (GRID[gi].mm * pxPerMm1 * LEVELS[i] >= GRID_MIN_PX) return i;
    return -1;
  }
  // Nút bước lưới: sang bước kế; zoom hiện tại chưa đủ -> TỰ PHÓNG TO (quanh tâm khung) tới nấc vừa đủ
  // (trần không đủ: lên trần, autoZoom = true, enough = false). Về bước thô hơn: giữ nguyên zoom.
  function cycleGrid(base, v, gi, cw, ch) {
    const g = nextGrid(gi);
    const p1 = pxPerUnit(base, { i: HOME }, cw, ch) * SCALE;
    if (!(p1 > 0) || GRID[g].mm * p1 * LEVELS[v.i] >= GRID_MIN_PX) return { gi: g, view: v, autoZoom: false, enough: p1 > 0 };
    const need = levelFor(g, p1);
    const i = need < 0 ? LEVELS.length - 1 : need;
    return { gi: g, view: i > v.i ? { i, cx: v.cx, cy: v.cy } : v, autoZoom: i > v.i, enough: need >= 0 };
  }
  // cắt đoạn (x1,y1)->(x2,y2) theo khung r (Liang–Barsky) -> {t0, t1} (0 <= t0 <= t1 <= 1) hoặc null (ngoài khung)
  function clipSeg(x1, y1, x2, y2, r) {
    let t0 = 0, t1 = 1;
    const dx = x2 - x1, dy = y2 - y1;
    for (const [p, q] of [[-dx, x1 - r.x0], [dx, r.x1 - x1], [-dy, y1 - r.y0], [dy, r.y1 - y1]]) {
      if (p === 0) { if (q < 0) return null; continue; }
      const t = q / p;
      if (p < 0) { if (t > t1) return null; if (t > t0) t0 = t; }
      else { if (t < t0) return null; if (t < t1) t1 = t; }
    }
    return { t0, t1 };
  }
  function fmtMm(mm) { return `${mm} mm`; }
  // chỉ số vạch k (giá trị = k · cell) trong [lo, hi] – mọi bội số, không bỏ vạch nào
  function ticks(lo, hi, cell) {
    const out = [];
    if (!(hi >= lo) || !(cell > 0)) return out;
    for (let k = Math.ceil(lo / cell - 1e-9), b = Math.floor(hi / cell + 1e-9); k <= b; k++) out.push(k);
    return out;
  }
  // số trên viền: bước 250 mm ghi theo mét, 25 / 2,5 mm ghi theo mm
  function unitOf(mm) { return mm >= 250 ? "m" : "mm"; }
  function fmtTick(k, mm) {
    const v = k * mm;
    let s = mm >= 250 ? (v / 1000).toFixed(2) : Number.isInteger(v) ? String(v) : v.toFixed(1);
    if (/^-0(\.0+)?$/.test(s)) s = s.slice(1);
    return s.replace("-", "−");
  }
  // nhãn số quá sát nhau -> ghi cách n vạch (n = 1, 2, 5, 10 …, nhãn rơi đúng số tròn); VẠCH + LƯỚI vẫn đủ
  function labelEvery(cellPx, needPx) {
    for (const n of NICE) if (n * cellPx >= needPx) return n;
    return NICE[NICE.length - 1];
  }

  // ------------------------------------------------------------------ nhãn không chồng nhau
  function textBox(x, y, text, fs, anchor) {
    const w = String(text).length * CHAR_W * fs;
    const x0 = anchor === "end" ? x - w : anchor === "middle" ? x - w / 2 : x;
    return { x0, y0: y - 0.85 * fs, x1: x0 + w, y1: y + 0.25 * fs };
  }
  function overlap(a, b) {
    const w = Math.min(a.x1, b.x1) - Math.max(a.x0, b.x0), h = Math.min(a.y1, b.y1) - Math.max(a.y0, b.y0);
    return w > 0 && h > 0 ? w * h : 0;
  }
  function outside(b, vis) {
    if (!vis) return 0;
    const inside = overlap(b, vis);
    return (b.x1 - b.x0) * (b.y1 - b.y0) - inside;
  }
  // 8 hướng quanh (x, y), mặc định 3 vòng (r, 2r, 3r); y = đường chân chữ SVG
  const RINGS = [1, 2, 3], FAR_RINGS = [4, 5, 6, 7, 8];
  function ringCands(x, y, r, text, fs, diagFirst, rings) {
    const side = [[1, 0, "start"], [-1, 0, "end"], [0, -1, "middle"], [0, 1, "middle"]];
    const diag = [[0.71, 0.71, "start"], [0.71, -0.71, "start"], [-0.71, 0.71, "end"], [-0.71, -0.71, "end"]];
    const dirs = diagFirst ? diag.concat(side) : side.concat(diag);
    const out = [];
    for (const k of rings || RINGS) {
      for (const [dx, dy, anchor] of dirs) {
        const px = x + dx * r * k, py = y + dy * r * k + (dy > 0 ? 0.85 * fs : dy < 0 ? -0.25 * fs : 0.3 * fs);
        out.push({ x: px, y: py, anchor, box: textBox(px, py, text, fs, anchor) });
      }
    }
    return out;
  }
  // ứng viên đầu tiên không chồng nhãn đã đặt và nằm trong khung nhìn; không có -> ứng viên "tệ" ít nhất
  function placeLabel(cands, placed, vis) {
    let best = cands[0], bestCost = Infinity;
    for (const c of cands) {
      let cost = 0;
      for (const p of placed) cost += overlap(c.box, p);
      cost += 0.5 * outside(c.box, vis);
      if (cost === 0) return { ...c, cost };
      if (cost < bestCost) { best = c; bestCost = cost; }
    }
    return { ...best, cost: bestCost };
  }
  // nhiều bản chữ (dài -> ngắn): bản DÀI NHẤT có chỗ trống; không bản nào có -> bản cuối (ngắn nhất) ở chỗ ít chồng nhất
  function placeVariants(texts, x, y, r, fs, placed, vis, diagFirst) {
    let c = null;
    for (const text of texts) {
      c = { ...placeLabel(ringCands(x, y, r, text, fs, diagFirst), placed, vis), text };
      if (c.cost === 0) return c;
    }
    // 3 vòng đều kín (màn hẹp, thu nhỏ, điểm nằm sát trục gốc): tìm xa hơn với bản ngắn nhất, chỉ nhận chỗ TRỐNG hẳn
    const far = placeLabel(ringCands(x, y, r, c.text, fs, diagFirst, FAR_RINGS), placed, vis);
    return far.cost === 0 ? { ...far, text: c.text } : c;
  }

  // ------------------------------------------------------------------ lớp phủ (tính lại mỗi lần đổi khung nhìn)
  // scene = {tags: [{id, x_mm, y_mm, normal_x, normal_y}], run: {y_min}, car: {x, y, labels: [dài, …, ngắn]} | null,
  //          cam: {x, y} | null, truth: {x, y, labels: [...]} | null}
  // Thứ tự đặt nhãn: số viền -> trục gốc -> ID tag (cố định) -> biên tạm, (0,0), xe, toạ độ thực (tránh chồng).
  // Dải số viền vẽ TRÊN CÙNG có nền: khi kéo sơ đồ, nhãn cố định (trục / ID tag) trôi xuống dưới dải sẽ bị che.
  // -> {s, eff, vis, note, grid[], ticks[], bands[], arms[{label, x1..y2 (đoạn vẽ), fx2, fy2 (đầu 250 mm), clipped, head[]}], armMm, armClipped, dots[], texts[{x, y, text, fs, anchor, cls, box}]}
  //    mọi toạ độ / cỡ chữ theo đơn vị SVG (đã đổi từ px màn hình).
  function layout(fr, view, cw, ch, gi, scene) {
    const room = fr.room, z = LEVELS[view.i];
    const s = pxPerUnit(fr.base, view, cw, ch);
    const out = { s, eff: null, vis: null, note: "", grid: [], ticks: [], bands: [], arms: [], dots: [], texts: [] };
    if (!(s > 0)) return out;
    const px = (n) => n / s;
    const pxmm = s * SCALE;
    const clamp = (a, lo, hi) => Math.min(hi, Math.max(lo, a));
    const vis = { x0: view.cx - cw / 2 / s, x1: view.cx + cw / 2 / s, y0: view.cy - ch / 2 / s, y1: view.cy + ch / 2 / s };
    const eff = effectiveGrid(gi, pxmm);
    out.vis = vis; out.eff = eff;
    const placed = [];
    const addText = (t, keep) => {
      t.box = textBox(t.x, t.y, t.text, t.fs, t.anchor);
      out.texts.push(t);
      if (keep !== false) placed.push(t.box);
      return t;
    };
    out.unit = eff.mm ? unitOf(eff.mm) : "";
    if (eff.fallback) {
      const need = levelFor(gi, pxmm / z);
      out.note = eff.gi < 0 ? `ô lưới < ${GRID_MIN_PX} px – không vẽ lưới` :
        need < 0 ? `đang vẽ lưới ${fmtMm(eff.mm)}: màn hình quá hẹp, ở ${ZOOM_MAX}× ô ${fmtMm(GRID[gi].mm)} vẫn < ${GRID_MIN_PX} px` :
        `đang vẽ lưới ${fmtMm(eff.mm)} – phóng to thêm (≥ ${LEVELS[need]}×) để thấy lưới ${fmtMm(GRID[gi].mm)}`;
    }
    // ---- lưới + vạch + số viền (chỉ phần phòng đang thấy)
    const xr = [Math.max(room.x_min, mmX(fr, vis.y1)), Math.min(room.x_max, mmX(fr, vis.y0))];
    const yr = [Math.max(room.y_min, mmY(fr, vis.x1)), Math.min(room.y_max, mmY(fr, vis.x0))];
    if (eff.mm && xr[0] <= xr[1] && yr[0] <= yr[1]) {
      const cell = eff.mm, cellPx = cell * pxmm, major = cell >= 250 ? 4 : 10;
      const xk = ticks(xr[0], xr[1], cell), yk = ticks(yr[0], yr[1], cell);
      const ua = P(fr, 0, yr[1])[0], ub = P(fr, 0, yr[0])[0], va = P(fr, xr[1], 0)[1], vb = P(fr, xr[0], 0)[1];
      for (const k of xk) {
        const v = P(fr, k * cell, 0)[1];
        out.grid.push({ axis: "x", k, major: k % major === 0, x1: ua, y1: v, x2: ub, y2: v });
      }
      for (const k of yk) {
        const u = P(fr, 0, k * cell)[0];
        out.grid.push({ axis: "y", k, major: k % major === 0, x1: u, y1: va, x2: u, y2: vb });
      }
      const fs = px(TICK_PX);
      // Viền trái (số x) / viền dưới (số y): đặt ở mép phòng; mép phòng đã ra ngoài khung nhìn -> "dính" mép khung nhìn.
      const xl = xk.map((k) => fmtTick(k, cell)), yl = yk.map((k) => fmtTick(k, cell));
      const wx = Math.max(1, ...xl.map((t) => t.length)) * CHAR_W * fs;
      const wyPx = Math.max(1, ...yl.map((t) => t.length)) * CHAR_W * TICK_PX;
      const uEdge = Math.max(P(fr, 0, room.y_max)[0], vis.x0 + wx + px(12));
      const vEdge = Math.min(P(fr, room.x_min, 0)[1], vis.y1 - px(TICK_PX * 1.2 + 10));
      const nX = labelEvery(cellPx, TICK_PX * 1.3), nY = labelEvery(cellPx, wyPx + 8);
      out.bands.push({ x: uEdge - wx - px(10), y: va, w: wx + px(10), h: vb - va, axis: "x" });
      out.bands.push({ x: ua, y: vEdge, w: ub - ua, h: px(TICK_PX * 1.2 + 10), axis: "y" });
      xk.forEach((k, j) => {
        const v = P(fr, k * cell, 0)[1];
        out.ticks.push({ axis: "x", k, x1: uEdge - px(5), y1: v, x2: uEdge, y2: v });
        // vạch luôn vẽ; SỐ của vạch nằm trong dải số y (góc dưới-trái) thì không ghi để khỏi đè số y
        if (k % nX === 0 && v + 0.6 * fs < vEdge + px(6))
          addText({ x: uEdge - px(7), y: v + 0.35 * fs, text: xl[j], fs, anchor: "end", cls: "tick", axis: "x", k });
      });
      yk.forEach((k, j) => {
        const u = P(fr, 0, k * cell)[0];
        out.ticks.push({ axis: "y", k, x1: u, y1: vEdge, x2: u, y2: vEdge + px(5) });
        if (k % nY === 0) addText({ x: u, y: vEdge + px(7) + 0.85 * fs, text: yl[j], fs, anchor: "middle", cls: "tick", axis: "y", k });
      });
      out.labelEvery = { x: nX, y: nY };
      for (const b of out.bands) placed.push({ x0: b.x, y0: b.y, x1: b.x + b.w, y1: b.y + b.h });   // nhãn di động tránh cả dải số
    }
    // ---- trục ở gốc: 4 nhánh, mỗi nhánh dài 250 mm THẬT (ARM_MM, không theo bước lưới), +x LÊN, +y TRÁI.
    // Nhánh dài quá khung nhìn -> cắt ở mép vùng trống (trừ dải số viền, cột nút, chỗ chữ) và vẽ mũi ">" ở đầu
    // bị cắt; nhãn đặt ở đầu đoạn đang thấy nên luôn đọc được. Nhánh hoàn toàn ngoài khung -> không vẽ, không nhãn.
    const o = P(fr, 0, 0), armPx = ARM_MM * pxmm;
    const fsA = px(clamp(armPx * 0.4, 10, 16));
    const bx = out.bands.find((b) => b.axis === "x"), by = out.bands.find((b) => b.axis === "y");
    const lab = px(6) + 1.2 * fsA;                                    // chỗ cho nhãn "+x" ngoài đầu nhánh (+2 px dư)
    const R = { x0: Math.max(vis.x0, bx ? bx.x + bx.w : vis.x0) + px(ARM_INSET.left) + lab,
                x1: vis.x1 - px(ARM_INSET.right) - lab,
                y0: vis.y0 + px(ARM_INSET.top) + lab,
                y1: Math.min(vis.y1, by ? by.y : vis.y1) - px(ARM_INSET.bottom) - lab };
    out.armMm = ARM_MM; out.armClipped = false; out.armRect = R;
    for (const [lab2, x, y] of [["+x", ARM_MM, 0], ["−x", -ARM_MM, 0], ["+y", 0, ARM_MM], ["−y", 0, -ARM_MM]]) {
      const f = P(fr, x, y);
      const c = R.x0 < R.x1 && R.y0 < R.y1 ? clipSeg(o[0], o[1], f[0], f[1], R) : null;
      if (!c) continue;
      const at = (t) => [o[0] + (f[0] - o[0]) * t, o[1] + (f[1] - o[1]) * t];
      const a = at(c.t0), e = at(c.t1), clipped = c.t0 > 1e-9 || c.t1 < 1 - 1e-9;
      const arm = { label: lab2, x1: a[0], y1: a[1], x2: e[0], y2: e[1], fx2: f[0], fy2: f[1], mm: ARM_MM, clipped, head: [] };
      if (c.t1 < 1 - 1e-9) {                                          // mũi ">" chỉ hướng nhánh còn tiếp ngoài khung
        const L = Math.hypot(f[0] - o[0], f[1] - o[1]), ux = (f[0] - o[0]) / L, uy = (f[1] - o[1]) / L, h = px(7);
        for (const sgn of [1, -1]) arm.head.push({ x1: e[0] - ux * h - uy * h * 0.7 * sgn, y1: e[1] - uy * h + ux * h * 0.7 * sgn, x2: e[0], y2: e[1] });
      }
      out.armClipped = out.armClipped || clipped;
      out.arms.push(arm);
      const t = lab2 === "+x" ? { x: e[0], y: e[1] - px(4) - 0.25 * fsA, anchor: "middle" }
        : lab2 === "−x" ? { x: e[0], y: e[1] + px(4) + 0.85 * fsA, anchor: "middle" }
        : lab2 === "+y" ? { x: e[0] - px(4), y: e[1] + 0.3 * fsA, anchor: "end" }
        : { x: e[0] + px(4), y: e[1] + 0.3 * fsA, anchor: "start" };
      addText({ ...t, text: lab2, fs: fsA, cls: "arm" });
    }
    // ---- nhãn tag: ưu tiên lệch theo pháp tuyến vào phòng, vướng nhãn trục gốc -> dời quanh chỗ đó
    const seen = (q) => q[0] >= vis.x0 && q[0] <= vis.x1 && q[1] >= vis.y0 && q[1] <= vis.y1;
    const fsTag = px(clamp(15 * z, 12, 24));
    for (const t of scene.tags || []) {
      const c = P(fr, t.x_mm, t.y_mm), off = px(clamp(160 * pxmm, 20, 40));
      const nu = -t.normal_y, nv = -t.normal_x;                       // hướng pháp tuyến trên màn hình
      const q = [c[0] + nu * off, c[1] + nv * off], text = `ID${t.id}`;
      if (!seen(q)) continue;
      const first = { x: q[0], y: q[1] + 0.3 * fsTag, anchor: "middle" };
      first.box = textBox(first.x, first.y, text, fsTag, "middle");
      addText({ ...placeLabel([first].concat(ringCands(q[0], q[1], px(10), text, fsTag)), placed, vis), text, fs: fsTag, cls: "tag" });
    }
    if (scene.run && scene.run.y_min > room.y_min) {                 // nhãn biên y tạm: chọn chỗ trống dọc đường biên
      const text = `y=${scene.run.y_min} (tạm)`, fs = px(11), cands = [];
      for (const f of [0.5, 0.35, 0.65, 0.2, 0.8, 0.08, 0.92]) {
        const a = P(fr, room.x_min + f * (room.x_max - room.x_min), scene.run.y_min);
        for (const [dx, an] of [[4, "start"], [-4, "end"]]) {
          const c = { x: a[0] + px(dx), y: a[1] - px(3), anchor: an };
          c.box = textBox(c.x, c.y, text, fs, an);
          cands.push(c);
        }
      }
      addText({ ...placeLabel(cands, placed, vis), text, fs, cls: "dim" });
    }
    // ---- nhãn đặt tránh chồng: (0,0), xe, toạ độ thực
    const fsO = px(12);
    addText({ ...placeVariants(["(0,0)"], o[0], o[1], px(Math.min(armPx * 0.45, 20) + 6), fsO, placed, vis, true), fs: fsO, cls: "origin" });
    const fsCar = px(clamp(12 * z, 11, 16));
    if (scene.car) {
      const c = P(fr, scene.car.x, scene.car.y);
      out.dots.push({ x: c[0], y: c[1], r: px(4), cls: "car" });
      const r = px(clamp(150 * pxmm, 14, 90));
      if (seen(c)) addText({ ...placeVariants(scene.car.labels, c[0], c[1], r, fsCar, placed, vis), fs: fsCar, cls: "car" });
    }
    if (scene.cam) {
      const c = P(fr, scene.cam.x, scene.cam.y);
      out.dots.push({ x: c[0], y: c[1], r: px(3.5), cls: "cam" });
    }
    if (scene.truth) {
      const c = P(fr, scene.truth.x, scene.truth.y);
      out.dots.push({ x: c[0], y: c[1], r: px(4.5), cls: "truth" });
      if (seen(c)) addText({ ...placeVariants(scene.truth.labels, c[0], c[1], px(9), fsCar, placed, vis), fs: fsCar, cls: "truth" });
    }
    return out;
  }

  return { SCALE, PAD, LEVELS, ZOOM_MIN, ZOOM_MAX, HOME, GRID, GRID_MIN_PX, ARM_MM, ARM_INSET, KEEP_FRAC,
    P, frame, home, zoomOf, step, pan, panLimits, clampCenter, viewBox,
    pxPerUnit, nextGrid, effectiveGrid, levelFor, cycleGrid, clipSeg, ticks, unitOf, fmtTick, labelEvery, textBox, overlap,
    ringCands, placeLabel, placeVariants, layout };
})();
