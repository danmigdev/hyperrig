"""Build a release of HyperRig for the TANK-MINI from the source of a commit. No device is opened and nothing is published.

Everything that is not in the repository is pinned in release/product.lock.json: JieLi's compiler, the instruction tables and the
assembler of pi32v2-isa, the tools of m-bootloader, the editor's base (sealed, release/mini-v4-inputs.lock.json), the AC79 SDK's
libraries (release/ac79-sdk.lock.json), and Electron in tools/build_desktop_editor.py. The firmware is built twice and must be the
same; without the product option the application must be the MINI v4 area, byte for byte. The tree must be clean and
firmware/ultrarig/mini/product/VERSION must be the version that is asked for.

A lock with "bluetooth" ships two firmwares to choose from in the installer: the product build of tools/build_hyperrig_mini_image.py
(firmware/) and the firmware with Bluetooth audio of tools/build_mini_bt_image.py, which builds the Bluetooth parts from the SDK's
libraries (firmware-bt/); each is built twice. With "one_firmware" in it (since 1.3.0) the firmware with Bluetooth audio is the
release's only firmware (firmware/), built twice, and the product build without the Bluetooth parts is built once and not shipped.
Without "bluetooth" the product build alone. A lock with "firmware" ships a sealed
firmware (release/mini-firmware.lock.json, made and checked by tools/seal_mini_firmware.py), built outside the repository and pinned
by its SHA-256 and by that of each of its files: 1.1.0 was released so, before its Bluetooth parts were in the repository. The
firmware of the commit is then still built twice and compared, but what goes into the program and the archives is the sealed one.

A lock with "rpi" (from 1.5.0) makes HyperRig for a Raspberry Pi of the release's firmware as well: its application translated to C
(tools/lift_base_pedal.py), the Pi's service built with the compiler that tools/rpi_toolchain.py pins, twice and compared, and the
package that tools/package_rpi.py makes of it. The program carries the package and installs it from its box (--rpi of
tools/build_desktop_editor.py), and it is a file of the release of its own. The translated C is the application's code in another
form, and is not kept.

Usage, from the repository root:
    python -B tools/build_product_release.py fetch [--editor-base HyperRig-MINI-v4-inputs-02.zip] [--firmware SEALED.zip]
    python -B tools/build_product_release.py parts --version X.Y.Z --output build/release-parts      (Linux, or Windows with WSL)
    python -B tools/build_product_release.py finish --version X.Y.Z --parts build/release-parts --output build/release-X.Y.Z
        [--tone3000-key FILE]                                                                         (Windows: the program's file)
    python -B tools/build_product_release.py verify --output build/release-X.Y.Z
    python -B tools/build_product_release.py draft --output build/release-X.Y.Z                      (the workflow only: GitHub)
    python -B tools/build_product_release.py android --output build/release-X.Y.Z --apk FILE --check apk-check.json
fetch downloads what is missing and checks it; a part that is there is checked too. The editor's base comes from --editor-base, and a
sealed firmware from --firmware, or with GitHub's gh from the draft release that keeps each; the SDK's libraries from GitHub, at the
commit their lock pins. --no-firmware leaves out what only parts takes (the SDK's libraries, a sealed firmware). finish makes
    HyperRig-X.Y.Z-Windows-x64.zip   the program: editor, installer, firmware and loader in it, with HyperRig's platform on Patchstorage
    HyperRig-X.Y.Z-firmware.zip      the firmware and the loader by themselves, with their records and licences
    HyperRig-X.Y.Z-editor.zip        the editor's checked bundle, the one in the program: what tools/build_android_editor.py takes
    HyperRig-X.Y.Z-guide.zip         the guide (docs/guide), as tools/build_guide_site.py makes its site: read from index.html, offline
    HyperRig-X.Y.Z-RaspberryPi.tar.gz  with "rpi" in the lock: HyperRig for a Raspberry Pi, as the program installs it
    provenance.json, SHA256SUMS, NOTES.md
draft puts them into a draft release of GitHub, which nobody sees until a person publishes it, and runs only in the workflow.
android adds the signed Android app of the same version to a folder of those files (HyperRig-X.Y.Z-Android.apk), after checking
that it was built from that folder's editor archive, and writes the record and the checksums again. The app is signed on the
computer that holds its key, never in the workflow, so this runs there, on the files of the draft.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
LOCK = ROOT / 'release/product.lock.json'
V4_AREA = 'd5d6109bc707a6402cbed7506fd53aced23baeb27f6ac7ca8703e3f11d2376a2'
LICENSES = {'NOTICE.md': 'release/NOTICE.md', 'LICENSE.md': 'third_party/ultrarig/LICENSE.md', 'ac79-sdk-LICENSE.txt': 'third_party/ac79-sdk/LICENSE',
            'btstack-LICENSE.txt': 'third_party/btstack/LICENSE', 'm-bootloader.md': 'firmware/mini_stage/THIRD_PARTY.md'}
FIRMWARE_FILES = ('hyperrig-mini.app-area.bin', 'build-manifest.json', 'app.bin', 'ram-image.bin', 'link/app.elf')
STAMP = (2026, 1, 1, 0, 0, 0)                # one time for every file of an archive, so that it is the same when it is made again
RPI_TOOLS = ROOT / 'build/rpi-toolchain'    # the compiler for a Raspberry Pi and its sound library, as tools/rpi_toolchain.py fetches them
RPI_PACKAGE = 'rpi/hyperrig-rpi.tar.gz'      # in the parts
PATCHSTORAGE = 12712                         # HyperRig's platform on Patchstorage (patchstorage.com/platform/hyperrig/), which is public


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def version_of(text):
    require(re.fullmatch(r'\d+\.\d+\.\d+(?:-(?:dev|beta)\.\d+)?', text), 'a version is X.Y.Z, X.Y.Z-beta.N or X.Y.Z-dev.N')
    return text


def run(*argv, cwd=ROOT):
    done = subprocess.run([str(a) for a in argv], cwd=cwd, capture_output=True, text=True, encoding='utf-8', errors='replace')
    if done.returncode:
        raise SystemExit(f'{" ".join(str(a) for a in argv)}\n{(done.stdout + done.stderr)[-3000:]}')
    return done.stdout.strip()


def git(*argv, cwd=ROOT):
    return run('git', *argv, cwd=cwd)


# ---- what is not in the repository

def download(url, wanted, limit=400_000_000):
    with urlopen(url, timeout=300) as response:
        raw = response.read(limit + 1)
    require(len(raw) <= limit and sha(raw) == wanted, f'{url.rsplit("/", 1)[1]} is not the pinned file')
    return raw


def fetch_toolchain(lock):
    pin, target = lock['toolchain'], ROOT / lock['toolchain']['directory']
    if target.is_dir():
        return 'there'
    archive = target.parent / pin['url'].rsplit('/', 1)[1]
    target.parent.mkdir(parents=True, exist_ok=True)
    raw = archive.read_bytes() if archive.is_file() and sha(archive.read_bytes()) == pin['sha256'] else download(pin['url'], pin['sha256'])
    with tarfile.open(fileobj=io.BytesIO(raw), mode='r:xz') as tar:
        tar.extractall(target.parent, filter='data')
    require(target.is_dir(), 'the toolchain archive has another folder')
    return 'fetched'


def fetch_repository(path, pin):
    target = ROOT / path
    if not target.is_dir():
        target.parent.mkdir(parents=True, exist_ok=True)
        git('clone', '--quiet', '--no-checkout', pin['url'], target)
        git('checkout', '--quiet', '--detach', pin['commit'], cwd=target)
    require(git('rev-parse', 'HEAD', cwd=target) == pin['commit'], f'{path} is not at its pinned commit')
    require(not git('status', '--porcelain', '--untracked-files=no', cwd=target), f'{path} was changed')
    return 'at ' + pin['commit'][:7]


def sealed_files(raw, seal, prefix):
    """{name: bytes} of the archive's files under a prefix: the archive and each file as the seal has them, no path out of the folder."""
    require(sha(raw) == seal['sha256'], 'the archive is not the sealed one')
    out = {}
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        for info in z.infolist():
            name = info.filename
            if not name.startswith(prefix):
                continue
            parts_of = name.split('/')
            require(not info.is_dir() and '\\' not in name and ':' not in name and not any(p in ('', '.', '..') for p in parts_of), f'a strange path: {name}')
            body, pin = z.read(info), seal['files'][name]
            require(len(body) == pin['bytes'] and sha(body) == pin['sha256'], f'{name} is not the sealed one')
            out[name[len(prefix):]] = body
    require(out, 'the archive has none of it')
    return out


def fetch_editor_base(lock, archive):
    pin, target = lock['editor_base'], ROOT / lock['editor_base']['directory']
    seal = json.loads((ROOT / pin['lock']).read_bytes())
    from tools import build_mini_dev_editor as editor
    if not target.is_dir():
        if not archive:                                   # an asset of a draft release: only those who may write to the repository have it
            holder = ROOT / 'build/release-inputs'
            if not (holder / seal['asset']).is_file():
                holder.mkdir(parents=True, exist_ok=True)
                run('gh', 'release', 'download', seal['tag'], '--repo', seal['repository'], '--pattern', seal['asset'], '--dir', holder)
            archive = holder / seal['asset']
        for name, raw in sealed_files(Path(archive).read_bytes(), seal, pin['prefix']).items():
            path = target / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(raw)
    for name, wanted in editor.INPUTS.items():
        require(sha((target / name).read_bytes()) == wanted, f'{name} of the editor base differs')
    return 'as sealed'


def fetch_firmware(lock, archive):
    """The sealed firmware of a release that ships one, unpacked where parts looks for it; every file as its pin has it."""
    pin, target = lock['firmware'], ROOT / lock['firmware']['directory']
    seal = json.loads((ROOT / pin['lock']).read_bytes())
    if not target.is_dir():
        if not archive:                                   # an asset of a draft release, as the editor's base is
            holder = ROOT / 'build/release-inputs'
            if not (holder / seal['asset']).is_file():
                holder.mkdir(parents=True, exist_ok=True)
                run('gh', 'release', 'download', seal['tag'], '--repo', seal['repository'], '--pattern', seal['asset'], '--dir', holder)
            archive = holder / seal['asset']
        for name, raw in sealed_files(Path(archive).read_bytes(), seal, pin['prefix']).items():
            path = target / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(raw)
    for name, wanted in seal['files'].items():
        raw = (target / name[len(pin['prefix']):]).read_bytes()
        require(len(raw) == wanted['bytes'] and sha(raw) == wanted['sha256'], f'{name} of the sealed firmware differs')
    return 'as sealed'


def fetch_electron():
    from tools import build_desktop_editor as desktop
    pin = desktop.ELECTRON['win32-x64']
    path = desktop.CACHE / pin['url'].rsplit('/', 1)[1]
    if not path.is_file():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(download(pin['url'], pin['sha256']))
    require(sha(path.read_bytes()) == pin['sha256'], 'the release of Electron is not the pinned one')
    return desktop.ELECTRON['version']


def fetch(editor_base=None, electron=True, base=True, firmware=None, sealed=True):
    lock = json.loads(LOCK.read_bytes())
    out = {'toolchain': fetch_toolchain(lock)}
    out.update({path: fetch_repository(path, pin) for path, pin in lock['repositories'].items()})
    if base:                                              # the checks of the firmware and the loader do without it
        out['editor_base'] = fetch_editor_base(lock, editor_base)
    if sealed and 'firmware' in lock:                     # only parts needs it: what follows takes the firmware from the parts
        out['firmware'] = fetch_firmware(lock, firmware)
    if sealed and 'bluetooth' in lock:                    # the same: only parts builds the Bluetooth parts
        from tools import mini_bt_sdk
        out['bluetooth_sdk'] = sorted(mini_bt_sdk.fetch())
    if sealed and 'rpi' in lock:                          # only parts builds the Pi's program
        from tools import rpi_toolchain
        out['rpi_toolchain'] = rpi_toolchain.toolchain(RPI_TOOLS)
    if electron:
        out['electron'] = fetch_electron()
    return out


# ---- the build

def source(version):
    """The commit of a clean tree that is the version's."""
    require(not git('status', '--porcelain', '--untracked-files=no'), 'the tree has changes: a release is of a commit')
    here = (ROOT / 'firmware/ultrarig/mini/product/VERSION').read_text(encoding='ascii').strip()
    require(here == version, f'the tree is version {here}')
    return git('rev-parse', 'HEAD')


def fresh(path):
    out = (ROOT / path).resolve()
    require(out.is_relative_to(ROOT / 'build') and not out.exists(), 'use a fresh directory under build/')
    out.mkdir(parents=True)
    return out


def tool(name, *argv):
    return run(sys.executable, '-B', f'tools/{name}.py', *argv)


def linux_shell(command):
    """A command of a shell of Linux: here, or WSL's on Windows."""
    done = subprocess.run(['sh', '-c', command] if os.name != 'nt' else ['wsl', '-e', 'sh', '-c', command], cwd=ROOT)
    require(done.returncode == 0, 'a build for a Raspberry Pi failed')


def rpi_parts(out, rel):
    """HyperRig for a Raspberry Pi of the parts' firmware: translated, its service built twice for the Pi and compared, packaged.
    Returns what the parts record of it."""
    from tools import rpi_toolchain
    words = rpi_toolchain.toolchain(RPI_TOOLS)
    tool('lift_base_pedal', f'{rel}/firmware', f'{rel}/rpi-pedal')
    built = []
    for name in ('rpi-build', 'rpi-build-again'):
        (out / name).mkdir()
        linux_shell(f'export ZIG_GLOBAL_CACHE_DIR=/tmp/hyperrig-zig-{name} ZIG_LOCAL_CACHE_DIR=/tmp/hyperrig-zig-{name}-local && rm -rf "$ZIG_GLOBAL_CACHE_DIR" "$ZIG_LOCAL_CACHE_DIR" && '
                    f'make -s -C {rpi_toolchain.linux(ROOT / "platform/rpi")} OUT={rpi_toolchain.linux(out / name)} PEDAL={rpi_toolchain.linux(out / "rpi-pedal")} '
                    f'ALSA=1 CC="{words}" service')
        built.append((out / name / 'hr_service').read_bytes())
    require(built[0] == built[1], 'the program for a Raspberry Pi is not the same when it is built again')
    tool('package_rpi', '--programs', f'{rel}/rpi-build', '--pedal', f'{rel}/rpi-pedal', '--build', f'{rel}/firmware', '--output', f'{rel}/{RPI_PACKAGE}')
    for name in ('rpi-pedal', 'rpi-build', 'rpi-build-again'):
        shutil.rmtree(out / name)
    return {'rpi': {'file': RPI_PACKAGE, 'sha256': sha((out / RPI_PACKAGE).read_bytes()), 'service_sha256': sha(built[0]), 'compiler': rpi_toolchain.ZIG[0],
                    'built_twice': True}}


def area_of(directory):
    image = (directory / 'hyperrig-mini.app-area.bin').read_bytes()
    record = json.loads((directory / 'build-manifest.json').read_bytes())
    require(sha(image) == record['area_sha256'], 'a firmware differs from its record')
    return image, record


def take_sealed(pin, version, target):
    """The sealed firmware, as fetch left it, put where the firmware of the parts is: each file as its pin has it, and the whole
    as tools/seal_mini_firmware.py checks it. Returns what the parts record of it."""
    from tools import seal_mini_firmware as seals
    held, seal = ROOT / pin['directory'], json.loads((ROOT / pin['lock']).read_bytes())
    require(held.is_dir(), 'the sealed firmware is not here: fetch gets it')
    files = seals.read(held)
    require({pin['prefix'] + name for name in files} == set(seal['files']), 'the sealed firmware has other files than its lock')
    for name, raw in files.items():
        wanted = seal['files'][pin['prefix'] + name]
        require(len(raw) == wanted['bytes'] and sha(raw) == wanted['sha256'], f'{name} of the sealed firmware differs')
    found = seals.check(files, version)
    require(found['product'] == seal['product'] and found['area_sha256'] == seal['area_sha256'], 'the sealed firmware is not the one of its lock')
    for name, raw in files.items():
        path = target / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
    return {'asset': seal['asset'], 'tag': seal['tag'], 'sha256': seal['sha256'], 'files_of_the_build': found['files_of_the_build'],
            'files_sha256': found['files_sha256']}


def parts(version, output):
    commit, out = source(version), fresh(output)
    rel = out.relative_to(ROOT).as_posix()
    lock = json.loads(LOCK.read_bytes())
    sealed = lock.get('firmware')
    bluetooth = 'bluetooth' in lock and not sealed
    one = bluetooth and lock['bluetooth'].get('one_firmware') is True   # the firmware with Bluetooth audio is the release's only firmware
    built = 'firmware-of-the-commit' if sealed else 'firmware'          # with a sealed firmware the commit's own is built and compared, not shipped
    if one:
        for name in (built, built + '-again'):
            tool('build_mini_bt_image', '--output', f'{rel}/{name}')
        # The tree's product build without the Bluetooth parts is not shipped any more; it is built once, so that it stays buildable.
        tool('build_hyperrig_mini_image', '--output', f'{rel}/firmware-without-bluetooth', '--product')
    else:
        for name in (built, built + '-again'):
            tool('build_hyperrig_mini_image', '--output', f'{rel}/{name}', '--product')
    if bluetooth and not one:
        for name in ('firmware-bt', 'firmware-bt-again'):
            tool('build_mini_bt_image', '--output', f'{rel}/{name}')
    tool('build_hyperrig_mini_image', '--output', f'{rel}/v4', '--expect', V4_AREA)
    (image, record), (again, _) = area_of(out / built), area_of(out / (built + '-again'))
    require(image == again, 'the firmware is not the same when it is built again')
    require(record['product']['version'] == version, 'the firmware is another version')
    more_bt = {}
    if one:
        require(record.get('bluetooth_audio') is True, 'the firmware is not the one with Bluetooth audio')
        plain = area_of(out / 'firmware-without-bluetooth')[1]
        more_bt = {'one_firmware': True, 'firmware_without_bluetooth_of_the_commit': {'area_sha256': plain['area_sha256'],
                                                                                  'build_id': plain['product']['build_id'], 'shipped': False}}
        shutil.rmtree(out / 'firmware-without-bluetooth')
        for path in sorted((out / built).rglob('*'), reverse=True):      # what the checks, the editor and the archives take; the build's work goes
            name = path.relative_to(out / built).as_posix()
            if path.is_file() and name not in FIRMWARE_FILES:
                path.unlink()
            elif path.is_dir() and not any(path.iterdir()):
                path.rmdir()
        require(all((out / built / name).is_file() for name in FIRMWARE_FILES), 'the firmware build left out a file')
    if bluetooth and not one:
        (bt_image, bt_record), (bt_again, _) = area_of(out / 'firmware-bt'), area_of(out / 'firmware-bt-again')
        require(bt_image == bt_again, 'the firmware with Bluetooth audio is not the same when it is built again')
        require(bt_record['product']['version'] == version and bt_record.get('bluetooth_audio') is True, 'the firmware with Bluetooth audio is another one')
        keep = FIRMWARE_FILES                             # what the checks, the editor and the archives take; the build's work goes
        for path in sorted((out / 'firmware-bt').rglob('*'), reverse=True):
            name = path.relative_to(out / 'firmware-bt').as_posix()
            if path.is_file() and name not in keep:
                path.unlink()
            elif path.is_dir() and not any(path.iterdir()):
                path.rmdir()
        require(all((out / 'firmware-bt' / name).is_file() for name in keep), 'the firmware build left out a file')
        more_bt = {'firmware_bt': bt_record['product'], 'area_bt_sha256': bt_record['area_sha256']}
    more = {}
    if sealed:
        more = {'firmware_sealed': take_sealed(sealed, version, out / 'firmware'),
                'firmware_of_the_commit': {'area_sha256': record['area_sha256'], 'build_id': record['product']['build_id'], 'shipped': False}}
        image, record = area_of(out / 'firmware')
    tool('build_mini_stage', '--output', f'{rel}/loader')
    tool('build_mini_stage', '--output', f'{rel}/loader-again')
    loader = json.loads((out / 'loader/report.json').read_bytes())
    require(loader['package_sha256'] == json.loads((out / 'loader-again/report.json').read_bytes())['package_sha256'], 'the loader is not the same when it is built again')
    tool('build_mini_dev_editor', '--output', f'{rel}/editor', '--area', f'{rel}/firmware', *(['--also', f'{rel}/firmware-bt'] if bluetooth and not one else []))
    more_rpi = rpi_parts(out, rel) if 'rpi' in lock else {}
    for name in (built + '-again', 'loader-again', 'v4', *([built] if sealed else []), *(['firmware-bt-again'] if bluetooth and not one else [])):
        shutil.rmtree(out / name)
    about = {'schema': 1, 'kind': 'hyperrig-release-parts', 'version': version, 'commit': commit, 'firmware': record['product'], 'area_sha256': record['area_sha256'],
             'loader': loader['build'], 'loader_package_sha256': loader['package_sha256'],
             'built_twice': ['firmware of the commit' if sealed else 'firmware', *(['firmware with Bluetooth audio'] if bluetooth and not one else []), 'loader'],
             'v4_area_without_the_option': V4_AREA,
             'inputs': lock, 'device_io': False, **more, **more_bt, **more_rpi}
    (out / 'parts.json').write_bytes(json.dumps(about, indent=1, sort_keys=True).encode() + b'\n')
    return about


def archive(path, files):
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for name in sorted(files):
            info = zipfile.ZipInfo(name, STAMP)
            info.compress_type, info.external_attr = zipfile.ZIP_DEFLATED, 0o644 << 16
            z.writestr(info, files[name])


FIRMWARE_README = '''HyperRig {version}: the firmware and the loader of the M-VAVE TANK-MINI, by themselves.

Most people want the program instead, HyperRig-{version}-Windows-x64.zip: it puts this firmware on the
pedal, saves what is on it first, and brings the original back.

firmware/hyperrig-mini.app-area.bin   the application area, 0x4000 to 0x{end:x} of the flash
firmware/build-manifest.json          {record}
{bluetooth}loader/stage-package.bin              the loader as the original firmware takes it
loader/report.json                    how it was built
licenses/                             the notices and licences; noncommercial use only

Build {build}, commit {commit}.
'''


EDITOR_README = '''HyperRig {version}: the editor's files, as checked for this release.

They are the editor inside HyperRig-{version}-Windows-x64.zip, byte for byte, with the record of the bundle
(editor/bundle.json: every file and its SHA-256). Most people want the program instead.

To build the Android editor from them, from a clone of the repository at v{version}:
    python tools/build_android_editor.py --bundle PATH/editor --output build/android-editor

editor/editor/NOTICE.md, LICENSE.md, THIRD_PARTY_LICENSES.md   the notices and licences; noncommercial use only

Firmware build {build}, commit {commit}.
'''


GUIDE_README = '''HyperRig {version}: the guide, to read without a network.

Extract the whole archive and open index.html in a browser. The pages are plain files: they load nothing
from elsewhere. Their pictures show the program with a simulated pedal.

index.html, the other pages, assets/, images/   the guide
guide-site.json                                 its files and their SHA-256
licenses/                                       the notice and the licence; noncommercial use only

Commit {commit}.
'''
GUIDE_PAGES = 'https://danmigdev.github.io/hyperrig/'          # where the guide of the newest release is read on the web
GUIDE_OWN = ('.html', '.css', '.js', '.png', '.gif')            # what a file of the guide's site is


def guide_edition(edition, version):
    """Whether the guide's first line (docs/guide/nav.json, "edition") is this version's: it names 1.3.0 for 1.3.0 and for
    1.3.0-dev.6, and says that it is in development only of a version that is not a release yet."""
    return f"HyperRig {version.split('-')[0]}" in edition and ('in development' in edition) == ('-' in version)


def guide_files(version, commit):
    """The guide as the files of its archive, and what the record says of it: the site that tools/build_guide_site.py makes of
    docs/guide, every link of it looked up, with the list of its files as a written site has it, a word on how to open it, and
    the notice. Nothing of the firmware, the program or the editor is read for it."""
    from tools import build_guide_site as site
    files, made = site.render()
    problems = site.check(files)
    require(not problems, 'the guide has links that do not hold: ' + '; '.join(problems[:5]))
    edition = json.loads((site.SOURCE / 'nav.json').read_bytes()).get('edition', '')
    require(guide_edition(edition, version), f'the guide is not for {version}: docs/guide/nav.json says {edition!r}')
    listed = site.manifest(files)
    record = {'file': f'HyperRig-{version}-guide.zip', 'edition': edition, 'pages': made['pages'], 'files': len(files), 'site_sha256': sha(listed)}
    return {**files, site.MARKER: listed, 'README.txt': GUIDE_README.format(version=version, commit=commit).replace('\n', '\r\n').encode(),
            **{f'licenses/{n}': (ROOT / LICENSES[n]).read_bytes() for n in ('NOTICE.md', 'LICENSE.md')}}, record


def guide_archive(g, about):
    """The guide's archive: its site whole (every file of its list, and only those, with their SHA-256), the one the record
    names, every link of it looked up again, for this version, with the notice beside it."""
    from tools import build_guide_site as site
    record, names = about['guide'], g.namelist()
    files = {n: g.read(n) for n in names if n not in (site.MARKER, 'README.txt') and not n.startswith('licenses/')}
    require(all(n.endswith(GUIDE_OWN) and '..' not in n for n in files), "a file that is not the guide's")
    listed = g.read(site.MARKER)
    require(sha(listed) == record['site_sha256'] and json.loads(listed)['files'] == {n: sha(d) for n, d in files.items()}, 'the guide archive is not its site')
    require('index.html' in files and not site.check(files), 'the guide has links that do not hold')
    require(guide_edition(record['edition'], about['version']) and site.escape(record['edition']) in files['index.html'].decode(), 'the guide is of another version')
    require({'licenses/NOTICE.md', 'licenses/LICENSE.md', 'README.txt'} <= set(names), "the guide's notice is missing")


def changes(version, text=None):
    """What is new in a version: its section of docs/CHANGES.md, which a release must have."""
    text = (ROOT / 'docs/CHANGES.md').read_text(encoding='utf-8') if text is None else text
    found = re.search(rf'^## {re.escape(version)}\n(.*?)(?=^## |\Z)', text, re.M | re.S)
    require(found and found.group(1).strip(), f'docs/CHANGES.md has nothing for {version}')
    return found.group(1).strip()


def linked(text, docs):
    """The links of a section of docs/CHANGES.md, which are relative to docs/, made whole for the release's page, where a relative
    link would lead nowhere: into the tree of the release's tag."""
    text = re.sub(r'\]\(\.\./([^)\s]+)\)', lambda m: f']({docs}/{m.group(1)})', text)
    return re.sub(r'\]\((?![a-z][a-z0-9+.-]*:|#|/|\.\./)([^)\s]+)\)', lambda m: f']({docs}/docs/{m.group(1)})', text)


def android_release(version):
    """The Android app's release when it is this version's: one release then has the program and the app together."""
    info = json.loads((ROOT / 'app/android/release.json').read_bytes())
    return info if info['version'] == version else None


def notes(about):
    version, docs = about['version'], f"https://github.com/danmigdev/hyperrig/blob/v{about['version']}"
    app = android_release(version)
    pi = about.get('rpi')
    devices = 'the **M-VAVE TANK-MINI**' + (' or a **Raspberry Pi 4 with Pisound**' if pi else '')
    android = ''
    if app:
        connection = 'over Bluetooth for a TANK-MINI' + (' or over the local network for a Raspberry Pi' if pi else '')
        android = (f'**On Android,** `HyperRig-{version}-Android.apk` is the editor {connection}. '
                   f'Install HyperRig {version} on your device with the Windows program first. '
                   f'The app cannot install firmware or play music. [Android guide]({docs}/app/android/README.md)\n\n')
    return (f"Use HyperRig on {devices}. This release includes the Windows editor and installer{' and the editor for Android' if app else ''}.\n\n"
            f'**New in {version}**\n\n{linked(changes(version), docs)}\n\n'
            + (f'**On a Raspberry Pi**, save live edits first. Use the [Pi installation guide]({GUIDE_PAGES}raspberry-pi.html) and the installer in `HyperRig-{version}-Windows-x64.zip`. '
               'The editor connects over your local network. Use the editor and service from the same release. '
               'We tested the two-instrument routing and links in simulation. Live two-input audio remains unverified.\n\n' if pi else '')
            + f'**To install on a pedal** you need a TANK-MINI with the original firmware **011** and a Windows PC. Download `HyperRig-{version}-Windows-x64.zip`, extract the whole of it, '
            f'start `HyperRig.exe` and follow the [first run instructions]({GUIDE_PAGES}first-run.html). '
            f'The [guide]({GUIDE_PAGES}) includes screenshots and [details of hardware testing]({GUIDE_PAGES}platforms.html).\n\n'
            f'**To update** a pedal running HyperRig, connect it to the new Windows program over USB and choose **Update now**. '
            f'The [update]({GUIDE_PAGES}updating.html) keeps your presets.\n\n'
            + android
            + 'Installing HyperRig replaces the TANK-MINI firmware at your own risk and without warranty. '
            'Keep the backup that the installer saves on your computer so you can restore the original firmware. '
            'The Windows program is unsigned. Windows may ask for confirmation before it starts.\n\n'
            + '**Downloads**\n\n'
            + f'- `HyperRig-{version}-Windows-x64.zip` includes the editor, installer and firmware.\n'
            + (f'- `HyperRig-{version}-Android.apk` is the signed Android editor.\n' if app else '')
            + f'- `HyperRig-{version}-guide.zip` contains the offline guide. Extract it and open `index.html`.\n'
            + (f'- `HyperRig-{version}-RaspberryPi.tar.gz` contains the service for Raspberry Pi 4 with Pisound. The Windows installer includes it.\n' if pi else '')
            + f'- `HyperRig-{version}-firmware.zip` contains the pedal firmware and loader for developers.\n'
            f'- `HyperRig-{version}-editor.zip` contains the editor files used to build the Android app.\n'
            '- `SHA256SUMS` and `provenance.json` list checksums and build details.\n\n'
            f"Noncommercial use only. See the [licence]({docs}/LICENSE.md) and [notice]({docs}/release/NOTICE.md). "
            f"Firmware build `{about['firmware']['build_id']}`, commit `{about['commit']}`.\n")


def finish(version, parts_dir, output, key=None):
    commit = source(version)
    made = (ROOT / parts_dir).resolve()
    about = json.loads((made / 'parts.json').read_bytes())
    require(about['version'] == version and about['commit'] == commit, 'the parts are of another commit')
    image, record = area_of(made / 'firmware')
    require(record['area_sha256'] == about['area_sha256'], 'the firmware is not the one of the parts')
    out = fresh(output)
    rel, parts_rel = out.relative_to(ROOT).as_posix(), made.relative_to(ROOT).as_posix()
    with_bt = (made / 'firmware-bt').is_dir()
    if with_bt:
        bt_image, bt_record = area_of(made / 'firmware-bt')
        require(bt_record['area_sha256'] == about['area_bt_sha256'], 'the firmware with Bluetooth audio is not the one of the parts')
    pi = about.get('rpi')
    require(bool(pi) == (made / RPI_PACKAGE).is_file(), 'the parts and their record differ about the Raspberry Pi')
    if pi:
        require(sha((made / RPI_PACKAGE).read_bytes()) == pi['sha256'], 'the package for a Raspberry Pi is not the one of the parts')
    tool('build_desktop_editor', '--bundle', f'{parts_rel}/editor', '--output', f'{rel}/program', '--firmware', f'{parts_rel}/firmware', '--loader', f'{parts_rel}/loader',
         *(['--firmware-bt', f'{parts_rel}/firmware-bt'] if with_bt else []), *(['--rpi', f'{parts_rel}/{RPI_PACKAGE}'] if pi else []),
         '--patchstorage-platform', str(PATCHSTORAGE), *(['--tone3000-key', Path(key).resolve()] if key else []))
    folder = out / 'program/HyperRig'
    program = {f'HyperRig/{p.relative_to(folder).as_posix()}': p.read_bytes() for p in folder.rglob('*') if p.is_file()}
    archive(out / f'HyperRig-{version}-Windows-x64.zip', program)
    inner = made / 'editor/editor'
    how = ('its record: checksums and addresses (built outside the repository, sealed)' if about.get('firmware_sealed')
           else "how it was built: sources, the SDK's libraries, tools, addresses" if about.get('one_firmware')
           else 'how it was built: sources, tools, addresses')
    bt_lines = (f'firmware-bt/hyperrig-mini.app-area.bin  the same with Bluetooth audio, 0x4000 to 0x{0x4000 + len(bt_image):x}: less memory for effects\n'
                'firmware-bt/build-manifest.json       how it was built: sources, the SDK\'s libraries, tools, addresses\n') if with_bt else ''
    files = {'README.txt': FIRMWARE_README.format(version=version, build=record['product']['build_id'], commit=commit, end=0x4000 + len(image),
                                                  record=how, bluetooth=bt_lines).replace('\n', '\r\n').encode(),
             'firmware/hyperrig-mini.app-area.bin': image, 'firmware/build-manifest.json': (made / 'firmware/build-manifest.json').read_bytes(),
             **({'firmware-bt/hyperrig-mini.app-area.bin': bt_image, 'firmware-bt/build-manifest.json': (made / 'firmware-bt/build-manifest.json').read_bytes()}
                if with_bt else {}),
             **{f'loader/{n}': (made / 'loader' / n).read_bytes() for n in ('stage-package.bin', 'report.json')},
             **{f'licenses/{n}': (ROOT / p).read_bytes() for n, p in LICENSES.items()},
             **{f'licenses/ultrarig/{n}': (inner / n).read_bytes() for n in ('NOTICE.md', 'THIRD_PARTY_LICENSES.md')}}
    archive(out / f'HyperRig-{version}-firmware.zip', files)
    bundle = made / 'editor'
    archive(out / f'HyperRig-{version}-editor.zip',
            {'README.txt': EDITOR_README.format(version=version, build=record['product']['build_id'], commit=commit).replace('\n', '\r\n').encode(),
             **{f'editor/{p.relative_to(bundle).as_posix()}': p.read_bytes() for p in bundle.rglob('*') if p.is_file()}})
    shutil.rmtree(out / 'program')
    if pi:
        (out / f'HyperRig-{version}-RaspberryPi.tar.gz').write_bytes((made / RPI_PACKAGE).read_bytes())
    guide, guide_record = guide_files(version, commit)
    archive(out / guide_record['file'], guide)
    (out / 'NOTES.md').write_bytes(notes(about).encode())
    about = {**about, 'kind': 'hyperrig-release', 'tone3000': bool(key), 'patchstorage': PATCHSTORAGE, 'signed': False, 'guide': guide_record,
             'artifacts': {p.name: {'sha256': sha(p.read_bytes()), 'bytes': p.stat().st_size} for p in sorted([*out.glob('*.zip'), *out.glob('*.tar.gz')])}}
    (out / 'provenance.json').write_bytes(json.dumps(about, indent=1, sort_keys=True).encode() + b'\n')
    (out / 'SHA256SUMS').write_bytes(''.join(f'{sha((out / n).read_bytes())}  {n}\n' for n in attached(out)).encode())
    return verify(output)


def attached(out):
    """The files of a release that are attached to it, the checksums themselves left out. NOTES.md is the text of its page."""
    return sorted(p.name for p in out.iterdir() if p.is_file() and p.name not in ('NOTES.md', 'SHA256SUMS'))


def shippable(name):
    """Not a key, a log, a backup of a pedal or a path that climbs out. The editor's code for backups is code, not a backup."""
    low = name.lower()
    return not (low.endswith(('.pem', '.key', '.pfx', '.jsonl', '.log')) or '..' in name or 'backup' in low and not low.endswith(('.js', '.css')))


def verify(output):
    out = (ROOT / output).resolve()
    sums = dict(reversed(line.split('  ', 1)) for line in (out / 'SHA256SUMS').read_text(encoding='ascii').splitlines())
    require(set(attached(out)) == set(sums) and all(sha((out / n).read_bytes()) == v for n, v in sums.items()), 'a file differs from the checksums')
    about = json.loads((out / 'provenance.json').read_bytes())
    for name, pin in about['artifacts'].items():
        require(sums[name] == pin['sha256'], 'the record and the checksums differ')
    with zipfile.ZipFile(out / f"HyperRig-{about['version']}-Windows-x64.zip") as z, zipfile.ZipFile(out / f"HyperRig-{about['version']}-firmware.zip") as f:
        names = z.namelist()
        inside = 'HyperRig/resources/app/installer/firmware/'
        require(sha(z.read(inside + 'image.bin')) == about['area_sha256'] == sha(f.read('firmware/hyperrig-mini.app-area.bin')), 'the firmware in the archives is another one')
        require(sha(z.read(inside + 'stage-package.bin')) == about['loader_package_sha256'] == sha(f.read('loader/stage-package.bin')), 'the loader in the archives is another one')
        if about.get('area_bt_sha256'):
            require(sha(z.read(inside + 'image-bt.bin')) == about['area_bt_sha256'] == sha(f.read('firmware-bt/hyperrig-mini.app-area.bin')),
                    'the firmware with Bluetooth audio in the archives is another one')
            carried = json.loads(z.read(inside + 'firmware.json'))
            require([v['area_sha256'] for v in carried.get('variants', [])] == [about['area_sha256'], about['area_bt_sha256']],
                    'the program does not offer both firmwares')
        for archive_names in (names, f.namelist()):
            require(all(shippable(n) for n in archive_names), 'a file that must not be shipped')
        require('HyperRig/licenses/NOTICE.md' in names and 'licenses/NOTICE.md' in f.namelist(), 'the notice is missing')
        with zipfile.ZipFile(out / f"HyperRig-{about['version']}-editor.zip") as e:
            editor_bundle(e, about, z)
    guides, guide = [n for n in attached(out) if n.endswith('-guide.zip')], about.get('guide')      # a release from 1.3.0 on has its guide
    require(guides == ([guide['file']] if guide else []), 'a guide that the record does not have')
    if guide:
        require(guide['file'] == f"HyperRig-{about['version']}-guide.zip", 'the guide is not the one of the record')
        with zipfile.ZipFile(out / guide['file']) as g:
            guide_archive(g, about)
    pis, pi = [n for n in attached(out) if n.endswith('.tar.gz')], about.get('rpi')
    require(pis == ([f"HyperRig-{about['version']}-RaspberryPi.tar.gz"] if pi else []), 'a package for a Raspberry Pi that the record does not have')
    if pi:
        with zipfile.ZipFile(out / f"HyperRig-{about['version']}-Windows-x64.zip") as z:
            carried = z.read('HyperRig/resources/app/rpi/hyperrig-rpi.tar.gz') if 'HyperRig/resources/app/rpi/hyperrig-rpi.tar.gz' in z.namelist() else b''
        require(sums[pis[0]] == pi['sha256'] == sha(carried), 'the package for a Raspberry Pi is not the one of the record, or not the one the program carries')
    apps = [n for n in attached(out) if n.lower().endswith('.apk')]
    app = about.get('android')
    require(apps == ([app['file']] if app else []), 'an Android app that the record does not have')
    if app:
        require(app['file'] == f"HyperRig-{about['version']}-Android.apk" and sums[app['file']] == app['apk_sha256'] == about['artifacts'][app['file']]['sha256'],
                'the Android app is not the one of the record')
    return {'result': 'pass', 'version': about['version'], 'commit': about['commit'], 'firmware': about['firmware'], 'artifacts': about['artifacts'], 'device_io': False}


def editor_bundle(e, about, program):
    """The editor's archive: its bundle whole (every file of its record, and only those, with their SHA-256), of this release's
    firmware, with its notices, and its pages those of the program, byte for byte."""
    require(all(shippable(n) for n in e.namelist()), 'a file that must not be shipped')
    meta = json.loads(e.read('editor/bundle.json'))
    held = {n[len('editor/'):] for n in e.namelist() if n.startswith('editor/')} - {'bundle.json'}
    require(held == set(meta['files']) and all(sha(e.read('editor/' + n)) == d for n, d in meta['files'].items()), 'the editor archive is not its bundle')
    require(meta['area']['area_sha256'] == about['area_sha256'] and (meta['area'].get('product') or {}).get('version') == about['version'],
            'the editor is of another firmware')
    require({'editor/editor/NOTICE.md', 'editor/editor/LICENSE.md', 'editor/editor/THIRD_PARTY_LICENSES.md'} <= set(e.namelist()),
            "the editor's notices are missing")
    web, inside = 'editor/web/', 'HyperRig/resources/app/editor/web/'
    pages = {n[len(web):]: d for n, d in meta['files'].items() if n.startswith(web)}
    shipped = {n[len(inside):]: sha(program.read(n)) for n in program.namelist() if n.startswith(inside) and not n.endswith('/')}
    require(pages and pages == shipped, 'the editor archive is not the editor of the program')


def android(output, apk, check):
    """Add the signed Android app of this version to a folder of a release's files: the app tools/build_android_editor.py built
    and checked (its apk-check.json) from this folder's editor archive, signed with the certificate the lock names. The record
    and the checksums are written again, and the folder verified as before."""
    out = (ROOT / output).resolve()
    verify(output)
    about = json.loads((out / 'provenance.json').read_bytes())
    require('android' not in about, 'this folder has its Android app already')
    version, pin = about['version'], json.loads(LOCK.read_bytes()).get('android') or {}
    release, info, raw = android_release(version), json.loads(Path(check).read_bytes()), Path(apk).read_bytes()
    require(release and release['editor_version'] == version, "app/android/release.json is not this version's")
    require(info.get('result') == 'pass' and info.get('build_type') == 'release' and info.get('apk_sha256') == sha(raw), 'the app is not the one of its check')
    require(info.get('app_version') == version and info.get('version_code') == release['version_code'], 'the app is another version')
    require(pin.get('certificate_sha256') and info.get('release_signer_sha256') == pin['certificate_sha256'], 'the app is not signed with the certificate of the lock')
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        embedded = z.read('assets/public/android-build.json')
    built = json.loads(embedded)
    with zipfile.ZipFile(out / f'HyperRig-{version}-editor.zip') as e:
        bundle = e.read('editor/bundle.json')
    require(sha(embedded) == info.get('provenance_sha256') and built.get('source_bundle_sha256') == sha(bundle) and built.get('area_sha256') == about['area_sha256']
            and built.get('firmware') == about['firmware'], "the app was not built from this release's editor archive")
    name = f'HyperRig-{version}-Android.apk'
    (out / name).write_bytes(raw)
    about['android'] = {'file': name, 'apk_sha256': sha(raw), 'bytes': len(raw), 'application_id': built.get('application_id'), 'version_code': info['version_code'],
                        'certificate_sha256': info['release_signer_sha256'], 'embedded_record_sha256': info['provenance_sha256'], 'editor_bundle_sha256': sha(bundle),
                        'tone3000': bool(info.get('tone3000_enabled')), 'patchstorage': bool(info.get('patchstorage_enabled')), 'signed_in_the_workflow': False,
                        'device_tested': False}
    about['artifacts'][name] = {'sha256': sha(raw), 'bytes': len(raw)}
    (out / 'provenance.json').write_bytes(json.dumps(about, indent=1, sort_keys=True).encode() + b'\n')
    (out / 'SHA256SUMS').write_bytes(''.join(f'{sha((out / n).read_bytes())}  {n}\n' for n in attached(out)).encode())
    return {**verify(output), 'android': about['android']}


def draft(output):
    """A draft release of these files on GitHub. A release that was published is never touched."""
    require(os.environ.get('GITHUB_ACTIONS') == 'true', 'the draft is made by the workflow')
    about = verify(output)
    out, tag = (ROOT / output).resolve(), 'v' + about['version']
    require(git('rev-parse', 'HEAD') == about['commit'], 'the files are of another commit')
    found = subprocess.run(['gh', 'release', 'view', tag, '--json', 'isDraft'], cwd=ROOT, capture_output=True, text=True)
    require(found.returncode != 0, f'{tag} is there already: a release is not changed, and a draft is deleted by a person first')
    files = [str(out / n) for n in sorted([*attached(out), 'SHA256SUMS'])]
    run('gh', 'release', 'create', tag, '--draft', *(['--prerelease'] if '-' in about['version'] else []), '--target', about['commit'], '--title', f"HyperRig {about['version']}",
        '--notes-file', out / 'NOTES.md', *files)
    return {'draft': tag, 'files': len(files)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest='command', required=True)
    one = commands.add_parser('fetch')
    one.add_argument('--editor-base', type=Path)
    one.add_argument('--firmware', type=Path, help='the archive of the sealed firmware, when the release ships one')
    one.add_argument('--no-electron', action='store_true')
    one.add_argument('--no-editor-base', action='store_true', help="without the editor's sealed base: enough for the checks of the firmware")
    one.add_argument('--no-firmware', action='store_true',
                     help="without what only parts takes (the SDK's libraries, a sealed firmware): what follows parts takes its firmware")
    for name in ('parts', 'finish', 'verify', 'draft', 'android'):
        one = commands.add_parser(name)
        one.add_argument('--output', type=Path, required=True)
        if name in ('parts', 'finish'):
            one.add_argument('--version', type=version_of, required=True)
        if name == 'finish':
            one.add_argument('--parts', type=Path, required=True)
            one.add_argument('--tone3000-key', type=Path)
        if name == 'android':
            one.add_argument('--apk', type=Path, required=True)
            one.add_argument('--check', type=Path, required=True, help="the apk-check.json of tools/build_android_editor.py's release build")
    args = parser.parse_args(argv)
    try:
        if args.command == 'fetch':
            result = fetch(args.editor_base, not args.no_electron, not args.no_editor_base, args.firmware, not args.no_firmware)
        elif args.command == 'android':
            result = android(args.output, args.apk, args.check)
        elif args.command == 'parts':
            result = parts(args.version, args.output)
        elif args.command == 'finish':
            require(os.name == 'nt', 'the program is finished on Windows')
            result = finish(args.version, args.parts, args.output, args.tone3000_key)
        elif args.command == 'verify':
            result = verify(args.output)
        else:
            result = draft(args.output)
    except ValueError as e:
        raise SystemExit(str(e))
    print(json.dumps(result, indent=1))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
