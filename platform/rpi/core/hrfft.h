/* A stand-in for the transform of the pedal's chip: the real transform of N whole numbers (256, 512, 1,024 or 2,048) to the
 * N/2 + 1 complex numbers of its spectrum, real and imaginary part in turn, and back. HyperRig code. */
#ifndef HYPERRIG_HRFFT_H
#define HYPERRIG_HRFFT_H
#include <stdint.h>

/* Powers of two that each way's results are divided by besides its own scale (forward 1, back N): [0] the forward way, [1] the
 * way back. 0 and 0 unless a trial sets them (-DHR_FFT_SHIFTS=F,B). */
extern int hr_fft_scale[2];

/* 0 when N is one of the sizes and the transform was made: forward, IN has N numbers and OUT gets N + 2 (the spectrum); back,
 * IN has N + 2 and OUT gets N. Each result is rounded to a whole number, half away from zero, and kept within 32 bits. */
int hr_fft(const int32_t *in, int32_t *out, unsigned n, int back);

#endif
