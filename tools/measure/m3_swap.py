"""Run M3 of the plan (docs/plans/20261206_012220_smoother_changes_1_5_0.md, 2.5): what a capture swap of the same shape is
at the pedal's output. The first result to look at, since it decides item A1 of the plan's section 3.

By the code, a capture is put in while the output gate is closed, and the gate also covers the flash read of the capture:
the output would be silent for the whole install (expected 100 to 150 ms), and the delays and reverbs would not be heard
ringing through it. The documents say the capture is back some 6 ms after it was asked, measured inside the chain. This
run changes the capture two ways, CLOAD between two captures of the library (class T9) and a scene with a capture of its
own (class T8c), and says which of the two the pedal shows:

    with --makes-sound and the USB sound card on: from a recording of the output, to the sample (as M2);
    on a probe build: from the block trace (the gate applied, the capture's own gate, the quiet blocks);
    with neither: only the pedal's own times (SNAP's ms, the time to the answer of CLOAD), which do not decide it.

WHAT IT DOES TO THE PEDAL: it changes the capture that plays, about forty times. It stores nothing. With --makes-sound it
PLAYS A TONE in place of the input for the run (heard at the output; it says so first).

    python -B tools/measure/m3_swap.py --port COM4 --out build/measure/m3-01 --makes-sound
    python -B tools/measure/m3_swap.py --port COM4 --out build/measure/m3-01          (a probe build: the trace alone)
    python -B tools/measure/m3_swap.py --dry-run --makes-sound --out build/measure/m3-dry

About three minutes. Nothing here is a hardware or audio test by itself: the verdict is what one pedal showed."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import runs  # noqa: E402
from console import write_json  # noqa: E402


def verdict(summary):
    """Which of the two the figures show, and from what."""
    out = {}
    for name, row in summary['classes'].items():
        said = {'apply_ms': (row.get('apply_ms') or {}).get('median'), 'time_to_answer_ms': (row.get('host_ms') or {}).get('median')}
        if row.get('silence_ms'):
            ms = row['silence_ms']['median']
            said.update({'from': 'the recording of the output', 'silence_ms': ms, 'fade_out_samples': (row.get('fade_out_samples') or {}).get('median'),
                         'says': 'the output is silent for the whole install' if ms >= 20 else 'the output is not silent: at most a short dip'})
        elif row.get('gate_closed_ms'):
            ms = row['gate_closed_ms']['median']
            said.update({'from': 'the block trace of the probe build', 'gate_closed_ms': ms, 'quiet_ms': (row.get('quiet_ms') or {}).get('median'),
                         'capture_gate_blocks': (row.get('capture_gate_blocks') or {}).get('median'),
                         'says': 'the output gate is closed for the whole install' if ms >= 20 else "the output gate stays open: only the capture's own gate"})
        else:
            said.update({'from': "the pedal's own times only", 'says': 'not decided: it needs the recording (--makes-sound) or a probe build'})
        out[name] = said
    return out


def main(argv=None):
    parser = runs.arguments(__doc__, rounds=10, sound=True)
    parser.add_argument('--device', default='Tank-M HyperRig', help='a part of the name of the recording device')
    args = parser.parse_args(argv)
    args.classes = args.classes or 'T9,T8c'
    console, out, inv = runs.start(args, sound=args.makes_sound)
    on = False
    try:
        table, missing = runs.classes(args, inv, console)
        on = runs.with_tone(console, args)
        if on:
            records, recording = runs.record_run(console, table, args.rounds, args, out, probe=inv['probe'])
        else:
            print('M3 without the tone: no recording; ' + ('the block trace of the probe build decides.' if inv['probe'] else 'only the times the pedal says.'))
            records, recording = runs.run_classes(console, table, args.rounds, probe=inv['probe']), None
        summary = runs.finish(console, out, inv, records, table, missing, run='M3', extra={'recording': recording})
    finally:
        if on:
            runs.tone.stop(console)
        console.close()
    summary['verdict'] = verdict(summary)
    write_json(out / 'summary.json', summary)
    runs.show(summary, ('apply_ms', 'host_ms', 'silence_ms', 'dip_ms', 'gate_closed_ms', 'quiet_ms', 'capture_gate_blocks'))
    for name, said in summary['verdict'].items():
        print(f"{name}: {said['says']} (from {said['from']})")
    print(f'results: {out}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
