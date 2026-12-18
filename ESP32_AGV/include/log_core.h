// log_core.h - lo THUAN C++ (test `test_logfit`) de dong THAN KHUNG cua dong $LOG cho VUA ngan sach.
//
// Viec mo da gay ra file nay (loi 2-3 cua ban 1.1.0, bao ngay 2026-11-28 tren ban 1.0.0 f873200):
// `nf del 5 1` va dong bo dem cua `tof info` KHONG in ra gi ca. Nguyen nhan: linkLog() co mot bo dem
// `text[]` co dinh (96 roi 108 ky tu) KHONG dinh gi voi ngan sach that cua khung. Ngan sach that la
//      body = "LOG," + t_ms + "," + text   <=  PROTO_BODY_MAX (116)
// nen con PHU THUOC do dai `t_ms`: voi t_ms 6 chu so, text chi duoc 105 ky tu. Ban va FINALFIX nang
// text[96] -> text[108] da vuot qua nguong do: dong 106-107 ky tu khong con bi CAT ma bi
// proto::buildFrame() tra 0 => KHONG GUI GI, im lang tuyet doi, khong bo dem nao ghi lai.
//
// Vi vay ngan sach phai duoc tinh TAI CHO tu chinh do dai dau dong, va neu khong vua thi CAT (co dau
// '~' o ky tu cuoi + bo dem linkLogTrunc()) chu TUYET DOI KHONG bo ca dong.
#pragma once
#include <stdio.h>
#include "config.h"

// "LOG," + t_ms (uint32 toi da 10 chu so) + "," = 15 ky tu.
constexpr int LOG_PREFIX_MAX = 15;
static_assert(PROTO_BODY_MAX > LOG_PREFIX_MAX + 32, "ngan sach con lai cho text qua it");

// Dung dau dong "LOG,<t_ms>," vao `body`. Tra ve so ky tu da ghi, hoac -1 neu bo dem qua nho.
inline int logHeader(char* body, size_t cap, unsigned long tMs) {
    int hn = snprintf(body, cap, "LOG,%lu,", tMs);
    return (hn < 0 || (size_t)hn >= cap) ? -1 : hn;
}

// So ky tu text con lai cho mot bo dem `cap` byte (da tru dau dong va byte NUL).
inline int logBudget(size_t cap, int hn) {
    int b = (int)cap - 1 - hn;
    return b < 0 ? 0 : b;
}

// ',' '*' '$' va ky tu khong in duoc KHONG duoc nam trong truong cua khung (protocol.cpp tu choi).
inline void logSanitize(char* p) {
    for (; *p; p++) {
        if (*p == ',') *p = ';';
        else if (*p == '*' || *p == '$' || *p < 32 || *p > 126) *p = '_';
    }
}

// `want` = gia tri vsnprintf tra ve (do dai text NEU du cho). Bi cat -> danh dau '~' va tra ve true.
inline bool logMarkTrunc(char* body, int hn, int budget, int want) {
    if (want <= budget) return false;
    if (budget > 0) body[hn + budget - 1] = '~';
    return true;
}
