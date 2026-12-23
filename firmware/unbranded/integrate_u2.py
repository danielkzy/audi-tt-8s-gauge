"""Prepare a separate U2 display source tree. No device or build operations."""
import argparse
import os
from pathlib import Path

import integrate as u1


UI = "main/export_path/ui.c"
TEMP = "main/export_path/screens/ui_ScreenPageTemp.c"
PINS = {
    **u1.PINS,
    UI: "2fc8f59c786c8e13a85a5eda3ba9461f53a2098e5fc59b646d19c3cd0c4f4dee",
    TEMP: "c0e06527eabac58702735dc81a5c51a130354476d2b38ec5c2303e75b70dfbc2",
}


def versions():
    base = {name: u1.pinned(u1.VENDOR / name, digest) for name, digest in PINS.items()}
    previous = base.copy()
    u1.unbrand(previous)
    out = previous.copy()
    out[u1.BUILD] = u1.change(previous[u1.BUILD], '"1933b81d-U1"', '"1933b81d-U2"')
    extra = Path(__file__).with_name("tt8s_temp.inc").read_text(encoding="utf-8")
    source = out[UI]
    marker = "static uint32_t ui_refresh_period_ms_for_screen("
    source = u1.change(source, marker, extra + "\n" + marker)
    marker = "        ui_ScreenPageTemp_screen_init();"
    source = u1.change(source, marker, marker + "\n        tt_init();")
    marker = "    local_demand.obd = obd_demand_mask;"
    source = u1.change(source, marker,
                       "    if (scr == ui_ScreenPageTemp) local_demand.veh |= tt_refresh();\n" + marker)
    start = source.index("void ui_event_temp_background(lv_event_t * e)\n{")
    end = source.index("void ui_event_temp_custom_background(", start)
    marker = "        if(dir == LV_DIR_RIGHT) {"
    gesture = u1.change(source[start:end], marker, """        if (tt_gesture(dir)) {
            lv_indev_wait_release(lv_indev_get_act());
            return;
        }
""" + marker)
    out[UI] = source[:start] + gesture + source[end:]

    for suffix, entry in (
        (".en.md", "## TT 8S U2\n\nWith a compatible vehicle profile, swipe up from TEMP for "
         "experimental turbo speed, post-cat EGT and charge air temperature. Swipe down "
         "to return. Missing and stale values display --. The readings are unverified."),
        (".md", "## TT 8S U2\n\n加载匹配的车型配置后，在 TEMP 页上滑可查看实验性的涡轮转速、"
         "催化器后排气温度和增压空气温度，下滑返回。缺失和过期的数值显示为 --。这些读数尚未验证。"),
    ):
        for name in ("docs/USER_GUIDE" + suffix, "CHANGELOG" + suffix):
            index = out[name].index("\n## ")
            out[name] = out[name][:index] + "\n" + entry + "\n" + out[name][index:]
    return base, previous, out


def stage(root):
    if (root.resolve(strict=True) != root or (root / ".git").exists() or
            not (root / "CMakeLists.txt").is_file()):
        raise SystemExit(f"Expected isolated U2 source tree at {root}")
    u1.pinned(root / "sdkconfig.tt-v3", "0eba18f0a7c9a449ea8600046e5fe4e3091b01c28e206d3df5e810c02117e745")
    u1.pinned(root / "main/bsp_obd_dsp/nvs_storage.c", "df4541a4483ce9bc14064f10433927c7f6d297505b3a83cb150241a37d6da6b5")
    base, previous, out = versions()
    pending = {}
    for name, text in out.items():
        path = root / name
        if path.resolve() != path or path.is_symlink() or (path.exists() and path.stat().st_nlink != 1):
            raise SystemExit(f"Refusing redirected or linked file: {path}")
        if path.exists():
            current = path.read_text(encoding="utf-8")
            if current == text:
                continue
            if current not in (base[name], previous[name]):
                raise SystemExit(f"Unexpected local changes: {path}")
        elif not name.startswith("docs/"):
            raise SystemExit(f"Missing target: {path}")
        pending[path] = text
    if pending:
        (root / "docs").mkdir(exist_ok=True)
        for path, text in pending.items():
            path.write_text(text, encoding="utf-8")
    print(f"Prepared U2 in {root}. Updated {len(pending)} files.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Verify the transformations in memory.")
    if parser.parse_args().check:
        versions()
        print("U2 source checks passed.")
    else:
        stage(Path(os.environ["LOCALAPPDATA"]).resolve(strict=True) / "TT8S" / "s3-tt8s-u2")
