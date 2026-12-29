// Chú thích nổi nằm trọn trong khung nhìn (docs/UI_GUIDE.md): thay hộp title của trình duyệt.
// Phần tử khai báo bằng `title` NHƯ CŨ; tip.js chuyển ngay sang `data-tip` (và `aria-label` nếu phần tử
// chưa có tên cho trình đọc màn hình) rồi GỠ HẲN `title`, nên trình duyệt không hiện hộp thứ hai sau ~2 s.
// Việc chuyển chạy lúc nạp trang và qua MutationObserver, nên mã nào đặt `el.title = ...` lúc chạy cũng được.
// Ngoại lệ: phần tử trong <svg> giữ nguyên `title` (tip.js không vẽ hộp cho chúng).
// Chỉ hiện sau khi trỏ chuột (hoặc focus) LIÊN TỤC vào một phần tử TIP_CHO_MS; UiTip.show() gọi từ mã thì hiện ngay.
const TIP_CHO_MS = 5000;

window.UiTip = (function () {
    let hop = null, dang = null;
    let cho = null, hen = null;      // phần tử đang chờ đủ giờ + hẹn giờ của nó
    let chan = null;                 // vừa bấm chuột lên phần tử này: không đếm lại cho tới khi rời nó

    // Phần tử đã có tên cho trình đọc màn hình chưa? (có thì KHÔNG đặt aria-label đè lên)
    function coTen(el) {
        if (el.getAttribute("aria-label") || el.getAttribute("aria-labelledby")) return true;
        if (el.textContent && el.textContent.trim()) return true;
        if (el.labels && el.labels.length) return true;
        return el.tagName === "IMG" && !!el.getAttribute("alt");
    }

    // title -> data-tip (+ aria-label khi cần). Trả về true nếu có chuyển.
    function doi(el) {
        if (!el.getAttribute || el.closest("svg")) return false;
        const t = el.getAttribute("title");
        if (t === null) return false;
        el.removeAttribute("title");
        const cu = el.getAttribute("data-tip");
        // aria-label do chính tip.js đặt theo chú thích CŨ thì bỏ đi (nơi khác đặt thì giữ)
        if (cu !== null && el.getAttribute("aria-label") === cu) el.removeAttribute("aria-label");
        if (!t) { el.removeAttribute("data-tip"); return true; }   // `el.title = ""` = xoá chú thích
        el.setAttribute("data-tip", t);
        if (!coTen(el)) el.setAttribute("aria-label", t);
        return true;
    }

    function quet(goc) {
        if (!goc || !goc.querySelectorAll) return;
        if (goc.nodeType === 1) doi(goc);
        for (const e of goc.querySelectorAll("[title]")) doi(e);
    }

    function huy() {
        if (hen !== null) clearTimeout(hen);
        hen = cho = null;
    }

    function hide() {
        huy();
        if (dang) dang.removeAttribute("aria-describedby");
        dang = null;
        if (hop) hop.hidden = true;
    }

    function show(el) {
        hide();
        doi(el);                                   // phòng khi được gọi trước lượt quét
        const t = el.getAttribute("data-tip");
        if (!t) return null;
        if (!hop) {
            hop = document.createElement("div");
            hop.className = "tip-noi";
            hop.id = "tip-noi";
            hop.setAttribute("role", "tooltip");
            document.body.appendChild(hop);
        }
        dang = el;
        el.setAttribute("aria-describedby", hop.id);
        hop.textContent = t;
        hop.hidden = false;
        hop.style.left = "0px";
        hop.style.top = "0px";
        const r = el.getBoundingClientRect(), w = hop.offsetWidth, h = hop.offsetHeight;
        const W = document.documentElement.clientWidth, H = window.innerHeight;
        let y = r.bottom + 6;
        if (y + h > H - 4) y = r.top - h - 6;
        hop.style.left = Math.max(4, Math.min(r.left, W - w - 4)) + "px";
        hop.style.top = Math.max(4, Math.min(y, H - h - 4)) + "px";
        return hop;
    }

    // còn trên trang và nhìn thấy được
    function conThay(el) {
        return el.isConnected && el.getClientRects().length > 0 && getComputedStyle(el).visibility !== "hidden";
    }

    function tu(e) {
        const el = e.target && e.target.closest ? e.target.closest("[data-tip], [title]") : null;
        if (!el || el === dang || el === cho || el === chan || el.closest("svg")) return;
        hide();                                    // sang phần tử khác: đếm lại từ đầu
        cho = el;
        hen = setTimeout(() => {
            huy();
            if (conThay(el)) show(el);             // đọc chữ lúc này, không phải lúc bắt đầu chờ
        }, TIP_CHO_MS);
    }

    // phần tử đang chờ / đang hiện nằm trong (hoặc chính là) `nut`?
    const trong = (el, nut) => !!el && !!nut && !!nut.contains && nut.contains(el);

    document.addEventListener("pointerover", tu);
    document.addEventListener("focusin", tu);
    document.addEventListener("pointerout", e => {
        const roi = el => trong(e.target, el) && !trong(e.relatedTarget, el);
        if (roi(cho) || roi(dang)) hide();
        if (roi(chan)) chan = null;
    });
    document.addEventListener("focusout", e => { if (trong(e.target, cho) || trong(e.target, dang)) hide(); });
    document.addEventListener("pointerdown", e => {
        hide();
        // bấm nút làm nút nhận focus: không được coi là "focus bằng bàn phím". Chạm (không có chuột) thì vẫn đếm từ lúc focus
        chan = e.pointerType !== "touch" && e.target && e.target.closest ? e.target.closest("[data-tip], [title]") : null;
    });
    document.addEventListener("scroll", e => { if (trong(cho, e.target) || trong(dang, e.target)) hide(); }, true);
    window.addEventListener("blur", hide);

    quet(document);
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => quet(document));
    new MutationObserver(ds => {
        for (const m of ds) {
            if (m.type === "attributes") doi(m.target);
            else for (const n of m.addedNodes) quet(n);
        }
    }).observe(document.documentElement, { subtree: true, childList: true,
                                           attributes: true, attributeFilter: ["title"] });
    return { show, hide, doi, quet };
})();
