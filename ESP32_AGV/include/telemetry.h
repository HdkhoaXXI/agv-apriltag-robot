// telemetry.h - ban tin dinh ky ODO/ENC/IMU/PWR/SNS/STA (PLAN_AGV_NEW.md 3.4).
// Thiet bi khong co -> truong rong.
#pragma once
#include <stdint.h>

void telemetryInit();
void telemetryPoll(uint32_t nowMs);          // MOI kenh (chi env firmware chinh: src/main.cpp)
// CHI kenh PWR (chu ky TLM_PWR_MS). Dung cho env hwtest t07_odom / t08_path (them 2026-11-21,
// nguoi dung duyet): cac env do tu in $ODO / $STA theo nhip rieng nen KHONG duoc goi telemetryPoll()
// - khi cac kenh ODO/ENC/IMU/SNS/STA cua telemetry.cpp duoc hien thuc thi se sinh khung TRUNG.
// Ly do them: Pi sap 21/11 22:33 ma khong co ban ghi dien ap (E-11) - tools/telemetry_log.py can $PWR.
void telemetryPwrTick(uint32_t nowMs);
// Lenh TLM: kenh = "ODO","ENC","IMU","PWR","SNS","STA"; periodMs = 0 -> tat. false neu kenh la.
bool telemetrySetPeriod(const char* channel, uint32_t periodMs);
