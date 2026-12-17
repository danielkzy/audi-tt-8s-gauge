/* Compile and exercise the actual SkyGauge profile engine on a host PC. */
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "vp_profile.h"

static void *reserve(void *ctx, size_t size) { (void)ctx; return malloc(size); }
static void release(void *ctx, void *p) { (void)ctx; free(p); }

typedef struct {
    const char *key;
    unsigned pid, len;
    uint8_t input[2];
    float answer;
} sample;

static const sample vectors[] = {
    {"obd.rpm",              0x0C, 2, {0x31,0x20}, 3144},
    {"obd.coolant_temp",     0x05, 1, {0x82}, 90},
    {"obd.oil_temp",         0x5C, 1, {0x8D}, 101},
    {"obd.intake_temp",      0x0F, 1, {0x48}, 32},
    {"obd.speed",            0x0D, 1, {0x64}, 100},
    {"obd.throttle",         0x11, 1, {0x33}, 20},
    {"obd.load",             0x04, 1, {0xCC}, 80},
    {"obd.battery_voltage",  0x42, 2, {0x36,0xB0}, 14000},
    {"veh.map_kpa",          0x0B, 1, {0xA0}, 160},
    {"veh.baro_kpa",         0x33, 1, {0x65}, 101},
    {"veh.spark_deg",        0x0E, 1, {0x79}, -3.5},
    {"veh.stft_b1",          0x06, 1, {0x88}, 6.25},
    {"veh.ltft_b1",          0x07, 1, {0x7C}, -3.125},
};

static int check(const char *path) {
    char buf[VP_MAX_JSON_BYTES + 1];
    FILE *file = fopen(path, "rb");
    if (!file) { perror(path); return 1; }
    size_t n = fread(buf, 1, sizeof buf, file);
    fclose(file);
    if (!n || n == sizeof buf) return 1;
    vp_issues_t issues;
    vp_issue_t msgs[32];
    vp_issues_init(&issues, msgs, 32);
    vp_allocator_t mem = {reserve, release, NULL};
    vp_profile_t *p = NULL;
    vp_compile_err_t rc = vp_compile_json(buf, n, vp_validate_default_cfg(), &mem, &p, &issues);
    for (size_t i=0; i<issues.count; i++)
        fprintf(stderr, "%s %s %s\n", msgs[i].code, msgs[i].path, msgs[i].msg);
    if (rc || !p || issues.n_warnings || !vp_profile_check(p, p->total_size)) {
        fprintf(stderr, "Profile rejected: %s (rc %d)\n", path, rc);
        if (p) vp_profile_free(p, &mem);
        return 1;
    }
    int fail = 0;
    unsigned count = 0;
    for (size_t i=0; i<sizeof vectors / sizeof vectors[0]; i++) {
        const sample *v = vectors+i;
        int idx = vp_profile_find_signal(p, v->key);
        if (idx < 0) continue;
        count++;
        uint16_t si = vp_profile_signals(p)[idx].src_first;
        const vp_request_t *r = vp_profile_requests(p)+vp_profile_sources(p)[si].ref;
        float readout = NAN;
        if (r->tx_len != 2 || r->tx[0]!=1 || r->tx[1]!=v->pid || r->hdr!=0x7E0 ||
            vp_profile_eval_source(p, si, v->input, v->len, &readout) ||
            !isfinite(readout) || fabsf(readout-v->answer)>0.001f) {
            fprintf(stderr, "%s failed, got %f expected %f\n", v->key, readout, v->answer);
            fail = 1;
        }
    }
    unsigned expected = !strcmp(p->id, "custom.tt8s.first") ? 2 : sizeof vectors / sizeof vectors[0];
    if (!strcmp(p->id, "custom.tt8s.matched")) {
        expected = count;
        if (vp_profile_find_signal(p, "obd.rpm") < 0 || vp_profile_find_signal(p, "obd.coolant_temp") < 0)
            fail = 1;
    }
    if (p->n_req != expected || count != expected || p->n_sig != expected) fail = 1;
    printf("%s: %u requests, %u tested, %u bytes, %s\n", p->name, p->n_req, count,
           (unsigned)p->total_size, fail ? "FAIL" : "PASS");
    vp_profile_free(p, &mem);
    return fail;
}

int main(int argc, char **argv) {
    int status = argc < 2;
    for (int i=1; i<argc; i++) status |= check(argv[i]);
    return status;
}
