/* AC79 Classic database file interface, backed by the resident VM store.
 * The selected database_file.c graph serializes calls under its DB mutex
 * and accesses complete records at offset zero. */
#include <stdint.h>

enum { FIRST_RECORD = 62, LAST_RECORD = 82, RECORD_BYTES = 32 };

extern int phase3_p9_vm_read(uint32_t record, void *buffer, uint32_t length);
extern int phase3_p9_vm_write(uint32_t record, const void *buffer, uint32_t length);
extern int phase3_p9_vm_init_check(void);

static uint32_t open_record;

static int record_open(uint32_t index, uint32_t size)
{
    if (open_record || index < FIRST_RECORD || index > LAST_RECORD ||
        size != RECORD_BYTES || !phase3_p9_vm_init_check())
        return 0;
    open_record = index;
    return 1;
}

static int record_read(void *buffer, uint32_t length)
{
    if (!open_record || !buffer || length != RECORD_BYTES)
        return 0;
    return phase3_p9_vm_read(open_record, buffer, length) == RECORD_BYTES ? RECORD_BYTES : 0;
}

static int record_write(const void *buffer, uint32_t length)
{
    if (!open_record || !buffer || length != RECORD_BYTES)
        return 0;
    return phase3_p9_vm_write(open_record, buffer, length) == RECORD_BYTES ? RECORD_BYTES : 0;
}

static int record_seek(uint32_t offset, uint32_t origin)
{
    if (open_record && !offset && !origin)
        return 0;
    open_record = 0;
    return -1;
}

static int record_close(void)
{
    open_record = 0;
    return 0;
}

static const struct classic_vm_ops {
    int (*open)(uint32_t, uint32_t);
    int (*read)(void *, uint32_t);
    int (*write)(const void *, uint32_t);
    int (*seek)(uint32_t, uint32_t);
    int (*close)(void);
} classic_vm = {record_open, record_read, record_write, record_seek, record_close};

const void *bt_vm_interface(void)
{
    return &classic_vm;
}
