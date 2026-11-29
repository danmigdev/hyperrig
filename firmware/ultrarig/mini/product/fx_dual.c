/* Dual delay: two repeats of one line, the first at a part of the time of the second (a dotted eighth and a quarter, for one), and
 * repeats that are held down while the guitar plays and come up when it rests. With Sync the time is a note of the tap tempo, which the
 * application keeps in tenths of a beat a minute, as its own delay does (the same notes, in the same order).
 *
 * One sample of three is kept (thirds.c). The line is read at two places that follow a new time over a tenth of a second, between two
 * samples. The second repeat goes in again as the feedback says; what is loud is bent by a knee before it is kept, so many repeats stay
 * in bounds. How loud the guitar is follows it within a millisecond up and an eighth of a second down; at a quarter of the full level and
 * louder the repeats are down by the duck, 24 dB at most. Written here; tools/effects_reference.py is the same in Python. */
#include "thirds.h"

enum { TIME = OWN, RATIO, FEED, DUCK, BEATS, PER };           /* the note of Sync: BEATS quarters in PER */
enum { KNEE = 3 << 21 /* three quarters of the full level */, SLOWLY = 10, ATTACK = 4, RELEASE = 11, LOUD = 1 << 21 };
enum { TEMPO = 12, A_QUARTER = 9615600 /* kept samples of a quarter at a tenth of a beat a minute: 16026 * 600 */, SHORTEST = 641, LONGEST = 16026 };

extern uint8_t L01c1f7f0[];                                     /* the application's: the tempo at TEMPO */
static const uint8_t beats[10] = { 0, 1, 3, 1, 1, 1, 2, 3, 2, 1 }, per[10] = { 1, 1, 4, 2, 3, 4, 1, 2, 3, 6 };

struct memory {
    struct thirds thirds;
    uint32_t written, known;
    int32_t time, first, size;                                  /* the places, in 1/65536 of a kept sample, 0 at the start; how loud */
    int32_t way, part;                                          /* the times of this part of a block, in kept samples */
    int16_t line[DELAY_LINE];                                   /* not cleared: what is not known yet is not played */
};

static void set(int32_t *s, const int16_t *p)
{
    int32_t level = hyperrig_decibels(p[5]);
    s[DRY] = p[4] <= 50 ? level : level * (100 - p[4]) / 50;
    s[WET] = p[4] >= 50 ? level : level * p[4] / 50;
    s[TIME] = p[0] * 16026 / 1000;
    s[RATIO] = p[1];
    s[FEED] = p[2] * 58982 / 100;                               /* 0.9 at 100 */
    s[DUCK] = p[3] * 61440 / 100;                               /* 24 dB down at 100 */
    s[BEATS] = beats[p[6]];
    s[PER] = per[p[6]];
}

/* Between two kept samples. */
SOUND static int32_t read(const struct memory *m, int32_t place)
{
    uint32_t whole = (uint32_t)place >> 16;
    int32_t a = whole < m->known ? m->line[(m->written - 1 - whole) & (DELAY_LINE - 1)] : 0;
    int32_t b = whole + 1 < m->known ? m->line[(m->written - 2 - whole) & (DELAY_LINE - 1)] : 0;
    return (a << 9) + (((b - a) * ((place >> 9) & 127)) << 2);
}

/* One kept sample in, one out. */
SOUND static int32_t kept(void *memory, const int32_t *s, int32_t v)
{
    struct memory *restrict m = memory;
    int32_t way = m->way << 16, part = m->part << 16, a, b, size, down, w;
    m->time = m->time ? m->time + ((way - m->time) >> SLOWLY) : way;
    m->first = m->first ? m->first + ((part - m->first) >> SLOWLY) : part;
    a = read(m, m->first);
    b = read(m, m->time);
    size = v < 0 ? -v : v;
    m->size += (size - m->size) >> (size > m->size ? ATTACK : RELEASE);
    down = UNITY - times((m->size < LOUD ? m->size : LOUD) >> 5, s[DUCK], 16);
    w = v + times(b, s[FEED], 16);
    size = w < 0 ? -w : w;
    if (size > KNEE) {
        size = KNEE + ((size - KNEE) >> 2);
        w = w < 0 ? -size : size;
    }
    m->line[m->written++ & (DELAY_LINE - 1)] = sixteen(w);
    if (m->known < DELAY_LINE)
        ++m->known;
    return times((a + b) >> 1, down, 16);
}

SOUND static void run(void *memory, const int32_t *s, int32_t *x, unsigned count)
{
    struct memory *restrict m = memory;
    int32_t time = s[TIME], tenths;
    if (s[BEATS]) {
        tenths = held(*(volatile int32_t *)(L01c1f7f0 + TEMPO), 400, 3000);
        time = held(A_QUARTER * s[BEATS] / (tenths * s[PER]), SHORTEST, LONGEST);
    }
    m->way = time;
    m->part = time * s[RATIO] / 100;
    hyperrig_thirds(memory, kept, s, x, count);
}

EFFECT hyperrig_fx_dual = {
    .name = "dual", .like = LIKE_DELAY,
    .parameters = { { 40, 1000, 500, 0, TIEMPO_MS }, { 25, 100, 75, 0, "ratio_pct" }, { 0, 100, 30, 0, REALIM_PCT }, { 0, 100, 50, 0, "duck_pct" },
                    { 0, 100, 35, 0, MEZCLA_PCT }, { -12, 12, 0, 0, NIVEL_DB }, { 0, 9, 0, 0, "sync" } },
    .glides = 1 << FEED | 1 << DUCK,
    .cost = 7400, .bytes = sizeof(struct memory), .clear = sizeof(struct memory) - sizeof(int16_t[DELAY_LINE]), .set = set, .run = run
};
