/* See hrcab.h.
 *
 * The convolution is the uniformly partitioned one: the response is cut into pieces of one block, each kept as the transform of
 * that piece followed by a block of zeros; of the sound the transforms of the last two blocks together are kept, one for each piece.
 * A block of output is the sum over the pieces of (the sound's transform from so many blocks ago) times (the piece's), transformed
 * back, of which the second half is free of the wrap-around. One transform forth and one back a block, whatever the length. */
#include <math.h>
#include <stdlib.h>
#include <string.h>
#include "hrcab.h"
#include "hrwav.h"

#ifndef M_PI
#define M_PI 3.14159265358979323846
#endif

enum { FADE = 32, WINGS = 32, EARLY = 8 };

struct hr_cab {
    unsigned block, size, pieces, newest;
    float *cosine, *sine;               /* size / 2 each */
    unsigned *swap;                     /* the place of each number with its bits in reverse */
    float *h_re, *h_im;                 /* pieces * size: the response */
    float *x_re, *x_im;                 /* pieces * size: the sound, the newest at `newest` */
    float *window;                      /* the block before and this one */
    float *re, *im;                     /* size each, to work in */
};

/* In place, size a power of two. Back: without the division by the size. */
static void transform(const struct hr_cab *c, float *re, float *im, int back)
{
    unsigned n = c->size, i, half, step, k;
    for (i = 0; i < n; ++i) {
        unsigned j = c->swap[i];
        if (j > i) {
            float t = re[i];
            re[i] = re[j];
            re[j] = t;
            t = im[i];
            im[i] = im[j];
            im[j] = t;
        }
    }
    for (half = 1, step = n / 2; half < n; half *= 2, step /= 2)
        for (i = 0; i < n; i += 2 * half)
            for (k = 0; k < half; ++k) {
                float wr = c->cosine[k * step], wi = back ? c->sine[k * step] : -c->sine[k * step];
                float xr = re[i + k + half] * wr - im[i + k + half] * wi, xi = re[i + k + half] * wi + im[i + k + half] * wr;
                re[i + k + half] = re[i + k] - xr;
                im[i + k + half] = im[i + k] - xi;
                re[i + k] += xr;
                im[i + k] += xi;
            }
}

struct hr_cab *hr_cab_new(const float *taps, unsigned count, unsigned block)
{
    struct hr_cab *c;
    unsigned i, p, bits = 0;
    if (!count || count > HR_CAB_TAPS || (block != 32 && block != 64 && block != 128))
        return 0;
    c = calloc(1, sizeof *c);
    if (!c)
        return 0;
    c->block = block;
    c->size = 2 * block;
    c->pieces = (count + block - 1) / block;
    c->cosine = malloc(block * sizeof(float));
    c->sine = malloc(block * sizeof(float));
    c->swap = malloc(c->size * sizeof(unsigned));
    c->h_re = calloc((size_t)c->pieces * c->size, sizeof(float));
    c->h_im = calloc((size_t)c->pieces * c->size, sizeof(float));
    c->x_re = calloc((size_t)c->pieces * c->size, sizeof(float));
    c->x_im = calloc((size_t)c->pieces * c->size, sizeof(float));
    c->window = calloc(c->size, sizeof(float));
    c->re = calloc(c->size, sizeof(float));
    c->im = calloc(c->size, sizeof(float));
    if (!c->cosine || !c->sine || !c->swap || !c->h_re || !c->h_im || !c->x_re || !c->x_im || !c->window || !c->re || !c->im) {
        hr_cab_free(c);
        return 0;
    }
    while ((1u << bits) < c->size)
        ++bits;
    for (i = 0; i < c->size; ++i) {
        unsigned j = 0, b;
        for (b = 0; b < bits; ++b)
            j |= (i >> b & 1) << (bits - 1 - b);
        c->swap[i] = j;
    }
    for (i = 0; i < block; ++i) {
        c->cosine[i] = (float)cos(2.0 * M_PI * i / c->size);
        c->sine[i] = (float)sin(2.0 * M_PI * i / c->size);
    }
    for (p = 0; p < c->pieces; ++p) {
        float *re = c->h_re + (size_t)p * c->size, *im = c->h_im + (size_t)p * c->size;
        for (i = 0; i < block && p * block + i < count; ++i)
            re[i] = taps[p * block + i];
        transform(c, re, im, 0);
    }
    return c;
}

void hr_cab_run(struct hr_cab *c, float *samples)
{
    unsigned n = c->size, b = c->block, p, i;
    float *x_re = c->x_re + (size_t)c->newest * n, *x_im = c->x_im + (size_t)c->newest * n;
    float scale = 1.0f / (float)n;
    memcpy(c->window, c->window + b, b * sizeof(float));
    memcpy(c->window + b, samples, b * sizeof(float));
    memcpy(x_re, c->window, n * sizeof(float));
    memset(x_im, 0, n * sizeof(float));
    transform(c, x_re, x_im, 0);
    memset(c->re, 0, n * sizeof(float));
    memset(c->im, 0, n * sizeof(float));
    for (p = 0; p < c->pieces; ++p) {
        unsigned from = (c->newest + c->pieces - p) % c->pieces;
        const float *a_re = c->x_re + (size_t)from * n, *a_im = c->x_im + (size_t)from * n;
        const float *h_re = c->h_re + (size_t)p * n, *h_im = c->h_im + (size_t)p * n;
        for (i = 0; i < n; ++i) {
            c->re[i] += a_re[i] * h_re[i] - a_im[i] * h_im[i];
            c->im[i] += a_re[i] * h_im[i] + a_im[i] * h_re[i];
        }
    }
    transform(c, c->re, c->im, 1);
    for (i = 0; i < b; ++i)
        samples[i] = c->re[b + i] * scale;
    c->newest = (c->newest + 1) % c->pieces;
}

void hr_cab_free(struct hr_cab *c)
{
    if (!c)
        return;
    free(c->cosine);
    free(c->sine);
    free(c->swap);
    free(c->h_re);
    free(c->h_im);
    free(c->x_re);
    free(c->x_im);
    free(c->window);
    free(c->re);
    free(c->im);
    free(c);
}

/* The value between the samples: a sinc of WINGS crossings a side under a Hann window, with its corner at the lower of the two
 * rates. `at` is counted in samples of the source. */
static double between(const float *x, long count, double at, double corner)
{
    long first = (long)floor(at) - (long)(WINGS / corner), last = (long)floor(at) + (long)(WINGS / corner) + 1, k;
    double sum = 0.0, reach = WINGS / corner;
    for (k = first < 0 ? 0 : first; k <= last && k < count; ++k) {
        double d = at - (double)k, s = d * corner * M_PI;
        double sinc = fabs(d) < 1e-9 ? 1.0 : sin(s) / s;
        if (fabs(d) >= reach)
            continue;
        sum += x[k] * sinc * (0.5 + 0.5 * cos(M_PI * d / reach));
    }
    return sum * corner;
}

float *hr_cab_file(const char *path, unsigned rate, unsigned most, unsigned *count)
{
    struct hr_wav wav;
    float *first, *taps;
    long i, length;
    int cut = 0;
    *count = 0;
    if (!most || most > HR_CAB_TAPS)
        most = HR_CAB_TAPS;
    if (hr_wav_read(path, &wav) || wav.frames < 1)
        return 0;
    first = malloc((size_t)wav.frames * sizeof *first);
    if (!first) {
        hr_wav_free(&wav);
        return 0;
    }
    for (i = 0; i < wav.frames; ++i)
        first[i] = wav.samples[(size_t)i * wav.channels];
    length = wav.rate == rate ? wav.frames : (long)ceil((double)wav.frames * rate / wav.rate) + EARLY;
    if (length > (long)most) {
        length = (long)most;
        cut = 1;
    }
    taps = malloc((size_t)length * sizeof *taps);
    if (taps) {
        if (wav.rate == rate)
            memcpy(taps, first, (size_t)length * sizeof *taps);
        else {
            /* A response is as loud at the new rate when each tap is the old response's value there times old rate over new. What
             * the new rate puts before a response's first sample is kept for EARLY taps: without them a response that begins at
             * once would lose a part of its level. So a cab from a file at another rate comes EARLY samples later. */
            double ratio = (double)wav.rate / rate, corner = ratio > 1.0 ? 1.0 / ratio : 1.0;
            for (i = 0; i < length; ++i)
                taps[i] = (float)(between(first, wav.frames, (double)(i - EARLY) * ratio, corner) * ratio);
        }
        if (cut && length > FADE)
            for (i = 0; i < FADE; ++i)
                taps[length - FADE + i] *= (float)(FADE - 1 - i) / (float)FADE;
        *count = (unsigned)length;
    }
    free(first);
    hr_wav_free(&wav);
    return taps;
}

/* The two cuts, as the well-known formulas of the audio cookbook give them for a Q of the square root of a half. */
static void cut_of(struct hr_cut *cut, double hz, double rate, int low)
{
    double w = 2.0 * M_PI * hz / rate, cosine = cos(w), alpha = sin(w) / sqrt(2.0), a0 = 1.0 + alpha;
    double edge = low ? (1.0 + cosine) / 2.0 : (1.0 - cosine) / 2.0;
    cut->b0 = edge / a0;
    cut->b1 = (low ? -2.0 : 2.0) * edge / a0;
    cut->b2 = edge / a0;
    cut->a1 = -2.0 * cosine / a0;
    cut->a2 = (1.0 - alpha) / a0;
    cut->z1 = cut->z2 = 0.0;
}

void hr_cut_low(struct hr_cut *cut, double hz, double rate)
{
    cut_of(cut, hz, rate, 1);
}

void hr_cut_high(struct hr_cut *cut, double hz, double rate)
{
    cut_of(cut, hz, rate, 0);
}

void hr_cut_run(struct hr_cut *cut, float *samples, unsigned count)
{
    double z1 = cut->z1, z2 = cut->z2;
    unsigned i;
    for (i = 0; i < count; ++i) {
        double x = samples[i], y = cut->b0 * x + z1;
        z1 = cut->b1 * x - cut->a1 * y + z2;
        z2 = cut->b2 * x - cut->a2 * y;
        samples[i] = (float)y;
    }
    cut->z1 = fabs(z1) < 1e-30 ? 0.0 : z1;         /* silence stays plain numbers */
    cut->z2 = fabs(z2) < 1e-30 ? 0.0 : z2;
}
