"""The desktop editor's rules, builder and program settings, offline. The program itself: tools/check_desktop_editor.py."""
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
from pathlib import Path

import pytest

from tools import build_desktop_editor as desktop

ROOT = Path(__file__).resolve().parents[1]
MAIN = (ROOT / 'app/desktop/main.js').read_text(encoding='utf-8')


@pytest.mark.skipif(not shutil.which('node'), reason='no node')
def test_rules():
    done = subprocess.run(['node', 'app/desktop/test_rules.js'], cwd=ROOT, capture_output=True, text=True)
    assert done.returncode == 0 and 'all tests passed' in done.stdout, done.stderr


@pytest.mark.skipif(not shutil.which('node'), reason='no node')
def test_tone3000():
    done = subprocess.run(['node', 'app/desktop/test_tone3000.js'], cwd=ROOT, capture_output=True, text=True)
    assert done.returncode == 0 and 'all tests passed' in done.stdout, done.stderr


@pytest.mark.skipif(not shutil.which('node'), reason='no node')
def test_patchstorage():
    done = subprocess.run(['node', 'app/desktop/test_patchstorage.js'], cwd=ROOT, capture_output=True, text=True, encoding='utf-8')
    assert done.returncode == 0 and 'all tests passed' in done.stdout, done.stderr


def test_patchstorage_is_only_read():
    """No account, no password, nothing but GET; without a platform of the builder it is not there."""
    source = (ROOT / 'app/desktop/patchstorage.js').read_text(encoding='utf-8')
    code = re.sub(r'/\*.*?\*/|//[^\n]*', ' ', source, flags=re.S)
    assert re.findall(r'method: "(\w+)"', code) == ['GET'] and 'body:' not in code
    for word in ('token', 'authorization', 'bearer', 'cookie', 'require('):
        assert word not in code.lower(), word
    assert 'if (!share.isPlatform(platform)) return;' in MAIN
    page = (ROOT / 'app/mini/product-share.js').read_text(encoding='utf-8')
    assert 'password' not in page.lower() and 'innerHTML' not in page


@pytest.mark.skipif(not shutil.which('node'), reason='no node')
def test_pi():
    # the link to a HyperRig on a Raspberry Pi, against a service of the test's own on this computer
    done = subprocess.run(['node', 'app/desktop/test_pi.js'], cwd=ROOT, capture_output=True, text=True, timeout=120)
    assert done.returncode == 0 and 'pi.js: ok' in done.stdout, done.stderr


@pytest.mark.skipif(not shutil.which('node'), reason='no node')
def test_pi_install():
    # HyperRig put on a Raspberry Pi: with an scp and an ssh of the test's own, and the password's helper run for real
    done = subprocess.run(['node', 'app/desktop/test_pi_install.js'], cwd=ROOT, capture_output=True, text=True, timeout=120)
    assert done.returncode == 0 and 'pi-install.js: ok' in done.stdout, done.stderr


def test_the_install_is_of_the_package_the_program_carries_and_keeps_no_password():
    install = MAIN[MAIN.index('if (what === "install" && !piFixed)'):MAIN.index('if (!chosen) return new Response')]
    # the package by its sum, the password handed on and nowhere else, the Pi chosen only after it answered with its key
    assert 'crypto.createHash("sha256").update(fs.readFileSync(pack)).digest("hex") !== carried.sha256' in install
    assert install.count('said.password') == 1 and 'note(' in install and 'password' not in ''.join(x for x in install.splitlines() if 'note(' in x)
    assert install.index('await piLink.open(place, key)') < install.index('piKeep({ place, key })')
    page = (ROOT / 'app/mini/product-pi.js').read_text(encoding='utf-8')
    assert page.count('word.value = ""') >= 2                          # the field is emptied whatever came of it


def test_the_pi_is_reached_only_when_it_was_named_and_only_by_this_process():
    # the page has no network: it asks this process, which answers only when a switch named a Pi
    assert 'const piFixed = pi.placeOf(app.commandLine.getSwitchValue("pi"))' in MAIN
    assert 'if (!chosen) return new Response("", { status: 404 });' in MAIN
    # a choice is taken only when HyperRig answers there and takes the key, and its key is kept only with the system's protection
    choose = MAIN[MAIN.index('if (what === "choose" && !piFixed)'):MAIN.index('if (what === "forget" && !piFixed)')]
    assert choose.index('await piLink.open(place, key);') < choose.index('piKeep({ place, key });')
    keep = MAIN[MAIN.index('function piKeep(choice)'):MAIN.index('async function piAnswer')]
    assert 'safeStorage.encryptString(choice.key.toString("hex"))' in keep and 'key: choice.key' not in keep
    page = (ROOT / 'app/mini/product-pi.js').read_text(encoding='utf-8')
    # in the desktop program the page asks its own origin; a network of its own it has only on the web side (the Android app),
    # which the desktop program's page never takes: its origin is hyperrig://editor, and its web view is not the app's
    body = page[page.index('(() => {'):]
    desktop = body.replace(body[body.index('/* The requests that the desktop program answers'):body.index('const SERIAL_OF_OWN')], '')
    assert 'fetch("pi/" + what' in desktop and 'WebSocket' not in desktop and 'http' not in desktop.replace('/^http:\\/\\/(?:localhost|127\\.0\\.0\\.1)', '')
    assert 'const post = (what, body) => (web ? web.answer(what, body) : fetch("pi/" + what' in desktop
    assert "connect-src 'self'" in (ROOT / 'app/desktop/rules.js').read_text(encoding='utf-8')
    # the search of the network says one word and chooses nothing by itself; the page asks for it as a cable would decide: only when
    # no pedal is on USB and no Pi is the port, at most once in four seconds, or from the header's menu; the app's form asks too
    assert MAIN.count('pi.find()') == 1 and 'if (what === "find" && !piFixed)' in MAIN
    find = MAIN[MAIN.index('if (what === "find" && !piFixed)'):MAIN.index('if (what === "install" && !piFixed)')]
    assert 'piKeep' not in find and 'piLink' not in find
    # a check (--no-pedal) looks for no Pi, so that it never reaches one on this computer's network
    assert 'const found = NO_PEDAL ? [] : await pi.find();' in find
    link = (ROOT / 'app/desktop/pi.js').read_text(encoding='utf-8')
    assert link.count('socket.send(') == 1 and 'socket.send("HRPI?\\n", port, to' in link
    assert page.count('post("find")') == 2 and page.count('if (web) find();') == 1 and page.count('onclick: find') == 1
    ports = page[page.index('async function ports()'):page.index('Object.defineProperty(navigator.serial, "requestPort"')]
    assert ports.index('await own.getPorts()') < ports.index('if (is.place) return [port];') < ports.index('lookForPi(false)')
    assert 'if (!force && Date.now() - look.at < 4000) return false;' in page and 'await refresh();' in page[page.index('async function lookForPi'):]
    # the Pi's own settings: only the lines that pi.js knows, to the Pi that was chosen, with its key. The sound is always on, on
    # the Pisound: no line turns it on, off or mute, or names a card or asks for the list of cards; the page says only the input
    service = MAIN[MAIN.index('if (what === "service")'):MAIN.index('if (what === "open")')]
    assert MAIN.index('if (!chosen) return new Response("", { status: 404 });') < MAIN.index('if (what === "service")')
    assert 'if (!pi.asks(said.line)) return json(' in service and 'await pi.ask(chosen.place, chosen.key, said.line)' in service
    asks = link[link.index('const ASKS'):link.index('const asks')]
    assert '/^HRPI sound(?: input=(?:left|right|stereo))?$/' in asks and not any(word in asks for word in ('mute', 'on|off', 'card=', 'cards'))
    assert page.count('"HRPI sound ') == 1 and '"HRPI sound input=" + side' in page
    assert 'hrpisound' not in page and 'hrPiCard' not in page and 'HRPI cards' not in page
    # one line asked for by line 2's editor: the editor goes to line 1 first, since the Pi closes line 2's console with the line
    lines = page[page.index('for (const b of section.querySelectorAll("[data-hrpilines]")) b.onclick'):page.index('for (const b of section.querySelectorAll("[data-hrpiout]")) b.onclick')]
    assert lines.index('lines.line === 2') < lines.index('await otherLine(2)') < lines.index('void soundSay("HRPI lines " + b.dataset.hrpilines')
    assert 'section.dataset.hrSettingsGroup = "connections"' in page
    # what is only a pedal's is not shown with a Pi as the port
    for only in ('#hrUac', '#hrBtStart', '#hrClock', '#hrFirmware'):
        assert only in page[page.index('const PEDAL_ONLY'):page.index('function only()')], only
    # In the Android app (and a page of this computer's own) the page reaches the Pi itself: only there, only the service's
    # WebSocket at its path, the same lines for the service as the desktop program's, and no search or install of its own
    web = page[page.index('function webSide()'):page.index('const SERIAL_OF_OWN')]
    assert 'const WEB = APP || /^http:\\/\\/(?:localhost|127\\.0\\.0\\.1)(?::\\d{1,5})?$/.test(location.origin);' in page
    # two places open a WebSocket, a visit and the code's: both to the service's next port and its path, and nothing else is asked
    assert web.count('new WebSocket(') == web.count('new WebSocket("ws://" + place.host + ":" + (place.port + 1) + "/hyperrig")') == 2 and 'fetch(' not in web
    same = lambda text: ''.join(text.split())                                                       # noqa: E731
    assert same(web[web.index('const ASKS'):web.index('async function ask')]) == same(link[link.index('const ASKS'):link.index('const asks')])
    # the other line of the same Pi is chosen with the key that the editor has for that Pi: only for a place of the same name
    assert 'said.same === true && chosen && chosen.place.host === place.host ? chosen.key : null' in MAIN
    assert 'said.same === true && k && placeOf(k.place).host === place.host ? k.key : null' in web
    assert page.count('post("choose", JSON.stringify({ place, same: true }))') == 1
    # the app looks for Pis with its own piece only (PiFindPlugin: the desktop program's "HRPI?"), a page of this computer not at all
    looks = web[web.index('if (what === "find")'):web.index('if (what === "install")')]
    assert 'if (!LOOKS) return json({ found: [], web: true });' in looks and looks.count('Capacitor.Plugins.PiFind.find({ wait: 1200, to })') == 1
    assert 'const LOOKS = APP && ' in page and 'isPluginAvailable("PiFind")' in page and 'if (what === "install") return json({ error:' in web
    assert 'crypto.subtle.sign("HMAC"' in web and 'localStorage' in web and 'localStorage' not in page[:page.index('function webSide()')]


@pytest.mark.skipif(not shutil.which('node'), reason='no node')
def test_store():
    done = subprocess.run(['node', 'app/desktop/test_store.js'], cwd=ROOT, capture_output=True, text=True)
    assert done.returncode == 0 and 'tests passed' in done.stdout, done.stderr


def test_the_installer_has_all_its_files():
    """Every file of the installer's page is shipped, and nothing of its tests."""
    page = (ROOT / 'app/installer/page/index.html').read_text(encoding='utf-8')
    for name in re.findall(r'(?:src|href)="([^"]+)"', page):
        assert name in desktop.INSTALLER_FILES, name
    for name in re.findall(r'url\(([^)]+)\)', (ROOT / 'app/installer/page/app.css').read_text(encoding='utf-8')):
        assert name in desktop.INSTALLER_FILES, name
    for source in desktop.INSTALLER_FILES.values():
        assert (desktop.INSTALLER / source).is_file() and 'test' not in source and 'simulated' not in source, source
    assert not re.search(r'<script[^>]*>[^<]', page) and 'onclick=' not in page, 'no script in the page itself'
    script = (ROOT / 'app/installer/page/app.js').read_text(encoding='utf-8')
    for name in re.findall(r'\$\("([A-Za-z]+)"\)', script):
        assert f'id="{name}"' in page, name


def test_the_firmware_must_be_the_editors(tmp_path):
    firmware, loader = tmp_path / 'firmware', tmp_path / 'loader'
    firmware.mkdir()
    loader.mkdir()
    image = bytes(0x7E000)
    product = {'version': '1', 'build_id': 'x'}
    record = {'product': product, 'area_sha256': hashlib.sha256(image).hexdigest()}
    (firmware / 'hyperrig-mini.app-area.bin').write_bytes(image)
    (firmware / 'build-manifest.json').write_text(json.dumps(record))
    for name in ('stage-package.bin', 'stage-code.bin', 'stage-ota.bin'):
        (loader / name).write_bytes(name.encode())
    digest = {n: hashlib.sha256(n.encode()).hexdigest() for n in ('stage-package.bin', 'stage-code.bin', 'stage-ota.bin')}
    report = {'build': 'HRS1-x', 'package_sha256': digest['stage-package.bin'], 'padded_sha256': digest['stage-code.bin'], 'stored_sha256': digest['stage-ota.bin']}
    (loader / 'report.json').write_text(json.dumps(report))
    files = desktop.installer(firmware, loader, product)
    about = json.loads(files['firmware/firmware.json'])
    assert about['version'] == '1' and about['stored'] == len('stage-ota.bin') and files['firmware/image.bin'] == image
    with pytest.raises(ValueError, match='not one the editor is made for'):
        desktop.installer(firmware, loader, {'version': '1', 'build_id': 'y'})
    bt = tmp_path / 'firmware-bt'
    bt.mkdir()
    bt_image = bytes([1]) * 0x7E000
    bt_product = {'version': '1', 'build_id': 'z'}
    (bt / 'hyperrig-mini.app-area.bin').write_bytes(bt_image)
    (bt / 'build-manifest.json').write_text(json.dumps({'product': bt_product, 'area_sha256': hashlib.sha256(bt_image).hexdigest(),
                                                        'bluetooth_audio': True}))
    with pytest.raises(ValueError, match='not one the editor is made for'):
        desktop.installer(firmware, loader, product, bt)                   # the editor does not take the second build
    both = desktop.installer(firmware, loader, product, bt, [product, bt_product])
    about = json.loads(both['firmware/firmware.json'])
    assert [(v['id'], v['build'], v['image']) for v in about['variants']] == [('standard', 'x', 'image.bin'), ('bluetooth', 'z', 'image-bt.bin')]
    assert both['firmware/image-bt.bin'] == bt_image and about['sha256']['image-bt.bin'] == hashlib.sha256(bt_image).hexdigest()
    with pytest.raises(ValueError, match='Bluetooth audio'):
        desktop.installer(bt, loader, bt_product, firmware, [bt_product, product])   # the second is the one with Bluetooth audio
    (loader / 'stage-code.bin').write_bytes(b'other')
    with pytest.raises(ValueError, match='loader differs'):
        desktop.installer(firmware, loader, product)
    (firmware / 'hyperrig-mini.app-area.bin').write_bytes(image[:-1] + b'x')
    with pytest.raises(ValueError, match='image differs'):
        desktop.installer(firmware, loader, product)


def test_the_key_is_the_publishable_one(tmp_path):
    assert desktop.tone_key(None) is None and desktop.tone_key(tmp_path / 'none.txt') is None
    path = tmp_path / 'key.txt'
    path.write_text(' t3k_pub_abcdef123 \n', encoding='utf-8')
    assert desktop.tone_key(path) == 't3k_pub_abcdef123'
    for bad in ('t3k_cs_abcdef123', 'abc', '', 't3k_pub_', 't3k_pub_a b'):
        path.write_text(bad, encoding='utf-8')
        with pytest.raises(ValueError, match='publishable'):
            desktop.tone_key(path)


def test_no_key_is_in_the_sources():
    for name in subprocess.run(['git', 'ls-files', 'app', 'tools', 'tests', 'hyperrig', 'docs'], cwd=ROOT, capture_output=True, text=True).stdout.split():
        path = ROOT / name
        if path.is_file() and path.stat().st_size < 3_000_000:
            for key in re.findall(rb't3k_(?:pub|cs)_[A-Za-z0-9_-]{20,}', path.read_bytes()):
                assert False, f'{name}: a key of TONE3000 ({key[:12]!r}...)'


def test_the_page_is_locked_in():
    for setting in ('sandbox: true', 'contextIsolation: true', 'nodeIntegration: false', 'webviewTag: false', 'spellcheck: false', 'devTools: false'):
        assert setting in MAIN, setting
    assert 'preload' not in MAIN, 'the page gets nothing from the program'
    for word in ('autoUpdater', 'crashReporter', 'ipcMain', 'child_process', 'net.request'):
        assert not re.search(rf'\b{re.escape(word)}\b(?!s://github\.com/danmigdev/hyperrig)', MAIN.replace('https://github.com/danmigdev/hyperrig', '')), word
    assert 'setWindowOpenHandler' in MAIN and 'will-navigate' in MAIN and 'onBeforeRequest' in MAIN
    assert 'requestSingleInstanceLock' in MAIN


def test_only_the_projects_own_pages_open_outside():
    opened = re.findall(r'openExternal\(([^)]*)\)', MAIN)
    # the window's page, TONE3000's window, and the twin (a Pi's other line): its links and its navigations
    assert sorted(opened) == ['"https://github.com/danmigdev/hyperrig"', 'url', 'url', 'url', 'url', 'url']
    for line in MAIN.splitlines():
        if 'openExternal(url)' in line:
            assert 'rules.mayOpen(url)' in line


def test_the_release_of_electron_is_pinned():
    pin = desktop.ELECTRON['win32-x64']
    assert re.fullmatch(r'[0-9a-f]{64}', pin['sha256']) and desktop.ELECTRON['version'] in pin['url']
    assert pin['url'].startswith('https://github.com/electron/electron/releases/download/v')


def test_another_release_is_refused(tmp_path, monkeypatch):
    monkeypatch.setattr(desktop, 'CACHE', tmp_path)
    monkeypatch.setattr(desktop, 'ROOT', tmp_path)
    with pytest.raises(ValueError, match='download it from'):
        desktop.electron('win32-x64')
    (tmp_path / desktop.ELECTRON['win32-x64']['url'].rsplit('/', 1)[1]).write_bytes(b'something else')
    with pytest.raises(ValueError, match='not the pinned one'):
        desktop.electron('win32-x64')


def test_fuses():
    wire = desktop.FUSE_WIRE + bytes([1, 8]) + b'10110011'
    raw = b'x' * 50 + wire + b'y' * 50
    done = desktop.fuse(raw)
    assert done[:50] == raw[:50] and done[-50:] == raw[-50:] and len(done) == len(raw)
    states = done[50 + len(desktop.FUSE_WIRE) + 2:][:8]
    assert states == b'00000010', states            # run as Node, NODE_OPTIONS, --inspect and file rights off; the others as they were
    for broken in (raw.replace(desktop.FUSE_WIRE, b'z' * 32), raw + raw, b'x' * 9 + desktop.FUSE_WIRE + bytes([2, 8]) + b'10110011',
                   b'x' * 9 + desktop.FUSE_WIRE + bytes([1, 8]) + b'r0110011'):
        with pytest.raises(ValueError):
            desktop.fuse(broken)


def test_versions():
    assert desktop.version_numbers('0.2.0-dev.1') == (0, 2, 0, 0)
    assert desktop.version_numbers('1.4') == (1, 4, 0, 0)
    raw = desktop.version_resource('0.2.0-dev.1', 'mini-product-04')
    size, value, text = struct.unpack_from('<HHH', raw)
    assert (size, value, text) == (len(raw), 52, 0)
    words = raw.decode('utf-16-le', 'replace')
    for word in ('VS_VERSION_INFO', 'FileDescription', '0.2.0-dev.1', 'mini-product-04', 'StringFileInfo', 'Translation'):
        assert word in words, word
    assert 'TANK' not in words, 'the program names no device: it edits more than one'
    assert struct.unpack_from('<I', raw, 40)[0] == 0xFEEF04BD


def test_icons():
    pytest.importorskip('PIL')
    pictures = desktop.icon_pictures()
    assert sorted(pictures) == sorted(desktop.ICON_SIZES)
    for size, png in pictures.items():
        assert png[:8] == b'\x89PNG\r\n\x1a\n' and struct.unpack('>II', png[16:24]) == (size, size)
    assert desktop.icon_pictures() == pictures, 'the same every time'


@pytest.mark.parametrize('pedal, pi', [(False, False), (True, False), (False, True), (True, True)])
def test_text_for_the_person(pedal, pi):
    text = desktop.readme('0.2.0-dev.1', pedal, pi)
    assert 'TANK-MINI' in text and 'Raspberry Pi' in text and 'not signed' in text
    assert 'HRPI?' in text and 'UDP port 5155' in text and 'unencrypted' in text and 'nothing over the network' not in text
    assert ('Install HyperRig on a Raspberry Pi' in text) == pi
    assert ('Pedal > Install, update or restore' in text) == pedal
    assert '{' not in text and text.isascii()


def newest():
    found = sorted((ROOT / 'build').glob('hyperrig-desktop-*/desktop.json'), key=lambda p: p.stat().st_mtime)
    return found[-1].parent if found else None


@pytest.mark.skipif(os.name != 'nt' or newest() is None, reason='no built program here')
def test_a_built_program_is_as_its_record_says(tmp_path):
    made = newest()
    result = desktop.check(made)
    assert result['result'] == 'pass' and result['files'] > 20
    folder = made / desktop.PROGRAM
    manifest = json.loads((folder / 'resources/app/manifest.json').read_bytes())
    for name, digest in manifest['files'].items():
        assert hashlib.sha256((folder / 'resources/app/editor' / name).read_bytes()).hexdigest() == digest
    assert (folder / 'licenses/LICENSE.md').is_file() and (folder / 'licenses/CHROMIUM-LICENSES.html').is_file()
    assert not (folder / 'resources/default_app.asar').exists()
