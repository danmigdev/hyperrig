/* Owned, hardware-independent Bluetooth music PCM buffering and mixing.
 * NOT thread-safe: the owner MUST serialize ALL calls, including status and
 * initialization. There is no synchronization, ISR, cross-core or DMA safety.
 * Radio attachment, scheduling and the actual audio hook are outside this API. */
#ifndef HYPERRIG_BT_AUDIO_PCM_H
#define HYPERRIG_BT_AUDIO_PCM_H

#include <stdint.h>

/* The MINI receiver requests 30 ms (at most 1440 frames at 48 kHz).
 * The task can stage 512 additional frames outside the visible playback window. */
#ifdef HYPERRIG_MINI_PRODUCT_AUDIO
#define HR_BT_PCM_CAPACITY 2048u
#define HR_BT_PCM_STORAGE_FRAMES 2560u
#define HR_BT_PCM_TARGET_MAX_MS 40u
/* The MINI keeps this much of the music as packets before the decoder, besides the queue's own target (30 ms): a phone
 * that streams sends its packets in groups with pauses of 30 to 53 ms between them (one phone, counted on the pedal),
 * and under a heavy preset the first core's Bluetooth work comes up to 27 ms late. */
#define HR_BT_PCM_RESERVE_MS 58u
#else
#define HR_BT_PCM_CAPACITY 8192u
#define HR_BT_PCM_STORAGE_FRAMES 8192u
#define HR_BT_PCM_TARGET_MAX_MS 160u
#define HR_BT_PCM_RESERVE_MS 0u
#endif
#define HR_BT_PCM_BLOCK_MAX 128u
#define HR_BT_PCM_OUTPUT_HZ 48077u
#define HR_BT_PCM_GAIN_ONE 32768u
#define HR_BT_PCM_FADE_FRAMES 128u
#define HR_BT_PCM_TARGET_MIN_MS 4u
#define HR_BT_PCM_RATE_PPM 5000u
/* A reserve that waits upstream of this queue, still as packets (audio_owner.c): its target in milliseconds, and the
 * most frames of it that are counted. */
#define HR_BT_PCM_RESERVE_MAX_MS 200u
#define HR_BT_PCM_UPSTREAM_MAX 16384u

enum {
    HR_BT_PCM_OK = 0,
    HR_BT_PCM_INVALID = -1,
    HR_BT_PCM_BACKPRESSURE = -2,
    HR_BT_PCM_STOPPED = -3
};

/* Caller-owned persistent storage; fields are private implementation details.
 * Do not change them, alias this storage with input/output, or share it with
 * DMA. The ring need not be cleared: only successfully pushed frames are read. */
struct hr_bt_pcm {
    uint32_t tag;
    uint32_t source_hz, target_ms, target_frames;
    uint32_t written, read, phase_q16, nominal_q16, step_q16;
    int32_t mean_q16;
    uint32_t enabled, playing, gain_q15, current_gain_q15, envelope_q15;
    uint32_t tail_frames;
    int32_t tail_left, tail_right, last_left, last_right;
    uint32_t starts, underruns, backpressure;
    uint32_t write_slot, read_slot;
    int16_t ring[HR_BT_PCM_STORAGE_FRAMES][2];
    /* After the ring, so that nothing before them moves. upstream: the frames that wait as packets before the decoder,
     * as the packets' owner last said (hr_bt_pcm.upstream is written by it, read here). reserve_frames: how many of
     * them the playback wants to have there: it starts only with the queue at its target and that reserve upstream,
     * and the rate follows the two together. 0 (the default) is the queue alone, as before. */
    uint32_t upstream, reserve_ms, reserve_frames;
};

struct hr_bt_pcm_status {
    uint32_t source_hz, output_hz, target_ms, target_frames, queued_frames;
    uint32_t enabled, playing, gain_q15, current_gain_q15, tail_frames;
    uint32_t nominal_q16, step_q16, starts, underruns, backpressure;
};

/* The cursors advance by at most one block. Their physical positions are kept
 * separately because the MINI shared array has a non-power-of-two length. */
static inline uint32_t hr_pcm_advance_slot(uint32_t slot, uint32_t count)
{
    uint32_t next = slot + count;
    return next < HR_BT_PCM_STORAGE_FRAMES ? next : next - HR_BT_PCM_STORAGE_FRAMES;
}

/* Init accepts arbitrary writable storage and leaves music stopped at unity
 * gain. Only 16000, 32000, 44100 and 48000 Hz sources are supported. The target
 * is ceil(source_hz * target_ms / 1000), up to HR_BT_PCM_TARGET_MAX_MS. Output is
 * fixed at 48077 Hz. Invalid arguments leave storage unchanged. Init is a hard
 * reset, not a click-free live control; use start/stop for live transitions. */
int hr_bt_pcm_init(struct hr_bt_pcm *pcm, uint32_t source_hz, uint32_t target_ms);

/* Start explicitly discards queued audio, selects a supported source rate and
 * buffers to the configured target before fading in. It also handles a stream
 * discontinuity/rate change. Stop discards the queue and rejects future pushes
 * until start. Both preserve the last music contribution as a <=128-output-
 * frame linear tail to zero; keep calling mix to finish it. Stop is idempotent.
 * No unread audio is discarded by push or ordinary playback. On underrun one
 * remaining interpolation frame is retained while buffering to target again. */
int hr_bt_pcm_start(struct hr_bt_pcm *pcm, uint32_t source_hz);
int hr_bt_pcm_stop(struct hr_bt_pcm *pcm);

/* Q15 music gain 0..32768. Nonzero changes slew over at most 128 rendered
 * frames; zero mutes immediately, including any tail, without stopping queue
 * consumption. Unmute fades in. Guitar gain and processing are never changed. */
int hr_bt_pcm_set_gain(struct hr_bt_pcm *pcm, uint32_t gain_q15);

/* Nonblocking, all-or-nothing interleaved stereo int16 input, 1..128 frames.
 * Mono must already be duplicated. BACKPRESSURE leaves unread data/cursors
 * unchanged (only its diagnostic counter advances); no overwrite/drop policy
 * is hidden here. The owner must retain/retry or explicitly discard input.
 * Input must not overlap pcm storage. */
int hr_bt_pcm_push(struct hr_bt_pcm *pcm, const int16_t *stereo, uint32_t frames);

/* Add music to 1..128 existing guitar frames: planar signed 24-bit values held
 * in int32. right == NULL selects mono, using (music_left + music_right) / 2.
 * Stereo arrays must not overlap each other or pcm storage. Saturation is to
 * [-8388608, 8388607], with bounds checks before potentially overflowing adds. A zero music contribution NEVER
 * writes the corresponding guitar sample, even if it is outside that range.
 * Linear interpolation is not bandlimited resampling. A per-output-frame
 * occupancy filter (approximately 8192-frame time constant) adjusts Q16 source
 * stepping within +/-5000 ppm of its rounded nominal value. Start, stop and
 * underrun transitions have 128-frame envelopes; underrun tails hold and fade
 * the last contribution, then rebuffer rather than reading missing samples.
 * Work is O(frames), never waits, and does not touch any other audio block. */
int hr_bt_pcm_mix(struct hr_bt_pcm *pcm, int32_t *left, int32_t *right, uint32_t frames);

/* Zero-copy stereo mix into interleaved L,R little-endian 32-bit words. Each
 * word holds signed two's-complement PCM in bits 0..23, NOT three-byte PCM or
 * sign-extended int32. byte_length is 8..1024, a multiple of 8 (1..128 stereo
 * frames); a 512-byte IIS half is 64 frames. The buffer must be 4-byte aligned,
 * writable for byte_length bytes, and must not overlap pcm storage. Byte- and
 * word-backed buffers are both supported without type-punning requirements.
 * Upper bytes are ignored when decoding and cleared on mixed sample writes.
 * Zero music leaves ALL FOUR bytes of that channel untouched, even a nonzero
 * upper byte. The queue, rate correction, gains and fades are identical to the
 * planar stereo API; there is no block conversion buffer or retained pointer.
 * Null/unaligned pointers, invalid length, wrapping buffer address range,
 * pcm overlap or detected invalid state return INVALID without writes or queue
 * consumption. pcm must be aligned for struct hr_bt_pcm; all non-null pointers
 * must otherwise designate accessible storage. ALL calls remain externally
 * serialized; accepting this representation does not install a hook or provide
 * ISR, concurrent-DMA or hardware safety. */
int hr_bt_pcm_mix_packed(struct hr_bt_pcm *pcm, void *interleaved, uint32_t byte_length);

/* Constant-time snapshot, with counters modulo 2^32. No timing or hardware
 * guarantees are implied by these numbers. Output must not overlap pcm.
 * Except init, calls require initialized storage; detected invalid metadata is
 * rejected without writes. This is misuse detection, not memory-corruption
 * containment or a substitute for owner serialization and valid pointers. */
int hr_bt_pcm_get_status(const struct hr_bt_pcm *pcm, struct hr_bt_pcm_status *status);

#endif
