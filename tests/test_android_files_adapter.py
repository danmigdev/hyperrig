"""Offline shape checks for Android-only file export derivation."""
import os
import unittest
from pathlib import Path

from tools.android_files_adapter import adapt, extra_files

ROOT = Path(__file__).resolve().parents[1]
REQUESTED_BUNDLE = os.environ.get("HYPERRIG_ANDROID_TEST_BUNDLE")
BASELINE = (Path(REQUESTED_BUNDLE) / "editor/web" if REQUESTED_BUNDLE else
            ROOT.parent / "w19/build/release-parts-c1b3180/editor/editor/web")
NAMES = ("tank-mini.html", "product-backup.js", "product-loudness-ui.js")
HAS_BASELINE = all((BASELINE / name).is_file() for name in NAMES)
INTEGRATION = unittest.skipUnless(
    HAS_BASELINE,
    "Checked editor bundle unavailable; set HYPERRIG_ANDROID_TEST_BUNDLE to its bundle root.",
)


class AndroidFilesAdapterTests(unittest.TestCase):
    def test_unrelated_assets_are_unchanged(self):
        data = b"\x00\xff not even UTF-8"
        for name in ("product-other.js", "nested/tank-mini.html", "files-mobile.js"):
            self.assertIs(adapt(name, data), data)

    def test_extra_asset(self):
        self.assertEqual(extra_files(), {"files-mobile.js": (ROOT / "app/android/files-mobile.js").read_bytes()})

    def test_unexpected_shapes_fail(self):
        for name in NAMES:
            with self.assertRaises(ValueError):
                adapt(name, b"unrecognized asset")

    @INTEGRATION
    def test_checked_baseline(self):
        for name in NAMES:
            source = (BASELINE / name).read_bytes()
            self.assertNotEqual(adapt(name, source), source)

    @INTEGRATION
    def test_already_adapted_shapes_fail(self):
        for name in NAMES:
            source = (BASELINE / name).read_bytes()
            with self.assertRaises(ValueError):
                adapt(name, adapt(name, source))

    @INTEGRATION
    def test_removed_restore_guard_fails(self):
        name = "product-backup.js"
        source = (BASELINE / name).read_bytes().replace(b"if (want.first &&", b"if (false &&")
        with self.assertRaises(ValueError):
            adapt(name, source)

    @INTEGRATION
    def test_duplicate_save_contract_fails(self):
        name = "tank-mini.html"
        source = (BASELINE / name).read_bytes()
        with self.assertRaises(ValueError):
            adapt(name, source + source)


if __name__ == "__main__":
    unittest.main()
