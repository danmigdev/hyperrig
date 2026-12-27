"""Offline boundary tests, not host integration or radio/hardware evidence.

The MIDI stream decoder is the real existing product source. Native providers
observe required calls only; none is part of the target or supplies final config.
"""
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

from test_rpi_core import linux, tools

ROOT = Path(__file__).resolve().parents[1]
PRODUCT = ROOT / 'firmware/ultrarig/mini/product/ble_midi.c'
HARNESS = r'''
#include <assert.h>
#include <string.h>
#include "firmware/mini_bt_audio/ble_app.h"
static unsigned ccc[20], ccc_writes, ccc_resets, confirms, declines;
static unsigned calls[HR_BT_APP_POLICY_ERROR + 1], midi_bytes, editor_bytes;
static int key, policy_result, editor_allowed, ccc_fail, mock_midi_only, mock_fresh;
static struct hr_bt_app_pair_policy policy;
static struct hr_bt_app_link observed;
static uint8_t address_seen[7];
static uint16_t security_connection;
void att_ccc_config_init(void) { memset(ccc, 0, sizeof ccc); ++ccc_resets; }
void att_set_ccc_config(uint16_t h, uint16_t v)
{ assert(h < 20); ++ccc_writes; if (!ccc_fail) ccc[h] = v; }
uint16_t att_get_ccc_config(uint16_t h) { assert(h < 20); return (uint16_t)ccc[h]; }
void sm_just_works_confirm(uint16_t c) { security_connection = c; ++confirms; }
void sm_bonding_decline(uint16_t c) { security_connection = c; ++declines; }
int hyperrig_midi_events(const uint8_t *p, unsigned n)
{ unsigned i; assert(n % 4 == 0); for (i = 0; i < n; i += 4) assert(p[i] == 15); midi_bytes += n; return 1; }
#ifndef HR_MISSING_PRODUCT
int hr_bt_persistence_check(void) { return 0; }
const uint8_t *hr_bt_app_name(uint16_t *n)
{ static const uint8_t name[] = "HyperRig 1234"; *n = sizeof name - 1; return name; }
int hr_bt_app_key_authorized(uint16_t c) { (void)c; return key; }
int hr_bt_app_pair_policy(uint16_t c, const uint8_t a[7], struct hr_bt_app_pair_policy *p)
{ (void)c; memcpy(address_seen, a, 7); *p = policy; return policy_result; }
int hr_bt_app_editor_receive(uint16_t c, const uint8_t *p, uint16_t n, int authorized)
{ (void)c; assert(p || !n); editor_bytes += n; editor_allowed = authorized; return 0; }
int hr_bt_app_product_event(enum hr_bt_app_event e, const struct hr_bt_app_link *s,
                           uint16_t value, const uint8_t *p, uint16_t n)
{ (void)value; assert(p || !n); ++calls[e]; observed = *s;
  if (e == HR_BT_APP_CONNECTED || e == HR_BT_APP_DISCONNECTED) mock_midi_only = mock_fresh = 0;
  if (e == HR_BT_APP_PAIR_ACCEPTED && policy.known_midi_peer && policy.persistent_bonds && !policy.window_open) mock_midi_only = 1;
  return 0; }
int hr_bt_app_product_editor_authorized(uint16_t c)
{ (void)c; return key < 0 ? 0 : key == 1 || (observed.encrypted && !mock_midi_only); }
int hr_bt_app_product_midi_only(uint16_t c)
{ (void)c; return observed.encrypted && mock_midi_only && key != 1; }
int hr_bt_app_product_midi_write(uint16_t c, uint16_t h, uint8_t *b, uint16_t n)
{ (void)c; if (h == 18) hyperrig_ble_midi_received(b, n); else mock_fresh = b[0]; return 0; }
int hr_bt_app_product_midi_listening(uint16_t c)
{ (void)c; if (!observed.midi_ccc) return 0;
  if (mock_fresh) { mock_fresh = 0; return 2; } return 1; }
int hr_bt_app_product_midi_kept(uint16_t c) { (void)c; return observed.midi_ccc; }
#endif
static void packet(uint8_t *p, unsigned n) { hr_bt_app_packet_handler(4, 0, p, (uint16_t)n); }
static void connect_link(unsigned c, int enhanced)
{
    uint8_t p[33] = {0x3e, 19, 1, 0, 0, 0, 1};
    p[4] = (uint8_t)c; p[5] = (uint8_t)(c >> 8);
    if (enhanced) { p[1] = 31; p[2] = 10; }
    packet(p, enhanced ? 33 : 21);
}
static void encrypt_link(unsigned c, int enabled)
{
    uint8_t p[6] = {8, 4, 0, 0, 0, 0};
    p[3] = (uint8_t)c; p[4] = (uint8_t)(c >> 8); p[5] = (uint8_t)enabled;
    packet(p, sizeof p);
}
static void pair(unsigned c)
{
    uint8_t p[16] = {0xd0, 14, 0, 0, 1, 2, 3, 4, 5, 6, 7};
    p[2] = (uint8_t)c; p[3] = (uint8_t)(c >> 8);
    hr_bt_app_sm_handler(4, 0, p, sizeof p);
}
static int write_ccc(unsigned c, unsigned h, unsigned value)
{
    uint8_t bytes[2] = {(uint8_t)value, (uint8_t)(value >> 8)};
    return hr_bt_app_att_write((uint16_t)c, (uint16_t)h, 0, 0, bytes, 2);
}
#ifndef HR_MISSING_PRODUCT
static void check_reads(void)
{
    uint8_t guard[5] = {0xa5, 0xa5, 0xa5, 0xa5, 0xa5};
    assert(hr_bt_app_att_read(0x123, 3, 0, 0, 0) == 13);
    assert(hr_bt_app_att_read(0x123, 3, 9, guard + 1, 2) == 2);
    assert(guard[1] == '1' && guard[2] == '2' && guard[0] == 0xa5 && guard[3] == 0xa5);
    assert(hr_bt_app_att_read(0x123, 3, 13, guard, 5) == 0);
    assert(hr_bt_app_att_read(0x123, 9, 0, 0, 0) == 2);
    assert(hr_bt_app_att_read(0x123, 9, 0, guard + 1, 0) == 0);
    assert(hr_bt_app_att_read(0x123, 9, 0, guard + 1, 1) == 1 && guard[1] == 1);
    assert(hr_bt_app_att_read(0x123, 9, 1, guard + 1, 1) == 1 && guard[1] == 0);
    assert(hr_bt_app_att_read(0x123, 9, 2, guard, 5) == 0);
    assert(hr_bt_app_att_read(0x123, 11, 0, guard, 1) == 1 && guard[0] == 1);
    assert(hr_bt_app_att_read(0x123, 11, 1, guard, 1) == 0);
    assert(hr_bt_app_att_read(0x123, 18, 0, guard, 5) == 0);
    assert(hr_bt_app_att_read(0x124, 9, 0, guard, 5) == 0);
}
static void check_writes(void)
{
    uint8_t bytes[5] = {0x80, 0x80, 0x90, 60, 127};
    unsigned n = ccc_writes, i;
    for (i = 1; i <= 4; ++i)
        assert(hr_bt_app_att_write(0x123, 18, (uint16_t)i, 0, bytes, 5) == 6);
    assert(hr_bt_app_att_write(0x123, 18, 0, 1, bytes, 5) == 7);
    assert(hr_bt_app_att_write(0x123, 9, 0, 0, bytes, 1) == 13);
    assert(hr_bt_app_att_write(0x123, 9, 0, 0, 0, 2) == 13);
    assert(hr_bt_app_att_write(0x123, 6, 0, 0, 0, 3) == 13);
    assert(write_ccc(0x124, 9, 1) == 8);
    assert(write_ccc(0x123, 9, 2) == 19);
    assert(write_ccc(0x123, 15, 1) == 19);
    assert(write_ccc(0x123, 9, 0x100) == 19);
    assert(ccc_writes == n);
    assert(hr_bt_app_att_write(0x123, 18, 0, 0, bytes, 5) == 8);
    assert(write_ccc(0x123, 19, 1) == 8);
    assert(hr_bt_app_att_write(0x123, 6, 0, 0, bytes, 5) == 0 && !editor_allowed);
    assert(editor_bytes == 5 && midi_bytes == 0);
    assert(write_ccc(0x123, 9, 1) == 0 && ccc[9] == 1);
    assert(write_ccc(0x123, 15, 2) == 0 && ccc[15] == 2);
    ccc_fail = 1;
    assert(write_ccc(0x123, 9, 0) == 14 && observed.editor_ccc == 1);
    ccc_fail = 0;
}
static void check_security(void)
{
    unsigned a = confirms, d = declines;
    pair(0x124); assert(confirms == a && declines == d);
    policy.persistent_bonds = 2;
    pair(0x123); assert(declines == ++d);
    policy.window_open = 1;
    pair(0x123); assert(confirms == ++a);
    policy.closed = 1;
    pair(0x123); assert(declines == ++d);
    policy.closed = 0; policy.window_open = 0; policy.persistent_bonds = 0;
    pair(0x123); assert(confirms == ++a);
    policy.persistent_bonds = 11;
    pair(0x123); assert(declines == ++d && calls[HR_BT_APP_POLICY_ERROR] == 1);
    policy.persistent_bonds = 2; policy_result = -1;
    pair(0x123); assert(declines == ++d && calls[HR_BT_APP_POLICY_ERROR] == 2);
    policy_result = 0; policy.known_midi_peer = 1;
    pair(0x123); assert(confirms == ++a && mock_midi_only);
    assert(security_connection == 0x123 && address_seen[0] == 1 && address_seen[6] == 7);
    encrypt_link(0x123, 1);
    assert(!hr_bt_app_editor_authorized(0x123));
    assert(write_ccc(0x123, 19, 1) == 0);
    assert(hr_bt_app_midi_kept(0x123) && !hr_bt_app_midi_kept(0x124));
    assert(hr_bt_app_midi_listening(0x124) == 0);
    assert(hr_bt_app_midi_listening(0x123) == 2);
    assert(hr_bt_app_midi_listening(0x123) == 1);
    { uint8_t midi[] = {0x80, 0x80, 0x90, 60, 127};
      assert(hr_bt_app_att_write(0x123, 18, 0, 0, midi, sizeof midi) == 0);
      assert(midi_bytes == 12);
      assert(hr_bt_app_att_write(0x123, 6, 0, 0, midi, sizeof midi) == 0 && !editor_allowed); }
    /* A CCC write must not promote a remembered MIDI-only controller. */
    assert(write_ccc(0x123, 9, 1) == 8 && !hr_bt_app_editor_authorized(0x123));
    key = 1; assert(hr_bt_app_editor_authorized(0x123));
    assert(write_ccc(0x123, 19, 0) == 0 && !hr_bt_app_midi_kept(0x123));
    key = -1; assert(!hr_bt_app_editor_authorized(0x123));
    key = 0;
}
static void check_packets(void)
{
    uint8_t mtu[] = {0xb5, 4, 0x24, 1, 0xf7, 0};
    uint8_t drop[] = {5, 4, 0, 0x24, 1, 0x13};
    uint8_t refresh[] = {0x30, 3, 1, 0x23, 1};
    unsigned n = calls[HR_BT_APP_DISCONNECTED], m = calls[HR_BT_APP_MTU];
    packet(mtu, sizeof mtu); assert(calls[HR_BT_APP_MTU] == m);
    mtu[2] = 0x23; packet(mtu, sizeof mtu); assert(observed.mtu == 247);
    mtu[4] = 22; packet(mtu, sizeof mtu); assert(observed.mtu == 247);
    mtu[4] = 6; mtu[5] = 2; packet(mtu, sizeof mtu); assert(observed.mtu == 247);
    packet(drop, sizeof drop); assert(calls[HR_BT_APP_DISCONNECTED] == n);
    drop[3] = 0x23; drop[2] = 1;
    packet(drop, sizeof drop); assert(calls[HR_BT_APP_DISCONNECTED] == n);
    packet(refresh, sizeof refresh); assert(!observed.encrypted);
    refresh[2] = 0; packet(refresh, sizeof refresh); assert(observed.encrypted);
    assert(write_ccc(0x123, 19, 1) == 0);
    drop[2] = 0; packet(drop, sizeof drop);
    assert(calls[HR_BT_APP_DISCONNECTED] == n + 1 && !observed.active);
    assert(!observed.encrypted && !mock_midi_only && !mock_fresh);
    assert(!ccc[9] && !ccc[15] && !ccc[19]);
    assert(!hr_bt_app_midi_kept(0x123) && !hr_bt_app_editor_authorized(0x123));
    packet(drop, sizeof drop); assert(calls[HR_BT_APP_DISCONNECTED] == n + 1);
    connect_link(0x123, 1); assert(observed.active && observed.mtu == 23);
    assert(!hr_bt_app_editor_authorized(0x123) && !hr_bt_app_midi_listening(0x123));
    packet(drop, sizeof drop);
    connect_link(0, 0); encrypt_link(0, 1);
    assert(hr_bt_app_editor_authorized(0)); /* zero is a valid HCI handle */
    drop[3] = drop[4] = 0; packet(drop, sizeof drop);
    assert(!hr_bt_app_editor_authorized(0));
}
static void check_malformed(void)
{
    uint8_t p[33] = {0x3e, 19, 1, 0, 0x23, 1, 1};
    uint8_t sm[16] = {0xd0, 14, 0x23, 1};
    unsigned n = calls[HR_BT_APP_CONNECTED], a = confirms, d = declines, i;
    for (i = 0; i < 21; ++i) packet(p, i);
    p[1] = 18; packet(p, 21); p[1] = 19;
    p[6] = 0; packet(p, 21); p[6] = 1;
    p[3] = 1; packet(p, 21); p[3] = 0;
    hr_bt_app_packet_handler(2, 0, p, 21);
    hr_bt_app_packet_handler(4, 0, 0, 21);
    assert(calls[HR_BT_APP_CONNECTED] == n);
    connect_link(0x123, 0);
    for (i = 0; i < 16; ++i) hr_bt_app_sm_handler(4, 0, sm, (uint16_t)i);
    sm[1] = 13; hr_bt_app_sm_handler(4, 0, sm, 16); sm[1] = 14;
    hr_bt_app_sm_handler(2, 0, sm, 16);
    hr_bt_app_sm_handler(4, 0, 0, 16);
    assert(confirms == a && declines == d);
    sm[0] = 0xdf; sm[11] = 16;
    hr_bt_app_sm_handler(4, 0, sm, 16); assert(calls[HR_BT_APP_PAIR_PROCESS] == 1);
    /* Every declared short event is rejected even when its outer size agrees. */
    for (i = 0; i < 6; ++i) {
        uint8_t short_event[6] = {5, 0, 0, 0x23, 1, 0x13};
        if (i >= 2) short_event[1] = (uint8_t)(i - 2);
        packet(short_event, i);
    }
    assert(hr_bt_app_editor_authorized(0x123) == 0);
}
#endif
int main(void)
{
    hr_bt_app_state_init();
#ifndef HR_MISSING_PRODUCT
    check_malformed(); check_writes(); check_reads(); check_security(); check_packets();
    assert(ccc_resets >= 7);
#else
    /* These roots must not link without real product integration/final config. */
    connect_link(0x123, 0); encrypt_link(0x123, 1); pair(0x123);
    write_ccc(0x123, 9, 1);
    hr_bt_app_att_read(0x123, 3, 0, 0, 0);
    hr_bt_app_key_authorized(0x123);
    hr_bt_app_ble_configure();
#endif
    return 0;
}
'''


def table_bytes(path, symbol):
    source = path.read_text(encoding='utf-8')
    body = source.split('const uint8_t ' + symbol + '[] = {', 1)[1].split('};', 1)[0]
    body = re.sub(r'/\*.*?\*/', '', body, flags=re.S)
    return bytes(int(x, 16) for x in re.findall(r'0x[0-9a-fA-F]+', body))


class BleApp(unittest.TestCase):
    def test_exact_product_table_and_handles(self):
        actual = table_bytes(ROOT / 'firmware/mini_bt_audio/ble_app_table.c', 'hr_bt_app_att_table')
        self.assertEqual(actual, table_bytes(PRODUCT, 'hyperrig_att_table'))
        handles, flags, pos = [], {}, 0
        while (length := int.from_bytes(actual[pos:pos + 2], 'little')):
            self.assertGreaterEqual(length, 8)
            handle = int.from_bytes(actual[pos + 4:pos + 6], 'little')
            handles.append(handle)
            flags[handle] = int.from_bytes(actual[pos + 2:pos + 4], 'little')
            pos += length
        self.assertEqual(pos + 2, len(actual))
        self.assertEqual(handles, list(range(1, 20)))
        self.assertEqual(flags[18], 0x6316)
        self.assertEqual(flags[19], 0x610a)

    def compile_case(self, missing=False):
        if not tools():
            self.skipTest("Linux C compiler unavailable")
        with tempfile.TemporaryDirectory(prefix='bt-ble-app-') as name:
            folder = Path(name)
            harness = folder / 'app_test.c'
            harness.write_text(HARNESS, encoding='ascii')
            binary = folder / 'app_test'
            prefix = ['wsl.exe', '--exec'] if os.name == 'nt' else []
            argv = [*prefix, 'gcc', '-std=c11', '-O1', '-Wall', '-Wextra', '-Werror', '-pedantic',
                    '-ffunction-sections', '-fdata-sections', '-Wl,--gc-sections',
                    '-fsanitize=address,undefined', '-fno-sanitize-recover=all',
                    '-fno-omit-frame-pointer', '-fno-pie', '-no-pie', '-I', linux(ROOT),
                    linux(ROOT / 'firmware/mini_bt_audio/ble_app.c'),
                    linux(ROOT / 'firmware/mini_bt_audio/ble_app_table.c'),
                    linux(PRODUCT), linux(harness), '-o', linux(binary)]
            if missing:
                argv += ['-DHR_MISSING_PRODUCT', '-Wno-unused-variable']
            result = subprocess.run(argv, cwd=ROOT, capture_output=True, text=True, timeout=60)
            if missing:
                self.assertNotEqual(result.returncode, 0)
                for symbol in ('hr_bt_app_name', 'hr_bt_app_pair_policy', 'hr_bt_app_key_authorized',
                               'hr_bt_app_product_event', 'hr_bt_app_editor_receive',
                               'hr_bt_app_ble_configure'):
                    self.assertIn(symbol, result.stderr)
                return
            self.assertEqual(result.returncode, 0, result.stderr)
            result = subprocess.run([*prefix, linux(binary)], cwd=ROOT, capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_native_boundaries_with_real_product_midi_decoder(self):
        self.compile_case()

    def test_required_product_providers_and_final_config_cannot_link(self):
        self.compile_case(missing=True)


if __name__ == '__main__':
    unittest.main()
