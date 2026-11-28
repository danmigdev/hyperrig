"""A stored preset read and written whole (PREC), in the pi32v2 simulator (mini/product/records.c). Offline; no device is opened.

The application's own preset store runs from the bytes of a built firmware over the store of tools/check_mini_own.py, which keeps a record
for each preset and writes a pair at a time. Nothing of this is a hardware test.

Usage, from the repository root:
    python -B tools/check_mini_records.py BUILD
BUILD is an output directory of tools/build_hyperrig_mini_image.py --product."""
from __future__ import annotations

import argparse
import json
import sys
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
import check_mini_own as own  # noqa: E402
import check_mini_scenes as scenes  # noqa: E402

HEAD = 40


def read_whole(p, n):
    lines = p.say(f'PREC {n}')
    head = lines[0].split() if lines else []
    data = b''.join(bytes.fromhex(l.split('+', 1)[1]) for l in lines[1:] if l.startswith(f'PREC {n} +'))
    return head, data, lines[-1] if lines else ''


def write_whole(p, n, record, sum_=None, cut=0):
    length = len(record) - HEAD
    answers = [p.say(f'PREC {n} begin {length} {sum_ if sum_ is not None else record[8:12][::-1].hex()}')]
    body = record[:len(record) - cut]
    for k in range(0, len(body), 64):
        answers.append(p.say(f'PREC {n} +{body[k:k + 64].hex()}'))
    answers.append(p.say(f'PREC {n} end'))
    return answers


def check(build):
    rows = []

    def row(name, good, seen=None):
        rows.append({'check': name, 'held': bool(good), 'seen': seen})

    for name in ('preset_storage_available', 'preset_loader_load'):
        scenes.harness.RECORDED.pop(name, None)
    payload = bytes(range(256)) * 5 + b'\x05' * 20
    record = scenes.record(payload, b'Kept')
    p = own.store(build, {5: record})
    row('PREC n head: none in an empty slot', p.say('PREC 3 head') == ['PREC 3 0 00000000'], p.say('PREC 3 head'))
    head = p.say('PREC 5 head')
    row('PREC n head: the length of the payload and its checksum', head == [f'PREC 5 {len(payload)} {zlib.crc32(payload):08x}'], head)
    first, data, last = read_whole(p, 5)
    row('PREC n: the whole record, head and payload, in lines of 64 bytes, then PREC end', data == record and last == 'PREC end'
        and first[2:] == [str(len(payload)), f'{zlib.crc32(payload):08x}'], [first, len(data), last])

    answers = write_whole(p, 8, record)
    row('PREC n begin, its lines and end write it into another slot, through the store', answers[-1] == ['PREC 8 ok'] and p.records.get(8) == record
        and p.records.get(5) == record, answers[-1])
    answers = write_whole(p, 9, record, sum_='00000000')
    row('a checksum that is not the payload\'s: refused, nothing written', answers[-1] == ['PREC 9 bad'] and 9 not in p.records, answers[-1])
    answers = write_whole(p, 10, record, cut=64)
    row('a record that did not come whole: refused, nothing written', answers[-1] == ['PREC 10 bad'] and 10 not in p.records, answers[-1])
    refused = [p.say('PREC 30 head'), p.say('PREC 31'), p.say('PREC 30 begin 5 0')]
    row('11A and 11B, HyperRig\'s own: never read or written as presets', all(r == ['PREC bad'] for r in refused), refused)
    stray = p.say('PREC 12 +00')
    row('a line of a record that was not begun is refused', stray == ['PREC 12 bad'], stray)
    return rows


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('build')
    a = parser.parse_args(argv)
    rows = check(a.build)
    for r in rows:
        print('   ok  ' if r['held'] else '   FAIL', r['check'], '' if r['held'] else json.dumps(r['seen'], default=repr)[:600])
    print(json.dumps({'held': all(r['held'] for r in rows), 'checks': len(rows), 'hardware_test': False}))
    return 0 if all(r['held'] for r in rows) else 1


if __name__ == '__main__':
    raise SystemExit(main())
