"""HyperRig's effects off the pedal (platform/rpi): the firmware's own C, built for Linux with the small layer of platform/rpi/core, gives
the samples of tools/effects_reference.py, bit for bit, for every effect of the list at its defaults and with every parameter at each
of its ends.

It needs a C compiler and make for Linux: the machine's own on Linux, the ones of WSL on Windows; without them the build is skipped and
only the sources are looked at. This is a run on a PC: nothing here is a test on a Raspberry Pi, and none of it is an audio test."""
from __future__ import annotations

import math
import os
import random
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import effects_reference as reference  # noqa: E402

PLATFORM = ROOT / 'platform/rpi'
PRODUCT = ROOT / 'firmware/ultrarig/mini/product'
FULL = 8388607


def linux(path):
    """A path of this machine as the Linux that builds sees it."""
    path = Path(path).resolve()
    if os.name != 'nt':
        return path.as_posix()
    return f'/mnt/{path.drive[0].lower()}{path.as_posix()[2:]}'


def shell(command, timeout=600):
    """Run a line in the Linux that builds; None when there is none."""
    argv = ['sh', '-c', command] if os.name != 'nt' else ['wsl', '-e', 'sh', '-c', command]
    if not shutil.which(argv[0]):
        return None
    try:
        return subprocess.run(argv, capture_output=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired):
        return None


def tools():
    done = shell('cc --version >/dev/null 2>&1 && make --version >/dev/null 2>&1 && echo ready', 60)
    return bool(done and b'ready' in done.stdout)


def signal(seconds=1.5):
    """Notes that die away, with a little noise, as loud as a guitar is: enough to wake every effect."""
    r, out = random.Random(7), []
    for i in range(int(48000 * seconds)):
        t = i / 48000
        note = (110.0, 164.8, 220.0)[int(t / 0.5) % 3]
        out.append(int(FULL * 0.3 * math.exp(-(t % 0.5) * 4) * (math.sin(2 * math.pi * note * t) + 0.3 * math.sin(2 * math.pi * 3.01 * note * t)) / 1.3)
                   + r.randint(-200, 200))
    return out


def write(path, samples):
    with wave.open(str(path), 'wb') as f:
        f.setnchannels(1)
        f.setsampwidth(3)
        f.setframerate(48000)
        f.writeframes(b''.join(struct.pack('<i', v)[:3] for v in samples))


def read(path):
    with wave.open(str(path), 'rb') as f:
        data = f.readframes(f.getnframes())
    return [int.from_bytes(data[i:i + 3], 'little', signed=True) for i in range(0, len(data), 3)]


class Sources(unittest.TestCase):
    def test_the_build_takes_the_firmwares_own_files_and_every_effect_of_the_list(self):
        make = (PLATFORM / 'Makefile').read_text(encoding='utf-8')
        self.assertIn('PRODUCT := ../../firmware/ultrarig/mini/product', make)
        self.assertIn('$(foreach e,$(EFFECTS),$(PRODUCT)/fx_$(e).c)', make)           # the list of effects.c, not a copy of it
        listed = re.findall(r'X\((\w+)\)', re.search(r'#define EFFECTS\(X\) (.*)', (PRODUCT / 'effects.c').read_text(encoding='ascii')).group(1))
        self.assertEqual(listed, list(reference.EFFECTS))
        for name in listed:
            self.assertTrue((PRODUCT / f'fx_{name}.c').is_file(), name)
        # No copy of the firmware's sound code lives under platform/: one source for the pedal and for the Pi. What else is in core/
        # was written for this platform (tests/test_rpi_rig.py).
        self.assertFalse([p.name for p in (PLATFORM / 'core').iterdir() if p.name.startswith(('fx_', 'effects', 'thirds', 'harmonizer'))])

    def test_the_names_the_pedal_takes_from_its_application_are_given_as_the_console_says_them(self):
        core = (PLATFORM / 'core/hrcore.c').read_text(encoding='utf-8')
        header = (PRODUCT / 'effects.h').read_text(encoding='ascii')
        for name in re.search(r'extern const char ([^;]+);', header).group(1).replace('[]', '').split(', '):
            self.assertIn(f'{name}[] = "{name.lower()}"', core, name)


@unittest.skipUnless(tools(), 'no C compiler and make for Linux here (on Windows: WSL)')
class Samples(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        (ROOT / 'build').mkdir(exist_ok=True)
        cls.folder = Path(tempfile.mkdtemp(prefix='test-rpi-core-', dir=ROOT / 'build'))
        done = shell(f'make -s -C {linux(PLATFORM)} OUT={linux(cls.folder)} 2>&1')
        if done is None or done.returncode:
            shutil.rmtree(cls.folder, ignore_errors=True)
            raise AssertionError('the build failed: ' + (done.stdout.decode('utf-8', 'replace')[-2000:] if done else 'no answer'))
        cls.samples = signal()
        write(cls.folder / 'in.wav', cls.samples)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.folder, ignore_errors=True)

    def render(self, name, **parameters):
        words = ' '.join(f'{k}={v}' for k, v in parameters.items())
        done = shell(f'{linux(self.folder)}/hr_render {name} {linux(self.folder)}/in.wav {linux(self.folder)}/out.wav {words}')
        self.assertEqual(done.returncode, 0, done.stderr.decode('utf-8', 'replace'))
        return read(self.folder / 'out.wav')

    def test_the_list_is_the_references(self):
        lines = shell(f'{linux(self.folder)}/hr_render --list').stdout.decode('ascii').splitlines()
        self.assertEqual([line.split()[1] for line in lines], list(reference.EFFECTS))
        for line, effect in zip(lines, reference.EFFECTS.values()):
            self.assertEqual(line.split()[3:], [f'{n}={a}..{b}({d})' for a, b, d, n in effect.ROWS], effect.NAME)

    def test_every_effect_gives_the_references_samples(self):
        for name, effect in reference.EFFECTS.items():
            for what, parameters in (('defaults', {}), ('every parameter at its low end', {r[3]: r[0] for r in effect.ROWS}),
                                     ('every parameter at its high end', {r[3]: r[1] for r in effect.ROWS})):
                with self.subTest(effect=name, parameters=what):
                    wanted = [reference.held(v, -FULL - 1, FULL) for v in reference.Block(name, **parameters).run(list(self.samples))]
                    got = self.render(name, **parameters)
                    different = [i for i, (a, b) in enumerate(zip(wanted, got)) if a != b]
                    self.assertEqual(len(got), len(wanted))
                    self.assertFalse(different, f'{len(different)} of {len(wanted)} samples differ, the first at {different[:1]}')

    def test_a_parameter_that_the_effect_has_not_is_refused(self):
        done = shell(f'{linux(self.folder)}/hr_render swell {linux(self.folder)}/in.wav {linux(self.folder)}/out.wav nothing=1')
        self.assertEqual(done.returncode, 2)


if __name__ == '__main__':
    unittest.main()
