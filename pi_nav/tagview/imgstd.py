# -*- coding: utf-8 -*-
"""Bảng TIÊU CHUẨN ảnh cho AprilTag + luật GỢI Ý chỉnh camera (chỉ là chữ – trang không bao giờ ghi v4l2).

Ngưỡng do người dùng chốt 2026-11-18. Đơn vị tỉ lệ: 0..1.
"""
import re

SAT_OK, SAT_MAX = 0.05, 0.10          # cháy trắng (>= 250): < 5 % đạt; 5..10 % / > 10 % chỉ để phân nhánh gợi ý
DARK_OK = 0.05                        # tối đen (<= 5): < 5 %
CONTRAST_MIN = 100                    # tương phản vùng tag (p95 − p5): >= 100
MEAN_RANGE = (120, 180)               # độ sáng TB
P99_MAX = 250                         # p99 < 250
RES = (640, 480)                      # độ phân giải cố định (intrinsic chỉ chuẩn ở đây)
FOCUS_ZOOM_RE = re.compile(r"focus|zoom", re.I)
# Chặn gợi ý nguy hiểm (người dùng chốt 2026-11-18): KHÔNG gợi ý "tăng exposure" khi ảnh đã gần bão hoà
GUARD_P99 = 245                       # p99 toàn khung >= mức này
GUARD_SAT = 0.05                      # hoặc cháy trắng TOÀN KHUNG >= 5 %
TXT_DARK_BG = "toi o nen, khong phai o tag - khong can tang exposure"
TXT_OK = "DAT CHUAN - khong can chinh them"
MARGIN_MIN = 50                       # decision_margin tag xấu nhất (tiêu chuẩn ẢNH; bộ lọc localize vẫn là min_margin)

OK, WARN, BAD, NA = "ok", "warn", "bad", "na"


def _known(diag):
    """Tag PHÁT HIỆN được và có trong bảng tag (bỏ ID lạ)."""
    return [t for t in (diag.get("tags") or []) if t.get("known", True)]


def tag_contrast(diag):
    """Tương phản vùng tag NHỎ NHẤT trong bảng tag (tag xấu nhất quyết định); không có tag thì lấy vùng tag dự kiến."""
    for vals, key in (([t["region"]["contrast"] for t in _known(diag) if t.get("region")], "tags"),
                      ([t["region"]["contrast"] for t in (diag.get("predicted") or []) if t.get("region")], "predicted")):
        if vals:
            return float(min(vals)), key
    return None, None


def tag_exposure(diag):
    """Tag xấu nhất trong các tag PHÁT HIỆN được -> {sat (vùng tag, lớn nhất), margin (nhỏ nhất), n} hoặc None.
    Không có trường 'tối đen vùng tag': ô đen của tag BẮT BUỘC đen, đo % điểm tối trong vùng tag là vô nghĩa."""
    tags = _known(diag)
    if not tags:
        return None
    regs = [t["region"] for t in tags if t.get("region")]
    margins = [t["margin"] for t in tags if t.get("margin") is not None]
    return {"sat": max((r["sat"] for r in regs), default=0.0), "margin": min(margins) if margins else None,
            "n": len(tags)}


def focus_zoom_state(controls, baseline):
    """controls / baseline: {tên: {'value': ...}} -> (trạng thái, chữ). baseline = snapshot cũ nhất có focus/zoom."""
    names = sorted(n for n in (controls or {}) if FOCUS_ZOOM_RE.search(n))
    if controls is None:
        return NA, "chưa đọc được v4l2"
    if not names:
        return OK, "camera không có control focus/zoom"
    if not baseline:
        return OK, "chưa có snapshot gốc – lấy giá trị hiện tại làm gốc"
    changed = [f"{n}: {baseline[n]['value']} -> {controls[n]['value']}" for n in names
               if n in baseline and baseline[n].get("value") != controls[n].get("value")]
    if changed:
        return BAD, "ĐÃ ĐỔI " + "; ".join(changed) + " – mất hiệu chuẩn intrinsic, trả về giá trị cũ"
    return OK, ", ".join(f"{n}={controls[n]['value']}" for n in names) + " (không đổi)"


def evaluate(stats, contrast, size, fz=(NA, ""), tag_ex=None):
    """stats: {sat, dark, mean, p99} TOÀN KHUNG; contrast: số hoặc None; size: (w, h); fz: focus_zoom_state;
    tag_ex: tag_exposure() hoặc None.
    Kết luận (người dùng chốt 2026-11-18, lần 3):
      - CÓ tag: ĐẠT khi tag xấu nhất margin >= 50 VÀ tương phản vùng tag >= 100 VÀ cháy vùng tag < 5 %;
      - KHÔNG tag: cháy toàn khung < 5 %, tối toàn khung < 5 %, p99 < 250 ("chưa có tag - chấm theo toàn khung");
      - luôn tính: độ phân giải, focus / zoom.
    Các dòng còn lại (tối đen toàn khung khi có tag, độ sáng TB, ...) chỉ THAM KHẢO (counts = False).
    -> (dòng {key, name, rule, note, current, status, counts}, tổng_đạt)."""
    rows = []
    has_tag = tag_ex is not None

    def add(key, name, rule, note, cur, st, counts):
        rows.append({"key": key, "name": name, "rule": rule, "note": note, "current": cur, "status": st,
                     "counts": bool(counts)})

    mg = tag_ex.get("margin") if has_tag else None
    add("margin", "margin (tag xấu nhất)", f"≥ {MARGIN_MIN}", "decision_margin của detector",
        "không có tag" if mg is None else f"{mg:.1f}", NA if mg is None else OK if mg >= MARGIN_MIN else BAD, has_tag)
    add("contrast", "tương phản vùng tag", f"≥ {CONTRAST_MIN}",
        "tag xấu nhất (p95 − p5)" if has_tag else "chưa có tag – vùng dự kiến nếu đã nhập vị trí xe",
        "không có tag" if contrast is None else f"{contrast:.0f}",
        NA if contrast is None else OK if contrast >= CONTRAST_MIN else BAD, has_tag)
    if has_tag:
        s = tag_ex["sat"]
        add("sat", "cháy trắng (≥250) – vùng tag", f"< {SAT_OK * 100:.0f} %", "cháy = mất cạnh tag",
            f"{100 * s:.1f} % (toàn khung {100 * stats['sat']:.1f} % – tham khảo)", OK if s < SAT_OK else BAD, True)
        add("dark", "tối đen (≤5) – toàn khung", f"< {DARK_OK * 100:.0f} %", "THAM KHẢO – nền tối không ảnh hưởng tag",
            f"{100 * stats['dark']:.1f} %", OK if stats["dark"] < DARK_OK else BAD, False)
    else:
        nt = " (chưa có tag - chấm theo toàn khung)"
        add("sat", "cháy trắng (≥250) – toàn khung", f"< {SAT_OK * 100:.0f} %", "cháy = mất cạnh tag",
            f"{100 * stats['sat']:.1f} %" + nt, OK if stats["sat"] < SAT_OK else BAD, True)
        add("dark", "tối đen (≤5) – toàn khung", f"< {DARK_OK * 100:.0f} %", "tag lẫn nền",
            f"{100 * stats['dark']:.1f} %" + nt, OK if stats["dark"] < DARK_OK else BAD, True)
    m = stats["mean"]
    add("mean", "độ sáng TB", f"{MEAN_RANGE[0]} – {MEAN_RANGE[1]}", "THAM KHẢO", f"{m:.0f}",
        OK if MEAN_RANGE[0] <= m <= MEAN_RANGE[1] else BAD, False)
    p = stats["p99"]
    add("p99", "p99 – toàn khung", f"< {P99_MAX}", "THAM KHẢO khi có tag" if has_tag else "≥ 250 là gần bão hoà",
        f"{p:.0f}", OK if p < P99_MAX else BAD, not has_tag)
    add("res", "độ phân giải", f"{RES[0]}x{RES[1]} cố định", "intrinsic chỉ chuẩn ở res này",
        "?" if size is None else f"{size[0]}x{size[1]}", NA if size is None else OK if tuple(size) == RES else BAD, True)
    add("focus_zoom", "focus / zoom", "KHÔNG đổi", "đổi = mất hiệu chuẩn intrinsic", fz[1], fz[0], True)
    passed = all(r["status"] == OK for r in rows if r["counts"])
    return rows, passed


def suggest(stats, contrast, rows=None, tag_ex=None):
    """Luật gợi ý (người dùng chốt 2026-11-18) trên thống kê ảnh HIỆN TẠI -> danh sách câu (không dấu như đề bài).
    Có tag và ảnh ĐẠT -> chỉ "DAT CHUAN" (dù nền tối). Có tag: cháy lấy theo vùng tag. Không bao giờ gợi ý tăng
    exposure khi p99 toàn khung >= GUARD_P99 hoặc cháy toàn khung >= GUARD_SAT."""
    if rows is None:
        rows = evaluate(stats, contrast, RES, (OK, ""), tag_ex)[0]
    passed = all(r["status"] == OK for r in rows if r.get("counts", True))
    if tag_ex is not None and passed:
        return [TXT_OK]
    s = tag_ex["sat"] if tag_ex is not None else stats["sat"]
    d, p = stats["dark"], stats["p99"]
    out = []
    if s > SAT_MAX:
        out.append("chay trang > 10% -> giam exposure")
    elif s >= SAT_OK:
        out.append("chay trang 5-10% -> giam exposure nhe")
    if d > DARK_OK and s < 0.02:
        if p >= GUARD_P99 or stats["sat"] >= GUARD_SAT:
            out.append(TXT_DARK_BG)
        else:
            out.append("toi den > 5% va chay < 2% -> tang exposure")
    if contrast is not None and contrast < CONTRAST_MIN:
        if s < SAT_OK:
            out.append("tuong phan vung tag < 100 va chay < 5% -> tang gain tung nac nho")
        else:
            out.append("tuong phan < 100 va chay >= 5% -> giam exposure truoc, dung tang gain")
    if p >= P99_MAX:
        out.append("p99 >= 250 -> van con bao hoa, giam exposure")
    if not out:
        bad = [r["name"] for r in rows if r.get("counts", True) and r["status"] != OK]
        out.append(TXT_OK if not bad else
                   "chua dat: " + ", ".join(bad) + " (khong co luat goi y cho truong hop nay)")
    return out
