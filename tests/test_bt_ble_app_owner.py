"""Exercise the BLE command bridge with the product MIDI sender and simulated SDK calls."""
import unittest

from bt_native import BT, PRODUCT, check_native

HARNESS = r'''
#include <assert.h>
#include <limits.h>
#include <stdarg.h>
#include <string.h>
#include "firmware/mini_bt_audio/ble_command_bridge.h"
_Alignas(4) uint8_t L01c26890[12000], L01c1f180[64];
const int config_stack_modules=5, CONFIG_BTCTLER_TWS_ENABLE=0;
static unsigned locked, commands, last_command, last_enable, null_inits, mtu_calls, send_calls;
static int fail_command, radio_error, bond_error, fake_init, editor_allowed=1, control_size=188;
static uint16_t sdk_connection, sdk_payload, ccc[20];
static uint8_t *sdk_ram;
static const uint8_t *queued_response, *queued_advertising;
static const uint16_t *queued_parameters;
static uint8_t sent[64];
static unsigned sent_size, sent_handle;
static uint32_t room; /* no-PIE keeps this below 4GiB for the legacy uint32 pointer ABI */
static void set_link(uint16_t c) { *(uint16_t *)(L01c26890+82)=c; }
void hr_bt_app_product_lock(void) { assert(!locked);locked=1; }
void hr_bt_app_product_unlock(void) { assert(locked);locked=0; }
#ifndef HR_MISSING_BOOT_GATES
int hr_bt_app_require_radio_identity(void) { assert(!locked);return radio_error; }
int hr_bt_app_require_bond_backend(void) { assert(!locked);return bond_error; }
#endif
const uint8_t *hr_bt_app_name(uint16_t *n)
{ static const uint8_t name[]="HyperRig 1234";assert(!locked);*n=13;return name; }
void hr_bt_app_state_init(void) { assert(!locked);memset(ccc,0,sizeof ccc); }
int att_need_ctrl_ramsize(void) { return control_size; }
uint16_t ble_vendor_set_default_att_mtu(uint16_t mtu) { assert(mtu==247);return mtu; }
uint16_t att_get_default_conn_handle(void) { return sdk_connection; }
uint16_t att_get_ccc_config(uint16_t h) { assert(h<20);return ccc[h]; }
void att_send_init(uint16_t c,uint8_t *p,uint16_t n,uint16_t payload)
{ assert(locked && !c && !p && !n && !payload);sdk_connection=0;++null_inits; }
void att_send_set_mtu_size(uint16_t c,uint16_t size)
{ assert(locked && c==sdk_connection && size>=20 && size<=244);sdk_payload=size;++mtu_calls; }
int console_helpers_key_window(void) { return editor_allowed; }
int boundary_hooks_att_write(unsigned c,unsigned h,unsigned t,unsigned o,const uint8_t *b,unsigned n)
{ (void)c;(void)h;(void)t;(void)o;(void)b;(void)n;assert(0);return -1; }
int hyperrig_midi_events(const uint8_t *p,unsigned n) { (void)p;(void)n;assert(0);return 0; }
int hyperrig_att_write(unsigned,unsigned,unsigned,unsigned,const uint8_t *,unsigned);
unsigned hyperrig_ble_midi_send(const uint8_t *,unsigned,uint32_t);
void hyperrig_air_turn(uint32_t now);
int ble_user_cmd_prepare(int command,int argc,...)
{
    va_list ap;
    int a, n, attribute, type, c;
    void *p;
    ++commands;last_command=(unsigned)command;
    va_start(ap,argc);
    switch(command) {
    case 1:
        assert(argc==1);a=va_arg(ap,int);assert(a==0 || a==1);
        if (command!=fail_command) last_enable=(unsigned)a;
        break;
    case 2:
        assert(argc==3 && va_arg(ap,int)==160 && va_arg(ap,int)==0 && va_arg(ap,int)==7);break;
    case 3: case 4:
        assert(argc==2);n=va_arg(ap,int);p=va_arg(ap,void*);
        assert(p && n==(command==3 ? 21 : 15));
        if (command!=fail_command) {
            if (command==3) queued_advertising=p; else queued_response=p;
        }
        break;
    case 7:
        assert(locked && argc==4);
        c=va_arg(ap,int);p=va_arg(ap,void*);n=va_arg(ap,int);a=va_arg(ap,int);
        assert(c>=0x50 && c<=0x5f && p && !((uintptr_t)p&3) && n==1456 && a==244);
        if (command!=fail_command && !fake_init) {
            sdk_connection=(uint16_t)c;sdk_ram=p;sdk_payload=20;
            memset(p,0xa5,(unsigned)n);memset(ccc,0,sizeof ccc);
        }
        break;
    case 26:
        assert(locked && argc==5);c=va_arg(ap,int);attribute=va_arg(ap,int);
        p=va_arg(ap,void*);n=va_arg(ap,int);type=va_arg(ap,int);
        assert(c==sdk_connection && (attribute==8 || attribute==18) && p && n>0 && n<=sdk_payload && !type);
        if(command!=fail_command) {assert(n<=64);memcpy(sent,p,(unsigned)n);sent_size=(unsigned)n;sent_handle=(unsigned)attribute;++send_calls;}
        break;
    case 28:
        assert(locked && argc==2 && va_arg(ap,int)==sdk_connection);p=va_arg(ap,void*);
        if(command!=fail_command) *(uint32_t*)p=512;
        break;
    case 31:
        assert(locked && argc==2);c=va_arg(ap,int);assert(c>=0x50 && c<=0x5f && va_arg(ap,int)==0x13);break;
    case 11:
        assert(locked && argc==2 && va_arg(ap,int)==sdk_connection);p=va_arg(ap,void*);
        queued_parameters=p;assert(queued_parameters[0]==12 && queued_parameters[1]==24 && !queued_parameters[2] && queued_parameters[3]==400);break;
    case 20:
        assert(locked && argc==3 && va_arg(ap,int)==sdk_connection && va_arg(ap,int)==251 && va_arg(ap,int)==2120);break;
    default:assert(0);
    }
    va_end(ap);
    return command==fail_command ? -100 : 0;
}
int main(void)
{
    struct hr_bt_app_owner_status state;
    uint8_t midi[]={0x09,0x90,60,127}, data[21], response[15], on[2]={1,0};
    uint8_t parameters[]={12,0,24,0,0,0,0x90,1};
    uint8_t *first_ram;
    unsigned before;
    assert((uintptr_t)&room<=UINT_MAX);
    sdk_connection=0x50;assert(hr_bt_app_owner_configure()==-100 && !commands);sdk_connection=0;
    radio_error=-41;assert(hr_bt_app_owner_configure()==-41 && !commands);
    radio_error=0;bond_error=-42;assert(hr_bt_app_owner_configure()==-42 && !commands);
    bond_error=0;control_size=187;assert(hr_bt_app_owner_configure()==-98 && !commands);
    control_size=188;
    hr_bt_app_ble_configure();
    hr_bt_app_owner_status(&state);assert(state.configured && !state.connection && !state.last_error);
    assert(commands==5 && !last_enable && queued_advertising && queued_response);
    L01c26890[60]=1;L01c1f180[17]=1;
    assert(hr_bt_app_owner_visibility()==0 && last_enable==1);
    L01c26890[1536]=1;assert(hr_bt_app_owner_visibility()==0 && !last_enable);
    L01c26890[1536]=2;assert(hr_bt_app_owner_visibility()==0 && last_enable==1);
    L01c26890[1536]=0;L01c26890[61]=1;assert(hr_bt_app_owner_visibility()==0 && !last_enable);
    L01c26890[61]=0;
    memcpy(data,queued_advertising,21);memcpy(response,queued_response,15);
    assert(hr_bt_app_legacy_command(2,3,160,0,7,0xdead)==0);
    assert(hr_bt_app_legacy_command(3,2,21,data,0xdead,0xbeef)==0 && queued_advertising!=data);
    assert(hr_bt_app_legacy_command(4,2,15,response,0xdead,0xbeef)==0 && queued_response!=response);
    memset(response,0,sizeof response);assert(queued_response[0]==14 && queued_response[2]=='H');
    data[5]^=1;assert(hr_bt_app_legacy_command(3,2,21,data,0,0)==-95);
    before=commands;
    assert(hr_bt_app_legacy_command(7,4,0,0,0,0)==-95);
    assert(hr_bt_app_legacy_command(8,1,244,0,0,0)==-95);
    assert(hr_bt_app_legacy_command(14,0,0,0,0,0)==-95 && commands==before);
    assert(hr_bt_app_owner_open(0)==-95 && hr_bt_app_owner_open(1)==-95 && hr_bt_app_owner_open(0x60)==-95);
    fail_command=7;assert(hr_bt_app_owner_open(0x50)==-100 && !sdk_connection);
    fail_command=0;fake_init=1;assert(hr_bt_app_owner_open(0x50)==-98 && null_inits==1);
    fake_init=0;assert(hr_bt_app_owner_open(0x50)==0 && sdk_connection==0x50);
    first_ram=sdk_ram;assert(hr_bt_app_owner_open(0x51)==-100);
    set_link(0x50);*(uint16_t*)(L01c26890+84)=23;L01c26890[59]=1;
    assert(hr_bt_app_owner_visibility()==0 && !last_enable);
    assert(hr_bt_app_owner_mtu(0x51,247)==-95);
    assert(hr_bt_app_owner_mtu(0x50,248)==-95 && !mtu_calls);
    assert(hr_bt_app_owner_mtu(0x50,247)==0 && sdk_payload==244 && mtu_calls==1);
    *(uint16_t*)(L01c26890+84)=247;
    assert(hr_bt_app_legacy_command(9,1,(unsigned)(uintptr_t)&room,0,0xdead,0xbeef)==0 && room==512);
    fail_command=28;assert(hr_bt_app_owner_room(&room)==-100 && !room);fail_command=0;
    sdk_connection=0x51;assert(hr_bt_app_owner_room(&room)==-94);sdk_connection=0x50;
    assert(hr_bt_app_legacy_command(10,4,18,midi,4,0)==-93);
    ccc[19]=1;assert(hyperrig_att_write(0x50,19,0,0,on,2)==0);
    hyperrig_air_turn(1);before=commands;hyperrig_air_turn(90002);assert(commands==before);
    assert(hyperrig_ble_midi_send(midi,sizeof midi,0)==5);
    assert(sent_handle==18 && sent_size==5 && sent[0]==0x80 && sent[1]==0x80 && sent[2]==0x90 && sent[3]==60 && sent[4]==127);
    before=send_calls;fail_command=26;assert(hyperrig_ble_midi_send(midi,sizeof midi,0)==0 && send_calls==before);fail_command=0;
    editor_allowed=0;assert(hr_bt_app_owner_send(18,midi,4)==-93);editor_allowed=1;
    ccc[9]=1;assert(hr_bt_app_legacy_command(10,4,8,midi,4,0)==0 && sent_handle==8);
    assert(hr_bt_app_legacy_command(10,4,8,midi,4,1)==-95);
    assert(hr_bt_app_owner_send(8,midi,245)==-95);
    assert(hr_bt_app_legacy_command(11,2,0x50,parameters,0,0)==0 && (const void*)queued_parameters!=(const void*)parameters);
    memset(parameters,0,sizeof parameters);assert(queued_parameters[0]==12 && queued_parameters[3]==400);
    assert(hr_bt_app_legacy_command(20,3,0x50,(void*)(uintptr_t)251,2120,0xbeef)==0);
    assert(hr_bt_app_legacy_command(20,3,0x50,(void*)(uintptr_t)251,0,0)==-95);
    before=commands;assert(hr_bt_app_legacy_command(5,1,0x51,0,0,0)==-95 && commands==before);
    assert(hr_bt_app_legacy_command(5,1,0x50,0,0,0)==0 && sdk_connection==0x50);
    on[0]=0;assert(hyperrig_att_write(0x50,19,0,0,on,2)==0);
    before=commands;hyperrig_air_turn(90003);assert(commands==before+1 && last_command==31);
    fail_command=31;hr_bt_app_owner_fault(0x50,-77);
    hr_bt_app_owner_status(&state);assert(state.quarantined && state.last_error==-77 && state.disconnect_error==-100 && !state.advertising_error);
    assert(hr_bt_app_owner_send(18,midi,4)==-94);
    fail_command=0;assert(hr_bt_app_owner_close(0x51)==-95);
    assert(hr_bt_app_owner_close(0x50)==0 && !sdk_connection && null_inits==2);
    set_link(0);assert(hr_bt_app_owner_visibility()==0 && last_enable==1);
    assert(hr_bt_app_owner_open(0x5f)==0 && sdk_ram==first_ram);
    set_link(0x5f);assert(hr_bt_app_owner_close(0x5f)==0);set_link(0);
    assert(!locked);
    return 0;
}
'''


SOURCES = [BT / 'ble_app_owner.c', BT / 'ble_command_bridge.c', BT / 'ble_app_config.c',
           PRODUCT / 'ble_midi.c', PRODUCT / 'air.c']
# Route the sender's six-argument command and drop callbacks to the bridge for these tests.
DEFINES = ['L0204c744=hr_bt_app_legacy_command', 'console_helpers_ble_drop=hr_bt_app_owner_drop']


class BleAppOwner(unittest.TestCase):
    def test_real_owner_and_private_bridge_with_product_sender(self):
        check_native(self, HARNESS, SOURCES, defines=DEFINES)

    def test_unproven_boot_prerequisites_cannot_link(self):
        check_native(self, HARNESS, SOURCES, defines=[*DEFINES, 'HR_MISSING_BOOT_GATES'],
                     missing=['hr_bt_app_require_radio_identity', 'hr_bt_app_require_bond_backend'])


if __name__ == '__main__':
    unittest.main()
