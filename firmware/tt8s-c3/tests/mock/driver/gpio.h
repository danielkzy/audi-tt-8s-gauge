#pragma once
#include <assert.h>
using gpio_num_t = int;
using esp_err_t = int;
constexpr int GPIO_NUM_7 = 7, GPIO_NUM_6 = 6, ESP_OK = 0, ESP_ERR_TIMEOUT = 1;
inline bool txHigh = false;
inline int gpio_set_level(int pin, int level) {
    assert(pin == 7 && level == 1);
    txHigh = true;
    return ESP_OK;
}
inline int gpio_reset_pin(int pin) {
    assert(pin == 7);
    txHigh = false;
    return ESP_OK;
}
