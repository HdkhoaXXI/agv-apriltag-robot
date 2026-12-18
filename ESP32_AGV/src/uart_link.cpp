// uart_link.cpp - UART0 <-> protocol (PLAN_AGV_NEW.md 3.1-3.2). File DUY NHAT dung Serial.
#include <Arduino.h>
#include <stdarg.h>
#include <stdio.h>
#include <string.h>
#include "board.h"
#include "config.h"
#include "log_core.h"
#include "protocol.h"
#include "uart_link.h"
#include "commands.h"
#include "safety.h"
#include "power.h"
#include "tof.h"
#include "io.h"
#include "esp_system.h"

static proto::LineReader s_reader;
static uint32_t s_frameErrors = 0;
static uint32_t s_logTrunc = 0;   // so dong $LOG bi CAT cho vua khung (co dau '~' o cuoi)
static uint32_t s_sendFail = 0;   // so khung buildFrame tu choi (PHAI luon 0 - xem linkSendBody)

void linkInit() {
    Serial.setRxBufferSize(UART_RX_BUF);   // phai goi truoc begin
    Serial.setTxBufferSize(UART_TX_BUF);   // ghi vao bo dem, ngat UART day ra -> khong chan vong dieu khien
    Serial.begin(UART_BAUD);
    // E2 (2026-11-14): chan RX0 noi luc len nguon -> bo dem co the co rac. Bo het truoc khi doc that,
    // de khung dau tien tu Pi khong bi dinh duoi rac (xem LineReader::feed).
    delay(UART_BOOT_FLUSH_MS);
    while (Serial.available() > 0) Serial.read();
}

void linkClearFrameErrors() {
    s_frameErrors = 0;
    s_logTrunc = 0;
    s_sendFail = 0;
    s_reader.clearOverflows();
}

uint32_t linkLogTrunc() { return s_logTrunc; }
uint32_t linkSendFail() { return s_sendFail; }

bool linkSendBody(const char* body) {
    char out[PROTO_MAX_LINE + 4];
    size_t n = proto::buildFrame(out, sizeof(out), body);
    if (n == 0) {
        // Than khung qua dai / co ky tu la -> KHONG GUI GI. Truoc ban 1.1.0 moi noi goi deu bo qua gia
        // tri tra ve nay, nen dong bien mat khong de lai dau vet nao (loi 2-3 ngay 2026-11-28).
        // Nay moi bo dem deu la [PROTO_BODY_MAX + 1] nen day phai luon = 0; `info` in ra de kiem.
        s_sendFail++;
        return false;
    }
    Serial.write((const uint8_t*)out, n);
    return true;
}

// Ban 1.1.0 (loi 2-3 ngay 2026-11-28): KHONG BAO GIO bo mot dong log.
//
// Truoc day co mot bo dem `text[]` co dinh (96 roi 108 ky tu) KHONG dinh gi voi ngan sach that cua
// khung. Ngan sach that con phu thuoc do dai `t_ms`: body = "LOG," + t_ms + "," + text <= PROTO_BODY_MAX
// (116) => voi t_ms 6 chu so, text chi duoc 105 ky tu. Ban vá FINALFIX nang text[96] -> text[108] da
// vuot nguong do: dong 106-107 ky tu khong con bi CAT ma bi buildFrame BO HAN, im lang tuyet doi
// (dong `tof` bo dem, loi chuoi `nf del`, loi tu choi `go` vi NOFIX, `mbt`/`vbat` nguong... deu mat).
//
// Nay ngan sach duoc tinh TAI CHO: dung "LOG,<t_ms>," truoc, phan con lai bao nhieu thi vsnprintf cat
// cho vua bao nhieu -> khung luon hop le. Bi cat thi THAY DUOC: ky tu cuoi la '~' va bo dem
// linkLogTrunc() tang (in trong `info`), thay vi mat chu am tham nhu truoc.
// Phep tinh ngan sach + cat + danh dau nam o log_core.h (thuan C++, test `test_logfit`); o day chi
// con vsnprintf (khong test duoc tren PC vi can va danh sach tham so).
void linkLog(const char* fmt, ...) {
    char body[PROTO_BODY_MAX + 1];
    int hn = logHeader(body, sizeof(body), (unsigned long)millis());
    if (hn < 0) return;                                 // khong the xay ra (dau dong <= 15 ky tu)
    const int budget = logBudget(sizeof(body), hn);
    va_list ap;
    va_start(ap, fmt);
    int want = vsnprintf(body + hn, (size_t)budget + 1, fmt, ap);
    va_end(ap);
    logSanitize(body + hn);
    if (logMarkTrunc(body, hn, budget, want)) s_logTrunc++;
    linkSendBody(body);
}

void linkSendBoot() {
    unsigned mask = (powerAvailable() ? 1u : 0u) | (tofAvailable() ? 2u : 0u) | (bumperAvailable() ? 4u : 0u)
                  | (buzzerAvailable() ? 8u : 0u) | (piCutAvailable() ? 16u : 0u);
    char body[PROTO_BODY_MAX + 1];
    snprintf(body, sizeof(body), "BOOT,%lu,%s,%s,%u,%d,%s", (unsigned long)millis(), FW_VERSION, BOARD_NAME,
             mask, (int)esp_reset_reason(), RUN_MODE_NAME);
    linkSendBody(body);
}

void linkAck(uint16_t seq, const char* cmd, const char* info) {
    char body[PROTO_BODY_MAX + 1];
    if (info) snprintf(body, sizeof(body), "ACK,%u,%s,%s", (unsigned)seq, cmd, info);
    else snprintf(body, sizeof(body), "ACK,%u,%s", (unsigned)seq, cmd);
    linkSendBody(body);
}

void linkNak(uint16_t seq, const char* cmd, const char* code) {
    char body[PROTO_BODY_MAX + 1];
    snprintf(body, sizeof(body), "NAK,%u,%s,%s", (unsigned)seq, cmd, code);
    linkSendBody(body);
}

uint32_t linkFrameErrors() { return s_frameErrors + s_reader.overflows(); }

static void handleLine(char* line, size_t len, LinkRawHandler rawHandler) {
    proto::Frame f;
    proto::Status st = proto::parseLine(line, len, f, PROTO_ALLOW_NO_CS != 0);
    uint16_t seq;
    switch (st) {
        case proto::Status::OK:
            safetyOnValidFrame(millis());
            cmdHandle(f);
            break;
        case proto::Status::NOT_FRAME:
            if (rawHandler && len > 0) rawHandler(line);
            break;
        case proto::Status::BAD_CS:
            s_frameErrors++;
            if (proto::findCmd(f.cmd) && proto::frameSeq(f, seq)) linkNak(seq, f.cmd, "CS");
            break;
        default:
            s_frameErrors++;
            break;
    }
}

void linkPoll(LinkRawHandler rawHandler) {
    while (Serial.available() > 0) {
        int c = Serial.read();
        if (c < 0) break;
        proto::LineReader::Event ev = s_reader.feed((char)c);
        if (ev == proto::LineReader::Event::LINE) {
            handleLine(s_reader.line(), s_reader.length(), rawHandler);
        }
    }
}
