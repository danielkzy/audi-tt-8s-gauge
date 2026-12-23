#pragma once
#include <string.h>
#include "gpio.h"
#include "freertos/task.h"

enum : uint32_t {
    TWAI_ALERT_BUS_OFF = 1, TWAI_ALERT_BUS_ERROR = 2, TWAI_ALERT_ERR_PASS = 4,
    TWAI_ALERT_ABOVE_ERR_WARN = 8, TWAI_ALERT_RX_QUEUE_FULL = 16,
    TWAI_ALERT_RX_FIFO_OVERRUN = 32, TWAI_ALERT_TX_SUCCESS = 64, TWAI_ALERT_TX_FAILED = 128
};
constexpr int TWAI_MODE_NORMAL = 0;
struct twai_general_config_t {
    int tx, rx, mode, tx_queue_len = 5, rx_queue_len = 5;
    uint32_t alerts_enabled = 0;
};
using twai_timing_config_t = int;
struct twai_filter_config_t { uint32_t acceptance_code, acceptance_mask; bool single_filter; };
struct twai_message_t {
    uint32_t identifier;
    uint8_t data_length_code, data[8];
    bool ss, extd, rtr, dlc_non_comp, self;
};
#define TWAI_GENERAL_CONFIG_DEFAULT(tx, rx, mode) {tx, rx, mode}
#define TWAI_TIMING_CONFIG_500KBITS() 500000
#define TWAI_FILTER_CONFIG_ACCEPT_ALL() {0, 0xFFFFFFFFu, true}

namespace fake {
inline bool installed = false, started = false, cleared = false;
inline int starts = 0, sent = 0;
inline int64_t lastTx = -60000;
inline uint32_t alerts = 0, onTx = TWAI_ALERT_TX_SUCCESS, onRx = 0;
inline twai_message_t request{}, response{};
inline twai_message_t flowFrame{}, frames[20]{};
inline int frameCount = 0, frameIndex = 0, flowCount = 0;
inline uint32_t onFlow = TWAI_ALERT_TX_SUCCESS, onConsecutive = 0;
inline int frameDelay = 0;
inline bool hasResponse = true;
}
inline int twai_driver_install(const twai_general_config_t *g, const int *t,
                               const twai_filter_config_t *f) {
    assert(!fake::installed && txHigh && g->tx == 7 && g->rx == 6 && *t == 500000);
    assert(g->mode == TWAI_MODE_NORMAL && !g->tx_queue_len && g->rx_queue_len >= 18);
    assert(g->alerts_enabled == 255 && f->single_filter);
    assert(f->acceptance_code == (0x7E8u << 21) && f->acceptance_mask == 0x1FFFFFu);
    fake::installed = true;
    return ESP_OK;
}
inline int twai_start() { assert(fake::installed); ++fake::starts; fake::started = true; return ESP_OK; }
inline int twai_stop() { fake::started = false; return ESP_OK; }
inline int twai_driver_uninstall() {
    assert(!fake::started && fake::installed);
    fake::installed = false;
    return ESP_OK;
}
inline int twai_clear_receive_queue() { fake::cleared = true; return ESP_OK; }
inline int twai_transmit(const twai_message_t *m, TickType_t wait) {
    assert(fake::started && !wait && m->identifier == 0x7E0 && m->ss);
    assert(!m->extd && !m->rtr && !m->self && m->data_length_code == 8);
    if (m->data[0] == 0x30) {
        const uint8_t cts[8] = {0x30};
        assert(!fake::cleared && fake::request.data[0] == 1 && !fake::hasResponse);
        assert(!memcmp(cts, m->data, 8) && nowUs - fake::lastTx < 25000);
        ++fake::flowCount;
        fake::flowFrame = *m;
        fake::alerts = fake::onFlow;
        fake::lastTx = nowUs;
        return ESP_OK;
    }
    assert(fake::cleared && nowUs - fake::lastTx >= 60000);
    fake::cleared = false;
    fake::lastTx = nowUs;
    ++fake::sent;
    fake::request = *m;
    fake::alerts = fake::onTx;
    return ESP_OK;
}
inline int twai_read_alerts(uint32_t *out, TickType_t wait) {
    *out = fake::alerts;
    fake::alerts = 0;
    if (*out) return ESP_OK;
    vTaskDelay(wait);
    return ESP_ERR_TIMEOUT;
}
inline int twai_receive(twai_message_t *m, TickType_t wait) {
    if (!fake::hasResponse && fake::flowCount && fake::frameIndex < fake::frameCount) {
        assert(fake::flowFrame.data[0] == 0x30);
        if (fake::frameDelay > static_cast<int>(wait)) {
            vTaskDelay(wait);
            return ESP_ERR_TIMEOUT;
        }
        vTaskDelay(fake::frameDelay);
        *m = fake::frames[fake::frameIndex++];
        fake::alerts = fake::onConsecutive;
        return ESP_OK;
    }
    if (!fake::hasResponse) { vTaskDelay(wait); return ESP_ERR_TIMEOUT; }
    *m = fake::response;
    fake::hasResponse = false;
    fake::alerts = fake::onRx;
    return ESP_OK;
}
