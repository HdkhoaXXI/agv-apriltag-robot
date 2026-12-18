# -*- coding: utf-8 -*-
"""Bộ tình huống cố định cho hồi quy khung mặc định (2.0.0): dùng được cả với mã lập đường 1.8.5 (không có
tham số `khung`) lẫn mã mới. `chay(L, M, **kw)` -> (số tình huống, sha256 của mọi kết quả)."""
import hashlib
import random


def tinh_huong(L, M, hinh, mocs, vi_tri, **kw):
    bd = L.BanDoChan(hinh, 150, 50, **kw)
    o = L.o_cua(*vi_tri)
    ra = [sorted(bd.o), sorted(sorted(c) for c in bd.canh)]
    ra.append(L.ke_hoach(bd, vi_tri[0], vi_tri[1], mocs[0]))
    ra.append(L.kiem_tuyen(bd, mocs, o, False))
    ra.append(M.mo_phong(bd, bool(hinh), [(m, 90 if k == 1 else 0) for k, m in enumerate(mocs)],
                         vi_tri[0], vi_tri[1], 0.3))
    return repr(ra)


def xe_bi_chan(L, hinh, vi_tri, **kw):
    """Xe (hoặc ô xuất phát mà `kiem_tuyen` ở trên dùng) đang đứng trong ô bị chướng ngại chặn."""
    bd = L.BanDoChan(hinh, 150, 50, **kw)
    o = L.o_cua(*vi_tri)
    return o in bd.o or L.o_cua(*o) in bd.o


def chay(L, M, n=400, bo_xe_bi_chan=False, **kw):
    r = random.Random(20261204)
    h = hashlib.sha256()
    dem = 0
    for _ in range(n):
        hinh = []
        for _k in range(r.randint(0, 4)):
            x, y = r.randint(-1500, 1300), r.randint(-1000, 1150)
            hinh.append({"type": r.choice(["rect", "line"]), "width_mm": r.choice([20, 50, 100]),
                         "points": [[x, y], [x + r.randint(20, 400), y + r.randint(20, 400)]]})
        mocs = [(r.randint(1, 9), r.randint(1, 6)) for _k in range(r.randint(1, 4))]
        vi_tri = (r.randint(-1300, 1050), r.randint(-700, 850))
        if bo_xe_bi_chan and xe_bi_chan(L, hinh, vi_tri, **kw):
            continue
        h.update(tinh_huong(L, M, hinh, mocs, vi_tri, **kw).encode())
        dem += 1
    return dem, h.hexdigest()
