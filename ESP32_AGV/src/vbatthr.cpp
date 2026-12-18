// vbatthr.cpp - xem vbatthr.h.
#include "vbatthr.h"

#include "batt_core.h"
#include "config.h"
#include "nvstore.h"
#include "uart_link.h"

static BattThr s_thr;          // ham tao mac dinh = so cua config.h
static bool s_over = false;

const BattThr& vbatThr() { return s_thr; }
int vbatThrLowMv() { return s_thr.warnMv; }
int vbatThrCritMv() { return s_thr.critMv; }
bool vbatThrOverridden() { return s_over; }

void vbatThrInit() {
    s_thr = BattThr();
    s_over = false;
    int low = 0, crit = 0;
    if (nvsLoadVbatThr(low, crit)) {
        s_thr = BattThr(low, crit);
        s_over = true;
        linkLog("vbat thr: nap tu NVS canh bao %d / nguy kich %d mV (mac dinh %d / %d)", low, crit,
                BATT_WARN_MV, BATT_CRIT_MV);
    }
}

bool vbatThrSet(int lowMv, int critMv) {
    if (!battThrOk(lowMv, critMv)) return false;
    s_thr = BattThr(lowMv, critMv);
    s_over = true;
    return true;
}

void vbatThrReset() {
    s_thr = BattThr();
    s_over = false;
}
