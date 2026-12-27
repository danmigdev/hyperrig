"""What builds HyperRig's programs for a Raspberry Pi on another machine: a C compiler for the Pi's processor, and the sound
library's headers and binary to build against. Fetched once into a folder, checked against the sums below, and kept there.

    python -B tools/rpi_toolchain.py FOLDER          fetch (what is there and right is not fetched again), and say how to build
    python -B tools/rpi_toolchain.py FOLDER --line   only the words for make, when everything is there

Fetched:
- Zig, whose `zig cc` is a C compiler (clang) that carries the C library of the target itself, in any version asked for, and
  its own linker: nothing of the Pi's system is needed for the C library. For Linux on x86-64: on Windows it runs in WSL.
- From Debian 13 for arm64, the system of Raspberry Pi OS: libasound2-dev (the ALSA headers) and libasound2t64 (the library
  to link against). The program then uses the Pi's own copy of the library, as one built on the Pi does.

Each file is taken from its publisher over HTTPS and must have the SHA-256 that stands here; one that has another is refused
and removed. Nothing is installed into the machine's system, and nothing but these addresses is asked.

The words it gives stand in for the compiler of a build on the Pi:

    make -C platform/rpi OUT=... PEDAL=... ALSA=1 CC="..." pedal service

The C library asked for is glibc 2.36 (Debian 12 and later; Raspberry Pi OS of Debian 13 has 2.41)."""
from __future__ import annotations

import argparse
import hashlib
import io
import lzma
import os
import shutil
import stat
import sys
import tarfile
import urllib.request
from pathlib import Path

ZIG = ('zig-x86_64-linux-0.14.1', 'https://ziglang.org/download/0.14.1/zig-x86_64-linux-0.14.1.tar.xz',
       '24aeeec8af16c381934a6cd7d95c807a8cb2cf7df9fa40d359aa884195c4716c')
DEBIAN = 'https://deb.debian.org/debian/pool/main/a/alsa-lib/'
# the library before its headers: the headers' package has a link to the library's file
PACKAGES = (('libasound2t64_1.2.14-1+deb13u1_arm64.deb', None), ('libasound2-dev_1.2.14-1+deb13u1_arm64.deb', None))
TARGET = 'aarch64-linux-gnu.2.36'
LIBRARIES = 'usr/lib/aarch64-linux-gnu'


class Refused(Exception):
    pass


def linux(path):
    """The path as the Linux of this machine has it: WSL's on Windows."""
    path = Path(path).resolve()
    return path.as_posix() if os.name != 'nt' else f'/mnt/{path.drive[0].lower()}{path.as_posix()[2:]}'


def fetched(folder, name, url, sha256):
    """The file, from the folder when it is there and right, else from its publisher. sha256 None: the sum is only said."""
    path = folder / name
    if not path.is_file():
        print(f'fetching {url}', file=sys.stderr, flush=True)
        with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'hyperrig-build'}), timeout=120) as answer:
            data = answer.read()
        path.write_bytes(data)
    found = hashlib.sha256(path.read_bytes()).hexdigest()
    if sha256 is not None and found != sha256:
        path.unlink()
        raise Refused(f'{name} has the sum {found}, not {sha256}: it is not kept')
    return path, found


def members_of_deb(data):
    """The files of a Debian package: (name, bytes) of its `ar` archive."""
    if data[:8] != b'!<arch>\n':
        raise Refused('no Debian package')
    at = 8
    while at + 60 <= len(data):
        head = data[at:at + 60]
        name, size = head[:16].decode('ascii').strip().rstrip('/'), int(head[48:58].decode('ascii'))
        if head[58:60] != b'`\n':
            raise Refused('a Debian package with a damaged list')
        yield name, data[at + 60:at + 60 + size]
        at += 60 + size + (size & 1)


def unpack(archive, to, wanted=lambda name: True):
    """A tar archive's files into a folder. A link becomes a copy of what it leads to, since Windows may not make links."""
    links = []
    to.mkdir(parents=True, exist_ok=True)
    for member in archive:
        name = member.name.lstrip('./')
        target = (to / name).resolve()
        if not name or not wanted(name) or to.resolve() not in target.parents:
            continue
        if member.isdir():
            target.mkdir(parents=True, exist_ok=True)
        elif member.isfile():
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.extractfile(member) as source, open(target, 'wb') as out:
                shutil.copyfileobj(source, out)
        elif member.issym():
            links.append((target, (target.parent / member.linkname).resolve()))
    for _ in range(4):                                  # a link may lead to a link
        for target, leads in links:
            if leads.is_file() and not target.exists():
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(leads, target)


def toolchain(folder):
    """Everything fetched and unpacked; the words for make's CC."""
    folder = Path(folder)
    kept = folder / 'fetched'
    kept.mkdir(parents=True, exist_ok=True)
    name, url, sha256 = ZIG
    zig = folder / name
    if not (zig / 'zig').is_file():
        path, _ = fetched(kept, name + '.tar.xz', url, sha256)
        print(f'unpacking {name} (some thousands of files)', file=sys.stderr, flush=True)
        with tarfile.open(path, 'r:xz') as archive:
            unpack(archive, folder)
    root = folder / 'sysroot'
    for package, sha256 in PACKAGES:
        if (root / '.has' / package).is_file():
            continue
        path, found = fetched(kept, package, DEBIAN + package, SUMS.get(package, sha256))
        data = next((body for part, body in members_of_deb(path.read_bytes()) if part.startswith('data.tar')), None)
        if data is None:
            raise Refused(f'{package} has no files')
        with tarfile.open(fileobj=io.BytesIO(lzma.decompress(data) if data[:6] == b'\xfd7zXZ\x00' else data)) as archive:
            unpack(archive, root, lambda n: n.startswith(('usr/include/', LIBRARIES + '/libasound')))
        (root / '.has').mkdir(exist_ok=True)
        (root / '.has' / package).write_text(found + '\n', encoding='ascii')
    compiler = zig / 'zig'
    for needed in (compiler, root / 'usr/include/alsa/asoundlib.h', root / LIBRARIES / 'libasound.so'):
        if not needed.is_file():
            raise Refused(f'{needed} is not there')
    # unpack copies file contents only. Restore execution for Zig alone, including older caches.
    if os.name == 'posix' and not compiler.stat().st_mode & stat.S_IXUSR:
        compiler.chmod(compiler.stat().st_mode | stat.S_IXUSR)
    # -s: the programs without the compiler's notes for a debugger, which make them seven times as large
    return f'{linux(compiler)} cc -target {TARGET} -s -isystem {linux(root / "usr/include")} -L{linux(root / LIBRARIES)}'


# The sums of the Debian packages, as their first fetch (7 Dec 2026) had them: held to from then on.
SUMS = {
    'libasound2-dev_1.2.14-1+deb13u1_arm64.deb': 'fd28b8f24feac0a6f1d3e3181ea097741d3f291f95c193bffa179a28dca3b612',
    'libasound2t64_1.2.14-1+deb13u1_arm64.deb': '9c808d819ccddc37c793dd3186c2ecd858b2feb2474cebb883f70386e7890d39',
}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('folder', type=Path)
    parser.add_argument('--line', action='store_true')
    args = parser.parse_args(argv)
    try:
        words = toolchain(args.folder)
    except (Refused, OSError) as error:
        print(f'not ready: {error}', file=sys.stderr)
        return 1
    if args.line:
        print(words)
        return 0
    for package in SUMS:
        print(f'{package}: {(args.folder / "sysroot/.has" / package).read_text(encoding="ascii").strip()}')
    print('The compiler for a Raspberry Pi is ready. With its cache outside the sources (ZIG_GLOBAL_CACHE_DIR, ZIG_LOCAL_CACHE_DIR):')
    print(f'  make -C platform/rpi OUT=... PEDAL=... ALSA=1 CC="{words}" pedal service')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
