#include "tt_performance.h"
#include "tt_perf_data.h"
#ifndef TT_PERF_HOST
#include "ui.h"
#include "bsp_obd_dsp/elm327_ble_client.h"
#endif
#include <stdio.h>
#include <string.h>

lv_obj_t *ui_ScreenPagePerformance;
static lv_obj_t *title, *hero, *unit, *name[4], *number[4], *bars[2];
static bool timing, moved;
static int deflection;

enum { AMBER = 0xFFB833, CYAN = 0x3CE4F5, MUTED = 0xA8B6C4,
       TRACK = 0x273440, WHITE = 0xFFFFFF, ORIGIN = 150 };

static void set_text(lv_obj_t *label, const char *str)
{
    if (strcmp(lv_label_get_text(label), str)) lv_label_set_text(label, str);
}

static lv_obj_t *caption(int x, int y, const lv_font_t *font, uint32_t color, const char *text)
{
    lv_obj_t *l = lv_label_create(ui_ScreenPagePerformance);
    lv_obj_clear_flag(l, LV_OBJ_FLAG_CLICKABLE | LV_OBJ_FLAG_SCROLLABLE);
    lv_obj_set_style_text_color(l, lv_color_hex(color), 0);
    lv_obj_set_style_text_font(l, font, 0);
    lv_label_set_text(l, text);
    lv_obj_align(l, LV_ALIGN_CENTER, x - 180, y - 180);
    return l;
}

static lv_obj_t *rule(int x, int y, int w, int h)
{
    lv_obj_t *o = lv_obj_create(ui_ScreenPagePerformance);
    lv_obj_remove_style_all(o);
    lv_obj_clear_flag(o, LV_OBJ_FLAG_CLICKABLE | LV_OBJ_FLAG_SCROLLABLE);
    lv_obj_set_size(o, w, h);
    lv_obj_set_style_bg_color(o, lv_color_hex(TRACK), 0);
    lv_obj_set_style_bg_opa(o, LV_OPA_COVER, 0);
    lv_obj_align(o, LV_ALIGN_CENTER, x - 180, y - 180);
    return o;
}

static lv_point_t radial(lv_point_t p, int degrees, int radius)
{
    p.x += lv_trigo_sin(degrees + 90) * radius / LV_TRIGO_SIN_MAX;
    p.y += lv_trigo_sin(degrees) * radius / LV_TRIGO_SIN_MAX;
    return p;
}

/* Boost scale -1 to +2 bar. Timing scale -64 to +64 degrees.
 * Only the arc is clipped at the endpoints. Colors indicate sign, not alarms. */
static void draw_dial(lv_event_t *e)
{
    lv_area_t bounds;
    lv_obj_get_coords(ui_ScreenPagePerformance, &bounds);
    lv_point_t center = {bounds.x1 + 180, bounds.y1 + 180};
    int zero = timing ? 120 : 80;
    int from = zero + (deflection < 0 ? deflection : 0);
    int to = zero + (deflection > 0 ? deflection : 0);
    uint32_t active = deflection < 0 ? CYAN : AMBER;
    lv_draw_ctx_t *ctx = lv_event_get_draw_ctx(e);
    lv_draw_arc_dsc_t arc;
    lv_draw_arc_dsc_init(&arc);
    arc.width = 7;
    arc.rounded = 1;
    arc.color = lv_color_hex(TRACK);
    lv_draw_arc(ctx, &arc, &center, 175, ORIGIN, (ORIGIN + 240) % 360);
    if (from != to) {
        arc.color = lv_color_hex(active);
        lv_draw_arc(ctx, &arc, &center, 175, (ORIGIN + from) % 360, (ORIGIN + to) % 360);
    }
    lv_draw_line_dsc_t line;
    lv_draw_line_dsc_init(&line);
    for (int i = 0; i <= 240; i += 8) {
        bool major = (i % 40 == 0);
        line.width = major ? 3 : 2;
        line.color = lv_color_hex(i == zero ? WHITE :
            (from < i && i < to ? active : (major ? 0x8B9BAB : 0x485767)));
        lv_point_t a = radial(center, ORIGIN + i, i == zero ? 146 : major ? 151 : 157);
        lv_point_t b = radial(center, ORIGIN + i, i == zero ? 175 : 163);
        lv_draw_line(ctx, &line, &a, &b);
    }
}

static void face_labels(void)
{
    uint32_t accent = timing ? CYAN : AMBER;
    lv_obj_set_style_text_color(title, lv_color_hex(accent), 0);
    set_text(title, timing ? "IGNITION" : "BOOST");
    set_text(name[2], timing ? "STFT %" : "MAP kPa");
    set_text(name[3], timing ? "LTFT %" : "BARO kPa");
    for (unsigned i = 0; i < 2; i++)
        lv_obj_set_style_bg_color(bars[i], lv_color_hex(i == (unsigned)timing ? accent : TRACK), 0);
    lv_obj_invalidate(ui_ScreenPagePerformance);
}

static void integer(lv_obj_t *label, int32_t n, bool sign)
{
    char buf[16];
    if (n == TT_PERF_NA) set_text(label, "--");
    else {
        snprintf(buf, sizeof(buf), sign && n > 0 ? "+%ld" : "%ld", (long)n);
        set_text(label, buf);
    }
}

void tt_performance_update(void)
{
    bool linked = elm327_ble_is_connected();
    tt_perf_data_t d = tt_perf_read();
    int value = linked ? (timing ? d.spark : d.boost) : TT_PERF_NA;
    int angle = 0;
    if (value == TT_PERF_NA) {
        set_text(hero, "--");
    } else if (timing) {
        integer(hero, value, true);
        angle = value * 120 / 64;
    } else {
        char buf[16];
        long kpa = value < 0 ? -(long)value : value;
        snprintf(buf, sizeof(buf), "%s%ld.%02ld", value < 0 ? "-" : "", kpa/100, kpa%100);
        set_text(hero, buf);
        angle = LV_CLAMP(-80, value * 80 / 100, 160);
    }
    if (deflection != angle) {
        deflection = angle;
        lv_obj_invalidate(ui_ScreenPagePerformance);
    }
    set_text(unit, !linked ? "NO SIGNAL" : timing ? "deg" : "bar");
    integer(number[0], linked ? d.rpm : TT_PERF_NA, false);
    integer(number[1], linked ? d.iat : TT_PERF_NA, false);
    integer(number[2], linked ? (timing ? d.stft : d.map) : TT_PERF_NA, timing);
    integer(number[3], linked ? (timing ? d.ltft : d.baro) : TT_PERF_NA, timing);
}

static void event(lv_event_t *e)
{
    lv_event_code_t code = lv_event_get_code(e);
    if (code == LV_EVENT_DRAW_MAIN) draw_dial(e);
    if (code == LV_EVENT_SCREEN_LOAD_START) tt_performance_update();
    if (code == LV_EVENT_PRESSED) moved = false;
    if (code == LV_EVENT_SHORT_CLICKED && !moved) {
        timing = !timing;
        face_labels();
        tt_performance_update();
    }
    if (code == LV_EVENT_GESTURE) {
        moved = true;
        lv_indev_t *in = lv_indev_get_act();
        lv_dir_t dir = lv_indev_get_gesture_dir(in);
        lv_indev_wait_release(in);
        if (dir == LV_DIR_RIGHT)
            _ui_screen_change(&ui_ScreenPageOilPressure, LV_SCR_LOAD_ANIM_FADE_ON, 5, 0, &ui_ScreenPageOilPressure_screen_init);
        else if (dir == LV_DIR_LEFT)
            _ui_screen_change(&ui_ScreenPageEasterEgg, LV_SCR_LOAD_ANIM_FADE_ON, 5, 0, &ui_ScreenPageEasterEgg_screen_init);
    }
}

void ui_ScreenPagePerformance_screen_init(void)
{
    ui_ScreenPagePerformance = lv_obj_create(NULL);
    lv_obj_t *page = ui_ScreenPagePerformance;
    lv_obj_remove_style_all(page);
    lv_obj_clear_flag(page, LV_OBJ_FLAG_SCROLLABLE);
    lv_obj_add_flag(page, LV_OBJ_FLAG_CLICKABLE);
    lv_obj_set_style_bg_opa(page, LV_OPA_COVER, 0);
    lv_obj_set_style_bg_color(page, lv_color_black(), 0);
    title = caption(180, 58, &ui_font_FontTypoderSize20, AMBER, "BOOST");
    lv_obj_set_style_text_letter_space(title, 2, 0);
    hero = caption(180, 109, &ui_font_FontTypoderSize56, WHITE, "--");
    unit = caption(180, 149, &lv_font_montserrat_16, MUTED, "bar");
    rule(180, 170, 258, 1);
    rule(180, 234, 1, 106);
    rule(180, 236, 236, 1);
    const char *labels[] = {"RPM", "IAT °C", "MAP kPa", "BARO kPa"};
    for (int i = 0; i < 4; i++) {
        int x = i % 2 ? 245 : 115;
        int y = i < 2 ? 189 : 254;
        name[i] = caption(x, y, &lv_font_montserrat_14, MUTED, labels[i]);
        number[i] = caption(x, y + 26, &ui_font_FontTypoderSize24, WHITE, "--");
    }
    bars[0] = rule(164, 316, 24, 4);
    bars[1] = rule(196, 316, 24, 4);
    lv_obj_add_event_cb(page, event, LV_EVENT_ALL, NULL);
    face_labels();
    tt_performance_update();
}
