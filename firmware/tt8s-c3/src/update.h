#pragma once
#include <stdbool.h>
#include <stdint.h>
#include "host/ble_hs.h"

extern const ble_uuid128_t update_svc;
extern const ble_uuid128_t update_chr;
void update_init(void);
// All functions below run on the single NimBLE host task.
int update_access(uint16_t conn, uint16_t attr, struct ble_gatt_access_ctxt *ctx, void *arg);
void update_disconnected(void);
bool update_busy(void);
bool diagnostics_busy(void);
