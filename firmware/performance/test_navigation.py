"""Verify P1 navigation using an isolated temporary copy of the R1a deltas."""
from pathlib import Path
import os
import subprocess
import tempfile
import unittest

if __package__:
    from . import navigation
else:
    import navigation


SOURCE = Path(os.environ["LOCALAPPDATA"]) / "TT8S/s3-rotation"
ZIG = Path(__file__).resolve().parents[2] / ".venv/Lib/site-packages/ziglang/zig.exe"


class NavigationTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        navigation.apply(SOURCE, self.root)
        self.ui = self.root / "main/export_path"
        self.bsp = self.root / "main/bsp_obd_dsp"

    def test_carousel(self):
        text = (self.ui / "ui.c").read_text(encoding="utf-8")
        self.assertNotIn("TPMS", text)
        self.assertNotIn("tpms_source_vehicle_demand", text)
        self.assertEqual(text.count("_ui_screen_change(&ui_ScreenPagePerformance,"), 2)
        for handler, direction in (("oil_pressure", "LEFT"), ("easter_egg", "RIGHT")):
            code = text.split(f"void ui_event_{handler}_background(lv_event_t * e)\n{{")[1].split("\n}")[0]
            branch = code.replace("if (", "if(").split(f"if(dir == LV_DIR_{direction})")
            self.assertEqual(len(branch), 2)
            self.assertIn("_ui_screen_change(&ui_ScreenPagePerformance,", branch[1].split("else")[0])
        self.assertIn("if (scr == ui_ScreenPagePerformance) {\n        tt_performance_update();", text)
        self.assertEqual(text.count("tt_performance_update();"), 1)
        self.assertIn("scr == ui_ScreenPagePerformance) {\n        return 33;", text)
        self.assertIn("uint16_t mask = (uint16_t)(1u << SIG_OBD_RPM);", text)
        self.assertIn("scr == ui_ScreenPagePerformance) {\n        mask |= (uint16_t)(1u << SIG_OBD_INTAKE_TEMP);", text)

    def test_pairing(self):
        text = (self.ui / "ui_bluetooth.c").read_text(encoding="utf-8")
        self.assertNotIn("TPMS", text + (self.ui / "ui_bluetooth.h").read_text(encoding="utf-8"))
        for item in ("ELM327 PAIRING", "GAUGE MASTER PAIRING", "HUB PAIRING",
                     "ui_ScreenPageBLEScan_screen_init", "ui_ScreenPageSkyHub_screen_init"):
            self.assertIn(item, text)

    def test_boot_and_rotation(self):
        text = (self.ui / "screens/ui_ScreenPageSettings.c").read_text(encoding="utf-8")
        self.assertIn(r'"TEMP\nINFO\nCHART\nNEEDLE\nGEAR\nRPM\nSPEED\nPERFORMANCE"', text)
        self.assertIn("boot_page_position(cfg.default_page)", text)
        self.assertIn('settings_button("ROTATE"', text)
        boot = (self.ui / "ui_ext.c").read_text(encoding="utf-8")
        self.assertNotIn("TPMS", boot)
        self.assertIn("case NVS_BOOT_PERFORMANCE: target_scr = &ui_ScreenPagePerformance; "
                      "target_init = ui_ScreenPagePerformance_screen_init;", boot)
        self.assertNotIn("ui_ScreenPagePerformance", boot.split("void ui_ext_no_signal_update")[1])

    @unittest.skipUnless(ZIG.exists(), "Optional Zig C compiler unavailable")
    def test_boot_ids_on_host(self):
        # Exercise the actual settings callback and boot-time range check.
        settings = (self.ui / "screens/ui_ScreenPageSettings.c").read_text(encoding="utf-8")
        header = (self.bsp / "nvs_storage.h").read_text(encoding="utf-8")
        nvs = (self.bsp / "nvs_storage.c").read_text(encoding="utf-8")
        define = next(s for s in header.splitlines() if s.startswith("#define NVS_BOOT_PERFORMANCE "))
        guard = next(s for s in nvs.splitlines() if "s_cfg.default_page = 0;" in s)
        ids = settings[settings.index("static const uint8_t page_ids"):settings.index("// Local references")]
        change = settings[settings.index("static void on_page_roller_change"):settings.index("static void on_bright_slider_change")]
        src = r'''#include <stdint.h>
typedef struct { uint8_t default_page; } nvs_user_cfg_t;
typedef void lv_event_t;
static nvs_user_cfg_t s_cfg;
static uint16_t selection;
#define nvs_cfg_snapshot(p) (*(p) = s_cfg)
#define nvs_cfg_update(base, new_cfg) (s_cfg = *(new_cfg))
#define lv_roller_get_selected(roller) selection
''' + '\n'.join((define, ids, change)) + '''
int main(void) {
    for (int id = 0; id < 256; ++id) {
        s_cfg.default_page = id;
''' + guard + '''
        int expected = (id <= 6 || id == 8) ? id : 0;
        if (s_cfg.default_page != expected) return 1;
        selection = boot_page_position(s_cfg.default_page);
        if (selection != (id == 8 ? 7 : expected)) return 2;
        s_cfg.default_page = 255;
        on_page_roller_change(0);
        if (s_cfg.default_page != expected) return 3;
    }
    return 0;
}
'''
        (self.root / "boot.c").write_text(src, encoding="utf-8")
        subprocess.run([ZIG, "cc", "-std=c11", "boot.c", "-o", "boot.exe"],
                       cwd=self.root, check=True)
        subprocess.run([self.root / "boot.exe"], cwd=self.root, check=True)

    def test_repeatable_and_isolated(self):
        with self.assertRaises(ValueError):
            navigation.apply(SOURCE, SOURCE)
        def snapshot():
            return {p: p.stat().st_mtime_ns for p in self.root.rglob("*") if p.is_file()}
        before = snapshot()
        self.assertEqual(len(before), 7)
        navigation.apply(SOURCE, self.root)
        self.assertEqual(before, snapshot())


if __name__ == "__main__":
    unittest.main()
