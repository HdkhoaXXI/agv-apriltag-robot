// encoder.h - PCNT 2 banh, quadrature 4x, glitch filter, cong don 32 bit bang hieu co dau (PLAN_AGV_NEW.md 2.3).
#pragma once
#include <stdint.h>

// Chan doan tran bo dem: wraps = so lan cong don da bu +-30 000 (dung); isrLim = so ngat gioi han ISR nhan dung bit;
// isrOther = ngat den nhung status khong co bit gioi han (nguyen nhan mat buoc o cach cong don cu).
// Binh thuong wraps == isrLim va isrOther == 0.
struct EncDiag {
    uint32_t wrapsL, wrapsR;
    uint32_t isrLimL, isrLimR;
    uint32_t isrOtherL, isrOtherR;
    bool pollTimer;   // timer doc 5 ms dang chay
};

void encInit();
// Chup nhat quan so dem 2 banh (da ap ENC_x_INVERT). Duong = banh tien. Goi duoc tu moi task (khong goi tu ISR).
void encRead(int32_t& cntL, int32_t& cntR);
void encZero();
void encDiag(EncDiag& d);
