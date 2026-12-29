// Bảng camera V4L2 dùng chung cho Agvtag (8083) và pi_map (8082) – MỘT bản, pi_map phục vụ qua /static_chung/.
// Chỉ ghi khi người dùng kéo thanh trượt / gõ ô số / bấm "Tải cấu hình đang chọn"; không tự ghi gì.
// "Tải cấu hình đang chọn" cần BẤM HAI LẦN, không dựng hộp xác nhận trong trang: lần 1 gọi /api/v4l2/plan, nút đổi thành
// "Tải cấu hình đang chọn?" (màu cảnh báo, title liệt kê control sẽ ghi / bỏ); lần 2 (cùng file, trong 4 s) mới POST
// /api/v4l2/apply {confirm:true}. Trạng thái chờ tự huỷ khi quá 4 s, đổi file, bị khoá, hoặc ghi xong / lỗi.
"use strict";
function V4L2Panel(opt) {
    const o = opt || {}, el = (i) => document.getElementById(i);
    const esc = (s) => String(s === null || s === undefined ? "" : s).replace(/[&<>"]/g,
        (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
    const get = async (u) => (await fetch(u, { cache: "no-store" })).json();
    const post = async (u, b) => (await fetch(u, {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(b) })).json();
    const say = (t, bad) => { el("v4l2-msg").innerHTML = bad ? `<span class="err">${esc(t)}</span>` : esc(t); };
    let sel = null, sig = "", queue = Promise.resolve(), pending = 0;
    const nut = el("v4l2-load"), CHU = nut.textContent, TIT = nut.title, CHO_MS = 4000;
    let cho = null, ghiDang = false, khoaNow = false, nhac = "", chiDoc = false;     // cho = {file, timer}: đang chờ bấm lần 2

    // trả nút về chữ / màu / title cũ; nhắc "Bấm lần nữa…" còn trên dòng trạng thái thì xoá (giữ nguyên thông báo khác)
    function huyCho() {
        if (cho) clearTimeout(cho.timer);
        cho = null;
        nut.textContent = CHU; nut.title = TIT;
        if (nut.classList) nut.classList.remove("v4-cho");
        if (nhac) { if (el("v4l2-msg").innerHTML === esc(nhac)) say(""); nhac = ""; }
    }

    const khoa = (c) => /inactive|read-only/.test(c.flags || "");
    // bool, và int chỉ có 0 / 1 -> ô tick; menu (đúng các mục driver trả về) -> ô chọn; còn lại: thanh + ô số
    const laTick = (c) => c.type === "bool" || (c.type === "int" && c.min === 0 && c.max === 1 && (c.step || 1) === 1);
    const tip = (c) => `${c.name}\nmin ${c.min} … max ${c.max} · mặc định ${c.default}` +
        (c.label ? `\nhiện: ${c.label}` : "") + (khoa(c) ? `\n${c.flags}: chế độ tự động đang giữ` : "");

    function rowHtml(c, off) {
        const tat = off || khoa(c) ? " disabled" : "";
        const dau = `<div class="v4r" title="${esc(tip(c))}"><span class="v4n">${esc(c.ten)}</span>`;
        const ten = `data-v4="${esc(c.name)}" aria-label="${esc(c.ten)}"`;
        if (laTick(c)) return `${dau}<input type="checkbox" ${ten}${Number(c.value) === 1 ? " checked" : ""}${tat}></div>`;
        if (c.menu && c.menu.length) {
            return `${dau}<select ${ten}${tat}>` + c.menu.map(([v, t]) =>
                `<option value="${esc(v)}"${v === c.value ? " selected" : ""}>${esc(t)}</option>`).join("") + "</select></div>";
        }
        const a = `${ten} min="${c.min}" max="${c.max}" step="${c.step || 1}" value="${c.value}"${tat}`;
        return `${dau}<input type="range" ${a}><input type="number" ${a}></div>`;
    }

    // dựng lại chỉ khi danh sách / khoảng đổi; còn lại sửa tại chỗ (không mất tiêu điểm, không đè ô đang gõ)
    function show(j, force) {
        const lock = el("v4l2-lock");
        const chuKhoa = j.khoa ? `KHOÁ: ${j.ly_do}` : chiDoc ? "Agent tự chỉnh: bảng chỉ để xem" : "Không khoá: kéo thanh để chỉnh";     // luôn có chữ
        if (lock.textContent !== chuKhoa) lock.textContent = chuKhoa;
        lock.className = j.khoa ? "v4-khoa" : "";
        lock.hidden = false;
        khoaNow = !!j.khoa;
        nut.disabled = khoaNow || ghiDang;
        if (khoaNow && cho) huyCho();
        if (j.nap !== undefined) {
            el("v4l2-nap").textContent = j.nap;
            el("v4l2-nap").hidden = !j.nap;
            el("v4l2-nap").className = j.nap.includes("LỆCH") ? "v4-do" : "";
        }
        if (j.canh !== undefined) { el("v4l2-lech").textContent = j.canh; el("v4l2-lech").hidden = !j.canh; }
        const box = el("v4l2-ctrls");
        if (!j.controls || !j.controls.length) {
            sig = "";
            box.innerHTML = `<p class="err">${esc(j.error || "không đọc được control nào")}</p>`;
            return;
        }
        const s = j.controls.map((c) => `${c.name}:${c.type}:${c.min}:${c.max}:${JSON.stringify(c.menu || [])}`).join("|");
        if (s !== sig) {
            sig = s;
            box.innerHTML = j.controls.map((c) => rowHtml(c, j.khoa || chiDoc)).join("");
            return;
        }
        for (const c of j.controls) {
            for (const i of box.querySelectorAll(`[data-v4="${c.name}"]`)) {
                i.disabled = !!j.khoa || chiDoc || khoa(c);
                i.parentNode.title = tip(c);
                if (!force && document.activeElement === i) continue;
                if (laTick(c)) i.checked = Number(c.value) === 1;
                else i.value = c.value;
            }
        }
    }

    async function loadCtrls(force) {
        if (pending && !force) return;
        let j;
        try { j = await get("/api/v4l2/controls"); } catch (e) { return; }
        show(j, force);
    }

    function write(name, value) {
        pending++;
        queue = queue.then(async () => {
            try {
                const j = await post("/api/v4l2/set", { name, value });
                if (j.ok) say(`${name} = ${j.got} (đã đọc lại)`);
                else say(`${name}: ${j.error}`, true);
                if (j.controls) show({ controls: j.controls, khoa: false, canh: j.canh }, true);
                else await loadCtrls(true);
            } catch (e) { say(`${name}: ${e}`, true); }
            pending--;
        });
        return queue;
    }

    el("v4l2-ctrls").addEventListener("input", (e) => {          // kéo thanh -> ô số chạy theo (chưa ghi)
        const t = e.target;
        for (const i of t.parentNode.querySelectorAll("input")) if (i !== t) i.value = t.value;
    });
    el("v4l2-ctrls").addEventListener("change", (e) => {         // nhả thanh / Enter -> ghi một control
        const t = e.target, tick = t.type === "checkbox", v = tick ? (t.checked ? 1 : 0) : Number(t.value);
        if (!tick && (t.value === "" || !Number.isInteger(v))) { say(`${t.dataset.v4}: cần số nguyên`, true); loadCtrls(true); return; }
        write(t.dataset.v4, v);
    });

    async function loadList() {
        let j;
        try { j = await get("/api/v4l2/list"); } catch (e) { return; }
        const files = Array.isArray(j) ? j : (j.files || []);        // máy chủ đã xếp MỚI NHẤT TRƯỚC
        if (j.error) say("LỖI: " + j.error, true);
        const box = el("v4l2-list");
        box.innerHTML = files.length ? "<table><tbody>" + files.map((it) => {
            const ch = it.changed || [];
            return `<tr data-f="${esc(it.file)}"${it.file === sel ? ' class="sel"' : ""}>` +
                `<td><input type="radio" name="v4l2sel" value="${esc(it.file)}"${it.file === sel ? " checked" : ""}></td>` +
                `<td title="${esc(it.time)} · ${esc(it.reason)}">${esc(it.file)}${it.note ? `<br><b>${esc(it.note)}</b>` : ""}</td>` +
                `<td>${ch.length ? `<details><summary>${ch.length} đổi</summary>${ch.map(esc).join("<br>")}</details>` : "–"}</td></tr>`;
        }).join("") + "</tbody></table>" : `<p class="v4-trong">chưa có file cấu hình</p>`;
        for (const tr of box.querySelectorAll("tr[data-f]")) {
            tr.onclick = (e) => {
                const rb = tr.querySelector("input");
                if (rb && e.target !== rb) rb.checked = true;
                sel = tr.dataset.f;
                if (cho && cho.file !== sel) huyCho();
                for (const r of box.querySelectorAll("tr")) r.classList.toggle("sel", r === tr);
                if (o.onSelect) o.onSelect(sel);
            };
        }
    }

    el("v4l2-save").addEventListener("click", async () => {
        say("đang lưu…");
        const j = await post("/api/v4l2/save", { note: el("v4l2-note").value });
        if (!j.ok) { say(j.error, true); return; }
        say(`đã lưu ${j.file} (${j.n_ctrl} control)`);
        el("v4l2-note").value = "";
        sel = j.file;
        huyCho();
        loadList();
    });

    async function ghi(f) {
        const out = el("v4l2-apply-out");
        clearTimeout(cho.timer);
        ghiDang = true; nut.disabled = true;                          // khoá trong lúc ghi: không ghi hai lần
        nhac = ""; say("đang ghi vào camera…");
        try {
            const j = await post("/api/v4l2/apply", { file: f, confirm: true });
            if (!j.ok) { say(j.error, true); return; }
            const bad = j.compare.filter((c) => !c.ok);
            say(bad.length ? `ghi xong: ${bad.length} control LỆCH` : "ghi xong: tất cả control khớp", bad.length > 0);
            out.innerHTML = (j.read_error ? `<p class="err">không đọc lại được: ${esc(j.read_error)}</p>` : "") +
                bad.map((c) => `<div class="err">${esc(c.name)}: ghi ${esc(c.want)}, đọc lại ${esc(c.got)}</div>`).join("");
            loadCtrls(true);
            loadList();
        } catch (e) {
            say(`lỗi khi ghi: ${e}`, true);
        } finally {
            huyCho();
            ghiDang = false; nut.disabled = khoaNow;
        }
    }

    nut.addEventListener("click", async () => {
        if (ghiDang) return;
        const f = sel, out = el("v4l2-apply-out");
        if (cho && cho.file === f) { await ghi(f); return; }          // bấm lần 2 (cùng file)
        huyCho();
        out.innerHTML = "";
        if (!f) { say("Chọn 1 file trước.", true); return; }
        say("");
        let p;
        try { p = await get("/api/v4l2/plan?file=" + encodeURIComponent(f)); }
        catch (e) { say(`không lấy được kế hoạch ghi: ${e}`, true); return; }
        if (p.error) { say(p.error, true); return; }
        if (!p.plan.length) { say("file không có control nào được phép ghi", true); return; }
        if (f !== sel || khoaNow) return;                             // đổi file / bị khoá trong lúc chờ plan
        huyCho();
        nut.textContent = CHU + "?";
        nut.title = `Sẽ ghi: ${p.plan.map((q) => `${q.name}=${q.value}`).join(", ")}` +
            (p.skip.length ? `\nBỏ qua: ${p.skip.map((q) => `${q.name} (${q.reason})`).join("; ")}` : "");
        if (nut.classList) nut.classList.add("v4-cho");
        nhac = `Bấm lần nữa để ghi ${p.plan.length} control từ ${f}`;
        say(nhac);
        cho = { file: f, timer: setTimeout(huyCho, CHO_MS) };
    });

    // Chỉ đọc lại định kỳ khi bảng đang hiện (đổi từ nơi khác, khoá / mở khoá theo lộ trình).
    const visible = o.visible || (() => true);
    setInterval(() => { if (visible()) loadCtrls(false); }, 2000);

    const refresh = () => { loadCtrls(false); loadList(); };
    // chế độ "Agent tự chỉnh" (v4l2agent.js): thanh trượt / ô số chỉ để xem; máy chủ cũng từ chối ghi (409)
    const datChiDoc = (v) => { if (chiDoc !== !!v) { chiDoc = !!v; huyCho(); loadCtrls(true); } };
    return { refresh, loadCtrls, loadList, write, show, datChiDoc };
}
