// board_new.h - PHAN CUNG XE MOI (PLAN_AGV_NEW.md muc 1.4)
// Chi include qua board.h. Chi chua hang so (constexpr / #define), khong co ham, khong co bien.
// ESP32 DevKit 30 chan + module L298N (PWM tren IN) + INA219 + MPU6050 + VL53L0X.
// Chan theo so do PCB1 (Schematic1, nguoi dung doi chieu 2026-11-14) - docs/BRINGUP_NEW_PCB.md muc 1.
// Nguon: pin 1S Li-ion (sua 2026-11-18, truoc la 3S) -> PTC WH30-300 -> cong tac -> IRF4905 -> VBAT
//        -> LM2596 -> MBR30100CT -> F21 -> 5V
//        (crowbar BT151 + 1N4733) -> LD1117V33 -> 3V3 cam bien / encoder. ESP an VIN = 5V bo, chan 3V3 ESP de trong.
#pragma once
#include <stdint.h>

#define BOARD_NAME "NEW"

// ---------- Thiet bi co / khong (chi dung #if trong driver cua thiet bi do) ----------
#define HAS_INA219 1
#define HAS_VL53   1
#define HAS_BUMPER 1
#define HAS_BUZZER 1
#define HAS_VBAT_ADC 1   // do ap pin bang ADC1 tren PIN_VBAT_ADC (nguoi dung duyet 2026-11-16 / 2026-11-18)
#define HAS_PI_PWR_CUT 0   // TAT: ESP-GPIO23 de INPUT (khong lai, khong pull) - nguoi dung chot 2026-11-14.
                          // Sau nay (PCB2 co SS8050 open-drain keo Pi-GPIO3): HIGH = tat Pi (nhu bam nut).

// ---------- Chan an toan: OUTPUT LOW o dong dau setup() ----------
// 4 chan IN motor + coi. ESP-GPIO23 (PI_PWR_CUT) KHONG o day: giu INPUT mac dinh sau reset (2026-11-14).
constexpr int BOARD_SAFE_LOW_PINS[] = {32, 33, 25, 26, 13};

// ---------- Motor (module L298N) ----------
// ENA / ENB: jumper tren module (luon bat), khong noi ESP. OUT1..4 khong qua PCB. IN1..4 KHONG co R keo xuong
// -> chan thai noi luc ROM boot / nap code, motor co the giat -> luon ke banh khi nap.
constexpr int PIN_MOTOR_R_IN1 = 32;   // MA1 (motor A = banh phai) - so do 2026-11-14 (truoc ghi 33)
constexpr int PIN_MOTOR_R_IN2 = 33;   // MA2
constexpr int PIN_MOTOR_L_IN1 = 25;   // MB1 (motor B = banh trai) - so do 2026-11-14 (truoc ghi 26)
constexpr int PIN_MOTOR_L_IN2 = 26;   // MB2
constexpr int MOTOR_TIMER_R = 0;      // MCPWM_TIMER_0
constexpr int MOTOR_TIMER_L = 1;      // MCPWM_TIMER_1
constexpr int MOTOR_L_INVERT = 0;     // khung moi, do 2026-12-20 (t03 cal L: lenh tien -> banh tien)
constexpr int MOTOR_R_INVERT = 1;     // khung moi, do 2026-12-20 (t03 cal R: lenh tien -> banh LUI -> dao)
// new_t05 sweep B 2026-11-16, pin 12,1 V, ke banh: <=24% (61) = 0 rpm, 26% (66) = 0,27 rpm.
// Dat ngay duoi nguong bat dau quay: 25,1% = 64/255 (u=1% -> 0 rpm, u=2% -> ~66 duty bat dau quay).
constexpr int MOTOR_DEADBAND_L = 64;  // sweep B 2026-11-16
constexpr int MOTOR_DEADBAND_R = 64;  // sweep B 2026-11-16
constexpr uint32_t PWM_FREQ_HZ = 2000; // TODO do lai (buoc 4)
constexpr float MAX_RPM_L = 160.0f;   // TODO do lai (buoc 4)
constexpr float MAX_RPM_R = 160.0f;   // TODO do lai (buoc 4)
constexpr float BENCH_MAX_RPM = 60.0f; // tran RPM che do ke banh = rpm sweep o TEST_MAX_PCT. TODO do lai (buoc 5)

// ---------- Encoder (PCNT) ----------
constexpr int BOARD_ENC_PINS[] = {19, 18, 34, 39};   // danh sach chan tho (hwtest t00_pins)
constexpr int PIN_ENC_R_A = 19;       // ECD_MA1: encoder A = banh phai, pha A
constexpr int PIN_ENC_R_B = 18;       // ECD_MA2: pha B
constexpr int PIN_ENC_L_A = 34;       // ECD_MB1: encoder B = banh trai, pha A (chi doc)
constexpr int PIN_ENC_L_B = 39;       // ECD_MB2: pha B (chi doc)
constexpr bool ENC_R_PULLUP = true;   // GPIO18/19 co pull-up trong (song song R ngoai, vo hai)
constexpr bool ENC_L_PULLUP = false;  // GPIO34/39 khong co
// Ca 4 pha: R keo len 10k ngoai (R40-R43), encoder cap 3V3 tu LD1117 (so do). Van do VOM truoc buoc 3 (PLAN 4.4)
constexpr float ENC_CPR_L = 1760.0f;  // so dem / vong o giai ma 4x. new_t03 2026-11-16: 10 vong tay -> 17685 (lech 0,5%) -> giu
constexpr float ENC_CPR_R = 1760.0f;  // new_t03 2026-11-16: 10 vong tay -> |-17747| (lech 0,8%) -> giu
constexpr int ENC_L_INVERT = 1;       // khung moi 2026-12-20 (quay tay ve phia camera: count am -> dao; truoc 0)
constexpr int ENC_R_INVERT = 0;       // khung moi 2026-12-20 (quay tay ve phia camera: count am -> dao; truoc 1)
constexpr uint16_t ENC_GLITCH_APB = 100; // 1,25 us. TODO do lai (buoc 3-4)

// ---------- Co khi ----------
constexpr float WHEEL_RADIUS_M = 0.033f; // TODO do lai (buoc 6)
// Khoang cach 2 banh: do thuoc giua 2 diem tiep xuc 2026-11-16.
// Tinh chinh sau bang quay 360 do / UMBmark.
constexpr float WHEEL_BASE_MM = 169.0f;
constexpr float WHEEL_BASE_M = WHEEL_BASE_MM / 1000.0f;
// mm / count: 3 luot fwd 800 tren san 16/11, thuoc 795/808/808 mm; luot 2-3 khop thuoc
// 0,26% / 0,04%. Ti le L/R chot sau bang UMBmark.
constexpr float MM_PER_COUNT_L = 0.11572f;
constexpr float MM_PER_COUNT_R = 0.11683f;

// ---------- I2C ----------
constexpr int PIN_SDA = 14;
constexpr int PIN_SCL = 27;
constexpr uint32_t I2C_FREQ_HZ = 400000; // TODO do lai (buoc 1, 4)
constexpr uint8_t I2C_ADDR_MPU = 0x68;
constexpr uint8_t I2C_ADDR_INA219 = 0x40;
constexpr uint8_t I2C_ADDR_VL53 = 0x29;

// ---------- MPU6050: trung he truc xe (X toi truoc, Y trai, Z len) -> ma tran don vi ----------
constexpr int IMU_AXIS_SRC[3] = {0, 1, 2};
constexpr int IMU_AXIS_SIGN[3] = {+1, +1, +1};
constexpr int IMU_GYRO_FS_SEL = 0;       // +-250 do/s. TODO do lai (buoc 1, 6)
constexpr int IMU_DLPF_CFG = 4;          // TODO do lai (buoc 6)
// He so thang gyro Z. CHOT 2026-11-21 (buoc 7, UMBmark sq 600): tach tu ccw/cw 16:46 + 17:12 (gk 1 / gb -0,63:
// that 352,2 / -387,9 do) -> k 1,0267; kiem lai voi gk 1,027 / gb 0,06: data/2026-11-21/odom_173550 (ccw
// -0,7 do, 29 mm) + odom_174713 (cw +7,7 do, 14 mm). CON MO: cw lech +7,7 do (~2 %) - can luot cw lap lai.
// Phan tich: data/2026-11-21/README.md muc 7.
constexpr float GYRO_SCALE_CORR = 1.027f; // chot 2026-11-21 (buoc 7)
// Bias THEM cua gyro Z khi motor chay. odometry.cpp tru so nay (chi khi PWM khac 0):
// rate = (raw - bias_dung_yen - GYRO_MOVE_BIAS_DPS) * GYRO_SCALE_CORR.
// CHOT 2026-11-21 (buoc 7, UMBmark sq 600; data/2026-11-21/odom_173550 + odom_174713, README muc 7):
// +0,06 +-0,05 do/s (~0). So -0,63 ngay 16/11 (3 luot fwd 800) BI BAC: do la xe CONG THAT khi di thang
// (ti le L/R encoder lech ~1,3 %), khong phai troi gyro - gyro tho tren doan thang 21/11 cung -3,3 do/800 mm.
constexpr float GYRO_MOVE_BIAS_DPS = 0.06f;   // chot 2026-11-21 (buoc 7)
constexpr float ODOM_GYRO_WEIGHT = 1.0f;  // TODO do lai (buoc 7)

// ---------- PID toc do banh ----------
// new_t05 step 2026-11-16, deadband 64: 40 rpm sai so -1,9/+6,0 / -0,1/+6,6;
// 58 rpm sai so +0,7/+1,6 / -0,8/+1,9. DAT ca 2 muc.
constexpr float PID_W_KP = 0.5f;
constexpr float PID_W_KI = 0.8f;
constexpr float PID_W_KD = 0.0f;

// ---------- Can va cham ----------
constexpr int PIN_BUMPER_R = 21;         // LSW_R: R keo len 10k + tu 100 nF
constexpr int PIN_BUMPER_L = 35;         // LSW_L: chi doc, R keo len 10k + tu 100 nF
constexpr int LIM_ACTIVE_LEVEL = 0;      // nhan = LOW. TODO do lai (buoc 2)

// ---------- Coi, cat nguon Pi ----------
constexpr int PIN_BUZZER = 13;           // qua SS8050 tu 5V, HIGH = keu
constexpr int PIN_PI_PWR_CUT = 23;       // H60 chan 1. HAS_PI_PWR_CUT = 0 -> INPUT, khong dong toi.
                                         // PCB2 (han SAU bring-up): ESP23 -> 1k -> SS8050 B, C -> Pi-GPIO3, E -> GND;
                                         // BAT BUOC R keo xuong B-E (vd 10k) vi chan INPUT thai noi.

// ---------- Do ap pin VBAT_ADC (pin 1S Li-ion; nguong + mau keu o config.h) ----------
// GPIO36 = VP = ADC1_CH0: chan CHI VAO, co ADC1 -> doc duoc ca khi bat WiFi (du du an khong dung WiFi).
// Doc bang driver adc1_get_raw() cua IDF - KHONG dung ham doc analog cua Arduino (quy tac du an quy tac cung).
// Cau chia SUA TAY tren PCB ngay 2026-11-18: R30 = 20k (tren, tu VBAT), R31 = 22k (duoi, ve GND),
// nut giua vao VBAT_ADC. V_chan = V_pin * 22 / (20 + 22) -> V_pin = V_chan * 42 / 22 = V_chan * 1,909.
constexpr int PIN_VBAT_ADC = 36;                 // VBAT_ADC, chi doc
constexpr float VBAT_R_TOP_KOHM = 20.0f;         // R30 (do 2026-11-18)
constexpr float VBAT_R_BOT_KOHM = 22.0f;         // R31 (do 2026-11-18)
// He so chia ap DANH DINH (theo tri so dien tro): 42 / 22 = 1,909 - chi dung khi CHUA hieu chuan.
// Do thuc 2026-11-22 13:17 (dong ho, chip ESP32 MOI): cuc pin 1S = 3,78 V, nut giua VADC = 1,963 V
// -> ti le chia THAT 1,926 (cac lan tren chip cu: 20/11 3,89 / 2,01 = 1,935; 18/11 3,84 / 1,986 = 1,934).
// Tuc he so danh dinh doc CAO hon thuc -> bao pin yeu MUON. Vi vay firmware uu tien bang hieu chuan
// VBAT_CAL_* duoi day. (Cau chia khong doi khi thay bo - chi ADC cua chip doi.)
constexpr float VBAT_GAIN = (VBAT_R_TOP_KOHM + VBAT_R_BOT_KOHM) / VBAT_R_BOT_KOHM;
constexpr float VBAT_ADC_DIV = 1.0f / VBAT_GAIN; // V_chan = V_pin * VBAT_ADC_DIV (giu ten cu)
// >>> SO HIEU CHUAN ADC (raw <-> mV tai CUC PIN, do bang DONG HO) <<<
// Cach do: do bang DONG HO tai cuc pin, doc `vbat` cua env new_t02_io (dong in co "raw"), ghi lai cap so.
// Che do tu dong theo so dien vao (batt_core.h BattCal::mode()):
//   ca 4 so = 0            -> DANH DINH (he so VBAT_GAIN)
//   chi diem 1, diem 2 = 0 -> 1 DIEM: mV_pin = raw x MV1 / RAW1 (ti le qua goc)
//   du 2 diem              -> 2 DIEM: noi suy tuyen tinh
// >>> CHIP ESP32 MOI: DevKit xe moi da THAY BO ngay 2026-11-22 13:13 (MAC <ESP32_MAC>, co VRef
// trong eFuse). Moi chip co ADC rieng -> SO HIEU CHUAN CU KHONG CON DUNG, da bo.
// Diem 1 (chip moi, do 2026-11-22 13:17, firmware new_t02_io, che do 1 DIEM, CHO diem 2 o pin ~4,1 V
// hoac ~3,5 V): `vbat` raw 2198-2200 (sd 5,3-5,8 LSB - on hon han chip cu, sd 13-18 LSB) <-> dong ho
// tai cuc pin 1S = 3,78 V; nut giua VADC = 1,963 V -> ti le chia THAT 1,926 (danh dinh 1,909).
// BO (thuoc CHIP CU, khong dung nua): diem 2026-11-20 raw 2292 <-> 3890 mV; diem 2026-11-18 22:04
// raw 2251 <-> 3720 mV (chan VP tiep xuc kem).
constexpr int VBAT_CAL_RAW1 = 2199;     // raw ADC o diem 1 (chip moi, do 2026-11-22: 2198-2200)
constexpr int VBAT_CAL_MV1  = 3780;     // mV dong ho tai cuc pin o diem 1 (do 2026-11-22)
constexpr int VBAT_CAL_RAW2 = 0;        // TODO do lai: raw ADC o diem 2   <-- DIEN SO (pin ~4,1 V hoac ~3,5 V)
constexpr int VBAT_CAL_MV2  = 0;        // TODO do lai: mV dong ho diem 2  <-- DIEN SO

// ---------- VL53L0X ----------
// Chi so HIEU CHUAN cua rieng bo nay nam o day; nguong dung/canh bao chuyen sang config.h ngay
// 2026-11-21 (quy uoc, giong nhau tren 2 xe) va tu ban 1.2.0 TINH THEO VAN TOC (tof_thr_core.h; so cu 150 / 200 BO).
// Do TINH 2026-11-27 (xe dung yen, bia trang, 20 mau/moc, 6 moc 100-400 mm): cam bien doc DAI hon thuc
// o moi moc (e = +0,55 / +8,70 / +13,10 / +13,00 / +18,50 / +14,70 mm) -> bu AM. Chon -13 vi dung nhat
// o DUNG hai nguong dieu khien hanh vi xe: e = +0,10 mm tai nguong dung 200 va +0,00 mm tai nguong nhac 250;
// tam gan (100 mm) bao NGAN hon thuc 12,4 mm -> xe dung SOM hon, khong bao gio muon hon. Khong chon cach
// tuyen tinh (rms 3,27 tot hon 5,87) vi phep hoi quy khong on dinh: bo 1 moc la a doi 2 %, b doi 6,3 mm.
// So lieu + ly do day du: data/2026-11-27/README.md (nguoi dung duyet 2026-11-28).
//
// DO LAI 2026-11-28 bang `tools/tof_static_test.py` (20 mau moi moc, bia trang, xe dung yen) SAU khi da
// nap bu -13 - data/2026-11-28/tof_static_tomtat.csv:
//      d thuc 200 mm -> raw TB 218,75 (sd 1,86; min 215 max 222) => e_raw = +18,75 mm
//      d thuc 250 mm -> raw TB 273,05 (sd 1,70; min 271 max 277) => e_raw = +23,05 mm
// Voi bu -13 thi gia tri BAO RA con lech +5,90 / +9,60 mm (van DAI hon thuc). Trung binh hai moc doi
// bu -20,9 => chot -21: bao ra 197,8 / 252,1 mm (lech -2,3 / +2,1 mm, trong +-5 mm cua bai thu R8).
// sd <= 1,9 mm nen khong can lay nhieu mau hon. Bu nay con CHINH DUOC khi dang chay bang `tof bu <mm>`
// (luu NVS, ban 1.2.0) - so o day la MAC DINH va la cho quay ve khi go `tof bu def`.
constexpr int TOF_OFFSET_MM = -21;       // chot 2026-11-28 (do tinh 28/11; truoc do -13)

// ---------- INA219 ----------
// INA219: VIN+ = VBAT, VIN- = VMOT -> chi do dong nhanh motor (khong gom 5V logic).
constexpr float INA_SHUNT_OHM = 0.1f;    // TODO do lai (buoc 1)
constexpr float INA_MAX_A = 3.2f;        // TODO do lai (buoc 1)
// Nguong pin (BATT_WARN_MV / BATT_CRIT_MV / BATT_HYST_MV / BATT_CLEAR_MV) chuyen sang config.h
// ngay 2026-11-18 cung voi viec doi sang pin 1S: cac so 3S 10 500 / 9 900 mV da BO.
