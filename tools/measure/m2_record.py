"""Run M2 of the plan (docs/plans/20261206_012220_smoother_changes_1_5_0.md, 2.5): each class of change with a steady tone in
place of the input, and the pedal's output recorded over its USB sound card; no probe build needed.

The recording holds the blocks the output stage wrote, so every silence the sound task makes is in it to the sample: how
long the output gate stays closed, the shape of the way into the silence and out of it, a pause where no gate is closed
(the level departs), the capture's own dip. What a late interrupt does to the DMA is not in it (the probe build and the
patch cable are for that). For each change the answer's own figures are taken as in M1.

Before it: USB audio turned on in the editor (Settings, Connections, USB audio; the pedal restarts with it, and it takes a
little of the room for blocks, so MEM and FXS of this run are not those of M1), and the packages of
tools/measure/record_usb.py. With a probe build, --traces adds the block trace and the counts of M4 to each change.

WHAT IT DOES TO THE PEDAL: it PLAYS A TONE in place of the input for the whole run (heard at the output: it needs
--makes-sound and says so first), and changes what plays many times. It stores nothing.

    python -B tools/measure/m2_record.py --port COM4 --out build/measure/m2-01 --makes-sound [--device "Tank-M HyperRig"]
    python -B tools/measure/m2_record.py --dry-run --makes-sound --out build/measure/m2-dry

Five rounds of every class take about ten minutes; the recording is some 100 MB. The folder also gets recording.wav, which
tools/measure/analyze_recording.py reads again. Nothing here is a hardware or audio test by itself."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import runs  # noqa: E402
import tone  # noqa: E402


def main(argv=None):
    parser = runs.arguments(__doc__, rounds=5, sound=True)
    parser.add_argument('--device', default='Tank-M HyperRig', help='a part of the name of the recording device')
    parser.add_argument('--traces', action='store_true', help='on a probe build: the block trace and the counts of M4 for each change as well')
    args = parser.parse_args(argv)
    if not args.makes_sound:
        parser.error('M2 is nothing without the tone in place of the input, which is heard at the output: pass --makes-sound when that is in order')
    console, out, inv = runs.start(args, sound=True)
    on = False
    try:
        table, missing = runs.classes(args, inv, console)
        on = runs.with_tone(console, args)
        records, recording = runs.record_run(console, table, args.rounds, args, out, probe=args.traces and inv['probe'])
        summary = runs.finish(console, out, inv, records, table, missing, run='M2', extra={'recording': recording, 'tone_hz': round(tone.HZ, 2)},
                              notes=['silence_ms is the longest run of quiet samples after a change, in samples of the pedal (48,077 a second)',
                                     'fade_*_samples are estimates from the level, good to about a quarter of the tone\'s period (27 samples)'])
    finally:
        if on:
            tone.stop(console)
        console.close()
    runs.show(summary, ('apply_ms', 'silence_ms', 'silent_ms_in_all', 'dip_ms', 'departs_ms', 'fade_out_samples', 'fade_in_samples', 'step_into_silence',
                        'gate_closed_ms'))
    print(f'results: {out}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
