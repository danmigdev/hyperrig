"""The application's sound task off the pedal, block for block: the translated C against the simulator.

    python -B tools/lift_check_sound.py BUILD OUT_FOLDER [--blocks N] [--mode M] [--effects TYPE ...] [--no-prime]

On the pedal the sound goes like this: the converter's interrupt hands a block of frames to `ram_callbacks_input_block`, which
puts its samples into a ring of four blocks and wakes the sound task; `audio_task_task`, which never returns, makes the block
and waits again at the system's wait; the other direction's interrupt takes frames from `ram_callbacks_output_block`. Here both
sides do exactly that by hand, on the same memory: the task has registers and a stack of its own and stops where it waits; a
block is the input callback, the task from its wait to its next wait, the output callback. Before the first block the mode
service (`mode_and_settings_mode_service`) is run, as the pedal's start runs it, with the pedal's system and the sound hardware
answered by hand (BY_HAND below: each answers 0 and does nothing).

Compared: the frames that the output callback gives for every block, and every word of the RAM at the end. The chip's registers
are memory on both sides (what was stored is read back, 0 before): the timer the task reads never moves, so no block is ever
late; what the task does when one is, is not tried here.

--effects makes effects first, each at its defaults, as the effects' check does. Without --no-prime the output callback is
called four times before the first block, which is what it counts before it begins to give frames: then a block's frames come
out at once and not four blocks later.

Runs on a PC (the C through WSL on Windows): not a test on a pedal or a Raspberry Pi and no audio test."""
from __future__ import annotations

import argparse
import shutil
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
import check_mini_panel as harness  # noqa: E402
import lift_check_effect as effect  # noqa: E402
import lift_check_functions as functions  # noqa: E402
import lift_listing  # noqa: E402

ENTRIES = ('audio_task_task', 'ram_callbacks_input_block', 'ram_callbacks_output_block', 'mode_and_settings_mode_service', 'effect_setup_create')
WAIT = 'L02040d34'                                       # the system's wait, with the task's semaphore: the task stops here
# The pedal's system and its sound hardware, answered with 0: making a semaphore, starting a timer, making a task, the
# semaphore's reset, the clock of the converter before and after, the two registrations of the callbacks, the interrupt's
# registration, the start of the converter's link, the semaphore's post, and the serial link's "is there a listener".
BY_HAND = ('L0203fdba', 'ram_callbacks_timer_start', 'phase3_p3_task_create', 'L02040804', 'hyperrig_mini_g_audio_pre_current_clock', 'hyperrig_mini_g_audio_post',
           'mode_and_settings_first_callbacks', 'mode_and_settings_second_callbacks', 'storage_platform_register', 'audio_link_start_link_start', 'L020403ee',
           'flash_helpers_move_interrupts', 'flash_helpers_park_request', 'phase3_p4_cdc_ready')
IN, OUT, TASK_STACK, FRAMES = effect.SAMPLES, effect.SAMPLES + 0x400, 0x01C7F000, 128
M = 0xFFFFFFFF


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('build', type=Path)
    parser.add_argument('out', type=Path)
    parser.add_argument('--blocks', type=int, default=12)
    parser.add_argument('--mode', type=int, default=1)
    parser.add_argument('--effects', type=int, nargs='*', default=[])
    parser.add_argument('--no-prime', action='store_true')
    args = parser.parse_args(argv)
    elf = args.build / 'link/app.elf'
    program = lift_listing.Program(elf)
    panel, where = effect.pedal(args.build)
    cpu = panel.cpu
    for name in BY_HAND:
        if name not in where:
            raise SystemExit(f'{name} is no symbol of {elf}')
        harness.RECORDED[name] = 0
    stubs = [f'{name}={effect.BY_HAND.get(name, answer or 0)}' for name, answer in harness.RECORDED.items() if name in where and not callable(answer)]
    if lift_listing.main([str(elf), str(args.out), *ENTRIES, '--hook', WAIT] + [x for s in stubs for x in ('--stub', s)]):
        print('some function that the sound reaches is not translated: see above')
        return 2
    shutil.copy(ROOT / 'tools/lift/hr_lift.h', args.out / 'hr_lift.h')
    shutil.copy(ROOT / 'tools/lift/hr_script.c', args.out / 'hr_script.c')
    here = functions.linux(args.out)
    built = functions.shell(f'cd {here} && cc -O2 -std=c11 -ffp-contract=off -fno-strict-aliasing -w -o hr_script hr_script.c lifted.c -lm 2>&1 | head -30; echo built $?')
    said = built.stdout.decode('utf-8', 'replace')
    if 'error' in said:
        print(said[:3000])
        return 2

    first = effect.words_of(cpu.mem, effect.SPAN)
    image = b''.join(struct.pack('<II', page << 12, 4096) + bytes(data) for page, data in sorted(cpu.mem.pages.items()) if effect.SPAN[0] <= page << 12 < effect.SPAN[1])
    (args.out / 'image.bin').write_bytes(image)
    script = [f'heap {effect.ALLOCATOR:x} {effect.HEAP:x} {effect.HEAP_END:x}']
    state = where['L01c26890']
    word = lambda a: int.from_bytes(cpu.mem.read(a, 4), 'little')

    def call(name, numbers, limit=4_000_000):
        script.append(f'call {where[name]:x} {len(numbers):x} ' + ' '.join(f'{n & M:x}' for n in numbers))
        return panel.run(name, numbers, limit=limit)

    def keep():
        return (list(cpu.R), cpu.flags, cpu.sp, cpu.rets, cpu.pc, cpu.after_then, cpu.seq)

    def give(kept):
        cpu.R, cpu.flags, cpu.sp, cpu.rets, cpu.pc, cpu.after_then, cpu.seq = list(kept[0]), *kept[1:]

    made = []
    for kind in args.effects:
        place = call('effect_setup_create', [0, 99, kind])
        made.append(place)
        if place is None or place & 0x80000000:
            print(f'type {kind}: the application does not make it here ({place})')
            return 2
    # the task from its beginning to its first wait
    script += [f'task {where["audio_task_task"]:x} {TASK_STACK:x} {where[WAIT]:x}', 'resume']
    task = ([0] * 16, 0, TASK_STACK, harness.sim.RETURN, where['audio_task_task'], None, 0)

    def turn(first=False):
        """The task from where it is to its next wait. The callbacks' side has registers of its own, as in the C, and gets them back."""
        nonlocal task
        script.append('resume')
        mine = keep()
        give(task)
        if not first:
            cpu.R[0], cpu.pc = 0, cpu.rets              # the wait is over
        before = cpu.steps
        panel.go('audio_task_task', limit=60_000_000, stop=where[WAIT])
        task = keep()
        give(mine)
        return cpu.steps - before

    del script[-1]                                      # the turn says its own resume
    turn(first=True)
    answered = call('mode_and_settings_mode_service', [args.mode])
    if answered:
        print(f'the mode service answers {answered}')
        return 2
    if not args.no_prime:
        for _ in range(4):
            call('ram_callbacks_output_block', [0, OUT, 8 * FRAMES])
    sound = effect.signal(args.blocks)
    wanted, steps = [], []
    for k in range(args.blocks):
        block = sound[k * FRAMES:(k + 1) * FRAMES]
        frames = [w for v in block for w in (v & M, 0)]
        cpu.mem.write(IN, struct.pack(f'<{2 * FRAMES}I', *frames))
        script.append(f'poke {IN:x} {2 * FRAMES:x} ' + ' '.join(f'{w:x}' for w in frames))
        call('ram_callbacks_input_block', [0, IN, 8 * FRAMES])
        steps.append(turn())
        cpu.mem.write(OUT, bytes(8 * FRAMES))
        script.append(f'poke {OUT:x} {2 * FRAMES:x} ' + ' '.join('0' for _ in range(2 * FRAMES)))
        call('ram_callbacks_output_block', [0, OUT, 8 * FRAMES])
        wanted.append(list(struct.unpack(f'<{2 * FRAMES}I', cpu.mem.read(OUT, 8 * FRAMES))))
        script.append(f'dump {OUT:x} {2 * FRAMES:x}')
    script.append('ram')
    (args.out / 'script.txt').write_bytes(('\n'.join(script) + '\n').encode('ascii'))
    functions.shell(f'cd {here} && ./hr_script image.bin script.txt > answers.txt; echo ran $?')
    lines = (args.out / 'answers.txt').read_text(encoding='ascii').splitlines()
    faults = [x for x in lines if x.startswith(('call', 'resume')) and not x.endswith(' -')]
    dumps = [[int(v, 16) for v in x.split()[1:]] for x in lines if x.startswith('dump')]
    ram = {int(a, 16): int(v, 16) for a, v in (x.split(':') for x in ([x for x in lines if x.startswith('ram')] or ['ram'])[0].split()[1:])}
    after = effect.words_of(cpu.mem, effect.SPAN)
    want_ram = {a: v for a, v in after.items() if first.get(a, 0) != v and a < effect.RAM[1]}
    why = []
    if faults:
        why.append(f'the C stops: {faults[0][:120]}')
    if len(dumps) != len(wanted):
        why.append(f'{len(dumps)} blocks came out of the C, {len(wanted)} of the simulator')
    different = [k for k, (a, b) in enumerate(zip(dumps, wanted)) if a != b]
    if different:
        k = different[0]
        i = next(i for i, (x, y) in enumerate(zip(dumps[k], wanted[k])) if x != y)
        why.append(f'{len(different)} blocks differ, the first is block {k}: word {i} is {dumps[k][i]:#x}, the simulator\'s {wanted[k][i]:#x}')
    if ram != want_ram:
        keys = sorted(a for a in set(ram) | set(want_ram) if ram.get(a) != want_ram.get(a))
        why.append(f'{len(keys)} words of the RAM differ at the end, e.g. ' + ', '.join(
            f'{a:#x}: {hex(ram[a]) if a in ram else "as it was"}, simulator {hex(want_ram[a]) if a in want_ram else "as it was"}' for a in keys[:4]))
    left = [[v - (1 << 24) if v & 0x800000 else v for v in block[0::2]] for block in wanted]
    same_as_in = sum(1 for k, block in enumerate(left) if block == [max(-(1 << 23), min((1 << 23) - 1, v)) for v in sound[k * FRAMES:(k + 1) * FRAMES]])
    silent = sum(1 for block in left if not any(block))
    what = f'effects {args.effects} in places {made}' if args.effects else 'no effect'
    if why:
        print(f'mode {args.mode}, {what}: DIFFERS: ' + '; '.join(why))
        return 1
    print(f'mode {args.mode}, {what}: {args.blocks} blocks, every frame the simulator\'s ({same_as_in} blocks came out as they went in, {silent} silent); '
          f'the RAM the same at the end ({len(want_ram)} words changed); {round(sum(steps) / len(steps))} instructions a block in the simulator; '
          f'blocks written {word(state + 380)}, read {word(state + 384)}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
