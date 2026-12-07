/* The sound card's two directions as one loop: for a Pisound on a Raspberry Pi, or any ALSA card with two inputs and two outputs.
 *
 *     hr_loop measure [-D DEVICE] [-p FRAMES] [-n CLICKS]
 *         The round trip. A click goes out of both outputs and is looked for at the inputs: with a cable from an output to an
 *         input, the frames between the two are what the card and this loop add to a sound. Says each one, and the middle one.
 *     hr_loop through PRESET [-D DEVICE] [-p FRAMES] [-s SECONDS]
 *         The inputs through a rig (core/hrrig.h) to the outputs: HyperRig playing. Says how long the blocks took to make and
 *         how often the card ran dry or over. Without -s it runs until it is stopped.
 *
 * DEVICE is hw:pisound when it is left out; FRAMES, a block, is 128 (32, 64 and 128 are what a rig takes). The loop reads a
 * block, makes the next, writes it: the output holds two blocks when it starts. It asks for the real-time scheduler and for its
 * memory to stay in place, and says so when the system does not give them (platform/rpi/setup/setup.sh gives the rights).
 * HyperRig code. Nothing of it has run on a Raspberry Pi yet. */
#define _GNU_SOURCE
#include <alsa/asoundlib.h>
#include <sched.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <time.h>
#include "hrrig.h"

enum { RATE = 48000, CHANNELS = 2, MOST = 128 };

static volatile sig_atomic_t stop;

static void stopped(int sig)
{
    (void)sig;
    stop = 1;
}

static int open_one(snd_pcm_t **pcm, const char *device, snd_pcm_stream_t way, unsigned frames)
{
    snd_pcm_hw_params_t *hw;
    snd_pcm_sw_params_t *sw;
    snd_pcm_uframes_t period = frames, buffer = 2 * frames;
    unsigned rate = RATE;
    int said = snd_pcm_open(pcm, device, way, 0);
    if (said < 0)
        return fprintf(stderr, "%s: %s\n", device, snd_strerror(said)), -1;
    snd_pcm_hw_params_alloca(&hw);
    snd_pcm_hw_params_any(*pcm, hw);
    if ((said = snd_pcm_hw_params_set_access(*pcm, hw, SND_PCM_ACCESS_RW_INTERLEAVED)) < 0 ||
        (said = snd_pcm_hw_params_set_format(*pcm, hw, SND_PCM_FORMAT_S32_LE)) < 0 ||
        (said = snd_pcm_hw_params_set_channels(*pcm, hw, CHANNELS)) < 0 ||
        (said = snd_pcm_hw_params_set_rate_near(*pcm, hw, &rate, 0)) < 0 ||
        (said = snd_pcm_hw_params_set_period_size_near(*pcm, hw, &period, 0)) < 0 ||
        (said = snd_pcm_hw_params_set_buffer_size_near(*pcm, hw, &buffer)) < 0 ||
        (said = snd_pcm_hw_params(*pcm, hw)) < 0)
        return fprintf(stderr, "%s: the card does not take 32-bit, two channels, %d Hz, blocks of %u: %s\n", device, RATE, frames, snd_strerror(said)), -1;
    if (rate != RATE || period != frames)
        return fprintf(stderr, "%s: the card gives %u Hz and blocks of %lu, not %d and %u\n", device, rate, (unsigned long)period, RATE, frames), -1;
    snd_pcm_sw_params_alloca(&sw);
    snd_pcm_sw_params_current(*pcm, sw);
    snd_pcm_sw_params_set_avail_min(*pcm, sw, frames);
    snd_pcm_sw_params_set_start_threshold(*pcm, sw, way == SND_PCM_STREAM_PLAYBACK ? buffer : 1);
    if ((said = snd_pcm_sw_params(*pcm, sw)) < 0)
        return fprintf(stderr, "%s: %s\n", device, snd_strerror(said)), -1;
    fprintf(stderr, "%s %s: %u Hz, blocks of %lu frames, %lu in the card's buffer\n", device, way == SND_PCM_STREAM_PLAYBACK ? "out" : "in", rate,
            (unsigned long)period, (unsigned long)buffer);
    return 0;
}

/* Both directions ready and started together: two blocks of silence wait in the output. */
static int begin(snd_pcm_t *in, snd_pcm_t *out, unsigned frames)
{
    static int32_t silence[2 * MOST * CHANNELS];
    int said;
    snd_pcm_drop(in);
    snd_pcm_drop(out);
    if ((said = snd_pcm_prepare(out)) < 0 || (said = snd_pcm_prepare(in)) < 0)
        return fprintf(stderr, "the card does not start again: %s\n", snd_strerror(said)), -1;
    if (snd_pcm_writei(out, silence, 2 * frames) != (snd_pcm_sframes_t)(2 * frames))
        return fprintf(stderr, "the output does not take its first blocks\n"), -1;
    if ((said = snd_pcm_start(in)) < 0)
        return fprintf(stderr, "the input does not start: %s\n", snd_strerror(said)), -1;
    return 0;
}

static double now_us(void)
{
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (double)t.tv_sec * 1e6 + (double)t.tv_nsec / 1e3;
}

static void first_of_all(void)
{
    struct sched_param p = { .sched_priority = 80 };
    if (mlockall(MCL_CURRENT | MCL_FUTURE))
        fprintf(stderr, "the memory is not held in place (no right to): a block may come late when it is fetched\n");
    if (sched_setscheduler(0, SCHED_FIFO, &p))
        fprintf(stderr, "no real-time scheduler (no right to): other programs can hold a block up\n");
}

static int compare(const void *a, const void *b)
{
    return *(const long *)a > *(const long *)b ? 1 : *(const long *)a < *(const long *)b ? -1 : 0;
}

int main(int argc, char **argv)
{
    const char *device = "hw:pisound", *preset = 0;
    unsigned frames = 128, clicks = 20;
    double seconds = 0;
    int measure, k;
    snd_pcm_t *in, *out;
    struct hr_rig *rig = 0;
    static int32_t read_[MOST * CHANNELS], write_[MOST * CHANNELS];
    static float left[MOST], right[MOST], out_left[MOST], out_right[MOST];
    long found[256], written = 0, got = 0, clicked = -1, dry = 0, blocks = 0;
    unsigned done = 0;
    double sum = 0, most = 0, began;
    char error[256];
    if (argc < 2 || (strcmp(argv[1], "measure") && strcmp(argv[1], "through")))
        return fprintf(stderr, "usage: hr_loop measure [-D DEVICE] [-p FRAMES] [-n CLICKS]   |   hr_loop through PRESET [-D DEVICE] [-p FRAMES] [-s SECONDS]\n"), 2;
    measure = !strcmp(argv[1], "measure");
    k = 2;
    if (!measure) {
        if (argc < 3)
            return fprintf(stderr, "hr_loop through PRESET ...\n"), 2;
        preset = argv[k++];
    }
    for (; k + 1 < argc; k += 2) {
        if (!strcmp(argv[k], "-D"))
            device = argv[k + 1];
        else if (!strcmp(argv[k], "-p"))
            frames = (unsigned)atoi(argv[k + 1]);
        else if (!strcmp(argv[k], "-n"))
            clicks = (unsigned)atoi(argv[k + 1]);
        else if (!strcmp(argv[k], "-s"))
            seconds = atof(argv[k + 1]);
        else
            return fprintf(stderr, "%s is not understood\n", argv[k]), 2;
    }
    if ((frames != 32 && frames != 64 && frames != 128) || clicks < 1 || clicks > 256)
        return fprintf(stderr, "a block is 32, 64 or 128 frames; 1 to 256 clicks\n"), 2;
    if (!measure) {
        rig = hr_rig_new(HR_RIG_RATE, frames);
        if (!rig || hr_rig_load(rig, preset, error, sizeof error))
            return fprintf(stderr, "%s\n", rig ? error : "no rig"), 1;
        fprintf(stderr, "%s: %u line%s, the rig itself adds %u frames\n", preset, hr_rig_lines(rig), hr_rig_lines(rig) == 1 ? "" : "s", hr_rig_delay(rig));
    }
    if (open_one(&out, device, SND_PCM_STREAM_PLAYBACK, frames) || open_one(&in, device, SND_PCM_STREAM_CAPTURE, frames))
        return 1;
    signal(SIGINT, stopped);
    signal(SIGTERM, stopped);
    first_of_all();
    if (begin(in, out, frames))
        return 1;
    written = 2 * frames;
    began = now_us();
    while (!stop) {
        snd_pcm_sframes_t n = snd_pcm_readi(in, read_, frames);
        double a;
        unsigned i;
        if (n != (snd_pcm_sframes_t)frames) {                   /* the card ran over or dry: both begin again, and it is counted */
            ++dry;
            if (begin(in, out, frames))
                return 1;
            written += 2 * frames;
            clicked = -1;
            continue;
        }
        a = now_us();
        if (measure) {
            /* a click every quarter of a second, once the card has run for half a second; then the first loud frame that comes in */
            memset(write_, 0, sizeof write_);
            if (clicked >= 0) {
                for (i = 0; i < frames; ++i)
                    if (labs((long)(read_[CHANNELS * i] >> 8)) > 0x100000 || labs((long)(read_[CHANNELS * i + 1] >> 8)) > 0x100000) {
                        found[done++] = got + i - clicked;
                        clicked = -1;
                        break;
                    }
                if (clicked >= 0 && got - clicked > RATE / 4) {
                    fprintf(stderr, "a click did not come back in a quarter of a second: is a cable from an output to an input?\n");
                    clicked = -1;
                    if (++dry > 8)
                        break;
                }
            } else if (got > RATE / 2 && got % (RATE / 4) < (long)frames) {
                write_[0] = write_[1] = 0x40000000;
                clicked = written;
            }
            if (done == clicks)
                stop = 1;
        } else {
            for (i = 0; i < frames; ++i) {
                left[i] = (float)read_[CHANNELS * i] / 2147483648.0f;
                right[i] = (float)read_[CHANNELS * i + 1] / 2147483648.0f;
            }
            hr_rig_run(rig, left, right, out_left, out_right);
            for (i = 0; i < frames; ++i) {
                float l = out_left[i] > 0.9999999f ? 0.9999999f : out_left[i] < -1.0f ? -1.0f : out_left[i];
                float r = out_right[i] > 0.9999999f ? 0.9999999f : out_right[i] < -1.0f ? -1.0f : out_right[i];
                write_[CHANNELS * i] = (int32_t)(l * 2147483648.0f);
                write_[CHANNELS * i + 1] = (int32_t)(r * 2147483648.0f);
            }
        }
        a = now_us() - a;
        sum += a;
        most = a > most ? a : most;
        ++blocks;
        got += frames;
        n = snd_pcm_writei(out, write_, frames);
        if (n != (snd_pcm_sframes_t)frames) {
            ++dry;
            if (begin(in, out, frames))
                return 1;
            written += 2 * frames;
            clicked = -1;
            continue;
        }
        written += frames;
        if (seconds > 0 && now_us() - began > seconds * 1e6)
            stop = 1;
    }
    snd_pcm_drop(in);
    snd_pcm_drop(out);
    if (measure) {
        if (!done)
            return printf("no click came back: %ld blocks went through, the card began again %ld times\n", blocks, dry), 1;
        printf("round trip, frames:");
        for (k = 0; k < (int)done; ++k)
            printf(" %ld", found[k]);
        qsort(found, done, sizeof *found, compare);
        /* A click is counted from the frame it is written as to the frame it is read as: that is the card's converters and the
         * cable. A sound that goes through the loop also waits in the two blocks that the output holds. */
        printf("\nthe card and the cable: %ld frames, %.2f ms (the least %ld, the most %ld). With the two blocks of %u frames that the loop holds: "
               "%ld frames, %.2f ms from the input to the output at %d Hz. The card began again %ld times.\n",
               found[done / 2], (double)found[done / 2] * 1000.0 / RATE, found[0], found[done - 1], frames,
               found[done / 2] + 2 * (long)frames, (double)(found[done / 2] + 2 * (long)frames) * 1000.0 / RATE, RATE, dry);
    } else
        printf("%ld blocks of %u frames in %.1f s: a block took %.1f microseconds to make on average, %.1f at most, of the %.0f it lasts; "
               "the card began again %ld times\n", blocks, frames, (now_us() - began) / 1e6, blocks ? sum / (double)blocks : 0.0, most, (double)frames * 1e6 / RATE, dry);
    hr_rig_free(rig);
    return 0;
}
