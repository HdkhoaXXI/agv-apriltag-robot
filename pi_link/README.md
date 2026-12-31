# pi_link — dịch vụ agv-link (UART Pi 4 ↔ ESP32)

Quản lý kết nối UART giữa Pi và ESP32 qua 2 đường, tự chọn đường, ghi log, báo lỗi khi đăng nhập.

| Đường | Thiết bị | Ghi chú |
|---|---|---|
| `usb` | `/dev/serial/by-id/*CP210*` | Ưu tiên. Có cả trên xe cũ và xe mới. |
| `gpio` | **UART4** – GPIO8 TXD (chân header **24**), GPIO9 RXD (chân header **21**), cả hai ở **ALT4**. Tên `/dev/ttyAMA*` **dò tự động** theo of_node `serial@7e201800` (`gpio_dev = auto`) | Chỉ có trên xe mới (module chuyển mức BSS138 → H60 ↔ H50). Cần **`dtoverlay=uart4`** và **TẮT `dtparam=spi=on`**. Dự phòng khi không có USB. |

> **BẢN 5.20 (2026-11-20) – ĐỔI CHÂN.** Đường `gpio` trước đây là `/dev/ttyAMA0` trên GPIO14/15 với
> PI_EN = GPIO23, PI_BOOT = GPIO24. Nay:
>
> | Tín hiệu | Header | BCM | Kênh module | Phía ESP |
> |---|---|---|---|---|
> | Pi TX → ESP RX0 | 24 | **GPIO8** (UART4 TXD4, ALT4) | LV1/HV1 | **R50 nối tắt 0 Ω** → RX0 |
> | ESP TX0 → Pi RX | 21 | **GPIO9** (UART4 RXD4, ALT4) | LV2/HV2 | R51 1 kΩ ← TX0 |
> | PI_EN | 15 | **GPIO22** | LV3/HV3 | **R52 nối tắt 0 Ω** → EN |
> | PI_BOOT | 11 | **GPIO17** | LV4/HV4 | R53 nối tắt 0 Ω → IO0 |
>
> Module **BSS138 4 kênh**: LV = Pi 3V3, HV = ESP 3V3, kéo lên 10 kΩ mỗi phía. Không flow control
> (CTS/RTS = GPIO10/11 không dùng), baud UART giữ **115200**. **Firmware ESP32 KHÔNG đổi.**
> **4 chân cũ GPIO14/15/23/24 bỏ hẳn: để trống, KHÔNG lái** – `gpiomux.SAFE_PINS = {8, 9, 17, 22}` từ chối
> mọi lệnh tới chúng (`config.ini` không nới được). Lý do: ngõ VÀO của **GPIO15 rò ~16 kΩ** và
> **GPIO23 rò ~31 kΩ** xuống GND do back-feed 2026-11-18.
> Chân + cổng khai trong `config.ini` (`pin_uart_tx/rx`, `pin_esp_en/boot`, `gpio_dev`, `gpio_uart_node`).
> **Quy trình đổi + đo kiểm + lệnh thử: `docs/G3_GPIO_UART.md` mục 13.**

ESP32: cổng USB và TX0/RX0 là **cùng UART0**. Chiều ESP→Pi đi được trên cả 2 đường (đường dự phòng chỉ nghe, dùng để biết nó còn sống). Chiều Pi→ESP chỉ đi qua đường đang ACTIVE.

## Cấu trúc

```
pi_link/
├── bin/agvlink              lệnh chính (run | status | log | login-summary | phien)
├── agvlink/
│   ├── daemon.py            chọn đường, heartbeat, đếm lỗi, cắm/rút USB
│   ├── protocol.py          khung $CMD,...*CS (PLAN_AGV_NEW.md §3.2)
│   ├── gpiomux.py           ghi thanh ghi qua /dev/gpiomem (CHỈ GPIO14/15/23/24, đọc lại + log)
│   ├── endpoints.py         Unix socket + PTY cho chương trình khác
│   ├── agvterm.py, termrec.py, lineedit.py   Agvterm: terminal, ghi $CSV + nhật ký phiên
│   ├── agvtest.py                            Agvtest: phép thử chương 5 + hiệu chỉnh camera + kịch bản video
│   ├── phien.py             cờ phiên CHAY_XE / NGHI (máy trạng thái + đọc/ghi ~/agv_link/phien.json)
│   ├── config.py, logutil.py, cli.py
├── config.ini               ngưỡng, chu kỳ, đường dẫn
├── systemd/                 agv-link.service, 90-agv-watchdog.conf
├── shell/60-agvlink.sh      lệnh tắt Agvlink (gốc) / Agvlog / Agvrun / Agvflash
│   ├── recover.py           thang bac tu phuc hoi khi dò PROTO thất bại (reopen → nhấp baud → reset ESP)
├── tools/                   check_usb_reset.py, loopback_test.py, link_stress.py, show_pins.py, diag_coldboot.sh, diag_watch.sh
├── tests/                   python3 -m unittest discover -s tests
├── install_system.sh        cài đặt (sudo), có sao lưu + in diff
└── restore/                 script khôi phục sinh ra mỗi lần cài
```

## Cách dùng

```bash
Agvlink                 # không chạy gì, chỉ in: go Agvlink --help de xem them
Agvlink --help          # tóm tắt + danh sách lệnh con (lấy từ `agvlink --help`)
Agvlink status          # = agvlink status
Agvlink restart         # sudo systemctl restart agv-link -> chờ lên PROTO -> in khối như `Agvlink status`
Agvlink restart -t 40   # chờ tối đa 40 s (mặc định 20 s); quá hạn mà chưa PROTO -> mã thoát khác 0
Agvlink stop            # dừng DỊCH VỤ trên Pi (hỏi y/N nếu ESP đang RUN / PAUSE; -y để bỏ hỏi)
Agvterm                 # công cụ DUY NHẤT gõ lệnh tay tới ESP (mục "Agvterm" bên dưới)
Agvlink log -n 20       # = agvlink log -n 20
Agvlink phien 1         # = agvlink phien --set chay  (phien 0 | nghi tương tự)
Agvlog                  # lệnh phụ = Agvlink log: 40 dòng cuối;  -f theo dõi, -e chỉ lỗi, -n 200
Agvrun                  # lệnh phụ = Agvlink phien: trạng thái + menu [1] chạy xe / [0] nghỉ
agvlink status --json   # chương trình gốc chữ thường vẫn giữ nguyên (script khác đang dùng)
sudo systemctl restart agv-link     # sau khi sửa config.ini (hoặc `Agvlink restart`)
journalctl -u agv-link -f
```

`Agvlink stop` là dừng **dịch vụ trên Pi**, KHÁC lệnh `stop` gõ trong `Agvterm` (lệnh đó dừng
**xe**). Dừng dịch vụ khi xe đang chạy thì xe dừng do watchdog 500 ms và mất kết nối – vì vậy nếu `last_sta_mode`
trong `status.json` là `RUN` hoặc `PAUSE` thì lệnh in cảnh báo và hỏi `y/N` (cờ `-y` bỏ hỏi). Bật lại:
`Agvlink restart`. Cả hai lệnh chỉ đọc `status.json`, không mở cổng serial; nhánh `--help` không chạy gì.
`Agvlink restart` an toàn với ESP đang sống: bản vá E-13 (2026-11-22) không cho daemon reset ESP khi ESP còn trả lời.

### Agvterm — gõ lệnh tay tới ESP32 (bản 1.9.0)

Công cụ **duy nhất**; `Agvlink term` và `Agvrec` đã bỏ (gõ vào chỉ in một dòng nhắc). Chỉ nối `esp.sock`.

| Gõ | Việc |
|---|---|
| `Agvterm [--note "…"] [--pin V] [--no-color]` | mở terminal, ghi `$CSV` + nhật ký phiên |
| `Agvterm lenh` | in lệnh cục bộ + gửi `help` tới firmware (chỉ đọc), không ghi file |
| `Agvterm --help` | trợ giúp, không chạy gì |

Trong terminal: `:help :q :note :pin :show :odo on|off :pwr on|off :pose on|off|tom :info`, `:raw on|off`
(in nguyên mọi khung, không lọc, không tô màu), `turn <độ>`, `raw <LỆNH,tham số>`. Từ đầu không có trong bảng lệnh
thì **không gửi**; lệnh riêng của env thử (`sweep`, `lap`, `pin`, `jog`, `sq`…) gõ `raw <lệnh>`. Ctrl+C / `:q`
**không dừng xe**.

### Agvtest — phép thử chương 5, hiệu chỉnh camera, kịch bản video (thêm 20/12/2026, mở rộng 21/12/2026)

Chạy các phép thử của chương 5 bằng menu, **không phải gõ tay**. Dùng chung mã của `Agvterm`
(`agvterm.noi` / `agvterm.translate`) nên **chỉ nối `esp.sock`**, không mở cổng serial thứ hai và
**không có ô gõ lệnh tự do** — mọi lệnh gửi đi đều nằm trong bảng mục cố định.

| Gõ | Việc |
|---|---|
| `Agvtest` | mở menu (số hoặc ↑ ↓ + Enter) |
| `Agvtest --muc` | in bảng mục + lệnh sẽ gửi, **không nối socket, không gửi gì** |
| `Agvtest --help` | trợ giúp, không chạy gì |

Menu có **ba nhóm**:

**1. Phép thử chương 5** — `0` / `0b` chuẩn bị (`vmax def`, `v 140`, `fix off|on`) · `1` đặt pose ô (2,4) ·
`2` chạy thẳng (2,4) → (9,4) · `3` `vtest floor` (tóm tắt dòng XONG / ĐỀ XUẤT) · `4` an toàn ToF · `5` pin 1S
(`bt crit`) · `6` pin 3S (`mbt crit`) · `7` còi mất Pi (`pl test`) · `8` STOP ngay · `9` lộ trình 4 mốc.

**2. Hiệu chỉnh camera** — mục `C` (21/12/2026). **Xe không chạy.** Công cụ tự lập 6–8 điểm đặt tay (tâm ô +
hướng, mỗi điểm ≥ 2 tag ở 0,6–1,6 m, đủ 4 hướng); mỗi điểm in ⚠ chỗ đặt xe, Enter rồi **đứng yên ghi 5 s**
quan sát tag. Xong thì giải bình phương tối thiểu trên **sai số pose** (trọng số theo cự ly / góc nhìn, mất
mát bền, loại quan sát lệch > 90 mm) ra 6 tham số `camera_extrinsic`, in bảng **cũ | mới | sai số pose
trước/sau** từng điểm. **Chỉ đề xuất ghi `apriltag.yaml` khi RMS sau ≤ 30 mm và ≤ 2°**, và phải gõ `y`; ghi
có sao lưu, chỉ đổi số của 6 dòng, xong nhắc `sudo systemctl restart agv-loc agv-tag`. Chạy với `fix off`,
**trả lại trạng thái fix cũ khi thoát**; từ chối chạy khi xe đang RUN. Lõi: `pi_nav/hieu_chinh_ext.py`
(chọn điểm + phép giải), `pi_nav/ext_table.py` (đường ghi DUY NHẤT của khối `camera_extrinsic:`).

**3. Kịch bản video** — `V0` chuẩn bị (in pin 3S / ToF / phòng, cảnh báo pin < 11,1 V, **đối chiếu mã khung
của xe với bản đồ đang dùng**) · `V1` đặt pose bằng tag (chờ 2 khung `POSE_FIX`, cần `agv-loc` đang chạy) ·
`V2` lộ trình 4 mốc (dừng 2 s + in sai số mỗi mốc) · `V3` an toàn ToF · `V4` cản va chạm (90 mm/s) ·
`V5` quay tại chỗ 90 / −90 / 180° · `V6` về điểm xuất phát. **Mốc và chặng đọc từ bản đồ đang dùng của
pi_map** (diện tích chạy + hình chướng ngại đã vẽ — `pi_map/kich_ban_video.py`), không viết cứng; không đọc
được bản đồ thì chỉ còn `V0`, `V1`.

Mỗi mục **in trước các lệnh sẽ gửi và chờ Enter** (Esc / `q` huỷ); mục nào có xe chạy thì **cảnh báo an toàn
VIẾT HOA kèm ⚠ ở dòng đầu** và in ô phải đặt xe. Chạy xong in một dòng kết quả (đạt / không, sự kiện, pose
lúc dừng, thời gian), hỏi số đo thước, rồi ghi một dòng vào `data/<ngày>/agvtest_<HHMMSS>.csv` — riêng kịch
bản video ghi `data/<ngày>/video_<HHMMSS>.csv` (`gio, muc, lenh, su_kien, x_mm, y_mm, th_do, do_thuoc_mm,
ghi_chu`).

**An toàn:** thoát giữa chừng, Ctrl+C và hết giờ chờ (60 s; riêng `vtest floor` 300 s) → **luôn gửi `stop`**.
`q` ở menu thoát mà **không** dừng xe (giống `:q` của Agvterm). `stop` ở đây **không** phải dừng khẩn cấp —
dừng khẩn cấp vẫn là công tắc pin.

| Loại log | Ai ghi | Đường dẫn |
|---|---|---|
| Người dùng | `Agvterm` | `data/<ngày>/term/term_<HHMMSS>.log` (lệnh gõ + `$ACK/$NAK/$EVT/$LOG`, có giờ) |
| Người dùng | `Agvterm` | `data/<ngày>/term/term_<HHMMSS>.csv` (`$CSV`; khối thứ 2, 3… thêm `_2`, `_3`) |
| Nền | `agv-link` | `~/agv_logs/link.log` (`Agvlog` – chỉ đọc) |
| Nền | `telemetry_log.py` (`Agvtel`, cron) | `~/agv_logs/telemetry.log` |
| Nền | `agv-loc`, `agv-map`, `agv-tag` | `journalctl -u <tên>` (chạy tay: `/tmp/agvmap.log`, `/tmp/agvtag.log`) |

`Agvterm` không ghi vào log nền.

### Nạp code ESP32 (tạm dừng agv-link)

agv-link giữ cổng serial nên esptool không mở được cổng khi dịch vụ đang chạy. Luôn nạp bằng script của firmware, script tự dừng rồi chạy lại dịch vụ:

```bash
cd ~/codes_AGV/ESP32_AGV
tools/flash_usb.sh .pio/build/old_t00_pins     # USB CP2102: sudo systemctl stop agv-link -> esptool -> start (kể cả khi lỗi)
agvlink status                                # phải thấy "PROTO" và có $BOOT mới
```

- Trong lúc nạp, agv-link dừng: client đang nối `esp.sock` bị ngắt, phải nối lại sau khi dịch vụ chạy lại.
- Sau khi nạp firmware mới (`ESP32_AGV/`), chế độ phải là **PROTO** (ESP trả ACK cho `$PING`). Nếu vẫn **RAW**, tức là firmware không chạy giao thức: dừng lại, không thử tiếp. RAW chỉ đúng với firmware cũ.
- Xe mới: `ESP32_AGV/tools/flash_new.sh <env>` (lệnh tắt `Agvflash <env>`) – có cắm USB thì giao cho
  `flash_usb.sh -N`, không có thì nạp qua **cổng UART4** và tự lái **GPIO22 (EN) / GPIO17 (IO0)**. **Đây là
  chương trình DUY NHẤT được lái 2 chân đó lúc NẠP CODE**; từ 2026-11-16 daemon cũng reset được ESP qua 2 chân
  (`esp_reset_gpio = yes`) nhưng **chỉ qua hàm dùng chung `agvlink/esp_boot.py`**. Thử trước: `Agvflash -n <env>`
  (chỉ in trình tự), `Agvflash --reset-only` (chỉ nháy EN). **Baud nạp 115200** (sườn lên qua pull-up
  10 kΩ của module quá chậm cho 460800); cờ `--baud-fast` **đã bỏ 2026-12-09**, cơ chế thang lùi baud
  vẫn giữ (sửa `BAUDS` trong `flash_gpio.py` nếu cần baud khác).
  Trình tự chân: `docs/G3_GPIO_UART.md` mục 9 (trình tự **không đổi** ở bản 5.20) và mục **13** (chân + cổng mới).

### Kết nối từ chương trình khác (AprilTag, điều hướng)

Chỉ mở **một chỗ**, không cần biết đang dùng đường nào:

```python
# Cách 1: Unix socket (khuyên dùng, nhiều chương trình cùng lúc)
import socket
s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
s.connect("/home/<PI_USER>/agv_link/esp.sock")
s.sendall(b"$VEL,12,150,0*74\n")
f = s.makefile("rb")
for line in f: print(line)

# Cách 2: PTY, mở như cổng serial (chỉ 1 chương trình)
import serial
p = serial.Serial("/home/<PI_USER>/agv_link/esp", 115200, timeout=0.1)
```

- ESP→client: từng dòng nguyên vẹn. Client→ESP: gom đủ 1 dòng (`\n`) rồi mới gửi.
- ACK cho PING của agv-link bị lọc, client không nhận.
- **Dải `seq` 60000–65535 dành riêng cho PING của agv-link**; chương trình khác dùng 0–59999 để không trùng (ESP chống lặp theo `seq`).
- Khi không có link UP, dòng client gửi bị bỏ (đếm trong `dropped_tx`).

## Logic chọn đường

1. Có CP2102 → dùng USB, **GPIO8 (TX) → INPUT** (nhả RX0), **GPIO9 (RX) vẫn ALT4** để nghe.
2. Không có USB → **GPIO8/9 → ALT4**, dùng cổng **UART4** (`gpio_dev = auto` tự dò).
3. Thăm dò: gửi `$PING,<seq>*CS` mỗi 200 ms, chờ `$ACK,<seq>,PING` 200 ms.
   - Có ACK → chế độ **PROTO**. Mất 3 ACK liên tiếp → đường hỏng.
   - Firmware cũ (không có giao thức): nhận dòng ASCII hợp lệ trong `raw_alive_s` → **RAW_ALIVE**.
4. Quá `max_errors` lỗi checksum/khung trong `error_window_s` → đường hỏng.
5. Đường hỏng: thăm dò lại sau 2, 4, 8 … tối đa 30 s. Đường ưu tiên (USB) chỉ được lấy lại khi nó đang nhận dữ liệu hợp lệ.
6. Cắm/rút USB: dò mỗi 0,5 s.
7. Mỗi lần khởi động: **GPIO22 (ESP EN), GPIO17 (ESP GPIO0) → INPUT**, giữ pull như `config.txt`
   (`gpio=17,22=ip,pu`). Ngay sau đó, nếu `en_hold_high = yes`: **chân EN → OUTPUT HIGH** và giữ suốt phiên
   **CHAY_XE**; chuyển sang **NGHI** (`Agvrun 0` = người dùng chủ động tắt nguồn ESP) thì **trả chân về
   INPUT + pull-up** – không đẩy 3,3 V vào chân EN của con ESP đang tắt; quay lại CHAY_XE thì lái HIGH lại
   (`Daemon.sync_en_pin()`); khi dừng (bình thường, SIGTERM, hoặc thoát do lỗi – có cả `atexit`) thì **trả về
   INPUT + pull UP**.
   **Cờ này mặc định `no`, và từ bản 5.20 `config.ini` của xe mới cũng `no`**: chân EN nay là **GPIO22 (lành)**
   và module chuyển mức đã kéo lên 10 kΩ ở phía LV. Tính năng **giữ nguyên trong code** để dùng lại nếu bo
   khác bị rò. (Thêm 2026-11-19 cho chân **CŨ** GPIO23: ngõ vào bị **rò ~31 kΩ** xuống GND do back-feed 18/11
   nên để INPUT thì ESP_EN chỉ còn 2,44 V < ngưỡng HIGH ~2,47 V → ESP reset thất thường.)
   Nguyên nhân gốc vẫn là vận hành: **không bao giờ để ESP có điện khi Pi tắt – bật Pi trước, tắt Pi sau.**
8. `gpio_path = auto` (mặc định từ 2026-11-15): chỉ bật khi **dò được cổng UART4** (of_node `serial@7e201800`,
   `agvlink/uartdev.py`) và mở được `/dev/gpiomem`. Khi **chỉ** làm việc với xe cũ có thể đặt
   `gpio_path = off`: agv-link sẽ không bao giờ chạm GPIO8/9. (Bản 5.20 **bỏ** `gpio_uart_on_14_15()` – UART4
   không phải `serial0` nên không dò được qua alias đó nữa.)
9. Lúc khởi động, log một dòng nói rõ đường GPIO **bật/tắt và vì sao** (`gpio_path`, `prefer`, cổng UART4 dò
   được hay không + lý do, và 4 số chân đang dùng).
10. Kiểm **chân UART ở ALT4** (`check_uart_alt0()`, tag log `UART_PIN`, trường `uart_pins` trong `status.json`):
    mỗi lần chọn đường `gpio`, đọc chế độ GPIO8/9. Không ở ALT4 → log
    `gpio: GPIO8 khong o ALT4 - Pi khong phat duoc ...` rồi **tự đặt lại ALT4** qua `/dev/gpiomem` (không cần
    thêm quyền root); đọc lại vẫn sai → báo lỗi. `agvlink status` in dòng
    `Chan UART : GPIO8 alt4 hi | GPIO9 alt4 hi` (không đọc được → `khong doc duoc (can root)`).
    **GPIO8 = `gpio_in`** khi đang dùng **usb** hoặc sau khi **dừng** agv-link là **bình thường** (mục 1;
    daemon cố ý không trả về ALT4 để Pi TXD không lấn `ESP_RX0` lúc còn cắm USB). Lúc `[STOP]` log ghi rõ chế
    độ chân để lại. Xem `docs/G3_GPIO_UART.md` mục 5.3.
11. Chẩn đoán **RX0 bị lấn** (`rx0_contention()` trong `daemon.py`, tag log `RX0_BUSY`, trường `rx0_busy` trong `status.json`): đang dùng đường `gpio`, chưa vào PROTO, **đã** nhận khung `$...*CS` hợp lệ từ ESP, mất ≥ `max_timeouts` ACK liên tiếp, và CP2102 **vẫn cắm** → TXD của CP2102 đang lấn RX0 (mục "Đã biết" 5). Cách xử lý: rút cáp USB. Cảnh báo chỉ ghi 1 lần cho mỗi lần chuyển đường.

### Đề xuất `ExecStopPost` cho unit agv-link (2026-11-19, CHƯA áp dụng)

Daemon đã trả GPIO23 về INPUT + pull-up ở 3 chỗ (`finally` của vòng lặp, `atexit`, nhánh `setup()` lỗi),
nên `systemctl stop` / SIGTERM / ngoại lệ đều nhả chân. Chỗ **duy nhất không nhả** là khi tiến trình bị
**`SIGKILL`** (`kill -9`, `systemctl kill -s KILL`, hoặc watchdog `WatchdogSec=10` giết khi daemon treo):
Python không chạy được `atexit` → GPIO23 **ở lại OUTPUT HIGH** cho tới lần chạy sau.

Chữa bằng một dòng trong `[Service]` của `systemd/agv-link.service` – systemd chạy `ExecStopPost` **kể cả**
khi tiến trình chính bị `kill -9`:

```ini
# 2026-11-19: en_hold_high lai GPIO23 (ESP_EN) OUTPUT HIGH. Bi SIGKILL thi atexit khong chay
# -> tra chan ve INPUT + pull-up o day. Thanh cong hay khong deu khong anh huong ket qua stop.
ExecStopPost=-/usr/bin/python3 -c "import sys; sys.path.insert(0, '/home/<PI_USER>/codes_AGV/pi_link'); from agvlink.gpiomux import GpioMux; m = GpioMux(); m.esp_release(23, pull='up'); m.close()"
```

| Điểm | Lý do |
|---|---|
| Dấu `-` đầu lệnh | lỗi của `ExecStopPost` **không** làm `systemctl stop` báo lỗi (ví dụ chạy trên bo không phải Pi 4 → `GpioMux` từ chối) |
| Chỉ chạm GPIO23 | GPIO24 daemon không bao giờ giữ qua phiên; `esp_release` tự chặn chân khác |
| `pull='up'` | đúng trạng thái `config.txt` `gpio=23,24=ip,pu` lúc Pi khởi động |
| Không cần root | `/dev/gpiomem`, user `<PI_USER>` đã ở nhóm `gpio` |

**Chưa sửa file systemd** (`systemd/agv-link.service` trong repo và bản đã cài ở `/etc/systemd/system/`) –
chờ người dùng duyệt. Sau khi thêm phải `sudo systemctl daemon-reload`.

## Phiên chạy xe: `CHAY_XE` / `NGHI` (2026-11-15)

Mất ESP32 có **hai** nghĩa hoàn toàn khác nhau, cờ phiên để phân biệt – thay cho việc phải
`sudo systemctl stop agv-link` mỗi tối:

| Phiên | Khi mất ESP | Log | Hiển thị |
|---|---|---|---|
| `CHAY_XE` | **giữ nguyên** hành vi cũ: thang phục hồi đầy đủ (reopen → nhấp baud → reset ESP) | `ERROR [PHIEN] MAT KET NOI khi dang CHAY XE - kiem tra UART/nguon`: 1 dòng lúc mất (sau 10 s ân hạn), 1 dòng lúc có lại, tóm tắt 1 dòng / 5 phút nếu vẫn mất | xanh khi PROTO, **đỏ** khi mất |
| `NGHI` | chỉ **thăm dò nhẹ**: mở cổng + `$PING` mỗi `nghi_ping_s` (10 s). **KHÔNG** nhấp baud, **KHÔNG** reset ESP | tối đa 1 dòng khi vào NGHI, 1 dòng khi mất ESP, 1 dòng khi có lại – **không lặp** (đo thực tế: 1 giờ NGHI với ESP tắt = **0 dòng** mới) | vàng `NGHI (ESP tat la binh thuong)` |

Bộ đếm `Up / Down / TO / CS / Khung / RX dòng` vẫn đếm như nhau ở **cả hai** trạng thái.

**Cờ** lưu ở `~/agv_link/phien.json` (`state`, `since`, `by` = `tay|tu_dong`, `ly_do`) → còn giữ sau
reboot. **Thiếu file / file hỏng = `NGHI`** (an toàn: không tự reset ESP, không báo lỗi tràn lan khi
không ai làm việc với xe). Daemon đọc lại file mỗi ~1 s (theo `mtime`, không cần root) và ghi trạng
thái vào `status.json` (khóa `phien`).

**Đổi cờ bằng tay** (ghi file, daemon nhận trong ~1 s – không cần `sudo`, không khởi động lại dịch vụ):

```bash
Agvrun            # hiện trạng thái + menu [1] Bat dau chay xe / [0] Nghi / [Enter] giữ nguyên
Agvrun 1          # = CHAY_XE   (by = tay)
Agvrun 0          # = NGHI      (by = tay)
agvlink phien --json
```

**Tự động** (bật mặc định, `phien_auto` trong `config.ini`), mỗi lần ghi **1 dòng** log:

| Điều kiện | Chuyển |
|---|---|
| `NGHI` mà ESP lên **PROTO** | → `CHAY_XE` (`by = tu_dong`) |
| `CHAY_XE` mà mất ESP liên tục > `auto_nghi_phut` (mặc định **30** phút) | → `NGHI` (`by = tu_dong`, lý do `"mat ESP qua 30 phut - neu khong chu dong tat nguon thi day la LOI"`) |

Giảm log khi NGHI cài ở `logutil.set_nghi_gate()`: chỉ các tag `START STOP TIME_SYNC PHIEN`, hoặc
dòng gọi `event(..., nghi=True)`, mới được ghi. Tham số: `phien_auto`, `auto_nghi_phut`,
`nghi_ping_s` trong `[link]` của `config.ini`.

**Dòng chào khi mở terminal** (`_agvlink_login` → `agvlink login-summary`, dòng đầu tiên):
`Xe: CHAY XE tu 21:40 (tay) | agv-link gpio PROTO` – chỉ đọc file, không chạy thêm tiến trình python.

## Log và báo khi đăng nhập

- `~/agv_logs/link.log`: xoay vòng 1 MB × 5. Mỗi dòng: `ngày giờ.ms LEVEL [TAG] nội dung`. Các tag: `START STOP LINK_UP LINK_DOWN SWITCH USB_IN USB_OUT ERROR ESP_RESET NOLINK RX0_BUSY UART_PIN GPIO CLOCK TIME_SYNC PHIEN`.

### Thời gian (Pi không có RTC)

Lúc boot, đồng hồ hệ thống lấy giờ của lần tắt máy trước, rồi NTP mới nhảy tới giờ thật (có thể lệch hàng giờ). Vì vậy:
- **Mọi khoảng thời gian** (timeout, heartbeat, tốc độ byte, cửa sổ lỗi, thời gian kết nối, độ cũ của `status.json`) đều đo bằng `time.monotonic()`. Giờ hệ thống chỉ dùng để ghi log. Quét ESP32 **không** chờ NTP, nên xe vẫn chạy được khi không có Internet.
- Đồng hồ hệ thống nhảy hơn 60 s → ghi dòng `[CLOCK] Dong ho he thong nhay +X s: <cũ> -> <mới>`.
- Khi chưa đồng bộ (`timedatectl show -p NTPSynchronized`, hỏi mỗi 5 s trong thread riêng), mỗi dòng log có thêm hậu tố `(chua dong bo gio, t+<giây từ lúc boot>s)`. Đồng bộ xong thì ghi một dòng `[TIME_SYNC] Da dong bo gio: <giờ cũ> -> <giờ mới> (lech +X s)`.
- Khi đọc log (`Agvlog`, bản tóm tắt khi đăng nhập), giờ của các dòng "chưa đồng bộ" được cộng thêm độ lệch của dòng `TIME_SYNC` theo sau (trong cùng lần chạy).
- Mốc "đã xem" (`~/.local/state/agvlink/seen` = `<giờ> <monotonic> <boot_id>`): nếu cùng lần boot thì được quy đổi qua đồng hồ đơn điệu. Nhờ vậy, đăng nhập trước khi đồng bộ giờ cũng không làm báo nhầm sự cố cũ.

## Tự phục hồi khi dò PROTO thất bại (sửa 2026-11-14)

**Sự cố:** mỗi lần khởi động nguội (bật Pi, ESP lấy nguồn USB từ Pi), link **không bao giờ** lên PROTO – dò thất bại
lặp lại hàng chục phút; chỉ `systemctl restart agv-link` (hoặc nạp lại code, vì script cũng stop/start dịch vụ) mới
cứu được. Nhấn EN **không** cứu.

**Nguyên nhân gốc** (chẩn đoán 2026-11-14, `tools/diag_coldboot.sh` + `status.json` lúc đang lỗi):

| Bằng chứng | Ý nghĩa |
|---|---|
| `frame_err: 46, rx_lines: 46` (100 % dòng rác), ~1,6 dòng/s thay vì ~25/s, `tx_err: 1` | cổng mất ~94 % byte và kẹt **cả hai chiều** |
| Cùng lúc đó, tiến trình khác mở cùng cổng đọc `$STA/$ODO` **sạch 100 %** | lỗi thuộc **lần open đó (fd/driver cp210x)**, không phải dây, không phải ESP |
| `$STA` của ESP: `err_hex = 0`, `uart_err = 1` suốt ~2 700 PING | firmware bình thường; **PING không tới ESP nguyên vẹn** |
| 1 524 336 byte/5 s khi xả bộ đệm | "cơn dữ liệu dồn dập" (mục "Đã biết" #2) – cùng họ nguyên nhân, ở lần open đầu |

Và lỗi **kéo dài vĩnh viễn** vì `link_down()` cũ chỉ đánh dấu "hỏng" + backoff **trên đúng fd đang mở**: không bao giờ
đóng/mở lại cổng, không bao giờ reset ESP.

**Cách sửa:** thang bậc tự phục hồi (`agvlink/recover.py`, bật sẵn, tham số trong `config.ini`):

| Lần dò thất bại | Hành động |
|---|---|
| 1 | **đóng/mở lại cổng** – fd mới, nạp lại termios + baud |
| 2 | mở lại **+ nhấp baud** 9600 → 115200 (buộc cp210x cấu hình lại cổng) |
| 3 | **hỏi `$GET,<seq>,STA`** rồi chờ trả lời (từ 2026-11-22, việc E-13) – chỉ khi đã hỏi `esp_sta_asks` lần mà vẫn **im lặng tuyệt đối** mới **reset ESP** (xe cũ: nhấp RTS như `esptool hard_reset`; xe mới: PI_EN/GPIO22) rồi mở lại cổng |
| 4, 5, 6 … | quay lại bậc 1 |

Kèm theo:
- `open_delay_s` 2 s: **hoãn lần mở cổng đầu tiên** sau khi phát hiện thiết bị (tránh đúng cửa sổ cp210x chưa ổn định).
- `settle_s` 5 → **2 s**; backoff khi **chưa từng UP** bị kẹp ở `retry_cold_max_s` = 3 s (chỉ leo tới 30 s sau khi đã UP một lần)
  → thường PROTO sau ~4 s, xấu nhất 2 bậc đầu < 15 s. Nếu phải tới bậc 3 thì mất thêm một lần boot ESP (~25 s).
- `garbage_min_lines` 10: thấy 10 dòng rác liên tiếp mà **0 dòng hợp lệ** → vào thang bậc ngay, không chờ hết backoff.
- `err_grace_s` 2 s: ân hạn lỗi sau mỗi lần mở cổng (rác còn lại không tự đánh hỏng đường).
- Mỗi lần dò thất bại, log 48 byte đầu dạng hex + % byte in được → lần sau phân biệt ngay "sai baud" (rác đều) với "cổng kẹt" (im lặng).

**Điều kiện reset ESP** (người dùng chốt 2026-11-14, **siết lại 2026-11-22 – việc E-13**). Bậc 3 chỉ được reset khi
ESP **im lặng thật**; hàng rào theo thứ tự:

| # | Hàng rào | Hành động |
|---|---|---|
| a | Đã từng UP và `$STA` cuối **không** phải `IDLE`/`DONE`/`FAULT` (**kể cả chưa đọc được `$STA` nào**) | **không reset** – log `CAN RESET NHUNG XE DANG RUN/PAUSE – cho nguoi dung` |
| a2 | **Chưa** từng UP nhưng **đã đọc được** `$STA` báo `READY`/`RUN`/`PAUSE` | **không reset** (mới 2026-11-22) |
| b | Đang nhận được **khung hợp lệ bất kỳ** trong `esp_alive_s` (5 s) | **không reset** ở mọi mode – ESP đang sống |
| c | Chưa từng UP và chưa hỏi đủ `esp_sta_asks` (3) lần | mở lại cổng + **hỏi `$GET,<seq>,STA`**, chờ trả lời |
| d | Hỏi đủ số lần mà vẫn không có khung hợp lệ nào | **được reset**, vẫn chịu giới hạn tần suất |

**Vì sao đổi (E-13):** hàng rào cũ viết là `ever_up and last_sta_mode not in (...)`. Sau khi **Pi reboot**, daemon là
tiến trình MỚI nên `ever_up = False` ⇒ vế `and` sai ⇒ bậc 3 **được phép reset ESP đang `PAUSE` giữa đường** ⇒ mất sạch
`path` + `pose` mà ESP vẫn đang giữ. Nay **mọi khung hợp lệ** nhận được đều đặt `ever_up = True` (log `ESP_ALIVE` một
lần) và chặn reset.

Giới hạn tần suất **không đổi**: ≥ 60 s giữa 2 lần (`esp_reset_gap_s`), tối đa 3 lần / 10 phút
(`esp_reset_win_max` / `esp_reset_win_s`), 5 lần mỗi lần chạy dịch vụ (`esp_reset_max`). Sau khi reset, log nhắc
**`loc` về 0, cần gửi `POSE` lại**. Watchdog 500 ms phía ESP và `SETPOINT_TTL_MS` **không đổi**; `$GET,STA` dùng đúng
dải seq riêng của agv-link (60000–65535) nên không chạm dải 0–59999 của chương trình khác.

Trạng thái trong `status.json`: `ever_up`, `last_sta_mode`, `reopens`, `link_resets`, `fail_streak` của từng đường, và
(từ 2026-11-22) **`sta_asks`** + **`esp_alive`**.

### Phía ESP (firmware, cùng ngày)

- `LineReader`: `'$'` **bắt đầu lại dòng** → khung `$PING` dính đuôi rác vẫn hợp lệ (checksum vẫn kiểm tra như cũ)
  ⇒ ESP trả lời PING ở mọi trạng thái. Test: `test_protocol / test_line_reader_garbage_prefix`.
- `linkInit()`: xả bộ đệm RX 50 ms sau `Serial.begin` (chân RX0 nổi lúc lên nguồn).
- Lệnh **`CLR`** đã hiện thực: xoá `err_hex` + `uart_err` mà **không** phải reset ESP.

### Hai công cụ chẩn đoán

```bash
pi_link/tools/diag_watch.sh [n]        # AN TOÀN mọi lúc: chỉ đọc status.json + stty + log (không mở cổng)
sudo -v && pi_link/tools/diag_coldboot.sh   # DỪNG agv-link, đọc thô 2 baud, 10 PING, reset RTS, chạy lại dịch vụ
```

### Xem trạng thái 4 chân: `tools/show_pins.py` (CHỈ ĐỌC, 2026-11-20)

Mở `/dev/gpiomem` bằng `O_RDONLY` + `PROT_READ` nên **không thể lái chân**; không cần sudo, không dừng
agv-link. Dùng trước mỗi lần `Agvflash`:

```bash
pi_link/tools/show_pins.py            # một lần
pi_link/tools/show_pins.py --watch 1  # mỗi giây
```

Bình thường (agv-link chạy đường gpio): `GPIO8/9 = ALT4`, `GPIO17/22 = INPUT pull=UP`, **MỨC = 1**.
Cột **MỨC** là `GPLEV` = mức ở **chân thật**, không phải chốt ra — xem `docs/G3_GPIO_UART.md` mục 13.15.

### Thử tải đường liên kết: `tools/link_stress.py` (2026-11-20)

Chạy **qua `~/agv_link/esp.sock`** (không mở cổng thô, không dừng agv-link, không sudo), chỉ gửi
`$PING,<seq>` — lệnh vô hại, firmware chỉ trả `$ACK,<seq>,PING`; PING **không** qua chống lặp `seq`
của firmware nên gửi nhanh bao nhiêu cũng được ACK từng khung. Dùng `seq` 0–59999 (dải 60000+ là của
agv-link). Đo: gửi/ACK/mất, RTT min/avg/p50/p99/max, NAK, dòng sai khung; so bộ đếm **TO / CS / Khung**
của `agvlink status` trước–sau; từ chối chạy nếu link không `UP/PROTO`.

Trần lý thuyết 115200 8N1 (11 520 B/s mỗi chiều, full duplex): `$PING,59999*CS\n` = 15 B, khung trả
`$ACK,59999,PING*CS\n` = 19 B → chiều **ESP → Pi** nghẽn trước: **≈ 601 PING/s** (đã trừ nhịp PING
5 Hz của agv-link). `--rate` vượt trần bị từ chối (trừ `--force`). Xem `tools/link_stress.py --max-hz`.

```bash
pi_link/tools/link_stress.py --help
pi_link/tools/link_stress.py --max-hz                     # chỉ in trần, không nối socket
pi_link/tools/link_stress.py --rate 20  --duration 60     # bậc 1
pi_link/tools/link_stress.py --rate 100 --duration 60     # bậc 2
pi_link/tools/link_stress.py --rate 450 --duration 60     # bậc 3 (~75 % trần)
```

Tiêu chí đạt: **mất = 0**, bộ đếm CS/Khung/TO **không tăng**, **RTT p99 < 20 ms** (mã thoát 0 = đạt).
Test: `tests/test_link_stress.py` (socket mô phỏng, không cần agv-link).

### Rủi ro khi lắp xe mới (header H50) – ĐÃ XỬ LÝ 2026-11-16 bằng `config.txt`

> **Chốt 2026-11-16 (bổ sung):** daemon **không được đổi pull** GPIO23/24. `float_boot_pins()` chỉ bảo đảm
> chân ở INPUT (trước đây kéo pull về NONE → dòng `pull UP -> NONE` trong `link.log`, làm mất pull-up giữ
> ESP_EN / ESP_IO0 lên 3V3). `esp_boot_session()` nhả chân về **INPUT + pull UP** đúng trạng thái `config.txt`.
> Chỉ `ESP32_AGV/tools/flash_gpio.py` (và đường reset của daemon khi `esp_reset_gpio = yes`) được đổi pull.
>
> **Chốt 2026-11-16 (sự cố 10:23 – nạp xong ESP im hoàn toàn):** trình tự reset nay nằm ở
> `agvlink/esp_boot.py` và **dùng chung** cho `flash_gpio.py` + daemon: GPIO24 (IO0) **lái OUTPUT HIGH**
> → GPIO23 (EN) LOW ≥ 100 ms → nhả EN → giữ IO0 HIGH thêm 300 ms → nhả IO0. Chi tiết:
> `docs/G3_GPIO_UART.md` mục 10. Test: `tests/test_gpiomux.py` lớp `TestFloatBootPins`.
>
> **Chốt 2026-11-28 (chân EN ở TRẠNG THÁI BIÊN):** thứ tự chân **không đổi**, chỉ đổi ĐỘ DÀI xung và
> cách kết luận. Cùng một xung 100 ms cho hai kết quả trái ngược trong cùng ngày (10:51 đạt, 15:13
> không), xung ≥ 2 s thì luôn ăn ⇒ **hai thang xung RIÊNG**, mỗi đường một thang, cả hai bắt đầu từ
> **2000 ms**: `esp_boot.EN_PULSE_NAP_STEPS_MS` và `EN_PULSE_RESET_STEPS_MS` = `(2000, 3000, 5000)`.
> Tên cũ `EN_PULSE_S` / `EN_PULSE_DL_S` / `EN_PULSE_STEPS_S` giữ làm **bút danh** trỏ vào thang mới.
> **Đường nạp không còn đoán độ dài**: mỗi bậc chạy một lệnh esptool **đọc nhẹ** (`read_mac`) để xác
> nhận ESP đã vào DOWNLOAD, chỉ khi đó mới `write_flash`; hết thang → `rc = 5`, **không ghi gì**.
> Bậc nào ăn được nhớ vào `~/agv_link/en_pulse_last.json` (`esp_boot.save_last_pulse_ms`), lần sau bỏ
> các bậc ngắn hơn. Cờ CLI: `--en-pulse-nap MS` / `--en-pulse-reset MS` / `--en-pulse MS` (ép cả hai).
> Phân tích phần cứng — kể cả việc **lời giải thích "RC chậm" của bản 1.1.0 là SAI** và 3 giả thuyết
> còn lại: `docs/G3_GPIO_UART.md` mục **13.16**.
>
> **Chốt 2026-11-28, 22:00 (hạng mục E) – "≥ 2 s thì luôn ăn" CŨNG SAI:** bậc 2000 **và** 3000 ms đều ra
> `Invalid head of packet (0x24)`, bậc 5000 ms chỉ đạt **nhờ người dùng nhấn nút EN bằng tay**; đường
> reset cuối đạt tự động ở 3000 ms. Bốn thay đổi (chỉ phía Pi):
> **(E1)** `agvlink/uartbusy.py` – quét `/proc/*/fd` xem **ai giữ cổng UART**, in **PID + tên**; kiểm
> **trước khi chạm chân**, trước `read_mac` và trước `write_flash`; `agv-link` thì script tự dừng,
> tiến trình **khác** ⇒ **dừng** (`rc = 6`), **không bao giờ tự `kill`** (không cần `sudo`; `/proc` của
> user khác không soi được thì nói rõ, không báo "sạch").
> **(E2)** phân loại byte đầu của `read_mac`: `0x24` = `'$'` ⇒ **ESP đang chạy app** (xung EN không
> reset được), khác hẳn **im lặng** (nghi UART / nguồn / dây) và **byte lạ** (nghi nhiễu / cắm cả USB).
> **(E3)** `--en-manual` (và **tự chuyển sang** khi hết thang – từ 20/12/2026 luôn luôn, không còn hỏi
> `stdin` có phải tty): Pi giữ `IO0` LOW, đưa **chân EN của Pi về INPUT** (bấm nút EN an toàn – lái HIGH
> mà bấm nút là chập chân Pi xuống GND), **theo dõi UART tối đa 60 s để tự biết nút EN đã được bấm**
> (`cho_bam_en`: banner bootloader ⇒ nạp tiếp; đường reset cuối `$BOOT` / `rst:0x..` ⇒ đã về app; hết
> giờ ⇒ báo lỗi, `rc ≠ 0`, **không treo**), rồi `read_mac`. **Không còn chỗ chờ Enter nào** trong trình
> tự nạp. Bậc ăn bằng **tay** ghi `"manual"` chứ không ghi số ms ⇒ lần sau vẫn leo thang từ đầu
> (`esp_boot.MANUAL`) – đúng vậy cho cả `"reset"`.
> **(E4)** dòng **tổng kết** cuối mỗi lần nạp: UART, bậc nào, tay hay tự động, thời gian, `rc`.
> Test: `tests/test_uartbusy.py` (10 bài, `/proc` giả) + 24 bài trong `tests/test_flash_gpio.py`.
>
> **Chốt 2026-11-28 (hạng mục G) – KHOÁ NẠP `~/agv_link/flash.lock`** (`agvlink/flashlock.py`):
> `Agvflash` tạo khoá (JSON: `pid`, `t`, `luc`, `env`, `duong`, `may`, `lenh`) **trước khi dừng
> agv-link và trước khi chạm chân nào**, xoá ở **mọi** nhánh kết thúc (`try/finally` + bộ bắt
> SIGTERM / SIGINT / SIGHUP — xoá khoá, trả lại bộ bắt cũ, rồi **gửi lại chính tín hiệu đó** nên tiến
> trình vẫn chết đúng cách). Ghi **nguyên tử** bằng `os.link` (link thất bại nếu đích đã có ⇒ hai
> `Agvflash` song song thì một cái bị từ chối, `rc = 7`, có PID + giờ của lần đang chạy).
> **Khoá mồ côi** (PID chết hoặc quá `STALE_S` = 15 phút) được tự dọn — vì mất điện giữa lần nạp sẽ
> để lại khoá vĩnh viễn và treo agv-link.
> **Phía chờ:** `Daemon.flash_dang_nap()` chặn `open_port()` (log `DANG NAP - cho`, in lại mỗi 10 s,
> không spam mỗi vòng); `flashlock.cho_het_nap()` được gọi **trước `connect`** trong `agvterm.py`,
> `telemetry_log.py`, `localize.py`, `link_stress.py` — chờ, **không** báo lỗi đỏ,
> **không** gửi byte nào xuống ESP. `pi_map` không cần: nó CHỈ NGHE và socket không tồn tại khi
> agv-link đang dừng.
> Khoá là lớp **NGĂN**, `uartbusy` (E1) là lớp **PHÁT HIỆN**: khoá ngăn người tử tế, E1 phát hiện
> người không đọc khoá (ví dụ `cat /dev/ttyAMA1`). Hai lớp **không** thay nhau.
> Test: `tests/test_flashlock.py` (27 bài, gồm quét mã khẳng định mọi client đều chờ khoá trước khi
> `connect`), `TestGKhoaNap` trong `tests/test_flash_gpio.py` (13 bài: xoá khoá ở mọi nhánh kể cả
> SIGTERM / Ctrl+C, nạp song song bị từ chối, thứ tự khoá-trước-khi-dừng-dịch-vụ), `TestKhoaNap`
> trong `tests/test_daemon_recover.py` (6 bài).
>
> **Chốt 2026-11-19 (GPIO23 bị rò – chữa phần mềm):** từ nay `gpiomux.esp_drive_high()` nhận **cả chân 23**.
> Với `en_hold_high = yes` (**mặc định trong code là `no`**; chỉ `config.ini` của xe mới đang bị rò đặt `yes`)
> bước "nhả EN" của trình tự reset đổi thành **EN → OUTPUT HIGH**
> (thứ tự các bước y nguyên), và hết phiên nạp thì `flash_gpio.py` **giữ** GPIO23 OUTPUT HIGH để agv-link
> tiếp quản. Số đo 19/11 (cáp H60 rút): ngõ vào GPIO23 rò ~31 kΩ, tầng ra tốt (HIGH 3,30 V / LOW 0,04 V),
> để INPUT thì EN = 2,44 V < VIH ~2,47 V. GPIO15 (RX) cũng rò ~16 kΩ nhưng ESP lái qua 1 kΩ vẫn ~3,1 V
> > VIH 2,31 V → **chưa sửa**. **Nguyên nhân gốc là vận hành: không bao giờ để ESP có điện khi Pi tắt –
> bật Pi trước, tắt Pi sau.** Test: `tests/test_gpiomux.py`, `tests/test_esp_boot.py`,
> `tests/test_flash_gpio.py`.

> **Chốt 2026-11-16:** người dùng đã thêm `[all]` + `gpio=23,24=ip,pu` vào `/boot/firmware/config.txt`
> (phương án 1 dưới đây) → hết cửa sổ pull-DOWN ~16 s, sau reboot link tự lên PROTO, không phải nhấn EN.
> Đo: Pi tắt mềm (còn cắm nguồn) → ESP_EN = 2,8 V, ESP vẫn chạy. **Pi mất nguồn hẳn: chưa đo.**
> Chi tiết: `docs/BRINGUP_NEW_PCB.md` mục G4.

Phân tích gốc: lúc boot, BCM2711 để GPIO23/24 ở **pull DOWN, lev = 0**; trên xe mới hai chân này là PI_EN → ESP_EN và
PI_BOOT → ESP_IO0 qua điện trở 1 k, nên **ESP có thể bị giữ reset (và IO0 thấp = nguy cơ vào download mode)** cho tới
khi daemon thả chân (`float_boot_pins`, ~16 s sau boot). Đề xuất giảm rủi ro, theo thứ tự ưu tiên:

1. `/boot/firmware/config.txt`: `gpio=23,24=ip,pu` (thả nổi + pull-up ngay trong bootloader) – cần người dùng duyệt vì sửa file boot.
2. Hoặc `dtoverlay=gpio-poweroff`/`gpio-hog` không phù hợp; thay vào đó cho `agv-link.service` chạy sớm hơn
   (`DefaultDependencies=no` + `Before=basic.target`) để thả chân sớm.
3. Hoặc phần cứng: thêm điện trở kéo lên 10 k từ ESP_EN và ESP_IO0 lên 3V3 ngay trên PCB (1 k của Pi không thắng được
   nếu Pi chỉ pull-down ~50 k) – cách chắc chắn nhất, không phụ thuộc phần mềm.

**Cập nhật 2026-11-16:** `esp_reset_gpio = **yes**` trong `config.ini` (xe mới). Nấc reset chỉ chạy khi
phiên = **CHAY_XE** (NGHI → chỉ mở lại cổng), và bị giới hạn **≥ `esp_reset_gap_s` = 60 s/lần**,
**≤ `esp_reset_win_max` = 3 lần / `esp_reset_win_s` = 600 s**, **≤ `esp_reset_max` = 5 lần/lần chạy daemon**.
Sau mỗi lần tự reset, daemon **không bỏ trắng** 2 s đầu: giữ ≤ 1 KiB byte khởi động rồi ghi một dòng
`ESP_RESET` có kết luận (`FIRMWARE` / `ROM_FLASH` / `DOWNLOAD` / `IM_LANG`) + tóm tắt dòng `rst:`/`boot:`/`$BOOT`
(mức ERROR nếu DOWNLOAD / im lặng). Code + test: `tests/test_esp_boot.py`. **Chưa chạy thật trên phần cứng.**

Lịch sử: trước 2026-11-16 đường reset qua GPIO **chỉ có code + unit test**, `esp_reset_gpio = no`; chỉ bật sau khi thử
trên phần cứng thật.

### Giai đoạn ổn định sau khi mở cổng

ESP khởi động cùng Pi nên lúc boot, USB đổ dữ liệu rác. Trong `settle_s` (mặc định **2 s** từ 2026-11-14, trước là 5 s; đặt trong `config.ini`) sau mỗi lần mở cổng hoặc phát hiện USB mới:
- Xả bộ đệm (`reset_input_buffer`), bỏ hết dữ liệu nhận được.
- Không tính lỗi, không ghi `LINK_DOWN`/`ERROR`, chưa chọn đường này.

Cổng được đặt raw, tắt echo (tương đương `stty raw -echo`) ngay sau khi mở, và đọc lại để xác nhận (`raw, -echo: ok` trong log).
- Mỗi terminal tương tác mới (SSH/MobaXterm/VS Code) in tóm tắt lỗi và các lần chuyển đường kể từ lần đăng nhập trước, sau danh sách Helpsc. Mốc đã xem lưu ở `~/.local/state/agvlink/seen`. Không có gì mới thì chỉ in 1 dòng, ví dụ `agv-link OK (usb, PROTO)` (firmware mới) hoặc `agv-link OK (usb, RAW)` (firmware cũ).

## Khôi phục khi hỏng

`install_system.sh` sao lưu từng file thành `<file>.bak_<ngày giờ>` và sinh `restore/restore_<ngày giờ>.sh`.

**Pi vẫn lên được (SSH được):**
```bash
sudo bash ~/codes_AGV/pi_link/restore/restore_<ngày giờ>.sh && sudo reboot
```

**Pi không lên:** tháo SSD, cắm vào máy khác qua USB. Phân vùng FAT `system-boot` đọc được trên cả Windows. Trong thư mục gốc của nó:
```bash
# Linux (thay đường dẫn mount cho đúng)
cp /media/$USER/system-boot/config.txt.bak_<ngày giờ>  /media/$USER/system-boot/config.txt
cp /media/$USER/system-boot/cmdline.txt.bak_<ngày giờ> /media/$USER/system-boot/cmdline.txt
```
Trên Windows: xoá `config.txt` và `cmdline.txt`, rồi copy hai file `.bak_<ngày giờ>` và đổi tên lại. Chú ý `cmdline.txt` phải là **một dòng**.

Nếu watchdog làm Pi reset liên tục: xoá `/etc/systemd/system.conf.d/90-agv-watchdog.conf` (trên phân vùng `writable`).

## Đã biết

1. **Mở cổng USB kiểu "chuẩn" vẫn reset ESP32.** Tạo `Serial()` chưa mở, đặt `dtr=False, rts=False` rồi `open()`, có cả `stty -hupcl`: đo được **2/3 và 5/5 lần ESP reset** (`rst:0x1 (POWERON_RESET)`).
   - Nguyên nhân: lúc open, kernel bật cả DTR và RTS (cả hai cùng bật thì mạch auto-reset không tác động). Sau đó pyserial xoá DTR rồi mới xoá RTS bằng hai ioctl riêng, nên có một khoảnh khắc DTR=0, RTS=1 và EN bị kéo xuống.
   - Cách agv-link dùng: `open()` để cả hai đang bật, rồi xoá **cả hai cùng lúc** bằng một ioctl `TIOCMBIC`. Đo được **0/8 lần reset**.
   - Kiểm tra lại: `python3 tools/check_usb_reset.py --method clr` (hoặc `--method std` để so sánh).
2. **Cơn dữ liệu "dồn dập" trên ttyUSB0.** Thỉnh thoảng, ở lần mở cổng đầu tiên của một tiến trình mới, `read()` trả về liên tục khoảng 670 KB/s dòng `abc…` hợp lệ. Mức này vượt xa giới hạn vật lý của 115200 baud (~11,5 KB/s), nên không phải dữ liệu thật từ dây. Dữ liệu trong cơn này là các dòng hợp lệ lặp lại.
   - Không thấy hiện tượng này khi đọc bằng `cat`, cũng không thấy ở lần mở thứ hai trong cùng tiến trình.
   - Chưa tìm ra nguyên nhân (driver cp210x / xHCI VL805 / bo CP2102 nhái?). Theo giới hạn thời gian đã thống nhất, tôi dừng điều tra ở đây.
   - Lúc boot, hiện tượng này trùng với lúc ESP khởi động cùng Pi, và được bỏ qua trong giai đoạn ổn định (xem trên).
   - **2026-11-14**: cùng họ nguyên nhân với sự cố khởi động nguội (xem "Tự phục hồi"): sau cơn này cổng có thể kẹt
     hẳn (mất ~94 % byte, 100 % dòng rác, cả chiều ghi timeout) cho tới khi fd bị đóng/mở lại. Thang bậc tự phục hồi
     xử lý được cả hai biểu hiện, nên không cần tìm tiếp nguyên nhân trong driver.
   - Nếu xảy ra **sau** giai đoạn ổn định: vượt 1,5 × baud/10 byte/s thì log `ERROR`, báo link down, đóng/mở lại cổng (có giai đoạn ổn định mới) và đếm 1 lỗi khung.
3. **Firmware cũ `abc…` chỉ in 1 dòng / 2 s**, nên `raw_alive_s` mặc định là 2,5 s chứ không phải 1 s. Với firmware mới (`$STA` 5 Hz, ở chế độ PROTO) có thể đặt lại 1.0 (firmware thử `old_t00_pins`/`old_t01_i2c` chưa gửi `$STA`, nên giữ 2,5).
4. Số serial của CP2102 là `0001`, chung cho hầu hết bo, nên agv-link dò theo mẫu `*CP210*`. Đừng cắm 2 bo CP2102 cùng lúc.
5. Khi USB đang cắm và CP2102 đang cấp nguồn, chân TXD của CP2102 lái trực tiếp RX0. Vì vậy Pi→ESP qua GPIO (đi qua điện trở 1k) **không thắng được** CP2102. Chuyển sang GPIO khi USB vẫn cắm chỉ có tác dụng ở chiều ESP→Pi. Vì thế `prefer = usb`: còn cáp USB thì dùng USB, `gpio` chỉ nghe. Nếu rơi vào tình trạng này agv-link ghi `RX0_BUSY` và `agvlink status` in dòng CẢNH BÁO (xem "Logic chọn đường" 10).
6. Watchdog phía ESP thống nhất 500 ms ở mọi chế độ (`CMD_WATCHDOG_MS`), heartbeat Pi 200 ms. Ngoài ra lệnh `VEL`/`WHL`/`PWM` tự về 0 nếu không được gửi lại trong 500 ms (`SETPOINT_TTL_MS`) – vì `$PING` của agv-link không chứng minh chương trình điều hướng còn sống (PLAN_AGV_NEW.md §2.3).
