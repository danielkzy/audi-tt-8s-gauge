"""Stage the TT row selectors on an isolated R1a tree, after navigation edits."""
from pathlib import Path


ROW_IDS = """
// TEMP and INFO persist these row IDs in their own existing uint8_t maps.
// Never pass them to the chart, needle, alarm or standard display tables.
enum {
    TT_ROW_MAP = 12, TT_ROW_BARO = 13, TT_ROW_SPARK = 14,
    TT_ROW_STFT = 15, TT_ROW_LTFT = 16
};

static inline bool tt_row_extra(uint8_t id)
{
    return id >= TT_ROW_MAP && id <= TT_ROW_LTFT;
}

static inline bool tt_row_selectable(uint8_t id)
{
    return ui_disp_item_is_selectable(id) || tt_row_extra(id);
}
"""


ROW_RENDER = """
// TT pressures arrive in signed kPa. All stock BOOST consumers, including
// threshold comparisons and the needle, use tenths of a bar. Round symmetrically.
static int16_t tt_row_boost_x10(const tt_perf_data_t *data)
{
    if (!data || data->boost == TT_PERF_NA || data->map <= 0 || data->map >= 255 ||
        data->baro <= 0 || data->baro >= 255 || data->boost != data->map - data->baro)
        return INT16_MIN;
    return (int16_t)((data->boost + (data->boost < 0 ? -5 : 5)) / 10);
}

static int32_t tt_row_value(uint8_t id, const tt_perf_data_t *data)
{
    if (!data) return TT_PERF_NA;
    switch (id) {
    case TT_ROW_MAP:   return data->map;
    case TT_ROW_BARO:  return data->baro;
    case TT_ROW_SPARK: return data->spark;
    case TT_ROW_STFT:  return data->stft;
    case TT_ROW_LTFT:  return data->ltft;
    default:           return TT_PERF_NA;
    }
}

static bool tt_draw_row(uint8_t id, uint8_t *last, const tt_perf_data_t *data,
                        lv_obj_t *label, lv_obj_t *name, lv_obj_t *unit, lv_obj_t *dot)
{
    if (!tt_row_extra(id)) return false;
    static const disp_item_meta_t rows[] = {
        {"MAP", "kPa", 0x44CCFF}, {"BARO", "kPa", 0xAACCFF},
        {"SPARK", "deg", 0xFFD166}, {"STFT", "%", 0x44FF88}, {"LTFT", "%", 0xFF8844}
    };
    _Static_assert(sizeof(rows) / sizeof(rows[0]) == TT_ROW_LTFT - TT_ROW_MAP + 1,
                   "TT row metadata mismatch");
    const disp_item_meta_t *meta = &rows[id - TT_ROW_MAP];
    // Page objects may be recreated even though the selection is unchanged.
    if (*last != id || strcmp(lv_label_get_text(name), meta->name)) {
        *last = id;
        lv_color_t color = lv_color_hex(meta->color);
        lv_label_set_text(name, meta->name);
        lv_label_set_text(unit, meta->unit);
        lv_obj_set_style_text_color(name, color, LV_PART_MAIN);
        lv_obj_set_style_text_color(label, lv_color_hex(0xFFFFFF), LV_PART_MAIN);
        if (dot) lv_obj_set_style_bg_color(dot, color, LV_PART_MAIN);
        // Reuse the default integer layout, without alarm indices or smoothing.
        ui_metric_value_layout(label, DISP_ITEM_CLT, dot != NULL);
    }
    int32_t value = tt_row_value(id, data);
    disp_item_set_text(label, DISP_ITEM_CLT, value, value != TT_PERF_NA);
    ui_metric_value_fit(label, DISP_ITEM_CLT);
    return true;
}
"""


ROW_SNAPSHOT = """
    // Read once per frame only on the affected pages. A native boost signal
    // always wins. The new rows stay blank during sweeps or loss of signal.
    tt_perf_data_t tt_row_snapshot;
    const tt_perf_data_t *tt_rows = NULL;
    if (ble_now && !IN_SWEEP && !ui_ext_showroom_is_active() &&
        (scr == ui_ScreenPageTemp || scr == ui_ScreenPageInfo ||
         (scr == ui_ScreenPageNeedle && needle_source == DISP_ITEM_BOOST) ||
         (scr == ui_ScreenPageOilPressure && user_cfg.chart_source_idx == DISP_ITEM_BOOST)) &&
        strncmp(vp_manager_active_id(), "custom.tt8s.", sizeof("custom.tt8s.") - 1) == 0) {
        tt_row_snapshot = tt_perf_read();
        tt_rows = &tt_row_snapshot;
        if (boost_x10 == INT16_MIN) boost_x10 = tt_row_boost_x10(tt_rows);
    }
"""


def _replace(text, old, new, count=1):
    if text.count(new) == count:
        return text
    if text.count(old) != count:
        raise ValueError("Unexpected R1a row selector source near " + repr(old))
    return text.replace(old, new)


def apply(source: Path, target: Path):
    if source.resolve() == target.resolve():
        raise ValueError("Use a separate display build tree")
    root = target / "main"
    ui = root / "export_path"
    updates = {}

    def edit(path, old, new, count=1):
        if path not in updates:
            if not path.resolve().is_relative_to(root.resolve()) or path.samefile(source / path.relative_to(target)):
                raise ValueError("Expected independent staged files")
            updates[path] = path.read_text(encoding="utf-8")
        updates[path] = _replace(updates[path], old, new, count)

    marker = "// Dynamic engine inputs"
    edit(ui / "ui_disp_item.h", marker, ROW_IDS + "\n" + marker)
    edit(ui / "ui_data_plan.h", "// The Temp/Info/Chart pages historically wrap persisted indices modulo COUNT.",
         "// Additional TEMP/INFO rows use veh.* signals. Do not alias them onto OBD slots.")
    edit(ui / "ui_data_plan.h", "ui_data_mask_for_item(map[i] % DISP_ITEM_COUNT)",
         "ui_data_mask_for_item(map[i])")

    main = ui / "ui.c"
    edit(main, '#include "ui_metric_layout.h"', '#include "ui_metric_layout.h"\n#include "tt_perf_data.h"')
    marker = "static uint32_t ui_refresh_period_ms_for_screen("
    edit(main, marker, ROW_RENDER + "\n" + marker)
    marker = " /*Needle page (configurable data source, sweeps along during gauge sweep)*/"
    edit(main, marker, ROW_SNAPSHOT + "\n" + marker)
    for page in ("ChartConfig", "Needle"):
        edit(ui / "screens" / f"ui_ScreenPage{page}.c",
             "if (vp_manager_has_signal(SIG_OBD_BOOST)) {",
             """const vp_profile_t *profile = vp_manager_active();
    bool tt_relative = strncmp(profile->id, "custom.tt8s.", sizeof("custom.tt8s.") - 1) == 0 &&
                       vp_profile_find_signal(profile, "veh.map_kpa") >= 0 &&
                       vp_profile_find_signal(profile, "veh.baro_kpa") >= 0;
    if (vp_manager_has_signal(SIG_OBD_BOOST) || tt_relative) {""")
    for title in ("Temp", "Info"):
        key = title.lower()
        custom = ui / "screens" / f"ui_ScreenPage{title}Custom.c"
        edit(custom, "DISP_ITEM_BOOST, DISP_ITEM_AFR,", """DISP_ITEM_BOOST, DISP_ITEM_AFR,
    TT_ROW_MAP, TT_ROW_BARO, TT_ROW_SPARK, TT_ROW_STFT, TT_ROW_LTFT,""")
        edit(custom, '"AFR";', r'"AFR\nMAP\nBARO\nSPARK\nSTFT\nLTFT";')
        edit(custom, "ui_disp_item_is_selectable(item)", "tt_row_selectable(item)")
        field = f"s_cfg.{key}_display_map[i]"
        edit(root / "bsp_obd_dsp/nvs_storage.c", f"ui_disp_item_is_selectable({field})",
             f"tt_row_selectable({field})")
        start = f"uint8_t map_idx = user_cfg.{key}_display_map[i];"
        dot = "ui_LabelTempDot[i]" if title == "Temp" else "NULL"
        edit(main, start + "\n                disp_item_t item = (disp_item_t)(map_idx % DISP_ITEM_COUNT);",
             start + f"""
                if (tt_draw_row(map_idx, &s_last_{key}_map[i], tt_rows,
                                ui_Label{title}Value[i], ui_Label{title}Name[i],
                                ui_Label{title}Unit[i], {dot})) continue;
                if (!ui_disp_item_is_selectable(map_idx)) continue;
                disp_item_t item = (disp_item_t)map_idx;""", 2)

    for path, content in updates.items():
        if path.read_text(encoding="utf-8") != content:
            path.write_text(content, encoding="utf-8", newline="\n")
