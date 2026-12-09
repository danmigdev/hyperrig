"""The rig of platform/rpi: one or two lines, each with its own blocks, added into the two outputs, with a gain and a limiter.

What is tried here, on a PC, with the tool hr_rig over WAV files: a line that has nothing gives its input as it came; two lines are
two chains that do not meet; an effect of HyperRig in a line gives the reference's samples (tools/effects_reference.py); a cab is the
convolution with its file's response, whatever the block and the file's rate, and its cuts are the filters they are said to be; the
limiter lets nothing pass its ceiling and leaves what is under it alone; a preset with a fault is refused with the line of the fault.

It needs a C compiler and make for Linux: the machine's own on Linux, the ones of WSL on Windows; without them it is skipped. This is
a run on a PC: nothing here is a test on a Raspberry Pi, and none of it is an audio test."""
from __future__ import annotations

import cmath
import math
import random
import shutil
import struct
import sys
import tempfile
import unittest
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
sys.path.insert(0, str(ROOT / 'tests'))
import effects_reference as reference  # noqa: E402
from test_rpi_core import PLATFORM, linux, shell, signal, tools  # noqa: E402

FULL = 8388608
RATE = 48000


def write(path, *channels, rate=RATE):
    """A WAV file of 24 bits from whole numbers, a list for each channel."""
    with wave.open(str(path), 'wb') as f:
        f.setnchannels(len(channels))
        f.setsampwidth(3)
        f.setframerate(rate)
        f.writeframes(b''.join(struct.pack('<i', v)[:3] for frame in zip(*channels) for v in frame))


def write_floating(path, samples, rate=RATE):
    """A WAV file of one channel of 32-bit floating point, as many impulse responses come."""
    data = struct.pack(f'<{len(samples)}f', *samples)
    head = b'RIFF' + struct.pack('<I', 36 + len(data)) + b'WAVEfmt ' + struct.pack('<IHHIIHH', 16, 3, 1, rate, rate * 4, 4, 32) + b'data' + struct.pack('<I', len(data))
    Path(path).write_bytes(head + data)


def read(path):
    """The two channels of a file of 24 bits, as whole numbers."""
    with wave.open(str(path), 'rb') as f:
        assert f.getnchannels() == 2 and f.getsampwidth() == 3 and f.getframerate() == RATE
        data = f.readframes(f.getnframes())
    values = [int.from_bytes(data[i:i + 3], 'little', signed=True) for i in range(0, len(data), 3)]
    return values[0::2], values[1::2]


def sine(hz, level, seconds=0.5):
    return [round(FULL * level * math.sin(2 * math.pi * hz * i / RATE)) for i in range(int(RATE * seconds))]


def loudness(samples):
    """Of the second half, where a filter has settled."""
    half = samples[len(samples) // 2:]
    return math.sqrt(sum(v * v for v in half) / len(half))


def cut(hz, low):
    """The cut's gain at a frequency, from the formulas it is said to follow (the audio cookbook's, Q the square root of a half)."""
    w = 2 * math.pi * hz / RATE
    alpha, cosine = math.sin(w) / math.sqrt(2), math.cos(w)
    edge = (1 + cosine) / 2 if low else (1 - cosine) / 2
    b, a = [edge, (-2 if low else 2) * edge, edge], [1 + alpha, -2 * cosine, 1 - alpha]
    return lambda f: abs(sum(c * cmath.exp(-2j * math.pi * f / RATE * k) for k, c in enumerate(b)) / sum(c * cmath.exp(-2j * math.pi * f / RATE * k) for k, c in enumerate(a)))


class Sources(unittest.TestCase):
    def test_the_layer_has_no_copy_of_the_firmwares_sound_code(self):
        # One source for the pedal and for the Pi: the effects are the firmware's files, and what is beside them was written for here.
        self.assertEqual(sorted(p.name for p in (PLATFORM / 'core').iterdir()),
                         ['hrbase.c', 'hrbase.h', 'hrcab.c', 'hrcab.h', 'hrcore.c', 'hrcore.h', 'hrfast.c', 'hrfft.c', 'hrfft.h', 'hrkey.c', 'hrkey.h', 'hrlimit.c', 'hrlimit.h', 'hrnam.c', 'hrnam.h', 'hrpedal.c', 'hrpedal.h', 'hrrig.c', 'hrrig.h', 'hrtune.c', 'hrtune.h',
                          'hrwav.c', 'hrwav.h', 'hrws.c', 'hrws.h'])
        for name in ('hrcab.c', 'hrlimit.c', 'hrrig.c', 'hrwav.c'):
            text = (PLATFORM / 'core' / name).read_text(encoding='utf-8')
            self.assertNotIn('effects.h', text, name)                  # they know the effects only through hrcore.h
            self.assertNotRegex(text, r'L0[0-9a-f]{7}', name)          # and nothing of the pedal's application
        # the pedal's own effects come through hrbase alone, which is in a build only when it is given them, and which has no address of its own
        base = (PLATFORM / 'core' / 'hrbase.c').read_text(encoding='utf-8')
        self.assertNotRegex(base, r'L0[0-9a-f]{7}')
        self.assertIn('ifneq ($(BASE),)', (PLATFORM / 'Makefile').read_text(encoding='utf-8'))
        for name in ('hrcab.c', 'hrlimit.c', 'hrwav.c', 'hrcore.c'):
            self.assertNotIn('hrbase.h', (PLATFORM / 'core' / name).read_text(encoding='utf-8'), name)
        # the pedal's whole sound path is a program of its own (hr_pedal), built only when it is given its translated C; it has no
        # address of its own either: the translator's table has them
        pedal = (PLATFORM / 'core' / 'hrpedal.c').read_text(encoding='utf-8')
        self.assertNotRegex(pedal, r'L0[0-9a-f]{7}')
        self.assertNotRegex(pedal, r'0x0[12][0-9a-fA-F]{6}')
        makefile = (PLATFORM / 'Makefile').read_text(encoding='utf-8')
        self.assertIn('pedal: $(OUT)/hr_pedal', makefile)
        self.assertNotIn('hrpedal', makefile.split('pedal: $(OUT)/hr_pedal')[0])        # nothing of `all` has it
        # the hand-written functions are checked against their translation on made-up records as well (hr_fast_try), and follow
        # the build in what its layers write: a pedal folder that does not say it is refused
        self.assertIn('fast-try: $(OUT)/hr_fast_try', makefile)
        self.assertNotIn('hr_fast_try', makefile.split('all:')[1].split('\n')[0])
        fast = (PLATFORM / 'core' / 'hrfast.c').read_text(encoding='utf-8')
        self.assertIn('#ifndef HR_PEDAL_LAYER_MIRROR\n#error', fast)
        self.assertIn('HR_PEDAL_LAYER_MIRROR', (ROOT / 'tools' / 'lift_base_pedal.py').read_text(encoding='utf-8'))
        # the application's main task runs where the translation has it: its turns are compared with the simulator through a
        # program of their own (hr_main_try, tools/lift_check_main.py), and a pedal that nobody touches is what it reads: the
        # switches released, no Bluetooth, the clock not set by the chip
        self.assertIn('main-try: $(OUT)/hr_main_try', makefile)
        self.assertNotIn('hr_main_try', makefile.split('all:')[1].split('\n')[0])
        for word in ('#ifdef HR_PEDAL_MAIN', 'HR_PEDAL_SWITCH_PORTS', 'HR_PEDAL_DELAY', 'void f_cpu_clock_set_clock_rate'):
            self.assertIn(word, pedal, word)
        lift = (ROOT / 'tools' / 'lift_base_pedal.py').read_text(encoding='utf-8')
        for word in ("MAIN, DELAY, NOW, TICKS = 'main_task_main_task'", "'hyperrig_bluetooth_wished'", "MAIN_OWN = ('cpu_clock_set_clock_rate',)"):
            self.assertIn(word, lift, word)
        self.assertTrue((ROOT / 'tools' / 'lift_check_main.py').is_file())
        for name in ('hrcab.c', 'hrlimit.c', 'hrwav.c', 'hrcore.c', 'hrrig.c', 'hrbase.c'):
            self.assertNotIn('hrpedal.h', (PLATFORM / 'core' / name).read_text(encoding='utf-8'), name)

    def test_the_readme_has_every_word_of_a_preset(self):
        readme = (PLATFORM / 'README.md').read_text(encoding='utf-8')
        for word in ('hyperrig-rig 1', 'tempo', 'tuning', 'line', 'input', 'trim', 'effect', 'base NAME', 'cab', 'low_cut', 'high_cut', 'taps', 'level', 'pan',
                     'mute', 'output', 'limiter', 'ceiling', 'release', 'gain'):
            self.assertIn(word, readme, word)


@unittest.skipUnless(tools(), 'no C compiler and make for Linux here (on Windows: WSL)')
class Rig(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        (ROOT / 'build').mkdir(exist_ok=True)
        cls.folder = Path(tempfile.mkdtemp(prefix='test-rpi-rig-', dir=ROOT / 'build'))
        done = shell(f'make -s -C {linux(PLATFORM)} OUT={linux(cls.folder)} 2>&1')
        if done is None or done.returncode:
            shutil.rmtree(cls.folder, ignore_errors=True)
            raise AssertionError('the build failed: ' + (done.stdout.decode('utf-8', 'replace')[-2000:] if done else 'no answer'))
        cls.guitar = signal(0.6)
        r = random.Random(11)
        cls.voice = [round(FULL * 0.2 * math.sin(2 * math.pi * 330 * i / RATE)) + r.randint(-3000, 3000) for i in range(len(cls.guitar))]

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.folder, ignore_errors=True)

    def run_rig(self, preset, left, right=None, block=None, fails=False):
        (self.folder / 'preset.rig').write_bytes(('hyperrig-rig 1\n' + preset).encode('utf-8'))
        write(self.folder / 'in.wav', *([left] if right is None else [left, right]))
        here = linux(self.folder)
        done = shell(f'{here}/hr_rig {here}/preset.rig {here}/in.wav {here}/out.wav' + (f' --block {block}' if block else ''))
        if fails:
            self.assertEqual(done.returncode, 1, done.stdout.decode('utf-8', 'replace'))
            return done.stderr.decode('utf-8', 'replace').strip()
        self.assertEqual(done.returncode, 0, done.stderr.decode('utf-8', 'replace'))
        return (*read(self.folder / 'out.wav'), done.stdout.decode('ascii').strip())

    def test_a_line_with_nothing_in_it_gives_the_left_input_to_both_outputs_as_it_came(self):
        left, right, said = self.run_rig('line\noutput\nlimiter off\n', self.guitar, self.voice)
        self.assertEqual(left, self.guitar)
        self.assertEqual(right, self.guitar)
        self.assertEqual(said, 'lines=1 block=128 delay=0')
        left, right, said = self.run_rig('line\ninput sum\noutput\nlimiter off\n', self.guitar, self.guitar)       # a file of one channel is both
        self.assertEqual((left, right), (self.guitar, self.guitar))

    def test_two_lines_are_two_chains_that_do_not_meet(self):
        preset = 'line\ninput left\npan -100\neffect vintage\nline\ninput right\npan 100\noutput\nlimiter off\n'
        wanted = [reference.held(v, -FULL, FULL - 1) for v in reference.Block('vintage').run(list(self.guitar))]
        left, right, said = self.run_rig(preset, self.guitar, self.voice)
        self.assertEqual(said, 'lines=2 block=128 delay=0')
        self.assertEqual(left, wanted)                                 # the guitar's line: the effect, sample for sample
        self.assertEqual(right, self.voice)                            # the other line: as it came, nothing of the guitar in it
        left, right, _ = self.run_rig(preset, self.guitar, [0] * len(self.guitar))
        self.assertEqual(right, [0] * len(self.guitar))
        # each line has its own effects: the same effect in both, with its own numbers
        both = 'line\npan -100\neffect vboost ganancia_db=6\nline\npan 100\neffect vboost ganancia_db=18 voicing=2\noutput\nlimiter off\n'
        if 'vboost' in reference.EFFECTS:
            left, right, _ = self.run_rig(both, self.guitar, self.voice)
            self.assertEqual(left, [reference.held(v, -FULL, FULL - 1) for v in reference.Block('vboost', ganancia_db=6).run(list(self.guitar))])
            self.assertEqual(right, [reference.held(v, -FULL, FULL - 1) for v in reference.Block('vboost', ganancia_db=18, voicing=2).run(list(self.voice))])

    def test_the_levels_are_what_they_say(self):
        left, right, _ = self.run_rig('line\ntrim -6\nlevel 3\npan 50\noutput\ngain -10\nlimiter off\n', self.guitar)
        gain = 10 ** (-13 / 20)
        self.assertLessEqual(max(abs(a - v * gain) for a, v in zip(right, self.guitar)), 1.0)
        self.assertLessEqual(max(abs(a - v * gain * math.cos(math.pi / 4)) for a, v in zip(left, self.guitar)), 1.0)
        left, right, _ = self.run_rig('line\nmute\nline\ninput left\noutput\nlimiter off\n', self.guitar, self.voice)
        self.assertEqual((left, right), (self.guitar, self.guitar))    # a muted line is silent, the other plays

    def test_a_cab_is_the_convolution_with_its_files_response_whatever_the_block(self):
        r = random.Random(5)
        response = [r.uniform(-1, 1) * math.exp(-k / 60) * 0.2 for k in range(300)]
        write_floating(self.folder / 'cab.wav', response)
        sound = self.guitar[:9600]
        kept = [struct.unpack('<f', struct.pack('<f', h))[0] for h in response]
        wanted = [sum(kept[k] * sound[n - k] for k in range(min(len(kept), n + 1))) for n in range(len(sound))]
        for block in (128, 64, 32):
            with self.subTest(block=block):
                left, right, _ = self.run_rig('line\ncab cab.wav\noutput\nlimiter off\n', sound, block=block)
                self.assertLessEqual(max(abs(a - b) for a, b in zip(left, wanted)), 12.0)       # of 8,388,608: the transform's rounding
                self.assertEqual(left, right)
        # a response that is one tap, later than a block: the sound, that much later; and a level
        write_floating(self.folder / 'late.wav', [0.0] * 200 + [1.0])
        left, _, _ = self.run_rig('line\ncab late.wav level=-6\noutput\nlimiter off\n', sound)
        self.assertLessEqual(max(abs(a - b * 10 ** (-6 / 20)) for a, b in zip(left[200:], sound)), 4.0)
        self.assertLessEqual(max(abs(a) for a in left[:200]), 2)
        # cut to fewer taps: what is beyond them is gone
        write_floating(self.folder / 'two.wav', [1.0] + [0.0] * 499 + [0.5])
        left, _, _ = self.run_rig('line\ncab two.wav taps=256\noutput\nlimiter off\n', sound)
        self.assertLessEqual(max(abs(a - b) for a, b in zip(left, sound)), 4.0)

    def test_a_cabs_cuts_are_the_filters_they_are_said_to_be(self):
        write_floating(self.folder / 'one.wav', [1.0])
        for words, low, corner, tones in (('low_cut=200', True, 200, (50, 200, 1000)), ('high_cut=2000', False, 2000, (500, 2000, 8000))):
            for hz in tones:
                with self.subTest(cut=words, hz=hz):
                    tone = sine(hz, 0.25)
                    left, _, _ = self.run_rig(f'line\ncab one.wav {words}\noutput\nlimiter off\n', tone)
                    got = 20 * math.log10(loudness(left) / loudness(tone))
                    self.assertAlmostEqual(got, 20 * math.log10(cut(corner, low)(hz)), delta=0.05)
        self.assertAlmostEqual(20 * math.log10(cut(200, True)(200)), -3.01, delta=0.01)         # the corner is where 3 dB are gone
        self.assertLess(20 * math.log10(cut(200, True)(50)), -23.5)                               # and two octaves on, 24

    def test_a_response_at_another_rate_is_as_loud_and_as_bright(self):
        for rate in (44100, 96000):
            write_floating(self.folder / 'other.wav', [1.0] + [0.0] * 63, rate=rate)
            for hz in (100, 1000, 8000):
                with self.subTest(rate=rate, hz=hz):
                    tone = sine(hz, 0.25, 0.25)
                    left, _, _ = self.run_rig('line\ncab other.wav\noutput\nlimiter off\n', tone)
                    self.assertAlmostEqual(20 * math.log10(loudness(left) / loudness(tone)), 0.0, delta=0.3)

    def test_the_limiter_lets_nothing_pass_its_ceiling_and_leaves_alone_what_is_under_it(self):
        left, right, said = self.run_rig('line\noutput\n', self.guitar, self.voice)                 # the limiter is on unless a preset turns it off
        self.assertEqual(said, 'lines=1 block=128 delay=48')
        self.assertEqual(left[:48], [0] * 48)
        self.assertEqual(left[48:], self.guitar[:-48])                 # under the ceiling: as it came, a millisecond later
        ceiling = 10 ** (-1 / 20) * FULL
        loud = sine(220, 0.9, 0.4)
        left, right, _ = self.run_rig('line\noutput\ngain 12\n', loud)
        self.assertLessEqual(max(abs(v) for v in left), math.ceil(ceiling))
        self.assertGreaterEqual(max(abs(v) for v in left[4800:]), 0.9 * ceiling)                  # it holds the peaks there, it does not duck
        self.assertEqual(left, right)
        # a burst after silence: the gain is down when the burst arrives, not after it
        burst = [0] * 4800 + sine(1000, 0.95, 0.1) + [0] * 4800
        left, _, _ = self.run_rig('line\noutput\ngain 20\nlimiter on ceiling=-6 release=50\n', burst)
        self.assertLessEqual(max(abs(v) for v in left), math.ceil(10 ** (-6 / 20) * FULL))
        # and after a loud passage, what is quiet comes back as it was
        after = sine(220, 0.9, 0.2) + [0] * 9600 + self.guitar
        left, _, _ = self.run_rig('line\noutput\ngain 6\nlimiter on release=20\n', after)
        tail, gain = left[-9600:], 10 ** (6 / 20)
        self.assertLessEqual(max(abs(a - b * gain) for a, b in zip(tail, after[-9600 - 48:-48])), 1.0)

    def test_a_preset_with_a_fault_is_refused_with_its_line(self):
        for preset, line, word in (('line\neffect nothing\n', 3, 'nothing'), ('line\neffect vintage volume=3\n', 3, 'volume'), ('line\ncab missing.wav\n', 3, 'missing.wav'),
                                   ('line\nline\nline\n', 4, 'lines'), ('line\ncab x.wav bright=1\n', 3, 'bright'), ('line\npan 150\n', 3, 'pan'),
                                   ('gain 3\n', 2, 'gain'), ('line\noutput\nlimiter on ceiling=3\n', 4, 'ceiling'),
                                   ('line\nbase chorus\n', 3, 'this build')):        # the pedal's own effects are in a build that was given them
            with self.subTest(preset=preset):
                said = self.run_rig(preset, self.guitar[:256], fails=True)
                self.assertTrue(said.startswith(f'line {line}: '), said)
                self.assertIn(word, said)
        (self.folder / 'bare.rig').write_bytes(b'line\n')
        here = linux(self.folder)
        done = shell(f'{here}/hr_rig {here}/bare.rig {here}/in.wav {here}/out.wav')
        self.assertEqual(done.returncode, 1)
        self.assertIn('hyperrig-rig 1', done.stderr.decode('utf-8'))


if __name__ == '__main__':
    unittest.main()
