"""SkyGauge USB management v1 for the round S3 display. Requires pyserial.

python tools/display_profile.py --port COM4                 # hello only
python tools/display_profile.py --port COM4 --install-first # install, activate, reboot
python tools/display_profile.py --port COM4 --install-extended # TT 8S CHHC, standard Mode 01
python tools/display_profile.py --port COM4 --install-ea888 # optional 16-channel 2.1 profile

Framing follows bootmedia_serial.c and device_serial_rpc.c at 1933b81d8d61.
"""
import argparse
import hashlib
import json
import secrets
import struct
import sys
import time
import zlib
from pathlib import Path


FIRST = Path(__file__).resolve().parents[1] / "profiles" / "tt8s-first.vehicle.json"
FIRST_ID = "custom.tt8s.first"
# Pin the actual read-only profile, independent of whitespace or object key order.
FIRST_HASH = "281e213d4ae5e162b8433c0e862b1fbc9b8014d3ddaf0cd3ee7ba6f000e02531"
EXTENDED = FIRST.with_name("tt8s-extended.vehicle.json")
EXTENDED_ID = "custom.tt8s.extended"
EXTENDED_HASH = "667d71d507488540dd4b44559be96085d0e8d3408b83ae3d7b9926b02e1a008b"
EA888 = FIRST.with_name("tt8s-ea888.vehicle.json")
EA888_ID = "custom.tt8s.ea888"
EA888_HASH = "93b8c216f4ccf50b744a6144c1f1cbbc626907f1eb5b221129abd1aa0dd124ec"
HEADER = struct.Struct("<4sBBHII")
BEGIN_RPC, DATA, END = 6, 2, 3


class DisplayError(Exception):
    pass


def encode(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode("utf-8")


class Display:
    def __init__(self, port):
        self.port = port
        self.sequence = secrets.randbelow(65536)
        self.tx = self.rx = self.acks = self.retries = 0
        self.stage = "hello"

    def stats(self):
        return (f"USB sent {self.tx} bytes, received {self.rx} bytes, "
                f"{self.acks} acknowledgements, {self.retries} retries.")

    def _receive(self, command, deadline):
        # Ignore console text and stale replies. Never print raw serial bytes.
        target = struct.pack("<4sBBH", b"OBDS", 1, command | 0x80, self.sequence)
        buf = bytearray()
        while time.monotonic() < deadline:
            chunk = self.port.read(min(1024, self.port.in_waiting or 1))
            self.rx += len(chunk)
            buf.extend(chunk)
            start = buf.find(target)
            if start < 0:
                del buf[:-(len(target) - 1)]
                continue
            del buf[:start]
            if len(buf) < HEADER.size:
                continue
            size, crc = struct.unpack_from("<II", buf, 8)
            if not 5 <= size <= 65536:
                raise DisplayError("Invalid USB reply size.")
            if len(buf) >= HEADER.size + size:
                payload = buf[HEADER.size:HEADER.size + size]
                if zlib.crc32(payload) != crc:
                    raise DisplayError("USB reply checksum failed.")
                return payload
        return None

    def _frame(self, command, payload, expected):
        self.sequence = (self.sequence + 1) & 0xffff
        packet = HEADER.pack(b"OBDS", 1, command, self.sequence, len(payload),
                             zlib.crc32(payload)) + payload
        # Same sequence and bytes on timeout. The receiver replays its last
        # reply, including the JSON from END, without rerunning the operation.
        tries = 6 if self.stage == "hello" else 2
        for attempt in range(tries):
            self.retries += int(attempt > 0)
            sent = self.port.write(packet)
            self.tx += sent
            if sent != len(packet):
                raise DisplayError("Incomplete USB write.")
            ack = self._receive(command, time.monotonic() + 5)
            if ack is None:
                continue
            self.acks += 1
            status, received = struct.unpack_from("<BI", ack)
            if status == 1 and command == BEGIN_RPC:
                raise DisplayError("USB management unavailable or busy. Check the display version and retry after 30 seconds.")
            if status:
                raise DisplayError(f"Display rejected USB command {command} with status {status}.")
            if received != expected:
                raise DisplayError("Display acknowledged an unexpected byte count.")
            return ack[5:]
        raise DisplayError("No matching USB reply. Check the S3 display port and USB management support.")

    def rpc(self, op, **args):
        self.stage = op
        data = encode({"op": op, **args})
        if not 1 <= len(data) <= 16448:
            raise DisplayError("Request exceeds the display's USB limit.")
        self._frame(BEGIN_RPC, struct.pack("<II32s", len(data), 0, hashlib.sha256(data).digest()), 0)
        for offset in range(0, len(data), 2048):
            block = data[offset:offset + 2048]
            self._frame(DATA, struct.pack("<I", offset) + block, offset + len(block))
        raw = self._frame(END, b"", len(data))
        try:
            reply = json.loads(raw.decode("utf-8"))
        except (ValueError, RecursionError) as exc:
            raise DisplayError("Invalid management reply.") from exc
        if not isinstance(reply, dict) or reply.get("ok") is not True:
            raise DisplayError(f"The display rejected {op}.")
        return reply


def run(display, install=False, *, extended=False, ea888=False):
    if sum((install, extended, ea888)) > 1:
        raise DisplayError("Select one display profile.")
    hello = display.rpc("hello")
    if type(hello.get("usb_management")) is not int or hello["usb_management"] != 1 \
            or type(hello.get("ota_active")) is not bool:
        raise DisplayError("Expected the SkyGauge v1 management handshake.")
    print(f"SkyGauge USB v1 responded. OTA is {'active' if hello['ota_active'] else 'off'}.", flush=True)
    if not (install or extended or ea888):
        return
    if hello["ota_active"]:
        raise DisplayError("Exit OTA mode on the display before installation.")
    if extended:
        path, profile_id, digest, label = EXTENDED, EXTENDED_ID, EXTENDED_HASH, "TT 8S CHHC"
    elif ea888:
        path, profile_id, digest, label = EA888, EA888_ID, EA888_HASH, "TT 8S EA888 test"
    else:
        path, profile_id, digest, label = FIRST, FIRST_ID, FIRST_HASH, "TT 8S First Check"
    try:
        profile = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError) as exc:
        raise DisplayError(f"Cannot read the {label} profile.") from exc
    if hashlib.sha256(encode(profile)).hexdigest() != digest:
        raise DisplayError(f"{label} profile changed. Review it before installation.")
    result = display.rpc("vehicle.install", profile=profile)
    if result.get("id") != profile_id:
        raise DisplayError("Unexpected installed profile ID. Activation skipped.")
    if type(result.get("warnings")) is not int or result["warnings"] != 0 or result.get("issues") != []:
        raise DisplayError("Profile installed with warnings or incomplete validation. Activation skipped.")
    print(f"Installed {label} without warnings.", flush=True)
    if display.rpc("vehicle.activate", id=profile_id).get("pending") != profile_id:
        raise DisplayError("Activation unconfirmed. Reboot skipped.")
    print(f"{label} is pending for the next boot.", flush=True)
    display.rpc("reboot")
    print("Display acknowledged the reboot request.")


def main():
    parser = argparse.ArgumentParser(description="Check the S3 SkyGauge display over native USB.",
                                     allow_abbrev=False)
    parser.add_argument("--port", required=True, help="S3 display port, e.g. COM4")
    choice = parser.add_mutually_exclusive_group()
    choice.add_argument("--install-first", action="store_true",
                        help="Install TT 8S First Check, activate it if clean, and reboot the display")
    choice.add_argument("--install-extended", action="store_true",
                        help="Install TT 8S CHHC for BLE 2.0 or 2.1, activate if clean, and reboot")
    choice.add_argument("--install-ea888", action="store_true",
                        help="Install experimental TT 8S EA888 for BLE 2.1, activate if clean, and reboot")
    args = parser.parse_args()
    try:
        import serial
        from serial.tools import list_ports
    except ImportError:
        parser.error("Install pyserial or use the project Python environment.")
    display = None
    try:
        selected = next((p for p in list_ports.comports() if p.device.casefold() == args.port.casefold()), None)
        if not selected or (selected.vid, selected.pid) != (0x303A, 0x1001):
            raise DisplayError("Select the display's native Espressif USB Serial/JTAG port.")
        port = serial.Serial(port=None, baudrate=115200, timeout=0.1, write_timeout=3)
        port.dtr = port.rts = False
        port.port = selected.device
        with port:
            display = Display(port)
            run(display, args.install_first, extended=args.install_extended, ea888=args.install_ea888)
        return 0
    except (DisplayError, OSError) as exc:
        stage = display.stage if display else "opening port"
        detail = str(exc) if isinstance(exc, DisplayError) else "USB I/O failed. Check the cable and close other serial clients."
        print(f"Stopped during {stage}. {detail}", file=sys.stderr)
        return 1
    finally:
        if display:
            print(display.stats(), flush=True)


if __name__ == "__main__":
    sys.exit(main())
