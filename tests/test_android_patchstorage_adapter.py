"""Offline Android-only Patchstorage derivation checks."""
import os
import unittest
from pathlib import Path

from tools.android_patchstorage_adapter import ROOT, _SAVE_OLD, _browser_core, adapt, extra_files

REQUESTED_BUNDLE = os.environ.get("HYPERRIG_ANDROID_TEST_BUNDLE")
BASELINE = (Path(REQUESTED_BUNDLE) / "editor/web" if REQUESTED_BUNDLE else
            ROOT.parent / "w19/build/release-parts-c1b3180/editor/editor/web")
NAMES = ("index.html", "product-share.js")


def baseline(name):
    """A file of the bundle; the editor's page is tank-mini.html in a bundle built before it was named for no device."""
    old = BASELINE / "tank-mini.html"
    return old if name == "index.html" and old.is_file() else BASELINE / name


INTEGRATION = unittest.skipUnless(
    all(baseline(name).is_file() for name in NAMES),
    "Checked editor bundle unavailable; set HYPERRIG_ANDROID_TEST_BUNDLE to its bundle root.",
)


class AndroidPatchstorageAdapterTests(unittest.TestCase):
    def test_unrelated_assets_unchanged(self):
        data = b"\x00\xff not UTF-8"
        for name in ("product-other.js", "nested/product-share.js", "patchstorage.js"):
            self.assertIs(adapt(name, data), data)

    def test_extra_assets_reuse_desktop(self):
        assets = extra_files()
        self.assertEqual(set(assets), {"patchstorage-core.js", "patchstorage-mobile.js"})
        core = assets["patchstorage-core.js"].decode()
        self.assertNotIn("Buffer.", core)
        self.assertNotIn("module.exports", core)
        self.assertIn("globalThis.hyperrigPatchstorageCore =", core)
        self.assertIn('const PAGE = 20', core)
        self.assertEqual(assets["patchstorage-mobile.js"], (ROOT / "app/android/patchstorage-mobile.js").read_bytes())

    def test_unexpected_shapes_fail(self):
        for name in NAMES:
            for source in (b"wrong source", b"\xff"):
                with self.assertRaises(ValueError):
                    adapt(name, source)
        with self.assertRaises(ValueError):
            _browser_core("unexpected desktop source")

    def test_synthetic_html(self):
        source = b'<head></head><script src="product-share.js"></script>'
        result = adapt("index.html", source)
        self.assertLess(result.index(b'patchstorage-core.js'), result.index(b'patchstorage-mobile.js'))
        self.assertLess(result.index(b'patchstorage-mobile.js'), result.index(b'product-share.js'))
        with self.assertRaises(ValueError):
            adapt("index.html", result)
        with self.assertRaises(ValueError):
            adapt("index.html", source + source)

    def test_save_acknowledgment_and_guard(self):
        source = ('  if (location.protocol !== "hyperrig:") return;\n' + _SAVE_OLD).encode()
        result = adapt("product-share.js", source).decode()
        self.assertIn('if (!globalThis.hyperrigPatchstorageMobile) return;', result)
        self.assertIn('how === "cancel"', result)
        self.assertIn('how === "file"', result)
        self.assertIn('catch (e)', result)
        with self.assertRaises(ValueError):
            adapt("product-share.js", result.encode())
        with self.assertRaises(ValueError):
            adapt("product-share.js", source + source)

    def test_desktop_shape_changes_fail(self):
        source = (ROOT / "app/desktop/patchstorage.js").read_text(encoding="utf-8")
        with self.assertRaises(ValueError):
            _browser_core(source.replace('raw.toString("utf8")', 'raw.toString("ascii")', 1))
        with self.assertRaises(ValueError):
            _browser_core(source + "\nBuffer.someNewDependency();")

    @INTEGRATION
    def test_checked_baseline_preserved(self):
        for name in NAMES:
            path = baseline(name)
            source = path.read_bytes()
            result = adapt(name, source)
            self.assertNotEqual(result, source)
            self.assertEqual(path.read_bytes(), source)
            with self.assertRaises(ValueError):
                adapt(name, result)
        share = adapt("product-share.js", (BASELINE / "product-share.js").read_bytes()).decode()
        self.assertIn('const origin = { title: p.title, creator: p.creator, license: p.license, address: p.address }', share)
        self.assertIn('hrTry.presetItems', share)
        self.assertIn('hrTry.tryPresets', share)


if __name__ == "__main__":
    unittest.main()
