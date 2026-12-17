# First connection · 2015 TT 8S

## Before using the car

The seller identified the screen as **HW3**. His display reference is [SkyGauge](https://github.com/steveEcode/obd_brz_gauge). The switch in [Kconfig](https://github.com/steveEcode/obd_brz_gauge/blob/1933b81d8d61ec93784f36cdef67cb983c0074f9/main/Kconfig.projbuild) defaults to the V1 Waveshare board. The [V3 definition](https://github.com/steveEcode/obd_brz_gauge/blob/1933b81d8d61ec93784f36cdef67cb983c0074f9/main/bsp_obd_dsp/hw/hw_v3_new.h) uses ST77916, CST816, direct reset pins and no ADS1115. The optional build uses V3 with the SD slot disabled. Check the actual part, flash capacity, PSRAM, USB connection and boot screen first.

The [C3 hardware specification](adapter.md) is recorded. The seller has yet to confirm the installed software on either board. Keep original vendor files and recovery copies under `private/` or `backups/`. A description of the board cannot restore firmware.

> 请问210元套装的C3小板出厂已刷好支持BLE的ELM327固件吗？支持AT SP 6（11位CAN，500 kbps）吗？资料里的1 Mbps是最高速率还是固定速率？不插车，只用Micro USB供电能启动并测试蓝牙吗？车用时板上的120Ω终端电阻默认断开吗？谢谢！

> 圆屏预装的是哪个版本的SkyGauge？能否导入自定义车型JSON？麻烦提供两块板的出厂固件和恢复教程，以及圆屏的Flash和PSRAM参数，谢谢！

Do not flash the display or adapter for the initial check. The C3 and S3 are different targets. If the C3 is fixed at 1 Mbps, has only SavvyCAN firmware or has an unconfirmed termination arrangement, settle those points with the seller before plugging it into the vehicle. Once the adapter is ready, unplug USB before switching to vehicle power.

## Check the round gauge first

1. Park, engage the parking brake and select P. For an engine-running check use a well-ventilated outdoor location. Leave the engine off for the initial pairing. Keep cables clear of the pedals and close other OBD apps.
2. Use one adapter at a time. Remove OBDeleven, plug in the supplied C3 and switch on the ignition. Power the display using the seller's instructions. Record the boot/version page.
3. If SkyGauge is present, try its supplied settings first. On the referenced UI, swipe up from the version page, open **ELM327 PAIRING → BLE SCAN** and select the C3. Use **OBD2 Generic** if no profile is active. If the menu differs, stop and record the version.
4. Verify RPM is zero with the engine stopped, then compare idle RPM to the tachometer and confirm coolant data. If the firmware accepts SkyGauge profiles, import the First Check JSON through its vehicle management interface. Review warnings, activate and reboot. Confirm both readings again. If needed, reselect the previous profile or OBD2 Generic and reboot.
5. Compare readings with a separate OBDeleven session under similar conditions. Check oil temperature against the virtual cockpit when it displays a numeric value. A damped coolant gauge is a poor precision reference. Keep the car parked and do not test a tune using these initial readings.

## Phone or desktop logging

Use this route independently of the gauge. A laptop is unnecessary for the demo or a working preloaded screen. Android Chrome may support live BLE. A file preview or an embedded browser may block the device chooser.

1. Disconnect power to the display so it cannot auto-reconnect. Keep the C3 in the car and the ignition on. Choose **Connect to car** only in a supported browser. Select only your ELM327 device.
2. The tool looks for one writable and one notifying characteristic, or a combined characteristic, on the same BLE service used by the upstream gauge. It recognizes FFF0, 18F0 and FF12. It uses the adapter's BLE connection directly. The phone and display do not share the link.
3. Let it collect about 30 seconds of stationary readings. Look for RPM and coolant first. **Disconnect**, then **Save CSV** and **Save gauge profile**. The latter requires two successful responses each for RPM and coolant. Optional fields must also answer twice. Check the readings separately for accuracy.
4. Keep logs locally. The page holds at most 60,000 samples in memory and stops when full. The CSV has sample-level timestamps, raw data bytes and units. Samples are asynchronous. Saving while running creates a snapshot. Closing or refreshing loses unsaved data. There is no automatic background logging.
5. Unplug the kit after testing until its sleep and parked current behaviour are verified. Never adjust or watch the logger while driving.

If Web Bluetooth is blocked locally, use the gauge first. On a Bluetooth-equipped PC with Python, copy only `TT8S.html` into a fresh folder, then run `python -m http.server 8765 --bind 127.0.0.1` from there. Open [the local page](http://127.0.0.1:8765/TT8S.html) on that same PC with a supported Chrome browser. This does not serve the project over the network.

## Troubleshooting

| Observation | Next check |
| --- | --- |
| Adapter is absent or busy | Verify BLE ELM327 firmware and close the other client |
| Setup command rejected | Save the displayed command and exact adapter firmware version |
| No valid 7E8 reply | Check ignition and connection. The logger requires standard header-on ELM single-frame output. Capture the error rather than trying other addresses |
| Missing oil or pressure | A dash is unavailable or stale. Do not substitute zero. Compare with a supported diagnostic tool |
| Missing profile import | Record gauge version and USB type. Ask for seller support for the vehicle import format |
| Screen works, custom values absent | A theme may need explicit bindings for custom fields. Keep the basic profile active |

For the next review, share the software versions, exact error if any, and the short parked CSV without identifiers. No VIN, account details, tokens or full firmware backups are required.
