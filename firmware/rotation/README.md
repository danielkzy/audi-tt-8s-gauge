# TT 8S · Display rotation

With **180°** selected, mount the round display with USB-C pointing down. On the version page, swipe down to **SETTINGS**. Tap **ROTATE** next to **VEHICLE** to switch between **0°** and **180°**. The angle shown is the current one. The display changes as you lift your finger and remembers the choice. If you see **ERR**, the angle change failed. Tap again to retry.

![Settings page with ROTATE 180° beside VEHICLE](settings-180.png)

This preview uses the real settings page in a desktop LVGL test with sample values. The other controls reflect your own settings on the device.

## Implementation

R1a builds on [Continuum 06a](../continuum6/README.md). The display app stores degrees as a separate unsigned integer in the **display** namespace of **nvs_app**, under **rotation**. On first start it saves 180°. It checks the saved value before changing orientation on a tap. USB management **hello** reports the active and stored values in **rotation** and **rotation_saved**.

Both the LVGL draw callback and the fullscreen player reverse whole RGB565 pixels within each output strip and move the strip to the opposite corner before submission. This keeps the existing panel offsets and the original video. Touch uses the same zero-based 360 × 360 geometry. The display waits for the last transfer to finish before switching and redraws the whole settings page.

The first R1 build skipped six of the 95 distinct frames in the intro on both starts. R1a processes aligned pixel pairs together and rotates a free video buffer while the previous one transfers. For this clip, it allows up to 200 ms of lateness at 180° before dropping an expired frame. The 0° path retains the original 100 ms allowance. The clip itself has 96 frame intervals with one held pair.

## Test coverage

The host tests check every coordinate for each orientation, edge handling, aligned and unaligned strips, preference persistence, write failures and playback protection. A separate LVGL test rendered the settings page and simulated taps, swipes, a long press, a failed save and a retry. The screen returned to the original pixel layout after switching to 0° and back. The USB checks cannot measure physical touch alignment or confirm the visible image.

## Installation on 23 December 2026

The display reported **1933b81d-U1-C06a-R1a** as valid in ota_1 at 0x320000. The full application readback matched the build. The previous C06a application and boot record remain in ota_0. The original U1 slot is included in the private 16 MiB snapshot at backups/s3-before-rotation/20261223-175718. Keep this backup private. The bootloader, partition table, configuration filesystem and startup media matched the pre-update snapshot. The only added settings were the display namespace and rotation key. The C3 adapter was untouched.

| USB check | Active | Saved | Presented | Skipped | Elapsed |
| --- | ---: | ---: | ---: | ---: | ---: |
| R1a trial | 180° | 180° | 95 | 0 | 3235 ms |
| R1a restart | 180° | 180° | 95 | 0 | 3227 ms |

## Local checks and build

Run these commands from the Gauge folder on the development PC. The script uses the existing C06a source, components and toolchain. It stages changes under %LOCALAPPDATA%/TT8S/s3-rotation, checks the hardware configuration and partition map and produces an application image under build/s3-rotation. These commands do not write to the screen.

~~~powershell
.\.venv\Scripts\python.exe -B firmware/rotation/test_rotation.py
& "$env:LOCALAPPDATA/TT8S/s3env/Scripts/python.exe" -B firmware/rotation/build.py
~~~
