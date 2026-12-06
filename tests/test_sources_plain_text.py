"""The maintained sources are plain text: no control character but the tab and the line end.

A pattern such as a word boundary, written through a shell that takes the backslash, arrives in the file as a backspace character:
the file still loads and the pattern never matches. This looks for such characters where they were found once and where they
would do the same harm."""
from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLACES = (('app/mini', '*.js'), ('app/mini', '*.css'), ('app/installer', '*.js'), ('tools', '*.py'), ('tests', '*.py'),
          ('firmware/ultrarig/mini/product', '*.c'), ('firmware/ultrarig/mini/product', '*.h'), ('firmware/mini_bt_audio', '*.c'),
          ('firmware/mini_bt_audio', '*.h'), ('docs', '*.md'), ('docs/guide', '*.md'), ('docs/guide/assets', '*.js'), ('.github/workflows', '*.yml'))
ALLOWED = {9, 10, 13}


class PlainText(unittest.TestCase):
    def test_no_control_character_in_a_maintained_source(self):
        found, files = [], 0
        for folder, pattern in PLACES:
            for path in sorted((ROOT / folder).glob(pattern)):
                files += 1
                for number, line in enumerate(path.read_bytes().split(bytes([10])), 1):
                    odd = sorted({byte for byte in line if (byte < 32 and byte not in ALLOWED) or byte == 127})
                    if odd:
                        found.append(f'{path.relative_to(ROOT).as_posix()}:{number} {[hex(byte) for byte in odd]}')
        self.assertGreater(files, 100)
        self.assertEqual(found, [])


if __name__ == '__main__':
    unittest.main()
