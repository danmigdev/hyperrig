/* WAV files, for the tools and for a cab's IR: plain PCM of 16, 24 or 32 bits and 32-bit floating point are read, 24 bits are written.
 * Samples are floating point here, 1.0 the full level, the channels one after the other in each frame. HyperRig code. */
#ifndef HYPERRIG_RPI_HRWAV_H
#define HYPERRIG_RPI_HRWAV_H

struct hr_wav {
    unsigned rate, channels;
    long frames;
    float *samples;                     /* frames * channels of them */
};

int hr_wav_read(const char *path, struct hr_wav *wav);          /* 0, or -1 when it is not such a file */
void hr_wav_free(struct hr_wav *wav);
int hr_wav_write(const char *path, const float *samples, long frames, unsigned channels, unsigned rate);        /* 0, or -1 */
#endif
