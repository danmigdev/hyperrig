"""The application's sound path off the pedal, block for block: the translated C against the simulator.

    python -B tools/lift_check_sound.py BUILD OUT_FOLDER [--blocks N] [--mode M] [--effects TYPE ...] [--no-prime]

On the pedal the sound goes like this. The converter's interrupt hands a block of frames to `ram_callbacks_input_block`, which
puts its samples into a ring of four blocks and wakes the sound task. `audio_task_task`, which never returns, makes the block
and waits again at the system's wait. The other direction's interrupt takes frames from `ram_callbacks_output_block`. In the
playing mode the capture is computed by two: the sound task leaves a word of work for a helper (`capture_async_worker`, which a
second task, `flash_helpers_second_task`, runs while it is asked to), does its own half and spins until the helper has set the
word to 0.

Here both sides do exactly that by hand, on the same memory, one thing at a time as on one core. Each task has registers and a
stack of its own. Who runs is decided at four places and nowhere else (the C: tools/lift/hr_script.c; the simulator: Tasks
below):
- the system's wait: the task gives way to whoever let it go on;
- the system's post of the second task's semaphore: that task, if it waits, goes on at once, until it gives way;
- the place where the sound task spins for the helper: if the word of work is not 0 and the helper idles, the helper goes on;
- the place where the helper looks for work: if there is none, it gives way.
A block is: the input callback, the sound task from its wait to its next wait (with the helper's turns inside), the output
callback. Before the first block the mode service (`mode_and_settings_mode_service`) is run, as the pedal's start runs it, with
the pedal's system and the sound hardware answered by hand (BY_HAND below: each answers 0 and does nothing).

Compared: the frames that the output callback gives for every block, and every word of the RAM at the end. The chip's registers
are memory on both sides (what was stored is read back, 0 before): the timer the task reads never moves, so no block is ever
late; what the task does when one is, is not tried here.

--effects makes effects after the mode service, each at its defaults, in the first path (`effect_setup_create(0, 99, TYPE)`,
which is what the console's FXA calls). Mode 1 passes the sound through and runs no effect; mode 2 is the playing mode: it
starts the DSP and runs the capture and the chain. Without --no-prime the output callback is called four times before the first
block, which is what it counts before it begins to give frames: then a block's frames come out at once and not four blocks
later.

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

ENTRIES = ('audio_task_task', 'flash_helpers_second_task', 'ram_callbacks_input_block', 'ram_callbacks_output_block', 'mode_and_settings_mode_service',
           'effect_setup_create')
WAIT, POST = 'L02040d34', 'L020403ee'                    # the system's wait and post of a semaphore
# The pedal's system and its sound hardware, answered with 0: making a semaphore, starting a timer, making a task, the
# semaphore's reset, the clock of the converter before and after, the two registrations of the callbacks, the interrupt's
# registration, the start of the converter's link, the moving of the interrupts, the serial link's "is there a listener", the
# hold and the pause of the sound (which wait for the sound task to answer: here it is always between two blocks when they
# are asked), the system's "let others run" and its "which task is this".
BY_HAND = ('L0203fdba', 'ram_callbacks_timer_start', 'phase3_p3_task_create', 'L02040804', 'hyperrig_mini_g_audio_pre_current_clock', 'hyperrig_mini_g_audio_post',
           'mode_and_settings_first_callbacks', 'mode_and_settings_second_callbacks', 'storage_platform_register', 'audio_link_start_link_start',
           'flash_helpers_move_interrupts', 'phase3_p4_cdc_ready', 'dispatch_helpers_audio_hold', 'audio_pause_pause_audio', 'L0203ea6e', 'L02040850')
# Of what the checks' simulated pedal answers by hand (check_mini_panel.RECORDED, made for the checks of the switches and the
# console), only these are the pedal's system or its hardware and stay answered here: the notification to the editor, the
# interrupts' gate, Bluetooth, the time, the converter of the switches, the pins, the flash's read, the system's delay. The rest
# of that list is the application's own doing, and here the application does it.
SYSTEM = ('storage_coordination_notify', 'storage_coordination_irq_enter', 'storage_coordination_irq_leave', 'console_helpers_ble_advertise', 'console_helpers_ble_drop',
          'L0204c744', 'console_helpers_now_ms', 'footswitch_events_adc_read', 'phase3_p5_gpio_set_die', 'L02004ad6', 'phase3_p5_gpio_set_pull_up',
          'phase3_p5_gpio_set_pull_down', 'phase3_p8_norflash_read', 'L0203feb8')
# Where the tasks take turns, and what is looked at there: (function, the instruction, what the next one begins with). A build
# has the instruction once in the function, wherever it stands: a product build has it elsewhere than the application alone.
SPIN = ('capture_async_run', 'r0 = [r13+8]', 'if (r0 == 0) goto')        # the sound task spins until the helper's word of work is 0
IDLE = ('capture_async_worker', 'r0 = [r6+8]', 'if (r0 == 0) goto')      # the helper looks for work
WORK = ('L01c2bff0', 8, 16, 24)                          # the word of work, and two counts that differ when a job was posted
SEMAPHORE = ('L01c26890', 3588)                          # the second task's
IN, OUT, FRAMES = effect.SAMPLES, effect.SAMPLES + 0x400, 128
TASK_STACK, SECOND_STACK = 0x01C7F000, 0x01C7D000        # the tops; the callbacks have the simulator's own stack under them
M = 0xFFFFFFFF


def places(program, where):
    """The addresses of the turns in this build: the two instructions are looked for by what they are."""
    out = {}
    for key, (name, text, then) in (('spin', SPIN), ('idle', IDLE)):
        at, end, found, before = where[name], program.end_of(where[name]), [], None
        while at < end:
            size, here = program.decode(at)[2:]
            if before is not None and before[1] == text and here.startswith(then):
                found.append(before[0])
            before = (at, here)
            at += size
        if len(found) != 1:
            raise SystemExit(f'{name}: `{text}` before `{then}` stands there {len(found)} times, not once: this build is not like the one the turns were read from')
        out[key] = found[0]
    base = where[WORK[0]]
    out.update(wait=where[WAIT], post=where[POST], semaphore=where[SEMAPHORE[0]] + SEMAPHORE[1], work=base + WORK[1], first=base + WORK[2], second=base + WORK[3])
    return out


class Tasks:
    """The turns of the tasks in the simulator: the same four rules as hr_script.c has for the C."""

    def __init__(self, panel, at):
        self.panel, self.cpu, self.at = panel, panel.cpu, at
        self.kept, self.let_by, self.waits, self.idles, self.running, self.top = {}, {}, set(), set(), 'script', None
        panel.at = {at['wait']: self.wait, at['post']: self.post, at['spin']: self.spin, at['idle']: self.idle}

    def word(self, address):
        return int.from_bytes(self.cpu.mem.read(address, 4), 'little')

    def keep(self):
        c = self.cpu
        return (list(c.R), c.flags, c.sp, c.rets, c.pc, c.after_then, c.seq)

    def switch(self, to):
        c = self.cpu
        self.kept[self.running] = self.keep()
        k = self.kept[to]
        c.R, c.flags, c.sp, c.rets, c.pc, c.after_then, c.seq = list(k[0]), *k[1:]
        self.running = to
        if c.pc in self.panel.at:
            self.panel.skip = c.pc                      # it was asked there before it gave way: the instruction itself comes now

    def make(self, n, entry, stack):
        self.kept[n] = ([0] * 16, 0, stack, harness.sim.RETURN, entry, None, 0)

    def go_on(self, n):
        self.let_by[n] = self.running
        self.waits.discard(n)
        self.idles.discard(n)
        self.switch(n)

    def give_way(self):
        back = self.let_by[self.running]
        self.switch(back)
        if back == 'script' and self.top is not None:
            self.top = None
            self.panel.halt = True                      # the script's `resume` is over

    def turn(self, n, name, limit=60_000_000):
        """Task n from where it is until it gives way to the script. The steps it took, with the helper's."""
        before = self.cpu.steps
        self.top = n
        self.go_on(n)
        self.panel.go(name, limit=limit, stop=-1)
        return self.cpu.steps - before

    # what the simulated pedal asks before the instruction at these addresses; True: the processor was moved
    def wait(self, panel):
        c = self.cpu
        c.R[0], c.pc = 0, c.rets                        # where it goes on when the wait is over
        if self.running != 'script':
            self.waits.add(self.running)
            self.give_way()
        return True

    def post(self, panel):
        c = self.cpu
        semaphore = c.R[0]
        c.R[0], c.pc = 0, c.rets
        if semaphore == self.at['semaphore'] and 1 in self.kept and 1 in self.waits and self.running != 1:
            self.go_on(1)
        return True

    def spin(self, panel):
        if self.word(self.at['work']) and 1 in self.idles and self.running != 1:
            self.go_on(1)
            return True
        return False

    def idle(self, panel):
        if self.running == 1 and not self.word(self.at['work']) and self.word(self.at['first']) == self.word(self.at['second']):
            self.idles.add(1)
            self.give_way()
            return True
        return False


def lift(elf, out, where, at, more=(), hooks=(), by_hand=()):
    """The translated C of the sound path for this check, with the tasks' turns left to the program that runs it. more: entries
    beside the sound's; hooks: functions left to that program too; by_hand: more that answers 0."""
    for name in list(harness.RECORDED):
        if name not in SYSTEM and not callable(harness.RECORDED[name]):
            del harness.RECORDED[name]
    for name in BY_HAND + tuple(by_hand):
        if name not in where:
            raise SystemExit(f'{name} is no symbol of {elf}')
        harness.RECORDED[name] = 0
    stubs = [f'{name}={effect.BY_HAND.get(name, answer or 0)}' for name, answer in harness.RECORDED.items() if name in where and not callable(answer)]
    stubs = [s for s in stubs if s.split('=')[0] not in hooks]
    return lift_listing.main([str(elf), str(out), *ENTRIES, *more, '--follow-addresses', '--hook', WAIT, '--hook', POST, '--hook-at', hex(at['spin']), '--hook-at', hex(at['idle'])]
                             + [x for h in hooks for x in ('--hook', h)]
                             + [x for s in stubs for x in ('--stub', s)])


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
    at = places(program, where)
    if lift(elf, args.out, where, at):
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
    tasks = Tasks(panel, at)
    script = [f'heap {effect.ALLOCATOR:x} {effect.HEAP:x} {effect.HEAP_END:x}',
              'turns ' + ' '.join(f'{at[k]:x}' for k in ('wait', 'post', 'semaphore', 'spin', 'work', 'idle', 'work', 'first', 'second')),
              f'task 0 {where["audio_task_task"]:x} {TASK_STACK:x}', f'task 1 {where["flash_helpers_second_task"]:x} {SECOND_STACK:x}']
    tasks.make(0, where['audio_task_task'], TASK_STACK)
    tasks.make(1, where['flash_helpers_second_task'], SECOND_STACK)
    state = where['L01c26890']
    word = tasks.word

    def call(name, numbers, limit=6_000_000):
        script.append(f'call {where[name]:x} {len(numbers):x} ' + ' '.join(f'{n & M:x}' for n in numbers))
        return panel.run(name, numbers, limit=limit)

    def turn(n):
        script.append(f'resume {n:x}')
        return tasks.turn(n, ENTRIES[n])

    turn(0)                                             # each task from its beginning to its first wait
    turn(1)
    answered = call('mode_and_settings_mode_service', [args.mode])
    if answered:
        print(f'the mode service answers {answered}')
        return 2
    if not args.no_prime:
        for _ in range(4):
            call('ram_callbacks_output_block', [0, OUT, 8 * FRAMES])
    # The effects are made now, while the sound task waits between two blocks: the start of the DSP, which the mode service does
    # for mode 2, takes away what was made before it. The console's FXA does the same between a pause and a resume of the sound.
    made = []
    for kind in args.effects:
        place = call('effect_setup_create', [0, 99, kind])
        made.append(place)
        if place is None or place & 0x80000000:
            print(f'type {kind}: the application does not make it here ({place})')
            return 2
    sound = effect.signal(args.blocks)
    wanted, steps = [], []
    for k in range(args.blocks):
        block = sound[k * FRAMES:(k + 1) * FRAMES]
        frames = [w for v in block for w in (v & M, 0)]
        cpu.mem.write(IN, struct.pack(f'<{2 * FRAMES}I', *frames))
        script.append(f'poke {IN:x} {2 * FRAMES:x} ' + ' '.join(f'{w:x}' for w in frames))
        call('ram_callbacks_input_block', [0, IN, 8 * FRAMES])
        steps.append(turn(0))
        cpu.mem.write(OUT, bytes(8 * FRAMES))
        script.append(f'poke {OUT:x} {2 * FRAMES:x} ' + ' '.join('0' for _ in range(2 * FRAMES)))
        call('ram_callbacks_output_block', [0, OUT, 8 * FRAMES])
        wanted.append(list(struct.unpack(f'<{2 * FRAMES}I', cpu.mem.read(OUT, 8 * FRAMES))))
        script.append(f'dump {OUT:x} {2 * FRAMES:x}')
        print(f'  block {k}: {steps[-1]} instructions in the simulator', flush=True)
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
