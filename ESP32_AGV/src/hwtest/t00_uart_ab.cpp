// t00_uart_ab.cpp - Bai thu UART THO Pi <-> ESP32 qua header H50/H60 (xe moi). Env new_t00_uart_ab.
//
// MUC DICH: tach loi DUONG DAY (GPIO14/15, R50/R51, cap) khoi loi GIAO THUC agv-link.
// Vi vay file nay la NGOAI LE DUY NHAT duoc dung Serial truc tiep (khong khung `$...*CS`,
// khong protocol.cpp, khong uart_link.cpp) - tools/check_rules.sh co mot ngoai le ten file nay.
// KHONG chay motor: ioSafePinsInit() giu IN1..IN4 + coi OUTPUT LOW ca bai thu.
//
//   ESP -> Pi : moi 1 s   "ESP>PI abcdefghijklmnopqrstuvwxyz n=<dem>"
//   Pi  -> ESP: moi dong  "ABCDEFGHIJKLMNOPQRSTUVWXYZ" -> tra "ESP NHAN A-Z OK k=<dem>" + nhay LED + coi 50 ms
//               dong khac -> "ESP NHAN SAI: <dong>"
#include <Arduino.h>
#include <string.h>
#include "board.h"
#include "config.h"
#include "io.h"
#include "esp_system.h"

static constexpr uint32_t SEND_MS = 1000;
static constexpr uint32_t BEEP_MS = 50;
static constexpr int PIN_LED = 2;             // LED xanh tren DevKit
static constexpr char AZ[] = "abcdefghijklmnopqrstuvwxyz";
static constexpr char AZ_UP[] = "ABCDEFGHIJKLMNOPQRSTUVWXYZ";
static constexpr size_t RX_LINE_MAX = 96;

static char s_line[RX_LINE_MAX];
static size_t s_len = 0;
static bool s_overflow = false;
static uint32_t s_nTx = 0;                    // so dong a-z da gui
static uint32_t s_nOk = 0;                    // so dong A-Z dung da nhan
static uint32_t s_nBad = 0;                   // so dong nhan sai
static uint32_t s_lastSend = 0;
static uint32_t s_signalOff = 0;              // thoi diem tat LED + coi (0 = dang tat)

static const char* resetName() {
    switch (esp_reset_reason()) {
        case ESP_RST_POWERON:  return "POWERON";
        case ESP_RST_EXT:      return "EXT(EN)";
        case ESP_RST_SW:       return "SW";
        case ESP_RST_PANIC:    return "PANIC";
        case ESP_RST_INT_WDT:  return "INT_WDT";
        case ESP_RST_TASK_WDT: return "TASK_WDT";
        case ESP_RST_WDT:      return "WDT";
        case ESP_RST_BROWNOUT: return "BROWNOUT";
        case ESP_RST_DEEPSLEEP:return "DEEPSLEEP";
        case ESP_RST_SDIO:     return "SDIO";
        default:               return "UNKNOWN";
    }
}

static void signalOn() {
    digitalWrite(PIN_LED, HIGH);
    if (buzzerAvailable()) digitalWrite(PIN_BUZZER, HIGH);   // HIGH = keu; tat sau BEEP_MS trong loop()
    s_signalOff = millis() + BEEP_MS;
}

static void signalPoll() {
    if (s_signalOff == 0 || (int32_t)(millis() - s_signalOff) < 0) return;
    digitalWrite(PIN_LED, LOW);
    if (buzzerAvailable()) digitalWrite(PIN_BUZZER, LOW);
    s_signalOff = 0;
}

static void onLine(char* line) {
    if (line[0] == '\0') return;
    if (strcmp(line, AZ_UP) == 0) {
        s_nOk++;
        Serial.printf("ESP NHAN A-Z OK k=%lu\r\n", (unsigned long)s_nOk);
        signalOn();
    } else {
        s_nBad++;
        Serial.printf("ESP NHAN SAI: %s\r\n", line);
    }
}

static void rxPoll() {
    while (Serial.available() > 0) {
        int c = Serial.read();
        if (c == '\n' || c == '\r') {
            if (s_overflow) {
                s_nBad++;
                Serial.println("ESP NHAN SAI: <dong qua dai>");
                s_overflow = false;
            } else if (s_len > 0) {
                s_line[s_len] = '\0';
                onLine(s_line);
            }
            s_len = 0;
            continue;
        }
        if (s_len + 1 >= RX_LINE_MAX) { s_overflow = true; s_len = 0; continue; }
        s_line[s_len++] = (char)c;
    }
}

void setup() {
    ioSafePinsInit();   // DONG DAU TIEN: IN1..IN4 motor + coi = OUTPUT LOW
    pinMode(PIN_PI_PWR_CUT, INPUT);   // GPIO23: khong lai, khong pull (HAS_PI_PWR_CUT = 0)
    pinMode(PIN_LED, OUTPUT);
    digitalWrite(PIN_LED, LOW);

    Serial.setRxBufferSize(UART_RX_BUF);
    Serial.begin(UART_BAUD);
    delay(UART_BOOT_FLUSH_MS);
    while (Serial.available() > 0) Serial.read();   // bo rac luc len nguon

    Serial.println();
    Serial.println("ESP UART TEST START");
    Serial.printf("ESP reset=%s baud=%lu\r\n", resetName(), (unsigned long)UART_BAUD);
    s_lastSend = millis() - SEND_MS;
}

void loop() {
    rxPoll();
    signalPoll();

    uint32_t now = millis();
    if (now - s_lastSend >= SEND_MS) {
        s_lastSend = now;
        s_nTx++;
        Serial.printf("ESP>PI %s n=%lu\r\n", AZ, (unsigned long)s_nTx);
    }
    delay(2);
}
