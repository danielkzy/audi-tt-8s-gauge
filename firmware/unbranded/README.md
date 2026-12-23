# TT 8S round display

The current screen runs [U1-C06a with Continuum 06](../continuum6/README.md). The original U1 is the rollback image. The separate U2 preview below does not include the startup changes.

## Optional revision 1933b81d-U2

U2 adds a second view to **TEMP** on the 360 × 360 HW3 display, including when SD is disabled. It needs TT8S BLE 2.1 and a profile containing at least one of the three new signals, such as [EA888 test](../../profiles/tt8s-ea888.vehicle.json). First Check and the original Extended profile keep their current TEMP page. Installing a vehicle profile alone does not add the new view on U1.

| [TEMP](preview/u2-base.png) | [Experimental readings](preview/u2.png) |
| --- | --- |
| ![TEMP with swipe hint](preview/u2-base.png) | ![Experimental turbo, exhaust gas and charge air readings](preview/u2.png) |

These previews use LVGL 8.4 with synthetic data. Swipe **up** from TEMP to view the three readings and **down** to return. Swipe down on the normal TEMP page for its existing settings. The usual left and right gestures still switch pages. Leaving the experimental view by swiping sideways closes it.

| Display | Profile key | Units |
| --- | --- | --- |
| TURBO | `veh.turbo_rpm` | Shaft speed in rpm |
| EGT | `veh.egt_c` | Exhaust gas temperature in °C, provisionally labelled post-catalyst |
| CHARGE AIR | `veh.charge_air_c` | Charge air temperature in °C |

**UNVERIFIED** means the identifiers, units, scaling and sensor locations still need a comparison with reference readings on this TT. Missing or stale samples show `--`. The display uses the integer values from the profile engine without a second conversion. The normal TEMP rows continue updating in the background. The overlay does not change saved display settings, alarm slots or the request schedule.

### Preparing the U2 source

From the Gauge folder, run `python -B firmware/unbranded/integrate_u2.py --check` to check the pinned upstream files and transformations in memory. Use `python -B firmware/unbranded/test_u2.py` for the profile and staging tests.

To prepare a build, start with a separate source copy of the pinned revision or U1 at `%LOCALAPPDATA%/TT8S/s3-tt8s-u2`. Use the same TT adapter name patch, `sdkconfig.tt-v3`, ESP-IDF 5.5.3 and HW3 configuration as U1. Keep generated build directories separate. Run `python -B firmware/unbranded/integrate_u2.py` to apply the unbranded appearance and the view from [tt8s_temp.inc](tt8s_temp.inc). The script stages code and documentation only. It does not build, connect or flash.

## Installed revision 1933b81d-U1

Installed on the round HW3 display on 23 December 2026 in `ota_1` at `0x320000`. The display marked the new app valid. The original HW3 app remains in `ota_0` at `0x20000`. The adapter was unchanged.

The startup logo and its ring are replaced with black. The information page says SYSTEM. Hub labels use HUB. There is no replacement brand. This uses the same HW3 configuration and the same original gauge faces. Neither the visible adapter identifier nor the vehicle file format has been renamed. Protocol identifiers and license notices remain intact.

The [startup](preview/start.png), [information](preview/info.png) and [connections](preview/connections.png) previews use the LVGL 8.4 software renderer at 360 × 360 and the actual page sources and fonts. Bluetooth status was supplied as a sample.

The source is based on steveEcode/obd_brz_gauge at 1933b81d8d61ec93784f36cdef67cb983c0074f9 with the existing TT adapter name patch. The local script only edits the isolated copy under %LOCALAPPDATA%/TT8S/s3-oemplus. It neither builds nor uploads. The existing installed images and their backup folders are separate.

The installed image at `build/s3-unbranded/display-app.bin` relative to the Gauge project is a 2,645,072-byte **application only** for the configured 16 MB ESP32-S3. SHA-256 is `cbb0073c760ca114a4ff7046b2cbb8685869cbe923be2e72f9188bea1a10d693`. Do not use this file as a full flash image. The full application readback matched the file before activation. The bootloader and partition map were preserved. Both NVS partitions matched their pre-update snapshots after startup, including the active First Check profile and saved OBDII-TT8S pairing. USB management responded after both boots. Live Bluetooth reconnection and physical appearance were not checked during this update.
