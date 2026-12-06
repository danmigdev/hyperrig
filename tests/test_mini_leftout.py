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

    def test_both_messages_say_that_music_plays_only_when_the_pedal_says_so(self):
        # The functions as they are in the file, with a pedal that answers BTAUDIO in four ways, one that throws, and one that is away.
        text = (ROOT / 'app/mini/product-ui.js').read_text(encoding='utf-8')
        self.assertFalse([c for c in text if ord(c) < 32 and c not in (chr(9), chr(10), chr(13))], 'a control character in the file')
        start, end = text.index('const HR_MUSIC_TAKES'), text.index('/* The cab that a block plays')
        say = text[text.index('async function hrLeftOutSay(left) {'):text.index('setInterval(() => {', text.index('async function hrLeftOutSay(left) {'))]
        source = """
const i = JSON.parse(require("fs").readFileSync(0, "utf8"));
const out = [];
for (const answer of i.answers) {
  const said = [], asked = [];
  const S = {connected: answer !== "away"}, DEMO = false, curPreset = 4, plist = [[4, "LOWGAIN LEAD"]];
  const reply = (lines, prefix) => (lines || []).find(l => l.startsWith("ERR") || l.startsWith(prefix)) || "";
  const Pedal = {cmd: async word => { asked.push(word); if (answer === "throws") throw new Error("no answer"); return answer === null ? null : [answer]; }};
  const toast = (text, kind, more) => said.push([text, kind, more && more.title || ""]);
  const Log = {act() {}}, lookOf = n => ({name: n === "ts9" ? "TS9" : "Cab IR"}), resOpen = () => {}, hrOverloadAction = () => undefined;
  const run = new Function("S", "DEMO", "curPreset", "plist", "reply", "Pedal", "toast", "Log", "lookOf", "resOpen", "hrOverloadAction",
    i.music + i.say + "; return (async () => { await hrOverloadSay('CPU overload: TS9 oversampling turned off', null); await hrLeftOutSay(['ir']); })();");
  out.push(run(S, DEMO, curPreset, plist, reply, Pedal, toast, Log, lookOf, resOpen, hrOverloadAction).then(() => ({said, asked})));
}
Promise.all(out).then(all => console.log(JSON.stringify(all)));
"""
        answers = ["BTAUDIO phase=3 err=0 scan=0 name='HyperRig' playing=1 pkt=9 samples=9 vm=0",
                   "BTAUDIO phase=3 err=0 scan=0 name='HyperRig' playing=0 pkt=0 samples=0 vm=0",
                   'ERR unknown command', None, 'throws', 'away']
        got = node(source, {'music': text[start:end], 'say': say, 'answers': answers})
        music = 'Music is playing over Bluetooth, which takes some of the time for effects.'
        playing = got[0]
        self.assertEqual(playing['asked'], ['BTAUDIO', 'BTAUDIO'])
        self.assertEqual(playing['said'][0], ['CPU overload: TS9 oversampling turned off. ' + music, 'err', ''])
        self.assertEqual(playing['said'][1][0], 'Cab IR was left out: the pedal had no room for it. ' + music + ' Stop the music and load the preset again to have it whole.')
        self.assertEqual(playing['said'][1][1:], ['warn', 'LOWGAIN LEAD is not whole'])
        for answer, other in zip(answers[1:], got[1:]):
            self.assertEqual(other['said'][0], ['CPU overload: TS9 oversampling turned off.', 'err', ''], answer)
            self.assertEqual(other['said'][1][0], 'Cab IR was left out: the pedal had no room for it. Load the preset again when less is running, or take a block away.', answer)
        self.assertEqual(got[5]['asked'], [])               # a pedal that is away is not asked


if __name__ == '__main__':
    unittest.main()
