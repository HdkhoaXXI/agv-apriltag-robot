// Nút "Bật định vị" (agv-loc.service, tự chạy khi Pi khởi động). Chỉ bật lại; tắt làm trong terminal. Xác nhận dựng trong trang.
(function () {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const btn = $("loc-start"), st = $("loc-st"), box = $("loc-confirm");
  if (!btn || !st || !box) return;            // template cũ còn trong bộ nhớ đệm -> không làm gì
  let msg = "", sending = false;

  function show(d) {
    let t;
    if (d.manual_pids && d.manual_pids.length) t = "đang chạy tay trong terminal (PID " + d.manual_pids.join(", ") + ")";
    else if (d.state === "active") t = "ĐANG CHẠY";
    else if (d.state === "activating") t = "đang khởi động…";
    else if (d.state === "failed") t = "LỖI (failed) – xem journalctl -u agv-loc";
    else if (d.state === "inactive") t = "đang tắt";
    else t = "không rõ (" + d.state + ")";
    if (!d.allowed) t += " · máy này không được phép bật (chỉ 127.0.0.1 / Tailscale)";
    st.textContent = t + (msg ? " · " + msg : "");
    btn.disabled = sending || d.locked || !d.allowed;
    if (btn.disabled) box.hidden = true;
  }

  async function poll() {
    try {
      const r = await fetch("/api/loc/status", { cache: "no-store" });
      if (!r.ok) {                            // máy chủ cũ chưa có API
        st.textContent = "máy chủ chưa có chức năng này (cần khởi động lại Agvtag)";
        btn.disabled = true;
        return;
      }
      show(await r.json());
    } catch (e) {
      st.textContent = "mất liên lạc với tagview";
      btn.disabled = true;
    }
  }

  btn.addEventListener("click", () => { msg = ""; box.hidden = false; });
  $("loc-no").addEventListener("click", () => { box.hidden = true; });
  $("loc-yes").addEventListener("click", async () => {
    box.hidden = true;
    sending = true;
    btn.disabled = true;
    try {
      const r = await fetch("/api/loc/start", {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ confirm: true }),
      });
      const d = await r.json();
      msg = d.ok ? "đã gửi lệnh bật" : "lỗi: " + d.error;
    } catch (e) {
      msg = "lỗi: không gửi được";
    }
    sending = false;
    poll();
  });

  poll();
  setInterval(poll, 3000);
})();
