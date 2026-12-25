# -*- coding: utf-8 -*-
"""Quản lý cấu hình camera v4l2 (`v4l2-ctl`: `-L` đọc control + mục menu từ driver, `-c` ghi).

QUY TẮC (người dùng duyệt 2026-11-22, thay luật "CHỈ ĐỌC" cũ):
  - Vòng theo dõi (`V4l2Monitor`) **CHỈ ĐỌC** (`v4l2-ctl -d <dev> -l` mỗi POLL_S) và **KHÔNG tự lưu snapshot**;
    đổi control chỉ sinh sự kiện banner trên trang.
  - **GHI control chỉ khi người dùng thao tác trên trang**: bấm "Tải cấu hình đang chọn" (`apply_controls`) hoặc
    kéo thanh trượt / gõ ô số của bảng điều khiển (`set_one`, 1.8.3, người dùng yêu cầu 2026-12-03),
    và chỉ với control trong `ALLOW_CTRLS`.
  - **Tự nạp (`AutoLoader`, 1.8.4, người dùng yêu cầu 2026-12-04):** camera mất cấu hình khi mất điện, nên Agvtag
    chạy thật ghi file người dùng lưu MỚI NHẤT (theo `time` trong file) khi khởi động và khi camera được cắm lại;
    cùng danh sách cho phép, đọc lại so khớp. TUYỆT ĐỐI không ghi độ phân giải / định dạng / fps / focus / zoom
    (hàng rào thứ hai: `DENY_RE`). Code không bao giờ tự gọi `apply_controls` trên camera thật.
  - **Chế độ (2026-12-24, người dùng yêu cầu):** "Thủ công" / "Agent tự chỉnh", xem `che_do.py`. Đang ở "Agent tự chỉnh"
    thì `set_one` / `load_values` từ chối ở MỌI cổng (8082, 8083, 5000); chỉ `tu_chinh.py` trong Agvtag được ghi.
  - Không mở /dev/video bằng OpenCV; không dừng camlive.

Lưu cấu hình: nút "Lưu cấu hình hiện tại" -> data/v4l2/v4l2_<ddmmyy>_<HHMMSS>.json (giờ Asia/Saigon), mỗi file
toàn bộ control + thống kê ảnh lúc lưu + ghi chú; KHÔNG BAO GIỜ ghi đè.
"""
import datetime as dt
import json
import os
import re
import subprocess
import threading
import time
import urllib.error
import urllib.request

try:
    from zoneinfo import ZoneInfo
    TZ = ZoneInfo("Asia/Saigon")
except Exception:                                   # noqa: BLE001 – thiếu tzdata: UTC+7 cố định (VN không có giờ mùa hè)
    TZ = dt.timezone(dt.timedelta(hours=7))

import che_do                                       # noqa: E402 – cùng thư mục

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
HIST_DIR = os.path.join(REPO, "data", "v4l2")
NAME_RE = re.compile(r"^v4l2_(\d{6})_(\d{6})(?:_tu_chinh)?\.json$")
POLL_S = 2.0
SETTLE_S = 1.5             # đổi control -> chờ ảnh mới phản ánh giá trị mới rồi mới chụp thống kê
MENU_RE = re.compile(r"^\s+(\d+):\s+(.*)$")
CTRL_RE = re.compile(r"^\s*([A-Za-z0-9_]+)\s+0x([0-9a-fA-F]+)\s+\((\w+)\)\s*:\s*(.*)$")


# ------------------------------------------------------------------------------------- thuần (có test)
def parse_ctrls(text):
    """Đầu ra `v4l2-ctl -L` (hoặc `-l`) -> {tên: {id, type, value, min, max, step, default, flags, label, menu}}.
    `menu` = [[số, tên], …] đúng các mục driver trả về (chỉ có ở `-L`)."""
    out, cuoi = {}, None
    for ln in text.splitlines():
        m = CTRL_RE.match(ln)
        if not m:
            muc = MENU_RE.match(ln)
            if muc and cuoi is not None and "menu" in cuoi["type"]:
                cuoi.setdefault("menu", []).append([int(muc.group(1)), muc.group(2).strip()])
            continue
        name, cid, typ, rest = m.groups()
        c = {"id": "0x" + cid.lower(), "type": typ}
        label = re.search(r"value=\S+\s+\((.*?)\)", rest)
        if label:
            c["label"] = label.group(1)
        for k, v in re.findall(r"(\w+)=(\S+)", rest):
            if k == "flags":
                c[k] = v
                continue
            try:
                c[k] = int(v)
            except ValueError:
                c[k] = v
        out[name] = cuoi = c
    return out


def diff_controls(a, b):
    """Control có giá trị khác nhau giữa a (cũ) và b (mới) -> [{name, old, new}] (thêm / bớt: old/new = None)."""
    out = []
    for n in sorted(set(a or {}) | set(b or {})):
        va = (a or {}).get(n, {}).get("value") if n in (a or {}) else None
        vb = (b or {}).get(n, {}).get("value") if n in (b or {}) else None
        if va != vb or (n in (a or {})) != (n in (b or {})):
            out.append({"name": n, "old": va, "new": vb})
    return out


def snapshot_name(when, duoi=""):
    """datetime (có múi giờ) -> v4l2_<ddmmyy>_<HHMMSS>[duoi].json theo giờ Asia/Saigon."""
    return "v4l2_" + when.astimezone(TZ).strftime("%d%m%y_%H%M%S") + duoi + ".json"


def parse_snapshot_name(name):
    """Tên file -> datetime (Asia/Saigon) hoặc None nếu sai định dạng."""
    m = NAME_RE.match(os.path.basename(name))
    if not m:
        return None
    try:
        return dt.datetime.strptime(m.group(1) + m.group(2), "%d%m%y%H%M%S").replace(tzinfo=TZ)
    except ValueError:
        return None


def list_snapshots(folder):
    """Tên file snapshot trong folder, MỚI NHẤT TRƯỚC (theo thời gian trong tên – ddmmyy không xếp được theo chữ)."""
    try:
        names = os.listdir(folder)
    except OSError:
        return []
    items = [(t, n) for n in names for t in [parse_snapshot_name(n)] if t is not None]
    return [n for _, n in sorted(items, reverse=True)]


def load_snapshot(folder, name):
    if not NAME_RE.match(name or ""):
        raise ValueError("ten file khong hop le")
    with open(os.path.join(folder, name), encoding="utf-8") as fh:
        return json.load(fh)


def format_change(ch):
    return f"da doi {ch['name']}: {ch['old']} -> {ch['new']}"


# ------------------------------------------------------------------------- GHI control (chỉ khi người dùng bấm)
# DANH SÁCH CHO PHÉP – chỉ các control phơi sáng / màu / nét. Thêm tên mới phải hỏi người dùng trước.
ALLOW_CTRLS = ("auto_exposure", "backlight_compensation", "brightness", "contrast",
               "exposure_time_absolute", "gain", "gamma", "hue", "power_line_frequency",
               "saturation", "sharpness", "white_balance_automatic", "white_balance_temperature")
# Hàng rào thứ hai: dù có lọt vào ALLOW_CTRLS cũng không bao giờ ghi độ phân giải / định dạng / fps / focus / zoom.
DENY_RE = re.compile(r"focus|zoom|pan|tilt|iris|privacy|resolution|format|fps|frame_?rate|width|height|led",
                     re.I)
# Thứ tự ghi: 0 = phải ghi TRƯỚC (auto_exposure = manual, white_balance_automatic = 0), 2 = ghi SAU.
ORDER_RANK = {"auto_exposure": 0, "white_balance_automatic": 0,
              "exposure_time_absolute": 2, "white_balance_temperature": 2}


def is_writable(name):
    """Control có được phép ghi? (trong ALLOW_CTRLS và không khớp DENY_RE)."""
    return name in ALLOW_CTRLS and not DENY_RE.search(name or "")


def _limits(c):
    if c.get("type") == "bool":
        return 0, 1
    return c.get("min"), c.get("max")


def invalid_value(c, value):
    """Lý do driver sẽ không nhận `value` (theo mô tả control `c` đọc từ camera); "" = hợp lệ."""
    menu = c.get("menu")
    if menu:
        if value not in [v for v, _ in menu]:
            return "khong co trong menu: chi nhan " + ", ".join(f"{v} ({ten})" for v, ten in menu)
        return ""
    lo, hi = _limits(c)
    if (lo is not None and value < lo) or (hi is not None and value > hi):
        return f"ngoai khoang {lo}..{hi}"
    return ""


def plan_writes(controls, current=None):
    """{tên: control} (từ file cấu hình đã lưu) -> ([{name, value}] ĐÚNG THỨ TỰ ghi, [{name, value, reason}] bỏ qua).

    Thứ tự: auto_exposure trước exposure_time_absolute; white_balance_automatic trước white_balance_temperature.
    `current` = control đọc từ camera: bỏ qua giá trị ngoài menu / khoảng của driver hiện tại."""
    plan, skip = [], []
    for name in sorted(controls or {}):
        c = controls[name] if isinstance(controls.get(name), dict) else {}
        v = c.get("value")
        now = (current or {}).get(name)
        if not is_writable(name):
            skip.append({"name": name, "value": v, "reason": "ngoai danh sach cho phep"})
        elif isinstance(v, bool) or not isinstance(v, int):
            skip.append({"name": name, "value": v, "reason": "gia tri khong phai so nguyen"})
        elif "read-only" in str(c.get("flags") or ""):
            skip.append({"name": name, "value": v, "reason": "control read-only"})
        elif now is not None and invalid_value(now, v):
            skip.append({"name": name, "value": v, "reason": invalid_value(now, v)})
        else:
            plan.append({"name": name, "value": int(v)})
    plan.sort(key=lambda q: (ORDER_RANK.get(q["name"], 1), q["name"]))
    return plan, skip


def _set_ctrl(device, name, value):
    """Ghi 1 control: `v4l2-ctl -d <dev> -c <name>=<value>` -> (returncode, văn bản).
    Mỗi control MỘT lệnh riêng để thứ tự trong plan_writes được giữ đúng."""
    r = subprocess.run(["v4l2-ctl", "-d", device, "-c", f"{name}={value}"],
                       capture_output=True, text=True, timeout=5)
    return r.returncode, (r.stderr or r.stdout)


def apply_controls(device, plan, set_fn=None):
    """Ghi lần lượt các control trong plan (giữ nguyên thứ tự) -> [{name, value, rc, msg}].
    set_fn(device, name, value) thay được khi test / giả lập (test KHÔNG chạm camera thật)."""
    set_fn = set_fn or _set_ctrl
    out = []
    for q in plan:
        try:
            rc, txt = set_fn(device, q["name"], q["value"])
        except Exception as e:                      # noqa: BLE001 – báo lên trang, ghi tiếp control sau
            rc, txt = -1, f"{type(e).__name__}: {e}"
        out.append({**q, "rc": int(rc), "msg": (txt or "").strip()})
    return out


def compare_controls(plan, after):
    """Đọc lại sau khi ghi -> [{name, want, got, ok}] (ok = camera nhận đúng giá trị)."""
    rows = []
    for q in plan:
        c = (after or {}).get(q["name"]) or {}
        got = c.get("value")
        rows.append({"name": q["name"], "want": q["value"], "got": got, "ok": got == q["value"]})
    return rows


def _held(after, name):
    return "inactive" in str(((after or {}).get(name) or {}).get("flags") or "")


def apply_verified(device, plan, read_fn, set_fn=None):
    """Ghi theo plan rồi ĐỌC LẠI; còn lệch thì ghi lại các control chưa khớp MỘT lần nữa (đúng thứ tự cũ).
    -> (kết quả ghi, control đọc lại, [hàng lệch], [tên đang bị chế độ tự động giữ]). Lỗi đọc: ném ra ngoài."""
    results = apply_controls(device, plan, set_fn)
    for lan in (1, 2):
        after = read_fn()
        rows = compare_controls(plan, after)
        held = [r["name"] for r in rows if _held(after, r["name"])]
        bad = [r for r in rows if not r["ok"] and r["name"] not in held]
        if not bad or lan == 2:
            return results, after, bad, held
        lai = {r["name"] for r in rows if not r["ok"]}        # cả control con đang bị giữ vì cha chưa nhận
        results = results + apply_controls(device, [q for q in plan if q["name"] in lai], set_fn)


# ------------------------------------------------------------- bảng điều khiển từng control (1.8.3)
# Dùng chung cho Agvtag (8083), pi_map (8082) và web hiệu chuẩn (5000). Tên ngắn theo đúng thứ tự hiển thị.
PANEL = (("auto_exposure", "Chế độ phơi"), ("exposure_time_absolute", "Phơi sáng"), ("gain", "Gain"),
         ("brightness", "Độ sáng"), ("contrast", "Tương phản"), ("gamma", "Gamma"), ("saturation", "Bão hoà"),
         ("hue", "Sắc độ"), ("sharpness", "Độ nét"), ("white_balance_automatic", "WB tự động"),
         ("white_balance_temperature", "Nhiệt màu"), ("backlight_compensation", "Bù ngược sáng"),
         ("power_line_frequency", "Tần số điện"))
WRITE_LOCK = threading.Lock()


def panel_controls(ctrls):
    """{tên: control} (đọc từ driver) -> danh sách hàng cho bảng; CHỈ control được phép ghi. PANEL chỉ cho nhãn
    tiếng Việt + thứ tự; kiểu, khoảng, mục menu, cờ đều là của driver."""
    nhan = dict(PANEL)
    thu_tu = [n for n, _ in PANEL if n in (ctrls or {})] + [n for n in (ctrls or {}) if n not in nhan]
    out = []
    for name in thu_tu:
        c = ctrls[name]
        if not is_writable(name):
            continue
        lo, hi = _limits(c)
        out.append({"name": name, "ten": nhan.get(name, name), "type": c.get("type"), "min": lo, "max": hi,
                    "step": c.get("step", 1), "default": c.get("default"), "value": c.get("value"),
                    "menu": c.get("menu") or [], "label": c.get("label", ""), "flags": str(c.get("flags") or "")})
    return out


def set_one(device, name, value, read_fn, set_fn=None):
    """Ghi MỘT control rồi ĐỌC LẠI. read_fn() -> {tên: control}.
    -> {ok, error, name, want, got, controls}. Từ chối trước khi ghi: ngoài danh sách cho phép, không phải số
    nguyên, camera không có control đó, read-only / inactive, ngoài khoảng."""
    res = {"ok": False, "error": "", "name": name, "want": value, "got": None, "controls": None}

    def fail(why):
        res["error"] = why
        return res

    if not isinstance(name, str) or not is_writable(name):
        return fail("ngoai danh sach cho phep")
    if isinstance(value, bool) or not isinstance(value, int):
        return fail("gia tri khong phai so nguyen")
    why = che_do.chan_ghi()
    if why:
        return fail(why)
    with WRITE_LOCK:
        try:
            before = read_fn()
        except (OSError, subprocess.SubprocessError) as e:
            return fail(f"khong doc duoc camera: {e}")
        c = before.get(name)
        res["controls"] = before
        if c is None:
            return fail("camera khong co control nay")
        res["got"] = c.get("value")
        flags = str(c.get("flags") or "")
        if "read-only" in flags or "inactive" in flags:
            return fail(f"control dang {flags} (che do tu dong dang giu?)")
        why = invalid_value(c, value)
        if why:
            return fail(why)
        one = [{"name": name, "value": value}]
        res["da_ghi"] = True
        try:
            results, after, _bad, _held_now = apply_verified(device, one, read_fn, set_fn)
        except (OSError, subprocess.SubprocessError) as e:
            return fail(f"da ghi nhung khong doc lai duoc: {e}")
        w = results[-1]
    res["controls"], res["got"] = after, (after.get(name) or {}).get("value")
    if w["rc"] != 0:
        return fail(f"ghi loi rc={w['rc']} {w['msg']}")
    if res["got"] != value:
        return fail(f"camera khong nhan: doc lai {res['got']}")
    res["ok"] = True
    return res


def load_values(device, saved, read_fn, set_fn=None):
    """Ghi bộ {tên: giá trị} đã lưu (web hiệu chuẩn) – đúng thứ tự plan_writes, rồi ĐỌC LẠI -> {ok, message}.
    Control đang bị chế độ tự động giữ (inactive sau khi ghi) không tính là lỗi."""
    saved_ctrls = {n: {"value": v} for n, v in (saved or {}).items()}
    if not plan_writes(saved_ctrls)[0]:
        return {"ok": False, "message": "file không có control nào được phép ghi"}
    why = che_do.chan_ghi()
    if why:
        return {"ok": False, "message": why}
    with WRITE_LOCK:
        plan, skip = plan_writes(saved_ctrls, read_fn())
        _results, _after, bad, held = apply_verified(device, plan, read_fn, set_fn)
    rows = [r for r in compare_controls(plan, _after) if r["name"] not in held]
    parts = [f"khớp {len(rows) - len(bad)}/{len(rows)} control"]
    if bad:
        parts.append("LỆCH: " + ", ".join(f"{r['name']} (muốn {r['want']}, đọc {r['got']})" for r in bad))
    if held:
        parts.append("chế độ tự động đang giữ: " + ", ".join(held))
    if skip:
        parts.append("không ghi: " + ", ".join(q["name"] for q in skip))
    return {"ok": not bad, "message": "; ".join(parts)}


def read_device(device):
    """CHỈ ĐỌC: `v4l2-ctl -d <dev> -L` -> {tên: control}; lỗi -> OSError."""
    r = subprocess.run(["v4l2-ctl", "-d", device, "-L"], capture_output=True, text=True, timeout=5)
    ctrls = parse_ctrls(r.stdout) if r.returncode == 0 else {}
    if not ctrls:
        raise OSError((r.stderr or "").strip() or "v4l2-ctl khong tra control nao")
    return ctrls


def lock_from_map(url="http://127.0.0.1:8082/api/v4l2/lock", opener=urllib.request.urlopen):
    """Agvtag hỏi pi_map xem có đang chạy lộ trình không -> lý do khoá, "" = không khoá.
    pi_map không chạy (kết nối bị từ chối) thì không có lộ trình nào; lỗi khác -> khoá cho chắc."""
    try:
        with opener(url, timeout=1.5) as r:
            d = json.loads(r.read().decode("utf-8"))
        return str(d.get("ly_do") or "đang chạy") if d.get("khoa") else ""
    except urllib.error.URLError as e:
        if isinstance(e.reason, ConnectionRefusedError):
            return ""
        return f"không hỏi được pi_map ({e.reason})"
    except (OSError, ValueError) as e:
        return f"không hỏi được pi_map ({e})"


# ------------------------------------------------------------- tự nạp khi khởi động / cắm lại (1.8.4)
NAP_STATE = os.path.expanduser("~/agv_link/v4l2_nap.json")   # Agvtag ghi, pi_map đọc để hiện một dòng
USER_REASON = "nguoi dung luu"          # file của nút "Lưu cấu hình hiện tại" (cả hai trang)
BOOT_ID_FILE = "/proc/sys/kernel/random/boot_id"


def pick_newest_saved(folder):
    """File người dùng lưu MỚI NHẤT theo `time` GHI TRONG FILE -> (tên, doc) | (None, None).
    Bỏ qua: tên không đúng dạng (sao lưu / tạm), không phải do người dùng lưu, JSON hỏng, thiếu `time`,
    không có control nào được phép ghi."""
    best = None
    for name in list_snapshots(folder):
        try:
            doc = load_snapshot(folder, name)
            if not str(doc.get("reason") or "").startswith(USER_REASON):
                continue
            when = dt.datetime.fromisoformat(doc["time"])
            if when.tzinfo is None:
                when = when.replace(tzinfo=TZ)
            if not isinstance(doc.get("controls"), dict) or not plan_writes(doc["controls"])[0]:
                continue
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            continue
        if best is None or when > best[0]:
            best = (when, name, doc)
    return (best[1], best[2]) if best else (None, None)


def device_identity(device):
    """Dấu nhận dạng nút thiết bị; cắm lại camera -> devtmpfs tạo nút MỚI (inode khác). None = không có camera."""
    try:
        st = os.stat(device)
    except OSError:
        return None
    return (os.path.realpath(device), st.st_ino, st.st_rdev)


def _boot_id():
    try:
        with open(BOOT_ID_FILE, encoding="ascii") as fh:
            return fh.read().strip()
    except OSError:
        return ""


def nap_line(path):
    """Một dòng cho trang web từ file trạng thái; "" = chưa nạp gì ở lần bật máy này."""
    if not path:
        return ""
    try:
        with open(path, encoding="utf-8") as fh:
            d = json.load(fh)
        if d.get("boot_id") != _boot_id():
            return ""
        if not d.get("file"):
            return "Không nạp cấu hình lúc khởi động: không có file hợp lệ trong data/v4l2/"
        when = dt.datetime.fromisoformat(d["loaded_at"]).strftime("%H:%M:%S %d/%m")
        line = f"Đã nạp lúc khởi động: {d['file']}, {when}"
        if d.get("event") == "cam_lai":
            line += " (cắm lại camera)"
        if d.get("lech"):
            line += " — LỆCH: " + ", ".join(d["lech"])
        return line
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return ""


class AutoLoader:
    """Ghi file người dùng lưu mới nhất MỘT lần cho mỗi lần camera xuất hiện (lúc khởi động, lúc cắm lại).
    `poll()` được vòng theo dõi gọi mỗi POLL_S. Đang khoá (xe / lộ trình chạy) hoặc chưa đọc được camera
    -> thử lại ở vòng sau. Chỉ Agvtag chạy thật tạo đối tượng này (test / --sim không có)."""

    def __init__(self, device, read_fn, folder=HIST_DIR, set_fn=None, lock_fn=None, state_path=NAP_STATE,
                 ident_fn=device_identity, log=lambda s: print(s, flush=True), now_fn=None):
        self.device, self.folder, self.state_path = device, folder, state_path
        self.read_fn, self.set_fn, self.lock_fn = read_fn, set_fn, lock_fn
        self.ident_fn, self.log = ident_fn, log
        self.now_fn = now_fn or (lambda: dt.datetime.now(TZ))
        self.done = None            # dấu của nút thiết bị đã nạp
        self.event = "khoi_dong"
        self.said = ""              # lý do chờ đã ghi log (không lặp mỗi 2 s)
        self.lech = {}              # {tên: giá trị muốn} chưa vào được camera ở lần nạp gần nhất

    def _wait(self, why):
        if why != self.said:
            self.said = why
            self.log(f"v4l2 tu nap: cho – {why}")
        return False

    def _save_state(self, **kw):
        d = dict(kw, boot_id=_boot_id(), event=self.event, loaded_at=self.now_fn().isoformat(timespec="seconds"))
        try:
            os.makedirs(os.path.dirname(self.state_path), exist_ok=True)
            with open(self.state_path + ".tmp", "w", encoding="utf-8") as fh:
                json.dump(d, fh, ensure_ascii=False)
            os.replace(self.state_path + ".tmp", self.state_path)
        except OSError as e:
            self.log(f"v4l2 tu nap: khong ghi duoc trang thai: {e}")

    def poll(self):
        """-> True nếu vừa ghi vào camera."""
        ident = self.ident_fn(self.device)
        if ident is None:
            if self.done is not None:
                self.done, self.event = None, "cam_lai"
                self.log("v4l2 tu nap: camera da rut")
            return False
        if ident == self.done:
            return False
        if self.done is not None:               # rút - cắm nhanh hơn một vòng theo dõi
            self.event = "cam_lai"
        why = self.lock_fn() if self.lock_fn else ""
        if why:
            return self._wait(why)
        name, doc = pick_newest_saved(self.folder)
        if name is None:
            self.done = ident
            self.log(f"v4l2 tu nap: khong co file hop le trong {self.folder}")
            self._save_state(file=None, lech=[])
            return False
        try:
            with WRITE_LOCK:
                now = self.read_fn()            # camera phải đọc được rồi mới ghi
                plan, skip = plan_writes(doc["controls"], now)
                results, after, bad, held = apply_verified(self.device, plan, self.read_fn, self.set_fn)
        except (OSError, ValueError, subprocess.SubprocessError) as e:
            return self._wait(f"khong doc duoc camera: {e}")
        held = set(held)
        # giá trị file bị driver từ chối (ngoài menu / khoảng) cũng phải cảnh báo
        bad = bad + [{"name": q["name"], "want": q["value"], "got": (after.get(q["name"]) or {}).get("value")}
                     for q in skip if is_writable(q["name"]) and q["name"] in now]
        self.lech = {r["name"]: r["want"] for r in bad}
        self.done, self.said = ident, ""
        self.log(f"v4l2 tu nap ({self.event}): file {name}, luu luc {doc.get('time')}, "
                 f"khop {len(plan) - len(bad) - len(held)}/{len(plan)} control")
        for r in bad:
            msg = next((w["msg"] for w in reversed(results) if w["name"] == r["name"]), "")
            self.log(f"v4l2 tu nap: KHONG KHOP {r['name']}: muon {r['want']}, doc {r['got']} {msg}".rstrip())
        if held:
            self.log("v4l2 tu nap: che do tu dong dang giu: " + ", ".join(sorted(held)))
        self._save_state(file=name, lech=[r["name"] for r in bad])
        return True


# ------------------------------------------------------------------------------------- luồng theo dõi
class V4l2Monitor:
    """Đọc control mỗi POLL_S – CHỈ ĐỌC, KHÔNG tự lưu file. Khác lần đọc trước -> chờ SETTLE_S, đọc lại,
    sinh sự kiện banner (không ghi đĩa). Lưu file chỉ khi người dùng bấm nút (app.py gọi `save`).
    read_fn() -> văn bản dạng `v4l2-ctl -l` (thay được khi test / giả lập). stats_fn() -> dict thống kê hiện tại."""

    def __init__(self, device, folder=HIST_DIR, stats_fn=lambda: None, read_fn=None, now_fn=None, set_fn=None):
        self.device = device
        self.set_fn = set_fn or _set_ctrl      # chỉ dùng khi người dùng bấm "Tải cấu hình đang chọn"
        self.folder = folder
        self.stats_fn = stats_fn
        self.read_fn = read_fn or self._read_v4l2
        self.now_fn = now_fn or (lambda: dt.datetime.now(TZ))
        self.lock = threading.Lock()
        self.controls = None
        self.error = ""
        self.event = None          # {id, time, changes: [...]} – sự kiện đổi gần nhất cho banner (KHÔNG lưu file)
        self.prev = None           # control của lần ĐỌC trước (so sánh trong bộ nhớ, không đọc đĩa)
        self.n_event = 0
        self.baseline_fz = None    # focus/zoom của snapshot cũ nhất (gốc kiểm 'KHÔNG đổi')
        self.stop = threading.Event()
        self.auto = None           # AutoLoader – chỉ Agvtag chạy thật gắn vào (1.8.4)
        self.lech = {}             # {tên: giá trị muốn} đã ghi mà camera không nhận -> cảnh báo đỏ
        self.dang_do = lambda: False   # đang tự chỉnh (tu_chinh.py): giá trị thử đổi liên tục, không báo banner

    def canh(self, ctrls=None):
        """Dòng cảnh báo đỏ; tự hết khi camera đã đúng giá trị muốn. "" = không có gì."""
        ctrls = ctrls or self.controls or {}
        for n, want in list(self.lech.items()):
            if (ctrls.get(n) or {}).get("value") == want:
                self.lech.pop(n, None)
        if not self.lech:
            return ""
        return "CAMERA LỆCH: " + ", ".join(
            f"{n} muốn {want}, đang {(ctrls.get(n) or {}).get('value', '?')}" for n, want in self.lech.items())

    def _read_v4l2(self):
        r = subprocess.run(["v4l2-ctl", "-d", self.device, "-L"], capture_output=True, text=True, timeout=5)
        if r.returncode != 0:
            raise OSError((r.stderr or r.stdout).strip() or f"v4l2-ctl ma loi {r.returncode}")
        return r.stdout

    def read(self):
        ctrls = parse_ctrls(self.read_fn())
        if not ctrls:
            raise OSError("v4l2-ctl khong tra control nao")
        return ctrls

    def latest_file(self):
        names = list_snapshots(self.folder)
        return names[0] if names else None

    def baseline_focus_zoom(self):
        """Snapshot CŨ NHẤT có control focus/zoom -> {tên: control} (gốc để kiểm 'focus / zoom KHÔNG đổi')."""
        for n in reversed(list_snapshots(self.folder)):
            try:
                c = load_snapshot(self.folder, n).get("controls", {})
            except (OSError, ValueError):
                continue
            fz = {k: v for k, v in c.items() if re.search(r"focus|zoom", k, re.I)}
            if fz:
                return fz
        return None

    def save(self, ctrls, reason, note="", duoi=""):
        """Lưu MỘT file cấu hình (chỉ khi người dùng bấm nút); trả (tên file, danh sách đổi so với file trước).
        Tên trùng -> cộng 1 giây tới khi còn trống: KHÔNG BAO GIỜ ghi đè."""
        os.makedirs(self.folder, exist_ok=True)
        prev_name = self.latest_file()
        prev = None
        if prev_name:
            try:
                prev = load_snapshot(self.folder, prev_name).get("controls")
            except (OSError, ValueError):
                prev = None
        now = self.now_fn()
        name = snapshot_name(now, duoi)
        # 2 lần trong cùng 1 giây (kể cả khác đuôi: `pick_newest_saved` so theo giây)
        while any(os.path.exists(os.path.join(self.folder, snapshot_name(now, d))) for d in ("", "_tu_chinh")):
            now += dt.timedelta(seconds=1)
            name = snapshot_name(now, duoi)
        changes = diff_controls(prev, ctrls) if prev is not None else []
        doc = {"time": now.isoformat(timespec="seconds"), "device": self.device, "reason": reason,
               "note": str(note or ""), "prev_file": prev_name, "changed": changes,
               "stats": self.stats_fn(), "controls": ctrls}
        tmp = os.path.join(self.folder, "." + name + ".tmp")
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(doc, fh, ensure_ascii=False, indent=1)
        os.replace(tmp, os.path.join(self.folder, name))
        return name, changes

    def step(self, settle=True):
        """1 vòng CHỈ ĐỌC: đọc control, so với lần đọc trước. Khác -> sự kiện banner (KHÔNG lưu file)."""
        if self.auto is not None and self.auto.poll():
            self.prev = None                         # thay đổi do tự nạp: không báo banner
            self.lech = dict(self.auto.lech)
        ctrls = self.read()
        with self.lock:
            self.controls, self.error = ctrls, ""
        if self.baseline_fz is None:
            self.baseline_fz = self.baseline_focus_zoom()
        if self.dang_do():
            self.prev = None
            return None
        prev, self.prev = self.prev, ctrls
        if prev is None or not diff_controls(prev, ctrls):
            return None
        if settle:
            time.sleep(SETTLE_S)                     # chờ ảnh kịp đổi rồi đọc lại (gợi ý tính theo giá trị mới)
            ctrls = self.read()
            with self.lock:
                self.controls = ctrls
            self.prev = ctrls
        changes = diff_controls(prev, ctrls)
        if not changes or self.dang_do():
            return None
        self.n_event += 1
        ev = {"id": f"{self.n_event}-{self.now_fn().strftime('%H%M%S')}", "time": self.now_fn().strftime("%H:%M:%S"),
              "changes": changes, "text": [format_change(c) for c in changes]}
        with self.lock:
            self.event = ev
        return ev

    def run(self):
        while not self.stop.is_set():
            try:
                self.step()
            except Exception as e:                  # noqa: BLE001 – báo lên trang
                with self.lock:
                    self.error = f"{type(e).__name__}: {e}"
            self.stop.wait(POLL_S)

    def start(self):
        threading.Thread(target=self.run, daemon=True).start()
        return self


def default_device():
    """Thiết bị camera: ID_CAM trong ~/.bashrc.d/00-config.sh (cùng nguồn với Camcfinfo), không có -> /dev/video0."""
    try:
        with open(os.path.expanduser("~/.bashrc.d/00-config.sh"), encoding="utf-8") as fh:
            for ln in fh:
                m = re.match(r'\s*ID_CAM=["\']?([^"\'\s]+)', ln)
                if m:
                    return m.group(1)
    except OSError:
        pass
    return "/dev/video0"


SIM_TEXT = """
User Controls

                     brightness 0x00980900 (int)    : min=-128 max=127 step=1 default=0 value=-30
                           gain 0x00980913 (int)    : min=0 max=63 step=1 default=32 value={gain}
Camera Controls

                  auto_exposure 0x009a0901 (menu)   : min=0 max=3 default=3 value=1 (Manual Mode)
				1: Manual Mode
				3: Aperture Priority Mode
         exposure_time_absolute 0x009a0902 (int)    : min=1 max=5000 step=1 default=313 value={exp}
"""


class SimCamera:
    """Camera giả lập (`Agvtag sim`): exposure tự đổi 150 <-> 300 mỗi 20 s để thấy banner. GHI control thì
    nhận giá trị thật và NGỪNG tự đổi – để thử nút "Tải cấu hình đang chọn" mà KHÔNG chạm camera thật."""

    def __init__(self):
        self.t0 = time.monotonic()
        self.state = {"gain": 1, "exp": None}        # exp = None: còn tự đổi theo thời gian

    def read(self):
        exp = self.state["exp"]
        if exp is None:
            exp = 150 if int((time.monotonic() - self.t0) / 20) % 2 == 0 else 300
        text = SIM_TEXT.format(gain=self.state["gain"], exp=exp)
        for n in ("brightness", "auto_exposure"):
            if n in self.state:
                text = re.sub(rf"(?m)^(\s*{n}\s.*value=)-?\d+.*$", rf"\g<1>{self.state[n]}", text)
        return text

    def set(self, device, name, value):
        if name == "gain":
            self.state["gain"] = int(value)
        elif name == "exposure_time_absolute":
            self.state["exp"] = int(value)
        elif name in ("brightness", "auto_exposure"):
            self.state[name] = int(value)
        return 0, ""
