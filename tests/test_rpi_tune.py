"""The tuner of the Pi's own (platform/rpi/core/hrtune.c): tones of known pitch, with harmonics as a string has them, at the
pedal's input rate, and the TUNE line it answers.

It needs a C compiler for Linux: the machine's own on Linux, the one of WSL on Windows; without it it is skipped. A run on a PC:
not a test on a Raspberry Pi, and no audio test."""
from __future__ import annotations

import math
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tests'))
from test_rpi_core import PLATFORM, linux, shell, tools  # noqa: E402

HARNESS = r'''
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include "hrtune.h"
/* tune HZ REFERENCE LEVEL OCTAVE_SHARE: 0.3 s of a tone (and its octave at that share) in blocks of 128, then TUNE */
int main(int argc, char **argv)
{
    static struct hr_tune t;
    const double hz = atof(argv[1]), reference = atof(argv[2]), level = atof(argv[3]), octave = atof(argv[4]);
    int32_t block[128];
    char line[200];
    long k = 0;
    int b, i;
    for (b = 0; b < 48000 * 3 / 10 / 128; ++b) {
        for (i = 0; i < 128; ++i, ++k) {
            const double s = sin(2 * M_PI * hz * k / 48000.0) + octave * sin(4 * M_PI * hz * k / 48000.0) + 0.2 * sin(6 * M_PI * hz * k / 48000.0);
            block[i] = (int32_t)lround(8388607.0 * level * s / (1.2 + octave));
        }
        hr_tune_feed(&t, block, 128);
    }
    hr_tune_line(&t, reference, line, sizeof line);
    fputs(line, stdout);
    return 0;
}
'''
LINE = re.compile(r'TUNE ([A-G]#?)(-?\d+) hz=(\d+\.\d\d) cents=([+-]\d+\.\d) conf=(\d+) n=(\d+) level=(-?\d+) ons=(\d+)\n')


@unittest.skipUnless(tools(), 'no C compiler for Linux here (on Windows: WSL)')
class Tuner(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = Path(tempfile.mkdtemp(prefix='hrtune-'))
        (cls.folder / 'tune.c').write_bytes(HARNESS.encode('ascii'))
        made = shell(f'gcc -O2 -std=c11 -D_DEFAULT_SOURCE -I{linux(PLATFORM / "core")} -o {linux(cls.folder / "tune")} '
                     f'{linux(cls.folder / "tune.c")} {linux(PLATFORM / "core" / "hrtune.c")} -lm 2>&1')
        if made.returncode:
            raise AssertionError(made.stdout.decode('utf-8', 'replace'))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.folder, ignore_errors=True)

    def tune(self, hz, reference=440, level=0.25, octave=0.5):
        ran = shell(f'{linux(self.folder / "tune")} {hz} {reference} {level} {octave}')
        return ran.stdout.decode('ascii')

    def test_the_open_strings_and_a_high_note(self):
        for hz, note in ((82.41, 'E2'), (110.0, 'A2'), (146.83, 'D3'), (196.0, 'G3'), (246.94, 'B3'), (329.63, 'E4'), (1318.51, 'E6')):
            with self.subTest(hz=hz):
                m = LINE.fullmatch(self.tune(hz))
                self.assertIsNotNone(m, self.tune(hz))
                self.assertEqual(m[1] + m[2], note)
                self.assertLess(abs(float(m[4])), 1.0, m.group())         # within a cent of the note
                self.assertLess(abs(float(m[3]) - hz) / hz, 0.001, m.group())
                self.assertGreaterEqual(int(m[5]), 80)

    def test_cents_and_the_reference(self):
        m = LINE.fullmatch(self.tune(1000.0))                               # B5 is 987.77 Hz: 1 kHz is 21.3 cents sharp
        self.assertEqual((m[1] + m[2], m[3]), ('B5', '1000.00'))
        self.assertAlmostEqual(float(m[4]), 21.3, delta=0.3)
        m = LINE.fullmatch(self.tune(432.0, reference=432))                 # A at 432 Hz is A, in tune
        self.assertEqual(m[1] + m[2], 'A4')
        self.assertLess(abs(float(m[4])), 0.5)
        m = LINE.fullmatch(self.tune(440.0 * 2 ** (-0.3 / 12)))             # 30 cents flat
        self.assertEqual(m[1] + m[2], 'A4')
        self.assertAlmostEqual(float(m[4]), -30.0, delta=0.5)

    def test_a_strong_octave_is_not_taken_for_the_note(self):
        m = LINE.fullmatch(self.tune(82.41, octave=1.5))
        self.assertEqual(m[1] + m[2], 'E2', m.group())

    def test_silence_and_a_whisper_have_no_note(self):
        for level in (0, 0.0005):
            with self.subTest(level=level):
                self.assertRegex(self.tune(110.0, level=level), r'^TUNE - n=0 level=-?\d+ ons=0\n$')

    def test_the_level_is_reckoned_as_the_pedal_reckons_it(self):
        # a sine and a fifth of its third, at half of full level: the largest of the last 2,800 samples as 16 bits, raised by
        # 1.122 at a time until it is above full level, a tenth of a dB less each tenth (main_task_main_task's tuner)
        m = LINE.fullmatch(self.tune(220.0, level=0.5, octave=0))
        samples = [int(math.copysign(math.floor(abs(v) + 0.5), v)) for v in
                   (8388607.0 * 0.5 * (math.sin(2 * math.pi * 220.0 * k / 48000.0) + 0.2 * math.sin(6 * math.pi * 220.0 * k / 48000.0)) / 1.2
                    for k in range(14336 - 2800, 14336))]
        v, expected = (max(abs(s) for s in samples) >> 8) * 128 * 1000, 0
        while expected >= -1439 and v <= 4194303999:
            v, expected = v * 1122 // 1000, expected - 10
        self.assertEqual(int(m[7]), expected, m.group())
        self.assertEqual(expected, -90, 'a peak of 0.363 of full level is 8.8 dB below it: nine steps')


if __name__ == '__main__':
    unittest.main()
