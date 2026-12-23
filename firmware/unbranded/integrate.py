"""Apply the unbranded UI to the isolated Windows HW3 copy, with no arguments.

Only displayed text, logo artwork and matching documentation change. This
script does not build, connect to a device or flash any firmware.
"""
import hashlib
import os
from pathlib import Path
import sys


VENDOR = Path(__file__).resolve().parents[2] / "vendor" / "skygauge"
LOGO = "main/export_path/screens/ui_ScreenPageLogo.c"
SYSTEM = "main/export_path/screens/ui_ScreenPageEasterEgg.c"
BLUETOOTH = "main/export_path/ui_bluetooth.c"
HUB = "main/bsp_obd_dsp/skyhub_client.c"
BUILD = "main/CMakeLists.txt"

# SHA-256 over UTF-8 with normalized line endings, baseline 1933b81d.
PINS = {
    BUILD: "71e38ea2fa5b34ebc4f5183a68e98f7cfd980e5e973cebd4dbb4d9784d390645",
    LOGO: "d68cb33ee63094015ccf9c33147f7f89e3f592ebb919154d9261e7f4ab78145b",
    SYSTEM: "f3a68d5270748ce9c256ff59b4d9e8f4dad4bb069e56931cb8a5b83b8737c687",
    BLUETOOTH: "a195bf8aec234cacd8ee627542ae220918dac3390f7eebb67ce7ded8eff33a89",
    HUB: "737b0461d035262b496c56112f99e9ec6b798e01b330a13d03adc1fc9697e242",
    "docs/USER_GUIDE.md": "66959c6b3e2776bf0859c028aeaaa8b9733d6d14b2ee5c2d1e3e1a8ef024d5a8",
    "docs/USER_GUIDE.en.md": "d0d132a5eeeca76459c660911acd72aa7221cf760d51ad64505395733b7d77a5",
    "CHANGELOG.md": "c543cb145507b3ba02549b544ae1ab388ce898dd052b93edc0b56584b105ae40",
    "CHANGELOG.en.md": "be827d8bfeef5ba516e9b94ac6c6c470db3cdaaf03085f81eb1387af091aceee",
}


def pinned(path, expected):
    data = path.read_text(encoding="utf-8")
    if hashlib.sha256(data.encode()).hexdigest() != expected:
        raise SystemExit(f"Unexpected source revision: {path}")
    return data


def change(data, old, new, count=1):
    if data.count(old) != count:
        raise SystemExit(f"Unexpected edit context: {old!r}")
    return data.replace(old, new)


def unbrand(files):
    # Keep screen creation, original event handler, DMA and timing intact.
    # Paint the full panel black, without an antialiased line at the circular edge.
    logo = change(files[LOGO], "lv_obj_set_style_radius(ui_ScreenPageLogo, 360,",
                   "lv_obj_set_style_radius(ui_ScreenPageLogo, 0,")
    start = logo.index("    ui_helpers_style_screen_bg(ui_ScreenPageLogo);")
    end = logo.index("    lv_obj_add_event_cb(ui_ScreenPageLogo,", start)
    files[LOGO] = logo[:start] + """    lv_obj_set_style_bg_color(ui_ScreenPageLogo, lv_color_black(), LV_PART_MAIN);
    lv_obj_set_style_bg_opa(ui_ScreenPageLogo, LV_OPA_COVER, LV_PART_MAIN);
    lv_obj_set_style_bg_img_src(ui_ScreenPageLogo, NULL, LV_PART_MAIN);
    lv_obj_set_style_border_width(ui_ScreenPageLogo, 0, LV_PART_MAIN);
""" + logo[end:]
    files[SYSTEM] = change(files[SYSTEM], '"SKY GAUGE"', '"SYSTEM"')
    files[BLUETOOTH] = change(files[BLUETOOTH], '"SKY HUB ', '"HUB ', 3)
    files[HUB] = change(files[HUB], '"SEARCHING SKY HUB..."', '"SEARCHING HUB..."')
    # This source copy has no Git metadata. Identify the local revision on SYSTEM.
    files[BUILD] = change(files[BUILD],
        'set(OBD_GAUGE_BUILD_TAG "${OBD_GAUGE_GIT_BRANCH_SAFE}-${OBD_GAUGE_GIT_COUNT}-${OBD_GAUGE_GIT_HASH}")',
        'set(OBD_GAUGE_BUILD_TAG "1933b81d-U1")')

    for en, suffix in ((False, ".md"), (True, ".en.md")):
        guide, log = "docs/USER_GUIDE" + suffix, "CHANGELOG" + suffix
        text = files[guide].replace("SKY HUB", "HUB")
        text = change(text, "first Sky Gauge logo frame" if en else "Sky Gauge Logo 首帧",
                      "first black frame" if en else "黑色首帧")
        text = change(text, "Double-tap the logo page" if en else "Logo 页双击",
                      "Double-tap the black startup screen" if en else "黑色启动页双击")
        files[guide] = change(text, "## First boot" if en else "## 首次开机",
                              "## First boot\n\nThe version page is titled **SYSTEM**." if en else
                              "## 首次开机\n\n版本页标题为 **SYSTEM**。")
        entry = ("## Display labels\n\nThe startup logo is now a plain black frame. "
                 "The version and hub screens use SYSTEM and HUB. Timing, gestures and device names are unchanged."
                 if en else "## 屏幕标识\n\n启动标志更换为纯黑画面。版本页和配件页分别显示 SYSTEM 和 HUB。"
                 "启动时序、手势和设备名称保持不变。")
        pos = files[log].index("\n## ")
        files[log] = files[log][:pos] + "\n" + entry + "\n" + files[log][pos:]


def main():
    if len(sys.argv) != 1:
        raise SystemExit("This script accepts no arguments.")
    root = Path(os.environ["LOCALAPPDATA"]).resolve(strict=True) / "TT8S" / "s3-oemplus"
    if root.resolve(strict=True) != root or (root / ".git").exists() or not (root / "CMakeLists.txt").is_file():
        raise SystemExit(f"Expected the isolated HW3 source copy: {root}")
    pinned(root / "sdkconfig.tt-v3", "0eba18f0a7c9a449ea8600046e5fe4e3091b01c28e206d3df5e810c02117e745")
    pinned(root / "main/bsp_obd_dsp/nvs_storage.c", "df4541a4483ce9bc14064f10433927c7f6d297505b3a83cb150241a37d6da6b5")
    base = {name: pinned(VENDOR / name, digest) for name, digest in PINS.items()}
    out = base.copy()
    unbrand(out)

    # Validate the full plan before writing. A sparse copy can omit docs/.
    pending = {}
    for name, text in out.items():
        path = root / name
        if path.resolve() != path or path.is_symlink() or (path.exists() and path.stat().st_nlink != 1):
            raise SystemExit(f"Refusing redirected or linked file: {path}")
        if path.exists():
            current = path.read_text(encoding="utf-8")
            if current == text:
                continue
            if current != base[name]:
                raise SystemExit(f"Unexpected local changes: {path}")
        elif not name.startswith("docs/"):
            raise SystemExit(f"Missing target: {path}")
        pending[path] = text
    if pending:
        (root / "docs").mkdir(exist_ok=True)
        for path, text in pending.items():
            path.write_text(text, encoding="utf-8")
    print(f"Updated {len(pending)} files in {root}")


if __name__ == "__main__":
    main()
