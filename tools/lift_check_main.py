"""The application's main task as the Pi runs it (platform/rpi/core/hrpedal.c), turn by turn against the simulator.

    python -B tools/lift_check_main.py BUILD TURNS_FOLDER [K ...]

BUILD is the built application the translation was made from (tools/lift_base_pedal.py BUILD OUT). TURNS_FOLDER is what
platform/rpi/tools/hr_main_try.c wrote: for each turn K the pedal's memory and flash just before the main task's turn and just
after it, its registers at both ends, and what the console sent in it. Each turn (or the ones named) is run again in the
checks' simulator (tools/check_mini_panel.py) from the same memory, flash and registers, up to the main task's next call of
the system's delay, and the memory below the code, the flash, the registers and what was sent are compared.

The simulator answers by hand what the translation answers by hand (lift_check_sound.lift's list, with lift_base_pedal's
NO_HARDWARE), the flash driver's five doings as lift_check_sound.Flash does, the application's milliseconds from the tick word,
the places where the application keeps the sound out (done, and the lock free), the system's "let others run" (nothing goes by
in a turn here) and the Bluetooth MIDI link (not listening, as hr_main_try has no MIDI way out). What the program does in a
form of its own, otherwise than the application, stops a turn and is said: the effects' pool, the time budget, the clock's
change, a post to the second task, the sound's own places. Such a turn is not compared.

Runs on a PC: not a test on a pedal or a Raspberry Pi."""
from __future__ import annotations

import argparse
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
import check_mini_panel as harness  # noqa: E402
import lift_base_pedal as base  # noqa: E402
import lift_check_console as console  # noqa: E402
import lift_check_effect as effect  # noqa: E402
import lift_check_sound as sound  # noqa: E402

CODE, PAGE = 0x02000000, 4096
# What the program does otherwise than the application: a turn that comes there is not compared.
OTHERWISE = (('pool_callbacks_pool_take', "the effects' pool"), ('pool_callbacks_pool_give', "the effects' pool"),
             ('audio_task_set_input', 'the time budget'), ('cpu_clock_set_clock_rate', "the clock's change"),
             (base.SUBMIT, "the capture's last stage"), (base.TRANSFORM, "the chip's transform"), ('the_allocator', "the effects' allocator"))


class Stop(Exception):
    pass


def chip(path):
    """The flash chip that hr_main_try wrote as its pages that are not all ones."""
    out = bytearray([255]) * sound.Flash.SIZE
    for page, data in pages(path).items():
        out[page * PAGE:(page + 1) * PAGE] = data
    return out


def pages(path):
    """The pages that hr_main_try wrote: {page number: bytes}."""
    data, out, at = Path(path).read_bytes(), {}, 0
    while at < len(data):
        address = struct.unpack_from('<I', data, at)[0]
        out[address // PAGE] = data[at + 4:at + 4 + PAGE]
        at += 4 + PAGE
    return out


def answered(panel, value=0):
    c = panel.cpu
    c.R[0], c.pc = value & 0xFFFFFFFF, c.rets
    return True


def prepare(build):
    """The simulated pedal of the build, with the services answered as the translation answers them."""
    panel, where = effect.pedal(build)
    harness.RECORDED.pop('phase3_p8_norflash_read', None)
    for name in list(harness.RECORDED):
        if name not in sound.SYSTEM and not callable(harness.RECORDED[name]):
            del harness.RECORDED[name]
    for name in sound.BY_HAND + console.BY_HAND + tuple(n for n in base.NO_HARDWARE if n in where):
        harness.RECORDED[name] = 0
    flash = sound.Flash(panel.cpu, where)
    said = bytearray()

    def send(p):
        c = p.cpu
        said.extend(c.mem.read(c.R[0], c.R[1]))
        return answered(p)

    def otherwise(why):
        def stop(p):
            raise Stop(why)
        return stop

    at = {where[name]: (lambda p: answered(p)) for name in (base.PAUSE, base.HOLD, base.TAKE, base.GIVE, sound.POLL)}
    at[where[console.SEND]] = send
    at[where[sound.WAIT]] = lambda p: answered(p)
    at[where[sound.POST]] = otherwise('a post of a semaphore (the second task would go on)')
    for name, why in OTHERWISE:
        if name in where:
            at[where[name]] = otherwise(why)
    link = dict(zip(base.MIDI_LINK, (0, 1, None)))
    for name, value in link.items():
        if name in where:
            at[where[name]] = (lambda p, v=value: answered(p, p.cpu.R[1] if v is None else v))
    panel.at = at
    return panel, where, flash, said


def compare(mine, theirs):
    """Where two runs of bytes differ, word by word."""
    return [k for k in range(0, len(mine), 4) if mine[k:k + 4] != theirs[k:k + 4]]


def turn(panel, where, flash, said, folder, k):
    cpu = panel.cpu
    if (folder / f'turn-{k}.waited').exists():
        blocks = (folder / f'turn-{k}.waited').read_text(encoding='ascii').strip()
        return f'turn {k}: not compared, it waited for the sound ({blocks} blocks went by in it)', True
    regs = struct.unpack('<40I', (folder / f'turn-{k}.regs').read_bytes())
    before, after = pages(folder / f'turn-{k}.before'), pages(folder / f'turn-{k}.after')
    for page in [p for p in cpu.mem.pages if p < CODE // PAGE]:
        del cpu.mem.pages[page]
    for page, data in before.items():
        cpu.mem.write(page * PAGE, data)
    cpu.cache = {a: v for a, v in cpu.cache.items() if a >= CODE}
    flash.bytes[:] = chip(folder / f'turn-{k}.flash')
    said.clear()
    cpu.R = list(regs[:16])
    cpu.sp, cpu.flags, cpu.rets, cpu.pc = regs[16], (regs[17] & 1) << 1, regs[19], regs[19]
    cpu.after_then, cpu.seq = None, 0
    panel.now = int.from_bytes(cpu.mem.read(where[base.SETTINGS] + base.TICKS, 4), 'little') * 10
    steps = cpu.steps
    try:
        panel.go(base.MAIN, limit=200_000_000, stop=where[base.DELAY])
    except Stop as why:
        return f'turn {k}: not compared, it comes to what the program does otherwise: {why} (after {cpu.steps - steps} instructions)', True
    rows, good = [f'turn {k}: {cpu.steps - steps} instructions in the simulator'], True
    differing = []
    for page in sorted(set(after) | {p for p in cpu.mem.pages if p < CODE // PAGE}):
        mine = after.get(page, bytes(PAGE))
        theirs = bytes(cpu.mem.read(page * PAGE, PAGE))
        if mine != theirs:
            differing += [page * PAGE + w for w in compare(mine, theirs)]
    if differing:
        good = False
        rows.append(f'  memory: {len(differing)} words differ, the first at ' + ', '.join(f'{a:#x}' for a in differing[:8]))
        for a in differing[:4]:
            mine = struct.unpack_from('<I', after.get(a // PAGE, bytes(PAGE)), a % PAGE)[0]
            rows.append(f'    {a:#x}: C {mine:#x}, simulator {int.from_bytes(cpu.mem.read(a, 4), "little"):#x}')
    else:
        rows.append('  memory below the code: the same')
    flash_after = chip(folder / f'turn-{k}.flash-after')
    if bytes(flash.bytes) != flash_after:
        good = False
        rows.append(f'  flash: {sum(1 for x, y in zip(flash.bytes, flash_after) if x != y)} bytes differ')
    else:
        rows.append('  flash: the same')
    theirs = list(cpu.R[1:16]) + [cpu.sp, cpu.rets]
    mine = list(regs[21:36]) + [regs[36], regs[39]]
    if theirs != mine:
        good = False
        names = [f'r{n}' for n in range(1, 16)] + ['sp', 'rets']
        rows.append('  registers differ: ' + ', '.join(f'{n} C {a:#x} simulator {b:#x}' for n, a, b in zip(names, mine, theirs) if a != b))
    else:
        rows.append('  registers r1 to r15, sp and rets at the next delay: the same')
    sent = (folder / f'turn-{k}.said').read_bytes()
    if bytes(said) != sent:
        good = False
        rows.append(f'  sent: C {sent[:120]!r}, simulator {bytes(said)[:120]!r}')
    else:
        rows.append(f'  sent: the same ({len(sent)} bytes)')
    return '\n'.join(rows), good


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('build', type=Path)
    parser.add_argument('turns', type=Path)
    parser.add_argument('which', type=int, nargs='*')
    args = parser.parse_args(argv)
    panel, where, flash, said = prepare(args.build)
    which = args.which or sorted(int(p.name.split('-')[1].split('.')[0]) for p in args.turns.glob('turn-*.regs'))
    bad = 0
    for k in which:
        text, good = turn(panel, where, flash, said, args.turns, k)
        print(text, flush=True)
        bad += not good
    print(f'{len(which) - bad} of {len(which)} turns as the simulator has them (or not compared, as said)')
    return 1 if bad else 0


if __name__ == '__main__':
    raise SystemExit(main())
