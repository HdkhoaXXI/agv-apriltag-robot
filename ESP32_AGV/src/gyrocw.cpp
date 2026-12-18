// gyrocw.cpp - xem gyrocw.h.
#include "gyrocw.h"

#include "config.h"
#include "gyrocw_core.h"
#include "nvstore.h"
#include "uart_link.h"

static float s_k = GYRO_CW_CORR_DEF;
static bool s_over = false;

float gyroCwK() { return s_k; }
bool gyroCwOverridden() { return s_over; }

void gyroCwInit() {
    s_k = GYRO_CW_CORR_DEF;
    s_over = false;
    float v = 0;
    if (nvsLoadGyroCw(v)) {
        s_k = v;
        s_over = true;
        linkLog("gkcw: nap tu NVS %.4f (mac dinh %.4f) - go `gkcw def` de ve trung tinh", (double)s_k,
                (double)GYRO_CW_CORR_DEF);
    }
}

bool gyroCwSet(float k) {
    if (!gyroCwOk(k)) return false;
    s_k = k;
    s_over = true;
    return true;
}

void gyroCwReset() {
    s_k = GYRO_CW_CORR_DEF;
    s_over = false;
}
