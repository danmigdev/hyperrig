/* The capture library of a pedal on a Raspberry Pi, written beside the application: a capture put into its slot as CSAVE keeps
 * one, without passing through the AMP as an upload of the pedal's does (LDBEGIN, LDB, LDEND, then CSAVE), so that the AMP plays
 * on as it did (the service's HRPI cbegin, cb, cend). The copies of one chain share one library (core/hrpedal.h,
 * hr_pedal_library): what is written for a line is the first copy's.
 *
 * HyperRig code. */
#include <stdint.h>
#include <string.h>
#include "hrpedal.h"
#include "hrnam.h"

/* Where slot N of the library is in the flash, as the application keeps it: 0 to 7 from 0xDF000, 8 to 14 from 0xCF000, 8 KB each. */
static uint32_t slot_place(uint32_t slot)
{
    return slot < 8u ? 0xDF000u + 8192u * slot : 0xCF000u + 8192u * (slot - 8u);
}

static void put32(uint8_t *at, uint32_t v)
{
    at[0] = (uint8_t)v;
    at[1] = (uint8_t)(v >> 8);
    at[2] = (uint8_t)(v >> 16);
    at[3] = (uint8_t)(v >> 24);
}

uint32_t hr_nam_crc(const uint8_t *data, uint32_t count)
{
    uint32_t c = 0xFFFFFFFFu, k;
    while (count--) {
        c ^= *data++;
        for (k = 0; k < 8u; ++k)
            c = c & 1u ? (c >> 1) ^ 0xEDB88320u : c >> 1;
    }
    return ~c;
}

int hr_nam_keep(uint32_t slot, const char *name, const uint8_t *data, uint32_t count)
{
    uint8_t kept[8192];
    const size_t length = strlen(name);
    size_t k;
    if (slot >= HR_NAM_SLOTS)
        return -1;
    if (!length || length > 23u || name[0] == ' ' || name[length - 1] == ' ')
        return -2;
    for (k = 0; k < length; ++k)
        if (name[k] < 0x20 || name[k] > 0x7E || name[k] == '\'')
            return -2;
    if (count < 64u || count > HR_NAM_MOST || memcmp(data, "A2L1", 4))
        return -3;
    if (hr_nam_crc(data, count - 4u) != (data[count - 4u] | data[count - 3u] << 8 | data[count - 2u] << 16 | (uint32_t)data[count - 1u] << 24))
        return -4;
    memset(kept, 0xFF, sizeof kept);
    memcpy(kept, "TKGC", 4);
    put32(kept + 4, count);
    put32(kept + 8, hr_nam_crc(data, count));
    put32(kept + 12, 0);
    memset(kept + 16, 0, 24);
    memcpy(kept + 16, name, length);
    memcpy(kept + 40, data, count);
    return hr_pedal_flash_put(slot_place(slot), kept, sizeof kept) ? -5 : 0;
}
