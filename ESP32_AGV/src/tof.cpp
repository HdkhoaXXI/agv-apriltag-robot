// tof.cpp - VL53L0X qua pololu/VL53L0X @ 1.3.1 (PLAN_AGV_NEW.md 1.2). Chi file nay duoc #if HAS_VL53.
// Hien thuc 2026-11-21 (truoc do la khung TODO). Xem tof.h.
#include <Arduino.h>
#include <stdlib.h>
#include <string.h>
#include "board.h"
#include "config.h"
#include "i2c_health.h"
#include "nvstore.h"
#include "tof.h"
#include "tofbu.h"
#include "vmax.h"
#include "tof_thr_core.h"
#include "uart_link.h"

bool tofAvailable() { return HAS_VL53 != 0; }

#if HAS_VL53
#include <Wire.h>
#include <VL53L0X.h>

static VL53L0X s_sensor;
static bool s_ok = false;            // init thanh cong VA con tra mau
static bool s_started = false;       // da startContinuous()
static bool s_on = true;             // duong dung xe: **MAC DINH BAT khi khoi dong** (nguoi dung chot
                                     // 2026-11-21). Chi lenh `tof off` tat; tofInit() KHONG dong toi bien
                                     // nay nen `tof off` van giu khi cam bien tut day roi tu init lai.
static int s_lastMm = -1;
static int s_filtMm = -1;
static int s_buf[TOF_MEDIAN_N];      // TOF_MEDIAN_N mau hop le lien tiep gan nhat
static int s_nBuf = 0, s_head = 0;
static uint32_t s_tLastOk = 0, s_tNextTry = 0, s_tLastRead = 0;
static uint32_t s_nRead = 0, s_nOutRange = 0, s_nTimeout = 0, s_nInit = 0, s_nInitFail = 0;

// Co san sang cua phep do lien tuc (nhu readRangeContinuousMillimeters() nhung KHONG cho).
static constexpr uint8_t RESULT_INTERRUPT_STATUS = 0x13;
static constexpr uint8_t RESULT_RANGE_STATUS = 0x14;
static constexpr uint8_t SYSTEM_INTERRUPT_CLEAR = 0x0B;

static void bufReset() {
    s_nBuf = 0;
    s_head = 0;
    s_filtMm = -1;
}

// Trung vi TOF_MEDIAN_N mau lien tiep: chen sap dan tren ban sao (TOF_MEDIAN_N nho, 3..5).
static void bufPush(int mm) {
    s_buf[s_head] = mm;
    s_head = (s_head + 1) % TOF_MEDIAN_N;
    if (s_nBuf < TOF_MEDIAN_N) s_nBuf++;
    if (s_nBuf < TOF_MEDIAN_N) { s_filtMm = -1; return; }   // chua du mau -> chua duoc dung de dung xe
    int t[TOF_MEDIAN_N];
    for (int k = 0; k < TOF_MEDIAN_N; k++) t[k] = s_buf[k];
    for (int i = 1; i < TOF_MEDIAN_N; i++) {
        int v = t[i], j = i - 1;
        while (j >= 0 && t[j] > v) { t[j + 1] = t[j]; j--; }
        t[j + 1] = v;
    }
    s_filtMm = t[TOF_MEDIAN_N / 2];
}

bool tofInit() {
    // Bus: Wire da duoc i2cInit() mo voi PIN_SDA / PIN_SCL cua board_*.h - KHONG goi Wire.begin() lai
    // o day (goi lai se doi chan / tan so cua ca MPU6050 va INA219).
    s_sensor.setBus(&Wire);
    s_sensor.setTimeout(I2C_TIMEOUT_MS);
    s_nInit++;
    s_started = false;
    bufReset();
    s_lastMm = -1;
    if (!s_sensor.init()) {   // doc va kiem tra thanh ghi noi bo; false = khong thay cam bien
        s_nInitFail++;
        s_ok = false;
        i2cHealthReport(I2cDev::TOF, false, millis());   // them 2026-11-24 (dem theo tung thiet bi)
        return false;
    }
    s_sensor.setMeasurementTimingBudget(TOF_BUDGET_US);
    s_sensor.startContinuous(TOF_PERIOD_MS);
    s_started = true;
    s_ok = true;
    s_tLastOk = millis();
    i2cHealthReport(I2cDev::TOF, true, s_tLastOk);
    return true;
}

bool tofPoll(uint32_t nowMs) {
    if (!s_started) {
        // Chua init duoc / mat cam bien -> thu lai THUA THOT (TOF_RETRY_MS), khong moi vong loop().
        if ((int32_t)(nowMs - s_tNextTry) < 0) return false;
        s_tNextTry = nowMs + TOF_RETRY_MS;
        tofInit();
        return false;
    }

    uint8_t st = s_sensor.readReg(RESULT_INTERRUPT_STATUS);
    i2cHealthReport(I2cDev::TOF, s_sensor.last_status == 0, nowMs);
    if (s_sensor.last_status != 0) {   // loi I2C -> coi nhu mat cam bien, se thu init lai
        s_nTimeout++;
        s_started = false;
        s_ok = false;
        s_tNextTry = nowMs + TOF_RETRY_MS;
        bufReset();
        return false;
    }
    if ((st & 0x07) == 0) {
        // Chua co du lieu moi: KHONG cho. Qua TOF_FAIL_MS khong co mau nao -> bao mat cam bien.
        if (s_ok && (uint32_t)(nowMs - s_tLastOk) > TOF_FAIL_MS) {
            s_ok = false;
            bufReset();
        }
        return false;
    }

    uint16_t raw = s_sensor.readReg16Bit(RESULT_RANGE_STATUS + 10);
    s_sensor.writeReg(SYSTEM_INTERRUPT_CLEAR, 0x01);
    i2cHealthReport(I2cDev::TOF, s_sensor.last_status == 0, nowMs);
    if (s_sensor.last_status != 0) {
        s_nTimeout++;
        s_started = false;
        s_ok = false;
        s_tNextTry = nowMs + TOF_RETRY_MS;
        bufReset();
        return false;
    }

    s_nRead++;
    s_tLastRead = nowMs;
    s_tLastOk = nowMs;
    s_ok = true;
    int mm = (int)raw + tofOffsetMm();   // ban 1.2.0: `tof bu <mm>` doi duoc luc chay
    // 8190 / 8191 = ngoai tam do: KHONG phai loi, coi la "xa, khong co vat can" de trung vi van chay.
    if (mm >= TOF_MAX_VALID_MM) {
        s_nOutRange++;
        mm = TOF_MAX_VALID_MM;
    }
    if (mm < 0) mm = 0;
    s_lastMm = mm;
    bufPush(mm);
    return true;
}

void tofPrintInfo() {
    linkLog("tof VL53L0X 0x%02X (SDA GPIO%d / SCL GPIO%d, bus dung chung): %s%s | duong dung xe %s",
            I2C_ADDR_VL53, PIN_SDA, PIN_SCL, s_started ? "dang do lien tuc" : "KHONG THAY CAM BIEN",
            s_ok ? "" : " (mat mau > TOF_FAIL_MS)", s_on ? "BAT" : "TAT (`tof on` de bat)");
    linkLog("tof: tho %d mm | trung vi %d mau = %d mm | bu %d mm", s_lastMm, TOF_MEDIAN_N, s_filtMm,
            tofOffsetMm());
    // Hang muc D: nguong DANG DUNG (doi theo van toc dat) + cong thuc de doi chieu tai cho.
    linkLog("tof nguong (v dat %.0f mm/s): dung %d / nha %d mm; coi khi RUN / PAUSE TOF va <= %d mm", (double)tofVCmd(),
            tofStopMm(), tofResumeMm(), TOF_BUZZ_FAR_MM);
    linkLog("tof nguong = %d + v x %d mau x %lu ms (tre %.2f s); nha = dung + %d mm",
            TOF_STOP_BASE_MM, TOF_MEDIAN_N, (unsigned long)TOF_PERIOD_MS, (double)tofLatS(), TOF_HYST_MM);
    // Ban 1.1.0: TACH 2 dong. Ghep 1 dong thi dai 121 ky tu -> vuot ngan sach khung va (truoc ban 1.1.0)
    // bi BO HAN, khong in gi ca - dung loi 3 bao ngay 2026-11-28.
    linkLog("tof: doc %lu mau (mau cuoi t %lu ms) | ngoai tam %lu | loi I2C %lu",
            (unsigned long)s_nRead, (unsigned long)s_tLastRead, (unsigned long)s_nOutRange,
            (unsigned long)s_nTimeout);
    linkLog("tof: init %lu lan (that bai %lu) | budget %lu us, chu ky %lu ms", (unsigned long)s_nInit,
            (unsigned long)s_nInitFail, (unsigned long)TOF_BUDGET_US, (unsigned long)TOF_PERIOD_MS);
}

bool tofOk() { return s_ok; }
int tofLastMm() { return s_lastMm; }
int tofFiltMm() { return s_filtMm; }
bool tofEnabled() { return s_on; }
void tofSetEnabled(bool on) { s_on = on; }

#else   // ---------------------------------------------------------------- bo khong co VL53L0X

bool tofInit() { return false; }
bool tofPoll(uint32_t) { return false; }
bool tofOk() { return false; }
int tofLastMm() { return -1; }
int tofFiltMm() { return -1; }
bool tofEnabled() { return false; }
void tofSetEnabled(bool) {}
void tofPrintInfo() { linkLog("tof: bo khong co VL53L0X (HAS_VL53 = 0)"); }

#endif

// ---------------------------------------------------------------- nguong theo van toc (hang muc D)
// NGOAI #if HAS_VL53: chi la phep tinh tren V_XE_MAX, khong dinh gi den cam bien. Bo khong co cam bien
// van in ra duoc nguong de doi chieu.
static TofVCmd s_vCmd;

void tofSetVCmd(float vCmdMmS) { s_vCmd.set(vCmdMmS); }
void tofClearVCmd() { s_vCmd.clear(); }

// Chua ai khai bao -> lay V_XE_MAX dang dung (nguong XA NHAT, nghieng ve an toan).
float tofVCmd() { return s_vCmd.get(vXeMaxMmS()); }

int tofStopMm() { return tofStopMmAt(tofVCmd()); }
int tofWarnMm() { return tofWarnMmAt(tofVCmd()); }
int tofResumeMm() { return tofResumeMmAt(tofVCmd()); }

// ---------------------------------------------------------------- lenh go tay (dung chung moi env thu)
// `tof bu [<mm>|def]` - ban 1.2.0, hang muc A. Doi duoc CA KHI bo khong co VL53L0X (chi la so hieu chuan).
static void tofCmdBu(const char* a2) {
    if (!a2) {
        linkLog("tof bu %d mm (%s; board %d mm; cho phep %d..%d) - `tof bu <mm>` doi, `tof bu def` ve board",
                tofOffsetMm(), tofOffsetOverridden() ? "go tay / NVS" : "board", tofOffsetBoardMm(),
                TOF_BU_MIN_MM, TOF_BU_MAX_MM);
        return;
    }
    if (strcmp(a2, "def") == 0) {
        tofOffsetReset();
        if (nvsClearTofBu()) linkLog("tof bu def: da XOA so trong NVS - ve board %d mm", tofOffsetBoardMm());
        else linkLog("tof bu def: ve board %d mm trong RAM, nhung KHONG xoa duoc NVS", tofOffsetBoardMm());
        return;
    }
    char* end = nullptr;
    long mm = strtol(a2, &end, 10);
    if (!*a2 || (end && *end) || !tofOffsetSet((int)mm)) {
        linkLog("tof bu: `%s` khong hop le hoac ngoai %d..%d mm - KHONG doi (hien %d)", a2, TOF_BU_MIN_MM,
                TOF_BU_MAX_MM, tofOffsetMm());
        return;
    }
    if (nvsSaveTofBu((int)mm)) linkLog("tof bu %d mm - DA LUU NVS (giu sau khi khoi dong lai)", (int)mm);
    else linkLog("tof bu %d mm - KHONG luu duoc NVS (chi RAM den khi reset)", (int)mm);
}

void tofCmd(const char* arg, const char* arg2) {
    if (arg && strcmp(arg, "bu") == 0) { tofCmdBu(arg2); return; }
    if (!tofAvailable()) { tofPrintInfo(); return; }
    if (arg && strcmp(arg, "on") == 0) {
        tofSetEnabled(true);
        linkLog("tof on: duong dung xe BAT (< %d mm -> dung + PAUSE TOF; RUN / PAUSE TOF va <= %d mm -> coi)", tofStopMm(),
                TOF_BUZZ_FAR_MM);
    } else if (arg && strcmp(arg, "off") == 0) {
        tofSetEnabled(false);
        linkLog("tof off: duong dung xe TAT - van doc va in duoc, xe KHONG tu dung vi vat can");
    } else if (arg && strcmp(arg, "info") != 0) {
        linkLog("tof: cu phap `tof on|off|info|bu [<mm>|def]` (dang %s)", tofEnabled() ? "on" : "off");
        return;
    }
    tofPrintInfo();
}
