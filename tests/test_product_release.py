"""The release of the product: its pins, its archives, and what it refuses. Nothing is built or downloaded here."""
import io
import json
import re
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools import build_product_release as release  # noqa: E402


class Release(unittest.TestCase):
    def setUp(self):
        (ROOT / 'build').mkdir(exist_ok=True)
        holder = tempfile.TemporaryDirectory(dir=ROOT / 'build')
        self.addCleanup(holder.cleanup)
        self.out = Path(holder.name)

    def test_the_pins(self):
        lock = json.loads(release.LOCK.read_bytes())
        self.assertRegex(lock['toolchain']['sha256'], '^[0-9a-f]{64}$')
        self.assertTrue(lock['toolchain']['url'].startswith('https://') and lock['toolchain']['directory'].startswith('tools/vendor/'))
        for path, pin in lock['repositories'].items():
            self.assertTrue(path.startswith('upstream/'))
            self.assertRegex(pin['commit'], '^[0-9a-f]{40}$')
        for tool in ('tools/build_hyperrig_mini_image.py', 'tools/build_mini_stage.py'):
            self.assertIn(lock['toolchain']['directory'], (ROOT / tool).read_text(encoding='utf-8'))
        sealed = json.loads((ROOT / lock['editor_base']['lock']).read_bytes())
        from tools import build_mini_dev_editor as editor
        self.assertEqual(editor.BASE, ROOT / lock['editor_base']['directory'])
        for name, wanted in editor.INPUTS.items():
            self.assertEqual(sealed['files'][lock['editor_base']['prefix'] + name]['sha256'], wanted)
        self.assertRegex(lock['android']['certificate_sha256'], '^[0-9a-f]{64}$')
        if 'firmware' in lock:                               # a release that ships a sealed firmware: tests/test_seal_mini_firmware.py has the rest
            pin = lock['firmware']
            seal = json.loads((ROOT / pin['lock']).read_bytes())
            self.assertTrue(pin['directory'].startswith('build/') and pin['prefix'] == 'firmware/')
            self.assertTrue(seal['tag'].startswith('build-inputs-') and seal['asset'].endswith('.zip') and seal['repository'] == sealed['repository'])
            self.assertTrue(all(name.startswith(pin['prefix']) and re.fullmatch('[0-9a-f]{64}', f['sha256']) for name, f in seal['files'].items()))
            workflow = (ROOT / '.github/workflows/release.yml').read_text(encoding='utf-8')
            self.assertEqual(workflow.count('--no-firmware'), 3)    # only the job parts fetches it: the others take the firmware of the parts
        if 'bluetooth' in lock:                              # the firmware with Bluetooth audio, built here from the SDK's libraries
            self.assertNotIn('firmware', lock, 'a release ships one firmware')
            self.assertTrue((ROOT / lock['bluetooth']['sdk_lock']).is_file() and (ROOT / lock['bluetooth']['builder']).is_file())
            workflow = (ROOT / '.github/workflows/release.yml').read_text(encoding='utf-8')
            self.assertEqual(workflow.count('--no-firmware'), 4)    # only the job parts fetches the libraries and builds it
            # the firmware checks run in the shards of the job checks, on each firmware of the release; the draft waits for every check
            if lock['bluetooth'].get('one_firmware') is True:   # since 1.3.0: the firmware with Bluetooth audio is the only one
                self.assertIn("- firmware: hyperrig\n            folder: firmware\n            only: \"'fw:*' stage_target installer pytest\"", workflow)
                self.assertNotIn('firmware-bt', workflow)
            else:
                self.assertIn("- firmware: bluetooth\n            folder: firmware-bt\n            only: \"'fw:*'\"", workflow)
            self.assertIn('--firmware build/release-parts/${{ matrix.folder }}', workflow)
            self.assertIn('needs: [program, checks, checks-pages, checks-program]', workflow)

    def test_firmware_ci_installs_the_usb_audio_numeric_dependency(self):
        workflow = (ROOT / '.github/workflows/release.yml').read_text(encoding='utf-8')
        checks = workflow.split('\n  checks:\n', 1)[1].split('\n  checks-pages:', 1)[0]
        pins = re.findall(r'\bnumpy==([0-9]+\.[0-9]+\.[0-9]+)\b', checks)
        self.assertEqual(len(pins), 1, 'firmware checks need a pinned NumPy installation')
        self.assertIn('numpy==' + pins[0], (ROOT / 'docs/RELEASE_BUILD.md').read_text(encoding='utf-8'))
        self.assertIn('import numpy as np', (ROOT / 'tools/check_mini_uac.py').read_text(encoding='utf-8'))

    def test_the_versions(self):
        for good in ('0.2.0', '1.10.3', '0.2.0-beta.1', '0.2.0-dev.6'):
            self.assertEqual(release.version_of(good), good)
        for bad in ('', '0.2', 'v0.2.0', '0.2.0 ', '0.2.0-rc1', '0.2.0-beta', '../0.2.0'):
            with self.assertRaises(ValueError):
                release.version_of(bad)

    def test_a_tree_with_changes_or_of_another_version_is_refused(self):
        with mock.patch.object(release, 'git', side_effect=lambda *a, **k: ' M file' if a[0] == 'status' else 'c' * 40):
            with self.assertRaisesRegex(ValueError, 'changes'):
                release.source('0.2.0')
        here = (ROOT / 'firmware/ultrarig/mini/product/VERSION').read_text(encoding='ascii').strip()
        with mock.patch.object(release, 'git', side_effect=lambda *a, **k: '' if a[0] == 'status' else 'c' * 40):
            self.assertEqual(release.source(here), 'c' * 40)
            with self.assertRaisesRegex(ValueError, 'version'):
                release.source('9.9.9')

    def test_a_download_is_what_is_pinned_or_nothing(self):
        with mock.patch.object(release, 'urlopen', return_value=io.BytesIO(b'other')):
            with self.assertRaisesRegex(ValueError, 'not the pinned file'):
                release.download('https://example.invalid/x.zip', release.sha(b'wanted'))
        with mock.patch.object(release, 'urlopen', return_value=io.BytesIO(b'wanted')):
            self.assertEqual(release.download('https://example.invalid/x.zip', release.sha(b'wanted')), b'wanted')

    def test_the_editor_base_is_the_sealed_one(self):
        def packed(files):
            raw = io.BytesIO()
            with zipfile.ZipFile(raw, 'w') as z:
                for name, body in files.items():
                    z.writestr(name, body)
            return raw.getvalue()
        files = {'editor/web/a.js': b'a', 'other/x': b'x'}
        raw = packed(files)
        seal = {'sha256': release.sha(raw), 'files': {n: {'bytes': len(b), 'sha256': release.sha(b)} for n, b in files.items()}}
        self.assertEqual(release.sealed_files(raw, seal, 'editor/'), {'web/a.js': b'a'})
        with self.assertRaisesRegex(ValueError, 'archive is not'):
            release.sealed_files(raw + b' ', seal, 'editor/')
        other = {**seal, 'files': {**seal['files'], 'editor/web/a.js': {'bytes': 1, 'sha256': release.sha(b'b')}}}
        with self.assertRaisesRegex(ValueError, 'not the sealed one'):
            release.sealed_files(raw, other, 'editor/')
        for name in ('editor/../x', 'editor//x', 'editor/a:b'):
            raw = packed({name: b'a'})
            with self.assertRaisesRegex(ValueError, 'strange path'):
                release.sealed_files(raw, {'sha256': release.sha(raw), 'files': {name: {'bytes': 1, 'sha256': release.sha(b'a')}}}, 'editor/')

    def test_an_archive_is_the_same_when_it_is_made_again(self):
        files = {'b/two.txt': b'2' * 4000, 'a.txt': b'1'}
        for name in ('one.zip', 'again.zip'):
            release.archive(self.out / name, files)
        self.assertEqual((self.out / 'one.zip').read_bytes(), (self.out / 'again.zip').read_bytes())
        with zipfile.ZipFile(self.out / 'one.zip') as z:
            self.assertEqual({n: z.read(n) for n in z.namelist()}, files)

    PAGES = {'index.html': b'<!doctype html>', 'product-backup.js': b'// code'}

    def editor(self, pages=None, area=b'image', version='0.2.0', more=None, changed=None):
        """An editor archive as finish makes it: the bundle under editor/, its record naming each file."""
        files = {**{f'editor/web/{n}': v for n, v in (pages or self.PAGES).items()},
                 **{f'editor/{n}': b'n' for n in ('NOTICE.md', 'LICENSE.md', 'THIRD_PARTY_LICENSES.md')}}
        meta = {'kind': 'k', 'area': {'area_sha256': release.sha(area), 'product': {'version': version}},
                'files': {n: release.sha(v) for n, v in files.items()}}
        return {'README.txt': b'r', 'editor/bundle.json': json.dumps(meta).encode(),
                **{f'editor/{n}': v for n, v in files.items()}, **(changed or {}), **(more or {})}

    def made(self, extra=None, image=b'image', carried=b'image', editor=None, guide=None):
        out = self.out / 'release'
        out.mkdir()
        inside = 'HyperRig/resources/app/installer/firmware/'
        program = {inside + 'image.bin': carried, inside + 'stage-package.bin': b'loader', 'HyperRig/licenses/NOTICE.md': b'n',
                   **{f'HyperRig/resources/app/editor/web/{n}': v for n, v in self.PAGES.items()}, **(extra or {})}
        release.archive(out / 'HyperRig-0.2.0-Windows-x64.zip', program)
        release.archive(out / 'HyperRig-0.2.0-firmware.zip', {'firmware/hyperrig-mini.app-area.bin': image, 'loader/stage-package.bin': b'loader', 'licenses/NOTICE.md': b'n'})
        release.archive(out / 'HyperRig-0.2.0-editor.zip', editor or self.editor())
        if guide:                                            # (the files of its archive, what the record says of it), as guide_files gives them
            release.archive(out / 'HyperRig-0.2.0-guide.zip', guide[0])
        about = {'version': '0.2.0', 'commit': 'c' * 40, 'firmware': {}, 'area_sha256': release.sha(b'image'), 'loader_package_sha256': release.sha(b'loader'),
                 **({'guide': guide[1]} if guide and guide[1] else {}),
                 'artifacts': {p.name: {'sha256': release.sha(p.read_bytes()), 'bytes': p.stat().st_size} for p in out.glob('*.zip')}}
        (out / 'provenance.json').write_text(json.dumps(about), encoding='ascii')
        (out / 'SHA256SUMS').write_text(''.join(f'{release.sha(p.read_bytes())}  {p.name}\n' for p in sorted(out.iterdir())), encoding='ascii')
        return out

    def test_a_release_is_verified(self):
        self.assertEqual(release.verify(self.made())['result'], 'pass')

    def test_the_notes_say_what_is_new_and_how_to_update(self):
        version = (ROOT / 'firmware/ultrarig/mini/product/VERSION').read_text(encoding='ascii').strip()
        if '-' not in version:
            text = release.notes({'version': version, 'firmware': {'build_id': '0' * 16}, 'commit': '0' * 40})
            docs = f'https://github.com/danmigdev/hyperrig/blob/v{version}'
            self.assertIn(f'**New in {version}**\n\n' + release.linked(release.changes(version), docs), text)
            self.assertIn('Update now', text)
            self.assertNotRegex(text, r'\]\((?!https://)')         # no link that leads nowhere on the release's page
        docs = 'https://github.com/danmigdev/hyperrig/blob/v1.1.0'
        self.assertEqual(release.linked('a [manual](MANUAL.md#bluetooth), the [guide](../INSTALLATION.md#update), '
                                        '[a page](https://example.org/x), [here](#up)', docs),
                         f'a [manual]({docs}/docs/MANUAL.md#bluetooth), the [guide]({docs}/INSTALLATION.md#update), '
                         '[a page](https://example.org/x), [here](#up)')
        page = '# Changes\n\n## 1.1.0\n\n- one\n- two\n\n## 1.0.0\n\nThe first.\n'
        self.assertEqual(release.changes('1.1.0', page), '- one\n- two')
        self.assertEqual(release.changes('1.0.0', page), 'The first.')
        for missing in ('1.2.0', '1.0'):
            with self.assertRaisesRegex(ValueError, 'nothing for'):
                release.changes(missing, page)
        with self.assertRaisesRegex(ValueError, 'nothing for'):
            release.changes('1.0.0', '## 1.0.0\n\n## 0.9.0\n\nx\n')

    def test_the_notes_of_a_release_with_the_app_say_so(self):
        version = (ROOT / 'firmware/ultrarig/mini/product/VERSION').read_text(encoding='ascii').strip()
        if '-' in version:
            self.skipTest('a development version has no notes')
        about = {'version': version, 'firmware': {'build_id': '0' * 16}, 'commit': '0' * 40}
        app = {'version': version, 'version_code': 7, 'editor_version': version}
        with mock.patch.object(release, 'android_release', return_value=None):
            plain = release.notes(about)
        with mock.patch.object(release, 'android_release', return_value=app):
            both = release.notes(about)
            with_pi = release.notes({**about, 'rpi': {'built_twice': True}})
        self.assertNotIn('Android.apk', plain)
        self.assertNotIn('the editor for Android', plain.split('\n', 1)[0])
        self.assertIn(f'`HyperRig-{version}-Android.apk` is the signed Android editor.', both)
        self.assertIn(f'`HyperRig-{version}-Android.apk` is the editor over Bluetooth', both)
        self.assertNotIn('over the local network for a Raspberry Pi', both)
        self.assertIn('over Bluetooth for a TANK-MINI or over the local network for a Raspberry Pi', with_pi)
        self.assertIn('Live two-input audio remains unverified', with_pi)
        for text in (plain, both, with_pi):
            self.assertNotRegex(text, r'\]\((?!https://)')
        info = json.loads((ROOT / 'app/android/release.json').read_bytes())
        self.assertEqual(release.android_release(info['version']), info)
        self.assertIsNone(release.android_release('0.0.1'))

    def app(self, out, **changed):
        """A signed app and its check, as tools/build_android_editor.py leaves them, of the release made() made."""
        with zipfile.ZipFile(out / 'HyperRig-0.2.0-editor.zip') as e:
            bundle = e.read('editor/bundle.json')
        built = {'application_id': 'com.hyperrig.editor', 'source_bundle_sha256': release.sha(bundle), 'area_sha256': release.sha(b'image'), 'firmware': {},
                 **changed.pop('built', {})}
        raw = io.BytesIO()
        with zipfile.ZipFile(raw, 'w') as z:
            z.writestr('assets/public/android-build.json', json.dumps(built))
            z.writestr('classes.dex', b'code')
        apk = self.out / 'app-release.apk'
        apk.write_bytes(raw.getvalue())
        pin = json.loads(release.LOCK.read_bytes())['android']['certificate_sha256']
        info = {'result': 'pass', 'build_type': 'release', 'apk_sha256': release.sha(raw.getvalue()), 'app_version': '0.2.0', 'version_code': 7,
                'provenance_sha256': release.sha(json.dumps(built).encode()), 'release_signer_sha256': pin, 'tone3000_enabled': True,
                'patchstorage_enabled': True, **changed}
        check = self.out / 'apk-check.json'
        check.write_text(json.dumps(info), encoding='ascii')
        return apk, check

    def test_the_android_app_is_added_when_it_is_of_the_release(self):
        ours = {'version': '0.2.0', 'version_code': 7, 'editor_version': '0.2.0'}
        out = self.made()
        with mock.patch.object(release, 'android_release', return_value=ours):
            for message, changed in (('not the one of its check', {'apk_sha256': '0' * 64}), ('not the one of its check', {'build_type': 'debug'}),
                                     ('another version', {'app_version': '0.2.1'}), ('another version', {'version_code': 8}),
                                     ('certificate of the lock', {'release_signer_sha256': 'f' * 64}),
                                     ("not built from this release's editor archive", {'built': {'source_bundle_sha256': '0' * 64}}),
                                     ("not built from this release's editor archive", {'built': {'area_sha256': '0' * 64}})):
                with self.assertRaisesRegex(ValueError, message):
                    release.android(out, *self.app(out, **changed))
                self.assertEqual(release.attached(out), ['HyperRig-0.2.0-Windows-x64.zip', 'HyperRig-0.2.0-editor.zip', 'HyperRig-0.2.0-firmware.zip', 'provenance.json'])
            done = release.android(out, *self.app(out))
            self.assertEqual((done['result'], done['android']['file'], done['android']['version_code']), ('pass', 'HyperRig-0.2.0-Android.apk', 7))
            self.assertIn('HyperRig-0.2.0-Android.apk', (out / 'SHA256SUMS').read_text(encoding='ascii'))
            self.assertEqual(release.verify(out)['artifacts']['HyperRig-0.2.0-Android.apk']['sha256'], done['android']['apk_sha256'])
            with self.assertRaisesRegex(ValueError, 'has its Android app already'):
                release.android(out, *self.app(out))
        with mock.patch.object(release, 'android_release', return_value=None):
            for p in out.iterdir():
                p.unlink()
            out.rmdir()
            out = self.made()
            with self.assertRaisesRegex(ValueError, "not this version's"):
                release.android(out, *self.app(out))

    def test_an_app_that_the_record_does_not_have_is_refused(self):
        out = self.made()
        (out / 'HyperRig-0.2.0-Android.apk').write_bytes(b'an app')
        (out / 'SHA256SUMS').write_text(''.join(f'{release.sha((out / n).read_bytes())}  {n}\n' for n in release.attached(out)), encoding='ascii')
        with self.assertRaisesRegex(ValueError, 'the record does not have'):
            release.verify(out)

    def test_the_checksums_name_what_is_attached(self):
        out = self.made()
        (out / 'NOTES.md').write_bytes(b'the text of the page')
        self.assertEqual(release.attached(out), ['HyperRig-0.2.0-Windows-x64.zip', 'HyperRig-0.2.0-editor.zip', 'HyperRig-0.2.0-firmware.zip', 'provenance.json'])
        self.assertEqual(release.verify(out)['result'], 'pass')
        (out / 'more.txt').write_bytes(b'x')
        with self.assertRaisesRegex(ValueError, 'checksums'):
            release.verify(out)

    def test_a_changed_file_another_firmware_and_a_key_are_refused(self):
        out = self.made()
        (out / 'provenance.json').write_bytes(b'{}')
        with self.assertRaisesRegex(ValueError, 'checksums'):
            release.verify(out)
        for p in out.iterdir():
            p.unlink()
        out.rmdir()
        with self.assertRaisesRegex(ValueError, 'another one'):
            release.verify(self.made(carried=b'another'))
        for p in out.iterdir():
            p.unlink()
        out.rmdir()
        with self.assertRaisesRegex(ValueError, 'must not be shipped'):
            release.verify(self.made({'HyperRig/signing.key': b'x'}))
        for name in ('HyperRig/resources/app/editor/web/product-backup.js', 'HyperRig/resources/app/editor/web/product-ui.css', 'HyperRig/licenses/NOTICE.md'):
            self.assertTrue(release.shippable(name), name)
        for name in ('HyperRig/pedal-backup.json', 'HyperRig/backups/area.bin', 'HyperRig/Backup.BIN', 'HyperRig/logs/editor.jsonl', 'HyperRig/run.log', 'HyperRig/../x', 'HyperRig/a.pfx'):
            self.assertFalse(release.shippable(name), name)

    def test_the_editor_archive_is_the_bundle_of_the_program(self):
        def refused(message, editor=None, extra=None):
            for p in self.out.glob('release/*'):
                p.unlink()
            if (self.out / 'release').exists():
                (self.out / 'release').rmdir()
            with self.assertRaisesRegex(ValueError, message):
                release.verify(self.made(extra, editor=editor))
        refused('not its bundle', self.editor(changed={'editor/editor/web/index.html': b'<!doctype html> changed'}))
        refused('not its bundle', self.editor(more={'editor/editor/web/more.js': b'x'}))
        refused('another firmware', self.editor(area=b'other'))
        refused('another firmware', self.editor(version='0.2.1'))
        refused('not the editor of the program', self.editor(pages={**self.PAGES, 'index.html': b'<!doctype html> other'}))
        refused('not the editor of the program', extra={'HyperRig/resources/app/editor/web/more.js': b'x'})
        refused('must not be shipped', self.editor(more={'editor/pedal-backup.json': b'x'}))
        notices = self.editor()
        del notices['editor/editor/NOTICE.md']
        meta = json.loads(notices['editor/bundle.json'])
        del meta['files']['editor/NOTICE.md']
        notices['editor/bundle.json'] = json.dumps(meta).encode()
        refused("notices are missing", notices)

    # -- the guide of a release: HyperRig-X.Y.Z-guide.zip ------------------------------------------------------------------
    def guide(self, page='The way in.\n', edition='For HyperRig 0.2.0', more=None, record=None, without=()):
        """A guide's archive and its record as guide_files makes them, of a small guide made here: one page, a style and a script."""
        from tools import build_guide_site as site
        holder = tempfile.TemporaryDirectory(dir=self.out)
        self.addCleanup(holder.cleanup)
        source = Path(holder.name)
        (source / 'assets').mkdir()
        (source / 'nav.json').write_text(json.dumps({'title': 'Guide', 'edition': edition, 'sections': [{'title': 'Start', 'pages': ['index']}]}), encoding='utf-8')
        (source / 'index.md').write_text('# The guide\n\n' + page, encoding='utf-8')
        (source / 'assets/site.css').write_text('body { margin: 0; }\n', encoding='utf-8')
        (source / 'assets/site.js').write_text('document.documentElement.className = "js";\n', encoding='utf-8')
        files = {**site.render(source)[0], **(more or {})}
        listed = site.manifest(files)
        said = {'file': 'HyperRig-0.2.0-guide.zip', 'edition': edition, 'pages': 1, 'files': len(files), 'site_sha256': release.sha(listed), **(record or {})}
        whole = {**files, site.MARKER: listed, 'README.txt': b'r', 'licenses/NOTICE.md': b'n', 'licenses/LICENSE.md': b'l'}
        return {n: d for n, d in whole.items() if n not in without}, said

    def again(self, **more):
        for p in self.out.glob('release/*'):
            p.unlink()
        if (self.out / 'release').exists():
            (self.out / 'release').rmdir()
        return self.made(**more)

    def test_the_guide_of_a_release_is_verified(self):
        out = self.made(guide=self.guide())
        done = release.verify(out)
        self.assertEqual(done['result'], 'pass')
        name = 'HyperRig-0.2.0-guide.zip'
        self.assertEqual(done['artifacts'][name]['sha256'], release.sha((out / name).read_bytes()))
        self.assertIn(f'{release.sha((out / name).read_bytes())}  {name}\n', (out / 'SHA256SUMS').read_text(encoding='ascii'))
        self.assertIn(name, release.attached(out))
        # a release from before the guide is verified as it was
        self.assertEqual(release.verify(self.again())['result'], 'pass')

    def test_a_guide_that_is_not_the_one_of_the_record_is_refused(self):
        files, said = self.guide()

        def refused(message, guide):
            with self.assertRaisesRegex(ValueError, message):
                release.verify(self.again(guide=guide))
        refused('a guide that the record does not have', (files, None))
        refused('not its site', ({**files, 'index.html': files['index.html'] + b'<p>more</p>'}, said))
        refused('not its site', ({**files, 'more.html': b'<!doctype html>'}, said))
        refused('not its site', (files, {**said, 'site_sha256': '0' * 64}))
        refused("not the guide's", self.guide(more={'tool.exe': b'MZ'}))
        refused("not the guide's", self.guide(more={'pedal-backup.bin': b'x'}))
        refused('links that do not hold', self.guide(more={'more.html': b'<!doctype html><a href="gone.html">x</a>'}))
        refused('links that do not hold', self.guide(more={'more.html': b'<!doctype html><script src="https://cdn.example.com/x.js"></script>'}))
        refused('links that do not hold', self.guide(more={'assets/more.js': b'fetch("https://example.com/collect");'}))
        refused('another version', self.guide(edition='For HyperRig 0.3.0'))
        refused('another version', self.guide(edition='For HyperRig 0.2.0, which is in development'))      # a release does not say so
        refused('another version', self.guide(record={'edition': 'For HyperRig 0.2.0 '}))                  # not what its pages say
        refused('notice is missing', self.guide(without=('licenses/NOTICE.md',)))
        refused('a guide that the record does not have', (files, {**said, 'file': 'HyperRig-0.2.1-guide.zip'}))
        with self.assertRaisesRegex(ValueError, 'the record does not have'):                               # the record names a guide that is not attached
            out = self.again()
            about = json.loads((out / 'provenance.json').read_bytes())
            (out / 'provenance.json').write_text(json.dumps({**about, 'guide': said}), encoding='ascii')
            (out / 'SHA256SUMS').write_text(''.join(f'{release.sha(p.read_bytes())}  {p.name}\n' for p in sorted(out.iterdir()) if p.name != 'SHA256SUMS'), encoding='ascii')
            release.verify(out)

    def test_the_guide_says_which_version_it_is_for(self):
        for edition, version, ok in (('For HyperRig 1.3.0, which is in development', '1.3.0-dev.6', True), ('For HyperRig 1.3.0, which is in development', '1.3.0-beta.1', True),
                                     ('For HyperRig 1.3.0', '1.3.0', True), ('For HyperRig 1.3.0, which is in development', '1.3.0', False),
                                     ('For HyperRig 1.3.0', '1.3.0-dev.6', False), ('For HyperRig 1.3.0', '1.4.0', False), ('', '1.3.0', False)):
            self.assertEqual(release.guide_edition(edition, version), ok, (edition, version))

    def test_the_guide_of_the_repository_is_what_a_release_carries(self):
        from tools import build_guide_site as site
        version = (ROOT / 'firmware/ultrarig/mini/product/VERSION').read_text(encoding='ascii').strip()
        files, said = release.guide_files(version, 'c' * 40)
        self.assertEqual(said['file'], f'HyperRig-{version}-guide.zip')
        self.assertEqual((said['pages'], said['files']), (len([n for n in files if n.endswith('.html')]), len(files) - 4))
        self.assertIn(f"For HyperRig {version.split('-')[0]}", said['edition'])
        self.assertEqual(files['README.txt'].count(b'\n'), files['README.txt'].count(b'\r\n'))            # as the other archives' are, for Notepad
        self.assertIn(b'open index.html', files['README.txt'])
        self.assertEqual(files['licenses/NOTICE.md'], (ROOT / 'release/NOTICE.md').read_bytes())
        self.assertEqual(files['licenses/LICENSE.md'], (ROOT / release.LICENSES['LICENSE.md']).read_bytes())
        site_files = {n: d for n, d in files.items() if n not in (site.MARKER, 'README.txt') and not n.startswith('licenses/')}
        self.assertEqual(site_files, site.render()[0])                                                    # the site, and nothing else of it
        self.assertEqual(files[site.MARKER], site.manifest(site_files))
        for name in ('one.zip', 'again.zip'):
            release.archive(self.out / name, release.guide_files(version, 'c' * 40)[0])
        self.assertEqual((self.out / 'one.zip').read_bytes(), (self.out / 'again.zip').read_bytes())      # the same when it is made again
        with zipfile.ZipFile(self.out / 'one.zip') as g:
            self.assertIn('index.html', g.namelist())                                                     # at the top: extract, and open it
            release.guide_archive(g, {'version': version, 'guide': said})
            with self.assertRaisesRegex(ValueError, 'another version'):
                release.guide_archive(g, {'version': '0.1.0', 'guide': said})
        with self.assertRaisesRegex(ValueError, 'the guide is not for 0.1.0'):
            release.guide_files('0.1.0', 'c' * 40)

    def test_the_notes_name_the_guide(self):
        with mock.patch.object(release, 'changes', return_value='- new'), mock.patch.object(release, 'android_release', return_value=None):
            text = release.notes({'version': '9.9.9', 'firmware': {'build_id': '0' * 16}, 'commit': '0' * 40})
        self.assertIn('- `HyperRig-9.9.9-guide.zip` contains the offline guide. Extract it and open `index.html`.\n', text)
        self.assertIn('The [guide](https://danmigdev.github.io/hyperrig/)', text)
        self.assertEqual(release.GUIDE_PAGES, 'https://danmigdev.github.io/hyperrig/')
        self.assertNotRegex(text, r'\]\((?!https://)')

    def test_finish_adds_the_guide_to_the_files_of_a_release(self):
        """finish with what it does not make here put in its place (the commit, the program that the desktop builder makes): the
        firmware, program and editor archives as before, and the guide beside them, in the record, the checksums and the notes."""
        version = (ROOT / 'firmware/ultrarig/mini/product/VERSION').read_text(encoding='ascii').strip()
        parts, image, loader = self.out / 'parts', b'image of the firmware', b'loader'
        for folder in ('firmware', 'loader', 'editor/editor/web'):
            (parts / folder).mkdir(parents=True)
        (parts / 'firmware/hyperrig-mini.app-area.bin').write_bytes(image)
        (parts / 'firmware/build-manifest.json').write_text(json.dumps({'area_sha256': release.sha(image), 'product': {'build_id': 'b' * 16}}), encoding='ascii')
        (parts / 'loader/stage-package.bin').write_bytes(loader)
        (parts / 'loader/report.json').write_bytes(b'{}')
        inner = {**{f'editor/web/{n}': v for n, v in self.PAGES.items()}, **{f'editor/{n}': b'n' for n in ('NOTICE.md', 'LICENSE.md', 'THIRD_PARTY_LICENSES.md')}}
        for name, data in inner.items():
            (parts / 'editor' / name).write_bytes(data)
        (parts / 'editor/bundle.json').write_text(json.dumps({'kind': 'k', 'area': {'area_sha256': release.sha(image), 'product': {'version': version}},
                                                              'files': {n: release.sha(v) for n, v in inner.items()}}), encoding='ascii')
        (parts / 'parts.json').write_text(json.dumps({'version': version, 'commit': 'c' * 40, 'firmware': {'build_id': 'b' * 16}, 'area_sha256': release.sha(image),
                                                      'loader_package_sha256': release.sha(loader), 'one_firmware': True}), encoding='ascii')

        def program(name, *argv):                            # tools/build_desktop_editor.py: the program's folder, with the firmware and the editor in it
            self.assertEqual(name, 'build_desktop_editor')
            folder = ROOT / argv[argv.index('--output') + 1] / 'HyperRig'
            for path, data in {'resources/app/installer/firmware/image.bin': image, 'resources/app/installer/firmware/stage-package.bin': loader, 'licenses/NOTICE.md': b'n',
                               'HyperRig.exe': b'MZ', **{f'resources/app/editor/web/{n}': v for n, v in self.PAGES.items()}}.items():
                (folder / path).parent.mkdir(parents=True, exist_ok=True)
                (folder / path).write_bytes(data)

        out = self.out / 'finished'
        with mock.patch.object(release, 'source', return_value='c' * 40), mock.patch.object(release, 'tool', side_effect=program), \
                mock.patch.object(release, 'changes', return_value='- new'):
            done = release.finish(version, parts.relative_to(ROOT), out.relative_to(ROOT))
        names = [f'HyperRig-{version}-{kind}.zip' for kind in ('Windows-x64', 'editor', 'firmware', 'guide')]
        self.assertEqual(release.attached(out), [*names, 'provenance.json'])
        self.assertEqual((done['result'], sorted(done['artifacts'])), ('pass', names))
        about, sums = json.loads((out / 'provenance.json').read_bytes()), (out / 'SHA256SUMS').read_text(encoding='ascii')
        guide = out / names[3]
        self.assertEqual(about['guide']['file'], names[3])
        self.assertEqual(about['artifacts'][names[3]], {'sha256': release.sha(guide.read_bytes()), 'bytes': guide.stat().st_size})
        self.assertIn(f'{release.sha(guide.read_bytes())}  {names[3]}\n', sums)
        self.assertIn(f'- `{names[3]}` contains the offline guide', (out / 'NOTES.md').read_text(encoding='utf-8'))
        with zipfile.ZipFile(guide) as g:
            self.assertEqual(release.sha(g.read('guide-site.json')), about['guide']['site_sha256'])
            self.assertIn(b'Commit ' + b'c' * 40, g.read('README.txt'))
        with zipfile.ZipFile(out / names[0]) as z, zipfile.ZipFile(out / names[2]) as f:                  # the others, as they were
            self.assertEqual(z.read('HyperRig/resources/app/installer/firmware/image.bin'), image)
            self.assertEqual(f.read('firmware/hyperrig-mini.app-area.bin'), image)
            self.assertNotIn('guide', ' '.join(z.namelist() + f.namelist()))
        guide.unlink()                                       # a release whose record names a guide is not whole without it
        with self.assertRaises(ValueError):
            release.verify(out.relative_to(ROOT))

    def test_the_notice_names_the_licences_of_the_firmware_archive(self):
        notice = (ROOT / 'release/NOTICE.md').read_text(encoding='utf-8')
        named = set(re.findall(r'`([\w./-]+\.(?:md|txt|html))`', notice))
        self.assertTrue(set(release.LICENSES) - {'NOTICE.md'} <= named)
        self.assertIn('Required Notice: Copyright (c) 2026 Manuel Aguirre', notice)
        for path in release.LICENSES.values():
            self.assertTrue((ROOT / path).is_file(), path)

    def finished_with_a_pi(self, carried=None):
        """finish of parts that have HyperRig for a Raspberry Pi; the program that the desktop builder makes carries `carried`
        (the parts' package when None). Returns the folder of the release and the package."""
        version = (ROOT / 'firmware/ultrarig/mini/product/VERSION').read_text(encoding='ascii').strip()
        parts, image, loader, package = self.out / 'parts', b'image of the firmware', b'loader', b'package for a Raspberry Pi'
        for folder in ('firmware', 'loader', 'editor/editor/web', 'rpi'):
            (parts / folder).mkdir(parents=True)
        (parts / 'firmware/hyperrig-mini.app-area.bin').write_bytes(image)
        (parts / 'firmware/build-manifest.json').write_text(json.dumps({'area_sha256': release.sha(image), 'product': {'build_id': 'b' * 16}}), encoding='ascii')
        (parts / 'loader/stage-package.bin').write_bytes(loader)
        (parts / 'loader/report.json').write_bytes(b'{}')
        (parts / release.RPI_PACKAGE).write_bytes(package)
        inner = {**{f'editor/web/{n}': v for n, v in self.PAGES.items()}, **{f'editor/{n}': b'n' for n in ('NOTICE.md', 'LICENSE.md', 'THIRD_PARTY_LICENSES.md')}}
        for name, data in inner.items():
            (parts / 'editor' / name).write_bytes(data)
        (parts / 'editor/bundle.json').write_text(json.dumps({'kind': 'k', 'area': {'area_sha256': release.sha(image), 'product': {'version': version}},
                                                              'files': {n: release.sha(v) for n, v in inner.items()}}), encoding='ascii')
        (parts / 'parts.json').write_text(json.dumps({'version': version, 'commit': 'c' * 40, 'firmware': {'build_id': 'b' * 16}, 'area_sha256': release.sha(image),
                                                      'loader_package_sha256': release.sha(loader), 'one_firmware': True,
                                                      'rpi': {'file': release.RPI_PACKAGE, 'sha256': release.sha(package)}}), encoding='ascii')
        asked = []

        def program(name, *argv):                            # tools/build_desktop_editor.py: the program, with the package for a Pi when it is asked to carry one
            asked.append(argv)
            folder = ROOT / argv[argv.index('--output') + 1] / 'HyperRig'
            files = {'resources/app/installer/firmware/image.bin': image, 'resources/app/installer/firmware/stage-package.bin': loader, 'licenses/NOTICE.md': b'n',
                     'HyperRig.exe': b'MZ', **{f'resources/app/editor/web/{n}': v for n, v in self.PAGES.items()}}
            if '--rpi' in argv:
                files['resources/app/rpi/hyperrig-rpi.tar.gz'] = package if carried is None else carried
            for path, data in files.items():
                (folder / path).parent.mkdir(parents=True, exist_ok=True)
                (folder / path).write_bytes(data)

        out = self.out / 'finished'
        with mock.patch.object(release, 'source', return_value='c' * 40), mock.patch.object(release, 'tool', side_effect=program), \
                mock.patch.object(release, 'changes', return_value='- new'):
            release.finish(version, parts.relative_to(ROOT), out.relative_to(ROOT))
        self.assertEqual(asked[0][asked[0].index('--rpi') + 1], f'{parts.relative_to(ROOT).as_posix()}/{release.RPI_PACKAGE}')
        return out, package, version

    def test_a_release_with_a_pi_has_its_package_as_the_program_carries_it(self):
        out, package, version = self.finished_with_a_pi()
        name = f'HyperRig-{version}-RaspberryPi.tar.gz'
        self.assertIn(name, release.attached(out))
        self.assertEqual((out / name).read_bytes(), package)
        about = json.loads((out / 'provenance.json').read_bytes())
        self.assertEqual(about['artifacts'][name]['sha256'], release.sha(package))
        self.assertIn(f'{release.sha(package)}  {name}\n', (out / 'SHA256SUMS').read_text(encoding='ascii'))
        self.assertIn(f'`{name}` contains the service for Raspberry Pi', (out / 'NOTES.md').read_text(encoding='utf-8'))
        self.assertEqual(release.verify(out.relative_to(ROOT))['result'], 'pass')
        (out / name).unlink()                                # a record that names a package is not whole without it
        with self.assertRaises(ValueError):
            release.verify(out.relative_to(ROOT))

    def test_a_program_that_carries_another_package_is_refused(self):
        with self.assertRaisesRegex(ValueError, 'Raspberry Pi'):
            self.finished_with_a_pi(carried=b'another package')

    def test_the_pis_program_is_built_twice_and_must_be_the_same(self):
        out, made = self.out / 'parts', []
        (out / 'firmware').mkdir(parents=True)
        rel = out.relative_to(ROOT).as_posix()

        def shell(command, outputs=iter((b'program', b'program', b'program', b'other'))):
            folder = out / ('rpi-build-again' if 'rpi-build-again' in command else 'rpi-build')
            (folder / 'hr_service').write_bytes(next(outputs))

        def tool(name, *argv):
            made.append(name)
            if name == 'lift_base_pedal':
                (out / 'rpi-pedal').mkdir()
            if name == 'package_rpi':
                (out / 'rpi').mkdir(exist_ok=True)
                (out / release.RPI_PACKAGE).write_bytes(b'package')

        with mock.patch.object(release, 'tool', side_effect=tool), mock.patch.object(release, 'linux_shell', side_effect=shell), \
                mock.patch('tools.rpi_toolchain.toolchain', return_value='zig cc'):
            about = release.rpi_parts(out, rel)
            self.assertEqual(made, ['lift_base_pedal', 'package_rpi'])
            self.assertEqual(about['rpi']['sha256'], release.sha(b'package'))
            self.assertEqual(about['rpi']['service_sha256'], release.sha(b'program'))
            self.assertFalse(any((out / n).exists() for n in ('rpi-pedal', 'rpi-build', 'rpi-build-again')))     # the translated C is not kept
            with self.assertRaisesRegex(ValueError, 'not the same'):
                release.rpi_parts(out, rel)


if __name__ == '__main__':
    unittest.main()
