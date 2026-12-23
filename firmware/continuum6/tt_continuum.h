#pragma once
#include <stdint.h>
#include <stdatomic.h>
#include "esp_partition.h"

/* Exact 06 art asset, bounded to the previously reserved media partition. */
#define TT06_MEDIA_NAME "continuum06.obv"
#define TT06_SIZE 1433988u
#define TT06_CRC 0xe1ca784au
#define TT06_FRAMES 95u
#define TT06_MS 3200u

static inline const esp_partition_t *tt06_part(void)
{
    const esp_partition_t *p = esp_partition_find_first(ESP_PARTITION_TYPE_DATA,
        (esp_partition_subtype_t)0x82, "bootmedia");
    return p && p->address == 0xa20000u && p->size == 0x4c0000u && !p->encrypted ? p : NULL;
}

/* Display telemetry is RAM-only. Zero elapsed time means no completed run. */
extern atomic_uint tt06_presented;
extern atomic_uint tt06_elapsed_ms;
extern atomic_uint tt06_skipped;
