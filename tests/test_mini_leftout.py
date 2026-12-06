"""A preset that lost blocks at its load: which blocks the editor names (product-ui.js, hrLeftOutOf). This needs only node."""
from __future__ import annotations

import json
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def node(source, payload):
    done = subprocess.run(['node', '-e', source], input=json.dumps(payload), capture_output=True, text=True, encoding='utf-8', timeout=120)
    if done.returncode:
        raise RuntimeError(done.stderr)
    return json.loads(done.stdout)


class LeftOut(unittest.TestCase):
    def test_the_blocks_that_the_chain_lacks_are_named_once_each(self):
        text = (ROOT / 'app/mini/product-ui.js').read_text(encoding='utf-8')
        start = text.index('function hrLeftOutOf(types, stored, chain) {')
        function = text[start:text.index('function hrLeftOutNow()', start)]
        types = {'comp': {'id': 8}, 'ts9': {'id': 9}, 'ir': {'id': 7}, 'delay': {'id': 5}, 'ambience': {'id': 46}, 'chorus': {'id': 36}}
        cases = [
            (['p8', 'p9', 'q7', 'q5', 'q46'], ['comp', 'ts9', 'ir', 'delay', 'ambience']),      # whole
            (['p8', 'p9', 'q7', 'q36', 'q5'], ['comp', 'ts9', 'ir', 'delay']),                    # one left out
            (['p8', 'q5a', 'q5b', 'q46'], ['comp', 'delay']),                                     # two of a kind stored, one there; and another
            (['p8', 'q99'], ['comp']),                                                            # a kind the editor does not know: nothing said
            ([], ['comp']),
            (['q6', 'q24'], []),                                                                  # the two kinds known by number alone
        ]
        got = node('const i = JSON.parse(require("fs").readFileSync(0, "utf8")); const f = new Function(i.function + "; return hrLeftOutOf;")();'
                   ' console.log(JSON.stringify(i.cases.map(c => f(i.types, c[0], c[1]))));', {'function': function, 'types': types, 'cases': cases})
        self.assertEqual(got, [[], ['chorus'], ['delay', 'ambience'], [], [], ['reverb2', 'pitchpro']])

    def test_the_editor_may_ask_whether_music_plays_and_the_page_hands_the_notice_over(self):
        rules = (ROOT / 'app/mini/mini-dev-rules.js').read_text(encoding='utf-8')
        self.assertRegex(rules, r'const queries = Object\.freeze\(\[[^\]]*"BTAUDIO"[^\]]*\]\)')
        import sys
        sys.path.insert(0, str(ROOT / 'tools'))
        import build_mini_dev_editor as editor
        self.assertTrue(any('hrLeftOutSoon()' in new and "block(s) didn't fit" in old for old, new in editor.PRODUCT_PAGE))


if __name__ == '__main__':
    unittest.main()
