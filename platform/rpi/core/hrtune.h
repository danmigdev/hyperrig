/* A tuner of the Pi's own: the note of what comes in, answered as the pedal's TUNE line. HyperRig code. */
#ifndef HYPERRIG_HRTUNE_H
#define HYPERRIG_HRTUNE_H
#include <stddef.h>
#include <stdint.h>

struct hr_tune {
    float *coarse, *fine;                               /* rings: at 12 kHz (each four samples summed), and as they come; made at the first feed */
    unsigned coarse_at, fine_at, part;                  /* the next places; how many of the four are summed */
    float sum;
    unsigned long n, ons;                               /* estimates made; notes begun */
    int sounding;                                       /* above the gate at the last estimate */
};

/* COUNT samples as the pedal's converter gives them (full level 2^23), at 48 kHz. */
void hr_tune_feed(struct hr_tune *t, const int32_t *in, unsigned count);

/* The pedal's answer to TUNE while its tuner is open, for a reference pitch of A (415 to 466 Hz): "TUNE E2 hz=82.41
 * cents=+0.3 conf=97 n=12 level=-180 ons=1", or "TUNE - n=0 level=-800 ons=0" when no note is heard; the level in tenths of
 * a dB, as the pedal's tuner gives it. The length written. */
size_t hr_tune_line(struct hr_tune *t, double reference, char *out, size_t room);

#endif
