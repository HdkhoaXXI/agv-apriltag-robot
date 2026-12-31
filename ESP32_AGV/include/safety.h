// safety.h - co loi, watchdog lenh 500 ms, han lenh toc do 500 ms, can, ToF, pin, I2C, ket banh
// (PLAN_AGV_NEW.md 2.3). Hoi thiet bi qua xxxAvailable(), khong #if HAS_*.
#pragma once
#include <stdint.h>

#include "bump_dir_core.h"   // MoveDir / BumpSpot: goc can nao dang cham (khung xe moi 2026-12-20)

// Bitmask err_hex (PLAN 3.4)
enum : uint16_t {
    ERR_LIM_R = 1u << 0, ERR_LIM_L = 1u << 1, ERR_OBST = 1u << 2, ERR_TIMEOUT = 1u << 3,
    ERR_BATT_LOW = 1u << 4, ERR_BATT_CRIT = 1u << 5, ERR_IMU = 1u << 6, ERR_INA = 1u << 7,
    ERR_TOF = 1u << 8, ERR_STALL = 1u << 9, ERR_PLAN = 1u << 10, ERR_UART = 1u << 11,
    // Pin 3S (nhanh motor, INA219) - them 2026-11-24 ban 5.23 (PHA B). ERR_INA (bit7) van la
    // "MAT KET NOI INA219", KHAC HAN hai bit nay (= "doc duoc va pin dang yeu").
    ERR_BAT3S_LOW = 1u << 12, ERR_BAT3S_CRIT = 1u << 13,
};

void safetyInit();
void safetyOnValidFrame(uint32_t nowMs);      // moi khung hop le (lenh hoac PING) -> watchdog
void safetyOnSetpointCmd(uint32_t nowMs);     // VEL / WHL / PWM -> SETPOINT_TTL_MS. CHUA ai goi (lenh chua co - AUDIT T2b)
bool safetyLinkOk(uint32_t nowMs);
// Che do MAP (BENCH / NONE: luon true). false -> *why (neu co) = ly do de in ra. Logic: map_bounds.h.
// Tam xe (x, y) [mm] trong vung trong: cach 4 tuong va moi vat can (MAP_OBST_MM) >= MAP_MARGIN_MM.
// Goi moi tick khi da co odometry (buoc 7 tro di); false = dung motor.
bool safetyMapBoundsOk(float x_mm, float y_mm, const char** why = nullptr);
// Truoc khi quay tai cho: tam xe cach tuong / vat can >= MAP_TURN_CLEAR_MM (can odometry).
bool safetyMapTurnOk(float x_mm, float y_mm, const char** why = nullptr);
// $TURN,...,TAY (nguoi bam nut): >= MAP_TURN_TAY_MM.
bool safetyMapTurnTayOk(float x_mm, float y_mm, const char** why = nullptr);
// Chua co odometry (buoc 5b, 6): gioi han quang duong 1 lenh di thang (mm, am = lui).
bool safetyMapMoveOk(float fwd_mm, const char** why = nullptr);
// Goi MOI VONG loop() cua env thu (khong chi tick 20 ms) de can va cham dung motor nhanh nhat.
// true = phai dung motor ngay; ly do doc bang safetyStopWhy(). Phat $EVT,LIMIT,<L|R> khi can chuyen
// nha -> nhan, keu coi SAFETY_BUMP_BEEP_MS, bat co ERR_LIM_* / ERR_BATT_* (len $STA err_hex).
bool safetyTick(uint32_t nowMs);
// Ly do dung cua lan safetyTick() gan nhat: "BUMP" (can) / "BATT" (pin 1S kiet) /
// "BAT3S" (pin 3S kiet - them 2026-11-24, ban 5.23) / "TOF" / "" (khong phai dung).
// Dung truc tiep lam ly do navPause() o t08.
const char* safetyStopWhy();
// Hoi THUAN (khong phat $EVT, khong keu coi): dang co nguyen nhan phai dung hay khong.
// Dung truoc khi cho chay motor (lenh `go`).
bool safetyStopNow();
// Nguyen nhan chan MOI chuyen dong (khong cho bat dau TURN / `go`): "BUMP" / "BATT" (pin 1S hoac 3S nguy
// kich) / nullptr. KHONG gom chot ToF: tu 1.5.2 chot chi chan lenh tien. Hoi THUAN nhu safetyStopNow().
const char* safetyHardStopWhy();
uint16_t safetyErrors();

// ---------- Goc can dang cham (khung xe moi 4 cong tac, them 2026-12-20, nguoi dung chot) ----------
// Hai chan doc mac SONG SONG tung ben (GPIO35 = truoc trai // sau trai, GPIO21 = truoc phai // sau
// phai) nen chan chi noi BEN; TRUOC / SAU suy tu huong chuyen dong trong BUMP_DIR_WIN_MS truoc luc
// chot muc (bump_dir_core.h, test_bumpdir). Khung bao: $EVT,LIMIT,<L|R>,<F|B|CCW|CW|0>.
const char* safetyBumpSpotL();     // "TT" / "ST" / "?" khi ben trai dang nhan, nullptr khi khong nhan
const char* safetyBumpSpotR();     // "TP" / "SP" / "?"
// LUAT NHA: huong DUY NHAT duoc phep khi can con nhan (truoc -> lui, sau -> tien); NONE / nullptr =
// khong co duong thoat (khong ro goc, hoac cham ca hai dau xe) -> dung nhu cu.
MoveDir safetyBumpEscapeDir();
const char* safetyBumpEscape();    // "F" / "B" / nullptr (de in ra trong `st`)

// Lenh JOG (ban 1.8.6-giu): ly do KHONG duoc bat dau di theo `d` - "BATT" / "BUMP" / "TOF" - hoac nullptr. Dang cham can ma biet chac
// goc nao thi chi cho di thang NGUOC LAI, `esc` = true (nguoi goi kep toc do va quang). Quay: cam khi can con bi ep.
// Can truoc va can sau CUNG BEN chung mot chan: can dang bi ep thi KHONG phat hien duoc can kia cung ben.
const char* safetyJogWhy(MoveDir d, bool& esc);
// Lan giu thoat can lai cham can: goc suy ra tu day khong con chac (cong tac nhay luc dang lui bi doc thanh can sau) -> quen goc,
// cam moi huong toi khi can duoc nha.
void safetyBumpForget();

// ---------- Phat hien MAT Pi (pilost_core.h; them 2026-11-21, nguoi dung duyet) ----------
// GIAM SAT THU DONG: agv-link luon $PING dinh ky (200 ms CHAY_XE / 10 s NGHI) -> ESP khong gui gi
// them, chi so moc khung hop le cuoi. Im lang >= PI_LOST_MS (60 s) -> PI_LOST: $EVT,PI_LOST + coi
// nhip BUZZ_PILOST_ON/OFF_MS (uu tien: BATT CRIT > PI_LOST > BATT WARN, trong tai o battery.cpp).
// Co khung lai -> tu thoi coi + $EVT,PI_BACK,<so giay mat>. KHONG dung motor (viec do la cua
// watchdog lenh CMD_WATCHDOG_MS 500 ms -> navPause("LINK")). Chay trong safetyTick().
bool safetyPiLost();                          // CO HIEU LUC cho coi: that HOAC dang ep `pl test`
bool safetyPiLostReal();                      // chi so do that (khong tinh ep)
uint32_t safetyPiSilentMs(uint32_t nowMs);     // so ms khong nhan duoc khung hop le nao
// Lenh go tay `pl [test|none]` cua env t07 / t08: xem trang thai / ep PI_LOST PI_LOST_TEST_MS de nghe coi.
void safetyCmdPl(const char* arg, uint32_t nowMs);
bool safetyClear();                           // lenh CLR; false neu nguyen nhan con
