"""tools/mini_bt_pack.py: the filter of call and branch targets, its inverse, and the stream's head."""
import random
import struct
import sys
import unittest
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'tools'), str(ROOT)]
import mini_bt_pack as pack  # noqa: E402


class Filter(unittest.TestCase):
    def test_a_call_and_a_branch_become_absolute(self):
        code = struct.pack('<H', 0x0001) + struct.pack('<HI', 0xff80, 0x100) + struct.pack('<HH', 0xea80, 0x0010)
        out = pack.transform(code)
        self.assertEqual(out[:2], code[:2])
        self.assertEqual(struct.unpack_from('<HI', out, 2), (0xff80, 0x100 + 2 + 6))
        word, low = struct.unpack_from('<HH', out, 8)
        self.assertEqual((word & 63) << 16 | low, 0x10 + (8 + 4) // 2)
        self.assertEqual(pack.untransform(out), code)

    def test_the_inverse_gives_any_image_back(self):
        rng = random.Random(110)
        for size in (0, 1, 2, 3, 5, 6, 7, 4097):
            data = bytes(rng.randrange(256) for _ in range(size))
            out = pack.transform(data)
            self.assertEqual(len(out), size)
            self.assertEqual(pack.untransform(out), data, size)

    def test_the_head(self):
        image, stream = b'image', b'xyz'
        self.assertEqual(pack.head(image, stream), struct.pack('<IB3xIII', 0x4b505248, 4, 5, 3, zlib.crc32(image)))
        self.assertEqual(len(pack.head(image, stream)), pack.HEAD)


class Decoder(unittest.TestCase):
    def test_its_sources_are_here(self):
        for name in pack.DECODER_SOURCES:
            self.assertTrue((ROOT / pack.UNPACK / f'{name}.c').is_file(), name)
        text = (ROOT / pack.UNPACK / 'boot-decoder.c').read_text()
        self.assertIn('boot_previous', text)
        self.assertNotIn('SRes LzmaDec_DecodeToBuf(', text)


if __name__ == '__main__':
    unittest.main()
