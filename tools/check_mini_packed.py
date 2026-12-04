"""Run the start of a product build up to its unpacked RAM image, in the pi32v2 simulator (mini/product/unpack.c). Offline.

A product build stores its RAM image compressed behind the appended code; the start-up of the application zeroes the bss and
unpacks it where it copied it before. This runs that start from the bytes of app.bin, from where the entry guard goes on
(hyperrig_mini_g_startup_resume), with the RAM full of other bytes first, up to the end of the unpacking: the RAM must then be the
plain image (ram-image.bin, which the builder decoded back from the stream) byte for byte. Then the same with damaged streams: each
must end in the ROM's update mode (hyperrig_mini_entry_recovery_to_rom) before any code in the RAM runs, unless the damage left
the image exactly as it is. It says how many instructions the unpacking takes. The starts are apart from each other and run
at once, each in a process of its own. No hardware test.

Usage, from the repository root:
    python -B tools/check_mini_packed.py BUILD
BUILD is an output directory of tools/build_hyperrig_mini_image.py --product."""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import random
import struct
import sys
from pathlib import Path

from elftools.elf.elffile import ELFFile

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools'), str(ROOT / 'upstream/pi32v2-isa'), str(ROOT / 'upstream/pi32v2-isa/tools/llvm'),
                str(ROOT / 'upstream/pi32v2-isa/tools/hwtest')]
import mini_sim as sim  # noqa: E402

BASE, RAM, RAM_END = 0x02000120, 0x01C00000, 0x01C80000
RESUME, DONE, ROM = 'hyperrig_mini_g_startup_resume', 'hyperrig_ram_unpacked', 'hyperrig_mini_entry_recovery_to_rom'
SKIPPED = ('L0200042e',)                       # the clock set-up before the bss is zeroed: registers only, not run here
HEAD = 20
METHODS = {'deflate': 1, 'lzss': 2, 'lzma': 3, 'lzma-xip-bcj': 4}
LZMA_SCRATCH = 2 * (1984 + (768 << 4))


class Quiet(sim.Memory):
    """Plain memory, with bounds checked during unpacking; low hardware registers answer zero."""
    unpacking = False
    scratch = None

    def read(self, a, n):
        if self.unpacking and self.scratch and a == 0x13e08 and n == 4:
            return self.p33_control.to_bytes(4, 'little')
        if 0x10000 <= a < 0x100000:
            return bytes(n)
        if self.unpacking and a >= BASE and a + n > self.flash_end:
            raise AssertionError(f'unpacking read past app.bin: {a:#x}+{n}')
        return super().read(a, n)

    def write(self, a, data):
        end = a + len(data)
        if self.unpacking and self.scratch:
            if a in (0x13e08, 0x13e0c):
                assert len(data) == 4
                value = int.from_bytes(data, 'little')
                if a == 0x13e08:
                    self.p33_control = value
                else:
                    assert self.p33_control & 1
                    self.p33_bytes.append(value)
                return
            if self.scratch <= a <= end <= self.scratch + LZMA_SCRATCH:
                return super().write(a, data)
        if self.unpacking and not (RAM <= a <= end <= self.ram_end or
                                   self.stack - 8192 <= a <= end <= self.stack):
            # The ISA model applies byte/halfword stores as merged aligned
            # words. Accept a boundary word only when its outside bytes match.
            inside = self.ram_end - a
            merged = (RAM <= a < self.ram_end < end and len(data) == 4 and a % 4 == 0
                      and data[inside:] == super().read(self.ram_end, end - self.ram_end))
            if not merged:
                raise AssertionError(f'unpacking wrote outside its image or stack: {a:#x}+{len(data)}')
        super().write(a, data)


class Start:
    def __init__(self, build):
        manifest = json.loads((build / 'build-manifest.json').read_bytes())
        self.layout, self.pack = manifest['application_layout'], manifest.get('ram_pack')
        if not self.pack:
            raise SystemExit(f'{build}: no compressed RAM image (not a product build of this kind)')
        self.app = (build / 'app.bin').read_bytes()
        self.ram = (build / 'ram-image.bin').read_bytes()
        wanted, found = {RESUME, DONE, ROM, 'hyperrig_unpack_ram', 'hyperrig_ram_packed_end', *SKIPPED}, {}
        with (build / 'link/app.elf').open('rb') as elf:
            for symbol in ELFFile(elf).get_section_by_name('.symtab').iter_symbols():
                if symbol.name in wanted:
                    found.setdefault(symbol.name, set()).add(symbol['st_value'])
        wrong = {n: found.get(n) for n in wanted if len(found.get(n, ())) != 1}
        if wrong:
            raise SystemExit(f'symbols not found once: {wrong}')
        self.where = {n: min(v) for n, v in found.items()}
        self.stream_at = int(self.pack['stream_at'], 16)
        self.stack = int(manifest['bindings']['HYPERRIG_G_STACK_TOP']['address'], 16)   # as the entry guard sets it

    def run(self, app=None, limit=60_000_000):
        """('done' or 'rom', the RAM image after it, instructions, whether any ran in the RAM)."""
        cpu = sim.CPU()
        cpu.mem = Quiet()
        cpu.mem.write(BASE, self.app if app is None else app)
        cpu.mem.write(RAM, bytes([0x5A]) * len(self.ram))
        bss = int(self.layout['bss_start'], 16)
        bss_size = self.layout['bss_size']
        guard = bytes([0xA7]) * 16
        cpu.mem.write(bss - len(guard), guard)
        cpu.mem.write(bss, bytes([0x39]) * bss_size)
        cpu.mem.write(bss + bss_size, guard)
        cpu.mem.flash_end = self.stream_at + self.pack['stream_bytes']
        cpu.mem.ram_end, cpu.mem.stack = RAM + len(self.ram), self.stack
        if self.pack['method'] in ('lzma', 'lzma-xip-bcj'):
            cpu.mem.scratch = int(self.layout['bss_start'], 16)
            assert cpu.mem.ram_end <= cpu.mem.scratch <= self.stack - 4096 - LZMA_SCRATCH
            cpu.mem.p33_control, cpu.mem.p33_bytes = 0, []
        cpu.sp = self.stack
        lowest_sp = self.stack
        skipped = {self.where[n] for n in SKIPPED}
        stops = (self.where[DONE], self.where[ROM])
        cpu.rets, cpu.pc = sim.RETURN, self.where[RESUME]
        start, in_ram = cpu.steps, False
        while cpu.pc not in stops:
            if cpu.pc == self.where['hyperrig_unpack_ram']:
                assert cpu.mem.read(bss, bss_size) == bytes(bss_size), 'startup did not clear the entire BSS'
                assert cpu.mem.read(bss - len(guard), len(guard)) == guard, 'startup cleared below BSS'
                assert cpu.mem.read(bss + bss_size, len(guard)) == guard, 'startup cleared above BSS'
                cpu.mem.unpacking = True
            lowest_sp = min(lowest_sp, cpu.sp)
            if cpu.pc in skipped:
                cpu.R[0], cpu.pc = 0, cpu.rets
                continue
            if RAM <= cpu.pc < RAM_END:
                in_ram = True
                break
            cpu.step()
            if cpu.steps - start > limit:
                raise RuntimeError('the start does not get on')
        how = 'done' if cpu.pc == self.where[DONE] else 'rom' if cpu.pc == self.where[ROM] else 'ram'
        self.stack_bytes = self.stack - lowest_sp
        if cpu.mem.scratch:
            self.scratch_clear = not any(cpu.mem.read(cpu.mem.scratch, LZMA_SCRATCH))
            self.watchdog_paused = cpu.mem.p33_bytes == [0x40, 0x80, 0xef] and not (cpu.mem.p33_control & 1)
        return how, cpu.mem.read(RAM, len(self.ram)), cpu.steps - start, in_ram

    def damaged(self, at, xor):
        app = bytearray(self.app)
        app[self.stream_at - BASE + at] ^= xor
        return bytes(app)


def start_once(job):
    """One start, in a process of its own: (how it ended, whether the RAM is the image, how many bytes of it differ, instructions,
    whether any ran in the RAM, stack high-water, the decoder's workspace clear, the watchdog paused). job: (build, damage or None)."""
    build, damage = job
    s = Start(build)
    how, ram, steps, in_ram = s.run(s.damaged(*damage) if damage else None)
    return (how, ram == s.ram, sum(a != b for a, b in zip(ram, s.ram)), steps, in_ram, s.stack_bytes,
            getattr(s, 'scratch_clear', None), getattr(s, 'watchdog_paused', None))


def check(build):
    rows = []

    def row(name, good, seen=None):
        rows.append({'check': name, 'held': bool(good), 'seen': seen})
        print('   ok  ' if good else '   FAIL', name, '' if good else json.dumps(seen, default=repr)[:600], flush=True)

    s = Start(build)
    head = s.app[s.stream_at - BASE:s.stream_at - BASE + HEAD]
    tag, method, size, length, crc = struct.unpack('<IB3xIII', head)
    row('the head: the tag, the method, the length of the image and of the stream, the CRC of the image',
        tag == 0x4B505248 and size == len(s.ram) == s.pack['image_bytes'] and length == s.pack['stream_bytes'] - HEAD
        and crc == int(s.pack['image_crc32'], 16) and method == METHODS[s.pack['method']]
        and not any(head[5:8]) and s.where['hyperrig_ram_packed_end'] == s.stream_at + HEAD + length,
        [hex(tag), method, size, length, hex(crc), s.pack])

    heads = [('no tag', 0, 0xFF), ('another method', 4, 0x07), ('another length of the image', 8, 0x01),
             ('a stream longer than the flash holds', 13, 0x40), ('a stream shorter', 12, 0x10), ('another CRC', 16, 0x01),
             ('length with the high bit set', 15, 0x80), *[(f'reserved head byte {i}', i, 1) for i in range(5, 8)]]
    cases = heads + [('the first byte of the stream', HEAD, 0x04), ('the last byte of the stream', HEAD + length - 1, 0x80)]
    rng = random.Random(1128)
    cases += [(f'a byte inside the stream ({k + 1})', HEAD + rng.randrange(length), 1 << rng.randrange(8)) for k in range(6)]
    # the whole start and each damaged one are apart from each other: they run at once, each in a process of its own
    jobs = [(build, None), *[(build, (at, xor)) for _, at, xor in cases]]
    with concurrent.futures.ProcessPoolExecutor(max_workers=min(len(jobs), os.cpu_count() or 1)) as pool:
        whole, *damaged = pool.map(start_once, jobs)

    how, right, differ, steps, in_ram, stack_bytes, scratch_clear, watchdog_paused = whole
    row(f"the start unpacks the RAM image ({s.pack['method']}), byte for byte, before any of it runs", how == 'done' and right
        and not in_ram, [how, steps, differ])
    row(f'the unpacking takes {steps:,} simulated instructions; stack high-water {stack_bytes:,} bytes', how == 'done',
        {'instructions': steps, 'stack_bytes': stack_bytes})
    if s.pack['method'] in ('lzma', 'lzma-xip-bcj'):
        row('the decoder pauses the inherited watchdog and clears its probability workspace',
            watchdog_paused and scratch_clear)

    seen = []
    for (name, _, _), (how, right, _, steps, in_ram, *_) in zip(cases, damaged):
        safe = not in_ram and (how == 'rom' or how == 'done' and right)
        seen.append((name, how, steps, safe))
    row('a damaged stream never runs a RAM image that is not the right one: the update mode of the ROM, or the right image',
        all(x[3] for x in seen), seen)
    row('every damage of the head ends in the update mode', all(x[1] == 'rom' for x in seen[:len(heads)]), seen[:len(heads)])
    return rows


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('build', type=Path)
    a = parser.parse_args(argv)
    rows = check(a.build)
    print(json.dumps({'held': all(r['held'] for r in rows), 'checks': len(rows), 'hardware_test': False}))
    return 0 if all(r['held'] for r in rows) else 1


if __name__ == '__main__':
    raise SystemExit(main())
