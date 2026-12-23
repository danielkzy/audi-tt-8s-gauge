# Audi TT 8S • USB bench record

**Latest screen update** · [P1 Performance](../firmware/performance/README.md) runs in ota_0. [R1a display rotation](../firmware/rotation/README.md) remains valid in ota_1 as the fallback. Both keep the internal Continuum 06 intro.

**Update** · The dongle now runs [TT8S BLE 2.0](dongle.md). This page records the earlier 1.1 installation, original backups and screen setup. The screen was unchanged during the 2.0 update.

## P1 display installation

23 December 2026 · The ESP32-S3 display was backed up and verified in full. The P1 app replaced the inactive C06a image at `0x20000`. A complete application readback matched before selecting it for a trial boot. Both boots reported `1933b81d-U1-C06a-R1a-P1` valid at `0x20000`, saved and active rotation 180°, intro 2 and 95 frames with zero skips. The boot record advanced from sequence 4 to 5 and reached valid state 2.

The R1a fallback slot and record, bootloader, partition table, user preferences, CHHC profile, media, theme, coredump and configuration matched the pre-installation snapshot. The C3 dongle was untouched. The private 16 MiB backup is in `backups/s3-before-performance/20261223-225411/`. Keep it private because it contains device settings.

The application is `build/s3-performance/display-app-p1.bin` (2,646,480 bytes). Its SHA-256 is `03c9c530bc1716ccfb6764f3d38776052878e49e22a722d084e5b99ac6966563`. USB validation establishes that the firmware booted. The offline LVGL harness verified both views with simulated readings and touch events. Live CHHC responses still need to be checked in the car.

## CHHC profile activation

23 December 2026 · Before the USB update, the uploaded CHHC file was present and matched the expected JSON. The boot cache still held First Check in the validated state, with no switch scheduled. The display accepted the CHHC profile over USB with zero warnings, acknowledged activation and rebooted.

After reboot, the configuration file and the full cached JSON both matched the 13-channel CHHC profile. The current ID was `custom.tt8s.extended`, the previous ID was `custom.tt8s.first`, no switch was queued and the failed boot count was zero. **PENDING** means CHHC is running and awaits vehicle validation. The firmware looks for at least three distinct replies including RPM, an adapter voltage reading of at least 13 V and at least 20 seconds of connection.

The display application and startup media checksums matched before and after. Saved user settings matched byte for byte. R1a reported 180° and all 95 distinct intro frames presented. The dongle was unchanged. Private settings and configuration snapshots are in `backups/s3-chhc/20261223-223759/`. Live CHHC data remains unverified.

## Original USB setup

23 December 2026 • Adapter and round display powered by USB. The car was disconnected throughout.

### First Check at initial setup

The display starts with a plain black screen in place of the logo, then automatically looks for **OBDII-TT8S**. **TT 8S First Check** requests engine speed and coolant temperature. Missing engine readings are expected on the bench. There is no simulator in the adapter.

- The adapter supports one BLE client. Disconnect a laptop or phone before using the display. The BLE interface does not require a PIN. Nearby clients can request the same limited readings if the display is disconnected.
- If the saved connection is lost, swipe up from the version screen, open **ELM327 PAIRING → BLE SCAN**, and choose **OBDII-TT8S**. Keep the TT profile selected.
- SkyGauge initially selected `custom.tt8s.first` with zero failed boots at the bench check. The [profile manager](https://github.com/steveEcode/obd_brz_gauge/blob/1933b81d8d61ec93784f36cdef67cb983c0074f9/main/vehicle/vp_manager.c) uses both readings and an adapter voltage of at least 13 V after at least 20 seconds of connection to validate this profile. No vehicle data was simulated to satisfy that test.

## Before connecting to the TT

The seller's C3 pin map is already in [hardware/obd-c3.json](../hardware/obd-c3.json). The original text file would help if it adds a schematic, termination instructions or power information. **Confirm the adapter's CAN termination setting with the seller first.** Check that it is configured for use on an already terminated vehicle network. Leave the C3 USB lead unplugged when using vehicle power. Simultaneous power isolation and parked current have not been verified.

Use the [parked test checklist](bring-up.md) with the TT profile already selected. Check readings against a separate trusted diagnostic session. The CAN wiring, physical bus timing, voltage divider calibration on this board and actual TT responses still need verification. Keep the adapter unplugged when the car is parked between tests.

## What was installed

| Item | Original | Current |
| --- | --- | --- |
| ESP32-C3, 4 MB, COM3 during setup | OBD2 Master Wi-Fi dashboard in app0 | [TT8S BLE 1.1](../firmware/tt8s-c3/) in app1. The original app, bootloader, partition table and filesystem remain on the board. |
| ESP32-S3, 16 MB, 8 MB PSRAM, COM4 during setup | Guition weather and media demo | [SkyGauge](https://github.com/steveEcode/obd_brz_gauge/tree/1933b81d8d61ec93784f36cdef67cb983c0074f9) HW3 with the [unbranded U1 update](../firmware/unbranded/README.md) and the [TT First Check profile](../profiles/tt8s-first.vehicle.json). SD disabled. |

The C3 uses ESP-IDF 5.5.0 via PlatformIO espressif32 6.12.0. It accepts a small ELM command subset through BLE service FFF0 and combined write/notify characteristic FFF1. Only the 13 Mode 01 PIDs in the logger and the 00, 20 and 40 support masks can trigger requests. CAN is fixed at 500 kbit/s with 11-bit identifiers, engine request 7E0 and reply 7E8, TX GPIO7 and RX GPIO6. Each transmission is single-shot. There is no arbitrary CAN forwarding, fault clearing or coding. ATRV uses a calibrated ADC reading on GPIO3 and assumes the documented 10:1 divider. It returns unavailable for an unstable or out-of-range reading. The logger's PID 0142 is a separate ECU measurement.

The S3 build uses ESP-IDF 5.5.3, [HW3 settings](../firmware/sdkconfig.tt-v3) and a [default adapter name change](../firmware/tt8s-name.patch). The source revision matched the repository's HEAD during setup. The firmware uses the upstream 16 MB layout. The transition preserved the existing five NVS sectors and initialized the additional NVS sector, OTA data and app-private settings space. Only this particular Guition-to-SkyGauge transition was checked. Avoid using the display or adapter image on a different model.

## Checks completed

- Two same-boot full flash reads matched for each board. The written application images matched their readbacks.
- The host tests covered all 65,536 four-digit command combinations and all 256 PID values. The CAN driver was simulated. The page, generator and display management tests passed.
- With the display disconnected from BLE, the laptop verified the C3 identity, protocol 6, both startup sequences, reconnect and no-data replies. USB-only ATRV returned unavailable.
- The [USB management tool](../tools/display_profile.py) installed First Check without warnings, requested activation and received a reboot acknowledgement. The display saved this adapter's address and the correct profile ID. The C3 recorded a Bluetooth subscription and increasing reply counts from the display.
- After a further restart the display reconnected without manual selection. The owner confirmed that the gauge is visible and touch works.

## Unbranded display update

On 23 December 2026 the display booted `1933b81d-U1` from `ota_1` at `0x320000`. The new app matched the entire binary on readback and marked itself valid. The previous HW3 app in `ota_0` was also verified. Both saved settings partitions were unchanged after startup. First Check had zero failed boots and still awaited vehicle verification. USB management responded again after another restart. Only the screen was on USB for this update, so the Bluetooth and touch checks above apply to the preceding installation.

The private snapshots in `backups/s3-before-u1/20261223-152952/` cover the first 128 KiB of flash and the 1 MiB config partition. They are partial snapshots. The full factory recovery files are listed below.

## Private recovery copies

Both original images include device-specific settings. Keep them private. Each full image starts at offset zero. Verify the model, chip, size and SHA-256 before recovery. Recovery was not tested by overwriting the completed setup.

| Device | Backup relative to the Gauge folder | SHA-256 |
| --- | --- | --- |
| C3 | `backups/c3-usb-original/c3-verified.bin` | `f4ea21434238f367d49bfc079e41307a06ac07cfc2688b86d93db422c3020e26` |
| S3 | `backups/s3-usb-original/s3-verified.bin` | `2c5537b0a4bb8db705e697136c693ad3e51c56d50d12e8f2bba77c7a4ef2714e` |

The initial C3 captures taken across separate resets differed only in the settings partition. The designated C3 recovery image was read twice without resetting in between. Binaries and checksums are under `build/c3-installed/`, `build/s3-installed/` (initial HW3) and `build/s3-unbranded/` (active U1). The C3 slot image starts at `0x150000`. Never write it to offset zero or use a default PlatformIO upload for this dual-application setup. For a rollback, the C3's original app0 can be selected with the [Espressif OTA tool](https://docs.espressif.com/projects/esp-idf/en/stable/esp32c3/api-reference/system/ota.html) after verifying the original layout. The S3 needs its full backup to restore the demo layout. The COM port numbers can change, so always match the actual devices.
