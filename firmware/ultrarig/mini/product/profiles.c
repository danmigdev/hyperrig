/* Guitar profiles: the input as each guitar needs it, for every preset.
 *
 * Up to four profiles, and the one in use, or none: the pedal as it was. A profile has a name, an offset of the input in half dB, a
 * low cut, an input gate, and the level that was measured for that guitar, which only the editor uses. The audio task calls
 * hyperrig_profile_input with each block of the input after the high-pass, the whine filter and the input meter, where it applies
 * the input gain (the label L01c0236e): the low cut and the gate run on the block in place, and the gain comes back times the
 * offset. The input gain of the preset that is stored is not touched, and the application goes from the gain of the last block to
 * the new one within a block, so a change of profile is smooth. CALIB and the input meter read before this: they hear the guitar as
 * it is. With none in use the block and the gain are left as they are. The input's low-pass (lowpass.c), which is for every preset
 * and no part of a profile, runs on the block first, with a profile in use or with none.
 *
 * The low cut is two sections of the first order (12 dB an octave), each at 0.644 times the frequency, so that the two are 3 dB
 * down there. The gate opens within a block when a block's peak reaches its threshold, stays open 50 ms after the last one that
 * did, and closes over 40 ms; it opens again at the threshold and not below it less 6 dB, so that a note that fades does not
 * flutter. The input is the converter's words, whose full level is 2^31; the sections run on a sixteenth of them.
 *
 * The ticks of the low cut and of the gate are counted in the room for blocks (hyperrig_profile_cost, added to
 * effect_setup_total_cost by hyperrig_extra_cost, as the global EQ's are): the application then refuses a block that does not fit, and eases one when a
 * preset is over, as it does for the EQ.
 *
 * GTR: the profiles and the one in use; GTR n: that one in use, 0 to 3, or -1 for none; GTR =<132 hex digits>: all of it, as it
 * is stored. The answer is always GTR <in use> <the 66 bytes>. What is out of its range leaves everything as it was.
 *
 * Kept as the section 'G' of HyperRig's own record (own.c), which GSAVE writes: read once, in the main task, at the first turn of
 * the control scan; a section that does not fit is left, and the pedal starts with none in use.
 *
 * HyperRig code; the names of the application are those of firmware/ultrarig. No hardware test of this code has been made. */
#include <stdint.h>
#include "effects.h"

enum { PROFILES = 4, NAME = 10, FORMAT = 1, BYTES = 2 + 16 * PROFILES, BLOCK = 128 };
enum { OFFSET_LOW = -24, OFFSET_HIGH = 40, CUT_LOW = 4, CUT_HIGH = 80, GATE_LOW = -90, GATE_HIGH = -20, NO_LEVEL = -32768 };
enum { HOLD_BLOCKS = 19, SHUT_BLOCKS = 15, DOWN = UNITY / SHUT_BLOCKS + 1, GAIN_MOST = (1 << 20) - 1, SECTION = 644 };
enum { COST_BASE = 16, COST_CUT = 900, COST_GATE = 650 };     /* ticks a block, counted as the check measures them, with some over */
enum { STEP_Q30 = 140327 };                       /* 2 pi / 48,077 Hz, of 2^30: the frequency of a section, a hertz at a time */
enum { HALF_DB = 69419 };                         /* 0.5 dB up, of 2^16 */

extern void bond_records_and_prints_print_b(const char *format, ...);
int hyperrig_profile_console(const char *rest);
int32_t hyperrig_profile_input(int32_t *block, int32_t gain);
void hyperrig_profile_choose(int which);
void hyperrig_profile_next(void);
void hyperrig_profiles_export(uint8_t *to);
int hyperrig_profiles_import(const uint8_t *from);
unsigned hyperrig_profiles_put(uint8_t *to, unsigned room);
void hyperrig_profile_turn(void);
uint32_t hyperrig_profile_cost(void);
void hyperrig_lowpass_sound(int32_t *block);                                         /* lowpass.c */
extern volatile uint8_t hyperrig_lowpass_live;                                       /* not 0 while the low-pass is in the sound */
const uint8_t *hyperrig_own_section(unsigned letter, unsigned *length);     /* own.c */

struct profile {
    char name[NAME];                              /* plain letters, the rest zeros */
    int8_t offset;                                /* half dB, OFFSET_LOW to OFFSET_HIGH */
    uint8_t cut;                                  /* 0 off, or 5 Hz steps, CUT_LOW to CUT_HIGH */
    int8_t gate;                                  /* 0 off, or dB of the full level, GATE_LOW to GATE_HIGH */
    uint8_t spare;
    int16_t level;                                /* what was measured, tenths of dB; NO_LEVEL */
};
static struct stored {
    uint8_t format;
    int8_t active;                                /* -1: none */
    struct profile profile[PROFILES];
} kept = { FORMAT, -1, {{"", 0, 0, 0, 0, NO_LEVEL}, {"", 0, 0, 0, 0, NO_LEVEL}, {"", 0, 0, 0, 0, NO_LEVEL}, {"", 0, 0, 0, 0, NO_LEVEL}} };
_Static_assert(sizeof(struct profile) == 16 && sizeof kept == BYTES, "the stored form");

/* What the sound uses, made from the profile in use; the audio task reads the one that `shown` names. */
struct live {
    uint32_t serial;                              /* a new one starts the sections and the gate afresh */
    int32_t gain;                                 /* the offset, of 2^16; 0: no profile */
    int32_t a;                                    /* the sections' coefficient, of 2^30; 0: no low cut */
    int32_t open, shut;                           /* peaks that open and that let it close; 0: no gate */
};
static struct live live[2];
static volatile uint8_t shown;
static uint32_t serials;
static uint8_t read;                              /* the record was read */

static struct {
    uint32_t serial;
    int32_t s, y1, y2;                            /* the last input, of a sixteenth, and the two sections */
    int32_t g;                                    /* the gate's gain, of 2^16 */
    uint8_t hold;                                 /* blocks it stays open */
} run;

static int32_t power(int32_t db_halves)
{
    int32_t whole = db_halves >> 1, g = hyperrig_decibels(whole);
    return db_halves & 1 ? times(g, HALF_DB, 16) : g;
}

static void make_live(void)
{
    struct live *l = &live[!shown];
    l->serial = ++serials;
    l->gain = l->a = l->open = l->shut = 0;
    if (kept.active >= 0) {
        const struct profile *p = &kept.profile[(unsigned)kept.active];
        l->gain = power(p->offset);
        if (p->cut) {
            int64_t w = (int64_t)p->cut * 5 * SECTION / 1000 * STEP_Q30;        /* of 2^30 */
            int64_t one = (int64_t)1 << 30, a = one - w + ((w * w) >> 31) - ((((w * w) >> 30) * w) / 6 >> 30);
            l->a = (int32_t)a;                                                   /* e to the minus w */
        }
        if (p->gate) {
            l->open = (int32_t)((int64_t)hyperrig_decibels(p->gate) << 15);
            l->shut = l->open >> 1;
            if (l->shut < 1)
                l->shut = 1;
        }
    }
    shown = !shown;
}

/* From the audio task, for each block of the input: the gain of the input, to be applied in place of the one it gave. */
SOUND int32_t hyperrig_profile_input(int32_t *block, int32_t gain)
{
    const struct live *l = &live[shown];
    int32_t out;
    unsigned i;
    if (hyperrig_lowpass_live)
        hyperrig_lowpass_sound(block);
    if (!l->gain)
        return gain;
    if (run.serial != l->serial) {
        run.serial = l->serial;
        run.s = block[0] >> 4;
        run.y1 = run.y2 = 0;
        run.g = UNITY;
        run.hold = HOLD_BLOCKS;
    }
    if (l->a) {
        int32_t s = run.s, y1 = run.y1, y2 = run.y2, a = l->a;
        for (i = 0; i < BLOCK; ++i) {
            int32_t x = block[i] >> 4, was1 = y1, v;
            y1 = times(y1 + x - s, a, 30);
            s = x;
            y2 = times(y2 + y1 - was1, a, 30);
            v = held(y2, -(1 << 27), (1 << 27) - 1);
            block[i] = v << 4;
        }
        run.s = s, run.y1 = y1, run.y2 = y2;
    }
    if (l->open) {
        int32_t peak = 0, from = run.g, to, step;
        for (i = 0; i < BLOCK; ++i) {
            int32_t v = block[i] < 0 ? -(block[i] + 1) : block[i];
            peak = v > peak ? v : peak;
        }
        if (peak >= l->open || (run.g == UNITY && peak >= l->shut))
            run.hold = HOLD_BLOCKS;
        if (peak >= l->open)
            to = UNITY;
        else if (run.hold) {
            --run.hold;
            to = from;
        } else
            to = from > DOWN ? from - DOWN : 0;
        run.g = to;
        if (from == UNITY && to == UNITY)
            ;
        else if (!from && !to)
            for (i = 0; i < BLOCK; ++i)
                block[i] = 0;
        else {
            step = (to - from) / BLOCK;
            for (i = 0; i < BLOCK; ++i) {
                from += step;
                block[i] = times(block[i], from, 16);
            }
        }
    }
    out = times(gain, l->gain, 16);
    return out < 0 ? 0 : out > GAIN_MOST ? GAIN_MOST : out;
}

/* The ticks the profile in use takes, for the room for blocks. */
uint32_t hyperrig_profile_cost(void)
{
    const struct live *l = &live[shown];
    return !l->gain ? 0 : COST_BASE + (l->a ? COST_CUT : 0) + (l->open ? COST_GATE : 0);
}

static void read_kept(void);

/* --- the choice, for the editor, and for 0.7.0's stage view, switches and MIDI --- */

static int used(unsigned k)
{
    return kept.profile[k].name[0] != 0;
}

void hyperrig_profile_choose(int which)
{
    read_kept();
    if (which < -1 || which >= PROFILES)
        return;
    kept.active = (int8_t)which;
    make_live();
}

/* The next profile that has a name, after the one in use; none when none has. */
void hyperrig_profile_next(void)
{
    int k, at;
    read_kept();
    at = kept.active;
    for (k = 1; k <= PROFILES; ++k) {
        int n = (at + k + PROFILES) % PROFILES;
        if (used((unsigned)n)) {
            hyperrig_profile_choose(n);
            return;
        }
    }
}

/* --- kept --- */

static void copy(void *to, const void *from, unsigned n)
{
    uint8_t *a = to;
    const uint8_t *b = from;
    while (n--)
        *a++ = *b++;
}

static int fits(const struct stored *s)
{
    unsigned k, c;
    if (s->format != FORMAT || s->active < -1 || s->active >= PROFILES)
        return 0;
    for (k = 0; k < PROFILES; ++k) {
        const struct profile *p = &s->profile[k];
        int ended = 0;
        for (c = 0; c < NAME; ++c) {
            uint8_t ch = (uint8_t)p->name[c];
            if (!ch)
                ended = 1;
            else if (ended || ch < 0x20 || ch > 0x7e)
                return 0;
        }
        if (p->offset < OFFSET_LOW || p->offset > OFFSET_HIGH || (p->cut && (p->cut < CUT_LOW || p->cut > CUT_HIGH))
            || (p->gate && (p->gate < GATE_LOW || p->gate > GATE_HIGH)) || p->spare)
            return 0;
    }
    return 1;
}

/* The profiles as they are stored (BYTES). */
void hyperrig_profiles_export(uint8_t *to)
{
    copy(to, &kept, sizeof kept);
}

/* 1 when they were taken; what does not fit leaves them as they are. */
int hyperrig_profiles_import(const uint8_t *from)
{
    struct stored s;
    copy(&s, from, sizeof s);
    if (!fits(&s))
        return 0;
    copy(&kept, &s, sizeof s);
    make_live();
    return 1;
}

/* The record's section 'G', the first time: the profiles and the one in use, as GSAVE kept them. */
static void read_kept(void)
{
    const uint8_t *from;
    unsigned n;
    if (read)
        return;
    read = 1;
    from = hyperrig_own_section('G', &n);
    if (from && n >= BYTES)
        hyperrig_profiles_import(from);
}

/* For own.c: the section 'G' as GSAVE keeps it. */
unsigned hyperrig_profiles_put(uint8_t *to, unsigned room)
{
    read_kept();
    if (room < BYTES)
        return 0;
    hyperrig_profiles_export(to);
    return BYTES;
}

/* Once in each turn of the control scan: the first reads what was kept, and puts the profile in use. */
void hyperrig_profile_turn(void)
{
    read_kept();
}

/* --- console --- */

static int hex(unsigned c)
{
    return c - '0' < 10 ? (int)(c - '0') : c - 'a' < 6 ? (int)(c - 'a' + 10) : -1;
}

int hyperrig_profile_console(const char *rest)
{
    uint8_t bytes[sizeof kept];
    const uint8_t *b = (const uint8_t *)&kept;
    char text[2 * sizeof kept + 1];
    unsigned n;
    read_kept();
    if (*rest == '=') {
        int high, low;
        for (n = 0; n < sizeof kept && (high = hex(rest[1 + 2 * n])) >= 0 && (low = hex(rest[2 + 2 * n])) >= 0; ++n)
            bytes[n] = high << 4 | low;
        if (n == sizeof kept && !rest[1 + 2 * n])
            hyperrig_profiles_import(bytes);
    } else if (*rest == ' ' || *rest == '-' || (*rest >= '0' && *rest <= '9')) {
        while (*rest == ' ')
            ++rest;
        if (rest[0] == '-' && rest[1] == '1' && !rest[2])
            hyperrig_profile_choose(-1);
        else if (rest[0] >= '0' && rest[0] < '0' + PROFILES && !rest[1])
            hyperrig_profile_choose(rest[0] - '0');
    }
    for (n = 0; n < 2 * sizeof kept; ++n) {
        unsigned digit = n & 1 ? b[n >> 1] & 15 : b[n >> 1] >> 4;
        text[n] = digit + (digit < 10 ? '0' : 'a' - 10);
    }
    text[n] = 0;
    bond_records_and_prints_print_b("GTR %d %s\n", kept.active, text);
    return 1;
}
