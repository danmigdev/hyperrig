/* Ambience: a small room that takes little of the processor, to stand beside a drive, a delay and a modulation.
 *
 * It works at a quarter of the rate: four samples are made one by their mean, and the room's samples come back on straight lines
 * between them. What comes in passes the low-pass of the tone and an all-pass that smears it; four lines of 21 to 42 ms feed each other through a reflection that keeps the sum
 * of their squares, and each keeps of what goes round it as the decay says, behind a low-pass that the tone sets. The lines are kept as
 * sixteen bits, rounded towards zero, so what goes round them ends, and what comes out is what they hold: the room ends in silence.
 * After a pause the lines are emptied, one place of each at a time, before the room listens again (some 42 ms); the rest of the
 * memory is not cleared. Written here, after the textbook designs of all-passes and lines that feed each other;
 * tools/effects_reference.py is the same in Python. */
#include "effects.h"
#include "effects_tables.h"

enum { KEEPS = OWN, DAMP = OWN + 4 };
enum { LINE = 512, PASS = 64, PASS_GAIN = 1280, LOUDEST = (1 << 19) - 1, INTO = 2, OUT = 7, LONGEST = AMBIENCE_L3 };

struct memory {
    uint32_t at, known;                                         /* the place in the lines; how much of them is emptied or new */
    int32_t turn, sum, now, step, out;                          /* of the four samples to one, and of the way back */
    int32_t f[4], in;                                           /* the low-passes of the lines and of what comes in */
    int16_t pass[PASS], line[4][LINE];                          /* not cleared: emptied before they are read */
};

static const uint16_t decay[4][11] = { AMBIENCE_DECAY_VALUES }, tone[11] = { AMBIENCE_TONE_VALUES };

static void set(int32_t *s, const int16_t *p)
{
    int32_t level = hyperrig_decibels(p[3]);
    int i;
    s[DRY] = level * (100 - p[2] < 50 ? 100 - p[2] : 50) / 50;
    s[WET] = level * (p[2] < 50 ? p[2] : 50) / 50;
    for (i = 0; i < 4; ++i)
        s[KEEPS + i] = hyperrig_knob(decay[i], p[0]) >> 5;
    s[DAMP] = hyperrig_knob(tone, p[1]) >> 5;
}

/* As sixteen bits, towards zero: what goes round a line ends. */
static inline __attribute__((always_inline)) int32_t store(int32_t v)
{
    v = (v < 0 ? v + 3 : v) >> 2;
    if ((uint32_t)(v + 32768) > 65535)                          /* rare: held within sixteen bits */
        v = v >> 31 ^ 32767;
    return v;
}

/* One sample of a quarter of the rate, of 2 ^ 17 for the full level. Every product is under 2 ^ 31: what is read is under 2 ^ 17, the
 * all-pass's own under 2 ^ 19 + 2 ^ 17, the reflection under 3 * 2 ^ 17, and none is multiplied by more than 2048. */
static inline __attribute__((always_inline)) int32_t room(struct memory *restrict m, const int32_t *restrict s, int32_t v)
{
    uint32_t at = m->at;
    int32_t w, into, r0, r1, r2, r3, f0, f1, f2, f3, half, damp = s[DAMP];
    m->in = v = m->in + (((v - m->in) * damp) >> 11);
    w = m->pass[(at - AMBIENCE_P0) & (PASS - 1)] << 2;
    into = v + ((w * PASS_GAIN) >> 11);
    v = w - ((into * PASS_GAIN) >> 11);
    m->pass[at & (PASS - 1)] = store(into);
#define READ(i, n) (m->line[i][(at - (n)) & (LINE - 1)] << 2)
    r0 = READ(0, AMBIENCE_L0);
    r1 = READ(1, AMBIENCE_L1);
    r2 = READ(2, AMBIENCE_L2);
    r3 = READ(3, AMBIENCE_L3);
#undef READ
    m->f[0] = f0 = m->f[0] + (((r0 - m->f[0]) * damp) >> 11);
    m->f[1] = f1 = m->f[1] + (((r1 - m->f[1]) * damp) >> 11);
    m->f[2] = f2 = m->f[2] + (((r2 - m->f[2]) * damp) >> 11);
    m->f[3] = f3 = m->f[3] + (((r3 - m->f[3]) * damp) >> 11);
    half = (f0 + f1 + f2 + f3) >> 1;
    into = v >> INTO;
    at &= LINE - 1;
    m->line[0][at] = store((((f0 - half) * s[KEEPS]) >> 11) + into);
    m->line[1][at] = store((((f1 - half) * s[KEEPS + 1]) >> 11) + into);
    m->line[2][at] = store((((f2 - half) * s[KEEPS + 2]) >> 11) + into);
    m->line[3][at] = store((((f3 - half) * s[KEEPS + 3]) >> 11) + into);
    m->at += 1;
    return r0 - r1 + r2 - r3;
}

/* After a pause, in place of the room: one place of each line emptied, and nothing heard. */
static inline __attribute__((always_inline)) int32_t empty(struct memory *restrict m)
{
    uint32_t at = m->at;
    m->pass[at & (PASS - 1)] = 0;
    at &= LINE - 1;
    m->line[0][at] = m->line[1][at] = m->line[2][at] = m->line[3][at] = 0;
    m->at += 1;
    m->known += 1;
    return 0;
}

/* Four samples in are one of the room, by their mean; the room's come out on straight lines between them, four later. */
SOUND static void run(void *memory, const int32_t *s, int32_t *x, unsigned count)
{
    struct memory *restrict m = memory;
    int32_t turn = m->turn, sum = m->sum, now = m->now, step = m->step, out = m->out, before;
    unsigned k;
    for (k = 0; k < count && m->known < LONGEST; ++k) {          /* after a pause, while the lines are emptied */
        if (turn < 3) {
            x[k] = out += step;
            ++turn;
            continue;
        }
        x[k] = out = before = now;
        now = empty(m);
        step = (now - before) >> 2;
        turn = 0;
    }
    for (; k < count; ++k) {
        if (!turn && k + 4 <= count) {                          /* four at a time while they come so */
            sum = x[k] + x[k + 1] + x[k + 2] + x[k + 3];
            x[k] = out += step;
            x[k + 1] = out += step;
            x[k + 2] = out += step;
            k += 3;
        } else {
            sum += x[k];
            if (turn < 3) {
                x[k] = out += step;
                ++turn;
                continue;
            }
        }
        x[k] = out = before = now;
        if ((uint32_t)((sum >> 8) + LOUDEST) > 2 * LOUDEST)     /* rare: held within the room's range */
            sum = sum < 0 ? -(LOUDEST << 8) : LOUDEST << 8;
        now = room(m, s, sum >> 8) << OUT;
        step = (now - before) >> 2;
        sum = turn = 0;
    }
    m->turn = turn;
    m->sum = sum;
    m->now = now;
    m->step = step;
    m->out = out;
}

EFFECT hyperrig_fx_ambience = {
    .name = "ambience", .like = LIKE_REVERB,
    .parameters = { { 0, 100, 40, 0, "decay_pct" }, { 0, 100, 50, 0, TONO_PCT }, { 0, 100, 30, 0, MEZCLA_PCT }, { -12, 12, 0, 0, NIVEL_DB } },
    .glides = 1 << KEEPS | 1 << (KEEPS + 1) | 1 << (KEEPS + 2) | 1 << (KEEPS + 3) | 1 << DAMP,
    .cost = 3600, .bytes = sizeof(struct memory), .clear = sizeof(struct memory) - sizeof(int16_t[PASS]) - sizeof(int16_t[4][LINE]),
    .set = set, .run = run
};
