"""The stored RAM image behind the flash code: the builder's way out when two lengths of the stream give each other.

The stream is made with the flash before it as its dictionary, and that flash holds the stream's end, so a tree can swing between
two lengths for ever. The stored image cannot be filled up to the longer one (the start-up's decoder takes the length from the
header, wants the end mark and every byte consumed), so the builder moves it on by four bytes instead. This reads the sources; the
firmware checks start the image that comes out."""
from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUILDER = (ROOT / 'tools/build_mini_bt_image.py').read_text(encoding='utf-8')


class PackShift(unittest.TestCase):
    def test_the_linker_is_told_the_shift_and_the_script_places_the_stored_image_by_it(self):
        self.assertIn("f'--defsym=hyperrig_pack_shift=0x{PACK_SHIFT:x}'", BUILDER)
        script = (ROOT / 'firmware/ultrarig/bt/append.ld').read_text(encoding='utf-8')
        place = 'ALIGN(hyperrig_mini_append_end + hyperrig_pack_shift, 4)'
        self.assertIn(f'.packed {place} : AT({place})', script)             # where it runs from and where it is stored: the same
        self.assertEqual(script.count('hyperrig_pack_shift,'), 2)

    def test_every_build_starts_without_a_shift_and_says_the_one_it_took(self):
        self.assertIn('PACK_SHIFT, lengths = 0, []', BUILDER)
        self.assertIn('PACK_SHIFT, lengths = PACK_SHIFT + 4, []', BUILDER)     # whole words, and the count starts again
        self.assertIn("'shift_bytes': PACK_SHIFT", BUILDER)

    def test_a_shift_comes_only_when_two_lengths_came_twice_in_turn(self):
        rule = re.search(r'\n        if (len\(lengths\) >= 4 and [^\n]+):\n            PACK_SHIFT, lengths = PACK_SHIFT \+ 4, \[\]', BUILDER).group(1)

        def swings(lengths):
            return bool(eval(rule, {'__builtins__': {}, 'len': len, 'lengths': lengths}))       # the builder's own line

        self.assertTrue(swings([76585, 76555, 76585, 76555]))
        self.assertTrue(swings([70000, 76585, 76555, 76585, 76555]))
        for calm in ([], [76576], [76576, 76576], [76585, 76555, 76585], [76576] * 4, [1, 2, 3, 2], [1, 2, 2, 1], [1, 2, 3, 4]):
            self.assertFalse(swings(calm), calm)

    def test_the_start_up_takes_no_filled_stream(self):
        # Why the stored image is moved and not filled: the decoder wants the header's length, the end mark and every byte.
        boot = (ROOT / 'firmware/mini_bt_audio/unpack/boot_lzma.c').read_text(encoding='utf-8')
        self.assertRegex(boot, r'status == LZMA_STATUS_FINISHED_WITH_MARK &&\s+consumed == length')


if __name__ == '__main__':
    unittest.main()
