/* The boot caller is the resident main task, immediately before it creates
 * btinit. This is the ordinary journal's sole writer, before its main loop. */
#include <stdint.h>
#include <stddef.h>
extern void *memcpy(void *,const void *,size_t);
extern void *memset(void *,int,size_t);
extern int memcmp(const void *, const void *,size_t);

extern uint8_t L01c26890[], L01c3743c[], L01c25438[], L02035810[];
extern int storage_control_control(unsigned, void *);
extern int mode_and_settings_record_read(unsigned, void *, unsigned);
extern int mode_and_settings_global_check(const void *, unsigned);
extern int mode_and_settings_page_check(const void *);
extern int capture_metadata_erased(const void *, unsigned);
extern uint32_t audio_pause_crc32(const void *, unsigned);
extern int settings_store_block_write(const void *, unsigned);
extern int bond_records_and_prints_bond_write(unsigned, const void *, unsigned);
extern int phase3_p3_task_create(void (*)(void *), const char *);
extern void storage_coordination_notify(unsigned, int, unsigned);

static int no_bond_record(void)
{
    uint32_t page[32];
    for (unsigned slot = 0; slot < 30; ++slot) {
        int rc = mode_and_settings_record_read(slot * 128u, page, sizeof page);
        if (rc) return rc;
        if (capture_metadata_erased(page,sizeof page)) continue;
        /* Anything outside the resident's two CRC-validated unrelated page
         * formats could be a truncated/unknown bond record. Preserve it. */
        if (!mode_and_settings_global_check(page,88) && !mode_and_settings_page_check(page)) return -98;
    }
    return 0;
}

int hr_bt_prepare_virgin_bonds(void)
{
    uint8_t raw_uid[16];
    uint8_t *const record = L01c25438;
    uint8_t *const payload = record + 40;
    uint8_t *const identity = payload + 4;
    uint8_t *const metadata = payload + 38;
    unsigned mask = *(volatile uint16_t *)(L01c26890 + 6592);
    if (mask) return 0; /* The combined stack validates every existing record. */
    if (!L01c26890[1228] || *(volatile uint32_t *)(L01c26890 + 1240) ||
        *(volatile uint16_t *)(L01c26890 + 82) || L01c26890[60] ||
        !L01c3743c[16] || !*(volatile uint32_t *)(L01c3743c + 24) ||
        !*(volatile uint32_t *)(L01c3743c + 28)) return -94;
    if (storage_control_control(402,raw_uid) || memcmp(raw_uid,L01c3743c,sizeof raw_uid)) return -98;
    /* A cleared mask beside surviving key bytes is inconsistent. */
    if (!capture_metadata_erased(L01c26890 + 6596, 34+14+5*52)) return -98;
    int rc = no_bond_record();
    if (rc) return rc;
    memset(record,0,40);
    memcpy(payload,L01c26890+6592,380);
    memcpy(record+16,L02035810+833,6);
    ((uint32_t *)record)[0] = 0x42474b54u;
    ((uint32_t *)record)[1] = 380;
    ((uint32_t *)record)[3] = 1282;
    payload[0] = 3;
    identity[0] = 0xa1;
    identity[1] = 0x55;
    /* sm_init's two independent 16-byte fields consume the low two bytes
     * of each of the same sixteen hardware random words on this target. */
    uint16_t first = 0, changed = 0;
    for (unsigned i = 0; i < 16; ++i) {
        uint32_t noise = *(volatile const uint32_t *)(uintptr_t)80640;
        if (!i) first = (uint16_t)noise;
        changed |= (uint16_t)noise ^ first;
        identity[2+i] = (uint8_t)noise;
        identity[18+i] = (uint8_t)(noise >> 8);
    }
    if (!changed) return -98;
    metadata[0] = 7;
    metadata[1] = 0x15;
    metadata[2] = metadata[3] = 0;
    memset(metadata+4,255,10);
    ((uint32_t *)record)[2] = audio_pause_crc32(payload,380);
    rc = settings_store_block_write(record,420);
    /* A full journal leaves the original settings intact. Its compactor
     * temporarily keeps them only in RAM across a sector erase, so a first
     * boot may only append the new record to existing free pages. */
    if (rc) return rc;
    if (bond_records_and_prints_bond_write(109,identity,34) != 34 ||
        bond_records_and_prints_bond_write(113,metadata,14) != 14) return -98;
    *(volatile uint32_t *)(L01c26890+1240) = 420;
    return 0;
}

int hr_bt_create_init_task(void (*entry)(void *),const char *name)
{
    /* The original task owns definitive identity verification and error
     * reporting. On a provisioning failure the empty store still fails. */
    int result = hr_bt_prepare_virgin_bonds();
    if (result) storage_coordination_notify(32,-51,(unsigned)result);
    return phase3_p3_task_create(entry,name);
}
