"""The MIDI reference (docs/guide/midi-reference.md and docs/midi-reference.json) against the code it describes: MIDI's defaults and limits
(midi.c), the player's own messages (map.c, actions.c, the editor's list of actions), Bluetooth (ble_midi.c). Without a build."""
from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PRODUCT = ROOT / 'firmware/ultrarig/mini/product'
JSON = json.loads((ROOT / 'docs/midi-reference.json').read_text(encoding='utf-8'))
TEXT = (ROOT / 'docs/guide/midi-reference.md').read_text(encoding='utf-8')


def source(name):
    return (PRODUCT / name).read_text(encoding='utf-8')


def enum(text, name):
    m = re.search(r'\b' + name + r'\s*=\s*(\d+)', text)
    if not m:
        raise AssertionError(f'{name} not found')
    return int(m.group(1))


class Defaults(unittest.TestCase):
    def test_the_settings_midi_c_starts_with(self):
        m = re.search(r'\} set = \{\s*([^{]+)\{', source('midi.c'))
        clock, channel_in, channel_out, scene, bypass, tuner, tap, amp, volume, blocks = [int(x) for x in m.group(1).split(',') if x.strip()]
        d = JSON['defaults']
        self.assertEqual(d['clock'], bool(clock))
        self.assertEqual(d['channel_in'], 'all' if channel_in == 0 else channel_in)
        self.assertEqual(d['channel_out'], channel_out)
        self.assertEqual(d['controllers'], {'scene': scene, 'bypass': bypass, 'tuner': tuner, 'tap': tap, 'amp': amp, 'volume': volume,
                                            'first_block': blocks})
        self.assertEqual(d['knobs'], [])
        self.assertEqual(source('midi.c').count('{OFF, 0, 0, 0, 100}'), enum(source('midi.c'), 'KNOBS'))

    def test_limits(self):
        c, limits = source('midi.c'), JSON['limits']
        self.assertEqual(limits['blocks'], enum(c, 'PLACES'))
        self.assertEqual(limits['knobs'], enum(c, 'KNOBS'))
        self.assertEqual(limits['scenes'], enum(c, 'SCENES'))
        self.assertEqual(limits['presets'], enum(c, 'PRESETS'))
        self.assertEqual(limits['changes_in_a_turn'], enum(c, 'A_TURN'))
        self.assertEqual(limits['echo_ms'], enum(c, 'BACK_MS'))
        self.assertEqual(limits['blocks_told_after_ms'], enum(c, 'QUIET_MS'))
        self.assertIn('d < 1900 || d > 15200', c)                 # a beat in tenths of a millisecond: 300 to 40 beats a minute
        self.assertIn('300 to 40 beats a minute', c)
        self.assertEqual(limits['clock_bpm'], [40, 300])
        self.assertIn('on = value >> 6', c)                       # on from 64
        self.assertEqual(limits['switch_on_from'], 64)
        self.assertEqual(len(JSON['in']['program_change']['presets']), limits['presets'])

    def test_the_text_names_every_default(self):
        c = JSON['defaults']['controllers']
        for n in (c['scene'], c['bypass'], c['tuner'], c['tap'], c['amp'], c['volume']):
            self.assertRegex(TEXT, rf'Controller {n}\b')
        first, last = c['first_block'], c['first_block'] + JSON['limits']['blocks'] - 1
        self.assertIn(f'Controllers {first} to {last}', TEXT)
        self.assertIn('0 to 29', TEXT)


class Own(unittest.TestCase):
    def test_kinds_and_entries(self):
        m = source('map.c')
        self.assertEqual(JSON['own']['entries'], enum(m, 'ENTRIES'))
        self.assertEqual(JSON['own']['kinds'], {str(enum(m, 'PROGRAM')): 'program_change', str(enum(m, 'CONTROL')): 'control_change',
                                                str(enum(m, 'NOTE')): 'note'})

    def test_actions_are_the_firmwares_and_the_editors(self):
        a, m = source('actions.c'), source('map.c')
        names = re.search(r'enum \{ SCENE = 1, ([A-Z_, ]+) \};', a).group(1).split(', ')
        switch = list(range(1, len(names) + 2))
        self.assertEqual(switch[-1], enum(m, 'A_LAST_SWITCH'))
        own = [enum(m, n) for n in ('A_BLOCK', 'A_KNOB', 'A_BANK_UP', 'A_BANK_DOWN', 'A_VOLUME', 'A_GUITAR')]
        self.assertEqual(sorted(int(k) for k in JSON['own']['actions']), [0] + switch + own)
        editor = (ROOT / 'app/mini/product-midi.js').read_text(encoding='utf-8')
        listed = re.search(r'const HR_MAP_ACTS = \[(.*?)\];', editor, re.S).group(1)
        pairs = {int(n): re.sub(r' \(from 64\)|…', '', label) for label, n in re.findall(r'\["([^"]+)", (\d+)\]', listed)}
        self.assertEqual(pairs, {int(k): v['name'] for k, v in JSON['own']['actions'].items()})
        for k, v in JSON['own']['actions'].items():
            if k != '0':
                self.assertIn(f'{k} {v["name"]}', TEXT)


class Bluetooth(unittest.TestCase):
    def test_the_service_and_its_characteristic(self):
        b = source('ble_midi.c')
        ble = JSON['transports']['bluetooth']
        service = bytes.fromhex(ble['service'].replace('-', ''))[::-1]
        io = bytes.fromhex(ble['characteristic'].replace('-', ''))[::-1]
        def written(raw):
            return ', '.join(f'0x{x:02x}' for x in raw)
        self.assertIn(written(service), b)
        self.assertIn(written(io), b)
        self.assertIn(ble['service'], TEXT)
        self.assertIn(ble['characteristic'], TEXT)
        self.assertEqual(ble['controllers_remembered'], enum(b, 'KNOWN'))
        self.assertIn(f'uint8_t piece[{ble["notification_bytes"]}]', b)


if __name__ == '__main__':
    unittest.main()
