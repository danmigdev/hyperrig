"""Translated functions of the application against the simulator, each from the same registers and the same memory.

    python -B tools/lift_check_functions.py BUILD/link/app.elf OUT_FOLDER FUNCTION [FUNCTION ...] [--cases N] [--floats] [--limit STEPS]

The functions and everything they call are translated (tools/lift_listing.py) into OUT_FOLDER and built with the C compiler of
the machine (on Windows the one of WSL) around tools/lift/hr_harness.c. Each case gives a function random registers (with
--floats: numbers with a point in r0 to r3) on the memory of the built firmware; the simulator of the checks (tools/mini_sim.py)
runs the same call. Compared: the sixteen registers, sp, and every word of the RAM that changed, the stack included. A case in
which the simulator stops (an address that is none, too many steps) is left out and counted.

This says that the C does what the instructions do. It runs on a PC; it says nothing of a pedal."""
from __future__ import annotations

import argparse
import os
import random
import shutil
import struct
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import lift_listing  # noqa: E402
import mini_sim as sim  # noqa: E402

M = 0xFFFFFFFF
RAM = (0x01C00000, 0x01C80000)


def linux(path):
    path = Path(path).resolve()
    return path.as_posix() if os.name != 'nt' else f'/mnt/{path.drive[0].lower()}{path.as_posix()[2:]}'


def shell(command, timeout=1800):
    argv = ['sh', '-c', command] if os.name != 'nt' else ['wsl', '-e', 'sh', '-c', command]
    return subprocess.run(argv, capture_output=True, timeout=timeout)


class Watched(sim.Memory):
    """The memory, with the words that were written."""

    def __init__(self):
        super().__init__()
        self.written = set()

    def write(self, a, data):
        for k in range(len(data)):
            self.written.add((a + k) & ~3 & M)
        super().write(a, data)


class CPU(sim.CPU):
    """The simulator, without the one word that upstream's models of the forms that move sp report under the stack: the address of
    the instruction itself, which is the hardware test's runner's and not the instruction's (tools/lift_check_rules.py)."""

    def effect(self, insn, raw, pc, size, R):
        result = super().effect(insn, raw, pc, size, R)
        mem = result[0].get('mem')
        for a in list(mem or ()):
            if (int(a, 16) if isinstance(a, str) else a) & M == (self.sp - 4) & M and mem[a] & M == pc:
                del mem[a]
        return result


def number(rng, floats):
    if floats:
        return struct.unpack('<I', struct.pack('<f', rng.choice((0.0, 1.0, -1.0, 0.5, 2.0, rng.uniform(-8, 8), rng.uniform(-1e3, 1e3), rng.uniform(0, 1)))))[0]
    return rng.choice((0, 1, 2, 7, 0x7FFFFFFF, 0x80000000, 0xFFFFFFFF, rng.getrandbits(32), rng.getrandbits(16), rng.getrandbits(8)))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('elf', type=Path)
    parser.add_argument('out', type=Path)
    parser.add_argument('functions', nargs='+')
    parser.add_argument('--cases', type=int, default=50)
    parser.add_argument('--floats', action='store_true')
    parser.add_argument('--limit', type=int, default=400_000)
    args = parser.parse_args(argv)
    if lift_listing.main([str(args.elf), str(args.out), *args.functions]):
        print('not every function was translated: the comparison is of those that were')
    program = lift_listing.Program(args.elf)
    data = args.elf.read_bytes()
    rng = random.Random(5)
    lines, wanted, left_out = [], [], 0
    for name in args.functions:
        address = program.functions[name]
        for _ in range(args.cases):
            cpu = CPU()
            cpu.mem = Watched()
            cpu.load_elf(data)
            cpu.mem.written.clear()
            before = {}
            R = [number(rng, args.floats and k < 4) for k in range(16)]
            cpu.R, cpu.sp, cpu.rets, cpu.pc, cpu.flags = list(R), sim.STACK_TOP, sim.RETURN, address, 0
            try:
                start = cpu.steps
                while cpu.pc != sim.RETURN:
                    cpu.step()
                    if cpu.steps - start > args.limit:
                        raise RuntimeError('too many steps')
            except (RuntimeError, sim.Misaligned, KeyError, ValueError, ZeroDivisionError, IndexError):
                left_out += 1
                continue
            words = {}
            for a in sorted(cpu.mem.written):
                if RAM[0] <= a < RAM[1]:
                    words[a] = int.from_bytes(cpu.mem.read(a, 4), 'little')
            lines.append(f'{address:x} ' + ' '.join(f'{v:x}' for v in R) + f' {sim.STACK_TOP:x} {sim.RETURN:x}')
            wanted.append((name, R, list(cpu.R), cpu.sp, words))
    shutil.copy(ROOT / 'tools/lift/hr_lift.h', args.out / 'hr_lift.h')
    shutil.copy(ROOT / 'tools/lift/hr_harness.c', args.out / 'hr_harness.c')
    (args.out / 'cases.txt').write_bytes(('\n'.join(lines) + '\n').encode('ascii'))
    here = linux(args.out)
    built = shell(f'cd {here} && cc -O2 -std=c11 -DHR_MEMORY_DIRECT -ffp-contract=off -fno-strict-aliasing -w -o hr_harness hr_harness.c lifted.c -lm 2>&1 | head -30 && ./hr_harness image.bin cases.txt > answers.txt; echo done $?')
    said = built.stdout.decode('utf-8', 'replace')
    if 'error' in said or not (args.out / 'answers.txt').exists():
        print(said[:3000])
        return 2
    answers = (args.out / 'answers.txt').read_text(encoding='ascii', errors='replace').splitlines()
    if len(answers) != len(wanted):
        print(f'{len(answers)} answers for {len(wanted)} cases: {said[-400:]}')
        return 2
    first = lift_listing.Program(args.elf)
    image = {}
    for base, section in first.sections:
        for k in range(0, len(section) - 3, 4):
            image[base + k] = int.from_bytes(section[k:k + 4], 'little')
    bad = {}
    for line, (name, R, regs, sp, words) in zip(answers, wanted):
        parts = line.split(' ')
        got = [int(x, 16) for x in parts[1:18]]
        changed = {int(a, 16): int(v, 16) for a, v in (x.split(':') for x in parts[18:] if ':' in x and x[0] in '0123456789abcdef' and x.count(':') == 1 and ' ' not in x)}
        fault = line.rsplit(' ', 1)[1] if not line.endswith(' -') else None
        want = {a: v for a, v in words.items() if image.get(a, 0) != v}
        why = []
        if fault or 'not translated' in line or 'fell off' in line or 'beyond its table' in line:
            why.append('the C stopped: ' + line.split(' ', 18 + len(changed))[-1][:120])
        if got[:16] != regs:
            why.append('registers ' + ', '.join(f'r{k}: {got[k]:#x}, simulator {regs[k]:#x}' for k in range(16) if got[k] != regs[k]))
        if got[16] != sp:
            why.append(f'sp {got[16]:#x}, simulator {sp:#x}')
        if changed != want:
            keys = sorted(set(changed) ^ set(want) | {a for a in set(changed) & set(want) if changed[a] != want[a]})
            why.append('memory ' + ', '.join(f'{a:#x}: {changed.get(a, "as it was") if a not in changed else hex(changed[a])}, simulator {hex(want[a]) if a in want else "as it was"}' for a in keys[:6]))
        if why:
            bad.setdefault(name, []).append(f'in {[hex(x) for x in R[:6]]}...: ' + '; '.join(why))
    tried = {}
    for name, *_ in wanted:
        tried[name] = tried.get(name, 0) + 1
    print(f'{len(tried)} functions, {len(wanted)} cases compared ({left_out} left out, where the simulator stops): {len(tried) - len(bad)} functions agree in every case, {len(bad)} do not')
    for name, cases in bad.items():
        print(f'  {name}: {len(cases)} of {tried[name]} cases, e.g. {cases[0][:560]}')
    return 1 if bad else 0


if __name__ == '__main__':
    raise SystemExit(main())
