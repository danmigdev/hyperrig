#include <stdint.h>

extern unsigned char L01c26890[], L01c1f180[], L01c3743c[];
extern int storage_control_read(unsigned address, void *target, unsigned size);
extern unsigned preset_storage_checksum(const void *data, unsigned size);
extern unsigned preset_application_asset_identity(unsigned crc, unsigned length, const uint8_t *tail);
extern int preset_application_header(unsigned address, unsigned magic, unsigned max, uint32_t header[10]);
extern int L02040614(void *mutex);
extern void L0204074c(void *mutex);

/* The flash-backed source is temporary. Keep the existing private heap copy
 * unchanged until the stock loader has accepted the new capture and caps. The
 * control task also serializes all CSAVE/CDEL and preset operations. The
 * resident NOR driver parks the other core during manual SFC transactions. */
static int verified_view(uint32_t *record, unsigned bytes)
{
    unsigned slot = record[0];
    unsigned current = *(uint32_t *)(L01c26890+676);
    if (!current || current != *(uint32_t *)(L01c1f180+60) ||
        bytes > *(uint32_t *)(L01c1f180+64) || slot >= 15 ||
        bytes < 4 || bytes > 8152 || record[1] != bytes)
        return -100;
    unsigned physical = slot < 8 ? 0xdf000u+8192*slot : 0xcf000u+8192*(slot-8);
    unsigned from = *(uint32_t *)(L01c3743c+48), base = *(uint32_t *)(L01c3743c+52);
    unsigned unencrypted = *(uint32_t *)(L01c3743c+36);
    if (from != 0x4000 || base != 0x02000000 || !unencrypted || unencrypted > physical)
        return -100;
    const uint8_t *view = (const uint8_t *)(physical+40-from+base);
    if ((uintptr_t)view < base || (uintptr_t)view >= 0x04000000u-bytes)
        return -100;
    uint32_t header[10];
    if (!preset_application_header(physical,0x43474b54u,8152,header))
        return -1;
    if (header[1] != bytes || header[2] != record[2])
        return -3;
    /* Compare the mapped bytes with the current SPI bytes. In particular,
     * the CRC of every valid plain A2L1 including its CRC has the same value.
     * A stale mapped slot must not be accepted as the newly stored capture. */
    uint8_t piece[128];
    for (unsigned at=0; at<bytes; at+=sizeof piece) {
        unsigned n=bytes-at;
        if (n>sizeof piece) n=sizeof piece;
        if (storage_control_read(physical+40+at,piece,n))
            return -2;
        for (unsigned i=0; i<n; ++i)
            if (piece[i] != view[at+i])
                return -3;
    }
    if (preset_storage_checksum(view,bytes) != header[2])
        return -3;
    unsigned identity = preset_application_asset_identity(header[2],bytes,view+bytes-4);
    if (((uint8_t *)record)[16] && identity != record[3])
        return -3;
    record[3]=identity;
    ((uint8_t *)record)[16]=1;
    return (int)(uintptr_t)view;
}

int hr_capture_slot_view(uint32_t *record, unsigned bytes)
{
    void *mutex=L01c26890+3748;
    if (!L01c3743c[16] || L02040614(mutex)) return -100;
    int result=verified_view(record,bytes);
    if (result<0) L0204074c(mutex);
    return result;
}
