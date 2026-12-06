/* A cab: an impulse response from a WAV file, convolved with the sound in partitions of one block, so that it adds no delay
 * whatever its length; and the two cuts that follow it. Written for this platform: nothing of the pedal's application is in it.
 * Floating point, 1.0 the full level. HyperRig code; nothing of it has run on a Raspberry Pi. */
#ifndef HYPERRIG_RPI_HRCAB_H
#define HYPERRIG_RPI_HRCAB_H

enum { HR_CAB_TAPS = 16384 };            /* the longest response: a third of a second at 48 kHz */

struct hr_cab;

/* The taps of a WAV file's first channel at the rate asked for, at most `most` of them (0: HR_CAB_TAPS), the last 32 faded out when
 * the response was cut. A file at another rate is resampled, and scaled so that the cab is as loud as it was. 0 when the file is
 * not a WAV file or has nothing. The taps are the caller's, to free(). */
float *hr_cab_file(const char *path, unsigned rate, unsigned most, unsigned *count);

struct hr_cab *hr_cab_new(const float *taps, unsigned count, unsigned block);   /* block: 32, 64 or 128 frames a run */
void hr_cab_run(struct hr_cab *cab, float *samples);                            /* one block, in place */
void hr_cab_free(struct hr_cab *cab);

/* A cut of 12 dB an octave, flat up to its corner (Butterworth). */
struct hr_cut {
    double b0, b1, b2, a1, a2, z1, z2;
};

void hr_cut_low(struct hr_cut *cut, double hz, double rate);    /* takes away what is below hz */
void hr_cut_high(struct hr_cut *cut, double hz, double rate);   /* takes away what is above hz */
void hr_cut_run(struct hr_cut *cut, float *samples, unsigned count);
#endif
