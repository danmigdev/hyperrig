"""Constant tables that the Bluetooth parts and the application of the TANK-MINI firmware both carry, kept once.

Three tables are byte for byte in two objects of the firmware with Bluetooth
audio. Each is cut out of one object, whose references then name the other copy
through an alias in the link script:

- the SHA-256 round constants `k` of the Bluetooth parts: the application's own
  table `L02035124` is kept (`k = L02035124;`);
- the CRC16 table `crc16_table` of the Bluetooth parts: the application's
  `L0204c008` is kept (`crc16_table = ADDR(.flash) + offset`);
- the attribute table of the editor's BLE service, `hyperrig_att_table` of
  `ble_midi.o`: the Bluetooth parts' `hr_bt_app_att_table` is kept, moved one
  byte forward into the padding after it so that it is word-aligned for both
  (`hyperrig_att_table = hr_bt_app_att_table;`).

Cutting a table moves what follows it in its section back by its size, with the
symbols and relocations that point there; a reference into the cut table must
name the table itself. No device is opened.
"""
from __future__ import annotations

import io
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'tools'), str(ROOT)]

from elftools.elf.elffile import ELFFile  # noqa: E402
from elftools.elf.relocation import RelocationSection  # noqa: E402

from mini_bt_app import make_global  # noqa: E402

SHA_TABLE, SHA_APP = 'k', 'L02035124'
CRC_TABLE, CRC_APP = 'crc16_table', 'L0204c008'
ATT_RUNTIME, ATT_BLE = 'hr_bt_app_att_table', 'hyperrig_att_table'
ATT_BYTES = 342
# The SDK's L2CAP signalling builders index format[cmd - 1]: the compiler loads the
# table that follows the CRC table at -4. That reference moves with its table.
INDEXED = {('l2cap_signaling_commands_format', -4)}


def require(ok, message):
    if not ok:
        raise ValueError('shared tables: ' + message)


def elf(data):
    return ELFFile(io.BytesIO(data))


def symbol(image, name):
    found = image.get_section_by_name('.symtab').get_symbol_by_name(name) or []
    require(len(found) == 1, f'{name} is not defined once')
    return found[0]


def payload(data, name, size):
    image = elf(data)
    item = symbol(image, name)
    section = image.get_section(item['st_shndx'])
    require(not section['sh_flags'] & 1, f'{name} is not read-only')
    at = item['st_value'] - section['sh_addr']
    return section.data()[at:at + size]


def relocation_sections(image):
    return [s for s in image.iter_sections() if isinstance(s, RelocationSection)]


def cut(data: bytes, target: str, indexed=frozenset()):
    """(data without the table, its references that are not debugging information).

    The table becomes an undefined global of the same name."""
    out = bytearray(data)
    image = elf(data)
    table = image.get_section_by_name('.symtab')
    items = list(table.iter_symbols())
    victim = symbol(image, target)
    index = victim['st_shndx']
    section = image.get_section(index)
    start, size = victim['st_value'], victim['st_size']
    end = start + size
    require(victim['st_info']['bind'] == 'STB_GLOBAL' and not section['sh_flags'] & 1 and size,
            f'{target} is not a global read-only table')
    references = []
    for rel in relocation_sections(image):
        for i, r in enumerate(rel.iter_relocations()):
            where = rel['sh_offset'] + i * rel['sh_entsize']
            location = r['r_offset']
            if rel['sh_info'] == index:
                require(not start <= location < end, f'a relocation inside {target}')
                if location >= end:
                    struct.pack_into('<I', out, where, location - size)
            owner = items[r['r_info_sym']]
            if owner['st_shndx'] != index:
                continue
            require(r.is_RELA(), 'relocations without addends')
            addend = r['r_addend']
            if owner.name == target:
                require(0 <= addend < size, f'a reference past {target}')
                if '.debug' not in rel.name:
                    references.append((rel.name, location, r['r_info_type'], addend))
            elif owner['st_info']['type'] == 'STT_SECTION':
                require(not start <= addend < end, f'a section reference into {target}')
                if addend >= end:
                    struct.pack_into('<i', out, where + 8, addend - size)
            elif (owner.name, addend) not in indexed:
                old, to = owner['st_value'], owner['st_value'] + addend
                require(not start <= to < end and (old >= end) == (to >= end), f'{owner.name}{addend:+d} crosses {target}')
            else:
                require(owner['st_value'] == end, f'{owner.name} does not follow {target}')
    for i, entry in enumerate(items):
        if entry['st_shndx'] != index:
            continue
        at = table['sh_offset'] + i * table['sh_entsize']
        if entry.name == target:
            struct.pack_into('<II', out, at + 4, 0, 0)
            struct.pack_into('<H', out, at + 14, 0)
        elif entry['st_value'] >= end:
            struct.pack_into('<I', out, at + 4, entry['st_value'] - size)
        else:
            require(entry['st_value'] + entry['st_size'] <= start, f'{entry.name} overlaps {target}')
    tail = section.data()[end:]
    at = section['sh_offset'] + start
    out[at:at + len(tail)] = tail
    struct.pack_into('<I', out, image['e_shoff'] + index * image['e_shentsize'] + 20, section.data_size - size)
    return bytes(out), references


def align_att(data: bytes) -> bytes:
    """hr_bt_app_att_table one byte forward, into the padding before the next word, so that it is word-aligned."""
    out = bytearray(data)
    image = elf(data)
    table = image.get_section_by_name('.symtab')
    items = list(table.iter_symbols())
    obj = symbol(image, ATT_RUNTIME)
    index = obj['st_shndx']
    section = image.get_section(index)
    at, stop = obj['st_value'], obj['st_value'] + obj['st_size']
    aligned = (at + 3) & ~3
    adjust = aligned - at
    require((at, stop, aligned) == (51, 393, 52) and section.name == '.rodata' and section['sh_addralign'] >= 4,
            'the attribute table is not where the SDK build puts it')
    require(section.data()[stop:stop + adjust] == bytes(adjust), 'no padding after the attribute table')
    for i, member in enumerate(items):
        if member['st_shndx'] != index:
            continue
        if member.name == obj.name:
            struct.pack_into('<I', out, table['sh_offset'] + i * table['sh_entsize'] + 4, aligned)
        else:
            require(member['st_value'] + member['st_size'] <= at or member['st_value'] >= stop + adjust,
                    f'{member.name} overlaps the attribute table')
    for rel in relocation_sections(image):
        for i, r in enumerate(rel.iter_relocations()):
            if rel['sh_info'] == index:
                require(not at <= r['r_offset'] < stop + adjust, 'a relocation inside the attribute table')
            to = items[r['r_info_sym']]
            if to['st_shndx'] != index:
                continue
            offset = to['st_value'] + r['r_addend']
            if to.name == obj.name:
                require(at <= offset < stop, 'a reference past the attribute table')
            elif to['st_info']['type'] == 'STT_SECTION' and at <= offset < stop:
                require(r.is_RELA(), 'relocations without addends')
                struct.pack_into('<i', out, rel['sh_offset'] + i * rel['sh_entsize'] + 8, r['r_addend'] + adjust)
            else:
                require(not at <= offset < stop + adjust, 'a reference into the moved bytes')
    begin = section['sh_offset'] + at
    out[begin:begin + adjust + obj['st_size']] = bytes(adjust) + section.data()[at:stop]
    return bytes(out)


def same_att(data: bytes, ble_data: bytes) -> None:
    """The editor's attribute table of ble_midi.o is the Bluetooth parts' one, byte for byte."""
    require(payload(ble_data, ATT_BLE, ATT_BYTES) == payload(data, ATT_RUNTIME, ATT_BYTES)
            and symbol(elf(data), ATT_RUNTIME)['st_size'] == ATT_BYTES, 'the two attribute tables differ')


def runtime(data: bytes, flash: bytes) -> bytes:
    """The Bluetooth parts' object without its SHA-256 and CRC16 tables, its attribute table aligned and global."""
    constants = payload(data, SHA_TABLE, 256)
    require(constants == payload(flash, SHA_APP, 256) and struct.unpack_from('<I', constants)[0] == 0x428a2f98,
            'the SHA-256 constants differ')
    data = align_att(make_global(data, [SHA_TABLE, ATT_RUNTIME]))
    data, references = cut(data, SHA_TABLE)
    require(references == [('.rela.crypto_code', 0x82, 5, 0)], f'the SHA-256 constants are used as {references}')
    data = make_global(data, [CRC_TABLE])
    crc = payload(data, CRC_TABLE, 512)
    require(crc == payload(flash, CRC_APP, 512), 'the CRC16 tables differ')
    image = elf(data)
    section = image.get_section(symbol(image, CRC_TABLE)['st_shndx'])
    require((symbol(image, CRC_TABLE)['st_value'], section.name, section.data_size) == (36, '.bt_stack_const', 1024),
            'the CRC16 table is not where the SDK build puts it')
    data, references = cut(data, CRC_TABLE, INDEXED)
    require([r[0] for r in references] == ['.rela.bt_stack_code'], f'the CRC16 table is used as {references}')
    return data


def ble(data: bytes) -> bytes:
    """ble_midi.o without its attribute table (when it has one)."""
    item = symbol(elf(data), ATT_BLE)
    if item['st_shndx'] == 'SHN_UNDEF':
        return data
    data, references = cut(data, ATT_BLE)
    require(references == [], 'the editor\'s attribute table is used inside ble_midi.o')
    return data


def crc_offset(flash: bytes) -> int:
    """Where the application's CRC16 table is in its .flash section, for the link script's alias."""
    image = elf(flash)
    item = symbol(image, CRC_APP)
    require(image.get_section(item['st_shndx']).name == '.flash', 'the CRC16 table is not in .flash')
    return item['st_value']
