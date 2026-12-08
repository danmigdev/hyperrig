"""A whole effect of the application, in the simulator and as translated C: made, then played block after block, the samples and
at the end the whole RAM compared.

    python -B tools/lift_check_effect.py BUILD OUT_FOLDER TYPE [TYPE ...] [--blocks N]

BUILD is an output folder of tools/build_hyperrig_mini_image.py without --product. TYPE is the number of an effect of the
application (11 is the chorus). For each type: the checks' simulated pedal (tools/check_mini_panel.py) is started, its memory at
that moment is the image the C starts from, and both sides run the same session through the application's own entry points:
`effect_setup_create(0, 99, TYPE)`, then `effect_processing_dispatch(object, samples, 128)` for each block of a guitar-like
signal. The services that the simulated pedal answers by hand (its allocator, the flash, the console's line) are answered with
the same numbers in the C.

This says that the translated C makes the samples the application's instructions make. It runs on a PC: it is no test on a
pedal or on a Raspberry Pi, and none of it is an audio test."""
from __future__ import annotations

import argparse
import math
import random
import shutil
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
import check_mini_panel as harness  # noqa: E402
import lift_check_functions as functions  # noqa: E402
import lift_listing  # noqa: E402
from elftools.elf.elffile import ELFFile  # noqa: E402

M = 0xFFFFFFFF
RAM, SPAN = (0x01C00000, 0x02000000), (0x01C00000, 0x02100000)
# In the pedal's address space, behind what the application has of its RAM and before its flash, where nothing of the pedal is: the
# address that stands for the allocator, the samples of a block, and the memory the effects ask for. Each request gets its own
# piece, eight bytes the unit, and nothing is given back: tools/lift/hr_script.c and platform/rpi/core/hrbase.c do the same.
ALLOCATOR, SAMPLES, HEAP, HEAP_END, BLOCK = 0x01C80000, 0x01C80100, 0x01C81000, 0x02000000, 128
ENTRIES = ('effect_setup_create', 'effect_processing_dispatch')
BY_HAND = {'console_helpers_now_ms': 10_000}               # services the simulated pedal answers with more than a fixed number


def signal(blocks, seed=7):
    """Notes that die away with a little noise, as loud as a guitar is, in the pedal's whole numbers (full level is 2^23)."""
    rng, out = random.Random(seed), []
    for i in range(blocks * BLOCK):
        t = i / 48000
        note = (110.0, 164.8, 220.0)[int(t / 0.25) % 3]
        out.append(int(8388607 * 0.3 * math.exp(-(t % 0.25) * 6) * (math.sin(2 * math.pi * note * t) + 0.3 * math.sin(2 * math.pi * 3.01 * note * t)) / 1.3)
                   + rng.randint(-200, 200))
    return out


class Traced(functions.CPU):
    """The simulator, saying every call as the translated C built with --trace says it."""
    lines, calls, starts, watch = None, None, frozenset(), (0, 0)

    def returns(self):
        while self.calls and self.pc == self.calls[-1][1] and self.sp == self.calls[-1][2]:
            self.lines.append(f'< {self.calls.pop()[0]:x} {self.R[0]:x} {self.R[1]:x}')

    def step(self):
        if self.lines is None:
            return super().step()
        self.returns()
        if self.watch[0] <= self.pc < self.watch[1]:
            self.lines.append(f'@ {self.pc:x} ' + ' '.join(f'{v:x}' for v in self.R) + f' {self.sp:x}')
        insn, raw, size = self.decode(self.pc)
        second = self.decode(self.pc + size) if insn.id.endswith('.p') else None
        called = (second[0] if second else insn).id.startswith('call')
        back, sp = self.pc + size + (second[2] if second else 0), self.sp
        super().step()
        if called:
            self.calls.append((self.pc, back, self.sp))
            self.lines.append(f'> {self.pc:x} {self.R[0]:x} {self.R[1]:x} {self.R[2]:x} {self.R[3]:x}')
        self.returns()


def pedal(build):
    """The simulated pedal of the checks on this build, with the allocator that the effect block's check gives it."""
    harness.RECORDED.pop('the_allocator', None)          # of the pedal before this one: it is no symbol that a build has
    manifest, app, where = harness.load(build)
    with (build / 'link/app.elf').open('rb') as elf:
        for symbol in ELFFile(elf).get_section_by_name('.symtab').iter_symbols():
            where.setdefault(symbol.name, symbol['st_value'])
    where['the_allocator'] = ALLOCATOR
    free = [HEAP]

    def give(a):
        size = (a[0] + 7) & ~7
        if size > HEAP_END - free[0]:
            return 0
        give.asked.append(a[0])
        free[0] += size
        return free[0] - size
    give.asked = []
    harness.RECORDED['the_allocator'] = give
    harness.sim.CPU = Traced                             # the simulator without the hardware test's word under the stack, and with its trace
    panel = harness.Panel(app, manifest['application_layout'], where)
    panel.cpu.mem.write(where['L01c32db0'] + 52, struct.pack('<I', ALLOCATOR))
    panel.cpu.mem.write(where['L01c32db0'] + 48, struct.pack('<I', 400_000))     # the ticks of a block: there is room for any effect
    # The last stage of the capture's network is the pedal chip's accelerator's when this word is not 0, and neither the
    # simulator nor the translated C has that accelerator: both would give the same constant, and agree on it. With 0 the
    # application does the stage itself (as platform/rpi/core/hrpedal.c has it too), and what is compared is sound.
    if 'L01c1f7c8' in where:
        panel.cpu.mem.write(where['L01c1f7c8'], struct.pack('<I', 0))
    return panel, where


def words_of(memory, span):
    out = {}
    for page, data in memory.pages.items():
        base = page << 12
        if span[0] <= base < span[1]:
            for k in range(0, 4096, 4):
                out[base + k] = int.from_bytes(data[k:k + 4], 'little')
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('build', type=Path)
    parser.add_argument('out', type=Path)
    parser.add_argument('types', nargs='+', type=int)
    parser.add_argument('--blocks', type=int, default=40)
    parser.add_argument('--trace', action='store_true', help='every call of both sides, and the first where they part')
    parser.add_argument('--watch', help='with --trace: a function compared instruction by instruction')
    args = parser.parse_args(argv)
    elf = args.build / 'link/app.elf'
    program = lift_listing.Program(elf)
    stubs = [f'{name}={BY_HAND.get(name, answer or 0)}' for name, answer in harness.RECORDED.items() if name in program.functions]
    argv_lift = [str(elf), str(args.out), *ENTRIES] + [x for s in stubs for x in ('--stub', s)] + (['--trace'] if args.trace else []) + (['--watch', args.watch] if args.watch else [])
    lift_listing.main(argv_lift)
    shutil.copy(ROOT / 'tools/lift/hr_lift.h', args.out / 'hr_lift.h')
    shutil.copy(ROOT / 'tools/lift/hr_script.c', args.out / 'hr_script.c')
    here = functions.linux(args.out)
    built = functions.shell(f'cd {here} && cc -O2 -std=c11 -ffp-contract=off -fno-strict-aliasing -w -o hr_script hr_script.c lifted.c -lm 2>&1 | head -30; echo built $?')
    said = built.stdout.decode('utf-8', 'replace')
    if 'error' in said:
        print(said[:3000])
        return 2
    sound = signal(args.blocks)
    bad = 0
    for kind in args.types:
        panel, where = pedal(args.build)
        cpu = panel.cpu
        first = words_of(cpu.mem, SPAN)
        image = b''.join(struct.pack('<II', page << 12, 4096) + bytes(data) for page, data in sorted(cpu.mem.pages.items()) if SPAN[0] <= page << 12 < SPAN[1])
        (args.out / f'image-{kind}.bin').write_bytes(image)
        script, wanted = [f'heap {ALLOCATOR:x} {HEAP:x} {HEAP_END:x}', f'call {where["effect_setup_create"]:x} 3 0 63 {kind:x}'], []
        if args.trace:
            cpu.lines, cpu.calls = [f'> {where["effect_setup_create"]:x} 0 63 {kind:x} {cpu.R[3]:x}'], []
            if args.watch:
                cpu.watch = (program.functions[args.watch], program.end_of(program.functions[args.watch]))
        try:
            slot = panel.run('effect_setup_create', [0, 99, kind], limit=4_000_000)
        except RuntimeError as error:
            print(f'type {kind}: the simulator stops while it is made: {str(error)[:160]}')
            bad += 1
            continue
        if slot is None or slot & 0x80000000:
            print(f'type {kind}: the application does not make it here ({slot})')
            continue
        obj = where['L01c2c220'] + 480 * slot
        steps = []
        for k in range(args.blocks):
            block = sound[k * BLOCK:(k + 1) * BLOCK]
            cpu.mem.write(SAMPLES, struct.pack(f'<{BLOCK}i', *block))
            before = cpu.steps
            if args.trace:
                cpu.returns()
                cpu.lines.append(f'< {where["effect_setup_create" if not k else "effect_processing_dispatch"]:x} {cpu.R[0]:x} {cpu.R[1]:x}')
                cpu.lines.append(f'> {where["effect_processing_dispatch"]:x} {obj:x} {SAMPLES:x} {BLOCK:x} {cpu.R[3]:x}')
            panel.run('effect_processing_dispatch', [obj, SAMPLES, BLOCK], limit=8_000_000)
            steps.append(cpu.steps - before)
            wanted.append(list(struct.unpack(f'<{BLOCK}I', cpu.mem.read(SAMPLES, 4 * BLOCK))))
            script.append(f'poke {SAMPLES:x} {BLOCK:x} ' + ' '.join(f'{v & M:x}' for v in block))
            script.append(f'call {where["effect_processing_dispatch"]:x} 3 {obj:x} {SAMPLES:x} {BLOCK:x}')
            script.append(f'dump {SAMPLES:x} {BLOCK:x}')
        script.append('ram')
        (args.out / f'script-{kind}.txt').write_bytes(('\n'.join(script) + '\n').encode('ascii'))
        ran = functions.shell(f'cd {here} && ./hr_script image-{kind}.bin script-{kind}.txt {"trace-" + str(kind) + ".txt" if args.trace else ""} > answers-{kind}.txt; echo ran $?')
        if args.trace:
            names = {a: n for n, a in program.functions.items()}
            mine = (args.out / f'trace-{kind}.txt').read_text(encoding='ascii').splitlines()
            theirs = cpu.lines
            (args.out / f'trace-{kind}-simulator.txt').write_bytes(('\n'.join(theirs) + '\n').encode('ascii'))
            if args.watch:
                steps_c, steps_s = [x for x in mine if x[0] == '@'], [x for x in theirs if x[0] == '@']
                w = next((i for i, (a, b) in enumerate(zip(steps_c, steps_s)) if a != b), None)
                if w is None:
                    print(f'type {kind}: {args.watch}: the registers agree before each of {min(len(steps_c), len(steps_s))} instructions ({len(steps_c)} in the C, {len(steps_s)} in the simulator)')
                else:
                    text = lambda line: f'{line.split()[1]}: {program.decode(int(line.split()[1], 16))[3]}'
                    a, b = steps_c[w].split(), steps_s[w].split()
                    print(f'type {kind}: {args.watch}: the registers part before instruction {w}:')
                    for i in range(max(0, w - 5), w):
                        print('      ' + text(steps_s[i]))
                    print(f'   C  : {text(steps_c[w])}')
                    print(f'   sim: {text(steps_s[w])}')
                    print('   ' + ', '.join(f'{"r" + str(k - 2) if k < 18 else "sp"}: C {x}, sim {y}' for k, (x, y) in enumerate(zip(a, b)) if k >= 2 and x != y))
                mine, theirs = [x for x in mine if x[0] != '@'], [x for x in theirs if x[0] != '@']
            at = next((i for i, (a, b) in enumerate(zip(mine, theirs)) if a != b), None)
            if at is None:
                print(f'type {kind}: the traces agree for {min(len(mine), len(theirs))} lines ({len(mine)} in the C, {len(theirs)} in the simulator)')
            else:
                depth = []
                for line in theirs[:at]:
                    depth.append(line.split()[1]) if line[0] == '>' else (depth.pop() if depth else None)
                show = lambda line: line.split()[0] + ' ' + names.get(int(line.split()[1], 16), line.split()[1]) + ' ' + ' '.join(line.split()[2:])
                print(f'type {kind}: the traces part at line {at}, inside ' + ' > '.join(names.get(int(a, 16), a) for a in depth[-4:]))
                for i in range(max(0, at - 4), at):
                    print('      ' + show(theirs[i]))
                print('   C: ' + show(mine[at]))
                print(' sim: ' + show(theirs[at]))
        lines = (args.out / f'answers-{kind}.txt').read_text(encoding='ascii', errors='replace').splitlines()
        calls = [x for x in lines if x.startswith('call ')]
        dumps = [[int(v, 16) for v in x.split()[1:]] for x in lines if x.startswith('dump')]
        ram = {int(a, 16): int(v, 16) for a, v in (x.split(':') for x in ([x for x in lines if x.startswith('ram')] or ['ram'])[0].split()[1:])}
        after = words_of(cpu.mem, RAM)
        want_ram = {a: v for a, v in after.items() if first.get(a, 0) != v}
        why = []
        faults = sorted({x.split(' ', 2)[2] for x in calls if not x.endswith(' -')})
        if faults:
            why.append(f'the C stopped: {faults[:3]}')
        if not calls or int(calls[0].split()[1], 16) != slot:
            why.append(f'made in place {calls[0].split()[1] if calls else "?"}, simulator {slot}')
        different = [k for k, (a, b) in enumerate(zip(dumps, wanted)) if a != b]
        if len(dumps) != len(wanted) or different:
            n = different[0] if different else len(dumps)
            detail = ''
            if different:
                i = next(i for i, (x, y) in enumerate(zip(dumps[n], wanted[n])) if x != y)
                detail = f': sample {i} is {dumps[n][i]:#x}, simulator {wanted[n][i]:#x}'
            why.append(f'{len(different)} of {len(wanted)} blocks differ, the first is block {n}{detail}')
        if ram != want_ram:
            keys = sorted(set(ram) ^ set(want_ram) | {a for a in set(ram) & set(want_ram) if ram[a] != want_ram[a]})
            why.append(f'{len(keys)} words of the RAM differ at the end, e.g. ' + ', '.join(f'{a:#x}: {hex(ram[a]) if a in ram else "as it was"}, simulator {hex(want_ram[a]) if a in want_ram else "as it was"}' for a in keys[:5]))
        changed = sum(a != b for block, got in zip(wanted, dumps) for a, b in zip(sound, block)) if False else None
        moved = sum(1 for k, block in enumerate(wanted) if block != [v & M for v in sound[k * BLOCK:(k + 1) * BLOCK]])
        if why:
            bad += 1
            print(f'type {kind}: DIFFERS: ' + '; '.join(why))
        else:
            print(f'type {kind}: made in place {slot}; {args.blocks} blocks of {BLOCK} samples, every sample the simulator\'s ({moved} blocks changed by the effect); '
                  f'the RAM the same at the end ({len(want_ram)} words changed); {round(sum(steps) / len(steps))} instructions a block in the simulator; '
                  f'memory asked for: {len(harness.RECORDED['the_allocator'].asked)} pieces, {sum(harness.RECORDED['the_allocator'].asked)} bytes')
    return 1 if bad else 0


if __name__ == '__main__':
    raise SystemExit(main())
