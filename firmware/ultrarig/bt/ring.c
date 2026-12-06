#ifndef HR_TILE          /* a trial build may give another (tools/build_mini_bt_image.py, HYPERRIG_TILE) */
#define HR_TILE 64
#endif
/* Kept separate for each of the two simultaneously running capture jobs.
 * A tap scanning across the end needs at most 63 samples from either side. */
/* In the application's own memory since 1.3.0: the cache RAM that the start-up frees (app.ld, .cram) holds the music's
 * parts, and its ring of packets needed these 3 KB when it grew to keep a reserve (mini_bt_audio/audio_owner.h). */
static int joined[2][2 * HR_TILE - 2][3];
extern unsigned *hr_capture_copy_words(unsigned *target, const unsigned *source, unsigned words);

__attribute__((section(".ram_text")))
void hr_capture_join_taps(unsigned *control, const unsigned *layer, unsigned count, unsigned worker)
{
    unsigned *ring = (unsigned *)layer[17];
    unsigned *end = ring + layer[19] * 3;
    unsigned guard_words = (count - 1) * 3;
    unsigned *boundary = end - guard_words;
    unsigned *scratch = (unsigned *)joined[worker & 1];
    unsigned taps = *(const unsigned char *)layer;
    unsigned *tail = end;
    unsigned *last = boundary;
    for (unsigned tap = 0; tap < taps; ++tap) {
        unsigned *samples = (unsigned *)control[tap];
        if (samples >= boundary) {
            if (samples < tail)
                tail = samples;
            if (samples > last)
                last = samples;
        }
    }
    if (tail == end)
        return;
    unsigned *out = hr_capture_copy_words(scratch, tail, end - tail);
    unsigned head_words = 3 * count - (end - last);
    hr_capture_copy_words(out, ring, head_words);
    for (unsigned tap = 0; tap < taps; ++tap) {
        unsigned *samples = (unsigned *)control[tap];
        if (samples < tail)
            continue;
        control[tap] = (unsigned)(scratch + (samples - tail));
    }
    control[15] = control[taps - 1];
}

/* A whole 64-frame block still crosses the worker mailbox. At either end of
 * the mailbox, internal layers can consume smaller tiles in the same order. */
#ifndef HR_TILE
#error Define HR_TILE as a divisor of 64
#endif
_Static_assert(HR_TILE >= 4 && HR_TILE <= 64 && !(64 % HR_TILE) && !(HR_TILE % 4), "tile length");

typedef unsigned char u8;
typedef unsigned word;
extern int L01c33ed0[], L01c33a00[];
extern unsigned L01c344b0[];
extern void capture_live_layer(u8 *, unsigned, const int *, unsigned, unsigned, int *, int *, unsigned, unsigned);
extern void capture_live_head(u8 *, int *, unsigned, int *);
extern void capture_live_rechannel(u8 *, const int *, int *, unsigned);
#define SOUND __attribute__((section(".ram_text")))

SOUND void hr_capture_chunks(u8 *context, unsigned first, unsigned last, int *dry,
                             unsigned position, int *skip, unsigned worker)
{
    unsigned size = *(unsigned short *)(context + 8);
    if (last > size)
        last = size;
    if (first >= last)
        return;
    word *descriptors = *(word **)(context + 92);
    for (unsigned frame = 0; frame < 64; frame += HR_TILE) {
        for (unsigned layer = first; layer < last; ++layer) {
            unsigned next = layer+1;
            int *dest;
            unsigned period;
            if (next == size) {
                dest = L01c33ed0 + 16 + 6*(worker & 1);
                period = 1;
            } else {
                word *desc = descriptors + 20*next;
                dest = (int *)desc[17];
                period = desc[19];
            }
            capture_live_layer(context, layer, dry + frame, position + frame,
                               HR_TILE, skip+3*frame, dest, period, worker);
        }
    }
}

SOUND void hr_capture_process(u8 *context, int *in, int *out, unsigned count)
{
    unsigned layers = *(unsigned short *)(context+8);
    word *desc = *(word **)(context+92);
    if (!layers || !desc || !desc[17] || !desc[19]) {
        for (unsigned i = 0; i < count; ++i)
            out[i] = in[i];
        ++L01c344b0[0];
        return;
    }
    int *dry = L01c33ed0 + 42;
    for (; count >= 64; count -= 64, in += 64, out += 64) {
        unsigned position = *(word *)(context+88);
        capture_live_rechannel(context,in,dry,position);
        hr_capture_chunks(context,0,layers,dry,position,L01c33a00,0);
        capture_live_head(context,L01c33a00,position,out);
        *(word *)(context+88) = position + 64;
    }
}

/* For an unsigned 32-bit sample counter, zero does not necessarily follow a
 * complete number of physical ring rotations. The original, shorter counter
 * restarts on a different physical slot. Retain the same pre-roll samples as
 * the original at rollover by equating their modulo remainders for the entire
 * window of live history. The effective delay for the split includes 64 extra
 * frames to let the producer run a full block ahead of the consumer. */
static unsigned counter_modulo(unsigned period)
{
    unsigned remainder = 0xffffffffu % period + 1;
    return remainder == period ? 0 : remainder;
}

unsigned hr_capture_period(unsigned delay, unsigned layer, unsigned split)
{
    unsigned original = delay + 64;
    if (layer == 0 || layer == split)
        return original;
    unsigned at_zero = counter_modulo(original);
    for (unsigned period = delay+HR_TILE; period < original; ++period) {
        if (at_zero+delay <= period && counter_modulo(period) == at_zero)
            return period;
    }
    return original;
}
