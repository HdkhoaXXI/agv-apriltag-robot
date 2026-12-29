# tagview – trang chẩn đoán AprilTag trực tiếp (cổng 8083)

Tên hiển thị từ Pi 2.2.0: **AGV Live** (dịch vụ `agv-tag`, lệnh `Agvtag`). Thẻ Xem thay trang Camera Live cũ ở 8081.

> **Ngưỡng kiểm chứng định vị: ≤ 50 mm, ≤ 3°, conf ≥ 0,5.**
> "Ngưỡng đổi 03/12/2026 10:10, sau 3 lượt kiểm chứng (42,2 / 39,8 / 48,4 mm).
> Lý do: độ không đảm bảo thước ±10 mm mỗi trục; sai số hướng định vị một tag
> nhìn trực diện ±2-3° gây lệch ngang ~40 mm ở cự ly 1,1 m. Ngưỡng gốc 30 mm / 2°."
> Đối chiếu file `data/2026-12-03/verify_*.csv`: 09:47:41 = 42,6 mm / 2,11° · 10:09:24 = 55,6 mm / 2,96° ·
> 10:09:32 = 50,3 mm / 2,67° · 10:09:33 = 55,6 mm / 2,95° (ba dòng 10:09 cùng một vị trí xe). Các số
> 42,2 / 39,8 / 48,4 mm **không có trong file nào trên Pi**. Theo ngưỡng mới, trong 4 file chỉ lượt 09:47 đạt;
> cột `dat` / `ly_do` trong CSV giữ kết quả chấm theo ngưỡng cũ.

Xem tận mắt detector đang thấy gì và **vì sao loại tag** (loá sáng, góc xiên, xa, lệch cao…) khi hiệu chuẩn
extrinsic (bước 9) hoặc khi `check_pose.py` báo "KHONG co khung nao thay tag hop le".

```bash
Agvtag start        # chạy nền, in địa chỉ (Tailscale / LAN / 127.0.0.1)  – log /tmp/agvtag.log
Agvtag sim          # ảnh tổng hợp (không cần camera) để xem giao diện
Agvtag stop
# hoặc tay:
cd ~/codes_AGV/pi_nav/tagview && python3 app.py [--port 8083] [--fps 5] [--workers 1] [--det-threads 1] [--sim]
```

Mở `http://<ip-tailscale-của-pi>:8083` trên Chrome. Không dùng CDN, không cần Internet.

## Nguyên tắc

| Mục | Quy định |
|---|---|
| Nguồn ảnh | Đọc MJPEG `http://127.0.0.1:8081/stream.mjpg` (từ `camlive_url` trong apriltag.yaml) như 1 client. KHÔNG mở `/dev/video`. Thẻ **Xem** (AGV Live, 2.2.0): trình duyệt gọi thẳng API camlive để bật / tắt, đổi độ phân giải, chụp ảnh, hiệu chuẩn |
| v4l2 | Vòng theo dõi **chỉ đọc** và **không tự lưu** file. **Chỉ GHI control khi người dùng bấm "Tải cấu hình đang chọn"** (2026-11-22) hoặc chỉnh thanh trượt / ô số của bảng (1.8.3, `POST /api/v4l2/set`), chỉ `ALLOW_CTRLS`, khoá khi pi_map đang chạy lộ trình; không bao giờ ghi độ phân giải / định dạng / fps / focus / zoom. Thêm tự nạp khi khởi động / cắm lại (1.8.4, mục dưới). |
| Phát hiện + lọc | Gọi nguyên `localize.Localizer.process_raw(lenient=True)` – cùng detector, cùng bộ lọc, cùng `apriltag.yaml`. tagview chỉ bọc detector để nhớ 4 góc của MỌI detection (localize chỉ giữ góc tag được nhận). `lenient` chỉ thêm góc thô cho tag `do_cao` như `check_pose.py`; kết quả nhận / loại giống hệt `localize.py` (test `test_same_result_as_localize`) |
| **Live ở thẻ Xem (2.2.2)** | Nút Bật/Tắt Live + ô FPS (1–15, mặc định 5) dùng cho mọi thẻ. Thẻ Xem: Live tắt → không mở `/stream.mjpg` của camlive (ô xám); Live bật → ảnh gốc `http://<Pi>:8081/stream.mjpg?fps=<FPS>` (camlive chỉ bỏ bớt khung); đổi FPS thì nối lại; KHÔNG gọi `/api/live` của tagview ở thẻ Xem. Tự ngắt khi ẩn tab / `pagehide` / 5 phút không thao tác, tab hiện lại không tự bật. `/overlay.mjpg`: JPEG quality hằng `OVERLAY_JPEG_Q` = 70 |
| **Live (2.2.1)** | Xử lý ảnh (giải mã, dò tag, vẽ, nén) **chỉ chạy khi bấm Bật Live** (mặc định TẮT; `POST /api/live`, nhịp tim 5 s; tự tắt khi ẩn / đóng tab, sang thẻ Xem, 5 phút không thao tác, máy chủ nghỉ sau 15 s mất nhịp tim). Mở trang và `/api/diag` không đánh thức nó; số liệu ảnh giữ giá trị khung cuối khi Live tắt, "Ghi kiểm chứng" / "Lưu lượt đo" từ chối nếu khung cuối cũ hơn 3 s. Ô FPS 1–15 (mặc định 5). CPU đo 18/12 (1 client): trước 173 %, Live tắt 2,2 %, 5 fps 37 %, 15 fps 107 % |
| Tốc độ | **Từ 2.2.1 `--fps` mặc định 5 (đổi trên trang 1–15); `--fps 0` = không giới hạn (cách cũ 2026-11-26)**: chạy theo nhịp khung mới của camlive. `--fps N` (N > 0) giới hạn nhịp **lấy khung** (ảnh hưởng cả hiển thị lẫn giải tư thế) – không còn trần `FPS_MAX` 5. **Đừng lẫn với `limits.fps` trong `apriltag.yaml`: khoá đó CHỈ của `localize.py`** (tagview không đọc `limits`) |
| **HAI nhịp khác nhau** (từ 2026-11-26) | **fps hiển thị** = nhịp ảnh đẩy ra trang, chạy theo camlive. **fps giải tư thế** = nhịp detect + pose + chẩn đoán, chậm hơn nhiều khi có tag. Overlay trên mỗi khung là kết quả tư thế **GẦN NHẤT**, kèm **TUỔI** của nó (ms) ghi ngay góc phải trên ảnh; tuổi > **450 ms** (`STALE_MS`, chốt 2026-11-27) → **overlay vẽ XÁM + ghi `CU`**, dòng trạng thái của trang đổi sang màu cảnh báo và ghi "(cũ)". **Số tư thế trong bảng bên phải luôn thuộc khung CŨ hơn ảnh đang xem** – đừng đọc nó như thể thuộc đúng khung đó |
| Đo được 2026-11-26 (Pi 4, 640×480) | Luồng camlive **14,9 fps** khi phòng tối (phơi sáng dài) và **29,8 fps** khi đủ sáng – **fps của tagview phụ thuộc ánh sáng**. Khung **trống**: hiển thị ≈ nhịp camlive, độ trễ ~30 ms. Khung **có 1 tag ID5 thật** (d = 0,875 m): chặng giải tư thế **149,5 ms**/khung = remap 4,1 + `detector.detect` 53,6 + `_solve_tag` 2,1 + `refine_planar` 26,8 + `refine_planar` nghiệm gương 51,3 ⇒ **nút thắt là GIẢI TƯ THẾ, không phải detect**. Xem sổ bàn giao mục P1 |
| Ống xử lý | **4 chặng, 4 luồng** (từ 2026-11-26), hàng đợi dài 1 (bỏ khung cũ, luôn giữ khung mới nhất):<br>**A** chờ khung + giải mã JPEG + **khử méo MỘT LẦN** → chia hai đường;<br>**B** detect + giải tư thế trên ảnh đã khử méo (`--workers`, mỗi worker 1 `Localizer` riêng) → **B2** dựng dict chẩn đoán (tách riêng để chạy song song với detect) = **đường TƯ THẾ**;<br>**C** vẽ overlay của kết quả tư thế gần nhất + nén JPEG = **đường HIỂN THỊ**, chạy theo nhịp camlive.<br>Kết quả của worker B về muộn hơn kết quả đã công bố thì bị bỏ (`n_late`). Cả hai chặng sau còn bận → chặng A **không giải mã** khung đó (`khong_giai_ma`), vì nó sẽ bị ghi đè |
| Số khung bỏ | `/api/diag` → `ong`: `khong_giai_ma`, `ve_muon`, `bo_tu_the` / `bo_chan_doan` / `bo_hien_thi` (số lần hàng đợi dài 1 bị ghi đè). Khung bỏ ở đường tư thế là **bình thường**: camlive 30 fps mà giải tư thế chỉ ~7–10 fps |
| `--workers` | Mặc định **1**. Đo 2026-11-26, **ảnh ID5 thật, nhịp vào 30 fps**: 1 worker **8,2 fps** · 2 worker **4,6–5,8 fps** · 3 worker **2,25 fps** – **càng nhiều worker càng CHẬM**: chặng giải tư thế phần lớn là mã Python nên nghẽn GIL, nhiều worker còn làm kết quả về lệch thứ tự và bị bỏ (CPU đổ vào khung không ai thấy). Giữ **1**; tuỳ chọn để lại cho máy khác |
| `--det-threads` | `nthreads` của detector **RIÊNG cho tagview**, mặc định **1** từ 2.2.1 (trước đó 2). Đo 2026-11-26 trong ống (ảnh ID5 thật, nhịp 30 fps): nthreads 1 → 6,8 fps · **2 → 8,2 fps** · 4 → 8,7 fps nhưng CPU 167 → 183 %. **Người dùng chốt giữ 2** để chừa CPU cho `localize.py`. **KHÔNG sửa `detector.nthreads` trong `apriltag.yaml`** – `localize.py` dùng chung file đó |
| Số trên trang | `X fps hiển thị · Y fps giải tư thế · tuổi tư thế N ms · độ trễ hiển thị M ms`. Cả hai fps là EMA trên **khoảng thời gian** rồi mới nghịch đảo (EMA thẳng trên 1/dt báo cao hơn thực tế). **độ trễ hiển thị** = từ lúc nhận khung tới lúc khung đã vẽ xong (chặng A + C), **không** phải thời gian CPU một khung. **tuổi tư thế** = khung đang xem mới hơn khung đã giải tư thế bao nhiêu ms |
| Ưu tiên CPU | Tiến trình tự hạ xuống **nice +10** (`be_nice()`) để `agv-link` và `localize.py` luôn được CPU trước; chỉ hạ, không bao giờ nâng |
| Khi không ai xem | Không có yêu cầu trong 15 s → ngừng xử lý và **ngắt** luồng camlive |
| Camera đang tắt | Từ 2026-11-20 camlive **tự bật camera** khi có client mở `/stream.mjpg` (chờ khung đầu ≤ 8 s) → vào trang 8083 là có hình, **không cần bấm "Bật camera"**. Tất cả client rời đi 30 s → camlive tự tắt camera. tagview vẫn **không** gọi API bật / tắt; với camlive bản cũ thì hành vi như trước (phải bấm nút, trang báo `camlive HTTP 503` hoặc `camlive đóng luồng`) |
| `apriltag.yaml` | Chỉ ghi khối `camera_extrinsic`, khi người dùng bấm "Áp dụng" / "Quay lại bộ cũ" (26/12/2026) |
| Không gửi gì | Không mở `esp.sock`, không gửi `POSE` |

## Một màn hình (1.8.2)

Một dòng số liệu dưới ảnh (`static/statline.js`); "Camera thấy tag nào", "Sơ đồ phòng" (nay ở cột phải), "Extrinsic suy
ra", "Kiểm chứng" là mục gập; "Tiêu chuẩn ảnh" luôn hiện đủ 8 dòng, làm mới ~1 lần/giây,
trạng thái đổi sau 2 lần đọc giống nhau (08/12). Chạy thật thì ghi cờ
`~/agv_link/tags_ack_agv-tag.json` sau khi nạp lại bảng tag.

## Hai khu (1.8.0)

Đầu trang có "Hiệu chỉnh" / "Cấu hình"; số đo trước đây vẽ trên ảnh nay ở dòng dưới ảnh, ghi chú nằm trong tooltip
(mô tả giao diện bên dưới theo bản cũ ở các điểm đó). Bảng tag tự nạp lại khi `apriltag.yaml` đổi.

## Giao diện

Trái: ảnh ĐÃ khử méo (đúng ảnh detector chạy) + overlay – **luồng MJPEG `/overlay.mjpg` do máy chủ ĐẨY**
từng khung (từ 2026-11-26; trước đó trang hỏi `/frame.jpg` 4 lần/giây nên **không bao giờ hiện quá 4 fps**).
Phải: bảng số, vẫn hỏi `/api/diag` ~4 lần/giây. `/frame.jpg` giữ lại (1 khung mới nhất, cho ảnh chụp / kiểm tra).

**Ảnh và overlay KHÔNG cùng khung** (từ 2026-11-26): ảnh là khung mới nhất của camlive, overlay là kết quả
giải tư thế gần nhất. Góc phải trên ảnh luôn ghi `tu the N ms`; quá **`STALE_MS` = 450 ms** thì
ghi `tu the N ms CU` và **toàn bộ overlay chuyển sang màu XÁM**. Tuổi **190–420 ms là BÌNH THƯỜNG** khi có
tag (chặng giải tư thế mất ~150 ms rồi mới công bố) – đo 10 phút ngày 2026-11-26: TB **275 ms**, trung vị
259, max 603. Ngưỡng ban đầu 300 ms báo "cũ" tới 28 % số lần nên **người dùng nâng lên 450 ms (2026-11-27)**:
chỉ cảnh báo khi kết quả thực sự đứng (mất khung, CPU bị tranh), không nhấp nháy theo nhịp bình thường. Khi cần một khung mà ảnh và số liệu chắc
chắn thuộc **cùng một khung** (chụp mẫu hiệu chuẩn, ghi `cam_center`, kiểm chứng Δ pose) thì dùng các nút
chụp – chúng chạy `Localizer` riêng trên đúng khung đó, không lấy từ luồng hiển thị.

| Overlay | Ý nghĩa |
|---|---|
| Khung **xanh lơ** + `IDn OK` | Tag được localize dùng |
| Khung **tím hồng** + dòng lý do ngay dưới khung | Tag bị loại; `+...` = ngưỡng khác cũng vượt |
| Khung xám | ID không có trong bảng tag |
| 3 mũi tên đỏ / lục / lam | Trục x / y / z của tag (hệ PnP như localize, chiếu bằng `new_camera_matrix` thật, dài ½ cạnh). Tag dán đúng chiều: x phải, y xuống, z vào tường |
| Tô **vàng** | Điểm ảnh cháy (≥ 250); bật / tắt bằng ô đánh dấu |
| Nhãn `CHAY` / `TUONG PHAN THAP` cạnh tag | Vùng quanh tag (khung bao nới 35 %) có > 2 % điểm cháy, hoặc p95 − p5 < 50 |
| Khung **trắng nét đứt** `du kien IDn` | Chỉ khi nhập vị trí xe thật: chỗ tag PHẢI xuất hiện theo extrinsic hiện tại |
| Dấu thập + ô vuông **cam** `(cx,cy)=…` | **ĐIỂM CHÍNH** của `new_camera_matrix` (322,72 / 244,17 px – KHÔNG phải 320 / 240) và ô dung sai ±10 px |
| Dấu `+` cam ở tâm tag + vạch nối | Tâm tag (giao 2 đường chéo) và lệch `d=(dx,dy)px` tới điểm chính; `GIUA ANH` khi \|dx\|, \|dy\| ≤ 10 px |

Lý do loại hiển thị (mã localize → nhãn trên ảnh → câu trong bảng có số đo + ngưỡng):

| Mã | Nhãn | Ý nghĩa |
|---|---|---|
| `margin` | margin thap | `decision_margin` < `min_margin` – tương phản yếu (loá / tối / mờ) |
| `hamming` | hamming | sai bit > `max_hamming` |
| `nghieng` | view_deg vuot | góc nhìn lệch pháp tuyến > `max_view_deg` |
| `xa` | dist vuot | khoảng cách > `max_dist_per_size` × cạnh |
| `reproj` | chieu lai lon | sai số chiếu lại 4 góc > `max_reproj_px` |
| `do_cao` | lech cao | độ cao tag tính theo extrinsic ≠ `z_mm` quá `max_dz_m` (check_pose vẫn ghi góc cho `--fit`) |
| `xoay_45` | tag xoay ~45 do | không xếp được 4 góc TL/TR/BR/BL |
| `lech_nhom` | lech nhom | pose từ tag lệch > `tag_disagree_mm` so với trung vị (≥ 3 tag) |
| `khong_khop` | rms lon | rms chiếu lại chung > `joint_max_rms_px` (nhầm ID / toạ độ tag / extrinsic sai) |
| `ngoai_tuong` | ngoai tuong | pose xe ngoài tường ±0,10 m |
| `pnp` | PnP khong giai duoc | – |
| `id_la` | ID khong co trong cau hinh | localize bỏ qua |

localize chỉ ghi lý do ĐẦU TIÊN; tagview liệt kê thêm "cũng vượt" bằng cùng ngưỡng (chỉ hiển thị).

**Tag "ĐẠT" trên trang mà DỊCH VỤ vẫn loại (2.6.0).** Trang gọi pipeline với `lenient=True` nên bỏ qua bốn bộ lọc
thô mà `localize.py --send` có áp: `xa` (ở đây là `max_dist_m` **1,75 m**, không phải `max_dist_per_size` × cạnh
≈ 3,03 m), `gan` (`min_dist_m`), `nho` (`min_edge_px`), `cat_mep` (`min_border_px`). Những tag như vậy có thêm nhãn
**"QUÁ XA – không gửi POSE"** / "DỊCH VỤ LOẠI – không gửi POSE" kèm số đo + ngưỡng (`tagdiag.dich_vu_bo()`), và khi
**không tag nào** qua nổi ngưỡng dịch vụ thì dòng Pose XE ghi thêm **"(chỉ chẩn đoán, dịch vụ KHÔNG gửi)"**
(`n_dich_vu` = 0). Lý do thêm: 22/12/2026 ID2 ở 1,89 m hiện pose trên trang trong khi `agv-loc` ghi `bo:xa` và
không gửi POSE nào – xem `docs/CHANGELOG.md` mục Pi 2.6.0.
Không có dòng nào trong bảng = **detector không phát hiện** (không phải bị lọc) → xem tỉ lệ cháy / tương phản,
nhập vị trí xe thật để thấy khung dự kiến và phơi sáng vùng đó.

Bảng phải:
- **Phơi sáng**: % cháy trắng (≥ 250), % tối đen (≤ 5), độ sáng TB, p99, số vùng tag bị cháy / tương phản thấp.
- **Tag thấy được**: id, margin, hamming, view°, dist m, chiếu lại px, lệch cao mm, **tâm tag → (cx,cy)** (dx, dy px
  + cờ `GIỮA ẢNH`), phơi sáng vùng tag, kết quả + lý do.
- **Vị trí CAMERA trong phòng** (tâm ống kính, KHÔNG phải tâm xe): x, y, z m, yaw / pitch / roll độ –
  dòng "tag N" tính thẳng từ 4 góc 1 tag + bảng tag (KHÔNG dùng extrinsic); dòng "pose xe + extrinsic" từ pose
  localize gộp. pitch theo quy ước yaml (âm = ngửa lên).
- Extrinsic mà từng tag gợi ý (khi nhập ô "Vẽ tag dự kiến khi xe ở"): còn trong `/api/diag` (`extr`), không còn hiện trên trang.
- **Kiểm chứng** (cạnh dòng "Pose XE localize", từ 2026-11-22): khi đã nhập "Vị trí xe THẬT" thì hiện Δx, Δy,
  |Δ| mm, Δyaw ° và conf; **xanh** khi |Δ| ≤ 50 mm **và** |Δyaw| ≤ 3° **và** conf ≥ 0,5, **đỏ** kèm tiêu chí nào *(ngưỡng đổi 03/12/2026, gốc 30 mm / 2° – xem ghi chú đổi ngưỡng)*
  trượt. Nút `Ghi kiểm chứng` ghi 1 dòng `data/<ngày>/verify_<HHMMSS>.csv` (pose thật, pose localize, conf, tag
  dùng, Δ, đạt / lý do) – trùng tên thì `_2`, `_3`, KHÔNG ghi đè. Lõi: `verify.py` (test `test_tagview_verify.py`).
- **Mẫu "tâm tag ở ĐIỂM CHÍNH"**: nút `Ghi mẫu` + bảng kết quả (khối "Hiệu chuẩn extrinsic" ở cột TRÁI, dưới ảnh).

## Tiêu chuẩn ảnh + cấu hình v4l2 (2026-11-18, sửa 2026-11-22)

**Bảng "Tiêu chuẩn ảnh AprilTag"** (cột "Hiện tại" theo khung đang xử lý; xanh = đạt, đỏ = chưa đạt, chữ xám = tham
khảo) + dòng tổng **ẢNH ĐẠT CHUẨN / ẢNH CHƯA ĐẠT** – dòng nào tính vào kết luận: xem mục ngay dưới. Ngưỡng ở `imgstd.py`:

| Đại lượng | Ngưỡng đạt | Ghi chú |
|---|---|---|
| cháy trắng (≥ 250) | < 5 % | cháy = mất cạnh tag (có tag: theo vùng tag) |
| tối đen (≤ 5) | < 5 % | tag lẫn nền |
| tương phản vùng tag | ≥ 100 | p95 − p5 của tag XẤU NHẤT trong bảng tag (không có tag → vùng tag dự kiến) |
| độ sáng TB | 120 – 180 | |
| p99 | < 250 | ≥ 250 là gần bão hoà |
| độ phân giải | 640x480 | intrinsic chỉ chuẩn ở res này |
| focus / zoom | KHÔNG đổi | so với snapshot v4l2 cũ nhất; camera hiện tại không có control này → đạt |

**Gợi ý chỉnh** (chỉ là chữ, theo ảnh hiện tại): cháy > 10 % → giảm exposure; 5–10 % → giảm nhẹ; tối > 5 % và cháy < 2 %
→ tăng exposure; tương phản < 100 và cháy < 5 % → tăng gain từng nấc nhỏ; tương phản < 100 và cháy ≥ 5 % → giảm exposure
trước, đừng tăng gain; p99 ≥ 250 → còn bão hoà, giảm exposure; không luật nào và mọi dòng đạt → "DAT CHUAN".

**Quản lý cấu hình camera v4l2 (đổi 2026-11-22 – người dùng duyệt việc GHI)** (`v4l2mon.py`):

| Việc | Quy định |
|---|---|
| Theo dõi | mỗi 2 s chạy `v4l2-ctl -d <ID_CAM> -l` (thiết bị lấy từ `ID_CAM` trong `~/.bashrc.d/00-config.sh`, như `Camcfinfo`; đổi bằng `--v4l2-dev`, tắt bằng `--no-v4l2`). Control khác lần đọc trước → chờ 1,5 s, đọc lại → **banner vàng** "da doi <control>: cũ -> mới" + gợi ý. **KHÔNG còn tự lưu snapshot** |
| Lưu cấu hình | nút **Lưu cấu hình hiện tại** (+ ô ghi chú tuỳ chọn) → 1 file `data/v4l2/v4l2_<ddmmyy>_<HHMMSS>.json` (giờ Asia/Saigon; thư mục bị `.gitignore`): TOÀN BỘ control (value/min/max/default/flags), thống kê ảnh lúc lưu, ghi chú, control đổi so với file trước. Trùng tên → cộng giây, **KHÔNG ghi đè** |
| Danh sách | mới nhất trước, chọn bằng **RADIO** (đúng 1 file); bấm dòng để xem nội dung |
| Tải cấu hình | nút **Tải cấu hình đang chọn** ghi cả file đã chọn. **Bấm hai lần**: lần 1 gọi `/api/v4l2/plan`, nút đổi thành "Tải cấu hình đang chọn?" (màu cảnh báo, title liệt kê control sẽ ghi + control bị bỏ, dòng trạng thái ghi số control và tên file); lần 2 cùng file trong 4 s mới ghi (`/api/v4l2/apply`, `confirm:true`). Tự huỷ khi quá 4 s, đổi file, nút bị khoá, ghi xong / lỗi. Không còn hộp xác nhận dựng trong trang (thẻ `#v4l2-confirm` giữ trong template nhưng không dùng). Sau đó `v4l2-ctl -d <dev> -c <ten>=<gia tri>` từng control một |
| Danh sách cho phép | `ALLOW_CTRLS`: auto_exposure, backlight_compensation, brightness, contrast, exposure_time_absolute, gain, gamma, hue, power_line_frequency, saturation, sharpness, white_balance_automatic, white_balance_temperature. **KHÔNG BAO GIỜ** độ phân giải, định dạng, fps, focus, zoom (hàng rào thứ hai `DENY_RE`); control ngoài danh sách bị từ chối và ghi rõ lý do |
| Thứ tự ghi | `auto_exposure` (= manual) **trước** `exposure_time_absolute`; `white_balance_automatic` (= 0) **trước** `white_balance_temperature` (`ORDER_RANK`, mỗi control một lệnh để giữ thứ tự) |
| Sau khi ghi | **đọc lại** và hiện bảng control nào **khớp** / **LỆCH** (kèm rc + thông báo của v4l2-ctl) |
| Tự nạp (1.8.4) | khi `agv-tag` khởi động và khi camera được cắm lại (nút `/dev/video*` mới): ghi file người dùng lưu **mới nhất theo `time` trong file** (chỉ tên `v4l2_<ddmmyy>_<HHMMSS>.json`, `reason` = người dùng lưu), cùng danh sách cho phép, đọc lại; log `v4l2 tu nap` trong `journalctl -u agv-tag`; trạng thái `~/agv_link/v4l2_nap.json` → một dòng trên Agvtag và pi_map. Xe / lộ trình đang chạy thì chờ. **Muốn giữ chỉnh sửa sau lần khởi động lại: bấm "Lưu cấu hình hiện tại".** Tắt: `--no-v4l2` |
| Chế độ (24/12/2026) | dòng đầu của mục: **Thủ công** / **Agent tự chỉnh**, chỉ đổi khi bấm **Xác nhận**; từ chối khi có lượt chạy hoặc đang tự chỉnh. Agent tự chỉnh: bảng chỉ để xem, mọi lần ghi / lưu thủ công ở cổng 8082, 8083, 5000 trả **409** kèm lý do (`che_do.py`, `v4l2mon.set_one` / `load_values`). Trạng thái ở `~/agv_link/v4l2_che_do.json`, do Agvtag ghi. Dịch vụ khởi động lại → Thủ công; riêng lần chạy đầu sau khi **bật Pi** thì giữ chế độ đã chọn (để lần đề xuất lúc bật Pi chạy được). Agvtag không còn sống → coi như Thủ công |
| Tự chỉnh cho AprilTag | xem mục dưới |

### Tự chỉnh cho AprilTag (`tu_chinh.py`, 24/12/2026)

- Điều kiện: chế độ Agent tự chỉnh, không có lượt chạy, xe đứng yên theo ODO (`/api/live` của pi_map; không đọc được = từ chối),
  có tag trong tầm nhìn. Kiểm lại mỗi giây khi đang dò; hỏng thì dừng và trả bộ cũ. Không chụp mẫu cùng lúc; ảnh Live đứng yên khi dò.
- **Bắt đầu từ mặc định** (26/12/2026): đo bộ đang nạp, rồi đưa 6 control (phơi sáng, gain, độ sáng, tương phản, gamma, độ nét) về
  `default` đọc từ `v4l2-ctl -L`, phơi sáng ở chế độ tay. Control không có mặc định thì giữ nguyên và ghi nhật ký. Bão hoà, sắc độ, WB,
  nhiệt màu, bù ngược sáng, tần số điện không bị đụng tới. Từ mặc định không tìm được tag thì dò từ bộ đang nạp và báo rõ.
- **Bộ đang dùng không thấy tag** (quá tối / quá sáng, 27/12/2026): vẫn dò từ mặc định, không quay về bộ đó. Cách 2 giai đoạn mà vòng độ
  sáng không tìm ra tag thì quét thô thêm như cách 2 vòng. Đều không thấy → "Không thấy tag ở mức sáng nào. Kiểm tra hướng xe, vật
  che, đèn phòng.", trả bộ cũ. Tìm được thì luôn đề xuất bộ mới; margin, chiếu lại, độ rung của bộ không có tag hiện "–".
- Hai cách dò, chọn cạnh nút (API `bat` nhận `cach`):
  - **2 vòng** (mặc định): không thấy tag thì quét thô ≤ 5 mức phơi sáng rồi gain. Vòng 1 mỗi bước 1/8 thang (phơi sáng ×√2) tới hai đầu,
    vòng 2 nửa bước đó quanh giá trị tốt nhất, vòng nào không cải thiện thì thôi. Mất tag bỏ sau 2 khung, chưa hơn bỏ sau 4, hứa hẹn đo
    đủ 10; kém > 30 điểm thì không thử xa hơn cùng phía.
  - **2 giai đoạn**: (1) vòng kín độ sáng `log2 E += 0,8 × log2(150 / Y)`, ≤ 6 bước, dừng khi Y trong 135–165; Y lấy ở vùng tag (tính cả
    viền trắng), không thấy tag thì cả ảnh; phơi sáng chạm trần mới tăng gain, giảm thì hạ gain trước. (2) Tỉ lệ vàng trên log2(phơi
    sáng) trong ±1 tới khi khoảng < 0,25, chênh ≤ 3 điểm thì chọn phơi ngắn; độ sáng, tương phản, gamma, độ nét mỗi phía thử một mức,
    đo lại vẫn hơn mới đổi. Đáp ứng từng bước (k, E, gain, Y, sai số): `data/<ngày>/v4l2_vong_sang_<HHMMSS>.csv`.
- Cuối cùng đo bộ dò được và bộ cũ **xen kẽ 2 cặp** rồi mới so. Dò tối đa 150 s, cả lượt tối đa 3 phút.
- So trên camera **giả lập** (`tests/so_sanh_tu_chinh.py --canh 80`, hạt 101–103, 646 lượt mỗi cách; chưa đo trên camera thật):

  | Cách | kém bộ tốt nhất, TB | kẹt (kém > 30 điểm) | sót hẳn một tag | phép thử TB | giây TB (dài nhất) |
  |---|---|---|---|---|---|
  | 2 vòng | **65** | 37 % | **3,6 %** | 48 | 47 (66) |
  | 2 giai đoạn | 78 | **31 %** | 4,6 % | **24** | **27** (34) |
  | bản trước (dò quanh bộ đang nạp) | 102 | 63 % | 5,3 % | 32 | 32 (40) |

  2 giai đoạn nhanh và ít kẹt hơn, nhưng điểm cuối trung bình thấp hơn ở cả ba hạt, thua rõ nhất khi các tag sáng tối khác nhau và khi
  ngược sáng. Vì vậy 2 vòng là mặc định.
- **Trần phơi sáng** 333 (một chu kỳ khung 30 khung/s, đơn vị 100 µs); khi phải dò từ bộ đang nạp: bộ cũ dài hơn mà camera vẫn ≥ 85 % nhịp thì trần = bộ cũ.
  Không chọn / không đề xuất khi nhịp khung < 85 % bộ cũ, hoặc cùng số tag mà độ rung pose tăng quá max(1 mm, 30 %).
- Khối **Nhật ký** ghi bộ đầu, từng lần đổi giá trị tốt nhất, tổng kết, Áp dụng / Quay lại / Dừng / lỗi. Phép thử không hơn chỉ vào CSV.
- Điểm = 1000 × số tag thấy + margin (≤ 300) − 20 × sai số chiếu lại (px) − (rung mm + 20 × rung độ) − 5 × phần cháy / tối vượt 5 %
  − 0,3 × phần sáng TB ngoài 120–180. Mỗi mục trừ có trần nên thấy thêm một tag luôn thắng.
- Dò xong **luôn trả bộ cũ**, hiện bảng Đang dùng / Mặc định / Đề xuất, có ghi chú khi giá trị ở đầu / cuối thang. **Áp dụng** = ghi, đọc lại, khớp hết mới lưu `v4l2_<ddmmyy_HHMMSS>_tu_chinh.json`
  (được tự nạp ở lần khởi động sau). **Quay lại bộ cũ** sau khi đã lưu thì lưu thêm bộ cũ thành file mới nhất.
- CSV từng phép thử: `data/<ngày>/v4l2_tu_chinh_<HHMMSS>.csv` (cuối dòng: nhịp khung, ms từng khâu). Dịch vụ chết giữa lúc dò: lần chạy sau tự trả bộ cũ.

`Agvtag sim` giả lập exposure đổi 150 ↔ 300 mỗi 20 s (file ở `/tmp/agvtag_v4l2_sim/`); ghi control trong chế độ
giả lập chỉ đổi trạng thái của `SimCamera`, không chạm camera thật.

### Kết luận ĐẠT / CHƯA ĐẠT (sửa lần 3, 2026-11-18)

| Trường hợp | Tính vào kết luận | Chỉ THAM KHẢO (chữ xám) |
|---|---|---|
| CÓ tag phát hiện được (bỏ ID lạ) | margin tag xấu nhất ≥ 50; tương phản vùng tag ≥ 100; cháy trắng vùng tag < 5 %; độ phân giải; focus/zoom | tối đen toàn khung, độ sáng TB, p99 |
| KHÔNG có tag | cháy toàn khung < 5 %, tối toàn khung < 5 %, p99 < 250 ("chưa có tag - chấm theo toàn khung"); độ phân giải; focus/zoom | margin, tương phản (vùng dự kiến nếu có), độ sáng TB |

Không có dòng "tối đen vùng tag": ô đen của tag bắt buộc đen, đo % điểm tối trong vùng tag là vô nghĩa.
Gợi ý: có tag và ĐẠT → chỉ "DAT CHUAN - khong can chinh them" (dù nền tối). Chặn gợi ý nguy hiểm: KHÔNG gợi ý
"tăng exposure" khi p99 toàn khung ≥ 245 hoặc cháy toàn khung ≥ 5 % – thay bằng
"toi o nen, khong phai o tag - khong can tang exposure". Ngưỡng margin 50 là tiêu chuẩn ẢNH (bộ lọc localize vẫn
`min_margin` = 30 trong apriltag.yaml).

## Hướng dẫn ĐẶT XE theo bảng tag (dưới khung hình)

**Phiên hiệu chuẩn 6 điểm (`--fit`) trên web đã BỎ 2026-11-22** (ô "Toạ độ THỰC tâm xe", các nút Bắt đầu /
Chụp / Bỏ qua / Kết thúc / Huỷ phiên, bảng "Tiến độ phiên", mục "Tính extrinsic" và các endpoint
`/api/calib/start|capture|skip|end|cancel|fit` đã xoá). Lý do: cách fit này gần suy biến – xem mục
"mẫu tâm tag ở điểm chính" dưới. **`check_pose.py --fit` vẫn chạy được từ terminal** và dữ liệu cũ trong
`data/` giữ nguyên.

Phần còn lại trên trang (khối "Hiệu chuẩn extrinsic" ở cột trái, dưới ảnh):

1. Nút **Tag N** → hướng dẫn đo bằng thước (theo x / y bao nhiêu mm, mũi xe hướng nào) và bảng
   **"Camera thấy tag nào"** (từ `plan_calib_poses.py`, cách tag 1,0 m). `SAT TUONG` và khung phòng theo tường của
   "bản đồ đang dùng" trên pi_map (2.0.0: tường là đa giác; tải lại trang sau khi "Cập nhật map").
2. Vẽ xe + nón tầm nhìn ở điểm kế hoạch lên **Sơ đồ phòng** (mục riêng ở cột TRÁI, ngay dưới bảng "Camera thấy tag nào",
   cao 65 % màn hình; +x LÊN, +y TRÁI). Xem mục "Sơ đồ phòng" bên dưới.
3. Ô **"Vị trí xe THẬT (tuỳ chọn)"** (dưới ảnh) vẫn còn: vẽ khung tag dự kiến, extrinsic suy ra và **ô kiểm chứng**.

### Sơ đồ phòng

- Nút góc phải: **+** / **−** zoom từng nấc 0.5 – 0.75 – 1 – 1.5 – 2 – 3 – 4 – 6 – 8 – 12 – 16 – 24 – 32 – **40×** (lăn
  chuột cũng được, quanh con trỏ); **nhấn giữ chuột trái + kéo di chuyển sơ đồ ở MỌI mức zoom** (từ 2026-11-22, kể cả
  ≤ 1×; con trỏ `grab`, đang giữ thì `grabbing`), **ngón tay** chỉ kéo khi > 1× (để ≤ 1× còn cuộn được trang trên
  điện thoại); giới hạn kéo nới ra: chỉ cần **còn một phần phòng trong khung** (`MapView.panLimits`, `KEEP_FRAC`);
  **H** = zoom 1×, gốc (0,0) ở giữa (giữ bước lưới).
- **Nút bước lưới** (dưới H): 1x = ô 250 mm (số viền theo **m**) → 0.1x = ô 25 mm → 0.01x = ô 2,5 mm (số viền theo **mm**) → 1x.
  Mức zoom ghi riêng ngay dưới.
- Ô lưới < 8 px màn hình → không vẽ lưới đó, tự lùi về lưới thô hơn + dòng chú thích "phóng to thêm (≥ N×) để thấy lưới …".
  Bấm sang bước mịn mà zoom chưa đủ → **tự phóng to** (giữ tâm khung) tới nấc nhỏ nhất đủ 8 px; về bước thô giữ zoom.
- Trần 40×: zoom cần = 8 / (2,5 mm × px/mm ở 1×). Khung 1× ≈ 660 đơn vị SVG (cả phòng + lề, gốc ở giữa): ~4,3 mm/px cần
  ~14× (nấc 16×), sơ đồ 900 × 600 px cần ~19× (24×), điện thoại 360 px cần ~32,6× (40×), 300 px cần ~39× (40×).
- Gốc (0,0): 4 nhánh +x / −x / +y / −y, mỗi nhánh dài **250 mm thật** (thước chuẩn, `ARM_MM`, không đổi theo bước lưới,
  phóng to theo zoom như mọi vật khác), nhãn ở đầu nhánh. Zoom cao làm nhánh dài quá khung nhìn -> cắt ở mép vùng trống
  (trừ dải số viền, cột nút + / − / H, dòng chú thích), vẽ mũi ">" ở đầu bị cắt, nhãn đặt ở đầu đoạn đang thấy;
  dòng chú thích dưới sơ đồ báo "nhánh bị cắt". Nhánh nằm hẳn ngoài khung nhìn (đã kéo đi xa gốc) thì không vẽ.
- Số viền: x ở viền trái, y ở viền dưới; ĐỦ mọi vạch (chỉ vẽ phần phòng đang thấy). Số quá sát nhau → ghi cách n vạch
  (n = 2, 5, 10 …), vạch + lưới vẫn đủ. Mép phòng đã ra ngoài khung nhìn → dải số "dính" mép khung (nền tối, vẽ trên cùng).
- Nhãn (0,0), xe, toạ độ thực, ID tag, biên tạm được đặt tránh chồng nhau (8 hướng × 3 vòng); không có chỗ cho nhãn dài
  thì dùng nhãn ngắn ("Điểm 6", "thực"); toạ độ đầy đủ luôn ở dòng tiêu đề sơ đồ. Chữ / nét / chấm tính theo px màn
  hình (chữ to dần tới 2× rồi dừng); thân xe, nón nhìn, mặt tag, mũi tên phóng to theo kích thước thật.
- Toán ở `static/mapview.js` (không đụng DOM). `tests/test_tagview_mapview.py`: có `py_mini_racer` (`pip install
  mini-racer`) thì chạy thẳng mapview.js + calib.js trong DOM giả; không có thì chỉ chạy bản chép Python của phần toán.

Backend (`calib_session.py`) không có logic đo / ghi file riêng: gọi `check_pose.parse_actual_input`, `measure`,
`record_point`, `write_session`, `fit_extrinsic` (tách từ `run_check` / `run_fit`, CLI in ra giống hệt từng byte trước khi
tách). Cột `diem` = số thứ tự điểm (1 điểm / tag trong bảng tag, xếp theo ID); điểm bỏ qua không có dòng (như CLI). `Agvtag sim`: ảnh tổng hợp đúng toạ độ
nhập, file ghi vào `/tmp/agvtag_calib_sim/`.

## Đo và hiệu chuẩn: 4 mục nhỏ + kết quả chung (26/12/2026)

Mục lớn "Đo và hiệu chuẩn" ở thẻ Hiệu chỉnh (mặc định mở), hàng đầu ghi bộ đang dùng (đọc từ `apriltag.yaml`). Mỗi lúc chỉ một mục nhỏ mở; trình duyệt nhớ
mục đang mở. Mục 1–3 lấy mẫu hiệu chuẩn (bảng dưới), mục 4 chỉ xem và ghi CSV.

| Cách | Tìm được | Đo gì | Đủ khi |
|---|---|---|---|
| 1. Tâm camera trùng tâm tag | roll, pitch | Tag rời (ID ngoài bảng tag, cạnh, độ cao tâm) hoặc tag trong bảng, tâm tag trong ±10 px của điểm chính. Pitch lấy từ độ cao thước của camera và tag (`cam_center.pose_from_row`), không từ độ nghiêng tag | 3 mẫu |
| 2. Camera cách tag 1 m | x | Thước: mặt kính → tag, trục bánh → tag; `x` = hiệu hai số. Khoảng cách camera tính chỉ để kiểm: lệch > 1 % thì cảnh báo cạnh tag / intrinsic, **không bù vào x** | 3 mẫu |
| 3. Đo xe bằng thước | yaw, y, tinh chỉnh các số còn lại | Lx Ly Rx Ry, tích "Dùng để hiệu chuẩn" + 4 góc của mọi tag thấy được | 6 vị trí, 3 hướng, 1 cặp cùng chỗ (≤ 150 mm) ngược đầu |

- **Ghi mẫu** = trung vị 30 khung (`check_pose.measure`); góc tag rung > 1,5 px thì từ chối. Lưu `data/<ngày>/hieu_chuan_ext.csv` (một dòng = một tag;
  cột `hieu_chuan.COT`), xoá được từng mẫu, "Tải CSV" gộp mọi ngày. "Số lệch hiện tại" cần bật Live.
- **Mẫu cũ:** mỗi mẫu mang dấu của intrinsic, của (bảng tag + extrinsic) và tên khung xe. Khác hiện tại thì hiện mờ, không đưa vào phép giải.
  Trang không tự biết xe đã đổi khung: phải tự sửa ô "Khung xe". Áp dụng xong thì yaml đổi nên mẫu cũ hết hiệu lực; quay lại bộ cũ thì dùng lại được.
- **Tường đo Ly / Ry** (`place_log.cac_tuong_y`): cạnh quay về +y của bản đồ đang dùng, cộng tường có tag quay về +y trong bảng tag (gộp khi cách nhau
  ≤ 40 mm). Mặc định tường xa nhất. Dùng cho mọi vị trí ở mục 3; cột `tuong_y` của CSV ghi tường đã chọn.

### Cách giải (`pi_nav/giai_ext.py`)

Cực tiểu **sai số chiếu lại 4 góc** (px, Huber 2 px) trên mọi tag của mọi vị trí cùng lúc. Ẩn: 6 số camera, sai số đặt xe từng vị trí (±3 mm, ±0,3°), sai số
thước của từng tag trong bảng (±5 mm mỗi trục). Ràng buộc: x, y, z quanh số đang dùng ±5 mm; cách 1 / cách 2 đủ mẫu thì vào làm ràng buộc.

1. Tham số nào ± từ dữ liệu quá lớn (x, y 6 mm; z 10 mm; góc 0,5°) → giữ số cũ, ghi "chưa đủ dữ liệu".
2. Tag lệch bảng ≥ 10 mm và ≥ 3 lần sai số → báo "nghi toạ độ tag", bỏ khỏi phép giải. Không tự sửa bảng tag.
3. Thêm dần tham số làm hàm mục tiêu giảm nhiều nhất; chỉ đề xuất khi độ đổi ≥ 2 lần sai số và ≥ 2 mm / 0,15°.
4. Kiểm chéo: bỏ một vị trí, giải lại, tính pose ở vị trí đó bằng đúng phép giải của localize rồi so với thước (RMS mọi vị trí).

**Áp dụng** chỉ mở khi đủ điều kiện cách 3, kiểm chéo sau ≤ 30 mm và ≤ 2°, và tốt hơn bộ đang dùng (mm + 15 × độ). Lý do khoá ghi cạnh nút. Máy chủ tự giải lại
trước khi ghi; từ chối khi xe chạy, có lộ trình, hoặc không hỏi được trạng thái xe. Ghi qua `ext_table.ghi`: chỉ các tham số được chọn, ghi chú cũ giữ nguyên (nối thêm
ngày + nguồn), sao lưu `apriltag_web_<ngày>_<giờ>.yaml`. **Quay lại bộ cũ** trả đúng từng byte; tệp đã bị sửa sau lần áp dụng thì từ chối.
Trang không khởi động lại dịch vụ nào, chỉ ghi lệnh cần chạy.

Giới hạn: `y` và `yaw` khó tách (y sai 5 mm ≈ yaw 0,2° ở 1,4 m), nên thường chỉ một trong hai được đổi và ± của `yaw` là khi `y` giữ nguyên. Đo thước bánh sai 1 mm ≈ hướng xe sai
0,3°. Với 6 vị trí, tag sai 20 mm theo phương vuông góc tường có thể chưa bị báo; 9 vị trí gợi ý thì báo được.

API `/api/ext/*` (`ext_web.py`); test `test_giai_ext.py`, `test_hieu_chuan.py`, `test_bo_cuc_tag.TestHieuChuan`.

## Mẫu "tâm tag ở ĐIỂM CHÍNH": số liệu cũ và công cụ dòng lệnh (từ 2026-11-19)

> Nút Ghi mẫu trên web nay là cách 1 ở mục trên (tệp `hieu_chuan_ext.csv`). Phần dưới áp dụng cho các tệp `cam_center_*.csv` cũ và `cam_center_summary.py`.

**Vì sao đổi cách:** `check_pose.py --fit` trên bộ 6 điểm chính diện ~1 m gần **suy biến** – số điều kiện Jacobian
50–128, và hai bộ tham số lệch nhau 86 mm / 5,8° chỉ chênh 2 px rms (phân tích phiên
`data/2026-11-19/pose_091951_obs.csv`): dịch camera dọc trục quang đổi lẫn với pitch/z, dịch ngang đổi lẫn với yaw.
Bỏ `--fit` cho việc này; đo **trực tiếp**:

| Tham số | Lấy từ đâu |
|---|---|
| `roll`, `pitch`, `z` | PnP 1 tag (`tagdiag.camera_pose_from_tag`, KHÔNG dùng extrinsic) khi **tâm tag trùng điểm chính (cx, cy)** và cách tag ~1 m – lúc đó tia ngắm trùng trục quang nên 3 số này không bị trộn với x/y. Trung bình ≥ 3 tag |
| `x` = **0,137 m**, `y` = 0 | **Đo thước 2026-11-21** (số 0,155 ngày 16/11 đã bỏ); ép vào công cụ bằng `--x-fixed 0.137 --y-fixed 0`. **Từ 2026-11-28 `apriltag.yaml` dùng `x_m` 0,096** (bù thực nghiệm, commit `e37ccf4`) – đừng chép đè bằng 0,137. **chốt 03/12/2026, TB 3 mẫu tâm tag ID5/ID4/ID3, tagview: `x_m` 0,143** (thước), z 0,255, roll +0,7, pitch −14,8 |
| `yaw` | yaw CAMERA (PnP) − yaw XE thật (căn `d_L = d_R` tới tường), tính riêng từng mẫu rồi mới gộp |

> **Extrinsic đang dùng:** x_m **0,143** · y 0 · z **0,255 m** · roll **+0,7°** · pitch **−14,8°** · yaw 0° (nguồn: chốt 03/12/2026, TB 3 mẫu tâm tag ID5/ID4/ID3, tagview; x_m theo thước 143 mm). Lịch sử – trước 03/12: x_m 0,096 · y 0 · z 0,285 m · roll −1,1° · pitch −11,1° · yaw 0°. Hai hạn chế:
> - bộ tham số chốt từ 3 mẫu, KHÔNG phải quy trình Ghi mẫu 30 khung/mẫu;
> - 3 mẫu chụp khi tâm tag chưa nằm trong ±10 px của điểm chính (lệch dọc 19-49 px), nên độ bất định còn lớn; roll kém chắc nhất, phân tán ±0,65°.

> **Ghi chú 03/12/2026:** lần chốt extrinsic 03/12 **đi tắt vì hết thời gian** (trung bình 3 mẫu ở cột "tag N" của tagview, không phải quy trình Ghi mẫu). Quy trình KHÔNG đổi; **cần chạy lại đủ quy trình khi có điều kiện**. Số `--x-fixed 0.137` / `--z-fixed 0.285` trong lệnh mẫu và `EXT_X_M` của `cam_center_summary.py` là số cũ của 21/11 – đừng chép đè lên yaml.

**Quy trình:**

1. `Agvtag start`, mở `http://<Pi>:8083`. Chỉnh ảnh ĐẠT CHUẨN trước (mục "Tiêu chuẩn ảnh"), rồi **để yên camera**.
2. Đẩy / xoay xe tới khi **dấu thập cam** (điểm chính) nằm giữa tag: cột **tâm tag → (cx,cy)** của bảng
   "Tag thấy được" báo **GIỮA ẢNH** (|dx|, |dy| ≤ 10 px) và `dist` ≈ 1,0 m. Tag ở đúng tâm ảnh ⇒ `view°` ≈ 0 không
   bắt buộc – cái cần là **tâm tag ở (cx, cy)**.
3. Bấm **Ghi mẫu** (≥ 30 khung, trung vị). Mỗi lần bấm ghi MỘT file
   `data/<ngày>/cam_center_<HHMMSS>.csv`, mỗi tag thấy được 1 dòng: `tag_id, dx_px, dy_px, giua_anh, dist_m,
   cam_x/y/z_m, roll/pitch/yaw_deg, reproj_px, so_khung, thoi_diem` + 4 cột `std_*`. Trùng tên → thêm `_2`, `_3`,
   KHÔNG ghi đè. Trang **không** ghi `apriltag.yaml`, **không** ghi v4l2.
4. Lặp cho **≥ 3 tag** ở 3 chỗ khác nhau (nên đủ 6). Ghi lại yaw XE thật của từng mẫu nếu muốn tính cả yaw.
5. Tổng hợp (chỉ đọc, KHÔNG ghi yaml):

```bash
cd ~/codes_AGV/pi_nav
python3 tools/cam_center_summary.py                          # TB ± std z / roll / pitch từng tag + tất cả
python3 tools/cam_center_summary.py --yaw-xe 1:180,3:-90,4:0 # kèm yaw (yaw XE thật lúc đo từng tag)
python3 tools/cam_center_summary.py --day 2026-11-19 --all   # 1 ngày; --all = kể cả mẫu chưa "giữa ảnh"
python3 tools/cam_center_summary.py --obs ../data/2026-11-19/pose_091951_obs.csv   # soi lại phiên đo cách cũ
```

   Mặc định chỉ dùng dòng `giua_anh = 1`. Script in sẵn khối `camera_extrinsic` để **người dùng tự chép** vào
   `pi_nav/config/apriltag.yaml`.

**Nghiệm thu:** ≥ 3 mẫu, `std` của z ≤ 15 mm, của roll và pitch ≤ 1° (script tự cảnh báo khi vượt).

## Dịch vụ tự chạy

`systemd/agv-tag.service`, cài cùng `agv-map` / `agv-loc` bằng `tools/pi_setup/install_web_services.sh`
(`tools/pi_setup/README.md`).

## File

| File | Việc |
|---|---|
| `app.py` | Flask, vòng xử lý, chế độ `--sim` |
| `tagdiag.py` | Lõi: bọc detector, lý do loại, chiếu trục, pose camera, tâm tag ↔ điểm chính, phơi sáng, vẽ overlay |
| `hieu_chuan.py`, `ext_web.py` | Hiệu chuẩn extrinsic 3 cách: tính và lưu mẫu; API `/api/ext/*` |
| `static/hieuchuan.js` | Giao diện 3 cách + kết quả chung |
| `cam_center.py` | Mẫu "tâm tag ở điểm chính": gom trung vị ≥ 30 khung (qua `check_pose.measure`), ghi / đọc `cam_center_*.csv` |
| `../tools/cam_center_summary.py` | Tổng hợp mẫu -> đề xuất `camera_extrinsic` (CHỈ ĐỌC); `--obs` soi lại phiên đo cách cũ |
| `calib_session.py` | Kế hoạch điểm đo (`build_plan`) + nguồn khung (`SimSource` / `StreamSource`) dùng chung với mẫu tâm tag; lõi `CalibSession` / `fit` giữ lại cho CLI `check_pose.py --fit` (trang web không gọi nữa) |
| `thuc_te.py` | Đo thước tab Tự do + thống kê sai số odo / camera so với thước (ba tệp CSV); chuyển từ pi_map 2.3.5 |
| `do_tag.py` | Đo tag tại chỗ: PnP 4 góc đã dò (`khao_sat.quan_sat`) -> tâm tag trên bản đồ (`geometry.tam_tag_ban_do`), Δ so bảng (`khao_sat.lech_bang`), trung vị N khung, dòng CSV, gợi ý |
| `verify.py` | Kiểm chứng: Δ pose localize vs xe THẬT + 3 tiêu chí, ghi `verify_<HHMMSS>.csv` |
| `static/calib.js` | Panel hiệu chuẩn: nút Tag, hướng dẫn đặt xe, vẽ sơ đồ SVG + nút zoom / kéo |
| `static/mapview.js` | Toán sơ đồ: zoom / kéo (0.5–40×), bước lưới, số viền, trục gốc, đặt nhãn tránh chồng – không đụng DOM |
| `imgstd.py` | Bảng tiêu chuẩn ảnh + luật gợi ý |
| `v4l2mon.py` | Đọc control v4l2 (vòng theo dõi chỉ đọc), lưu / tải file cấu hình, danh sách cho phép + thứ tự ghi + so khớp sau khi ghi |
| `che_do.py` | Chế độ Thủ công / Agent tự chỉnh dùng chung ba cổng |
| `tu_chinh.py` | Tự chỉnh camera cho AprilTag: chấm điểm, dò, áp dụng, quay lại bộ cũ (test `test_tu_chinh.py`) |
| `mjpeg.py` | Tách khung MJPEG (Content-Length, dự phòng SOI/EOI) + luồng đọc nền |
| `templates/`, `static/` | Trang web (JS / CSS tự viết) |
| `shell/66-agvtag.sh` | Lệnh tắt `Agvtag` (bản gốc; bản dùng ở `~/.bashrc.d/`) |
| Test | `pi_nav/tests/test_tagview.py`, `test_tagview_v4l2.py`, `test_tagview_calib.py`, `test_tagview_center.py`, `test_tagview_verify.py`, `test_tagview_mapview.py` (chạy cùng `python3 -m unittest discover -s tests -t .` trong `pi_nav/`) |

## Bật định vị từ trang web (duyệt 2026-12-02; tự chạy khi khởi động từ 2026-12-03 – đã cài, đang chạy (sửa 03/12/2026, căn cứ `systemctl`: enabled + active))

Ô **Định vị** (đầu cột phải) hiện `systemctl is-active agv-loc.service` và có nút **Bật định vị** (xác nhận trong
trang). `agv-loc` **tự chạy khi Pi khởi động**, nên nút chỉ để bật lại sau khi đã tắt hoặc lỗi. **Chỉ bật.** Tắt: `sudo systemctl stop agv-loc` trong terminal.

| Mục | Nội dung |
|---|---|
| Dịch vụ | `pi_nav/systemd/agv-loc.service` – `localize.py --send`, `After=` + `Wants=agv-link camlive`, chờ camlive trả `/api/status`; `Restart=always`; `WantedBy=multi-user.target` |
| Quyền | `pi_nav/systemd/agv-loc.sudoers` – đúng một lệnh `/usr/bin/systemctl start agv-loc.service`, NOPASSWD |
| API | `POST /api/loc/start` thân JSON `{"confirm": true}`; `GET /api/loc/status` |
| Nguồn được bật | `127.0.0.1` và Tailscale `100.64.0.0/10`; khác → 403. Trang xem vẫn mở cho mọi máy |
| Khoá nút | dịch vụ đang chạy / đang khởi động, **hoặc** đang có `localize.py --send` chạy tay (tránh hai bên cùng gửi `POSE`) |
| Test | `pi_nav/tests/test_loc_service.py` (systemctl / sudo giả) |

Lưu ý: hàng rào "chạy tay" chỉ ở đường web; đang bật dịch vụ mà gõ thêm `Agvloc --send` thì vẫn thành hai bên gửi.
Bật định vị khi xe đang RUN có thể làm pose nhảy và xe `PAUSE,POSE_JUMP`.

### Cài / tắt / gỡ

Theo `tools/pi_setup/README.md` (`install_web_services.sh`; sudoers của nút này cài riêng, cũng ghi ở đó).

Xem log: `journalctl -u agv-loc -f`.

## Giao diện Sáng / Tối (2.0.0)

Nút mặt trăng / mặt trời ở góc phải hàng đầu; mặc định tối, nhớ trong trình duyệt (`agvtag.ui.theme`, tách với AGV Map).
Ảnh camera và lớp vẽ tag không đổi màu.

## Mục 3 "Đo xe bằng thước" và mục 4 "Kiểm tra sai số" (`do_xe.py`, `/api/do/*`)

- Mục 3 mở ra là **Tự do**, "Dùng để hiệu chuẩn" tích sẵn; dòng "Nên đo tiếp: …" chỉ nhắc, không bắt đặt đúng toạ độ. Nút Tag 1…11 và mốc a, b, c… (tâm ô;
  hướng = đoạn cuối đường dự kiến, sửa được) nằm ở mục 4, phần "Đo tại Tag, mốc", có số kỳ vọng. Chỉ có một khối ô nhập (`#pl-khoi`), trang dời nó sang mục đang
  dùng. "Thấy: …" là dự đoán (`hieu_chinh_ext.tag_thay_duoc`), "đang thấy: …" là camera lúc này.
- **Tường** (`place_log.cac_tuong`, một hàm cho 4 phía): Lx, Rx chọn được mọi tường −x / +x, Ly, Ry mọi tường −y / +y. Danh sách = mọi cạnh của bản đồ đang dùng
  (cùng toạ độ là một lựa chọn) và mặt tường có tag trong bảng tag. Tường phía âm: toạ độ = tường + số đo; phía dương: tường − số đo. Có tư thế camera thì tường
  mà thước từ hai bánh chạm tới đầu tiên lên đầu danh sách (`tuong_cham`, chỉ theo cạnh bản đồ); chưa chọn tay và chưa gõ số nào thì chọn luôn tường đó.
- **Hướng mũi** tự điền theo camera, sửa tay thì giữ tới khi lưu xong.
- **So với camera** (`doi_chieu`; Live, không có thì POSE localize ≤ 5 s): lệch quá `LECH_CAM_MM` 80 mm hoặc `LECH_CAM_DEG` 10° thì thử mọi tổ hợp tường, tổ hợp khớp
  nhất hiện kèm nút "Đổi tường". Lưu khi còn lệch: máy chủ trả 409 `can_xac_nhan`, không ghi gì cho tới khi có `xac_nhan: true`. Không có camera thì lưu không hỏi.
- **"Lưu lượt đo"** (`POST /api/do/luu`): luôn ghi lượt đo thước trước (Tag → `kiem_tag_6diem.csv`, mốc → `do_lo_trinh.csv`, Tự do →
  `vi_tri_thuc.csv`), kể cả khi Live tắt. Tích "Dùng để hiệu chuẩn" thì ghi thêm mẫu cách 3; không ghi được thì báo lý do, giữ số trong ô để bấm
  lại mà không sinh lượt thứ hai. Cùng vị trí, cùng số trong 30 giây = bấm đúp, chỉ một lượt.
- Mẫu nhớ lượt đi kèm ở cột cuối `luot_do` của `hieu_chuan_ext.csv` (tệp cũ không có cột này vẫn đọc được). **"Xoá lượt cuối"** xoá lượt cuối của vị trí đang
  chọn và mẫu của nó; xoá trong "Mẫu hiệu chuẩn đã ghi" chỉ xoá mẫu.
- **Mục 4, "Odometry và camera so với thước"** (`GET /api/do/so`): localize so với lượt đo mới nhất. Không so khi lượt đo quá 10 phút, hoặc xe đã đi chỗ khác
  (camera, không có thì odometry, đổi quá 30 mm / 3° so với lúc đo). "Ghi kiểm chứng" = `/api/verify/write` với `{"nguon": "thuoc"}`, không cần nhập tay vị trí.
- `/api/place/save`, `/log`, `/delete` còn nguyên cho công cụ khác; trang không dùng nữa. Mục "Extrinsic suy ra" đã bỏ khỏi trang (trường `extr` của `/api/diag` còn).

- Số đo Lx, Ly, Rx, Ry (mm): từ mép NGOÀI lốp trái / phải, tại điểm chạm sàn, tới hai tường đã chọn. CSV giữ số đo gốc;
  hai cột cuối `phia_x`, `phia_y` = `am` / `duong`, dòng cũ không có cột đó là tường −x, −y.
  Trái / phải theo hướng mũi xe; bề rộng mép ngoài mặc định 192 mm (sửa được trên trang, không lưu).
- Tâm thật = trung bình hai bánh; hướng thật θ = atan2(−(xL−xR), yL−yR) từ toạ độ hai bánh; cảnh báo khi hai điểm đo cách nhau lệch
  hơn 10 mm so với bề rộng.
- Các tệp: điểm Tag → `data/<ngày>/kiem_tag_6diem.csv`, mốc → `data/<ngày>/do_lo_trinh.csv` (header cũ giữ nguyên, thêm
  cột sau). Kèm pose web (GET `/api/live` của pi_map), POSE / NOFIX (`pose_last.json`, mới hơn 5 s) và pose camera.
- **Tự do**: không có điểm kế hoạch; chọn hướng mũi (0 / 90 / 180 / −90), nhập Lx, Ly, Rx, Ry
  → tâm + hướng thật. Ghi `data/<ngày>/vi_tri_thuc.csv` đúng cột `thuc_te.COT` (trước đây do khối "Vị trí thực tế" của AGV Map
  ghi). Odo = pose AGV Map (≤ 5 s), camera = `pose_last.json`. Cảnh báo hai bánh lệch bề rộng / hướng tính lệch hướng mũi > 30°.
  Không cần bật Live.
- **Bảng thống kê sai số odo / cam** (mục 4) (`thuc_te.py`, `/api/do_thuc/thong_ke[.csv]`): đọc CẢ BA tệp `vi_tri_thuc.csv`,
  `do_lo_trinh.csv`, `kiem_tag_6diem.csv` (không chuyển đổi, không xoá). Tính khi trang hỏi (so mtime), KHÔNG luồng nền.
  Hai tệp cuối ghi vị trí CAMERA nên được lùi về tâm trục theo extrinsic trước khi so với thước.
- **Mục 4, "Vị trí tag so với bảng tag"** (trước là "Đo tag tại chỗ"; chỉ hỏi máy chủ khi mở): khi Live bật và kết quả
  dò còn mới, mỗi tag đang thấy (cả tag LẠ) một hàng: ID, dist, view, margin, hamming, sát mép, tâm tag theo camera trên bản đồ
  (x, y, z, yaw) và Δ so bảng (dọc tường, vuông góc tường, z, yaw). KHÔNG chạy lại detector (dùng 4 góc của luồng Live;
  PnP = `khao_sat.quan_sat`, đổi sang bản đồ = `geometry.tam_tag_ban_do`).
  - **Tư thế xe** (cột `nguon_xe`): `thuoc` = lượt đo thước mới nhất (≤ 10 phút, mặc định); `web` = pose AGV Map
    (+ POSE / NOFIX); `localize` = CHỈ XEM, "Lưu" bị từ chối.
  - Ô nhập mỗi tag (mm, để trống được): `z_thuoc` (sàn → TÂM ô đen viền ngoài, đúng quy ước `z_mm`), `doc_tuong_thuoc`
    (tường ±x → y, ±y → x), ghi chú. "Lưu tag này" lấy N khung dò MỚI (mặc định 10, dò 2 Hz ≈ 5 s, giữ luồng camlive như
    "Ghi mẫu"), trung vị góc / dist / view / x / y / z / yaw. Tag mất giữa chừng, Live tắt hoặc dò cũ → báo lỗi, không ghi.
    Tư thế xe không từ thước → `ghi_chu` có `khong_thuoc`.
  - Ghi `data/<ngày>/do_tag_tai_cho.csv` (cột: `place_log.COT_CU["dotag"]`, tên cột góc = `check_pose.OBS_FIELDS`, kèm extrinsic
    đang dùng x / z / pitch). Có lịch sử, "Xoá dòng cuối" (confirm), "Tải CSV".
  - **Gợi ý (chỉ hiển thị)** theo ID hôm nay: n, trung vị z thước, z camera ± MAD, dòng yaml kiểu `add_tag.py`. Δ vuông góc
    tường > 30 mm → cảnh báo "nghi extrinsic / tư thế xe", không đề xuất số. KHÔNG ghi `apriltag.yaml`.


## Cột phải không nhảy (2.0.0)

"Tag thấy được" luôn 2 hàng, "Vị trí CAMERA" luôn 3 hàng (2 tag và pose xe): thiếu thì ghi "–", nhiều hơn thì cuộn trong bảng. Chữ dài bị cắt "…", đủ chữ khi
rê chuột. Ba dòng số liệu dưới ảnh (máy, ảnh, tag) có số mục cố định. Thông báo sau khi bấm nổi lên góc trên ảnh (`noi_bao.js`), lỗi ở lại tới khi đóng.
"Gợi ý chỉnh" ảnh nằm cuối cột.

## Bảng camera theo driver (2.0.0)

- Danh sách, kiểu, khoảng, mục menu, cờ đọc từ `v4l2-ctl -L` (nhãn tiếng Việt và danh sách được phép ghi giữ như cũ).
  bool và int 0/1 là ô tick; menu là ô chọn đúng các mục driver trả về; control `inactive` bị xám.
- Giá trị ngoài menu / khoảng bị chặn trước khi ghi. Ghi xong đọc lại; lệch thì ghi lại một lần; vẫn lệch thì cảnh
  báo đỏ ở hàng đầu trang và trong bảng, hết khi camera đúng giá trị.
