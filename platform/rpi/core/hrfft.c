/* A stand-in for the transform of the pedal's chip (hrfft.h).
 *
 * The pedal's application hands two of its effects' transforms (pitchpro, spectral) to an accelerator of its chip, which
 * no other machine has: it gives the accelerator N whole numbers and gets back the N/2 + 1 complex numbers of their spectrum,
 * or the other way round. This file does the same transform with numbers of double precision: a complex transform of N
 * points, iterative, of radix two, whose results are rounded to whole numbers. The forward way is not scaled, the way back is
 * divided by N. Its results are close to the accelerator's, not the same to the bit: how the chip rounds inside is not known
 * here.
 *
 * How the scale was found: the cab block has these transforms (256 points) in software as well. Made with the word that lets
 * it use the chip, it takes the chip's way through this file; a response and a tone through it both ways gave the same
 * output within 119 of 3.49 million at its largest (build/lift-notes/cab_two_ways.py, 8 Dec 2026). The sizes above 256 are
 * divided by N on the same rule, which no form of the application in software confirms. HyperRig code. */
#include <math.h>
#include <stdlib.h>
#include "hrfft.h"

#ifndef M_PI
#define M_PI 3.14159265358979323846
#endif

#ifndef HR_FFT_SHIFTS
#define HR_FFT_SHIFTS 0, 0
#endif
int hr_fft_scale[2] = { HR_FFT_SHIFTS };   /* -DHR_FFT_SHIFTS=F,B for a trial */

enum { LARGEST = 2048 };

static double re[LARGEST], im[LARGEST];
static double cosine[LARGEST / 2], sine[LARGEST / 2];
static unsigned made;                                   /* the size the tables are for */

static void tables(unsigned n)
{
    unsigned k;
    if (made == n)
        return;
    for (k = 0; k < n / 2; ++k) {
        cosine[k] = cos(2.0 * M_PI * k / n);
        sine[k] = sin(2.0 * M_PI * k / n);
    }
    made = n;
}

/* The complex transform of re + i im in place: forward with e^(-2 pi i k t / n), back with e^(+2 pi i k t / n), not scaled. */
static void transform(unsigned n, int back)
{
    unsigned i, j, size;
    for (i = 1, j = 0; i < n; ++i) {                    /* the order of bit-reversed places */
        unsigned bit = n >> 1;
        for (; j & bit; bit >>= 1)
            j ^= bit;
        j |= bit;
        if (i < j) {
            double t = re[i];
            re[i] = re[j];
            re[j] = t;
            t = im[i];
            im[i] = im[j];
            im[j] = t;
        }
    }
    for (size = 2; size <= n; size <<= 1) {
        const unsigned half = size / 2, step = n / size;
        unsigned start;
        for (start = 0; start < n; start += size) {
            unsigned k;
            for (k = 0; k < half; ++k) {
                const double c = cosine[k * step], s = back ? sine[k * step] : -sine[k * step];
                const unsigned a = start + k, b = a + half;
                const double xr = re[b] * c - im[b] * s, xi = re[b] * s + im[b] * c;
                re[b] = re[a] - xr;
                im[b] = im[a] - xi;
                re[a] += xr;
                im[a] += xi;
            }
        }
    }
}

static int32_t whole(double v)                          /* rounded half away from zero, kept within 32 bits */
{
    v = v < 0 ? ceil(v - 0.5) : floor(v + 0.5);
    return v >= 2147483647.0 ? INT32_MAX : v <= -2147483648.0 ? INT32_MIN : (int32_t)v;
}

int hr_fft(const int32_t *in, int32_t *out, unsigned n, int back)
{
    unsigned k;
    double scale;
    if (n != 256 && n != 512 && n != 1024 && n != 2048)
        return -1;
    tables(n);
    scale = ldexp(1.0, -hr_fft_scale[back ? 1 : 0] - (back ? (int)log2((double)n) : 0));     /* the way back is divided by N */
    if (!back) {
        for (k = 0; k < n; ++k) {
            re[k] = in[k];
            im[k] = 0;
        }
        transform(n, 0);
        for (k = 0; k <= n / 2; ++k) {
            out[2 * k] = whole(re[k] * scale);
            out[2 * k + 1] = whole(im[k] * scale);
        }
    } else {
        for (k = 0; k <= n / 2; ++k) {                  /* the spectrum of real numbers: the upper half is the lower one's mirror, conjugated */
            re[k] = in[2 * k];
            im[k] = in[2 * k + 1];
        }
        im[0] = im[n / 2] = 0;
        for (k = 1; k < n / 2; ++k) {
            re[n - k] = re[k];
            im[n - k] = -im[k];
        }
        transform(n, 1);
        for (k = 0; k < n; ++k)
            out[k] = whole(re[k] * scale);
    }
    return 0;
}
