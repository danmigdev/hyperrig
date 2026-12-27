"""Check Bluetooth identity preparation and readback with simulated radio calls."""
import unittest

from bt_native import BT, check_native

HARNESS = r'''
#include <assert.h>
#include <string.h>
#include "firmware/mini_bt_audio/ble_app_boot.h"
_Alignas(4) uint8_t L01c26890[4096], L01c3743c[80];
int storage_control_control(unsigned command,void *buffer)
{ assert(command==402);memcpy(buffer,L01c3743c,16);return 0; }
static unsigned locked, preparations, setters, derivations, powers;
static int store_error, set_error, rf_error;
static uint8_t controller[6], classic[6];
uint8_t gbredr_local_dev[39];
static unsigned classic_setters;
void lmp_hci_write_local_address(const uint8_t *p) { memcpy(classic,p,6);++classic_setters; }
void lmp_hci_read_local_address(uint8_t *p) { memcpy(p,classic,6); }
void lmp_hci_write_local_name(const char *p) { assert(strlen(p)<=23);strcpy((char*)gbredr_local_dev+7,p);++classic_setters; }
static struct hr_bt_app_ll_policy policy;
static const uint8_t source[6]={0x24,0x12,0x34,0x56,0x78,0xc0};
static const uint8_t expected[6]={0xba,0x21,0xf7,0x56,0x78,0xc0};
void hr_bt_app_product_lock(void) { assert(!locked);locked=1; }
void hr_bt_app_product_unlock(void) { assert(locked);locked=0; }
int hr_bt_persistence_prepare(void) { assert(!locked);++preparations;return store_error; }
const uint8_t *hr_bt_app_name(uint16_t *length)
{ assert(!locked);*length=L01c26890[56];return L01c26890+2072; }
void lib_make_ble_address(uint8_t *to,uint8_t *from)
{ assert(!locked && memcmp(from,source,6)==0);++derivations;memcpy(to,expected,6); }
int le_controller_set_mac(void *p)
{ assert(!locked && memcmp(p,expected,6)==0);++setters;if(!set_error)memcpy(controller,p,6);return set_error; }
int le_controller_get_mac(void *p) { memcpy(p,controller,6);return 0; }
struct hr_bt_app_ll_policy *ll_hci_param_config_get(void) { return &policy; }
void set_ll_hci_param_config(int type,int value)
{ assert(type==0 && value==0);policy.own_address_type=0; }
void bt_max_pwr_set(uint8_t p,uint8_t pg,uint8_t iq,uint8_t ble)
{ assert(!locked && p==6 && pg==6 && iq==6 && ble==6);++powers; }
#ifndef HR_MISSING_RF
int hr_bt_app_require_rf_calibration(void) { assert(!locked);return rf_error; }
#endif
int main(int argc,char **argv)
{
    const char *mode=argc>1 ? argv[1] : "good";
    L01c3743c[16]=1;*(uint32_t*)(L01c3743c+24)=1;*(uint32_t*)(L01c3743c+28)=1;
    L01c26890[56]=13;L01c26890[1204]=1;
    memcpy(L01c26890+2072,"HyperRig 78C0",13);memcpy(L01c26890+1584,source,6);
    policy.own_address_type=1;policy.advertising_filter=2;
    assert(hr_bt_app_require_radio_identity()==-94 && !preparations && !setters);
    if (!strcmp(mode,"busy")) {
        L01c26890[60]=1;assert(hr_bt_app_boot_prepare()==-100 && !preparations);return 0;
    }
    if (!strcmp(mode,"id")) {
        L01c3743c[16]=0;assert(hr_bt_app_boot_prepare()==-94 && !preparations && !setters);return 0;
    }
    if (!strcmp(mode,"store")) store_error=-42;
    if (!strcmp(mode,"setter")) set_error=-43;
    if (!strcmp(mode,"store")) {
        assert(hr_bt_app_boot_prepare()==-42 && !setters && !powers);
        assert(hr_bt_app_require_radio_identity()==-42);return 0;
    }
    if (!strcmp(mode,"setter")) {
        assert(hr_bt_app_boot_prepare()==-43 && setters==1 && !powers);
        assert(hr_bt_app_require_radio_identity()==-43);return 0;
    }
    assert(hr_bt_app_boot_prepare()==0 && preparations==1 && derivations==1 && setters==1 && powers==1);
    assert(!policy.own_address_type && policy.advertising_filter==2);
    assert(hr_bt_app_boot_prepare()==-100);
    if (!strcmp(mode,"rf")) {
        rf_error=-77;assert(hr_bt_app_require_radio_identity()==-77);
        assert(hr_bt_app_boot_error()==-77 && setters==1 && powers==1);return 0;
    }
    assert(hr_bt_app_require_radio_identity()==0 && setters==1 && powers==1 && classic_setters==2);
    assert(hr_bt_app_boot_prepare()==-100);
    if (!strcmp(mode,"policy")) policy.own_address_type=1;
    else if (!strcmp(mode,"classic")) gbredr_local_dev[7]^=1;
    else controller[0]^=1;
    assert(hr_bt_app_require_radio_identity()==-98 && setters==1 && powers==1);
    assert(hr_bt_app_boot_error()==-98 && !locked);
    return 0;
}
'''


class BleAppBoot(unittest.TestCase):
    def test_cold_preparation_and_profile_readback_are_distinct(self):
        check_native(self, HARNESS, [BT / 'ble_app_boot.c'],
                     modes=['good', 'busy', 'id', 'store', 'setter', 'rf', 'policy', 'classic'])

    def test_unproved_rf_owner_cannot_link(self):
        check_native(self, HARNESS, [BT / 'ble_app_boot.c'], defines=['HR_MISSING_RF'],
                     missing=['hr_bt_app_require_rf_calibration'])


if __name__ == '__main__':
    unittest.main()
