// pwr_fmt.h - dinh dang than khung $PWR (PLAN_AGV_NEW.md 3.4, ban 5.22 ngay 2026-11-24).
// THUAN C++ (khong Arduino, khong I2C) de test native kiem duoc: test/test_pwr.
//
//   $PWR,<t_ms>,<bat1s_mV>,<cur_mA>,<pow_mW>,<bat3s_mV>*CS
//
// 4 TRUONG DAU GIU NGUYEN NGHIA so voi truoc ban 5.22 (chuong trinh Pi cu doc khong sai):
//   bat1s_mV = ap pin 1S CUA PI do bang VBAT_ADC (battery.cpp) - KHONG phai ap bus INA219.
//   cur_mA / pow_mW = so THAT cua INA219 (dong nhanh motor) - truoc ban 5.22 luon rong.
// Truong thu 5 (them 2026-11-24): bat3s_mV = ap bus INA219 = pin 3S cua motor.
//
// QUY TAC QUAN TRONG: khong co so do thi truong de RONG, KHONG ghi 0 - Pi khong duoc hieu
// "mat INA219" la "pin 3S kiet" (PHA A chi do, khong co nguong 3S nao).
#pragma once
#include <stdint.h>
#include <stdio.h>

struct PwrFields {
    bool have1s = false;    // co so do ADC pin 1S
    int32_t mv1s = 0;
    bool haveIna = false;   // INA219 doc duoc (khong mat ket noi) -> 3 truong sau co so
    int32_t curMa = 0;
    int32_t powMw = 0;
    int32_t mv3s = 0;
};

// Ghi than khung (khong co '$' va khong co '*CS') vao out. Tra ve so ky tu da ghi (nhu snprintf).
inline int pwrFormatBody(char* out, size_t n, uint32_t tMs, const PwrFields& f) {
    char a[16], b[16], c[16], d[16];
    if (f.have1s) snprintf(a, sizeof(a), "%ld", (long)f.mv1s); else a[0] = '\0';
    if (f.haveIna) {
        snprintf(b, sizeof(b), "%ld", (long)f.curMa);
        snprintf(c, sizeof(c), "%ld", (long)f.powMw);
        snprintf(d, sizeof(d), "%ld", (long)f.mv3s);
    } else {
        b[0] = c[0] = d[0] = '\0';
    }
    return snprintf(out, n, "PWR,%lu,%s,%s,%s,%s", (unsigned long)tMs, a, b, c, d);
}
