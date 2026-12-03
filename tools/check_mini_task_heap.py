"""Exercise the MINI's linked task allocator and the DSP startup entry.

Usage: python tools/check_mini_task_heap.py BUILD/simulation
The scheduler does not run. Each task keeps its actual stack, queue and task control
block while the next is created. DSP initialization, capture allocation and
loading then run on the same heap. On combined Bluetooth/audio builds, the
command also starts IIS when the regular allocator cannot supply its DMA span.
The codec acknowledgement and task scheduling are modeled.
"""
import argparse
import json
import struct
from pathlib import Path

import mini_sim as sim
from elftools.elf.elffile import ELFFile


class TaskCPU(sim.CPU):
    def effect(self, insn, raw, pc, size, registers):
        if insn.id == 'mov.r_sr' and raw['s'] in (6, 11):  # cnum, icfg
            value = 0 if raw['s'] == 6 else self.icfg
            return {'regs': {raw['r']: value}}, raw, None
        if insn.id == 'mov.sr_r' and raw['s'] == 11:
            self.icfg = registers[raw['r']]
            return {}, raw, None
        return super().effect(insn, raw, pc, size, registers)


class InvalidTaskStore(RuntimeError):
    pass


def check(directory, *, check_iis=False):
    with (directory / 'link/app.elf').open('rb') as stream:
        elf = ELFFile(stream)
        symbols = {s.name: s['st_value'] for s in elf.get_section_by_name('.symtab').iter_symbols()}
        cpu = TaskCPU()
        cpu.icfg = 0x300
        for name in ('.flash', '.ram', '.append'):
            section = elf.get_section_by_name(name)
            cpu.mem.write(section['sh_addr'], section.data())
    heap_start = symbols['ultrarig_heap_start']
    heap_end = symbols['ultrarig_heap_end']
    stack = symbols['L01c350b8']
    entry = symbols['phase3_p4_app_task_handler']
    # A queue allocation can be used as a pointer before the caller checks it.
    # Sparse simulator memory would otherwise accept a store relative to NULL.
    write = cpu.mem.write

    def checked_write(address, data):
        if address < 0x10000:
            raise InvalidTaskStore(f'task creation wrote to {address:#x}')
        write(address, data)
    cpu.mem.write = checked_write

    stubs = {}

    def invoke(function, args, limit=250000):
        cpu.sp, cpu.rets, cpu.pc = stack, sim.RETURN, symbols[function]
        cpu.R[:len(args)] = args
        for _ in range(limit):
            if cpu.pc == sim.RETURN:
                if cpu.sp != stack:
                    raise RuntimeError(f'{function} returned with a different stack pointer')
                return cpu.R[0]
            if cpu.pc == symbols['storage_fault_fatal']:
                return None
            if cpu.pc in stubs:
                cpu.R[0], cpu.pc = stubs[cpu.pc], cpu.rets
                continue
            try:
                cpu.step()
            except InvalidTaskStore:
                return None
        raise RuntimeError(f'{function} timed out at {cpu.pc:#x}')

    invoke('L0203fbbe', [])
    rows = []
    for n in (0, 1):
        # The idle-task bootstrap passes the address of an output pointer on the stack.
        cpu.mem.write(stack, (stack + 16).to_bytes(4, 'little'))
        ok = invoke('L0203ed34', [entry, symbols['L0204176e' if n == 0 else 'L02041774'], 256, 0]) == 1
        rows.append(dict(task=f'IDLE{n}', requested_bytes=256 * 4 + 164, allocated=ok))
        if not ok:
            break
    table = symbols['L02035810'] + 12248
    for offset in range(0, 20 * 64, 20):
        name_addr, words, queue, storage = struct.unpack('<I4xIH2xI', cpu.mem.read(table + offset, 20))
        if not name_addr or not rows[-1]['allocated']:
            break
        name = cpu.mem.read(name_addr, 48).split(b'\0')[0].decode('ascii')
        requested = 0 if storage else 164 + 4 * words + (92 + queue if queue else 0)
        ok = invoke('phase3_p3_task_create', [entry, name_addr]) == 0
        rows.append(dict(task=name, requested_bytes=requested, allocated=ok))
    else:
        raise RuntimeError('No terminator in the task configuration')
    expected = {'IDLE0', 'IDLE1', 'app_core', 'sys_event', 'systimer', 'sys_timer', '#C0tankg_ctl',
                '#C0tankg_audio', '#C1tankg_core1', '#C0btctrler', '#C0btstack', '#C0btinit'}
    held = {r['task'] for r in rows if r['allocated']} == expected
    capture = None
    if held:
        source, length = struct.unpack('<II', cpu.mem.read(symbols['L01c1f180'] + 60, 8))
        needed = invoke('capture_dispatch_probe', [source, length], limit=20_000_000)
        if needed is None or needed <= 16 or not length:
            raise RuntimeError(f'Startup capture probe refused the embedded capture: {needed}')
        result = invoke('clock_record_and_usb_link_dsp_start', [], limit=8_000_000)
        arena, capacity = struct.unpack('<II', cpu.mem.read(symbols['L01c26890'] + 436, 8))
        loaded = cpu.mem.read(symbols['L01c26890'] + 500, 1) == b'\x01'
        capture = dict(model_bytes=needed, allocated_bytes=capacity,
                       allocated=bool(arena) and capacity >= needed, loaded=loaded and result == 0,
                       firmware_result=struct.unpack('<i', struct.pack('<I', result))[0] if result is not None else None)
    report = dict(heap_bytes=heap_end - heap_start, tasks=rows, all_created=held,
                  startup_capture=capture, hardware_executed=False)
    if check_iis and capture and capture['loaded'] and 'hr_audio_avdtp_receiver_start' in symbols:
        # On RC6 the radio started first. The real driver then received NULL
        # for its 2 KiB DMA request and still advertised audio mode 2. Run its
        # normal entry in exactly that allocator condition, also on later ELFs.
        blocks = 0
        while blocks <= (heap_end - heap_start) // 2048:
            pointer = invoke('L0203c15c', [2048])
            if pointer is None:
                raise RuntimeError('The allocator faulted while reserving the pressure blocks')
            if pointer == 0:
                break
            blocks += 1
        else:
            raise RuntimeError('DMA pressure allocations exceeded the physical heap')
        app = symbols['L01c26890']
        cpu.mem.write(app + 520, b'\x01')  # Both audio workers exist.
        stubs.update({symbols['L0203feb8']: 0, symbols['L0203ea6e']: 0,
                      symbols['ir_reload_and_leaves_get_rate']: 160,
                      symbols['hyperrig_mini_codec_spin_pi32v2']: 0})
        mode_result = invoke('mode_and_settings_mode_service', [2], limit=3500000)
        statuses = struct.unpack('<ii', cpu.mem.read(app + 1033*4, 8))
        lanes = struct.unpack('<II', cpu.mem.read(0x12e10, 8))
        state = cpu.mem.read(symbols['L01c278ac'] + 48, 1)[0]
        reserved = symbols.get('hyperrig_mini_iis_dma_start')
        held = (mode_result == 0 and statuses == (0, 0) and state == 2 and
                lanes[0] != 0 and lanes[1] == lanes[0] + 1024)
        if reserved is not None:
            held = held and lanes[0] == reserved and reserved >= heap_end
        report['iis_under_heap_pressure'] = dict(held=held, occupied_blocks=blocks,
                                                 driver_results=statuses, state=state,
                                                 dma_addresses=[hex(a) for a in lanes])
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('simulation', type=Path)
    result = check(parser.parse_args().simulation, check_iis=True)
    print(json.dumps(result, indent=2))
    capture = result['startup_capture']
    raise SystemExit(0 if result['all_created'] and capture['allocated'] and capture['loaded']
                     and result.get('iis_under_heap_pressure', {}).get('held', True) else 1)
