import json
import os
import tempfile
import unittest
import warnings
import zipfile
from pathlib import Path
from unittest.mock import patch

from tools import build_android_editor as android


class AndroidBuilder(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.bundle = self.root / 'bundle'
        self.web = self.bundle / 'editor/web'
        self.web.mkdir(parents=True)
        (self.web / 'other.html').write_bytes(b'editor')      # a file of the editor; its page, index.html, is the adapters' and is tried with them
        (self.web / 'product-tone3000.js').write_bytes(
            b'if (location.protocol !== "hyperrig:") return; src: "tone3000/picture?id=" + tone.id')
        for name in android.LICENSES:
            (self.bundle / 'editor' / name).write_bytes(name.encode())
        self.meta = {'revision': 'test-editor', 'area': {'area_sha256': 'a' * 64,
                     'product': {'version': '0.9.0', 'build_id': 'fixture'}}}
        self.write_meta()
        self.app = self.root / 'app/android'
        self.app.mkdir(parents=True)
        self.config = {'version': '1.0.0', 'version_code': 1000000, 'editor_version': '0.9.0'}
        self.write_config()
        (self.app / 'package.json').write_text('{}', encoding='utf-8')
        (self.app / 'THIRD_PARTY_NOTICES.md').write_text('Synthetic Android notice', encoding='utf-8')
        (self.app / 'native-dependencies.json').write_text('{"fixture": true}', encoding='utf-8')
        (self.root / 'LICENSE.md').write_text('Synthetic project license', encoding='utf-8')
        (self.app / 'tone3000-mobile.js').write_bytes((android.ROOT / 'app/android/tone3000-mobile.js').read_bytes())
        firmware = self.root / 'firmware/ultrarig/mini/product'
        firmware.mkdir(parents=True)
        (firmware / 'VERSION').write_text('0.9.0', encoding='utf-8')
        self.apk = self.root / 'app.apk'
        for mocker in (patch.object(android, 'ROOT', self.root), patch.object(android, 'ADAPTERS', ())):
            mocker.start()
            self.addCleanup(mocker.stop)
        self.checked = patch.object(android.editor, 'check')
        self.check_mock = self.checked.start()
        self.addCleanup(self.checked.stop)

    def write_config(self):
        (self.app / 'release.json').write_text(json.dumps(self.config), encoding='utf-8')

    def write_meta(self):
        (self.bundle / 'bundle.json').write_text(json.dumps(self.meta), encoding='utf-8')

    def make_apk(self, *, build_type='debug', changes=None, bluetooth=True, key=None, version_code=None, mixed=True):
        _, files = android.payload(self.bundle, key, build_type, version_code)
        files.update(changes or {})
        plugins = [{'classpath': 'com.capacitorjs.community.plugins.bluetoothle.BluetoothLe'}] if bluetooth else []
        if key:
            plugins += [{'classpath': 'com.capacitorjs.plugins.browser.BrowserPlugin'},
                        {'classpath': 'com.capacitorjs.plugins.app.AppPlugin'}]
        with zipfile.ZipFile(self.apk, 'w') as archive:
            for name, data in files.items():
                archive.writestr('assets/public/' + name, data)
            archive.writestr('assets/capacitor.plugins.json', json.dumps(plugins))
            archive.writestr('assets/capacitor.config.json', json.dumps({'appId': 'com.hyperrig.editor', 'android': {'allowMixedContent': mixed}}))
            archive.writestr('AndroidManifest.xml', b'manifest')

    def test_publishable_key_and_editor_adapter(self):
        key = self.root / 'key'
        key.write_text('t3k_pub_example123', encoding='utf-8')
        self.assertEqual(android.tone_key(key), 't3k_pub_example123')
        source = b'if (location.protocol !== "hyperrig:") return; src: "tone3000/picture?id=" + tone.id'
        adapted = android.mobile_tone(source, android.tone_key(key))
        self.assertIn(b't3k_pub_example123', adapted)
        self.assertIn(b'isNativePlatform', adapted)
        self.assertEqual(android.mobile_tone(source, None), source)
        self.assertIsNone(android.tone_key(None))
        key.write_text('t3k_cs_secret123', encoding='utf-8')
        with self.assertRaises(ValueError):
            android.tone_key(key)
        with self.assertRaises(ValueError):
            android.mobile_tone(b'unknown editor', 't3k_pub_example123')

    def test_app_badge_does_not_relabel_firmware(self):
        source = b'{ const e = $("relNo"); if (e) e.textContent = relNum(PAGE_RELEASE); }\nconst firmware = "0.9.0";'
        derived = android.mobile_identity(source, self.config)
        self.assertIn(b'Android 1.0.0', derived)
        self.assertIn(b'Compatible pedal firmware: 0.9.0', derived)
        self.assertIn(b'const firmware = "0.9.0";', derived)
        with self.assertRaises(ValueError):
            android.mobile_identity(derived, self.config)
        with self.assertRaises(ValueError):
            android.mobile_identity(b'unknown page', self.config)

    def test_version_identity_is_separate_from_firmware(self):
        output = self.root / 'build/android'
        self.assertEqual(android.prepare(self.bundle, output), '1.0.0')
        self.check_mock.assert_called_once_with(self.bundle)
        self.assertEqual((output / 'www/other.html').read_bytes(), b'editor')
        record = json.loads((output / 'www/android-build.json').read_bytes())
        self.assertEqual(record['app_version'], '1.0.0')
        self.assertEqual(record['version_code'], 1000000)
        self.assertEqual(record['firmware']['version'], '0.9.0')
        self.assertEqual(record['source_bundle_sha256'], android.sha((self.bundle / 'bundle.json').read_bytes()))
        self.assertEqual(record['files_sha256']['other.html'], android.sha(b'editor'))
        self.assertFalse(record['tone3000_enabled'])
        self.assertTrue((output / 'www/licenses/LICENSE.md').is_file())
        with self.assertRaises(ValueError):
            android.prepare(self.bundle, output)
        # A later firmware branch must not silently change the Android baseline.
        (self.root / 'firmware/ultrarig/mini/product/VERSION').write_text('1.1.0-dev.1', encoding='utf-8')
        self.assertEqual(android.prepare(self.bundle, self.root / 'build/again'), '1.0.0')

    def test_wrong_baseline_and_unchecked_bundle_fail_before_staging(self):
        output = self.root / 'build/wrong'
        self.meta['area']['product']['version'] = '0.10.0'
        self.write_meta()
        with self.assertRaisesRegex(ValueError, 'compatibility baseline'):
            android.prepare(self.bundle, output)
        self.assertFalse(output.exists())
        self.check_mock.side_effect = ValueError('bad input')
        with self.assertRaisesRegex(ValueError, 'bad input'):
            android.prepare(self.bundle, output)
        self.assertFalse(output.exists())

    def test_staging_excludes_generated_assets_and_signing_material(self):
        for name in ('www', 'node_modules', 'android/.gradle', 'android/app/build', 'android/app/src/main/assets'):
            directory = self.app / name
            directory.mkdir(parents=True)
            (directory / 'stale.txt').write_text('stale', encoding='utf-8')
        for name in ('test.jks', 'test.keystore', '.env.local', 'signing.properties', 'credentials.json'):
            (self.app / name).write_text('not a real credential', encoding='utf-8')
        output = self.root / 'build/android'
        android.prepare(self.bundle, output)
        self.assertFalse(list(output.rglob('stale.txt')))
        for name in ('test.jks', 'test.keystore', '.env.local', 'signing.properties', 'credentials.json'):
            self.assertFalse((output / name).exists())
        with self.assertRaises(ValueError):
            android.prepare(self.bundle, self.root / 'outside')

    def test_release_metadata_validation_and_revision_override(self):
        for version in ('1.0', '01.0.0', '1.0.0-beta', '1.1000.0', '1.0.0\n', '', None):
            self.config['version'] = version
            self.write_config()
            with self.subTest(version=version), self.assertRaises(ValueError):
                android.release_info()
        self.config['version'] = '1.0.0'
        self.write_config()
        for code in (0, -1, 2100000001, True, 1.5, '1000001'):
            with self.subTest(code=code), self.assertRaises(ValueError):
                android.release_info(code)
        self.assertEqual(android.release_info(1000001)['version_code'], 1000001)
        self.assertEqual(android.release_info()['version_code'], 1000000)
        with self.assertRaises(ValueError):
            android.payload(self.bundle, build_type='unknown')

    def test_check_validates_assets_licenses_metadata_and_plugins(self):
        with patch.object(android, 'inspect_manifest') as manifest:
            self.make_apk()
            self.assertEqual(android.check(self.bundle, self.apk), 'pass')
            manifest.assert_called_once_with(self.apk, '1.0.0', False, 1000000, 'debug')
            for changes in ({'other.html': b'other'}, {'licenses/LICENSE.md': b'other'},
                            {'android-build.json': b'{}'}, {'injected.js': b'other'}):
                self.make_apk(changes=changes)
                with self.subTest(changes=changes), self.assertRaises(ValueError):
                    android.check(self.bundle, self.apk)
            self.make_apk(bluetooth=False)
            with self.assertRaisesRegex(ValueError, 'Bluetooth plugin'):
                android.check(self.bundle, self.apk)

    def test_check_rejects_missing_and_duplicate_assets(self):
        self.make_apk()
        with warnings.catch_warnings():
            warnings.simplefilter('ignore', UserWarning)
            with zipfile.ZipFile(self.apk, 'a') as archive:
                archive.writestr('assets/public/other.html', b'editor')
        with self.assertRaisesRegex(ValueError, 'duplicate APK'):
            android.check(self.bundle, self.apk)
        with zipfile.ZipFile(self.apk, 'w') as archive:
            archive.writestr('assets/public/other.html', b'editor')
        with self.assertRaisesRegex(ValueError, 'missing APK'):
            android.check(self.bundle, self.apk)
        self.make_apk(mixed=False)                       # a web view that cannot reach a Raspberry Pi
        with patch.object(android, 'inspect_manifest'), self.assertRaisesRegex(ValueError, 'allowMixedContent'):
            android.check(self.bundle, self.apk)

    def test_release_check_requires_expected_certificate_but_no_private_key(self):
        self.make_apk(key='t3k_pub_example123', build_type='release')
        expected = 'ab' * 32
        with patch.dict(os.environ, {}, clear=True), patch.object(android, 'inspect_manifest'), \
                patch.object(android, 'check_signature') as signature:
            with self.assertRaises(ValueError):
                android.check(self.bundle, self.apk, key='t3k_pub_example123', build_type='release')
            self.assertEqual(android.check(self.bundle, self.apk, key='t3k_pub_example123', build_type='release', expected_signer=expected), 'pass')
            signature.assert_called_once_with(self.apk, expected)

    def test_manifest_checks_version_code_backup_debuggable_and_callback(self):
        badging = "package: name='com.hyperrig.editor' versionCode='1000000' versionName='1.0.0' platformBuildVersionName='16'\n"
        base = 'android:allowBackup(0x01010280)=(type 0x12)0x0\nandroid:networkSecurityConfig(0x01010527)=@0x7f120001\n'
        debug = 'android:debuggable(0x0101000f)=(type 0x12)0xffffffff\n'
        callback = ('android:scheme(0x1)="com.hyperrig.editor"\n'
                    'android:host(0x2)="tone3000"\nandroid:path(0x3)="/callback"\n')
        cases = [(badging, base + debug, 'debug', False, True),
                 (badging, base, 'release', False, True),
                 (badging, base + debug, 'release', False, False),
                 (badging, base, 'debug', False, False),
                 (badging.replace("'1000000'", "'999999'"), base + debug, 'debug', False, False),
                 (badging.replace("'1.0.0'", "'0.9.0'"), base + debug, 'debug', False, False),
                 (badging, base.replace('0x0\n', '0xffffffff\n') + debug, 'debug', False, False),
                 (badging, base + debug, 'debug', True, False),
                 (badging, base + debug + callback, 'debug', True, True),
                 (badging, base.replace('android:networkSecurityConfig', 'android:other') + debug, 'debug', False, False)]
        for badge, manifest, kind, tone, valid in cases:
            with self.subTest(kind=kind, tone=tone, valid=valid, badge=badge, manifest=manifest), \
                    patch.object(android, 'sdk_tool', return_value='aapt'), \
                    patch.object(android.subprocess, 'check_output', side_effect=[badge, manifest]):
                if valid:
                    android.inspect_manifest(self.apk, '1.0.0', tone, 1000000, kind)
                else:
                    with self.assertRaises(ValueError):
                        android.inspect_manifest(self.apk, '1.0.0', tone, 1000000, kind)

    def test_signing_fingerprint_and_secret_isolation(self):
        expected = 'ab' * 32
        with patch.dict(os.environ, {name: 'test-secret' for name in android.SIGNING_ENV}), \
                patch.object(android, 'apksigner_command', return_value=['java', '-jar', 'apksigner.jar']), \
                patch.object(android.subprocess, 'check_output', return_value='Signer #1 certificate SHA-256 digest: ' + expected + '\n') as run:
            android.check_signature(self.apk, expected.upper())
            self.assertFalse(set(android.SIGNING_ENV) & set(run.call_args.kwargs['env']))
            self.assertNotIn('test-secret', repr(run.call_args.args))
            run.return_value = 'Signer #1 certificate SHA-256 digest: ' + 'cd' * 32 + '\n'
            with self.assertRaisesRegex(ValueError, 'certificate differs'):
                android.check_signature(self.apk, expected)
            run.return_value += 'Signer #2 certificate SHA-256 digest: ' + expected + '\n'
            with self.assertRaises(ValueError):
                android.check_signature(self.apk, expected)
        for value in (None, '', 'not-a-digest', 'a' * 63):
            with self.assertRaises(ValueError):
                android.fingerprint(value)

    def test_release_requires_tone_before_signing_or_staging(self):
        output = self.root / 'build/release'
        with patch.object(android, 'signing_config') as signing:
            with self.assertRaisesRegex(ValueError, 'requires the publishable TONE3000 key'):
                android.build(self.bundle, output, build_type='release')
            signing.assert_not_called()
        self.assertFalse(output.exists())

    def test_release_fails_before_build_without_external_signing(self):
        output = self.root / 'build/release'
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaisesRegex(ValueError, 'release signing'):
                android.build(self.bundle, output, key='t3k_pub_example123', build_type='release')
        self.assertFalse(output.exists())
        store = self.app / 'test.jks'
        store.write_text('not a real key', encoding='utf-8')
        values = {name: 'fixture' for name in android.SIGNING_ENV}
        values.update(HYPERRIG_ANDROID_KEYSTORE=str(store), HYPERRIG_ANDROID_SIGNER_SHA256='ab' * 32)
        with patch.dict(os.environ, values):
            with self.assertRaisesRegex(ValueError, 'outside the Android source'):
                android.signing_config()

    def test_release_checks_unsigned_contents_before_signing(self):
        output = self.root / 'build/release'
        store = self.root / 'fixture.jks'
        store.write_text('not a real key', encoding='utf-8')
        values = {name: 'fixture-secret' for name in android.SIGNING_ENV}
        values.update(HYPERRIG_ANDROID_KEYSTORE=str(store), HYPERRIG_ANDROID_KEY_ALIAS='fixture',
                      HYPERRIG_ANDROID_SIGNER_SHA256='ab' * 32)
        events = []

        def run(argv, **kwargs):
            if ':app:assembleRelease' in argv:
                events.append('compile')
                unsigned = output / 'android/app/build/outputs/apk/release/app-release-unsigned.apk'
                unsigned.parent.mkdir(parents=True)
                unsigned.write_bytes(b'fake unsigned APK for orchestration test only')
            elif 'sign' in argv:
                events.append('sign')
                self.assertEqual(events, ['compile', 'check-unsigned', 'align', 'sign'])
                self.assertIn('env:HYPERRIG_ANDROID_STORE_PASSWORD', argv)
                self.assertNotIn('fixture-secret', repr(argv))
                Path(argv[argv.index('--out') + 1]).write_bytes(b'fake signed APK for orchestration test only')
            else:
                self.assertFalse(set(android.SIGNING_ENV) & set(kwargs['env']))
                if '-P' in argv:
                    events.append('align')

        with patch.dict(os.environ, values), patch.object(android.shutil, 'which', side_effect=lambda name: name), \
                patch.object(android, 'java_command', return_value='java'), \
                patch.object(android, 'sdk_tool', side_effect=lambda name: name), \
                patch.object(android, 'apksigner_command', return_value=['java', '-jar', 'apksigner.jar']), \
                patch.object(android.subprocess, 'check_output', side_effect=['v22.23.5\n', 'openjdk version "21.0.9"\n']), \
                patch.object(android.subprocess, 'run', side_effect=run), \
                patch.object(android, 'check_contents', side_effect=lambda *a, **k: events.append('check-unsigned')), \
                patch.object(android, 'check', return_value='pass') as checked:
            apk = android.build(self.bundle, output, key='t3k_pub_example123', build_type='release')
        self.assertEqual(apk.name, 'HyperRig-1.0.0-release.apk')
        self.assertEqual(checked.call_args.kwargs['expected_signer'], 'ab' * 32)
        report = json.loads((output / 'apk-check.json').read_bytes())
        self.assertEqual(report['release_signer_sha256'], 'ab' * 32)
        self.assertNotIn('fixture-secret', (output / 'apk-check.json').read_text())

    def test_build_passes_explicit_version_and_keeps_secrets_from_dependencies(self):
        output = self.root / 'build/debug'
        calls = []

        def run(argv, **kwargs):
            calls.append((argv, kwargs))
            if ':app:assembleDebug' in argv:
                apk = output / 'android/app/build/outputs/apk/debug/app-debug.apk'
                apk.parent.mkdir(parents=True)
                apk.write_bytes(b'fake APK for orchestration test only')

        with patch.dict(os.environ, {name: 'fixture-secret' for name in android.SIGNING_ENV}), \
                patch.object(android.shutil, 'which', side_effect=lambda name: name), \
                patch.object(android, 'java_command', return_value='java'), \
                patch.object(android, 'sdk_tool', return_value='aapt'), \
                patch.object(android.subprocess, 'check_output', side_effect=['v22.23.5\n', 'openjdk version "21.0.9"\n']), \
                patch.object(android.subprocess, 'run', side_effect=run), \
                patch.object(android, 'check', return_value='pass'):
            apk = android.build(self.bundle, output, version_code=1000001)
        self.assertEqual(apk.name, 'HyperRig-1.0.0-debug.apk')
        self.assertIn('--ignore-scripts', calls[0][0])
        self.assertIn('--no-audit', calls[0][0])
        self.assertIn('-PhyperrigVersion=1.0.0', calls[2][0])
        self.assertIn('-PhyperrigVersionCode=1000001', calls[2][0])
        for argv, kwargs in calls:
            self.assertFalse(set(android.SIGNING_ENV) & set(kwargs['env']))
            self.assertNotIn('fixture-secret', repr(argv))
        report = json.loads((output / 'apk-check.json').read_bytes())
        self.assertFalse(report['device_tested'])
        self.assertFalse(report['tone3000_enabled'])
        self.assertEqual(report['version_code'], 1000001)


if __name__ == '__main__':
    unittest.main()
