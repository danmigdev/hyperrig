/* The capture's engine as C of this machine's own.
 *
 * Nine tenths of a block's time are in four functions of the application: a layer of the capture's network with six or with
 * fifteen taps, each in two forms. Beside them the network's head (capture_live_head3) and, in a HyperRig build, its copy of
 * words (hr_capture_copy_words) are done here too. The translator leaves these functions to this file (tools/lift_listing.py
 * --native; the names are in tools/lift_base_pedal.py) and writes its own translation of each beside them as NAME_translated. What is here does what
 * those do, to the bit: the same numbers into the same places of the pedal's memory, the same registers left for the caller.
 * It is written as what the layer is, so that a compiler can do it well:
 *
 *   for every sample of the block
 *     three sums, one for each channel: every tap's three values, and the conditioning value, each times its weight
 *     each sum scaled, its bias added, and bent (a negative value is made smaller by the layer's slope)
 *     the bent values, scaled, added to the three sums that the network's head reads at the end
 *     the three values mixed into three outputs, the layer's own input added (scaled in the second form), kept within 32 bits,
 *     and written into the ring that the next layer reads its taps from
 *
 * The arithmetic is whole numbers throughout, 64 bits wide where the pedal's is, so the order of the additions is free. The
 * three sums are where the time is: on a machine with NEON a tap's three values are taken at once, with their weights widened
 * once a call (sums(), below); -DHR_FAST_PLAIN leaves that out. The head and the copy are said where they stand.
 *
 * Where the numbers stand in the layer's record (the pedal's address in r0) is said below, as the pedal's code reads them.
 *
 * Built with -DHR_FAST_CHECK=N, the first N calls of each function are done twice, on the same memory: by the translation and
 * by this file. Any byte of the pedal's RAM or any register that differs stops the pedal with the function's name
 * (hr_fault). That is how this file is checked: make ... FAST_CHECK=20000, then a run over some sound. HyperRig code. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "hr_lift.h"
#include "lifted.h"

typedef int32_t __attribute__((may_alias)) word;        /* the pedal's words are read where they lie; they lie at multiples of four */
typedef int16_t __attribute__((may_alias)) half;

/* The layer's record, by the offset of each word. */
enum {
    TAP = 0,            /* 0, 4, ...: where each tap's values begin: three words a sample, the last tap is the layer's own input */
    MIX_BIAS = 64,      /* three numbers of 64 bits: what each output begins with */
    WEIGHTS = 88,       /* 16-bit weights: for each value that goes in, in order, one for each of the three sums */
    CONDITION = 92,     /* the conditioning values, one a sample */
    HEAD = 96,          /* the three sums a sample that the network's head reads */
    RING = 100,         /* the ring of outputs */
    MIX = 104,          /* 16-bit weights of the mix: for each output, one for each bent value */
    ROUND = 108,        /* what each sum begins with */
    SCALE = 112,        /* the sums are shifted right by this */
    BIAS = 116,         /* 116, 120, 124: added to the scaled sums */
    SLOPE = 128,        /* a negative value times this, over 2^24 */
    HEAD_SCALE = 132,   /* the bent values are shifted right by this for the head */
    MIX_SCALE = 140,    /* the mix is shifted right by this */
    INPUT_RIGHT = 144,  /* the second form: the input shifted right by this (rounded with the bit INPUT_ROUND), or, when negative, ... */
    CONDITION_SCALE = 148,
    RING_START = 152, RING_SIZE = 156, COUNT = 160,     /* in bytes: twelve a sample */
    INPUT_ROUND = 172,
    INPUT_LEFT = 176,   /* ... shifted left by this, its upper word being the input shifted right by INPUT_HIGH */
    INPUT_HIGH = 180,
    MIRROR_BELOW = 184, /* an output below this place of the ring is written a second time, RING_SIZE further on */
    RING_AT = 188, CONDITION_AT = 192                   /* where the function is: kept in the record as it goes */
};

/* The three sums of a sample with NEON, straight from the taps: a tap's three values and the word behind them are loaded as
 * four, and the fourth counts for nothing (its weight is 0; the word is in the pedal's memory, whatever it holds). The
 * weights are widened to 32 bits once a call (wide: for each tap, for each sum, the weights of its three values and a 0).
 * The conditioning value is added by the caller. */
#if defined(__aarch64__) && !defined(HR_FAST_PLAIN)
#define HR_FAST_VECTORS
#include <arm_neon.h>
static inline void sums(const int32_t (*wide)[3][4], const word *const *tap, int taps, uint32_t sample, uint64_t sum[3])
{
    int64x2_t low0 = vdupq_n_s64(0), low1 = low0, low2 = low0, high0 = low0, high1 = low0, high2 = low0;
    int k;
    for (k = 0; k < taps; ++k) {
        const int32x4_t v = vld1q_s32((const int32_t *)(tap[k] + sample));
        const int32x4_t w0 = vld1q_s32(wide[k][0]), w1 = vld1q_s32(wide[k][1]), w2 = vld1q_s32(wide[k][2]);
        low0 = vmlal_s32(low0, vget_low_s32(w0), vget_low_s32(v));
        high0 = vmlal_high_s32(high0, w0, v);
        low1 = vmlal_s32(low1, vget_low_s32(w1), vget_low_s32(v));
        high1 = vmlal_high_s32(high1, w1, v);
        low2 = vmlal_s32(low2, vget_low_s32(w2), vget_low_s32(v));
        high2 = vmlal_high_s32(high2, w2, v);
    }
    sum[0] += (uint64_t)vaddvq_s64(vaddq_s64(low0, high0));
    sum[1] += (uint64_t)vaddvq_s64(vaddq_s64(low1, high1));
    sum[2] += (uint64_t)vaddvq_s64(vaddq_s64(low2, high2));
}
#endif

static void layer(struct hr_cpu *c, int taps, int second_form)
{
    uint8_t *const m = hr_memory;
    const uint32_t record = c->r[0];
#define AT(offset) LD32(record + (uint32_t)(offset))
    const half *const weights = (const half *)(m + AT(WEIGHTS)), *const mix = (const half *)(m + AT(MIX));
    const word *condition = (const word *)(m + AT(CONDITION));
    const word *tap[15];
    word *head = (word *)(m + AT(HEAD));
    uint8_t *const ring = m + AT(RING);
    const uint32_t round = AT(ROUND), scale = AT(SCALE), head_scale = AT(HEAD_SCALE), mix_scale = AT(MIX_SCALE), condition_scale = AT(CONDITION_SCALE);
    const uint32_t size = AT(RING_SIZE), count = AT(COUNT), mirror_below = AT(MIRROR_BELOW);
    const uint32_t input_right = AT(INPUT_RIGHT), input_round = AT(INPUT_ROUND), input_left = AT(INPUT_LEFT), input_high = AT(INPUT_HIGH);
    const int64_t slope = (int32_t)AT(SLOPE);
    const uint32_t bias[3] = { AT(BIAS), AT(BIAS + 4), AT(BIAS + 8) };
    const uint64_t mix_bias[3] = { LD64(record + MIX_BIAS), LD64(record + MIX_BIAS + 8), LD64(record + MIX_BIAS + 16) };
    uint32_t at = AT(RING_START), done = 0, last_sign = 0, sp = c->sp - 52u;
    int32_t y[3] = { 0, 0, 0 };
#ifdef HR_FAST_VECTORS
    int32_t wide[15][3][4];                             /* the taps' weights, widened (sums(), above) */
    int64_t condition_weight[3];
#endif
    int k;
    for (k = 0; k < 12; ++k)                            /* the registers the pedal's function keeps for its caller, on the pedal's stack as there */
        ST32(sp + 4u * (uint32_t)k, c->r[4 + k]);
    ST32(sp + 48u, c->rets);
    for (k = 0; k < taps; ++k)
        tap[k] = (const word *)(m + AT(TAP + 4 * k));
#ifdef HR_FAST_VECTORS
    for (k = 0; k < taps; ++k) {                        /* value 3k + i of a sample has weight [3 (3k + i) + j] for sum j */
        int i, j;
        for (j = 0; j < 3; ++j) {
            for (i = 0; i < 3; ++i)
                wide[k][j][i] = weights[3 * (3 * k + i) + j];
            wide[k][j][3] = 0;
        }
    }
    for (k = 0; k < 3; ++k)
        condition_weight[k] = weights[9 * taps + k];
#endif
    do {
        const uint32_t sample = done / 4u;              /* words into each tap */
        uint64_t sum[3] = { round, round, round };
        uint8_t *to, *mirror;
        const word *input;
        int j;
#ifdef HR_FAST_VECTORS
        {
            const int64_t v = (int32_t)SAR((uint32_t)*condition++, condition_scale);
            sums((const int32_t (*)[3][4])wide, tap, taps, sample, sum);
            for (j = 0; j < 3; ++j)
                sum[j] += (uint64_t)(condition_weight[j] * v);
        }
#else
        {                                               /* without vectors: straight from the taps, each value times its three weights */
            const half *w = weights;
            int64_t v;
            for (k = 0; k < taps; ++k) {
                const word *from = tap[k] + sample;
                for (j = 0; j < 3; ++j, w += 3) {
                    v = from[j];
                    sum[0] += (uint64_t)(w[0] * v);
                    sum[1] += (uint64_t)(w[1] * v);
                    sum[2] += (uint64_t)(w[2] * v);
                }
            }
            v = (int32_t)SAR((uint32_t)*condition++, condition_scale);
            sum[0] += (uint64_t)(w[0] * v);
            sum[1] += (uint64_t)(w[1] * v);
            sum[2] += (uint64_t)(w[2] * v);
        }
#endif
        for (j = 0; j < 3; ++j) {
            const int32_t v = (int32_t)((uint32_t)SAR64(sum[j], scale) + bias[j]);
            y[j] = v >= 0 ? v : (int32_t)(uint32_t)SAR64(0x800000u + (uint64_t)(v * slope), 24);
            head[sample + (uint32_t)j] = (word)((uint32_t)head[sample + (uint32_t)j] + SAR((uint32_t)y[j], head_scale));
        }
        to = ring + at;
        mirror = (int32_t)at < (int32_t)mirror_below ? to + size : to;
        at += 12u;
        if (at == size)
            at = 0;
        input = tap[taps - 1] + sample;
        for (j = 0; j < 3; ++j) {
            uint32_t low = (uint32_t)input[j], high, out;
            uint64_t all = mix_bias[j] + (uint64_t)(mix[3 * j] * (int64_t)y[0]) + (uint64_t)(mix[3 * j + 1] * (int64_t)y[1]) + (uint64_t)(mix[3 * j + 2] * (int64_t)y[2]);
            if (second_form && (int32_t)input_right < 0) {
                high = SAR(low, input_high);
                low = SHL(low, input_left);
            } else {
                if (second_form)
                    low = SAR(low, input_right) + (SHR(low, input_round) & 1u);
                high = SAR(low, 31);
            }
            all = SAR64(all, mix_scale) + PAIR(high, low);
            low = (uint32_t)all;
            high = (uint32_t)(all >> 32);
            last_sign = SAR(low, 31);
            out = high != last_sign ? (high >> 31) + 0x7FFFFFFFu : low;     /* what does not fit 32 bits is the largest or the smallest that does */
            memcpy(to + 4 * j, &out, 4);
            memcpy(mirror + 4 * j, &out, 4);
        }
        done += 12u;
    } while (done != count);
    ST32(record + RING_AT, at);
    ST32(record + CONDITION_AT, (uint32_t)((const uint8_t *)condition - m));
    c->r[0] = count;                                    /* as the pedal's function leaves them */
    c->r[1] = mix_scale;
    c->r[2] = (uint32_t)y[1];
    c->r[3] = last_sign;
#undef AT
}

static void layer6(struct hr_cpu *c) { layer(c, 6, 0); }
static void layer6_shift(struct hr_cpu *c) { layer(c, 6, 1); }
static void layer15(struct hr_cpu *c) { layer(c, 15, 0); }
static void layer15_shift(struct hr_cpu *c) { layer(c, 15, 1); }

/* The registers r4 to r15 and the return that a function of the pedal keeps for its caller, where it puts them: on the
 * pedal's stack, below what the caller has there (the place is written as on the pedal, and read by nobody). */
static void kept_for_caller(const struct hr_cpu *c)
{
    const uint32_t sp = c->sp - 52u;
    int k;
    for (k = 0; k < 12; ++k)
        ST32(sp + 4u * (uint32_t)k, c->r[4 + k]);
    ST32(sp + 48u, c->rets);
}

static int32_t within_32_bits(uint64_t v)                /* what does not fit is the largest or the smallest that does */
{
    const int64_t s = (int64_t)v;
    return s > INT32_MAX ? INT32_MAX : s < INT32_MIN ? INT32_MIN : (int32_t)s;
}

/* --- the head of the capture's network: capture_live_head3 (in a build whose translation has it) ---
 *
 * For each sample: the three values that come in are put into the head's ring (and a second time a ring's length further
 * on, while the place is below MIRROR_BELOW: a window that crosses the ring's end can then be read in one piece); the window
 * of TAPS words that ends BACK bytes behind the sample is summed, each word times its 16-bit weight, beginning with ROUND,
 * in 64 bits; the sum gets 1 more unless it is negative, is shifted right by SHIFT and kept within 32 bits; the 64-bit
 * BIAS is added and that is kept within 32 bits again; the result is the sample's output. */
#ifdef HR_NATIVE_capture_live_head3
enum {
    H_IN = 0, H_RING = 4, H_AT = 8, H_SIZE = 12, H_MIRROR_BELOW = 16, H_BACK = 20, H_WEIGHTS = 24, H_OUT = 28,
    H_COUNT = 32, H_TAPS = 36, H_ROUND = 40, H_SHIFT = 44, H_BIAS = 48     /* in bytes into the head's record; BIAS: low word, high word */
};

static void head3(struct hr_cpu *c)
{
    uint8_t *const m = hr_memory;
    const uint32_t record = c->r[0];
#define AT(offset) LD32(record + (uint32_t)(offset))
    const uint32_t ring = AT(H_RING), size = AT(H_SIZE), mirror_below = AT(H_MIRROR_BELOW), back = AT(H_BACK), taps = AT(H_TAPS);
    const uint32_t round = AT(H_ROUND), shift = AT(H_SHIFT);
    const uint64_t bias = LD64(record + H_BIAS);
    const half *const weights = (const half *)(m + AT(H_WEIGHTS));
    uint32_t in = AT(H_IN), out = AT(H_OUT), at = AT(H_AT), count = AT(H_COUNT);
    uint32_t value = 0, high = 0, low = 0;
    kept_for_caller(c);
    do {
        const uint32_t place = ring + at, again = (int32_t)at < (int32_t)mirror_below ? place + size : place;
        int32_t from = (int32_t)(at - back);
        const word *window;
        uint64_t sum = round, both;
        uint32_t k;
        memcpy(m + place, m + in, 12);
        memcpy(m + again, m + in, 12);
        in += 12u;
        if (from < 0)
            from += (int32_t)size;
        window = (const word *)(m + ring + (uint32_t)from);
        for (k = 0; k < taps; ++k)
            sum += (uint64_t)((int64_t)weights[k] * window[k]);
        sum += (int64_t)sum < 0 ? 0u : 1u;
        value = (uint32_t)within_32_bits(SAR64(sum, shift));
        both = (uint64_t)(int64_t)(int32_t)value + bias;
        low = (uint32_t)both;
        high = (uint32_t)(both >> 32);
        value = (uint32_t)within_32_bits(both);
        ST32(out, value);
        out += 4u;
        at += 12u;
        if (at == size)
            at = 0;
    } while (--count);
    ST32(record + H_AT, at);
    c->r[0] = value;                                    /* as the pedal's function leaves them */
    c->r[1] = high;
    c->r[2] = low;
    c->r[3] = ring;
#undef AT
}
#define HR_FAST_HEAD(x) x(capture_live_head3, head3)
#else
#define HR_FAST_HEAD(x)
#endif

/* --- a copy of words: hr_capture_copy_words, HyperRig's own (in a build that has it) ---
 * r2 words from r1 to r0, one after the other from the first: where the two overlap with the target behind the source, what
 * was copied is copied again, as on the pedal. Left: r0 and r1 behind the words, r2 0, r3 the last word. */
#ifdef HR_NATIVE_hr_capture_copy_words
static void copy_words(struct hr_cpu *c)
{
    const uint32_t to = c->r[0], from = c->r[1], count = c->r[2], bytes = 4u * count;
    if (!count)
        return;
    if (to <= from || to >= from + bytes)
        memmove(hr_memory + to, hr_memory + from, bytes);
    else {
        uint32_t k;
        for (k = 0; k < bytes; k += 4)
            ST32(to + k, LD32(from + k));
    }
    c->r[0] = to + bytes;
    c->r[1] = from + bytes;
    c->r[2] = 0;
    c->r[3] = LD32(to + bytes - 4u);
}
#define HR_FAST_COPY(x) x(hr_capture_copy_words, copy_words)
#else
#define HR_FAST_COPY(x)
#endif

/* Each function of the application that this file does, and what does it here. */
#define HR_FAST_LIST(x) x(capture_live_layer6, layer6) x(capture_live_layer6_shift, layer6_shift) x(capture_live_layer15, layer15) \
    x(capture_live_layer15_shift, layer15_shift) HR_FAST_HEAD(x) HR_FAST_COPY(x)

#ifndef HR_FAST_CHECK
#define PLAIN(name, mine) void f_##name(struct hr_cpu *c) { mine(c); }
HR_FAST_LIST(PLAIN)
#else
/* The check: the translation and this file on the same memory, and everything they leave compared. The pedal's RAM is what a
 * function can write; the flags are left out (no caller reads them behind a call). */
enum { RAM = 0x01C00000u, RAM_END = 0x02000000u };

static void twice(struct hr_cpu *c, void (*translated)(struct hr_cpu *), void (*mine)(struct hr_cpu *), const char *name, unsigned long *calls)
{
    static uint8_t *before, *theirs;
    static char why[160];
    struct hr_cpu was = *c, they;
    if (*calls >= (unsigned long)HR_FAST_CHECK) {
        mine(c);
        return;
    }
    ++*calls;
    if (!before && (!(before = malloc(RAM_END - RAM)) || !(theirs = malloc(RAM_END - RAM)))) {
        hr_fault(c, "no room for the check of this machine's own functions");
        return;
    }
    memcpy(before, hr_memory + RAM, RAM_END - RAM);
    translated(c);
    they = *c;
    memcpy(theirs, hr_memory + RAM, RAM_END - RAM);
    memcpy(hr_memory + RAM, before, RAM_END - RAM);
    *c = was;
    mine(c);
    if (memcmp(theirs, hr_memory + RAM, RAM_END - RAM) || memcmp(they.r, c->r, sizeof they.r) || they.sp != c->sp) {
        snprintf(why, sizeof why, "%s: this machine's own form differs from the translation", name);
        hr_fault(c, why);
    }
}

#define CHECKED(name, mine) static unsigned long checked_##name; \
    void f_##name(struct hr_cpu *c) { twice(c, f_##name##_translated, mine, #name, &checked_##name); }
HR_FAST_LIST(CHECKED)

/* How many calls of each were compared, and their names: for the tool that reports the check. How many there are. */
#define REPORTED(name, mine) if (n < room) { counts[n] = checked_##name; names[n] = #name; } ++n;
unsigned hr_fast_checked(unsigned long *counts, const char **names, unsigned room)
{
    unsigned n = 0;
    HR_FAST_LIST(REPORTED)
    return n;
}
#endif
