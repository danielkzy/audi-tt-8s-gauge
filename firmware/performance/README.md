# TT 8S Performance · P1

P1 is a display update for the 360 × 360 HW3 gauge running **TT 8S CHHC** with the existing TT8S BLE 2.0 dongle. The CHHC profile contains 13 engine readings. P1 exposes all 13 as TEMP and INFO choices and adds calculated boost. The dongle, profile and saved row choices stay unchanged.

## Using the screen

From **SYSTEM**, swipe **right** on the standard carousel. From **CHART**, swipe **left**. Tap the new page to alternate between the two views. The short line at the bottom shows the selected view. A restart resets this view to BOOST. The page takes the place of the tyre screen. The wheel pairing option is also hidden.

| BOOST | IGNITION |
| --- | --- |
| ![Simulated boost](preview/boost.png) | ![Simulated ignition](preview/ignition.png) |
| Manifold pressure relative to atmosphere in bar, RPM, intake temperature, MAP and BARO | Spark advance in degrees, RPM, intake temperature and bank 1 fuel trims |

Both previews use synthetic readings from the LVGL test. They are examples only.

- To start here automatically, swipe down from **SYSTEM** and choose **PERFORMANCE** under **BOOT PAGE**. Select **INFO** to restore the previous startup page.
- Swipe down on **TEMP** or **INFO** to choose each field. Swipe up beside the rollers to return. For a practical three-row setup, try **BOOST / IAT / OIL**. If oil temperature is unavailable, try **CLT**.
- The chart and needle pages offer boost in their source lists under **BST** with CHHC loaded. Their standard scale and the TEMP and INFO boost readout use tenths of a bar. The Performance page uses hundredths.
- The original **AFR** and **OILP** choices are for other profiles. CHHC provides neither air–fuel ratio nor oil pressure. **OIL** means oil temperature.

## Readings

| Selector | Meaning | Units |
| --- | --- | --- |
| BOOST | (MAP − BARO) ÷ 100 | bar relative |
| MAP | Intake manifold absolute pressure | kPa |
| BARO | Atmospheric absolute pressure | kPa |
| SPARK | Ignition timing advance | degrees |
| STFT / LTFT | Short-term and long-term fuel trims for bank 1 | % |
| RPM / SPEED | Engine speed and road speed | rpm / km/h |
| CLT / IAT / OIL | Coolant, intake air and engine oil temperatures | °C |
| TPS / LOAD | Throttle position and calculated engine load | % |
| BAT | ECU supply voltage | V |

On BOOST, negative pressure means manifold vacuum. The arc covers −1 to +2 bar. On IGNITION, it covers −64 to +64 degrees. The white mark is zero. Cyan shows negative values and amber shows positive values. The colors do not designate safe limits. Ignition advance is separate from knock retard.

A disconnected gauge shows **NO SIGNAL**. When connected, individual fields show dashes until fresh replies arrive. Both pressure signals must come from the current connection. The display accepts 1–254 kPa for each pressure. A reading at the 255 kPa limit is suppressed because the actual pressure could be higher. The display never assumes a fixed atmospheric pressure. The CHHC profile requests MAP every 400 ms and BARO every 5 seconds. The display may need several seconds to acquire both. The result is a sampled reading and may miss a short peak.

## Implementation and tests

[build.py](build.py) stages the overlay against the local R1a tree under `%LOCALAPPDATA%\TT8S`. It compares the SDK settings, partition layout, firmware version, size and appended application hash. It builds a display image only. The source R1a project, vendor checkout and boot media stay intact.

[tt_perf_data.c](tt_perf_data.c) reads the existing signal store, gates readings by link state and age, and computes signed pressure. [tt_performance.c](tt_performance.c) renders the touch page. [navigation.py](navigation.py) updates the default carousel, boot choices and pairing menu. [row_choices.py](row_choices.py) reserves five additional TEMP and INFO row IDs without resizing the alarm, chart or persistent settings structures.

Run the following from Gauge on this workstation. The preview uses the local rotation UI test's compiled LVGL objects. The last command builds the application without connecting to a device.

```powershell
.\.venv\Scripts\python.exe -B firmware/performance/test_perf_data.py
.\.venv\Scripts\python.exe -B firmware/performance/test_row_choices.py
.\.venv\Scripts\python.exe -B firmware/performance/test_navigation.py
.\.venv\Scripts\python.exe -B firmware/performance/preview.py
& "$env:LOCALAPPDATA/TT8S/s3env/Scripts/python.exe" -B firmware/performance/build.py
```

See the [USB bench record](../../docs/usb-bench.md) for installation and verification. The only readings confirmed in the car so far are RPM and coolant. When parked and connected, verify the actual responses on both views. A comparison of MAP and BARO with the ignition on and engine stopped is useful if the ECU responds in that state.
