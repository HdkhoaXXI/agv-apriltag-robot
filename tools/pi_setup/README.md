# tools/pi_setup

- `WATCHDOG.md`, `snapshot_2026-11-21/`: cấu hình Pi đã chụp lại.
- `install_web_services.sh`: cài / gỡ ba dịch vụ web + định vị (duyệt 03/12/2026 11:10).

## Ba dịch vụ tự chạy khi Pi khởi động

| Dịch vụ | Unit trong repo | Lệnh |
|---|---|---|
| `agv-map` | `pi_map/systemd/agv-map.service` | `pi_map/app.py --port 8082` |
| `agv-tag` | `pi_nav/tagview/systemd/agv-tag.service` | `pi_nav/tagview/app.py --port 8083` |
| `agv-loc` | `pi_nav/systemd/agv-loc.service` | `pi_nav/localize.py --send` (**không** `--no-still-check`) |

Cả ba: `User=<PI_USER>`, `After=` + `Wants=agv-link camlive`, `Restart=always`, `RestartSec=2`.

> Sau khi cài, **bật Pi là có ngay**: `POSE` thật gửi xuống xe, và đường điều khiển xe từ web (máy trong tailnet, một trình duyệt tại một thời điểm – `docs/KHOA_DIEU_KHIEN.md`).
> Dừng khẩn cấp vẫn là công tắc pin.

## Cài (người dùng tự chạy, lúc xe không chạy)

```bash
cd ~/codes_AGV
Agvmap stop; Agvtag stop                 # và Ctrl+C mọi localize.py chạy tay
tools/pi_setup/install_web_services.sh           # xem trước, không đổi gì
tools/pi_setup/install_web_services.sh --apply   # cài + bật
```

Script dừng nếu cổng 8082 / 8083 bị tiến trình chạy tay chiếm (in PID) hoặc còn `localize.py` chạy tay. Chạy lại
nhiều lần được; unit nào đổi nội dung thì được `try-restart`.

Nút **Bật định vị** trên tagview cần thêm sudoers (script **không** cài):

```bash
sudo visudo -cf pi_nav/systemd/agv-loc.sudoers
sudo install -o root -g root -m 0440 pi_nav/systemd/agv-loc.sudoers /etc/sudoers.d/agv-loc
```

## Dùng hằng ngày

- **Tắt định vị:** `sudo systemctl stop agv-loc` (khởi động lại Pi là chạy lại). Tắt hẳn:
  `sudo systemctl disable --now agv-loc`. Bật lại: `sudo systemctl start agv-loc` hoặc nút trên tagview.
- Trước khi chạy `localize.py` bằng tay (kể cả `--send`, `Agvloc`) hay hiệu chuẩn: tắt `agv-loc` để không có hai bên gửi.
- `Agvmap` / `Agvtag` `stop` chỉ giết tiến trình, systemd chạy lại sau 2 s → dùng `sudo systemctl stop agv-map agv-tag`.
- Sửa mã: `sudo systemctl restart agv-map` (hoặc `agv-tag`, `agv-loc`).
- Log: `journalctl -u agv-loc -f`.

## Trước khi nạp firmware

`Wants=agv-link` nghĩa là mỗi lần một trong ba dịch vụ (re)start, systemd bật luôn `agv-link`, kể cả khi
`flash_usb.sh` đang dừng nó (đường USB **không** tạo khoá `flash.lock`). Dừng cả ba trước, bật lại sau:

```bash
sudo systemctl stop agv-loc agv-map agv-tag
# ... nạp ...
sudo systemctl start agv-loc agv-map agv-tag
```

## Gỡ

```bash
tools/pi_setup/install_web_services.sh --uninstall           # xem trước
tools/pi_setup/install_web_services.sh --uninstall --apply   # disable --now + xoá 3 unit
sudo rm /etc/sudoers.d/agv-loc                               # nếu đã cài sudoers
```
