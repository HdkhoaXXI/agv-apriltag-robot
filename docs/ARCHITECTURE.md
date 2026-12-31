# Kiến trúc hệ thống codes_AGV

Trạng thái: 2026-11-21, PLAN bản 5.20. File này mô tả hệ thống **đang có trong code**.
Code khác file này → code đúng, sửa file này.

> Kiến trúc **đích** đã đổi (PLAN bản 5.17, chốt 2026-11-16: odometry / định vị / lập đường / bám đường lên Pi theo
> phương án B), nhưng **code chưa đổi** – mọi mô tả dưới đây là hệ thống đang chạy (điều hướng trên ESP32).
> Firmware không đổi từ 2026-11-16; thay đổi 11-17 / 11-18 nằm ở `pi_nav/`, `pi_map/`, `docs/`.

## 1. Sơ đồ khối

```mermaid
flowchart LR
  subgraph XE["Xe (ESP32, firmware ESP32_AGV)"]
    ENC["Encoder 2 bánh<br/>PCNT 4x, poll 5 ms"] --> ODO["odometry.cpp<br/>odomTick 20 ms"]
    IMU["MPU6050 gyro Z<br/>ZUPT + bias"] --> ODO
    ODO --> NAV["nav.cpp<br/>IDLE/READY/RUN/PAUSE/DONE"]
    NAV --> FOL["follower<br/>quay tại chỗ → đi thẳng"]
    FOL --> SPD["speed_ctrl<br/>PID RPM 20 ms"]
    SPD --> MOT["motor.cpp<br/>MCPWM → L298N"]
    CMD["commands.cpp<br/>kiểm dạng, chống lặp"] --> NAV
    FIX["pose_fix_core<br/>cổng POSE"] --> ODO
    NAV --> FIX
    UART["uart_link + protocol<br/>khung $...*CS"] <--> CMD
    NAV --> UART
  end
  subgraph PI["Raspberry Pi 4"]
    LINK["agv-link (systemd)<br/>giữ cổng serial, PING 200 ms"]
    SOCK(["~/agv_link/esp.sock<br/>+ PTY ~/agv_link/esp"])
    PNAV["pi_nav/localize.py<br/>AprilTag → POSE"]
    REC["Agvterm (pi_link/agvlink)<br/>gõ lệnh + ghi $CSV"]
    CAM["camlive (systemd, ngoài repo)<br/>640×480, :8081"]
    TAGV["pi_nav/tagview (:8083)<br/>chẩn đoán tag, tiêu chuẩn ảnh,<br/>hiệu chuẩn extrinsic 3 cách – KHÔNG gửi gì"]
    PMAP["pi_map (:8082)<br/>bản đồ web, xe chạy LIVE<br/>đọc: chỉ nghe · ghi: esp_ctl"]
    LINK <--> SOCK
    SOCK <--> PNAV
    SOCK <--> REC
    CAM -->|/snapshot.jpg| PNAV
    CAM -->|/stream.mjpg| TAGV
    LINK -.->|status.json + phien.json| PMAP
    PMAP -.->|"Pha 2 (code 03/12, có lộ trình):<br/>GOTO / GO / PAUSE / STOP / TURN"| SOCK
    SOCK -.->|chỉ đọc khung| PMAP
    TAGV --> V4L2[("data/v4l2/*.json<br/>(gitignore)")]
    TAGV --> POSEC[("data/&lt;ngày&gt;/pose_*.csv")]
  end
  UART <-->|"UART0 115200<br/>USB CP2102 / UART4 (Pi-GPIO8,9)"| LINK
  REC --> DATA[("data/<ngày>/*.csv")]
```

## 2. Các khối

| Khối | Nội dung | Điểm vào |
|---|---|---|
| `ESP32_AGV/` | Project PlatformIO duy nhất cho 2 xe. `include/board_old.h` / `board_new.h` = phần cứng; `config.h` = hằng số thuật toán; `*_core.h` = logic thuần C++ (test trên PC) | `src/hwtest/tNN_*.cpp` (mỗi bước 1 env); `src/main.cpp` (env `old_agv` / `new_agv` – **mới là khung, chỉ trả `PING`**) |
| `pi_link/` | Dịch vụ `agv-link`: tiến trình DUY NHẤT mở cổng serial; thăm dò PROTO / RAW, heartbeat, chuyển đường USB ↔ GPIO, cờ phiên `CHAY_XE`/`NGHI` (`agvlink/phien.py`), ghi `~/agv_logs/link.log` | `agvlink run` (systemd), `agvlink status` / `term` / `phien` |
| `pi_nav/` | Định vị AprilTag: camlive → khử méo → detect `tag36h11` → pose xe → lọc → `$POSE`. Hiệu chuẩn extrinsic (bước 9) từ 2026-11-19: mẫu "tâm tag ở ĐIỂM CHÍNH (cx, cy)" trên trang :8083 → `tools/cam_center_summary.py` (cách cũ `--fit` gần suy biến, giữ để tham khảo) | `localize.py` (`--dry` mặc định, `--send` mới gửi), `check_pose.py` (`--points`, `--fit`), `plan_calib_poses.py` (6 điểm, `--html`), `tools/cam_center_summary.py` (chỉ đọc) |
| `analysis/` | Công cụ đo: `plot_speed.py`, `plot_move.py`, `seg_check.py` | – |
| `data/` | CSV + PNG + .md đo được (có commit) | – |
| `docs/` | file này, ghi chú phát hành `releases/` | – |
| `pi_nav/tagview/` | Chẩn đoán AprilTag (Flask, cổng 8083): MJPEG camlive `/stream.mjpg` → `Localizer` (cùng bộ lọc) → overlay nhận / loại + lý do, phơi sáng, bảng tiêu chuẩn ảnh + gợi ý, lịch sử v4l2 CHỈ ĐỌC (`data/v4l2/`), chế độ Thủ công / Agent tự chỉnh + tự chỉnh V4L2 cho AprilTag (`che_do.py`, `tu_chinh.py`), vị trí camera, dấu thập ĐIỂM CHÍNH (cx, cy) + lệch dx/dy của tâm tag và nút **Ghi mẫu** (`data/<ngày>/cam_center_*.csv`, `cam_center.py`), phiên hiệu chuẩn 6 điểm + fit (gọi lại `check_pose.py`, ghi `data/<ngày>/pose_*.csv`, huỷ phiên = đổi tên `bo_pose_*` không xoá, fit bỏ qua `bo_`, không ghi yaml), sơ đồ phòng zoom 0.5–40× / kéo / bước lưới 250–25–2,5 mm; chỉ xử lý khi có người xem, không gửi gì cho ESP | `app.py`, `Agvtag start` |
| `pi_map/` | Bản đồ web AGV (Flask, cổng 8082): hiện bản đồ + lưới + tag + xe, vẽ vật cản, quản lý bản đồ người dùng (`~/agv_maps/`), khoá theo `phien.json`. **Xe chạy LIVE (2026-11-22)**: nối `esp.sock`, lớp đọc **chỉ nghe** (`esp_listen.py` – `_ReadOnlySock` giữ fd thô, không hàm ghi; `shutdown(SHUT_WR)` đã gỡ 2026-11-23). **Pha 2 điều khiển (`GOTO`/`GO`/`PAUSE`/`STOP`) có code 2026-12-03, chưa chạy trên xe thật**: `esp_ctl.py` (ghi) + `ctl_watch.py` (nhịp sống) + `ctl_lotrinh.py` (lộ trình, lặp 2…10 vòng, web 1.4.0) + `ctl_csv.py` (CSV mỗi lượt), `/api/ctl/*` (PLAN 3.8), khung `$ODO`/`$STA`/`$EVT`/`$CSV,NAV`/`$CSV,META`/`$PWR` → `esp_frames.py` → `live_state.py` → **SSE 5 Hz** `/api/live/stream`; nón camera + tag dự đoán tái dùng `localize.predict`; `Agvmap sim` dùng `sim_source.py` | `app.py`, `Agvmap start`, `Agvmap sim` |
| `ESP32_AGV_old/` | Code cũ, CHỈ ĐỌC (golden test) | – |

> **26/12/2026:** tagview có mục "Hiệu chuẩn extrinsic" 3 cách (`pi_nav/giai_ext.py`, `tagview/hieu_chuan.py`, `tagview/ext_web.py`); được ghi khối `camera_extrinsic` của `apriltag.yaml` qua `ext_table.py` khi người dùng bấm.
>
> **Ghi chú 03/12/2026:** lần chốt extrinsic 03/12 **đi tắt vì hết thời gian** (trung bình 3 mẫu ở cột "tag N" của tagview, không phải quy trình Ghi mẫu). Quy trình KHÔNG đổi; **cần chạy lại đủ quy trình khi có điều kiện**. Số `--x-fixed 0.137` / `--z-fixed 0.285` trong lệnh mẫu và `EXT_X_M` của `cam_center_summary.py` là số cũ của 21/11 – đừng chép đè lên yaml.

Service systemd trên Pi:

| Service | Nguồn | Việc |
|---|---|---|
| `agv-link.service` | `pi_link/systemd/` | UART Pi ↔ ESP32; `WatchdogSec=10`, `Restart=always` |
| `camlive.service` | `pi_cam/` (chạy qua liên kết `~/live_camera_codes`) | Phát ảnh camera qua HTTP `127.0.0.1:8081`; pi_nav chỉ đọc `/snapshot.jpg`, tagview đọc `/stream.mjpg`; không có giao diện riêng (`/` → AGV Live :8083, Pi 2.2.0); Tắt camera / đổi độ phân giải / hiệu chuẩn khoá khi xe chạy |
| `agv-tag.service` (tự chạy khi khởi động, duyệt 03/12, đã cài, đang chạy (sửa 03/12/2026, căn cứ `systemctl`: enabled + active)) | `pi_nav/tagview/systemd/` | Trang chẩn đoán tag :8083; nghỉ khi không ai xem |
| `agv-map.service` (như trên) | `pi_map/systemd/` | Bản đồ web :8082, có đường điều khiển xe |
| `agv-loc.service` (như trên) | `pi_nav/systemd/` | Bọc `localize.py --send`; tagview chỉ được `start`, tắt bằng terminal. Cài: `tools/pi_setup/install_web_services.sh` |
| `camera-init.service` | ngoài repo | Khoá cấu hình IMX219 RAW8 640×480 lúc khởi động |
| watchdog phần cứng | `pi_link/systemd/90-agv-watchdog.conf` | `RuntimeWatchdogSec=10s` – Pi treo thì tự reset |

## 3. Firmware: tầng và vòng lặp

Vòng lặp (env `t08`, task loop duy nhất): `linkPoll()` (đọc UART → `cmdHandle`) → `speedCtrlTick()` mỗi 20 ms (đọc
encoder, PID, ra PWM) → `odomTick()` → `navTick()` (an toàn → follower → setpoint RPM → telemetry).

| Tầng | File | Việc | Test native |
|---|---|---|---|
| Giao thức | `protocol.cpp/.h`, `uart_link.cpp`, `commands.cpp` | Khung `$...*CS`, bảng lệnh, chống lặp `seq`; `uart_link.cpp` là file DUY NHẤT dùng `Serial` | `test_protocol` |
| Điều hướng | `nav.cpp`, `pose_fix_core.h` | Máy trạng thái, lệnh `STOP/PAUSE/GO/POSE/GOTO/TURN/GET` (`TURN`: `turn_core.h`, test `test_turn`), cổng `POSE`, `$ODO/$STA/$EVT` | `test_posefix` |
| Lập đường | `path_plan.cpp`, `pathfinder.h` (NGUYÊN VĂN), `grid.h`, `map_bounds.h` | `planGoto`: wavefront trên 54 ô `gridPlanOk()` | `test_goto`, `test_grid`, `test_pathfinder` |
| Bám đường | `follower.cpp`, `follow_core.h`, `move_core.h` | AIM → ROTATE → SETTLE → DRIVE → SETTLE → node kế; gộp ô thẳng hàng | `test_follower` |
| Odometry | `odometry.cpp` (nơi DUY NHẤT ghi pose), `odom_core.h`, `gyro_core.h` | Encoder (mm/count sàn) + gyro Z (ZUPT, bias, `GYRO_BAD`) | `test_odom` |
| Tốc độ bánh | `speed_ctrl.cpp`, `pid.h` (NGUYÊN VĂN) | PID RPM 20 ms, lọc trung bình trượt 5 mẫu, kẹp `TEST_MAX_PCT` | `test_pid` |
| Phần cứng | `encoder.cpp` + `enc_core.h`, `motor.cpp` + `motor_core.h`, `imu.cpp`, `i2c_bus.cpp`, `io.cpp` | PCNT, MCPWM, MPU6050, chân an toàn | `test_enc`, `test_motor`, `test_lr`, `test_imu_map` |
| An toàn | `safety.cpp` | Watchdog link, biên bản đồ (bọc `map_bounds.h`); `safetyTick()` **đã có cản va chạm + pin cạn** (2026-11-21): cản nhấn → `$EVT,LIMIT,<L|R>,<hướng>` + còi + cờ `ERR_LIM_*` (**khung 4 cản, 1.8.1**: hai chân mắc song song từng bên nên TRƯỚC / SAU suy từ hướng chuyển động 200 ms trước lúc chạm – `bump_dir_core.h`; luật nhả: chạm trước chỉ cho lùi, chạm sau chỉ cho tiến), pin CRIT → cờ `ERR_BATT_CRIT`, trả về `true` = phải dừng motor (`safetyStopWhy()` = `BUMP` / `BATT`); `safetyClear()` từ chối khi nguyên nhân còn. Vật cản **ToF** < `TOF_STOP_MM` (trung vị 3 mẫu, **chỉ khi đang tiến**) → `ERR_OBST` + dừng, < `TOF_WARN_MM` → còi nhắc, mất cảm biến → `ERR_TOF` + `$EVT,TOF_FAIL`. **Phát hiện mất Pi** (2026-11-21): không có khung hợp lệ nào ≥ `PI_LOST_MS` 5 phút → `$EVT,PI_LOST` + còi nhịp 10/100 ms (lõi `pilost_core.h`), có khung lại → `$EVT,PI_BACK,<giây>`; **không dừng motor** (việc đó là của `CMD_WATCHDOG_MS` 500 ms). `SETPOINT_TTL_MS` **đã hiện thực trong `safetyOnSetpointCmd()` nhưng CHƯA CÓ AI GỌI** vì 3 lệnh đặt tốc độ `VEL` / `WHL` / `PWM` chưa có (AUDIT T2b) – không phải một lớp an toàn đang thiếu, mà là một lớp **chưa có việc để làm**; `FAULT` còn TODO | `test_grid`, `test_pilost` |
| Áp pin + còi báo | `battery.cpp`, `batt_core.h`, `power.cpp` (ADC1), `io.cpp` (`buzzerSet`) | Đọc VBAT_ADC theo chùm (64 mẫu / 200 ms, KHÔNG chặn), lọc `BATT_CONFIRM_N` lần liên tiếp + trễ trợ, máy trạng thái còi `millis()`, `$EVT,LOWBAT` / `BATT_CRIT`. **Là TRỌNG TÀI CÒI duy nhất**: `buzzArbitrate()` chọn nguồn theo ưu tiên và chỉ nạp lại mẫu kêu khi nguồn đổi. **Bản 5.23 (2026-11-24) – 5 NGUỒN**: `BAT1S_CRIT` (250/250 ms liên tục) > `BAT3S_CRIT` (500/500 ms liên tục) > `PI_LOST` (10/200 ms liên tục) > `BAT1S_LOW` (5 tiếng 200/300 ms, lặp 20 s) > `BAT3S_LOW` (3 tiếng 200/300 ms, lặp 20 s) | `test_batt` |
| ToF | `tof.cpp` (`#if HAS_VL53`) | VL53L0X 0x29 trên bus Wire của `i2cInit()` (xe mới SDA 14 / SCL 27 – KHÔNG dùng chân mặc định); đo **liên tục** (`startContinuous`, budget 33 ms), đọc theo cờ `RESULT_INTERRUPT_STATUS` nên **không bao giờ chờ**; trung vị `TOF_MEDIAN_N` = 3 mẫu liên tiếp; ≥ `TOF_MAX_VALID_MM` (gồm mã 8190/8191) = "xa"; mất cảm biến → tự `init()` lại mỗi `TOF_RETRY_MS`. Lệnh `tof on\|off\|info` | – |
| Nguồn / INA219 | `power.cpp` (`#if HAS_INA219`) | **Hiện thực 2026-11-24 (bản 5.22, PHA A)**: `powerInit()` ghi config `0x399F` + đọc lại; `powerPoll()` mỗi `POWER_READ_PERIOD_MS` = 200 ms đọc 0x02 (bus, LSB 4 mV) + 0x01 (shunt, LSB 10 µV) → áp **pin 3S**, dòng = V_shunt / `INA_SHUNT_OHM`, công suất = V×I. KHÔNG dùng thanh ghi calibration. `INA_SHUNT_OHM` / `INA_MAX_A` **CHƯA hiệu chuẩn** ⇒ dòng chỉ dùng so sánh tương đối. **PHA A chỉ ĐO: không còi, không ngưỡng 3S, không dừng xe** | `test_pwr` (định dạng khung) |
| Sức khoẻ bus I2C | `i2c_health.cpp`, `i2c_health_core.h` (thuần) | Đếm theo **từng thiết bị** (INA219 / MPU6050 / VL53L0X): tổng lỗi, lỗi **liên tiếp**, lần đọc được cuối. `I2C_LOST_N` = 3 lỗi liên tiếp → MẤT KẾT NỐI → `$EVT,I2C_LOST,<dev>` (nhắc lại 60 s, không spam); đọc được 1 lần → `$EVT,I2C_BACK,<dev>`. Mất INA219 → cờ `ERR_INA` + `$PWR` để **rỗng** (KHÔNG coi là pin cạn) | `test_i2chealth` |
| Pin 3S (motor) + dừng xe | `motbatt.cpp`, `motbatt_core.h` (thuần), dùng `power.cpp` (INA219) + `speed_ctrl.cpp` (PWM) | **Thêm 2026-11-24 (bản 5.23, PHA B)**: trung vị `BAT3S_MEDIAN_N` = 5 mẫu (5 Hz). `BAT3S_LOW_MV` **10 500 mV** chỉ xét khi xe **ĐỨNG YÊN** (cả hai \|PWM\| < `BAT3S_IDLE_PWM_PCT` 1 % liên tục ≥ `BAT3S_IDLE_MS` 2 000 ms) → `$EVT,BAT3S_LOW` + cờ `ERR_BAT3S_LOW`, KHÔNG dừng xe. `BAT3S_CRIT_MV` **9 900 mV** xét mọi lúc, phải giữ **LIÊN TỤC > `BAT3S_CRIT_HOLD_MS` 5 000 ms** → `$EVT,BAT3S_CRIT` + cờ `ERR_BAT3S_CRIT` + **DỪNG XE** (`safetyStopWhy()` = `"BAT3S"`). Trễ hồi `BAT3S_HYST_MV` **400 mV**. **Mất INA219 → KHÔNG LOW / KHÔNG CRIT, mức về OK** (chỉ `ERR_INA`). Dòng / công suất **không** làm ngưỡng (chưa hiệu chuẩn). Lệnh thử `mbt <none\|low\|crit>` | `test_motbatt` |
| Khung chưa hiện thực | `telemetry.cpp` – **chỉ** các kênh `$ODO`/`$ENC`/`$IMU`/`$SNS`/`$STA` của `telemetryPoll()` (kênh `$PWR` đã hiện thực 2026-11-18). `power.cpp` (INA219) và `tof.cpp` (VL53L0X) **hết là stub từ 2026-11-21 / 2026-11-24** – xem 2 dòng trên | Một phần | – |
| `$PWR` 1 Hz trong env hwtest | `telemetryPwrTick()` (`telemetry.cpp`, tách 2026-11-21) gọi từ `t07_odom.cpp` / `t08_path.cpp` / `t09_power.cpp` (2026-11-24) | Có | **CHỈ** kênh PWR – 2 env này tự in `$ODO` / `$STA` nên **không** được gọi `telemetryPoll()`. Để `tools/telemetry_log.py` ghi được điện áp (E-11) |

Máy trạng thái `nav`:

```mermaid
stateDiagram-v2
  [*] --> IDLE
  IDLE --> READY: goto (gõ tay) – lập đường được
  IDLE --> RUN: $GOTO – lập đường + chạy ngay
  READY --> RUN: GO
  RUN --> PAUSE: PAUSE / LINK / BOUNDS / TURN / STALL_L|R / TIMEOUT / POSE_JUMP
  PAUSE --> RUN: GO (nhắm lại từ pose hiện tại)
  RUN --> DONE: tới tâm ô đích
  DONE --> RUN: $GOTO mới
  IDLE --> RUN: $TURN (1.5.0)
  DONE --> RUN: $TURN (1.5.0)
  IDLE --> RUN: $EXIT (1.8.3-bien, thử nghiệm; cả từ DONE, PAUSE)
  IDLE --> RUN: $JOG (1.8.6-giu, thử nghiệm; cả từ DONE)
  RUN --> IDLE: $JOG kết thúc vì bất kỳ lý do gì
  RUN --> IDLE: STOP
  PAUSE --> IDLE: STOP
```

`loc` (trường cuối `$STA`): 0 = chưa định vị (`GOTO` bị `NAK STATE`), 1 = pose người đặt (`pose x y độ`), 2 = đã áp
dụng ≥ 1 `POSE` của Pi.

An toàn khi RUN (mỗi tick 20 ms, `nav.cpp`):

| Điều kiện | Hành động |
|---|---|
| Không có khung hợp lệ > `CMD_WATCHDOG_MS` 500 ms | `PAUSE LINK` (link trở lại vẫn phải `GO`) |
| Tâm xe cách biên / vật cản < 0,2 m | `PAUSE BOUNDS` |
| Đang `$EXIT` (1.8.3-bien): luật `exit_core.h` thay cho dòng trên | `PAUSE EXIT_LAW` / `EXIT_DIST` (> 300 mm) / `EXIT_YAW` (> 10°); `GO` sau đó bị từ chối |
| Đang `$JOG` (1.8.6-giu): luật `jog_core.h` thay cho hai dòng trên. Mất nhịp > 300 ms, ToF, cản, pin, kẹt bánh, gyro (khi xoay), tới biên → ngắt động cơ; thả nút, quá 15 s → giảm tốc theo `dec` | về `IDLE`, `$EVT,JOG,<lý do>`; lý do an toàn kèm `$EVT,PAUSE` như cũ. Không `GO` tiếp được |
| Cần quay tại chỗ khi cách biên / vật cản < 0,35 m | `PAUSE TURN` |
| \|%\| ≥ 10 mà rpm < 0,5 trong 1 s | `PAUSE STALL_L` / `STALL_R` |
| 1 pha > 30 s hoặc cả lệnh > 180 s | `PAUSE TIMEOUT` |
| 3 `POSE` lệch lớn liên tiếp | `PAUSE POSE_JUMP` |
| Luôn luôn | PWM ≤ `TEST_MAX_PCT` **100 %** (trần 40 % gỡ 2026-11-28), tốc độ bánh ≤ **`V_XE_MAX`** đang dùng (lệnh `vmax`); lệnh vượt bị **KẸP**, không bị từ chối |

Lưu ý: agv-link tự `PING` nên tắt chương trình điều hướng phía Pi KHÔNG làm xe dừng – phải gửi `STOP` hoặc dừng agv-link.

### 3.1 Tự phục hồi link (sửa 2026-11-14)

Khởi động nguội, lần mở cổng đầu tiên của tiến trình agv-link có thể kẹt ở trạng thái lỗi của driver cp210x (mất ~94 %
byte, 100 % dòng rác, cả chiều ghi timeout) và **chỉ hết khi fd bị đóng/mở lại**; trước đây `link_down()` chỉ backoff
trên đúng fd đó nên link **không bao giờ** lên PROTO. Nay mỗi lần dò thất bại đi theo thang bậc
`agvlink/recover.py`: **1)** đóng/mở lại cổng → **2)** mở lại + nhấp baud 9600→115200 → **3)** reset ESP (xe cũ: RTS
của CP2102; xe mới: PI_EN/GPIO23 + PI_BOOT/GPIO24, **bật từ 2026-11-16** `esp_reset_gpio = yes`) → quay lại bậc 1.
Reset ESP chỉ khi chưa từng UP hoặc `$STA` cuối là `IDLE/DONE/FAULT` (đang `RUN`/`PAUSE` thì chỉ mở lại cổng),
chỉ khi phiên = `CHAY_XE`, ≥ 60 s/lần, **≤ 3 lần/10 phút** và ≤ 5 lần mỗi lần chạy dịch vụ. Trình tự chân của
lần reset nằm ở `agvlink/esp_boot.py` – **dùng chung** với `ESP32_AGV/tools/flash_gpio.py` (IO0 lái HIGH →
EN LOW ≥ 100 ms → nhả EN → giữ IO0 HIGH 300 ms → nhả IO0; sự cố 2026-11-16, `docs/G3_GPIO_UART.md` mục 10).
Sau mỗi lần tự reset, daemon ghi một dòng `ESP_RESET` có kết luận log khởi động + tóm tắt `rst:`/`boot:`/`$BOOT`.
Phía ESP: `'$'` bắt đầu lại dòng trong `LineReader` (khung dính rác vẫn hợp lệ, checksum vẫn kiểm tra), xả bộ đệm RX
50 ms sau `Serial.begin`, và lệnh `CLR` xoá `err_hex` + `uart_err`. Chi tiết: `pi_link/README.md` mục "Tự phục hồi".

### 3.2 Phiên chạy xe `CHAY_XE` / `NGHI` (2026-11-15)

Cờ ở `~/agv_link/phien.json` (`state`, `since`, `by` = `tay|tu_dong`, `ly_do`; **thiếu file = `NGHI`**), daemon đọc
lại mỗi ~1 s theo `mtime` (không cần root) và ghi vào `status.json` khoá `phien`. Mục đích: phân biệt mất ESP vì
người dùng **chủ động tắt nguồn** (bình thường) với mất ESP **khi đang chạy xe** (lỗi UART/nguồn) – thay cho việc
phải `systemctl stop agv-link` mỗi tối.

| Phiên | Khi mất ESP | Log |
|---|---|---|
| `CHAY_XE` | **giữ nguyên** thang phục hồi 3.1 đầy đủ | 1 dòng `ERROR [PHIEN] MAT KET NOI khi dang CHAY XE` (ân hạn 10 s), 1 dòng khi có lại, tóm tắt 1 dòng / 5 phút |
| `NGHI` | chỉ mở cổng + `$PING` mỗi `nghi_ping_s` 10 s; **không** nhấp baud, **không** reset ESP | ≤ 1 dòng mỗi sự kiện, không lặp (1 giờ NGHI, ESP tắt = 0 dòng mới) |

Giảm log: `logutil.set_nghi_gate()` – khi NGHI chỉ tag `START STOP TIME_SYNC PHIEN` hoặc `event(..., nghi=True)` được
ghi. Bộ đếm `Up/Down/TO/CS/Khung` đếm như nhau ở cả hai trạng thái. Tự động (tắt được bằng `phien_auto`):
`NGHI` + ESP lên PROTO → `CHAY_XE`; `CHAY_XE` + mất ESP > `auto_nghi_phut` (30) → `NGHI`. Đổi bằng tay: `Agvrun 1|0`.
Chi tiết: `pi_link/README.md` mục "Phiên chạy xe".

## 4. Luồng dữ liệu

**Odometry → Pi.** PCNT 16 bit → `encAccumPoll()` (hiệu có dấu, timer 5 ms + mỗi lần `encRead`) → tổng 32 bit →
`odomTick`: `dL = Δcount × MM_PER_COUNT_L`, hướng = gyro Z × `GYRO_SCALE_CORR` (giữ hướng khi ZUPT; encoder khi
`GYRO_BAD`) → pose (x, y, θ) → `$ODO` 20 Hz, `$STA` 5 Hz, `$EVT`, `$CSV,NAV` 10 Hz khi RUN → UART → agv-link phát
nguyên dòng cho mọi client socket / PTY (ACK của `$PING` bị lọc).

**Định vị → ESP.** camlive `/snapshot.jpg` (≤ 5 fps) → remap khử méo → detect → pose từng tag → tối ưu chung
(x, y, θ **+ 2 ẩn phụ Δpitch / Δroll của extrinsic**, ràng buộc mềm `filters.tilt_prior_deg` = 1,5°; bắt buộc vì
tag dán cao hơn camera: khoá nghiêng thì toạ độ DỌC của góc tag bị hiểu thành KHOẢNG CÁCH – lỗi 2026-11-22,
311 mm / 14,8° trên ID3; `geometry.refine_planar`, độ bất định khử ẩn phụ bằng phần bù Schur)
→ lọc (hamming 0, margin ≥ 30, chiếu lại ≤ 2 px, cổng 300 mm / 20°, tầm 0,40–1,75 m, cạnh ≥ 40 px, mép ≥ 2 px; KHÔNG còn ngưỡng tin cậy từ 1.7.0) → chỉ khi `$ODO` (tuổi < 1 s)
báo \|v\| < 50 mm/s và \|ω\| < 200 mrad/s → `$POSE,seq,x_mm,y_mm,th_mrad` ≤ 2 Hz → `poseFixStep` → `odomApplyFix`.

Cổng `POSE` (`pose_fix_core.h`), kiểm theo thứ tự:

| # | Điều kiện | Kết quả |
|---|---|---|
| 1 | Ngoài tường ±100 mm hoặc \|θ\| > π | `NAK RANGE` |
| 2 | 500 ms gần nhất có \|v\| ≥ 50 mm/s hoặc \|ω\| ≥ 0,2 rad/s | `NAK STATE` |
| 3 | Chưa áp `POSE` nào, xe không RUN | `ACK SET` (đặt thẳng) |
| 4 | Lệch ≤ 150 mm và ≤ 10° | `ACK BLEND` (vị trí × 0,5, hướng × 0,2) |
| 5 | Lệch lớn, không RUN | khớp khung lệch lớn liền trước (50 mm / 5°) → `ACK SET`; chưa → `ACK HOLD` |
| 6 | Lệch lớn, đang RUN | `NAK RANGE` + `$EVT,POSE_JUMP`; 3 lần → PAUSE |

### 4.1 Tiêu chuẩn ảnh cho AprilTag (chốt 2026-11-18)

Thi hành trong `pi_nav/tagview/imgstd.py`, hiển thị ở bảng "Tiêu chuẩn ảnh AprilTag" của trang :8083. Đây là tiêu chuẩn
**chất lượng ảnh** (dùng để chỉnh phơi sáng bằng `Camcfig`), **không phải** bộ lọc pose của `localize.py` – bộ lọc vẫn
theo `apriltag.yaml` (`min_margin` = 30).

| Đại lượng | Ngưỡng đạt | Ghi chú |
|---|---|---|
| Cháy trắng (điểm ≥ 250) | < 5 % | Khi có tag: đo theo **vùng tag** (cháy = mất cạnh tag) |
| Tối đen (điểm ≤ 5) | < 5 % | Khi có tag: chỉ THAM KHẢO (nền tối không làm sai tag) |
| Tương phản vùng tag (p95 − p5) | ≥ 100 | Lấy tag XẤU NHẤT trong bảng tag |
| Độ sáng trung bình | 120 – 180 | Khi có tag: chỉ THAM KHẢO |
| p99 | < 250 | ≥ 250 = gần bão hoà |
| `decision_margin` tag xấu nhất | ≥ 50 | Chặt hơn bộ lọc localize (30) |
| Độ phân giải | **giữ 640 × 480** | Intrinsic `human_verified` chỉ chuẩn ở độ phân giải này; sai → từ chối chạy |
| Focus / zoom | **KHÔNG đổi** | So với snapshot v4l2 cũ nhất; camera hiện tại không có control này |

Thiết kế phòng (2.0.0): bản đồ có `tuong` (đa giác) + `khung_chay` (**đa giác vuông**, chỉ cạnh ngang / dọc, mép
theo bước 250, ô lập đường liền khối; chữ nhật dict của 2.0.0 vẫn đọc được); `~/agv_maps/ban_do_dang_dung`.
pi_map ghi (và ghi `map.room_*` của `apriltag.yaml`); `pi_nav/tuong_phong.py` đọc: `lap_duong` / `mo_phong` (khung), nón
nhìn, Agvtag, `plan_calib_poses` (tường). Khung ≠ khung firmware → chỉ mô phỏng. Mặc định tường x [−1522; 1355],
y [−1577; 1805] mm; khung x [−1510; 1355], y [−1000; 1200] mm.

**PHÒNG NẠP KÈM (firmware 1.6.0).** `pi_map/xuat_phong.py` sinh `ESP32_AGV/include/config_room.h` (không vào git)
từ diện tích chạy: khung bao + danh sách hình chữ nhật KHÔNG chạy (`tuong_phong.hinh_cam`, phần bù của đa giác
trong khung bao) + tên phòng + **mã khung** (8 hex sha256 của khung bao + danh sách hình; tên phòng không nằm
trong mã). `config.h` nạp file đó qua `__has_include`; không có file → hằng số y hệt 1.5.2. Hình chữ nhật đi vào
`MAP_OBST_MM[]` (≤ `MAP_OBST_MAX` 48). Vật cản vẽ tay không nằm trong danh sách lẫn mã khung: chỉ Pi né
(`lap_duong`). Từ 1.7.0 lập đường đánh dấu ô chặn theo từng hình (`planBlockMap`). Mép nhỏ
nhất của khung phải đúng bội 250 của mép nhỏ nhất khung firmware: firmware đánh số ô từ chính mép đó.
Xe báo phòng bằng khung RIÊNG `$EVT,t,ROOM,<tên>,<mã>,<x_min>,<x_max>,<y_min>,<y_max>,<n_hình>` (sau `$BOOT`, nhắc
mỗi 5 s; `$BOOT` KHÔNG đổi). pi_map cho **chạy thật** khi mã khung trong xe = mã của bản đồ đang dùng; lệch thì chỉ
cảnh báo + khoá nút, không gửi gì xuống ESP. Không nghe thấy `ROOM` (firmware cũ) → giữ luật khung firmware.
Từ firmware 1.8.0 firmware không nhắc định kỳ: `agv-link` gửi `$GET,seq,ROOM` khi link lên PROTO và
khi có chương trình nối vào `esp.sock` (tối đa 3 lần); pi_map quên phòng khi gặp `$BOOT` hoặc mất `esp.sock`.

## 5. Giao thức UART (115200 8N1, giống nhau trên 2 xe)

Khung: `$<LỆNH>,<f1>,...*<CS>\n`, CS = XOR các byte giữa `$` và `*`, 2 hex hoa; dài ≤ 120 byte. Pi → ESP: `f1` = `seq`
(0–59999 cho client, 60000–65535 cho `$PING` của agv-link). Đơn vị trên dây: mm, mrad, ms, mm/s, mrad/s.

Lệnh Pi → ESP **đã hiện thực**:

| Lệnh | Tham số | Trả lời | Ghi chú |
|---|---|---|---|
| `PING` | – | `ACK` | mọi env; agv-link gửi 200 ms, nuôi watchdog 500 ms |
| `GET` `PLANBENCH` | – | `ACK`; `NAK STATE` khi RUN | 1.7.0: đo thời gian lập đường xấu nhất, kết quả in bằng `$LOG` (ngưỡng 10 ms); lệnh gõ tay `planbench` |
| `STOP` | – | `ACK` | mọi trạng thái → IDLE. **Không chống lặp** |
| `PAUSE` | – | `ACK,<pathIdx>` / `NAK STATE` (không RUN) | **Không chống lặp** |
| `GO` | – | `ACK` / `NAK STATE` (không READY / PAUSE, mất link) / `NAK RANGE` (ngoài vùng trống) | |
| `POSE` | `x_mm,y_mm,th_mrad` | `ACK,POSE,SET\|BLEND\|HOLD\|OFF` / `NAK STATE\|RANGE` | cổng mục 4 |
| `GOTO` | `x_mm,y_mm` | `ACK,GOTO,i,j,len` / `NAK RANGE\|STATE\|NOPATH\|FULL` | lập đường + chạy ngay |
| `TURN` | `mrad[,TAY]` | `ACK,TURN` / `NAK RANGE\|STATE\|NOLOC\|BUMP\|BATT\|WALL` (≤ 1.5.0 còn `TOF`) | 1.5.0: quay tại chỗ góc tương đối (+ = ngược kim đồng hồ), chỉ từ `IDLE` / `DONE`; PLAN 3.3, 3.9. `TAY` (1.8.4-xoay, thử nghiệm): `WALL` xét ở 200 mm thay cho 350. 1.8.5-quay: `TAY` nhận ±628319 mrad, tốc độ quay riêng (`wtay`), hạn giờ riêng; không `TAY` vẫn ±3142 |
| `EXIT` | – | `ACK,EXIT,<mm dự kiến>` / `NAK STATE\|NOLOC\|BUMP\|BATT\|ROOM\|CLEAR\|NARROW\|WALL` | 1.8.3-bien, THỬ NGHIỆM: tiến thẳng ra khỏi vùng sát biên ≤ 300 mm; từ `IDLE` / `DONE` / `PAUSE`; lõi `exit_core.h`, test `test_exit` |
| `JOG` | `<F\|B\|L\|R\|0>,mã_giữ` (1…65535; `0` = thả) | `ACK,JOG` / `NAK RANGE\|STATE\|BUMP\|BATT\|TOF\|WALL\|END` | 1.8.6-giu, THỬ NGHIỆM: nhấn giữ để lái tay, nhịp ~100 ms. `END` = lần giữ này đã kết thúc, phải thả ra nhấn lại (mã mới). Từ `IDLE` / `DONE`, kể cả `loc` = 0 (kẹp 60 mm/s, 30 °/s). Lõi `jog_core.h`, test `test_jog`; phía Pi `pi_map/giu_lai.py`; PLAN mục "Firmware 1.8.6-giu" |
| `GET` | `STA` \| `PATH` | `ACK` rồi `$STA` / các `$PATH` | |
| `CLR` | – | `ACK` / `NAK STATE` (nguyên nhân còn) | xoá `err_hex` + `uart_err` (2026-11-14) |

Các lệnh khác trong bảng lệnh (`MAPCLR`, `OBS`, `PATHCLR`, `WP`, `PLAN`, `SPD`, `VEL`, `WHL`, `PWM`, `PID`,
`CAL`, `TLM`, `BEEP`, `PIOFF`) qua được kiểm dạng nhưng trả `NAK STATE` – chưa hiện thực. Chống lặp: (seq, tên lệnh)
trùng 8 lệnh gần nhất → ACK lại, không thực hiện lần 2 (trừ `PING`, `STOP`, `PAUSE`). Mã NAK: `CS FMT UNK RANGE STATE
FULL NOPATH FAULT NOHW BUMP BATT NOLOC WALL TOF`, thêm cho `EXIT`: `ROOM CLEAR NARROW`, cho `JOG`: `END`.

Bản tin ESP → Pi **đã hiện thực** (trường đầu sau tên là `t_ms`, trừ `$CSV`):

| Bản tin | Trường | Tần số |
|---|---|---|
| `$BOOT` | `fw, board, has_mask, reset_reason, run_mode` | 1 lần |
| `$ODO` | `x_mm, y_mm, th_mrad, v_mm_s, w_mrad_s` | 20 Hz |
| `$STA` | `mode, pathIdx, pathLen, err_hex, uart_err, loc` – `err_hex` **không còn luôn 0** từ 2026-11-21: `safetyTick()` bật `ERR_LIM_L/R`, `ERR_BATT_CRIT`, `ERR_OBST`, `ERR_TOF`, `ERR_INA`, `ERR_BAT3S_LOW/CRIT`. Chưa có cờ: `ERR_TIMEOUT`, `ERR_IMU`, `ERR_STALL`, `ERR_PLAN`, `ERR_UART`; chưa có `FAULT` | 5 Hz + khi đổi |
| `$EVT` | `CAP,JOG,300` · `JOG,<lý do>,<hướng>,mm,mrad` (1.8.6-giu) · `CAP,TURN_TAY,200` (1.8.4-xoay, ngay trước `ROOM`) · `CAP,TURN_MAX,628319` · `TAY_W,đặt,thật×10,trần` (°/s) · `TURN_HAN,ms` (ba khung 1.8.5-quay) · `EXIT,<OK\|lý do>,quãng_mm,lệch_mrad` (1.8.3-bien) · `TURN_DONE,yc,thực,sai` (mrad, 1.5.0) · `NODE,idx,i,j,sai_mm` · `PATH_DONE,x,y,th_mrad,sai_mm` · `POSE_FIX,dx,dy,dth_mrad,kiểu` · `POSE_JUMP,dx,dy,dth_mrad,n` · `PAUSE,lý_do,pathIdx` (lý do `TOF`: thêm trường cuối `tof_mm` từ firmware 1.8.2) | · **`LIMIT,<L\|R>,<F\|B\|CCW\|CW\|0>`** (trường hướng lúc chạm THÊM Ở CUỐI 2026-12-20, bản 1.8.1 – khung xe 4 cản; bản Pi cũ chỉ đọc trường 1 nên không vỡ) · `TOF_FAIL` · `LOWBAT,<mV>` · `BATT_CRIT,<mV>` · **`PI_LOST`** · **`PI_BACK,<giây_mất>`** (2 mã thêm 2026-11-21) · **`I2C_LOST,<dev>`** · **`I2C_BACK,<dev>`** (`dev` = `INA219`/`MPU6050`/`VL53L0X`, thêm 2026-11-24) · **`BAT3S_LOW,<mV>`** · **`BAT3S_CRIT,<mV>`** (pin 3S, thêm 2026-11-24 bản 5.23) · **`NOFIX,<V>,<N>`** (bộ đếm điểm kỳ vọng thay thế +1; lý do PAUSE tương ứng là `NOFIX`, thêm 2026-11-28 bản 1.0.0) · **`SCAN_CFG,<mã_quét>,<số_điểm>,<số_vòng>`** · **`SCAN_START|GO|DONE|DI`** · **`SCAN_DUNG,vòng,điểm,hướng_độ`** · **`SCAN_PAUSE|STOP|ABORT,<lý_do>`** · **`SCAN_SKIP,vòng,điểm,hướng,lý_do`** (CHỈ firmware quét `new_scan` 1.9.0-quet, lệnh `$SCAN,seq,START|PAUSE|GO|STOP*CS`) · **`ROOM,<tên>,<mã>,<x_min>,<x_max>,<y_min>,<y_max>,<n_hình>`** (phòng nạp kèm, thêm 2026-12-09 bản 1.6.0; sau `$BOOT` và khi nhận `$GET,seq,ROOM`; trước firmware 1.8.0 nhắc mỗi 5 s) | khi xảy ra |
| `$PWR` | `bat1s_mV, cur_mA, pow_mW, bat3s_mV` – **4 trường đầu giữ nguyên nghĩa**, trường 5 thêm 2026-11-24 (bản 5.22). `bat1s_mV` = pin 1S của Pi (`VBAT_ADC`), `bat3s_mV` = áp bus INA219 = pin 3S motor. Mất INA219 → 3 trường sau **RỖNG**, không phải 0 | 1 Hz |
| `$PATH` | `idx, i, j` | theo `GET,PATH` |
| `$LOG` | văn bản (≤ 95 ký tự; `,` → `;`) | env thử |
| `$CSV` | `META…` · `SWEEP…` · `STEP…` · `MOVE…` · `ODOM…` · `NAV,t_ms,x,y,th_độ,pha,node,đích_x,đích_y,pwmL,pwmR` · **`PWR,t_ms,bat3s_mV,cur_mA,pow_mW,bat1s_mV,v_đặt,x,y,th_độ,pwmL,pwmR`** (env `new_t09_power`, 10 Hz) · `END,<loại>,OK\|ABORT` | env thử |
| `$ACK` / `$NAK` | `seq, LỆNH[, info \| mã]` | mỗi lệnh |

## 6. Bản đồ và lưới

| Mục | Giá trị | Nơi khai báo |
|---|---|---|
| Hệ trục | ROS: x tới trước, y sang trái, θ CCW+; gốc (0,0) = điểm xuất phát, hướng +x (gốc dời chỗ 2026-11-14) | quy tắc dự án, `config.h` |
| Biên x (tường thật) | −1510…1355 mm (đo lại 2026-11-19: tường −x ở −1522 – biên lập đường giữ −1510, an toàn hơn 12 mm; N11) | `config.h` `MAP_X_MIN/MAX_MM`; `apriltag.yaml` `map.x_*` |
| Biên y (giới hạn TẠM) | −1000…1200 mm, không phải tường; lề / cấm quay áp như tường | `config.h` `MAP_Y_LIMIT_MIN/MAX_MM` (→ `MAP_Y_MIN/MAX_MM`), `MAP_Y_BOUND_IS_WALL`; `apriltag.yaml` `map.y_*` |
| Phòng thật (chỉ pi_nav) | x −1522…1355, y −1577…1805 mm (đo lại 2026-11-19; tường +y đổi 2026-12-02) – kiểm tra bảng tag lúc nạp (ID3 ngoài biên tạm) | `apriltag.yaml` `map.room_*` |
| Vật cản | không có (`MAP_OBST_N` = 0, 1 phần tử giả) | `config.h` `MAP_OBST_MM[]`; `apriltag.yaml` `map.obstacles: []` |
| Lưới | ô 250 mm, 11 × 8 (mảng `MAX_GRID` 48 từ 1.7.0); i = floor((x+1510)/250), j = floor((y+1000)/250); gốc ở ô (6,4), tâm (115,125) | `config.h`, `grid.h` |
| Lề / cấm quay | 200 mm / 350 mm (`TURN,…,TAY`: 200 mm) | `MAP_MARGIN_MM`, `MAP_TURN_CLEAR_MM`, `MAP_TURN_TAY_MM` |
| Ô dùng được | 70: i 1..10, j 1..7 | `gridUsable()`; pi_nav `cell_usable()` |
| Ô cấm quay | 16: cột i = 10 (j 1..7); hàng j = 7 (i 1..9) | `!gridTurnOk()` |
| Ô lập đường | 54: i 1..9, j 1..6 (đích xa nhất +x: tâm x = 865 mm) | `gridPlanOk()` |

## 7. Hằng số chính và nơi khai báo

| Hằng số | Giá trị (xe cũ) | File | Nguồn |
|---|---|---|---|
| `MAX_GRID` / `MAP_OBST_MAX` | 48 / 48 | `config.h` (web đọc lại từ đây) | 1.7.0, đo RAM |
| `TURN_MAX_MRAD` / `TURN_TAY_MAX_MRAD` | 3142 / 628319 (100 vòng, chỉ `TAY`) | `config.h` | 1.5.0 / 1.8.5-quay |
| `TURN_TAY_W_MIN` / `_DEF` / `_MAX_DPS` | 30 / 86 / 200 °/s; trần tạm, chưa đo mức rung | `config.h` (web đọc theo `TAY_W`) | 1.8.5-quay |
| `TURN_TAY_HAN_K` / `_EXTRA_MS` / `_MAX_MS` | 1,5 / 10 000 / 1 900 000 – hạn cả lần quay `TAY`, thay hai hạn `NAV_*` | `config.h`, `turn_core.h` | 1.8.5-quay |
| `JOG_HB_MS` / `JOG_MAX_MS` | 300 ms không có nhịp → ngắt / 15 000 ms một lần giữ | `config.h` (`HB_S` của `giu_lai.py` phải bằng) | 1.8.6-giu |
| `JOG_SLOW_MM_S` / `_DPS` · `JOG_ESC_MM` | 60 mm/s / 30 °/s khi chưa có vị trí · thoát cản tối đa 100 mm mỗi lần giữ | `config.h` | 1.8.6-giu |
| `NAV_DRIVE_K` / `_EXTRA_MS` / `_MAX_MS` | 1,5 / 10 000 / 120 000 – hạn pha đi thẳng = kẹp(K·L/v + EXTRA; `NAV_PHASE_MAX_MS`; MAX) | `config.h` | 1.7.0 |
| `MM_PER_COUNT_L` / `_R` | 0,1167 / 0,1161 mm | `board_old.h` | sàn bước 6–7 |
| `WHEEL_BASE_MM` | 157 | `board_old.h` | `turn ±360` × 6 |
| `ENC_CPR_L` / `_R` | 2036 / 2044 (tạm; chỉ để tính "rpm" của vòng tốc độ) | `board_old.h` | bước 3 |
| `GYRO_SCALE_CORR` (gk) / `GYRO_MOVE_BIAS_DPS` (gb) | 1,009 / 0 | `board_old.h` | bước 7 |
| `PID_W_KP/KI/KD` | 0,5 / 0,8 / 0 | `board_old.h` | bước 5 |
| `MOTOR_DEADBAND_L/R` | 46 / 255 (18 %) | `board_old.h` | sweep |
| `BENCH_MAX_RPM` | 100 | `board_old.h` | sweep 40 % |
| `MOTOR_L_INVERT` / `_R` | 1 / 0 | `board_old.h` | bước 3 |
| `CMD_WATCHDOG_MS` / `SETPOINT_TTL_MS` | 500 / 500 | `config.h` | đã chốt |
| **`V_XE_MAX_MM_S`** / `VMAX_MIN_MM_S` / `VMAX_MAX_MM_S` | **200** (số *tạm*, tới khi đo bằng `vtest floor`) / 100 / 400 — tốc độ tối đa **THẬT** của xe; đổi lúc chạy bằng `vmax <mm/s>` (NVS khoá `"vmax"`), lệnh vượt bị **KẸP** | `config.h`; lõi `vmax_core.h` / `vmax.h` / `vmax.cpp` | **thay** `TEST_MAX_SPEED_MM_S` 200 — người dùng duyệt gỡ trần 2026-11-28 (bản 1.2.0) |
| `TEST_MAX_PCT` | **100** (trước là 40) — chỉ còn là kẹp ±100 % của phần cứng | `config.h` | người dùng duyệt gỡ trần 2026-11-28 |
| `TOF_STOP_BASE_MM` / `TOF_HYST_MM` | **170** / **50** — ngưỡng ToF **tính theo vận tốc**: `d_dừng = 170 + v_đặt × TOF_MEDIAN_N × TOF_PERIOD_MS`; nhắc = nhả = `d_dừng + 50`. Ở 200 mm/s ra đúng 200 / 250 / 250 mm | `config.h`; lõi `tof_thr_core.h`; dùng qua `tofStopMm()` / `tofWarnMm()` / `tofResumeMm()`, khai báo v bằng `tofSetVCmd()` | **thay** 3 hằng số cứng `TOF_STOP/WARN/RESUME_MM` (bản 1.2.0, hạng mục D) |
| `VTEST_*` | bài thử vận tốc `vtest air` / `vtest floor`: bước 3 s (air), 800 mm / 360° (floor), bỏ 0,5 s đầu, hàng rào 1000 mm & 15 s, lề đề xuất 5 % | `config.h`; lõi `vtest_core.h`; `vtest.h` / `vtest.cpp` | bản 1.2.0, hạng mục E |
| `PITCH_WARN_DEG` / `PITCH_HARD_DEG` / `PITCH_ALPHA` / `PITCH_ACC_MIN/MAX_G` | **3** / **8** °, α **0,98**, khoảng tin gia tốc kế 0,8…1,2 g — **góc ngóc** (dương = mũi chếch lên) từ gyro Y + accel X/Z, lọc bù, **bù gia tốc dọc trục lấy từ encoder** (không bù thì 2000 mm/s² = 11,5° ngóc **giả**) | `config.h`; lõi `pitch_core.h`; `pitch.h` / `pitch.cpp`; tính trong `odomTick()` bằng chính mẫu MPU đã đọc | bản 1.3.0, hạng mục B1 |
| `ACC_*` / `DEC_*` (`ACC_DEF_MM_S2`) | **50…3000** mm/s², mặc định **300** = `MOVE_ACC_MM_S2` cho **cả hai** ⇒ hành vi không đổi so với 1.2.0; đổi lúc chạy bằng `acc` / `dec` (NVS `"acc"` / `"dec"`), **từ chối khi RUN** | `config.h`; lõi `accel_core.h` (`accProfileV`); `accel.h` / `accel.cpp`; nav dùng qua `FollowCfg.accMmS2` / `.decMmS2` | bản 1.3.0, hạng mục B3 |
| `VTEST_ACC_*` / `VTEST_BRAKE_*` / `VTEST_SLIP_DEC_MM_S2` | quét gia tốc 300→3000 (≤ 12 mức, mỗi mức 600 mm rồi **lùi về**), phanh ABS dốc 150 %/s nhả 15 % giữ 3 tick, trượt = giảm tốc > **5000** mm/s² | `config.h`; lõi `accel_core.h`; `vtest.cpp` | bản 1.3.0, hạng mục B2 |
| `V_MAX_M_S` / `W_MAX_RAD_S` / `ACC_MAX_M_S2` | 0,14 / 1,5 / 0,3 | `config.h` | bước 8 |
| `K_HEAD`, `ROTATE_THRESH_RAD`, `REACH_TOL_M`, `FOLLOW_AIM_TOL_RAD` | 2,0 / 0,35 / 0,03 / 0,087 | `config.h` | TODO đo lại |
| `POSE_FIX_GATE_MM/_RAD`, `_K_POS/_K_TH`, `_PEND_MM/_RAD`, `_RANGE_MM` | 150 / 0,1745 (10°); 0,5 / 0,2; 50 / 0,0873 (5°); 100 | `config.h` | người dùng duyệt 2026-11-13 |
| `POSE_FIX_STILL_V/W/MS` | 50 mm/s / 0,2 rad/s / 500 ms | `config.h`; pi_nav `send.still_*` | như trên |
| `CTRL_PERIOD_MS`, `SPEED_MA_WIN` | 20 / 5 | `config.h` | |
| `UART_BAUD`, `UART_RX_BUF`, `UART_TX_BUF`, `PROTO_MAX_LINE`, `PROTO_DEDUPE_N` | 115200 / 512 / 1024 / 120 / 8 | `config.h`; `pi_link/config.ini`, `agvlink/protocol.py` | |
| **`PROTO_BODY_MAX`** (ngân sách thân khung) | `PROTO_MAX_LINE − 4` = **116**: `'$' + body + '*CS'`. Thân dài hơn ⇒ `buildFrame()` trả 0 và **không gửi gì**. Mọi bộ đệm dựng khung là `[PROTO_BODY_MAX + 1]` để `snprintf` tự cắt. Riêng `$LOG`: ngân sách của `text` còn **phụ thuộc độ dài `t_ms`** (`log_core.h`), cắt thì ký tự cuối là `~` và `linkLogTrunc()` tăng; `linkSendFail()` **phải luôn 0** – `info` in cả hai | `config.h`, `log_core.h` (test `test_logfit`), `uart_link.cpp` | thêm 2026-11-28 (bản vá 1.1.0, lỗi 2–3) |
| Tag: họ, cỡ, toạ độ, extrinsic camera | `tag36h11`, 168,5 mm, 11 tag ID1–5 và ID7–12; camera trước trục 143 mm (`x_m` 0,143), ngang 0, cao 310 mm, roll −0,45°, pitch 0°, yaw −1,1° | CHỈ `pi_nav/config/apriltag.yaml` | tag: đo thước 20/12/2026, đo lại ID3, 7, 8, 9, 10 và thêm ID12 ngày 28/12/2026; camera: x, z đo thước 20/12/2026, roll và yaw ước lượng lại từ 8 vị trí đo thước 28/12/2026 |
| Hướng mặt tag | vector `xt`/`yt`/`zt` **hoặc** `yaw_deg` (góc tuỳ ý, = pháp tuyến nhìn vào phòng; khai cả hai → lỗi) | CHỈ `pi_nav/config/apriltag.yaml`; sinh R: `pi_nav/navconfig.py` `tag_R_from_yaw()` | thêm `yaw_deg` 2026-11-22 |
| Heartbeat agv-link | PING 200 ms, ACK timeout 200 ms, 3 lần mất → đường hỏng | `pi_link/config.ini` | |
| Tự phục hồi link | `open_delay_s` 2 s, `settle_s` 2 s, `retry_cold_max_s` 3 s, `garbage_min_lines` 10, `err_grace_s` 2 s, `esp_reset_gap_s` 60 s, `esp_reset_max` 5, `esp_reset_win_max` 3 / `esp_reset_win_s` 600 s, `esp_reset_gpio` yes | `pi_link/config.ini`; logic `agvlink/recover.py`, chân `agvlink/esp_boot.py` | sửa 2026-11-16 |
| Reset ESP qua GPIO (xe mới) | `EN_PULSE_S` 0,10 s, `BOOT_HOLD_S` 0,30 s, `BOOT_READ_S` 1,5 s, `BOOT_RETRY_MAX` 2, `BOOT_CAPTURE_S` 3,0 s. Trình tự chân **KHÔNG đổi ở bản 5.20**, chỉ đổi số chân | `pi_link/agvlink/esp_boot.py` (dùng chung cho `flash_gpio.py` + daemon) | thêm 2026-11-16 |
| **Chân liên kết Pi ↔ ESP32 (bản 5.20, 2026-11-20)** | Pi TX **GPIO8** (header 24, UART4 TXD4, **ALT4**) · Pi RX **GPIO9** (header 21, UART4 RXD4, **ALT4**) · PI_EN **GPIO22** (header 15) · PI_BOOT **GPIO17** (header 11); qua **module chuyển mức BSS138 4 kênh** (LV = Pi 3V3, HV = ESP 3V3, kéo lên 10 kΩ mỗi phía), R52 + R53 **nối tắt 0 Ω**. Hàng rào cứng `SAFE_PINS = {8, 9, 17, 22}`, `UART_ALT = ALT4` | `pi_link/config.ini` (`pin_uart_tx/rx`, `pin_esp_en/boot`); hàng rào + ALT trong `agvlink/gpiomux.py` | người dùng chốt 2026-11-20; ALT4 đọc từ device-tree (`uart4_pins` `brcm,function = 3`) |
| **Cổng UART của đường GPIO** | **UART4** – of_node `serial@7e201800` (`/proc/device-tree/__symbols__/uart4`); tên `/dev/ttyAMA*` **dò tự động, KHÔNG đoán**. Cần `dtoverlay=uart4` và **TẮT `dtparam=spi=on`** (SPI0 chiếm GPIO8 CE0 / GPIO9 MISO) | `pi_link/config.ini` (`gpio_dev = auto`, `gpio_uart_node`); logic `agvlink/uartdev.py` | bản 5.20 |
| **Kho firmware** | `ESP32_AGV/firmware/fm<x.y.z>/`: 4 file `.bin` + `fm.json` + `MOTA.md`; cờ `"khoa"` chặn ghi đè (`rc = 8`). Bản đang chạy đọc từ `~/agv_link/fw_nap_cuoi.json` do `Agvflash` ghi sau khi nạp | `ESP32_AGV/tools/fwstore.py` (`Agvflash --firmware`, `Agvflash fm<x.y.z>`) | thêm 2026-12-09 |
| **Baud nạp firmware qua đường GPIO** | **115200** (`BAUDS`); cơ chế thang lùi baud vẫn còn (tuple nhiều baud), nhưng cờ `--baud-fast` + `BAUDS_FAST` **đã bỏ 2026-12-09**. Lý do hạ: sườn lên qua pull-up 10 kΩ của module có τ ≈ 0,5 µs, bit time ở 460800 chỉ 2,17 µs | `ESP32_AGV/tools/flash_gpio.py` | bản 5.20, sửa 2026-12-09 |
| `en_hold_high` (lái chân EN OUTPUT HIGH suốt phiên CHAY_XE) | mặc định trong code **`no`**; `pi_link/config.ini` xe mới cũng **`no`** từ bản 5.20 (chân EN là GPIO22 lành + module kéo lên). Tính năng giữ trong code | `agvlink/config.py` (DEFAULTS), `pi_link/config.ini`; logic `Daemon.sync_en_pin()` + `gpiomux.esp_idle_en_high()` | thêm 2026-11-19, về `no` ở bản 5.20 |
| Phiên chạy xe | `phien_auto` yes, `auto_nghi_phut` 30, `nghi_ping_s` 10 s; ân hạn ERROR 10 s, tóm tắt 5 phút (`CHAY_GRACE_S`, `CHAY_SUM_S` trong `daemon.py`) | `pi_link/config.ini`; logic `agvlink/phien.py` | thêm 2026-11-15 |
| `UART_BOOT_FLUSH_MS` | 50 | `config.h` (dùng trong `linkInit`) | sửa 2026-11-14 |
| `BUMPER_DEBOUNCE_MS`, `BUZZER_MAX_MS`, `BUZZER_BEEP_MS` | 20 / 2000 / 100 ms | `config.h` (dùng trong `io.cpp`, `t02_io.cpp`) | thêm 2026-11-16 (bước 2) |
| `SAFETY_BUMP_BEEP_MS` | 500 ms (1 tiếng dài khi chạm cản) | `config.h` (dùng trong `safety.cpp`) | thêm 2026-11-21 |
| ~~`SPEED_PEAK_MARGIN_PCT` / `TEST_MAX_SPEED_CMD_MM_S`~~ **ĐÃ BỎ 2026-11-28** (xem `V_XE_MAX` ở trên) | **12 %** → setpoint tối đa **176 mm/s**. Trần **tốc độ thực** `TEST_MAX_SPEED_MM_S` = 200 mm/s **KHÔNG đổi** – đây là việc SIẾT, không nới. Lý do: vòng PI vọt lố tới +10,8 % (đo `data/2026-11-16/move_160731.csv`) | `config.h`; dùng trong `kinematics.h` (`testMaxWheelRpm`) + `follower.cpp` (`followerSetSpeed`) | thêm 2026-11-28 (bản 1.0.0, việc mở D-6) |
| **`NOFIX_*`** (bộ đếm điểm kỳ vọng) | `NOFIX_WAIT_MS_DEF` **2 000** (chỉnh 500…10 000) · `NOFIX_N_DEF` **2** (chỉnh 1…5) · điểm mặc định ô **(5, 1)** = tâm (−135, −625) mm · tối đa `NOFIX_PTS_MAX` **8** điểm · `NOFIX_BEEP_MS` **500** | `config.h`; lõi `expect_core.h`, ghép `nofix.cpp`; **cấu hình lưu NVS** (`nvstore.cpp`) | thêm 2026-11-28 (bản 1.0.0) |
| **Tâm xe sửa lúc chạy** `WBASE_MIN_MM`…`WBASE_MAX_MM` | 100…250 mm; mặc định = `WHEEL_BASE_MM` của board (xe mới **169**, còn TẠM). Lệnh `wb <mm>` → lưu NVS. Tâm **hiệu dụng** đo ở bước 7 (21/11) là **158,1–159,2 mm** – chưa ghi vào board, phải đo lại trên sàn | `config.h`; `wbase.h` / `wbase.cpp`; dùng trong `follower.cpp` + `odometry.cpp` | thêm 2026-11-28 (bản 1.0.0, việc mở D-7) |
| **Hệ số gyro riêng chiều kim đồng hồ** `GYRO_CW_CORR_*` | mặc định **1,000 = trung tính** (không đổi hành vi); chỉnh 0,95…1,05 bằng lệnh `gkcw` → lưu NVS. Chỉ nhân khi `rate < 0`; chiều ccw vẫn dùng `GYRO_SCALE_CORR` **1,027** của board. Việc mở: bước 7 (21/11) cw vượt **+7,7°** nhưng hai lượt cw đòi k khác nhau (1,0267 / 1,0062) ⇒ **chưa chốt**, phải đo lại ≥ 2 lượt | `config.h`; lõi `gyrocw_core.h` (test `test_gyrocw`), `gyrocw.h` / `gyrocw.cpp`; áp trong `odometry.cpp` (sau `gyroZStep`, trước `odomStep`) | thêm 2026-11-28 (bản 1.0.0, người dùng duyệt) |
| **`VBAT_CAL_MV_MIN/MAX`, `VBAT_CAL_MIN_GAP_MV`** | 3 000 / 4 250 mV; 2 điểm cách nhau ≥ 200 mV | `config.h`; lõi `vbatcal_core.h`; lệnh `vbat cal <mV>` → lưu NVS. Quy trình an toàn: `docs/VBAT_CAL.md` | thêm 2026-11-28 (bản 1.0.0) |
| `TOF_OFFSET_MM` (xe mới) | **−21 mm** – mặc định; đo tĩnh **2026-11-28** (20 mẫu/mốc: 200 mm → raw TB 218,75 sd 1,86; 250 mm → raw TB 273,05 sd 1,70 ⇒ e_raw +18,75 / +23,05; với −21 báo ra ≈ 197,8 / 252,1 mm). Số 27/11 là **−13**, đo lại ở đúng hai mốc đó vẫn lệch +5,9 / +9,6 ⇒ bù **không lặp lại được** giữa hai lần đặt bìa | `board_new.h`; **chỉnh được lúc chạy** bằng `tof bu <mm>` → `tofbu.h` / `tofbu.cpp`, khoá NVS `"tofbu"`, khoảng `TOF_BU_MIN/MAX_MM` ±50 trong `config.h` | chốt 2026-11-28 (bản 1.2.0); số liệu `data/2026-11-28/README.md` §7 và `data/2026-11-27/README.md` |
| `I2C_TIMEOUT_MS` | 50 ms (`Wire.setTimeOut`, = mặc định core 2.x – ghi rõ để không treo `loop()`) | `config.h` (dùng trong `i2c_bus.cpp`, `tof.cpp`) | thêm 2026-11-21 |
| `TOF_WARN_MM`, `TOF_STOP_MM`, `TOF_RESUME_MM` | **250 / 200 / 250** mm | `config.h` (dùng trong `safety.cpp`) – **chuyển từ `board_new.h` ngày 2026-11-21**, số cũ 150 / 200 đã bỏ | người dùng chốt 2026-11-21 |
| `TOF_MEDIAN_N`, `TOF_MAX_VALID_MM`, `TOF_BUDGET_US`, `TOF_PERIOD_MS`, `TOF_FAIL_MS`, `TOF_RETRY_MS` | 3 mẫu / 2000 mm / 33 000 µs / 50 ms / 1000 ms / 2000 ms | `config.h` (dùng trong `tof.cpp`, `safety.cpp`) | thêm 2026-11-21 |
| `TOF_BUZZ_FAR_MM` / `_STEP_MM` / `_HYST_MM` / `_PERIOD_MS[3]` / `_PAUSE_MS` / `_STOP_BEEPS` / `_STOP_ON_MS` / `_OFF_MS` | 300 / 100 / 3 mm / 1000, 500, 100 ms / 30 000 ms / 3 / 100 / 100 ms | `config.h` (lõi `tofbuzz_core.h`, test `test_tofbuzz`) | duyệt 17/12/2026 (chưa nạp): kêu khi `RUN`, hoặc `PAUSE` vì ToF ≤ 30 s. Đường dừng chỉ xét khi lệnh đặt là tiến: `tof_gate_core.h`, test `test_tofgate` |
| `TURN_MAX_MRAD` | 3142 | `config.h`; `pi_map/esp_ctl.py` giữ cùng số | 1.5.0 |
| `TOF_OFFSET_MM` | **−21** (đo xong 2026-11-28; chỉnh lúc chạy bằng `tof bu`) | `board_new.h` | xem hàng ở mục trên |
| `POWER_READ_PERIOD_MS` | 200 ms (cùng nhịp `BATT_READ_PERIOD_MS`) | `config.h` (dùng trong `power.cpp`) | thêm 2026-11-24 (bản 5.22) |
| `I2C_LOST_N`, `I2C_LOST_REPEAT_MS` | 3 lỗi **liên tiếp** → MẤT KẾT NỐI · nhắc lại `$EVT,I2C_LOST` mỗi 60 000 ms | `config.h` (dùng trong `i2c_health_core.h`, `i2c_health.cpp`) | thêm 2026-11-24 (bản 5.22) |
| `INA_SHUNT_OHM`, `INA_MAX_A` | 0,1 Ω / 3,2 A – **CHƯA hiệu chuẩn** (`TODO đo lại`): áp bus tin được, **dòng chỉ để so sánh tương đối** | `board_new.h` | chờ đo (PHA A) |
| `T09_LAP_PCT[]`, `T09_LOOPS`, `T09_WP_N` | 25 / 50 / 75 / 100 % của **`V_XE_MAX` đang dùng** · 2 vòng/lượt · 6 điểm hình số 8 | `config.h` (dùng trong `t09_power.cpp`) | thêm 2026-11-24 (bản 5.22) |
| `BATT_WARN_MV`, `BATT_CRIT_MV`, `BATT_HYST_MV`, `BATT_CLEAR_MV` | **3400** / **3300** / 100 / **3500** mV (**pin 1S**) | `config.h` (dùng trong `batt_core.h`, `battery.cpp`) | sửa 2026-11-18 (trước ở `board_new.h`, số 3S 10500 / 9900); `BATT_CRIT_MV` 3400 → **3300** ngày 2026-11-19; `BATT_WARN_MV` 3500 → **3400** ngày 2026-11-28 (bản 1.3.0 hạng mục C, người dùng duyệt) ⇒ `BATT_CLEAR_MV` 3600 → **3500**. Hai ngưỡng đổi được lúc chạy bằng `vbat thr` (NVS `"vbthr"`, `vbatthr.h`); đây chỉ là **mặc định** |
| `VBAT_THR_MIN_MV`, `VBAT_THR_MAX_MV`, `VBAT_THR_MIN_GAP_MV` | 3100 / 3700 / 50 mV | `config.h` (lõi `battThrOk()` trong `batt_core.h`) | hàng rào lệnh `vbat thr` – bản 1.3.0 hạng mục C (2026-11-28). Chặn gõ nhầm, **không** để tắt báo pin |
| `BUZZ_WARN_BEEPS/_ON_MS/_OFF_MS`, `BUZZ_CRIT_ON_MS/_OFF_MS` | **5 / 200 / 300 ms** · **250 / 250 ms** | `config.h` (dùng trong `batt_core.h`) | thêm 2026-11-18; **đổi 2026-11-24 (bản 5.23)** theo bảng còi 5 mức: BAT1S_LOW 3→5 tiếng, nghỉ 500→300 ms; BAT1S_CRIT 500/500→**250/250 ms** |
| `BAT3S_LOW_MV`, `BAT3S_CRIT_MV`, `BAT3S_HYST_MV` | **10 500 / 9 900 / 400 mV** (pin 3S) | `config.h` (dùng trong `motbatt_core.h`, `motbatt.cpp`) | thêm 2026-11-24 (bản 5.23) |
| `BAT3S_MEDIAN_N`, `BAT3S_CRIT_HOLD_MS`, `BAT3S_IDLE_MS`, `BAT3S_IDLE_PWM_PCT` | 5 mẫu / **5 000 ms** / **2 000 ms** / 1 % | `config.h` (dùng trong `motbatt_core.h`) | thêm 2026-11-24 (bản 5.23); số đo PHA A: pha sụt ≥ 500 mV dài 3,0 s, áp hồi phục sau khi dừng bánh 0,1–0,2 s |
| `BUZZ_BAT3S_CRIT_ON_MS/_OFF_MS`, `BUZZ_BAT3S_LOW_BEEPS/_ON_MS/_OFF_MS`, `BUZZ_BAT3S_LOW_REPEAT_MS` | 500 / 500 ms · 3 / 200 / 300 ms · 20 s | `config.h` (dùng trong `battery.cpp`) | thêm 2026-11-24 (bản 5.23) |
| `BUZZ_WARN_REPEAT_MS` | **20 s** (trước 30 s) | `config.h` (mốc lặp ở `battery.cpp`, **không** ở `batt_core.h`) | **thêm 2026-11-21**: chuỗi tiếng BAT1S_LOW **lặp mỗi 20 s** (30 → 20 s ngày 2026-11-24, bản 5.23) cho tới khi hết WARN (trước đó chỉ kêu 1 lần lúc vừa vào mức → 21/11 22:33 Pi sập mà không ai nghe báo). Nhịp lặp theo **mức hiệu lực** nên `bt low` cũng lặp. CRIT không đổi |
| `BATT_FORCE_TTL_MS` | **70 s** (trước 30 s) | `config.h` (dùng trong `battery.cpp`) | **đổi 2026-11-21** (người dùng duyệt): một lần `bt low` phải đủ dài để nghe ≥ 2 lần nhắc lại (`static_assert` canh điều này) |
| `BATT_READ_PERIOD_MS`, `BATT_ADC_SAMPLES`, `BATT_ADC_BURST`, `BATT_SAMPLE_GAP_MS`, `BATT_CONFIRM_N`, `BATT_EVT_REPEAT_MS` | 200 ms / 64 mẫu / 4 mẫu / 3 ms / 5 lần / 30 s | `config.h` (dùng trong `power.cpp`, `battery.cpp`) | thêm 2026-11-18 |
| `PI_LOST_MS`, `BUZZ_PILOST_ON_MS`, `BUZZ_PILOST_OFF_MS`, `PI_LOST_TEST_MS` | **60 000 ms (1 phút)** / 10 ms / **200 ms** / 20 000 ms | `config.h` (dùng trong `pilost_core.h`, `safety.cpp`, `battery.cpp`) | thêm 2026-11-21; **đổi 2026-11-24 (bản 5.23)**: ngưỡng còi 300 000 → 60 000 ms, nhịp nghỉ 100 → 200 ms. **Tên `PI_LOST` GIỮ NGUYÊN** (không đổi thành UART_LOST, `$EVT` phía Pi không đổi) |
| `VBAT_GAIN` (= `VBAT_R_TOP_KOHM` + `VBAT_R_BOT_KOHM` / `VBAT_R_BOT_KOHM`) | **1,909** (R30 20 kΩ / R31 22 kΩ, sửa tay 2026-11-18) | `board_new.h` | đo 2026-11-18 (trước 5,545 với 100k / 22k) |
| `VBAT_CAL_RAW1/MV1`, `VBAT_CAL_RAW2/MV2` | 0 = CHƯA hiệu chuẩn → dùng `VBAT_GAIN` | `board_new.h` | chỗ điền số sau khi đo đồng hồ |

> **Extrinsic đang dùng:** x_m **0,143** · y 0 · z **0,310 m** · roll **−0,45°** · pitch **0°** · yaw **−1,1°** (nguồn: x, z đo thước 20/12/2026, roll và yaw ước lượng lại từ 8 vị trí 28/12/2026). Lịch sử – chốt 03/12: z 0,255 m · roll +0,7° · pitch −14,8° · yaw 0°. Trước 03/12: x_m 0,096 · y 0 · z 0,285 m · roll −1,1° · pitch −11,1° · yaw 0°. Hai hạn chế:
> - bộ tham số chốt từ 3 mẫu, KHÔNG phải quy trình Ghi mẫu 30 khung/mẫu;
> - 3 mẫu chụp khi tâm tag chưa nằm trong ±10 px của điểm chính (lệch dọc 19-49 px), nên độ bất định còn lớn; roll kém chắc nhất, phân tán ±0,65°.

Xe mới (`board_new.h`), số chốt 2026-11-16: `ENC_CPR_L/R` 1760 · `ENC_R_INVERT` 1 (L 0) · `MOTOR_DEADBAND_L/R` 64/255
(25,1 %) · `BENCH_MAX_RPM` 60 · PID tốc độ 0,5 / 0,8 / 0 · `MM_PER_COUNT_L/R` **0,11572 / 0,11683** (3 lượt `fwd 800`
trên sàn) · `WHEEL_BASE_MM` **169** (đo thước, TẠM – chờ quay 360° / UMBmark) · `GYRO_SCALE_CORR` **1,027** ·
`GYRO_MOVE_BIAS_DPS` **0,06 °/s** (chốt 2026-11-21, bước 7 UMBmark `sq 600`, `data/2026-11-21/README.md` mục 7; số
−0,63 điền sáng cùng ngày đã bác – đó là xe cong thật khi đi thẳng). Bước 7 xe mới ĐẠT vị trí (hướng cw còn mở);
`ODOM_GYRO_WEIGHT` còn TODO.

**Bước 8 xe mới (2026-11-21, firmware `new_t08_path_map` đang nạp trên ESP):** 8.0 an toàn trên bàn **15/15 ĐẠT**
(ToF + cản va chạm + pin cạn đều hoạt động trong `new_t07_odom_map` / `new_t08_path_map`) · 8.1 cổng POSE
**ĐẠT 5/5** · 8.2 `goto 615 125` **ĐẠT 11 mm** · 8.3 `goto 615 625` **ĐẠT 29,6 mm** · 8.4 `goto 1115 125` →
**`NAK RANGE` ĐẠT**, lượt `goto 865 125` **NGHI ĐO NHẦM** (phải chạy lại độc lập) · 8.5 / 8.6 / 8.7 **chưa thử**.
Số đo: `data/2026-11-21/README.md` mục 8.0–8.4.
Chân xe mới khớp sơ đồ PCB1 (PLAN 5.16, `docs/BRINGUP_NEW_PCB.md`): motor phải 32 / 33, trái 25 / 26; ESP-GPIO23 (PI_PWR_CUT) INPUT, `HAS_PI_PWR_CUT` = 0; `PIN_VBAT_ADC` 36. **Lưu ý đọc:** ESP-GPIO23 nói ở đây là chân của **ESP32**, không liên quan Pi-GPIO23 (chân Pi đó đã bỏ ở bản 5.20). **Áp pin (sửa 2026-11-18):** pin xe mới là **1S Li-ion** (trước 3S); cầu chia sửa tay R30 = 20 kΩ / R31 = 22 kΩ
→ `VBAT_GAIN` = 42/22 = 1,909; đọc bằng `adc1_get_raw()` + `esp_adc_cal` (`HAS_VBAT_ADC` = 1, `#if` chỉ trong `power.cpp`).

## 8. Quy ước

- L = bánh TRÁI vật lý, R = bánh PHẢI ở mọi tầng (`test_lr`).
- PID → driver: % (−100…100). Bên trong SI / mm; trên UART: mm, mrad, ms. Độ chỉ dùng trong log, CSV, lệnh gõ tay.
- Phần cứng chỉ trong `board_*.h`; `#if BOARD_*` chỉ trong `board.h`; `#if HAS_*` chỉ trong driver; `#if RUN_MODE_*`
  chỉ trong `config.h`. Kiểm bằng `tools/check_rules.sh`.
- Chế độ chạy: `_bench` (kê bánh, trần `BENCH_MAX_RPM`), `_map` (sàn, trần **`V_XE_MAX`** qua `vmax`, kiểm biên), không cờ
  = NONE (không chạy motor).
- Chương trình phía Pi chỉ dùng `esp.sock` / PTY, không mở cổng serial.
- Tắt nguồn ESP khi nghỉ: gõ `Agvrun 0` (không `systemctl stop agv-link`); bắt đầu làm việc với xe: `Agvrun 1`.

## 9. Kiểm tra

Số test chạy ngày 2026-11-18 (tất cả đạt):

```bash
cd ~/codes_AGV/ESP32_AGV && pio test -e native && tools/check_rules.sh   # 78 test  + check_rules ĐẠT
cd ~/codes_AGV/pi_link && python3 -m unittest discover -s tests          # 201 test
cd ~/codes_AGV/pi_nav  && python3 -m unittest discover -s tests          # 170 test (gồm tagview; 8 test JS cần py_mini_racer, không có thì skip)
cd ~/codes_AGV/pi_map  && python3 -m unittest discover -s tests          # 98 test
```

Build: 23 env trong `platformio.ini` (thêm `new_t00_uart_ab`, `new_t02_io` từ 2026-11-15/16). Build toàn bộ mất
> 10 phút → chỉ build env cần nạp + `native`; build toàn bộ khi đổi `board_*.h` / kiến trúc.

## Chờ POSE ở mốc (web 1.7.0)

`localize.py` → `~/agv_link/pose_last.json` (seq, tin cậy, id, khoảng cách, pose xe x/y/θ từ 04/12) · `live_state.py` (đứng yên theo từng `$ODO`,
`$ACK,POSE` + `$EVT,POSE_FIX`) → `ctl_lotrinh._wait` → `GOTO` / `TURN` kế. Hết giờ không có POSE và có tag trong `quet_tag_r_m` (mặc định 1,0 m): `ctl_lotrinh._quet` gửi `TURN` tìm tag (2.1.0, `tag_predict.TagPredictor.quay_toi`, công tắc `quet_tag`).

| Hằng số | Giá trị | Nơi khai báo |
|---|---|---|
| `v_mm_s` / `w_mrad_s` / `t_on_ms` / `t_max_ms` | 10 / 30 / 500 / 1500 (`t_max_ms` đổi từ web, 0..2000) | `pi_map/cho_on_dinh.json` |
| `min_dist_m` / `max_dist_m` / `min_edge_px` / `min_border_px` | 0,40 / 1,75 / 40 / 2 | `pi_nav/navconfig.py` |
| `POSE_INFO_NAME` / `POSE_INFO_KEEP` | `pose_last.json` / 8 | `pi_nav/localize.py` |
| `TEP` / `MOI_S` (pose tham khảo, chỉ điền ô trên AGV Map, không gửi ESP) | `pose_tk.json` / 5 s | `pi_nav/tham_khao.py` |
| Cờ "đã nạp bảng tag" (1.8.2): `ACK_PREFIX` / `TAG_ACK_NAMES` / `TAG_ACK_TIMEOUT_S` | `~/agv_link/tags_ack_{agv-loc,agv-tag}.json` `{ver, t, loi}` / 2 dịch vụ / 15 s | `pi_nav/navconfig.py` (ghi), `pi_map/app.py` (chờ; thiếu cờ → trả `apriltag.yaml` cũ) |

## Né chướng ngại phía Pi (web 1.6.0)

Hình vẽ (`~/agv_maps/chuong_ngai/`) → `pi_map/lap_duong.py` (ô / cạnh chặn, wavefront, điểm rẽ) → `ctl_lotrinh.py`
(`GOTO` từng điểm rẽ) → `esp_ctl.py`. Firmware không đổi.

| Hằng số | Giá trị | Khai báo |
|---|---|---|
| bán kính xe / lề | 150 / 50 mm (đo tay 03/12 / duyệt 03/12) | `pi_map/tranh_vat.json` |
| tâm trục → mặt ToF | 130 mm (đo tay 03/12) | `pi_map/tranh_vat.json` |
| `LECH_TAM_MM` / `LECH_DOAN_MM` | 30 / 60 mm | `pi_map/lap_duong.py` |
| `POSE_MOI_S` / `RE_MAX` | 2 s / 30 | `pi_map/ctl_lotrinh.py` |


- **Vật cản tự phát hiện (2.0.0, phía Pi):** `$EVT,PAUSE,TOF|BUMP` (+ `LIMIT,L|R[,<hướng>]`; từ 2026-12-20 ô của cản SAU nằm sau xe, nhãn `cản TT|TP|ST|SP`, không rõ hướng → `cản ?`) → `pi_map/vat_tu_dong.py` thêm một
  ô vào chướng ngại của bản đồ đang dùng; không gửi gì tới ESP. Chi tiết: `pi_map/README.md`.

- **Tự né (2.8.0, phía Pi, mặc định tắt):** PAUSE `TOF` giữa lượt → `pi_map/tu_ne.py` chờ 0,5–30 s rồi tự gửi `GO` (ToF đã nhả, bit
  `ERR_OBST` của `$STA`) hoặc lập lại đường và gửi `GOTO`; mốc bị ô ToF chặn → bỏ qua, `GOTO` mốc kế; không né được thì giữ PAUSE. Hằng số `CHO_MIN_S` / `CHO_MAX_S` /
  `CHO_MAC_DINH_S` / `HUONG_VAT_DO` ở `tu_ne.py`. Không đổi giao thức. Chi tiết: `pi_map/README.md`.
- **Ô vật cản tự động và CAUTION (2.8.0, phía Pi):** ô ToF / cản chỉ chặn đúng ô của nó khi lập đường (`lap_duong.o_tu_dong`), vật vẽ tay
  vẫn nở 200,5 mm; xe ở 8 ô quanh → `caution` trong `/api/live`, nhãn vàng cam, `CAUTION_VAO` / `CAUTION_RA` ở CSV lượt. Không gửi gì tới xe.

### Đặt tốc độ từ web (2.8.0, 24/12)

`/api/ctl/gia_toc` {ten, so | mac_dinh} (`acc` / `dec`), `/api/ctl/toc_do_quay` {do_s | mac_dinh} (`wtay`): cùng luật khoá với ô Tốc độ. `toc_do` nhận thêm
`nang_tran` (gửi `vmax`, chờ `$LOG`, rồi `v`) và `ve_200`; quá trần mà thiếu cờ → 409 `QUA_TRAN`.
`/api/ctl/toc_do` → `ctl_lotrinh.dat_v` (chỉ khi không có lượt chạy và `$STA` là IDLE / DONE / READY; RUN / PAUSE → 409) →
`esp_ctl.set_v` → dòng chữ `v <mm/s>\n` → `t08_path.cpp onRaw`. Xác nhận bằng `$LOG v <số> mm/s`; ESP kẹp về `vmax`. Trần trên web =
`vmax` nghe được từ `$LOG` (`live_state`), chưa nghe thì `V_XE_MAX_MM_S`. Terminal không đi qua đây.

### Đặt pose từ web (2.0.0, 04/12)

`/api/ctl/pose` → `ctl_lotrinh.dat_pose` (DONE / IDLE / PAUSE) → `esp_ctl.set_pose` → dòng chữ `pose x_mm y_mm độ\n` →
agv-link → `t08_path.cpp onRaw` → `navSetPoseManual`. Xác nhận bằng `$LOG pose x … y … th …` cùng số (không có ACK).

