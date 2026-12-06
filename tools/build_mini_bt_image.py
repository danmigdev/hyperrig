"""Build the application area of the TANK-MINI firmware with Bluetooth audio, offline.

The product of tools/build_hyperrig_mini_image.py --product, with the parts that
let the pedal play a phone's music over Bluetooth:

1. the application tree of that firmware, firmware/ultrarig/bt (tools/mini_bt_app.py), and the
   trailing table of firmware/ultrarig;
2. the audio path and the SBC decoder (tools/mini_bt_audio.py): the decoder's objects and those of
   the receiver, queue and mixer are placed as the numbered objects of sdk/, the owner, hand-over,
   output hook and probe are linked as they are;
3. the Bluetooth parts: built from the AC79 SDK's libraries, pinned by release/ac79-sdk.lock.json
   (tools/mini_bt_sdk.py), made into the object the firmware links (tools/mini_bt_runtime.py), with the
   tables they share with the application kept once (tools/mini_bt_share.py);
4. the product C of firmware/ultrarig/mini (mini/shims, mini/c, mini/product) as the product build
   compiles it, for size (-Oz), with the stored Classic pairings (own.c), the BTAUDIO console word
   (hyperrig.c), the BLE commands through the Bluetooth parts (ble_midi.c), the ring of the split capture
   worker (firmware/ultrarig/bt/ring.c), and the LZMA decoder of firmware/mini_bt_audio/unpack in place of
   mini/product/unpack.c;
5. one link with JieLi's ld by the scripts firmware/ultrarig/bt/app.ld and append.ld; the names the
   appended code and the Bluetooth parts use and the application does not make global
   (firmware/ultrarig/bt/imports.json and the application's own labels) are given to it from the
   previous link, until the addresses settle;
6. the RAM image stored as LZMA against the flash bytes before it (tools/mini_bt_pack.py), linked
   again until the flash bytes do not change;
7. the application area, as the product build packages it.

The build runs twice in the release tool, which compares the areas. pi32v2-isa's linker does not
place this link as JieLi's does, so JieLi's ld alone makes it.

Offline: this tool installs nothing and is not a hardware or audio test.

Usage, from the repository root:
    python -B tools/build_mini_bt_image.py --output build/hyperrig-mini-bt-NN [--archives DIR] [--expect SHA256]

--runtime OBJECT takes an object that tools/mini_bt_sdk.py made before, instead of building it; the
build id says which object it was.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import shutil
import sys
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'tools'), str(ROOT), str(ROOT / 'upstream/pi32v2-isa')]

from elftools.elf.elffile import ELFFile  # noqa: E402

import build_hyperrig_mini_image as mini  # noqa: E402
import build_ultrarig_app  # noqa: E402
import mini_bt_app  # noqa: E402
import mini_bt_audio  # noqa: E402
import mini_bt_pack  # noqa: E402
import mini_bt_runtime  # noqa: E402
import mini_bt_sdk  # noqa: E402
import mini_bt_share  # noqa: E402

SOURCE = ROOT / 'firmware/ultrarig'
TREE = SOURCE / 'bt'
OWN_SOURCES = ('firmware/ultrarig', 'firmware/mini_bt_audio', 'third_party/bluedroid-sbc')
AUDIO_LINKED = ('00-audio_owner.o', '01-audio_handoff.o', '02-audio_output_hook.o', '25-state_probe.o')
PER_FILE = {'own.c': ['-DHYPERRIG_CLASSIC_BONDS'], 'hyperrig.c': ['-DHYPERRIG_BT_AUDIO'], 'probe.c': ['-DHYPERRIG_BT_AUDIO'],
            'ble_midi.c': ['-DL0204c744=hr_blecmd']}
CRC_ALIAS = 'crc16_table = ADDR(.flash) + 0x{:x};'
LINKS, PACKS = 8, 30
PACK_SHIFT = 0                                            # bytes of nothing before the stored image (see step 6)
RING_FLAGS = ['-O2', '-Wall', '-Werror', '-ffreestanding', '-fno-builtin']
if mini.PROBE and os.environ.get('HYPERRIG_TILE'):          # a trial build that measures: the capture's tile, 64 in a release
    RING_FLAGS.append('-DHR_TILE=' + str(int(os.environ['HYPERRIG_TILE'])))


def sha(data):
    return hashlib.sha256(data).hexdigest()


def rel(path):
    return Path(path).resolve().relative_to(ROOT).as_posix()


def identity(runtime_sha=None):
    """(version, build id): the id is over every source of the build, by path, and the SDK's lock; with a runtime object given,
    over that object too (one built here follows from those sources, while the paths it holds name the build's folder)."""
    sources = {}
    for top in OWN_SOURCES:
        for path in sorted((ROOT / top).rglob('*')):
            if path.is_file():
                sources[path.relative_to(ROOT).as_posix()] = sha(path.read_bytes())
    for name in ('build_mini_bt_image', 'mini_bt_app', 'mini_bt_audio', 'mini_bt_pack', 'mini_bt_runtime', 'mini_bt_share',
                 'mini_bt_sdk', 'build_hyperrig_mini_image', 'build_ultrarig_app', 'pi32v2_form_asm'):
        path = ROOT / 'tools' / f'{name}.py'
        sources[path.relative_to(ROOT).as_posix()] = sha(path.read_bytes())
    sources['release/ac79-sdk.lock.json'] = sha(mini_bt_sdk.LOCK.read_bytes())
    if runtime_sha:
        sources['runtime input'] = runtime_sha
    if mini.PROBE:
        sources['probe'] = '1 ' + os.environ.get('HYPERRIG_TILE', '')    # a trial build that measures: another build id
    version = (SOURCE / mini.PRODUCT_DIR / 'VERSION').read_text(encoding='ascii').strip()
    text = ''.join(f'{name} {digest}\n' for name, digest in sorted(sources.items()))
    return (version, sha(text.encode('utf-8'))[:16]), sources


def compile_product(tools, link, bindings, product, decoder):
    """The appended C as the product build compiles it, with the changes of this firmware; object paths in link order."""
    defines = [f"-D{name}=0x{b['address']:08x}{'u' if b['kind'] == 'c' else ''}"
               for name, b in sorted(bindings.items()) if b['kind'] in ('c', 'asm')]
    size_flags = ['-Oz' if flag == '-Os' else flag for flag in mini.C_FLAGS]
    shims, extra, own = SOURCE / mini.SHIMS, SOURCE / mini.C_DIR, SOURCE / mini.PRODUCT_DIR
    jobs = []
    for name in mini.AUDIO_SOURCES:
        rename = ['-Dhyperrig_mini_g_audio_pre_current_clock=hyperrig_mini_g_audio_pre_current_clock_v1'] \
            if name.endswith('g_bindings.c') else []
        jobs.append(('audio', shims / name, [*size_flags, *rename]))
    jobs += [('guard', shims / name, []) for name in mini.GUARD_SOURCES]
    jobs += [('c', path, [*size_flags, f'-I{rel(extra)}']) for path in sorted(extra.glob('*')) if path.suffix in ('.c', '.S')]
    product_flags = [f'-DHYPERRIG_VERSION="{product[0]}"', f'-DHYPERRIG_BUILD="{product[1]}"', *(['-DHYPERRIG_PROBE'] if mini.PROBE else [])]
    for path in sorted(own.glob('*')):
        if path.suffix not in ('.c', '.S') or path.name == 'unpack.c':
            continue
        flags = [*size_flags, *mini.FAST.get(path.name, ['-Oz'] if path.name in mini.SMALL else []),
                 *PER_FILE.get(path.name, []), f'-I{rel(own)}', *product_flags]
        jobs.append(('c', path, flags))
    for group in ('audio', 'guard', 'c'):
        shutil.rmtree(link / group, ignore_errors=True)
        (link / group).mkdir()
    for group, path, flags in jobs:
        tools.run([mini.TOOLCHAIN + 'clang', '-target', 'pi32v2', '-mcpu=r3', *flags, *defines, '-c', rel(path),
                   '-o', rel(link / group / f'{path.stem}.o')])
    # the split capture worker's ring, which this firmware's application calls (firmware/ultrarig/bt/ring.c)
    tools.run([mini.TOOLCHAIN + 'clang', '-target', 'pi32v2', '-mcpu=r3', *RING_FLAGS, '-c', rel(TREE / 'ring.c'),
               '-o', rel(link / 'c/ring.o')])
    # the music's decoding on the second core, which this firmware's application calls (firmware/ultrarig/bt/music_core.c)
    # (its part in RAM calls the decoder in flash: calls of any reach)
    tools.run([mini.TOOLCHAIN + 'clang', '-target', 'pi32v2', '-mcpu=r3', '-O2', '-Wall', '-Werror', '-ffreestanding', '-fno-builtin',
               '-mllvm', '-pi32v2-large-program=true', '-c', rel(TREE / 'music_core.c'), '-o', rel(link / 'c/music_core.o')])
    shutil.copyfile(decoder, link / 'c/unpack.o')
    midi = link / 'c/ble_midi.o'
    midi.write_bytes(mini_bt_share.ble(midi.read_bytes()))


def objects_of(link):
    """Every object of the link, in the link's order (the scripts place objects by wildcard, in this order)."""
    out = list(mini.APP_OBJECTS)
    for group in ('audio', 'guard', 'c', 'sdk', 'packed'):
        out += sorted(p.relative_to(link).as_posix() for p in (link / group).glob('*.o'))
    return out + ['bt-runtime.o', *AUDIO_LINKED]


def defined_globally(link, objects):
    names = set()
    for obj in objects:
        for s in ELFFile(io.BytesIO((link / obj).read_bytes())).get_section_by_name('.symtab').iter_symbols():
            if s.name and s['st_info']['bind'] != 'STB_LOCAL' and s['st_shndx'] != 'SHN_UNDEF':
                names.add(s.name)
    return names


def given(link, objects, application, bindings, imports):
    """{name: address} for --defsym: what the objects use and the application holds locally, the runtime's
    imports, and the bindings the linker takes."""
    scripts = (link / 'app.ld').read_text() + (link / 'append.ld').read_text()
    provided = {line.split('=')[0].strip() for line in scripts.splitlines() if '=' in line and line.strip()[:1].isalpha()}
    taken = defined_globally(link, objects) | provided
    out = {k: v for k, v in mini.imports_of(link, [o for o in objects if o not in mini.APP_OBJECTS], application).items()
           if k not in taken}
    for name, row in imports.items():
        if name not in taken:
            if row['symbol'] not in application:
                raise SystemExit(f"import {name}: the application has no {row['symbol']}")
            out[name] = application[row['symbol']] + row['offset']
    out.update({k: b['address'] for k, b in bindings.items() if b['kind'] == 'ld' and k not in taken})
    return out


def link_once(tools, link, objects, symbols):
    lines = ['-T', 'app.ld', '-T', 'append.ld', f'--defsym=hyperrig_pack_shift=0x{PACK_SHIFT:x}',
             *(f'--defsym={k}=0x{v:x}' for k, v in sorted(symbols.items())),
             *objects, '-o', 'layout.elf']
    (link / 'link.rsp').write_text('\n'.join(lines) + '\n', encoding='ascii')
    up = '../' * len(link.relative_to(ROOT).parts)
    tools.run([up + mini.TOOLCHAIN + 'ld', '@link.rsp'], cwd=link)
    return (link / 'layout.elf').read_bytes()


def resident(elf_data):
    """The flash bytes from the start of the application up to the stream: .flash, .tail and .append."""
    elf = ELFFile(io.BytesIO(elf_data))
    stream = elf.get_section_by_name('.packed')['sh_addr']
    out = bytearray(stream - mini_bt_pack.FLASH_BASE)
    for name in ('.flash', '.tail', '.append'):
        sec = elf.get_section_by_name(name)
        at = sec['sh_addr'] - mini_bt_pack.FLASH_BASE
        if not 0 <= at <= at + sec.data_size <= len(out):
            raise SystemExit(f'{name} is not before the stream')
        out[at:at + sec.data_size] = sec.data()
    return bytes(out)


def encode(tools, link, filtered, dictionary):
    """(stream, record of the encoder's choice), by liblzma on the build's Linux."""
    work = link / 'packed'
    (work / 'filtered.bin').write_bytes(filtered)
    (work / 'dictionary.bin').write_bytes(dictionary)
    tools.run(['python3', '-B', 'tools/mini_bt_pack.py', 'encode', rel(work / 'filtered.bin'), rel(work / 'dictionary.bin'),
               rel(work / 'stream.lzma'), rel(work / 'encoder-choice.json')])
    return (work / 'stream.lzma').read_bytes(), json.loads((work / 'encoder-choice.json').read_bytes())


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--runtime', type=Path, help='an object tools/mini_bt_sdk.py made, instead of building it here')
    parser.add_argument('--archives', help="where the SDK's libraries are kept (default: release/ac79-sdk.lock.json's directory)")
    parser.add_argument('--expect', help='required SHA-256 of the application area')
    parser.add_argument('--distro', default='Ubuntu')
    args = parser.parse_args()
    out = (ROOT / args.output).resolve()
    if out.exists() or not out.is_relative_to(ROOT / 'build'):
        parser.error('use a fresh directory under build/')
    out.mkdir(parents=True)
    tools = mini.Toolchain(args.distro)
    if args.runtime:
        runtime_input = (ROOT / args.runtime).read_bytes()
        runtime_record = {'given': args.runtime.as_posix()}
    else:
        runtime_record = mini_bt_sdk.build(out / 'sdk', mini_bt_sdk.fetch(args.archives), tools)
        runtime_input = (ROOT / runtime_record['runtime_input']).read_bytes()
    given_sha = sha(runtime_input) if args.runtime else None
    product, sources = identity(given_sha)
    link = out / 'link'
    link.mkdir()

    # 1-3: the objects that do not depend on the link
    for name, data in mini_bt_app.objects().items():
        (link / name).write_bytes(data)
    (link / 'tail.o').write_bytes(build_ultrarig_app.assemble(SOURCE / 'tail.s', 'mini', None, (mini.PRODUCT_OPTION, *mini.PROBE_OPTIONS)))
    audio = mini_bt_audio.objects(tools)
    (link / 'sdk').mkdir()
    for number, name in enumerate(mini_bt_audio.PLACED):
        (link / 'sdk' / f'object{number:03d}.o').write_bytes(audio[name])
    for name in AUDIO_LINKED:
        (link / name).write_bytes(audio[name])
    shared = mini_bt_share.runtime(mini_bt_runtime.build(runtime_input, tools), (link / 'flash.o').read_bytes())
    (link / 'bt-runtime.o').write_bytes(shared)
    for name in ('app.ld', 'append.ld'):
        shutil.copyfile(TREE / name, link / name)
    alias = CRC_ALIAS.format(mini_bt_share.crc_offset((link / 'flash.o').read_bytes()))
    if mini.PROBE:                                   # a probe build's flash text is longer: its copy of the script follows it
        script = (link / 'app.ld').read_bytes().decode('utf-8')
        start = script.index('crc16_table = ADDR(.flash) + 0x')
        (link / 'app.ld').write_bytes((script[:start] + alias + script[script.index(';', start) + 1:]).encode('utf-8'))
    if (link / 'app.ld').read_text().count(alias) != 1:
        raise SystemExit(f'app.ld does not say {alias}')
    imports = json.loads((TREE / 'imports.json').read_bytes())['imports']
    decoder = mini_bt_pack.decoder(tools, out / 'unpack.o')
    packed = mini_bt_pack.section(tools, link, mini_bt_pack.head(b'', b''))

    # 4-5: the product C and the link, until the addresses settle
    spec = json.loads((SOURCE / 'mini/bindings.json').read_bytes())
    bindings = {b['name']: {'address': int(b['original'], 16), 'kind': b['kind'], 'original': int(b['original'], 16)}
                for b in spec['bindings']}
    application = {}
    for attempt in range(LINKS):
        compile_product(tools, link, bindings, product, decoder)
        objects = objects_of(link)
        symbols = given(link, objects, application, bindings, imports) if application else {}
        if not application:                                   # the first link: every name it needs at a placeholder
            used = {s.name for o in objects for s in ELFFile(io.BytesIO((link / o).read_bytes())).get_section_by_name('.symtab').iter_symbols()
                    if s.name and s['st_shndx'] == 'SHN_UNDEF'}
            local = {}
            for o in mini.APP_OBJECTS:
                image = ELFFile(io.BytesIO((link / o).read_bytes()))
                for s in image.get_section_by_name('.symtab').iter_symbols():
                    if s.name and isinstance(s['st_shndx'], int):
                        local[s.name] = s['st_value']
            scripts = (link / 'app.ld').read_text() + (link / 'append.ld').read_text()
            symbols = {n: mini.BASE for n in used - defined_globally(link, objects) if f'{n} =' not in scripts}
            symbols.update({n: mini.BASE + local.get(row['symbol'], 0) for n, row in imports.items() if n in symbols})
        elf = link_once(tools, link, objects, symbols)
        now = mini.bindings_of(SOURCE, elf)
        application = mini.symbols_of(elf, mini.APPLICATION)
        settled = given(link, objects, application, bindings, imports)
        if now == bindings and settled == symbols:
            break
        bindings = now
    else:
        raise SystemExit('the addresses do not settle')

    # 6: the RAM image, stored, until the flash bytes before the stream do not change
    # The stream is made with the flash before it as its dictionary, and that flash holds the stream's end (the start-up takes the
    # stream's bounds from the link and reads all of it, to its end mark). So two lengths of the stream can give each other for ever
    # (seen with 76,555 and 76,585 bytes: sixteen cycles, never the same twice running). When two lengths have each come twice in
    # turn, the stream is moved on by four bytes of nothing behind the flash code (append.ld, hyperrig_pack_shift): other bytes before
    # it, another stream, and the cycles go on from there. The same sources take the same way, so the build is the same twice.
    global PACK_SHIFT
    PACK_SHIFT, lengths = 0, []
    for cycle in range(PACKS):
        flash, ram = resident(elf), mini.section_bytes(elf, '.ram')
        stream, choice = encode(tools, link, mini_bt_pack.transform(ram), flash)
        payload = mini_bt_pack.head(ram, stream) + stream
        lengths.append(len(payload))
        if len(lengths) >= 4 and lengths[-1] == lengths[-3] != lengths[-2] == lengths[-4]:
            PACK_SHIFT, lengths = PACK_SHIFT + 4, []
        packed = mini_bt_pack.section(tools, link, payload)
        elf = link_once(tools, link, objects, symbols)
        if resident(elf) == flash and mini.section_bytes(elf, '.ram') == ram:
            break
    else:
        raise SystemExit('the flash bytes before the stream do not settle')
    if mini.section_bytes(elf, '.packed') != payload or mini_bt_pack.untransform(mini_bt_pack.transform(ram)) != ram:
        raise SystemExit('the section .packed is not the stream')
    mini.check_sections(elf)
    full = flash + payload
    (out / 'jieli-first.elf').write_bytes(elf)
    again = link_once(tools, link, objects, symbols)
    if again != elf:
        raise SystemExit("JieLi's ld does not give the same link twice")

    # 7: the area
    layout = build_ultrarig_app.layout_of(elf)
    state = mini.symbols_of(elf, mini.APPLICATION).get(mini.CAPTURE_STATE)
    capture = mini.embedded_capture(full, layout, state, ram) if state else {'intact': False}
    if not capture['intact']:
        raise SystemExit(f'the embedded capture is damaged: the audio engine would not start ({capture})')
    area = json.loads((SOURCE / 'mini/area.json').read_bytes())
    area['partition_bytes'] = area['widened_partition_bytes']
    cfg = bytes.fromhex(''.join(line.strip() for line in (SOURCE / 'mini/cfg_tool.hex').read_text(encoding='ascii')
                                .splitlines() if line.strip() and not line.startswith('#')))
    image, packaged = mini.package(full, cfg, area)
    if identity(given_sha)[0] != product:
        raise SystemExit('a source changed during the build')
    (out / 'app.bin').write_bytes(full)
    (out / 'ram-image.bin').write_bytes(ram)
    (out / 'link').mkdir(exist_ok=True)
    shutil.copyfile(link / 'layout.elf', out / 'link/app.elf')
    (out / 'hyperrig-mini.app-area.bin').write_bytes(image)
    manifest = {'component': 'hyperrig-mini-application-area', 'flashable': False, 'device_access': False,
                'hardware_test': False, 'audio_test': False, 'bluetooth_audio': True,
                'product': {'version': product[0], 'build_id': product[1]},
                'area_sha256': sha(image), 'area_bytes': len(image), 'app_bin_sha256': sha(full),
                'elf_sha256': sha(elf), 'linked_by': ["JieLi's ld"], 'link_passes': attempt + 1, 'pack_passes': cycle + 1,
                'runtime_input_sha256': sha(runtime_input), 'runtime': runtime_record,
                'application_layout': layout,
                'ram_pack': {'method': 'lzma-xip-bcj', 'image_bytes': len(ram), 'stream_bytes': len(payload), 'shift_bytes': PACK_SHIFT,
                             'image_crc32': f'0x{zlib.crc32(ram):08x}', 'stream_at': f'0x{mini_bt_pack.FLASH_BASE + len(flash):08x}',
                             'encoder': choice},
                'bindings': {name: {'address': f"0x{b['address']:08x}", 'original': f"0x{b['original']:08x}"}
                             for name, b in bindings.items()},
                'imports': {k: f'0x{v:08x}' for k, v in sorted(symbols.items())},
                'embedded_capture': capture, 'room_left_bytes': area['partition_bytes'] - packaged['head_end'],
                'layout': packaged, 'source_sha256': sources}
    (out / 'build-manifest.json').write_bytes((json.dumps(manifest, indent=2) + '\n').encode('utf-8'))
    print(json.dumps({k: v for k, v in manifest.items() if k not in ('source_sha256', 'layout', 'imports', 'bindings')}, indent=2))
    if args.expect and sha(image) != args.expect.lower():
        raise SystemExit(f'area SHA-256 {sha(image)} differs from the expected {args.expect}')


if __name__ == '__main__':
    main()
