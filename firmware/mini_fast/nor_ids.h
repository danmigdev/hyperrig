#ifndef HYPERRIG_MINI_NOR_IDS_H
#define HYPERRIG_MINI_NOR_IDS_H
#include <stdint.h>

#define HRS_JEDEC UINT32_C(0xeb6014)
#define HRS_JEDEC_PUYA UINT32_C(0x856014)

static inline int mini_nor_supported(uint32_t id)
{
    return id == HRS_JEDEC || id == HRS_JEDEC_PUYA;
}
#endif
