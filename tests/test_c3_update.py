"""Offline C3 updater tests. No access to the adapter or deployed owner key."""

from contextlib import asynccontextmanager, redirect_stderr, redirect_stdout
import hashlib
import io
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import AsyncMock, patch

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec

from tools import c3_update as ota


def image(point, *, marker=ota.DOMAIN, chip=5, project=b"tt8s_ble", checksum=0xef):
    header = bytearray(24)
    header[:2] = b"\xe9\x01"
    header[12], header[23] = chip, 1
    segment = bytearray(4096)
    segment[:4] = b"\x32\x54\xcd\xab"
    segment[48:48 + len(project)] = project
    segment[256:321] = point
    segment[512:512 + len(marker)] = marker
    for byte in segment:
        checksum ^= byte
    body = bytes(header + struct.pack("<II", 0x3c060020, len(segment)) +
                 segment + bytes(15) + bytes([checksum]))
    return body + hashlib.sha256(body).digest()


class FakeAdapter:
    mtu_size = 256
    is_connected = True
    slot = 1
    state = 0
    flags = 1
    nonce = bytes(range(16))
    digest = hashlib.sha256(b"previous image").digest()
    wrong_count = False

    def __init__(self, key):
        self.key = key.public_key()
        self.received = bytearray()
        self.calls = []

    def reset(self, state):
        self.received.clear()
        self.nonce = hashlib.sha256(self.nonce).digest()[:16]
        self.state = state

    async def read_gatt_char(self, char, *, use_cached):
        assert char == ota.UPDATE and not use_cached
        length = len(self.received) + int(bool(self.received) and self.wrong_count)
        return struct.pack("<BBBBII16s32s", 1, self.state, self.slot, self.flags,
                           length, 0x140000, self.nonce, self.digest)

    async def write_gatt_char(self, char, payload, *, response):
        assert char == ota.UPDATE and response and len(payload) <= min(self.mtu_size - 3, 237)
        op = payload[0]
        self.calls.append(op)
        if op in (1, 2):
            try:
                self.key.verify(payload[37:], b"TT8S-BLE-OTA-1" + self.nonce + payload[:37],
                                ec.ECDSA(hashes.SHA256()))
            except InvalidSignature:
                self.reset(4)
                raise ota.BleakGATTProtocolError(8)
            self.operation, self.size, self.expected = struct.unpack("<BI32s", payload[:37])
            self.state = 1
        elif op == 3:
            assert self.state == 1 and len(payload) >= 6
            assert int.from_bytes(payload[1:5], "little") == len(self.received)
            self.received.extend(payload[5:])
        elif op == 4:
            assert self.state == 1 and len(self.received) == self.size
            assert self.expected == hashlib.sha256(self.received).digest()
            self.state = self.operation + 1
        elif op == 5:
            self.reset(0)
        else:
            raise AssertionError("Unknown opcode")


class UpdateTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.key = ec.generate_private_key(ec.SECP256R1())
        self.point = ota.public_point(self.key)
        self.image = image(self.point)
        self.adapter = FakeAdapter(self.key)
        self.enterContext(redirect_stdout(io.StringIO()))

    @unittest.skipUnless(sys.platform == "win32", "Windows DPAPI")
    def test_exclusive_key_and_header_recovery(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        key, header = root / "private/key.dpapi", root / "header.h"
        self.enterContext(patch.multiple(ota, KEY=key, HEADER=header))
        original = ota.public_point(ota.owner_key(initialize=True))
        protected = key.read_bytes()
        header.unlink()
        self.assertEqual(original, ota.public_point(ota.owner_key(initialize=True)))
        header.write_text("different owner")
        with self.assertRaises(ota.UpdateError):
            ota.owner_key(initialize=True)
        self.assertEqual(key.read_bytes(), protected)
        self.assertEqual(header.read_text(), "different owner")
        key.unlink()
        with self.assertRaises(ota.UpdateError):
            ota.owner_key(initialize=True)
        self.assertFalse(key.exists())

    def test_local_image_validation(self):
        ota.check_image(self.image, self.point)
        for bad in (self.image[:-1], image(self.point, marker=b"missing"), image(bytes(65)),
                    image(self.point, chip=9), image(self.point, project=b"foreign"),
                    image(self.point, checksum=0x99)):
            with self.assertRaises(ota.UpdateError):
                ota.check_image(bad, self.point)

    def test_install_requires_exact_acknowledgment(self):
        address = "00:11:22:33:44:55"
        args = ["tool", "install", "image.bin", "--address", address]
        with patch.object(ota, "run", AsyncMock()) as run:
            for extra in ([], ["--overwrite"], ["--overwrite-inactive", address]):
                with patch.object(sys, "argv", args + extra), redirect_stderr(io.StringIO()) as err:
                    with self.assertRaises(SystemExit) as exit_status:
                        ota.main()
                    self.assertEqual(exit_status.exception.code, 2)
                    self.assertNotIn(address, err.getvalue())
            run.assert_not_called()

    async def send(self, command):
        await ota.transfer(self.adapter, await ota.status(self.adapter), self.key, self.image, command)

    async def test_rejection_and_abort(self):
        await self.send("auth-test")
        self.assertEqual(self.adapter.calls, [1, 1, 3, 5])
        self.assertEqual(self.adapter.state, 0)

    async def test_small_mtu_dry_run(self):
        self.adapter.mtu_size = 112
        await self.send("test")
        self.assertEqual(self.adapter.received, self.image)
        self.assertEqual(self.adapter.state, 2)
        self.assertNotIn(2, self.adapter.calls)

    async def test_busy_and_undersized_links_do_not_write(self):
        for flags, mtu in [(3, 256), (1, 111)]:
            self.adapter.flags, self.adapter.mtu_size = flags, mtu
            with self.assertRaises(ota.UpdateError):
                await self.send("install")
            self.assertFalse(self.adapter.calls)

    async def test_wrong_progress_aborts(self):
        self.adapter.wrong_count = True
        with self.assertRaises(ota.UpdateError):
            await self.send("install")
        self.assertNotIn(4, self.adapter.calls)
        self.assertEqual(self.adapter.calls[-1], 5)

    async def test_install_rechecks_slot_and_digest(self):
        @asynccontextmanager
        async def fake_connect(_):
            yield self.adapter

        self.enterContext(patch.object(ota, "connect", fake_connect))
        self.enterContext(patch.object(ota.asyncio, "sleep", AsyncMock()))
        old = await ota.status(self.adapter)
        await self.send("install")
        self.assertEqual(self.adapter.state, 3)
        self.adapter.reset(0)
        self.adapter.slot = 0
        with self.assertRaises(ota.UpdateError):  # old hash
            await ota.verify_reboot("", old, self.image)
        self.adapter.digest = hashlib.sha256(self.image).digest()
        self.adapter.slot = 1
        with self.assertRaises(ota.UpdateError):  # old slot
            await ota.verify_reboot("", old, self.image)
        self.adapter.slot = 0
        await ota.verify_reboot("", old, self.image)
