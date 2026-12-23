// Authenticated app-only OTA. A fresh challenge binds one owner signature to one
// connection, operation, length and whole-image SHA-256. No CAN commands here.
#include "update.h"
#include "owner_key.h"
#include <string.h>
#include "esp_image_format.h"
#include "esp_ota_ops.h"
#include "esp_random.h"
#include "esp_system.h"
#include "esp_timer.h"
#include "mbedtls/pk.h"
#include "mbedtls/sha256.h"

#define UUID_BYTES 0x7c,0x8a,0x00,0x07,0x2a,0xdb,0x91,0x9c,0x04,0x48,0x7e,0xd7
const ble_uuid128_t update_svc = BLE_UUID128_INIT(UUID_BYTES,0x20,0x4b,0x33,0x6b);
const ble_uuid128_t update_chr = BLE_UUID128_INIT(UUID_BYTES,0x21,0x4b,0x33,0x6b);

enum { IDLE, RECEIVING, VERIFIED_TEST, REBOOTING, FAILED };
enum { TEST = 1, INSTALL, DATA, FINISH, ABORT_TRANSFER };
enum { MANIFEST_LEN = 37, MAX_PACKET = 237 };
static const uint8_t domain[] = "TT8S-BLE-OTA-1";
static const esp_partition_t *target;
static esp_ota_handle_t handle;
static esp_timer_handle_t reboot_timer;
static bool writing, challenge_ready;
static uint8_t state, slot, other_is_vendor;
static uint32_t accepted, expected;
static uint8_t nonce[16], expected_hash[32], running_hash[32];
static mbedtls_sha256_context hash;

static void restart(void *unused) { esp_restart(); }

static bool app_hash(const esp_partition_t *part, uint8_t out[32], uint32_t size) {
    esp_partition_pos_t pos = { .offset = part->address, .size = part->size };
    esp_image_metadata_t meta = {0};
    if (esp_image_get_metadata(&pos, &meta) != ESP_OK || !meta.image.hash_appended ||
        !meta.image_len || meta.image_len > pos.size || (size && size != meta.image_len)) return false;
    static uint8_t buffer[2048];
    mbedtls_sha256_context ctx;
    mbedtls_sha256_init(&ctx);
    bool ok = mbedtls_sha256_starts(&ctx, 0) == 0;
    for (uint32_t off = 0; ok && off < meta.image_len; off += sizeof(buffer)) {
        uint32_t len = meta.image_len - off;
        if (len > sizeof(buffer)) len = sizeof(buffer);
        ok = esp_partition_read(part, off, buffer, len) == ESP_OK &&
             !mbedtls_sha256_update(&ctx, buffer, len);
    }
    ok = ok && !mbedtls_sha256_finish(&ctx, out);
    mbedtls_sha256_free(&ctx);
    return ok;
}

static bool tt_app(const esp_partition_t *part) {
    esp_app_desc_t desc;
    return esp_ota_get_partition_description(part, &desc) == ESP_OK &&
           !strncmp(desc.project_name, "tt8s_ble", sizeof(desc.project_name));
}

void update_init(void) {
    const esp_partition_t *run = esp_ota_get_running_partition();
    const esp_partition_t *next = esp_ota_get_next_update_partition(NULL);
    const esp_timer_create_args_t t = { .callback = restart, .name = "ota_reboot" };
    // Fail closed if the actual boot layout differs. Leave the normal gauge usable.
    if (!run || !next || next == run || run->size != 0x140000 || next->size != run->size ||
        !((run->address == 0x10000 && next->address == 0x150000) ||
          (run->address == 0x150000 && next->address == 0x10000)) ||
        !tt_app(run) || !app_hash(run, running_hash, 0) ||
        esp_timer_create(&t, &reboot_timer) != ESP_OK) return;
    slot = run->address == 0x150000;
    other_is_vendor = !tt_app(next);
    target = next;
}

static void reset(uint8_t new_state) {
    if (writing) esp_ota_abort(handle);
    writing = false;
    mbedtls_sha256_free(&hash);
    accepted = expected = 0;
    challenge_ready = false;
    state = new_state;
}

void update_disconnected(void) { if (state != REBOOTING) reset(IDLE); }
bool update_busy(void) { return state == RECEIVING || state == REBOOTING; }

static int fail(int err) {
    reset(FAILED);
    return err;
}

static bool signed_request(const uint8_t *p, size_t n) {
    // DER SubjectPublicKeyInfo for an uncompressed prime256v1 public point.
    static const uint8_t prefix[] = {
        0x30,0x59,0x30,0x13,0x06,0x07,0x2A,0x86,0x48,0xCE,0x3D,0x02,0x01,
        0x06,0x08,0x2A,0x86,0x48,0xCE,0x3D,0x03,0x01,0x07,0x03,0x42,0x00
    };
    uint8_t key[sizeof(prefix) + sizeof(owner_pubkey)];
    memcpy(key, prefix, sizeof(prefix));
    memcpy(key + sizeof(prefix), owner_pubkey, sizeof(owner_pubkey));
    uint8_t msg[sizeof(domain)-1 + sizeof(nonce) + MANIFEST_LEN], digest[32];
    memcpy(msg, domain, sizeof(domain)-1);
    memcpy(msg + sizeof(domain)-1, nonce, sizeof(nonce));
    memcpy(msg + sizeof(msg)-MANIFEST_LEN, p, MANIFEST_LEN);
    mbedtls_pk_context pub;
    mbedtls_pk_init(&pub);
    bool ok = !mbedtls_sha256(msg, sizeof(msg), digest, 0) &&
              !mbedtls_pk_parse_public_key(&pub, key, sizeof(key)) &&
              !mbedtls_pk_verify(&pub, MBEDTLS_MD_SHA256, digest, sizeof(digest),
                                 p + MANIFEST_LEN, n - MANIFEST_LEN);
    mbedtls_pk_free(&pub);
    return ok;
}

static int begin(const uint8_t *p, size_t n) {
    if (!challenge_ready || n <= MANIFEST_LEN || n > MANIFEST_LEN + 72 ||
        !signed_request(p, n)) return fail(BLE_ATT_ERR_INSUFFICIENT_AUTHOR);
    challenge_ready = false;
    memcpy(&expected, p + 1, 4);
    if (expected < 4096 || expected > target->size) return fail(BLE_ATT_ERR_INVALID_ATTR_VALUE_LEN);
    memcpy(expected_hash, p + 5, 32);
    accepted = 0;
    mbedtls_sha256_init(&hash);
    if (mbedtls_sha256_starts(&hash, 0)) return fail(BLE_ATT_ERR_UNLIKELY);
    if (p[0] == INSTALL) {
        if (esp_ota_begin(target, OTA_WITH_SEQUENTIAL_WRITES, &handle) != ESP_OK)
            return fail(BLE_ATT_ERR_UNLIKELY);
        writing = true;
    }
    state = RECEIVING;
    return 0;
}

static int finish(void) {
    uint8_t digest[32];
    if (accepted != expected || mbedtls_sha256_finish(&hash, digest) ||
        memcmp(digest, expected_hash, 32)) return fail(BLE_ATT_ERR_UNLIKELY);
    mbedtls_sha256_free(&hash);
    if (!writing) {
        state = VERIFIED_TEST;
        return 0;
    }
    writing = false; // esp_ota_end consumes the handle on both success and error.
    if (esp_ota_end(handle) != ESP_OK || !tt_app(target) ||
        !app_hash(target, digest, expected) || memcmp(digest, expected_hash, 32) ||
        esp_ota_set_boot_partition(target) != ESP_OK) return fail(BLE_ATT_ERR_UNLIKELY);
    state = REBOOTING;
    if (esp_timer_start_once(reboot_timer, 1500000) != ESP_OK) esp_restart();
    return 0;
}

int update_access(uint16_t conn, uint16_t attr, struct ble_gatt_access_ctxt *ctx, void *arg) {
    if (!target) return BLE_ATT_ERR_UNLIKELY;
    if (ctx->op == BLE_GATT_ACCESS_OP_READ_CHR) {
        uint8_t status[60] = {1, state, slot, other_is_vendor | (diagnostics_busy() ? 2 : 0)};
        if (!challenge_ready && !update_busy()) {
            esp_fill_random(nonce, sizeof(nonce)); // BLE radio active
            challenge_ready = true;
        }
        memcpy(status + 4, &accepted, 4);
        memcpy(status + 8, &target->size, 4);
        memcpy(status + 12, nonce, 16);
        memcpy(status + 28, running_hash, 32);
        return os_mbuf_append(ctx->om, status, sizeof(status)) ? BLE_ATT_ERR_INSUFFICIENT_RES : 0;
    }
    if (ctx->op != BLE_GATT_ACCESS_OP_WRITE_CHR || state == REBOOTING || diagnostics_busy())
        return BLE_ATT_ERR_WRITE_NOT_PERMITTED;
    uint8_t p[MAX_PACKET];
    uint16_t n;
    if (ble_hs_mbuf_to_flat(ctx->om, p, sizeof(p), &n) || !n)
        return fail(BLE_ATT_ERR_INVALID_ATTR_VALUE_LEN);
    if (p[0] == ABORT_TRANSFER && n == 1) { reset(IDLE); return 0; }
    if (state != RECEIVING) {
        if (p[0] == TEST || p[0] == INSTALL) return begin(p, n);
        return fail(BLE_ATT_ERR_WRITE_NOT_PERMITTED);
    }
    if (p[0] == FINISH && n == 1) return finish();
    if (p[0] != DATA || n <= 5 || n - 5u > expected - accepted || memcmp(p + 1, &accepted, 4))
        return fail(BLE_ATT_ERR_INVALID_ATTR_VALUE_LEN);
    if (mbedtls_sha256_update(&hash, p + 5, n - 5) ||
        (writing && esp_ota_write(handle, p + 5, n - 5) != ESP_OK))
        return fail(BLE_ATT_ERR_UNLIKELY);
    accepted += n - 5;
    return 0;
}
