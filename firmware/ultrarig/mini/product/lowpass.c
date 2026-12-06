/* The input's low-pass, for every preset (options.c, HRSET lpf): a filter of the second order, 12 dB for each octave (Butterworth), on
 * the input before the guitar's profile and the input gain, where profiles.c is called. It takes away what is above its frequency
 * before the amp: hiss, and the harshness of a pick. Off at first; off it is one test where profiles.c would call it
 * (hyperrig_lowpass_live).
 *
 * It is the cab's high cut (cab.c) at another place, written again here so that the cab's own code stays as it is: a biquad as the
 * application runs it for its equalizers (biquad_residual), on the converter's words as they are, whose full level is 2^31: that
 * biquad adds its five products in 64 bits, which hold them at this level (the coefficients of a low-pass are under 4 together), and
 * holds what it gives within 32 bits itself. The control scan takes the frequency to the one that is set, a quarter of the way in
 * each turn, and the sound follows with the coefficients, a sixteenth of the way every 32 samples; switched on or off it is faded,
 * within 21 ms. So nothing is heard of a change but the filter. CALIB and the input meter read before this, as before the profile;
 * the measure of loudness plays its strokes in before it, as a guitar comes.
 *
 * Its ticks are counted in the room for blocks while it is on (hyperrig_lowpass_cost, in hyperrig_extra_cost).
 * HyperRig code; the names of the application are those of firmware/ultrarig. No hardware test of this code has been made. */
#include "effects.h"

enum { BLOCK = 128, WHOLE = 1 << 16, STEP = WHOLE / 1024, COEFFICIENTS = 5 };
enum { COST = 760 };                                      /* ticks a block while it is on, counted as the check measures them, with some over */

struct cut {
    int32_t biquad[10];                                   /* five coefficients of 28 bits, two samples in, two out, and what was left */
    int32_t part;                                         /* how much of the sound is the filter's: 0 to WHOLE */
    uint16_t hz;                                          /* of the goal; 0 for none yet */
    uint8_t on, moving;
    int32_t goal[COEFFICIENTS];                           /* where the coefficients go */
    uint8_t fresh, unused[3];                             /* what it remembers is to be made from the first sample */
};

extern float biquad_generator_cosine(float), biquad_generator_sine(float);
extern void biquad_residual(int32_t *x, unsigned count, int32_t *state);
void hyperrig_lowpass_sound(int32_t *block);
void hyperrig_lowpass_set(unsigned hz);
void hyperrig_lowpass_turn(void);
uint32_t hyperrig_lowpass_cost(void);

static struct cut cut;
static uint16_t wished;                                   /* Hz, or 0 for off */
/* Not 0 while there is something of it in the sound: profiles.c calls hyperrig_lowpass_sound only then. The control scan sets it in each
 * turn while a frequency is set; the sound clears it when the filter is off and has gone. */
volatile uint8_t hyperrig_lowpass_live;

/* A little of the way to the goal. They stay between two filters that are stable, and what is between those is stable too. */
SOUND static void move(struct cut *c)
{
    unsigned k, left = 0;
    for (k = 0; k < COEFFICIENTS; ++k) {
        int32_t way = c->goal[k] - c->biquad[k];
        if ((uint32_t)(way + 16) >= 32) {
            way >>= 4;
            ++left;
        }
        c->biquad[k] += way;
    }
    if (!left)
        c->moving = 0;
}

/* From the audio task, for each block of the input, before the profile. */
SOUND void hyperrig_lowpass_sound(int32_t *block)
{
    struct cut *c = &cut;
    int32_t part = c->part, step = c->on ? STEP : -STEP;
    unsigned n, i;
    if (!part && step < 0) {                              /* off, and gone */
        hyperrig_lowpass_live = 0;
        return;
    }
    if (c->fresh) {                                       /* as if the first sample had always been there: it begins without a step */
        c->biquad[5] = c->biquad[6] = c->biquad[7] = c->biquad[8] = block[0];
        c->biquad[9] = 0;
        c->fresh = 0;
    }
    if (part == WHOLE && step > 0) {                      /* all of it: the block in its place */
        if (!c->moving)
            biquad_residual(block, BLOCK, c->biquad);
        else
            for (n = 0; n < BLOCK; n += CHUNK) {
                move(c);
                biquad_residual(block + n, CHUNK, c->biquad);
            }
        return;
    }
    for (n = 0; n < BLOCK; n += CHUNK, block += CHUNK) {  /* coming or going: a little more or less of it with every sample */
        int32_t y[CHUNK];
        for (i = 0; i < CHUNK; ++i)
            y[i] = block[i];
        if (c->moving)
            move(c);
        biquad_residual(y, CHUNK, c->biquad);
        for (i = 0; i < CHUNK; ++i) {
            part = held(part + step, 0, WHOLE);
            block[i] = times(block[i], WHOLE - part, 16) + times(y[i], part, 16);
        }
    }
    c->part = part;
}

/* A coefficient in 28 bits, rounded. */
static int32_t q28(float x)
{
    return (int32_t)(x * 268435456.0f + (x < 0.0f ? -0.5f : 0.5f));
}

static void set(struct cut *c, int hz, int now)
{
    unsigned k;
    float w = hz * (2.0f * 3.14159265f / 48077.0f), cosine = biquad_generator_cosine(w), alpha = biquad_generator_sine(w) * 0.70710678f;
    float whole = 1.0f / (1.0f + alpha), b = (1.0f - cosine) * 0.5f * whole;
    c->hz = hz;
    c->goal[0] = c->goal[2] = q28(b);
    c->goal[1] = q28(2.0f * b);
    c->goal[3] = q28(2.0f * cosine * whole);
    c->goal[4] = q28((alpha - 1.0f) * whole);
    c->moving = !now;
    for (k = 0; now && k < COEFFICIENTS; ++k)
        c->biquad[k] = c->goal[k];
}

/* The frequency that is set, from options.c: 0, or 3000 to 12000. The next turns take the filter there. */
void hyperrig_lowpass_set(unsigned hz)
{
    wished = (uint16_t)hz;
}

/* Once in each turn of the control scan. */
void hyperrig_lowpass_turn(void)
{
    struct cut *c = &cut;
    int hz = wished, k;
    if (hz)
        hyperrig_lowpass_live = 1;
    if (!hz)
        c->on = 0;
    else if (!c->part) {                                  /* not heard yet */
        if (!c->on)
            c->fresh = 1;
        set(c, hz, 1);
        c->on = 1;
    } else {
        int way = hz - c->hz;
        if (way)
            set(c, c->hz + (way + (way > 0 ? 3 : -3)) / 4, 0);
        for (k = 0; k < COEFFICIENTS; ++k)                 /* also when the sound said that it was there while a new goal came */
            if (c->goal[k] != c->biquad[k])
                c->moving = 1;
        c->on = 1;
    }
}

/* The ticks it takes, for the room for blocks. */
uint32_t hyperrig_lowpass_cost(void)
{
    return wished ? COST : 0;
}
