"""Compile the reader and actual SkyGauge signal store, faking only ESP-IDF."""
from pathlib import Path
import os
import subprocess

here = Path(__file__).resolve().parent
gauge = here.parents[1]
out = gauge / "build" / "performance-data"
main = gauge / "vendor" / "skygauge" / "main"
store = main / "app_obd_dsp"
zig = gauge / ".venv/Lib/site-packages/ziglang/zig.exe"


def run():
    (out / "freertos").mkdir(parents=True, exist_ok=True)
    (out / "esp_timer.h").write_text("#include <stdint.h>\nint64_t esp_timer_get_time(void);\n")
    (out / "esp_heap_caps.h").write_text("""
#define MALLOC_CAP_SPIRAM 1
#define MALLOC_CAP_8BIT 2
#define heap_caps_calloc(n, size, caps) calloc(n, size)
""")
    (out / "esp_log.h").write_text("""
#define ESP_LOGW(tag, ...) ((void)(tag))
#define ESP_LOGE(tag, ...) ((void)(tag))
""")
    (out / "freertos/FreeRTOS.h").write_text("""
#include <stdio.h>
typedef int portMUX_TYPE;
#define portMUX_INITIALIZER_UNLOCKED 0
#define portENTER_CRITICAL(m) ((void)(m))
#define portEXIT_CRITICAL(m) ((void)(m))
#define strlcpy(dst, src, n) snprintf(dst, n, "%s", src)
""")
    env = dict(os.environ, TEMP=str(out), TMP=str(out), TMPDIR=str(out),
               ZIG_GLOBAL_CACHE_DIR=str(out / "zig-cache"),
               ZIG_LOCAL_CACHE_DIR=str(out / "zig-local"))
    exe = out / "test_perf_data.exe"
    subprocess.run([zig, "cc", "-std=c11", "-Wall", "-Wextra", "-Werror",
                    "-I", main, "-I", out, here / "tt_perf_data.c",
                    here / "test_perf_data.c", store / "signal_store.c",
                    store / "signal_registry.c", "-o", exe],
                   check=True, cwd=out, env=env)
    subprocess.run([exe], check=True, cwd=out)


if __name__ == "__main__":
    run()
