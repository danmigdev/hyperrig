"""Small decoder vectors on pi32v2; the product's actual startup is checked separately by check_mini_packed.py."""
from __future__ import annotations

import os
import random
import struct
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools'), str(ROOT / 'upstream/pi32v2-isa')]
from build_hyperrig_mini_image import C_FLAGS, PACK_HEAD, PACK_TAG, TOOLCHAIN, Toolchain, pack_ram  # noqa: E402
from check_mini_packed import Quiet, RAM  # noqa: E402
from pi32v2isa.ld import link, parse_args  # noqa: E402
import mini_sim as sim  # noqa: E402

PACKED, OUTPUT, STACK = 0x02010000, 0x01C00010, 0x01C7F000


def stream(raw, data, method=1):
    return struct.pack('<IB3xIII', PACK_TAG, method, len(raw), len(data), zlib.crc32(raw)) + data


class Bounded(sim.Memory):
    active = False

    def read(self, address, size):
        if self.active and address >= PACKED and address + size > self.packed_end:
            raise AssertionError('decoder read beyond the linked stream')
        return super().read(address, size)

    def write(self, address, data):
        if self.active:
            # The simulator batches byte stores into whole-word writes; untouched neighbouring bytes are not stores.
            for i, value in enumerate(data):
                at = address + i
                if not (OUTPUT <= at < self.output_end or STACK - 8192 <= at < STACK):
                    if super().read(at, 1)[0] != value:
                        raise AssertionError('decoder wrote outside its destination or stack')
        super().write(address, data)


class PackedStartupMemory(unittest.TestCase):
    def test_partial_boundary_word_preserves_neighbouring_bytes(self):
        memory = Quiet()
        memory.ram_end = RAM + 1
        memory.stack = STACK
        memory.write(RAM, b"ABCD")
        memory.unpacking = True
        memory.write(RAM, b"ZBCD")
        self.assertEqual(memory.read(RAM, 4), b"ZBCD")
        with self.assertRaises(AssertionError):
            memory.write(RAM, b"ZXCD")
        with self.assertRaises(AssertionError):
            memory.write(RAM + 1, b"B")
        self.assertEqual(memory.read(RAM, 4), b"ZBCD")


class Decoder(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not (ROOT / TOOLCHAIN).is_dir():
            raise unittest.SkipTest('the pinned pi32v2 compiler is not available')
        (ROOT / 'build').mkdir(exist_ok=True)
        cls.directory = tempfile.TemporaryDirectory(prefix='test-packed-', dir=ROOT / 'build')
        cls.addClassCleanup(cls.directory.cleanup)
        cls.out = Path(cls.directory.name)
        cls.script = cls.out / 'decoder.ld'
        cls.script.write_text('SECTIONS { .text 0x02000120 : { *(.text .text.*) *(.rodata .rodata.*) }\n'
                              ' /DISCARD/ : { *(.comment) *(.note*) } }\n', encoding='ascii')
        cls.object = cls.out / 'unpack.o'
        Toolchain('Ubuntu').run([TOOLCHAIN + 'clang', '-target', 'pi32v2', '-mcpu=r3', *C_FLAGS, '-c',
                                'firmware/ultrarig/mini/product/unpack.c', '-o', cls.object.relative_to(ROOT).as_posix()])

    def decode(self, packed, size):
        here = Path.cwd()
        os.chdir(self.out)
        try:
            linker, elf = link(parse_args(['-T', 'decoder.ld', 'unpack.o', f'--defsym=hyperrig_ram_packed={PACKED}',
                                           f'--defsym=hyperrig_ram_packed_end={PACKED + len(packed)}', '-o', 'decoder.elf']))
        finally:
            os.chdir(here)
        self.assertIsNotNone(elf, linker.errors)
        cpu = sim.CPU()
        cpu.mem = Bounded()
        where = cpu.load_elf(elf)
        cpu.mem.write(PACKED, packed)
        cpu.mem.write(OUTPUT - 16, bytes([0xA5]) * (size + 32))
        cpu.mem.packed_end, cpu.mem.output_end = PACKED + len(packed), OUTPUT + size
        cpu.mem.active = True
        cpu.sp = STACK
        result, _ = cpu.call(where['hyperrig_unpack_ram'], [OUTPUT, size], limit=2_000_000)
        self.assertEqual(cpu.mem.read(OUTPUT - 16, 16), bytes([0xA5]) * 16)
        self.assertEqual(cpu.mem.read(OUTPUT + size, 16), bytes([0xA5]) * 16)
        return result, cpu.mem.read(OUTPUT, size)

    def test_deflate_stored_fixed_and_dynamic_blocks(self):
        rng = random.Random(1130)
        raw = bytes(rng.randrange(16) for _ in range(1024))
        for level, strategy, block in ((0, zlib.Z_DEFAULT_STRATEGY, 0), (9, zlib.Z_FIXED, 1), (9, zlib.Z_HUFFMAN_ONLY, 2)):
            with self.subTest(block=block):
                z = zlib.compressobj(level, zlib.DEFLATED, -15, 9, strategy)
                data = z.compress(raw) + z.flush()
                self.assertEqual((data[0] >> 1) & 3, block)
                self.assertEqual(self.decode(stream(raw, data), len(raw)), (0, raw))

    def test_builder_streams_include_empty_random_and_overlapping_matches(self):
        rng = random.Random(1130)
        for method in ('deflate', 'lzss'):
            for raw in (b'', b'x', b'A' * 513, bytes(range(256)) * 2, rng.randbytes(257)):
                with self.subTest(method=method, size=len(raw)):
                    self.assertEqual(self.decode(pack_ram(raw, method), len(raw)), (0, raw))

    def test_all_header_fields_are_checked_against_trusted_bounds(self):
        raw = b'abcd' * 16
        good = pack_ram(raw, 'deflate')
        for at in range(PACK_HEAD):
            with self.subTest(offset=at):
                bad = bytearray(good)
                bad[at] ^= 0x80
                self.assertNotEqual(self.decode(bytes(bad), len(raw))[0], 0)
        for length in (0, 1, 0xFFFFFFFF):
            bad = bytearray(good)
            struct.pack_into('<I', bad, 12, length)
            self.assertNotEqual(self.decode(bytes(bad), len(raw))[0], 0)
        self.assertNotEqual(self.decode(good, len(raw) - 1)[0], 0)
        for size in (0, 4, PACK_HEAD - 1):
            self.assertNotEqual(self.decode(good[:size], len(raw))[0], 0)

    def test_truncation_and_trailing_bytes_are_refused(self):
        raw = b'abcdef' * 12
        for method in ('deflate', 'lzss'):
            good = pack_ram(raw, method)
            for cut in range(1, len(good) - PACK_HEAD):
                bad = bytearray(good[:-cut])
                struct.pack_into('<I', bad, 12, len(bad) - PACK_HEAD)
                self.assertNotEqual(self.decode(bytes(bad), len(raw))[0], 0)
            bad = bytearray(good + b'\0')
            struct.pack_into('<I', bad, 12, len(bad) - PACK_HEAD)
            self.assertNotEqual(self.decode(bytes(bad), len(raw))[0], 0)

    def test_invalid_blocks_and_matches_cannot_escape_the_output(self):
        # Reserved DEFLATE block, bad stored-block complement, oversized stored block, and LZSS backreference before byte zero.
        for packed, size in ((stream(b'x', b'\x07'), 1), (stream(b'x', b'\x01\x01\x00\x00\x00x'), 1),
                             (stream(b'x', b'\x01\x02\x00\xfd\xffxy'), 1), (stream(b'xxx', b'\0\0\0', 2), 3)):
            self.assertNotEqual(self.decode(packed, size)[0], 0)
        good = pack_ram(b'a' * 64, 'deflate')
        for at in range(PACK_HEAD, len(good)):
            bad = bytearray(good)
            bad[at] ^= 1
            result, raw = self.decode(bytes(bad), 64)
            self.assertTrue(result != 0 or raw == b'a' * 64)


if __name__ == '__main__':
    unittest.main()
