#include "tt_perf_data.h"
#include "app_obd_dsp/signal_store.h"
#include "esp_timer.h"

extern bool ui_showroom_is_active(void);  /* export_path/ui_ext.c */

enum { MAP, BARO, SPARK, STFT, LTFT, RPM, IAT, N_INPUTS };

/* CHHC values have already been decoded and rounded by vp_engine. The
 * ranges below are representable PID values, not operating limits.
 * Allow for serial polling, but expire fast channels sooner than the
 * store's 15 s default. BARO is requested only once per 5 s. */
static const struct {
    const char *key;
    int32_t min, max;
    uint32_t max_age_ms;
} inputs[N_INPUTS] = {
    [MAP]   = {"veh.map_kpa",    1,   254,  2500},
    [BARO]  = {"veh.baro_kpa",   1,   254, 15000},
    [SPARK] = {"veh.spark_deg", -64,   64,  2500},
    [STFT]  = {"veh.stft_b1",  -100,   99,  5000},
    [LTFT]  = {"veh.ltft_b1",  -100,   99,  8000},
    [RPM]   = {"obd.rpm",         0, 16384, 2500},
    [IAT]   = {"obd.intake_temp",-40, 215,  5000},
};

tt_perf_data_t tt_perf_read(void)
{
    const tt_perf_data_t empty = {
        .map = TT_PERF_NA, .baro = TT_PERF_NA, .boost = TT_PERF_NA,
        .spark = TT_PERF_NA, .stft = TT_PERF_NA, .ltft = TT_PERF_NA,
        .rpm = TT_PERF_NA, .iat = TT_PERF_NA,
    };
    signal_entry_t link, end;
    signal_store_entry(SIG_SYS_OBD_LINK, &link);
    if (!link.valid || link.value != SIG_LINK_DATA || ui_showroom_is_active()) return empty;

    /* Registration order varies by profile. Read timestamps separately,
     * then confirm the values and native validity together under one lock. */
    int slots[N_INPUTS];
    signal_entry_t stamp[N_INPUTS];
    int32_t values[N_INPUTS];
    for (int i = 0; i < N_INPUTS; ++i) {
        slots[i] = signal_store_slot_by_key(inputs[i].key);
        signal_store_entry(slots[i], &stamp[i]);
    }
    const uint64_t valid = signal_store_get_many(slots, N_INPUTS, values);
    signal_store_entry(SIG_SYS_OBD_LINK, &end);
    if (end.seq != link.seq || !end.valid || end.value != SIG_LINK_DATA) return empty;

    const uint32_t now = (uint32_t)(esp_timer_get_time() / 1000);
    for (int i = 0; i < N_INPUTS; ++i) {
        const uint32_t age = now - stamp[i].ts_ms;
        /* SIG_LINK_DATA is written on the transition, before the first
         * sample. Never combine a new MAP with a pre-drop BARO. */
        if (!(valid & (UINT64_C(1) << i)) || !stamp[i].valid ||
            stamp[i].value != values[i] || age >= inputs[i].max_age_ms ||
            age > now - link.ts_ms || values[i] < inputs[i].min ||
            values[i] > inputs[i].max) {
            values[i] = TT_PERF_NA;
        }
    }
    return (tt_perf_data_t) {
        .map = values[MAP], .baro = values[BARO],
        .boost = values[MAP] == TT_PERF_NA || values[BARO] == TT_PERF_NA
            ? TT_PERF_NA : values[MAP] - values[BARO],
        .spark = values[SPARK], .stft = values[STFT], .ltft = values[LTFT],
        .rpm = values[RPM], .iat = values[IAT],
    };
}
