"""The level of the application's chorus, flanger, phaser and tremolo (firmware/ultrarig/mini/product/modlevel.c) against what describes
it: its gains, its rows and its call in both trees of the application, the check and the page check's pedal. Without a build."""
from __future__ import annotations

import re
import sys
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
try:
    import websocket  # noqa: F401
except ImportError:                                     # websocket-client is needed only where a page is opened: not for the pedal's answers
    sys.modules['websocket'] = types.ModuleType('websocket')
import check_mini_dev_editor as page_check  # noqa: E402
import check_mini_modlevel as check  # noqa: E402

SOURCE = ROOT / 'firmware/ultrarig'
CODE = (SOURCE / 'mini/product/modlevel.c').read_text(encoding='ascii')
TREES = ('', 'bt/')
NAMES = ('chorus', 'flanger', 'phaser', 'tremolo')
ROW = '.if MINI_PRODUCT\n    .byte 0xf4,0xff,0x0c,0x00,0x00,0x00,0x00,0x00\n    .long L0203baad  ; "nivel_db"\n'


class Level(unittest.TestCase):
    def test_the_gains_are_the_decibels(self):
        gains = [int(x) for x in re.search(r'gain_of\[2 \* MOST \+ 1\] = \{([^}]+)\}', CODE).group(1).replace('\n', ' ').split(',') if x.strip()]
        self.assertEqual(gains, [round(10 ** (db / 20) * 65536) for db in range(-12, 13)])
        self.assertEqual(gains, check.GAINS)
        self.assertEqual(gains[12], 65536)

    def test_its_rows_and_its_ticks_are_the_checks(self):
        rows = [int(x) for x in re.search(r'row_of\[\] = \{([^}]+)\}', CODE).group(1).split(',')]
        self.assertEqual(rows, [check.FOUR[n][1] for n in NAMES])
        self.assertEqual([check.FOUR[n][0] for n in NAMES], [11, 12, 13, 14])
        self.assertEqual(int(re.search(r'enum \{ COST = (\d+) \};', CODE).group(1)), check.COST)
        self.assertIn('enum { BLOCKS = 16, BLOCK = 480, ON = 1, THERE = 2, PARAMETERS = 70, CHORUS = 11, FLANGER, PHASER, TREMOLO, MOST = 12 };', CODE)

    def test_both_trees_have_the_rows_under_the_option(self):
        """Each of the four has the level in the first row that had no name, and without the option the bytes are the zeros they were."""
        texts = []
        for tree in TREES:
            mixed = (SOURCE / tree / 'flash/0203343e_mixed.s').read_text(encoding='ascii')
            table = mixed[mixed.index('effect_parameter_metadata:'):mixed.index('read_only_strings_and_tables:')]
            self.assertEqual(table.count(ROW), 4, tree)
            notes = re.findall(r'; HyperRig MINI, product option: a level for the (\w+), -12 to 12 dB', table)
            self.assertEqual(tuple(notes), NAMES, tree)
            product = re.sub(r'(?s)\n\.else\n.*?\n\.endif', '', table.replace('\n.if MINI_PRODUCT', ''))
            plain = re.sub(r'(?s)\n\.if MINI_PRODUCT\n.*?\n\.else', '', table).replace('\n.endif', '')
            size = lambda text: sum(len(x.split(',')) for x in re.findall(r'\.byte ([0-9a-fx,]+)', text)) + 4 * len(re.findall(r'\.long ', text))  # noqa: E731
            self.assertEqual(size(product), size(plain), tree)
            self.assertEqual(size(plain), 40 * 84, tree)                  # forty kinds, seven rows of twelve bytes each
            texts.append(table)
        self.assertEqual(texts[0], texts[1])

    def test_both_trees_call_it_behind_the_blocks_last_sound(self):
        want = ('    call effect_processing_dispatch\n; HyperRig MINI, product option: the level of the chorus, the flanger, the phaser and the tremolo, on what the '
                'block gave, with the other\n; channel\'s samples for a block that was worked on two (mini/product/modlevel.c).\n.if MINI_PRODUCT\n    r0 = r13\n'
                '    r1 = r15\n    r2 = r14\n    r3 = [sp+64]\n    call hyperrig_modlevel_sound  ; @call.xl\n.endif\n    r1 = [sp+88]\n')
        for tree in TREES:
            text = (SOURCE / tree / 'ram/01c0deb6_effect_processing.s').read_text(encoding='ascii')
            self.assertEqual(text.count(want), 1, tree)
            self.assertEqual(text.count('hyperrig_modlevel_sound'), 1, tree)

    def test_the_page_checks_pedal_lists_them(self):
        lines = page_check.answers({'version': '1', 'build_id': '0123456789abcdef'})['FXT']
        for name in NAMES:
            kind, row = check.FOUR[name]
            at = next(k for k, x in enumerate(lines) if x.startswith(f'FXT {kind} {name} '))
            rows = [x for x in lines[at + 1:at + 9] if x.startswith('FXT  ')][:row + 1]
            self.assertEqual(rows[-1], f'FXT  {row} nivel_db -12..12 (0)', name)
            self.assertFalse(lines[at + row + 2].startswith('FXT  '), name)


if __name__ == '__main__':
    unittest.main()
