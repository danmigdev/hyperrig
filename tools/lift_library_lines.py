"""The lines of a session with the pedal's library, as an editor sends them: a capture and a cab response uploaded, kept in a
slot, listed, loaded, read back and deleted.

    python -B tools/lift_library_lines.py BUILD [--output FILE] [--keep] [--block]

BUILD is a built application (tools/build_hyperrig_mini_image.py). The capture is the one that the application carries, sent
as a user's own; the cab response is a short decaying one made here. The lines are for tools/lift_check_console.py
(`@FILE`), which compares the translated C with the simulator on them, and for tools/hr_ask.py (`@FILE`), which sends them
to a service on a Raspberry Pi. --keep leaves the two slots filled at the end, for a look at what a restart finds; --block
adds a cab block that plays the loaded response, which wants the pedal in its playing mode.

The lines are the upload as tools/check_mini_library.py makes it, which checks the pedal's library itself in the simulator."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
from mini_loaded import as_loaded  # noqa: E402

BASE = 0x02000120                                        # where the application's first byte is on the pedal
MAX_LINE = 190                                           # the longest line an editor sends
CAPTURE_SLOT, IR_SLOT = 2, 1


def pieces(prefix, data):
    size = (MAX_LINE - len(prefix) - 2 - len(str(len(data)))) // 2
    return [f'{prefix} {at} {data[at:at + size].hex()}' for at in range(0, len(data), size)]


def capture_of(build):
    manifest = json.loads((build / 'build-manifest.json').read_bytes())
    app, _ = as_loaded(build, manifest, (build / 'app.bin').read_bytes())
    about = manifest['embedded_capture']
    at = int(about['address'], 16) - BASE
    data = bytes(app[at:at + about['bytes']])
    if hashlib.sha256(data).hexdigest() != about['sha256']:
        raise ValueError('the capture in the application is not the one its manifest names')
    return data


def response(count=512):
    """A cab response for a trial: a click, then a ringing that dies away."""
    samples = [int(round(12000 * math.exp(-k / 60) * math.cos(k * 0.35))) for k in range(count)]
    return b''.join(s.to_bytes(2, 'little', signed=True) for s in samples), count


def lines_of(build, keep=False, block=False):
    capture = capture_of(build)
    ir, count = response()
    lines = ['CLIST', f'LDBEGIN {len(capture)}', *pieces('LDB', capture), f'LDEND {zlib.crc32(capture):08x}', f'CSAVE {CAPTURE_SLOT} Own Amp', 'CLIST',
             f'CLOAD {CAPTURE_SLOT}', f'CREAD {CAPTURE_SLOT}', f'CREAD {CAPTURE_SLOT} 0',
             'ILIST', f'IRBEGIN {count} -1500 48', *pieces('IRB', ir), f'IREND {zlib.crc32(ir):08x}', f'ISAVE {IR_SLOT} Own Cab', 'ILIST',
             f'ILOAD {IR_SLOT}', f'IREAD {IR_SLOT}', f'IREAD {IR_SLOT} 0']
    if block:
        lines += ['FXA Q 99 ir', 'FXS']
    if not keep:
        lines += [f'CDEL {CAPTURE_SLOT}', f'IDEL {IR_SLOT}', 'CLIST', 'ILIST']
    return lines


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('build', type=Path)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--keep', action='store_true')
    parser.add_argument('--block', action='store_true')
    args = parser.parse_args(argv)
    text = '\n'.join(lines_of(args.build, args.keep, args.block)) + '\n'
    if args.output:
        args.output.write_bytes(text.encode('ascii'))
    else:
        sys.stdout.write(text)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
