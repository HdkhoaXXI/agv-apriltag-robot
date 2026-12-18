// io.cpp - chan an toan, can, coi, cat nguon Pi. Chi file nay duoc #if HAS_BUMPER / HAS_BUZZER / HAS_PI_PWR_CUT.
#include <Arduino.h>
#include "board.h"
#include "config.h"
#include "io.h"

void ioSafePinsInit() {
    // Ghi LOW TRUOC khi bat OUTPUT de chan khong nho len HIGH luc chuyen che do (PLAN 1.3 #5).
    for (int pin : BOARD_SAFE_LOW_PINS) {
        digitalWrite(pin, LOW);
        pinMode(pin, OUTPUT);
    }
}

bool bumperAvailable() { return HAS_BUMPER != 0; }
bool buzzerAvailable() { return HAS_BUZZER != 0; }
bool piCutAvailable() { return HAS_PI_PWR_CUT != 0; }

#if HAS_BUMPER
// Chong doi theo thoi gian: muc tho phai giu nguyen >= BUMPER_DEBOUNCE_MS moi duoc ghi nhan (buoc 2).
struct Debounce {
    int pin;
    int stable;     // muc da chot
    int cand;       // muc dang cho
    uint32_t since; // thoi diem cand xuat hien
};
static Debounce s_bmp[2] = {{PIN_BUMPER_L, 1, 1, 0}, {PIN_BUMPER_R, 1, 1, 0}};

static void debounceStep(Debounce& d, uint32_t now) {
    int raw = digitalRead(d.pin);
    if (raw != d.cand) { d.cand = raw; d.since = now; return; }
    if (d.cand != d.stable && now - d.since >= BUMPER_DEBOUNCE_MS) d.stable = d.cand;
}
#endif

#if HAS_BUZZER
static uint32_t s_buzzUntil = 0;   // 0 = dang im
#endif

void ioInit() {
#if HAS_BUMPER
    pinMode(PIN_BUMPER_R, INPUT);   // R keo len ngoai
    pinMode(PIN_BUMPER_L, INPUT);   // GPIO35 chi doc, R keo len ngoai
    uint32_t now = millis();
    for (Debounce& d : s_bmp) {
        d.stable = d.cand = digitalRead(d.pin);   // chot ngay muc dang co, khong bao "doi muc" gia luc khoi dong
        d.since = now;
    }
#endif
#if HAS_BUZZER
    digitalWrite(PIN_BUZZER, LOW);  // ioSafePinsInit() da dat OUTPUT LOW; nhac lai cho ro
    s_buzzUntil = 0;
#endif
    // HAS_PI_PWR_CUT = 0: ESP-GPIO23 giu INPUT mac dinh sau reset (khong lai, khong pull), khong dong toi (2026-11-14).
}

void ioPoll() {
    uint32_t now = millis();
    (void)now;
#if HAS_BUMPER
    for (Debounce& d : s_bmp) debounceStep(d, now);
#endif
#if HAS_BUZZER
    if (s_buzzUntil && (int32_t)(now - s_buzzUntil) >= 0) {
        digitalWrite(PIN_BUZZER, LOW);
        s_buzzUntil = 0;
    }
#endif
}

bool bumperPressedR() {
#if HAS_BUMPER
    return s_bmp[1].stable == LIM_ACTIVE_LEVEL;
#else
    return false;
#endif
}

bool bumperPressedL() {
#if HAS_BUMPER
    return s_bmp[0].stable == LIM_ACTIVE_LEVEL;
#else
    return false;
#endif
}

int bumperRawL() {
#if HAS_BUMPER
    return digitalRead(PIN_BUMPER_L);
#else
    return -1;
#endif
}

int bumperRawR() {
#if HAS_BUMPER
    return digitalRead(PIN_BUMPER_R);
#else
    return -1;
#endif
}

void buzzerBeep(uint32_t ms) {
#if HAS_BUZZER
    if (ms == 0) { digitalWrite(PIN_BUZZER, LOW); s_buzzUntil = 0; return; }
    if (ms > BUZZER_MAX_MS) ms = BUZZER_MAX_MS;   // tran: khong de coi keu mai
    s_buzzUntil = millis() + ms;
    if (s_buzzUntil == 0) s_buzzUntil = 1;        // tranh 0 = "dang im" khi millis() tran
    digitalWrite(PIN_BUZZER, HIGH);               // qua SS8050, HIGH = keu
#else
    (void)ms;
#endif
}

bool buzzerBeeping() { return s_buzzUntil != 0; }

void buzzerSet(bool on) {
#if HAS_BUZZER
    s_buzzUntil = 0;                              // thoi han cua buzzerBeep() khong con y nghia
    digitalWrite(PIN_BUZZER, on ? HIGH : LOW);    // qua SS8050, HIGH = keu
#else
    (void)on;
#endif
}

int piCutLevel() {
#if HAS_PI_PWR_CUT
    // Chan luon o INPUT (ioInit khong doi che do), CHI DOC - khong bao gio lai (quy tac du an, PLAN 5.16).
    return digitalRead(PIN_PI_PWR_CUT);
#else
    // Tinh nang TAT (ca 2 xe hien nay): driver khong nhan chan nay.
    // Xe moi van co net PI_PWR_CUT tren PCB -> hwtest t02_io doc truc tiep chan de do bring-up.
    return -1;
#endif
}
