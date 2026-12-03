"""Seal a firmware that was built outside the repository as a pinned input of a release, and check a sealed one.

The firmware of HyperRig 1.1.0 carries Bluetooth audio. Its Bluetooth parts and the recipe that links them are not in the
repository yet, so tools/build_product_release.py takes that firmware as a sealed input, the way it takes the editor's base:
an archive pinned by its SHA-256 and by the SHA-256 of each file in it (release/mini-firmware.lock.json).

    python -B tools/seal_mini_firmware.py seal --firmware FOLDER --output build/NAME --asset NAME.zip --tag TAG
    python -B tools/seal_mini_firmware.py check --firmware FOLDER [--version X.Y.Z]

FOLDER holds what a product build of tools/build_hyperrig_mini_image.py leaves: hyperrig-mini.app-area.bin,
build-manifest.json, app.bin, ram-image.bin and link/app.elf. seal checks them, writes the archive and its lock into a fresh
directory under build/, and changes nothing else; a person then attaches the archive to a draft release and commits the lock.

What is checked, by seal and again by check on the unpacked input before a release uses it:
- the application area is the one of its record, and it is app.bin packaged on the product partition by this commit's own
  packaging (package of tools/build_hyperrig_mini_image.py, with the commit's area.json and cfg_tool.hex);
- app.bin is the image of the linked application (link/app.elf), and ram-image.bin its RAM image, with the length and the
  CRC-32 the record gives;
- the version and the build id of the record are in the image;
- no file names a path of the computer it was built on.

A sealed firmware's record names no file of its build. seal leaves out the lists of files and of local paths and the fields
that describe another build, puts one digest over the files in their place, and empties the names of the source files in
the linked application's symbols. Addresses, sizes and every byte that is loaded stay as they were.

No device is opened and nothing is published.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import struct
import sys
import zipfile
import zlib
from pathlib import Path

from elftools.elf.elffile import ELFFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tools'))
import build_hyperrig_mini_image as build  # noqa: E402

FILES = ('hyperrig-mini.app-area.bin', 'build-manifest.json', 'app.bin', 'ram-image.bin', 'link/app.elf')
PREFIX = 'firmware/'
STAMP = (2026, 1, 1, 0, 0, 0)               # one time for every file of the archive, so that it is the same when it is made again
# Fields of a build's record that name its files, or that the outside build copied from another build.
LEFT_OUT = ('source_sha256', 'experimental_sdk', 'application_from_source_sha256', 'link_passes')
LOCAL = (b'Users/', b'Users\\', b'/mnt/', b'/home/', b'AppData', b'file://')   # long enough not to be met by chance in an image
DRIVE = re.compile(rb'(?<![A-Za-z])[A-Za-z]:[\\/]')                           # a drive and a path, in the record's text only
STT_FILE = 4


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read(folder):
    folder = Path(folder)
    return {name: (folder / name).read_bytes() for name in FILES}


def digest_of(names):
    """One SHA-256 over a record's list of files, each with its own: what is left of the list in a sealed record."""
    return sha(json.dumps(sorted(names.items()), separators=(',', ':')).encode())


def without_file_names(elf):
    """The linked application with the names of its source files emptied: the symbols of type FILE keep their place and lose
    their name, and the bytes of the string table that no other symbol uses become zero. Nothing that is loaded changes."""
    data = bytearray(elf)
    listing = ELFFile(io.BytesIO(elf))
    require(listing.elfclass == 32 and listing.little_endian, 'not a 32-bit little-endian link')
    table, strings = listing.get_section_by_name('.symtab'), listing.get_section_by_name('.strtab')
    require(table is not None and strings is not None and table['sh_entsize'] == 16, 'the link has no symbols to read')
    require(listing.get_section(table['sh_link']).name == '.strtab', 'the symbols use another string table')
    at, size = strings['sh_offset'], strings['sh_size']
    used = bytearray(size)
    for place in range(table['sh_offset'], table['sh_offset'] + table['sh_size'], 16):
        name, = struct.unpack_from('<I', data, place)
        if data[place + 12] & 15 == STT_FILE:
            struct.pack_into('<I', data, place, 0)
        elif name:
            require(name < size, 'a symbol names nothing')
            end = data.index(0, at + name, at + size) - at
            used[name:end + 1] = b'\x01' * (end + 1 - name)
    for k in range(1, size):
        if not used[k]:
            data[at + k] = 0
    return bytes(data)


def sealed_record(record, elf):
    """The record of a build, as a sealed firmware carries it."""
    out = {key: value for key, value in record.items() if key not in LEFT_OUT}
    names = record.get('source_sha256') or {}
    out['elf_sha256'] = sha(elf)
    out['sealed'] = {'built': 'outside the repository', 'files_of_the_build': len(names), 'files_sha256': digest_of(names),
                     'elf_sha256_before_sealing': record['elf_sha256']}
    return out


def local_text(files):
    """The files that name a path of a computer: the record as text, the link's string table, the images as they are."""
    found = []
    for name, raw in files.items():
        body, needles = raw, LOCAL
        if name.endswith('.elf'):
            strings = ELFFile(io.BytesIO(raw)).get_section_by_name('.strtab')
            body = strings.data() if strings is not None else b''
        elif name.endswith('.json') and DRIVE.search(body):
            found.append(f'{name}: a drive')
        found += [f'{name}: {needle.decode()}' for needle in needles if needle in body]
    return found


def check(files, version=None):
    """A sealed firmware is whole and is of this commit's packaging. Returns what a release records of it."""
    record = json.loads(files['build-manifest.json'])
    area, app, ram, elf = (files[n] for n in ('hyperrig-mini.app-area.bin', 'app.bin', 'ram-image.bin', 'link/app.elf'))
    product, pack = record.get('product') or {}, record.get('ram_pack') or {}
    require(record.get('sealed') and not any(key in record for key in LEFT_OUT), 'the record is not a sealed one')
    require(sha(area) == record['area_sha256'] and len(area) == record['area_bytes'], 'the application area differs from its record')
    require(sha(app) == record['app_bin_sha256'] and sha(elf) == record['elf_sha256'], 'the application differs from its record')
    require(build.image_of(elf, build.PACKED_SECTIONS) == app, 'app.bin is not the image of the linked application')
    require(build.section_bytes(elf, '.ram') == ram and len(ram) == pack.get('image_bytes')
            and zlib.crc32(ram) == int(pack.get('image_crc32', '0'), 16), 'ram-image.bin is not the RAM image of the linked application')
    source = ROOT / 'firmware/ultrarig/mini'
    partition = json.loads((source / 'area.json').read_bytes())
    partition['partition_bytes'] = partition['product_partition_bytes']
    cfg = bytes.fromhex(''.join(line.strip() for line in (source / 'cfg_tool.hex').read_text(encoding='ascii').splitlines()
                                if line.strip() and not line.startswith('#')))
    try:
        packaged, layout = build.package(app, cfg, partition)
    except SystemExit as trouble:
        raise ValueError(str(trouble)) from None
    require(packaged == area, "the application area is not this commit's packaging of app.bin")
    require(record.get('layout') == layout and record.get('room_left_bytes') == len(area) - layout['head_end'] >= 0,
            'the layout of the record is another one')
    require(product.get('version') and product.get('build_id')
            and all(product[key].encode() in app or product[key].encode() in ram for key in ('version', 'build_id')),
            'the version and the build id of the record are not in the image')
    require(version is None or product['version'] == version, f"the sealed firmware is version {product.get('version')}")
    named = local_text(files)
    require(not named, f'a path of a computer is named: {named}')
    return {'product': product, 'area_sha256': record['area_sha256'], 'area_bytes': len(area), 'room_left_bytes': record['room_left_bytes'],
            'ram_pack': pack.get('method'), 'files_of_the_build': record['sealed']['files_of_the_build'],
            'files_sha256': record['sealed']['files_sha256']}


def seal(folder, output, asset, tag, repository):
    out = (ROOT / output).resolve()
    require(out.is_relative_to(ROOT / 'build') and not out.exists(), 'use a fresh directory under build/')
    require(asset.endswith('.zip') and '/' not in asset and '\\' not in asset, 'the asset is the name of a .zip')
    files = read(folder)
    record = json.loads(files['build-manifest.json'])
    require(sha(files['link/app.elf']) == record['elf_sha256'], 'the linked application differs from its record')
    files['link/app.elf'] = without_file_names(files['link/app.elf'])
    files['build-manifest.json'] = json.dumps(sealed_record(record, files['link/app.elf']), indent=2).encode() + b'\n'
    about = check(files)
    out.mkdir(parents=True)
    with zipfile.ZipFile(out / asset, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for name in sorted(files):
            info = zipfile.ZipInfo(PREFIX + name, STAMP)
            info.compress_type, info.external_attr = zipfile.ZIP_DEFLATED, 0o644 << 16
            z.writestr(info, files[name])
    raw = (out / asset).read_bytes()
    lock = {'schema': 1, 'kind': 'hyperrig-sealed-firmware', 'repository': repository, 'tag': tag, 'asset': asset, 'bytes': len(raw),
            'sha256': sha(raw), 'product': about['product'], 'area_sha256': about['area_sha256'],
            'files': {PREFIX + name: {'bytes': len(body), 'sha256': sha(body)} for name, body in sorted(files.items())}}
    (out / 'mini-firmware.lock.json').write_bytes(json.dumps(lock, indent=2).encode() + b'\n')
    return {**about, 'archive': (out / asset).relative_to(ROOT).as_posix(), 'archive_sha256': lock['sha256'], 'archive_bytes': len(raw),
            'lock': (out / 'mini-firmware.lock.json').relative_to(ROOT).as_posix(), 'device_io': False}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest='command', required=True)
    one = commands.add_parser('seal')
    one.add_argument('--firmware', type=Path, required=True)
    one.add_argument('--output', type=Path, required=True)
    one.add_argument('--asset', required=True)
    one.add_argument('--tag', required=True)
    one.add_argument('--repository', default='danmigdev/hyperrig')
    one = commands.add_parser('check')
    one.add_argument('--firmware', type=Path, required=True)
    one.add_argument('--version')
    args = parser.parse_args(argv)
    try:
        if args.command == 'seal':
            result = seal(args.firmware, args.output, args.asset, args.tag, args.repository)
        else:
            result = check(read(args.firmware), args.version)
    except ValueError as trouble:
        raise SystemExit(str(trouble))
    print(json.dumps(result, indent=1))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
