// Lưới căn khung hình + dấu tâm – MỘT bản cho Camera Live (8081) và Agvtag (8083).
// Lớp phủ vị trí theo % nên tự co theo ảnh. Lựa chọn nhớ trong localStorage. Không gửi gì lên máy chủ.
(function (g) {
  "use strict";
  const SAN = [0, 2, 3, 4], MIN = 5, MAX = 20;

  // "0" | "3" | "3x3" (bản cũ) → số ô mỗi chiều; sai / không vuông → 0 (tắt)
  function doc(s) {
    const m = /^\s*(\d+)\s*(?:x\s*(\d+)\s*)?$/.exec(s == null ? "" : String(s));
    if (!m || (m[2] && m[2] !== m[1])) return 0;
    const n = Number(m[1]);
    return SAN.includes(n) || (n >= MIN && n <= MAX) ? n : 0;
  }
  // số gõ trong ô → N hợp lệ, hoặc null (đang gõ dở / ngoài khoảng)
  function nhap(s) {
    const n = Number(String(s).trim() || NaN);
    return Number.isInteger(n) && n >= MIN && n <= MAX ? n : null;
  }
  const kep = s => {
    const n = Math.round(Number(String(s).trim() || NaN));
    return isFinite(n) ? Math.min(MAX, Math.max(MIN, n)) : null;
  };
  // Vị trí (%) các đường của một chiều: bước 100/n %, đi qua gốc g (%), chỉ lấy đường nằm TRONG ảnh (0 < vị trí < 100;
  // ô ở mép bị cụt). g = null → chia đều từ góc ảnh như bản cũ (k·100/n, k = 1…n−1).
  function vach(n, g) {
    const b = 100 / n, out = [];
    if (g == null || !isFinite(g)) { for (let k = 1; k < n; k++) out.push(k * b); return out; }
    for (let k = Math.ceil(-g / b); g + k * b <= 100 + 1e-9; k++) {
      const v = g + k * b;
      if (v > 1e-6 && v < 100 - 1e-6) out.push(v);
    }
    return out;
  }
  // gx, gy (%) tuỳ chọn: lưới đi qua gốc (gx, gy); bỏ trống → như trước.
  function duong(n, gx, gy) {
    if (!n) return "";
    return vach(n, gx).map(v => `<i class="v" style="left:${v}%"></i>`).join("")
      + vach(n, gy).map(v => `<i class="h" style="top:${v}%"></i>`).join("");
  }

  // phu: thẻ phủ đúng lên ảnh · thanh: chỗ đặt nút · khoa: khoá localStorage
  function gan(phu, thanh, khoa) {
    const nho = k => { try { return localStorage.getItem(k); } catch (e) { return null; } };
    const ghi = (k, v) => { try { localStorage.setItem(k, v); } catch (e) { } };
    phu.classList.add("luoi-phu");
    thanh.classList.add("luoi-thanh");
    thanh.innerHTML = `<span>Lưới:</span>`
      + SAN.map(n => `<button type="button" data-n="${n}">${n ? n + "×" + n : "Tắt"}</button>`).join("")
      + `<label title="Lưới N×N, N từ ${MIN} đến ${MAX}">N×N <input type="number" min="${MIN}" max="${MAX}" step="1" autocomplete="off"></label>`
      + `<label title="Điểm chính: đường lưới đi qua tâm dấu tâm (điểm chính của hiệu chuẩn). Tâm ảnh: chia đều từ góc ảnh. Ở ảnh gốc (thẻ Xem) hai kiểu như nhau.">Lưới theo <select class="theo"><option value="chinh">điểm chính</option><option value="anh">tâm ảnh</option></select></label>`
      + `<label title="Dấu nhỏ ở tâm ảnh, hiện khi lưới bật"><input type="checkbox"> Dấu tâm</label>`;
    const o = thanh.querySelector("input[type=number]"), c = thanh.querySelector("input[type=checkbox]");
    const sel = thanh.querySelector("select.theo");
    const nut = [...thanh.querySelectorAll("button")];
    let n = doc(nho(khoa)), tam = { x: 50, y: 50, w: 0, h: 0 };
    c.checked = nho(khoa + "_tam") !== "0";
    sel.value = nho(khoa + "_theo") === "anh" ? "anh" : "chinh";      // mặc định: theo điểm chính

    function ve() {
      // lưới theo điểm chính: đi qua tâm dấu tâm. Tâm đúng giữa ảnh (thẻ Xem) → giữ cách chia cũ.
      const lech = Math.abs(tam.x - 50) > 1e-3 || Math.abs(tam.y - 50) > 1e-3;
      let h = sel.value === "chinh" && lech ? duong(n, tam.x, tam.y) : duong(n);
      if (n && c.checked) {
        const co = tam.w ? ` style="left:${tam.x}%;top:${tam.y}%;width:${tam.w}%;height:${tam.h}%"`
          : ` style="left:${tam.x}%;top:${tam.y}%"`;
        h += `<b class="tam"${co}></b>`;
      }
      phu.innerHTML = h;
      for (const b of nut) b.setAttribute("aria-pressed", String(Number(b.dataset.n) === n));
      o.classList.toggle("chon", n >= MIN);
    }
    function chon(m) { n = m; ghi(khoa, String(n)); ve(); }

    for (const b of nut) b.addEventListener("click", () => { o.value = ""; chon(Number(b.dataset.n)); });
    o.addEventListener("input", () => { const m = nhap(o.value); if (m !== null) chon(m); });
    o.addEventListener("change", () => { const m = kep(o.value); if (m !== null) { o.value = m; chon(m); } });
    sel.addEventListener("change", () => { ghi(khoa + "_theo", sel.value); ve(); });
    c.addEventListener("change", () => { ghi(khoa + "_tam", c.checked ? "1" : "0"); ve(); });
    if (n >= MIN) o.value = n;
    ve();
    return {
      // tâm (%, mặc định giữa ảnh) và cỡ ô dung sai (%, 0 = chỉ dấu nhỏ)
      tam(x, y, w, h) {
        const t = { x: x, y: y, w: w || 0, h: h || 0 };
        if (JSON.stringify(t) !== JSON.stringify(tam)) { tam = t; ve(); }
      },
    };
  }
  g.Luoi = { gan: gan, doc: doc, nhap: nhap, kep: kep, duong: duong, vach: vach, MIN: MIN, MAX: MAX };
})(typeof window !== "undefined" ? window : globalThis);
