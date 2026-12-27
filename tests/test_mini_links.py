"""Exercise the editor's two-way links with an in-memory Pi service and no connected device."""
import subprocess
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
LINKS = (ROOT / 'app/mini/product-links.js').read_text(encoding='utf-8')


class InstrumentLinks(unittest.TestCase):
    def run_js(self, checks):
        source = """
        const assert = require("node:assert/strict");
        const S = {connected: true, types: {
          reverb: {params: [{idx: 0, name: "mix", min: 0, max: 100, def: 50}]},
          amp: {params: [{idx: 0, name: "capture"}, {idx: 1, name: "volume", min: -240, max: 120}]},
          cab: {params: [{idx: 1, name: "ir_slot"}]}
        }};
        const Pedal = {gen: 2};
        const plabel = name => ({lab: name});
        const lookOf = name => ({name});
        const fmtVal = v => String(v);
        let dual = true, line = 1, tick, dirty = 0, saved = 0, refreshed = 0;
        const hrPiPlace = () => "test", hrPiActions = () => true, hrPiBothActive = () => dual;
        const hrLinesNow = () => ({place:"test", lines:2, line, names:["Guitar", "Voice"]});
        const setInterval = fn => { tick = fn; };
        function edCount() { return dirty; }
        function renderSaveBar() {}
        function edMark() { dirty = 1; renderSaveBar(); }
        function saveSnap() { ++saved; }
        function refreshFromPedal() { ++refreshed; }
        """ + LINKS.replace('globalThis.hrLinksOpen = open;', '''
        globalThis.hrLinksOpen = open;
        globalThis.links = { names, targetOf, linkOf, wire, recentOf, choices, problem, connection, ask };
        ''') + """
        (async () => {
        """ + checks + """
        })().catch(e => { console.error(e); process.exitCode = 1; });
        """
        done = subprocess.run(['node', '-'], input=source, text=True, capture_output=True, encoding='utf-8', timeout=20)
        self.assertEqual(done.returncode, 0, done.stderr)

    def test_scenes_slots_and_block_parameters(self):
        self.run_js("""
        const { names, targetOf, linkOf, wire, choices, problem } = links;
        assert.equal(names("0:First;29:Big: room", 30).get(29), "Big: room");
        assert.equal(names("-", 30).size, 0);
        const target = targetOf("active=0 scenes=10000001 b=amp,reverb,cab n=0:Intro;7:Outro");
        assert.deepEqual(target.scenes, [0,7]);
        assert.equal(target.names.get(7), "Outro");
        const settings = "29 7 1 0:amp:1:-200 1:reverb:-1:0 1:reverb:0:96";
        assert.equal(wire(linkOf(settings)), settings);
        assert.equal(wire(linkOf("-")), "-");
        assert.equal(problem(linkOf(settings), target), "");
        assert.equal(problem(linkOf("1 -1 0"), target), "");
        assert.equal(problem(linkOf("1 0 1"), target), "");
        assert.deepEqual(choices("amp").map(x => x.idx), [-1,1]);
        assert.deepEqual(choices("cab").map(x => x.idx), [-1]);
        for (const bad of ["1 1 0", "1 -1 1", "1 0 0 2:reverb:0:50", "1 0 0 1:reverb:0:101",
                           "1 0 0 1:reverb:0:40 1:reverb:0:60", "1 0 0 1:reverb:1:0"])
          assert.ok(problem(linkOf(bad), target), bad);
        for (const bad of ["30 -1 0", "1 8 0", "1 -1 2", "1 -1 0 204:cab:-1:1", "1 -1 0 2:cab:-1:2",
                           "1 -1 0 0:amp:1:-32769", "1 1 1 0:amp:7:5", "1 1 1" + " 0:amp:1:10".repeat(9)])
          assert.throws(() => linkOf(bad));
        """)

    def test_service_replies_belong_to_the_connected_instrument(self):
        self.run_js("""
        globalThis.hrPiService = async request => request + " -";
        const ctx = links.connection();
        assert.equal(await links.ask(ctx, "action 1 2 -1"), "-");
        globalThis.hrPiService = async () => "HRPI action 2 2 -1 -";
        await assert.rejects(links.ask(ctx, "action 1 2 -1"));
        globalThis.hrPiService = async request => { line = 2; return request + " -"; };
        await assert.rejects(links.ask(ctx, "action 1 2 -1"));
        const other = links.connection();
        assert.equal(await links.ask(other, "action 2 2 -1"), "-");
        ++Pedal.gen;
        await assert.rejects(links.ask(other, "action 2 2 -1"));
        """)

    def test_edit_scene_and_preset_links_in_both_directions(self):
        self.run_js("""
        globalThis.curPreset = 2;
        globalThis.plist = [[2, "Brit <lite>"]];
        S.snaps = [1,0,0,0,0,0,0,1];
        S.snapNames = ["Start", "", "", "", "", "", "", "Outro"];
        const byName = new Map(), commands = [];
        let dialog;
        globalThis.document = {
          body: { append(node) { dialog = node; } },
          querySelector: () => dialog,
          createElement: tag => ({
            dataset: {}, classList: {toggle() {}},
            setAttribute(key, name) { if (key === "aria-label") byName.set(name, this); },
            append(...items) { if (tag === "button") byName.set(items[0], this); },
            replaceChildren() {}, showModal() { this.open = true; }, close() {this.open = false;},
            remove() { dialog = null; }
          })
        };
        const choose = (name, value) => byName.get(name).onchange({target: {value}});
        const ready = () => new Promise(resolve => setImmediate(resolve));
        globalThis.hrPiService = async request => {
          commands.push(request);
          const parts = request.split(" ");
          switch (parts[1]) {
            case "slots": return request + " 1:Bright;4:Cathedral <a>";
            case "actions": return request + " 100000000";
            case "action": return parts.length > 5 ? request : request + (parts[4] === "-1" ? " 4 0 0" : " -");
            case "target": return request + " active=0 scenes=10000001 b=amp,reverb n=0:Intro;7:Outro";
            case "look": return request + " on=1 p=1 b=amp@1 pn='Bright'";
          }
          throw Error(request);
        };
        hrLinksButton().onclick();
        await ready();
        choose("When I select", 7);
        await ready();
        choose("Destination preset", 4);
        await ready();
        choose("Destination scene", 7);
        byName.get("+ Add action").onclick();
        choose("Block for action 1", 1);
        choose("Setting for action 1", 0);
        await byName.get("Save link").onclick();
        assert.equal(commands.at(-1), "HRPI action 1 2 7 4 7 0 1:reverb:0:50");
        assert.equal(dialog, null);
        line = 2;
        hrLinksOpen(2);
        await ready();
        assert.equal(byName.get("Remove link").hidden, false);
        await byName.get("Remove link").onclick();
        assert.equal(commands.at(-1), "HRPI action 2 2 -1 -");
        assert.equal(dialog, null);
        """)

    def test_edits_made_in_solo_mode_are_protected_before_both_inputs_resume(self):
        self.run_js("""
        const commands = [];
        globalThis.hrPiService = async request => { commands.push(request); return request; };
        dual = false;
        dirty = 1;
        renderSaveBar();
        await tick();
        await tick();
        assert.deepEqual(commands, ["HRPI protect 1 1"]);
        dirty = 0;
        renderSaveBar();
        await tick();
        assert.deepEqual(commands, ["HRPI protect 1 1", "HRPI protect 1 0"]);
        """)

    def test_live_changes_dirty_protection_and_no_single_instrument_poll(self):
        self.run_js("""
        const commands = [];
        globalThis.curPreset = 3;
        const chain = {before(node) { this.live = node; }};
        globalThis.document = {
          getElementById: () => chain,
          createElement: () => ({append(...nodes) { this.children = nodes; }, setAttribute() {}, remove() { this.removed = true; }})
        };
        let recent = "seq=1 status=ok from=2.3 p=3 s=-1 loaded=1 count=1 0:reverb:0:16";
        globalThis.hrPiService = async request => {
          commands.push(request);
          if (request.startsWith("HRPI protect")) return request;
          if (request === "HRPI keep 1") recent = "seq=2 status=kept from=2.3 p=3 s=-1 loaded=0 count=0";
          return "HRPI recent 1 " + recent;
        };
        dual = false;
        await tick();
        assert.equal(commands.length, 0);
        dual = true;
        await tick();
        await tick();
        assert.equal(refreshed, 1);
        assert.equal(chain.live.hidden, false);
        assert.match(chain.live.children[0].textContent, /Voice.*reverb.*16/);
        await saveSnap();
        assert.equal(saved, 0);
        await hrLinksSettle("keep");
        assert.ok(chain.live.hidden);
        assert.equal(dirty, 1);
        await saveSnap();
        assert.equal(saved, 1);
        await tick();
        dirty = 0;
        renderSaveBar();
        assert.deepEqual(commands.filter(c => c.startsWith("HRPI protect")),
                         ["HRPI protect 1 0","HRPI protect 1 1","HRPI protect 1 0"]);
        recent = "seq=3 status=ok from=4.5 p=3 s=-1 loaded=0 count=1 0:reverb:0:90";
        await tick();
        recent = "seq=4 status=ok from=4.6 p=3 s=-1 loaded=0 count=1 0:reverb:0:70";
        await hrLinksSettle("clear");
        assert.ok(!commands.includes("HRPI clear 1"));
        assert.match(chain.live.children[0].textContent, /70/);
        const overrides = chain.live;
        globalThis.setTimeout = () => 1;
        recent = "seq=5 status=dirty from=2.2 p=3 s=-1 loaded=0 count=1 0:reverb:0:70";
        await tick();
        assert.match(chain.live.children[0], /Unsaved/);
        assert.equal(overrides.hidden, false);
        S.connected = false;
        await tick();
        assert.ok(chain.live.removed);
        assert.ok(overrides.hidden);
        """)
