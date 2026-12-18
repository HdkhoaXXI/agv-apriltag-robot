// Nút Bật/Tắt Live + ô FPS (2.2.1, gộp cho mọi thẻ từ 2.2.2). Mặc định TẮT.
//  - thẻ Hiệu chỉnh / Cấu hình: Bật = POST /api/live (nhịp tim 5 s) + nối /overlay.mjpg (tagview giải mã, dò tag, vẽ).
//  - thẻ Xem: Bật = xem.js mở ảnh gốc camlive /stream.mjpg?fps=<ô FPS>; KHÔNG gọi /api/live (tagview không dò tag).
//  - Tắt: không mở luồng nào, chỉ ô xám + nút.
// Tự tắt khi ẩn / đóng tab hoặc 5 phút không thao tác; tab hiện lại KHÔNG tự bật lại.
// Mỗi lần đổi trạng thái / FPS phát sự kiện "live" ({on, fps}) để xem.js nối lại / ngắt luồng ảnh gốc.
"use strict";
(function () {
  const $ = id => document.getElementById(id);
  const nut = $("live-nut"), fpsIn = $("live-fps"), msg = $("live-msg"), frame = $("frame"), cho = $("live-cho");
  const NHAN_RA = 5 * 60 * 1000, NHIP = 5000;
  let bat = false, tvOn = false, tim = null, nghi = null, thu = null;

  const trongXem = () => $("khung").dataset.khuMo === "xm";
  // Ô FPS là <select>: 1, 2, 3, 5, 8, 10, 15, 20… (< fps camera) rồi MAX (value "max" → số 0 gửi tagview / không ?fps ở thẻ Xem).
  // Trên bàn phím: mũi tên lên / xuống đi tới MAX; gõ chữ "m" nhảy tới MAX. Nhớ lựa chọn trong localStorage.
  const KHOA = "agvtag_live_fps", MAC_DINH = 5, BAC = [1, 2, 3, 5, 8, 10, 15, 20, 25, 30, 40, 50, 60];
  const nho = k => { try { return localStorage.getItem(k); } catch (e) { return null; } };
  const ghi = (k, v) => { try { localStorage.setItem(k, v); } catch (e) { } };
  const docFps = v => (String(v).trim().toLowerCase() === "max" ? 0 : Math.max(1, Math.round(Number(v) || MAC_DINH)));
  const fps = () => docFps(fpsIn.value);                         // 0 = MAX
  let nCam = 30;                                                 // fps camera (camlive /api/status); chưa biết thì 30
  function datBac(chon) {                                        // dựng lại các nấc; giữ lựa chọn gần nhất
    const ds = BAC.filter(n => n < nCam);
    const v = docFps(chon);
    const gan = v === 0 ? "max" : String(ds.filter(n => n <= v).pop() || ds[0]);
    fpsIn.innerHTML = ds.map(n => `<option value="${n}">${n}</option>`).join("") + `<option value="max">MAX</option>`;
    fpsIn.value = gan;
  }
  datBac(nho(KHOA) || fpsIn.dataset.def || MAC_DINH);
  (function () {                                                 // lấy fps camera một lần (nối lại khi Live bật nếu lần đầu hỏng)
    const base = ((window.TV_INFO || {}).cam_base || `http://${location.hostname}:8081`).replace(/\/$/, "");
    const hoi = () => fetch(base + "/api/status", { cache: "no-store" }).then(r => r.json()).then(j => {
      const n = Math.round(Number(j && j.fps));
      if (n >= 2 && n <= 120 && n !== nCam) { nCam = n; datBac(fpsIn.value); }
    }).catch(() => {});
    hoi();
    document.addEventListener("live", e => { if (e.detail && e.detail.on && !hoi.xong) { hoi.xong = true; hoi(); } });
  })();
  const phat = () => document.dispatchEvent(new CustomEvent("live", { detail: { on: bat, fps: fps() } }));

  function gui(body, lanCuoi) {
    const s = JSON.stringify(body);
    if (lanCuoi && navigator.sendBeacon) { navigator.sendBeacon("/api/live", new Blob([s], { type: "application/json" })); return Promise.resolve(); }
    return fetch("/api/live", { method: "POST", headers: { "Content-Type": "application/json" }, body: s }).catch(() => {});
  }
  function hen() { clearTimeout(nghi); nghi = setTimeout(() => tat("5 phút không thao tác"), NHAN_RA); }
  function noi() { frame.src = "/overlay.mjpg?t=" + Date.now(); }

  // phía tagview (chỉ khi KHÔNG ở thẻ Xem)
  async function moTagview() {
    if (tvOn) return;
    tvOn = true;
    await gui({ on: true, fps: fps() });
    if (!tvOn) return;
    frame.hidden = false; cho.hidden = true;
    noi();
    tim = setInterval(() => gui({ on: true, fps: fps() }), NHIP);
  }
  function tatTagview(lanCuoi) {
    if (!tvOn) return;
    tvOn = false;
    clearInterval(tim); clearTimeout(thu);
    frame.removeAttribute("src"); frame.hidden = true; cho.hidden = false;
    gui({ on: false }, lanCuoi);
  }

  function mo() {
    if (bat) return;
    bat = true;
    nut.textContent = "Tắt Live"; nut.setAttribute("aria-pressed", "true"); msg.textContent = "";
    if (!trongXem()) moTagview();
    hen();
    phat();
  }
  function tat(lyDo, lanCuoi) {
    if (!bat) return;
    bat = false;
    clearTimeout(nghi);
    tatTagview(lanCuoi);
    nut.textContent = "Bật Live"; nut.setAttribute("aria-pressed", "false");
    msg.textContent = lyDo ? "Live đã tắt: " + lyDo : "";
    phat();
  }

  nut.addEventListener("click", () => (bat ? tat("") : mo()));
  fpsIn.addEventListener("change", () => {
    ghi(KHOA, fpsIn.value);
    if (bat && tvOn) gui({ on: true, fps: fps() });
    if (bat) phat();
  });
  frame.addEventListener("error", () => { if (tvOn) { clearTimeout(thu); thu = setTimeout(() => { if (tvOn) noi(); }, 2000); } });
  for (const ev of ["pointerdown", "keydown", "wheel", "touchstart"]) document.addEventListener(ev, () => { if (bat) hen(); }, { passive: true });
  document.addEventListener("visibilitychange", () => { if (document.hidden) tat("tab bị ẩn"); });
  window.addEventListener("pagehide", () => tat("", true));
  // đổi thẻ khi Live đang bật: sang Xem -> ngắt phía tagview (xem.js mở ảnh gốc); ra khỏi Xem -> bật phía tagview
  document.addEventListener("khu", e => {
    if (!bat) return;
    if (e.detail === "xm") tatTagview(); else moTagview();
  });
  window.Live = { bat: () => bat, fps };
})();
