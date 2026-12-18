// t00_pins.cpp - Buoc 0: xac dinh chan encoder (chan nao thuoc banh nao) truoc buoc 3. Env old_t00_pins.
// Dung chung 2 bo: danh sach chan lay tu BOARD_ENC_PINS[] trong board_*.h.
// - Moi 100 ms: $LOG muc digitalRead cua tung chan + tong so lan doi muc.
// - Chan nao doi muc trong 100 ms vua qua: $LOG "chan X DANG DOI".
// - So lan doi muc dem bang ngat CHANGE (khong bo sot khi quay tay nhanh, khong phu thuoc toc do UART).
// - Khong dong toi motor (chan motor giu OUTPUT LOW boi ioSafePinsInit()).
// Lenh go tay (qua `agvlink term`, khong co '$'): reset | im | help
// $PING cua agv-link duoc ACK qua uart_link/commands.
#include <Arduino.h>
#include <string.h>
#include "board.h"
#include "io.h"
#include "uart_link.h"

static constexpr int N_PINS = sizeof(BOARD_ENC_PINS) / sizeof(BOARD_ENC_PINS[0]);
static constexpr uint32_t REPORT_MS = 100;
static constexpr uint32_t IDLE_MS = 2000;      // khong co canh nao trong 2 s -> coi la dung yen

static volatile uint32_t s_edges[N_PINS] = {};
static uint32_t s_lastEdges[N_PINS] = {};
static uint32_t s_lastReport = 0;
static uint32_t s_lastActivity = 0;
static uint32_t s_lastIdleNote = 0;
static bool s_periodic = true;

static void IRAM_ATTR onEdge(void* arg) {
    s_edges[(int)(intptr_t)arg]++;
}

static void readEdges(uint32_t out[N_PINS]) {
    noInterrupts();
    for (int k = 0; k < N_PINS; k++) out[k] = s_edges[k];
    interrupts();
}

static void doReset() {
    noInterrupts();
    for (int k = 0; k < N_PINS; k++) s_edges[k] = 0;
    interrupts();
    for (int k = 0; k < N_PINS; k++) s_lastEdges[k] = 0;
    linkLog("t00: da xoa bo dem");
}

static void help() {
    linkLog("t00 lenh: reset (xoa dem) | im (tat/bat dong 100 ms; dong DANG DOI van in) | help");
}

static void onRaw(char* line) {
    if (strcmp(line, "reset") == 0) doReset();
    else if (strcmp(line, "im") == 0) { s_periodic = !s_periodic; linkLog("t00: in 100 ms = %d", s_periodic); }
    else if (strcmp(line, "help") == 0) help();
    else linkLog("lenh la: %s", line);
}

void setup() {
    ioSafePinsInit();   // DONG DAU TIEN
    linkInit();
    linkSendBoot();
    for (int k = 0; k < N_PINS; k++) {
        pinMode(BOARD_ENC_PINS[k], INPUT);   // GPIO34-39 khong co pull-up trong; xe cu keo len ben ngoai
        attachInterruptArg(digitalPinToInterrupt(BOARD_ENC_PINS[k]), onEdge, (void*)(intptr_t)k, CHANGE);
    }
    linkLog("t00_pins: %d chan encoder. Dung yen thuong doc 1 (keo len). Quay tay tung banh.", N_PINS);
    help();
    s_lastReport = s_lastActivity = s_lastIdleNote = millis();
}

void loop() {
    linkPoll(onRaw);

    uint32_t now = millis();
    if (now - s_lastReport < REPORT_MS) return;
    s_lastReport = now;

    uint32_t e[N_PINS];
    readEdges(e);
    char buf[80];
    int n = 0;
    bool any = false;
    for (int k = 0; k < N_PINS; k++) {
        n += snprintf(buf + n, sizeof(buf) - n, "%s%d=%d", k ? " " : "", BOARD_ENC_PINS[k],
                      digitalRead(BOARD_ENC_PINS[k]));
        if (n >= (int)sizeof(buf)) break;
    }
    if (s_periodic) {
        char cnt[48];
        int m = 0;
        for (int k = 0; k < N_PINS && m < (int)sizeof(cnt); k++)
            m += snprintf(cnt + m, sizeof(cnt) - m, "%s%lu", k ? " " : "", (unsigned long)e[k]);
        linkLog("muc %s | doi %s", buf, cnt);
    }
    for (int k = 0; k < N_PINS; k++) {
        uint32_t d = e[k] - s_lastEdges[k];
        if (d > 0) {
            linkLog(">>> chan %d DANG DOI (+%lu / 100 ms - tong %lu)", BOARD_ENC_PINS[k], (unsigned long)d,
                    (unsigned long)e[k]);
            any = true;
        }
        s_lastEdges[k] = e[k];
    }
    if (any) {
        s_lastActivity = now;
        return;
    }
    // Dung yen > 2 s: bao chan nao dang o muc 0 (moi 2 s mot lan).
    if (now - s_lastActivity >= IDLE_MS && now - s_lastIdleNote >= IDLE_MS) {
        s_lastIdleNote = now;
        for (int k = 0; k < N_PINS; k++) {
            if (digitalRead(BOARD_ENC_PINS[k]) == LOW)
                linkLog("dung yen: chan %d = 0 (co the do vi tri dia encoder - xoay nhe banh roi xem lai)",
                        BOARD_ENC_PINS[k]);
        }
    }
}
