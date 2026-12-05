"""The application objects of the TANK-MINI firmware with Bluetooth audio.

The application of that firmware is its own assembly tree, `firmware/ultrarig/bt`
(`flash.s` with `flash/`, `ram.s` with `ram/`), beside the tree of the other
targets. This module assembles it for the MINI product and makes global the
application symbols that the Bluetooth parts and the product code call.

    python tools/mini_bt_app.py OUTPUT

writes `flash.o` and `ram.o` to OUTPUT and prints their SHA-256. No device is
opened.
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TREE = ROOT / 'firmware/ultrarig/bt'
EXPORTS = TREE / 'exports.json'
sys.path[:0] = [str(ROOT / 'tools'), str(ROOT)]

from elftools.elf.elffile import ELFFile  # noqa: E402
from elftools.elf.relocation import RelocationSection  # noqa: E402

UNITS = ('flash', 'ram')


def assemble(unit: str, tree: Path = TREE) -> bytes:
    """One unit of the tree as a relocatable object, for the MINI product."""
    import build_ultrarig_app
    if unit not in UNITS:
        raise ValueError(f'unknown unit {unit}')
    probe = ('HYPERRIG_PROBE',) if os.environ.get('HYPERRIG_PROBE') == '1' else ()     # a trial build that measures
    return build_ultrarig_app.assemble(tree / f'{unit}.s', target='mini', options=('MINI_PRODUCT', *probe))


def make_global(data: bytes, names) -> bytes:
    """The object with the named symbols bound global.

    ELF wants the local symbols first: the table is reordered with every
    local symbol that stays local ahead of the rest, keeping their order, and
    the relocations are renumbered to match.
    """
    names = set(names)
    out = bytearray(data)
    elf = ELFFile(io.BytesIO(data))
    if not (elf.little_endian and elf.elfclass == 32 and elf['e_type'] == 'ET_REL'):
        raise ValueError('not a 32-bit little-endian relocatable object')
    table = elf.get_section_by_name('.symtab')
    index = elf.get_section_index('.symtab')
    entries = list(table.iter_symbols())
    known = {e.name for e in entries}
    missing = sorted(names - known)
    if missing:
        raise ValueError('no such symbols: ' + ', '.join(missing))
    order = sorted(range(len(entries)),
                   key=lambda i: entries[i]['st_info']['bind'] != 'STB_LOCAL' or entries[i].name in names)
    renumber = {old: new for new, old in enumerate(order)}
    original = table.data()
    size = table['sh_entsize']
    locals_ = 0
    for new, old in enumerate(order):
        symbol = bytearray(original[size * old:size * (old + 1)])
        if entries[old].name in names:
            symbol[12] = 0x10 | (symbol[12] & 0x0F)
        if not symbol[12] >> 4:
            locals_ += 1
        out[table['sh_offset'] + size * new:table['sh_offset'] + size * (new + 1)] = symbol
    # sh_info of a symbol table is the index of its first non-local symbol
    struct.pack_into('<I', out, elf['e_shoff'] + elf['e_shentsize'] * index + 28, locals_)
    for section in elf.iter_sections():
        if section['sh_link'] != index or section['sh_type'] not in ('SHT_REL', 'SHT_RELA'):
            continue
        assert isinstance(section, RelocationSection)
        for i, r in enumerate(section.iter_relocations()):
            struct.pack_into('<I', out, section['sh_offset'] + i * section['sh_entsize'] + 4,
                             renumber[r['r_info_sym']] << 8 | r['r_info_type'])
    return bytes(out)


def exports(path: Path = EXPORTS) -> dict:
    record = json.loads(path.read_bytes())
    if set(record) != set(UNITS) or not all(isinstance(v, list) for v in record.values()):
        raise ValueError(f'{path}: expected lists for {UNITS}')
    return record


def objects(tree: Path = TREE, listed: Path = EXPORTS) -> dict:
    """{'flash.o': bytes, 'ram.o': bytes} of the tree."""
    names = exports(listed)
    result = {}
    for unit in UNITS:
        raw = assemble(unit, tree)
        result[unit + '.o'] = make_global(raw, names[unit]) if names[unit] else raw
    return result


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1:
        print(__doc__.strip())
        return 2
    output = Path(argv[0])
    output.mkdir(parents=True, exist_ok=True)
    for name, data in objects().items():
        (output / name).write_bytes(data)
        print(name, hashlib.sha256(data).hexdigest())
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
