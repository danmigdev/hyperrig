"""The package of HyperRig for a Raspberry Pi: what the desktop program carries and puts on a Pi.

    python -B tools/package_rpi.py --programs FOLDER --pedal FOLDER --build FIRMWARE_BUILD --output build/NAME.tar.gz

--programs: a folder with `hr_service` as it was built on a Raspberry Pi (make -C platform/rpi PEDAL=... ALSA=1 service): a
program for 64-bit ARM, which this tool looks at and does not build. --pedal: the folder that tools/lift_base_pedal.py wrote
(its base-image.bin goes in). --build: the firmware build they were made from, whose manifest gives the version and the build's
name, which the editor compares with what it carries.

The package is a .tar.gz with one folder, `hyperrig-rpi`: the program, the pedal's memory, the setup script of platform/rpi, the
release notice, firmware licences and UltraRig notices from the pinned editor inputs, and `package.json` with the version, the
build and the SHA-256 of each file. The same inputs give the same bytes. Nothing is sent anywhere."""
from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import struct
import sys
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools import build_mini_dev_editor as editor  # noqa: E402

FOLDER = 'hyperrig-rpi'
ARM64 = 183                                               # e_machine of a program for 64-bit ARM
LICENCES = {'NOTICE.md': 'release/NOTICE.md', 'LICENSE.md': 'third_party/ultrarig/LICENSE.md',
            'ac79-sdk-LICENSE.txt': 'third_party/ac79-sdk/LICENSE', 'btstack-LICENSE.txt': 'third_party/btstack/LICENSE',
            'm-bootloader.md': 'firmware/mini_stage/THIRD_PARTY.md'}


def is_arm64(raw):
    return len(raw) > 20 and raw[:4] == b'\x7fELF' and raw[4] == 2 and struct.unpack_from('<H', raw, 18)[0] == ARM64


def package(programs, pedal, build):
    """The package's bytes and what its package.json says."""
    manifest = json.loads((build / 'build-manifest.json').read_text(encoding='utf-8'))
    product = manifest.get('product') or {}
    if not product.get('version') or not product.get('build_id'):
        raise ValueError(f'{build} is no product build: its manifest has no version and build')
    files = {'hr_service': (programs / 'hr_service').read_bytes(), 'base-image.bin': (pedal / 'base-image.bin').read_bytes(),
             'setup.sh': (ROOT / 'platform/rpi/setup/setup.sh').read_bytes().replace(b'\r\n', b'\n')}
    if not is_arm64(files['hr_service']):
        raise ValueError(f'{programs / "hr_service"} is no program for 64-bit ARM: it has to be built on a Raspberry Pi')
    files.update({name: (ROOT / path).read_bytes() for name, path in LICENCES.items()})
    for name in ('NOTICE.md', 'THIRD_PARTY_LICENSES.md'):
        raw = (editor.BASE / name).read_bytes()
        if hashlib.sha256(raw).hexdigest() != editor.INPUTS[name]:
            raise ValueError(f'The pinned editor file differs: {name}')
        files['ultrarig/' + name] = raw
    about = {'schema': 1, 'kind': 'hyperrig-rpi', 'version': product['version'], 'build': product['build_id'],
             'sha256': {name: hashlib.sha256(raw).hexdigest() for name, raw in sorted(files.items())}}
    files['package.json'] = (json.dumps(about, indent=2) + '\n').encode('utf-8')
    plain = io.BytesIO()
    with tarfile.open(fileobj=plain, mode='w', format=tarfile.USTAR_FORMAT) as tar:
        for name, raw in sorted(files.items()):
            info = tarfile.TarInfo(f'{FOLDER}/{name}')
            info.size, info.mode, info.mtime, info.uname, info.gname = len(raw), 0o755 if name in ('hr_service', 'setup.sh') else 0o644, 0, '', ''
            tar.addfile(info, io.BytesIO(raw))
    packed = io.BytesIO()
    with gzip.GzipFile(fileobj=packed, mode='wb', mtime=0, filename='') as z:
        z.write(plain.getvalue())
    return packed.getvalue(), about


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--programs', type=Path, required=True)
    parser.add_argument('--pedal', type=Path, required=True)
    parser.add_argument('--build', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        raw, about = package(args.programs, args.pedal, args.build)
    except (OSError, ValueError) as error:
        print(error)
        return 1
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(raw)
    print(json.dumps({'file': args.output.as_posix(), 'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest(), 'version': about['version'], 'build': about['build']}, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
