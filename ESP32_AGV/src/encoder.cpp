// encoder.cpp - PCNT (PLAN_AGV_NEW.md A13, 2.3). Thay ISR 1x cu (cfg-readECD.h:7-30).
// Moi banh 1 unit PCNT (legacy driver/pcnt.h, IDF 4.4), 2 kenh -> giai ma 4x (ENC_DECODE = 4).
// Bo dem phan cung 16 bit tu ve 0 khi cham +-ENC_PCNT_LIM. Tong 32 bit = cong don HIEU CO DAU giua 2 lan doc
// (encAccumPoll, enc_core.h) trong vung gang portMUX; doc o encRead() va timer ENC_POLL_US -> khong phu thuoc ngat
// gioi han (loi mat 30 000 count 2026-11-13). ISR gioi han chi DEM su kien de chan doan (encDiag).
#include <Arduino.h>
#include "driver/pcnt.h"
#include "driver/gpio.h"
#include "esp_timer.h"
#include "soc/pcnt_struct.h"
#include "board.h"
#include "config.h"
#include "encoder.h"
#include "enc_core.h"

static_assert(ENC_DECODE == 4, "encoder.cpp hien chi ho tro giai ma 4x");
static_assert(ENC_GLITCH_APB <= 1023, "ENC_GLITCH_APB toi da 1023 (12,8 us)");

static constexpr int16_t ENC_PCNT_LIM = 30000;
static constexpr uint64_t ENC_POLL_US = 5000;   // 5 ms: 160 rpm = 27 count / lan doc << 15 000
static constexpr pcnt_unit_t UNIT_L = PCNT_UNIT_0;
static constexpr pcnt_unit_t UNIT_R = PCNT_UNIT_1;

// Bien chung giua task loop, task esp_timer va ISR: chi doc / ghi trong vung gang s_mux.
static portMUX_TYPE s_mux = portMUX_INITIALIZER_UNLOCKED;
static EncAccum s_acc[2];                       // [0] = L, [1] = R
static volatile uint32_t s_isrLim[2] = {0, 0};  // ISR thay bit gioi han trong status
static volatile uint32_t s_isrOther[2] = {0, 0}; // ISR chay nhung status KHONG co bit gioi han
static esp_timer_handle_t s_timer = nullptr;

// KHONG dung pcnt_get_event_status(): o IDF 4.4 ham nay tra `status >> 2` nen khong khop PCNT_EVT_H_LIM
// (loi -800 rpm o sweep 2026-11-12, xem enc_core.h). Doc thanh ghi tho PCNT.status_unit.
static void IRAM_ATTR onLimit(void* arg) {
    pcnt_unit_t unit = (pcnt_unit_t)(intptr_t)arg;
    uint32_t st = PCNT.status_unit[unit].val;
    int k = (unit == UNIT_L) ? 0 : 1;
    portENTER_CRITICAL_ISR(&s_mux);
    if (encLimitStep(st, ENC_PCNT_LIM) != 0) s_isrLim[k] = s_isrLim[k] + 1;
    else s_isrOther[k] = s_isrOther[k] + 1;
    portEXIT_CRITICAL_ISR(&s_mux);
}

// Goi trong vung gang.
static void pollLocked() {
    int16_t hw = 0;
    pcnt_get_counter_value(UNIT_L, &hw);
    encAccumPoll(s_acc[0], hw, ENC_PCNT_LIM);
    pcnt_get_counter_value(UNIT_R, &hw);
    encAccumPoll(s_acc[1], hw, ENC_PCNT_LIM);
}

static void onPollTimer(void*) {
    portENTER_CRITICAL(&s_mux);
    pollLocked();
    portEXIT_CRITICAL(&s_mux);
}

// Giai ma 4x: moi canh cua A va B deu dem; chieu theo muc cua kenh con lai.
static void setupUnit(pcnt_unit_t unit, int pinA, int pinB, bool pullup) {
    pcnt_config_t c = {};
    c.pulse_gpio_num = pinA;
    c.ctrl_gpio_num = pinB;
    c.channel = PCNT_CHANNEL_0;
    c.unit = unit;
    c.pos_mode = PCNT_COUNT_DEC;
    c.neg_mode = PCNT_COUNT_INC;
    c.lctrl_mode = PCNT_MODE_KEEP;
    c.hctrl_mode = PCNT_MODE_REVERSE;
    c.counter_h_lim = ENC_PCNT_LIM;
    c.counter_l_lim = -ENC_PCNT_LIM;
    pcnt_unit_config(&c);

    c.pulse_gpio_num = pinB;
    c.ctrl_gpio_num = pinA;
    c.channel = PCNT_CHANNEL_1;
    c.pos_mode = PCNT_COUNT_INC;
    c.neg_mode = PCNT_COUNT_DEC;
    pcnt_unit_config(&c);

    // pcnt_unit_config bat pull-up trong; dat lai theo bo (GPIO34-39 khong co pull-up trong).
    gpio_set_pull_mode((gpio_num_t)pinA, pullup ? GPIO_PULLUP_ONLY : GPIO_FLOATING);
    gpio_set_pull_mode((gpio_num_t)pinB, pullup ? GPIO_PULLUP_ONLY : GPIO_FLOATING);

    pcnt_set_filter_value(unit, ENC_GLITCH_APB);
    pcnt_filter_enable(unit);
    pcnt_event_disable(unit, PCNT_EVT_ZERO);   // pcnt_unit_config da tat; ghi ro: khong dung su kien qua 0
    pcnt_event_enable(unit, PCNT_EVT_H_LIM);
    pcnt_event_enable(unit, PCNT_EVT_L_LIM);
    pcnt_counter_pause(unit);
    pcnt_counter_clear(unit);
    pcnt_isr_handler_add(unit, onLimit, (void*)(intptr_t)unit);
    pcnt_counter_resume(unit);
}

void encInit() {
    pcnt_isr_service_install(0);
    setupUnit(UNIT_L, PIN_ENC_L_A, PIN_ENC_L_B, ENC_L_PULLUP);
    setupUnit(UNIT_R, PIN_ENC_R_A, PIN_ENC_R_B, ENC_R_PULLUP);
    // Timer doc dinh ky: dam bao cong don dung ca khi khong ai goi encRead() trong thoi gian dai.
    esp_timer_create_args_t a = {};
    a.callback = onPollTimer;
    a.name = "enc_poll";
    if (esp_timer_create(&a, &s_timer) == ESP_OK) esp_timer_start_periodic(s_timer, ENC_POLL_US);
    else s_timer = nullptr;   // van dung neu encRead() duoc goi moi tick 20 ms (encDiag bao pollTimer = false)
}

void encRead(int32_t& cntL, int32_t& cntR) {
    portENTER_CRITICAL(&s_mux);
    pollLocked();
    int32_t l = s_acc[0].total;
    int32_t r = s_acc[1].total;
    portEXIT_CRITICAL(&s_mux);
    cntL = ENC_L_INVERT ? -l : l;
    cntR = ENC_R_INVERT ? -r : r;
}

void encZero() {
    portENTER_CRITICAL(&s_mux);
    pcnt_counter_clear(UNIT_L);
    pcnt_counter_clear(UNIT_R);
    s_acc[0] = EncAccum{};
    s_acc[1] = EncAccum{};
    portEXIT_CRITICAL(&s_mux);
}

void encDiag(EncDiag& d) {
    portENTER_CRITICAL(&s_mux);
    d.wrapsL = s_acc[0].wraps;
    d.wrapsR = s_acc[1].wraps;
    d.isrLimL = s_isrLim[0];
    d.isrLimR = s_isrLim[1];
    d.isrOtherL = s_isrOther[0];
    d.isrOtherR = s_isrOther[1];
    portEXIT_CRITICAL(&s_mux);
    d.pollTimer = s_timer != nullptr;
}
