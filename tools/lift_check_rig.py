"""The pedal's own effects inside the Pi's rig (platform/rpi, built with BASE=FOLDER) against the samples the simulator gave.

    python -B tools/lift_check_rig.py RIG_BUILD BASE_FOLDER EFFECTS_CHECK_FOLDER TYPE [TYPE ...]

RIG_BUILD is the OUT folder of `make -C platform/rpi OUT=... BASE=BASE_FOLDER`; EFFECTS_CHECK_FOLDER is an output folder of
tools/lift_check_effect.py, whose answers are the samples that the simulator and the translated C agreed on for each type, block
after block, on that check's signal. Here the same signal goes through `hr_rig` with a preset of one line that has the one effect,
at its defaults and with the limiter off, and the left output is compared with those samples: what is beyond 24 bits is held at
the ends on both sides, as a WAV file holds it.

The check of the effects runs each block without the count of blocks moving, the rig moves it by one a block as the pedal does:
an effect that reads that count can differ here for that reason, and the answer says which blocks do. Runs on a PC (the rig
through WSL on Windows): not a test on a Raspberry Pi and no audio test."""
from __future__ import annotations

import struct
import sys
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
import lift_check_effect as effect  # noqa: E402
import lift_check_functions as functions  # noqa: E402

FULL, BLOCK = 8388608, 128


def held(v):
    v = v - (1 << 32) if v & 0x80000000 else v
    return max(-FULL, min(FULL - 1, v))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    rig, base, checked, types = Path(argv[0]), Path(argv[1]), Path(argv[2]), [int(x) for x in argv[3:]]
    table = (base / 'hr_base_table.h').read_text(encoding='utf-8')
    names = {}
    for line in table.splitlines():
        if line.strip().startswith('{ "'):
            parts = line.strip().split(',')
            names[int(parts[1])] = parts[0].split('"')[1]
    bad = 0
    for kind in types:
        answers = checked / f'answers-{kind}.txt'
        if not answers.exists() or kind not in names:
            print(f'type {kind}: no answers of the effects\' check, or no such effect in the table')
            continue
        dumps = [[held(int(v, 16)) for v in x.split()[1:]] for x in answers.read_text(encoding='ascii').splitlines() if x.startswith('dump')]
        sound = effect.signal(len(dumps))
        work = rig / f'check-{kind}'
        work.mkdir(exist_ok=True)
        with wave.open(str(work / 'in.wav'), 'wb') as f:
            f.setnchannels(1)
            f.setsampwidth(3)
            f.setframerate(48000)
            f.writeframes(b''.join(struct.pack('<i', v)[:3] for v in sound))
        (work / 'one.rig').write_bytes(f'hyperrig-rig 1\nline\n  base {names[kind]}\noutput\n  limiter off\n'.encode('ascii'))
        ran = functions.shell(f'cd {functions.linux(work)} && HR_BASE_IMAGE={functions.linux(base)}/base-image.bin {functions.linux(rig)}/hr_rig one.rig in.wav out.wav 2>&1')
        said = ran.stdout.decode('utf-8', 'replace').strip()
        if ran.returncode:
            print(f'type {kind} ({names[kind]}): the rig does not run it: {said[:200]}')
            bad += 1
            continue
        with wave.open(str(work / 'out.wav'), 'rb') as f:
            data = f.readframes(f.getnframes())
        left = [int.from_bytes(data[i:i + 3], 'little', signed=True) for i in range(0, len(data), 6)]
        blocks = [left[k * BLOCK:(k + 1) * BLOCK] for k in range(len(dumps))]
        different = [k for k, (a, b) in enumerate(zip(blocks, dumps)) if a != b]
        if different:
            bad += 1
            k = different[0]
            i = next(i for i, (x, y) in enumerate(zip(blocks[k], dumps[k])) if x != y)
            print(f'type {kind} ({names[kind]}): {len(different)} of {len(dumps)} blocks differ, the first is block {k}: sample {i} is {blocks[k][i]}, the check\'s {dumps[k][i]}')
        else:
            print(f'type {kind} ({names[kind]}): {len(dumps)} blocks through the rig, every sample the check\'s')
    return 1 if bad else 0


if __name__ == '__main__':
    raise SystemExit(main())
