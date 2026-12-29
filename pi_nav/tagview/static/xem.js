// Thẻ "Xem" của AGV Live (Pi 2.2.0): ảnh gốc + điều khiển dịch vụ camlive (8081). Trình duyệt gọi thẳng API camlive;
// quyền như trang camera cũ (ai mở được 8081 thì bấm được). Khoá "xe đang chạy" do camlive kiểm, ở đây chỉ làm mờ nút.
(function () {
  "use strict";
  const g = id => document.getElementById(id);
  const main = g("khung"), goc = g("goc"), frame = g("frame");
  const info = window.TV_INFO || {};
  const base = (info.cam_base || `http://${location.hostname}:8081`).replace(/\/$/, "");
  const host = new URL(base, location.href).hostname;
  const nho = k => { try { return localStorage.getItem(k); } catch (e) { return null; } };
  const ghi = (k, v) => { try { localStorage.setItem(k, v); } catch (e) { } };
  let st = null, khoa = "", dang = false, xem = false, coAnh = false, daTuBat = false, hen = 0;
  let doDirty = false, dsKey = "", anhChup = null;

  async function goi(path, opt, ms) {
    const c = new AbortController(), t = setTimeout(() => c.abort(), ms || 4000);
    try { return await fetch(base + path, Object.assign({ cache: "no-store", signal: c.signal }, opt)); }
    finally { clearTimeout(t); }
  }
  const json = async (path, opt, ms) => (await goi(path, opt, ms)).json();

  // Ảnh gốc chỉ nối khi Live BẬT (nút ở khung ảnh): /stream.mjpg?fps=<ô FPS> (MAX: không kèm ?fps) – camlive bỏ bớt khung, không nén lại.
  const liveBat = () => !!(window.Live && window.Live.bat());
  const liveFps = () => (window.Live ? window.Live.fps() : 5);
  let fpsNoi = 0;
  function hienAnh(on) {
    if (on && coAnh && fpsNoi !== liveFps()) { goc.removeAttribute("src"); coAnh = false; }      // đổi FPS: nối lại
    if (on && !coAnh) { fpsNoi = liveFps(); goc.src = `${base}/stream.mjpg?${fpsNoi > 0 ? `fps=${fpsNoi}&` : ""}t=${Date.now()}`; coAnh = true; }   // MAX (0): KHÔNG kèm ?fps
    if (!on && coAnh) { goc.removeAttribute("src"); coAnh = false; }
  }
  goc.addEventListener("error", () => { coAnh = false; goc.removeAttribute("src"); });      // nhịp sau nối lại nếu camera còn phát

  function veDoPhanGiai() {
    const sel = g("cam-res"), ds = (st.sizes && st.sizes.length) ? st.sizes : ["640x480", "1280x720"];
    if (ds.join() !== dsKey) {
      dsKey = ds.join();
      sel.innerHTML = ds.map(s => `<option value="${s}">${s.replace("x", " × ")}</option>`).join("")
        + `<option value="custom">Tùy chọn…</option>`;
    }
    if (!doDirty) {
      g("cam-rong").value = st.width; g("cam-cao").value = st.height;
      sel.value = ds.includes(`${st.width}x${st.height}`) ? `${st.width}x${st.height}` : "custom";
    }
    g("cam-res-canh").hidden = st.width === 640 && st.height === 480;
  }

  function ve() {
    const ten = { idle: "Camera đang tắt", starting: "Đang khởi động camera…", streaming: "Camera đang phát",
      script: "Đang hiệu chuẩn (camera do chương trình hiệu chuẩn giữ)" };
    g("cam-st").textContent = st ? `${ten[st.stream] || st.stream} · ${st.viewers} người xem` : "Không nối được camlive";
    const s = st ? st.stream : "", script = s === "script";
    g("cam-bat").disabled = !st || script || s === "streaming" || s === "starting";
    g("cam-tat").disabled = !st || script || s === "idle" || !!khoa;
    g("cam-res-ok").disabled = !st || script || !!khoa;
    g("cal-chay").disabled = !st || script || !!khoa;
    g("cal-dung").disabled = !script;
    g("cal-mo").hidden = !script;
    if (st) {
      g("cal-mo").href = `http://${host}:${st.calib_port || 5000}/`;
      veDoPhanGiai();
      if (xem && st.width && st.height) g("imgwrap").style.aspectRatio = `${st.width} / ${st.height}`;
    }
    g("cam-khoa").textContent = khoa ? `Khoá Tắt camera, đổi độ phân giải, hiệu chuẩn: ${khoa}` : "Khoá nút camera: " + (st ? "không" : "–");
    g("cam-khoa").className = khoa ? "viol" : "dim";
    if (khoa) g("cam-hoi").hidden = true;
    const cho = !liveBat() ? "Live đang tắt – bấm “Bật Live” để xem ảnh"
      : !st ? "Không nối được camlive" : s === "streaming" ? "" : ten[s] || "";
    g("goc-cho").textContent = cho;
    hienAnh(xem && liveBat() && s === "streaming");
  }

  async function lenh(path, body) {
    dang = true;
    try {
      const j = await json(path, { method: "POST", headers: { "Content-Type": "text/plain" },
        body: body ? JSON.stringify(body) : undefined }, 12000);
      if (j.status) st = j.status;
      g("cam-msg").textContent = j.ok ? "" : "⚠ " + j.message;
      return j;
    } catch (e) { g("cam-msg").textContent = "⚠ Không gửi được yêu cầu tới camlive"; return null; }
    finally { dang = false; if (st) ve(); }
  }

  async function nhip() {
    clearTimeout(hen);
    if (!xem) return;
    if (!dang) {
      try {
        st = await json("/api/status");
        const k = await json("/api/lock");
        khoa = k.khoa ? k.ly_do : "";
      } catch (e) { st = null; khoa = ""; }
      ve();
      if (st && st.stream === "idle" && g("cam-tu").checked && !daTuBat) { daTuBat = true; lenh("/api/start"); }
    }
    hen = setTimeout(nhip, 2000);
  }

  function diaChi() {
    const ds = [["HTTP MJPEG", `http://${host}:8081/stream.mjpg`], ["Playlist VLC", `http://${host}:8081/live.m3u`],
      ["Ảnh chụp", `http://${host}:8081/snapshot.jpg`], ["TCP MJPEG", `tcp://${host}:5000`]];
    g("dc-list").innerHTML = ds.map(d => `<div class="dc"><span>${d[0]}</span><code>${d[1]}</code>`
      + `<button type="button" data-chep="${d[1]}">Chép</button></div>`).join("");
    g("sdp-lenh").textContent = `Camlive --rtp-host ${g("sdp-ip").value.trim() || "IP_LAPTOP"}`;
  }
  function tai(ten, noiDung, kieu) {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([noiDung], { type: kieu }));
    a.download = ten;
    a.click();
  }

  // nút Live đổi (bật / tắt / đổi FPS / tự tắt): nối lại hoặc ngắt ảnh gốc ngay
  document.addEventListener("live", () => {
    if (!xem) return;
    if (st) ve(); else { g("goc-cho").textContent = liveBat() ? "Không nối được camlive" : "Live đang tắt – bấm “Bật Live” để xem ảnh"; hienAnh(false); }
    g("goc-cho").hidden = false;
  });

  // chuyển thẻ: thẻ Xem dùng ảnh gốc và ngắt luồng chẩn đoán (tagview khỏi giải tag khi không ai nhìn)
  document.addEventListener("khu", e => {
    const truoc = xem;
    xem = e.detail === "xm";
    goc.hidden = !xem; g("goc-cho").hidden = !xem;
    const live = !!(window.Live && window.Live.bat());           // thẻ Chẩn đoán: ảnh chỉ hiện khi Live bật
    frame.hidden = xem || !live; g("live-cho").hidden = xem || live;
    if (xem) {
      frame.removeAttribute("src");
      if (typeof luoi !== "undefined" && luoi) luoi.tam(50, 50);       // ảnh gốc: dấu tâm ở giữa ảnh
      nhip();
    } else {
      clearTimeout(hen); hienAnh(false); g("imgwrap").style.aspectRatio = "";
    }
  });

  g("cam-tu").checked = nho("cl_auto") === "1";
  g("cam-tu").addEventListener("change", () => { ghi("cl_auto", g("cam-tu").checked ? "1" : "0"); daTuBat = false; });
  g("cam-bat").addEventListener("click", () => lenh("/api/start"));
  g("cam-tat").addEventListener("click", () => { daTuBat = true; lenh("/api/stop"); });
  g("cam-res").addEventListener("change", () => {
    doDirty = true;
    if (g("cam-res").value !== "custom") [g("cam-rong").value, g("cam-cao").value] = g("cam-res").value.split("x");
  });
  for (const id of ["cam-rong", "cam-cao"]) g(id).addEventListener("input", () => { doDirty = true; g("cam-res").value = "custom"; });
  g("cam-res-ok").addEventListener("click", async () => {
    const w = parseInt(g("cam-rong").value, 10), h = parseInt(g("cam-cao").value, 10);
    if (!(w >= 160 && h >= 120)) { g("cam-msg").textContent = "⚠ Nhập rộng và cao hợp lệ (px)"; return; }
    const j = await lenh("/api/resolution", { width: w, height: h });
    if (j && j.ok) { doDirty = false; hienAnh(false); }
  });

  g("anh-chup").addEventListener("click", async () => {
    g("anh-luu").disabled = true; anhChup = null; g("anh-nho").hidden = true;
    try {
      const r = await goi(`/snapshot.jpg?t=${Date.now()}`, {}, 8000);
      if (r.status !== 200) throw new Error("no frame");
      anhChup = await r.arrayBuffer();
      g("anh-nho").src = URL.createObjectURL(new Blob([anhChup], { type: "image/jpeg" }));
      g("anh-nho").hidden = false; g("anh-luu").disabled = false;
      g("anh-msg").textContent = `Đã chụp (${Math.round(anhChup.byteLength / 1024)} KB), chưa lưu vào Pi.`;
    } catch (e) { g("anh-msg").textContent = "⚠ Không chụp được ảnh (camera chưa phát?)"; }
  });
  g("anh-luu").addEventListener("click", async () => {
    if (!anhChup) return;
    g("anh-luu").disabled = true;
    try {
      const j = await json("/api/save_snapshot", { method: "POST", body: anhChup, headers: { "Content-Type": "text/plain" } }, 15000);
      g("anh-msg").textContent = (j.ok ? "✔ " : "⚠ ") + j.message;
      if (j.ok) anhChup = null; else g("anh-luu").disabled = false;
    } catch (e) { g("anh-msg").textContent = "⚠ Không lưu được ảnh"; g("anh-luu").disabled = false; }
  });

  g("cal-chay").addEventListener("click", () => { g("cam-hoi").hidden = false; });
  g("cal-khong").addEventListener("click", () => { g("cam-hoi").hidden = true; });
  g("cal-co").addEventListener("click", async () => {
    g("cam-hoi").hidden = true; daTuBat = true;
    const j = await lenh("/api/script/calibration");
    if (j && j.ok) g("cam-msg").textContent = "Đã chạy hiệu chuẩn; vài giây sau bấm “Mở trang hiệu chuẩn”.";
  });
  g("cal-dung").addEventListener("click", () => lenh("/api/script/stop"));

  g("dc-list").addEventListener("click", e => {
    const u = e.target.dataset.chep;
    if (u && navigator.clipboard) navigator.clipboard.writeText(u);
  });
  g("dc-vlc").addEventListener("click", () => tai("live.m3u", `#EXTM3U\n#EXTINF:-1,Camera Live\nhttp://${host}:8081/stream.mjpg\n`, "audio/x-mpegurl"));
  g("sdp-ip").value = nho("cl_laptop") || "";
  g("sdp-ip").addEventListener("input", diaChi);
  g("sdp-tai").addEventListener("click", () => {
    const ip = g("sdp-ip").value.trim();
    if (!ip) { g("cam-msg").textContent = "⚠ Nhập IP laptop trước"; return; }
    ghi("cl_laptop", ip);
    tai("cam.sdp", `v=0\r\nm=video 5000 RTP/AVP 26\r\na=rtpmap:26 JPEG/90000\r\nc=IN IP4 ${ip}\r\n`, "application/sdp");
  });
  diaChi();
})();
