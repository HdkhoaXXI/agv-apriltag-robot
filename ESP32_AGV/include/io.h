// io.h - chan an toan, can va cham, coi, cat nguon Pi (PLAN_AGV_NEW.md 1.2, 1.3).
#pragma once
#include <stdint.h>

// DONG DAU TIEN cua setup(): moi chan trong BOARD_SAFE_LOW_PINS[] -> ghi LOW roi OUTPUT.
void ioSafePinsInit();

bool bumperAvailable();
bool buzzerAvailable();
bool piCutAvailable();

void ioInit();
void ioPoll();                 // chong doi can (goi ~5 ms)
bool bumperPressedR();
bool bumperPressedL();
// Muc THO ngay tai chan (chua chong doi) - de doi chieu VOM trong hwtest t02_io. -1 = bo khong co can.
int bumperRawL();
int bumperRawR();
void buzzerBeep(uint32_t ms);  // khong chan; ms = 0 -> tat ngay, kep tran BUZZER_MAX_MS
// Dat muc chan coi TRUC TIEP (coi CHU DONG: HIGH = keu, khong can PWM). Dung cho may trang thai
// mau keu cua battery.cpp: goi moi khi muc doi. Huy thoi han cua buzzerBeep() dang cho.
void buzzerSet(bool on);
bool buzzerBeeping();          // dang trong thoi han cua mot buzzerBeep()
// Muc tai ESP-GPIO23 (PI_PWR_CUT). CHI DOC: chan luon o INPUT, khong bao gio duoc lai (quy tac du an, PLAN 5.16).
int piCutLevel();
