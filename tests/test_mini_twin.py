"""A Raspberry Pi's two lines, both live in the desktop program (app/mini/product-twin.js, app/desktop/main.js's twin): the files in
the page, what the program lets the second page do, and what goes from one page to the other. The rules themselves are tried in
app/desktop/test_rules.js, run here; both pages with a service of two lines in build/lift-notes/pi_trial23.py, not here."""
from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import build_mini_dev_editor as editor  # noqa: E402

TWIN = (ROOT / 'app/mini/product-twin.js').read_text(encoding='utf-8')
LINES = (ROOT / 'app/mini/product-lines.js').read_text(encoding='utf-8')
PI = (ROOT / 'app/mini/product-pi.js').read_text(encoding='utf-8')
MAIN = (ROOT / 'app/desktop/main.js').read_text(encoding='utf-8')


def part(text, start, end):
    return text[text.index(start):text.index(end, text.index(start))]


class BothLinesLive(unittest.TestCase):
    def test_the_page_has_the_files_after_the_lines(self):
        for name in ('product-twin.js', 'product-twin.css'):
            self.assertIn(name, editor.PRODUCT_FILES)
        news = [new for _, new in editor.PRODUCT_PAGE if 'product-twin.js' in new]
        self.assertEqual(len(news), 1)
        self.assertLess(news[0].index('product-lines.js'), news[0].index('product-twin.js'))
        self.assertEqual(len([new for _, new in editor.PRODUCT_PAGE if 'product-twin.css' in new]), 1)

    def test_only_the_desktop_program_has_it(self):
        # the app (https://localhost) and a browser have no program to ask: the script ends at once
        self.assertIn('location.protocol !== "hyperrig:") return;', TWIN[:TWIN.index('const SEND_MS')])

    def test_the_second_page_is_a_sandboxed_editor_of_its_own(self):
        make = part(MAIN, 'function twinMake(place) {', '\nasync function twinAnswer(')
        self.assertIn('partition: TWIN_PLACE', make)
        for word in ('sandbox: true', 'contextIsolation: true', 'nodeIntegration: false', 'webviewTag: false', 'devTools: false'):
            self.assertIn(word, make)
        self.assertIn('const TWIN_PLACE = "persist:hyperrig-twin";', MAIN)
        self.assertIn('if (rules.isEditor(url)) return;', make)       # it goes nowhere but the editor's page
        pi = part(MAIN, 'async function piAnswer(what, request, ctx) {', '\n}\n')
        self.assertIn('if (ctx.twin && /^(?:choose|forget|find|install)$/.test(what)) return new Response("", { status: 404 });', pi)
        self.assertIn('if (ctx.twin && name && name.startsWith("installer/")) return new Response("", { status: 404 });', MAIN)
        self.assertIn('ses.protocol.handle(rules.SCHEME, request => answer(request, ctx));', MAIN)

    def test_what_goes_between_the_pages_is_checked_first(self):
        answer = part(MAIN, 'async function twinAnswer(', '\nasync function answer(')
        self.assertIn('const sent = rules.twinChain(await request.text());', answer)
        self.assertIn('hrTwinTake(${JSON.stringify(sent)})', answer)
        self.assertIn('hrTwinPick(${JSON.stringify(rules.twinPick(said.id))})', answer)
        self.assertIn('rules.otherLine(chosen.place, said.line)', answer)
        self.assertEqual(answer.count('executeJavaScript('), 2)
        # and the chain that comes is drawn without what could act: handlers, ids, scripts, frames
        clean = part(TWIN, 'function clean(root) {', '\n  }\n')
        for word in ('script, iframe, object, embed, link, style, template', 'QUIET.test(a.name)', 'a.name === "id"', 'javascript:'):
            self.assertIn(word, clean)
        self.assertIn('const QUIET = /^on/i;', TWIN)
        self.assertIn('T.host.attachShadow({ mode: "open" })', TWIN)

    def test_the_switches_go_to_the_other_page_when_there_is_one(self):
        go = part(LINES, 'async function go(id) {', '\n  }\n')
        self.assertLess(go.index('hrTwinGo(id)'), go.index('hrPiOtherLine'))
        self.assertIn('(typeof hrTwinLive === "function" && hrTwinLive())', LINES)
        self.assertIn('if (!(typeof hrTwinGo === "function" && hrTwinGo(null))) await otherLine(lines.line);', PI)
        self.assertIn('globalThis.hrLinesNow = () =>', LINES)

    def test_the_page_out_of_view_keeps_its_line_and_the_desktop_layout(self):
        self.assertIn('pageHidden = live;', TWIN)
        self.assertIn('Object.defineProperty(PHQ, "matches", { configurable: true, get: () => false })', TWIN)
        self.assertIn('if (T.mode === "twin") { keepLive(); keepDesk(); }', TWIN)
        self.assertIn('x: twin.shown ? 0 : width + 64', MAIN)
        self.assertIn('backgroundThrottling: false', part(MAIN, 'function twinMake(place) {', '\nasync function twinAnswer('))

    def test_the_rules(self):
        done = subprocess.run(['node', 'app/desktop/test_rules.js'], cwd=ROOT, capture_output=True, text=True, timeout=120)
        self.assertEqual(done.returncode, 0, done.stderr)


if __name__ == '__main__':
    unittest.main()
