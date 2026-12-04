"""tools/mini_bt_app.py: the application tree of the firmware with Bluetooth audio and its exported symbols."""
import io
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'tools'), str(ROOT)]
import mini_bt_app as app  # noqa: E402

from elftools.elf.elffile import ELFFile  # noqa: E402

SMALL = '''.section .flash,"ax",@progbits
first:
    call second
    goto first
second:
    call third
    rts
third:
    rts
.section .data,"aw",@progbits
pointer:
    .long second
'''


def symbols(data):
    elf = ELFFile(io.BytesIO(data))
    table = elf.get_section_by_name('.symtab')
    return elf, table, {s.name: s['st_info']['bind'] for s in table.iter_symbols() if s.name}


def relocations(data):
    elf = ELFFile(io.BytesIO(data))
    result = []
    for section in elf.iter_sections():
        if section['sh_type'] in ('SHT_REL', 'SHT_RELA'):
            table = elf.get_section(section['sh_link'])
            result += [(section.name, r['r_offset'], r['r_info_type'], table.get_symbol(r['r_info_sym']).name)
                       for r in section.iter_relocations()]
    return sorted(result)


class Tree(unittest.TestCase):
    def test_exports_are_labels_of_the_tree(self):
        listed = app.exports()
        self.assertEqual(listed['ram'], [])
        self.assertEqual(len(listed['flash']), len(set(listed['flash'])))
        text = '\n'.join(p.read_text() for p in (app.TREE / 'flash').glob('*.s'))
        labels = set(re.findall(r'^([\w.$]+):', text, re.M))
        self.assertEqual(sorted(set(listed['flash']) - labels), [])

    def test_the_radio_exchange_has_its_own_section(self):
        text = (app.TREE / 'ram.s').read_text()
        self.assertEqual(text.count('.section .bss.bredr_exchange,"aw",@nobits\nL01c2030c:\n    .space 4196\n'
                                    '.section .bss,"aw",@nobits\nL01c21370:'), 1)

    def test_the_tree_is_complete_and_plain(self):
        for unit in app.UNITS:
            top = (app.TREE / f'{unit}.s').read_text()
            included = re.findall(r'^\s*\.include\s+"([^"]+)"', top, re.M)
            self.assertTrue(included)
            self.assertEqual([n for n in included if not (app.TREE / n).is_file()], [])
        for path in app.TREE.rglob('*.s'):
            self.assertNotIn(b'\r', path.read_bytes(), path.name)


class MakeGlobal(unittest.TestCase):
    def setUp(self):
        from build_ultrarig_app import FormAssembler
        assembler = FormAssembler()
        assembler.assemble(SMALL, 'small.s')
        self.raw = assembler.finish()

    def test_named_symbols_become_global_and_the_relocations_still_name_them(self):
        _, _, before = symbols(self.raw)
        self.assertEqual((before['second'], before['third']), ('STB_LOCAL', 'STB_LOCAL'))
        out = app.make_global(self.raw, ['second'])
        elf, table, after = symbols(out)
        self.assertEqual(after['second'], 'STB_GLOBAL')
        self.assertEqual(after['third'], 'STB_LOCAL')
        binds = [s['st_info']['bind'] for s in table.iter_symbols()]
        first = binds.index('STB_GLOBAL')
        self.assertEqual(table['sh_info'], first, 'sh_info is the first non-local symbol')
        self.assertTrue(all(b == 'STB_LOCAL' for b in binds[:first]))
        self.assertTrue(all(b != 'STB_LOCAL' for b in binds[first:]))
        self.assertEqual(relocations(out), relocations(self.raw))
        self.assertEqual(elf.get_section_by_name('.flash').data(), ELFFile(io.BytesIO(self.raw)).get_section_by_name('.flash').data())

    def test_nothing_named_changes_nothing(self):
        self.assertEqual(app.make_global(self.raw, []), self.raw)

    def test_an_unknown_name_is_refused(self):
        with self.assertRaises(ValueError):
            app.make_global(self.raw, ['nowhere'])


if __name__ == '__main__':
    unittest.main()
