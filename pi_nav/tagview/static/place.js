// Khối "Đo xe bằng thước": chọn tường, kỳ vọng rìa bánh, lưu / xoá lượt đo (kèm mẫu hiệu chuẩn nếu tích), tag thấy được.
// Vị trí đang chọn do calib.js đưa vào: Tự do (tu_do, mục 3) hoặc Tag, mốc (moc) ở mục 4. Chỉ có MỘT khối ô nhập: `chon` dời nó sang mục cần.
"use strict";
(function () {
  const $p = (id) => document.getElementById(id);
  const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const DO = ["Lx", "Ly", "Rx", "Ry"];
  let W = null, pt = null, veLai = null, lan = 0, lanThay = 0, dangLuu = false, duKien = null, dangThay = null, cuoi = null, suaHuong = false, suaTuong = false, thuTu = "", cham = null;

  // Bánh trái = tâm + W/2·(−sinθ, cosθ); phải = ngược lại; số đo = khoảng cách tới tường wx, wy; phía 1 = tường −x / −y, −1 = +x / +y.
  function kyVong(x, y, thDeg, rong, wx, wy, px = 1, py = 1) {
    const t = thDeg * Math.PI / 180, ux = -Math.sin(t) * rong / 2, uy = Math.cos(t) * rong / 2;
    const r = (v) => Math.floor(v + 0.5 + 1e-6);
    return { Lx: r(px * (x + ux - wx)), Ly: r(py * (y + uy - wy)), Rx: r(px * (x - ux - wx)), Ry: r(py * (y - uy - wy)) };
  }
  function phiaTrai(thDeg) {                                       // phía của bánh TRÁI so với tâm xe
    const t = thDeg * Math.PI / 180, x = -Math.sin(t), y = Math.cos(t);
    if (Math.abs(x) > Math.abs(y)) return x > 0 ? "+x" : "−x";
    return y > 0 ? "+y" : "−y";
  }

  const TUDO = "TUDO";
  const diem = () => (pt.tu_do ? TUDO : pt.moc ? pt.moc : `ID${pt.tag_id}`);
  const ten = () => (pt.tu_do ? "Tự do" : pt.moc ? "Mốc " + pt.moc : "Tag " + pt.tag_id);
  const loai = () => (pt.tu_do ? "tudo" : pt.moc ? "moc" : "tag");
  const coCho = () => pt.x_mm !== undefined;                       // có chỗ đặt xe định trước
  // tường mà thước chạm tới (truc = "x": Lx, Rx; "y": Ly, Ry), mặc định tường phía âm xa nhất
  const khoaT = (t) => t.v + "|" + t.phia;
  function tuong(truc) {
    const ds = (W && W.tuong && W.tuong[truc]) || [], v = $p("pl-tuong-" + truc).value;
    return ds.find((t) => khoaT(t) === v) || ds[0] || { v: W ? W["wall_" + truc] : 0, phia: 1, ngan: `tường −${truc}`, ids: [] };
  }
  const chonTuong = () => { const x = tuong("x"), y = tuong("y"); return { tuong_x: x.v, phia_x: x.phia, tuong_y: y.v, phia_y: y.phia }; };
  function veNhan() {                                              // nhãn ô nhập theo tường đang chọn
    for (const n of DO) $p("pl-n" + n).textContent = `${n}: bánh ${n[0] === "L" ? "trái" : "phải"} → ${tuong(n[1]).ngan}`;
  }
  // tường mà thước từ hai bánh chạm tới đầu tiên (máy chủ tính theo tư thế camera) lên đầu danh sách; tường bị che vẫn chọn được.
  // Chưa chọn tay và chưa gõ số nào thì chọn luôn tường đầu danh sách.
  function xepTuong(c) {
    cham = c || null;
    const moi = JSON.stringify(cham);
    if (!cham || !W || !W.tuong || moi === thuTu || ["pl-tuong-x", "pl-tuong-y"].includes((document.activeElement || {}).id)) return;
    thuTu = moi;
    const tuChon = !suaTuong && DO.every((n) => String($p("pl-" + n).value).trim() === "");
    for (const t of ["x", "y"]) {
      const o = $p("pl-tuong-" + t), cu = khoaT(tuong(t));
      const dau = cham[t].flatMap((q) => [q.trai, q.phai].filter((v) => v !== null).map((v) => v + "|" + q.phia));
      const hang = (q) => { const k = dau.indexOf(khoaT(q)); return k < 0 ? dau.length : k; };
      const ds = W.tuong[t].slice().sort((a, b) => hang(a) - hang(b));
      o.innerHTML = luaChon(ds);
      o.value = tuChon && dau.length ? khoaT(ds[0]) : cu;
    }
    tuongDoi();
  }
  const luaChon = (ds) => ds.map((q) => `<option value="${khoaT(q)}">${esc(q.ten)}</option>`).join("");
  // hai bánh chạm hai tường khác nhau ở phía của tường đang chọn
  const haiTuong = () => Boolean(cham) && ["x", "y"].some((t) => { const q = cham[t].find((k) => k.phia === tuong(t).phia);
    return Boolean(q) && q.trai !== null && q.phai !== null && q.trai !== q.phai; });
  function doiTuong(d) {                                           // nút "Đổi tường"
    $p("pl-tuong-x").value = d.tuong_x + "|" + d.phia_x;
    $p("pl-tuong-y").value = d.tuong_y + "|" + d.phia_y;
    suaTuong = true;
    tuongDoi();
  }
  function tuongDoi() { veNhan(); veKyVong(); hoiLech(); }
  const hoiLech = () => { if (window.HieuChuan && window.HieuChuan.lech) window.HieuChuan.lech(); };
  // tường mà mũi xe hướng về khi đứng ở gợi ý `g` -> "tường ID7"
  function tuongMui(g) {
    const q = lamTron(g.yaw_deg), ds = ((W && W.tuong && W.tuong[q % 180 ? "y" : "x"]) || []).filter((t) => t.phia === (q === 0 || q === 90 ? -1 : 1));
    const t = ds.find((w) => w.ids.some((i) => (g.tags || []).includes(i))) || ds.find((w) => w.ids.length) || ds[0];
    if (!t) return "";
    const id = t.ids.find((i) => (g.tags || []).includes(i));
    return id === undefined ? t.ngan : "tường ID" + id;
  }
  const lamTron = (d) => { const v = ((Math.round(d / 90) * 90) % 360 + 360) % 360; return v === 270 ? -90 : v; };       // 0 / 90 / 180 / −90
  // hieuchuan.js báo tâm xe theo camera (null = không có): Tự do thì hướng mũi tự điền, trừ khi vừa sửa tay mà chưa lưu
  function camXe(cam) { if (pt && pt.tu_do && cam && !suaHuong) $p("pl-huong").value = String(lamTron(cam.th)); }
  const khacHuong = (cam) => Boolean(pt && pt.tu_do && cam) && lamTron(cam.th) !== Number($p("pl-huong").value);
  const rong = () => Number($p("pl-rong").value) || (W && W.rong) || 192;
  function say(text, bad) {
    const m = $p("pl-msg"); m.textContent = text; m.className = bad ? "err" : "";
    if (text && window.NhatKy) window.NhatKy.them(bad ? "canh" : "tin", `${ten()}: ${text}`);
  }

  function veKyVong() {
    if (!pt || !W) return;
    $p("pl-ky").hidden = !coCho();                                 // Tự do: không có số kỳ vọng
    if (!coCho()) return;
    const x = tuong("x"), y = tuong("y"), k = kyVong(pt.x_mm, pt.y_mm, pt.yaw_deg, rong(), x.v, y.v, x.phia, y.phia);
    $p("pl-kv").innerHTML = "<table><tr>" + DO.map((n) => `<th>${n}</th>`).join("") + "</tr><tr>" +
      DO.map((n) => `<td>${k[n]}</td>`).join("") + `</tr></table><div>${DO.some((n) => k[n] < 0) ? "<span class='viol'>Chỗ này nằm sau tường đã chọn: đổi tường.</span>"
        : `bánh trái phía ${phiaTrai(pt.yaw_deg)}`}</div>`;
  }

  // "Thấy: …" = dự đoán ở vị trí đang chọn; "đang thấy: …" = camera lúc này (hieuchuan.js báo khi Live bật)
  function veThay() {
    const ds = (t) => (t.length ? t.map((i) => "ID" + i).join(", ") : "không tag nào");
    const phan = [];
    if (duKien) phan.push("Thấy: " + ds(duKien));
    if (dangThay) phan.push((phan.length ? "đang thấy: " : "Đang thấy: ") + ds(dangThay));
    $p("do-thay").textContent = phan.join(" · ") || "Thấy: bật Live để biết";
  }
  async function hoiThay() {
    const so = ++lanThay;
    duKien = null;
    veThay();
    if (!coCho()) return;
    try {
      const j = await (await fetch("/api/do/thay" + `?x=${pt.x_mm}&y=${pt.y_mm}&yaw=${pt.yaw_deg}`, { cache: "no-store" })).json();
      if (so === lanThay && j.tags) { duKien = j.tags; veThay(); }
    } catch (e) { /* mất mạng: để trống */ }
  }
  function camThay(tags) { dangThay = tags; veThay(); }

  // một dòng đã lưu -> các ô hiển thị (tên cột khác nhau giữa hai tệp CSV)
  function oDong(r) {
    const moc = r.moc !== undefined && r.moc !== "";
    const xt = moc ? r.x_thuoc_mm : r.x_that, yt = moc ? r.y_thuoc_mm : r.y_that;
    const th = String((moc ? r.huong_thuoc_deg : r.th_that) ?? "").replace(/^-(0(\.0+)?)$/, "$1");
    const sai = (v) => (v === undefined ? "" : v);
    const lech = Math.abs(Number(r.kc_banh_mm) - Number(r.rong_banh_mm)) > 10;
    return [[`${r.ngay.slice(5)} ${r.gio || ""}`], [r.co_mau ? "có" : ""], [r.luot || ""], [DO.map((n) => r[n]).join(", ")], [`${xt}, ${yt}`], [th],
      [sai(r.sai_vi_tri_mm)], [sai(r.sai_huong_deg)], [r.kc_banh_mm, lech],
      [r.x_web ? `${r.x_web}, ${r.y_web}, ${r.th_web}° ${r.nguon_pose} ${r.tag_dung ? "ID" + r.tag_dung : ""}` : r.nguon_pose || ""],
      [r.ghi_chu || ""]];
  }
  const COT = ["lúc", "mẫu", "lượt", "Lx, Ly, Rx, Ry", "tâm thật", "θ thật", "sai mm", "sai °", "2 bánh", "pose web", "ghi chú"];

  async function veSo() {
    const so = ++lan, ten = diem();
    let j;
    try { j = await (await fetch("/api/do/log?diem=" + encodeURIComponent(ten), { cache: "no-store" })).json(); } catch (e) { return; }
    if (so !== lan) return;                                        // đã chọn điểm khác trong lúc chờ
    const rows = (j.rows || []).slice().reverse();                 // mới nhất ở trên = dòng "Xoá lượt cuối" sẽ xoá
    cuoi = rows[0] || null;
    $p("pl-log").innerHTML = rows.length ? "<table><tr>" + COT.map((c) => `<th>${c}</th>`).join("") + "</tr>" +
      rows.map((r) => "<tr>" + oDong(r).map(([v, xau]) => `<td${xau ? ' class="xau"' : ""}>${esc(v)}</td>`).join("") + "</tr>").join("") +
      "</table>" : "<span class='dim'>chưa có lượt nào</span>";
    $p("pl-xoa").disabled = !rows.length;
  }

  async function gui(url, body) {
    try {
      return await (await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) })).json();
    } catch (e) { return { ok: false, error: String(e) }; }
  }

  function xoaO() { for (const n of DO) $p("pl-" + n).value = ""; }

  async function luu(xacNhan) {
    if (!pt || dangLuu) return;                                    // bấm đúp không ghi hai lượt (máy chủ cũng chặn)
    const body = { diem: diem(), rong: rong(), luot: $p("pl-luot").value, ghi_chu: $p("pl-ghi").value, hieu_chuan: Boolean($p("pl-hc").checked) };
    for (const n of DO) {
      const v = String($p("pl-" + n).value).trim();
      if (v === "" || !isFinite(Number(v))) { say(`Chưa lưu: thiếu số ${n}.`, true); return; }
      body[n] = Number(v);
    }
    if (pt.moc) { body.yaw = pt.yaw_deg; body.o_i = pt.i; body.o_j = pt.j; }
    if (W && W.tuong) Object.assign(body, chonTuong());
    if (pt.tu_do) body.huong = Number($p("pl-huong").value);
    if (xacNhan === true) body.xac_nhan = true;
    dangLuu = true;
    $p("pl-luu").disabled = true;
    const j = await gui("/api/do/luu", body);
    dangLuu = false;
    $p("pl-luu").disabled = false;
    if (j.can_xac_nhan) {                                          // máy chủ thấy số lệch camera quá ngưỡng: chưa ghi gì
      if (window.confirm((j.khac_huong ? "Hướng mũi khác camera. Kiểm tra lại trước khi lưu.\n" : "") + `Lệch camera ${j.lech_mm} mm. Vẫn lưu?`)) await luu(true);
      return;
    }
    if (!j.ok) { say(`Chưa lưu: ${j.error}.`, true); return; }
    suaHuong = false;
    const k = j.kq || {};
    const canh = j.canh || (k.lech_banh ? [`hai bánh cách ${k.kc_banh_mm} mm, bề rộng ${body.rong} mm`] : []);
    say((j.trung ? "Lượt này đã lưu rồi, không ghi thêm." : "Đã lưu lượt đo.") + (j.ly_do ? ` Chưa dùng để hiệu chuẩn: ${j.ly_do}.` : "") +
      (canh.length ? ` Cảnh báo: ${canh.join("; ")}.` : ""), Boolean(canh.length || j.ly_do));
    if (j.mau === "dang_lay") { if (window.HieuChuan) window.HieuChuan.nap(); }
    else if (!j.ly_do) xongLuot();                                 // chưa lấy được mẫu: giữ số để bấm lại, không sinh lượt thứ hai
    veSo();
    if (window.SaiSo) window.SaiSo.xem();
  }
  function xongLuot() { xoaO(); $p("pl-ghi").value = ""; }
  // hieuchuan.js gọi khi lấy xong 30 khung của mẫu đi kèm
  function xongMau(loi, canh) {
    say("Đã lưu lượt đo" + (loi ? `. Chưa dùng để hiệu chuẩn: ${loi}.` : " và mẫu hiệu chuẩn.") + (canh.length ? ` Cảnh báo: ${canh.join("; ")}.` : ""),
      Boolean(loi || canh.length));
    if (!loi) xongLuot();
    if (pt) veSo();
  }

  async function xoa() {
    if (!pt || !cuoi || !window.confirm(`Xoá lượt đo ${cuoi.gio} (${ten()})${cuoi.co_mau ? " và mẫu hiệu chuẩn đi kèm" : ""}?`)) return;
    const j = await gui("/api/do/xoa", { diem: diem(), gio: cuoi.gio, confirm: true });
    say(j.ok ? (j.so_mau ? "Đã xoá lượt đo và mẫu hiệu chuẩn đi kèm." : "Đã xoá lượt đo.") : `Không xoá: ${j.error}.`, !j.ok);
    veSo();
    if (window.HieuChuan) window.HieuChuan.nap();
    if (window.SaiSo) window.SaiSo.xem();
  }

  function nap(w) {
    W = w && w.wall_x !== undefined ? w : null;
    if (!W) return;
    $p("pl-rong").value = W.rong;
    for (const t of W.tuong ? ["x", "y"] : []) $p("pl-tuong-" + t).innerHTML = luaChon(W.tuong[t]);
    veNhan();
  }

  function chon(p, ve) {
    pt = p; veLai = ve;
    if (!W) W = { rong: 192, wall_x: 0, wall_y: 0 };               // chưa nạp mốc: vẫn lưu được, máy chủ tự lấy tường
    const cho = $p(p.tu_do ? "pl-cho3" : "pl-cho4");
    if ($p("pl-khoi").parentNode !== cho) cho.appendChild($p("pl-khoi"));
    $p("pl-huong-hang").hidden = !(p.moc || p.tu_do);
    if (p.moc) $p("pl-huong").value = String(p.yaw_deg);
    $p("pl-csv").href = "/api/place/csv?loai=" + loai();
    $p("pl-hc").checked = Boolean(p.tu_do);
    suaHuong = false;
    xoaO();
    say("");
    veSo();
    veNhan();
    veKyVong();
    hoiThay();
  }

  const O = (v) => (v === "" || v === undefined ? "–" : v);
  const MM = (v) => (O(v) === "–" ? "–" : Math.round(v));          // bảng hẹp: mm làm tròn, CSV giữ số lẻ
  const NGUON = { odometry: "odo", camera: "cam" };
  function veBang(tk) {
    const dong = (tk.dong || []).map((d) => {
      const nhom = d.nhom === "tất cả" ? "tất cả" : d.nhom === "tag" ? (d.gia_tri === "không rõ tag" ? d.gia_tri : "tag " + d.gia_tri) : d.gia_tri;
      return `<tr><td>${esc(nhom)} · ${NGUON[d.nguon]}</td><td>${d.vt_n || d.huong_n}</td>` +
        `<td>${MM(d.vt_tb)}/${MM(d.vt_rms)}/${MM(d.vt_max)}</td><td>${O(d.huong_tb)}/${O(d.huong_rms)}/${O(d.huong_max)}</td></tr>`;
    });
    $p("tk-bang").innerHTML = dong.length
      ? "<tr><th>nhóm</th><th>n</th><th title='trung bình / RMS / lớn nhất'>mm</th><th title='trung bình / RMS / lớn nhất'>độ</th></tr>" + dong.join("")
      : "<tr><td>chưa có số đo</td></tr>";
  }
  async function veThongKe() {
    try { veBang(await (await fetch("/api/do_thuc/thong_ke", { cache: "no-store" })).json()); } catch (e) { /* mất mạng: giữ bảng cũ */ }
  }
  for (const i of ["tk-box", "hc-c4"]) $p(i).addEventListener("toggle", () => { if ($p("tk-box").open && $p("hc-c4").open) veThongKe(); });
  $p("tk-lai").addEventListener("click", veThongKe);

  $p("pl-rong").addEventListener("input", veKyVong);
  for (const t of ["x", "y"]) $p("pl-tuong-" + t).addEventListener("change", () => { suaTuong = true; tuongDoi(); });
  for (const n of DO) $p("pl-" + n).addEventListener("input", hoiLech);
  $p("pl-huong").addEventListener("change", () => {
    if (pt && pt.tu_do) { suaHuong = true; hoiLech(); }
    if (!pt || !pt.moc) return;                                    // Tự do: hướng chỉ gửi lúc Lưu
    pt.yaw_deg = Number($p("pl-huong").value);
    veKyVong();
    hoiThay();
    if (veLai) veLai();
  });
  $p("pl-luu").addEventListener("click", () => luu());
  $p("pl-xoa").addEventListener("click", xoa);

  window.PlaceBox = { nap, chon, kyVong, phiaTrai, veBang, veKyVong, xongMau, camThay, xemLai: () => { if (pt) veSo(); }, rong, chonTuong, doiTuong, xepTuong, haiTuong, tuongMui, lamTron, camXe, khacHuong,
    o4: () => Boolean(pt && !pt.tu_do),
    so: () => Object.fromEntries(DO.map((n) => [n, String($p("pl-" + n).value).trim()])), diem: () => (pt ? diem() : "") };
})();
