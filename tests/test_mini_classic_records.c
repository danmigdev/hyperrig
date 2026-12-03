/* Host-side regression cases for a fixed-size Classic SDK database on the private sibling. */
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "../firmware/ultrarig/mini/classic_records.c"

enum { CAP = 1920, FIRST_ADDR = 4096, SECOND_ADDR = 6144 };
static uint8_t first[CAP], second[CAP], saved_old[CAP], old_sdk[ROW];
unsigned char L01c26890[8000], L01c3743c[80];
static unsigned holds, writes, allocated, read_error, write_error, no_heap, legacy_present;
static int move_result;
void storage_coordination_notify(unsigned type,int code,unsigned value) {
    assert(type==32 && code==-53 && value<=1);
}
int L02040614(void *mutex) { assert(mutex == L01c26890+3748); ++holds; return 0; }
void L0204074c(void *mutex) { assert(mutex == L01c26890+3748 && holds); --holds; }
void *L0203c15c(unsigned n) { if (no_heap) return NULL; ++allocated; return malloc(n); }
void L0203d218(void *p) { assert(p && allocated); free(p); --allocated; }
void *effect_enable_memset(void *p,int ch,unsigned n) { return memset(p,ch,n); }
void *effect_parameter_support_memmove(void *p,const void *q,unsigned n) { return memmove(p,q,n); }
int capture_journal_compare(const void *p,const void *q,unsigned n) { return memcmp(p,q,n); }
uint32_t preset_storage_checksum(const void *data,unsigned n) {
    uint32_t crc=UINT32_MAX;
    for (const uint8_t *p=data;n--;) {
        crc ^= *p++;
        for (int j=0;j<8;++j) crc=(crc>>1) ^ ((0u-(crc&1u))&0xedb88320u);
    }
    return ~crc;
}
void preset_storage_preparation_prepare(void) { assert(holds); }
int preset_storage_address(unsigned slot) { assert(slot==PRIVATE || slot==OWN); return slot==PRIVATE?SECOND_ADDR:FIRST_ADDR; }
int storage_control_read(unsigned address,void *buffer,unsigned n) {
    if (read_error) return -1;
    assert((address==FIRST_ADDR || address==SECOND_ADDR) && n<=CAP);
    memcpy(buffer,address==FIRST_ADDR?first:second,n);
    return 0;
}
int preset_storage_preparation_record_copy(unsigned addr,void *buf) {
    uint32_t words[2];
    if (storage_control_read(addr,words,sizeof words)) return -2;
    if (words[0]!=PRESET_MAGIC || words[1]>MAX_PAYLOAD) return 0;
    unsigned size=HEAD+words[1];
    return storage_control_read(addr,buf,size)?-2:(int)size;
}
int preset_storage_preparation_replace_pair(unsigned pair,const void *left,unsigned n,const void *right,unsigned m) {
    assert(holds && pair==PAIR && n<=CAP && m<=CAP);
    if (write_error) return -2;
    memset(first,255,CAP); memset(second,255,CAP);
    if (n) memcpy(first,left,n);
    if (m) memcpy(second,right,m);
    ++writes;
    return 0;
}
int hyperrig_own_move_old_pair(void) {
    if (move_result!=1) return move_result;
    memcpy(saved_old,second,CAP); memset(second,255,CAP); return 1;
}
int phase3_p9_vm_init_check(void) { return legacy_present; }
int phase3_p9_vm_read(unsigned index,void *buf,unsigned n) {
    assert(n==ROW && !holds);
    if (index!=70) return -510;
    memcpy(buf,old_sdk,n); return n;
}
static void reset(void) {
    assert(!holds && !allocated);
    memset(first,255,CAP); memset(second,255,CAP); opened=0;
    writes=no_heap=read_error=write_error=legacy_present=0; move_result=1;
    L01c3743c[16]=L01c26890[1228]=1;
}
static int row(unsigned id,uint8_t data[ROW],int put) {
    assert(hr_classic_vm_ops.open(id,ROW)); assert(!hr_classic_vm_ops.seek(0,0));
    int count=put?hr_classic_vm_ops.write(data,ROW):hr_classic_vm_ops.read(data,ROW);
    assert(!hr_classic_vm_ops.close() && !holds && !allocated); return count;
}
static void old_preset(uint8_t *where,unsigned n,uint8_t seed) {
    for (unsigned i=0;i<HEAD+n;i++) where[i]=(uint8_t)(seed+13*i);
    uint32_t h[]={PRESET_MAGIC,n}; memcpy(where,h,sizeof h);
}
int main(void) {
    uint8_t pattern[ROW],actual[ROW],zero[ROW]={0},saved_first[CAP],saved_second[CAP],copy[CAP];
    for (unsigned i=0;i<ROW;i++) pattern[i]=(uint8_t)(5+17*i);
    reset();
    assert(!db_open(61,32) && !db_open(83,32) && !db_open(62,31));
    assert(db_open(62,32) && !db_open(63,32) && db_seek(1,0)==-1 && !db_write(pattern,ROW));
    for (unsigned id=FIRST;id<FIRST+COUNT;id++) {
        memset(actual,0xff,ROW); assert(row(id,actual,0)==ROW && !memcmp(actual,zero,ROW));
    }
    assert(!writes);
    old_preset(first,159,0x33); memcpy(saved_first,first,CAP);
    for (unsigned id=FIRST;id<FIRST+COUNT;id++) {
        pattern[0]=(uint8_t)id;
        assert(row(id,pattern,1)==ROW && row(id,actual,0)==ROW && !memcmp(actual,pattern,ROW));
    }
    assert(writes==COUNT && !memcmp(first,saved_first,CAP));
    unsigned count=writes; assert(row(82,pattern,1)==ROW && writes==count);
    assert(!preset_storage_preparation_record_copy(SECOND_ADDR,copy)); /* legacy public reader */
    assert(hr_classic_copy_sibling(SECOND_ADDR,copy)==sizeof(struct database) && !memcmp(copy,second,sizeof(struct database)));
    memcpy(saved_second,second,CAP);
    old_preset(first,310,0x19); memcpy(saved_first,first,CAP);
    write_error=1; pattern[1]^=1; assert(!row(62,pattern,1));
    assert(!memcmp(first,saved_first,CAP) && !memcmp(second,saved_second,CAP)); write_error=0;
    no_heap=1; assert(!row(62,pattern,1)); no_heap=0;
    read_error=1; assert(!row(62,actual,0) && !row(62,pattern,1)); read_error=0;
    second[30]^=1; assert(!row(62,actual,0) && !row(62,pattern,1) && writes==count);
    reset(); old_preset(second,83,0x51); memcpy(saved_second,second,CAP);
    move_result=0; assert(!row(62,pattern,1) && !memcmp(saved_second,second,CAP));
    move_result=1; assert(row(62,pattern,1)==ROW && !memcmp(saved_old,saved_second,CAP));
    reset(); legacy_present=1; memcpy(old_sdk,pattern,ROW);
    assert(row(70,actual,0)==ROW && !memcmp(actual,old_sdk,ROW));
    assert(row(63,pattern,1)==ROW); legacy_present=0;
    assert(row(70,actual,0)==ROW && !memcmp(actual,old_sdk,ROW));
    puts("Classic SDK rows 62..82: virgin/read/write/duplicate, private sibling, migration, corruption, allocation and I/O failures passed");
    return 0;
}
