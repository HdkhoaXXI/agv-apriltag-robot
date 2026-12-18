#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""In khối yaml cho MỘT tag AprilTag mới dán lên tường (CHỈ IN – không bao giờ tự ghi apriltag.yaml).

Người dùng tự chép khối in ra vào `pi_nav/config/apriltag.yaml` mục `tags:`. Tool kiểm trước:
  - ID nằm trong dải họ tag36h11 (0..586) và chưa có trong bảng tag;
  - toạ độ dọc tường nằm trong phòng thật (map.room_* của apriltag.yaml);
  - hướng mặt tag (xt / yt / zt) đúng với tường đã chọn – pháp tuyến −zt chỉ VÀO phòng;
  - nạp thử bảng tag đã thêm bằng chính navconfig.load_config (file tạm, xoá ngay; yaml thật KHÔNG bị đụng).

Hai cách khai hướng mặt tag (chọn MỘT):
  - `--tuong +x|-x|+y|-y --doc-tuong MM`: tag dán song song 1 trong 4 tường -> in vector xt / yt / zt;
  - `--yaw ĐỘ --x MM --y MM`: tag dán nghiêng góc TUỲ Ý -> in `yaw_deg`. yaw = hướng PHÁP TUYẾN mặt tag
    (chiều nhìn VÀO phòng) so với +x bản đồ, dương = ngược chiều kim đồng hồ (tường +x nhìn về −x -> 180).
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PI_NAV = os.path.dirname(HERE)
REPO = os.path.dirname(PI_NAV)
for _p in (PI_NAV, os.path.join(REPO, "pi_link")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from agvlink.help_fmt import make_parser              # noqa: E402
import navconfig                                      # noqa: E402
from tag_table import (TAG36H11_MAX, WALL_TOL_MM, WALLS, build_tag, build_tag_yaw,   # noqa: E402,F401
                       check_common, check_with_loader, load_yaml, room_bounds_mm, tag_axes, yaml_line)

def fix_argv(argv):
    """Cho phep go '--tuong -y': argparse coi '-y' la tuy chon, nen gop lai thanh '--tuong=-y'."""
    out, i = [], 0
    while i < len(argv):
        v = argv[i]
        if v == "--tuong" and i + 1 < len(argv) and argv[i + 1] in WALLS:
            out.append("--tuong=" + argv[i + 1])
            i += 2
            continue
        out.append(v)
        i += 1
    return out


def main(argv=None):
    ap = make_parser(
        "add_tag.py", "In khoi yaml cho 1 tag AprilTag moi (CHI IN, khong ghi apriltag.yaml)",
        dung=["python3 pi_nav/tools/add_tag.py --id N --tuong +x|-x|+y|-y --doc-tuong MM --z MM [--size MM]",
              "python3 pi_nav/tools/add_tag.py --id N --yaw DO --x MM --y MM --z MM [--size MM]",
              "python3 pi_nav/tools/add_tag.py --help"],
        vi_du=[("... --id 7 --tuong +y --doc-tuong -600 --z 470",
                "tag ID7 tren tuong +y, x = -600 mm, cao 470 mm"),
               ("... --id 12 --tuong -x --doc-tuong 300 --z 465 --size 168.5",
                "tag ID12 tren tuong -x, y = 300 mm"),
               ("... --id 8 --yaw 179.5 --x 1355 --y -575 --z 465",
                "tag ID8 dan nghieng: phap tuyen 179,5 do (gan tuong +x)")],
        luu_y=["CHI IN ra man hinh. Nguoi dung tu chep khoi yaml vao pi_nav/config/apriltag.yaml muc tags:.",
               "Chi them tag DA DAN THAT va DA DO THUOC – bang tag khong duoc co toa do gia.",
               "Chon MOT cach khai huong: --tuong + --doc-tuong (song song tuong, in vector xt/yt/zt),"
               " hoac --yaw + --x + --y (goc tuy y, in yaw_deg).",
               "yaw = huong PHAP TUYEN mat tag (chieu nhin VAO phong) so voi +x ban do, duong = nguoc chieu"
               " kim dong ho; tuong +x nhin ve -x = 180, tuong +y nhin ve -y = -90.",
               "Toa do doc tuong = thanh phan DOC theo mat tuong cua TAM tag (tuong +x/-x -> y; +y/-y -> x).",
               "z = san -> TAM o den vien ngoai; size = canh VIEN DEN ngoai cung.",
               "Chep xong: chay python3 pi_map/gen_default.py (agv-loc / Agvtag tu nap lai bang tag). Co the them tren web: the Tag cua Agvmap."],
        xem_them=["pi_nav/README.md", "pi_nav/config/apriltag.yaml"])
    ap.add_argument("--id", type=int, required=True, help=f"ID tag (0..{TAG36H11_MAX} cua ho tag36h11)")
    ap.add_argument("--tuong", choices=sorted(WALLS), help="Tuong dan tag: +x, -x, +y hoac -y (cach 1)")
    ap.add_argument("--doc-tuong", type=float, metavar="MM",
                    help="Cach 1: toa do TAM tag doc theo tuong (mm): tuong +x/-x -> y, tuong +y/-y -> x")
    ap.add_argument("--yaw", type=float, metavar="DO",
                    help="Cach 2: huong phap tuyen mat tag (do, nhin VAO phong) – goc tuy y")
    ap.add_argument("--x", type=float, metavar="MM", help="Cach 2: x cua TAM tag tren ban do (mm)")
    ap.add_argument("--y", type=float, metavar="MM", help="Cach 2: y cua TAM tag tren ban do (mm)")
    ap.add_argument("--z", type=float, required=True, metavar="MM", help="San -> tam o den vien ngoai (mm)")
    ap.add_argument("--size", type=float, default=168.5, metavar="MM",
                    help="Canh vien den ngoai cung (mac dinh: 168.5)")
    ap.add_argument("--config", default=navconfig.DEFAULT_CONFIG, help="Duong dan apriltag.yaml (chi DOC)")
    ap.add_argument("--ghi-chu", default="", help="Ghi chu cuoi dong yaml (mac dinh: tu sinh)")
    a = ap.parse_args(fix_argv(list(argv if argv is not None else sys.argv[1:])))

    cach1 = [t for t, v in (("--tuong", a.tuong), ("--doc-tuong", a.doc_tuong)) if v is not None]
    cach2 = [t for t, v in (("--yaw", a.yaw), ("--x", a.x), ("--y", a.y)) if v is not None]
    if cach1 and cach2:
        ap.error("khai trung huong tag: %s (cach 1) khong dung cung %s (cach 2) – chon MOT cach"
                 % (", ".join(cach1), ", ".join(cach2)))
    if not cach1 and not cach2:
        ap.error("thieu huong tag: dung --tuong + --doc-tuong, hoac --yaw + --x + --y")
    if cach1 and len(cach1) != 2:
        ap.error("cach 1 can CA --tuong va --doc-tuong")
    if cach2 and len(cach2) != 3:
        ap.error("cach 2 can CA --yaw, --x va --y")

    doc = load_yaml(os.path.expanduser(a.config))
    if cach2:
        row, loi, canh_bao = build_tag_yaw(a.id, a.x, a.y, a.yaw, a.z, a.size, doc)
        wall_mm = None
    else:
        row, wall_mm, loi, canh_bao = build_tag(a.id, a.tuong, a.doc_tuong, a.z, a.size, doc)
    if not loi:
        loi = check_with_loader(row, doc, a.config)

    print(f"Bang tag hien co ({a.config}): "
          f"{', '.join('ID%d' % int(t['id']) for t in (doc.get('tags') or [])) or '(trong)'}")
    if wall_mm is None:
        print(f"Tag nghieng: yaw = {a.yaw:+.2f}° (phap tuyen vao phong), tam tag "
              f"({row['x_mm']:+.0f}, {row['y_mm']:+.0f}) mm")
    else:
        print(f"Tuong {a.tuong}: toa do phap tuyen = {wall_mm:+.0f} mm (map.room_* cua yaml)")
    for w in canh_bao:
        print("CANH BAO: " + w)
    if loi:
        for e in loi:
            print("LOI: " + e)
        print("\nKhong in khoi yaml vi cau hinh se KHONG nap duoc.")
        return 1

    if wall_mm is None:
        ghi_chu = a.ghi_chu or (f"tag nghieng, yaw {a.yaw:+.2f}° (phap tuyen vao phong); z do thuoc"
                                f" (san -> tam o den vien ngoai) – THEM TAY, nho ghi ngay do")
    else:
        ghi_chu = a.ghi_chu or (f"tuong {a.tuong} = {wall_mm:+.0f} mm; z do thuoc (san -> tam o den vien ngoai)"
                                f" – THEM TAY, nho ghi ngay do")
    print("\nOK: nap thu bang tag da them DAT. Chep dong duoi vao muc 'tags:' cua apriltag.yaml:\n")
    print(yaml_line(row, a.tuong, ghi_chu))
    print("\nSau khi chep: python3 pi_map/gen_default.py (agv-loc / Agvtag tu nap lai bang tag)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
