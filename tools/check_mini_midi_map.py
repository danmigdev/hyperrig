"""MIDI's map of the player's own in the pi32v2 simulator (mini/product/map.c), through the MIDI port of tools/check_mini_midi.py. Offline;
no device is opened.

The application's own code runs from the bytes of a built firmware with a chain of real blocks: the packets that come in at the USB-MIDI
endpoint, the turns of MIDI, the console word MAP, and HyperRig's record through the preset store of tools/check_mini_scenes.py. What is
loaded, and the amp, are stand-ins that record it. Nothing of this is a hardware test.

Usage, from the repository root:
    python -B tools/check_mini_midi_map.py BUILD
BUILD is an output directory of tools/build_hyperrig_mini_image.py --product."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
import check_mini_midi as midi  # noqa: E402

BOOST, COMP, EQ, DELAY = 2, 8, 4, 5
S_TUNER, G_PRESET = 52, 92


def entry(kind, channel, number, value, action, a=0, b=0, c=0):
    return bytes([kind, channel, number, value, action, a, b, c]).hex()


def check(build):
    rows = []

    def row(name, good, seen=None):
        rows.append({'check': name, 'held': bool(good), 'seen': seen})

    p = midi.Player(build)
    slots = [p.add(BOOST), p.add(COMP), p.add(EQ), p.add(DELAY)]
    p.turns(600)
    p.sent.clear()
    row('MAP: no entries at first', p.say('MAP') == ['MAP end'], p.say('MAP'))

    entries = {0: entry(2, 0, 30, 255, 20, BOOST, 0),          # controller 30: the boost on from 64
               1: entry(3, 0, 60, 255, 20, DELAY, 0),          # note 60: the delay on while the key is held
               2: entry(2, 0, 31, 255, 21, BOOST, 0),          # controller 31: the boost's first knob along its way
               3: entry(1, 0, 10, 255, 2, 3, 255),             # program change 10: preset 4 (1B)
               4: entry(2, 0, 32, 5, 1, 2),                    # controller 32 at 5: scene 3
               5: entry(2, 0, 33, 255, 22),                    # controller 33: the next bank
               6: entry(2, 0, 102, 255, 9),                    # controller 102 (the first block's, as MIDI's settings have it): the tuner
               8: entry(2, 0, 34, 255, 23),                    # controller 34: the bank before (the entry 7 stays empty, for the rows below)
               9: entry(2, 0, 35, 255, 3)}                     # controller 35: the next preset
    said = [p.say(f'MAP {k} ={v}') for k, v in entries.items()]
    row('MAP k = sets an entry and says it', all(s == [f'MAP {k} {v}'] for (k, v), s in zip(entries.items(), said)), said)
    bad = [p.say('MAP 7 =0102'), p.say('MAP 24 =' + '00' * 8), p.say('MAP 0 =' + 'zz' * 8)]
    row('a short entry, one past the last and one that is not hex change nothing', bad[0] == ['MAP 7 0000000000000000'] and bad[1] == []
        and bad[2] == [f'MAP 0 {entries[0]}'], bad)
    p.turns(600)
    p.sent.clear()

    boost, comp, delay = slots[0], slots[1], slots[3]
    p.run('slot_commands_enable_command', boost, 0)
    p.run('slot_commands_enable_command', delay, 0)
    p.turns(600)
    p.sent.clear()
    p.does((0xB0, 30, 127), settle=False)
    on = p.on(boost)
    p.turns(600)
    p.does((0xB0, 30, 0), settle=False)
    off = p.on(boost)
    p.turns(600)
    row('a controller turns its block on from 64 and off below', on == 1 and off == 0, [on, off])

    p.does((0x90, 60, 100), settle=False)
    held = p.on(delay)
    p.does((0x80, 60, 0), settle=False)
    let = p.on(delay)
    p.does((0x90, 60, 90), settle=False)
    again = p.on(delay)
    p.does((0x90, 60, 0), settle=False)
    zero = p.on(delay)
    p.turns(600)
    row('a note: its block on while the key is held, off when it is let go (a note off, or a note on of velocity 0)',
        [held, let, again, zero] == [1, 0, 1, 0], [held, let, again, zero])

    p.does((0xB0, 31, 127), settle=False)
    top = p.parameter(boost, 0)
    p.does((0xB0, 31, 0), settle=False)
    low = p.parameter(boost, 0)
    p.turns(600)
    row('a controller moves its knob along the knob\'s way', top > low, [low, top])

    did = p.does((0xC0, 10))
    row('a program change of the map loads its preset, in place of the preset of its number', did == [('preset', 3)], did)
    p.byte(S_TUNER, 0)
    tuner = [p.does((0xB0, 102, 127), settle=False), p.byte(S_TUNER), p.on(boost)]
    p.turns(600)
    row('an entry comes before the fixed numbers of MIDI\'s settings: controller 102 is the tuner, not the first block',
        tuner[1] == 1 and tuner[2] == 0, tuner)
    p.byte(S_TUNER, 0)
    p.setting(G_PRESET, 0)
    p.turns(600)
    p.at[p.where['scene_application_select']] = lambda a: p.did.append(('scene', a[0])) or 0
    scenes = [p.does((0xB0, 32, 4)), p.does((0xB0, 32, 5))]
    row('an entry that asks for a value does nothing at another', scenes == [[], [('scene', 2)]], scenes)
    p.setting(G_PRESET, 4)
    p.turns(600)
    did = p.does((0xB0, 33, 127))
    row('the next bank: the same place in it', did == [('preset', 7)], did)
    p.setting(G_PRESET, 4)
    p.turns(600)
    did = p.does((0xB0, 34, 127))
    row('the bank before: the same place in it', did == [('preset', 1)], did)
    p.missing = {7}
    p.setting(G_PRESET, 4)
    p.turns(600)
    did = p.does((0xB0, 33, 127))
    row('onto a place with no preset a bank step does nothing', did == [] and p.setting(G_PRESET) == 4, [did, p.setting(G_PRESET)])
    # a step leaves the preset that plays alone; what an entry names is loaded and chosen again, as before
    p.missing = set(range(32)) - {4}                # the store's stand-in here answers for 11A and 11B too, which the firmware's own refuses
    did = p.does((0xB0, 35, 127))
    row('the next preset, with one preset stored: it is not loaded again', did == [] and p.setting(G_PRESET) == 4, [did, p.setting(G_PRESET)])
    p.missing = set(range(32)) - {4, 9}
    did = p.does((0xB0, 35, 127))
    row('the next preset, with two: the other', did == [('preset', 9)], did)
    p.missing = set()
    p.setting(G_PRESET, 3)
    p.turns(600)
    did = p.does((0xC0, 10))
    row('an entry that names the preset that plays loads it again, as before', did == [('preset', 3)], did)
    scene = p.setting(88)
    p.setting(88, 2)
    p.turns(600)
    did = p.does((0xB0, 32, 5))
    row('an entry that names the scene that is on chooses it again, as before', did == [('scene', 2)], did)
    p.setting(88, scene)
    p.setting(G_PRESET, 4)
    p.turns(600)

    # told
    p.sent.clear()
    p.run('slot_commands_enable_command', boost, 1)
    p.turns(100)
    on = list(p.sent)
    p.sent.clear()
    p.run('slot_commands_enable_command', delay, 1)
    p.turns(100)
    note = list(p.sent)
    p.sent.clear()
    p.setting(G_PRESET, 3)
    p.turns(100)
    preset = list(p.sent)
    row('what an entry acts on is told when it changes on the pedal: its controller, its note, its program change',
        'b01e7f' in on and '90 3c 7f'.replace(' ', '') in note and 'c00a00' in preset, [on, note, preset])
    p.turns(600)
    last = p.say('MAP last')
    p.midi(0xB5, 70, 9)
    p.turn()
    last2 = p.say('MAP last')
    row('MAP last: the last message that came, on any channel, for the editor to learn from', last2 and last2[0].startswith('MAP last b5 46 09 '),
        [last, last2])

    # kept
    p.stored, p.written = None, None
    p.say('OWN keep')
    w = p.written or b''
    at = w.find(b'M\xc0\x00', 45)
    row('GSAVE keeps the entries in HyperRig\'s record, section M (24 entries of eight bytes)', at >= 0
        and w[at + 3:at + 3 + 8] == bytes.fromhex(entries[0]), w[:80].hex())
    q = midi.Player(build)
    q.stored = w
    row('read at the start of another run, they are back', q.say('MAP') == [f'MAP {k} {v}' for k, v in entries.items()] + ['MAP end'],
        q.say('MAP'))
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
