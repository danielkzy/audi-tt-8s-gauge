# TT 8S · Continuum 06

**Later installation** · [R1a](../rotation/README.md) added rotation and replaced U1 in ota_1. U1-C06a in ota_0 remains the fallback. The installation details below describe the earlier Continuum update.

The round HW3 display runs **1933b81d-U1-C06a** with **INTRO → VIDEO**. It shows your yellow TT, transitions from wheels to rings, then fades to the gauge. The 3.2-second clip lives in internal flash. The SD interface remains disabled. Select **OFF** to skip the intro or **RACE** to go back to the old selection.

## USB installation on 23 December 2026

The display reported the following results via USB after two starts of the final build. The 96 frame intervals contain 95 distinct JPEG records. The encoder holds one identical pair for two intervals.

| Start | Frames presented | Skipped | Elapsed |
| --- | ---: | ---: | ---: |
| 1 | 95 | 0 | 3232 ms |
| 2 | 95 | 0 | 3229 ms |

These are on-device decoder and LCD transfer checks. Physical appearance, touch and in-car behavior were not examined. The first trial build skipped one frame per boot. The final build allows up to 100 ms of extra lateness on this clip before skipping a frame. The source timestamps and duration stay unchanged.

## Installation record

The ESP32-S3 app in `ota_0` at `0x20000` and the clip in `bootmedia` at `0xA20000` both matched full readbacks. The running application reported valid. The U1 app remains in `ota_1` at `0x320000`, verified against the pre-install snapshot. Its boot record is intact. The bootloader, partition table and application settings partition matched the original snapshot. The configuration filesystem also matched after the first trial. The firmware selects VIDEO after playback. Between the first trial and the timing update, two separate display preferences changed from TEMP to INFO for the initial page and from throttle position to battery voltage for INFO cell 4. The cause is unknown. The update preserved both preferences. Both NVS regions matched byte for byte immediately before and after the final install. The calibration record had refreshed during earlier restarts. The C3 adapter was untouched.

The original RACE setting switched to VIDEO only after a complete trial run. Later starts respect the menu setting. The player validates the selected clip's exact size and CRC before decoding, uses the original fullscreen playback engine, and returns to the gauge if the video fails. The USB management hello response includes the build, OTA validity, INTRO mode and playback counters.

The app and media are separate files under `build/s3-continuum6/`. The app is a slot image. The OBV is only video data. Keep the full pre-install backup and settings snapshots under `backups/s3-before-continuum6/20261223-173501/` private. Preserve the original slot and the backup for recovery.

## Rebuild on this development machine

The source overlay in [integrate.py](integrate.py) and [tt_continuum.h](tt_continuum.h) uses an isolated copy of the U1 project at `%LOCALAPPDATA%/TT8S/s3-continuum6` with the SDK and build tools already present. Keep `s3-oemplus` unchanged. The build script checks the SDK configuration and original partition map. The commands below do not flash hardware.

```powershell
.\.venv\Scripts\python.exe -B firmware/continuum6/integrate.py --check
.\.venv\Scripts\python.exe -B firmware/continuum6/integrate.py
& "$env:LOCALAPPDATA/TT8S/s3env/Scripts/python.exe" firmware/continuum6/build-continuum6.py --configure
```
