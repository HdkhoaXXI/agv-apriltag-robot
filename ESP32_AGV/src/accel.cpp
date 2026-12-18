// accel.cpp - xem accel.h.
#include "accel.h"

#include "accel_core.h"
#include "config.h"
#include "nvstore.h"
#include "uart_link.h"

static int s_acc = (int)ACC_DEF_MM_S2;
static int s_dec = (int)DEC_DEF_MM_S2;
static bool s_accOver = false;
static bool s_decOver = false;

float accMmS2() { return (float)s_acc; }
float decMmS2() { return (float)s_dec; }
bool accOverridden() { return s_accOver; }
bool decOverridden() { return s_decOver; }

void accInit() {
    s_acc = (int)ACC_DEF_MM_S2;
    s_dec = (int)DEC_DEF_MM_S2;
    s_accOver = s_decOver = false;
    int v = 0;
    if (nvsLoadAcc(v)) {
        s_acc = v;
        s_accOver = true;
        linkLog("acc: nap tu NVS %d mm/s2 (mac dinh %ld) - go `acc def` de ve mac dinh", s_acc,
                ACC_DEF_MM_S2);
    }
    if (nvsLoadDec(v)) {
        s_dec = v;
        s_decOver = true;
        linkLog("dec: nap tu NVS %d mm/s2 (mac dinh %ld) - go `dec def` de ve mac dinh", s_dec,
                DEC_DEF_MM_S2);
    }
}

bool accSet(int mmS2) {
    if (!accOk(mmS2)) return false;
    s_acc = mmS2;
    s_accOver = true;
    return true;
}

bool decSet(int mmS2) {
    if (!decOk(mmS2)) return false;
    s_dec = mmS2;
    s_decOver = true;
    return true;
}

void accReset() {
    s_acc = (int)ACC_DEF_MM_S2;
    s_accOver = false;
}

void decReset() {
    s_dec = (int)DEC_DEF_MM_S2;
    s_decOver = false;
}
