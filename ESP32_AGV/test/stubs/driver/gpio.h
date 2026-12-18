// driver/gpio.h - STUB cho env native (chi phan encoder.cpp dung).
#pragma once
typedef int gpio_num_t;
typedef enum { GPIO_PULLUP_ONLY, GPIO_PULLDOWN_ONLY, GPIO_PULLUP_PULLDOWN, GPIO_FLOATING } gpio_pull_mode_t;
inline int gpio_set_pull_mode(gpio_num_t, gpio_pull_mode_t) { return 0; }
