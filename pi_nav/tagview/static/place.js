// "Đặt xe theo bảng tag": bảng kỳ vọng rìa bánh + ghi lượt đo bằng thước (Tag và mốc lộ trình). 2.0.0.
"use strict";
(function () {
  const $p = (id) => document.getElementById(id);
  const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const DO = ["Lx", "Ly", "Rx", "Ry"];
  let W = null, pt = null, veLai = null, lan = 0;

  // Bánh trái = tâm + W/2·(−sinθ, cosθ); phải = ngược lại; số đo = khoảng cách tới tường −x (wx) và −y (wy).
  function kyVong(x, y, thDeg, rong, wx, wy) {
    const t = thDeg * Math.PI / 180, ux = -Math.sin(t) * rong / 2, uy = Math.cos(t) * rong / 2;
    const r = (v) => Math.floor(v + 0.5 + 1e-6);
    return { Lx: r(x + ux - wx), Ly: r(y + uy - wy), Rx: r(x - ux - wx), Ry: r(y - uy - wy) };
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
  const rong = () => Number($p("pl-rong").value) || (W && W.rong) || 192;
  function say(text, bad) {
    const m = $p("pl-msg"); m.textContent = text; m.className = bad ? "err" : "";
    if (text && window.NhatKy) window.NhatKy.them(bad ? "canh" : "tin", `${ten()}: ${text}`);
  }

  function veKyVong() {
    if (!pt || !W) return;
    if (pt.tu_do) { $p("pl-kv").innerHTML = "<div class='dim'>Không có kỳ vọng: đo xong sẽ tính tâm và hướng thật.</div>"; return; }
    const k = kyVong(pt.x_mm, pt.y_mm, pt.yaw_deg, rong(), W.wall_x, W.wall_y);
    $p("pl-kv").innerHTML = "<table><tr>" + DO.map((n) => `<th>${n}</th>`).join("") + "</tr><tr>" +
      DO.map((n) => `<td>${k[n]}</td>`).join("") + `</tr></table><div>bánh trái phía ${phiaTrai(pt.yaw_deg)}</div>`;
  }

  // một dòng đã lưu -> các ô hiển thị (tên cột khác nhau giữa hai tệp CSV)
  function oDong(r) {
    const moc = r.moc !== undefined && r.moc !== "";
    const xt = moc ? r.x_thuoc_mm : r.x_that, yt = moc ? r.y_thuoc_mm : r.y_that;
    const th = moc ? r.huong_thuoc_deg : r.th_that;
    const sai = (v) => (v === undefined ? "" : v);
    const lech = Math.abs(Number(r.kc_banh_mm) - Number(r.rong_banh_mm)) > 10;
    return [[`${r.ngay.slice(5)} ${r.gio || ""}`], [r.luot || ""], [DO.map((n) => r[n]).join(", ")], [`${xt}, ${yt}`], [th],
      [sai(r.sai_vi_tri_mm)], [sai(r.sai_huong_deg)], [r.kc_banh_mm, lech],
      [r.x_web ? `${r.x_web}, ${r.y_web}, ${r.th_web}° ${r.nguon_pose} ${r.tag_dung ? "ID" + r.tag_dung : ""}` : r.nguon_pose || ""],
      [r.ghi_chu || ""]];
  }
  const COT = ["lúc", "lượt", "Lx, Ly, Rx, Ry", "tâm thật", "θ thật", "sai mm", "sai °", "2 bánh", "pose web", "ghi chú"];

  async function veSo() {
    const so = ++lan, ten = diem();
    let j;
    try { j = await (await fetch("/api/place/log?diem=" + encodeURIComponent(ten), { cache: "no-store" })).json(); } catch (e) { return; }
    if (so !== lan) return;                                        // đã chọn điểm khác trong lúc chờ
    const rows = j.rows || [];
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

  async function luu() {
    if (!pt) return;
    const body = { diem: diem(), rong: rong(), luot: $p("pl-luot").value, ghi_chu: $p("pl-ghi").value };
    for (const n of DO) {
      const v = String($p("pl-" + n).value).trim();
      if (v === "" || !isFinite(Number(v))) { say(`thiếu số ${n}`, true); return; }
      body[n] = Number(v);
    }
    if (pt.moc) { body.yaw = pt.yaw_deg; body.o_i = pt.i; body.o_j = pt.j; }
    if (pt.tu_do) body.huong = Number($p("pl-huong").value);
    $p("pl-luu").disabled = true;                                  // bấm đúp không ghi hai dòng
    const j = await gui("/api/place/save", body);
    $p("pl-luu").disabled = false;
    if (!j.ok) { say(j.error, true); return; }
    const k = j.kq;
    const canh = j.canh || (k.lech_banh ? [`hai bánh cách ${k.kc_banh_mm} mm, lệch hơn 10 mm so với ${body.rong}`] : []);
    say(`đã lưu: tâm (${k.x_that}, ${k.y_that}) θ ${k.th_that}°` +
      (k.sai_vi_tri_mm === undefined ? "" : ` · sai ${k.sai_vi_tri_mm} mm, ${k.sai_huong_deg}°`) +
      (canh.length ? " · CẢNH BÁO: " + canh.join("; ") : ""), canh.length > 0);
    for (const n of DO) $p("pl-" + n).value = "";
    $p("pl-ghi").value = "";
    veSo();
    veThongKe();
  }

  async function xoa() {
    if (!pt || !window.confirm(`Xoá lượt đo cuối của ${diem()}?`)) return;
    const j = await gui("/api/place/delete", { diem: diem(), confirm: true });
    say(j.ok ? "đã xoá dòng cuối" : j.error, !j.ok);
    veSo();
  }

  function nap(w) {
    W = w && w.wall_x !== undefined ? w : null;
    if (W) $p("pl-rong").value = W.rong;
  }

  function chon(p, ve) {
    pt = p; veLai = ve;
    $p("pl-box").hidden = !W;
    $p("pl-huong-hang").hidden = !(p.moc || p.tu_do);
    if (p.moc) $p("pl-huong").value = String(p.yaw_deg);
    $p("pl-csv").href = "/api/place/csv?loai=" + loai();
    for (const n of DO) $p("pl-" + n).value = "";
    say("");
    veKyVong();
    if (W) veSo();
  }

  function chonTuDo() {
    if (!W) { W = { rong: 192, wall_x: 0, wall_y: 0 }; }          // chưa nạp mốc: vẫn dùng được, rộng mặc định
    chon({ tu_do: true, yaw_deg: Number($p("pl-huong").value) || 0 }, null);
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
  $p("tk-box").addEventListener("toggle", () => { if ($p("tk-box").open) veThongKe(); });
  $p("tk-lai").addEventListener("click", veThongKe);

  $p("pl-rong").addEventListener("input", veKyVong);
  $p("pl-huong").addEventListener("change", () => {
    if (!pt || !pt.moc) return;                                    // Tự do: hướng chỉ gửi lúc Lưu
    pt.yaw_deg = Number($p("pl-huong").value);
    veKyVong();
    if (veLai) veLai();
  });
  $p("pl-luu").addEventListener("click", luu);
  $p("pl-xoa").addEventListener("click", xoa);

  window.PlaceBox = { nap, chon, chonTuDo, kyVong, phiaTrai, veBang, diem: () => (pt ? diem() : "") };
})();
