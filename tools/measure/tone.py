"""A steady tone in place of the pedal's input, for the measuring runs: with it a gap or a fade shows at the output without
anybody playing. The firmware's own diagnostic words do it (INJBEGIN takes the memory of a loop, INJB fills it, INJ on plays
it in place of each block of the input, over the cable only): the loop is 440 samples at half the pedal's rate, eight
periods of a sine of 437 Hz at a quarter of full scale (-12 dBFS), 880 bytes of the pedal's memory until INJ free.

THE TONE IS HEARD at the pedal's output, through whatever chain plays, for as long as it is on. A run that uses it says so
before it starts and needs the flag --makes-sound; start() refuses without the console's leave for sound."""
from __future__ import annotations

import math
import struct

import answers

SAMPLES, PERIOD, LEVEL = 440, 55, 8192
HZ = 48077 / 2 / PERIOD
NOTICE = (f'THIS RUN MAKES SOUND: a steady tone of {HZ:.0f} Hz at about -12 dBFS is played in place of the input and is heard at the '
          "pedal's output, through the preset that plays, until the run ends. Turn the volume down first.")


def loop():
    return struct.pack(f'<{SAMPLES}h', *(round(LEVEL * math.sin(2 * math.pi * k / PERIOD)) for k in range(SAMPLES)))


def start(console):
    """The loop into the pedal, and on. Raises when the pedal does not answer as expected; the tone is then not on."""
    data = loop()
    if console.ask(f'INJBEGIN {SAMPLES}') != [f'OK INJBEGIN {SAMPLES}']:
        raise RuntimeError('INJBEGIN was not taken (no memory for the loop?)')
    for at in range(0, len(data), 88):
        part = data[at:at + 88]
        if console.ask(f'INJB {at} {part.hex()}') != [f'OK INJB {at} {len(part)}']:
            console.ask('INJ free')
            raise RuntimeError(f'INJB {at} was not taken')
    state = answers.inj(console.ask('INJ on'))
    if not state or state.get('on') != 1 or state.get('samples') != SAMPLES:
        console.ask('INJ free')
        raise RuntimeError(f'INJ on: {state}')
    return state


def stop(console):
    """Off, with the firmware's own fade, and the memory given back."""
    console.ask('INJ off')
    console.wait(0.05)
    return answers.inj(console.ask('INJ free'))
