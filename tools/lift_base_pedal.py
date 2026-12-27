"""The application's sound path and its console as C for another machine: the sound task and the second task with the capture's
helper, the two callbacks, the mode service, the making and setting of effects, and the console's line, with the memory at the
start and a table of addresses.

    python -B tools/lift_base_pedal.py BUILD OUT_FOLDER

BUILD is a built application (tools/build_hyperrig_mini_image.py, without --product). OUT_FOLDER gets:
- lifted.c, lifted.h, hr_lift.h: the translated C of everything those entries reach, callbacks included; the pedal's system and
  its sound hardware answer 0 (the list of tools/lift_check_sound.py), and the four places where the tasks take turns are left
  to the program that runs the C (hr_hook);
- base-image.bin: the memory as the checks' simulated pedal has it at its start, with the address that stands for the allocator;
- hr_pedal_table.h: the addresses a program needs, and the pedal's list of effects with their parameters.

platform/rpi/core/hrpedal.c runs this (`make PEDAL=OUT_FOLDER`). What it gives is compared with the simulator by
tools/lift_check_sound.py and tools/lift_check_console.py. The C is the application's code in another form: it is not kept in Git."""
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
import lift_check_console as console  # noqa: E402
import lift_check_effect as effect  # noqa: E402
import lift_check_sound as sound  # noqa: E402
import lift_listing  # noqa: E402

MORE = ('effect_parameter_lifecycle_parameter_commit', console.LINE)   # beside the entries of the sound check: a parameter and a line of the console
TEXT_ROOM = effect.HEAP - console.TEXT                 # a line stands behind the frames, up to where the effects' memory begins
# Where the application itself keeps the sound out of what it is doing: the pause of the sound and its end, the hold of the second
# processor, the taking and the giving back of the system's lock around the flash. The program that runs the C is told of each
# (hr_hook), answers 0 as the checks do, and does not let a block go by inside them. The pause's end is a function that runs:
# the program is told before its first instruction.
PAUSE, RESUME, HOLD, TAKE, GIVE = 'audio_pause_pause_audio', 'audio_pause_resume_audio', 'dispatch_helpers_audio_hold', 'L02040614', 'L0204074c'
# What the program that runs the C has in a form of its own (platform/rpi/core/hrfast.c): the four layers of the capture's
# network, where nine tenths of a block's time are, the network's head, HyperRig's copy of words that the capture uses (in
# a build that has it), and the pieces of the effects and of the block's own steps written by hand so far.
# Their translation is written beside them, to compare with.
NATIVE = ('capture_live_layer6', 'capture_live_layer6_shift', 'capture_live_layer15', 'capture_live_layer15_shift',
          'capture_live_head3', 'hr_capture_copy_words', 'diffusion_kernels_all_pass_cascade', 'filter_kernels_split_filter',
          'resampling_kernels_resample', 'line_mixers_line_mix', 'filter_kernels_section_cascade', 'rate_leaves_one_pole',
          'rate_leaves_read_rate', 'block_leaves_peak', 'block_leaves_shift', 'block_gain_shift', 'ram_callbacks_convert',
          'dsp_stage_copy', 'block_gain_ramp', 'block_gain_scale', 'block_gain_clip', 'pattern_removal_peak', 'audio_task_tap',
          'effect_resampling_down4', 'effect_resampling_up4', 'effect_resampling_down5', 'effect_resampling_up5',
          'pattern_removal_removal', 'block_gain_gain', 'rate_leaves_ring_write', 'block_shift_shift_left',
          'dsp_stage_mix', 'biquad_residual', 'switched_high_pass_cascade',
          'dsp_dynamics_processing_kernel', 'switched_high_pass_switch', 'effect_resampling_down', 'effect_resampling_up',
          'upsampler_upsample', 'modulated_delay_line', 'cubic_drive_cubic_drive', 'tilt_drive_tilt_drive',
          'scaled_clip_scaled_clip')
# The capture's driver of a build that has HyperRig's join of the taps (firmware/ultrarig/bt/ring.c): the input into three
# channels, a layer's record, the join, the layers of a turn. Written by hand for that form only: another build keeps its own
# capture_live_layer, translated. The three places of the application they name by address, in this order of the functions.
DRIVER = ('capture_live_rechannel3', 'hr_capture_join_taps', 'capture_live_layer', 'hr_capture_chunks')
DRIVER_PLACES = (('RECORDS', 'capture_live_layer'), ('JOINED', 'hr_capture_join_taps'), ('LAST', 'hr_capture_chunks'))
# The high-pass's record that switched_high_pass_switch works on (a fixed place of the application), and the function whose
# instructions name the two tables of the resamplers' filters (the number of pairs of taps, then where the taps are).
HIGH_PASS, RESAMPLING = 'L01c21cb8', 'effect_resampling_down'
# What the Pi does otherwise than the pedal, because it has more than the pedal (platform/rpi/core/hrpedal.c): the effects' pool
# (take and give) in the memory above the pedal's own, and the time budget of a block (set_input) four times the pedal's.
OWN = ('pool_callbacks_pool_take', 'pool_callbacks_pool_give', 'audio_task_set_input')
# Copies of the application in series, as one chain longer than a pedal's (platform/rpi/core/hrpedal.c, the chain): a copy is fed
# by the one before it where its first bank begins (dsp_stage_stage, stage 0) and, for its second bank's right side, where the
# second bank's first block begins (effect_processing_individual); what it holds behind its second bank is taken behind the
# global EQ (biquad_chain_process, called once, by the audio task). The places: read where the audio task, back from that call,
# looks whether the second bank is in stereo, whether its right side is there, and where that side is. A branch of a split that
# copies of its own play (nested copies) is a block that stands for it there: its latency is said through the latency of an IR
# block (dsp_stage_ir_delay), and the right side of a copy fed in stereo is put in before a split that begins its second bank
# takes it (dsp_stage_stereo_prepare).
CHAIN = ('dsp_stage_stage', 'effect_processing_individual', 'biquad_chain_process', 'dsp_stage_ir_delay', 'dsp_stage_stereo_prepare')
CHAIN_FROM, CHAIN_GEQ = 'audio_task_task', 'biquad_chain_process'
# HyperRig's own part of each turn of the pedal's control scan (hyperrig_panel_turn, every 10 ms or more): of its steps the
# ones that need none of the pedal's hardware, in its order, with the milliseconds for those that take them (True). Not the
# switches' pairs, the USB audio, Bluetooth, the wheel and the battery: the volume is made of the MIDI's alone, as on a pedal
# whose wheel was never read. A build without HyperRig has none of these.
TURN = (('hyperrig_ramp_turn', True), ('hyperrig_profile_turn', False), ('hyperrig_options_turn', False),
        ('hyperrig_lowpass_turn', False), ('hyperrig_parametric_turn', False), ('hyperrig_midi_turn', True),
        ('hyperrig_level_turn', False), ('hyperrig_cab_turn', False), ('hyperrig_volume', False))
TUNER_ASKED = 'hyperrig_tuner_asked'                     # the turn clears it while the tuner is off
# The Bluetooth MIDI link that midi.c tells, beside its cable, what it sends (ble_midi.c): on the Pi its MIDI output plays it.
MIDI_LINK = ('hyperrig_ble_midi_listening', 'hyperrig_ble_midi_room', 'hyperrig_ble_midi_send')
# The last stage of the capture's network (its head) is given by the application to an accelerator of the pedal's chip, which
# writes the result into the pedal's memory by itself. No machine but the pedal has it. The program that runs the C is told
# where the application hands that work over (SUBMIT), and does it with the application's own software form of the stage
# (HEAD), which the application keeps to compare the accelerator with: RUNNER is the record of the capture's two halves,
# SLOTS their two places of work.
SUBMIT, HEAD, RUNNER, SLOTS = 'capture_async_submit', 'capture_live_head', 'L01c2bff0', 'L01c2b4e0'
# The application has a word that says whether the accelerator takes that stage (ACCELERATED: read in one place, where the
# sound task warms the capture up, and nowhere written). With 0 in it the application does the stage itself, in its second
# half, and its result is there 64 frames sooner; the samples are the same. The program that runs the C puts 0 there.
ACCELERATED = 'L01c1f7c8'
# The pedal's clock is a counter of its chip, read as a word at CLOCK, that counts a sixth of the processor's rate. Off the
# pedal nothing counts there. The processor's rate in MHz stands in the application's settings (SETTINGS + 44), from which
# the program that runs the C knows how far the counter goes in a block, and lets it go on with the blocks.
CLOCK, SETTINGS = 0x10704, 'L01c1f180'
# The chip's transform: the application starts it at TRANSFORM (the size, the way, where the numbers are, where the results
# go) and waits for it elsewhere. Two effects (pitchpro, spectral) have no other form of it; the program that runs the C does
# it there itself (hrfft.c). The cab block has the transforms in software as well, and takes that way where CAB_ACCELERATED,
# a word it reads when it is made, is 0: the program puts 0 there.
TRANSFORM, CAB_ACCELERATED = 'ir_processing_start', 'L01c1fa14'
# The application's main task: its start, then a loop that, every ten milliseconds or more, scans the controls (HyperRig's turn
# among them), listens for the tuner, keeps the settings and the flash, and tells the editor what changed; it rests at the
# system's delay (DELAY, r0: how many ticks of ten milliseconds) at the end of each turn. The program that runs the C runs it as
# a task of its own and lets it go on when its ticks have gone by: the word TICKS, which the pedal's timer counts up every ten
# milliseconds, goes on with the blocks there. NOW is the application's reading of that word in milliseconds, which the checks
# answer with a number of their own: the program reads the word.
MAIN, DELAY, NOW, TICKS = 'main_task_main_task', 'L0203feb8', 'console_helpers_now_ms', 24
# The main task's stack: the 16 KB under the stack where the program's calls and the console's lines begin, the 24 KB under
# that its own, so that a line that runs while the main task rests leaves the main task's frames alone.
MAIN_STACK = harness.sim.STACK_TOP - 0x4000
# The three switches of the panel: each is a bit of a port's input word (at the port's address + 4), 0 while the switch is
# pressed (control_scan_control_scan). SWITCHES has the bits' numbers at + 480 and the ports' addresses at + 3520. Off the pedal
# nothing is at the pins: the program sets the bits, as a pedal's pull-ups do while nobody presses.
SWITCHES = 'L02035810'
# What the main task reaches that a Pi has no hardware for, answered 0 and not translated: whether Bluetooth is to be started
# (never, here), and the start of its task with the task's own function (never called, then; the radio's code behind it).
NO_HARDWARE = ('hyperrig_bluetooth_wished', 'hr_bt_create_init_task', 'boundary_hooks_ble_task')
# What the program does in a form of its own when the main task runs: the change of the processor's clock, which programs the
# chip's clock and waits for it, where a Pi has nothing to set (platform/rpi/core/hrpedal.c keeps what the application keeps).
MAIN_OWN = ('cpu_clock_set_clock_rate',)
# The capture's four layers. In the standard application each writes an output a second time, a ring's length further on,
# while its place in the ring is below a mark (the word at 184 of the layer's record); in the application with Bluetooth
# audio they do not. The program's own form of them (hrfast.c) does what the build does: it is told by the table, from what
# the translation of the build's layers reads.
LAYERS = NATIVE[:4]
MIRROR_MARK = re.compile(r'LD32\(r\d+ \+ 184u\)')


def returns_of(program, names):
    """Where each call of the functions NAMES returns to: a function written by hand that calls another one puts that address
    on the pedal's stack, as the pedal does (the callee keeps it there). HR_PEDAL_BACK_<function>_<callee>, _2 and on for a
    second call of the same."""
    lines = []
    for name in names:
        if name not in program.functions:
            continue
        function, seen = lift_listing.Function(program, name, program.functions[name]), {}
        for at in sorted(function.items):
            size, text = program.decode(at)[2:]
            m = re.fullmatch(r'call (-?\d+)', text)
            if m:
                callee = program.named.get(at + size + int(m[1]), f'{at + size + int(m[1]):x}')
                seen[callee] = seen.get(callee, 0) + 1
                lines.append(f'#define HR_PEDAL_BACK_{name}_{callee}{"" if seen[callee] == 1 else "_" + str(seen[callee])} {at + size:#x}u')
    return lines


def resampling_tables(program):
    """The two tables that effect_resampling_down reads by their addresses in the flash, in the order it reads them (the
    number of pairs of taps, then where the taps are). effect_resampling_up reads the same two."""
    found = []
    for name in (RESAMPLING, 'effect_resampling_up'):
        function = lift_listing.Function(program, name, program.functions[name])
        numbers = []
        for at in sorted(function.items):
            m = re.fullmatch(r'r\d+ = (\d+)', program.decode(at)[3])
            if m and 0x2000000 <= int(m[1]) < 0x3000000:            # the flash
                numbers.append(int(m[1]))
        found.append(numbers)
    if len(found[0]) != 2 or found[0] != found[1]:
        raise SystemExit(f"the resamplers' tables are not where hrfast.c looks for them: {found}")
    return found[0]


def ram_constant(program, name):
    """The one address of the pedal's RAM that the function NAME's instructions name."""
    function = lift_listing.Function(program, name, program.functions[name])
    found = []
    for at in sorted(function.items):
        m = re.fullmatch(r'r\d+ = (\d+)', program.decode(at)[3])
        if m and 0x1C00000 <= int(m[1]) < 0x2000000:
            found.append(int(m[1]))
    if len(found) != 1:
        raise SystemExit(f"{name} names {len(found)} places of the RAM: hrfast.c's form of it expects one")
    return found[0]


def driver_places(program):
    """The capture driver's places (DRIVER_PLACES), after a look that the turn is the 64 samples hrfast.c's form has."""
    function = lift_listing.Function(program, 'hr_capture_chunks', program.functions['hr_capture_chunks'])
    if not any(program.decode(at)[3] == 'r13 = 64' for at in function.items):
        raise SystemExit("hr_capture_chunks has a turn other than 64 samples: hrfast.c's form of it has no such turn")
    return [(word, ram_constant(program, name)) for word, name in DRIVER_PLACES]


def chain_places(program):
    """The chain's places (CHAIN): the first three addresses of the RAM that the audio task puts in r0 behind its one call of the
    global EQ, which are the byte that says the second bank is in stereo, the byte that says its right side is there, and that
    side's samples, in that order."""
    function = lift_listing.Function(program, CHAIN_FROM, program.functions[CHAIN_FROM])
    items, geq = sorted(function.items), program.functions[CHAIN_GEQ]
    calls = []
    for k, at in enumerate(items):
        size, text = program.decode(at)[2:]
        m = re.fullmatch(r'call (-?\d+)', text)
        if m and at + size + int(m[1]) == geq:
            calls.append(k)
    if len(calls) != 1:
        raise SystemExit(f'{CHAIN_FROM} calls {CHAIN_GEQ} {len(calls)} times: the chain of copies expects once')
    found = []
    for at in items[calls[0] + 1:]:
        m = re.fullmatch(r'r0 = (\d+)', program.decode(at)[3])
        if m and 0x1C00000 <= int(m[1]) < 0x2000000:
            found.append(int(m[1]))
            if len(found) == 3:
                break
    if len(found) != 3 or len(set(found)) != 3:
        raise SystemExit(f'behind {CHAIN_GEQ} {CHAIN_FROM} names {found}: not the three places the chain of copies expects')
    return list(zip(('STEREO', 'RIGHT_VALID', 'RIGHT'), found))


def routing_places(where, right):
    """Resolve the split's objects and the input filters from this ELF. The compiler splits profiles.c's
    run into five consecutive words and a separate hold byte. Check the layout before hrpedal copies it."""
    if 'hyperrig_profile_input' not in where or 'hyperrig_lowpass_live' not in where:
        return []                                        # original application without HyperRig's input filters
    try:
        places = [('TABLE', where['L01c2c220']), ('STAGE', where['L01c32db0']),
                  ('RIGHT_AT', where['L01c1f7f0'] + 40),  # dsp_stage's pointer to the current block's right side
                  ('CUT', where['cut']), ('PROFILE_RUN', where['run.0']), ('PROFILE_HOLD', where['run.5'])]
        if right != where['L01c341c4'] or any(not 0x1C00000 <= address < 0x2000000 for _, address in places):
            raise SystemExit("unexpected split routing addresses in the pedal ELF")
        if (where['hyperrig_lowpass_live'] != where['cut'] + 72 or
                any(where[f'run.{i}'] != where['run.0'] + 4 * i for i in range(1, 5))):
            raise SystemExit("the input filter layout has changed since hrpedal.c's input_filters")
    except KeyError as missing:
        raise SystemExit(f"missing split routing symbol {missing} in the pedal ELF") from missing
    return places


def layers_mirror(lifted):
    """Whether the build's layers write their outputs a second time below the mark: all four read it, or none."""
    found = set()
    for name in LAYERS:
        body = re.search(rf'^void f_{name}(?:_translated)?\(struct hr_cpu \*c\)\n\{{(.*?)^\}}', lifted, re.S | re.M)
        if body is None:
            raise SystemExit(f'{name} is not in the translation')
        found.add(bool(MIRROR_MARK.search(body[1])))
    if len(found) != 1:
        raise SystemExit("the capture's layers do not agree on the mirror mark: hrfast.c has no form for that")
    return found.pop()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('build', type=Path)
    parser.add_argument('out', type=Path)
    args = parser.parse_args(argv)
    elf = args.build / 'link/app.elf'
    panel, where = effect.pedal(args.build)
    program = lift_listing.Program(elf)
    at = sound.places(program, where)
    starts = console.start_of(where)
    turn = [(name, ms) for name, ms in TURN if name in where]
    link = MIDI_LINK if all(name in where for name in MIDI_LINK) else ()
    main_task = (MAIN,) if MAIN in where and SWITCHES in where else ()
    absent = tuple(name for name in NO_HARDWARE if name in where) if main_task else ()
    # The Pi service applies trim once to the physical inputs. Copies neither apply nor budget for it.
    absent += tuple(name for name in ('hyperrig_input_trim', 'hyperrig_input_cost') if name in where)
    driver = DRIVER if 'hr_capture_join_taps' in program.functions else ()
    native = NATIVE + driver
    chain = CHAIN if all(name in program.functions for name in CHAIN + (CHAIN_FROM,)) else ()
    chain_at = chain_places(program) if chain else []
    if chain and main_task:
        chain_at.extend(routing_places(where, dict(chain_at)['RIGHT']))
    # the entries, then the looks at hr_due where a function begins (--yield) and the word before the pause's end
    more = (MORE + (HEAD,) + main_task + tuple(name for name, _ in starts) + tuple(name for name, _ in turn) + ('--yield', '--hook-at', hex(where[RESUME]))
            + tuple(x for name in native + OWN + chain + link + (MAIN_OWN if main_task else ()) for x in ('--native', name)))
    hooks = (console.SEND, PAUSE, HOLD, TAKE, GIVE, SUBMIT, TRANSFORM) + ((DELAY, NOW) if main_task else ())
    if sound.lift(elf, args.out, where, at, more=more, hooks=hooks, by_hand=console.BY_HAND + absent, flash=True):
        print('some function that these reach is not translated: see above')
        return 1
    shutil.copy(ROOT / 'tools/lift/hr_lift.h', args.out / 'hr_lift.h')
    cpu = panel.cpu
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
    megahertz = int.from_bytes(cpu.mem.read(where[SETTINGS] + 44, 4), 'little')
    clock = (["/* the pedal's clock: a counter of the chip, and how far it goes in a block of 128 frames (a sixth of the processor's rate) */",
              f'#define HR_PEDAL_CLOCK {CLOCK:#x}u', f'#define HR_PEDAL_CLOCK_STEP {megahertz * 1000000 // 6 * effect.BLOCK // 48000}u'] if 100 <= megahertz <= 1000 else [])
    lines = ['/* Written by tools/lift_base_pedal.py: do not edit. */', '#ifndef HYPERRIG_PEDAL_TABLE_H', '#define HYPERRIG_PEDAL_TABLE_H',
             "/* Where the tasks take turns: the system's wait and post, the second task's semaphore, the place where the sound task spins",
             " * for the helper, the helper's word of work, the place where the helper looks for work, two counts that differ when a job",
             ' * was posted. */',
             f'#define HR_PEDAL_WAIT {at["wait"]:#x}u', f'#define HR_PEDAL_POST {at["post"]:#x}u', f'#define HR_PEDAL_SEMAPHORE {at["semaphore"]:#x}u',
             f'#define HR_PEDAL_SPIN {at["spin"]:#x}u', f'#define HR_PEDAL_WORK {at["work"]:#x}u', f'#define HR_PEDAL_IDLE {at["idle"]:#x}u',
             f'#define HR_PEDAL_FIRST {at["first"]:#x}u', f'#define HR_PEDAL_SECOND {at["second"]:#x}u',
             f'#define HR_PEDAL_POLL {at["poll"]:#x}u               /* where the console lets others run while it waits */',
             f'#define HR_PEDAL_BETWEEN_STACK {sound.BETWEEN_STACK:#x}u', f'#define HR_PEDAL_BETWEEN_RETURN {sound.BETWEEN_RETURN:#x}u',
             '/* the start, read, program, erase and control call of the flash driver, and its state */',
             *[f'#define HR_PEDAL_FLASH_{word} {where[name]:#x}u' for word, name in zip(('START', 'READ', 'PROGRAM', 'ERASE', 'CONTROL'), sound.Flash.NAMES)],
             f'#define HR_PEDAL_FLASH_STATE {where[sound.Flash.STATE]:#x}u',
             f'#define HR_PEDAL_SEND {where[console.SEND]:#x}u               /* the console\'s send: an address and a count of bytes */',
             '/* the pause of the sound and its end, the hold of the second processor (r0: on or off), the lock around the flash */',
             f'#define HR_PEDAL_PAUSE {where[PAUSE]:#x}u', f'#define HR_PEDAL_RESUME {where[RESUME]:#x}u', f'#define HR_PEDAL_HOLD {where[HOLD]:#x}u',
             f'#define HR_PEDAL_LOCK_TAKE {where[TAKE]:#x}u', f'#define HR_PEDAL_LOCK_GIVE {where[GIVE]:#x}u',
             "/* where the capture's last stage is handed to the chip's accelerator; the record of the capture's two halves and their places of work */",
             f'#define HR_PEDAL_SUBMIT {where[SUBMIT]:#x}u', f'#define HR_PEDAL_RUNNER {where[RUNNER]:#x}u', f'#define HR_PEDAL_SLOTS {where[SLOTS]:#x}u',
             f'#define HR_PEDAL_ACCELERATED {where[ACCELERATED]:#x}u       /* not 0: the capture\'s last stage is the accelerator\'s */',
             "/* where the application starts the chip's transform; the word that lets the cab block hand its transforms to the chip */",
             f'#define HR_PEDAL_TRANSFORM {where[TRANSFORM]:#x}u', f'#define HR_PEDAL_CAB_ACCELERATED {where[CAB_ACCELERATED]:#x}u',
             "/* the tuner: open (a byte of the state, TUNER's first number) and its reference of A (a float of the settings, in Hz) */",
             f'#define HR_PEDAL_TUNER_OPEN {where["L01c26890"] + 52:#x}u', f'#define HR_PEDAL_TUNER_REF {where[SETTINGS] + 144:#x}u',
             "/* 1: the capture's layers write an output a second time below the ring's mirror mark (the standard application); 0: not */",
             f'#define HR_PEDAL_LAYER_MIRROR {int(layers_mirror((args.out / "lifted.c").read_bytes().decode("utf-8")))}',
             "/* where the calls of the functions written by hand return to (returns_of) */",
             *returns_of(program, native),
             "/* the capture driver's places, when it is written by hand: the layers' records, the joined taps, the last layer's output */",
             *(f'#define HR_PEDAL_CAPTURE_{word} {address:#x}u' for word, address in (driver_places(program) if driver else ())),
             "/* the chain of copies (CHAIN): the bytes that say the second bank is in stereo and that its right side is there, that side */",
             *(f'#define HR_PEDAL_CHAIN_{word} {address:#x}u' for word, address in chain_at),
             "/* the high-pass's record (switched_high_pass_switch), the resamplers' tables of filters: pairs of taps, and where the taps are */",
             f'#define HR_PEDAL_HIGH_PASS {where[HIGH_PASS]:#x}u',
             *(f'#define HR_PEDAL_RESAMPLING_{name} {address:#x}u' for name, address in zip(('COUNTS', 'TAPS'), resampling_tables(program))),
             *clock,
             f'#define HR_PEDAL_TEXT {console.TEXT:#x}u               /* where a line of the console stands */', f'#define HR_PEDAL_TEXT_ROOM {TEXT_ROOM}u',
             "/* what the application's main task does when a pedal is switched on, before the mode it plays in (lift_check_console.py, START) */",
             '#define HR_PEDAL_SWITCH_ON(call) ' + ' '.join(f'call(f_{name}, {", ".join(str(n) for n in (tuple(numbers) + (0, 0, 0))[:3])});' for name, numbers in starts),
             *(["/* HyperRig's own part of a turn of the control scan that needs none of the pedal's hardware (lift_base_pedal.py, TURN) */",
                '#define HR_PEDAL_TURN(call, ms) ' + ' '.join(f'call(f_{name}, {"ms" if ms else "0"}, 0, 0);' for name, ms in turn)] if turn else []),
             *([f'#define HR_PEDAL_TUNER_ASKED {where[TUNER_ASKED]:#x}u'] if turn and TUNER_ASKED in where else []),
             *(["/* the application's main task (lift_base_pedal.py, MAIN): its delay and its reading of the time, the tick word of ten",
                " * milliseconds, the bits of the switches' pins and the addresses of their ports */",
                '#define HR_PEDAL_MAIN 1', f'#define HR_PEDAL_DELAY {where[DELAY]:#x}u', f'#define HR_PEDAL_NOW {where[NOW]:#x}u',
                f'#define HR_PEDAL_TICKS {where[SETTINGS] + TICKS:#x}u', f'#define HR_PEDAL_SETTINGS {where[SETTINGS]:#x}u', f'#define HR_PEDAL_SWITCH_PINS {where[SWITCHES] + 480:#x}u',
                f'#define HR_PEDAL_SWITCH_PORTS {where[SWITCHES] + 3520:#x}u',
                f"#define HR_PEDAL_MAIN_STACK {MAIN_STACK:#x}u               /* its stack's top: below it 24 KB, above it 16 KB for the lines */"] if main_task else []),
             *(['#define HR_PEDAL_MIDI_LINK 1               /* the Bluetooth MIDI link of midi.c is the program\'s (MIDI_LINK) */'] if link else []),
             "/* the time budget of a block in the pedal's ticks, and where the bytes stand that an effect lacked */",
             f'#define HR_PEDAL_BUDGET {where["L01c32db0"] + 48:#x}u', f'#define HR_PEDAL_NEED {where["L01c26890"] + 468:#x}u',
             f'#define HR_PEDAL_ALLOCATOR {effect.ALLOCATOR:#x}u', f'#define HR_PEDAL_HEAP {effect.HEAP:#x}u', f'#define HR_PEDAL_HEAP_END {effect.HEAP_END:#x}u',
             f'#define HR_PEDAL_IN {sound.IN:#x}u                /* 128 frames in, two words each */', f'#define HR_PEDAL_OUT {sound.OUT:#x}u               /* 128 frames out */',
             f'#define HR_PEDAL_TASK_STACK {sound.TASK_STACK:#x}u', f'#define HR_PEDAL_SECOND_STACK {sound.SECOND_STACK:#x}u',
             f'#define HR_PEDAL_STACK {harness.sim.STACK_TOP:#x}u', f'#define HR_PEDAL_RETURN {harness.sim.RETURN:#x}u',
             f'#define HR_PEDAL_END {span[1]:#x}u               /* the first address behind the flash */',
             f'#define HR_PEDAL_STATE {where["L01c26890"]:#x}u             /* the state of the sound: + 280 the mode, + 380 blocks written, + 384 blocks read */',
             'struct hr_pedal_row { const char *name; int row, low, high, normal; };',
             'struct hr_pedal_effect { const char *name; int type; struct hr_pedal_row rows[7]; };',
             'static const struct hr_pedal_effect hr_pedal_effects[] = {']
    for e in effects:
        rows = ', '.join(f'{{ "{name}", {row}, {low}, {high}, {normal} }}' for row, name, low, high, normal in e['rows'])
        lines.append(f'    {{ "{e["name"]}", {e["type"]}, {{ {rows} }} }},')
    lines += ['};', '#endif', '']
    (args.out / 'hr_pedal_table.h').write_bytes('\n'.join(lines).encode('utf-8'))
    print(f'{len(effects)} effects in the table; the image is {len(image)} bytes; the files are in {args.out}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
