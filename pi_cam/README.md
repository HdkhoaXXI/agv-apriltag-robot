# camlive – dịch vụ camera live trên Pi

**Từ Pi 2.2.0 camlive không còn giao diện riêng:** trang xem / điều khiển là **AGV Live** (cổng 8083, thẻ Xem,
`pi_nav/tagview/static/xem.js`). Cổng 8081 chỉ còn luồng + API; `/` chuyển hướng (302) sang `:8083/#xem`.
Khi xe hoặc lộ trình đang chạy (hỏi pi_map, cùng luật với bảng v4l2), `POST /api/stop`, `/api/resolution`,
`/api/script/calibration` trả **409**; `GET /api/lock` cho biết lý do. pi_map không chạy thì không khoá.

Mã nguồn của dịch vụ `camlive` (systemd unit `camlive.service`, cổng **8081** HTTP + **5000** TCP multipart).
Thư mục này (`pi_cam/`) là **bản gốc**; bản đang chạy là `~/live_camera_codes` → **liên kết mềm** về đây.
**Sửa xong phải `sudo systemctl restart camlive`** (đổi file không tự nạp lại).

| File | Việc |
|---|---|
| `camlive.py` | daemon: chạy `gst-launch-1.0` (v4l2src → tee → fdsink + `tcpserversink`), phục vụ `/stream.mjpg`, `/snapshot.jpg`, `/api/*` |
| `camlive.sh` | chạy tay: `bash camlive.sh [--rtp-host IP]` |
| `install_camlive_service.sh` | cài unit systemd (**đã chạy rồi, đừng chạy lại**: nó ghi lại unit với đường dẫn thư mục hiện tại) |
| `camlive_res.json` | độ phân giải đang dùng, do `camlive.py` tự ghi (640×480 = độ phân giải đã hiệu chuẩn cho AprilTag). Đổi độ phân giải trên web sẽ làm file này trong repo thay đổi |

## Tự bật camera theo yêu cầu client (2026-11-20)

Client mở `/stream.mjpg` hoặc `/snapshot.jpg` lúc camera đang tắt → camlive **tự bật camera**, chờ khung đầu
(`--client-start-timeout`, 8 s) rồi mới phát; không mở được thì trả **503 kèm lý do** (trước đây trả luồng rỗng
→ `Agvtag` báo `camlive dong luong`). Hết client `--client-idle-stop` giây (30 s) → tự tắt camera.
Bật bằng tay từ web (`/api/start`) = **giữ bật** bất kể có client hay không; bấm Tắt thì chặn tự bật lại
`--client-stop-grace` giây (5 s). Tắt hẳn tính năng: `--no-client-autostart`.
`/api/status` có thêm `manual`, `auto_on_demand`, `client_autostart`, `client_idle_stop_s`.

**Cổng TCP 5000 KHÔNG tự bật được**: socket đó do chính tiến trình gst mở, camera tắt thì không có ai nghe để
phát hiện client. Muốn dùng `tcp://<ip>:5000` thì bật camera trước (bằng tay, hoặc gọi `/stream.mjpg` một nhịp).

## Client của camlive trong repo (không gọi API bật / tắt)

- `pi_nav/tagview/` – đọc `/stream.mjpg` (`mjpeg.MjpegReader`), chỉ nối khi có người mở trang 8083.
- `pi_nav/localize.py`, `pi_nav/check_pose.py` – `CamliveSource`: `/api/status` rồi `/snapshot.jpg`; thấy
  `idle` thì gọi snapshot và chờ tới 12 s cho camlive tự bật.
- `tools/bashrc.d/40-camera.sh` – `Camchklive` chỉ xem trạng thái dịch vụ và in địa chỉ.

**`/stream.mjpg?fps=N` (Pi 2.2.2):** N = 1–30 (kẹp); camlive chỉ bỏ bớt khung theo thời gian, không giải mã / nén lại. Không có tham số hoặc sai kiểu = như cũ (mọi khung). agv-loc dùng `/snapshot.jpg`, không bị ảnh hưởng.
