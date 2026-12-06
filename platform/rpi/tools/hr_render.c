/* One of HyperRig's effects over a WAV file, off the pedal: the same use as tools/effects_reference.py, which is the same arithmetic in
 * Python, so that the two can be laid side by side.
 *
 *     hr_render EFFECT IN.wav OUT.wav [parameter=value ...]
 *     hr_render --list
 *
 * IN.wav: one channel is taken (the first), 16 or 24 bits, at the pedal's rate. OUT.wav: one channel, 24 bits. The sound goes through
 * in blocks of 128 samples, as the pedal's audio task gives them. Not a hardware test and not an audio test. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "hrcore.h"

static uint32_t word(const uint8_t *p, int bytes)
{
    uint32_t v = 0;
    while (bytes--)
        v = v << 8 | p[bytes];
    return v;
}

/* The samples of the first channel, as 24 bits in 32; 0 when the file is not a plain PCM WAV of 16 or 24 bits. */
static int32_t *read_wav(const char *path, long *count)
{
    FILE *f = fopen(path, "rb");
    uint8_t head[12], chunk[8], format[16];
    long size, frames, i;
    unsigned channels = 0, bits = 0, step;
    uint8_t *raw;
    int32_t *out;
    if (!f)
        return 0;
    if (fread(head, 1, 12, f) != 12 || memcmp(head, "RIFF", 4) || memcmp(head + 8, "WAVE", 4))
        return fclose(f), (int32_t *)0;
    for (;;) {
        if (fread(chunk, 1, 8, f) != 8)
            return fclose(f), (int32_t *)0;
        size = (long)word(chunk + 4, 4);
        if (!memcmp(chunk, "fmt ", 4)) {
            if (size < 16 || fread(format, 1, 16, f) != 16)
                return fclose(f), (int32_t *)0;
            channels = word(format + 2, 2);
            bits = word(format + 14, 2);
            fseek(f, size - 16 + (size & 1), SEEK_CUR);
        } else if (!memcmp(chunk, "data", 4))
            break;
        else
            fseek(f, size + (size & 1), SEEK_CUR);
    }
    if (!channels || (bits != 16 && bits != 24))
        return fclose(f), (int32_t *)0;
    step = channels * bits / 8;
    frames = size / (long)step;
    raw = malloc((size_t)frames * step + 1);
    out = malloc(((size_t)frames + 1) * sizeof *out);
    if (!raw || !out || fread(raw, step, (size_t)frames, f) != (size_t)frames)
        return fclose(f), free(raw), free(out), (int32_t *)0;
    fclose(f);
    for (i = 0; i < frames; ++i) {
        const uint8_t *p = raw + (size_t)i * step;
        out[i] = bits == 16 ? (int32_t)(int16_t)word(p, 2) * 256 : (int32_t)(word(p, 3) << 8) >> 8;
    }
    free(raw);
    *count = frames;
    return out;
}

static int write_wav(const char *path, const int32_t *samples, long count)
{
    FILE *f = fopen(path, "wb");
    uint8_t head[44] = "RIFF....WAVEfmt ";
    uint32_t bytes = (uint32_t)count * 3, v[] = { 36 + bytes, 16, 1 | 1 << 16, 48000, 48000 * 3, 3 | 24 << 16 };
    long i;
    if (!f)
        return -1;
    memcpy(head + 4, &v[0], 4);
    memcpy(head + 16, &v[1], 4);
    memcpy(head + 20, &v[2], 4);
    memcpy(head + 24, &v[3], 4);
    memcpy(head + 28, &v[4], 4);
    memcpy(head + 32, &v[5], 4);
    memcpy(head + 36, "data", 4);
    memcpy(head + 40, &bytes, 4);
    fwrite(head, 1, 44, f);
    for (i = 0; i < count; ++i) {
        int32_t s = samples[i] < -8388608 ? -8388608 : samples[i] > 8388607 ? 8388607 : samples[i];
        uint8_t b[3] = { (uint8_t)s, (uint8_t)(s >> 8), (uint8_t)(s >> 16) };
        fwrite(b, 1, 3, f);
    }
    return fclose(f);
}

static int list(void)
{
    unsigned type, k;
    for (type = HR_FIRST_EFFECT; type < HR_FIRST_EFFECT + hr_effect_count(); ++type) {
        struct hr_row rows[HR_ROWS];
        hr_effect_rows(type, rows);
        printf("%u %s memory=%u", type, hr_effect_name(type), hr_effect_memory(type));
        for (k = 0; k < HR_ROWS && rows[k].name; ++k)
            printf(" %s=%d..%d(%d)", rows[k].name, rows[k].low, rows[k].high, rows[k].normal);
        printf("\n");
    }
    return 0;
}

int main(int argc, char **argv)
{
    struct hr_block *block;
    int32_t *samples;
    long count, i;
    int type, k;
    if (argc == 2 && !strcmp(argv[1], "--list"))
        return list();
    if (argc < 4 || (type = hr_effect_type(argv[1])) < 0) {
        fprintf(stderr, "usage: hr_render EFFECT IN.wav OUT.wav [parameter=value ...]   |   hr_render --list\n");
        return 2;
    }
    if (!(samples = read_wav(argv[2], &count))) {
        fprintf(stderr, "%s: not a WAV file of 16 or 24 bits\n", argv[2]);
        return 1;
    }
    if (!(block = hr_block_new((unsigned)type)))
        return 1;
    for (k = 4; k < argc; ++k) {
        char *equals = strchr(argv[k], '=');
        if (!equals)
            return fprintf(stderr, "%s: parameter=value\n", argv[k]), 2;
        *equals = 0;
        if (hr_block_set(block, argv[k], atoi(equals + 1)))
            return fprintf(stderr, "%s has no parameter %s\n", argv[1], argv[k]), 2;
    }
    for (i = 0; i < count; i += HR_BLOCK) {
        hr_block_run(block, samples + i, (unsigned)(count - i < HR_BLOCK ? count - i : HR_BLOCK));
        hr_core_tick();
    }
    k = write_wav(argv[3], samples, count);
    hr_block_free(block);
    free(samples);
    return k ? 1 : 0;
}
