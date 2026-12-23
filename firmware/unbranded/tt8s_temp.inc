/* TT 8S U2. The TEMP screen lives for the whole boot. Use a transparent
 * second view to preserve the existing background flash and NO SIGNAL layer.
 * All calls run in LVGL's timer or gesture callback, with no new worker. */
static const char *const tt_keys[] = {
    "veh.turbo_rpm", "veh.egt_c", "veh.charge_air_c"
};
static lv_obj_t *tt_hint, *tt_view, *tt_values[3];
static bool tt_open;

static lv_obj_t *tt_text(lv_obj_t *parent, const char *text, const lv_font_t *font,
                         uint32_t color, lv_align_t align, int x, int y)
{
    lv_obj_t *label = lv_label_create(parent);
    lv_label_set_text(label, text);
    lv_obj_set_style_text_font(label, font, LV_PART_MAIN);
    lv_obj_set_style_text_color(label, lv_color_hex(color), LV_PART_MAIN);
    lv_obj_align(label, align, x, y);
    return label;
}

static void tt_init(void)
{
    if (!ui_ScreenPageTemp) return;
    const vp_profile_t *profile = vp_manager_active();
    for (unsigned i = 0; i < 3; ++i) {
        if (vp_profile_find_signal(profile, tt_keys[i]) < 0) continue;
        tt_hint = tt_text(ui_ScreenPageTemp, "UP FOR TURBO", &ui_font_FontTypoderSize16,
                          0x98B5C9, LV_ALIGN_CENTER, 0, 126);
        break;
    }
}

static void tt_build_view(void)
{
    tt_view = lv_obj_create(ui_ScreenPageTemp);
    lv_obj_remove_style_all(tt_view);
    lv_obj_clear_flag(tt_view, LV_OBJ_FLAG_SCROLLABLE | LV_OBJ_FLAG_CLICKABLE);
    lv_obj_set_size(tt_view, 360, 360);
    lv_obj_center(tt_view);
    tt_text(tt_view, "UNVERIFIED", &ui_font_FontTypoderSize16, 0xF4B14D,
            LV_ALIGN_CENTER, 0, -105);
    const char *const names[] = {"TURBO", "EGT", "CHARGE AIR"};
    const char *const units[] = {"RPM", "POST-CAT 'C", "'C"};
    const uint32_t colors[] = {0xD9E4EF, 0xFF914D, 0x66C9FF};
    for (int i = 0; i < 3; ++i) {
        const int y = -65 + 70 * i;
        tt_text(tt_view, names[i], &ui_font_FontTypoderSize16, colors[i],
                LV_ALIGN_LEFT_MID, 186, y - 12);
        tt_text(tt_view, units[i], &ui_font_FontTypoderSize16, 0xA8B0BA,
                LV_ALIGN_LEFT_MID, 186, y + 12);
        tt_values[i] = tt_text(tt_view, "--", i == 0 ? &ui_font_FontTypoderSize24 :
                               &ui_font_FontTypoderSize36, 0xFFFFFF, LV_ALIGN_RIGHT_MID, -190, y);
    }
}

/* Values are already rounded in the vehicle signal store. Do not truncate
 * turbine RPM to 16 bits, reapply RPN, or synthesize values during a sweep. */
static uint32_t tt_refresh(void)
{
    if (!tt_open) return 0;
    int slots[3];
    int32_t values[3];
    uint32_t demand = 0;
    for (int i = 0; i < 3; ++i) {
        slots[i] = signal_store_slot_by_key(tt_keys[i]);
        if (slots[i] >= SIG_VEH_BASE && slots[i] < SIG_SLOT_COUNT)
            demand |= UINT32_C(1) << (slots[i] - SIG_VEH_BASE);
    }
    const uint64_t valid = signal_store_get_many(slots, 3, values);
    for (int i = 0; i < 3; ++i) {
        char text[16] = "--";
        if (valid & (1u << i)) snprintf(text, sizeof(text), "%ld", (long)values[i]);
        if (strcmp(text, lv_label_get_text(tt_values[i])) != 0)
            lv_label_set_text(tt_values[i], text);
    }
    return demand;
}

static bool tt_gesture(lv_dir_t dir)
{
    if (!tt_hint) return false;
    const bool open = dir == LV_DIR_TOP;
    if (open == tt_open) return open;
    if (!tt_view) tt_build_view();
    tt_open = open;
    for (int i = 0; i < 3; ++i) {
        lv_obj_t *row[] = {ui_LabelTempValue[i], ui_LabelTempDot[i],
                           ui_LabelTempName[i], ui_LabelTempUnit[i]};
        for (int j = 0; j < 4; ++j) {
            if (open) lv_obj_add_flag(row[j], LV_OBJ_FLAG_HIDDEN);
            else lv_obj_clear_flag(row[j], LV_OBJ_FLAG_HIDDEN);
        }
    }
    if (open) {
        lv_obj_clear_flag(tt_view, LV_OBJ_FLAG_HIDDEN);
        tt_refresh();
    } else {
        lv_obj_add_flag(tt_view, LV_OBJ_FLAG_HIDDEN);
    }
    lv_label_set_text(tt_hint, open ? "DOWN TO TEMP" : "UP FOR TURBO");
    /* Horizontal swipes still go through TEMP's existing page navigation. */
    return open || dir == LV_DIR_BOTTOM;
}
