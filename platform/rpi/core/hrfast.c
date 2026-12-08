/* The pedal's application written by hand as C of this machine's own: the capture's engine, and the effects' pieces one by one.
 *
 * Nine tenths of a block's time are in four functions of the application: a layer of the capture's network with six or with
 * fifteen taps, each in two forms. Beside them the network's head (capture_live_head3) and, in a HyperRig build, its copy of
 * words (hr_capture_copy_words) are done here too, and in a build that has HyperRig's join of the taps the capture's driver
 * around the layers; and, at the end of the file, the effects' pieces that have been written so far, readable, in whole
 * numbers or in the pedal's order of floating point. The translator leaves these functions to this file
 * (tools/lift_listing.py --native; the names are in tools/lift_base_pedal.py) and writes its own translation of each beside
 * them as NAME_translated. What is here does what those do, to the bit: the same numbers into the same places of the pedal's
 * memory, the same registers left for the caller. It is written as what the layer is, so that a compiler can do it well:
 *
 *   for every sample of the block
 *     three sums, one for each channel: every tap's three values, and the conditioning value, each times its weight
 *     each sum scaled, its bias added, and bent (a negative value is made smaller by the layer's slope)
 *     the bent values, scaled, added to the three sums that the network's head reads at the end
 *     the three values mixed into three outputs, the layer's own input added (scaled in the second form), kept within 32 bits,
 *     and written into the ring that the next layer reads its taps from
 *
 * The arithmetic is whole numbers throughout, 64 bits wide where the pedal's is, so the order of the additions is free. The
 * three sums are where the time is. They are made for up to CHUNK samples before the first of them is bent, which is the
 * pedal's order of reading and writing wherever what the layer writes is not what the sums read (the layer looks, and goes
 * sample by sample where it is). On a machine with NEON four samples are summed, bent and put out at once, every lane a
 * sample; -DHR_FAST_PLAIN leaves the vectors out. The head and the copy are said where they stand.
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
#include "hr_pedal_table.h"
#ifndef HR_PEDAL_LAYER_MIRROR
#error "the pedal folder is older than its table's word on the layers' mirror mark: make it again with tools/lift_base_pedal.py"
#endif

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
    MIRROR_BELOW = 184, /* an output below this place of the ring is written a second time, RING_SIZE further on (HR_PEDAL_LAYER_MIRROR) */
    RING_AT = 188, CONDITION_AT = 192                   /* where the function is: kept in the record as it goes */
};

/* The registers r4 to r15 and the return that a function of the pedal keeps for its caller, where it puts them: on the
 * pedal's stack, below what the caller has there (the place is written as on the pedal, and read by nobody). */
static void kept_these(const struct hr_cpu *c, unsigned mask, int with_return)   /* bit k: register k, in their order, then the return */
{
    unsigned n = with_return ? 1u : 0u, k;
    uint32_t at;
    for (k = 0; k < 16; ++k)
        n += mask >> k & 1u;
    at = c->sp - 4u * n;
    for (k = 0; k < 16; ++k)
        if (mask >> k & 1u) {
            ST32(at, c->r[k]);
            at += 4u;
        }
    if (with_return)
        ST32(at, c->rets);
}

static void kept_up_to(const struct hr_cpu *c, int last)     /* r4 to LAST, then the return */
{
    kept_these(c, (2u << last) - 16u, 1);
}

static void kept_for_caller(const struct hr_cpu *c)
{
    kept_up_to(c, 15);
}

static inline int32_t least(int32_t a, int32_t b) { return a < b ? a : b; }
static inline int32_t most(int32_t a, int32_t b) { return a > b ? a : b; }

/* A product of two Q31 numbers as 64 bits, over 2^31 and rounded toward zero (the pedal adds 2^31 - 1 to one below 0 first). */
static inline int64_t toward_zero(int64_t product)
{
    return (int64_t)((uint64_t)product + (product < 0 ? 0x7FFFFFFFu : 0u)) >> 31;
}

/* A sum over 2^SHIFT, held within 31 bits; HIGH gets the word the pedal leaves in the sum's upper register (all ones but the
 * top bit when it was held), and the result says whether it was held. */
static inline int held(uint64_t sum, unsigned shift, uint32_t *value, uint32_t *high)
{
    const int64_t s = (int64_t)sum >> shift;
    *value = (uint32_t)s;
    *high = (uint32_t)((uint64_t)s >> 32);
    if ((int32_t)*high == (int32_t)*value >> 31)
        return 0;
    *value = *high >> 31 ? 0x80000001u : 0x7FFFFFFFu;
    *high = 0x7FFFFFFFu;
    return 1;
}

/* A times B as signed 64 bits, shifted right by SHIFT (rounded down), its lower word: the pedal's "r1_r0 = a * b (s); r1_r0 >>>=
 * shift; then r0". With SHIFT 32 it is the product's upper word. */
static inline uint32_t times(uint32_t a, uint32_t b, unsigned shift)
{
    return (uint32_t)((int64_t)(int32_t)a * (int32_t)b >> shift);
}

static inline uint32_t halved(uint32_t a)               /* over 2, rounded down */
{
    return (uint32_t)((int32_t)a >> 1);
}

/* The three sums of a sample: every tap's three values, each times its three weights, beginning with ROUND; the conditioning
 * value is added by the caller. With NEON a tap's three values and the word behind them are loaded as four, and the fourth
 * counts for nothing (its weight is 0; the word is in the pedal's memory, whatever it holds); the weights are widened to 32
 * bits once a call (by_sample: for each tap, for each sum, the weights of its three values and a 0). */
#if defined(__aarch64__) && !defined(HR_FAST_PLAIN)
#define HR_FAST_VECTORS
#include <arm_neon.h>
#endif

enum { CHUNK = 64 };                                    /* samples whose sums are made before the first of them is bent */

struct sums_of {                                        /* what the sums of a layer read, for a call */
    const half *weights;
    const word *tap[15];
    int taps;
    uint32_t round;
    int live;                                           /* the weights are read where they lie, at every sample: what the call writes may reach them */
#ifdef HR_FAST_VECTORS
    int32_t by_sample[15][3][4];
    int32_t by_value[46][4];                            /* for each value of a sample (three a tap, then the conditioning one): its three weights and a 0 */
#endif
};

static inline void sums_of_sample(const struct sums_of *s, uint32_t at, int64_t condition, uint64_t sum[3])
{
    int k;
#ifdef HR_FAST_VECTORS
    if (!s->live) {
        int64x2_t low0 = vdupq_n_s64(0), low1 = low0, low2 = low0, high0 = low0, high1 = low0, high2 = low0;
        for (k = 0; k < s->taps; ++k) {
            const int32x4_t v = vld1q_s32((const int32_t *)(s->tap[k] + at));
            const int32x4_t w0 = vld1q_s32(s->by_sample[k][0]), w1 = vld1q_s32(s->by_sample[k][1]), w2 = vld1q_s32(s->by_sample[k][2]);
            low0 = vmlal_s32(low0, vget_low_s32(w0), vget_low_s32(v));
            high0 = vmlal_high_s32(high0, w0, v);
            low1 = vmlal_s32(low1, vget_low_s32(w1), vget_low_s32(v));
            high1 = vmlal_high_s32(high1, w1, v);
            low2 = vmlal_s32(low2, vget_low_s32(w2), vget_low_s32(v));
            high2 = vmlal_high_s32(high2, w2, v);
        }
        sum[0] = s->round + (uint64_t)vaddvq_s64(vaddq_s64(low0, high0));
        sum[1] = s->round + (uint64_t)vaddvq_s64(vaddq_s64(low1, high1));
        sum[2] = s->round + (uint64_t)vaddvq_s64(vaddq_s64(low2, high2));
    } else
#endif
    {
        const half *w = s->weights;
        sum[0] = sum[1] = sum[2] = s->round;
        for (k = 0; k < s->taps; ++k) {
            const word *from = s->tap[k] + at;
            int i;
            for (i = 0; i < 3; ++i, w += 3) {
                const int64_t v = from[i];
                sum[0] += (uint64_t)(w[0] * v);
                sum[1] += (uint64_t)(w[1] * v);
                sum[2] += (uint64_t)(w[2] * v);
            }
        }
    }
    {
        const half *w = s->weights + 9 * s->taps;
        sum[0] += (uint64_t)(w[0] * condition);
        sum[1] += (uint64_t)(w[1] * condition);
        sum[2] += (uint64_t)(w[2] * condition);
    }
}

/* The sums of four samples at once, with NEON: a tap's values of the four are loaded as three vectors, one for each of a
 * sample's three values (vld3q), and each vector is multiplied by its three weights (lanes of by_value). Every lane counts. */
#ifdef HR_FAST_VECTORS
#define FOUR(sum0, sum1, x, u) do { \
        sum0##0 = vmlal_laneq_s32(sum0##0, vget_low_s32(x), u, 0); sum1##0 = vmlal_high_laneq_s32(sum1##0, x, u, 0); \
        sum0##1 = vmlal_laneq_s32(sum0##1, vget_low_s32(x), u, 1); sum1##1 = vmlal_high_laneq_s32(sum1##1, x, u, 1); \
        sum0##2 = vmlal_laneq_s32(sum0##2, vget_low_s32(x), u, 2); sum1##2 = vmlal_high_laneq_s32(sum1##2, x, u, 2); \
    } while (0)

static inline void sums_of_four(const struct sums_of *s, uint32_t at, int32x4_t condition, int64_t (*sums)[CHUNK], int first)
{
    const int64x2_t round = vdupq_n_s64((int64_t)(uint64_t)s->round);
    int64x2_t a0 = round, a1 = round, a2 = round, b0 = round, b1 = round, b2 = round;     /* a: the first two samples, b: the last two */
    int k;
    for (k = 0; k < s->taps; ++k) {
        const int32x4x3_t v = vld3q_s32((const int32_t *)(s->tap[k] + at));
        FOUR(a, b, v.val[0], vld1q_s32(s->by_value[3 * k]));
        FOUR(a, b, v.val[1], vld1q_s32(s->by_value[3 * k + 1]));
        FOUR(a, b, v.val[2], vld1q_s32(s->by_value[3 * k + 2]));
    }
    FOUR(a, b, condition, vld1q_s32(s->by_value[3 * s->taps]));
    vst1q_s64(sums[0] + first, a0);
    vst1q_s64(sums[0] + first + 2, b0);
    vst1q_s64(sums[1] + first, a1);
    vst1q_s64(sums[1] + first + 2, b1);
    vst1q_s64(sums[2] + first, a2);
    vst1q_s64(sums[2] + first + 2, b2);
}
#undef FOUR

/* Shift counts for NEON's shift by a register (a negative count shifts right), from the pedal's: it takes a count as 0 to 255,
 * and more than the width shifts a value right to its sign (sar), or out of it (gone: left, or right without the sign). */
static inline int32_t sar(uint32_t c, uint32_t width)
{
    c &= 255u;
    return -(int32_t)(c > width - 1u ? width - 1u : c);
}

static inline int32_t gone(uint32_t c)
{
    c &= 255u;
    return (int32_t)(c > 32u ? 32u : c);
}

struct puts_of {                                        /* what the bending and putting out of four samples at once needs, for a call */
    int64x2_t scale, mix_scale, mix_bias[3], half;
    int32x4_t bias[3], slope, head_scale, input_right, input_round, input_left, input_high, one;
    int32_t mix[9];
    int pair, second_form;                              /* pair: the input is made a 64-bit number of two shifted words */
};

/* N samples (a multiple of four) whose sums are made: bent, added to the head's sums, mixed, their input added, kept within
 * 32 bits and put into OUTS, three words a sample. Y1 gets the last sample's second bent value, LOW2 the low word of its third
 * output before that was kept within 32 bits (what the pedal's function leaves in two registers). */
static void put_four(const struct puts_of *p, int64_t (*sums)[CHUNK], uint32_t n, word *head, const word *input, int32_t *outs, int32_t *y1, uint32_t *low2)
{
    int32x4_t last_y1 = vdupq_n_s32(0), last_low2 = last_y1;
    uint32_t i;
    for (i = 0; i < n; i += 4) {
        int32x4x3_t y, out, h = vld3q_s32((const int32_t *)(head + 3u * i));
        const int32x4x3_t x = vld3q_s32((const int32_t *)(input + 3u * i));
        int j, k;
        for (j = 0; j < 3; ++j) {
            const int32x4_t v = vaddq_s32(vcombine_s32(vmovn_s64(vshlq_s64(vld1q_s64(sums[j] + i), p->scale)),
                                                       vmovn_s64(vshlq_s64(vld1q_s64(sums[j] + i + 2), p->scale))), p->bias[j]);
            const int32x4_t bent = vcombine_s32(vmovn_s64(vshrq_n_s64(vmlal_s32(p->half, vget_low_s32(v), vget_low_s32(p->slope)), 24)),
                                                vmovn_s64(vshrq_n_s64(vmlal_high_s32(p->half, v, p->slope), 24)));
            y.val[j] = vbslq_s32(vcltzq_s32(v), bent, v);
            h.val[j] = vaddq_s32(h.val[j], vshlq_s32(y.val[j], p->head_scale));
        }
        vst3q_s32((int32_t *)(head + 3u * i), h);
        for (j = 0; j < 3; ++j) {
            int64x2_t low = p->mix_bias[j], high = p->mix_bias[j], in_low, in_high;
            int32x4_t v = x.val[j];
            for (k = 0; k < 3; ++k) {
                low = vmlal_n_s32(low, vget_low_s32(y.val[k]), p->mix[3 * j + k]);
                high = vmlal_high_n_s32(high, y.val[k], p->mix[3 * j + k]);
            }
            low = vshlq_s64(low, p->mix_scale);
            high = vshlq_s64(high, p->mix_scale);
            if (p->pair) {
                const int32x4_t upper = vshlq_s32(v, p->input_high);
                v = vreinterpretq_s32_u32(vshlq_u32(vreinterpretq_u32_s32(v), p->input_left));
                in_low = vreinterpretq_s64_s32(vzip1q_s32(v, upper));
                in_high = vreinterpretq_s64_s32(vzip2q_s32(v, upper));
            } else {
                if (p->second_form)
                    v = vaddq_s32(vshlq_s32(v, p->input_right),
                                  vandq_s32(vreinterpretq_s32_u32(vshlq_u32(vreinterpretq_u32_s32(v), p->input_round)), p->one));
                in_low = vmovl_s32(vget_low_s32(v));
                in_high = vmovl_high_s32(v);
            }
            low = vaddq_s64(low, in_low);
            high = vaddq_s64(high, in_high);
            out.val[j] = vcombine_s32(vqmovn_s64(low), vqmovn_s64(high));     /* what does not fit 32 bits is the largest or the smallest that does */
            if (j == 2)
                last_low2 = vcombine_s32(vmovn_s64(low), vmovn_s64(high));
        }
        vst3q_s32(outs + 3u * i, out);
        last_y1 = y.val[1];
    }
    *y1 = vgetq_lane_s32(last_y1, 3);
    *low2 = (uint32_t)vgetq_lane_s32(last_low2, 3);
}
#endif

/* Do the pedal's addresses [a, a + n) and [b, b + m) share a byte? */
static int share(uint32_t a, uint64_t n, uint32_t b, uint64_t m)
{
    return (uint64_t)a < (uint64_t)b + m && (uint64_t)b < (uint64_t)a + n;
}

static void layer(struct hr_cpu *c, int taps, int second_form)
{
    uint8_t *const m = hr_memory;
    const uint32_t record = c->r[0];
#define AT(offset) LD32(record + (uint32_t)(offset))
    const uint32_t weights_at = AT(WEIGHTS), mix_at = AT(MIX), condition_at = AT(CONDITION), head_at = AT(HEAD), ring_at = AT(RING);
    const half *const mix = (const half *)(m + mix_at);
    const word *const condition = (const word *)(m + condition_at);
    word *head = (word *)(m + head_at);
    uint8_t *const ring = m + ring_at;
    const uint32_t scale = AT(SCALE), head_scale = AT(HEAD_SCALE), mix_scale = AT(MIX_SCALE), condition_scale = AT(CONDITION_SCALE);
    const uint32_t size = AT(RING_SIZE), count = AT(COUNT), mirror_below = AT(MIRROR_BELOW);
    const uint32_t input_right = AT(INPUT_RIGHT), input_round = AT(INPUT_ROUND), input_left = AT(INPUT_LEFT), input_high = AT(INPUT_HIGH);
    const int64_t slope = (int32_t)AT(SLOPE);
    const uint32_t bias[3] = { AT(BIAS), AT(BIAS + 4), AT(BIAS + 8) };
    const uint64_t mix_bias[3] = { LD64(record + MIX_BIAS), LD64(record + MIX_BIAS + 8), LD64(record + MIX_BIAS + 16) };
    const uint32_t start = AT(RING_START);
    const uint32_t round = AT(ROUND);
    uint32_t at = start, done = 0, turns = 0, last_sign = 0, step = 1, samples = 0;     /* turns: the samples done */
    int32_t y[3] = { 0, 0, 0 };
    int64_t sums[3][CHUNK];
    struct sums_of s;
#ifdef HR_FAST_VECTORS
    struct puts_of p;
#endif
    int k;
    kept_for_caller(c);
    s.weights = (const half *)(m + weights_at);
    s.taps = taps;
    s.round = round;
    for (k = 0; k < taps; ++k)
        s.tap[k] = (const word *)(m + AT(TAP + 4 * k));
#ifdef HR_FAST_VECTORS
    for (k = 0; k < 3 * taps + 1; ++k) {                /* value k of a sample has weight [3 k + j] for sum j */
        int j;
        for (j = 0; j < 3; ++j) {
            s.by_value[k][j] = s.weights[3 * k + j];
            if (k < 3 * taps)
                s.by_sample[k / 3][j][k % 3] = s.weights[3 * k + j];
        }
        s.by_value[k][3] = 0;
        if (k < 3 * taps && k % 3 == 2)
            s.by_sample[k / 3][0][3] = s.by_sample[k / 3][1][3] = s.by_sample[k / 3][2][3] = 0;
    }
    p.scale = vdupq_n_s64(sar(scale, 64));
    p.mix_scale = vdupq_n_s64(sar(mix_scale, 64));
    p.half = vdupq_n_s64(0x800000);
    for (k = 0; k < 3; ++k) {
        p.mix_bias[k] = vdupq_n_s64((int64_t)mix_bias[k]);
        p.bias[k] = vdupq_n_s32((int32_t)bias[k]);
    }
    for (k = 0; k < 9; ++k)
        p.mix[k] = mix[k];
    p.slope = vdupq_n_s32((int32_t)slope);
    p.head_scale = vdupq_n_s32(sar(head_scale, 32));
    p.input_right = vdupq_n_s32(sar(input_right, 32));
    p.input_round = vdupq_n_s32(-gone(input_round));
    p.input_left = vdupq_n_s32(gone(input_left));
    p.input_high = vdupq_n_s32(sar(input_high, 32));
    p.one = vdupq_n_s32(1);
    p.pair = second_form && (int32_t)input_right < 0;
    p.second_form = second_form;
#endif
    /* Sums made ahead of their samples, and samples put out a turn at a time, are the pedal's only where nothing that is written
     * (the head's sums, the ring and its second copy) is what the sums read (the taps, the conditioning values, the weights), the
     * mix reads (its weights) or the other is written. */
    if (count && count % 12u == 0 && size % 12u == 0 && start % 12u == 0 && start < size && size < 0x40000000u) {
        const uint64_t ring_bytes = (uint64_t)size + size;
        int apart = !share(head_at, count, condition_at, count / 3u) && !share(ring_at, ring_bytes, condition_at, count / 3u)
            && !share(head_at, count, weights_at, 2u * (9u * (uint32_t)taps + 3u)) && !share(ring_at, ring_bytes, weights_at, 2u * (9u * (uint32_t)taps + 3u))
            && !share(head_at, count, mix_at, 18u) && !share(ring_at, ring_bytes, mix_at, 18u) && !share(head_at, count, ring_at, ring_bytes);
        for (k = 0; k < taps && apart; ++k) {
            const uint32_t tap_at = AT(TAP + 4 * k);
            apart = !share(head_at, count, tap_at, count + 4u) && !share(ring_at, ring_bytes, tap_at, count + 4u);
        }
        if (apart)
            step = CHUNK;
        samples = count / 12u;
    }
    s.live = step == 1;                                 /* sample by sample: what is written may be what is read next */
    do {
        const uint32_t first = done / 4u;               /* the turn's first sample, in words into each tap */
        uint32_t n = 1, i = 0;
        if (step > 1)
            n = samples - turns < step ? samples - turns : step;
#ifdef HR_FAST_VECTORS
        if (n >= 4) {
            const int32x4_t shift = vdupq_n_s32(-(int32_t)((condition_scale & 255u) > 31u ? 31u : condition_scale & 255u));
            for (; i + 4 <= n; i += 4)
                sums_of_four(&s, first + 3u * i, vshlq_s32(vld1q_s32((const int32_t *)(condition + turns + i)), shift), sums, (int)i);
        }
#endif
        for (; i < n; ++i) {
            uint64_t sum[3];
            int j;
            sums_of_sample(&s, first + 3u * i, (int32_t)SAR((uint32_t)condition[turns + i], condition_scale), sum);
            for (j = 0; j < 3; ++j)
                sums[j][i] = (int64_t)sum[j];
        }
        i = 0;
#ifdef HR_FAST_VECTORS
        if (n >= 4) {
            const uint32_t four = n & ~3u;
            int32_t outs[3 * CHUNK];
            uint32_t low2, from = 0;
            put_four(&p, sums, four, head + first, s.tap[taps - 1] + first, outs, &y[1], &low2);
            last_sign = SAR(low2, 31);
            while (from < four) {                       /* into the ring, in runs up to its end; a run's part below MIRROR_BELOW a second time */
                const uint32_t run = (size - at) / 12u < four - from ? (size - at) / 12u : four - from;
                memcpy(ring + at, outs + 3u * from, 12u * run);
                if (HR_PEDAL_LAYER_MIRROR && (int32_t)at < (int32_t)mirror_below) {
                    const uint64_t below = ((uint64_t)mirror_below - at + 11u) / 12u;
                    memcpy(ring + at + size, outs + 3u * from, 12u * (below < run ? (uint32_t)below : run));
                }
                at += 12u * run;
                if (at == size)
                    at = 0;
                from += run;
            }
            i = four;
        }
#endif
        for (; i < n; ++i) {
            const uint32_t sample = first + 3u * i;     /* words into each tap */
            uint8_t *to, *mirror;
            const word *input;
            int j;
            for (j = 0; j < 3; ++j) {
                const int32_t v = (int32_t)((uint32_t)SAR64((uint64_t)sums[j][i], scale) + bias[j]);
                y[j] = v >= 0 ? v : (int32_t)(uint32_t)SAR64(0x800000u + (uint64_t)(v * slope), 24);
                head[sample + (uint32_t)j] = (word)((uint32_t)head[sample + (uint32_t)j] + SAR((uint32_t)y[j], head_scale));
            }
            to = ring + at;
            mirror = HR_PEDAL_LAYER_MIRROR && (int32_t)at < (int32_t)mirror_below ? to + size : to;
            at += 12u;
            if (at == size)
                at = 0;
            input = s.tap[taps - 1] + sample;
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
        }
        done += 12u * n;
        turns += n;
    } while (done != count);
    ST32(record + RING_AT, at);
    ST32(record + CONDITION_AT, condition_at + 4u * turns);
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

/* ===== The effects' pieces =====
 *
 * --- three all-pass filters in a row, in place: diffusion_kernels_all_pass_cascade (the reverbs' diffusion) ---
 *
 * For each of COUNT samples, each of the three filters in turn: the value D read from its delay line (READ), the sample made
 * larger by D times the filter's gain G (Q31, rounded toward zero), written into its delay line (WRITE), and made D less that
 * sum times G (Q31, rounded down); what leaves 24 bits is 2^24 with its sign. The sample is then what the third filter gives.
 * Whole numbers throughout, in the pedal's order. */
#ifdef HR_NATIVE_diffusion_kernels_all_pass_cascade
enum { A_SAMPLES = 0, A_READ = 4, A_WRITE = 16, A_COUNT = 28, A_GAIN = 32 };     /* in bytes into the record; three of each kind */

static int64_t q31(int32_t a, int32_t g)                /* a times g over 2^31, rounded down, as 64 bits */
{
    return ((int64_t)a * g) >> 31;
}

static void all_pass_cascade(struct hr_cpu *c)
{
    const uint32_t record = c->r[0], samples = LD32(record + A_SAMPLES), end = samples + 4u * LD32(record + A_COUNT);
    uint32_t read[3], write[3], at, d = 0;
    int32_t gain[3];
    int64_t last = 0;
    int k;
    for (k = 0; k < 3; ++k) {
        read[k] = LD32(record + A_READ + 4u * (uint32_t)k);
        write[k] = LD32(record + A_WRITE + 4u * (uint32_t)k);
        gain[k] = (int32_t)LD32(record + A_GAIN + 4u * (uint32_t)k);
    }
    kept_for_caller(c);
    ST32(c->sp - 56u, end);                             /* the end, where the pedal's function keeps it */
    at = samples;
    do {
        int32_t x = (int32_t)LD32(at);
        for (k = 0; k < 3; ++k) {
            const int64_t product = (int64_t)(int32_t)(d = LD32(read[k])) * gain[k];
            x = (int32_t)((uint32_t)x + (uint32_t)((product + (product < 0 ? 0x7FFFFFFF : 0)) >> 31));   /* rounded toward zero */
            ST32(write[k], (uint32_t)x);
            read[k] += 4u;
            write[k] += 4u;
            last = q31(x, gain[k]);
            x = (int32_t)(d - (uint32_t)last);
            if (ABS((uint32_t)x) >> 24)
                x = x < 0 ? -0x1000000 : 0x1000000;
        }
        ST32(at, (uint32_t)x);
        at += 4u;
    } while (at != end);
    c->r[0] = (uint32_t)last;                           /* as the pedal's function leaves them */
    c->r[1] = (uint32_t)((uint64_t)last >> 32);
    c->r[2] = end;
    c->r[3] = d;
}
#define HR_FAST_CASCADE(x) x(diffusion_kernels_all_pass_cascade, all_pass_cascade)
#else
#define HR_FAST_CASCADE(x)
#endif

/* --- a filter that splits a sample in two: filter_kernels_split_filter (shared by many effects) ---
 *
 * A one-pole filter with the state Y follows the first input: Y = Y A + X B (Q31, the sum of the two products rounded toward
 * zero). For each sample S of the second input, T = S G (Q31, rounded toward zero) + Y goes to SUM, and S less T G (Q31,
 * rounded down) to REST. The first input is read one sample ahead, as the pedal reads it: its loads come before the stores of
 * the sample, which counts when an output lies over an input. Y is kept in the record. Whole numbers, in the pedal's order. */
#ifdef HR_NATIVE_filter_kernels_split_filter
enum { S_IN = 0, S_REST = 4, S_COUNT = 8, S_B = 12, S_A = 16, S_STATE = 20, S_SIDE = 24, S_SUM = 28, S_GAIN = 32 };    /* in bytes */

static void split_filter(struct hr_cpu *c)
{
    const uint32_t record = c->r[0], count = LD32(record + S_COUNT);
    const int32_t b = (int32_t)LD32(record + S_B), a = (int32_t)LD32(record + S_A), g = (int32_t)LD32(record + S_GAIN);
    uint32_t in = LD32(record + S_IN), rest = LD32(record + S_REST), side = LD32(record + S_SIDE), sum = LD32(record + S_SUM);
    uint32_t x, y = LD32(record + S_STATE), high = c->r[3], k;
    kept_for_caller(c);
    ST32(c->sp - 56u, record);                          /* the record, where the pedal's function keeps it */
    x = LD32(in);
    in += 4u;
    for (k = 0; k < count; ++k) {
        const uint64_t both = (uint64_t)((int64_t)(int32_t)y * a) + (uint64_t)((int64_t)(int32_t)x * b);
        int64_t filtered;
        int32_t s;
        uint32_t t;
        x = LD32(in);
        in += 4u;
        filtered = toward_zero((int64_t)both);
        y = (uint32_t)filtered;
        high = (uint32_t)((uint64_t)filtered >> 32);
        s = (int32_t)LD32(side);
        side += 4u;
        t = (uint32_t)toward_zero((int64_t)s * g) + y;
        ST32(sum, t);
        sum += 4u;
        ST32(rest, (uint32_t)s - (uint32_t)(((int64_t)(int32_t)t * g) >> 31));
        rest += 4u;
    }
    ST32(record + S_STATE, y);
    c->r[0] = record;                                   /* as the pedal's function leaves them */
    c->r[1] = x;
    c->r[2] = y;
    c->r[3] = high;
}
#define HR_FAST_SPLIT(x) x(filter_kernels_split_filter, split_filter)
#else
#define HR_FAST_SPLIT(x)
#endif

/* --- a change of rate with a one-pole filter behind it: resampling_kernels_resample ---
 *
 * COUNT samples out. Each is a sample V of the input, filtered: Y = V B + Y A (Q31, the sum rounded toward zero), kept in the
 * record at its end. With INTERPOLATE not 0, V is read at POSITION (16 bits of whole samples, 16 of a fraction), between the
 * sample there and the next one (their difference times the fraction, over 2^16 rounded down), and POSITION goes on by STEP
 * (it is not kept: the caller keeps its own); with 0 the input is read in its order, one sample ahead, as the pedal reads it. */
#ifdef HR_NATIVE_resampling_kernels_resample
enum { R_IN = 0, R_OUT = 4, R_COUNT = 8, R_POSITION = 12, R_STEP = 16, R_B = 20, R_A = 24, R_STATE = 28, R_INTERPOLATE = 32 };

static int64_t q31_sum(uint32_t v, int32_t b, uint32_t y, int32_t a)  /* V B + Y A, over 2^31 rounded toward zero */
{
    const uint64_t sum = (uint64_t)((int64_t)(int32_t)v * b) + (uint64_t)((int64_t)(int32_t)y * a);
    return (int64_t)(sum + ((int64_t)sum < 0 ? 0x7FFFFFFFu : 0u)) >> 31;
}

static void resample(struct hr_cpu *c)
{
    const uint32_t record = c->r[0], in = LD32(record + R_IN), count = LD32(record + R_COUNT), step = LD32(record + R_STEP);
    const uint32_t interpolate = LD32(record + R_INTERPOLATE);
    const int32_t b = (int32_t)LD32(record + R_B), a = (int32_t)LD32(record + R_A);
    uint32_t out = LD32(record + R_OUT), position = LD32(record + R_POSITION), y = LD32(record + R_STATE);
    uint32_t r1 = interpolate, r2 = y, r3 = c->r[3], k, at = in, x = 0;
    kept_for_caller(c);
    ST32(c->sp - 56u, record);                          /* the record, where the pedal's function keeps it */
    if (!interpolate) {
        x = LD32(at);
        at += 4u;
    }
    for (k = 0; k < count; ++k) {
        uint32_t v;
        int64_t filtered;
        if (interpolate) {
            const uint32_t place = position >> 14 & 0xFFFFFFFCu, first = LD32(in + place);
            const uint32_t difference = LD32(in + place + 4u) - first, fraction = position & 0xFFFFu;
            const int64_t part = ((int64_t)(int32_t)difference * (int32_t)fraction) >> 16;
            position += step;
            r1 = (uint32_t)((uint64_t)part >> 32);
            v = first + (uint32_t)part;
            filtered = q31_sum(v, b, y, a);
        } else {
            v = x;
            x = LD32(at);                               /* the next one, before this one is written */
            at += 4u;
            filtered = q31_sum(v, b, y, a);
        }
        if (k + 1u < count && (count - k) % 2u == 0u) { /* the first of a pair, as the pedal's loop goes: in r2 and r3 */
            r2 = (uint32_t)filtered;
            r3 = (uint32_t)((uint64_t)filtered >> 32);
        }
        y = (uint32_t)filtered;
        ST32(out, y);
        out += 4u;
    }
    ST32(record + R_STATE, y);
    c->r[0] = record;                                   /* as the pedal's function leaves them */
    c->r[1] = interpolate ? r1 : x;
    c->r[2] = r2;
    c->r[3] = r3;
}
#define HR_FAST_RESAMPLE(x) x(resampling_kernels_resample, resample)
#else
#define HR_FAST_RESAMPLE(x)
#endif

/* --- the reverbs' eight lines mixed, then a filter against a constant: line_mixers_line_mix ---
 *
 * For each of COUNT samples, eight lines (LINES, a line every 256 bytes) are mixed by the sums and differences of a Hadamard
 * matrix of eight, and the sample X of the stream is added to some and taken from the others; the second line's new value
 * also goes into the stream. Then the stream, in place: the change of X since the last sample plus the filter's state times A
 * (Q31, rounded toward zero) is the new state Y, and Y times a GAIN that grows by STEP each sample (over 2^16, rounded down,
 * held within 32 bits) is the sample. The last X and Y are kept in the record; the gain is not. Whole numbers that wrap, in
 * the pedal's order. */
#ifdef HR_NATIVE_line_mixers_line_mix
enum { M_LINES = 0, M_STREAM = 4, M_COUNT = 8, M_A = 12, M_LAST = 16, M_STATE = 20, M_GAIN = 24, M_STEP = 28 };

static void line_mix(struct hr_cpu *c)
{
    const uint32_t record = c->r[0], count = LD32(record + M_COUNT);
    const int32_t a = (int32_t)LD32(record + M_A);
    uint32_t lines = LD32(record + M_LINES), stream = LD32(record + M_STREAM), k;
    uint32_t last = LD32(record + M_LAST), y = LD32(record + M_STATE), gain = LD32(record + M_GAIN);
    const uint32_t step = LD32(record + M_STEP);
    uint32_t r1 = c->r[1], r2 = c->r[2], r3 = c->r[3];
    kept_for_caller(c);
    ST32(c->sp - 56u, record);                          /* the record, where the pedal's function keeps it */
    for (k = 0; k < count; ++k, lines += 4u, stream += 4u) {
        const uint32_t l0 = LD32(lines), l1 = LD32(lines + 256u), l2 = LD32(lines + 512u), l3 = LD32(lines + 768u);
        const uint32_t s01 = l0 + l1, d01 = l0 - l1, s23 = l2 + l3, d23 = l2 - l3;
        const uint32_t p0 = s01 + s23, p2 = s01 - s23, p1 = d01 + d23, p3 = d01 - d23;
        const uint32_t m0 = LD32(lines + 1024u), m1 = LD32(lines + 1280u), m2 = LD32(lines + 1536u), m3 = LD32(lines + 1792u);
        const uint32_t t01 = m0 + m1, e01 = m0 - m1, t23 = m2 + m3, e23 = m2 - m3;
        const uint32_t q0 = t01 + t23, q2 = t01 - t23, q1 = e01 + e23, q3 = e01 - e23;
        const uint32_t x = LD32(stream);
        ST32(lines, p0 + q0 + x);
        ST32(lines + 1024u, p0 - q0 - x);
        ST32(lines + 256u, p1 + q1 + x);
        ST32(lines + 1280u, p1 - q1 - x);
        ST32(stream, p1 + q1 + x);
        ST32(lines + 512u, p2 + q2 - x);
        ST32(lines + 1536u, p2 - q2 + x);
        ST32(lines + 768u, p3 + q3 + x);
        ST32(lines + 1792u, p3 - q3 - x);
    }
    stream = LD32(record + M_STREAM);
    for (k = 0; k < count; ++k, stream += 4u) {
        const uint32_t x = LD32(stream);
        const int64_t product = (int64_t)(int32_t)y * a;
        const int64_t kept = (int64_t)((uint64_t)product + (product < 0 ? 0x7FFFFFFFu : 0u)) >> 31;
        int64_t scaled;
        r1 = (uint32_t)((uint64_t)kept >> 32);
        y = (uint32_t)kept + (x - last);
        last = x;
        gain += step;
        scaled = ((int64_t)(int32_t)y * (int32_t)gain) >> 16;
        r2 = (uint32_t)scaled;
        r3 = (uint32_t)((uint64_t)scaled >> 32);
        if ((int32_t)r3 != (int32_t)r2 >> 31) {         /* beyond 32 bits: the largest of its sign (but one, below 0) */
            r2 = r3 >> 31 ? 0x80000001u : 0x7FFFFFFFu;
            r3 = 0x7FFFFFFFu;
        }
        ST32(stream, r2);
    }
    ST32(record + M_LAST, last);
    ST32(record + M_STATE, y);
    c->r[0] = 0;                                        /* as the pedal's function leaves them */
    c->r[1] = r1;
    c->r[2] = r2;
    c->r[3] = r3;
}
#define HR_FAST_MIX(x) x(line_mixers_line_mix, line_mix)
#else
#define HR_FAST_MIX(x)
#endif

/* --- first-order sections in a row, in place: filter_kernels_section_cascade ---
 *
 * SECTIONS sections, each with four words of state (STATES, 16 bytes a section: X1, Y1, X2, Y2), over COUNT samples one section
 * after the other. A section is two first-order stages with the same G: Y1 = X1 + (X - Y1) G, then X1 = X; Y2 = X2 + (Y1 - Y2)
 * G, then X2 = Y1; the sample becomes Y2. Each product Q31, rounded toward zero. */
#ifdef HR_NATIVE_filter_kernels_section_cascade
enum { C_SAMPLES = 0, C_STATES = 4, C_COUNT = 8, C_SECTIONS = 12, C_GAIN = 16 };

static void section_cascade(struct hr_cpu *c)
{
    const uint32_t record = c->r[0], samples = LD32(record + C_SAMPLES), count = LD32(record + C_COUNT);
    const uint32_t sections = LD32(record + C_SECTIONS);
    const int32_t g = (int32_t)LD32(record + C_GAIN);
    uint32_t state = LD32(record + C_STATES), r0 = record, r1 = c->r[1], r2 = c->r[2], r3 = c->r[3], s, k;
    kept_up_to(c, 15);
    for (s = 0; s < sections; ++s, state += 16u) {
        uint32_t x1 = LD32(state), y1 = LD32(state + 4u), x2 = LD32(state + 8u), y2 = LD32(state + 12u), at = samples;
        r3 = count & 1u;
        for (k = 0; k < count; ++k, at += 4u) {
            const uint32_t x = LD32(at);
            const int64_t first = (int64_t)(int32_t)(x - y1) * g;
            int64_t second, kept;
            y1 = x1 + (uint32_t)toward_zero(first);
            x1 = x;
            second = (int64_t)(int32_t)(y1 - y2) * g;
            r3 = second < 0 ? 0xFFFFFFFFu : 0u;
            kept = toward_zero(second);
            r0 = (uint32_t)kept;
            r1 = (uint32_t)((uint64_t)kept >> 32);
            y2 = x2 + r0;
            x2 = y1;
            ST32(at, y2);
        }
        r2 = 0;
        ST32(state, x1);
        ST32(state + 4u, y1);
        ST32(state + 8u, x2);
        ST32(state + 12u, y2);
    }
    c->r[0] = r0;                                       /* as the pedal's function leaves them */
    c->r[1] = r1;
    c->r[2] = r2;
    c->r[3] = r3;
}
#define HR_FAST_SECTIONS(x) x(filter_kernels_section_cascade, section_cascade)
#else
#define HR_FAST_SECTIONS(x)
#endif

/* --- a one-pole filter: rate_leaves_one_pole ---
 *
 * COUNT samples of IN filtered into OUT: Y = Y A + X B (Q31, the sum rounded toward zero), Y kept in the record. The input is
 * read one sample ahead, as the pedal reads it. */
#ifdef HR_NATIVE_rate_leaves_one_pole
enum { P_IN = 0, P_OUT = 4, P_COUNT = 8, P_B = 20, P_A = 24, P_STATE = 28 };

static void one_pole(struct hr_cpu *c)
{
    const uint32_t record = c->r[0], count = LD32(record + P_COUNT);
    const int32_t b = (int32_t)LD32(record + P_B), a = (int32_t)LD32(record + P_A);
    uint32_t in = LD32(record + P_IN), out = LD32(record + P_OUT), y = LD32(record + P_STATE), high = c->r[3], x, k;
    kept_for_caller(c);
    ST32(c->sp - 56u, record);                          /* the record, where the pedal's function keeps it */
    x = LD32(in);
    in += 4u;
    for (k = 0; k < count; ++k) {
        const uint64_t both = (uint64_t)((int64_t)(int32_t)y * a) + (uint64_t)((int64_t)(int32_t)x * b);
        int64_t filtered;
        x = LD32(in);
        in += 4u;
        filtered = toward_zero((int64_t)both);
        y = (uint32_t)filtered;
        high = (uint32_t)((uint64_t)filtered >> 32);
        ST32(out, y);
        out += 4u;
    }
    ST32(record + P_STATE, y);
    c->r[0] = record;                                   /* as the pedal's function leaves them */
    c->r[1] = x;
    c->r[2] = y;
    c->r[3] = high;
}
#define HR_FAST_ONE_POLE(x) x(rate_leaves_one_pole, one_pole)
#else
#define HR_FAST_ONE_POLE(x)
#endif

/* --- how far a ring's reader is from where it should be: rate_leaves_read_rate ---
 *
 * Of ring K of a record of rings (BASE: their sizes at + 80, the places written at + 160, the places read at + 240, 16 bits of
 * a fraction under the whole samples): the distance from the reader to the writer, a ring's size more when it is below 0, is
 * taken from TARGET and held within N times SCALE either way, divided by N (a shift for 32 and 64, as the pedal does it), and
 * taken from 2^16: the reader's step for the next N samples. Into *OUT: whether that step is not 1, or the reader stands
 * between two samples. SCALE and OUT are the two words on the caller's stack. */
#ifdef HR_NATIVE_rate_leaves_read_rate
static void read_rate(struct hr_cpu *c)
{
    const uint32_t base = c->r[0], k = c->r[1], n = c->r[2], target = c->r[3];
    const uint32_t scale = LD32(c->sp), out = LD32(c->sp + 4u);
    uint32_t written, here, distance, limit, step, between, moved;
    kept_up_to(c, 6);
    written = LD32(base + 160u + 4u * k);
    here = LD32(base + 240u + 4u * k);
    distance = (written << 16) - here;
    if ((int32_t)distance < 0)
        distance += LD32(base + 80u + 4u * k) << 16;
    limit = scale * n;
    distance = target - distance;
    step = (int32_t)distance <= (int32_t)limit ? (uint32_t)most((int32_t)distance, (int32_t)(0u - limit)) : limit;
    step = n == 32u ? SAR(step, 5) : n == 64u ? SAR(step, 6) : SDIV(step, n);
    between = (here & 0xFFFFu) != 0;
    step = 0x10000u - step;
    moved = (step != 0x10000u) | between;
    ST32(out, moved);
    c->r[0] = step;                                     /* as the pedal's function leaves them */
    c->r[1] = moved;
    c->r[2] = between;
    c->r[3] = out;
}
#define HR_FAST_READ_RATE(x) x(rate_leaves_read_rate, read_rate)
#else
#define HR_FAST_READ_RATE(x)
#endif

/* --- the block's own steps: 128 samples, four at a time ---
 *
 * block_leaves_peak: the block's peak, as the largest above 0 and the smallest below 0 made positive (the most negative number
 * counting as the largest positive one), each at least 0.
 * block_leaves_shift: the block shifted right (arithmetically) in place.
 * block_gain_shift: a block shifted right into another, and its smallest and largest sample (each at least 0 from 0).
 * ram_callbacks_convert: COUNT samples of 24 bits, every second word of the converter's frames, sign-extended and put at 31 bits
 * (times 2^7) into a block, four at a time while four are left; and the peak as above (here the most negative number counts as
 * itself). */
#ifdef HR_NATIVE_block_leaves_peak
static void leaves_peak(struct hr_cpu *c)
{
    const uint32_t at = c->r[0];
    int32_t low = 0, high = 0, top = 0, pair = 0;
    uint32_t k;
    kept_up_to(c, 9);
    for (k = 0; k < 512u; k += 16u) {
        const int32_t w0 = (int32_t)LD32(at + k), w1 = (int32_t)LD32(at + k + 4u), w2 = (int32_t)LD32(at + k + 8u), w3 = (int32_t)LD32(at + k + 12u);
        low = least(low, least(least(w0, w1), least(w2, w3)));
        pair = most(w0, w1);
        top = most(pair, most(w2, w3));
        high = most(high, top);
    }
    c->r[0] = (uint32_t)most(high, low == INT32_MIN ? INT32_MAX : -low);
    c->r[1] = (uint32_t)top;                            /* as the pedal's function leaves them */
    c->r[2] = (uint32_t)pair;
    c->r[3] = 512u;
}
#define HR_FAST_PEAK(x) x(block_leaves_peak, leaves_peak)
#else
#define HR_FAST_PEAK(x)
#endif

#ifdef HR_NATIVE_block_leaves_shift
static void leaves_shift(struct hr_cpu *c)
{
    const uint32_t at = c->r[0], by = c->r[1];
    uint32_t k;
    kept_up_to(c, 6);
    for (k = 0; k < 512u; k += 16u) {
        const uint32_t w1 = LD32(at + k + 4u), w3 = LD32(at + k + 12u), w2 = LD32(at + k + 8u);
        ST32(at + k, SAR(LD32(at + k), by));
        ST32(at + k + 4u, SAR(w1, by));
        ST32(at + k + 8u, SAR(w2, by));
        ST32(at + k + 12u, SAR(w3, by));
    }
    c->r[2] = 512u;                                     /* as the pedal's function leaves them */
    c->r[3] = at + 496u;
}
#define HR_FAST_SHIFT(x) x(block_leaves_shift, leaves_shift)
#else
#define HR_FAST_SHIFT(x)
#endif

#ifdef HR_NATIVE_block_gain_shift
static void gain_shift(struct hr_cpu *c)
{
    const uint32_t to = c->r[0], from = c->r[1], by = c->r[2];
    int32_t low = 0, high = 0, top = 0;
    uint32_t k;
    kept_up_to(c, 12);
    for (k = 0; k < 512u; k += 16u) {
        const int32_t w0 = (int32_t)SAR(LD32(from + k), by), w1 = (int32_t)SAR(LD32(from + k + 4u), by);
        const int32_t w3 = (int32_t)SAR(LD32(from + k + 12u), by), w2 = (int32_t)SAR(LD32(from + k + 8u), by);
        ST32(to + k, (uint32_t)w0);
        ST32(to + k + 4u, (uint32_t)w1);
        ST32(to + k + 8u, (uint32_t)w2);
        ST32(to + k + 12u, (uint32_t)w3);
        low = least(low, least(least(w0, w1), least(w2, w3)));
        top = most(most(w0, w1), most(w2, w3));
        high = most(high, top);
    }
    c->r[0] = (uint32_t)low;                            /* the smallest and the largest, and as the pedal's function leaves them */
    c->r[1] = (uint32_t)high;
    c->r[3] = (uint32_t)top;
}
#define HR_FAST_GAIN_SHIFT(x) x(block_gain_shift, gain_shift)
#else
#define HR_FAST_GAIN_SHIFT(x)
#endif

#ifdef HR_NATIVE_ram_callbacks_convert
static int32_t from_converter(uint32_t word)            /* 24 bits, sign-extended, at 31 */
{
    return (int32_t)SAR(word << 8, 1);
}

static void convert(struct hr_cpu *c)
{
    const uint32_t to = c->r[0], count = c->r[2];
    uint32_t from = c->r[1], i = 0, r3 = c->r[3];
    int32_t low = 0, high = 0;
    kept_up_to(c, 12);
    while ((int32_t)(i + 4u) <= (int32_t)count) {
        const uint32_t a3 = LD32(from + 24u), a2 = LD32(from + 16u), a1 = LD32(from + 8u), a0 = LD32(from);
        const int32_t v0 = from_converter(a0), v1 = from_converter(a1), v2 = from_converter(a2), v3 = from_converter(a3);
        from += 32u;
        ST32(to + 4u * i, (uint32_t)v0);
        ST32(to + 4u * i + 4u, (uint32_t)v1);
        ST32(to + 4u * i + 8u, (uint32_t)v2);
        ST32(to + 4u * i + 12u, (uint32_t)v3);
        low = least(low, least(least(v0, v1), least(v2, v3)));
        r3 = (uint32_t)most(most(v0, v1), most(v2, v3));
        high = most(high, (int32_t)r3);
        i += 4u;
    }
    while ((int32_t)i < (int32_t)count) {
        const int32_t v = from_converter(LD32(from));
        from += 8u;
        ST32(to + 4u * i, (uint32_t)v);
        low = least(low, v);
        high = most(high, v);
        r3 = (uint32_t)v;
        ++i;
    }
    c->r[0] = (uint32_t)most(high, (int32_t)(0u - (uint32_t)low));
    c->r[1] = from;                                     /* as the pedal's function leaves them */
    c->r[3] = r3;
}
#define HR_FAST_CONVERT(x) x(ram_callbacks_convert, convert)
#else
#define HR_FAST_CONVERT(x)
#endif

/* --- a copy of words, four at a time while four are left: dsp_stage_copy (COUNT words from FROM to TO) --- */
#ifdef HR_NATIVE_dsp_stage_copy
static void stage_copy(struct hr_cpu *c)
{
    uint32_t to = c->r[0], from = c->r[1], r[4], k, j;
    const uint32_t count = c->r[2];
    for (j = 0; j < 4; ++j)
        r[j] = c->r[j];
    kept_these(c, 0x1F0u, 0);                           /* r4 to r8, and no return: the pedal's function calls nothing */
    for (k = count >> 2; k; --k) {
        for (j = 0; j < 4; ++j, from += 4u)
            r[j] = LD32(from);
        for (j = 0; j < 4; ++j, to += 4u)
            ST32(to, r[j]);
    }
    for (k = count & 3u; k; --k, from += 4u, to += 4u) {
        r[0] = LD32(from);
        ST32(to, r[0]);
    }
    for (j = 0; j < 4; ++j)                             /* as the pedal's function leaves them */
        c->r[j] = r[j];
}
#define HR_FAST_STAGE_COPY(x) x(dsp_stage_copy, stage_copy)
#else
#define HR_FAST_STAGE_COPY(x)
#endif

/* --- a block's gain, two samples at a time ---
 *
 * block_gain_ramp: each sample of FROM, shifted right by SHIFT (the word on the caller's stack), times a gain that grows by STEP
 * before each sample from START, over 2^23, into TO; the smallest and the largest that came out (each from 0).
 * block_gain_scale: each sample of FROM, shifted right by SHIFT, times GAIN over 2^16, into TO; the smallest and the largest.
 * block_gain_clip: each sample held within 24 bits; how many were not.
 * pattern_removal_peak: the block's peak, the largest above 0 and the smallest below 0 made positive, each from 0. */
#ifdef HR_NATIVE_block_gain_ramp
static void gain_ramp(struct hr_cpu *c)
{
    const uint32_t to = c->r[0], from = c->r[1], step = c->r[3], by = LD32(c->sp);
    uint32_t gain = c->r[2], k;
    int32_t low = 0, high = 0;
    kept_these(c, 0xDFF0u, 1);                          /* r4 to r12, r14, r15, the return */
    for (k = 0; k < 512u; k += 8u) {
        const uint32_t w0 = SAR(LD32(from + k), by), w1 = LD32(from + k + 4u);
        const int32_t first = (int32_t)(uint32_t)((uint64_t)((int64_t)(int32_t)w0 * (int32_t)(step + gain)) >> 23);
        int32_t second;
        ST32(to + k, (uint32_t)first);
        gain += 2u * step;
        second = (int32_t)(uint32_t)((uint64_t)((int64_t)(int32_t)SAR(w1, by) * (int32_t)gain) >> 23);
        ST32(to + k + 4u, (uint32_t)second);
        low = least(least(low, first), second);
        high = most(most(high, first), second);
    }
    c->r[0] = (uint32_t)low;
    c->r[1] = (uint32_t)high;
    c->r[2] = gain;                                     /* as the pedal's function leaves it */
}
#define HR_FAST_GAIN_RAMP(x) x(block_gain_ramp, gain_ramp)
#else
#define HR_FAST_GAIN_RAMP(x)
#endif

#ifdef HR_NATIVE_block_gain_scale
static void gain_scale(struct hr_cpu *c)
{
    const uint32_t to = c->r[0], from = c->r[1], by = c->r[3];
    const int32_t gain = (int32_t)c->r[2];
    uint32_t k;
    int32_t low = 0, high = 0;
    kept_these(c, 0xDFF0u, 1);                          /* r4 to r12, r14, r15, the return */
    for (k = 0; k < 512u; k += 8u) {
        const uint32_t w0 = SAR(LD32(from + k), by), w1 = LD32(from + k + 4u);
        const int32_t first = (int32_t)(uint32_t)((uint64_t)((int64_t)(int32_t)w0 * gain) >> 16);
        int32_t second;
        ST32(to + k, (uint32_t)first);
        second = (int32_t)(uint32_t)((uint64_t)((int64_t)(int32_t)SAR(w1, by) * gain) >> 16);
        ST32(to + k + 4u, (uint32_t)second);
        low = least(low, least(first, second));
        high = most(high, most(first, second));
    }
    c->r[0] = (uint32_t)low;
    c->r[1] = (uint32_t)high;
    c->r[2] = 512u;                                     /* as the pedal's function leaves it */
}
#define HR_FAST_GAIN_SCALE(x) x(block_gain_scale, gain_scale)
#else
#define HR_FAST_GAIN_SCALE(x)
#endif

#ifdef HR_NATIVE_block_gain_clip
static void gain_clip(struct hr_cpu *c)
{
    const uint32_t at = c->r[0];
    uint32_t k, clipped = 0;
    kept_up_to(c, 7);
    for (k = 0; k < 128u; ++k) {
        const int32_t v = (int32_t)LD32(at + 4u * k);
        if (v >= 0x800000 || v < -0x800000) {
            ST32(at + 4u * k, v >= 0x800000 ? 0x7FFFFFu : 0xFF800000u);
            ++clipped;
        }
    }
    c->r[0] = clipped;
    c->r[1] = clipped;                                  /* as the pedal's function leaves them */
    c->r[2] = 128u;
    c->r[3] = 0x7FFFFFu;
}
#define HR_FAST_GAIN_CLIP(x) x(block_gain_clip, gain_clip)
#else
#define HR_FAST_GAIN_CLIP(x)
#endif

#ifdef HR_NATIVE_pattern_removal_peak
static void removal_peak(struct hr_cpu *c)
{
    const uint32_t at = c->r[0];
    int32_t low = 0, high = 0;
    uint32_t k;
    kept_up_to(c, 7);
    for (k = 0; k < 512u; k += 16u) {
        const int32_t w0 = (int32_t)LD32(at + k), w1 = (int32_t)LD32(at + k + 4u), w2 = (int32_t)LD32(at + k + 8u), w3 = (int32_t)LD32(at + k + 12u);
        low = least(least(least(least(low, w0), w1), w2), w3);
        high = most(most(most(most(high, w0), w1), w2), w3);
    }
    c->r[0] = (uint32_t)most(high, (int32_t)(0u - (uint32_t)low));
    c->r[1] = 512u;                                     /* as the pedal's function leaves them */
    c->r[2] = (uint32_t)low;
    c->r[3] = (uint32_t)high;
}
#define HR_FAST_REMOVAL_PEAK(x) x(pattern_removal_peak, removal_peak)
#else
#define HR_FAST_REMOVAL_PEAK(x)
#endif

/* --- what the sound task lets a listener have: audio_task_tap ---
 *
 * When WHICH is the tap the state asks for (a byte of the state at 25), up to 128 samples of FROM go into the tap's buffer (at
 * 456 of the state: where it is, how far it is filled, its end), as many as there is room for, and the filling goes on. */
#ifdef HR_NATIVE_audio_task_tap
static void task_tap(struct hr_cpu *c)
{
    const uint32_t which = c->r[0], from = c->r[1], state = HR_PEDAL_STATE;
    uint32_t buffer, end, filled, room, k;
    kept_up_to(c, 6);
    c->r[2] = state;
    c->r[3] = LD8U(state + 25u);
    if (c->r[3] != which)
        return;
    buffer = LD32(state + 456u);
    end = LD32(state + 464u);
    filled = LD32(state + 460u);
    c->r[0] = filled;
    c->r[3] = buffer;
    if (!buffer || end <= filled)
        return;
    room = end - filled < 128u ? end - filled : 128u;
    for (k = 0; k < room; ++k)
        ST32(buffer + 4u * filled + 4u * k, LD32(from + 4u * k));
    c->r[0] = filled + room;
    c->r[3] = buffer + 4u * filled;
    ST32(state + 460u, filled + room);
}
#define HR_FAST_TAP(x) x(audio_task_tap, task_tap)
#else
#define HR_FAST_TAP(x)
#endif

/* --- the effects' change of rate by two: effect_resampling_down4, _up4, _down5, _up5 ---
 *
 * A symmetric half-band filter of N pairs of taps (Q31): BAND[j] for the two samples 2j + 1 away from the middle, four pairs
 * in the "4" functions, five in the "5" ones. Down: each output is the middle input (times one half) and its neighbours, two
 * inputs for each output, four outputs a turn; the sum over 2^31. Up: each input goes out as it is, and before it the point
 * half way to the one before, from the 2N around it, four inputs a turn; the sum over 2^30. Both rounded down and held within
 * 31 bits (the largest of its sign; below 0 one more than the most negative). The pedal reads and writes in a fixed order,
 * the outputs mixed with the reads: kept here, for an output that lies over its input. COUNT (outputs down, inputs up) is a
 * multiple of four and not 0: the pedal's loop ends only on it. */
#if defined(HR_NATIVE_effect_resampling_down4) || defined(HR_NATIVE_effect_resampling_up4) || \
    defined(HR_NATIVE_effect_resampling_down5) || defined(HR_NATIVE_effect_resampling_up5) || defined(HR_NATIVE_upsampler_upsample)
static const int32_t BAND4[4] = { 665320397, -177530276, 65670763, -20310474 };
static const int32_t BAND5[5] = { 670538396, -191090179, 82421978, -34042030, 11421924 };

/* The 2N taps over the samples T[0] to T[2N - 1], times BAND[N - 1] ... BAND[0], BAND[0] ... BAND[N - 1], as 64 bits that wrap. */
static uint64_t band_sum(const uint32_t *t, const int32_t *band, unsigned n)
{
    uint64_t sum = 0;
    unsigned k;
    for (k = 0; k < 2u * n; ++k)
        sum += (uint64_t)((int64_t)(int32_t)t[k] * band[k < n ? n - 1u - k : k - n]);
    return sum;
}

static uint64_t times_half(uint32_t middle)
{
    return (uint64_t)((int64_t)(int32_t)middle * 0x40000000);
}

/* Down: the turn's four middles are MIDDLE bytes back and 8, 16, 24 bytes on from there; the taps of the first two from FIRST
 * bytes back, of the last two 16 bytes on. */
static void down_by_two(struct hr_cpu *c, const int32_t *band, unsigned n)
{
    const uint32_t end = c->r[1] + (c->r[2] << 2), first = 16u * n - 8u, middle = 8u * n - 4u;
    uint32_t from = c->r[0], to = c->r[1], centre[4], t[11], k, value, high, r0 = 0, r1 = 0, r3 = 0;
    kept_for_caller(c);
    ST32(c->sp - 56u, end);                             /* the end, where the pedal's function keeps it */
    centre[0] = LD32(from - middle);
    centre[1] = LD32(from - middle + 8u);
    do {
        uint64_t one, two;
        for (k = 0; k <= 2u * n; ++k)
            t[k] = LD32(from - first + 8u * k);
        one = band_sum(t, band, n) + times_half(centre[0]);
        two = band_sum(t + 1, band, n) + times_half(centre[1]);
        centre[2] = LD32(from - middle + 16u);
        held(one, 31, &value, &high);
        ST32(to, value);
        centre[3] = LD32(from - middle + 24u);
        held(two, 31, &value, &high);
        ST32(to + 4u, value);
        for (k = 0; k <= 2u * n; ++k)
            t[k] = LD32(from - first + 16u + 8u * k);
        one = band_sum(t, band, n) + times_half(centre[2]);
        two = band_sum(t + 1, band, n) + times_half(centre[3]);
        centre[0] = LD32(from - middle + 32u);
        held(one, 31, &value, &r1);
        ST32(to + 8u, value);
        centre[1] = LD32(from - middle + 40u);
        r0 = held(two, 31, &value, &r3) ? value : (uint32_t)((int32_t)value >> 31);
        ST32(to + 12u, value);
        from += 32u;
        to += 16u;
    } while (to != end);
    c->r[0] = r0;                                       /* as the pedal's function leaves them */
    c->r[1] = r1;
    c->r[2] = end;
    c->r[3] = r3;
}

/* Up: T[k] is the sample BACK - 4k bytes back; the inputs that go out as they are, T[N] and T[N + 1], are written as soon as
 * the one behind each is read, as the pedal writes them. */
static void up_by_two(struct hr_cpu *c, const int32_t *band, unsigned n)
{
    const uint32_t end = c->r[0] + (c->r[2] << 2), back = 8u * n - 4u;
    uint32_t from = c->r[0], to = c->r[1], t[11], k, value, high, r0 = 0, r1 = 0, r3 = 0;
    kept_for_caller(c);
    ST32(c->sp - 56u, end);                             /* the end, where the pedal's function keeps it */
    t[0] = LD32(from - back);
    t[1] = LD32(from - back + 4u);
    do {
        uint64_t one, two;
        unsigned half;
        for (half = 0; half < 2; ++half) {              /* the turn's first four outputs, then its last four */
            const uint32_t at = from - back + 8u * half, out = to + 16u * half;
            for (k = 2; k <= 2u * n; ++k) {
                t[k] = LD32(at + 4u * k);
                if (k == n + 1u)
                    ST32(out + 4u, t[n]);
                else if (k == n + 2u)
                    ST32(out + 12u, t[n + 1u]);
            }
            one = band_sum(t, band, n);
            two = band_sum(t + 1, band, n);
            t[0] = LD32(at + 8u);                       /* the next half's first two, read again where the pedal reads them */
            held(one, 30, &value, half ? &r1 : &high);
            ST32(out, value);
            t[1] = LD32(at + 12u);
            r0 = held(two, 30, &value, half ? &r3 : &high) ? value : (uint32_t)((int32_t)value >> 31);
            ST32(out + 8u, value);
        }
        from += 16u;
        to += 32u;
    } while (from != end);
    c->r[0] = r0;                                       /* as the pedal's function leaves them */
    c->r[1] = r1;
    c->r[2] = end;
    c->r[3] = r3;
}
#endif

#ifdef HR_NATIVE_effect_resampling_down4
static void down4(struct hr_cpu *c) { down_by_two(c, BAND4, 4); }
#define HR_FAST_DOWN4(x) x(effect_resampling_down4, down4)
#else
#define HR_FAST_DOWN4(x)
#endif
#ifdef HR_NATIVE_effect_resampling_up4
static void up4(struct hr_cpu *c) { up_by_two(c, BAND4, 4); }
#define HR_FAST_UP4(x) x(effect_resampling_up4, up4)
#else
#define HR_FAST_UP4(x)
#endif
#ifdef HR_NATIVE_effect_resampling_down5
static void down5(struct hr_cpu *c) { down_by_two(c, BAND5, 5); }
#define HR_FAST_DOWN5(x) x(effect_resampling_down5, down5)
#else
#define HR_FAST_DOWN5(x)
#endif
#ifdef HR_NATIVE_effect_resampling_up5
static void up5(struct hr_cpu *c) { up_by_two(c, BAND5, 5); }
#define HR_FAST_UP5(x) x(effect_resampling_up5, up5)
#else
#define HR_FAST_UP5(x)
#endif

/* --- pieces that call other functions of the application ---
 *
 * A call is made as the pedal makes it: with the caller's registers as they stand there (the callee keeps r4 on, the return
 * among them, on the stack), at the stack's place there, and with the address it returns to in this build (the table's
 * HR_PEDAL_BACK_*), so that the pedal's stack holds the same words afterwards. What the callee leaves in its registers is
 * what the pedal's function goes on with.
 *
 * pattern_removal_removal: from a block's peak a shift (8 below 2^20, none from 2^24, else 12 to 18 as the peak grows); each of
 * the 128 estimates of a pattern (in the state, at 9752) goes that fraction of the way to its sample, within 2^22 either way,
 * and the sample becomes itself less its estimate, held within 31 bits; a count of the blocks done with a shift of 8, or of
 * another, goes up by one.
 * block_gain_gain: the block through its gain (a ramp from G0 to G1, a scale by G1, or a shift when G1 is unity), held within
 * 24 bits when it went beyond (the count of such blocks in the state, at 4148, goes up by the samples held), and the state's
 * largest peak (at 4104) raised to this block's.
 * rate_leaves_ring_write: COUNT samples into ring K of a record of rings (the ring at + 4K, its size at + 80, where it is written
 * at + 160), in as many copies as the ring's end makes; a copy that begins the ring also puts its first sample behind the end. */
#ifdef HR_NATIVE_pattern_removal_removal
static void removal(struct hr_cpu *c)
{
    const uint32_t at = c->r[0], state = HR_PEDAL_STATE;
    struct hr_cpu own = *c;
    uint32_t peak, shift, round, k, r0 = c->r[0], r2 = c->r[2], r3 = c->r[3];
    kept_for_caller(c);
    own.r[4] = at;
    own.sp = c->sp - 52u;
    own.rets = HR_PEDAL_BACK_pattern_removal_removal_pattern_removal_peak;
    f_pattern_removal_peak(&own);
    peak = own.r[0];
    if (peak < 1048576u)
        shift = 8u;
    else if (peak >> 24)
        shift = 0;
    else {
        shift = 2u * (11u - (uint32_t)__builtin_clz(peak)) + 12u;
        if ((int32_t)shift >= 18)
            shift = 18u;
    }
    round = (int32_t)shift <= 8 ? 0u : SHL(1u, shift - 1u);
    for (k = 0; k < 128u; ++k) {
        const uint32_t slot = state + 9752u + 4u * k;
        uint32_t p = LD32(slot);
        int64_t d, over;
        if (shift) {
            const uint32_t moved = SAR(round - p + LD32(at + 4u * k), shift) + p;
            p = (int32_t)moved <= 4194304 ? (uint32_t)most((int32_t)moved, -4194304) : 0x400000u;
            ST32(slot, p);
        }
        d = (int64_t)(int32_t)LD32(at + 4u * k) - (int64_t)(int32_t)p;
        over = d - 0x7FFFFFFF;
        if (over > 0) {                                 /* as the pedal's compares leave its registers */
            r0 = 0xFFFFFFFFu;
            r3 = (uint32_t)((uint64_t)over >> 32) | (uint32_t)over;
            r2 = 0x7FFFFFFFu;
        } else {
            const int64_t under = d + 0x7FFFFFFF;
            r0 = (uint32_t)under | (uint32_t)((uint64_t)under >> 32);
            r3 = under >= 0 ? 0xFFFFFFFFu : 0u;
            r2 = under > 0 ? (uint32_t)d : 0x80000001u;
        }
        ST32(at + 4u * k, r2);
    }
    c->r[1] = shift;
    if (shift) {
        const uint32_t count = state + (shift == 8u ? 10264u : 10268u);
        c->r[1] = LD32(count);
        r0 = c->r[1] + 1u;
        ST32(count, r0);
    }
    c->r[0] = r0;                                       /* as the pedal's function leaves them */
    c->r[2] = r2;
    c->r[3] = r3;
}
#define HR_FAST_REMOVAL(x) x(pattern_removal_removal, removal)
#else
#define HR_FAST_REMOVAL(x)
#endif

#ifdef HR_NATIVE_block_gain_gain
static void gain_gain(struct hr_cpu *c)
{
    const uint32_t to = c->r[0], g0 = c->r[2], g1 = c->r[3], by = LD32(c->sp), state = HR_PEDAL_STATE, sp = c->sp - 28u;
    struct hr_cpu own = *c;
    int32_t low, high;
    uint32_t kept, peak;
    kept_these(c, 0x1F0u, 1);                           /* r4 to r8, the return */
    own.r[4] = to;
    own.r[5] = by;
    own.sp = sp;
    if (g1 != g0) {                                     /* a ramp: its shift on the stack */
        ST32(sp, by);
        own.r[2] = g0 << 7;
        own.r[3] = g1 - g0;
        own.rets = HR_PEDAL_BACK_block_gain_gain_block_gain_ramp;
        f_block_gain_ramp(&own);
    } else if (g1 != 65536u) {
        own.r[2] = g1;
        own.r[3] = by;
        own.rets = HR_PEDAL_BACK_block_gain_gain_block_gain_scale;
        f_block_gain_scale(&own);
    } else {
        own.r[2] = by;
        own.rets = HR_PEDAL_BACK_block_gain_gain_block_gain_shift;
        f_block_gain_shift(&own);
    }
    low = (int32_t)own.r[0];
    high = (int32_t)own.r[1];
    if (low < -8388608 || high >= 8388608) {
        own.r[0] = to;
        own.r[5] = 0xFF800000u;
        own.r[6] = (uint32_t)low;
        own.r[7] = (uint32_t)high;
        own.r[8] = state;
        own.sp = sp;
        own.rets = HR_PEDAL_BACK_block_gain_gain_block_gain_clip;
        f_block_gain_clip(&own);
        ST32(state + 4148u, LD32(state + 4148u) + own.r[0]);
        low = most(low, -8388608);
        high = least(high, 8388607);
    }
    kept = LD32(state + 4104u);
    peak = (uint32_t)most(high, (int32_t)(0u - (uint32_t)low));
    if (peak > kept)
        ST32(state + 4104u, peak);
    c->r[0] = peak;                                     /* the peak, and as the pedal's function leaves the others */
    c->r[1] = 1026u;
    c->r[2] = kept;
    c->r[3] = own.r[3];
}
#define HR_FAST_GAIN(x) x(block_gain_gain, gain_gain)
#else
#define HR_FAST_GAIN(x)
#endif

#ifdef HR_NATIVE_rate_leaves_ring_write
static void ring_write(struct hr_cpu *c)
{
    const uint32_t record = c->r[0] + (c->r[1] << 2), ring = LD32(record);
    uint32_t place = LD32(record + 160u), left = c->r[3], from = c->r[2], size, n;
    struct hr_cpu own = *c;
    kept_these(c, 0x7F0u, 1);                           /* r4 to r10, the return */
    c->r[0] = c->r[1] << 2;                             /* as the pedal's function leaves it when there is nothing to write */
    if (left) {
        size = LD32(record + 80u);
        do {
            n = size - place < left ? size - place : left;
            own.r[0] = ring + (place << 2);
            own.r[1] = from;
            own.r[2] = n;
            own.r[4] = place;
            own.r[5] = left;
            own.r[6] = from;
            own.r[7] = n;
            own.r[8] = record;
            own.r[9] = ring;
            own.r[10] = size;
            own.sp = c->sp - 32u;
            own.rets = HR_PEDAL_BACK_rate_leaves_ring_write_dsp_stage_copy;
            f_dsp_stage_copy(&own);
            if (!place)
                ST32(ring + (size << 2), LD32(from));
            place = place + n == size ? 0u : place + n;
            left -= n;
            from += n << 2;
        } while (left);
        c->r[0] = n << 2;                               /* as the pedal's function leaves it, the others as the copy left them */
        c->r[1] = own.r[1];
        c->r[2] = own.r[2];
        c->r[3] = own.r[3];
    }
    ST32(record + 160u, place);
}
#define HR_FAST_RING_WRITE(x) x(rate_leaves_ring_write, ring_write)
#else
#define HR_FAST_RING_WRITE(x)
#endif

/* --- the block shifted left: block_shift_shift_left ---
 *
 * Each of the 128 samples shifted left by SHIFT as 64 bits, held within 31 bits (the largest of its sign; below 0 one more
 * than the most negative); how many were held. The pedal's function keeps thirteen words on its stack as it goes, four
 * samples at a time: what it leaves there is the last four's (the shift, 0, the block, whether each was held below or above,
 * the count before them, their place). */
#ifdef HR_NATIVE_block_shift_shift_left
static void shift_left(struct hr_cpu *c)
{
    const uint32_t at = c->r[0], by = c->r[1], frame = c->sp - 104u;
    uint32_t k, j, count = 0, before = 0, over[4] = { 0 }, under[4] = { 0 };
    kept_for_caller(c);
    for (k = 0; k < 512u; k += 16u) {
        int64_t x[4];
        for (j = 4; j-- > 0;)                           /* read from the fourth to the first, as the pedal reads them */
            x[j] = (int64_t)SHL64((uint64_t)(int64_t)(int32_t)LD32(at + k + 4u * j), by);
        before = count;
        for (j = 0; j < 4; ++j) {
            over[j] = x[j] > 0x7FFFFFFF;
            under[j] = x[j] < -0x7FFFFFFF;
            ST32(at + k + 4u * j, over[j] ? 0x7FFFFFFFu : under[j] ? 0x80000001u : (uint32_t)x[j]);
            count += over[j] + under[j];
        }
    }
    ST32(frame, by);                                    /* the words the pedal's function leaves on its stack */
    ST32(frame + 4u, 0);
    ST32(frame + 8u, at);
    ST32(frame + 12u, under[1]);
    ST32(frame + 16u, under[2]);
    ST32(frame + 20u, under[3]);
    ST32(frame + 24u, over[0]);
    ST32(frame + 28u, over[1]);
    ST32(frame + 32u, over[2]);
    ST32(frame + 36u, over[3]);
    ST32(frame + 40u, before);
    ST32(frame + 44u, 496u);
    ST32(frame + 48u, under[0]);
    c->r[0] = count;                                    /* the count, and as the pedal's function leaves the others */
    c->r[1] = 512u;
    c->r[2] = 0x7FFFFFFFu;
    c->r[3] = 0x80000001u;
}
#define HR_FAST_SHIFT_LEFT(x) x(block_shift_shift_left, shift_left)
#else
#define HR_FAST_SHIFT_LEFT(x)
#endif

/* --- two streams mixed into the first: dsp_stage_mix ---
 *
 * The first stream (A) becomes A times GA plus B times GB, over 2^15, held within 31 bits: COUNT samples with the second stream
 * B, then COUNT2 more of A, on from there, with B2. Four at a time while four are left, two by two. */
#ifdef HR_NATIVE_dsp_stage_mix
static uint64_t mixed(uint32_t a, int32_t ga, uint32_t b, int32_t gb)
{
    return (uint64_t)((int64_t)(int32_t)a * ga) + (uint64_t)((int64_t)(int32_t)b * gb);
}

static void stage_mix(struct hr_cpu *c)
{
    const uint32_t record = c->r[0];
    const int32_t ga = (int32_t)LD32(record + 20u), gb = (int32_t)LD32(record + 24u);
    uint32_t a = LD32(record), b = LD32(record + 4u), count = LD32(record + 8u), r[4], pass, k, half;
    for (k = 0; k < 4; ++k)
        r[k] = c->r[k];
    kept_these(c, 0xFFF0u, 0);                          /* r4 to r15, and no return: the pedal's function calls nothing */
    for (pass = 0; pass < 2; ++pass) {
        if (pass) {
            b = LD32(record + 12u);
            count = LD32(record + 16u);
        }
        for (k = count >> 2; k; --k)
            for (half = 0; half < 2; ++half, a += 8u, b += 8u) {
                const uint32_t a0 = LD32(a), b0 = LD32(b), a1 = LD32(a + 4u), b1 = LD32(b + 4u);
                held(mixed(a0, ga, b0, gb), 15, &r[0], &r[1]);
                ST32(a, r[0]);
                held(mixed(a1, ga, b1, gb), 15, &r[2], &r[3]);
                ST32(a + 4u, r[2]);
            }
        for (k = count & 3u; k; --k, a += 4u, b += 4u) {
            const uint32_t a0 = LD32(a), b0 = LD32(b);
            held(mixed(a0, ga, b0, gb), 15, &r[0], &r[1]);
            ST32(a, r[0]);
        }
    }
    for (k = 0; k < 4; ++k)                             /* as the pedal's function leaves them */
        c->r[k] = r[k];
}
#define HR_FAST_STAGE_MIX(x) x(dsp_stage_mix, stage_mix)
#else
#define HR_FAST_STAGE_MIX(x)
#endif

/* --- a biquad that carries its remainder: biquad_residual ---
 *
 * COUNT samples in place, through B0, B1, B2 over the last three inputs and A1, A2 over the last two outputs (Q28, as the
 * record has them: B0, B1, B2, A1, A2, then the state: the newest input, the one before, the newest output, the one before,
 * and the remainder). Each sum begins with the 28 low bits that the last one left below its result; the result is the sum over
 * 2^28, held within 31 bits. The pedal's loop goes four at a time and swaps its registers between samples; the state's order
 * is the same after every sample. */
#ifdef HR_NATIVE_biquad_residual
static void biquad_rest(struct hr_cpu *c)
{
    const uint32_t record = c->r[2], count = c->r[1];
    const int32_t b0 = (int32_t)LD32(record), b1 = (int32_t)LD32(record + 4u), b2 = (int32_t)LD32(record + 8u);
    const int32_t a1 = (int32_t)LD32(record + 12u), a2 = (int32_t)LD32(record + 16u);
    uint32_t at = c->r[0], x1 = LD32(record + 20u), x2 = LD32(record + 24u), y1 = LD32(record + 28u), y2 = LD32(record + 32u);
    uint32_t rest = LD32(record + 36u), r0 = c->r[0], r1 = 0, r3 = c->r[3], k;
    kept_for_caller(c);
    ST32(c->sp - 56u, record);                          /* the record, where the pedal's function keeps it */
    for (k = 0; k < count; ++k, at += 4u) {
        const uint32_t x = LD32(at);
        const uint64_t sum = (uint64_t)rest + (uint64_t)((int64_t)(int32_t)x2 * b2) + (uint64_t)((int64_t)(int32_t)x1 * b1)
                           + (uint64_t)((int64_t)(int32_t)y1 * a1) + (uint64_t)((int64_t)(int32_t)y2 * a2) + (uint64_t)((int64_t)(int32_t)x * b0);
        const int64_t y = (int64_t)sum >> 28;
        rest = (uint32_t)sum & 0x0FFFFFFFu;
        r0 = (uint32_t)y;
        r1 = (uint32_t)((uint64_t)y >> 32);
        r3 = (uint32_t)((int32_t)r0 >> 31);
        if (r1 != r3) {                                 /* beyond 31 bits */
            r0 = r1 >> 31 ? 0x80000001u : 0x7FFFFFFFu;
            r3 = 0x7FFFFFFFu;
        }
        ST32(at, r0);
        x2 = x1;
        x1 = x;
        y2 = y1;
        y1 = r0;
    }
    ST32(record + 20u, x1);
    ST32(record + 24u, x2);
    ST32(record + 28u, y1);
    ST32(record + 32u, y2);
    ST32(record + 36u, rest);
    c->r[0] = r0;                                       /* as the pedal's function leaves them */
    c->r[1] = count >= 2u ? r1 : 0u;                    /* after a first odd sample the pedal's loop puts COUNT & 2 there */
    c->r[2] = record;
    c->r[3] = r3;
}
#define HR_FAST_BIQUAD(x) x(biquad_residual, biquad_rest)
#else
#define HR_FAST_BIQUAD(x)
#endif

/* --- the input's high-pass: switched_high_pass_cascade ---
 *
 * Two second-order stages in a row over COUNT samples in place (eight at a time: a count that is not a multiple of eight leaves
 * the rest as it is). Each output is the second difference of the stage's input plus the last two outputs times C1 and C2,
 * the sum carrying the low bits that the last one left (the sum is shifted left by two and its upper word taken; its lower
 * word, shifted back, begins the next). The first stage's input is the sample times G, its upper word; the second's is the
 * first's output, and what it writes is held within 30 bits and doubled. The record: C1, C2, G, then the first stage's last
 * input, last first difference, last two outputs and low bits (12 to 28); at 32 and 36 the second's C1 and C2, at 44 to 60 its
 * state. Each stage reads one sample ahead, as the pedal reads it. */
#ifdef HR_NATIVE_switched_high_pass_cascade
static void high_pass_stages(struct hr_cpu *c)
{
    const uint32_t at = c->r[0], count = c->r[1] >> 3 << 3, record = c->r[2];
    uint32_t stage, k, rest = 0, high = 0, last = 0;
    kept_for_caller(c);
    ST32(c->sp - 64u, record);                          /* the three words the pedal's function keeps on its stack */
    ST32(c->sp - 60u, c->r[1]);
    ST32(c->sp - 56u, at);
    for (stage = 0; stage < 2; ++stage) {
        const uint32_t s = record + 32u * stage, state = s + 12u;
        const int32_t c1 = (int32_t)LD32(s), c2 = (int32_t)LD32(s + 4u), g = stage ? 0 : (int32_t)LD32(s + 8u);
        uint32_t before = LD32(state), change = LD32(state + 4u), y1 = LD32(state + 8u), y2 = LD32(state + 12u), x = LD32(at);
        rest = LD32(state + 16u);
        for (k = 0; k < count; ++k) {
            const uint32_t in = stage ? x : (uint32_t)((uint64_t)((int64_t)(int32_t)x * g) >> 32), first = in - before;
            uint64_t sum = (uint64_t)(rest >> 2) + (uint64_t)((int64_t)(int32_t)y1 * c1) + (uint64_t)((int64_t)(int32_t)y2 * c2);
            const uint32_t next = LD32(at + 4u * k + 4u);
            uint32_t y;
            sum <<= 2;
            y = first - change + (uint32_t)(sum >> 32);
            rest = (uint32_t)sum;
            high = (uint32_t)(sum >> 32);
            ST32(at + 4u * k, stage ? (uint32_t)most(least((int32_t)y, 0x3FFFFFFF), -0x3FFFFFFF) << 1 : y);
            before = in;
            change = first;
            y2 = y1;
            y1 = y;
            x = next;
        }
        ST32(state, before);
        ST32(state + 4u, change);
        ST32(state + 8u, y1);
        ST32(state + 12u, y2);
        ST32(state + 16u, rest);
        last = before;
    }
    c->r[0] = rest;                                     /* as the pedal's function leaves them */
    c->r[1] = high;
    c->r[2] = record;
    c->r[3] = last;
}
#define HR_FAST_HIGH_PASS(x) x(switched_high_pass_cascade, high_pass_stages)
#else
#define HR_FAST_HIGH_PASS(x)
#endif

/* --- the limiter's look-ahead: dsp_dynamics_processing_kernel ---
 *
 * BLOCK holds 176 samples: the 48 kept in the state from the last call come first, then 128 new ones. The gain (2^24 is unity)
 * that reaches a stretch of 16 samples is the one that the peak 48 samples later asks for: for each of the eight stretches
 * from sample 48 on, a peak above THRESHOLD puts THRESHOLD over it into the next of eight slots of a ring, and that gain
 * plus a third of what it lacks, and plus two thirds, into the three slots before it, where they are lower. The gain comes back
 * from below unity by RELEASE times what it lacks over 2^20 (at least one) each stretch, never above unity nor above the slot
 * two back; from the last gain to that one it glides across the stretch 48 samples earlier (over 2^24). Stretches at unity are
 * left as they are. A quiet state (nothing lowered) whose new samples stay within THRESHOLD is not walked through: the
 * ring's place goes on by eight. The last 48 samples are kept in the state for the next call; the state also keeps the gain,
 * the ring's place, whether anything is lowered, the samples lowered and the lowest gain. */
#ifdef HR_NATIVE_dsp_dynamics_processing_kernel
enum { D_RING = 192, D_GAIN = 224, D_PLACE = 228, D_ACTIVE = 232, D_LOWERED = 236, D_LOWEST = 240, UNITY = 0x1000000 };

/* 48 words from FROM to TO, four at a time; the last four read come back in W. */
static void copy48(uint32_t to, uint32_t from, uint32_t w[4])
{
    uint32_t k, j;
    for (k = 0; k < 48u; k += 4u) {
        for (j = 0; j < 4; ++j)
            w[j] = LD32(from + 4u * (k + j));
        for (j = 0; j < 4; ++j)
            ST32(to + 4u * (k + j), w[j]);
    }
}

static void dynamics(struct hr_cpu *c)
{
    const uint32_t state = c->r[0], block = c->r[1], threshold = c->r[2], release = c->r[3], frame = c->sp - 76u, ring = state + D_RING;
    uint32_t w[4], k, j, place, gain, lowered = 0, lowest = UNITY, active;
    kept_for_caller(c);
    copy48(block, state, w);
    place = LD32(state + D_PLACE);
    active = LD32(state + D_ACTIVE);
    ST32(state + D_LOWERED, 0);
    ST32(state + D_LOWEST, UNITY);
    if (!active) {                                      /* quiet: the new samples' peak, the last 48 kept on the way */
        int32_t high = 0, low = 0;
        for (k = 48; k < 128u; ++k) {
            const int32_t v = (int32_t)LD32(block + 4u * k);
            high = most(high, v);
            low = least(low, v);
        }
        for (k = 128; k < 176u; k += 4u) {
            for (j = 0; j < 4; ++j)
                w[j] = LD32(block + 4u * (k + j));
            for (j = 0; j < 4; ++j) {
                ST32(state + 4u * (k - 128u + j), w[j]);
                high = most(high, (int32_t)w[j]);
                low = least(low, (int32_t)w[j]);
            }
        }
        if ((uint32_t)high <= threshold && 0u - (uint32_t)low <= threshold) {
            ST32(state + D_PLACE, place + 8u);
            c->r[0] = 0u - (uint32_t)low;               /* as the pedal's function leaves them */
            c->r[1] = w[1];
            c->r[2] = w[2];
            c->r[3] = w[3];
            return;
        }
    }
    ST32(frame + 8u, threshold);                        /* what the pedal's function keeps on its stack */
    ST32(frame + 12u, release);
    ST32(frame + 16u, state);
    ST32(frame + 20u, block);
    gain = LD32(state + D_GAIN);
    for (k = 0; k < 8u; ++k, ++place) {
        const uint32_t ahead = block + 192u + 64u * k;
        int32_t high = 0, low = 0;
        uint32_t peak, target;
        for (j = 0; j < 16u; ++j) {
            const int32_t v = (int32_t)LD32(ahead + 4u * j);
            high = most(high, v);
            low = least(low, v);
        }
        peak = (uint32_t)high < 0u - (uint32_t)low ? 0u - (uint32_t)low : (uint32_t)high;
        ST32(ring + 4u * ((place + 1u) & 7u), UNITY);
        if (peak > threshold) {                         /* the gain the peak asks for, and the slots before it on the way down */
            const uint32_t needed = (uint32_t)UDIV64((uint64_t)threshold << 24, peak);
            const uint32_t third = (uint32_t)((uint64_t)((int64_t)(int32_t)(UNITY - needed) * 21845) >> 16);
            uint32_t g = needed, back;
            ST32(ring + 4u * ((place + 1u) & 7u), needed);
            for (back = 0; back < 3u; ++back, g += third) {
                const uint32_t slot = ring + 4u * ((place - back) & 7u);
                ST32(slot, (uint32_t)least((int32_t)LD32(slot), (int32_t)g));
            }
        }
        target = gain;
        if (target < UNITY) {
            const int64_t back = ((int64_t)(int32_t)(UNITY - target) * (int32_t)release) >> 20;
            target = (uint32_t)least((int32_t)(target + (uint32_t)most((int32_t)back, 1)), UNITY);
        }
        target = (uint32_t)least((int32_t)target, (int32_t)LD32(ring + 4u * ((place - 2u) & 7u)));
        if ((gain & target) != UNITY) {                 /* glide across the stretch 48 samples back */
            const uint32_t step = SAR(target - gain, 4);
            uint32_t g = gain;
            lowest = (uint32_t)least((int32_t)lowest, least((int32_t)gain, (int32_t)target));
            lowered += 16u;
            for (j = 0; j < 16u; ++j, g += step) {
                const uint32_t at = ahead - 192u + 4u * j;
                ST32(at, (uint32_t)((uint64_t)((int64_t)(int32_t)LD32(at) * (int32_t)g) >> 24));
            }
        }
        gain = target;
    }
    ST32(frame, lowered);
    ST32(frame + 4u, lowest);
    active = gain ^ UNITY;
    for (k = 0; k < 8u; ++k)
        active |= LD32(ring + 4u * k) ^ UNITY;
    ST32(state + D_GAIN, gain);
    ST32(state + D_PLACE, place);
    ST32(state + D_ACTIVE, active != 0);
    ST32(state + D_LOWERED, lowered);
    ST32(state + D_LOWEST, lowest);
    copy48(state, block + 512u, w);
    for (k = 0; k < 4; ++k)                             /* as the pedal's function leaves them */
        c->r[k] = w[k];
}
#define HR_FAST_DYNAMICS(x) x(dsp_dynamics_processing_kernel, dynamics)
#else
#define HR_FAST_DYNAMICS(x)
#endif

/* --- the input's high-pass switched in and out: switched_high_pass_switch ---
 *
 * Every block of 128 samples, in place. The state of the sound (HR_PEDAL_STATE) has the setting asked for at 12976 (odd while
 * it is being written), the one last taken at 660, whether the high-pass is wanted at 12980, and a glide of 64 sets of five
 * coefficients at 12984 with a halfword for each at 14264. The high-pass's record (HR_PEDAL_HIGH_PASS): its two stages at 0
 * (switched_high_pass_cascade's record), the set in use at 64 (C1, C2 of the first stage, C1, C2 of the second, G), the glide
 * at 84 and its halfwords at 1364 (the last set, at 1344, is where it ends), the halfword in use at 1492, the block as it came
 * in at 1496, the cross-fade's place (0 to 2048) at 2008, the sets of the glide left at 2012, the mode at 2016 (0 off, 1 on, 2
 * fading in, 3 fading out) and whether it is wanted at 2017.
 *
 * A new setting is taken when it is even and still the same after the glide is copied. On: the glide goes on a set a block and
 * the block goes through the stages. Off: nothing. Wanted while off: the last set at once, the stages' state cleared, and a
 * fade in. Fading: the block through the stages, then the dry block plus the difference times the place over 2048, the
 * place 128 further each block (back each block when fading out). The registers r4 to r11 are tracked where the pedal changes
 * them, since the stages' function keeps them on the stack. */
#ifdef HR_NATIVE_switched_high_pass_switch
static void high_pass_switch(struct hr_cpu *c)
{
    const uint32_t a = HR_PEDAL_STATE, b = HR_PEDAL_HIGH_PASS, at = c->r[0], asked = LD32(a + 12976u);
    struct hr_cpu own = *c;
    uint32_t r0, r1, r2 = 3244u, r3 = LD32(a + 660u), r4 = c->r[4], r6 = c->r[6], r7 = c->r[7], r11 = c->r[11], mode, on, k, j;
    kept_up_to(c, 11);
    if (asked != r3 && !(asked & 1u)) {                 /* a new setting */
        r0 = LD32(a + 12980u);
        r3 = r0 ? 1u : 0u;
        r6 = 2017u;
        ST8(b + 2017u, r3);
        if (r0) {
            for (k = 0; k < 64u; ++k) {
                for (j = 0; j < 5u; ++j) {
                    r6 = LD32(a + 12984u + 20u * k + 4u * j);
                    ST32(b + 84u + 20u * k + 4u * j, r6);
                }
                ST16(b + 1364u + 2u * k, LD16U(a + 14264u + 2u * k));
            }
            r2 = b + 1364u;
            r3 = 64u;
            r4 = a + 14264u;
            r7 = b + 1364u;
            r11 = 14264u;
            ST32(b + 2012u, 64u);
        }
        if (LD32(a + 12976u) != asked)                  /* written over meanwhile: the glide is not taken */
            ST32(b + 2012u, 0);
        else
            ST32(a + 660u, asked);
    }
    mode = LD8U(b + 2016u);
    on = LD8U(b + 2017u);
    own.sp = c->sp - 36u;
    own.r[5] = at;
    own.r[8] = asked;
    own.r[9] = a;
    own.r[10] = b;
    if (mode) {
        int set = 0;
        r0 = mode;
        r3 = (mode - 1u) & 255u;
        if (r3 <= 1u) {                                 /* on or fading in, and no longer wanted */
            r3 = 3u;
            set = !on;
        } else if (mode == 3u) {                        /* fading out, and wanted again */
            r3 = 2u;
            set = on != 0;
        }
        if (set) {
            ST8(b + 2016u, r3);
            r0 = r3;
        }
        r2 = LD32(b + 2012u);
        if (r2) {                                       /* the glide's next set */
            const uint32_t step = 64u - r2, from = b + 84u + 20u * step;
            for (j = 0; j < 5u; ++j) {
                r7 = LD32(from + 4u * j);
                ST32(b + 64u + 4u * j, r7);
            }
            r3 = LD16U(b + 1364u + (step << 1));
            ST16(b + 1492u, r3);
            ST32(b + 2012u, r2 - 1u);
            ST32(b, LD32(b + 64u));
            ST32(b + 4u, LD32(b + 68u));
            ST32(b + 8u, LD32(b + 80u));
            ST32(b + 32u, LD32(b + 72u));
            ST32(b + 36u, LD32(b + 76u));
            r4 = 746u;
            r6 = b + 84u;
        }
        if (r0 == 1u) {                                 /* on: the stages alone */
            own.r[0] = at;
            own.r[1] = 128u;
            own.r[2] = b;
            own.r[3] = r3;
            own.r[4] = r4;
            own.r[6] = r6;
            own.r[7] = r7;
            own.r[11] = r11;
            own.rets = HR_PEDAL_BACK_switched_high_pass_switch_switched_high_pass_cascade;
            f_switched_high_pass_cascade(&own);
            for (k = 0; k < 4u; ++k)                    /* as the stages leave them */
                c->r[k] = own.r[k];
            return;
        }
    } else {
        if (!on) {                                      /* off */
            c->r[0] = 0;
            c->r[1] = 0;
            c->r[2] = r2;
            c->r[3] = r3;
            return;
        }
        for (j = 0; j < 5u; ++j)                        /* wanted: the glide's end at once, and a fade in */
            ST32(b + 64u + 4u * j, LD32(b + 1344u + 4u * j));
        ST16(b + 1492u, LD16U(b + 1490u));
        ST32(b + 2012u, 0);
        ST32(b, LD32(b + 64u));
        ST32(b + 4u, LD32(b + 68u));
        r3 = LD32(b + 80u);
        ST32(b + 8u, r3);
        r4 = LD32(b + 72u);
        ST32(b + 32u, r4);
        ST32(b + 36u, LD32(b + 76u));
        ST32(b + 12u, (uint32_t)((uint64_t)((int64_t)(int32_t)LD32(at) * (int32_t)r3) >> 32));
        for (j = 16u; j < 32u; j += 4u)
            ST32(b + j, 0);
        for (j = 44u; j < 64u; j += 4u)
            ST32(b + j, 0);
        ST8(b + 2016u, 2u);
        ST32(b + 2008u, 0);
        r3 = 0;
    }
    for (k = 0; k < 128u; ++k)                          /* the block as it came in */
        ST32(b + 1496u + 4u * k, LD32(at + 4u * k));
    own.r[0] = at;
    own.r[1] = 128u;
    own.r[2] = b;
    own.r[3] = r3;
    own.r[4] = r4;
    own.r[6] = r6;
    own.r[7] = r7;
    own.r[11] = r11;
    own.rets = HR_PEDAL_BACK_switched_high_pass_switch_switched_high_pass_cascade_2;
    f_switched_high_pass_cascade(&own);
    if (LD8U(b + 2016u) == 2u) {                        /* fading in */
        uint32_t out = 0, f = 0;
        for (k = 0; k < 128u; ++k) {
            const uint32_t d = LD32(b + 1496u + 4u * k), t = LD32(b + 2008u) + k + 1u;
            f = LD32(at + 4u * k);
            out = (uint32_t)(((uint64_t)((int64_t)(int32_t)f * (int32_t)t) - (uint64_t)((int64_t)(int32_t)d * (int32_t)t)) >> 11) + d;
            ST32(at + 4u * k, out);
        }
        r0 = 502u;
        r1 = LD32(b + 2008u) + 128u;
        ST32(b + 2008u, r1);
        if (r1 > 2047u) {
            ST32(b + 2008u, 2048u);
            ST8(b + 2016u, 1u);
            r0 = 2016u;
            r1 = 1u;
        }
        c->r[2] = out;                                  /* as the pedal's function leaves them */
        c->r[3] = f;
    } else {                                            /* fading out */
        uint32_t out = 0;
        for (k = 0; k < 128u; ++k) {
            const uint32_t t = LD32(b + 2008u) - 1u - k, f = LD32(at + 4u * k), d = LD32(b + 1496u + 4u * k);
            out = (uint32_t)(((uint64_t)((int64_t)(int32_t)f * (int32_t)t) - (uint64_t)((int64_t)(int32_t)d * (int32_t)t)) >> 11) + d;
            ST32(at + 4u * k, out);
        }
        r0 = 502u;
        r1 = LD32(b + 2008u) - 128u;
        ST32(b + 2008u, r1);
        if (!r1) {
            ST8(b + 2016u, 0);
            r0 = 2016u;
        }
        c->r[2] = 502u;                                 /* as the pedal's function leaves them */
        c->r[3] = out;
    }
    c->r[0] = r0;
    c->r[1] = r1;
}
#define HR_FAST_HIGH_PASS_SWITCH(x) x(switched_high_pass_switch, high_pass_switch)
#else
#define HR_FAST_HIGH_PASS_SWITCH(x)
#endif

/* --- the effects' change of rate by two, any count: effect_resampling_down, effect_resampling_up ---
 *
 * A COUNT that is a multiple of four goes to the functions above (KIND 2 to the ones of four pairs of taps, any other to the
 * ones of five), called as the pedal calls them; any other count above 0 is done here, one output at a time, with the taps
 * that the build's tables give for KIND (the number of pairs, and where the pairs' taps are: HR_PEDAL_RESAMPLING_*). Down: an
 * output from the middle input times one half and the pairs around it, over 2^31. Up: each input goes out N samples late,
 * and before it the point half way to the one before, from the pairs around it, over 2^30. Both rounded down and held within
 * 31 bits. The tables give no 0 for N (the pedal's loop of taps would not end on it). */
#ifdef HR_NATIVE_effect_resampling_down
static void resampling_down(struct hr_cpu *c)
{
    const uint32_t in = c->r[0], out = c->r[1], count = c->r[2], kind = c->r[3], sp = c->sp - 56u;
    uint32_t n, taps, i, k, value, high;
    kept_for_caller(c);
    ST32(sp, out);                                      /* where the pedal's function keeps it */
    if (!(count & 3u)) {
        struct hr_cpu own = *c;
        own.sp = sp;
        if (kind == 2u) {
            own.rets = HR_PEDAL_BACK_effect_resampling_down_effect_resampling_down4;
            f_effect_resampling_down4(&own);
        } else {
            own.rets = HR_PEDAL_BACK_effect_resampling_down_effect_resampling_down5;
            f_effect_resampling_down5(&own);
        }
        for (k = 0; k < 4u; ++k)
            c->r[k] = own.r[k];
        return;
    }
    if ((int32_t)count < 1)
        return;
    n = LD32(HR_PEDAL_RESAMPLING_COUNTS + (kind << 2));
    taps = LD32(HR_PEDAL_RESAMPLING_TAPS + (kind << 2));
    for (i = 0; i < count; ++i) {
        const uint32_t on = in + 8u * (i - n) + 8u, back = on - 8u;
        uint64_t sum = (uint64_t)(int64_t)(int32_t)LD32(in + 8u * (i - n) + 4u) << 30;
        for (k = 0; k < n; ++k) {
            const int64_t tap = (int32_t)LD32(taps + 4u * k);
            sum += (uint64_t)(tap * (int32_t)LD32(on + 8u * k));
            sum += (uint64_t)(tap * (int32_t)LD32(back - 8u * k));
        }
        held(sum, 31, &value, &high);
        ST32(out + 4u * i, value);
    }
    c->r[1] = taps;                                     /* as the pedal's function leaves them */
    c->r[3] = out;
}
#define HR_FAST_RESAMPLING_DOWN(x) x(effect_resampling_down, resampling_down)
#else
#define HR_FAST_RESAMPLING_DOWN(x)
#endif

#ifdef HR_NATIVE_effect_resampling_up
static void resampling_up(struct hr_cpu *c)
{
    const uint32_t in = c->r[0], out = c->r[1], count = c->r[2], kind = c->r[3], sp = c->sp - 68u;
    uint32_t n, taps, i, k, value, high, last = 0;
    kept_for_caller(c);
    ST32(sp + 12u, in);                                 /* where the pedal's function keeps it */
    if (!(count & 3u)) {
        struct hr_cpu own = *c;
        own.sp = sp;
        own.r[15] = count;
        if (kind == 2u) {
            own.rets = HR_PEDAL_BACK_effect_resampling_up_effect_resampling_up4;
            f_effect_resampling_up4(&own);
        } else {
            own.rets = HR_PEDAL_BACK_effect_resampling_up_effect_resampling_up5;
            f_effect_resampling_up5(&own);
        }
        for (k = 0; k < 4u; ++k)
            c->r[k] = own.r[k];
        return;
    }
    if ((int32_t)count < 1)
        return;
    n = LD32(HR_PEDAL_RESAMPLING_COUNTS + (kind << 2));
    taps = LD32(HR_PEDAL_RESAMPLING_TAPS + (kind << 2));
    ST32(sp, 1u - n);                                   /* and these */
    ST32(sp + 4u, taps);
    ST32(sp + 8u, n);
    for (i = 0; i < count; ++i) {
        const uint32_t on = in + 4u * (1u - n + i), back = on - 4u;
        uint64_t sum = 0;
        for (k = 0; k < n; ++k) {
            const int64_t tap = (int32_t)LD32(taps + 4u * k);
            last = LD32(on + 4u * k);
            sum += (uint64_t)(tap * (int32_t)last);
            sum += (uint64_t)(tap * (int32_t)LD32(back - 4u * k));
        }
        held(sum, 30, &value, &high);
        ST32(out + 8u * i, value);
        ST32(out + 8u * i + 4u, LD32(on));
    }
    c->r[2] = last;                                     /* as the pedal's function leaves them */
    c->r[3] = count;
}
#define HR_FAST_RESAMPLING_UP(x) x(effect_resampling_up, resampling_up)
#else
#define HR_FAST_RESAMPLING_UP(x)
#endif

/* --- upsampler_upsample: twice the rate, mixed into what the output holds ---
 *
 * The record (r0): where the input is (with seven samples of history before it), where the output is, the size in bytes of each
 * of the input's four parts, then four gains (Q15), one for each part. Each input goes out as it is, and before it the point half
 * way to the one before, from the eight around it: the change of rate of the "4" functions above (BAND4, the sum over 2^30, held
 * within 31 bits). Each of the two goes into the output as the output's word times the part's gain plus itself times 2^15, over
 * 2^15, held within 31 bits. Four inputs a turn, in two halves; a half reads its seven new samples (the two before them it has
 * from the half before), then mixes its four outputs, which is the pedal's order of reading and writing. A part's size is a
 * multiple of 16 and not 0: the pedal's loop ends only on it. */
#ifdef HR_NATIVE_upsampler_upsample
static uint32_t mixed_in(uint32_t at, uint32_t value, int32_t gain)  /* what the pedal leaves in the value's register */
{
    const uint64_t sum = (uint64_t)((int64_t)(int32_t)LD32(at) * gain) + (uint64_t)((int64_t)(int32_t)value * 0x8000);
    uint32_t out, high;
    const int was_held = held(sum, 15, &out, &high);
    ST32(at, out);
    return was_held ? out : (uint32_t)((int32_t)out >> 31);
}

static void upsample(struct hr_cpu *c)
{
    const uint32_t record = c->r[0], local = c->sp - 68u;
    uint32_t from, to, size, end, part_end, gains, t[9], k, value, high, r0 = 0, r3 = 0;
    int32_t gain;
    kept_for_caller(c);
    from = LD32(record);
    to = LD32(record + 4u);
    size = LD32(record + 8u);
    gain = (int32_t)LD32(record + 12u);
    gains = record + 16u;
    ST32(local + 8u, gains);                            /* where the pedal's function keeps these, in its order */
    ST32(local + 4u, size);
    part_end = from + size;
    ST32(local, part_end);
    end = from + (size << 2);
    ST32(local + 12u, end);
    t[0] = LD32(from - 28u);
    t[1] = LD32(from - 24u);
    for (;;) {
        do {
            unsigned half;
            for (half = 0; half < 2; ++half) {
                const uint32_t at = from - 28u + 8u * half, out = to + 16u * half;
                uint64_t one, two;
                for (k = 2; k < 9; ++k)
                    t[k] = LD32(at + 4u * k);
                one = band_sum(t, BAND4, 4);
                two = band_sum(t + 1, BAND4, 4);
                held(one, 30, &value, &high);
                r0 = mixed_in(out, value, gain);
                mixed_in(out + 4u, t[4], gain);
                held(two, 30, &value, &high);
                mixed_in(out + 8u, value, gain);
                r3 = mixed_in(out + 12u, t[5], gain);
                t[0] = t[2];
                t[1] = t[3];
            }
            from += 16u;
            to += 32u;
        } while (from != part_end);
        if (from == end)
            break;
        part_end += size;
        ST32(local, part_end);
        gain = (int32_t)LD32(gains);
        gains += 4u;
        ST32(local + 8u, gains);
    }
    c->r[0] = r0;                                       /* as the pedal's function leaves them */
    c->r[1] = end;
    c->r[2] = end;
    c->r[3] = r3;
}
#define HR_FAST_UPSAMPLE(x) x(upsampler_upsample, upsample)
#else
#define HR_FAST_UPSAMPLE(x)
#endif

/* --- modulated_delay_line: the delay of the chorus and its kin, its length swept by a slow wave ---
 *
 * The record (r0), by the offset of each word: 0 the block (its samples are read and replaced), 4 the ring, 8 where the ring is
 * written next (in samples), 12 the wave's phase, 16 the delay (in samples, with 16 bits of fraction), 20 the wave's step, 24 the
 * delay's middle, 28 its depth, 32 the feedback, 36 the gain of the delayed sound, 40 the gain of the sound as it is (both Q16),
 * 44 how many turns of 16 samples, 48 the form (2: with feedback), 52 the ring's size in bytes less four.
 *
 * Each turn the phase goes on by its step (times 16) and is made a sine: folded into a triangle x, then x (3/2 - x^2 / 2), in
 * Q30. That times the depth, plus the middle, is where the delay goes in this turn: it moves a sixteenth of the way there each
 * sample. Each sample: the four words of the ring around the delay give the delayed sound, by a cubic through them in the
 * delay's fraction; the sample over 8 goes into the ring (in the feedback form with the delayed sound times the feedback, over
 * 2^16, added, and held within 29 bits), and when it is one of the ring's first three words it goes behind the ring's end a
 * second time; then the sample becomes itself times its gain and the delayed sound times its own, over 2^16, held within 31
 * bits. Whole numbers throughout: each product a signed 64 bits, shifted right, its lower word kept. */
#ifdef HR_NATIVE_modulated_delay_line
static void delay_line(struct hr_cpu *c)
{
    const uint32_t record = c->r[0], local = c->sp - 60u;
    uint32_t block, ring, at, delay, mask, turns, form, wet, dry, feedback, k, r1 = 0, r2 = 0, r3 = 0;
    kept_for_caller(c);
    ST32(local, record);                                /* where the pedal's function keeps these */
    block = LD32(record);
    ring = LD32(record + 4u);
    at = LD32(record + 8u) << 2;                        /* in bytes from here on */
    delay = LD32(record + 16u);
    wet = LD32(record + 36u);
    dry = LD32(record + 40u);
    feedback = LD32(record + 32u);
    turns = LD32(record + 44u);
    form = LD32(record + 48u);
    mask = LD32(record + 52u);
    ST32(local + 4u, turns);
    do {
        const uint32_t phase = LD32(record + 12u) + (LD32(record + 20u) << 4);
        uint32_t x, wave, glide;
        ST32(record + 12u, phase);
        x = (phase ^ (uint32_t)((int32_t)phase >> 31)) - 0x40000000u;
        wave = times(x, 0x60000000u - halved(times(x, x, 30)), 30);
        glide = (uint32_t)((int32_t)(times(wave, LD32(record + 28u), 30) + LD32(record + 24u) - delay) >> 4);
        for (k = 0; k < 16u; ++k) {
            const uint32_t place = (at << 14) - (delay += glide), f = place & 0xFFFFu;
            const uint32_t from = ring + (((place >> 14) - 4u) & mask);
            const uint32_t y0 = LD32(from), y1 = LD32(from + 4u), y2 = LD32(from + 8u), y3 = LD32(from + 12u);
            const uint32_t a = y1 - y0, b = y2 - y1, d = y3 - y2, ab = b - a, bd = d - b;
            const uint32_t delayed = times(times(times(halved(bd - ab), f, 16) + ab - halved(bd), f, 16) + b - halved(ab), f, 16) + y1;
            const uint32_t in = LD32(block);
            uint32_t into = (uint32_t)((int32_t)in >> 3);
            uint64_t sum;
            if (form == 2u) {
                into += times(delayed, feedback, 16);
                if (ABS(into) >> 28)
                    into = SMAX(SMIN(into, 0x0FFFFFFFu), 0xF0000000u);
            }
            ST32(ring + at, into);
            if (at < 12u)
                ST32(ring + mask + at + 4u, into);
            at = (at + 4u) & mask;
            sum = (uint64_t)((int64_t)(int32_t)in * (int32_t)dry) + (uint64_t)((int64_t)(int32_t)delayed * (int32_t)wet);
            r1 = held(sum, 16, &r2, &r3) ? r2 : (uint32_t)((int32_t)r2 >> 31);
            ST32(block, r2);
            block += 4u;
        }
        ST32(local + 4u, --turns);
    } while (turns);
    ST32(record + 8u, at >> 2);
    ST32(record + 16u, delay);
    c->r[1] = r1;                                       /* as the pedal's function leaves them; r0 is the record still */
    c->r[2] = r2;
    c->r[3] = r3;
}
#define HR_FAST_DELAY_LINE(x) x(modulated_delay_line, delay_line)
#else
#define HR_FAST_DELAY_LINE(x)
#endif

/* --- the drives: cubic_drive_cubic_drive and tilt_drive_tilt_drive (r0 the block, r1 its count, r2 the drive's state) ---
 *
 * Each sample is taken times 8, held within 2^30 either way (one that does not fit 28 bits becomes the largest of its sign);
 * where it is held the pedal keeps r3 on its stack for a moment, at SCRATCH, and that word is written here too. Each reads the
 * next sample before it writes the one it is on (the last one reads the word behind the block, as the pedal does). Gains and
 * coefficients are Q16; each product is a signed 64 bits, shifted, its lower word kept. */
#if defined(HR_NATIVE_cubic_drive_cubic_drive) || defined(HR_NATIVE_tilt_drive_tilt_drive)
static uint32_t eight_times(uint32_t x, uint32_t r3, uint32_t scratch)
{
    if ((uint32_t)((int32_t)(x << 4) >> 4) == x)
        return x << 3;
    ST32(scratch, r3);
    return (uint32_t)((int32_t)x >> 31) ^ 0x3FFFFFFFu;
}
#endif

/* The cubic drive. Its state, by the offset of each word: 0 the drive, 16 the limit, 48, 60, 64 the coefficients of three one-pole
 * high-passes (Q16, used as the upper word of a product with them shifted up 16), 72 the gain of the second one's output, 96,
 * 100, 104 their states. A sample (times 8) through the first high-pass, held within the limit either way, times the drive,
 * bent into x (3/2 - x^2 / 2) (Q30), over 4; that plus the second high-pass of it times the gain, through the third high-pass,
 * is what goes out. The pedal's loop does four samples a turn and enters it part way; a count of 0 never ends it. */
#ifdef HR_NATIVE_cubic_drive_cubic_drive
static void cubic_drive(struct hr_cpu *c)
{
    const uint32_t state = c->r[2], scratch = c->sp - 60u;
    uint32_t at = c->r[0], count = c->r[1], next, x8, drive, limit, a1, a2, a3, gain, low1, low2, low3, r0 = 0, r1 = 0, r3 = c->r[3];
    kept_for_caller(c);
    ST32(c->sp - 56u, state);                           /* where the pedal's function keeps it */
    next = LD32(at);
    drive = LD32(state);
    limit = LD32(state + 16u);
    a1 = LD32(state + 48u) << 16;
    a2 = LD32(state + 60u) << 16;
    a3 = LD32(state + 64u) << 16;
    gain = LD32(state + 72u);
    low1 = LD32(state + 96u);
    low2 = LD32(state + 100u);
    low3 = LD32(state + 104u);
    x8 = eight_times(next, r3, scratch);
    do {
        const uint32_t d = x8 - low1, step1 = times(d, a1, 32);
        uint32_t v, s, e, step2, f;
        next = LD32(at + 4u);
        low1 += step1;
        v = times(SMAX(SMIN(d - step1, limit), 0u - limit), drive, 16);
        s = (uint32_t)((int32_t)times(v, 0x60000000u - halved(times(v, v, 30)), 30) >> 2);
        e = s - low2;
        step2 = times(e, a2, 32);
        low2 += step2;
        s += times(e - step2, gain, 16);
        f = s - low3;
        r0 = (uint32_t)((int64_t)(int32_t)f * (int32_t)a3);
        r1 = times(f, a3, 32);
        x8 = eight_times(next, f, scratch);
        low3 += r1;
        r3 = f - r1;
        ST32(at, r3);
        at += 4u;
    } while (--count);
    ST32(state + 96u, low1);
    ST32(state + 100u, low2);
    ST32(state + 104u, low3);
    c->r[0] = r0;                                       /* as the pedal's function leaves them */
    c->r[1] = r1;
    c->r[3] = r3;
}
#define HR_FAST_CUBIC_DRIVE(x) x(cubic_drive_cubic_drive, cubic_drive)
#else
#define HR_FAST_CUBIC_DRIVE(x)
#endif

/* The tilt drive. Its state: 0 the drive, 4 the limit, 8 the output's gain, 12 a one-pole low-pass's coefficient, 16 its state, 20
 * and 28 two more one-pole low-passes' coefficients, 32 the tilt T, 40 and 44 those two low-passes' states (all Q16). A sample
 * (times 8) less the first low-pass of it, held within the limit, times the drive, is V; the second low-pass of V times (1 - T),
 * plus (V less the third low-pass of it) over 2 times 2T, over 2^16, times the gain, over 2^19, held within 31 bits, goes out.
 * The pedal does a first sample alone when the count is odd, then two a turn. */
#ifdef HR_NATIVE_tilt_drive_tilt_drive
static void tilt_drive(struct hr_cpu *c)
{
    const uint32_t state = c->r[2], local = c->sp - 64u, scratch = c->sp - 68u, count = c->r[1];
    uint32_t at = c->r[0], next, drive, limit, gain, a1, low1, a2, a3, tilt, low2, low3, k, r0 = 0x10000u, r1 = count & 1u, r3;
    kept_for_caller(c);
    ST32(local, state);                                 /* where the pedal's function keeps these */
    next = LD32(at);
    drive = LD32(state);
    limit = LD32(state + 4u);
    r3 = gain = LD32(state + 8u);
    low1 = LD32(state + 16u);
    a2 = LD32(state + 20u);
    a3 = LD32(state + 28u);
    tilt = LD32(state + 32u);
    low2 = LD32(state + 40u);
    low3 = LD32(state + 44u);
    ST32(local + 4u, gain);
    a1 = LD32(state + 12u);
    ST32(local + 8u, a1);
    for (k = 0; k < count; ++k) {
        const uint32_t x8 = eight_times(next, r3, scratch);
        uint32_t v, w, mixed;
        uint64_t sum;
        low1 += times(x8 - low1, a1, 16);
        v = times(SMAX(SMIN(x8 - low1, limit), 0u - limit), drive, 16);
        low2 += times(v - low2, a2, 16);
        low3 += times(v - low3, a3, 16);
        w = halved(v) - halved(low3);
        sum = (uint64_t)((int64_t)(int32_t)low2 * (int32_t)(0x10000u - tilt)) + (uint64_t)((int64_t)(int32_t)w * (int32_t)(tilt << 1));
        mixed = (uint32_t)((int64_t)sum >> 16);
        next = LD32(at + 4u);
        r3 = held((uint64_t)((int64_t)(int32_t)mixed * (int32_t)gain), 19, &r0, &r1) ? r0 : (uint32_t)((int32_t)r0 >> 31);
        ST32(at, r0);
        at += 4u;
    }
    ST32(state + 16u, low1);
    ST32(state + 40u, low2);
    ST32(state + 44u, low3);
    c->r[0] = r0;                                       /* as the pedal's function leaves them */
    c->r[1] = r1;
    c->r[3] = r3;
}
#define HR_FAST_TILT_DRIVE(x) x(tilt_drive_tilt_drive, tilt_drive)
#else
#define HR_FAST_TILT_DRIVE(x)
#endif

/* --- scaled_clip_scaled_clip: a soft clipper without the aliasing of a sharp one (r0 the block, r1 its count, r2 the state) ---
 *
 * The curve, by parts: from 0 to 1 (2^24) a cubic, A x + B x^3 in the state's words 0 and 4; from -1 to 0 the same of -x scaled
 * first by the state's word 16 (Q30), negated; above 1 and below -1 a level, the state's words 20 and 24. A sample is taken to
 * 2^30 within a part (its size times 64, times the part's scale over 2^30). What goes out is not the curve at the sample but its
 * mean between the last sample and this one:
 *   both in the same part: for the cubic, A (p/4 + q/4) + B (p^2 + p q + q^2) over 2^27, p and q the two taken to 2^30 (of the
 *     square terms only the upper words, added); beyond 1 the same with p = q = 2^30;
 *   in different parts, at least 2^17 apart: each part's share, the length of the way that lies in it times 2^48 over the way's
 *     length (over 2^18), times the part's level or mean (over 2^30);
 *   in different parts but closer: the curve at their middle.
 * The last sample is kept in the state's word 28. A count of 0 never ends the pedal's loop. */
#ifdef HR_NATIVE_scaled_clip_scaled_clip
static uint32_t part_of(uint32_t x)                     /* 1 above 1, 0 from 0, -1 from -1, -2 below -1 */
{
    return (uint32_t)((int32_t)SMAX(SMIN(x, 0x1000000u), 0xFE000000u) >> 24);
}

static uint32_t scale_of(uint32_t part, uint32_t negative)
{
    return ((negative - 0x40000000u) & (uint32_t)((int32_t)part >> 31)) + 0x40000000u;
}

static uint32_t taken(uint32_t x, uint32_t scale)       /* within [-1, 1], to 2^30 */
{
    return times(ABS(SMAX(SMIN(x, 0x1000000u), 0xFF000000u)) << 6, scale, 30);
}

static uint32_t cubic_mean(uint32_t p, uint32_t q, uint32_t a, uint32_t b)
{
    const uint64_t squares = (uint64_t)((int64_t)(int32_t)p * (int32_t)p) + (uint64_t)((int64_t)(int32_t)q * (int32_t)q);
    const uint32_t cross = times(p, q, 32) + (uint32_t)(squares >> 32);
    const uint32_t quarters = (uint32_t)((int32_t)p >> 2) + (uint32_t)((int32_t)q >> 2);
    return (uint32_t)((int64_t)((uint64_t)((int64_t)(int32_t)a * (int32_t)quarters) + (uint64_t)((int64_t)(int32_t)b * (int32_t)cross)) >> 27);
}

static void scaled_clip(struct hr_cpu *c)
{
    const uint32_t state = c->r[2], local = c->sp - 68u;
    uint32_t at = c->r[0], count = c->r[1], a, b, negative, last, part, p, x, r0, r1;
    kept_for_caller(c);
    ST32(local, state);                                 /* where the pedal's function keeps it */
    a = LD32(state);
    b = LD32(state + 4u);
    last = LD32(state + 28u);
    part = part_of(last);
    negative = LD32(state + 16u);
    p = taken(last, scale_of(part, negative));
    x = LD32(at);
    for (;;) {
        if (part_of(x) == part) {
            const uint32_t q = taken(x, scale_of(part, negative));
            r1 = (uint32_t)((int32_t)part >> 31);
            r0 = (cubic_mean(p, q, a, b) ^ r1) - r1;
            p = q;
        } else {
            const uint32_t low = SMIN(last, x), high = SMAX(last, x), length = high - low;
            uint32_t out = 0, way;
            if (length <= 0x20000u) {
                const uint32_t middle = (uint32_t)((int32_t)(last + x) >> 1), sign = (uint32_t)((int32_t)middle >> 31);
                const uint32_t v = taken(middle, ((negative - 0x40000000u) & sign) + 0x40000000u);
                out = (cubic_mean(v, v, a, b) ^ sign) - sign;
            } else {
                const uint32_t inverse = (uint32_t)(((uint64_t)0x10000u << 32) / length);
                uint32_t lo, hi;
                if ((way = SMAX(high, 0x1000000u) - SMAX(low, 0x1000000u)))
                    out = times(times(way, inverse, 18), LD32(state + 20u), 30);
                if ((way = SMIN(high, 0xFF000000u) - SMIN(low, 0xFF000000u)))
                    out -= times(times(way, inverse, 18), LD32(state + 24u), 30);
                lo = SMIN(SMAX(low, 0xFF000000u), 0u);
                hi = SMIN(SMAX(high, 0xFF000000u), 0u);
                if ((way = hi - lo)) {
                    const uint32_t share = times(way, inverse, 18);
                    ST32(local + 12u, share);           /* where the pedal's function keeps it a moment */
                    out -= times(share, cubic_mean(taken(lo, negative), taken(hi, negative), a, b), 30);
                }
                lo = SMAX(SMIN(low, 0x1000000u), 0u);
                hi = SMAX(SMIN(high, 0x1000000u), 0u);
                if ((way = hi - lo)) {
                    const uint32_t share = times(way, inverse, 18);
                    ST32(local + 12u, share);
                    out += times(share, cubic_mean(lo << 6, hi << 6, a, b), 30);
                }
            }
            ST32(at, out);
            part = part_of(x);
            r1 = (uint32_t)((int32_t)part >> 31);
            r0 = ABS(SMAX(SMIN(x, 0x1000000u), 0xFF000000u)) << 6;
            p = taken(x, scale_of(part, negative));
            last = x;
            at += 4u;
            if (!--count)
                break;
            x = LD32(at);
            continue;
        }
        last = x;
        ST32(at, r0);
        at += 4u;
        if (!--count)
            break;
        x = LD32(at);
    }
    ST32(state + 28u, last);
    c->r[0] = r0;                                       /* as the pedal's function leaves them */
    c->r[1] = r1;
    c->r[3] = last;
}
#define HR_FAST_SCALED_CLIP(x) x(scaled_clip_scaled_clip, scaled_clip)
#else
#define HR_FAST_SCALED_CLIP(x)
#endif

/* --- the capture's driver, in a build that has HyperRig's join of the taps (firmware/ultrarig/bt/ring.c) ---
 *
 * capture_live_rechannel3: the block's input into the three channels the network works on. Its record, by the offset of each
 * word: 0 the input, 4 where a copy of the input goes, 8 the ring of the three channels (three words a sample), 12 the input's
 * end, 16, 20, 24 the three gains, 28 a shift, 32 what each sum begins with (64 bits), 48 the ring's end, 52 its start. Each
 * sample is copied, and for each channel the 64-bit beginning plus the sample times the gain, shifted right, held within 32 bits
 * (a value that does not fit becomes the largest of its sign), goes into the ring. The input's end is reached, never passed: the
 * pedal's loop ends only on it.
 *
 * hr_capture_join_taps (r0 a layer's record, r1 its part of the network's description, r2 the samples of a turn, r3 the half of
 * the capture): a tap that reads across the end of the ring behind the layer would read beyond it. The words from the first such
 * tap to the ring's end, then as many from the ring's start as the furthest one needs, are copied in a row into the half's own
 * scratch (HR_PEDAL_CAPTURE_JOINED, 1,512 bytes each), and those taps are pointed into the copy; the last tap is also kept at the
 * record's word 60. The source is ring.c; this is its C on the pedal's memory, with the registers the pedal's build leaves.
 *
 * capture_live_layer (r0 the capture, r1 the layer, r2 the dry input, r3 where the block is; on the stack the samples of a turn,
 * the head's sums, the ring the layer writes, that ring's length in samples, the half): the layer's record (HR_PEDAL_CAPTURE_RECORDS,
 * 200 bytes for each half; core/hrfast.c's enum above has its words) made from the network's description, 80 bytes a layer: 0
 * the taps (a byte), 2 how far apart they look back (in samples), 6, 8, 9, 10, 64 the shifts (signed bytes), 11 the kind, 12 the
 * slope, 32 the mix's weights, 36 the beginnings of the mix (three numbers of 64 bits, rounded here by half of the mix's shift),
 * 44 the weights, 52 to 60 the biases, 68 the ring the layer reads, 76 its length in samples. The taps, from the last (where
 * the block is in that ring) back, each that much before the next, wrapping at the ring's start. Then the join above; for the
 * first layer the head's sums are cleared (capture_live_zero); then the layer of its kind: 1 six taps, 2 six in the second form,
 * 3 fifteen, 4 fifteen in the second form, any other the general one.
 *
 * hr_capture_chunks (r0 the capture, r1 the first layer, r2 the layer to stop before, r3 the dry input; on the stack where the
 * block is, the head's sums, the half): each layer from the first, up to the network's size, writes the next one's ring; the last
 * writes a ring of one sample for the head (HR_PEDAL_CAPTURE_LAST, 64 bytes on, 24 more for the second half). A turn is 64
 * samples: the tile ring.c is built with here (the translator checks it).
 *
 * The calls are made as the pedal makes them (see "pieces that call other functions" above). */
#ifdef HR_NATIVE_capture_live_rechannel3
static void rechannel3(struct hr_cpu *c)
{
    const uint32_t record = c->r[0];
    const uint32_t gain[3] = { LD32(record + 16u), LD32(record + 20u), LD32(record + 24u) }, by = LD32(record + 28u);
    uint32_t in = LD32(record), copy = LD32(record + 4u), out = LD32(record + 8u), end = LD32(record + 12u);
    kept_for_caller(c);
    do {
        const uint32_t x = LD32(in);
        unsigned k;
        in += 4u;
        ST32(copy, x);
        copy += 4u;
        for (k = 0; k < 3; ++k) {
            const uint64_t sum = SAR64(LD64(record + 32u) + SMUL64(gain[k], x), by);
            const uint32_t low = (uint32_t)sum, high = (uint32_t)(sum >> 32);
            ST32(out + 4u * k, high == SAR(low, 31u) ? low : (high >> 31) + 0x7FFFFFFFu);
        }
        out += 12u;
        if (out == LD32(record + 48u))
            out = LD32(record + 52u);
    } while (in != end);
    c->r[0] = in;                                       /* as the pedal's function leaves them */
    c->r[1] = copy;
    c->r[2] = out;
    c->r[3] = end;
}
#define HR_FAST_RECHANNEL3(x) x(capture_live_rechannel3, rechannel3)
#else
#define HR_FAST_RECHANNEL3(x)
#endif

#ifdef HR_NATIVE_hr_capture_join_taps
static void join_taps(struct hr_cpu *c)
{
    const uint32_t record = c->r[0], layer = c->r[1], count = c->r[2], taps = LD8U(layer);
    const uint32_t half = (c->r[3] & 1u) * 1512u, scratch = HR_PEDAL_CAPTURE_JOINED + half;
    uint32_t ring, end, boundary, tail, last, sample, k;
    struct hr_cpu own;
    kept_these(c, 0x3FF0u, 1);                          /* r4 to r13, the return */
    if (!taps)
        return;
    ring = LD32(layer + 68u);
    end = ring + LD32(layer + 76u) * 12u;
    boundary = end - 12u * count + 12u;                 /* a tap from here on reads beyond the end */
    tail = end;
    last = boundary;
    sample = c->r[6];
    for (k = 0; k < taps; ++k) {
        sample = LD32(record + 4u * k);
        if (sample >= boundary) {
            last = UMAX(sample, last);
            tail = UMIN(sample, tail);
        }
    }
    if (tail == end) {                                  /* none does: as the pedal's function leaves them */
        c->r[0] = scratch;
        c->r[1] = boundary;
        c->r[2] = 0;
        c->r[3] = record + 4u * taps;
        return;
    }
    own = *c;
    own.sp = c->sp - 44u;
    own.r[0] = scratch;
    own.r[1] = tail;
    own.r[2] = SAR(end - tail, 2u);
    own.r[3] = record + 4u * taps;
    own.r[4] = half;
    own.r[5] = tail;
    own.r[6] = sample;
    own.r[7] = last;
    own.r[8] = ring;
    own.r[9] = record;
    own.r[10] = count;
    own.r[11] = HR_PEDAL_CAPTURE_JOINED;
    own.r[12] = taps;
    own.r[13] = end;
    own.rets = HR_PEDAL_BACK_hr_capture_join_taps_hr_capture_copy_words;
    f_hr_capture_copy_words(&own);                      /* the end of the ring, from the first tap that crosses it */
    own.r[1] = ring;
    own.r[2] = count * 3u - SAR(end - last, 2u);
    own.rets = HR_PEDAL_BACK_hr_capture_join_taps_hr_capture_copy_words_2;
    f_hr_capture_copy_words(&own);                      /* then its start, as far as the furthest one reads */
    for (k = 0; k < taps; ++k) {
        sample = LD32(record + 4u * k);
        if (sample >= tail) {
            sample = sample - tail + half + HR_PEDAL_CAPTURE_JOINED;
            ST32(record + 4u * k, sample);
        }
    }
    c->r[0] = LD32(record + 4u * taps - 4u);
    ST32(record + 60u, c->r[0]);
    c->r[1] = record + 4u * taps;                       /* as the pedal's function leaves them */
    c->r[2] = sample;
    c->r[3] = own.r[3];
}
#define HR_FAST_JOIN_TAPS(x) x(hr_capture_join_taps, join_taps)
#else
#define HR_FAST_JOIN_TAPS(x)
#endif

#ifdef HR_NATIVE_capture_live_layer
static void live_layer(struct hr_cpu *c)
{
    const uint32_t context = c->r[0], index = c->r[1], position = c->r[3], sp = c->sp - 64u;
    const uint32_t desc = LD32(context + 92u) + index * 80u, taps = LD8U(desc);
    const uint32_t record = HR_PEDAL_CAPTURE_RECORDS + (LD32(c->sp + 16u) & 1u) * 200u;
    const uint32_t length = LD32(desc + 76u), ring = LD32(desc + 68u), apart = LD16U(desc + 2u);
    const uint32_t period = LD32(c->sp + 12u), dest = LD32(c->sp + 8u);
    uint32_t at, bias, mix_shift, round_shift, input_right, head_shift, low = 0, high = 0, kind, back, k;
    struct hr_cpu own;
    void (*layer)(struct hr_cpu *);
    kept_for_caller(c);
    ST32(sp, c->r[2]);                                  /* the dry input, the head's sums and the count, where the pedal keeps them */
    ST32(sp + 4u, LD32(c->sp + 4u));
    at = ring + (position - UDIV(position, length) * length) * 12u;
    ST32(sp + 8u, LD32(c->sp));
    ST32(record + 4u * (taps - 1u), at);                /* the last tap: where the block is in the ring the layer reads */
    if (taps - 1u) {
        const uint32_t back = (length - apart) * 3u, start = ring + apart * 12u;
        k = taps;
        do {                                            /* each tap before it that far back, wrapping at the ring's start */
            at += (at < start ? back : 0u - apart * 3u) << 2;
            ST32(record + 4u * k - 8u, at);
        } while (--k != 1u);
        at = LD32(record + 4u * (taps - 1u));
    }
    ST32(record + 60u, at);
    bias = LD32(desc + 36u);
    mix_shift = LD8S(desc + 8u);
    for (k = 0; k < 3; ++k) {                           /* the mix's beginnings, rounded by half of its shift; the biases */
        uint64_t sum;
        low = LD32(bias + 8u * k);
        high = LD32(bias + 8u * k + 4u);
        sum = PAIR(high, low) + SHL64(1u, mix_shift - 1u);
        ST32(record + 64u + 8u * k, (uint32_t)sum);
        ST32(record + 68u + 8u * k, (uint32_t)(sum >> 32));
        ST32(record + 116u + 4u * k, LD32(desc + 52u + 4u * k));
    }
    ST32(record + 88u, LD32(desc + 44u));
    ST32(record + 92u, LD32(sp));
    ST32(record + 96u, LD32(sp + 4u));
    ST32(record + 100u, dest);
    ST32(record + 104u, LD32(desc + 32u));
    ST32(record + 196u, 1u);
    round_shift = LD8S(desc + 6u);
    ST32(record + 108u, SHL(1u, round_shift - 1u));
    ST32(record + 112u, round_shift);
    ST32(record + 128u, LD32(desc + 12u));
    head_shift = LD8S(desc + 10u);
    ST32(record + 132u, head_shift);
    ST32(record + 136u, head_shift - 1u);
    ST32(record + 140u, mix_shift);
    input_right = LD8S(desc + 9u);
    ST32(record + 144u, input_right);
    ST32(record + 148u, LD8S(desc + 64u));
    ST32(record + 152u, (position - UDIV(position, period) * period) * 12u);
    ST32(record + 156u, period * 12u);
    ST32(record + 160u, LD32(sp + 8u) * 12u);
    ST32(record + 164u, taps);
    ST32(record + 168u, record + taps * 4u);
    ST32(record + 172u, input_right - 1u);
    ST32(record + 176u, 0u - input_right);
    ST32(record + 180u, input_right + 32u);
    ST32(record + 184u, 0u);
    own = *c;
    own.sp = sp;
    own.r[0] = record;
    own.r[1] = desc;
    own.r[2] = LD32(sp + 8u);
    own.r[3] = LD32(sp + 80u);
    own.r[4] = record + 60u;
    own.r[5] = desc;
    own.r[6] = low;
    own.r[7] = high;
    own.r[8] = bias;
    own.r[9] = record;
    own.r[10] = mix_shift;
    own.r[11] = position;
    own.r[12] = taps;
    own.r[13] = period;
    own.r[14] = dest;
    own.r[15] = index;
    own.rets = HR_PEDAL_BACK_capture_live_layer_hr_capture_join_taps;
    f_hr_capture_join_taps(&own);
    layer = f_capture_live_layer_generic;
    back = HR_PEDAL_BACK_capture_live_layer_capture_live_layer_generic;
    if (index == 0) {                                   /* the first layer clears the head's sums */
        own.r[1] = LD32(sp + 8u) * 3u;
        own.r[0] = LD32(sp + 4u);
        own.rets = HR_PEDAL_BACK_capture_live_layer_capture_live_zero;
        f_capture_live_zero(&own);
        if (!LD32(record + 196u))
            goto chosen;
    }
    kind = LD8U(desc + 11u);
    own.r[1] = kind - 1u;
    switch (kind) {
    case 1: layer = f_capture_live_layer6; back = HR_PEDAL_BACK_capture_live_layer_capture_live_layer6; break;
    case 2: layer = f_capture_live_layer6_shift; back = HR_PEDAL_BACK_capture_live_layer_capture_live_layer6_shift; break;
    case 3: layer = f_capture_live_layer15; back = HR_PEDAL_BACK_capture_live_layer_capture_live_layer15; break;
    case 4: layer = f_capture_live_layer15_shift; back = HR_PEDAL_BACK_capture_live_layer_capture_live_layer15_shift; break;
    }
chosen:
    own.r[0] = record;
    own.rets = back;
    layer(&own);
    c->r[0] = own.r[0];                                 /* as the layer leaves them */
    c->r[1] = own.r[1];
    c->r[2] = own.r[2];
    c->r[3] = own.r[3];
}
#define HR_FAST_LIVE_LAYER(x) x(capture_live_layer, live_layer)
#else
#define HR_FAST_LIVE_LAYER(x)
#endif

#ifdef HR_NATIVE_hr_capture_chunks
static void chunks(struct hr_cpu *c)
{
    const uint32_t context = c->r[0], dry = c->r[3], sp = c->sp - 68u, size = LD16U(context + 8u), stop = UMIN(size, c->r[2]);
    uint32_t layer = c->r[1], worker, skip, position, final, next, place;
    struct hr_cpu own;
    kept_these(c, 0x7FF0u, 1);                          /* r4 to r14, the return */
    if (stop <= layer) {
        c->r[0] = size;
        return;
    }
    worker = LD32(c->sp + 8u);
    place = LD32(context + 92u) + layer * 80u + 148u;   /* the next layer's ring, in its description */
    skip = LD32(c->sp + 4u);
    position = LD32(c->sp);
    final = HR_PEDAL_CAPTURE_LAST + ((0u - (worker & 1u)) & 6u) * 4u + 64u;
    own = *c;
    do {
        uint32_t period = 1u, to = final;
        next = layer + 1u;
        if (size - 1u != layer) {
            period = LD32(place + 8u);
            to = LD32(place);
        }
        ST32(sp + 16u, worker);
        ST32(sp + 12u, period);
        ST32(sp + 8u, to);
        ST32(sp + 4u, skip);
        ST32(sp, 64u);
        own.r[0] = context;
        own.r[1] = layer;
        own.r[2] = dry;
        own.r[3] = position;
        own.r[4] = final;
        own.r[5] = size - 1u;
        own.r[6] = next;
        own.r[7] = place;
        own.r[8] = dry;
        own.r[9] = worker;
        own.r[10] = stop;
        own.r[11] = context;
        own.r[12] = skip;
        own.r[13] = 64u;
        own.r[14] = position;
        own.sp = sp;
        own.rets = HR_PEDAL_BACK_hr_capture_chunks_capture_live_layer;
        f_capture_live_layer(&own);
        place += 80u;
        layer = next;
    } while (next < stop);
    c->r[0] = own.r[0];                                 /* as the last layer leaves them */
    c->r[1] = next;
    c->r[2] = own.r[2];
    c->r[3] = own.r[3];
}
#define HR_FAST_CHUNKS(x) x(hr_capture_chunks, chunks)
#else
#define HR_FAST_CHUNKS(x)
#endif

#define HR_FAST_DRIVER(x) HR_FAST_RECHANNEL3(x) HR_FAST_JOIN_TAPS(x) HR_FAST_LIVE_LAYER(x) HR_FAST_CHUNKS(x)

#define HR_FAST_EFFECTS(x) HR_FAST_CASCADE(x) HR_FAST_SPLIT(x) HR_FAST_RESAMPLE(x) HR_FAST_MIX(x) HR_FAST_SECTIONS(x) HR_FAST_ONE_POLE(x) \
    HR_FAST_READ_RATE(x) HR_FAST_PEAK(x) HR_FAST_SHIFT(x) HR_FAST_GAIN_SHIFT(x) HR_FAST_CONVERT(x) HR_FAST_STAGE_COPY(x) \
    HR_FAST_GAIN_RAMP(x) HR_FAST_GAIN_SCALE(x) HR_FAST_GAIN_CLIP(x) HR_FAST_REMOVAL_PEAK(x) HR_FAST_TAP(x) HR_FAST_DOWN4(x) HR_FAST_UP4(x) \
    HR_FAST_DOWN5(x) HR_FAST_UP5(x) HR_FAST_REMOVAL(x) HR_FAST_GAIN(x) HR_FAST_RING_WRITE(x) \
    HR_FAST_SHIFT_LEFT(x) HR_FAST_STAGE_MIX(x) HR_FAST_BIQUAD(x) HR_FAST_HIGH_PASS(x) HR_FAST_DYNAMICS(x) \
    HR_FAST_HIGH_PASS_SWITCH(x) HR_FAST_RESAMPLING_DOWN(x) HR_FAST_RESAMPLING_UP(x) HR_FAST_UPSAMPLE(x) \
    HR_FAST_DELAY_LINE(x) HR_FAST_CUBIC_DRIVE(x) HR_FAST_TILT_DRIVE(x) HR_FAST_SCALED_CLIP(x)

/* Each function of the application that this file does, and what does it here. */
#define HR_FAST_LIST(x) x(capture_live_layer6, layer6) x(capture_live_layer6_shift, layer6_shift) x(capture_live_layer15, layer15) \
    x(capture_live_layer15_shift, layer15_shift) HR_FAST_HEAD(x) HR_FAST_COPY(x) HR_FAST_DRIVER(x) HR_FAST_EFFECTS(x)

#ifndef HR_FAST_CHECK
#define PLAIN(name, mine) void f_##name(struct hr_cpu *c) { mine(c); }
HR_FAST_LIST(PLAIN)
#else
/* The check: the translation and this file on the same memory, and everything they leave compared. The pedal's RAM is what a
 * function can write; the flags are left out (no caller reads them behind a call). */
enum { RAM = 0x01C00000u, RAM_END = 0x02000000u };

/* A function of this file that calls another one is checked around the inner one's check: each depth has its own copies. */
enum { DEPTHS = 4 };
static int depth;

static void twice_at(struct hr_cpu *c, void (*translated)(struct hr_cpu *), void (*mine)(struct hr_cpu *), const char *name, uint8_t *before, uint8_t *theirs);

static void twice(struct hr_cpu *c, void (*translated)(struct hr_cpu *), void (*mine)(struct hr_cpu *), const char *name, unsigned long *calls)
{
    static uint8_t *before[DEPTHS], *theirs[DEPTHS];
    if (*calls >= (unsigned long)HR_FAST_CHECK || depth == DEPTHS) {
        mine(c);
        return;
    }
    ++*calls;
    if (!before[depth] && (!(before[depth] = malloc(RAM_END - RAM)) || !(theirs[depth] = malloc(RAM_END - RAM)))) {
        hr_fault(c, "no room for the check of this machine's own functions");
        return;
    }
    ++depth;
    twice_at(c, translated, mine, name, before[depth - 1], theirs[depth - 1]);
    --depth;
}

static void twice_at(struct hr_cpu *c, void (*translated)(struct hr_cpu *), void (*mine)(struct hr_cpu *), const char *name, uint8_t *before, uint8_t *theirs)
{
    static char why[400];
    struct hr_cpu was = *c, they;
    uint32_t k, first = 0, differ = 0;
    int length;
    memcpy(before, hr_memory + RAM, RAM_END - RAM);
    translated(c);
    they = *c;
    memcpy(theirs, hr_memory + RAM, RAM_END - RAM);
    memcpy(hr_memory + RAM, before, RAM_END - RAM);
    *c = was;
    mine(c);
    if (memcmp(theirs, hr_memory + RAM, RAM_END - RAM) || memcmp(they.r, c->r, sizeof they.r) || they.sp != c->sp) {
        /* where: the first word of the RAM that differs and how many bytes do, then each register that differs */
        for (k = 0; k < RAM_END - RAM; ++k)
            if (theirs[k] != hr_memory[RAM + k] && !differ++)
                first = k & ~3u;
        length = snprintf(why, sizeof why, "%s: this machine's own form differs from the translation", name);
        if (differ && length < (int)sizeof why) {
            uint32_t ours, translation;
            memcpy(&ours, hr_memory + RAM + first, 4);
            memcpy(&translation, theirs + first, 4);
            length += snprintf(why + length, sizeof why - (size_t)length, "; %u bytes, the first word at %#x: %#x here, %#x translated",
                               differ, RAM + first, ours, translation);
        }
        for (k = 0; k < 16 && length < (int)sizeof why; ++k)
            if (they.r[k] != c->r[k])
                length += snprintf(why + length, sizeof why - (size_t)length, "; r%u %#x here, %#x translated", k, c->r[k], they.r[k]);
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
