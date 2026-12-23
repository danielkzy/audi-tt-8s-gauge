"""Overlay the TT 8S USB-C-down display and touch changes on Continuum 06a."""
from pathlib import Path
from tempfile import TemporaryDirectory
import hashlib
import json
import ui_patch


def replace(text, old, new):
    if text.count(old) != 1:
        raise ValueError("Unexpected C06a source near " + repr(old))
    return text.replace(old, new)


def apply(source, target):
    if target.resolve() == source.resolve():
        raise ValueError("An isolated source copy is required")
    here = Path(__file__).resolve().parent
    output = {}
    for file in ("tt_rotation.h", "tt_rotation.c"):
        output["main/" + file] = (here / file).read_text(encoding="utf-8")

    path = "main/app_main.c"
    text = (source / path).read_text(encoding="utf-8")
    text = replace(text, '#include "app_tasks.h"', '#include "app_tasks.h"\n#include "tt_rotation.h"')
    text = replace(text, "    LCD_Init();", '''    LCD_Init();
    _Static_assert(LCD_H_RES == TT_SIDE && LCD_V_RES == TT_SIDE &&
                   sizeof(lv_color_t) == 2, "Expected the HW3 RGB565 display");
    tt_rotation_init();''')
    text = replace(text, "    if (pressed && tp_cnt > 0) {",
                   "    if (pressed && tp_cnt > 0 && tt_rotation_touch(&tp_x, &tp_y)) {")
    text = replace(text, '''    esp_lcd_panel_draw_bitmap(panel, area->x1, area->y1,
                              area->x2 + 1, area->y2 + 1, color_map);''',
                   '''    int x = area->x1, y = area->y1;
    int w = area->x2 - x + 1, h = area->y2 - y + 1;
    tt_rotation_strip(&x, &y, w, h, color_map);
    esp_lcd_panel_draw_bitmap(panel, x, y, x + w, y + h, color_map);''')
    output[path] = text

    path = "main/media/video_player.c"
    text = (source / path).read_text(encoding="utf-8")
    text = replace(text, '#include "media/tt_continuum.h"',
                   '#include "media/tt_continuum.h"\n#include "tt_rotation.h"')
    # Only rotate the free buffer. fs_clear resubmits the same black buffer,
    # so it must continue to call fs_draw directly with no mutation.
    anchor = "/* Black border around a video smaller than the panel. */"
    text = replace(text, anchor, '''/* The decoder owns this alternating strip. Rotate while the previous
 * strip is on the wire, then use the existing DMA wait before submission. */
static bool fs_draw_frame_strip(vp_session_t *s, int x, int y, int w, int h, uint8_t *buf)
{
    tt_rotation_strip(&x, &y, w, h, buf);
    return fs_draw(s, x, y, w, h, buf);
}

''' + anchor)
    for rows in ("filled", "n"):
        start = "fs_draw(s, o->x0, o->y0 + (int)y, ji->width, (int)" + rows + ","
        text = replace(text, start, start.replace("fs_draw(", "fs_draw_frame_strip("))
    text = replace(text, "Preserve frames across transient lateness of up to 100 ms.",
                   "Allow up to 100 ms of lateness, or 200 ms when rotated.")
    text = replace(text, "int64_t tolerance = s->tt06 ? 100000 : 0;",
                   '''int64_t tolerance = s->tt06 ? (tt_rotation_is_180() ? 200000 : 100000) : 0;''')
    output[path] = text

    path = "main/app_obd_dsp/device_serial_rpc.c"
    text = (source / path).read_text(encoding="utf-8")
    text = replace(text, '#include "device_serial_rpc.h"', '#include "device_serial_rpc.h"\n#include "tt_rotation.h"')
    tag = '        cJSON_AddStringToObject(response, "display_build", OBD_GAUGE_BUILD_TAG);'
    text = replace(text, tag, tag + '''
        cJSON_AddNumberToObject(response, "rotation", tt_rotation_is_180() ? 180 : 0);
        cJSON_AddNumberToObject(response, "rotation_saved", tt_rotation_saved_degrees());''')
    output[path] = text

    path = "main/export_path/screens/ui_ScreenPageSettings.c"
    with TemporaryDirectory() as tmp:
        temp = Path(tmp) / path
        temp.parent.mkdir(parents=True)
        temp.write_bytes((source / path).read_bytes())
        ui_patch.apply(Path(tmp))
        output[path] = temp.read_text(encoding="utf-8")

    en = ("**TT 8S R1a** · Swipe down on the version page and tap **ROTATE** beside "
          "**VEHICLE**. It shows the current angle. Each tap switches between 0° and "
          "180° and saves the choice. The first start uses 180° for USB-C at the "
          "bottom. The gauges, touch controls and boot video rotate together.")
    zh = ("**TT 8S R1a** · 从版本页向下滑动，点按 **VEHICLE** 旁的 **ROTATE**。"
          "按钮显示当前角度，每次点按在 0° 和 180° 之间切换并保存。首次启动默认 180°，"
          "USB-C 接口朝下。仪表、触控和开机动画同步旋转。")
    for path, note in [("docs/USER_GUIDE.en.md", en), ("docs/USER_GUIDE.md", zh),
                       ("CHANGELOG.en.md", en), ("CHANGELOG.md", zh)]:
        title, rest = (source / path).read_text(encoding="utf-8").split("\n", 1)
        output[path] = title + "\n\n" + note + "\n" + rest

    # Only update clean base files or output from our previous run.
    receipt = target / ".rotation-files.json"
    previous = json.loads(receipt.read_text()) if receipt.exists() else {}
    digests = {}
    for path, text in output.items():
        dst, original = target / path, source / path
        digests[path] = hashlib.sha256(text.encode()).hexdigest()
        if not dst.is_file():
            continue
        digest = hashlib.sha256(dst.read_bytes()).hexdigest()
        if (digest not in (previous.get(path), digests[path]) and
                (not original.is_file() or dst.read_bytes() != original.read_bytes())):
            raise ValueError("Check local edits in " + path)
    for path, text in output.items():
        dst = target / path
        if not dst.exists() or dst.read_bytes() != text.encode():
            dst.write_bytes(text.encode())
    receipt.write_text(json.dumps(digests, indent=2), encoding="ascii")
