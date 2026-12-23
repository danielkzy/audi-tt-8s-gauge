#include "tt_rotation.h"
#include <stdatomic.h>
#include "bsp_obd_dsp/nvs_app.h"
#include "media/video_player_internal.h"
#include "app_obd_dsp/lvgl_flush_sync.h"

/* Shared with the video worker and USB status reader. The only writer after
 * startup is the settings callback running under LVGL's existing lock. */
static atomic_bool rotated;

bool tt_rotation_is_180(void)
{
    return atomic_load(&rotated);
}

uint32_t tt_rotation_saved_degrees(void)
{
    return nvs_app_get_u32("display", "rotation", UINT32_MAX);
}

static bool save_rotation(uint32_t angle)
{
    return nvs_app_set_u32("display", "rotation", angle) == ESP_OK &&
           tt_rotation_saved_degrees() == angle;
}

void tt_rotation_init(void)
{
    uint32_t angle = tt_rotation_saved_degrees();
    if (angle != 0 && angle != 180) {
        angle = 180;  /* USB-C at the bottom on this unit */
        save_rotation(angle);
    }
    atomic_store(&rotated, angle == 180);
}

bool tt_rotation_set(bool enable)
{
    lv_disp_t *disp = lv_disp_get_default();
    if (!disp || video_player_fullscreen_active()) return false;
    lvgl_flush_wait_cb(disp->driver);
    if (!save_rotation(enable ? 180 : 0)) return false;
    atomic_store(&rotated, enable);
    return true;
}
