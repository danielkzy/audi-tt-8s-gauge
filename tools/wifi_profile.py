"""Install only TT 8S CHHC on this kit's R1a or P1 display via its local Wi-Fi API.

From Gauge: python -m tools.wifi_profile --suffix ABCD --join --install-extended
Omit --join when already on the display's network. Default is read only.
"""
import argparse
import hashlib
import http.client
import json
import re
import sys

from .display_profile import (DisplayError, EXTENDED, EXTENDED_HASH, EXTENDED_ID,
                              FIRST_HASH, FIRST_ID, encode)

HOST = "192.168.4.1"
BUILD = "1933b81d-U1-C06a-R1a"
VEHICLES = "/api/v1/vehicles"


def exchange(path, token=None, body=None):
    # Direct connection only. Never follow redirects, log the token or retry POSTs.
    headers = {"Connection": "close"}
    if token:
        headers["X-OTA-Token"] = token
    if body is not None:
        headers["Content-Type"] = "application/json"
    conn = http.client.HTTPConnection(HOST, 80, timeout=7)
    try:
        conn.request("GET" if body is None else "POST", path,
                     None if body is None else encode(body), headers)
        response = conn.getresponse()
        if response.status != 200:
            raise DisplayError(f"{path} returned HTTP {response.status}.")
        raw = response.read(65537)
        if len(raw) > 65536:
            raise DisplayError(f"Unexpectedly large response from {path}.")
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise DisplayError(f"Unexpected response from {path}.")
        return data
    except (OSError, http.client.HTTPException, ValueError, RecursionError) as exc:
        raise DisplayError(f"No valid reply from {path}. Check the gauge before retrying.") from exc
    finally:
        conn.close()


def check_profile(profile, expected):
    if hashlib.sha256(encode(profile)).hexdigest() != expected:
        raise DisplayError("Profile content differs from the verified copy. Stopped.")


def run(ssid, install=False):
    if not re.fullmatch(r"OBD-Gauge-OTA-[0-9A-F]{4}", ssid):
        raise DisplayError("Use the exact gauge hotspot name.")
    session = exchange("/ota/discover")
    token = session.get("token")
    if (session.get("ssid") != ssid or session.get("ip") != HOST or session.get("port") != 80
            or not isinstance(token, str) or not re.fullmatch(r"[0-9a-f]{16}", token)):
        raise DisplayError("The hotspot does not match this display session.")
    info = exchange("/api/v1/info", token)
    if (info.get("ok") is not True or info.get("ssid") != ssid
            or info.get("firmware", {}).get("build") not in (BUILD, BUILD + "-P1")
            or info.get("board", {}).get("variant") != "obd_brz_gauge"
            or info.get("config", {}).get("mounted") is not True):
        raise DisplayError("Expected the R1a or P1 gauge with its configuration storage mounted.")

    def inventory():
        status = exchange(VEHICLES, token)
        if (status.get("ok") is not True or status.get("safe_mode") is not False
                or not isinstance(status.get("vehicles"), list)):
            raise DisplayError("Gauge vehicle list unavailable or in safe mode.")
        entries = {v["id"]: v for v in status["vehicles"]}
        if FIRST_ID not in entries or status.get("active") not in (FIRST_ID, EXTENDED_ID, "obd2.generic"):
            raise DisplayError("Unexpected vehicle setup on this gauge.")
        return status["active"], entries

    active, entries = inventory()
    check_profile(exchange(f"{VEHICLES}/{FIRST_ID}", token), FIRST_HASH)
    print(f"Verified {info['firmware']['build']} and First Check. Running profile is {active}.", flush=True)
    if EXTENDED_ID in entries:
        check_profile(exchange(f"{VEHICLES}/{EXTENDED_ID}", token), EXTENDED_HASH)
        print("CHHC profile already installed and verified.", flush=True)
    if not install:
        return
    if any(v.get("pending") and key != EXTENDED_ID for key, v in entries.items()):
        raise DisplayError("Another profile is already selected for the next boot.")
    if active == EXTENDED_ID:
        print("CHHC already running. Swipe out of OTA to resume Bluetooth.")
        return
    if EXTENDED_ID not in entries:
        profile = json.loads(EXTENDED.read_bytes())
        check_profile(profile, EXTENDED_HASH)
        reply = exchange(VEHICLES, token, profile)
        if (reply.get("ok") is not True or reply.get("id") != EXTENDED_ID or reply.get("issues") != []
                or any(type(reply.get(k)) is not int or reply[k] != 0 for k in ("errors", "warnings"))):
            raise DisplayError("CHHC did not pass installation checks. Activation skipped.")
        check_profile(exchange(f"{VEHICLES}/{EXTENDED_ID}", token), EXTENDED_HASH)
        print("CHHC installed with no warnings. Readback matched.", flush=True)
    if not entries.get(EXTENDED_ID, {}).get("pending"):
        reply = exchange(VEHICLES + "/activate", token, {"id": EXTENDED_ID})
        if (reply.get("ok") is not True or reply.get("pending") != EXTENDED_ID
                or reply.get("reboot_required") is not True):
            raise DisplayError("Activation unconfirmed. Reboot skipped.")
    _, entries = inventory()
    if entries.get(EXTENDED_ID, {}).get("pending") is not True:
        raise DisplayError("Next boot selection unconfirmed. Reboot skipped.")
    print("Confirmed CHHC for next boot. Requesting display reboot.", flush=True)
    if exchange("/api/v1/reboot", token, {}).get("ok") is not True:
        raise DisplayError("Could not confirm the display reboot. Check VEHICLE.")
    print("Reboot acknowledged. Check TT 8S CHHC under VEHICLE after restart.", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--suffix", required=True, help="Four characters shown after OBD-Gauge-OTA-")
    parser.add_argument("--join", action="store_true", help="Temporarily switch Windows Wi-Fi")
    parser.add_argument("--install-extended", action="store_true", help="Install, activate and reboot")
    args = parser.parse_args()
    if not re.fullmatch("[0-9a-fA-F]{4}", args.suffix):
        parser.error("Expected four hexadecimal characters from the gauge.")
    ssid = "OBD-Gauge-OTA-" + args.suffix.upper()
    try:
        if args.join:
            from .gauge_wifi import on_gauge_wifi
            on_gauge_wifi(ssid, lambda: run(ssid, args.install_extended))
        else:
            run(ssid, args.install_extended)
    except (DisplayError, RuntimeError) as exc:
        print(f"Stopped. {exc}", file=sys.stderr)
        return 1
    except (OSError, KeyError, TypeError, AttributeError, ValueError) as exc:
        print(f"Unexpected local or device error ({type(exc).__name__}). Check VEHICLE.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
