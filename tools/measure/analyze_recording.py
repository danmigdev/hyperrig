"""Look at a recording of the pedal's output again: the silences to the sample and the shape of the fades around the
moments of a change (tools/measure/sound.py says what each measure is).

    python -B tools/measure/analyze_recording.py RUN_FOLDER
        the recording.wav of a run of m2_record.py or m3_swap.py with the marks of its records.json: one line a change
    python -B tools/measure/analyze_recording.py FILE.wav --at 96000 240000
        any WAV of 16 bits, looked at after these samples
    python -B tools/measure/analyze_recording.py FILE.wav --find
        no marks: every stretch of quiet samples in the file, as (where, how long)

--floor is the largest magnitude that still counts as quiet (2: the output gate writes zeros), --least the fewest quiet
samples that count as a silence (64), --json prints everything. Times are in samples of the pedal and in milliseconds at
its rate of 48,077 a second, whatever rate the file says. It needs numpy.

Offline: a file in, numbers out. What made the file, and whether that was a pedal, is not known here."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sound  # noqa: E402


def one_line(mark, got, label=''):
    if not got:
        return f'{label}at {mark}: outside the recording'
    longest = got['longest_silence']
    parts = [f"silent {longest['samples']} samples ({longest['ms']} ms) from {longest['at_ms']} ms" if longest else 'no silence',
             f"dip {got['dip']['ms']} ms" if got.get('dip') else 'no dip',
             f"departs {got['departs']['ms']} ms" if got.get('departs') else 'level kept']
    if longest:
        parts.append(f"fades {got.get('fade_out_samples')}/{got.get('fade_in_samples')} samples, steps {got.get('step_into')}/{got.get('step_out_of')}")
    return f"{label}at {mark} (level before {got['level_before_dbfs']} dBFS): " + '; '.join(parts)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('source', type=Path, help='a run folder with recording.wav and records.json, or a WAV file')
    parser.add_argument('--at', type=int, nargs='*', help='the samples after which to look')
    parser.add_argument('--find', action='store_true', help='every silence of the file')
    parser.add_argument('--floor', type=int, default=2)
    parser.add_argument('--least', type=int, default=64)
    parser.add_argument('--after', type=float, default=1.5, help='the seconds looked at after a mark')
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args(argv)
    folder = args.source if args.source.is_dir() else None
    rate, data = sound.read_wav(folder / 'recording.wav' if folder else args.source)
    out = {'file': str(folder / 'recording.wav' if folder else args.source), 'header_rate': rate, 'frames': int(len(data)), 'hardware_test': False}
    if args.find:
        found = sound.silences(sound.loudest(data), args.floor, args.least)
        out['silences'] = [{'at': s, 'samples': n, 'ms': round(n * 1000 / sound.RATE, 3)} for s, n in found]
        lines = [f"at {item['at']}: {item['samples']} samples ({item['ms']} ms)" for item in out['silences']] or ['no silence']
    else:
        marks = [(mark, '') for mark in args.at or []]
        if folder and not marks:
            records = json.loads((folder / 'records.json').read_bytes())
            marks = [(r['mark'], f"{r['class']} {r['word']}: ") for r in records if r.get('mark') is not None]
        if not marks:
            parser.error('give --at SAMPLES, --find, or a run folder whose records have marks')
        looked = [(mark, label, sound.look(data, mark, after=args.after, floor=args.floor, least=args.least)) for mark, label in marks]
        out['changes'] = [{'mark': mark, 'what': label.rstrip(': '), 'seen': got} for mark, label, got in looked]
        lines = [one_line(mark, got, label) for mark, label, got in looked]
    print(json.dumps(out, indent=2) if args.json else '\n'.join(lines))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
