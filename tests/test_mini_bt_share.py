"""tools/mini_bt_share.py: a constant table cut out of an object, with what follows it moved back."""
import io
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'tools'), str(ROOT)]
import mini_bt_share as share  # noqa: E402

from elftools.elf.elffile import ELFFile  # noqa: E402


def assemble(text):
    from build_ultrarig_app import FormAssembler
    assembler = FormAssembler()
    assembler.assemble(text, 'tables.s')
    return assembler.finish()


TABLES = '''.section .flash,"ax",@progbits
.global code
code:
    r0 = second
    r1 = first
    rts
.section .rodata,"a",@progbits
.global first
first:
    .long 1,2,3,4
.size first, 16
.global second
second:
    .long 5,6
.size second, 8
'''


def view(data):
    image = ELFFile(io.BytesIO(data))
    table = image.get_section_by_name('.symtab')
    symbols = {s.name: (s['st_value'], s['st_size'], s['st_shndx']) for s in table.iter_symbols() if s.name}
    relocations = [(r['r_offset'], table.get_symbol(r['r_info_sym']).name, r['r_addend'])
                   for r in image.get_section_by_name('.rela.flash').iter_relocations()]
    return image.get_section_by_name('.rodata').data(), symbols, relocations


class Cut(unittest.TestCase):
    def test_the_table_goes_and_what_follows_moves_back(self):
        out, references = share.cut(assemble(TABLES), 'first')
        data, symbols, relocations = view(out)
        self.assertEqual(data, bytes([5, 0, 0, 0, 6, 0, 0, 0]))
        self.assertEqual(symbols['first'], (0, 0, 'SHN_UNDEF'))
        self.assertEqual(symbols['second'][0], 0)
        self.assertEqual(references, [('.rela.flash', 6, 5, 0)])
        self.assertEqual(relocations, [(0, 'second', 0), (6, 'first', 0)])

    def test_a_reference_that_crosses_the_table_is_refused_unless_named(self):
        crossing = TABLES.replace('    r0 = second\n', '    r0 = second - 4\n')
        with self.assertRaises(ValueError):
            share.cut(assemble(crossing), 'first')
        out, _ = share.cut(assemble(crossing), 'first', {('second', -4)})
        self.assertEqual(view(out)[2][0], (0, 'second', -4))

    def test_a_local_table_is_refused(self):
        with self.assertRaises(ValueError):
            share.cut(assemble(TABLES.replace('.global first\n', '')), 'first')


if __name__ == '__main__':
    unittest.main()
