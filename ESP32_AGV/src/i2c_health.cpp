// i2c_health.cpp - xem i2c_health.h. Chi ghep logic thuan (i2c_health_core.h) voi UART.
#include <stdio.h>

#include "config.h"
#include "i2c_health.h"
#include "uart_link.h"

static constexpr int N_DEV = (int)I2cDev::COUNT;
static I2cDevStat s_dev[N_DEV];
static uint32_t s_nextEvtMs[N_DEV] = {0, 0, 0};
static const char* const DEV_NAME[N_DEV] = {"INA219", "MPU6050", "VL53L0X"};

const char* i2cDevName(I2cDev dev) {
    int k = (int)dev;
    return (k >= 0 && k < N_DEV) ? DEV_NAME[k] : "?";
}

void i2cHealthInit() {
    for (int k = 0; k < N_DEV; k++) {
        s_dev[k] = I2cDevStat{};
        s_nextEvtMs[k] = 0;
    }
}

// $EVT,<t_ms>,I2C_LOST,<dev> / $EVT,<t_ms>,I2C_BACK,<dev> - tu vung $EVT (PLAN 3.4, ban 5.22).
static void sendEvt(const char* code, const char* dev, uint32_t nowMs) {
    char body[40];
    snprintf(body, sizeof(body), "EVT,%lu,%s,%s", (unsigned long)nowMs, code, dev);
    linkSendBody(body);
}

void i2cHealthReport(I2cDev dev, bool ok, uint32_t nowMs) {
    int k = (int)dev;
    if (k < 0 || k >= N_DEV) return;
    I2cHealthOut o = i2cHealthStep(s_dev[k], ok, nowMs, I2C_LOST_N);
    if (o.lost) {
        sendEvt("I2C_LOST", DEV_NAME[k], nowMs);
        s_nextEvtMs[k] = nowMs + I2C_LOST_REPEAT_MS;
    } else if (o.back) {
        sendEvt("I2C_BACK", DEV_NAME[k], nowMs);
    }
}

void i2cHealthTick(uint32_t nowMs) {
    for (int k = 0; k < N_DEV; k++) {
        if (s_dev[k].present) continue;
        if (i2cHealthRepeat(s_nextEvtMs[k], nowMs, I2C_LOST_REPEAT_MS)) sendEvt("I2C_LOST", DEV_NAME[k], nowMs);
    }
}

bool i2cDevPresent(I2cDev dev) {
    int k = (int)dev;
    return (k >= 0 && k < N_DEV) ? s_dev[k].present : false;
}

const I2cDevStat& i2cDevStat(I2cDev dev) {
    int k = (int)dev;
    if (k < 0 || k >= N_DEV) k = 0;
    return s_dev[k];
}

void i2cHealthPrint() {
    for (int k = 0; k < N_DEV; k++) {
        const I2cDevStat& s = s_dev[k];
        linkLog("i2c %s: %s | doc %lu | loi %lu (lien tiep %u) | mat %u lan | ok cuoi t %lu ms", DEV_NAME[k],
                s.present ? (s.everOk ? "CO" : "chua doc duoc lan nao") : "MAT KET NOI", (unsigned long)s.nOk,
                (unsigned long)s.nErr, (unsigned)s.nConsecErr, (unsigned)s.nLost, (unsigned long)s.tLastOkMs);
    }
}
