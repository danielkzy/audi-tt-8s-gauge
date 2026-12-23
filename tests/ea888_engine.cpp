// Exercise the real S3 profile engine and C3 command and CAN handlers offline.
// Only time, the ECU, the physical transport and signal-store callbacks are fake.
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "driver/twai.h"
#include "elm.h"
#include "can_transport.h"
#include "vp_engine.h"
#include "app_obd_dsp/signal_store.h"

int supply_pin_millivolts() { return 1300; }
namespace {
const char *pending;
bool supported;
bool missingOil;
unsigned attempted, registered;
const char *names[SIG_SLOT_COUNT];
unsigned samples[SIG_SLOT_COUNT];

uint32_t now(void *) { return static_cast<uint32_t>(nowUs / 1000); }
int registerChannel(void *, const char *name, int32_t, int32_t, uint32_t) {
    assert(registered < SIG_VEH_MAX);
    const int slot = SIG_VEH_BASE + registered++;
    names[slot] = name;
    return slot;
}
void storeSample(void *, int slot, int32_t value) {
    assert(slot >= 0 && slot < SIG_SLOT_COUNT);
    ++samples[slot];
    if (slot < SIG_VEH_BASE) return;
    if (!strcmp(names[slot], "veh.turbo_rpm")) assert(supported && value == 200000);
    if (!strcmp(names[slot], "veh.charge_air_c")) assert(supported && value == 48);
    if (!strcmp(names[slot], "veh.egt_c")) assert(supported && value == 508);
}

bool sendCommand(void *, const char *cmd) {
    assert(!pending);
    fake::hasResponse = false;
    auto &r = fake::response;
    r = {};
    r.identifier = 0x7E8;
    r.data_length_code = 8;
    if (!strncmp(cmd, "01", 2)) {
        const uint8_t pid = strtoul(cmd + 2, nullptr, 16);
        const size_t n = enginePidLength(pid);
        assert(n > 0);
        r.data[0] = n + 2;
        r.data[1] = 0x41;
        r.data[2] = pid;
        memset(r.data + 3, 0x55, n);
        if (pid == 0x0C) r.data[3] = 0x12;
        if (pid == 0x42) r.data[3] = 0x33;
        fake::hasResponse = !(missingOil && pid == 0x5C);
    } else if (!strncmp(cmd, "22", 2)) {
        ++attempted;
        assert(!strcmp(cmd, "221040") || !strcmp(cmd, "221041") || !strcmp(cmd, "2210BC"));
        const uint16_t did = strtoul(cmd + 2, nullptr, 16);
        const uint16_t word = did == 0x1040 ? 0x8000 : did == 0x1041 ? 0xC000 : 12500;
        r.data[0] = 5;
        r.data[1] = 0x62;
        r.data[2] = did >> 8;
        r.data[3] = did & 255;
        r.data[4] = word >> 8;
        r.data[5] = word & 255;
        fake::hasResponse = supported;
    } else assert(!strncmp(cmd, "AT", 2));
    for (; *cmd; ++cmd) assert(!elm_byte(*cmd));
    pending = elm_byte('\r');
    assert(pending && *pending != '?');
    return true;
}

void run(const char *path, int expected, bool withDids, bool noOil = false) {
    elm_disconnect();
    supported = withDids;
    missingOil = noOil;
    registered = attempted = 0;
    memset(samples, 0, sizeof samples);
    FILE *file = fopen(path, "rb");
    assert(file);
    char data[VP_MAX_JSON_BYTES + 1];
    const size_t len = fread(data, 1, sizeof(data), file);
    fclose(file);
    vp_profile_t *p = nullptr;
    vp_allocator_t allocator = {
        [](void *, size_t n) { return malloc(n); },
        [](void *, void *ptr) { free(ptr); }, nullptr
    };
    vp_issues_t issues = {};
    assert(vp_compile_json(data, len, vp_validate_default_cfg(), &allocator, &p, &issues) == VP_COMPILE_OK);
    assert(!issues.n_errors && !issues.n_warnings && vp_profile_check(p, p->total_size));
    assert(p->proto == 6 && p->hdr == 0x7E0 && p->gap_ms == 60);
    vp_engine_sink_t sink = {};
    sink.send = sendCommand;
    sink.now_ms = now;
    sink.set_signal = storeSample;
    sink.set_speed_kmh = [](void *, uint8_t speed) { storeSample(nullptr, SIG_OBD_SPEED, speed); };
    sink.invalidate = [](void *, int) {};
    sink.on_link = [](void *, uint8_t) {};
    sink.veh_register = registerChannel;
    vp_engine_cfg_t config = {};
    config.responsive_polling = true;
    vp_engine_t *engine = vp_engine_create(p, &sink, &config, &allocator);
    assert(engine);
    vp_engine_link_up(engine);
    if (missingOil) {
        // R1a TEMP page with OIL, IAT and CLT selected. RPM is always requested.
        vp_engine_set_obd_demand_mask(engine, (1u << SIG_OBD_RPM) | (1u << SIG_OBD_OIL_TEMP) |
            (1u << SIG_OBD_INTAKE_TEMP) | (1u << SIG_OBD_COOLANT_TEMP));
    }
    const auto start = now(nullptr);
    while (now(nullptr) - start < 30000) {
        unsigned delay = vp_engine_run(engine);
        if (pending) {
            nowUs += 6000;
            vp_engine_on_rx(engine, reinterpret_cast<const uint8_t *>(pending), strlen(pending));
            pending = nullptr;
        } else nowUs += (delay ? delay : 1) * 1000;
    }
    vp_engine_stats_t stats = {};
    vp_engine_get_stats(engine, &stats);
    assert(stats.link == SIG_LINK_DATA && !stats.heals && !stats.timeouts);
    int count = 0;
    for (unsigned n : samples) if (n >= 2) ++count;
    assert(count == expected && samples[SIG_OBD_RPM] && samples[SIG_OBD_COOLANT_TEMP]);
    assert(p->n_sig == 16 ? attempted >= 6 : !attempted);
    assert((stats.rx_fail > 0) == (missingOil || (attempted && !supported)));
    if (missingOil) {
        assert(!samples[SIG_OBD_OIL_TEMP] && samples[SIG_OBD_INTAKE_TEMP] >= 2);
        assert(samples[SIG_OBD_COOLANT_TEMP] >= 2 && samples[SIG_OBD_RPM] >= 2);
    }
    printf("%s, DIDs %s%s, %d channels with repeated samples\n",
           p->id, !attempted ? "off" : supported ? "supported" : "absent",
           missingOil ? ", TEMP without oil response" : "", count);
    vp_engine_link_down(engine);
    vp_engine_destroy(engine);
    vp_profile_free(p, &allocator);
}
}
int main() {
    run("profiles/tt8s-first.vehicle.json", 2, false);
    run("profiles/tt8s-extended.vehicle.json", 13, false);
    run("profiles/tt8s-extended.vehicle.json", 8, false, true);  // RPM, IAT, CLT and five veh.* signals
    run("profiles/tt8s-ea888.vehicle.json", 16, true);
    run("profiles/tt8s-ea888.vehicle.json", 13, false);
    elm_disconnect();
}
