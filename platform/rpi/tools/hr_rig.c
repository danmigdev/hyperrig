/* A whole rig over a WAV file, off any sound card: the preset's lines, their blocks, the output gain and the limiter.
 *
 *     hr_rig PRESET IN.wav OUT.wav [--block 32|64|128]
 *
 * IN.wav: 48 kHz; its first two channels are the left and the right input, and a file of one channel is both. OUT.wav: two
 * channels, 24 bits, as long as the input (the rig's own delay is not taken off: the tool says how long it is). The sound goes
 * through a block at a time, as it will from a sound card. Not a hardware test and not an audio test. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "hrrig.h"
#include "hrwav.h"

int main(int argc, char **argv)
{
    struct hr_rig *rig;
    struct hr_wav in;
    unsigned block = 128, n, i;
    char error[256];
    float left[128], right[128], out_left[128], out_right[128], *out;
    long at;
    if (argc == 6 && !strcmp(argv[4], "--block"))
        block = (unsigned)atoi(argv[5]);
    else if (argc != 4) {
        fprintf(stderr, "usage: hr_rig PRESET IN.wav OUT.wav [--block 32|64|128]\n");
        return 2;
    }
    if (!(rig = hr_rig_new(HR_RIG_RATE, block))) {
        fprintf(stderr, "a block is 32, 64 or 128 frames\n");
        return 2;
    }
    if (hr_rig_load(rig, argv[1], error, sizeof error)) {
        fprintf(stderr, "%s\n", error);
        return 1;
    }
    if (hr_wav_read(argv[2], &in) || in.rate != HR_RIG_RATE) {
        fprintf(stderr, "%s: not a WAV file at %d Hz\n", argv[2], HR_RIG_RATE);
        return 1;
    }
    out = malloc(((size_t)in.frames + 1) * 2 * sizeof *out);
    if (!out)
        return 1;
    n = hr_rig_block(rig);
    for (at = 0; at < in.frames; at += n) {
        unsigned have = (unsigned)(in.frames - at < (long)n ? in.frames - at : (long)n);
        for (i = 0; i < n; ++i) {
            const float *frame = in.samples + (size_t)(at + i) * in.channels;
            left[i] = i < have ? frame[0] : 0.0f;
            right[i] = i < have ? frame[in.channels > 1 ? 1 : 0] : 0.0f;
        }
        hr_rig_run(rig, left, right, out_left, out_right);
        for (i = 0; i < have; ++i) {
            out[(size_t)(at + i) * 2] = out_left[i];
            out[(size_t)(at + i) * 2 + 1] = out_right[i];
        }
    }
    printf("lines=%u block=%u delay=%u\n", hr_rig_lines(rig), n, hr_rig_delay(rig));
    i = (unsigned)hr_wav_write(argv[3], out, in.frames, 2, HR_RIG_RATE);
    free(out);
    hr_wav_free(&in);
    hr_rig_free(rig);
    return i ? 1 : 0;
}
