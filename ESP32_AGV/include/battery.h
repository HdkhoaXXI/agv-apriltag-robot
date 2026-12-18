// battery.h - theo doi ap pin 1S Li-ion + bao coi + gui muc pin len Pi (them 2026-11-18).
// battery.cpp la TRONG TAI COI duy nhat: uu tien BATT CRIT > PI_LOST (safety.cpp) > BATT WARN
// (nguoi dung chot 2026-11-21).
// Loi thuat toan o batt_core.h (test native: test/test_batt). File .cpp chi lo ghep ADC, coi, UART
// VA giu moc nhac lai 3 tieng WARN moi BUZZ_WARN_REPEAT_MS (them 2026-11-21, batt_core.h chi phat
// 3 tieng MOT LAN luc vua vao muc WARN; nhip lap theo muc HIEU LUC nen `bt low` cung lap).
// KHONG CHAN: battInit/battPoll khong co delay(), khong vong lap cho - goi battPoll() moi vong loop().
#pragma once
#include <stdint.h>
#include "batt_core.h"
#include "power.h"   // VbatSample (ket qua 1 cua so do ADC)

void battInit();
// Goi MOI vong loop() (tan so bat ky). Tu lay mau ADC theo chum, chay may trang thai coi, gui $PWR / $EVT.
void battPoll(uint32_t nowMs);

bool battAvailable();          // bo co cau chia VBAT + ADC doc duoc
int32_t battMilliVolt();       // mV tai cuc pin; -1 = chua co so do
BattLevel battLevel();
bool battBuzzing();            // coi dang keu (pin yeu HOAC PI_LOST - battery.cpp la trong tai coi)
const VbatSample* battLastSample();   // nullptr = chua co so do (de hwtest in chan doan)

// ---------- Ep muc bao pin de THU coi (CHI dung boi lenh go tay `bt` cua env new_t02_io) ----------
// Ep CHI tac dong may trang thai coi - KHONG sua mV do duoc, KHONG sinh $EVT gia (cac $EVT van la
// cua so do THAT). lvl = BattLevel::OK -> huy ep, coi tra ve theo so do that ngay.
// Tu het han sau BATT_FORCE_TTL_MS: battPoll() tu huy ep (nguoi goi theo doi battForceActive()).
void battForce(BattLevel lvl, uint32_t nowMs);
bool battForceActive();
BattLevel battForceLevel();           // muc dang ep (OK khi khong ep)

// ---------- In dung chung cho cac env thu (t02_io, t07_odom, t08_path) ----------
// Lenh go tay `vbat`: in cua so do gan nhat (raw / mV chan / mV pin / sd) + CHE DO hieu chuan
// (DANH DINH / 1 DIEM / 2 DIEM) + nguong. Chi IN, KHONG doi phep do.
void battPrintVbat();
// Lenh go tay `vbat [cal <mV> | show | clr]` (FINALFIX muc 2, 2026-11-28): nhap DIEM HIEU CHUAN tu dien ap
// do bang DONG HO tai cuc pin (firmware tu lay raw cua cua so do gan nhat), luu NVS - giu sau khi khoi
// dong lai. Hang rao: vbatcal_core.h (3000..4250 mV, 2 diem don dieu va cach nhau >= 200 mV).
// `vbat show` xem bang; `vbat clr` xoa ve VBAT_CAL_* cua board_*.h. Quy trinh an toan: docs/VBAT_CAL.md.
// `vbat thr <low_mV> <crit_mV>` (ban 1.3.0, hang muc C): doi NGUONG bao pin 1S + luu NVS (hang rao
// VBAT_THR_* : 3100 <= crit < low <= 3700, cach nhau >= 50 mV). `vbat thr` = in nguong dang dung,
// `vbat thr def` = ve nguong config.h + xoa NVS. Tre tro BATT_HYST_MV 100 mV KHONG sua duoc.
// KHONG dinh gi den bang VBAT_CAL 2 diem da luu NVS (`vbat cal` / `vbat clr` moi lam viec do).
void battCmdVbat(const char* arg, const char* arg2, const char* arg3);
// Lenh go tay `bt <none|low|crit>`: EP muc bao pin de nghe mau coi that (ke ca nhip lap WARN)
// + thu duong dung motor.
// Ep CHI tac dong may trang thai coi va safetyTick(); mV do duoc KHONG doi, KHONG co $EVT gia.
void battCmdBt(const char* arg, uint32_t nowMs);

// Coi theo khoang cach ToF (ban 1.5.0, tofbuzz_core.h). Nguon uu tien THAP NHAT cua trong tai coi.
// Moi vong loop: run = nav dang RUN, pausedTof = nav PAUSE vi "TOF", mm < 0 = khong co so / `tof off`.
void buzzTofInput(bool run, bool pausedTof, int mm);
void buzzTofCancel();                    // tat han phan coi ToF (ket thuc `tof buzz`)
void buzzTofStopped(uint32_t nowMs);     // xe vua dung VI ToF -> 3 tieng ngan (bo neu coi cao hon dang keu)
