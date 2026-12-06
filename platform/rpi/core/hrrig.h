/* A rig: what stands between the inputs and the outputs of the sound card. It is one or two lines. A line takes one of the two
 * input channels (or both together), trims it, runs its own blocks one after the other (HyperRig's effects, cabs), and is placed
 * in the two outputs at its level. The lines are added, then the output gain and the limiter. One line from the left input to both
 * outputs is the ordinary rig; two lines are two instruments at once, each with its own chain: a guitar on one channel of a stereo
 * input and a microphone on the other.
 *
 * The sound goes through a block at a time (32, 64 or 128 frames, fixed when the rig is made), floating point, 1.0 the full level.
 * A rig is described by a preset, a text file (hr_rig_load; platform/rpi/README.md has its words). Nothing here allocates or reads
 * a file while the sound runs. HyperRig code; nothing of it has run on a Raspberry Pi. */
#ifndef HYPERRIG_RPI_HRRIG_H
#define HYPERRIG_RPI_HRRIG_H

enum { HR_RIG_RATE = 48000, HR_RIG_LINES = 2, HR_RIG_BLOCKS = 16 };

struct hr_rig;

/* At first: one line, the left input to both outputs as it comes, and the limiter. 0 when the rate is not HR_RIG_RATE, which is the
 * rate that HyperRig's effects are made for, or the block is not one of the three. */
struct hr_rig *hr_rig_new(unsigned rate, unsigned block);
void hr_rig_free(struct hr_rig *rig);

/* The preset of a file takes the place of what the rig was. On a fault the rig stays as it was, -1 comes back, and `error` says
 * what is wrong and in which line of the file. Not while the sound runs. */
int hr_rig_load(struct hr_rig *rig, const char *path, char *error, unsigned size);

/* One block: `block` frames of each input, and as many of each output. */
void hr_rig_run(struct hr_rig *rig, const float *left, const float *right, float *out_left, float *out_right);

unsigned hr_rig_block(const struct hr_rig *rig);
unsigned hr_rig_lines(const struct hr_rig *rig);
unsigned hr_rig_delay(const struct hr_rig *rig);        /* frames that the rig itself adds: the limiter's millisecond, or none */
#endif
