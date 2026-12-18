// tofbu.cpp - xem tofbu.h.
#include "tofbu.h"

#include "board.h"
#include "config.h"
#include "nvstore.h"
#include "uart_link.h"

static int s_mm = TOF_OFFSET_MM;
static bool s_over = false;

int tofOffsetMm() { return s_mm; }
int tofOffsetBoardMm() { return TOF_OFFSET_MM; }
bool tofOffsetOverridden() { return s_over; }

void tofOffsetInit() {
    s_mm = TOF_OFFSET_MM;
    s_over = false;
    int v = 0;
    if (nvsLoadTofBu(v)) {
        s_mm = v;
        s_over = true;
        linkLog("tof bu: nap tu NVS %d mm (board %d mm) - go `tof bu def` de ve so cua board", s_mm,
                TOF_OFFSET_MM);
    }
}

bool tofOffsetSet(int mm) {
    if (mm < TOF_BU_MIN_MM || mm > TOF_BU_MAX_MM) return false;
    s_mm = mm;
    s_over = true;
    return true;
}

void tofOffsetReset() {
    s_mm = TOF_OFFSET_MM;
    s_over = false;
}
