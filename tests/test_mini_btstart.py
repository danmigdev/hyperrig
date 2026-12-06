"""Bluetooth left out of the pedal's start: the editor's file and what it says of the pedal's answer, the firmware's bits and its way
back on the pedal. tools/check_mini_dev_editor.py walks the page; this needs only node."""
from __future__ import annotations

import json
import re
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


class BluetoothStart(unittest.TestCase):
    def test_the_editor_builder_knows_the_page_after_usb_audio(self):
        self.assertIn('product-btstart.js', editor.PRODUCT_FILES)
        page = [new for _, new in editor.PRODUCT_PAGE if 'product-btstart.js' in new]
        self.assertEqual(len(page), 1)
        self.assertLess(page[0].index('product-usbaudio.js'), page[0].index('product-btstart.js'))      # hrFeatParse is USB audio's
        self.assertIn('HRFEAT', editor.CABLE)

    def test_the_page_says_what_the_pedal_answers(self):
        got = node('const i = JSON.parse(require("fs").readFileSync(0, "utf8")); globalThis.document = {getElementById: () => null}; globalThis.S = {};'
                   ' require("vm").runInThisContext(i.usb + "\\n" + i.page + "\\nconsole.log(JSON.stringify(i.lines.map(l => hrBtsText(hrFeatParse([l])))));");',
                   {'usb': (ROOT / 'app/mini/product-usbaudio.js').read_text(encoding='utf-8'),
                    'page': (ROOT / 'app/mini/product-btstart.js').read_text(encoding='utf-8'),
                    'lines': [f'HRFEAT want={want} now={now} can=3 kept=0' for want, now in ((0, 0), (1, 1), (2, 2), (3, 2), (2, 0), (0, 2))]})
        self.assertTrue(got[0].startswith('On.') and got[1] == got[0], got[:2])
        self.assertTrue(got[2].startswith('Off since') and 'hold A and B on the pedal for three seconds' in got[2] and got[3] == got[2], got[2:4])
        self.assertTrue(got[4].startswith('On now, and off'), got[4])
        self.assertTrue(got[5].startswith('Off now, and on'), got[5])

    def test_the_settings_show_it_with_the_connections(self):
        settings = (ROOT / 'app/mini/product-settings.js').read_text(encoding='utf-8')
        self.assertRegex(settings, r'has\(\["hrUac", "hrBtStart"\]\)\) return "connections"')

    def test_the_firmware_keeps_the_default_out_of_the_record_and_has_a_way_back_on_the_pedal(self):
        source = (ROOT / 'firmware/ultrarig/mini/product/features.c').read_text(encoding='utf-8')
        self.assertIn('USB_AUDIO_ON = 1, BLUETOOTH_OFF = 2', source)
        # The default is 0, and 0 is not written: a pedal that never changed anything starts with Bluetooth.
        self.assertRegex(source, r'if \(!byte \|\| room < 1\)\s+return 0;')
        self.assertIn('return !(features.want & BLUETOOTH_OFF);', source)
        # The way back: the application's minute for letting a device in, opened with no Bluetooth started.
        turn = re.search(r'void hyperrig_features_turn\(uint32_t now\)\n\{(.*?)\n\}', source, re.S).group(1)
        self.assertIn('L01c26890[S_MINUTE]', turn)
        self.assertIn('~BLUETOOTH_OFF', turn)
        panel = (ROOT / 'firmware/ultrarig/mini/product/hyperrig.c').read_text(encoding='utf-8')
        self.assertIn('hyperrig_features_turn(now);', panel)
        # No restart of this file while a switch is down: the start's guard sends a pedal that starts with one held to the update mode.
        # One place restarts, in the scan's turn, behind the switches (A, B, C and the application's gesture) and the settled time.
        self.assertEqual(source.count('restart();'), 1)
        self.assertEqual(turn.count('restart();'), 1)
        self.assertLess(turn.index('held()'), turn.index('restart();'))
        self.assertLess(turn.index('SETTLED_MS'), turn.index('restart();'))
        held = re.search(r'static int held\(void\)\n\{(.*?)\n\}', source, re.S).group(1)
        self.assertIn('L01c2685e[0]', held)
        self.assertIn('f < SWITCHES', held)
        self.assertIn('SWITCHES = 3', source)
        console = re.search(r'int hyperrig_features_console\(const char \*rest\)\n\{(.*?)\n\}', source, re.S).group(1)
        self.assertNotIn('restart', console)        # HRFEAT go asks; the turn restarts
        self.assertIn('features.back = BACK_ASKED;', console)
        # The minute after the way back: a bit of the record that is not the console's, acted on once.
        self.assertIn('KNOWN = USB_AUDIO_ON | BLUETOOTH_OFF, ONCE_MINUTE = 4', source)
        self.assertIn('~(unsigned)KNOWN', console)
        self.assertIn('keep(features.want & (uint8_t)~BLUETOOTH_OFF, 1);', turn)
        self.assertLess(turn.index('minute();'), turn.index('keep(features.want, 0);'))
        self.assertIn('console_helpers_key_open(console_helpers_now_ms());', source)
        for tree in ('flash', 'bt/flash'):
            main = (ROOT / 'firmware/ultrarig' / tree / '02017b74_main_task.s').read_text(encoding='utf-8')
            at = main.index('call hyperrig_bluetooth_wished')
            self.assertIn('if (r0 == 0) goto L02017fb6', main[at:at + 120])
            self.assertLess(main.index('L02017f12:'), at)
            self.assertLess(at, main.index('r0 = boundary_hooks_ble_task'))


if __name__ == '__main__':
    unittest.main()
