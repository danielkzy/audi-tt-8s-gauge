# Audi TT 8S · Gauge and engine log

2015 TT quattro · 2.0 TFSI CHHC · six-speed DQ250 · one 1.85″ round screen

This is a companion project for the seller's ESP32-C3 OBD adapter and the ESP32-S3 display. It keeps the upstream gauge firmware separate. The profiles and browser tool use **read-only Mode 01 engine requests**. They send diagnostic queries, so this is active polling. They never clear faults, code modules, adapt the gearbox or write ECU software.

## Start here

1. Download **[TT8S.html](TT8S.html)** and open the saved file in a browser. Select **Run demo**. The example readings are synthetic. Select **Stop demo** and **Save CSV** to inspect the format. No install, login or network is needed for this test.
2. Review the [C3 board details and bench check](docs/adapter.md). If the seller confirms USB-only operation, leave the C3 unplugged from the car and choose **Check adapter only**. The page reads the adapter ID and current protocol via Bluetooth, then disconnects. Confirm the adapter supports ELM327 BLE protocol 6 before following the [in-car checklist](docs/bring-up.md).
3. Start with the display as delivered. If it supports SkyGauge vehicle imports, use **[TT 8S First Check](profiles/tt8s-first.vehicle.json)** for RPM and coolant. Import and activation are separate steps on the display. This file is a configuration, never a flash image.
4. To log on a phone or computer, disconnect the display from the adapter and use **Connect to car** in the saved page. Live mode selects protocol 6 on the adapter and requires Web Bluetooth. Save the CSV and the automatically matched profile after readings stabilize. Check them before relying on them.

**Status** · Host-tested profiles and simulated Bluetooth. The [C3 map](hardware/obd-c3.json) records the seller's hardware specifications. The 1 Mbps listing is separate from the 500 kbit/s selected for the TT. The installed firmware, USB-only power, actual board revisions and readings on this car remain unverified. There is no prebuilt flash image here.

## Choose a profile

| Profile | Use | Requests |
| --- | --- | --- |
| [First Check](profiles/tt8s-first.vehicle.json) | Confirm the engine connection | RPM, coolant |
| Matched | Preferred after a live test. **Save gauge profile** generates it locally | Only advertised channels with at least two valid responses, including RPM and coolant |
| [CHHC extended](profiles/tt8s-extended.vehicle.json) | Reference template for all candidate channels | 13 standard engine PIDs, some optional |

All three disable automatic generic signal inheritance. They assume ISO 15765-4, 11-bit 500 kbit/s, engine request header `7E0`. Each profile also includes a `0100` connection check. The dashboard expects `7E8` replies. We still need to verify those settings on the actual car.

## What the numbers mean

| Reading | Mode 01 PID | Notes |
| --- | --- | --- |
| RPM, vehicle speed | 0C, 0D | Engine rpm and km/h |
| Coolant, oil, intake air | 05, 5C, 0F | °C. Oil availability depends on the ECU |
| Absolute manifold, barometric | 0B, 33 | kPa. The browser calculates relative manifold pressure only with both readings fresh |
| ECU supply | 42 | CSV in mV, screen tool in V |
| Throttle, calculated load | 11, 04 | Percent. Throttle is not a physical gap measurement |
| Ignition advance | 0E | Degrees. Does not identify individual cylinder corrections |
| Short and long trims | 06, 07 | Bank 1, percent |

The dashboard derives relative manifold pressure in bar as `(MAP − BARO) / 100`. Negative values are vacuum. It hides the derived reading at the single-byte sensor limit. Requested turbo pressure needs a separate measurement. The gauge template keeps both raw sensors separate. Some gauge themes show only built-in fields. Custom fields need a compatible theme.

**Pending real data** · DSG temperature, direct gear, requested boost, misfire counters and cylinder-specific timing corrections require separately verified Audi measurements. No guessed identifiers, gear ratios, alarm limits or Subaru values are present. Standard oil temperature does not measure oil level.

## Development

Use Node.js 20 or newer. No npm packages are needed.

```sh
node --test tests/core.test.js tests/page.test.js
node tools/generate.js --check
```

[Build and verification notes](docs/development.md) cover the pinned firmware, V3 settings, optional clean private GitHub upload, upstream test engine and further work. Keep raw logs, backup images, vendor files and vehicle identifiers out of Git.
