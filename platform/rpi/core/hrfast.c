/* The layers of the capture's engine as C of this machine's own.
 *
 * Nine tenths of a block's time are in four functions of the application: a layer of the capture's network with six or with
 * fifteen taps, each in two forms. The translator leaves those four to this file (tools/lift_listing.py --native; the names are
 * in tools/lift_base_pedal.py) and writes its own translation of each beside them as NAME_translated. What is here does what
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
 * three sums are where the time is: on a machine with NEON a sample's values are put side by side and four of them are taken
 * at a time with their twelve weights (sums(), below); -DHR_FAST_PLAIN leaves that out.
 *
 * Where the numbers stand in the layer's record (the pedal's address in r0) is said below, as the pedal's code reads them.
 *
 * Built with -DHR_FAST_CHECK=N, the first N calls of each function are done twice, on the same memory: by the translation and
 * by this file. Any byte of the pedal's RAM or any register that differs stops the pedal with the function's name
 * (hr_fault). That is how this file is checked: make ... FAST_CHECK=20000, then a run over some sound. HyperRig code. */
#include <stdint.h>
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

/* The three sums of a sample with NEON: `count` values side by side, each times its three weights, which stand value by value.
 * Four values are taken at a time: behind the last value stand zeros up to the next four, whose weights are read and count
 * for nothing. */
#if defined(__aarch64__) && !defined(HR_FAST_PLAIN)
#define HR_FAST_VECTORS
#include <arm_neon.h>
static inline void sums(const half *w, const int32_t *x, int count, uint64_t sum[3])
{
    int64x2_t low0 = vdupq_n_s64(0), low1 = low0, low2 = low0, high0 = low0, high1 = low0, high2 = low0;
    int i;
    for (i = 0; i < count; i += 4, w += 12) {
        const int16x4x3_t weights = vld3_s16((const int16_t *)w);     /* for four values: their weights for the first sum, the second, the third */
        const int32x4_t v = vld1q_s32(x + i);
        const int32x4_t w0 = vmovl_s16(weights.val[0]), w1 = vmovl_s16(weights.val[1]), w2 = vmovl_s16(weights.val[2]);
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
    int32_t x[48] = { 0 };                              /* a sample's values side by side: the taps', then the conditioning one */
#endif
    int k;
    for (k = 0; k < 12; ++k)                            /* the registers the pedal's function keeps for its caller, on the pedal's stack as there */
        ST32(sp + 4u * (uint32_t)k, c->r[4 + k]);
    ST32(sp + 48u, c->rets);
    for (k = 0; k < taps; ++k)
        tap[k] = (const word *)(m + AT(TAP + 4 * k));
    do {
        const uint32_t sample = done / 4u;              /* words into each tap */
        uint64_t sum[3] = { round, round, round };
        uint8_t *to, *mirror;
        const word *input;
        int j;
#ifdef HR_FAST_VECTORS
        for (k = 0; k < taps; ++k)
            memcpy(x + 3 * k, tap[k] + sample, 12);
        x[3 * taps] = (int32_t)SAR((uint32_t)*condition++, condition_scale);
        sums(weights, x, 3 * taps + 1, sum);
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

#ifndef HR_FAST_CHECK
void f_capture_live_layer6(struct hr_cpu *c) { layer(c, 6, 0); }
void f_capture_live_layer6_shift(struct hr_cpu *c) { layer(c, 6, 1); }
void f_capture_live_layer15(struct hr_cpu *c) { layer(c, 15, 0); }
void f_capture_live_layer15_shift(struct hr_cpu *c) { layer(c, 15, 1); }
#else
/* The check: the translation and this file on the same memory, and everything they leave compared. The pedal's RAM is what a
 * function can write; the flags are left out (no caller reads them behind a call). */
enum { RAM = 0x01C00000u, RAM_END = 0x02000000u };

static void twice(struct hr_cpu *c, void (*translated)(struct hr_cpu *), int taps, int second_form, const char *name, unsigned long *calls)
{
    static uint8_t *before, *theirs;
    struct hr_cpu was = *c, they;
    if (*calls >= (unsigned long)HR_FAST_CHECK) {
        layer(c, taps, second_form);
        return;
    }
    ++*calls;
    if (!before && (!(before = malloc(RAM_END - RAM)) || !(theirs = malloc(RAM_END - RAM)))) {
        hr_fault(c, "no room for the check of the capture's layers");
        return;
    }
    memcpy(before, hr_memory + RAM, RAM_END - RAM);
    translated(c);
    they = *c;
    memcpy(theirs, hr_memory + RAM, RAM_END - RAM);
    memcpy(hr_memory + RAM, before, RAM_END - RAM);
    *c = was;
    layer(c, taps, second_form);
    if (memcmp(theirs, hr_memory + RAM, RAM_END - RAM) || memcmp(they.r, c->r, sizeof they.r) || they.sp != c->sp)
        hr_fault(c, name);
}

static unsigned long checked[4];
void f_capture_live_layer6(struct hr_cpu *c) { twice(c, f_capture_live_layer6_translated, 6, 0, "capture_live_layer6: this machine's own form differs from the translation", &checked[0]); }
void f_capture_live_layer6_shift(struct hr_cpu *c) { twice(c, f_capture_live_layer6_shift_translated, 6, 1, "capture_live_layer6_shift: this machine's own form differs from the translation", &checked[1]); }
void f_capture_live_layer15(struct hr_cpu *c) { twice(c, f_capture_live_layer15_translated, 15, 0, "capture_live_layer15: this machine's own form differs from the translation", &checked[2]); }
void f_capture_live_layer15_shift(struct hr_cpu *c) { twice(c, f_capture_live_layer15_shift_translated, 15, 1, "capture_live_layer15_shift: this machine's own form differs from the translation", &checked[3]); }

/* How many calls of each were compared: for the tool that reports the check. */
void hr_fast_checked(unsigned long counts[4])
{
    memcpy(counts, checked, sizeof checked);
}
#endif
