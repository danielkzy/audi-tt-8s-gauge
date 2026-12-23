/* Offline tests against the real SkyGauge signal store and registry. */
#include "tt_perf_data.h"
#include "app_obd_dsp/signal_store.h"
#include <assert.h>
#include <stdio.h>

static uint64_t ms;
static bool showroom;

int64_t esp_timer_get_time(void) { return (int64_t)(ms * 1000); }
bool ui_showroom_is_active(void) { return showroom; }

static int add(const char *key)
{
    int slot = signal_store_veh_register(key, INT32_MIN, INT32_MAX, 15000);
    assert(slot >= SIG_VEH_BASE);
    return slot;
}

static void write_slot(int slot, int32_t value)
{
    assert(signal_store_set(slot, value));
}

static void check_empty(void)
{
    const tt_perf_data_t d = tt_perf_read();
    assert(d.map == TT_PERF_NA && d.baro == TT_PERF_NA && d.boost == TT_PERF_NA);
    assert(d.spark == TT_PERF_NA && d.stft == TT_PERF_NA && d.ltft == TT_PERF_NA);
    assert(d.rpm == TT_PERF_NA && d.iat == TT_PERF_NA);
}

int main(void)
{
    check_empty();
    signal_store_init();
    check_empty();
    ms = 100;
    write_slot(SIG_SYS_OBD_LINK, SIG_LINK_DATA);
    check_empty();

    /* Register out of order, with one missing pressure channel at first. */
    int stft = add("veh.stft_b1"), map = add("veh.map_kpa");
    int spark = add("veh.spark_deg"), ltft = add("veh.ltft_b1");
    write_slot(map, 34);
    write_slot(stft, -4);
    write_slot(ltft, 0);
    write_slot(spark, 12);
    write_slot(SIG_OBD_RPM, 0);
    write_slot(SIG_OBD_INTAKE_TEMP, -5);
    tt_perf_data_t d = tt_perf_read();
    assert(d.map == 34 && d.baro == TT_PERF_NA && d.boost == TT_PERF_NA);
    assert(d.spark == 12 && d.stft == -4 && d.ltft == 0 && d.rpm == 0 && d.iat == -5);
    int baro = add("veh.baro_kpa");
    write_slot(baro, 99);
    assert(tt_perf_read().boost == -65);
    write_slot(map, 99);
    assert(tt_perf_read().boost == 0);
    write_slot(map, 254);
    assert(tt_perf_read().boost == 155);
    showroom = true;
    check_empty();
    showroom = false;

    /* Pressure clipping or a missing sensor must not borrow a default. */
    const int32_t invalid[] = {INT32_MIN, -1, 0, 255, 256, INT32_MAX};
    for (unsigned i = 0; i < sizeof(invalid) / sizeof(*invalid); ++i) {
        write_slot(map, invalid[i]);
        d = tt_perf_read();
        assert(d.map == TT_PERF_NA && d.baro == 99 && d.boost == TT_PERF_NA);
        write_slot(map, 112);
        write_slot(baro, invalid[i]);
        d = tt_perf_read();
        assert(d.map == 112 && d.baro == TT_PERF_NA && d.boost == TT_PERF_NA);
        write_slot(baro, 99);
    }
    signal_store_invalidate(map);
    assert(tt_perf_read().boost == TT_PERF_NA);
    write_slot(map, 112);
    write_slot(spark, 64);
    write_slot(stft, -100);
    write_slot(ltft, 99);
    d = tt_perf_read();
    assert(d.spark == 64 && d.stft == -100 && d.ltft == 99);
    write_slot(spark, 65);
    write_slot(stft, -101);
    write_slot(ltft, 100);
    d = tt_perf_read();
    assert(d.spark == TT_PERF_NA && d.stft == TT_PERF_NA && d.ltft == TT_PERF_NA);
    assert(d.boost == 13);

    /* A brief loss of ECU data can leave samples valid in the store. */
    ++ms;
    write_slot(SIG_SYS_OBD_LINK, SIG_LINK_NO_DATA);
    check_empty();
    ++ms;
    write_slot(SIG_SYS_OBD_LINK, SIG_LINK_DATA);
    check_empty();
    write_slot(map, 110);
    assert(tt_perf_read().boost == TT_PERF_NA);
    write_slot(baro, 101);
    assert(tt_perf_read().boost == 9);
    write_slot(SIG_SYS_OBD_LINK, SIG_LINK_NONE);
    check_empty();

    /* Polling spans the uint32 millisecond wrap. */
    ms = UINT32_MAX - 700;
    write_slot(SIG_SYS_OBD_LINK, SIG_LINK_DATA);
    write_slot(baro, 101);
    write_slot(map, 201);
    write_slot(spark, -12);
    write_slot(stft, 3);
    write_slot(ltft, -3);
    write_slot(SIG_OBD_RPM, 3500);
    write_slot(SIG_OBD_INTAKE_TEMP, 42);
    ms += 2499;
    d = tt_perf_read();
    assert(d.boost == 100 && d.spark == -12 && d.rpm == 3500);
    ++ms;
    d = tt_perf_read();
    assert(d.boost == TT_PERF_NA && d.map == TT_PERF_NA && d.baro == 101);
    assert(d.spark == TT_PERF_NA && d.rpm == TT_PERF_NA);
    assert(d.stft == 3 && d.ltft == -3 && d.iat == 42);
    ms += 2500;
    d = tt_perf_read();
    assert(d.stft == TT_PERF_NA && d.iat == TT_PERF_NA && d.ltft == -3);
    ms += 3000;
    write_slot(map, 182);
    d = tt_perf_read();
    assert(d.boost == 81 && d.ltft == TT_PERF_NA);
    ms += 7000;
    write_slot(map, 180);
    d = tt_perf_read();
    assert(d.map == 180 && d.baro == TT_PERF_NA && d.boost == TT_PERF_NA);

    signal_store_veh_clear();
    write_slot(add("veh.unrelated"), 150);
    check_empty();
    puts("PASS: CHHC units, signed pressure, clipping, missing fields, link loss, freshness and clock wrap");
    return 0;
}
