// power.h - driver do nguon: INA219 (HAS_INA219) va do ap pin bang ADC1 (HAS_VBAT_ADC).
// Bo khong co -> powerAvailable() / powerVbatAvailable() = false, $PWR gui truong rong.
// Chi power.cpp duoc dung #if HAS_INA219 / HAS_VBAT_ADC; noi khac hoi qua 2 ham Available().
#pragma once
#include <stdint.h>
#include "batt_core.h"   // BattCalMode (bang hieu chuan VBAT)

bool powerAvailable();
// Hien thuc 2026-11-24 (ban 5.22): ghi config 0x399F roi doc lai de khang dinh co thiet bi.
bool powerInit();
// Doc gia tri moi nhat DA LUU (khong cham bus). false = khong co thiet bi / dang MAT KET NOI /
// chua co so do nao -> nguoi goi phai de truong $PWR RONG, KHONG duoc coi la pin kiet.
bool powerRead(int32_t& busMv, int32_t& curMa, int32_t& powMw);

// ---------- INA219: do ap bus (pin 3S cua motor) + dong nhanh motor ----------
// Ket qua 1 lan doc INA219.
struct PowerSample {
    int32_t busMv = 0;     // ap bus = ap pin 3S (LSB 4 mV)
    int32_t shuntUv = 0;   // ap tren shunt [uV] (LSB 10 uV, co dau)
    int32_t curMa = 0;     // = shuntUv / INA_SHUNT_OHM (INA_SHUNT_OHM CHUA hieu chuan)
    int32_t powMw = 0;     // = busMv x curMa / 1000
    uint32_t tMs = 0;      // millis() luc doc
};

// Goi MOI vong loop(): tu doc moi POWER_READ_PERIOD_MS (200 ms), 2 giao dich I2C ngan
// (~0,2 ms o 400 kHz) - KHONG cho, khong delay(). true DUNG MOT LAN khi vua co so do moi.
// Moi lan doc deu bao cho i2c_health (INA219) -> $EVT,I2C_LOST / I2C_BACK.
bool powerPoll(uint32_t nowMs);
bool powerPresent();                     // INA219 dang doc duoc (i2c_health: present + da tung ok)
const PowerSample* powerLastSample();    // nullptr = chua co so do
void powerPrintInfo();                   // 2 dong $LOG cho lenh `pwr` / `info` cua env thu

// ---------- Do ap pin qua cau chia VBAT -> PIN_VBAT_ADC (board_*.h) ----------
bool powerVbatAvailable();
bool powerVbatInit();                 // false neu chan khong thuoc ADC1 / bo khong co
// Che do dang dung de doi raw -> mV pin: DANH DINH (he so VBAT_GAIN) / 1 DIEM / 2 DIEM.
BattCalMode powerVbatCalMode();
// In 1 dong giai thich che do hieu chuan dang dung (VBAT_GAIN / VBAT_CAL_* nam o board_*.h nen chi
// file nay duoc doc). Bo khong co cau chia -> in dong "khong co".
void powerVbatPrintCal();
// ---------- Bang hieu chuan VBAT sua duoc luc chay (FINALFIX muc 2, 2026-11-28) ----------
// Mac dinh = VBAT_CAL_* cua board_*.h. Lenh go tay `vbat cal <mV>` (battery.cpp) ghep raw dang doc voi
// so mV do bang DONG HO -> vcalAdd() (vbatcal_core.h) -> powerVbatCalSet() -> luu NVS.
// So trong board_*.h KHONG doi (van la mac dinh khi chua ai hieu chuan / sau `vbat clr`).
void powerVbatCalInit();              // setup(), SAU nvsInit(): nap bang tu NVS neu co
const BattCal& powerVbatCal();        // bang DANG DUNG
const BattCal& powerVbatCalBoard();   // bang trong board_*.h (de in doi chieu; bo khong co -> bang trong)
bool powerVbatCalFromNvs();           // true = bang dang dung lay tu NVS (khong phai cua board)
bool powerVbatCalSet(const BattCal& c);   // false = bang khong dung duoc; chi doi trong RAM
void powerVbatCalReset();             // ve bang cua board (chi RAM; nguoi goi xoa NVS rieng)

// CHAN DOAN (chi de IN, khong tham gia phep do): nguon he so hieu chuan ADC cua IDF va vref dung thuc.
// esp_adc_cal_characterize() tra ve EFUSE_VREF / EFUSE_TP / DEFAULT_VREF - DEFAULT_VREF = chip KHONG co
// eFuse vref -> IDF dung 1100 mV danh dinh, sai so co the toi +-10 % (nghi can so 1 cua sai lech +4,9 %).
const char* powerVbatAdcCalSrc();   // "EFUSE_VREF" / "EFUSE_TP" / "DEFAULT_VREF" / "?" (chua khoi tao)
int powerVbatVrefMv();              // vref IDF dang dung (mV); 0 = chua khoi tao / bo khong co

// Ket qua 1 cua so BATT_ADC_SAMPLES mau.
struct VbatSample {
    int raw = 0;        // raw ADC trung binh (12 bit)
    int rawMin = 0;
    int rawMax = 0;
    int32_t pinMv = 0;  // mV tai chan ADC (da qua bang hieu chuan eFuse cua IDF)
    int32_t battMv = 0; // mV tai cuc pin (x VBAT_GAIN, hoac bang 2 diem hieu chuan neu da dien)
    float rawSd = 0.0f; // do lech chuan raw cua BATT_ADC_SAMPLES mau (LSB) - chan doan nhieu
    uint32_t tMs = 0;   // millis() luc gom DU mau (cuoi cua so) - de doi chieu voi su kien khac
};

// KHONG CHAN: moi lan goi chi lay toi da BATT_ADC_BURST mau (cach nhau BATT_SAMPLE_GAP_MS).
// Tra ve true DUNG MOT LAN khi vua gom du BATT_ADC_SAMPLES mau -> out hop le (chu ky BATT_READ_PERIOD_MS).
bool powerVbatPoll(uint32_t nowMs, VbatSample& out);
