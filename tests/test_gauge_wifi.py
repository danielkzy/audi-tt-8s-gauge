"""Offline WLAN orchestration tests. Windows calls and route lookup are mocked."""
import unittest
from unittest.mock import Mock, patch
from xml.etree import ElementTree

from tools import gauge_wifi as wifi


TARGET = 'OBD-Gauge-OTA-F03B'


def connected(ssid, profile='', auth=7):
    state = wifi._Connection(profile=profile, secure=1, auth=auth, cipher=4)
    state.ssid.length = len(ssid)
    state.ssid.raw[:len(ssid)] = ssid.encode()
    return state


class GaugeWifiTests(unittest.TestCase):
    def setUp(self):
        self.radio = self.enterContext(patch.object(wifi, '_Radio')).return_value
        self.route = self.enterContext(patch.object(wifi, '_route_ready', return_value=True))
        self.enterContext(patch.object(wifi.time, 'sleep'))
        self.start = connected('old network', 'saved profile')
        self.end = connected(TARGET)
        self.radio.current.side_effect = [self.start, None, self.end, self.start]
        self.radio.visible.return_value = True
        self.operation = Mock(return_value='done')

    def assert_restored(self):
        first, last = self.radio.connect.call_args_list
        mode, xml = first.args
        self.assertEqual(mode, wifi._TEMPORARY)
        tree = ElementTree.fromstring(xml)
        self.assertEqual(tree.findtext('.//{*}SSID/{*}name'), TARGET)
        self.assertEqual(tree.findtext('.//{*}authentication'), 'WPA2PSK')
        self.assertEqual(last.args, (wifi._SAVED, 'saved profile'))
        self.radio.close.assert_called_once()

    def test_one_operation_with_restore(self):
        self.assertEqual(wifi.on_gauge_wifi(TARGET, self.operation), 'done')
        self.radio.visible.assert_called_once_with(TARGET.encode())
        self.operation.assert_called_once_with()
        self.assert_restored()

    def test_restore_on_failure(self):
        self.operation.side_effect = ValueError('display rejected profile')
        with self.assertRaises(ValueError):
            wifi.on_gauge_wifi(TARGET, self.operation)
        self.assert_restored()

    def test_no_switch_if_already_on_gauge(self):
        self.radio.current.side_effect = [self.end, self.end]
        self.assertEqual(wifi.on_gauge_wifi(TARGET, self.operation), 'done')
        self.radio.connect.assert_not_called()
        self.radio.visible.assert_not_called()

    def test_reject_missing_or_unexpected_network(self):
        for name in ('OBD-Gauge-OTA-*', 'OBD-Gauge-OTA-F03B\n', 'x</name>', TARGET):
            self.radio.visible.return_value = False
            with self.assertRaises(wifi.WiFiError):
                wifi.on_gauge_wifi(name, self.operation)
        self.radio.connect.assert_not_called()
        self.operation.assert_not_called()

    def test_no_switch_without_saved_profile(self):
        self.radio.current.side_effect = [None, connected('temp')]
        for _ in range(2):
            with self.assertRaises(wifi.WiFiError):
                wifi.on_gauge_wifi(TARGET, self.operation)
        self.radio.connect.assert_not_called()

    def test_timeout_or_wrong_auth_never_runs_operation(self):
        self.radio.current.side_effect = [self.start, connected(TARGET, auth=1), self.end, self.start]
        self.route.return_value = False
        with patch.object(wifi.time, 'monotonic', side_effect=[0, 1, 2, 15, 16, 17]):
            with self.assertRaises(wifi.WiFiError):
                wifi.on_gauge_wifi(TARGET, self.operation)
        self.operation.assert_not_called()
        self.route.assert_called_once()
        self.assert_restored()
