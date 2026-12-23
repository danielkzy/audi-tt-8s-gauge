// One BLE central. The ELM worker must drain before the host can start an update.
#include <stdatomic.h>
#include <stdio.h>
#include <string.h>
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/task.h"
#include "esp_err.h"
#include "esp_log.h"
#include "driver/usb_serial_jtag.h"
#include "nimble/nimble_port.h"
#include "nimble/nimble_port_freertos.h"
#include "host/ble_hs.h"
#include "services/gap/ble_svc_gap.h"
#include "services/gatt/ble_svc_gatt.h"
#include "elm.h"
#include "update.h"

static const char name[] = "OBDII-TT8S";
static const ble_uuid16_t service_id = BLE_UUID16_INIT(0xfff0);
static const ble_uuid16_t serial_id = BLE_UUID16_INIT(0xfff1);
static uint8_t addr_type;
static uint16_t serial_handle;
static QueueHandle_t messages;
// Odd epochs have a subscriber. An old command must never cross a reconnect.
static atomic_uint epoch;
static atomic_uint drained;
bool diagnostics_busy(void) {
    const unsigned cur = atomic_load(&epoch);
    return (cur & 1u) || cur != atomic_load(&drained);
}
typedef struct {
    unsigned session;
    uint16_t conn;
    uint16_t len;
    uint8_t bytes[40];
} packet_t;

static void end_session(void) {
    if (atomic_load(&epoch) & 1u) atomic_fetch_add(&epoch, 1);
    xQueueReset(messages);
}

static int receive(uint16_t conn, uint16_t handle, struct ble_gatt_access_ctxt *ctx, void *arg) {
    packet_t p = {.conn = conn, .session = atomic_load(&epoch)};
    if (update_busy() || !(p.session & 1u) || ctx->op != BLE_GATT_ACCESS_OP_WRITE_CHR)
        return BLE_ATT_ERR_WRITE_NOT_PERMITTED;
    if (ble_hs_mbuf_to_flat(ctx->om, p.bytes, sizeof(p.bytes), &p.len) || !p.len)
        return BLE_ATT_ERR_INVALID_ATTR_VALUE_LEN;
    return xQueueSend(messages, &p, 0) == pdTRUE ? 0 : BLE_ATT_ERR_INSUFFICIENT_RES;
}

static const struct ble_gatt_chr_def chars[] = {
    {.uuid = &serial_id.u, .access_cb = receive, .val_handle = &serial_handle,
     .flags = BLE_GATT_CHR_F_WRITE | BLE_GATT_CHR_F_NOTIFY},
    {0}
};
static const struct ble_gatt_chr_def ota_chars[] = {
    {.uuid = &update_chr.u, .access_cb = update_access,
     .flags = BLE_GATT_CHR_F_READ | BLE_GATT_CHR_F_WRITE},
    {0}
};
static const struct ble_gatt_svc_def services[] = {
    {.type = BLE_GATT_SVC_TYPE_PRIMARY, .uuid = &service_id.u, .characteristics = chars},
    {.type = BLE_GATT_SVC_TYPE_PRIMARY, .uuid = &update_svc.u, .characteristics = ota_chars},
    {0}
};

static void advertise(void);
static int gap_event(struct ble_gap_event *event, void *arg) {
    switch (event->type) {
        case BLE_GAP_EVENT_CONNECT:
            if (event->connect.status) advertise();
            break;
        case BLE_GAP_EVENT_DISCONNECT:
            end_session();
            update_disconnected();
            advertise();
            break;
        case BLE_GAP_EVENT_ADV_COMPLETE:
            advertise();
            break;
        case BLE_GAP_EVENT_SUBSCRIBE:
            if (event->subscribe.attr_handle == serial_handle) {
                if (!event->subscribe.cur_notify) end_session();
                else if (!update_busy() && !(atomic_load(&epoch) & 1u)) atomic_fetch_add(&epoch, 1);
            }
            break;
        default: break;
    }
    return 0;
}

static void advertise(void) {
    struct ble_hs_adv_fields fields = {0};
    fields.flags = BLE_HS_ADV_F_DISC_GEN | BLE_HS_ADV_F_BREDR_UNSUP;
    fields.name = (const uint8_t *)name;
    fields.name_len = sizeof(name) - 1;
    fields.name_is_complete = 1;
    fields.uuids16 = &service_id;
    fields.num_uuids16 = 1;
    fields.uuids16_is_complete = 1;
    struct ble_gap_adv_params params = {0};
    params.conn_mode = BLE_GAP_CONN_MODE_UND;
    params.disc_mode = BLE_GAP_DISC_MODE_GEN;
    if (ble_gap_adv_set_fields(&fields) ||
        ble_gap_adv_start(addr_type, NULL, BLE_HS_FOREVER, &params, gap_event, NULL))
        ESP_LOGE("tt8s", "BLE advertising failed");
}

static void on_sync(void) {
    end_session();
    ESP_ERROR_CHECK(ble_hs_id_infer_auto(0, &addr_type));
    advertise();
}

static void on_reset(int reason) { end_session(); update_disconnected(); }

static void host(void *unused) {
    nimble_port_run();
    nimble_port_freertos_deinit();
}

static void process(void *unused) {
    unsigned active = 0;
    unsigned replies = 0, misses = 0;
    TickType_t last_status = 0;
    for (;;) {
        packet_t p;
        BaseType_t got = xQueueReceive(messages, &p, pdMS_TO_TICKS(50));
        unsigned current = atomic_load(&epoch);
        if (current != active) {
            elm_disconnect();
            active = current;
            atomic_store(&drained, active);
            replies = misses = 0;
            last_status = 0;
        }
        // Optional bench status for a USB host. Never log vehicle data or addresses.
        TickType_t now = xTaskGetTickCount();
        if ((now - last_status) >= pdMS_TO_TICKS(5000)) {
            last_status = now;
            if (usb_serial_jtag_is_connected())
                printf("TT8S BLE subscribed=%u replies=%u no_data=%u\n",
                       active & 1u, replies, misses);
        }
        if (got != pdTRUE || p.session != active) continue;
        for (size_t i = 0; i < p.len && active == atomic_load(&epoch); ++i) {
            const char *answer = elm_byte(p.bytes[i]);
            if (!answer) continue;
            if (!strcmp(answer, "NO DATA\r>")) ++misses;
            // Keep 20-byte chunks compatible with the gauge. Bound retry time if
            // a long multi-frame response fills NimBLE's outgoing buffer pool.
            size_t left = strlen(answer);
            unsigned retries = 0;
            while (left && active == atomic_load(&epoch)) {
                size_t count = left < 20 ? left : 20;
                struct os_mbuf *out = ble_hs_mbuf_from_flat(answer, count);
                int rc = out ? ble_gatts_notify_custom(p.conn, serial_handle, out) : BLE_HS_ENOMEM;
                if (rc) {
                    if ((rc != BLE_HS_ENOMEM && rc != BLE_HS_EBUSY) || ++retries > 100) break;
                    vTaskDelay(pdMS_TO_TICKS(5));
                    continue;
                }
                left -= count;
                answer += count;
            }
            if (!left) ++replies;
        }
    }
}

void app_main(void) {
    messages = xQueueCreate(4, sizeof(packet_t));
    ESP_ERROR_CHECK(messages ? ESP_OK : ESP_ERR_NO_MEM);
    update_init();
    ESP_ERROR_CHECK(nimble_port_init());
    ble_hs_cfg.sync_cb = on_sync;
    ble_hs_cfg.reset_cb = on_reset;
    ble_svc_gap_init();
    ble_svc_gatt_init();
    ESP_ERROR_CHECK(ble_svc_gap_device_name_set(name));
    ESP_ERROR_CHECK(ble_gatts_count_cfg(services));
    ESP_ERROR_CHECK(ble_gatts_add_svcs(services));
    ESP_ERROR_CHECK(xTaskCreate(process, "tt8s", 4608, NULL, 5, NULL) == pdPASS ?
                    ESP_OK : ESP_ERR_NO_MEM);
    nimble_port_freertos_init(host);
}
