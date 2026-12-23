"""Use the R1a display's Wi-Fi for one synchronous operation on Windows."""
import ctypes as c
from contextlib import closing
import re
import socket
import time


class WiFiError(RuntimeError):
    pass


# Windows wlanapi.h and wlantypes.h. No persistent profiles or shell commands.
_word = c.c_uint32
_name = c.c_wchar * 256
_guid = _word * 4
_CONNECTED, _CURRENT_CONNECTION = 1, 7
_SAVED, _TEMPORARY, _AUTO = 0, 1, 4
_INFRASTRUCTURE, _WPA2_PSK, _AES = 1, 7, 4


class _SSID(c.Structure):
    _fields_ = [('length', _word), ('raw', c.c_ubyte * 32)]

    def value(self):
        return bytes(self.raw[:self.length])


class _Interface(c.Structure):
    _fields_ = [('guid', _guid), ('description', _name), ('state', _word)]


class _Network(c.Structure):
    _fields_ = [('profile', _name), ('ssid', _SSID), ('type', _word),
                ('bss_count', _word), ('connectable', _word), ('reason', _word),
                ('phy_count', _word), ('phys', _word * 8), ('more', _word),
                ('quality', _word), ('secure', _word), ('auth', _word),
                ('cipher', _word), ('flags', _word), ('reserved', _word)]


class _Connection(c.Structure):
    _fields_ = [('state', _word), ('mode', _word), ('profile', _name),
                ('ssid', _SSID), ('type', _word), ('bssid', c.c_ubyte * 6),
                ('phy', _word), ('index', _word), ('quality', _word),
                ('rx', _word), ('tx', _word), ('secure', _word),
                ('one_x', _word), ('auth', _word), ('cipher', _word)]


class _Parameters(c.Structure):
    _fields_ = [('mode', _word), ('profile', c.c_wchar_p), ('ssid', c.c_void_p),
                ('bssids', c.c_void_p), ('type', _word), ('flags', _word)]


def _check(code):
    if code:
        raise WiFiError(f'Windows Wi-Fi error {code}.')


class _Radio:
    def __init__(self):
        self.api = c.WinDLL('wlanapi.dll', winmode=0x800)  # System32
        self.handle = c.c_void_p()
        _check(self.api.WlanOpenHandle(2, None, c.byref(_word()), c.byref(self.handle)))
        try:
            interfaces = self._list(_Interface, self.api.WlanEnumInterfaces)
            if len(interfaces) != 1:
                raise WiFiError('Expected a single Wi-Fi interface.')
            self.guid = interfaces[0].guid
        except BaseException:
            self.close()
            raise

    def close(self):
        self.api.WlanCloseHandle(self.handle, None)

    def _list(self, item, call, *args):
        ptr = c.c_void_p()
        _check(call(self.handle, *args, None, c.byref(ptr)))
        try:
            # Both Windows lists start with a DWORD count and a DWORD index.
            count = _word.from_address(ptr.value).value
            return (item * count).from_buffer_copy(c.string_at(ptr.value + 8, count * c.sizeof(item)))
        finally:
            self.api.WlanFreeMemory(ptr)

    def current(self):
        size, ptr = _word(), c.c_void_p()
        code = self.api.WlanQueryInterface(self.handle, c.byref(self.guid),
            _CURRENT_CONNECTION, None, c.byref(size), c.byref(ptr), None)
        if code == 5023:  # ERROR_INVALID_STATE while switching
            return None
        _check(code)
        try:
            if size.value < c.sizeof(_Connection):
                raise WiFiError('Incomplete Windows Wi-Fi status.')
            state = _Connection.from_buffer_copy(c.string_at(ptr.value, c.sizeof(_Connection)))
            return state if state.state == _CONNECTED else None
        finally:
            self.api.WlanFreeMemory(ptr)

    def visible(self, target):
        _check(self.api.WlanScan(self.handle, c.byref(self.guid), None, None, None))
        time.sleep(4)  # Windows scans asynchronously.
        networks = self._list(_Network, self.api.WlanGetAvailableNetworkList,
                              c.byref(self.guid), 0)
        return any(n.ssid.value() == target and n.type == _INFRASTRUCTURE
                   and n.bss_count and n.connectable and _secure(n) for n in networks)

    def connect(self, mode, profile):
        params = _Parameters(mode, profile, None, None, _INFRASTRUCTURE, 0)
        _check(self.api.WlanConnect(self.handle, c.byref(self.guid), c.byref(params), None))


def _secure(state):
    return state.secure and state.auth == _WPA2_PSK and state.cipher == _AES


def _profile(ssid):
    # Public R1a setup passphrase, used only for the in-memory WLAN profile.
    return f"""<WLANProfile xmlns="http://www.microsoft.com/networking/WLAN/profile/v1">
<name>{ssid}</name><SSIDConfig><SSID><name>{ssid}</name></SSID></SSIDConfig>
<connectionType>ESS</connectionType><connectionMode>manual</connectionMode>
<MSM><security><authEncryption><authentication>WPA2PSK</authentication>
<encryption>AES</encryption><useOneX>false</useOneX></authEncryption>
<sharedKey><keyType>passPhrase</keyType><protected>false</protected>
<keyMaterial>88888888</keyMaterial></sharedKey></security></MSM></WLANProfile>"""


def _route_ready():
    # Query the local source address without sending a packet.
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(('192.168.4.1', 80))
            return sock.getsockname()[0].startswith('192.168.4.')
    except OSError:
        return False


def _wait(radio, target, *, gauge):
    deadline = time.monotonic() + 12
    while time.monotonic() < deadline:
        state = radio.current()
        if state and state.ssid.value() == target:
            if not gauge or (_secure(state) and _route_ready()):
                return
        time.sleep(0.25)
    raise WiFiError('Gauge Wi-Fi did not become ready.' if gauge else
                    'Could not verify reconnection to the original Wi-Fi.')


def on_gauge_wifi(ssid, callback):
    """Run callback once on an exact displayed SSID. Callback owns HTTP timeouts."""
    if not re.fullmatch(r'OBD-Gauge-OTA-[A-F0-9]{4}', ssid):
        raise WiFiError('Use the full R1a hotspot name shown on the display.')
    target = ssid.encode('ascii')
    with closing(_Radio()) as radio:
        previous = radio.current()
        if previous and previous.ssid.value() == target:
            _wait(radio, target, gauge=True)
            return callback()
        if not previous or previous.mode not in (_SAVED, _AUTO) or not previous.profile:
            raise WiFiError('No saved, connected Wi-Fi profile to return to.')
        if not radio.visible(target):
            raise WiFiError('The selected gauge hotspot is not visible with WPA2/AES.')
        try:
            radio.connect(_TEMPORARY, _profile(ssid))
            _wait(radio, target, gauge=True)
            return callback()
        finally:
            radio.connect(_SAVED, previous.profile)
            _wait(radio, previous.ssid.value(), gauge=False)
