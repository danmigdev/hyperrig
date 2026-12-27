"""Exercise product MIDI and editor state with simulated radio and assembly helpers."""
import unittest

from bt_native import BT, PRODUCT, check_native

HARNESS = r'''
#include <assert.h>
#include <string.h>
#include "firmware/mini_bt_audio/ble_app_product.h"
_Alignas(4) uint8_t L01c26890[12000];
static unsigned locked, confirms, declines, faults, closes, visibility, dropped;
static unsigned ccc[20], midi_bytes, forwarded, saved_size;
static int open_error, record_error, record_race, persistence_error;
int hr_bt_persistence_error(void) { return persistence_error; }
int hr_bt_persistence_check(void) { return persistence_error; }
static uint8_t record[14] = {7, 0x15, 2};
static uint8_t known[7] = {1, 2, 3, 4, 5, 6, 7}, saved[28];
static uint32_t now;
static uint16_t half(unsigned n) { return *(uint16_t *)(L01c26890+n); }
static uint32_t word(unsigned n) { return *(uint32_t *)(L01c26890+n); }
static void wput(unsigned n, uint32_t v) { *(uint32_t *)(L01c26890+n)=v; }
void hr_bt_app_product_lock(void) { assert(!locked); locked=1; }
void hr_bt_app_product_unlock(void) { assert(locked); locked=0; }
void console_helpers_ble_name(void)
{ assert(locked); memcpy(L01c26890+2072, "HyperRig 1234", 13); L01c26890[56]=13; }
uint32_t console_helpers_now_ms(void) { return now; }
uint32_t console_helpers_key_left(uint32_t n) { (void)n; return L01c26890[1532] ? 100 : 0; }
int hyperrig_ble_midi_only(void);
int hyperrig_ble_midi_listening(void);
int hyperrig_ble_midi_kept(void);
void hyperrig_ble_midi_read(void);
void hyperrig_ble_midi_turn(void);
void hyperrig_air_turn(uint32_t n);
int console_helpers_key_window(void)
{
    if (hyperrig_ble_midi_only()) return 0;
    return half(82) && (L01c26890[59] || (L01c26890[1252] && word(1256)==word(1260)));
}
int bond_records_and_prints_bond_read(unsigned id, void *b, unsigned n)
{
    assert(!locked && id==113 && n==14);
    if (record_error) return -1;
    memcpy(b, record, n);
    if (record_race) wput(1236, word(1236)+1);
    return (int)n;
}
void storage_coordination_notify(unsigned type, int event, unsigned value)
{ (void)value; assert(!locked && type==32 && (event==-5 || event==-6)); }
void boundary_hooks_activity_note(void) { assert(locked); }
int boundary_hooks_att_write(unsigned c, unsigned h, unsigned t, unsigned o, const uint8_t *b, unsigned n)
{ assert(locked && c==half(82) && h==6 && !t && !o && b && n==3); ++forwarded; return 0; }
int att_read_att_read(unsigned c, unsigned h, unsigned o, uint8_t *b, unsigned n)
{ (void)c;(void)h;(void)o;(void)b;(void)n;assert(0);return 0; }
int hyperrig_midi_events(const uint8_t *b, unsigned n)
{ assert(!locked && b && n%4==0); midi_bytes+=n;return 1; }
const uint8_t *hyperrig_own_section(unsigned letter, unsigned *n)
{ assert(letter=='C'); *n=7;return known; }
int hyperrig_own_section_keep(unsigned letter, const uint8_t *b, unsigned n)
{ assert(letter=='C' && n<=28);memcpy(saved,b,n);saved_size=n;return 1; }
void console_helpers_ble_drop(unsigned c) { assert(c==half(82));++dropped; }
#ifndef HR_MISSING_OWNER
int hr_bt_app_owner_open(uint16_t c) { assert(!locked && c && !half(82));return open_error; }
int hr_bt_app_owner_close(uint16_t c) { assert(!locked && c==half(82));++closes;return 0; }
int hr_bt_app_owner_mtu(uint16_t c,uint16_t mtu) { assert(!locked && c==half(82) && mtu==247);return 0; }
int hr_bt_app_owner_visibility(void) { assert(!locked && !half(82));++visibility;return 0; }
void hr_bt_app_owner_fault(uint16_t c,int error) { (void)c;assert(!locked && error);++faults; }
#endif
void att_ccc_config_init(void) { memset(ccc,0,sizeof ccc); }
void att_set_ccc_config(uint16_t h,uint16_t v) { assert(h<20);ccc[h]=v; }
uint16_t att_get_ccc_config(uint16_t h) { assert(h<20);return (uint16_t)ccc[h]; }
void sm_just_works_confirm(uint16_t c) { assert(c==half(82));++confirms; }
void sm_bonding_decline(uint16_t c) { assert(c==half(82));++declines; }
static void connect_link(unsigned c)
{ uint8_t p[21]={0x3e,19,1,0,0,0,1};p[4]=(uint8_t)c;hr_bt_app_packet_handler(4,0,p,21); }
static void disconnect_link(unsigned c)
{ uint8_t p[6]={5,4,0,0,0,0x13};p[3]=(uint8_t)c;hr_bt_app_packet_handler(4,0,p,6); }
static void encrypted(unsigned c)
{ uint8_t p[6]={8,4,0,0,0,1};p[3]=(uint8_t)c;hr_bt_app_packet_handler(4,0,p,6); }
static void pair(unsigned c)
{ uint8_t p[16]={0xd0,14,0,0,1,42,43,44,45,46,47};p[2]=(uint8_t)c;hr_bt_app_sm_handler(4,0,p,16); }
static int subscribe(unsigned c,unsigned h,unsigned value)
{ uint8_t p[2]={(uint8_t)value,0};return hr_bt_app_att_write((uint16_t)c,(uint16_t)h,0,0,p,2); }
int main(void)
{
    uint16_t n;
    const uint8_t *name;
    uint8_t bytes[5]={0x80,0x80,0x90,60,127};
    struct hr_bt_app_pair_policy policy;
    memset(&policy,0xff,sizeof policy);
    L01c26890[1228]=1;
    hr_bt_app_state_init();
    hyperrig_ble_midi_read();
    name=hr_bt_app_name(&n);assert(n==13 && memcmp(name,"HyperRig 1234",13)==0);
    connect_link(0);assert(!half(82) && faults==1);
    open_error=-7;connect_link(1);assert(!half(82) && faults==2);
    open_error=0;connect_link(1);assert(half(82)==1 && half(84)==23 && word(1288)==1 && word(1260)==1);
    assert(!hr_bt_app_key_authorized(1) && !hr_bt_app_editor_authorized(1));
    record_error=1;pair(1);assert(declines==1 && !confirms);
    record_error=0;record_race=1;pair(1);assert(declines==2 && !confirms);
    record_race=0;record[0]=0;pair(1);assert(declines==3 && !confirms);
    record[0]=7;record[2]=11;pair(1);assert(declines==4 && !confirms);
    record[2]=2;L01c26890[1532]=1;pair(1);assert(confirms==1);
    encrypted(1);assert(L01c26890[59] && console_helpers_key_window());
    assert(!hr_bt_app_key_authorized(1)); /* encryption is not a verified editor key */
    assert(subscribe(1,19,1)==0 && hyperrig_ble_midi_kept() && hr_bt_app_midi_kept(1));
    assert(hyperrig_ble_midi_listening()==2 && hr_bt_app_midi_listening(1)==1);
    hyperrig_ble_midi_turn();assert(saved_size==14);
    assert(saved[0]==1 && saved[1]==42 && saved[6]==47);
    hyperrig_air_turn(1);assert(!L01c26890[1532]);
    hyperrig_air_turn(90002);assert(!dropped);
    assert(hr_bt_app_att_write(1,18,0,0,bytes,5)==0 && midi_bytes==12);
    assert(hr_bt_app_att_write(1,6,0,0,bytes,3)==0 && forwarded==1);
    disconnect_link(2);assert(half(82)==1 && !closes);
    wput(1280,71);wput(1304,0x12345678);
    disconnect_link(1);assert(!half(82) && !half(84) && word(1284)==71);
    assert(word(1304)==0x12345678); /* preserve the unrelated ring/statistics field */
    assert(!hyperrig_ble_midi_kept() && !hyperrig_ble_midi_listening() && closes==1 && visibility==1);
    connect_link(1);assert(!hyperrig_ble_midi_kept());
    hyperrig_air_turn(90003);assert(!dropped);
    pair(1);assert(confirms==2);encrypted(1);
    assert(hyperrig_ble_midi_only() && !console_helpers_key_window() && !hr_bt_app_editor_authorized(1));
    assert(subscribe(1,19,1)==0 && hyperrig_ble_midi_kept());
    assert(subscribe(1,9,1)==8 && hyperrig_ble_midi_only());
    assert(hr_bt_app_att_write(1,18,0,0,bytes,5)==0 && midi_bytes==24);
    assert(hr_bt_app_midi_listening(1)==2 && hyperrig_ble_midi_listening()==1);
    /* Simulate the real key verifier's generation change, not an encrypted bit. */
    L01c26890[1252]=1;wput(1260,word(1260)+1);wput(1256,word(1260));
    assert(hr_bt_app_key_authorized(1) && !hyperrig_ble_midi_only() && console_helpers_key_window());
    assert(hr_bt_app_editor_authorized(1));
    assert(subscribe(1,9,1)==0 && L01c26890[62]==1);
    assert(subscribe(1,15,2)==0 && L01c26890[63]==2);
    { uint8_t p[6]={0xb5,4,1,0,247,0};hr_bt_app_packet_handler(4,0,p,6);assert(half(84)==247); }
    assert(subscribe(1,19,0)==0 && !hyperrig_ble_midi_kept());
    persistence_error=-98;
    assert(!hr_bt_app_editor_authorized(1) && !hr_bt_app_product_midi_only(1));
    assert(hr_bt_app_att_write(1,6,0,0,bytes,3)==14);
    persistence_error=0;
    hyperrig_air_turn(180004);assert(dropped==1);
    disconnect_link(1);assert(!L01c26890[59] && !L01c26890[62] && !L01c26890[63]);
    assert(!hr_bt_app_key_authorized(1) && !locked);
    return 0;
}
'''


SOURCES = [BT / 'ble_app.c', BT / 'ble_app_product.c', PRODUCT / 'ble_midi.c', PRODUCT / 'air.c']


class BleAppProduct(unittest.TestCase):
    def test_existing_midi_and_air_share_real_product_state(self):
        check_native(self, HARNESS, SOURCES)

    def test_unqualified_owner_operations_still_fail_link(self):
        check_native(self, HARNESS, SOURCES, defines=['HR_MISSING_OWNER'],
                     missing=['hr_bt_app_owner_' + op for op in ('open', 'close', 'mtu', 'visibility', 'fault')])


if __name__ == '__main__':
    unittest.main()
