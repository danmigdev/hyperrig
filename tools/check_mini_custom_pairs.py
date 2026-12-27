"""The pairs A+B and B+C in Custom, with actions of their own, in the pi32v2 simulator (mini/product/pairs.c, actions.c). Offline; no
device is opened.

The application's own code runs from the bytes of a built firmware: the console words FSA, FSMODE and PAIRS, the transitions of the
switches as the control scan hands them on, the tick that fires the application's holds, and HyperRig's record through the preset store
of tools/check_mini_scenes.py. What an action reaches in the application (a preset step, a scene, a block, the amp) is a stand-in that
records it. Nothing of this is a hardware test.

Usage, from the repository root:
    python -B tools/check_mini_custom_pairs.py BUILD
BUILD is an output directory of tools/build_hyperrig_mini_image.py --product."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
import check_mini_ramp as ramp  # noqa: E402

A, B, C = 0, 1, 2
BOOST = ramp.BOOST
S_TUNER, G_PRESET = 52, ramp.G_PRESET


def pairs_of(p):
    line = p.say('PAIRS')
    return line[0].split()[1] if line and line[0].startswith('PAIRS ') else line


def check(build):
    rows = []

    def row(name, good, seen=None):
        rows.append({'check': name, 'held': bool(good), 'seen': seen})

    s = ramp.Hold(build)
    p = s.p
    for name in ('preset_band_controls_request_reserve', 'tap_tempo_tap_tempo', 'scene_application_flush', 'preset_loader_load'):
        if name in p.where:
            p.at[p.where[name]] = lambda a, name=name: s.did.append((name, a[0])) or 0
    p.say('FSMODE layout=custom')
    for f, tap in ((A, (3, 0, 255)), (B, (7, 0, 255)), (C, (1, 2, 255))):      # next preset, tap tempo, scene 3: no set of the editor's
        p.say(f'FSA {f} 0 {tap[0]} {tap[1]} {tap[2]}')
        p.say(f'FSA {f} 1 0 0 255')
        p.say(f'FSA {f} 2 0 0 255')
    s.turns(50)

    first = pairs_of(p)
    row('PAIRS: none at first', first == '00' * 12, first)
    bad = p.say('PAIRS =0400')
    row('PAIRS with too few digits leaves them as they were', bad and bad[0].split()[1] == '00' * 12, bad)

    did = s.press(A, B, ms=120)
    row('without pairs of its own, Custom is as before: A and B together are each its own tap, at once',
        ('preset step', 1) in did and any(d[0] == 'tap_tempo_tap_tempo' for d in did), did)

    chosen = bytes([4, 0, 255, 9, 0, 255, 3, 0, 255, 8, BOOST, 0]).hex()     # A+B: preset before, held the tuner; B+C: next, held a boost
    said = p.say('PAIRS =' + chosen)
    row('PAIRS sets them all', said and said[0].split()[1] == chosen, said)

    did = s.press(A, B, ms=120)
    row('A+B is its own tap: the preset before, and neither switch\'s tap', did == [('preset step', -1)], did)
    did = s.press(C, B, ms=120)
    row('C+B is B+C: the next preset', did == [('preset step', 1)], did)
    s.on[3], s.enables = 0, []
    did = s.press(B, C, ms=1200)
    row('B+C held a second: its hold, a boost on, and no tap', s.enables == [(3, 1)] and did == [], [did, s.enables])
    did = s.press(A, B, ms=1200)
    row('A+B held: the tuner on', s.byte(S_TUNER) == 1 and did == [], [did, s.byte(S_TUNER)])
    did = s.press(C, ms=120)
    row('with the tuner on, a tap closes it and does nothing else', s.byte(S_TUNER) == 0 and did == [], [did, s.byte(S_TUNER)])
    did = s.press(A, ms=120)
    row('a switch alone is its own tap, after the pair\'s wait', did == [('preset step', 1)], did)

    # the bank steps (actions.c, the kinds 22 and 23): the same place in the next bank, or in the one before
    missing = set()
    p.at[p.where['preset_storage_available']] = lambda a: int(a[0] not in missing)
    banks = bytes([23, 0, 255, 22, 0, 255, 22, 0, 255, 23, 0, 255]).hex()      # A+B: the bank before, held the next; B+C: the next, held the one before
    said = p.say('PAIRS =' + banks)
    went = {}
    for name, plays, switches, ms in (('A+B from 2B', 4, (A, B), 120), ('B+C from 2B', 4, (B, C), 120), ('A+B held from 2B', 4, (A, B), 1200),
                                      ('B+C held from 2B', 4, (B, C), 1200), ('A+B from 1B', 1, (A, B), 120), ('B+C from 10C', 29, (B, C), 120),
                                      ('B+C with none loaded', -1, (B, C), 120)):
        p.setting(G_PRESET, plays)
        went[name] = s.press(*switches, ms=ms)
    load = lambda n: [('preset_loader_load', n)]
    row('a pair\'s bank step loads the same place in the next bank or in the one before, around the ten, and from 1A with none loaded',
        said and said[0].split()[1] == banks and went == {
            'A+B from 2B': load(1), 'B+C from 2B': load(7), 'A+B held from 2B': load(7), 'B+C held from 2B': load(1), 'A+B from 1B': load(28),
            'B+C from 10C': load(2), 'B+C with none loaded': load(3)}, [said, went])
    missing.add(7)
    p.setting(G_PRESET, 4)
    did = s.press(B, C, ms=120)
    row('onto a place with no preset a bank step does nothing, as MIDI\'s bank step', did == [], did)
    missing.clear()
    p.setting(G_PRESET, 4)
    p.say('PAIRS =' + chosen)

    # kept in HyperRig's record
    p.stored, p.written = None, None
    kept = p.say('OWN keep')
    w = p.written or b''
    at = w.find(b'P\x0c\x00', 45)
    row('GSAVE keeps them in HyperRig\'s record, section P', kept and kept[0].startswith('OWN 1 ') and at >= 0
        and w[at + 3:at + 15] == bytes.fromhex(chosen), [kept, w[:70].hex()])
    t = ramp.Hold(build)
    t.p.stored = w
    row('read at the start of another run, they are back', pairs_of(t.p) == chosen, pairs_of(t.p))

    # the editor's sets keep their own pairs
    for f in range(3):
        p.say(f'FSA {f} 0 8 {BOOST} 0')
    s.turns(20)
    did = s.press(A, B, ms=120)
    row('in Stomp (a block on every tap) A+B is the preset before as ever, whatever PAIRS says', did == [('preset step', -1)], did)
    p.say('PAIRS =' + '00' * 12)

    # a preset at the press (HRSET press=1) is of the factory layout alone: in Custom a switch does what it did
    for f, tap in ((A, (3, 0, 255)), (B, (7, 0, 255)), (C, (1, 2, 255))):
        p.say(f'FSA {f} 0 {tap[0]} {tap[1]} {tap[2]}')
    s.turns(20)
    was = s.press(A, ms=120)
    said = p.say('HRSET press=1')
    now = s.press(A, ms=120)
    row('with a preset at the press set, a switch of Custom does what it did', said == ['HRSET press=1 lpf=0 trim=0'] and was == now == [('preset step', 1)], [said, was, now])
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
