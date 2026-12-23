#include "can_transport.h"

#include <string.h>
#include "driver/gpio.h"
#include "driver/twai.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

namespace {
constexpr gpio_num_t kTx = GPIO_NUM_7;
constexpr gpio_num_t kRx = GPIO_NUM_6;
constexpr uint32_t kEngine = 0x7E0;
constexpr uint32_t kReply = 0x7E8;
constexpr int64_t kGapUs = 60000;
constexpr int64_t kTimeoutUs = 180000;
constexpr int64_t kFrameTimeoutUs = 150000;
constexpr int64_t kTransferTimeoutUs = 1200000;
constexpr uint32_t kFaults = TWAI_ALERT_BUS_OFF | TWAI_ALERT_BUS_ERROR |
    TWAI_ALERT_ERR_PASS | TWAI_ALERT_ABOVE_ERR_WARN |
    TWAI_ALERT_RX_QUEUE_FULL | TWAI_ALERT_RX_FIFO_OVERRUN;

bool installed = false;
bool faulted = false;
int64_t nextRequestUs = 0;

// Do not keep resetting the controller and its error counters on a bad bus.
bool failBus() {
    stopEngineBus();
    faulted = true;
    return false;
}

bool startBus() {
    if (faulted) return false;
    if (installed) return true;

    twai_general_config_t general = TWAI_GENERAL_CONFIG_DEFAULT(kTx, kRx, TWAI_MODE_NORMAL);
    general.tx_queue_len = 0;
    general.rx_queue_len = 24;  // Capacity for all 18 consecutive frames at STmin=0.
    general.alerts_enabled = kFaults | TWAI_ALERT_TX_SUCCESS | TWAI_ALERT_TX_FAILED;
    const twai_timing_config_t timing = TWAI_TIMING_CONFIG_500KBITS();
    twai_filter_config_t filter = TWAI_FILTER_CONFIG_ACCEPT_ALL();
    // Standard IDs occupy the high 11 bits in single-filter mode.
    filter.acceptance_code = kReply << 21;
    filter.acceptance_mask = ~(0x7FFu << 21);
    // Preload recessive TX before the driver enables the output.
    if (gpio_set_level(kTx, 1) != ESP_OK ||
        twai_driver_install(&general, &timing, &filter) != ESP_OK) {
        return failBus();
    }
    installed = true;
    if (twai_start() != ESP_OK) return failBus();
    return true;
}

TickType_t ticksFor(int64_t us) {
    if (us <= 0) return 0;
    return static_cast<TickType_t>((us * configTICK_RATE_HZ + 999999) / 1000000);
}
// Service 0 is an internal sentinel for the sole fixed flow-control frame.
// No caller can provide arbitrary CAN bytes, lengths, addressing or flags.
bool sendFrame(uint8_t mode, uint16_t id, int64_t &deadline) {
    const bool flowControl = mode == 0;
    if (!flowControl) {
        if (!startBus()) return false;
        while (esp_timer_get_time() < nextRequestUs) {
            vTaskDelay(ticksFor(nextRequestUs - esp_timer_get_time()));
        }
    }

    twai_message_t request = {};
    request.identifier = kEngine;
    request.ss = 1;  // Single shot, no automatic retransmit.
    request.data_length_code = 8;
    if (flowControl) {
        request.data[0] = 0x30;  // ISO 15765-4 CTS, BS=0, STmin=0.
    } else if (mode == 1 && id <= UINT8_MAX && enginePidLength(static_cast<uint8_t>(id))) {
        request.data[0] = 2;
        request.data[1] = mode;
        request.data[2] = static_cast<uint8_t>(id);
    } else if (mode == 0x22 && engineDidAllowed(id)) {
        request.data[0] = 3;
        request.data[1] = mode;
        request.data[2] = static_cast<uint8_t>(id >> 8);
        request.data[3] = static_cast<uint8_t>(id);
    } else if (engineDtcMode(mode)) {
        request.data[0] = 1;
        request.data[1] = mode;
    } else {
        return false;
    }
    uint32_t alerts = 0;
    if (twai_read_alerts(&alerts, 0) != ESP_ERR_TIMEOUT ||
        (!flowControl && twai_clear_receive_queue() != ESP_OK) ||
        twai_transmit(&request, 0) != ESP_OK) return failBus();

    deadline = esp_timer_get_time() + kTimeoutUs;
    const esp_err_t tx = twai_read_alerts(&alerts, ticksFor(flowControl ? 25000 : kTimeoutUs));
    nextRequestUs = esp_timer_get_time() + kGapUs;
    if (tx != ESP_OK || (alerts & kFaults)) return failBus();
    // Arbitration loss is a normal single-shot miss. No automatic retry.
    if (alerts & TWAI_ALERT_TX_FAILED) return false;
    if (!(alerts & TWAI_ALERT_TX_SUCCESS)) return failBus();
    return true;
}

bool receiveFrame(twai_message_t &reply, int64_t deadline) {
    while (esp_timer_get_time() < deadline) {
        uint32_t alerts = 0;
        const esp_err_t rx = twai_receive(&reply, ticksFor(deadline - esp_timer_get_time()));
        if (twai_read_alerts(&alerts, 0) != ESP_ERR_TIMEOUT) return failBus();
        if (rx == ESP_ERR_TIMEOUT) return false;
        if (rx != ESP_OK) return failBus();
        if (!reply.extd && !reply.rtr && !reply.dlc_non_comp && reply.identifier == kReply &&
            reply.data_length_code && reply.data_length_code <= 8) return true;
    }
    return false;
}
}  // namespace

void stopEngineBus() {
    if (installed) {
        // A bus-off or never-started controller is already safe to uninstall.
        twai_stop();
        installed = twai_driver_uninstall() != ESP_OK;
        gpio_reset_pin(kTx);  // Release the GPIO matrix, leave a pull-up.
    }
    faulted = installed;
}

bool readEnginePid(uint8_t pid, uint8_t *payload, size_t length) {
    if (!payload || !length || length != enginePidLength(pid)) return false;
    int64_t deadline;
    if (!sendFrame(1, pid, deadline)) return false;
    twai_message_t reply = {};
    while (receiveFrame(reply, deadline)) {
        if (reply.data_length_code < length + 3 ||
            reply.data[0] != length + 2 || reply.data[1] != 0x41 || reply.data[2] != pid) {
            continue;
        }
        memcpy(payload, reply.data + 3, length);
        return true;
    }
    return false;
}

bool readEngineDid(uint16_t did, uint16_t &raw) {
    int64_t deadline;
    if (!engineDidAllowed(did) || !sendFrame(0x22, did, deadline)) return false;
    // Single positive response only. No flow control, session changes or retries.
    twai_message_t reply = {};
    if (!receiveFrame(reply, deadline) || reply.data_length_code < 6 ||
        reply.data[0] != 5 || reply.data[1] != 0x62 ||
        reply.data[2] != (did >> 8) || reply.data[3] != (did & 0xFF)) return false;
    raw = (reply.data[4] << 8) | reply.data[5];
    return true;
}

bool readEngineDtcs(uint8_t mode, EngineDtcs &out) {
    int64_t deadline;
    if (!engineDtcMode(mode) || !sendFrame(mode, 0, deadline)) return false;
    twai_message_t reply = {};
    if (!receiveFrame(reply, deadline) || reply.data_length_code < 3) return false;

    // Reject a mismatched length, service or count before allowing flow control.
    // 130 bytes maximum means the upper four length bits must all be zero.
    const bool multi = reply.data[0] == 0x10;
    const size_t pci = multi ? 2 : 1;
    const size_t length = reply.data[pci - 1];
    if (multi ? (length < 8 || reply.data_length_code != 8)
              : (length < 2 || length > 7 || reply.data_length_code < length + 1))
        return false;
    const uint8_t count = reply.data[pci + 1];
    if (reply.data[pci] != (mode | 0x40) || count > kMaxEngineDtcs ||
        length != 2u + 2u * count) return false;

    EngineDtcs result = {};
    result.count = count;
    const size_t total = length - 2;
    size_t copied = multi ? 4 : total;
    memcpy(result.codes, reply.data + pci + 2, copied);
    if (multi) {
        if (!sendFrame(0, 0, deadline)) return false;
        const int64_t end = esp_timer_get_time() + kTransferTimeoutUs;
        for (unsigned seq = 1; copied < total; ++seq) {
            deadline = esp_timer_get_time() + kFrameTimeoutUs;
            if (deadline > end) deadline = end;
            const size_t n = total - copied > 7 ? 7 : total - copied;
            if (!receiveFrame(reply, deadline) || reply.data_length_code < n + 1 ||
                reply.data[0] != (0x20u | (seq & 0x0Fu))) return false;
            memcpy(result.codes + copied, reply.data + 1, n);
            copied += n;
        }
    }
    // Never treat a malformed code list as a clean scan.
    for (size_t i = 0; i < total; i += 2)
        if (!result.codes[i] && !result.codes[i + 1]) return false;
    out = result;
    return true;
}
