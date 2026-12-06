"""Run M6 of the plan (docs/plans/20261206_012220_smoother_changes_1_5_0.md, 2.5): what a change does to the music from a
phone, on the probe build.

A phone plays a steady track over Bluetooth for the whole run: that is the owner's part, and the script only checks that
a stream is on before it starts (PROBE MUSIC). For each change: PROBE MUSIC CLEAR and PROBE IRQ CLEAR; the word; a
second and a half; PROBE MUSIC and PROBE IRQ. It gives, for each class: the mixer's underruns and new starts a change
(each underrun is a hole until the queue is back at its target), the half blocks with a stream on and nothing played
(times 1.33 ms: the music's silence), the fewest frames queued, the longest time the task that moves the packets was
kept from the processor, the longest gap between packets as they came, whether the output's hook had to be put back,
and the longest gap between two interrupts of the sound.

The classes default to T1, T4, T6, T8a and T8c (a quick preset change, another capture, both, a scene of knobs, a
scene's capture); --classes names others. With --save-slot N the preset in slot N is also saved again five times with
the music playing.

WHAT IT DOES TO THE PEDAL: it changes what plays many times, while the music plays. It stores nothing unless --save-slot
is given, and plays no tone. The music is heard, and so are its gaps: that is what is measured.

    python -B tools/measure/m6_music.py --port COM4 --out build/measure/m6-01
    python -B tools/measure/m6_music.py --dry-run --out build/measure/m6-dry

Twenty changes of each class take about six minutes. Nothing here is a hardware or audio test by itself: what was heard is
the owner's to say."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import answers  # noqa: E402
import runs  # noqa: E402
from console import write_json  # noqa: E402


def music_change(console, word, per_ms):
    console.ask('PROBE MUSIC CLEAR')
    console.ask('PROBE IRQ CLEAR')
    before = answers.music(console.ask('PROBE MUSIC'))
    lines = console.ask(word, timeout=12)
    console.wait(1.5)
    after, irq = answers.music(console.ask('PROBE MUSIC')), answers.irq(console.ask('PROBE IRQ'))
    if not before or not after:
        raise SystemExit('PROBE MUSIC was not answered as the probe build answers it')
    more = after['more']
    return {'word': word, 'answer': lines, 'read': runs.read_answer(word, lines), 'error': answers.error(lines),
            'music': {'underruns': after['out']['underruns'] - before['out']['underruns'], 'starts': after['out']['starts'] - before['out']['starts'],
                      'silent_half_blocks': more['dry'], 'silent_ms': round(more['dry'] * 64000 / 48077, 1), 'fewest_frames_queued': more['least'],
                      'host_kept_away_ms': round(more['work_most'] / per_ms, 1) if per_ms else None, 'hook_put_back': more['hook'],
                      'longest_gap_between_packets_ms': round(after['link']['gap_most'] / per_ms, 1) if per_ms else None,
                      'gaps_over_30_ms': after['link']['long_gaps'], 'queued_now': after['out']['queued']},
            'irq': irq}


def main(argv=None):
    parser = runs.arguments(__doc__, rounds=10)
    parser.add_argument('--save-slot', type=int, help='also save the preset of this scratch slot again, five times, with the music playing')
    args = parser.parse_args(argv)
    args.classes = args.classes or 'T1,T4,T6,T8a,T8c'
    print('M6: the phone has to be playing a steady track over Bluetooth NOW and until the run ends. This run changes what plays many times'
          + (f' and SAVES the preset of slot {args.save_slot} again five times.' if args.save_slot is not None else '; it stores nothing.'))
    console, out, inv = runs.start(args, save_slots=[args.save_slot] if args.save_slot is not None else ())
    records, table, missing = [], {}, {}
    try:
        if not inv['probe']:
            raise SystemExit('this pedal does not answer PROBE IRQ: M6 needs the probe build (HYPERRIG_PROBE=1)')
        state = answers.music(console.ask('PROBE MUSIC'))
        if not state:
            raise SystemExit('PROBE MUSIC was not answered: this build has no music')
        if not inv['dry_run'] and not (state['out']['starts'] and state['out']['queued']):
            raise SystemExit(f"no music is playing (PROBE MUSIC: {state['out']}): start a track on the phone and run it again")
        per_ms = ((inv['clkstate'] or {}).get('mhz') or 0) * 1000 // 6
        table, missing = runs.classes(args, inv, console)
        for name, cls in table.items():
            print(f"{name}: {cls['what']} ({args.rounds} rounds)")
            for word in cls['setup']:
                console.ask(word, timeout=12)
            console.wait(2.0)
            for k in range(args.rounds):
                for at, leg in enumerate(cls['legs']):
                    for word in leg['pre']:
                        console.ask(word, timeout=12)
                    record = music_change(console, leg['word'], per_ms)
                    record.update({'class': name, 'round': k, 'leg': at})
                    records.append(record)
        if args.save_slot is not None and args.save_slot in inv['plist']['presets']:
            name = inv['plist']['presets'][args.save_slot]['name']
            table['PSAVE'] = {'what': 'a preset saved with the music playing', 'expected': 'page programs without a gate'}
            console.ask(f'PLOAD {args.save_slot}', timeout=12)
            console.wait(2.0)
            for k in range(5):
                runs.loaded_is(console, args.save_slot)
                record = music_change(console, f'PSAVE {args.save_slot} {name}', per_ms)
                record.update({'class': 'PSAVE', 'round': k, 'leg': 0})
                records.append(record)
                console.wait(3.0)
        console.ask(f'PLOAD {args.base}', timeout=12)
    finally:
        console.close()
    spread = runs.spread
    classes = {}
    for name, cls in table.items():
        mine = [r for r in records if r['class'] == name]
        if mine:
            classes[name] = {'what': cls['what'], 'changes': len(mine),
                             'changes_with_an_underrun': sum(1 for r in mine if r['music']['underruns']),
                             **{key: spread(r['music'][key] for r in mine) for key in ('underruns', 'starts', 'silent_ms', 'fewest_frames_queued', 'host_kept_away_ms',
                                                                                    'longest_gap_between_packets_ms', 'hook_put_back')},
                             'interrupt_gap_most_periods': spread(r['irq']['most_periods'] for r in mine if r['irq']),
                             'interrupt_gaps_over_two_periods': spread(r['irq']['over_two'] for r in mine if r['irq']),
                             'apply_ms': spread(r['read']['ms'] for r in mine if r['read'] and 'ms' in r['read'])}
    summary = {'run': 'M6', 'firmware': inv['hrid'], 'clock_mhz': (inv['clkstate'] or {}).get('mhz'), 'classes': classes,
               'not_run': missing, **runs.nature(inv['dry_run']),
               'notes': ['an underrun is a hole in the music until its queue is back at 30 ms', 'what was heard is not in this file']}
    write_json(out / 'records.json', records)
    write_json(out / 'summary.json', summary)
    runs.show(summary, ('changes_with_an_underrun', 'underruns', 'silent_ms', 'fewest_frames_queued', 'host_kept_away_ms', 'longest_gap_between_packets_ms',
                        'interrupt_gap_most_periods', 'apply_ms'))
    print(f'results: {out}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
