// board_old.h - PHAN CUNG XE CU (PLAN_AGV_NEW.md muc 1.4)
// Chi include qua board.h. Chi chua hang so (constexpr / #define), khong co ham, khong co bien.
// Nguon chan: ESP32_AGV_old/include/cfg-pinIO.h, SCAN_AGV_OLD.md muc 3.
// Driver: L298N, PWM tren chan IN (comment "L9110S" trong code cu la SAI - da xac nhan tren xe).
#pragma once
#include <stdint.h>

#define BOARD_NAME "OLD"

// ---------- Thiet bi co / khong (chi dung #if trong driver cua thiet bi do) ----------
#define HAS_INA219 0   // khong do pin: $PWR gui truong rong, khong chan motor theo ap
#define HAS_VBAT_ADC 0 // khong co cau chia VBAT -> khong do ap pin bang ADC. Pin xe cu la 3S:
                       // nguong 1S trong config.h KHONG ap dung o day; nguoi thu xem dong ho LED tren pin.
#define HAS_VL53   0
#define HAS_BUMPER 0
#define HAS_BUZZER 0
#define HAS_PI_PWR_CUT 0

// Bu khoang cach ToF: xe cu KHONG co VL53L0X (HAS_VL53 = 0) nen so nay khong duoc dung o dau; giu lai
// de ma dung chung (tofbu.cpp - bu chinh duoc luc chay bang `tof bu`) build duoc cho ca hai bo ma khong
// phai dat `#if HAS_VL53` ngoai driver. Lap cam bien cho xe cu thi phai DO LAI (xem data/2026-11-28 muc 7).
constexpr int TOF_OFFSET_MM = 0;

// ---------- Chan an toan: OUTPUT LOW o dong dau setup() ----------
constexpr int BOARD_SAFE_LOW_PINS[] = {33, 32, 25, 26};

// ---------- Motor (L298N) ----------
// Trai = motor A cu (cfg-pinIO.h:5-6), phai = motor B cu (cfg-pinIO.h:7-8)
constexpr int PIN_MOTOR_L_IN1 = 33;
constexpr int PIN_MOTOR_L_IN2 = 32;
constexpr int PIN_MOTOR_R_IN1 = 25;
constexpr int PIN_MOTOR_R_IN2 = 26;
constexpr int MOTOR_TIMER_L = 0;      // MCPWM_TIMER_0 (nhu motor_driver.h:13-14)
constexpr int MOTOR_TIMER_R = 1;      // MCPWM_TIMER_1 (nhu motor_driver.h:17-18)
constexpr int MOTOR_L_INVERT = 1;     // old_t03_encoder_bench 2026-11-12: lenh tien -> banh L quay lui
constexpr int MOTOR_R_INVERT = 0;     // old_t03_encoder_bench 2026-11-12: banh R quay tien dung
// Deadband (thang 0-255): old_t05_speed_bench `sweep` 2026-11-12, pin 12,2 V, PWM 2 kHz, ke banh: ca 2 banh bat dau
// quay o 18 % duty tho = 46/255 (vua qua deadband da ~35-45 rpm). Thay 15 / 10 cu (maintestPID.cpp:200-201, sai).
constexpr int MOTOR_DEADBAND_L = 46;
constexpr int MOTOR_DEADBAND_R = 46;
constexpr uint32_t PWM_FREQ_HZ = 2000; // motor_driver.h:22. TODO do lai (buoc 4)
constexpr float MAX_RPM_L = 160.0f;   // maintestPID.cpp:17. TODO do lai (buoc 4)
constexpr float MAX_RPM_R = 160.0f;
// Tran RPM o che do KE BANH (BENCH, env _bench): rpm do bang `sweep` o TEST_MAX_PCT (40 %).
constexpr float BENCH_MAX_RPM = 100.0f; // sweep 2026-11-12 o 40 %: L 102,8 / R 106,4 rpm (pin 12,2 V) -> lam tron 100

// ---------- Encoder (PCNT) ----------
// Da xac nhan tren xe (nguoi dung, 2026-11-12): encoder dung 4 chan GPIO35, 34, 39, 36 (chi doc,
// khong co pull-up trong), co tro keo len 3,3 V BEN NGOAI -> tin hieu 3,3 V, an toan cho ESP32.
// Danh sach chan tho cho buoc 0 (env old_t00_pins): quay tay tung banh de biet chan nao thuoc banh nao.
constexpr int BOARD_ENC_PINS[] = {35, 34, 39, 36};
// Banh <-> chan da xac nhan bang old_t00_pins (quay tay, 2026-11-12): trai = 36/39, phai = 35/34 (dung cfg-pinIO.h:10-13).
// Thu tu pha A/B trong cung banh chua xac dinh: giai ma 4x doi A/B chi doi dau -> chot ENC_*_INVERT o buoc 3.
constexpr int PIN_ENC_L_A = 36;       // cfg-pinIO.h:10
constexpr int PIN_ENC_L_B = 39;       // cfg-pinIO.h:11
constexpr int PIN_ENC_R_A = 35;       // cfg-pinIO.h:12
constexpr int PIN_ENC_R_B = 34;       // cfg-pinIO.h:13
constexpr bool ENC_L_PULLUP = false;  // keo len 3,3 V ben ngoai (GPIO34-39 khong co pull-up trong)
constexpr bool ENC_R_PULLUP = false;  // keo len 3,3 V ben ngoai
// CPR = so dem / 1 vong banh o giai ma 4x (truoc 2026-11-12 ten la ENC_PPR_*).
// TAM (2026-11-12, buoc 3, old_t03_encoder_bench tren ban, banh ke): L = trung vi 7 luot (bo luot 1) 2033..2059 -> 2036 (+-0,5 %);
// R = luot 1 (2044): cac luot sau lech gan nhu luon am (sai lech do co dinh - ro hop so / cach do), CPR troi toi 2124.
// Gia tri cu 1760 / 1720 (440 / 430 x 4) la sai.
// NGHI NGO (2026-11-12, buoc 6): chu vi banh lan tay ~220 mm va mm/count do san 0,1164 -> CPR thuc co the ~1890.
// CHUA SUA: PID toc do (buoc 5) da chinh voi 2036 / 2044; ENC_CPR chi con dung de doi count -> "rpm" cho vong toc do.
// Quang duong / odometry KHONG dung ENC_CPR ma dung MM_PER_COUNT_* (ben duoi).
constexpr float ENC_CPR_L = 2036.0f;  // TAM (nghi ~1890) - xem ghi chu tren
constexpr float ENC_CPR_R = 2044.0f;  // TAM (nghi ~1890)
constexpr int ENC_L_INVERT = 0;       // old_t03_encoder_bench 2026-11-12: count tang khi banh tien
constexpr int ENC_R_INVERT = 0;       // old_t03_encoder_bench 2026-11-12: count tang khi banh tien
constexpr uint16_t ENC_GLITCH_APB = 100; // 1,25 us (toi da 1023). TODO do lai (buoc 3-4)

// ---------- Co khi ----------
// Hieu chuan SAN buoc 6 (nguoi dung do 2026-11-12, old_t06_move_map, pin 12,2 V):
//  - fwd 500 x 3: thuoc 590 / 591 / 595 mm (TB ~593), count L 5082 / R 5109 (TB 5095) -> 593 / 5095 = 0,1164 mm/count.
//    L / R lech 0,5 % -> bo qua, dung chung 1 gia tri.
//  - turn +360 x 3: lo +40 / +43 / +48 do; turn -360 x 3: lo 45 / 39 / 42 do -> goc that ~403 do (7,03 rad);
//    |count L| + |count R| ~ 9465 / lan -> B = 9465 x 0,1164 / 7,03 ~ 157 mm (cu 150, cfg-HWdata.h:8).
//  - Chu vi banh lan tay ~220 mm -> duong kinh ~70 mm (truoc ghi 65 mm do thuoc).
// Quang duong va goc tinh tu count LUON dung MM_PER_COUNT_* va WHEEL_BASE_MM (so do san), khong qua R / CPR.
// Buoc 7 (2026-11-13, 3 x sq 600 ccw + 3 x cw, firmware d358832): tren 24 doan thang goc encoder - goc gyro = +1,0 do
// / 600 mm (da cong bias gyro khi chay: ~+1,4 do so voi thuc te) -> moi count banh R di it hon banh L ~0,5 %
// (khop buoc 6: fwd 500 count R nhieu hon L 0,53 %). Tach L / R +-0,25 %, GIU trung binh 0,1164.
constexpr float MM_PER_COUNT_L = 0.1167f;
constexpr float MM_PER_COUNT_R = 0.1161f;
constexpr float WHEEL_BASE_MM = 157.0f;
constexpr float WHEEL_BASE_M = WHEEL_BASE_MM / 1000.0f;
constexpr float WHEEL_RADIUS_M = 0.035f;  // duong kinh ~70 mm (chu vi lan tay ~220 mm, 2026-11-12); chi de tham khao

// ---------- I2C ----------
constexpr int PIN_SDA = 21;              // maintestMOVE.cpp:10
constexpr int PIN_SCL = 22;              // maintestMOVE.cpp:11
constexpr uint32_t I2C_FREQ_HZ = 400000; // maintestMOVE.cpp:187
constexpr uint8_t I2C_ADDR_MPU = 0x68;

// ---------- MPU6050 ----------
// Xe cu lap MPU xoay 90 do. Hang = truc xe (x toi truoc, y trai, z len);
// IMU_AXIS_SRC: 0 = X_mpu, 1 = Y_mpu, 2 = Z_mpu; IMU_AXIS_SIGN: +1 / -1.
// Gia dinh chip ngua len, +Y_mpu huong toi truoc -> x = +Y, y = -X, z = +Z.
// CAN KIEM TRA TREN XE (buoc 1): nang dau xe -> ax > 0; nang canh trai -> ay > 0; quay CCW -> gz > 0.
constexpr int IMU_AXIS_SRC[3] = {1, 0, 2};
constexpr int IMU_AXIS_SIGN[3] = {+1, -1, +1};
constexpr int IMU_GYRO_FS_SEL = 0;       // +-250 do/s (131 LSB) nhu ban cu. TODO do lai (buoc 1, 6)
constexpr int IMU_DLPF_CFG = 4;          // ~20 Hz. TODO do lai (buoc 6)
// old_t06_move_map 2026-11-12 (move_203927): turn 360 do que lo 0 do, gyro Z tich phan 356,05 do -> 360 / 356,05 = 1,011.
// Buoc 7 (2026-11-13, firmware d358832, sq 600 quay theo gyro): goc that ccw 356,7 do khi gyro bao 359,5 (+2,87);
// cw -360,8 khi gyro bao -359,5 (+1,33) - huong do bang mat +-2 do. Luc do tach thanh thang do +0,215 %
// (1,011 / 1,00215 = 1,009) va bias khi motor chay 0,079 do/s; phan bias da bi bac bo (xem GYRO_MOVE_BIAS_DPS).
// Chot 1,009 (2026-11-13): voi gb 0, sai goc sau 1 vong +0,40 (ccw) / -0,41 do (cw) = thang do con du +0,11 %,
// nho hon sai so do (+-0,3 do) -> khong doi.
constexpr float GYRO_SCALE_CORR = 1.009f;
// Bias gyro Z them vao khi PWM khac 0 (do/s, tho - tru cung voi bias dung yen).
// 0,08 -> 0 (2026-11-13, buoc 7 chot, PLAN ban 5.12): do lai huong bang keo dai truc xe toi tuong x = +1373 (+-0,3 do),
// sq 600 moi chieu 1 vong voi gb 0,08 va gb 0. Sai (thuc - odo) = b x T + s x goc: gb 0,08 -> +1,5 (ccw) / +2,7 do (cw)
// => b = +0,069 do/s (tru THUA gan dung 0,08); gb 0 -> +0,40 / -0,41 do => b = 0,000 do/s, s = +0,11 % (trong sai so do).
// Bias "khi motor chay" cua ban 5.11 la sai so do huong bang mat (+-2 do). File: data/2026-11-13/odom_134852, 145909,
// 151010, 151403. Giu co che gb (lenh `gb` cua t07) de thu lai khi can.
constexpr float GYRO_MOVE_BIAS_DPS = 0.0f;
constexpr float ODOM_GYRO_WEIGHT = 1.0f;  // TODO do lai (buoc 7)

// ---------- PID toc do banh (he so cu khong dung duoc vi loi 8.2) ----------
// Chot buoc 5 (2026-11-12, ke banh, pin 12,2 V, old_t05_speed_bench): step 40 / 70 rpm ca 2 banh dat
// (data/2026-11-12/step_152637, 152946, 152959, 153010: e_xl <= 1,7 %, vot lo <= 8,7 %, t_xl 0,32 s).
// Bo cu 0,3 / 1,0 / 0: R40 vot lo 10,3 %, t_xl 1,08 s (step_152401).
constexpr float PID_W_KP = 0.5f;
constexpr float PID_W_KI = 0.8f;
constexpr float PID_W_KD = 0.0f;
