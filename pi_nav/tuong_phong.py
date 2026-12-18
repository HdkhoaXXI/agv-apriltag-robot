"""PHÒNG của "bản đồ đang dùng" (bản 2.0.0) – dùng chung cho pi_map, tagview, plan_calib_poses.

* ``tuong``     = TƯỜNG, đa giác [[x, y], ...] mm: vẽ, cắt nón camera, cảnh báo sát tường, ghi ``room_*``.
* ``khung_chay`` = DIỆN TÍCH CHẠY, **đa giác vuông** [[x, y], ...] mm (chỉ cạnh ngang / dọc, ghép nhiều hình
  chữ nhật): lưới lập đường phía Pi (lap_duong, mô phỏng). Chạy THẬT chỉ khi bằng khung firmware (config.h) –
  firmware không đổi. Dạng chữ nhật (dict ``x_min_mm``… của bản 2.0.0) vẫn đọc được, tự thành 4 đỉnh.

Ô dùng MỘT lưới chung gốc firmware: tâm ô x = 250i − 1385, y = 250j − 875. Mép khung nằm đúng bước 250 so với
MỘT trong hai mép mặc định cùng trục (``_buoc_ok``) nên đổi khung thì mốc cũ (i, j) vẫn trỏ đúng chỗ trên sàn.

Bản đồ người dùng ở ~/agv_maps/<tên>.json; tên bản đang dùng ở ~/agv_maps/ban_do_dang_dung (không đuôi .json để
không lẫn vào danh sách). Chỉ pi_map ghi; nơi khác chỉ đọc. Chưa chọn / mất tệp / sai dữ liệu -> mặc định.
"""
import json
import math
import os
import re
from pathlib import Path

_CONFIG_H = Path(__file__).resolve().parent.parent / "ESP32_AGV" / "include" / "config.h"


def hang_so_fw(ten: str) -> int:
    """Hằng số nguyên đọc thẳng từ config.h của firmware (`#define X n` / `constexpr int X = n;`): web không
    giữ bản chép tay. Không đọc được -> lỗi ngay lúc nạp, không đoán."""
    m = re.search(r"^(?:#define[ \t]+%s[ \t]+|constexpr[ \t]+int[ \t]+%s[ \t]*=[ \t]*)(\d+)\b" % (ten, ten),
                  _CONFIG_H.read_text(encoding="utf-8"), re.M)
    if not m:
        raise ValueError("khong thay hang so %s trong %s" % (ten, _CONFIG_H))
    return int(m.group(1))


LUOI_X0, LUOI_Y0, O_MM = -1510, -1000, 250       # gốc lưới = firmware (config.h)
LE_MM, QUAY_MM = 200, 350                        # MAP_MARGIN_MM, MAP_TURN_CLEAR_MM
O_TOI_DA = hang_so_fw("MAX_GRID")                # đọc từ config.h
KHUNG_KHOA = ("x_min_mm", "x_max_mm", "y_min_mm", "y_max_mm")
KHUNG_FW = {"x_min_mm": -1510, "x_max_mm": 1355, "y_min_mm": -1000, "y_max_mm": 1200}
KHUNG_GOC_TOI_DA = 60                            # đỉnh tối đa của đa giác diện tích chạy
TUONG_MAC_DINH = [[-1522, -1577], [1355, -1577], [1355, 1805], [-1522, 1805]]
GOC_TOI_DA = 40
MAC_DINH = "default.json"
TEP_DUNG = "ban_do_dang_dung"
THU_MUC = Path.home() / "agv_maps"


def _mm(v):
    return type(v) is int and -100000 <= v <= 100000


# ---------------------------------------------------------------- đa giác tường
def _huong(p, q, r):
    v = (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    return (v > 0) - (v < 0)


def _tren(p, a, b):
    return min(a[0], b[0]) <= p[0] <= max(a[0], b[0]) and min(a[1], b[1]) <= p[1] <= max(a[1], b[1])


def _cham(a, b, c, d):
    """Hai đoạn có điểm chung (kể cả chạm đầu)."""
    h1, h2, h3, h4 = _huong(a, b, c), _huong(a, b, d), _huong(c, d, a), _huong(c, d, b)
    if h1 * h2 < 0 and h3 * h4 < 0:
        return True
    return any(h == 0 and _tren(p, u, v) for h, p, u, v in ((h1, c, a, b), (h2, d, a, b), (h3, a, c, d), (h4, b, c, d)))


def canh(pts):
    return [(pts[k], pts[(k + 1) % len(pts)]) for k in range(len(pts))]


def tu_cat(pts):
    """Đa giác tự cắt / chạm chính nó, có cạnh dài 0 hoặc diện tích 0."""
    n, cc = len(pts), canh(pts)
    if any(a == b for a, b in cc) or sum(a[0] * b[1] - a[1] * b[0] for a, b in cc) == 0:
        return True
    for k in range(n):
        a, b = cc[k]
        c = cc[(k + 1) % n][1]
        if _huong(a, b, c) == 0 and (a[0] - b[0]) * (c[0] - b[0]) + (a[1] - b[1]) * (c[1] - b[1]) > 0:
            return True                                              # cạnh kề gập ngược lên nhau
        for m in range(k + 2, n):
            if not (k == 0 and m == n - 1) and _cham(a, b, *cc[m]):
                return True
    return False


def chu_nhat(k):
    x0, x1, y0, y1 = (k[t] for t in KHUNG_KHOA)
    return [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]


def check_walls(d):
    """Đa giác tường hợp lệ (list [x, y] mm nguyên) hoặc None. Nhận cả dạng 4 tường cũ (bản 1.8.5)."""
    if isinstance(d, dict):
        if not (all(_mm(d.get(k)) for k in KHUNG_KHOA) and d["x_min_mm"] < d["x_max_mm"]
                and d["y_min_mm"] < d["y_max_mm"]):
            return None
        return chu_nhat(d)
    if not (isinstance(d, list) and 3 <= len(d) <= GOC_TOI_DA
            and all(isinstance(p, (list, tuple)) and len(p) == 2 and _mm(p[0]) and _mm(p[1]) for p in d)):
        return None
    pts = [[p[0], p[1]] for p in d]
    return None if tu_cat(pts) else pts


def bbox(pts):
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return {"x_min_mm": min(xs), "x_max_mm": max(xs), "y_min_mm": min(ys), "y_max_mm": max(ys)}


def trong(pts, x, y):
    ra = False
    for a, b in canh(pts):
        if (a[1] > y) != (b[1] > y) and x < a[0] + (y - a[1]) * (b[0] - a[0]) / (b[1] - a[1]):
            ra = not ra
    return ra


def cach_tuong(pts, x, y):
    """{"x"|"y"|"": khoảng cách mm tới cạnh gần nhất cùng loại; ÂM nếu điểm nằm ngoài đa giác}.
    "x" = tường vuông góc trục x (x không đổi), "y" tương tự, "" = tường xiên."""
    dau = 1 if trong(pts, x, y) else -1
    ra = {}
    for (ax, ay), (bx, by) in canh(pts):
        dx, dy = bx - ax, by - ay
        t = max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy) / float(dx * dx + dy * dy)))
        d = dau * math.hypot(x - ax - t * dx, y - ay - t * dy)
        nhan = "x" if dx == 0 else ("y" if dy == 0 else "")
        if nhan not in ra or abs(d) < abs(ra[nhan]):
            ra[nhan] = d
    return ra


# ---------------------------------------------------------------- diện tích chạy (đa giác vuông)
def _dg(khung):
    """Khung ở dạng đa giác; nhận cả chữ nhật dict của bản 2.0.0."""
    return chu_nhat(khung) if isinstance(khung, dict) else [[p[0], p[1]] for p in khung]


def bao(khung):
    """Khung bao (dict 4 khoá) của một diện tích chạy."""
    return bbox(_dg(khung))


def tam_o(i, j):
    return (LUOI_X0 + O_MM * i + O_MM // 2, LUOI_Y0 + O_MM * j + O_MM // 2)


def _cach_doan2(x, y, a, b):
    """Bình phương khoảng cách từ (x, y) tới đoạn a-b. Đoạn song song trục -> số đúng, không sai số."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    d2 = dx * dx + dy * dy
    t = (x - a[0]) * dx + (y - a[1]) * dy
    if d2 == 0 or t <= 0:
        return (x - a[0]) ** 2 + (y - a[1]) ** 2
    if t >= d2:
        return (x - b[0]) ** 2 + (y - b[1]) ** 2
    n = (x - a[0]) * dy - (y - a[1]) * dx
    return n * n / float(d2)


def cach_bien2(pts, x, y):
    """Bình phương khoảng cách từ điểm tới MÉP khung (không xét trong / ngoài)."""
    return min(_cach_doan2(x, y, a, b) for a, b in canh(pts))


def _buoc_ok(v, lo, hi):
    """Mép nằm đúng bước 250 so với mép mặc định cùng trục (mép trái HOẶC mép phải)."""
    return (v - lo) % O_MM == 0 or (v - hi) % O_MM == 0


def vuong(pts):
    """Đa giác CHỈ gồm cạnh ngang / dọc, so le, cạnh nào cũng dài > 0, mép đúng bước 250 của khung firmware."""
    n = len(pts)
    if n < 4 or n % 2:
        return False
    cc = canh(pts)
    truoc = None
    for a, b in cc:
        doc, ngang = a[0] == b[0], a[1] == b[1]
        if doc == ngang:                                    # cạnh dài 0, hoặc cạnh chéo
            return False
        if truoc is not None and truoc == doc:              # hai cạnh kề cùng phương
            return False
        truoc = doc
        if doc and not _buoc_ok(a[0], KHUNG_FW["x_min_mm"], KHUNG_FW["x_max_mm"]):
            return False
        if ngang and not _buoc_ok(a[1], KHUNG_FW["y_min_mm"], KHUNG_FW["y_max_mm"]):
            return False
    return truoc != (cc[0][0][0] == cc[0][1][0])             # cạnh cuối và cạnh đầu cũng phải khác phương


def gop(pts):
    """Bỏ đỉnh nằm giữa hai cạnh cùng phương cùng chiều (giữ chỗ gập ngược để `tu_cat` còn bắt được)."""
    ra = []
    for k in range(len(pts)):
        a, b, c = pts[k - 1], pts[k], pts[(k + 1) % len(pts)]
        if _huong(a, b, c) != 0 or (a[0] - b[0]) * (c[0] - b[0]) + (a[1] - b[1]) * (c[1] - b[1]) > 0:
            ra.append([b[0], b[1]])
    return ra


def chuan(pts):
    """Dạng chuẩn: ngược chiều kim đồng hồ, đỉnh đầu = thấp nhất rồi trái nhất (so sánh khung bằng == được)."""
    pts = [[p[0], p[1]] for p in pts]
    if sum(a[0] * b[1] - a[1] * b[0] for a, b in canh(pts)) < 0:
        pts = pts[::-1]
    k = min(range(len(pts)), key=lambda t: (pts[t][1], pts[t][0]))
    return pts[k:] + pts[:k]


def rect_chia(pts):
    """Chia đa giác vuông thành các hình chữ nhật rời nhau (cột theo x) – ghép lại đúng bằng đa giác."""
    xs = sorted({p[0] for p in pts})
    ra = []
    for x0, x1 in zip(xs, xs[1:]):
        xm = (x0 + x1) / 2.0
        ys = sorted(a[1] for a, b in canh(pts) if a[1] == b[1] and min(a[0], b[0]) < xm < max(a[0], b[0]))
        ra += [{"x_min_mm": x0, "x_max_mm": x1, "y_min_mm": y0, "y_max_mm": y1}
               for y0, y1 in zip(ys[::2], ys[1::2])]
    return ra


def hinh_cam(khung):
    """Phần KHÔNG chạy được = khung bao trừ đa giác, chia thành hình chữ nhật rời nhau (x tăng dần).

    Đây đúng là `MAP_OBST_MM[]` mà firmware nhận (`config_room.h`): cách chia phải là MỘT và chỉ một,
    vì phép chặn ô của firmware (`gridHitsObstacle` / `mapRectHit`) xét TỪNG hình chữ nhật."""
    pts = _dg(khung)
    b = bbox(pts)
    xs = sorted({p[0] for p in pts})
    cot = []
    for x0, x1 in zip(xs, xs[1:]):
        xm = (x0 + x1) / 2.0
        ys = sorted(a[1] for a, q in canh(pts) if a[1] == q[1] and min(a[0], q[0]) < xm < max(a[0], q[0]))
        ho, y = [], b["y_min_mm"]
        for ya, yb in zip(ys[::2], ys[1::2]):
            if ya > y:
                ho.append((y, ya))
            y = max(y, yb)
        if y < b["y_max_mm"]:
            ho.append((y, b["y_max_mm"]))
        cot.append((x0, x1, ho))
    ra = []
    for x0, x1, ho in cot:                                  # gộp cột liền nhau có cùng các lỗ
        if ra and ra[-1][1] == x0 and ra[-1][2] == ho:
            ra[-1] = (ra[-1][0], x1, ho)
        else:
            ra.append((x0, x1, list(ho)))
    return [{"x_min_mm": x0, "x_max_mm": x1, "y_min_mm": ya, "y_max_mm": yb}
            for x0, x1, ho in ra for ya, yb in ho]


def _cham_hinh(r, x, y, le):
    """mapRectHit (map_bounds.h): điểm nằm TRONG hình chữ nhật đã nới `le` mm (bất đẳng thức NGẶT)."""
    return (r["x_min_mm"] - le < x < r["x_max_mm"] + le
            and r["y_min_mm"] - le < y < r["y_max_mm"] + le)


def _o_cham_hinh(r, i, j, le):
    """gridHitsObstacle (grid.h): Ô (cả ô, không chỉ tâm) giao hình chữ nhật đã nới `le` mm."""
    x0, y0 = LUOI_X0 + i * O_MM, LUOI_Y0 + j * O_MM
    return (x0 < r["x_max_mm"] + le and x0 + O_MM > r["x_min_mm"] - le
            and y0 < r["y_max_mm"] + le and y0 + O_MM > r["y_min_mm"] - le)


def o_lap(khung):
    """TẬP ô lập đường được – ĐÚNG phép kiểm `gridPlanOk()` của firmware trên chính khung này.

    Ô nằm trọn trong khung bao; ô KHÔNG giao hình cấm đã nới LE_MM; tâm ô cách cả 4 mép khung bao
    >= QUAY_MM và không nằm trong hình cấm đã nới QUAY_MM (phép HỘP, y như `mapRectHit`)."""
    pts = _dg(khung)
    b, hh, ra = bbox(pts), hinh_cam(khung), set()
    i0, j0 = (b["x_min_mm"] - LUOI_X0) // O_MM, (b["y_min_mm"] - LUOI_Y0) // O_MM
    nx, ny = (b["x_max_mm"] - b["x_min_mm"]) // O_MM, (b["y_max_mm"] - b["y_min_mm"]) // O_MM
    for i in range(i0, i0 + nx):
        for j in range(j0, j0 + ny):
            x, y = tam_o(i, j)
            if not (b["x_min_mm"] + QUAY_MM <= x <= b["x_max_mm"] - QUAY_MM
                    and b["y_min_mm"] + QUAY_MM <= y <= b["y_max_mm"] - QUAY_MM):
                continue
            if any(_o_cham_hinh(r, i, j, LE_MM) or _cham_hinh(r, x, y, QUAY_MM) for r in hh):
                continue
            ra.add((i, j))
    return frozenset(ra)


def lien_thong(o):
    """Tập ô liền khối theo 4 hướng."""
    if not o:
        return False
    dau = next(iter(o))
    tham, hang = {dau}, [dau]
    while hang:
        i, j = hang.pop()
        for n in ((i + 1, j), (i - 1, j), (i, j + 1), (i, j - 1)):
            if n in o and n not in tham:
                tham.add(n)
                hang.append(n)
    return len(tham) == len(o)


def nam_trong(khung, tuong):
    """Chữ nhật nằm trong đa giác (được chạm cạnh): không cạnh tường nào đi vào lòng khung, và tâm khung ở trong."""
    x0, x1, y0, y1 = (khung[k] for k in KHUNG_KHOA)
    for (ax, ay), (bx, by) in canh(tuong):
        t0, t1 = 0.0, 1.0                                     # Liang–Barsky với khung thu vào 0,5 mm
        for p, q in ((-(bx - ax), ax - x0 - 0.5), (bx - ax, x1 - 0.5 - ax),
                     (-(by - ay), ay - y0 - 0.5), (by - ay, y1 - 0.5 - ay)):
            if p == 0:
                if q < 0:
                    t0, t1 = 1.0, 0.0
            elif p < 0:
                t0 = max(t0, q / p)
            else:
                t1 = min(t1, q / p)
        if t0 < t1:
            return False
    return trong(tuong, (x0 + x1) / 2.0, (y0 + y1) / 2.0)


def khung_trong_tuong(khung, tuong):
    """Đa giác khung nằm trong đa giác tường: từng hình chữ nhật của `rect_chia` đều nằm trong."""
    rr = rect_chia(_dg(khung))
    return bool(rr) and all(nam_trong(r, tuong) for r in rr)


def trong_khung(khung, x, y):
    """Điểm nằm trong khung chạy, kể cả nằm đúng trên mép."""
    pts = _dg(khung)
    return trong(pts, x, y) or any(_huong(a, b, (x, y)) == 0 and _tren((x, y), a, b) for a, b in canh(pts))


def check_khung(k, tuong=None):
    """Diện tích chạy hợp lệ (đa giác vuông dạng CHUẨN) hoặc None.

    Luật: chỉ cạnh ngang / dọc, mép đúng bước 250 của khung firmware, không tự cắt, khung bao <= 12 x 12 ô,
    còn ít nhất một ô lập đường được và các ô đó LIỀN KHỐI; có `tuong` thì phải nằm trong tường."""
    if isinstance(k, dict):
        if not (all(_mm(k.get(t)) for t in KHUNG_KHOA) and k["x_min_mm"] < k["x_max_mm"]
                and k["y_min_mm"] < k["y_max_mm"]):
            return None
        pts = chu_nhat(k)
    elif (isinstance(k, list) and 4 <= len(k) <= KHUNG_GOC_TOI_DA
          and all(isinstance(p, (list, tuple)) and len(p) == 2 and _mm(p[0]) and _mm(p[1]) for p in k)):
        pts = [[p[0], p[1]] for p in k]
    else:
        return None
    if not vuong(pts) or tu_cat(pts):
        return None
    b = bbox(pts)
    if not all(0 < (b[hi] - b[lo]) // O_MM <= O_TOI_DA for lo, hi in (KHUNG_KHOA[:2], KHUNG_KHOA[2:])):
        return None
    # MÉP NHỎ NHẤT phải đúng bội 250 của mép nhỏ nhất khung MẶC ĐỊNH.
    # Lý do: firmware đánh số ô và tính TÂM ô từ mép của CHÍNH PHÒNG ĐANG NẠP
    # (`grid.h` gridFromMm / gridCenterMm dùng MAP_X_MIN_MM = ROOM_X_MIN_MM), còn pi_map dùng gốc lưới
    # CỐ ĐỊNH (LUOI_X0, LUOI_Y0). Hai bên lệch k = (mép phòng − mép mặc định) / 250 ô.
    # Luật này KHÔNG làm chỉ số ô hai bên bằng nhau (chúng lệch đúng k ô) – nó bảo đảm k là SỐ NGUYÊN,
    # tức TẬP TÂM Ô theo mm của hai bên trùng nhau. Đó mới là thứ `GOTO <x_mm> <y_mm>` cần.
    # Chỗ nào trao đổi CHỈ SỐ ô với xe (`$EVT,NODE,idx,i,j`) phải tự bù k – xem `lech_o()`.
    if ((b["x_min_mm"] - KHUNG_FW["x_min_mm"]) % O_MM or (b["y_min_mm"] - KHUNG_FW["y_min_mm"]) % O_MM):
        return None
    o = o_lap(pts)
    if not o or not lien_thong(o):
        return None
    if tuong is not None and not khung_trong_tuong(pts, tuong):
        return None
    return chuan(pts)


def lech_o(khung):
    """(di, dj): chỉ số ô của FIRMWARE cộng bấy nhiêu thì ra chỉ số ô của pi_map.

    Firmware đếm ô từ mép khung của chính phòng đang nạp, pi_map đếm từ gốc lưới cố định
    (LUOI_X0, LUOI_Y0). `check_khung` đã bảo đảm hiệu hai mép chia hết 250 nên đây là số nguyên."""
    b = bao(khung)
    return ((b["x_min_mm"] - LUOI_X0) // O_MM, (b["y_min_mm"] - LUOI_Y0) // O_MM)


def la_khung_fw(khung):
    return chuan(_dg(khung)) == chu_nhat(KHUNG_FW)


# ---------------------------------------------------------------- bản đồ đang dùng
def ten_dang_dung(thu_muc=None) -> str:
    """Tên tệp bản đồ đang dùng; MAC_DINH nếu chưa chọn hoặc tệp không còn."""
    d = Path(thu_muc or THU_MUC)
    try:
        ten = (d / TEP_DUNG).read_text(encoding="utf-8").strip()
    except (OSError, UnicodeError):
        return MAC_DINH
    if not ten.endswith(".json") or os.path.basename(ten) != ten or not (d / ten).is_file():
        return MAC_DINH
    return ten


def dat_dang_dung(ten: str, thu_muc=None) -> None:
    d = Path(thu_muc or THU_MUC)
    d.mkdir(parents=True, exist_ok=True)
    tam = d / (TEP_DUNG + ".tmp")
    tam.write_text(ten + "\n", encoding="utf-8")
    os.replace(tam, d / TEP_DUNG)


def _doc_dang_dung(thu_muc):
    d = Path(thu_muc or THU_MUC)
    ten = ten_dang_dung(d)
    if ten == MAC_DINH:
        return {}
    try:
        m = json.loads((d / ten).read_text(encoding="utf-8"))
        return m if isinstance(m, dict) else {}
    except (OSError, ValueError):
        return {}


def tuong_dang_dung(thu_muc=None) -> list:
    return check_walls(_doc_dang_dung(thu_muc).get("tuong")) or [list(p) for p in TUONG_MAC_DINH]


def khung_dang_dung(thu_muc=None) -> list:
    return check_khung(_doc_dang_dung(thu_muc).get("khung_chay")) or chu_nhat(KHUNG_FW)
