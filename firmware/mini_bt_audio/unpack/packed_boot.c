#include <stdint.h>
#include "LzmaDec.h"

enum { TAG = 0x4b505248, LZMA = 4, HEAD = 20 };
extern const uint8_t hyperrig_ram_packed[], hyperrig_ram_packed_end[], L01c350b8[];
extern uint8_t ultrarig_bss_start[];
int decode_boot_lzma(Byte *, SizeT, const Byte *, SizeT, CLzmaProb *, SizeT, const Byte *, SizeT);

/* The app's normal watchdog setup runs after decoding. Do not rely on the
 * watchdog state inherited from the stock SPL during the much longer copy. */
static int pause_boot_watchdog(void)
{
    volatile uint32_t *serial_control = (volatile uint32_t *)0x13e08u;
    volatile uint32_t *serial_data = (volatile uint32_t *)0x13e0cu;
    static const uint8_t command[] = { 0x40, 0x80, 0xef };

    *serial_control |= 1u;
    for (unsigned i = 0; i < sizeof(command); ++i) {
        *serial_control |= 12u;
        *serial_data = command[i];
        *serial_control |= 16u;
        __asm__ volatile("csync" ::: "memory");
        unsigned remaining = 3000000;
        while ((*serial_control & 2u) && --remaining) {}
        if (!remaining) {
            *serial_control &= ~1u;
            return -1;
        }
    }
    *serial_control &= ~1u;
    return 0;
}

static uint32_t word(const uint8_t *p)
{
    return p[0] | p[1] << 8 | p[2] << 16 | (uint32_t)p[3] << 24;
}

static uint32_t crc32(const uint8_t *p, const uint8_t *end)
{
    static const uint32_t nibble[16] = { 0x00000000, 0x1db71064, 0x3b6e20c8, 0x26d930ac, 0x76dc4190, 0x6b6b51f4, 0x4db26158, 0x5005713c,
                                         0xedb88320, 0xf00f9344, 0xd6d6a3e8, 0xcb61b38c, 0x9b64c2b0, 0x86d3d2d4, 0xa00ae278, 0xbdbdf21c };
    uint32_t c = 0xffffffff;
    while (p < end) {
        c ^= *p++;
        c = c >> 4 ^ nibble[c & 15];
        c = c >> 4 ^ nibble[c & 15];
    }
    return ~c;
}


/* Convert absolute halfword offsets back to the original pi32v2 PC-relative
 * form. The length class and opcode are preserved by both transformations. */
void boot_unfilter(uint8_t *image, uint32_t size)
{
    uint32_t at = 0;
    while (at + 2 <= size) {
        uint8_t *p = image + at;
        uint32_t w = p[0] | p[1] << 8;
        uint32_t n = p[1] == 255 ? 6 : (p[1] >= 224 ? 4 : 2);
        if (at + n > size) n = 2;
        if (n == 6 && w == 0xff80) {
            uint32_t v = word(p+2) - (at + 6);
            p[2] = v; p[3] = v >> 8; p[4] = v >> 16; p[5] = v >> 24;
        } else if (n == 4 && (w & 0xff80) == 0xea80) {
            uint32_t v = ((w & 63) << 16 | p[3] << 8 | p[2]) - (at + 4) / 2;
            p[0] = (p[0] & 0xc0) | (v >> 16 & 63);
            p[2] = v; p[3] = v >> 8;
        }
        at += n;
    }
}

int hyperrig_unpack_ram(uint8_t *start, uint32_t size)
{
    const uint8_t *head = hyperrig_ram_packed;
    uintptr_t packed_size = (uintptr_t)hyperrig_ram_packed_end - (uintptr_t)head;
    uintptr_t stack = (uintptr_t)L01c350b8;
    uintptr_t scratch = (uintptr_t)ultrarig_bss_start;
    if (packed_size < HEAD || word(head) != TAG || head[4] != LZMA ||
        head[5] || head[6] || head[7] || word(head + 8) != size ||
        word(head + 12) != packed_size - HEAD || scratch < (uintptr_t)start ||
        (uintptr_t)start + size > scratch || stack < scratch || stack - scratch < 4096)
        return -1;
    if ((uintptr_t)head <= 0x02000120u || (uintptr_t)head >= 0x02100120u) return -1;
    if (pause_boot_watchdog() || decode_boot_lzma(start, size, head + HEAD, packed_size - HEAD,
                         (CLzmaProb *)scratch, stack - scratch - 4096, (const Byte *)0x02000120u,
                         (uintptr_t)head - 0x02000120u))
        return -1;
    boot_unfilter(start, size);
    return crc32(start, start + size) == word(head + 16) ? 0 : -1;
}
