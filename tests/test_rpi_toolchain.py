"""What fetches the compiler for a Raspberry Pi (tools/rpi_toolchain.py), on files of the test's own: a Debian package's parts,
an archive's files with a link, and a file whose sum is not the one that is held to. Nothing is fetched: no network."""
from __future__ import annotations

import hashlib
import io
import lzma
import os
import stat
import sys
import tarfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import rpi_toolchain  # noqa: E402


def package(parts):
    """A Debian package: an `ar` archive of the parts, each (name, bytes)."""
    out = b'!<arch>\n'
    for name, body in parts:
        out += f'{name + "/":<16}{0:<12}{0:<6}{0:<6}{"100644":<8}{len(body):<10}`\n'.encode('ascii') + body + (b'\n' if len(body) & 1 else b'')
    return out


def archive(members):
    """A tar archive: (name, bytes) is a file, (name, None, target) a link."""
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode='w') as tar:
        for member in members:
            info = tarfile.TarInfo('./' + member[0])
            if member[1] is None:
                info.type, info.linkname = tarfile.SYMTYPE, member[2]
                tar.addfile(info)
            else:
                info.size = len(member[1])
                tar.addfile(info, io.BytesIO(member[1]))
    return raw.getvalue()


def test_the_parts_of_a_debian_package_are_found_whatever_their_length():
    parts = [('debian-binary', b'2.0\n'), ('control.tar.xz', b'odd'), ('data.tar.xz', b'even')]
    assert list(rpi_toolchain.members_of_deb(package(parts))) == parts
    with pytest.raises(rpi_toolchain.Refused):
        list(rpi_toolchain.members_of_deb(b'not a package'))
    with pytest.raises(rpi_toolchain.Refused):
        list(rpi_toolchain.members_of_deb(package(parts).replace(b'`\n', b'xx', 1)))


def test_an_archive_is_unpacked_with_its_links_as_copies_and_nothing_outside_the_folder(tmp_path):
    data = archive([('usr/lib/aarch64-linux-gnu/libasound.so', None, 'libasound.so.2'), ('usr/lib/aarch64-linux-gnu/libasound.so.2', None, 'libasound.so.2.0.0'),
                    ('usr/lib/aarch64-linux-gnu/libasound.so.2.0.0', b'the library'), ('usr/include/alsa/asoundlib.h', b'the header'), ('usr/share/doc/x', b'not wanted'),
                    ('../outside', b'no')])
    with tarfile.open(fileobj=io.BytesIO(data)) as tar:
        rpi_toolchain.unpack(tar, tmp_path / 'root', lambda n: n.startswith(('usr/include/', 'usr/lib/')))
    root = tmp_path / 'root'
    assert (root / 'usr/include/alsa/asoundlib.h').read_bytes() == b'the header'
    for name in ('libasound.so', 'libasound.so.2', 'libasound.so.2.0.0'):          # a link to a link, too
        assert (root / 'usr/lib/aarch64-linux-gnu' / name).read_bytes() == b'the library', name
    assert not (root / 'usr/share').exists() and not (tmp_path / 'outside').exists()


def test_a_file_with_another_sum_is_refused_and_not_kept(tmp_path):
    (tmp_path / 'thing').write_bytes(b'what was fetched')
    right = hashlib.sha256(b'what was fetched').hexdigest()
    path, found = rpi_toolchain.fetched(tmp_path, 'thing', 'https://example.invalid/thing', right)      # there and right: nothing is asked
    assert path == tmp_path / 'thing' and found == right
    with pytest.raises(rpi_toolchain.Refused):
        rpi_toolchain.fetched(tmp_path, 'thing', 'https://example.invalid/thing', '0' * 64)
    assert not (tmp_path / 'thing').exists()


def test_line_only_prints_the_compiler_even_on_first_setup(tmp_path, monkeypatch, capsys):
    payload = lzma.compress(archive([('compiler/zig', b'compiler')]))
    monkeypatch.setattr(rpi_toolchain, 'ZIG', ('compiler', 'https://example.invalid/zig', hashlib.sha256(payload).hexdigest()))
    monkeypatch.setattr(rpi_toolchain.urllib.request, 'urlopen', lambda *args, **kwargs: io.BytesIO(payload))
    monkeypatch.setattr(rpi_toolchain, 'PACKAGES', ())
    for name in ('usr/include/alsa/asoundlib.h', rpi_toolchain.LIBRARIES + '/libasound.so'):
        path = tmp_path / 'sysroot' / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b'fixture')
    assert rpi_toolchain.main([str(tmp_path), '--line']) == 0
    captured = capsys.readouterr()
    compiler = tmp_path / 'compiler/zig'
    if os.name == 'posix':
        assert compiler.stat().st_mode & stat.S_IXUSR
        compiler.chmod(0o644)  # Simulate a cache made by the older extractor.
    assert captured.out.splitlines() == [rpi_toolchain.toolchain(tmp_path)]
    if os.name == 'posix':
        assert compiler.stat().st_mode & stat.S_IXUSR
    assert 'fetching' in captured.err and 'unpacking' in captured.err


def test_what_is_fetched_is_held_to_a_sum_and_comes_from_its_publisher():
    assert len(rpi_toolchain.ZIG[2]) == 64 and rpi_toolchain.ZIG[1].startswith('https://ziglang.org/download/')
    assert rpi_toolchain.DEBIAN.startswith('https://deb.debian.org/debian/pool/')
    for name, _ in rpi_toolchain.PACKAGES:
        assert name.endswith('_arm64.deb') and len(rpi_toolchain.SUMS[name]) == 64, name
