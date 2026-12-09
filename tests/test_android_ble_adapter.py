"""Offline Android BLE checks, optionally using an explicitly supplied editor bundle."""
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import unittest


ROOT = Path(__file__).resolve().parents[1]
BUNDLE_ENV = "HYPERRIG_ANDROID_TEST_BUNDLE"
BUNDLE = Path(os.environ[BUNDLE_ENV]) if BUNDLE_ENV in os.environ else ROOT.parent / "w19/build/release-parts-c1b3180"


def page_of(web):
    """The editor's page in a web directory: index.html, or tank-mini.html in a bundle built before it was named for no device."""
    old = web / "tank-mini.html"
    return old if old.is_file() else web / "index.html"


# Release roots, editor roots and an already selected web directory are accepted.
WEB = next((directory for directory in (
    BUNDLE / "editor/editor/web", BUNDLE / "editor/web", BUNDLE / "web", BUNDLE
) if page_of(directory).is_file() and (directory / "product-ui.js").is_file()), None)
BASELINE_REASON = (
    f"Checked editor bundle unavailable at {BUNDLE}; set {BUNDLE_ENV} to a bundle "
    "containing the editor's page and product-ui.js in the same web directory"
)
SPEC = importlib.util.spec_from_file_location("android_ble_adapter", ROOT / "tools/android_ble_adapter.py")
adapter = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(adapter)


def assert_javascript_parses(case, scripts):
    node = shutil.which("node")
    case.assertIsNotNone(node, "Node is required for offline JavaScript checks")
    runner = "const vm=require('node:vm');for(const s of JSON.parse(require('node:fs').readFileSync(0,'utf8')))new vm.Script(s);"
    result = subprocess.run([node, "-e", runner], input=json.dumps(scripts), text=True, capture_output=True, check=False)
    case.assertEqual(result.returncode, 0, result.stderr)


class AndroidBleIndependentTests(unittest.TestCase):
    def test_unrelated_names_are_byte_identical(self):
        source = b"\xffarbitrary source"
        for name in ("mini-ui.js", "tank-mini.html", "nested/index.html", "ble-mobile.js"):
            self.assertIs(adapter.adapt(name, source), source)

    def test_unexpected_sources_fail_closed(self):
        for name in ("index.html", "product-ui.js"):
            for source in (b"unrecognized source", b"\xff"):
                with self.subTest(name=name, source=source), self.assertRaises(ValueError):
                    adapter.adapt(name, source)

    def test_runtime_asset_has_an_android_owned_basename(self):
        files = adapter.extra_files()
        self.assertEqual(set(files), {"ble-mobile.js"})
        self.assertEqual(files["ble-mobile.js"], (ROOT / "app/android/ble-mobile.js").read_bytes())

    def test_runtime_javascript_parses_offline(self):
        assert_javascript_parses(self, [adapter.extra_files()["ble-mobile.js"].decode()])


@unittest.skipIf(WEB is None, BASELINE_REASON)
class AndroidBleBundleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.page = page_of(WEB).read_bytes()
        cls.ui = (WEB / "product-ui.js").read_bytes()

    def test_checked_page_and_ui_are_derived_without_changing_inputs(self):
        page = adapter.adapt("index.html", self.page).decode()
        ui = adapter.adapt("product-ui.js", self.ui).decode()
        self.assertIn('src="ble-mobile.js"', page)
        self.assertLess(page.index('src="ble-mobile.js"'), page.index("const BleTransport ="))
        self.assertIn("const hrAndroidBle = window.HyperRigAndroidBle.install", page)
        self.assertIn("connect: (device, options) => connect(device, options)", page)
        self.assertIn("if (hrAndroidBle && hrAndroidBle.recover(a)) return;", ui)
        self.assertEqual(self.page, page_of(WEB).read_bytes())
        self.assertEqual(self.ui, (WEB / "product-ui.js").read_bytes())

    def test_normal_authorization_and_pairing_are_preserved(self):
        page = adapter.adapt("index.html", self.page).decode()
        original = self.page.decode()
        start = 'async function bleAuthTry(mac) {'
        end = 'async function bleUnlock() {'
        self.assertEqual(page[page.index(start):page.index(end)], original[original.index(start):original.index(end)])
        self.assertIn('await blePairRun(B, id, "android", t => setStatusNote(t), T)', page)
        for command in ('Pedal.cmd("PING", "PONG", 700)', 'Pedal.cmd("HRID", "HRID", 1500)', 'Pedal.cmd("BLE", "BLE")'):
            self.assertIn(command, page)
        self.assertEqual(page.count("hrAndroidBle.failedClose()"), 2)
        self.assertEqual(page.count("hrAndroidBle.check(hrBleSession)"), 3)

    def test_changed_and_double_adapted_sources_fail_closed(self):
        for name, source in (("index.html", self.page), ("product-ui.js", self.ui)):
            with self.assertRaises(ValueError):
                adapter.adapt(name, adapter.adapt(name, source))
        with self.assertRaises(ValueError):
            adapter.adapt("index.html", self.page.replace(b"  let pong = \"\";", b"  let pong = null;"))
        with self.assertRaises(ValueError):
            adapter.adapt("product-ui.js", self.ui.replace(b"DEMO || APP || capBle()", b"DEMO || capBle()"))

    def test_derived_javascript_parses_offline(self):
        page = adapter.adapt("index.html", self.page).decode()
        scripts = re.findall(r"<script\b[^>]*>(.*?)</script\s*>", page, re.S | re.I)
        scripts.append(adapter.adapt("product-ui.js", self.ui).decode())
        assert_javascript_parses(self, scripts)


if __name__ == "__main__":
    unittest.main()
