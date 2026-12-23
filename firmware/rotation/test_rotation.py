"""Compile the actual rotation code with a host NVS and LVGL stub."""
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

here = Path(__file__).resolve().parent
zig = here.parents[1] / ".venv/Lib/site-packages/ziglang/zig.exe"

with TemporaryDirectory() as tmp:
    test = Path(tmp)
    for subdir in ("bsp_obd_dsp", "app_obd_dsp", "media"):
        (test / subdir).mkdir()
    (test / "bsp_obd_dsp/nvs_app.h").write_text(r'''
#undef NDEBUG
#include <assert.h>
#include <string.h>
#define ESP_OK 0
static uint32_t stored = UINT32_MAX;
static int writes, waits;
static bool fail, fullscreen;
static uint32_t nvs_app_get_u32(const char *ns, const char *key, uint32_t fallback) {
    assert(!strcmp(ns, "display") && !strcmp(key, "rotation"));
    return stored == UINT32_MAX ? fallback : stored;
}
static int nvs_app_set_u32(const char *ns, const char *key, uint32_t angle) {
    assert(!strcmp(ns, "display") && !strcmp(key, "rotation"));
    assert(angle == 0 || angle == 180);
    if (fail) return -1;
    stored = angle;
    ++writes;
    return 0;
}
''')
    (test / "app_obd_dsp/lvgl_flush_sync.h").write_text(r'''
typedef struct { int driver; } lv_disp_t;
static lv_disp_t device = { 42 };
static lv_disp_t *lv_disp_get_default(void) { return &device; }
static void lvgl_flush_wait_cb(int driver) { assert(driver == 42); ++waits; }
''')
    (test / "media/video_player_internal.h").write_text(
        "static bool video_player_fullscreen_active(void) { return fullscreen; }\n")
    src = test / "test.c"
    src.write_text(r'''
#include "tt_rotation.c"
#include <stdio.h>

static void check_strip_at(int left, int top, int width, int height, bool flip, int misalign) {
    _Alignas(4) static uint16_t storage[360*20+3];
    uint16_t *data = storage+misalign;
    int n = width * height;
    assert(n <= 360*20);
    data[0] = data[n+1] = 0xFFFF;
    for (int i = 0; i < n; i++) data[i+1] = i;
    int x = left, y = top;
    tt_rotation_strip(&x, &y, width, height, data+1);
    assert(data[0] == 0xFFFF && data[n+1] == 0xFFFF);
    for (int i = 0; i < n; ++i) {
        int original = data[i+1];
        int px = left + original % width, py = top + original / width;
        assert(x + i % width == (flip ? 359-px : px));
        assert(y + i / width == (flip ? 359-py : py));
    }
}

static void check_strip(int x, int y, int w, int h, bool flip) {
    check_strip_at(x, y, w, h, flip, 0);
    check_strip_at(x, y, w, h, flip, 1);
}

static void check_all(bool flip) {
    assert(tt_rotation_is_180() == flip);
    for (int y = 0; y < 360; y++) {
        for (int x = 0; x < 360; x++) {
            uint16_t a=x, b=y;
            assert(tt_rotation_touch(&a,&b));
            assert(a == (flip ? 359-x : x) && b == (flip ? 359-y : y));
        }
    }
    uint16_t a=360, b=2;
    assert(!tt_rotation_touch(&a,&b));
    a=2; b=65535;
    assert(!tt_rotation_touch(&a,&b));
    for (int h = 8; h <= 20; h += 4)
        for (int y = 0; y < 360; y += h)
            check_strip(0, y, 360, y+h > 360 ? 360-y : h, flip);
    check_strip(42, 119, 112, 6, flip);
    check_strip(1, 3, 7, 9, flip);
    check_strip(359, 359, 1, 1, flip);
}

int main(void) {
    tt_rotation_init();
    assert(stored == 180 && writes == 1);
    check_all(true);
    tt_rotation_init();
    assert(writes == 1);
    fullscreen = true;
    assert(!tt_rotation_set(false) && writes == 1 && waits == 0);
    fullscreen = false; fail = true;
    assert(!tt_rotation_set(false) && stored == 180 && tt_rotation_is_180());
    fail = false;
    assert(tt_rotation_set(false) && stored == 0);
    check_all(false);
    tt_rotation_init();
    assert(!tt_rotation_is_180() && writes == 2);
    assert(tt_rotation_set(true) && stored == 180 && waits == 3);
    tt_rotation_init();
    assert(tt_rotation_is_180() && writes == 3);
    stored = 90;
    tt_rotation_init();
    assert(tt_rotation_is_180() && stored == 180);
    puts("PASS: 259200 touch coordinates, video and LVGL strips, persistence, failure and busy paths");
}
''')
    exe = test / "test.exe"
    subprocess.run([zig, "cc", "-std=c11", "-Wall", "-Wextra", "-Werror", "-O2",
                    "-I", here, "-I", test, src, "-o", exe], check=True)
    subprocess.run([exe], check=True)
