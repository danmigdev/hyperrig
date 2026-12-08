/* The hand-written functions of core/hrfast.c against their translation, on records made up here.
 *
 *     hr_fast_try [TRIALS [SEED]]
 *
 * Runs over sound reach the capture's functions only as the capture calls them: 64 samples a turn, rings much larger than a
 * turn, the numbers of one network. This program makes up the records instead, with what such runs never give: counts that
 * are no multiple of four, rings that wrap several times within a call, every kind of mirror mark, shift counts up to 255,
 * values that do not fit 32 bits when summed, and data that the function writes while it reads them (where hrfast.c has to go
 * sample by sample as the pedal does). It is built with core/hrfast.c checking every call (make ... fast-try): each call is done
 * by the translation and by hrfast.c on the same memory, and every byte of the pedal's RAM and every register is compared.
 * It stops at the first difference and says the trial and its record. A run on this machine: no pedal, no sound. HyperRig code. */
#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "hr_lift.h"
#include "lifted.h"
#include "hr_pedal_table.h"
#include "hrpedal.h"

enum {
    RAM = 0x01C00000u, RAM_END = 0x02000000u,
    AREA = 0x01D00000u, AREA_END = 0x01FD0000u,         /* where the made-up data lie */
    RECORD = 0x01FE0000u, STACK = 0x01FF0000u           /* the record, and the stack the function keeps its caller's registers on */
};

static uint64_t seed = 0x9E3779B97F4A7C15u;

static uint64_t next(void)                              /* xorshift64* */
{
    seed ^= seed >> 12;
    seed ^= seed << 25;
    seed ^= seed >> 27;
    return seed * 0x2545F4914F6CDD1Du;
}

static uint32_t below(uint32_t n) { return n ? (uint32_t)(next() % n) : 0u; }
static int chance(unsigned percent) { return below(100) < percent; }

/* A number of the kind the capture has, or one of any size, or one at the edges. */
static uint32_t value(void)
{
    switch (below(6)) {
    case 0: return (uint32_t)next();
    case 1: return chance(50) ? 0x7FFFFFFFu - below(4) : 0x80000000u + below(4);
    case 2: return 0;
    default: {
        const uint32_t bits = 1u + below(28);
        const int32_t v = (int32_t)(below(1u << bits)) - (int32_t)(1u << (bits - 1u));
        return (uint32_t)v;
    }
    }
}

static uint32_t weight(void)                            /* a 16-bit weight */
{
    return chance(15) ? (chance(50) ? 0x7FFFu : 0x8000u) : (uint32_t)(uint16_t)next();
}

static uint32_t shift(void)                             /* a shift count: mostly what a network has, sometimes anything the pedal takes */
{
    return chance(85) ? below(41) : chance(50) ? below(256) : (uint32_t)next();
}

static uint32_t top;                                    /* the next free place of AREA */

static uint32_t take(uint32_t bytes)
{
    const uint32_t at = top + 4u * below(8);
    top = at + ((bytes + 3u) & ~3u);
    return at;
}

static void fill(uint32_t at, uint32_t bytes, int halves)
{
    uint32_t k;
    for (k = 0; k + 4u <= bytes; k += 4)
        ST32(at + k, halves ? weight() | weight() << 16 : value());
}

static uint32_t inside(uint32_t at, uint32_t bytes)    /* a word's place within [at, at + bytes) */
{
    return at + 4u * below(bytes / 4u ? bytes / 4u : 1u);
}

static void registers(struct hr_cpu *c, uint32_t r0, uint32_t r1, uint32_t r2)
{
    int k;
    for (k = 0; k < 16; ++k)
        c->r[k] = (uint32_t)next();
    c->r[0] = r0;
    c->r[1] = r1;
    c->r[2] = r2;
    c->sp = STACK;
    c->rets = (uint32_t)next();
    c->fc = below(2);
    c->fz = below(2);
}

/* --- a layer's record (core/hrfast.c has what each word is) --- */
static int layer(struct hr_cpu *c, int taps, char *what, size_t room)
{
    const uint32_t samples = chance(30) ? 64u : chance(50) ? 1u + below(9) : 1u + below(140);
    const uint32_t count = 12u * samples;
    const uint32_t size = chance(85) ? 12u * (1u + (chance(30) ? below(8) : below(200))) : 4u * (1u + below(600));
    const uint32_t start = chance(90) ? 12u * below(size / 12u ? size / 12u : 1u) : 4u * below(size / 4u + 8u);
    const uint32_t spread = 3u * 4u * (1u + below(64));  /* how far apart the taps look back */
    const uint32_t source = take(count + spread * (uint32_t)taps + 64u);
    const uint32_t weights = take(2u * (9u * (uint32_t)taps + 3u) + 4u), mix = take(20u);
    const uint32_t condition = take(4u * samples + 16u), head = take(count + 16u);
    const uint32_t ring = take(start + count + 2u * size + 64u);
    uint32_t mirror, k, kind = 0;
    fill(source, count + spread * (uint32_t)taps + 64u, 0);
    fill(weights, 2u * (9u * (uint32_t)taps + 3u) + 4u, 1);
    fill(mix, 20u, 1);
    fill(condition, 4u * samples + 16u, 0);
    fill(head, count + 16u, 0);
    fill(ring, start + count + 2u * size + 64u, 0);
    switch (below(6)) {                                 /* the mirror mark: none, within the ring, its end, beyond it, a negative number */
    case 0: mirror = 0; break;
    case 1: mirror = 12u * below(size / 12u + 1u); break;
    case 2: mirror = size; break;
    case 3: mirror = size + 4u * below(1000); break;
    case 4: mirror = (uint32_t)-(int32_t)(1u + below(1000)); break;
    default: mirror = below(size + 12u); break;
    }
    for (k = 0; k < 64; k += 4)
        ST32(RECORD + k, 0);
    for (k = 0; k < (uint32_t)taps; ++k)               /* the taps look into one ring of the layer before, each further back; the last is the input */
        ST32(RECORD + 4u * k, source + spread * ((uint32_t)taps - 1u - k));
    for (k = 0; k < 6; ++k)
        ST32(RECORD + 64u + 4u * k, value());           /* the mix's three 64-bit beginnings */
    ST32(RECORD + 88, weights);
    ST32(RECORD + 92, condition);
    ST32(RECORD + 96, head);
    ST32(RECORD + 100, ring);
    ST32(RECORD + 104, mix);
    ST32(RECORD + 108, value());                        /* round */
    ST32(RECORD + 112, shift() + (chance(50) ? 0u : 20u));
    ST32(RECORD + 116, value());
    ST32(RECORD + 120, value());
    ST32(RECORD + 124, value());
    ST32(RECORD + 128, chance(70) ? below(1u << 24) : value());     /* slope */
    ST32(RECORD + 132, shift());
    ST32(RECORD + 136, value());
    ST32(RECORD + 140, shift());
    ST32(RECORD + 144, chance(30) ? (uint32_t)-(int32_t)(1u + below(40)) : shift());     /* below 0: the input as a pair of words */
    ST32(RECORD + 148, shift());
    ST32(RECORD + 152, start);
    ST32(RECORD + 156, size);
    ST32(RECORD + 160, count);
    for (k = 164; k < 172; k += 4)
        ST32(RECORD + k, value());
    ST32(RECORD + 172, shift());
    ST32(RECORD + 176, shift());
    ST32(RECORD + 180, shift());
    ST32(RECORD + 184, mirror);
    ST32(RECORD + 188, value());
    ST32(RECORD + 192, value());
    if (chance(20)) {                                   /* what the layer writes lies where it reads */
        kind = 1u + below(6);
        switch (kind) {
        case 1: ST32(RECORD + 96, inside(source, count + spread * (uint32_t)taps)); break;     /* the head's sums on the taps */
        case 2: ST32(RECORD + 100, inside(source, count + spread * (uint32_t)taps)); break;    /* the ring on the taps */
        case 3: ST32(RECORD + 96, inside(condition, 4u * samples)); break;
        case 4: ST32(RECORD + 100, inside(weights, 2u * (9u * (uint32_t)taps + 3u)) - 4u * below(8)); break;
        case 5: ST32(RECORD + 100, inside(mix, 20u) - 4u * below(4)); break;
        default: ST32(RECORD + 96, inside(ring, start + 2u * size)); break;                    /* the head's sums on the ring */
        }
    }
    snprintf(what, room, "taps=%d samples=%u size=%u start=%u mirror=%d spread=%u overlap=%u scale=%u input_right=%d; source %#x weights %#x"
             " mix %#x condition %#x head %#x ring %#x", taps, samples, size, start, (int32_t)mirror, spread, kind, LD32(RECORD + 112),
             (int32_t)LD32(RECORD + 144), source, weights, mix, condition, LD32(RECORD + 96), LD32(RECORD + 100));
    registers(c, RECORD, (uint32_t)next(), (uint32_t)next());
    return top < AREA_END;
}

/* --- the head's record --- */
static int head(struct hr_cpu *c, char *what, size_t room)
{
    const uint32_t count = chance(30) ? 64u : 1u + below(140);
    const uint32_t size = chance(85) ? 12u * (1u + (chance(30) ? below(8) : below(300))) : 4u * (1u + below(900));
    const uint32_t at = chance(90) ? 12u * below(size / 12u ? size / 12u : 1u) : 4u * below(size / 4u + 8u);
    const uint32_t taps = 1u + below(chance(50) ? 64u : 400u);
    const uint32_t back = 4u * below(size / 4u + 1u);
    const uint32_t in = take(12u * count + 16u), weights = take(2u * taps + 4u), out = take(4u * count + 16u);
    const uint32_t ring = take(at + 12u * count + 2u * size + 4u * taps + 64u);
    uint32_t mirror, kind = 0, k;
    fill(in, 12u * count + 16u, 0);
    fill(weights, 2u * taps + 4u, 1);
    fill(out, 4u * count + 16u, 0);
    fill(ring, at + 12u * count + 2u * size + 4u * taps + 64u, 0);
    switch (below(5)) {
    case 0: mirror = 0; break;
    case 1: mirror = 12u * below(size / 12u + 1u); break;
    case 2: mirror = size + 4u * below(1000); break;
    case 3: mirror = (uint32_t)-(int32_t)(1u + below(1000)); break;
    default: mirror = below(size + 12u); break;
    }
    for (k = 0; k < 64; k += 4)
        ST32(RECORD + k, 0);
    ST32(RECORD + 0, in);
    ST32(RECORD + 4, ring);
    ST32(RECORD + 8, at);
    ST32(RECORD + 12, size);
    ST32(RECORD + 16, mirror);
    ST32(RECORD + 20, back);
    ST32(RECORD + 24, weights);
    ST32(RECORD + 28, out);
    ST32(RECORD + 32, count);
    ST32(RECORD + 36, taps);
    ST32(RECORD + 40, value());
    ST32(RECORD + 44, shift() + (chance(50) ? 0u : 16u));
    ST32(RECORD + 48, value());
    ST32(RECORD + 52, value());
    if (chance(15)) {                                   /* the output lies on the ring, the input or the weights */
        kind = 1u + below(3);
        ST32(RECORD + 28, kind == 1 ? inside(ring, at + 2u * size) : kind == 2 ? inside(in, 12u * count) : inside(weights, 2u * taps));
    }
    snprintf(what, room, "count=%u size=%u at=%u mirror=%d back=%u taps=%u overlap=%u shift=%u", count, size, at, (int32_t)mirror, back,
             taps, kind, LD32(RECORD + 44));
    registers(c, RECORD, (uint32_t)next(), (uint32_t)next());
    return top < AREA_END;
}

/* --- a copy of words: r2 words from r1 to r0 --- */
static int copy(struct hr_cpu *c, char *what, size_t room)
{
    const uint32_t count = chance(10) ? 0u : chance(50) ? below(16) : below(400);
    const uint32_t from = take(4u * count + 4u * 400u + 16u), to = chance(40) ? from + 4u * below(count + 2u) - (chance(50) ? 0u : 4u * below(count + 1u)) : take(4u * count + 16u);
    fill(from, 4u * count + 4u * 400u + 16u, 0);
    snprintf(what, room, "count=%u to-from=%d", count, (int32_t)(to - from));
    registers(c, to, from, count);
    return top < AREA_END;
}

/* --- three all-pass filters in a row: the samples, three delay lines to read and three to write, the count, three gains --- */
static int cascade(struct hr_cpu *c, char *what, size_t room)
{
    const uint32_t count = chance(30) ? 128u : 1u + below(chance(50) ? 9u : 300u);
    const uint32_t samples = take(4u * count + 16u), lines = take(4u * (6u * count + 64u));
    uint32_t k, kind = 0;
    fill(samples, 4u * count + 16u, 0);
    fill(lines, 4u * (6u * count + 64u), 0);
    for (k = 0; k < 64; k += 4)
        ST32(RECORD + k, 0);
    ST32(RECORD + 0, samples);
    for (k = 0; k < 3; ++k) {
        ST32(RECORD + 4u + 4u * k, lines + 4u * (2u * k * count + below(16)));            /* where each filter reads */
        ST32(RECORD + 16u + 4u * k, lines + 4u * ((2u * k + 1u) * count + below(16)));    /* and writes */
    }
    if (chance(25)) {                                   /* a filter writes where it, or the next, reads: the pedal's order counts */
        kind = 1u + below(3);
        ST32(RECORD + 16u + 4u * (kind - 1u), LD32(RECORD + 4u + 4u * (kind % 3u)) + 4u * below(4));
    }
    ST32(RECORD + 28, count);
    for (k = 0; k < 3; ++k)
        ST32(RECORD + 32u + 4u * k, chance(15) ? (chance(50) ? 0x7FFFFFFFu : 0x80000000u) : (uint32_t)next());
    snprintf(what, room, "count=%u overlap=%u gains %#x %#x %#x", count, kind, LD32(RECORD + 32), LD32(RECORD + 36), LD32(RECORD + 40));
    registers(c, RECORD, (uint32_t)next(), (uint32_t)next());
    return top < AREA_END;
}

static uint32_t gain(void)                              /* a Q31 gain: any, or one at the edges */
{
    return chance(15) ? (chance(50) ? 0x7FFFFFFFu : 0x80000000u) : (uint32_t)next();
}

/* --- a filter that splits: the first input, the rest, the count, B, A, the state, the second input, the sum, G --- */
static int split(struct hr_cpu *c, char *what, size_t room)
{
    const uint32_t count = chance(10) ? 0u : chance(30) ? 128u : below(chance(50) ? 9u : 300u);
    const uint32_t data = take(4u * (4u * count + 64u));
    uint32_t k, overlap = 0;
    fill(data, 4u * (4u * count + 64u), 0);
    for (k = 0; k < 40; k += 4)
        ST32(RECORD + k, 0);
    ST32(RECORD + 0, data + 4u * below(16));                            /* the first input (read one sample beyond) */
    ST32(RECORD + 4, data + 4u * (count + 17u + below(8)));             /* the rest */
    ST32(RECORD + 24, data + 4u * (2u * count + 26u + below(8)));       /* the second input */
    ST32(RECORD + 28, data + 4u * (3u * count + 35u + below(8)));       /* the sum */
    if (chance(30)) {                                   /* an output over an input: the pedal's order counts */
        overlap = 1u + below(4);
        if (overlap == 1)
            ST32(RECORD + 4, LD32(RECORD + 24));                            /* the rest in place of the second input */
        else if (overlap == 2)
            ST32(RECORD + 28, LD32(RECORD + 24));                           /* the sum in place of the second input */
        else if (overlap == 3)
            ST32(RECORD + 28, LD32(RECORD + 0) + 4u * below(3));            /* the sum over the first input, at or ahead of it */
        else
            ST32(RECORD + 4, LD32(RECORD + 0) + 4u * below(3));             /* the rest over the first input */
    }
    ST32(RECORD + 8, count);
    ST32(RECORD + 12, gain());
    ST32(RECORD + 16, gain());
    ST32(RECORD + 20, value());
    ST32(RECORD + 32, gain());
    snprintf(what, room, "count=%u overlap=%u b=%#x a=%#x state=%#x g=%#x", count, overlap, LD32(RECORD + 12), LD32(RECORD + 16),
             LD32(RECORD + 20), LD32(RECORD + 32));
    registers(c, RECORD, (uint32_t)next(), (uint32_t)next());
    return top < AREA_END;
}

/* --- a change of rate: the input, the output, the count, the position, the step, B, A, the state, the kind --- */
static int resample(struct hr_cpu *c, char *what, size_t room)
{
    const uint32_t count = chance(10) ? 0u : chance(30) ? 128u : below(chance(50) ? 9u : 300u), interpolate = chance(60);
    const uint32_t in = take(4u * 65544u), out = chance(15) ? in + 4u * below(8) : take(4u * count + 16u);
    uint32_t k;
    fill(in, 4u * (count + 64u), 0);                    /* the plain kind reads these */
    for (k = 0; k < 64; ++k)                            /* the interpolating kind reads anywhere in its 256 KB: some of it filled */
        ST32(in + 4u * below(65544u), value());
    for (k = 0; k < 40; k += 4)
        ST32(RECORD + k, 0);
    ST32(RECORD + 0, in);
    ST32(RECORD + 4, out);
    ST32(RECORD + 8, count);
    ST32(RECORD + 12, chance(50) ? below(8u << 16) : (uint32_t)next());
    ST32(RECORD + 16, chance(50) ? below(3u << 16) : (uint32_t)next());
    ST32(RECORD + 20, gain());
    ST32(RECORD + 24, gain());
    ST32(RECORD + 28, value());
    ST32(RECORD + 32, interpolate ? (chance(50) ? 1u : (uint32_t)next() | 1u) : 0u);
    snprintf(what, room, "count=%u interpolate=%#x out-in=%d position=%#x step=%#x b=%#x a=%#x", count, LD32(RECORD + 32), (int32_t)(out - in),
             LD32(RECORD + 12), LD32(RECORD + 16), LD32(RECORD + 20), LD32(RECORD + 24));
    registers(c, RECORD, (uint32_t)next(), (uint32_t)next());
    return top < AREA_END;
}

/* --- eight lines mixed: the lines (a line every 256 bytes), the stream, the count, A, the last sample, the state, the gain, the step --- */
static int mix(struct hr_cpu *c, char *what, size_t room)
{
    const uint32_t count = chance(10) ? 0u : chance(40) ? 64u : below(65u);
    const uint32_t lines = take(2048u + 256u), stream = chance(15) ? lines + 4u * below(512u) : take(4u * count + 16u);
    uint32_t k;
    fill(lines, 2048u + 256u, 0);
    fill(stream, 4u * count + 16u, 0);
    for (k = 0; k < 40; k += 4)
        ST32(RECORD + k, 0);
    ST32(RECORD + 0, lines);
    ST32(RECORD + 4, stream);
    ST32(RECORD + 8, count);
    ST32(RECORD + 12, gain());
    ST32(RECORD + 16, value());
    ST32(RECORD + 20, value());
    ST32(RECORD + 24, chance(50) ? below(1u << 17) : (uint32_t)next());
    ST32(RECORD + 28, chance(50) ? below(64u) : (uint32_t)next());
    snprintf(what, room, "count=%u stream-lines=%d a=%#x gain=%#x step=%#x", count, (int32_t)(stream - lines), LD32(RECORD + 12),
             LD32(RECORD + 24), LD32(RECORD + 28));
    registers(c, RECORD, (uint32_t)next(), (uint32_t)next());
    return top < AREA_END;
}

/* --- first-order sections in a row: the samples, the states, the count, the sections, G --- */
static int sections(struct hr_cpu *c, char *what, size_t room)
{
    const uint32_t count = chance(10) ? 0u : chance(30) ? 128u : below(chance(50) ? 9u : 300u), many = chance(10) ? 0u : 1u + below(6);
    const uint32_t samples = take(4u * count + 16u), states = chance(10) ? samples + 4u * below(count + 1u) : take(16u * many + 16u);
    fill(samples, 4u * count + 16u, 0);
    if (states >= samples + 4u * count + 16u || states < samples)
        fill(states, 16u * many + 16u, 0);
    ST32(RECORD + 0, samples);
    ST32(RECORD + 4, states);
    ST32(RECORD + 8, count);
    ST32(RECORD + 12, many);
    ST32(RECORD + 16, gain());
    snprintf(what, room, "count=%u sections=%u states-samples=%d g=%#x", count, many, (int32_t)(states - samples), LD32(RECORD + 16));
    registers(c, RECORD, (uint32_t)next(), (uint32_t)next());
    return top < AREA_END;
}

/* --- a one-pole filter: the input, the output, the count, B (at 20), A (at 24), the state (at 28) --- */
static int one_pole(struct hr_cpu *c, char *what, size_t room)
{
    const uint32_t count = chance(10) ? 0u : chance(30) ? 128u : below(chance(50) ? 9u : 300u);
    const uint32_t in = take(4u * count + 16u), out = chance(20) ? in + 4u * below(3) : take(4u * count + 16u);
    uint32_t k;
    fill(in, 4u * count + 16u, 0);
    for (k = 0; k < 40; k += 4)
        ST32(RECORD + k, (uint32_t)next());             /* the words it does not read hold anything */
    ST32(RECORD + 0, in);
    ST32(RECORD + 4, out);
    ST32(RECORD + 8, count);
    ST32(RECORD + 20, gain());
    ST32(RECORD + 24, gain());
    ST32(RECORD + 28, value());
    snprintf(what, room, "count=%u out-in=%d b=%#x a=%#x", count, (int32_t)(out - in), LD32(RECORD + 20), LD32(RECORD + 24));
    registers(c, RECORD, (uint32_t)next(), (uint32_t)next());
    return top < AREA_END;
}

/* --- a ring's reader: the record of rings, the ring, N, the target; on the stack the scale and where the answer goes --- */
static int read_rate(struct hr_cpu *c, char *what, size_t room)
{
    static const uint32_t ns[] = { 32u, 64u, 16u, 48u, 128u, 0u, 1u, 0xFFFFFFFFu };
    const uint32_t base = take(4u * 100u), out = take(16u), ring = below(20), n = chance(70) ? ns[below(2)] : chance(50) ? ns[2u + below(6)] : (uint32_t)next();
    uint32_t k;
    for (k = 0; k < 100; ++k)
        ST32(base + 4u * k, k < 20 ? 1u + below(4096) : chance(50) ? below(1u << 24) : (uint32_t)next());
    registers(c, base, ring, n);
    c->r[3] = chance(50) ? below(1u << 20) : (uint32_t)next();
    ST32(STACK, chance(50) ? below(512) : (uint32_t)next());
    ST32(STACK + 4u, out);
    snprintf(what, room, "ring=%u n=%#x target=%#x scale=%#x", ring, n, c->r[3], LD32(STACK));
    return top < AREA_END;
}

/* --- a block of 128 samples, in place or into another: the peak, the shift right, the shift into another --- */
static int block(struct hr_cpu *c, int kind, char *what, size_t room)
{
    const uint32_t from = take(512u + 64u), to = kind == 2 ? (chance(25) ? from + 4u * below(8) - (chance(50) ? 0u : 4u * below(8)) : take(512u + 64u)) : from;
    const uint32_t by = chance(70) ? below(32) : below(256);
    fill(from, 512u + 64u, 0);
    snprintf(what, room, "shift=%u to-from=%d", by, (int32_t)(to - from));
    if (kind == 0)
        registers(c, from, (uint32_t)next(), (uint32_t)next());
    else if (kind == 1)
        registers(c, from, by, (uint32_t)next());
    else
        registers(c, to, from, by);
    return top < AREA_END;
}

/* --- the converter's frames into a block: the block, the frames, the count --- */
static int convert(struct hr_cpu *c, char *what, size_t room)
{
    const uint32_t count = chance(5) ? (uint32_t)next() | 0x80000000u : chance(30) ? 128u : below(chance(50) ? 9u : 300u);
    const uint32_t frames = (int32_t)count > 0 ? count : 0u, from = take(8u * frames + 16u), to = chance(10) ? from + 4u * below(4) : take(4u * frames + 16u);
    fill(from, 8u * frames + 16u, 0);
    snprintf(what, room, "count=%d to-from=%d", (int32_t)count, (int32_t)(to - from));
    registers(c, to, from, count);
    return top < AREA_END;
}

/* --- a copy of words: to, from, count (the copy may run over what it reads) --- */
static int stage_copy(struct hr_cpu *c, char *what, size_t room)
{
    const uint32_t count = chance(10) ? 0u : chance(50) ? below(16) : below(400);
    const uint32_t from = take(4u * count + 64u), to = chance(30) ? from + 4u * below(8) - (chance(50) ? 0u : 4u * below(8)) : take(4u * count + 16u);
    fill(from, 4u * count + 64u, 0);
    snprintf(what, room, "count=%u to-from=%d", count, (int32_t)(to - from));
    registers(c, to, from, count);
    return top < AREA_END;
}

/* --- a block's gain: to, from, and for the ramp the start and the step with the shift on the stack, for the scale the gain and
 * the shift; for the clip a block near the 24 bits' edges; for the peak any block --- */
static int gain_block(struct hr_cpu *c, int kind, char *what, size_t room)
{
    const uint32_t from = take(512u + 64u), to = kind < 2 && chance(30) ? from + 4u * below(4) - (chance(50) ? 0u : 4u * below(4)) : kind < 2 ? take(512u + 64u) : from;
    const uint32_t by = chance(70) ? below(32) : below(256);
    uint32_t k;
    fill(from, 512u + 64u, 0);
    if (kind == 2)                                      /* the clip: values about the edges of 24 bits */
        for (k = 0; k < 128; ++k)
            ST32(from + 4u * k, chance(50) ? (uint32_t)(0x800000 + (int32_t)below(5) - 2) * (chance(50) ? 1u : 0xFFFFFFFFu) : value());
    if (kind == 0) {
        registers(c, to, from, (uint32_t)next());
        c->r[3] = chance(50) ? below(1u << 12) : (uint32_t)next();
        ST32(STACK, by);
    } else if (kind == 1)
        registers(c, to, from, chance(50) ? below(1u << 17) : (uint32_t)next());
    else
        registers(c, from, (uint32_t)next(), (uint32_t)next());
    if (kind == 1)
        c->r[3] = by;
    snprintf(what, room, "kind=%d to-from=%d shift=%u r2=%#x r3=%#x", kind, (int32_t)(to - from), by, c->r[2], c->r[3]);
    return top < AREA_END;
}

/* --- the sound task's tap: which tap, from; the state's byte at 25 and its buffer at 456, 460, 464 --- */
static int tap(struct hr_cpu *c, char *what, size_t room)
{
    const uint32_t buffer = take(4u * 600u), from = take(4u * 200u), end = below(600), filled = chance(20) ? end + below(4) : below(end + 1u);
    const uint32_t which = below(4);
    fill(from, 4u * 200u, 0);
    ST8(HR_PEDAL_STATE + 25u, chance(70) ? which : below(4));
    ST32(HR_PEDAL_STATE + 456u, chance(10) ? 0u : buffer);
    ST32(HR_PEDAL_STATE + 460u, filled);
    ST32(HR_PEDAL_STATE + 464u, end);
    snprintf(what, room, "which=%u asked=%u filled=%u end=%u", which, LD8U(HR_PEDAL_STATE + 25u), filled, end);
    registers(c, which, from, (uint32_t)next());
    return top < AREA_END;
}

/* --- the change of rate by two: the input (with 96 bytes of history before it), the output, the count (outputs down, inputs up:
 * four at a time, and never 0, which the pedal's loop does not end on) --- */
static int by_two(struct hr_cpu *c, int up, char *what, size_t room)
{
    const uint32_t count = 4u * (1u + (chance(30) ? 31u : below(chance(50) ? 4u : 80u))), ins = up ? count : 2u * count;
    const uint32_t outs = up ? 2u * count : count, base = take(4u * ins + 192u), from = base + 96u;
    const uint32_t to = chance(20) ? base + 4u * below(32) : take(4u * outs + 16u);
    uint32_t k;
    fill(base, 4u * ins + 192u, 0);
    if (chance(50))                                     /* sound of a guitar's size: the sums mostly fit */
        for (k = 0; k < ins + 48u; ++k)
            ST32(base + 4u * k, (uint32_t)((int32_t)below(1u << 25) - (1 << 24)));
    snprintf(what, room, "%s count=%u to-from=%d", up ? "up" : "down", count, (int32_t)(to - from));
    registers(c, from, to, count);
    return top < AREA_END;
}

/* --- the removal of a pattern: a block of any size of numbers, the 128 estimates and the two counts in the state --- */
static int removal(struct hr_cpu *c, char *what, size_t room)
{
    const uint32_t at = take(512u + 16u), bits = 4u + below(28);
    uint32_t k;
    for (k = 0; k < 128; ++k) {
        ST32(at + 4u * k, (uint32_t)((int32_t)below(1u << bits) - (int32_t)(1u << (bits - 1u))));
        ST32(HR_PEDAL_STATE + 9752u + 4u * k, chance(80) ? (uint32_t)((int32_t)below(1u << 23) - (1 << 22)) : value());
    }
    if (chance(10))
        ST32(at + 4u * below(128), chance(50) ? 0x7FFFFFFFu : 0x80000000u);
    ST32(HR_PEDAL_STATE + 10264u, (uint32_t)next());
    ST32(HR_PEDAL_STATE + 10268u, (uint32_t)next());
    snprintf(what, room, "bits=%u", bits);
    registers(c, at, (uint32_t)next(), (uint32_t)next());
    return top < AREA_END;
}

/* --- a block's gain: to, from, G0, G1; the shift on the stack; the state's peak and count of held samples --- */
static int block_gain(struct hr_cpu *c, char *what, size_t room)
{
    const uint32_t from = take(512u + 64u), to = chance(30) ? from : take(512u + 64u), by = chance(70) ? below(9) : below(40);
    const uint32_t g0 = chance(50) ? 65536u : below(1u << 18), g1 = chance(50) ? g0 : chance(50) ? 65536u : below(1u << 18);
    uint32_t k;
    for (k = 0; k < 128; ++k)
        ST32(from + 4u * k, chance(50) ? value() : (uint32_t)((int32_t)below(1u << 26) - (1 << 25)));
    ST32(HR_PEDAL_STATE + 4104u, below(1u << 24));
    ST32(HR_PEDAL_STATE + 4148u, (uint32_t)next());
    registers(c, to, from, g0);
    c->r[3] = g1;
    ST32(STACK, by);
    snprintf(what, room, "g0=%#x g1=%#x shift=%u to-from=%d", g0, g1, by, (int32_t)(to - from));
    return top < AREA_END;
}

/* --- samples into a ring: the record of rings (the rings at 0, their sizes at 80, the places written at 160), the ring, the
 * samples, the count --- */
static int ring(struct hr_cpu *c, char *what, size_t room)
{
    const uint32_t base = take(4u * 64u), k = below(20), size = 1u + below(chance(50) ? 16u : 300u), rings = take(4u * (size + 8u));
    const uint32_t count = chance(10) ? 0u : below(3u * size + 2u), from = take(4u * count + 16u), place = below(size);
    fill(rings, 4u * (size + 8u), 0);
    fill(from, 4u * count + 16u, 0);
    ST32(base + 4u * k, rings);
    ST32(base + 80u + 4u * k, size);
    ST32(base + 160u + 4u * k, place);
    snprintf(what, room, "ring=%u size=%u place=%u count=%u", k, size, place, count);
    registers(c, base, k, from);
    c->r[3] = count;
    return top < AREA_END;
}

/* --- two streams mixed into the first: A, B, the count, B2, the second count, GA, GB --- */
static int stage_mix(struct hr_cpu *c, char *what, size_t room)
{
    const uint32_t n1 = chance(10) ? 0u : chance(30) ? 64u : below(chance(50) ? 9u : 200u), n2 = chance(30) ? 0u : below(chance(50) ? 9u : 200u);
    const uint32_t a = take(4u * (n1 + n2) + 16u), b = chance(15) ? a + 4u * below(4) : take(4u * n1 + 16u), b2 = chance(15) ? a : take(4u * n2 + 16u);
    fill(a, 4u * (n1 + n2) + 16u, 0);
    fill(b, 4u * n1 + 16u, 0);
    fill(b2, 4u * n2 + 16u, 0);
    ST32(RECORD + 0, a);
    ST32(RECORD + 4, b);
    ST32(RECORD + 8, n1);
    ST32(RECORD + 12, b2);
    ST32(RECORD + 16, n2);
    ST32(RECORD + 20, chance(50) ? below(1u << 16) : (uint32_t)next());
    ST32(RECORD + 24, chance(50) ? below(1u << 16) : (uint32_t)next());
    snprintf(what, room, "n1=%u n2=%u ga=%#x gb=%#x b-a=%d b2-a=%d", n1, n2, LD32(RECORD + 20), LD32(RECORD + 24), (int32_t)(b - a), (int32_t)(b2 - a));
    registers(c, RECORD, (uint32_t)next(), (uint32_t)next());
    return top < AREA_END;
}

/* --- a biquad with its remainder: the samples, the count, the record (five coefficients, four words of state, the remainder) --- */
static int biquad(struct hr_cpu *c, char *what, size_t room)
{
    const uint32_t count = chance(10) ? 0u : chance(30) ? 128u : below(chance(50) ? 9u : 300u), at = take(4u * count + 16u);
    uint32_t k;
    fill(at, 4u * count + 16u, 0);
    if (chance(50))                                     /* sound of a guitar's size */
        for (k = 0; k < count; ++k)
            ST32(at + 4u * k, (uint32_t)((int32_t)below(1u << 25) - (1 << 24)));
    for (k = 0; k < 5; ++k)
        ST32(RECORD + 4u * k, chance(70) ? (uint32_t)((int32_t)below(1u << 30) - (1 << 29)) : (uint32_t)next());
    for (k = 5; k < 9; ++k)
        ST32(RECORD + 4u * k, value());
    ST32(RECORD + 36, chance(70) ? below(1u << 28) : (uint32_t)next());
    snprintf(what, room, "count=%u b0=%#x a1=%#x", count, LD32(RECORD), LD32(RECORD + 12));
    registers(c, at, count, RECORD);
    return top < AREA_END;
}

/* --- the input's high-pass: the samples, the count (eight at a time, never 0: the pedal's loop does not end on it), the record
 * (the first stage's C1, C2, G and state, the second's C1, C2 and state) --- */
static int high_pass(struct hr_cpu *c, char *what, size_t room)
{
    const uint32_t count = 8u * (1u + (chance(40) ? 15u : below(40))), at = take(4u * count + 16u);
    uint32_t k;
    fill(at, 4u * count + 16u, 0);
    if (chance(50))
        for (k = 0; k < count + 1u; ++k)
            ST32(at + 4u * k, (uint32_t)((int32_t)below(1u << 25) - (1 << 24)) << 7);
    for (k = 0; k < 16; ++k)
        ST32(RECORD + 4u * k, k == 0 || k == 1 || k == 8 || k == 9 ? (chance(70) ? (uint32_t)((int32_t)below(1u << 31) - (1 << 30)) : (uint32_t)next())
                              : k == 2 ? (chance(70) ? 0x7FFF0000u - below(1u << 20) : (uint32_t)next()) : value());
    snprintf(what, room, "count=%u c1=%#x g=%#x", count, LD32(RECORD), LD32(RECORD + 8));
    registers(c, at, count, RECORD);
    return top < AREA_END;
}

/* --- the limiter's look-ahead: the state (48 samples, a ring of eight gains at 192, the gain, the place, whether active, two
 * counts), the block of 176 samples, the threshold, the release --- */
static int dynamics(struct hr_cpu *c, char *what, size_t room)
{
    const uint32_t state = take(256u), block = take(4u * 176u + 16u), loud = chance(50);
    uint32_t k;
    for (k = 0; k < 48; ++k)
        ST32(state + 4u * k, (uint32_t)((int32_t)below(1u << 23) - (1 << 22)));
    for (k = 0; k < 8; ++k)
        ST32(state + 192u + 4u * k, chance(60) ? 0x1000000u : chance(80) ? below(0x1000001u) : (uint32_t)next());
    ST32(state + 224u, chance(50) ? 0x1000000u : chance(80) ? below(0x1000001u) : (uint32_t)next());
    ST32(state + 228u, (uint32_t)next());
    ST32(state + 232u, chance(50) ? 0u : chance(80) ? 1u : (uint32_t)next());
    ST32(state + 236u, (uint32_t)next());
    ST32(state + 240u, (uint32_t)next());
    for (k = 0; k < 176; ++k)
        ST32(block + 4u * k, loud && chance(10) ? value() : (uint32_t)((int32_t)below(1u << (loud ? 25 : 21)) - (1 << (loud ? 24 : 20))));
    registers(c, state, block, chance(60) ? 0x200000u + below(0x600000u) : (uint32_t)next());
    c->r[3] = chance(70) ? below(1u << 14) : (uint32_t)next();
    snprintf(what, room, "loud=%u threshold=%#x release=%#x active=%#x gain=%#x", loud, c->r[2], c->r[3], LD32(state + 232u), LD32(state + 224u));
    return top < AREA_END;
}

/* --- the high-pass switched in and out: a block, the state's setting and glide, the high-pass's record (core/hrfast.c has
 * what each word is): mostly what the pedal has there, sometimes anything --- */
#ifdef HR_NATIVE_switched_high_pass_switch
static int high_pass_switch(struct hr_cpu *c, char *what, size_t room)
{
    const uint32_t a = HR_PEDAL_STATE, b = HR_PEDAL_HIGH_PASS, at = take(512u + 16u), last = (uint32_t)next() & ~1u;
    uint32_t k;
    for (k = 0; k < 128; ++k)
        ST32(at + 4u * k, chance(50) ? value() : (uint32_t)((int32_t)below(1u << 26) - (1 << 25)));
    ST32(a + 660u, last);
    ST32(a + 12976u, chance(40) ? last : chance(80) ? (uint32_t)next() & ~1u : (uint32_t)next() | 1u);
    ST32(a + 12980u, chance(50) ? 0u : chance(80) ? 1u : (uint32_t)next());
    for (k = 0; k < 320; ++k)
        ST32(a + 12984u + 4u * k, chance(80) ? (uint32_t)((int32_t)below(1u << 31) - (1 << 30)) : value());
    fill(a + 14264u, 128u, 1);
    fill(b, 2008u, 0);
    for (k = 0; k < 5; ++k) {                           /* the set in use and the last of the glide: coefficients of a size the stages take */
        ST32(b + 64u + 4u * k, k == 4 ? 0x7FFF0000u - below(1u << 20) : (uint32_t)((int32_t)below(1u << 31) - (1 << 30)));
        ST32(b + 1344u + 4u * k, k == 4 ? 0x7FFF0000u - below(1u << 20) : (uint32_t)((int32_t)below(1u << 31) - (1 << 30)));
    }
    ST32(b + 2008u, chance(70) ? 128u * below(17) : chance(50) ? below(4096) : (uint32_t)next());
    ST32(b + 2012u, chance(50) ? 0u : chance(80) ? below(65) : below(200));
    ST8(b + 2016u, chance(90) ? below(4) : below(256));
    ST8(b + 2017u, chance(90) ? below(2) : below(256));
    registers(c, at, (uint32_t)next(), (uint32_t)next());
    snprintf(what, room, "mode=%u wanted=%u place=%u glide=%u asked=%#x last=%#x on=%#x", LD8U(b + 2016u), LD8U(b + 2017u), LD32(b + 2008u),
             LD32(b + 2012u), LD32(a + 12976u), last, LD32(a + 12980u));
    return top < AREA_END;
}
#endif

/* --- the change of rate by two, any count: the build's tables for KIND made up here (pairs of taps, the taps), the samples
 * around FROM, the count (a multiple of four goes to the functions of four or five pairs; never 0, as the pedal's loops do not
 * end on it), KIND --- */
#if defined(HR_NATIVE_effect_resampling_down) || defined(HR_NATIVE_effect_resampling_up)
static int resampling_any(struct hr_cpu *c, int up, char *what, size_t room)
{
    const uint32_t kind = chance(60) ? below(3) : 2u, n = 1u + below(chance(70) ? 6u : 12u), taps = take(4u * n);
    const uint32_t count = chance(35) ? 4u * (1u + below(chance(50) ? 4u : 64u)) : chance(90) ? (1u + below(260)) | (chance(50) ? 1u : 2u) : 0x80000000u | (uint32_t)next() | 1u;
    const uint32_t ins = (int32_t)count < 1 ? 8u : up ? count : 2u * count, outs = (int32_t)count < 1 ? 8u : up ? 2u * count : count;
    const uint32_t base = take(4u * ins + 256u), from = base + 128u, to = chance(20) ? base + 4u * below(48) : take(4u * outs + 16u);
    uint32_t k;
    fill(base, 4u * ins + 256u, 0);
    if (chance(50))                                     /* sound of a guitar's size: the sums mostly fit */
        for (k = 0; k < ins + 64u; ++k)
            ST32(base + 4u * k, (uint32_t)((int32_t)below(1u << 25) - (1 << 24)));
    for (k = 0; k < n; ++k)
        ST32(taps + 4u * k, chance(80) ? (uint32_t)((int32_t)below(1u << 30) - (1 << 29)) : value());
    ST32(HR_PEDAL_RESAMPLING_COUNTS + 4u * kind, n);
    ST32(HR_PEDAL_RESAMPLING_TAPS + 4u * kind, taps);
    snprintf(what, room, "%s count=%#x kind=%u pairs=%u to-from=%d", up ? "up" : "down", count, kind, n, (int32_t)(to - from));
    registers(c, from, to, count);
    c->r[3] = kind;
    return top < AREA_END;
}
#endif

/* --- the upsampler: its record (where the input is, with eight samples before it; where the output is, over the input or apart;
 * the size in bytes of each of the input's four parts, a multiple of 16 and never 0, as the pedal's loop ends only on it; four
 * gains, Q15 mostly), the input, and the output that it mixes into --- */
#ifdef HR_NATIVE_upsampler_upsample
static int upsampler(struct hr_cpu *c, char *what, size_t room)
{
    const uint32_t size = 16u * (1u + (chance(30) ? 7u : below(chance(50) ? 4u : 40u)));
    const uint32_t base = take(4u * size + 64u), from = base + 32u;
    const uint32_t to = chance(20) ? base + 4u * below(48) : take(8u * size);
    uint32_t k;
    if (to + 8u * size > top)
        top = to + 8u * size;
    fill(base, top - base, 0);                          /* the input and the output, whichever lies over the other */
    if (chance(50))                                     /* sound of a guitar's size: the sums mostly fit */
        for (k = 0; k < size + 16u; ++k)
            ST32(base + 4u * k, (uint32_t)((int32_t)below(1u << 25) - (1 << 24)));
    ST32(RECORD, from);
    ST32(RECORD + 4u, to);
    ST32(RECORD + 8u, size);
    for (k = 0; k < 4u; ++k)
        ST32(RECORD + 12u + 4u * k, chance(40) ? value() : chance(50) ? below(0x8001u) : (uint32_t)-(int32_t)below(0x8001u));
    snprintf(what, room, "size=%u to-from=%d", size, (int32_t)(to - from));
    registers(c, RECORD, (uint32_t)next(), (uint32_t)next());
    return top < AREA_END;
}
#endif

/* --- the modulated delay line: its record (core/hrfast.c has each word: the delay, its middle and depth mostly within the ring,
 * the gains mostly Q16 up to one, the form 2 half the time, the ring's size a power of two now and then masked further), the
 * block of 16 samples a turn, and the ring with the three words behind its end; the block over the ring now and then --- */
#ifdef HR_NATIVE_modulated_delay_line
static int delay_line(struct hr_cpu *c, char *what, size_t room)
{
    const uint32_t turns = 1u + below(chance(70) ? 4u : 12u), size = 16u << below(9), samples = size / 4u;
    const uint32_t ring = take(size + 12u), block = chance(15) ? ring + 4u * below(samples) : take(64u * turns);
    uint32_t k;
    if (block + 64u * turns > top)
        top = block + 64u * turns;
    fill(ring, top - ring, 0);
    if (chance(60))                                     /* sound of a guitar's size: the sums mostly fit */
        for (k = 0; k < (top - ring) / 4u; ++k)
            ST32(ring + 4u * k, (uint32_t)((int32_t)below(1u << 25) - (1 << 24)));
    ST32(RECORD, block);
    ST32(RECORD + 4u, ring);
    ST32(RECORD + 8u, below(samples));
    ST32(RECORD + 12u, (uint32_t)next());
    ST32(RECORD + 16u, chance(70) ? below(samples << 16) : (uint32_t)next());
    ST32(RECORD + 20u, chance(70) ? below(1u << 22) : (uint32_t)next());
    ST32(RECORD + 24u, chance(70) ? below(samples << 16) : (uint32_t)next());
    ST32(RECORD + 28u, chance(70) ? below(samples << 15) : (uint32_t)next());
    ST32(RECORD + 32u, chance(70) ? (uint32_t)((int32_t)below(0x20001u) - 0x10000) : value());
    ST32(RECORD + 36u, chance(70) ? below(0x10001u) : value());
    ST32(RECORD + 40u, chance(70) ? below(0x10001u) : value());
    ST32(RECORD + 44u, turns);
    ST32(RECORD + 48u, chance(50) ? 2u : below(4));
    ST32(RECORD + 52u, chance(85) ? size - 4u : (size - 4u) & (uint32_t)next());
    snprintf(what, room, "turns=%u size=%u form=%u mask=%#x block-ring=%d", turns, size, LD32(RECORD + 48u), LD32(RECORD + 52u),
             (int32_t)(block - ring));
    registers(c, RECORD, (uint32_t)next(), (uint32_t)next());
    return top < AREA_END;
}
#endif

/* --- the drives: a block of COUNT samples and the word behind it (read, not used), and the drive's state (core/hrfast.c has its
 * words), most of them of a Q16 coefficient's size, the rest any; the cubic drive's count never 0 (its loop does not end on it) --- */
#if defined(HR_NATIVE_cubic_drive_cubic_drive) || defined(HR_NATIVE_tilt_drive_tilt_drive)
static int drive(struct hr_cpu *c, int tilt, char *what, size_t room)
{
    const uint32_t count = (tilt ? 0u : 1u) + below(chance(50) ? 9u : 300u), block = take(4u * count + 4u);
    uint32_t k;
    fill(block, 4u * count + 4u, 0);
    if (chance(50))                                     /* sound of a guitar's size */
        for (k = 0; k <= count; ++k)
            ST32(block + 4u * k, (uint32_t)((int32_t)below(1u << 25) - (1 << 24)));
    fill(RECORD, 112u, 0);
    for (k = 0; k < 112u; k += 4u)
        if (chance(70))
            ST32(RECORD + k, chance(80) ? below(0x10001u) : (uint32_t)-(int32_t)below(0x10001u));
    snprintf(what, room, "%s count=%u", tilt ? "tilt" : "cubic", count);
    registers(c, block, count, RECORD);
    return top < AREA_END;
}
#endif

/* --- the scaled clip: a block of COUNT samples (never 0: the pedal's loop does not end on it) and the word behind it, any or a
 * slow walk across the curve's parts (steps up to 2^16, so that two samples are often within 2^17 of each other, or up to 2^21),
 * and its state: the cubic, the negative half's scale, the two levels, the last sample, mostly of the sizes a curve has --- */
#ifdef HR_NATIVE_scaled_clip_scaled_clip
static int clip(struct hr_cpu *c, char *what, size_t room)
{
    const uint32_t count = 1u + below(chance(50) ? 9u : 300u), block = take(4u * count + 4u), kind = below(3);
    const unsigned step = kind == 1u ? 16u : 21u;
    uint32_t k, x = (uint32_t)((int32_t)below(1u << 26) - (1 << 25));
    fill(block, 4u * count + 4u, 0);
    if (kind)
        for (k = 0; k <= count; ++k) {
            x += (uint32_t)((int32_t)below(2u << step) - (1 << step));
            ST32(block + 4u * k, x);
        }
    fill(RECORD, 32u, 0);
    if (chance(70)) {
        ST32(RECORD, below(1u << 30));
        ST32(RECORD + 4u, (uint32_t)-(int32_t)below(1u << 29));
        ST32(RECORD + 16u, 0x40000000u - below(0x30000000u));
        ST32(RECORD + 20u, below(1u << 30));
        ST32(RECORD + 24u, below(1u << 30));
    }
    if (chance(70))
        ST32(RECORD + 28u, (uint32_t)((int32_t)below(1u << 26) - (1 << 25)));
    snprintf(what, room, "count=%u kind=%u last=%#x", count, kind, LD32(RECORD + 28u));
    registers(c, block, count, RECORD);
    return top < AREA_END;
}
#endif

/* --- the capture's driver ---
 *
 * rechannel3: COUNT samples (never 0: the pedal's loop ends only on the input's end), their copy (sometimes over the input, a
 * word or more ahead), and a ring of three channels of SIZE samples that the outputs begin within, so that it wraps, often several
 * times; gains, shifts and beginnings of any size, so that sums do not fit 32 bits. */
#ifdef HR_NATIVE_capture_live_rechannel3
static int rechannel(struct hr_cpu *c, char *what, size_t room)
{
    const uint32_t count = 1u + below(chance(50) ? 9u : 140u), size = 1u + below(chance(50) ? 8u : 200u);
    const uint32_t in = take(4u * count + 16u), ring = take(12u * size), kind = below(3);
    const uint32_t copy = kind == 1u ? in + 4u * below(3) : take(4u * count + 16u);
    fill(in, 4u * count + 16u, 0);
    fill(ring, 12u * size, 0);
    if (kind != 1u)
        fill(copy, 4u * count + 16u, 0);
    ST32(RECORD, in);
    ST32(RECORD + 4u, copy);
    ST32(RECORD + 8u, ring + 12u * below(size));
    ST32(RECORD + 12u, in + 4u * count);
    ST32(RECORD + 16u, value());
    ST32(RECORD + 20u, value());
    ST32(RECORD + 24u, value());
    ST32(RECORD + 28u, shift());
    ST32(RECORD + 32u, value());
    ST32(RECORD + 36u, value());
    ST32(RECORD + 48u, ring + 12u * size);
    ST32(RECORD + 52u, ring);
    snprintf(what, room, "count=%u size=%u copy=%s shift=%u", count, size, kind == 1u ? "over the input" : "apart", LD32(RECORD + 28u));
    registers(c, RECORD, (uint32_t)next(), (uint32_t)next());
    return top < AREA_END;
}
#endif

/* One layer's part of the network's description (80 bytes at DESC) with all a layer reads made up: the ring of LENGTH samples
 * that it reads, its taps (as many as its kind has: 6, 15, or any up to 15 for the general one) each APART samples before the
 * next, the weights, the mix, the beginnings of the mix and the biases, its shifts. COUNT is the samples of a turn. The ring is
 * where the layer before writes, so a network of these is a chain. */
#if defined(HR_NATIVE_capture_live_layer) || defined(HR_NATIVE_hr_capture_chunks)
static void network_layer(uint32_t desc, uint32_t ring, uint32_t length, uint32_t count)
{
    const uint32_t kind = chance(85) ? 1u + below(4) : chance(50) ? 0u : 5u + below(250);
    const uint32_t taps = kind == 1u || kind == 2u ? 6u : kind == 3u || kind == 4u ? 15u : 1u + below(15);
    const uint32_t apart = 1u + below(taps > 1u ? (length - 1u) / (taps - 1u) + 1u : length);
    const uint32_t weights = take(2u * (9u * taps + 3u) + 4u), mix = take(20u), bias = take(24u);
    uint32_t k;
    (void)count;
    fill(weights, 2u * (9u * taps + 3u) + 4u, 1);
    fill(mix, 20u, 1);
    fill(bias, 24u, 0);
    fill(desc, 80u, 0);
    ST8(desc, taps);
    ST16(desc + 2u, apart);
    ST8(desc + 6u, chance(90) ? below(24) : below(256));                        /* the sums' shift */
    ST8(desc + 8u, chance(90) ? below(24) : below(256));                        /* the mix's */
    ST8(desc + 9u, chance(70) ? below(16) : (uint32_t)-(int32_t)(1u + below(40)));    /* the input's, or below 0 */
    ST8(desc + 10u, chance(90) ? below(24) : below(256));                       /* the head's */
    ST8(desc + 11u, kind);
    ST32(desc + 12u, chance(70) ? below(1u << 24) : value());                   /* the slope */
    ST32(desc + 32u, mix);
    ST32(desc + 36u, bias);
    ST32(desc + 44u, weights);
    for (k = 52; k < 64; k += 4)
        ST32(desc + k, value());
    ST8(desc + 64u, chance(90) ? below(24) : below(256));                       /* the conditioning value's */
    ST32(desc + 68u, ring);
    ST32(desc + 76u, length);
}

static uint32_t network_ring(uint32_t length)
{
    const uint32_t ring = take(12u * length + 16u);
    fill(ring, 12u * length + 16u, 0);
    return ring;
}
#endif

/* join_taps: a record whose TAPS (0 to 15) look into a ring of LENGTH samples, many of them within a turn of its end, some exactly
 * at a turn's distance, some on words that are not a sample's first; COUNT up to 64, the half 0 or 1. */
#ifdef HR_NATIVE_hr_capture_join_taps
static int join(struct hr_cpu *c, char *what, size_t room)
{
    const uint32_t count = chance(40) ? 64u : 1u + below(64), length = count + below(chance(50) ? 8u : 400u);
    const uint32_t ring = network_ring(length), desc = take(80u), taps = chance(5) ? 0u : 1u + below(15), end = ring + 12u * length;
    uint32_t k;
    fill(desc, 80u, 0);
    ST8(desc, taps);
    ST32(desc + 68u, ring);
    ST32(desc + 76u, length);
    fill(RECORD, 200u, 0);
    for (k = 0; k < taps; ++k) {
        uint32_t at;
        switch (below(5)) {
        case 0: at = ring + 12u * below(length); break;                        /* anywhere */
        case 1: at = end - 12u * (count - 1u); break;                          /* the first that crosses */
        case 2: at = end - 12u * (1u + below(count)); break;
        case 3: at = end - 4u * (1u + below(3u * count)); break;               /* not on a sample's first word */
        default: at = end - 12u * (1u + below(count - 1u ? count - 1u : 1u)); break;
        }
        ST32(RECORD + 4u * k, at);
    }
    snprintf(what, room, "taps=%u count=%u length=%u ring %#x", taps, count, length, ring);
    registers(c, RECORD, desc, count);
    c->r[3] = (uint32_t)next();
    return top < AREA_END;
}
#endif

/* capture_live_layer: one layer of a network of up to four (the one asked for, 0 the first, which clears the head's sums), its turn
 * of COUNT samples at any place of the block counter, the ring it writes of any length, the half 0 or 1. */
#ifdef HR_NATIVE_capture_live_layer
static int live_layer(struct hr_cpu *c, char *what, size_t room)
{
    const uint32_t count = chance(50) ? 64u : 1u + below(64), layers = 1u + below(4), index = below(layers);
    const uint32_t descriptors = take(80u * layers), context = take(96u), period = 1u + below(chance(50) ? 8u : 300u);
    const uint32_t dry = take(4u * count + 16u), skip = take(12u * count + 16u), dest = network_ring(period);
    uint32_t k, position = chance(20) ? 0xFFFFFFFFu - below(200) : (uint32_t)next();
    if (chance(30))
        position = below(1000);
    fill(context, 96u, 0);
    fill(dry, 4u * count + 16u, 0);
    fill(skip, 12u * count + 16u, 0);
    for (k = 0; k < layers; ++k) {
        const uint32_t length = count + below(chance(50) ? 40u : 600u);
        network_layer(descriptors + 80u * k, network_ring(length), length, count);
    }
    ST16(context + 8u, layers);
    ST32(context + 92u, descriptors);
    ST32(STACK, count);
    ST32(STACK + 4u, skip);
    ST32(STACK + 8u, dest);
    ST32(STACK + 12u, period);
    ST32(STACK + 16u, chance(50) ? 0u : chance(50) ? 1u : (uint32_t)next());
    snprintf(what, room, "layer %u of %u, kind %u, taps %u apart %u, count=%u period=%u position=%u", index, layers,
             LD8U(descriptors + 80u * index + 11u), LD8U(descriptors + 80u * index), LD16U(descriptors + 80u * index + 2u), count, period, position);
    registers(c, context, index, dry);
    c->r[3] = position;
    return top < AREA_END;
}
#endif

/* hr_capture_chunks: a network of up to five layers, each writing the next one's ring, the last the head's ring of one sample;
 * the first layer and the one to stop before of any order (beyond the network's size too), the half 0 or 1. */
#ifdef HR_NATIVE_hr_capture_chunks
static int chunks(struct hr_cpu *c, char *what, size_t room)
{
    const uint32_t layers = chance(5) ? 0u : 1u + below(5), descriptors = take(80u * (layers + 1u)), context = take(96u);
    const uint32_t dry = take(4u * 64u + 16u), skip = take(12u * 64u + 16u);
    const uint32_t first = below(layers + 2u), stop = below(layers + 3u);
    uint32_t k;
    fill(context, 96u, 0);
    fill(dry, 4u * 64u + 16u, 0);
    fill(skip, 12u * 64u + 16u, 0);
    for (k = 0; k < layers; ++k) {
        const uint32_t length = 64u + below(chance(50) ? 40u : 600u);
        network_layer(descriptors + 80u * k, network_ring(length), length, 64u);
    }
    ST16(context + 8u, layers);
    ST32(context + 92u, descriptors);
    ST32(STACK, chance(20) ? 0xFFFFFFFFu - below(200) : (uint32_t)next());
    ST32(STACK + 4u, skip);
    ST32(STACK + 8u, chance(50) ? 0u : chance(50) ? 1u : (uint32_t)next());
    snprintf(what, room, "layers=%u first=%u stop=%u position=%u", layers, first, stop, LD32(STACK));
    registers(c, context, first, stop);
    c->r[3] = dry;
    return top < AREA_END;
}
#endif

int main(int argc, char **argv)
{
    const unsigned long trials = argc > 1 ? strtoul(argv[1], NULL, 0) : 20000ul;
    struct { const char *name; void (*function)(struct hr_cpu *); int taps; unsigned long done; } list[] = {
        { "capture_live_layer6", f_capture_live_layer6, 6, 0 }, { "capture_live_layer6_shift", f_capture_live_layer6_shift, 6, 0 },
        { "capture_live_layer15", f_capture_live_layer15, 15, 0 }, { "capture_live_layer15_shift", f_capture_live_layer15_shift, 15, 0 },
#ifdef HR_NATIVE_capture_live_head3
        { "capture_live_head3", f_capture_live_head3, -1, 0 },
#endif
#ifdef HR_NATIVE_hr_capture_copy_words
        { "hr_capture_copy_words", f_hr_capture_copy_words, -2, 0 },
#endif
#ifdef HR_NATIVE_diffusion_kernels_all_pass_cascade
        { "diffusion_kernels_all_pass_cascade", f_diffusion_kernels_all_pass_cascade, -3, 0 },
#endif
#ifdef HR_NATIVE_filter_kernels_split_filter
        { "filter_kernels_split_filter", f_filter_kernels_split_filter, -4, 0 },
#endif
#ifdef HR_NATIVE_resampling_kernels_resample
        { "resampling_kernels_resample", f_resampling_kernels_resample, -5, 0 },
#endif
#ifdef HR_NATIVE_line_mixers_line_mix
        { "line_mixers_line_mix", f_line_mixers_line_mix, -6, 0 },
#endif
#ifdef HR_NATIVE_filter_kernels_section_cascade
        { "filter_kernels_section_cascade", f_filter_kernels_section_cascade, -7, 0 },
#endif
#ifdef HR_NATIVE_rate_leaves_one_pole
        { "rate_leaves_one_pole", f_rate_leaves_one_pole, -8, 0 },
#endif
#ifdef HR_NATIVE_rate_leaves_read_rate
        { "rate_leaves_read_rate", f_rate_leaves_read_rate, -9, 0 },
#endif
#ifdef HR_NATIVE_block_leaves_peak
        { "block_leaves_peak", f_block_leaves_peak, -10, 0 },
#endif
#ifdef HR_NATIVE_block_leaves_shift
        { "block_leaves_shift", f_block_leaves_shift, -11, 0 },
#endif
#ifdef HR_NATIVE_block_gain_shift
        { "block_gain_shift", f_block_gain_shift, -12, 0 },
#endif
#ifdef HR_NATIVE_ram_callbacks_convert
        { "ram_callbacks_convert", f_ram_callbacks_convert, -13, 0 },
#endif
#ifdef HR_NATIVE_dsp_stage_copy
        { "dsp_stage_copy", f_dsp_stage_copy, -14, 0 },
#endif
#ifdef HR_NATIVE_block_gain_ramp
        { "block_gain_ramp", f_block_gain_ramp, -15, 0 },
#endif
#ifdef HR_NATIVE_block_gain_scale
        { "block_gain_scale", f_block_gain_scale, -16, 0 },
#endif
#ifdef HR_NATIVE_block_gain_clip
        { "block_gain_clip", f_block_gain_clip, -17, 0 },
#endif
#ifdef HR_NATIVE_pattern_removal_peak
        { "pattern_removal_peak", f_pattern_removal_peak, -18, 0 },
#endif
#ifdef HR_NATIVE_audio_task_tap
        { "audio_task_tap", f_audio_task_tap, -19, 0 },
#endif
#ifdef HR_NATIVE_effect_resampling_down4
        { "effect_resampling_down4", f_effect_resampling_down4, -20, 0 },
#endif
#ifdef HR_NATIVE_effect_resampling_up4
        { "effect_resampling_up4", f_effect_resampling_up4, -21, 0 },
#endif
#ifdef HR_NATIVE_effect_resampling_down5
        { "effect_resampling_down5", f_effect_resampling_down5, -22, 0 },
#endif
#ifdef HR_NATIVE_effect_resampling_up5
        { "effect_resampling_up5", f_effect_resampling_up5, -23, 0 },
#endif
#ifdef HR_NATIVE_pattern_removal_removal
        { "pattern_removal_removal", f_pattern_removal_removal, -24, 0 },
#endif
#ifdef HR_NATIVE_block_gain_gain
        { "block_gain_gain", f_block_gain_gain, -25, 0 },
#endif
#ifdef HR_NATIVE_rate_leaves_ring_write
        { "rate_leaves_ring_write", f_rate_leaves_ring_write, -26, 0 },
#endif
#ifdef HR_NATIVE_block_shift_shift_left
        { "block_shift_shift_left", f_block_shift_shift_left, -27, 0 },
#endif
#ifdef HR_NATIVE_dsp_stage_mix
        { "dsp_stage_mix", f_dsp_stage_mix, -28, 0 },
#endif
#ifdef HR_NATIVE_biquad_residual
        { "biquad_residual", f_biquad_residual, -29, 0 },
#endif
#ifdef HR_NATIVE_switched_high_pass_cascade
        { "switched_high_pass_cascade", f_switched_high_pass_cascade, -30, 0 },
#endif
#ifdef HR_NATIVE_dsp_dynamics_processing_kernel
        { "dsp_dynamics_processing_kernel", f_dsp_dynamics_processing_kernel, -31, 0 },
#endif
#ifdef HR_NATIVE_switched_high_pass_switch
        { "switched_high_pass_switch", f_switched_high_pass_switch, -32, 0 },
#endif
#ifdef HR_NATIVE_effect_resampling_down
        { "effect_resampling_down", f_effect_resampling_down, -33, 0 },
#endif
#ifdef HR_NATIVE_effect_resampling_up
        { "effect_resampling_up", f_effect_resampling_up, -34, 0 },
#endif
#ifdef HR_NATIVE_upsampler_upsample
        { "upsampler_upsample", f_upsampler_upsample, -35, 0 },
#endif
#ifdef HR_NATIVE_modulated_delay_line
        { "modulated_delay_line", f_modulated_delay_line, -36, 0 },
#endif
#ifdef HR_NATIVE_cubic_drive_cubic_drive
        { "cubic_drive_cubic_drive", f_cubic_drive_cubic_drive, -37, 0 },
#endif
#ifdef HR_NATIVE_tilt_drive_tilt_drive
        { "tilt_drive_tilt_drive", f_tilt_drive_tilt_drive, -38, 0 },
#endif
#ifdef HR_NATIVE_scaled_clip_scaled_clip
        { "scaled_clip_scaled_clip", f_scaled_clip_scaled_clip, -39, 0 },
#endif
#ifdef HR_NATIVE_capture_live_rechannel3
        { "capture_live_rechannel3", f_capture_live_rechannel3, -40, 0 },
#endif
#ifdef HR_NATIVE_hr_capture_join_taps
        { "hr_capture_join_taps", f_hr_capture_join_taps, -41, 0 },
#endif
#ifdef HR_NATIVE_capture_live_layer
        { "capture_live_layer", f_capture_live_layer, -42, 0 },
#endif
#ifdef HR_NATIVE_hr_capture_chunks
        { "hr_capture_chunks", f_hr_capture_chunks, -43, 0 },
#endif
    };
    const unsigned kinds = (unsigned)(sizeof list / sizeof *list);
    unsigned long t;
    char what[400];
    if (argc > 2)
        seed = strtoull(argv[2], NULL, 0) * 0x9E3779B97F4A7C15u + 1u;
    if (!(hr_memory = calloc(HR_PEDAL_END, 1)))
        return fprintf(stderr, "no room for the pedal's memory\n"), 1;
    for (t = 0; t < trials; ++t) {
        const unsigned k = (unsigned)(t % kinds);
        struct hr_cpu c;
        int fits;
        top = AREA;
        switch (list[k].taps) {
        case -1: fits = head(&c, what, sizeof what); break;
        case -2: fits = copy(&c, what, sizeof what); break;
        case -3: fits = cascade(&c, what, sizeof what); break;
        case -4: fits = split(&c, what, sizeof what); break;
        case -5: fits = resample(&c, what, sizeof what); break;
        case -6: fits = mix(&c, what, sizeof what); break;
        case -7: fits = sections(&c, what, sizeof what); break;
        case -8: fits = one_pole(&c, what, sizeof what); break;
        case -9: fits = read_rate(&c, what, sizeof what); break;
        case -10: case -11: case -12: fits = block(&c, -10 - list[k].taps, what, sizeof what); break;
        case -13: fits = convert(&c, what, sizeof what); break;
        case -14: fits = stage_copy(&c, what, sizeof what); break;
        case -15: case -16: case -17: case -18: fits = gain_block(&c, -15 - list[k].taps, what, sizeof what); break;
        case -19: fits = tap(&c, what, sizeof what); break;
        case -24: fits = removal(&c, what, sizeof what); break;
        case -25: fits = block_gain(&c, what, sizeof what); break;
        case -26: fits = ring(&c, what, sizeof what); break;
        case -27: fits = block(&c, 1, what, sizeof what); break;
        case -28: fits = stage_mix(&c, what, sizeof what); break;
        case -29: fits = biquad(&c, what, sizeof what); break;
        case -30: fits = high_pass(&c, what, sizeof what); break;
        case -31: fits = dynamics(&c, what, sizeof what); break;
#ifdef HR_NATIVE_switched_high_pass_switch
        case -32: fits = high_pass_switch(&c, what, sizeof what); break;
#endif
#if defined(HR_NATIVE_effect_resampling_down) || defined(HR_NATIVE_effect_resampling_up)
        case -33: case -34: fits = resampling_any(&c, list[k].taps == -34, what, sizeof what); break;
#endif
#ifdef HR_NATIVE_upsampler_upsample
        case -35: fits = upsampler(&c, what, sizeof what); break;
#endif
#ifdef HR_NATIVE_modulated_delay_line
        case -36: fits = delay_line(&c, what, sizeof what); break;
#endif
#if defined(HR_NATIVE_cubic_drive_cubic_drive) || defined(HR_NATIVE_tilt_drive_tilt_drive)
        case -37: case -38: fits = drive(&c, list[k].taps == -38, what, sizeof what); break;
#endif
#ifdef HR_NATIVE_scaled_clip_scaled_clip
        case -39: fits = clip(&c, what, sizeof what); break;
#endif
#ifdef HR_NATIVE_capture_live_rechannel3
        case -40: fits = rechannel(&c, what, sizeof what); break;
#endif
#ifdef HR_NATIVE_hr_capture_join_taps
        case -41: fits = join(&c, what, sizeof what); break;
#endif
#ifdef HR_NATIVE_capture_live_layer
        case -42: fits = live_layer(&c, what, sizeof what); break;
#endif
#ifdef HR_NATIVE_hr_capture_chunks
        case -43: fits = chunks(&c, what, sizeof what); break;
#endif
        case -20: case -21: case -22: case -23: fits = by_two(&c, list[k].taps == -21 || list[k].taps == -23, what, sizeof what); break;
        default: fits = layer(&c, list[k].taps, what, sizeof what); break;
        }
        if (!fits)
            continue;                                   /* a record too large for the place: another one */
        list[k].function(&c);
        ++list[k].done;
        if (hr_pedal_fault()) {
            printf("trial %lu, %s (%s): %s\n", t, list[k].name, what, hr_pedal_fault());
            return 1;
        }
    }
    printf("made-up records, each call done by the translation and by hrfast.c and compared:");
    for (t = 0; t < kinds; ++t)
        printf("%s %s %lu", t ? "," : "", list[t].name, list[t].done);
    printf(": the same in every byte of the pedal's RAM and every register\n");
    return 0;
}
