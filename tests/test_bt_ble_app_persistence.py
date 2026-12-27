"""Check the pairing store bridge against a simulation of the SDK cache and storage calls."""
import unittest

from bt_native import BT, check_native

HARNESS = r'''
#include <assert.h>
#include <string.h>
#include "firmware/mini_bt_audio/ble_persistence.h"
_Alignas(4) uint8_t L01c26890[12000];
uint8_t L01c202e8[14];
const int config_le_sm_support_enable=1;
static unsigned locked, reads, writes, faults, forgets;
static int fail_read, fail_write, race;
static uint8_t sdk_metadata[14];
static uint16_t owner_connection;
static uint16_t mask(void) { return *(uint16_t*)(L01c26890+6592); }
static void set_mask(uint16_t m) { *(uint16_t*)(L01c26890+6592)=m; }
static unsigned generation(void) { return *(uint32_t*)(L01c26890+1236); }
static void changed(void) { ++*(uint32_t*)(L01c26890+1236); }
void hr_bt_app_product_lock(void) { assert(!locked);locked=1; }
void hr_bt_app_product_unlock(void) { assert(locked);locked=0; }
void hr_bt_app_owner_status(struct hr_bt_app_owner_status *s)
{ assert(!locked);memset(s,0,sizeof *s);s->connection=owner_connection; }
void hr_bt_app_owner_fault(uint16_t c,int error)
{ assert(!locked && c==owner_connection && error);++faults; }
void hyperrig_ble_midi_forget(void) { ++forgets; }
static uint8_t *record(unsigned id,unsigned *n,unsigned *bit)
{
    if(id==109){*n=34;*bit=1;return L01c26890+6596;}
    if(id==113){*n=14;*bit=2;return L01c26890+6630;}
    assert(id>=114 && id<=118);*n=52;*bit=4u<<(id-114);return L01c26890+6644+52*(id-114);
}
int bond_records_and_prints_bond_read(unsigned id,void *b,unsigned n)
{
    unsigned size,bit;uint8_t *p;
    assert(!locked && L01c26890[1228]);++reads;
    p=record(id,&size,&bit);assert(size==n);
    if(fail_read==(int)id)return -7;
    if(!(mask()&bit))return -1;
    memcpy(b,p,n);if(race)changed();return (int)n;
}
int bond_records_and_prints_bond_write(unsigned id,const void *b,unsigned n)
{
    unsigned size,bit;uint8_t *p;
    assert(!locked && L01c26890[1228]);++writes;
    p=record(id,&size,&bit);assert(size==n);
    if(fail_write==(int)id)return -7;
    if(!(mask()&bit) || memcmp(p,b,n)){memcpy(p,b,n);set_mask((uint16_t)(mask()|bit));changed();}
    return (int)n;
}
uint16_t ble_list_get_count(void) { return sdk_metadata[2]; }
void ble_list_config_reset(uint8_t capacity,uint8_t cover)
{
    assert(capacity==5 && cover==1 && (sdk_metadata[1]&15)==5);
    sdk_metadata[1]=(uint8_t)((sdk_metadata[1]&0xc0)|0x15);
    (void)syscfg_write(113,sdk_metadata,14);
}
uint8_t ble_list_clear_all(void)
{
    uint8_t key[52];unsigned i;
    memset(key,255,sizeof key);
    for(i=0;i<5;++i)if(sdk_metadata[4+i]!=255)(void)syscfg_write((uint16_t)(114+i),key,52);
    sdk_metadata[2]=sdk_metadata[3]=0;memset(sdk_metadata+4,255,10);
    (void)syscfg_write(113,sdk_metadata,14);
    return 1; /* Inspected SDK ignores write return values; bridge must catch failures. */
}
static void seed(int empty)
{
    uint8_t *p=L01c26890+6630;
    L01c26890[1228]=1;set_mask((uint16_t)(empty?3:7));
    L01c26890[6596]=0xa1;L01c26890[6597]=0x55;
    p[0]=7;p[1]=0x15;p[2]=(uint8_t)!empty;p[3]=0;memset(p+4,255,10);
    memset(L01c26890+6644,255,260);
    if(!empty){p[4]=0;memset(L01c26890+6644,3,52);L01c26890[6644+38]=0x1a;}
    memset(L01c202e8,255,14);
}
static void simulate_sm_init(void)
{
    uint8_t bytes[52];unsigned i;
    assert(syscfg_read(113,sdk_metadata,14)==14);
    for(i=0;i<5;++i){int n=syscfg_read((uint16_t)(114+i),bytes,52);assert(n==52 || n==-1);}
    assert(syscfg_read(109,bytes,34)==34);
}
int main(int argc,char **argv)
{
    const char *mode=argc>1?argv[1]:"normal";
    uint8_t bytes[52],metadata[14];unsigned before;
    seed(!strcmp(mode,"empty"));
    if(!strcmp(mode,"early")){
        assert(syscfg_read(113,metadata,14)==-94 && !reads && !writes);
        assert(hr_bt_persistence_prepare()==-100);return 0;
    }
    if(!strcmp(mode,"unloaded")){
        L01c26890[1228]=0;assert(hr_bt_persistence_prepare()==-94 && !reads && !writes);return 0;
    }
    if(!strcmp(mode,"missing")){
        set_mask(1);assert(hr_bt_persistence_prepare()==-98 && !writes);return 0;
    }
    if(!strcmp(mode,"capacity")){
        L01c26890[6631]=0x1a;assert(hr_bt_persistence_prepare()==-98 && !writes);return 0;
    }
    if(!strcmp(mode,"corrupt")){
        L01c26890[6596]=0;assert(hr_bt_persistence_prepare()==-98 && !writes);return 0;
    }
    if(!strcmp(mode,"race")){
        race=1;assert(hr_bt_persistence_prepare()==-100 && !writes);return 0;
    }
    assert(hr_bt_persistence_prepare()==0 && !writes && !memcmp(L01c202e8,L01c26890+6630,14));
    assert(hr_bt_app_require_bond_backend()==-94);
    if(!strcmp(mode,"repair")){
        memcpy(metadata,L01c26890+6630,14);metadata[2]=0;memset(metadata+4,255,10);
        assert(syscfg_write(113,metadata,14)==-98 && !writes && !faults);
        assert(L01c26890[6632]==1);return 0;
    }
    if(!strcmp(mode,"classic")){
        assert(syscfg_read(62,bytes,32)==-95 && !writes);return 0;
    }
    simulate_sm_init();before=generation();
    assert(hr_bt_app_require_bond_backend()==0 && !hr_bt_persistence_error());
    assert(writes==1 && generation()==before); /* Actual identical-record write helper call. */
    owner_connection=0x50;
    if(!strcmp(mode,"readfail")){
        fail_read=109;assert(syscfg_read(109,bytes,34)==-7 && faults==1);
        assert(hr_bt_app_require_bond_backend()==-7);return 0;
    }
    if(!strcmp(mode,"cache")){
        sdk_metadata[2]=0;
        assert(hr_bt_persistence_check()==-98 && faults==1 && L01c202e8[2]==1);return 0;
    }
    if(!strcmp(mode,"writefail")){
        memset(bytes,1,52);bytes[38]=10;fail_write=115;
        assert(syscfg_write(115,bytes,52)==-7 && faults==1);
        assert(syscfg_read(109,bytes,34)==-7 && faults==1);return 0;
    }
    if(!strcmp(mode,"external")){
        memcpy(metadata,sdk_metadata,14);metadata[2]=0;memset(metadata+4,255,10);
        assert(bond_records_and_prints_bond_write(113,metadata,14)==14);
        assert(syscfg_read(109,bytes,34)==-98 && faults==1);return 0;
    }
    if(!strcmp(mode,"empty")){
        assert(ble_list_get_count()==0 && L01c202e8[2]==0 && !hr_bt_persistence_error());return 0;
    }
    memset(bytes,5,52);bytes[38]=0x1a;
    before=generation();assert(syscfg_write(115,bytes,52)==52 && generation()==before+1);
    sdk_metadata[2]=2;sdk_metadata[5]=1;
    assert(syscfg_write(113,sdk_metadata,14)==14 && generation()==before+2);
    assert(L01c202e8[2]==2 && !memcmp(L01c202e8,sdk_metadata,14));
    assert(syscfg_read(115,bytes,52)==52 && bytes[0]==5 && bytes[38]==0x1a);
    before=writes;assert(hr_bt_persistence_forget_ble()==-100 && !forgets && writes==before);
    owner_connection=0;L01c26890[61]=1;
    assert(hr_bt_persistence_forget_ble()==0 && forgets==1 && !L01c202e8[2]);
    assert(!memcmp(L01c202e8,L01c26890+6630,14));
    set_mask(3); /* The original outer forget flow then removes key validity bits. */
    assert(syscfg_read(114,bytes,52)==-1 && !hr_bt_persistence_error());
    assert(!faults && !locked);
    return 0;
}
'''


class BleAppPersistence(unittest.TestCase):
    def test_real_bridge_preflight_cache_coherence_and_fail_closed_errors(self):
        check_native(self, HARNESS, [BT / 'ble_persistence.c'],
                     modes=['normal', 'empty', 'early', 'unloaded', 'missing', 'capacity', 'corrupt',
                            'race', 'repair', 'classic', 'readfail', 'cache', 'writefail', 'external'])


if __name__ == '__main__':
    unittest.main()
