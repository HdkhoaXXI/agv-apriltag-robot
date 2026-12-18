// telemetry.cpp - MOI (PLAN_AGV_NEW.md 3.4). Gui qua uart_link (khung $...*CS).
#include <stdio.h>
#include <string.h>

#include "battery.h"
#include "config.h"
#include "power.h"
#include "pwr_fmt.h"
#include "telemetry.h"
#include "uart_link.h"

struct Channel { const char* name; uint32_t periodMs; uint32_t lastMs; };
static Channel s_ch[] = {
    {"ODO", TLM_ODO_MS, 0}, {"ENC", TLM_ENC_MS, 0}, {"IMU", TLM_IMU_MS, 0},
    {"PWR", TLM_PWR_MS, 0}, {"SNS", TLM_SNS_MS, 0}, {"STA", TLM_STA_MS, 0},
};
enum { CH_ODO = 0, CH_ENC, CH_IMU, CH_PWR, CH_SNS, CH_STA };

void telemetryInit() {
    for (Channel& c : s_ch) c.lastMs = 0;
}

// $PWR,<t_ms>,<bat1s_mV>,<cur_mA>,<pow_mW>,<bat3s_mV> (PLAN 3.4, truong thu 5 them 2026-11-24 ban 5.22).
// 4 TRUONG DAU GIU NGUYEN NGHIA: bat1s_mV = ap pin 1S CUA PI (ADC VBAT, battery.cpp) nhu truoc day
// -> chuong trinh Pi cu doc khong sai. cur_mA / pow_mW / bat3s_mV = INA219 (nhanh motor, pin 3S).
// Mat INA219 -> 3 truong sau de RONG (khong phai 0): Pi KHONG duoc hieu la pin kiet.
// Dinh dang nam o pwr_fmt.h (thuan C++, test native test_pwr).
static void sendPwr(uint32_t nowMs) {
    char body[64];
    PwrFields f;
    int32_t mv = battAvailable() ? battMilliVolt() : -1;
    f.have1s = mv >= 0;
    f.mv1s = mv;
    int32_t busMv = 0, curMa = 0, powMw = 0;
    if (powerAvailable() && powerRead(busMv, curMa, powMw)) {
        f.haveIna = true;
        f.mv3s = busMv;
        f.curMa = curMa;
        f.powMw = powMw;
    }
    pwrFormatBody(body, sizeof(body), nowMs, f);
    linkSendBody(body);
}

// CHI kenh PWR - tach rieng de env hwtest (t07_odom / t08_path) dung duoc ma khong keo theo cac
// kenh khac (chung se sinh khung TRUNG voi $ODO / $STA do chinh cac env do in). Khong chan.
void telemetryPwrTick(uint32_t nowMs) {
    Channel& pwr = s_ch[CH_PWR];
    if (pwr.periodMs && (int32_t)(nowMs - pwr.lastMs) >= (int32_t)pwr.periodMs) {
        pwr.lastMs = nowMs;
        sendPwr(nowMs);
    }
}

void telemetryPoll(uint32_t nowMs) {
    // TODO (buoc 5-8): ghep cac ban tin ODO/ENC/IMU/SNS/STA theo PLAN 3.4, gui bang linkSendBody().
    telemetryPwrTick(nowMs);
}

bool telemetrySetPeriod(const char* channel, uint32_t periodMs) {
    for (Channel& c : s_ch) {
        if (strcmp(c.name, channel) == 0) { c.periodMs = periodMs; return true; }
    }
    return false;
}
