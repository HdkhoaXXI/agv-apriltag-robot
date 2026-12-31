# pi_map – Bản đồ web AGV

Giao diện web quản lý bản đồ, hiện xe, vẽ vật cản cho AGV. Flask + canvas, cổng **8082**.

## Cấu trúc

```
pi_map/
├── app.py              # Flask app chính
├── gen_default.py      # Sinh default.json từ config.h + apriltag.yaml
├── map_grid.py         # Quy đổi toạ độ ↔ ô lưới, phân loại ô (thuần Python)
├── tu_ne.py            # Tự né vật cản khi PAUSE vì ToF (mặc định tắt)
├── map_store.py        # Lưu / mở / xoá bản đồ người dùng (~/agv_maps/)
├── agv_state.py        # Đọc trạng thái AGV (phiên, kết nối ESP)
├── map_layers.py       # LỚP BẢN ĐỒ + chuyển đổi file bản đồ sang định dạng 2 (đọc file cũ)
├── v4l2_cfg.py         # Lưu / tải cấu hình camera v4l2 – TÁI DÙNG pi_nav/tagview/v4l2mon.py
├── esp_frames.py       # Phân tích khung ESP tự phát ($ODO/$STA/$EVT/$CSV/$PWR) – thuần Python
├── live_state.py       # Gom khung thành trạng thái LIVE (pose, vệt, sự kiện, đích)
├── esp_listen.py       # Đọc ~/agv_link/esp.sock – lớp ĐỌC, không ghi byte nào
├── esp_ctl.py          # ĐƯỜNG GHI DUY NHẤT: GOTO / GO / PAUSE / STOP / TURN (Pha 2) + dòng chữ `pose x y θ`, `v <mm/s>`
├── vi_tri_thuc.py      # hàng POSE: camera, lượt đo thước cuối, cảnh báo vùng ESP
├── ctl_watch.py        # Nhịp sống trình duyệt đang lái -> tự PAUSE (không chạm socket)
├── quyen_lai.py        # Quyền điều khiển: một thời điểm một tab được lái
├── ctl_csv.py          # CSV mỗi lượt lộ trình -> data/<ngày>/ (chỉ ghi file)
├── sim_source.py       # Nguồn khung giả lập cho `Agvmap sim` (không cần xe)
├── tag_predict.py      # Nón camera + tag dự đoán (tái dùng pi_nav/localize.py --predict)
├── quet_tag.py         # SCAN / TAGOK: soát bản đồ, ghi config_scan.h, ghi + phân tích ảnh khảo sát
├── xuat_quet.py        # Ghi config_scan.h + mã quét + lệnh build / nạp (không build, không nạp)
├── maps/
│   └── default.json    # Bản đồ mặc định (CHỈ ĐỌC, sinh từ repo)
├── static/             # icons.svg (sprite biểu tượng DUY NHẤT) + ICONS_LICENSE.md + CSS + JS.
│                       #   icons.js (vẽ biểu tượng lên canvas qua Path2D),
│                       #   viewmath.js (khung nhìn), theme.js (màu/tương phản), geom.js
│                       #   (giao cắt / tự khép), layers.js (lớp bản đồ) – THUẦN, không DOM;
│                       #   shapes.js (màu + khoá + thanh công cụ của hình), map.js, live.js, ui.js,
│                       #   quet.js + quet_sua.js (SCAN / mục "Lộ trình dò tag", vẽ trên bản đồ chính)
├── templates/          # HTML
├── tests/              # Unit test
├── shell/              # Lệnh tắt Agvmap (sao vào ~/.bashrc.d/)
├── systemd/            # Dịch vụ tự chạy
└── install_service.sh  # Cài dịch vụ (chạy bằng sudo)
```

## Chạy nhanh

```bash
cd ~/codes_AGV/pi_map
python3 app.py                # cổng 8082
python3 app.py --sim          # giả lập vị trí xe
```

Mở trình duyệt: `http://<ip-pi>:8082`

## Lệnh tắt Agvmap

Sao file shell vào bashrc.d:
```bash
cp pi_map/shell/65-agvmap.sh ~/.bashrc.d/
source ~/.bashrc
```

Rồi:
- `Agvmap` – trạng thái + địa chỉ
- `Agvmap start` – bật
- `Agvmap stop` – tắt
- `Agvmap sim` – bật với giả lập xe

## Dịch vụ tự chạy

`systemd/agv-map.service`, cài cùng `agv-tag` / `agv-loc` bằng `tools/pi_setup/install_web_services.sh`
(`tools/pi_setup/README.md`). Dịch vụ chạy là **có đường điều khiển xe** ngay khi Pi khởi động.

## Test

```bash
cd ~/codes_AGV/pi_map && python3 -m unittest discover -s tests -q
```

| File test | Khẳng định |
|---|---|
| `test_esp_frames.py` | lớp phân tích: dòng giả cho **mọi** loại khung + dòng rác / sai checksum / thiếu trường |
| `test_live_state.py` | pose, vệt theo N giây, 10 sự kiện, POSE_FIX, đích, lượt chạy mới xoá node cũ |
| `test_esp_listen.py` | **socket giả trong thư mục tạm**: đọc được khung · **không ghi byte nào** · mất socket thì tự nối lại |
| `test_no_write.py` | quét mã pi_map: **chỉ `esp_ctl.py` được ghi** (một `sendall`, 5 lệnh); file khác không `send`/`write`, không dựng khung |
| `test_esp_ctl.py` | **máy chủ giả**: lệnh, khung + CS, seq; lệnh lạ / ô ngoài 54 ô → 0 byte; IP lạ → 403; mất nhịp sống khi RUN → đúng một `PAUSE` |
| `test_ctl_lotrinh.py` | lộ trình với máy chủ giả: thứ tự, chờ `PATH_DONE`, tạm dừng, các điều kiện huỷ, Xoay / `TURN`, chỉ 5 lệnh |
| `test_lap_duong.py` | né chướng ngại: so wavefront với `pathfinder.h` (g++), ô / cạnh chặn, điểm rẽ, bộ điều phối, `GO` lệch đoạn |
| `test_lotrinh_ve.py` | đường dự kiến khớp bộ lập đường, mô phỏng (hằng số khớp firmware), đường xe đã đi |
| `test_ctl_js.py` | `static/ctl.js`: STOP hai trạng thái, danh sách điểm, "Đi ngay" phải xác nhận, "Chạy lộ trình" gửi ngay, lớp "Vị trí", máy chỉ xem bị khoá nút |
| `test_ghim.py` | cụm ghim đầu thẻ Điều khiển: thấy và bấm được khi cuộn, không che ô đang chọn, PAUSE / STOP; mở POSE; chế độ quét; màn thấp 600 px |
| `test_chu_thich.py` | 12 nút "?": dưới 45 từ, mỗi lúc mở một cái, không tràn |
| `test_muot.py` | hình xe mượt: mẫu `$ODO` theo từng tab, sự kiện `mau` (gửi ngay, không mất / trùng khi nhiều tab và nối lại), phát trễ + nội suy (±180°, nhiều vòng, đặt pose, ESP khởi động lại, mất gói), lớp lưu sẵn giống hệt vẽ thẳng. `do_muot.py` = công cụ đo độ trễ hình, khung/giây và CPU, không phải test |
| `test_live_api.py` | nguồn giả lập đủ loại khung + các API `/api/live*` + sim không im lặng quá 1 s |
| `test_viewmath.py` | khung nhìn: zoom quanh con trỏ, zoom 40 lần không trôi, giới hạn zoom, H, ⌖, kéo, chặn mất bản đồ, băng liên kết theo tuổi khung (chạy JS thật nếu có V8, không thì bản chép Python) |
| `test_js_dom.py` | **chạy THẬT các file JS trong V8 + DOM giả** (`devicePixelRatio = 2`): id nào không có trong `index.html` là FAIL; zoom / kéo / H / ⌖ / Theo xe / băng liên kết / ngăn kéo + localStorage (kể cả khi localStorage ném lỗi); **nút chuột 0 / 1 / 2** và trạng thái con trỏ; cảm ứng 1 ngón kéo / 2 ngón zoom |
| `test_map_layers.py` | định dạng 2: file cũ mở được + **mọi khoá cũ giữ nguyên**, phòng mặc định, `layers` hỏng không làm sập, giữ thứ tự / kiểu người dùng đổi, cảnh báo lệch firmware, `load_map` KHÔNG ghi đĩa, `gen_default` vẫn đủ khoá cũ, grep cả repo; phần JS `layers.js` (kiểu nét, kéo-thả đổi thứ tự) |
| `test_geom.py` | **quầng chọn** (trọng tâm, khoảng cách tới viền, đúng 110 % khi zoom to, tối thiểu 6 px khi thu nhỏ, hình dẹt, tâm không ở gốc toạ độ, độ dày quầng của đoạn thẳng), giao 2 đoạn thẳng (cắt chéo, song song / trùng, **chạm đầu mút**, giao ngoài đoạn), đa giác tự khép (tự cắt, nhiều giao điểm, gần điểm đầu theo zoom), Shift = vuông đúng |
| `test_icons.py` | sprite biểu tượng: không còn emoji / ký tự biểu tượng, mọi `<use>` có `<symbol>` thật, một phong cách 24×24 / 1.75 / `currentColor` / chỉ `<path>`, không tải từ Internet, nút chỉ-biểu-tượng có `title` + `aria-label` |
| `test_theme.py` | **token hình thức** (thang khoảng cách, 4 cấp cỡ chữ, chiều cao 32/36 px, bóng, không mã màu ngoài khối token, đủ 7 trạng thái điều khiển, vòng focus, tương phản chữ trên nền), màu / độ chói WCAG / chọn chữ đen-trắng ≥ 4,5:1 / token có ở cả 2 giao diện / `map.js`+`live.js` không có mã màu viết cứng / bố cục CSS (nút khung nhìn trên–trái, `option` của select, dòng chú thích) |
| `test_kich_ban_video.py` | `kich_ban_video.py` (mốc / chặng cho các cảnh quay của `Agvtest`): 4 mốc trong **đúng tập ô `gridPlanOk`** của bản đồ đang dùng, mọi chặng có đường (kể cả chặng khép), tránh ô bị hình chặn, chặng thẳng cùng hàng / cột, khung quá nhỏ thì **báo lỗi chứ không đoán** |
| `test_scan_tagok.py` | SCAN / TAGOK phía máy chủ: xác nhận bản đồ, **độ phủ tường** thay bảng tag, điều kiện bắt đầu, khoá 409, khởi động lại giữa SCAN, mã quét |
| `test_scan_js.py` | mục "Lộ trình dò tag" chạy THẬT trong V8: không còn hộp nổi, chip theo số đoạn tường, sửa / thêm / xoá / đổi thứ tự điểm, lỗi tại chỗ chặn xác nhận, lớp vẽ trên bản đồ (màu đoạn tường, quạt FOV), không dùng bảng tag |
| `test_v4l2_api.py` | API v4l2 với **camera giả lập** + thư mục tạm: dùng đúng `v4l2mon` của tagview, trường `nguon`, thứ tự ghi, thiếu xác nhận thì không ghi |

**Test không chạm phần cứng:** `tests/__init__.py` cài hàng rào `pi_nav/tests/nohw.py` – mọi lần nối
`~/agv_link/esp.sock` / PTY / `/dev/tty*` trong test đều FAIL ngay.

## Xe chạy LIVE (thêm 2026-11-22)

Trang hiện xe chạy thật để quay video demo sa bàn. Nguồn dữ liệu: **các khung ESP tự phát** đọc từ
`~/agv_link/esp.sock`.

### Điều khiển xe từ web – Pha 2 (đã có code 2026-12-03, **CHƯA chạy trên xe thật**)

Đọc và ghi là **hai kết nối riêng**: `esp_listen.py` vẫn chỉ nghe; mọi byte gửi đi nằm trong `esp_ctl.py` (mỗi lệnh
một kết nối, một khung, chờ ACK / NAK đúng `seq` tối đa 1 s, **không tự gửi lại**). `Agvmap sim` không có đường ghi.

> **`STOP` trên web không phải dừng khẩn cấp – dừng khẩn cấp là công tắc pin.**

- **5 lệnh:** `GOTO`, `GO`, `PAUSE`, `STOP`, `TURN` (1.5.0, lộ trình gửi; từ 28/12/2026 thêm nút "Xoay" ở danh sách mốc, `/api/ctl/xoay {goc}` độ nguyên ±180, khác 0). `GOTO` chỉ nhận 54 ô `i 1..9, j 1..6`, gửi tâm ô
  (`x = −1510 + 250·i + 125`, `y = −1000 + 250·j + 125`). **`GOTO` được ACK là xe chạy ngay**, không cần `GO`.
- **API** (`POST`, thân JSON, trường `cid` = mã trình duyệt): `/api/ctl/goto {i, j}`, `/api/ctl/go`, `/api/ctl/pause`,
  `/api/ctl/stop`, `/api/ctl/heartbeat`. Trả `{ok, ma_loi, info}`. Chỉ nhận từ `127.0.0.1` và `100.64.0.0/10`
  (khác → 403); không phải JSON → 415; điều khiển tắt → 503; ô sai → 400. Không có mật khẩu.
- **Quyền điều khiển (2.7.0, `quyen_lai.py`):** một thời điểm chỉ **một tab** được ra
  lệnh / sửa; máy khác chỉ xem và phải xin quyền, sai quyền → `423 KHONG_CO_QUYEN`. **PAUSE / STOP thì máy nào cũng bấm được.**
  **Ngoại lệ: lệnh gõ terminal / `Agvterm` đi thẳng tới xe, không qua khoá này.** Ép nhả quyền: chỉ từ 127.0.0.1.
- **Nhịp sống:** tab đang giữ quyền điều khiển gửi heartbeat mỗi 1 s (vừa được cấp quyền: hạn 10 s thay cho 3 s, tới khi trang
  tải lại nối xong). Quá 3 s không có nhịp của **đúng trình
  duyệt đó** trong khi `$STA` còn mới báo `RUN` → pi_map gửi `PAUSE` **một lần**, ghi log, hiện cảnh báo trên trang.
  Thôi canh khi web `PAUSE` / `STOP` được ACK hoặc lượt chạy kết thúc.
- **Không bảo vệ được khi:** pi_map chết, bị tắt hay khởi động lại; `esp.sock` / agv-link hỏng; không nhận được
  `$STA` (chưa gửi cho tới khi có lại); `PAUSE` tự gửi không được ACK (chỉ cảnh báo, không thử lại). Lúc đó xe
  **vẫn chạy** – dùng công tắc pin.
- Điện thoại khoá màn hình hoặc tab để nền lâu làm trình duyệt ngừng hẹn giờ → xe sẽ bị `PAUSE`.
- **Nút "Mở khoá" / "Khoá lại" = khoá lệnh của web** (1.4.2; đổi chữ từ RUN / STOP ở 2.7.0). Trạng thái do **máy chủ pi_map** giữ, mọi trình duyệt
  thấy chung (`ctl.khoa` trong khung live). Lam "Khoá lại" = đang cho ra lệnh; bấm → gửi `STOP`, ESP ACK mới khoá. Đỏ
  "Mở khoá" = đã khoá: máy chủ từ chối `GOTO` / `GO` / lộ trình (`KHOA`); bấm → chỉ mở khoá (`POST /api/ctl/unlock`),
  không gửi gì tới xe. pi_map khởi động là **đang khoá**. `PAUSE` luôn bấm được. Mỗi lần bấm ghi vào thẻ Sự kiện.
  **Phạm vi:** chỉ chặn đường qua web – lệnh gõ terminal vẫn tới xe và không đổi trạng thái nút; không liên quan cờ
  phiên `Agvrun`. Web đang khoá mà xe chạy do lệnh terminal: bấm `PAUSE` hoặc `STOP` dưới bản đồ.
- **Thẻ Điều khiển, khung "Lệnh điều khiển" (bản 1.4.0):** một cột `GO` (`MỐC`, `LOOP TOUR` nằm trong khối "Lộ trình", dưới hai nút chạy; `PAUSE` ở hàng cố định dưới bản đồ từ 2.6.1), mỗi nút một dòng
  ghi chú. `GO` luôn hiện, chỉ bấm được khi `$STA` (≤ 2 s) là `PAUSE` và STOP đã mở khoá; lúc khoá ghi rõ lý do (chưa định
  vị, đang chạy…), lúc `PAUSE` ghi lý do của `$EVT,PAUSE` và chặng đang dở. `MỐC` = bật / tắt chế độ thêm mốc.
- **Lộ trình (danh sách mốc):** "MỐC" **thêm ô vào danh sách** (chưa gửi gì), nhãn a…z theo thứ tự tạo, tối đa
  26, không cho trùng điểm liền trước; có Xoá từng điểm / Xoá hết. "Đi ngay" cạnh mỗi điểm có xác nhận: bản đồ không có
  hình = `GOTO` đơn, có hình = lộ trình một mốc né chướng ngại (1.6.0).
  **Danh sách lưu ở máy chủ** (`~/agv_maps/lo_trinh/diem_dich.json`): mọi trình duyệt được phép thấy chung, tải lại
  trang / khởi động lại pi_map không mất. API `GET` / `POST {i,j}` / `DELETE {k,o}` hoặc `{tat_ca:true}` trên
  `/api/ctl/points` (cùng hàng rào IP; `POST`/`DELETE` bắt buộc JSON; không gửi gì tới ESP). Đang chạy lộ trình thì
  khoá (409). **2.5.1:** trang cũng khoá mọi thao tác CHỈNH lộ trình khi `$STA` ngoài IDLE / READY / DONE (xe chạy
  bằng lệnh gõ terminal cũng tính) hoặc lộ trình đang chạy dở, kể cả lúc PAUSE – "Xoá hết", "Xoá", MỐC, ô "Xoay",
  "Chạy từ mốc đầu", "Đi ngay" mờ và chặn cả trong hàm (`ctlBanWhy()`), kèm dòng xám "Đang chạy – khoá
  chỉnh lộ trình". **2.6.1:** "Chạy từ mốc đầu" / "Chạy mốc hiện tại" bị khoá thì hiện "Khoá: <lý do>" ngay dưới nút
  (`ctlRunWhy()` / `ctlTiepWhy()`, gồm cả `ctlBanWhy()`). PAUSE / STOP / "Huỷ lộ trình" không bị chặn; đang PAUSE thì POSE và "Chạy mốc hiện tại" vẫn dùng
  được. pi_map khởi động lại giữa lộ trình → ghi "đã huỷ", **không bao giờ chạy tiếp**. Tải lại trang giữa lộ
  trình: chạy tiếp nếu trang lên lại trong 3 s (2.7.0), quá hạn thì PAUSE và huỷ.
- **Lộ trình** (duyệt 2026-12-03 10:50): "Chạy lộ trình" **bấm là chạy, không hộp xác nhận** (1.5.1; ghi "Bắt đầu lộ trình …" ở thẻ Sự kiện), máy chủ (`ctl_lotrinh.py`) gửi `GOTO` từng
  chặng. API `POST /api/ctl/route {cid, diem:[{i,j},…], so_vong}`, `/api/ctl/route_cancel`; trạng thái ở `ctl.lo_trinh` của
  khung live. Đang chạy thì danh sách khoá, `GOTO` đơn bị từ chối (`LO_TRINH`).
  - Chặng kế chỉ gửi sau `$EVT,PATH_DONE` (trong 250 mm quanh đích) rồi `$STA` `DONE`.
  - Tạm dừng khi `$STA` `PAUSE`; `GO` thì đi tiếp.
  - Huỷ, không tự chạy lại: `STOP` / `IDLE`; NAK của `GOTO`/`GO`/`STOP` (kể cả của chương trình khác; NAK
    `POSE` và `PAUSE` không tính); `GOTO` không được ACK; mất nhịp sống
    > 3 s; "Huỷ lộ trình"; ESP khởi động lại / `FAULT`; `DONE` quá 2 s mà không thấy `PATH_DONE`.
  - **"Huỷ lộ trình":** gửi `PAUSE` rồi mới huỷ; chỉ bỏ qua `PAUSE` khi `$STA` còn mới cho biết xe không `RUN`.
    Sau đó xe ở `PAUSE`: `GO` đi nốt chặng dở, `STOP` bỏ hẳn. `PAUSE` không được ACK → vẫn huỷ, trang báo dùng công tắc
    pin. **ESP trả NAK cho `PAUSE` này → KHÔNG huỷ, lộ trình vẫn chạy**, trang báo lỗi (bản 1.4.0).
  - `PAUSE` bấm đúng lúc xe vừa tới một điểm (trước khi gửi chặng kế) bị NAK và lộ trình **vẫn đi tiếp**.
- **Ô "Xoay"** (1.5.0): mỗi mốc −180…180°, bước 1°, + = ngược chiều kim đồng hồ, mặc định 0. Tới mốc rồi quay **thêm**
  góc đó so với hướng xe lúc tới. `PUT /api/ctl/points {k, o, xoay}`; `diem` của `/api/ctl/route` nhận khoá `xoay`.
  Tới mốc (`DONE`) mà `xoay` ≠ 0 → gửi `TURN`, chờ `TURN_DONE` rồi mới sang chặng kế. `TURN` bị NAK / không được ACK /
  40 s không xong / ESP `PAUSE TIMEOUT` → huỷ, ghi lý do. `PAUSE` – `GO` giữa lúc quay như một chặng. "Đi ngay" không
  xoay. Mốc ở ô rìa có `xoay` ≠ 0: trang cảnh báo "có thể bị NAK WALL". CSV thêm cột `xoay_yc_do, xoay_thuc_do,
  sai_goc_do`; `su_kien` thêm `GUI_TURN`, `XOAY_XONG`. Cần firmware 1.5.0.
- **LOOP TOUR:** nút bật / tắt, không gửi gì. Không màu = "Chạy lộ trình" chạy 1 lần. Xanh = chạy lặp: ô "Số vòng"
  (≥ 2, không giới hạn trên) hoặc ô tích **"Lặp liên tục"** (bản 1.4.1; gửi `so_vong` = 0, khoá ô "Số vòng", hiện
  "vòng x/∞", chạy tới khi bị dừng). Ô tích không được nhớ khi tải lại trang. Chỉ bật được khi ≥ 3 mốc và mốc cuối trùng mốc đầu; máy chủ kiểm lại. Vòng 2 trở đi
  bắt đầu từ mốc b. Ở mỗi mốc / điểm rẽ chờ đứng yên ổn định rồi chờ `POSE_FIX` (`t_max_ms` trong `cho_on_dinh.json`, 0..2000 ms, mặc định 1500; ô "Chờ ở mốc" ghi đè bằng `cho_on_dinh.local.json`). Giữa hai vòng nghỉ tối thiểu 3 s (firmware chỉ xét pin 3S mức yếu khi đứng yên ≥ 2 s); trong vòng đã thấy cờ
- **Quét tag khi dừng (2.1.0):** hết lần chờ mà chưa có POSE và có tag trong phạm vi quét (ô "Phạm vi quét (m)", khoá `quet_tag_r_m`, mặc định 1,0; 0,3–3,0) thì pi_map gửi `TURN` quay về từng tag (gần trước) rồi chờ POSE. Công tắc "Quét tag khi dừng". Chi tiết: `docs/releases/v2.1.0.md`.
  pin yếu 1S / 3S ở `err_hex` của `$STA` → đi hết vòng rồi dừng. Bấm `PAUSE` lúc đang nghỉ → huỷ lộ trình. Mất INA219
  thì **không có** cờ 3S. Trạng thái hiện "Vòng x/N" (liên tục: "x/∞").
- **Lý do huỷ / dừng:** thẻ Sự kiện có mục riêng 10 dòng (huỷ, dừng, tạm dừng, `PAUSE` / `STOP`, pi_map tự `PAUSE`);
  giữ trong RAM của pi_map. "PATH_DONE xa mốc" ghi cả ngưỡng (250 mm) và khoảng cách thực.
- **CSV mỗi lượt** (`ctl_csv.py`): `data/<YYYY-MM-DD>/lotrinh_<HHMMSS>.csv` – `thoi_gian, vong, moc, dich_x_mm, dich_y_mm,
  toi_x_mm, toi_y_mm, sai_so_mm, su_kien, ly_do_huy, tong_vong` (`tong_vong` = số vòng đặt, hoặc `lien_tuc`; cột thêm ở 1.4.1). `su_kien`: `GUI_GOTO`, `TOI`, `TAM_DUNG`, `CHAY_TIEP`, `XONG_VONG`,
  `HOAN_THANH`, `HUY`, `HUY_BI_TU_CHOI`, `DUNG_PIN_YEU`. `sai_so_mm` = Pi tính từ toạ độ `PATH_DONE` tới tâm ô đích.
  "Đi ngay" không ghi CSV. 1.6.0 thêm `GUI_GOTO_RE`, `TOI_RE` (đích = điểm rẽ).
- **Nhớ khi tải lại trang** (1.4.1, `localStorage`): số giây vệt và các ô bật / tắt lớp của thẻ Hiển thị.
- **Chướng ngại** (1.4.2, thẻ Vẽ): danh sách `o1, o2…` (tên giữ nguyên khi ẩn / xoá hình khác), loại, Ẩn / Hiện,
  Xoá, "Xoá hết" (giữ hình đã khoá); bấm dòng để chọn. Lưu trên Pi theo từng bản đồ, kể cả bản đồ mặc định chỉ đọc:
  `~/agv_maps/chuong_ngai/<bản đồ>.json` (mm, `width_mm`); API `GET` / `POST {hinh, ver}` `/api/obstacles/<file>`
  (`ver` cũ → 409, không đè; không hàng rào IP, như lưu bản đồ). Không gửi gì tới ESP, firmware không biết hình.
- **Né chướng ngại** (1.6.0, `lap_duong.py`, tham số `tranh_vat.json`; chi tiết `docs/releases/v1.6.0.md`): ô / cạnh cách
  hình < r = 150 + 50 + nửa nét bị chặn (cả hình ẩn). Lộ trình / "Đi ngay" đi qua các điểm rẽ cùng hàng / cột, lập lại
  trước mỗi `GOTO`; không có đường → không chạy, báo lý do; `GO` khi lệch đoạn > 60 mm → từ chối, huỷ. `GET /api/plan/<bản đồ>`
  trả ô / cạnh chặn + đường dự kiến (chỉ xem). Lệnh terminal không né.
- **Cỡ biểu tượng** (1.8.3): theo mm thật trên sàn, tối thiểu 6 px – bảng ở [`docs/releases/v1.8.3.md`](../docs/releases/v1.8.3.md).
- **Lớp lộ trình** (thẻ Hiển thị, 1.8.1; kéo-thả, nút bánh răng; nhớ ở trình duyệt): **Vị trí** (mốc a, b, c…, "Vị trí đầu",
  "Vị trí đích", nhãn "sai … mm"), **Lộ trình dự kiến**, **Ô đang chọn**, **Ô vật cản tự động (ToF/cản)**, **Viền CAUTION 375 mm**
  (2.8.0; `LT.chon`, `LT.vat`, `LT.vien`), **Quỹ đạo xe** (nút "Xoá" xoá cả ở máy chủ: `DELETE /api/track`,
  `DELETE /api/live/trail`). Thẻ **Mô phỏng**: `docs/releases/v1.6.2.md`. API chỉ xem: `/api/plan/<bản đồ>`, `/api/track`.
- **Ô đích "Đi ngay"** (viền 2 px màu nhấn): nét liền khi chờ xác nhận / ACK, nét đứt khi đang chạy; bỏ khi Huỷ, NAK /
  lỗi, `PATH_DONE`, `STOP` được ACK, hoặc đi điểm khác. Màn ≤ 900 px: ngăn kéo tự đóng khi chọn ô / hỏi xác nhận.
- Trả lời của ESP cho lệnh (giữ 8) gộp chung danh sách sự kiện ở thẻ **Sự kiện** (1.4.1); khi lỗi, thẻ Điều khiển nhắc lại ngay dòng đó. `GOTO` bị `NAK STATE` mà
  `$ODO` (≤ 2 s) cho ô xe ngoài `i 1..9, j 1..6` → thêm dòng chỉ rõ ô đang đứng.
- **agv-link không lọc lệnh**: danh sách trắng chỉ chặn đường qua web, không phải hàng rào tuyệt đối.

Hàng rào của lớp đọc `esp_listen.py` (giữ nguyên cả sau Pha 2):

1. `_ReadOnlySock` chỉ mở ra `recv` / `close` / `fileno` – không có hàm ghi nào để gọi;
2. KHÔNG `shutdown(SHUT_WR)` (đã gỡ 2026-11-23: agv-link coi EOF là client rời và đóng kết nối); `open_read_only`
   `detach()` socket nên không còn đối tượng nào để gọi `send`;
3. test quét mã (`tests/test_no_write.py`) + test chạy thật với máy chủ giả đếm byte nhận = 0
   (`tests/test_esp_listen.py`).

Mất `esp.sock` (agv-link dừng / ESP mất link): **tự nối lại mỗi 2 s**, trang hiện băng đỏ
**"MẤT LIÊN KẾT"**, không treo.

### Khung dùng và trường lấy được

| Khung | Trường | Trang dùng để |
|---|---|---|
| `$ODO,t_ms,x_mm,y_mm,th_mrad,v_mm_s,w_mrad_s` (20 Hz) | pose + tốc độ | vị trí xe, mũi tên hướng, vệt quỹ đạo |
| `$STA,t_ms,mode,pathIdx,pathLen,err_hex,uart_err,loc` (5 Hz) | IDLE/READY/RUN/PAUSE/DONE/FAULT | thanh trạng thái, số node |
| `$EVT,…,NODE,idx,i,j,sai_mm` | node đã qua (**ô lưới**) | chấm node đã qua + số thứ tự |
| `$EVT,…,PATH_DONE,x,y,th_mrad,sai_mm` | pose về đích | chấm đích thật + sai số |
| `$EVT,…,POSE_FIX,dx,dy,dth_mrad,SET\|BLEND\|HOLD` | lượng sửa pose | chấm + mũi tên dx/dy, màu theo kiểu |
| `$EVT,…,POSE_JUMP,dx,dy,dth_mrad,n` | POSE lệch lớn | chấm đỏ + sự kiện |
| `$EVT,…,PAUSE,lý_do,pathIdx` | lý do PAUSE | thanh trạng thái |
| `$EVT,…,LIMIT,L\|R` · `TOF_FAIL` · `LOWBAT,mV` · `BATT_CRIT,mV` · `PI_LOST` · `PI_BACK,s` | an toàn | danh sách 10 sự kiện (đỏ) |
| `$CSV,NAV,t_ms,x,y,th_độ,pha,node,đích_x,đích_y,pwmL,pwmR` (10 Hz khi RUN) | **đích node hiện tại (mm)** + pha | dấu + vàng và đoạn nối xe → đích |
| `$CSV,META,NAV,…,<đích_x>/<đích_y>,B_mm` (1 lần / lượt) | **đích CUỐI của GOTO (mm)** | cờ đích cuối |
| `$CSV,END,NAV,OK\|ABORT` | kết thúc lượt | sự kiện |
| `$PWR,t_ms,bat1s_mV,cur_mA,pow_mW,bat3s_mV` (1 Hz) | áp pin **1S của Pi** (mV) + dòng / công suất / áp **pin 3S của motor** (INA219; trường 5 thêm 2026-11-24, firmware bản 5.22 – khung 4 trường cũ vẫn đọc được). **Trường rỗng = KHÔNG có số đo, không phải pin cạn** | thanh trạng thái (đỏ khi pin 1S ≤ 3500 mV; pin 3S hiện thêm dạng `3S x,xx V`) |
| `$BOOT`, `$ACK`, `$NAK`, `$LOG` | – | sự kiện (NAK màu đỏ), xoá trạng thái cũ khi ESP khởi động lại |

### CHƯA vẽ được vì khung tự phát không có dữ liệu

| Mục | Vì sao |
|---|---|
| **Đường đi ĐẦY ĐỦ** (toàn bộ node đã lập) | chỉ có ở `$PATH`, mà `$PATH` **chỉ trả lời lệnh `GET,PATH`** – pi_map không gửi lệnh. Trang vẽ **node đã qua** (`$EVT,NODE`), **đích node hiện tại** (`$CSV,NAV`) và **đích cuối** (`$CSV,META`); `$STA` cho biết `pathIdx/pathLen` |
| **Khoảng cách ToF** | kênh `$SNS` chưa hiện thực trong `telemetry.cpp`; chỉ có `$EVT,TOF_FAIL` và `PAUSE,TOF` |
| **Trạng thái cản va chạm** | chỉ phát `$EVT,LIMIT,<L\|R>` khi nhấn, không có khung định kỳ |
| **Tình trạng gyro / lỗi an toàn** | gyro: `$STA` không có trường này. Lỗi an toàn: `$STA` **có** `err_hex` thật (cờ cản chốt tới `CLR`), pi_map đã đọc nhưng **trang chưa hiển thị** |

### Nón camera + tag dự đoán

Nón (web 1.4.0): hai tia biên từ tâm camera theo FOV ngang kéo tới **tường phòng** (khung "Diện tích thật"), tô đa giác
gồm cả góc phòng nằm giữa hai tia; camera ngoài khung thì không vẽ. Nón **không** thể hiện tầm gửi được `POSE`
(≈ 1,1 m; mốc này đặt theo ngưỡng tin cậy cũ, từ 1.7.0 `POSE` được gửi tới 1,75 m); tag dự đoán tính riêng. Nón tầm nhìn vẽ từ `camera_extrinsic` (x 0,143 m, y 0, z 0,255 m, roll +0,7°, pitch −14,8°, yaw 0°; chốt 03/12/2026, TB 3 mẫu tâm tag ID5/ID4/ID3, tagview; cũ: x 0,096 / z 0,285 / roll −1,1 / pitch −11,1, trước nữa x 0,137) và **FOV ngang 46,6°**; tag **dự đoán thấy
được** tại pose hiện tại lấy bằng cách **tái dùng `pi_nav/localize.py --predict`**
(`tag_predict.py` → `localize.predict`, cấu hình `pi_nav/config/apriltag.yaml` + file hiệu chuẩn đã
duyệt – chỉ đọc, không chép bảng tag). Một lần gọi ~6 ms; trang chỉ gọi lại khi pose đổi > 20 mm / 2°
và tối đa 2 lần/giây. Thiếu file hiệu chuẩn → vẫn vẽ nón bằng FOV mặc định, phần tag để trống.

**Kết quả PAUSE / STOP** (2.8.0, `dung_bao.js`, băng `#dung-bao`): không được ACK thì máy chủ kèm `xe` (mode, lý do, tuổi khung, còn lăn, link,
lộ trình) vào câu trả lời; `dungBao()` chọn câu + màu. Chỉ mức đỏ khuyên ngắt công tắc pin; khung gần nhất nói xe đứng yên thì không đỏ.
PAUSE bị NAK khi lộ trình còn chạy (khe ngay sau DONE ở mốc) → `_pause_bi_nak` huỷ lộ trình khi còn giữ `_gate`, trả `lt_dung` ("tại mốc b"); xe đã PAUSE sẵn thì giữ lộ trình.

**Nón của pose đang nhập** (2.8.0, `vitri.js` + `drawNonPose`): điền / sửa x, y, θ của POSE thì vẽ nón (cùng `drawCamCone`) + khung xe mờ
tại đó, tắt cùng luật với ô vừa chọn. "Tag dự đoán" bật thì hỏi `/api/live/thay` (trễ 150 ms, cùng `localize.predict`), tô tag và ghi
"Pose này thấy N tag". Kiểu hai nón: bánh răng của "Nón xe" (`NON` trong `live.js`, trình duyệt nhớ). Không gửi gì tới xe.

**Hình "Ra khỏi biên"** (thử nghiệm, `thoat_bien.js`): cùng menu bánh răng "Nón xe" có thêm Quạt thoát được (đậm), Quạt không phạm luật (nhạt)
(màu, α, nét viền) và Mũi tên hướng thoát (màu, nét). Vạch mảnh có gạch ở cuối = đường xe SẼ đi: theo mũi xe, dài đúng quãng dự kiến; đi cùng ô
"Nón xe". Tắt "Nón xe" hay bỏ tick chỉ ẩn hình; trong lúc hộp xác nhận mở thì quạt đậm, mũi tên và vạch vẫn vẽ. Khoá lưu vẫn là `non-cam` (tên cũ).

> **Extrinsic đang dùng:** x_m **0,143** · y 0 · z **0,255 m** · roll **+0,7°** · pitch **−14,8°** · yaw 0° (nguồn: chốt 03/12/2026, TB 3 mẫu tâm tag ID5/ID4/ID3, tagview; x_m theo thước 143 mm). Lịch sử – trước 03/12: x_m 0,096 · y 0 · z 0,285 m · roll −1,1° · pitch −11,1° · yaw 0°. Hai hạn chế:
> - bộ tham số chốt từ 3 mẫu, KHÔNG phải quy trình Ghi mẫu 30 khung/mẫu;
> - 3 mẫu chụp khi tâm tag chưa nằm trong ±10 px của điểm chính (lệch dọc 19-49 px), nên độ bất định còn lớn; roll kém chắc nhất, phân tán ±0,65°.

> `maps/default.json` đã sinh lại 03/12 (x 0,143 / z 0,255 / pitch −14,8); `static/live.js` còn số dự phòng x 0,137.

### API

| Đường | Việc |
|---|---|
| `GET /api/live/stream?trail_s=N` | **SSE** (trang dùng mặc định): gói đầy đủ 5 Hz, xen giữa là sự kiện `mau` |
| sự kiện `mau` trong luồng trên | `{n, p, m, tuoi}`: chỉ mẫu `$ODO` mới, gửi ngay khi vị trí đổi (~20 Hz lúc xe chạy, đứng yên thì không gửi). Chỉ dùng cho hình vẽ; `tuoi` = tuổi mẫu cuối (ms) |
| tham số `&mau=n` (cả hai đường) | số thứ tự mẫu `$ODO` tab đã có; trả `mau: {n, p, m: [[t_ms, x_mm, y_mm, th_mrad, cờ?], …]}` cho hình xe mượt (`static/muot.js`). `n` chung với sự kiện `mau`; `p` đổi khi pi_map khởi động lại |
| `GET /api/live?trail_s=N` | poll (dự phòng khi không dùng được SSE) |
| `GET /api/live/cam` | extrinsic + FOV của camera |
| `GET /api/live/thay?x_mm=&y_mm=&th_deg=` | tag camera thấy được ở pose đang nhập (2.8.0, chỉ tính) |
| `DELETE /api/live/trail` | nút **Xoá vệt** (chỉ xoá vệt trong RAM) |

Đọc socket ở **luồng riêng** (`esp_listen`), Flask chỉ đọc ảnh chụp → đo trên Pi 4 với 1 client SSE:
**≈ 2 % một lõi** (0,5 % toàn máy).

### Nút trên trang

Thẻ **Hiển thị** của ngăn kéo: Lưới · Tag · Xe · Nón xe · Tag dự đoán · Phạm vi quét tag · **Vùng định vị được**
· Đường đi · POSE_FIX (bật/tắt) · **Vệt N s** (0–300, mặc định 20) · **Xoá vệt**.
Thẻ **Sự kiện**: 10 sự kiện gần nhất.
Vệt **ngắt đoạn** (không nối) khi `$EVT,POSE_FIX,…,SET` hoặc hai `$ODO` liên tiếp cách quá 300 mm.

### Lớp "Vùng định vị được" (2.6.0, mặc định TẮT)

Ô tích trong thẻ **Hiển thị** → nhóm "Lớp vẽ". Bật thì tô nhạt (token `--map-loc-zone`) những ô mà **tâm ô** cách
**ít nhất một tag** trong tầm của **dịch vụ định vị**: `min_dist_m` (0,40 m) … `max_dist_m` (1,75 m) —
ngưỡng đọc từ `pi_nav/config/apriltag.yaml` qua `navconfig` (`tag_predict.nguong_khoang_cach()`,
`GET /api/loc-nguong`), **không viết cứng** trong pi_map; sửa yaml rồi tải lại trang là có hiệu lực.

**Chỉ tính khoảng cách phẳng.** Chưa xét hướng camera, tầm nhìn (FOV), vật che, hay chênh cao tag, nên ô được tô
chỉ là điều kiện **cần** để xe định vị được ở đó, không phải đủ — muốn biết tag nào thật sự lọt khung thì dùng
**Tag dự đoán** (tái dùng `localize.predict`). Lớp này **chỉ hiển thị**: không gửi gì cho xe, không đổi bản đồ,
không đổi bộ lập đường. Đọc không được cấu hình (`loi` khác rỗng) thì trang không vẽ gì.

## Bố cục trang (từ 2026-11-22)

Theo phong cách web hiệu chuẩn (`~/calibration_codes`): **ngăn kéo bên phải** (đổi sang trái được), thẻ dọc trên mép ngăn
kéo, các nhóm dạng thẻ có tiêu đề, cùng bảng màu (`--bg / --card / --acc / --ok / --bad / --warn`).

- **Thanh trên**: nút `<` / `>` chuyển ngăn kéo sang trái / phải (chỉ đổi chỗ, giữ nguyên thẻ đang mở và việc đang làm dở) · tên bản đồ đang dùng · **chế độ xe**
  (IDLE / READY / RUN / PAUSE / DONE / FAULT) chữ to có màu · nút **giao diện Sáng / Tối** · viên
  trạng thái liên kết.
- **Bản đồ chiếm toàn màn hình.** Góc **trên–trái** (dưới thanh trên): `+` · `−` · `H` (vừa cả phòng) ·
  `⌖` ("Căn giữa gốc O": đưa gốc toạ độ (0, 0) về giữa khung, giữ nguyên mức zoom – trước 2.5.2 là "canh giữa vào
  xe") · **Theo xe** (chú thích "Theo dõi xe"; bám xe khi chạy, để quay video). `⌖` **không** đụng cờ "Theo xe":
  đang bám xe thì khung nhìn quay lại xe ở khung live kế. **Kéo hoặc zoom tay thì tự tắt "Theo xe".** (Trước 2026-11-22 chùm nút này ở góc phải dưới và **đè lên thẻ dọc "Điều khiển"**.)
- **Ngăn kéo** – các thẻ: **Bản đồ** (chọn / Mới / Nhân bản / Đổi tên / Xoá) · **Vẽ** (xem mục riêng)
  · **Hiển thị** (Lưới, Tag, Xe, Nón xe, Tag dự đoán, Đường đi, POSE_FIX, Vệt s,
  Xoá vệt, **Lớp bản đồ**) · **Sự kiện** (10 sự kiện gần nhất – bảng nổi đè lên bản đồ đã bỏ) ·
  **Điều khiển** (STOP hai trạng thái, GO, PAUSE, chọn đích, trả lời của ESP – xem mục Pha 2).
- **Đóng ngăn kéo**: bấm bản đồ, bấm lại thẻ đang mở, hoặc `Esc`; phím `D` mở / đóng. Ngăn ở bên trái thì cụm nút khung nhìn
  sang góc trên–phải.
- Trạng thái mở / đóng ngăn kéo, bên trái / phải, thẻ đang mở và nút "Theo xe" nhớ bằng `localStorage`
  (khoá `agvmap.ui.*`, **mọi truy cập bọc `try/catch`** – chế độ riêng tư làm localStorage ném lỗi).
- Mỗi tuỳ chọn trong thẻ **Hiển thị** có một dòng chú thích chữ nhỏ, mờ, nghiêng (`.hint`).
- Thanh trạng thái dưới giữ nguyên (thêm mức zoom). Màn hình hẹp (< 900 px): ngăn kéo phủ lên bản đồ.

### Token hình thức (đồng bộ UI/UX, từ 2026-11-22)

`static/style.css` mở đầu bằng **một lớp token**; phần còn lại của file **chỉ dùng `var(--…)`**:

| Nhóm | Token |
|---|---|
| Khoảng cách | `--sp-1..5` = 4 / 8 / 12 / 16 / 24 px |
| Bo góc | `--r-sm` 4 · `--r-md` 7 · `--r-lg` 10 · `--r-pill` |
| Cỡ chữ (4 cấp) | `--fs-1` 11,5 (phụ) · `--fs-2` 12,5 (nhỏ) · `--fs-3` 14 (thường) · `--fs-4` 19 (tiêu đề) |
| Chiều cao điều khiển | `--h-ctl` **32 px** · `--h-ctl-sm` 24 (lớp `.gon`: thanh công cụ hình, danh sách lớp) · `--h-map-btn` **36 px** |
| Cỡ biểu tượng | `--ic` 20 · `--ic-sm` 16 |
| Viền / vòng focus / bóng | `--bw` · `--ring` · `--sh-1` · `--sh-2` |
| Màu | `--bg --card --fg --mut --acc --ok --bad --warn --on-* --line --soft --soft2` + `--map-* --live-*` |

Mọi nút / ô nhập / select / checkbox dùng **cùng một kiểu** và đủ các trạng thái: `hover` ·
**đang bấm** (`:active`) · **đang bật** (`.active` / `[aria-pressed="true"]`) · `disabled` ·
`focus-visible` (vòng `--ring` màu `--acc`, tương phản ≥ 3:1 với nền ở cả hai giao diện).

Hàng rào `tests/test_theme.py`: đủ token theo đúng thang 4/8/12/16/24 và **đúng 4 cấp cỡ chữ**;
`--h-ctl` = 32 px, `--h-map-btn` = 36 px; **ngoài 3 khối token không còn một mã màu nào** trong CSS;
có đủ 7 quy tắc trạng thái; `--fg --mut --acc --ok --bad --warn` trên `--bg` / `--card` và các màu
`--on-*` trên nền tương ứng đều **≥ 4,5:1** ở **cả** giao diện Sáng và Tối.

### Biểu tượng (từ 2026-11-22)

Toàn bộ biểu tượng là **SVG inline từ một file sprite duy nhất** `static/icons.svg`
(`<symbol id="i-…">` + `<use href="#i-…">`). **Không emoji, không CDN** – trang chạy được khi Pi
không có Internet. `app.py` đọc sprite rồi template nhúng vào `<body>` trong khối ẩn, nên
`currentColor` lấy đúng màu chữ của giao diện và không thêm yêu cầu HTTP nào.

- Một phong cách: **lưới 24×24, nét 1.75, `stroke="currentColor"`, `fill="none"`, đầu nét bo tròn**,
  **chỉ dùng `<path>`**. Nguồn + giấy phép: `static/ICONS_LICENSE.md` (path vẽ tay trong repo, theo
  quy ước hình thức của Lucide; chưa chép path của ai).
- **Biểu tượng vẽ trên canvas dùng CHUNG đường path với sprite**: `icons.js` đọc `d` của từng
  `<path>` trong `<symbol>` rồi dựng `Path2D` – gốc (0,0) `i-target`, cờ đích `i-flag`, khoá ở góc
  hình `i-lock`, đầu mũi tên POSE_FIX `i-arrow-head`. Trình duyệt không có `Path2D` → tự quay về
  nhánh vẽ tay (trang không bao giờ trống).
- Nút **chỉ có biểu tượng** đều có `title` **và** `aria-label` tiếng Việt; nút bật/tắt có
  `aria-pressed`. Thẻ dọc của ngăn kéo và nút "Theo xe" = **biểu tượng + chữ**.
- Hàng rào: `tests/test_icons.py` – không còn ký tự biểu tượng trong HTML/JS/CSS (có danh sách cho
  phép: `° ± · – — × ≤ ≥ →`…), mọi `<use>` trỏ tới `<symbol>` có thật, sprite đúng một phong cách,
  không có đường mạng nào ngoài namespace XML.

### Giao diện Sáng / Tối (từ 2026-11-22)

Nút `☀ / ☾` trên thanh trên đổi **Sáng <-> Tối** (chỉ hai trạng thái; "Theo máy" đã bỏ 2026-12-09),
nhớ trong `localStorage` (`agvmap.ui.theme`, bọc `try/catch`). Chưa chọn gì, hoặc đang lưu `auto` của
bản trước, thì lần mở trang sau lấy đúng theme **máy đang dùng lúc đó**
(`matchMedia("(prefers-color-scheme: dark)")`) rồi **lưu lại** thành `light` / `dark`; từ đó trang
không theo máy nữa.

- **Toàn bộ màu là token CSS** trong `static/style.css` – kể cả **màu vẽ trên canvas**. `map.js` /
  `live.js` **không có một mã màu viết cứng nào**; chúng đọc token bằng `getComputedStyle` qua
  `themeRead()` của `static/theme.js` rồi vẽ lại (hàng rào:
  `tests/test_theme.py::TestKhongVietCungMau` – quét mã + kiểm mỗi token có ở **cả hai** giao diện).
- **Chữ trên nền tự chọn đen / trắng theo độ chói** (WCAG 2.1 relative luminance, `themeTextOn`):
  nhãn ô lưới, ID tag, chữ trên chấm đích, và các màu **người dùng tự chọn** (thẻ Vẽ). Test khẳng
  định **tương phản ≥ 4,5:1** cho mọi token canvas trên 4 nền và cho ~130 màu hex bất kỳ.
- Danh sách thả xuống (`<select>`) đặt rõ màu cho `option` – Chrome trên Windows vẽ danh sách bằng
  màu của chính `<option>`, trước đó là **chữ trắng trên nền trắng**.

### Khung nhìn: chỉ một chỗ tính (`static/viewmath.js`)

Mọi phép đổi mm ↔ pixel, zoom, kéo, H, ⌖ nằm trong `static/viewmath.js` – **thuần, không DOM**, nên
test được bằng V8. Quy tắc: **toán khung nhìn chỉ dùng PIXEL CSS**; `canvas.width/height` (pixel thiết
bị = CSS × `devicePixelRatio`) chỉ được đặt trong `resize()` của `map.js`, không ai khác được đọc
(hàng rào: `tests/test_viewmath.py::TestKhongDungPixelThietBi`).

> **Lỗi đã sửa 2026-11-22** – bản đồ trống, toạ độ chuột `x = −179897 mm`: `map.js` trộn pixel CSS
> (`offsetX`, `ctx` đã `setTransform(dpr…)`) với pixel thiết bị (`canvas.width`), nên **mỗi lần lăn
> chuột `panX` bị dịch thêm `(w/2)·(1 − 1/dpr)/scale`** – zoom vài lần là bản đồ bay khỏi khung. Chỉ
> xảy ra khi `devicePixelRatio ≠ 1` (màn HiDPI hoặc trình duyệt đang zoom ≠ 100 %). Không phải do
> `live.js` ghi đè trạng thái zoom/pan: `live.js` chưa bao giờ ghi `scale` / `panX` / `panY`.

### Chuột / cảm ứng (đổi 2026-11-22)

| Thao tác | Việc |
|---|---|
| **Giữ CHUỘT PHẢI + kéo** | **di chuyển bản đồ** – ở MỌI chế độ, kể cả đang bật công cụ vẽ |
| Giữ chuột giữa + kéo | di chuyển bản đồ (như cũ) |
| Lăn chuột | zoom **quanh con trỏ** |
| Chuột trái trên hình | chọn hình / kéo hình |
| Chuột trái ở chỗ trống | **không làm gì** (trước đây di chuyển bản đồ) |
| 1 ngón ở chỗ trống (cảm ứng) | di chuyển bản đồ |
| 2 ngón (cảm ứng) | zoom quanh điểm giữa 2 ngón |
| **Bấm trái / chạm khi ngăn kéo đang mở** (2.7.0) | **chỉ đóng ngăn**, không chọn hình; đi quá 6 px thì là kéo như trên |

**Không đóng ngăn** khi đang bật chế độ dùng cú bấm trên bản đồ: vẽ vật cản, Chỉnh sửa map, hình xe, MỐC, POSE "Từ map", đặt tag,
mục "Lộ trình dò tag" đang mở. Danh sách nằm ở `banDoBan()` (`map.js`): thêm chế độ mới thì khai ở đó.

**Con trỏ**: mặc định **mũi tên** bình thường · **`move`** khi rê lên một hình vẽ (chỉ khi không bật
công cụ) · **bàn tay nắm** (`grabbing`) khi đang giữ chuột phải / chuột giữa để kéo, thả ra là về
mũi tên · **dấu thập** khi đang bật công cụ vẽ. Menu chuột phải của trình duyệt bị chặn
(`contextmenu` → `preventDefault`) **chỉ trên canvas**; chỗ khác của trang vẫn dùng menu bình thường.
Kéo bằng chuột phải cũng **tự tắt "Theo xe"** như mọi thao tác khung nhìn bằng tay.
Nhả chuột ngoài vùng bản đồ vẫn thôi kéo (`mouseup` trên `window` + `mouseleave`).

Cảm ứng xử lý ngay trong `map.js` (`touchstart/move/end`): ở chế độ chọn bằng cú bấm (MỐC, POSE "Từ map", đặt tag,
lộ trình dò tag, chỉnh sửa map) thì **chạm (≤ 6 px) = chọn, kéo hoặc hai ngón = kéo / phóng bản đồ** (2.7.0). Khi bật công cụ
vẽ, hoặc chạm vào hình lúc không có chế độ nào, để trình duyệt tự sinh sự kiện chuột như cũ (vẽ / chọn hình). Giới hạn zoom `0,01 – 4 px/mm` (`VIEW_SCALE_MIN/MAX`); tâm khung nhìn không ra ngoài biên
bản đồ quá `VIEW_PAN_SLACK_MM` = 1,5 m nên không bao giờ "mất" bản đồ.

### Trạng thái liên kết lấy từ TUỔI KHUNG LIVE

Băng đỏ **"MẤT LIÊN KẾT"** và viên trạng thái trên thanh trên tính **chỉ theo `frame_age_s` của luồng
khung live** (`> 1 s` = mất; chưa có khung nào = vàng "chưa có khung"), **không lấy từ `status.json`**
nữa – trước 2026-11-22 trang hiện "Mất kết nối ESP!" cả khi khung giả lập vẫn tới. Ở chế độ `--sim`
mọi nhãn ghi rõ **`SIM`**, và trang **không bị làm mờ** khi phiên = NGHI (xem giả lập không cần
`Agvrun start`). `status.json` / `phien.json` chỉ còn dùng cho băng "AGV chưa khởi động (phiên NGHI)"
và số client.

`sim_source.py` phát `$STA` 5 Hz kể cả lúc đứng yên (`_giu`), khoảng im lặng lớn nhất 0,5 s – nếu
không, chính sim sẽ làm trang báo "MẤT KHUNG" oan (test `test_khong_im_lang_qua_1_giay`).

## Lớp bản đồ (thêm 2026-11-22)

Mỗi bản đồ có nhiều lớp. Bốn lớp (thứ tự mặc định TRÊN → DƯỚI):

| id | Tên | Là gì | Mặc định |
|---|---|---|---|
| `hinh_ve` | **Hình vẽ** | các hình người dùng vẽ (`shapes`) | trên cùng |
| `bien_gioi_han` | **Biên giới hạn** (1.8.1) | ô ngoài biên lập đường, ô cấm quay < 350 mm, biên y tạm | **tắt** |
| `dien_tich_chay` | **Diện tích chạy** | vùng xe được phép chạy **+ lưới ô 250 mm** | x −1510…1355, y −1000…1200 mm (**đúng giới hạn firmware**) |
| `dien_tich_that` | **Diện tích thật** | **tường phòng thực tế** | x −1522…1355, y −1577…1208 mm |

- `layers[0]` nằm **TRÊN CÙNG** nên được **vẽ SAU CÙNG** (đè các lớp dưới). Lớp **xe / tag / nón xe /
  đường đi KHÔNG** nằm trong danh sách này – chúng **luôn vẽ trên tất cả**.
- Thẻ **Hiển thị** → nhóm **"Lớp bản đồ"** (ngay dưới "Lớp vẽ"): danh sách **kéo-thả** để đổi thứ tự,
  mỗi lớp có **ô bật/tắt** và (lớp diện tích) nút `⚙` mở **màu nền · màu khung · kiểu nét
  (liền / đứt / chấm) · độ dày · α**. Màu để trống = **theo token theme**.
- **Lưới ô đồng bộ** với lớp "Diện tích chạy": mọi ô cùng màu nền, nét lưới theo màu khung / kiểu nét của lớp. Màu ô
  `blocked` / `no_turn` và nét biên y **tạm** (không phải tường, `MAP_Y_BOUND_IS_WALL = false`) thuộc lớp **"Biên giới
  hạn"**, mặc định **tắt** (1.8.1). Chỉ đổi hiển thị: giới hạn của firmware và bộ lập đường giữ nguyên.
- **Lớp "Diện tích chạy" CHỈ để HIỂN THỊ**: pi_map **không gửi gì cho ESP** và **không đổi giới hạn
  firmware**. Sửa lệch khỏi giới hạn firmware → hiện **cảnh báo mờ "khác giới hạn firmware"** kèm
  từng cạnh chênh bao nhiêu mm (`/api/firmware` đọc `maps/default.json`, tức `config.h`).
- Bản đồ mặc định là **CHỈ ĐỌC**: đổi lớp trên đó được **trình duyệt nhớ** (1.8.1), không ghi vào file.

### Định dạng file bản đồ – phiên bản 2

Thêm `map_format: 2` và `layers`. **File cũ vẫn mở được**: `map_store.load_map()` gọi
`map_layers.ensure_layers()` dựng `layers` **trong RAM** và **KHÔNG ghi đĩa** – file chỉ đổi khi
người dùng bấm lưu. **Mọi khoá cũ** (`bounds`, `room`, `grid`, `tags`, `obstacles`,
`camera_extrinsic`, `origin`, `shapes`, `version`) **giữ nguyên vị trí và giá trị**, nên
**Agvmapgen** (`gen_default.py`) và mọi công cụ đọc file bản đồ không bị ảnh hưởng. Hàng rào:
`tests/test_map_layers.py` (so từng khoá cũ + grep cả repo xác nhận **không công cụ nào ngoài
pi_map đọc file bản đồ**).

| Đường | Việc |
|---|---|
| `GET /api/firmware` | giới hạn firmware (bounds / room / grid của `maps/default.json`) – CHỈ ĐỌC |

## Thẻ Vẽ (làm lại 2026-11-22)

**Chuột mặc định** (không công cụ nào bật): bấm vào hình = **chọn**, kéo hình = **di chuyển hình**,
kéo chỗ trống = **không làm gì**. `Ctrl+Z` hoàn tác, `Delete` xoá hình đang chọn.
Nút "Chọn" và "Hoàn" đã bỏ (chuột mặc định thay cho "Chọn", `Ctrl+Z` thay cho "Hoàn").
**Di chuyển bản đồ = giữ chuột PHẢI** (xem bảng ở mục "Chuột / cảm ứng").

Ba công cụ: **╱ Đoạn thẳng** · **□ Hình vuông** · **⬠ Đa giác**. **Bấm lần 1 = bật, bấm lần 2 hoặc
`Esc` = tắt** và chuột trở về mặc định (trước 2026-11-22 bật công cụ xong **bị kẹt**, không có đường
trả chuột về). Trong lúc dùng công cụ vẫn **di chuyển bản đồ bằng chuột phải / chuột giữa**;
`Shift` chỉ còn nghĩa "vuông đúng" của công cụ Hình vuông.
Từ 1.6.1, **sang thẻ khác hoặc đóng ngăn kéo cũng tắt công cụ**; hình đang vẽ dở bị bỏ, không lưu. Màn hẹp
(≤ 900 px): đóng khung để vẽ sẽ tắt công cụ, chỉ vẽ được trên phần bản đồ khung không che.

- **Hình vuông**: kéo ra hình chữ nhật; **giữ `Shift` = vuông đúng** (`geomSquare`).
- **Đa giác tự khép** (`geomPolyAdd` trong `static/geom.js`, thuần, test riêng): đang vẽ mà **đoạn mới
  cắt một đoạn cũ của chính hình đó** → **khép ngay tại giao điểm**, bỏ phần đuôi thừa (các điểm
  trước giao điểm) → đa giác **kín, có tô nền**. Nhiều giao điểm thì lấy cái **gần điểm cuối nhất**.
  Bấm gần điểm đầu (**≤ 10 px màn hình**, có vòng gợi ý) cũng khép. `Enter` hoặc nhấp đúp = kết thúc
  thành **đường gấp khúc hở** (không tô nền). Đoạn kề luôn chung đầu mút nên không bị tính là tự cắt.
- **Hình đang chọn – "quầng chọn"** (đổi 2026-11-22, bỏ cách tô vàng cũ): hình gốc **giữ nguyên**
  màu nền, màu khung và kiểu nét; vẽ thêm một lớp **quầng nằm DƯỚI hình gốc** – cùng hình dạng,
  cùng màu nền / khung / kiểu nét, **mờ 50 %**, **lớn hơn 10 %**:
  · hình vuông / đa giác kín: **phóng 110 % quanh trọng tâm** (trọng tâm = trung bình các đỉnh);
  · đoạn thẳng / gấp khúc hở: **cùng đường, độ dày = 110 %** độ dày gốc;
  · để luôn thấy được khi thu nhỏ, quầng phải lệch ra ngoài hình gốc **ít nhất 6 px màn hình** –
  lấy giá trị **lớn hơn** giữa 10 % và 6 px (`geomHaloFactor` / `geomHaloWidth`, đo theo chỗ **mỏng
  nhất** là khoảng cách trọng tâm → viền, nên mọi cạnh đều lệch đủ 6 px).
  Hình **đã khoá**: quầng như trên **+ biểu tượng 🔒** nhỏ ở góc.
  Quầng **chỉ là hiển thị**: không lưu vào file bản đồ và **không ảnh hưởng hit-test** (bấm vào
  quầng không tính là bấm vào hình – hit-test luôn dùng hình gốc).
- **Hình đang chọn** có thanh công cụ nhỏ ngay cạnh hình: **🔒 Khoá** · **🗑 Xoá** · **màu nền** ·
  **màu viền** (`<input type="color">` → bảng chọn màu của hệ điều hành) · **α** độ trong suốt của
  màu nền (%) · **độ dày** nét (mm thật). Mỗi hình lưu màu / độ trong suốt / độ dày / cờ khoá riêng.
  **Hình đã khoá không kéo, không xoá được** cho tới khi mở khoá (2 hàng rào: lúc bấm và lúc kéo).
- Hình của bản đồ **cũ** (chỉ có `type` / `points` / `width_mm`) vẫn mở được: `shapeNorm()` thêm
  trường mới **trong RAM**, màu để trống nghĩa là **theo token theme**; chỉ ghi đĩa khi người dùng sửa.

## Thẻ Tag (1.8.0)

**"Thông tin tag" (2.0.0):** khối ngay dưới "Bảng tag" – ID, x, y, z (cao), góc, kích thước, ghi chú
(= chú thích cuối dòng yaml, `tag_table.table()` trả thêm `ghi_chu`); chưa chọn gì thì ghi "Chọn một tag".
**Nhấp đúp một tag trên bản đồ** mở thẻ Tag, cuộn tới + tô sáng dòng đó trong "Bảng tag" và hiện chi tiết
ở đây (chỉ xem, không gửi gì, không mở khoá sửa). **Nhiều tag trùng x, y chỉ khác z** (|Δx|, |Δy| ≤ 1 mm)
không vẽ số chồng nhau: bản đồ hiện MỘT nhãn **"N Tag"**, nhấp đúp nhãn đó thì "Thông tin tag" liệt kê đủ
N tag. Gom chùm: `tagChum()` / `tagChumTai()` trong `static/map.js`; hiển thị: `static/tags.js`.

**1.8.2:** khoá mặc định, sửa thành bản nháp rồi "Cập nhật tag" (`POST /api/tags/batch`, `/api/tags/batch/undo`): ghi một
lần, chờ agv-loc và Agvtag ghi cờ `~/agv_link/tags_ack_*.json` (15 s), không có thì trả bảng cũ. Chi tiết:
[`docs/releases/v1.8.2.md`](../docs/releases/v1.8.2.md). Hai API ghi ngay của 1.8.0 vẫn còn.

Sửa khối `tags:` của `pi_nav/config/apriltag.yaml` (`GET/POST /api/tags`, `POST /api/tags/undo`; chỉ `127.0.0.1` /
Tailscale). Kiểm tra + ghi file ở `pi_nav/tag_table.py`; giao diện `static/tags.js`. Chi tiết:
[`docs/releases/v1.8.0.md`](../docs/releases/v1.8.0.md).

## Cấu hình camera v4l2 (thêm 2026-11-22; **thẻ V4L2 đã BỎ ở 2.5.3**)

**Từ 2.5.3 trang 8082 KHÔNG còn thẻ "Camera V4L2"** – chỉnh camera chỉ ở AGV Live (8083) → **Cấu hình**.
Phần dưới đây mô tả **backend vẫn còn nguyên** (route + file cấu hình), chỉ không còn giao diện trên AGV Map.
Route **không được bỏ**: Agvtag gọi `GET /api/v4l2/lock` qua `v4l2mon.lock_from_map()` để biết bảng camera có
đang bị khoá vì xe chạy không.

Lưu / tải cấu hình control camera. **TÁI DÙNG nguyên module của Agvtag**
(`pi_nav/tagview/v4l2mon.py`), gọi trực tiếp qua `v4l2_cfg.py` – pi_map **không có bản sao** nào của
danh sách cho phép, hàng rào chặn, thứ tự ghi hay định dạng file (hàng rào:
`test_v4l2_api.py::test_pi_map_khong_co_ban_sao_danh_sach_control`).

- **Cùng thư mục** `data/v4l2/` và **cùng định dạng file** với Agvtag (`v4l2_<ddmmyy>_<HHMMSS>.json`,
  không bao giờ ghi đè). `data/v4l2/` nằm trong `.gitignore` – không commit file cấu hình.
- pi_map không có khung ảnh chẩn đoán, nên file lưu từ đây ghi rõ
  `"stats": {"nguon": "pi_map, khong co thong ke anh"}` và `"reason": "nguoi dung luu (pi_map)"`.
- **GHI control chỉ khi người dùng bấm "Tải cấu hình đang chọn"** và **bấm hai lần**: lần 1 nút đổi
  thành "Tải cấu hình đang chọn?" (màu cảnh báo, 4 s, không dùng `confirm()` của trình duyệt), lần 2 mới ghi; API đòi `confirm = true`, thiếu thì trả **409**.
  Chỉ control trong `v4l2mon.ALLOW_CTRLS`, chặn thêm bằng `v4l2mon.DENY_RE`; thứ tự `auto_exposure`
  trước `exposure_time_absolute`, `white_balance_automatic` trước `white_balance_temperature`;
  ghi xong **đọc lại so khớp** (bảng khớp / LỆCH).
  **TUYỆT ĐỐI không ghi** độ phân giải, định dạng, fps, focus, zoom.
- pi_map **không chạy vòng theo dõi** v4l2 (việc đó của Agvtag) – chỉ đọc khi có yêu cầu qua API.
- `Agvmap sim` dùng `v4l2mon.SimCamera` + thư mục `/tmp/agvmap_v4l2_sim` → **không chạm camera thật**.
  `--no-v4l2` tắt hẳn phần này. Test chỉ dùng camera giả lập.

| Đường | Việc |
|---|---|
| `GET /api/v4l2/list` | thiết bị + thư mục + danh sách file (mới nhất trước, kèm `nguon`) |
| `GET /api/v4l2/file/<tên>` | nội dung 1 file cấu hình |
| `POST /api/v4l2/save` | nút "Lưu cấu hình hiện tại" (ĐỌC control rồi lưu, không ghi camera) |
| `GET /api/v4l2/plan?file=` | xem TRƯỚC sẽ ghi control nào (không ghi gì) |
| `POST /api/v4l2/apply` | nút "Tải cấu hình đang chọn" – ghi nhiều control, đòi `confirm`; 409 khi xe đang chạy |
| `GET /api/v4l2/controls` | giá trị control hiện tại cho bảng điều khiển (1.8.3) |
| `POST /api/v4l2/set` | ghi MỘT control rồi đọc lại (1.8.3); JSON, 127.0.0.1 / Tailscale, 409 khi xe đang chạy |
| `GET /api/v4l2/lock` | đang khoá bảng camera không (Agvtag hỏi) |

1.8.4: trường `nap` của `GET /api/v4l2/controls` cho dòng "Đã nạp lúc khởi động: <file>, <giờ>" (Agvtag nạp,
pi_map chỉ đọc `~/agv_link/v4l2_nap.json`).

`pi_nav/tagview/static/v4l2panel.js` (bảng điều khiển 1.8.3) vẫn được phục vụ qua `/static_chung/` cho web hiệu
chuẩn cổng 5000; **AGV Map không nạp file này nữa** (2.5.3).

## Bản đồ

- **Mặc định** (`maps/default.json`): sinh từ `config.h` + `apriltag.yaml`, CHỈ ĐỌC.
  Chạy `python3 gen_default.py` để cập nhật khi sửa nguồn.
- **Người dùng** (`~/agv_maps/*.json`): tạo / đổi tên / nhân bản / xoá trên giao diện web.
  Có phiên bản + thời gian sửa. Không vào repo.

## Thiết kế phòng và "bản đồ đang dùng" (2.0.0)

Thẻ Bản đồ → "Thiết kế": "Chỉnh sửa map" (nháp) và "Cập nhật map" (ghi bản đồ, ghi `room_*`, đặt làm bản
đang dùng; khoá khi xe / lộ trình đang chạy). Khung chạy khác khung firmware: chỉ mô phỏng.
`GET /api/map-dang-dung` · `POST /api/map/<tên>/dung` (`{}` hoặc `{"tuong": [[x,y]…], "khung": [[x,y]…]}`).
Chi tiết: `docs/releases/v2.0.0.md`.

**Diện tích chạy = ĐA GIÁC VUÔNG** (`khung_chay`, danh sách đỉnh `[[x, y], …]` mm; dạng chữ nhật
`{x_min_mm…}` của bản 2.0.0 vẫn đọc được và tự thành 4 đỉnh). Luật, kiểm ở cả hai phía
(`pi_nav/tuong_phong.check_khung` và `static/map.js`):

- chỉ cạnh **ngang / dọc**, hai cạnh kề khác phương (ghép được nhiều hình chữ nhật: chữ L, chữ U…);
- mỗi mép nằm **đúng bước 250 mm** so với MỘT trong hai mép mặc định cùng trục (x: −1510 hoặc 1355;
  y: −1000 hoặc 1200) nên chỉ số ô (i, j) giữ nguyên nghĩa trên sàn;
- **mép nhỏ nhất** (x_min, y_min của khung bao) phải đúng bội 250 của mép nhỏ nhất khung firmware
  (−1510 / −1000): firmware đánh số ô từ chính mép đó, chỉ có vậy thì tâm ô hai bên mới trùng khít;
- **không tự cắt / tự chạm**, khung bao ≤ `MAX_GRID` × `MAX_GRID` ô (đọc từ `config.h`, nay 48), còn ít nhất một ô lập đường và các ô đó **liền khối**;
- phải **nằm trong tường**.

Dạng lưu là dạng **chuẩn**: ngược chiều kim đồng hồ, đỉnh đầu thấp nhất rồi trái nhất – vẽ cùng một phòng
từ đỉnh khác hay theo chiều kim đồng hồ đều ra một kết quả.

### Công cụ sửa (cùng thao tác với tường / vật cản)

| Thao tác | Tường | Diện tích chạy |
|---|---|---|
| Kéo đỉnh | đỉnh đi tự do, **có bám điểm** | đỉnh + hai đỉnh kề, mép bám bước 250 |
| Kéo cạnh | cạnh đi vuông góc, **có bám điểm** | cạnh đi vuông góc, bám bước 250 |
| Nhấp đúp lên cạnh | thêm đỉnh | **khoét một ô 250 × 250 mm** vào trong (rồi kéo cạnh để nới) |
| Chuột phải vào đỉnh | xoá đỉnh (tối thiểu 3) | **bỏ bậc** chứa đỉnh đó (4 đỉnh, tối thiểu còn 4) |

Con trỏ ở TRONG diện tích chạy thì tay nắm của diện tích chạy được ưu tiên, ở ngoài thì lấy tường.

**Bám điểm (snap)** khi kéo đỉnh / cạnh TƯỜNG: giao điểm lưới ô 250 mm, đỉnh / cạnh tường khác, đỉnh /
cạnh vật cản, tâm tag, tâm ô mốc lộ trình, rồi tới đường lưới. Ngưỡng **12 px màn hình** (không theo mm nên
mức zoom nào cũng bám như nhau); đang bám thì vẽ vòng tròn + chữ "bám …" tại điểm đó. Đỉnh diện tích chạy
luôn bám lưới ô (bước 250) nên chỉ báo ghi "bám lưới ô 250 mm".

Không lưu được thì danh sách chữ đỏ ngay cạnh nút nói rõ **TẤT CẢ** lý do (cạnh chéo / dài 0 · mép lệch
lưới 250 · hai cạnh kề cùng phương · số đỉnh lẻ · tự cắt · vượt `MAX_GRID` ô · hết ô lập đường · ô lập đường
rời nhau · không lọt trong tường) và "Cập nhật map" bị khoá. **Khác bản 2.0.0:** kéo tường vào trong KHÔNG
còn tự co diện tích chạy – phải tự kéo diện tích chạy cho lọt.

### Thẻ Bản đồ dễ dùng hơn (sửa 10/12/2026)

Sửa theo lỗi người dùng báo 10/12: kéo tường + diện tích chạy thành 12 góc thì "Cập nhật map" mờ hẳn với
dòng "chỉ được có cạnh ngang / dọc…", và đổi bản đồ / thoát chỉnh sửa / tải lại trang là mất sạch phần đã vẽ.

| Việc | Trước | Nay |
|---|---|---|
| Kéo đỉnh / cạnh diện tích chạy | sửa thẳng vào nháp, không kiểm hình học – kéo đỉnh bậc trùng đỉnh kề là sinh **cạnh dài 0**, `tkVuong` sai vĩnh viễn, không phép kéo nào chữa được | mỗi lần rê chuột tính lại từ **ảnh chụp lúc bấm**, bám lưới 250, **gộp đỉnh thừa** (kéo trùng đỉnh kề = bỏ bậc), chỉ nhận khi còn là đa giác vuông không tự cắt; không nhận thì giữ chỗ cũ và nói lý do |
| Bản nháp | mất khi đổi thẻ / đổi bản đồ / tải lại trang | **tự lưu trong trình duyệt** theo tên tệp bản đồ (`localStorage`, khoá `agvmap.nhap.<tệp>`), có dòng nhắc + nút **"Khôi phục bản nháp"** / **"Bỏ bản nháp"**; đổi bản đồ thì hỏi lại, tải lại trang thì trình duyệt hỏi lại |
| Lý do chặn lưu | một dòng, lý do đầu tiên | danh sách đủ mọi vi phạm, có số cạnh / số ô; **cạnh và đỉnh lỗi tô đỏ** trên bản đồ |
| Sửa nhanh | không có | nút **"Tự sửa"**: bám toàn bộ về lưới 250; vẫn sai thì lấy hình chữ nhật hợp lệ lớn nhất trong khung bao |
| Toạ độ | chỉ chỉ báo "bám …" | dòng **x / y mm** ngay trong lúc kéo; nhả chuột thì hiện đỉnh đang chọn kèm **hai ô nhập toạ độ** + nút "Đặt" |
| Hoàn tác | không có | **Ctrl+Z** hoàn tác, **Ctrl+Y** làm lại (60 bước; mỗi phép kéo / khoét / bỏ bậc / Đặt / Tự sửa là một bước). Khi KHÔNG chỉnh sửa map thì Ctrl+Z vẫn là hoàn tác hình vẽ vật cản |
| Khung khác firmware | dòng đỏ "chỉ mô phỏng" | dòng **màu cảnh báo** "LƯU ĐƯỢC – nhưng … chỉ mô phỏng, xe không chạy thật"; danh sách bản đồ ghi "– chỉ mô phỏng"; sau khi lưu nhắc cách chuyển sang chạy thật. **MÃ KHUNG là nguồn sự thật:** mã khung của bản đồ đang dùng trùng `$EVT,ROOM` của xe thì cả ba chỗ (thẻ Thiết kế, danh sách bản đồ, thẻ Điều khiển) đều nói "chạy thật được" |
| Sau khi lưu / đổi bản đồ | vá `mapData` tại chỗ | **đọc lại từ máy chủ** (giữ nguyên khung nhìn); mọi lần đọc dùng `cache: "no-store"` và `/api/*` trả `Cache-Control: no-store` |
| Nhân bản | hỏi tên, trùng tên là **ghi đè** bản cũ | máy chủ tự đặt "… (bản sao 1)", "(bản sao 2)"… và luôn chọn tên tệp chưa dùng; bản sao được mở ngay |

**Giới hạn KHÔNG nới** (của firmware, không phải của trang): khung bao ≤ **`MAX_GRID` × `MAX_GRID` ô** (firmware
1.7.0: 48 = 12 m mỗi chiều; trang đọc số này từ `config.h`), mép đúng bước **250 mm**, mép nhỏ nhất đúng bội 250
của (−1510; −1000). Khung khác mặc định chỉ chạy thật khi xe đã nạp đúng phòng đó.

### Bảng nhập số (`static/bang_dinh.js`)

Hiện dưới "Thiết kế" khi đang "Chỉnh sửa map". Đỉnh đánh số La Mã theo thứ tự; cạnh "I–II" … "N–I". Bấm hàng thì tô
sáng trên bản đồ, bấm đỉnh / cạnh trên bản đồ thì cuộn tới hàng.

- **Tường:** x, y (mm nguyên); độ dài cạnh (dời đỉnh cuối dọc hướng cạnh); góc trong (xoay cạnh đi ra, giữ độ dài).
- **Diện tích chạy:** x, y làm tròn về lưới 250 tính từ (−1510; −1000), riêng 1355 và 1200 (mép firmware) giữ nguyên;
  "Dời ± mm" dời cả cạnh, bội 250; góc chỉ xem.
- Giá trị gây lỗi mới bị từ chối (dòng đỏ tại hàng), không áp dụng. Kéo tường bằng chuột theo bước 50 mm.

### Xuất cấu hình phòng (bản 1.6.0, chỉ ghi file mã nguồn)

Nút **"Xuất cấu hình phòng"** (`POST /api/phong/xuat`, cùng hàng rào IP như `/api/ctl/*`) sinh
`ESP32_AGV/include/config_room.h` từ diện tích chạy của **bản đồ đang dùng**:

- khung bao + **danh sách hình chữ nhật KHÔNG chạy** = phần bù của đa giác trong khung bao
  (`tuong_phong.hinh_cam`, chia theo cột x rồi gộp) – đúng danh sách `MAP_OBST_MM[]` firmware nhận;
- **vật cản vẽ tay KHÔNG xuất**: chỉ Pi né (`lap_duong`), firmware không biết. Thêm / sửa / xoá vật cản không đổi mã
  khung, không khoá chạy thật;
- **tên phòng** (a-z 0-9 _ - , ≤ 24 ký tự; tiếng Việt có dấu được bỏ dấu tự động);
- **mã khung** = 8 hex đầu của sha256 trên khung bao + danh sách hình + bước ô. **Tên phòng không nằm trong mã**,
  nên đổi tên không làm lệch mã.

Nút này **chỉ ghi một file mã nguồn trên Pi**: không build, không nạp, không gửi gì tới ESP. Xe chỉ đổi khi
người dùng tự build và `Agvflash` trong terminal. Xoá file đó → firmware trở về phòng mặc định (y hệt 1.5.2).
Tab còn nháp chưa lưu hoặc có lỗi đỏ thì nút bị khoá ("Lưu map trước khi xuất"); hộp thoại sau khi xuất ghi tên bản
đã lưu, số ô và mã.

Lỗi khi xuất: `config_room.h` cũ giữ nguyên, file `.tmp` bị xoá, trang hiện đúng nội dung lỗi máy chủ trả về. Mọi
chuỗi vào header (kể cả tên tệp bản đồ có dấu) được bỏ dấu, ký tự ngoài ASCII còn lại thành `_`.

#### Sau khi xuất: nạp vào xe (`huong_dan_nap.py`)

**Web không tự build, không tự nạp.** Hộp thoại sau khi xuất và khối "Hướng dẫn nạp firmware" dưới nút hiện các lệnh
đã điền sẵn tên bản `fm<FW_VERSION>-<tên phòng>_<ma4>` (dấu `-` trong tên phòng đổi thành `_`; `ma4` = 4 hex đầu của mã khung; kho đã có tên đó với mã khác
thì dùng đủ 8 hex), mã khung, khung x/y, số hình cấm; mỗi lệnh một khối có nút "Chép".
Điều kiện: kê bánh, không cắm USB, xe IDLE.

1. **Build:** `pio run -e new_release` (trong `ESP32_AGV/`).
2. **Đưa vào kho:** `tools/fwstore.py them …` (kèm `--phong`, `--khung`, `--ma-khung`), rồi kiểm bằng `Agvflash --firmware`: danh sách phải có đúng tên + mã.
3. **Nạp:** dừng `agv-loc agv-map agv-tag` → `Agvflash -n <bản>` → `Agvflash <bản>` → bật lại ba dịch vụ. Chạy
   từng lệnh một. Cả 3 bậc báo "DANG CHAY APP" và hiện "NHAN va NHA nut EN": giữ nút BOOT → tắt/bật pin 3S → nhả
   BOOT → Enter. Nạp xong mà agv-link không lên: tắt/bật pin 3S rồi `Agvlink status`.
4. **Kiểm:** `Agvterm` → `planbench` (DAT ≤ 10 000 µs); F5 → xe báo đúng mã khung.
5. **Đường lùi:** `Agvflash fm1.5.2` và chọn lại bản đồ mặc định.

Kho đã có bản trùng mã khung thì bỏ bước 1–2, ghi "Đã có bản … trong kho" (kèm cảnh báo nếu bản đó build từ
firmware cũ hơn). Bấm dòng "Mã …" khi xe không báo đúng mã đó để hiện lại hướng dẫn (`GET /api/phong/huong-dan`,
chỉ đọc); nếu `config_room.h` đang là của bản đồ khác thì chỉ nhắc xuất lại, không đưa lệnh build.

Dòng dưới nút ghi mã khung của bản đồ, số hình không chạy, và phòng xe đang nạp (từ `$EVT,ROOM`). Mã trong xe
khác bản đồ → chỉ **cảnh báo + khoá nút chạy**, pi_map không gửi gì xuống ESP.

### Tự mở bản đồ theo phòng firmware

Sau khi tải, trang gọi `POST /api/phong/tu-mo` (cùng hàng rào IP như `/api/ctl/*`; `static/phong.js`). Máy chủ đổi
bản đồ đang dùng – bằng đúng luồng "Cập nhật map", tức có ghi `map.room_*` của `apriltag.yaml` – **chỉ khi đủ**:
`$EVT,ROOM` còn hạn (≤ `ROOM_TOI_S` 15 s; trang hỏi lại tối đa ~16 s), bản đang dùng có mã khác mã trong xe, **đúng
một** bản đã lưu trùng mã (`default` cũng tính), xe không RUN / không chạy lộ trình, tab gọi không có nháp chưa lưu.
Đổi thì ghi một dòng Sự kiện "Đã tự mở bản đồ …". ≥ 2 bản trùng: hộp chọn (tên, số tag ghi trong tệp bản đồ, ngày
sửa) + Huỷ. 0 bản trùng: dòng nhắc "Chưa có map nào trùng mã …". `GET /api/phong/ban-do` (chỉ đọc) trả cùng dữ liệu.
Mã tính bằng `xuat_phong.ma_khung`, đệm theo mtime của tệp. Test: `tests/test_phong_tu_mo.py`, `tests/test_phong_js.py`.

### Chống mất bản nháp

Ba loại thay đổi chưa lưu được tự cất vào `localStorage` sau mỗi thay đổi (bọc try/catch): tường / vùng chạy
(`agvmap.nhap.<tệp>`), bảng tag (`agvmap.nhap_tag`), vật cản chưa lên được Pi (`agvmap.nhap_vc.<tệp>`; lưu được thì
bỏ). Còn thay đổi chưa lưu thì đóng / tải lại trang bị hỏi (`beforeunload`). Mở lại trang hỏi lần lượt "Có bản nháp …
lúc … chưa lưu" [Khôi phục] [Bỏ] – **trước** bước tự mở bản đồ; còn nháp nào thì không tự đổi.

### Người xác nhận phòng trước lệnh chạy

Máy chủ giữ một **mã phiên** cho (mã ROOM trong xe, bản đồ đang dùng) – `xac_nhan.py`. Đổi bản đồ (tự hay tay, kể
cả "Cập nhật map" lại cùng bản), đổi mã ROOM hoặc khởi động lại pi_map sinh phiên mới. Lệnh chạy đầu tiên của phiên
(`GOTO` / Đi ngay, "Chạy mốc hiện tại" = `GO`, lộ trình / LOOP TOUR, nút "Xoay") bị từ chối
`CHUA_XN`; trang hỏi "Map: <tên> · <n> tag / Xe: phòng <tên> / Xe đang ở đúng phòng này?" [Đúng, chạy] [Huỷ] – chỉ
nói về bản đồ đang dùng, số tag lấy từ tệp bản đồ (thêm dòng vàng khi ID trong `apriltag.yaml` khác). Trang đang xem
bản đồ khác thì hiện thanh "Đang xem A, xe đang dùng B" + "Về map đang dùng" và khoá lệnh chạy ở trang đó. Xác nhận
(`POST /api/ctl/xac_nhan`, cùng hàng rào IP) thì gửi đúng lệnh vừa bấm; Huỷ thì không gửi gì. Một lần cho mọi trình
duyệt. **PAUSE / STOP / Huỷ lộ trình không bao giờ bị chặn** và đóng luôn câu hỏi đang treo. Xe chưa báo ROOM
(firmware cũ) vẫn phải xác nhận. Đây là người kiểm: pi_map không tự đối chiếu tag. Lệnh gõ terminal không qua bước
này. Test: `tests/test_phong_xac_nhan.py`, `tests/test_phong_js.py`.

Hàng **PAUSE / STOP** cố định dưới bản đồ, ngoài ngăn kéo, hiện ở **mọi độ rộng** (từ 2.6.1; trước đó chỉ ≤ 900 px).
Đây là cặp duy nhất của trang: thẻ Điều khiển và khối "Đang SCAN" không còn nút PAUSE riêng. STOP ở đây luôn gửi `STOP` (không mở
khoá web như nút "Mở khoá").

## SCAN / TAGOK – khảo sát lại vị trí tag (2.4.2)

Dùng khi tag vừa dời / hạ thấp hoặc camera vừa đổi tư thế. Xe chạy **firmware quét riêng** (`new_scan`, xem `ESP32_AGV/README.md`).
Web không build, không nạp, không tự restart dịch vụ: chỉ ghi `ESP32_AGV/include/config_scan.h` và hiện lệnh để bạn chạy.

**Chế độ dò KHÔNG dùng bảng tag.** Lúc khảo sát thì chính bảng tag là thứ đang nghi ngờ, nên lộ trình dò được chấm bằng
**độ phủ tường** (`pi_nav/phu_tuong.py`): chu vi tường chia thành đoạn 250 mm, một đoạn coi là quét được từ (điểm, hướng) khi tâm
đoạn nằm trong quạt FOV ngang của camera, cách 0,5–2,5 m (`khao_sat.DIST_MIN_M/MAX_M`), góc tới ≤ 65°, và không bị cạnh tường khác
hay hình cấm che. Mỗi đoạn cần ≥ 2 điểm dừng khác nhau.

**CHẾ ĐỘ QUÉT (2.4.2).** Bấm SCAN là vào chế độ quét: **chỉ** mục "Lộ trình dò tag" hoạt động; mọi mục khác của thẻ
Điều khiển (POSE, Chờ ở mốc, PAUSE, MỐC, LOOP TOUR, Quét tag khi dừng, Lộ trình…) và các thẻ
Bản đồ / Vật cản / Tag / Hiển thị / Mô phỏng bị **làm mờ + khoá** (`inert`), kèm băng "Đang ở chế độ quét – bấm
TAGOK hoặc Thoát quét". **Ngoại lệ an toàn: nút STOP luôn bấm được**; thẻ Sự kiện (chỉ xem) vẫn mở. Khoá nằm ở **một
chỗ duy nhất** (`quet.js: qKhoaUi`, dùng lại đúng cơ chế của RUN / STOP), không rải `disabled` từng nút; ngoài chế độ
quét thì chính mục "Lộ trình dò tag" là mục bị mờ.
Trạng thái giữ ở **máy chủ** (`quet_tag.che_do_quet`, tệp `~/agv_maps/quet_che_do`), nên tải lại trang / mở nhiều tab
vẫn đúng và `before_request` trả **409 `CHE_DO_QUET`** kèm lý do bằng chữ cho mọi đường ghi khác (chỉ `/api/quet/*`,
`/api/ctl/stop`, nhịp sống và các đường xem đi qua). Ra khỏi chế độ: **TAGOK**, hoặc nút **"Thoát quét"** (hỏi lại bằng
hộp chung; chỉ hiện khi chưa nạp firmware quét, và đang SCAN thì máy chủ từ chối – phải TAGOK trước).
API: `POST /api/quet/che_do {bat: true|false}` → trạng thái mới; `GET /api/quet` có trường `che_do_quet`.

1. Thẻ Điều khiển → **SCAN** (cùng hàng RUN / STOP) **vào chế độ quét và mở mục gập / mở "Lộ trình dò tag"** (ngay dưới mục "Lộ trình"; từ 2.4.0
   KHÔNG còn hộp nổi). Mục này có: bản đồ / phòng / mã khung, danh sách điểm dừng, độ phủ tường, tick xác nhận, tên phòng và nút
   "Xác nhận & tạo lệnh nạp". Bản đồ chưa lưu hoặc đang có thay đổi chưa lưu bị từ chối.
2. **Hình vẽ nằm trên BẢN ĐỒ CHÍNH** (lớp riêng `drawQuetLo`, chỉ bật khi mục đang mở): tường tô theo độ phủ – **xanh** ≥ 2 điểm,
   **vàng** 1 điểm, **đỏ** chưa điểm nào; điểm dừng đánh số + đường đi (khép về điểm đầu) + mũi tên hướng; rê chuột / bấm một điểm
   hoặc một chip hướng thì vẽ **quạt tầm nhìn camera**. Bật "Chọn ô trên bản đồ" rồi bấm một ô: dời điểm đang chọn (hoặc thêm điểm).
3. **Đề xuất mặc định = mẫu 4 góc hình vuông** (2.4.1, `lo_trinh_quet.sinh`): điểm 0 = **ô xe** (ô chứa pose hiện tại; chưa có
   pose thì ô chứa gốc bản đồ), rồi 4 ô chéo kề nó theo thứ tự đi vòng `(i+k;j+k)` → `(i−k;j+k)` → `(i−k;j−k)` → `(i+k;j−k)`, rồi
   về ô xe. `k` = **cạnh nửa hình vuông** (ô "Cạnh nửa vuông (ô)" trong mục, 1–3, mặc định 1). Mỗi góc quét đúng **một cung 90°
   hướng ra ngoài** (0…90°, 90…180°, 180…270°, 270…360°); số hướng trong cung chia đều theo FOV ngang (`so_huong_cung`: 47° → 3
   hướng, ví dụ 0/45/90), nên có chồng lấn nhỏ và bốn cung ghép lại đủ **360°**. Mục hiện dòng "Tổng góc quét: 360°"; sửa tay mà
   hở thì hiện "Thiếu cung a°…b°" (`lo_trinh_quet.goc_quet` – hợp các cung `[h − fov/2; h + fov/2]`). Góc phạm luật firmware
   (lề tường / khoảng quay / ô chặn) **chỉ được báo, web KHÔNG tự dời điểm**. Độ phủ tường vẫn tính và vẽ như 2.4.0.
4. **Sửa điểm dò** ("Hướng dẫn điền" là danh sách đầu dòng gập / mở được, nhớ lựa chọn trong trình duyệt; chú thích màu cũng là
   danh sách Tường xanh / Vàng / Đỏ / Quạt). Thứ tự thao tác:
   1. Mỗi điểm (#0, #1…) = ô i;j nơi xe dừng (tâm ô). Sửa ô i, ô j để dời điểm.
   2. Mỗi chip = 1 hướng quay tại điểm đó (độ): 0 = +x, 90 = +y, −90 = −y, 180 = −x (xem la bàn cạnh tiêu đề).
   3. Số trên chip ("0° ·3") = số đoạn tường quạt camera quét được ở hướng đó.
   4. Thêm hướng: gõ góc vào ô "góc (°)" rồi bấm + (hoặc Enter); bỏ hướng: bấm × trên chip. Tối đa 4 hướng mỗi điểm, 4–8 điểm, không trùng hướng.
   5. Nút lên / xuống đổi thứ tự đi; Xoá bỏ cả điểm.
   6. Mỗi đoạn tường nên được quét ở ≥ 2 điểm; dòng tổng ghi "% chu vi tường phủ ≥ 2 lần" và số đoạn xanh / vàng / đỏ. Bốn góc ghép lại nên đủ 360°.
   7. Điểm cuối tự quay về điểm đầu.

   Mỗi lần sửa máy chủ kiểm lại luật firmware (hàng sai tô đỏ kèm lý do ngay dưới hàng), mã quét, độ phủ tường, ước lượng thời gian;
   có điểm sai thì "Xác nhận & tạo lệnh nạp" bị chặn kèm lý do. Còn đoạn đỏ / vàng thì có gợi ý "thêm điểm ô i;j hướng h (chữa N đoạn)"
   kèm nút "Thêm". "Về đề xuất" (và đổi ô "Cạnh nửa vuông") xin máy chủ sinh lại mẫu 4 góc, bỏ mọi sửa tay.
5. Tick "Đúng bản đồ, đúng phòng, đúng vị trí tag" + gõ lại tên phòng → "Xác nhận & tạo lệnh nạp" ghi `config_scan.h` và bản xác nhận
   `~/agv_maps/<bản đồ>.quet`, rồi mở hộp lệnh (build `new_scan` → `fwstore.py them … --ma-quet` → `Agvflash -n` → `Agvflash` →
   `Agvlink status`). Mở lại hộp đó bằng nút "Lệnh nạp & Xác nhận SCAN" trong mục.
   Đặt xe ĐÚNG điểm xuất phát, đặt pose ở "Vị trí thực tế". Không tắt pin 3S khi nạp.
6. **Xác nhận SCAN** bật khi xe báo `$EVT,ROOM` trùng mã khung, `$EVT,SCAN_CFG` trùng mã quét, đã có pose, web không khoá.
   Bấm → gửi `SCAN START`, bắt đầu ghi (`data/<ngày>/khaosat_<giờ>_obs.csv`), nút thành **TAGOK**.
7. Đang SCAN: tiến độ (vòng, điểm, hướng, số quan sát từng tag); mọi thao tác khác trả 409 "Đang SCAN" (giao diện cũng khoá);
   còn PAUSE, GO, STOP, TAGOK. Mất nhịp trình duyệt > 3 s khi xe chạy → PAUSE như mọi lệnh khác.
8. **TAGOK** → xác nhận → (nếu còn chạy) `SCAN STOP`, dừng ghi, phân tích: bảng theo ID, khối yaml đề xuất (Chép / Tải CSV).
   Web KHÔNG ghi `apriltag.yaml`. Rồi nạp lại firmware sa bàn theo lệnh hiện ra (bản đã nạp trước đó đọc từ `~/agv_link/fw_nap_cuoi.json`).
   (Phần phân tích ảnh vẫn dùng bảng tag của `apriltag.yaml` – chỉ phần LẬP lộ trình mới bỏ tag.)
- Restart `agv-map` giữa SCAN: không tự chạy tiếp, không gửi gì; TAGOK vẫn phân tích phần đã ghi.
- Firmware quét còn trên xe mà không ở SCAN: lộ trình thường bị chặn, hiện biểu ngữ + lệnh nạp lại bản sa bàn.
- API (chỉ 127.0.0.1 / Tailscale): `GET /api/quet`, `POST /api/quet/{xem_truoc,xac_nhan,bat_dau,tiep,tagok,phan_tich}`, `GET /api/quet/csv`.
- Bản đồ chưa có đa giác tường hợp lệ, hoặc chưa nạp được hiệu chuẩn camera: không tính được độ phủ (mục báo rõ, không sinh được đề xuất).

## Giải thích đầy đủ (chuyển từ các nút "?" của trang, 30/12/2026)

Trên trang chỉ còn chú thích ngắn. Chi tiết kỹ thuật cũ giữ ở đây; phần SCAN / TAGOK xem thêm mục "SCAN / TAGOK" ở trên.

### Công cụ vẽ

- Độ dày nét theo mm THẬT trên sàn (hình vẽ là vật thật trong phòng).
- **Di chuyển bản đồ: giữ CHUỘT PHẢI** (hoặc chuột giữa) rồi kéo – làm được ở mọi lúc, kể cả khi đang bật công cụ vẽ. Lăn chuột = zoom quanh con trỏ.
  Trên điện thoại: 1 ngón kéo chỗ trống = di chuyển, 2 ngón = zoom.
- **Chuột mặc định** (không công cụ nào bật): bấm vào hình = chọn, kéo hình = di chuyển hình. Kéo **chuột trái** ở chỗ trống **không làm gì**. Ngăn
  menu đang mở: bấm / chạm vào bản đồ là **đóng ngăn** (trừ khi đang vẽ, chọn ô, thêm mốc, chỉnh sửa). `Ctrl`+`Z` hoàn tác, `Delete` xoá hình đang
  chọn.
- **Đa giác**: bấm từng điểm. Đoạn mới **cắt** một đoạn cũ của chính nó, hoặc bấm gần điểm đầu (≤ 10 px) → **tự khép** thành đa giác kín có tô nền.
  `Enter` hoặc nhấp đúp = kết thúc thành đường gấp khúc **hở**.

### Vật cản

- Lộ trình / "Đi ngay" trên web **né** các hình này, **cả hình đang ẩn**. Lệnh gõ terminal vẫn đi thẳng, không né. Lưu trên Pi theo bản đồ.
- Ô tự động: khi xe dừng vì ToF hoặc chạm cản, thêm một ô 250 mm vào bản đồ đang dùng (ToF: ô có vật, kể cả trên mốc; cản trái / phải: ô bên trái /
  phải của ô đó). Lộ trình đang chạy không tự lập lại; ô có hiệu lực từ lệnh chạy kế tiếp.

### Tin cậy & đề xuất (cách xếp loại tag)

- Mỗi khung ảnh thấy ≥ 2 tag đã biết thì tính pose xe từ **từng tag riêng**. Tag “đạt” khi pose của nó lệch trung vị các tag còn lại trong ngưỡng (mặc
  định 50 mm / 3°), lặp ≥ 5 lần ở ≥ 2 vị trí xe. Lệch vượt ngưỡng một cách **nhất quán** (hướng lệch ổn định) → “nghi dời”: tag đó bị loại khỏi định
  vị và khỏi lệnh POSE gửi xe. Chưa đủ dữ liệu → “chưa rõ”. Odometry **không** được dùng để kết luận (chỉ hiện ra để đối chiếu). Ngưỡng nằm ở mục
  `tin_tag:` của `apriltag.yaml`.
- Tag mới / tag nghi dời chỉ được ước lượng vị trí khi pose xe lúc đó được ≥ 1 tag “đạt” trong cùng khung xác nhận, tích luỹ ≥ 5 quan sát và MAD x/y ≤
  30 mm.
- Cột **σ̂ WLS** là ước lượng bình phương tối thiểu có trọng số **cộng dồn qua nhiều lần quét** (kho `data/tag_wls.json`, gồm cả số đo thước). Qua
  cổng σ̂ ≤ 10 mm và n ≥ 5 thì số của nó thay số của riêng lần quét này. Trang web **chỉ đọc** kho; việc cộng thêm một lần quét làm trong terminal:
  `python3 pi_nav/tools/khao_sat_tag.py wls <csv>`. Một “quan sát” = một **chỗ đứng** của xe, không phải một khung ảnh.

### Thẻ Điều khiển

- Web chỉ gửi GOTO, GO, PAUSE, STOP (nút Xoay, lộ trình có góc xoay hoặc quét tag: thêm TURN; nút SCAN / TAGOK: SCAN START / SCAN STOP; ô POSE và Tốc
  độ: dòng chữ pose, v), chỉ khi bấm nút, chỉ từ 127.0.0.1 hoặc Tailscale (100.x). Đang canh nhịp sống: mất > 3 s khi RUN thì tự PAUSE.
- **Quyền điều khiển**: một thời điểm chỉ một tab được ra lệnh / sửa (thanh trên cùng). Máy khác chỉ xem; PAUSE và STOP dưới bản đồ thì máy nào cũng
  bấm được. Đóng tab là nhả quyền sau 3 s.
- **Mở khoá / Khoá lại** là khoá lệnh của web. Đỏ "Mở khoá": web đã khoá, bấm chỉ mở khoá. Xanh "Khoá lại": xe được nhận lệnh, bấm để gửi STOP và
  khoá. Lệnh gõ terminal vẫn tới xe. STOP trên web không phải dừng khẩn cấp.
- **PAUSE** (cặp nút cố định dưới bản đồ, luôn hiện): tạm dừng xe tại chỗ; lộ trình giữ nguyên, "Chạy mốc hiện tại" để đi tiếp. Đã STOP / huỷ: POSE
  rồi bấm nút đó.
- **POSE**: xanh = xe đang có pose, trắng = cần đặt pose, mờ = không đặt được (lý do ngay dưới nút). Bấm POSE rồi chọn "Từ map" (chạm một ô) hoặc "Từ
  cam" (pose camera; chữ vàng = tham khảo, có thể lệch nhiều). Đủ x, y, θ thì nút thành cam kèm "?": sửa số nếu cần, bấm lại chính nút đó để gửi. Bấm
  POSE lần nữa hoặc Esc để huỷ. Pose camera quá 10 s hoặc xe đã di chuyển thì phải lấy lại.
- **Quét tag khi dừng**: tới mốc / điểm rẽ mà chưa có POSE, xe xoay tại chỗ về từng tag trong phạm vi quét (gần trước) rồi chờ POSE; không quay về
  hướng cũ. Sát tường thì bỏ tag đó. "Chờ ở mốc" = 0 thì không quét.
- **Tự né** (mặc định tắt, lưu theo bản đồ): PAUSE vì ToF giữa lượt thì chờ số giây ở "Chờ (s)", rồi web TỰ gửi GO nếu ToF hết thấy vật, hoặc TỰ gửi
  GOTO đi đường vòng nếu còn. Mốc trùng ô ToF thì bỏ qua, đi tới mốc kế (tam giác cam trong danh sách; "Gỡ chặn" xoá ô ToF đó). Không có đường thì giữ
  PAUSE. PAUSE, STOP, bỏ tick hoặc đổi người điều khiển là huỷ đếm ngược.
- **Nón xem trước**: điền hoặc sửa x, y, θ thì bản đồ vẽ nón camera và khung xe mờ (xanh lơ, nét đứt) tại pose đó, kèm số tag camera thấy được (cần
  bật "Tag dự đoán"). Tắt cùng lúc với ô vừa chọn. Chưa gửi gì tới xe.
- **Ô vừa chọn** (POSE "Từ map", MỐC, "Đi ngay", lộ trình dò tag) sáng hồng tím kèm toạ độ ô, tới khi chọn ô khác, gửi lệnh, huỷ, sang thẻ khác hoặc
  đổi bản đồ.
- **CAUTION (sát vật cản)**: xe đang ở 8 ô quanh một ô vật cản tự động. Ô tự động chỉ chặn đúng ô của nó nên đường được đi sát bên, có thể quẹt hông.
  Chỉ là nhãn báo: tốc độ giữ nguyên.
- **Tốc độ**: gửi `v` như Agvterm; xe giữ tới khi khởi động lại (mặc định 140). Chỉ đổi được khi không có lượt chạy. Lệnh gõ ở terminal không bị chặn;
  đổi giữa lượt thì web báo ở thẻ Sự kiện.
- **Xoay tại chỗ** (thử nghiệm): quay theo góc trong ô, tính từ hướng xe đang đứng, không liên quan mốc và không lưu vào lộ trình. Có hỏi lại. Cần
  cách mọi biên, hình cấm và vật cản trên bản đồ ≥ 200 mm; firmware cũ hơn 1.8.4-xoay thì cách biên ≥ 350 mm. ToF không dừng xe khi quay.
- **SCAN / TAGOK** (firmware quét): khảo sát lại vị trí tag khi xe tự đi qua các điểm dừng. Web KHÔNG build, KHÔNG nạp: chỉ ghi `config_scan.h` và
  hiện lệnh để bạn chạy. Quy trình: bấm SCAN, soát bản đồ và điểm dò trong mục "Lộ trình dò tag", tick xác nhận, gõ lại tên phòng; chạy các lệnh build
  / nạp trong terminal; đặt xe đúng điểm xuất phát và pose; "Xác nhận SCAN" chỉ bật khi xe báo đúng mã khung và mã quét. Đang SCAN mọi thao tác khác
  bị khoá (409 "Đang SCAN"), chỉ còn PAUSE, GO, STOP, TAGOK. TAGOK dừng quét, phân tích ảnh, in bảng và khối yaml (không ghi apriltag.yaml), rồi hiện
  lệnh nạp lại firmware sa bàn. Firmware quét còn trên xe thì lộ trình thường bị chặn. Nút SCAN chỉ mở mục **"Lộ trình dò tag"** bên dưới (soát bản
  đồ, sửa điểm dò, xác nhận – xem mục "?" của nó). Dừng khẩn cấp vẫn là công tắc pin.
- **CHẾ ĐỘ QUÉT** (2.4.2): bấm SCAN là vào chế độ quét – **chỉ** mục "Lộ trình dò tag" hoạt động; mọi mục khác của thẻ Điều khiển (POSE, Chọn ô, Lấy
  từ camera, Chờ ở mốc, PAUSE, MỐC, LOOP TOUR, Quét tag khi dừng, Lộ trình…) và các thẻ Bản đồ / Vật cản / Tag / Hiển thị / Mô phỏng bị làm mờ và
  khoá, kèm dòng "Đang ở chế độ quét – bấm TAGOK hoặc Thoát quét". **Ngoại lệ an toàn: nút STOP luôn bấm được**, PAUSE mở lại khi đang SCAN; thẻ Sự
  kiện chỉ xem vẫn mở. Trạng thái do MÁY CHỦ giữ nên tải lại trang hay mở nhiều tab vẫn đúng, và API trả 409 kèm lý do bằng chữ cho mọi lệnh thuộc mục
  đang khoá. Ra khỏi chế độ: **TAGOK**, hoặc nút **"Thoát quét"** (hỏi lại; chỉ hiện khi chưa nạp firmware quét).

### Lộ trình

- **MỐC**: bật rồi bấm ô trên bản đồ để thêm mốc vào lộ trình (chưa gửi gì tới xe); bấm lại để thôi. Lộ trình lưu trên Pi.
- **LOOP TOUR**: "Chạy lộ trình" chạy lặp theo số vòng (từ 2) hoặc liên tục; mốc cuối phải trùng mốc đầu. STOP / Huỷ lộ trình để dừng hẳn, PAUSE để
  tạm dừng; mất liên lạc với trang thì xe PAUSE; pin yếu thì xong vòng đang chạy rồi dừng.
- Xe đang chạy, hoặc lộ trình đang chạy dở (kể cả lúc PAUSE): danh sách mốc bị khoá – "Xoá hết", "Xoá", MỐC, nút "Xoay" và ô góc, "Chạy từ mốc đầu",
  "Đi ngay" và POSE đều mờ. PAUSE, STOP và "Huỷ lộ trình" vẫn dùng được; đang PAUSE thì POSE và "Chạy mốc hiện tại" cũng còn dùng được để đi tiếp.
- **Nút "Xoay"**: xe quay tại chỗ ngay theo góc trong ô bên cạnh, tính từ hướng hiện tại, không cần đứng ở mốc đó. Có hỏi lại trước khi quay. PAUSE /
  STOP dừng được khi đang quay.
- **Ô góc** (độ, + = ngược chiều kim đồng hồ, −180…180): khi "Chạy lộ trình", tới mốc rồi quay thêm góc này; 0 = không quay. Không áp dụng cho "Đi
  ngay".

### Lộ trình dò tag

- Lộ trình để xe tự đi khảo sát lại vị trí tag bằng firmware quét. Mở mục này là bản đồ chính vẽ thêm: điểm dừng đánh số, đường đi, mũi tên hướng, và
  quạt tầm nhìn camera của điểm / hướng đang chọn.
- **Chế độ dò KHÔNG dùng bảng tag** (lúc này bảng tag chưa tin được). Thước đo là **độ phủ tường**: mỗi đoạn tường cần lọt quạt camera ở ít nhất 2
  điểm dừng. Tường vẽ xanh = ≥ 2 điểm, vàng = 1, đỏ = chưa điểm nào.
- **Đề xuất mặc định (2.4.1) = 4 góc hình vuông quanh ô xe**: điểm 0 là ô xe, rồi 4 ô chéo kề nó theo thứ tự đi vòng (+k;+k) → (−k;+k) → (−k;−k) →
  (+k;−k), rồi về ô xe. Mỗi góc quét đúng một **cung 90° ra ngoài** (0…90°, 90…180°, 180…270°, 270…360°), các hướng chia đều trong cung theo tầm nhìn
  ngang của camera nên chồng lấn nhẹ; bốn cung ghép lại cho dòng **"Tổng góc quét: 360°"**. Sửa tay mà hở thì mục báo "Thiếu cung …". Ô **"Cạnh nửa
  vuông (ô)"** (1–3) đổi độ rộng hình vuông. Góc nào phạm luật firmware (lề tường, khoảng quay, ô chặn) thì chỉ được **báo** – web không tự dời điểm.
- Mỗi điểm (#0, #1…) = ô i;j nơi xe dừng; sửa ô i, ô j để dời điểm, hoặc "Chọn ô trên bản đồ".
- Mỗi chip = 1 hướng quay tại điểm đó (độ: 0 = +x, 90 = +y, −90 = −y, 180 = −x; xem la bàn); số trên chip = số đoạn tường quét được.
- Thêm hướng: gõ góc vào ô "góc (°)" rồi bấm + (tối đa 4 hướng / điểm, không trùng); bỏ hướng: bấm × trên chip.
- Nút lên / xuống đổi thứ tự đi; Xoá bỏ cả điểm (4–8 điểm). Điểm cuối tự quay về điểm đầu.
- "Về đề xuất" sinh lại mẫu 4 góc theo ô "Cạnh nửa vuông" (bỏ mọi sửa tay).
- Hàng sai tô đỏ kèm lý do của firmware; có điểm sai thì không xác nhận được. "Xác nhận & tạo lệnh nạp" chỉ ghi `config_scan.h` rồi hiện lệnh build /
  nạp – web KHÔNG build, KHÔNG nạp, KHÔNG gửi gì tới xe.

### Mô phỏng

- Xe ảo chạy theo lộ trình, Xoay, số vòng của thẻ Điều khiển. **Không gửi gì tới xe.** Mô phỏng, thời gian chỉ ước lượng (v 140 mm/s, quay tại chỗ tối
  đa 1,5 rad/s).
- **Chạy**: chạy liên tục tới hết lộ trình (theo số vòng). **Bước**: nhảy ngay tới bước kế tiếp trong danh sách (không chờ thời gian). **Dừng**: dừng
  tại vị trí hiện tại.
## Khoá trang theo cờ Agvrun

| Trạng thái | Hiển thị |
|---|---|
| NGHI (và **không** `--sim`) | Trang mờ + "AGV chưa khởi động (phiên NGHI – Agvrun start)" |
| `--sim` | Không làm mờ, thanh trạng thái ghi `SIM` |
| Liên kết | **Chỉ theo tuổi khung live** – xem mục "Trạng thái liên kết" ở trên, KHÔNG theo `status.json` |

Cập nhật ≤ 2 s (poll `/api/state`).

## Chạy test JS

Pi không có node / trình duyệt. Muốn chạy thật JS trong V8:

```bash
python3 -m venv --system-site-packages /tmp/jsvenv && /tmp/jsvenv/bin/pip install mini-racer
cd ~/codes_AGV/pi_map && /tmp/jsvenv/bin/python -m unittest discover -s tests
```

Không có `py_mini_racer`: `test_js_dom.py` **skip hết** (phần JS coi như CHƯA KIỂM) và
`test_viewmath.py` chỉ chạy bản chép Python của công thức.

## Gốc toạ độ, lớp "Mốc", hình xe (2.0.0)

- Gốc: dấu thập trục toạ độ đúng tại (0,0) mm, mỗi nhánh 1 ô (250 mm), nét gấp đôi đường lưới, nhãn ±x, ±y, O; đi cùng
  ô "Lưới". Trục dọc lệch đường lưới 10 mm là đúng (lưới bắt đầu ở x = −1510).
- "Mốc" là lớp riêng trong "Lớp lộ trình" (bật/tắt, hình, màu, cỡ mm, α, nhãn chữ, mờ mốc không hoạt động – mặc định
  tắt; kéo để đổi thứ tự). Mốc ngoài diện tích chạy luôn viền đỏ.
- Hình xe (nút ☼ cạnh ô "Xe"): tròn / chữ nhật / đa giác, hệ xe gốc = tâm trục, +x = mũi xe; màu, α. Không còn mũi tên
  hướng: với hình tròn không thấy hướng xe trên bản đồ (bật "Nón xe" hoặc chọn hình khác). Chỉ là hình vẽ, không đổi
  lề tránh chướng ngại.
- **Đa giác vẽ trên bản đồ (2.0.0; thay ô nhập toạ độ):** nút **"Vẽ trên bản đồ"** bật **đúng công cụ "Đa giác" của
  thẻ Vật cản** (`currentTool = "poly"`, `geomPolyAdd`, bám điểm đầu 10 px, Enter / nhấp đúp để xong) – chỉ khác chỗ
  nhận kết quả: điểm đổi sang hệ xe rồi vào `XE.diem`, **không** thành vật cản, **không** gửi gì, không đụng lập đường
  / firmware. Vẽ xong sang sửa đỉnh: **kéo đỉnh**, **chuột phải** lên đỉnh = xoá (tối thiểu 3), **nhấp đúp** lên cạnh =
  thêm đỉnh (tối đa 40), dùng lại `tkGanDiem` / `tkGanDoan` của phần chỉnh sửa map. Gốc hệ = tâm xe, **đóng băng** tại
  pose lúc bật (không có pose thì lấy gốc bản đồ, mũi +x); |x|, |y| ≤ 1000 mm. Esc hoặc rời thẻ = thôi. Nút **"Về mặc
  định"** trả về 4 đỉnh `XE_DIEM_MD`. Đa giác đã lưu trong trình duyệt (kể cả bản 4 điểm nhập tay trước đây) vẫn hiện
  và sửa được. Mã: `static/lotrinh_ve.js`, móc nối trong `static/map.js`; test `tests/test_xe_hinh.py`.

## Vật cản tự phát hiện, mức A (2.0.0)

- Nguồn: `$EVT,PAUSE,TOF` (`safety.cpp` → `nav.cpp navPause`) và `$EVT,LIMIT,L|R` + `$EVT,PAUSE,BUMP`. `TOF_FAIL` và
  NAK `TOF` / `BUMP` không tính; cản chạm lúc xe không chạy không thêm ô.
- Thêm một hình vuông 250 mm vào chướng ngại của **bản đồ đang dùng** (khoá `tu_dong`, `gio`, `luc`): ToF = ô chứa
  điểm trước tâm trục 250 mm; cản trái / phải = ô bên trái / phải của ô đó; không rõ bên = ô trước mặt.
  **ToF (2.8.0): ghi ở mọi vị trí**, kể cả ô có mốc, ô xe đang đứng, ngoài diện tích chạy (kẹp trong lưới bản đồ); chỉ không nhân
  đôi khi đã có hình. Cản: không thêm ở ô xe đang đứng, ô có mốc, ngoài diện tích chạy, đã có hình. Mỗi lần ghi một dòng Sự kiện.
- **Ô tự động (ToF và cản) chỉ chặn ĐÚNG ô của nó** khi lập đường, không nở 200,5 mm (2.8.0, `lap_duong.o_tu_dong`; người dùng duyệt
  24/12, biết rủi ro quẹt hông): đường đi qua được 8 ô quanh. Người dùng kéo / co hình thì chặn mọi ô hình đè lên. Vật vẽ tay, hình
  cấm, tường / biên giữ nguyên độ nở và luật 350 mm khi quay.
- **CAUTION (sát vật cản)** (2.8.0): tâm xe trong 8 ô quanh một ô tự động, hoặc cách mép nó < 200,5 mm → nhãn vàng cam cạnh nhãn trạng thái
  trên thanh trên cùng; ra khỏi vùng thì tự tắt. Máy chủ xét 5 lần / giây trên bản đồ đang dùng (`LoTrinh._xet_sat`, `/api/live` khoá
  `caution`), ghi thẻ Sự kiện và CSV lượt (`CAUTION_VAO`, `CAUTION_RA`) chỉ khi đổi trạng thái. Mất vị trí xe thì ẩn nhãn, không ghi "ra".
  Không gửi gì tới xe, không đổi tốc độ, không còi.
- Lộ trình đang chạy không thấy ô thêm sau khi nó bắt đầu; hiệu lực từ lệnh chạy kế tiếp, hoặc từ lần **tự né** (2.8.0).
- **Ô vừa chọn** (2.8.0, `static/o_sang.js`): mọi chế độ chọn ô của thẻ Điều khiển tô sáng ô vừa bấm (token `--map-o-sang`) kèm nhãn "(i, j)".
  Chế độ mới: gọi `oSangDat(kieu, lay)` khi chọn xong, `oSangTat(kieu)` khi gửi / huỷ; `lay()` trả ô lúc vẽ. Đổi thẻ, đổi bản đồ đã tắt sẵn.
- Màu, α, bật / tắt của ô tự động và viền: hai lớp ở "Lớp lộ trình" (2.8.0). Hình có màu / α đặt riêng thì giữ màu riêng. Hai lớp nằm dưới
  cùng danh sách (mặc định) vẽ cùng lớp "Hình vẽ", dưới tag và xe; kéo lên trên lớp khác thì vẽ ở đó. **Mẫu xem trước** (`drawMauThu`) là
  hình tạm, không vào danh sách vật cản, không lưu.
- **Viền 375 × 375 mm** quanh ô (2.8.0) đánh dấu vùng CAUTION; chỉ là hình vẽ, không lưu, không chặn đường.
- **Số đo ToF** (2.8.0): khung `$EVT,PAUSE,TOF,<node>,<mm>` có số đo thì ô = điểm cách tâm trục 130 mm + số đo; có từ firmware
  1.8.2, bản cũ hơn dùng 250 mm.
- **Từ 04/12: ô XUẤT PHÁT bị chặn vẫn được đi RA** (không đi xuyên hình; bước đầu đúng một ô). Xe lệch tâm ô mà đang sát ô tự động cũng
  đi thẳng sang ô kế, không về tâm trước. Chỉ miễn cho ô xuất phát:
  ô đích / mốc / ô đi qua vẫn chặn, ô ngoài vùng lập đường (lề tường) vẫn từ chối vì firmware không nhận `GOTO` từ đó.
- Lộ trình cũ còn PAUSE thì phải "Huỷ lộ trình" trước khi ra lệnh mới.
- Mọi ô bị chặn (viền khung, ô do chướng ngại) vẽ cùng một màu; màu và α chọn ở menu lớp "Diện tích chạy".

### Tự né (2.8.0, `tu_ne.py`)

- Ô tick "Tự né" + "Chờ (s)" ở thẻ Điều khiển, **mặc định tắt**, lưu ở `~/agv_maps/tu_ne/<bản đồ>.json`; đổi qua
  `POST /api/ctl/tu_ne {bat, cho_s}` (cần quyền điều khiển, được cả khi xe chạy).
- PAUSE vì ToF giữa một chặng → đếm ngược → ToF nhả (`ERR_OBST` trong `$STA`) thì `GO`, còn vật thì lập lại đường và `GOTO`.
  Không né được → giữ PAUSE, lộ trình còn nguyên, lý do hiện dưới ô "Chờ (s)". Đang "Xoay" / quét tag thì không áp dụng.
- Đường mới không bao giờ bắt đầu bằng ô trước mũi xe.
- **Mốc bị ô ToF chặn** (ô mốc TRÙNG ô ToF; mốc chỉ kề ô ToF thì tới như thường): bỏ qua (bỏ cả "Xoay"), đi tới mốc kế không bị chặn, ghi `NE_BO_MOC`.
  Xét lúc hết giờ chờ né, lúc bấm chạy, lúc rời một mốc; ô thêm giữa lượt có hiệu lực từ lần né kế.
  - Đang PAUSE: không còn mốc sau, hoặc mốc kế hết đường → giữ PAUSE, mốc đang tới không đổi.
  - Xe đang đứng ở mốc: các mốc cuối vòng đều bị chặn → hết vòng như thường (nghỉ, xét pin, chạy vòng kế).
  - Mọi mốc bị chặn → từ chối chạy / huỷ. Mốc còn bị hình vẽ tay hoặc ô "cản" chặn → không bỏ. Tắt Tự né → từ chối chạy như cũ.
- **Vật nằm đúng ô một mốc:** ô ghi vào bản đồ như thường. Riêng lượt vừa thấy nó thì tới lượt mốc bị ô đó làm tắc vẫn thử vào (vòng
  sau của LOOP TOUR); vào được thì lượt đó thôi tính ô. Ô không tự xoá: lượt bấm sau sẽ bỏ qua mốc tới khi "Gỡ chặn".
- **Khung "Lộ trình":** `/api/plan` trả `moc_chan` → tam giác cam + viền cam + nút "Gỡ chặn" (`POST /api/ctl/go_chan {k, o}`, cần
  quyền, 409 khi còn lượt chạy). Chỉ xoá ô `tu_dong` = "ToF" chưa khoá đang chặn mốc đó.
- Mốc sau đó mà không còn đường thì lộ trình huỷ lúc tới lượt mốc ấy (luật 1.6.0). CSV: `NE_CHAY_TIEP`, `NE_DUOC`, `NE_BO_MOC`,
  `NE_HET_DUONG`, `TONG_NE`, `TOC_DO`.

### Nhấn giữ để lái tay (thử nghiệm, cần firmware 1.8.6-giu)

- 4 nút dưới thẻ "Xoay tại chỗ": giữ thì chạy, thả thì dừng. Cần quyền điều khiển, web đã mở khoá, xe `IDLE` / `DONE`, không có lượt chạy. Lần đầu sau mỗi lần mở khoá (hoặc nhận quyền) thì hỏi lại.
- `static/giu.js` gửi `/api/ctl/giu` mỗi 100 ms (`lan` = mã lần giữ, `n` = số thứ tự, tối đa 3 nhịp đang bay), `/api/ctl/giu_tha` khi thả, mất tiêu điểm, đổi thẻ, ẩn tab, mất quyền, khoá web.
- `giu_lai.py` đổi mỗi nhịp mới nhất thành một `$JOG`. Quá 300 ms không có nhịp, STOP / PAUSE từ bất kỳ máy nào, đổi quyền: kết thúc lần giữ. Mọi luật an toàn nằm ở ESP.
- Phía sau không có cảm biến, chỉ có cản. Đang ép một cản thì không biết cản kia cùng bên có chạm không. Vật cản vẽ trên bản đồ không chặn lái tay.
- Sự kiện `BUMP` / `TOF` khi lái tay vẫn tự thêm ô vật cản như mọi lần dừng khác.
- Đo độ trễ bằng mô phỏng: `python3 tests/do_giu.py`.

### Ô "Tốc độ" (2.8.0)

- `POST /api/ctl/toc_do {mm_s[, nang_tran]}`: bội 10, 40…300; gửi dòng chữ `v <mm/s>` một lần, chờ `$LOG v …`. Chỉ nằm trong RAM của ESP. Quá trần `vmax` thì cần
  `nang_tran`: gửi `vmax <n>` (xe lưu Flash), chờ `$LOG`, rồi mới gửi `v`. `{ve_200: true}`: `vmax def` rồi `v 200`.
- `POST /api/ctl/gia_toc {ten: "acc"|"dec", so | mac_dinh}`: 100…600 mm/s², xe lưu Flash. `POST /api/ctl/toc_do_quay {do_s | mac_dinh}`: °/s, chỉ nút "Xoay tại chỗ", chỉ RAM.
- Có lượt chạy (RUN, PAUSE, đứng chờ ở mốc, tự né) → 409, ô khoá; hết lượt / STOP thì mở. Không giữ quyền → 423.
- `vmax` nghe từ `$LOG` (xe nói lúc khởi động nếu có số lưu, khi gõ `vmax` / `info` / `v`, khi kẹp); chưa nghe → 200. Trần thật
  thấp hơn thì xe tự kẹp, web hiện số xe báo.
- Terminal / Agvterm không bị chặn gì; `v` gõ giữa lượt thì web báo ở thẻ Sự kiện và ghi `TOC_DO` vào CSV lượt.

## Đặt pose trong hàng POSE (thẻ Điều khiển; khối "Vị trí thực tế" đã gọn ở 2.3.5)

- **Đo thước + bảng sai số đã chuyển sang AGV Live › Hiệu chỉnh › mục 3 "Đo xe bằng thước", mục 4 "Kiểm tra sai số"** (cổng 8083, `pi_nav/tagview/thuc_te.py`);
  chỗ cũ chỉ còn một dòng + liên kết `http://<host>:8083/#do-thuoc` (host lấy từ địa chỉ đang mở). Đã bỏ `/api/vitri/do`,
  `/api/vitri/thong-ke.csv` và luồng thống kê nền của agv-map. Tệp CSV cũ không đổi, không xoá.
- **Nút POSE** (25/12/2026, `static/vitri.js`). Màu = trạng thái xe (`ctlCanPose`, `ctlPoseWhy` trong `ctl.js`), không theo thao tác:
  - xanh: đang có pose. Trắng: cần đặt pose = `$STA` `loc` 0 (ESP vừa khởi động lại), `can_pose` (PAUSE vì BUMP / LIMIT / NOFIX / STALL_L / STALL_R, chưa có POSE mới; lý do ở `can_pose_vi`),
    `tien_do.pose_ok` sai (lộ trình dừng giữa chừng). Đang đòi POSE vì PAUSE thì "Chạy mốc hiện tại" cũng khoá.
  - mờ + lý do: mất máy chủ / ESP, xe hoặc lộ trình đang chạy, không giữ quyền, web chưa "Mở khoá".
- **Bốn bước:** POSE → "Từ map" (chạm ô) hoặc "Từ cam" → đủ x, y, θ thì nút thành cam kèm "?", hiện ô số + θ nhanh + nón → bấm lại chính nút đó để gửi
  `pose x y θ`. Bỏ qua lần bấm trong 0,5 s đầu. NAK / hết giờ: giữ nút cam, ghi lý do. Chỉ `vttXacNhan()` gửi lệnh.
- **"Từ cam":** POSE localize ≤ 5 s (`pose_last.json`), không có thì pose **tham khảo** từ tag bị loại vì xa / lệch nhóm / nghiêng (`pi_nav/tham_khao.py`,
  `~/agv_link/pose_tk.json`), chữ vàng. Lấy một lần rồi giữ cố định; quá 10 s, hoặc xe di chuyển (> 10 mm/s, > 30 mrad/s, lệch > 20 mm / 2°) thì
  phải bấm lại để lấy.
- **Huỷ, không gửi gì:** đổi cách, bấm POSE lần nữa, Esc, đổi thẻ, đổi bản đồ, bật MỐC, vào chế độ quét, hoặc khi nút bị mờ. Đóng ngăn kéo không huỷ.
- **"Từ lượt đo cuối"** (khối "Vị trí thực tế"): dòng đo thước mới nhất hôm nay trong `vi_tri_thuc.csv` / `do_lo_trinh.csv` / `kiem_tag_6diem.csv`,
  cũng bấm lại để gửi.
- `GET /api/vitri` chỉ đọc: `{camera, tham_khao, cam_ly_do, tuong_x, tuong_y, do_cuoi}`. `vi_tri_thuc.py` giữ `camera_moi`, `do_cuoi`, `canh_ngoai_vung`.
- Cảnh báo một dòng khi pose cách biên firmware < 200 mm.

