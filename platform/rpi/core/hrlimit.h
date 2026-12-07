/* The limiter at the rig's output: what goes out never passes the ceiling, and what is under it goes out as it came, a millisecond
 * later. Both channels get the same gain. Written for this platform: nothing of the pedal's application is in it. HyperRig code. */
#ifndef HYPERRIG_RPI_HRLIMIT_H
#define HYPERRIG_RPI_HRLIMIT_H

struct hr_limiter;

struct hr_limiter *hr_limiter_new(unsigned rate, double ceiling_db, double release_ms);
void hr_limiter_run(struct hr_limiter *limiter, float *left, float *right, unsigned count);     /* in place */
unsigned hr_limiter_delay(const struct hr_limiter *limiter);                                    /* frames by which it comes later */
void hr_limiter_free(struct hr_limiter *limiter);
#endif
