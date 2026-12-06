"""Run M5 of the plan (docs/plans/20261206_012220_smoother_changes_1_5_0.md, 2.5): what each save does to the sound, and
the flash chip's own times.

Each step is measured as a change is (FXS, STAT and EVT before and after), and on a probe build with PROBE IRQ, PROBE
FLASH, PROBE RING and the block trace around it. The event log gives each program call and each sector erase with its
microseconds (event `flash`); the probe gives every flash transaction by length and whether one made the sound's
interrupt late.

    PSAVE       --save-slot N: the preset in slot N is loaded and saved again under its own name, --rounds times
                (10), with a pause in between in which the pedal erases the block it retired
    SNAPSAVE    when the scenes preset (--xs) is --save-slot or in --more-slots: scene 1 saved again, three times
    GSAVE       with --settings: three times
    CSAVE       with --capture-slot N: the capture that plays saved into library slot N, which has to be empty
    ISAVE       with --ir-slot N: the cab IR that plays saved into library slot N, which has to be empty
    by itself   a preset change, then six seconds: the pedal's own write of the start preset and scene
    background  ten seconds of silence after the saves: the erase of a retired block (PSTAT bg)
    no spare    with --loud-input: three PSAVE in a row while the input is loud (the owner plays, or the patch cable
                feeds a tone back), so that no spare is erased in between and a save erases itself (PSTAT sync)
    watch       with --watch SECONDS: the preset of --save-slot loaded, and the probes armed while its own switch is held
                for a second by foot (with the footswitches on Presets that saves the sound where it is; the script
                names the switch); the list of presets compared before and after

Saves go only to the slots named on the command line, and never to 0, 1, 3, 4, 5, 30 or 31. A capture or cab slot that
is not empty is refused. What CSAVE and ISAVE store stays in the library afterwards (this script deletes nothing).

WHAT IT DOES TO THE PEDAL: it WRITES FLASH (the named slots; with --settings the settings), loads presets, and with
--makes-sound PLAYS A TONE in place of the input (heard at the output; it says so first). Take a backup first.

    python -B tools/measure/m5_saves.py --port COM4 --out build/measure/m5-01 --save-slot 24 --more-slots 28 --makes-sound
    python -B tools/measure/m5_saves.py --dry-run --out build/measure/m5-dry --save-slot 24 --more-slots 28 --settings

About four minutes without the optional steps. Nothing here is a hardware or audio test by itself."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import answers  # noqa: E402
import runs  # noqa: E402
from console import NEVER_SAVED, write_json  # noqa: E402


def main(argv=None):
    parser = runs.arguments(__doc__, rounds=10, sound=True)
    parser.add_argument('--save-slot', type=int, required=True, help='the preset slot that is saved again and again (one of the scratch presets)')
    parser.add_argument('--more-slots', default='', help='other slots this run may save to, as 28 (the scenes preset, for SNAPSAVE)')
    parser.add_argument('--settings', action='store_true', help='GSAVE as well')
    parser.add_argument('--capture-slot', type=int, help='CSAVE into this empty slot of the capture library')
    parser.add_argument('--ir-slot', type=int, help='ISAVE into this empty slot of the cab library')
    parser.add_argument('--loud-input', action='store_true', help='the input is loud for the run: three saves in a row, for the erase inside a save')
    parser.add_argument('--watch', type=float, default=0, help='seconds to watch while something is done by foot')
    args = parser.parse_args(argv)
    slots = sorted({args.save_slot, *(int(s) for s in args.more_slots.split(',') if s.strip())})
    if set(slots) & NEVER_SAVED:
        parser.error(f'slots {sorted(set(slots) & NEVER_SAVED)} are never written by a measuring run')
    print(f'M5: this run WRITES FLASH: presets to the slots {slots}' + (', the settings' if args.settings else '')
          + (f', capture slot {args.capture_slot}' if args.capture_slot is not None else '') + (f', cab slot {args.ir_slot}' if args.ir_slot is not None else '') + '.')
    console, out, inv = runs.start(args, sound=args.makes_sound, save_slots=slots, settings=args.settings,
                                   capture_slots=[args.capture_slot] if args.capture_slot is not None else (),
                                   ir_slots=[args.ir_slot] if args.ir_slot is not None else ())
    presets, on, records, notes = inv['plist']['presets'], False, [], []
    table = {}

    def step(name, what, word, expected, *, settle=0.05, pre=(), after=2.5):
        table.setdefault(name, {'what': what, 'expected': expected})
        for w in pre:
            if w.startswith('PSAVE '):
                runs.loaded_is(console, int(w.split(' ')[1]))
            if answers.error(console.ask(w, timeout=12)):
                raise SystemExit(f'{name}: {w} was refused; the run stops here')
            console.wait(0.4)
        if word and word.startswith('PSAVE '):            # saved again as it is: only when it is the one loaded
            runs.loaded_is(console, int(word.split(' ')[1]))
        before = answers.pstat(console.ask('PSTAT')) or {}
        record = runs.change(console, word, probe=inv['probe'], settle=settle) if word else watch(settle)
        record.update({'class': name, 'store_before': before, 'store_after': answers.pstat(console.ask('PSTAT')) or {}})
        records.append(record)
        if record.get('error'):
            raise SystemExit(f"{name}: {word} answered {record['error']}; the run stops here (see console.log)")
        console.wait(after)                               # the pedal erases a retired block when nobody plays
        return record

    def watch(seconds):
        """No word: the probes armed for `seconds`, and what the counters and the event log say afterwards."""
        before = runs.counters(console)
        if inv['probe']:
            runs.arm(console)
        console.wait(seconds)
        probed = runs.collect(console, patience=0.1) if inv['probe'] else None
        after = runs.counters(console)
        events = [e for e in answers.evt(console.ask('EVT')) or [] if e['seq'] > before['seq']]
        record = {'word': None, 'answer': [], 'read': None, 'error': None, 'host_ms': round(seconds * 1000),
                  'counters': {n: after['counters'].get(n, 0) - before['counters'].get(n, 0) for n in runs.COUNTED},
                  'audio': {n: after['aud'].get(n, 0) - before['aud'].get(n, 0) for n in ('ovr', 'und', 'full')},
                  'loads': answers.pload_events(events), 'flash_events': answers.flash_events(events), 'events': [e['name'] for e in events], 'raw_events': events}
        if probed:
            record['probe'] = probed
        return record

    try:
        if args.save_slot not in presets:
            raise SystemExit(f'there is no preset in slot {args.save_slot} to save again (tools/measure/m0_presets.py makes the scratch presets)')
        for kind, slot, have in (('capture', args.capture_slot, inv['clist']['slots']), ('cab', args.ir_slot, inv['ilist']['slots'])):
            if slot is not None and slot in have:
                raise SystemExit(f"{kind} slot {slot} holds '{have[slot]['name']}': this run only writes an empty one")
        on = runs.with_tone(console, args)
        name = presets[args.save_slot]['name']
        console.ask(f'PLOAD {args.save_slot}', timeout=12)
        console.wait(1.0)
        for k in range(args.rounds):
            step('PSAVE', 'a preset saved, an erased spare at hand', f'PSAVE {args.save_slot} {name}', 'page programs without a gate; no erase')
        if args.xs in slots and args.xs in presets:
            for k in range(3):
                step('SNAPSAVE', 'a scene saved', 'SNAPSAVE 1', 'as PSAVE', pre=[f'PLOAD {args.xs}', 'SNAP 1'] if not k else [])
        else:
            notes.append('SNAPSAVE not run: the scenes preset is not among the slots given')
        if args.settings:
            for k in range(3):
                step('GSAVE', 'the settings saved', 'GSAVE', 'up to three small writes; an erase only when a log is full')
        if args.capture_slot is not None:
            step('CSAVE', 'the capture that plays saved to the library', f'CSAVE {args.capture_slot} M5 CAPTURE', 'the gate for one or two sector erases, then programs',
                 pre=[f'PLOAD {args.base}'])
            notes.append(f'capture slot {args.capture_slot} now holds a copy named M5 CAPTURE')
        if args.ir_slot is not None:
            step('ISAVE', 'the cab IR that plays saved to the library', f'ISAVE {args.ir_slot} M5 CAB', 'the gate for one or two sector erases, then programs',
                 pre=[f'PLOAD {args.base}'])
            notes.append(f'cab slot {args.ir_slot} now holds a copy named M5 CAB')
        step('by itself', 'six seconds after a preset change: the pedal stores the start preset and scene', None, 'one program of 128 bytes, no gate',
             settle=6.0, pre=[f'PLOAD {args.base}', f'PLOAD {args.save_slot}'])
        step('background', 'ten seconds of silence: the pedal erases a retired block', None, 'the gate for one sector erase', settle=10.0,
             pre=[f'PSAVE {args.save_slot} {name}'], after=0.5)
        if args.loud_input:
            print('no spare: the input has to be loud NOW and for the next seconds (play, or the patch cable with the tone).')
            for k in range(3):
                step('no spare', 'a third save before a spare was erased', f'PSAVE {args.save_slot} {name}', 'the gate for one sector erase inside the save', after=0.0)
        if args.watch:
            if answers.error(console.ask(f'PLOAD {args.save_slot}', timeout=12)):
                raise SystemExit(f'watch: PLOAD {args.save_slot} was refused; the run stops here')
            runs.loaded_is(console, args.save_slot)
            console.wait(1.0)
            listed = answers.plist(console.ask('PLIST'))['presets']
            place = f"{args.save_slot // 3 + 1}{'ABC'[args.save_slot % 3]}"
            print(f"watch: preset {place} '{name}' (slot {args.save_slot}) is loaded. With the footswitches on Presets, HOLD SWITCH {place[-1]} FOR ONE SECOND, "
                  f'once, within {args.watch:g} seconds from NOW: that saves this sound where it is. Another switch held would store it over another '
                  'preset of the same bank.')
            record = step('watch', f'switch {place[-1]} held for a second: the preset that plays saved where it is, by foot', None, 'as PSAVE', settle=args.watch)
            now = answers.plist(console.ask('PLIST'))['presets']
            changed = sorted(n for n in set(listed) | set(now) if listed.get(n) != now.get(n))
            wrote = record['store_after'].get('seq', 0) - record['store_before'].get('seq', 0)
            notes.append(f"watch: the store's count of writes went up by {wrote}; the list of presets " + (f'changed in the slots {changed}' if changed else 'is as before'))
            if set(changed) & NEVER_SAVED:
                notes.append(f'WATCH WROTE A SLOT THAT IS NOT A SCRATCH SLOT: {sorted(set(changed) & NEVER_SAVED)}; restore it from the backup')
            elif changed:
                notes.append(f'watch: the slots {changed} hold something else now: make the scratch presets again (m0_presets.py --replace)')
        console.ask(f'PLOAD {args.base}', timeout=12)
        summary = runs.finish(console, out, inv, records, table, {}, run='M5', notes=notes)
    finally:
        if on:
            runs.tone.stop(console)
        console.close()
    # the chip's own times, from the event log: each sector erase, and each program call (whose time holds a tick of waiting between its pieces)
    erases = [e['us'] for r in records for e in r['flash_events'] if e['kind'] == 'erase']
    programs = [e['us'] for r in records for e in r['flash_events'] if e['kind'] == 'program']
    summary['flash_chip'] = {'sector_erase_us': runs.spread(erases), 'program_call_us': runs.spread(programs),
                             'longest_transaction_ms': runs.spread(runs.value(r, ('probe', 'flash', 'most_ms')) for r in records)}
    summary['store'] = {'erased_in_the_background': sum(r['store_after'].get('bg', 0) - r['store_before'].get('bg', 0) for r in records),
                        'erased_inside_a_save': sum(r['store_after'].get('sync', 0) - r['store_before'].get('sync', 0) for r in records)}
    write_json(out / 'summary.json', summary)
    runs.show(summary, ('host_ms', 'flash_writes', 'underrun_frames', 'gate_closed_ms', 'zero_blocks', 'latest_block_periods', 'interrupt_gap_most_periods',
                        'interrupt_gaps_over_two_periods', 'flash_transactions', 'flash_longest_ms', 'flash_longer_than_an_interrupt'))
    print(f"the chip: {summary['flash_chip']}\nthe store: {summary['store']}\nnotes: {notes}\nresults: {out}")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
