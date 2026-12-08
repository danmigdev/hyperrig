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
        fits = list[k].taps > 0 ? layer(&c, list[k].taps, what, sizeof what) : list[k].taps == -1 ? head(&c, what, sizeof what)
             : list[k].taps == -2 ? copy(&c, what, sizeof what) : list[k].taps == -3 ? cascade(&c, what, sizeof what)
             : list[k].taps == -4 ? split(&c, what, sizeof what) : list[k].taps == -5 ? resample(&c, what, sizeof what)
             : mix(&c, what, sizeof what);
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
