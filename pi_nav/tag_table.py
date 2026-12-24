# -*- coding: utf-8 -*-
"""Bảng tag AprilTag của apriltag.yaml – phần DÙNG CHUNG của `tools/add_tag.py` và thẻ "Tag" trên pi_map (1.8.0).

Hai nhóm hàm:
  - tính hướng / kiểm tra một dòng tag (chuyển nguyên từ add_tag.py, không ghi gì);
  - sửa khối `tags:` của một file yaml: CHỈ đổi đúng dòng của tag đó, mọi phần khác và chú thích giữ nguyên;
    sao lưu có giờ trước khi ghi, hoàn tác được, ghi nhật ký thay đổi.
"""
import hashlib
import json
import math
import os
import re
import shutil
import tempfile
import threading
import time

import numpy as np
import yaml

import navconfig

TAG36H11_MAX = 586                  # họ tag36h11 có 587 ID: 0..586
WALL_TOL_MM = 50                    # = navconfig.WALL_TOL_M
# tường -> (trục pháp tuyến, dấu toạ độ tường, tên khoá room_* , trục dọc tường)
WALLS = {
    "+x": {"axis": 0, "sign": +1, "room": "room_x_max_m", "along": "y"},
    "-x": {"axis": 0, "sign": -1, "room": "room_x_min_m", "along": "y"},
    "+y": {"axis": 1, "sign": +1, "room": "room_y_max_m", "along": "x"},
    "-y": {"axis": 1, "sign": -1, "room": "room_y_min_m", "along": "x"},
}


def tag_axes(wall):
    """(xt, yt, zt) của tag dán trên tường `wall`: zt đi VÀO tường, yt chỉ xuống, xt = yt × zt."""
    w = WALLS[wall]
    zt = [0, 0, 0]
    zt[w["axis"]] = w["sign"]                      # vào tường = ra khỏi phòng
    yt = [0, 0, -1]
    xt = list(int(round(v)) for v in np.cross(yt, zt))
    return xt, yt, [int(v) for v in zt]


def room_bounds_mm(doc):
    """Biên PHÒNG THẬT (mm) từ map.room_*; thiếu thì lấy vùng chạy."""
    m = doc.get("map") or {}
    def g(key, fallback):
        return float(m.get(key, m.get(fallback)))
    return {
        "x": (1000 * g("room_x_min_m", "x_min_m"), 1000 * g("room_x_max_m", "x_max_m")),
        "y": (1000 * g("room_y_min_m", "y_min_m"), 1000 * g("room_y_max_m", "y_max_m")),
    }


def check_common(tag_id, z_mm, size_mm, doc):
    """Kiem chung cho ca 2 cach khai (ID / size / z / do cao so voi camera) -> (loi, canh_bao)."""
    loi, canh_bao = [], []
    if not (0 <= tag_id <= TAG36H11_MAX):
        loi.append(f"ID {tag_id} ngoai dai tag36h11 (0..{TAG36H11_MAX})")
    co = {int(t["id"]) for t in (doc.get("tags") or [])}
    if tag_id in co:
        loi.append(f"ID {tag_id} DA CO trong bang tag ({sorted(co)}) – sua dong cu, dung them dong moi")
    if size_mm <= 0:
        loi.append("--size phai > 0 (canh VIEN DEN ngoai cung, mm)")
    if z_mm <= 0:
        loi.append("--z phai > 0 (san -> tam o den vien ngoai, mm)")

    cam_z = 1000 * float((doc.get("camera_extrinsic") or {}).get("z_m", 0.0))
    if cam_z and z_mm - cam_z > 250:
        canh_bao.append(f"tag cao hon camera {z_mm - cam_z:.0f} mm – xe phai dung xa tuong moi thay tron tag")
    if cam_z and z_mm < cam_z:
        canh_bao.append(f"tag THAP hon camera {cam_z - z_mm:.0f} mm – khac moi tag hien co")
    return loi, canh_bao


def build_tag(tag_id, wall, along_mm, z_mm, size_mm, doc):
    """Dòng tag mới (dict) + danh sách lỗi + danh sách cảnh báo. Không ghi gì."""
    room = room_bounds_mm(doc)
    w = WALLS[wall]
    wall_mm = room["x" if w["axis"] == 0 else "y"][1 if w["sign"] > 0 else 0]
    x_mm, y_mm = (wall_mm, along_mm) if w["axis"] == 0 else (along_mm, wall_mm)

    loi, canh_bao = check_common(tag_id, z_mm, size_mm, doc)

    lo, hi = room["y" if w["axis"] == 0 else "x"]
    if not lo - WALL_TOL_MM <= along_mm <= hi + WALL_TOL_MM:
        loi.append(f"toa do doc tuong {along_mm:.0f} mm ngoai phong ({lo:.0f}..{hi:.0f} mm)")
    elif min(along_mm - lo, hi - along_mm) < size_mm:
        canh_bao.append(f"tag cach goc phong {min(along_mm - lo, hi - along_mm):.0f} mm "
                        f"(< canh tag {size_mm:.0f} mm) – de bi cat meo khung")

    xt, yt, zt = tag_axes(wall)
    row = {"id": tag_id, "size_mm": size_mm, "x_mm": x_mm, "y_mm": y_mm, "z_mm": z_mm,
           "xt": xt, "yt": yt, "zt": zt}
    return row, wall_mm, loi, canh_bao


def build_tag_yaw(tag_id, x_mm, y_mm, yaw_deg, z_mm, size_mm, doc):
    """Dong tag dan NGHIENG goc tuy y: khai bang `yaw_deg` + toa do x / y roi.

    yaw = huong PHAP TUYEN mat tag (chieu nhin VAO phong), do. -> (row, loi, canh_bao); khong ghi gi.
    """
    room = room_bounds_mm(doc)
    loi, canh_bao = check_common(tag_id, z_mm, size_mm, doc)

    for ten, v, (lo, hi) in (("--x", x_mm, room["x"]), ("--y", y_mm, room["y"])):
        if not lo - WALL_TOL_MM <= v <= hi + WALL_TOL_MM:
            loi.append(f"{ten} = {v:.0f} mm ngoai phong ({lo:.0f}..{hi:.0f} mm)")
    if not loi:
        cach_bien = min(x_mm - room["x"][0], room["x"][1] - x_mm,
                        y_mm - room["y"][0], room["y"][1] - y_mm)
        if cach_bien > WALL_TOL_MM:
            canh_bao.append(f"tam tag cach moi bien phong >= {cach_bien:.0f} mm – KHONG sat tuong, "
                            f"kiem tra lai --x / --y (tag treo giua phong thi bo qua)")
    row = {"id": tag_id, "size_mm": size_mm, "x_mm": x_mm, "y_mm": y_mm, "z_mm": z_mm,
           "yaw_deg": yaw_deg}
    return row, loi, canh_bao


def check_with_loader(row, doc, config_path):
    """Nap thu bang tag DA THEM bang navconfig.load_config tren file TAM (yaml that khong bi doi)."""
    new_doc = dict(doc)
    new_doc["tags"] = list(doc.get("tags") or []) + [row]
    fd, path = tempfile.mkstemp(prefix="add_tag_", suffix=".yaml")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            yaml.safe_dump(new_doc, fh, allow_unicode=True)
        try:
            cfg = navconfig.load_config(path)
        except navconfig.ConfigError as e:
            return list(e.problems)
        if row["id"] not in cfg.tags:
            return [f"tag {row['id']} khong vao duoc bang sau khi nap"]
        t = cfg.tags[row["id"]]
        px, py = t.x + 0.3 * math.cos(t.yaw), t.y + 0.3 * math.sin(t.yaw)
        rx, ry = cfg.map["room"]["x"], cfg.map["room"]["y"]
        if not (rx[0] <= px <= rx[1] and ry[0] <= py <= ry[1]):
            return [f"tag {row['id']}: phap tuyen −zt khong chi vao phong"]
        return []
    finally:
        os.unlink(path)


def yaml_line(row, wall, ghi_chu):
    """Dong yaml dung dinh dang bang tag hien co (them tay vao muc tags:).

    Row co `yaw_deg` -> in goc (tag nghieng); row co vector -> in xt / yt / zt nhu bang tag hien tai.
    """
    def vec(v):
        return "[%2d, %2d, %2d]" % tuple(v)
    z = ("%g" % row["z_mm"])
    dau = ("  - {id: %d, size_mm: %g, x_mm: %6d, y_mm: %6d, z_mm: %s, "
           % (row["id"], row["size_mm"], round(row["x_mm"]), round(row["y_mm"]), z))
    if "yaw_deg" in row:
        return dau + "yaw_deg: %g}   # %s" % (row["yaw_deg"], ghi_chu)
    return dau + "xt: %s, yt: %s, zt: %s}   # %s" % (vec(row["xt"]), vec(row["yt"]), vec(row["zt"]), ghi_chu)


def load_yaml(path):
    with open(path, encoding="utf-8") as fh:
        return yaml.safe_load(fh) or {}


# --------------------------------------------------------------------------------------------- sửa bảng tag
Z_MAX_MM = 2000             # tâm tag cao hơn mức này coi là nhập nhầm
SIZE_MAX_MM = 1000
UNDO_NAME = "tag_undo.json"
UNDO_KEEP = 30
_LOCK = threading.Lock()
_HEAD = re.compile(r"^tags:\s*(#.*)?$")
_ITEM = re.compile(r"^\s*-\s*(\{[^{}]*\})\s*(#.*)?$")


class TagError(Exception):
    """Không lưu. `problems` = các câu báo ngắn; `ma` = mã lỗi cho API."""

    def __init__(self, problems, ma="SAI"):
        self.problems = [problems] if isinstance(problems, str) else list(problems)
        self.ma = ma
        super().__init__("; ".join(self.problems))


def version(data):
    return hashlib.sha256(data).hexdigest()[:16]


def row_yaw_deg(row):
    """Hướng pháp tuyến mặt tag (vào phòng) so với +x, độ."""
    if "yaw_deg" in row:
        return float(row["yaw_deg"])
    return round(math.degrees(math.atan2(-row["zt"][1], -row["zt"][0])), 6)


def wall_of(row, room):
    """Tên tường ("+x"…) nếu tag dán song song VÀ nằm sát tường đó, None nếu nghiêng / ở giữa phòng."""
    yaw = math.radians(row_yaw_deg(row))
    for name, w in WALLS.items():
        zt = tag_axes(name)[2]
        if math.hypot(-math.cos(yaw) - zt[0], -math.sin(yaw) - zt[1]) > 0.02:
            continue
        axis = "x" if w["axis"] == 0 else "y"
        mm = room[axis][1 if w["sign"] > 0 else 0]
        return name if abs(float(row[axis + "_mm"]) - mm) <= WALL_TOL_MM else None
    return None


def ghi_chu_dong(raw):
    """{id tag: chú thích cuối dòng yaml} – chỉ để hiển thị; khối lạ dạng thì trả {} chứ không báo lỗi."""
    out = {}
    try:
        for ln in raw.decode("utf-8").splitlines():
            m = _ITEM.match(ln)
            if not m:
                continue
            d = yaml.safe_load(m.group(1))
            if isinstance(d, dict) and "id" in d:
                out[int(d["id"])] = (m.group(2) or "").lstrip("#").strip()
    except Exception:                                   # noqa: BLE001 – chú thích chỉ là phần thêm
        return {}
    return out


def table(path):
    """{ver, room: {x:[..], y:[..]}, tags: [...]} để hiển thị (CHỈ ĐỌC). `ghi_chu` = chú thích cuối dòng yaml."""
    with open(path, "rb") as fh:
        raw = fh.read()
    doc = yaml.safe_load(raw.decode("utf-8")) or {}
    room = room_bounds_mm(doc)
    chu = ghi_chu_dong(raw)
    tags = []
    for t in doc.get("tags") or []:
        wall = wall_of(t, room)
        yaw = row_yaw_deg(t)
        zt = t.get("zt") or [round(-math.cos(math.radians(yaw)), 9), round(-math.sin(math.radians(yaw)), 9), 0.0]
        doc_mm = None if wall is None else t["y_mm" if WALLS[wall]["axis"] == 0 else "x_mm"]
        tags.append({"id": int(t["id"]), "tuong": wall, "doc_mm": doc_mm, "x_mm": t["x_mm"], "y_mm": t["y_mm"],
                     "z_mm": t["z_mm"], "size_mm": t["size_mm"], "zt": list(zt), "yaw_deg": yaw,
                     "ghi_chu": chu.get(int(t["id"]), "")})
    return {"ver": version(raw), "room": {k: list(v) for k, v in room.items()}, "tags": tags}


def _number(v, name, loi):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        loi.append(f"{name} phải là số")
        return None
    return float(v)


def la_dong_yaw(d):
    """Dòng khai theo TOẠ ĐỘ CHÍNH XÁC + góc yaw (thay vì tên tường + toạ độ dọc tường).

    Cần cho tag nằm trên tường BÊN TRONG phòng chữ L: chiếu nó lên mặt tường bao ngoài sẽ sai hàng trăm mm
    (người dùng chốt 2026-12-20: "ghi đúng toạ độ thước, không chiếu lên mặt tường bao ngoài")."""
    return d.get("kieu") == "yaw" or ("yaw_deg" in d and "x_mm" in d and "y_mm" in d)


def make_row(d, doc):
    """d = {id, tuong, doc_mm, z_mm, size_mm} (đặt lên mặt tường bao) hoặc {id, kieu: "yaw", x_mm, y_mm,
    yaw_deg, z_mm, size_mm} (toạ độ chính xác) -> dòng tag đã kiểm. `doc` = bảng KHÔNG gồm tag đang sửa."""
    loi = []
    tag_id = d.get("id")
    if isinstance(tag_id, bool) or not isinstance(tag_id, int) or not 0 <= tag_id <= TAG36H11_MAX:
        raise TagError(f"ID phải là số nguyên 0..{TAG36H11_MAX}")
    if any(int(t["id"]) == tag_id for t in doc.get("tags") or []):
        raise TagError(f"ID {tag_id} đã có trong bảng tag")
    if la_dong_yaw(d):
        x = _number(d.get("x_mm"), "x", loi)
        y = _number(d.get("y_mm"), "y", loi)
        yaw = _number(d.get("yaw_deg"), "yaw", loi)
        z = _number(d.get("z_mm"), "z", loi)
        size = _number(d.get("size_mm"), "size", loi)
        if loi:
            raise TagError(loi)
        if not 0 < size <= SIZE_MAX_MM:
            raise TagError(f"size phải trong 0..{SIZE_MAX_MM} mm")
        if not size / 2 <= z <= Z_MAX_MM:
            raise TagError(f"z phải trong {size / 2:g}..{Z_MAX_MM} mm (tâm tag so với sàn)")
        row, loi, _ = build_tag_yaw(tag_id, x, y, yaw, z, size, doc)
        if loi:
            raise TagError(loi)
        return {k: (int(v) if isinstance(v, float) and v.is_integer() else v) for k, v in row.items()}
    wall = d.get("tuong")
    if wall not in WALLS:
        raise TagError("chọn tường: +x, -x, +y hoặc -y")
    along = _number(d.get("doc_mm"), "toạ độ dọc tường", loi)
    z = _number(d.get("z_mm"), "z", loi)
    size = _number(d.get("size_mm"), "size", loi)
    if loi:
        raise TagError(loi)
    if not 0 < size <= SIZE_MAX_MM:
        raise TagError(f"size phải trong 0..{SIZE_MAX_MM} mm")
    if not size / 2 <= z <= Z_MAX_MM:
        raise TagError(f"z phải trong {size / 2:g}..{Z_MAX_MM} mm (tâm tag so với sàn)")
    lo, hi = room_bounds_mm(doc)["y" if WALLS[wall]["axis"] == 0 else "x"]
    if not lo + size / 2 <= along <= hi - size / 2:
        raise TagError(f"toạ độ dọc tường {along:g} ngoài tường {wall} ({lo + size / 2:g}..{hi - size / 2:g} mm)")
    row = build_tag(tag_id, wall, along, z, size, doc)[0]
    return {k: (int(v) if isinstance(v, float) and v.is_integer() else v) for k, v in row.items()}


def _block(lines):
    """-> (chỉ số dòng `tags:`, {id: chỉ số dòng tag}). Khối không đúng dạng một tag một dòng -> TagError."""
    head = next((i for i, ln in enumerate(lines) if _HEAD.match(ln.rstrip("\r\n"))), None)
    if head is None:
        raise TagError("không thấy khối 'tags:' – sửa apriltag.yaml bằng tay", "DANG")
    items = {}
    for i in range(head + 1, len(lines)):
        ln = lines[i].rstrip("\r\n")
        if not ln.strip() or ln.lstrip().startswith("#"):
            continue
        m = _ITEM.match(ln)
        if m:
            items[int(yaml.safe_load(m.group(1))["id"])] = i
        elif ln[0] in " \t-":
            raise TagError(f"khối 'tags:' dòng {i + 1} không phải một tag một dòng – sửa bằng tay", "DANG")
        else:
            break
    return head, items


def _check_new(text, doc, tags):
    """Văn bản mới: phần ngoài `tags:` y nguyên, bảng tag đúng như dự định, và navconfig nạp được."""
    new = yaml.safe_load(text) or {}
    if {k: v for k, v in new.items() if k != "tags"} != {k: v for k, v in doc.items() if k != "tags"}:
        raise TagError("lưu sẽ đổi phần khác ngoài 'tags:' – đã dừng", "DANG")
    if sorted(int(t["id"]) for t in new.get("tags") or []) != sorted(tags):
        raise TagError("bảng tag sau khi sửa không khớp – đã dừng", "DANG")
    fd, tmp = tempfile.mkstemp(prefix="tags_", suffix=".yaml")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
        navconfig.load_config(tmp)
    except navconfig.ConfigError as e:
        raise TagError(e.problems)
    finally:
        os.unlink(tmp)


def _write_atomic(path, data):
    tmp = path + ".tmp"
    with open(tmp, "wb") as fh:
        fh.write(data)
    shutil.copymode(path, tmp)
    os.replace(tmp, path)


def _undo_path(path):
    return os.path.join(os.path.dirname(os.path.abspath(path)), UNDO_NAME)


def _undo_load(path):
    try:
        with open(_undo_path(path), encoding="utf-8") as fh:
            return list(json.load(fh))
    except (OSError, ValueError, TypeError):
        return []


def _undo_save(path, stack):
    with open(_undo_path(path), "w", encoding="utf-8") as fh:
        json.dump(stack[-UNDO_KEEP:], fh, ensure_ascii=False)


def undo_available(path):
    """Mô tả lần lưu sẽ bị hoàn tác, "" nếu không có."""
    stack = _undo_load(path)
    return stack[-1]["mo_ta"] if stack else ""


def _backup(path):
    stem = os.path.splitext(os.path.abspath(path))[0]
    goc = stem + "_web_" + time.strftime("%d%m%y_%H%M%S")
    dst, n = goc + ".yaml", 1
    while os.path.exists(dst):
        n += 1
        dst = f"{goc}_{n}.yaml"
    shutil.copy2(path, dst)
    return dst


def _log(log_path, text):
    if not log_path:
        return
    os.makedirs(os.path.dirname(os.path.abspath(log_path)), exist_ok=True)
    with open(log_path, "a", encoding="utf-8") as fh:
        fh.write(time.strftime("%Y-%m-%dT%H:%M:%S ") + text + "\n")


def _mo_ta(row):
    wall = row.get("tuong") or "?"
    return f"ID{row['id']} tường {wall} x={row['x_mm']:g} y={row['y_mm']:g} z={row['z_mm']:g} size={row['size_mm']:g}"


def change(path, thao_tac, data, ver, log_path=None):
    """thao_tac = "them" | "sua" | "xoa". `ver` = phiên bản file người dùng đang nhìn. -> mô tả thay đổi."""
    with _LOCK:
        with open(path, "rb") as fh:
            raw = fh.read()
        if ver != version(raw):
            raise TagError("apriltag.yaml đã đổi từ lúc tải trang – tải lại danh sách rồi làm lại", "CU")
        text = raw.decode("utf-8")
        doc = yaml.safe_load(text) or {}
        lines = text.splitlines(keepends=True)
        head, items = _block(lines)
        old = {t["id"]: t for t in table(path)["tags"]}
        ids = list(old)
        nl = "\r\n" if "\r\n" in text else "\n"
        if lines and not lines[-1].endswith(("\n", "\r")):
            lines[-1] += nl
        ghi_chu = time.strftime("sửa trên web %Y-%m-%d %H:%M")
        if thao_tac == "xoa":
            tid = data.get("id")
            if tid not in items:
                raise TagError(f"không có tag ID {tid}")
            del lines[items[tid]]
            ids.remove(tid)
            mo_ta = "xoá " + _mo_ta(old[tid])
        elif thao_tac in ("them", "sua"):
            id_cu = data.get("id_cu") if thao_tac == "sua" else None
            if thao_tac == "sua":
                if id_cu not in items:
                    raise TagError(f"không có tag ID {id_cu}")
                if old[id_cu]["tuong"] is None:
                    raise TagError(f"ID {id_cu} dán nghiêng / không sát tường – sửa tay, hoặc xoá rồi thêm lại")
            rest = dict(doc, tags=[t for t in doc.get("tags") or [] if int(t["id"]) != id_cu])
            row = make_row(data, rest)
            wall = data["tuong"]
            line = yaml_line(row, wall, f"tường {wall}; {ghi_chu}") + nl
            moi = _mo_ta(dict(row, tuong=wall))
            if thao_tac == "sua":
                lines[items[id_cu]] = line
                ids[ids.index(id_cu)] = row["id"]
                mo_ta = f"sửa {_mo_ta(old[id_cu])} -> {moi}"
            else:
                lines.insert(max(items.values(), default=head) + 1, line)
                ids.append(row["id"])
                mo_ta = "thêm " + moi
        else:
            raise TagError("thao tác không hợp lệ")
        new = "".join(lines)
        _check_new(new, doc, ids)
        ban_sao = _backup(path)
        data_new = new.encode("utf-8")
        _write_atomic(path, data_new)
        _undo_save(path, _undo_load(path) + [{"ban_sao": os.path.basename(ban_sao), "sha_sau": version(data_new),
                                              "mo_ta": mo_ta}])
        _log(log_path, f"{mo_ta} (bản trước: {os.path.basename(ban_sao)})")
        return mo_ta


def apply_batch(path, ops, ver, log_path=None, ghi_chu=None):
    """Cả bản nháp của thẻ "Tag" (1.8.2): kiểm HẾT rồi mới ghi MỘT lần, một bậc hoàn tác.
    ops = [{thao_tac: "them"|"sua"|"xoa", id, id_cu?, tuong, doc_mm, z_mm, size_mm}] hoặc dòng toạ độ chính
    xác {kieu: "yaw", x_mm, y_mm, yaw_deg, ...}. `ghi_chu` = chú thích cuối dòng yaml (mặc định: sửa trên web).
    -> (mô tả, số thay đổi, huy())
    `huy()` trả file về đúng bản trước lần ghi này (dùng khi dịch vụ không nạp được)."""
    if not isinstance(ops, list) or not ops or not all(isinstance(o, dict) for o in ops):
        raise TagError("không có thay đổi")
    with _LOCK:
        with open(path, "rb") as fh:
            raw = fh.read()
        if ver != version(raw):
            raise TagError("apriltag.yaml đã đổi từ lúc tải trang – tải lại trang rồi làm lại", "CU")
        text = raw.decode("utf-8")
        doc = yaml.safe_load(text) or {}
        lines = text.splitlines(keepends=True)
        head, items = _block(lines)
        old = {t["id"]: t for t in table(path)["tags"]}
        nl = "\r\n" if "\r\n" in text else "\n"
        if lines and not lines[-1].endswith(("\n", "\r")):
            lines[-1] += nl
        ghi_chu = ghi_chu or time.strftime("sửa trên web %Y-%m-%d %H:%M")
        xoa, sua, them = [], {}, []
        for o in ops:
            kind = o.get("thao_tac")
            if kind == "them":
                them.append(o)
                continue
            if kind not in ("sua", "xoa"):
                raise TagError("thao tác không hợp lệ")
            tid = o.get("id_cu") if kind == "sua" else o.get("id")
            if tid not in items:
                raise TagError(f"không có tag ID {tid}")
            if tid in xoa or tid in sua:
                raise TagError(f"ID {tid} có hai thay đổi trong bản nháp")
            if kind == "xoa":
                xoa.append(tid)
            elif old[tid]["tuong"] is None and not la_dong_yaw(o):
                raise TagError(f"ID {tid} dán nghiêng / không sát tường – sửa bằng dòng toạ độ chính xác "
                               f"(kieu: yaw), sửa tay, hoặc xoá rồi thêm lại")
            else:
                sua[tid] = o
        keep = [t for t in doc.get("tags") or [] if int(t["id"]) not in sua and int(t["id"]) not in xoa]
        mo_ta, done, new_lines, replaced = [], [], [], {}
        for id_cu, o in list(sua.items()) + [(None, o) for o in them]:
            try:
                row = make_row(o, dict(doc, tags=keep + done))
            except TagError as e:
                raise TagError([f"ID {o.get('id')}: {p}" for p in e.problems], e.ma)
            done.append(row)
            tuong_o = o.get("tuong")
            chu = f"tường {tuong_o}; {ghi_chu}" if tuong_o else ghi_chu
            line = yaml_line(row, tuong_o, chu) + nl
            moi = _mo_ta(dict(row, tuong=tuong_o))
            if id_cu is None:
                new_lines.append(line)
                mo_ta.append("thêm " + moi)
            else:
                replaced[items[id_cu]] = line
                mo_ta.append(f"sửa {_mo_ta(old[id_cu])} -> {moi}")
        mo_ta += ["xoá " + _mo_ta(old[t]) for t in xoa]
        for i, line in replaced.items():
            lines[i] = line
        end = max(items.values(), default=head) + 1
        lines[end:end] = new_lines
        for i in sorted((items[t] for t in xoa), reverse=True):
            del lines[i]
        new = "".join(lines)
        _check_new(new, doc, [int(t["id"]) for t in keep + done])
        mo_ta = "; ".join(mo_ta)
        ban_sao = _backup(path)
        data_new = new.encode("utf-8")
        stack = _undo_load(path)
        _write_atomic(path, data_new)
        _undo_save(path, stack + [{"ban_sao": os.path.basename(ban_sao), "sha_sau": version(data_new), "mo_ta": mo_ta}])
        _log(log_path, f"{mo_ta} (bản trước: {os.path.basename(ban_sao)})")

    def huy():
        _restore(path, raw, version(data_new), stack, log_path, mo_ta)
        try:
            os.unlink(ban_sao)
        except OSError:
            pass
    return mo_ta, len(ops), huy


def _restore(path, data, sha_dang_co, stack, log_path, mo_ta):
    with _LOCK:
        with open(path, "rb") as fh:
            if version(fh.read()) != sha_dang_co:
                raise TagError("apriltag.yaml đã bị sửa trong lúc chờ – KHÔNG trả lại được, kiểm tra file", "CU")
        _write_atomic(path, data)
        _undo_save(path, stack)
        _log(log_path, "KHÔNG áp dụng, đã trả bảng cũ: " + mo_ta)


def undo_batch(path, log_path=None):
    """Như `undo` nhưng trả thêm huy() để làm lại nếu dịch vụ không nạp được. -> (mô tả, 1, huy)."""
    with open(path, "rb") as fh:
        truoc = fh.read()
    stack = _undo_load(path)
    mo_ta = undo(path, log_path)
    with open(path, "rb") as fh:
        sau = version(fh.read())
    return mo_ta, 1, lambda: _restore(path, truoc, sau, stack, log_path, mo_ta)


def undo(path, log_path=None):
    """Trả file về bản trước lần lưu gần nhất qua web. File đã bị sửa tay sau đó -> từ chối."""
    with _LOCK:
        stack = _undo_load(path)
        if not stack:
            raise TagError("không còn lần lưu nào để hoàn tác", "HET")
        top = stack[-1]
        with open(path, "rb") as fh:
            if version(fh.read()) != top["sha_sau"]:
                raise TagError("apriltag.yaml đã bị sửa ngoài web sau lần lưu đó – không hoàn tác đè", "CU")
        src = os.path.join(os.path.dirname(os.path.abspath(path)), os.path.basename(top["ban_sao"]))
        try:
            with open(src, "rb") as fh:
                data = fh.read()
        except OSError:
            raise TagError(f"không đọc được bản sao lưu {top['ban_sao']}", "HET")
        _write_atomic(path, data)
        _undo_save(path, stack[:-1])
        mo_ta = "hoàn tác: " + top["mo_ta"]
        _log(log_path, mo_ta)
        return mo_ta


def set_room(path, bao, log_path=None):
    """"Cập nhật map" của pi_map (2.0.0): ghi 4 dòng map.room_*_m = khung bao đa giác tường `bao` (mm).

    room_* luôn gồm cả vùng map.x/y (nếu không localize không nạp được file) và mọi tag đang có (không làm hỏng
    bảng tag). KHÔNG đụng map.x/y. Chú thích giữ nguyên; có sao lưu. File mới không nạp được -> TagError, không ghi.
    -> True nếu đã ghi, False nếu không cần đổi."""
    with _LOCK:
        with open(path, "rb") as fh:
            raw = fh.read()
        doc = yaml.safe_load(raw) or {}
        m = doc.get("map") or {}
        cu = room_bounds_mm(doc)
        moi = {}
        for truc in ("x", "y"):
            gia = [bao[truc + "_min_mm"], bao[truc + "_max_mm"],
                   1000 * float(m[truc + "_min_m"]), 1000 * float(m[truc + "_max_m"])]
            gia += [float(t[truc + "_mm"]) for t in doc.get("tags") or []]
            moi[truc] = (round(min(gia)), round(max(gia)))
        if all(abs(moi[t][k] - cu[t][k]) < 0.5 for t in "xy" for k in (0, 1)):
            return False
        text = raw.decode("utf-8")
        for truc in ("x", "y"):
            for k, ten in enumerate(("min", "max")):
                khoa = f"room_{truc}_{ten}_m"
                so = f"{moi[truc][k] / 1000:.3f}"
                text, n = re.subn(rf"(?m)^([ \t]+{khoa}:[ \t]*)[-+0-9.eE]+", lambda g, so=so: g.group(1) + so, text)
                if n == 0:
                    text, n = re.subn(r"(?m)^map:[^\n]*\n", lambda g: g.group(0) + f"  {khoa}: {so}\n", text)
                if n != 1:
                    raise TagError(f"không sửa được dòng {khoa}", "ROOM")
        data = text.encode("utf-8")
        fd, tam = tempfile.mkstemp(suffix=".yaml", dir=os.path.dirname(os.path.abspath(path)))
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(data)
            try:
                navconfig.load_config(tam)
            except Exception as e:                      # noqa: BLE001
                raise TagError(f"file mới không nạp được: {e}", "ROOM")
        finally:
            os.unlink(tam)
        ban_sao = _backup(path)
        _write_atomic(path, data)
        _log(log_path, f"room_* x {moi['x']} y {moi['y']} mm (bản trước: {os.path.basename(ban_sao)})")
        return True
