/* The pedal's whole sound path over a WAV file (core/hrpedal.c), and what a block of it costs on this machine.
 *
 *     hr_pedal IMAGE IN.wav OUT.wav [--mode M] [--path P] [--line TEXT] [EFFECT[:parameter=number...] ...]
 *     hr_pedal --list
 *
 * IMAGE is base-image.bin of the folder that tools/lift_base_pedal.py wrote. The left channel of IN.wav goes in, block for block
 * of 128 frames at 48 kHz, as the pedal's converter gives it; OUT.wav has the pedal's two outputs. Mode 2, the default, is the
 * mode the pedal plays in: the capture that the application carries, its chain and what stands behind them; mode 1 passes the
 * input through. Each EFFECT is one of the pedal's own, made at the end of path P (0, the default: before the capture; 1: behind
 * it), with the parameters the pedal's console has for it. Says the time of a block: the middle one, the longest, and how many
 * were longer than the block lasts. --line gives a line to the pedal's console where it stands among the effects, and prints
 * its answer ("CSAVE 0 NAME", then "FXA Q 99 nam" on a Raspberry Pi's build). This is a run from a file: no sound card, and
 * nothing that an ear has judged. */
#define _POSIX_C_SOURCE 199309L
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include "hrpedal.h"
#include "hrwav.h"

static void said(const uint8_t *bytes, unsigned count, void *to)
{
    (void)to;
    fwrite(bytes, 1, count, stdout);
}

static int by_time(const void *a, const void *b)
{
    double x = *(const double *)a, y = *(const double *)b;
    return x < y ? -1 : x > y;
}

int main(int argc, char **argv)
{
    struct hr_wav in;
    float *out;
    double *took;
    long blocks, b, late = 0;
    int mode = 2, path = 0, switched_on = 0, k, i;
    if (argc == 2 && !strcmp(argv[1], "--list")) {
        unsigned n;
        for (n = 0; hr_pedal_name(n); ++n)
            printf("%d %s\n", hr_pedal_type(hr_pedal_name(n)), hr_pedal_name(n));
        return 0;
    }
    if (argc < 4)
        return fprintf(stderr, "usage: hr_pedal IMAGE IN.wav OUT.wav [--mode M | --on] [--path P] [--line TEXT] [EFFECT[:parameter=number...] ...]\n"), 2;
    for (k = 4; k < argc; ++k)
        if (!strcmp(argv[k], "--mode") && k + 1 < argc)
            mode = atoi(argv[k + 1]);
        else if (!strcmp(argv[k], "--on"))             /* as a pedal that is switched on (hr_pedal_switch_on), not the checks' start */
            switched_on = 1;
    if (hr_wav_read(argv[2], &in) || in.rate != 48000)
        return fprintf(stderr, "%s is no WAV file at 48 kHz\n", argv[2]), 1;
    if (switched_on ? hr_pedal_switch_on(argv[1]) : hr_pedal_start(argv[1], mode))
        return fprintf(stderr, "the pedal does not start: %s\n", hr_pedal_fault()), 1;
    for (k = 4; k < argc; ++k) {
        char *name = argv[k], *rest, *next;
        int place;
        if (!strcmp(name, "--mode")) {
            ++k;
            continue;
        }
        if (!strcmp(name, "--on"))
            continue;
        if (!strcmp(name, "--path") && k + 1 < argc) {
            path = atoi(argv[++k]);
            continue;
        }
        if (!strcmp(name, "--line") && k + 1 < argc) {  /* a line of the pedal's console, in its place among the effects; its answer */
            hr_pedal_line(argv[++k], said, 0);
            if (hr_pedal_fault())
                return fprintf(stderr, "the pedal stopped at \"%s\": %s\n", argv[k], hr_pedal_fault()), 1;
            continue;
        }
        rest = strchr(name, ':');
        if (rest)
            *rest++ = 0;
        place = hr_pedal_effect(path, hr_pedal_type(name));
        if (place < 0)
            return fprintf(stderr, "the pedal does not make \"%s\" (%d)%s%s\n", name, place, hr_pedal_fault() ? ": " : "", hr_pedal_fault() ? hr_pedal_fault() : ""), 1;
        for (; rest && *rest; rest = next) {
            char *equals;
            next = strchr(rest, ':');
            if (next)
                *next++ = 0;
            equals = strchr(rest, '=');
            if (!equals)
                return fprintf(stderr, "\"%s\" is not parameter=number\n", rest), 1;
            *equals = 0;
            if (hr_pedal_set(place, rest, atoi(equals + 1)))
                return fprintf(stderr, "%s has no parameter \"%s\"\n", name, rest), 1;
        }
    }
    blocks = in.frames / HR_PEDAL_FRAMES;
    out = calloc((size_t)blocks * HR_PEDAL_FRAMES * 2 + 2, sizeof *out);
    took = calloc((size_t)blocks + 1, sizeof *took);
    if (!out || !took)
        return 1;
    for (b = 0; b < blocks; ++b) {
        int32_t x[HR_PEDAL_FRAMES], left[HR_PEDAL_FRAMES], right[HR_PEDAL_FRAMES];
        struct timespec from, to;
        for (i = 0; i < HR_PEDAL_FRAMES; ++i) {
            float v = in.samples[(size_t)(b * HR_PEDAL_FRAMES + i) * in.channels] * 8388608.0f;
            x[i] = v >= 8388607.0f ? 8388607 : v <= -8388608.0f ? -8388608 : (int32_t)lrintf(v);
        }
        clock_gettime(CLOCK_MONOTONIC, &from);
        hr_pedal_block(x, left, right);
        clock_gettime(CLOCK_MONOTONIC, &to);
        took[b] = (double)(to.tv_sec - from.tv_sec) * 1e6 + (double)(to.tv_nsec - from.tv_nsec) / 1e3;
        late += took[b] > HR_PEDAL_FRAMES * 1e6 / 48000.0;
        for (i = 0; i < HR_PEDAL_FRAMES; ++i) {
            out[(size_t)(b * HR_PEDAL_FRAMES + i) * 2] = (float)left[i] / 8388608.0f;
            out[(size_t)(b * HR_PEDAL_FRAMES + i) * 2 + 1] = (float)right[i] / 8388608.0f;
        }
    }
#ifdef HR_FAST_CHECK
    {                                                   /* a build that does this machine's own functions both ways (core/hrfast.c) */
        unsigned hr_fast_checked(unsigned long *counts, const char **names, unsigned room);
        unsigned long n[48];
        const char *name[48];
        unsigned k, count = hr_fast_checked(n, name, 48);
        printf("this machine's own functions against their translation, calls compared:");
        for (k = 0; k < count && k < 48; ++k)
            printf("%s %s %lu", k ? "," : "", name[k], n[k]);
        printf(": %s\n", hr_pedal_fault() ? "NOT the same" : "the same in every byte of the pedal's RAM and every register");
    }
#endif
    if (hr_pedal_fault())
        return fprintf(stderr, "the pedal's code stopped: %s\n", hr_pedal_fault()), 1;
    if (hr_wav_write(argv[3], out, blocks * HR_PEDAL_FRAMES, 2, 48000))
        return fprintf(stderr, "%s cannot be written\n", argv[3]), 1;
    qsort(took, (size_t)blocks, sizeof *took, by_time);
    printf("%ld blocks of %d frames in mode %d: the middle one took %.1f microseconds, the longest %.1f, of the %.0f a block lasts; %ld were longer than that\n",
           blocks, HR_PEDAL_FRAMES, mode, blocks ? took[blocks / 2] : 0.0, blocks ? took[blocks - 1] : 0.0, HR_PEDAL_FRAMES * 1e6 / 48000.0, late);
    return 0;
}
