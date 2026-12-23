"""Stage the built-in Performance page and paired-device menus over R1a."""
from pathlib import Path


def replace(text, old, new, count=1):
    if text.count(old) != count:
        raise ValueError(f"Unexpected R1a source near {old!r}")
    return text.replace(old, new)


def section(text, start, end, replacement):
    if text.count(start) != 1 or text.count(end) != 1:
        raise ValueError(f"Unexpected R1a section at {start!r}")
    i = text.index(start)
    return text[:i] + replacement + text[text.index(end, i):]


def carousel(text):
    text = replace(text, '#include "ui_tpms.h"\n#include "app_obd_dsp/tpms_theme_source.h"',
                   '#include "tt_performance.h"')
    text = replace(text, ' || scr == ui_ScreenPageTPMSPairing', '')
    text = replace(text, 'scr == ui_ScreenPageIntro) {\n        return 33;',
                   'scr == ui_ScreenPageIntro || scr == ui_ScreenPagePerformance) {\n        return 33;')
    # The page reads live signals directly, so avoid a duplicate OBD snapshot.
    # The base mask already requests RPM. Custom veh.* signals are always polled.
    text = replace(text, '    } else if (scr == ui_ScreenPageSpeed) {\n        mask |=',
                   '''    } else if (scr == ui_ScreenPagePerformance) {
        mask |= (uint16_t)(1u << SIG_OBD_INTAKE_TEMP);
    } else if (scr == ui_ScreenPageSpeed) {
        mask |=''')
    text = replace(text, '''    if (scr == ui_ScreenPageTPMS) {
        local_demand.tpms = 0x0f;
        local_demand.veh |= tpms_source_vehicle_demand(local_demand.tpms);
    }
''', '')
    text = replace(text, '    /*Temp page*/', '''    if (scr == ui_ScreenPagePerformance) {
        tt_performance_update();
    }

    /*Temp page*/''')
    text = replace(text, 'ui_ScreenPageTPMS', 'ui_ScreenPagePerformance', 4)
    return replace(text, 'TPMS', 'Performance', 3)


def bluetooth(text):
    # Remove just the tire-pairing UI. Keep the shared menu, Hub, scanner
    # arbitration and stored wheel bindings for older firmware.
    text = section(text, '#include "bsp_obd_dsp/tpms_ble_client.h"',
                   '#include "bsp_obd_dsp/espnow_link.h"', '#include "bsp_obd_dsp/nvs_storage.h"\n')
    text = section(text, 'lv_obj_t *ui_ScreenPageTPMSPairing;', 'static lv_obj_t *label(',
                   'static lv_obj_t *s_elm_label, *s_hub_menu;\n\n')
    text = section(text, '    } else\n        _ui_screen_change(&ui_ScreenPageTPMSPairing,',
                   '\n}\n\nstatic void menu_back', '    }')
    text = section(text, 'static void stop_scan(void)', '/* Sky Hub discovery', '')
    text = replace(text, '    button(ui_ScreenPageBluetooth, "TPMS PAIRING", 152, 44, menu_select, 1);\n', '')
    text = replace(text, '"CONNECTIONS", 49,', '"CONNECTIONS", 74,')
    text = replace(text, '    lv_label_set_text(s_elm_label, slave ?',
                   '''    lv_obj_t *elm = lv_obj_get_parent(s_elm_label);
    lv_obj_set_width(elm, slave ? 288 : 248);
    lv_obj_align(elm, LV_ALIGN_TOP_MID, 0, slave ? 155 : 122);
    lv_label_set_text(s_elm_label, slave ?''')
    text = replace(text, '"ELM327 PAIRING", 94, 44,', '"ELM327 PAIRING", 122, 50,')
    return replace(text, '"HUB PAIRING", 210, 44,', '"HUB PAIRING", 190, 50,')


def settings(text):
    # Retired boot ID 7 stays reserved. The last visible roller row selects 8.
    text = section(text, '// Page names for the boot-page roller.', '// Local references', r'''// Roller positions are separate from the stored boot page IDs.
static const char *page_names = "TEMP\nINFO\nCHART\nNEEDLE\nGEAR\nRPM\nSPEED\nPERFORMANCE";
static const uint8_t page_ids[] = {0, 1, 2, 3, 4, 5, 6, NVS_BOOT_PERFORMANCE};
#define BOOT_PAGE_COUNT (sizeof(page_ids) / sizeof(page_ids[0]))

static uint16_t boot_page_position(uint8_t id)
{
    for (uint16_t i = 0; i < BOOT_PAGE_COUNT; ++i) {
        if (page_ids[i] == id) return i;
    }
    return 0;
}

''')
    text = replace(text, '    cfg.default_page = lv_roller_get_selected(s_roller_page);',
                   '''    uint16_t pos = lv_roller_get_selected(s_roller_page);
    if (pos >= BOOT_PAGE_COUNT) return;
    cfg.default_page = page_ids[pos];''')
    text = replace(text, '(cfg.default_page < BOOT_PAGE_COUNT) ? cfg.default_page : 0',
                   'boot_page_position(cfg.default_page)')
    # Typoder 20 renders PERFORMANCE at 206 px. Limit padding so the full
    # label fits while retaining space between the roller and round bezel.
    return replace(text, 'lv_obj_set_width(s_roller_page, 140);', '''lv_obj_set_width(s_roller_page, 240);
    lv_obj_set_style_pad_hor(s_roller_page, 6, LV_PART_MAIN);''')


def apply(source: Path, target: Path) -> None:
    """Validate the source before writing any changed files to a separate build tree."""
    if source.resolve() == target.resolve():
        raise ValueError("Use an isolated R1a build tree")
    ui = Path("main/export_path")
    bsp = Path("main/bsp_obd_dsp")
    changes = {}

    def read(path):
        return (source / path).read_text(encoding="utf-8")

    changes[ui / "ui.c"] = carousel(read(ui / "ui.c"))
    changes[ui / "ui_bluetooth.c"] = bluetooth(read(ui / "ui_bluetooth.c"))
    path = ui / "ui_bluetooth.h"
    text = replace(read(path), 'extern lv_obj_t *ui_ScreenPageTPMSPairing;\n', '')
    changes[path] = replace(text, 'void ui_ScreenPageTPMSPairing_screen_init(void);\n', '')

    path = ui / "screens/ui_ScreenPageSettings.c"
    changes[path] = settings(read(path))
    path = ui / "ui_ext.c"
    text = replace(read(path), '#include "ui_tpms.h"', '#include "tt_performance.h"')
    text = replace(text, '7=TPMS', '7=reserved,8=Performance')
    text = replace(text, 'case 7: target_scr = &ui_ScreenPageTPMS;',
                   'case NVS_BOOT_PERFORMANCE: target_scr = &ui_ScreenPagePerformance;')
    changes[path] = replace(text, 'ui_ScreenPageTPMS_screen_init', 'ui_ScreenPagePerformance_screen_init')

    path = bsp / "nvs_storage.h"
    text = replace(read(path), '#define NVS_TPMS_WHEELS 4',
                   '#define NVS_BOOT_PERFORMANCE 8u\n#define NVS_TPMS_WHEELS 4')
    changes[path] = replace(text, '7=TPMS', '7=reserved, 8=Performance')
    path = bsp / "nvs_storage.c"
    text = replace(read(path), 's_cfg.default_page > 7',
                   's_cfg.default_page == 7 || s_cfg.default_page > NVS_BOOT_PERFORMANCE')
    changes[path] = replace(text, '7=TPMS', '7=reserved,8=Performance')

    for path, text in changes.items():
        dest = target / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        if not dest.exists() or dest.read_text(encoding="utf-8") != text:
            dest.write_text(text, encoding="utf-8", newline="\n")
