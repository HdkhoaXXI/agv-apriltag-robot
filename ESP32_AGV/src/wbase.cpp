// wbase.cpp - xem wbase.h.
#include "wbase.h"

#include "board.h"
#include "config.h"
#include "nvstore.h"
#include "uart_link.h"

static float s_mm = WHEEL_BASE_MM;
static bool s_over = false;

float wheelBaseMm() { return s_mm; }
float wheelBaseBoardMm() { return WHEEL_BASE_MM; }
bool wheelBaseOverridden() { return s_over; }

void wheelBaseInit() {
    s_mm = WHEEL_BASE_MM;
    s_over = false;
    float v = 0;
    if (nvsLoadWheelBase(v)) {
        s_mm = v;
        s_over = true;
        linkLog("wb: nap tu NVS %.1f mm (board %.1f mm) - go `wb def` de ve so cua board", (double)s_mm,
                (double)WHEEL_BASE_MM);
    }
}

bool wheelBaseSet(float mm) {
    if (!(mm >= WBASE_MIN_MM && mm <= WBASE_MAX_MM)) return false;
    s_mm = mm;
    s_over = true;
    return true;
}

void wheelBaseReset() {
    s_mm = WHEEL_BASE_MM;
    s_over = false;
}
