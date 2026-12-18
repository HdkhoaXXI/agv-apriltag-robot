// driver/mcpwm.h - STUB cho env native. Kieu va chu ky theo ESP-IDF 4.4 (core 2.0.17,
// tools/sdk/esp32/include/driver/include/driver/mcpwm.h). Moi loi goi duoc GHI LAI vao mcpwmLog()
// de so sanh chuoi lenh cua writeRawPWM cu va moi.
#pragma once
#include <cstdint>
#include <cstdio>
#include <string>
#include <vector>

typedef int esp_err_t;

typedef enum { MCPWM0A = 0, MCPWM0B, MCPWM1A, MCPWM1B, MCPWM2A, MCPWM2B } mcpwm_io_signals_t;
typedef enum { MCPWM_UNIT_0, MCPWM_UNIT_1, MCPWM_UNIT_MAX } mcpwm_unit_t;
typedef enum { MCPWM_TIMER_0, MCPWM_TIMER_1, MCPWM_TIMER_2, MCPWM_TIMER_MAX } mcpwm_timer_t;
typedef enum { MCPWM_GEN_A, MCPWM_GEN_B, MCPWM_GEN_MAX } mcpwm_generator_t;
#define MCPWM_OPR_A     MCPWM_GEN_A
#define MCPWM_OPR_B     MCPWM_GEN_B
typedef mcpwm_generator_t mcpwm_operator_t;
typedef enum { MCPWM_FREEZE_COUNTER, MCPWM_UP_COUNTER, MCPWM_DOWN_COUNTER, MCPWM_UP_DOWN_COUNTER } mcpwm_counter_type_t;
typedef enum { MCPWM_DUTY_MODE_0 = 0, MCPWM_DUTY_MODE_1, MCPWM_DUTY_MODE_MAX } mcpwm_duty_type_t;

typedef struct {
    uint32_t frequency;
    float cmpr_a;
    float cmpr_b;
    mcpwm_duty_type_t duty_mode;
    mcpwm_counter_type_t counter_mode;
} mcpwm_config_t;

inline std::vector<std::string>& mcpwmLog() {
    static std::vector<std::string> log;
    return log;
}

inline esp_err_t mcpwmRecord(const char* fn, int unit, int timer, int gen, const char* extra) {
    char buf[96];
    std::snprintf(buf, sizeof(buf), "%s u%d t%d g%d %s", fn, unit, timer, gen, extra);
    mcpwmLog().push_back(buf);
    return 0;
}

inline esp_err_t mcpwm_gpio_init(mcpwm_unit_t u, mcpwm_io_signals_t s, int gpio) {
    char e[32]; std::snprintf(e, sizeof(e), "sig%d gpio%d", (int)s, gpio);
    return mcpwmRecord("gpio_init", u, -1, -1, e);
}
inline esp_err_t mcpwm_init(mcpwm_unit_t u, mcpwm_timer_t t, const mcpwm_config_t* c) {
    char e[48]; std::snprintf(e, sizeof(e), "f%u m%d c%d", (unsigned)c->frequency, (int)c->duty_mode, (int)c->counter_mode);
    return mcpwmRecord("init", u, t, -1, e);
}
inline esp_err_t mcpwm_set_duty(mcpwm_unit_t u, mcpwm_timer_t t, mcpwm_generator_t g, float duty) {
    char e[40]; std::snprintf(e, sizeof(e), "%a", (double)duty);   // %a: so sanh chinh xac tung bit
    return mcpwmRecord("set_duty", u, t, g, e);
}
inline esp_err_t mcpwm_set_duty_type(mcpwm_unit_t u, mcpwm_timer_t t, mcpwm_generator_t g, mcpwm_duty_type_t d) {
    char e[16]; std::snprintf(e, sizeof(e), "type%d", (int)d);
    return mcpwmRecord("set_duty_type", u, t, g, e);
}
inline esp_err_t mcpwm_set_signal_high(mcpwm_unit_t u, mcpwm_timer_t t, mcpwm_generator_t g) {
    return mcpwmRecord("signal_high", u, t, g, "");
}
inline esp_err_t mcpwm_set_signal_low(mcpwm_unit_t u, mcpwm_timer_t t, mcpwm_generator_t g) {
    return mcpwmRecord("signal_low", u, t, g, "");
}
