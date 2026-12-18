// Chú thích nổi nằm trọn trong khung nhìn (docs/UI_GUIDE.md): thay hộp title của trình duyệt.
// Phần tử vẫn khai báo bằng thuộc tính title; chỉ lúc đang hiện mới tạm gỡ để trình duyệt không hiện hộp thứ hai.
window.UiTip = (function () {
    let hop = null, dang = null, chu = "";

    function hide() {
        if (dang && chu && !dang.getAttribute("title")) dang.setAttribute("title", chu);
        dang = null;
        if (hop) hop.hidden = true;
    }

    function show(el) {
        hide();
        const t = el.getAttribute("title");
        if (!t) return null;
        if (!hop) {
            hop = document.createElement("div");
            hop.className = "tip-noi";
            hop.setAttribute("role", "tooltip");
            document.body.appendChild(hop);
        }
        dang = el;
        chu = t;
        el.removeAttribute("title");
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

    function tu(e) {
        const el = e.target && e.target.closest ? e.target.closest("[title]") : null;
        if (el && el !== dang && !el.closest("svg")) show(el);
    }

    document.addEventListener("pointerover", tu);
    document.addEventListener("focusin", tu);
    document.addEventListener("pointerout", e => {
        if (dang && !(e.relatedTarget && dang.contains(e.relatedTarget))) hide();
    });
    document.addEventListener("focusout", hide);
    document.addEventListener("pointerdown", hide);
    document.addEventListener("scroll", hide, true);
    return { show, hide };
})();
