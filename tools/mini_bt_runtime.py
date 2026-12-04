"""The Bluetooth parts of the TANK-MINI firmware with Bluetooth audio, as one relocatable object.

The parts come from the JieLi AC79 SDK as one relocatable object (its radio,
controller and host, with the application side of `firmware/mini_bt_audio`),
the input `RUNTIME`. This module makes of it the object the firmware links:

1. it links in the boot step that starts the stored pairings (`virgin_bonds.c`);
2. it sets the radio's two ACL buffer pools (6,144 bytes out, 8,192 in), which
   the link places in the radio's DMA window with the application's exchange;
3. the host takes the pedal's own address and name from the application's
   `boot` record instead of the SDK's defaults;
4. it makes global what the application uses: the SDK's AGC table, `boot`,
   `hci_scan_control`, `gbredr_local_dev`;
5. it links in the handler of Classic pairing confirmations
   (`classic_confirmation.c`) at the SDK's single event hand-over;
6. it links in the application's store of Classic pairings
   (`firmware/ultrarig/mini/classic_records.c`) at the SDK's database getter.

    python tools/mini_bt_runtime.py RUNTIME OUTPUT

writes OUTPUT/bt-runtime.o. No device is opened.
"""
from __future__ import annotations

import hashlib
import io
import shutil
import struct
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'tools'), str(ROOT)]

from elftools.elf.elffile import ELFFile  # noqa: E402
from elftools.elf.relocation import RelocationSection  # noqa: E402

from mini_bt_app import make_global  # noqa: E402

BIN = 'tools/vendor/jieli-linux-toolchains-20260730.1/pi32v2/bin/'
SIZE = ['-target', 'pi32v2', '-mcpu=r3', '-Oz', '-mllvm', '-pi32v2-large-program=true', '-ffreestanding', '-fno-builtin']
STRICT = ['-Wall', '-Wextra', '-Werror']
BONDS = 'firmware/mini_bt_audio/virgin_bonds.c'
CONFIRMATION = 'firmware/mini_bt_audio/classic_confirmation.c'
STORE = 'firmware/ultrarig/mini/classic_records.c'
POOLS = {'acl_tx_pool': 0, 'acl_tx_pool_end': 6144, 'acl_rx_pool': 6144, 'acl_rx_pool_end': 6144 + 8192}
SDK_POOLS = {'acl_tx_pool': 0, 'acl_tx_pool_end': 8192, 'acl_rx_pool': 8192, 'acl_rx_pool_end': 20480}
SDK_ADDRESS, SDK_NAME = bytes.fromhex('813273a4e5c6'), b'JL_lhh\0'
EXPORTS = (('agc_tlb',), ('boot', 'hci_scan_control', 'gbredr_local_dev'))
R_ABS32, R_CALL = 5, 4


def require(ok, message):
    if not ok:
        raise ValueError('runtime: ' + message)


def elf(data):
    return ELFFile(io.BytesIO(data))


def symbols(image):
    table = image.get_section_by_name('.symtab')
    return table, {s.name: (i, s) for i, s in enumerate(table.iter_symbols()) if s.name}


def set_relocation(data, section, row, symbol_index, kind, addend=None):
    at = section['sh_offset'] + row * section['sh_entsize'] + 4
    if addend is None:
        struct.pack_into('<I', data, at, symbol_index << 8 | kind)
    else:
        struct.pack_into('<Ii', data, at, symbol_index << 8 | kind, addend)


def pools(data: bytes) -> bytes:
    """The ACL pools set to POOLS: the section's size and the four boundary symbols."""
    out = bytearray(data)
    image = elf(data)
    table, named = symbols(image)
    index = named['acl_tx_pool'][1]['st_shndx']
    section = image.get_section(index)
    require((section.name, section['sh_type'], section['sh_size'], section['sh_addralign']) ==
            ('.bss.acl_pools', 'SHT_NOBITS', SDK_POOLS['acl_rx_pool_end'], 4), 'the ACL pools are not the SDK\'s')
    inside = {i: s for i, s in enumerate(table.iter_symbols()) if s['st_shndx'] == index}
    require({s.name: s['st_value'] for s in inside.values() if s.name} == SDK_POOLS, 'the pool boundaries are not the SDK\'s')
    for rel in image.iter_sections():
        if rel['sh_type'] in ('SHT_REL', 'SHT_RELA'):
            for r in rel.iter_relocations():
                if r['r_info_sym'] in inside:
                    require(inside[r['r_info_sym']].name in POOLS and r['r_info_type'] == R_ABS32 and r.entry.get('r_addend') == 0,
                            'a pool is used other than by its boundaries')
    struct.pack_into('<I', out, image['e_shoff'] + index * image['e_shentsize'] + 20, POOLS['acl_rx_pool_end'])
    for i, s in inside.items():
        if s.name:
            struct.pack_into('<I', out, table['sh_offset'] + i * table['sh_entsize'] + 4, POOLS[s.name])
    return bytes(out)


def identity(data: bytes) -> bytes:
    """btstack_hci_init writes the address and name in `boot` (offsets 18 and 30) instead of the SDK's defaults."""
    out = bytearray(data)
    image = elf(data)
    table, named = symbols(image)
    boot_index, boot = named['boot']
    require(boot['st_size'] == 60, 'boot is not the application\'s record')
    init = named['btstack_hci_init'][1]
    section = image.get_section_by_name('.rela.bt_stack_code')
    require(section['sh_info'] == init['st_shndx'], 'btstack_hci_init is not in the stack\'s code')
    rows = {r['r_offset'] - init['st_value']: (i, r) for i, r in enumerate(section.iter_relocations())}
    for offset, default, member, setter, value in ((8, 'mac_addr', 18, 'lmp_hci_write_local_address', SDK_ADDRESS),
                                                   (34, '.L.str.1.291', 30, 'lmp_hci_write_local_name', SDK_NAME)):
        row, r = rows[offset]
        require((table.get_symbol(r['r_info_sym']).name, r['r_info_type'], r['r_addend']) == (default, R_ABS32, 0),
                f'btstack_hci_init+{offset} does not load {default}')
        call = rows[offset + 6][1]
        require((table.get_symbol(call['r_info_sym']).name, call['r_info_type']) == (setter, R_CALL),
                f'btstack_hci_init+{offset + 6} does not call {setter}')
        held = named[default][1]
        require(image.get_section(held['st_shndx']).data()[held['st_value']:held['st_value'] + len(value)] == value,
                f'{default} is not the SDK\'s default')
        set_relocation(out, section, row, boot_index, R_ABS32, member)
    return bytes(out)


class Linker:
    def __init__(self, toolchain, scratch: Path):
        self.toolchain, self.scratch = toolchain, scratch

    def rel(self, path: Path) -> str:
        return path.resolve().relative_to(ROOT).as_posix()

    def compile(self, source: str, name: str, extra=()) -> Path:
        out = self.scratch / name
        self.toolchain.run([BIN + 'clang', *SIZE, *extra, *STRICT, '-c', source, '-o', self.rel(out)])
        return out

    def merge(self, data: bytes, obj: Path, name: str) -> bytes:
        first = self.scratch / (name + '-in.o')
        first.write_bytes(data)
        out = self.scratch / (name + '.o')
        self.toolchain.run([BIN + 'ld', '-r', '-o', self.rel(out), self.rel(first), self.rel(obj)])
        return out.read_bytes()


def confirmation(data: bytes) -> bytes:
    """bt_event_update_to_user hands its event to hr_classic_confirmation_event instead of bt_event_notify;
    the handler's hr_ssp_local_* names become the stack's local functions they stand for."""
    out = bytearray(data)
    image = elf(data)
    table, named = symbols(image)
    for name in ('hr_bt_app_product_lock', 'hr_bt_app_product_unlock', 'lmp_conn_for_address', 'lmp_hci_cmd_to_conn_for_addr'):
        function = named[name][1]
        alias_index, alias = named['hr_ssp_local_' + name]
        require(function['st_info']['bind'] == 'STB_LOCAL' and function['st_info']['type'] == 'STT_FUNC'
                and isinstance(function['st_shndx'], int) and alias['st_shndx'] == 'SHN_UNDEF', f'{name} is not what the handler expects')
        struct.pack_into('<IIBBH', out, table['sh_offset'] + alias_index * table['sh_entsize'] + 4,
                         function['st_value'], function['st_size'], 0x12, 0, function['st_shndx'])
    update = named['bt_event_update_to_user'][1]
    handler_index, handler = named['hr_classic_confirmation_event']
    require(handler['st_shndx'] == update['st_shndx'], 'the handler is not in the stack\'s code')
    section = image.get_section_by_name('.rela.bt_stack_code')
    require(section['sh_info'] == handler['st_shndx'], 'no relocations of the stack\'s code')
    calls = [(i, r) for i, r in enumerate(section.iter_relocations())
             if table.get_symbol(r['r_info_sym']).name == 'bt_event_notify'
             and update['st_value'] <= r['r_offset'] < update['st_value'] + update['st_size']]
    require(len(calls) == 1, 'bt_event_update_to_user does not call bt_event_notify once')
    row, r = calls[0]
    require(r['r_info_type'] == R_CALL and r['r_addend'] == 0, 'the hand-over is not a plain call')
    set_relocation(out, section, row, handler_index, R_CALL)
    return bytes(out)


def store(data: bytes) -> bytes:
    """bt_vm_interface gives hr_classic_vm_ops, the application's store of Classic pairings, instead of classic_vm."""
    out = bytearray(data)
    image = elf(data)
    table, named = symbols(image)
    getter = named['bt_vm_interface'][1]
    index, ops = named['hr_classic_vm_ops']
    require(ops['st_size'] == 20 and getter['st_size'] == 8, 'the getter or the store is not the expected one')
    sections = [s for s in image.iter_sections() if isinstance(s, RelocationSection) and s['sh_info'] == getter['st_shndx']]
    require(len(sections) == 1, 'the getter has no single relocation section')
    found = [(i, r) for i, r in enumerate(sections[0].iter_relocations())
             if getter['st_value'] <= r['r_offset'] < getter['st_value'] + getter['st_size']]
    require(len(found) == 1, 'the getter does not load one address')
    row, r = found[0]
    require(table.get_symbol(r['r_info_sym']).name == 'classic_vm' and r['r_info_type'] == R_ABS32 and r['r_addend'] == 0,
            'the getter does not give classic_vm')
    set_relocation(out, sections[0], row, index, R_ABS32)
    return bytes(out)


def build(runtime: bytes, toolchain=None, steps: dict | None = None) -> bytes:
    """The linked object from the SDK's runtime object; steps, a dict, receives each step's result."""
    from build_hyperrig_mini_image import Toolchain
    toolchain = toolchain or Toolchain('Ubuntu')
    steps = {} if steps is None else steps
    scratch = Path(tempfile.mkdtemp(prefix='mini-bt-runtime-', dir=ROOT / 'build'))
    try:
        ld = Linker(toolchain, scratch)
        data = ld.merge(runtime, ld.compile(BONDS, 'bonds.o', ['-nostdlib']), 'with-bonds')
        steps['bonds'] = data
        data = steps['pools'] = pools(data)
        data = steps['identity'] = identity(data)
        for names in EXPORTS:
            data = make_global(data, names)
        steps['exports'] = data
        data = ld.merge(data, ld.compile(CONFIRMATION, 'confirmation.o'), 'with-confirmation')
        data = steps['confirmation'] = confirmation(data)
        data = ld.merge(data, ld.compile(STORE, 'store.o'), 'with-store')
        data = steps['store'] = store(data)
        return data
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 2:
        print(__doc__.strip())
        return 2
    output = Path(argv[1])
    output.mkdir(parents=True, exist_ok=True)
    steps = {}
    data = build(Path(argv[0]).read_bytes(), steps=steps)
    (output / 'bt-runtime.o').write_bytes(data)
    for name, value in steps.items():
        print(name, hashlib.sha256(value).hexdigest())
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
