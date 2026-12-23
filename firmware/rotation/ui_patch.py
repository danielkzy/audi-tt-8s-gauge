"""Add a tap-to-rotate control to the TT 8S Continuum 06 settings screen."""
from pathlib import Path


_HELPERS = r'''static const char *rotation_text(void)
{
    return tt_rotation_is_180() ? "180\xC2\xB0" : "0\xC2\xB0";
}

static void on_rotation_tap(lv_event_t *e)
{
    // LVGL can still report a short click after a swipe on a fixed button.
    lv_indev_t *input = lv_indev_get_act();
    if (input && lv_indev_get_type(input) == LV_INDEV_TYPE_POINTER &&
        lv_indev_get_gesture_dir(input) != LV_DIR_NONE) return;

    lv_obj_t *value = lv_event_get_user_data(e);
    bool ok = tt_rotation_set(!tt_rotation_is_180());
    lv_label_set_text_static(value, ok ? rotation_text() : "ERR");
    if (ok) lv_obj_invalidate(ui_ScreenPageSettings);
}

static lv_obj_t *settings_button(const char *name, lv_coord_t x, lv_coord_t width)
{
    lv_obj_t *btn = lv_btn_create(ui_ScreenPageSettings);
    lv_obj_set_size(btn, width, 34);
    lv_obj_align(btn, LV_ALIGN_CENTER, x, -44);
    lv_obj_set_style_clip_corner(btn, true, 0);
    lv_obj_set_style_bg_color(btn, lv_color_hex(0x333333), LV_PART_MAIN);
    lv_obj_set_style_bg_opa(btn, LV_OPA_COVER, LV_PART_MAIN);
    lv_obj_set_style_radius(btn, 6, LV_PART_MAIN);
    lv_obj_set_style_pad_all(btn, 2, LV_PART_MAIN);
    lv_obj_set_style_pad_column(btn, 6, LV_PART_MAIN);
    lv_obj_set_style_text_color(btn, lv_color_hex(0xFFFFFF), LV_PART_MAIN);
    lv_obj_clear_flag(btn, LV_OBJ_FLAG_GESTURE_BUBBLE);
    lv_obj_set_flex_flow(btn, LV_FLEX_FLOW_ROW);
    lv_obj_set_flex_align(btn, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
    lv_obj_t *label = lv_label_create(btn);
    lv_obj_set_style_text_font(label, &ui_font_FontTypoderSize16, LV_PART_MAIN);
    lv_label_set_text_static(label, name);
    return btn;
}

'''

_ROW = '''    // Vehicle and rotation share one row inside the circular bezel.
    lv_obj_t *vehicle = settings_button("VEHICLE", -82, 112);
    lv_obj_add_event_cb(vehicle, on_vehicle_click, LV_EVENT_CLICKED, NULL);
    lv_obj_t *rotate = settings_button("ROTATE", 62, 152);
    lv_obj_t *angle = lv_label_create(rotate);
    // The bundled Typoder fonts are ASCII only. Montserrat includes the degree sign.
    lv_obj_set_style_text_font(angle, &lv_font_montserrat_16, LV_PART_MAIN);
    lv_label_set_text_static(angle, rotation_text());
    lv_obj_add_event_cb(rotate, on_rotation_tap, LV_EVENT_SHORT_CLICKED, angle);

'''


def apply(root: Path) -> None:
    """Patch only the settings page in a fresh copy of U1-C06a."""
    path = root / "main/export_path/screens/ui_ScreenPageSettings.c"
    text = path.read_text(encoding="utf-8")
    first = "    // ====== Row 2: Vehicle profile management ======"
    after = "    // ====== Row 3: UI Theme ======"
    for anchor in (first, after, '#include "../ui.h"', "static lv_obj_t *s_btn_vehicle = NULL;\n"):
        if text.count(anchor) != 1:
            raise ValueError(f"{path}: unexpected settings source near {anchor!r}")
    start = text.index(first)
    end = text.index(after, start)
    text = text[:start] + _ROW + text[end:]
    text = text.replace('#include "../ui.h"', '#include "../ui.h"\n#include "tt_rotation.h"')
    text = text.replace("static lv_obj_t *s_btn_vehicle = NULL;\n", "")
    callback = "static void on_vehicle_click(lv_event_t *e)"
    if text.count(callback) != 1 or "s_btn_vehicle" in text:
        raise ValueError(f"{path}: unexpected vehicle button code")
    text = text.replace(callback, _HELPERS + callback)
    path.write_text(text, encoding="utf-8", newline="\n")
