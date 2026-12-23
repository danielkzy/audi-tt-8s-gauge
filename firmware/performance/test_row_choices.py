"""Offline staging and C tests against an isolated copy of the display rows."""
from pathlib import Path
import os
import shutil
import subprocess
import sys
import tempfile

import navigation
import row_choices


HERE = Path(__file__).resolve().parent
GAUGE = HERE.parents[1]


def check(source):
    work = GAUGE / "build/performance-selectors"
    work.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=work) as copy:
        target = Path(copy)
        ui = target / "main/export_path"
        (ui / "screens").mkdir(parents=True)
        for path in ("ui_data_plan.h", "ui_disp_item.h", "screens/ui_ScreenPageInfoCustom.c",
                     "screens/ui_ScreenPageNeedle.c", "screens/ui_ScreenPageChartConfig.c",
                     "screens/ui_ScreenPageTempCustom.c"):
            shutil.copyfile(source / "main/export_path" / path, ui / path)
        navigation.apply(source, target)
        row_choices.apply(source, target)
        raw = (ui / "ui.c").read_text(encoding="utf-8")
        row_choices.apply(source, target)
        assert raw == (ui / "ui.c").read_text(encoding="utf-8")
        assert "tt_performance_update();" in raw and raw.count("if (tt_draw_row(") == 4
        assert "if (boost_x10 == INT16_MIN)" in raw
        nvs = (target / "main/bsp_obd_dsp/nvs_storage.c").read_text(encoding="utf-8")
        assert nvs.count("tt_row_selectable(") == nvs.count("ui_disp_item_is_selectable(") == 2
        assert "NVS_BOOT_PERFORMANCE" in nvs
        for name in ("Needle", "ChartConfig"):
            text = (ui / f"screens/ui_ScreenPage{name}.c").read_text(encoding="utf-8")
            assert "vp_manager_has_signal(SIG_OBD_BOOST) || tt_relative" in text
            assert "veh.map_kpa" in text and "veh.baro_kpa" in text
        for name in ("Temp", "Info"):
            text = (ui / f"screens/ui_ScreenPage{name}Custom.c").read_text(encoding="utf-8")
            assert r'"AFR\nMAP\nBARO\nSPARK\nSTFT\nLTFT";' in text
            assert "TT_ROW_MAP, TT_ROW_BARO, TT_ROW_SPARK, TT_ROW_STFT, TT_ROW_LTFT," in text
        (ui / "lvgl.h").write_text("typedef struct lv_obj_t lv_obj_t;\n", encoding="ascii")
        (target / "test.c").write_text("""
#include <assert.h>
#include "ui_data_plan.h"
#include "tt_perf_data.h"
""" + row_choices.ROW_RENDER.split("static bool tt_draw_row")[0] + """
int main(void) {
    for (int i = 0; i <= 255; ++i) {
        assert(tt_row_selectable(i) == (i <= 16 && i != 9));
        assert(ui_disp_item_is_selectable(i) == (i <= 11 && i != 9));
        assert(tt_row_value(i, NULL) == TT_PERF_NA);
    }
    const uint8_t map[] = {12, 13, 14, 15, 16, DISP_ITEM_BOOST, DISP_ITEM_AFR, 255};
    assert(ui_data_mask_for_map(map, sizeof(map)) == ((1u << SIG_OBD_BOOST) | (1u << SIG_OBD_AFR)));
    tt_perf_data_t d = {.map=35, .baro=100, .boost=-65, .spark=-9, .stft=-3, .ltft=0};
    assert(tt_row_value(TT_ROW_MAP, &d) == 35 && tt_row_value(TT_ROW_BARO, &d) == 100);
    assert(tt_row_value(TT_ROW_SPARK, &d) == -9 && tt_row_value(TT_ROW_STFT, &d) == -3);
    assert(tt_row_value(TT_ROW_LTFT, &d) == 0);
    assert(tt_row_boost_x10(&d) == -7);
    d.map = 165; d.boost = 65;
    assert(tt_row_boost_x10(&d) == 7);
    d.boost = TT_PERF_NA;
    assert(tt_row_boost_x10(&d) == INT16_MIN);
    d.map = 255; d.boost = 155;
    assert(tt_row_boost_x10(&d) == INT16_MIN);
}
""", encoding="utf-8")
        zig = GAUGE / ".venv/Lib/site-packages/ziglang/zig.exe"
        exe = target / "rows.exe"
        subprocess.run([zig, "cc", "-std=c11", "-Wall", "-Werror", "-I", ui,
                        "-I", HERE, "-I", source / "main", "test.c", "-o", exe],
                       cwd=target, check=True)
        subprocess.run([exe], cwd=target, check=True)
    print("Row choices passed: navigation, selectors, 256 IDs, demand masks and signed values.")


if __name__ == "__main__":
    check(Path(sys.argv[1]) if len(sys.argv) > 1 else Path(os.environ["LOCALAPPDATA"]) / "TT8S/s3-rotation")
