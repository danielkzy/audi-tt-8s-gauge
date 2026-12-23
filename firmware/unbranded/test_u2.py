"""Check U2 profile bindings and staging without any device or SDK."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import integrate_u2 as u2


GAUGE = Path(__file__).resolve().parents[2]


class DisplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base, cls.previous, cls.updated = u2.versions()

    def stage_fixture(self, files):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name).resolve()
        (root / "CMakeLists.txt").touch()
        (root / "sdkconfig.tt-v3").write_bytes((GAUGE / "firmware/sdkconfig.tt-v3").read_bytes())
        nvs = "main/bsp_obd_dsp/nvs_storage.c"
        adapter = (u2.u1.VENDOR / nvs).read_text(encoding="utf-8").replace(
            '.ble_device_name = "", // empty = use default "OBDII"',
            '.ble_device_name = "OBDII-TT8S", // default adapter for this TT build')
        for name, text in {**files, nvs: adapter}.items():
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        return root

    def test_generated_screen_matches_profile_units(self):
        profile = json.loads((GAUGE / "profiles/tt8s-ea888.vehicle.json").read_text(encoding="utf-8"))
        signals = {s["id"]: s for s in profile["signals"]}
        for key, request, unit in (("veh.turbo_rpm", "221040", "rpm"),
                                   ("veh.egt_c", "2210BC", "C"),
                                   ("veh.charge_air_c", "221041", "C")):
            self.assertEqual(signals[key]["unit"], unit)
            self.assertEqual(signals[key]["src"][0]["req"], request)
            self.assertEqual(self.updated[u2.UI].count('"' + key + '"'), 1)

    def test_only_ui_build_tag_and_docs_change_from_u1(self):
        self.assertIn('"1933b81d-U1"', self.previous[u2.u1.BUILD])
        self.assertIn('"1933b81d-U2"', self.updated[u2.u1.BUILD])
        changed = {k for k in self.updated if self.updated[k] != self.previous[k]}
        self.assertEqual(changed, {u2.UI, u2.u1.BUILD, "CHANGELOG.md", "CHANGELOG.en.md",
                                   "docs/USER_GUIDE.md", "docs/USER_GUIDE.en.md"})

    def test_stage_from_upstream_or_u1_and_repeat(self):
        for source in (self.base, self.previous):
            root = self.stage_fixture(source)
            u2.stage(root)
            u2.stage(root)
            for name, text in self.updated.items():
                self.assertEqual((root / name).read_text(encoding="utf-8"), text)

    def test_local_edits_prevent_all_writes(self):
        root = self.stage_fixture(self.previous)
        (root / u2.UI).write_text("local edit", encoding="utf-8")
        with self.assertRaisesRegex(SystemExit, "Unexpected local changes"):
            u2.stage(root)
        self.assertEqual((root / u2.u1.BUILD).read_text(encoding="utf-8"),
                         self.previous[u2.u1.BUILD])


if __name__ == "__main__":
    unittest.main()
