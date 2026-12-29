// Đo bố cục theo docs/UI_GUIDE.md. Nạp một lần rồi gọi UiDo.kiem(gốc) / UiDo.vi_tri(gốc).
window.UiDo = (function () {
    const CHU_THICH = "p.mut.small, p.small.mut, .hint, p.dim, .dim.small, div.dim";
    const CHU_THICH_MAX = 10;                 // từ
    const NUT_SO_PX = 16;                     // chỗ cho hai mũi tên của ô số
    const MUI_CHON_PX = 22;                   // mũi tên của ô chọn
    const cv = document.createElement("canvas").getContext("2d");

    function ten(e) {
        let s = e.tagName.toLowerCase();
        if (e.id) return s + "#" + e.id;
        if (typeof e.className === "string" && e.className) s += "." + e.className.trim().split(/\s+/).join(".");
        const cha = e.closest("[id]");
        return (cha ? "#" + cha.id + " " : "") + s;
    }
    function hien(e) {
        if (!e.getClientRects().length) return false;
        const cs = getComputedStyle(e);
        if (cs.visibility === "hidden" || cs.opacity === "0" && e.tagName !== "INPUT") return false;
        const d = e.parentElement && e.parentElement.closest("details:not([open])");
        return !d || e.tagName === "SUMMARY" && e.parentElement === d;
    }
    function duocCuon(e) {              // bảng dữ liệu rộng được khai báo, hoặc cắt gọn có dấu "…"
        if (e.closest("[data-cuon-ngang]")) return true;
        for (; e && e !== document.body; e = e.parentElement)
            if (getComputedStyle(e).textOverflow === "ellipsis") return true;
        return false;
    }
    function rong(font, s) { cv.font = font; return cv.measureText(s).width; }
    function font(cs) { return `${cs.fontStyle} ${cs.fontWeight} ${cs.fontSize} ${cs.fontFamily}`; }

    // một từ ngắn bị bẻ làm hai dòng ("hìn / h", "PAUS…")
    function beTu(e) {
        const ra = [];
        for (const n of e.childNodes) {
            if (n.nodeType !== 3) continue;
            const re = /\S+/g;
            let m;
            while ((m = re.exec(n.textContent))) {
                if (m[0].length > 12) continue;
                const r = document.createRange();
                r.setStart(n, m.index);
                r.setEnd(n, m.index + m[0].length);
                const dong = new Set([...r.getClientRects()].filter(c => c.width > 0).map(c => Math.round(c.top)));
                if (dong.size > 1) ra.push(m[0]);
            }
        }
        return ra;
    }

    function soDai(e) {
        const lay = [e.value, e.dataset.dai];
        const le = (String(e.step).split(".")[1] || "").length;
        for (const v of [e.min, e.max]) if (v !== "") lay.push(Number(v).toFixed(le));
        if (e.min === "" && e.max === "" && !e.dataset.dai) lay.push("-1577");
        return lay.filter(Boolean).reduce((a, b) => (String(b).length > a.length ? String(b) : a), "");
    }

    function kiem(goc) {
        const loi = [];
        const g = goc ? document.querySelector(goc) : document.body;
        const W = document.documentElement.clientWidth;
        if (document.documentElement.scrollWidth > innerWidth + 1)
            loi.push(`cuộn ngang cả trang: ${document.documentElement.scrollWidth} > ${innerWidth}`);
        for (const h of g.querySelectorAll("header")) {          // đầu trang: không xếp chồng, không cụt
            const r = h.getBoundingClientRect();
            for (const e of h.querySelectorAll("button, .pill, .mode, b")) {
                const a = e.getBoundingClientRect();
                if (hien(e) && a.height && (a.top < r.top - 1 || a.bottom > r.bottom + 1))
                    loi.push(`tràn khỏi đầu trang: ${ten(e)} "${e.textContent.trim().slice(0, 20)}"`);
            }
        }
        const khung = goc ? g.getBoundingClientRect() : { left: 0, right: W };
        const phai = Math.min(khung.right, W), trai = Math.max(khung.left, 0);
        for (const e of g.querySelectorAll("*")) {
            if (!hien(e) || e.closest("svg") && e.tagName !== "svg" || e.tagName === "OPTION") continue;
            if (goc && e.closest("[data-ngoai]")) continue;          // cố ý nằm ngoài khung gốc (thanh thẻ)
            const r = e.getBoundingClientRect();
            if (!r.width || !r.height) continue;
            if (!duocCuon(e.parentElement || e) && (r.right > phai + 1 || r.left < trai - 1)
                && !e.closest(".leaflet-no-check, .map-wrap svg")) {
                const cha = e.parentElement.getBoundingClientRect();
                if (cha.right <= phai + 1 && cha.left >= trai - 1 || e.parentElement === g)
                    loi.push(`tràn ngang: ${ten(e)} ${Math.round(r.left)}..${Math.round(r.right)} ngoài ${Math.round(trai)}..${Math.round(phai)}`);
            }
            const cs = getComputedStyle(e);
            if (/^(auto|scroll)$/.test(cs.overflowX) && e.scrollWidth > e.clientWidth + 1 && !e.hasAttribute("data-cuon-ngang"))
                loi.push(`cuộn ngang: ${ten(e)} ${e.scrollWidth} > ${e.clientWidth}`);
            const lr = parseFloat(cs.paddingLeft) + parseFloat(cs.paddingRight);
            if (e.tagName === "INPUT" && (e.type === "number" || e.type === "text" && e.dataset.dai)) {
                const s = soDai(e);
                const can = rong(font(cs), s) + (e.type === "number" ? NUT_SO_PX : 0);
                if (can > e.clientWidth - lr + 0.5)
                    loi.push(`ô số bị cắt: ${ten(e)} "${s}" cần ${Math.ceil(can)} px, có ${Math.floor(e.clientWidth - lr)} px`);
            }
            if (e.tagName === "SELECT") {
                const s = [...e.options].reduce((a, o) => (rong(font(cs), o.text) > rong(font(cs), a) ? o.text : a), "");
                if (!e.dataset.cat && rong(font(cs), s) + MUI_CHON_PX > e.clientWidth - lr + 0.5)
                    loi.push(`ô chọn bị cắt: ${ten(e)} "${s}" cần ${Math.ceil(rong(font(cs), s) + MUI_CHON_PX)} px, có ${Math.floor(e.clientWidth - lr)} px`);
            }
            if (/^(LABEL|BUTTON|TH|H2|H3|SUMMARY|B)$/.test(e.tagName)) {
                const be = beTu(e);
                if (be.length) loi.push(`chữ bị bẻ giữa từ: ${ten(e)} "${be[0]}"`);
            }
            if (e.classList && e.classList.contains("mode") && e.textContent.length <= 8 && e.scrollWidth > e.clientWidth + 1)
                loi.push(`chữ trạng thái bị cắt: ${ten(e)} "${e.textContent}"`);
            if (e.tagName === "BUTTON" && e.scrollWidth > e.clientWidth + 1)
                loi.push(`chữ trong nút bị cắt: ${ten(e)} "${e.textContent.trim()}"`);
            if (e.matches(CHU_THICH) && !e.closest("details, table, [data-so]")) {
                const tu = e.innerText.trim().split(/\s+/).filter(Boolean);
                if (tu.length > CHU_THICH_MAX) loi.push(`chú thích ${tu.length} từ: ${ten(e)} "${tu.slice(0, 8).join(" ")}…"`);
            }
        }
        return loi;
    }

    // mọi chú thích nổi (data-tip) phải nằm trọn trong khung nhìn, và KHÔNG được còn `title` gốc
    // (title + tooltip riêng = hai hộp chồng nhau; tip.js phải đã chuyển title -> data-tip)
    function tip(goc) {
        const g = goc ? document.querySelector(goc) : document.body;
        const ds = [...g.querySelectorAll("[title], [data-tip]")].filter(e => hien(e) && !e.closest("svg"));
        if (!ds.length) return [];
        if (!window.UiTip) return ["chưa có UiTip (title của trình duyệt có thể tràn)"];
        const loi = [];
        for (const e of ds) {
            if (!e.hasAttribute("title")) continue;
            loi.push(e.hasAttribute("data-tip")
                ? `hai chú thích (data-tip + title): ${ten(e)} "${e.getAttribute("title").slice(0, 30)}"`
                : `còn title gốc của trình duyệt: ${ten(e)} "${e.getAttribute("title").slice(0, 30)}"`);
        }
        for (const e of ds) {
            const hop = UiTip.show(e);
            if (!hop) continue;
            const r = hop.getBoundingClientRect();
            if (r.left < 0 || r.top < 0 || r.right > innerWidth + 0.5 || r.bottom > innerHeight + 0.5)
                loi.push(`chú thích nổi tràn: ${ten(e)} ${[r.left, r.top, r.right, r.bottom].map(Math.round)}`);
            UiTip.hide();
        }
        return loi;
    }

    // vùng trống giữ chỗ: phần tử thấy được, cao hơn 12 px mà không có chữ, hình, ô nhập hay viền / nền; hoặc khung chữ thừa hơn 12 px dưới dòng cuối
    function trong(goc) {
        const g = goc ? document.querySelector(goc) : document.body, ra = [];
        const CO = "img, svg, canvas, input, select, textarea, button, progress, hr, iframe, video";
        const ve = cs => parseFloat(cs.borderTopWidth) + parseFloat(cs.borderBottomWidth) + parseFloat(cs.borderLeftWidth) > 0
            || cs.backgroundColor !== "rgba(0, 0, 0, 0)" || cs.backgroundImage !== "none";
        for (const e of g.querySelectorAll("p, div, span, ul, ol, li, section, table, tr")) {
            const giau = getComputedStyle(e).visibility === "hidden" && e.textContent.trim() === "";
            if (!giau && !hien(e) || e.closest("svg, [data-trong]") || e.matches(CO) || e.querySelector(CO)) continue;
            const r = e.getBoundingClientRect(), cs = getComputedStyle(e);
            if (/absolute|fixed/.test(cs.position) || r.height <= 12 || r.width < 2 || e.tagName === "TR" && e.closest("thead")) continue;
            if (!e.innerText.trim()) { if (!ve(cs) && ![...e.querySelectorAll("*")].some(c => ve(getComputedStyle(c)))) ra.push(`trống: ${ten(e)} cao ${Math.round(r.height)}`); continue; }
            if (/^(TR|TABLE|LI)$/.test(e.tagName) || /flex|grid/.test(getComputedStyle(e.parentElement).display + cs.display)) continue;
            const q = document.createRange(); q.selectNodeContents(e);
            const day = Math.max(...[...q.getClientRects()].filter(c => c.width).map(c => c.bottom));
            const thua = r.bottom - parseFloat(cs.paddingBottom) - parseFloat(cs.borderBottomWidth) - day;
            if (thua > 12) ra.push(`thừa ${Math.round(thua)} px dưới chữ: ${ten(e)}`);
        }
        return ra;
    }

    // vị trí các điều khiển (để so hai trạng thái dữ liệu: không được xô lệch)
    function vi_tri(goc) {
        const g = goc ? document.querySelector(goc) : document.body;
        const ra = {}, dem = {};                    // đánh số theo từng tên: một nút hiện thêm không làm lệch khoá của phần tử khác
        for (const e of g.querySelectorAll("button, input, select, h2, h3, summary")) {
            const n = ten(e), k = dem[n] = (dem[n] || 0) + 1;
            if (!hien(e) || e.closest("[data-dong]")) continue;          // data-dong: danh sách theo dữ liệu
            const r = e.getBoundingClientRect();
            ra[`${k} ${n}`] = [Math.round(r.left), Math.round(r.top), Math.round(r.width), Math.round(r.height)];
        }
        return ra;
    }
    return { kiem, tip, vi_tri, trong };
})();
"ok";
