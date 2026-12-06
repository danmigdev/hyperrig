"""Run M7 of the plan (docs/plans/20261206_012220_smoother_changes_1_5_0.md, 2.5 and 2.6): the latency from the input to
the output, on the probe build, without lab gear.

    the digital part    PROBE RING for each of the presets --light, --base and --heavy, five seconds each: the frames
                        that wait in the output ring when a block is made, the time a block takes from the input to
                        that moment, and from both the latency between the two DMA lanes (the block fills: 128 frames;
                        it is made; it waits; its half plays after the other: 64).
    what a chain adds   with --makes-sound: PROBE LAT INT for the same presets: a pulse in place of the input, found
                        where the output stage writes (the capture's half block, the limiter's 48 samples, a block's
                        own delay). THE PULSES ARE HEARD, through the preset, sixteen clicks in half a second.
    the whole           with --cable and --makes-sound: a patch cable from the pedal's output to its input. PROBE LAT
                        puts a pulse into an otherwise silent output and finds it in the input: the latency in
                        samples for a chain that adds nothing, converters included, three times. The output is silent
                        but for the pulses meanwhile; no music may play. The converters' part is that less the digital
                        part of the preset that was loaded.

The limiter is as the pedal has it (LIM is read and said in the summary); run it again with the limiter the other way to
see its 48 samples.

WHAT IT DOES TO THE PEDAL: it loads the three presets and stores nothing. With --makes-sound it makes clicks (and with
--cable silence around them); it says so first.

    python -B tools/measure/m7_latency.py --port COM4 --out build/measure/m7-01                             (the digital part)
    python -B tools/measure/m7_latency.py --port COM4 --out build/measure/m7-02 --makes-sound --cable
    python -B tools/measure/m7_latency.py --dry-run --makes-sound --cable --out build/measure/m7-dry

About one minute. Nothing here is a hardware or audio test by itself."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import answers  # noqa: E402
import runs  # noqa: E402
from console import write_json  # noqa: E402

RATE = 48077


def main(argv=None):
    parser = runs.arguments(__doc__, rounds=3, sound=True)
    parser.add_argument('--cable', action='store_true', help='a patch cable goes from the output to the input: the whole latency (needs --makes-sound)')
    parser.add_argument('--seconds', type=float, default=5, help='how long PROBE RING counts for each preset')
    args = parser.parse_args(argv)
    if args.cable and not args.makes_sound:
        parser.error('--cable puts pulses into the output: it needs --makes-sound')
    if args.makes_sound:
        print('THIS RUN MAKES SOUND: sixteen clicks in half a second for each preset, through the preset that plays' +
              ('; and with the cable, pulses in an otherwise silent output.' if args.cable else '.') + ' Turn the volume down first.')
    console, out, inv = runs.start(args, sound=args.makes_sound)
    presets, results, notes = inv['plist']['presets'], {}, []
    try:
        if not inv['probe']:
            raise SystemExit('this pedal does not answer PROBE IRQ: M7 needs the probe build (HYPERRIG_PROBE=1)')
        for key in ('light', 'base', 'heavy'):
            slot = getattr(args, key)
            if slot not in presets:
                notes.append(f'{key}: no preset in slot {slot}')
                continue
            loaded = answers.pload(console.ask(f'PLOAD {slot}', timeout=12))
            console.wait(1.5)
            console.ask('PROBE RING CLEAR')
            console.wait(args.seconds)
            ring = answers.ring(console.ask('PROBE RING'))
            row = {'slot': slot, 'name': presets[slot]['name'], 'missing': (loaded or {}).get('missing'), 'ring': ring}
            if ring and ring['n']:
                frames = lambda ticks: round(ticks * 128 / ring['period'], 1)
                row['digital'] = {'block_fills_frames': 128, 'made_in_frames': frames(ring['made'][1]), 'made_at_worst_frames': frames(ring['made'][2]),
                                  'waits_in_the_ring_frames': ring['fill'][1], 'waits_at_least_frames': ring['fill'][0], 'half_plays_after_frames': 64,
                                  'latency_frames': ring['latency'], 'latency_ms': ring['latency_ms'], 'underrun_frames': ring['und'], 'blocks_dropped': ring['full']}
            if args.makes_sound:
                chain = answers.lat(console.ask('PROBE LAT INT', timeout=8))
                row['chain_adds'] = {'samples': chain['median'], 'ms': chain['median_ms'], 'least': chain['least'], 'most': chain['most'],
                                     'found': chain['found'], 'rounds': chain['rounds']} if chain else 'no blocks were made'
                console.wait(0.5)
            results[key] = row
        if args.cable:
            slot = args.light if args.light in presets else args.base
            console.ask(f'PLOAD {slot}', timeout=12)
            console.wait(1.5)
            console.ask('PROBE RING CLEAR')
            rounds = []
            for k in range(args.rounds):
                got = answers.lat(console.ask('PROBE LAT', timeout=8))
                rounds.append(got and {key: got[key] for key in ('rounds', 'found', 'least', 'most', 'median', 'median_ms', 'level', 'delays')})
                console.wait(0.5)
            ring = answers.ring(console.ask('PROBE RING'))
            found = [r['median'] for r in rounds if r and r['found']]
            whole = sorted(found)[len(found) // 2] if found else None
            results['cable'] = {'loaded': slot, 'rounds': rounds, 'latency_samples': whole, 'latency_ms': round(whole * 1000 / RATE, 3) if whole is not None else None,
                                'digital_latency_frames_meanwhile': ring and ring['latency'],
                                'converters_and_cable_samples': whole - ring['latency'] if whole is not None and ring and ring['latency'] >= 0 else None}
            if whole is None:
                notes.append('PROBE LAT found no pulse: is the cable in, from the output to the input?')
        console.ask(f'PLOAD {args.base}', timeout=12)
    finally:
        console.close()
    summary = {'run': 'M7', 'firmware': inv['hrid'], 'clock_mhz': (inv['clkstate'] or {}).get('mhz'), 'limiter': inv['lim'],
               'latency': results, 'notes': notes + ['frames and samples are of the pedal: 48,077 a second, 20.8 microseconds each'],
               **runs.nature(inv['dry_run'])}
    write_json(out / 'summary.json', summary)
    for key, row in results.items():
        if key == 'cable':
            print(f"the whole, by the cable: {row['latency_samples']} samples ({row['latency_ms']} ms); converters and cable: {row['converters_and_cable_samples']} samples")
        elif 'digital' in row:
            d = row['digital']
            print(f"{key:5s} '{row['name']}': {d['latency_frames']} frames ({d['latency_ms']} ms) between the DMA lanes: 128 + made {d['made_in_frames']} + "
                  f"waiting {d['waits_in_the_ring_frames']} (least {d['waits_at_least_frames']}) + 64; the chain adds {row.get('chain_adds', 'not measured')}")
    print(f'notes: {notes}\nresults: {out}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
