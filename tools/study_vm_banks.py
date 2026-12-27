"""Offline study tool, no device is opened. Run the base's vm_init (JieLi SDK vm.c, in the base as phase3_p9_vm_init) in the simulator with a given VM area, and record where it
reads, erases and writes. Usage, from the repository root: python -B tools/study_vm_banks.py . BUILD FLASH_COPY [addr,len,mode ...]
FLASH_COPY is a 1 MiB copy of a pedal, read only; nothing of it is kept."""
import struct
import sys
from pathlib import Path

root = Path(sys.argv[1])
sys.path[:0] = [str(root), str(root / 'tools')]
import check_mini_scenes as scenes  # noqa: E402

build, copy = sys.argv[2], Path(sys.argv[3]).read_bytes()
cases = [tuple(int(x, 0) for x in a.split(',')) for a in sys.argv[4:]] or [(0x95000, 0x29000, 0)]

for addr, length, mode in cases:
    p = scenes.Pedal(build)
    log = []
    flash = bytearray(copy)

    def ioctl(a, addr=addr, length=length, mode=mode):
        if a[1] == 206:
            p.mem.write(a[2], struct.pack('<BBBBIIII', mode, 0, 0, 0, addr, 0, length, 0))
        log.append(('ioctl', a[1]))
        return 0

    def read(a):
        data = bytes(flash[a[1]:a[1] + a[2]])
        p.mem.write(a[0], data)
        log.append(('read', hex(a[1]), a[2], data[:4].hex()))
        return 0

    def erase(a):
        log.append(('erase', a[0], hex(a[1])))
        return 1

    def write(a):
        log.append(('write', hex(a[1]) if a[1] < 0x100000 else a[1], a[2]))
        return 0

    stubs = {'storage_control_ioctl': ioctl, 'L02020116': read, 'phase3_p8_sfc_erase': erase, 'phase3_p8_sfc_write': write,
             'phase3_p8_vm_update_recover': lambda a: 0, 'phase3_p8_norflash_protect_suspend': lambda a: 0, 'L0203fb92': lambda a: 0,
             'L02040614': lambda a: 0, 'L0203feb8': lambda a: 0}
    for name, f in stubs.items():
        if name in p.where:
            p.at[p.where[name]] = f
        else:
            print('no symbol', name)
    result = p.run('phase3_p9_vm_init')
    base = p.where['L01c26090']
    words = struct.unpack('<IIIII', p.mem.read(base, 20))
    print(f'VM area {addr:#x}+{length:#x} mode {mode}: result {result}, bank0 {words[0]:#x} size {words[1]:#x}, bank1 {words[3]:#x}')
    for entry in log:
        print('   ', entry)
