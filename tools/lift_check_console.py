"""The application's console off the pedal, line for line: the translated C against the simulator, and against a pedal's record.

    python -B tools/lift_check_console.py BUILD OUT_FOLDER [--c-only] [--mode M] [--start] [--flash-from FILE] [--flash-to FILE]
                                          LINE [LINE ...]

A LINE that begins with @ names a file with a line in each row (tools/lift_library_lines.py writes one).

A line that the editor sends reaches the application at `tuner_and_control_records_console_line`, which cuts it at its first
space and asks, in turn, the text commands, the console commands and the dispatcher. What the application answers goes through
`command_services_console_send` (an address and a count of bytes), which here sends nothing and is written down on both sides.

The pedal is started as tools/lift_check_sound.py starts it (the two tasks to their first wait, the mode service, the output
callback four times), then each LINE is given, one after the other, on the same memory. Compared: the bytes of every answer,
and every word of the RAM at the end. An answer is also compared with the lines recorded from a pedal
(tests/data/pedal_answers.json) for the commands that are there and whose answer does not depend on what the pedal holds.

Where the console's side lets others run while it waits for the sound task, a block of silence goes through the sound path on
both sides, as sound goes on in a pedal (lift_check_sound.Tasks.poll, hr_script.c `between`).

The pedal's flash chip is there, empty, on both sides (lift_check_sound.Flash, hr_script.c): the driver's start, read, program
and erase are done on it, and the chip is compared at the end. --flash-to writes the chip as the simulator leaves it into a
file, and --flash-from begins with the chip of such a file on both sides: a pedal that kept something and is switched on again.

--start does, before the mode service, what the application's main task does when a pedal is switched on, in its order (START
below): the default of the high-pass, the start of the sound's processing, the load of the kept settings, HyperRig's own start
where the build has one, and the preset the pedal starts with. Left out of the main task's start: the registrations with the
system, the processor's clock and its record, Bluetooth and the USB link, the memory pool taken from the system's heap. Answered by hand and not run, besides the sound check's list:
see BY_HAND below. --c-only leaves the simulator out, which takes
minutes for a long answer: then nothing is compared but the pedal's record, and it is a look, not a check.

Runs on a PC (the C through WSL on Windows): not a test on a pedal or a Raspberry Pi."""
from __future__ import annotations

import argparse
import json
import shutil
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
import check_mini_panel as harness  # noqa: E402
import lift_check_effect as effect  # noqa: E402
import lift_check_functions as functions  # noqa: E402
import lift_check_sound as sound  # noqa: E402
import lift_listing  # noqa: E402

LINE, SEND = 'tuner_and_control_records_console_line', 'command_services_console_send'
BY_HAND = ()                                             # the console's own additions to the sound check's list
TEXT = sound.OUT + 0x400                                 # where a line stands, behind the frames
STEADY = ('PING', 'FXT')                                 # commands of the record whose answer is the same on any pedal of this build
# The main task's start, as far as it is the sound's and the kept things': each with its numbers; the last only where the build has it.
START = (('butterworth_table_butterworth_table', (55,)), ('clock_record_and_usb_link_dsp_start', ()), ('settings_load_settings_load', ()),
         ('hyperrig_features_start', ()), ('footswitch_events_startup_preset', ()))


def start_of(where):
    """The steps of START that this build has."""
    return tuple((name, numbers) for name, numbers in START if name in where)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('build', type=Path)
    parser.add_argument('out', type=Path)
    parser.add_argument('lines', nargs='+')
    parser.add_argument('--mode', type=int, default=2)
    parser.add_argument('--c-only', action='store_true')
    parser.add_argument('--start', action='store_true')
    parser.add_argument('--flash-from', type=Path)
    parser.add_argument('--flash-to', type=Path)
    args = parser.parse_args(argv)
    args.lines = [row for line in args.lines for row in (Path(line[1:]).read_text(encoding='ascii').splitlines() if line.startswith('@') else [line]) if row]
    elf = args.build / 'link/app.elf'
    program = lift_listing.Program(elf)
    panel, where = effect.pedal(args.build)
    cpu = panel.cpu
    at = sound.places(program, where)
    starts = start_of(where) if args.start else ()
    if sound.lift(elf, args.out, where, at, more=(LINE,) + tuple(name for name, _ in starts), hooks=(SEND,), by_hand=BY_HAND, flash=True):
        print('some function that the console reaches is not translated: see above')
        return 2
    harness.RECORDED.pop(SEND, None)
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
    tasks = sound.Tasks(panel, at)
    tasks.where = where                                  # blocks of silence go by where the console's side lets others run
    sent = []
    harness.RECORDED[SEND] = lambda a: sent.append(bytes(cpu.mem.read(a[0], min(a[1], 4096)))) or 0
    flash = sound.Flash(cpu, where)                      # empty: a pedal that never kept anything
    kept = args.flash_from.read_bytes() if args.flash_from else None
    if kept is not None and len(kept) != flash.SIZE:
        raise SystemExit(f'{args.flash_from} is not a chip of {flash.SIZE} bytes')
    script = [f'heap {effect.ALLOCATOR:x} {effect.HEAP:x} {effect.HEAP_END:x}',
              'turns ' + ' '.join(f'{at[k]:x}' for k in ('wait', 'post', 'semaphore', 'spin', 'work', 'idle', 'work', 'first', 'second', 'poll')),
              f'between {where["ram_callbacks_input_block"]:x} {where["ram_callbacks_output_block"]:x} {sound.IN:x} {sound.OUT:x} {sound.BETWEEN_STACK:x} {sound.BETWEEN_RETURN:x}',
              f'sends {where[SEND]:x}', flash.script(where),
              f'task 0 {where["audio_task_task"]:x} {sound.TASK_STACK:x}', f'task 1 {where["flash_helpers_second_task"]:x} {sound.SECOND_STACK:x}']
    if kept is not None:
        flash.bytes[:] = kept
        (args.out / 'flash-from.bin').write_bytes(kept)
        script.insert(script.index(flash.script(where)) + 1, 'flashfrom flash-from.bin')
    tasks.make(0, where['audio_task_task'], sound.TASK_STACK)
    tasks.make(1, where['flash_helpers_second_task'], sound.SECOND_STACK)

    def call(name, numbers, limit=40_000_000):
        script.append(f'call {where[name]:x} {len(numbers):x} ' + ' '.join(f'{n & sound.M:x}' for n in numbers))
        return None if args.c_only else panel.run(name, numbers, limit=limit)

    for n in (0, 1):
        script.append(f'resume {n:x}')
        if not args.c_only:
            tasks.turn(n, sound.ENTRIES[n])
    for name, numbers in starts:
        call(name, list(numbers), limit=400_000_000)
    call('mode_and_settings_mode_service', [args.mode])
    for _ in range(4):
        call('ram_callbacks_output_block', [0, sound.OUT, 8 * sound.FRAMES])
    wanted = []
    for line in args.lines:
        raw = line.encode('ascii') + bytes(1)
        raw = raw.ljust(max(256, len(raw) + 3 & ~3), bytes(1))    # a line and nothing of the line before it
        words = struct.unpack(f'<{len(raw) // 4}I', raw)
        if not args.c_only:
            cpu.mem.write(TEXT, raw)
        script.append(f'poke {TEXT:x} {len(words):x} ' + ' '.join(f'{w:x}' for w in words))
        del sent[:]
        steps = cpu.steps
        call(LINE, [TEXT])
        wanted.append(b''.join(sent))
        script.append('dump 0 0')                        # an empty answer that marks the line's end
        if not args.c_only:
            print(f'  {line[:60]}: {cpu.steps - steps} instructions in the simulator, {len(wanted[-1])} bytes answered', flush=True)
    script += ['flashsum', 'ram']
    (args.out / 'script.txt').write_bytes(('\n'.join(script) + '\n').encode('ascii'))
    functions.shell(f'cd {here} && timeout 120 ./hr_script image.bin script.txt > answers.txt; echo ran $?')
    lines = (args.out / 'answers.txt').read_text(encoding='ascii').splitlines()
    faults = [x for x in lines if x.startswith(('call', 'resume')) and not x.endswith(' -')]
    answers, current = [], b''
    for x in lines:
        if x.startswith('sent'):
            current += bytes.fromhex(x[5:])
        elif x.startswith('dump'):
            answers.append(current)
            current = b''
    record = json.loads((ROOT / 'tests/data/pedal_answers.json').read_text(encoding='utf-8'))
    bad = 0
    if faults:
        bad += 1
        print(f'the C stops: {faults[0][:160]}')
    if len(answers) != len(args.lines):
        bad += 1
        print(f'{len(answers)} lines were answered in the C, of {len(args.lines)}')
    for k, line in enumerate(args.lines[:len(answers)]):
        text = answers[k].decode('ascii', 'replace')
        shown = text.replace('\r', '').replace('\n', ' | ')[:150]
        notes = []
        if not args.c_only:
            if answers[k] == wanted[k]:
                notes.append("the simulator's bytes")
            else:
                bad += 1
                theirs = wanted[k].decode('ascii', 'replace').replace('\n', ' | ')[:150]
                notes.append(f'NOT the simulator\'s, which answers: {theirs}')
        word = line.split()[0]
        if word in record and word in STEADY and ' ' not in line:
            theirs = record[word] if isinstance(record[word], list) else [record[word]]
            mine = [x for x in text.replace('\r', '').split('\n') if x]
            if mine == theirs:
                notes.append(f"the pedal's record, {len(theirs)} lines")
            else:
                at_line = next((i for i, (a, b) in enumerate(zip(mine, theirs)) if a != b), min(len(mine), len(theirs)))
                notes.append(f'other than the pedal\'s record from line {at_line}: {mine[at_line][:70] if at_line < len(mine) else "nothing"!r}, the record {theirs[at_line][:70] if at_line < len(theirs) else "nothing"!r}')
        print(f'{line[:60]!r}: {len(answers[k])} bytes: {shown}' + (' [' + '; '.join(notes) + ']' if notes else ''))
    if not args.c_only:
        ram = {int(a, 16): int(v, 16) for a, v in (x.split(':') for x in ([x for x in lines if x.startswith('ram')] or ['ram'])[0].split()[1:])}
        after = effect.words_of(cpu.mem, effect.SPAN)
        want_ram = {a: v for a, v in after.items() if first.get(a, 0) != v and a < effect.RAM[1]}
        if ram != want_ram:
            bad += 1
            keys = sorted(a for a in set(ram) | set(want_ram) if ram.get(a) != want_ram.get(a))
            print(f'{len(keys)} words of the RAM differ at the end, e.g. ' + ', '.join(
                f'{a:#x}: {hex(ram[a]) if a in ram else "as it was"}, simulator {hex(want_ram[a]) if a in want_ram else "as it was"}' for a in keys[:4]))
        else:
            print(f'the RAM the same at the end ({len(want_ram)} words changed)')
        theirs = flash.summary()
        mine = tuple(int(v, 16) for v in ([x for x in lines if x.startswith('flash ')] or ['flash 0 0'])[0].split()[1:])
        if mine != theirs:
            bad += 1
            print(f'the flash differs at the end: {mine[0]} bytes written in the C, {theirs[0]} in the simulator')
        else:
            print(f'the flash the same at the end ({theirs[0]} bytes written)')
        if args.flash_to:
            args.flash_to.write_bytes(bytes(flash.bytes))
    return 1 if bad else 0


if __name__ == '__main__':
    raise SystemExit(main())
