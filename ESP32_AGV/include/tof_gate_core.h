// tof_gate_core.h - DUONG DUNG XE ToF: khi nao chot (ban 1.5.2). Lo THUAN, test_tofgate.
// Thiet ke (safety.cpp): tia ToF nhin phia truoc nen CHI chan khi xe TIEN; lui va quay tai cho khong bi chan.
// "Tien" xet theo LENH DAT (setpoint RPM vong kin, hoac % ho vong), KHONG theo PWM dau ra cua PID: ban <= 1.5.0
// xet PWM, khi quay tai cho PID dao dong quanh 0 nen co tick CA HAI banh duong -> PAUSE TOF (04/12/2026).
#pragma once

inline bool tofCmdForward(float cmdL, float cmdR) { return cmdL > 0.0f && cmdR > 0.0f; }

// Chot CHI CHAN LENH TIEN (nguoi dung duyet 2026-12-04): chot con giu thi quay tai cho va lui van chay;
// lenh tien (ke ca doan tien cua GOTO / GO sau khi quay xong) bi dung ngay.
inline bool tofStopsMotion(bool block, bool forward) { return block && forward; }

// Mot tick cua chot vat can. mm < 0 = chua co so do (giu nguyen chot). Nha khi mm >= resumeMm (o moi che do).
inline bool tofBlockStep(bool block, bool enabled, int mm, bool forward, int stopMm, int resumeMm) {
    if (!enabled) return false;
    if (mm < 0) return block;
    if (block && mm >= resumeMm) block = false;
    if (forward && mm < stopMm) block = true;
    return block;
}
