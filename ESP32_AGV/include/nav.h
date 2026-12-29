// nav.h - dieu huong buoc 8: may trang thai IDLE / READY / RUN / PAUSE / DONE / FAULT, lenh POSE (cong pose_fix_core.h)
// va GOTO (planGoto + follower), ban tin $ODO / $STA / $EVT (PLAN_AGV_NEW.md 2.3, 3.3, 3.4 - ban 5.13).
// Chi goi tu task loop. Env khong goi navInit() (t00 - t07) khong bi anh huong.
#pragma once
#include <stdint.h>

enum class NavMode : uint8_t { IDLE, READY, RUN, PAUSE, DONE, FAULT };
// loc: 0 = chua dinh vi (sau $BOOT, chua co pose) -> GOTO bi tu choi; 1 = pose do nguoi dat (lenh go tay `pose`),
// chay bang odometry; 2 = da ap dung it nhat 1 POSE cua Pi.
enum : uint8_t { NAV_LOC_NONE = 0, NAV_LOC_ODO = 1, NAV_LOC_FIX = 2 };

void navInit();                              // dang ky xu ly lenh voi commands.cpp
// Goi moi tick 20 ms SAU odomTick(): an toan (link, bien ban do, ket banh, han gio), follower -> speed_ctrl, telemetry.
void navTick(uint32_t nowMs, float dt);

NavMode navMode();
const char* navModeName();
uint8_t navLoc();
const char* navPauseWhy();

// Lenh go tay cua env thu (t08). Tra ve nullptr neu duoc, nguoc lai = ly do tu choi.
const char* navPlanGoto(long x_mm, long y_mm);   // lap duong -> READY (chua chay; `go` de chay)
const char* navGo();                             // READY / PAUSE -> RUN
uint32_t navCmdSeq();                            // tang moi lan co GOTO / GO / TURN / STOP (ke ca bi tu choi)
void navPause(const char* why, int tofMm = -1);  // RUN -> PAUSE (dung motor, giu pathIdx); tofMm: so do luc dung vi TOF (1.8.2)
void navStop();                                  // moi trang thai -> IDLE (dung motor, giu finalPath)
void navSendCap();                               // $EVT,t,CAP,TURN_TAY,<mm>: bao Pi firmware nay hieu $TURN,...,TAY (1.8.4-xoay); them CAP,TURN_MAX,<mrad> (1.8.5-quay)
int navTayW();                                   // toc do quay dat cho $TURN,...,TAY [do/s] (ban 1.8.5-quay, chi RAM)
int navTayWThat10();                             // toc do quay that sau khi kep theo vmax [0,1 do/s]
bool navSetTayW(int dps);                        // false = ngoai TURN_TAY_W_MIN_DPS..TURN_TAY_W_MAX_DPS, khong doi
void navSendTayW();                              // $EVT,t,TAY_W,<dat>,<that x10>,<tran>; goi lai khi wtay / vmax / wb doi
bool navLastWasTurn();                           // lan RUN gan nhat la lenh TURN (ban 1.5.0)
bool navLastWasExit();                           // lan RUN gan nhat la lenh EXIT (ban 1.8.3-bien): GO bi tu choi
const char* navSetPoseManual(float x_mm, float y_mm, float th_rad);   // khong cho khi RUN; loc -> 1
void navSetFixEnabled(bool on);                  // off: POSE cua Pi duoc ACK,POSE,OFF nhung khong ap dung
bool navFixEnabled();
void navPlanBench();                             // do thoi gian lap duong xau nhat ($LOG); tu choi khi RUN
void navPrintPath();                             // $PATH,<t_ms>,idx,i,j moi node
// $CSV,META/NAV/END cua nav.cpp: MAC DINH BAT (t08 nhu cu). Env new_t09_power tat (them 2026-11-24)
// de dong $CSV,NAV khong chen vao file $CSV,PWR cua no (agv_rec.py tach file theo loai).
bool navCsvEnabled();
void navSetCsvEnabled(bool on);
#include "config.h"
#if SCAN_FW
// Chi firmware quet tag (scan.cpp, -DSCAN_FW=1): new_release KHONG co hai ham nay.
const char* navTurnRel(long mrad);               // TURN tuong doi khong qua khung (cung luat cmdTurn); nullptr = nhan, nguoc lai ma NAK
void navSetNofixSuppress(bool on);               // luc quet: khong vao trang thai cho POSE tai diem ky vong (Pi bi bo qua)
#endif
