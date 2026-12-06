"""Run M4 of the plan (docs/plans/20261206_012220_smoother_changes_1_5_0.md, 2.5): each class of change on the probe build
(HYPERRIG_PROBE=1), with its words armed around every change.

For each change: PROBE IRQ CLEAR, PROBE FLASH CLEAR, PROBE RING CLEAR and PROBE GAP ARM; the word; then the trace
(PROBE GAP, PROBE GAP DUMP) and the counts (PROBE IRQ, PROBE FLASH, PROBE RING). It gives, for each class: the blocks with
the output gate applied and when, the blocks of zeros, the quiet stretch, what was asked of the sound task in which order
(pause, hold, the capture's own gate), the latest block, the longest gap between two interrupts of the sound, the number
and length of the flash transactions inside the change and what the storage was doing in the long ones, and the output
ring's reserve. Times from a trace are in blocks of 2.66 ms. traces.json holds the output's peak of each block.

With --makes-sound the tone plays in place of the input, so that "quiet" means something: without it only the flags and
counts are meaningful.

WHAT IT DOES TO THE PEDAL: it changes what plays many times and stores nothing. With --makes-sound it PLAYS A TONE in place
of the input for the run (heard at the output; it says so first). The probe's own cost while a trace is armed is about
2,800 instructions a block (tools/check_mini_probe.py), under one percent of a block.

    python -B tools/measure/m4_traces.py --port COM4 --out build/measure/m4-01 --makes-sound
    python -B tools/measure/m4_traces.py --dry-run --out build/measure/m4-dry

Five rounds of every class take about fifteen minutes. Nothing here is a hardware or audio test by itself."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import runs  # noqa: E402


def main(argv=None):
    args = runs.arguments(__doc__, rounds=5, sound=True).parse_args(argv)
    console, out, inv = runs.start(args, sound=args.makes_sound)
    on = False
    try:
        if not inv['probe']:
            raise SystemExit('this pedal does not answer PROBE IRQ: M4 needs the probe build (HYPERRIG_PROBE=1)')
        table, missing = runs.classes(args, inv, console)
        on = runs.with_tone(console, args)
        if not on:
            print('M4 without the tone: the flags and the counts are measured; "quiet" and "zero" blocks mean nothing without a signal.')
        records = runs.run_classes(console, table, args.rounds, probe=True)
        summary = runs.finish(console, out, inv, records, table, missing, run='M4', extra={'tone': on})
    finally:
        if on:
            runs.tone.stop(console)
        console.close()
    runs.show(summary, ('apply_ms', 'gate_closed_ms', 'quiet_ms', 'paused_blocks', 'held_blocks', 'capture_gate_blocks', 'latest_block_periods',
                        'interrupt_gap_most_periods', 'flash_transactions', 'flash_longest_ms', 'flash_total_ms', 'ring_reserve_least_frames'))
    print(f'results: {out}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
