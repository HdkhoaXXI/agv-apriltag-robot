// Firmware toi thieu cho `Agvflash --test`: chi kiem duong nap + UART0, KHONG lai motor / chan nao.
// Moi 1 s in "AGV_TEST alive <millis>" o 115200 tren UART0. Khong include code chinh (src/).
#include <Arduino.h>

void setup() {
    Serial.begin(115200);
}

void loop() {
    static uint32_t last = 0;
    const uint32_t now = millis();
    if (now - last >= 1000 || last == 0) {
        last = now;
        Serial.print("AGV_TEST alive ");
        Serial.println(now);
    }
}
