// Mục lớn "Đo và hiệu chuẩn": gập / mở 4 mục nhỏ (mỗi lúc một mục, nhớ khi tải lại trang), mẫu của 3 cách, kết quả chung (/api/ext/*).
// Ô nhập và nút của mục 3 ở place.js; mục 4 ở saiso.js, dotag.js.
"use strict";
(function () {
  const $h = (id) => document.getElementById(id);
  const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const CACH = [1, 2, 3], MUC = [1, 2, 3, 4], KHOA = "agvtag.hc";
  const TEN = { x_m: "x", y_m: "y", z_m: "z", roll_deg: "roll", pitch_deg: "pitch", yaw_deg: "yaw" };
  let T = null, K = null, lanKq = 0, bo = new Set(), chuKy = "", kyGoiY = "", dangLech = false;

  const vn = (v, le) => Number(v).toFixed(le).replace(/^-(0([.,]0+)?)$/, "$1").replace("-", "−").replace(".", ",");
  const met = (k) => k.endsWith("_m");
  const so = (k, v) => (met(k) ? vn(1000 * v, 1) + " mm" : vn(v, 2) + "°");
  const dau = (k, v) => (v > 0 ? "+" : "") + so(k, v);
  const luu = (k, v) => { try { localStorage.setItem(KHOA + k, v); } catch (e) { /* chế độ riêng tư */ } };
  const doc = (k) => { try { return localStorage.getItem(KHOA + k); } catch (e) { return null; } };

  async function goi(url, body) {
    try {
      const r = await fetch(url, body === undefined ? { cache: "no-store" }
        : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
      return await r.json();
    } catch (e) { return { ok: false, error: "không gọi được máy chủ" }; }
  }
  function bao(id, chu, xau) {
    const e = $h(id);
    e.textContent = chu; e.className = "hc-tb" + (xau ? " err" : "");
    if (chu && window.NhatKy) window.NhatKy.doi(id, xau ? "canh" : "tin", "Đo và hiệu chuẩn: " + chu);
  }

  // ------------------------------------------------------------------ gập / mở
  const dangXem = () => $h("hc-ext").open && !["xm", "ch"].includes($h("khung").dataset.khuMo);      // thẻ Hiệu chỉnh đang hiện
  const mucMo = () => MUC.find((c) => $h("hc-c" + c).open) || 0;
  function ganGap() {
    const nho = Number(doc(".mo"));
    $h("hc-ext").open = doc(".gap") !== "1";                  // mặc định mở
    if (MUC.includes(nho)) $h("hc-c" + nho).open = true;
    $h("hc-ext").addEventListener("toggle", () => { luu(".gap", $h("hc-ext").open ? "0" : "1"); if ($h("hc-ext").open) nap(); });
    for (const c of MUC) {
      $h("hc-c" + c).addEventListener("toggle", () => {
        if ($h("hc-c" + c).open) { for (const k of MUC) if (k !== c) $h("hc-c" + k).open = false; }
        luu(".mo", String(mucMo()));
        lech();
      });
    }
  }

  // ------------------------------------------------------------------ ô nhập
  function chonTag(c) {                                      // tag trong bảng: ID, cạnh, độ cao lấy từ bảng
    const v = $h("hc-tag" + c).value, t = v !== "roi" && T && T.tags.find((q) => String(q.id) === v);
    for (const [o, k] of [["id", "id"], ["size", "size"], ["z", "z"]]) {
      const e = $h("hc-" + o + c);
      if (!e) continue;
      e.disabled = Boolean(t);
      if (t) e.value = t[k];
    }
  }
  function thamSo(c) {
    if (c === 3) {
      return { cach: 3, rong: window.PlaceBox.rong(), ...window.PlaceBox.chonTuong(), ...window.PlaceBox.so() };
    }
    const d = { cach: c, roi: $h("hc-tag" + c).value === "roi", tag_id: $h("hc-id" + c).value, size: $h("hc-size" + c).value };
    if (c === 1) d.z = $h("hc-z1").value;
    else { d.kinh = $h("hc-kinh").value; d.truc = $h("hc-truc").value; }
    return d;
  }
  function ganO() {
    for (const c of [1, 2]) $h("hc-tag" + c).addEventListener("change", () => { chonTag(c); lech(); });
  }

  // ------------------------------------------------------------------ vẽ
  function veDanhSach(c) {
    const ds = T.mau.filter((m) => m.cach === c).reverse();
    $h("hc-ds" + c).innerHTML = ds.length ? "<ul>" + ds.map((m) =>
      `<li${m.khac.length ? ' class="cu"' : ""}><span>${esc(m.gio)} · ${m.tags.map((i) => "ID" + i).join(", ")} · ${esc(m.luot_do ? tenLuot(m.luot_do) : m.chu)}` +
      `${m.khac.length ? ` <b>không dùng: khác ${esc(m.khac.join(", "))}</b>` : ""}</span>` +
      `<button type="button" data-xoa="${esc(m.id)}" aria-label="Xoá mẫu ${esc(m.gio)}">Xoá</button></li>`).join("") + "</ul>"
      : "<span class='dim'>chưa có mẫu</span>";
  }
  // mẫu đi kèm lượt đo: chỉ ghi tên lượt, số đo xem ở bảng lượt đo
  function tenLuot(khoa) {
    const [d, gio] = khoa.split(" ");
    return `lượt đo ${gio} ở ${d === "TUDO" ? "Tự do" : d.startsWith("ID") ? "Tag " + d.slice(2) : "mốc " + d}`;
  }
  function veTrangThai() {
    const d = T.dang_dung;
    $h("hc-dang").textContent = `x ${vn(1000 * d.x_m, 0)} · y ${vn(1000 * d.y_m, 0)} · z ${vn(1000 * d.z_m, 0)} mm · ` +
      `roll ${vn(d.roll_deg, 1)}° · pitch ${vn(d.pitch_deg, 1)}° · yaw ${vn(d.yaw_deg, 1)}°`;
    for (const c of CACH) {
      const t = T.tien_do[c];
      $h("hc-td" + c).innerHTML = `${t.n}/${t.can} ${c === 3 ? "vị trí" : "mẫu"} · <span class="${t.tt === "đủ" ? "tag-ok" : t.n ? "viol" : ""}">${esc(t.tt)}</span>`;
      veDanhSach(c);
      const s = $h("hc-tag" + (c === 3 ? 1 : c)), cu = s.value;
      if (s.options && s.options.length !== T.tags.length + 1) {
        s.innerHTML = '<option value="roi">Tag rời</option>' + T.tags.map((q) => `<option value="${q.id}">ID${q.id} trong bảng</option>`).join("");
        s.value = cu;
      }
      if (c !== 3) $h("hc-mau" + c).disabled = Boolean(T.busy);
    }
    const g = JSON.stringify(T.goi_y || null);
    if (g !== kyGoiY) { kyGoiY = g; if (window.DiemDo) window.DiemDo.goiYDoi(); }
    const cu = T.mau.filter((m) => m.khac.length);
    const canh = [];
    if (T.can_khoi_dong) canh.push(`Số trong tệp khác số trang đang chạy: ${T.can_khoi_dong}`);
    if (cu.length) canh.push(`${cu.length} mẫu cũ không dùng chung được: khác ${[...new Set(cu.flatMap((m) => m.khac))].join(", ")}.`);
    $h("hc-canh").textContent = canh.join(" ");
    $h("hc-lai").disabled = Boolean(T.quay_lai);
    if (document.activeElement !== $h("hc-khung")) $h("hc-khung").value = T.khung;
  }
  function veKetQua() {
    const c = K.cheo;
    $h("hc-bang").innerHTML = "<tr><th>Ghi</th><th>Tham số</th><th>Đang dùng</th><th>Đề xuất</th><th>Thay đổi</th><th>±</th><th>Nguồn</th></tr>" +
      K.hang.map((h) => `<tr${h.de_xuat ? ' class="moi"' : ""}><td><input type="checkbox" data-ts="${h.ten}" aria-label="Ghi ${TEN[h.ten]}"${bo.has(h.ten) ? "" : " checked"}></td>` +
        `<td>${TEN[h.ten]}</td><td>${so(h.ten, h.cu)}</td><td>${h.de_xuat ? so(h.ten, h.moi) : "giữ"}</td><td>${h.de_xuat ? dau(h.ten, h.doi) : "–"}</td>` +
        `<td>${h.sai === null ? "–" : so(h.ten, h.sai)}</td><td>${esc(h.nguon || h.ghi_chu)}</td></tr>`).join("");
    const cap = (s) => `${vn(s.rms_mm, 1)} mm, ${vn(s.rms_deg, 2)}° (lớn nhất ${vn(s.max_mm, 0)} mm, ${vn(s.max_deg, 1)}°)`;
    $h("hc-so").innerHTML = [["Kiểm chéo, trước", c ? cap(c.truoc) : "–"], ["Kiểm chéo, sau", c ? cap(c.sau) : "–"],
      ["Chiếu lại", K.rms_px ? `${vn(K.rms_px[0], 2)} → ${vn(K.rms_px[1], 2)} px` : "–"],
      ["Số điều kiện", K.cond ? vn(K.cond, 0) : K.cond_vo_han ? "vô hạn" : "–"]].map(([a, b]) => `<div>${a}: <b>${b}</b></div>`).join("");
    $h("hc-nghi").textContent = [K.canh_thang || "", ...K.tag_nghi.map((t) => `Nghi toạ độ tag ID${t.id}: dọc tường ${vn(t.doc_mm, 0)}, ` +
      `vuông góc ${vn(t.vuong_mm, 0)}, cao ${vn(t.cao_mm, 0)} mm (${t.n > 1 ? t.n + " vị trí" : "mới thấy ở 1 vị trí, đo thêm để chắc"}). Đo lại tag, trang không tự sửa.`)].filter(Boolean).join(" ");
    $h("hc-ap").disabled = !K.mo;
    $h("hc-ly").textContent = K.mo ? "Đủ điều kiện áp dụng." : "Chưa áp dụng được: " + K.ly_do.join("; ") + ".";
  }

  // ------------------------------------------------------------------ hỏi máy chủ
  async function ketQua() {
    const lan = ++lanKq;
    $h("hc-ap").disabled = true;
    if (!K) $h("hc-ly").textContent = "Đang tính…";                     // đã có kết quả thì giữ câu cũ tới khi tính xong, không nhấp nháy
    const j = await goi("/api/ext/ket_qua" + (bo.size ? "?chon=" + Object.keys(TEN).filter((k) => !bo.has(k)).join(",") : ""));
    if (lan !== lanKq) return;
    if (!j.ok) { $h("hc-ly").textContent = "Không tính được: " + j.error; return; }
    K = j;
    veKetQua();
  }
  async function nap() {
    const j = await goi("/api/ext/trang_thai");
    if (!j.ok) { $h("hc-canh").textContent = j.error || ""; return; }
    T = j;
    veTrangThai();
    if (j.busy) {
      const chu = `lấy khung ${j.busy.n}/${j.busy.total}…`;
      if (j.busy.cach === 3) $h("pl-msg").textContent = "Đã lưu lượt đo. Đang " + chu; else $h("hc-tb" + j.busy.cach).textContent = "Đang " + chu;
      setTimeout(nap, 400);
      return;
    }
    const L = j.last;
    if (L && L.gio + L.id !== doc(".xem")) {
      luu(".xem", L.gio + L.id);
      if (L.cach === 3) window.PlaceBox.xongMau(L.error, L.canh);
      else bao("hc-tb" + L.cach, L.error ? "Không ghi: " + L.error + "." : `Đã ghi mẫu lúc ${L.gio}.` + (L.canh.length ? " Cảnh báo: " + L.canh.join("; ") + "." : ""),
        Boolean(L.error || L.canh.length));
    }
    const ky = JSON.stringify([j.mau, j.dang_dung, j.khung]);
    if (ky !== chuKy && dangXem()) { chuKy = ky; ketQua(); }
  }
  async function ghiMau(c) {
    const j = await goi("/api/ext/mau", thamSo(c));
    if (!j.ok) { bao("hc-tb" + c, "Không ghi: " + j.error + ".", true); return; }
    bao("hc-tb" + c, "", false);
    nap();
  }

  function chuLech(c, j) {
    if (!j.ok) return `<div class="viol">${esc(j.error)}</div><div data-bo="2">${c === 1 ? "dx –, dy – px · cách – m" : c === 2 ? "Camera tính –, lệch thước –" : "Thước: –"}</div>` +
      `<div data-bo="1">${c === 1 ? "roll –, pitch –" : c === 2 ? "Trục camera lệch mặt tag –" : "Lệch camera: –"}</div>`;
    if (c === 1) {
      const x = Math.abs(j.dx_px) <= 10 ? "✓ ngang" : `${j.dx_px > 0 ? "→ xoay phải" : "← xoay trái"} ${vn(Math.abs(j.xoay_deg), 1)}°`;
      const y = Math.abs(j.dy_px) <= 10 ? "✓ dọc" : `${j.dy_px > 0 ? "↑ nâng tag" : "↓ hạ tag"} ${Math.abs(j.nang_mm)} mm`;
      return `<div><b class="${j.giua ? "tag-ok" : "viol"}">${j.giua ? "GIỮA ẢNH" : x + " &nbsp; " + y}</b></div>` +
        `<div data-bo="2">dx ${vn(j.dx_px, 1)}, dy ${vn(j.dy_px, 1)} px · cách ${vn(j.dist_m, 2)} m</div><div data-bo="1">roll ${vn(j.roll_deg, 2)}°, pitch ${vn(j.pitch_deg, 2)}°</div>`;
    }
    if (c === 2) {
      return `<div data-bo="2">Camera tính <b>${vn(j.cam_mm, 0)} mm</b>` + (j.lech_pt === undefined ? "" : `, lệch thước <b class="${Math.abs(j.lech_pt) > 1 ? "viol" : "tag-ok"}">${vn(j.lech_pt, 1)} %</b>`) +
        `</div><div data-bo="1">Trục camera lệch mặt tag ${vn(j.goc_deg, 1)}°` + (j.x_m === undefined ? "" : ` · x = ${vn(1000 * j.x_m, 0)} mm`) + `</div><div class="${j.canh.length ? "viol" : "tag-ok"}">${esc(j.canh.join("; ")) || "Không có cảnh báo."}</div>`;
    }
    const co = j.x !== undefined, so = j.lech_mm !== undefined, khac = j.khac_huong || window.PlaceBox.khacHuong(j.cam);
    const [chu, lop] = j.doi ? [`Số này khớp khi đo tới ${esc(j.doi.ngan)}. Bạn đo tới tường đó?`, "viol"]
      : window.PlaceBox.haiTuong() ? ["Hai bánh chạm hai tường khác nhau. Dời xe hoặc đo tới tường khác.", "viol"]
      : !j.live ? ["Live đang tắt. Bật Live để lưu mẫu.", "viol"]
        : khac ? ["Hướng mũi khác camera. Kiểm tra lại trước khi lưu.", "viol"]
          : j.qua ? ["Lệch camera quá ngưỡng, kiểm lại số đo.", "viol"]
            : !co ? ["Nhập đủ 4 số để so với camera.", "dim"] : !so ? ["Camera chưa ra vị trí xe, chưa so được.", "viol"] : ["Khớp camera.", "tag-ok"];
    return `<div data-bo="1">Thước: ${co ? `(${vn(j.x, 0)}, ${vn(j.y, 0)}) mm, ${vn(j.th, 1)}° · 2 bánh cách <span class="${j.lech_banh ? "err" : ""}">${j.kc} mm</span>` : "–"}</div>` +
      `<div data-bo="2">Lệch camera: ${so ? `<b class="${j.qua ? "viol" : "tag-ok"}">${j.lech_mm} mm, ${vn(j.lech_deg, 1)}°</b>` : "–"}</div>` +
      `<div><span class="${lop}">${chu}</span>${j.doi ? ' <button type="button" id="pl-doi">Đổi tường</button>' : ""}</div>`;
  }
  const ghiHtml = (e, s) => { if (e._html !== s) { e._html = s; e.innerHTML = s; vua(e); } };        // không dựng lại nút khi chữ không đổi
  // khối cao cố định: câu dài hơn chỗ thì ẩn lần lượt dòng data-bo="1", rồi "2"
  function vua(e) {
    if (!e.querySelector) return;
    for (const n of ["1", "2"]) { const d = e.querySelector(`[data-bo="${n}"]`); if (d && e.scrollHeight > e.clientHeight + 1) d.hidden = true; }
  }
  // cách đang đo: mục 3, hoặc mục 4 khi khối ô thước đang nằm ở đó (đã chọn Tag / mốc)
  const cachMo = () => { const c = mucMo(); return c === 4 && window.PlaceBox.o4() ? 3 : c; };
  let doi = null;
  async function lech() {
    const c = cachMo();
    if (!CACH.includes(c) || !dangXem() || document.hidden || dangLech) return;
    dangLech = true;
    const hoi = () => { const d = thamSo(c); return "/api/ext/lech?" + Object.keys(d).map((k) => k + "=" + encodeURIComponent(d[k])).join("&"); };
    const u = hoi(), j = await goi(u);
    dangLech = false;
    if (cachMo() !== c) return;
    if (u !== hoi()) { lech(); return; }                              // số / tường vừa đổi trong lúc chờ: hỏi lại, không hiện kết quả cũ
    if (c === 3) {
      window.PlaceBox.camThay(j.ok && j.live ? j.tags : null);
      window.PlaceBox.camXe(j.ok ? j.cam : null);
      window.PlaceBox.xepTuong(j.ok ? j.cham : null);
      doi = j.doi || null;
    }
    ghiHtml($h("hc-lech" + c), chuLech(c, j));
  }

  // ------------------------------------------------------------------ áp dụng / quay lại
  async function apDung() {
    const doi = K && K.mo ? K.hang.filter((h) => h.de_xuat) : [];
    if (!doi.length || !window.confirm("Ghi vào apriltag.yaml:\n" + doi.map((h) => `${TEN[h.ten]}: ${so(h.ten, h.cu)} → ${so(h.ten, h.moi)}`).join("\n") +
      "\nBản cũ được sao lưu kèm giờ.")) return;
    xong(await goi("/api/ext/ap_dung", { confirm: true, chon: Object.keys(TEN).filter((k) => !bo.has(k)),
      gia_tri: Object.fromEntries(doi.map((h) => [h.ten, h.moi])) }), "Đã ghi");
  }
  async function quayLai() {
    if (!window.confirm("Trả apriltag.yaml về đúng bản trước lần áp dụng gần nhất?")) return;
    xong(await goi("/api/ext/quay_lai", { confirm: true }), "Đã quay lại bộ cũ");
  }
  function xong(j, ten) {
    bao("hc-ap-tb", j.ok ? `${ten} (sao lưu ${j.sao_luu}). Cần khởi động lại ${j.khoi_dong_lai}: ${j.lenh}` : `Không ghi: ${j.error}.`, !j.ok);
    nap();
  }

  ganGap();
  ganO();
  for (const c of CACH) {
    if (c !== 3) $h("hc-mau" + c).addEventListener("click", () => ghiMau(c));
    $h("hc-ds" + c).addEventListener("click", async (e) => {
      const id = e.target.dataset && e.target.dataset.xoa;
      if (!id || !window.confirm("Xoá mẫu này?")) return;
      const j = await goi("/api/ext/xoa", { id });
      if (!j.ok) bao(c === 3 ? "pl-msg" : "hc-tb" + c, j.error, true);
      if (c === 3) window.PlaceBox.xemLai();
      nap();
    });
  }
  $h("hc-bang").addEventListener("change", (e) => {
    const k = e.target.dataset && e.target.dataset.ts;
    if (!k) return;
    if (e.target.checked) bo.delete(k); else bo.add(k);
    ketQua();
  });
  $h("hc-khung").addEventListener("change", async () => { await goi("/api/ext/khung", { khung: $h("hc-khung").value }); nap(); });
  $h("hc-ap").addEventListener("click", apDung);
  $h("hc-lai").addEventListener("click", quayLai);
  $h("hc-lech3").addEventListener("click", (e) => { if (e.target.id === "pl-doi" && doi) window.PlaceBox.doiTuong(doi); });
  setInterval(lech, 700);
  if (document.addEventListener) document.addEventListener("khu", () => { if (dangXem()) nap(); });
  nap();

  window.HieuChuan = { nap, lech, vua, chuLech, mucMo, dangXem, goiY: () => (T && T.goi_y) || null, daHet: () => Boolean(T && !T.goi_y) };
})();
