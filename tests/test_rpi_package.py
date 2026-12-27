"""The package of HyperRig for a Raspberry Pi (tools/package_rpi.py), made of stand-in files: what is in it, that the same inputs
give the same bytes, and what is refused. No Raspberry Pi, no network."""
from __future__ import annotations

import gzip
import hashlib
import io
import json
import struct
import sys
import tarfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import package_rpi  # noqa: E402


def program(machine):
    """The head of a 64-bit program for a machine, and something behind it."""
    return b'\x7fELF' + bytes([2, 1, 1, 0]) + bytes(8) + struct.pack('<HH', 3, machine) + bytes(40)


@pytest.fixture
def inputs(tmp_path, monkeypatch):
    for folder in ('programs', 'pedal', 'build', 'editor'):
        (tmp_path / folder).mkdir()
    monkeypatch.setattr(package_rpi.editor, 'BASE', tmp_path / 'editor')
    for name in ('NOTICE.md', 'THIRD_PARTY_LICENSES.md'):
        content = f'Upstream {name}'.encode()
        (tmp_path / 'editor' / name).write_bytes(content)
        monkeypatch.setitem(package_rpi.editor.INPUTS, name, hashlib.sha256(content).hexdigest())
    (tmp_path / 'programs/hr_service').write_bytes(program(package_rpi.ARM64))
    (tmp_path / 'pedal/base-image.bin').write_bytes(b'memory' * 100)
    (tmp_path / 'build/build-manifest.json').write_text(json.dumps({'product': {'version': '9.9.9', 'build_id': '0123456789abcdef'}}), encoding='utf-8')
    return tmp_path


def test_the_package_has_what_a_pi_needs_and_says_what_it_is(inputs):
    raw, about = package_rpi.package(inputs / 'programs', inputs / 'pedal', inputs / 'build')
    with tarfile.open(fileobj=io.BytesIO(raw), mode='r:gz') as tar:
        members = {m.name: m for m in tar.getmembers()}
        files = {name: tar.extractfile(m).read() for name, m in members.items()}
    expected = {'LICENSE.md', 'NOTICE.md', 'ac79-sdk-LICENSE.txt', 'btstack-LICENSE.txt', 'm-bootloader.md',
                'ultrarig/NOTICE.md', 'ultrarig/THIRD_PARTY_LICENSES.md', 'base-image.bin', 'hr_service', 'package.json', 'setup.sh'}
    assert set(members) == {f'hyperrig-rpi/{n}' for n in expected}
    assert members['hyperrig-rpi/hr_service'].mode == 0o755 and members['hyperrig-rpi/setup.sh'].mode == 0o755 and members['hyperrig-rpi/base-image.bin'].mode == 0o644
    said = json.loads(files['hyperrig-rpi/package.json'])
    assert said == about and said['kind'] == 'hyperrig-rpi' and said['version'] == '9.9.9' and said['build'] == '0123456789abcdef'
    assert set(said['sha256']) == expected - {'package.json'}
    for name, digest in said['sha256'].items():
        assert hashlib.sha256(files['hyperrig-rpi/' + name]).hexdigest() == digest, name
    # the script is the repository's, with line ends a Pi's shell takes; the licence and the notice are the application's, as they are
    assert files['hyperrig-rpi/setup.sh'] == (ROOT / 'platform/rpi/setup/setup.sh').read_bytes().replace(b'\r\n', b'\n') and b'\r' not in files['hyperrig-rpi/setup.sh']
    assert files['hyperrig-rpi/LICENSE.md'] == (ROOT / 'third_party/ultrarig/LICENSE.md').read_bytes()
    assert files['hyperrig-rpi/NOTICE.md'] == (ROOT / 'release/NOTICE.md').read_bytes()
    for name in ('NOTICE.md', 'THIRD_PARTY_LICENSES.md'):
        assert files['hyperrig-rpi/ultrarig/' + name] == (inputs / 'editor' / name).read_bytes()
    for step in (b'prepare)', b'service)', b'key)', b'remove)'):          # what the desktop program's install asks of the script
        assert step in files['hyperrig-rpi/setup.sh'], step


def test_the_same_inputs_give_the_same_bytes(inputs):
    first, _ = package_rpi.package(inputs / 'programs', inputs / 'pedal', inputs / 'build')
    second, _ = package_rpi.package(inputs / 'programs', inputs / 'pedal', inputs / 'build')
    assert first == second
    assert gzip.decompress(first)[:len('hyperrig-rpi/')] == b'hyperrig-rpi/'


def test_changed_upstream_notice_is_refused(inputs):
    (inputs / 'editor/NOTICE.md').write_bytes(b'changed')
    with pytest.raises(ValueError, match='pinned editor file differs'):
        package_rpi.package(inputs / 'programs', inputs / 'pedal', inputs / 'build')


def test_a_program_that_is_not_a_pis_is_refused(inputs):
    (inputs / 'programs/hr_service').write_bytes(program(62))             # a PC's
    with pytest.raises(ValueError, match='64-bit ARM'):
        package_rpi.package(inputs / 'programs', inputs / 'pedal', inputs / 'build')
    (inputs / 'programs/hr_service').write_bytes(b'#!/bin/sh\n')
    with pytest.raises(ValueError, match='64-bit ARM'):
        package_rpi.package(inputs / 'programs', inputs / 'pedal', inputs / 'build')


def test_a_build_without_a_version_is_refused(inputs):
    (inputs / 'build/build-manifest.json').write_text(json.dumps({'product': None}), encoding='utf-8')
    with pytest.raises(ValueError, match='no product build'):
        package_rpi.package(inputs / 'programs', inputs / 'pedal', inputs / 'build')
    assert package_rpi.main(['--programs', str(inputs / 'programs'), '--pedal', str(inputs / 'pedal'), '--build', str(inputs / 'build'), '--output', str(inputs / 'out.tar.gz')]) == 1
    assert not (inputs / 'out.tar.gz').exists()
