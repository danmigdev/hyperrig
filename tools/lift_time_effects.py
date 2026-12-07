"""How long a block of each effect takes as translated C on this machine, beside what the instructions take on the pedal.

    python -B tools/lift_time_effects.py FOLDER [--count N]

FOLDER is an output folder of tools/lift_check_effect.py: its translated C, and for each type the image and the session that makes
the effect and plays its first block. The C is built again for speed (the memory reached directly, -O2) and each effect's block
of 128 samples is run N times over. The pedal's time is the simulator's count of instructions for a block times the 2.1 cycles an
instruction that the firmware's own costs have, at 396 MHz. A block lasts 2,667 microseconds of sound.

A timing on one PC, of machine-written C that nobody has tuned: it says nothing of a Raspberry Pi."""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import lift_check_functions as functions  # noqa: E402


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('folder', type=Path)
    parser.add_argument('--count', type=int, default=20000)
    parser.add_argument('--log', type=Path, help="the log of the effects' check, for the instructions a block takes in the simulator")
    args = parser.parse_args(argv)
    here = functions.linux(args.folder)
    built = functions.shell(f'cd {here} && cc -O2 -std=c11 -DHR_MEMORY_DIRECT -ffp-contract=off -fno-strict-aliasing -w -o hr_fast hr_script.c lifted.c -lm 2>&1 | head -20; echo built')
    if 'error' in built.stdout.decode('utf-8', 'replace'):
        print(built.stdout.decode('utf-8', 'replace')[:2000])
        return 2
    steps = {}
    if args.log and args.log.exists():
        for m in re.finditer(r'type (\d+): made.*?; (\d+) instructions a block', args.log.read_text(encoding='utf-8')):
            steps[int(m[1])] = int(m[2])
    rows = []
    for script in sorted(args.folder.glob('script-*.txt'), key=lambda p: int(p.stem.split('-')[1])):
        kind = int(script.stem.split('-')[1])
        lines = script.read_text(encoding='ascii').splitlines()
        call = next(x for x in lines[1:] if x.startswith('call '))
        timed = lines[:lines.index(call) + 1] + ['time ' + call.split(' ', 1)[1] + f' {args.count:x}']
        (args.folder / f'time-{kind}.txt').write_bytes(('\n'.join(timed) + '\n').encode('ascii'))
        ran = functions.shell(f'cd {here} && ./hr_fast image-{kind}.bin time-{kind}.txt | grep ^time')
        said = ran.stdout.decode('ascii', 'replace').split()
        if len(said) >= 3 and said[2] == '-':
            rows.append((kind, float(said[1]) / 1000, steps.get(kind)))
        else:
            print(f'type {kind}: not timed ({" ".join(said)[:80]})')
    print('type   this PC, microseconds a block   the pedal, microseconds (instructions)   times faster')
    for kind, micro, count in rows:
        pedal = count * 2.1 / 396 if count else None
        print(f'{kind:4d}   {micro:10.2f}                      ' + (f'{pedal:8.1f} ({count})'.ljust(40) + f'{pedal / micro:6.0f}' if pedal else '-'))
    if rows:
        worst = max(rows, key=lambda r: r[1])
        print(f'the slowest here: type {worst[0]}, {worst[1]:.2f} microseconds of the 2,667 that a block of sound lasts')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
