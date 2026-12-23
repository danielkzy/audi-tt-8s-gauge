# TT8S BLE · Dongle guide

**2.1 is built for testing.** The [EA888 guide](ea888.md) covers the optional three readings. The hardware record below describes the previous 2.0 installation. Both versions use the same adapter name and update protocol.

The ESP32-C3 advertises as **OBDII-TT8S**. The round display keeps its saved connection and First Check profile. It needs its own power supply. Only one Bluetooth client can use the dongle at a time.

## Use the gauge or read engine codes

1. Before the first vehicle test, confirm the board's CAN termination with the seller. The car's network already has termination. Keep Micro USB disconnected when the car supplies power. The board's power isolation and parked current remain unverified.
2. Follow the [parked test checklist](bring-up.md) with the gauge. Check RPM and coolant against an independent reading. Unplug the dongle between tests.
3. For the browser, power down the round display and close any other Bluetooth clients. Open [TT8S.html](../TT8S.html) in a browser with Web Bluetooth and choose **OBDII-TT8S** when prompted.
   - **Check adapter only** reads the adapter identity and protocol. It works on the USB bench without querying the car.
   - **Connect to car** polls live engine readings and can save a CSV.
   - **Read engine codes** checks stored, pending and permanent generic engine faults once and disconnects. No reply is unavailable data. Only a complete ECU reply with a zero count means no codes were reported for that category.

Both versions support 13 Mode 01 signals, three support masks and Modes 03, 07 and 0A with up to 64 codes per category. Version 2.1 also accepts `221040`, `221041` and `2210BC`. The dongle addresses 7E0 and listens to 7E8 on 11-bit, 500 kbit/s CAN. It can issue a fixed flow-control message for a validated multi-frame fault reply. It cannot clear faults, scan other modules, code the car or flash the ECU. Diagnostics still use one open BLE connection without a PIN. A nearby Bluetooth client can request the same limited readings when the gauge is disconnected.

## Future Bluetooth updates

Use this Windows computer and account. Keep the entire Gauge folder, especially the ignored `private` directory. It holds the verified adapter address and the Windows-protected owner signing key. Losing the key or Windows profile can require opening the case again. Never share the private folder or flash backups.

Park the car, stop the engine, ensure steady power for the whole transfer, and switch off the gauge. Avoid starting the car or changing ignition state during a transfer. Never connect vehicle and USB power together. The update service has no ECU operations. Close the browser logger before using it.

From a PowerShell window in the Gauge folder, these commands inspect the device and test the 2.1 transfer without writing flash. Omitting `-Image` on a test still selects the original 2.0 file.

```powershell
.\tools\dongle.ps1
.\tools\dongle.ps1 -Action test -Image .\build\c3-ota\tt8s-c3-2.1.bin
```

Use the following workflow only for a reviewed **new** C3 application built with the same verification key. Each install signs the selected file locally. A signature authorizes the selected code, so only use a trusted build.

```powershell
.\tools\build_c3.ps1
.\tools\dongle.ps1 -Action test -Image .\build\c3-ota\tt8s-c3.bin
```

**The first real wireless installation will replace the original inactive Wi-Fi app, starting with the first data block.** The factory backup on disk remains available. Wait for the dry run to succeed. When ready to replace the inactive app, run the following once.

```powershell
.\tools\dongle.ps1 -Action install -Image .\build\c3-ota\tt8s-c3.bin -OverwriteInactive
```

The updater authenticates the operation, fresh challenge, length and file SHA-256 with an owner P-256 signature. The dongle writes to the inactive slot only, verifies the image and reads it back before selecting it. The client reconnects after reboot and checks the active slot and full file hash. If interrupted, disconnect and check status before retrying. The original bootloader is preserved. Automatic recovery from an installed app that fails to start is unverified. Keep USB physically accessible if practical. See the [ESP-IDF OTA overview](https://docs.espressif.com/projects/esp-idf/en/v5.5/esp32c3/api-reference/system/ota.html).

## 2.0 installation record · 23 December 2026

The board was powered by USB alone. Before updating, two 4 MiB flash reads matched. The old app matched the saved TT8S BLE 1.1 image. The USB installation wrote only the 2.0 application at 0x150000. All other sectors, including the bootloader, partition map, settings, app0 and filesystem, were unchanged in the full readback.

| File | SHA-256 |
| --- | --- |
| `backups/c3-before-ota/pre-2.bin` | `23d47d154aa28b7ab514562959b2ea8d8d16074c626a07ef4d6d13a91a4d66d1` |
| `build/c3-ota/tt8s-c3-2.0.bin` | `ed12b6733040bf2245f5d75e43bdc13fd497e8858af55dfc1956ffe6a96acd05` |

After restart, a Windows BLE client confirmed the active application hash, identity, protocol and gauge and browser setup commands. Engine queries and all three fault modes correctly returned no data off the car. The dongle rejected an invalid signature and an incomplete transfer. Cancellation and disconnection during a test both returned it to an idle state.

The 515,536-byte image transferred over Bluetooth and passed the on-device SHA-256 check in test mode in about 4½ minutes. The flash write and boot switch for a future wireless install were simulated only, preserving the on-board factory app. Software tests cover simulated CAN frames and browser fault decoding. Vehicle readings and the physical round display connection with 2.0 remain untested. The [original bench record](usb-bench.md) lists the factory files.
