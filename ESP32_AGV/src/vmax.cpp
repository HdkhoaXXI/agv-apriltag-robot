// vmax.cpp - xem vmax.h.
#include "vmax.h"

#include "config.h"
#include "nvstore.h"
#include "uart_link.h"
#include "vmax_core.h"

static int s_mmS = V_XE_MAX_MM_S;
static bool s_over = false;

float vXeMaxMmS() { return (float)s_mmS; }
bool vXeMaxOverridden() { return s_over; }

void vXeMaxInit() {
    s_mmS = V_XE_MAX_MM_S;
    s_over = false;
    int v = 0;
    if (nvsLoadVmax(v)) {
        s_mmS = v;
        s_over = true;
        linkLog("vmax: nap tu NVS %d mm/s (mac dinh %d) - go `vmax def` de ve mac dinh", s_mmS,
                V_XE_MAX_MM_S);
    }
}

bool vXeMaxSet(int mmS) {
    if (!vmaxOk(mmS)) return false;
    s_mmS = mmS;
    s_over = true;
    return true;
}

void vXeMaxReset() {
    s_mmS = V_XE_MAX_MM_S;
    s_over = false;
}

float vXeMaxClamp(float wantMmS, const char* what) {
    float out = wantMmS;
    if (!vmaxClampf(wantMmS, (float)s_mmS, out)) return out;
    if (what)
        linkLog("%s %.0f > toi da %d mm/s - kep ve %d, khong tang them", what, (double)wantMmS, s_mmS,
                s_mmS);
    return out;
}
