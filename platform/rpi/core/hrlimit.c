/* See hrlimit.h.
 *
 * For each frame, the gain that would hold it at the ceiling: 1, or less. The sound is delayed by `ahead` frames, and the gain it
 * meets is made in three steps: the least of the last ahead + 1 gains; that, let back up to 1 slowly (the release); and the mean of
 * the last ahead + 1 of those. Each number of that mean is no more than the gain of the very frame that goes out, so the mean is
 * not either: nothing passes the ceiling, and the gain comes down over a millisecond in place of at once. */
#include <math.h>
#include <stdlib.h>
#include "hrlimit.h"

struct hr_limiter {
    unsigned length, at;                /* ahead + 1, and the place of the newest */
    float ceiling;
    double back, held, sum;
    float *asked;                       /* the gain each of the last frames would need */
    double *given;                      /* the gains after the release */
    float *left, *right;                /* the sound, waiting */
};

struct hr_limiter *hr_limiter_new(unsigned rate, double ceiling_db, double release_ms)
{
    struct hr_limiter *l = calloc(1, sizeof *l);
    unsigned i;
    if (!l)
        return 0;
    l->length = rate / 1000 + 1;
    l->ceiling = (float)pow(10.0, ceiling_db / 20.0);
    l->back = 1.0 - exp(-1000.0 / ((release_ms < 1.0 ? 1.0 : release_ms) * rate));
    l->held = 1.0;
    l->sum = l->length;
    l->asked = malloc(l->length * sizeof *l->asked);
    l->given = malloc(l->length * sizeof *l->given);
    l->left = calloc(l->length, sizeof *l->left);
    l->right = calloc(l->length, sizeof *l->right);
    if (!l->asked || !l->given || !l->left || !l->right) {
        hr_limiter_free(l);
        return 0;
    }
    for (i = 0; i < l->length; ++i) {
        l->asked[i] = 1.0f;
        l->given[i] = 1.0;
    }
    return l;
}

void hr_limiter_run(struct hr_limiter *l, float *left, float *right, unsigned count)
{
    unsigned n, k;
    for (n = 0; n < count; ++n) {
        float a = fabsf(left[n]), b = fabsf(right[n]), peak = a > b ? a : b, least = 1.0f, out_left, out_right;
        double gain;
        unsigned oldest = (l->at + 1) % l->length;
        l->asked[l->at] = peak > l->ceiling ? l->ceiling / peak : 1.0f;
        for (k = 0; k < l->length; ++k)
            if (l->asked[k] < least)
                least = l->asked[k];
        l->held += (1.0 - l->held) * l->back;
        if (least < l->held)
            l->held = least;
        l->sum += l->held - l->given[l->at];
        l->given[l->at] = l->held;
        gain = l->sum / l->length;
        l->left[l->at] = left[n];
        l->right[l->at] = right[n];
        out_left = (float)(l->left[oldest] * gain);
        out_right = (float)(l->right[oldest] * gain);
        /* the arithmetic above is exact to a few parts in a hundred million; the ceiling is exact */
        left[n] = out_left > l->ceiling ? l->ceiling : out_left < -l->ceiling ? -l->ceiling : out_left;
        right[n] = out_right > l->ceiling ? l->ceiling : out_right < -l->ceiling ? -l->ceiling : out_right;
        l->at = oldest;
    }
    if (l->held > 1.0 - 1e-12) {        /* at rest: the sum is the length again, to the last bit, however long it ran */
        int rest = 1;
        for (k = 0; k < l->length && rest; ++k)
            rest = l->given[k] == 1.0 || l->given[k] > 1.0 - 1e-12;
        if (rest) {
            for (k = 0; k < l->length; ++k)
                l->given[k] = 1.0;
            l->held = 1.0;
            l->sum = l->length;
        }
    }
}

unsigned hr_limiter_delay(const struct hr_limiter *l)
{
    return l->length - 1;
}

void hr_limiter_free(struct hr_limiter *l)
{
    if (!l)
        return;
    free(l->asked);
    free(l->given);
    free(l->left);
    free(l->right);
    free(l);
}
