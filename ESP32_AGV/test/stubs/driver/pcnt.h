// driver/pcnt.h - STUB cho env native (kieu / chu ky theo ESP-IDF 4.4 legacy). Ghi lai chan cua tung unit va
// giu so dem 16 bit de test mo phong banh xe (test/test_lr): pcntStub().unit[u].count.
#pragma once
#include <cstdint>

typedef int esp_err_t;
typedef enum { PCNT_UNIT_0 = 0, PCNT_UNIT_1, PCNT_UNIT_2, PCNT_UNIT_3, PCNT_UNIT_MAX } pcnt_unit_t;
typedef enum { PCNT_CHANNEL_0 = 0, PCNT_CHANNEL_1, PCNT_CHANNEL_MAX } pcnt_channel_t;
typedef enum { PCNT_COUNT_DIS = 0, PCNT_COUNT_INC, PCNT_COUNT_DEC } pcnt_count_mode_t;
typedef enum { PCNT_MODE_KEEP = 0, PCNT_MODE_REVERSE, PCNT_MODE_DISABLE } pcnt_ctrl_mode_t;
typedef enum { PCNT_EVT_THRES_1 = 1 << 2, PCNT_EVT_THRES_0 = 1 << 3, PCNT_EVT_L_LIM = 1 << 4,
               PCNT_EVT_H_LIM = 1 << 5, PCNT_EVT_ZERO = 1 << 6 } pcnt_evt_type_t;

typedef struct {
    int pulse_gpio_num;
    int ctrl_gpio_num;
    pcnt_ctrl_mode_t lctrl_mode;
    pcnt_ctrl_mode_t hctrl_mode;
    pcnt_count_mode_t pos_mode;
    pcnt_count_mode_t neg_mode;
    int16_t counter_h_lim;
    int16_t counter_l_lim;
    pcnt_unit_t unit;
    pcnt_channel_t channel;
} pcnt_config_t;

struct PcntStubUnit {
    int pulse[2] = {-1, -1};   // chan xung cua kenh 0 / 1
    int ctrl[2] = {-1, -1};
    pcnt_count_mode_t pos[2] = {PCNT_COUNT_DIS, PCNT_COUNT_DIS};
    int16_t count = 0;
};
struct PcntStub { PcntStubUnit unit[PCNT_UNIT_MAX]; };
inline PcntStub& pcntStub() { static PcntStub s; return s; }

inline esp_err_t pcnt_unit_config(const pcnt_config_t* c) {
    PcntStubUnit& u = pcntStub().unit[c->unit];
    u.pulse[c->channel] = c->pulse_gpio_num;
    u.ctrl[c->channel] = c->ctrl_gpio_num;
    u.pos[c->channel] = c->pos_mode;
    return 0;
}
inline esp_err_t pcnt_get_counter_value(pcnt_unit_t u, int16_t* v) { *v = pcntStub().unit[u].count; return 0; }
inline esp_err_t pcnt_counter_clear(pcnt_unit_t u) { pcntStub().unit[u].count = 0; return 0; }
inline esp_err_t pcnt_counter_pause(pcnt_unit_t) { return 0; }
inline esp_err_t pcnt_counter_resume(pcnt_unit_t) { return 0; }
inline esp_err_t pcnt_set_filter_value(pcnt_unit_t, uint16_t) { return 0; }
inline esp_err_t pcnt_filter_enable(pcnt_unit_t) { return 0; }
inline esp_err_t pcnt_event_enable(pcnt_unit_t, pcnt_evt_type_t) { return 0; }
inline esp_err_t pcnt_event_disable(pcnt_unit_t, pcnt_evt_type_t) { return 0; }
inline esp_err_t pcnt_isr_service_install(int) { return 0; }
inline esp_err_t pcnt_isr_handler_add(pcnt_unit_t, void (*)(void*), void*) { return 0; }
