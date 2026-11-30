"""Guitar profiles: the rules of GTR against the firmware's own limits, and the editor's reading and writing of the 66 bytes.
tools/check_mini_profiles.py runs the firmware; this needs only node."""
from __future__ import annotations

import json
import random
import struct
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import build_mini_dev_editor as editor  # noqa: E402

RULES = ROOT / 'app/mini/mini-dev-rules.js'
PAGE = ROOT / 'app/mini/product-profiles.js'


def node(source, payload):
    done = subprocess.run(['node', '-e', source], input=json.dumps(payload), capture_output=True, text=True, encoding='utf-8', timeout=120)
    if done.returncode:
        raise RuntimeError(done.stderr)
    return json.loads(done.stdout)


def fits(b):
    """profiles.c's fits(), on the stored bytes."""
    signed = lambda v: v - 256 if v > 127 else v  # noqa: E731
    if b[0] != 1 or not -1 <= signed(b[1]) <= 3:
        return False
    for k in range(4):
        q = b[2 + 16 * k:18 + 16 * k]
        name, ended = q[:10], False
        for c in name:
            if not c:
                ended = True
            elif ended or not 0x20 <= c <= 0x7e:
                return False
        if not -24 <= signed(q[10]) <= 40 or q[11] and not 4 <= q[11] <= 80 or q[12] and not -90 <= signed(q[12]) <= -20 or q[13]:
            return False
    return True


def profile(name=b'', offset=0, cut=0, gate=0, spare=0, level=-32768):
    return name.ljust(10, b'\0')[:10] + struct.pack('<bBbBh', offset, cut, gate, spare, level)


class Rules(unittest.TestCase):
    def test_the_rules_permit_what_the_firmware_takes(self):
        rng, cases = random.Random(7), []
        good = bytes([1, 0]) + profile(b'Strat', 8, 20, -50) + profile(b'Les Paul', -6) + profile(b'Piezo', 12, 24) + profile(b'Bass', 40, 80, -90, 0, 100)
        cases.append(good)
        for at in range(len(good)):                          # each byte at its ends and beside them
            for v in (0, 1, 3, 4, 0x1f, 0x20, 0x41, 0x7e, 0x7f, 0x80, 0xa5, 0xa6, 0xd8, 0xe8, 0xe7, 0xec, 0xeb, 0xff, 40, 41, 80, 81):
                b = bytearray(good)
                b[at] = v
                cases.append(bytes(b))
        cases += [bytes(rng.getrandbits(8) for _ in range(66)) for _ in range(200)]
        lines = ['GTR =' + c.hex() for c in cases] + ['GTR -1', 'GTR 0', 'GTR 3', 'GTR 4', 'GTR -2', 'GTR 01', 'GTR', 'GTR =' + good.hex()[:-2]]
        got = node('const i = JSON.parse(require("fs").readFileSync(0, "utf8")); require("vm").runInThisContext(i.rules); const R = globalThis.HyperRigDevRules,'
                   ' p = {version: "1", build_id: "0123456789abcdef"}; R.build(["HRID 1 1 0123456789abcdef banks=3"], p);'
                   ' console.log(JSON.stringify(i.lines.map(x => [R.rule(x, {}, p) === true, R.rule(x, {}, null) === true])));',
                   {'rules': RULES.read_text(encoding='utf-8'), 'lines': lines})
        want = [fits(c) for c in cases] + [True, True, True, False, False, False, False, False]
        self.assertEqual([g[0] for g in got], want)
        self.assertFalse(any(g[1] for g in got), 'an editor of another build sends none of it')

    def test_the_editor_builder_knows_the_word_and_the_page(self):
        self.assertIn('GTR', editor.PRODUCT_ADDED)
        self.assertIn('product-profiles.js', editor.PRODUCT_FILES)
        self.assertTrue(any('product-profiles.js' in new for _, new in editor.PRODUCT_PAGE))


class Page(unittest.TestCase):
    def run_page(self, script):
        stub = 'globalThis.document = {getElementById: () => null}; globalThis.S = {connected: false};'
        return node('const i = JSON.parse(require("fs").readFileSync(0, "utf8")); ' + stub + ' require("vm").runInThisContext(i.page + "\\n" + i.script);',
                    {'page': PAGE.read_text(encoding='utf-8'), 'script': script})

    def test_the_page_reads_and_writes_the_bytes_as_the_firmware_has_them(self):
        stored = bytes([1, 2]) + profile(b'Strat', 9, 20, -50, 0, -183) + profile(b'Les Paul', -6) + profile(b'Piezo', 12, 24, 0, 0, -250) + profile()
        got = self.run_page(f'const is = hrGtrParse(["GTR 2 {stored.hex()}"]); console.log(JSON.stringify({{is, hex: hrGtrHex(is)}}));')
        self.assertEqual(got['hex'], stored.hex())
        self.assertEqual(got['is']['active'], 2)
        self.assertEqual(got['is']['profiles'][0], {'name': 'Strat', 'offset': 4.5, 'cut': 100, 'gate': -50, 'level': -18.3})
        self.assertEqual(got['is']['profiles'][3], {'name': '', 'offset': 0, 'cut': 0, 'gate': 0, 'level': None})

    def test_offsets_bring_each_guitar_to_the_first(self):
        got = self.run_page('const is = {active: 0, profiles: [{name: "A", offset: 3, cut: 0, gate: 0, level: -12}, {name: "B", offset: 0, cut: 0, gate: 0, level: -20.3},'
                            ' {name: "C", offset: 1, cut: 0, gate: 0, level: null}, {name: "D", offset: 0, cut: 0, gate: 0, level: 30}]};'
                            ' console.log(JSON.stringify(hrGtrOffsets(is).profiles.map(p => p.offset)));')
        self.assertEqual(got, [0, 8.5, 1, -12])


if __name__ == '__main__':
    unittest.main()
