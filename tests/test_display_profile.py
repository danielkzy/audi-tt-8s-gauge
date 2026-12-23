"""No hardware needed. Run from Gauge with python -m unittest discover -s tests."""
import hashlib
import io
import json
import struct
import unittest
from contextlib import redirect_stdout
from types import SimpleNamespace
from unittest.mock import patch

from tools import display_profile as usb


def crc32(data):
    # Reflected CRC-32 as used by esp_rom_crc32_le(0, ...).
    value = 0xffffffff
    for byte in data:
        value ^= byte
        for _ in range(8):
            value = (value >> 1) ^ (0xedb88320 if value & 1 else 0)
    return value ^ 0xffffffff


class Receiver:
    """Subset of bootmedia_serial.c and device_serial_rpc.c for these operations."""

    def __init__(self):
        self.out = bytearray()
        self.calls = []
        self.replies = {
            "hello": {"ok": True, "usb_management": 1, "ota_active": False},
            "vehicle.install": {"ok": True, "id": usb.FIRST_ID, "warnings": 0, "issues": []},
            "vehicle.activate": {"ok": True, "pending": usb.FIRST_ID},
            "reboot": {"ok": True},
        }
        self.last = None
        self.drop_end_once = self.corrupt = self.bad_count = False
        self.status = 0

    @property
    def in_waiting(self):
        return len(self.out)

    def read(self, n):
        n = min(n, 3)
        block = bytes(self.out[:n])
        del self.out[:n]
        return block

    def write(self, packet):
        magic, version, cmd, seq, length, checksum = struct.unpack("<4sBBHII", packet[:16])
        payload = packet[16:]
        assert (magic, version, length, checksum) == (b"OBDS", 1, len(payload), crc32(payload))
        if self.last == packet:
            self.out.extend(self.ack)
            return len(packet)
        extra = b""
        if cmd == 6:
            self.data = bytearray()
            self.total, reserved, self.digest = struct.unpack("<II32s", payload)
            assert reserved == 0 and 0 < self.total <= 16448
        elif cmd == 2:
            assert 5 <= len(payload) <= 4100 and struct.unpack("<I", payload[:4])[0] == len(self.data)
            self.data.extend(payload[4:])
        elif cmd == 3:
            assert not payload and len(self.data) == self.total
            assert hashlib.sha256(self.data).digest() == self.digest
            request = json.loads(self.data)
            self.calls.append(request)
            extra = json.dumps(self.replies[request["op"]]).encode()
        else:
            raise AssertionError("Unexpected command")
        body = struct.pack("<BI", self.status, len(self.data) + self.bad_count) + extra
        self.ack = struct.pack("<4sBBHII", b"OBDS", 1, cmd | 128, seq, len(body),
                               crc32(body) ^ self.corrupt) + body
        self.last = packet
        if cmd == 3 and self.drop_end_once:
            self.drop_end_once = False
        else:
            self.out.extend(b"private log OBDStext\r\n" + self.ack)
        return len(packet)


class DisplayTests(unittest.TestCase):
    def setUp(self):
        self.device = Receiver()
        self.client = usb.Display(self.device)
        self.log = io.StringIO()
        output = redirect_stdout(self.log)
        output.__enter__()
        self.addCleanup(output.__exit__, None, None, None)

    def test_default_hello_only(self):
        usb.run(self.client)
        self.assertEqual(self.device.calls, [{"op": "hello"}])
        self.assertEqual(self.client.acks, 3)
        self.assertNotIn("private log", self.log.getvalue())

    def run_cli(self, *options, profile_id=usb.FIRST_ID):
        class TestPort(Receiver):
            opened = False

            def __enter__(self):
                self.opened = True
                return self

            def __exit__(self, *args):
                self.opened = False

            def write(self, packet):
                if not self.opened:
                    raise OSError("Port closed before handshake")
                return super().write(packet)

        port = TestPort()
        port.replies["vehicle.install"]["id"] = profile_id
        port.replies["vehicle.activate"]["pending"] = profile_id
        info = SimpleNamespace(device="COM_TEST", vid=0x303A, pid=0x1001)
        tools = SimpleNamespace(list_ports=SimpleNamespace(comports=lambda: [info]))
        serial = SimpleNamespace(Serial=lambda **kw: port, tools=tools)
        with patch.dict("sys.modules", {"serial": serial, "serial.tools": tools}), \
                patch("sys.argv", ["display_profile.py", "--port", info.device, *options]):
            self.assertEqual(usb.main(), 0)
        self.assertFalse(port.opened)
        return port.calls

    def test_cli_keeps_port_open_through_handshake(self):
        self.assertEqual(self.run_cli(), [{"op": "hello"}])

    def test_cli_extended_installs_only_standard_chhc_profile(self):
        calls = self.run_cli("--install-extended", profile_id="custom.tt8s.extended")
        profile = json.loads(usb.EXTENDED.read_bytes())
        self.assertEqual(calls, [
            {"op": "hello"},
            {"op": "vehicle.install", "profile": profile},
            {"op": "vehicle.activate", "id": "custom.tt8s.extended"},
            {"op": "reboot"},
        ])
        self.assertEqual(profile["name"], "TT 8S CHHC")
        self.assertEqual(profile["bus"]["hdr"], "7E0")
        self.assertEqual(len(profile["signals"]), 13)
        requests = {s["id"]: s["src"][0]["req"] for s in profile["signals"]}
        self.assertTrue(all(cmd.startswith("01") for cmd in requests.values()))
        self.assertEqual(requests["obd.oil_temp"], "015C")
        self.assertEqual(requests["obd.intake_temp"], "010F")
        self.assertEqual(requests["obd.coolant_temp"], "0105")

    def test_extended_rejects_mixed_or_substituted_profiles(self):
        for other in ({"install": True}, {"ea888": True}):
            with self.assertRaises(usb.DisplayError):
                usb.run(self.client, extended=True, **other)
        self.assertEqual(self.device.calls, [])
        with patch.object(usb, "EXTENDED", usb.EA888), self.assertRaises(usb.DisplayError):
            usb.run(self.client, extended=True)
        self.assertEqual(self.device.calls, [{"op": "hello"}])
        with self.assertRaises(usb.DisplayError):
            usb.run(self.client, extended=True)
        self.assertEqual(self.device.calls[-1]["op"], "vehicle.install")

    def test_install(self):
        self.client.sequence = 65535
        usb.run(self.client, True)
        self.assertEqual(self.device.calls, [
            {"op": "hello"},
            {"op": "vehicle.install", "profile": json.loads(usb.FIRST.read_bytes())},
            {"op": "vehicle.activate", "id": usb.FIRST_ID},
            {"op": "reboot"},
        ])
        self.assertEqual(self.client.acks, 12)

    def test_ea888_uses_its_own_pinned_profile_and_id(self):
        self.device.replies["vehicle.install"]["id"] = usb.EA888_ID
        self.device.replies["vehicle.activate"]["pending"] = usb.EA888_ID
        usb.run(self.client, ea888=True)
        profile = json.loads(usb.EA888.read_bytes())
        self.assertEqual(len(profile["signals"]), 16)
        self.assertEqual(self.device.calls, [
            {"op": "hello"},
            {"op": "vehicle.install", "profile": profile},
            {"op": "vehicle.activate", "id": usb.EA888_ID},
            {"op": "reboot"},
        ])

    def test_ea888_never_activates_a_substituted_profile(self):
        with self.assertRaises(usb.DisplayError):
            usb.run(self.client, ea888=True)
        self.assertEqual([c["op"] for c in self.device.calls], ["hello", "vehicle.install"])
        with patch.object(usb, "EA888_HASH", usb.FIRST_HASH), self.assertRaises(usb.DisplayError):
            usb.run(self.client, ea888=True)
        self.assertEqual(self.device.calls[-1]["op"], "hello")
        with self.assertRaises(usb.DisplayError):
            usb.run(self.client, True, ea888=True)

    def test_unsupported_or_ota(self):
        for key, value in [("usb_management", 2), ("ota_active", True)]:
            self.device = Receiver()
            self.device.replies["hello"][key] = value
            with self.assertRaises(usb.DisplayError):
                usb.run(usb.Display(self.device), True)
            self.assertEqual(self.device.calls, [{"op": "hello"}])

    def test_changed_profile(self):
        with patch.object(usb, "FIRST_HASH", "incorrect"), self.assertRaises(usb.DisplayError):
            usb.run(self.client, True)
        self.assertEqual(self.device.calls, [{"op": "hello"}])

    def test_reject_bad_install(self):
        for key, value in [("warnings", 1), ("issues", [{}]), ("id", "other"), ("ok", False)]:
            device = Receiver()
            device.replies["vehicle.install"][key] = value
            with self.assertRaises(usb.DisplayError):
                usb.run(usb.Display(device), True)
            self.assertEqual([c["op"] for c in device.calls], ["hello", "vehicle.install"])

    def test_activation_mismatch(self):
        self.device.replies["vehicle.activate"]["pending"] = "other"
        with self.assertRaises(usb.DisplayError):
            usb.run(self.client, True)
        self.assertEqual(self.device.calls[-1]["op"], "vehicle.activate")

    def test_bad_transport(self):
        for field in ("corrupt", "bad_count", "status"):
            device = Receiver()
            setattr(device, field, 1)
            with self.assertRaises(usb.DisplayError):
                usb.run(usb.Display(device), True)
            self.assertEqual(device.calls, [])

    def test_retry_identical_end_frame(self):
        self.device.drop_end_once = True
        with patch.object(usb.time, "monotonic", side_effect=(n / 20 for n in range(2000))):
            usb.run(self.client)
        self.assertEqual(self.device.calls, [{"op": "hello"}])
        self.assertEqual(self.client.retries, 1)


if __name__ == "__main__":
    unittest.main()
