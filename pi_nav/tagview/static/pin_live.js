// AGV Live hỏi pin qua máy chủ của trang (/api/pin, chỉ đọc AGV Map). Không trả lời được thì hiện như mất ESP.
"use strict";
(function () {
    let dang = false;
    async function hoi() {
        if (dang || document.hidden) return;
        dang = true;
        let d = null;
        try { d = (await (await fetch("/api/pin", { cache: "no-store" })).json()).live; } catch (e) { /* mất máy chủ */ }
        dang = false;
        pinVe(d);
    }
    setInterval(hoi, 2000);
    document.addEventListener("visibilitychange", hoi);
    hoi();
})();
