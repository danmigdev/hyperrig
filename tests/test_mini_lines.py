"""A Raspberry Pi's two lines in one editor (app/mini/product-lines.js): the other line's chain read from the service's look
(platform/rpi/tools/hr_service.c, "a line's chain at a glance"), and the files in the page. Needs only node; the look itself is tried
against the service in build/lift-notes/lines_try.py, not here."""
from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import build_mini_dev_editor as editor  # noqa: E402

LINES = (ROOT / 'app/mini/product-lines.js').read_text(encoding='utf-8')
PI = (ROOT / 'app/mini/product-pi.js').read_text(encoding='utf-8')
SERVICE = (ROOT / 'platform/rpi/tools/hr_service.c').read_text(encoding='utf-8')


def looks(answers):
    source = ('const i = JSON.parse(require("fs").readFileSync(0, "utf8"));'
              ' globalThis.document = { querySelector: () => null }; globalThis.setInterval = () => 0;'
              ' require("vm").runInThisContext(i.src); console.log(JSON.stringify(i.answers.map(a => hrLinesLook(a))));')
    done = subprocess.run(['node', '-e', source], input=json.dumps({'src': LINES, 'answers': answers}), capture_output=True, text=True,
                          encoding='utf-8', timeout=120)
    if done.returncode:
        raise RuntimeError(done.stderr)
    return json.loads(done.stdout)


class Instruments(unittest.TestCase):
    def run_js(self, source):
        run = subprocess.run(['node', '-e', 'const assert = require("node:assert/strict");' + source],
                             capture_output=True, text=True, encoding='utf-8', timeout=30)
        self.assertEqual(run.returncode, 0, run.stderr)

    def test_device_label_tracks_connection_not_last_choice(self):
        initial = next(new for old, new in editor.PRODUCT_PAGE if old.startswith('<span class="alpha">'))
        self.assertIn('></span>', initial)
        fn = next(new for old, new in editor.PRODUCT_PAGE if old == 'function connUi(on) {')
        self.run_js(fn + """
        }
        let DEMO = false, remembered = "pi";
        const el = {textContent:""}, document = {querySelector: () => el};
        const hrPiPlace = () => remembered, pedalName = () => "TANK-MINI";
        connUi(false); assert.equal(el.textContent, "");
        connUi(true); assert.equal(el.textContent, "RASPBERRY PI");
        connUi(false); assert.equal(el.textContent, "");
        remembered = ""; connUi(true); assert.equal(el.textContent, "TANK-MINI");
        connUi(false); assert.equal(el.textContent, "");
        DEMO = true; connUi(true); assert.equal(el.textContent, "");
        """)

    def test_independent_activation_and_display(self):
        self.run_js(PI[PI.index('  const sound = { is:'):PI.index('  /* the lines\' names:')] + """
        const document = {getElementById: () => null};
        sound.is = {lines: {count: 2, line: 1, out: "mix"}};
        assert.equal(hrPiSetupOk(), false);
        assert.equal(hrPiRouting().active, "both");
        const read = mode => applySetup(sound.is, setupParse("HRPI setup "+mode+" out=split input=left lines=2 g=-6,0 v=-2,1"));
        read("both");
        hrLinesView("voice");
        assert.equal(hrPiBothActive(), true);
        assert.equal(hrPiRouting().view, "voice");
        assert.deepEqual(hrPiRouting().levels, [{db: -6, mute: false}, {db: -2, mute: true}]);
        assert.equal(otherActive(), false);
        read("guitar");
        assert.equal(hrPiRouting().view, "guitar");
        assert.equal(hrPiBothActive(), false);
        read("voice"); assert.equal(otherActive(), true);
        sound.is.lines.line = 2;
        assert.equal(otherActive(), false);
        read("shared"); assert.equal(hrPiRouting().view, "guitar");
        assert.equal(otherActive(), true);
        assert.equal(setupParse("HRPI ERR invalid"), null);
        """)


class OnePreset(unittest.TestCase):
    def test_input_branches_and_preset_layout(self):
        ui = (ROOT / 'app/mini/product-ui.js').read_text(encoding='utf-8')
        copies = (ROOT / 'app/mini/product-copies.js').read_text(encoding='utf-8')
        # Exercise the editor's view and the actual copy planner without opening a device.
        source = """
        const assert = require("node:assert/strict");
        const PQ = ["P", "Q"];
        const S = {ampPresent: false, types: {boost: {id: 1}}};
        const ampIdx = segs => segs.findIndex(x => x.k === "amp");
        """ + ui[ui.index("function hrView("):ui.index("function hrMeet(")] + """
        const document = { readyState: "loading", addEventListener() {} };
        """ + copies.replace("const begin = () => {", "globalThis.plan = {CC, entries, layAll}; const begin = () => {") + """
        const { CC, entries, layAll } = plan;
        const amp = {k: "amp"}, fx = {k: "fx", id: 0};
        const split = {k: "grp", bank: "Q", ord: 0, A: [1], B: [2], mix: [1, -3], xo: 0, eq: 1};
        const serial = [amp, fx, split];
        for (let id = 0; id < 12; id++) CC.vids.set(id, {c: 0, it: {type: "boost"}});
        assert.equal(hrView(serial), serial); // cable
        globalThis.hrPiSplitInput = () => true;
        const view = hrView(serial);
        assert.equal(view[1].ord, -1);
        assert.deepEqual(view[1].A, []);
        assert.deepEqual(view[1].B, []);
        assert.deepEqual(view.slice(2), [fx, split]);
        assert.deepEqual(entries(view), entries(serial)); // no empty group written
        assert.deepEqual(hrView([split, amp, fx]), [amp, split, fx]); // hidden amp
        assert.deepEqual(hrView([split, amp, split]), [split, amp, split]);
        S.ampPresent = true;
        assert.equal(hrView([amp, split])[0].bank, "P");
        assert.deepEqual(hrView([split, amp]), [split, amp]);
        S.ampPresent = false;
        const pair = hrView([amp]);
        pair[1].B.push("new-amp");
        pair[1].A.push("new-amp");
        const amps = layAll(entries(pair));
        assert.equal(amps[0].amp, null);
        assert.deepEqual(amps[0].Q[0].items.map(x => x.lane), [1, 2]);
        assert.ok(amps[1].amp && amps[2].amp);
        const long = {...split, A: [0,1,2,3,4,5], B: [6,7,8,9,10,11]};
        const chain = layAll(entries([amp, long]));
        assert.deepEqual(chain.map(c => c.Q.length), [1, 6, 6]);
        globalThis.hrPiSplitInput = () => false;
        assert.equal(hrView(serial), serial);
        assert.deepEqual(serial, [amp, fx, split]);
        """
        done = subprocess.run(['node', '-'], input=source, capture_output=True, encoding='utf-8', timeout=10)
        self.assertEqual(done.returncode, 0, done.stderr)


class TwoLines(unittest.TestCase):
    def test_the_page_has_the_files_after_the_copies(self):
        self.assertIn('product-lines.js', editor.PRODUCT_FILES)
        self.assertIn('product-lines.css', editor.PRODUCT_FILES)
        news = [new for _, new in editor.PRODUCT_PAGE if 'product-lines.js' in new]
        self.assertEqual(len(news), 1)
        self.assertLess(news[0].index('product-copies.js'), news[0].index('product-lines.js'))
        self.assertTrue(LINES.lstrip().startswith('/*') and '(() => {' in LINES)

    def test_the_look_of_the_other_line(self):
        got = looks(["HRPI look 2 on=1 p=7 b=comp@0,eq@1,delay-@2,amp@amp pn='Vocal Plate'",
                     "HRPI look 1 on=1 p=0 b=gate@0,amp@amp,comp@1,(overdrive@300+amp-@399|chorus@201) pn=''",
                     "HRPI look 2 on=1 p=-1 b= pn=''",
                     "HRPI look 1 on=1 p=3 b=chorus@0,pitchpro@805,~ pn='it''s'",
                     "HRPI look 2 on=0", "HRPI look 2 on=1", "HRPI ERR look 1|2", "", None])
        self.assertEqual(got[0], {'line': 2, 'on': True, 'preset': 7, 'name': 'Vocal Plate', 'more': False, 'items': [
            {'type': 'comp', 'on': True, 'id': 0}, {'type': 'eq', 'on': True, 'id': 1}, {'type': 'delay', 'on': False, 'id': 2},
            {'type': 'amp', 'on': True, 'id': 'amp'}]})
        self.assertEqual(got[1]['items'][3], {'branches': [[{'type': 'overdrive', 'on': True, 'id': 300}, {'type': 'amp', 'on': False, 'id': 399}],
                                                           [{'type': 'chorus', 'on': True, 'id': 201}]]})
        self.assertEqual((got[2]['items'], got[2]['preset']), ([], -1), 'an empty chain')
        self.assertEqual((len(got[3]['items']), got[3]['more'], got[3]['name']), (2, True, "it''s"), 'more than fit, and a quote in a name')
        self.assertEqual(got[4], {'line': 2, 'on': False})
        self.assertEqual(got[5:], [None] * 4, 'what is not a look is none')

    def test_the_service_and_the_page_take_the_same_lines(self):
        for line in ('"look"', '"names"', '"name"'):
            self.assertIn('!strcmp(word, ' + line + ')', SERVICE)
        self.assertIn("/^HRPI (?:look [12]|names)$/", PI)
        self.assertIn("HRPI name [12] (?:-|[A-Za-z0-9._-](?:[A-Za-z0-9 ._-]{0,14}[A-Za-z0-9._-])?)$", PI)
        self.assertIn("const NAME_OK = /^[A-Za-z0-9._-](?:[A-Za-z0-9 ._-]{0,14}[A-Za-z0-9._-])?$/;", PI)
        self.assertIn('LINE_NAME = 17', SERVICE)

    def test_a_switch_of_lines_asks_before_unsaved_changes_are_left(self):
        other = PI[PI.index('async function otherLine(line, names = sound.names)'):PI.index('globalThis.hrPiOtherLine = otherLine;')]
        self.assertLess(other.index('edCount() > 0'), other.index('post("choose"'))
        self.assertIn('return false;', other[:other.index('post("choose"')])
        self.assertIn('await otherLine(lines.line)', PI)
        self.assertIn('hrPiOtherLine(L.line, L.names)', LINES)


if __name__ == '__main__':
    unittest.main()
