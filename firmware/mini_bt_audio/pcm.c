/* Owned PCM DSP only: no heap, OS, radio, hardware or synchronization calls. */
#include "pcm.h"

#define PCM_TAG UINT32_C(0x48525043)
#define PHASE_ONE UINT32_C(65536)
#define GAIN_SLEW (HR_BT_PCM_GAIN_ONE / HR_BT_PCM_FADE_FRAMES)
#define SAMPLE_MIN (-8388608)
#define SAMPLE_MAX 8388607

_Static_assert((HR_BT_PCM_CAPACITY & (HR_BT_PCM_CAPACITY - 1u)) == 0u,
               "unsigned wrapping indices require a power-of-two ring");
_Static_assert(HR_BT_PCM_CAPACITY <= 8192u, "bounded PCM storage");
_Static_assert(48u * HR_BT_PCM_TARGET_MAX_MS + HR_BT_PCM_BLOCK_MAX <= HR_BT_PCM_CAPACITY,
               "largest playback target leaves room for a decoded block");
_Static_assert(HR_BT_PCM_GAIN_ONE % HR_BT_PCM_FADE_FRAMES == 0u, "exact fade length");

static int source_valid(uint32_t hz)
{
    return hz == 16000u || hz == 32000u || hz == 44100u || hz == 48000u;
}

static uint32_t target_frames(uint32_t hz, uint32_t ms)
{
    return (hz * ms + 999u) / 1000u;
}

/* What the playback wants to have in all: its queue's target and the reserve upstream. */
static inline uint32_t goal(const struct hr_bt_pcm *p)
{
    return p->target_frames + p->reserve_frames;
}

/* What it has in all: the queue's frames, and with a reserve asked for, the frames that wait upstream. */
static inline uint32_t held(const struct hr_bt_pcm *p, uint32_t fill)
{
    uint32_t more = p->reserve_frames ? p->upstream : 0u;
    return fill + (more > HR_BT_PCM_UPSTREAM_MAX ? HR_BT_PCM_UPSTREAM_MAX : more);
}

static uint32_t nominal_step(uint32_t hz)
{
    /* Supported source rates keep this unsigned product below UINT32_MAX. */
    return (hz * PHASE_ONE + HR_BT_PCM_OUTPUT_HZ / 2u) / HR_BT_PCM_OUTPUT_HZ;
}

static uint32_t step_span(uint32_t nominal)
{
    return nominal * HR_BT_PCM_RATE_PPM / 1000000u;
}

static int sample_valid(int32_t sample)
{
    return sample >= SAMPLE_MIN && sample <= SAMPLE_MAX;
}

static int valid(const struct hr_bt_pcm *p)
{
    uint32_t span;
    if (!p || p->tag != PCM_TAG || !source_valid(p->source_hz)
        || p->target_ms < HR_BT_PCM_TARGET_MIN_MS || p->target_ms > HR_BT_PCM_TARGET_MAX_MS)
        return 0;
    span = step_span(p->nominal_q16);
    return p->read_slot < HR_BT_PCM_STORAGE_FRAMES && p->write_slot < HR_BT_PCM_STORAGE_FRAMES
        && p->target_frames == target_frames(p->source_hz, p->target_ms)
        && p->reserve_ms <= HR_BT_PCM_RESERVE_MAX_MS && p->reserve_frames == target_frames(p->source_hz, p->reserve_ms)
        && p->nominal_q16 == nominal_step(p->source_hz)
        && p->written - p->read <= HR_BT_PCM_CAPACITY && p->phase_q16 < PHASE_ONE
        && p->step_q16 >= p->nominal_q16 - span && p->step_q16 <= p->nominal_q16 + span
        && p->mean_q16 >= 0 && p->mean_q16 <= (int32_t)((HR_BT_PCM_CAPACITY + HR_BT_PCM_UPSTREAM_MAX) * PHASE_ONE)
        && p->enabled <= 1u && p->playing <= p->enabled
        && p->gain_q15 <= HR_BT_PCM_GAIN_ONE && p->current_gain_q15 <= HR_BT_PCM_GAIN_ONE
        && p->envelope_q15 <= HR_BT_PCM_GAIN_ONE && p->tail_frames <= HR_BT_PCM_FADE_FRAMES
        && sample_valid(p->tail_left) && sample_valid(p->tail_right)
        && sample_valid(p->last_left) && sample_valid(p->last_right);
}

/* Compare distances instead of adding lengths to potentially wrapping addresses. */
static int overlaps(const void *a, uintptr_t a_bytes, const void *b, uintptr_t b_bytes)
{
    uintptr_t x = (uintptr_t)a, y = (uintptr_t)b;
    return x <= y ? y - x < a_bytes : x - y < b_bytes;
}

static void reset_queue(struct hr_bt_pcm *p)
{
    p->read = p->written;
    p->read_slot = p->write_slot;
    p->phase_q16 = 0;
    p->step_q16 = p->nominal_q16;
    p->mean_q16 = (int32_t)(goal(p) * PHASE_ONE);
    p->playing = 0;
    p->envelope_q15 = 0;
}

static void begin_tail(struct hr_bt_pcm *p)
{
    p->tail_left = p->last_left;
    p->tail_right = p->last_right;
    p->tail_frames = (p->last_left || p->last_right) ? HR_BT_PCM_FADE_FRAMES : 0u;
}

int hr_bt_pcm_init(struct hr_bt_pcm *p, uint32_t hz, uint32_t ms)
{
    if (!p || !source_valid(hz) || ms < HR_BT_PCM_TARGET_MIN_MS || ms > HR_BT_PCM_TARGET_MAX_MS)
        return HR_BT_PCM_INVALID;
    p->tag = PCM_TAG;
    p->source_hz = hz;
    p->target_ms = ms;
    p->target_frames = target_frames(hz, ms);
    p->upstream = 0;
    p->reserve_ms = HR_BT_PCM_RESERVE_MS;
    p->reserve_frames = target_frames(hz, HR_BT_PCM_RESERVE_MS);
    p->written = p->write_slot = 0;
    p->nominal_q16 = nominal_step(hz);
    reset_queue(p);
    p->enabled = 0;
    p->gain_q15 = p->current_gain_q15 = HR_BT_PCM_GAIN_ONE;
    p->tail_frames = 0;
    p->tail_left = p->tail_right = p->last_left = p->last_right = 0;
    p->starts = p->underruns = p->backpressure = 0;
    return HR_BT_PCM_OK;
}

int hr_bt_pcm_start(struct hr_bt_pcm *p, uint32_t hz)
{
    if (!valid(p) || !source_valid(hz))
        return HR_BT_PCM_INVALID;
    begin_tail(p);
    p->source_hz = hz;
    p->target_frames = target_frames(hz, p->target_ms);
    p->reserve_frames = target_frames(hz, p->reserve_ms);
    p->nominal_q16 = nominal_step(hz);
    reset_queue(p);
    p->enabled = 1;
    return HR_BT_PCM_OK;
}

int hr_bt_pcm_stop(struct hr_bt_pcm *p)
{
    if (!valid(p))
        return HR_BT_PCM_INVALID;
    if (p->enabled) {
        begin_tail(p);
        reset_queue(p);
        p->enabled = 0;
    }
    return HR_BT_PCM_OK;
}

int hr_bt_pcm_set_gain(struct hr_bt_pcm *p, uint32_t gain)
{
    if (!valid(p) || gain > HR_BT_PCM_GAIN_ONE)
        return HR_BT_PCM_INVALID;
    p->gain_q15 = gain;
    if (!gain) {
        p->current_gain_q15 = p->envelope_q15 = p->tail_frames = 0;
        p->tail_left = p->tail_right = p->last_left = p->last_right = 0;
    }
    return HR_BT_PCM_OK;
}

int hr_bt_pcm_push(struct hr_bt_pcm *p, const int16_t *stereo, uint32_t frames)
{
    uint32_t i;
    if (!valid(p) || !stereo || !frames || frames > HR_BT_PCM_BLOCK_MAX
        || overlaps(p, sizeof *p, stereo, frames * 2u * sizeof *stereo))
        return HR_BT_PCM_INVALID;
    if (!p->enabled)
        return HR_BT_PCM_STOPPED;
    if (frames > HR_BT_PCM_CAPACITY - (p->written - p->read)) {
        ++p->backpressure;
        return HR_BT_PCM_BACKPRESSURE;
    }
    for (i = 0; i < frames; ++i) {
        uint32_t at = hr_pcm_advance_slot(p->write_slot, i);
        p->ring[at][0] = stereo[2u * i];
        p->ring[at][1] = stereo[2u * i + 1u];
    }
    p->written += frames;
    p->write_slot = hr_pcm_advance_slot(p->write_slot, frames);
    return HR_BT_PCM_OK;
}

static void tail_frame(struct hr_bt_pcm *p, int32_t *l, int32_t *r)
{
    if (!p->tail_frames)
        return;
    --p->tail_frames;
    /* Signed 24-bit contribution times at most 128 fits in int32. */
    *l = p->tail_left * (int32_t)p->tail_frames / (int32_t)HR_BT_PCM_FADE_FRAMES;
    *r = p->tail_right * (int32_t)p->tail_frames / (int32_t)HR_BT_PCM_FADE_FRAMES;
}

static int32_t interpolate(int16_t a, int16_t b, uint32_t fraction)
{
    int32_t difference = (int32_t)b - a;
    uint32_t magnitude = (uint32_t)(difference < 0 ? -difference : difference);
    /* 65535 * 65535 fits uint32; sign restoration preserves truncation to zero. */
    int32_t delta = (int32_t)((magnitude * fraction) >> 8);
    return (int32_t)a * 256 + (difference < 0 ? -delta : delta);
}

static int32_t apply_gain(int32_t sample, uint32_t gain)
{
    uint32_t magnitude = (uint32_t)(sample < 0 ? -sample : sample);
    /* Exact Q15 multiply without a 64-bit product on the audio path. */
    uint32_t scaled = (magnitude >> 15) * gain + ((magnitude & 32767u) * gain >> 15);
    return sample < 0 ? -(int32_t)scaled : (int32_t)scaled;
}

static void music_frame(struct hr_bt_pcm *p, int32_t *l, int32_t *r)
{
    uint32_t fill, a, b, gain, phase;
    int32_t correction, span, error;
    if (p->tail_frames) {
        tail_frame(p, l, r);
        return;
    }
    if (!p->enabled)
        return;
    fill = p->written - p->read;
    if (!p->playing) {
        if (fill < p->target_frames || held(p, fill) < goal(p))
            return;
        p->playing = 1;
        p->phase_q16 = 0;
        p->envelope_q15 = 0;
        p->mean_q16 = (int32_t)(goal(p) * PHASE_ONE);
        ++p->starts;
    }
    if (fill < 2u) {
        p->playing = 0;
        p->envelope_q15 = 0;
        ++p->underruns;
        begin_tail(p);
        tail_frame(p, l, r);
        return;
    }
    p->mean_q16 += ((int32_t)(held(p, fill) * PHASE_ONE) - p->mean_q16) / 8192;
    error = p->mean_q16 / (int32_t)PHASE_ONE - (int32_t)goal(p);
    /* |error| <= 8192 + 16384 and nominal < 65536: no wide division on this path. */
    correction = error * (int32_t)p->nominal_q16 / ((int32_t)goal(p) * 16);
    span = (int32_t)step_span(p->nominal_q16);
    if (correction > span)
        correction = span;
    else if (correction < -span)
        correction = -span;
    p->step_q16 = (uint32_t)((int32_t)p->nominal_q16 + correction);
    a = p->read_slot;
    b = hr_pcm_advance_slot(a, 1u);
    *l = interpolate(p->ring[a][0], p->ring[b][0], p->phase_q16);
    *r = interpolate(p->ring[a][1], p->ring[b][1], p->phase_q16);
    phase = p->phase_q16 + p->step_q16;
    p->read += phase / PHASE_ONE;
    p->read_slot = hr_pcm_advance_slot(a, phase / PHASE_ONE);
    p->phase_q16 = phase % PHASE_ONE;
    if (p->envelope_q15 < HR_BT_PCM_GAIN_ONE) {
        uint32_t gap = HR_BT_PCM_GAIN_ONE - p->envelope_q15;
        p->envelope_q15 += gap < GAIN_SLEW ? gap : GAIN_SLEW;
    }
    gain = p->current_gain_q15 * p->envelope_q15 / HR_BT_PCM_GAIN_ONE;
    *l = apply_gain(*l, gain);
    *r = apply_gain(*r, gain);
}

static int32_t add_music(int32_t guitar, int32_t music)
{
    int32_t sum;
    if (music > 0 && guitar > SAMPLE_MAX - music)
        return SAMPLE_MAX;
    if (music < 0 && guitar < SAMPLE_MIN - music)
        return SAMPLE_MIN;
    sum = guitar + music;
    return sum > SAMPLE_MAX ? SAMPLE_MAX : sum < SAMPLE_MIN ? SAMPLE_MIN : sum;
}

static void next_music_frame(struct hr_bt_pcm *p, int32_t *l, int32_t *r)
{
    if (p->current_gain_q15 < p->gain_q15) {
        uint32_t gap = p->gain_q15 - p->current_gain_q15;
        p->current_gain_q15 += gap < GAIN_SLEW ? gap : GAIN_SLEW;
    } else if (p->current_gain_q15 > p->gain_q15) {
        uint32_t gap = p->current_gain_q15 - p->gain_q15;
        p->current_gain_q15 -= gap < GAIN_SLEW ? gap : GAIN_SLEW;
    }
    music_frame(p, l, r);
    p->last_left = *l;
    p->last_right = *r;
}

int hr_bt_pcm_mix(struct hr_bt_pcm *p, int32_t *left, int32_t *right, uint32_t frames)
{
    uint32_t i, bytes;
    if (!valid(p) || !left || !frames || frames > HR_BT_PCM_BLOCK_MAX)
        return HR_BT_PCM_INVALID;
    bytes = frames * (uint32_t)sizeof *left;
    if (overlaps(p, sizeof *p, left, bytes)
        || (right && (overlaps(p, sizeof *p, right, bytes) || overlaps(left, bytes, right, bytes))))
        return HR_BT_PCM_INVALID;
    for (i = 0; i < frames; ++i) {
        int32_t l = 0, r = 0;
        next_music_frame(p, &l, &r);
        if (right) {
            if (l)
                left[i] = add_music(left[i], l);
            if (r)
                right[i] = add_music(right[i], r);
        } else {
            int32_t mono = (l + r) / 2;
            if (mono)
                left[i] = add_music(left[i], mono);
        }
    }
    return HR_BT_PCM_OK;
}

static void add_packed_music(unsigned char *word, int32_t music)
{
    uint32_t bits;
    int32_t guitar;
    if (!music)
        return;
    /* Character accesses accept byte/word-backed storage without aliasing or
     * host-endian assumptions. Sign extension does not rely on signed shifts. */
    bits = (uint32_t)word[0] | (uint32_t)word[1] << 8 | (uint32_t)word[2] << 16;
    guitar = (int32_t)bits - ((bits & UINT32_C(0x800000)) ? 16777216 : 0);
    bits = (uint32_t)add_music(guitar, music);
    word[0] = (unsigned char)(bits & 255u);
    word[1] = (unsigned char)((bits >> 8) & 255u);
    word[2] = (unsigned char)((bits >> 16) & 255u);
    word[3] = 0;
}

/* The whole block at once when nothing changes in it: the music plays, no fade is running, the gain is where it was
 * asked, and the queue holds more than the block can take at the fastest rate. The rate is then set once for the block
 * (frame by frame it moves by a few parts in a million, with a division each time), and the samples are added to the
 * driver's words whole. Everything else (a start, an underrun, a fade, a gain on its way) goes frame by frame below. */
#if defined(__BYTE_ORDER__) && __BYTE_ORDER__ == __ORDER_LITTLE_ENDIAN__
static inline __attribute__((always_inline)) int mix_steady(struct hr_bt_pcm *p, unsigned char *data, uint32_t frames)
{
    uint32_t fill = p->written - p->read, slot = p->read_slot, phase = p->phase_q16, read = p->read;
    uint32_t gain = p->current_gain_q15, step, i;
    int32_t correction, span, error, l = 0, r = 0;
    if (p->tail_frames || !p->enabled || !p->playing || p->envelope_q15 != HR_BT_PCM_GAIN_ONE
        || gain != p->gain_q15 || fill < 2u * frames + 2u)
        return 0;
    p->mean_q16 += ((int32_t)(held(p, fill) * PHASE_ONE) - p->mean_q16) / 8192 * (int32_t)frames;
    error = p->mean_q16 / (int32_t)PHASE_ONE - (int32_t)goal(p);
    correction = error * (int32_t)p->nominal_q16 / ((int32_t)goal(p) * 16);
    span = (int32_t)step_span(p->nominal_q16);
    if (correction > span)
        correction = span;
    else if (correction < -span)
        correction = -span;
    step = (uint32_t)((int32_t)p->nominal_q16 + correction);
    for (i = 0; i < frames; ++i) {
        uint32_t next = hr_pcm_advance_slot(slot, 1u), *word = (uint32_t *)(void *)(data + 8u * i), moved;
        l = interpolate(p->ring[slot][0], p->ring[next][0], phase);
        r = interpolate(p->ring[slot][1], p->ring[next][1], phase);
        phase += step;
        moved = phase / PHASE_ONE;
        read += moved;
        slot = hr_pcm_advance_slot(slot, moved);
        phase %= PHASE_ONE;
        if (gain != HR_BT_PCM_GAIN_ONE) {
            l = apply_gain(l, gain);
            r = apply_gain(r, gain);
        }
        if (l) {
            int32_t guitar = (int32_t)(word[0] << 8) / 256;
            word[0] = (uint32_t)add_music(guitar, l) & UINT32_C(0xffffff);
        }
        if (r) {
            int32_t guitar = (int32_t)(word[1] << 8) / 256;
            word[1] = (uint32_t)add_music(guitar, r) & UINT32_C(0xffffff);
        }
    }
    p->step_q16 = step;
    p->phase_q16 = phase;
    p->read = read;
    p->read_slot = slot;
    p->last_left = l;
    p->last_right = r;
    return 1;
}
#else
#define mix_steady(p, data, frames) 0
#endif

int hr_bt_pcm_mix_packed(struct hr_bt_pcm *p, void *interleaved, uint32_t bytes)
{
    unsigned char *data = interleaved;
    uint32_t i;
    if (!p || (uintptr_t)p % _Alignof(struct hr_bt_pcm)
        || !data || (uintptr_t)data % 4u
        || !bytes || bytes > HR_BT_PCM_BLOCK_MAX * 8u || bytes % 8u
        || (uintptr_t)data > UINTPTR_MAX - (bytes - 1u)
        || overlaps(p, sizeof *p, data, bytes) || !valid(p))
        return HR_BT_PCM_INVALID;
    if (mix_steady(p, data, bytes / 8u))
        return HR_BT_PCM_OK;
    for (i = 0; i < bytes; i += 8u) {
        int32_t l = 0, r = 0;
        next_music_frame(p, &l, &r);
        add_packed_music(data + i, l);
        add_packed_music(data + i + 4u, r);
    }
    return HR_BT_PCM_OK;
}

int hr_bt_pcm_get_status(const struct hr_bt_pcm *p, struct hr_bt_pcm_status *s)
{
    if (!valid(p) || !s || overlaps(p, sizeof *p, s, sizeof *s))
        return HR_BT_PCM_INVALID;
    s->source_hz = p->source_hz;
    s->output_hz = HR_BT_PCM_OUTPUT_HZ;
    s->target_ms = p->target_ms;
    s->target_frames = p->target_frames;
    s->queued_frames = p->written - p->read;
    s->enabled = p->enabled;
    s->playing = p->playing;
    s->gain_q15 = p->gain_q15;
    s->current_gain_q15 = p->current_gain_q15;
    s->tail_frames = p->tail_frames;
    s->nominal_q16 = p->nominal_q16;
    s->step_q16 = p->step_q16;
    s->starts = p->starts;
    s->underruns = p->underruns;
    s->backpressure = p->backpressure;
    return HR_BT_PCM_OK;
}
