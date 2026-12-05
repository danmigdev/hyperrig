"""The audio objects of the TANK-MINI firmware with Bluetooth audio.

They are the SBC decoder of Bluedroid (`third_party/bluedroid-sbc`, as BTstack
v1.6.1 carries it, with one header changed in `firmware/mini_bt_audio/decoder`)
and HyperRig's own audio path (`firmware/mini_bt_audio`): the frame decoder
around it, the receiver of the phone's packets, the queue that matches the rate
and mixes the music with the guitar, and the owner that hands the samples to the
output. Each is compiled for the pi32v2 core with the JieLi toolchain.

    python tools/mini_bt_audio.py OUTPUT

writes the objects to OUTPUT and prints their SHA-256. The fixed-width constant
tables of the decoder's objects (`sbc.c` and `memory.c` included) lose their
"mergeable" flag, so that each table is placed whole where its object is placed
(tools/mini_sdk_objects.py).
"""
from __future__ import annotations

import hashlib
import io
import os
import shutil
import struct
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'tools'), str(ROOT)]

from elftools.elf.elffile import ELFFile  # noqa: E402

AUDIO = 'firmware/mini_bt_audio'
DECODER = 'third_party/bluedroid-sbc'
CLANG = 'tools/vendor/jieli-linux-toolchains-20260730.1/pi32v2/bin/clang'
TARGET = ['-target', 'pi32v2', '-mcpu=r3', '-std=c11', '-Os', '-ffreestanding', '-fno-builtin', '-fwrapv',
          '-fno-strict-aliasing', '-DUSE_PLATFORM_MEMMOVE', '-ffunction-sections', '-fdata-sections']
LARGE = ['-mllvm', '-pi32v2-large-program=true']
INCLUDES = ['-I', f'{AUDIO}/decoder', '-I', f'{DECODER}/srce', '-I', f'{DECODER}/include', '-I', '.',
            '-I', f'{AUDIO}/freestanding']
WARNINGS = ['-Wall', '-Wextra', '-Werror']
# HYPERRIG_PROBE=1 in the environment: a trial build that measures (firmware/ultrarig/mini/product/probe.c); never a release
PRODUCT = ['-DHYPERRIG_MINI_PRODUCT_AUDIO', *(['-DHYPERRIG_PROBE'] if os.environ.get('HYPERRIG_PROBE') == '1' else [])]

# name: (source, extra flags before the target flags, -fno-common, warnings)
DECODER_FILES = ['alloc', 'bitalloc-sbc', 'bitalloc', 'bitstream-decode', 'decoder-oina', 'decoder-private',
                 'decoder-sbc', 'dequant', 'framing-sbc', 'framing', 'oi_codec_version', 'synthesis-8-generated',
                 'synthesis-dct8', 'synthesis-sbc']
OBJECTS = {
    **{f'{i:02d}-{name}.o': (f'{DECODER}/srce/{name}.c', [], True, True) for i, name in enumerate(DECODER_FILES)},
    '14-sbc.o': (f'{AUDIO}/sbc.c', [], True, True),
    '15-memory.o': (f'{AUDIO}/memory.c', [], True, True),
    '16-pcm.o': (f'{AUDIO}/pcm.c', PRODUCT, True, True),
    '17-feed.o': (f'{AUDIO}/feed.c', PRODUCT, True, True),
    '18-media.o': (f'{AUDIO}/media.c', PRODUCT, True, True),
    '00-audio_owner.o': (f'{AUDIO}/audio_owner.c', PRODUCT, False, True),
    '01-audio_handoff.o': (f'{AUDIO}/audio_handoff.c', PRODUCT, False, True),
    '02-audio_output_hook.o': (f'{AUDIO}/audio_output_hook.c', PRODUCT, False, True),
    '25-state_probe.o': (f'{AUDIO}/state_probe.c', PRODUCT, False, False),
}
# Compiled for speed and not for size: the mixing, which runs in the audio interrupt for every half block of sound.
FAST = ('16-pcm.o',)
# The objects that go to the placer as its numbered SDK objects, in its order; the rest are linked as they are.
PLACED = [f'{i:02d}-{name}.o' for i, name in enumerate(DECODER_FILES)] + \
    ['14-sbc.o', '15-memory.o', '16-pcm.o', '17-feed.o', '18-media.o']
# The decoder's objects, whose constant tables are placed whole; the audio path's own keep the flag.
WHOLE = PLACED[:16]
SHF_MERGE, SHF_STRINGS = 0x10, 0x20


def argv(name: str, output: str) -> list[str]:
    source, extra, no_common, warnings = OBJECTS[name]
    target = ['-O2' if flag == '-Os' and name in FAST else flag for flag in TARGET]
    return [CLANG, *extra, *target, *(['-fno-common'] if no_common else []), *LARGE, *INCLUDES,
            *(WARNINGS if warnings else []), '-c', source, '-o', output]


def whole_tables(data: bytes) -> bytes:
    """The object with the mergeable flag cleared on its fixed-width constant sections (not on strings)."""
    elf = ELFFile(io.BytesIO(data))
    out = bytearray(data)
    relocated = {s['sh_info'] for s in elf.iter_sections() if s['sh_type'] in ('SHT_REL', 'SHT_RELA') and s.num_relocations()}
    for index, section in enumerate(elf.iter_sections()):
        flags = section['sh_flags']
        if not flags & 2 or not section['sh_size'] or not flags & SHF_MERGE or flags & SHF_STRINGS:
            continue
        if flags != 0x12 or section['sh_type'] != 'SHT_PROGBITS' or index in relocated or not section['sh_entsize'] \
                or section['sh_size'] % section['sh_entsize']:
            raise ValueError(f'{section.name}: not a fixed-width constant table')
        struct.pack_into('<I', out, elf['e_shoff'] + index * elf['e_shentsize'] + 8, flags & ~SHF_MERGE)
    return bytes(out)


def objects(toolchain=None) -> dict:
    """{name: bytes} of every audio object."""
    from build_hyperrig_mini_image import Toolchain
    toolchain = toolchain or Toolchain('Ubuntu')
    out = {}
    scratch = Path(tempfile.mkdtemp(prefix='mini-bt-audio-', dir=ROOT / 'build'))
    try:
        for name in OBJECTS:
            path = scratch / name
            toolchain.run(argv(name, path.relative_to(ROOT).as_posix()))
            raw = path.read_bytes()
            out[name] = whole_tables(raw) if name in WHOLE else raw
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    return out


def main(argv_=None) -> int:
    argv_ = sys.argv[1:] if argv_ is None else argv_
    if len(argv_) != 1:
        print(__doc__.strip())
        return 2
    output = Path(argv_[0])
    output.mkdir(parents=True, exist_ok=True)
    for name, data in objects().items():
        (output / name).write_bytes(data)
        print(name, hashlib.sha256(data).hexdigest())
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
