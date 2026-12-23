"""Simulate the R1a and P1 HTTP handlers without radio or hardware access."""
import io
import json
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from tools import wifi_profile as wifi
from tools.display_profile import FIRST

SSID = "OBD-Gauge-OTA-1234"
TOKEN = "1234567890abcdef"
PATH = wifi.VEHICLES
CHHC = wifi.EXTENDED_ID


class ProfileTests(unittest.TestCase):
    def setUp(self):
        self.log = self.enterContext(redirect_stdout(io.StringIO()))
        self.posts = []
        self.first = json.loads(FIRST.read_bytes())
        self.files = {wifi.FIRST_ID: self.first}
        self.selected = None
        self.identity = dict(ok=True, ssid=SSID, config={"mounted": True},
                             board={"variant": "obd_brz_gauge"}, firmware={"build": wifi.BUILD})
        self.installed = dict(ok=True, id=CHHC, errors=0, warnings=0, issues=[])
        self.corrupt = self.lose_selection = False
        self.conn = self.enterContext(patch.object(wifi.http.client, "HTTPConnection")).return_value
        self.conn.request.side_effect = self.request

    def request(self, method, path, body, headers):
        if path == "/ota/discover":
            self.assertNotIn("X-OTA-Token", headers)
            answer = dict(ssid=SSID, port=80, ip=wifi.HOST, token=TOKEN)
        else:
            self.assertEqual(headers["X-OTA-Token"], TOKEN)
            if method == "POST":
                self.posts.append(path)
                value = json.loads(body)
                if path == PATH:
                    self.assertEqual(value, json.loads(wifi.EXTENDED.read_bytes()))
                    self.files[CHHC] = self.first if self.corrupt else value
                    answer = self.installed
                elif path == PATH + "/activate":
                    self.assertEqual(value, {"id": CHHC})
                    if not self.lose_selection:
                        self.selected = CHHC
                    answer = dict(ok=True, pending=CHHC, reboot_required=True)
                else:
                    self.assertEqual(path, "/api/v1/reboot")
                    answer = {"ok": True}
            elif path == "/api/v1/info":
                answer = self.identity
            elif path == PATH:
                answer = dict(ok=True, safe_mode=False, active=wifi.FIRST_ID,
                              vehicles=[dict(id=k, pending=k == self.selected) for k in self.files])
            else:
                answer = self.files[path.removeprefix(PATH + "/")]
        response = self.conn.getresponse.return_value
        response.status = 200
        response.read.return_value = json.dumps(answer).encode()

    def test_status_only(self):
        wifi.run(SSID)
        self.assertFalse(self.posts)

    def test_performance_display(self):
        self.identity["firmware"]["build"] = wifi.BUILD + "-P1"
        wifi.run(SSID)
        self.assertIn("-P1", self.log.getvalue())
        self.assertFalse(self.posts)

    def test_verified_install(self):
        wifi.run(SSID, True)
        self.assertEqual(self.posts, [PATH, PATH + "/activate", "/api/v1/reboot"])
        self.assertNotIn(TOKEN, self.log.getvalue())

    def test_wrong_gauge_or_conflicting_selection(self):
        with self.assertRaises(wifi.DisplayError):
            wifi.run("OBD-Gauge-OTA-FFFF", True)
        self.selected = wifi.FIRST_ID
        with self.assertRaises(wifi.DisplayError):
            wifi.run(SSID, True)
        self.selected = None
        self.identity["firmware"]["build"] = "unknown"
        with self.assertRaises(wifi.DisplayError):
            wifi.run(SSID, True)
        self.assertFalse(self.posts)

    def test_never_overwrite_a_different_existing_profile(self):
        self.files[CHHC] = self.first
        with self.assertRaises(wifi.DisplayError):
            wifi.run(SSID, True)
        self.assertFalse(self.posts)

    def test_mismatched_readback(self):
        self.corrupt = True
        with self.assertRaises(wifi.DisplayError):
            wifi.run(SSID, True)
        self.assertEqual(self.posts, [PATH])

    def test_warning_skips_activation(self):
        self.installed["warnings"] = 1
        with self.assertRaises(wifi.DisplayError):
            wifi.run(SSID, True)
        self.assertEqual(self.posts, [PATH])

    def test_missing_pending_flag_skips_reboot(self):
        self.lose_selection = True
        with self.assertRaises(wifi.DisplayError):
            wifi.run(SSID, True)
        self.assertEqual(self.posts, [PATH, PATH + "/activate"])

    def test_resume_after_interrupted_reboot(self):
        self.files[CHHC] = json.loads(wifi.EXTENDED.read_bytes())
        self.selected = CHHC
        wifi.run(SSID, True)
        self.assertEqual(self.posts, ["/api/v1/reboot"])
