// Dòng số liệu dưới ảnh (1.8.2) – THUẦN, không DOM (test được bằng V8). Mỗi mục: {t: chữ ngắn, tip: giải thích}.
"use strict";
function statLine(j, info) {
  const so = (v, d) => (v === null || v === undefined ? "–" : Number(v).toFixed(d));
  const pct = (v) => (100 * v).toFixed(1) + " %";
  const cu = j.stale ? " (cũ)" : "";
  const calib = String(info.calib || "?").replace(/^run_(\d{6})_\d+$/, "$1");
  const may = [
    { t: `hiển thị ${j.fps_disp} fps`, tip: "số khung hiển thị mỗi giây" },
    { t: `giải ${j.fps_pose} fps`, tip: "số lần giải tư thế mỗi giây" },
    { t: `tuổi tư thế ${j.pose_age_ms} ms${cu}`, tip: "tuổi của kết quả tư thế so với khung đang hiển thị; (cũ) = quá hạn, overlay vẽ xám" },
    { t: `trễ ${j.proc_ms} ms`, tip: "độ trễ xử lý khung hiển thị" },
    { t: `RAM ${j.ram_mb} MB`, tip: `RAM của Agvtag; máy còn trống ${j.avail_mb} MB` },
    { t: `CPU ${so(j.cpu_pct, 0)} % · Pi ${so(j.cpu_sys, 0)} %`, tip: "CPU của Agvtag (theo 1 nhân, như top) · CPU cả Pi" },
    { t: `calib ${calib}`, tip: `hiệu chuẩn camera ${info.calib || "?"}` },
  ];
  const d = j.diag;
  if (!d) return { may, anh: ["cháy –", "tối –", "sáng TB –", "tâm ảnh –"].map((t) => ({ t, tip: "" })), tag: [{ t: "chưa có kết quả tư thế", tip: "" }] };
  const ex = d.exposure;
  const anh = [
    { t: `cháy ${pct(ex.sat)}`, tip: "tỉ lệ điểm ảnh cháy trắng toàn khung" },
    { t: `tối ${pct(ex.dark)}`, tip: "tỉ lệ điểm ảnh tối đen toàn khung" },
    { t: `sáng TB ${so(ex.mean, 0)}`, tip: "độ sáng trung bình toàn khung (0..255)" },
  ];
  const tags = [];
  anh.push({ t: d.principal ? `tâm ảnh (${so(d.principal[0], 1)}, ${so(d.principal[1], 1)})` : "tâm ảnh –", tip: "điểm chính (cx, cy) của camera đã khử méo, px" });
  for (const tag of d.tags) {
    let s = `ID${tag.id}`;
    if (tag.dx_px !== null && tag.dx_px !== undefined) s += ` lệch (${so(tag.dx_px, 0)}, ${so(tag.dy_px, 0)}) px`;
    if (tag.centered) s += " giữa ảnh";
    if (!tag.accepted) {
      s += ` loại: ${tag.reason_short}`;
      if (tag.reject === "margin") s += ` ${so(tag.margin, 0)}`;
    }
    if (tag.region && tag.region.warn) s += ` (${tag.region.warn})`;
    tags.push({ t: s, tip: "độ lệch (dx, dy) từ tâm tag tới tâm ảnh" + (tag.accepted ? "" : `; lý do loại: ${tag.reason || tag.reason_short}`) });
  }
  if ((d.predicted || []).length)
    tags.push({ t: "dự kiến " + d.predicted.map((p) => `ID${p.id}`).join(", "), tip: "tag phải thấy được tại Vị trí xe THẬT đã nhập" });
  return { may, anh, tag: tags.length ? tags : [{ t: "không thấy tag nào", tip: "" }] };
}
