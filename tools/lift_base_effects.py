"""The base's own effects as translated C for another machine: what platform/rpi/core/hrbase.c is built around.

    python -B tools/lift_base_effects.py BUILD OUT_FOLDER

BUILD is an output folder of tools/build_hyperrig_mini_image.py without --product. Into OUT_FOLDER go:

    lifted.c, lifted.h, hr_lift.h   the application's functions that making an effect, setting a parameter and playing a block
                                    reach, translated (tools/lift_listing.py); the services that the checks' simulated pedal
                                    answers by hand answer the same numbers
    base-image.bin                  the pedal's memory as the simulated pedal has it when it starts: records of an address, a
                                    length and that many bytes
    hr_base_table.h                 the addresses hrbase.c needs, and the effects by name with their parameters, from the list
                                    a pedal gave (tests/data/pedal_answers.json)

The translated C is the application's code in another form and keeps its licence and notice; it is made here and not kept in Git.
tools/lift_check_effect.py is what says that this C makes the application's samples: this tool only writes the files."""
from __future__ import annotations

import argparse
import json
import re
import shutil
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
import check_mini_panel as harness  # noqa: E402
import lift_check_effect as effect  # noqa: E402
import lift_listing  # noqa: E402

ENTRIES = ('effect_setup_create', 'effect_parameter_lifecycle_parameter_commit', 'effect_processing_dispatch')
ALLOCATOR, SAMPLES, HEAP, HEAP_END = effect.ALLOCATOR, effect.SAMPLES, effect.HEAP, effect.HEAP_END     # the check's, so that its samples are the rig's


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('build', type=Path)
    parser.add_argument('out', type=Path)
    args = parser.parse_args(argv)
    elf = args.build / 'link/app.elf'
    program = lift_listing.Program(elf)
    stubs = [f'{name}={effect.BY_HAND.get(name, answer or 0)}' for name, answer in harness.RECORDED.items() if name in program.functions and name != 'the_allocator']
    if lift_listing.main([str(elf), str(args.out), *ENTRIES] + [x for s in stubs for x in ('--stub', s)]):
        print('some function that these reach is not translated: see above')
        return 1
    shutil.copy(ROOT / 'tools/lift/hr_lift.h', args.out / 'hr_lift.h')
    panel, where = effect.pedal(args.build)
    cpu = panel.cpu
    cpu.mem.write(where['L01c32db0'] + 52, struct.pack('<I', ALLOCATOR))            # the allocator the application calls for an effect's memory
    span = effect.SPAN
    image = b''.join(struct.pack('<II', page << 12, 4096) + bytes(data) for page, data in sorted(cpu.mem.pages.items()) if span[0] <= page << 12 < span[1])
    (args.out / 'base-image.bin').write_bytes(image)
    answers = json.loads((ROOT / 'tests/data/pedal_answers.json').read_text(encoding='utf-8'))
    effects, current = [], None
    for line in answers['FXT']:
        m = re.fullmatch(r'FXT (\d+) (\S+) cost=(\d+)(?: .*)?', line)
        if m:
            current = {'type': int(m[1]), 'name': m[2], 'rows': []}
            effects.append(current)
            continue
        m = re.fullmatch(r'FXT\s+(\d+) (\S+) (-?\d+)\.\.(-?\d+) \((-?\d+)\)', line)
        if m and current is not None:
            current['rows'].append((int(m[1]), m[2], int(m[3]), int(m[4]), int(m[5])))
    lines = ['/* Written by tools/lift_base_effects.py: do not edit. */', '#ifndef HYPERRIG_BASE_TABLE_H', '#define HYPERRIG_BASE_TABLE_H',
             f'#define HR_BASE_OBJECTS {where["L01c2c220"]:#x}u          /* the effects\' objects, 480 bytes each */',
             f'#define HR_BASE_CLOCK {where["L01c1f7f0"] + 20:#x}u            /* the count of blocks of sound */',
             f'#define HR_BASE_ALLOCATOR {ALLOCATOR:#x}u', f'#define HR_BASE_SAMPLES {SAMPLES:#x}u', f'#define HR_BASE_HEAP {HEAP:#x}u', f'#define HR_BASE_HEAP_END {HEAP_END:#x}u',
             'struct hr_base_row { const char *name; int row, low, high, normal; };',
             'struct hr_base_effect { const char *name; int type; struct hr_base_row rows[7]; };',
             'static const struct hr_base_effect hr_base_effects[] = {']
    for e in effects:
        rows = ', '.join(f'{{ "{name}", {row}, {low}, {high}, {normal} }}' for row, name, low, high, normal in e['rows'])
        lines.append(f'    {{ "{e["name"]}", {e["type"]}, {{ {rows} }} }},')
    lines += ['};', '#endif', '']
    (args.out / 'hr_base_table.h').write_bytes('\n'.join(lines).encode('utf-8'))
    print(f'{len(effects)} effects in the table; the image is {len(image)} bytes; the files are in {args.out}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
