/* The SDK's three Classic databases use 21 fixed records of 32 bytes. Keep
 * them in private slot 11B of the product's copy-on-write preset store. 11A
 * remains owned by own.c. Older firmware ignores this record's private magic.
 * The SDK serializes the file operations. The resident recursive storage
 * mutex also serializes them with the main task's preset/own-settings writes. */
#include <stdint.h>
#define CLASSIC_CODE __attribute__((section(".bt_stack_code")))

enum { FIRST = 62, COUNT = 21, ROW = 32, OWN = 30, PRIVATE = 31, PAIR = 15,
       PRESET_MAGIC = 0x51474b54, PRIVATE_MAGIC = 0x31424348, HEAD = 40, MAX_PAYLOAD = 1880 };
enum { ABSENT = 0, PRESENT = 1, OLD_PRESET = 2, BAD = -1 };

struct database {
    uint32_t magic, length, checksum;
    uint8_t rows[COUNT][ROW];
};
extern unsigned char L01c26890[], L01c3743c[];
extern int L02040614(void *mutex);
extern void L0204074c(void *mutex);
extern void *L0203c15c(unsigned bytes);
extern void L0203d218(void *memory);
extern void *effect_enable_memset(void *, int, unsigned);
extern void *effect_parameter_support_memmove(void *, const void *, unsigned);
extern int capture_journal_compare(const void *, const void *, unsigned);
extern int storage_control_read(unsigned address, void *buffer, unsigned size);
extern uint32_t preset_storage_checksum(const void *buffer, unsigned size);
extern void preset_storage_preparation_prepare(void);
extern int preset_storage_address(unsigned slot);
extern int preset_storage_preparation_record_copy(unsigned address, void *buffer);
extern int preset_storage_preparation_replace_pair(unsigned pair, const void *first, unsigned first_size,
                                                   const void *second, unsigned second_size);
extern int hyperrig_own_move_old_pair(void);
extern int phase3_p9_vm_init_check(void);
extern int phase3_p9_vm_read(unsigned index, void *buffer, unsigned size);
extern void storage_coordination_notify(unsigned type, int subcode, unsigned value);

CLASSIC_CODE int hr_classic_store_lock(void) { return L02040614(L01c26890 + 3748); }
CLASSIC_CODE void hr_classic_store_unlock(void) { L0204074c(L01c26890 + 3748); }

CLASSIC_CODE int hr_classic_restore_pair(unsigned pair, const void *first, unsigned first_size,
                            const void *second, unsigned second_size)
{
    if (hr_classic_store_lock()) return -100;
    int result = preset_storage_preparation_replace_pair(pair,first,first_size,second,second_size);
    hr_classic_store_unlock();
    return result;
}

static CLASSIC_CODE int file_read(unsigned address, struct database *db)
{
    uint32_t header[3];
    if (!address) return ABSENT;
    if (storage_control_read(address, header, sizeof header)) return BAD;
    if (header[0] == PRESET_MAGIC) return OLD_PRESET;
    if ((header[0] & header[1] & header[2]) == UINT32_MAX) return ABSENT;
    if (header[0] != PRIVATE_MAGIC || header[1] != sizeof db->rows ||
        storage_control_read(address, db, sizeof *db) ||
        preset_storage_checksum(db->rows, sizeof db->rows) != db->checksum) return BAD;
    return PRESENT;
}

/* Preserve the private sibling using the 1,920-byte buffer already owned by
 * the ordinary preset writer. The public record reader still rejects it. */
CLASSIC_CODE int hr_classic_copy_sibling(unsigned address, void *buffer)
{
    if (address && address == (unsigned)preset_storage_address(PRIVATE)) {
        int state = file_read(address, buffer);
        if (state == PRESENT) return sizeof(struct database);
        if (state == BAD) return -2;
        if (state == ABSENT) return 0;
    }
    return preset_storage_preparation_record_copy(address, buffer);
}

/* An unprovisioned SDK row reads as a complete zero-filled row. Preserve
 * real records on pedals with a previously usable vendor database. */
static CLASSIC_CODE int initial_row(unsigned index, void *to)
{
    if (phase3_p9_vm_init_check()) {
        int count = phase3_p9_vm_read(index, to, ROW);
        if (count == ROW) return ROW;
        if (count != -510 && count != 0) return 0;
    }
    effect_enable_memset(to,0,ROW);
    return ROW;
}

static CLASSIC_CODE int save(const struct database *db)
{
    unsigned address = preset_storage_address(OWN);
    uint32_t header[2];
    unsigned length = 0;
    void *sibling = 0;
    if (address) {
        if (storage_control_read(address,header,sizeof header)) return 0;
        if (header[0] == PRESET_MAGIC) {
            if (header[1] > MAX_PAYLOAD) return 0;
            length = HEAD + header[1];
            sibling = L0203c15c(length);
            if (!sibling) return 0;
            if (preset_storage_preparation_record_copy(address,sibling) != (int)length) {
                L0203d218(sibling);
                return 0;
            }
        } else if ((header[0] & header[1]) != UINT32_MAX) return 0;
    }
    int result = preset_storage_preparation_replace_pair(PAIR,sibling,length,db,sizeof *db);
    if (sibling) L0203d218(sibling);
    return result ? 0 : ROW;
}

static unsigned opened;
static CLASSIC_CODE int db_open(unsigned index, unsigned size)
{
    if (opened || index-FIRST >= COUNT || size != ROW || !L01c3743c[16] || !L01c26890[1228]) return 0;
    opened=index;
    return 1;
}

static CLASSIC_CODE int transfer(void *data, unsigned size, int writing)
{
    if (!opened || !data || size != ROW || hr_classic_store_lock()) return 0;
    int result = 0, locked = 1;
    struct database *db = L0203c15c(sizeof *db);
    if (!db) goto out;
    preset_storage_preparation_prepare();
    int state = file_read(preset_storage_address(PRIVATE),db);
    if (state == BAD) goto out;
    unsigned slot = opened-FIRST;
    if (!writing) {
        if (state == PRESENT) {
            effect_parameter_support_memmove(data,db->rows[slot],ROW);
            result = ROW;
        } else {
            hr_classic_store_unlock();
            locked = 0;
            result = initial_row(opened,data);
        }
        goto out;
    }
    if (state != PRESENT) {
        /* The legacy VM takes its own mutex before it reads flash. Keep the
         * same lock order, then recheck the private slot under the store lock. */
        hr_classic_store_unlock();
        locked = 0;
        db->magic = PRIVATE_MAGIC;
        db->length = sizeof db->rows;
        for (unsigned i=0; i<COUNT; ++i)
            if (initial_row(FIRST+i,db->rows[i]) != ROW) goto out;
        if (hr_classic_store_lock()) goto out;
        locked = 1;
        state = file_read(preset_storage_address(PRIVATE),db);
        if (state == BAD || (state == OLD_PRESET && hyperrig_own_move_old_pair() != 1)) goto out;
    }
    if (state == PRESENT && !capture_journal_compare(data,db->rows[slot],ROW)) {
        result = ROW;
        goto out;
    }
    effect_parameter_support_memmove(db->rows[slot],data,ROW);
    db->checksum = preset_storage_checksum(db->rows,sizeof db->rows);
    result = save(db);
out:
    if (db) {
        effect_enable_memset(db,0,sizeof *db);
        L0203d218(db);
    }
    if (locked) hr_classic_store_unlock();
    return result;
}

static CLASSIC_CODE int db_read(void *data, unsigned size) { return transfer(data,size,0); }
static CLASSIC_CODE int db_write(void *data, unsigned size)
{
    int result = transfer(data,size,1);
    storage_coordination_notify(32,-53,result == ROW);
    return result;
}
static CLASSIC_CODE int db_seek(unsigned offset, unsigned origin)
{
    if (opened && !offset && !origin) return 0;
    opened = 0;
    return -1;
}
static CLASSIC_CODE int db_close(void) { opened = 0; return 0; }

const struct classic_file_ops {
    int (*open)(unsigned,unsigned);
    int (*read)(void *,unsigned);
    int (*write)(void *,unsigned);
    int (*seek)(unsigned,unsigned);
    int (*close)(void);
} hr_classic_vm_ops = {db_open,db_read,db_write,db_seek,db_close};
