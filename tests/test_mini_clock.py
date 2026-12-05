"""The processor's speed: the rules of CLKTEST and CLKSTATE RESET, the editor's file and words, the page's reading of CLKSTATE. This
needs only node; no device is opened and nothing here is a test of a pedal's clock."""
from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import build_mini_dev_editor as editor  # noqa: E402

STATE_396 = ('CLKSTATE mhz=396 state=ok why=test target=396 hi=396 safe=0 boot=0 prev=c1ac6168 prev_ok=1 ck=c148618c cr=00000000 best=396 '
             'steps=360:ok,372:ok,384:ok,396:ok crash_step=0 bud=24417 lim=170446 base=138281 eng=1')
STATE_360 = ('CLKSTATE mhz=360 state=untested why=none target=360 hi=396 safe=0 boot=0 prev=c148618c prev_ok=1 ck=c1ac6168 cr=00000000 best=360 '
             'steps=360:ok,372:untested,384:untested,396:untested crash_step=0 bud=12715 lim=154950 base=142235 eng=1')
STATE_384 = ('CLKSTATE mhz=384 state=ok why=test target=384 hi=396 safe=0 boot=0 prev=0 prev_ok=1 ck=0 cr=00000000 best=384 '
             'steps=360:ok,372:ok,384:ok,396:bad crash_step=0 bud=1 lim=1 base=1 eng=1')


def node(source, payload):
    done = subprocess.run(['node', '-e', source], input=json.dumps(payload), capture_output=True, text=True, encoding='utf-8', timeout=120)
    if done.returncode:
        raise RuntimeError(done.stderr)
    return json.loads(done.stdout)


class Clock(unittest.TestCase):
    def test_the_rules_permit_the_test_and_the_way_back_to_this_build_only(self):
        lines = ['CLKTEST 15', 'CLKSTATE RESET', 'CLKTEST', 'CLKTEST 60', 'CLKTEST 15 ', 'CLKTEST?', 'CLKSTATE CRASH', 'CLKSTATE BAD', 'CLKSTATE RETRY',
                 'CLKSTATE reset', 'clktest 15']
        got = node('const i = JSON.parse(require("fs").readFileSync(0, "utf8")); require("vm").runInThisContext(i.rules); const R = globalThis.HyperRigDevRules,'
                   ' p = {version: "1", build_id: "0123456789abcdef"}; R.build(["HRID 1 1 0123456789abcdef banks=3"], p);'
                   ' console.log(JSON.stringify(i.lines.map(x => [R.rule(x, {}, p), R.rule(x, {}, null)])));',
                   {'rules': (ROOT / 'app/mini/mini-dev-rules.js').read_text(encoding='utf-8'), 'lines': lines})
        self.assertEqual([g[0] for g in got], [True, True, False, False, False, False, False, False, False, False, None])
        self.assertFalse(any(g[1] is True for g in got))

    def test_the_bare_question_stays_a_reading(self):
        got = node('const i = JSON.parse(require("fs").readFileSync(0, "utf8")); require("vm").runInThisContext(i.rules);'
                   ' const R = globalThis.HyperRigDevRules, p = {version: "1", build_id: "0123456789abcdef"}; R.build(["HRID 1 1 0123456789abcdef banks=3"], p);'
                   ' console.log(JSON.stringify(R.rule("CLKSTATE", {}, p)));',
                   {'rules': (ROOT / 'app/mini/mini-dev-rules.js').read_text(encoding='utf-8')})
        self.assertIsNone(got)

    def test_the_editor_builder_knows_the_words_and_the_page(self):
        for word in ('CLKTEST', 'CLKSTATE'):
            self.assertIn(word, editor.PRODUCT_ADDED)
            self.assertIn(word, editor.CABLE)
        self.assertIn('product-clock.js', editor.PRODUCT_FILES)
        self.assertTrue(any('product-clock.js' in new for _, new in editor.PRODUCT_PAGE))

    def test_the_page_reads_the_answer_and_says_it(self):
        got = node('const i = JSON.parse(require("fs").readFileSync(0, "utf8")); globalThis.document = {getElementById: () => null}; globalThis.S = {};'
                   ' require("vm").runInThisContext(i.page + "\\nconsole.log(JSON.stringify(i.lines.map(l => { const is = hrClockParse([l]); return is && [is.mhz, is.best,'
                   ' is.tested, is.crash, is.steps.length, hrClockText(is)]; })));");',
                   {'page': (ROOT / 'app/mini/product-clock.js').read_text(encoding='utf-8'),
                    'lines': [STATE_396, STATE_360, STATE_384, STATE_396.replace('crash_step=0', 'crash_step=396').replace('mhz=396', 'mhz=384'),
                              'ERR unknown command', 'CLKSTATE mhz=396']})
        self.assertEqual(got[0][:5], [396, 396, True, 0, 4])
        self.assertIn('Faster: 396 MHz', got[0][5])
        self.assertEqual(got[1][:5], [360, 360, False, 0, 4])
        self.assertIn('has not been tested', got[1][5])
        self.assertEqual(got[2][:3], [384, 384, True])
        self.assertIn('did not pass 396 MHz', got[2][5])
        self.assertIn('stopped once at 396 MHz', got[3][5])
        self.assertIsNone(got[4])
        self.assertIsNone(got[5])


if __name__ == '__main__':
    unittest.main()
