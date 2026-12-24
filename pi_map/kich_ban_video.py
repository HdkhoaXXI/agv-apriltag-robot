# -*- coding: utf-8 -*-
"""KỊCH BẢN VIDEO (người dùng yêu cầu 2026-12-20) – chọn mốc / chặng cho các cảnh quay, THUẦN TÍNH.

Mọi toạ độ ĐỌC TỪ BẢN ĐỒ ĐANG DÙNG (máy chủ giữ: `~/agv_maps/ban_do_dang_dung`), không viết cứng:
  - diện tích chạy `khung_chay` -> ô lập đường (`tuong_phong.o_lap`, đúng phép kiểm `gridPlanOk` của firmware);
  - hình chướng ngại đã vẽ -> ô / cạnh bị chặn (`lap_duong.BanDoChan`, đúng bán kính xe + lề của pi_map);
  - mã khung (`xuat_phong.ma_khung`) để Agvtest đối chiếu với `$EVT,ROOM` của xe.

Module này KHÔNG mở socket, KHÔNG gửi lệnh, KHÔNG ghi file: Agvtest hỏi nó "chạy ở đâu", rồi tự in lệnh
và chờ người dùng bấm Enter.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
for _p in (str(HERE), str(HERE.parent / "pi_nav")):
    if _p not in sys.path:
        sys.path.append(_p)

import lap_duong                                                      # noqa: E402
import map_store                                                      # noqa: E402
import tuong_phong                                                    # noqa: E402
import xuat_phong                                                     # noqa: E402

N_MOC = 4
DAI_CHANG_MIN = 3            # chặng thẳng cho cảnh ToF / cản: >= 3 ô (0,75 m) mới đủ để xe vào tốc độ


class BanDo:
    """Bản đồ đang dùng + các ô chạy được. `loi` != "" nghĩa là KHÔNG dùng để chạy được."""

    def __init__(self, ten="", khung=None, hinh=(), ma="", co_file_hinh=False):
        self.ten, self.khung, self.hinh, self.ma = ten, khung, list(hinh), ma
        self.co_file_hinh = co_file_hinh
        self.bd = lap_duong.BanDoChan(self.hinh, khung=khung) if khung else None
        self.loi = "" if self.bd and self.o_trong() else "khong co o nao chay duoc"

    def o_trong(self):
        """Ô lập đường được và không bị hình chặn (thứ tự cố định)."""
        return sorted(self.bd.o_lap - self.bd.o) if self.bd else []

    def tam(self, o):
        return lap_duong.tam(o)


def doc_ban_do():
    """Bản đồ đang dùng trên máy chủ pi_map. Không đọc được -> BanDo rỗng (loi != "")."""
    try:
        d = map_store.dang_dung()
        khung = d["khung"]
        h = map_store.load_obstacles(d["file"])
        return BanDo(d.get("name") or d["file"], khung, h["hinh"], xuat_phong.ma_khung(khung),
                     bool(h["co_file"]))
    except Exception as e:                                           # noqa: BLE001 – thiếu file / hỏng
        bd = BanDo()
        bd.loi = "khong doc duoc ban do dang dung: %s" % e
        return bd


# ---------------------------------------------------------------- chọn mốc
def _xa_nhat(ds, da_chon):
    """Ô xa các ô đã chọn nhất (khoảng cách tới ô gần nhất là lớn nhất); hoà thì theo thứ tự ô."""
    def khoa(c):
        xa = min(math.dist(c, k) for k in da_chon) if da_chon else 0.0
        return (-round(xa, 6), c[0], c[1])
    return min(ds, key=khoa)


def chon_moc(bd: BanDo, n=N_MOC):
    """`n` mốc trải rộng trong diện tích chạy, mọi chặng (kể cả chặng khép về mốc a) đều có đường.

    -> (danh sách ô, "") hoặc ([], lý do). Mốc a = ô XUẤT PHÁT (xe phải được đặt ở đó)."""
    if bd.loi:
        return [], bd.loi
    trong = bd.o_trong()
    if len(trong) < n:
        return [], "chi co %d o chay duoc (can >= %d)" % (len(trong), n)
    # Bắt đầu từ ô gần tâm diện tích chạy nhất: chỗ dễ đặt xe, ít sát tường.
    tx = sum(c[0] for c in trong) / len(trong)
    ty = sum(c[1] for c in trong) / len(trong)
    chon = [min(trong, key=lambda c: (round(math.dist(c, (tx, ty)), 6), c[0], c[1]))]
    con = [c for c in trong if c not in chon]
    while len(chon) < n and con:
        c = _xa_nhat(con, chon)
        con.remove(c)
        if bd.bd.duong(chon[-1], c) is None:                 # không tới được thì thử ô khác
            continue
        chon.append(c)
    if len(chon) < n:
        return [], "khong lap du %d moc co duong di" % n
    _, loi = lap_duong.kiem_tuyen(bd.bd, chon, khep=True)
    if loi:
        return [], loi
    return chon, ""


def chang_thang(bd: BanDo, dai_min=DAI_CHANG_MIN):
    """Chặng THẲNG dài nhất (cùng hàng hoặc cùng cột, không hình chặn) -> ((o_dau, o_cuoi), "")."""
    if bd.loi:
        return None, bd.loi
    trong = set(bd.o_trong())
    tot, dai = None, 0
    for c in sorted(trong):
        for dx, dy in ((1, 0), (0, 1)):
            k = 1
            while (c[0] + dx * k, c[1] + dy * k) in trong and \
                    frozenset(((c[0] + dx * (k - 1), c[1] + dy * (k - 1)),
                               (c[0] + dx * k, c[1] + dy * k))) not in bd.bd.canh:
                k += 1
            if k - 1 > dai:
                tot, dai = (c, (c[0] + dx * (k - 1), c[1] + dy * (k - 1))), k - 1
    if tot is None or dai + 1 < dai_min:
        return None, "khong co chang thang dai >= %d o" % dai_min
    return tot, ""


def diem_goto(bd: BanDo, a, b):
    """Các ô phải gửi `goto` để đi từ ô `a` tới ô `b` (tránh hình, như lap_duong của pi_map).

    -> (danh sách ô, "") hoặc ([], lý do). Hai ô liền nhau trong danh sách luôn cùng hàng / cùng cột."""
    duong = bd.bd.duong(a, b) if bd.bd else None
    if duong is None:
        return [], "khong co duong tu %s toi %s" % (a, b)
    return lap_duong.diem_re(duong), ""


def _diem(o, ten=""):
    """Một điểm cho Agvtest: ô lưới + tâm ô (mm). Agvtest chỉ dùng `mm` để dựng lệnh `goto`."""
    x, y = lap_duong.tam(o)
    return {"o": tuple(o), "mm": (int(round(x)), int(round(y))), "ten": ten}


def ke_hoach(bd: BanDo = None):
    """Gói số liệu cho Agvtest: mốc, chặng thẳng, các điểm GOTO từng chặng (kèm tâm ô theo mm).

    -> dict {ban_do, ma, moc, chang, chang_thang, loi}. `loi` != "" thì Agvtest chỉ hiện cảnh V0/V1."""
    bd = bd or doc_ban_do()
    ra = {"ban_do": bd.ten, "ma": bd.ma, "co_file_hinh": bd.co_file_hinh, "n_hinh": len(bd.hinh),
          "moc": [], "chang": [], "chang_thang": None, "loi": bd.loi}
    if bd.loi:
        return ra
    moc, loi = chon_moc(bd)
    if loi:
        ra["loi"] = "chon moc: " + loi
        return ra
    ten = [chr(ord("a") + k) for k in range(len(moc))]
    ra["moc"] = [_diem(o, t) for o, t in zip(moc, ten)]
    for k, (a, b) in enumerate(zip(moc, moc[1:] + [moc[0]])):
        diem, loi = diem_goto(bd, a, b)
        if loi:
            ra["loi"] = "chang %s -> %s: %s" % (ten[k], ten[(k + 1) % len(moc)], loi)
            return ra
        ra["chang"].append({"tu": ten[k], "den": ten[(k + 1) % len(moc)],
                            "o_tu": tuple(a), "o_den": tuple(b),
                            "diem": [_diem(c) for c in diem]})
    ct, loi = chang_thang(bd)
    if loi:
        ra["loi"] = "chang thang: " + loi
        return ra
    ra["chang_thang"] = {"tu": _diem(ct[0]), "den": _diem(ct[1])}
    return ra
