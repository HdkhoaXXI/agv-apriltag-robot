// pause_evt_core.h - than khung $EVT,<t_ms>,PAUSE,<ly_do>,<pathIdx>[,<tof_mm>] (ban 1.8.2). Loi THUAN, test_pauseevt.
// Truong CUOI <tof_mm> = khoang cach ToF da loc luc dung, CHI co khi ly do la "TOF" va co so do (>= 0).
// Ly do khac: khung y het ban 1.8.1.
#pragma once
#include <stdio.h>
#include <string.h>

inline int pauseEvtBody(char* buf, size_t n, unsigned long tMs, const char* why, int pathIdx, int tofMm) {
    if (tofMm >= 0 && strcmp(why, "TOF") == 0)
        return snprintf(buf, n, "EVT,%lu,PAUSE,%s,%d,%d", tMs, why, pathIdx, tofMm);
    return snprintf(buf, n, "EVT,%lu,PAUSE,%s,%d", tMs, why, pathIdx);
}
