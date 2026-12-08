/* A tuner of the Pi's own (hrtune.h).
 *
 * On the pedal the tuner's work is part of the application's main task, which the Pi does not run (only its start): there
 * the application's own TUNE says it hears nothing. This file listens instead, and the program that runs the pedal's code
 * answers TUNE with it while the application's tuner is open, in the pedal's words, with the application's reference.
 *
 * What comes in is kept twice: taken down to 12 kHz (each four samples summed), a sixth of a second, and as it comes, a
 * twelfth. An estimate takes the last 1,024 samples at 12 kHz and the period of YIN: the difference of the window with
 * itself one period later, normalised by its running mean, whose first dip under 0.15 (or its lowest point) between 1.5 kHz
 * and 30 Hz is the period. That period is then looked for again at 48 kHz, near four times it, with the plain difference
 * over 2,048 samples, and placed between its neighbours by a parabola: a short period is found to a fraction of a sample.
 * Below -60 dB of full level, or when the dip is not clear, no note is heard. Not the pedal's own method: its results are
 * close, its counts (n, ons) its own. The level is reckoned as the pedal's tuner reckons it (main_task_main_task): the largest
 * of the last samples as 16 bits, raised by 1.122 at a time until it is above full level, a tenth of a dB less each tenth:
 * -130 for a sine at a quarter of full level. HyperRig code. */
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "hrtune.h"

enum {
    RATE = 12000, COARSE = 2048, WINDOW = 1024, SHORTEST = RATE / 1500, LONGEST = RATE / 30,
    FINE = 4096, FINE_WINDOW = 2048, NEAR = 6,                      /* at 48 kHz: the ring, the window, how far from four times the period */
    PEAK = 2800                                                     /* the samples whose largest is the level: 58 ms */
};

/* The level as the pedal's tuner gives it, in tenths of a dB: -1440 for nothing. */
static int pedal_level(const struct hr_tune *t)
{
    uint32_t peak = 0;
    uint64_t v;
    int level = 0;
    unsigned i;
    for (i = 1; i <= PEAK; ++i) {
        const uint32_t p = (uint32_t)(fabsf(t->fine[(t->fine_at + FINE - i) % FINE]) * 32768.0f);
        if (p > peak)
            peak = p;
    }
    if ((int32_t)(peak << 7) < 1)
        return -1440;
    for (v = (uint64_t)peak * 128u * 1000u; level >= -1439 && v <= 4194303999u; level -= 10)
        v = v * 1122u / 1000u;
    return level;
}

void hr_tune_feed(struct hr_tune *t, const int32_t *in, unsigned count)
{
    unsigned i;
    if (!t->coarse && (!(t->coarse = calloc(COARSE, sizeof *t->coarse)) || !(t->fine = calloc(FINE, sizeof *t->fine)))) {
        free(t->coarse);
        t->coarse = 0;
        return;
    }
    for (i = 0; i < count; ++i) {
        const float v = (float)in[i] / 8388608.0f;
        t->fine[t->fine_at] = v;
        t->fine_at = (t->fine_at + 1) % FINE;
        t->sum += v;
        if (++t->part == 4) {
            t->coarse[t->coarse_at] = t->sum * 0.25f;
            t->coarse_at = (t->coarse_at + 1) % COARSE;
            t->part = 0;
            t->sum = 0;
        }
    }
}

/* The period in samples at 12 kHz, 0 for none; QUALITY gets how clear it is (0 to 1). */
static int coarse_period(const float *x, double *quality)
{
    static double d[LONGEST + 2];
    double running = 0;
    int tau, best = 0;
    for (tau = 1; tau <= LONGEST + 1; ++tau) {
        double s = 0;
        int j;
        for (j = 0; j < WINDOW; ++j) {
            const double v = (double)x[j] - x[j + tau];
            s += v * v;
        }
        running += s;
        d[tau] = running > 0 ? s * tau / running : 1.0;
    }
    for (tau = SHORTEST; tau <= LONGEST; ++tau)
        if (d[tau] < 0.15) {
            while (tau < LONGEST && d[tau + 1] < d[tau])
                ++tau;
            best = tau;
            break;
        }
    if (!best) {
        for (tau = SHORTEST; tau <= LONGEST; ++tau)
            if (!best || d[tau] < d[best])
                best = tau;
        if (d[best] > 0.35)
            return *quality = 0, 0;
    }
    *quality = 1.0 - d[best];
    return best;
}

/* The period at 48 kHz near four times the coarse one, to a fraction of a sample. */
static double fine_period(const float *x, int coarse)
{
    double d[2 * NEAR + 3];
    const int from = 4 * coarse - NEAR - 1;
    int k, best = 1;
    for (k = 0; k < 2 * NEAR + 3; ++k) {
        const int tau = from + k;
        double s = 0;
        int j;
        for (j = 0; j < FINE_WINDOW; ++j) {
            const double v = (double)x[j] - x[j + tau];
            s += v * v;
        }
        d[k] = s;
    }
    for (k = 2; k < 2 * NEAR + 2; ++k)
        if (d[k] < d[best])
            best = k;
    {
        const double a = d[best - 1], b = d[best], c = d[best + 1], bend = a - 2 * b + c;
        return from + best + (bend > 0 ? 0.5 * (a - c) / bend : 0.0);
    }
}

size_t hr_tune_line(struct hr_tune *t, double reference, char *out, size_t room)
{
    static const char *const names[12] = { "C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B" };
    static float x[WINDOW + LONGEST + 1], y[FINE];
    const unsigned need = WINDOW + LONGEST + 1;
    double power = 0, quality = 0, tau = 0;
    int level, k, written, coarse = 0;
    unsigned i;
    if (!t->coarse)
        return (size_t)snprintf(out, room, "TUNE - n=%lu level=-1440 ons=%lu\n", t->n, t->ons);
    for (i = 0; i < need; ++i)                          /* the last samples, oldest first */
        x[i] = t->coarse[(t->coarse_at + COARSE - need + i) % COARSE];
    for (i = need - WINDOW; i < need; ++i)
        power += (double)x[i] * x[i];
    power /= WINDOW;
    level = pedal_level(t);
    if (power > 1e-12 && 10.0 * log10(power) + 3.0103 >= -60.0)       /* as loud as a sine of -60 dB or more */
        coarse = coarse_period(x, &quality);
    if (coarse) {
        for (i = 0; i < FINE; ++i)
            y[i] = t->fine[(t->fine_at + i) % FINE];
        tau = fine_period(y + FINE - FINE_WINDOW - (4 * coarse + NEAR + 2), coarse);    /* the newest that the window and its lag hold */
    }
    if (tau <= 0) {
        t->sounding = 0;
        written = snprintf(out, room, "TUNE - n=%lu level=%d ons=%lu\n", t->n, level, t->ons);
    } else {
        const double hz = 4.0 * RATE / tau, semitones = 12.0 * log2(hz / reference);
        const int nearest = (int)floor(semitones + 0.5), from_c = nearest + 9;     /* A is the tenth note from C */
        const int octave = 4 + (int)floor(from_c / 12.0), name = ((from_c % 12) + 12) % 12;
        const long tenths = lround(fabs(semitones - nearest) * 1000.0), centi = lround(hz * 100.0);
        ++t->n;
        if (!t->sounding)
            ++t->ons;
        t->sounding = 1;
        k = (int)lround(quality * 100.0);
        written = snprintf(out, room, "TUNE %s%d hz=%ld.%02ld cents=%c%ld.%ld conf=%d n=%lu level=%d ons=%lu\n", names[name], octave,
                           centi / 100, centi % 100, semitones - nearest < 0 ? '-' : '+', tenths / 10, tenths % 10, k, t->n, level, t->ons);
    }
    return written < 0 ? 0 : (size_t)written < room ? (size_t)written : room - 1;
}
