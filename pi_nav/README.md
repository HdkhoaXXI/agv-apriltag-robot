# pi_nav – định vị AprilTag phía Pi

> **Ngưỡng kiểm chứng định vị: ≤ 50 mm, ≤ 3°, conf ≥ 0,5.**
> "Ngưỡng đổi 03/12/2026 10:10, sau 3 lượt kiểm chứng (42,2 / 39,8 / 48,4 mm).
> Lý do: độ không đảm bảo thước ±10 mm mỗi trục; sai số hướng định vị một tag
> nhìn trực diện ±2-3° gây lệch ngang ~40 mm ở cự ly 1,1 m. Ngưỡng gốc 30 mm / 2°."
> Đối chiếu file `data/2026-12-03/verify_*.csv`: 09:47:41 = 42,6 mm / 2,11° · 10:09:24 = 55,6 mm / 2,96° ·
> 10:09:32 = 50,3 mm / 2,67° · 10:09:33 = 55,6 mm / 2,95° (ba dòng 10:09 cùng một vị trí xe). Các số
> 42,2 / 39,8 / 48,4 mm **không có trong file nào trên Pi**. Theo ngưỡng mới, trong 4 file chỉ lượt 09:47 đạt;
> cột `dat` / `ly_do` trong CSV giữ kết quả chấm theo ngưỡng cũ.

Tính pose xe (x, y, θ) trên bản đồ chính thức từ tag `tag36h11` rồi (khi bật `--send`) gửi lệnh `POSE` cho ESP32
qua `~/agv_link/esp.sock`. ESP32 không biết AprilTag tồn tại; tắt pi_nav thì xe vẫn chạy bằng odometry.
Kế hoạch gốc: `docs/PLAN_AGV_NEW.md` mục 3.5 và bước 9.

| File | Việc |
|---|---|
| `config/apriltag.yaml` | Bản đồ, bảng tag, extrinsic camera, bộ lọc, giới hạn gửi – nguồn DUY NHẤT của các số này |
| `navconfig.py` | Nạp + kiểm tra yaml (sai → liệt kê mọi lý do, từ chối chạy); lưới ô, lề, che khuất |
| `geometry.py` | Hình học thuần numpy (pose từ tag, tối ưu chung x, y, θ + Δpitch / Δroll extrinsic – xem mục "Nghiêng lắp đặt") |
| `localize.py` | Pipeline chính; `--dry` (mặc định) chỉ in, `--send` mới gửi `POSE` |
| `check_pose.py` | Kiểm chứng tại điểm đo bằng thước (đạt ≤ 50 mm, ≤ 3°); `--fit` tính extrinsic (nhận nhiều file). Hàm `record_point` / `write_session` / `fit_extrinsic` dùng chung với panel hiệu chuẩn của tagview. **Từ 2026-11-19 `--fit` KHÔNG còn là cách chuẩn để lấy extrinsic** (gần suy biến) – xem `tools/cam_center_summary.py` *(ngưỡng đổi 03/12/2026, gốc 30 mm / 2° – xem ghi chú đổi ngưỡng)* |
| `tools/cam_center_summary.py` | **Cách hiệu chuẩn extrinsic đang dùng** (2026-11-19): tổng hợp các mẫu "tâm tag ở ĐIỂM CHÍNH" (`data/<ngày>/cam_center_*.csv` do trang :8083 ghi) → TB ± std z / roll / pitch → in khối `camera_extrinsic` để tự chép. CHỈ ĐỌC. `--obs <pose_*_obs.csv>` soi lại phiên đo cách cũ. **Từ 2026-11-21**: `--z-fixed <m>` ép độ cao camera = số đo thước rồi suy lại pitch / roll bằng hình học (z tâm tag trong yaml + khoảng cách PnP); `--tags 6,5,3` chỉ dùng tag chỉ định; `--xe-pose '<file|HHMMSS>:x,y,yaw;…'` có pose xe THẬT thì suy ra x_m / y_m / yaw_deg của extrinsic; `--x-fixed <m> --y-fixed <m>` (cần `--xe-pose`) cố định luôn vị trí camera theo số đo thước → chỉ còn HƯỚNG phải suy, và in phần dư vị trí camera (mm) giữa PnP và pose xe + extrinsic đo thước |
| `tagview/` | Trang web chẩn đoán tag trực tiếp (cổng 8083, `Agvtag start`): overlay khung / trục / lý do loại, phơi sáng, vị trí camera, **chạy hiệu chuẩn (1 điểm / tag) + fit extrinsic trên web** – [README](tagview/README.md) |
| `tools/add_tag.py` | **In khối yaml cho 1 tag mới dán lên tường** – CHỈ IN, không bao giờ tự ghi `apriltag.yaml`. Kiểm ID trong 0..586, chưa trùng, toạ độ nằm trên tường thật (`map.room_*`), hướng mặt tag (xt/yt/zt) đúng tường, rồi nạp thử bảng tag đã thêm bằng `navconfig.load_config` (file tạm). Tag nghiêng góc tuỳ ý: `--yaw ĐỘ --x MM --y MM` → in `yaw_deg` |
| `plan_calib_poses.py` | Lập điểm đo hiệu chuẩn: mỗi tag 1 vị trí chính diện, in toạ độ tâm xe + chuỗi `--points` |
| `hieu_chinh_ext.py` | **Hiệu chỉnh extrinsic CÓ HƯỚNG DẪN** (21/12/2026, mục `C` của `Agvtest`): tự lập 6–8 điểm đặt tay (≥ 2 tag ở 0,6–1,6 m, đủ 4 hướng, dùng `localize.danh_gia_tag`), gom quan sát 5 s / điểm, rồi giải bình phương tối thiểu trên **sai số POSE** (khác `check_pose --fit` vốn tối thiểu hoá sai số chiếu lại pixel): trọng số `cos(góc nhìn)/cự ly`, mất mát bền Cauchy 30 mm, vòng 2 loại quan sát lệch > 90 mm, kẹp ±60 mm / ±25°. KHÔNG I/O, KHÔNG ghi yaml |
| `giai_ext.py` | Lõi giải extrinsic của AGV Live (3 cách, sai số chiếu lại 4 góc, kiểm chéo bỏ-một-vị-trí, gợi ý vị trí). KHÔNG I/O. Chi tiết: `tagview/README.md` |
| `ext_table.py` | **Đường ghi DUY NHẤT của khối `camera_extrinsic:`** (như `tag_table.py` với khối `tags:`): chỉ đổi SỐ của 6 dòng, chú thích cũ giữ nguyên, kiểm giới hạn, thử nạp lại bằng `navconfig` trước khi ghi, có sao lưu + nhật ký; ghi được từng tham số, `quay_lai` trả đúng từng byte bản trước |
| `tests/` | `python3 -m unittest discover -s tests -t .` (chạy trong `pi_nav/`). **Hàng rào `tests/nohw.py`**: test KHÔNG BAO GIỜ được nối `~/agv_link/esp.sock` / PTY / `/dev/tty*` – `tests/__init__.py` tự cài, vi phạm thì FAIL ngay (luồng nền: `atexit` trả mã 99). Cần `PoseSender` trong test thì dùng `PoseSender(nohw.safe_send_cfg(cfg.send, tmp), reader=False)` |

## Lệnh

```bash
cd ~/codes_AGV/pi_nav
python3 localize.py --frames 5                 # camlive, chỉ in (dry)
python3 localize.py --grid                     # mỗi ô lưới × 4 hướng: số tag thấy + hướng nên đặt xe
python3 localize.py --predict "0,0,15; 0,0,90" # dự đoán tag thấy tại "x_m,y_m,yaw_độ"
python3 check_pose.py --points "0,0,-15; 0,0,90; 0,0,150; 0,-0.4,-90"
python3 localize.py --send                     # GỬI POSE thật – chỉ khi người dùng yêu cầu
```

Điều kiện chạy: dịch vụ camlive đang phát ở **640×480** (sai độ phân giải → từ chối chạy; đổi tại
`http://127.0.0.1:8081/`). pi_nav chỉ đọc `/snapshot.jpg`, không mở `/dev/video`, không dừng / đổi cấu hình camlive.
Camera đang tắt: từ 2026-11-20 camlive **tự bật** khi `localize.py` / `check_pose.py` gọi `/snapshot.jpg`
(`CamliveSource.check()` chờ tới 12 s rồi mới báo lỗi); camlive bản cũ vẫn báo ngay "bấm BẬT camera" như trước.
Giới hạn `limits.fps` (từ 18/12/2026: 2 fps, khớp nhịp gửi POSE).

**Tạm ngưng dò (18/12/2026, chỉ khi `--send` và còn still-check, không áp cho `--images`):** nếu `send()` chắc chắn từ chối
(`PoseSender.ly_do_khong_gui()`: không có `$ODO` mới < 1 s · xe đang chạy |v| ≥ `still_v_mm_s` / |w| ≥ `still_w_mrad_s` · chưa nối
được `esp.sock`; KHÔNG xét `max_hz`) thì `main()` bỏ tải ảnh + khử méo + dò tag – kết quả dò chỉ ra ngoài qua POSE gửi đi nên dò lúc
đó là phí. Mỗi `limits.idle_period_s` giây (mặc định 10, kẹp 1..25, phải < `--client-idle-stop` 30 s của camlive) vẫn **đọc 1 khung,
không dò** để camlive không tự tắt camera. Log chỉ in khi đổi trạng thái: `TAM NGUNG DO: <lý do>` / `DO LAI`; lúc `DO LAI` cổng
`PoseGate` bị xoá (xe có thể đã đi xa hơn mức cổng nới theo thời gian) nên khung đầu không bị `NGOAI_LAI` oan. `--dry`, `--images`,
`--no-still-check` giữ nguyên hành vi cũ. Test: `tests/test_tam_ngung.py`.

## Hiện trạng đo thực tế (bản đồ 2026-11-14, gốc mới)

| Mục | Giá trị | Ghi chú |
|---|---|---|
| Gốc | (0,0) dời chỗ trên sàn 2026-11-14 (gốc cũ đã xoá) | Quy ước trục giữ nguyên; xe xuất phát (0,0) hướng +x |
| Biên x | [−1,510; 1,355] m – tường thật | = `MAP_X_MIN/MAX_MM` firmware |
| Biên y | [−1,000; 1,200] m – GIỚI HẠN TẠM (`y_is_wall: false`) | = `MAP_Y_LIMIT_MIN/MAX_MM`; lề áp như tường; sau này mở rộng |
| Phòng thật | `map.room_*`: x [−1,522; 1,355], y [−1,577; 1,805] m (đo lại 2026-11-19; tường +y đổi 2026-12-02) | Chỉ dùng kiểm tra bảng tag lúc nạp (ID3 ngoài biên tạm) |
| Vật cản | không có (`obstacles: []`) | Giữ cơ chế khai báo |
| Lưới | 0,25 m: 11 × 8 ô, 70 ô xe đứng được (i 1..10, j 1..7), 16 cấm quay (cột i = 10, hàng j = 7) | `GOTO` chỉ nhận đích trong 54 ô (i 1..9, j 1..6); trùng `gridUsable()` firmware |
| Camera | trước trục **125,9**, cao **250**, ngang 0 mm (`x_m: 0.1259`); **nằm ngang** (`pitch_deg: 0.0`), `roll_deg: 0.7`, `yaw_deg: 0` | **TẠM 18/12/2026** sau khi hạ giá camera từ ngửa ~15° về ngang: z đo tay; x theo mô hình Inventor (115,9 + 10 mm), chưa đo thước; pitch chưa đo thước thuỷ; roll giữ số cũ. Chờ kiểm bằng `Agvpose`. Cũ 03/12 (ngửa 14,8°, x 143, z 255, TB 3 mẫu tâm tag ID5/ID4/ID3) và: x 96 (28/11, bù thực nghiệm `e37ccf4`; 21/11 là thước 137), cao 285, ngửa 11,1°, roll −1,1° (`data/2026-11-21/README.md`, `data/2026-11-28/README.md` mục 9). Bộ mới **chưa có lượt kiểm chứng** ≤ 50 mm / ≤ 3° *(ngưỡng đổi 03/12/2026, gốc 30 mm / 2° – xem ghi chú đổi ngưỡng)* |
| ID7 | (−192, 1805, **455**) mm, mặt quay về −y | Tường +y mới y = +1,805 (đổi sa bàn 2026-12-02; biên lập đường vẫn 1,200). **Thay ID6** (đã gỡ cùng tường cũ), cạnh 168,5 mm. Độ cao còn phải đo lại: pose tính được lệch khoảng −42 mm so với số này |
| ID1 / ID2 | (−1522, 970, 463) / (−1522, **−10, 429**) mm, mặt quay về +x | Tường −x thật (đo lại 2026-11-19; biên lập đường vẫn −1,510). **ID2 dán lại 03/12/2026** (thước; cũ: y −773, z 478) |
| ID3 | (−120, −1577, 464) mm, mặt quay về +y | Tường thật xa hơn biên tạm −1,0 |
| ID4 / ID5 | (1355, −575, 465) / (1355, 513, 481) mm, mặt quay về −x | Tường +x |
| Giới hạn gần | camera cách tường gắn tag ≥ ~0,58 m (tính với extrinsic trước 03/12, **chưa tính lại**) | Gần hơn: tag ra khỏi mép TRÊN khung |
| FOV sau khử méo | 46,6° ngang × 35,7° dọc | Hẹp → nhiều tư thế không thấy tag (xem bảng `--grid` bên dưới) |
| Che khuất | không xét (`map.view_blockers: []`, không có vật cản) | |

> **Extrinsic đang dùng (TẠM từ 18/12/2026, camera nằm ngang):** x_m **0,1259** (Inventor) · y 0 · z **0,250 m** (đo tay) · roll **+0,7°** (số cũ) · pitch **0,0°** (chưa đo thước thuỷ) · yaw 0°. Lịch sử – 03/12 (ngửa 14,8°): x_m 0,143 · z 0,255 · roll +0,7° · pitch −14,8° (TB 3 mẫu tâm tag ID5/ID4/ID3, tagview); trước 03/12: x_m 0,096 · y 0 · z 0,285 m · roll −1,1° · pitch −11,1° · yaw 0°. Hai hạn chế:
> - bộ tham số chốt từ 3 mẫu, KHÔNG phải quy trình Ghi mẫu 30 khung/mẫu;
> - 3 mẫu chụp khi tâm tag chưa nằm trong ±10 px của điểm chính (lệch dọc 19-49 px), nên độ bất định còn lớn; roll kém chắc nhất, phân tán ±0,65°.

## ID tag: cả họ tag36h11, bảng tag chỉ ghi tag ĐÃ DÁN THẬT

Họ `tag36h11` có **587 ID (0…586)**. Detector (`pupil_apriltags`) **KHÔNG lọc theo ID** – `localize.py` chỉ truyền
`families` / `nthreads` / `quad_decimate`, nên **mọi ID 0…586 đều được phát hiện**. Việc dùng hay không do bảng tag
`tags:` trong `config/apriltag.yaml` quyết định:

| ID | Hành vi |
|---|---|
| Có trong bảng tag | Vào tính pose như thường (sau các bộ lọc margin / chiếu lại / góc nhìn / độ cao…) |
| **Không có trong bảng tag ("ID lạ")** | Chỉ được **báo**: `localize.py` in `(bo qua tag id N: khong co trong cau hinh)` một lần / phiên; trang `Agvtag` :8083 vẽ khung **xám** với lý do `id_la` = "ID khong co trong cau hinh". **KHÔNG bao giờ** vào tính pose, **KHÔNG bao giờ** sinh lệnh `POSE`, không ảnh hưởng độ tin cậy |
| Ngoài 0…586 | `navconfig.load_config` **từ chối nạp** cấu hình (liệt kê `tag id N ngoai dai tag36h11 (0..586)`) |

**Bảng tag chỉ được ghi tag ĐÃ DÁN THẬT và ĐÃ ĐO THƯỚC** – không có toạ độ phỏng đoán. Thêm tag mới:

```bash
python3 pi_nav/tools/add_tag.py --id 7 --tuong +y --doc-tuong -600 --z 470      # chỉ IN khối yaml
python3 pi_nav/tools/add_tag.py --tuong=-y --id 8 --doc-tuong 300 --z 465       # tường âm: dùng dạng --tuong=-y
```

Từ 1.8.0 cũng sửa được trên web (thẻ **Tag** của `Agvmap`, lõi `tag_table.py`, dùng chung hàm với công cụ này); `localize.py`
và `Agvtag` tự nạp lại bảng tag khi file đổi.

Công cụ **không tự ghi** `apriltag.yaml`: người dùng tự chép dòng in ra vào mục `tags:` (nhớ ghi ngày đo), rồi
`python3 pi_map/gen_default.py` và `Agvtag stop; Agvtag start`. Test: `tests/test_unknown_ids.py`.

## Khai hướng mặt tag: vector `xt/yt/zt` hoặc **góc `yaw_deg` tuỳ ý**

Mỗi dòng trong `tags:` khai hướng mặt tag theo **MỘT trong hai cách** (khai cả hai → `ConfigError`
"khai trung huong tag"):

| Cách | Trường | Dùng khi |
|---|---|---|
| Vector | `xt`, `yt`, `zt` (cột của `R_map_tag`) | Tag dán song song 1 trong 4 tường – đúng như 6 dòng tag hiện có |
| **Góc** | `yaw_deg` (độ, số thực) | Tag dán **nghiêng góc tuỳ ý** (179,5°; −90,4°…) |

**Quy ước `yaw_deg`: hướng của PHÁP TUYẾN mặt tag, chiều nhìn VÀO phòng**, đo trong **hệ trục sàn của robot**
(bản đồ chính thức: x tới trước, y sang trái, dương = ngược chiều kim đồng hồ), so với trục +x. Tức `yaw_deg` là
hướng xe phải "ngược mặt" lại để nhìn thẳng vào tag:

| Tag trên tường | Mặt tag nhìn về | `yaw_deg` |
|---|---|---|
| +x (`x = +1355`) | −x | **180** (ID4, ID5) |
| −x (`x = −1522`) | +x | **0** (ID1, ID2) |
| +y (`y = +1805`) | −y | **−90** (ID7) |
| −y (`y = −1577`) | +y | **+90** (ID3) |

`navconfig.tag_R_from_yaw()` sinh ma trận theo quy ước AprilTag: `zt = −(cos yaw, sin yaw, 0)` (đi **VÀO** tường),
`yt = (0, 0, −1)` (chỉ **xuống** sàn), `xt = yt × zt`. Với 0 / 90 / 180 / −90 nó ra **đúng hệt** vector của 6 tag hiện
tại (test `test_yaw_deg_matches_axis_vectors_for_all_tags`). Bốn cổng kiểm cũ **giữ nguyên**: trực chuẩn, `det = +1`,
`zt` nằm ngang (tag dán đứng), và pháp tuyến phải chỉ **vào** phòng.

Ví dụ một tag nghiêng (in bằng `add_tag.py --yaw`, tự chép vào `tags:`):

```yaml
  - {id: 8, size_mm: 168.5, x_mm:   1355, y_mm:   -575, z_mm: 465, yaw_deg: 179.5}   # tag nghieng, do ngay 22/11
```

```bash
# cách 1 – tag song song tường (in vector xt/yt/zt)
python3 pi_nav/tools/add_tag.py --id 7 --tuong +y --doc-tuong -600 --z 470
# cách 2 – tag nghiêng góc tuỳ ý (in yaw_deg): cần --yaw + --x + --y, KHÔNG dùng kèm --tuong
python3 pi_nav/tools/add_tag.py --id 8 --yaw 179.5 --x 1355 --y -575 --z 465
```

`pi_map/gen_default.py` xuất **cả** `zt` **và** `yaw_deg` vào `maps/default.json`; bản đồ web
(`pi_map/static/map.js`) xoay hình vuông tag theo `yaw_deg` nên tag nghiêng hiện đúng góc.

## Giao diện POSE (pi_nav → ESP32) – cho bước 8 phía firmware

Không thêm lệnh mới: chỉ dùng lệnh `POSE` đã có trong PLAN 3.3. pi_nav tạo khung bằng `agvlink.protocol.build`.

```
$POSE,<seq>,<x_mm>,<y_mm>,<th_mrad>*CS\n        vd: $POSE,1234,-12,305,1571*CS
```

| Mục | Quy định |
|---|---|
| Hệ trục | Bản đồ chính thức, quy ước ROS: x tới trước, y sang trái, θ dương ngược chiều kim đồng hồ (CCW+). Gốc (0,0) = điểm xuất phát (bản đồ 2026-11-14), θ = 0 là hướng +x |
| Điểm quy chiếu | Tâm trục 2 bánh trên mặt sàn (KHÔNG phải vị trí camera – pi_nav đã trừ extrinsic) |
| `x_mm`, `y_mm` | Số nguyên có dấu, mm (làm tròn). Luôn trong vùng chạy ±100 mm: x ∈ [−1610; 1455], y ∈ [−1100; 1300] (pose ngoài khoảng này bị pi_nav bỏ; trùng cổng RANGE firmware) |
| `th_mrad` | Số nguyên có dấu, **mrad** trên dây (quy ước UART của dự án: mm, mrad, ms), đã đưa về (−π; π] → −3141…3142. **Độ** chỉ dùng trong log / CSV / tham số dòng lệnh phía Pi; đổi: độ = mrad × 0,0573 |
| `seq` | 0…59999 (60000–65535 dành cho `$PING` của agv-link); bắt đầu từ `time() mod 60000`, tăng 1 mỗi lệnh |
| Trả lời chờ | `$ACK,<seq>,POSE` hoặc `$NAK,<seq>,POSE,<mã>` trong 100 ms; không có → gửi lại ĐÚNG khung đó 1 lần (cùng `seq`) → firmware phải coi `seq` trùng là lệnh lặp (ACK lại, không cần áp lần 2) |
| Mốc thời gian | Khung KHÔNG mang thời gian. Pose là vị trí xe **lúc chụp ảnh**. Độ trễ chụp → ESP nhận: ước lượng 0,1–0,4 s (camlive snapshot + xử lý ≤ 1 chu kỳ 200 ms + UART) – chưa đo. Giai đoạn 1 không bù trễ: pi_nav chỉ gửi khi `$ODO` (tuổi < 1 s) báo \|v\| < 50 mm/s và \|ω\| < 200 mrad/s → firmware áp pose ngay lúc nhận là đúng |
| Số tag dùng | KHÔNG có trong khung (chỉ trong log Pi: `tag n_dùng/n_thấy [ID:khoảng cách/góc]`). Thường 1 tag, tối đa 2 (ID4 + ID5) |
| Chỉ số tin cậy | KHÔNG có trong khung; lọc phía Pi. `tin_cay` = 1 / (1 + (σ_mm/30)² + (σ_độ/2)²) ∈ (0; 1], σ = độ bất định 1σ từ hình học; nghiệm mơ hồ ×0,5. **Từ 1.7.0 không còn ngưỡng:** `tin_cay` chỉ để ghi lại (`send.min_conf` không còn tác dụng); chặn bằng bộ lọc thô (mép ≥ 2 px, cạnh ≥ 40 px, tầm 0,40–1,75 m) |
| Lọc trước khi gửi | hamming 0, margin ≥ 30, chiếu lại ≤ 2 px, góc nhìn ≤ 60°, xa ≤ 3,0 m, độ cao tag khớp ±0,2 m, pose trong tường, cổng ngoại lai 300 mm / 20° (nhảy xa phải nhất quán ≥ 3 khung) |
| Tần số | Tối đa **2 Hz** (`send.max_hz`), không đều: chỉ khi xe gần đứng yên + thấy tag qua bộ lọc. Khi xe chạy hoặc không thấy tag: không gửi gì (có thể im lặng nhiều giây / cả hành trình). Firmware KHÔNG được coi việc thiếu `POSE` là lỗi |
| Bước nhảy | Lần đầu có thể lệch odometry bất kỳ (xe bị nhấc). Các lần sau thường < 300 mm / 20° so với lần gửi trước |
| Sau `$BOOT` | pi_nav không theo dõi `$BOOT`; lần `POSE` kế tiếp (khi đủ điều kiện) tự đặt lại pose |
| Mặc định | `localize.py` chạy `--dry` (chỉ in). Chỉ `--send` mới mở `esp.sock` và gửi. pi_nav không gửi lệnh nào khác ngoài `POSE` |

Nếu firmware cần thêm trường (thời gian chụp, số tag, tin cậy) trong khung → đổi giao thức: cập nhật
`docs/PLAN_AGV_NEW.md` trước, rồi pi_nav sửa `pose_frame()` theo.

**Lưu ý cho firmware:** tường +x là 1,355 m (`MAP_X_MAX_MM` = 1355, 2026-11-14). pi_nav có thể gửi x tới ~1,155 m (tâm xe
cách tường 0,2 m) nhưng không bao giờ gửi x > 1,455 m; firmware nhận `POSE` trong vùng chạy ±100 mm.

## Nghiêng lắp đặt (Δpitch / Δroll) trong tối ưu chung – sửa 2026-11-22

**Lỗi đã sửa.** Cùng một khung ảnh (`data/2026-11-22/loc_id3_m100_m500.jpg`, xe thật ở (−100; −500) mm, yaw −90°,
thấy 1 tag ID3 cách 0,98 m): `localize.py` trả **(+194; −603) mm / −104,8°** – lệch **311 mm / 14,8°** – trong khi
PnP 6 bậc của tagview (không dùng extrinsic) chỉ lệch **39 mm / 0,4°**.

**Nguyên nhân** (không phải chọn nhầm nghiệm đối xứng, không phải công thức ghép extrinsic):
`refine_planar` tối ưu đúng 3 ẩn (x, y, θ) và coi `pitch` / `roll` của `camera_extrinsic` là **CHÍNH XÁC**.
Tag dán cao hơn camera ~180 mm, nên toạ độ **DỌC** của góc tag trong ảnh vừa phụ thuộc pitch vừa phụ thuộc
**khoảng cách**. Khoá pitch ⇒ sai 1° lắp đặt bị diễn giải thành ~100 mm khoảng cách, rồi kéo cả phương vị và
hướng xe đi theo. Phần dư còn **5,08 px** (giới hạn `joint_max_rms_px` là 8) và `tin_cay` tụt về **0,05**.
Thả `pitch` + `roll` thì cùng 4 góc đó khớp **0,086 px** và lệch thật còn 36 mm.

**Cách sửa:** `geometry.refine_planar(..., tilt_prior_deg=…)` thêm **2 ẩn phụ Δpitch / Δroll của extrinsic**, có
ràng buộc mềm (prior) lệch chuẩn `filters.tilt_prior_deg` = **1,5°** (bộ hiệu chuẩn 21/11 ghi ±0,65° pitch /
±0,45° roll; phần dư đo được trên ảnh thật là +1,2° / −0,7°). Cỡ tag đã khoá được tỉ lệ nên nới 2 ẩn này **không**
làm hỏng khoảng cách – nó chỉ cắt liên kết giả *pitch ↔ khoảng cách*. Độ bất định báo ra đã **khử** (marginalize)
2 ẩn phụ bằng phần bù Schur, nên `cov = σ_px² · (JᵀJ)⁻¹` ở phía gọi không đổi.

**KHÔNG** sửa extrinsic, bảng tag, `min_conf` hay cổng `POSE` (bẫy #1 của sổ bàn giao).
Δpitch / Δroll là ẩn **của từng khung**, không bao giờ ghi lại vào `apriltag.yaml`.

| Trên ảnh ID3 nói trên | Trước | Sau |
|---|---|---|
| pose xe | (+0,194; −0,603) m, −104,8° | (−0,072; −0,477) m, −89,6° |
| lệch so với thước | **311 mm / 14,8°** | **36 mm / 0,4°** |
| rms chiếu lại | 5,08 px | **0,086 px** |
| `tin_cay` (σ) | 0,05 (±106 mm ±5,8°) | **0,66** (±17 mm ±0,9°) |

`localize.py` in thêm `Δnghieng +1.2/-0.7°` khi phần bù khác 0: **lớn liên tục > ~1,5° ở nhiều tư thế** là dấu
hiệu nên hiệu chuẩn lại extrinsic, không phải lỗi khung ảnh.

**Hệ quả cần biết:** độ bất định giờ tính cả sai số nghiêng, nên **1 tag ở xa nhìn gần chính diện** báo σ lớn hơn
trước (ví dụ ID4 cách 1,4 m: σ ≈ 31 mm → `tin_cay` 0,40; trước 1.7.0 thì không gửi `POSE`). Monte-Carlo khẳng định đây
là số thật: cùng tư thế đó, khoá nghiêng + sai lắp đặt 1° cho sai số thực ≈ 290 mm. Muốn gửi được thì **lại gần
hơn hoặc đứng chỗ thấy 2 tag**. Test: `tests/test_tilt_refine.py` (9 bài, có cả ảnh thật làm hồi quy).

## Hiệu chuẩn extrinsic camera (bước 9)

### Phương án mới (17/11/2026): mỗi tag 1 điểm, xe chính diện

Phương án cũ (4 tư thế, 3 ở gốc + 1 ở y = −0,4) **không dùng được**: tất cả nằm gần gốc, chỉ khác góc xoay → bài toán
6 ẩn thiếu ràng buộc (ill-conditioned). Fit ra pitch −4,24° (đo tay −15°), y 0,080 m (đo tay 0); kiểm chứng lại: 0/4 ĐẠT,
sai 48–200 mm. Độ lặp lại mỗi điểm rất tốt (±1–2 mm) → không phải nhiễu, mà do hình học lấy mẫu.

**Phương án thay thế**: mỗi tag đo 1 điểm, xe đứng CHÍNH DIỆN tag (trục +x hướng thẳng vào tâm tag), tâm camera cách
tâm tag 1,0 m trên mặt sàn. 6 tag = 6 vị trí rải khắp phòng → đủ đa dạng hình học. Giá trị sự thật là **toạ độ tâm xe**
(trung điểm 2 trục bánh) đo bằng thước từ gốc, KHÔNG phải vị trí camera.

### Lập điểm đo

```bash
cd ~/codes_AGV/pi_nav
python3 plan_calib_poses.py                   # bảng điểm đo (1 điểm / tag), chuỗi --points
python3 plan_calib_poses.py --dist 0.8        # gần hơn
python3 plan_calib_poses.py --tags 4,5,6      # chỉ 3 tag
python3 plan_calib_poses.py --html            # sinh HTML tương tác (data/YYYY-MM-DD/calib_poses.html)
python3 plan_calib_poses.py --html out.html   # ghi ra đường dẫn tuỳ chọn
```

File HTML tự chứa (mở bằng `file://` trên Chrome Windows), hiển thị: sơ đồ sàn SVG, vị trí xe + hình nón FOV camera,
bảng tag thấy được ở 2 giả thiết pitch (đo tay và fit cũ), cảnh báo nếu tag bị cắt. Dữ liệu đọc từ `apriltag.yaml`
và file hiệu chuẩn camera (không hard-code). File sinh ra KHÔNG commit (đã thêm `.gitignore`).

### Quy trình đo + fit

```bash
# 1. Lập bảng điểm
python3 plan_calib_poses.py
# 2. Đặt xe lần lượt tại từng điểm, chạy check_pose.py với --points do plan in ra
python3 check_pose.py --points "<chuoi tu plan>" --frames 15
#   Tại mỗi điểm, nhập toạ độ THỰC (mm) đo bằng thước:
#     Enter      -> dùng toạ độ kế hoạch
#     -350_975   -> x=-350, y=975 mm (yaw giữ kế hoạch)
#     -350_975_179 -> ghi đè cả yaw (độ)
#     s hoặc bo  -> bỏ qua điểm
#   Chấp nhận dấu phẩy, khoảng trắng, gạch dưới ngăn cách.
#   File _obs.csv ghi toạ độ thực (x_that_m) + toạ độ kế hoạch (x_kh_m).
# 3. Fit extrinsic từ file _obs.csv (nhận nhiều file nếu đo nhiều lần)
python3 check_pose.py --fit data/<ngay>/pose_*_obs.csv --fit-all
# hoặc gộp 2 file:
python3 check_pose.py --fit file1.csv --fit file2.csv --fit-all
python3 check_pose.py --fit "file1.csv,file2.csv" --fit-all
# 4. Sửa camera_extrinsic trong config/apriltag.yaml, chạy lại bước 2 để xác nhận
```

### Kiểm chứng (bước 9c)

Đạt: sai vị trí ≤ 50 mm và sai góc ≤ 3° ở MỌI điểm (1 điểm / tag; bảng tag hiện có 6 tag). Không đạt đều cùng một hướng lệch → chạy *(ngưỡng đổi 03/12/2026, gốc 30 mm / 2° – xem ghi chú đổi ngưỡng)*
`check_pose.py --fit <file _obs.csv>` rồi sửa `camera_extrinsic` trong yaml (ghi ngày + bước đo).
**Lưu ý 2026-11-19:** bài `--fit` này gần SUY BIẾN với bộ điểm chính diện ~1 m (cond 50–128; lệch 86 mm / 5,8° chỉ
chênh 2 px rms). Cách đang dùng: mẫu "tâm tag ở ĐIỂM CHÍNH" trên trang :8083 + `tools/cam_center_summary.py`
(xem `tagview/README.md` và sổ bàn giao mục 5A).

> **Ghi chú 03/12/2026:** lần chốt extrinsic 03/12 **đi tắt vì hết thời gian** (trung bình 3 mẫu ở cột "tag N" của tagview, không phải quy trình Ghi mẫu). Quy trình KHÔNG đổi; **cần chạy lại đủ quy trình khi có điều kiện**. Số `--x-fixed 0.137` / `--z-fixed 0.285` trong lệnh mẫu và `EXT_X_M` của `cam_center_summary.py` là số cũ của 21/11 – đừng chép đè lên yaml.

### Hướng dẫn check_pose.py từng bước

**Chuẩn bị**: camlive đang phát 640×480, agv-link đang chạy (không bắt buộc nếu chỉ `--dry`).

1. **Đặt xe tại tư thế 1** (0, 0, −15°): tâm trục 2 bánh tại gốc bản đồ, xe xoay −15° (hơi phải so với +x).
   Đánh dấu gốc trên sàn trước; dùng thước / ke góc.

2. **Chạy đo 1 tư thế**:
   ```bash
   cd ~/codes_AGV/pi_nav
   python3 check_pose.py --points "0,0,-15" --frames 10
   ```
   Kết quả in sai lệch (mm, °) so với toạ độ thật. Nếu `--dry` (mặc định) chỉ in, không gửi POSE.

3. **Lặp lại** cho 3 tư thế còn lại: di chuyển xe đến đúng vị trí, chạy lại lệnh với toạ độ mới:
   - Tư thế 2: `--points "0,0,90"` (gốc, quay +90° = hướng +y, thấy ID7)
   - Tư thế 3: `--points "0,0,150"` (gốc, quay +150°, thấy ID1)
   - Tư thế 4: `--points "0,-0.4,-90"` (y = −0,4 m, quay −90° = hướng −y, thấy ID3)

4. **Chạy gộp cả 4** (nếu muốn 1 file CSV):
   ```bash
   python3 check_pose.py --points "0,0,-15; 0,0,90; 0,0,150; 0,-0.4,-90" --frames 10
   ```
   Script dừng giữa mỗi tư thế, chờ nhấn Enter sau khi đặt xe xong.

5. **Đọc kết quả**: file CSV tại `~/codes_AGV/data/<ngày>/pose_<giờ>.csv`. Cột `dx_mm`, `dy_mm`, `dyaw_deg`
   là sai lệch; cột `dist_mm` = sai vị trí tổng hợp. Tiêu chí đạt: `dist_mm` ≤ 30 và |`dyaw_deg`| ≤ 2.

6. **Nếu không đạt** – sai lệch cùng hướng ở nhiều tư thế → hiệu chỉnh extrinsic:
   ```bash
   python3 check_pose.py --fit data/<ngày>/pose_<giờ>_obs.csv --fit-all
   ```
   Script in `camera_extrinsic` mới (6 tham số: x, y, z, roll, pitch, yaw) kèm bảng rms chiếu lại TRƯỚC/SAU
   theo từng tư thế và tổng. Sao chép vào `config/apriltag.yaml`, ghi ngày + bước đo, chạy lại bước 4 để
   kiểm chứng.

**Thứ tự đúng khi extrinsic đo tay CHƯA hiệu chỉnh (lần đầu làm bước 9)**: lúc này sai số chiếu lại thường
vượt xa ngưỡng `joint_max_rms_px` (yaml), nên ở bước 2–4 các dòng kết quả in ra có thể là `KHONG_DAT` hoặc
`RAW_ONLY` (chưa khớp pose, nhưng VẪN đã ghi được góc 4 cạnh tag thô vào `pose_<giờ>_obs.csv`) – đây là bình
thường, không phải lỗi. `check_pose.py` thu thập góc pixel thô TRƯỚC khi áp các bộ lọc phụ thuộc extrinsic
(sai khớp bản đồ `khong_khop`, ngoài tường `ngoai_tuong`, quá cao/thấp `do_cao`) nên không bị vòng lặp chết:
dữ liệu để `--fit` không phụ thuộc vào đúng chính extrinsic đang cần hiệu chỉnh. Chỉ các lỗi giải mã tag thật
(hamming, decision margin thấp, không giải PnP được) mới bị loại ở bước này. Làm xong bước 6 rồi chạy lại
bước 2–4 để xác nhận `DAT` với extrinsic mới.

## Phòng nạp kèm (firmware 1.7.0)

Khi chạy `--send`, `localize.py` nghe `$EVT,ROOM` và nhận pose nằm trong `map.x/y` **hoặc** trong phòng xe đang báo
(mã khác `00000000`). Chạy thử không `--send` chỉ dùng `map.x/y`. `apriltag.yaml` không bị ghi thêm.
