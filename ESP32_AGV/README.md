# ESP32_AGV — firmware chung cho xe cũ và xe mới

Một project PlatformIO cho **cả hai xe**. Kế hoạch đã duyệt: `../docs/PLAN_AGV_NEW.md` (bản 5.14). Kiến trúc: `../docs/ARCHITECTURE.md`. Tổng quan dự án: `../README.md`.
Platform khoá `espressif32 @ 6.13.0` (Arduino-ESP32 core 2.0.17). Build và nạp trên Raspberry Pi (Linux).

## Quy ước phiên bản (người dùng chốt 2026-11-28)

`FW_VERSION` trong `include/config.h` là **nguồn duy nhất**; `$BOOT` phát ra đúng số đó. Chỉ **ba số**
`x.y.z`, **không có mức thứ tư** (không viết `1.0.0-1`, `1.0.1-3`…):

| Số | Tăng khi |
|---|---|
| **z** | hiển thị, đường dẫn, tương tác |
| **y** | logic, mã lệnh nhỏ, hàm con |
| **x** | thay đổi lớn về thuật toán / mã nguồn / kiến trúc (gồm cả các bản `y`, `z` tích luỹ) |

Phần việc bên trong một phiên bản gọi là **“hạng mục A, B, C…”**, không gắn vào số phiên bản. Hiện tại:
**1.3.0** (`new_release`, **đã nạp 28/11 22:00**, log `$BOOT` 1.3.0 ngày 02/12 14:47); **1.1.0** đã nạp 2026-11-28 (`$BOOT,69,1.1.0`).
Tag `v1.0.0`–`v1.3.0` đã có (`docs/LICH_SU_PHIEN_BAN.md`).
**Mã trong repo là 1.5.0** (03/12/2026, **đã nạp 03/12 16:36, đang thử trên kê, chưa thử sàn**): thêm khung `$TURN`, còi ToF theo khoảng cách –
`docs/releases/v1.5.0.md`.
**17/12: xe chạy 1.7.0** (nạp 17:27; phòng tới 12 × 12 m, còi ToF 3 mức) – `docs/releases/fw-v1.7.0.md`.
1.8.0 (`ROOM` hỏi – đáp): đã build + vào kho, chưa thấy bằng chứng đã nạp – `docs/releases/fw-v1.8.0.md`.
**Trên xe (từ 30/12/2026): 1.8.6-giu**, bản thử nghiệm. Thêm lệnh `$JOG`: nhấn giữ nút trên AGV Map để lái tay, thả là dừng
(`include/jog_core.h`, test `test_jog`). Ngày 31/12, đang giữ nút thì chạm cản trước, `STOP` và mất kết nối trang web đều dừng được xe.
Trước đó: **1.8.5-quay** (29/12/2026). `$TURN,…,TAY` (nút "Xoay tại chỗ") quay tới ±100 vòng khi cách biên từ 200 mm, tốc độ
quay riêng bằng lệnh `wtay` (30…200 °/s, chỉ RAM), hạn giờ tính theo góc; gyro lỗi hoặc bão hoà thì `PAUSE`. Ngày 29/12, đang quay
nhiều vòng thì `STOP` và chạm cản đều dừng được xe. `$TURN` không có `TAY` vẫn ±180° và 350 mm.
Trước đó: **1.8.3-bien** (từ 26/12/2026). Thêm lệnh `$EXIT`: tiến thẳng ra khỏi vùng sát biên, tối đa 300 mm ở 60 mm/s,
kiểm luật mỗi 20 ms (`include/exit_core.h`, test `test_exit`). Nhật ký ngày 26 và 28/12 ghi 5 lần tới `DONE`
và 5 lần dừng giữa chừng (`PAUSE` 2, `STOP` 1, chạm cản 1, ToF 1). Vẫn là bản thử nghiệm.
Trước đó: **1.8.2** (nạp 24/12) thêm trường cuối `<tof_mm>` cho `$EVT,PAUSE,TOF`; **1.8.1** (nạp 20/12) cho khung xe 4 cản, gồm cả 1.8.0.
Các mục "bản 1.3.0" bên dưới mô tả bản 1.3.0 (bản trước).
(sửa 03/12/2026, căn cứ: sổ bàn giao mục 29/11 và CHANGELOG hạng mục E ghi lượt nạp 22:00 ngày 28/11; `$BOOT,71,1.3.0` ngày 02/12 14:47:17 xác nhận xe chạy 1.3.0)
Đồ án chốt ở **2.0.0** (phía Pi; firmware 1.5.2 là thành phần). Các mốc `5.x-n` trong `docs/` là sơ đồ **PCB / đường
liên kết Pi–ESP**, không phải phiên bản firmware. Chi tiết: `docs/PLAN_AGV_NEW.md` mục đầu.

## File dùng chung và file riêng từng xe

| Loại | File | Ghi chú |
|---|---|---|
| **Riêng xe cũ** | `include/board_old.h` | Chân, cờ `HAS_*`, hằng số đo trên xe cũ, ma trận trục MPU (lắp xoay 90°). Chọn bằng `-DBOARD_OLD` |
| **Riêng xe mới** | `include/board_new.h` | Như trên cho xe mới. Chọn bằng `-DBOARD_NEW` |
| Chọn bo | `include/board.h` | Chỗ duy nhất có `#if BOARD_OLD / BOARD_NEW` |
| Dùng chung | `include/config.h` | Hằng số thuật toán / quy ước (watchdog, trần tốc độ, lưới 11 × 8 trong mảng `MAX_GRID`…) |
| Dùng chung | `src/*.cpp`, `include/*.h` còn lại | Motor, encoder, PID, IMU, giao thức, an toàn… Không rẽ nhánh theo bo |
| Driver thiết bị tuỳ chọn | `src/power.cpp`, `src/tof.cpp`, `src/io.cpp` | Chỉ ở đây mới có `#if HAS_*` (gồm `HAS_VBAT_ADC` trong `power.cpp`). Nơi khác dùng `xxxAvailable()` |
| Theo dõi áp pin + còi báo | `include/batt_core.h` (logic thuần), `src/battery.cpp` | Pin **1S Li-ion** xe mới: đọc `VBAT_ADC` theo chùm (64 mẫu / 200 ms, KHÔNG chặn), lọc 5 lần đọc liên tiếp, trễ trợ 100 mV, còi 3 tiếng / kêu liên tục bằng máy trạng thái `millis()`; gửi `$PWR` + `$EVT,LOWBAT` / `BATT_CRIT`. Ngưỡng + mẫu kêu trong `config.h`, hệ số cầu chia + 2 điểm hiệu chuẩn trong `board_new.h` |
| Firmware thử | `src/hwtest/tNN_*.cpp` | Dùng chung 2 xe; mỗi env build đúng 1 file |
| Unit test | `test/` | Env `native`, so golden với code cũ `../ESP32_AGV_old/` (chỉ đọc) |
| Công cụ | `tools/check_rules.sh`, `tools/flash_usb.sh`, `tools/flash_new.sh` + `tools/flash_gpio.py`, `tools/fwstore.py` | `flash_new.sh` = 1 lệnh cho xe mới (có USB → `flash_usb.sh -N`, không → UART4 + EN/IO0); `flash_usb.sh` từ chối tên `new_*` / `fm*` nếu thiếu cờ `-N`; `fwstore.py` = kho firmware `firmware/fm<x.y.z>` |
| Phân tích (Pi) | `../analysis/agv_rec.py`, `../analysis/plot_speed.py`, `plot_move.py`, `seg_check.py` | Ghi `$CSV` → `~/codes_AGV/data/<ngày>/`, vẽ PNG + bảng `.md` |

## Chế độ chạy (mọi bước có motor)

| Chế độ | Cờ / hậu tố env | Trần RPM bánh | Dùng khi |
|---|---|---|---|
| **BENCH** – kê bánh | `-DRUN_MODE_BENCH=1`, `_bench` | `BENCH_MAX_RPM` (`board_*.h`, = rpm `sweep` ở 40 %: **100**) | Xe trên không: motor, encoder, PID (thử ở 30 % / 70 % rpm tối đa) |
| **MAP** – trên bản đồ | `-DRUN_MODE_MAP=1`, `_map` | **`V_XE_MAX`** đang dùng (lệnh `vmax`; mặc định **200 mm/s = 50,5 rpm** trên xe cũ) (`wheelMmPerEncRev()`: `MM_PER_COUNT_*` × `ENC_CPR_*`); chưa có odometry: mỗi lần ≤ 5,7 s, không `sweep` | Xe chạy sàn, bản đồ chính thức (2026-11-14): gốc = điểm xuất phát, biên x −1,51…1,355 m (tường thật), y −1,0…1,2 m (giới hạn tạm), lưới 11 × 8 ô, không vật cản (`MAP_OBST_N` = 0 trong `config.h`); tâm xe cách biên / vật cản ≥ 0,2 m, quay tại chỗ ≥ 0,35 m; dừng khi vi phạm (khi có odometry). Bảng tag: `pi_nav/config/apriltag.yaml` |
| NONE | không cờ | 0 – lệnh motor bị từ chối | t00, t01, t02 |

Cả hai chế độ: watchdog 500 ms, `SETPOINT_TTL_MS`, ≤ 10 s mỗi lần chạy. `TEST_MAX_PCT` = **100** từ
2026-11-28 (người dùng duyệt gỡ trần 40 %) – nay chỉ còn là kẹp ±100 % của phần cứng; trần tốc độ là
**`V_XE_MAX`** (lệnh `vmax`). Chế độ in trong `$BOOT` (trường cuối) và lệnh `info`. `#if RUN_MODE_*` chỉ có trong `include/config.h`.

## Env và trạng thái

> **ENV PHÁT HÀNH DUY NHẤT = `new_release`** (bản **1.3.0** – beta cuối, **đóng băng tính năng**
> 2026-11-28, hạng mục D). **Mọi env khác trong bảng dưới là THỬ NGHIỆM – KHÔNG PHÁT HÀNH:** chúng bật
> `-DPROTO_ALLOW_NO_CS=1` (nhận khung **không** có `*CS`) và/hoặc chỉ biên dịch một bước thử, nên không
> được dùng để chạy demo hay giao cho người khác. `platformio.ini` đánh dấu từng env; `default_envs`
> trong đó chỉ là env của lệnh `pio run` không tham số, **không** phải env phát hành.
> Tài liệu phát hành: [`docs/RELEASE_1.3.0.md`](../docs/RELEASE_1.3.0.md).

| Bước | Xe cũ | Xe mới | Chế độ | Nội dung | Trạng thái (xe cũ) |
|---|---|---|---|---|---|
| 0 | `native` | `native` | – | Unit test trên Pi, không cần xe | **Đạt 166/166** (2026-11-28, bản 1.0.0: thêm `test_expect` 15 bài – bộ đếm điểm kỳ vọng, `test_vbatcal` 10 bài – nhập điểm hiệu chuẩn VBAT, `test_turnfix` 7 bài – nguyên nhân D-6 / D-7) |
| 0 | `old_t00_pins` | – | NONE | Tìm chân encoder thuộc bánh nào (quay tay, tắt pin 3S) | **Đạt** 2026-11-12: trái = 36/39, phải = 35/34 |
| 1 | `old_t01_i2c` | `new_t01_i2c` | NONE | Quét I2C, WHO_AM_I, MPU thô / theo trục xe, `stress` (tắt pin 3S) | **Đạt** (đã chạy; người dùng xác nhận 2026-11-13: bước 0–6 đã chạy và đạt) |
| 2 | – | `new_t02_io` | NONE | Cản (chống dội 20 ms, đếm lần nhấn), còi 100 ms, GPIO23 chỉ đọc, `vbat` (ADC GPIO36, pin **1S**, in raw + **chế độ hiệu chuẩn** DANH DINH / 1 DIEM / 2 DIEM), `bt <none\|low\|crit>` (ép mức báo pin để **nghe mẫu còi thật**, tự về none sau 30 s), `sens` (INA219 + ID VL53L0X) – chỉ xe mới | **ĐÃ NẠP 2026-11-18 ~22:00 qua GPIO**. Lệnh: `help`/`st`/`im`/`beep`/`vbat`/`bt`/`sens`; tiêu chí: `docs/BRINGUP_NEW_PCB.md` mục G2 2c, G6 |
| 3 (+ đầu 4) | `old_t03_encoder_bench` | `new_t03_encoder_bench` (khung) | bench | PCNT 4x; hiệu chuẩn CPR lặp (trung vị, spread ≤ 1,5 %); chốt chiều motor/encoder | **Đạt (CPR tạm)** 2026-11-12: L 2036, R 2044; `MOTOR_L_INVERT` 1 |
| 4 | `old_t04_motor_bench` | `new_t04_motor_bench` | bench | Motor hở vòng, deadband, tần số | **Đạt** theo xác nhận bước 0–6 (chiều motor ở t03, deadband + rpm bằng `sweep` của t05); file `t04_motor.cpp` vẫn là khung |
| 5a | `old_t05_speed_bench` | `new_t05_speed_bench` | bench | PID tốc độ kê bánh: `sweep`, `step`, `spd`, `pid`; CSV qua `analysis/agv_rec.py` | **ĐẠT** 2026-11-12: Kp 0,5 / Ki 0,8 / Kd 0; step 40/70 rpm e_xl ≤ 1,7 %, vọt lố ≤ 8,7 %, t_xl 0,32 s; deadband 16–18 %, ~101–106 rpm ở 40 % |
| 5b | `old_t05_speed_map` | `new_t05_speed_map` | map | Cùng firmware, trên sàn, trần 200 mm/s, ≤ 5,7 s/lần (5,8 s trước 2026-11-14) | **Đạt** (người dùng xác nhận 2026-11-13: bước 0–6 đã chạy và đạt) |
| 6 | `old_t06_move_map` | `new_t06_move_map` | map | Trên sàn: `fwd <mm>`, `turn <độ>` (PID tốc độ + profile hình thang 140 mm/s, cân bằng count 2 bánh), `calib` → `real` / `realdeg`; CSV `MOVE`, vẽ bằng `analysis/plot_move.py` | **ĐẠT** 2026-11-12 (sàn, 140 mm/s): mm/count 0,1164, B 157 mm; `fwd 500` → 510–520 mm (≤ 2 %), lệch hướng < 1°; `turn 360` lố 0°; gyro Z 356,05° (thấp 1,1 %); trôi phanh ~10 mm |
| 7 | `old_t07_odom_map` | `new_t07_odom_map` | map | Odometry x, y, θ (encoder + gyro Z): `pose [x y độ]`, `sq <mm> [cw]` + `go`, `gk`, `gw`, `v`; pose mỗi 100 ms (`$CSV,ODOM`), sai số đóng vòng (x, y, θ); pose mặc định (0, 0, 0) = gốc = điểm xuất phát; `sq` kiểm tra trước 4 cạnh + 4 góc theo tường / vật cản | Thêm 2026-11-13 (PLAN bản 5.10): `stat [0]`, quay theo hướng hợp nhất (gyro chính), ZUPT, log `SLIP`, CSV có `cntL,cntR,pwmL,pwmR`; env kê bánh `old_t07_odom_bench` (`gw` = 0). **Chạy sàn 2026-11-13: 2 lượt ccw hợp lệ, cw1 loại; firmware 5.10: 3 ccw + 3 cw đạt (≤ 22 mm, ≤ 4°), không còn nhảy encoder; hiệu chuẩn 5.11 (`gk` 1,009, `gb` 0,08, mm/count L 0,1167 / R 0,1161, lệnh `gb`). **ĐẠT 2026-11-13 (PLAN 5.12)**: đo hướng ±0,3° → bias gyro khi chạy là ảo, `GYRO_MOVE_BIAS_DPS` = 0; với `gb` 0: thực ≤ 25 mm, ≤ 0,5° (`odom_151010`, `odom_151403`); chờ 1 ccw + 1 cw xác nhận bản nạp 5.12** (xe mới: khung chung, chưa thử). **Thêm 2026-11-21 (chỉ env `new_t07_odom_map` / `new_t08_path_map`):** cản va chạm nhấn → dừng motor ≤ ~25 ms + `$EVT,LIMIT,<L\|R>` + còi 500 ms; pin cạn → dừng motor + còi; lệnh gõ tay mới **`vbat`** (chỉ in) và **`bt <none\|low\|crit>`** (ép mức báo pin để thử còi + đường dừng; mV đo không đổi, tự hết sau 30 s). Xe mới bước 7 (2026-11-21): chốt `GYRO_SCALE_CORR` **1,027**, `GYRO_MOVE_BIAS_DPS` **0,06** (số −0,63 điền trước đó bị bác); **ĐẠT vị trí** ccw 29 mm / −0,7°, cw 14 mm / +7,7° (hướng cw còn mở) – `data/2026-11-21/README.md` mục 7. **ToF VL53L0X (cùng ngày):** trung vị 3 mẫu < **200 mm** khi ĐANG TIẾN → dừng xe, < **250 mm** → còi; mất cảm biến → `$EVT,TOF_FAIL`; lệnh **`tof on\|off\|info`**. **Phát hiện mất Pi (cùng ngày, chưa nạp):** không có khung hợp lệ nào ≥ **5 phút** (`PI_LOST_MS`) → `$EVT,PI_LOST` + **còi nhịp 10 ms / 100 ms** liên tục; có khung lại → tự im + `$EVT,PI_BACK,<giây>`; **không dừng motor**; lệnh **`pl [test\|none]`** (`pl test` ép 20 s để nghe còi trên bàn) |
| 8 | `old_t08_path_map` | `new_t08_path_map` | map | `$POSE` của Pi qua cổng chặn nhảy (`pose_fix_core.h`) + `$GOTO,seq,x_mm,y_mm` (wavefront trên 54 ô, follower quay → đi thẳng tới tâm ô); `$ODO` 20 Hz, `$STA` (+ `loc`), `$EVT`; gõ tay: `pose`, `goto`, `go`, `pause`, `stop`, `path`, `fix on\|off`, `fake x y độ`, `v`, `dwell`; `$CSV,NAV` | **Code xong 2026-11-13 (PLAN 5.13), test native đạt. 8.1 ĐẠT 6/6 (firmware `cf0c267`, pin tắt); 8.2 → 8.6 chưa thử** – lệnh thử: mục "Thử bước 8" (xe mới: build được, chưa thử). **Thêm 2026-11-21:** cản va chạm → `navPause("BUMP")` + `$EVT,LIMIT,<L\|R>` + còi; pin cạn → `navPause("BATT")`; vật cản ToF < **200 mm** khi đang tiến → `navPause("TOF")`; lệnh `vbat`, `bt <none\|low\|crit>`, `tof on\|off\|info`, **`pl [test\|none]`** (phát hiện mất Pi 5 phút → còi + `$EVT,PI_LOST` / `PI_BACK`, **không** dừng motor) – như t07. **Thêm 2026-11-24 (bản 5.22 PHA A – chỉ ĐO, hành vi dừng xe KHÔNG đổi):** INA219 đọc mỗi 200 ms → `$PWR` **5 trường** (`$PWR,t,pin1S_mV,dòng_mA,mW,pin3S_mV`); theo dõi bus I2C **theo từng thiết bị** → `$EVT,I2C_LOST,<dev>` / `I2C_BACK,<dev>` (3 lỗi liên tiếp, nhắc lại 60 s), mất INA219 → cờ `ERR_INA` + 3 trường sau để **RỖNG** (**không** coi là pin cạn); lệnh gõ tay mới **`pwr`** (áp/dòng 3S) và **`i2c`** (bộ đếm lỗi từng thiết bị). **Thêm 2026-11-24 (bản 5.23 PHA B – ĐỔI hành vi dừng xe):** pin 3S ≤ **9 900 mV** (trung vị 5 mẫu, giữ **> 5 s**) → `navPause("BAT3S")` + còi **500/500 ms**; ≤ **10 500 mV** khi xe **đứng yên ≥ 2 s** → còi **3 tiếng 200/300 ms** lặp 20 s (không dừng xe); trễ hồi **400 mV**; **mất INA219 → không LOW/CRIT, chỉ `ERR_INA`**; lệnh mới **`mbt [none\|low\|crit]`**; còi 1S đổi sang **5 tiếng 200/300 ms** (LOW) / **250/250 ms** (CRIT) và `PI_LOST` còn **60 s** với nhịp **10/200 ms** |
| 9 | – | `new_t09_power` | map | **ĐO TẢI pin 3S (thêm 2026-11-24, bản 5.22 PHA A).** Chạy **hình số 8** qua 6 tâm ô (`T09_WP_I/J` trong `config.h`, đều thuộc 54 ô lập đường được), **2 vòng/lượt**, 4 lượt **25/50/75/100 %** của `TEST_MAX_SPEED_MM_S` = 50/100/150/200 mm/s – **KHÔNG nới** trần 200 mm/s / `TEST_MAX_PCT` 40 %. Tái dùng `nav`/`follower`/`speed_ctrl`/`odometry`/`power`/`telemetry`. **Firmware KHÔNG tự chạy khi bật nguồn**: gõ `pose 0 0 0` → `pin <V>` (áp đồng hồ tại cực pin 3S, **bắt buộc** trước lượt đầu) → `lap <25\|50\|75\|100>`; `stop` huỷ. Ghi `$CSV,PWR` 10 Hz + `$PWR` 1 Hz + `$ODO`/`$STA`; `$CSV,NAV` của `nav.cpp` bị tắt. Dừng ngay như t08 (cản / pin 1S CRIT / ToF / mất link / ra biên / kẹt / quá hạn). **Pin 3S yếu KHÔNG làm xe dừng** (PHA A chưa có ngưỡng 3S) | **Chưa chạy.** Quy trình đo: `docs/DO_PIN_3S_PHA_A.md`. Xong phải **nạp lại `new_t08_path_map`** trước khi chạy sa bàn |
| **R** | – | **`new_release`** | map | **ENV PHÁT HÀNH DUY NHẤT — BẢN 1.3.0 (2026-11-28), beta cuối, đóng băng tính năng.** Cùng mã nguồn `t08_path.cpp` như bước 8 nhưng **KHÔNG** có `-DPROTO_ALLOW_NO_CS=1` ⇒ khung từ Pi **bắt buộc có `*CS`** (lệnh gõ tay không dấu `$` vẫn dùng được). Thêm: **bộ đếm điểm kỳ vọng thay thế** (`nf`, `$EVT,NOFIX`, `PAUSE NOFIX`), **`vbat cal <mV>`** (nhập điểm 2 VBAT_CAL, lưu NVS), **`wb <mm>`** (tâm xe, lưu NVS), **`gkcw <k>`** (hệ số gyro riêng chiều kim đồng hồ, mặc định 1,000 = trung tính, lưu NVS), `TOF_OFFSET_MM` = **−21** (chỉnh được bằng `tof bu`), lề đỉnh tốc độ `SPEED_PEAK_MARGIN_PCT` 12 % ⇒ setpoint tối đa 176 mm/s (trần **tốc độ thực** 200 mm/s KHÔNG đổi)  · **Bản 1.1.0 vá 3 lỗi của 1.0.0**: `--reset-only` giữ EN LOW **500/1000/2000 ms** và chỉ ĐẠT khi thấy bằng chứng vừa boot; `linkLog` **không bao giờ bỏ dòng** (cắt thì có dấu `~` + bộ đếm trong `info`); **16 dòng log dài** tách/rút gọn | **Đã nạp 28/11 22:00** (sửa 03/12/2026, căn cứ sổ bàn giao 29/11 + `$BOOT` 02/12 14:47). Bài thử sau khi nạp: mục "Thử bản release 1.3.0" + `docs/RELEASE_1.3.0.md` |
| Chính | `old_agv` | `new_agv` | map | Firmware chạy thật | **Chưa – mới là khung chỉ trả `PING`** (AUDIT TODO T1). **THỬ NGHIỆM – KHÔNG PHÁT HÀNH**: bản chạy thật là `new_release` |

Xe cũ **chỉ** được nạp env `old_*`.

### Tiến độ xe mới (cập nhật 2026-11-21)

| Bước | Env | Trạng thái |
|---|---|---|
| 2 | `new_t02_io` | **ĐÃ NẠP 2026-11-18** (qua GPIO, sau khi nối tắt R53). `vbat` đạt: raw ~2251 = 3,72 V (hiệu chuẩn 1 ĐIỂM); còn đo điểm 2 + nghe còi bằng `bt low`/`bt crit` |
| 3 | `new_t03_encoder_bench` | Quay tay: chiều encoder chốt (`ENC_R_INVERT` = 1), CPR 1760 |
| 4 | (chốt cùng t03) | Chiều motor khớp nhãn |
| 5 | `new_t05_speed_bench` | Sweep B 2026-11-16 (pin 12,1 V, kê bánh): ngưỡng quay 26 % (66/255); deadband **64** (25,1 %); step 40 rpm ĐẠT, 58 rpm −5,3/−7,3 % (PID, không bão hoà). PID tạm 0,5/0,8 trong RAM |
| 6 | `new_t06_move_map` | mm/xung L **0,11572** / R **0,11683** (sàn 16/11, khớp `board_new.h`); B 169 mm (TẠM). **2 vấn đề mở ĐÃ TÌM RA NGUYÊN NHÂN 2026-11-28** (`data/2026-11-28/README.md`): (a) "vượt trần ~10 %" là **đỉnh quá độ của vòng PI** (ổn định chỉ 187–192 mm/s, đỉnh 221,5 mm/s) → vá bằng `SPEED_PEAK_MARGIN_PCT` 12 %; (b) "`turn 360` thiếu ~20°" vì firmware nạp hôm đó còn `WHEEL_BASE_MM` = **150** trong khi tâm hiệu dụng ≈ 159 mm ⇒ 360 × 150/158,9 = **339,8°**, khớp 339,76° đã ghi → vá bằng lệnh `wb <mm>` + NVS |
| 7 | `new_t07_odom_map` | **ĐẠT VỊ TRÍ 2026-11-21** (`sq 600`, v 140 mm/s, gw 1): ccw **29 mm / −0,7°**, cw **14 mm / +7,7°**. Chốt `GYRO_SCALE_CORR` **1,027** / `GYRO_MOVE_BIAS_DPS` **0,06**; `WHEEL_BASE_MM` 169 + `MM_PER_COUNT_L/R` giữ nguyên. **Hướng cw còn mở** (cần ≥ 2 lượt cw lặp lại). `data/2026-11-21/README.md` mục 7 |
| 8 | `new_t08_path_map` | **ĐANG NẠP TRÊN ESP** (từ 2026-11-21). 8.0 bàn thử an toàn **15/15 ĐẠT** · 8.1 cổng POSE **ĐẠT 5/5** · 8.2 **ĐẠT 11 mm** · 8.3 **ĐẠT 29,6 mm** · 8.4 `NAK RANGE` **ĐẠT**, lượt `goto 865 125` **NGHI ĐO NHẦM (phải chạy lại độc lập)** · 8.5–8.7 **chưa thử**. `data/2026-11-21/README.md` mục 8.0–8.4 |
| **R** | **`new_release`** | **Bản 1.3.0 (2026-11-28) – đã nạp 28/11 22:00** (sửa 03/12/2026, căn cứ sổ bàn giao 29/11 + `$BOOT` 02/12 14:47). Nền là bước 8; thêm bộ đếm điểm kỳ vọng (`nf`), `vbat cal`, `wb`, `gkcw`, `tof bu` (ToF −21), `PROTO_ALLOW_NO_CS` = 0. Bản **1.0.0** đã nạp thử 28/11 và có **3 lỗi** (xem `data/2026-11-28/README.md` §6) – 1.1.0 vá cả ba. Bài thử: mục "Thử bản release 1.3.0" + `docs/RELEASE_1.3.0.md` |

## Build

```bash
cd ~/codes_AGV/ESP32_AGV
pio run -e old_t00_pins          # build 1 env
pio test -e native               # unit test (không cần xe)
tools/check_rules.sh             # kiểm tra quy tắc cứng – chạy trước khi báo xong / commit
```

## Nạp code

```bash
tools/flash_usb.sh -n .pio/build/old_t00_pins    # chỉ in lệnh, không nạp
tools/flash_usb.sh    .pio/build/old_t00_pins    # nạp qua USB CP2102
agvlink status                                   # phải là PROTO, có $BOOT mới
```

- Script tự làm theo thứ tự: `sudo systemctl stop agv-loc agv-map agv-tag agv-link` (từ 20/12/2026 dừng cả bốn, web trước; còn một cái chạy thì **không nạp**) → esptool (460800, lỗi thì thử 115200) → bật lại ngược thứ tự những dịch vụ vừa dừng (luôn chạy, kể cả khi nạp lỗi hoặc Ctrl+C).
- Từ chối nạp nếu thấy 0 hoặc ≥ 2 thiết bị `/dev/serial/by-id/*CP210*`.
- Dùng `esptool.py` của PlatformIO, không dùng `/usr/bin/esptool`.
- `pio run -e <env> -t upload` cũng gọi đúng script này.

### Xe mới – một lệnh, không phải chạm tay (2026-11-16)

```bash
tools/flash_new.sh --firmware           # liệt kê KHO FIRMWARE (bản đang chạy có dấu '>>')
tools/flash_new.sh fm1.5.2              # nạp một bản trong kho (in sha256 + hỏi xác nhận)
tools/flash_new.sh -n new_t01_i2c       # chỉ IN trình tự (an toàn, không chạm chân/dịch vụ)
tools/flash_new.sh --reset-only         # chỉ nháy EN (Pi-GPIO22) rồi chờ PROTO
tools/flash_new.sh new_t01_i2c          # nạp thật
```
Lệnh tắt: `Agvflash --firmware` / `Agvflash fm1.5.2` / `Agvflash <env>` / `Agvflash -n <env>` /
`Agvflash --reset-only` (xem `Helpsc`).

**`Agvflash --help` chỉ còn 15 dòng** (2026-12-09): cú pháp, `--firmware`, nạp theo tên bản, `-n`,
`--reset-only`, `--usb/--gpio`, 3 ví dụ, 2 lưu ý an toàn. Những cờ còn lại (`--en-pulse*`,
`--en-manual`, `--hold-io0`, `--hold-en`) **vẫn hoạt động y như cũ**,
chỉ hiện ở **`Agvflash --help-all`** (mỗi cờ một dòng); giải thích dài: `docs/G3_GPIO_UART.md` mục 13.17.

### Kho firmware (2026-12-09)

Mỗi bản từng nạp được giữ ở `ESP32_AGV/firmware/fm<x.y.z>/`: 4 file `.bin` + `fm.json` + `MOTA.md`
(ngày build, commit, sha256, env PlatformIO gốc, phòng / khung, cờ `khoa`). Lý do: `.pio/build/<env>`
bị lần build sau ghi đè và `.pio/` **không commit**.

```bash
Agvflash --firmware                                     # xem kho
Agvflash fm1.5.2                                        # nạp lại đúng bit đã chạy
Agvflash fm1.6.0-macdinh                                # bản có PHÒNG nạp kèm (fm<x.y.z>-<tenphong>)
python3 tools/fwstore.py them fm1.5.3 new_release \
        --tom-tat "..." --khung "..." --khoa            # thêm bản mới (chỉ copy file, không nạp)
```

Bản `fm1.5.2` (bản chốt theo báo cáo DATN, commit `475afb1`, env `new_release`) đã **khoá**:
không ghi đè được, muốn thay thì đặt tên khác. Chi tiết: `ESP32_AGV/firmware/README.md`.

### Nạp một PHÒNG (bản 1.6.0; 1.7.0 làm y vậy, đổi tên thành `fm1.7.0-<tenphong>`)

```bash
# 1. Trên AGV Map (8082), thẻ "Thiết kế": bấm "Xuất cấu hình phòng", gõ tên phòng
#    -> ghi ESP32_AGV/include/config_room.h (không vào git). Xe CHƯA đổi gì.
# 2. Build + đưa vào kho:
pio run -e new_release
python3 tools/fwstore.py them fm1.6.0-<tenphong> new_release \
        --phong "..." --khung "..." --ma-khung <8 hex>
# 3. Nạp (kê bánh, không cắm USB khi nạp qua GPIO):
Agvflash -n fm1.6.0-<tenphong>        # thử trước, không chạm chân nào
Agvflash fm1.6.0-<tenphong>
```

Sau khi nạp, xe phát `$EVT,…,ROOM,<tên>,<mã>,…` mỗi 5 s; AGV Map chỉ cho **chạy thật** khi mã đó trùng mã
khung của bản đồ đang dùng. Xoá `include/config_room.h` rồi build lại → trở về phòng mặc định (y hệt 1.5.2).

- Có **1** thiết bị `*CP210*` → giao nguyên cho `tools/flash_usb.sh -N` (đường USB giữ nguyên).
- Không có → đường GPIO (**bản 5.20, 2026-11-20**): cổng **UART4** của Pi (GPIO8 TX / GPIO9 RX ở **ALT4**,
  tên `/dev/ttyAMA*` dò tự động theo of_node `serial@7e201800`), Pi tự lái **GPIO22 = ESP_EN**,
  **GPIO17 = ESP_IO0** – tất cả qua **module chuyển mức BSS138 4 kênh**;
  `esptool --before no_reset --after no_reset` (**115200**; cờ `--baud-fast` đã bỏ 2026-12-09),
  nhả chân = INPUT **kéo lên**, rồi `start agv-link` + chờ `PROTO` ≤ 60 s. Từ chối env không bắt đầu bằng `new_`.
  Cần `dtoverlay=uart4` trong `/boot/firmware/config.txt` và **TẮT `dtparam=spi=on`** (SPI0 chiếm GPIO8/9);
  chưa có thì script **dừng và nói rõ lý do**, không nạp mò.
- 4 chân cũ **GPIO14/15/23/24 đã bỏ hẳn**: để trống, KHÔNG lái; `gpiomux.SAFE_PINS = {8, 9, 17, 22}` từ chối
  mọi lệnh tới chúng.
- Mọi nhánh lỗi / Ctrl+C: nhả GPIO17/22 rồi chạy lại agv-link (`finally`).
- **Chỉ `tools/flash_gpio.py`** (nạp code) **và daemon agv-link** (`esp_reset_gpio = yes`, từ 2026-11-16)
  được điều khiển 2 chân EN/IO0, và chỉ qua hàm dùng chung `pi_link/agvlink/esp_boot.py`.
  Trình tự chân **không đổi** ở bản 5.20 – chỉ đổi số chân: `docs/G3_GPIO_UART.md` mục 9, và mục **13**
  (chân + cổng mới, bảng đo kiểm, lệnh thử). Test: `cd pi_link && python3 -m unittest discover -s tests`.
- Sau khi nạp mà vẫn **RAW** (không phải PROTO): firmware không trả ACK cho `$PING`. Dừng lại, không thử tiếp.

### Nạp bản phát hành — quy trình ĐÃ ĐẠT lúc **15:16 ngày 28/11** (xe mới)

```bash
cd ~/codes_AGV/ESP32_AGV
Agvflash -n new_release      # BƯỚC 1: chỉ in trình tự, không chạm chân nào
Agvflash new_release         # BƯỚC 2: nạp thật (tự dừng / chạy lại agv-link)
agvlink status               # BƯỚC 3: phải là PROTO và $BOOT báo 1.3.0
```

**Trên XE MỚI, KHÔNG được tắt pin 3S khi nạp.** Pin 3S **nuôi cả ESP32** trên xe mới — tắt nó là tắt
luôn con ESP, không nạp được gì. (Luật "tắt pin 3S khi nạp" chỉ đúng cho **xe cũ**, nơi ESP lấy nguồn
từ USB của Pi và pin 3S chỉ cấp cho L298N.)

| Việc | Xe mới (bản phát hành) |
|---|---|
| Pin 3S | **GIỮ NGUYÊN, không tắt** (nuôi cả ESP32) |
| Bánh xe | **KÊ BÁNH khỏi mặt sàn** suốt lúc nạp (chân IN của L298N thả nổi lúc ROM khởi động ⇒ motor có thể giật) |
| USB | **KHÔNG cắm USB khi nạp qua đường GPIO** — hai nguồn tranh chân RX0 (`docs/G3_GPIO_UART.md` 13.13–13.14) |
| Người | tay sẵn **công tắc pin 3S**, mắt nhìn xe |
| Thứ tự | `Agvflash -n new_release` **trước**, rồi `Agvflash new_release` |

Sau khi nạp mà `agvlink status` là **RAW** (không phải PROTO) ⇒ firmware không trả ACK cho `$PING`:
**dừng lại, không thử tiếp**, báo người dùng.

**Nếu không vào được chế độ DOWNLOAD** (hạng mục E, sau lượt 22:00 ngày 28/11 — xung EN 2000 và
3000 ms đều ra `Invalid head of packet (0x24)`, chỉ đạt khi **nhấn nút EN bằng tay**):

```bash
Agvflash --en-manual new_release   # Pi giữ IO0 LOW, bạn BẤM và NHẢ nút EN trên bo (không cần Enter)
```

- `0x24` = ký tự `$` ⇒ **ESP đang chạy app**, xung EN không reset được chip. Công cụ nay in đúng câu
  đó, và phân biệt hẳn với **im lặng** (nghi UART / nguồn / dây) và **byte lạ** (nghi nhiễu).
- Trước khi chạm chân, công cụ **quét `/proc` xem ai đang giữ cổng UART** và in **PID + tên**;
  `agv-link` thì nó tự dừng, tiến trình **khác** ⇒ **dừng** (`rc = 6`) và **không tự `kill`**.
  Kiểm lại ngay trước `read_mac` và trước `write_flash`.
- **Không còn chỗ nào chờ Enter (20/12/2026).** Hết thang xung EN, công cụ **tự** chuyển sang chế độ
  EN tay (không cần cờ, không hỏi tty): Pi giữ `IO0` LOW, nhả chân EN về INPUT, rồi **theo dõi UART
  tối đa 60 s** để tự biết bạn đã bấm nút EN — thấy banner bootloader thì nạp tiếp, ở **reset cuối**
  thấy `$BOOT` / `rst:0x..` thì coi như đã về app. Hết 60 s: **báo lỗi rõ, `rc ≠ 0`, không treo**
  (đường nạp vẫn thử `read_mac` đúng một lần vì ROM bootloader im lặng).
- Bậc ăn **bằng tay** không được nhớ lại (ghi `"manual"`), nên lần sau vẫn leo thang từ đầu — áp dụng
  cho cả bậc của **reset cuối**.
- Cuoi mỗi lần nạp có **dòng tổng kết**: khoá, UART sạch hay không, bậc nào, tay hay tự động, bao lâu.

**KHOÁ NẠP `~/agv_link/flash.lock`** (hạng mục G, 2026-11-28) — `Agvflash` tạo khoá **trước khi
dừng `agv-link` và trước khi chạm chân nào**, rồi xoá ở **mọi** nhánh kết thúc (thành công, lỗi,
`rc ≠ 0`, Ctrl+C, SIGTERM). Trong lúc có khoá:

- `agv-link` **không mở lại** cổng UART, chỉ ghi log `DANG NAP - cho`;
- `Agvrec`, `Agvtel`, `Agvloc --send`, `Agvstress`, `Agvlink term` **chờ** (không báo lỗi đỏ, không
  gửi byte nào xuống ESP) rồi đi tiếp khi khoá biến mất;
- `Agvflash` **thứ hai** chạy song song bị **từ chối** (`rc = 7`) kèm PID + giờ của lần đang chạy;
- khoá **mồ côi** (tiến trình đã chết, hoặc quá **15 phút**) được tự dọn, có log nói rõ lý do.

Khoá là lớp **ngăn**; phần quét `/proc` ở trên (E1) là lớp **phát hiện** — hai lớp không thay nhau.

**An toàn xe cũ:** ESP, encoder và MPU lấy nguồn từ USB; L298N lấy từ pin 3S riêng (đo 12,2 V ngày 2026-11-12). Bước không chạy motor (t00, t01): tắt pin 3S. Env `_bench`: kê bánh, tay cầm sẵn công tắc pin. Env `_map`: xe trên sàn, xuất phát tại gốc (0, 0) = tâm phòng, hướng +x, có người theo xe. Luôn **tắt pin khi nạp**, bật lại sau khi thấy PROTO.

## Xem kết quả

```bash
agvlink term        # in mọi dòng ESP gửi lên; gõ lệnh rồi Enter. Ctrl+C để thoát
```

- Không mở `/dev/ttyUSB0` trực tiếp, không chạy `pio device monitor` khi agv-link đang chạy.
- Firmware thử in `$LOG,<t_ms>,<văn bản>*CS`. Trong văn bản, dấu `,` được đổi thành `;`.
- Lệnh gõ tay của env thử không cần `$`. Gõ `help` để xem danh sách lệnh.
- ACK cho `$PING` của agv-link bị lọc, không hiện trong term.

| Env | Lệnh gõ tay | Dòng in ra |
|---|---|---|
| `old_t00_pins` | `reset`, `im`, `help` | `muc 35=1 34=1 39=1 36=1 \| doi …` mỗi 100 ms; `>>> chan X DANG DOI` |
| `old_t01_i2c` | `scan`, `stress`, `im`, `help` | `tho a … g …` (trục MPU, LSB) và `xe ax … mg \| gx … mdps` (trục xe) mỗi 200 ms |
| `old_t03_encoder_bench` | `cal L\|R`, `go`, `stop`, `y`/`n`, `lech <d>`, `done`, `report`; phụ `cpr L\|R <n>`, `zero`, `enc`, `ms <n>` (chu kỳ in), `pwm <n>` (% motor), `help` | Lời nhắc từng lượt, count mục tiêu / thực tế, CPR cũ → mới, `Banh X DAT - CPR = …`, bảng `report` + gợi ý `board_old.h` |
| `old_t05_speed_bench` | `sweep L\|R\|B`, `spd L\|R\|B <rpm>`, `step L\|R\|B <rpm> [s]` rồi `go`; `stop`, `pid <kp> <ki> <kd>`, `info`, `help` | `$CSV,SWEEP,…` / `$CSV,STEP,…` (+ `META`/`END`), `$LOG` tóm tắt |
| `old_t06_move_map` | `fwd <mm>` (≤ 1 155, lùi ≤ 100), `turn <độ>` rồi `go`; `jog L\|R [%]` (chẩn đoán, kê bánh); `stop`, `v <mm/s>`, `calib`, `real <mm>`, `realdeg <độ>`, `info`, `help` | `$CSV,MOVE,…` mỗi 20 ms; `$LOG` count L/R, quãng đường, góc encoder; đề xuất `ENC_CPR_*` / `WHEEL_BASE_M` |

## Thử bước 8 (`old_t08_path_map` / `new_t08_path_map`)

Gõ trong `python3 analysis/agv_rec.py` (hoặc `agvlink term`). Lệnh gõ tay không đi qua chống lặp `seq`; `help` in 2 dòng.
**Bản đồ 2026-11-14 (gốc mới, vùng trống):** biên x −1510…1355 (tường), y −1000…1200 mm (giới hạn tạm); lưới 11 × 8;
gốc (0, 0) thuộc ô (6; 4), tâm (115; 125) mm. `goto` chỉ nhận đích trong 54 ô i 1..9 × j 1..6 (tâm x −1135…865,
y −625…625). Kiểm tra trước: `info` phải in `bien x -1510..1355 y(tam) -1000..1200 mm; le 200; quay >= 350; luoi 11 x 8 o 250 mm`.
Mỗi bài 8.2–8.5: đặt xe bằng tay tại gốc (0, 0) hướng +x, pin bật, người theo xe, rồi `pose 0 0 0`.

> **XE MỚI – bắt buộc: `tof off` trước khi chạy 8.4 / 8.5, xong `tof on` lại.** Tia ToF chiếu **ngang về phía
> trước**; hai bài này đi tới ô sát biên nên tường vào đúng vùng < `TOF_STOP_MM` = **200 mm** ⇒ `navPause("TOF")`
> dù xe không làm gì sai (lề bản đồ cũng 200 mm). `tof off` **chỉ** tắt đường dừng xe – `tof info` vẫn đọc và in
> được. **Không nới biên / lề bản đồ** để chữa việc này.
>
> **Nên `pose 0 0 0` lại trước MỖI bài.** Ngày 2026-11-21 các bài 8.3 / 8.4 chạy **nối tiếp** nhau (không `pose`
> lại) nên sai số dồn và gốc đo thước dễ bị lấy sai – đó là lý do lượt 8.4 phải chạy lại.

```
   j→  7  6  5  4  3  2  1  0        T = đích / quay được   o = chỉ đi thẳng qua   . = chặn
i=10   o  o  o  o  o  o  o  .        hàng trên = +x (tường 1355), cột trái = +y (biên tạm 1200)
i= 9   o  T  T  T  T  T  T  .        ← đích xa nhất +x: (9; 4) tâm (865; 125)
i= 8   o  T  T [T] T  T  T  .        [ ] (8; 4) = đích 8.2;  (8; 6) = đích 8.3
i= 7   o  T  T  T  T  T  T  .
i= 6   o  T  T  S  T  T  T  .        S = ô chứa gốc (6; 4)
i= 1..5 như i = 6 (o T T T T T T .)
i= 0   .  .  .  .  .  .  .  .        (tường −x −1510)
```

| Bước | Điều kiện | Lệnh | Mong đợi | Kết quả |
|---|---|---|---|---|
| 8.1 cổng `POSE` | Pin TẮT, xe đứng yên | xoay tay 1 bánh rồi gõ ngay `fake 0 0 0` → đứng yên ≥ 0,5 s: `fake 0 0 0` → `fake 150 0 0` → `fake 500 0 0` → `fake 500 0 0` → `fake 3000 0 0` | `NAK STATE` → `SET` → `BLEND` (x = 75) → `HOLD` (lệch 425) → `SET` → `NAK RANGE` (3000 > 1355 + 100) | **Xe cũ ĐẠT 6/6** (2026-11-13, firmware `cf0c267`, bản đồ cũ – kết quả không phụ thuộc bản đồ). **Xe mới ĐẠT 5/5** (2026-11-21; bỏ bài `NAK STATE`) |
| 8.2 thẳng 2 ô | Sàn, gốc, +x | `pose 0 0 0` → `goto 615 125` → `go` | Quay nhỏ (~11°, nếu vượt ngưỡng) rồi đi thẳng tới tâm ô (8; 4) = (615; 125); `$EVT,PATH_DONE`, sai ≤ 30 mm | **Xe mới ĐẠT 2026-11-21: 11 mm** (`data/2026-11-21/nav_193802.csv`; odo (621; 125), thật (617,5; 136)). Xe cũ chưa thử |
| 8.3 chữ L | như 8.2 | `pose 0 0 0` → `goto 615 625` → `go` | 1 node rẽ 90° trái, tới tâm ô (8; 6) = (615; 625) | **Xe mới ĐẠT 2026-11-21: 29,6 mm** (`nav_195722.csv`; chạy **nối tiếp** 8.2 nên là sai số tích luỹ 2 chặng). Xe cũ chưa thử |
| 8.4 xa nhất +x | như 8.2 | `pose 0 0 0` → `goto 1115 125` (phải `NAK RANGE`: cột i = 10 cấm quay) → `goto 865 125` → `go` | Đi thẳng tới (865; 125), tâm xe cách tường +x 490 mm; không `PAUSE BOUNDS` / `TURN` | **Xe mới 2026-11-21: `NAK RANGE` ĐẠT**, nhưng lượt chạy **NGHI ĐO NHẦM** (`nav_210225.csv`: odo (865; 119), y thật 54; đoạn −y odo 514 vs tay 596 mm) ⇒ **phải chạy lại độc lập**. Xe cũ chưa thử |
| 8.5 sát biên y | như 8.2 | `pose 0 0 0` → `goto 115 875` (phải `NAK RANGE`: hàng j = 7) → `goto 115 625` → `go`; xong: `goto 115 -625` → `go` | Tới (115; 625) rồi (115; −625): cách biên tạm +y / −y 575 / 375 mm, quay tại chỗ hợp lệ ở 2 đầu; không `PAUSE` | chưa thử (cả 2 xe) |
| 8.6 `POSE` giả khi PAUSE | đang chạy 8.3 (chặng sau node rẽ) | `pause` → `info` (đọc pose x y θ) → `fake <x+100> <y> <θ>` → `go` | `BLEND` (pose dịch 50 mm), xe tự sửa về tâm ô (8; 6) | chưa thử (cả 2 xe) |
| 8.7 mất link / reset | đang RUN | `sudo systemctl stop agv-link` → motor dừng ≤ 520 ms (`PAUSE LINK`) → `start` → `go`; nhấn EN → `$BOOT`, `loc` 0 → `pose …` lại | Chạy tiếp được sau `go` | chưa thử (cả 2 xe) – hỏi trước khi dừng agv-link |
| 8.8 (tuỳ chọn) | camlive 640×480, xe đứng ở 1 trong 4 tư thế `pi_nav/README.md` mục Kiểm chứng | `python3 pi_nav/localize.py --send` | `$EVT,POSE_FIX` khi xe đứng yên thấy tag | chưa thử |

`goto` bị từ chối: `RANGE` = đích ngoài 54 ô lập đường được; `STATE` = chưa `pose` (`loc` 0) hoặc xe đang ở ô không lập đường được. Từ bản **1.0.0**: `STATE` còn có nghĩa **bộ đếm điểm kỳ vọng ≥ N** (xem dưới).

## Thử bản release 1.3.0 (`new_release`)

Nạp: **`Agvflash new_release`** (một lệnh: tự chọn USB hay đường GPIO, tự dừng/chạy lại agv-link).
Xem trước trình tự mà không chạm chân nào: `Agvflash -n new_release`. Sau khi nạp: `agvlink status`
phải là **PROTO** và `$BOOT` phải báo **`1.3.0`**.

**Chân EN đang ở TRẠNG THÁI BIÊN** (chốt 2026-11-28, số đo ở dưới): cùng một xung 100 ms cho hai kết
quả trái ngược trong cùng một ngày. Nên từ 28/11:

- **hai thang xung EN RIÊNG**, mỗi đường một thang, cả hai bắt đầu từ **2000 ms**: `2000 → 3000 → 5000 ms`;
- **đường nạp không còn đoán**: mỗi bậc chạy một lệnh esptool **đọc nhẹ** (`read_mac`) để **xác nhận
  ESP đã vào DOWNLOAD**; chỉ khi đó mới `write_flash`. Hết thang → `$?` = **5** và **không ghi gì**;
- **bậc nào ăn được nhớ** vào `~/agv_link/en_pulse_last.json` → lần sau bắt đầu từ bậc đó;
- cờ riêng: `--en-pulse-nap <ms>` / `--en-pulse-reset <ms>`; `--en-pulse <ms>` vẫn ép **cả hai**.

Phân tích phần cứng (gồm cả việc **lời giải thích "RC chậm" là sai** và 3 giả thuyết còn lại):
`docs/G3_GPIO_UART.md` mục **13.16**.

### Lệnh gõ tay thêm so với bước 8

| Lệnh | Khoảng / mặc định | Việc |
|---|---|---|
| `nf` | – | xem T_chờ, N, bộ đếm V, danh sách điểm, trạng thái NVS |
| `nf t <ms>` | **500…10 000**, mặc định **2 000** | đổi T_chờ (lưu NVS) |
| `nf n <1..5>` | mặc định **2** | đổi N (lưu NVS). **Không có giá trị nào tắt luật** |
| `nf add <i> <j>` | ô 0…11, tối đa **8** điểm | thêm điểm kỳ vọng (lưu NVS) |
| `nf del <i> <j>` | – | bớt điểm; **từ chối xoá điểm cuối cùng** |
| `nf pts` | – | xem danh sách điểm + tâm ô (mm) |
| `vbat cal <mV>` | **3 000…4 250 mV** | ghép `raw` hiện tại với số đồng hồ → điểm hiệu chuẩn (lưu NVS). Quy trình an toàn: `docs/VBAT_CAL.md` |
| `vbat show` / `vbat clr` | – | xem bảng / xoá về `VBAT_CAL_*` của board |
| `vbat thr <low> <crit>` | **3 100…3 700 mV**, `crit` < `low`, cách nhau **≥ 50 mV**; mặc định **3 400 / 3 300** | đổi **ngưỡng báo pin 1S** (lưu NVS); `vbat thr def` về số của `config.h`, `vbat thr` để xem. **Không nhận khi đang RUN** (chỉ xem thì nhận). Trễ trợ **100 mV không sửa được**. **KHÔNG** đụng bảng `VBAT_CAL` của `vbat cal` |
| `wb <mm>` | **100…250**, mặc định = `WHEEL_BASE_MM` (169) | đổi tâm xe đang dùng (lưu NVS); `wb def` về board. **Không nhận khi đang RUN** |
| `vmax <mm/s>` | **100…400**, mặc định `V_XE_MAX_MM_S` (**200**, số *tạm*) | **tốc độ tối đa THẬT của xe** (lưu NVS); `vmax def` về mặc định, `vmax` để xem. **Không nhận khi đang RUN**. Lệnh `v` / `goto` / `profile` vượt số này bị **KẸP** về nó kèm `$LOG`, **không bị từ chối**. Số đúng lấy từ `vtest floor` |
| `vtest air\|floor\|abort` | – | bài thử vận tốc (hạng mục E). `air` = **kê bánh**, `floor` = **trên sàn**; `abort` nhận **mọi lúc**. Chỉ chạy khi IDLE / DONE. Chỉ số của `floor` được gõ vào `vmax` |
| `tof bu <mm>` | **−50…+50**, mặc định = `TOF_OFFSET_MM` của board (**−21**) | đổi bù khoảng cách ToF đang dùng (lưu NVS); `tof bu def` về board; `tof bu` để xem. **Không nhận khi đang RUN**. Có tác dụng ngay với `tho` / `trung vi` của `tof info` |
| `gkcw <k>` | **0,95…1,05**, mặc định **1,000** (trung tính) | hệ số nhân thêm cho hướng gyro **chỉ khi quay theo chiều kim đồng hồ** (lưu NVS); `gkcw def` về 1,000; `gkcw` để xem. **Không nhận khi đang RUN**. Chiều ccw vẫn dùng `GYRO_SCALE_CORR` 1,027 của board |

Mặc định của luật: điểm **(5, 1)** = tâm **(−135, −625) mm** (ô có tag, đã có BLEND trong mọi lượt
23/11 – `data/2026-11-28/README.md` mục 1), T_chờ **2 000 ms**, N = **2**.

### Bài thử (xe trên sàn, có người theo, tay sẵn công tắc pin 3S)

**Đã thử trên bản 1.0.0 ngày 2026-11-28** (cột *28/11*): **R1 · R2 · R3 ĐẠT**; **R4 phản hồi thiếu**
(gõ `nf del 5 1` hai lần, **không có dòng nào** – điểm vẫn còn, tức là luật đúng, chỉ mất lời giải
thích); `tof info` **thiếu dòng bộ đếm**; `Agvflash --reset-only` **báo ĐẠT nhưng ESP không reset**.
Ba việc sau là lỗi, đã vá trong bản **1.1.0** ⇒ phải thử lại R4, R5, R9 và `--reset-only` trước khi
tiếp R6–R12. Bản **1.2.0** đổi bù ToF **−13 → −21** (phải thử lại **R8**) và thêm **R8b** cho `tof bu`.

**Kết quả thử trên bản 1.1.0 ngày 28/11 (người dùng chạy):** **R4, R5, R6, R9, R9b, R10 ĐẠT**.
**R8 LỆCH**: với bù −13 thì giá trị báo ra còn dài hơn thực **+5,9 mm** (ở 200) và **+9,6 mm** (ở 250)
⇒ đó chính là lý do bản 1.2.0 đổi mặc định sang **−21** và cho chỉnh bù trên terminal (`tof bu`).
**R10 đạt theo luật CŨ** (trần đặt 176 mm/s, `v 200` bị từ chối); bản 1.2.0 đổi luật thành **KẸP**
nên R10 đã viết lại và **phải thử lại**.

**Cập nhật chiều 28/11 (sau khi nạp bù −21):** **R8 ĐẠT** – 200 mm → báo 196,80 (lệch **−3,20**),
250 mm → 249,20 (lệch **−0,80**), cả hai trong ±5 mm; sai lệch nay **âm** nên xe dừng **sớm** hơn, nghiêng
về an toàn (`data/2026-11-28/README.md` mục 8.6). Cùng buổi đã chạy **`vtest air`** và **2 lượt
`vtest floor`** (mục 8.1–8.5): tốc độ không tải **920–1015 mm/s**, trên sàn theo kịp 200 mm/s, chạm được
**~378 mm/s** nhưng **chưa có số ổn định** ⇒ **`V_XE_MAX` vẫn giữ 200**, chưa đổi. **Cả hai lượt `floor`
bị cắt ngắn bởi hàng rào biên bản đồ**, không bởi hiểm hoạ nào ⇒ bản **1.3.0** bỏ kiểm biên trong `vtest`
(hạng mục B4) và thêm **R26–R38**.

| # | Bài | Lệnh | Tiêu chí ĐẠT | 28/11 (1.0.0) |
|---|---|---|---|---|
| R1 | `$BOOT` + NVS trống | nạp xong, đọc `$BOOT`; `nf`; `vbat show`; `wb` | `$BOOT,...,1.3.0,NEW,...,MAP`; `nf` báo T_chờ 2 000 / N 2 / 1 điểm (5;1) / NVS **co**; `wb` báo **169,0 mm (board)** | **ĐẠT** |
| R2 | NVS giữ được | `nf t 3000` → `nf n 3` → `wb 159` → nhấn EN (reset) → `nf`; `wb` | sau reset: `nf` vẫn 3 000 / 3; `wb` vẫn **159,0 mm (go tay / NVS)**; có dòng `nf: nap cau hinh tu NVS` và `wb: nap tu NVS` | **ĐẠT** |
| R3 | Chặn giá trị ngoài khoảng | `nf t 100` · `nf t 20000` · `nf n 0` · `nf n 9` · `wb 50` · `vbat cal 2000` · `vbat cal 5000` | **mọi lệnh bị từ chối**, in dòng `dung: …`, giá trị cũ **không đổi** (kiểm bằng `nf` / `wb` / `vbat show`) | **ĐẠT** |
| R4 | Không tắt được luật | `nf del 5 1` | **có dòng trả lời** (bản 1.0.0 im lặng – lỗi 2): `nf del: khong bot duoc (5;1) - khong co, hoac la DIEM CUOI (luat can >= 1)`; `nf pts` vẫn có (5;1) | **THIẾU** (im lặng) |
| R5 | **Bộ đếm – kê bánh, GIỮ pin 3S** (ESP lấy nguồn từ 3S ⇒ **không tắt**; kê bánh khỏi mặt đất, tay sẵn công tắc) | `nf n 2` → `nf t 2000` → `pose -135 -625 0` → `goto -135 -625` (đích = chỗ đang đứng) → `go` | xe không chạy (đã ở đích) → `$EVT,...,NODE` rồi sau ~2 s `$EVT,...,NOFIX,1,2`; lặp lại 1 lần nữa → `$EVT,...,NOFIX,2,2` + **còi 1 tiếng 500 ms**; `go` kế tiếp bị từ chối với **2 dòng** (bản 1.1.0 tách ra; bản 1.0.0 mất cả hai): `khong chay: bo dem diem ky vong V = 2 >= N = 2 (NOFIX)` rồi `can 1 POSE duoc AP (SET/BLEND) de xoa bo dem; …`; `$GO` khung → **`NAK ... STATE`** | chưa thử |
| R6 | POSE xoá bộ đếm | ngay sau R5: `fake -135 -625 0` → `nf` → **`goto -135 -625`** → `go` (phải lập lại đường: `go` không có đường thì bị từ chối `can goto truoc`) | `$ACK,...,POSE,SET` hoặc `BLEND` → `nf` báo **V = 0** → `go` chạy lại được | chưa thử |
| R7 | **Trên sàn, lộ trình thật** | `pose 0 0 0` → `goto 615 625` → `go` → `goto -135 -625` → `go` → `goto 115 125` → `go`, pi_nav đang gửi POSE | ở (5,1): có `$EVT,POSE_FIX,...,BLEND` **trong vòng 2 s** sau khi đứng yên → **không có** `$EVT,NOFIX`; nếu có `NOFIX` thì **đo độ trễ thật và nới `nf t`**, không sửa code | chưa thử |
| R8 | ToF sau hiệu chuẩn (**bù −21**) | `tof info`; đặt bìa ở **200** và **250 mm** đo bằng thước từ mặt kính | `tho` / `trung vi` báo **200 ± 5** và **250 ± 5 mm**. Số đã đo 28/11 với **bù −13**: 205,9 / 259,6 mm (lệch +5,9 / +9,6) ⇒ với **−21** phải là ≈ **197,8 / 252,1 mm** (lệch −2,3 / +2,1) | **cần thử lại** (bản 1.1.0 còn bù −13) |
| R8b | **Bù ToF chỉnh được trên terminal** | `tof bu` → `tof bu -25` → `tof info` → nhấn EN (reset) → `tof bu` → `tof bu def` → `tof bu` | `tof bu` đầu báo **−21 mm (board)**; `tof bu -25` in `DA LUU NVS`; `tof info` đổi theo ngay (`bu -25 mm`, `tho` giảm 4 mm); sau reset vẫn **−25 mm (go tay / NVS)** kèm dòng `tof bu: nap tu NVS`; `tof bu def` xoá NVS về **−21 mm (board)**. Chặn: `tof bu -60` · `tof bu 60` · `tof bu abc` đều bị từ chối, giá trị cũ không đổi; đang RUN thì `tof bu -25` in `dang RUN - … khong nhan` | chưa thử |
| R9 | **Log không bị bỏ dòng** | `tof info`; rồi `info` | `tof info` ra **4 dòng** – bản 1.0.0 chỉ ra 2 (lỗi 3). Phải có dòng bộ đếm `tof: doc <n> mau (mau cuoi t <n> ms) \| ngoai tam <n> \| loi I2C <n>` **có số thật ở cả 4 chỗ**, và dòng `tof: init <n> lan (that bai <n>) \| budget 33000 us, chu ky 50 ms` kết thúc bằng `ms` (không mất chữ, không có `~`). `info` có dòng `log: cat <n> dong (dau '~') \| bo khung 0 (phai 0) \| loi khung RX <n>` — **`bo khung` phải là 0** | **THIẾU** (2/4 dòng) |
| R9b | Dòng dài thì **cắt có dấu**, không mất | `mbt` → `vbat` → `pwr` | mỗi lệnh ra **2 dòng** (1.1.0 tách); không dòng nào thiếu chữ cuối; nếu có dòng kết thúc bằng `~` thì `info` phải báo `cat` tăng tương ứng | chưa thử |
| R10 | **Kẹp vận tốc về `V_XE_MAX`** (thay bài trần cũ) | `vmax` → `v 500` → `info` → `v 150` → `info` | `vmax` báo **200 mm/s (mặc định)**; `v 500` **KHÔNG bị từ chối** mà in `v 500 > toi da 200 mm/s - kep ve 200, khong tang them` và `info` báo `v 200`; `v 150` nhận nguyên 150. Bản 1.1.0 trước đây **từ chối** `v 200` (trần đặt 176) | **ĐẠT trên 1.1.0 theo luật cũ** – phải thử lại theo luật mới |
| R11 | `*CS` bắt buộc | gửi `$PING,1` **không** có `*CS` qua `esp.sock`, rồi gửi có `*CS` | khung không `*CS` **không** được ACK (bộ đếm `Khung` của `agvlink status` tăng); khung có `*CS` được ACK bình thường | chưa thử |
| R12 | Tâm xe (sau R2 đặt `wb 159`) | `pose 0 0 0` → `goto 115 625` → `go`, đo thước góc 90° quay tại chỗ | lệch hướng cuối chặng ≤ 3°; so với `wb 169` xem bên nào gần hơn rồi **mới** chốt vào `board_new.h` (hỏi trước) | chưa thử |
| R13 | **Hướng cw (việc mở bước 7)** | `gkcw` (xem) → `gkcw 1.03` → `gkcw` → nhấn EN → `gkcw` → `gkcw def` | mặc định **1,0000 (trung tinh)**; sau `gkcw 1.03` báo `DA LUU NVS`; sau reset vẫn **1,0300 (go tay / NVS)**; `gkcw def` xoá NVS về **1,0000**. **Chưa chốt số nào khác 1,000**: trước đó phải đo **≥ 2 lượt cw** bằng `new_t07_odom_map` (`sq 600` chiều cw) rồi mới đặt `gkcw` ở bản release | chưa có (bản 1.0.0 chưa có `gkcw`) |

| R17 | **`vmax` + NVS** | `vmax` → `vmax 240` → `vmax` → nhấn EN (reset) → `vmax` → `vmax def` → `vmax` | `vmax` đầu báo **200 mm/s (mặc định)**; `vmax 240` in `DA LUU NVS`; sau reset vẫn **240 mm/s (go tay / NVS)** kèm dòng `vmax: nap tu NVS`; `vmax def` xoá NVS về **200**. Chặn: `vmax 50` · `vmax 500` · `vmax abc` đều bị từ chối, giá trị cũ **không** đổi; đang RUN thì `vmax 240` in `dang RUN - khong doi toc do toi da giua chang` | chưa thử |
| R18 | **Ngưỡng ToF theo vận tốc** | `tof info`; rồi `v 100` → `tof info`; rồi `v 200` → `tof info` | `tof info` in 4 dòng, trong đó có `tof nguong (v dat <v> mm/s): dung … / nha … mm; coi …` (từ 1.5.0 còi không theo ngưỡng này) và một dòng công thức. Ở **v 200** phải ra **đúng 200 / 250 / 250 mm**; ở **v 100** ra **185 / 235 / 235 mm**. Trước khi gõ `v` lần nào thì lấy `V_XE_MAX` (ngưỡng xa nhất) | chưa thử |
| R19 | **`vtest air` (KÊ BÁNH)** | **kê bánh khỏi mặt đất**, giữ pin 3S, tay sẵn công tắc → `vtest air` | 4 bước (tiến, lùi, xoay cw, xoay ccw), mỗi bước 3 s PWM ±100 %. Mỗi bước ra ≥ 4 dòng `$LOG` (ĐẠT, tốc độ 2 bánh, lệch 2 bánh; bước xoay thêm ω gyro / encoder và góc cuối) + `$CSV,VT` 10 Hz. Cuối cùng có dòng **`vtest air: so KE BANH la tran tren KHONG TAI - KHONG go vao vmax`**. Giữa lúc chạy gõ `vtest abort` → dừng ngay, in `HUY theo yeu cau` | chưa thử |
| R20 | **`vtest floor` (TRÊN SÀN)** | xe ở gốc (0,0) hướng +x, **đặt tấm bìa cách mũi xe ~700 mm** (cho bước 7), người đi theo, tay sẵn công tắc → `vtest floor` | 7 bước. Bước 1–2: tiến 800 mm rồi lùi 800 mm (xe về gần chỗ cũ). Bước 3–4: xoay 360° mỗi chiều, góc cuối lệch ≤ 10°. Bước 5: in `dat 90 % cua … sau … ms` + độ vọt lố. Bước 6: in `quang giam toc … mm`. Bước 7: ToF dừng xe, in ToF lúc kích hoạt / lúc đứng yên và **độ trượt**. Cuối cùng in **`DE XUAT V_XE_MAX = <x> mm/s`** → đó là số để gõ `vmax <x>`. Nếu có bước nào dừng sớm thì **không** đề xuất số nào | chưa thử |

### Bản 1.3.0 — góc ngóc, `vtest acc|brake|stop`, `acc` / `dec`, ngưỡng pin (R26–R38)

**Điều kiện chung:** xe **trên sàn**, có người **đi theo xe**, **tay sẵn công tắc pin 3S**. Ba chế độ
`acc` / `brake` / `stop` **KHÔNG kiểm biên bản đồ** (hạng mục B4) — hàng rào còn lại là watchdog 500 ms,
ToF, công tắc chạm cản, pin, và hạn quãng / hạn thời gian mỗi bước. **Cần ít nhất ~2 m trống trước xe.**

| # | Bài | Lệnh | Tiêu chí ĐẠT | Trạng thái |
|---|---|---|---|---|
| R26 | Góc ngóc đọc được và **đúng dấu** | `info` khi xe **đứng yên trên sàn phẳng**, rồi **kê mũi xe lên** ~2 cm và `info` lại | dòng `goc ngoc … do (do duoc; nhac 3, cung 8)`. Phẳng: **trị tuyệt đối < 1°**. Kê mũi lên: góc **DƯƠNG** và tăng rõ. Chúi mũi xuống: góc **ÂM**. Nếu báo `CHUA CO MAU` ⇒ không có MPU, R27–R31 vô nghĩa | chưa thử |
| R27 | Góc ngóc **không bị tăng tốc làm giả** | `v 200` rồi `goto` một ô thẳng, xem `$CSV,VT`/`info` lúc đang tăng tốc | trong lúc tăng tốc trên sàn phẳng, góc ngóc phải **ở gần 0** (trị tuyệt đối < ~2°), **KHÔNG** nhảy lên 10°+. Nhảy 10°+ ⇒ phép bù gia tốc dọc trục sai ⇒ **DỪNG, báo lại** (xem `pitch_core.h` mục 2) | chưa thử |
| R28 | `vtest acc` quét và **dừng đúng chỗ** | ≥ 2 m trống trước xe → `vtest acc` | mỗi mức in `muc <a> mm/s2 DAT - goc ngoc lon nhat … do, dinh … mm/s`, rồi xe **lùi về chỗ cũ** trước mức sau. Khi có mức ngóc ≥ 3° thì in `DUNG quet o day` + `KHONG quet muc cao hon` và **kết thúc** (`$CSV,END,VT,NGOC`). Cuối cùng in **`DE XUAT acc = <x> mm/s2`** | chưa thử |
| R29 | Ngưỡng **cứng 8° cắt PWM ngay** | (chỉ khi gặp) trong lúc `vtest acc` mà xe ngóc mạnh | in `GOC NGOC … >= nguong CUNG 8 do - CAT PWM NGAY` và bước kết thúc **KHÔNG ĐẠT** với lý do `NGOC QUA NGUONG CUNG`; motor tắt ngay trong tick đó | chưa thử |
| R30 | `vtest brake` — phanh ABS | ≥ 2 m trống → `vtest brake` | in `bat dau phanh ABS o <v> mm/s (PWM …, doc 150 %/s)`, rồi `quang dung … mm`, `giam toc trung binh … mm/s2`, `ABS phai NHA <n> lan`, và **`DE XUAT dec = <x> mm/s2`**. `n` = 0 là **bình thường** (không trượt) — không phải lỗi | chưa thử |
| R31 | `vtest stop` — cắt PWM, đo trượt | ≥ 2 m trống, **đặt bìa cách mũi ~1,2 m** (để có số ToF) → `vtest stop` | in `CAT PWM o <v> mm/s`, rồi `quang dung … mm (encoder … mm)`. Có bìa ⇒ thêm `ToF do duoc … mm - lech encoder … mm = quang BANH KHOA MA XE CON DI`. Không bìa ⇒ in rõ `KHONG co so ToF … encoder la CHAN DUOI` | chưa thử |
| R32 | `acc` / `dec` lưu NVS, **từ chối khi RUN** | `acc` → `acc 800` → `dec 600` → `info` → `reset` → `info`; rồi `go`, giữa lúc RUN gõ `acc 500` | `acc 800` in `DA LUU NVS`; `info` báo `acc 800 / dec 600`; **sau `reset`** vẫn báo 800/600 kèm `nap tu NVS`. Giữa RUN: `acc: dang RUN - khong doi doc gia toc giua chang`, số **không đổi**. `acc def` / `dec def` về **300** | chưa thử |
| R33 | `acc` / `dec` **thật sự đổi dáng chạy** | `dec 1200` rồi `goto` một ô; so với `dec 300` | `dec 1200`: xe phanh **muộn và gấp** hơn; dòng `dec 1200 mm/s2 -> quang phanh tu 200 mm/s la 17 mm` (so với 67 mm ở `dec 300`). Không có hiện tượng vọt qua tâm ô | chưa thử |
| R34 | Ngưỡng pin 1S **mặc định mới 3 400** | `vbat` → `vbat thr` ngay sau khi nạp (NVS chưa có khoá `vbthr`) | `vbat nguong (pin 1S): canh bao 3400 / nguy kich 3300 / tre tro 100 mV`; `vbat thr` báo `nguon config.h`, **không** có chữ `[go tay]`. Dòng `info` cũng in `canh bao 3400 / nguy kich 3300` | chưa thử |
| R35 | `vbat thr` lưu NVS + **hàng rào** | `vbat thr 3450 3350` → `vbat thr` → `reset` → `vbat thr`; rồi `vbat thr 3800 3300` · `vbat thr 3340 3300` · `vbat thr 3300 3400` · `vbat thr 3400 3000` | lượt đầu in `DA LUU NVS`, **sau `reset`** vẫn 3450 / 3350 kèm `nap tu NVS`. **Cả bốn lượt sau bị TỪ CHỐI** (`khong hop le - KHONG doi gi`), ngưỡng vẫn 3450 / 3350. `vbat thr def` → về **3400 / 3300** + `da XOA trong NVS` | chưa thử |
| R36 | `vbat thr` **không đụng** bảng `VBAT_CAL` | `vbat show` → `vbat thr 3450 3350` → `vbat show` | bảng hiệu chuẩn (**3520 / 3780**, nguồn **NVS**) **y nguyên** trước và sau; `vbat` vẫn ra cùng một số mV cho cùng `raw` | chưa thử |
| R37 | Ngưỡng gõ tay **đổi mức báo thật** | `vbat` (xem mV pin thật, ví dụ 3 72x) → `vbat thr 3750 3700` → đợi ~2 s → `vbat` | sau ~5 lần đọc ADC (~1 s) mức thật thành **WARN** và còi kêu 5 tiếng 200/300 ms lặp 20 s (vì mV thật ≤ 3750). `vbat thr def` → sau ~1 s về **OK**, còi im. **Đây là cách thử còi bằng ngưỡng thật, khác `bt low` (chỉ ép mức)** | chưa thử |
| R38 | Đang RUN thì **không ghi Flash** | `go`, giữa lúc RUN gõ `vbat thr 3450 3350`, rồi gõ `vbat thr` | lệnh có số: `dang RUN - 'vbat thr' ghi Flash, khong nhan`; ngưỡng **không đổi**. `vbat thr` (không số) **vẫn in được** giữa lúc RUN | chưa thử |

R34–R38 là hạng mục C (ngưỡng pin), **độc lập** với R26–R33: chạy được ngay cả khi không có MPU6050,
và không cần xe chạy (trừ R38 cần một lượt `go`).

**Nếu R27 không đạt thì DỪNG toàn bộ R28–R31**: cả ba chế độ đó lấy góc ngóc làm tiêu chí dừng, nên góc
ngóc sai sẽ cho số đề xuất sai và có thể để xe tăng tốc quá mức.

### Bài thử riêng cho `--reset-only` (bản 1.1.0, hạng mục C)

Chạy khi xe đã chạy liên tục **≥ 10 s** (để `t_ms` lớn hơn `BOOT_FRESH_MS` 5 000 ms). Lệnh dừng
agv-link và chạm chân GPIO ⇒ **người dùng tự chạy**.

**Số đo 28/11 đầy đủ** (người dùng chạy; bảng + phân tích: `docs/G3_GPIO_UART.md` mục 13.16):

| Giờ | Việc | Xung EN | Kết quả |
|---|---|---|---|
| 10:51 | vào DOWNLOAD | **100 ms** | **ĐẠT** |
| 15:13 | vào DOWNLOAD | **100 ms** | **KHÔNG** — `Invalid head of packet (0x24)` |
| 15:13 | reset về app | 500 / 1000 ms | không |
| 15:13 | reset về app | **2000 ms** | **CÓ** (`VUA_BOOT`) |
| 15:13 | `--hold-en 10` | 10 s | **CÓ**; VOM `ESP_EN` = **0,21 V** |
| 15:16 | `--en-pulse 2000` | 2000 ms | cả hai đường ĐẠT ngay lần 1 (`$BOOT 1.2.0`) |

Cùng một độ dài xung (100 ms) cho hai kết quả trái ngược ⇒ **không có "độ dài đúng cho đường nạp"**
như bản 1.1.0/1.2.0 đã đoán; số 100 ms đạt lúc 10:51 chỉ là **may**. `0x24` là mã ASCII của **`$`**
(đầu khung `$ODO`) ⇒ esptool đang nói chuyện với **app đang chạy**, tức ESP **không** vào DOWNLOAD mà
công cụ vẫn `write_flash` — **ghi flash mù**. Đó là lý do có bước xác nhận DOWNLOAD.

| # | Bài | Lệnh | Tiêu chí ĐẠT |
|---|---|---|---|
| R14 | `--reset-only` làm ESP reset thật | `Agvflash --reset-only`, rồi trong `agvlink term` gõ **`nf`** | lệnh in `nhay EN lan 1/3 (giu LOW 2000 ms) -> VUA_BOOT` và `reset ve app: DAT o bac 2000 ms` và kết thúc **ĐẠT** (`$?` = 0); có `$BOOT,…,1.2.0,…` mới trong `Agvlog -e`; **`nf` phải cho `t` NHỎ** (vài giây, không phải hàng trăm nghìn ms) |
| R15 | `--reset-only` không báo ĐẠT giả | nếu ESP **không** reset (không `$BOOT`, `t_ms` tăng tiếp) | **KHÔNG ĐẠT** (`$?` = 4); in `ESP KHONG RESET: … da thu giu EN LOW: 2000 ms, 3000 ms, 5000 ms`; **không** còn dòng `- DAT` (bản 1.0.0 báo ĐẠT đúng ở tình huống này) |
| R16 | Xung dài hơn nữa (chỉ khi R15 xảy ra) | `Agvflash --reset-only --en-pulse-reset 8000` | nếu ĐẠT ⇒ ngưỡng thật > 5 000 ms → **báo lại để nâng `EN_PULSE_RESET_STEPS_MS`**; nếu vẫn không ⇒ quay lại đo `--hold-en 10` + VOM, và xem `docs/G3_GPIO_UART.md` mục 13.16 (đề xuất sửa phần cứng) |
| R21 | Hai thang riêng, cùng bắt đầu 2 s | `Agvflash -n new_release` | `--dry-run` in `-- vao DOWNLOAD (THANG RIENG cua duong NAP, 3 bac) --` và `-- reset cuoi (… THANG RIENG cua duong RESET) --`, cả hai đều `2000/3000/5000 ms`; **không** còn dòng `giu 100 ms` |
| R22 | Chỉ ghi flash sau khi xác nhận DOWNLOAD | `Agvflash -n new_release` rồi `Agvflash new_release` | `--dry-run` in `KIEM TRA da vao DOWNLOAD`, dòng `read_mac` **đứng trước** dòng `write_flash`. Chạy thật: in `vao DOWNLOAD: DAT o bac 2000 ms (lan 1/3)` rồi mới nạp; **không** còn `Invalid head of packet` |
| R23 | Không vào được thì **không ghi gì** | (chỉ khi gặp) ESP không vào DOWNLOAD ở cả 3 bậc | `$?` = **5**; in `KHONG VAO DUOC che do DOWNLOAD sau 3 bac … KHONG ghi flash` + `Flash tren ESP KHONG BI DOI`; **không** có dòng `write_flash` nào chạy. Thử tiếp: `Agvflash --en-pulse-nap 8000 new_release` |
| R24 | Nhớ bậc đã ăn | nạp 1 lần, rồi `cat ~/agv_link/en_pulse_last.json`, rồi `Agvflash -n new_release` | file có `"nap"` và `"reset"` kèm `_luc`; lần `--dry-run` sau in `giu <bậc đó> ms (bac da nho trong en_pulse_last.json)` và **bỏ** các bậc ngắn hơn |
| R25 | Hai cờ riêng | `Agvflash -n --en-pulse-nap 8000 --en-pulse-reset 2500 new_release` | in `giu 8000 ms (bi ep boi --en-pulse-nap / --en-pulse)` và `giu 2500 ms (bi ep boi --en-pulse-reset / --en-pulse)`; **không** in `2000/3000/5000` |

## Firmware quét tag (`new_scan`, 1.9.0-quet, THỬ NGHIỆM – không phát hành)

Chỉ dùng để khảo sát lại vị trí tag (AGV Map › SCAN). `new_release` không đổi. Cần cả `include/config_room.h` (Xuất cấu hình phòng)
và `include/config_scan.h` (AGV Map › SCAN › xác nhận bản đồ); thiếu file hoặc lệch mã khung là **lỗi biên dịch**.
- Build: `pio run -e new_scan`. Vào kho: `python3 tools/fwstore.py them fm1.9.0-quet-<phòng>_<ma4> new_scan --phong … --khung … --ma-khung … --ma-quet …`
  (web in sẵn lệnh). Nạp như bản thường (`Agvflash -n`, `Agvflash`); pin 3S không tắt khi nạp qua GPIO.
- Khởi động ở IDLE; gửi `$BOOT` (bản `-quet`), `$EVT,ROOM`, và nhắc `$EVT,SCAN_CFG,<mã quét>,<số điểm>,<số vòng>` mỗi 5 s.
- Chỉ chạy khi nhận `SCAN START` (khung `*CS`, ACK/NAK) **và** đã đặt pose tay **và** link sống. Gõ tay trong Agvterm:
  `scan start|pause|go|stop|info`. Mỗi điểm × mỗi hướng: quay → đứng yên → `SCAN_DUNG,vòng,điểm,hướng_độ` → dừng `SCAN_DWELL_MS` → `SCAN_DI`.
  Xong: `SCAN_DONE` rồi IDLE. Hướng bị chặn (tường / ToF) bị bỏ + `SCAN_SKIP`. Bỏ qua POSE của Pi khi quét. Tốc độ ≤ 120 mm/s.
- Giữ nguyên mọi hàng rào: watchdog lệnh 500 ms, biên bản đồ, ToF, chạm cản, pin 1S / 3S, hạn pha / lệnh. Sau PAUSE chỉ `SCAN GO` đi tiếp;
  `SCAN STOP` / `STOP` → IDLE. Không ghi NVS.
- Test: `pio test -e native -f test_scan`.

## Đo `V_XE_MAX`: quy trình `vtest air` → `vtest floor` → `vmax <x>`

Bản 1.2.0 **gỡ** trần tốc độ 200 mm/s và trần 40 % PWM (người dùng duyệt 28/11) và thay bằng **một** số:
`V_XE_MAX` – tốc độ xe **thật sự** chạy được. Số mặc định 200 trong `config.h` chỉ là **số tạm của luật
cũ**; phải **đo** rồi gõ vào `vmax`. Làm đúng thứ tự ba bước dưới đây, **không gộp**.

Trước khi bắt đầu: `agvlink status` phải là **PROTO**, `$BOOT` báo **`1.3.0`**, và trong `agvlink term`
gõ `vmax` phải thấy `200 mm/s (mac dinh)`.

**Bước 1 – `vtest air` (KÊ BÁNH).** Kê bánh khỏi mặt đất, **giữ pin 3S** (ESP lấy nguồn từ 3S), tay sẵn
công tắc pin. Gõ `vtest air`. Bốn bước tiến / lùi / xoay cw / xoay ccw, mỗi bước 3 s PWM ±100 %.

| Tiêu chí ĐẠT | Vì sao |
|---|---|
| cả 4 bước in `DAT` (không `DUNG SOM`) | dừng sớm là mất số đo, không phải kết quả |
| lệch 2 bánh ≤ **10 %** ở cả tiến và lùi | lệch hơn = một bên yếu / ma sát lệch ⇒ **sửa phần cứng trước**, đo tiếp vô nghĩa |
| chênh cw/ccw ≤ **10 %** | lệch hơn thì `gkcw` (chỉ bù được ±5 %) không gánh nổi |
| có dòng `so KE BANH la tran tren KHONG TAI - KHONG go vao vmax` | nhắc đúng việc: số không tải **cao hơn** số trên sàn |

**Số của `vtest air` KHÔNG được gõ vào `vmax`** – nó là trần trên của phần cứng khi không tải.
Dùng nó để biết “xe còn dư bao nhiêu”, và để phát hiện lệch trái/phải trước khi cho xe xuống sàn.

**Bước 2 – `vtest floor` (TRÊN SÀN).** Xe ở gốc (0,0) hướng +x, **đặt tấm bìa cách mũi xe ~700 mm** (cho
bước dừng khẩn), người đi theo xe, tay sẵn công tắc pin. Gõ `vtest floor`. Bảy bước:

| Bước | Tiêu chí ĐẠT |
|---|---|
| 1–2 tiến / lùi 800 mm | cả hai `DAT`; chênh tiến/lùi ≤ **10 %** mỗi bánh |
| 3–4 xoay 360° cw / ccw | cả hai `DAT`; **góc cuối lệch ≤ 10°**; chênh ω gyro ↔ encoder ≤ 10 % |
| 5 tăng tốc | có dòng `dat 90 % cua … sau … ms`; **độ vọt lố ≤ 15 %** (hơn thì PID cần chỉnh, không phải hạ `vmax`) |
| 6 giảm tốc | có dòng `quang giam toc … mm`; quãng này là số để chọn khoảng an toàn khi lập đường |
| 7 dừng khẩn | ToF **có** kích hoạt; **độ trượt** in ra; trượt âm nhiều (> 50 mm) = bánh quay trượt ⇒ giảm `vmax` |
| cuối | có dòng **`DE XUAT V_XE_MAX = <x> mm/s`** |

Nếu **bất kỳ** bước nào `DUNG SOM` thì firmware **không** đề xuất số nào – đọc dòng `ly do dung som`,
dọn nguyên nhân rồi chạy lại cả bài. Muốn huỷ giữa lúc chạy: `vtest abort` (hoặc `stop`).

**Bước 3 – gõ `vmax <x>`.** Lấy đúng số `<x>` mà bước 2 đề xuất (= bánh chậm nhất của tiến/lùi **trừ 5 %**):

```
vmax 185        # ví dụ, nếu bài thử đề xuất 185
vmax            # kiểm lại: phải báo "185 mm/s (go tay / NVS)"
tof info        # ngưỡng ToF phải tự đổi theo v mới
```

| Tiêu chí ĐẠT | |
|---|---|
| `vmax <x>` in `DA LUU NVS` | số giữ được sau khi mất điện |
| nhấn EN (reset) → `vmax` vẫn báo `<x> mm/s (go tay / NVS)` | kèm dòng `vmax: nap tu NVS` |
| `v <x+50>` bị **KẸP** về `<x>` kèm `$LOG`, **không** bị từ chối | luật mới của bản 1.2.0 |
| chạy lại `R7` (lộ trình thật) ở `vmax` mới mà **không** `PAUSE,TOF` oan | ngưỡng ToF đã cộng theo vận tốc |

Sau khi chốt được số: báo lại để **đưa vào `V_XE_MAX_MM_S` của `config.h`** (đổi mặc định cần hỏi trước),
và ghi số đo vào `data/<ngày>/README.md` kèm `$CSV,VT` mà `analysis/agv_rec.py` đã ghi.

## Ghi và vẽ dữ liệu (bước 5)

```bash
cd ~/codes_AGV
python3 analysis/agv_rec.py --pin 12.2 --note "xe cu ke banh"   # thay cho agvlink term; gõ lệnh như bình thường
python3 analysis/agv_rec.py -q --note "8.2 goto 615 125"          # -q/--quiet: ẩn $ODO/$STA, chỉ hiện $LOG/$EVT/$ACK/$NAK + [rec]
#   :pin <V>  :note <text>  :show (in dòng CSV)  :q
python3 analysis/plot_speed.py data/<ngày>/sweep_*.csv            # các SWEEP gộp 1 hình (2 bánh)
python3 analysis/plot_speed.py data/<ngày>/step_<giờ>.csv         # mỗi STEP 1 hình + bảng .md
```

- `agv_rec.py` chỉ nối `~/agv_link/esp.sock`, không mở cổng serial. `-q` / `--quiet` **chỉ đổi màn hình** – file CSV ghi như cũ; khi đang `--quiet` thì `:odo on` không bật lại được. Dùng `-q` cho bước 7 / 8 để đọc được `$EVT` giữa dòng `$ODO` 20 Hz. Mỗi lần chạy (`$CSV,META` … `$CSV,END`) ra 1 file CSV, đầu file là các dòng `# khoa=gia tri` (CPR, PID, chế độ, pin, ghi chú).
- `data/` **được commit** (CSV + PNG + .md) để làm báo cáo.
- `plot_speed.py`: SWEEP → PWM (duty thô %) → rpm, đánh dấu deadband; STEP → rpm đặt/đo + PWM (trục phụ), tính vọt lố, thời gian lên, thời gian xác lập (±5 %), sai số xác lập, % tick 20 ± 2 ms. Cần `python3-matplotlib` (đã cài bằng apt 2026-11-12).
- Setpoint RPM bị kẹp theo chế độ: `_bench` → `BENCH_MAX_RPM` (100); `_map` → 200 mm/s = 50,5 rpm (xe cũ). Tiêu đề hình ghi chế độ (KÊ BÁNH / TRÊN SÀN).
