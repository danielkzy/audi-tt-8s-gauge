# Build and verification

The latest [C3 installation record](dongle.md) covers TT8S BLE 2.0. The [2.1 candidate](ea888.md) adds three fixed service 22 reads. Build with `tools/build_c3.ps1` in this Windows environment. Keep the archived 2.0 and 2.1 binaries separate from the rebuild output `build/c3-ota/tt8s-c3.bin`. Never use the generic PlatformIO upload target.

The [USB bench record](usb-bench.md) covers the installed kit. This checkout now includes a separate C3 project in [firmware/tt8s-c3](../firmware/tt8s-c3/) and a [USB profile tool](../tools/display_profile.py). The optional upstream build and publishing notes below predate the bench session. Some of the Python helpers described below are absent from this copy.

This repository holds the TT profiles, a standalone offline demo and optional BLE logger, tests and the V3 build settings. The seller's [upstream project](https://github.com/steveEcode/obd_brz_gauge/tree/1933b81d8d61ec93784f36cdef67cb983c0074f9) is separately licensed under GPLv3 and stays in its own checkout. The upstream reference here is the revision used to validate our files. The seller has not confirmed the version on the shipped display.

## Source map

| Path | Purpose |
| --- | --- |
| `app/core.js` | PID definitions, firmware RPN rules, reply parser, support-mask discovery, pressure calculation and CSV |
| `app/ble.js` | Single-client transport, command allowlist enforcement, serial polling and timeouts |
| `app/ui.js`, `app/style.css`, `app/index.template.html` | Screen, mode separation and downloads |
| `tools/generate.js` | Produces the three fixed JSON profiles and the self-contained HTML |
| `firmware/` | C3 source, pinned V3 settings and the optional U2 display overlay |
| `hardware/obd-c3.json` | Seller-specified C3 wiring and distinct unknown firmware fields. No runtime overrides |
| `tests/` | Node tests, simulated BLE and component tests, C harness for the upstream compiler |

Change source files, then regenerate and test.

```sh
node tools/generate.js
node tools/generate.js --check
node --test tests/core.test.js tests/page.test.js
```

The [adapter check](adapter.md) has its own allowlist for `ATI` and `ATDPN` and cannot enter the polling loop. Standard logging requests only advertised Mode 01 PIDs in its fixed list. Opting into EA888 adds a firmware check and the three independent reads in `TT.extra`. These bypass the Mode 01 support masks. Setup commands affect the adapter settings. Some ELM implementations save the protocol selected by `ATSP6`. The polling loop sends one query at a time with a 100 ms minimum gap. Readings are asynchronous. Live mode drops an optional signal after three consecutive misses and stops on repeated loss of standard engine data. Timings are conservative test values. No rates are guaranteed. The gauge firmware uses its own serial scheduler.

## Local 2.1 tests

Run from the Gauge directory on this Windows build machine. No hardware is needed.

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests
.\.venv\Scripts\python.exe -B firmware/unbranded/test_u2.py
.\tools\test_engine.ps1
```

The engine test compiles the local SkyGauge validator, scheduler, C3 interpreter and CAN driver with the mock TWAI bus. It exercises First Check, Extended and both responding and silent EA888 channels. See [the display notes](../firmware/unbranded/README.md) for U2 source preparation. The optional fresh-checkout directions below refer to earlier upstream tooling.

## Check the profiles with the actual upstream code

Use a host with Python 3.10+, jsonschema 4, Node.js 20+, Git and a C99 compiler. Run these in a fresh project directory. Dependency checkouts stay under ignored `vendor/`.

```sh
git clone --no-checkout https://github.com/steveEcode/obd_brz_gauge.git vendor/skygauge
git -C vendor/skygauge checkout --detach 1933b81d8d61ec93784f36cdef67cb983c0074f9
git clone --branch v1.7.18 --depth 1 https://github.com/DaveGamble/cJSON.git vendor/cjson
python3 tools/check_upstream.py vendor/skygauge vendor/cjson --all
```

The script checks both shipped profiles against the JSON Schema. It compiles the upstream C validator and RPN engine with cJSON, checks the compiled profile structure, and evaluates sample payloads. The optional exhaustive run generates all 2,048 subsets of 11 optional channels with RPM and coolant fixed. Each goes through that C engine in a temporary directory. These checks verify the file format and formulas. Physical BLE, the screen, the vehicle and the full ESP-IDF image need separate testing.

## Optional display build

For the S3 V3 use the pinned revision, ESP-IDF 5.5.3 and V3 defaults described in the [USB bench record](usb-bench.md). Configure and verify the target and generated settings before building. The TT JSON is installed separately through a compatible vehicle importer.

Keep the original device software until you have tested recovery options. Do not use an arbitrary release binary as a backup.

## GitHub

Use a private repository named `audi-tt-8s-gauge`. If you already have the repo, use the normal clone workflow. If you only have the source ZIP and no online repo, its optional one-time helper is `python tools/publish_private.py`. It uses local Git and an authenticated [GitHub CLI](https://cli.github.com/manual/gh_repo_create). It displays the destination, requires a matching name and publishes only the named source files. It does not update an existing repository or request any credentials from you in chat. Use a fresh clone for later edits.

## References

- [Gauge vehicle import and activation](https://github.com/steveEcode/obd_brz_gauge/blob/1933b81d8d61ec93784f36cdef67cb983c0074f9/docs/VEHICLES.en.md)
- [Gauge BLE implementation](https://github.com/steveEcode/obd_brz_gauge/blob/1933b81d8d61ec93784f36cdef67cb983c0074f9/main/bsp_obd_dsp/elm327_ble_client.c)
- [OBD-II standard PID scaling table](https://www.csselectronics.com/pages/obd2-pid-table-on-board-diagnostics-j1979)
- [Chrome Web Bluetooth prerequisites](https://developer.chrome.com/docs/capabilities/bluetooth)
