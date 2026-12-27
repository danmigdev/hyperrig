"""Native argument/order checks only; these mocks are never linked into target code."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from test_rpi_core import linux, tools

ROOT = Path(__file__).resolve().parents[1]
HARNESS = r'''
#include <assert.h>
#include "firmware/mini_bt_audio/ble_profile.h"
static unsigned step;
static void next(unsigned expected) { assert(step++ == expected); }
#ifndef HR_NO_APP_BINDINGS
/* Identity token for marshalling checks, not a working ATT database. */
const uint8_t hr_bt_app_att_table[] = {0x12, 0x34};
uint16_t hr_bt_app_att_read(uint16_t c, uint16_t a, uint16_t o, uint8_t *b, uint16_t s)
{ (void)c; (void)a; (void)o; (void)b; (void)s; assert(0); return 0; }
int hr_bt_app_att_write(uint16_t c, uint16_t a, uint16_t t, uint16_t o, uint8_t *b, uint16_t s)
{ (void)c; (void)a; (void)t; (void)o; (void)b; (void)s; assert(0); return 0; }
void hr_bt_app_packet_handler(uint8_t t, uint16_t c, uint8_t *b, uint16_t s)
{ (void)t; (void)c; (void)b; (void)s; assert(0); }
void hr_bt_app_sm_handler(uint8_t t, uint16_t c, uint8_t *b, uint16_t s)
{ (void)t; (void)c; (void)b; (void)s; assert(0); }
void hr_bt_app_ble_configure(void) { next(11); }
#endif
void le_device_db_init(void) { next(0); }
void sm_init(void) { next(1); }
void sm_set_io_capabilities(int v) { next(2); assert(v == 3); }
void sm_set_authentication_requirements(uint8_t v) { next(3); assert(v == 1); }
void sm_set_encryption_key_size_range(uint8_t a, uint8_t b) { next(4); assert(a == 7 && b == 16); }
void sm_set_request_security(int v) { next(5); assert(v == 0); }
void sm_event_callback_set(hr_bt_packet_handler h) { next(6); assert(h == hr_bt_app_sm_handler); }
void att_server_init(const uint8_t *t, hr_bt_att_reader r, hr_bt_att_writer w)
{ next(7); assert(t == hr_bt_app_att_table && r == hr_bt_app_att_read && w == hr_bt_app_att_write); }
void att_server_register_packet_handler(hr_bt_packet_handler h) { next(8); assert(h == hr_bt_app_packet_handler); }
void hci_event_callback_set(hr_bt_packet_handler h) { next(9); assert(h == hr_bt_app_packet_handler); }
void le_l2cap_register_packet_handler(hr_bt_packet_handler h) { next(10); assert(h == hr_bt_app_packet_handler); }
int main(void) { ble_profile_init(); assert(step == 12); return 0; }
'''


@unittest.skipUnless(tools(), "Linux C compiler unavailable")
class BleProfile(unittest.TestCase):
    def run_case(self, missing=False):
        with tempfile.TemporaryDirectory(prefix='bt-ble-profile-') as name:
            folder = Path(name)
            harness = folder / 'profile_test.c'
            harness.write_text(HARNESS, encoding='ascii')
            binary = folder / 'profile_test'
            prefix = ['wsl.exe', '--exec'] if os.name == 'nt' else []
            argv = [*prefix, 'gcc', '-std=c11', '-O1', '-Wall', '-Wextra', '-Werror', '-pedantic',
                    '-fsanitize=address,undefined', '-fno-sanitize-recover=all', '-fno-omit-frame-pointer', '-fno-pie', '-no-pie',
                    '-I', linux(ROOT), linux(ROOT / 'firmware/mini_bt_audio/ble_profile.c'), linux(harness), '-o', linux(binary)]
            if missing:
                argv.append('-DHR_NO_APP_BINDINGS')
            result = subprocess.run(argv, cwd=ROOT, capture_output=True, text=True, timeout=60)
            if missing:
                self.assertNotEqual(result.returncode, 0)
                self.assertIn('hr_bt_app_ble_configure', result.stderr)
                self.assertIn('hr_bt_app_att_table', result.stderr)
            else:
                self.assertEqual(result.returncode, 0, result.stderr)
                result = subprocess.run([*prefix, linux(binary)], cwd=ROOT, capture_output=True, text=True, timeout=30)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_real_argument_shapes_and_registration_order(self):
        self.run_case()

    def test_missing_product_bindings_cannot_link(self):
        self.run_case(missing=True)


if __name__ == '__main__':
    unittest.main()
