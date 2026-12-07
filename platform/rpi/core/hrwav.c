/* See hrwav.h. */
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "hrwav.h"

enum { PCM = 1, FLOATING = 3, EXTENSIBLE = 0xFFFE, FULL = 8388608 };

static uint32_t word(const uint8_t *p, int bytes)
{
    uint32_t v = 0;
    while (bytes--)
        v = v << 8 | p[bytes];
    return v;
}

static void put(uint8_t *p, uint32_t v, int bytes)
{
    int k;
    for (k = 0; k < bytes; ++k)
        p[k] = (uint8_t)(v >> 8 * k);
}

int hr_wav_read(const char *path, struct hr_wav *wav)
{
    FILE *f = fopen(path, "rb");
    uint8_t head[12], chunk[8], format[40];
    unsigned kind = 0, bits = 0, step;
    long size = 0, count, i;
    uint8_t *raw = 0;
    memset(wav, 0, sizeof *wav);
    if (!f)
        return -1;
    if (fread(head, 1, 12, f) != 12 || memcmp(head, "RIFF", 4) || memcmp(head + 8, "WAVE", 4))
        goto bad;
    for (;;) {
        if (fread(chunk, 1, 8, f) != 8)
            goto bad;
        size = (long)word(chunk + 4, 4);
        if (!memcmp(chunk, "fmt ", 4)) {
            long take = size < (long)sizeof format ? size : (long)sizeof format;
            memset(format, 0, sizeof format);
            if (size < 16 || fread(format, 1, (size_t)take, f) != (size_t)take)
                goto bad;
            kind = word(format, 2);
            wav->channels = word(format + 2, 2);
            wav->rate = word(format + 4, 4);
            bits = word(format + 14, 2);
            if (kind == EXTENSIBLE && size >= 26)
                kind = word(format + 24, 2);            /* the first two bytes of the sub-format say which of the two it is */
            fseek(f, size - take + (size & 1), SEEK_CUR);
        } else if (!memcmp(chunk, "data", 4))
            break;
        else
            fseek(f, size + (size & 1), SEEK_CUR);
    }
    if (!wav->channels || wav->channels > 8 || !wav->rate || !((kind == PCM && (bits == 16 || bits == 24 || bits == 32)) || (kind == FLOATING && bits == 32)))
        goto bad;
    step = wav->channels * bits / 8;
    wav->frames = size / (long)step;
    count = wav->frames * (long)wav->channels;
    raw = malloc((size_t)wav->frames * step + 1);
    wav->samples = malloc(((size_t)count + 1) * sizeof *wav->samples);
    if (!raw || !wav->samples)
        goto bad;
    wav->frames = (long)fread(raw, step, (size_t)wav->frames, f);       /* a file that was cut short gives what it has */
    count = wav->frames * (long)wav->channels;
    for (i = 0; i < count; ++i) {
        const uint8_t *p = raw + (size_t)i * (bits / 8);
        if (kind == FLOATING) {
            uint32_t v = word(p, 4);
            memcpy(&wav->samples[i], &v, 4);
        } else if (bits == 16)
            wav->samples[i] = (float)(int16_t)word(p, 2) / 32768.0f;
        else if (bits == 24)
            wav->samples[i] = (float)((int32_t)(word(p, 3) << 8) >> 8) / (float)FULL;
        else
            wav->samples[i] = (float)((double)(int32_t)word(p, 4) / 2147483648.0);
    }
    free(raw);
    fclose(f);
    return 0;
bad:
    free(raw);
    fclose(f);
    hr_wav_free(wav);
    return -1;
}

void hr_wav_free(struct hr_wav *wav)
{
    free(wav->samples);
    memset(wav, 0, sizeof *wav);
}

int hr_wav_write(const char *path, const float *samples, long frames, unsigned channels, unsigned rate)
{
    FILE *f = fopen(path, "wb");
    uint8_t head[44];
    uint32_t bytes = (uint32_t)frames * channels * 3;
    long i, count = frames * (long)channels;
    if (!f)
        return -1;
    memcpy(head, "RIFF", 4);
    put(head + 4, 36 + bytes, 4);
    memcpy(head + 8, "WAVEfmt ", 8);
    put(head + 16, 16, 4);
    put(head + 20, PCM, 2);
    put(head + 22, channels, 2);
    put(head + 24, rate, 4);
    put(head + 28, rate * channels * 3, 4);
    put(head + 32, channels * 3, 2);
    put(head + 34, 24, 2);
    memcpy(head + 36, "data", 4);
    put(head + 40, bytes, 4);
    fwrite(head, 1, 44, f);
    for (i = 0; i < count; ++i) {
        double scaled = (double)samples[i] * FULL;
        long v = lrint(scaled < -(double)FULL ? -(double)FULL : scaled > FULL - 1 ? (double)(FULL - 1) : scaled);
        uint8_t b[3];
        put(b, (uint32_t)v, 3);
        fwrite(b, 1, 3, f);
    }
    return fclose(f) ? -1 : 0;
}
