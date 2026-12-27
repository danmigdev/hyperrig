"""Make a deterministic local Pi3 diagnostic/source TAR. No network or device IO."""
from __future__ import annotations
import hashlib
import io
import json
from pathlib import Path
import tarfile

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/'build/mini-rpi'
PREFIX = 'hyperrig-pi3-readonly'
FROZEN_REPORT = 'research/mini-usbkey-rpi3.json'
FILES = (
    'docs/MINI_RPI_DIAGNOSTIC.md', 'docs/MINI_USBKEY_RPI3.md', FROZEN_REPORT,
    'tools/package_mini_rpi.py', 'tools/usbkey_rpi3/diagnose.sh',
    'tools/usbkey_rpi3/diagnose_gpio.py', 'tools/usbkey_rpi3/test_diagnose.py',
    'tools/usbkey_rpi3/usbkey.c', 'tools/usbkey_rpi3/test_usbkey.c',
)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def package_bytes():
    frozen_bytes = (ROOT/FROZEN_REPORT).read_bytes()
    frozen = json.loads(frozen_bytes)
    for path, expected in frozen['source_files'].items():
        if sha((ROOT/path).read_bytes()) != expected:
            raise ValueError('Frozen USBKEY v1 source mismatch: '+path)
    content = {path: (ROOT/path).read_bytes() for path in FILES}
    content['README.md'] = content['docs/MINI_RPI_DIAGNOSTIC.md'].replace(
        b'](MINI_USBKEY_RPI3.md)', b'](docs/MINI_USBKEY_RPI3.md)')
    entries = [{'path': p, 'bytes': len(b), 'sha256': sha(b),
                'mode': '0755' if p.endswith('diagnose.sh') else '0644'}
               for p, b in sorted(content.items())]
    manifest = {
        'schema': 1, 'name': PREFIX, 'files': entries,
        'user_constraint': 'Preserve the existing OS and MIDI-hub installation on the user Raspberry Pi 3.',
        'frozen_usbkey_v1_report_sha256': sha(frozen_bytes),
        'diagnostic': {'normal_user': True, 'network': False, 'configuration_writes': False,
                       'gpio_line_requests': False, 'serial_or_credentials_collection': False,
                       'optional_dependencies': ['C compiler', 'Python 3 stdlib']},
        'GPIO_execution': 'Separate manual USBKEY --execute after diagnosis and wiring review; never automatic.',
        'hardware_validated': False,
        'archive': {'format': 'uncompressed POSIX USTAR', 'mtime': 0, 'uid': 0, 'gid': 0,
                    'uname': '', 'gname': '', 'path_order': 'lexicographic'},
    }
    content['PACKAGE.json'] = (json.dumps(manifest, indent=2, sort_keys=True)+'\n').encode()
    stream = io.BytesIO()
    with tarfile.open(fileobj=stream, mode='w', format=tarfile.USTAR_FORMAT) as archive:
        for path, raw in sorted(content.items()):
            item = tarfile.TarInfo(PREFIX+'/'+path)
            item.size, item.mtime, item.uid, item.gid = len(raw), 0, 0, 0
            item.uname = item.gname = ''
            item.mode = 0o755 if path.endswith('diagnose.sh') else 0o644
            archive.addfile(item, io.BytesIO(raw))
    return stream.getvalue(), manifest


def validate_archive(raw, manifest):
    with tarfile.open(fileobj=io.BytesIO(raw), mode='r:') as archive:
        members = archive.getmembers()
        names = [m.name for m in members]
        expected = [PREFIX+'/'+e['path'] for e in manifest['files']]+[PREFIX+'/PACKAGE.json']
        if names != sorted(expected) or len(names) != len(set(names)):
            raise ValueError('Unexpected archive paths')
        for member in members:
            if not member.isfile() or member.mtime or member.uid or member.gid or member.uname or member.gname:
                raise ValueError('Unexpected TAR metadata')
        for entry in manifest['files']:
            member = archive.getmember(PREFIX+'/'+entry['path'])
            data = archive.extractfile(member).read()
            if len(data) != entry['bytes'] or sha(data) != entry['sha256'] or member.mode != int(entry['mode'], 8):
                raise ValueError('Archive member mismatch: '+entry['path'])
        if json.loads(archive.extractfile(PREFIX+'/PACKAGE.json').read()) != manifest:
            raise ValueError('Embedded manifest mismatch')


def main():
    raw, manifest = package_bytes()
    again, _ = package_bytes()
    if raw != again:
        raise ValueError('Archive is not reproducible')
    validate_archive(raw, manifest)
    OUT.mkdir(parents=True, exist_ok=True)
    destination = OUT/(PREFIX+'.tar')
    destination.write_bytes(raw)
    report = {
        'schema': 1, 'archive': destination.relative_to(ROOT).as_posix(), 'bytes': len(raw),
        'sha256': sha(raw), 'repeated_composition_identical': True, 'member_validation_passed': True,
        'packager_sha256': sha(Path(__file__).read_bytes()),
        'frozen_usbkey_v1_report_sha256': manifest['frozen_usbkey_v1_report_sha256'],
        'files': manifest['files'], 'device_access': False, 'network_access': False,
        'Raspberry_Pi_execution_verified': False,
        'test_command': 'python3 -B tools/usbkey_rpi3/test_diagnose.py',
        'user_constraint': manifest['user_constraint'],
    }
    (ROOT/'research/mini-rpi-package.json').write_text(json.dumps(report, indent=2)+'\n', encoding='utf-8', newline='\n')
    print(json.dumps({k: report[k] for k in ('archive', 'bytes', 'sha256', 'repeated_composition_identical')}))


if __name__ == '__main__':
    main()
