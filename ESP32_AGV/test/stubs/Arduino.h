// Arduino.h - STUB cho env native (unit test tren Pi). KHONG dung tren ESP32.
// Ten file viet hoa la NGOAI LE CO CHU Y: header cu (ESP32_AGV_old/include/*.h) include <Arduino.h>.
// Chi cung cap dung nhung gi header cu / motor_core.h can, theo dung core Arduino-ESP32 2.0.17.
#pragma once
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>

// core 2.0.17, cores/esp32/Arduino.h:201: "using std::abs;" (khong dung macro abs)
using std::abs;

typedef uint8_t byte;
#define LOW 0x0
#define HIGH 0x1
#define INPUT 0x01
#define OUTPUT 0x03

inline void pinMode(uint8_t, uint8_t) {}
inline void digitalWrite(uint8_t, uint8_t) {}

// NGUYEN VAN core 2.0.17, cores/esp32/WMath.cpp:75-84 (chi bo log_e).
inline long map(long x, long in_min, long in_max, long out_min, long out_max) {
    const long run = in_max - in_min;
    if(run == 0){
        return -1; // AVR returns -1, SAM returns 0
    }
    const long rise = out_max - out_min;
    const long delta = x - in_min;
    return (delta * rise) / run + out_min;
}

struct StubSerial {
    template <typename T> void print(T) {}
    template <typename T> void println(T) {}
};
inline StubSerial Serial;
