"""The pictures and the short animations of the guide (docs/guide/images), made with the editor itself and a simulated pedal.

As tools/make_screenshots.py makes the README's picture: the desktop program (--program) runs outside the screens with the simulated
pedal of tools/check_mini_dev_editor.py, which has three presets with names, scenes and a chain; without --program the editor of the
bundle runs in the installed browser. Each picture is one view of it, cut to the part that matters; an animation is a few such
pictures in a row, as a GIF, with its first picture beside it as a still one. The installer's pictures are those that
tools/check_desktop_installer.py takes (--installer, the folder of that check).

Offline: no device is opened, and the program asks no service for anything. The pictures are of the program and of a simulated
pedal, not of a pedal, and nothing here is a test of hardware or of sound. Needs Pillow and websocket-client.

Usage, from the repository root:
    python -B tools/make_guide_pictures.py --bundle build/NN-editor --program build/NN-program --installer build/CHECK-NN --output build/guide-pictures-NN
    python -B tools/make_guide_pictures.py --bundle build/NN-editor --output build/guide-pictures-NN --only stage,guitars
The pictures are in OUTPUT/images, with OUTPUT/images/pictures.json, which says what each was made from; they go to
docs/guide/images by hand, after a look.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import sys
import time
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
check = readme = None                   # the page's check and the README's picture tool: loaded when a page is opened (driver())

VIEW = (1280, 800)                      # the window of the editor in the pictures
SMALL = (1120, 720)                     # a smaller one for the animations of the whole window, so that their letters stay readable
STAGE = (1180, 760)                     # the stage view, as on a tablet across
UPRIGHT = (600, 900)                    # and upright
ANIMATION_WIDTH = 900                   # an animation is at most this wide
ANIMATION_COLOURS = 64
ANIMATION_BYTES = 300_000               # and at most this heavy: the guide is to stay light
FRAME_MS = 1800
BOARD = ['#bhead', '.board']            # the preset's name, its scenes, the line of the saving and the chain
PANEL = '#settings .dbox'               # the settings
QUIET = 'S.connected && !refreshing && !txn && !saveRun && !Pedal.busy'            # as tools/make_screenshots.py waits
TOASTS = 'document.querySelectorAll(".toast, .toasts > *, #toasts > *")'
GUITARS = [('Strat', 0), ('Les Paul', 0), ('Tele', 0), ('Piezo', 100)]            # a name and a low cut in Hz
INSTALLER = [('1-search.png', 'install-search'), ('2-ready.png', 'install-ready'), ('3-question.png', 'install-question'),
             ('4-work.png', 'install-work'), ('5-done.png', 'install-done')]


def require(ok, message):
    if not ok:
        raise ValueError(message)


def driver():
    """The simulated pedal and the driver of the page, which need websocket-client: what makes the pictures out of the raw ones
    (still, animation, finish) needs Pillow alone, and is tried without them."""
    global check, readme
    if check is None:
        sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
        import check_mini_dev_editor
        import make_screenshots
        check, readme = check_mini_dev_editor, make_screenshots


class Shots:
    def __init__(self, page, output):
        self.page, self.cdp, self.raw = page, page.cdp, output / 'raw'
        self.raw.mkdir()
        self.pictures, self.animations, self.failed = [], {}, {}

    # -- what every picture needs --------------------------------------------------------------------------------------------
    def js(self, expression):
        return self.cdp.evaluate(expression)

    def wait(self, expression, what, seconds=20):
        self.page.wait(expression, what, seconds)

    def quiet(self, what='a quiet page'):
        self.wait(QUIET, what, 30)

    def size(self, width=VIEW[0], height=VIEW[1]):
        self.cdp.call('Emulation.setDeviceMetricsOverride', {'width': width, 'height': height, 'deviceScaleFactor': 1, 'mobile': False})
        time.sleep(0.5)

    def clean(self):
        self.js(TOASTS + '.forEach(e => e.remove())')

    def press(self, text, within='.mdlg button'):
        check.button(self.page, text, within)

    def shot(self, name, selector=None, pad=10, frame_of=None):
        """A picture of the window, or of the part that the selectors name (one, or several: what holds them all) with a little around it."""
        time.sleep(0.6)
        params = {'format': 'png', 'captureBeyondViewport': False}
        if selector:
            box = self.js('(() => { const all = %s.map(s => document.querySelector(s)).filter(e => e && e.getClientRects().length).map(e => e.getBoundingClientRect()); '
                          'if (!all.length) return null; const x = Math.min(...all.map(r => r.left)), y = Math.min(...all.map(r => r.top)); '
                          'return [x, y, Math.max(...all.map(r => r.right)) - x, Math.max(...all.map(r => r.bottom)) - y, innerWidth, innerHeight]; })()'
                          % json.dumps([selector] if isinstance(selector, str) else list(selector)))
            require(box and box[2] > 0 and box[3] > 0, f'{name}: nothing to see at {selector}')
            x, y = max(0, box[0] - pad), max(0, box[1] - pad)
            params['clip'] = {'x': x, 'y': y, 'width': min(box[4], box[0] + box[2] + pad) - x, 'height': min(box[5], box[1] + box[3] + pad) - y, 'scale': 1}
        data = base64.b64decode(self.cdp.call('Page.captureScreenshot', params)['data'])
        (self.raw / f'{name}.png').write_bytes(data)
        if frame_of:
            self.animations.setdefault(frame_of, []).append(name)
        elif name not in self.pictures:                               # a picture taken again takes the place of the first
            self.pictures.append(name)

    def frame(self, animation, selector=None, pad=10):
        self.shot(f'{animation}-frame-{len(self.animations.get(animation, [])) + 1}', selector, pad, frame_of=animation)

    # -- the views -----------------------------------------------------------------------------------------------------------
    def settings(self, category):
        self.quiet()
        if not self.js('document.getElementById("settings").classList.contains("on")'):
            self.js('document.getElementById("setBtn").click()')
        self.wait('document.getElementById("settings").classList.contains("on")', 'the settings')
        check.settings_category(self.page, category)
        time.sleep(0.5)

    def settings_close(self):
        if self.js('document.getElementById("settings").classList.contains("on")'):
            self.js('document.getElementById("setX").click()')
            time.sleep(0.4)
            if self.js('!!document.querySelector(".mdlg")'):                       # unsaved changes: they are not kept
                self.js('[...document.querySelectorAll(".mdlg button")].find(e => /don.t save/i.test(e.innerText))?.click()')
            self.wait('!document.getElementById("settings").classList.contains("on")', 'the settings closed')

    def home(self):
        """The editor as it is after it connected: the first preset, its first scene, nothing open."""
        self.js('document.querySelector(".ccall .tskip")?.click()')
        for _ in range(3):                                            # a question that a view left open: nothing of it is kept
            if not self.js('!!document.querySelector(".mdlg")'):
                break
            self.js('[...document.querySelectorAll(".mdlg button")].find(e => /don.t save|discard|cancel|close/i.test(e.innerText))?.click()')
            time.sleep(0.6)
        self.js('document.dispatchEvent(new KeyboardEvent("keydown", {key: "Escape", bubbles: true}))')
        self.settings_close()
        if self.js('typeof gdDirty !== "undefined" && !!gdDirty'):    # settings a view changed and did not keep: back to what is saved
            self.js('document.getElementById("setBtn").click()')
            self.wait('document.getElementById("settings").classList.contains("on")', 'the settings')
            self.settings_close()
        self.js('if (document.getElementById("fsm").classList.contains("on")) fsClose()')
        self.js('if (document.getElementById("lib").classList.contains("on")) closeLib()')
        self.js('if (typeof stOpen !== "undefined" && stOpen) stageClose()')
        self.quiet()
        if self.js('curPreset !== 0 || edCount() > 0'):
            self.js('void loadPreset(0)')
            time.sleep(0.5)
            if self.js('!!document.querySelector(".mdlg")'):
                self.js('[...document.querySelectorAll(".mdlg button")].find(e => /discard|don.t save/i.test(e.innerText))?.click()')
            self.wait('curPreset === 0 && ' + QUIET, 'the first preset', 30)
        if self.js('S.snap !== 0'):
            self.cdp.click('#snaps .snap[data-snap="0"]')
            self.wait('S.snap === 0 && ' + QUIET, 'the first scene')
        self.size()
        self.clean()

    def editor(self):
        delay = self.js('(() => { const e = [...document.querySelectorAll("[data-id]")].find(x => /delay/i.test(x.innerText || "")); '
                        'return e ? e.getAttribute("data-id") : null; })()')
        require(delay is not None, 'no delay block on the page')
        self.cdp.click(f'[data-id="{delay}"]')
        self.quiet()
        self.clean()
        self.shot('editor')
        self.shot('chain', BOARD)

    def chain(self):
        self.cdp.click('[data-id="amp"]')
        self.quiet()
        self.shot('amp', '.mainc', 0)
        self.js('document.querySelector("#chain .add").click()')
        time.sleep(0.6)
        self.shot('chain-add', '.mainc', 0)
        self.js('document.dispatchEvent(new KeyboardEvent("keydown", {key: "Escape", bubbles: true}))')

    def room(self):
        """How much of the pedal's time and memory is left, as the two numbers at the top open."""
        for button, opened, name in (('cpuBtn', 'cpuPop', 'room-cpu'), ('memBtn', 'memPop', 'room-memory')):
            self.js(f'document.getElementById("{button}").click()')
            self.wait(f'!document.getElementById("{opened}").hidden', name)
            self.shot(name, ['#meters', '#cpuRes', '#memRes', '#' + opened], 12)
            self.js(f'document.getElementById("{button}").click()')
            time.sleep(0.3)

    def first_preset(self):
        """From a new, empty preset to one that is saved: the first-run path of the guide, as an animation."""
        self.size(*SMALL)
        self.js('document.getElementById("pNew").click()')
        try:
            self.wait('curPreset < 0 || /new preset/i.test(document.querySelector(".mdlg")?.innerText || "")', 'a new preset, or the question before it')
        except ValueError:
            raise ValueError('no new preset: ' + json.dumps(self.js('[curPreset, typeof trial === "undefined" ? null : trial, typeof starting === "undefined" ? null : starting, '
                                                                    '[...' + TOASTS + '].map(e => e.innerText), document.querySelector(".mdlg")?.innerText || ""]'))) from None
        if self.js('!!document.querySelector(".mdlg")'):
            self.press('Start new')
        self.wait('curPreset < 0 && S.chain.P.length + S.chain.Q.length === 0 && !document.querySelector(".mdlg") && ' + QUIET, 'a new preset', 20)
        self.clean()
        self.frame('first-preset-steps')
        self.js('document.querySelector("#chain .add").click()')
        time.sleep(0.6)
        self.frame('first-preset-steps')
        self.js('document.dispatchEvent(new KeyboardEvent("keydown", {key: "Escape", bubbles: true}))')
        for kind in ('comp', 'delay', 'spring'):
            self.js(f'void addFx("{kind}")')
            self.wait(f'[...S.chain.P, ...S.chain.Q].some(b => b.type === "{kind}") && ' + QUIET, f'the block {kind}', 20)
        self.clean()
        self.frame('first-preset-steps')
        self.cdp.click('#saveGo')
        self.wait('!!document.querySelector(".mdlg")', 'where to save')
        time.sleep(0.4)
        self.frame('first-preset-steps')
        self.shot('save-to', '.mdlg', 14)
        self.js('document.dispatchEvent(new KeyboardEvent("keydown", {key: "Escape", bubbles: true})); '
                '[...document.querySelectorAll(".mdlg button")].find(e => /cancel/i.test(e.innerText))?.click()')
        self.wait('!document.querySelector(".mdlg")', 'the question closed')
        self.js('S.pendName = "My first"; void savePreset(3)')
        self.wait('curPreset === 3 && edCount() === 0 && ' + QUIET, 'the preset saved in 2A', 30)
        self.clean()
        self.frame('first-preset-steps')
        self.size()
        self.shot('first-preset-saved', BOARD)

    def scenes(self):
        self.frame('scenes-steps', BOARD)
        self.cdp.click('#snaps .snap[data-snap="1"]')
        self.wait('S.snap === 1 && ' + QUIET, 'the second scene')
        self.frame('scenes-steps', BOARD)
        self.js('void toggle([...S.chain.Q].find(b => b.type === "delay").id)')
        self.wait('edCount() > 0 && ' + QUIET, 'a block switched off in this scene')
        self.clean()
        self.frame('scenes-steps', BOARD)
        self.shot('scenes-changed', BOARD)
        self.cdp.click('#saveDiscard')
        self.wait('!!document.querySelector(".mdlg")', 'the question')
        self.press('Discard')
        self.wait('edCount() === 0 && ' + QUIET, 'the change discarded')

    def footswitches(self):
        self.size(VIEW[0], 920)
        self.js('localStorage.removeItem("hyperrig.footswitches"); void fsOpen()')
        self.wait('document.getElementById("fsm").classList.contains("on") && !!document.querySelector("#fsQuick .fseg button")', "the footswitches' window")
        choose = lambda label: self.js(f'[...document.querySelectorAll("#fsQuick .fseg button")].find(e => e.innerText === {json.dumps(label)}).click()')
        answer = lambda: self.js('[...document.querySelectorAll(".mdlg button")].find(e => !/cancel/i.test(e.innerText))?.click()')
        for label in ('Presets', 'Stomp', 'Scenes', 'Custom'):
            if self.js('document.querySelector("#fsQuick .fseg button.on")?.innerText') != label:
                choose(label)
                time.sleep(0.6)
                if self.js('!!document.querySelector(".mdlg")'):
                    answer()
                self.wait(f'document.querySelector("#fsQuick .fseg button.on")?.innerText === {json.dumps(label)} && !document.querySelector(".mdlg") && ' + QUIET, label, 20)
            self.clean()
            self.frame('footswitches-steps', '#fsm .box')
            self.shot('footswitches-' + label.lower(), '#fsm .box')
        choose('Presets')
        time.sleep(0.6)
        if self.js('!!document.querySelector(".mdlg")'):
            answer()
        self.wait('document.querySelector("#fsQuick .fseg button.on")?.innerText === "Presets" && ' + QUIET, 'Presets again', 20)
        self.js('fsClose()')
        time.sleep(0.5)
        if self.js('!!document.querySelector(".mdlg")'):
            self.js('[...document.querySelectorAll(".mdlg button")].find(e => /don.t save|discard/i.test(e.innerText))?.click()')
        self.wait('!document.getElementById("fsm").classList.contains("on")', "the footswitches' window closed")

    def pairs(self):
        """Two switches together, in Custom, with the bank steps that the pairs alone have: A+B the bank before, B+C the next, as
        tools/check_mini_dev_editor.py chooses them (the firmware's kinds 23 and 22)."""
        self.size(VIEW[0], 1040)
        self.js('localStorage.removeItem("hyperrig.footswitches"); void fsOpen()')
        self.wait('document.getElementById("fsm").classList.contains("on") && !!document.querySelector("#fsQuick .fseg button")', "the footswitches' window")
        choose = lambda label: self.js(f'[...document.querySelectorAll("#fsQuick .fseg button")].find(e => e.innerText === {json.dumps(label)}).click()')
        pick = lambda ident, value: self.js(f'(() => {{ const s = document.getElementById("{ident}"); s.value = "{value}"; s.onchange(); }})()')
        choose('Stomp')
        self.wait('__pedal.layout === "custom" && !!document.getElementById("fsA00") && ' + QUIET, 'Stomp', 20)
        pick('fsA00', 3)                                              # a tap of A is the next preset: the switches are Custom now
        self.wait('!!document.getElementById("hrPair0") && ' + QUIET, 'Custom, with its pairs', 20)
        for ident, value, pairs in (('hrPair0', 23, '1700ff' + '00' * 9), ('hrPair2', 22, '1700ff' + '000000' + '1600ff' + '000000'),
                                    ('hrPair3', 9, '1700ff' + '000000' + '1600ff' + '0900ff')):
            pick(ident, value)
            self.wait(f'__pedal.pairs === "{pairs}" && ' + QUIET, f'the pair {ident}', 20)
        self.clean()
        self.js('document.getElementById("hrPairs").scrollIntoView({block: "center"})')
        self.shot('footswitches-pairs', '#hrPairs', 14)
        for ident in ('hrPair0', 'hrPair2', 'hrPair3'):               # as it was: no pair, and Presets
            pick(ident, 0)
            time.sleep(0.5)
            self.quiet()
        choose('Presets')
        time.sleep(0.6)
        if self.js('!!document.querySelector(".mdlg")'):
            self.js('[...document.querySelectorAll(".mdlg button")].find(e => !/cancel/i.test(e.innerText))?.click()')
        self.wait('document.querySelector("#fsQuick .fseg button.on")?.innerText === "Presets" && ' + QUIET, 'Presets again', 20)
        self.js('fsClose()')
        time.sleep(0.5)
        if self.js('!!document.querySelector(".mdlg")'):
            self.js('[...document.querySelectorAll(".mdlg button")].find(e => /don.t save|discard/i.test(e.innerText))?.click()')
        self.wait('!document.getElementById("fsm").classList.contains("on")', "the footswitches' window closed")

    def connections(self):
        """Settings, Connections: USB audio, and whether the pedal starts with Bluetooth. The simulated pedal answers for Bluetooth
        (HRFEAT). It has no USB audio, so that section is drawn from an answer of a pedal that has it, put in its place without
        a command sent, as tools/check_mini_dev_editor.py does (settings_navigation)."""
        self.js('__pedal.features = {want: 0, now: 0, can: 3}; HR_BTS.is = null')
        self.settings('connections')
        self.wait('!!HR_BTS.is && ' + QUIET, 'what the pedal starts with, read with the settings', 15)
        shown = ('document.querySelector(".hrsettings-empty").hidden && !!document.getElementById("hrUac").getClientRects().length && '
                 '!!document.getElementById("hrBtStart").getClientRects().length')
        for _ in range(3):                                            # a reading of the settings that comes late takes the section away again
            self.js('HR_UAC.is = hrUacParse(["UAC 0 0 0 0 0 0 0 0 0 0"]); hrUacShow()')
            self.wait(shown, 'USB audio and Bluetooth in the connections')
            self.clean()
            self.js('document.querySelector("#settings .dbox").scrollTop = 0')
            self.shot('connections', PANEL, 0)
            if self.js(shown):
                break
        require(self.js(shown), 'the connections did not stay as they were drawn')
        self.js('[...document.querySelectorAll("#hrBtStart [data-hrbts]")].find(b => b.dataset.hrbts === "off").click()')
        self.wait('/Start the pedal without Bluetooth/i.test((document.querySelector(".mdlg h2") || {}).textContent || "")', 'the question before Bluetooth is left out')
        self.shot('bluetooth-start-question', '.mdlg', 14)
        self.press('Cancel')
        self.wait('!document.querySelector(".mdlg")', 'the question closed')
        self.js('HR_UAC.is = null; hrUacShow()')

    def midi(self):
        self.settings('controls')
        self.wait('!!hrMidi.is && !document.getElementById("hrMidiMap").disabled', 'the MIDI settings', 15)
        self.js('document.getElementById("hrMidi").scrollIntoView()')
        self.shot('midi-settings', PANEL, 0)
        self.js('document.getElementById("hrMidiMap").click()')
        self.wait('/What the messages do/i.test(document.querySelector(".mdlg h2")?.textContent || "")', 'what the messages do')
        self.shot('midi-map', '.mdlg', 14)
        self.press('Cancel')
        self.wait('!document.querySelector(".mdlg")', 'the map closed')
        self.js('document.getElementById("hrMidiOwn").click()')
        self.wait('!!document.querySelector(".mdlg")', 'your own messages')
        self.js('[...document.querySelectorAll(".mdlg button")].find(e => /another message/i.test(e.innerText))?.click()')
        time.sleep(0.6)
        self.shot('midi-own', '.mdlg', 14)
        # Learn: the entry listens, a message comes, and the entry has it. The simulated pedal says which message came last, as
        # tools/check_mini_dev_editor.py has it say: controller 70 on channel 6. No controller is played here.
        row = 'document.querySelector(".mdlg .hrmown:not([hidden])")'
        self.js('(() => { const act = [...%s.querySelectorAll("select")].find(s => [...s.options].some(o => o.textContent === "Tuner")); act.value = "9"; act.onchange(); })()' % row)
        time.sleep(0.4)
        self.frame('midi-learn-steps', '.mdlg', 14)
        asked = self.js('__pedal.sent.filter(c => c === "MAP last").length')
        self.js('[...%s.querySelectorAll("button")].find(b => b.textContent === "Learn").click()' % row)
        self.wait('/Press it/.test(%s?.innerText || "")' % row, 'the entry listens', 10)
        self.frame('midi-learn-steps', '.mdlg', 14)
        self.wait(f'__pedal.sent.filter(c => c === "MAP last").length >= {asked + 2}', 'the editor asks what came', 15)
        self.js('__pedal.mapLast = ["b5", "46", "09", 1]')
        self.wait('/Learn/.test(%s?.innerText || "")' % row, 'the message learnt', 15)
        time.sleep(0.4)
        self.frame('midi-learn-steps', '.mdlg', 14)
        self.js('[...document.querySelectorAll(".mdlg button")].find(e => /cancel|close/i.test(e.innerText))?.click()')
        self.wait('!document.querySelector(".mdlg")', 'your own messages closed')

    def settings_views(self):
        for category, name in (('sound', 'settings-sound'), ('presets', 'settings-presets'), ('app', 'settings-app')):
            self.settings(category)
            self.js('document.querySelector("#settings .dbox").scrollTop = 0')
            self.shot(name, PANEL, 0)

    def processor_speed(self):
        clock = '__pedal.clock'
        self.js(f'{clock}.mhz = 360; {clock}.steps = ["ok", "untested", "untested", "untested"]; {clock}.test = [396, "ok", "ok", "ok"]; HR_CLOCK.is = null')
        self.settings('maintenance')
        self.wait('!!HR_CLOCK.is', 'the speed read with the settings', 15)
        self.clean()
        self.shot('processor-speed', PANEL, 0)
        self.frame('processor-speed-steps', PANEL, 0)
        self.js('document.getElementById("hrClockTest").click()')
        self.wait('/Test this pedal/i.test(document.querySelector(".mdlg h2")?.textContent || "")', 'the question')
        self.shot('processor-speed-question', '.mdlg', 14)
        self.press('Test')
        self.wait('__pedal.sent.includes("CLKTEST 15") && HR_CLOCK.asked === "test" && !document.querySelector(".mdlg")', 'the test asked for')
        self.frame('processor-speed-steps', PANEL, 0)
        # the pedal leaves and comes back, as it does after its test
        self.js('void (async () => { await Pedal.disconnect(); onDisconnected(); await new Promise(r => setTimeout(r, 900)); await connect(); })()')
        self.wait('S.connected && HR_CLOCK.asked === "" && ' + QUIET, 'connected again', 60)
        self.wait('[...' + TOASTS + '].some(e => e.textContent.includes("396 MHz"))', 'what the test found', 20)
        self.settings('maintenance')
        self.frame('processor-speed-steps', PANEL, 0)
        self.shot('processor-speed-tested', PANEL, 0)
        self.clean()
        self.js(f'{clock}.mhz = 360; {clock}.steps = ["ok", "untested", "untested", "untested"]; void hrClockRead()')
        time.sleep(0.6)

    def libraries(self):
        for kind, name in (('cap', 'captures'), ('ir', 'cab-irs')):
            self.js(f'void openLib("{kind}")')
            self.wait('document.getElementById("lib").classList.contains("on")', 'the library')
            time.sleep(0.6)
            self.shot(name, '#lib .box')
            self.js('closeLib()')
            self.wait('!document.getElementById("lib").classList.contains("on")', 'the library closed')

    def tuner(self):
        self.js('void tunerOpen()')
        self.wait('tuOpen', 'the tuner')
        self.shot('tuner', '#tuner .box')
        self.js('void tunerClose()')
        self.wait('!tuOpen', 'the tuner closed')

    def guitars(self):
        cdp = self.cdp
        self.cdp.click('#hrGtrBtn')
        self.wait('document.getElementById("hrGtrm").classList.contains("on") && ' + QUIET, 'the window Guitars')
        for k, (name, cut) in enumerate(GUITARS):
            self.js('(i => { i.value = %s; i.dispatchEvent(new Event("change", {bubbles: true})); })(document.querySelector(\'#hrGtrm [data-hrgtr="%d"] input\'))' % (json.dumps(name), k))
            time.sleep(0.6)
            self.quiet()
            if cut:
                self.js('(s => { s.value = "%d"; s.dispatchEvent(new Event("change", {bubbles: true})); })(document.querySelector(\'#hrGtrm [data-hrgtr="%d"] .hrgtrcut\'))' % (cut, k))
                time.sleep(0.4)
        cdp.click('#hrGtrm .hrgtruse button[data-k="0"]')
        self.wait('document.querySelector("#hrGtrBtn .hrgtrbtn-n").textContent === "Strat" && ' + QUIET, 'the first guitar in use')
        self.clean()
        self.shot('guitars', '#hrGtrm .box')
        cdp.click('#hrGtrSave')
        self.wait('!gdDirty && ' + QUIET, 'Save to pedal')
        cdp.click('#hrGtrX')
        self.wait('!document.getElementById("hrGtrm").classList.contains("on")', 'Guitars closed')

    def level_volumes(self):
        self.js('document.getElementById("hrVolume").click()')
        self.wait('!!document.getElementById("hrVolT")', 'Level volumes')
        time.sleep(0.6)
        self.shot('level-volumes', 'dialog[open]')
        self.js('document.querySelector("dialog[open]")?.close()')
        time.sleep(0.5)

    def stage(self):
        cdp = self.cdp
        self.js('__pedal.tiles = ""; void stageOpen()')
        self.wait('document.body.classList.contains("staging")', 'the stage view')
        self.size(*STAGE)
        self.js('stSig = ""; stRender()')
        time.sleep(1.0)
        if self.js('HR_ST.near'):
            cdp.click('#hrStNear')
            self.wait('!HR_ST.near', 'the far view')
        self.clean()
        self.shot('stage')
        self.frame('stage-steps')
        cdp.click('#hrStNear')
        self.wait('HR_ST.near', 'the near view')
        time.sleep(0.6)
        self.shot('stage-near')
        self.frame('stage-steps')
        cdp.click('#hrStRowsBtn')
        self.wait('!document.getElementById("hrStSet").hidden', 'Rows')
        self.shot('stage-rows')
        self.frame('stage-steps')
        self.js('(() => { const s = document.getElementById("hrStSetK0"); s.value = "5"; s.dispatchEvent(new Event("change", {bubbles: true})); })()')
        time.sleep(1.0)
        for _ in range(3):                                            # three tiles of the player's own, as Rows gives them at first
            self.js('[...document.querySelectorAll("#hrStSet button")].find(e => /add a tile/i.test(e.innerText))?.click()')
            time.sleep(0.6)
        self.frame('stage-steps')
        self.js('document.dispatchEvent(new KeyboardEvent("keydown", {key: "Escape", bubbles: true}))')
        time.sleep(0.6)
        self.frame('stage-steps')
        cdp.click('#hrStRowsBtn')
        self.wait('!document.getElementById("hrStSet").hidden', 'Rows again')
        self.js('(() => { const s = document.getElementById("hrStSetK0"); s.value = "2"; s.dispatchEvent(new Event("change", {bubbles: true})); })()')
        time.sleep(1.0)
        self.js('document.dispatchEvent(new KeyboardEvent("keydown", {key: "Escape", bubbles: true}))')
        time.sleep(0.5)
        cdp.click('#hrStNear')
        self.wait('!HR_ST.near', 'the far view again')
        cdp.click('#hrStEqBtn')
        self.wait('!document.getElementById("hrStEq").hidden', 'Quick EQ')
        time.sleep(0.5)
        self.shot('stage-quick-eq')
        self.js('document.dispatchEvent(new KeyboardEvent("keydown", {key: "Escape", bubbles: true}))')
        time.sleep(0.4)
        self.size(*UPRIGHT)
        self.js('stSig = ""; stRender()')
        time.sleep(1.0)
        self.shot('stage-upright')
        self.size()
        self.js('void stageClose()')
        self.wait('!document.body.classList.contains("staging")', 'the stage view closed')

    def tour(self):
        """The tour of the editor, which App & help starts again."""
        self.settings('app')
        self.js('document.getElementById("tourBtn").click()')
        self.wait('document.body.classList.contains("touring") && !!document.querySelector(".ccall")', 'the tour', 15)
        time.sleep(0.6)
        self.shot('tour')
        self.js('document.querySelector(".ccall .tskip")?.click()')
        self.wait('!document.body.classList.contains("touring")', 'the tour left')

    def trying(self):
        """A preset tried before anything is saved: the list of what the file has, and the bar at the top while one plays. The file is
        the program's own presets to start with (HyperRig-Factory.hyperrig.json, beside the editor's page). The simulated pedal gets
        what tools/check_mini_try.py gives it for a try; this view is the last one, since the pedal stays so."""
        import check_mini_try as tried
        self.js(tried.MORE)
        self.js('window.__tryFile = null; void fetch("HyperRig-Factory.hyperrig.json").then(r => r.text()).then(t => { window.__tryFile = new File([t], "HyperRig-Factory.hyperrig.json"); })')
        self.wait('!!window.__tryFile', "the program's presets to start with")
        self.js('void hrTry.files("preset", [__tryFile])')
        self.wait('/^try /i.test((document.querySelector(".mdlg h2") || {}).textContent || "")', 'the list of what the file has', 20)
        self.shot('try-list', '.mdlg', 14)
        self.press('Try')
        # The simulated pedal's cab IR is in no slot, so the editor asks before it lets it go: here nothing of it is to be kept.
        self.wait('hrTry.state !== "off" || /without losing anything/i.test((document.querySelector(".mdlg") || {}).innerText || "")', 'the try, or the question before it', 30)
        if self.js('/without losing anything/i.test((document.querySelector(".mdlg") || {}).innerText || "")'):
            self.js('[...document.querySelectorAll(".mdlg button")].find(e => /^try anyway/i.test(e.innerText.trim())).click()')
        self.wait('hrTry.state === "playing" && !hrTry.volume.rising && ' + QUIET, 'the first preset of the file, playing', 90)
        self.clean()
        self.shot('try-bar', ['#hrTry', '#bhead', '.board'], 10)
        self.js('[...document.querySelectorAll("#hrTry button")].find(e => /^back/i.test(e.innerText.trim())).click()')
        self.wait('hrTry.state === "off" && document.getElementById("hrTry").hidden && ' + QUIET, 'back to what played', 60)

    ORDER = ['editor', 'chain', 'room', 'scenes', 'footswitches', 'pairs', 'midi', 'settings_views', 'connections', 'processor_speed', 'libraries',
             'tuner', 'guitars', 'level_volumes', 'stage', 'tour', 'first_preset', 'trying']

    def run(self, only=None):
        for name in self.ORDER:
            if only and name not in only:
                continue
            try:
                self.home()
                getattr(self, name)()
            except Exception as error:                                # one view that fails does not lose the others
                self.failed[name] = str(error)[:600]
        errors = self.js('__errors')
        if errors:
            self.failed['page errors'] = json.dumps(errors)[:600]


def still(source, target):
    """A picture as the guide has it: the same pixels with a palette of 256 colours, which the editor's flat colours fit in."""
    image = Image.open(source).convert('RGB')
    image.quantize(colors=256, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE).save(target, optimize=True)


def animation(sources, target):
    """A GIF of the pictures in their order, and its first picture as a still one of the same size beside it. Pictures of different
    sizes (a window that grows) stand at the top left of one frame, on the colour of their own corner."""
    frames = [Image.open(source).convert('RGB') for source in sources]
    scale = min(1.0, ANIMATION_WIDTH / max(f.width for f in frames))
    frames = [f.resize((round(f.width * scale), round(f.height * scale)), Image.Resampling.LANCZOS) if scale < 1 else f for f in frames]
    size = (max(f.width for f in frames), max(f.height for f in frames))
    whole = []
    for f in frames:
        canvas = Image.new('RGB', size, f.getpixel((1, 1)))
        canvas.paste(f, (0, 0))
        whole.append(canvas)
    sheet = Image.new('RGB', (size[0], size[1] * len(whole)))
    for k, f in enumerate(whole):
        sheet.paste(f, (0, k * size[1]))
    palette = sheet.quantize(colors=ANIMATION_COLOURS, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)   # one palette for all
    whole = [f.quantize(palette=palette, dither=Image.Dither.NONE) for f in whole]
    whole[0].save(target, save_all=True, append_images=whole[1:], duration=[FRAME_MS] * (len(whole) - 1) + [FRAME_MS * 2], loop=0, optimize=False, disposal=1)
    whole[0].save(target.with_suffix('.png'), optimize=True)
    require(target.stat().st_size <= ANIMATION_BYTES, f'{target.name} is {target.stat().st_size} bytes: more than {ANIMATION_BYTES}')


def finish(shots, raw, images, made_from):
    """The raw pictures as the guide's, and the record of what they were made from."""
    images.mkdir()
    files = {}
    for name in shots.pictures:
        still(raw / f'{name}.png', images / f'{name}.png')
    for name, frames in shots.animations.items():
        if len(frames) > 1:
            animation([raw / f'{f}.png' for f in frames], images / f'{name}.gif')
    for path in sorted(images.iterdir()):
        files[path.name] = {'bytes': path.stat().st_size, 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}
    record = {'kind': 'hyperrig-guide-pictures', 'device_io': False, 'hardware_test': False,
              'what': 'Pictures of the editor and of the installer with a simulated pedal, for the guide.',
              'made_from': made_from, 'animations': {name: len(frames) for name, frames in shots.animations.items()}, 'files': files}
    (images / 'pictures.json').write_text(json.dumps(record, indent=1) + '\n', encoding='utf-8', newline='\n')
    return record


def make(bundle, output, program=None, installer=None, only=None):
    driver()
    output = Path(output).resolve()
    require(output.is_relative_to(ROOT / 'build') and not output.exists(), 'use a fresh directory under build/')
    output.mkdir(parents=True)
    bundle = Path(bundle).resolve()
    product = json.loads((bundle / 'editor/profile.json').read_bytes())['development'].get('product')
    require(product, 'the bundle is not of a product build')
    identity = f"HRID 1 {product['version']} {product['build_id']} banks=3"
    made_from = {'tool': 'tools/make_guide_pictures.py', 'editor_version': product['version'], 'editor_build': product['build_id'],
                 'bundle_sha256': hashlib.sha256((bundle / 'bundle.json').read_bytes()).hexdigest(), 'program': bool(program), 'pedal': 'simulated'}
    if program:
        import check_desktop_editor as desktop
        desktop.Window.program = readme.program_of(program)
        page = desktop.Window(bundle, output, identity)
    else:
        page = check.Page(bundle, output, identity)
    shots = Shots(page, output)
    cdp = page.cdp
    try:
        shots.size()
        page.opened('!!document.getElementById("miniPortStatus")')
        if program:
            page.wait('!!document.getElementById("hrShare")', 'Browse Patchstorage, which the program shows')
            zoom = 'fetch("zoom", {cache: "no-store"}).then(r => r.json()).then(z => z.percent)'
            for _ in range(10):
                now = cdp.evaluate(zoom)
                if now == 100:
                    break
                cdp.evaluate('fetch("zoom?by=%s", {method: "POST"}).then(r => r.status)' % ('in' if now < 100 else 'out'))
                page.wait(f'{zoom}.then(p => p !== {now})', 'the zoom of the program')
            require(cdp.evaluate(zoom) == 100, 'the program at 100 %')
        # The presets are in the simulated pedal before the page connects, as tools/make_screenshots.py puts them.
        cdp.evaluate('''(() => {
          const P = __pedal, defaults = %s, presets = %s, eight = a => [...a, ...Array(8).fill("")].slice(0, 8);
          presets.forEach(([name, scenes, pre, post], n) => {
            let id = 0; const block = type => ({id: id++, type, on: 1, p: defaults[type].slice()});
            Object.assign(P, {chain: {P: pre.map(block), Q: post.map(block)}, ampx: 1, amp: 1, bpm: 1200, scene: 0,
                              scenes: eight(scenes.map(() => "1")).map(x => x || "0").join(""), names: eight(scenes)});
            P.presets[n] = name; P.store[n] = P.keep();
          });
          P.load(0);
        })()''' % (json.dumps(readme.defaults(identity)), json.dumps(readme.PRESETS)))
        cdp.evaluate('document.querySelector(".ccall .tskip")?.click()')
        shots.shot('not-connected')
        cdp.evaluate('void connect()')
        page.wait('S.connected && typeof lvlTimer !== "undefined" && !!lvlTimer', 'the connection', 60)
        page.wait(QUIET + ' && curPreset === 0', 'the first preset', 30)
        cdp.evaluate('document.querySelector(".ccall .tskip")?.click()')
        shots.run(only)
    finally:
        page.close()
    if installer:
        installer = Path(installer).resolve()
        report = json.loads((installer / 'report.json').read_bytes())
        require(report.get('kind') == 'desktop-installer-check' and report.get('hardware_test') is False, f'{installer} is not the folder of the installer check')
        made_from['installer'] = {'tool': 'tools/check_desktop_installer.py', 'firmware': report.get('firmware'), 'loader': report.get('loader'), 'pedal': 'simulated'}
        for source, name in INSTALLER:
            (shots.raw / f'{name}.png').write_bytes((installer / source).read_bytes())
            shots.pictures.append(name)
        shots.animations['install-steps'] = [name for _, name in INSTALLER[1:]]
    record = finish(shots, shots.raw, output / 'images', made_from)
    print(json.dumps({'kind': record['kind'], 'images': (output / 'images').relative_to(ROOT).as_posix(), 'pictures': len(shots.pictures),
                      'animations': {k: v for k, v in record['animations'].items()}, 'failed': shots.failed, 'device_io': False}, indent=1))
    return 1 if shots.failed else 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--bundle', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--program', type=Path, help='the desktop program: the pictures as people see it')
    parser.add_argument('--installer', type=Path, help="the folder of tools/check_desktop_installer.py, for the installer's pictures")
    parser.add_argument('--only', help='some views only, by their names with commas between')
    args = parser.parse_args(argv)
    return make(args.bundle, args.output, args.program, args.installer, args.only.split(',') if args.only else None)


if __name__ == '__main__':
    raise SystemExit(main())
