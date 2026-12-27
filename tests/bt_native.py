"""Compile Bluetooth firmware sources with an offline test harness on Linux or WSL."""
import os
from pathlib import Path
import subprocess
import tempfile

from test_rpi_core import linux, tools

ROOT = Path(__file__).resolve().parents[1]
BT = ROOT / 'firmware/mini_bt_audio'
PRODUCT = ROOT / 'firmware/ultrarig/mini/product'


def check_native(test, harness, sources, *, defines=(), missing=(), modes=()):
    """Run each mode in a fresh process, or check for specific missing providers at link time."""
    if not tools():
        test.skipTest('Linux C compiler unavailable')
    prefix = ['wsl.exe', '--exec'] if os.name == 'nt' else []
    with tempfile.TemporaryDirectory(prefix='bt-native-') as name:
        source = Path(name) / 'harness.c'
        source.write_text(harness, encoding='ascii')
        binary = linux(Path(name) / 'harness')
        argv = [*prefix, 'gcc', '-std=c11', '-O1', '-Wall', '-Wextra', '-Werror', '-pedantic',
                '-fsanitize=address,undefined', '-fno-sanitize-recover=all', '-fno-omit-frame-pointer',
                '-fno-pie', '-no-pie', '-I', linux(ROOT)]
        if any(path.parent == PRODUCT for path in sources):
            # Only link the paths exercised by the harness from the pedal's MIDI and air modules.
            argv.extend(['-ffunction-sections', '-fdata-sections', '-Wl,--gc-sections'])
        argv.extend('-D' + flag for flag in defines)
        argv.extend(linux(path) for path in sources)
        result = subprocess.run([*argv, linux(source), '-o', binary], cwd=ROOT, capture_output=True,
                                text=True, timeout=60)
        if missing:
            test.assertNotEqual(result.returncode, 0)
            for symbol in missing:
                test.assertIn(symbol, result.stderr)
            return
        test.assertEqual(result.returncode, 0, result.stderr)
        for mode in modes or (None,):
            with test.subTest(mode=mode):
                command = [*prefix, binary]
                if mode is not None:
                    command.append(mode)
                result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=30)
                test.assertEqual(result.returncode, 0, result.stdout + result.stderr)
