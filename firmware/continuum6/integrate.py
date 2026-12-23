"""Apply the Continuum 06 display changes to an isolated copy of TT8S U1."""
from pathlib import Path
import os,sys
stage = Path(os.environ['LOCALAPPDATA'])/'TT8S/s3-continuum6'
base = stage.with_name('s3-oemplus')
out = {}
def read(rel):
    global text,path
    path='main/'+rel
    text=(base/path).read_text(encoding='utf-8')
def rep(before,after,count=1):
    global text
    if text.count(before)!=count:raise ValueError((path,before[:60],text.count(before)))
    text=text.replace(before,after)
def save():
    out[path]=text

read('CMakeLists.txt')
rep('1933b81d-U1','1933b81d-U1-C06a')
save()
out['version.txt']='1933b81d-U1-C06a\n'
out['main/media/tt_continuum.h']=Path(__file__).with_name('tt_continuum.h').read_text(encoding='ascii')
read('media/boot_video.h')
rep('BOOT_VIDEO_SRC_SD_LEGACY,','BOOT_VIDEO_SRC_SD_LEGACY,\n    BOOT_VIDEO_SRC_FLASH_OBV,')
rep('   1. Shared SD','   0. TT8S Continuum 06 in bootmedia\n *   1. Shared SD')
save()
read('media/boot_video.c')
rep('#include "media/boot_video.h"','#include "media/boot_video.h"\n#include "media/tt_continuum.h"')
rep('    obv1_info_t info;\n    if (sd && sd_card_exists(SD_BOOT_OBV)) {','''    obv1_info_t info;
    const esp_partition_t *part = tt06_part();
    uint32_t hdr[OBV1_HEADER_SIZE / 4];
    if (part && esp_partition_read(part, 0, hdr, sizeof(hdr)) == ESP_OK &&
        obv1_parse_header((const uint8_t *)hdr, sizeof(hdr), TT06_SIZE, 0, &info) == OBV1_OK &&
        info.version == OBV2_VERSION && info.width == 360 && info.height == 360 &&
        info.duration_ms == TT06_MS && info.frame_count == TT06_FRAMES && !info.flags) {
        /* The reader checks the entire file CRC before exposing any frame. */
        strlcpy(bv->obv_path, TT06_MEDIA_NAME, sizeof(bv->obv_path));
        bv->src = BOOT_VIDEO_SRC_FLASH_OBV;
        bv->duration_ms = info.duration_ms;
        bv->timed = true;
        if (out_src) *out_src = bv->src;
        return true;
    }
    if (sd && sd_card_exists(SD_BOOT_OBV)) {''')
rep('if (bv->src == BOOT_VIDEO_SRC_SD_OBV) {','if (bv->src == BOOT_VIDEO_SRC_SD_OBV || bv->src == BOOT_VIDEO_SRC_FLASH_OBV) {',2)
rep('.source = VIDEO_SRC_SD,','.source = bv->src == BOOT_VIDEO_SRC_FLASH_OBV ? VIDEO_SRC_FLASH : VIDEO_SRC_SD,')
rep('if (bv->src != BOOT_VIDEO_SRC_SD_OBV) return true;', 'if (bv->src != BOOT_VIDEO_SRC_SD_OBV && bv->src != BOOT_VIDEO_SRC_FLASH_OBV) return true;')
rep('if (!bv->timed && bv->elapsed_ms > bv->duration_ms + BV_OBV_GRACE_MS)', 'if ((!bv->timed || bv->src == BOOT_VIDEO_SRC_FLASH_OBV) &&\n            bv->elapsed_ms > bv->duration_ms + BV_OBV_GRACE_MS)')
save()
read('media/video_player.h')
rep('Retained for source compatibility; rejected','TT8S 06 only, timed fullscreen')
save()
read('media/video_player.c')
rep('#include "media/video_player.h"','''#include "media/video_player.h"
#include "media/tt_continuum.h"
#include "esp_crc.h"

atomic_uint tt06_presented;
atomic_uint tt06_elapsed_ms;
atomic_uint tt06_skipped;''')
rep('    /* config, fixed after start */','    /* config, fixed after start */\n    bool tt06;')
rep('    off_t begin;\n    size_t used, pos;', '''    off_t begin;
    size_t used, pos;
    const void *mapped;
    esp_partition_mmap_handle_t handle;''')
rep('    if (target >= f->begin', '    if (f->mapped && (target < 0 || target > (off_t)TT06_SIZE)) return false;\n    if (target >= f->begin')
rep('    size_t got = 0;\n    while (got < len) {','''    if (f->mapped) {
        if (f->pos > f->used || len > f->used - f->pos) return 0;
        memcpy(dst, (const uint8_t *)f->mapped + f->pos, len);
        f->pos += len;
        return len;
    }
    size_t got = 0;
    while (got < len) {''')
rep('''    off_t fsize = lseek(f->fd, 0, SEEK_END);
    if (fsize <= 0 || lseek(f->fd, 0, SEEK_SET) != 0) return NULL;''',
'''    off_t fsize = f->mapped ? (off_t)f->used : lseek(f->fd, 0, SEEK_END);
    if (fsize <= 0 || (!f->mapped && lseek(f->fd, 0, SEEK_SET) != 0)) return NULL;''')
rep('gate_owned && !s->quit ? open(s->path, O_RDONLY)', 'gate_owned && !s->quit && !s->tt06 ? open(s->path, O_RDONLY)')
rep('    if (file.fd < 0) ESP_LOGW(TAG, "cannot open %s", s->path);','''    if (s->tt06) {
        const esp_partition_t *p = tt06_part();
        if (p && esp_partition_mmap(p, 0, TT06_SIZE, ESP_PARTITION_MMAP_DATA,
                                   &file.mapped, &file.handle) == ESP_OK) {
            file.used = TT06_SIZE;
            if (esp_crc32_le(0, file.mapped, TT06_SIZE) == TT06_CRC)
                index = reader_open(s, &file);
        }
        if (!index) ESP_LOGW(TAG, "Continuum unavailable, returning to gauge");
    } else if (file.fd < 0) ESP_LOGW(TAG, "cannot open %s", s->path);''')
rep('    if (file.fd >= 0) close(file.fd);','    if (file.mapped) esp_partition_munmap(file.handle);\n    if (file.fd >= 0) close(file.fd);')
rep('    if (config->source != VIDEO_SRC_SD) return ESP_ERR_NOT_SUPPORTED;   /* flash = legacy, boot_video */','''    bool tt06 = config->source == VIDEO_SRC_FLASH && config->mode == VIDEO_MODE_FULLSCREEN &&
                !config->value_driven && !config->loop && !strcmp(config->path, TT06_MEDIA_NAME);
    if (config->source != VIDEO_SRC_SD && !tt06) return ESP_ERR_NOT_SUPPORTED;''')
rep('    strcpy(s->path, config->path);','''    strcpy(s->path, config->path);
    s->tt06 = tt06;
    if (tt06) {
        atomic_store(&tt06_elapsed_ms, 0);
        atomic_store(&tt06_presented, 0);
        atomic_store(&tt06_skipped, 0);
    }''')
rep('''        if (n && n + 1 < s->info.frame_count &&
            esp_timer_get_time() >= origin + time + duration) {''','''        /* This short, fixed clip can catch up when the radio and gauge start
         * together. Preserve frames across transient lateness of up to 100 ms.
         * Keep the normal skip policy for real stalls and every other asset. */
        int64_t tolerance = s->tt06 ? 100000 : 0;
        if (n && n + 1 < s->info.frame_count &&
            esp_timer_get_time() >= origin + time + duration + tolerance) {''')
rep('''        if (!n) {
            /* One-time JPEG/strip setup''','''        if (s->tt06) atomic_fetch_add(&tt06_presented, 1u);
        if (!n) {
            /* One-time JPEG/strip setup''')
rep('    if (timed_wait(s, &origin, end)) {','''    if (timed_wait(s, &origin, end)) {
        if (s->tt06) {
            if (!fs_wait_idle(s, VP_FLUSH_WAIT_MS)) { s->state = VIDEO_STATE_ERROR; return; }
            atomic_store(&tt06_skipped, s->frames_dropped);
            atomic_store(&tt06_elapsed_ms, (unsigned)((esp_timer_get_time() - origin) / 1000));
        }''')
save()
read('app_obd_dsp/device_serial_rpc.c')
rep('#include "device_serial_rpc.h"', '''#include "device_serial_rpc.h"
#include "media/tt_continuum.h"
#include "esp_ota_ops.h"
#include "bsp_obd_dsp/nvs_storage.h"''')
rep('        cJSON_AddBoolToObject(response, "ota_active", ota_wifi_server_is_active());','''        cJSON_AddBoolToObject(response, "ota_active", ota_wifi_server_is_active());
        const esp_partition_t *part = esp_ota_get_running_partition();
        esp_ota_img_states_t state;
        if (part && esp_ota_get_state_partition(part, &state) == ESP_OK) {
            cJSON_AddNumberToObject(response, "app_address", part->address);
            cJSON_AddBoolToObject(response, "app_valid", state == ESP_OTA_IMG_VALID);
        }
        cJSON_AddStringToObject(response, "display_build", OBD_GAUGE_BUILD_TAG);
        cJSON_AddNumberToObject(response, "intro", nvs_intro_enable_get());
        cJSON_AddNumberToObject(response, "continuum_ms", atomic_load(&tt06_elapsed_ms));
        cJSON_AddNumberToObject(response, "continuum_frames", atomic_load(&tt06_presented));
        cJSON_AddNumberToObject(response, "continuum_skips", atomic_load(&tt06_skipped));''')
save()
read('export_path/ui_ext.c')
rep('#include "media/boot_video.h"', '''#include "media/boot_video.h"
#include "media/tt_continuum.h"
#include "esp_ota_ops.h"''')
rep('static void boot_video_finish(boot_video_state_t state);','''static void boot_video_finish(boot_video_state_t state);
static bool tt06_trial;
static bool tt06_trial_checked;''')
rep('''    if (!s_showroom_active) {
        s_boot_video_done = true;''','''    if (!s_showroom_active) {
        /* Only change the old RACE selection after a complete trial run.
         * Respect OFF and every choice made after this OTA boots normally. */
        if (tt06_trial && state == BOOT_VIDEO_COMPLETED && atomic_load(&tt06_elapsed_ms)
            && nvs_intro_enable_get() == 1) nvs_intro_enable_set(2);
        s_boot_video_done = true;''')
rep('    bool want_video = (intro_val == 2);','''    if (!tt06_trial_checked) {
        tt06_trial_checked = true;
        const esp_partition_t *running = esp_ota_get_running_partition();
        esp_ota_img_states_t state;
        tt06_trial = intro_val == 1 && running &&
                     esp_ota_get_state_partition(running, &state) == ESP_OK &&
                     state == ESP_OTA_IMG_PENDING_VERIFY;
    }
    bool want_video = intro_val == 2 || (tt06_trial && intro_val == 1);''')
rep('    // show the Logo for 1 second first, then enter the video','    // Keep the original sync hold for multi-gauge setups only.')
rep('    if (logo_el_ms < 1000) return true;  // Logo still showing, skip','    if (logo_el_ms < 1000 && nvs_cfg_read().device_role != ESPNOW_ROLE_STANDALONE) return true;')
rep('    // Phase 1: prepare boot media from the shared SD boot directory.', '    // Phase 1: probe the local 06 asset first.')
rep('no usable SD boot media - boot animation skipped','no usable boot media - boot animation skipped')
rep('            ESP_LOGD(TAG, "Boot video started");','''            if (!s_boot_video_timer) {
                boot_video_finish(BOOT_VIDEO_FAILED);
                return false;
            }
            ESP_LOGD(TAG, "Boot video started");''')
save()

for rel,doc in [('docs/USER_GUIDE.md','**TT 8S U1-C06**：INTRO 选择 VIDEO 时，优先从显示器内置的 bootmedia 分区播放 3.2 秒的 Continuum 06。无需 SD 卡，选择 OFF 可关闭。'),
                ('docs/USER_GUIDE.en.md','**TT 8S U1-C06** plays the 3.2 second Continuum 06 from internal bootmedia when INTRO is VIDEO. No SD card is needed. Choose OFF to disable it.'),
                ('CHANGELOG.md','**TT 8S U1-C06**：仅限本机 HW3，开机优先使用已校验的内置动画。首次试播成功后，原 RACE 选项切换为 VIDEO。USB hello 显示播放结果。'),
                ('CHANGELOG.en.md','**TT 8S U1-C06** adds verified internal media playback to this HW3. A successful trial changes RACE to VIDEO. USB hello reports playback results.')]:
    t=(base/rel).read_text(encoding='utf-8')
    first,rest=t.split('\n',1)
    out[rel]=first+'\n\n'+doc+'\n'+rest

for rel,content in out.items():
    target=stage/rel
    if target.exists() and target.read_text(encoding='utf-8')!=content:
        if not (base/rel).is_file() or target.read_bytes()!=(base/rel).read_bytes():
            raise SystemExit('Check local edits in '+rel)
if '--check' not in sys.argv:
    for rel,content in out.items():
        (stage/rel).write_text(content,encoding='utf-8',newline='\n')
print('Continuum 06 overlay prepared for U1:',len(out),'files')
