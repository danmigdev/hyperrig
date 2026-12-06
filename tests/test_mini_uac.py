"""The USB microphone: the rules of UAC, the editor's file and word, the page's reading of the answer. tools/check_mini_uac.py runs the
firmware; this needs only node."""
from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import build_mini_dev_editor as editor  # noqa: E402


def node(source, payload):
    done = subprocess.run(['node', '-e', source], input=json.dumps(payload), capture_output=True, text=True, encoding='utf-8', timeout=120)
    if done.returncode:
        raise RuntimeError(done.stderr)
    return json.loads(done.stdout)


class Uac(unittest.TestCase):
    def test_the_rules_permit_on_and_off_to_this_build_only(self):
        lines = ['UAC on', 'UAC off', 'UAC', 'UAC 1', 'UAC on ', 'UAC ON', 'uac on', 'UAC on off']
        got = node('const i = JSON.parse(require("fs").readFileSync(0, "utf8")); require("vm").runInThisContext(i.rules); const R = globalThis.HyperRigDevRules,'
                   ' p = {version: "1", build_id: "0123456789abcdef"}; R.build(["HRID 1 1 0123456789abcdef banks=3"], p);'
                   ' console.log(JSON.stringify(i.lines.map(x => [R.rule(x, {}, p) === true, R.rule(x, {}, null) === true])));',
                   {'rules': (ROOT / 'app/mini/mini-dev-rules.js').read_text(encoding='utf-8'), 'lines': lines})
        self.assertEqual([g[0] for g in got], [True, True, False, False, False, False, False, False])
        self.assertFalse(any(g[1] for g in got))

    def test_the_editor_builder_knows_the_word_and_the_page(self):
        self.assertIn('UAC', editor.PRODUCT_ADDED)
        self.assertNotIn('UAC', editor.CABLE)
        self.assertIn('product-usbaudio.js', editor.PRODUCT_FILES)
        self.assertTrue(any('product-usbaudio.js' in new for _, new in editor.PRODUCT_PAGE))

    def test_the_page_reads_the_answer(self):
        got = node('const i = JSON.parse(require("fs").readFileSync(0, "utf8")); globalThis.document = {getElementById: () => null}; globalThis.S = {};'
                   ' require("vm").runInThisContext(i.page + "\\nconsole.log(JSON.stringify([hrUacParse([\'UAC 2 1 3002 144327 1 9\']), hrUacParse([\'UAC 5 1 0 0 0 0\']),'
                   ' hrUacParse([\'UAC 2 0 0 0 0 0 1 3000 144000 1\']), hrUacParse([\'UAC 2 0 0 0 0 0 1 3\']),'
                   ' hrUacParse([\'ERR unknown command\']), hrUacParse([\'UAC 4 0 0 0 0 0 0 0 0 0\']),'
                   ' hrFeatParse([\'HRFEAT want=1 now=0 can=1 kept=0\']), hrFeatParse([\'HRFEAT want=1 now=0 can=1 kept=-91\']), hrFeatParse([\'ERR unknown command\'])]));");',
                   {'page': (ROOT / 'app/mini/product-usbaudio.js').read_text(encoding='utf-8')})
        self.assertEqual(got, [{'port': 2, 'streaming': True, 'packets': 3002, 'playing': False}, None,
                               {'port': 2, 'streaming': False, 'packets': 0, 'playing': True}, None, None,
                               {'port': 4, 'streaming': False, 'packets': 0, 'playing': False},      # not turned on for this start (1.3.0)
                               {'want': 1, 'now': 0, 'can': 1, 'kept': 0}, {'want': 1, 'now': 0, 'can': 1, 'kept': -91}, None])

    def test_the_rules_permit_the_wish_and_the_restart_to_this_build_only(self):
        lines = ['HRFEAT 0', 'HRFEAT 1', 'HRFEAT go', 'HRFEAT 2', 'HRFEAT 3', 'HRFEAT 4', 'HRFEAT GO', 'HRFEAT 1 ', 'HRFEAT go now', 'hrfeat 1']
        got = node('const i = JSON.parse(require("fs").readFileSync(0, "utf8")); require("vm").runInThisContext(i.rules); const R = globalThis.HyperRigDevRules,'
                   ' p = {version: "1", build_id: "0123456789abcdef"}; R.build(["HRID 1 1 0123456789abcdef banks=3"], p);'
                   ' console.log(JSON.stringify(i.lines.map(x => [R.rule(x, {}, p), R.rule(x, {}, null)])));',
                   {'rules': (ROOT / 'app/mini/mini-dev-rules.js').read_text(encoding='utf-8'), 'lines': lines})
        self.assertEqual([g[0] for g in got], [True, True, True, True, True, False, False, False, False, None])
        self.assertFalse(any(g[1] is True for g in got))
        self.assertIn('HRFEAT', editor.PRODUCT_ADDED)
        self.assertIn('HRFEAT', editor.CABLE)


if __name__ == '__main__':
    unittest.main()
