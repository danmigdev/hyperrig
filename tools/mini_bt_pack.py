"""The RAM image of the TANK-MINI firmware with Bluetooth audio, stored compressed (method 4, LZMA).

The firmware with Bluetooth audio has more RAM code and data than DEFLATE leaves
room for. Its RAM image is stored as:

- a head of 20 bytes, as mini/product/unpack.c reads it (tag HRPK, method 4, the
  length of the image, the length of the stream, the CRC-32 of the image);
- the image after a filter that makes the pi32v2 code compress better: the
  32-bit targets of long calls and the 22-bit targets of short branches are
  made absolute, in place (as BCJ filters do for x86);
- that compressed as raw LZMA (lc 3, lp 1, pb 1, a 1 MiB dictionary) with the
  firmware's own flash bytes before the stream as a preset dictionary: the RAM
  code repeats much of what the flash holds.

The start-up decodes it in place from the flash (firmware/mini_bt_audio/unpack:
the LZMA SDK's decoder, changed to read that dictionary straight from the flash)
and undoes the filter before it checks the CRC.

The encoder is liblzma's, through ctypes, on the build's Linux (WSL on Windows):
the smallest of six encoder settings is kept, and every stream is decoded back
before it is used. No device is opened.

    python3 tools/mini_bt_pack.py encode FILTERED DICTIONARY STREAM [CHOICE]
"""
from __future__ import annotations

import json
import struct
import sys
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UNPACK = 'firmware/mini_bt_audio/unpack'
BIN = 'tools/vendor/jieli-linux-toolchains-20260730.1/pi32v2/bin/'
TAG, METHOD, HEAD = 0x4b505248, 4, 20
FLASH_BASE = 0x02000120
DECODER_SOURCES = ('boot_lzma', 'packed_boot', 'boot-decoder')
DECODER_FLAGS = ['-target', 'pi32v2', '-mcpu=r3', '-Oz', '-ffreestanding', '-fno-builtin', '-I.', '-DZ7_LZMA_SIZE_OPT',
                 '-ffunction-sections']
# (match finder, nice length, depth) of liblzma; None is preset 9 as it is.
SETTINGS = [None, (0x14, 273, 0), (0x14, 273, 36), (0x14, 273, 128), (0x14, 112, 0), (0x14, 128, 36)]


# ---- the filter and its inverse

def length(word):
    return 6 if word >> 8 == 0xff else 4 if word >= 0xe000 else 2


def transform(data: bytes, inverse: bool = False) -> bytes:
    """The image with the targets of long calls and of short branches made absolute (inverse: made relative again).

    The image is read as pi32v2 instructions from its start, each first half-word giving the length (2, 4 or 6
    bytes); the rest of the bytes stay where they are, so the filter keeps the length and every other byte."""
    out = bytearray(data)
    p, end, sign = 0, len(data), -1 if inverse else 1
    while p + 2 <= end:
        word, = struct.unpack_from('<H', data, p)
        n = length(word)
        if p + n > end:
            n = 2
        if n == 6 and word == 0xff80:                                  # call with a 32-bit target
            value, = struct.unpack_from('<I', data, p + 2)
            struct.pack_into('<I', out, p + 2, (value + sign * (p + 6)) & 0xffffffff)
        elif n == 4 and (word & 0xff80) == 0xea80:                     # branch with a 22-bit half-word target
            low, = struct.unpack_from('<H', data, p + 2)
            value = ((((word & 63) << 16) | low) + sign * ((p + 4) // 2)) & 0x3fffff
            struct.pack_into('<HH', out, p, (word & ~63) | (value >> 16), value & 0xffff)
        p += n
    return bytes(out)


def untransform(data: bytes) -> bytes:
    """transform's inverse, as the start-up does it: the lengths are those of the unchanged first half-words."""
    return transform(data, inverse=True)


def head(image: bytes, stream: bytes) -> bytes:
    return struct.pack('<IB3xIII', TAG, METHOD, len(image), len(stream), zlib.crc32(image))


# ---- liblzma (Linux)

def _liblzma():
    import ctypes as C
    import ctypes.util
    lib = C.CDLL(ctypes.util.find_library('lzma'))
    uint, size, ptr = C.c_uint32, C.c_size_t, C.c_void_p

    class Options(C.Structure):
        _fields_ = [('dict_size', uint), ('preset_dict', ptr), ('preset_dict_size', uint), ('lc', uint), ('lp', uint),
                    ('pb', uint), ('mode', uint), ('nice_len', uint), ('mf', uint), ('depth', uint), ('reserved', C.c_byte * 480)]

    class Filter(C.Structure):
        _fields_ = [('id', C.c_uint64), ('options', ptr)]
    lib.lzma_lzma_preset.argtypes = [C.POINTER(Options), uint]
    lib.lzma_lzma_preset.restype = C.c_ubyte
    lib.lzma_raw_buffer_encode.argtypes = [C.POINTER(Filter), ptr, ptr, size, ptr, C.POINTER(size), size]
    lib.lzma_raw_buffer_decode.argtypes = [C.POINTER(Filter), ptr, ptr, C.POINTER(size), size, ptr, C.POINTER(size), size]
    lib.lzma_version_string.restype = C.c_char_p
    return C, lib, Options, Filter, size


def encode_one(data: bytes, dictionary: bytes, setting) -> bytes:
    C, lib, Options, Filter, size = _liblzma()
    options = Options()
    if lib.lzma_lzma_preset(C.byref(options), 9):
        raise SystemExit('liblzma has no preset 9')
    options.dict_size, options.lc, options.lp, options.pb = 1 << 20, 3, 1, 1
    if setting is not None:
        options.mf, options.nice_len, options.depth = setting
    memory = C.create_string_buffer(dictionary)
    options.preset_dict, options.preset_dict_size = C.addressof(memory), len(dictionary)
    filters = (Filter * 2)(Filter(0x4000000000000001, C.addressof(options)), Filter(0xffffffffffffffff, None))
    result, end = C.create_string_buffer(len(data) * 2), size(0)
    if lib.lzma_raw_buffer_encode(filters, None, data, len(data), result, C.byref(end), len(result)):
        raise SystemExit('liblzma could not encode')
    decoded, used, made = C.create_string_buffer(len(data)), size(0), size(0)
    if lib.lzma_raw_buffer_decode(filters, None, result, C.byref(used), end.value, decoded, C.byref(made), len(data)) \
            or used.value != end.value or made.value != len(data) or decoded.raw != data:
        raise SystemExit('the stream does not decode back to the image')
    return result.raw[:end.value]


def encode(data: bytes, dictionary: bytes):
    """(the smallest stream, a record of the choice)."""
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=3) as pool:
        streams = list(pool.map(lambda s: encode_one(data, dictionary, s), SETTINGS))
    best = min(range(len(streams)), key=lambda i: len(streams[i]))
    _, lib, *_ = _liblzma()
    return streams[best], {'settings': SETTINGS, 'lengths': [len(s) for s in streams], 'chosen': best,
                           'liblzma': lib.lzma_version_string().decode('ascii')}


# ---- the decoder object and the stream's section

def decoder(toolchain, output: Path) -> Path:
    """firmware/mini_bt_audio/unpack compiled and linked into one relocatable object at output."""
    folder = ROOT / UNPACK
    up = '../' * len(Path(UNPACK).parts)
    scratch = output.parent / 'unpack-objects'
    scratch.mkdir(parents=True, exist_ok=True)
    there = up + scratch.relative_to(ROOT).as_posix()
    for name in DECODER_SOURCES:
        toolchain.run([up + BIN + 'clang', *DECODER_FLAGS, '-c', f'{name}.c', '-o', f'{there}/{name}.o'], cwd=folder)
    toolchain.run([up + BIN + 'ld', '-r', *(f'{there}/{name}.o' for name in ('boot_lzma', 'packed_boot', 'boot-decoder')),
                   '-o', up + output.relative_to(ROOT).as_posix()], cwd=folder)
    return output


def section(toolchain, link: Path, payload: bytes) -> str:
    """link/packed/ram.o: the section .packed holding the payload."""
    folder = link / 'packed'
    folder.mkdir(exist_ok=True)
    (folder / 'payload.bin').write_bytes(payload)
    (folder / 'payload.S').write_text('.section .packed,"a",@progbits\n.p2align 2\n.incbin "packed/payload.bin"\n', encoding='ascii')
    up = '../' * len(link.relative_to(ROOT).parts)
    toolchain.run([up + BIN + 'clang', '-target', 'pi32v2', '-mcpu=r3', '-c', 'packed/payload.S', '-o', 'packed/ram.o'], cwd=link)
    return 'packed/ram.o'


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) not in (4, 5) or argv[0] != 'encode':
        print(__doc__.strip())
        return 2
    stream, choice = encode(Path(argv[1]).read_bytes(), Path(argv[2]).read_bytes())
    Path(argv[3]).write_bytes(stream)
    if len(argv) == 5:
        Path(argv[4]).write_text(json.dumps(choice, indent=2) + '\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
