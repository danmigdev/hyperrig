/* What the translated C of the pedal's application is written in (tools/lift_listing.py, tools/lift_rules.py): the processor's
 * arithmetic as upstream's models have it (upstream/pi32v2-isa/tools/hwtest/semantics), and the pedal's memory.
 *
 * The memory comes from whoever includes this: HR_LD8(address) and HR_ST8(address, value) for one byte, or the whole set of
 * LD and ST below when HR_MEMORY_DIRECT is defined, with hr_memory pointing at an array that holds the pedal's addresses from
 * HR_MEMORY_BASE on. Words are little-endian, as on the pedal, on any machine. HyperRig code. */
#ifndef HYPERRIG_LIFT_H
#define HYPERRIG_LIFT_H
#include <stdint.h>
#include <string.h>

#ifdef HR_MEMORY_DIRECT
extern uint8_t *hr_memory;
#ifndef HR_MEMORY_BASE
#define HR_MEMORY_BASE 0x01C00000u
#endif
#define HR_AT(a) (hr_memory + (uint32_t)((uint32_t)(a) - HR_MEMORY_BASE))
static inline uint32_t LD8U(uint32_t a) { return *HR_AT(a); }
static inline uint32_t LD16U(uint32_t a) { uint16_t v; memcpy(&v, HR_AT(a), 2); return v; }
static inline uint32_t LD32(uint32_t a) { uint32_t v; memcpy(&v, HR_AT(a), 4); return v; }
static inline uint64_t LD64(uint32_t a) { uint64_t v; memcpy(&v, HR_AT(a), 8); return v; }
static inline void ST8(uint32_t a, uint32_t v) { *HR_AT(a) = (uint8_t)v; }
static inline void ST16(uint32_t a, uint32_t v) { uint16_t w = (uint16_t)v; memcpy(HR_AT(a), &w, 2); }
static inline void ST32(uint32_t a, uint32_t v) { memcpy(HR_AT(a), &v, 4); }
static inline void ST64(uint32_t a, uint64_t v) { memcpy(HR_AT(a), &v, 8); }
#else
uint32_t HR_LD8(uint32_t address);
void HR_ST8(uint32_t address, uint32_t value);
static inline uint32_t LD8U(uint32_t a) { return HR_LD8(a) & 0xFFu; }
static inline uint32_t LD16U(uint32_t a) { return LD8U(a) | LD8U(a + 1u) << 8; }
static inline uint32_t LD32(uint32_t a) { return LD16U(a) | LD16U(a + 2u) << 16; }
static inline uint64_t LD64(uint32_t a) { return LD32(a) | (uint64_t)LD32(a + 4u) << 32; }
static inline void ST8(uint32_t a, uint32_t v) { HR_ST8(a, v & 0xFFu); }
static inline void ST16(uint32_t a, uint32_t v) { ST8(a, v); ST8(a + 1u, v >> 8); }
static inline void ST32(uint32_t a, uint32_t v) { ST16(a, v); ST16(a + 2u, v >> 16); }
static inline void ST64(uint32_t a, uint64_t v) { ST32(a, (uint32_t)v); ST32(a + 4u, (uint32_t)(v >> 32)); }
#endif
static inline uint32_t LD8S(uint32_t a) { return (uint32_t)(int32_t)(int8_t)LD8U(a); }
static inline uint32_t LD16S(uint32_t a) { return (uint32_t)(int32_t)(int16_t)LD16U(a); }

#define PAIR(high, low) ((uint64_t)(high) << 32 | (uint64_t)(low))

/* The carry out of a + b + c on 32 bits. A subtraction is a + ~b + c with c 1 (or the carry, for the form that takes it). */
static inline uint32_t ADD_C(uint32_t a, uint32_t b, uint32_t c) { return (uint32_t)(((uint64_t)a + b + c) >> 32); }
/* Its signed overflow, and the four flags as psr has them in its low bits: N 8, Z 4, C 2, V 1, of the result of the addition or
 * subtraction that came last. */
static inline uint32_t ADD_V(uint32_t a, uint32_t b, uint32_t c) { uint32_t r = a + b + c; return ((a ^ r) & (b ^ r)) >> 31; }
static inline uint32_t HR_FLAGS(uint32_t result, uint32_t carry, uint32_t overflow) { return result >> 31 << 3 | (uint32_t)(result == 0u) << 2 | carry << 1 | overflow; }

/* Shifts by a number or by a register: the count is taken as 0 to 255, more than the width is the width, 0 changes nothing. */
static inline uint32_t SHL(uint32_t x, uint32_t c) { c &= 255u; return c > 31u ? 0u : x << c; }
static inline uint32_t SHR(uint32_t x, uint32_t c) { c &= 255u; return c > 31u ? 0u : x >> c; }
static inline uint32_t SAR(uint32_t x, uint32_t c) { c &= 255u; return (uint32_t)((int32_t)x >> (c > 31u ? 31u : c)); }
static inline uint32_t ROR(uint32_t x, uint32_t c) { c &= 31u; return c ? x >> c | x << (32u - c) : x; }
static inline uint64_t SHL64(uint64_t x, uint32_t c) { c &= 255u; return c > 63u ? 0u : x << c; }
static inline uint64_t SHR64(uint64_t x, uint32_t c) { c &= 255u; return c > 63u ? 0u : x >> c; }
static inline uint64_t SAR64(uint64_t x, uint32_t c) { c &= 255u; return (uint64_t)((int64_t)x >> (c > 63u ? 63u : c)); }
static inline uint64_t ROR64(uint64_t x, uint32_t c) { c &= 63u; return c ? x >> c | x << (64u - c) : x; }

static inline uint64_t SMUL64(uint32_t a, uint32_t b) { return (uint64_t)((int64_t)(int32_t)a * (int32_t)b); }
static inline uint64_t UMUL64(uint32_t a, uint32_t b) { return (uint64_t)a * b; }
static inline uint32_t SMAX(uint32_t a, uint32_t b) { return (int32_t)a > (int32_t)b ? a : b; }
static inline uint32_t SMIN(uint32_t a, uint32_t b) { return (int32_t)a < (int32_t)b ? a : b; }
static inline uint32_t UMAX(uint32_t a, uint32_t b) { return a > b ? a : b; }
static inline uint32_t UMIN(uint32_t a, uint32_t b) { return a < b ? a : b; }
static inline uint32_t ABS(uint32_t a) { return a == 0x80000000u ? 0x7FFFFFFFu : (int32_t)a < 0 ? 0u - a : a; }      /* it saturates */
static inline uint32_t CLZ(uint32_t a) { uint32_t n = 0; if (!a) return 32u; while (!(a & 0x80000000u)) { a <<= 1; ++n; } return n; }
static inline uint32_t REV8(uint32_t a) { return a >> 24 | (a >> 8 & 0xFF00u) | (a << 8 & 0xFF0000u) | a << 24; }
static inline uint32_t UEXTRA(uint32_t a, unsigned p, unsigned l) { return l > 31u ? a >> p : a >> p & ((1u << l) - 1u); }
static inline uint32_t SEXTRA(uint32_t a, unsigned p, unsigned l) { uint32_t v = UEXTRA(a, p, l); return l > 31u || !(v >> (l - 1u) & 1u) ? v : v | ~((1u << l) - 1u); }
static inline uint32_t INSERT(uint32_t into, uint32_t from, unsigned p, unsigned l)
{
    uint32_t mask = (l > 31u ? 0xFFFFFFFFu : (1u << l) - 1u) << p;
    return (into & ~mask) | (from << p & mask);
}
/* Division: every form gives 0 for a divisor of 0; a signed quotient is cut towards 0, and the one that does not fit wraps. */
static inline uint32_t UDIV(uint32_t a, uint32_t b) { return b ? a / b : 0u; }
static inline uint32_t SDIV(uint32_t a, uint32_t b)
{
    if (!b)
        return 0u;
    if (a == 0x80000000u && b == 0xFFFFFFFFu)
        return 0x80000000u;
    return (uint32_t)((int32_t)a / (int32_t)b);
}
static inline uint64_t UDIV64(uint64_t a, uint32_t b) { return b ? a / b : 0u; }
static inline uint64_t SDIV64(uint64_t a, uint32_t b)
{
    if (!b)
        return 0u;
    if (a == 0x8000000000000000ull && b == 0xFFFFFFFFu)
        return a;
    return (uint64_t)((int64_t)a / (int32_t)b);
}

/* Single precision, one operation at a time: build with -ffp-contract=off. */
static inline float HR_F(uint32_t bits) { float f; memcpy(&f, &bits, 4); return f; }
static inline uint32_t HR_B(float f) { uint32_t bits; memcpy(&bits, &f, 4); return bits; }
/* A result that is no number is always this one pattern on the pedal, whatever came in. */
static inline uint32_t HR_N(float f) { return f != f ? 0x7F800001u : HR_B(f); }
static inline int HR_NAN(uint32_t a) { return (a & 0x7FFFFFFFu) > 0x7F800000u; }
static inline uint32_t F_ADD(uint32_t a, uint32_t b) { return HR_N(HR_F(a) + HR_F(b)); }
static inline uint32_t F_SUB(uint32_t a, uint32_t b) { return HR_N(HR_F(a) - HR_F(b)); }
static inline uint32_t F_MUL(uint32_t a, uint32_t b) { return HR_N(HR_F(a) * HR_F(b)); }
static inline uint32_t F_DIV(uint32_t a, uint32_t b) { return HR_N(HR_F(a) / HR_F(b)); }
/* The larger: what is no number loses to a number, of two that are none the second stays, and of two zeros the positive one. */
static inline uint32_t F_MAX(uint32_t a, uint32_t b)
{
    if (HR_NAN(a))
        return b;
    if (HR_NAN(b))
        return a;
    if (!(a & 0x7FFFFFFFu) && !(b & 0x7FFFFFFFu))
        return a & b;
    return HR_F(a) > HR_F(b) ? a : b;
}
/* The smaller, the same way: of two zeros the negative one. */
static inline uint32_t F_MIN(uint32_t a, uint32_t b)
{
    if (HR_NAN(a))
        return b;
    if (HR_NAN(b))
        return a;
    if (!(a & 0x7FFFFFFFu) && !(b & 0x7FFFFFFFu))
        return a | b;
    return HR_F(a) < HR_F(b) ? a : b;
}
static inline uint32_t ITOF(uint32_t a) { return HR_B((float)(int32_t)a); }
static inline uint32_t UTOF(uint32_t a) { return HR_B((float)a); }
/* To a whole number, cut towards 0 and held at the ends; what is no number, or endless, goes to the end its sign names. */
static inline uint32_t FTOI(uint32_t a)
{
    float f = HR_F(a);
    if (f != f)
        return a >> 31 ? 0x80000000u : 0x7FFFFFFFu;
    if (f >= 2147483648.0f)
        return 0x7FFFFFFFu;
    if (f <= -2147483648.0f)
        return 0x80000000u;
    return (uint32_t)(int32_t)f;
}
static inline uint32_t FTOU(uint32_t a)
{
    float f = HR_F(a);
    if (f != f)
        return a >> 31 ? 0u : 0xFFFFFFFFu;
    if (f <= 0.0f)
        return 0u;
    if (f >= 4294967296.0f)
        return 0xFFFFFFFFu;
    return (uint32_t)f;
}
static inline int F_EQ(uint32_t a, uint32_t b) { return HR_F(a) == HR_F(b); }
static inline int F_LT(uint32_t a, uint32_t b) { return HR_F(a) < HR_F(b); }
static inline int F_LE(uint32_t a, uint32_t b) { return HR_F(a) <= HR_F(b); }
static inline int F_GT(uint32_t a, uint32_t b) { return HR_F(a) > HR_F(b); }
static inline int F_GE(uint32_t a, uint32_t b) { return HR_F(a) >= HR_F(b); }
/* The forms with a u are true also when one of the two is no number. */
static inline int F_ULT(uint32_t a, uint32_t b) { return !(HR_F(a) >= HR_F(b)); }
static inline int F_ULE(uint32_t a, uint32_t b) { return !(HR_F(a) > HR_F(b)); }
static inline int F_UGT(uint32_t a, uint32_t b) { return !(HR_F(a) <= HR_F(b)); }
static inline int F_UGE(uint32_t a, uint32_t b) { return !(HR_F(a) < HR_F(b)); }
static inline int F_UNE(uint32_t a, uint32_t b) { return !(HR_F(a) == HR_F(b)); }
#endif
