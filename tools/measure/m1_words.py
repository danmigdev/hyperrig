"""Run M1 of the plan (docs/plans/20261206_012220_smoother_changes_1_5_0.md, 2.5): each class of change with the words the
firmware 1.3.0 already has, no probe build needed.

For each change: FXS, STAT and EVT before; the word (PLOAD, SNAP, CLOAD, ILOAD) and its answer; FXS, STAT and EVT after.
It gives, for each class: the apply's time as the pedal says it (`ms`, close to the gate-closed time on the slow way) and its
spread, in which a wait of a 10 ms tick shows as a step; pauses, holds and gate settles for a change; pauses and holds that
were not answered at once; frames of output underrun, input blocks lost, blocks dropped; the preflight's time; and whether
the quick way is taken where the code says.

WHAT IT DOES TO THE PEDAL: it loads presets and scenes and changes the capture and the cab IR that play, so the sound
changes many times. It stores nothing and plays no tone. With --allow-chain-edit it also takes a block out of the chain that
plays (FXR) and gives the cab block an IR of its own (FXIR), in the pedal's memory only.

    python -B tools/measure/m1_words.py --port COM4 --out build/measure/m1-01
    python -B tools/measure/m1_words.py --dry-run --out build/measure/m1-dry      (no port: the words, and a pedal made of text)

Twenty rounds of every class take about twenty-five minutes. Nothing here is a hardware test by itself: the folder holds what
one pedal answered."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import runs  # noqa: E402


def main(argv=None):
    args = runs.arguments(__doc__, rounds=20).parse_args(argv)
    print('M1: this run changes what plays (presets, scenes, capture, cab IR) many times. It stores nothing and plays no tone.')
    console, out, inv = runs.start(args)
    try:
        table, missing = runs.classes(args, inv, console)
        records = runs.run_classes(console, table, args.rounds)
        summary = runs.finish(console, out, inv, records, table, missing, run='M1')
    finally:
        console.close()
    runs.show(summary, ('apply_ms', 'host_ms', 'pauses', 'holds', 'gate_settles', 'waits_that_fell_to_ticks', 'underrun_frames', 'input_blocks_lost'))
    print(f'results: {out}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
