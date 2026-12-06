"""Run M8 of the plan (docs/plans/20261206_012220_smoother_changes_1_5_0.md, 2.5): a session of ten minutes with changes
mixed from every class, on the probe build, to see whether the output's reserve, and with it the latency, creeps.

By the code, every underrun of the output leaves it that many frames further behind for good, until the engine starts
again. So: a change every few seconds, taken in turn from the classes this pedal has the presets for; and once a minute
PROBE RING (what waited in the output ring in that minute, and the latency from it), STAT (lost input blocks, zero
frames, dropped blocks) and PSTAT (erases in the background and inside a save), each minute counted by itself
(PROBE RING CLEAR). With --save-slot N the preset of that slot is saved again once in each minute it is loaded.

It gives the reserve and the digital latency minute by minute, their change from the first minute to the last, the
underruns, and whether a save ever had to erase a block itself.

WHAT IT DOES TO THE PEDAL: it changes what plays about a hundred times. It stores nothing unless --save-slot is given, and
with --makes-sound PLAYS A TONE in place of the input for the ten minutes (heard at the output; it says so first).

    python -B tools/measure/m8_session.py --port COM4 --out build/measure/m8-01 --makes-sound
    python -B tools/measure/m8_session.py --dry-run --minutes 2 --out build/measure/m8-dry

Ten minutes by default. Nothing here is a hardware or audio test by itself."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import answers  # noqa: E402
import runs  # noqa: E402
from console import write_json  # noqa: E402


def main(argv=None):
    parser = runs.arguments(__doc__, rounds=1, sound=True)
    parser.add_argument('--minutes', type=float, default=10)
    parser.add_argument('--every', type=float, default=6, help='seconds from one change to the next')
    parser.add_argument('--save-slot', type=int, help='also save the preset of this scratch slot again, once in a minute')
    args = parser.parse_args(argv)
    console, out, inv = runs.start(args, sound=args.makes_sound, save_slots=[args.save_slot] if args.save_slot is not None else ())
    minutes, changes, on = [], [], False
    try:
        if not inv['probe']:
            raise SystemExit('this pedal does not answer PROBE IRQ: M8 needs the probe build (HYPERRIG_PROBE=1)')
        table, missing = runs.classes(args, inv, console)
        on = runs.with_tone(console, args)
        # the legs of every class in turn; a class's setup goes before its first leg each time round
        plan = [(name, [*cls['setup'], *leg['pre']] if at == 0 else leg['pre'], leg['word']) for name, cls in table.items() for at, leg in enumerate(cls['legs'])]
        if not plan:
            raise SystemExit('no class can run on this pedal')
        console.ask(f'PLOAD {args.base}', timeout=12)
        console.wait(2.0)
        console.ask('PROBE RING CLEAR')
        console.ask('PROBE IRQ CLEAR')
        start = minute_from = console.now()
        first = runs.counters(console)
        k = 0
        steps = int(args.minutes * 60 / args.every) if inv['dry_run'] else None
        while (k < steps) if steps is not None else (console.now() - start < args.minutes * 60):
            name, pre, word = plan[k % len(plan)]
            for w in pre:
                console.ask(w, timeout=12)
            lines = console.ask(word, timeout=12)
            changes.append({'at_s': round(console.now() - start, 1), 'class': name, 'word': word, 'read': runs.read_answer(word, lines), 'error': answers.error(lines)})
            k += 1
            due = steps is not None and k % max(1, int(60 / args.every)) == 0 or steps is None and console.now() - minute_from >= 60
            if due:
                if args.save_slot is not None and args.save_slot in inv['plist']['presets']:
                    console.ask(f'PLOAD {args.save_slot}', timeout=12)
                    runs.loaded_is(console, args.save_slot)
                    console.ask(f"PSAVE {args.save_slot} {inv['plist']['presets'][args.save_slot]['name']}", timeout=12)
                ring, now = answers.ring(console.ask('PROBE RING')), runs.counters(console)
                minutes.append({'minute': len(minutes) + 1, 'ring': ring, 'irq': answers.irq(console.ask('PROBE IRQ')), 'audio': now['aud'],
                                'store': answers.pstat(console.ask('PSTAT')), 'block': now['stg'].get('blk')})
                console.ask('PROBE RING CLEAR')
                console.ask('PROBE IRQ CLEAR')
                minute_from = console.now()
                print(f"minute {len(minutes)}: waiting {ring and ring['fill']} frames, latency {ring and ring['latency']} frames, und {ring and ring['und']}")
            else:
                console.wait(args.every)
        last = runs.counters(console)
        console.ask(f'PLOAD {args.base}', timeout=12)
    finally:
        if on:
            runs.tone.stop(console)
        console.close()
    good = [m for m in minutes if m['ring'] and m['ring']['n']]
    creep = {'first_minute': good[0]['ring'], 'last_minute': good[-1]['ring'],
             'latency_change_frames': good[-1]['ring']['latency'] - good[0]['ring']['latency'],
             'waiting_change_frames': good[-1]['ring']['fill'][1] - good[0]['ring']['fill'][1],
             'latency_most_frames': max(m['ring']['latency'] for m in good), 'latency_least_frames': min(m['ring']['latency'] for m in good)} if good else None
    store_first, store_last = inv['pstat'] or {}, (minutes[-1]['store'] if minutes else None) or {}
    summary = {'run': 'M8', 'firmware': inv['hrid'], 'clock_mhz': (inv['clkstate'] or {}).get('mhz'), 'changes': len(changes),
               'refused': [c for c in changes if c['error']], 'minutes': len(minutes), 'creep': creep,
               'in_all': {n: last['aud'].get(n, 0) - first['aud'].get(n, 0) for n in ('und', 'ovr', 'full')},
               'erased_in_the_background': store_last.get('bg', 0) - store_first.get('bg', 0), 'erased_inside_a_save': store_last.get('sync', 0) - store_first.get('sync', 0),
               'not_run': missing, **runs.nature(inv['dry_run'])}
    write_json(out / 'records.json', {'changes': changes, 'minutes': minutes})
    write_json(out / 'summary.json', summary)
    print(f"{len(changes)} changes in {len(minutes)} minutes; underrun frames {summary['in_all']['und']}, input blocks lost {summary['in_all']['ovr']}, blocks dropped {summary['in_all']['full']}")
    print(f'the reserve and the latency: {creep and {k: creep[k] for k in ("latency_change_frames", "waiting_change_frames", "latency_least_frames", "latency_most_frames")}}')
    print(f'results: {out}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
