"""HyperRig's own settings, kept as the record of preset 31 (11A), in the pi32v2 simulator (mini/product/own.c). Offline; no device is
opened.

The application's code runs from the bytes of a built firmware: the preset store's write (preset_storage_preparation_preset_write) with
HyperRig's hook, the loader's start, the store's answer whether a preset is there, the bank step of the factory layout, GSAVE's keep,
the console words OWN and TILES (the stage view's rows, section T). The flash under the store is the one record of tools/check_mini_scenes.py: what the store writes is what it
reads back. Nothing of this is a hardware test.

Usage, from the repository root:
    python -B tools/check_mini_own.py BUILD
BUILD is an output directory of tools/build_hyperrig_mini_image.py --product."""
from __future__ import annotations

import argparse
import json
import struct
import sys
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
import check_mini_scenes as scenes  # noqa: E402

TAG, HEAD, OWN, ADDR, PUT = 0x51474B54, 40, 30, 0xBF000, 0x01C74800
SECTIONS = b'HRS1\x01' + b'P\x0c\x00' + bytes(12) + b'M\xc0\x00' + bytes(192)      # the tag, the version, the pairs of Custom and MIDI's map (none)
PROFILES = b'G\x42\x00' + bytes([1, 0xff]) + (bytes(14) + b'\x00\x80') * 4             # the guitar profiles: four empty, none in use
LENGTH = len(SECTIONS + PROFILES)
A, B, C = 0, 1, 2


def own_line(p, word='OWN'):
    lines = p.say(word)
    return [int(x) for x in lines[0].split()[1:]] if lines and lines[0].startswith('OWN ') else lines


def store(build, records):
    """A pedal whose store keeps a record for each preset (a dict of preset to its bytes), written a pair at a time."""
    q = scenes.Pedal(build)
    q.records, q.heap = dict(records), [0x01C78000, 0x01C7B000]
    at = lambda n: ADDR + 0x800 * n
    def read(a):
        n, off = divmod(a[0] - ADDR, 0x800)
        data = q.records.get(n, b'')[off:off + a[2]]
        q.mem.write(a[1], data + b'\xff' * (a[2] - len(data)))
        return 0
    def copy(a):
        r = q.records.get((a[0] - ADDR) // 0x800)
        if r:
            q.mem.write(a[1], r)
        return len(r) if r else 0
    def pair(a):
        second = struct.unpack('<I', q.mem.read(q.cpu.sp, 4))[0]
        for n, ptr, length in ((2 * a[0], a[1], a[2]), (2 * a[0] + 1, a[3], second)):
            if length:
                q.records[n] = q.mem.read(ptr, length)
            else:
                q.records.pop(n, None)
        return 0
    def alloc(a):
        q.heap.append(q.heap.pop(0))
        return q.heap[-1]
    for name, f in (('preset_storage_address', lambda a: at(a[0]) if a[0] < 32 else 0), ('storage_control_read', read),
                    ('preset_storage_preparation_record_copy', copy), ('preset_storage_preparation_replace_pair', pair), ('L0203c15c', alloc),
                    ('preset_storage_available', lambda a: int(a[0] in q.records and a[0] < 30))):
        q.at[q.where[name]] = f
    return q


def check(build):
    rows = []

    def row(name, good, seen=None):
        rows.append({'check': name, 'held': bool(good), 'seen': seen})

    for name in ('preset_storage_available', 'preset_loader_load'):
        scenes.harness.RECORDED.pop(name, None)
    p = scenes.Pedal(build)
    asked = []
    p.at[p.where['preset_preflight_preflight']] = lambda a: asked.append(a[0]) or 0

    # closed to presets
    refused = [p.run('hyperrig_own_refuses', n) for n in (0, 29, 30, 31, 32)]
    row('the store writes presets 31 and 32 for HyperRig alone: 1 to 30 as before', refused == [0, 0, 1, 1, 0], refused)
    p.written = None
    result = p.run('preset_storage_preparation_preset_write', 30, scenes.HEADER, p.where[scenes.WORKING], 1490)
    row('a preset written into 31 (11A) is refused, and nothing is written', result & 0xFFFFFFFF == 0xFFFFFFFF and p.written is None,
        [result, p.written])
    loads = [p.run('preset_loader_load', n) & 0xFFFFFFFF for n in (30, 31)]
    row('the loader refuses presets 31 and 32 before anything of the working preset is touched', loads == [0xFFFFFFFF] * 2 and not asked,
        [loads, asked])
    p.stored = scenes.record(bytes(1490))
    there = [p.run('preset_storage_available', n) for n in (29, 30, 31)]
    row('the store says that 31 and 32 are never there as presets, so the preset step and MIDI pass over them', there[1:] == [0, 0]
        and there[0] == 1, there)

    # a store with nothing in 11A, then with a preset of before
    p.stored = None
    empty = own_line(p)
    p.stored = scenes.record(bytes(1490), b'Old 11A')
    foreign = own_line(p)
    row('OWN: nothing in 11A, and a preset of before there: neither is HyperRig\'s', empty == [0, 0, 0, 0], [empty, foreign])
    p2 = scenes.Pedal(build)
    p2.stored = scenes.record(bytes(1490), b'Old 11A')
    foreign = own_line(p2)
    row('a preset of before in 11A is seen as something there, not HyperRig\'s', foreign == [0, 0, 1, 0], foreign)

    # kept
    p2.written = None
    kept = own_line(p2, 'OWN keep')
    w = p2.written or b''
    tag, length, crc, zero = struct.unpack_from('<IIII', w) if len(w) >= 16 else (None,) * 4
    payload = w[HEAD:HEAD + (length or 0)]
    row('OWN keep writes the record of 11A through the store: a preset\'s head, its checksum, HyperRig\'s name, the tag and the version',
        kept == [1, LENGTH, 1, 0] and tag == TAG and length == LENGTH and crc == zlib.crc32(payload) and zero == 0 and w[16:24] == b'HyperRig'
        and payload == SECTIONS + PROFILES, [kept, w[:64].hex()])
    p2.written = None
    again = own_line(p2, 'OWN keep')
    row('kept again unchanged: nothing is written', again == [1, LENGTH, 1, 0] and p2.written is None, [again, p2.written])
    p3 = scenes.Pedal(build)
    p3.stored = w
    back = own_line(p3)
    row('read at the start of another run: HyperRig\'s', back == [1, LENGTH, 1, 0], back)
    bad = bytearray(w)
    bad[HEAD + 4] ^= 1
    p4 = scenes.Pedal(build)
    p4.stored = bytes(bad)
    row('a record whose checksum is wrong is not taken', own_line(p4) == [0, 0, 1, 0], own_line(p4))

    # GSAVE
    p5 = scenes.Pedal(build)
    p5.python_kept = None
    p5.at[p5.where['settings_store_record_store']] = lambda a: 0
    p5.at[p5.where['mode_and_settings_record_scan']] = lambda a: 0
    p5.written = None
    result = p5.run('hyperrig_settings_keep')
    row('GSAVE keeps HyperRig\'s record as well', result == 0 and p5.written is not None and p5.written[HEAD:HEAD + 4] == b'HRS1',
        [result, (p5.written or b'')[:48].hex()])

    # the stage view's rows: the editor's bytes, section T after the map; none, the record as before them
    hx = '0103030005' + '1d' + '0502' + '0900ff' + '0102ff'   # a setlist of 1A, 2C, 10C above; a tuner and scene 3 below
    t1 = scenes.Pedal(build)
    t1.stored = None
    first = t1.say('TILES')
    row('TILES: none at first', first == ['TILES none'], first)
    made = t1.say('TILES =' + hx)
    row('TILES =: the bytes are taken as they are, and said back', made == ['TILES ' + hx], made)
    wrong = {w: t1.say('TILES ' + w) for w in ('=' + hx[:-1], '=' + hx[:-2] + 'zz', '=' + hx.upper(), '=' + '00' * 65, '=' + hx + ' ')}
    row('a wrong form changes nothing: an odd count, a digit that is not hex, capitals, more than 64 bytes, a space after',
        all(v == ['TILES ' + hx] for v in wrong.values()), wrong)
    most = t1.say('TILES =' + 'a5' * 64)
    row('64 bytes are taken', most == ['TILES ' + 'a5' * 64], most)
    t1.say('TILES =' + hx)
    t1.written = None
    kept = own_line(t1, 'OWN keep')
    w = t1.written or b''
    n = len(hx) // 2
    row('OWN keep: the tiles after the map, as section T', kept == [1, LENGTH + 3 + n, 1, 0]
        and w[HEAD:HEAD + LENGTH + 3 + n] == SECTIONS + b'T' + bytes([n, 0]) + bytes.fromhex(hx) + PROFILES, [kept, w[HEAD + LENGTH:HEAD + LENGTH + 40].hex()])
    t2 = scenes.Pedal(build)
    t2.stored = w
    back = t2.say('TILES')
    row('read again at the start of another run', back == ['TILES ' + hx], back)
    cleared = t2.say('TILES =')
    t2.written = None
    kept = own_line(t2, 'OWN keep')
    w2 = t2.written or b''
    row('TILES = clears them; the record kept then has no section T, the same bytes as before the tiles',
        cleared == ['TILES none'] and kept == [1, LENGTH, 1, 0] and len(w2) >= HEAD + LENGTH
        and struct.unpack_from('<I', w2, 4)[0] == LENGTH and w2[HEAD:HEAD + LENGTH] == SECTIONS + PROFILES, [cleared, kept, w2[4:8].hex()])

    # the Bluetooth MIDI controllers (ble_midi.c), section C: written by the pedal itself into the record as it was kept
    two = bytes([0, 0xfc, 0xe3, 0x59, 0xa9, 0x68, 0xf0, 1, 0x11, 0x22, 0x33, 0x44, 0x55, 0xc6])
    c1 = scenes.Pedal(build)
    c1.stored = w                                         # the record with the tiles, as kept above
    c1.say('TILES =' + 'ee' * 4)                          # changed and not saved: not written with the controllers
    c1.mem.write(PUT, two)
    c1.written = None
    result = c1.run('hyperrig_own_section_keep', ord('C'), PUT, len(two))
    w3 = c1.written or b''
    length = struct.unpack_from('<I', w3, 4)[0] if len(w3) >= 8 else 0
    with_c = SECTIONS + b'T' + bytes([n, 0]) + bytes.fromhex(hx) + PROFILES + b'C' + bytes([len(two), 0]) + two
    row('the controllers go into the record as it was kept, as section C after the others; what was changed and not saved stays out',
        result == 0 and length == len(with_c) and w3[HEAD:HEAD + length] == with_c and struct.unpack_from('<I', w3, 8)[0] == zlib.crc32(with_c),
        [result, w3[HEAD + LENGTH:HEAD + length].hex()])
    c1.written = None
    same = c1.run('hyperrig_own_section_keep', ord('C'), PUT, len(two))
    row('the same controllers again: nothing is written', same == 0 and c1.written is None, [same, c1.written])
    c2 = scenes.Pedal(build)
    c2.stored = w3
    c2.mem.write(PUT, two[7:])
    c2.written = None
    c2.run('hyperrig_own_section_keep', ord('C'), PUT, 7)
    w4 = c2.written or b''
    one = SECTIONS + b'T' + bytes([n, 0]) + bytes.fromhex(hx) + PROFILES + b'C' + bytes([7, 0]) + two[7:]
    row('read at the start of another run, and written anew in the place of the old section', w4[HEAD:HEAD + len(one)] == one
        and struct.unpack_from('<I', w4, 4)[0] == len(one), w4[HEAD + LENGTH:HEAD + LENGTH + 40].hex())
    c2.written = None
    c2.run('hyperrig_own_section_keep', ord('C'), PUT, 0)
    w5 = c2.written or b''
    row('none: the record has no section C, the same bytes as before the controllers', w5[4:8] == w[4:8] and w5[HEAD:HEAD + len(with_c) - 17] ==
        w[HEAD:HEAD + len(with_c) - 17], [w5[4:8].hex(), w[4:8].hex()])
    c3 = scenes.Pedal(build)
    c3.stored = None
    c3.mem.write(PUT, two)
    c3.written = None
    none = c3.run('hyperrig_own_section_keep', ord('C'), PUT, len(two)) & 0xFFFFFFFF
    row('without a record of HyperRig\'s in 11A nothing is written, and the next GSAVE takes them (-91)', none == (-91) & 0xFFFFFFFF and
        c3.written is None, [none, c3.written])
    c4 = scenes.Pedal(build)
    c4.stored = w3
    c4.say('TILES =' + 'ab' * 3)
    c4.written = None
    own_line(c4, 'OWN keep')
    w6 = c4.written or b''
    row('GSAVE keeps the controllers that were read, as section C', w6[HEAD:].find(b'C' + bytes([len(two), 0]) + two) > 0, w6[HEAD:HEAD + 260].hex())

    # presets of before in 11A and 11B: moved into free slots before the record is written

    old = scenes.record(b'\x05' + bytes(1489), b'Solo old')
    other = scenes.record(b'\x05' + bytes(1489), b'Clean old')
    q = store(build, {0: scenes.record(bytes(1490), b'One'), 30: old, 31: other})
    kept = own_line(q, 'OWN keep')
    names = {n: r[16:40].rstrip(b'\0') for n, r in q.records.items()}
    row('the first keep moves 11A and 11B of before into the first free slots, with their names, and then writes HyperRig\'s record in 11A',
        kept[:1] == [1] and names.get(1) == b'Solo old' and names.get(2) == b'Clean old' and q.records.get(1) == old
        and q.records[30][HEAD:HEAD + 4] == b'HRS1' and 31 not in q.records, [kept, names])
    q2 = store(build, {**{n: scenes.record(bytes(1490), b'Full') for n in range(30)}, 30: old})
    full = own_line(q2, 'OWN keep')
    row('with no free slot nothing is written over: 11A keeps its preset, and the keep says that there is no room (-91)',
        full == [0, 0, 1, -91] and q2.records[30] == old, [full, q2.records[30][:24]])
    q2.records.pop(7)
    after = own_line(q2, 'OWN keep')
    row('once a slot is free, the next keep moves it there and writes the record', after[:1] == [1] and q2.records.get(7) == old
        and q2.records[30][HEAD:HEAD + 4] == b'HRS1', after)

    # ten banks in the factory layout
    feet = scenes.Feet(build)
    feet.p.say('FSMODE layout=factory')
    feet.turns(50)
    seen = []
    for start, pair, want in ((9, (B, C), 0), (0, (A, B), 9), (8, (B, C), 9), (9, (A, B), 8)):
        feet.byte(76, start)
        feet.press(*pair)
        seen.append((start, feet.byte(76), want))
    row('the factory layout has ten banks: B+C after the tenth is the first, A+B before the first is the tenth', all(s[1] == s[2] for s in seen),
        seen)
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
