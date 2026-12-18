// nofix.cpp - xem nofix.h. Khong delay(), khong vong lap cho: chi so sanh moc millis() do nav.cpp dua vao.
#include <Arduino.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "config.h"
#include "grid.h"
#include "nofix.h"
#include "nvstore.h"
#include "uart_link.h"

static ExpectCfg s_cfg;
static ExpectState s_st;

const ExpectCfg& nofixCfg() { return s_cfg; }
uint8_t nofixMiss() { return s_st.miss; }
bool nofixHas(int i, int j) { return expectHas(s_cfg, i, j); }
bool nofixWaiting() { return s_st.waiting; }
void nofixArrive() { expectArrive(s_st); }
void nofixOnFix() { expectOnFix(s_st); }
void nofixCancel() { expectCancel(s_st); }
bool nofixBlocked() { return expectBlocked(s_st, s_cfg); }

void nofixInit() {
    s_cfg = ExpectCfg{};
    s_st = ExpectState{};
    if (nvsLoadExpect(s_cfg))
        linkLog("nf: nap cau hinh tu NVS (T_cho %lu ms; N %u; %u diem)", (unsigned long)s_cfg.waitMs,
                (unsigned)s_cfg.n, (unsigned)s_cfg.nPts);
}

ExpectRes nofixStep(uint32_t nowMs, bool still) {
    ExpectRes r = expectStep(s_st, s_cfg, nowMs, still);
    if (r == ExpectRes::MISSED) {
        char body[48];
        snprintf(body, sizeof(body), "EVT,%lu,NOFIX,%u,%u", (unsigned long)nowMs, (unsigned)s_st.miss,
                 (unsigned)s_cfg.n);
        linkSendBody(body);
    }
    return r;
}

// ---------------------------------------------------------------- in
static void printPts() {
    char buf[96];
    int at = 0;
    buf[0] = 0;
    for (int k = 0; k < s_cfg.nPts && at < (int)sizeof(buf) - 24; k++) {
        long cx, cy;
        gridCenterMm(s_cfg.pt[k].i, s_cfg.pt[k].j, cx, cy);
        at += snprintf(buf + at, sizeof(buf) - at, "%s(%d;%d)=%ld;%ld", k ? " " : "", (int)s_cfg.pt[k].i,
                       (int)s_cfg.pt[k].j, cx, cy);
    }
    linkLog("nf diem (%u/%d), o=tam mm: %s", (unsigned)s_cfg.nPts, NOFIX_PTS_MAX, buf);
}

void nofixPrint() {
    linkLog("nf: T_cho %lu ms (%lu..%lu); N %u (%d..%d); bo dem V %u%s; NVS %s", (unsigned long)s_cfg.waitMs,
            (unsigned long)NOFIX_WAIT_MS_MIN, (unsigned long)NOFIX_WAIT_MS_MAX, (unsigned)s_cfg.n, NOFIX_N_MIN,
            NOFIX_N_MAX, (unsigned)s_st.miss, nofixBlocked() ? " - DANG CHAN (V >= N)" : "",
            nvsOk() ? "co" : "KHONG (chi RAM)");
    printPts();
    if (s_st.waiting)
        linkLog("nf: DANG CHO POSE tai diem ky vong (%s dem gio)", s_st.armed ? "da" : "chua du dung yen -");
}

// ---------------------------------------------------------------- lenh go tay
static void saved(const char* what) {
    if (nvsSaveExpect(s_cfg)) linkLog("nf: %s - DA LUU NVS (giu sau khi khoi dong lai)", what);
    else linkLog("nf: %s - KHONG luu duoc NVS (chi co tac dung trong RAM den khi reset)", what);
}

void nofixCmd(const char* a1, const char* a2, const char* a3) {
    if (!a1) { nofixPrint(); return; }

    if (strcmp(a1, "pts") == 0) { printPts(); return; }

    if (strcmp(a1, "t") == 0) {
        long ms = a2 ? strtol(a2, nullptr, 10) : -1;
        if (!a2 || !expectWaitOk(ms)) {
            linkLog("dung: nf t <%lu..%lu ms> (hien %lu)", (unsigned long)NOFIX_WAIT_MS_MIN,
                    (unsigned long)NOFIX_WAIT_MS_MAX, (unsigned long)s_cfg.waitMs);
            return;
        }
        s_cfg.waitMs = (uint32_t)ms;
        char w[48];
        snprintf(w, sizeof(w), "T_cho = %ld ms", ms);
        saved(w);
        return;
    }

    if (strcmp(a1, "n") == 0) {
        long n = a2 ? strtol(a2, nullptr, 10) : -1;
        if (!a2 || !expectNOk(n)) {
            linkLog("dung: nf n <%d..%d> (hien %u) - KHONG co gia tri nao tat han luat", NOFIX_N_MIN, NOFIX_N_MAX,
                    (unsigned)s_cfg.n);
            return;
        }
        s_cfg.n = (uint8_t)n;
        char w[48];
        snprintf(w, sizeof(w), "N = %ld", n);
        saved(w);
        return;
    }

    const bool add = strcmp(a1, "add") == 0;
    if (add || strcmp(a1, "del") == 0) {
        if (!a2 || !a3) { linkLog("dung: nf %s <i> <j>  (o luoi 0..%d; `nf pts` de xem)", a1, MAX_GRID - 1); return; }
        long i = strtol(a2, nullptr, 10), j = strtol(a3, nullptr, 10);
        if (!expectPtOk(i, j)) { linkLog("nf %s: o (%ld;%ld) ngoai luoi 0..%d", a1, i, j, MAX_GRID - 1); return; }
        if (add) {
            if (!expectAddPt(s_cfg, (int)i, (int)j)) {
                linkLog("nf add: khong them duoc (%ld;%ld) - da co trong danh sach hoac da du %d diem", i, j,
                        NOFIX_PTS_MAX);
                return;
            }
            if (!gridPlanOk((int)i, (int)j))
                linkLog("nf add: LUU Y o (%ld;%ld) khong lap duong duoc tren ban do hien tai - xe se khong toi", i, j);
        } else {
            if (!expectDelPt(s_cfg, (int)i, (int)j)) {
                // Ban 1.1.0: RUT GON (ban cu 107 ky tu -> bi BO HAN: `nf del 5 1` khong in gi - loi 2).
                linkLog("nf del: khong bot duoc (%ld;%ld) - khong co, hoac la DIEM CUOI (luat can >= 1)", i, j);
                return;
            }
        }
        char w[48];
        snprintf(w, sizeof(w), "%s diem (%ld;%ld)", add ? "them" : "bot", i, j);
        saved(w);
        printPts();
        return;
    }

    linkLog("nf: `nf` | `nf t <ms>` | `nf n <1..5>` | `nf add <i> <j>` | `nf del <i> <j>` | `nf pts`");
}
