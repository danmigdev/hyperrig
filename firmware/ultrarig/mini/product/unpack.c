/* The RAM image, stored compressed: the start unpacks it where the start-up of the application copied it before.
 *
 * The application's RAM image (its RAM code and data, 0x01c00000 on) was stored in the flash as it is and copied word by word by the
 * start-up (phase3_p14_chip_entry). In a product build the builder stores it compressed behind the appended code, and the start-up
 * calls hyperrig_unpack_ram there instead (MINI_PRODUCT). It runs after the bss was zeroed and before anything of the RAM image is
 * used, from the flash, with nothing but its registers and the stack: no data of its own in the RAM, no helper of the application.
 *
 * The stream: a head of HEAD bytes (the tag HRPK, the method, the length of the image, the length of what follows, the CRC-32 of the
 * image), then the image compressed with the method: DEFLATE, raw (RFC 1951), or LZSS (a byte of eight flags, low bit first: 1 a
 * literal byte, 0 two bytes, little end first, whose high 12 bits are the distance less 1 and low 4 bits the length less 3).
 * Every length and every distance is checked against the image's bounds as it is written, and the whole image against its CRC.
 * When anything does not hold it answers nonzero, and the start-up sends the pedal to the ROM's update mode, as the start's guard
 * does on its chord, before anything of the RAM image runs: the installer can reach it there.
 *
 * HyperRig code, written from RFC 1951; the names of the application are those of firmware/ultrarig. No hardware test of this code
 * has been made. */
#include <stdint.h>

enum { TAG = 0x4b505248, STORED = 0, DEFLATE = 1, LZSS = 2, HEAD = 20 };

extern const uint8_t hyperrig_ram_packed[], hyperrig_ram_packed_end[]; /* bounds from the link, never the stream's head */
int hyperrig_unpack_ram(uint8_t *start, uint32_t size);

struct in {
    const uint8_t *p, *end;
    uint32_t hold;
    unsigned have, bad;
};

struct out {
    uint8_t *start, *at, *end;
};

static uint32_t word(const uint8_t *p)
{
    return p[0] | p[1] << 8 | p[2] << 16 | (uint32_t)p[3] << 24;
}

/* n bits, the first in the lowest; past the end of the stream it reads zeros and marks the stream bad. */
static unsigned bits(struct in *s, unsigned n)
{
    unsigned v;
    while (s->have < n) {
        if (s->p == s->end) {
            s->bad = 1;
            return 0;
        }
        s->hold |= (uint32_t)*s->p++ << s->have;
        s->have += 8;
    }
    v = s->hold & ((1u << n) - 1);
    s->hold >>= n;
    s->have -= n;
    return v;
}

/* --- DEFLATE --- */

enum { MAXBITS = 15, LITERALS = 288, DISTANCES = 30, FIXED_DISTANCES = 30 };

/* A canonical code: how many codes of each length, and the symbols in the order of their codes. */
struct code {
    uint16_t count[MAXBITS + 1];
    uint16_t symbol[LITERALS];
};

static const uint16_t length_base[29] = { 3, 4, 5, 6, 7, 8, 9, 10, 11, 13, 15, 17, 19, 23, 27, 31, 35, 43, 51, 59, 67, 83, 99, 115,
                                          131, 163, 195, 227, 258 };
static const uint8_t length_extra[29] = { 0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 2, 2, 2, 2, 3, 3, 3, 3, 4, 4, 4, 4, 5, 5, 5, 5, 0 };
static const uint16_t distance_base[30] = { 1, 2, 3, 4, 5, 7, 9, 13, 17, 25, 33, 49, 65, 97, 129, 193, 257, 385, 513, 769, 1025, 1537,
                                            2049, 3073, 4097, 6145, 8193, 12289, 16385, 24577 };
static const uint8_t distance_extra[30] = { 0, 0, 0, 0, 1, 1, 2, 2, 3, 3, 4, 4, 5, 5, 6, 6, 7, 7, 8, 8, 9, 9, 10, 10, 11, 11, 12, 12, 13,
                                            13 };
static const uint8_t length_order[19] = { 16, 17, 18, 0, 8, 7, 9, 6, 10, 5, 11, 4, 12, 3, 13, 2, 14, 1, 15 };

/* The code of n lengths; -1 when over-full. An unassigned code is rejected by symbol(). */
static int make(struct code *c, const uint8_t *length, unsigned n)
{
    uint16_t next[MAXBITS + 1];
    unsigned i;
    int left = 1;
    for (i = 0; i <= MAXBITS; ++i)
        c->count[i] = 0;
    for (i = 0; i < n; ++i)
        c->count[length[i]]++;
    for (i = 1; i <= MAXBITS; ++i) {
        left = 2 * left - c->count[i];
        if (left < 0)
            return -1;
    }
    next[1] = 0;
    for (i = 1; i < MAXBITS; ++i)
        next[i + 1] = next[i] + c->count[i];
    for (i = 0; i < n; ++i)
        if (length[i])
            c->symbol[next[length[i]]++] = i;
    return 0;
}

/* One symbol of a code, bit by bit, the first bit of the code first; -1 when there is none. */
static int symbol(struct in *s, const struct code *c)
{
    int code = 0, first = 0, index = 0;
    unsigned length, have = s->have;
    uint32_t hold = s->hold;
    for (length = 1; length <= MAXBITS; ++length) {
        int count = c->count[length];
        if (!have) {                                      /* the bits in hand, a byte at a time: as bits() does */
            if (s->p == s->end) {
                s->bad = 1;
                return -1;
            }
            hold = *s->p++;
            have = 8;
        }
        code |= hold & 1;
        hold >>= 1;
        --have;
        if (code - first < count) {
            s->hold = hold;
            s->have = have;
            return c->symbol[index + code - first];
        }
        index += count;
        first = (first + count) << 1;
        code <<= 1;
    }
    s->hold = hold;
    s->have = have;
    return -1;
}

/* A block's symbols, up to its end. 0, or -1. */
static int symbols(struct in *s, struct out *o, const struct code *lit, const struct code *dist)
{
    for (;;) {
        int sym = symbol(s, lit), d;
        unsigned length, distance;
        if (sym < 0 || s->bad)
            return -1;
        if (sym < 256) {
            if (o->at == o->end)
                return -1;
            *o->at++ = sym;
            continue;
        }
        if (sym == 256)
            return 0;
        sym -= 257;
        if (sym >= 29)
            return -1;
        length = length_base[sym] + bits(s, length_extra[sym]);
        d = symbol(s, dist);
        if (d < 0 || d >= 30)
            return -1;
        distance = distance_base[d] + bits(s, distance_extra[d]);
        if (s->bad || distance > (unsigned)(o->at - o->start) || length > (unsigned)(o->end - o->at))
            return -1;
        while (length--) {
            *o->at = o->at[-(int)distance];
            ++o->at;
        }
    }
}

static int inflate(struct in *s, struct out *o)
{
    struct code lit, dist;
    uint8_t length[LITERALS + DISTANCES];
    unsigned last, type, i;
    do {
        last = bits(s, 1);
        type = bits(s, 2);
        if (type == 0) {                                  /* stored */
            unsigned n;
            s->hold = 0;
            s->have = 0;
            if (s->end - s->p < 4)
                return -1;
            n = s->p[0] | s->p[1] << 8;
            if ((n ^ (s->p[2] | s->p[3] << 8)) != 0xffff)
                return -1;
            s->p += 4;
            if ((unsigned)(s->end - s->p) < n || (unsigned)(o->end - o->at) < n)
                return -1;
            while (n--)
                *o->at++ = *s->p++;
        } else if (type == 1) {                           /* the fixed code */
            for (i = 0; i < LITERALS; ++i)
                length[i] = i < 144 ? 8 : i < 256 ? 9 : i < 280 ? 7 : 8;
            make(&lit, length, LITERALS);
            for (i = 0; i < FIXED_DISTANCES; ++i)
                length[i] = 5;
            make(&dist, length, FIXED_DISTANCES);
            if (symbols(s, o, &lit, &dist))
                return -1;
        } else if (type == 2) {                           /* a code of its own */
            unsigned nlen = bits(s, 5) + 257, ndist = bits(s, 5) + 1, ncode = bits(s, 4) + 4;
            if (nlen > 286 || ndist > DISTANCES)
                return -1;
            for (i = 0; i < 19; ++i)
                length[length_order[i]] = i < ncode ? bits(s, 3) : 0;
            if (make(&lit, length, 19) || s->bad)
                return -1;
            for (i = 0; i < nlen + ndist;) {
                int sym = symbol(s, &lit);
                unsigned repeat, value = 0;
                if (sym < 0)
                    return -1;
                if (sym < 16) {
                    length[i++] = sym;
                    continue;
                }
                if (sym == 16) {
                    if (!i)
                        return -1;
                    value = length[i - 1];
                    repeat = 3 + bits(s, 2);
                } else
                    repeat = sym == 17 ? 3 + bits(s, 3) : 11 + bits(s, 7);
                if (i + repeat > nlen + ndist)
                    return -1;
                while (repeat--)
                    length[i++] = value;
            }
            if (!length[256] || make(&lit, length, nlen) || make(&dist, length + nlen, ndist) || symbols(s, o, &lit, &dist))
                return -1;
        } else
            return -1;
        if (s->bad)
            return -1;
    } while (!last);
    return 0;
}

/* --- LZSS --- */

static int lzss(struct in *s, struct out *o)
{
    while (o->at < o->end) {
        unsigned flags, k;
        if (s->p == s->end)
            return -1;
        flags = *s->p++;
        for (k = 0; k < 8 && o->at < o->end; ++k, flags >>= 1) {
            if (flags & 1) {
                if (s->p == s->end)
                    return -1;
                *o->at++ = *s->p++;
            } else {
                unsigned token, distance, length;
                if (s->end - s->p < 2)
                    return -1;
                token = s->p[0] | s->p[1] << 8;
                s->p += 2;
                distance = (token >> 4) + 1;
                length = (token & 15) + 3;
                if (distance > (unsigned)(o->at - o->start) || length > (unsigned)(o->end - o->at))
                    return -1;
                while (length--) {
                    *o->at = o->at[-(int)distance];
                    ++o->at;
                }
            }
        }
    }
    return s->p == s->end ? 0 : -1;
}

/* --- the image --- */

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

/* start and size: where the RAM image runs and its length, as the link has them (the start-up's own numbers). 0 when the image is
 * there whole and right. */
int hyperrig_unpack_ram(uint8_t *start, uint32_t size)
{
    const uint8_t *head = hyperrig_ram_packed;
    struct in s;
    struct out o;
    int result = -1;
    uintptr_t packed_size = (uintptr_t)hyperrig_ram_packed_end - (uintptr_t)head;
    if (packed_size >= HEAD && word(head) == TAG && word(head + 8) == size && !head[5] && !head[6] && !head[7]
        && word(head + 12) == packed_size - HEAD) {
        s.p = head + HEAD;
        s.end = hyperrig_ram_packed_end;
        s.hold = 0;
        s.have = 0;
        s.bad = 0;
        o.start = o.at = start;
        o.end = o.start + size;
        if (head[4] == DEFLATE)
            result = inflate(&s, &o);
        else if (head[4] == LZSS)
            result = lzss(&s, &o);
        if (!result && (s.p != s.end || s.bad || o.at != o.end || crc32(o.start, o.end) != word(head + 16)))
            result = -1;
    }
    return result;
}
