// power.cpp - driver INA219 (PLAN_AGV_NEW.md 1.2, hien thuc 2026-11-24 ban 5.22 PHA A)
// + do ap pin qua ADC1 (VBAT_ADC, 2026-11-18). Chi file nay duoc #if HAS_INA219 / HAS_VBAT_ADC.
//
// INA219 (0x40, board_new.h): VIN+ = VBAT (pin 3S), VIN- = VMOT -> do ap bus = AP PIN 3S va dong
// nhanh motor. KHONG dung thanh ghi calibration 0x05 (0x04 current / 0x03 power): dong duoc tinh
// tu shunt trong firmware de khong phu thuoc 1 thanh ghi chua hieu chuan.
//   0x00 config : ghi 0x399F (32 V, PGA /8 = +-320 mV, 12 bit, do lien tuc shunt + bus) roi DOC LAI
//   0x02 bus    : bit 15:3, LSB 4 mV
//   0x01 shunt  : co dau, LSB 10 uV -> dong [mA] = shunt_uV / 1000 / INA_SHUNT_OHM
// INA_SHUNT_OHM = 0,1 om va INA_MAX_A = 3,2 A trong board_new.h CHUA HIEU CHUAN (// TODO do lai)
// -> AP BUS tin duoc, DONG / CONG SUAT chi dung de SO SANH TUONG DOI giua cac luot.
// PHA A: file nay CHI DO. Khong co nguong pin 3S, khong mau coi, khong dung xe (PHA B moi lam).
// ADC: dung driver adc1_get_raw() cua IDF - KHONG dung ham doc analog cua Arduino (quy tac du an quy tac cung).
#include <Arduino.h>
#include <math.h>
#include "board.h"
#include "config.h"
#include "batt_core.h"
#include "nvstore.h"
#include "power.h"
#include "i2c_bus.h"
#include "i2c_health.h"
#include "uart_link.h"

bool powerAvailable() { return HAS_INA219 != 0; }
bool powerVbatAvailable() { return HAS_VBAT_ADC != 0; }

#if HAS_INA219

static constexpr uint8_t INA_REG_CONFIG = 0x00;
static constexpr uint8_t INA_REG_SHUNT = 0x01;
static constexpr uint8_t INA_REG_BUS = 0x02;
static constexpr uint16_t INA_CONFIG_VAL = 0x399F;   // = gia tri sau reset (32 V, PGA /8, 12 bit, lien tuc)

static PowerSample s_ina;
static bool s_inaHave = false;        // da co it nhat 1 so do
static uint32_t s_inaNextMs = 0;
static uint32_t s_inaReads = 0, s_inaErrs = 0;

static bool inaRead16(uint8_t reg, uint16_t& val) {
    uint8_t b[2];
    if (!i2cReadRegs(I2C_ADDR_INA219, reg, b, 2)) return false;
    val = (uint16_t)(((uint16_t)b[0] << 8) | b[1]);
    return true;
}

bool powerInit() {
    // Ghi config (16 bit, 1 giao dich) roi DOC LAI de khang dinh dung co thiet bi o 0x40 - doc lai lech
    // thi coi nhu khong co (tranh in so rac). KHONG dung thanh ghi calibration 0x05.
    bool ok = i2cWriteReg16(I2C_ADDR_INA219, INA_REG_CONFIG, INA_CONFIG_VAL);
    uint16_t cfg = 0;
    ok = ok && inaRead16(INA_REG_CONFIG, cfg) && cfg == INA_CONFIG_VAL;
    i2cHealthReport(I2cDev::INA, ok, millis());
    if (!ok) return false;
    s_inaNextMs = millis();
    return true;
}

bool powerPoll(uint32_t nowMs) {
    if ((int32_t)(nowMs - s_inaNextMs) < 0) return false;
    s_inaNextMs = nowMs + POWER_READ_PERIOD_MS;
    uint16_t rawBus = 0, rawShunt = 0;
    bool ok = inaRead16(INA_REG_BUS, rawBus) && inaRead16(INA_REG_SHUNT, rawShunt);
    i2cHealthReport(I2cDev::INA, ok, nowMs);
    if (!ok) {
        s_inaErrs++;
        return false;
    }
    s_inaReads++;
    PowerSample p;
    p.busMv = (int32_t)((rawBus >> 3) * 4);                  // bit 15:3, LSB 4 mV
    p.shuntUv = (int32_t)((int16_t)rawShunt) * 10;           // co dau, LSB 10 uV
    float r = INA_SHUNT_OHM > 0.0f ? INA_SHUNT_OHM : 1.0f;   // chia 0 an toan
    p.curMa = (int32_t)lroundf((float)p.shuntUv / 1000.0f / r);
    p.powMw = (int32_t)lroundf((float)p.busMv * (float)p.curMa / 1000.0f);
    p.tMs = nowMs;
    s_ina = p;
    s_inaHave = true;
    return true;
}

bool powerPresent() { return s_inaHave && i2cDevPresent(I2cDev::INA); }
const PowerSample* powerLastSample() { return s_inaHave ? &s_ina : nullptr; }

bool powerRead(int32_t& busMv, int32_t& curMa, int32_t& powMw) {
    if (!powerPresent()) {
        busMv = curMa = powMw = 0;
        return false;
    }
    busMv = s_ina.busMv;
    curMa = s_ina.curMa;
    powMw = s_ina.powMw;
    return true;
}

void powerPrintInfo() {
    const I2cDevStat& h = i2cDevStat(I2cDev::INA);
    if (!s_inaHave) {
        linkLog("pwr INA219 0x%02X: CHUA co so do nao (%s, doc %lu, loi %lu) - kiem day I2C / powerInit()",
                I2C_ADDR_INA219, h.present ? "bus coi la CO" : "MAT KET NOI", (unsigned long)s_inaReads,
                (unsigned long)s_inaErrs);
        return;
    }
    linkLog("pwr INA219 0x%02X %s: pin 3S %ld mV | shunt %ld uV | dong %ld mA | %ld mW | t %lu ms",
            I2C_ADDR_INA219, powerPresent() ? "CO" : "MAT KET NOI (so do cu)", (long)s_ina.busMv,
            (long)s_ina.shuntUv, (long)s_ina.curMa, (long)s_ina.powMw, (unsigned long)s_ina.tMs);
    // Ban 1.1.0: TACH 2 dong (ghep lai dai 137 ky tu -> truoc ban 1.1.0 bi BO HAN, khong in gi).
    linkLog("pwr: chu ky %lu ms | doc %lu | loi %lu (lien tiep %u)", (unsigned long)POWER_READ_PERIOD_MS,
            (unsigned long)s_inaReads, (unsigned long)s_inaErrs, (unsigned)h.nConsecErr);
    linkLog("pwr: shunt %.3f om, tran %.1f A - CHUA HIEU CHUAN (ap bus tin duoc, dong chi de so sanh)",
            (double)INA_SHUNT_OHM, (double)INA_MAX_A);
}

#else

bool powerInit() { return false; }
bool powerPoll(uint32_t) { return false; }
bool powerPresent() { return false; }
const PowerSample* powerLastSample() { return nullptr; }
bool powerRead(int32_t& busMv, int32_t& curMa, int32_t& powMw) {
    busMv = curMa = powMw = 0;
    return false;
}
void powerPrintInfo() { linkLog("pwr: bo khong co INA219 (HAS_INA219 = 0) - khong do duoc pin 3S / dong motor"); }

#endif

// ---------------------------------------------------------------- VBAT qua ADC1
#if HAS_VBAT_ADC
#include <driver/adc.h>
#include <esp_adc_cal.h>

static esp_adc_cal_characteristics_t s_cal;
static adc1_channel_t s_ch = ADC1_CHANNEL_0;
static bool s_ok = false;
static esp_adc_cal_value_t s_calSrc = ESP_ADC_CAL_VAL_DEFAULT_VREF;   // chi de IN (chan doan)

// Cua so dang gom (trang thai cua may lay mau khong chan)
static int32_t s_sum = 0;
static int64_t s_sumSq = 0;          // de tinh do lech chuan raw (chan doan nhieu)
static int s_n = 0;
static int s_min = 0, s_max = 0;
static uint32_t s_nextBurstMs = 0;   // moc lay chum mau ke tiep
static uint32_t s_nextWindowMs = 0;  // moc bat dau cua so ke tiep
static uint32_t s_windowStartMs = 0; // luc bat dau cua so dang gom

// Bang hieu chuan: mac dinh = board_new.h (DANH DINH / 1 DIEM / 2 DIEM - BattCal::mode()), co the thay
// bang NVS hoac bang lenh `vbat cal <mV>` (FINALFIX muc 2). s_vcalBoard KHONG bao gio doi.
static const BattCal s_vcalBoard = {VBAT_CAL_RAW1, VBAT_CAL_MV1, VBAT_CAL_RAW2, VBAT_CAL_MV2};
static BattCal s_vcal = {VBAT_CAL_RAW1, VBAT_CAL_MV1, VBAT_CAL_RAW2, VBAT_CAL_MV2};
static bool s_vcalNvs = false;

BattCalMode powerVbatCalMode() { return s_vcal.mode(); }
const BattCal& powerVbatCal() { return s_vcal; }
const BattCal& powerVbatCalBoard() { return s_vcalBoard; }
bool powerVbatCalFromNvs() { return s_vcalNvs; }

bool powerVbatCalSet(const BattCal& c) {
    if (!c.valid()) return false;
    s_vcal = c;
    s_vcalNvs = false;   // nguoi goi luu NVS xong se goi powerVbatCalInit() lan sau khi khoi dong
    return true;
}

void powerVbatCalReset() {
    s_vcal = s_vcalBoard;
    s_vcalNvs = false;
}

void powerVbatCalInit() {
    s_vcal = s_vcalBoard;
    s_vcalNvs = false;
    BattCal c;
    if (nvsLoadVcal(c)) {
        s_vcal = c;
        s_vcalNvs = true;
        linkLog("vbat: nap bang hieu chuan tu NVS (%s: raw %d=%d mV, raw %d=%d mV) - `vbat clr` de ve board",
                battCalModeName(c.mode()), c.raw1, c.mv1, c.raw2, c.mv2);
    }
}

const char* powerVbatAdcCalSrc() {
    if (!s_ok) return "?";
    switch (s_calSrc) {
        case ESP_ADC_CAL_VAL_EFUSE_VREF: return "EFUSE_VREF";
        case ESP_ADC_CAL_VAL_EFUSE_TP:   return "EFUSE_TP";
        case ESP_ADC_CAL_VAL_DEFAULT_VREF: return "DEFAULT_VREF";
        default: return "?";
    }
}

int powerVbatVrefMv() { return s_ok ? (int)s_cal.vref : 0; }

bool powerVbatInit() {
    int ch = digitalPinToAnalogChannel(PIN_VBAT_ADC);
    if (ch < 0 || ch > 7) return false;          // kenh 8..19 = ADC2, khong dung duoc
    s_ch = (adc1_channel_t)ch;
    adc1_config_width(ADC_WIDTH_BIT_12);
    adc1_config_channel_atten(s_ch, ADC_ATTEN_DB_12);   // tam ~0..2,45 V tuyen tinh, tran ~3,1 V (DB_11 cu = DB_12, da deprecated)
    // Giu nguyen phep do; chi NHO lai nguon he so (EFUSE_VREF / EFUSE_TP / DEFAULT_VREF) de in chan doan.
    s_calSrc = esp_adc_cal_characterize(ADC_UNIT_1, ADC_ATTEN_DB_12, ADC_WIDTH_BIT_12, 1100, &s_cal);
    s_ok = true;
    s_sum = 0; s_sumSq = 0; s_n = 0;
    s_nextBurstMs = s_nextWindowMs = s_windowStartMs = millis();
    return true;
}

bool powerVbatPoll(uint32_t nowMs, VbatSample& out) {
    if (!s_ok) return false;
    if (s_n == 0) {                                      // dang cho chu ky moi
        if ((int32_t)(nowMs - s_nextWindowMs) < 0) return false;
        s_nextBurstMs = nowMs;
        s_windowStartMs = nowMs;
    }
    if ((int32_t)(nowMs - s_nextBurstMs) < 0) return false;
    s_nextBurstMs = nowMs + BATT_SAMPLE_GAP_MS;
    for (int k = 0; k < BATT_ADC_BURST && s_n < BATT_ADC_SAMPLES; k++) {   // ~30 us / mau
        int r = adc1_get_raw(s_ch);
        if (s_n == 0) { s_min = s_max = r; }
        else if (r < s_min) s_min = r;
        else if (r > s_max) s_max = r;
        s_sum += r;
        s_sumSq += (int64_t)r * (int64_t)r;
        s_n++;
    }
    if (s_n < BATT_ADC_SAMPLES) return false;            // chua du mau -> ra ngay, khong cho
    out.raw = (int)((s_sum + BATT_ADC_SAMPLES / 2) / BATT_ADC_SAMPLES);
    out.rawMin = s_min;
    out.rawMax = s_max;
    out.pinMv = (int32_t)esp_adc_cal_raw_to_voltage((uint32_t)out.raw, &s_cal);
    out.battMv = s_vcal.valid() ? s_vcal.toMv(out.raw) : battPinMvToBattMv(out.pinMv, VBAT_GAIN);
    // Do lech chuan raw (LSB): var = E[x^2] - E[x]^2, tren DUNG BATT_ADC_SAMPLES mau vua gom.
    double mean = (double)s_sum / (double)BATT_ADC_SAMPLES;
    double var = (double)s_sumSq / (double)BATT_ADC_SAMPLES - mean * mean;
    out.rawSd = (var > 0.0) ? (float)sqrt(var) : 0.0f;
    out.tMs = nowMs;
    s_sum = 0; s_sumSq = 0; s_n = 0;
    // Chu ky tinh tu luc BAT DAU cua so -> dung 1 gia tri moi BATT_READ_PERIOD_MS.
    s_nextWindowMs = s_windowStartMs + BATT_READ_PERIOD_MS;
    if ((int32_t)(nowMs - s_nextWindowMs) >= 0) s_nextWindowMs = nowMs;   // bi goi tre -> doc ngay lan sau
    return true;
}

void powerVbatPrintCal() {
    BattCalMode cm = powerVbatCalMode();
    const char* src = s_vcalNvs ? "NVS" : "board_new.h";
    switch (cm) {
        case BattCalMode::NOMINAL:
            linkLog("vbat che do %s: dung he so cau chia x%.3f - do dong ho tai cuc pin roi go "
                    "`vbat cal <mV>` (luu NVS)", battCalModeName(cm), (double)VBAT_GAIN);
            break;
        case BattCalMode::ONE_POINT:
            linkLog("vbat che do %s (%s): mV pin = raw x %d / %d (cau chia danh dinh x%.3f)",
                    battCalModeName(cm), src, s_vcal.mv1, s_vcal.raw1, (double)VBAT_GAIN);
            linkLog("vbat: CHO diem 2 - go `vbat cal <mV>` o pin ~4,1 V hoac ~3,5 V");
            break;
        case BattCalMode::TWO_POINT:
            linkLog("vbat che do %s (%s): noi suy raw %d=%d mV, raw %d=%d mV", battCalModeName(cm), src,
                    s_vcal.raw1, s_vcal.mv1, s_vcal.raw2, s_vcal.mv2);
            break;
    }
}

#else

bool powerVbatInit() { return false; }
bool powerVbatPoll(uint32_t, VbatSample&) { return false; }
BattCalMode powerVbatCalMode() { return BattCalMode::NOMINAL; }
static const BattCal s_vcalNone;
void powerVbatCalInit() {}
const BattCal& powerVbatCal() { return s_vcalNone; }
const BattCal& powerVbatCalBoard() { return s_vcalNone; }
bool powerVbatCalFromNvs() { return false; }
bool powerVbatCalSet(const BattCal&) { return false; }
void powerVbatCalReset() {}
const char* powerVbatAdcCalSrc() { return "?"; }
int powerVbatVrefMv() { return 0; }
void powerVbatPrintCal() { linkLog("vbat: bo khong co cau chia VBAT (HAS_VBAT_ADC = 0) - khong do ap pin"); }

#endif
