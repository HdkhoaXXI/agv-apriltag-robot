// esp_timer.h - STUB cho env native: encoder.cpp tao timer doc dinh ky; tren PC khong chay timer (test tu goi encRead).
#pragma once
#include <cstdint>
#ifndef ESP_OK
#define ESP_OK 0
#endif
typedef struct esp_timer* esp_timer_handle_t;
typedef struct {
    void (*callback)(void*);
    void* arg;
    int dispatch_method;
    const char* name;
    bool skip_unhandled_events;
} esp_timer_create_args_t;
inline int esp_timer_create(const esp_timer_create_args_t*, esp_timer_handle_t* out) { *out = nullptr; return -1; }
inline int esp_timer_start_periodic(esp_timer_handle_t, uint64_t) { return 0; }
