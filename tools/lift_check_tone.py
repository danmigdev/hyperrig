"""Does sound pass? A tone through the pedal's program off the pedal, and what comes out.

    python -B tools/lift_check_tone.py BUILD OUT_FOLDER

BUILD is a built application (tools/build_hyperrig_mini_image.py). The tool has tools/lift_base_pedal.py write the application's
translated C into OUT_FOLDER, builds platform/rpi's hr_pedal with it (through WSL on Windows), and gives it a second of
silence with a tenth of a second of 1 kHz at a quarter of full level in its middle:

- in the pass-through mode the tone must come out as it went in, at once;
- in the playing mode, with the amp, and started as a pedal that is switched on, a tone must come out: louder than a twentieth
  of what went in, begun within ten milliseconds, and gone again behind it. How many frames later it comes out is said.

Why this check is there: the comparisons with the simulator (lift_check_sound.py, lift_check_console.py) compare the
translated C with the application's own code step for step, and both lack what on the pedal is not code but its chip: with the
last stage of the capture's network left to the chip's accelerator, both gave the same constant and no sound, and agreed.
What agrees with the simulator is the same code; whether sound passes is another question, and this asks it.

The same build with FAST_CHECK does the hand-written functions of the capture both ways (platform/rpi/core/hrfast.c) and says so.

Runs on a PC: not a test on a pedal or a Raspberry Pi, and no audio test: nothing is listened to. The exit code is 1 when a
tone does not pass."""
from __future__ import annotations

import argparse
import math
import shutil
import sys
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
import lift_base_pedal  # noqa: E402
import lift_check_functions as functions  # noqa: E402

RATE, AT, LENGTH, LEVEL = 48000, 24000, 4800, 2097152   # a second; the tone begins in its middle, lasts a tenth, a quarter of full level
STARTS = (('the pass-through mode', ['--mode', '1']), ('the playing mode', ['--mode', '2']), ('switched on as a pedal is', ['--on']))


def tone(path):
    frames = bytearray(3 * RATE)
    for k in range(AT, AT + LENGTH):
        frames[3 * k:3 * k + 3] = int(LEVEL * math.cos(2 * math.pi * 1000 * (k - AT) / RATE)).to_bytes(3, 'little', signed=True)
    with wave.open(str(path), 'wb') as f:
        f.setnchannels(1)
        f.setsampwidth(3)
        f.setframerate(RATE)
        f.writeframes(bytes(frames))


def left_of(path):
    with wave.open(str(path), 'rb') as f:
        width, channels, raw = f.getsampwidth(), f.getnchannels(), f.readframes(f.getnframes())
    return [int.from_bytes(raw[k:k + width], 'little', signed=True) for k in range(0, len(raw), width * channels)]


def heard(values):
    """Where the tone comes out, how loud, and what stands before and behind it: (first frame or None, top, before, behind)."""
    before = max(abs(v) for v in values[AT - 9600:AT - 200])
    top = max(abs(v) for v in values[AT:AT + LENGTH + 2400])
    behind = max(abs(v - values[-1]) for v in values[-4800:])
    middle = sum(values[AT - 9600:AT - 200]) / 9400    # what the path gives with silence, which the amp's is not quite
    first = next((k for k in range(AT - 200, AT + LENGTH) if abs(values[k] - middle) > max(8 * (before - abs(middle)) + 64, LEVEL / 100)), None)
    return first, top, before, behind


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('build', type=Path)
    parser.add_argument('out', type=Path)
    args = parser.parse_args(argv)
    pedal, programs = args.out / 'pedal', args.out / 'programs'
    if lift_base_pedal.main([str(args.build), str(pedal)]):
        return 2
    shutil.rmtree(programs, ignore_errors=True)
    programs.mkdir(parents=True)
    made = functions.shell(f'make -s -C {functions.linux(ROOT / "platform/rpi")} OUT={functions.linux(programs)} PEDAL={functions.linux(pedal)} FAST_CHECK=2000 pedal 2>&1 | '
                           f"grep -v 'Clock skew\\|modification time' | head -20")
    if not (programs / 'hr_pedal').is_file():
        print('hr_pedal was not built:\n' + made.stdout.decode('utf-8', 'replace')[:2000])
        return 2
    tone(args.out / 'tone.wav')
    bad = 0
    for name, how in STARTS:
        ran = functions.shell(f'cd {functions.linux(args.out)} && programs/hr_pedal pedal/base-image.bin tone.wav out.wav {" ".join(how)} 2>&1')
        said = ran.stdout.decode('utf-8', 'replace')
        if ran.returncode or 'NOT the same' in said:
            bad += 1
            print(f'{name}: the program failed: {said[:400]}')
            continue
        first, top, before, behind = heard(left_of(args.out / 'out.wav'))
        exact = how == ['--mode', '1']
        passes = first is not None and top > LEVEL / 20 and first - AT <= RATE // 100 and behind < top / 20 and (not exact or (first == AT and top == LEVEL and before == 0))
        bad += not passes
        where = 'no tone comes out' if first is None else f'the tone comes out {first - AT} frames ({1000 * (first - AT) / RATE:.2f} ms) later'
        print(f'{name}: {where}; its largest value {top} of {LEVEL} that went in; before it at most {before}, a tenth of a second behind it within {behind}'
              + ('' if passes else '  <-- NOT as it has to be'))
        for line in said.splitlines():
            if line.startswith("this machine's own functions"):
                print('  ' + line)
    print('a tone passes in every start' if not bad else f'{bad} of {len(STARTS)} starts do not pass a tone as they have to')
    return 1 if bad else 0


if __name__ == '__main__':
    raise SystemExit(main())
